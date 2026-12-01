# Crop

Exact-size crop with each side moved independently inward by manually dragging the 8 handles. Outward enables an outpaint feature on images & transparent PNGs.
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/crop.jpg)

## How to use
- Drag the eight handles on the picture (hold **Alt** to ignore the snap). Pull a handle outside the picture to add area (negative values).
- Or type exact **left / top / right / bottom** values.
- Or enter an exact **width x height** and choose one of the 9 anchor points: the four crop values are worked out for you.
- The readout shows *Before -> After* and equals the real output size. **Show result** displays the real cropped result.

## Settings
- **crop_mode:** `manual` uses the four values; `content` crops to the non-transparent area plus `content_pad`.
- **outward_fill:** what fills added area: `transparent`, `background`, `edge` or `colour` (with `fill_color`).
- **snap_multiple:** the handles snap the final size to a multiple of this (for example 16 for Ideogram 4).

Starter presets: *To content (12 px padding)*, *To content (tight, 0 px)*, *1792 x 1024, centred*, *1920 x 1080, centred*, *Square 1024 x 1024, centred*. An exact-size preset works out the crop values for whatever picture is loaded (see [Presets](presets.md)).

# Outpaint

Extend the area beyond the image to enable a simple background outpaint.
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/outpaint.jpg)

# Outpaint PNG

Extend the area beyond the transparent background to enable a simple transparent outpaint.
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/outpaintPNG.jpg)

# Auto-crop [Crop to Content]

Set **Crop Mode** to ***Content*** enabling auto-cropping of transparent PNGs to the subject.
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/autocropPNG.jpg)
