"""Presets: five named slots per tool (RemBG, Erase, Crop), saved settings you can recall in one click.

Two folders next to the code:
  presets/        the starter presets that ship with the node (read-only for the node)
  user_presets/   created on the first save; holds the user's current slots (kept out of git)
  user_presets/exported_sets/   the sets made with "Export set" (created on the first export)

A slot is {"name": str, "values": {widget: value}, "recipe": {"w","h","anchor"} (crop only)}.
user_presets/current_slots_<tool>.json only lists the slots the user changed: {"0": slot | null, ...}
(null = emptied on purpose). Everything not listed falls back to the starter slot.
Exported sets are full copies of the five slots: user_presets/exported_sets/exported_set_<tool>__<name>.json.
Files from 0.6.0 (slots_<tool>.json, set_<tool>__<name>.json straight in user_presets/) are still read,
and are moved to the new names the next time that tool is saved or exported.
Pure logic, no ComfyUI imports; every function takes `dirs` so tests can use a temp folder.
"""
import json
import os
import re

from . import params as P
from . import specs

SLOTS = 5
MAX_NAME = 40
MAX_FILE = 256 * 1024
ANCHORS = ("tl", "t", "tr", "l", "c", "r", "bl", "b", "br")
TOOL_KEYS = {
    "background": ["bg_mode", "bg_color", "direction", "tolerance", "solid_threshold", "decontaminate", "scope",
                   "holes", "leak_guard", "hole_min_size", "invert_mask"],
    "erase": ["erase_method", "erase_feather", "erase_grain"],
    "crop": ["crop_mode", "content_pad", "outward_fill", "fill_color", "snap_multiple"],
}
PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PresetError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def default_dirs():
    return {"starter": os.path.join(PKG_ROOT, "presets"), "user": os.path.join(PKG_ROOT, "user_presets")}


# ---------------------------------------------------------------- cleaning
def clean_name(name, what="preset"):
    n = re.sub(r"[\x00-\x1f<>\"]", "", str(name if name is not None else ""))
    n = re.sub(r"\s+", " ", n).strip()[:MAX_NAME].strip()
    if not n:
        raise PresetError("Give the %s a name." % what)
    return n


def file_name(name):
    n = re.sub(r"[^A-Za-z0-9 _-]", "", clean_name(name, "set")).strip().replace(" ", "_")
    if not n:
        raise PresetError("Use letters, numbers, spaces, - or _ in the set name.")
    return n


def _tool(tool):
    if tool not in TOOL_KEYS:
        raise PresetError("Unknown tool.")
    return tool


def clean_values(tool, values):
    """Keep only this tool's preset keys, each checked and clamped by the same code the node uses."""
    if not isinstance(values, dict):
        raise PresetError("Preset values missing.")
    sub = {k: values[k] for k in TOOL_KEYS[tool] if k in values and values[k] is not None}
    if not sub:
        raise PresetError("Nothing to save.")
    out = {}
    for k, v in sub.items():                     # one key at a time: no cross-setting rules (the node applies those when it runs)
        p, _ = P.parse_params({k: v})
        out[k] = p[k]
    return out


def clean_recipe(recipe):
    if not isinstance(recipe, dict):
        return None
    try:
        w, h = int(recipe.get("w")), int(recipe.get("h"))
    except (TypeError, ValueError):
        return None
    a = recipe.get("anchor")
    if not (1 <= w <= 16384 and 1 <= h <= 16384) or a not in ANCHORS:
        return None
    return {"w": w, "h": h, "anchor": a}


def clean_slot(tool, slot):
    """-> normalised slot dict or None (empty / invalid)."""
    if not isinstance(slot, dict):
        return None
    try:
        out = {"name": clean_name(slot.get("name")), "values": clean_values(tool, slot.get("values"))}
    except PresetError:
        return None
    if tool == "crop":
        r = clean_recipe(slot.get("recipe"))
        if r:
            out["recipe"] = r
    return out


# ---------------------------------------------------------------- files
def _read(path):
    try:
        if os.path.getsize(path) > MAX_FILE:
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)               # the user folder appears on the first save
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def _slots_from(tool, data):
    raw = data.get("slots") if isinstance(data, dict) else None
    raw = raw if isinstance(raw, list) else []
    return [clean_slot(tool, raw[i]) if i < len(raw) else None for i in range(SLOTS)]


def starter_slots(tool, dirs):
    return _slots_from(tool, _read(os.path.join(dirs["starter"], tool + ".json")))


def _user_path(tool, dirs):
    return os.path.join(dirs["user"], "current_slots_%s.json" % tool)


def _old_user_path(tool, dirs):
    return os.path.join(dirs["user"], "slots_%s.json" % tool)


def _sets_dir(dirs):
    return os.path.join(dirs["user"], "exported_sets")


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def user_overrides(tool, dirs):
    path = _user_path(tool, dirs)
    if not os.path.isfile(path):
        path = _old_user_path(tool, dirs)      # a 0.6.0 file, until the next save moves it
    data = _read(path)
    out = {}
    if isinstance(data, dict) and isinstance(data.get("slots"), dict):
        for k, v in data["slots"].items():
            if k in [str(i) for i in range(SLOTS)]:
                out[int(k)] = clean_slot(tool, v) if v is not None else None
    return out


def effective(tool, dirs):
    start = starter_slots(tool, dirs)
    over = user_overrides(tool, dirs)
    out = []
    for i in range(SLOTS):
        if i in over:
            s = over[i]
            out.append(dict(s, source="user") if s else None)
        else:
            out.append(dict(start[i], source="starter") if start[i] else None)
    return out


def _save_overrides(tool, dirs, over):
    _write(_user_path(tool, dirs), {"v": 1, "tool": tool, "slots": {str(i): over[i] for i in sorted(over)}})
    _remove_quietly(_old_user_path(tool, dirs))


def _set_files(tool, dirs):
    """(display name, path) for every exported set of this tool; new location first, 0.6.0 files too."""
    found = {}
    for folder, pre in ((_sets_dir(dirs), "exported_set_%s__" % tool), (dirs["user"], "set_%s__" % tool)):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for n in sorted(names, key=str.lower):
            if n.startswith(pre) and n.endswith(".json") and len(found) < 200:
                found.setdefault(n[len(pre):-5].replace("_", " "), os.path.join(folder, n))
    return found


def list_sets(tool, dirs):
    return sorted(_set_files(tool, dirs), key=str.lower)


def state(tool, dirs):
    _tool(tool)
    d = specs.defaults()
    return {"tool": tool, "slots": effective(tool, dirs), "keys": TOOL_KEYS[tool],
            "defaults": {k: d[k] for k in TOOL_KEYS[tool]}, "sets": list_sets(tool, dirs), "slot_count": SLOTS}


# ---------------------------------------------------------------- actions
def _slot_index(v):
    try:
        i = int(v)
    except (TypeError, ValueError):
        raise PresetError("Unknown slot.")
    if not 0 <= i < SLOTS:
        raise PresetError("Unknown slot.")
    return i


def save_slot(tool, slot, name, values, recipe, dirs):
    _tool(tool)
    i = _slot_index(slot)
    new = {"name": clean_name(name), "values": clean_values(tool, values)}
    if tool == "crop":
        r = clean_recipe(recipe)
        if r:
            new["recipe"] = r
    over = user_overrides(tool, dirs)
    over[i] = new
    _save_overrides(tool, dirs, over)
    return state(tool, dirs)


def clear_slot(tool, slot, dirs):
    _tool(tool)
    i = _slot_index(slot)
    over = user_overrides(tool, dirs)
    over[i] = None
    _save_overrides(tool, dirs, over)
    return state(tool, dirs)


def restore_starters(tool, dirs):
    _tool(tool)
    _remove_quietly(_user_path(tool, dirs))
    _remove_quietly(_old_user_path(tool, dirs))
    return state(tool, dirs)


def _set_path(tool, name, dirs):
    return os.path.join(_sets_dir(dirs), "exported_set_%s__%s.json" % (tool, file_name(name)))


def export_set(tool, name, dirs):
    _tool(tool)
    slots = [({k: v for k, v in s.items() if k != "source"} if s else None) for s in effective(tool, dirs)]
    path = _set_path(tool, name, dirs)
    _write(path, {"v": 1, "tool": tool, "name": clean_name(name, "set"), "slots": slots})
    out = state(tool, dirs)
    out["file"] = os.path.basename(path)
    return out


def import_set(tool, name, dirs):
    _tool(tool)
    path = _set_path(tool, name, dirs)
    if not os.path.isfile(path):               # a set exported by 0.6.0
        path = os.path.join(dirs["user"], "set_%s__%s.json" % (tool, file_name(name)))
    data = _read(path)
    if not isinstance(data, dict) or data.get("tool") != tool:
        raise PresetError("That set could not be read for this tool.", 404)
    slots = _slots_from(tool, data)
    _save_overrides(tool, dirs, {i: slots[i] for i in range(SLOTS)})
    return state(tool, dirs)


def handle(action, payload, dirs=None):
    """Single entry point for the routes. action: state|save|clear|restore|export|import."""
    dirs = dirs or default_dirs()
    payload = payload if isinstance(payload, dict) else {}
    tool = payload.get("tool")
    if action == "state":
        return state(tool, dirs)
    if action == "save":
        return save_slot(tool, payload.get("slot"), payload.get("name"), payload.get("values"), payload.get("recipe"), dirs)
    if action == "clear":
        return clear_slot(tool, payload.get("slot"), dirs)
    if action == "restore":
        return restore_starters(tool, dirs)
    if action == "export":
        return export_set(tool, payload.get("name"), dirs)
    if action == "import":
        return import_set(tool, payload.get("name"), dirs)
    raise PresetError("Unknown action.", 404)
