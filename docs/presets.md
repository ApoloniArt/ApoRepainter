# Presets

Each tool (RemBG, Erase, Crop) has five named preset slots at the bottom of its settings.

## Using them
- Click a slot to apply it.
- **Save** next to a slot stores the current settings there under a name you type. **x** empties a slot.
- A small orange **modified** marker appears when you change a setting after applying a preset.
- **Reset to defaults** puts the tool's settings back to the node defaults. **Restore starters** brings the five shipped presets back.
- **Export set** saves all five slots as a named file; **Import set** loads one back (it replaces the five slots, so it asks first). Keep as many sets as you like.
- Crop presets can hold an exact size ("1792 x 1024, centred"): applying one works out the four crop values for whatever picture is loaded.

## What a preset stores
Tool settings only. It never contains the erase marks, the picture, the active tool, or the four crop values of a manual crop (unless saved as an exact-size recipe).

## Where the files are
| Folder / file | What it is |
|---|---|
| `presets/` | The five starters per tool that ship with the node |
| `user_presets/current_slots_<tool>.json` | The five slots you see now, for that tool. Created on your first save |
| `user_presets/exported_sets/` | Sets made with Export set |

`user_presets` is created on your first save and is not part of the repository (it is in `.gitignore`), so updating with Manager or `git pull` never touches it. If you update by copying files, copy over the old folder rather than replacing it. Files written by version 0.6.0 (`slots_<tool>.json`, `set_<tool>__<name>.json`) are still read and are renamed the next time you save or export.
