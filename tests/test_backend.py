"""Backend tests for Focus Planner 2.0. Every test uses its own temporary data folder and a fake clock,
so your real %APPDATA%\\FocusPlanner (schedule, logs, settings) is never read or written.

Run:  py -3 -m unittest discover -s tests -v
"""
import os
import sys
import json
import shutil
import tempfile
import unittest
import datetime as dt
import urllib.request
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import Engine            # noqa: E402
from life import Life, parse_cents, LifeError, PLOT   # noqa: E402
from server import start_server      # noqa: E402
import dev_server                    # noqa: E402


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_json(path):
    return json.loads(read_text(path))


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


class Clock:
    def __init__(self, when="2026-12-21 08:00"):          # a Monday
        self.t = dt.datetime.strptime(when, "%Y-%m-%d %H:%M")

    def __call__(self):
        return self.t.timestamp()

    def at(self, hhmm, day=None):
        h, m = [int(x) for x in hhmm.split(":")]
        base = self.t if day is None else dt.datetime.strptime(day, "%Y-%m-%d")
        self.t = base.replace(hour=h, minute=m, second=0, microsecond=0)


def make(tmp, clock=None):
    clock = clock or Clock()
    return Engine(tmp, dev_server.QuietIO(), clock), clock


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fp_test_")
        self.addCleanup(shutil.rmtree, self.tmp, True)


class HabitTests(Base):
    def test_create_edit_archive_and_week(self):
        e, c = make(self.tmp)
        r = e.life.habit_add("  Stretch  ", [0, 1, 2])
        hid = r["id"]
        self.assertFalse(e.life.habit_add("", [0])["ok"])
        self.assertFalse(e.life.habit_add("x", [])["ok"])
        self.assertTrue(e.life.habit_update(hid, "Morning stretch", [0, 2, 4])["ok"])
        v = e.life.full()["habits"]["active"][0]
        self.assertEqual((v["name"], v["days"]), ("Morning stretch", [0, 2, 4]))
        self.assertEqual(v["weekDue"], 3)                         # Mon, Wed, Fri this week
        e.life.habit_archive(hid)
        f = e.life.full()["habits"]
        self.assertEqual((len(f["active"]), len(f["archived"])), (0, 1))
        e.life.habit_archive(hid, False)
        self.assertEqual(len(e.life.full()["habits"]["active"]), 1)

    def test_check_uncheck_and_only_scheduled_days(self):
        e, c = make(self.tmp)                                     # Monday
        a = e.life.habit_add("Walk", [0])["id"]
        b = e.life.habit_add("Write", [1])["id"]                  # Tuesday only
        self.assertTrue(e.life.habit_check(a, True)["ok"])
        self.assertFalse(e.life.habit_check(b, True)["ok"])       # not planned today
        s = e.life.summary()
        self.assertEqual([(h["name"], h["done"]) for h in s["habits"]], [("Walk", True)])
        e.life.habit_check(a, False)
        self.assertFalse(e.life.summary()["habits"][0]["done"])

    def test_completions_are_saved_by_local_date_and_survive_restart(self):
        e, c = make(self.tmp)
        hid = e.life.habit_add("Walk", None)["id"]
        e.life.habit_check(hid, True)
        c.at("09:00", "2026-12-22")
        e.life.habit_check(hid, True)
        raw = read_json(os.path.join(self.tmp, "life.json"))
        self.assertEqual(sorted(raw["completions"]), ["2026-12-21", "2026-12-22"])
        e2, _ = make(self.tmp, c)
        self.assertTrue(e2.life.summary()["habits"][0]["done"])   # 22nd is "today" on the shared clock
        c.at("09:00", "2026-12-23")
        e3, _ = make(self.tmp, c)
        self.assertFalse(e3.life.summary()["habits"][0]["done"])  # a new day starts unchecked
        wk = e3.life.full()["habits"]["active"][0]
        self.assertEqual([d["done"] for d in wk["week"]][:3], [True, True, False])


class GardenTests(Base):
    def test_habit_credit_once_and_undo_removes_it(self):
        e, c = make(self.tmp)
        hid = e.life.habit_add("Walk", None)["id"]
        self.assertEqual(e.life.garden()["steps"], 0)
        e.life.habit_check(hid, True)
        e.life.habit_check(hid, True)                             # double tap
        e.life.habit_check(hid, True)
        self.assertEqual(e.life.garden()["steps"], 1)
        e2, _ = make(self.tmp, c)                                 # restart / refresh
        self.assertEqual(e2.life.garden()["steps"], 1)
        e2.life.habit_check(hid, True)
        self.assertEqual(e2.life.garden()["steps"], 1)
        e2.life.habit_check(hid, False)                           # undo
        e2.life.habit_check(hid, False)
        self.assertEqual(e2.life.garden()["steps"], 0)
        e2.life.habit_check(hid, True)                            # redo: counts once again
        self.assertEqual(e2.life.garden()["steps"], 1)

    def test_archiving_keeps_earned_growth(self):
        e, c = make(self.tmp)
        hid = e.life.habit_add("Walk", None)["id"]
        e.life.habit_check(hid, True)
        e.life.habit_archive(hid)
        self.assertEqual(e.life.garden()["steps"], 1)

    def test_manual_progress_survives_restart_and_undo(self):
        e, c = make(self.tmp)
        data = dict(date=e.today(), action="add", title="Read")
        tid = e.change(data)["id"]
        check = dict(data, action="check", id=tid, done=True)
        e.change(check)
        e.change(check)
        e, _ = make(self.tmp, c)
        self.assertEqual(e.life.garden()["steps"], 2)
        e.change(dict(check, done=False))
        self.assertEqual(e.life.garden()["steps"], 0)

    def test_garden_stages_and_plot_rollover(self):
        e, c = make(self.tmp)
        for i in range(3):
            e.life.d["credits"]["habit:x:%d" % i] = {"type": "habit", "date": "2026-01-01", "ref": "h", "w": 1}
        g = e.life.garden()
        self.assertEqual(g["stages"][:2], [3, 0])
        for i in range(PLOT):
            e.life.d["credits"]["habit:y:%d" % i] = {"type": "habit", "date": "2026-01-01", "ref": "h", "w": 1}
        g = e.life.garden()
        self.assertEqual((g["plots"], g["filled"]), (1, 3))


class ReadingTests(Base):
    def test_progress_and_status(self):
        e, c = make(self.tmp)
        bid = e.life.book_add("Dune", "pages", 300, 0)["id"]
        e.life.book_progress(bid, delta=25)
        e.life.book_progress(bid, delta=-100)
        self.assertEqual(e.life.full()["books"][0]["progress"], 0)
        e.life.book_progress(bid, progress=299)
        self.assertEqual(e.life.full()["books"][0]["status"], "reading")
        e.life.book_progress(bid, delta=5)                        # past the end: stops at the total and finishes
        b = e.life.full()["books"][0]
        self.assertEqual((b["progress"], b["status"]), (300, "done"))
        e.life.book_progress(bid, delta=-1)
        self.assertEqual(e.life.full()["books"][0]["status"], "reading")
        self.assertFalse(e.life.book_add("", "pages")["ok"])
        self.assertFalse(e.life.book_add("X", "pages", total=0)["ok"])
        e.life.book_update(bid, title="Dune (1965)", kind="chapters", total=48, status="want")
        b = e.life.full()["books"][0]
        self.assertEqual((b["title"], b["kind"], b["total"], b["status"]), ("Dune (1965)", "chapters", 48, "want"))
        self.assertTrue(e.life.book_delete(bid)["ok"])
        self.assertEqual(e.life.full()["books"], [])

    def test_quick_update_target_is_the_most_recent_reading_book(self):
        e, c = make(self.tmp)
        a = e.life.book_add("A", "pages", 100, 0)["id"]
        c.t += dt.timedelta(minutes=5)
        b = e.life.book_add("B", "pages", 100, 0)["id"]
        self.assertEqual(e.life.summary()["reading"][0]["id"], b)
        c.t += dt.timedelta(minutes=5)
        e.life.book_progress(a, delta=1)
        self.assertEqual(e.life.summary()["reading"][0]["id"], a)


class BudgetTests(Base):
    def test_parse_cents_is_exact(self):
        for text, cents in [("12.50", 1250), ("$1,200", 120000), (".5", 50), ("0.10", 10), ("19.99", 1999), (12.5, 1250), ("0.07", 7)]:
            self.assertEqual(parse_cents(text), cents, text)
        for bad in ["", "abc", "0", "-5", "1.234", "1e3", "12,50x", "0.00", "9999999999"]:
            with self.assertRaises(LifeError):
                parse_cents(bad)

    def test_add_edit_delete_totals_and_breakdown(self):
        e, c = make(self.tmp)
        L = e.life
        a = L.budget_add("2026-12-03", "expense", "10.10", "food", "")["id"]       # spelling is merged with "Food"
        L.budget_add("2026-12-04", "expense", "20.20", "Food", "lunch")
        L.budget_add("2026-12-05", "expense", "5.05", "Fun", "")
        L.budget_add("2026-12-06", "income", "1000", "Pay", "")
        L.budget_add("2026-11-30", "expense", "99.99", "Home", "last month")
        v = L.full("2026-12")["budget"]
        self.assertEqual((v["incomeCents"], v["expenseCents"], v["netCents"]), (100000, 3535, 96465))
        self.assertEqual([(b["category"], b["cents"]) for b in v["breakdown"]], [("Food", 3030), ("Fun", 505)])
        self.assertTrue(all(isinstance(e_["cents"], int) for e_ in v["entries"]))
        self.assertEqual(len(v["entries"]), 4)
        self.assertEqual(L.full("2026-11")["budget"]["expenseCents"], 9999)
        L.budget_update(a, "2026-12-03", "expense", "11.11", "Fun", "edited")
        v = L.full("2026-12")["budget"]
        self.assertEqual(v["expenseCents"], 3636)
        self.assertEqual(v["breakdown"][0]["category"], "Food")
        L.budget_delete(a)
        self.assertEqual(L.full("2026-12")["budget"]["expenseCents"], 2525)
        self.assertFalse(L.budget_add("2026-13-01", "expense", "1", "x")["ok"])
        self.assertFalse(L.budget_add("2026-12-01", "gift", "1", "x")["ok"])
        raw = read_json(os.path.join(self.tmp, "life.json"))
        self.assertTrue(all(isinstance(x["cents"], int) for x in raw["budget"]))

    def test_data_survives_restart_and_corrupt_file_is_kept(self):
        e, c = make(self.tmp)
        e.life.budget_add("2026-12-03", "expense", "4.20", "Food")
        e2, _ = make(self.tmp, c)
        self.assertEqual(e2.life.full("2026-12")["budget"]["expenseCents"], 420)
        with open(os.path.join(self.tmp, "life.json"), "w") as f:
            f.write("{ not json")
        e3, _ = make(self.tmp, c)
        self.assertEqual(e3.life.full("2026-12")["budget"]["entries"], [])
        self.assertTrue([n for n in os.listdir(self.tmp) if n.startswith("life.json.corrupt-")])


class PlannerTests(Base):
    def test_time_and_midnight_do_not_complete_or_move_tasks(self):
        e, c = make(self.tmp)
        day = e.today()
        task = dict(date=day, title="Pay bills", action="add", start=420, end=480)
        tid = e.change(task)["id"]
        c.t += dt.timedelta(days=120)
        e, _ = make(self.tmp, c)
        self.assertFalse(e.snapshot(day)["tasks"][0]["done"])
        self.assertEqual(e.life.garden()["steps"], 0)
        e.change(dict(task, action="edit", id=tid, to=e.today(), start=None, end=None))
        self.assertFalse(e.snapshot(day)["tasks"])
        self.assertIsNone(e.snapshot()["tasks"][0]["start"])
        e.change(dict(action="delete", date=e.today(), id=tid))
        self.assertFalse(e.tasks())

    def test_invalid_times_do_not_mutate(self):
        e, _ = make(self.tmp)
        with self.assertRaises(ValueError):
            e.change(dict(action="add", date=e.today(), title="Walk", start=600, end=400))
        self.assertFalse(e.tasks())

    def test_calendar_reads_the_same_schedule_as_the_timeline(self):
        e, c = make(self.tmp)
        c.at("08:00")
        e.set_plan("project 9-10 am. Tomorrow gym 5-6 pm and study 7-8 pm")
        wk = e.week()
        self.assertEqual(wk["start"], "2026-12-21")
        mon, tue = wk["days"][0], wk["days"][1]
        self.assertTrue(mon["isToday"])
        self.assertEqual([t["title"] for t in mon["tasks"]], [t["title"] for t in e.snapshot()["tasks"] if t["kind"] != "free"])
        self.assertEqual([t["title"] for t in tue["tasks"]], [t["title"] for t in e.snapshot("2026-12-22")["tasks"] if t["kind"] != "free"])
        self.assertEqual([t["start"] for t in tue["tasks"]], [17 * 60, 19 * 60])
        gid = tue["tasks"][0]["id"]
        e.change(dict(action="edit", id=gid, date="2026-12-22", title="Gym", start=1080))                     # edit in the timeline...
        self.assertEqual(e.week("2026-12-24")["days"][1]["tasks"][0]["start"], 18 * 60)   # ...calendar follows
        nxt = e.week("2026-12-28")
        self.assertEqual(nxt["start"], "2026-12-28")
        self.assertTrue(all(not d["tasks"] for d in nxt["days"]))

    def test_existing_installation_is_preserved(self):
        legacy = {"carry": [["math", 3]], "done": {"math": [1, 2]}, "plans": {}, "pos": [10, 20],
                  "plan": {"date": "2026-12-21", "raw": "old", "tasks": [
                      {"id": "abc123", "start": 540, "end": 600, "title": "Old task", "kind": "work", "enforce": True,
                       "subject": None, "chapter": None, "unfinished": False}], "carry": []}}
        cfg = {"deadline": "2027-01-10", "chapter_minutes": 75}
        write_json(os.path.join(self.tmp, "state.json"), legacy)
        write_json(os.path.join(self.tmp, "config.json"), cfg)
        before = read_text(os.path.join(self.tmp, "config.json"))
        e, c = make(self.tmp)
        self.assertEqual(e.cfg["chapter_minutes"], 75)
        self.assertEqual([t["title"] for t in e.tasks()], ["Old task"])
        e.life.habit_add("Walk", None)
        e.save()
        st = read_json(os.path.join(self.tmp, "state.json"))
        self.assertEqual(st["done"], {"math": [1, 2]})
        self.assertEqual(st["carry"], [["math", 3]])
        self.assertEqual(st["pos"], [10, 20])
        self.assertEqual(st["plan"]["tasks"][0]["title"], "Old task")
        self.assertEqual(read_text(os.path.join(self.tmp, "config.json")), before)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "life.json")))

    def test_fresh_install_has_empty_modules(self):
        e, c = make(self.tmp)
        s = e.snapshot()
        self.assertEqual((s["life"]["habits"], s["life"]["reading"], s["life"]["garden"]["steps"]), ([], [], 0))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "life.json")))   # nothing is written until you save something

class ServerTests(Base):
    def setUp(self):
        super().setUp()
        self.e, self.c = make(self.tmp)
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]; s.close()
        self.srv = start_server(self.e, port=self.port)
        self.addCleanup(self.srv.shutdown)

    def call(self, path, body=None, headers=None, method=None):
        url = "http://127.0.0.1:%d%s" % (self.port, path)
        h = {"Content-Type": "application/json"}
        h.update(headers if headers is not None else {"X-FP": "1"})
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read())

    def test_writes_need_the_header_and_theme_persists(self):
        self.assertEqual(self.call("/api/prefs", {"theme": "dark"}, headers={})[0], 403)
        code, j = self.call("/api/prefs", {"theme": "dark"})
        self.assertEqual((code, j["ok"]), (200, True))
        self.assertEqual(self.call("/api/state")[1]["life"]["prefs"]["theme"], "dark")
        self.assertFalse(self.call("/api/prefs", {"theme": "neon"})[1]["ok"])
        e2, _ = make(self.tmp, self.c)                      # restart
        self.assertEqual(e2.life.prefs()["theme"], "dark")

    def test_module_routes(self):
        j = self.call("/api/habit/add", {"name": "Walk", "days": [0, 1, 2, 3, 4, 5, 6]})[1]
        self.assertTrue(j["ok"] and j["full"]["habits"]["active"][0]["name"] == "Walk")
        hid = j["id"]
        j = self.call("/api/habit/check", {"id": hid, "done": True})[1]
        self.assertEqual(j["state"]["life"]["garden"]["steps"], 1)
        j = self.call("/api/habit/check", {"id": hid, "done": True})[1]
        self.assertEqual(j["state"]["life"]["garden"]["steps"], 1)
        j = self.call("/api/habit/check", {"id": hid, "done": False})[1]
        self.assertEqual(j["state"]["life"]["garden"]["steps"], 0)
        j = self.call("/api/budget/add", {"date": "2026-12-02", "type": "expense", "amount": "3.30", "category": "Food", "month": "2026-12"})[1]
        self.assertEqual(j["full"]["budget"]["expenseCents"], 330)
        self.assertFalse(self.call("/api/budget/add", {"date": "2026-12-02", "type": "expense", "amount": "x", "category": "Food"})[1]["ok"])
        j = self.call("/api/book/add", {"title": "Dune", "kind": "pages", "total": 100})[1]
        self.assertTrue(j["ok"])
        self.assertEqual(self.call("/api/life?month=2026-12")[1]["budget"]["entries"][0]["cents"], 330)
        self.assertEqual(self.call("/api/week?start=2026-12-23")[1]["start"], "2026-12-21")

    def test_wrong_host_is_refused(self):
        code, _ = self.call("/api/state", headers={"Host": "evil.example"})
        self.assertEqual(code, 403)


class SafetyTests(unittest.TestCase):
    def test_test_launcher_refuses_the_real_data_folder(self):
        with self.assertRaises(SystemExit):
            dev_server.build(dev_server.REAL_DIR)

    def test_default_launcher_uses_a_temp_folder(self):
        e, clock, folder, temp = dev_server.build()
        try:
            self.assertTrue(temp)
            self.assertFalse(dev_server.same_path(folder, dev_server.REAL_DIR))
            self.assertEqual(e.io.foreground(), ("", ""))
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
