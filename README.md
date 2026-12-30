# Focus Planner

Personal planning and project sprints in one app for Windows and iPhone.

## Windows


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

## Projects and sprints

Choose **Projects & sprints** on Home. Create a project and add a sprint, or import a backlog using [the header template](Backlog_Template.csv). Use ISO dates (YYYY-MM-DD), integer sprint numbers starting at one, positive hours and unique issue IDs. Repeat the same start, end and goal for every row of a sprint. Quote comma-separated prerequisite IDs. Review the preview before applying.

- **Today** suggests a ready issue, shows review work and supports check-ins. Schedule a saved issue directly into the personal calendar. Calendar completion does not approve work.
- **Planning** separates team capacity from personal review time. Set goals, leave and working days before committing the sprint. The original issue list and estimates are retained.
- **Board** supports labels, owners, priorities, dependencies, evidence and review. Record outstanding checks explicitly. Acceptance needs a separate review with passing results, a reviewer and a decision note.
- **Review** shows recorded remaining hours. Close explicitly and choose a destination for unfinished items. Assign a retrospective action.
- **Backups** saves a versioned JSON copy of all projects. Restoring replaces all projects. The CSV register and Markdown handoff are reports. Review exports before sharing.

## iPhone and installable web edition

Serve only the contents of the ui directory on a dedicated HTTPS site. The static edition uses browser storage and requires no Python server. In Safari open the hosted site, tap Share, choose Add to Home Screen and enable Open as Web App if offered. Launch the installed app online once to cache its files. Desktop browsers with install support can use the same web edition.

Data stays on each device. There is no automatic cloud sync. Install before entering data. Clearing website data can remove records. Use project JSON backups for transfer. Personal tasks, habits, books, garden and budget are separate from project exports. In the Windows app the new project files are projects-v1.json and projects-v1.previous.json in the existing application data folder. Close the app and back up the folder before an upgrade.

## Sprint tests

Run the existing Python suite and, with Node.js 22 or newer, run `node --test tests/scrum.cjs tests/views.cjs tests/device.cjs`. The JavaScript tests exercise project rules, simulated form handlers and on-device data. Check Windows and iPhone layouts and offline behavior separately on the target devices.
