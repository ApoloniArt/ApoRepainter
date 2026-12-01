"""Preview/detect logic (no web framework): validation, preview == pipeline output, size headers, security."""
import json
import os
import tempfile

import numpy as np
from PIL import Image

from _helpers import mod


def _mk_dirs(tmp):
    d = {t: os.path.join(tmp, t) for t in ("input", "output", "temp")}
    for p in d.values():
        os.makedirs(p, exist_ok=True)
    return d


def _png(path, w=40, h=30, bg=(250, 250, 250), fg=(10, 20, 30)):
    a = np.full((h, w, 3), bg, np.uint8)
    a[8:22, 10:30] = fg
    Image.fromarray(a).save(path)


def test_preview_runs_the_same_pipeline_and_reports_exact_size():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        _png(os.path.join(dirs["input"], "a.png"))
        for tool, extra, size in (("crop", {"crop_left": 5, "crop_right": 7, "crop_top": 1}, (28, 29)),
                                  ("background", {}, (40, 30))):
            st = dict(extra, tool=tool)
            png, h = pv.render_preview({"src": {"kind": "file", "name": "a.png"}, "state": st}, dirs)
            assert h["X-Apo-Size"] == "%dx%d" % size and float(h["X-Apo-Scale"]) == 1.0
            im = Image.open(__import__("io").BytesIO(png))
            assert im.size == size
            assert json.loads(h["X-Apo-Meta"])["w"] == size[0]
        assert json.loads(h["X-Apo-Meta"])["tool"] == "background" and "Background detected" in h["X-Apo-Info"]


def test_preview_pixels_equal_the_pipeline_output():
    pv, pipe, P, S = mod("core.preview"), mod("core.pipeline"), mod("core.params"), mod("core.source")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        _png(os.path.join(dirs["input"], "a.png"))
        st = {"tool": "background", "tolerance": 0.08, "solid_threshold": 0.15, "scope": "border_connected"}
        png, _ = pv.render_preview({"src": {"kind": "file", "name": "a.png"}, "state": st}, dirs)
        got = np.asarray(Image.open(__import__("io").BytesIO(png)))
        src = S.resolve_source(None, "a.png", dirs)
        want = pv.to_uint8(pipe.run_tool(src.array, P.parse_params(st)[0]).image[0])
        assert np.array_equal(got, want)


def test_large_result_is_downscaled_for_display_but_size_header_is_exact():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        _png(os.path.join(dirs["input"], "big.png"), 600, 300)
        png, h = pv.render_preview({"src": {"kind": "file", "name": "big.png"}, "state": {"tool": "crop"},
                                    "display_max": 300}, dirs)
        assert h["X-Apo-Size"] == "600x300" and abs(float(h["X-Apo-Scale"]) - 0.5) < 1e-6
        assert Image.open(__import__("io").BytesIO(png)).size == (300, 150)


def test_bad_requests_give_clear_errors_not_crashes():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        bad = [
            ({}, "source"),
            ({"src": None}, "source"),
            ({"src": {"kind": "temp", "id": "../../etc/passwd"}}, "Bad source id"),
            ({"src": {"kind": "temp", "id": "g" * 20}}, "Bad source id"),
            ({"src": {"kind": "file", "name": "../x.png"}}, "not allowed"),
            ({"src": {"kind": "file", "name": "/etc/passwd"}}, "not allowed"),
            ({"src": {"kind": "file", "name": "C:\\x.png"}}, "not allowed"),
            ({"src": {"kind": "file", "name": ""}}, "Choose an image"),
            ({"src": {"kind": "file", "name": "nope.png"}}, "not found"),
            ({"src": {"kind": "file", "name": "a.txt"}}, "Unsupported"),
            ({"src": {"kind": "weird"}}, "Unknown"),
            ({"src": {"kind": "file", "name": 5}}, "Choose an image"),
        ]
        for payload, word in bad:
            try:
                pv.render_preview(payload, dirs)
            except pv.PreviewError as e:
                assert word.lower() in e.message.lower(), (payload, e.message)
            else:
                raise AssertionError("accepted: %r" % (payload,))


def test_state_with_nulls_and_junk_never_raises():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        _png(os.path.join(dirs["input"], "a.png"))
        for st in (None, [], "x", {"tool": None, "crop_left": None, "tolerance": "abc", "ops_json": 5}):
            png, h = pv.render_preview({"src": {"kind": "file", "name": "a.png"}, "state": st}, dirs)
            assert png[:4] == b"\x89PNG"


def test_parse_body_limits_and_shapes():
    pv = mod("core.preview")
    for raw in (b"x" * (pv.MAX_BODY_BYTES + 1), b"{bad", b"[1,2]", None):
        try:
            pv.parse_body(raw)
        except pv.PreviewError:
            pass
        else:
            raise AssertionError(raw)
    assert pv.parse_body(b"") == {}


def test_socket_image_round_trip_through_temp_store():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        img = np.random.RandomState(1).rand(1, 20, 24, 3).astype(np.float32)
        sid = pv.save_temp_source(img, dirs["temp"])
        assert sid and pv.SRC_ID_RE.match(sid)
        assert pv.save_temp_source(img, dirs["temp"]) == sid                 # same image, same id
        png, h = pv.render_preview({"src": {"kind": "temp", "id": sid}, "state": {"tool": "crop", "crop_left": 4}}, dirs)
        assert h["X-Apo-Size"] == "20x20"
        assert pv.save_temp_source(img + 0.01, dirs["temp"]) != sid


def test_detect_background():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        _png(os.path.join(dirs["input"], "a.png"), bg=(251, 251, 250))
        r = pv.detect_background({"src": {"kind": "file", "name": "a.png"}}, dirs)
        assert r["bg"] == "#fbfbfa" and r["confidence"] > 0.9


def test_file_in_subfolder_is_found_and_traversal_via_subfolder_is_blocked():
    pv = mod("core.preview")
    with tempfile.TemporaryDirectory() as tmp:
        dirs = _mk_dirs(tmp)
        os.makedirs(os.path.join(dirs["input"], "sub"))
        _png(os.path.join(dirs["input"], "sub", "b.png"))
        png, h = pv.render_preview({"src": {"kind": "file", "name": "b.png", "subfolder": "sub"}, "state": {}}, dirs)
        assert h["X-Apo-Size"] == "40x30"
        try:
            pv.render_preview({"src": {"kind": "file", "name": "b.png", "subfolder": "../.."}, "state": {}}, dirs)
        except pv.PreviewError:
            pass
        else:
            raise AssertionError("subfolder traversal accepted")
