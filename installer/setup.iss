#define AppName "Abyssal Lapidary Model Exporter"
#ifndef AppExe
  #define AppExe "..\build\AbyssalLapidaryModelExporter.exe"
#endif
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{0A0BE0A9-9571-4D19-92DF-A4F691A100C0}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Kairi
AppPublisherURL=https://github.com/Kairi-lol/Abyssal-Lapidary-Model-Exporter
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\build
OutputBaseFilename=AbyssalLapidaryModelExporter-setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\AbyssalLapidaryModelExporter.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"; Flags: unchecked

[Files]
Source: "{#AppExe}"; DestDir: "{app}"; DestName: "AbyssalLapidaryModelExporter.exe"; Flags: ignoreversion
Source: "installed.txt"; DestDir: "{app}"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\AbyssalLapidaryModelExporter.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\AbyssalLapidaryModelExporter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AbyssalLapidaryModelExporter.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\AbyssalLapidaryModelExporter"
