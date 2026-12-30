"""Local calendar launcher. No desktop overlay or screen monitoring."""
import threading
import sys
import os
import time
import socket
import traceback
import datetime as dt

from planner_core import load_config, build_plan, compress_carry, hm
from engine import Engine
from server import start_server, PORT as UI_PORT

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "FocusPlanner")
os.makedirs(APP_DIR, exist_ok=True)
URL = "http://127.0.0.1:%d/" % UI_PORT

def log_error(text):
    try:
        with open(os.path.join(APP_DIR, "error.log"), "a", encoding="utf-8") as fh:
            fh.write("%s\n%s\n\n" % (dt.datetime.now().isoformat(timespec="seconds"), text))
    except OSError:
        pass


# ---------------------------------------------------------------- Windows ---
def run_window(lock, stop):
    import webview
    webview.settings["ALLOW_DOWNLOADS"] = True  # user-initiated project exports

    # Let Windows group the shortcut and the native window by the executable path.
    window = webview.create_window("Focus Planner", URL, width=1250, height=800,
                                   min_size=(365, 500), background_color="#FBF7EF")

    def listen():
        while not stop.is_set():
            try:
                conn, _ = lock.accept()
                with conn:
                    conn.settimeout(1)
                    msg = conn.recv(16)
                if msg == b"quit":
                    stop.set()
                elif msg == b"show" and window:
                    window.restore()
                    window.show()
            except (TimeoutError, ConnectionError):
                continue
            except OSError:
                return
        if window:
            window.destroy()

    webview.start(listen, gui="edgechromium", private_mode=False,
                  storage_path=os.path.join(APP_DIR, "WebView2"),
                  icon=os.path.join(os.path.dirname(__file__), "packaging", "focusplanner.ico"))


# ------------------------------------------------- one copy at a time ---
PORT = 48721


def single_instance():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", PORT))
        s.listen(5)
        s.setblocking(False)
        return s
    except OSError:
        s.close()
        return None


def tell_running_app(msg):
    try:
        c = socket.create_connection(("127.0.0.1", PORT), timeout=2)
        c.sendall(msg)
        c.close()
        return True
    except OSError:
        return False


# --------------------------------------------------------------------- CLI ---
def cli_plan(text, now=0):
    cfg = load_config(os.path.join(APP_DIR, "config.json"))
    r = build_plan(text, cfg, now)
    for line in r.get("read", []):
        print("READ:", line)
    for t in r["tasks"]:
        print("%-9s - %-9s %-7s %s" % (hm(t["start"]), hm(t["end"]), t["kind"], t["title"]))
    for n in r["notes"]:
        print("NOTE:", n)
    if r["carry"]:
        print("CARRY OVER:", compress_carry(r["carry"]))



def main():
    args = sys.argv[1:]
    if "--plan" in args:
        i = args.index("--plan")
        text = args[i + 1] if i + 1 < len(args) else ""
        now = 0
        if "--now" in args:
            hh, mm = args[args.index("--now") + 1].split(":")
            now = int(hh) * 60 + int(mm)
        cli_plan(text, now)
        return
    restart = "--restart" in args
    lock = single_instance()
    if lock is None:
        if not restart:
            tell_running_app(b"show")     # already running: just bring up the planner screen
            return
        tell_running_app(b"quit")
        for _ in range(25):
            time.sleep(0.3)
            lock = single_instance()
            if lock:
                break
        if lock is None:
            return
    stop = threading.Event()
    engine = Engine(APP_DIR)
    server = start_server(engine, on_quit=stop.set)
    lock.settimeout(0.5)
    try:
        if "--no-ui" in args:
            stop.wait()
        else:
            run_window(lock, stop)
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        lock.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error(traceback.format_exc())
        raise

