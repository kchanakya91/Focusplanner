FOCUS PLANNER
=============
What it does
- Every time it starts (and at login, after install.bat) it opens the planner screen and asks what you want to do today.
- You type your day in your own words. It turns the text into a timeline of tasks with times.
- The timeline is editable: drag a block to move it, drag its bottom edge to change its length, click it to rename,
  change its kind or delete it, or press "Add task". Tasks it lands on slide later; gaps become "Free time".
- Pause / Start: on the planner screen and on the small corner timer (button at its top right).
  Pausing freezes the countdown. When you resume, the rest of the day slides later by the time you were away.
- Small always-on-top timer in the screen corner: current task, time left, next task. Right-click it for more.
- Screen watcher (only during study, work and revise tasks, and not while paused):
    * YouTube with study music words in the window title (lofi, study music, ambient, ...): allowed, with a notice.
    * Other YouTube: you get a 10-minute break notice. After 10 minutes the tab is closed (Ctrl+W).
      A second visit to that task gets a 15-second warning, then it closes. The pop-up has an
      "It is study-related: allow 30 min" button.
    * Social and time-wasting sites (Instagram, Reddit, Netflix, ...): flagged with a pop-up and a beep.
  The watcher reads the title of the window in front and the program running it. It does not take screenshots.

FOCUS PLANNER 2.0 - what is new
The planner now opens on Home and has seven screens (a slim side rail on wide windows, tabs on narrow ones). The planner itself (plain-English plan, timeline, pause / resume, chapters,
carry-over, corner timer, screen watcher) works as before.
- Home       the day at a glance: date, week strip, agenda with a Start focus button, the garden, and
             habit / reading / spending widgets you can use without leaving the screen. "Plan my day" opens the
             plain-English planner.
- Timeline   (was "Today") the full screen: current or next focus block, a big Start / Pause button, the editable timeline,
             today's habits, the book you are reading (+1 / +10 / type a page) and a small garden. Click the
             garden to open it. "Plan my day" (left column) is still where you type your plan. The screen
             watcher moved into the grey pill under the timer: click it for the status and activity list.
- Calendar   a week view of the same schedule the timeline edits. Click a day to open its plan on Today.
- Habits     create, edit and archive habits, pick the days they repeat, tick today. Shows the week.
- Reading    a simple list: title, status (reading / up next / finished), pages or chapters. Separate from
             the course chapter tracker.
- Budget     income and expense entries (date, amount, category, note), edit and delete, a monthly total and
             a spending-by-category breakdown. Money is stored as whole cents. Everything stays on this PC.
- Garden     grows from real progress. A focus block (study, work or revise) that the timer really ran for at
             least half of its planned time = 2 growth. A scheduled habit you tick = 1 growth. Every block and
             every habit-day counts once; refreshing or restarting never adds more, and un-ticking a habit
             takes its growth back. Skipping a block early, pausing through it, or leaving the app closed earns
             nothing. One plot is 48 growth; a full plot starts the next one.
Theme: the moon / sun button switches between warm paper with sage and rust (light) and deep ink blue (dark). It is remembered.
Your old data is untouched. The new modules save to life.json in the same data folder (state.json, config.json
and the logs are not changed by them). "Start fresh" / Reset Focus Planner.bat does not erase life.json.
The planner screen no longer loads Google Fonts, so it makes no outside requests at all.

Testing safely
  "Test Focus Planner (safe copy).bat"   or   py -3 dev_server.py [--demo] [--data-dir FOLDER]
  starts a separate copy on http://127.0.0.1:48730/ with temporary data, no corner window and NO screen watcher.
  It refuses to use the real data folder. Your running app and your data are not affected.
  Automated tests (temporary data only):   py -3 -m unittest discover -s tests -v

Install / run (Windows, Python 3 needed)
1. Double-click install.bat once. It starts Focus Planner at every login.
2. "Run Focus Planner.bat" closes any old copy and starts a fresh one.
3. "Reset Focus Planner.bat" erases the saved plan, left-over chapters, finished counts and logs, then starts.
4. uninstall.bat removes the login shortcut.

Files
  focus_planner.py   corner timer, starts everything
  engine.py          plan, pause, drag rules, screen watcher
  planner_core.py    reads your text and builds the schedule
  life.py            habits, reading, budget, garden and theme (life.json)
  server.py          local web server (127.0.0.1 only)
  dev_server.py      isolated test copy (see "Testing safely")
  tests\             automated tests
  ui\                the planner screen (index.html, app.css, app.js, modules.js)
Saved data lives in %APPDATA%\FocusPlanner (state.json, life.json, config.json, daily logs, error.log).

Settings: %APPDATA%\FocusPlanner\config.json. Copy config.example.json there and edit. You can change
chapter length, break lengths, music words, distraction sites, the deadline and the chapter totals.

CHAPTER TOTALS (optional, used for the pace line)
Subjects you can name in your plan are listed under "subjects" in config.json (the built-in examples are math, history,
biology and writing). To see a pace line, set a deadline and chapter totals, for example:
  "deadline": "2027-03-01", "chapters_total": {"math": 12, "history": 10}

If something goes wrong, look at error.log in the data folder.
