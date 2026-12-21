"use strict";
const $ = (id) => document.getElementById(id);
const HH = 76;                       // pixels per hour on the timeline (same as --hh in app.css)
const KINDS = [["study", "Study"], ["work", "Work"], ["revise", "Revise"], ["gym", "Gym"], ["life", "Meal or life"], ["break", "Break"]];
const KIND_NAME = { study: "Study", work: "Work", revise: "Revise", gym: "Gym", life: "Life", break: "Break", free: "Free" };

let S = null;          // latest state from the engine
let P = null;          // latest preview of the text in the box
let drag = null;
let sig = "";
let viewDate = null;   // null = follow today
let loadedFor = null, loadedRaw = "";
const drafts = {};     // unsent text per day
let planNotes = [];
let scrolled = false;
let pop = { id: null, mode: null };
let previewTimer = null;

// ------------------------------------------------------------ helpers
function fmtT(m) {
  m = Math.floor(m + 1e-6);
  const h = Math.floor(m / 60) % 24, mm = m % 60;
  return ((h % 12) || 12) + ":" + String(mm).padStart(2, "0") + " " + (h < 12 ? "AM" : "PM");
}
function fmtLeft(sec) {
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const p = (n) => String(n).padStart(2, "0");
  return h ? h + ":" + p(m) + ":" + p(s) : p(m) + ":" + p(s);
}
function toHHMM(m) { m = Math.floor(m); return String(Math.floor(m / 60) % 24).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); }
function fromHHMM(s) { const [h, m] = s.split(":").map(Number); return h * 60 + m; }
function snap(m) { return Math.round(m / 5) * 5; }
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 3500);
}
function ask(text, yes) {
  return new Promise((res) => {
    const d = $("confirm"); $("confirmText").textContent = text; $("confirmYes").textContent = yes || "Yes";
    d.returnValue = ""; d.onclose = () => res(d.returnValue === "yes"); d.showModal();
  });
}

// ------------------------------------------------------------ talking to the engine
const curDate = () => viewDate || (S && S.today) || null;
async function post(path, body) {
  const b = Object.assign({ date: curDate(), view: curDate() }, body || {});
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-FP": "1" }, body: JSON.stringify(b) });
  return r.json();
}
async function act(path, body) {
  const j = await post(path, body);
  if (j.state) { S = j.state; render(true); }
  if (j.ok === false && j.error) toast(j.error);
  return j;
}
async function fetchState() {
  const want = viewDate;
  const r = await fetch("/api/state" + (want ? "?date=" + want : ""), { cache: "no-store" });
  const j = await r.json();
  return want === viewDate ? j : null;       // ignore an answer for a day we have already left
}
async function refresh() { const j = await fetchState(); if (j) { S = j; render(true); } }
async function poll() {
  try {
    const j = await fetchState();
    if (j) { S = j; render(false); }
  } catch (e) { $("statePill").textContent = "Reconnecting"; $("statePill").className = "pill"; }
  setTimeout(poll, 1000);
}

// ------------------------------------------------------------ days
const pad2 = (n) => String(n).padStart(2, "0");
function parseISO(s) { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); }
function isoOf(d) { return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); }
function addDays(s, n) { const d = parseISO(s); d.setDate(d.getDate() + n); return isoOf(d); }
function dayName(s, today) {
  today = today || (S && S.today);
  if (s === today) return "Today";
  if (s === addDays(today, 1)) return "Tomorrow";
  if (s === addDays(today, -1)) return "Yesterday";
  return parseISO(s).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}
const dayLower = (s) => { const n = dayName(s); return /^(Today|Tomorrow|Yesterday)$/.test(n) ? n.toLowerCase() : n; };
function stashDraft() {
  if (!loadedFor) return;
  const v = $("planText").value;
  if (v.trim() && v.trim() !== (loadedRaw || "").trim()) drafts[loadedFor] = v; else delete drafts[loadedFor];
}
async function setView(d) {
  if (S && d === S.today) d = null;
  if (d === viewDate) return;
  stashDraft();
  viewDate = d; P = null; planNotes = []; scrolled = false; sig = ""; loadedFor = null;
  closePop(); $("tlScroll").scrollTop = 0;
  await refresh();
}
function renderDays() {
  if (document.activeElement !== $("dayPick")) $("dayPick").value = S.date;
  $("dayToday").disabled = S.date === S.today;
  $("dayTomorrow").disabled = S.date === addDays(S.today, 1);
}
$("dayPrev").onclick = () => setView(addDays(S.date, -1));
$("dayNext").onclick = () => setView(addDays(S.date, 1));
$("dayToday").onclick = () => setView(S.today);
$("dayTomorrow").onclick = () => setView(addDays(S.today, 1));
$("dayPick").onchange = (e) => { if (e.target.value) setView(e.target.value); };

// ------------------------------------------------------------ render
function render(force) {
  if (!S) return;
  if (loadedFor !== S.date) {
    stashDraft();
    loadedFor = S.date; loadedRaw = S.raw || "";
    $("planText").value = drafts[S.date] != null ? drafts[S.date] : (S.raw || "");
    $("planMsg").textContent = ""; planNotes = []; P = null; sig = "";
    updatePlanBtn();
    if (isPreviewing()) queuePreview(0);
  }
  renderDays(); renderNow(); renderRail(); renderComposer();
  const pv = previewing();
  const tasks = pv ? P.tasks : S.tasks;
  const nsig = JSON.stringify([S.date, pv, tasks.map(t => [t.id, t.start, t.end, t.title, t.kind, t.state])]);
  if ((force || nsig !== sig) && !drag) { sig = nsig; renderTimeline(tasks, pv); }
  placeNowLine();
  if (window.onRender) window.onRender(force);
}

function isPreviewing() {
  const txt = $("planText").value.trim();
  return !!txt && !S.isPast && txt !== (S.raw || "").trim();
}
// the preview is shown on the timeline only when the text really plans the day being looked at
function previewing() { return isPreviewing() && !!P && P.base === S.date && P.hasBase; }

function renderNow() {
  const n = $("now"), tb = $("toggleBtn");
  const paused = S.paused;
  n.classList.toggle("paused", paused);
  const pill = $("statePill");
  pill.textContent = !S.todayHasPlan ? "No plan yet" : !S.running ? "Ready to start" : paused ? "Paused" : "Running";
  pill.className = "pill" + (paused ? " pause" : S.running ? " run" : "");
  let label = "Nothing running", title = "Write your plan to begin", clock = "--:--", next = "", pct = 0, color = "var(--muted)";
  if (S.todayHasPlan && !S.running) {
    const f = S.first;
    label = "Today's plan is ready"; title = "Press Start when you sit down to work";
    next = S.nextFocus ? "First focus block: " + S.nextFocus.title + " at " + fmtT(S.nextFocus.start) : (f ? "First up: " + f.title + " at " + fmtT(f.start) : "");
  } else if (S.running && S.current) {
    const t = S.current;
    color = "var(--" + (t.kind || "study") + ")";
    label = (paused ? "Paused. " : "") + (KIND_NAME[t.kind] || "") + "  " + fmtT(t.start) + " to " + fmtT(t.end);
    title = t.title; clock = fmtLeft(S.current.left);
    pct = 100 * (1 - S.current.left / S.current.total);
    next = (!t.enforce && S.nextFocus) ? "Next focus block: " + S.nextFocus.title + " at " + fmtT(S.nextFocus.start) :
      (S.next ? "Next: " + S.next.title + " at " + fmtT(S.next.start) : "Last task of the day");
  } else if (S.running && S.next) {
    label = paused ? "Paused" : "Next task starts in"; title = S.next.title; clock = fmtLeft(S.next.in); next = "At " + fmtT(S.next.start);
    if (S.nextFocus && S.nextFocus.title !== S.next.title) next += ". Next focus block: " + S.nextFocus.title + " at " + fmtT(S.nextFocus.start);
  } else if (S.running) {
    label = "Done"; title = "Day plan complete"; clock = "Well done";
  }
  n.style.setProperty("--c", color);
  n.classList.toggle("idle", clock === "--:--");
  $("nowLabel").textContent = label; $("nowTitle").textContent = title; $("nowClock").textContent = clock === "--:--" ? "00:00" : clock;
  $("nowNext").textContent = next; $("nowFill").style.width = pct + "%";
  tb.disabled = false;
  const showPlay = !S.running || paused;
  $("icoPause").toggleAttribute("hidden", showPlay); $("icoPlay").toggleAttribute("hidden", !showPlay);
  $("toggleText").textContent = !S.todayHasPlan ? "Plan my day" : !S.running ? "Start" : paused ? "Resume" : "Pause";
  const live = S.running && !paused && !!S.current;
  ["extendBtn", "skipBtn"].forEach(i => { $(i).disabled = !live; });
  const cur = S.current;
  $("unfinBtn").disabled = !(live && cur && cur.kind === "study" && cur.subject);
}

function renderRail() {
  const w = $("watch"); let txt = "Off until you start", cls = "";
  const cur = S.current;
  if (S.running && S.paused) { txt = "Paused"; }
  else if (S.running) {
    if (cur && !cur.enforce) { txt = "Not checking during " + (KIND_NAME[cur.kind] || "this").toLowerCase(); }
    else if (!cur) { txt = "No task right now"; }
    else if (!S.status) { txt = "Watching. All good."; cls = "ok"; }
    else if (S.status.startsWith("Study music")) { txt = "Study music is allowed"; cls = "ok"; }
    else if (S.status.startsWith("YouTube break")) { txt = S.status; cls = "warnc"; }
    else if (S.status.startsWith("Flagged")) { txt = S.status; cls = "bad"; }
    else { txt = S.status; cls = "warnc"; }
  }
  w.textContent = txt; w.className = "watch " + cls;
  $("watchBtn").dataset.state = cls; $("watchLong").textContent = txt;
  const st = S.stats, fl = Object.entries(st.flagged || {});
  const dl = $("stats"); dl.textContent = "";
  const rows = [["Study music", st.music_min + " min"], ["YouTube, not music", st.yt_min + " min"], ["Tabs closed", String(st.yt_closed)],
    ["Flagged sites", fl.length ? fl.map(([k, v]) => k + " " + Math.round(v) + " min").join(", ") : "none"]];
  rows.forEach(([a, b]) => { dl.append(el("dt", null, a), el("dd", null, b)); });
  const feed = $("feed"); feed.textContent = "";
  if (!S.alerts.length) feed.append(el("li", "empty", "Nothing yet. Alerts and changes show up here."));
  S.alerts.forEach(a => { const li = el("li"); li.append(el("span", null, a.time), el("div", null, a.text)); feed.append(li); });
}

function renderComposer() {
  const isP = isPreviewing() && !!P && P.base === S.date;
  const label = dayName(S.date), lower = dayLower(S.date);
  const ta = $("planText");
  $("composerTitle").textContent = S.isToday ? "What is the plan for today?" : S.isPast ? "Review: " + label :
    S.date === addDays(S.today, 1) ? "What is the plan for tomorrow?" : "Plan for " + label;
  $("hint").textContent = S.isPast ? "This day is over. You can look at it but not change it." :
    S.isToday ? "Write it the way you would say it. Include your chapters and your time windows. Bath, cooking and meals are added for you. To plan other days too, start that part with \"tomorrow\", \"on friday\" or \"oct 25\"." :
    "Write it the way you would say it. It is saved now and starts by itself that morning. Nothing runs today because of it. You can plan other days in the same text with \"tomorrow\", \"on friday\" or \"oct 25\".";
  ta.readOnly = !!S.isPast; ta.placeholder = S.isToday ? "Example: math 1-2 from now till 5 pm. Gym 5-6 pm. 7:30-10 pm project." :
    "Example: math 1-2 from 6 am to 1 pm. Gym 5-6 pm. 7:30-10 pm project.";
  $("pace").textContent = (isP ? P.pace : S.pace) || "";
  const c = $("carry");
  const showCarry = !!S.carry && !S.isPast;
  c.hidden = !showCarry;
  $("carryText").textContent = showCarry ? "Left over from before: " + S.carry : "";
  const notes = isP ? P.notes : planNotes;
  $("notes").hidden = !notes.length; $("notes").textContent = notes.join("\n");
  const rd = isP ? P.read.slice() : [];
  if (isPreviewing() && P) (P.days || []).filter(x => x.date !== S.date).forEach(x => {
    const n = x.tasks.filter(t => t.kind !== "free").length;
    rd.push(dayName(x.date) + ": " + n + " task" + (n === 1 ? "" : "s") + " planned from your text (open that day to see it)");
  });
  $("read").hidden = !rd.length;
  const ul = $("readList"); ul.textContent = ""; rd.forEach(r => ul.append(el("li", null, r)));
  $("planBtn").hidden = !!S.isPast;
  $("planBtn").textContent = S.isToday ? (S.hasPlan ? "Update plan from this text" : "Start my day") :
    (S.hasPlan ? "Update the plan for " + lower : "Save plan for " + lower);
  const rv = $("review");
  rv.hidden = !S.isPast;
  if (S.isPast) {
    const r = S.review || {}; rv.textContent = "";
    rv.append(el("strong", null, S.hasPlan ? "How " + lower + " went" : "Nothing was planned on this day."));
    if (S.hasPlan) {
      const dl = el("dl");
      [["Tasks run", (r.ran || 0) + " of " + (r.planned || 0)], ["Chapters finished", String(r.chapters_done || 0)],
       ["Chapters missed (carried over)", String(r.chapters_missed || 0)], ["Study music", (r.music_min || 0) + " min"],
       ["YouTube, not music", (r.yt_min || 0) + " min, closed " + (r.yt_closed || 0) + "x"],
       ["Flagged sites", Object.keys(r.flagged || {}).length ? Object.entries(r.flagged).map(([k, v]) => k + " " + Math.round(v) + " min").join(", ") : "none"]
      ].forEach(([a, b]) => dl.append(el("dt", null, a), el("dd", null, b)));
      rv.append(dl);
    }
  }
  $("tlTitle").textContent = /^(Today|Tomorrow|Yesterday)$/.test(label) ? label + " \u00b7 " + parseISO(S.date).toLocaleDateString(undefined, { month: "short", day: "numeric" }) : label;
  $("tlHint").textContent = S.isPast ? "Read only." : isP ? "Preview of your text. Press the button on the left to use it." :
    "Drag a block to move it. Drag its bottom edge to change its length. Click a block to edit.";
  $("addBtn").disabled = !!S.isPast;
  const co = $("carryOverBtn");
  co.hidden = !!S.isPast;
  const movable = S.tasks.filter(t => ["study", "work", "revise"].includes(t.kind) && t.state === "later").length;
  co.disabled = !movable;
  co.textContent = "Move unstarted work to " + dayLower(addDays(S.date, 1));
  $("eraseBtn").hidden = !!S.isPast;
  $("eraseBtn").textContent = S.isToday ? "Erase today's plan" : "Erase the plan for " + lower;
}
function updatePlanBtn() { $("planBtn").disabled = !$("planText").value.trim(); }

// ------------------------------------------------------------ timeline
function rangeFor(tasks) {
  let a = 6, b = 22;
  if (tasks.length) {
    a = Math.floor(Math.min(...tasks.map(t => t.start)) / 60) - 1;
    b = Math.ceil(Math.max(...tasks.map(t => t.end)) / 60) + 1;
  }
  return [Math.max(0, a), Math.min(24, Math.max(b, a + 4))];
}
let tlStart = 6;
function renderTimeline(tasks, preview) {
  const tl = $("tl"); tl.textContent = "";
  const [a, b] = rangeFor(tasks); tlStart = a;
  tl.style.height = (b - a) * HH + "px";
  for (let h = a; h <= b; h++) {
    const l = el("div", "hr"); l.style.top = (h - a) * HH + "px";
    l.append(el("span", null, fmtT(h * 60)));
    tl.append(l);
  }
  if (!tasks.length) {
    const e = el("div", "tl-empty", "Your day will appear here. Write your plan on the left, or press Add task.");
    e.style.position = "absolute"; e.style.inset = "40px 0 auto 0"; tl.append(e);
  }
  tasks.forEach(t => tl.append(blockEl(t, preview)));
  const nl = el("div", "nowline"); nl.id = "nowline"; tl.append(nl);
  if (!scrolled && tasks.length && S.hasPlan) {
    scrolled = true;
    const target = S.isToday ? Math.max(S.clock || tasks[0].start, tasks[0].start) : tasks[0].start;
    $("tlScroll").scrollTop = Math.max(0, (target - a * 60) / 60 * HH - 140);
  }
}
function blockEl(t, preview) {
  const h = Math.max(14, (t.end - t.start) / 60 * HH - 2);
  const b = el("div", "blk k-" + t.kind + (t.state ? " " + t.state : "") + (preview ? " preview" : ""));
  b.style.top = (t.start - tlStart * 60) / 60 * HH + "px"; b.style.height = h + "px";
  b.dataset.id = t.id;
  const movable = !preview && !S.isPast && t.kind !== "free" && t.state === "later";
  const resizable = !preview && !S.isPast && t.kind !== "free" && t.state !== "done";
  if (!movable) b.classList.add("locked");
  b.dataset.movable = movable ? "1" : ""; b.dataset.resizable = resizable ? "1" : "";
  if (h < 34) b.classList.add("tiny");
  const mins = Math.round(t.end - t.start);
  b.append(el("div", "t", (t.state === "done" && S.isToday ? "Done. " : "") + t.title));
  b.append(el("div", "m", fmtT(t.start) + " to " + fmtT(t.end) + "  (" + mins + " min)" + (t.unfinished ? "  carried over" : "")));
  b.append(el("div", "ghost"));
  if (resizable) b.append(el("div", "rs"));
  return b;
}
function placeNowLine() {
  const n = $("nowline"); if (!n || !S) return;
  const y = (S.now - tlStart * 60) / 60 * HH;
  n.style.display = (S.isToday && y >= 0 && y <= $("tl").offsetHeight && S.hasPlan) ? "block" : "none";
  n.style.top = y + "px";
}

// drag to move / resize
$("tl").addEventListener("pointerdown", (e) => {
  const b = e.target.closest(".blk"); if (!b || e.button !== 0 || b.classList.contains("preview")) return;
  const t = S.tasks.find(x => x.id === b.dataset.id); if (!t) return;
  const onEdge = !!e.target.closest(".rs");
  if (onEdge && !b.dataset.resizable) return;
  drag = { b, t, mode: onEdge ? "resize" : "move", y0: e.clientY, moved: false, dm: 0 };
  b.setPointerCapture(e.pointerId);
});
$("tl").addEventListener("pointermove", (e) => {
  if (!drag) return;
  const dy = e.clientY - drag.y0;
  if (!drag.moved && Math.abs(dy) < 5) return;
  if (drag.mode === "move" && !drag.b.dataset.movable) return;
  drag.moved = true; drag.b.classList.add("drag");
  drag.dm = snap(dy / HH * 60);
  const g = drag.b.querySelector(".ghost");
  if (drag.mode === "move") {
    drag.b.style.transform = "translateY(" + drag.dm / 60 * HH + "px)";
    g.textContent = fmtT(drag.t.start + drag.dm);
  } else {
    const dur = Math.max(5, drag.t.end - drag.t.start + drag.dm);
    drag.b.style.height = Math.max(14, dur / 60 * HH - 2) + "px";
    g.textContent = dur + " min, ends " + fmtT(drag.t.start + dur);
  }
});
async function endDrag(e) {
  if (!drag) return;
  const d = drag; drag = null;
  d.b.classList.remove("drag"); d.b.style.transform = "";
  if (!d.moved) { if (!S.isPast) openPop(d.t, d.b); return; }
  if (d.mode === "move") await act("/api/task/move", { id: d.t.id, start: d.t.start + d.dm });
  else await act("/api/task/resize", { id: d.t.id, end: d.t.end + d.dm });
  sig = ""; render(true);
}
$("tl").addEventListener("pointerup", endDrag);
$("tl").addEventListener("pointercancel", () => { drag = null; sig = ""; render(true); });
$("tl").addEventListener("dblclick", (e) => {
  if (e.target.closest(".blk") || S.isPast) return;
  const r = $("tl").getBoundingClientRect();
  const m = snap((e.clientY - r.top) / HH * 60 + tlStart * 60);
  openPop(null, null, m, e.clientX, e.clientY);
});

// ------------------------------------------------------------ edit popover
function buildKinds() {
  const f = $("popKinds");
  KINDS.forEach(([k, n], i) => {
    const l = el("label", "k-" + k); const r = el("input"); r.type = "radio"; r.name = "kind"; r.value = k; if (i === 1) r.checked = true;
    l.append(r, el("span", null, n)); f.append(l);
  });
}
function openPop(t, anchor, startMin, x, y) {
  const p = $("pop");
  pop = { id: t ? t.id : null, task: t };
  $("popTitle").value = t ? t.title : "";
  const start = t ? t.start : (startMin != null ? startMin : (S.isToday ? Math.ceil((S.clock + 5) / 5) * 5 : 9 * 60));
  $("popStart").value = toHHMM(start);
  $("popMin").value = t ? Math.round(t.end - t.start) : 30;
  const kind = t ? t.kind : "work";
  document.querySelectorAll('#popKinds input').forEach(r => { r.checked = r.value === kind; });
  $("popDay").value = S.date; $("popDay").min = S.today; $("popDay").disabled = !!t && t.state !== "later";
  $("popDelete").hidden = !t;
  $("popSave").textContent = t ? "Save" : "Add task";
  const lock = t && (t.kind === "free" || t.state === "done");
  $("popStart").disabled = !!t && (t.state !== "later");
  $("popMin").disabled = !!lock;
  p.hidden = false;
  const r = anchor ? anchor.getBoundingClientRect() : { left: x, right: x, top: y, bottom: y };
  const W = 300, H = p.offsetHeight;
  let left = Math.min(window.innerWidth - W - 12, (anchor ? r.left + 40 : r.left)), top = Math.min(window.innerHeight - H - 12, r.bottom + 6);
  p.style.left = Math.max(12, left) + "px"; p.style.top = Math.max(12, top) + "px";
  $("popTitle").focus();
}
function closePop() { $("pop").hidden = true; pop = { id: null }; }
$("popCancel").onclick = closePop;
$("popForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const title = $("popTitle").value.trim(), kind = document.querySelector('#popKinds input:checked').value;
  const start = fromHHMM($("popStart").value || "09:00"), mins = Number($("popMin").value) || 30;
  const day = $("popDay").value || S.date;
  if (!pop.id) { closePop(); await act("/api/task/add", { title, start, minutes: mins, kind, date: day }); return; }
  const t = pop.task; closePop();
  await act("/api/task/update", { id: t.id, title, kind });
  if (t.state === "later" && day !== S.date) {
    const j = await act("/api/task/send", { id: t.id, to: day, start });
    if (j.ok) {
      if (Math.abs(mins - (t.end - t.start)) >= 1) {
        const sn = await fetch("/api/state?date=" + day).then(r => r.json());
        const moved = sn.tasks.find(x => x.title === title && x.kind === kind);
        if (moved) await act("/api/task/resize", { id: moved.id, end: moved.start + mins, date: day });
      }
      toast("Moved to " + dayName(day) + ".");
    }
    sig = ""; render(true); return;
  }
  if (t.state === "later" && Math.abs(start - t.start) >= 1) await act("/api/task/move", { id: t.id, start });
  if (t.kind !== "free" && t.state !== "done" && Math.abs(mins - (t.end - t.start)) >= 1) {
    const base = (t.state === "later" && Math.abs(start - t.start) >= 1) ? start : t.start;
    await act("/api/task/resize", { id: t.id, end: base + mins });
  }
  sig = ""; render(true);
});
$("popDelete").onclick = async () => { const id = pop.id; closePop(); await act("/api/task/delete", { id }); };
$("addBtn").onclick = () => { const r = $("addBtn").getBoundingClientRect(); openPop(null, null, null, r.left - 240, r.bottom); };
document.addEventListener("pointerdown", (e) => {
  if (!$("pop").hidden && !e.target.closest("#pop") && !e.target.closest(".blk") && e.target.id !== "addBtn") closePop();
  if (!$("menu").hidden && !e.target.closest("#menu") && e.target.id !== "menuBtn") { $("menu").hidden = true; $("menuBtn").setAttribute("aria-expanded", "false"); }
});

// ------------------------------------------------------------ composer
function queuePreview(delay) {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(async () => {
    const text = $("planText").value.trim();
    if (!text) { P = null; sig = ""; if (S) render(true); return; }
    const j = await post("/api/preview", { text });
    if (j.base === curDate() || j.base === (S && S.date)) { P = j; sig = ""; if (S) render(true); }
  }, delay == null ? 450 : delay);
}
$("planText").addEventListener("input", () => { updatePlanBtn(); queuePreview(); $("planMsg").textContent = ""; planNotes = []; });
$("planBtn").onclick = async () => {
  const text = $("planText").value.trim(); if (!text) return;
  const wasToday = S.isToday, asked = S.date;
  const j = await act("/api/plan", { text });
  if (!j.ok) { $("planMsg").textContent = j.error || ""; planNotes = j.notes || []; render(true); return; }
  delete drafts[asked];
  const dates = j.dates || [];
  const others = dates.filter(d => d !== asked).map(d => dayName(d));
  if (!dates.includes(asked)) { planNotes = j.notes || []; await setView(dates[0]); planNotes = j.notes || []; }
  else { loadedFor = null; planNotes = j.notes || []; }
  scrolled = false; P = null; sig = "";
  render(true);
  $("planMsg").textContent = (dates.includes(asked) ? (wasToday ? "Plan started." : "Saved. It starts by itself that morning.") : "Saved for " + dayName(dates[0]) + ".") +
    (others.length && dates.includes(asked) ? " Also planned: " + others.join(", ") + "." : "");
  toast("Planned: " + dates.map(d => dayName(d)).join(", "));
};
$("carryOverBtn").onclick = async () => {
  const to = addDays(S.date, 1);
  const j = await act("/api/carryover", { to });
  toast(j.moved ? "Moved " + j.moved + " task" + (j.moved === 1 ? "" : "s") + " to " + dayLower(to) + "." + (j.left ? " " + j.left + " did not fit." : "") : (j.error || "Nothing to move."));
};
$("carryAdd").onclick = () => {
  const t = $("planText"); t.value = (t.value.trim() ? t.value.trim() + "\n" : "") + S.carry + ". ";
  updatePlanBtn(); queuePreview(0); t.focus();
};
$("carryForget").onclick = () => act("/api/carry/forget");

// ------------------------------------------------------------ controls
$("toggleBtn").onclick = () => {
  if (S && !S.todayHasPlan) { goTab("today"); if (viewDate) setView(S.today); $("planText").scrollIntoView({ block: "center" }); $("planText").focus(); return; }
  act("/api/toggle");
};
$("watchBtn").onclick = () => $("watchDlg").showModal();
$("extendBtn").onclick = () => act("/api/extend", { minutes: 5 });
$("skipBtn").onclick = () => act("/api/skip");
$("unfinBtn").onclick = () => act("/api/unfinished");
$("menuBtn").onclick = () => { const m = $("menu"); m.hidden = !m.hidden; $("menuBtn").setAttribute("aria-expanded", String(!m.hidden)); };
$("eraseBtn").onclick = async () => {
  $("menu").hidden = true;
  const lbl = dayLower(S.date);
  if (await ask(S.isToday ? "Erase today's plan and stop the timer? Your left-over chapters list stays." : "Erase the plan for " + lbl + "?", "Erase plan")) {
    await act("/api/erase"); delete drafts[S.date]; loadedFor = null; P = null; planNotes = []; scrolled = false; sig = ""; render(true); toast(S.isToday ? "Today's plan erased." : "Plan for " + lbl + " erased.");
  }
};
$("freshBtn").onclick = async () => {
  $("menu").hidden = true;
  if (await ask("Start completely fresh? This erases every day's plan (today and the days ahead), the left-over chapters list, finished-chapter counts and logs. Your habits, reading list, budget and garden are kept.", "Erase everything")) {
    viewDate = null; for (const k in drafts) delete drafts[k];
    await act("/api/fresh"); loadedFor = null; P = null; planNotes = []; scrolled = false; sig = ""; await refresh(); toast("Fresh start.");
  }
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closePop(); $("menu").hidden = true; }
  const tag = (e.target.tagName || "").toLowerCase();
  if (e.code === "Space" && document.documentElement.dataset.tab === "today" && !["input", "textarea", "button", "select", "a", "summary"].includes(tag) && !document.querySelector("dialog[open]") && S && S.todayHasPlan) { e.preventDefault(); act("/api/toggle"); }
});

function onShowToday() { scrolled = false; sig = ""; if (S) render(true); }
function goTab(t) { location.hash = "#" + t; }
buildKinds();
poll();
