@echo off
cd /d "%~dp0"
rem Starts a SEPARATE test copy: temporary data, its own port (48730), no corner timer, no screen watcher.
rem It cannot touch your real schedule or settings, and your running Focus Planner is not affected.
rem Close this window (or press Ctrl+C) to stop it; the temporary data is deleted.
where py >nul 2>nul && (start "" "http://127.0.0.1:48730/" & py -3 dev_server.py --demo & exit /b)
where python >nul 2>nul && (start "" "http://127.0.0.1:48730/" & python dev_server.py --demo & exit /b)
echo Python was not found.
pause
