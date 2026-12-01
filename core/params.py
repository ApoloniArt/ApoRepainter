"""ApoRepainter - parse, clamp and validate widget values.

Used by BOTH the node and (from M2) the preview route, so the two can never disagree.
Never trusts its input: None, wrong types, NaN, out-of-range numbers and bad colours all
fall back to a safe value and add a plain-language note.
No ComfyUI or torch imports.
"""
import json
import math
import re

from . import specs

MAX_OPS = 200
MIN_R, MAX_R = 2, 400
MAX_OPS_JSON_CHARS = 1_000_000

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def parse_hex(value, default=(255, 255, 255)):
    """'#rgb' or '#rrggbb' -> (r,g,b) ints. Returns (rgb, ok)."""
    if isinstance(value, str):
        m = _HEX_RE.match(value.strip())
        if m:
            h = m.group(1)
            if len(h) == 3:
                h = "".join(c * 2 for c in h)
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), True
    return tuple(default), False


def to_hex(rgb):
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb)
    return "#%02x%02x%02x" % (r, g, b)


def _num(v):
    """float or None (rejects bool, NaN, inf, non-numbers; accepts numeric strings)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
    elif isinstance(v, str):
        try:
            f = float(v.strip())
        except ValueError:
            return None
    else:
        return None
    return f if math.isfinite(f) else None


def _bool(v, default):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "1", "yes", "on"):
            return True
        if s in ("false", "0", "no", "off"):
            return False
    return default


def parse_ops(text):
    """Parse the erase history. Returns (ops, src, notes). Never raises."""
    notes = []
    empty = ([], (0, 0), notes)
    if not isinstance(text, str) or not text.strip():
        return empty
    if len(text) > MAX_OPS_JSON_CHARS:
        notes.append("Erase history is too large and was ignored.")
        return empty
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        notes.append("Erase history (ops_json) is not valid JSON and was ignored.")
        return empty
    if not isinstance(data, dict):
        notes.append("Erase history (ops_json) has the wrong shape and was ignored.")
        return empty
    src = (0, 0)
    s = data.get("src")
    if isinstance(s, (list, tuple)) and len(s) == 2:
        w, h = _num(s[0]), _num(s[1])
        if w is not None and h is not None and w >= 0 and h >= 0:
            src = (int(w), int(h))
    raw_ops = data.get("ops")
    ops = []
    if isinstance(raw_ops, list):
        dropped = 0
        for o in raw_ops:
            if not isinstance(o, dict) or o.get("t") != "erase":
                dropped += 1
                continue
            cx, cy, r = _num(o.get("cx")), _num(o.get("cy")), _num(o.get("r"))
            if cx is None or cy is None or r is None:
                dropped += 1
                continue
            op = {"t": "erase", "cx": int(round(cx)), "cy": int(round(cy)),
                  "r": int(max(MIN_R, min(MAX_R, round(r))))}
            m = o.get("m")
            if m in ("auto", "smooth", "texture"):
                op["m"] = m
            if len(ops) >= MAX_OPS:
                notes.append("More than %d erase marks; the extra ones were ignored." % MAX_OPS)
                break
            ops.append(op)
        if dropped:
            notes.append("%d unreadable erase mark(s) were ignored." % dropped)
    return ops, src, notes


def parse_params(raw):
    """raw: dict of widget values (any junk allowed) -> (params dict, notes list).

    params has every spec name with a valid value, plus derived keys:
      bg_rgb, fill_rgb (int tuples), ops (list), ops_src (W,H)
    """
    notes = []
    raw = raw if isinstance(raw, dict) else {}
    p = {}
    for s in specs.SPECS:
        name, kind, dflt = s["name"], s["kind"], s["default"]
        v = raw.get(name)
        if v is None:
            p[name] = dflt
            continue
        if kind == "combo":
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                v = str(int(v)) if float(v).is_integer() else str(v)
            if v in s["options"]:
                p[name] = v
            else:
                p[name] = dflt
                notes.append("%s: %r is not an option; using %r." % (name, v, dflt))
        elif kind in ("float", "int"):
            f = _num(v)
            if f is None:
                p[name] = dflt
                notes.append("%s: %r is not a number; using %s." % (name, v, dflt))
                continue
            lo, hi = s["min"], s["max"]
            clamped = min(max(f, lo), hi)
            if clamped != f:
                notes.append("%s: %s limited to %s." % (name, v, clamped))
            p[name] = int(round(clamped)) if kind == "int" else float(clamped)
        elif kind == "bool":
            p[name] = _bool(v, dflt)
        elif kind == "string":
            p[name] = v if isinstance(v, str) else dflt
        else:  # pragma: no cover
            p[name] = dflt
    p["bg_rgb"], ok = parse_hex(p["bg_color"], (255, 255, 255))
    if not ok:
        notes.append("bg_color %r is not a #rrggbb colour; using white." % (p["bg_color"],))
    p["fill_rgb"], ok = parse_hex(p["fill_color"], (0, 0, 0))
    if not ok:
        notes.append("fill_color %r is not a #rrggbb colour; using black." % (p["fill_color"],))
    if p["solid_threshold"] <= p["tolerance"]:
        # keep a usable ramp (reference divides by snap - tolerance)
        p["solid_threshold"] = min(1.0, p["tolerance"] + 0.01)
        notes.append("solid_threshold must be above tolerance; adjusted.")
    p["ops"], p["ops_src"], ops_notes = parse_ops(p["ops_json"])
    notes.extend(ops_notes)
    return p, notes
