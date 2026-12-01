import os
import re

from _helpers import ROOT

ALLOWED = ("https://github.com/ApoloniArt", "https://discord.gg/XDExAUzuZp",
           "https://github.com/apoloniart/ApoRepainter", "https://github.com/comfyanonymous/ComfyUI",
           "https://github.com/petrvanblokland/TYPETR-Bitcount", "https://scripts.sil.org/OFL",
           "https://openfontlicense.org", "https://github.com/ApoloniArt/ApoRepainter")


def test_no_external_hosts_in_code():
    bad = []
    for sub in ("web", "core", "nodes"):
        for dp, _, fns in os.walk(os.path.join(ROOT, sub)):
            for fn in fns:
                if not fn.endswith((".js", ".py")) or fn == "aporepainter_font.js":
                    continue
                txt = open(os.path.join(dp, fn), encoding="utf-8").read()
                for u in re.findall(r"https?://[^\s\"'`)>]+", txt):
                    if not u.startswith(ALLOWED):
                        bad.append((fn, u))
    assert not bad, bad
