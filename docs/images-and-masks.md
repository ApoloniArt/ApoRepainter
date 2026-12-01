# Images, masks and transparency

## Loading an image
Pick a file in the `image` dropdown, press **choose file to upload**, drag an image onto the node, or paste one. If the `image_in` socket is connected it wins over the file.

## A PNG with a transparent layer
Connect the IMAGE of a Load Image node to `image_in` and its MASK to `mask_in`. The mask is applied only to a picture that comes in through `image_in` (where the mask is 1 the picture becomes transparent, the standard ComfyUI convention). An all-zero 64 x 64 mask from Load Image is ignored, and a mask of the wrong size is ignored with a note in `info`. Dropping a PNG straight onto the node, or using its upload button, keeps its own transparency.

## Outputs
| Output | What it is |
|---|---|
| `image` | RGBA when the result has alpha (always for RemBG), otherwise RGB |
| `image_rgb` | 3-channel colour for nodes that cannot take 4 channels |
| `mask` | The alpha itself (1 = foreground) |
| `info` | A plain-language report: source used, detected background, sizes, messages |

## Mask note
ComfyUI's Load Image and Join Image with Alpha treat the mask as 1 = transparent. ApoRepainter's `mask` output is the alpha itself (1 = foreground). Switch on `invert_mask` when wiring it into Join Image with Alpha.
