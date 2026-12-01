"""
ApoRepainter - REFERENCE implementation of the colour-to-alpha core (numpy).

This is a verified reference prototype, NOT production code. The production version must
reproduce the same maths in torch (same results within 1/255), keep this file's public
function names in core/color_alpha.py, and pass tests/golden_vectors.json.

Verified 2026-11-20 on Ideogram 4 logo images (2400x720, near-white background):
clean edges, no halo, letter counters (holes) fully transparent, 0 isolated specks.
"""
import numpy as np

HEADROOM_GUARD = 24      # ignore a direction when the background channel has < this many levels of headroom
DEFAULT_TOLERANCE = 0.05 # noise floor: alpha below this becomes 0   (UI: Tolerance slider, 0..100 -> 0..0.30)
DEFAULT_SNAP = 0.95      # alpha above this becomes 1                  (UI: Solid threshold)


def estimate_background(rgb, border=24):
    """Auto-detect: per-channel median of a border ring of `border` px.
    Returns (bg_rgb float[3], confidence 0..1).
    confidence = fraction of ring pixels within 12 levels (max channel) of the median."""
    a = rgb.astype(np.float64)
    b = min(border, a.shape[0] // 4 or 1, a.shape[1] // 4 or 1)
    ring = np.concatenate([a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3),
                           a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)])
    med = np.median(ring, axis=0)
    conf = float((np.abs(ring - med).max(axis=1) <= 12).mean())
    return med, conf


def color_to_alpha(rgb, bg, direction="auto", tolerance=DEFAULT_TOLERANCE, snap=DEFAULT_SNAP,
                   headroom_guard=HEADROOM_GUARD, decontaminate=True):
    """rgb: HxWx3 array 0..255. bg: (r,g,b) 0..255.
    Returns (fg_rgb float HxWx3 0..255 'straight' colour, alpha float HxW 0..1).

    Maths (per channel c, background b):
        darker  : (b - c) / b            when c < b   (needs b >= headroom_guard)
        lighter : (c - b) / (255 - b)    when c > b   (needs 255 - b >= headroom_guard)
        alpha_raw = max over channels
        alpha     = clip((alpha_raw - tolerance) / (snap - tolerance), 0, 1)
        fg        = b + (c - b) / alpha_raw          (un-mix the background; clipped 0..255)
    direction: "auto" | "both" | "darker" | "lighter"
        auto -> the headroom guard decides per channel (near-white bg => darker only,
                near-black bg => lighter only, saturated/mid bg => both).
    """
    a = rgb.astype(np.float64)
    b = np.asarray(bg, dtype=np.float64).reshape(1, 1, 3)
    dark_room = b                      # levels available below the background
    light_room = 255.0 - b             # levels available above the background
    use_dark = np.ones_like(b, dtype=bool)
    use_light = np.ones_like(b, dtype=bool)
    if direction in ("auto", "both"):
        if direction == "auto":
            use_dark = dark_room >= headroom_guard
            use_light = light_room >= headroom_guard
    elif direction == "darker":
        use_light = np.zeros_like(use_light)
    elif direction == "lighter":
        use_dark = np.zeros_like(use_dark)
    else:
        raise ValueError(direction)
    dark = np.clip(b - a, 0, None) / np.maximum(dark_room, 1.0)
    light = np.clip(a - b, 0, None) / np.maximum(light_room, 1.0)
    ach = np.maximum(np.where(use_dark, dark, 0.0), np.where(use_light, light, 0.0))
    raw = np.clip(ach.max(axis=2), 0.0, 1.0)
    span = max(snap - tolerance, 1e-6)
    alpha = np.clip((raw - tolerance) / span, 0.0, 1.0)
    if decontaminate:
        fg = np.clip(b + (a - b) / np.maximum(raw, 1e-3)[..., None], 0.0, 255.0)
        fg = np.where((raw <= 1e-3)[..., None], a, fg)
    else:
        fg = a.copy()
    return fg, alpha


def border_connected_only(alpha, threshold=0.5):
    """scope='border-connected': only background that is connected to the image border is removed;
    enclosed background-coloured regions (e.g. a white eye inside a subject) are kept opaque.
    Returns a new alpha. (Reference uses scipy; production must not require scipy:
    use iterative max-pool flood fill in torch.)"""
    from scipy import ndimage as ndi
    bgish = alpha < threshold
    lab, n = ndi.label(bgish)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    border = border[border != 0]
    keep_bg = np.isin(lab, border)
    out = alpha.copy()
    out[bgish & ~keep_bg] = 1.0
    return out


def crop_to_alpha(rgba, alpha_threshold=0.5, pad=12):
    ys, xs = np.where(rgba[..., 3] > alpha_threshold * 255)
    if len(ys) == 0:
        return rgba
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, rgba.shape[0])
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, rgba.shape[1])
    return rgba[y0:y1, x0:x1]
