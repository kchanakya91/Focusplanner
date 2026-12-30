"use strict";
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
  t.append(el("em", null, d.toLocaleDateString(undefined, { weekday: "long" })), " " + d.toLocaleDateString(undefined, { day: "numeric", month: "long" }));
  const blocks = S.tasks.filter((x) => x.kind !== "free");
  $("homeSub").textContent = blocks.length ? summary(blocks) : "A clear day. Add a task whenever you like.";
}
function renderStrip() {
  const box = clear($("weekStrip")), W = HOME.week;
  if (!W) return;
  W.days.forEach((d) => {
    const dt = parseISO(d.date);
    const b = el("button", "wkd" + (d.isToday ? " today" : "") + (d.isPast ? " past" : ""));
    b.type = "button"; b.setAttribute("role", "listitem");
    b.setAttribute("aria-label", dt.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" }) + ", " + d.tasks.length + " tasks");
    const dots = el("span", "dots");
    d.tasks.slice(0, 4).forEach((t) => { const i = document.createElement("i"); i.style.setProperty("--c", kindVar(t.kind)); if (t.state === "done") i.className = "d"; dots.append(i); });
    b.append(el("b", null, dt.toLocaleDateString(undefined, { weekday: "short" })), el("span", "n", String(dt.getDate())), dots);
    b.onclick = () => openDay(d.date);
    box.append(b);
  });
}

function renderBlocks() {
  $("agendaCount").textContent = S.tasks.length ? summary(S.tasks) : "";
  showTasks($("blockList"));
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
  const into = G.filled, plot = G.plots + 1;
  $("gcFill").style.width = Math.round(100 * (G.filled != null ? G.filled / 48 : into / 48)) + "%";
  $("gcText").textContent = G.steps
    ? "Plot " + plot + " \u00B7 " + into + " of 48 \u00B7 task +2, habit +1"
    : "Finish a task or check a habit and the first seed sprouts.";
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
$("homePlan").onclick = () => editTask();

function renderHome() {
  if (!S || TAB !== "home") return;
  if (!S.isToday) return;
  once("head", JSON.stringify([S.today, S.tasks, S.life.habitsDone, Math.floor(S.clock / 30)]), renderHead);

  once("blocks", JSON.stringify([S.tasks, S.today]), renderBlocks);
  renderGardenCard(); renderHabitsW(); renderReadingW(); renderSpend();
  if (!HOME.week || Date.now() - HOME.weekAt > 15000 || HOME.sig.weekKey !== JSON.stringify(S.tasks.map((t) => t.state))) { HOME.sig.weekKey = JSON.stringify(S.tasks.map((t) => t.state)); homeWeek(); }
}
const _prevRender = window.onRender;
window.onRender = function (force) { _prevRender(force); renderHome(); };
homeBudget();
if (S) renderHome();
