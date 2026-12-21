; Inno Setup script. Build:  iscc /DAppVersion=2.0.0 packaging\FocusPlanner.iss   (run after packaging\build.ps1)
#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif
[Setup]
AppId={{6B1E2C0E-7C5B-4B8E-9E2F-4F0C6A1D2B35}
AppName=Focus Planner
AppVersion={#AppVersion}
AppPublisher=Focus Planner
DefaultDirName={autopf}\Focus Planner
DefaultGroupName=Focus Planner
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=FocusPlanner-Setup
SetupIconFile=focusplanner.ico
UninstallDisplayIcon={app}\FocusPlanner.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "startup"; Description: "Start Focus Planner when I sign in to Windows"; Flags: unchecked

[Files]
Source: "..\dist\FocusPlanner\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Focus Planner"; Filename: "{app}\FocusPlanner.exe"
Name: "{group}\Uninstall Focus Planner"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Focus Planner"; Filename: "{app}\FocusPlanner.exe"; Tasks: desktopicon
Name: "{userstartup}\Focus Planner"; Filename: "{app}\FocusPlanner.exe"; Tasks: startup

[Run]
Filename: "{app}\FocusPlanner.exe"; Description: "Start Focus Planner"; Flags: nowait postinstall skipifsilent

