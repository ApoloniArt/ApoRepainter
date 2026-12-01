import os
import tempfile

import numpy as np

from _helpers import mod


def _node_mod():
    return mod("nodes.aporepainter_node")


def test_registration_and_flags():
    pkg = mod("core.specs") and __import__("sys").modules["aporepainter_pkg"]
    assert set(pkg.NODE_CLASS_MAPPINGS) == {"ApoRepainter"}
    assert pkg.WEB_DIRECTORY == "./web"
    cls = pkg.NODE_CLASS_MAPPINGS["ApoRepainter"]
    assert cls.CATEGORY == "ApoRepainter" and cls.FUNCTION == "run" and cls.OUTPUT_NODE is True
    assert cls.RETURN_NAMES == ("image", "image_rgb", "mask", "info")
    assert cls.RETURN_TYPES == ("IMAGE", "IMAGE", "MASK", "STRING")


def test_input_types_layout():
    specs = mod("core.specs")
    it = _node_mod().ApoRepainter.INPUT_TYPES()
    names = list(it["required"])
    assert names[0] == "image" and it["required"]["image"][1].get("image_upload") is True
    assert names[1:] == [s["name"] for s in specs.SPECS]
    assert list(it["optional"]) == ["image_in", "mask_in"] and it["optional"]["image_in"][0] == "IMAGE" and it["optional"]["mask_in"][0] == "MASK"
    # every widget must be 'required' (the upload button is appended after the last required widget)
    for n, v in it["optional"].items():
        assert v[0] in ("IMAGE", "MASK"), n


def test_validate_inputs_takes_only_image():
    import inspect
    sig = inspect.signature(_node_mod().ApoRepainter.VALIDATE_INPUTS)
    assert list(sig.parameters) == ["image"], "extra/kwargs params would switch off ComfyUI's range checks"
    assert _node_mod().ApoRepainter.VALIDATE_INPUTS("whatever") is True


def test_run_with_socket_numpy():
    node = _node_mod().ApoRepainter()
    img = np.random.RandomState(2).rand(2, 5, 7, 3).astype(np.float32)
    out = node.run(image="", image_in=img, tool="crop")
    res = out["result"]
    assert len(res) == 4 and res[0].shape == (2, 5, 7, 3) and "connected image_in" in res[3]
    assert out["ui"]["aporepainter"][0]["source"] == "socket"


def test_run_without_any_source_raises_clear_error():
    node = _node_mod().ApoRepainter()
    try:
        node.run(image="", image_in=None)
    except ValueError as e:
        assert "Choose an image" in str(e)
        return
    raise AssertionError("no error")


def test_mask_in_makes_transparency():
    node = _node_mod().ApoRepainter()
    img = np.random.RandomState(3).rand(1, 6, 8, 3).astype(np.float32)
    mask = np.zeros((1, 6, 8), np.float32); mask[0, :3] = 1.0           # top half transparent (Load Image convention)
    out = node.run(image="", image_in=img, mask_in=mask, tool="crop", crop_mode="content", content_pad=0)
    res = out["result"]
    assert res[0].shape == (1, 3, 8, 4), res[0].shape                   # content crop found the opaque bottom half
    assert float(res[0][..., 3].min()) == 1.0
    assert "mask_in applied" in res[3]
    # RGBA input: alphas multiply
    rgba = np.concatenate([img, np.full((1, 6, 8, 1), 0.5, np.float32)], -1)
    src = _node_mod().source.apply_mask(rgba, mask)[0]
    assert abs(float(src[0, 5, 0, 3]) - 0.5) < 1e-6 and float(src[0, 0, 0, 3]) == 0.0


def test_mask_in_edge_cases():
    node = _node_mod().ApoRepainter()
    img = np.random.RandomState(4).rand(1, 6, 8, 3).astype(np.float32)
    # Load Image with no alpha sends an all-zero 64x64 mask: ignored quietly, output stays RGB
    out = node.run(image="", image_in=img, mask_in=np.zeros((1, 64, 64), np.float32), tool="crop")
    assert out["result"][0].shape == (1, 6, 8, 3) and "mask_in" not in out["result"][3]
    # a real mask of the wrong size is ignored with a message
    out = node.run(image="", image_in=img, mask_in=np.ones((1, 64, 64), np.float32), tool="crop")
    assert out["result"][0].shape == (1, 6, 8, 3) and "mask_in ignored" in out["result"][3]
