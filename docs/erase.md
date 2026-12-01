# Erase

Click-and-erase: a circle removes a spot or object, and the area is rebuilt from its surroundings.
This is designed primarily for simple erase on small objects, on larger objects it works best in small incremental passes.
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/erase3.jpg)
![ApoRepainter](https://github.com/ApoloniArt/ApoRepainter/blob/main/assets/erase4.jpg)

## How to use
1. Pick the **Erase** tab. Click or drag on the picture to place the circle.
2. Resize it by dragging its rim, with Shift + mouse wheel, with the `[` and `]` keys, or by typing a radius.
3. Press **Erase** (or Enter, or double-click inside the circle). Each erase is a mark in the node's history.
4. **Undo** / **Redo** (Ctrl+Z / Ctrl+Y) and **Clear all** change the history. *Show earlier erases on the picture* draws the old marks.

The marks are saved in the workflow (`ops_json`) and applied again on every run. If the picture changes size, the marks are skipped with a message, and **Re-scale marks** fixes them. A node holds up to 200 marks; chain another node for more.

## Method
- **auto** tries a smooth fill on a same-sized spot next to the circle and picks *smooth* (gradients, skies, plain areas) or *texture* (patterns, fabric, foliage).
- **smooth** blends the surrounding colours inward. Fast, can look soft.
- **texture** copies matching patches from the picture itself. Best on patterns and edges, slower on large circles.
- **Feather** softens the edge outside the circle. **Match grain** adds the picture's own grain to smooth fills.

## Limits
- A circle that sits across a hard edge has to invent that edge: erase in smaller steps for the best result.
- Texture fill on very large circles is slow (about 0.5 s at radius 40, 4 s at 120, 6 s at 156, 30 s at 250, on a CPU).
- Everything outside the circle and its feather stays exactly as it was.

Starter presets: *Auto (default)*, *Smooth: plain areas, skies*, *Smooth: clean, no grain (art)*, *Texture: patterns, fabric*, *Soft blend (wide feather)* (see [Presets](presets.md)).
