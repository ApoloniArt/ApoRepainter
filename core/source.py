"""ApoRepainter - where the image comes from (socket first, else a file in ComfyUI's folders).

Pure: no ComfyUI imports. The node passes in `dirs` = {"input": ..., "output": ..., "temp": ...}.
Security: the file name comes from the browser, so it is never trusted. Absolute paths, drive
letters, '..' and anything whose real path lies outside the three folders are refused.
"""
import os
import re

import numpy as np

ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
MAX_SIDE = 16384
MAX_PIXELS = 200_000_000
_ANNOT = re.compile(r"^(.*) \[(input|output|temp)\]$")


class SourceError(ValueError):
    """A problem the user can understand; the message is shown as-is."""


class Source:
    def __init__(self, array, kind, label):
        self.array = array      # (B,H,W,C) float32, 0..1, C = 3 or 4 (numpy or torch)
        self.kind = kind        # "socket" | "file"
        self.label = label      # human-readable, goes into info

    @property
    def shape(self):
        return tuple(self.array.shape)


def split_annotation(name):
    """'cat.png [output]' -> ('cat.png', 'output'); plain names are 'input'."""
    m = _ANNOT.match(name)
    if m:
        return m.group(1), m.group(2)
    return name, "input"


def resolve_input_path(name, dirs):
    if not isinstance(name, str) or not name.strip():
        raise SourceError("Choose an image or connect one.")
    clean, typ = split_annotation(name.strip())
    base_dir = dirs.get(typ)
    if not base_dir:
        raise SourceError("Image folder %r is not available." % typ)
    if (not clean or os.path.isabs(clean) or clean[0] in "/\\" or ":" in clean or "\x00" in clean):
        raise SourceError("That image name is not allowed.")
    parts = re.split(r"[\\/]", clean)
    if any(p == ".." for p in parts):
        raise SourceError("That image name is not allowed.")
    if os.path.splitext(clean)[1].lower() not in ALLOWED_EXT:
        raise SourceError("Unsupported image type (use png, jpg, webp, bmp, tif or gif).")
    base = os.path.realpath(base_dir)
    full = os.path.realpath(os.path.join(base, *parts))
    try:
        inside = os.path.commonpath([base, full]) == base
    except ValueError:  # different drives on Windows
        inside = False
    if not inside:
        raise SourceError("That image name is not allowed.")
    if not os.path.isfile(full):
        raise SourceError("Image file not found: %s" % clean)
    return full


def load_image_file(path):
    """File -> float32 numpy (H,W,C) in 0..1 with C = 3 or 4. First frame only, EXIF
    orientation applied, palette / grey / 16-bit converted."""
    from PIL import Image, ImageOps
    try:
        img = Image.open(path)
        w, h = img.size
        if w > MAX_SIDE or h > MAX_SIDE or w * h > MAX_PIXELS:
            raise SourceError("Image is too large (%dx%d; limit %d px per side, %d MP)."
                              % (w, h, MAX_SIDE, MAX_PIXELS // 1_000_000))
        try:
            img.seek(0)
        except EOFError:
            pass
        img.load()
        img = ImageOps.exif_transpose(img)
    except SourceError:
        raise
    except Exception as e:  # PIL raises many kinds (bomb, truncated, unidentified ...)
        raise SourceError("Could not read the image: %s" % e)
    mode = img.mode
    if mode in ("I;16", "I;16L", "I;16B", "I"):
        a = np.asarray(img).astype(np.float32) / 65535.0
        a = np.clip(a, 0.0, 1.0)
        return np.repeat(a[..., None], 3, axis=2)
    if mode == "F":
        a = np.clip(np.asarray(img).astype(np.float32), 0.0, 1.0)
        return np.repeat(a[..., None], 3, axis=2)
    has_alpha = ("A" in img.getbands()) or (mode == "P" and "transparency" in img.info)
    img = img.convert("RGBA" if has_alpha else "RGB")
    return np.asarray(img).astype(np.float32) / 255.0


def check_tensor(x):
    """Validate an image_in tensor/array; return it (unchanged) or raise SourceError."""
    shp = getattr(x, "shape", None)
    if shp is None or len(shp) != 4:
        raise SourceError("image_in must be an IMAGE (batch, height, width, channels).")
    b, h, w, c = (int(v) for v in shp)
    if c not in (3, 4):
        raise SourceError("image_in has %d channels; ApoRepainter needs 3 (RGB) or 4 (RGBA)." % c)
    if b < 1 or h < 1 or w < 1:
        raise SourceError("image_in is empty.")
    if w > MAX_SIDE or h > MAX_SIDE or w * h > MAX_PIXELS:
        raise SourceError("Image is too large (%dx%d)." % (w, h))
    return x


def resolve_source(image_in, image_name, dirs):
    """Connected socket wins; otherwise the named file; otherwise a clear error."""
    if image_in is not None:
        check_tensor(image_in)
        b, h, w, c = (int(v) for v in image_in.shape)
        return Source(image_in, "socket",
                      "connected image_in (%d x %d, %d channels, batch %d)" % (w, h, c, b))
    path = resolve_input_path(image_name, dirs)
    arr = load_image_file(path)
    h, w, c = arr.shape
    return Source(arr[None, ...], "file", "file %s (%d x %d, %d channels)"
                  % (os.path.basename(path), w, h, c))


def apply_mask(image, mask):
    """Combine a Load-Image style MASK with an image. ComfyUI's MASK convention is 1 = transparent,
    so alpha = 1 - mask (multiplied into any alpha the image already has).

    Returns (image, note). Nothing is changed (and a note says why) when the mask does not fit.
    A Load Image node with no transparency sends an all-zero 64x64 mask: that is ignored quietly."""
    from . import backend as B
    shp = getattr(mask, "shape", None)
    if shp is None or len(shp) not in (2, 3):
        return image, "mask_in ignored: it is not a MASK."
    m = B.to_float32(mask)
    if len(shp) == 2:
        m = m[None, ...]
    b, h, w, c = (int(v) for v in image.shape)
    mb, mh, mw = (int(v) for v in m.shape)
    nothing = float(B.to_numpy(m).max()) <= 0.0       # all zero = fully opaque
    if (mh, mw) != (h, w):
        return image, (None if nothing else "mask_in ignored: it is %d x %d but the image is %d x %d." % (mw, mh, w, h))
    if mb not in (1, b):
        return image, "mask_in ignored: it has %d frames but the image has %d." % (mb, b)
    if nothing and c == 3:
        return image, None                            # nothing to add
    a = B.clip(1.0 - m, 0.0, 1.0) * B.full((b, h, w), 1.0, image)
    if c == 4:
        a = a * image[..., 3]
    out = B.concat([image[..., :3], a[..., None]], -1)
    return out, "mask_in applied (transparent where the mask is 1)."
