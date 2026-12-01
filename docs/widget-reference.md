# ApoRepainter widget reference

_Generated from `core/specs.py` by `tools/regenerate_docs.py`. Do not edit by hand._

Widgets are saved by position, so new ones are only ever added at the bottom of the list.

## Inputs

| # | Name | Used by | Default | Range / options | What it does |
|---|------|---------|---------|-----------------|--------------|
| 1 | `image` | all | first file in `input/` | files in ComfyUI `input/` | Pick a file from ComfyUI's input folder, press 'choose file to upload', drop an image onto the node, or paste one. A connected image_in socket overrides this. |
| 2 | `tool` | common | `background` | `background`, `erase`, `crop` | Which single tool this run applies. The other tools' settings are kept but ignored. Chain several ApoRepainter nodes to combine steps. |
| 3 | `bg_mode` | background | `auto` | `auto`, `manual` | auto = detect the background colour from the image border; manual = use bg_color. |
| 4 | `bg_color` | background | `#ffffff` | text | Background colour as #rrggbb (or #rgb). The eyedropper writes it; in auto mode it shows the detected colour. |
| 5 | `direction` | background | `auto` | `auto`, `both`, `darker`, `lighter` | Which side of the background colour counts as foreground. auto ignores a side that has less than 24 levels of headroom (e.g. brighter than near-white). |
| 6 | `tolerance` | background | `0.05` | 0.0 to 0.3, step 0.005 | Noise floor: anything this close to the background becomes fully transparent. |
| 7 | `solid_threshold` | background | `0.95` | 0.05 to 1.0, step 0.005 | Anything at least this far from the background becomes fully opaque. 0.95 suits flat logos. For photos on a dark background use about 0.15 together with scope = border_connected and tolerance 0.08. |
| 8 | `decontaminate` | background | on | on / off | Un-mix the background colour from edge pixels (removes the halo). |
| 9 | `scope` | background | `global` | `global`, `border_connected` | global = remove the colour everywhere (clears letter counters; best for logos). border_connected = only background that touches the image border; dark areas inside the subject stay solid (best for photos). |
| 10 | `erase_method` | erase | `auto` | `auto`, `smooth`, `texture` | How the erased area is rebuilt. auto picks smooth or texture. |
| 11 | `erase_feather` | erase | `6` | 0 to 64, step 1 | Soft blend width (px) at the rim of the erase circle. |
| 12 | `erase_grain` | erase | on | on / off | Match the grain/noise of the surroundings in smooth fills. |
| 13 | `ops_json` | erase | `{"v":1,"src":[0,0],"ops":[]}` | multi-line text | Erase history. Written by the editor; can be edited by hand. |
| 14 | `crop_mode` | crop | `manual` | `manual`, `content` | manual = use the four crop values; content = crop to the non-transparent area plus content_pad. |
| 15 | `crop_left` | crop | `0` | -8192 to 8192, step 1 | Pixels to cut from the left. Positive = cut inward, negative = extend outward. |
| 16 | `crop_top` | crop | `0` | -8192 to 8192, step 1 | Pixels to cut from the top. Positive = cut inward, negative = extend outward. |
| 17 | `crop_right` | crop | `0` | -8192 to 8192, step 1 | Pixels to cut from the right. Positive = cut inward, negative = extend outward. |
| 18 | `crop_bottom` | crop | `0` | -8192 to 8192, step 1 | Pixels to cut from the bottom. Positive = cut inward, negative = extend outward. |
| 19 | `content_pad` | crop | `12` | 0 to 512, step 1 | Padding (px) around the content when crop_mode = content. |
| 20 | `outward_fill` | crop | `transparent` | `transparent`, `background`, `edge`, `colour` | What fills area added by a negative crop value. |
| 21 | `fill_color` | crop | `#000000` | text | Fill colour (#rrggbb) used when outward_fill = colour. |
| 22 | `snap_multiple` | crop | `1` | `1`, `2`, `4`, `8`, `16`, `32`, `64` | Editor handles snap the final size to a multiple of this (e.g. 16 for Ideogram 4). |
| 23 | `invert_mask` | common | off | on / off | Flip the mask output. Off: mask = alpha (1 = foreground). ComfyUI's Load Image and Join Image with Alpha use the opposite (1 = transparent), so switch this on when wiring the mask into Join Image with Alpha. |
| 24 | `holes` | background | `keep` | `keep`, `remove` | Only for scope = border_connected. keep = enclosed background-coloured areas stay (good for dark photos). remove = big, flat background-coloured holes inside the subject (letter counters, the hole of a bagel) are removed too. |
| 25 | `leak_guard` | background | `0` | 0 to 12, step 1 | Only for scope = border_connected. Stops the background 'leaking' into dark parts of the subject through thin gaps. 0 = off. Try 4 for photos on a black background; higher = bigger gaps are ignored (very thin hair or chain gaps may then stay opaque). |
| 26 | `hole_min_size` | background | `1000` | 25 to 500000, step 25 | Only when holes = remove. Smallest enclosed background-coloured area (in pixels) that counts as a hole. Raise it so pupils and dark details stay solid; lower it for small holes. |

Socket (optional, left side): `image_in` - Image from another node. When connected it overrides the file chosen in 'image'.

## Outputs

| Name | Type | Description |
|------|------|-------------|
| `image` | IMAGE | RGBA when the result has alpha (always for the background tool), otherwise RGB. Straight (un-premultiplied) colour. |
| `image_rgb` | IMAGE | 3-channel colour for nodes that cannot take 4 channels. Transparent pixels keep their un-mixed colour, not black. |
| `mask` | MASK | Alpha (1 = foreground/opaque). All ones when the result has no alpha. See invert_mask. |
| `info` | STRING | Plain-language report: source used, detected background, sizes, messages. |
