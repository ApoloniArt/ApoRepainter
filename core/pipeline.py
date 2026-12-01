"""ApoRepainter - the ONE code path for a run: run_tool(image, params) -> Result.

The workflow run and (from M2) the live preview both call this, so preview == output.
Exactly one tool runs per call (params["tool"]). No ComfyUI imports; works on torch or numpy.

STATUS: all three tools work (background, erase, crop).
"""
from . import backend as B
from . import color_alpha, crop, erase


class Result:
    def __init__(self, image, image_rgb, mask, info, meta=None):
        self.image = image          # (B,H,W,3|4)
        self.image_rgb = image_rgb  # (B,H,W,3)
        self.mask = mask            # (B,H,W)
        self.info = info            # list[str]
        self.meta = meta or {}


def finish(image, params, info, meta=None):
    """Build image_rgb and mask from an (B,H,W,3|4) image, honouring invert_mask."""
    b, h, w, c = (int(v) for v in image.shape)
    rgb = B.copy(image[..., :3])        # own memory: never a view that a later node could change
    mask = B.copy(image[..., 3]) if c == 4 else B.full((b, h, w), 1.0, image)
    if params.get("invert_mask"):
        mask = 1.0 - mask
    return Result(image, rgb, mask, info, meta)


IMPLEMENTED = {"background": True, "erase": True, "crop": True}


def run_tool(image, params, source_label="", notes=None):
    """image: (B,H,W,3|4) float32 0..1 (torch or numpy)."""
    info = []
    if source_label:
        info.append("Source: " + source_label + ".")
    tool = params["tool"]
    info.append("Tool: %s." % tool)
    out = image
    meta = {}
    if tool == "background":
        out, bg_info, meta = color_alpha.remove_background(image, params)
        info.extend(bg_info)
    if tool == "erase":
        out, erase_info, meta = erase.apply_erase(image, params)
        info.extend(erase_info)
    if tool == "crop":
        out, crop_info, g = crop.apply_crop(image, params)
        info.extend(crop_info)
        meta = {"crop": {k: g[k] for k in ("w2", "h2", "left", "top", "right", "bottom")}}
    if not IMPLEMENTED.get(tool):
        info.append("The %s tool is not built yet in this version; the image was passed through unchanged." % tool)
    for n in (notes or []):
        info.append(n)
    b, h, w, c = (int(v) for v in out.shape)
    meta.update({"w": w, "h": h, "channels": c, "tool": tool})
    return finish(out, params, info, meta)
