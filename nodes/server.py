"""ApoRepainter - aiohttp routes (thin wrappers around core/preview.py). Registered only inside ComfyUI.

POST /aporepainter/preview   JSON {src, state, display_max} -> PNG + X-Apo-* headers (or JSON {error})
POST /aporepainter/detect    JSON {src} -> {bg, rgb, confidence}
GET  /aporepainter/presets?tool=...   the five preset slots of a tool
POST /aporepainter/presets/<save|clear|restore|export|import>   JSON {tool, ...} -> the refreshed slots
GET  /aporepainter/widget.js the editor script, never cached (the loader adds ?v=<time>)
Every response is no-cache. Heavy work runs in an executor so ComfyUI's event loop is not blocked.
"""
import asyncio
import os

from ..core import preview, presets

NO_CACHE = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"}
_WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
_registered = False


def register(dirs_func):
    """Add the routes to ComfyUI's server. Safe to call twice; silently skipped outside ComfyUI."""
    global _registered
    if _registered:
        return True
    try:
        from aiohttp import web
        from server import PromptServer
        routes = PromptServer.instance.routes
    except Exception:
        return False

    def jerr(msg, status=400):
        return web.json_response({"error": msg}, status=status, headers=NO_CACHE)

    async def _read(request):
        if request.content_length is not None and request.content_length > preview.MAX_BODY_BYTES:
            raise preview.PreviewError("Request too large.", 413)
        return preview.parse_body(await request.read())

    @routes.post("/aporepainter/preview")
    async def aporepainter_preview(request):
        try:
            payload = await _read(request)
            loop = asyncio.get_running_loop()
            png, headers = await loop.run_in_executor(None, preview.render_preview, payload, dirs_func())
        except preview.PreviewError as e:
            return jerr(e.message, e.status)
        except Exception as e:
            return jerr("Preview failed: %s" % e, 500)
        h = dict(NO_CACHE)
        h.update(headers)
        h["Access-Control-Expose-Headers"] = "X-Apo-Size, X-Apo-Scale, X-Apo-Info, X-Apo-Meta"
        return web.Response(body=png, content_type="image/png", headers=h)

    @routes.post("/aporepainter/detect")
    async def aporepainter_detect(request):
        try:
            payload = await _read(request)
            loop = asyncio.get_running_loop()
            out = await loop.run_in_executor(None, preview.detect_background, payload, dirs_func())
        except preview.PreviewError as e:
            return jerr(e.message, e.status)
        except Exception as e:
            return jerr("Detect failed: %s" % e, 500)
        return web.json_response(out, headers=NO_CACHE)

    def _presets(action, payload):
        try:
            return web.json_response(presets.handle(action, payload), headers=NO_CACHE)
        except presets.PresetError as e:
            return jerr(e.message, e.status)
        except OSError as e:
            return jerr("Could not write the presets folder: %s" % e, 500)
        except Exception as e:
            return jerr("Presets failed: %s" % e, 500)

    @routes.get("/aporepainter/presets")
    async def aporepainter_presets_get(request):
        return _presets("state", {"tool": request.query.get("tool")})

    @routes.post("/aporepainter/presets/{action}")
    async def aporepainter_presets_post(request):
        action = request.match_info.get("action")
        if action not in ("save", "clear", "restore", "export", "import"):
            return jerr("Unknown action.", 404)
        try:
            payload = await _read(request)
        except preview.PreviewError as e:
            return jerr(e.message, e.status)
        return _presets(action, payload)

    @routes.get("/aporepainter/widget.js")
    async def aporepainter_widget(request):
        path = os.path.join(_WEB, "aporepainter_editor.js")
        try:
            with open(path, "rb") as f:
                body = f.read()
        except OSError:
            return jerr("Editor script not found.", 404)
        return web.Response(body=body, content_type="application/javascript", headers=NO_CACHE)

    _registered = True
    return True
