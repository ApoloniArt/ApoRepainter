"""ApoRepainter - a tiny array adapter so the SAME production code runs on torch tensors
(inside ComfyUI) and on numpy arrays (in the tests, where torch may be missing).

Only the handful of operations the core needs live here. torch is imported lazily and
only when a torch tensor is actually passed in. No ComfyUI imports.
"""
import numpy as np


def is_torch(x):
    return type(x).__module__.split(".")[0] == "torch"


def _t():
    import torch  # noqa: lazy
    return torch


def to_float32(x):
    if is_torch(x):
        return x.to(_t().float32)
    return np.asarray(x, dtype=np.float32)


def copy(x):
    return x.clone() if is_torch(x) else x.copy()


def full(shape, value, like):
    if is_torch(like):
        return _t().full(tuple(shape), float(value), dtype=_t().float32, device=like.device)
    return np.full(tuple(shape), value, dtype=np.float32)


def clip(x, lo, hi):
    if is_torch(x):
        return x.clamp(min=lo, max=hi)
    return np.clip(x, lo, hi)


def maximum(a, b):
    """element-wise max of two same-type arrays."""
    if is_torch(a):
        return _t().maximum(a, b)
    return np.maximum(a, b)


def where(cond, a, b):
    """a, b: arrays (same type as cond)."""
    if is_torch(cond):
        return _t().where(cond, a, b)
    return np.where(cond, a, b)


def max_last(x):
    """max over the last axis."""
    if is_torch(x):
        return x.amax(dim=-1)
    return x.max(axis=-1)


def concat(parts, axis):
    if is_torch(parts[0]):
        return _t().cat(list(parts), dim=axis)
    return np.concatenate(list(parts), axis=axis)


def median_rows(x):
    """Per-column median of a 2-D (N, C) array. Averages the two middle values for even N,
    exactly like numpy.median (torch.median would take the lower one)."""
    n = x.shape[0]
    if is_torch(x):
        s = _t().sort(x, dim=0).values
    else:
        s = np.sort(x, axis=0)
    if n % 2:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def to_numpy(x):
    if is_torch(x):
        return x.detach().cpu().numpy()
    return np.asarray(x)


def from_numpy_like(arr, like):
    """numpy -> same backend as `like` (torch tensor on like's device, or numpy)."""
    if is_torch(like):
        return _t().from_numpy(np.ascontiguousarray(arr)).to(like.device)
    return arr


def nonzero2(mask):
    """(ys, xs) integer index arrays of the True pixels of a 2-D bool mask."""
    if is_torch(mask):
        ys, xs = mask.nonzero(as_tuple=True)
        return ys, xs
    ys, xs = np.nonzero(mask)
    return ys, xs


def to_float(x):
    """bool/int array -> float32 of the same backend."""
    return x.to(_t().float32) if is_torch(x) else x.astype(np.float32)


def zeros(shape, like):
    return full(shape, 0.0, like)


def take_hw(image, ys, xs):
    """image (B,H,W,C); ys, xs = int64 numpy index arrays -> image[:, ys][:, :, xs] on the same backend."""
    if is_torch(image):
        t = _t()
        yi = t.from_numpy(np.ascontiguousarray(ys.astype(np.int64))).to(image.device)
        xi = t.from_numpy(np.ascontiguousarray(xs.astype(np.int64))).to(image.device)
        return image[:, yi][:, :, xi]
    return image[:, ys][:, :, xs]


def pixel_mask_like(mask2d, like):
    """numpy bool (H,W) -> same backend as `like`."""
    return from_numpy_like(np.ascontiguousarray(mask2d), like)
