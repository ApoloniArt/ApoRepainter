"""Sandbox-only browser test of the editor (needs Python Playwright + Chromium; NOT part of RUN_TESTS.bat).
A mock ComfyUI page (mock app.js / api.js, nodes that save/restore like her ComfyUI) plus a tiny HTTP server that
serves the package's web/ files and answers /view, /aporepainter/preview and /aporepainter/detect with the REAL core code.
Run:  python tests/frontend/test_editor_mock.py   (writes editor_*.png next to it)"""
import io, json, os, random, sys, tempfile, threading, urllib.parse
import http.server
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from _helpers import mod  # noqa

specs, preview, crop_core = mod("core.specs"), mod("core.preview"), mod("core.crop")
presets_core = mod("core.presets")
PRESET_DIRS = {"starter": presets_core.default_dirs()["starter"], "user": os.path.join(tempfile.mkdtemp(prefix="apo_user_presets_"), "user_presets")}
TMP = tempfile.mkdtemp()
DIRS = {t: os.path.join(TMP, t) for t in ("input", "output", "temp")}
for d in DIRS.values():
    os.makedirs(d)
# test picture: bright orange blob on black, 640 x 480
a = np.zeros((480, 640, 3), np.uint8)
yy, xx = np.mgrid[0:480, 0:640]
a[((yy - 240) ** 2 / 150.0 ** 2 + (xx - 320) ** 2 / 220.0 ** 2) < 1] = (230, 150, 60)
Image.fromarray(a).save(os.path.join(DIRS["input"], "blob.png"))
Image.fromarray(a[:, :, ::-1]).save(os.path.join(DIRS["input"], "other.png"))

SPEC_JS = []
for s in specs.SPECS:
    o = {"name": s["name"], "kind": s["kind"], "default": s["default"], "tip": s.get("tip", "")}
    for k in ("options", "min", "max", "step"):
        if k in s:
            o[k] = list(s[k]) if k == "options" else s[k]
    SPEC_JS.append(o)

MOCK_APP = r"""
export const registered = [];
let uid = 0;
class Widget { constructor(name,type,value,options){ this.name=name; this.type=type; this.value=value; this.options=options||{}; } }
export class MockNode {
  constructor(cls){ this.comfyClass=cls; this.widgets=[]; this.size=[300,200]; this.inputs=[{name:'image_in',link:null}]; this.properties={}; this.id=++uid; this.graph=null; }
  addWidget(type,name,value,cb,options){ const w=new Widget(name,type,value,options); if(cb) w.callback=cb; this.widgets.push(w); return w; }
  addDOMWidget(name,type,el,options){
    const w=new Widget(name,type,undefined,options); w.element=el; w.y=130;
    if (options && options.serialize===false) w.serialize=false;
    const host=document.getElementById('stage'); host.appendChild(el); this.widgets.push(w); return w; }
  computeSize(){ return [this.size[0], 40*this.widgets.length]; }
  setSize(s){ this.size=s; const st=document.getElementById('stage'); st.style.width=Math.max(s[0],900)+'px'; if(this.onResize) this.onResize(s); }
  serialize(){ const o={widgets_values:[]}; this.widgets.forEach((w,i)=>{ if(w.serialize===false) return; const v=w.serializeValue? w.serializeValue(): w.value; o.widgets_values[i]=v===undefined?null:v; }); return JSON.parse(JSON.stringify(o)); }
  configure(info){ let i=0; for(const w of this.widgets){ if(w.serialize===false) continue; if(i<info.widgets_values.length){ const v=info.widgets_values[i++]; if(w.name!=='apo_banner' && w.name!=='apo_editor' && v!==null) w.value=v; } } if(this.onConfigure) this.onConfigure(info); }
  promptInputs(){ const o={}; for(const w of this.widgets){ if(w.options && w.options.serialize===false) continue; const v=w.serializeValue? w.serializeValue(): w.value; if(v!==undefined) o[w.name]=v; } return o; }
}
export const app = { graph:{ setDirtyCanvas(){} }, registerExtension(ext){ registered.push(ext); } };
export function makeNode(SPECS){
  const n=new MockNode('ApoRepainter');
  const img=n.addWidget('combo','image','blob.png',null,{values:['blob.png','other.png']});
  for(const s of SPECS){
    let type,opts={tooltip:s.tip};
    if(s.kind==='combo'){ type='combo'; opts.values=s.options; }
    else if(s.kind==='bool'){ type='toggle'; }
    else if(s.kind==='string'){ type=s.name==='ops_json'?'customtext':'text'; }
    else { type='number'; opts.min=s.min; opts.max=s.max; opts.step=s.step*10; opts.step2=s.step; if(s.kind==='int'){opts.precision=0; opts.round=1;} else {opts.precision=3;} }
    n.addWidget(type,s.name,s.default,null,opts);
  }
  const up=n.addWidget('button','upload','image'); up.serialize=false; up.options={serialize:false};
  for(const e of registered) if(e.nodeCreated) e.nodeCreated(n);
  return n;
}
"""
MOCK_API = r"""
export const api = { apiURL(p){ return p; }, fetchApi(p, o){ return fetch(p, o); } };
"""
PAGE = """<!doctype html><meta charset=utf-8><body style="background:#222;margin:0">
<div id=stage style="width:1000px;height:820px;padding:8px;position:relative"></div>
<script type=module>
import {registered, makeNode} from '/scripts/app.js';
window.__mock = {registered, makeNode};
await import('/extensions/ComfyUI-ApoRepainter/aporepainter_banner.js');
await import('/extensions/ComfyUI-ApoRepainter/aporepainter_loader.js');
for (const e of registered) if (e.init) await e.init();
window.__ready = true;
</script>"""


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/":
            return self._send(200, PAGE.encode(), "text/html")
        if u.path == "/scripts/app.js":
            return self._send(200, MOCK_APP.encode(), "application/javascript")
        if u.path == "/scripts/api.js":
            return self._send(200, MOCK_API.encode(), "application/javascript")
        if u.path.startswith("/extensions/ComfyUI-ApoRepainter/"):
            rel = u.path[len("/extensions/ComfyUI-ApoRepainter/"):]
            p = os.path.normpath(os.path.join(ROOT, "web", rel))
            ctype = "font/woff2" if p.endswith(".woff2") else "application/javascript"
            return self._send(200, open(p, "rb").read(), ctype) if os.path.isfile(p) else self._send(404, b"", "text/plain")
        if u.path == "/aporepainter/presets":
            try:
                return self._send(200, json.dumps(presets_core.handle("state", {"tool": q.get("tool", [""])[0]}, PRESET_DIRS)).encode(), "application/json")
            except presets_core.PresetError as e:
                return self._send(e.status, json.dumps({"error": e.message}).encode(), "application/json")
        if u.path == "/aporepainter/widget.js":
            return self._send(200, open(os.path.join(ROOT, "web", "aporepainter_editor.js"), "rb").read(), "application/javascript")
        if u.path == "/view":
            d = DIRS.get(q.get("type", ["input"])[0], DIRS["input"])
            p = os.path.join(d, os.path.join(*filter(None, [q.get("subfolder", [""])[0], q["filename"][0]])))
            return self._send(200, open(p, "rb").read(), "image/png") if os.path.isfile(p) else self._send(404, b"", "text/plain")
        self._send(404, b"", "text/plain")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        try:
            if self.path.startswith("/aporepainter/presets/"):
                try:
                    out = presets_core.handle(self.path.rsplit("/", 1)[1], preview.parse_body(raw), PRESET_DIRS)
                    return self._send(200, json.dumps(out).encode(), "application/json")
                except presets_core.PresetError as e:
                    return self._send(e.status, json.dumps({"error": e.message}).encode(), "application/json")
            if self.path == "/aporepainter/preview":
                png, h = preview.render_preview(preview.parse_body(raw), DIRS)
                return self._send(200, png, "image/png", h)
            if self.path == "/aporepainter/detect":
                return self._send(200, json.dumps(preview.detect_background(preview.parse_body(raw), DIRS)).encode(), "application/json")
        except preview.PreviewError as e:
            return self._send(e.status, json.dumps({"error": e.message}).encode(), "application/json")
        self._send(404, b"", "text/plain")


def main():
    from playwright.sync_api import sync_playwright
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    fails = []

    def check(cond, msg):
        print(("PASS  " if cond else "FAIL  ") + msg)
        if not cond:
            fails.append(msg)

    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1100, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        notfound = []
        pg.on("response", lambda r: notfound.append(r.url) if r.status == 404 and "favicon" not in r.url else None)
        pg.on("console", lambda m: errors.append(m.text) if (m.type == "error" and "404" not in m.text) else None)
        pg.goto(base + "/")
        pg.wait_for_function("window.__ready === true", timeout=15000)
        SP = json.dumps(SPEC_JS)
        pg.evaluate("(SP)=>{ window.n = window.__mock.makeNode(SP); window.SP=SP; }", SPEC_JS)
        pg.wait_for_function("window.n.widgets.some(w=>w.name==='apo_editor')", timeout=5000)
        check(pg.evaluate("window.n.widgets[window.n.widgets.length-1].name") == "apo_editor", "editor widget is appended LAST (no saved position moves)")
        check(pg.evaluate("window.n.widgets[0].name") == "apo_banner", "banner still first")
        hidden = pg.evaluate("window.n.widgets.filter(w=>w.type==='converted-widget').map(w=>w.name)")
        check("tolerance" in hidden and "crop_left" in hidden and "image" in hidden and "upload" in hidden, "ALL native widgets hidden incl. image dropdown and upload button (%d hidden)" % len(hidden))
        pg.wait_for_timeout(500)
        opts = pg.evaluate("[...document.querySelector('.apo-src select').options].map(o=>o.value)")
        check(opts == ["blob.png", "other.png"], "image picker in the panel lists the input images %s" % opts)
        pg.select_option(".apo-src select", "other.png")
        pg.wait_for_timeout(500)
        check(pg.evaluate("window.n.widgets.find(w=>w.name==='image').value") == "other.png", "picking an image in the panel sets the image widget")
        pg.select_option(".apo-src select", "blob.png")
        pg.wait_for_timeout(400)
        # node resize -> the editor asks for all the available height (no dead space)
        js = "(h)=>{ window.n.setSize([1000, h]); const d=window.n.widgets.find(w=>w.name==='apo_editor'); return [document.querySelector('.apo-ed').style.height, d.computeLayoutSize().minHeight, d.computeSize(1000)[1]]; }"
        r1 = pg.evaluate(js, 1100)
        check(r1[0] == str(1100 - 130 - 22) + "px", "editor height follows the node height (%s)" % r1)
        r2 = pg.evaluate(js, 780)
        check(r2[0] == str(780 - 130 - 22) + "px", "... and shrinks with it (%s)" % r2)
        # zoom with the wheel, then resize the node: the picture must keep following the panel
        box = pg.locator(".apo-cv").bounding_box()
        pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.mouse.wheel(0, -400)
        pg.wait_for_timeout(300)
        v0 = pg.evaluate("(()=>{const S=document.querySelector('.apo-ed').__apoState; return [S.userView, S.view.scale]})()")
        pg.evaluate("window.n.setSize([1000, 1300]); document.getElementById('stage').style.width='1300px'")
        pg.wait_for_timeout(700)
        v1 = pg.evaluate("(()=>{const S=document.querySelector('.apo-ed').__apoState; return [S.userView, S.view.scale]})()")
        check(v0[0] is True and v1[1] > v0[1], "zoomed view still scales with the node (%s -> %s)" % (v0, v1))
        pg.evaluate("window.n.setSize([1000, 780]); document.getElementById('stage').style.width='1000px'")
        pg.wait_for_timeout(700)
        # zoom readout follows wheel / buttons and accepts typed values
        z0 = pg.input_value(".apo-zoom")
        pg.click(".apo-top button:has-text('+')"); pg.wait_for_timeout(250)
        z1 = pg.input_value(".apo-zoom")
        check(z0 != z1 and z1.endswith("%"), "zoom readout changes with + (%s -> %s)" % (z0, z1))
        pg.fill(".apo-zoom", "50"); pg.press(".apo-zoom", "Enter"); pg.wait_for_timeout(250)
        check(pg.input_value(".apo-zoom") == "50%", "typed zoom 50 -> %s" % pg.input_value(".apo-zoom"))
        # plain drag pans
        box = pg.locator(".apo-cv").bounding_box()
        o0 = pg.evaluate("(()=>{const v=document.querySelector('.apo-ed').__apoState.view; return [v.ox,v.oy]})()")
        pg.mouse.move(box["x"] + 200, box["y"] + 200); pg.mouse.down(); pg.mouse.move(box["x"] + 260, box["y"] + 240, steps=5); pg.mouse.up()
        o1 = pg.evaluate("(()=>{const v=document.querySelector('.apo-ed').__apoState.view; return [v.ox,v.oy]})()")
        check(abs((o1[0] - o0[0]) - 60) < 2 and abs((o1[1] - o0[1]) - 40) < 2, "plain drag pans the picture (%s -> %s)" % (o0, o1))
        # gear: node returns to its old size after the widgets are hidden again
        sz0 = pg.evaluate("window.n.size.slice()")
        pg.click(".apo-top button:has-text('⚙')"); pg.wait_for_timeout(300)
        pg.evaluate("window.n.setSize([window.n.size[0], window.n.size[1] + 700])"); pg.wait_for_timeout(300)
        pg.click(".apo-top button:has-text('⚙')"); pg.wait_for_timeout(500)
        sz1 = pg.evaluate("window.n.size.slice()")
        check(sz0 == sz1, "gear off restores the node size (%s -> %s)" % (sz0, sz1))
        pg.click("text=Fit >> nth=0")
        pg.wait_for_timeout(300)
        pg.wait_for_timeout(1300)   # several poll ticks: the layout minimum must stay fixed (no endless growth)
        r3 = pg.evaluate("(()=>{const d=window.n.widgets.find(w=>w.name==='apo_editor'); return [window.n.size[1], d.computeLayoutSize().minHeight, d.computeSize(1000)[1]]})()")
        check(r3 == [780, 400, 400], "minimum height fixed at 400 and node height stable (%s)" % r3)
        pg.wait_for_function("document.querySelector('.apo-ed') && window.n.widgets.find(w=>w.name==='apo_editor')", timeout=5000)
        pg.wait_for_timeout(900)
        pg.screenshot(path=os.path.join(HERE, "editor_background.png"))

        # ---- background tool: auto preview
        check(pg.evaluate("[...document.querySelectorAll('.apo-tab')].map(b=>b.textContent).join()") == "RemBG,Erase,Crop", "three tool tabs")
        pg.fill(".apo-side input[type=number] >> nth=0", "0.1")
        pg.dispatch_event(".apo-side input[type=number] >> nth=0", "change")
        pg.wait_for_timeout(800)
        tol = pg.evaluate("window.n.widgets.find(w=>w.name==='tolerance').value")
        check(abs(tol - 0.1) < 1e-9, "panel writes the real widget (tolerance=%s)" % tol)
        pg.wait_for_function("document.querySelector('.apo-note') && true")
        has_result = pg.evaluate("document.querySelector('.apo-ed') !== null")
        pg.wait_for_timeout(400)
        info_txt = pg.evaluate("[...document.querySelectorAll('.apo-sec')].map(s=>s.textContent).join('|')")
        check("Background detected" in info_txt, "preview ran through the real server code (Last result shows the info text)")
        pg.screenshot(path=os.path.join(HERE, "editor_background2.png"))

        # ---- auto-detect
        pg.click("text=Auto-detect")
        pg.wait_for_timeout(500)
        check(pg.evaluate("window.n.widgets.find(w=>w.name==='bg_color').value") == "#000000", "auto-detect writes the detected colour")

        # ---- eyedropper
        pg.click("text=Eyedropper")
        check(pg.evaluate("getComputedStyle(document.querySelector('.apo-hint')).display") == "block", "eyedropper shows a hint chip")
        box = pg.locator(".apo-cv").bounding_box()
        # centre of the picture = the orange blob
        pg.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(300)
        check(pg.evaluate("window.n.widgets.find(w=>w.name==='bg_color').value") == "#e6963c" and pg.evaluate("window.n.widgets.find(w=>w.name==='bg_mode').value") == "manual", "eyedropper picks the clicked colour")
        pg.evaluate("window.n.widgets.find(w=>w.name==='bg_mode').value='auto'; window.n.widgets.find(w=>w.name==='bg_color').value='#ffffff'")

        # ---- crop tool
        pg.click(".apo-tab >> text=Crop")
        pg.wait_for_timeout(500)
        check(pg.evaluate("getComputedStyle(document.querySelector('.apo-hint')).display") == "none", "hint chip hidden after the pick")
        check(pg.evaluate("window.n.widgets.find(w=>w.name==='tool').value") == "crop", "tab writes the tool widget")
        pg.screenshot(path=os.path.join(HERE, "editor_crop0.png"))
        box = pg.locator(".apo-cv").bounding_box()
        st = pg.evaluate("(()=>{const e=window.n; return null})()")
        view = pg.evaluate("(()=>{const cv=document.querySelector('.apo-cv'); return {cw:cv.clientWidth,ch:cv.clientHeight}})()")
        # find the screen position of the left-edge handle using the same maths as the editor (fit margin .25)
        W, Hh = 640, 480
        mw, mh = W * 0.25, Hh * 0.25
        scale = min(view["cw"] / (W + 2 * mw), view["ch"] / (Hh + 2 * mh))
        ox, oy = (view["cw"] - W * scale) / 2, (view["ch"] - Hh * scale) / 2
        def scr(ix, iy):
            return box["x"] + ox + ix * scale, box["y"] + oy + iy * scale
        # drag the west handle from x=0 to x=100 (image px)
        sx, sy = scr(0, Hh / 2)
        ex, ey = scr(100, Hh / 2)
        pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move((sx + ex) / 2, sy, steps=4); pg.mouse.move(ex, ey, steps=4); pg.mouse.up()
        pg.wait_for_timeout(300)
        left = pg.evaluate("window.n.widgets.find(w=>w.name==='crop_left').value")
        check(abs(left - 100) <= 2, "dragging the left handle sets crop_left (%s)" % left)
        # drag the east handle outwards (negative crop_right = extend)
        sx, sy = scr(640, Hh / 2)
        ex, ey = scr(700, Hh / 2)
        pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(ex, ey, steps=6); pg.mouse.up()
        pg.wait_for_timeout(300)
        right = pg.evaluate("window.n.widgets.find(w=>w.name==='crop_right').value")
        check(right < 0 and abs(right + 60) <= 2, "dragging the right handle outward gives a negative value (%s)" % right)
        pg.screenshot(path=os.path.join(HERE, "editor_crop1.png"))
        # snap: 16 -> resulting width must be a multiple of 16 after a drag
        pg.select_option(".apo-side select >> nth=-1", "16") if False else None
        pg.evaluate("window.n.widgets.find(w=>w.name==='snap_multiple').value='16'")
        pg.wait_for_timeout(500)
        sx, sy = scr(100, Hh / 2)
        ex, ey = scr(123, Hh / 2)
        pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(ex, ey, steps=6); pg.mouse.up()
        pg.wait_for_timeout(300)
        v = pg.evaluate("(()=>{const g=n=>window.n.widgets.find(w=>w.name===n).value; return [g('crop_left'),g('crop_right')]})()")
        check((640 - v[0] - v[1]) % 16 == 0, "snap 16: resulting width %d is a multiple of 16" % (640 - v[0] - v[1]))
        # exact size form
        pg.evaluate("window.n.widgets.find(w=>w.name==='snap_multiple').value='1'")
        pg.wait_for_timeout(500)
        ins = pg.locator(".apo-side input[type=number]")
        n_in = ins.count()
        # width/height inputs are the pair with max=16384
        pg.locator(".apo-side input[max='16384']").nth(0).fill("512")
        pg.locator(".apo-side input[max='16384']").nth(1).fill("256")
        pg.click("text=Apply size")
        pg.wait_for_timeout(300)
        vals = pg.evaluate("['crop_left','crop_top','crop_right','crop_bottom'].map(k=>window.n.widgets.find(w=>w.name===k).value)")
        check(640 - vals[0] - vals[2] == 512 and 480 - vals[1] - vals[3] == 256, "exact size 512x256 -> %s" % vals)
        labs = pg.evaluate("[...document.querySelectorAll('.apo-read .lab')].map(e=>e.textContent+':'+getComputedStyle(e).color).join('|')")
        check("L:rgb(167, 139, 250)" in labs and "B:rgb(167, 139, 250)" in labs and "Before:" in labs, "L/T/R/B and Before/After labels are lavender (%s)" % labs)
        readout = pg.evaluate("document.querySelector('.apo-read .big').textContent")
        check("640 × 480" in readout and "512 × 256" in readout, "readout: " + readout)
        # real result equals the readout (server preview)
        pg.click("text=Show result")
        pg.wait_for_timeout(1000)
        meta = pg.evaluate("(()=>{const ed=document.querySelector('.apo-ed'); return null})()")
        size_hdr = pg.evaluate("""async()=>{ const w=window.n.widgets; const st={}; for(const x of w){ if(x.name!=='apo_banner'&&x.name!=='apo_editor'&&x.name!=='upload') st[x.name]=x.value; }
          const r=await fetch('/aporepainter/preview',{method:'POST',body:JSON.stringify({src:{kind:'file',name:'blob.png'},state:st})}); return r.headers.get('X-Apo-Size'); }""")
        check(size_hdr == "512x256", "server result size equals the readout (%s)" % size_hdr)
        pg.screenshot(path=os.path.join(HERE, "editor_crop_result.png"))
        pg.click("text=Show frame")
        # content mode: the frame label and the Width x Height boxes must show the content crop, not the typed 0 values
        pg.evaluate("""(()=>{const S=document.querySelector('.apo-ed').__apoState;
          ['crop_left','crop_top','crop_right','crop_bottom'].forEach(k=>{window.n.widgets.find(w=>w.name===k).value=0});
          window.n.widgets.find(w=>w.name==='crop_mode').value='content';
          S.resultMeta={w:600,h:420,crop:{left:10,top:20,right:30,bottom:40,w2:600,h2:420}};
          S.refreshers.crop(); S.refreshers.exact(); })()""")
        pg.wait_for_timeout(200)
        check(pg.evaluate("document.querySelector('.apo-ed').__apoState.cropSize()") == [600, 420], "content mode: the frame label size is the content crop")
        wh = pg.evaluate("[0,1].map(i=>document.querySelectorAll(\".apo-side input[max='16384']\")[i].value)")
        check(wh == ["600", "420"], "content mode: Width x Height boxes show the content crop (%s)" % wh)
        pg.evaluate("window.n.widgets.find(w=>w.name==='crop_mode').value='manual'; document.querySelector('.apo-ed').__apoState.resultMeta=null")

        # ---- erase tool: circle, Erase, undo/redo, clear, mismatch
        pg.click(".apo-tab >> text=Erase")
        pg.wait_for_timeout(400)
        pg.click(".apo-top button:text-is('Fit')"); pg.wait_for_timeout(200)
        ST = "document.querySelector('.apo-ed').__apoState"
        info = pg.evaluate("(()=>{const S=%s; return [S.W,S.H,S.circle&&S.circle.r,S.circle&&S.circle.cx]})()" % ST)
        PW, PH = info[0], info[1]
        check(info[2] == max(8, round(0.06 * min(PW, PH))) and info[3] == round(PW / 2), "default circle: r %s at the centre" % info[2])
        check(pg.evaluate("document.querySelector('.apo-side').textContent.includes('Click or drag on the picture')"), "erase panel explains how to use the circle")
        def scr(ix, iy):
            v = pg.evaluate("(()=>{const v=%s.view; return [v.ox,v.oy,v.scale]})()" % ST)
            bx = pg.locator(".apo-cv").bounding_box()
            return bx["x"] + v[0] + ix * v[2], bx["y"] + v[1] + iy * v[2], v[2]
        x, y, sc = scr(100, 80)
        pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 20, y + 10, steps=4); pg.mouse.up()
        c = pg.evaluate("(()=>{const c=%s.circle; return [c.cx,c.cy]})()" % ST)
        check(abs(c[0] - 100 - 20 / sc) < 3 and abs(c[1] - 80 - 10 / sc) < 3, "click + drag places and moves the circle (%s)" % c)
        r0 = pg.evaluate("%s.circle.r" % ST)
        cx, cy, sc = scr(c[0], c[1])
        pg.mouse.move(cx + r0 * sc, cy); pg.mouse.down(); pg.mouse.move(cx + (r0 + 15) * sc, cy, steps=4); pg.mouse.up()
        r1 = pg.evaluate("%s.circle.r" % ST)
        check(abs(r1 - (r0 + 15)) <= 1, "dragging the rim resizes the circle (%s -> %s)" % (r0, r1))
        pg.fill(".apo-side input[type=number] >> nth=0", "20"); pg.dispatch_event(".apo-side input[type=number] >> nth=0", "change")
        check(pg.evaluate("%s.circle.r" % ST) == 20, "typed radius 20 is used")
        pg.focus(".apo-cv"); pg.keyboard.press("]")
        check(pg.evaluate("%s.circle.r" % ST) == 22, "] grows the radius by 2")
        pg.mouse.move(cx, cy); pg.keyboard.down("Shift"); pg.mouse.wheel(0, -100); pg.keyboard.up("Shift")
        check(pg.evaluate("%s.circle.r" % ST) > 22, "Shift + wheel grows the radius")
        # Erase: writes ops_json (with the picture size) and the server really erases
        pg.evaluate("%s.circle.r = 14" % ST)
        pg.click(".apo-side button:text-is('Erase')"); pg.wait_for_timeout(1500)
        ops = pg.evaluate("JSON.parse(window.n.widgets.find(w=>w.name==='ops_json').value)")
        check(len(ops["ops"]) == 1 and ops["src"] == [PW, PH] and ops["ops"][0]["r"] == 14, "Erase appends one mark with the picture size (%s)" % ops)
        check("Erase: 1 mark applied" in pg.evaluate("document.querySelector('.apo-side').textContent"), "server preview ran the erase (Last result text)")
        pg.screenshot(path=os.path.join(HERE, "editor_erase.png"))
        pg.focus(".apo-cv"); pg.keyboard.press("Enter"); pg.wait_for_timeout(1200)
        check(len(pg.evaluate("JSON.parse(window.n.widgets.find(w=>w.name==='ops_json').value).ops")) == 2, "Enter erases too")
        pg.click(".apo-side button:text-is('Undo')"); pg.wait_for_timeout(300)
        n1 = len(pg.evaluate("JSON.parse(window.n.widgets.find(w=>w.name==='ops_json').value).ops"))
        pg.click(".apo-side button:text-is('Redo')"); pg.wait_for_timeout(300)
        n2 = len(pg.evaluate("JSON.parse(window.n.widgets.find(w=>w.name==='ops_json').value).ops"))
        check((n1, n2) == (1, 2), "undo then redo (%s, %s)" % (n1, n2))
        pg.once("dialog", lambda d: d.accept())
        pg.click(".apo-side button:text-is('Clear all')"); pg.wait_for_timeout(400)
        check(len(pg.evaluate("JSON.parse(window.n.widgets.find(w=>w.name==='ops_json').value).ops")) == 0, "Clear all (after confirming) removes every mark")
        # marks made on another picture size: warning + Re-scale marks
        pg.evaluate("(()=>{const w=window.n.widgets.find(w=>w.name==='ops_json'); w.value=JSON.stringify({v:1,src:[%d,%d],ops:[{t:'erase',cx:10,cy:20,r:8}]});})()" % (PW * 2, PH * 2))
        pg.wait_for_timeout(900)
        check("being skipped" in pg.evaluate("document.querySelector('.apo-side').textContent"), "mismatch warning shows")
        pg.click(".apo-side button:text-is('Re-scale marks')"); pg.wait_for_timeout(500)
        o2 = pg.evaluate("JSON.parse(window.n.widgets.find(w=>w.name==='ops_json').value)")
        check(o2["src"] == [PW, PH] and o2["ops"][0]["cx"] == 5 and o2["ops"][0]["cy"] == 10, "Re-scale marks halves positions and writes the new size (%s)" % o2)
        pg.evaluate("(()=>{const w=window.n.widgets.find(w=>w.name==='ops_json'); w.value='{\"v\":1,\"src\":[0,0],\"ops\":[]}';})()")

        # ---- presets (bottom of every tool's settings)
        WV = lambda n: pg.evaluate("window.n.widgets.find(w=>w.name===%s).value" % json.dumps(n))
        pg.click(".apo-tab >> text=RemBG"); pg.wait_for_timeout(700)
        names = pg.evaluate("[...document.querySelectorAll('.apo-prow .main')].map(b=>b.textContent)")
        check(len(names) == 5 and "Photo on black" in names[2], "RemBG shows 5 starter presets (%s)" % names)
        check(pg.evaluate("(()=>{const side=document.querySelector('.apo-side'); const hs=[...side.querySelectorAll('h4')].map(h=>h.textContent); return hs[hs.length-1].startsWith('Presets')})()"),
              "the Presets section is the last block of the settings")
        pg.click(".apo-prow >> nth=2 >> .main"); pg.wait_for_timeout(400)
        check(WV("scope") == "border_connected" and WV("leak_guard") == 4 and abs(WV("tolerance") - 0.08) < 1e-9, "applying 'Photo on black' sets the widgets")
        check(pg.inner_text(".apo-mod") == "", "no 'modified' marker right after applying")
        pg.fill(".apo-side .apo-row:has-text('Tolerance') input[type=number]", "0.2"); pg.dispatch_event(".apo-side .apo-row:has-text('Tolerance') input[type=number]", "change"); pg.wait_for_timeout(300)
        check("modified" in pg.inner_text(".apo-mod"), "changing a setting shows '● modified'")
        pg.once("dialog", lambda d: d.accept("My test"))
        pg.click(".apo-prow >> nth=4 >> text=Save"); pg.wait_for_timeout(500)
        names = pg.evaluate("[...document.querySelectorAll('.apo-prow .main')].map(b=>b.textContent)")
        dbg = pg.evaluate("""async()=>{const st=await (await fetch('/aporepainter/presets?tool=background')).json(); const v=st.slots[4].values; const out={}; for(const k of Object.keys(v)){ const w=window.n.widgets.find(x=>x.name===k); out[k]=[w&&w.value, v[k]]; } return out;}""")
        check(names[4] == "5  My test" and pg.inner_text(".apo-mod") == "", "saved into slot 5, marker gone (%s) %s" % (names[4], dbg))
        check(os.path.isfile(os.path.join(PRESET_DIRS["user"], "current_slots_background.json")), "user_presets/current_slots_background.json was created by the first save")
        pg.click(".apo-side button:text-is('Reset to defaults')"); pg.wait_for_timeout(400)
        check(WV("scope") == "global" and abs(WV("tolerance") - 0.05) < 1e-9 and pg.inner_text(".apo-mod") == "", "Reset to defaults restores the node defaults")
        pg.click(".apo-prow >> nth=4 >> .main"); pg.wait_for_timeout(300)
        check(abs(WV("tolerance") - 0.2) < 1e-9 and WV("scope") == "border_connected", "my saved preset comes back with its values")
        pg.once("dialog", lambda d: d.accept("Two jobs"))
        pg.click(".apo-side button:text-is('Export set…')"); pg.wait_for_timeout(500)
        check(os.path.isfile(os.path.join(PRESET_DIRS["user"], "exported_sets", "exported_set_background__Two_jobs.json")), "export wrote exported_set_background__Two_jobs.json into user_presets/exported_sets")
        pg.once("dialog", lambda d: d.accept())
        pg.click(".apo-side button:text-is('Restore starters')"); pg.wait_for_timeout(500)
        check("Wider" in pg.evaluate("document.querySelectorAll('.apo-prow .main')[4].textContent"), "Restore starters brings the shipped slot 5 back")
        pg.once("dialog", lambda d: d.accept())
        pg.click(".apo-side button:text-is('Import set')"); pg.wait_for_timeout(500)
        check(pg.evaluate("document.querySelectorAll('.apo-prow .main')[4].textContent") == "5  My test", "Import set brings my set back")
        pg.once("dialog", lambda d: d.accept())
        pg.click(".apo-prow >> nth=4 >> text=✕"); pg.wait_for_timeout(500)
        check("(empty)" in pg.evaluate("document.querySelectorAll('.apo-prow .main')[4].textContent"), "the x button empties a slot")
        # crop: a starter with a size recipe recalculates the four values for the loaded picture
        pg.click(".apo-tab >> text=Crop"); pg.wait_for_timeout(600)
        pg.click(".apo-prow >> nth=2 >> .main"); pg.wait_for_timeout(500)
        cw = pg.evaluate("(()=>{const g=n=>window.n.widgets.find(w=>w.name===n).value; const S=%s; return [S.W-g('crop_left')-g('crop_right'), S.H-g('crop_top')-g('crop_bottom')]})()" % ST)
        check(cw == [1792, 1024] and WV("crop_mode") == "manual", "crop preset '1792 x 1024, centred' -> output size %s" % cw)
        check(pg.inner_text(".apo-mod") == "", "no 'modified' marker after the crop recipe")
        pg.fill(".apo-side .apo-row:has-text('Left') input[type=number]", "0"); pg.dispatch_event(".apo-side .apo-row:has-text('Left') input[type=number]", "change"); pg.wait_for_timeout(300)
        check("modified" in pg.inner_text(".apo-mod"), "moving a crop edge marks the size preset modified")
        pg.evaluate("document.querySelector('.apo-side').scrollTop = 99999"); pg.wait_for_timeout(200)
        pg.screenshot(path=os.path.join(HERE, "editor_presets.png"))
        pg.click(".apo-tab >> text=RemBG"); pg.wait_for_timeout(500)

        # ---- save / restore (like her ComfyUI) three times
        edit = {"tool": "crop", "tolerance": 0.12, "crop_left": 7, "crop_top": 9, "crop_right": -11, "crop_bottom": 13, "holes": "remove", "leak_guard": 4, "hole_min_size": 1500}
        pg.evaluate("(e)=>{ for(const w of window.n.widgets) if(w.name in e) w.value=e[w.name]; }", edit)
        ok = True
        for rnd in range(3):
            bad = pg.evaluate("""async(e)=>{ const info=window.n.serialize(); const f=window.__mock.makeNode(window.SP); f.configure(info);
              await new Promise(r=>setTimeout(r,500)); const bad=[]; for(const w of f.widgets){ if(w.name in e && w.value!==e[w.name]) bad.push([w.name,w.value]); }
              const last=f.widgets[f.widgets.length-1].name; if(last!=='apo_editor') bad.push(['last',last]);
              const prompt=f.promptInputs(); if('apo_editor' in prompt||'apo_banner' in prompt) bad.push(['prompt leak']);
              window.n=f; return bad; }""", edit)
            if bad:
                ok = False
                print("   save/restore round %d bad: %s" % (rnd + 1, bad))
        check(ok, "save/restore x3 keeps every value, the editor is last and nothing leaks into the prompt")
        pg.wait_for_timeout(700)
        check(pg.evaluate("document.querySelectorAll('.apo-ed').length") >= 1, "editor present after restore")

        # ---- native toggle
        pg.evaluate("window.n=window.n")
        CLICK = "(t)=>{ const el=window.n.widgets.find(w=>w.name==='apo_editor').element; [...el.querySelectorAll('button')].find(b=>b.textContent===t).click(); }"
        pg.evaluate(CLICK, "⚙")
        shown = pg.evaluate("window.n.widgets.filter(w=>w.type==='converted-widget').length")
        check(shown == 0, "gear button brings the real widgets back")
        pg.evaluate(CLICK, "⚙")
        check(pg.evaluate("window.n.widgets.filter(w=>w.type==='converted-widget').length") > 15, "... and hides them again")
        check(pg.evaluate("window.n.widgets.find(w=>w.name==='image').type") == "converted-widget", "image widget hidden again too")

        # ---- JS maths == Python maths (parity), random cases
        rnd = random.Random(11)
        cases = []
        for _ in range(1500):
            w_, h_ = rnd.randint(1, 400), rnd.randint(1, 400)
            cases.append([w_, h_, rnd.randint(1, 500), rnd.randint(1, 500), rnd.choice(crop_core.ANCHORS),
                          rnd.randint(-60, 60), rnd.randint(-60, 60), rnd.randint(-60, 60), rnd.randint(-60, 60), rnd.choice([1, 2, 4, 8, 16, 32, 64])])
        got = pg.evaluate("""async(cases)=>{ const m=await import('/aporepainter/widget.js?x='+Date.now()); return cases.map(c=>{
            const e=m.exactSizeValues(c[0],c[1],c[2],c[3],c[4]); const g=m.geometry(c[0],c[1],c[5],c[6],c[7],c[8]); return [e.left,e.top,e.right,e.bottom,g.w2,g.h2,g.right,g.bottom,m.snapDimension(c[2],c[9])]; }); }""", cases)
        bad = 0
        for c, g in zip(cases, got):
            e = crop_core.exact_size_values(c[0], c[1], c[2], c[3], c[4])
            geo = crop_core.geometry(c[0], c[1], c[5], c[6], c[7], c[8])
            want = [e["left"], e["top"], e["right"], e["bottom"], geo["w2"], geo["h2"], geo["right"], geo["bottom"], crop_core.snap_dimension(c[2], c[9])]
            if [int(x) for x in g] != want:
                bad += 1
                if bad < 4:
                    print("   mismatch", c, g, want)
        check(bad == 0, "JS geometry / exact size / snap equal the Python versions on 1500 random cases")
        check(not errors, "no console errors (%s)" % errors[:3])
        check(not notfound, "no missing files requested (%s)" % notfound[:3])
        br.close()
    print("\n%s" % ("ALL FRONTEND CHECKS PASSED" if not fails else "FAILED: %s" % fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
