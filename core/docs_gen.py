"""ApoRepainter - generates docs/widget-reference.md from core/specs.py.
Regenerate with tools/regenerate_docs.py after ANY change to specs.py."""
from . import specs


def _range(s):
    k = s["kind"]
    if k == "combo":
        return ", ".join("`%s`" % o for o in s["options"])
    if k in ("float", "int"):
        return "%s to %s, step %s" % (s["min"], s["max"], s["step"])
    if k == "bool":
        return "on / off"
    return "multi-line text" if s.get("multiline") else "text"


def widget_reference():
    L = []
    L.append("# ApoRepainter widget reference")
    L.append("")
    L.append("_Generated from `core/specs.py` by `tools/regenerate_docs.py`. Do not edit by hand._")
    L.append("")
    L.append("Widgets are saved by position, so new ones are only ever added at the bottom of the list.")
    L.append("")
    L.append("## Inputs")
    L.append("")
    L.append("| # | Name | Used by | Default | Range / options | What it does |")
    L.append("|---|------|---------|---------|-----------------|--------------|")
    L.append("| 1 | `image` | all | first file in `input/` | files in ComfyUI `input/` | %s |" % specs.IMAGE_WIDGET["tip"])
    for i, s in enumerate(specs.SPECS, start=2):
        d = s["default"]
        d = ("`%s`" % d) if not isinstance(d, bool) else ("on" if d else "off")
        L.append("| %d | `%s` | %s | %s | %s | %s |" % (i, s["name"], s["group"], d, _range(s), s["tip"]))
    L.append("")
    L.append("Socket (optional, left side): `image_in` - %s" % specs.IMAGE_IN_TIP)
    L.append("")
    L.append("## Outputs")
    L.append("")
    L.append("| Name | Type | Description |")
    L.append("|------|------|-------------|")
    for n, t, d in specs.OUTPUTS:
        L.append("| `%s` | %s | %s |" % (n, t, d))
    L.append("")
    return "\n".join(L)
