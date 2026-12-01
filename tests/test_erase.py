"""Erase core: geometry, quality floors on synthetic fixtures, determinism, selector, cache, safety."""
import time

import numpy as np

from _helpers import mod


def _fixtures():
    rng = np.random.default_rng(1)
    H, W = 400, 600
    yy, xx = np.mgrid[:H, :W]
    g = np.stack([0.2 + 0.6 * xx / W, 0.3 + 0.4 * yy / H, 0.5 + 0.3 * np.sin(xx / 200.)], -1)
    grad = np.clip(g + rng.normal(0, 0.02, g.shape), 0, 1)
    noise = np.clip(0.5 + rng.normal(0, 0.15, (H, W, 3)), 0, 1)
    s = (np.sin(2 * np.pi * xx / 24) > 0).astype(float) * 0.6 + 0.2
    stripes = np.stack([s, s * 0.9, s * 0.8], -1)
    return {"gradient": grad.astype(np.float32), "noise": noise.astype(np.float32), "stripes": stripes.astype(np.float32)}


CX, CY, R = 300, 200, 40


def _painted(E, truth):
    img = truth.copy()
    img[E.disk(truth.shape[0], truth.shape[1], CX, CY, 30)] = [0.9, 0.1, 0.1]
    return img


def _psnr_in_hole(E, out, truth):
    hole = E.disk(truth.shape[0], truth.shape[1], CX, CY, R)
    return E._psnr(out[hole], truth[hole])


def test_disk_and_window_geometry():
    E = mod("core.erase")
    d = E.disk(20, 30, 5, 5, 3)
    assert d.sum() == 29 and d[5, 5] and not d[5, 9]
    assert E.window_bounds(100, 200, 10, 10, 30) == (0, 41, 0, 41)             # clipped at the top left
    assert E.window_bounds(100, 200, 199, 99, 30) == (69, 100, 169, 200)       # clipped at the bottom right
    assert E.window_bounds(100, 200, -500, 10, 30) is None                      # nowhere near the picture
    a = E.feather_alpha(1, 30, 0, 0, 10, 4)[0]
    assert abs(a[10] - 1.0) < 1e-6 and abs(a[12] - 0.5) < 1e-6 and a[14] == 0.0 and a[0] == 1.0


def test_smooth_quality_on_gradient_and_selector_choices():
    E = mod("core.erase")
    fx = _fixtures()
    img = _painted(E, fx["gradient"])
    E.erase_one(img, CX, CY, R, "smooth", 6, True, np.random.default_rng(0))
    assert _psnr_in_hole(E, img, fx["gradient"]) >= 29.0
    assert E.choose_method(_painted(E, fx["gradient"]), CX, CY, R, 6)[0] == "smooth"
    assert E.choose_method(_painted(E, fx["stripes"]), CX, CY, R, 6)[0] == "texture"


def test_texture_rebuilds_stripes_much_better_than_smooth():
    E = mod("core.erase")
    fx = _fixtures()
    a = _painted(E, fx["stripes"]); E.erase_one(a, CX, CY, R, "smooth", 6, True, np.random.default_rng(0))
    b = _painted(E, fx["stripes"]); t0 = time.time()
    E.erase_one(b, CX, CY, R, "texture", 6, True, np.random.default_rng(0))
    dt = time.time() - t0
    ps, pt = _psnr_in_hole(E, a, fx["stripes"]), _psnr_in_hole(E, b, fx["stripes"])
    assert pt >= 17.0 and pt > ps + 6.0, (ps, pt)
    assert dt < 3.0, dt                                                          # budget is 1.5 s; slack for slow machines
    # nothing outside the circle (+ feather) changed
    far = ~E.disk(400, 600, CX, CY, R + 8)
    assert np.array_equal(b[far], _painted(E, fx["stripes"])[far])


def test_noise_texture_floor_with_any_method():
    E = mod("core.erase")
    fx = _fixtures()
    img = _painted(E, fx["noise"]); E.erase_one(img, CX, CY, R, "auto", 6, True, np.random.default_rng(0))
    assert _psnr_in_hole(E, img, fx["noise"]) >= 11.0


def test_deterministic_same_seed_same_pixels_and_cache_equals_fresh():
    E, P = mod("core.erase"), mod("core.params")
    fx = _fixtures()
    base = _painted(E, fx["stripes"])[None]
    ops = '{"v":1,"src":[600,400],"ops":[{"t":"erase","cx":300,"cy":200,"r":40},{"t":"erase","cx":120,"cy":90,"r":20,"m":"smooth"}]}'
    p, _ = P.parse_params({"tool": "erase", "ops_json": ops, "erase_method": "texture"})
    E.clear_cache()
    a, _, _ = E.apply_erase(base, p)
    b, _, _ = E.apply_erase(base, p, use_cache=False)
    c, _, _ = E.apply_erase(base, p)                                             # served from the cache
    assert np.array_equal(a, b) and np.array_equal(a, c)
    # adding a third mark reuses the first two (same pixels as computing everything fresh)
    ops3 = ops.replace("]}", ',{"t":"erase","cx":450,"cy":300,"r":15,"m":"smooth"}]}')
    p3, _ = P.parse_params({"tool": "erase", "ops_json": ops3, "erase_method": "texture"})
    d, _, _ = E.apply_erase(base, p3)
    e, _, _ = E.apply_erase(base, p3, use_cache=False)
    assert np.array_equal(d, e)


def test_marks_on_a_different_size_are_skipped_and_say_so():
    E, P = mod("core.erase"), mod("core.params")
    img = _fixtures()["gradient"][None, :100, :100]
    p, _ = P.parse_params({"tool": "erase", "ops_json": '{"v":1,"src":[640,480],"ops":[{"t":"erase","cx":50,"cy":50,"r":10}]}'})
    out, info, meta = E.apply_erase(img, p)
    assert out is img and "skipped" in " ".join(info) and meta["erase"].get("skipped")


def test_edge_cases_never_crash():
    E = mod("core.erase")
    rng = np.random.default_rng(0)
    img = np.random.default_rng(3).random((40, 50, 4)).astype(np.float32)        # RGBA
    for m in ("smooth", "texture", "auto"):
        for cx, cy, r in ((0, 0, 12), (49, 39, 30), (25, 20, 500), (-80, 20, 10), (25, 20, 2)):
            work = img.copy()
            E.erase_one(work, cx, cy, r, m, 6, True, rng)
            assert work.shape == img.shape and np.isfinite(work).all() and work.min() >= 0 and work.max() <= 1
    # alpha is rebuilt too: a transparent hole in an opaque picture becomes opaque again
    op = np.ones((60, 60, 4), np.float32) * 0.5
    op[..., 3] = 1.0
    op[25:35, 25:35, 3] = 0.0
    E.erase_one(op, 30, 30, 10, "smooth", 2, True, rng)
    assert op[30, 30, 3] > 0.99


def test_batch_and_zero_feather():
    E, P = mod("core.erase"), mod("core.params")
    fx = _fixtures()["gradient"]
    batch = np.stack([_painted(E, fx), _painted(E, fx)])
    p, _ = P.parse_params({"tool": "erase", "erase_feather": 0, "erase_method": "smooth",
                           "ops_json": '{"v":1,"src":[600,400],"ops":[{"t":"erase","cx":300,"cy":200,"r":40}]}'})
    out, _, _ = E.apply_erase(batch, p, use_cache=False)
    assert out.shape == batch.shape
    for f in range(2):
        assert _psnr_in_hole(E, out[f], fx) >= 29.0
    inside = E.disk(400, 600, CX, CY, 38)
    assert not np.allclose(out[0][inside], batch[0][inside])
    assert np.array_equal(out[0][~E.disk(400, 600, CX, CY, 41)], batch[0][~E.disk(400, 600, CX, CY, 41)])


def test_nothing_outside_the_marks_ever_changes():
    """Property test: after many random marks (all methods, hard-edged picture, with the cache in use) every pixel
    farther than radius + feather + 1 from every mark is bit-identical to the source."""
    E, P = mod("core.erase"), mod("core.params")
    rng = np.random.default_rng(11)
    H, W = 300, 260
    img = np.zeros((H, W, 3), np.float32)
    for _ in range(40):                                          # flat coloured blocks = hard edges, like illustrations
        y, x, h, w = rng.integers(0, H - 20), rng.integers(0, W - 20), rng.integers(10, 90), rng.integers(10, 90)
        img[y:y + h, x:x + w] = rng.random(3)
    ops = []
    for i in range(14):
        ops.append({"t": "erase", "cx": int(rng.integers(0, W)), "cy": int(rng.integers(0, H)), "r": int(rng.integers(5, 45)),
                    "m": ["auto", "smooth", "texture"][i % 3]})
    import json
    E.clear_cache()
    for n in (5, 9, 14):                                         # growing history: later calls reuse the cache
        p, _ = P.parse_params({"tool": "erase", "erase_feather": 6, "ops_json": json.dumps({"v": 1, "src": [W, H], "ops": ops[:n]})})
        out, _, _ = E.apply_erase(img[None], p)
        yy, xx = np.mgrid[:H, :W]
        near = np.zeros((H, W), bool)
        for o in ops[:n]:
            near |= (xx - o["cx"]) ** 2 + (yy - o["cy"]) ** 2 <= (o["r"] + 6 + 1.5) ** 2
        assert np.array_equal(out[0][~near], img[~near]), "pixels changed outside the marks (n=%d)" % n


def test_auto_does_not_choose_texture_for_flat_hard_edged_art():
    E = mod("core.erase")
    rng = np.random.default_rng(5)
    img = np.zeros((300, 400, 3), np.float32)
    for _ in range(30):                                          # flat colour blocks, no texture at all
        y, x, h, w = rng.integers(0, 260), rng.integers(0, 360), rng.integers(20, 120), rng.integers(20, 120)
        img[y:y + h, x:x + w] = rng.random(3)
    picks = [E.choose_method(img, cx, cy, 30, 6)[0] for cx, cy in ((200, 150), (120, 120), (280, 180), (200, 100))]
    assert picks.count("smooth") >= 3, picks
