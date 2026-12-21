"""Isolated Focus Planner for testing and previews. It never touches your real data or your running app.

  py -3 dev_server.py                      empty temporary data folder, http://127.0.0.1:48730/
  py -3 dev_server.py --demo               same, filled with sample habits, books, budget and a day plan
  py -3 dev_server.py --data-dir D:\\x      keep the test data in a folder of your choice

What is different from the real app:
  * its own data folder (a new temp folder unless you give one) - the real %APPDATA%\\FocusPlanner is refused
  * its own port (48730), and it does not take the one-copy-at-a-time lock, so your app keeps running
  * no corner timer window and NO screen watcher: nothing here can flag or close a browser tab
  * a movable clock (POST /api/dev/clock) so a 30-minute focus block can be tested in seconds
"""
import os
import sys
import time
import json
import atexit
import shutil
import tempfile
import argparse
import threading
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from engine import Engine          # noqa: E402
from server import start_server    # noqa: E402

REAL_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "FocusPlanner")


class DevClock:
    """Real time plus an offset the tests can change."""

    def __init__(self):
        self.offset = 0.0

    def __call__(self):
        return time.time() + self.offset

    def set(self, when):
        self.offset = when.timestamp() - time.time()

    def now(self):
        return dt.datetime.fromtimestamp(self())


class QuietIO:
    """Stands in for the Windows layer. It sees no windows and closes nothing."""

    def foreground(self):
        return "", ""

    def close_tab(self):
        pass


def same_path(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def build(data_dir=None, clock=None):
    """Create an engine on a safe data folder. Returns (engine, clock, folder, is_temp)."""
    temp = data_dir is None
    folder = tempfile.mkdtemp(prefix="focus_planner_test_") if temp else os.path.abspath(data_dir)
    if same_path(folder, REAL_DIR):
        raise SystemExit("Refusing to use the real data folder %s. Pick another --data-dir." % REAL_DIR)
    clock = clock or DevClock()
    return Engine(folder, QuietIO(), clock), clock, folder, temp


def seed_demo(e, clock):
    """A believable, populated day for previews. Everything goes through the real engine on a fake clock,
    except the history of earlier days, which is written straight into the (temporary) data."""
    day = clock.now().replace(hour=8, minute=0, second=0, microsecond=0)
    today = day.date()
    iso = lambda n: (today + dt.timedelta(days=n)).isoformat()
    clock.set(day)
    # habits (created a month ago so the week view has history) and a few days of completions
    ids = {}
    for name, days in [("Morning stretch", None), ("Read 20 minutes", None), ("Walk outside", [0, 1, 2, 3, 4, 5, 6]),
                       ("Write 300 words", [0, 1, 2, 3, 4]), ("Plan tomorrow", None)]:
        ids[name] = e.life.habit_add(name, days)["id"]
    for h in e.life.d["habits"]:
        h["created"] = iso(-30)
    pattern = {"Morning stretch": [-1, -2, -3, -4, -6], "Read 20 minutes": [-1, -3, -4, -5], "Walk outside": [-1, -2, -4, -5, -6],
               "Write 300 words": [-1, -2, -3], "Plan tomorrow": [-1, -2, -3, -4, -5, -6]}
    for name, offs in pattern.items():
        for o in offs:
            e.life.d["completions"].setdefault(iso(o), []).append(ids[name])
            if o >= -2:
                e.life.d["credits"]["habit:%s:%s" % (iso(o), ids[name])] = {"type": "habit", "date": iso(o), "ref": ids[name], "w": 1}
    for o in (-1, -2, -3, -4):                           # earlier focus blocks
        for k in range(1 + (o % 2)):
            e.life.d["credits"]["focus:%s:seed%d%d" % (iso(o), -o, k)] = {"type": "focus", "date": iso(o), "ref": "seed", "w": 2}
    e.life._save()
    # earlier days' plans so the week strip is not empty
    for o, titles in ((-1, ["Math chapter 3", "Project work"]), (-2, ["History chapter 2"]), (-3, ["Math chapter 2", "Read", "Gym"]), (-4, ["Project work"]), (-5, ["History chapter 1", "Gym"]), (-6, ["Math chapter 1"])):
        tasks = [{"id": "p%d%d" % (-o, i), "start": 540 + 180 * i, "end": 630 + 180 * i, "title": t, "kind": "study" if "chapter" in t else "work",
                  "enforce": True, "subject": None, "chapter": None, "unfinished": False, "ran": True} for i, t in enumerate(titles)]
        e.state["plans"][iso(o)] = {"date": iso(o), "raw": "", "tasks": tasks, "carry": []}
    # today: a full plan, then run the first block to its end
    e.set_plan("Math 1 from 8:30-10 am. Project work 10:30 am-12:15 pm. Gym 12:30-1:30 pm. History 2 from 2-3:30 pm. "
               "Read 4-5 pm. Plan the week 7-7:45 pm.")
    for _ in range(35):                                  # 8:00 -> 8:35, a few minutes into the first block
        clock.offset += 60
        e.tick()
    for _ in range(70):                                  # -> 9:45
        clock.offset += 60
        e.tick()
    for _ in range(25):                                  # -> 10:10, block one is over and credited
        clock.offset += 60
        e.tick()
    e.life.habit_check(ids["Morning stretch"], True)
    e.life.habit_check(ids["Read 20 minutes"], True)
    e.pause()                                            # leave it paused so "Start focus" is on offer
    e.unpause()
    e.running = False
    e.tick()
    # the next two days, so the week strip shows them
    e.set_plan("Tomorrow: math 2 from 9-10:30 am. Gym 5-6 pm. On wednesday project work 10-12 and history 3 from 2-3:30 pm")
    for title, kind, total, prog, status in [("The Design of Everyday Things", "pages", 368, 142, "reading"),
                                              ("Thinking, Fast and Slow", "chapters", 38, 12, "reading"),
                                              ("Atomic Habits", "pages", 320, 0, "want"), ("Deep Work", "pages", 304, 304, "done")]:
        e.life.book_add(title, kind, total, prog, status)
    rows = [(0, "expense", "14.50", "Food", "Lunch with Maya"), (0, "expense", "4.25", "Food", "Coffee"), (1, "expense", "62.10", "Home", "Groceries"),
            (2, "income", "1450.00", "Stipend", "Monthly stipend"), (3, "expense", "9.99", "Fun", "Streaming"),
            (4, "expense", "38.00", "Transport", "Bus pass top-up"), (5, "expense", "21.75", "Food", "Takeout"),
            (6, "expense", "45.00", "Study", "Used textbook"), (8, "expense", "28.40", "Health", "Pharmacy"),
            (10, "expense", "120.00", "Home", "Electric bill"), (12, "expense", "17.30", "Fun", "Cinema"), (14, "income", "180.00", "Pay", "Tutoring")]
    for off, typ, amt, cat, note in rows:
        d = today - dt.timedelta(days=off)
        if d.month == today.month:
            e.life.budget_add(d.isoformat(), typ, amt, cat, note)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=48730)
    ap.add_argument("--data-dir", help="keep the test data here (default: a new temp folder, removed on exit)")
    ap.add_argument("--demo", action="store_true", help="fill it with sample data")
    args = ap.parse_args()
    if args.port in (48721, 48722):
        raise SystemExit("Ports 48721 and 48722 belong to the real app.")

    e, clock, folder, temp = build(args.data_dir)
    if args.demo:
        seed_demo(e, clock)
    if temp:
        atexit.register(lambda: shutil.rmtree(folder, ignore_errors=True))

    def dev_clock(b):
        """{"time": "HH:MM"} or {"set": "YYYY-MM-DD HH:MM"} jumps the clock; {"advance": minutes} runs it forward
        one minute at a time with the timer ticking, like a real session."""
        if "set" in b:
            clock.set(dt.datetime.strptime(b["set"], "%Y-%m-%d %H:%M"))
        elif "time" in b:
            h, m = [int(x) for x in b["time"].split(":")]
            clock.set(clock.now().replace(hour=h, minute=m, second=0, microsecond=0))
        elif "advance" in b:
            for _ in range(int(b["advance"])):
                clock.offset += 60
                e.tick()
        e.tick()
        return {"ok": True, "now": clock.now().strftime("%Y-%m-%d %H:%M:%S")}

    def dev_info(b):
        return {"ok": True, "dir": folder, "now": clock.now().strftime("%Y-%m-%d %H:%M:%S")}

    srv = start_server(e, on_quit=None, port=args.port, extra={"/api/dev/clock": dev_clock, "/api/dev/info": dev_info})
    print("Focus Planner TEST instance (not your real data, no screen watcher)")
    print("  open   http://127.0.0.1:%d/" % args.port)
    print("  data   %s%s" % (folder, "  (temporary, deleted on exit)" if temp else ""))
    print("  Ctrl+C to stop")
    try:
        while True:
            e.tick()                  # the timer only; monitor_step (the watcher) is never called here
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        e.save()


if __name__ == "__main__":
    main()
