// ApoRepainter: loader stub. It fetches the editor script from the server on EVERY page load with a fresh
// ?v= stamp, so a stale browser cache can never keep an old editor alive. If anything fails, the node
// simply keeps its normal ComfyUI widgets (the banner is separate and is not affected).
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const STAMP = Date.now();          // one stamp per page load: all nodes share one editor module
let editorModule = null;
let loading = null;

function load() {
  if (!loading) {
    loading = import(api.apiURL("/aporepainter/widget.js?v=" + STAMP))
      .then((m) => { editorModule = m; return m; })
      .catch((e) => { console.warn("[ApoRepainter] editor not loaded, normal widgets stay:", e); return null; });
  }
  return loading;
}

function attachTo(node) {
  try {
    if (editorModule) editorModule.attach(node, { app, api });
  } catch (e) {
    console.warn("[ApoRepainter] editor skipped for this node:", e);
  }
}

app.registerExtension({
  name: "ApoRepainter.Editor",
  async init() { await load(); },                       // ready before nodes are created
  async nodeCreated(node) {
    if (node.comfyClass !== "ApoRepainter") return;
    if (editorModule) { attachTo(node); return; }       // normal case: no waiting, no flicker
    await load();
    attachTo(node);
  },
});
