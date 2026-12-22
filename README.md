# Focus Planner for Windows


Run FocusPlanner.exe from a permanent folder. The portable build is a
single Windows executable. It needs Microsoft Edge WebView2 Runtime.
To pin it, right-click FocusPlanner.exe in Explorer and choose Pin to taskbar
(under Show more options on some Windows versions). Retire any old planner
shortcut that opens the browser. If you already have an older version running, quit it from
its corner menu before opening this version. Your existing files stay in
%APPDATA%\FocusPlanner. Back up that folder before switching versions.
Do not use an older timer-based release to edit lists with optional times.

Home shows today's tasks. Choose a day in Calendar or Tasks and press Add task.
Enter a name and date. Both times are optional. Check the box to finish a task.
Click the name to change its date, time or category, or to delete it.
An unchecked task stays open on its original day, including past days.
The garden grows two steps per checked task and one per scheduled habit.
Older credited blocks keep their original growth.

Closing the window or choosing Quit app stops the local server. There is no countdown, corner window or screen watcher.

## Development

Install pywebview==6.2.1 and run with Python 3.12 using `python focus_planner.py`. Use `python dev_server.py --demo` for temporary sample data at http://127.0.0.1:48730/. Run `python -m unittest discover -s tests` for backend tests. The optional `python tests/browser_smoke.py` uses Playwright and installed Edge with temporary data. Build with PyInstaller and Pillow using `packaging/build.ps1`.
