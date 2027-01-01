#define MyAppName "Lumen Studio"
#define MyAppVersion "2.0.0"
#define MyAppExe "LumenStudio.exe"

[Setup]
AppId={{8C2E1B70-6A41-4E2A-9D55-2F0C7A91B201}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Lumen Studio
DefaultDirName={localappdata}\Programs\Lumen Studio
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=LumenStudio-2.0.0-x64-setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\native\LumenStudio.App\Assets\lumen.ico
UninstallDisplayIcon={app}\{#MyAppExe}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
UsePreviousAppDir=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\LumenStudio-2.0.0-win-x64\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Launch Lumen Studio"; Flags: nowait postinstall skipifsilent
