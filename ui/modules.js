"use strict";
/* Focus Planner 2.0 screens: navigation, theme, Today side cards, Calendar, Habits, Reading, Budget, Garden.
   app.js (loaded first) owns the planner itself: the state S, the timeline, post(), toast(), ask(), setView(). */

const TABS = ["home", "today", "calendar", "habits", "reading", "budget", "garden"];
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const WD_LETTER = ["M", "T", "W", "T", "F", "S", "S"];
let TAB = "home";
let FULL = null;            // habits, books, budget for the other screens
let WEEK = null;            // the calendar week on screen
let month = null;           // budget month (YYYY-MM), null = this month
let calStart = null;        // Monday of the calendar week on screen
let editHabit = null, editBook = null, editEntry = null;
let pickedBook = null;
let busy = false;
let themeSynced = false;
let renders = 0;

const money = (c) => (c < 0 ? "-" : "") + "$" + Math.trunc(Math.abs(c) / 100).toLocaleString() + "." + pad2(Math.abs(c) % 100);
const monthName = (m) => new Date(+m.slice(0, 4), +m.slice(5) - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
const shortDate = (s) => parseISO(s).toLocaleDateString(undefined, { month: "short", day: "numeric" });
function mondayOf(s) { const wd = (parseISO(s).getDay() + 6) % 7; return addDays(s, -wd); }
function clear(n) { n.textContent = ""; return n; }
const CHECK = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 7.4 5.6 10.5 11.6 3.8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

// ------------------------------------------------------------ talking to the engine
async function lcall(path, body) {
  const j = await post(path, Object.assign({ month }, body || {}));
  if (j.state) { S = j.state; render(false); }
  if (j.full) FULL = j.full;
  if (j.ok === false && j.error) toast(j.error);
  renderPages();
  return j;
}
async function loadFull() {
  const r = await fetch("/api/life" + (month ? "?month=" + month : ""), { cache: "no-store" });
  FULL = await r.json();
  renderPages();
}
async function loadWeek() {
  if (!S) return;
  if (!calStart) calStart = mondayOf(S.today);
  const want = calStart;
  const j = await (await fetch("/api/week?start=" + want, { cache: "no-store" })).json();
  if (want === calStart) { WEEK = j; renderWeek(); }
}

// ------------------------------------------------------------ theme
function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  try { localStorage.setItem("fp.theme", t); } catch (e) { /* private window: the engine still keeps it */ }
  $("icoMoon").hidden = t === "dark"; $("icoSun").hidden = t !== "dark";
  $("themeBtn").setAttribute("aria-label", t === "dark" ? "Switch to light theme" : "Switch to dark theme");
  $("themeBtn").title = t === "dark" ? "Light theme" : "Dark theme";
}
const theme = () => document.documentElement.getAttribute("data-theme");
$("themeBtn").onclick = async () => {
  const t = theme() === "dark" ? "light" : "dark";
  themeSynced = true; applyTheme(t);
  await post("/api/prefs", { theme: t });
};
applyTheme(theme());

// ------------------------------------------------------------ navigation
function route() {
  let t = (location.hash || "#home").slice(1);
  if (!TABS.includes(t)) t = "home";
  TAB = t; document.documentElement.dataset.tab = t;
  document.querySelectorAll(".screen").forEach((s) => { s.hidden = s.dataset.screen !== t; });
  document.querySelectorAll("a[data-tab]").forEach((a) => { if (a.dataset.tab === t) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  closePop(); window.scrollTo(0, 0);
  if (t === "today") onShowToday();
  else if (t === "home") { if (window.homeEnter) window.homeEnter(); }
  else if (t === "calendar") loadWeek();
  else if (t !== "garden") loadFull();
  renderPages();
}
window.addEventListener("hashchange", route);

// called by app.js after every state render
window.onRender = function (force) {
  if (!S) return;
  if (!themeSynced && S.life.prefs.theme) { themeSynced = true; if (S.life.prefs.theme !== theme()) applyTheme(S.life.prefs.theme); }
  renderToday();
  if (TAB === "calendar" && !WEEK) loadWeek();                                   // opened straight onto a page: fetch it now
  else if (["habits", "reading", "budget"].includes(TAB) && !FULL) loadFull();
  if (TAB === "garden") renderGarden();
  renders++;
  const typing = document.activeElement && /^(input|select|textarea)$/i.test(document.activeElement.tagName) && document.activeElement.closest(".screen:not([data-screen=today])");
  if (renders % 6 === 0 && !typing && !document.querySelector("dialog[open]")) {       // keep other screens current (clock, midnight, timer states)
    if (TAB === "calendar") loadWeek();
    else if (["habits", "reading", "budget"].includes(TAB)) loadFull();
  }
};
function renderPages() {
  if (!S) return;
  if (TAB === "habits") renderHabits();
  else if (TAB === "reading") renderBooks();
  else if (TAB === "budget") renderBudget();
  else if (TAB === "garden") renderGarden();
  else if (TAB === "calendar") renderWeek();
}

// ------------------------------------------------------------ garden drawing
const SPECIES = ["tulip", "shrub", "sunflower", "tree", "lavender", "daisy"];
const HEIGHT = { tulip: 46, shrub: 30, sunflower: 56, tree: 64, lavender: 44, daisy: 38 };
const BACK = [0, 1, 2, 3, 4, 5, 6].map((i) => ({ x: 36 + 68 * i, y: 150, s: 0.82 }));
const FRONT = [0, 1, 2, 3, 4].map((i) => ({ x: 76 + 82 * i, y: 196, s: 1 }));
const SPOTS = BACK.concat(FRONT).sort((a, b) => a.x - b.x || a.y - b.y);     // slots fill left to right
const prevStages = {};

function leaf(x, y, rx, ry, rot) { return '<ellipse cx="' + x + '" cy="' + y + '" rx="' + rx + '" ry="' + ry + '" transform="rotate(' + rot + " " + x + " " + y + ')" fill="var(--g-leaf2)"/>'; }
function plantParts(kind, stage) {
  const f = [0.24, 0.52, 0.82, 1][stage - 1], h = HEIGHT[kind] * f;
  let g = "";
  if (kind === "shrub") {
    const r = [5, 10, 14, 16][stage - 1];
    g += '<circle cx="-' + r * 0.7 + '" cy="-' + r * 0.7 + '" r="' + r * 0.8 + '" fill="var(--g-leaf1)"/><circle cx="' + r * 0.7 + '" cy="-' + r * 0.7 + '" r="' + r * 0.8 + '" fill="var(--g-leaf1)"/>' +
         '<circle cx="0" cy="-' + r * 1.1 + '" r="' + r + '" fill="var(--g-leaf2)"/>';
    if (stage === 4) g += [[-9, -14], [6, -20], [11, -10], [-2, -9], [-12, -6]].map((p) => '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="2.6" fill="var(--g-berry)"/>').join("");
    return g;
  }
  if (kind === "tree") {
    g += '<path d="M-3 0 C-2 ' + -h * 0.5 + ' -2 ' + -h * 0.7 + ' -1.5 ' + -h + ' L1.5 ' + -h + ' C2 ' + -h * 0.7 + ' 2 ' + -h * 0.5 + ' 3 0Z" fill="var(--g-trunk)"/>';
    const r = [0, 0, 13, 19][stage - 1];
    if (stage <= 2) g += leaf(-5, -h, 5, 2.6, -30) + leaf(5, -h, 5, 2.6, 30);
    else g += '<circle cx="-9" cy="' + (-h + 2) + '" r="' + r * 0.75 + '" fill="var(--g-leaf1)"/><circle cx="9" cy="' + (-h + 2) + '" r="' + r * 0.75 + '" fill="var(--g-leaf1)"/><circle cx="0" cy="' + (-h - r * 0.5) + '" r="' + r + '" fill="var(--g-leaf2)"/>';
    if (stage === 4) g += [[-9, -h + 4], [8, -h - 6], [2, -h + 8], [-3, -h - 14]].map((p) => '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="2.8" fill="var(--g-b1)"/>').join("");
    return g;
  }
  g += '<path d="M0 0 C1 ' + -h * 0.4 + " -1 " + -h * 0.7 + " 0 " + -h + '" stroke="var(--g-leaf1)" stroke-width="2.4" fill="none" stroke-linecap="round"/>';
  const n = [2, 3, 4, 4][stage - 1];
  for (let i = 0; i < n; i++) { const side = i % 2 ? 1 : -1, yy = -h * (0.2 + 0.18 * i); g += leaf(side * 6 * f + side * 2, yy, 6 * f + 2, 2.6 * f + 1, side * -35); }
  if (stage < 3) return g;
  if (kind === "tulip") g += stage === 3 ? '<ellipse cx="0" cy="' + (-h - 4) + '" rx="4" ry="7" fill="var(--g-b1)" opacity=".85"/>' :
    '<path transform="translate(0 ' + -h + ')" d="M-8 0 C-9 -11 -3 -16 0 -19 C3 -16 9 -11 8 0 C5 5 -5 5 -8 0Z" fill="var(--g-b1)"/><path transform="translate(0 ' + -h + ')" d="M0 -19 C-2 -12 -2 -6 0 2 C2 -6 2 -12 0 -19Z" fill="var(--g-b2)" opacity=".5"/>';
  else if (kind === "sunflower" || kind === "daisy") {
    const petal = kind === "sunflower" ? "var(--g-b2)" : "var(--g-b4)", R = kind === "sunflower" ? 9 : 7, c = kind === "sunflower" ? "var(--g-trunk)" : "var(--g-b2)";
    if (stage === 3) g += '<circle cx="0" cy="' + (-h - 4) + '" r="5" fill="var(--g-leaf1)"/><ellipse cx="0" cy="' + (-h - 8) + '" rx="3" ry="3" fill="' + petal + '"/>';
    else {
      for (let i = 0; i < 10; i++) g += '<ellipse cx="0" cy="' + (-R - 3) + '" rx="3" ry="' + (R * 0.62) + '" transform="translate(0 ' + -h + ") rotate(" + i * 36 + ')" fill="' + petal + '" stroke="var(--g-hill2)" stroke-opacity=".35" stroke-width=".6"/>';
      g += '<circle cx="0" cy="' + -h + '" r="' + (R * 0.5 + 1) + '" fill="' + c + '"/>';
    }
  } else if (kind === "lavender") {
    const spikes = stage === 3 ? [0] : [-7, 0, 7];
    spikes.forEach((dx) => { for (let i = 0; i < (stage === 3 ? 4 : 7); i++) g += '<ellipse cx="' + (dx + (i % 2 ? 1.6 : -1.6)) + '" cy="' + (-h + 2 - i * 4.2) + '" rx="2.4" ry="3.2" fill="var(--g-b3)"/>'; });
    if (stage === 4) g += '<path d="M0 ' + -h * 0.5 + ' L-7 ' + -h + ' M0 ' + -h * 0.5 + ' L7 ' + -h + '" stroke="var(--g-leaf1)" stroke-width="1.6" fill="none"/>';
  }
  return g;
}
function butterfly(x, y, d) {
  return '<g transform="translate(' + x + " " + y + ')"><g class="cloud" style="animation-duration:' + (9 + d) + 's"><ellipse cx="-4" cy="-2" rx="4.5" ry="3" fill="var(--g-b3)"/><ellipse cx="4" cy="-2" rx="4.5" ry="3" fill="var(--g-b1)"/><ellipse cx="-3" cy="2" rx="3" ry="2.4" fill="var(--g-b3)" opacity=".8"/><ellipse cx="3" cy="2" rx="3" ry="2.4" fill="var(--g-b1)" opacity=".8"/><path d="M0 -4V4" stroke="var(--ink)" stroke-width="1"/></g></g>';
}
function gardenSVG(G, key, tall) {
  const id = "gd" + key, T = tall ? 130 : 0;
  const prev = prevStages[key];
  let out = '<svg class="garden" viewBox="0 0 480 ' + (220 + T) + '"' + (tall ? ' preserveAspectRatio="xMidYMax slice"' : "") + ' role="img" aria-label="Your garden: ' + G.filled + " of " + G.plotSize + ' growth steps in this plot">' +
    '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--g-sky1)"/><stop offset="1" stop-color="var(--g-sky2)"/></linearGradient></defs>' +
    '<rect width="480" height="' + (220 + T) + '" fill="url(#' + id + ')"/>' +
    '<g class="stars" fill="var(--g-b4)">' + [[40, 22, 1.3], [120, 60, 1], [210, 18, 1.4], [330, 52, 1], [450, 90, 1.2], [60, 110, 1], [380, 20, 1]].map((p) => '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + p[2] + '"/>').join("") + "</g>" +
    '<circle cx="410" cy="46" r="20" fill="var(--g-sun)"/>' +
    '<g class="cloud" opacity=".75"><ellipse cx="90" cy="46" rx="30" ry="9" fill="var(--g-b4)"/><ellipse cx="112" cy="40" rx="20" ry="8" fill="var(--g-b4)"/></g>' +
    '<g class="cloud" style="animation-duration:80s" opacity=".6"><ellipse cx="280" cy="30" rx="24" ry="7" fill="var(--g-b4)"/><ellipse cx="298" cy="25" rx="15" ry="6" fill="var(--g-b4)"/></g>' +
    '<g transform="translate(0 ' + T + ')"><path d="M0 128 Q110 84 230 122 T480 108 V220 H0Z" fill="var(--g-hill1)"/>' +
    '<path d="M0 158 Q130 124 270 154 T480 144 V220 H0Z" fill="var(--g-hill2)"/>';
  SPOTS.forEach((p, i) => {
    const st = G.stages[i], kind = SPECIES[i % SPECIES.length];
    out += '<g transform="translate(' + p.x + " " + p.y + ") scale(" + p.s + ')"><ellipse cx="0" cy="2" rx="26" ry="7" fill="var(--g-soil)"/><ellipse cx="0" cy="0" rx="20" ry="4.5" fill="var(--g-soil2)"/>';
    if (st === 0) out += '<circle cx="0" cy="-1" r="1.8" fill="var(--g-soil)" opacity=".6"/>';
    else out += '<g class="plant' + (prev && st > prev[i] ? " grew" : "") + '" style="animation-delay:-' + ((i * 1.7) % 6).toFixed(1) + 's">' + plantParts(kind, st) + "</g>";
    out += "</g>";
  });
  for (let b = 0; b < Math.min(G.plots, 4); b++) out += butterfly(70 + b * 95, 70 + (b % 2) * 22, b * 3);
  prevStages[key] = G.stages.slice();
  return out + "</g></svg>";
}

// ------------------------------------------------------------ TODAY side cards
let todaySig = "";
function renderToday() {
  const L = S.life;
  const sig = JSON.stringify([L.habits, L.habitCount, L.reading, L.garden.steps, pickedBook, theme()]);
  if (sig === todaySig) return;
  todaySig = sig;
  // habits
  const ul = clear($("todayHabits"));
  $("habitCount").textContent = L.habits.length ? L.habitsDone + " of " + L.habits.length + " done" : "";
  if (!L.habits.length) {
    const li = el("li", "empty-note");
    li.append(L.habitCount ? "Nothing is planned for today." : "No habits yet. Start with one small thing you do on most days.");
    if (!L.habitCount) { const b = el("button", "btn small", "Add a habit"); b.onclick = () => { goTab("habits"); setTimeout(() => openHabit(null), 50); }; li.append(document.createElement("br"), b); }
    ul.append(li);
  }
  L.habits.forEach((h) => {
    const li = el("li", h.done ? "done" : ""), b = el("button", "tick");
    b.type = "button"; b.setAttribute("role", "checkbox"); b.setAttribute("aria-checked", String(h.done)); b.setAttribute("aria-label", h.name);
    b.innerHTML = CHECK; b.onclick = () => tickHabit(h.id, !h.done);
    li.append(b, el("span", "nm", h.name), el("span", "wk", h.weekDone + "/" + h.weekDue));
    ul.append(li);
  });
  // reading
  const body = clear($("todayReadingBody"));
  if (!L.reading.length) {
    const p = el("p", "empty-note", "Nothing in progress."); const b = el("button", "btn small", "Add a book"); b.onclick = () => openBook(null); p.append(document.createElement("br"), b); body.append(p);
  } else {
    let cur = L.reading.find((b) => b.id === pickedBook) || L.reading[0];
    if (L.reading.length > 1) {
      const sel = el("select", "rd-pick"); sel.setAttribute("aria-label", "Book to update");
      L.reading.forEach((b) => { const o = el("option", null, b.title); o.value = b.id; if (b.id === cur.id) o.selected = true; sel.append(o); });
      sel.onchange = () => { pickedBook = sel.value; try { localStorage.setItem("fp.readPick", pickedBook); } catch (e) { /* ignore */ } todaySig = ""; renderToday(); };
      body.append(sel);
    }
    body.append(el("h3", "rd-title", cur.title), bookProgress(cur), stepper(cur));
  }
  // garden
  const G = L.garden;
  $("gardenToday").textContent = G.today ? "+" + G.today + " today" : (G.steps ? "Nothing new today" : "Plant your first seed");
  $("gardenMini").innerHTML = gardenSVG(G, "mini");
}
try { pickedBook = localStorage.getItem("fp.readPick"); } catch (e) { /* ignore */ }

async function tickHabit(id, done) {
  if (busy) return; busy = true;
  try { await lcall("/api/habit/check", { id, done }); } finally { busy = false; }
}

// ------------------------------------------------------------ reading widgets (shared by Today and Reading)
function unit(b, n) { return (b.kind === "chapters" ? "chapter" : "page") + (n === 1 ? "" : "s"); }
function bookProgress(b) {
  const w = el("div"), pct = b.total ? Math.min(100, Math.round(100 * b.progress / b.total)) : 0;
  const bar = el("div", "bar"), i = document.createElement("i"); i.style.width = pct + "%"; bar.append(i);
  bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-valuenow", String(pct)); bar.setAttribute("aria-valuemin", "0"); bar.setAttribute("aria-valuemax", "100"); bar.setAttribute("aria-label", b.title + " progress");
  const meta = el("div", "rd-meta");
  meta.append(el("span", null, b.total ? b.progress + " of " + b.total + " " + unit(b, b.total) : b.progress + " " + unit(b, b.progress) + " so far"), el("span", null, b.total ? pct + "%" : ""));
  w.append(bar, meta); return w;
}
function stepper(b) {
  const s = el("div", "stepper");
  const dec = el("button", "btn", "\u2212"), inc = el("button", "btn", "+1"), inp = el("input");
  dec.type = inc.type = "button"; dec.setAttribute("aria-label", "One " + unit(b, 1) + " less"); inc.setAttribute("aria-label", "One " + unit(b, 1) + " more");
  inp.type = "number"; inp.min = "0"; inp.value = b.progress; inp.setAttribute("aria-label", "Current " + unit(b, 1));
  dec.onclick = () => lcall("/api/book/progress", { id: b.id, delta: -1 });
  inc.onclick = () => lcall("/api/book/progress", { id: b.id, delta: 1 });
  inp.onchange = () => { if (inp.value !== "") lcall("/api/book/progress", { id: b.id, progress: Number(inp.value) }); };
  s.append(dec, inp, inc);
  if (b.kind === "pages") { const t = el("button", "btn", "+10"); t.type = "button"; t.onclick = () => lcall("/api/book/progress", { id: b.id, delta: 10 }); s.append(t); }
  return s;
}

// ------------------------------------------------------------ CALENDAR
function weekLabel(a) {
  const d1 = parseISO(a), d2 = parseISO(addDays(a, 6));
  const f = (d, y) => d.toLocaleDateString(undefined, y ? { month: "short", day: "numeric", year: "numeric" } : { month: "short", day: "numeric" });
  return f(d1, false) + " \u2013 " + f(d2, true);
}
let weekSig = "";
function renderWeek() {
  if (!WEEK) return;
  const sig = JSON.stringify(WEEK);
  if (sig === weekSig) return;
  weekSig = sig;
  $("calRange").textContent = weekLabel(WEEK.start);
  const box = clear($("weekGrid"));
  WEEK.days.forEach((d, i) => {
    const dd = parseISO(d.date);
    const c = el("article", "wday" + (d.isToday ? " today" : "") + (d.isPast ? " past" : ""));
    c.tabIndex = 0; c.setAttribute("role", "button"); c.dataset.date = d.date;
    c.setAttribute("aria-label", "Open the plan for " + dd.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" }));
    const h = el("div", "wday-h"); h.append(el("b", null, WEEKDAYS[i]), el("span", "n", String(dd.getDate())));
    if (d.isToday) h.append(el("span", "tag", "Today"));
    c.append(h);
    const n = d.tasks.length;
    c.append(el("div", "wday-sum", n ? (d.focusMin ? Math.floor(d.focusMin / 60) + "h " + (d.focusMin % 60) + "m focus \u00b7 " : "") + n + " block" + (n === 1 ? "" : "s") : ""));
    d.tasks.forEach((t) => {
      const b = el("div", "wblk k-" + t.kind + (t.focus ? " focus" : "") + " " + t.state);
      b.append(el("div", "tt", t.title), el("div", "tm", fmtT(t.start) + " \u2013 " + fmtT(t.end)));
      c.append(b);
    });
    if (!n) c.append(el("div", "wday-none", d.isPast ? "Nothing was planned." : "Nothing planned. Click to plan this day."));
    if (d.habits.due) c.append(el("div", "wday-foot", "Habits " + d.habits.done + "/" + d.habits.due));
    const open = () => openDay(d.date);
    c.onclick = open; c.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };
    box.append(c);
  });
}
async function openDay(date) { await setView(date); goTab("today"); }
function moveWeek(to) { calStart = mondayOf(to); weekSig = ""; loadWeek(); }
$("calPrev").onclick = () => moveWeek(addDays(calStart || mondayOf(S.today), -7));
$("calNext").onclick = () => moveWeek(addDays(calStart || mondayOf(S.today), 7));
$("calToday").onclick = () => moveWeek(S.today);
$("calPick").onchange = (e) => { if (e.target.value) moveWeek(e.target.value); };

// ------------------------------------------------------------ HABITS
function dayText(days) { return days.length === 7 ? "Every day" : days.length === 5 && days.join() === "0,1,2,3,4" ? "Weekdays" : days.map((d) => WEEKDAYS[d]).join(" "); }
function habitRow(h, archived) {
  const r = el("div", "hrow" + (archived ? " off" : ""));
  if (archived) r.append(el("span"));
  else {
    const b = el("button", "tick"); b.type = "button"; b.setAttribute("role", "checkbox"); b.setAttribute("aria-checked", String(h.done)); b.setAttribute("aria-label", h.name + ", today");
    b.innerHTML = CHECK;
    if (!h.today) { b.disabled = true; b.title = "Not planned for today"; b.style.opacity = ".35"; b.style.cursor = "default"; }
    b.onclick = () => tickHabit(h.id, !h.done);
    r.append(b);
  }
  const mid = el("div", "mid"); mid.style.minWidth = "0";
  mid.append(el("div", "nm", h.name), el("div", "sub", dayText(h.days) + (archived ? "" : " \u00b7 " + h.weekDone + " of " + h.weekDue + " this week")));
  r.append(mid);
  const dots = el("div", "wdots");
  h.week.forEach((d, i) => {
    const w = el("div", "wd" + (d.planned ? " planned" : "") + (d.done ? " done" : "") + (d.today ? " today" : "") + (d.future ? " future" : ""));
    w.append(document.createElement("i"), el("b", null, WD_LETTER[i])); w.title = WEEKDAYS[i] + (d.done ? ": done" : d.planned ? (d.future ? ": planned" : ": missed") : ": not planned");
    dots.append(w);
  });
  r.append(archived ? el("span") : dots);
  const a = el("div", "acts");
  if (archived) { const b = el("button", "btn small", "Restore"); b.onclick = () => lcall("/api/habit/archive", { id: h.id, archived: false }); a.append(b); }
  else {
    const e = el("button", "btn small", "Edit"), x = el("button", "btn small ghost", "Archive");
    e.onclick = () => openHabit(h); x.onclick = async () => { if (await ask("Archive \u201c" + h.name + "\u201d? It leaves your lists. What it already grew in the garden stays.", "Archive")) lcall("/api/habit/archive", { id: h.id, archived: true }); };
    a.append(e, x);
  }
  r.append(a);
  return r;
}
function renderHabits() {
  if (!FULL) return;
  const H = FULL.habits, list = clear($("habitList"));
  $("habitWeekSum").textContent = H.active.length ? "This week: " + H.weekDone + " of " + H.weekDue : "";
  if (!H.active.length) list.append(el("p", "empty-note", "No habits yet. Add one, then tick it off each day it is planned."));
  H.active.forEach((h) => list.append(habitRow(h, false)));
  $("habitArchivedBox").hidden = !H.archived.length;
  $("archCount").textContent = "(" + H.archived.length + ")";
  const ar = clear($("habitArchived")); H.archived.forEach((h) => ar.append(habitRow(h, true)));
}
function buildDayChips() {
  const box = clear($("hDays"));
  WEEKDAYS.forEach((n, i) => { const l = el("label"), c = el("input"); c.type = "checkbox"; c.value = i; c.checked = true; l.append(c, el("span", null, n)); box.append(l); });
}
function openHabit(h) {
  editHabit = h; buildDayChips();
  $("habitDlgTitle").textContent = h ? "Edit habit" : "New habit";
  $("hName").value = h ? h.name : ""; $("hMsg").textContent = "";
  document.querySelectorAll("#hDays input").forEach((c) => { c.checked = h ? h.days.includes(Number(c.value)) : true; });
  $("habitDlg").showModal(); $("hName").focus();
}
$("habitNew").onclick = () => openHabit(null);
$("habitForm").addEventListener("submit", async (e) => {
  if (e.submitter && e.submitter.value === "cancel") return;
  e.preventDefault();
  const days = [...document.querySelectorAll("#hDays input:checked")].map((c) => Number(c.value));
  const body = { name: $("hName").value, days };
  const j = editHabit ? await lcall("/api/habit/update", Object.assign({ id: editHabit.id }, body)) : await lcall("/api/habit/add", body);
  if (j.ok) $("habitDlg").close(); else $("hMsg").textContent = j.error || "Could not save.";
});

// ------------------------------------------------------------ READING
function renderBooks() {
  if (!FULL) return;
  const box = clear($("bookList"));
  const groups = [["reading", "Reading now"], ["want", "Up next"], ["done", "Finished"]];
  if (!FULL.books.length) box.append(el("p", "empty-note", "Your reading list is empty. Add what you are reading now, or what comes next."));
  groups.forEach(([st, label]) => {
    const items = FULL.books.filter((b) => b.status === st);
    if (!items.length) return;
    box.append(el("h3", "group-h", label));
    items.forEach((b) => {
      const c = el("article", "book");
      c.append(el("span", "status " + b.status, b.status === "want" ? "Up next" : b.status === "done" ? "Finished" : "Reading"), el("h2", null, b.title), bookProgress(b));
      if (b.status !== "done") c.append(stepper(b));
      const a = el("div", "acts"), e = el("button", "btn small", "Edit"), x = el("button", "btn small ghost danger-t", "Remove");
      e.onclick = () => openBook(b);
      x.onclick = async () => { if (await ask("Remove \u201c" + b.title + "\u201d from your list?", "Remove")) lcall("/api/book/delete", { id: b.id }); };
      a.append(e, x); c.append(a); box.append(c);
    });
  });
}
function openBook(b) {
  editBook = b;
  $("bookDlgTitle").textContent = b ? "Edit book" : "Add a book";
  $("bTitle").value = b ? b.title : ""; $("bKind").value = b ? b.kind : "pages"; $("bTotal").value = b && b.total ? b.total : "";
  $("bProgress").value = b ? b.progress : 0; $("bStatus").value = b ? b.status : "reading"; $("bMsg").textContent = "";
  $("bookDlg").showModal(); $("bTitle").focus();
}
$("bookNew").onclick = () => openBook(null);
$("bookForm").addEventListener("submit", async (e) => {
  if (e.submitter && e.submitter.value === "cancel") return;
  e.preventDefault();
  const body = { title: $("bTitle").value, kind: $("bKind").value, total: $("bTotal").value === "" ? null : Number($("bTotal").value),
    progress: Number($("bProgress").value || 0), status: $("bStatus").value };
  const j = editBook ? await lcall("/api/book/update", Object.assign({ id: editBook.id }, body)) : await lcall("/api/book/add", body);
  if (j.ok) { $("bookDlg").close(); if (!editBook && body.status === "reading") { pickedBook = j.id; } } else $("bMsg").textContent = j.error || "Could not save.";
});

// ------------------------------------------------------------ BUDGET
function entryType() { return document.querySelector('input[name="etype"]:checked').value; }
function fillCategories() {
  if (!FULL) return;
  const B = FULL.budget, base = entryType() === "income" ? B.incomeCategories : B.expenseCategories;
  const all = base.concat(B.categories.filter((c) => !base.some((x) => x.toLowerCase() === c.toLowerCase())));
  const dl = clear($("catList")); all.forEach((c) => { const o = document.createElement("option"); o.value = c; dl.append(o); });
}
document.querySelectorAll('input[name="etype"]').forEach((r) => { r.onchange = fillCategories; });
function resetEntryForm() {
  editEntry = null; $("entryTitle").textContent = "Add an entry"; $("eSave").textContent = "Add entry"; $("eCancel").hidden = true;
  $("eAmount").value = ""; $("eNote").value = ""; $("eMsg").textContent = "";
}
function renderBudget() {
  if (!FULL) return;
  const B = FULL.budget;
  month = B.month === (S ? S.today.slice(0, 7) : "") ? null : B.month;
  $("moLabel").textContent = monthName(B.month);
  if (!$("eDate").value) $("eDate").value = S.today;
  fillCategories();
  const t = clear($("totals"));
  [["Income", money(B.incomeCents), "pos"], ["Expenses", money(B.expenseCents), ""], ["Left over", money(B.netCents), B.netCents < 0 ? "neg" : "pos big"]].forEach(([k, v, c]) => {
    const dd = el("dd", c, v); t.append(el("dt", null, k), dd);
  });
  const bd = clear($("breakdown"));
  if (!B.breakdown.length) bd.append(el("p", "empty-note", "No spending recorded this month."));
  B.breakdown.forEach((r) => {
    const row = el("div", "bar-row"), bar = el("div", "bar"), i = document.createElement("i"); i.style.width = r.pct + "%"; bar.append(i);
    row.append(el("span", null, r.category), bar, el("span", "amt", money(r.cents) + " \u00b7 " + r.pct + "%")); bd.append(row);
  });
  const ul = clear($("entryList"));
  if (!B.entries.length) ul.append(el("li", "empty-note", "Nothing recorded in " + monthName(B.month) + "."));
  B.entries.forEach((en) => {
    const li = el("li", "entry"), what = el("div", "what"), inc = en.type === "income";
    what.append(el("b", null, en.category)); if (en.note) what.append(el("small", null, en.note));
    li.append(el("span", "d", shortDate(en.date)), what, el("span", "amt " + (inc ? "pos" : ""), (inc ? "+" : "\u2212") + money(en.cents)));
    const a = el("div", "acts"), e = el("button", "btn small", "Edit"), x = el("button", "btn small ghost danger-t", "Delete");
    e.onclick = () => {
      editEntry = en; $("entryTitle").textContent = "Edit entry"; $("eSave").textContent = "Save changes"; $("eCancel").hidden = false;
      document.querySelector('input[name="etype"][value="' + en.type + '"]').checked = true; fillCategories();
      $("eDate").value = en.date; $("eAmount").value = (Math.trunc(en.cents / 100)) + "." + pad2(en.cents % 100); $("eCat").value = en.category; $("eNote").value = en.note || "";
      $("eMsg").textContent = ""; $("eAmount").focus(); $("entryForm").scrollIntoView({ block: "nearest" });
    };
    x.onclick = async () => { if (await ask("Delete this " + money(en.cents) + " " + en.category.toLowerCase() + " entry? This cannot be undone.", "Delete")) { if (editEntry && editEntry.id === en.id) resetEntryForm(); lcall("/api/budget/delete", { id: en.id }); } };
    a.append(e, x); li.append(a); ul.append(li);
  });
}
$("eCancel").onclick = resetEntryForm;
$("entryForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = { date: $("eDate").value, type: entryType(), amount: $("eAmount").value, category: $("eCat").value, note: $("eNote").value };
  if (body.date) month = body.date.slice(0, 7);
  const j = editEntry ? await lcall("/api/budget/update", Object.assign({ id: editEntry.id }, body)) : await lcall("/api/budget/add", body);
  if (j.ok) { toast(editEntry ? "Entry updated." : "Entry added to " + monthName(body.date.slice(0, 7)) + "."); resetEntryForm(); $("eAmount").focus(); }
  else $("eMsg").textContent = j.error || "Could not save.";
});
const goMonth = (m) => { month = m; resetEntryForm(); loadFull(); };
$("moPrev").onclick = () => goMonth(FULL.budget.prev);
$("moNext").onclick = () => goMonth(FULL.budget.next);
$("moNow").onclick = () => goMonth(null);

// ------------------------------------------------------------ GARDEN
let gardenSig = "";
function renderGarden() {
  if (!S) return;
  const G = S.life.garden, sig = JSON.stringify([G, theme()]);
  if (sig === gardenSig) return;
  gardenSig = sig;
  $("gardenBig").innerHTML = gardenSVG(G, "big");
  $("gardenPlot").textContent = "Plot " + (G.plots + 1) + " \u00b7 " + G.filled + " of " + G.plotSize + " steps";
  const d = clear($("gardenFacts"));
  [["Grown today", "+" + G.today], ["Total growth", String(G.steps)], ["Focus blocks finished", String(G.focus)], ["Habit ticks counted", String(G.habit)], ["Plots completed", String(G.plots)]]
    .forEach(([k, v]) => d.append(el("dt", null, k), el("dd", null, v)));
  const r = clear($("gardenRecent"));
  if (!G.recent.length) r.append(el("li", null, "Nothing yet. Finish a focus block or tick a habit."));
  G.recent.forEach((x) => { const li = el("li"); li.append(el("span", null, x.label + " \u00b7 " + dayName(x.date)), el("span", "plus", "+" + x.w)); r.append(li); });
}

// ------------------------------------------------------------ start
route();
if (S) window.onRender();
