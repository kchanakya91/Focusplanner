# Focus Planner

A calm personal planner for Windows. Write your day in plain English and it becomes an editable timeline with a focus timer. It also has a calendar, habits, a reading list, a budget, and a garden that grows from real progress. Everything stays on your PC.

## Install

1. Open the [Releases](../../releases) page and download **FocusPlanner-Setup.exe**.
2. Run it and follow the steps. No Python needed.
3. Start **Focus Planner** from the Start Menu. The planner opens at `http://127.0.0.1:48722/` and a small timer sits in the screen corner.

Prefer no installer? Download `FocusPlanner-portable.zip`, unzip it, and run `FocusPlanner.exe`.

The first run starts completely empty. Your data lives in `%APPDATA%\FocusPlanner` and is never sent anywhere. Uninstalling keeps that folder; delete it to remove your data.

> Windows may show a "SmartScreen" warning because the installer is not code-signed. Choose **More info, Run anyway**.

## Use

Type your day, for example: `math 1-2 from 9-10:30 am. Gym 5-6 pm. Read 8-9 pm.` Press **Start focus**, drag blocks on the **Timeline** to change them, tick habits, log reading and add expenses from **Home**.

More detail, including the screen watcher and settings, is in [README.txt](README.txt).

## Run from source

Needs Python 3.10+ (standard library only).

```powershell
py -3 focus_planner.py                 # the real app
py -3 dev_server.py --demo             # isolated demo copy on port 48730, temporary data, no watcher
py -3 -m unittest discover -s tests    # tests (temporary data only)
```

## Build the installer

```powershell
pip install pyinstaller pillow
powershell -ExecutionPolicy Bypass -File packaging\build.ps1     # dist\FocusPlanner\FocusPlanner.exe
iscc packaging\FocusPlanner.iss                                  # dist\FocusPlanner-Setup.exe (needs Inno Setup 6)
```

Pushing a tag like `v2.0.0` builds both and publishes a GitHub Release.

## License

MIT. See [LICENSE](LICENSE).
