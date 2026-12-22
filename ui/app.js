"use strict";
const $ = (id) => document.getElementById(id);
const KINDS = [["study", "Study"], ["work", "Work"], ["revise", "Revise"], ["gym", "Gym"], ["life", "Meal or life"], ["break", "Break"]];
const KIND_NAME = { study: "Study", work: "Work", revise: "Revise", gym: "Gym", life: "Life", break: "Break", free: "Free" };

let S = null;          // latest state from the engine
let viewDate = null;
function fmtT(m) {
  m = Math.floor(m + 1e-6);
  const h = Math.floor(m / 60) % 24, mm = m % 60;
  return ((h % 12) || 12) + ":" + String(mm).padStart(2, "0") + " " + (h < 12 ? "AM" : "PM");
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
function goTab(t) { location.hash = "#" + t; }
function summary(rows) { return rows.filter(t => t.done).length + " of " + rows.length + " done"; }
function timeLabel(t) {
  return t.start == null ? "Anytime" : fmtT(t.start) + (t.end == null ? "" : " - " + fmtT(t.end));
}
let version = 0, listKey = "";
async function refresh() {
  const request = ++version;
  try {
    const res = await fetch("/api/state" + (viewDate ? "?date=" + viewDate : ""));
    const next = await res.json();
    if (request !== version) return;
    S = next;
    render(false);
  } catch (error) {
    console.error(error);
    toast("Could not refresh the planner.");
  }
}
function setView(day) {
  viewDate = day === S.today ? null : day;
  return refresh();
}
function render(force) {
  if (S.date !== curDate()) return;
  onShowToday();
  window.onRender(force);
}
function onShowToday() {
  if (!S) return;
  const key = JSON.stringify([S.date, S.tasks]);
  if (key === listKey) return;
  $("taskDate").value = S.date;
  $("listTitle").textContent = parseISO(S.date).toLocaleDateString(undefined, {weekday:"long", month:"long", day:"numeric"});
  $("listSummary").textContent = S.tasks.length ? summary(S.tasks) : "";
  showTasks($("dayList"));
  listKey = key;
}
function showTasks(list) {
  list.replaceChildren();
  if (!S.tasks.length) list.append(el("li", "empty-note", "No tasks yet. Add one with or without a time."));
  const date = S.date;
  for (const task of S.tasks) {
    const row = el("li", "todo");
    const check = el("input");
    check.type = "checkbox";
    check.checked = !!task.done;
    check.setAttribute("aria-label", task.title);
    check.onchange = async () => {
      check.disabled = true;
      try {
        await changeTask({action:"check", date, id:task.id, done:check.checked});
      } catch (error) {
        check.checked = !!task.done;
        toast(error.message);
      } finally { check.disabled = false; }
    };
    const edit = el("button");
    edit.append(el("span", null, task.title), el("small", null, timeLabel(task)));
    edit.onclick = () => editTask(task);
    edit.title = "Edit or move task";
    row.append(check, edit);
    list.append(row);
  }
}
async function changeTask(data) {
  const result = await post("/api/task", data);
  if (!result.ok) throw new Error(result.error || "Could not save task.");
  HOME.weekAt = 0;
  await refresh();
}
let editing, sourceDay;
function editTask(task = null) {
  if (!S) return;
  editing = task;
  sourceDay = S.date;
  $("formTitle").textContent = task ? "Edit task" : "Add task";
  $("taskError").textContent = "";
  $("taskName").value = task?.title || "";
  $("due").value = sourceDay;
  $("starts").value = task?.start == null ? "" : toHHMM(task.start);
  $("ends").value = task?.end == null ? "" : toHHMM(task.end);
  $("category").value = task?.kind || "work";
  $("removeTask").hidden = !task;
  $("taskDialog").showModal();
  $("taskName").focus();
}
KINDS.forEach(([value,label]) => $("category").add(new Option(label,value)));
$("cancelTask").onclick = () => $("taskDialog").close();
$("noTime").onclick = () => { $("starts").value = $("ends").value = ""; };
$("removeTask").onclick = async () => {
  if (!await ask("Delete this task?", "Delete")) return;
  try {
    await changeTask({action:"delete", date:sourceDay, id:editing.id});
    $("taskDialog").close();
  } catch (e) { $("taskError").textContent = e.message; }
};
$("taskForm").onsubmit = async e => {
  e.preventDefault();
  const minutes = id => $(id).value ? fromHHMM($(id).value) : null;
  const to = $("due").value;
  $("saveTask").disabled = true;
  try {
    await changeTask({action:editing ? "edit" : "add", date:sourceDay, to, id:editing?.id,
      title:$("taskName").value, start:minutes("starts"), end:minutes("ends") === 0 ? 1440 : minutes("ends"), kind:$("category").value});
    $("taskDialog").close();
    if (to !== sourceDay) toast("Saved for " + shortDate(to));
  } catch (error) { $("taskError").textContent = error.message; }
  finally { $("saveTask").disabled = false; }
};
$("newTask").onclick = () => editTask();
$("taskDate").onchange = e => { if (e.target.value) setView(e.target.value); };
$("prevDate").onclick = () => setView(addDays(S.date,-1));
$("nextDate").onclick = () => setView(addDays(S.date,1));
$("toToday").onclick = () => setView(S.today);
$("quit").onclick = async () => {
  if (!await ask("Quit Focus Planner in all windows?", "Quit")) return;
  await post("/api/quit");
  clearInterval(sync);
  document.body.replaceChildren(el("p","page","Planner closed. You can close this window."));
  window.close();
};
const sync = setInterval(refresh, 5000);
window.addEventListener("focus", refresh);
refresh();
