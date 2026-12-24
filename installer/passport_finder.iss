; Inno Setup Script for Passport Photo Finder (Windows Installer + Seamless OTA Upgrade)
; Compiles dist\PassportPhotoFinder\* into dist\installer\PassportPhotoFinder-Setup-<version>.exe

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

#define MyAppName "Passport Photo Finder"
#define MyAppPublisher "Photo Studio Tools"
#define MyAppExeName "PassportPhotoFinder.exe"

[Setup]
AppId={{8E9D2B54-71A3-4C5F-92E1-4F3A7B1C9E20}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Allow installing for current user without admin rights, or all users if admin
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
; Support seamless OTA upgrades while app is running
CloseApplications=yes
RestartApplications=yes
OutputDir=..\dist\installer
OutputBaseFilename=PassportPhotoFinder-Setup-{#MyAppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "..\dist\PassportPhotoFinder\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
