"""Erase tool core: rebuild a circular area from its surroundings.

numpy only (no scipy / cv2), CPU, and always on a small window around the circle, so it is fast and
works the same everywhere. Two ways to rebuild the area:

  smooth   harmonic (Laplace) fill solved on an image pyramid, plus optional grain that matches the
           surroundings. Best on gradients, skies, plain walls.
  texture  exemplar fill (Criminisi): copies the best matching patches from the picture itself,
           many patches per round, FFT search. Best on patterns, fabric, foliage, edges.

`auto` picks one with a proxy-hole test: a same-sized circle nearby (whose true pixels we know) is
rebuilt with the smooth method; if that reproduces the real pixels well, smooth is used, else texture.

Everything is deterministic: the random numbers come from a seed made from the image and the marks.
"""
import hashlib
from collections import OrderedDict

import numpy as np

from . import backend as B

PATCH = 9
PROXY_PSNR = 30.0           # smooth is chosen when the proxy hole is rebuilt at least this well (dB)
MAX_FRONT_BATCH = 8         # patches committed per texture round
CACHE_MAX_ENTRIES = 6
CACHE_MAX_BYTES = 256 * 1024 * 1024
_CACHE = OrderedDict()


class Interrupted(Exception):
    pass


def _check_interrupt():
    try:                                                   # only exists inside ComfyUI
        import comfy.model_management as mm
        mm.throw_exception_if_processing_interrupted()
    except ImportError:
        pass


# ---------------------------------------------------------------- small array helpers
def disk(h, w, cx, cy, r, y0=0, x0=0):
    """Boolean disk (centre cx,cy and radius r in full-image pixels) on a window starting at y0,x0."""
    yy = np.arange(y0, y0 + h)[:, None]
    xx = np.arange(x0, x0 + w)[None, :]
    return (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r


def feather_alpha(h, w, cx, cy, r, feather, y0=0, x0=0):
    """1 inside the user's circle (radius r), fading to 0 over `feather` px outside it (analytic)."""
    yy = np.arange(y0, y0 + h)[:, None]
    xx = np.arange(x0, x0 + w)[None, :]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    if feather <= 0:
        return (d <= r).astype(np.float32)
    return np.clip((r + feather - d) / float(feather), 0.0, 1.0).astype(np.float32)


def window_bounds(h, w, cx, cy, reach):
    """Clip the square [c-reach, c+reach] to the image. Returns y0, y1, x0, x1 (end exclusive) or None."""
    x0, x1 = int(max(0, np.floor(cx - reach))), int(min(w, np.ceil(cx + reach) + 1))
    y0, y1 = int(max(0, np.floor(cy - reach))), int(min(h, np.ceil(cy + reach) + 1))
    if x1 <= x0 or y1 <= y0:
        return None
    return y0, y1, x0, x1


def _shift(a, dy, dx, fill=False):
    """a shifted by (dy,dx) with `fill` coming in at the edges."""
    out = np.full_like(a, fill)
    h, w = a.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    if h - abs(dy) > 0 and w - abs(dx) > 0:
        out[yd, xd] = a[ys, xs]
    return out


def dilate(mask, iters=1, eight=True):
    m = mask.copy()
    for _ in range(int(iters)):
        n = m.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)) + (((1, 1), (1, -1), (-1, 1), (-1, -1)) if eight else ()):
            n |= _shift(m, dy, dx)
        m = n
    return m


def _box_sum_valid(a, ps):
    c = np.cumsum(np.cumsum(a.astype(np.float64), 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    return c[ps:, ps:] - c[:-ps, ps:] - c[ps:, :-ps] + c[:-ps, :-ps]


def _box_mean_same(a, ps):
    pad = ps // 2
    s = _box_sum_valid(np.pad(a.astype(np.float64), pad), ps)
    return s / float(ps * ps)


def _blur(a, sigma=1.5):
    """Separable gaussian on (H,W,C) with edge padding."""
    rad = max(1, int(round(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2)
    k /= k.sum()
    out = a.astype(np.float32)
    for axis in (0, 1):
        p = np.pad(out, [(rad, rad) if i == axis else (0, 0) for i in range(out.ndim)], mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, kv in enumerate(k):
            acc += kv * (p[i:i + n] if axis == 0 else p[:, i:i + n])
        out = acc
    return out


# ---------------------------------------------------------------- smooth: harmonic fill on a pyramid
def _jacobi(x, hole, sweeps):
    for _ in range(sweeps):
        p = np.pad(x, ((1, 1), (1, 1), (0, 0)), mode="edge")
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 0.25
        x[hole] = avg[hole]
    return x


def _down(img, hole):
    h, w = hole.shape
    h2, w2 = (h + 1) // 2, (w + 1) // 2
    ph, pw = h2 * 2 - h, w2 * 2 - w
    k = np.pad((~hole).astype(np.float32), ((0, ph), (0, pw)))
    v = np.pad(img * (~hole)[..., None], ((0, ph), (0, pw), (0, 0)))
    ks = k.reshape(h2, 2, w2, 2).sum((1, 3))
    vs = v.reshape(h2, 2, w2, 2, -1).sum((1, 3))
    known = ks > 0
    out = np.where(known[..., None], vs / np.maximum(ks, 1)[..., None], 0).astype(np.float32)
    return out, ~known


def harmonic_fill(img, hole, sweeps=(120, 40, 24)):
    """Laplace fill of `hole` in img (H,W,C float) with every other pixel as boundary. Returns a new array."""
    img = img.astype(np.float32).copy()
    known = ~hole
    if not hole.any():
        return img
    if not known.any():
        return img
    levels = [(img, hole)]
    while min(levels[-1][1].shape) > 24 and levels[-1][1].sum() > 16:
        levels.append(_down(*levels[-1]))
    # coarsest: start from the mean of the known pixels, relax a lot
    top, top_hole = levels[-1]
    if top_hole.any():
        if (~top_hole).any():
            top[top_hole] = top[~top_hole].mean(axis=0)
        _jacobi(top, top_hole, sweeps[0])
    for i in range(len(levels) - 2, -1, -1):
        fine, fine_hole = levels[i]
        up = np.repeat(np.repeat(levels[i + 1][0], 2, axis=0), 2, axis=1)[:fine.shape[0], :fine.shape[1]]
        fine[fine_hole] = up[fine_hole]
        _jacobi(fine, fine_hole, sweeps[1] if i > 0 else sweeps[2])
    return levels[0][0]


def add_grain(fill, ref, hole, ring_w, rng):
    """Add noise inside `hole` so its fine detail has the same strength as the ring around it."""
    ring = dilate(hole, ring_w, eight=False) & ~hole
    if ring.sum() < 8:
        return fill
    hf = (ref - _blur(ref, 1.5))[ring]
    s = hf.std(axis=0)
    n = int(hole.sum())
    out = fill.copy()
    noise = rng.standard_normal((n, fill.shape[2])).astype(np.float32)
    noise[:, 3:] = 0.0                                     # never add grain to alpha
    out[hole] += noise * s
    return out


# ---------------------------------------------------------------- texture: exemplar fill (Criminisi)
def _gradients(gray, known):
    kf = known.astype(np.float32)
    g = np.where(known, gray, 0).astype(np.float32)
    def diff(axis):
        if axis == 1:
            r, l = _shift(g, 0, -1), _shift(g, 0, 1)
            ok = _shift(kf, 0, -1) * _shift(kf, 0, 1) * kf
        else:
            r, l = _shift(g, -1, 0), _shift(g, 1, 0)
            ok = _shift(kf, -1, 0) * _shift(kf, 1, 0) * kf
        return np.where(ok > 0, (r - l) * 0.5, 0)
    return diff(1), diff(0)


def patch_for(R):
    """Bigger circles use bigger patches: fewer searches, still sharp."""
    return 9 if R < 25 else (13 if R < 60 else (21 if R < 110 else (27 if R < 150 else 35)))


def _fast_len(n):
    """Smallest FFT length >= n made only of 2, 3 and 5 (much faster than a prime length)."""
    best = None
    a = 1
    while a < 2 * n:
        b = a
        while b < 2 * n:
            c = b
            while c < 2 * n:
                if c >= n and (best is None or c < best):
                    best = c
                c *= 5
            b *= 3
        a *= 2
    return best


def texture_fill(img, hole, valid_px, rng, patch=PATCH, batch=MAX_FRONT_BATCH):
    """Exemplar fill. img (H,W,C) float32; hole bool (pixels to rebuild); valid_px bool (inside the picture).
    Sources are only taken from pixels that were known from the start. Returns (filled, ok)."""
    H0, W0, C = img.shape
    ps = patch | 1
    pad = ps // 2
    I = np.pad(img.astype(np.float32), ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    valid = np.pad(valid_px, pad)
    hole = np.pad(hole & valid_px, pad)
    H, W = hole.shape
    orig_known = valid & ~hole
    # sources: patches made only of originally known pixels
    src_ok = _box_sum_valid(orig_known.astype(np.float64), ps) > ps * ps - 0.5
    if not src_ok.any():
        return img, False
    S = np.where(orig_known[..., None], I, 0).astype(np.float32)
    FH, FW = _fast_len(H), _fast_len(W)
    FS = [np.fft.rfft2(S[..., c], s=(FH, FW)) for c in range(C)]
    FQ = np.fft.rfft2((S ** 2).sum(axis=2), s=(FH, FW))
    known = orig_known.copy()
    conf = known.astype(np.float64)
    big = np.inf
    guard = 0
    while hole.any() and guard < 20000:
        guard += 1
        _check_interrupt()
        front = hole & dilate(known, 1, eight=True)
        if not front.any():
            break
        gray = I.mean(axis=2)
        gx, gy = _gradients(gray, known)
        kf = known.astype(np.float32)
        mx, my = np.gradient(kf, axis=1), np.gradient(kf, axis=0)
        nrm = np.hypot(mx, my) + 1e-6
        D = np.abs(-gy * mx / nrm + gx * my / nrm) + 1e-3
        Cp = _box_mean_same(conf, ps)
        P = np.where(front, Cp * D, -1.0)
        targets = []
        for _ in range(batch):
            py, px = np.unravel_index(int(np.argmax(P)), P.shape)
            if P[py, px] < 0:
                break
            targets.append((py, px))
            P[max(0, py - ps):py + ps + 1, max(0, px - ps):px + ps + 1] = -1.0
        for (py, px) in targets:
            ty0, tx0 = py - pad, px - pad
            ty0 = min(max(ty0, 0), H - ps); tx0 = min(max(tx0, 0), W - ps)
            T = I[ty0:ty0 + ps, tx0:tx0 + ps]
            Mk = (known & valid)[ty0:ty0 + ps, tx0:tx0 + ps].astype(np.float32)
            Mt = np.zeros((FH, FW), np.float32); Mt[:ps, :ps] = Mk
            FM = np.fft.rfft2(Mt)
            acc = FQ * np.conj(FM)
            t1 = 0.0
            for c in range(C):
                Tc = np.zeros((FH, FW), np.float32); Tc[:ps, :ps] = Mk * T[..., c]
                acc = acc - 2.0 * FS[c] * np.conj(np.fft.rfft2(Tc))
                t1 += float((Mk * T[..., c] ** 2).sum())
            ssd = np.fft.irfft2(acc, s=(FH, FW))[:H - ps + 1, :W - ps + 1] + t1
            ssd = np.where(src_ok, ssd, big)
            ssd = ssd + rng.random(ssd.shape) * 1e-9
            qy, qx = np.unravel_index(int(np.argmin(ssd)), ssd.shape)
            if not np.isfinite(ssd[qy, qx]):
                continue
            src = I[qy:qy + ps, qx:qx + ps]
            fillm = hole[ty0:ty0 + ps, tx0:tx0 + ps]
            tgt = I[ty0:ty0 + ps, tx0:tx0 + ps]
            tgt[fillm] = src[fillm]
            conf[ty0:ty0 + ps, tx0:tx0 + ps][fillm] = Cp[py, px]
            known[ty0:ty0 + ps, tx0:tx0 + ps] |= fillm
            hole[ty0:ty0 + ps, tx0:tx0 + ps] &= ~fillm
    out = I[pad:pad + H0, pad:pad + W0]
    return out.astype(np.float32), not hole[pad:pad + H0, pad:pad + W0].any()


# ---------------------------------------------------------------- one erase mark
def _psnr(a, b):
    d = float(((a - b) ** 2).mean())
    return 10.0 * np.log10(1.0 / max(d, 1e-12))


def _ring_w(r):
    return max(12, int(0.5 * r))


def _smooth_window(img, cx, cy, R, ring):
    wb = window_bounds(img.shape[0], img.shape[1], cx, cy, R + ring + 2)
    return wb


def _proxy_spots(img, cx, cy, r, feather):
    """Up to 4 same-sized circles next to the target (their true pixels are known), none overlapping it."""
    H, W = img.shape[:2]
    R = r + feather
    ring = _ring_w(r)
    d = 2 * R + ring + 4
    spots = []
    for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
        px, py = cx + dx, cy + dy
        if px - R - ring >= 0 and py - R - ring >= 0 and px + R + ring < W and py + R + ring < H:
            spots.append((px, py))
    return spots


def _proxy_one(img, cx, cy, px, py, r, feather, method):
    """Rebuild the proxy circle with `method`; the real target circle stays hidden. Returns PSNR (dB)."""
    H, W = img.shape[:2]
    R = r + feather
    ring = _ring_w(r)
    margin = max(3 * patch_for(R), int((1.5 if R < 60 else (0.7 if R < 150 else 0.5)) * R)) if method == "texture" else ring + 2
    y0, y1, x0, x1 = window_bounds(H, W, px, py, R + margin)
    win = img[y0:y1, x0:x1]
    proxy = disk(y1 - y0, x1 - x0, px, py, R, y0, x0)
    hidden = proxy | disk(y1 - y0, x1 - x0, cx, cy, R, y0, x0)
    if method == "texture":
        filled, ok = texture_fill(win, hidden, np.ones(hidden.shape, bool), np.random.default_rng(0), patch=patch_for(R))
        if not ok:
            return 0.0
    else:
        filled = harmonic_fill(win, hidden)
    return _psnr(filled[proxy], win[proxy])


TEXTURE_PROXY_MAX_R = 110      # above this, testing texture on the proxy is too slow; the smooth test alone decides
TEXTURE_MARGIN_DB = 3.0        # texture must beat smooth by this much on the proxy to be chosen


def choose_method(img, cx, cy, r, feather):
    """auto: smooth if it rebuilds a nearby same-sized spot well; otherwise whichever of smooth / texture rebuilds
    that spot better (texture has to win clearly, because on hard-edged art it can tear)."""
    spots = _proxy_spots(img, cx, cy, r, feather)
    if not spots:
        return "smooth", "auto -> smooth (no room for a proxy test)"
    ps = [_proxy_one(img, cx, cy, px, py, r, feather, "smooth") for px, py in spots]
    p_s = float(np.median(ps))
    if p_s >= PROXY_PSNR:
        return "smooth", "auto -> smooth (proxy %.1f dB)" % p_s
    R = r + feather
    if R > TEXTURE_PROXY_MAX_R:
        return "texture", "auto -> texture (smooth proxy %.1f dB)" % p_s
    pt = [_proxy_one(img, cx, cy, px, py, r, feather, "texture") for px, py in spots[:2]]
    p_t = float(np.median(pt))
    p_s2 = float(np.median(ps[:2]))
    if p_t >= p_s2 + TEXTURE_MARGIN_DB:
        return "texture", "auto -> texture (proxy %.1f dB vs smooth %.1f dB)" % (p_t, p_s2)
    return "smooth", "auto -> smooth (proxy %.1f dB vs texture %.1f dB)" % (p_s2, p_t)


def erase_one(img, cx, cy, r, method, feather, grain, rng):
    """Rebuild the circle in img (H,W,C float32, modified in place). Returns a short text."""
    H, W = img.shape[:2]
    R = r + max(0, feather)
    ring = _ring_w(r)
    msg = method
    if method == "auto":
        method, msg = choose_method(img, cx, cy, r, feather)
    margin = max(3 * patch_for(R), int((1.5 if R < 60 else (0.7 if R < 150 else 0.5)) * R)) if method == "texture" else ring + 2
    wb = window_bounds(H, W, cx, cy, R + margin)
    if wb is None:
        return "circle is outside the picture"
    y0, y1, x0, x1 = wb
    win = img[y0:y1, x0:x1].copy()
    hole = disk(y1 - y0, x1 - x0, cx, cy, R, y0, x0)
    if not hole.any():
        return "circle is outside the picture"
    if hole.all():
        return "circle covers the whole picture: nothing to copy from"
    if method == "texture":
        filled, ok = texture_fill(win, hole, np.ones(hole.shape, bool), rng, patch=patch_for(R))
        if not ok:
            filled = harmonic_fill(win, hole)
            msg += " (texture could not finish, used smooth)"
    else:
        filled = harmonic_fill(win, hole)
        if grain:
            filled = add_grain(filled, win, hole, ring, rng)
    a = feather_alpha(y1 - y0, x1 - x0, cx, cy, r, feather, y0, x0)[..., None]
    a = a * hole[..., None] if feather <= 0 else a * dilate(hole, 1)[..., None]
    out = win * (1.0 - a) + np.clip(filled, 0.0, 1.0) * a
    img[y0:y1, x0:x1] = np.clip(out, 0.0, 1.0)
    return msg


# ---------------------------------------------------------------- the whole list of marks
def _img_key(frame):
    h = hashlib.blake2b(digest_size=10)
    h.update(np.ascontiguousarray(frame).tobytes())
    h.update(repr(frame.shape).encode())
    return h.hexdigest()


def _seed(key, k):
    return int(hashlib.blake2b((key + ":%d" % k).encode(), digest_size=4).hexdigest(), 16)


def _cache_get(key):
    v = _CACHE.get(key)
    if v is not None:
        _CACHE.move_to_end(key)
    return v


def _cache_put(key, arr):
    if arr.nbytes > CACHE_MAX_BYTES // 2:
        return
    _CACHE[key] = arr
    _CACHE.move_to_end(key)
    while len(_CACHE) > CACHE_MAX_ENTRIES or sum(v.nbytes for v in _CACHE.values()) > CACHE_MAX_BYTES:
        _CACHE.popitem(last=False)


def clear_cache():
    _CACHE.clear()


def apply_erase(image, params, use_cache=True):
    """image (B,H,W,C) float32 0..1 (numpy or torch). Returns (image_out, info_lines, meta)."""
    ops = params.get("ops") or []
    info, meta = [], {"erase": {"marks": len(ops), "applied": 0}}
    if not ops:
        info.append("Erase: no marks yet. Draw a circle in the editor and press Erase.")
        return image, info, meta
    b, h, w, c = (int(v) for v in image.shape)
    sw, sh = params.get("ops_src") or (0, 0)
    if (sw, sh) != (0, 0) and (sw, sh) != (w, h):
        info.append("Erase marks were made on a %d x %d picture but this one is %d x %d, so they were skipped. "
                    "Open the editor and use Re-scale marks." % (sw, sh, w, h))
        meta["erase"]["skipped"] = True
        return image, info, meta
    arr = np.ascontiguousarray(B.to_numpy(image), dtype=np.float32)
    feather = int(params.get("erase_feather", 6))
    grain = bool(params.get("erase_grain", True))
    default_m = params.get("erase_method", "auto")
    base = _img_key(arr[0]) + "|%d|%d|%s" % (feather, int(grain), arr.shape)
    keys, k_done, cur = [], 0, None
    for i, op in enumerate(ops):
        base += "|%s:%d:%d:%d" % (op.get("m") or default_m, op["cx"], op["cy"], op["r"])
        keys.append(base)
    if use_cache:
        for i in range(len(ops), 0, -1):
            hit = _cache_get(keys[i - 1])
            if hit is not None:
                cur, k_done = hit, i
                break
    if cur is None:
        cur = arr.copy()
    else:
        cur = cur.copy()
    notes = []
    for i in range(k_done, len(ops)):
        op = ops[i]
        m = op.get("m") or default_m
        seed = _seed(keys[i], i)
        for f in range(b):
            rng = np.random.default_rng(seed + f)
            msg = erase_one(cur[f], op["cx"], op["cy"], op["r"], m, feather, grain, rng)
            if f == 0:
                notes.append("mark %d (%d,%d r%d): %s" % (i + 1, op["cx"], op["cy"], op["r"], msg))
        if use_cache:
            _cache_put(keys[i], cur.copy())
    meta["erase"]["applied"] = len(ops)
    info.append("Erase: %d mark%s applied." % (len(ops), "" if len(ops) == 1 else "s"))
    info.extend(notes[-8:])
    return B.from_numpy_like(cur, image), info, meta
