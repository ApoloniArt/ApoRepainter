import os
import re

from _helpers import ROOT, mod, read


def test_web_directory_and_node_keys():
    pkg = __import__("sys").modules.get("aporepainter_pkg") or (mod("core.specs") and __import__("sys").modules["aporepainter_pkg"])
    assert pkg.WEB_DIRECTORY == "./web" and "WEB_DIRECTORY" in pkg.__all__
    js = read("web/aporepainter_banner.js")
    for key in pkg.NODE_CLASS_MAPPINGS:
        assert '"%s"' % key in js, key


def test_links_font_and_serialisation_rules():
    js = read("web/aporepainter_banner.js")
    assert "https://github.com/ApoloniArt" in js and "https://discord.gg/XDExAUzuZp" in js
    assert read("web/aporepainter_font.js").startswith('export const FONT_DATA = "data:font/woff2;base64,')
    f = os.path.join(ROOT, "web", "fonts", "BitcountInk-500.woff2")
    assert os.path.getsize(f) > 5000
    assert "import.meta.url" in js and "fonts/BitcountInk-500.woff2" in js
    assert "widget.serialize = true" in js and "serializeValue" in js
    assert "widget.serialize = false" not in js
    assert re.search(r'serialize\s*:\s*false', js)       # options.serialize (prompt only) is fine


def test_banner_style_values():
    js = read("web/aporepainter_banner.js")
    for v in ('"#a78bfa"', '"#1a1a1a"', "BAR_HEIGHT  = 26", "FONT_SIZE   = 19.5", 'Bitcount Ink'):
        assert v in js, v


def test_font_licence_shipped():
    assert os.path.getsize(os.path.join(ROOT, "web", "fonts", "OFL.txt")) > 1000
    assert "Bitcount" in read("NOTICE") and "Open Font License" in read("NOTICE")
