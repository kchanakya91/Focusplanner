@echo off
cd /d "%~dp0"
rem Erases the saved plan, left-over chapters, finished counts and logs, then opens a clean planner.
where pythonw >nul 2>nul && (start "" pythonw focus_planner.py --fresh & exit /b)
where pyw >nul 2>nul && (start "" pyw focus_planner.py --fresh & exit /b)
echo Python was not found. Run install.bat first.
pause
