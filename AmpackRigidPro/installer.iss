; Inno Setup Script for Ampack Rigid Pro
; App-Only Silent In-Place Overwrite (Client DB in %LOCALAPPDATA%\AmpackRigidPro\rigid_pro.db is NEVER touched)

#define MyAppName "Ampack Rigid Pro"
#define MyAppShortName "Ampack Rigid Pro"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "Ampack Solutions"
#define MyAppExeName "RigidPro.exe"

[Setup]
AppId={{E84B6C12-9F23-4A78-B61E-9C4D2E8815A3}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppShortName}
UsePreviousAppDir=yes
CloseApplications=force
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename=Ampack_Rigid_Pro_Setup
SetupIconFile=app_icon.ico
SolidCompression=no
Compression=zip
WizardStyle=modern
PrivilegesRequired=lowest
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion=1.0.1.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoProductName={#MyAppName}
VersionInfoDescription=Ampack Rigid Pro - Injection Moulding Costing & Masters ERP
VersionInfoCopyright=Copyright (c) 2026 Ampack Solutions

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Clean only previous bundled binaries inside install folder; NEVER touch client database folder
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\RigidPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app_icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\app_icon.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent shellexec
