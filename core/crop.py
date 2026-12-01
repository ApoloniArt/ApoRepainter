"""ApoRepainter - Tool 3: crop to an exact size (and extend outward). Pure logic, torch or numpy.

W2 = W - left - right ; H2 = H - top - bottom   (every side may be negative = extend outward)
out[y, x] = src[y + top, x + left]               (pixels that fall outside the source are 'fill')
No ComfyUI imports. The same geometry is mirrored in web/aporepainter_editor.js (a test compares them).
"""
import numpy as np

from . import backend as B

MAX_SIDE = 16384
MAX_PIXELS = 200 * 1000 * 1000
ANCHORS = ("tl", "t", "tr", "l", "c", "r", "bl", "b", "br")


def geometry(w, h, left, top, right, bottom):
    """-> dict(w2, h2, left, top, right, bottom, clamped). Values are ints; the result is never smaller
    than 1x1 (the right / bottom value is pulled back if needed)."""
    w, h = int(w), int(h)
    left, top, right, bottom = int(left), int(top), int(right), int(bottom)
    clamped = False
    w2 = w - left - right
    if w2 < 1:
        right = w - left - 1
        w2 = 1
        clamped = True
    h2 = h - top - bottom
    if h2 < 1:
        bottom = h - top - 1
        h2 = 1
        clamped = True
    return dict(w2=w2, h2=h2, left=left, top=top, right=right, bottom=bottom, clamped=clamped)


def content_box(alpha, pad=12, threshold=0.5):
    """alpha: (H,W) or (B,H,W) numpy-able, 0..1. Bounding box of alpha > threshold, grown by pad and kept inside
    the image (like the reference crop_to_alpha) -> (left, top, right, bottom) crop values, or None if nothing is opaque."""
    a = B.to_numpy(alpha)
    if a.ndim == 3:
        a = a.max(axis=0)                    # union over a batch
    ys, xs = np.nonzero(a > threshold)
    if ys.size == 0:
        return None
    h, w = a.shape
    y0, y1 = max(int(ys.min()) - pad, 0), min(int(ys.max()) + pad + 1, h)
    x0, x1 = max(int(xs.min()) - pad, 0), min(int(xs.max()) + pad + 1, w)
    return (x0, y0, w - x1, h - y1)


def _axis(n, target, near, far):
    """crop values for one axis. n = size, target = wanted size, near/far = which sides absorb the change."""
    d = n - target                            # >0 cut, <0 extend
    a = abs(d)
    sign = 1 if d >= 0 else -1
    if near and far:                          # centre: the extra pixel goes to the right / bottom
        first = a // 2
        return sign * first, sign * (a - first)
    if near:                                  # anchor at left/top: the right/bottom side absorbs it all
        return 0, d
    return d, 0                               # anchor at right/bottom: the left/top side absorbs it


def exact_size_values(w, h, target_w, target_h, anchor="c"):
    """The four crop values that turn a w x h image into target_w x target_h with the given 9-grid anchor
    (tl t tr / l c r / bl b br). Odd differences with a centred axis put the extra pixel on the right / bottom."""
    anchor = anchor if anchor in ANCHORS else "c"
    row = "near" if anchor in ("tl", "t", "tr") else "far" if anchor in ("bl", "b", "br") else "mid"
    col = "near" if anchor in ("tl", "l", "bl") else "far" if anchor in ("tr", "r", "br") else "mid"
    left, right = _axis(int(w), int(target_w), col in ("near", "mid"), col in ("far", "mid"))
    top, bottom = _axis(int(h), int(target_h), row in ("near", "mid"), row in ("far", "mid"))
    return dict(left=left, top=top, right=right, bottom=bottom)


def snap_dimension(n, multiple):
    """Round a size to the nearest multiple (never below one multiple). Ties round up."""
    m = max(int(multiple), 1)
    if m == 1:
        return int(n)
    return max(m, int((int(n) + m // 2) // m * m))


def apply_crop(image, params, notes=None):
    """image (B,H,W,3|4) float32 0..1 (torch or numpy) -> (out, info list, meta dict). Same crop for every frame."""
    info = []
    b, h, w, c = (int(v) for v in image.shape)
    left, top, right, bottom = (params["crop_left"], params["crop_top"], params["crop_right"], params["crop_bottom"])
    if params["crop_mode"] == "content":
        if c < 4:
            info.append("Crop to content needs transparency: this image has none, so it was left unchanged. "
                        "Run the Background tool first.")
            return image, info, dict(w2=w, h2=h, left=0, top=0, right=0, bottom=0)
        box = content_box(image[..., 3], int(params["content_pad"]))
        if box is None:
            info.append("Crop to content found nothing opaque, so the image was left unchanged.")
            return image, info, dict(w2=w, h2=h, left=0, top=0, right=0, bottom=0)
        left, top, right, bottom = box
    g = geometry(w, h, left, top, right, bottom)
    if g["clamped"]:
        info.append("The crop was larger than the image; it was limited to keep at least 1 pixel.")
    w2, h2 = g["w2"], g["h2"]
    if w2 > MAX_SIDE or h2 > MAX_SIDE or w2 * h2 > MAX_PIXELS:
        info.append("The cropped size %d x %d is too large (limit %d px per side); the image was left unchanged."
                    % (w2, h2, MAX_SIDE))
        return image, info, dict(w2=w, h2=h, left=0, top=0, right=0, bottom=0)
    left, top = g["left"], g["top"]
    if (w2, h2, left, top) == (w, h, 0, 0):
        info.append("Crop: no change (all four values are 0).")
        return image, info, g
    xs = np.arange(w2, dtype=np.int64) + left            # source column of every output column
    ys = np.arange(h2, dtype=np.int64) + top
    inside_x, inside_y = (xs >= 0) & (xs < w), (ys >= 0) & (ys < h)
    outside = not (inside_x.all() and inside_y.all())
    out = B.take_hw(image, np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1))     # replicate gives edge colour everywhere
    if outside:
        inside = B.pixel_mask_like(inside_y[:, None] & inside_x[None, :], image)[None, :, :, None]
        fill = params["outward_fill"]
        if not inside_x.any() or not inside_y.any():
            info.append("The crop window contains no pixels of the source: the result is only fill.")
        if fill in ("colour", "background"):
            if fill == "colour":
                rgb = [v / 255.0 for v in params["fill_rgb"]]      # params hold 0..255
            else:
                from . import color_alpha
                bg, _ = color_alpha.estimate_background(image[0, ..., :3])
                rgb = [v / 255.0 for v in bg]
            col = B.full((b, h2, w2, 3), 0.0, image)
            col = B.concat([col[..., :1] + float(rgb[0]), col[..., 1:2] + float(rgb[1]), col[..., 2:3] + float(rgb[2])], -1)
            rgb_out = B.where(inside, out[..., :3], col)
            if c == 4:
                out = B.concat([rgb_out, B.where(inside[..., :1], out[..., 3:4], B.full((b, h2, w2, 1), 1.0, image))], -1)
            else:
                out = rgb_out
        elif fill == "transparent":
            alpha = out[..., 3:4] if c == 4 else B.full((b, h2, w2, 1), 1.0, image)
            alpha = B.where(inside[..., :1], alpha, B.full((b, h2, w2, 1), 0.0, image))
            out = B.concat([out[..., :3], alpha], -1)
        # "edge": replicated pixels as they are
        info.append("Crop: the added outer area is filled with '%s'." % fill)
    out = B.copy(out)
    info.append("Crop: %d x %d -> %d x %d (left %d, top %d, right %d, bottom %d)." % (
        w, h, w2, h2, g["left"], g["top"], g["right"], g["bottom"]))
    return out, info, g
