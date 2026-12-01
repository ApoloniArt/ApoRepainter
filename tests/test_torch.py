"""Torch tests. They are SKIPPED when torch is missing (as in the build sandbox) - they only really run
on your machine through RUN_TESTS.bat, using ComfyUI's own Python."""
import json
import os

import numpy as np

from _helpers import ROOT, Skip, check_golden, have_torch, mod


def _need():
    if not have_torch():
        raise Skip("torch is not installed in this Python")
    import torch
    return torch


def test_median_rows_matches_numpy_even_and_odd():
    torch = _need()
    B = mod("core.backend")
    rs = np.random.RandomState(0)
    for n in (5, 6, 1, 2, 101):
        x = rs.randint(0, 256, (n, 3)).astype(np.float32)
        assert np.allclose(B.median_rows(torch.from_numpy(x)).numpy(), np.median(x, axis=0))


def test_torch_golden_vectors():
    torch = _need()
    ca = mod("core.color_alpha")
    for c in json.load(open(os.path.join(ROOT, "reference", "golden_vectors.json"))):
        px = (torch.tensor(c["pixel"], dtype=torch.float32) / 255.0).reshape(1, 1, 3)
        fg, al = ca.color_to_alpha(px, c["bg"], **c["params"])
        check_golden(c, (fg[0, 0] * 255.0).numpy(), float(al[0, 0]))


def test_torch_equals_numpy_color_to_alpha_and_detect():
    torch = _need()
    ca = mod("core.color_alpha")
    rs = np.random.RandomState(4)
    for dirn in ("auto", "both", "darker", "lighter"):
        img = rs.rand(40, 50, 3).astype(np.float32)
        bg = [252, 253, 249] if dirn == "auto" else [128, 100, 30]
        fn, an = ca.color_to_alpha(img, bg, dirn)
        ft, at = ca.color_to_alpha(torch.from_numpy(img), bg, dirn)
        assert np.abs(at.numpy() - an).max() < 1e-5 and np.abs(ft.numpy() - fn).max() < 1e-5
    img = (rs.rand(60, 80, 3) * 0.05 + 0.9).astype(np.float32)
    bn, cn = ca.estimate_background(img)
    bt, ct = ca.estimate_background(torch.from_numpy(img))
    assert np.allclose(bn, bt, atol=1e-3) and abs(cn - ct) < 1e-9


def test_torch_border_connected_matches_numpy():
    torch = _need()
    ca = mod("core.color_alpha")
    rs = np.random.RandomState(9)
    for _ in range(6):
        a = (rs.rand(40, 45) > 0.5).astype(np.float32)
        assert np.array_equal(ca.border_connected_only(torch.from_numpy(a)).numpy(),
                              ca.border_connected_only(a))


def test_node_run_with_torch_batch_rgba_and_invert():
    torch = _need()
    node = mod("nodes.aporepainter_node").ApoRepainter()
    img = torch.full((2, 30, 30, 3), 250 / 255)
    img[:, 10:20, 10:20] = torch.tensor([10 / 255, 20 / 255, 30 / 255])
    out = node.run(image="", image_in=img, tool="background")
    im, rgb, mask, info = out["result"]
    assert im.shape == (2, 30, 30, 4) and rgb.shape == (2, 30, 30, 3) and mask.shape == (2, 30, 30)
    assert im.dtype == torch.float32 and float(mask[0, 15, 15]) == 1.0 and float(mask[0, 0, 0]) == 0.0
    assert isinstance(info, str) and "Background detected" in info
    out = node.run(image="", image_in=im, tool="background", invert_mask=True)       # RGBA in
    assert out["result"][0].shape[-1] == 4
    out = node.run(image="", image_in=img, tool="crop")
    assert torch.equal(out["result"][0], img)


def test_node_run_from_file_uses_torch():
    torch = _need()
    import tempfile
    from PIL import Image
    nm = mod("nodes.aporepainter_node")
    with tempfile.TemporaryDirectory() as tmp:
        Image.new("RGB", (12, 9), (250, 250, 250)).save(os.path.join(tmp, "f.png"))
        nm.folder_paths = type("FP", (), {"get_input_directory": staticmethod(lambda: tmp),
                                          "get_output_directory": staticmethod(lambda: tmp),
                                          "get_temp_directory": staticmethod(lambda: tmp)})
        try:
            out = nm.ApoRepainter().run(image="f.png", tool="background")
        finally:
            nm.folder_paths = None
    assert isinstance(out["result"][0], torch.Tensor) and out["result"][0].shape == (1, 9, 12, 4)


def test_torch_solid_subject_and_holes_match_numpy():
    torch = _need()
    pipe, P = mod("core.pipeline"), mod("core.params")
    rs = np.random.RandomState(3)
    yy, xx = np.mgrid[0:90, 0:90]
    d2 = (yy - 45) ** 2 + (xx - 45) ** 2
    ring = (d2 < 35 ** 2) & (d2 >= 12 ** 2)
    img = np.zeros((1, 90, 90, 3), np.float32)
    img[0][ring] = (0.85, 0.5, 0.25)
    img += (rs.rand(1, 90, 90, 3) * 0.02).astype(np.float32)
    for holes, guard in (("keep", 0), ("remove", 0), ("keep", 3), ("remove", 3)):
        p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.08,
                               "solid_threshold": 0.15, "holes": holes, "leak_guard": guard,
                               "hole_min_size": 100})
        want = pipe.run_tool(img, p).image
        got = pipe.run_tool(torch.from_numpy(img), p).image.numpy()
        assert np.abs(got - want).max() < 1e-4, (holes, guard)
