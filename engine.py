"""Focus Planner engine: everything except the screen.

Holds today's plan, the pause/start state, the drag-to-move rules and the screen watcher.
No tkinter and no Windows calls in here (those are passed in as `io`), so it can be tested anywhere.
All public methods are safe to call from several threads.
"""
import os
import json
import time
import uuid
import threading
import contextlib
import datetime as dt

from planner_core import (load_config, build_plan, compress_carry, hm, classify,
                          pace_line, ceil5, ENFORCED, split_days, parse_hhmm)
from life import Life

DAY_END = 24 * 60
SNAP = 5


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def snap5(m):
    return int(round(m / float(SNAP))) * SNAP


class PastDay(Exception):
    pass


def dated(fn):
    """Lets a method work on any day: pass date="YYYY-MM-DD" (default today). Past days refuse changes."""
    def wrapper(self, *a, date=None, **k):
        with self.lock:
            try:
                with self._view(date):
                    return fn(self, *a, **k)
            except PastDay:
                return {"ok": False, "error": "A day that is over cannot be changed."}
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


def new_log():
    return {"flag_seconds": {}, "yt_nonmusic_seconds": 0, "yt_music_seconds": 0, "yt_closed": 0, "events": []}


class Engine:
    def __init__(self, app_dir, io, clock=time.time):
        self.dir = app_dir
        os.makedirs(app_dir, exist_ok=True)
        self.io = io
        self.clock = clock
        self.lock = threading.RLock()
        self.config_file = os.path.join(app_dir, "config.json")
        self.state_file = os.path.join(app_dir, "state.json")
        self.cfg = load_config(self.config_file)
        self.state = load_json(self.state_file, {})
        self.life = Life(app_dir, self._dt)     # habits, reading, budget, garden (life.json, separate from state.json)
        self.state.setdefault("carry", [])
        self.state.setdefault("done", {})
        self.state.setdefault("plans", {})      # every day except the one in self.plan: past and future
        self._day = self.today()
        self._viewing = False
        self._view_nm = None
        self._vdate = self._day
        self._home = None
        saved = self.state.pop("plan", None)
        if saved and saved.get("date") and saved["date"] != self._day:
            self.state["plans"].setdefault(saved["date"], saved)
            saved = None
        self.plan = saved or self.state["plans"].pop(self._day, None)
        for pl in list(self.state["plans"].values()) + ([self.plan] if self.plan else []):
            for t in pl.get("tasks", []):
                t.setdefault("id", uuid.uuid4().hex[:6])
        cutoff = (self._dt().date() - dt.timedelta(days=90)).isoformat()
        for d in [d for d in self.state["plans"] if d < cutoff]:
            del self.state["plans"][d]
        self.running = False        # the timer and the watcher stay off until a plan is started
        self._tick_nm = None        # minute-of-day seen at the previous running tick (measures focused time)
        self.paused = False
        self.paused_min = None
        self.last_key = None
        self.summary_done = False
        self.outbox = []            # pop-ups waiting for the screen layer
        self.alerts = []            # recent things the watcher did, newest last
        self.status = ""
        self.ring = ""
        # watcher state
        self.yt_break_end = None
        self.yt_used = set()
        self.yt_pending_close = False
        self.yt_close_at = None
        self.allow_until = 0
        self.flag_since = {}
        self.last_flag = {}
        self.music_notice = 0
        self.last_poll = self.clock()
        self.log = load_json(self._log_path(), new_log())
        for k, v in new_log().items():
            self.log.setdefault(k, v)
        self._credit_plan(self.plan, self._day, self.now_min())    # a block that ended while the app was closed
        if self.plan and self.plan.pop("queued", False):
            self.running = True         # you planned this day ahead: it starts by itself
            self.notify("Today's plan is ready: %d task(s). First: %s." % (
                len([t for t in self.tasks() if t["kind"] != "free"]),
                next((t["title"] for t in self.tasks() if t["kind"] != "free"), "")), "#3d4fd6", 12)

    # ------------------------------------------------------------ helpers ---
    def _dt(self):
        return dt.datetime.fromtimestamp(self.clock())

    def today(self):
        return self._dt().date().isoformat()

    def now_min(self):
        n = self._dt()
        return n.hour * 60 + n.minute + n.second / 60.0

    def eff_now(self):
        """The clock the plan runs on: frozen while paused. A future day has not started; a past day is over."""
        if self._view_nm is not None:
            return self._view_nm
        return self.paused_min if (self.paused and self.paused_min is not None) else self.now_min()

    def _log_path(self):
        return os.path.join(self.dir, "log-%s.json" % self._day)

    def tasks(self):
        return (self.plan or {}).get("tasks", [])

    def save(self):
        with self.lock:
            if self._viewing:
                today_plan = self._home
                if self.plan and self.plan.get("tasks"):
                    self.state["plans"][self._vdate] = self.plan
            else:
                today_plan = self.plan
            self.state["plan"] = today_plan
            save_json(self.state_file, self.state)
            save_json(self._log_path(), self.log)

    def event(self, text):
        line = "%s %s" % (self._dt().strftime("%H:%M"), text)
        self.log["events"].append(line)
        self.alerts.append({"t": self.clock(), "text": text, "time": self._dt().strftime("%I:%M %p").lstrip("0")})
        del self.alerts[:-40]

    def notify(self, text, color="#444b5e", secs=8, action=None, beep=False):
        self.outbox.append({"text": text, "color": color, "secs": secs, "action": action, "beep": beep})

    def drain(self):
        with self.lock:
            out, self.outbox = self.outbox, []
            return out

    def current(self, nm=None):
        nm = self.eff_now() if nm is None else nm
        for i, t in enumerate(self.tasks()):
            if t["start"] <= nm < t["end"]:
                return i, t
        return None, None

    def find(self, tid):
        for t in self.tasks():
            if t["id"] == tid:
                return t
        return None

    # ------------------------------------------------------------- days ---
    def _date(self, s):
        try:
            return dt.date.fromisoformat(s) if s else self._dt().date()
        except (TypeError, ValueError):
            return self._dt().date()

    def _day_start(self):
        try:
            return parse_hhmm(self.cfg.get("day_start", "06:00"))
        except (ValueError, AttributeError):
            return 360

    @contextlib.contextmanager
    def _view(self, date):
        """Make self.plan the plan of `date` for a while. Today's plan is left alone (it is self.plan)."""
        d = self._date(date).isoformat()
        today = self.today()
        with self.lock:
            if d == today:
                yield
                return
            if d < today:
                raise PastDay()
            saved = (self.plan, self._view_nm, self._vdate, self._viewing, self._home)
            self._home = self.plan if not self._viewing else self._home
            self.plan = self.state["plans"].get(d)
            self._view_nm, self._vdate, self._viewing = 0, d, True
            try:
                yield
            finally:
                if self.plan and self.plan.get("tasks"):
                    self.state["plans"][d] = self.plan
                else:
                    self.state["plans"].pop(d, None)
                self.plan, self._view_nm, self._vdate, self._viewing, self._home = saved

    def _new_plan(self, raw=""):
        return {"date": self._vdate, "raw": raw, "tasks": [], "carry": []}

    def _check_day(self):
        """Midnight (or waking from sleep on a new day): close yesterday, open today."""
        with self.lock:
            d = self.today()
            if d == self._day or self._viewing:
                return
            old = self._day
            self._credit_plan(self.plan, old, DAY_END)
            if self.plan and self.running and not self.summary_done:
                self.day_summary(silent=True)
            if self.plan:
                self.state["plans"][old] = self.plan
            save_json(self._log_path(), self.log)
            self._day = d
            self.plan = self.state["plans"].pop(d, None)
            self.log = load_json(self._log_path(), new_log())
            for k, v in new_log().items():
                self.log.setdefault(k, v)
            self._reset_run()
            self.running = False
            self.alerts = []
            queued = bool(self.plan and self.plan.pop("queued", False))
            if self.plan and queued:
                self.running = True
                self.notify("New day. Your plan is ready: %d task(s)." % len(
                    [t for t in self.tasks() if t["kind"] != "free"]), "#3d4fd6", 12, beep=True)
            else:
                self.notify("New day. What is the plan for today?", "#3d4fd6", 12, beep=True)
            self.save()

    # ------------------------------------------------------- plan commands ---
    def _segments(self, text, date):
        """Text -> [(date, text)], using day words in the text. Also returns notes."""
        base = self._date(date)
        today = self._dt().date()
        if base < today:
            return [], ["That day is over. Pick today or a later day."]
        return split_days(text, base, today)

    def _build_for(self, d, tx):
        today = self._dt().date()
        start = ceil5(self.now_min()) if d == today else self._day_start()
        r = build_plan(tx, self.cfg, start)
        for t in r["tasks"]:
            t["id"] = uuid.uuid4().hex[:6]
        return r

    def preview(self, text, date=None):
        with self.lock:
            segs, dnotes = self._segments(text, date)
            days, notes = [], list(dnotes)
            for d, tx in segs:
                r = self._build_for(d, tx)
                n_ch = sum(1 for t in r["tasks"] if t["kind"] == "study")
                days.append({"date": d.isoformat(), "tasks": r["tasks"], "notes": r["notes"], "read": r.get("read", []),
                             "carry": r["carry"], "pace": self._pace(d, n_ch)})
            base = self._date(date).isoformat()
            main = next((x for x in days if x["date"] == base), None)
            return {"hasBase": main is not None, "tasks": main["tasks"] if main else [],
                    "notes": notes + (main["notes"] if main else []), "read": main["read"] if main else [],
                    "carry": main["carry"] if main else [], "pace": main["pace"] if main else "",
                    "days": days, "base": base}

    def set_plan(self, text, date=None):
        """Build plan(s) from the text. Day words in the text ('tomorrow', 'friday', 'oct 20') choose the day;
        otherwise it is the day being viewed. Today's plan starts at once; other days wait for their morning."""
        with self.lock:
            segs, notes = self._segments(text, date)
            today = self._dt().date()
            made, empty = [], []
            for d, tx in segs:
                r = self._build_for(d, tx)
                notes += r["notes"]
                if not r["tasks"]:
                    empty.append(d)
                    continue
                carry = [list(x) for x in r["carry"]]
                if d == today:
                    self.plan = {"date": d.isoformat(), "raw": tx, "tasks": r["tasks"], "carry": carry}
                    self.state["carry"] = carry
                    self._reset_run()
                    self.running = True
                else:
                    self.state["plans"][d.isoformat()] = {"date": d.isoformat(), "raw": tx, "tasks": r["tasks"],
                                                          "carry": carry, "queued": True}
                made.append(d.isoformat())
            if not made:
                return {"ok": False, "error": "I could not find anything to schedule.", "notes": notes}
            for d in empty:
                notes.append("Nothing found to schedule on %s." % d.strftime("%a %b %d"))
            self.save()
            return {"ok": True, "notes": notes, "dates": made}

    def _reset_run(self):
        self.paused = False
        self.paused_min = None
        self.last_key = None
        self.summary_done = False
        self.yt_break_end = None
        self.yt_pending_close = False
        self.yt_close_at = None
        self.yt_used = set()
        self.flag_since.clear()

    def begin(self):
        """Start (or restart) the timer on the plan already made today."""
        with self.lock:
            if not self.tasks():
                return False
            if self.paused:
                self.unpause()
            self.running = True
            self.last_key = None
            self.last_poll = self.clock()
            return True

    def erase_day(self, date=None):
        with self.lock:
            d = self._date(date).isoformat()
            if d == self.today():
                self.erase_today()
                return {"ok": True}
            if d < self.today():
                return {"ok": False, "error": "A day that is over cannot be changed."}
            self.state["plans"].pop(d, None)
            self.save()
            return {"ok": True}

    def erase_today(self):
        with self.lock:
            self.plan = None
            self.running = False
            self.state["plan"] = None
            self._reset_run()
            self.status = ""
            self.ring = ""
            self.save()

    def start_fresh(self):
        with self.lock:
            self.erase_today()
            self.state["carry"] = []
            self.state["done"] = {}
            self.state["plans"] = {}
            for name in os.listdir(self.dir):
                if name == "state.json" or (name.startswith("log-") and name.endswith(".json")):
                    try:
                        os.remove(os.path.join(self.dir, name))
                    except OSError:
                        pass
            self.log = new_log()
            self.alerts = []
            self.save()

    def forget_carry(self):
        with self.lock:
            self.state["carry"] = []
            self.save()

    # --------------------------------------------------------- pause/start ---
    def pause(self):
        with self.lock:
            if not self.running or self.paused:
                return False
            self.paused = True
            self.paused_min = self.now_min()
            self.event("paused")
            return True

    def unpause(self):
        """Resume: everything from the current task onward slides later by the time you were away."""
        with self.lock:
            if not self.paused:
                return False
            nm_then = self.paused_min
            delta = max(0.0, round(self.now_min() - nm_then, 1))
            for t in self.tasks():
                if t["end"] <= nm_then:
                    continue
                if t["start"] <= nm_then:
                    t["end"] = round(t["end"] + delta, 3)
                else:
                    t["start"] = round(t["start"] + delta, 3)
                    t["end"] = round(t["end"] + delta, 3)
            self.paused = False
            self.paused_min = None
            self.last_poll = self.clock()
            self.event("resumed (plan moved %d min later)" % round(delta))
            self.save()
            return True

    def toggle(self):
        with self.lock:
            if not self.running:
                return self.begin()
            return self.unpause() if self.paused else self.pause()

    # ----------------------------------------------------- timeline editing ---
    def _renormalize(self, fixed):
        """Sort the real tasks, then put 'Free time' into every gap of 10+ minutes between them."""
        fixed = sorted(fixed, key=lambda x: (x["start"], x["end"]))
        out = []
        for i, t in enumerate(fixed):
            if out and t["start"] - out[-1]["end"] >= 10:
                out.append({"id": uuid.uuid4().hex[:6], "start": out[-1]["end"], "end": t["start"],
                            "title": "Free time", "kind": "free", "enforce": False, "subject": None,
                            "chapter": None, "unfinished": False})
            out.append(t)
        self.plan["tasks"] = out

    def _place(self, t, new_start, new_end=None):
        """Put task t at new_start (and optionally a new end). Tasks it lands on slide later."""
        nm = self.eff_now()
        others = [x for x in self.tasks() if x is not t and x["kind"] != "free"]
        dur = (new_end - new_start) if new_end is not None else (t["end"] - t["start"])
        # you cannot land inside something that has already started
        for x in others:
            if x["start"] <= nm < x["end"] and new_start < x["end"] and new_start + dur > x["start"]:
                new_start = x["end"]
        new_start = max(new_start, ceil5(nm) if t["start"] > nm else t["start"])
        t["start"], t["end"] = new_start, new_start + dur
        cursor = t["end"]
        rest = sorted([x for x in others if x["end"] > t["start"]], key=lambda x: x["start"])
        moved = []
        for x in rest:
            if x["start"] < cursor:
                shift = cursor - x["start"]
                if x["start"] <= nm:       # already running: cannot slide, so the new block goes after it
                    return False
                moved.append((x, shift))
                x_new = (x["start"] + shift, x["end"] + shift)
            else:
                x_new = (x["start"], x["end"])
            cursor = x_new[1]
            if cursor > DAY_END:
                return False
        for x, shift in moved:
            x["start"] += shift
            x["end"] += shift
        self._renormalize([x for x in self.tasks() if x["kind"] != "free"])
        return True

    @dated
    def move_task(self, tid, new_start):
        with self.lock:
            t = self.find(tid)
            if t and t["kind"] == "free":
                return {"ok": False, "error": "Free time fills the gaps by itself. Move the tasks around it."}
            if not t or t["start"] <= self.eff_now():
                return {"ok": False, "error": "A task that has started cannot be moved."}
            backup = json.dumps(self.plan)
            ns = snap5(new_start)
            ns = max(0, min(ns, DAY_END - (t["end"] - t["start"])))
            if not self._place(t, ns):
                self.plan = json.loads(backup)
                return {"ok": False, "error": "That does not fit before midnight."}
            self.save()
            return {"ok": True}

    @dated
    def resize_task(self, tid, new_end):
        with self.lock:
            t = self.find(tid)
            if t and t["kind"] == "free":
                return {"ok": False, "error": "Free time fills the gaps by itself. Move the tasks around it."}
            if not t or t["end"] <= self.eff_now():
                return {"ok": False, "error": "That task is already over."}
            backup = json.dumps(self.plan)
            ne = snap5(new_end)
            if ne - t["start"] < SNAP:
                ne = t["start"] + SNAP
            if not self._place(t, t["start"], ne):
                self.plan = json.loads(backup)
                return {"ok": False, "error": "That does not fit before midnight."}
            self.save()
            return {"ok": True}

    @dated
    def add_task(self, title, start, minutes, kind="work"):
        with self.lock:
            if self.plan is None:
                self.plan = self._new_plan()
                if self._viewing:
                    self.plan["queued"] = True
            title = (title or "").strip() or "New task"
            kind = kind if kind in ("study", "work", "revise", "gym", "life", "break", "free") else "work"
            minutes = max(SNAP, snap5(minutes))
            t = {"id": uuid.uuid4().hex[:6], "start": 0, "end": minutes, "title": title, "kind": kind,
                 "enforce": kind in ENFORCED, "subject": None, "chapter": None, "unfinished": False}
            backup = json.dumps(self.plan)
            self.plan["tasks"].append(t)
            ns = max(snap5(start), ceil5(self.eff_now()))
            ns = min(ns, DAY_END - minutes)
            if not self._place(t, ns):
                self.plan = json.loads(backup)
                return {"ok": False, "error": "That does not fit before midnight."}
            self.save()
            return {"ok": True, "id": t["id"]}

    @dated
    def update_task(self, tid, title=None, kind=None):
        with self.lock:
            t = self.find(tid)
            if not t:
                return {"ok": False, "error": "Task not found."}
            if title is not None and title.strip():
                t["title"] = title.strip()
            if kind in ("study", "work", "revise", "gym", "life", "break", "free"):
                t["kind"] = kind
                t["enforce"] = kind in ENFORCED
            self._renormalize([x for x in self.tasks() if x["kind"] != "free" or x is t])
            self.save()
            return {"ok": True}

    @dated
    def delete_task(self, tid):
        with self.lock:
            t = self.find(tid)
            if not t:
                return {"ok": False, "error": "Task not found."}
            self.plan["tasks"].remove(t)
            self._renormalize([x for x in self.tasks() if x["kind"] != "free"])
            self.save()
            return {"ok": True}

    def _first_slot(self, minutes):
        """First gap in the viewed day that fits `minutes` (never before now on today, never before day start)."""
        cursor = self._day_start()
        if self._view_nm is None:
            cursor = max(cursor, ceil5(self.eff_now()))
        for t in sorted([x for x in self.tasks() if x["kind"] != "free"], key=lambda x: x["start"]):
            if t["end"] <= cursor:
                continue
            if t["start"] - cursor >= minutes:
                break
            cursor = max(cursor, ceil5(t["end"]))
        return cursor

    def send_task(self, tid, to_date, from_date=None, start=None):
        """Move one task to another day (first free gap, or `start` minutes)."""
        with self.lock:
            src, dst = self._date(from_date).isoformat(), self._date(to_date).isoformat()
            today = self.today()
            if src < today or dst < today:
                return {"ok": False, "error": "A day that is over cannot be changed."}
            if src == dst:
                return {"ok": False, "error": "It is already on that day."}
            with self._view(src):
                t = self.find(tid)
                if not t or t["kind"] == "free":
                    return {"ok": False, "error": "Task not found."}
                if t["start"] <= self.eff_now():
                    return {"ok": False, "error": "A task that has started cannot be moved."}
                item = json.loads(json.dumps(t))
            minutes = item["end"] - item["start"]
            for k in ("ran", "focus_min", "orig_min", "credited"):
                item.pop(k, None)
            item["unfinished"] = False
            with self._view(dst):
                if self.plan is None:
                    self.plan = self._new_plan()
                    if self._viewing:
                        self.plan["queued"] = True
                backup = json.dumps(self.plan)
                item["start"], item["end"] = 0, minutes
                self.plan["tasks"].append(item)
                ns = snap5(start) if start is not None else self._first_slot(minutes)
                if not self._place(item, ns):
                    self.plan = json.loads(backup)
                    return {"ok": False, "error": "That day is full."}
                self.save()
            with self._view(src):
                t = self.find(tid)
                if t:
                    self.plan["tasks"].remove(t)
                self._renormalize([x for x in self.tasks() if x["kind"] != "free"])
                self.save()
            return {"ok": True}

    def carry_over(self, from_date=None, to_date=None):
        """Move the chapters / work blocks that have not started yet from one day to the next (default today -> tomorrow)."""
        with self.lock:
            src = self._date(from_date)
            dst = self._date(to_date) if to_date else src + dt.timedelta(days=1)
            with self._view(src.isoformat()):
                nm = self.eff_now()
                ids = [t["id"] for t in self.tasks() if t["kind"] in ENFORCED and t["start"] > nm]
            moved = 0
            for tid in ids:
                r = self.send_task(tid, dst.isoformat(), src.isoformat())
                if not r["ok"]:
                    break
                moved += 1
            return {"ok": True, "moved": moved, "left": len(ids) - moved,
                    "error": "" if moved == len(ids) else "Only %d of %d fit." % (moved, len(ids))}

    def extend(self, mins):
        with self.lock:
            i, t = self.current()
            if t is None:
                return False
            for j in range(i, len(self.tasks())):
                if j == i:
                    self.tasks()[j]["end"] += mins
                else:
                    self.tasks()[j]["start"] += mins
                    self.tasks()[j]["end"] += mins
            self.save()
            return True

    def skip(self):
        with self.lock:
            i, t = self.current()
            if t is None:
                return False
            n = int(self.eff_now())
            t["end"] = n
            if i + 1 < len(self.tasks()):
                self.tasks()[i + 1]["start"] = min(self.tasks()[i + 1]["start"], n)
            self.save()
            return True

    def unfinished(self):
        with self.lock:
            i, t = self.current()
            if t is None or t["kind"] != "study" or not t.get("subject"):
                self.notify("Only a chapter task can be carried over.", "#444b5e", 4)
                return False
            t["unfinished"] = True
            self.state["carry"].append([t["subject"], t["chapter"]])
            self.save()
            self.notify("%s moved to tomorrow's list." % t["title"], "#444b5e", 4)
            return True

    def allow(self, mins=30):
        with self.lock:
            self.allow_until = self.clock() + mins * 60
            self.yt_break_end = None
            self.yt_pending_close = False
            self.yt_close_at = None
            self.event("YouTube allowed for %d min" % mins)
            self.notify("YouTube allowed for %d minutes." % mins, "#444b5e", 4)

    # ------------------------------------------------------------- the tick ---
    def tick(self):
        """Call about twice a second: announces task changes and the end of the day."""
        with self.lock:
            self._check_day()
            if not self.running or self.paused:
                self._tick_nm = None
                return
            nm = self.eff_now()
            i, t = self.current(nm)
            ts = self.tasks()
            if t is not None:
                t["ran"] = True
                self._track_focus(t, nm)
            self._tick_nm = nm
            self._credit_plan(self.plan, self._day, nm)
            if t is None:
                if ts and all(x["end"] <= nm for x in ts) and not self.summary_done:
                    self.summary_done = True
                    self.day_summary()
                return
            key = (round(t["start"], 1), t["title"])
            if key != self.last_key:
                if self.last_key is not None:
                    self.notify("Now: %s (until %s)" % (t["title"], hm(t["end"])), "#3d4fd6", 6, beep=True)
                self.last_key = key

    # ------------------------------------------------------- garden credit ---
    def _track_focus(self, t, nm):
        """Add up the minutes a focus block was really running (timer on, not paused)."""
        if t["kind"] not in ENFORCED:
            return
        t.setdefault("orig_min", max(SNAP, round(t["end"] - t["start"], 1)))
        last = self._tick_nm
        if last is not None and 0 < nm - last <= 2:      # a longer gap means sleep or a closed app: not counted
            t["focus_min"] = round(t.get("focus_min", 0) + (nm - last), 3)

    def _credit_plan(self, plan, date, nm):
        """Give the garden one credit for each focus block that is over and was run for at least half its planned time.
        The ledger keeps one entry per block id, so calling this again (restart, refresh) never adds more."""
        try:
            for t in (plan or {}).get("tasks", []):
                if t.get("credited") or t["kind"] not in ENFORCED or t.get("unfinished") or t["end"] > nm:
                    continue
                orig = t.get("orig_min")
                if not orig or t.get("focus_min", 0) < 0.5 * orig:
                    continue
                self.life.credit_focus(date, t["id"])
                t["credited"] = True
        except Exception:               # the garden must never break the timer
            import traceback
            try:
                with open(os.path.join(self.dir, "error.log"), "a", encoding="utf-8") as fh:
                    fh.write(traceback.format_exc() + "\n")
            except OSError:
                pass

    def day_summary(self, silent=False):
        done, missed = [], []
        for t in self.tasks():
            if t["kind"] == "study" and t.get("subject") and not t.get("unfinished"):
                (done if t.get("ran") else missed).append((t["subject"], t["chapter"]))
        self.state["carry"] = [list(x) for x in dict.fromkeys(tuple(x) for x in self.state["carry"] + [list(m) for m in missed])]
        for k, n in done:
            lst = self.state["done"].setdefault(k, [])
            if n not in lst:
                lst.append(n)
        left = [tuple(x) for x in (self.plan or {}).get("carry", [])] + [tuple(x) for x in self.state["carry"]]
        self.state["carry"] = [list(x) for x in dict.fromkeys(left)]
        self.save()
        fs = self.log["flag_seconds"]
        wasted = ", ".join("%s %d min" % (k, round(v / 60)) for k, v in fs.items() if v >= 60) or "none"
        msg = ("Chapters finished today: %d\nStill to do: %s\nFlagged sites: %s\nYouTube not music: %d min, closed %d time(s)\n"
               "Study music: %d min" % (len(done), compress_carry(self.state["carry"]) or "nothing", wasted,
                                        round(self.log["yt_nonmusic_seconds"] / 60), self.log["yt_closed"],
                                        round(self.log["yt_music_seconds"] / 60)))
        self.event("day complete: %d chapter(s) finished" % len(done))
        if not silent:
            self.notify("Day summary\n" + msg, "#1b2430", 30)

    # ----------------------------------------------------------- the watcher ---
    def monitor_step(self):
        """Call every ~3 seconds: looks at the window in front and applies the focus rules."""
        with self.lock:
            self._check_day()
            now = self.clock()
            dtime = min(10, now - self.last_poll)
            self.last_poll = now
            if not self.running or self.paused:
                self.status = "Paused" if self.paused else ""
                self.ring = ""
                return
            i, t = self.current()
            title, exe = self.io.foreground()
            kind, label = classify(title, exe, self.cfg)
            enforce = bool(t and t.get("enforce"))
            self.status = ""

            if kind == "music":
                self.log["yt_music_seconds"] += dtime
                self.status = "Study music OK"
                if enforce and now - self.music_notice > 600:
                    self.music_notice = now
                    self.event("study music allowed")
                    self.notify("Study music detected. This page is allowed.", "#2a8a5a", 4)
            elif kind == "youtube":
                self.log["yt_nonmusic_seconds"] += dtime
                if enforce and now > self.allow_until:
                    self._youtube_rules(t, now)
                else:
                    self.status = "YouTube (not enforced now)"
            else:
                if self.yt_break_end and now > self.yt_break_end:
                    self.yt_pending_close = True
                    self.yt_break_end = None
                self.yt_close_at = None

            if kind == "distraction":
                self.log["flag_seconds"][label] = self.log["flag_seconds"].get(label, 0) + dtime
                if enforce:
                    self.status = "Flagged: %s" % label
                    first = self.flag_since.setdefault(label, now)
                    if now - first >= self.cfg["flag_after_seconds"] and \
                            now - self.last_flag.get(label, 0) >= self.cfg["reflag_every_minutes"] * 60:
                        self.last_flag[label] = now
                        self.event("flagged %s during %s" % (label, t["title"]))
                        left = int((t["end"] - self.eff_now()) * 60)
                        self.notify("%s is not in your plan.\nRight now: %s (%s left)" % (
                            label, t["title"], fmt_secs(left)), "#c0392b", 10, beep=True)
            else:
                self.flag_since.clear()
            self.ring = "break" if self.yt_break_end else ("flag" if self.status.startswith("Flagged") else "")
            if int(now) % 60 < 3:
                self.save()

    def _youtube_rules(self, t, now):
        mins = self.cfg["youtube_break_minutes"]
        tid = (self.plan["date"], round(t["start"], 1), t["title"])
        if self.yt_break_end and now < self.yt_break_end:
            self.status = "YouTube break %s" % fmt_secs(int(self.yt_break_end - now))
            return
        if self.yt_break_end and now >= self.yt_break_end:
            self.yt_break_end = None
            self._close_youtube("break over")
            return
        if tid not in self.yt_used and not self.yt_pending_close:
            self.yt_used.add(tid)
            self.yt_break_end = now + mins * 60
            self.event("YouTube break started (%d min)" % mins)
            end = self._dt() + dt.timedelta(minutes=mins)
            self.notify("This is not study music.\nTake a %d-minute break now. YouTube closes at %s, then back to: %s." % (
                mins, end.strftime("%I:%M %p").lstrip("0"), t["title"]), "#d35400", 14, action="allow30", beep=True)
            self.status = "YouTube break %s" % fmt_secs(mins * 60)
            return
        if self.yt_close_at is None:
            self.yt_close_at = now + 15
            self.notify("Back to work: YouTube closes in 15 seconds.\nRight now: %s" % t["title"], "#c0392b", 15,
                        action="allow30", beep=True)
        elif now >= self.yt_close_at:
            self._close_youtube("break already used")

    def _close_youtube(self, why):
        title, exe = self.io.foreground()
        kind, _ = classify(title, exe, self.cfg)
        if kind == "youtube":
            self.io.close_tab()
            self.log["yt_closed"] += 1
            self.event("closed YouTube tab (%s)" % why)
            self.notify("YouTube closed. Focus again.", "#1b2430", 5)
        self.yt_pending_close = False
        self.yt_close_at = None

    # ------------------------------------------------------------- snapshot ---
    def _pace(self, d, n_ch):
        """Pace sentence for day d. Counts the chapters planned on every day from today on (each chapter once)."""
        seen = set()
        plans = dict(self.state["plans"])
        if self.plan:
            plans[self._day] = self.plan
        for day, pl in plans.items():
            if day < self._day:
                continue
            for t in pl.get("tasks", []):
                if t["kind"] == "study" and t.get("subject"):
                    seen.add((t["subject"], t.get("chapter")))
        seen = {c for c in seen if c[1] not in self.state["done"].get(c[0], [])}
        today = self._dt().date()
        label = "Today" if d == today else ("Tomorrow" if d == today + dt.timedelta(days=1) else d.strftime("%a %b %d"))
        return pace_line(self.cfg, self.state["done"], today, n_ch, label, len(seen))

    def _overview(self):
        """One line per day that has a plan: used by the week strip."""
        out = {}
        plans = dict(self.state["plans"])
        if self.plan:
            plans[self._day] = self.plan
        for d, pl in plans.items():
            real = [t for t in pl.get("tasks", []) if t["kind"] != "free"]
            if not real:
                continue
            out[d] = {"n": len(real), "chapters": sum(1 for t in real if t["kind"] == "study"),
                      "first": min(t["start"] for t in real), "last": max(t["end"] for t in real)}
        return out

    def _review(self, d):
        """What happened on a finished day."""
        pl = self.state["plans"].get(d) or {}
        real = [t for t in pl.get("tasks", []) if t["kind"] != "free"]
        log = load_json(os.path.join(self.dir, "log-%s.json" % d), new_log())
        fs = log.get("flag_seconds", {})
        study = [t for t in real if t["kind"] == "study" and t.get("subject")]
        return {"planned": len(real), "ran": sum(1 for t in real if t.get("ran")),
                "chapters_done": sum(1 for t in study if t.get("ran") and not t.get("unfinished")),
                "chapters_missed": sum(1 for t in study if not t.get("ran") or t.get("unfinished")),
                "music_min": round(log.get("yt_music_seconds", 0) / 60), "yt_min": round(log.get("yt_nonmusic_seconds", 0) / 60),
                "yt_closed": log.get("yt_closed", 0),
                "flagged": {k: round(v / 60, 1) for k, v in fs.items() if v >= 20}}

    def week(self, start=None):
        """The seven days (Monday first) around `start`, read from the same plans the timeline edits."""
        with self.lock:
            self._check_day()
            base = self._date(start)
            monday = base - dt.timedelta(days=base.weekday())
            today = self._dt().date()
            plans = dict(self.state["plans"])
            if self.plan:
                plans[self._day] = self.plan
            nm = self.eff_now()
            days = []
            for i in range(7):
                d = monday + dt.timedelta(days=i)
                iso = d.isoformat()
                ts = sorted([t for t in (plans.get(iso) or {}).get("tasks", []) if t["kind"] != "free"], key=lambda t: t["start"])
                out = []
                for t in ts:
                    if d < today:
                        st = "done" if t.get("ran") or t["kind"] in ("break", "life", "gym") else "missed"
                    elif d == today:
                        st = "done" if t["end"] <= nm else ("now" if t["start"] <= nm < t["end"] else "later")
                    else:
                        st = "later"
                    out.append({"id": t["id"], "start": t["start"], "end": t["end"], "title": t["title"], "kind": t["kind"],
                                "focus": t["kind"] in ENFORCED, "state": st})
                days.append({"date": iso, "isToday": d == today, "isPast": d < today, "tasks": out,
                             "focusMin": int(sum(t["end"] - t["start"] for t in ts if t["kind"] in ENFORCED)),
                             "habits": self.life.day_habits(d)})
            return {"start": monday.isoformat(), "end": (monday + dt.timedelta(days=6)).isoformat(),
                    "today": today.isoformat(), "days": days}

    def snapshot(self, date=None):
        """Timer fields (running, current, next...) are always today's. tasks/hasPlan/raw/date are the day you are looking at."""
        with self.lock:
            self._check_day()
            today = self.today()
            vd = self._date(date).isoformat()
            nm = self.eff_now()
            i, cur = self.current(nm)
            if vd == today:
                vplan, vnm = self.plan, nm
            else:
                vplan = self.state["plans"].get(vd)
                vnm = 0 if vd > today else DAY_END
            ts = (vplan or {}).get("tasks", [])
            out = []
            for t in ts:
                if vd < today:
                    st = "done" if t.get("ran") or t["kind"] in ("free", "break", "life", "gym") else "missed"
                else:
                    st = "done" if t["end"] <= vnm else ("now" if t["start"] <= vnm < t["end"] else "later")
                out.append({"id": t["id"], "start": t["start"], "end": t["end"], "title": t["title"],
                            "kind": t["kind"], "subject": t.get("subject"), "chapter": t.get("chapter"),
                            "unfinished": bool(t.get("unfinished")), "enforce": bool(t.get("enforce")), "state": st})
            tt = self.tasks()
            current = None
            if cur and self.running:
                current = {"id": cur["id"], "left": max(0, int((cur["end"] - nm) * 60)),
                           "total": max(1, int((cur["end"] - cur["start"]) * 60)),
                           "title": cur["title"], "kind": cur["kind"], "start": cur["start"], "end": cur["end"],
                           "subject": cur.get("subject"), "enforce": bool(cur.get("enforce"))}
            upcoming = [x for x in tt if x["start"] > nm]
            nxt = None
            if self.running and upcoming:
                nxt = {"title": upcoming[0]["title"], "in": int((upcoming[0]["start"] - nm) * 60), "start": upcoming[0]["start"]}
            n_ch = sum(1 for t in ts if t["kind"] == "study")
            fs = self.log["flag_seconds"]
            vdate = dt.date.fromisoformat(vd)
            focus_next = next((x for x in sorted(tt, key=lambda y: y["start"]) if x.get("enforce") and x["start"] > nm), None)
            return {
                "life": self.life.summary(),
                "nextFocus": ({"title": focus_next["title"], "start": focus_next["start"], "in": int((focus_next["start"] - nm) * 60)}
                              if focus_next else None),
                "date": vd, "today": today, "isToday": vd == today, "isPast": vd < today, "isFuture": vd > today,
                "now": nm, "clock": self.now_min(),
                "running": self.running, "paused": self.paused,
                "todayHasPlan": bool(tt),
                "first": ({"title": tt[0]["title"], "start": tt[0]["start"]} if tt else None), "hasPlan": bool(ts), "tasks": out, "current": current, "next": nxt,
                "status": self.status, "ring": self.ring,
                "pace": self._pace(vdate, n_ch),
                "carry": compress_carry(self.state["carry"]) if self.state["carry"] else "",
                "alerts": list(reversed(self.alerts[-12:])),
                "stats": {"music_min": round(self.log["yt_music_seconds"] / 60),
                          "yt_min": round(self.log["yt_nonmusic_seconds"] / 60),
                          "yt_closed": self.log["yt_closed"],
                          "flagged": {k: round(v / 60, 1) for k, v in fs.items() if v >= 20}},
                "review": self._review(vd) if vd < today else None,
                "days": self._overview(),
                "raw": (vplan or {}).get("raw", ""),
                "ytBreakLeft": int(self.yt_break_end - self.clock()) if self.yt_break_end else 0,
            }


def fmt_secs(secs):
    secs = max(0, int(secs))
    h, r = divmod(secs, 3600)
    m, s = divmod(r, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)
