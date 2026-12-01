# The visual editor

The node is one panel: **RemBG | Erase | Crop** tabs along the top, the picture on the left, and the settings of the active tool on the right. There are no ComfyUI widgets: everything, including choosing and uploading the image, is in the panel. The real widgets stay hidden underneath and hold the same values; the small **gear** button shows them if you ever need them, and returns to the panel at its previous size.

## Picture view
- Zoom with the mouse wheel. The zoom box shows the percentage of the real image size; you can type a value. **Fit** shows the whole picture (also **F**), **1** = 100%.
- Pan by dragging the picture, with the middle button, or with Space + drag.
- The picture follows the node when you resize it, and a zoomed view stays centred.
- Drop an image file onto the panel to load it.

## Shortcuts
| Key | Action |
|---|---|
| Mouse wheel | Zoom |
| Space + drag / middle button | Pan |
| F / 1 | Fit / 100% |
| Enter, double-click in the circle | Erase |
| Shift + wheel, `[` `]` | Erase circle size |
| Ctrl+Z / Ctrl+Y | Undo / redo an erase |
| Alt while dragging a crop handle | Ignore the snap |

See also [RemBG](rembg.md), [Erase](erase.md), [Crop](crop.md) and [Presets](presets.md).
