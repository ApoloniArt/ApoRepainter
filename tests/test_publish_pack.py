"""The package itself is ready to publish: names match, licence and notices are there, nothing stray would be uploaded."""
import os
import re

from _helpers import ROOT, read


def _toml_value(txt, key):
    m = re.search(r'^%s\s*=\s*"([^"]*)"' % re.escape(key), txt, re.M)
    return m.group(1) if m else None


def test_registry_names_match_the_repo():
    t = read("pyproject.toml")
    assert _toml_value(t, "name") == "aporepainter"
    assert _toml_value(t, "Repository") == "https://github.com/apoloniart/ApoRepainter"
    assert _toml_value(t, "PublisherId") == "apoloniart"
    assert _toml_value(t, "DisplayName") == "ApoRepainter"
    assert "comfyui" not in _toml_value(t, "name")
    assert re.fullmatch(r"\d+\.\d+\.\d+", _toml_value(t, "version") or "")


def test_changelog_top_entry_is_the_current_version():
    ver = _toml_value(read("pyproject.toml"), "version")
    first = re.search(r"^## (\d+\.\d+\.\d+)", read("CHANGELOG.md"), re.M).group(1)
    assert first == ver, "CHANGELOG top entry %s is not pyproject version %s" % (first, ver)


def test_readme_follows_the_apodesign_style_and_every_link_resolves():
    r = read("README.md")
    assert r.startswith('<h1 align="center">') and "</h1>" in r.split("\n")[0]
    assert "badge/dynamic/toml" in r and "shields.io" in r and "ko-fi.com/apoloniart" in r
    top = r.split("Installation")[0]
    assert not re.search(r"v\d+\.\d+\.\d+", top), "a version number is typed by hand above Installation"
    assert "work in progress" not in r.lower()
    assert r.index("Option 1: Comfy Manager Install [recommended]") < r.index("Option 2: Manual Install [git clone]")
    assert "git clone https://github.com/ApoloniArt/ApoRepainter ComfyUI-ApoRepainter" in r
    for needle in ("Tools", "Presets", "Tool guides", "Installation", "Check your Install", "Quick Start",
                   "Attribution & Licenses", "CHANGELOG.md"):
        assert needle in r, needle
    # every link into this repository (relative, or github.com/ApoloniArt/ApoRepainter/blob/main/...) points at a real file
    links = re.findall(r"\]\((?!https?://|#)([^)#\s]+)\)", r)
    links += re.findall(r"github\.com/ApoloniArt/ApoRepainter/blob/main/([^)\"#\s]+)", r)
    assert links
    missing = [l for l in links if not os.path.exists(os.path.join(ROOT, l))
               and not l.startswith("assets/")]                     # the picture in assets/ is added by hand
    assert not missing, missing


def test_every_doc_page_is_listed_in_the_docs_index():
    idx = read("docs/README.md")
    pages = [f for f in os.listdir(os.path.join(ROOT, "docs")) if f.endswith(".md") and f != "README.md"]
    assert pages
    for f in pages:
        assert "(%s)" % f in idx, f + " is not in docs/README.md"


def test_licence_notice_font_licence_and_publishing_guide_exist():
    assert "MIT License" in read("LICENSE") and "Apolonia (ApoloniArt)" in read("LICENSE")
    n = read("NOTICE")
    assert "ApoRepainter by ApoloniArt" in n and "SIL Open Font License" in n
    f = os.path.join(ROOT, "web", "fonts")
    assert os.path.getsize(os.path.join(f, "OFL.txt")) > 1000
    assert os.path.getsize(os.path.join(f, "BitcountInk-500.woff2")) > 5000
    p = read("PUBLISHING.md")
    for needle in ("gh repo create ApoloniArt/ApoRepainter", "comfy node publish", "git status", "ALL TESTS PASSED"):
        assert needle in p


def test_no_workflows_secrets_or_stale_names():
    assert not os.path.exists(os.path.join(ROOT, ".github"))
    bad = []
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in ("__pycache__", "user_presets")]
        for fn in fns:
            if fn.endswith((".pyc", ".png", ".woff2", ".zip", ".json")) or fn == "aporepainter_font.js":
                continue
            path = os.path.join(dp, fn)
            txt = open(path, encoding="utf-8", errors="ignore").read()
            if fn not in ("CHANGELOG.md", "test_publish_pack.py") and re.search(r"ApoErase|REGISTRY_ACCESS_TOKEN", txt):
                bad.append(os.path.relpath(path, ROOT))
    assert not bad, bad


def test_gitignore_and_gitattributes_protect_the_repo():
    g = read(".gitignore").splitlines()
    for line in ("__pycache__/", "*.pyc", "tests/test_results.txt", "user_presets/"):
        assert line in g
    assert "*.bat text eol=crlf" in read(".gitattributes")
    with open(os.path.join(ROOT, "RUN_TESTS.bat"), "rb") as f:
        assert b"\r\n" in f.read()


def test_pack_contains_no_screenshots_or_archives_that_would_be_committed():
    stray = []
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in ("__pycache__", "user_presets")]
        for fn in fns:
            if fn.lower().endswith((".png", ".zip", ".pyc")) and "test_results" not in fn:
                stray.append(os.path.relpath(os.path.join(dp, fn), ROOT))
    # the mock-page tests write screenshots into tests/frontend while they run; they are removed before the pack is zipped
    stray = [s for s in stray if not s.replace("\\", "/").startswith("tests/frontend/")
             and not s.replace("\\", "/").startswith("reference/logos")]
    assert not stray, stray
