# Changelog

## 0.8.2 - Crop to content shows the cropped size
- Fixed: with Crop mode = content, the size label on the crop frame and the Width x Height boxes showed the original picture size
  instead of the cropped size. They now show the real cropped size (the Before -> After readout was already right).
- JS only: a hard refresh (Ctrl+Shift+R) is enough, no restart needed.

## 0.8.1 - README in the ApoDesign style
- The README is rewritten in the same style as the ApoDesign README (centred title, badge block, picture slot, tools table, Presets, Installation, Check your Install, Quick Start, Attribution), and the detail moved into a `docs` folder with one page per tool, the editor, presets, images and masks, and testing. The picture the README shows goes in `assets/aporepainter.jpg` (added by hand).
- Nothing in the node itself changed: no restart needed.

## 0.8.0 - Publishing pack (first public release)
- Added `PUBLISHING.md` (plain step-by-step GitHub and Comfy Registry publishing with `gh`), `.gitattributes` (keeps `RUN_TESTS.bat`
  with Windows line endings on GitHub), and tests that check the pack itself (names match, licence and notices present, no workflows,
  no stale names, nothing per-user or generated would be committed).
- Removed development leftovers from `reference/` (the old erase prototype and the pyproject template). The colour-to-alpha reference and
  test data stay because the tests use them.
- No node, widget, setting or behaviour changed. Saved workflows are unaffected; a hard refresh is enough, no restart needed
  (nothing in the node itself changed).

## 0.6.1 - Clearer preset files
- Preset files are easier to tell apart: your five slots are in `user_presets/current_slots_<tool>.json` and exported sets in
  `user_presets/exported_sets/exported_set_<tool>__<name>.json`. Files from 0.6.0 are still read and are renamed the next time
  you save or export.
- The Erase Method dropdown now lists auto, smooth and texture only. A node or preset still set to the removed fourth choice
  must be switched to one of these; an old erase mark that asked for it uses the node's method.
- Python and JS changed: full ComfyUI restart, then hard refresh.

## 0.6.0 - Presets
- Presets for RemBG, Erase and Crop: five named slots per tool at the bottom of the settings. Apply, Save (name it), empty a slot (x),
  Reset to defaults, Restore starters, Export set / Import set, and an orange "modified" marker when settings differ from the
  selected preset. Crop presets can carry an exact size that is recalculated for the loaded picture.
- Starter presets ship in `presets/` (five per tool). Your own live in `user_presets/`, created on the first save and listed in
  `.gitignore` so updates do not touch them. Exported sets are saved there too (`set_<tool>__<name>.json`).
- New routes `/aporepainter/presets...` (plain JSON, no-cache). The saved selection is remembered per node.
- Presets store the settings exactly as the widgets show them (the node's own cross-setting rules still apply when it runs).
- Python and JS changed: full ComfyUI restart, then hard refresh. No widget changed, so saved workflows keep their values.

## 0.5.1 - Safer auto choice
- **auto** now tests both fills on a same-sized spot next to the circle (when the circle is not very large) and only picks *texture* if it
  clearly beats *smooth* there. Before, texture was chosen whenever smooth was not good enough, and on hard-edged pictures
  (illustrations, anime, clothing edges) it pasted torn-looking pieces. Smooth now wins those cases (a clean blur instead of shards).
- New property test: after many random marks (all methods, hard-edged picture, growing history with the cache) every pixel outside the marks is
  bit-identical to the source.
- Python only: full ComfyUI restart. Existing marks stay; they are simply rebuilt with the new choice.

## 0.5.0 - The Erase tool
- New: Erase. A circle on the picture (click/drag to place, drag the rim, Shift + wheel, `[` `]` or a typed radius to resize); **Erase** / Enter /
  double-click rebuilds the area from its surroundings. Undo / Redo / Clear all, optional display of earlier erases, up to 200 marks per node,
  marks saved in `ops_json` and replayed on every run (same marks on the same picture give the same pixels).
- Methods: smooth (harmonic fill on an image pyramid + matching grain), texture (patch copying with FFT search; bigger patches for bigger
  circles) and auto (a proxy test on a same-sized spot next to the circle). Everything runs on a small window around the circle, in numpy.
- Marks made on a different picture size are skipped with a message; **Re-scale marks** fixes them.
- A small cache makes adding one more mark to a long history cheap.
- Measured here (numpy, CPU): texture radius 40 about 0.5 s, 120 about 4 s, 156 about 6 s, 250 about 30 s; smooth is under 0.15 s.
- Python and JS changed: full ComfyUI restart, then hard refresh and a fresh node (no widget changed, so saved workflows keep their values).

## 0.4.1 - mask input, lavender labels
- New optional input **mask_in** (MASK). Connect a Load Image node's IMAGE to `image_in` and its MASK to `mask_in` to bring in a PNG with a
  transparent layer (standard ComfyUI mask: 1 = transparent). It is added at the end of the optional inputs, so saved workflows are unaffected.
  A Load Image with no transparency (all-zero mask) changes nothing; a mask of the wrong size is ignored with a note in `info`.
- Crop readout: the labels Before / After and L T R B are lavender, the numbers stay white.
- Python changed: full ComfyUI restart; add a fresh node to see the new socket.

## 0.4.0 - Renamed to ApoRepainter
- The package (formerly ApoErase) is now **ApoRepainter**: folder `ComfyUI-ApoRepainter`, repo `ApoRepainter`, Registry name `aporepainter`,
  node `ApoRepainter`, web files `aporepainter_*.js`, server routes `/aporepainter/...`. Older entries below keep the old name in their text.
- The banner reads "ApoRepainter - RemBG | Erase | Crop" and the first tab is now called RemBG (the setting inside is still `tool = background`).
- Existing workflows: the node type changed, so add a fresh ApoRepainter node (the old ApoErase node will show as missing).
  Remove the old ComfyUI-ApoErase folder from custom_nodes. Needs a full ComfyUI restart (Python files changed).

## 0.3.4 - Pan, zoom box, gear, bottom margin
- Pan: drag the picture with the left mouse button (Space+drag and middle-drag still work). Handles in the Crop tool still win when you grab them.
- Zoom: a zoom box next to Fit shows the current zoom (updates with the wheel and the + / - buttons); type a number (e.g. 50) and press Enter to set it. The 100% button still shows actual pixels.
- Gear: switching the real widgets off again puts the node back to the size it had before.
- The purple panel now keeps a margin at the bottom like the sides.
- JS only: hard refresh (Ctrl+Shift+R).

## 0.3.3 - Zoom keeps following the node
- Fixed: after zooming or panning the picture with the mouse wheel, resizing the node left the picture where it was. A zoomed
  view now stays centred on the same spot and scales with the panel. (Fit / F still re-fits the whole image.)
- JS only: hard refresh (Ctrl+Shift+R).

## 0.3.2 - Resize fix
- Fixed: the node could only grow taller, never narrower or shorter. The panel's minimum height was derived from its current
  height, so every resize raised the minimum. The minimum is now fixed (400 px) and the panel height follows the node.
- JS only: hard refresh (Ctrl+Shift+R), then add a fresh node.

## 0.3.1 - One panel, no widgets
- All widgets are hidden, including the image dropdown and the upload button. The image picker (dropdown + Upload...) now
  sits above the picture inside the panel; every tool's settings are in the right-hand side of the panel.
- The panel takes all the height of the node and follows it when the node is resized (no dead space). The node's minimum
  size is 880 x 700.
- The widgets button is now a small gear (troubleshooting only; the widgets hold the same values).
- Eyedropper: when active, a blue hint shows "Click the colour you want removed".
- No Python changes: a browser hard refresh (Ctrl+Shift+R) is enough. Add a fresh node, or reload the page.

## 0.3.0 - The visual editor and the Crop tool
- New: Crop tool (`tool = crop`): exact crop values, negative values extend the picture, fills (transparent / background /
  edge / colour), crop to content with padding, exact width x height with a 9-point anchor, snap to a multiple.
- New: the visual editor inside the node (tabs Background / Erase / Crop, canvas, settings panel, crop frame with 8 handles,
  eyedropper, auto-detect, compare, zoom/pan, drag-and-drop). The real widgets stay (hidden) and keep all values.
- New server routes `/aporepainter/preview`, `/aporepainter/detect`, `/aporepainter/widget.js` (all no-cache). The preview runs the same code
  as the workflow, so what you see is what you get.
- A connected `image_in` is stored in ComfyUI's temp folder after the first run so the editor can show it.
- No new widgets, so saved workflows are unaffected. Python changed: restart ComfyUI fully.
- Tests: crop (1000 random crops, anchors, fills, content), preview/detect and their security checks, editor static checks;
  a sandbox browser test compares the editor's maths with the Python maths on 1500 random cases.

## 0.2.6 - Background tool: holes no longer eat pupils
- `holes = remove` now only removes an enclosed background-coloured area when it is ringed by colour that is clearly
  different from the background. A black pupil inside a dark iris is surrounded by dark colour, so it stays solid;
  the hole of a bagel or the gap between an arm and the body is surrounded by bright colour, so it goes.
- `hole_min_size` default lowered to 1000 (was 3000) because pupils are now protected by the ring check instead of by size.
  Saved nodes keep their own value.
- Test added (pupil in a dark iris stays, bright-ringed hole goes).

## 0.2.5 - Background tool: fewer wrongly removed areas
- New widget `leak_guard` (0-12, default 0 = old behaviour). With `scope = border_connected`, dark pockets inside the
  subject (armour, shadows, cloth folds) that join the outside background only through a thin gap are no longer
  treated as background. Recommended for photos on black: 4.
- New widget `hole_min_size` (default 3000 px). With `holes = remove`, only enclosed background-coloured areas at
  least this big count as holes, so pupils and small dark details stay solid while a bagel hole or a big gap goes.
  The `remove` option used to use 25 px, which removed eyes and shadows; raise or lower the value per picture.
- Both widgets are at the END of the widget list; add a fresh node to see them.
- Known limits: patterned or gradient backgrounds (the truck) and dark subject parts that touch a dark background
  (the moon's dark side) cannot be told apart from background by colour alone.
- Tests: leak guard, hole size, leak_guard=0 unchanged, torch twin.

## 0.2.4 - Background tool: faster, cleaner edges, optional hole removal
- Faster: `scope = border_connected` no longer loops over the whole picture. It uses scipy's labelling (already
  in ComfyUI) and only touches the thin edge band pixel by pixel. About 0.3-0.4 s for a 2048x2048 picture on the
  test machine's CPU path (was about 3-4 s). Without scipy it falls back to the old, slower method.
- Cleaner edges: the 2 px band along the cut-out edge now gets a real coverage estimate from the nearby solid
  subject colour, so the dark or light fringe a hard threshold leaves is gone. Edge colours are the subject colour,
  not a darkened mix.
- New widget `holes` (keep / remove), added at the END of the widget list. `remove` also clears big, flat,
  background-coloured holes inside the subject (letter counters, the hole of a bagel). Default `keep` = old behaviour.
  Existing nodes keep their saved values; add a fresh node to see the new widget.
- Tests: edge accuracy against a known anti-aliased disc, holes keep/remove, scipy-less fallback equals scipy,
  speed check, torch twin of the new tests.

## 0.2.3 - Background tool: photos on dark backgrounds
- Fixed: with `scope = border_connected`, pixels that were forced opaque kept the brightened edge colour,
  which showed up as blue/teal speckles in dark areas of a subject. The colour is now un-mixed AFTER the scope
  step, using the final alpha.
- Recommended recipe for photos on a dark background: `scope = border_connected`, `tolerance = 0.08`,
  `solid_threshold = 0.15` (colour-to-alpha alone cannot keep dark but solid parts opaque). The `info` hint,
  tooltips and README now say so. `global` scope with a high threshold stays the choice for flat logos.

## 0.2.2 - Background tool: no more over-bright colours
- Fixed: with a low `solid_threshold` on a black background the colours came out far too bright. The colour
  clean-up (decontaminate) divided by the raw distance from the background instead of by the pixel's own alpha,
  so even fully opaque pixels were brightened. It now divides by alpha: fully opaque pixels are left exactly as
  they were, and edge colours composite back to the original pixel over the background colour.
- Alpha is unchanged (still matches the reference). The colour of partly transparent pixels now differs a little
  from the reference on purpose; the tests check the compositing identity for those pixels instead.

## 0.2.1 - Background tool: fix for dull results on dark photos
- Cause: `solid_threshold` could not go below 0.50, so on a black background everything darker than about half
  brightness stayed semi-transparent and looked dull on a grey canvas. The range is now 0.05 to 1.00 (default
  unchanged at 0.95, which suits flat logos). For photos on black try 0.2 to 0.35.
- `info` now says so when more than 30% of the kept pixels are only partly opaque.
- Fixed a wrong colour in one torch test (the test, not the node, was at fault).

## 0.2.0 - M1: Background tool (colour-to-alpha)
- `tool = background` now works: auto-detect or manual colour, direction (with the headroom guard), tolerance,
  solid_threshold, decontaminate, scope (global / border_connected). Output is RGBA; `image_rgb` is the
  un-mixed colour; `mask` is the alpha (see `invert_mask`).
- Detects the colour on frame 1 and reuses it for a whole batch; an RGBA input keeps its alpha (multiplied).
- Matches the verified reference and the 14 golden vectors (tests). Erase and Crop are still pass-through.
- Optional logo regression test: put `logos.zip` into the `reference` folder.

## 0.1.0 - M0: scaffold and image loading
- New node **ApoRepainter** (category ApoRepainter) with the house-style banner (Bitcount Ink, loaded from a file).
- Load-Image-style `image` widget (dropdown, upload button, drag-and-drop, paste) plus optional `image_in` socket; the socket wins.
- All widgets defined (tool, background, erase, crop settings, `invert_mask`); saved by position, new ones only ever go at the bottom.
- Outputs `image`, `image_rgb`, `mask`, `info`. Tools are pass-through for now.
- Pure tests, `RUN_TESTS.bat`, generated `docs/widget-reference.md`.
