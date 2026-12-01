from _helpers import mod, read


def test_every_default_is_valid():
    specs = mod("core.specs")
    for s in specs.SPECS:
        k, d = s["kind"], s["default"]
        if k == "combo":
            assert d in s["options"], s["name"]
        elif k in ("int", "float"):
            assert s["min"] <= d <= s["max"], s["name"]
        elif k == "bool":
            assert isinstance(d, bool), s["name"]
        elif k == "string":
            assert isinstance(d, str), s["name"]
        assert s.get("tip"), "missing tooltip: " + s["name"]


def test_names_unique_and_appended_widgets_keep_their_order():
    specs = mod("core.specs")
    names = [s["name"] for s in specs.SPECS]
    assert len(names) == len(set(names))
    assert "image" not in names and "image_in" not in names
    assert names[0] == "tool"
    # widgets are saved by position: invert_mask (0.1.x) then holes (0.2.4), leak_guard and hole_min_size (0.2.5) must stay in this order at the END
    assert names[-4:] == ["invert_mask", "holes", "leak_guard", "hole_min_size"], "new widgets must be appended at the END"


def test_widget_reference_is_up_to_date():
    gen = mod("core.docs_gen").widget_reference()
    shipped = read("docs/widget-reference.md").replace("\r\n", "\n")
    assert shipped == gen, "docs/widget-reference.md is out of date - run tools/regenerate_docs.py"
