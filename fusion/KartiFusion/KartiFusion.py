"""KartiFusion: a local HTTP bridge between the Karti design agent and Autodesk Fusion.

Listens on 127.0.0.1 only. Every request must carry the token stored in ~/.karti/fusion-bridge.json
(created on first start, readable only by this user). Fusion's API is single-threaded, so each request is
queued and executed on Fusion's main thread via a custom event; the HTTP thread waits for the result.

Endpoints (POST JSON, header "X-Karti-Token"):
  /ping                      -> Fusion version, active document
  /documents                 -> open documents
  /parameters                -> user parameters of the active design
  /set_parameters  {"values": {"name": "12 mm", ...}}
  /export          {"dir": "/abs/path", "formats": ["step","3mf","stl","f3d"], "name": "base"}
  /screenshot      {"path": "/abs/file.png", "width": 1600, "height": 1000, "view": "iso"|"current"}
  /run             {"code": "python using app/design/root; set `result` to return JSON"}
"""
import io
import json
import os
import queue
import secrets
import threading
import traceback
import uuid
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import adsk.core
import adsk.fusion

EVENT_ID = "KartiFusionEvent"
CONFIG = Path.home() / ".karti" / "fusion-bridge.json"
DEFAULT_PORT = 47821
TIMEOUT_S = 300

app = adsk.core.Application.get()
_handlers = []
_jobs: "queue.Queue[dict]" = queue.Queue()
_results: dict = {}
_server = None
_event = None


# ---------- config ----------
def _load_config() -> dict:
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    cfg = {}
    if CONFIG.exists():
        try:
            cfg = json.loads(CONFIG.read_text())
        except Exception:
            cfg = {}
    cfg.setdefault("port", DEFAULT_PORT)
    cfg.setdefault("token", secrets.token_urlsafe(32))
    CONFIG.write_text(json.dumps(cfg, indent=2))
    os.chmod(CONFIG, 0o600)
    return cfg


# ---------- work done on Fusion's main thread ----------
def _design() -> adsk.fusion.Design:
    d = adsk.fusion.Design.cast(app.activeProduct)
    if not d:
        raise RuntimeError("No active Fusion design. Open a design document first.")
    return d


def _ping(_):
    doc = app.activeDocument
    return {"fusion_version": app.version, "active_document": doc.name if doc else None, "user": app.currentUser.displayName if app.currentUser else None}


def _documents(_):
    return [{"name": d.name, "active": d == app.activeDocument, "saved": d.isSaved, "modified": d.isModified} for d in app.documents]


def _parameters(_):
    d = _design()
    um = d.unitsManager
    return {
        "default_length_units": um.defaultLengthUnits,
        "parameters": [
            {"name": p.name, "expression": p.expression, "unit": p.unit, "value": um.formatValue(p.value, p.unit) if p.unit else p.value, "comment": p.comment}
            for p in d.userParameters
        ],
    }


def _set_parameters(body):
    d = _design()
    changed, missing = {}, []
    for name, expr in (body.get("values") or {}).items():
        p = d.userParameters.itemByName(name)
        if not p:
            missing.append(name)
            continue
        old = p.expression
        p.expression = str(expr)
        changed[name] = {"from": old, "to": p.expression}
    return {"changed": changed, "missing": missing}


def _export(body):
    d = _design()
    out = Path(body["dir"]).expanduser()
    if not out.is_absolute():
        raise ValueError("dir must be an absolute path")
    out.mkdir(parents=True, exist_ok=True)
    base = body.get("name") or (app.activeDocument.name if app.activeDocument else "design")
    base = "".join(c if c.isalnum() or c in "-_ ." else "_" for c in base).strip()
    em, root = d.exportManager, d.rootComponent
    written = {}
    for fmt in body.get("formats") or ["step", "3mf"]:
        f = fmt.lower()
        if f == "step":
            opts = em.createSTEPExportOptions(str(out / f"{base}.step"), root)
        elif f == "3mf":
            opts = em.createC3MFExportOptions(root, str(out / f"{base}.3mf"))
        elif f == "stl":
            opts = em.createSTLExportOptions(root, str(out / f"{base}.stl"))
        elif f == "f3d":
            opts = em.createFusionArchiveExportOptions(str(out / f"{base}.f3d"), root)
        else:
            raise ValueError(f"unknown format: {fmt}")
        if not em.execute(opts):
            raise RuntimeError(f"export {fmt} failed")
        written[f] = str(next(out.glob(f"{base}.{f}"), out / f"{base}.{f}"))
    return {"written": written}


def _screenshot(body):
    path = Path(body["path"]).expanduser()
    if not path.is_absolute():
        raise ValueError("path must be absolute")
    path.parent.mkdir(parents=True, exist_ok=True)
    vp = app.activeViewport
    if body.get("view", "iso") == "iso":
        cam = vp.camera
        cam.viewOrientation = adsk.core.ViewOrientations.IsoTopRightViewOrientation
        cam.isFitView = True
        vp.camera = cam
    ok = vp.saveAsImageFile(str(path), int(body.get("width", 1600)), int(body.get("height", 1000)))
    if not ok:
        raise RuntimeError("screenshot failed")
    return {"path": str(path)}


def _run(body):
    d = adsk.fusion.Design.cast(app.activeProduct)
    env = {"adsk": adsk, "app": app, "ui": app.userInterface, "design": d, "root": d.rootComponent if d else None, "result": None}
    buf = io.StringIO()
    with redirect_stdout(buf):
        exec(compile(body["code"], "<karti-agent>", "exec"), env)
    res = env.get("result")
    try:
        json.dumps(res)
    except TypeError:
        res = repr(res)
    return {"result": res, "stdout": buf.getvalue()[-20000:]}


ROUTES = {"/ping": _ping, "/documents": _documents, "/parameters": _parameters, "/set_parameters": _set_parameters,
          "/export": _export, "/screenshot": _screenshot, "/run": _run}


class _MainThreadHandler(adsk.core.CustomEventHandler):
    def notify(self, args):
        while True:
            try:
                job = _jobs.get_nowait()
            except queue.Empty:
                return
            try:
                job["result"] = {"ok": True, "data": ROUTES[job["route"]](job["body"])}
            except Exception as e:
                job["result"] = {"ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-4000:]}
            job["done"].set()


# ---------- HTTP side (background thread) ----------
def _make_handler(token: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep Fusion's console quiet
            pass

        def _reply(self, code, payload):
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if not secrets.compare_digest(self.headers.get("X-Karti-Token", ""), token):
                return self._reply(401, {"ok": False, "error": "bad token"})
            if self.path not in ROUTES:
                return self._reply(404, {"ok": False, "error": f"unknown route {self.path}"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._reply(400, {"ok": False, "error": "invalid JSON"})
            job = {"id": str(uuid.uuid4()), "route": self.path, "body": body, "done": threading.Event()}
            _jobs.put(job)
            app.fireCustomEvent(EVENT_ID, job["id"])
            if not job["done"].wait(TIMEOUT_S):
                return self._reply(504, {"ok": False, "error": "Fusion did not respond in time (busy or a dialog is open?)"})
            res = job["result"]
            self._reply(200 if res["ok"] else 500, res)

    return Handler


def run(context):
    global _server, _event
    try:
        cfg = _load_config()
        _event = app.registerCustomEvent(EVENT_ID)
        h = _MainThreadHandler()
        _event.add(h)
        _handlers.append(h)
        _server = ThreadingHTTPServer(("127.0.0.1", int(cfg["port"])), _make_handler(cfg["token"]))
        threading.Thread(target=_server.serve_forever, daemon=True, name="KartiFusion").start()
        app.log(f"KartiFusion listening on 127.0.0.1:{cfg['port']}")
    except Exception:
        app.userInterface.messageBox("KartiFusion failed to start:\n" + traceback.format_exc())


def stop(context):
    global _server, _event
    try:
        if _server:
            _server.shutdown()
            _server.server_close()
            _server = None
        if _event:
            for h in _handlers:
                _event.remove(h)
            _handlers.clear()
            app.unregisterCustomEvent(EVENT_ID)
            _event = None
    except Exception:
        pass
