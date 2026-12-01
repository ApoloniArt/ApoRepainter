"""Regenerates docs/widget-reference.md from core/specs.py. Run after ANY change to specs.py:
    python tools/regenerate_docs.py"""
import importlib.util, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("aporepainter_pkg", os.path.join(ROOT, "__init__.py"),
                                              submodule_search_locations=[ROOT])
pkg = importlib.util.module_from_spec(spec); sys.modules["aporepainter_pkg"] = pkg
import importlib
docs_gen = importlib.import_module("aporepainter_pkg.core.docs_gen")
with open(os.path.join(ROOT, "docs", "widget-reference.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write(docs_gen.widget_reference())
print("docs/widget-reference.md regenerated")
