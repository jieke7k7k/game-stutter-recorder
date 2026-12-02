#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.3.2 安全卸载：白名单 + 共用文件夹守卫，绝不通配符删文件夹。

原则（用户定版，v1.3.2 修）：
- 默认保留记录（Records/），另有“全部删除”一键选项才删记录。
- 只清本程序 Wrapper 装的 WinRing0 驱动：以程序文件夹下的
  lhm_driver_installed.txt 标记为准；无标记时不拆驱动，清单里明写。
- 本程序不建计划任务，自查里该项应为空；若发现同名任务，列出来不自动删。
- 卸载脚本本身在程序退出后由批处理执行（exe 运行时删不掉自己），
  本模块只负责算清单和写批处理，不直接删运行中的 exe。
- v1.3.1 事故教训：v1.3 的批处理用 for 循环通配符删程序文件夹
  下除 Records 外的全部文件与子目录，默认 exe 住在独立文件夹；用户把
  exe 放在共用文件夹（桌面/下载等）时，邻居文件被一起删掉，且 del/rmdir
  不进回收站。v1.3.2 起卸载只删白名单里的本程序文件，写批处理前先过
  check_uninstall_safe()：程序文件夹本身是桌面、下载、用户主目录、
  盘符根目录、系统目录等共用位置时直接拒绝卸载，一行也不删。
只用标准库；非 Windows 下路径计算仍可测试，实际删除只在 Windows 执行。
"""
import ntpath
import os
import re
import sys
from pathlib import Path, PureWindowsPath

REGISTRY_KEY = r"HKCU\Software\XiaoMa\GameStutterRecorder"
DRIVER_MARKER = "lhm_driver_installed.txt"

# 安装程序（Inno Setup）的卸载器与卸载注册表项：程序经安装程序装过
# 时，程序文件夹里有 unins000.exe；内置卸载必须顺手清掉它和注册表
# 里的卸载项，否则“已安装的应用”里留一个点不开的幽灵条目。
# AppId 与 installer/GameStutterRecorder.iss 的 [Setup] AppId 一致。
INNO_UNINSTALLER = "unins000.exe"
INNO_UNINSTALLER_DATA = "unins000.dat"
INNO_APP_ID = "{A3F2C1D4-7E5A-4B2C-9D8E-1F6A5B4C3D21}"
INNO_UNINSTALL_KEYS = (
    "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + INNO_APP_ID + "_is1",
    "HKCU\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + INNO_APP_ID + "_is1",
)

# 白名单：只删这几个本程序自己的文件（存在才删），别的什么都不碰。
WHITELIST_FILES = ("GameStutterRecorder.exe", "PresentMon.exe",
                   "LhmWrapper.exe", DRIVER_MARKER)
# 白名单目录：_internal 只在 --onedir 打包时存在；Records 只在勾选
# “全部删除”时删。程序文件夹本身永远不删。
WHITELIST_DIR_INTERNAL = "_internal"

# 快捷方式用环境变量写路径（批处理运行时展开）； raw 字符串，
# 反斜杠不转义。旧版 "%USERPROFILE%\\Desktop\游戏..." 里的 \游 是
# 无效转义（SyntaxWarning），已修。
SHORTCUT_DESKTOP = r"%USERPROFILE%\Desktop\游戏卡顿记录.lnk"
SHORTCUT_STARTMENU = r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\游戏卡顿记录.lnk"


def _norm_win(p):
    """Windows 路径归一化：ntpath.normpath 折叠 .. 段 + 反斜杠 + 小写，
    供相等比较用。必须用 ntpath 而不用 PureWindowsPath——后者不折叠
    ".."，Desktop\\sub\\..\\.. 这类路径会绕过守卫。"""
    return ntpath.normpath(str(p)).lower()


def _norm_posix(p):
    return os.path.normpath(str(p))


def _forbidden_dirs_win(env, shell_folders=None):
    """Windows 下禁止当作程序文件夹的共用位置（返回归一化后的集合）。

    env 默认 os.environ；shell_folders 可注入注册表 User Shell Folders
    的 Desktop 值（测试用；真机上从注册表读）。
    """
    env = dict(env or {})
    bad = set()

    def _add(p):
        if p:
            bad.add(_norm_win(p))

    # 盘符根目录：C:\、D:\……（env 里没有，用常见盘符兜底 + 下面单独判）
    for _drive in ("C", "D", "E", "F"):
        _add(_drive + ":\\")
    _add(env.get("SystemRoot") or r"C:\Windows")
    _add(env.get("ProgramFiles") or r"C:\Program Files")
    _add(env.get("ProgramFiles(x86)") or r"C:\Program Files (x86)")
    _add(env.get("ProgramData") or r"C:\ProgramData")
    _add(env.get("APPDATA"))
    _add(env.get("LOCALAPPDATA"))
    _add(env.get("TEMP"))
    _add(env.get("TMP"))
    home = env.get("USERPROFILE")
    _add(home)
    if home:
        _hp = PureWindowsPath(home)
        for _sub in ("Desktop", "Downloads", "Documents", "Pictures",
                     "Videos", "Music"):
            _add(_hp / _sub)
        # 公共桌面：C:\Users\Public\Desktop（%PUBLIC% 优先，其次从主目录推）
        _public = env.get("PUBLIC")
        if _public:
            _add(PureWindowsPath(_public) / "Desktop")
        else:
            _add(_hp.parent / "Public" / "Desktop")
    for _od in (env.get("OneDrive"), env.get("OneDriveCommercial")):
        if _od:
            _add(PureWindowsPath(_od) / "Desktop")
    # 注册表 User Shell Folders 的 Desktop/Downloads/Documents：
    # 重定向过的位置可能不在主目录下；值里的 %USERPROFILE% 等变量
    # 用传入的 env 展开（真机上 env 是真实环境）。
    _sf = shell_folders
    if _sf is None and sys.platform == "win32":
        _sf = _read_shell_folders()
    if _sf:
        for _label in ("Desktop", "Downloads", "Documents"):
            _v = _sf.get(_label)
            if _v:
                _add(_expand_win_vars(_v, env))
    return bad


def _expand_win_vars(value, env):
    """展开字符串里的 %NAME% 变量（注册表值常用），用传入的 env 查，
    不区分大小写；查不到的 %NAME% 原样保留。os.path.expandvars 在
    Linux 下不认 %NAME% 写法，测试注入时必须用这个。"""
    if not value:
        return value
    _env = {str(_k).upper(): str(_v) for _k, _v in (env or {}).items()}

    def _repl(_m):
        return _env.get(_m.group(1).upper(), _m.group(0))

    return re.sub(r"%([^%]+)%", _repl, str(value))


# 注册表 User Shell Folders 的值名：Documents 存为 Personal，
# Downloads 存为 FOLDERID_Downloads 的 GUID。
_SHELL_FOLDER_REGISTRY_NAMES = {
    "Desktop": "Desktop",
    "{374DE290-123F-4565-9164-39C4925E467B}": "Downloads",
    "Personal": "Documents",
}


def _read_shell_folders():
    """读注册表 HKCU User Shell Folders 的 Desktop/Downloads/Documents，
    失败返回 {}。"""
    try:
        import winreg
        _key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        try:
            _out = {}
            for _reg_name, _label in _SHELL_FOLDER_REGISTRY_NAMES.items():
                try:
                    _val, _typ = winreg.QueryValueEx(_key, _reg_name)
                except Exception:
                    continue
                if isinstance(_val, str) and _val:
                    _out[_label] = _val
            return _out
        finally:
            winreg.CloseKey(_key)
    except Exception:
        return {}


def check_uninstall_safe(app_dir, env=None, shell_folders=None, platform=None):
    """程序文件夹能不能安全卸载：返回 (ok, reason)。

    ok=False 时 reason 是中文原因，调用方应原样展示给用户、不再继续。
    只判“程序文件夹本身是不是共用位置”（相等比较）；共用位置下的
    专用子文件夹（如 C:\\Program Files\\GameStutterRecorder）是安全的，
    因为白名单只删本程序自己的文件。
    env / shell_folders / platform 仅供测试注入；默认读真实环境与注册表。
    """
    platform = platform or sys.platform
    app_dir = str(app_dir)
    if platform == "win32":
        _norm = _norm_win(app_dir)
        # 盘符根目录：归一化后等于 "c:\" 这类
        if re.fullmatch(r"[a-z]:\\", _norm):
            return False, "程序文件夹是盘符根目录（%s），不能在这里卸载，换个独立文件夹再卸。" % app_dir
        _bad = _forbidden_dirs_win(
            os.environ if env is None else env, shell_folders)
        if _norm in _bad:
            return False, ("程序文件夹是系统共用位置（%s），卸载会伤到里面的其他文件，"
                           "请先把程序移到一个独立文件夹再卸载。" % app_dir)
        return True, ""
    # 非 Windows：只拦根目录与用户主目录（开发机上的安全网，CI 不依赖它）
    _norm = _norm_posix(app_dir)
    _home = str(Path.home())
    if _norm == "/" or _norm == _home:
        return False, "程序文件夹是系统根目录或用户主目录（%s），不能在这里卸载。" % app_dir
    return True, ""


def _validate_records_dir(app_dir, records_dir, env=None, shell_folders=None,
                          platform=None):
    """delete_records=True 时强制校验 records_dir（只在要删记录时调用）：
    本身必须通过 check_uninstall_safe；归一化后不得等于程序文件夹，
    不得是程序文件夹的上级目录。违规则抛 ValueError（中文原因）。"""
    platform = platform or sys.platform
    _norm = _norm_win if platform == "win32" else _norm_posix
    _app = _norm(app_dir)
    _rec = _norm(records_dir)
    if _rec == _app:
        raise ValueError("记录文件夹与程序文件夹是同一个（%s），删记录会把程序一起删掉，"
                         "请检查记录路径设置。" % records_dir)
    _sep = "\\" if platform == "win32" else os.sep
    if _app.startswith(_rec.rstrip(_sep) + _sep):
        raise ValueError("记录文件夹（%s）是程序文件夹的上级目录，删记录会把程序一起删掉，"
                         "请检查记录路径设置。" % records_dir)
    ok, reason = check_uninstall_safe(records_dir, env=env,
                                      shell_folders=shell_folders,
                                      platform=platform)
    if not ok:
        raise ValueError("记录文件夹不安全：" + reason)


def _current_exe_ok(current_exe, app_dir, frozen):
    """当前运行的 exe 能不能进白名单：调用方传了 + 打包态 + 是 exe +
    就在程序文件夹里 + 文件真实存在。开发态（未打包）永远不删 python.exe。"""
    if current_exe is None or not frozen:
        return None
    try:
        _p = Path(current_exe)
    except Exception:
        return None
    if _p.suffix.lower() != ".exe":
        return None
    if _p.name.lower() in ("python.exe", "pythonw.exe"):
        return None
    if not _p.exists():
        return None
    try:
        if _norm_win(_p.parent) != _norm_win(app_dir):
            return None
    except Exception:
        return None
    return str(_p)


def uninstall_plan(app_dir, records_dir, delete_records=False, current_exe=None,
                   frozen=None, env=None, shell_folders=None, platform=None):
    """算卸载清单（唯一事实来源，界面展示与批处理都从它生成）。

    返回 dict：files_to_delete（白名单文件，只含实际存在的；经安装程序
    装过时还含 unins000.exe / unins000.dat）、
    dirs_to_delete（_internal 若存在；Records 仅 delete_records 时）、
    shortcuts_to_delete（两条快捷方式路径，含 %USERPROFILE% 等环境变量）、
    keep_paths（保留的路径，默认含 Records）、delete_driver（是否清驱动）、
    registry_key、inno_uninstall_keys（经安装程序装过时要清的 Inno
    卸载注册表项，否则为空列表）、checks（自查清单）。
    frozen 默认取 sys.frozen（打包态）；测试可显式注入。
    delete_records=True 时先强制校验 records_dir（不得等于/是程序文件夹
    的上级、本身须安全），违规则抛 ValueError；env / shell_folders /
    platform 仅供测试注入与透传。
    """
    app_dir = Path(app_dir)
    records_dir = Path(records_dir)
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if delete_records:
        _validate_records_dir(app_dir, records_dir, env=env,
                              shell_folders=shell_folders, platform=platform)
    files = []
    for _name in WHITELIST_FILES:
        _p = app_dir / _name
        if _p.exists():
            files.append(str(_p))
    # v1.4.0 回审：经安装程序装过时，unins000.exe / unins000.dat 也在
    # 清单里（只删这两个安装器文件，不碰别的）；同时记下要清的
    # Inno 卸载注册表项，批处理里一并删，免得留幽灵条目。
    _inno_keys = []
    if (app_dir / INNO_UNINSTALLER).exists():
        files.append(str(app_dir / INNO_UNINSTALLER))
        _dat = app_dir / INNO_UNINSTALLER_DATA
        if _dat.exists():
            files.append(str(_dat))
        _inno_keys = list(INNO_UNINSTALL_KEYS)
    _cur = _current_exe_ok(current_exe, app_dir, frozen)
    if _cur is not None:
        # Windows 文件系统不区分大小写：去重也要不区分大小写，否则
        # GameStutterRecorder.exe 与当前 exe 大小写不同会重复进清单。
        _platform = platform or sys.platform
        if _platform == "win32":
            _seen = {_norm_win(_f) for _f in files}
            if _norm_win(_cur) not in _seen:
                files.append(_cur)
        elif _cur not in files:
            files.append(_cur)
    dirs = []
    _internal = app_dir / WHITELIST_DIR_INTERNAL
    if _internal.is_dir():
        dirs.append(str(_internal))
    keep = []
    if delete_records:
        dirs.append(str(records_dir))
    else:
        keep.append(str(records_dir))
    delete_driver = (app_dir / DRIVER_MARKER).exists()
    checks = [
        ("程序文件（白名单，只删本程序自己的文件）", str(app_dir)),
        ("设置注册表项", REGISTRY_KEY),
        ("温度驱动服务 WinRing0",
         "存在 lhm_driver_installed.txt 标记时清除，否则保留并明示"
         if delete_driver else "无 lhm_driver_installed.txt 标记，不拆驱动"),
        ("计划任务", "本程序不建计划任务，应为空"),
    ]
    return {
        "files_to_delete": files,
        "dirs_to_delete": dirs,
        "shortcuts_to_delete": [SHORTCUT_DESKTOP, SHORTCUT_STARTMENU],
        "keep_paths": keep,
        "delete_driver": delete_driver,
        "registry_key": REGISTRY_KEY,
        "inno_uninstall_keys": _inno_keys,
        "checks": checks,
    }


def driver_installed_by_us(app_dir):
    return (Path(app_dir) / DRIVER_MARKER).exists()


def _batch_path(p):
    """把一条路径包进批处理：字面 % 写成 %%（防 cmd 误展开），
    %USERPROFILE% / %APPDATA% 这类环境变量引用保持原样。
    先把环境变量引用暂存为占位符，再转义其余 %，最后换回来——
    直接写正则会在 %USERPROFILE% 的收尾 % 上误判。"""
    _s = str(p)
    _tokens = {}

    def _keep(m):
        _key = "\x00%d\x00" % len(_tokens)
        _tokens[_key] = m.group(0)
        return _key

    _s = re.sub(r"%(?:USERPROFILE|APPDATA)%", _keep, _s)
    _s = _s.replace("%", "%%")
    for _k, _v in _tokens.items():
        _s = _s.replace(_k, _v)
    return '"%s"' % _s


def write_uninstall_batch(app_dir, records_dir, delete_records, batch_path,
                          current_exe=None, frozen=None,
                          env=None, shell_folders=None, platform=None):
    """写一个 Windows 批处理：等程序退出后按白名单删文件、清注册表、
    删驱动（仅标记时）。入口先过 check_uninstall_safe()，不安全时
    抛 ValueError（中文原因）且不写批处理文件；delete_records=True 时
    还强制校验 records_dir（见 _validate_records_dir），违规则同样
    抛 ValueError 且不写批处理。

    生成的批处理只有精确的 if exist ... del / rmdir 行，没有 for 循环、
    没有通配符、不删程序文件夹本身；批处理用 UTF-8（无 BOM）+ CRLF
    写，开头 chcp 65001，中文/空格路径不乱码；最后自删用 del /f /q "%~f0"。
    env / shell_folders / platform 仅供测试注入，默认读真实环境。
    调用方应在程序退出前启动它（带延迟），批处理用 ping 延迟 2 秒后执行，
    避免删到还没退出的 exe。
    """
    app_dir = Path(app_dir)
    records_dir = Path(records_dir)
    ok, reason = check_uninstall_safe(app_dir, env=env,
                                      shell_folders=shell_folders,
                                      platform=platform)
    if not ok:
        raise ValueError(reason)
    plan = uninstall_plan(app_dir, records_dir, delete_records,
                          current_exe=current_exe, frozen=frozen,
                          env=env, shell_folders=shell_folders,
                          platform=platform)
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "ping -n 3 127.0.0.1 >nul",
        'reg delete "%s" /f' % plan["registry_key"],
    ]
    # 经安装程序装过时：先清 Inno 的卸载注册表项（有才删，无则跳过，
    # 不报错），再删 unins000.exe 本身；否则“已安装的应用”留幽灵条目。
    for _ik in plan.get("inno_uninstall_keys") or []:
        lines.append('reg query "%s" >nul 2>&1 && reg delete "%s" /f >nul 2>&1' % (_ik, _ik))
    if plan["delete_driver"]:
        lines += [
            "sc stop WinRing0 >nul 2>&1",
            "sc delete WinRing0 >nul 2>&1",
        ]
    for _f in plan["files_to_delete"]:
        lines.append("if exist %s del /f /q %s" % (_batch_path(_f), _batch_path(_f)))
    for _d in plan["dirs_to_delete"]:
        lines.append("if exist %s rmdir /s /q %s" % (_batch_path(_d), _batch_path(_d)))
    for _s in plan["shortcuts_to_delete"]:
        lines.append("if exist %s del /f /q %s" % (_batch_path(_s), _batch_path(_s)))
    lines.append('del /f /q "%~f0"')
    text = "\r\n".join(lines) + "\r\n"
    # v1.3.2 回审：UTF-8（无 BOM）+ 开头 chcp 65001，中文路径不乱码；
    # 旧 mbcs 在非中文系统上会把中文写坏。
    data = text.encode("utf-8")
    Path(batch_path).write_bytes(data)
    return str(batch_path)
