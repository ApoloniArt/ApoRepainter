"""Shared test helpers: load the package the way ComfyUI does (folder name has a hyphen)."""
import importlib
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = "aporepainter_pkg"


class Skip(Exception):
    """Raise inside a test to skip it with a plain-words reason."""


def load_package():
    if PKG in sys.modules:
        return sys.modules[PKG]
    spec = importlib.util.spec_from_file_location(PKG, os.path.join(ROOT, "__init__.py"),
                                                  submodule_search_locations=[ROOT])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[PKG] = mod
    spec.loader.exec_module(mod)
    return mod


def mod(name):
    load_package()
    return importlib.import_module(PKG + "." + name)


def read(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return f.read()


def have_torch():
    try:
        import torch  # noqa
        return True
    except Exception:
        return False


# Golden vectors come from the reference. alpha must match it everywhere. The colour (fg) must match it
# too, EXCEPT where ApoRepainter deliberately differs (v0.2.2: un-mix by alpha, not by raw): fully transparent
# pixels (colour is meaningless) and two named cases, where the colour must instead composite back to the
# original pixel over the background colour.
GOLDEN_FG_DIFFERS = ("green-screen bg, red subject", "tolerance 0 on near-white")


def check_golden(case, fg255, alpha):
    """fg255: 3 values on 0..255, alpha: float. Raises AssertionError on a mismatch."""
    import numpy as np
    name = case["name"]
    assert abs(alpha - case["alpha"]) <= 1 / 255 + 1e-6, (name, alpha, case["alpha"])
    fg255 = np.asarray(fg255, dtype=float)
    if alpha <= 1e-3:
        return
    if name.startswith(GOLDEN_FG_DIFFERS):
        comp = alpha * fg255 + (1 - alpha) * np.array(case["bg"], float)
        assert np.abs(comp - np.array(case["pixel"], float)).max() <= 1.5, (name, comp, case["pixel"])
    else:
        assert np.abs(fg255 - np.array(case["fg"], float)).max() <= 1.0 + 1e-3, (name, fg255, case["fg"])
