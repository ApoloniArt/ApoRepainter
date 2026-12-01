// ApoRepainter editor: the visual panel inside the node (tool tabs on top, canvas on the left, the active
// tool's settings on the right). Served by /aporepainter/widget.js and attached by aporepainter_loader.js.
// It never replaces the real widgets: it reads and writes them, so the workflow saves and runs exactly
// like a node without the editor. If anything here fails, the normal widgets are shown instead.
// No external scripts, fonts or images.

// ---------------------------------------------------------------- pure helpers (also used by the tests)
export const SIDE_MAX = 8192;
export const ANCHORS = ["tl", "t", "tr", "l", "c", "r", "bl", "b", "br"];

export function geometry(w, h, left, top, right, bottom) {
  let w2 = w - left - right, h2 = h - top - bottom, clamped = false;
  if (w2 < 1) { right = w - left - 1; w2 = 1; clamped = true; }
  if (h2 < 1) { bottom = h - top - 1; h2 = 1; clamped = true; }
  return { w2, h2, left, top, right, bottom, clamped };
}

function axis(n, target, near, far) {
  const d = n - target, a = Math.abs(d), sign = d >= 0 ? 1 : -1;
  if (near && far) { const first = Math.floor(a / 2); return [sign * first, sign * (a - first)]; }
  if (near) return [0, d];
  return [d, 0];
}

export function exactSizeValues(w, h, tw, th, anchor) {
  if (!ANCHORS.includes(anchor)) anchor = "c";
  const row = ["tl", "t", "tr"].includes(anchor) ? "near" : ["bl", "b", "br"].includes(anchor) ? "far" : "mid";
  const col = ["tl", "l", "bl"].includes(anchor) ? "near" : ["tr", "r", "br"].includes(anchor) ? "far" : "mid";
  const [left, right] = axis(w, tw, col !== "far", col !== "near");
  const [top, bottom] = axis(h, th, row !== "far", row !== "near");
  return { left, top, right, bottom };
}

export function snapDimension(n, m) {
  m = Math.max(parseInt(m, 10) || 1, 1);
  if (m === 1) return Math.round(n);
  return Math.max(m, Math.floor((Math.round(n) + Math.floor(m / 2)) / m) * m);
}

const clampInt = (v, lo, hi) => Math.max(lo, Math.min(hi, Math.round(v)));

// Move one handle to the pointer position (image pixels). Returns the four new crop values.
// The snap rounds the RESULTING size to a multiple of `snap`, not the offset.
export function dragHandle(handle, vals, px, py, W, H, snap, noSnap) {
  let { left, top, right, bottom } = vals;
  const m = noSnap ? 1 : (parseInt(snap, 10) || 1);
  if (handle.includes("w")) {
    left = clampInt(px, -SIDE_MAX, SIDE_MAX);
    if (m > 1) left = W - right - snapDimension(W - left - right, m);
  }
  if (handle.includes("e")) {
    right = clampInt(W - px, -SIDE_MAX, SIDE_MAX);
    if (m > 1) right = W - left - snapDimension(W - left - right, m);
  }
  if (handle.includes("n")) {
    top = clampInt(py, -SIDE_MAX, SIDE_MAX);
    if (m > 1) top = H - bottom - snapDimension(H - top - bottom, m);
  }
  if (handle.includes("s")) {
    bottom = clampInt(H - py, -SIDE_MAX, SIDE_MAX);
    if (m > 1) bottom = H - top - snapDimension(H - top - bottom, m);
  }
  // never smaller than 1 px: pull the moved side back
  if (W - left - right < 1) { if (handle.includes("w")) left = W - right - 1; else right = W - left - 1; }
  if (H - top - bottom < 1) { if (handle.includes("n")) top = H - bottom - 1; else bottom = H - top - 1; }
  return { left: clampInt(left, -SIDE_MAX, SIDE_MAX), top: clampInt(top, -SIDE_MAX, SIDE_MAX),
           right: clampInt(right, -SIDE_MAX, SIDE_MAX), bottom: clampInt(bottom, -SIDE_MAX, SIDE_MAX) };
}

export function toImage(view, sx, sy) { return [(sx - view.ox) / view.scale, (sy - view.oy) / view.scale]; }
export function toScreen(view, ix, iy) { return [ix * view.scale + view.ox, iy * view.scale + view.oy]; }

export function fitView(cw, ch, W, H, margin) {
  const mw = W * margin, mh = H * margin;
  const scale = Math.max(0.01, Math.min(cw / (W + 2 * mw), ch / (H + 2 * mh)));
  return { scale, ox: (cw - W * scale) / 2, oy: (ch - H * scale) / 2 };
}

export function parseImageName(value) {            // "sub/name.png [input]" -> {name, subfolder, type}
  let v = String(value || ""), type = "input";
  const m = v.match(/^(.*) \[(input|output|temp)\]$/);
  if (m) { v = m[1]; type = m[2]; }
  const i = Math.max(v.lastIndexOf("/"), v.lastIndexOf("\\"));
  return { name: i >= 0 ? v.slice(i + 1) : v, subfolder: i >= 0 ? v.slice(0, i) : "", type };
}

// ---------------------------------------------------------------- tool / widget tables
const TOOLS = [
  { id: "background", label: "RemBG", tip: "Remove a background colour (colour-to-alpha)." },
  { id: "erase", label: "Erase", tip: "Erase an object with a circle (coming in a later version)." },
  { id: "crop", label: "Crop", tip: "Crop to an exact size, or extend the canvas." },
];
// every widget of the node that the panel controls (the real widgets get hidden, the panel mirrors them)
const MANAGED = ["tool", "bg_mode", "bg_color", "direction", "tolerance", "solid_threshold", "decontaminate", "scope",
  "erase_method", "erase_feather", "erase_grain", "ops_json", "crop_mode", "crop_left", "crop_top", "crop_right",
  "crop_bottom", "content_pad", "outward_fill", "fill_color", "snap_multiple", "invert_mask", "holes", "leak_guard",
  "hole_min_size"];
const PKEYS = {
  background: ["bg_mode", "bg_color", "direction", "tolerance", "solid_threshold", "decontaminate", "scope", "holes", "leak_guard", "hole_min_size", "invert_mask"],
  erase: ["erase_method", "erase_feather", "erase_grain"],
  crop: ["crop_mode", "content_pad", "outward_fill", "fill_color", "snap_multiple"],
};
const BG_GROUPS = [
  ["Colour to remove", ["bg_mode", "bg_color", "direction"]],
  ["How much", ["tolerance", "solid_threshold", "decontaminate"]],
  ["Photos and holes", ["scope", "leak_guard", "holes", "hole_min_size"]],
];
const LABELS = { bg_mode: "Colour source", bg_color: "Background colour", direction: "Remove", tolerance: "Tolerance",
  solid_threshold: "Solid threshold", decontaminate: "Clean edge colours", scope: "Scope", leak_guard: "Leak guard",
  holes: "Enclosed holes", hole_min_size: "Smallest hole (px)", erase_method: "Method", erase_feather: "Feather (px)",
  erase_grain: "Match grain", crop_mode: "Crop mode", content_pad: "Padding (px)", outward_fill: "Fill added area",
  fill_color: "Fill colour", snap_multiple: "Snap size to multiple of", invert_mask: "Invert mask output" };

const PURPLE = "#a78bfa";
const CSS = `
.apo-ed{box-sizing:border-box;width:100%;height:100%;display:flex;flex-direction:column;gap:6px;padding:6px;
 background:#1e1e1e;border:3px solid #7c2be0;border-radius:8px;color:#d4d4d4;font:12px/1.35 system-ui,Segoe UI,sans-serif;
 user-select:none;overflow:hidden;position:relative}
.apo-ed *{box-sizing:border-box}
.apo-top{display:flex;align-items:center;gap:6px;flex:0 0 auto;flex-wrap:wrap}
.apo-sp{flex:1 1 auto}
.apo-zoom{width:54px;text-align:center;background:#1b1b1b;color:#ddd;border:1px solid #484848;border-radius:4px;padding:4px 2px;font:inherit}
.apo-btn{background:#2d2d2d;color:#ddd;border:1px solid #484848;border-radius:4px;padding:4px 10px;cursor:pointer;font:inherit}
.apo-btn:hover{background:#383838}.apo-btn.on{background:#3b82f6;border-color:#3b82f6;color:#fff;font-weight:600}
.apo-btn.warn{border-color:#a34;color:#f99}.apo-btn:disabled{opacity:.45;cursor:default}
.apo-tab{padding:5px 14px;font-weight:600}
.apo-body{flex:1 1 auto;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) 290px;gap:6px;grid-template-rows:minmax(0,1fr)}
.apo-left{display:flex;flex-direction:column;gap:5px;min-height:0;min-width:0}
.apo-src{display:flex;gap:6px;align-items:center;flex:0 0 auto}
.apo-src .apo-sel{flex:1 1 auto;width:auto}
.apo-hint{position:absolute;left:50%;top:10px;transform:translateX(-50%);background:#3b82f6;color:#fff;border-radius:14px;
 padding:4px 12px;font-weight:600;pointer-events:none;display:none;box-shadow:0 2px 8px rgba(0,0,0,.5)}
.apo-stage{flex:1 1 auto;position:relative;min-height:0;background:#141414;border:1px solid #333;border-radius:4px;overflow:hidden}
.apo-cv{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
.apo-msg{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;
 color:#aaa;pointer-events:none;padding:20px;font-size:14px}
.apo-drop{position:absolute;inset:6px;border:2px dashed ${PURPLE};border-radius:6px;background:rgba(124,43,224,.18);
 display:none;align-items:center;justify-content:center;color:#fff;font-size:15px;pointer-events:none}
.apo-side{overflow:auto;background:#252525;border:1px solid #333;border-radius:4px;padding:8px;min-height:0}
.apo-sec{margin:0 0 10px}.apo-sec h4{margin:0 0 4px;font-size:11px;letter-spacing:.04em;text-transform:uppercase;color:${PURPLE};font-weight:600}
.apo-row{display:grid;grid-template-columns:118px 1fr;gap:6px;align-items:center;margin:3px 0}
.apo-row label{color:#bbb;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.apo-row.full{grid-template-columns:1fr}
.apo-in,.apo-sel{width:100%;min-width:0;background:#1b1b1b;color:#ddd;border:1px solid #484848;border-radius:3px;padding:3px 5px;font:inherit}
.apo-pair{display:grid;grid-template-columns:1fr 62px;gap:5px;align-items:center}
.apo-pair input[type=range]{width:100%;accent-color:#3b82f6;margin:0}
.apo-big{width:100%;padding:8px 10px;font-weight:700;font-size:13px}.apo-btnrow{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.apo-prow{display:flex;gap:4px;margin:3px 0}.apo-prow .main{flex:1;min-width:0;text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.apo-prow .main.sel{border-color:#7c2be0;background:#2d1a52}.apo-prow .main.empty{opacity:.5}.apo-prow .small{padding:4px 7px}
.apo-mod{color:#f5a524;font-size:11px;margin-left:8px;text-transform:none;letter-spacing:0;font-weight:600}
.apo-note{color:#aaa;font-size:11px;margin:4px 0}.apo-note.warn{color:#f5b042}.apo-note.err{color:#ff7b7b}
.apo-read{background:#1b1b1b;border:1px solid #3a3a3a;border-radius:4px;padding:6px 8px;margin:0 0 8px}
.apo-read .lab{color:${PURPLE};font-weight:600}
.apo-read .big{font-size:14px;font-weight:600;color:#fff}.apo-read .sm{color:#bbb;margin-top:2px;font-variant-numeric:tabular-nums}
.apo-sw{width:22px;height:22px;border:1px solid #666;border-radius:3px;display:inline-block;vertical-align:middle}
.apo-grid3{display:grid;grid-template-columns:repeat(3,22px);gap:2px}
.apo-grid3 button{width:22px;height:22px;padding:0;background:#2d2d2d;border:1px solid #555;border-radius:3px;cursor:pointer;color:#ddd}
.apo-grid3 button.on{background:#3b82f6;border-color:#3b82f6}
.apo-status{flex:0 0 auto;display:flex;gap:12px;align-items:center;color:#9a9a9a;font-size:11px;min-height:16px;
 white-space:nowrap;overflow:hidden}
.apo-status .m{overflow:hidden;text-overflow:ellipsis;flex:1 1 auto}.apo-status .m.warn{color:#f5b042}.apo-status .m.err{color:#ff7b7b}
.apo-spin{width:10px;height:10px;border:2px solid #555;border-top-color:${PURPLE};border-radius:50%;animation:apospin .8s linear infinite;display:none}
@keyframes apospin{to{transform:rotate(360deg)}}
`;

function injectCss() {
  let el = document.getElementById("apo-editor-style");
  if (!el) { el = document.createElement("style"); el.id = "apo-editor-style"; document.head.appendChild(el); }
  el.textContent = CSS;                    // always the newest text (this module is re-loaded on every page load)
}

function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  if (props) for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids) if (k) e.appendChild(typeof k === "string" ? document.createTextNode(k) : k);
  return e;
}
const stop = (e) => e.stopPropagation();

// ---------------------------------------------------------------- the editor
export function attach(node, ctx) {
  const { app, api } = ctx;
  if (!node || (node.widgets || []).some((w) => w.name === "apo_editor")) return null;
  injectCss();

  const S = {
    tool: "background", src: null, img: null, W: 0, H: 0, result: null, resultMeta: null,
    view: { scale: 1, ox: 0, oy: 0 }, userView: false, showResult: false, compare: false, eyedrop: false,
    spaceDown: false, circle: null, redo: [], showHistory: false, flashUntil: 0, drag: null, hover: null, reqId: 0, abort: null, timer: null, spinTimer: null,
    msg: "", msgKind: "", info: "", conf: null, bgSeen: null, lastSnapshot: "", nativeShown: false,
    sockId: (node.properties && node.properties.aporepainter_src) || null, imgKey: "", refreshers: {}, destroyed: false, presets: {}, presetSel: {}, exactForm: null,
  };
  const widget = (n) => (node.widgets || []).find((w) => w.name === n);
  const val = (n) => { const w = widget(n); return w ? w.value : undefined; };
  const num = (n, d) => { const v = Number(val(n)); return Number.isFinite(v) ? v : d; };

  function setVal(n, v, fire) {
    const w = widget(n); if (!w || w.value === v) return;
    w.value = v;
    if (fire !== false) { try { w.callback && w.callback(v); } catch (e) { /* keep going */ } }
    try { (node.graph || app.graph).setDirtyCanvas(true, true); } catch (e) { /* cosmetic */ }
  }

  // ---- DOM
  const root = h("div", { class: "apo-ed" });
  const top = h("div", { class: "apo-top" });
  const tabBtns = {};
  for (const t of TOOLS) {
    const b = h("button", { class: "apo-btn apo-tab", title: t.tip, text: t.label, type: "button", onclick: () => setTool(t.id) });
    tabBtns[t.id] = b; top.appendChild(b);
  }
  const mkBtn = (txt, title, fn) => h("button", { class: "apo-btn", title, text: txt, type: "button", onclick: fn });
  top.appendChild(h("span", { class: "apo-sp" }));
  const btnFit = mkBtn("Fit", "Fit the image in view (F)", () => { S.userView = false; fit(); draw(); });
  const btn100 = mkBtn("100%", "Show actual pixels (1)", () => zoomTo(1));
  const zoomIn = h("input", { class: "apo-zoom", type: "text", title: "Zoom level. Type a number (for example 50 or 200) and press Enter." });
  const applyZoomText = () => { const v = parseFloat(String(zoomIn.value).replace("%", "")); if (Number.isFinite(v) && v > 0) zoomTo(v / 100); updZoom(); };
  zoomIn.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") { applyZoomText(); zoomIn.blur(); } });
  zoomIn.addEventListener("change", applyZoomText);
  for (const ev of ["pointerdown", "mousedown", "click", "wheel"]) zoomIn.addEventListener(ev, (e) => e.stopPropagation());
  function updZoom() { if (document.activeElement !== zoomIn) zoomIn.value = Math.round(S.view.scale * 100) + "%"; }
  const btnMinus = mkBtn("−", "Zoom out", () => zoomBy(1 / 1.25));
  const btnPlus = mkBtn("+", "Zoom in", () => zoomBy(1.25));
  const btnCompare = mkBtn("Compare", "Hold to see the original (or press C)", () => {});
  const btnNative = mkBtn("⚙", "Show or hide ComfyUI's own widgets (only needed for troubleshooting; they hold the same values)", () => toggleNative());
  btnCompare.addEventListener("pointerdown", () => { S.compare = true; draw(); });
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) btnCompare.addEventListener(ev, () => { S.compare = false; draw(); });
  top.append(btnFit, zoomIn, btn100, btnMinus, btnPlus, btnCompare, btnNative);

  const body = h("div", { class: "apo-body" });
  const stage = h("div", { class: "apo-stage" });
  const left = h("div", { class: "apo-left" });
  const imgSel = h("select", { class: "apo-sel", title: "Image from ComfyUI's input folder" });
  const fileIn = h("input", { type: "file", accept: "image/*", style: "display:none" });
  const btnUp = mkBtn("Upload…", "Choose an image file to upload (you can also drop one onto the picture)", () => fileIn.click());
  const srcBar = h("div", { class: "apo-src" }, imgSel, btnUp, fileIn);
  const hintChip = h("div", { class: "apo-hint", text: "Click the colour you want removed  (Esc cancels)" });
  const cv = h("canvas", { class: "apo-cv", tabindex: "0" });
  const emptyMsg = h("div", { class: "apo-msg", text: "Choose or drop an image, or connect one." });
  const dropBox = h("div", { class: "apo-drop", text: "Drop image to load" });
  stage.append(cv, emptyMsg, dropBox, hintChip);
  left.append(srcBar, stage);
  const side = h("div", { class: "apo-side" });
  body.append(left, side);

  const status = h("div", { class: "apo-status" });
  const stSize = h("span", { text: "" }), stCur = h("span", { text: "" }), stMsg = h("span", { class: "m", text: "" });
  const spin = h("span", { class: "apo-spin" });
  status.append(stSize, stCur, spin, stMsg);
  root.append(top, body, status);

  for (const ev of ["pointerdown", "pointerup", "pointermove", "wheel", "contextmenu", "dblclick", "mousedown", "click"])
    root.addEventListener(ev, stop);                       // the graph must not move/zoom while the pointer is in the editor
  root.addEventListener("keydown", stop); root.addEventListener("keyup", stop);

  // ---- messages
  function say(text, kind) { S.msg = text || ""; S.msgKind = kind || ""; stMsg.textContent = S.msg; stMsg.className = "m " + (S.msgKind || ""); }

  // ---- source image
  function linked() { const i = (node.inputs || []).find((x) => x.name === "image_in"); return !!(i && i.link != null); }
  function sourceDescriptor() {
    if (linked()) return S.sockId ? { kind: "temp", id: S.sockId } : null;
    const v = val("image");
    if (!v) return null;
    return Object.assign({ kind: "file" }, parseImageName(v));
  }
  function viewUrl(d) {
    if (d.kind === "temp") return api.apiURL("/view?filename=" + encodeURIComponent("aporepainter_" + d.id + ".png") + "&type=temp&t=" + Date.now());
    return api.apiURL("/view?filename=" + encodeURIComponent(d.name) + "&subfolder=" + encodeURIComponent(d.subfolder || "") +
      "&type=" + (d.type || "input") + "&t=" + (S.fileStamp || 0));
  }
  function loadSource() {
    const d = sourceDescriptor();
    const key = d ? JSON.stringify(d) : (linked() ? "socket-none" : "none");
    if (key === S.imgKey) return;
    S.imgKey = key; S.src = d; S.result = null; S.resultMeta = null; S.userView = false; S.circle = null; S.redo = [];
    if (!d) {
      S.img = null; S.W = S.H = 0;
      emptyMsg.style.display = "flex";
      emptyMsg.textContent = linked() ? "Source: connected input. Run the workflow once to load it here." : "Choose or drop an image, or connect one.";
      say(linked() ? "Source: connected input (run the workflow once to load it)" : "", "");
      refreshAll(); draw(); return;
    }
    const im = new Image();
    im.onload = () => {
      if (S.imgKey !== key) return;
      S.img = im; S.W = im.naturalWidth; S.H = im.naturalHeight;
      emptyMsg.style.display = "none"; S.bgSeen = null;
      stSize.textContent = S.W + " × " + S.H;
      say("", ""); fit(); refreshAll(); draw(); schedulePreview(0);
    };
    im.onerror = () => {
      if (S.imgKey !== key) return;
      S.img = null; S.W = S.H = 0; emptyMsg.style.display = "flex";
      emptyMsg.textContent = d.kind === "temp" ? "Run the workflow once to load the connected image." : "That image could not be loaded.";
      say(d.kind === "temp" ? "The connected image is not stored any more: run the workflow once." : "Could not load the image.", "warn");
      draw();
    };
    im.src = viewUrl(d);
  }

  // ---- view
  function size() { return { w: cv.clientWidth || 1, h: cv.clientHeight || 1 }; }
  function fit() {
    if (!S.W) return;
    const s = size(); S.view = fitView(s.w, s.h, S.W, S.H, S.tool === "crop" ? 0.25 : 0.04);
  }
  function zoomTo(scale, cx, cy) {
    const s = size(); cx = cx === undefined ? s.w / 2 : cx; cy = cy === undefined ? s.h / 2 : cy;
    const [ix, iy] = toImage(S.view, cx, cy);
    scale = Math.max(0.02, Math.min(32, scale));
    S.view = { scale, ox: cx - ix * scale, oy: cy - iy * scale }; S.userView = true; draw();
  }
  function zoomBy(f, cx, cy) { zoomTo(S.view.scale * f, cx, cy); }
  function ptr(e) {                                         // pointer in canvas CSS px, correct at any graph zoom
    const r = cv.getBoundingClientRect(), k = cv.clientWidth / (r.width || 1), k2 = cv.clientHeight / (r.height || 1);
    return [(e.clientX - r.left) * k, (e.clientY - r.top) * k2];
  }

  // ---- drawing
  const checker = document.createElement("canvas"); checker.width = checker.height = 16;
  { const c = checker.getContext("2d"); c.fillStyle = "#3a3a3a"; c.fillRect(0, 0, 16, 16); c.fillStyle = "#4a4a4a"; c.fillRect(0, 0, 8, 8); c.fillRect(8, 8, 8, 8); }

  function cropVals() { return { left: num("crop_left", 0) | 0, top: num("crop_top", 0) | 0, right: num("crop_right", 0) | 0, bottom: num("crop_bottom", 0) | 0 }; }
  function cropRect() {
    let v = cropVals();
    if (val("crop_mode") === "content" && S.resultMeta && S.resultMeta.crop && S.tool === "crop") v = S.resultMeta.crop;
    return { x0: v.left, y0: v.top, x1: S.W - v.right, y1: S.H - v.bottom };
  }
  function effCrop() {                                      // the real crop: in "content" mode the one the node worked out
    const v = cropVals(); let g = geometry(S.W || 0, S.H || 0, v.left, v.top, v.right, v.bottom);
    if (val("crop_mode") === "content" && S.resultMeta && S.resultMeta.crop && S.tool === "crop") g = { ...g, ...S.resultMeta.crop };
    return g;
  }
  S.cropSize = () => { const g = effCrop(); return [g.w2, g.h2]; };            // read by the tests
  function handles() {
    const r = cropRect(), mx = (r.x0 + r.x1) / 2, my = (r.y0 + r.y1) / 2;
    return { nw: [r.x0, r.y0], n: [mx, r.y0], ne: [r.x1, r.y0], e: [r.x1, my], se: [r.x1, r.y1], s: [mx, r.y1], sw: [r.x0, r.y1], w: [r.x0, my] };
  }
  let raf = 0;
  function draw() { if (!raf) raf = requestAnimationFrame(render); }
  function render() {
    raf = 0; if (S.destroyed) return;
    updZoom();
    const dpr = window.devicePixelRatio || 1, r = cv.getBoundingClientRect();
    const zoomK = (r.width && cv.clientWidth) ? r.width / cv.clientWidth : 1;
    const cw = cv.clientWidth, ch = cv.clientHeight; if (!cw || !ch) return;
    const bw = Math.max(1, Math.round(cw * dpr * zoomK)), bh = Math.max(1, Math.round(ch * dpr * zoomK));
    if (cv.width !== bw || cv.height !== bh) { cv.width = bw; cv.height = bh; }
    const c = cv.getContext("2d"); c.setTransform(bw / cw, 0, 0, bh / ch, 0, 0);
    c.fillStyle = "#141414"; c.fillRect(0, 0, cw, ch);
    if (!S.img) return;
    const v = S.view;
    // what to show: Background = the result (Compare = original); Crop = original with the frame (or the result); Erase = original
    const wantResult = (S.tool === "background" && !S.compare) || (S.tool === "erase" && !S.compare) || (S.tool === "crop" && S.showResult && !S.compare);
    const res = wantResult && S.result ? S.result : null;
    c.imageSmoothingEnabled = v.scale < 1;
    if (res) {
      const rw = S.resultMeta && S.resultMeta.w ? S.resultMeta.w : S.W, rh = S.resultMeta && S.resultMeta.h ? S.resultMeta.h : S.H;
      const ox = S.tool === "crop" ? v.ox + (cropRect().x0 > 0 ? 0 : 0) : v.ox;
      c.save(); c.translate(S.tool === "crop" ? (cw - rw * v.scale) / 2 : v.ox, S.tool === "crop" ? (ch - rh * v.scale) / 2 : v.oy);
      c.fillStyle = c.createPattern(checker, "repeat"); c.fillRect(0, 0, rw * v.scale, rh * v.scale);
      c.drawImage(res, 0, 0, rw * v.scale, rh * v.scale); c.restore();
      if (S.tool === "erase") drawErase(c);
      return;
    }
    c.fillStyle = c.createPattern(checker, "repeat");
    if (S.tool === "crop") {
      const rr = cropRect(), x0 = Math.min(rr.x0, 0), y0 = Math.min(rr.y0, 0), x1 = Math.max(rr.x1, S.W), y1 = Math.max(rr.y1, S.H);
      const [a, b] = toScreen(v, x0, y0), [d, e] = toScreen(v, x1, y1);
      c.fillRect(a, b, d - a, e - b);
    } else {
      const [a, b] = toScreen(v, 0, 0); c.fillRect(a, b, S.W * v.scale, S.H * v.scale);
    }
    c.drawImage(S.img, v.ox, v.oy, S.W * v.scale, S.H * v.scale);
    if (S.tool === "crop") drawCrop(c, cw, ch);
    if (S.tool === "erase") drawErase(c);
  }
  function drawCrop(c, cw, ch) {
    const v = S.view, rr = cropRect();
    const [x0, y0] = toScreen(v, rr.x0, rr.y0), [x1, y1] = toScreen(v, rr.x1, rr.y1);
    const fill = val("outward_fill"), g = effCrop();
    if (fill === "colour" || fill === "background") {            // show what the added area will be filled with
      const col = fill === "colour" ? (val("fill_color") || "#000000") : (S.bgSeen || val("bg_color") || "#ffffff");
      c.save(); c.beginPath(); c.rect(x0, y0, x1 - x0, y1 - y0);
      const [a, b] = toScreen(v, 0, 0); c.rect(a, b, S.W * v.scale, S.H * v.scale);
      c.clip("evenodd"); c.fillStyle = col; c.fillRect(0, 0, cw, ch); c.restore();
    }
    c.save(); c.fillStyle = "rgba(0,0,0,.55)"; c.beginPath(); c.rect(0, 0, cw, ch); c.rect(x0, y0, x1 - x0, y1 - y0); c.fill("evenodd"); c.restore();
    c.lineWidth = 1.5; c.strokeStyle = "#fff"; c.strokeRect(x0, y0, x1 - x0, y1 - y0);
    c.setLineDash([5, 4]); c.strokeStyle = "#000"; c.strokeRect(x0, y0, x1 - x0, y1 - y0); c.setLineDash([]);
    // image edge ticks where the frame is outside the picture
    c.strokeStyle = "rgba(255,255,255,.35)"; c.setLineDash([2, 3]);
    const [ix0, iy0] = toScreen(v, 0, 0), [ix1, iy1] = toScreen(v, S.W, S.H);
    c.strokeRect(ix0, iy0, ix1 - ix0, iy1 - iy0); c.setLineDash([]);
    const label = g.w2 + " × " + g.h2; c.font = "600 12px system-ui,sans-serif";
    const tw = c.measureText(label).width + 12, lx = Math.max(2, Math.min(cw - tw - 2, (x0 + x1) / 2 - tw / 2)), ly = Math.max(2, Math.min(ch - 22, y0 + 6));
    c.fillStyle = "rgba(0,0,0,.7)"; c.fillRect(lx, ly, tw, 18); c.fillStyle = "#fff"; c.fillText(label, lx + 6, ly + 13);
    for (const [name, [hx, hy]] of Object.entries(handles())) {
      const [sx, sy] = toScreen(v, hx, hy);
      c.fillStyle = S.drag && S.drag.handle === name ? "#3b82f6" : "#fff"; c.strokeStyle = "#000"; c.lineWidth = 1;
      c.fillRect(sx - 5, sy - 5, 10, 10); c.strokeRect(sx - 5, sy - 5, 10, 10);
    }
  }
  function hitHandle(px, py) {
    if (S.tool !== "crop" || !S.img) return null;
    const v = S.view; let best = null, bd = 11;
    for (const [name, [hx, hy]] of Object.entries(handles())) {
      const [sx, sy] = toScreen(v, hx, hy), d = Math.max(Math.abs(sx - px), Math.abs(sy - py));
      if (d < bd) { bd = d; best = name; }
    }
    if (best) return best;
    const rr = cropRect(), [x0, y0] = toScreen(v, rr.x0, rr.y0), [x1, y1] = toScreen(v, rr.x1, rr.y1);   // edges
    const inY = py > y0 - 6 && py < y1 + 6, inX = px > x0 - 6 && px < x1 + 6;
    if (inY && Math.abs(px - x0) < 6) return "w"; if (inY && Math.abs(px - x1) < 6) return "e";
    if (inX && Math.abs(py - y0) < 6) return "n"; if (inX && Math.abs(py - y1) < 6) return "s";
    return null;
  }
  const CURSORS = { n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize", ne: "nesw-resize", sw: "nesw-resize", nw: "nwse-resize", se: "nwse-resize" };


  // ---- erase: the circle, the list of marks (ops_json), undo/redo
  const R_MIN = 2, R_MAX = 400, MAX_MARKS = 200;
  function ensureCircle() {
    if (!S.circle && S.W) S.circle = { cx: Math.round(S.W / 2), cy: Math.round(S.H / 2), r: Math.max(8, Math.round(0.06 * Math.min(S.W, S.H))) };
    return S.circle;
  }
  function eraseState() {                                   // tolerant reader of the ops_json widget
    let d = null; try { d = JSON.parse(String(val("ops_json") || "")); } catch (e) { d = null; }
    const ok = d && typeof d === "object" && Array.isArray(d.ops);
    const ops = ok ? d.ops.filter((o) => o && o.t === "erase" && Number.isFinite(+o.cx) && Number.isFinite(+o.cy) && Number.isFinite(+o.r)) : [];
    const src = ok && Array.isArray(d.src) ? [Math.round(+d.src[0]) || 0, Math.round(+d.src[1]) || 0] : [0, 0];
    const mismatch = !!(S.W && ops.length && src[0] && src[1] && (src[0] !== S.W || src[1] !== S.H));
    return { ops, src, mismatch };
  }
  function writeOps(ops, src) {
    setVal("ops_json", JSON.stringify({ v: 1, src: src || [S.W, S.H], ops }));
    if (!ops.length) { S.result = null; S.resultMeta = null; S.info = ""; }
    refreshAll(); draw(); schedulePreview(0);
  }
  function setRadius(r) { const c = ensureCircle(); if (!c) return; c.r = clampInt(r, R_MIN, R_MAX); refreshAll(); draw(); }
  function doErase() {
    if (!S.img) { say("Load an image first.", "warn"); return; }
    const c = ensureCircle(), st = eraseState();
    if (st.mismatch) { say("These marks were made on a " + st.src[0] + " × " + st.src[1] + " picture. Press Re-scale marks first.", "warn"); return; }
    if (st.ops.length >= MAX_MARKS) { say("Limit reached: " + MAX_MARKS + " marks. Chain another ApoRepainter node.", "warn"); return; }
    const ops = st.ops.slice(); ops.push({ t: "erase", cx: c.cx, cy: c.cy, r: c.r });
    S.redo = []; S.flashUntil = performance.now() + 600; setTimeout(draw, 650);
    writeOps(ops);
  }
  function undoErase() {
    const st = eraseState(); if (!st.ops.length || st.mismatch) return;
    const ops = st.ops.slice(); S.redo.push(ops.pop()); writeOps(ops);
  }
  function redoErase() {
    if (!S.redo.length) return;
    const st = eraseState(); if (st.mismatch) return;
    const ops = st.ops.slice(); ops.push(S.redo.pop()); writeOps(ops);
  }
  function clearErase() {
    const st = eraseState(); if (!st.ops.length) return;
    if (!window.confirm("⚠️ CLEAR ALL ERASES? ⚠️\n\nThis removes all " + st.ops.length + " erase marks from this node.\nYou can only get them back by drawing them again.")) return;
    S.redo = []; writeOps([]);
  }
  function rescaleMarks() {
    const st = eraseState(); if (!st.mismatch) return;
    const kx = S.W / st.src[0], ky = S.H / st.src[1], kr = (kx + ky) / 2;
    writeOps(st.ops.map((o) => ({ ...o, cx: Math.round(o.cx * kx), cy: Math.round(o.cy * ky), r: clampInt(o.r * kr, R_MIN, R_MAX) })));
  }
  function nearRim(px, py) {
    const c = ensureCircle(); if (!c || S.tool !== "erase") return false;
    const [sx, sy] = toScreen(S.view, c.cx, c.cy);
    return Math.abs(Math.hypot(px - sx, py - sy) - c.r * S.view.scale) < 9;
  }
  function drawErase(c) {
    const cc = ensureCircle(); if (!cc) return;
    const v = S.view, st = eraseState();
    if (S.showHistory) {
      c.save(); c.lineWidth = 1; c.strokeStyle = "rgba(255,255,255,.45)"; c.setLineDash([3, 3]);
      for (const o of st.ops) { const [x, y] = toScreen(v, o.cx, o.cy); c.beginPath(); c.arc(x, y, Math.max(1, o.r * v.scale), 0, Math.PI * 2); c.stroke(); }
      c.restore();
    }
    const [x, y] = toScreen(v, cc.cx, cc.cy), rs = Math.max(2, cc.r * v.scale), fe = Math.max(0, num("erase_feather", 6)) * v.scale;
    const flash = S.flashUntil && performance.now() < S.flashUntil;
    c.save();
    if (fe > 1) { c.lineWidth = 1; c.strokeStyle = "rgba(255,255,255,.35)"; c.setLineDash([2, 3]); c.beginPath(); c.arc(x, y, rs + fe, 0, Math.PI * 2); c.stroke(); }
    c.setLineDash([]); c.lineWidth = 2.5; c.strokeStyle = flash ? "#3b82f6" : "#fff"; c.beginPath(); c.arc(x, y, rs, 0, Math.PI * 2); c.stroke();
    c.lineWidth = 1.5; c.setLineDash([6, 5]); c.strokeStyle = "#000"; c.beginPath(); c.arc(x, y, rs, 0, Math.PI * 2); c.stroke(); c.setLineDash([]);
    c.lineWidth = 1; c.strokeStyle = "#fff"; c.beginPath(); c.moveTo(x - 6, y); c.lineTo(x + 6, y); c.moveTo(x, y - 6); c.lineTo(x, y + 6); c.stroke();
    for (const [hx, hy] of [[x + rs, y], [x - rs, y], [x, y + rs], [x, y - rs]]) { c.fillStyle = "#fff"; c.strokeStyle = "#000"; c.fillRect(hx - 4, hy - 4, 8, 8); c.strokeRect(hx - 4, hy - 4, 8, 8); }
    const label = "r " + cc.r + "  (diameter " + cc.r * 2 + ")"; c.font = "600 12px system-ui,sans-serif";
    const tw = c.measureText(label).width + 16, lx = Math.max(2, Math.min(cv.clientWidth - tw - 2, x - tw / 2)), ly = Math.max(2, Math.min(cv.clientHeight - 22, y + rs + fe + 8));
    c.fillStyle = "rgba(0,0,0,.72)"; c.fillRect(lx, ly, tw, 18); c.fillStyle = "#fff"; c.fillText(label, lx + 6, ly + 13);
    c.restore();
  }

  // ---- pointer
  cv.addEventListener("pointerdown", (e) => {
    cv.focus({ preventScroll: true });
    const [px, py] = ptr(e);
    if (S.eyedrop && e.button === 0) { sampleAt(px, py); return; }
    if (e.button === 1 || (e.button === 0 && S.spaceDown)) { S.drag = { pan: true, px, py, v0: { ...S.view } }; cv.setPointerCapture(e.pointerId); e.preventDefault(); return; }
    if (S.tool === "erase" && e.button === 0 && S.img) {                    // the circle: rim = resize, anywhere else = place / move
      const c = ensureCircle(), [ix, iy] = toImage(S.view, px, py);
      if (nearRim(px, py)) S.drag = { circle: "resize" };
      else {
        const [sx, sy] = toScreen(S.view, c.cx, c.cy), inside = Math.hypot(px - sx, py - sy) <= c.r * S.view.scale;
        S.drag = { circle: "move", ox: inside ? c.cx - ix : 0, oy: inside ? c.cy - iy : 0 };
        c.cx = clampInt(ix + S.drag.ox, 0, S.W); c.cy = clampInt(iy + S.drag.oy, 0, S.H); refreshAll(); draw();
      }
      cv.setPointerCapture(e.pointerId); return;
    }
    const hd = e.button === 0 ? hitHandle(px, py) : null;
    if (hd) { S.drag = { handle: hd, vals0: cropVals() }; cv.setPointerCapture(e.pointerId); draw(); return; }
    if (e.button === 0 && S.img) { S.drag = { pan: true, px, py, v0: { ...S.view } }; cv.setPointerCapture(e.pointerId); cv.style.cursor = "grabbing"; }   // plain drag on the picture = pan
  });
  cv.addEventListener("pointermove", (e) => {
    const [px, py] = ptr(e), [ix, iy] = toImage(S.view, px, py);
    if (S.img) stCur.textContent = Math.round(ix) + ", " + Math.round(iy);
    if (S.drag && S.drag.pan) { S.view = { scale: S.drag.v0.scale, ox: S.drag.v0.ox + (px - S.drag.px), oy: S.drag.v0.oy + (py - S.drag.py) }; S.userView = true; draw(); return; }
    if (S.drag && S.drag.circle) {
      const c = ensureCircle();
      if (S.drag.circle === "resize") c.r = clampInt(Math.hypot(ix - c.cx, iy - c.cy), R_MIN, R_MAX);
      else { c.cx = clampInt(ix + S.drag.ox, 0, S.W); c.cy = clampInt(iy + S.drag.oy, 0, S.H); }
      refreshAll(); draw(); return;
    }
    if (S.drag && S.drag.handle) {
      const nv = dragHandle(S.drag.handle, S.drag.vals0, ix, iy, S.W, S.H, val("snap_multiple"), e.altKey);
      for (const k of ["left", "top", "right", "bottom"]) setVal("crop_" + k, nv[k], false);
      refreshCropUi(); draw(); return;
    }
    const hd = hitHandle(px, py);
    if (!S.drag) cv.style.cursor = S.eyedrop ? "crosshair" : S.tool === "erase" ? (nearRim(px, py) ? "nwse-resize" : "crosshair") : hd ? CURSORS[hd] : "grab";
  });
  const endDrag = (e) => {
    if (!S.drag) return;
    const was = S.drag; S.drag = null;
    try { cv.releasePointerCapture(e.pointerId); } catch (x) { /* already released */ }
    if (was.handle) {                                   // write through the callbacks once, at the end
      for (const k of ["left", "top", "right", "bottom"]) { const w = widget("crop_" + k); try { w && w.callback && w.callback(w.value); } catch (x) { /* ok */ } }
      try { (node.graph || app.graph).setDirtyCanvas(true, true); } catch (x) { /* ok */ }
      onParamChanged("crop_left");
    }
    draw();
  };
  cv.addEventListener("pointerup", endDrag); cv.addEventListener("pointercancel", endDrag);
  cv.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (S.tool === "erase" && e.shiftKey && ensureCircle()) { const dy = e.deltaY || e.deltaX; setRadius(S.circle.r + (dy < 0 ? 1 : -1) * Math.max(1, Math.round(S.circle.r * 0.08))); return; }
    const [px, py] = ptr(e); zoomBy(e.deltaY < 0 ? 1.15 : 1 / 1.15, px, py); }, { passive: false });
  cv.addEventListener("keydown", (e) => {
    if (e.code === "Space") { S.spaceDown = true; cv.style.cursor = "grab"; e.preventDefault(); }
    else if (e.key === "f" || e.key === "F") { S.userView = false; fit(); draw(); }
    else if (e.key === "1") zoomTo(1);
    else if (e.key === "+" || e.key === "=") zoomBy(1.25);
    else if (e.key === "-") zoomBy(1 / 1.25);
    else if (e.key === "c" || e.key === "C") { S.compare = true; draw(); }
    else if (e.key === "Escape" && S.eyedrop) setEyedrop(false);
    else if (S.tool === "crop" && e.key.startsWith("Arrow")) nudge(e);
    else if (S.tool === "erase") {
      if (e.key === "[" || e.key === "]") { e.preventDefault(); const st = e.shiftKey ? 10 : 2; if (ensureCircle()) setRadius(S.circle.r + (e.key === "]" ? st : -st)); }
      else if (e.key === "Enter") { e.preventDefault(); doErase(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === "z" || e.key === "Z") && !e.shiftKey) { e.preventDefault(); undoErase(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === "y" || e.key === "Y" || ((e.key === "z" || e.key === "Z") && e.shiftKey))) { e.preventDefault(); redoErase(); }
    }
  });
  cv.addEventListener("keyup", (e) => {
    if (e.code === "Space") { S.spaceDown = false; cv.style.cursor = "default"; }
    if (e.key === "c" || e.key === "C") { S.compare = false; draw(); }
  });
  let selEdge = "left";
  function nudge(e) {
    const step = e.shiftKey ? 10 : 1, d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!d) return; e.preventDefault();
    const v = cropVals(); const map = { left: ["left", d[0]], right: ["right", -d[0]], top: ["top", d[1]], bottom: ["bottom", -d[1]] };
    const horiz = selEdge === "left" || selEdge === "right";
    const [name, delta] = map[selEdge]; if (horiz && d[0] === 0) return; if (!horiz && d[1] === 0) return;
    const nv = Object.assign({}, v); nv[name] = clampInt(v[name] + delta * step, -SIDE_MAX, SIDE_MAX);
    const g = geometry(S.W, S.H, nv.left, nv.top, nv.right, nv.bottom);
    setVal("crop_" + name, g[name]); refreshCropUi(); onParamChanged("crop_left"); draw();
  }
  cv.addEventListener("dblclick", (e) => { if (S.tool === "erase" && S.img) { const [px, py] = ptr(e), c = ensureCircle(), [sx, sy] = toScreen(S.view, c.cx, c.cy); if (Math.hypot(px - sx, py - sy) <= c.r * S.view.scale) doErase(); return; } if (S.tool === "crop") { selEdge = ["left", "top", "right", "bottom"][(["left", "top", "right", "bottom"].indexOf(selEdge) + 1) % 4]; say("Selected edge: " + selEdge + " (arrow keys move it)"); } });

  // ---- eyedropper / sample
  function sampleAt(px, py) {
    if (!S.img) return;
    const [ix, iy] = toImage(S.view, px, py);
    if (ix < 0 || iy < 0 || ix >= S.W || iy >= S.H) { say("Click on the picture to pick a colour.", "warn"); return; }
    const oc = document.createElement("canvas"); oc.width = oc.height = 5;
    const x = Math.max(0, Math.min(S.W - 5, Math.round(ix) - 2)), y = Math.max(0, Math.min(S.H - 5, Math.round(iy) - 2));
    oc.getContext("2d").drawImage(S.img, x, y, 5, 5, 0, 0, 5, 5);
    const d = oc.getContext("2d").getImageData(0, 0, 5, 5).data, ch = [[], [], []];
    for (let i = 0; i < 25; i++) for (let k = 0; k < 3; k++) ch[k].push(d[i * 4 + k]);
    const med = ch.map((a) => { a.sort((p, q) => p - q); return a[12]; });
    const hex = "#" + med.map((v) => v.toString(16).padStart(2, "0")).join("");
    setVal("bg_mode", "manual"); setVal("bg_color", hex); setEyedrop(false);
    say("Picked " + hex, ""); refreshAll(); onParamChanged("bg_color");
  }
  function setEyedrop(on) { S.eyedrop = on; cv.style.cursor = on ? "crosshair" : "default"; hintChip.style.display = on ? "block" : "none"; if (S.refreshers.eyedrop) S.refreshers.eyedrop(); }

  // ---- preview
  function stateForServer() {
    const st = {};
    for (const n of MANAGED) { const w = widget(n); if (w) st[n] = w.value; }
    return st;
  }
  function wantsPreview() { return S.tool === "background" || (S.tool === "erase" && eraseState().ops.length > 0) || (S.tool === "crop" && (S.showResult || val("crop_mode") === "content")); }
  function schedulePreview(ms) {
    clearTimeout(S.timer);
    if (!S.src || !S.img) return;
    if (!wantsPreview()) return;
    S.timer = setTimeout(requestPreview, ms === undefined ? 150 : ms);
  }
  async function requestPreview() {
    if (!S.src) return;
    const id = ++S.reqId;
    if (S.abort) { try { S.abort.abort(); } catch (e) { /* ok */ } }
    const ac = new AbortController(); S.abort = ac;
    clearTimeout(S.spinTimer); S.spinTimer = setTimeout(() => { spin.style.display = "inline-block"; }, 250);
    try {
      const resp = await api.fetchApi("/aporepainter/preview", { method: "POST", signal: ac.signal,
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ src: S.src, state: stateForServer(), display_max: 2048 }) });
      if (id !== S.reqId) return;
      if (!resp.ok) {
        let m = "Preview failed (" + resp.status + ")"; try { m = (await resp.json()).error || m; } catch (e) { /* not json */ }
        say(m, "err"); return;
      }
      const blob = await resp.blob(); if (id !== S.reqId) return;
      const bmp = await createImageBitmap(blob); if (id !== S.reqId) return;
      let meta = {}; try { meta = JSON.parse(resp.headers.get("X-Apo-Meta") || "{}"); } catch (e) { /* ok */ }
      const sz = (resp.headers.get("X-Apo-Size") || "").split("x");
      meta.w = parseInt(sz[0], 10) || meta.w || S.W; meta.h = parseInt(sz[1], 10) || meta.h || S.H;
      meta.scale = parseFloat(resp.headers.get("X-Apo-Scale") || "1") || 1;
      S.result = bmp; S.resultMeta = meta; S.info = resp.headers.get("X-Apo-Info") || "";
      if (S.bgSeen === null && meta.detected_bg) S.bgSeen = meta.detected_bg;
      say("", ""); refreshInfo(); refreshCropUi(); draw();
    } catch (e) {
      if (e && e.name === "AbortError") return;
      if (id === S.reqId) say("Preview failed: " + (e && e.message ? e.message : e), "err");
    } finally {
      if (id === S.reqId) { clearTimeout(S.spinTimer); spin.style.display = "none"; }
    }
  }
  async function autoDetect() {
    if (!S.src) { say("Load an image first.", "warn"); return; }
    try {
      const resp = await api.fetchApi("/aporepainter/detect", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ src: S.src }) });
      const j = await resp.json();
      if (!resp.ok) { say(j.error || "Detect failed", "err"); return; }
      S.conf = j.confidence; S.bgSeen = j.bg;
      setVal("bg_mode", "auto"); setVal("bg_color", j.bg);
      say("Detected " + j.bg + " (" + Math.round(j.confidence * 100) + "% of the border)" + (j.confidence < 0.6 ? " - low confidence, check the result" : ""), j.confidence < 0.6 ? "warn" : "");
      refreshAll(); onParamChanged("bg_color");
    } catch (e) { say("Detect failed: " + e.message, "err"); }
  }

  // ---- panel
  function refreshInfo() { if (S.refreshers.info) S.refreshers.info(); }
  function refreshCropUi() { if (S.refreshers.crop) S.refreshers.crop(); }
  function refreshAll() { for (const k of Object.keys(S.refreshers)) { try { S.refreshers[k](); } catch (e) { /* one control failing must not stop the rest */ } } }
  function onParamChanged(name) {
    draw();
    if (name === "tool") return;
    if (S.tool === "background" || S.tool === "erase" || (S.tool === "crop" && wantsPreview())) schedulePreview(150);
  }

  function ctl(name, labelOverride) {
    const w = widget(name);
    const label = labelOverride || LABELS[name] || name;
    if (!w) return h("div", { class: "apo-note warn", text: name + " is missing" });
    const tip = (w.options && w.options.tooltip) || "";
    const row = h("div", { class: "apo-row", title: tip }, h("label", { text: label }));
    const t = realType(w);
    const o = w.options || {};
    const write = (v) => { setVal(name, v); onParamChanged(name); };
    if (t === "combo") {
      const sel = h("select", { class: "apo-sel" });
      const values = Array.isArray(o.values) ? o.values : (typeof o.values === "function" ? o.values() : []);
      for (const v of values) sel.appendChild(h("option", { value: String(v), text: String(v) }));
      sel.onchange = () => write(sel.value);
      row.appendChild(sel); S.refreshers[name] = () => { sel.value = String(w.value); };
    } else if (t === "toggle") {
      const cb = h("input", { type: "checkbox" }); cb.onchange = () => write(cb.checked);
      row.appendChild(h("div", null, cb)); S.refreshers[name] = () => { cb.checked = !!w.value; };
    } else if (t === "number" || t === "slider") {
      const isInt = (o.round === 1 || o.precision === 0 || (Number.isInteger(o.step) && Number.isInteger(w.value) && o.step >= 1));
      const min = o.min, max = o.max, step = o.step2 || (o.step ? (o.step >= 1 && !isInt ? o.step / 10 : o.step) : (isInt ? 1 : 0.01));
      const fmt = (v) => isInt ? String(Math.round(v)) : (Math.round(v * 1000) / 1000).toString();
      const ni = h("input", { type: "number", class: "apo-in", step: String(step) });
      if (min !== undefined) ni.min = String(min); if (max !== undefined) ni.max = String(max);
      const clampv = (v) => { v = Number(v); if (!Number.isFinite(v)) return w.value; if (min !== undefined) v = Math.max(min, v); if (max !== undefined) v = Math.min(max, v); return isInt ? Math.round(v) : v; };
      ni.onchange = () => write(clampv(ni.value));
      if (min !== undefined && max !== undefined && max - min <= 1000 && name !== "hole_min_size") {
        const rg = h("input", { type: "range", min: String(min), max: String(max), step: String(step) });
        rg.oninput = () => { ni.value = fmt(clampv(rg.value)); setVal(name, clampv(rg.value), false); onParamChanged(name); };
        rg.onchange = () => write(clampv(rg.value));
        row.appendChild(h("div", { class: "apo-pair" }, rg, ni));
        S.refreshers[name] = () => { rg.value = String(w.value); ni.value = fmt(w.value); };
      } else { row.appendChild(ni); S.refreshers[name] = () => { ni.value = fmt(w.value); }; }
    } else {
      const ti = h("input", { type: "text", class: "apo-in" });
      ti.onchange = () => write(ti.value); row.appendChild(ti); S.refreshers[name] = () => { ti.value = String(w.value ?? ""); };
    }
    return row;
  }
  const sec = (title, ...kids) => h("div", { class: "apo-sec" }, h("h4", { text: title }), ...kids);

  function colourCtl(name, extra) {
    const w = widget(name); if (!w) return h("div");
    const row = h("div", { class: "apo-row", title: (w.options && w.options.tooltip) || "" }, h("label", { text: LABELS[name] || name }));
    const col = h("input", { type: "color", style: "width:26px;height:24px;padding:0;border:1px solid #666;background:none" });
    const tx = h("input", { type: "text", class: "apo-in", style: "flex:1" });
    const apply = (v) => { if (/^#[0-9a-fA-F]{6}$/.test(v)) { if (name === "bg_color") setVal("bg_mode", "manual"); setVal(name, v.toLowerCase()); refreshAll(); onParamChanged(name); } };
    col.oninput = () => apply(col.value); tx.onchange = () => apply(tx.value.trim());
    row.appendChild(h("div", { style: "display:flex;gap:5px;align-items:center" }, col, tx, extra || ""));
    S.refreshers[name] = () => { const v = String(w.value || "#000000"); tx.value = v; if (/^#[0-9a-fA-F]{6}$/.test(v)) col.value = v; };
    return row;
  }

  function buildBackgroundPanel() {
    const eye = mkBtn("Eyedropper", "Pick the colour to remove: press this, then click that colour on the picture", () => setEyedrop(!S.eyedrop));
    S.refreshers.eyedrop = () => eye.classList.toggle("on", S.eyedrop);
    const det = mkBtn("Auto-detect", "Detect the background colour from the picture's border", autoDetect);
    side.appendChild(sec("Colour to remove",
      ctl("bg_mode"), colourCtl("bg_color"),
      h("div", { class: "apo-row full" }, h("div", { style: "display:flex;gap:6px" }, det, eye)), ctl("direction")));
    side.appendChild(sec("How much", ctl("tolerance"), ctl("solid_threshold"), ctl("decontaminate")));
    side.appendChild(sec("Photos and holes", ctl("scope"), ctl("leak_guard"), ctl("holes"), ctl("hole_min_size"),
      h("div", { class: "apo-note", text: "Photo on black: scope border_connected, tolerance 0.08, solid 0.15, leak guard 4." })));
  }
  function buildErasePanel() {
    side.appendChild(h("div", { class: "apo-note", text: "Click or drag on the picture to place the circle. Drag its rim to resize it (or Shift + mouse wheel, or the [ and ] keys). Then press Erase (or Enter, or double-click inside the circle). Use Space + drag to move the picture." }));
    const rIn = h("input", { type: "number", class: "apo-in", min: String(R_MIN), max: String(R_MAX), title: "Circle radius in pixels" });
    rIn.addEventListener("keydown", (e) => e.stopPropagation());
    rIn.onchange = () => { if (Number.isFinite(+rIn.value)) setRadius(+rIn.value); };
    const pos = h("div", { class: "apo-note" });
    const eraseBtn = mkBtn("Erase", "Rebuild the area inside the circle from its surroundings (Enter)", doErase); eraseBtn.classList.add("on", "apo-big");
    const undoB = mkBtn("Undo", "Remove the last erase (Ctrl+Z)", undoErase), redoB = mkBtn("Redo", "Put the last undone erase back (Ctrl+Y)", redoErase);
    const clearB = mkBtn("Clear all", "Remove every erase mark from this node", clearErase); clearB.classList.add("warn");
    const hist = h("input", { type: "checkbox" }); hist.onchange = () => { S.showHistory = hist.checked; draw(); };
    const count = h("div", { class: "apo-note" });
    const warn = h("div", { class: "apo-note warn" });
    const rescale = mkBtn("Re-scale marks", "Scale the marks to this picture's size", rescaleMarks);
    const mismatchBox = h("div", {}, warn, rescale);
    side.appendChild(sec("Circle", h("div", { class: "apo-row" }, h("label", { text: "Radius (px)" }), rIn), pos, eraseBtn,
      h("div", { class: "apo-btnrow" }, undoB, redoB, clearB),
      h("label", { class: "apo-note", style: "display:flex;gap:6px;align-items:center;cursor:pointer" }, hist, "Show earlier erases on the picture"), count, mismatchBox));
    side.appendChild(sec("How it is rebuilt", ctl("erase_method"), ctl("erase_feather"), ctl("erase_grain"),
      h("div", { class: "apo-note", text: "auto picks smooth (gradients, plain areas) or texture (patterns, fabric, foliage). Texture can take a second or two on big circles. Feather softens the edge outside the circle." })));
    S.refreshers.erase = () => {
      const c = ensureCircle(), st = eraseState();
      if (c && document.activeElement !== rIn) rIn.value = String(c.r);
      pos.textContent = c ? "Circle at " + c.cx + ", " + c.cy + "   (r " + c.r + ", diameter " + c.r * 2 + ")" : "Load an image to place the circle.";
      count.textContent = st.ops.length ? st.ops.length + " erase" + (st.ops.length === 1 ? "" : "s") + " so far" : "No erases yet.";
      undoB.disabled = !st.ops.length || st.mismatch; redoB.disabled = !S.redo.length || st.mismatch; clearB.disabled = !st.ops.length; eraseBtn.disabled = !S.img;
      mismatchBox.style.display = st.mismatch ? "block" : "none";
      warn.textContent = st.mismatch ? "These erases were made on a " + st.src[0] + " × " + st.src[1] + " picture but this one is " + S.W + " × " + S.H + ", so they are being skipped." : "";
    };
  }
  function buildCropPanel() {
    const readBig = h("div", { class: "big" }), readSides = h("div", { class: "sm" }), readNote = h("div", { class: "sm" });
    side.appendChild(h("div", { class: "apo-read" }, readBig, readSides, readNote));
    S.refreshers.crop = () => {
      const v = cropVals(); let g = geometry(S.W || 0, S.H || 0, v.left, v.top, v.right, v.bottom);
      let after = S.W ? g.w2 + " × " + g.h2 : "-";
      if (val("crop_mode") === "content" && S.resultMeta && S.resultMeta.crop) { const m = S.resultMeta.crop; after = m.w2 + " × " + m.h2; g = { ...g, ...m }; }
      const lab = (t) => h("span", { class: "lab", text: t });          // purple label, white/grey numbers
      readBig.replaceChildren(lab("Before"), " " + (S.W ? S.W + " × " + S.H : "-") + "  →  ", lab("After"), " " + after);
      const side4 = (k, n) => [lab(n), " " + g[k] + (g[k] < 0 ? " (+" + (-g[k]) + " px added)" : "")];
      const gap = "   ";
      readSides.replaceChildren(...side4("left", "L"), gap, ...side4("top", "T"), gap, ...side4("right", "R"), gap, ...side4("bottom", "B"));
      const sn = parseInt(val("snap_multiple"), 10) || 1;
      readNote.textContent = (sn > 1 ? "snap " + sn + " (hold Alt to drag freely)" : "") + (g.clamped ? "  limited to 1 px minimum" : "");
      if (S.refreshers.exact) S.refreshers.exact();
    };
    side.appendChild(sec("Crop", ctl("crop_mode"),
      ctl("crop_left", "Left (px)"), ctl("crop_top", "Top (px)"), ctl("crop_right", "Right (px)"), ctl("crop_bottom", "Bottom (px)"),
      h("div", { class: "apo-note", text: "Positive cuts inward, negative adds area outside the picture. Drag the handles on the picture, or type here." }),
      ctl("content_pad")));
    // exact size form
    const wIn = h("input", { type: "number", class: "apo-in", min: "1", max: "16384" }), hIn = h("input", { type: "number", class: "apo-in", min: "1", max: "16384" });
    let anchor = "c"; const grid = h("div", { class: "apo-grid3" }); const abtn = {};
    const arrows = { tl: "↖", t: "↑", tr: "↗", l: "←", c: "•", r: "→", bl: "↙", b: "↓", br: "↘" };
    for (const a of ANCHORS) { const b = h("button", { type: "button", text: arrows[a], title: "Anchor: " + a, onclick: () => { anchor = a; paint(); } }); abtn[a] = b; grid.appendChild(b); }
    const paint = () => { for (const a of ANCHORS) abtn[a].classList.toggle("on", a === anchor); };
    paint();
    S.exactForm = { anchor: () => anchor, set: (w, h2, a) => { wIn.value = w; hIn.value = h2; if (ANCHORS.includes(a)) anchor = a; paint(); } };
    S.refreshers.exact = () => { if (document.activeElement !== wIn && document.activeElement !== hIn) { const g = effCrop(); if (S.W) { wIn.value = g.w2; hIn.value = g.h2; } } };
    const apply = mkBtn("Apply size", "Set the four crop values for exactly this size", () => {
      const tw = parseInt(wIn.value, 10), th = parseInt(hIn.value, 10);
      if (!S.W || !(tw >= 1) || !(th >= 1)) { say("Enter a width and a height.", "warn"); return; }
      const v = exactSizeValues(S.W, S.H, tw, th, anchor);
      for (const k of Object.keys(v)) setVal("crop_" + k, clampInt(v[k], -SIDE_MAX, SIDE_MAX));
      setVal("crop_mode", "manual"); refreshAll(); onParamChanged("crop_left");
    });
    side.appendChild(sec("Exact size", h("div", { class: "apo-row" }, h("label", { text: "Width × Height" }), h("div", { class: "apo-pair", style: "grid-template-columns:1fr 1fr" }, wIn, hIn)),
      h("div", { class: "apo-row" }, h("label", { text: "Anchor" }), grid), h("div", { class: "apo-row full" }, h("div", { style: "display:flex;gap:6px" }, apply,
        mkBtn("Reset crop", "Set all four values back to 0", () => { for (const k of ["left", "top", "right", "bottom"]) setVal("crop_" + k, 0); setVal("crop_mode", "manual"); refreshAll(); onParamChanged("crop_left"); }),
        mkBtn("Crop to content", "Crop to the non-transparent area (needs transparency: run the Background tool first)", () => { setVal("crop_mode", "content"); refreshAll(); onParamChanged("crop_mode"); })))));
    side.appendChild(sec("Added area", ctl("outward_fill"), colourCtl("fill_color"), ctl("snap_multiple")));
    const viewBtn = mkBtn("Show result", "Switch between the editing frame and the real cropped result", () => {
      S.showResult = !S.showResult; viewBtn.classList.toggle("on", S.showResult); viewBtn.textContent = S.showResult ? "Show frame" : "Show result";
      if (S.showResult) schedulePreview(0); draw();
    });
    viewBtn.classList.toggle("on", S.showResult); viewBtn.textContent = S.showResult ? "Show frame" : "Show result";
    side.appendChild(h("div", { class: "apo-row full" }, viewBtn));
  }

  // ---- presets: five named slots per tool, stored by the server in user_presets/ (starters ship in presets/)
  try { const ps = node.properties && node.properties.aporepainter_presetsel; if (ps && typeof ps === "object") S.presetSel = { ...ps }; } catch (e) { /* ok */ }
  const sameVal = (a, b) => {
    if (typeof a === "number" || typeof b === "number") return Math.abs(Number(a) - Number(b)) < 1e-6;
    if (typeof a === "boolean" || typeof b === "boolean") return !!a === !!b;
    return String(a).toLowerCase() === String(b).toLowerCase();
  };
  function curValues(tool) { const o = {}; for (const k of PKEYS[tool] || []) { const v = val(k); if (v !== undefined) o[k] = v; } return o; }
  function slotModified(tool, slot) {
    if (!slot) return false;
    for (const k of Object.keys(slot.values || {})) { const v = val(k); if (v !== undefined && !sameVal(v, slot.values[k])) return true; }
    if (tool === "crop" && slot.recipe && S.W) { const c = cropVals(), g = geometry(S.W, S.H, c.left, c.top, c.right, c.bottom); if (g.w2 !== slot.recipe.w || g.h2 !== slot.recipe.h) return true; }
    return false;
  }
  async function presetCall(path, body) {
    let resp;
    try { resp = await api.fetchApi("/aporepainter/presets" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined); }
    catch (e) { throw new Error("Presets are not reachable. Restart ComfyUI after updating the node."); }
    let data = null; try { data = await resp.json(); } catch (e) { data = null; }
    if (!resp.ok || !data || data.error) throw new Error((data && data.error) || "Presets are not available. Restart ComfyUI after updating the node.");
    return data;
  }
  function saveSel() { try { node.properties = node.properties || {}; node.properties.aporepainter_presetsel = { ...S.presetSel }; } catch (e) { /* cosmetic */ } }
  function applyPreset(tool, i) {
    const st = S.presets[tool], slot = st && st.slots[i]; if (!slot) return;
    let first = null;
    for (const k of Object.keys(slot.values)) { if (first === null) first = k; setVal(k, slot.values[k]); }
    if (tool === "crop") {
      if (slot.recipe && S.W) {
        const v = exactSizeValues(S.W, S.H, slot.recipe.w, slot.recipe.h, slot.recipe.anchor);
        for (const k of Object.keys(v)) setVal("crop_" + k, clampInt(v[k], -SIDE_MAX, SIDE_MAX));
        setVal("crop_mode", "manual"); if (S.exactForm) S.exactForm.set(slot.recipe.w, slot.recipe.h, slot.recipe.anchor);
      } else if (slot.recipe) say("Load a picture first: this preset sets an exact size.", "warn");
    }
    S.presetSel[tool] = i; saveSel(); refreshAll(); onParamChanged(first || "crop_mode");
  }
  function resetTool(tool) {
    const st = S.presets[tool]; if (!st) return;
    for (const k of PKEYS[tool]) if (k in st.defaults) setVal(k, st.defaults[k]);
    if (tool === "crop") { for (const k of ["left", "top", "right", "bottom"]) setVal("crop_" + k, 0); }
    S.presetSel[tool] = null; saveSel(); refreshAll(); onParamChanged(PKEYS[tool][0]);
  }
  function buildPresets() {
    const tool = S.tool, wrap = h("div", { class: "apo-sec" });
    const mod = h("span", { class: "apo-mod" });
    wrap.appendChild(h("h4", null, "Presets", mod));
    const list = h("div"), msg = h("div", { class: "apo-note" }), tools = h("div", { class: "apo-btnrow" }), imp = h("div", { class: "apo-btnrow" });
    wrap.append(list, tools, imp, msg);
    const note = (t, bad) => { msg.textContent = t || ""; msg.classList.toggle("warn", !!bad); };
    const run = async (path, body, okText) => {
      try { S.presets[tool] = await presetCall(path, body); if (okText) note(okText.replace("%f", S.presets[tool].file || "")); render(); refreshAll(); }
      catch (e) { note(e.message, true); }
    };
    const rename = (def) => window.prompt("Name for this preset (up to 40 characters):", def);
    function render() {
      const st = S.presets[tool]; list.textContent = ""; tools.textContent = ""; imp.textContent = "";
      if (!st) { list.appendChild(h("div", { class: "apo-note", text: "Loading presets..." })); return; }
      st.slots.forEach((slot, i) => {
        const main = h("button", { class: "apo-btn main" + (slot ? "" : " empty") + (S.presetSel[tool] === i && slot ? " sel" : ""), type: "button",
          title: slot ? "Apply \"" + slot.name + "\" (" + (slot.source === "starter" ? "starter" : "yours") + ")" : "Empty slot: set up the tool, then press Save", disabled: !slot,
          text: (i + 1) + "  " + (slot ? slot.name : "(empty)"), onclick: () => applyPreset(tool, i) });
        const save = h("button", { class: "apo-btn small", type: "button", text: "Save", title: "Save the current settings into slot " + (i + 1), onclick: () => {
          const name = rename(slot ? slot.name : "Preset " + (i + 1)); if (name === null) return;
          let recipe = null;
          if (tool === "crop" && S.W && val("crop_mode") === "manual") {
            const c = cropVals(), g = geometry(S.W, S.H, c.left, c.top, c.right, c.bottom);
            if (c.left || c.top || c.right || c.bottom) recipe = { w: g.w2, h: g.h2, anchor: S.exactForm ? S.exactForm.anchor() : "c" };
          }
          S.presetSel[tool] = i; saveSel();
          run("/save", { tool, slot: i, name, values: curValues(tool), recipe }, "Saved \"" + name.trim() + "\" in slot " + (i + 1) + (recipe ? " (with the size " + recipe.w + " × " + recipe.h + ")." : "."));
        } });
        const clr = h("button", { class: "apo-btn small", type: "button", text: "✕", title: "Empty this slot", disabled: !slot, onclick: () => {
          if (!window.confirm("Empty slot " + (i + 1) + " (\"" + slot.name + "\")?\n\nRestore starters brings the shipped presets back.")) return;
          if (S.presetSel[tool] === i) { S.presetSel[tool] = null; saveSel(); }
          run("/clear", { tool, slot: i }, "Slot " + (i + 1) + " emptied.");
        } });
        list.appendChild(h("div", { class: "apo-prow" }, main, save, clr));
      });
      tools.append(
        mkBtn("Reset to defaults", "Put this tool's settings back to the node defaults", () => { resetTool(tool); note("Settings reset to the defaults."); }),
        mkBtn("Restore starters", "Bring back the five starter presets (replaces your slots for this tool)", () => {
          if (!window.confirm("RESTORE THE STARTER PRESETS?\n\nThis replaces all five slots of this tool.\nTip: Export set first to keep your own.")) return;
          S.presetSel[tool] = null; saveSel(); run("/restore", { tool }, "Starter presets restored.");
        }),
        mkBtn("Export set…", "Save all five slots as a named set file in user_presets/exported_sets", () => {
          const name = window.prompt("Name for this set (letters, numbers, spaces, - and _):", ""); if (name === null) return;
          run("/export", { tool, name }, "Exported as %f in the node's user_presets/exported_sets folder.");
        }));
      const sel = h("select", { class: "apo-in", title: "Sets saved in user_presets/exported_sets" });
      for (const n of st.sets) sel.appendChild(h("option", { value: n, text: n }));
      if (!st.sets.length) sel.appendChild(h("option", { value: "", text: "(no saved sets yet)" }));
      const ib = mkBtn("Import set", "Replace the five slots with this set", () => {
        if (!sel.value) return;
        if (!window.confirm("IMPORT THE SET \"" + sel.value + "\"?\n\nThis replaces all five slots of this tool.\nTip: Export your current slots first to keep them.")) return;
        S.presetSel[tool] = null; saveSel(); run("/import", { tool, name: sel.value }, "Imported \"" + sel.value + "\".");
      });
      ib.disabled = !st.sets.length; imp.append(sel, ib);
    }
    S.refreshers.presets = () => {
      const st = S.presets[tool], i = S.presetSel[tool], slot = st && i != null ? st.slots[i] : null;
      mod.textContent = slot && slotModified(tool, slot) ? "● modified" : "";
      mod.title = mod.textContent ? "The settings differ from preset " + (i + 1) + " \"" + slot.name + "\". Save to keep the changes." : "";
      if (!slot && i != null) { S.presetSel[tool] = null; saveSel(); }
      list.querySelectorAll(".main").forEach((b, n) => b.classList.toggle("sel", !!slot && n === i));
    };
    render();
    presetCall("?tool=" + encodeURIComponent(tool)).then((d) => { S.presets[tool] = d; render(); refreshAll(); }).catch((e) => note(e.message, true));
    return wrap;
  }

  function buildPanel() {
    side.textContent = ""; S.refreshers = {};
    if (S.tool === "background") buildBackgroundPanel(); else if (S.tool === "erase") buildErasePanel(); else buildCropPanel();
    side.appendChild(sec("Output", ctl("invert_mask")));
    const info = h("div", { class: "apo-note", style: "white-space:pre-wrap;user-select:text" });
    S.refreshers.info = () => { info.textContent = S.info ? S.info.split(" | ").join("\n") : ""; };
    side.appendChild(sec("Last result", info));
    side.appendChild(buildPresets());
    refreshAll();
  }

  function setTool(id, quiet) {
    if (!TOOLS.some((t) => t.id === id)) id = "background";
    const changed = S.tool !== id; S.tool = id;
    for (const t of TOOLS) tabBtns[t.id].classList.toggle("on", t.id === id);
    if (!quiet) setVal("tool", id);
    if (changed || !side.firstChild) { S.result = null; S.resultMeta = null; S.info = ""; buildPanel(); if (!S.userView) fit(); schedulePreview(0); }
    draw();
  }

  // ---- hiding the native widgets (they stay in the node and keep their values)
  const hiddenStore = new Map();
  const realType = (w) => (hiddenStore.has(w) ? hiddenStore.get(w).type : w.type);   // hidden widgets report "converted-widget"
  function hideNative(on) {
    const targets = MANAGED.map(widget).concat([widget("image")], (node.widgets || []).filter((x) => x.type === "button" || (x.name === "upload" && hiddenStore.has(x))));
    for (const w of targets) {
      if (!w) continue;
      try {
        if (on && !hiddenStore.has(w)) {
          hiddenStore.set(w, { type: w.type, computeSize: w.computeSize, hidden: w.hidden, draw: w.draw, ownCS: Object.prototype.hasOwnProperty.call(w, "computeSize"),
            computeLayoutSize: w.computeLayoutSize, ownCL: Object.prototype.hasOwnProperty.call(w, "computeLayoutSize") });
          w.hidden = true; w.type = "converted-widget"; w.computeSize = () => [0, -4];
          w.draw = function () {};
        } else if (!on && hiddenStore.has(w)) {
          const o = hiddenStore.get(w); hiddenStore.delete(w);
          w.type = o.type; w.hidden = o.hidden; if (o.ownCS) w.computeSize = o.computeSize; else delete w.computeSize;
          if (o.ownCL) w.computeLayoutSize = o.computeLayoutSize; else delete w.computeLayoutSize;
          if (o.draw) w.draw = o.draw; else delete w.draw;
        }
      } catch (e) { /* a widget that refuses to hide just stays visible */ }
    }
    try { node.setSize([node.size[0], node.size[1]]); (node.graph || app.graph).setDirtyCanvas(true, true); } catch (e) { /* ok */ }
  }
  function toggleNative() {
    S.nativeShown = !S.nativeShown;
    if (S.nativeShown) S.sizeBeforeNative = [node.size[0], node.size[1]];
    hideNative(!S.nativeShown);
    if (!S.nativeShown && S.sizeBeforeNative) { try { node.setSize([...S.sizeBeforeNative]); } catch (e) { /* ok */ } S.sizeBeforeNative = null; } btnNative.classList.toggle("on", S.nativeShown); }

  // ---- the image picker in the panel (the real `image` widget stays hidden and holds the value)
  let selKey = "";
  function refreshImageSelect() {
    const w = widget("image"), vals = (w && Array.isArray(w.options && w.options.values)) ? w.options.values : [];
    const isLinked = linked(), cur = w ? String(w.value || "") : "";
    const key = [isLinked, cur, vals.join("|")].join("#");
    if (key === selKey) return; selKey = key;
    imgSel.textContent = "";
    if (isLinked) { imgSel.appendChild(h("option", { value: "", text: "Connected input (image_in)" })); imgSel.disabled = true; btnUp.disabled = true; return; }
    imgSel.disabled = false; btnUp.disabled = false;
    const list = vals.slice(); if (cur && !list.includes(cur)) list.unshift(cur);
    if (!list.length) imgSel.appendChild(h("option", { value: "", text: "(no images yet - press Upload)" }));
    for (const v of list) imgSel.appendChild(h("option", { value: String(v), text: String(v) }));
    imgSel.value = cur;
  }
  imgSel.onchange = () => { if (imgSel.value) { setVal("image", imgSel.value); S.fileStamp = Date.now(); S.imgKey = ""; loadSource(); } };
  fileIn.onchange = () => { const f = fileIn.files && fileIn.files[0]; fileIn.value = ""; if (f) uploadFile(f); };

  // ---- drag and drop / upload
  async function uploadFile(file) {
    try {
      const fd = new FormData(); fd.append("image", file, file.name); fd.append("type", "input"); fd.append("overwrite", "true");
      const resp = await api.fetchApi("/upload/image", { method: "POST", body: fd });
      if (!resp.ok) { say("Upload failed (" + resp.status + ")", "err"); return; }
      const j = await resp.json();
      const name = (j.subfolder ? j.subfolder + "/" : "") + j.name;
      const w = widget("image");
      if (w) {
        const vals = w.options && w.options.values; if (Array.isArray(vals) && !vals.includes(name)) vals.push(name);
        S.fileStamp = Date.now(); w.value = name; try { w.callback && w.callback(name); } catch (e) { /* ok */ }
      }
      S.imgKey = ""; loadSource(); say("Loaded " + name, "");
    } catch (e) { say("Upload failed: " + e.message, "err"); }
  }
  const isFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files");
  root.addEventListener("dragover", (e) => { if (!isFiles(e)) return; e.preventDefault(); e.stopPropagation(); dropBox.style.display = "flex"; });
  root.addEventListener("dragleave", (e) => { if (!root.contains(e.relatedTarget)) dropBox.style.display = "none"; });
  root.addEventListener("drop", (e) => {
    dropBox.style.display = "none"; if (!isFiles(e)) return;
    e.preventDefault(); e.stopPropagation();
    const f = Array.from(e.dataTransfer.files).find((x) => /^image\//.test(x.type) || /\.(png|jpe?g|webp|bmp|tiff?|gif)$/i.test(x.name));
    if (f) uploadFile(f); else say("That is not an image file.", "warn");
  });

  // ---- keep the panel in step with the real widgets (workflow load, undo, paste, other nodes)
  function snapshot() {
    return JSON.stringify([MANAGED.map((n) => { const w = widget(n); return w ? w.value : null; }), val("image"), linked(), S.sockId]);
  }
  const poll = setInterval(() => {
    if (S.destroyed || !root.isConnected) { if (S.destroyed) clearInterval(poll); return; }
    refreshImageSelect();
    const snap = snapshot(); if (snap === S.lastSnapshot) return;
    const prev = S.lastSnapshot; S.lastSnapshot = snap;
    const t = val("tool"); if (t && t !== S.tool) { setTool(t, true); } else { refreshAll(); }
    loadSource(); draw();
    if (prev) schedulePreview(150);
  }, 300);

  // ---- run results: socket image id
  const oldExec = node.onExecuted;
  node.onExecuted = function (message) {
    const r = oldExec ? oldExec.apply(this, arguments) : undefined;
    try {
      const m = message && message.aporepainter && message.aporepainter[0];
      if (m && m.src_id && linked()) {
        S.sockId = m.src_id; node.properties = node.properties || {}; node.properties.aporepainter_src = m.src_id;
        S.imgKey = ""; loadSource();
      }
    } catch (e) { /* ok */ }
    return r;
  };
  const oldRemoved = node.onRemoved;
  node.onRemoved = function () { S.destroyed = true; clearInterval(poll); return oldRemoved ? oldRemoved.apply(this, arguments) : undefined; };

  // ---- core image preview under the widgets: we show the image ourselves, so keep the core one off (best effort)
  const odb = node.onDrawBackground;
  node.onDrawBackground = function () {
    const keep = this.imgs; this.imgs = null;
    try { return odb ? odb.apply(this, arguments) : undefined; } finally { this.imgs = keep; }
  };

  // ---- the DOM widget (appended LAST so no saved widget position moves)
  const MIN_H = 400;
  let curH = MIN_H;
  const dw = node.addDOMWidget("apo_editor", "apo_editor", root, {
    serialize: false, hideOnZoom: false, getMinHeight: () => MIN_H,
  });
  dw.serialize = true;                       // same idiom as the banner: keeps saved positions aligned
  dw.serializeValue = () => undefined;       // ... but nothing is sent to the prompt
  // The layout minimum is FIXED (never derived from the current height) - otherwise every resize raises the minimum and the node grows forever.
  dw.computeLayoutSize = () => ({ minHeight: MIN_H, minWidth: 600 });
  dw.computeSize = function (width) { return [width || 0, MIN_H]; };
  // The editor takes ALL the height the node has below the banner (no dead space) and follows the node when it is resized.
  function fillHeight() {
    try {
      const y = Number.isFinite(dw.y) ? dw.y : 0;
      const want = Math.max(MIN_H, Math.round(node.size[1] - y - 22));
      if (want !== curH) { curH = want; root.style.height = curH + "px"; draw(); }
    } catch (e) { /* cosmetic */ }
  }
  const oldResize = node.onResize;
  node.onResize = function () { const r = oldResize ? oldResize.apply(this, arguments) : undefined; fillHeight(); return r; };
  setInterval(() => { if (!S.destroyed) fillHeight(); }, 400);

  let lastStage = null;
  new ResizeObserver(() => {
    const sz = size();
    if (!S.userView) fit();
    else if (lastStage && lastStage.w > 0 && lastStage.h > 0 && sz.w > 0 && sz.h > 0) {
      // zoomed/panned by the user: keep the same image point in the middle and scale with the panel
      const k = Math.min(sz.w / lastStage.w, sz.h / lastStage.h), v = S.view;
      const ix = (lastStage.w / 2 - v.ox) / v.scale, iy = (lastStage.h / 2 - v.oy) / v.scale, ns = v.scale * k;
      S.view = { scale: ns, ox: sz.w / 2 - ix * ns, oy: sz.h / 2 - iy * ns };
    }
    lastStage = { w: sz.w, h: sz.h };
    draw();
  }).observe(stage);

  hideNative(true);
  S.lastSnapshot = snapshot();
  setTool(val("tool") || "background", true);
  loadSource();
  try { if (node.size[0] < 880 || node.size[1] < 700) node.setSize([Math.max(node.size[0], 880), Math.max(node.size[1], 700)]); fillHeight(); } catch (e) { /* ok */ }
  refreshImageSelect();
  btnNative.classList.toggle("on", false);
  root.__apoState = S;                       // read-only handle for tests
  return { root, state: S, setTool, refresh: refreshAll };
}
