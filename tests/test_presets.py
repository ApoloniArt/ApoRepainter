"""Presets: starter files, saving, clearing, restoring, export/import, validation, folder creation, git ignore."""
import json
import os
import tempfile

from _helpers import mod


def _dirs(tmp):
    P = mod("core.presets")
    return {"starter": P.default_dirs()["starter"], "user": os.path.join(tmp, "user_presets")}


def test_starter_files_are_complete_and_valid():
    P, S = mod("core.presets"), mod("core.specs")
    d = P.default_dirs()
    defaults = S.defaults()
    for tool, keys in P.TOOL_KEYS.items():
        data = json.load(open(os.path.join(d["starter"], tool + ".json"), encoding="utf-8"))
        assert len(data["slots"]) == 5, tool
        slots = P.starter_slots(tool, d)
        assert all(s is not None for s in slots), tool
        names = [s["name"] for s in slots]
        assert len(set(names)) == 5, names
        for s in slots:
            assert s["values"] and set(s["values"]) <= set(keys), (tool, s["name"], set(s["values"]) - set(keys))
        for k in keys:
            assert k in defaults
    # no two starters of a tool are the same settings (a sloppy copy/paste would show up here)
    for tool in P.TOOL_KEYS:
        seen = [json.dumps([s["values"], s.get("recipe")], sort_keys=True) for s in P.starter_slots(tool, d)]
        assert len(set(seen)) == 5, tool


def test_keys_are_real_widgets_and_the_editor_agrees():
    P, S = mod("core.presets"), mod("core.specs")
    js = open(os.path.join(P.PKG_ROOT, "web", "aporepainter_editor.js"), encoding="utf-8").read()
    for keys in P.TOOL_KEYS.values():
        for k in keys:
            assert k in S.SPEC_BY_NAME, k
    assert "ops_json" not in sum(P.TOOL_KEYS.values(), []) and "tool" not in sum(P.TOOL_KEYS.values(), [])   # marks and tool are never presets
    assert "crop_left" not in P.TOOL_KEYS["crop"]


def test_user_folder_appears_only_on_the_first_save_and_slots_round_trip():
    P = mod("core.presets")
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        st = P.handle("state", {"tool": "erase"}, d)
        assert not os.path.exists(d["user"]) and st["slots"][0]["source"] == "starter"
        st = P.handle("save", {"tool": "erase", "slot": 1, "name": "  My   look ", "values": {"erase_method": "texture", "erase_feather": 9, "erase_grain": False, "junk": 1, "ops_json": "x"}}, d)
        assert os.path.isdir(d["user"])
        s = st["slots"][1]
        assert s["name"] == "My look" and s["source"] == "user" and s["values"] == {"erase_method": "texture", "erase_feather": 9, "erase_grain": False}
        assert st["slots"][0]["source"] == "starter"                       # others untouched
        # clamped like the node does
        st = P.handle("save", {"tool": "erase", "slot": 2, "name": "x", "values": {"erase_feather": 9999}}, d)
        assert st["slots"][2]["values"]["erase_feather"] <= 64
        st = P.handle("clear", {"tool": "erase", "slot": 0}, d)
        assert st["slots"][0] is None and st["slots"][1]["name"] == "My look"
        st = P.handle("restore", {"tool": "erase"}, d)
        assert [x["name"] for x in st["slots"]] == [x["name"] for x in P.starter_slots("erase", d)] and st["slots"][1]["source"] == "starter"


def test_crop_recipe_is_kept_and_validated():
    P = mod("core.presets")
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        v = {"crop_mode": "manual", "content_pad": 3}
        st = P.handle("save", {"tool": "crop", "slot": 4, "name": "Banner", "values": v, "recipe": {"w": 2400, "h": 720, "anchor": "tl"}}, d)
        assert st["slots"][4]["recipe"] == {"w": 2400, "h": 720, "anchor": "tl"}
        for bad in ({"w": 0, "h": 5, "anchor": "c"}, {"w": 5, "h": 5, "anchor": "zz"}, {"w": "x", "h": 5, "anchor": "c"}, "no"):
            st = P.handle("save", {"tool": "crop", "slot": 4, "name": "B", "values": v, "recipe": bad}, d)
            assert "recipe" not in st["slots"][4]
        st = P.handle("save", {"tool": "erase", "slot": 0, "name": "E", "values": {"erase_method": "auto"}, "recipe": {"w": 5, "h": 5, "anchor": "c"}}, d)
        assert "recipe" not in st["slots"][0]                                 # only crop has recipes


def test_export_and_import_sets():
    P = mod("core.presets")
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        P.handle("save", {"tool": "background", "slot": 0, "name": "Job A", "values": {"tolerance": 0.2, "scope": "border_connected"}}, d)
        out = P.handle("export", {"tool": "background", "name": "Client jobs"}, d)
        assert out["file"] == "exported_set_background__Client_jobs.json" and out["sets"] == ["Client jobs"]
        assert os.path.exists(os.path.join(d["user"], "exported_sets", out["file"]))
        P.handle("restore", {"tool": "background"}, d)
        assert P.handle("state", {"tool": "background"}, d)["slots"][0]["name"] == "Banner / flat graphic"
        st = P.handle("import", {"tool": "background", "name": "Client jobs"}, d)
        assert st["slots"][0]["name"] == "Job A" and st["slots"][0]["values"]["tolerance"] == 0.2
        assert st["sets"] == ["Client jobs"]
        for bad in ("nope", ""):
            try:
                P.handle("import", {"tool": "background", "name": bad}, d)
                assert False, "should fail"
            except P.PresetError:
                pass
        # a set for another tool is refused
        P.handle("export", {"tool": "erase", "name": "Client jobs"}, d)
        os.replace(os.path.join(d["user"], "exported_sets", "exported_set_erase__Client_jobs.json"), os.path.join(d["user"], "exported_sets", "exported_set_crop__Client_jobs.json"))
        try:
            P.handle("import", {"tool": "crop", "name": "Client jobs"}, d)
            assert False
        except P.PresetError:
            pass


def test_bad_input_never_crashes_and_names_cannot_escape_the_folder():
    P = mod("core.presets")
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        for payload in ({}, {"tool": "nope"}, {"tool": "erase", "slot": 9, "name": "a", "values": {"erase_method": "auto"}},
                        {"tool": "erase", "slot": 0, "name": "", "values": {"erase_method": "auto"}},
                        {"tool": "erase", "slot": 0, "name": "a", "values": "x"}, {"tool": "erase", "slot": "q", "name": "a", "values": {}}):
            for action in ("save", "clear", "export", "import", "state"):
                try:
                    P.handle(action, payload, d)
                except P.PresetError:
                    pass
        P.handle("save", {"tool": "erase", "slot": 0, "name": "x", "values": {"erase_method": "auto"}}, d)
        out = P.handle("export", {"tool": "erase", "name": "../../evil"}, d)
        assert os.path.dirname(os.path.abspath(os.path.join(d["user"], out["file"]))) == os.path.abspath(d["user"])
        assert out["file"] == "exported_set_erase__evil.json"
        # a corrupt user file is ignored (starters show), a huge one too
        with open(os.path.join(d["user"], "current_slots_erase.json"), "w") as f:
            f.write("{not json")
        assert P.handle("state", {"tool": "erase"}, d)["slots"][0]["source"] == "starter"


def test_user_presets_folder_is_git_ignored():
    P = mod("core.presets")
    lines = [l.strip() for l in open(os.path.join(P.PKG_ROOT, ".gitignore"), encoding="utf-8")]
    assert "user_presets/" in lines


def test_values_are_stored_exactly_as_shown_not_adjusted_by_cross_setting_rules():
    P = mod("core.presets")
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        st = P.handle("save", {"tool": "background", "slot": 0, "name": "odd", "values": {"tolerance": 0.2, "solid_threshold": 0.15}}, d)
        assert st["slots"][0]["values"] == {"tolerance": 0.2, "solid_threshold": 0.15}


def test_editor_preset_keys_equal_the_python_keys():
    import re
    P = mod("core.presets")
    js = open(os.path.join(P.PKG_ROOT, "web", "aporepainter_editor.js"), encoding="utf-8").read()
    block = re.search(r"const PKEYS = \{(.*?)\n\};", js, re.S).group(1)
    got = {m.group(1): re.findall(r'"([a-z_]+)"', m.group(2)) for m in re.finditer(r"(\w+): \[(.*?)\]", block)}
    assert got == P.TOOL_KEYS, got


def test_files_from_0_6_0_are_still_read_and_move_on_the_next_save():
    P = mod("core.presets")
    with tempfile.TemporaryDirectory() as tmp:
        d = _dirs(tmp)
        os.makedirs(d["user"])
        slot = {"name": "Old", "values": {"erase_feather": 7}}
        with open(os.path.join(d["user"], "slots_erase.json"), "w") as f:
            json.dump({"v": 1, "tool": "erase", "slots": {"0": slot}}, f)
        with open(os.path.join(d["user"], "set_erase__Test1-5.json"), "w") as f:
            json.dump({"v": 1, "tool": "erase", "name": "Test1-5", "slots": [slot, None, None, None, None]}, f)
        st = P.handle("state", {"tool": "erase"}, d)
        assert st["slots"][0]["name"] == "Old" and "Test1-5" in st["sets"]
        P.handle("import", {"tool": "erase", "name": "Test1-5"}, d)          # reads the old set file
        assert not os.path.exists(os.path.join(d["user"], "slots_erase.json"))   # moved to the new name
        assert os.path.isfile(os.path.join(d["user"], "current_slots_erase.json"))
        assert P.handle("state", {"tool": "erase"}, d)["slots"][0]["name"] == "Old"
        P.handle("export", {"tool": "erase", "name": "Test1-5"}, d)
        assert os.path.isfile(os.path.join(d["user"], "exported_sets", "exported_set_erase__Test1-5.json"))
        assert P.handle("state", {"tool": "erase"}, d)["sets"] == ["Test1-5"]     # listed once, not twice
