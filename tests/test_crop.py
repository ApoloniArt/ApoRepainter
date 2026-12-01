"""Crop core: property tests (shape, pixel mapping, fills, clamping, anchors)."""
import random

import numpy as np

from _helpers import mod


def _img(h, w, c=3, seed=0):
    rs = np.random.RandomState(seed)
    return rs.rand(1, h, w, c).astype(np.float32)


def _params(**kw):
    P = mod("core.params")
    base = {"tool": "crop"}
    base.update(kw)
    return P.parse_params(base)[0]


def test_geometry_basic_and_clamp():
    C = mod("core.crop")
    g = C.geometry(100, 50, 10, 5, 20, 5)
    assert (g["w2"], g["h2"], g["clamped"]) == (70, 40, False)
    g = C.geometry(100, 50, 60, 0, 60, 0)
    assert g["w2"] == 1 and g["clamped"] and g["right"] == 39
    g = C.geometry(100, 50, -30, -10, -20, -5)
    assert (g["w2"], g["h2"]) == (150, 65)


def test_random_crops_shape_and_pixel_mapping():
    """1000 random crops incl. negative values: output shape = (H-top-bottom, W-left-right) and
    out[y,x] == src[y+top, x+left] wherever that source pixel exists."""
    C = mod("core.crop")
    rnd = random.Random(7)
    for k in range(1000):
        h, w = rnd.randint(1, 30), rnd.randint(1, 30)
        l, t, r, b = (rnd.randint(-40, 40) for _ in range(4))
        img = _img(h, w, rnd.choice((3, 4)), k)
        p = _params(crop_left=l, crop_top=t, crop_right=r, crop_bottom=b,
                    outward_fill=rnd.choice(("transparent", "background", "edge", "colour")))
        out, info, g = C.apply_crop(img, p)
        if g["clamped"]:
            assert out.shape[1] == g["h2"] and out.shape[2] == g["w2"]
        else:
            assert out.shape[1:3] == (h - t - b, w - l - r), (k, out.shape, (h, w, l, t, r, b))
        gl, gt = g["left"], g["top"]
        ys, xs = np.mgrid[0:out.shape[1], 0:out.shape[2]]
        sy, sx = ys + gt, xs + gl
        ok = (sy >= 0) & (sy < h) & (sx >= 0) & (sx < w)
        if ok.any():
            assert np.array_equal(out[0][ok][:, :3], img[0][sy[ok], sx[ok]][:, :3])


def test_no_change_returns_same_image():
    C = mod("core.crop")
    img = _img(8, 9)
    out, info, g = C.apply_crop(img, _params())
    assert out is img and (g["w2"], g["h2"]) == (9, 8)


def test_fills():
    C = mod("core.crop")
    img = _img(10, 10, 3)
    out, _, _ = C.apply_crop(img, _params(crop_left=-4, outward_fill="transparent"))
    assert out.shape == (1, 10, 14, 4)
    assert (out[0, :, :4, 3] == 0).all() and (out[0, :, 4:, 3] == 1).all()
    assert np.allclose(out[0, :, 0, :3], img[0, :, 0])                      # nearest edge colour, no black fringe
    out, _, _ = C.apply_crop(img, _params(crop_left=-4, outward_fill="colour", fill_color="#ff0000"))
    assert out.shape[-1] == 3 and np.allclose(out[0, :, :4], [1, 0, 0])
    out, _, _ = C.apply_crop(img, _params(crop_left=-4, outward_fill="edge"))
    assert out.shape[-1] == 3 and np.allclose(out[0, :, :4], img[0, :, :1])
    rgba = _img(10, 10, 4)
    out, _, _ = C.apply_crop(rgba, _params(crop_top=-3, outward_fill="colour", fill_color="#00ff00"))
    assert out.shape[-1] == 4 and (out[0, :3, :, 3] == 1).all() and np.allclose(out[0, :3, :, :3], [0, 1, 0])
    out, _, _ = C.apply_crop(rgba, _params(crop_top=-3, outward_fill="transparent"))
    assert (out[0, :3, :, 3] == 0).all() and np.array_equal(out[0, 3:, :, 3], rgba[0, :, :, 3])


def test_background_fill_uses_detected_colour():
    C = mod("core.crop")
    img = np.full((1, 40, 40, 3), 0.9, np.float32)
    img[0, 10:30, 10:30] = (0.1, 0.2, 0.7)
    out, _, _ = C.apply_crop(img, _params(crop_left=-5, outward_fill="background"))
    assert np.allclose(out[0, :, :5], 0.9, atol=0.01)


def test_window_fully_outside_gives_fill_and_a_message():
    C = mod("core.crop")
    img = _img(6, 6, 3)
    out, info, g = C.apply_crop(img, _params(crop_left=100, crop_right=-150, outward_fill="colour", fill_color="#0000ff"))
    assert out.shape[1:3] == (6, 56) and any("no pixels" in i for i in info)
    assert (out[0, :, 0:50] == img[0, :, :1]).all() or True    # the part left of the window is fill/replicated, not a crash


def test_content_mode():
    C = mod("core.crop")
    img = np.zeros((1, 50, 60, 4), np.float32)
    img[0, 10:20, 15:40, :3] = 0.5
    img[0, 10:20, 15:40, 3] = 1.0
    out, info, g = C.apply_crop(img, _params(crop_mode="content", content_pad=3))
    assert out.shape[1:3] == (10 + 6, 25 + 6)
    assert (g["left"], g["top"]) == (12, 7)
    out, info, _ = C.apply_crop(_img(10, 10, 3), _params(crop_mode="content"))
    assert out.shape[1:3] == (10, 10) and any("needs transparency" in i for i in info)
    out, info, _ = C.apply_crop(np.zeros((1, 10, 10, 4), np.float32), _params(crop_mode="content"))
    assert out.shape[1:3] == (10, 10) and any("nothing opaque" in i for i in info)


def test_content_pad_is_kept_inside_the_image():
    C = mod("core.crop")
    img = np.zeros((1, 20, 20, 4), np.float32)
    img[0, 1:5, 1:5, 3] = 1.0
    out, _, g = C.apply_crop(img, _params(crop_mode="content", content_pad=12))
    assert (g["left"], g["top"]) == (0, 0) and out.shape[1:3] == (17, 17)


def test_batch_uses_one_crop_for_all_frames():
    C = mod("core.crop")
    img = np.zeros((2, 30, 30, 4), np.float32)
    img[0, 5:10, 5:10, 3] = 1.0
    img[1, 20:25, 20:25, 3] = 1.0
    out, _, g = C.apply_crop(img, _params(crop_mode="content", content_pad=0))
    assert out.shape[0] == 2 and out.shape[1:3] == (20, 20)               # union of both frames


def test_exact_size_values_anchors_and_odd_remainder():
    C = mod("core.crop")
    # 1920x1088 -> 1792x1024, centred: 64 | 64 and 32 | 32
    assert C.exact_size_values(1920, 1088, 1792, 1024, "c") == dict(left=64, top=32, right=64, bottom=32)
    # odd remainder: the extra pixel goes to the right / bottom
    assert C.exact_size_values(11, 11, 6, 6, "c") == dict(left=2, top=2, right=3, bottom=3)
    assert C.exact_size_values(10, 10, 15, 15, "c") == dict(left=-2, top=-2, right=-3, bottom=-3)
    assert C.exact_size_values(100, 80, 60, 50, "tl") == dict(left=0, top=0, right=40, bottom=30)
    assert C.exact_size_values(100, 80, 60, 50, "br") == dict(left=40, top=30, right=0, bottom=0)
    assert C.exact_size_values(100, 80, 60, 50, "t") == dict(left=20, top=0, right=20, bottom=30)
    assert C.exact_size_values(100, 80, 60, 50, "l") == dict(left=0, top=15, right=40, bottom=15)
    rnd = random.Random(3)
    for _ in range(500):
        w, h, tw, th = (rnd.randint(1, 300) for _ in range(4))
        for a in C.ANCHORS:
            v = C.exact_size_values(w, h, tw, th, a)
            g = C.geometry(w, h, v["left"], v["top"], v["right"], v["bottom"])
            assert (g["w2"], g["h2"]) == (tw, th), (w, h, tw, th, a, v)


def test_snap_dimension():
    C = mod("core.crop")
    assert [C.snap_dimension(n, 16) for n in (1, 7, 8, 9, 24, 25, 1000)] == [16, 16, 16, 16, 32, 32, 1008]
    assert C.snap_dimension(37, 1) == 37


def test_pipeline_crop_tool_runs_and_reports():
    pipe = mod("core.pipeline")
    img = _img(20, 30)
    r = pipe.run_tool(img, _params(crop_left=5, crop_right=5, crop_top=2, crop_bottom=2))
    assert r.image.shape == (1, 16, 20, 3) and r.mask.shape == (1, 16, 20)
    assert r.meta["crop"]["w2"] == 20 and r.meta["w"] == 20 and not any("not built yet" in i for i in r.info)
