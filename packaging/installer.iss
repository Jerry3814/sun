; 喜悦关怀 · 成就版 —— Inno Setup 6 安装包脚本
; 编译时由 ISCC 传入源目录与输出目录，例如：
;   ISCC.exe /DSourceDir="D:\build\Happiness" /DOutputDir="D:\release" packaging\installer.iss

#ifndef SourceDir
  #define SourceDir "..\release\Happiness"
#endif
#ifndef OutputDir
  #define OutputDir "..\release"
#endif
#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif

#define AppName "喜悦关怀"
#define AppExeName "Happiness.exe"
#define AppPublisher "Happiness"

[Setup]
AppId={{B3313326-EC01-4CC4-B866-B8F3B887F6EB}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppComments=本地离线 AI 关怀陪伴应用（MiniCPM5 + Vosk 语音输入）
DefaultDirName={localappdata}\Programs\Happiness
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=Happiness-Setup-{#AppVersion}
SetupIconFile={#SourceDir}\happiness.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
AllowNoIcons=yes
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName={#AppName}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} 安装程序

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "{#SourceDir}\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\happiness.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\使用说明.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\runtime\llama\*"; DestDir: "{app}\runtime\llama"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceDir}\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; 从旧版升级时清理旧版依赖与 Daughter 模型文件，用户存档在 %APPDATA%\Happiness 不受影响
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\assets\model.safetensors"
Type: files; Name: "{app}\assets\config.json"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
