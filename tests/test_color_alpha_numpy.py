"""Colour-to-alpha: production code (run here on numpy through core/backend.py) vs the verified
reference, the golden vectors, and independent fixtures."""
import importlib.util
import json
import os
import zipfile

import numpy as np

from _helpers import ROOT, Skip, check_golden, mod

REF = os.path.join(ROOT, "reference")


def _ref():
    spec = importlib.util.spec_from_file_location("ref_c2a", os.path.join(REF, "ref_color_to_alpha.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_golden_vectors():
    ca = mod("core.color_alpha")
    cases = json.load(open(os.path.join(REF, "golden_vectors.json")))
    assert len(cases) == 14
    for c in cases:
        px = np.array(c["pixel"], np.float32).reshape(1, 1, 3) / 255.0
        fg, al = ca.color_to_alpha(px, c["bg"], **c["params"])
        check_golden(c, fg[0, 0] * 255.0, float(al[0, 0]))


def test_alpha_matches_reference_and_colour_composites_back():
    """alpha == reference on random images; fg: opaque pixels untouched and
    alpha*fg + (1-alpha)*bg == original pixel (the reason for un-mixing by alpha)."""
    ca, ref = mod("core.color_alpha"), _ref()
    rs = np.random.RandomState(7)
    worst_a = worst_c = 0.0
    for _ in range(60):
        h, w = rs.randint(3, 30), rs.randint(3, 30)
        img8 = rs.randint(0, 256, (h, w, 3)).astype(np.float64)
        if rs.rand() < 0.5:
            img8[rs.rand(h, w) < 0.4] = [252, 253, 249]
        bg = rs.choice([0, 2, 24, 100, 128, 231, 232, 251, 255], 3) if rs.rand() < 0.5 else [252, 253, 249]
        kw = dict(direction=rs.choice(["auto", "both", "darker", "lighter"]),
                  tolerance=float(rs.choice([0.0, 0.05, 0.2])), snap=float(rs.choice([0.25, 0.5, 0.95, 1.0])))
        if kw["snap"] <= kw["tolerance"]:
            kw["snap"] = 1.0
        fg_r, al_r = ref.color_to_alpha(img8, bg, **kw)
        fg, al = ca.color_to_alpha((img8 / 255.0).astype(np.float32), bg, kw["direction"], kw["tolerance"], kw["snap"])
        worst_a = max(worst_a, float(np.abs(al - al_r).max()))
        f255 = fg * 255.0
        opaque = al >= 0.999
        assert np.abs(f255[opaque] - img8[opaque]).max(initial=0) <= 0.01     # opaque pixels are NOT recoloured
        ok = (al > 0.05) & (f255.min(-1) > 0.01) & (f255.max(-1) < 254.99)   # skip clipped values
        comp = al[..., None] * f255 + (1 - al[..., None]) * np.array(bg, float)
        if ok.any():
            worst_c = max(worst_c, float(np.abs(comp[ok] - img8[ok]).max()))
    assert worst_a <= 1 / 255, worst_a
    assert worst_c <= 1.5, worst_c


def test_low_threshold_does_not_brighten_a_dark_photo():
    """The v0.2.1 bug: solid_threshold 0.25 on black made opaque pixels neon-bright."""
    ca = mod("core.color_alpha")
    px = np.array([150, 40, 40], np.float32).reshape(1, 1, 3) / 255.0
    fg, al = ca.color_to_alpha(px, [0, 0, 0], "auto", 0.05, 0.25)
    assert float(al[0, 0]) == 1.0
    assert np.abs(fg[0, 0] * 255.0 - [150, 40, 40]).max() < 0.01


def test_estimate_background_matches_reference():
    ca, ref = mod("core.color_alpha"), _ref()
    rs = np.random.RandomState(3)
    for (h, w) in ((100, 160), (7, 9), (40, 3), (1, 1), (2, 50)):
        img8 = np.full((h, w, 3), (252, 253, 249), np.float64)
        img8 += rs.randint(-3, 4, img8.shape)
        img8[h // 3:2 * h // 3, w // 3:2 * w // 3] = (10, 20, 200)
        img8 = np.clip(img8, 0, 255)
        bg_r, conf_r = ref.estimate_background(img8)
        bg, conf = ca.estimate_background((img8 / 255.0).astype(np.float32))
        assert np.abs(np.array(bg) - bg_r).max() < 1e-3, (h, w, bg, bg_r)
        assert abs(conf - conf_r) < 1e-9, (h, w, conf, conf_r)
    # non-flat border -> low confidence
    noisy = rs.randint(0, 256, (60, 60, 3)).astype(np.float32) / 255.0
    assert ca.estimate_background(noisy)[1] < 0.6


def _bfs_border_connected(bgish):
    h, w = bgish.shape
    seen = np.zeros_like(bgish)
    stack = [(y, x) for y in range(h) for x in range(w)
             if bgish[y, x] and (y in (0, h - 1) or x in (0, w - 1))]
    for y, x in stack:
        seen[y, x] = True
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < h and 0 <= nx < w and bgish[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                stack.append((ny, nx))
    return seen


def _check_border(alpha, ca):
    out = ca.border_connected_only(alpha.copy())
    bgish = alpha < 0.5
    expect = alpha.copy()
    expect[bgish & ~_bfs_border_connected(bgish)] = 1.0
    assert np.array_equal(out, expect)
    return out


def test_border_connected_ring_pocket_and_diagonal():
    ca = mod("core.color_alpha")
    a = np.ones((40, 40), np.float32)
    a[:6] = 0; a[-6:] = 0; a[:, :6] = 0; a[:, -6:] = 0          # background frame
    a[15:25, 15:25] = 1.0; a[18:22, 18:22] = 0.0                # enclosed pocket (the "white eye")
    out = _check_border(a, ca)
    assert out[20, 20] == 1.0 and out[2, 2] == 0.0
    d = np.ones((9, 9), np.float32)                              # 8-connected diagonal gap must NOT connect
    for i in range(9):
        d[i, i] = 0.0
    _check_border(d, ca)


def test_border_connected_spiral():
    ca = mod("core.color_alpha")
    n = 41
    a = np.ones((n, n), np.float32)
    y, x, dy, dx = 0, 0, 0, 1
    seen = set()
    for _ in range(n * n):                                       # carve a spiral corridor from the border inwards
        a[y, x] = 0.0
        seen.add((y, x))
        ny, nx = y + dy, x + dx
        if not (0 <= ny < n and 0 <= nx < n) or (ny, nx) in seen or \
                (0 <= ny + dy < n and 0 <= nx + dx < n and (ny + dy, nx + dx) in seen):
            dy, dx = dx, -dy
            ny, nx = y + dy, x + dx
            if not (0 <= ny < n and 0 <= nx < n) or (ny, nx) in seen:
                break
        y, x = ny, nx
    assert (a < 0.5).sum() > 300
    out = _check_border(a, ca)
    assert (out < 0.5).sum() == (a < 0.5).sum()                  # the whole corridor is reachable


def test_border_connected_vs_scipy_if_available():
    try:
        import scipy  # noqa
    except Exception:
        raise Skip("scipy not installed (only used to cross-check)")
    ca, ref = mod("core.color_alpha"), _ref()
    rs = np.random.RandomState(11)
    for _ in range(8):
        a = (rs.rand(50, 60) > 0.55).astype(np.float32)
        assert np.array_equal(ca.border_connected_only(a.copy()), ref.border_connected_only(a.copy()))


def _logo_like():
    img = np.full((60, 90, 3), 252.0 / 255, np.float32)
    img[20:40, 30:60] = (122 / 255, 0, 224 / 255)
    img[28:32, 40:50] = 252.0 / 255                              # a hole (counter) inside
    return img


def test_remove_background_end_to_end():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = _logo_like()[None]
    p, _ = P.parse_params({"tool": "background"})
    r = pipe.run_tool(img, p, "t")
    assert r.image.shape == (1, 60, 90, 4)
    al = r.image[0, ..., 3]
    assert al[0, 0] == 0.0 and al[30, 35] == 1.0 and al[30, 45] == 0.0     # counter cleared (global scope)
    assert any("Background detected: #fcfdf9" in i or "Background detected: #fcfcfc" in i for i in r.info), r.info
    assert not np.isnan(r.image).any()
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected"})
    al = pipe.run_tool(img, p).image[0, ..., 3]
    assert al[30, 45] == 1.0 and al[0, 0] == 0.0                           # enclosed counter stays opaque
    p, _ = P.parse_params({"tool": "background", "bg_mode": "manual", "bg_color": "#fcfcfc"})
    r = pipe.run_tool(img, p)
    assert any("manual" in i for i in r.info)


def test_rgba_input_alpha_is_multiplied_and_batch_uses_frame_one():
    pipe, P = mod("core.pipeline"), mod("core.params")
    base = _logo_like()
    rgba = np.concatenate([base, np.full((60, 90, 1), 0.5, np.float32)], axis=2)[None]
    p, _ = P.parse_params({"tool": "background"})
    r = pipe.run_tool(rgba, p)
    assert abs(float(r.image[0, 30, 35, 3]) - 0.5) < 1e-6 and r.image[0, 0, 0, 3] == 0.0
    green = np.full((60, 90, 3), (0, 1, 0), np.float32)
    batch = np.stack([base, green])
    r = pipe.run_tool(batch, p)
    assert r.image.shape == (2, 60, 90, 4)
    assert any("reused for all 2 frames" in i for i in r.info)
    assert r.image[1, 0, 0, 3] == 1.0       # frame 2 judged against frame 1's near-white background


def test_non_flat_background_warns():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = np.random.RandomState(5).rand(1, 80, 80, 3).astype(np.float32)
    p, _ = P.parse_params({"tool": "background"})
    r = pipe.run_tool(img, p)
    assert any("not flat" in i for i in r.info), r.info


def test_logo_regression_if_logos_zip_present():
    """Optional: put logos.zip (the 43 logos) into the reference/ folder to run this."""
    zp = os.path.join(REF, "logos.zip")
    if not os.path.isfile(zp):
        raise Skip("reference/logos.zip not present (optional regression, needs the 43 logos)")
    from PIL import Image
    import io
    ca, pipe, P = mod("core.color_alpha"), mod("core.pipeline"), mod("core.params")
    base = {os.path.basename(e["file"]): e for e in json.load(open(os.path.join(REF, "logo_regression_baseline.json")))}
    z = zipfile.ZipFile(zp)
    done = 0
    for n in z.namelist():
        e = base.get(os.path.basename(n))
        if not e:
            continue
        a = np.asarray(Image.open(io.BytesIO(z.read(n))).convert("RGB")).astype(np.float32) / 255.0
        bg, conf = ca.estimate_background(a)
        assert max(abs(x - y) for x, y in zip(bg, e["bg"])) <= 1.0 and abs(conf - e["confidence"]) < 2e-3, n
        p, _ = P.parse_params({"tool": "background"})
        al = pipe.run_tool(a[None], p).image[0, ..., 3]
        assert abs(float(al.mean()) - e["alpha_mean"]) < 5e-4, (n, float(al.mean()), e["alpha_mean"])
        assert abs(float((al > 0.99).mean()) - e["opaque_frac"]) < 5e-4, n
        done += 1
    assert done > 0, "no logo in the zip matched the baseline file names"


def _photo_on_black(h=120, w=160):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.zeros((h, w, 3), np.float32)
    blob = ((yy - h / 2) ** 2 / (h / 2.4) ** 2 + (xx - w / 2) ** 2 / (w / 3) ** 2) < 1
    rs = np.random.RandomState(2)
    img[blob] = (0.15 + 0.45 * rs.rand(int(blob.sum()), 3)).astype(np.float32)    # mid-tone, not near-white
    return img[None]


def test_dull_photo_on_black_gets_a_hint_and_lower_threshold_fixes_it():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = _photo_on_black()
    p, _ = P.parse_params({"tool": "background"})
    r = pipe.run_tool(img, p)
    assert any("partly opaque" in i for i in r.info), r.info
    a = r.image[0, ..., 3]
    assert float(((a > 0.02) & (a < 0.98)).sum()) / float((a > 0.02).sum()) > 0.5      # the dulling cause
    p, _ = P.parse_params({"tool": "background", "solid_threshold": 0.25})
    r2 = pipe.run_tool(img, p)
    assert not any("partly opaque" in i for i in r2.info), r2.info
    a2 = r2.image[0, ..., 3]
    assert float((a2 > 0.98).sum()) / float((a2 > 0.02).sum()) > 0.9


def test_flat_logo_gets_no_hint():
    pipe, P = mod("core.pipeline"), mod("core.params")
    p, _ = P.parse_params({"tool": "background"})
    r = pipe.run_tool(_logo_like()[None], p)
    assert not any("partly opaque" in i for i in r.info), r.info


def test_border_connected_forced_opaque_pixels_keep_their_original_colour():
    """v0.2.3 bug: pixels forced opaque by scope=border_connected kept the brightened edge colour
    (blue/teal speckles in dark areas of a subject)."""
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = np.zeros((40, 40, 3), np.float32)
    img[10:30, 10:30] = (0.8, 0.7, 0.2)                       # bright subject
    img[18:22, 18:22] = (6 / 255, 3 / 255, 9 / 255)           # dark pocket inside it
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.05,
                           "solid_threshold": 0.15})
    out = pipe.run_tool(img[None], p).image[0]
    assert out[20, 20, 3] == 1.0
    assert np.abs(out[20, 20, :3] - img[20, 20]).max() < 1e-6          # colour untouched, not brightened
    assert out[2, 2, 3] == 0.0 and out[15, 15, 3] == 1.0


def test_photo_on_dark_background_recipe():
    """border_connected + tolerance 0.08 + solid_threshold 0.15 keeps a dark-edged subject solid."""
    pipe, P = mod("core.pipeline"), mod("core.params")
    rs = np.random.RandomState(4)
    img = (rs.rand(1, 120, 160, 3) * 0.03).astype(np.float32)             # near-black noisy background
    yy, xx = np.mgrid[0:120, 0:160]
    blob = ((yy - 60) ** 2 / 45.0 ** 2 + (xx - 80) ** 2 / 55.0 ** 2) < 1
    base = np.stack([0.35 + 0.3 * xx / 160.0, 0.30 + 0.3 * yy / 120.0, 0.45 + 0 * xx], -1)   # smooth colours like a photo
    img[0][blob] = (base[blob] + 0.04 * rs.randn(int(blob.sum()), 3)).clip(0.1, 1).astype(np.float32)
    img[0, 55:65, 70:90] = 0.02                                           # very dark patch inside the subject
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.08,
                           "solid_threshold": 0.15})
    a = pipe.run_tool(img, p).image[0, ..., 3]
    assert (a[blob & ~((yy >= 55) & (yy < 65) & (xx >= 70) & (xx < 90))] > 0.98).mean() > 0.97
    assert a[60, 80] == 1.0                                               # dark patch stays solid
    assert (a[~blob] < 0.02).mean() > 0.99                                # background removed


def _aa_disc(n=120, r=40.0, col=(0.9, 0.6, 0.3), bgc=0.0):
    """Anti-aliased disc on a flat background (4x supersampled) and its true coverage."""
    ss = 4
    yy, xx = np.mgrid[0:n * ss, 0:n * ss] / ss
    inside = ((yy - n / 2) ** 2 + (xx - n / 2) ** 2) < r * r
    cov = inside.reshape(n, ss, n, ss).mean(axis=(1, 3)).astype(np.float32)
    colr = np.array(col, np.float32)
    img = cov[..., None] * colr + (1 - cov[..., None]) * np.float32(bgc)
    return img[None].astype(np.float32), cov


def test_edge_band_follows_true_coverage_better_than_a_hard_cut():
    """v0.2.4: the cut-out edge must follow the real anti-aliasing (no dark fringe)."""
    pipe, P = mod("core.pipeline"), mod("core.params")
    img, cov = _aa_disc()
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.08,
                           "solid_threshold": 0.15})
    out = pipe.run_tool(img, p).image[0]
    a, rgb = out[..., 3], out[..., :3]
    edge = (cov > 0.02) & (cov < 0.98)
    assert np.abs(a - cov)[edge].mean() < 0.12, np.abs(a - cov)[edge].mean()
    # composited back on the original black it must look like the input (no colour error)
    comp = a[..., None] * rgb
    assert np.abs(comp - img[0]).max() < 0.06
    # semi-transparent edge pixels carry the full subject colour, not a darkened one
    sel = edge & (a < 0.9) & (a > 0.1)
    assert sel.any() and np.abs(rgb[sel] - np.array([0.9, 0.6, 0.3])).max() < 0.08


def test_holes_keep_vs_remove_on_a_ring():
    pipe, P = mod("core.pipeline"), mod("core.params")
    yy, xx = np.mgrid[0:100, 0:100]
    d2 = (yy - 50) ** 2 + (xx - 50) ** 2
    ring = (d2 < 40 ** 2) & (d2 >= 15 ** 2)
    img = np.zeros((1, 100, 100, 3), np.float32)
    img[0][ring] = (0.9, 0.5, 0.2)
    base = {"tool": "background", "scope": "border_connected", "tolerance": 0.08, "solid_threshold": 0.15}
    keep = pipe.run_tool(img, P.parse_params(dict(base, holes="keep"))[0]).image[0, ..., 3]
    rem = pipe.run_tool(img, P.parse_params(dict(base, holes="remove", hole_min_size=100))[0]).image[0, ..., 3]
    assert keep[50, 50] == 1.0 and rem[50, 50] == 0.0
    assert rem[50, 50 + 28] == 1.0 and rem[2, 2] == 0.0                  # the ring itself stays


def test_holes_remove_keeps_small_dark_details_inside_the_subject():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = np.zeros((1, 80, 80, 3), np.float32)
    img[0, 10:70, 10:70] = (0.8, 0.7, 0.3)
    img[0, 38:41, 38:41] = 0.0                                           # 3x3 black pupil, area 9 < 25
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.08,
                           "solid_threshold": 0.15, "holes": "remove"})
    assert pipe_alpha(img, p)[39, 39] == 1.0


def pipe_alpha(img, p):
    return mod("core.pipeline").run_tool(img, p).image[0, ..., 3]


def test_flood_fill_fallback_equals_scipy():
    ca = mod("core.color_alpha")
    rs = np.random.RandomState(1)
    m = rs.rand(60, 70) < 0.55
    m[0, :] = True
    want = ca.reach_from_border(m)
    saved = ca._scipy_label
    try:
        ca._scipy_label = lambda: None
        got = ca.reach_from_border(m)
    finally:
        ca._scipy_label = saved
    assert (want == got).all()


def test_border_connected_is_fast_on_a_big_image():
    import time
    pipe, P = mod("core.pipeline"), mod("core.params")
    img, _ = _aa_disc(n=1024, r=400.0)
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.08,
                           "solid_threshold": 0.15})
    pipe.run_tool(img, p)
    t = time.time()
    pipe.run_tool(img, p)
    assert time.time() - t < 3.0, "too slow: %.2fs" % (time.time() - t)


def test_hole_min_size_keeps_pupils_but_removes_the_big_hole():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = np.zeros((1, 120, 120, 3), np.float32)
    img[0, 10:110, 10:110] = (0.8, 0.6, 0.3)
    img[0, 40:80, 40:80] = 0.0                          # 1600 px hole
    img[0, 20:26, 20:26] = 0.0                          # 36 px pupil
    base = {"tool": "background", "scope": "border_connected", "tolerance": 0.08,
            "solid_threshold": 0.15, "holes": "remove"}
    a = pipe_alpha(img, P.parse_params(dict(base, hole_min_size=500))[0])
    assert a[60, 60] == 0.0 and a[22, 22] == 1.0
    a = pipe_alpha(img, P.parse_params(dict(base, hole_min_size=5000))[0])
    assert a[60, 60] == 1.0


def test_leak_guard_keeps_dark_pocket_behind_a_thin_gap_but_not_open_background():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = np.zeros((1, 100, 100, 3), np.float32)
    img[0, 20:80, 20:80] = (0.8, 0.6, 0.3)
    img[0, 40:60, 40:60] = 0.0                          # dark pocket inside the subject
    img[0, 49:51, 20:40] = 0.0                          # 2 px channel joining it to the outside
    base = {"tool": "background", "scope": "border_connected", "tolerance": 0.08, "solid_threshold": 0.15}
    off = pipe_alpha(img, P.parse_params(dict(base, leak_guard=0))[0])
    on = pipe_alpha(img, P.parse_params(dict(base, leak_guard=3))[0])
    assert off[50, 50] == 0.0                           # leaks without the guard
    assert on[50, 50] == 1.0                            # solid with the guard
    assert on[2, 2] == 0.0 and on[50, 5] == 0.0         # open background is still removed
    assert (on[20:80, 20:80, ][..., None] >= 0).all()


def test_leak_guard_zero_changes_nothing():
    pipe, P = mod("core.pipeline"), mod("core.params")
    img, _ = _aa_disc()
    base = {"tool": "background", "scope": "border_connected", "tolerance": 0.08, "solid_threshold": 0.15}
    a = pipe.run_tool(img, P.parse_params(base)[0]).image
    b = pipe.run_tool(img, P.parse_params(dict(base, leak_guard=0))[0]).image
    assert np.array_equal(a, b)
    c = pipe.run_tool(img, P.parse_params(dict(base, leak_guard=4))[0]).image
    assert np.abs(c[..., 3] - a[..., 3]).max() < 0.2        # a clean disc is barely affected


def test_holes_remove_keeps_a_pupil_in_a_dark_iris_but_removes_a_hole_in_bright_colour():
    """v0.2.6: a hole must be ringed by colour clearly unlike the background; a pupil in a dark iris is not."""
    pipe, P = mod("core.pipeline"), mod("core.params")
    img = np.zeros((1, 260, 260, 3), np.float32)
    img[0, 40:220, 40:220] = (0.9, 0.7, 0.4)                 # bright body
    img[0, 70:110, 70:110] = (0.22, 0.14, 0.10)                # dark brown iris (raw about 0.22)
    img[0, 80:100, 80:100] = 0.0                               # black pupil, 400 px
    img[0, 130:180, 130:180] = 0.0                           # 2500 px hole ringed by bright colour
    p, _ = P.parse_params({"tool": "background", "scope": "border_connected", "tolerance": 0.08,
                           "solid_threshold": 0.15, "holes": "remove", "hole_min_size": 100})
    a = pipe_alpha(img, p)
    assert a[90, 90] == 1.0, "pupil must stay solid"
    assert a[155, 155] == 0.0, "bright-ringed hole must go"
