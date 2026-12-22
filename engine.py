"""Local, date-based lists. The clock never decides whether a task is done."""
import copy
import datetime as dt
import json
import os
from pathlib import Path
import threading
import time
import uuid

from life import Life
from planner_core import build_plan, load_config, split_days


class Engine:
    def __init__(self, app_dir, io=None, clock=time.time):
        self.dir = app_dir
        self.io = io
        self.clock = clock
        self.lock = threading.RLock()
        root = Path(app_dir)
        root.mkdir(parents=True, exist_ok=True)
        self.file = root / "state.json"
        self.cfg = load_config(root / "config.json")
        self.life = Life(app_dir, self.now)
        self.state = json.loads(self.file.read_text(encoding="utf-8-sig")) if self.file.exists() else {}
        plans = self.state.setdefault("plans", {})
        old = self.state.pop("plan", None)
        if old:
            plans[old["date"]] = old
        for date, plan in plans.items():
            for task in plan["tasks"]:
                task.setdefault("id", uuid.uuid4().hex)
                key = "focus:%s:%s" % (date, task["id"])
                if key in self.life.d["credits"]:
                    task["credited"] = True
                task.setdefault("done", bool(task.get("credited")))
        self.sync_growth()

    def now(self):
        return dt.datetime.fromtimestamp(self.clock())

    def today(self):
        return self.now().date().isoformat()

    def sync_growth(self):
        # Derive manual credits from the saved task itself, so undo and moves are atomic.
        self.life.task_credits = {
            "task:" + t["id"]: dict(type="focus", ref=t["id"], date=t["checked"][:10],
                                    at=t["checked"], w=2, title=t["title"])
            for plan in self.state["plans"].values() for t in plan["tasks"]
            if t.get("done") and t.get("checked") and not t.get("credited")
        }

    def save(self):
        with self.lock:
            plans = self.state["plans"].copy()
            data = dict(self.state, plan=plans.pop(self.today(), None), plans=plans)
            tmp = self.file.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            os.replace(tmp, self.file)
            self.sync_growth()

    def tasks(self, date=None):
        return self.state["plans"].get(date or self.today(), {}).get("tasks", [])

    def rows(self, date):
        rows = [dict(t, state="done" if t.get("done") else "open")
                for t in self.tasks(date) if t["kind"] != "free"]
        return sorted(rows, key=lambda t: t["start"] if t["start"] is not None else 1440)

    def change(self, body):
        with self.lock:
            date = dt.date.fromisoformat(body["date"]).isoformat()
            target = dt.date.fromisoformat(body.get("to", date)).isoformat()
            action = body.get("action")
            if action not in ("add", "edit", "check", "delete"):
                raise ValueError("Unknown action")
            tasks = self.tasks(date)
            if action == "add":
                item = dict(id=uuid.uuid4().hex, kind="work", done=False)
            else:
                item = next((t for t in tasks if t["id"] == body.get("id")), None)
                if not item:
                    raise ValueError("Task has moved or been deleted. Refresh the day.")
            before = copy.deepcopy(self.state)
            if action == "check":
                item["done"] = body.get("done") is True
                if item["done"]:
                    item.setdefault("checked", self.now().isoformat(timespec="seconds"))
                else:
                    item.pop("checked", None)
            elif action == "delete":
                tasks.remove(item)
            else:
                title = str(body.get("title", "")).strip()
                if not title:
                    raise ValueError("Enter a task name.")
                start, end = body.get("start"), body.get("end")
                if any(v is not None and (type(v) is not int or not 0 <= v <= 1440) for v in (start, end)):
                    raise ValueError("Invalid time")
                if start == 1440 or (end is not None and (start is None or end <= start)):
                    raise ValueError("Choose an end time after the start or leave it blank.")
                kind = body.get("kind", item["kind"])
                if kind not in ("work", "study", "revise", "life", "gym", "break"):
                    raise ValueError("Invalid category")
                item.update(title=title, start=start, end=end, kind=kind)
                if action == "add" or target != date:
                    if action == "edit":
                        tasks.remove(item)
                    plan = self.state["plans"].setdefault(target, dict(date=target, tasks=[], raw="", carry=[]))
                    plan["tasks"].append(item)
            try:
                self.save()
            except OSError:
                self.state = before
                raise
            return {"ok": True, "id": item["id"]}

    def set_plan(self, text, date=None):
        """Append parsed entries to the demo schedule without starting a session."""
        for day, phrase in split_days(text, dt.date.fromisoformat(date or self.today()), self.now().date())[0]:
            for task in build_plan(phrase, self.cfg, 0)["tasks"]:
                if task["kind"] != "free":
                    self.change(dict(task, date=day.isoformat(), action="add"))

    def snapshot(self, date=None):
        with self.lock:
            today = self.today()
            day = date or today
            now = self.now()
            return dict(today=today, date=day, isToday=day == today, tasks=self.rows(day),
                        clock=now.hour * 60 + now.minute, life=self.life.summary())

    def week(self, start=None):
        with self.lock:
            today = self.today()
            base = dt.date.fromisoformat(start or today)
            monday = base - dt.timedelta(days=base.weekday())
            days = []
            for i in range(7):
                day = monday + dt.timedelta(days=i)
                iso = day.isoformat()
                days.append(dict(date=iso, isToday=iso == today, isPast=iso < today,
                                 tasks=self.rows(iso), habits=self.life.day_habits(day)))
            return dict(start=days[0]["date"], end=days[-1]["date"], today=today, days=days)
