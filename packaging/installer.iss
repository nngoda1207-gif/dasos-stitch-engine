; Inno Setup script for DASOS Digitizer. Build with ISCC.exe after the PyInstaller build:
;   ISCC.exe packaging\installer.iss
; Targets 64-bit Windows 10 version 22H2 (build 19045) and Windows 11.

#define AppName "DASOS Digitizer"
#define AppVersion "0.3.0"
#define AppPublisher "DASOS"
#define AppExe "DASOS.exe"

[Setup]
AppId={{6F1D2C8E-3B7A-4E4F-9C55-DA505D150001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\DASOS Digitizer
DefaultGroupName=DASOS Digitizer
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=DASOS-Digitizer-Setup-{#AppVersion}-win64
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045
PrivilegesRequired=admin
LicenseFile=..\licences\NOTICE.txt
UninstallDisplayIcon={app}\{#AppExe}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
; The whole one-folder bundle, including the Qt DLLs as separate files and the licence texts.
Source: "..\dist\DASOS\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
; The licence and notice files sit beside the executable, where users look for them.
Source: "..\licences\*"; DestDir: "{app}\licences"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\DASOS Digitizer"; Filename: "{app}\{#AppExe}"
Name: "{group}\Licences and notices"; Filename: "{app}\licences\NOTICE.txt"
Name: "{group}\Uninstall DASOS Digitizer"; Filename: "{uninstallexe}"
Name: "{autodesktop}\DASOS Digitizer"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; Confirms the installed application can start its core path before the installer finishes.
Filename: "{app}\{#AppExe}"; Parameters: "--smoke --smoke-log ""{app}\smoke-install.txt"""; Flags: runhidden waituntilterminated; StatusMsg: "Checking installation..."
