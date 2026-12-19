"""Proven board server.  Run:  .venv/bin/python proven/server.py   then open http://localhost:8787"""
import json, sys, threading, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, loop  # noqa: E402

PORT = 8787
VIDEO = next((p for p in [core.DATA / "recording.mp4", *sorted(core.DATA.glob("*small*.mp4")), *sorted(core.DATA.glob("*.mp4"))] if p.exists()), None)
SALES = core.DATA / "sales.csv"
RUNNING = threading.Lock()
loop.reset()
if (loop.OUT / "last_state.json").exists():  # show the last finished run after a restart
    try:
        loop.STATE.update(json.loads((loop.OUT / "last_state.json").read_text()))
        for t in core.TILES:  # labels from the current code
            loop.STATE["tiles"].setdefault(t["id"], {}).update(label=t["label"], sub=t["sub"])
    except Exception:
        pass


def grade_field():
    f = loop.OUT / "field_report.json"
    if not f.exists() or not loop.STATE.get("key"):
        return
    rep = json.loads(f.read_text())
    g = core.grade(rep.get("months", {}), loop.STATE["key"])
    loop.STATE["field"].update(
        status="green" if g["ok"] else ("amber" if rep.get("months") else "red"), at=rep.get("at"),
        months=rep.get("months", {}), ticks=g["ticks"],
        msg="Bob's file: every month matches" if g["ok"] else
        (core.shape(rep.get("months", {}), loop.STATE["key"]) if rep.get("months") else (rep.get("error") or "")[-200:]))


def go(cached: bool):
    if not RUNNING.acquire(blocking=False):
        return
    try:
        (loop.OUT / "field_report.json").unlink(missing_ok=True)
        loop.run(VIDEO, SALES, use_cached_skill=cached)
        (loop.OUT / "last_state.json").write_text(json.dumps(loop.STATE))
    except Exception as e:
        traceback.print_exc()
        loop.log(f"run stopped: {str(e)[:200]}")
        loop.STATE["phase"] = "error"
        loop.save()
    finally:
        RUNNING.release()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body: bytes, ctype="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/state"):
            with loop.LOCK:
                grade_field()
                body = json.dumps(loop.STATE).encode()
            self._send(body)
        elif self.path.split("?")[0] in ("/deck", "/deck/"):
            self._send((core.ROOT / "deck.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path.startswith("/static/"):
            f = (core.ROOT / "static" / self.path[len("/static/"):].split("?")[0]).resolve()
            if not str(f).startswith(str((core.ROOT / "static").resolve())) or not f.is_file():
                self.send_response(404); self.end_headers(); return
            types = {".woff2": "font/woff2", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml"}
            self._send(f.read_bytes(), types.get(f.suffix, "application/octet-stream"))
        else:
            self._send((core.ROOT / "board.html").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path.startswith("/go"):
            threading.Thread(target=go, args=("cached" in self.path,), daemon=True).start()
            self._send(b'{"ok":true}')
        else:
            self.send_response(404); self.end_headers()


if __name__ == "__main__":
    print(f"Proven board on http://localhost:{PORT}  (video: {VIDEO}, sales: {SALES}, writer: {core.writer_label()})")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
