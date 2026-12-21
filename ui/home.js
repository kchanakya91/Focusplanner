"use strict";
/* Home screen (design preview). Uses the same state, timer and module calls as the other screens:
   S (engine state), lcall() for habit/book/budget changes, act("/api/toggle") for the timer. */

const KIND_ICON = {
  study: '<path d="M12 6.5C10 5 7 4.6 4 5v13c3-.4 6 0 8 1.5 2-1.5 5-1.9 8-1.5V5c-3-.4-6 0-8 1.5ZM12 6.5v13"/>',
  work: '<path d="M4 8h16v11H4zM9 8V5.5h6V8M4 13h16"/>',
  revise: '<path d="M5 12a7 7 0 0 1 12-4.9L19 9M19 4v5h-5M19 12a7 7 0 0 1-12 4.9L5 15M5 20v-5h5"/>',
  gym: '<path d="M3 12h2M19 12h2M5 8v8M8 6v12M16 6v12M19 8v8M8 12h8"/>',
  life: '<path d="M12 20s-7-4.3-7-9.6A4 4 0 0 1 12 8a4 4 0 0 1 7 2.400C19 15.700 12 20 12 20Z"/>',
  break: '<path d="M5 9h11v5a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4zM16 10h1.500a2.500 2.500 0 0 1 0 5H16M8 4v2M12 4v2"/>',
};
const FOCUS_KINDS = ["study", "work", "revise"];
const kindVar = (k) => "var(--" + (KIND_ICON[k] ? k : "free") + ")";
const HOME = { week: null, weekAt: 0, bud: null, steps: null, sig: {} };

const dur = (m) => (m >= 60 ? Math.floor(m / 60) + "h" + (m % 60 ? " " + (m % 60) + "m" : "") : m + " min");
const inText = (sec) => { const m = Math.max(1, Math.round(sec / 60)); return m >= 60 ? "in " + Math.floor(m / 60) + "h " + (m % 60) + "m" : "in " + m + " min"; };
function once(name, sig, fn) { if (HOME.sig[name] !== sig) { HOME.sig[name] = sig; fn(); } }

// ---- data that is not in the state poll
async function homeWeek() {
  try { HOME.week = await (await fetch("/api/week?start=" + S.today, { cache: "no-store" })).json(); HOME.weekAt = Date.now(); renderStrip(); } catch (e) { /* next poll retries */ }
}
async function homeBudget() {
  try { HOME.bud = (await (await fetch("/api/life", { cache: "no-store" })).json()).budget; HOME.sig.spend = null; renderSpend(); } catch (e) { /* next poll retries */ }
}
window.homeEnter = function () {
  if (S && viewDate && viewDate !== S.today) setView(S.today);   // Home is always about today
  HOME.sig = {}; homeBudget();
  if (S) { homeWeek(); renderHome(); }
};

// ---- header and week strip
function renderHead() {
  const d = parseISO(S.today), h = Math.floor(S.clock / 60);
  $("homeKicker").textContent = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  const t = $("homeTitle"); clear(t);
  t.append(el("em", null, d.toLocaleDateString(undefined, { weekday: "long" })), d.toLocaleDateString(undefined, { day: "numeric", month: "long" }));
  const blocks = S.tasks.filter((x) => x.kind !== "free");
  const mins = S.tasks.filter((x) => FOCUS_KINDS.includes(x.kind)).reduce((a, x) => a + (x.end - x.start), 0);
  const L = S.life;
  $("homeSub").textContent = blocks.length
    ? blocks.length + " block" + (blocks.length === 1 ? "" : "s") + " today, " + dur(Math.round(mins)) + " of focus" + (L.habits.length ? " \u00B7 " + L.habitsDone + "/" + L.habits.length + " habits" : "")
    : "A clear day. Tell the planner what you want to get done.";
}
function renderStrip() {
  const box = clear($("weekStrip")), W = HOME.week;
  if (!W) return;
  W.days.forEach((d) => {
    const dt = parseISO(d.date);
    const b = el("button", "wkd" + (d.isToday ? " today" : "") + (d.isPast ? " past" : ""));
    b.type = "button"; b.setAttribute("role", "listitem");
    b.setAttribute("aria-label", dt.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" }) + ", " + d.tasks.length + " blocks");
    const dots = el("span", "dots");
    d.tasks.slice(0, 4).forEach((t) => { const i = document.createElement("i"); i.style.setProperty("--c", kindVar(t.kind)); if (t.state === "done") i.className = "d"; dots.append(i); });
    b.append(el("b", null, dt.toLocaleDateString(undefined, { weekday: "short" })), el("span", "n", String(dt.getDate())), dots);
    b.onclick = () => { setView(d.date); goTab("today"); };
    box.append(b);
  });
}

// ---- focus card + agenda
function renderFocus() {
  const c = S.current, nf = S.nextFocus;
  let kicker, title, meta = "", clock = "--:--", pct = 0, btn = "Start focus", idle = false, playing = false, disabled = false;
  if (!S.todayHasPlan) {
    kicker = "Next focus session"; title = "Nothing planned yet"; meta = "Write the day in plain English and the planner lays it out."; idle = true; btn = "Plan my day";
  } else if (S.running && c) {
    kicker = S.paused ? "Paused" : FOCUS_KINDS.includes(c.kind) ? "In focus now" : "Right now"; title = c.title; clock = fmtLeft(c.left); pct = 100 * (1 - c.left / c.total);
    meta = "Until " + fmtT(c.end) + (S.next ? " \u00B7 then " + S.next.title : ""); btn = S.paused ? "Resume" : "Pause"; playing = !S.paused;
  } else if (S.running) {
    kicker = "Between blocks"; title = S.next ? S.next.title : "Day complete"; meta = S.next ? "Starts at " + fmtT(S.next.start) : "Nothing else is planned."; clock = S.next ? fmtLeft(S.next.in) : "--:--"; btn = "Pause"; playing = true;
  } else {
    const n = nf || (S.first ? { title: S.first.title, start: S.first.start, in: Math.max(0, (S.first.start - S.now) * 60) } : null);
    kicker = "Next focus session"; title = n ? n.title : "Day complete"; idle = !n;
    meta = n ? fmtT(n.start) + (n.in > 0 ? " \u00B7 " + inText(n.in) : " \u00B7 now") : "Nothing else is planned.";
    clock = n ? fmtLeft(Math.max(0, n.in)) : "--:--"; disabled = false;
  }
  $("focusKicker").textContent = kicker; $("focusTitle").textContent = title; $("focusMeta").textContent = meta;
  $("focusClock").textContent = clock; $("focusClock").classList.toggle("idle", idle);
  $("focusFill").style.width = pct + "%";
  $("homeStartText").textContent = btn; $("hPlay").hidden = playing; $("hPause").hidden = !playing;
  $("homeStart").classList.toggle("rust", !playing);
  $("homeStart").disabled = disabled;
}
function blockIcon(kind) {
  const s = el("span", "ic"); s.style.setProperty("--c", kindVar(kind));
  s.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">' + (KIND_ICON[kind] || '<circle cx="12" cy="12" r="6"/>') + "</svg>"; return s;
}
function renderBlocks() {
  const ol = clear($("blockList")), ts = S.isToday ? S.tasks.filter((t) => t.kind !== "free") : [];
  $("agendaCount").textContent = ts.length ? ts.filter((t) => t.state === "done").length + " of " + ts.length + " done" : "";
  if (!ts.length) {
    const li = el("li", "agenda-empty");
    li.innerHTML = '<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M32 58V24"/><path d="M32 42c-10 .5-15-4.500-15.500-13 9-.5 15 3.500 15.500 13Z"/><path d="M32 32c.4-9.500 6-14.500 16-14 .4 9.500-5.500 14.500-16 14Z"/></svg>';
    li.append(el("p", null, "Nothing on the agenda. Press \u201CPlan my day\u201D and write what you need to do, like \u201Cmath 9-10:30, gym at 5\u201D."));
    ol.append(li); return;
  }
  ts.forEach((t) => {
    const fk = FOCUS_KINDS.includes(t.kind);
    const li = el("li", "brow" + (fk ? " focus-row" : "") + (t.state === "done" ? " is-done" : "") + (t.state === "now" ? " is-now" : "") + (!fk && t.state !== "now" ? " quiet" : ""));
    const ti = el("div", "ti"), b = el("b", null, t.title); ti.append(b);
    if (t.subject || t.chapter) ti.append(el("small", null, [t.subject, t.chapter ? "chapter " + t.chapter : ""].filter(Boolean).join(" \u00B7 ")));
    const st = el("span", "st"); st.innerHTML = '<svg viewBox="0 0 14 14"><path d="M2.5 7.4 5.6 10.5 11.6 3.8" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    li.append(el("span", "tm", fmtT(t.start).replace(" ", "\u00A0")), blockIcon(t.kind), ti, el("span", "du", dur(Math.round(t.end - t.start))), st);
    ol.append(li);
  });
  const now = ol.querySelector(".is-now");
  if (now) ol.scrollTop = Math.max(0, now.offsetTop - ol.offsetTop - 8);
}

// ---- garden
function renderGardenCard() {
  const G = S.life.garden;
  once("garden", JSON.stringify([G.stages, G.steps, theme()]), () => {
    $("homeGarden").innerHTML = gardenSVG(G, "home", true);
    if (HOME.steps != null && G.steps > HOME.steps) {
      const g = $("gain"); g.textContent = "+" + (G.steps - HOME.steps) + " growth"; g.classList.remove("show"); void g.offsetWidth; g.classList.add("show");
    }
    HOME.steps = G.steps;
  });
  $("homeGardenToday").textContent = G.today ? "+" + G.today + " today" : "";
  const into = G.steps % 48, plot = Math.floor(G.steps / 48) + 1;
  $("gcFill").style.width = Math.round(100 * (G.filled != null ? G.filled / 12 : into / 48)) + "%";
  $("gcText").textContent = G.steps
    ? "Plot " + plot + " \u00B7 " + into + " of 48 \u00B7 focus block +2, habit +1"
    : "Finish a focus block or check a habit and the first seed sprouts.";
}

// ---- widgets
function renderHabitsW() {
  const L = S.life;
  once("habits", JSON.stringify([L.habits, L.habitCount]), () => {
    const ul = clear($("homeHabits"));
    $("wHabitCount").textContent = L.habits.length ? L.habitsDone + " of " + L.habits.length : "";
    if (!L.habits.length) {
      const li = el("li", "empty-note", L.habitCount ? "Nothing is planned for today." : "No habits yet. Pick one small thing you do most days.");
      ul.append(li); return;
    }
    L.habits.forEach((h) => {
      const li = el("li", h.done ? "done" : ""), b = el("button", "tick");
      b.type = "button"; b.setAttribute("role", "checkbox"); b.setAttribute("aria-checked", String(h.done)); b.setAttribute("aria-label", h.name);
      b.innerHTML = CHECK; b.onclick = () => tickHabit(h.id, !h.done);
      li.append(b, el("span", "nm", h.name), el("span", "wk", h.weekDone + "/" + h.weekDue)); ul.append(li);
    });
  });
}
function renderReadingW() {
  const L = S.life;
  once("reading", JSON.stringify([L.reading, pickedBook]), () => {
    const box = clear($("homeReading"));
    if (!L.reading.length) { const b = el("button", "btn small", "Add a book"); b.onclick = () => { goTab("reading"); setTimeout(() => openBook(null), 60); }; box.append(el("p", "empty-note", "Nothing in progress."), b); return; }
    const cur = L.reading.find((b) => b.id === pickedBook) || L.reading[0];
    if (L.reading.length > 1) {
      const sel = el("select", "rd-pick"); sel.setAttribute("aria-label", "Book to update");
      L.reading.forEach((b) => { const o = el("option", null, b.title); o.value = b.id; if (b.id === cur.id) o.selected = true; sel.append(o); });
      sel.onchange = () => { pickedBook = sel.value; try { localStorage.setItem("fp.readPick", pickedBook); } catch (e) { /* ignore */ } HOME.sig.reading = null; renderReadingW(); };
      box.append(sel);
    }
    box.append(el("h3", "rd-title", cur.title), bookProgress(cur), stepper(cur));
  });
}
function renderSpend() {
  const B = HOME.bud; if (!B) return;
  once("spend", JSON.stringify([B.month, B.expenseCents, B.incomeCents, B.expenseCategories]), () => {
    $("spendTotal").textContent = money(B.expenseCents);
    $("wSpendMonth").textContent = monthName(B.month).split(" ")[0];
    $("spendSub").textContent = B.incomeCents ? "spent \u00B7 " + money(B.incomeCents - B.expenseCents) + " left of income" : "spent this month";
    const sel = $("qeCat"), keep = sel.value;
    if (!sel.options.length) B.expenseCategories.forEach((c) => { const o = el("option", null, c); o.value = c; sel.append(o); });
    if (keep) sel.value = keep;
  });
}
$("quickExpense").addEventListener("submit", async (e) => {
  e.preventDefault();
  const amt = $("qeAmount").value.trim().replace(/^\$\s*/, ""), msg = $("qeMsg");
  msg.textContent = "";
  if (!amt) { msg.textContent = "Enter an amount, like 12.50."; $("qeAmount").focus(); return; }
  const j = await lcall("/api/budget/add", { date: S.today, type: "expense", amount: amt, category: $("qeCat").value, note: "" });
  if (j.ok === false) { msg.textContent = j.error || "That did not save."; return; }
  $("qeAmount").value = ""; toast("Added " + money(Math.round(parseFloat(amt) * 100)) + " to " + $("qeCat").value + ".");
  homeBudget();
});

// ---- buttons
$("homePlan").onclick = () => { goTab("today"); if (viewDate) setView(S.today); setTimeout(() => { $("planText").scrollIntoView({ block: "center" }); $("planText").focus(); }, 80); };
$("homeStart").onclick = () => {
  if (!S.todayHasPlan) { $("homePlan").onclick(); return; }
  act("/api/toggle");
};

function renderHome() {
  if (!S || TAB !== "home") return;
  if (!S.isToday) return;
  once("head", JSON.stringify([S.today, S.tasks.length, S.life.habitsDone, Math.floor(S.clock / 30)]), renderHead);
  renderFocus();
  once("blocks", JSON.stringify([S.tasks, S.running, S.today]), renderBlocks);
  renderGardenCard(); renderHabitsW(); renderReadingW(); renderSpend();
  if (!HOME.week || Date.now() - HOME.weekAt > 15000 || HOME.sig.weekKey !== JSON.stringify(S.tasks.map((t) => t.state))) { HOME.sig.weekKey = JSON.stringify(S.tasks.map((t) => t.state)); homeWeek(); }
}
const _prevRender = window.onRender;
window.onRender = function (force) { _prevRender(force); renderHome(); };
homeBudget();
if (S) renderHome();
