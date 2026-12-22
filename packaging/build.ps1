# Builds dist\FocusPlanner\FocusPlanner.exe (no Python needed to run it).
# Usage:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Needs Python 3.10+ with:  pip install pyinstaller pillow pywebview==6.2.1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
python packaging\make_icon.py
if ($LASTEXITCODE) { throw "Icon creation failed" }
python -m PyInstaller --noconfirm --clean --windowed --onefile --distpath dist/FocusPlanner --name FocusPlanner `
  --collect-all webview --collect-all pythonnet --collect-all clr_loader --hidden-import clr --add-data "packaging/focusplanner.ico;packaging" `
  --icon packaging\focusplanner.ico --add-data "ui;ui" --add-data "config.example.json;." `
  --hidden-import engine --hidden-import server --hidden-import planner_core --hidden-import life `
  focus_planner.py
if ($LASTEXITCODE) { throw "Build failed" }
Copy-Item -LiteralPath dist/FocusPlanner/FocusPlanner.exe -Destination ./FocusPlanner.exe
Write-Host "Built dist\FocusPlanner\FocusPlanner.exe"
