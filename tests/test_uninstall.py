#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.3.2 安全卸载测试：共用文件夹守卫、白名单、零误删、plan 与批处理一致。

跑法：python tests/test_uninstall.py（不依赖 PySide6，不依赖 Windows；
Windows 路径用 env + platform="win32" 注入测守卫，Linux 下同样能跑）。
背景：v1.3.1 事故——v1.3 的批处理用 for 循环通配符删程序文件夹下
除 Records 外的全部文件与子目录，用户把 exe 放在共用文件夹时邻居
文件被一起删掉，且 del/rmdir 不进回收站。
"""
import re
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import uninstall


def check(name, cond, detail=""):
    if not cond:
        raise AssertionError(f"{name} 失败：{detail}")
    print(f"OK {name}")


# 注入用的 Windows 环境（测试在 Linux/Windows 上跑都确定）。
WIN_ENV = {
    "SystemRoot": r"C:\Windows",
    "ProgramFiles": r"C:\Program Files",
    "ProgramFiles(x86)": r"C:\Program Files (x86)",
    "ProgramData": r"C:\ProgramData",
    "APPDATA": r"C:\Users\Test\AppData\Roaming",
    "LOCALAPPDATA": r"C:\Users\Test\AppData\Local",
    "TEMP": r"C:\Users\Test\AppData\Local\Temp",
    "TMP": r"C:\Users\Test\AppData\Local\Temp",
    "USERPROFILE": r"C:\Users\Test",
    "PUBLIC": r"C:\Users\Public",
    "OneDrive": r"C:\Users\Test\OneDrive",
}

GUARDED = [
    "C:\\",  # raw 字符串不能以反斜杠结尾，这里用普通字符串
    r"C:\Windows",
    r"C:\Program Files",
    r"C:\Program Files (x86)",
    r"C:\ProgramData",
    r"C:\Users\Test\AppData\Roaming",
    r"C:\Users\Test\AppData\Local",
    r"C:\Users\Test\AppData\Local\Temp",
    r"C:\Users\Test",
    r"C:\Users\Test\Desktop",
    r"C:\Users\Test\Downloads",
    r"C:\Users\Test\Documents",
    r"C:\Users\Test\Pictures",
    r"C:\Users\Test\Videos",
    r"C:\Users\Test\Music",
    r"C:\Users\Test\OneDrive\Desktop",
    r"C:\Users\Public\Desktop",
]

SAFE = [
    r"C:\Users\Test\Desktop\GameStutterRecorder",
    r"D:\Tools\GameStutterRecorder",
    r"C:\Program Files\GameStutterRecorder",
]


def main():
    # 1. 守卫拦截：共用位置一律拒绝，原因非空中文
    for _p in GUARDED:
        ok, reason = uninstall.check_uninstall_safe(_p, env=WIN_ENV, platform="win32")
        check(f"守卫拦住 {_p}", ok is False and isinstance(reason, str) and len(reason) > 0, (ok, reason))
    # 注册表重定向的桌面（User Shell Folders 值）也要拦
    ok, _r = uninstall.check_uninstall_safe(
        r"D:\Redirected\Desktop", env=WIN_ENV,
        shell_folders={"Desktop": r"D:\Redirected\Desktop"}, platform="win32")
    check("守卫拦住注册表重定向的桌面", ok is False, (ok, _r))
    # 共用位置下的专用子文件夹是安全的（白名单只删本程序自己的文件）
    for _p in SAFE:
        ok, _r = uninstall.check_uninstall_safe(_p, env=WIN_ENV, platform="win32")
        check(f"专用子文件夹放行 {_p}", ok is True, (ok, _r))

    # 2. 不安全时 write_uninstall_batch 抛 ValueError 且不写批处理
    with tempfile.TemporaryDirectory() as td:
        batch = Path(td) / "un.bat"
        try:
            uninstall.write_uninstall_batch(
                r"C:\Users\Test\Desktop", Path(td) / "Records",
                False, batch, env=WIN_ENV, platform="win32")
            check("共用位置写批处理应抛 ValueError", False, "没抛")
        except ValueError as e:
            check("共用位置写批处理抛 ValueError 且原因非空", len(str(e)) > 0, str(e))
        check("被拒时不写批处理文件", not batch.exists(), str(batch))

    # 3. 共用文件夹零误删：白名单文件 + _internal + Records + 邻居文件/子目录
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "shared"
        rec_dir = app_dir / "Records"
        (app_dir / "_internal").mkdir(parents=True)
        rec_dir.mkdir(parents=True)
        for _name in ("GameStutterRecorder.exe", "PresentMon.exe",
                      "LhmWrapper.exe", "lhm_driver_installed.txt"):
            (app_dir / _name).write_bytes(b"MZ")
        (app_dir / "_internal" / "keep.dll").write_bytes(b"DLL")
        (rec_dir / "session.txt").write_text("record")
        neighbour_file = app_dir / "重要文档.docx"
        neighbour_file.write_text("important")
        neighbour_dir = app_dir / "其他软件"
        neighbour_dir.mkdir()
        (neighbour_dir / "keep.txt").write_text("keep")

        plan = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False)
        check("白名单文件都在删除清单里",
              all(str(app_dir / _n) in plan["files_to_delete"]
                  for _n in ("GameStutterRecorder.exe", "PresentMon.exe",
                             "LhmWrapper.exe", "lhm_driver_installed.txt")),
              plan["files_to_delete"])
        check("邻居文件不在删除清单里",
              str(neighbour_file) not in plan["files_to_delete"]
              and str(neighbour_file) not in plan["dirs_to_delete"],
              plan)
        check("邻居子目录不在删除清单里",
              str(neighbour_dir) not in plan["dirs_to_delete"], plan["dirs_to_delete"])
        check("_internal 在删除清单里", str(app_dir / "_internal") in plan["dirs_to_delete"])
        check("默认保留记录", str(rec_dir) in plan["keep_paths"]
              and str(rec_dir) not in plan["dirs_to_delete"])

        batch = Path(td) / "un.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, False, batch)
        text = batch.read_text(encoding="utf-8")
        check("批处理无通配符 *", "*" not in text, text)
        check("批处理无 for 循环", "for %%" not in text and "for /D" not in text
              and not re.search(r"(?m)^for ", text, re.IGNORECASE), text)
        check("批处理不删程序文件夹本身",
              'rmdir /s /q "%s"' % app_dir not in text, text)
        check("批处理不删邻居文件", "重要文档" not in text, text)
        check("批处理不删邻居子目录", "其他软件" not in text, text)
        check("批处理自删用 %~f0", 'del /f /q "%~f0"' in text, text)
        raw = batch.read_bytes()
        try:
            raw.decode("utf-8")
            _utf8_ok = True
        except UnicodeDecodeError:
            _utf8_ok = False
        check("批处理是 UTF-8 编码（无 BOM）", _utf8_ok and raw[:3] != b"\xef\xbb\xbf", raw[:16])
        check("批处理开头 chcp 65001", text.splitlines()[1] == "chcp 65001 >nul", text)
        check("批处理用 CRLF 换行", b"\r\n" in raw, raw[:64])

        # 全部删除：Records 进清单，邻居与程序文件夹本身仍保留
        plan2 = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=True)
        check("全部删除时 Records 进删除清单", str(rec_dir) in plan2["dirs_to_delete"])
        check("全部删除时邻居仍保留",
              str(neighbour_file) not in plan2["files_to_delete"]
              and str(neighbour_dir) not in plan2["dirs_to_delete"], plan2)
        check("全部删除时也不删程序文件夹本身",
              str(app_dir) not in plan2["dirs_to_delete"], plan2["dirs_to_delete"])
        batch2 = Path(td) / "un2.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, True, batch2)
        text2 = batch2.read_text(encoding="utf-8")
        check("全部删除的批处理也不删程序文件夹本身",
              'rmdir /s /q "%s"' % app_dir not in text2, text2)

    # 4. 改名后的 exe 与开发态
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "app"
        app_dir.mkdir()
        rec_dir = app_dir / "Records"
        renamed = app_dir / "游戏卡顿记录-1.3.2.exe"
        renamed.write_bytes(b"MZ")
        plan = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False,
                                        current_exe=renamed, frozen=True)
        check("改名后的当前 exe 进删除清单", str(renamed) in plan["files_to_delete"],
              plan["files_to_delete"])
        plan_nf = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False,
                                           current_exe=renamed, frozen=False)
        check("未打包时当前 exe 不进清单", str(renamed) not in plan_nf["files_to_delete"],
              plan_nf["files_to_delete"])
        plan_none = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False,
                                             current_exe=None, frozen=True)
        check("current_exe 为空时不额外删", str(renamed) not in plan_none["files_to_delete"])
        _py = app_dir / "python.exe"
        _py.write_bytes(b"MZ")
        plan_py = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False,
                                           current_exe=_py, frozen=True)
        check("python.exe 永远不进清单", str(_py) not in plan_py["files_to_delete"],
              plan_py["files_to_delete"])
        _outside = Path(td) / "elsewhere.exe"
        _outside.write_bytes(b"MZ")
        plan_out = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False,
                                            current_exe=_outside, frozen=True)
        check("程序文件夹外的 exe 不进清单", str(_outside) not in plan_out["files_to_delete"])

    # 5. plan 与批处理目标一致（界面看到的 = 实际要删的）
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "app"
        rec_dir = app_dir / "Records"
        app_dir.mkdir()
        rec_dir.mkdir()
        for _name in ("GameStutterRecorder.exe", "PresentMon.exe"):
            (app_dir / _name).write_bytes(b"MZ")
        plan = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False)
        batch = Path(td) / "un.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, False, batch)
        text = batch.read_text(encoding="utf-8")
        targets = set()
        for _line in text.splitlines():
            _m = re.match(r'if exist "(.*)" (?:del /f /q|rmdir /s /q) "(.*)"', _line)
            if _m:
                check("批处理每行前后两个路径相同", _m.group(1) == _m.group(2), _line)
                targets.add(_m.group(1))
        expected = (set(plan["files_to_delete"]) | set(plan["dirs_to_delete"])
                    | set(plan["shortcuts_to_delete"]))
        check("plan 路径 == 批处理目标", targets == expected, (targets, expected))

    # 5b. 路径里的字面 % 要写成 %%（防 cmd 误展开），环境变量引用不动
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "100% legit" / "app"
        app_dir.mkdir(parents=True)
        rec_dir = app_dir / "Records"
        (app_dir / "GameStutterRecorder.exe").write_bytes(b"MZ")
        batch = Path(td) / "pct.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, False, batch)
        text = batch.read_text(encoding="utf-8")
        check("字面 % 在批处理里写成 %%", "100%% legit" in text, text)
        check("环境变量引用不被转义",
              "%USERPROFILE%\\Desktop" in text and "%USERPROFILE%%" not in text, text)

    # 7. records_dir 误用/配错：delete_records=True 时必须拦，批处理不写
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "app"
        app_dir.mkdir()
        # records_dir == app_dir
        batch = Path(td) / "bad1.bat"
        try:
            uninstall.write_uninstall_batch(app_dir, app_dir, True, batch,
                                            env=WIN_ENV, platform="win32")
            check("records_dir 等于 app_dir 时应抛 ValueError", False, "没抛")
        except ValueError:
            check("records_dir 等于 app_dir 时抛 ValueError", True)
        check("records_dir 等于 app_dir 时不写批处理", not batch.exists())
        # records_dir 是 app_dir 的上级目录
        batch = Path(td) / "bad2.bat"
        try:
            uninstall.write_uninstall_batch(app_dir, Path(td), True, batch,
                                            env=WIN_ENV, platform="win32")
            check("records_dir 是上级目录时应抛 ValueError", False, "没抛")
        except ValueError:
            check("records_dir 是上级目录时抛 ValueError", True)
        check("records_dir 是上级目录时不写批处理", not batch.exists())
        # records_dir 本身是共用位置（桌面）
        batch = Path(td) / "bad3.bat"
        try:
            uninstall.write_uninstall_batch(app_dir, r"C:\Users\Test\Desktop", True,
                                            batch, env=WIN_ENV, platform="win32")
            check("records_dir 是桌面时应抛 ValueError", False, "没抛")
        except ValueError:
            check("records_dir 是桌面时抛 ValueError", True)
        check("records_dir 是桌面时不写批处理", not batch.exists())
        # uninstall_plan 同样拦（界面清单与批处理同一份事实来源）
        try:
            uninstall.uninstall_plan(app_dir, app_dir, delete_records=True,
                                     env=WIN_ENV, platform="win32")
            check("uninstall_plan 在 records_dir 等于 app_dir 时应抛", False, "没抛")
        except ValueError:
            check("uninstall_plan 在 records_dir 等于 app_dir 时抛 ValueError", True)
        # 正常配置放行：records_dir = app_dir/Records
        rec_dir = app_dir / "Records"
        batch = Path(td) / "ok.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, True, batch,
                                        env=WIN_ENV, platform="win32")
        check("正常 Records 目录 delete_records=True 放行", batch.exists())
        # delete_records=False 时不校验（只保留，不删）
        batch = Path(td) / "ok2.bat"
        uninstall.write_uninstall_batch(app_dir, app_dir, False, batch,
                                        env=WIN_ENV, platform="win32")
        check("delete_records=False 时 records_dir 不校验", batch.exists())

    # 8. ".." 折叠：带 .. 的路径归一化后若落在共用位置，必须拦住
    for _p in (r"C:\Users\Test\Desktop\sub\..\..",
               r"C:\Users\Test\Desktop\..\Desktop",
               r"C:\Users\Test\Downloads\..\Desktop"):
        ok, _r = uninstall.check_uninstall_safe(_p, env=WIN_ENV, platform="win32")
        check(f"带 .. 的共用路径被拦 {_p}", ok is False, (ok, _r))
    # records_dir 带 .. 折叠后等于 app_dir，也要拦
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "app"
        app_dir.mkdir()
        batch = Path(td) / "dotdot.bat"
        try:
            uninstall.write_uninstall_batch(
                app_dir, app_dir / "Records" / "..", True, batch,
                env=WIN_ENV, platform="win32")
            check("records_dir 带 .. 折叠后等于 app_dir 应抛", False, "没抛")
        except ValueError:
            check("records_dir 带 .. 折叠后等于 app_dir 抛 ValueError", True)
        check("records_dir 带 .. 时不写批处理", not batch.exists())

    # 9. shell_folders 里的 %USERPROFILE% 要按传入 env 展开
    # （用非默认路径 CustomDesktop：默认桌面本就在禁表里，测不出展开是否生效）
    ok, _r = uninstall.check_uninstall_safe(
        r"C:\Users\Test\CustomDesktop", env=WIN_ENV,
        shell_folders={"Desktop": r"%USERPROFILE%\CustomDesktop"}, platform="win32")
    check("shell_folders 的 %USERPROFILE% 展开后拦住重定向桌面", ok is False, (ok, _r))
    ok, _r = uninstall.check_uninstall_safe(
        r"D:\Redirected\Downloads", env=WIN_ENV,
        shell_folders={"Downloads": r"D:\Redirected\Downloads"}, platform="win32")
    check("shell_folders 重定向的 Downloads 被拦", ok is False, (ok, _r))
    ok, _r = uninstall.check_uninstall_safe(
        r"D:\Redirected\Docs", env=WIN_ENV,
        shell_folders={"Documents": r"D:\Redirected\Docs"}, platform="win32")
    check("shell_folders 重定向的 Documents 被拦", ok is False, (ok, _r))

    # 10. v1.4.0 回审：经安装程序装过时，内置卸载要清 unins000.exe
    #    与 Inno 卸载注册表项，不留“已安装的应用”幽灵条目；便携版
    #    没有 unins000.exe 时不写这些行。
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "app"
        rec_dir = app_dir / "Records"
        app_dir.mkdir()
        rec_dir.mkdir()
        (app_dir / "GameStutterRecorder.exe").write_bytes(b"MZ")
        (app_dir / "unins000.exe").write_bytes(b"MZ")
        (app_dir / "unins000.dat").write_bytes(b"dat")
        plan = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False)
        check("安装版 unins000.exe 进删除清单",
              str(app_dir / "unins000.exe") in plan["files_to_delete"],
              plan["files_to_delete"])
        check("安装版 unins000.dat 进删除清单",
              str(app_dir / "unins000.dat") in plan["files_to_delete"],
              plan["files_to_delete"])
        check("安装版记下 Inno 卸载注册表项",
              len(plan["inno_uninstall_keys"]) == 2
              and any(k.endswith("_is1") for k in plan["inno_uninstall_keys"]),
              plan["inno_uninstall_keys"])
        batch = Path(td) / "inno.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, False, batch)
        text = batch.read_text(encoding="utf-8")
        check("批处理删 Inno 卸载注册表项（有才删）",
              'reg query "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\'
              '{A3F2C1D4-7E5A-4B2C-9D8E-1F6A5B4C3D21}_is1" >nul 2>&1 && reg delete '
              '"HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\'
              '{A3F2C1D4-7E5A-4B2C-9D8E-1F6A5B4C3D21}_is1" /f >nul 2>&1' in text, text)
        check("批处理删 unins000.exe",
              'unins000.exe' in text, text)
    with tempfile.TemporaryDirectory() as td:
        app_dir = Path(td) / "app"
        rec_dir = app_dir / "Records"
        app_dir.mkdir()
        rec_dir.mkdir()
        (app_dir / "GameStutterRecorder.exe").write_bytes(b"MZ")
        plan = uninstall.uninstall_plan(app_dir, rec_dir, delete_records=False)
        check("便携版不记 Inno 卸载注册表项",
              plan["inno_uninstall_keys"] == [], plan["inno_uninstall_keys"])
        batch = Path(td) / "portable.bat"
        uninstall.write_uninstall_batch(app_dir, rec_dir, False, batch)
        text = batch.read_text(encoding="utf-8")
        check("便携版批处理不写 unins000",
              "unins000" not in text and "_is1" not in text, text)

    # 6. 静态断言：源码无 for 通配符、无通配符删除、无无效转义
    src = (ROOT / "uninstall.py").read_text(encoding="utf-8")
    check("uninstall.py 源码无 for %%", "for %%" not in src, src)
    check("uninstall.py 源码无通配符删除", '"*"' not in src and "\\*" not in src, src)
    check("uninstall.py 源码无 rmdir 程序文件夹",
          'rmdir /s /q "{app_dir}"' not in src, src)
    with warnings.catch_warnings():
        warnings.simplefilter("error", SyntaxWarning)
        try:
            compile(src, "uninstall.py", "exec")
        except SyntaxWarning as e:
            check("uninstall.py 无 SyntaxWarning（如 \\游 无效转义）", False, str(e))
    check("uninstall.py 编译无 SyntaxWarning", True)

    print("v1.3.2 安全卸载测试全部通过")


if __name__ == "__main__":
    main()
