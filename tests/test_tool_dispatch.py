import numpy as np

from _helpers import mod


def _img(seed=1, h=6, w=8):
    return np.random.RandomState(seed).rand(1, h, w, 3).astype(np.float32)


def _run(tool, img=None, **kw):
    P, pipe = mod("core.params"), mod("core.pipeline")
    raw = {"tool": tool, "crop_left": 5, "crop_top": 3,
           "ops_json": '{"v":1,"src":[8,6],"ops":[{"t":"erase","cx":4,"cy":3,"r":2}]}'}
    raw.update(kw)
    p, notes = P.parse_params(raw)
    img = _img() if img is None else img
    return img, pipe.run_tool(img, p, "test", notes)


def test_erase_changes_only_its_circle_and_crop_is_unchanged_by_erase_marks():
    big = np.random.RandomState(5).rand(1, 60, 80, 3).astype(np.float32)
    ops = '{"v":1,"src":[80,60],"ops":[{"t":"erase","cx":40,"cy":30,"r":6}]}'
    img, r = _run("erase", img=big, ops_json=ops)
    assert r.image.shape == img.shape and not np.array_equal(r.image, img)
    yy, xx = np.mgrid[:60, :80]
    outside = (xx - 40) ** 2 + (yy - 30) ** 2 > (6 + 6 + 1) ** 2      # circle r=6 + feather 6 (+1 px)
    assert np.array_equal(r.image[0][outside], img[0][outside])
    assert any(i.startswith("Erase:") for i in r.info), r.info
    img, r = _run("crop")                                  # the helper sets crop_left 5, crop_top 3 (and no erase)
    assert r.image.shape == (1, 3, 3, 3) and np.array_equal(r.image, img[:, 3:, 5:])
    assert not any("Erase" in i for i in r.info), r.info


def test_background_tool_ignores_erase_and_crop_settings():
    """A8: with erase marks and crop values set, tool=background keeps the original size and does no erase."""
    img, r = _run("background")
    assert r.image.shape == (1, 6, 8, 4)                 # same H,W (no crop), RGBA
    assert not any("not built yet" in i for i in r.info)
    img2, r2 = _run("background", crop_left=0, crop_top=0,
                    ops_json='{"v":1,"src":[0,0],"ops":[]}')
    assert np.array_equal(r.image, r2.image)             # erase/crop settings changed nothing


def test_outputs_shapes_and_mask_polarity():
    img, r = _run("erase")
    assert r.image_rgb.shape == (1, 6, 8, 3) and r.mask.shape == (1, 6, 8)
    assert float(r.mask.min()) == 1.0           # no alpha -> all ones
    img, r = _run("erase", invert_mask=True)
    assert float(r.mask.max()) == 0.0
    rgba = np.concatenate([img, np.full((1, 6, 8, 1), 0.25, np.float32)], axis=3)
    P, pipe = mod("core.params"), mod("core.pipeline")
    p, _ = P.parse_params({"tool": "crop", "invert_mask": False})
    r = pipe.run_tool(rgba, p)
    assert r.image.shape[-1] == 4 and r.image_rgb.shape[-1] == 3 and abs(float(r.mask[0, 0, 0]) - 0.25) < 1e-6
    p, _ = P.parse_params({"tool": "crop", "invert_mask": True})
    assert abs(float(pipe.run_tool(rgba, p).mask[0, 0, 0]) - 0.75) < 1e-6


def test_background_mask_is_alpha_and_invert_flips_it():
    img = np.full((1, 40, 40, 3), 250 / 255, np.float32)
    img[0, 10:30, 10:30] = (10 / 255, 20 / 255, 30 / 255)
    _, r = _run("background", img=img, bg_mode="manual", bg_color="#fafafa")
    assert float(r.mask[0, 20, 20]) == 1.0 and float(r.mask[0, 2, 2]) == 0.0
    _, r = _run("background", img=img, bg_mode="manual", bg_color="#fafafa", invert_mask=True)
    assert float(r.mask[0, 20, 20]) == 0.0 and float(r.mask[0, 2, 2]) == 1.0
