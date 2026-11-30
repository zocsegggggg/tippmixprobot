#define AppName "Football Intelligence AI"
#define AppVersion "0.1.0"
[Setup]
AppId={{4F29F221-B9B7-4683-AE51-D65487D819F5}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\FootballIntelligenceAI
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=fiai\resources\fiai.ico
OutputDir=release
OutputBaseFilename=FootballIntelligenceSetup
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
UninstallDisplayIcon={app}\FootballIntelligence.exe
[Languages]
Name: "hungarian"; MessagesFile: "compiler:Languages\Hungarian.isl"
[Tasks]
Name: "desktopicon"; Description: "Asztali parancsikon"; Flags: unchecked
Name: "autostart"; Description: "Indítás a Windowsba történő bejelentkezéskor"; Flags: unchecked
[Files]
Source: "dist\FootballIntelligence\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\FootballIntelligence.exe"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\FootballIntelligence.exe"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\FootballIntelligence.exe"; Tasks: autostart
[Run]
Filename: "{app}\FootballIntelligence.exe"; Description: "{#AppName} megnyitása"; Flags: nowait postinstall skipifsilent
