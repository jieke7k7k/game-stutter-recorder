; 游戏卡顿记录 v1.5.0 安装程序（Inno Setup 6）
; 中文向导；装到 Program Files；开始菜单 + 可选桌面快捷方式；
; Windows“已安装的应用”里有标准卸载入口（unins000.exe）。
; 注意：程序未签名，首次运行 SmartScreen 仍会出现一次（点“更多信息”→“仍要运行”）。
; 本脚本只做打包定义，不改程序逻辑；构建须在 Windows + Inno Setup 下进行。
#define MyAppName "游戏卡顿记录"
#define MyAppVersion "1.5.0"
#define MyAppExeName "GameStutterRecorder.exe"

[Setup]
AppId={{A3F2C1D4-7E5A-4B2C-9D8E-1F6A5B4C3D21}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=小马
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputBaseFilename=GameStutterRecorder-Setup-1.5.0
Compression=lzma
SolidCompression=yes
WizardStyle=modern
LanguageDetectionMethod=locale
PrivilegesRequired=admin
; 提权安装：管理员权限是录制温度与硬盘数据的前提（程序本身首次运行也会问一次）。

[Languages]
; ChineseSimp.isl 是 Inno Setup 6 自带的语言文件，存在安装目录下
; <Inno Setup 安装目录>\Languages\ChineseSimp.isl；"compiler:" 前缀
; 就是指 Inno Setup 的编译器安装目录，构建时由编译器解析。
; 注意：不要把 .isl 文件拷进仓库，用编译器自带的。
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimp.isl"

[Files]
; 只装主程序一个文件。PresentMon.exe / LhmWrapper.exe 不在 dist 里：
; CI 用 --onefile --add-data 把它们打进了 GameStutterRecorder.exe，
; 运行时从 PyInstaller 解包目录（_MEIPASS）取，不用单独装；
; 旧版这里写了 ..\dist\PresentMon.exe / LhmWrapper.exe，文件根本
; 不存在，编译会直接失败，已删。
Source: "..\dist\GameStutterRecorder.exe"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
; Records（记录与报告）由安装程序建好，并给普通用户写权限：
; 程序装在 Program Files 下，默认只有管理员能写；不给权限的话，
; 普通权限运行会在写第一条记录时就失败。选这条路，不走“写不进
; 就换到用户目录”的回落——记录统一留在程序旁边，好找、好备份。
Name: "{app}\Records"; Permissions: users-modify

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; 标准卸载也要清 WinRing0 服务，条件与程序内置卸载一致：只有
; lhm_driver_installed.txt 标记存在时才清（标记 = 确实是本程序装
; 的驱动）；无标记时不碰，免得拆别的软件共用的驱动。
Filename: "{sys}\sc.exe"; Parameters: "stop WinRing0"; Flags: runhidden; Check: DriverInstalled
Filename: "{sys}\sc.exe"; Parameters: "delete WinRing0"; Flags: runhidden; Check: DriverInstalled

[Code]
function DriverInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\lhm_driver_installed.txt'));
end;

[UninstallDelete]
; 卸载收尾：删单实例锁文件与注册表键（只删本程序自己的键）。
; Records（记录与报告）默认保留，不删；用户要清干净用程序内置卸载的“全部删除”。
Type: files; Name: "{%TEMP}\GameStutterRecorder.lock"
Type: files; Name: "{%TEMP}\GameStutterRecorder-uninstall.bat"
Type: files; Name: "{app}\lhm_driver_installed.txt"

[Registry]
; 卸载时清掉本程序自己的注册表键（QSettings 与提权标记都存在这里）。
Root: HKCU; Subkey: "Software\XiaoMa\GameStutterRecorder"; Flags: uninsdeletekey dontcreatekey
