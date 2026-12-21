"""Local web server for the Focus Planner screen. Listens on 127.0.0.1 only.

Safety: every request must carry the right Host header (blocks DNS rebinding) and every change
must come with the header X-FP: 1 (a web page on another site cannot send that without permission).
"""
import os
import json
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

PORT = 48722
UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml", ".ico": "image/x-icon"}


def make_handler(engine, on_quit=None, port=PORT, extra=None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "FocusPlanner"

        def log_message(self, *a):
            pass

        # ---- helpers
        def _host_ok(self):
            return (self.headers.get("Host") or "") in ("127.0.0.1:%d" % port, "localhost:%d" % port)

        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        # ---- GET
        def do_GET(self):
            if not self._host_ok():
                return self._send(403, {"error": "bad host"})
            path, _, query = self.path.partition("?")
            if path == "/api/state":
                from urllib.parse import parse_qs
                return self._send(200, engine.snapshot((parse_qs(query).get("date") or [None])[0]))
            if path == "/api/week":
                from urllib.parse import parse_qs
                return self._send(200, engine.week((parse_qs(query).get("start") or [None])[0]))
            if path == "/api/life":
                from urllib.parse import parse_qs
                return self._send(200, engine.life.full((parse_qs(query).get("month") or [None])[0]))
            if path in ("/", "/index.html"):
                path = "/index.html"
            name = path.lstrip("/")
            full = os.path.normpath(os.path.join(UI_DIR, name))
            if not full.startswith(UI_DIR + os.sep) or not os.path.isfile(full):
                return self._send(404, {"error": "not found"})
            with open(full, "rb") as f:
                data = f.read()
            self._send(200, data, TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

        # ---- POST
        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-FP") != "1":
                return self._send(403, {"error": "forbidden"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            except (ValueError, OSError):
                return self._send(400, {"error": "bad json"})
            try:
                res = self.route(self.path.split("?")[0], body)
            except Exception as exc:     # never crash the server on a bad request
                import traceback
                try:
                    from engine import save_json  # noqa: F401
                    with open(os.path.join(engine.dir, "error.log"), "a", encoding="utf-8") as fh:
                        fh.write(traceback.format_exc() + "\n")
                except OSError:
                    pass
                return self._send(500, {"ok": False, "error": "Something went wrong: %s" % exc})
            if res is None:
                return self._send(404, {"error": "unknown action"})
            out = res if isinstance(res, dict) else {"ok": bool(res)}
            if self.path.startswith(("/api/habit/", "/api/book/", "/api/budget/")):
                out["full"] = engine.life.full(body.get("month"))      # fresh lists for the screen that made the change
            out["state"] = engine.snapshot(body.get("view") or body.get("date"))
            self._send(200, out)

        def route(self, path, b):
            e = engine
            if path == "/api/preview":
                return dict(e.preview(str(b.get("text", "")), date=b.get("date")), ok=True)
            if path == "/api/plan":
                return e.set_plan(str(b.get("text", "")), date=b.get("date"))
            if path == "/api/toggle":
                return e.toggle()
            if path == "/api/pause":
                return e.pause()
            if path == "/api/resume":
                return e.unpause() if e.paused else e.begin()
            if path == "/api/erase":
                return e.erase_day(b.get("date"))
            if path == "/api/fresh":
                e.start_fresh()
                return True
            if path == "/api/task/move":
                return e.move_task(str(b.get("id")), float(b.get("start")), date=b.get("date"))
            if path == "/api/task/resize":
                return e.resize_task(str(b.get("id")), float(b.get("end")), date=b.get("date"))
            if path == "/api/task/add":
                return e.add_task(str(b.get("title", "")), float(b.get("start", 0)), float(b.get("minutes", 30)),
                                  str(b.get("kind", "work")), date=b.get("date"))
            if path == "/api/task/update":
                return e.update_task(str(b.get("id")), b.get("title"), b.get("kind"), date=b.get("date"))
            if path == "/api/task/delete":
                return e.delete_task(str(b.get("id")), date=b.get("date"))
            if path == "/api/task/send":
                return e.send_task(str(b.get("id")), str(b.get("to")), b.get("date"), b.get("start"))
            if path == "/api/carryover":
                return e.carry_over(b.get("date"), b.get("to"))
            if path == "/api/extend":
                return e.extend(int(b.get("minutes", 5)))
            if path == "/api/skip":
                return e.skip()
            if path == "/api/unfinished":
                return e.unfinished()
            if path == "/api/allow":
                e.allow(int(b.get("minutes", 30)))
                return True
            if path == "/api/carry/forget":
                e.forget_carry()
                return True
            L = e.life
            if path == "/api/prefs":
                return L.set_theme(b.get("theme"))
            if path == "/api/habit/add":
                return L.habit_add(b.get("name"), b.get("days"))
            if path == "/api/habit/update":
                return L.habit_update(str(b.get("id")), b.get("name"), b.get("days"))
            if path == "/api/habit/archive":
                return L.habit_archive(str(b.get("id")), bool(b.get("archived", True)))
            if path == "/api/habit/check":
                return L.habit_check(str(b.get("id")), bool(b.get("done")))
            if path == "/api/book/add":
                return L.book_add(b.get("title"), b.get("kind", "pages"), b.get("total"), b.get("progress", 0), b.get("status", "reading"))
            if path == "/api/book/update":
                return L.book_update(str(b.get("id")), b.get("title"), b.get("kind"), b.get("total"), b.get("status"),
                                     b.get("progress"), set_total="total" in b)
            if path == "/api/book/progress":
                return L.book_progress(str(b.get("id")), b.get("progress"), b.get("delta"))
            if path == "/api/book/delete":
                return L.book_delete(str(b.get("id")))
            if path == "/api/budget/add":
                return L.budget_add(b.get("date"), b.get("type"), b.get("amount"), b.get("category"), b.get("note", ""), b.get("cents"))
            if path == "/api/budget/update":
                return L.budget_update(str(b.get("id")), b.get("date"), b.get("type"), b.get("amount"), b.get("category"),
                                       b.get("note", ""), b.get("cents"))
            if path == "/api/budget/delete":
                return L.budget_delete(str(b.get("id")))
            if extra and path in extra:                  # only the isolated test launcher adds routes here
                return extra[path](b)
            if path == "/api/quit" and on_quit:
                threading.Timer(0.3, on_quit).start()
                return True
            return None

    return Handler


def start_server(engine, on_quit=None, port=PORT, extra=None):
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine, on_quit, port, extra))
    srv.daemon_threads = True
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv
