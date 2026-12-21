"""Focus Planner for Windows (Python 3, standard library only).

* The planner screen (timeline, drag to move tasks, pause / start) runs in a browser window
  that this program serves from your own computer (http://127.0.0.1:48722).
* A small always-on-top timer sits in a screen corner: current task, time left, pause / start.
* The watcher looks at the window in front of you while a study, work or revise task is running:
  YouTube study music is fine, other YouTube gets a 10-minute break and is then closed,
  social and time-wasting sites are flagged.

Run:   pythonw focus_planner.py       (or use the installer from the GitHub Releases page)
Test the text reader without the screen:   python focus_planner.py --plan "math 1-4 ... 6-1 pm ..."
Options: --restart (close an old copy first)   --fresh (also erase saved data)   --no-ui (do not open the screen)
"""
import sys
import os
import time
import socket
import shutil
import subprocess
import traceback
import datetime as dt

from planner_core import load_config, build_plan, compress_carry, hm
from engine import Engine
from server import start_server, PORT as UI_PORT

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "FocusPlanner")
os.makedirs(APP_DIR, exist_ok=True)
URL = "http://127.0.0.1:%d/" % UI_PORT

BG, FG, DIM = "#1b1f2b", "#f2f4f8", "#9aa3b5"
KIND_COLOR = {"study": "#4c6bff", "work": "#9b6bff", "revise": "#2fb7a3", "gym": "#ff9f43",
              "life": "#6bcf7f", "break": "#6bcf7f", "free": "#6bcf7f"}
KIND_LABEL = {"study": "STUDY", "work": "WORK", "revise": "REVISE", "gym": "GYM",
              "life": "LIFE", "break": "BREAK", "free": "FREE"}


def log_error(text):
    try:
        with open(os.path.join(APP_DIR, "error.log"), "a", encoding="utf-8") as fh:
            fh.write("%s\n%s\n\n" % (dt.datetime.now().isoformat(timespec="seconds"), text))
    except OSError:
        pass


# ---------------------------------------------------------------- Windows ---
class WinIO:
    """The only place that touches Windows: which window is in front, and closing a tab."""

    def foreground(self):
        if sys.platform != "win32":
            return "", ""
        try:
            import ctypes
            from ctypes import wintypes
            u, k = ctypes.windll.user32, ctypes.windll.kernel32
            hwnd = u.GetForegroundWindow()
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            exe = ""
            h = k.OpenProcess(0x1000, False, pid.value)
            if h:
                size = wintypes.DWORD(260)
                b = ctypes.create_unicode_buffer(260)
                if k.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(size)):
                    exe = os.path.basename(b.value).lower()
                k.CloseHandle(h)
            return buf.value, exe
        except Exception:
            return "", ""

    def close_tab(self):
        """Ctrl+W on the window in front (closes the current browser tab)."""
        if sys.platform != "win32":
            return
        import ctypes
        u = ctypes.windll.user32
        u.keybd_event(0x11, 0, 0, 0)
        u.keybd_event(0x57, 0, 0, 0)
        u.keybd_event(0x57, 0, 2, 0)
        u.keybd_event(0x11, 0, 2, 0)


def beep():
    try:
        import winsound
        winsound.Beep(880, 200)
        winsound.Beep(1175, 250)
    except Exception:
        pass


def open_ui():
    """Open the planner screen as its own app-style window (Edge or Chrome), else the default browser."""
    cands = []
    for var in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            cands.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
            cands.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    for name in ("msedge", "chrome"):
        p = shutil.which(name)
        if p:
            cands.append(p)
    for exe in cands:
        if os.path.isfile(exe):
            try:
                subprocess.Popen([exe, "--app=" + URL, "--window-size=1400,900"])
                return True
            except OSError:
                continue
    try:
        import webbrowser
        return webbrowser.open(URL)
    except Exception:
        return False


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


# ------------------------------------------------------------ corner timer ---
class Corner:
    W, H = 300, 112

    def __init__(self, engine, lock=None):
        import tkinter as tk
        self.tk = tk
        self.e = engine
        self.lock = lock
        self.server = None
        r = self.root = tk.Tk()
        r.title("Focus Planner")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        try:
            r.attributes("-alpha", 0.95)
        except Exception:
            pass
        self.cv = tk.Canvas(r, width=self.W, height=self.H, bg=BG, highlightthickness=0)
        self.cv.pack()
        sw = r.winfo_screenwidth()
        x, y = engine.state.get("pos", [sw - self.W - 14, 14])
        r.geometry("%dx%d+%d+%d" % (self.W, self.H, x, y))
        cv = self.cv
        self.bar = cv.create_rectangle(0, 0, 8, self.H, fill="#4c6bff", width=0)
        self.t_kind = cv.create_text(24, 14, anchor="w", fill=DIM, font=("Segoe UI", 8, "bold"), text="")
        self.t_title = cv.create_text(24, 33, anchor="w", fill=FG, font=("Segoe UI", 11, "bold"), text="Starting...")
        self.t_time = cv.create_text(24, 66, anchor="w", fill=FG, font=("Consolas", 26, "bold"), text="--:--")
        self.t_next = cv.create_text(24, 97, anchor="w", fill=DIM, font=("Segoe UI", 8, "bold"), text="")
        self.t_status = cv.create_text(self.W - 12, 78, anchor="e", fill="#ffcf5c", font=("Segoe UI", 9, "bold"), text="")
        self.prog_bg = cv.create_rectangle(8, self.H - 4, self.W, self.H, fill="#2a3042", width=0)
        self.prog = cv.create_rectangle(8, self.H - 4, 8, self.H, fill="#4c6bff", width=0)
        self.ring = cv.create_rectangle(1, 1, self.W - 1, self.H - 1, outline="", width=3)
        # pause / start button (top right)
        bx0, by0, bx1, by1 = self.W - 50, 8, self.W - 12, 40
        self.btn_bg = cv.create_rectangle(bx0, by0, bx1, by1, fill="#2a3042", outline="", tags=("btn",))
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        self.ico_pause = [cv.create_rectangle(cx - 7, cy - 8, cx - 2, cy + 8, fill=FG, width=0, tags=("btn",)),
                          cv.create_rectangle(cx + 2, cy - 8, cx + 7, cy + 8, fill=FG, width=0, tags=("btn",))]
        self.ico_play = cv.create_polygon(cx - 5, cy - 9, cx - 5, cy + 9, cx + 9, cy, fill=FG, width=0, tags=("btn",), state="hidden")
        cv.tag_bind("btn", "<Button-1>", self._btn_click)
        cv.tag_bind("btn", "<Enter>", lambda e: cv.config(cursor="hand2"))
        cv.tag_bind("btn", "<Leave>", lambda e: cv.config(cursor=""))
        cv.bind("<ButtonPress-1>", self._drag_start)
        cv.bind("<B1-Motion>", self._drag_move)
        cv.bind("<ButtonRelease-1>", self._drag_end)
        cv.bind("<Button-3>", self._menu)
        cv.bind("<Double-Button-1>", lambda e: open_ui())
        r.report_callback_exception = self._on_error
        self._btn_down = False
        r.after(500, self.tick)
        r.after(3000, self.watch)
        r.after(700, lambda: (not getattr(engine, "no_ui", False)) and open_ui())

    # ----- plumbing
    def _on_error(self, exc, val, tb):
        log_error("".join(traceback.format_exception(exc, val, tb)))
        try:
            self.toast("Focus Planner hit a problem (saved in error.log):\n%s" % val, "#c0392b", 8)
        except Exception:
            pass

    def _btn_click(self, e):
        self._btn_down = True            # stops the click from also starting a window drag
        if not self.e.tasks():
            open_ui()
        else:
            self.e.toggle()

    def _drag_start(self, e):
        self._dx, self._dy = e.x, e.y
        self._moved = False

    def _drag_move(self, e):
        if self._btn_down:
            return
        self._moved = True
        self.root.geometry("+%d+%d" % (self.root.winfo_x() + e.x - self._dx, self.root.winfo_y() + e.y - self._dy))

    def _drag_end(self, e):
        if self._btn_down:
            self._btn_down = False
            return
        if self._moved:
            self.e.state["pos"] = [self.root.winfo_x(), self.root.winfo_y()]
            self.e.save()

    def _menu(self, e):
        tk, en = self.tk, self.e
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="Open planner screen", command=open_ui)
        m.add_separator()
        label = "Start" if not en.running else ("Resume" if en.paused else "Pause")
        m.add_command(label=label, command=lambda: en.toggle() if en.tasks() else open_ui())
        m.add_command(label="+5 minutes on this task", command=lambda: en.extend(5))
        m.add_command(label="Skip to next task", command=en.skip)
        m.add_command(label="Didn't finish this chapter (carry over)", command=en.unfinished)
        m.add_command(label="YouTube is study-related: allow 30 min", command=lambda: en.allow(30))
        m.add_separator()
        m.add_command(label="Erase today's plan", command=self.erase_confirm)
        m.add_command(label="Quit Focus Planner", command=self.quit)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def erase_confirm(self):
        try:
            from tkinter import messagebox
            ok = messagebox.askyesno("Focus Planner", "Erase today's plan and stop the timer?\nYour left-over chapters list stays.", parent=self.root)
        except Exception:
            ok = True
        if ok:
            self.e.erase_today()

    def quit(self):
        try:
            self.e.save()
            if self.server:
                self.server.shutdown()
        finally:
            self.root.destroy()

    # ----- timer (twice a second)
    def tick(self):
        try:
            self.poll_ipc()
            self.e.tick()
            for n in self.e.drain():
                if n.get("beep"):
                    beep()
                self.toast(n["text"], n["color"], n["secs"],
                           button=("It is study-related: allow 30 min", lambda: self.e.allow(30)) if n.get("action") == "allow30" else None)
            self.draw()
        finally:
            self.root.after(500, self.tick)

    def watch(self):
        try:
            self.e.monitor_step()
        finally:
            self.root.after(3000, self.watch)

    def poll_ipc(self):
        if not self.lock:
            return
        try:
            conn, _ = self.lock.accept()
        except (BlockingIOError, OSError):
            return
        try:
            conn.settimeout(0.2)
            msg = conn.recv(16)
        except OSError:
            msg = b""
        finally:
            conn.close()
        if msg.startswith(b"quit"):
            self.quit()
        elif msg.startswith(b"show"):
            open_ui()

    @staticmethod
    def _fmt(secs):
        secs = max(0, int(secs))
        h, r = divmod(secs, 3600)
        m, s = divmod(r, 60)
        return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)

    @staticmethod
    def _short(s, n=30):
        return s if len(s) <= n else s[:n - 1] + "…"

    def draw(self):
        s = self.e.snapshot()
        cv = self.cv
        showplay = (not s["running"]) or s["paused"]
        for i in self.ico_pause:
            cv.itemconfigure(i, state="hidden" if showplay else "normal")
        cv.itemconfigure(self.ico_play, state="normal" if showplay else "hidden")
        cv.itemconfigure(self.t_status, text=s["status"])
        ring = {"break": "#ff9f43", "flag": "#d64545"}.get(s["ring"], "")
        if s["paused"]:
            ring = "#ffcf5c"
        cv.itemconfigure(self.ring, outline=ring)
        cv.coords(self.prog, 8, self.H - 4, 8, self.H)
        if not s["hasPlan"]:
            self._set("#4a5368", "NO PLAN YET", "Open the planner screen", "--:--", "press the button, or double-click")
            return
        if not s["running"]:
            first = s["tasks"][0] if s["tasks"] else None
            self._set("#4a5368", "READY", "Plan ready", "--:--", "first: %s at %s" % (self._short(first["title"], 18), hm(first["start"])) if first else "")
            return
        cur = s["current"]
        if cur:
            t = next((x for x in s["tasks"] if x["id"] == cur["id"]), None)
            col = KIND_COLOR.get(t["kind"], "#4c6bff")
            frac = 1 - cur["left"] / float(cur["total"])
            cv.itemconfigure(self.prog, fill=col)
            cv.coords(self.prog, 8, self.H - 4, 8 + (self.W - 8) * frac, self.H)
            kind = ("PAUSED  " if s["paused"] else "") + "%s  %s - %s" % (KIND_LABEL.get(t["kind"], ""), hm(t["start"]), hm(t["end"]))
            nxt = "next: " + self._short(s["next"]["title"], 38) if s["next"] else "end of day"
            self._set("#ffcf5c" if s["paused"] else col, kind, self._short(t["title"], 24), self._fmt(cur["left"]), nxt)
        elif s["next"]:
            self._set("#ff9f43", "PAUSED" if s["paused"] else "NEXT", self._short(s["next"]["title"], 24),
                      "in " + self._fmt(s["next"]["in"]), "starts at " + hm(s["next"]["start"]))
        else:
            self._set("#6bcf7f", "DONE", "Day plan complete", "Well done", "")

    def _set(self, col, kind, title, clock, nxt):
        cv = self.cv
        cv.itemconfigure(self.bar, fill=col)
        cv.itemconfigure(self.t_kind, text=kind)
        cv.itemconfigure(self.t_title, text=title)
        cv.itemconfigure(self.t_time, text=clock)
        cv.itemconfigure(self.t_next, text=nxt)

    # ----- small pop-ups (never block the timer)
    def toast(self, msg, color="#444b5e", secs=8, button=None):
        tk = self.tk
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        f = tk.Frame(w, bg=color, padx=12, pady=8)
        f.pack()
        tk.Label(f, text=msg, bg=color, fg="white", font=("Segoe UI", 10, "bold"), wraplength=320, justify="left").pack(anchor="w")
        if button:
            tk.Button(f, text=button[0], command=lambda: (button[1](), w.destroy()), bg="#ffffff", fg="#222",
                      relief="flat", padx=8).pack(anchor="e", pady=(6, 0))
        w.update_idletasks()
        sw = self.root.winfo_screenwidth()
        y = self.root.winfo_y() + self.H + 8
        w.geometry("+%d+%d" % (max(0, sw - w.winfo_width() - 14), y))
        w.after(int(secs * 1000), lambda: w.winfo_exists() and w.destroy())


# -------------------------------------------------------------------- main ---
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
    fresh = "--fresh" in args
    restart = fresh or "--restart" in args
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
    engine = Engine(APP_DIR, WinIO())
    engine.no_ui = "--no-ui" in args
    if fresh:
        engine.start_fresh()
    corner = Corner(engine, lock)
    try:
        corner.server = start_server(engine, on_quit=lambda: corner.root.after(0, corner.quit))
    except OSError as exc:
        log_error("Could not start the planner screen on port %d: %s" % (UI_PORT, exc))
        corner.toast("Could not open the planner screen (port %d is busy).\nClose other copies of Focus Planner and try again." % UI_PORT, "#c0392b", 12)
    corner.root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error(traceback.format_exc())
        raise
