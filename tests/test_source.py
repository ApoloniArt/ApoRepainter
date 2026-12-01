import os
import tempfile

import numpy as np

from _helpers import Skip, mod


def S():
    return mod("core.source")


def _dirs(tmp):
    d = {}
    for t in ("input", "output", "temp"):
        d[t] = os.path.join(tmp, t)
        os.makedirs(d[t])
    return d


def _png(path, mode="RGB", size=(8, 6), color=None, **kw):
    from PIL import Image
    Image.new(mode, size, color if color is not None else (10, 20, 30)).save(path, **kw)


def test_socket_overrides_file():
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        _png(os.path.join(d["input"], "a.png"))
        sock = np.zeros((2, 4, 5, 3), np.float32)
        r = s.resolve_source(sock, "a.png", d)
        assert r.kind == "socket" and r.shape == (2, 4, 5, 3)
        r = s.resolve_source(None, "a.png", d)
        assert r.kind == "file" and r.shape == (1, 6, 8, 3)
        assert abs(float(r.array[0, 0, 0, 0]) - 10 / 255) < 1e-6


def test_missing_and_empty_name_give_clear_error():
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        for name in (None, "", "   ", "nope.png"):
            try:
                s.resolve_source(None, name, d)
            except s.SourceError as e:
                assert str(e)
            else:
                raise AssertionError("no error for %r" % (name,))


def test_annotated_names():
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        _png(os.path.join(d["output"], "o.png"))
        _png(os.path.join(d["temp"], "t.png"))
        assert s.resolve_source(None, "o.png [output]", d).kind == "file"
        assert s.resolve_source(None, "t.png [temp]", d).kind == "file"
        assert s.split_annotation("x y.png [input]") == ("x y.png", "input")
        assert s.split_annotation("plain.png") == ("plain.png", "input")


def test_path_traversal_and_outside_rejected():
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        _png(os.path.join(tmp, "secret.png"))
        os.makedirs(os.path.join(d["input"], "sub"))
        _png(os.path.join(d["input"], "sub", "ok.png"))
        for bad in ("../secret.png", "..\\secret.png", "sub/../../secret.png",
                    os.path.join(tmp, "secret.png"), "/etc/passwd.png", "C:\\x.png", "a\x00.png",
                    "x.txt", "evil.png [bogus]"):
            try:
                s.resolve_input_path(bad, d)
            except s.SourceError:
                pass
            else:
                raise AssertionError("accepted %r" % bad)
        assert s.resolve_input_path("sub/ok.png", d).endswith("ok.png")


def test_symlink_escape_rejected():
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        _png(os.path.join(tmp, "secret.png"))
        try:
            os.symlink(os.path.join(tmp, "secret.png"), os.path.join(d["input"], "link.png"))
        except (OSError, NotImplementedError, AttributeError):
            raise Skip("symlinks not available here")
        try:
            s.resolve_input_path("link.png", d)
        except s.SourceError:
            return
        raise AssertionError("symlink escape accepted")


def test_modes_rgba_palette_grey_16bit_animated():
    from PIL import Image
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "x.png")
        Image.new("RGBA", (4, 3), (255, 0, 0, 128)).save(p)
        a = s.load_image_file(p)
        assert a.shape == (3, 4, 4) and abs(a[0, 0, 3] - 128 / 255) < 1e-6
        Image.new("L", (4, 3), 100).save(p)
        a = s.load_image_file(p)
        assert a.shape == (3, 4, 3) and abs(a[0, 0, 1] - 100 / 255) < 1e-6
        im = Image.new("P", (4, 3), 1); im.putpalette([0, 0, 0, 10, 200, 30] + [0] * 762)
        im.save(p)
        a = s.load_image_file(p)
        assert a.shape == (3, 4, 3) and abs(a[0, 0, 1] - 200 / 255) < 1e-6
        im = Image.new("P", (4, 3), 0); im.putpalette([9, 9, 9] * 256); im.info["transparency"] = 0
        im.save(p, transparency=0)
        assert s.load_image_file(p).shape[2] == 4
        a16 = Image.fromarray(np.full((3, 4), 40000, np.uint16))
        a16.save(p)
        a = s.load_image_file(p)
        assert a.shape == (3, 4, 3) and abs(a[0, 0, 0] - 40000 / 65535) < 1e-4
        g = os.path.join(tmp, "anim.gif")
        f1 = Image.new("RGB", (5, 5), (255, 0, 0)); f2 = Image.new("RGB", (5, 5), (0, 255, 0))
        f1.save(g, save_all=True, append_images=[f2])
        a = s.load_image_file(g)
        assert a.shape == (5, 5, 3) and a[0, 0, 0] > 0.9 and a[0, 0, 1] < 0.1   # first frame only


def test_exif_orientation_applied():
    from PIL import Image
    s = S()
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "e.jpg")
        im = Image.new("RGB", (8, 4), (200, 100, 50))
        ex = Image.Exif(); ex[274] = 6   # rotate 90 CW when displayed
        im.save(p, exif=ex)
        a = s.load_image_file(p)
        assert a.shape[:2] == (8, 4)    # width/height swapped


def test_bad_tensor_shapes_and_unreadable_file():
    s = S()
    for bad in (np.zeros((4, 5, 3), np.float32), np.zeros((1, 4, 5, 2), np.float32),
                np.zeros((1, 4, 5, 5), np.float32), np.zeros((0, 4, 5, 3), np.float32)):
        try:
            s.check_tensor(bad)
        except s.SourceError:
            pass
        else:
            raise AssertionError("accepted shape %r" % (bad.shape,))
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "broken.png")
        open(p, "wb").write(b"not an image")
        try:
            s.load_image_file(p)
        except s.SourceError:
            return
        raise AssertionError("broken file accepted")
