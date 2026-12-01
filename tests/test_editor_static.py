"""Static checks of the editor scripts (run on her machine too, no browser needed)."""
import re

from _helpers import mod, read


def _managed():
    js = read("web/aporepainter_editor.js")
    m = re.search(r"const MANAGED = \[(.*?)\];", js, re.S)
    return re.findall(r'"([a-z_]+)"', m.group(1))


def test_editor_manages_exactly_the_spec_widgets():
    names = [s["name"] for s in mod("core.specs").SPECS]
    assert sorted(_managed()) == sorted(names), (set(names) ^ set(_managed()))


def test_editor_follows_the_serialisation_rules():
    js = read("web/aporepainter_editor.js")
    assert "dw.serialize = true" in js and "dw.serializeValue" in js
    assert "widget.serialize = false" not in js and "dw.serialize = false" not in js
    assert "node.addDOMWidget(\"apo_editor\"" in js
    # appended last: nothing may reorder the widget list
    assert "widgets.splice" not in js and "widgets.unshift" not in js and ".widgets.sort" not in js


def test_loader_reloads_the_editor_every_page_load_without_guards():
    js = read("web/aporepainter_loader.js")
    assert "/aporepainter/widget.js?v=" in js and "Date.now()" in js
    assert 'comfyClass !== "ApoRepainter"' in js


def test_editor_has_no_external_hosts_or_eval():
    for f in ("web/aporepainter_editor.js", "web/aporepainter_loader.js"):
        js = read(f)
        assert not re.search(r"https?://", js), f
        assert "eval(" not in js and "new Function" not in js and "innerHTML" not in js, f


def test_server_routes_are_no_cache_and_under_aporepainter():
    py = read("nodes/server.py")
    assert "/aporepainter/preview" in py and "/aporepainter/detect" in py and "/aporepainter/widget.js" in py
    assert "no-store" in py and "run_in_executor" in py
