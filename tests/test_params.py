from _helpers import mod


def P():
    return mod("core.params")


def test_defaults_when_empty_or_junk():
    for raw in (None, {}, [], "x", 5):
        p, notes = P().parse_params(raw)
        assert p["tool"] == "background" and p["tolerance"] == 0.05 and p["bg_rgb"] == (255, 255, 255)


def test_null_values_use_defaults():
    p, _ = P().parse_params({"tolerance": None, "tool": None, "bg_color": None, "crop_left": None})
    assert p["tolerance"] == 0.05 and p["tool"] == "background" and p["crop_left"] == 0


def test_clamping_and_bad_numbers():
    p, notes = P().parse_params({"tolerance": 9, "crop_left": 99999, "crop_top": -99999,
                                 "erase_feather": float("nan"), "content_pad": "abc",
                                 "solid_threshold": float("inf")})
    assert p["tolerance"] == 0.30
    assert p["crop_left"] == 8192 and p["crop_top"] == -8192
    assert p["erase_feather"] == 6 and p["content_pad"] == 12
    assert p["solid_threshold"] == 0.95
    assert notes


def test_threshold_must_exceed_tolerance():
    p, notes = P().parse_params({"tolerance": 0.3, "solid_threshold": 0.5})
    assert p["solid_threshold"] > p["tolerance"]


def test_bad_combo_and_bool():
    p, _ = P().parse_params({"tool": "nope", "decontaminate": "false", "invert_mask": 1, "snap_multiple": 16})
    assert p["tool"] == "background" and p["decontaminate"] is False
    assert p["invert_mask"] is True and p["snap_multiple"] == "16"


def test_hex_parsing():
    f = P().parse_hex
    assert f("#fbfbfa") == ((251, 251, 250), True)
    assert f("#fff") == ((255, 255, 255), True)
    assert f("FFAA00")[1] is True
    assert f("#12345")[1] is False and f(None)[1] is False and f("#gggggg")[1] is False
    p, notes = P().parse_params({"bg_color": "red"})
    assert p["bg_rgb"] == (255, 255, 255) and any("bg_color" in n for n in notes)


def test_ops_json_corrupt_empty_overlimit():
    po = P().parse_ops
    assert po("")[0] == [] and po(None)[0] == []
    ops, src, notes = po("{not json")
    assert ops == [] and notes
    ops, src, notes = po('[1,2]')
    assert ops == [] and notes
    good = '{"v":1,"src":[1920,1080],"ops":[{"t":"erase","cx":10.4,"cy":20,"r":9999},{"t":"x"},{"t":"erase","cx":"a","cy":1,"r":5}]}'
    ops, src, notes = po(good)
    assert src == (1920, 1080) and len(ops) == 1 and ops[0]["r"] == 400 and ops[0]["cx"] == 10
    many = '{"ops":[' + ",".join('{"t":"erase","cx":1,"cy":1,"r":5}' for _ in range(250)) + ']}'
    ops, _, notes = po(many)
    assert len(ops) == 200 and notes
    assert po("x" * 2_000_000)[0] == []


def test_solid_threshold_can_go_low_for_photos():
    p, _ = P().parse_params({"solid_threshold": 0.25})
    assert p["solid_threshold"] == 0.25
    p, notes = P().parse_params({"solid_threshold": 0.01})
    assert p["solid_threshold"] > p["tolerance"]
