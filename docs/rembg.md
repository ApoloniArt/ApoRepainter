# RemBG (tool `background`)

Removes a flat colour background and gives true transparency using colour-to-alpha: pixels close to the background colour become transparent, pixels far from it stay opaque, and edge pixels are un-mixed from the background colour so there is no halo.
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/aporepainter.jpg)

## How to use
1. Pick the **RemBG** tab. With `bg_mode = auto` the node reads the background colour from the picture's border; press **Auto-detect** to see it. For `manual`, press **Eyedropper** and click the colour on the picture, or type `#rrggbb`.
2. Watch the live preview over the checkerboard. Hold **Compare** to see the original.
3. Tune `tolerance` (how close counts as background) and `solid_threshold` (how far counts as fully opaque), then run.

## Which settings for which picture
- **Flat logo or graphic on a plain background:** the defaults (`scope = global`, tolerance 0.05, solid_threshold 0.95). `global` also clears letter counters.
- **Photo on a dark or black background:** `scope = border_connected`, `tolerance = 0.08`, `solid_threshold = 0.15`. Dark armour or shadows being eaten from inside: set `leak_guard = 4`.
- **Enclosed background** (the gap between an arm and the body, a bagel hole): add `holes = remove` and set `hole_min_size` just under the hole's size in pixels (1000 works for a bagel-sized hole), so small gaps are not missed. Pupils and other dark details inside dark colour stay solid automatically.
- **Light subject on a dark background:** set `direction = lighter`.
- Raise `tolerance` a little if faint smoke or dust is left behind; lower `solid_threshold` if dark edges of the subject disappear.

## Limits
Colour-based removal cannot cut a subject out of a patterned or gradient background, and dark parts of a subject that touch a dark background can be eaten at the edge.

All settings are described in the [widget reference](widget-reference.md). Starter presets: *Banner / flat graphic*, *Light subject on dark*, *Photo on black*, *Clear enclosed gaps*, *Wider tolerance* (see [Presets](presets.md)).
