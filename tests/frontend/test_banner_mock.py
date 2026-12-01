"""Sandbox-only browser test (needs Python Playwright + Chromium; NOT part of RUN_TESTS.bat).
Mocks ComfyUI's app.js with a node that saves/restores widget values like her ComfyUI
(saved BY POSITION with a hole for a serialize=false widget, restored with a compact counter that
skips such widgets), then checks the banner survives save/restore x3 with the real node layout.
Run:  python tests/frontend/test_banner_mock.py   (writes banner_mock.png next to it)"""
import functools, http.server, json, os, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

MOCK_APP = r"""
export const registered = [];
class Widget { constructor(name,type,value,options){ this.name=name; this.type=type; this.value=value; this.options=options||{}; } }
export class MockNode {
  constructor(cls){ this.comfyClass=cls; this.widgets=[]; this.size=[300,200]; }
  addWidget(type,name,value,cb,options){ const w=new Widget(name,type,value,options); this.widgets.push(w); return w; }
  addDOMWidget(name,type,el,options){
    const w=new Widget(name,type,undefined,options); w.element=el;
    if (options && options.serialize===false) w.serialize=false;   // this is what broke ApoDesign v0.7.0-0.7.3
    document.getElementById('stage').appendChild(el); this.widgets.push(w); return w; }
  computeSize(){ return [this.size[0], 40*this.widgets.length]; }
  setSize(s){ this.size=s; }
  // like her ComfyUI: positional save with a hole for serialize===false, compact restore skipping them
  serialize(){ const o={widgets_values:[]}; this.widgets.forEach((w,i)=>{ if(w.serialize===false) return; o.widgets_values[i]=w.value===undefined?null:w.value; }); return JSON.parse(JSON.stringify(o)); }
  configure(info){ let i=0; for(const w of this.widgets){ if(w.serialize===false) continue; if(i<info.widgets_values.length) w.value=info.widgets_values[i++]; } if(this.onConfigure) this.onConfigure(info); }
  async promptInputs(){ const o={}; for(const w of this.widgets){ if(w.options && w.options.serialize===false) continue; o[w.name]=w.serializeValue?await w.serializeValue():w.value; } return o; }
}
export const app = { registerExtension(ext){ registered.push(ext); } };
export function makeApoRepainterNode(){
  const n=new MockNode('ApoRepainter');
  const vals={image:'a.png',tool:'background',bg_mode:'auto',bg_color:'#ffffff',direction:'auto',tolerance:0.05,solid_threshold:0.95,decontaminate:true,scope:'global',erase_method:'auto',erase_feather:6,erase_grain:true,ops_json:'{"v":1,"src":[0,0],"ops":[]}',crop_mode:'manual',crop_left:0,crop_top:0,crop_right:0,crop_bottom:0,content_pad:12,outward_fill:'transparent',fill_color:'#000000',snap_multiple:'1',invert_mask:false};
  for(const [k,v] of Object.entries(vals)) n.addWidget('custom',k,v);
  const up=n.addWidget('button','upload','image'); up.serialize=false; up.options={serialize:false};  // core upload button: LAST
  for(const e of registered) if(e.nodeCreated) e.nodeCreated(n);
  return n;
}
"""

PAGE = """<!doctype html><meta charset=utf-8><body style="background:#222;color:#ddd;font:13px sans-serif">
<div id=stage style="width:420px;padding:8px"></div>
<script type=module>
import {registered, makeApoRepainterNode, MockNode} from '/scripts/app.js';
await import('/extensions/ComfyUI-ApoRepainter/aporepainter_banner.js');
const out={results:[]};
const n=makeApoRepainterNode();
const names=n.widgets.map(w=>w.name);
out.names=names;
const edit={tool:'crop',bg_mode:'manual',bg_color:'#00ff00',tolerance:0.12,crop_left:-64,crop_right:128,snap_multiple:'16',invert_mask:true,ops_json:'{"v":1,"src":[10,10],"ops":[]}',image:'b.png'};
for(const w of n.widgets) if(w.name in edit) w.value=edit[w.name];
let cur=n;
for(let round=1;round<=3;round++){
  const info=cur.serialize();
  const fresh=makeApoRepainterNode();
  fresh.configure(info);
  await new Promise(r=>setTimeout(r,400));            // values re-applied late by rAF
  const bad=[];
  for(const w of fresh.widgets){ if(w.name in edit && w.value!==edit[w.name]) bad.push([w.name,w.value,edit[w.name]]);
    if(!(w.name in edit) && w.name!=='apo_banner' && w.name!=='upload' && w.value!==n.widgets.find(x=>x.name===w.name).value) bad.push([w.name,w.value]); }
  out.results.push({round,bad});
  cur=fresh;
}
out.bannerFirst=n.widgets[0].name==='apo_banner';
out.bannerSerializeFlag=n.widgets[0].serialize;
out.bannerValue=String(await n.widgets[0].serializeValue());
const prompt=await n.promptInputs(); out.promptHasBanner='apo_banner' in prompt; out.promptKeys=Object.keys(prompt).length;
out.title=document.querySelector('.apo-title').textContent;
out.font=await document.fonts.load('19.5px "Bitcount Ink"').then(f=>f.length>0).catch(()=>false);
out.links=[...document.querySelectorAll('.apo-banner a')].map(a=>a.href);
window.__out=out; document.title='done';
</script>"""


def main():
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        print("SKIP: Playwright not installed"); return 0

    class H(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith('/scripts/app.js'):
                self.send_response(200); self.send_header('Content-Type', 'text/javascript'); self.end_headers()
                self.wfile.write(MOCK_APP.encode()); return
            if self.path == '/':
                self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers()
                self.wfile.write(PAGE.encode()); return
            if self.path.startswith('/extensions/ComfyUI-ApoRepainter/'):
                self.path = self.path[len('/extensions/ComfyUI-ApoRepainter'):]
            return super().do_GET()
        def log_message(self, *a): pass
    handler = functools.partial(H, directory=os.path.join(ROOT, 'web'))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(device_scale_factor=2)
        errs = []; pg.on('console', lambda m: errs.append(m.text) if m.type in ('error', 'warning') else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto('http://127.0.0.1:%d/' % port); pg.wait_for_function("document.title==='done'", timeout=15000)
        out = pg.evaluate('window.__out'); pg.screenshot(path=os.path.join(HERE, 'banner_mock.png')); b.close()
    print(json.dumps(out, indent=1)); print('console:', errs)
    ok = all(not r['bad'] for r in out['results']) and out['bannerFirst'] and out['bannerSerializeFlag'] is True \
        and out['bannerValue'] == 'undefined' and not out['promptHasBanner'] and out['title'] == 'ApoRepainter - RemBG | Erase | Crop'
    print('RESULT:', 'PASS' if ok else 'FAIL'); return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
