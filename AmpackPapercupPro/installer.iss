; Inno Setup Script for Ampack Papercup Pro
; Professional Seamless Installer (No Admin Rights Required)

#define MyAppName "Ampack Papercup Pro"
#define MyAppShortName "Ampack Papercup Pro"
#define MyAppVersion "1.1.10"
#define MyAppPublisher "Ampack Papercup Pro"
#define MyAppExeName "PaperCupPro.exe"

[Setup]
AppId={{D37F8A21-4991-4D56-A89E-758CE615392B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppShortName}
UsePreviousAppDir=no
CloseApplications=force
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename=Ampack_Papercup_Pro_Setup
SetupIconFile=app_icon.ico
SolidCompression=yes
Compression=lzma2/max
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=PaperCup Manufacturing Costing & Margin Suite

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\PaperCupPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app_icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\app_icon.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent shellexec
