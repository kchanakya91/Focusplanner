"""Focus Planner - planning logic (no GUI, no Windows calls, easy to test).

Turns a free-text description of your day into a list of timed tasks.
Times are stored as minutes since midnight.

How the text is read:
  * The text is cut into clauses (sentences, and run-on pieces that start with "and from ...").
  * A clause with ONE time window ("gym from 5-6 pm", "10-11 I will be reading math 1st chapter")
    gives that window its activity: everything in the clause that is not the time itself.
  * "from now till 5 pm" and "till 5 pm" start at the current time.
  * Chapters in a clause WITH a window are scheduled inside that window.
    Chapters in a clause WITHOUT a window ("I am covering math 1-4 today") go to your general
    study window (the window where you said reading / studying, or left the activity empty).
"""
import re
import json
import datetime as dt

DEFAULT_CONFIG = {
    # --- study pacing -------------------------------------------------------
    "chapter_minutes": 90,          # one chapter = at least 90 minutes
    "short_break_minutes": 10,      # between two chapters
    "life_break_after_chapters": 2, # after this many chapters in a row...
    "life_break_minutes": 45,       # ...insert bath / breakfast / cooking time
    "life_break_label": "Bath / breakfast / cooking",
    "gym_minutes": 75,              # gym incl. getting there and back (when the window is longer)
    "lunch_minutes": 60,            # cook + eat, added at the start of an afternoon block
    "lunch_window": ["12:00", "15:00"],
    "dinner_minutes": 60,           # cook + eat, added at the start of an evening block
    "dinner_window": ["18:00", "21:00"],
    "min_revise_minutes": 30,
    "auto_revise": False,           # True = fill spare time after your chapters with a revision block
    "min_explicit_chapter_minutes": 20,   # a chapter you put in a window yourself may be shorter than 90
    # --- deadline / pace check ---------------------------------------------
    "day_start": "06:00",           # where a plan for a future day begins when you give no time
    "deadline": "",                 # optional, like "2027-03-01"; with chapters_total it shows the pace you need
    "chapters_total": {},            # optional, like {"math": 12, "history": 10}
    # --- monitoring ----------------------------------------------------------
    "youtube_break_minutes": 10,
    "flag_after_seconds": 20,
    "reflag_every_minutes": 5,
    "music_keywords": [
        "lofi", "lo-fi", "lo fi", "study music", "focus music", "study with me",
        "instrumental", "ambient", "classical", "deep focus", "binaural",
        "white noise", "brown noise", "rain sounds", "jazz", "piano",
        "concentration", "beats to", "relaxing music", "youtube music",
        "background music", "calm music", "meditation music"
    ],
    "distraction_keywords": [
        "facebook", "instagram", "twitter", "reddit", "tiktok", "snapchat",
        "netflix", "prime video", "hulu", "disney+", "twitch", "pinterest",
        "9gag", "whatsapp", "telegram", "discord", "linkedin feed",
        "hotstar", "espn", "buzzfeed", "flipkart", "myntra"
    ],
    "browsers": ["chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"],
    # --- subjects (what you can say in the morning) ---------------------------
    "subjects": {
        "math": ["mathematics", "math"],
        "history": ["world history", "history"],
        "biology": ["biology", "bio"],
        "writing": ["creative writing", "writing"],
    },
    "subject_names": {"math": "Math", "history": "History", "biology": "Biology", "writing": "Writing"},
}


def load_config(path):
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    except (OSError, ValueError):
        pass
    return cfg


# ---------------------------------------------------------------- helpers ---
def hm(m):
    m = int(m)
    h = (m // 60) % 24
    return "%d:%02d %s" % ((h % 12) or 12, m % 60, "AM" if h < 12 else "PM")


def parse_hhmm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def ceil5(m):
    return int(-(-m // 5) * 5)


def pretty(label):
    keep_upper = {"phd", "ai", "ml", "it", "usa", "uk"}
    out = []
    for w in label.split():
        out.append(w.upper() if w.lower() in keep_upper else w)
    s = " ".join(out)
    return s[:1].upper() + s[1:]


# -------------------------------------------------------- chapter parsing ---
WORD_NUM = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8}
_WORDS = "|".join(WORD_NUM)


def _subject_alt(cfg):
    aliases = []
    for key, al in cfg["subjects"].items():
        for a in al:
            aliases.append((a, key))
    aliases.sort(key=lambda x: -len(x[0]))
    alt = "|".join(re.escape(a) for a, _ in aliases)
    lookup = {a: k for a, k in aliases}
    return alt, lookup


def parse_chapters(text, cfg):
    """Find chapter mentions. Returns (dict subject -> [chapter numbers], text with them blanked out).

    Understands: 'math 1-4', 'history chapters 2 to 3', 'math ch 5', 'history 2',
    'math 1st chapter', 'first chapter of math', 'chapters 1-4 of history'.
    """
    alt, lookup = _subject_alt(cfg)
    found, order = {}, []

    def add(sub, nums):
        key = lookup[sub]
        if key not in found:
            found[key] = []
            order.append(key)
        for n in nums:
            if n not in found[key]:
                found[key].append(n)

    def blank(m):
        return " " * (m.end() - m.start())

    noam = r"(?!\s*(?::|a\.?m|p\.?m))"
    # 1. "chapters 1-4 of history" / "chapter 3 of math"
    p_of = re.compile(r"\b(?:chapters?|chs?\.?)\s*(?P<a>\d{1,2})(?:\s*(?:-|–|—|to|through|thru)\s*(?P<b>\d{1,2}))?"
                      r"\s*(?:of|in|from)\s+(?:my\s+)?(?P<sub>%s)\b" % alt)

    def f_of(m):
        a = int(m.group("a"))
        b = int(m.group("b") or a)
        if a <= b <= 40:
            add(m.group("sub"), list(range(a, b + 1)))
            return blank(m)
        return m.group(0)
    text = p_of.sub(f_of, text)

    # 2. "1st chapter of math" / "first chapter of math"
    p_ord1 = re.compile(r"\b(?:(?P<d>\d{1,2})(?:st|nd|rd|th)|(?P<w>%s))\s+chapter\s+(?:of|in|from)\s+(?:my\s+)?(?P<sub>%s)\b" % (_WORDS, alt))
    # 3. "math 1st chapter" / "math first chapter"
    p_ord2 = re.compile(r"\b(?P<sub>%s)\s+(?:(?P<d>\d{1,2})(?:st|nd|rd|th)|(?P<w>%s))\s+chapter\b" % (alt, _WORDS))

    def f_ord(m):
        n = int(m.group("d")) if m.group("d") else WORD_NUM[m.group("w")]
        add(m.group("sub"), [n])
        return blank(m)
    text = p_ord1.sub(f_ord, text)
    text = p_ord2.sub(f_ord, text)

    # 4. "math 1-4"
    rng = re.compile(r"\b(?P<sub>%s)\b\s*(?:chapters?|chs?\.?)?\s*(?P<a>\d{1,2})\s*(?:-|–|—|to|through|thru)\s*(?P<b>\d{1,2})\b%s" % (alt, noam))

    def f_rng(m):
        a, b = int(m.group("a")), int(m.group("b"))
        if a <= b <= 40:
            add(m.group("sub"), list(range(a, b + 1)))
            return blank(m)
        return m.group(0)
    text = rng.sub(f_rng, text)

    # 5. "math ch 5" / "history 2"
    one = re.compile(r"\b(?P<sub>%s)\b\s*(?:(?:chapters?|chs?\.?)\s*)?(?P<a>\d{1,2})\b(?!\s*(?::|a\.?m|p\.?m|-|to\b|–))" % alt)

    def f_one(m):
        add(m.group("sub"), [int(m.group("a"))])
        return blank(m)
    text = one.sub(f_one, text)
    return {k: found[k] for k in order}, text


def merge_chapters(a, b):
    for k, v in b.items():
        cur = a.setdefault(k, [])
        for n in v:
            if n not in cur:
                cur.append(n)
    return a


def interleave(chapters):
    """math 1,2 + history 1,2  ->  math1, history1, math2, history2"""
    keys = list(chapters)
    queue = []
    i = 0
    while any(i < len(chapters[k]) for k in keys):
        for k in keys:
            if i < len(chapters[k]):
                queue.append((k, chapters[k][i]))
        i += 1
    return queue


def compress_carry(items):
    """[('math',3),('math',4),('history',3)] -> 'math 3-4, history ch 3'"""
    by = {}
    for k, n in items:
        by.setdefault(k, set()).add(n)
    parts = []
    for k, ns in by.items():
        ns = sorted(ns)
        i = 0
        while i < len(ns):
            j = i
            while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
                j += 1
            parts.append("%s %d-%d" % (k, ns[i], ns[j]) if j > i else "%s ch %d" % (k, ns[i]))
            i = j + 1
    return ", ".join(parts)


# ------------------------------------------------------------- time parse ---
_AP = r"(?:a\.?m\.?|p\.?m\.?)"
TIME_RE = re.compile(
    r"(?<![\d:.])(?P<s>\d{1,2})(?::(?P<sm>\d\d))?\s*(?P<sap>%s)?\s*(?:-|–|—|to|till|until)\s*"
    r"(?P<e>\d{1,2})(?::(?P<em>\d\d))?\s*(?P<eap>%s)?(?![\d:])" % (_AP, _AP), re.I)
NOW_RE = re.compile(r"\b(?:from\s+)?now\s*(?:-|–|—|to|till|until)\s*(?P<e>\d{1,2})(?::(?P<em>\d\d))?\s*(?P<eap>%s)?(?![\d:])" % _AP, re.I)
TILL_RE = re.compile(r"\b(?:till|until)\s+(?P<e>\d{1,2})(?::(?P<em>\d\d))?\s*(?P<eap>%s)?(?![\d:])" % _AP, re.I)


def _resolve(h, m, ap, hint, after, strict):
    if h >= 13:
        return h * 60 + m
    if ap:
        return ((h % 12) + (12 if ap[0].lower() == "p" else 0)) * 60 + m
    cands = [12 * 60 + m, m] if h == 12 else [h * 60 + m, (h + 12) * 60 + m]
    if h != 12 and hint == "am":
        return cands[0]
    if h != 12 and hint == "pm":
        return cands[1]
    ok = [c for c in cands if (c > after if strict else c >= after)]
    return min(ok) if ok else cands[-1]


DUR_RE = re.compile(r"\bfor\s+(?:(?P<h>\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b|(?P<m>\d+)\s*(?:minutes?|mins?|m)\b|(?P<an>an hour|half an hour|half hour))")
START_RE = re.compile(r"\b(?:at|from|around|starting)\s+(?P<s>\d{1,2})(?::(?P<sm>\d\d))?\s*(?P<ap>%s)?(?![\d:])" % _AP, re.I)


def _duration(m):
    if m.group("h"):
        return int(float(m.group("h")) * 60)
    if m.group("m"):
        return int(m.group("m"))
    return 30 if "half" in m.group("an") else 60


def find_windows(cl, now_min, prev_end, notes):
    """Return [(start, end, span_start, span_end)] for the time windows in one clause."""
    out = []
    prev = prev_end
    for m in TIME_RE.finditer(cl):
        pre = cl[max(0, m.start() - 25):m.start()]
        hint = "am" if re.search(r"\b(mrng|morning|morn|mornin)\b", pre) else (
            "pm" if re.search(r"\b(evening|eve|night|tonight|afternoon)\b", pre) else None)
        sap = m.group("sap")
        if not sap and m.group("eap") and not hint:
            # "8-10 pm" means 8 pm; "6 - 1 pm" means 6 am
            sap = m.group("eap") if (int(m.group("s")) % 12) <= (int(m.group("e")) % 12) else (
                "a" if m.group("eap")[0].lower() == "p" else "p")
        s = _resolve(int(m.group("s")), int(m.group("sm") or 0), sap, hint, prev, False)
        e = _resolve(int(m.group("e")), int(m.group("em") or 0), m.group("eap"), None, s, True)
        if e <= s or e > 24 * 60:
            notes.append("Skipped the window '%s' (it must end after it starts and before midnight)." % m.group(0).strip())
            continue
        out.append((s, e, m.start(), m.end()))
        prev = e
    if out:
        return out
    # "at 5 pm for 1 hour", "now for 90 minutes": a start and a length
    dur = DUR_RE.search(cl)
    if dur:
        mins = _duration(dur)
        st = START_RE.search(cl)
        if st:
            start = _resolve(int(st.group("s")), int(st.group("sm") or 0), st.group("ap"), None, prev_end, False)
            return [(start, min(24 * 60, start + mins), min(st.start(), dur.start()), max(st.end(), dur.end()))]
        if re.search(r"\bnow\b", cl):
            start = ceil5(now_min) if now_min > 0 else 0
            return [(start, min(24 * 60, start + mins), dur.start(), dur.end())]
    # "from now till 5 pm", "till 5 pm": the window starts at the current time
    for rx in (NOW_RE, TILL_RE):
        m = rx.search(cl)
        if m:
            start = ceil5(now_min) if now_min > 0 else 0
            e = _resolve(int(m.group("e")), int(m.group("em") or 0), m.group("eap"), None, start, True)
            if e <= start:
                notes.append("'%s' is already in the past, so I ignored it." % m.group(0).strip())
                return []
            return [(start, e, m.start(), m.end())]
    return []


FILLER = [
    r"^.*\bto work on\b",
    r"\bi (?:also )?(?:need|want|have|plan|would like|am going|have got) to\b",
    r"\bi (?:will|shall|can|should|must)(?: be)?\b", r"\bi have time (?:to|for)\b",
    r"\bthat i am working on\b", r"\bthat i'?m working on\b",
    r"\bi am working on\b", r"\bi'?m working on\b", r"\bi am currently\b", r"\bcurrently\b",
    r"\bwork(?:ing)? on\b",
    r"\bif (?:i am |i'm )?not (?:be )?(?:free|busy)\b", r"\bif possible\b", r"\bif i have time\b",
    r"\bmaybe\b", r"\bagain\b", r"\bfrom\b", r"\balso\b", r"\btoday\b", r"\btime to\b",
    r"\b(?:mrng|morning|evening|afternoon|night|tonight)\b", r"\bwill be\b", r"\bbe\b",
    r"\bsome\b", r"\bmy\b", r"\bthe\b", r"\bjust\b", r"\bgo(?:ing)? to\b", r"\bhave\b", r"\bi\b",
    r"\bnow\b", r"\bthen\b", r"\bplease\b", r"\bto\b", r"\bis\b", r"\bit\b", r"\bso\b", r"\bin the\b",
    r"\bat\b", r"\bwill\b", r"\bam\b", r"\bthat\b",
]
SPLIT = re.compile(r"\s*(?:,|;|\band\b|&|\+|\bplus\b)\s*")


def clean_activities(desc):
    acts = []
    for frag in SPLIT.split(desc.lower()):
        for f in FILLER:
            frag = re.sub(f, " ", frag)
        frag = re.sub(r"[^\w/ \-']", " ", frag)
        frag = re.sub(r"\s+", " ", frag).strip(" -/")
        frag = re.sub(r"^(?:or|and)\s+|\s+(?:or|and)$", "", frag).strip()
        if len(frag) >= 3:
            acts.append(frag)
    return acts


KIND_WORDS = [
    ("free", r"^(nothing|free|free time|off|none|rest)$"),
    ("gym", r"\b(gym|workout|work out|exercise|run|running|jog|yoga|swim|walk)\b"),
    ("revise", r"\b(revise|revision|review|recap)\b"),
    ("life", r"\b(bath|shower|cook|cooking|lunch|dinner|breakfast|eat|eating|meal|nap|sleep|get ready|chores?|laundry|groceries|grocery|commute|travel)\b"),
    ("study", r"\b(study|studying|read|reading|chapters?)\b"),
]


def kind_of(label):
    for k, rx in KIND_WORDS:
        if re.search(rx, label):
            return k
    return "work"


ENFORCED = {"study", "work", "revise"}


def _task(start, end, title, kind, subject=None, chapter=None):
    return {"start": int(start), "end": int(end), "title": title, "kind": kind,
            "enforce": kind in ENFORCED, "subject": subject, "chapter": chapter, "unfinished": False}


# ---------------------------------------------------------------- packing ---
def _pack_study(s, e, queue, cfg, names, explicit=False):
    ch, sb = cfg["chapter_minutes"], cfg["short_break_minutes"]
    lb, lb_after = cfg["life_break_minutes"], cfg["life_break_after_chapters"]
    first_min = cfg["min_explicit_chapter_minutes"] if explicit else ch
    tasks, t, in_row = [], s, 0
    while queue and e - t >= (first_min if not tasks else ch):
        sub, num = queue.pop(0)
        end = min(t + ch, e)
        tasks.append(_task(t, end, "%s chapter %d" % (names[sub], num), "study", sub, num))
        t = end
        in_row += 1
        if not queue:
            break
        gap = lb if in_row >= lb_after else sb
        if e - t >= gap + ch:
            label = cfg["life_break_label"] if in_row >= lb_after else "Short break (water, stretch)"
            tasks.append(_task(t, t + gap, label, "life" if in_row >= lb_after else "break"))
            t += gap
            if in_row >= lb_after:
                in_row = 0
        else:
            break
    rest = e - t
    if rest > 0:
        if queue and rest >= cfg["min_revise_minutes"]:
            # time left but not enough for a full chapter: start the next one, it stays on the carry-over list
            sub, num = queue[0]
            part = _task(t, e, "%s chapter %d (part of it, finish later)" % (names[sub], num), "study", sub, num)
            part["unfinished"] = True
            tasks.append(part)
        elif not queue and cfg.get("auto_revise") and rest >= cfg["min_revise_minutes"]:
            tasks.append(_task(t, e, "Revise today's chapters", "revise"))
        elif tasks and tasks[-1]["kind"] == "study":
            tasks[-1]["end"] = e          # give the last chapter the spare time
        else:
            tasks.append(_task(t, e, "Reading / catch-up", "study"))
    return tasks


def _pack_acts(s, e, acts, cfg, meals):
    """Spread activities over a window. One activity takes the whole window; otherwise gym and
    cooking get a fixed slot and the rest share what is left."""
    t = s
    tasks = []
    has_life = any(kind_of(a) == "life" for a in acts)
    for key, label in (("lunch", "Cook + lunch"), ("dinner", "Cook + dinner")):
        lo, hi = [parse_hhmm(x) for x in cfg[key + "_window"]]
        if not (lo <= s <= hi):
            continue
        if has_life:
            meals.add(key)  # the user already planned cooking / eating here
            continue
        mins = cfg[key + "_minutes"]
        if key not in meals and e - s > mins + 30:
            meals.add(key)
            tasks.append(_task(t, t + mins, label, "life"))
            t += mins
        break
    items = [(a, kind_of(a)) for a in acts]
    if not items:
        if e - t > 0:
            tasks.append(_task(t, e, "Open time (no plan given)", "free"))
        return tasks
    total = e - t
    if len(items) == 1:
        a, k = items[0]
        title = "Free time" if k == "free" else pretty(a.replace(" or ", " / "))
        tasks.append(_task(t, e, title, k))
        return tasks
    fixed = {}
    for i, (a, k) in enumerate(items):
        if k == "gym":
            fixed[i] = min(cfg["gym_minutes"], total)
        elif k == "life":
            fixed[i] = min(45, total)
    flex = [i for i in range(len(items)) if i not in fixed]
    left = total - sum(fixed.values())
    share = {}
    if flex:
        each = max(5, (left // len(flex)) // 5 * 5)
        for i in flex:
            share[i] = each
        spare = left - each * len(flex)
        share[flex[-1]] += spare  # the last flexible item absorbs rounding
    for i, (a, k) in enumerate(items):
        d = fixed.get(i, share.get(i, 0))
        if d <= 0:
            continue
        if t + d > e:
            d = e - t
        if d <= 0:
            break
        title = "Free time" if k == "free" else pretty(a.replace(" or ", " / "))
        tasks.append(_task(t, t + d, title, k))
        t += d
    return tasks


# --------------------------------------------------------------- planning ---
_SEP = re.compile(r",|;|\bthen\b|\band\b")


def _assign_multi(cl, wins):
    """Several time windows in one clause: decide which words belong to which window.
    'gym 5-6 and then cooking 6-7'  -> activity BEFORE the time;  '5-6 gym, 6-7 cooking' -> AFTER."""
    n = len(wins)
    before = [""] * n
    after = [""] * n
    before[0] = cl[:wins[0][2]]
    after[-1] = cl[wins[-1][3]:]
    before_style = bool(clean_activities(before[0]))
    for i in range(n - 1):
        between = cl[wins[i][3]:wins[i + 1][2]]
        m = _SEP.search(between)
        if m:
            after[i], before[i + 1] = between[:m.start()], between[m.end():]
        elif before_style:
            before[i + 1] = between
        else:
            after[i] = between
    return [before[i] + " " + after[i] for i in range(n)]


CLAUSE_SPLIT = re.compile(r"[.!?;\n]+|\s+(?:and|then)\s+(?:maybe\s+)?(?=from\b)")


def build_plan(text, cfg, now_min=0):
    """Returns dict: tasks, carry, notes, blocks, read."""
    low = text.strip().lower()
    low = re.sub(r"\ba\.\s?m\b\.?", "am", low)
    low = re.sub(r"\bp\.\s?m\b\.?", "pm", low)
    low = re.sub(r"\bbetween\s+(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)\s+and\s+(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)", r"\1 - \2", low)
    notes = []
    names = cfg["subject_names"]

    windows = []            # dicts: start, end, acts, chapters (list of (subject, n)) or None
    general = {}            # chapters said without a time window
    prev_end = int(now_min) if now_min > 0 else 5 * 60
    for cl in [c for c in CLAUSE_SPLIT.split(low) if c and c.strip()]:
        chs, cl2 = parse_chapters(cl, cfg)
        wins = find_windows(cl2, now_min, prev_end, notes)
        if not wins:
            merge_chapters(general, chs)
            continue
        if len(wins) == 1:
            s, e, a, b = wins[0]
            acts = clean_activities(cl2[:a] + " " + cl2[b:])
            windows.append({"start": s, "end": e, "acts": acts, "chapters": interleave(chs) if chs else None})
            prev_end = e
        else:
            merge_chapters(general, chs)
            texts = _assign_multi(cl2, wins)
            for (s, e, a, b), tx in zip(wins, texts):
                windows.append({"start": s, "end": e, "acts": clean_activities(tx), "chapters": None})
                prev_end = e

    # windows in time order; an earlier window must not run into the next one
    windows.sort(key=lambda w: w["start"])
    for i in range(len(windows) - 1):
        if windows[i]["end"] > windows[i + 1]["start"]:
            notes.append("%s - %s overlaps the next window, so I cut it at %s." % (
                hm(windows[i]["start"]), hm(windows[i]["end"]), hm(windows[i + 1]["start"])))
            windows[i]["end"] = windows[i + 1]["start"]
    windows = [w for w in windows if w["end"] > w["start"]]

    queue = interleave(general)
    if not windows:
        notes.append("I could not find any time window. Write it like: 'from 6 am - 1 pm', 'gym 5-6 pm' or 'from now till 5 pm'.")
        return {"tasks": [], "carry": list(queue), "notes": notes, "blocks": [], "read": []}

    # which window takes the general chapters?
    study_i = None
    if queue:
        for i, w in enumerate(windows):
            if w["chapters"] is None and (not w["acts"] or any(kind_of(a) == "study" for a in w["acts"])):
                study_i = i
                break
        if study_i is None:
            for i, w in enumerate(windows):
                if w["chapters"]:       # no free window: add them after the chapters already given a window
                    w["chapters"] = w["chapters"] + queue
                    queue = []
                    break
        if study_i is None and queue:
            notes.append("You mentioned chapters but gave no window for them, so I carried them over. "
                         "Say something like 'read from now till 5 pm' or 'from 6 am - 1 pm study'.")

    tasks = []
    meals = set()
    read_lines = []
    for i, w in enumerate(windows):
        s, e = w["start"], w["end"]
        if e <= now_min:
            notes.append("%s - %s has already passed, so it was dropped." % (hm(s), hm(e)))
            continue
        if s < now_min:
            s = ceil5(now_min)
            notes.append("Window starting %s was shortened to start now (%s)." % (hm(w["start"]), hm(s)))
        if w["chapters"]:
            q = list(w["chapters"])
            t = _pack_study(s, e, q, cfg, names, explicit=True)
            tasks += t
            if q:
                queue = queue + q
            read_lines.append("%s - %s: study %s" % (hm(w["start"]), hm(w["end"]),
                                                      ", ".join("%s ch %d" % (names[k], n) for k, n in w["chapters"])))
        elif i == study_i:
            tasks += _pack_study(s, e, queue, cfg, names)
            read_lines.append("%s - %s: study (your chapters)" % (hm(w["start"]), hm(w["end"])))
        else:
            tasks += _pack_acts(s, e, w["acts"], cfg, meals)
            read_lines.append("%s - %s: %s" % (hm(w["start"]), hm(w["end"]), ", ".join(w["acts"]) if w["acts"] else "nothing said"))

    # fill the gaps between windows so the timer always says something sensible
    tasks.sort(key=lambda t: t["start"])
    filled = []
    for t in tasks:
        if filled and t["start"] - filled[-1]["end"] >= 15:
            filled.append(_task(filled[-1]["end"], t["start"], "Free time / cook / eat / rest", "free"))
        filled.append(t)
    tasks = filled

    if queue:
        notes.append("Not enough time for: %s. These carry over to the next planning." %
                     ", ".join("%s ch %d" % (names[k], n) for k, n in queue))
    read = []
    if general:
        read.append("Chapters (no time given): " + ", ".join("%s %s" % (names[k], ",".join(str(n) for n in v)) for k, v in general.items()))
    read += read_lines
    return {"tasks": tasks, "carry": list(queue), "notes": notes,
            "blocks": [(w["start"], w["end"], w["acts"]) for w in windows], "read": read}


# -------------------------------------------------------------- pace check ---
def pace_line(cfg, done, today, planned_chapters_today, day_label="Today", planned_ahead=None):
    """done: {subject: [chapter numbers finished]}. Returns a short sentence."""
    try:
        d = dt.date.fromisoformat(cfg["deadline"])
    except ValueError:
        return ""
    days = (d - today).days
    totals = cfg.get("chapters_total", {})
    unset = [k for k, v in totals.items() if v is None]
    if unset:
        return "%d day(s) to your %s target. Set chapters_total in config.json to see the pace you need." % (days, d.strftime("%b %d"))
    left = sum(max(0, totals[k] - len(done.get(k, []))) for k in totals)
    if days <= 0:
        return "Deadline reached: %d chapters still open." % left
    need = left / float(days)
    out = "%d chapters left, %d days to %s: you need %.1f chapters/day. %s's plan has %d." % (
        left, days, d.strftime("%b %d"), need, day_label, planned_chapters_today)
    if planned_ahead is not None:
        out += " Planned on all days so far: %d of %d." % (planned_ahead, left)
    return out


# ------------------------------------------------------------- monitoring ---
def classify(title, exe, cfg):
    """-> (kind, label) with kind in 'ok', 'music', 'youtube', 'distraction'."""
    t = (title or "").lower()
    exe = (exe or "").lower()
    if "youtube" in t:
        if any(k in t for k in cfg["music_keywords"]):
            return "music", "YouTube study music"
        return "youtube", "YouTube"
    if exe in cfg["browsers"] or not exe:
        for k in cfg["distraction_keywords"]:
            if k in t:
                return "distraction", k.title()
        if re.search(r" / x( - |$)", t):
            return "distraction", "X (Twitter)"
    return "ok", ""


# ------------------------------------------------------------- days in the text ---
_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
           "oct": 10, "nov": 11, "dec": 12}
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DAY_RE = re.compile(
    r"(?<![\w:/-])(?:"
    r"(?P<rel>day\s+after\s+tomorrow|tomorrow|tonight|today)"
    r"|(?:(?P<nx>next|this|on|for)\s+)?(?P<wd>monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
    r"|(?P<nx2>next|this|on|for)\s+(?P<wd2>mon|tues?|wed|thu(?:rs?)?|fri|sat|sun)"
    r"|(?:on\s+)?(?P<mon>" + _MON + r")\.?\s+(?P<d1>\d{1,2})(?:st|nd|rd|th)?(?!\s*(?::|-|a\.?m|p\.?m))"
    r"|(?:on\s+)?(?P<d2>\d{1,2})(?:st|nd|rd|th)?\s+(?P<mon2>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
    r"|(?P<m3>\d{1,2})/(?P<d3>\d{1,2})(?!\s*(?:a\.?m|p\.?m|/|\d))"
    r")(?![\w-])", re.I)


def _mark_date(m, today):
    if m.group("rel"):
        rel = re.sub(r"\s+", " ", m.group("rel").lower())
        return today + dt.timedelta(days={"today": 0, "tonight": 0, "tomorrow": 1, "day after tomorrow": 2}[rel])
    if m.group("wd") or m.group("wd2"):
        word = (m.group("wd") or m.group("wd2")).lower()
        wd = [w[:3] for w in _WEEKDAYS].index(word[:3])
        nx = (m.group("nx") or m.group("nx2") or "").lower()
        ahead = (wd - today.weekday()) % 7
        if nx == "next" and ahead == 0:
            ahead = 7
        return today + dt.timedelta(days=ahead)
    try:
        if m.group("mon"):
            mo, dd = _MONTHS[m.group("mon").lower()[:3]], int(m.group("d1"))
        elif m.group("mon2"):
            mo, dd = _MONTHS[m.group("mon2").lower()[:3]], int(m.group("d2"))
        else:
            mo, dd = int(m.group("m3")), int(m.group("d3"))
        d = dt.date(today.year, mo, dd)
        if d < today - dt.timedelta(days=200):
            d = dt.date(today.year + 1, mo, dd)
        return d
    except (ValueError, KeyError):
        return None


def split_days(text, base, today):
    """Cut text at day words ('tomorrow', 'friday', 'oct 20', '10/20') into [(date, text)].
    A day word stays in force until the next one. Text before the first day word belongs to `base`,
    unless the day word says 'on friday' / 'for tomorrow' or ends the sentence, which pulls that
    sentence onto the named day. Past days are dropped with a note."""
    text = re.sub(r"\ba\.\s?m\b\.?", "am", text, flags=re.I)
    text = re.sub(r"\bp\.\s?m\b\.?", "pm", text, flags=re.I)
    notes, pieces, cur = [], [], base
    for sent in re.split(r"(?<=[.;])\s+|\n+", text):
        marks = []
        for m in DAY_RE.finditer(sent):
            d = _mark_date(m, today)
            if d is not None:
                marks.append((m, d))
        if not marks:
            pieces.append((cur, sent))
            continue
        m0, d0 = marks[0]
        tail0 = sent[m0.end(): marks[1][0].start() if len(marks) > 1 else len(sent)]
        forward = m0.group(0).lower().startswith(("on ", "for ", "this ", "next ")) or not re.search(r"[a-z0-9]", tail0)
        head = sent[:m0.start()]
        back, fwd = head, ""
        if forward:
            cons = list(re.finditer(r"\b(?:and|then|also|plus)\b|[,&]", head, re.I))
            if cons:
                back, fwd = head[:cons[-1].start()], head[cons[-1].end():]
            else:
                back, fwd = "", head
        if back.strip(" .,;:-"):
            pieces.append((cur, back))
        if fwd.strip(" .,;:-"):
            pieces.append((d0, fwd))
        for i, (m, d) in enumerate(marks):
            end = marks[i + 1][0].start() if i + 1 < len(marks) else len(sent)
            pieces.append((d, sent[m.end():end]))
            cur = d
    merged = {}
    for d, t in pieces:
        if not t.strip(" .,;:-\n"):
            continue
        if d < today:
            notes.append("%s is in the past, so I skipped that part." % d.strftime("%a %b %d"))
            continue
        merged.setdefault(d, []).append(t.strip())
    return [(d, " ".join(ts)) for d, ts in sorted(merged.items())], list(dict.fromkeys(notes))
