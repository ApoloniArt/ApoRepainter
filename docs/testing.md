# Testing

Double-click `RUN_TESTS.bat` in the `ComfyUI-ApoRepainter` folder. It uses the Python that comes with ComfyUI portable if it can find it, prints one PASS / FAIL line per test, and ends with **ALL TESTS PASSED** if everything is fine. It also saves the result to `tests\test_results.txt`; send that file if something fails.

## What is covered
- The colour-to-alpha maths against fixed reference values (also with torch, when torch is present).
- RemBG, erase and crop behaviour, including that an erase changes nothing outside its circle.
- Image and mask loading, the node class, the settings list and the generated widget reference.
- Presets: starters, save, clear, export, import, and safe file names.
- The package itself: names, licence and notice files, no stray or per-user files.

Tests that need torch or optional logo files show as skipped when those are missing; skipped tests did not run.
