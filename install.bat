@echo off
setlocal
set "DIR=%~dps0"
where pythonw >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Installing Python with winget...
  winget install -e --id Python.Python.3.12
  echo.
  echo Python is installed. Close this window and run install.bat once more.
  pause
  exit /b
)
for /f "delims=" %%P in ('where pythonw') do (set "PYW=%%P" & goto :found)
:found
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\FocusPlanner.lnk" >nul 2>nul
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\FocusPlanner.lnk'); $s.TargetPath='%PYW%'; $s.Arguments='%DIR%focus_planner.py'; $s.WorkingDirectory='%DIR%'; $s.Save()"
echo Focus Planner will now start every time you log in.
start "" "%PYW%" "%DIR%focus_planner.py" --restart
pause
