"""ApoRepainter - the ComfyUI node class (thin: all logic lives in core/)."""
import hashlib
import os

from ..core import backend as B
from ..core import params as P
from ..core import pipeline, preview, source, specs
from . import server

try:  # only present inside ComfyUI
    import folder_paths
except Exception:  # pragma: no cover
    folder_paths = None


def _dirs():
    if folder_paths is None:
        return {}
    d = {}
    for typ, fn in (("input", "get_input_directory"), ("output", "get_output_directory"),
                    ("temp", "get_temp_directory")):
        try:
            d[typ] = getattr(folder_paths, fn)()
        except Exception:
            pass
    return d


def _input_files():
    d = _dirs().get("input")
    files = []
    if d and os.path.isdir(d):
        files = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f))]
        if folder_paths is not None and hasattr(folder_paths, "filter_files_content_types"):
            try:
                files = folder_paths.filter_files_content_types(files, ["image"])
            except Exception:
                pass
    return sorted(files)


def _to_backend(arr):
    """numpy -> torch tensor when torch is available (so one backend is used in ComfyUI)."""
    try:
        import torch
        return torch.from_numpy(arr)
    except Exception:
        return arr


try:                                    # routes for the editor; skipped quietly outside ComfyUI
    server.register(_dirs)
except Exception:  # pragma: no cover
    pass


class ApoRepainter:
    CATEGORY = "ApoRepainter"
    FUNCTION = "run"
    # True so the node also runs when its outputs are not wired (needed for the editor to
    # receive a socket image, like Preview Image).
    OUTPUT_NODE = True
    RETURN_TYPES = ("IMAGE", "IMAGE", "MASK", "STRING")
    RETURN_NAMES = tuple(o[0] for o in specs.OUTPUTS)

    @classmethod
    def INPUT_TYPES(cls):
        # ALL widgets must be in "required" (ComfyUI's frontend appends the upload button
        # after the last required widget; keeping it last avoids a saved-value shift).
        req = {"image": (_input_files(), {"image_upload": True, "tooltip": specs.IMAGE_WIDGET["tip"]})}
        for s in specs.SPECS:
            req[s["name"]] = specs.comfy_input(s)
        return {"required": req,
                "optional": {"image_in": ("IMAGE", {"tooltip": specs.IMAGE_IN_TIP}),
                             "mask_in": ("MASK", {"tooltip": specs.MASK_IN_TIP})}}

    @classmethod
    def VALIDATE_INPUTS(cls, image=None):
        # Taking `image` here switches off ComfyUI's "Value not in list" check for it, so a
        # missing/empty file list does not block a run that uses the image_in socket. The
        # real check (clear message) happens in run().
        return True

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        """Re-run when the chosen file's content changes (only when no socket is connected)."""
        if "image_in" in kwargs:
            return ""
        try:
            path = source.resolve_input_path(kwargs.get("image"), _dirs())
            h = hashlib.sha256()
            with open(path, "rb") as f:
                h.update(f.read())
            return h.hexdigest()
        except Exception:
            return "missing"

    def run(self, image=None, image_in=None, mask_in=None, **widgets):
        params, notes = P.parse_params(widgets)
        src = source.resolve_source(image_in, image, _dirs())
        arr = src.array
        if mask_in is not None:
            if src.kind == "socket":
                arr, note = source.apply_mask(arr, mask_in)
                if note:
                    notes = list(notes or []) + [note]
            else:
                notes = list(notes or []) + ["mask_in ignored: connect image_in as well (the mask belongs to that image)."]
        if src.kind == "file":
            arr = _to_backend(arr)
        arr = B.to_float32(arr)
        res = pipeline.run_tool(arr, params, src.label, notes)
        info = "\n".join(res.info)
        meta = dict(res.meta)
        meta["source"] = src.kind
        if src.kind == "socket":
            # the editor can only show a socket image after a run: keep it in ComfyUI's temp folder
            tmp = _dirs().get("temp")
            sid = preview.save_temp_source(arr, tmp) if tmp and os.path.isdir(tmp) else None
            if sid:
                meta["src_id"] = sid
        return {"ui": {"aporepainter": [meta]},
                "result": (res.image, res.image_rgb, res.mask, info)}
