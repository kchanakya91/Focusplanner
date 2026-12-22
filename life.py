"""Focus Planner - habits, reading, budget, garden and preferences.

Plain Python, no screen and no Windows calls, so it is easy to test.
Everything is saved to life.json next to state.json. Money is stored as integer cents.

Garden rule: every earned action is one entry in a ledger, keyed by what it was
("focus:<date>:<task id>" or "habit:<date>:<habit id>"). The garden is worked out from the ledger,
so an action can only ever count once and undoing a habit check removes its entry.
"""
import os
import json
import uuid
import re
import threading
import datetime as dt
from decimal import Decimal

FILE = "life.json"
SLOTS, STAGES = 12, 4
PLOT = SLOTS * STAGES                      # growth steps that fill one garden plot
WEIGHT = {"focus": 2, "habit": 1}          # a finished focus block grows the garden more than a habit check
THEMES = ("light", "dark")
BOOK_STATUS = ("reading", "want", "done")
BOOK_KINDS = ("pages", "chapters")
MAX_CENTS = 99999999999                    # $999,999,999.99
EXPENSE_CATS = ["Food", "Home", "Transport", "Study", "Health", "Fun", "Other"]
INCOME_CATS = ["Pay", "Stipend", "Gift", "Other"]


class LifeError(Exception):
    pass


def _blank():
    return {"version": 1, "prefs": {}, "habits": [], "completions": {}, "books": [], "budget": [], "credits": {}}


def _id():
    return uuid.uuid4().hex[:8]


def _text(v, label, limit, required=True):
    s = re.sub(r"\s+", " ", str(v if v is not None else "")).strip()
    if required and not s:
        raise LifeError("%s cannot be empty." % label)
    if len(s) > limit:
        raise LifeError("%s is too long (%d characters at most)." % (label, limit))
    return s


def _date(v):
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError:
        raise LifeError("Pick a valid date.")


def _int(v, label, lo=0, hi=100000, allow_none=False):
    if v is None or v == "":
        if allow_none:
            return None
        raise LifeError("%s is needed." % label)
    if isinstance(v, bool):
        raise LifeError("%s must be a whole number." % label)
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise LifeError("%s must be a whole number." % label)
    if f != int(f):
        raise LifeError("%s must be a whole number." % label)
    n = int(f)
    if not lo <= n <= hi:
        raise LifeError("%s must be between %d and %d." % (label, lo, hi))
    return n


def parse_cents(v):
    """'12.50' / '$1,200' / 12.5 -> integer cents. Never goes through floating point."""
    s = str(v if v is not None else "").strip().replace(",", "").replace("$", "")
    if not re.fullmatch(r"\d{1,9}(\.\d{1,2})?|\.\d{1,2}", s):
        raise LifeError("Enter an amount like 12.50 (at most 2 decimals).")
    cents = int((Decimal(s) * 100).to_integral_value())
    if cents <= 0:
        raise LifeError("The amount must be more than zero.")
    if cents > MAX_CENTS:
        raise LifeError("That amount is too large.")
    return cents


def _api(fn):
    """Run under the lock; turn a LifeError into {"ok": False, "error": ...}; reload from disk if saving failed."""
    def wrapper(self, *a, **k):
        with self.lock:
            try:
                return fn(self, *a, **k)
            except LifeError as exc:
                return {"ok": False, "error": str(exc)}
            except OSError as exc:
                self.d = self._load()
                return {"ok": False, "error": "Could not save your data: %s" % exc}
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


class Life:
    def __init__(self, app_dir, now_fn):
        self.dir = app_dir
        self.path = os.path.join(app_dir, FILE)
        self.now = now_fn                  # returns a datetime (the engine's clock)
        self.lock = threading.RLock()
        self.d = self._load()

    # ------------------------------------------------------------ storage ---
    def _load(self):
        d = _blank()
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("not an object")
        except FileNotFoundError:
            return d
        except (OSError, ValueError):
            try:        # keep the unreadable file instead of overwriting it
                os.replace(self.path, self.path + ".corrupt-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
            except OSError:
                pass
            return d
        d.update(raw)
        for k, v in _blank().items():
            if not isinstance(d.get(k), type(v)):
                d[k] = v
        return d

    def _save(self):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.d, f, indent=1)
        os.replace(tmp, self.path)

    def today(self):
        return self.now().date()

    # -------------------------------------------------------------- prefs ---
    def prefs(self):
        with self.lock:
            return dict(self.d["prefs"])

    @_api
    def set_theme(self, theme):
        if theme not in THEMES:
            raise LifeError("Theme must be light or dark.")
        self.d["prefs"]["theme"] = theme
        self._save()
        return {"ok": True, "theme": theme}

    # ------------------------------------------------------------- habits ---
    def _habit(self, hid):
        for h in self.d["habits"]:
            if h["id"] == hid:
                return h
        raise LifeError("Habit not found.")

    @staticmethod
    def _days(v):
        if v is None:
            return list(range(7))
        try:
            days = sorted({int(x) for x in v})
        except (TypeError, ValueError):
            raise LifeError("Pick the days this habit repeats.")
        if not days:
            raise LifeError("Pick at least one day.")
        if days[0] < 0 or days[-1] > 6:
            raise LifeError("Days must be Monday (0) to Sunday (6).")
        return days

    @staticmethod
    def _scheduled(h, d):
        return d.weekday() in h["days"] and d.isoformat() >= h["created"]

    @_api
    def habit_add(self, name, days=None):
        name = _text(name, "The habit name", 40)
        h = {"id": _id(), "name": name, "days": self._days(days), "created": self.today().isoformat(), "archived": False}
        self.d["habits"].append(h)
        self._save()
        return {"ok": True, "id": h["id"]}

    @_api
    def habit_update(self, hid, name=None, days=None):
        h = self._habit(hid)
        new_name = _text(name, "The habit name", 40) if name is not None else h["name"]
        new_days = self._days(days) if days is not None else h["days"]
        h["name"], h["days"] = new_name, new_days
        self._save()
        return {"ok": True}

    @_api
    def habit_archive(self, hid, archived=True):
        h = self._habit(hid)
        h["archived"] = bool(archived)
        self._save()
        return {"ok": True}

    @_api
    def habit_check(self, hid, done):
        """Mark or unmark TODAY. The garden credit is added once and removed again on undo."""
        h = self._habit(hid)
        today = self.today()
        iso = today.isoformat()
        comp = self.d["completions"].setdefault(iso, [])
        key = "habit:%s:%s" % (iso, hid)
        if done:
            if h["archived"]:
                raise LifeError("This habit is archived.")
            if not self._scheduled(h, today):
                raise LifeError("This habit is not planned for today.")
            if hid not in comp:
                comp.append(hid)
            if key not in self.d["credits"]:
                self.d["credits"][key] = {"type": "habit", "date": iso, "ref": hid, "w": WEIGHT["habit"],
                                          "at": self.now().isoformat(timespec="seconds")}
        else:
            if hid in comp:
                comp.remove(hid)
            self.d["credits"].pop(key, None)
        if not comp:
            self.d["completions"].pop(iso, None)
        self._save()
        return {"ok": True, "done": bool(done)}

    def _habits_view(self, today):
        monday = today - dt.timedelta(days=today.weekday())
        comp = self.d["completions"]
        active, archived = [], []
        for h in self.d["habits"]:
            week = []
            for i in range(7):
                d = monday + dt.timedelta(days=i)
                iso = d.isoformat()
                done = h["id"] in comp.get(iso, [])
                week.append({"date": iso, "planned": self._scheduled(h, d) or done, "done": done,
                             "future": d > today, "today": d == today})
            item = {"id": h["id"], "name": h["name"], "days": h["days"], "archived": h["archived"],
                    "today": self._scheduled(h, today) or week[today.weekday()]["done"],
                    "done": week[today.weekday()]["done"], "week": week,
                    "weekDone": sum(1 for x in week if x["done"]), "weekDue": sum(1 for x in week if x["planned"])}
            (archived if h["archived"] else active).append(item)
        due = sum(h["weekDue"] for h in active)
        done = sum(h["weekDone"] for h in active)
        return {"active": active, "archived": archived, "weekStart": monday.isoformat(),
                "weekDue": due, "weekDone": done}

    def day_habits(self, d):
        """How many habits were planned / done on a day (for the calendar)."""
        comp = set(self.d["completions"].get(d.isoformat(), []))
        due = done = 0
        for h in self.d["habits"]:
            if h["archived"]:
                continue
            if self._scheduled(h, d):
                due += 1
                done += h["id"] in comp
        return {"due": due, "done": done}

    # ------------------------------------------------------------ reading ---
    def _book(self, bid):
        for b in self.d["books"]:
            if b["id"] == bid:
                return b
        raise LifeError("Book not found.")

    @staticmethod
    def _set_progress(b, p):
        """Set progress and keep the status in step (reaching the total finishes the book)."""
        if b["total"]:
            p = min(p, b["total"])
        b["progress"] = max(0, p)
        if b["total"] and b["progress"] >= b["total"]:
            b["status"] = "done"
        elif b["status"] == "done":
            b["status"] = "reading"
        elif b["status"] == "want" and b["progress"] > 0:
            b["status"] = "reading"

    @_api
    def book_add(self, title, kind="pages", total=None, progress=0, status="reading"):
        title = _text(title, "The title", 120)
        if kind not in BOOK_KINDS:
            raise LifeError("Track progress in pages or chapters.")
        if status not in BOOK_STATUS:
            raise LifeError("Status must be reading, want or done.")
        total = _int(total, "The total", 1, 100000, allow_none=True)
        progress = _int(progress, "The progress", 0, 100000, allow_none=True) or 0
        b = {"id": _id(), "title": title, "kind": kind, "total": total, "progress": 0, "status": status,
             "added": self.today().isoformat(), "updated": self.now().isoformat(timespec="seconds")}
        self._set_progress(b, progress)
        if status == "done" and total:
            b["progress"] = total
        self.d["books"].append(b)
        self._save()
        return {"ok": True, "id": b["id"]}

    @_api
    def book_update(self, bid, title=None, kind=None, total=None, status=None, progress=None, set_total=False):
        b = self._book(bid)
        new = dict(b)
        if title is not None:
            new["title"] = _text(title, "The title", 120)
        if kind is not None:
            if kind not in BOOK_KINDS:
                raise LifeError("Track progress in pages or chapters.")
            new["kind"] = kind
        if set_total or total is not None:
            new["total"] = _int(total, "The total", 1, 100000, allow_none=True)
        if status is not None and status not in BOOK_STATUS:
            raise LifeError("Status must be reading, want or done.")
        p = _int(progress, "The progress", 0, 100000, allow_none=True) if progress is not None else new["progress"]
        if status is not None:            # an explicit status wins over the automatic one
            new["status"] = status
            new["progress"] = min(p, new["total"]) if new["total"] else p
            if status == "done" and new["total"]:
                new["progress"] = new["total"]
        else:
            self._set_progress(new, p)
        new["updated"] = self.now().isoformat(timespec="seconds")
        b.update(new)
        self._save()
        return {"ok": True}

    @_api
    def book_progress(self, bid, progress=None, delta=None):
        """Quick update from Today: set an exact number, or add/subtract."""
        b = self._book(bid)
        if progress is not None:
            p = _int(progress, "The progress", 0, 100000)
        else:
            p = b["progress"] + _int(delta, "The change", -1000, 1000)
        self._set_progress(b, p)
        b["updated"] = self.now().isoformat(timespec="seconds")
        self._save()
        return {"ok": True}

    @_api
    def book_delete(self, bid):
        b = self._book(bid)
        self.d["books"].remove(b)
        self._save()
        return {"ok": True}

    def _books_view(self):
        order = {"reading": 0, "want": 1, "done": 2}
        books = sorted(self.d["books"], key=lambda b: (order[b["status"]], _neg(b["updated"])))
        return [dict(b) for b in books]

    def _current_book(self):
        reading = [b for b in self.d["books"] if b["status"] == "reading"]
        return dict(max(reading, key=lambda b: b["updated"])) if reading else None

    # ------------------------------------------------------------- budget ---
    def _category(self, v):
        cat = _text(v or "Other", "The category", 30)
        for known in EXPENSE_CATS + INCOME_CATS + [e["category"] for e in self.d["budget"]]:
            if known.lower() == cat.lower():
                return known          # reuse the spelling already in use so totals do not split
        return cat

    def _entry_fields(self, date, kind, amount, cents, category, note):
        if kind not in ("income", "expense"):
            raise LifeError("Choose income or expense.")
        if cents is not None:
            if isinstance(cents, bool) or not isinstance(cents, int) or cents <= 0 or cents > MAX_CENTS:
                raise LifeError("The amount must be a positive whole number of cents.")
            c = cents
        else:
            c = parse_cents(amount)
        return {"date": _date(date).isoformat(), "type": kind, "cents": c,
                "category": self._category(category), "note": _text(note, "The note", 120, required=False)}

    @_api
    def budget_add(self, date, type, amount=None, category="Other", note="", cents=None):
        e = self._entry_fields(date, type, amount, cents, category, note)
        e["id"] = _id()
        self.d["budget"].append(e)
        self._save()
        return {"ok": True, "id": e["id"]}

    @_api
    def budget_update(self, eid, date, type, amount=None, category="Other", note="", cents=None):
        e = next((x for x in self.d["budget"] if x["id"] == eid), None)
        if e is None:
            raise LifeError("Entry not found.")
        e.update(self._entry_fields(date, type, amount, cents, category, note))
        self._save()
        return {"ok": True}

    @_api
    def budget_delete(self, eid):
        e = next((x for x in self.d["budget"] if x["id"] == eid), None)
        if e is None:
            raise LifeError("Entry not found.")
        self.d["budget"].remove(e)
        self._save()
        return {"ok": True}

    def _budget_view(self, month):
        today = self.today()
        if not month or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(month)):
            month = today.strftime("%Y-%m")
        y, m = int(month[:4]), int(month[5:])
        prev = "%04d-%02d" % ((y, m - 1) if m > 1 else (y - 1, 12))
        nxt = "%04d-%02d" % ((y, m + 1) if m < 12 else (y + 1, 1))
        rows = [(i, e) for i, e in enumerate(self.d["budget"]) if e["date"][:7] == month]
        rows.sort(key=lambda r: (r[1]["date"], r[0]), reverse=True)
        entries = [dict(e) for _, e in rows]
        inc = sum(e["cents"] for e in entries if e["type"] == "income")
        exp = sum(e["cents"] for e in entries if e["type"] == "expense")
        by = {}
        for e in entries:
            if e["type"] == "expense":
                by[e["category"]] = by.get(e["category"], 0) + e["cents"]
        breakdown = [{"category": k, "cents": v, "pct": int(round(100.0 * v / exp)) if exp else 0}
                     for k, v in sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))]
        used = []
        for c in EXPENSE_CATS + INCOME_CATS + [e["category"] for e in self.d["budget"]]:
            if c.lower() not in [u.lower() for u in used]:
                used.append(c)
        return {"month": month, "prev": prev, "next": nxt, "entries": entries, "incomeCents": inc,
                "expenseCents": exp, "netCents": inc - exp, "breakdown": breakdown, "categories": used,
                "expenseCategories": EXPENSE_CATS, "incomeCategories": INCOME_CATS}

    # ------------------------------------------------------------- garden ---
    def credit_focus(self, date, tid):
        """One credit per finished focus block. Returns True only the first time."""
        key = "focus:%s:%s" % (date, tid)
        with self.lock:
            if key in self.d["credits"]:
                return False
            self.d["credits"][key] = {"type": "focus", "date": date, "ref": tid, "w": WEIGHT["focus"],
                                      "at": self.now().isoformat(timespec="seconds")}
            self._save()
            return True

    def garden(self):
        with self.lock:
            cr = {**self.d["credits"], **getattr(self, "task_credits", {})}
            cr = dict(sorted(cr.items(), key=lambda pair: pair[1].get("at", pair[1]["date"])))
            steps = sum(c.get("w", 1) for c in cr.values())
            done_plots = (steps - 1) // PLOT if steps > 0 else 0
            filled = steps - done_plots * PLOT
            iso = self.today().isoformat()
            names = {h["id"]: h["name"] for h in self.d["habits"]}
            recent = []
            for key, c in list(cr.items())[-8:][::-1]:
                label = c.get("title", "Focus block") if c["type"] == "focus" else "Habit: %s" % names.get(c["ref"], "habit")
                recent.append({"type": c["type"], "date": c["date"], "label": label, "w": c.get("w", 1)})
            return {"steps": steps, "filled": filled, "plots": done_plots, "plotSize": PLOT, "slots": SLOTS,
                    "stages": [max(0, min(STAGES, filled - i * STAGES)) for i in range(SLOTS)],
                    "focus": sum(1 for c in cr.values() if c["type"] == "focus"),
                    "habit": sum(1 for c in cr.values() if c["type"] == "habit"),
                    "today": sum(c.get("w", 1) for c in cr.values() if c["date"] == iso),
                    "recent": recent}

    # -------------------------------------------------------------- views ---
    def summary(self):
        """Small piece sent with every state poll (what Today needs)."""
        with self.lock:
            today = self.today()
            hv = self._habits_view(today)
            todays = [{"id": h["id"], "name": h["name"], "done": h["done"], "weekDone": h["weekDone"], "weekDue": h["weekDue"]}
                      for h in hv["active"] if h["today"]]
            reading = [dict(b) for b in self.d["books"] if b["status"] == "reading"]
            reading.sort(key=lambda b: b["updated"], reverse=True)
            return {"habits": todays, "habitsDone": sum(1 for h in todays if h["done"]), "habitCount": len(hv["active"]),
                    "weekDone": hv["weekDone"], "weekDue": hv["weekDue"],
                    "reading": reading, "garden": self.garden(), "prefs": dict(self.d["prefs"])}

    def full(self, month=None):
        with self.lock:
            today = self.today()
            return {"today": today.isoformat(), "habits": self._habits_view(today), "books": self._books_view(),
                    "budget": self._budget_view(month), "garden": self.garden(), "prefs": dict(self.d["prefs"])}


def _neg(s):
    """Sort key that puts the newest ISO timestamp first."""
    return [-ord(c) for c in s]
