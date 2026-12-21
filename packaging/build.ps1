# Builds dist\FocusPlanner\FocusPlanner.exe (no Python needed to run it).
# Usage:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Needs Python 3.10+ with:  pip install pyinstaller pillow
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
python packaging\make_icon.py
python -m PyInstaller --noconfirm --clean --windowed --onedir --name FocusPlanner `
  --icon packaging\focusplanner.ico --add-data "ui;ui" --add-data "config.example.json;." `
  --hidden-import engine --hidden-import server --hidden-import planner_core --hidden-import life `
  focus_planner.py
Write-Host "Built dist\FocusPlanner\FocusPlanner.exe"
