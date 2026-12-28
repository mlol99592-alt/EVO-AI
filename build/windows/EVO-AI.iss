#ifndef AppVersion
  #define AppVersion GetEnv("EVO_AI_APP_VERSION")
#endif
#ifndef BundleDir
  #define BundleDir GetEnv("EVO_AI_BUNDLE_DIR")
#endif
#ifndef OutputDir
  #define OutputDir GetEnv("EVO_AI_OUTPUT_DIR")
#endif
#ifndef ProjectRoot
  #define ProjectRoot GetEnv("EVO_AI_PROJECT_ROOT")
#endif

[Setup]
AppId={{1F4F30F6-0C3D-4E59-9135-10D1E2BC3D16}
AppName=EVO AI
AppVersion={#AppVersion}
AppPublisher=EVO AI Project
VersionInfoVersion={#AppVersion}
VersionInfoCompany=EVO AI Project
VersionInfoDescription=EVO AI local AI assistant installer
DefaultDirName={localappdata}\Programs\EVO AI
DefaultGroupName=EVO AI
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableWelcomePage=yes
DisableReadyPage=no
UsePreviousTasks=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
OutputDir={#OutputDir}
OutputBaseFilename=EVO-AI-Setup
SetupIconFile={#ProjectRoot}\assets\evo-ai.ico
UninstallDisplayIcon={app}\EVO AI.exe
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
Uninstallable=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\EVO AI"; Filename: "{app}\EVO AI.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\EVO AI"; Filename: "{app}\EVO AI.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\EVO AI.exe"; Description: "Launch EVO AI"; Flags: postinstall nowait skipifsilent
