"""ApoRepainter - Tool 1: colour-to-alpha (background removal).

Port of reference/ref_color_to_alpha.py. Function names match the reference. Works on torch
tensors (inside ComfyUI) and on numpy arrays (tests) through core/backend.py.

Internally everything is on the 0..255 scale, exactly like the reference, so the results agree
with it to float32 rounding (tests allow 1/255 on alpha and 1 level on colour). Inputs and
outputs at the boundary are 0..1 floats. sRGB-encoded values are used directly (no linearising).
"""
import numpy as np

from . import backend as B

HEADROOM_GUARD = 24.0       # ignore a direction when the background channel has < this many levels of headroom
DEFAULT_TOLERANCE = 0.05
DEFAULT_SNAP = 0.95
_CONF_LEVELS = 12.0
PARTIAL_HINT = 0.30        # share of kept pixels that are semi-transparent before the hint appears
_EPS = 1e-3                 # float slack for "within 12 levels" and the 1e-3 raw floor


def estimate_background(rgb, border=24):
    """rgb: (H,W,3) floats 0..1. Returns (bg [r,g,b] on 0..255 as python floats, confidence 0..1).
    Per-channel median of a border ring; confidence = fraction of ring pixels within 12 levels
    (max channel) of the median. Corners are counted twice, like the reference."""
    a = B.to_float32(rgb) * 255.0
    h, w = int(a.shape[0]), int(a.shape[1])
    b = min(border, h // 4 or 1, w // 4 or 1)
    ring = B.concat([a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3),
                     a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)], 0)
    med = B.median_rows(ring)
    dev = B.max_last(abs(ring - med))
    conf = float((dev <= _CONF_LEVELS + _EPS).sum()) / float(ring.shape[0])
    return [float(v) for v in med.tolist()], conf


def _flags(bg, direction, headroom_guard):
    """per-channel (use_dark, use_light) python bools, like the reference."""
    if direction not in ("auto", "both", "darker", "lighter"):
        raise ValueError(direction)
    out = []
    for c in range(3):
        b = float(bg[c])
        if direction == "auto":
            out.append((b >= headroom_guard, 255.0 - b >= headroom_guard))
        elif direction == "both":
            out.append((True, True))
        elif direction == "darker":
            out.append((True, False))
        else:
            out.append((False, True))
    return out


def distance(rgb, bg, direction="auto", headroom_guard=HEADROOM_GUARD):
    """Per-pixel distance from the background colour, 0..1 (the reference's `raw`)."""
    a = B.to_float32(rgb) * 255.0
    flags = _flags(bg, direction, headroom_guard)
    raw = None
    for c in range(3):
        ch = a[..., c]
        bc = float(bg[c])
        use_dark, use_light = flags[c]
        if raw is None:
            raw = B.full(tuple(ch.shape), 0.0, ch)
        if use_dark:
            raw = B.maximum(raw, B.clip(bc - ch, 0.0, None) / max(bc, 1.0))
        if use_light:
            raw = B.maximum(raw, B.clip(ch - bc, 0.0, None) / max(255.0 - bc, 1.0))
    return B.clip(raw, 0.0, 1.0)


def color_to_alpha(rgb, bg, direction="auto", tolerance=DEFAULT_TOLERANCE, snap=DEFAULT_SNAP,
                   headroom_guard=HEADROOM_GUARD, decontaminate=True):
    """rgb: (...,3) floats 0..1; bg: (r,g,b) on 0..255.
    Returns (fg (...,3) floats 0..1 straight colour, alpha (...) floats 0..1).
    alpha matches the reference; fg differs from it on purpose (see the note in the decontaminate branch)."""
    raw = distance(rgb, bg, direction, headroom_guard)
    span = max(snap - tolerance, 1e-6)
    alpha = B.clip((raw - tolerance) / span, 0.0, 1.0)
    fg = unmix(rgb, bg, alpha) if decontaminate else B.to_float32(rgb)
    return fg, alpha


def unmix(rgb, bg, alpha):
    """Straight (un-premultiplied) colour so that alpha*fg + (1-alpha)*bg == the original pixel.
    rgb: (...,3) 0..1, bg on 0..255, alpha: (...) 0..1 (the FINAL alpha, after any scope step).

    DEVIATION from reference/ref_color_to_alpha.py (deliberate, v0.2.2): the reference divides by `raw`,
    which brightens every pixel by 1/raw even when alpha has already saturated at 1 (harmless at
    solid_threshold 0.95, but with a low threshold on a black background it made photos neon-bright).
    Dividing by the pixel's own alpha leaves fully opaque pixels exactly as they were."""
    a = B.to_float32(rgb) * 255.0
    safe = B.clip(alpha, _EPS, None)
    chans = []
    for c in range(3):
        ch = a[..., c]
        bc = float(bg[c])
        fgc = B.clip(bc + (ch - bc) / safe, 0.0, 255.0)
        chans.append(B.where(alpha <= _EPS, ch, fgc)[..., None])
    return B.concat(chans, -1) / 255.0


def _dilate4(m):
    """4-connected (cross) dilation of a bool (H,W) array/tensor. Matches scipy's default labelling."""
    out = B.copy(m)
    out[1:] |= m[:-1]
    out[:-1] |= m[1:]
    out[:, 1:] |= m[:, :-1]
    out[:, :-1] |= m[:, 1:]
    return out


def _scipy_label():
    try:
        from scipy import ndimage
        return ndimage
    except Exception:
        return None


def _reach_plain(bgish):
    """bool (H,W): background-like pixels connected (4-connectivity) to the image border.
    Uses scipy's C labelling when available (fast); otherwise repeated dilation (slow on big images)."""
    nd = _scipy_label()
    if nd is not None:
        m = B.to_numpy(bgish)
        lab, n = nd.label(m)                                   # default structure = 4-connectivity
        if n == 0:
            return bgish & False
        edge = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
        keep = np.zeros(n + 1, dtype=bool)
        keep[np.unique(edge)] = True
        keep[0] = False
        return B.from_numpy_like(keep[lab], bgish)
    h, w = int(bgish.shape[0]), int(bgish.shape[1])
    seed = B.copy(bgish)
    seed[1:-1, 1:-1] = False                      # keep only pixels on the 1 px image border
    reach = seed
    for i in range(h * w + 1):
        nxt = _dilate4(reach) & bgish
        if (i % 16 == 15) or i == 0:
            if bool((nxt == reach).all()):
                reach = nxt
                break
        reach = nxt
    return reach


def reach_from_border(bgish, guard=0):
    """Background-like pixels connected to the image border. guard > 0 (the 'leak_guard' setting) first
    removes thin channels: dark pockets that only join the outside background through a gap narrower than
    about 2*guard px are treated as part of the subject, not as background."""
    reach = _reach_plain(bgish)
    g = int(guard)
    if g <= 0:
        return reach
    opened = _grow(~_grow(~reach, g), g)          # erode then dilate (opening); outside the image does not erode
    opened = _reach_plain(opened)                 # only the parts that still touch the border
    return _grow(opened, g + 1) & reach           # grow back to the real edge


def border_connected_only(alpha, threshold=0.5):
    """scope='border_connected' (simple form): background-like pixels (alpha < threshold) that are NOT
    connected (4-connectivity) to the image border become opaque (alpha 1). alpha: (H,W)."""
    bgish = alpha < threshold
    reach = reach_from_border(bgish)
    enclosed = bgish & ~reach
    return B.where(enclosed, B.full(tuple(alpha.shape), 1.0, alpha), alpha)


def _grow(m, k):
    for _ in range(k):
        m = _dilate4(m)
    return m


def big_regions(mask, min_area):
    """Keep only 4-connected regions of `mask` with at least min_area pixels."""
    nd = _scipy_label()
    if nd is not None:
        m = B.to_numpy(mask)
        lab, n = nd.label(m)
        if n == 0:
            return mask & False
        counts = np.bincount(lab.ravel(), minlength=n + 1)
        keep = counts >= min_area
        keep[0] = False
        return B.from_numpy_like(keep[lab], mask)
    # fallback without scipy: opening (erode then regrow inside the mask) keeps only wide regions
    r = max(1, int(round(min_area ** 0.5 / 2)))
    er = ~_grow(~mask, r)
    return _grow(er, r) & mask


HOLE_MIN_RING = 0.30   # a hole must be ringed by colour at least this far from the background (keeps pupils, lashes, dark detail)

EDGE_BAND = 2          # px each side of the cut-out edge that get a proper coverage estimate
EDGE_MIN_CONTRAST = 24.0   # subject colour must differ from the background by this many levels (vector length)
HOLE_MIN_AREA = 25


def hole_regions(pure, raw, min_area):
    """Enclosed background-coloured regions that count as holes: at least min_area pixels AND ringed by
    subject colour that is clearly different from the background (mean raw distance >= HOLE_MIN_RING).
    A pupil inside a dark iris is as dark as the background but its ring is dark too, so it stays solid;
    the hole of a bagel or the gap between an arm and the body is ringed by bright colour, so it goes."""
    nd = _scipy_label()
    if nd is None:
        return big_regions(pure, min_area)
    m = B.to_numpy(pure)
    lab, n = nd.label(m)
    if n == 0:
        return pure & False
    counts = np.bincount(lab.ravel(), minlength=n + 1)
    near = nd.grey_dilation(lab, size=(7, 7))                 # biggest label within 3 px
    ring = (lab == 0) & (near > 0)
    r = B.to_numpy(raw)
    tot = np.bincount(near[ring], weights=r[ring].astype(np.float64), minlength=n + 1)
    cnt = np.bincount(near[ring], minlength=n + 1)
    mean = tot / np.maximum(cnt, 1)
    keep = (counts >= int(min_area)) & (mean >= HOLE_MIN_RING)
    keep[0] = False
    return B.from_numpy_like(keep[lab], pure)


def solid_subject(rgb, bg, raw, alpha_lo, tolerance, holes="keep", leak_guard=0, hole_min_size=HOLE_MIN_AREA):
    """scope='border_connected' for photos. rgb (H,W,3) 0..1, bg on 0..255, raw/alpha_lo (H,W).
    1) background = pixels that look like the background (alpha_lo < 0.5) AND connect to the image border
       (+ with holes='remove', big flat background-coloured holes inside the subject);
    2) everything else is the SUBJECT and is fully opaque, even where it is very dark;
    3) a thin band (EDGE_BAND px) along the cut edge gets a real coverage estimate: the nearby solid
       subject colour F (average of the solid pixels around) and alpha = projection of the pixel onto the
       background->F line. This removes the dark/light fringe a hard threshold leaves.
    Only band pixels are touched individually, so it stays fast on big images.
    Returns (alpha (H,W), fg (H,W,3) on 0..1)."""
    h, w = int(alpha_lo.shape[0]), int(alpha_lo.shape[1])
    a = B.to_float32(rgb) * 255.0
    bgish = alpha_lo < 0.5
    reach = reach_from_border(bgish, leak_guard)
    region = reach
    if holes == "remove":
        pure = (raw <= tolerance) & bgish & ~reach
        region = reach | (_grow(hole_regions(pure, raw, int(hole_min_size)), 2) & bgish)
    subject = ~region
    core = subject & ~_grow(region, EDGE_BAND)
    band = (subject | region) & _grow(region, EDGE_BAND) & _grow(subject, EDGE_BAND)
    ones = B.full((h, w), 1.0, alpha_lo)
    alpha = B.where(subject, ones, alpha_lo)               # subject solid; far background keeps its ramp
    fg = B.copy(a)
    ys, xs = B.nonzero2(band)
    if int(ys.shape[0]) > 0:
        coref = B.to_float(core)
        r = 2 * EDGE_BAND
        num = B.zeros((int(ys.shape[0]), 3), a)
        den = B.zeros((int(ys.shape[0]),), a)
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if (dy + dx) % 2:                          # every other offset: half the work, same average
                    continue
                yy = B.clip(ys + dy, 0, h - 1)
                xx = B.clip(xs + dx, 0, w - 1)
                wgt = coref[yy, xx]
                num += a[yy, xx] * wgt[:, None]
                den += wgt
        F = num / B.clip(den, 1.0, None)[:, None]
        pb = a[ys, xs]
        bgt = [float(v) for v in bg]
        d = [F[:, c] - bgt[c] for c in range(3)]
        p = [pb[:, c] - bgt[c] for c in range(3)]
        dd = d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
        pd = p[0] * d[0] + p[1] * d[1] + p[2] * d[2]
        ap = B.clip(pd / B.clip(dd, 1.0, None), 0.0, 1.0)
        good = (den > 0) & (dd >= EDGE_MIN_CONTRAST * EDGE_MIN_CONTRAST) & (raw[ys, xs] > tolerance)
        cur = alpha[ys, xs]
        newa = B.where(good, ap, cur)
        alpha[ys, xs] = newa
        newf = B.where((good & (newa < 0.95))[:, None], B.clip(F, 0.0, 255.0), a[ys, xs])
        fg[ys, xs] = newf
    # remaining semi-transparent pixels (far-background haze): un-mix by their alpha
    need = (alpha < 0.999) & (alpha > 1e-3)
    sub = need & ~band
    yy, xx = B.nonzero2(sub)
    if int(yy.shape[0]) > 0:
        al = alpha[yy, xx]
        px = a[yy, xx]
        out = []
        for c in range(3):
            bc = float(bg[c])
            out.append(B.clip(bc + (px[:, c] - bc) / B.clip(al, _EPS, None), 0.0, 255.0)[:, None])
        fg[yy, xx] = B.concat(out, 1)
    return alpha, fg / 255.0


def remove_background(image, params):
    """The Background tool on a batch. image: (B,H,W,3|4) floats 0..1 (torch or numpy).
    Returns (out (B,H,W,4) straight RGBA, info list[str], meta dict). Detects on frame 0 and reuses
    the colour for the whole batch."""
    nb, h, w, c = (int(v) for v in image.shape)
    info = []
    meta = {}
    if params["bg_mode"] == "auto":
        bg, conf = estimate_background(image[0, ..., :3])
        meta.update(detected_bg=_hex(bg), confidence=round(conf, 4))
        info.append("Background detected: %s, confidence %d%%." % (_hex(bg), round(conf * 100)))
        if conf < 0.60:
            info.append("Background is not flat (confidence %d%%). Pick the colour with the eyedropper "
                        "or set bg_mode to manual." % round(conf * 100))
        if nb > 1:
            info.append("Detected on frame 1 and reused for all %d frames." % nb)
    else:
        bg = [float(v) for v in params["bg_rgb"]]
        meta.update(detected_bg=_hex(bg), confidence=None)
        info.append("Background (manual): %s." % _hex(bg))
    frames = []
    partial_frac = None
    for i in range(nb):
        rgb_i = image[i, ..., :3]
        raw_i = distance(rgb_i, bg, params["direction"])
        span = max(params["solid_threshold"] - params["tolerance"], 1e-6)
        alpha = B.clip((raw_i - params["tolerance"]) / span, 0.0, 1.0)
        fg = None
        if params["scope"] == "border_connected":
            alpha, fg_s = solid_subject(rgb_i, bg, raw_i, alpha, params["tolerance"], params.get("holes", "keep"),
                                          params.get("leak_guard", 0), params.get("hole_min_size", 1000))
            fg = fg_s if params["decontaminate"] else B.to_float32(rgb_i)
        if i == 0:
            seen = float((alpha > 0.02).sum())
            part = float(((alpha > 0.02) & (alpha < 0.98)).sum())
            partial_frac = part / seen if seen > 0 else 0.0
        if fg is None:
            fg = unmix(rgb_i, bg, alpha) if params["decontaminate"] else B.to_float32(rgb_i)
        if c == 4:
            alpha = alpha * image[i, ..., 3]
        frames.append(B.concat([fg, alpha[..., None]], -1)[None])
    if partial_frac is not None:
        meta["partial_fraction"] = round(partial_frac, 4)
        if partial_frac > PARTIAL_HINT:
            info.append("%d%% of the kept pixels are only partly opaque, so the subject may look dull or see-through. "
                        "For a photo on a dark background try scope = border_connected, tolerance 0.08 and "
                        "solid_threshold 0.15: dark parts inside the subject then stay solid and only the "
                        "background that touches the image edge is removed." % round(partial_frac * 100))
    out = B.concat(frames, 0) if nb > 1 else frames[0]
    if c == 4:
        info.append("Input had transparency; the new alpha was multiplied with it.")
    return out, info, meta


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)
