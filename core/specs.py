"""ApoRepainter - the ONE list that describes every widget.

INPUT_TYPES, validation (params.py), the generated docs/widget-reference.md and the
tests are all driven from SPECS, so they cannot drift apart.

RULES (hard-won, see the house notes):
  * ComfyUI saves widget values BY POSITION. New widgets go at the END of SPECS,
    never in the middle, and must default to the old behaviour.
  * After any change here run  tools/regenerate_docs.py  (a test fails with
    "out of date" if the shipped docs/widget-reference.md differs).
No ComfyUI or torch imports here: this file is pure data.
"""

TOOLS = ("background", "erase", "crop")

# kind: combo | float | int | bool | string
# group: which tool uses the widget ("common" = every run)
SPECS = [
    dict(name="tool", kind="combo", default="background", options=("background", "erase", "crop"),
         group="common",
         tip="Which single tool this run applies. The other tools' settings are kept but ignored. "
             "Chain several ApoRepainter nodes to combine steps."),
    # ---- Background ----
    dict(name="bg_mode", kind="combo", default="auto", options=("auto", "manual"), group="background",
         tip="auto = detect the background colour from the image border; manual = use bg_color."),
    dict(name="bg_color", kind="string", default="#ffffff", multiline=False, group="background",
         tip="Background colour as #rrggbb (or #rgb). The eyedropper writes it; in auto mode it shows the detected colour."),
    dict(name="direction", kind="combo", default="auto", options=("auto", "both", "darker", "lighter"),
         group="background",
         tip="Which side of the background colour counts as foreground. auto ignores a side that has "
             "less than 24 levels of headroom (e.g. brighter than near-white)."),
    dict(name="tolerance", kind="float", default=0.05, min=0.0, max=0.30, step=0.005, group="background",
         tip="Noise floor: anything this close to the background becomes fully transparent."),
    dict(name="solid_threshold", kind="float", default=0.95, min=0.05, max=1.00, step=0.005,
         group="background",
         tip="Anything at least this far from the background becomes fully opaque. 0.95 suits flat logos. For photos on a "
             "dark background use about 0.15 together with scope = border_connected and tolerance 0.08."),
    dict(name="decontaminate", kind="bool", default=True, group="background",
         tip="Un-mix the background colour from edge pixels (removes the halo)."),
    dict(name="scope", kind="combo", default="global", options=("global", "border_connected"),
         group="background",
         tip="global = remove the colour everywhere (clears letter counters; best for logos). "
             "border_connected = only background that touches the image border; dark areas inside the subject "
             "stay solid (best for photos)."),
    # ---- Erase ----
    dict(name="erase_method", kind="combo", default="auto", options=("auto", "smooth", "texture"),
         group="erase",
         tip="How the erased area is rebuilt. auto picks smooth or texture."),
    dict(name="erase_feather", kind="int", default=6, min=0, max=64, step=1, group="erase",
         tip="Soft blend width (px) at the rim of the erase circle."),
    dict(name="erase_grain", kind="bool", default=True, group="erase",
         tip="Match the grain/noise of the surroundings in smooth fills."),
    dict(name="ops_json", kind="string", default='{"v":1,"src":[0,0],"ops":[]}', multiline=True,
         group="erase",
         tip="Erase history. Written by the editor; can be edited by hand."),
    # ---- Crop ----
    dict(name="crop_mode", kind="combo", default="manual", options=("manual", "content"), group="crop",
         tip="manual = use the four crop values; content = crop to the non-transparent area plus content_pad."),
    dict(name="crop_left", kind="int", default=0, min=-8192, max=8192, step=1, group="crop",
         tip="Pixels to cut from the left. Positive = cut inward, negative = extend outward."),
    dict(name="crop_top", kind="int", default=0, min=-8192, max=8192, step=1, group="crop",
         tip="Pixels to cut from the top. Positive = cut inward, negative = extend outward."),
    dict(name="crop_right", kind="int", default=0, min=-8192, max=8192, step=1, group="crop",
         tip="Pixels to cut from the right. Positive = cut inward, negative = extend outward."),
    dict(name="crop_bottom", kind="int", default=0, min=-8192, max=8192, step=1, group="crop",
         tip="Pixels to cut from the bottom. Positive = cut inward, negative = extend outward."),
    dict(name="content_pad", kind="int", default=12, min=0, max=512, step=1, group="crop",
         tip="Padding (px) around the content when crop_mode = content."),
    dict(name="outward_fill", kind="combo", default="transparent",
         options=("transparent", "background", "edge", "colour"), group="crop",
         tip="What fills area added by a negative crop value."),
    dict(name="fill_color", kind="string", default="#000000", multiline=False, group="crop",
         tip="Fill colour (#rrggbb) used when outward_fill = colour."),
    dict(name="snap_multiple", kind="combo", default="1", options=("1", "2", "4", "8", "16", "32", "64"),
         group="crop",
         tip="Editor handles snap the final size to a multiple of this (e.g. 16 for Ideogram 4)."),
    # ---- appended later (never insert above this line) ----
    dict(name="invert_mask", kind="bool", default=False, group="common",
         tip="Flip the mask output. Off: mask = alpha (1 = foreground). ComfyUI's Load Image and "
             "Join Image with Alpha use the opposite (1 = transparent), so switch this on when wiring "
             "the mask into Join Image with Alpha."),
    dict(name="holes", kind="combo", default="keep", options=("keep", "remove"), group="background",
         tip="Only for scope = border_connected. keep = enclosed background-coloured areas stay (good for dark photos). "
             "remove = big, flat background-coloured holes inside the subject (letter counters, the hole of a bagel) are removed too."),
    dict(name="leak_guard", kind="int", default=0, min=0, max=12, step=1, group="background",
         tip="Only for scope = border_connected. Stops the background 'leaking' into dark parts of the subject "
             "through thin gaps. 0 = off. Try 4 for photos on a black background; higher = bigger gaps are ignored "
             "(very thin hair or chain gaps may then stay opaque)."),
    dict(name="hole_min_size", kind="int", default=1000, min=25, max=500000, step=25, group="background",
         tip="Only when holes = remove. Smallest enclosed background-coloured area (in pixels) that counts as a hole. "
             "Raise it so pupils and dark details stay solid; lower it for small holes."),
]

SPEC_BY_NAME = {s["name"]: s for s in SPECS}

# The first widget below the banner: Load-Image-style loader (dropdown + upload button).
IMAGE_WIDGET = dict(
    name="image",
    tip="Pick a file from ComfyUI's input folder, press 'choose file to upload', drop an image onto the "
        "node, or paste one. A connected image_in socket overrides this.")

MASK_IN_TIP = "Optional. The MASK output of a Load Image node: where the mask is 1 the picture becomes transparent (standard ComfyUI mask). Use it together with image_in to bring in PNGs with a transparent layer."

IMAGE_IN_TIP = "Image from another node. When connected it overrides the file chosen in 'image'."

OUTPUTS = (
    ("image", "IMAGE", "RGBA when the result has alpha (always for the background tool), otherwise RGB. Straight (un-premultiplied) colour."),
    ("image_rgb", "IMAGE", "3-channel colour for nodes that cannot take 4 channels. Transparent pixels keep their un-mixed colour, not black."),
    ("mask", "MASK", "Alpha (1 = foreground/opaque). All ones when the result has no alpha. See invert_mask."),
    ("info", "STRING", "Plain-language report: source used, detected background, sizes, messages."),
)


def defaults():
    """{widget name: default value} for every spec widget (not the image loader)."""
    return {s["name"]: s["default"] for s in SPECS}


def comfy_input(spec):
    """Build the ComfyUI INPUT_TYPES entry for one spec."""
    k = spec["kind"]
    tip = spec.get("tip", "")
    if k == "combo":
        return (list(spec["options"]), {"default": spec["default"], "tooltip": tip})
    if k == "float":
        return ("FLOAT", {"default": spec["default"], "min": spec["min"], "max": spec["max"],
                          "step": spec["step"], "tooltip": tip})
    if k == "int":
        return ("INT", {"default": spec["default"], "min": spec["min"], "max": spec["max"],
                        "step": spec["step"], "tooltip": tip})
    if k == "bool":
        return ("BOOLEAN", {"default": spec["default"], "tooltip": tip})
    if k == "string":
        return ("STRING", {"default": spec["default"], "multiline": bool(spec.get("multiline")),
                           "tooltip": tip})
    raise ValueError("unknown kind %r" % k)