"""ApoRepainter - the logic behind the editor's live preview, with NO web framework in it so it can be tested.

render_preview(payload, dirs) runs the SAME pipeline.run_tool the workflow uses (preview == output) on the
chosen source and returns PNG bytes plus headers. detect_background(payload, dirs) auto-detects the colour.
The aiohttp routes in nodes/server.py are thin wrappers around these functions.
"""
import hashlib
import io
import json
import re

import numpy as np

from . import params as P
from . import backend as B
from . import pipeline, source, color_alpha

SRC_ID_RE = re.compile(r"^[0-9a-f]{20}$")
MAX_BODY_BYTES = 1_000_000
DEFAULT_DISPLAY_MAX = 2048


class PreviewError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def temp_name(src_id):
    return "aporepainter_%s.png" % src_id


def make_src_id(arr):
    """20 hex chars from the first frame's 8-bit bytes + shape (the socket image's identity)."""
    a = to_uint8(arr[0])
    h = hashlib.sha1()
    h.update(("%dx%dx%d" % a.shape).encode("ascii"))
    h.update(a.tobytes())
    return h.hexdigest()[:20]


def to_uint8(a):
    a = np.asarray(a, dtype=np.float32)
    return np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)


def encode_png(a):
    """(H,W,3|4) float 0..1 -> PNG bytes."""
    from PIL import Image
    u = to_uint8(a)
    im = Image.fromarray(u, "RGBA" if u.shape[2] == 4 else "RGB")
    buf = io.BytesIO()
    im.save(buf, format="PNG", compress_level=3)
    return buf.getvalue()


def save_temp_source(image, temp_dir):
    """Store the first frame of a socket image in ComfyUI's temp folder; returns src_id (or None on failure)."""
    import os
    try:
        arr = B.to_numpy(image)
        src_id = make_src_id(arr)
        path = os.path.join(temp_dir, temp_name(src_id))
        if not os.path.isfile(path):
            with open(path, "wb") as f:
                f.write(encode_png(arr[0]))
        return src_id
    except Exception:
        return None


def descriptor_to_name(desc):
    """{"kind":"file","name":..,"subfolder":..,"type":..} or {"kind":"temp","id":..} -> annotated name for source.py."""
    if not isinstance(desc, dict):
        raise PreviewError("Missing image source.")
    kind = desc.get("kind")
    if kind == "temp":
        src_id = desc.get("id")
        if not isinstance(src_id, str) or not SRC_ID_RE.match(src_id):
            raise PreviewError("Bad source id.")
        return "%s [temp]" % temp_name(src_id)
    if kind == "file":
        name = desc.get("name")
        if not isinstance(name, str) or not name.strip():
            raise PreviewError("Choose an image first.")
        sub = desc.get("subfolder")
        sub = sub if isinstance(sub, str) else ""
        typ = desc.get("type")
        typ = typ if typ in ("input", "output", "temp") else "input"
        full = (sub.strip("/\\") + "/" + name) if sub.strip("/\\") else name
        return "%s [%s]" % (full, typ)
    raise PreviewError("Unknown image source.")


def load_source(desc, dirs):
    name = descriptor_to_name(desc)
    try:
        return source.resolve_source(None, name, dirs)
    except source.SourceError as e:
        raise PreviewError(str(e), 404 if "not found" in str(e) else 400)


def parse_body(raw_bytes):
    if raw_bytes is None or len(raw_bytes) > MAX_BODY_BYTES:
        raise PreviewError("Request too large.", 413)
    try:
        data = json.loads(raw_bytes.decode("utf-8") or "{}")
    except Exception:
        raise PreviewError("Request was not valid JSON.")
    if not isinstance(data, dict):
        raise PreviewError("Request must be a JSON object.")
    return data


def _display_max(v):
    try:
        n = int(v)
    except Exception:
        return DEFAULT_DISPLAY_MAX
    return max(256, min(4096, n))


def render_preview(payload, dirs):
    """-> (png_bytes, headers dict). Raises PreviewError."""
    if not isinstance(payload, dict):
        raise PreviewError("Bad request.")
    src = load_source(payload.get("src"), dirs)
    state = payload.get("state")
    params, notes = P.parse_params(state if isinstance(state, dict) else {})
    try:
        res = pipeline.run_tool(src.array, params, "", notes)
    except Exception as e:                                   # never crash the server; the editor shows the message
        raise PreviewError("Preview failed: %s" % e, 500)
    out = np.asarray(res.image[0], dtype=np.float32)
    h, w = int(out.shape[0]), int(out.shape[1])
    dmax = _display_max(payload.get("display_max"))
    scale = 1.0
    body_arr = out
    if max(h, w) > dmax:
        from PIL import Image
        scale = dmax / float(max(h, w))
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        u = to_uint8(out)
        im = Image.fromarray(u, "RGBA" if u.shape[2] == 4 else "RGB").resize((nw, nh), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", compress_level=3)
        png = buf.getvalue()
    else:
        png = encode_png(body_arr)
    meta = dict(res.meta)
    meta.update({"w": w, "h": h, "src_w": int(src.array.shape[2]), "src_h": int(src.array.shape[1])})
    info = " | ".join(res.info)
    headers = {
        "X-Apo-Size": "%dx%d" % (w, h),
        "X-Apo-Scale": "%.6f" % scale,
        "X-Apo-Info": info.encode("ascii", "replace").decode("ascii")[:900],
        "X-Apo-Meta": json.dumps(meta, separators=(",", ":"), default=lambda o: None),
    }
    return png, headers


def detect_background(payload, dirs):
    """-> dict(bg, rgb, confidence). Raises PreviewError."""
    src = load_source(payload.get("src") if isinstance(payload, dict) else None, dirs)
    frame = np.asarray(src.array[0][..., :3], dtype=np.float32)
    bg, conf = color_alpha.estimate_background(frame)
    rgb = [int(round(v)) for v in bg]
    return {"bg": P.to_hex(rgb), "rgb": rgb, "confidence": round(float(conf), 4)}
