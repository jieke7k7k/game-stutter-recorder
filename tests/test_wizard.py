#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""向导版 v1.3.2 测试。

跑法：python tests/test_wizard.py
不依赖 PySide6（app_wizard 顶层不 import Qt，只有 GUI 路径才 import），
所以在没有显示环境的机器上也能跑纯函数和分析一轮的断言。
不破坏已有的 tests/test_regression.py（它仍断言 app_qt 1.1.0）。
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import recorder
import app_wizard


def check(name, cond, detail=""):
    if not cond:
        raise AssertionError(f"{name} 失败：{detail}")
    print(f"OK {name}")


def main():
    # 1. 版本
    check("app_wizard 版本是 1.5.0", app_wizard.VERSION == "1.5.0", app_wizard.VERSION)

    # 1a. v1.5.0 CI 教训：--version 必须退出码 0 且输出版本号。
    # 打包的 --windowed exe 在解释器收尾 flush stdout 时会报
    # OSError 22（v1.4.0 就有），旧检查只看输出所以没发现；
    # 修复是打完 os._exit(0)。子进程实跑验证（--version 在建窗前返回，
    # 不需要显示环境）。
    _r = subprocess.run(
        [sys.executable, str(ROOT / "app_wizard.py"), "--version"],
        capture_output=True, text=True, timeout=60)
    check("--version 退出码是 0", _r.returncode == 0, _r.returncode)
    check("--version 输出是 1.5.0", _r.stdout.strip() == "1.5.0", repr(_r.stdout))

    # 1b. v1.3.1 回归：QLockFile.tryLock() 必须带超时参数。
    # PySide6（Qt6）的 tryLock(timeout) 无默认值，无参调用在 main() 里抛 TypeError，
    # 导致 v1.2.0/v1.3.0 在真机上启动即闪退（--version 提前返回、单测不走 main，所以 CI 没拦住）。
    for _fname in ("app_wizard.py", "app_qt.py"):
        _src = (ROOT / _fname).read_text(encoding="utf-8")
        # 互查 P1-2：子串匹配会被 tryLock( ) 绕过、又会误伤 tryLock(timeout=0)，改用正则。
        check(f"{_fname} 没有无参 tryLock()",
              re.search(r"tryLock\s*\(\s*\)", _src) is None, _fname)
        # g 复审 P2：口径统一只认位置参数 tryLock(0)，不接受 tryLock(timeout=0)。
        check(f"{_fname} 单实例用位置参数 tryLock(0)",
              re.search(r"tryLock\s*\(\s*0\s*\)", _src) is not None, _fname)

    # 1c. g 复审 P1 回归：提权交接必须先解锁再拉起，否则新进程被旧锁挡住。
    # _elevation_handoff 是纯逻辑函数，用手写桩锁测三条分支，不碰真实 QLockFile
    #（真实 QLockFile 语义由上面 1b 的真锁测试覆盖）。
    class _FakeLock:
        def __init__(self, relock_ok=True):
            self.unlocked = 0
            self.locked = 0
            self._relock_ok = relock_ok

        def unlock(self):
            self.unlocked += 1

        def tryLock(self, timeout):
            assert timeout == 0, f"重上锁必须传 0，实际传了 {timeout!r}"
            self.locked += 1
            return self._relock_ok

    _fl = _FakeLock()
    check("提权成功时先解锁并返回 relaunched",
          app_wizard._elevation_handoff(_fl, lambda: True) == "relaunched"
          and _fl.unlocked == 1 and _fl.locked == 0, "")
    _fl = _FakeLock(relock_ok=True)
    check("提权被拒且重上锁成功时返回 continue",
          app_wizard._elevation_handoff(_fl, lambda: False) == "continue"
          and _fl.unlocked == 1 and _fl.locked == 1, "")
    _fl = _FakeLock(relock_ok=False)
    check("提权被拒且重上锁失败时返回 exit",
          app_wizard._elevation_handoff(_fl, lambda: False) == "exit"
          and _fl.unlocked == 1 and _fl.locked == 1, "")
    _wizard_src = (ROOT / "app_wizard.py").read_text(encoding="utf-8")
    check("main() 不再直接调 relaunch_elevated()",
          "if relaunch_elevated():" not in _wizard_src, "")
    check("main() 提权走 _elevation_handoff",
          "_elevation_handoff(lock, relaunch_elevated)" in _wizard_src, "")
    try:
        from PySide6.QtCore import QLockFile
    except ImportError:
        print("SKIP QLockFile 真锁测试（本机无 PySide6，CI Windows 上会跑）")
    else:
        with tempfile.TemporaryDirectory() as td:
            _p = str(Path(td) / "GameStutterRecorder.lock")
            _lock1 = QLockFile(_p)
            check("第一把锁 tryLock(0) 能拿到", _lock1.tryLock(0))
            _lock2 = QLockFile(_p)
            check("第二把锁 tryLock(0) 被挡住", not _lock2.tryLock(0))
            _lock1.unlock()
            check("第一把锁释放后第二把能拿到", _lock2.tryLock(0))
            _lock2.unlock()

    # 2. 自动选中游戏：过滤系统进程，不默认选第一项
    check("自动选中过滤系统进程后选游戏",
          app_wizard.choose_default_game(
              ["System", "svchost.exe", "explorer.exe", "MyGame.exe"]) == "MyGame.exe")
    check("全是系统进程时返回空",
          app_wizard.choose_default_game(["svchost.exe", "explorer.exe"]) == "")
    check("空列表时返回空", app_wizard.choose_default_game([]) == "")
    check("大小写不敏感过滤",
          app_wizard.choose_default_game(["SVCHOST.EXE", "Game.exe"]) == "Game.exe")
    check("记录程序自身不被选中",
          app_wizard.choose_default_game(["GameStutterRecorder.exe", "Other.exe"]) == "Other.exe")
    # 互查 v1.2 补：优先猜前台窗口的游戏（只比进程名，不读窗口标题）
    check("前台游戏优先于列表第一个",
          app_wizard.choose_default_game(
              ["Other.exe", "MyGame.exe"], foreground="MyGame.exe") == "MyGame.exe")
    check("前台是系统进程时忽略前台",
          app_wizard.choose_default_game(
              ["MyGame.exe"], foreground="explorer.exe") == "MyGame.exe")
    check("前台不在列表里时回落到原来逻辑",
          app_wizard.choose_default_game(
              ["MyGame.exe"], foreground="NotRunning.exe") == "MyGame.exe")
    check("完整路径也按文件部分过滤",
          app_wizard.choose_default_game(
              [r"C:\Windows\System32\svchost.exe", "Game.exe"]) == "Game.exe")
    check("前台传完整路径也能匹配",
          app_wizard.choose_default_game(
              ["Game.exe"], foreground=r"D:\Games\Game.exe") == "Game.exe")
    check("非 Windows 上前台进程名为空",
          app_wizard.foreground_process_name() == "" if sys.platform != "win32" else True)

    # 3. PresentMon 查找顺序：旁边 > 内置 > 设置 > 没有
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "base"
        bundled = Path(td) / "bundled"
        settings_dir = Path(td) / "settings"
        base.mkdir()
        bundled.mkdir()
        settings_dir.mkdir()
        (bundled / "PresentMon.exe").write_bytes(b"MZ")
        check("旁边没有、内置有时用内置",
              app_wizard.resolve_presentmon_path(base, bundled, None) == bundled / "PresentMon.exe")
        (base / "PresentMon.exe").write_bytes(b"MZ")
        check("旁边有时优先旁边",
              app_wizard.resolve_presentmon_path(base, bundled, None) == base / "PresentMon.exe")
        (settings_dir / "CustomPM.exe").write_bytes(b"MZ")
        check("旁边和内置都没有、设置有时用设置",
              app_wizard.resolve_presentmon_path(
                  Path(td) / "empty", None, str(settings_dir / "CustomPM.exe"))
              == settings_dir / "CustomPM.exe")
        check("三个都没有时返回空",
              app_wizard.resolve_presentmon_path(Path(td) / "empty", None, "") is None)
        check("设置空字符串不被当成当前目录",
              app_wizard.resolve_presentmon_path(Path(td) / "empty", None, "") is None)

    # 4. 深色报告注入（v1.1 的 P0-1 修复不要回退）
    css = app_wizard.DARK_CSS_FOR_REPORT
    check("深色 CSS 覆盖 th", "th { color: #9CA3AF" in css)
    check("深色 CSS 覆盖内联 td[style]", "td[style] { color: #F3F4F6 !important" in css)
    check("深色 CSS 覆盖 .muted", ".muted { color: #9CA3AF" in css)
    check("深色 CSS 覆盖结论竖线", ".conclusion { border-left-color: #3B82F6" in css)

    # 5. 两套主题 QSS 都能拼出来（v1.4.0 新 Tokens：浅色卡片 #FFFFFF，深色卡片 #14161A）
    check("浅色 QSS 有白卡片", "#FFFFFF" in app_wizard.build_qss(app_wizard.LIGHT))
    check("深色 QSS 有新卡片色", "#14161A" in app_wizard.build_qss(app_wizard.DARK))
    check("浅色 QSS 有强调蓝", "#2563EB" in app_wizard.build_qss(app_wizard.LIGHT))
    check("深色 QSS 有强调蓝", "#3B82F6" in app_wizard.build_qss(app_wizard.DARK))

    # 6. 合成样本走一轮向导分析：报告生成、结论和摘要非空
    sample = ROOT / "tests" / "sample_presentmon.csv"
    with tempfile.TemporaryDirectory() as td:
        session = Path(td) / "session"
        session.mkdir()
        report, main, summary = app_wizard._do_analysis(
            sample, None, session, "SampleGame", "2026-01-01T00:00:00")
        check("向导分析生成报告", Path(report).exists(), report)
        check("向导分析结论非空", isinstance(main, str) and len(main) > 0, main)
        check("向导分析摘要含帧数", "帧数" in summary, summary)
        _rt = Path(report).read_text(encoding="utf-8")
        check("报告已注入深色样式", "prefers-color-scheme: dark" in _rt)
        check("报告有 Hero 结论卡", 'class="hero"' in _rt)
        check("报告有 Bento 指标卡", 'class="bento"' in _rt)
        check("报告有卡顿时间轴", 'id="tl-svg"' in _rt)
        check("报告有证据手风琴", 'class="ev-head"' in _rt)
        check("报告有主题切换", 'id="theme-btn"' in _rt)

    # 7. 互查 v1.2 补：带传感器数据的分析（传感器路径不断言 GUI，只断言分析层）
    with tempfile.TemporaryDirectory() as td:
        session = Path(td) / "session"
        session.mkdir()
        sensors = Path(td) / "sensors.csv"
        sensors.write_text(
            "Timestamp,ElapsedSec,CPU_Load_Pct,Memory_Load_Pct,GPU_Temp_C,"
            "GPU_Clock_MHz,GPU_Load_Pct,GPU_Memory_Used_MB\n"
            "2026-01-01T00:00:00,0,30,50,60,1800,70,4000\n"
            "2026-01-01T00:00:01,1,35,52,61,1800,72,4100\n",
            encoding="utf-8")
        report, main, summary = app_wizard._do_analysis(
            sample, sensors, session, "SampleGame", "2026-01-01T00:00:00")
        check("带传感器也能生成报告", Path(report).exists(), report)
        check("带传感器结论非空", isinstance(main, str) and len(main) > 0, main)
        check("传感器未停干净时当没有传感器数据",
              app_wizard._do_analysis(
                  sample, sensors, session, "SampleGame", "2026-01-01T00:00:00",
                  sensor_ok=False)[0] is not None)

    # 8. v1.4.0：Tokens 完整性、QSS 四态、动效常量、热键、识别、历史对比
    from ui.tokens import LIGHT as _TL, DARK as _TD, REQUIRED_KEYS, SEMANTIC, badge_colors
    check("Tokens 两套主题键齐全",
          all(k in _TL for k in REQUIRED_KEYS) and all(k in _TD for k in REQUIRED_KEYS))
    check("Tokens 色值是 g 冻结值",
          _TL["accent"] == "#2563EB" and _TD["accent"] == "#3B82F6"
          and _TD["card"] == "#14161A" and _TL["window"] == "#F6F7F9")
    check("徽章色 12%/25% 透明度",
          badge_colors(SEMANTIC["normal"])["bg"] == "rgba(16,185,129,0.12)"
          and badge_colors(SEMANTIC["normal"])["border"] == "rgba(16,185,129,0.25)")
    _lq = app_wizard.build_qss(_TL)
    check("QSS 主按钮四态齐全",
          all(s in _lq for s in ("#primary:hover", "#primary:pressed", "#primary:disabled")))
    check("QSS 输入框焦点态", ":focus" in _lq and "rgba(37,99,235,0.55)" in _lq)
    try:
        from ui import animations as _an
        check("动效常量 220/200/12", _an.STEP_MS == 220 and _an.INDICATOR_MS == 200 and _an.SLIDE_PX == 12)
    except ImportError as _e:
        # 无 Qt 的环境（如本机没装 libEGL）跳过，Windows CI 上会真跑。
        print(f"SKIP 动效常量检查（PySide6 不可用：{_e}）")
    check("热键先 int(message) 再 cast",
          "ctypes.cast(int(message), ctypes.POINTER(_Msg))" in _wizard_src)
    check("热键可改键映射 F9", app_wizard.vk_name_for_qt_key(0x01000038) == (0x78, "F9"))
    check("热键映射字母", app_wizard.vk_name_for_qt_key(0x41) == (0x41, "A"))
    check("热键映射越界返回空", app_wizard.vk_name_for_qt_key(0x01000050) is None)
    check("带版本号的自身 exe 不被选中",
          app_wizard.choose_default_game(["GameStutterRecorder-1.3.2.exe", "Game.exe"]) == "Game.exe")
    check("PresentMon 不被选中",
          app_wizard.choose_default_game(["PresentMon.exe", "Game.exe"]) == "Game.exe")
    # 历史对比区：previous 传入时才画
    headers, rows = recorder.parse_csv_file(sample)
    frames = recorder.parse_frames(headers, rows)
    analysis = recorder.analyze_frames(frames, None)
    main, note = recorder.main_conclusion(analysis, has_timestamp=True)
    with tempfile.TemporaryDirectory() as td:
        html_out = recorder.generate_report_html(
            Path(td), "SampleGame", "2026-01-01T00:00:00", analysis, True,
            frames=[{"ft": f["ft"], "fps": f["fps"]} for f in frames],
            previous={"stutter_count": 3, "avg_fps": 110.0, "low1": 15.0})
        _t = Path(html_out).read_text(encoding="utf-8")
        check("报告有历史对比区", "和上次同游戏对比" in _t)
        check("报告历史对比有仅供参考条", "仅供参考" in _t)

    # 9. v1.4.0：报告曲线图（游戏++式多线）——只画真实采到的数据
    import json as _json
    import math as _math
    _frames = [{"ft": 8.0, "fps": 125.0}, {"ft": 50.0, "fps": 20.0}, {"ft": 8.0, "fps": 125.0}]
    _sensors = [
        {"elapsed": 0.0, "mem": 60.0, "gpu_temp": 55.0, "gpu_clock": 1800.0, "gpu_load": 70.0,
         "gpu_mem_used": 4000.0, "gpu_mem_total": 8192.0, "vram_pct": 48.8, "gpu_power": 120.0,
         "pdh_cpu_perf": 95.0, "pdh_dpc": 1.0, "pdh_faults": 10.0, "pdh_disk_sec": 0.002},
        {"elapsed": 0.25, "mem": 61.0, "gpu_temp": 56.0, "gpu_clock": 1820.0, "gpu_load": 72.0,
         "gpu_mem_used": 4100.0, "gpu_mem_total": 8192.0, "vram_pct": 50.0, "gpu_power": 125.0,
         "pdh_cpu_perf": 96.0, "pdh_dpc": 1.2, "pdh_faults": 12.0, "pdh_disk_sec": 0.003},
    ]
    _events = [{"approx_elapsed": 0.05, "max_ft": 50.0, "cause": "GPU 瓶颈"}]
    _chart = app_wizard._build_chart_series(_frames, _sensors, _events,
                                            temp_before=52.0, temp_after=61.0)
    _keys = {s["key"] for s in _chart["series"]}
    check("曲线图 FPS 线有点", "fps" in _keys)
    check("曲线图帧时间线有点", "ft" in _keys)
    check("曲线图显存线有点", "vram" in _keys)
    check("曲线图 GPU 温度线有点", "gpu_temp" in _keys)
    _disk = next(s for s in _chart["series"] if s["key"] == "disk_ms")
    check("曲线图磁盘延迟已换算成毫秒", _disk["v"] == [2.0, 3.0], str(_disk["v"]))
    check("曲线图温度快照只作标注",
          _chart["temp_before"] == 52.0 and _chart["temp_after"] == 61.0)
    check("曲线图卡顿点带序号", _chart["events"][0]["i"] == 0 and _chart["events"][0]["t"] == 0.05)
    check("曲线图 NaN 不进数值", all(v is None or isinstance(v, float) for s in _chart["series"] for v in s["v"]))
    # 全 NaN 的线进 missing，不画平线
    _nan_sensors = [{**_sensors[0], "gpu_load": float("nan")},
                    {**_sensors[1], "gpu_load": float("nan")}]
    _chart2 = app_wizard._build_chart_series(_frames, _nan_sensors, [])
    check("全空的线进 missing 不画线",
          "gpu_load" in _chart2["missing"]
          and not any(s["key"] == "gpu_load" for s in _chart2["series"]))
    # 无传感器时传感器线全进 missing，帧线还在
    _chart3 = app_wizard._build_chart_series(_frames, None, [])
    check("无传感器时传感器线全进 missing",
          "vram" in _chart3["missing"] and "fps" in {s["key"] for s in _chart3["series"]})
    # 抽稀上限 600 点/线
    _many = [{"elapsed": i * 0.25, "mem": 60.0, "gpu_temp": 55.0, "gpu_clock": 1800.0,
              "gpu_load": 70.0, "gpu_mem_used": 4000.0, "gpu_mem_total": 8192.0,
              "vram_pct": 50.0, "gpu_power": 120.0, "pdh_cpu_perf": 95.0,
              "pdh_dpc": 1.0, "pdh_faults": 10.0, "pdh_disk_sec": 0.002}
             for i in range(2000)]
    _chart4 = app_wizard._build_chart_series(_frames, _many, [])
    check("曲线图每条线不超过 600 点",
          all(len(s["t"]) <= 600 for s in _chart4["series"]),
          str([len(s["t"]) for s in _chart4["series"]]))
    # 渲染：有 chart 画曲线区、无 chart 不画、缺失标灰字、无外链
    with tempfile.TemporaryDirectory() as td:
        html_out = recorder.generate_report_html(
            Path(td), "SampleGame", "2026-01-01T00:00:00", analysis, True,
            frames=[{"ft": f["ft"], "fps": f["fps"]} for f in frames],
            previous={"stutter_count": 3, "avg_fps": 110.0, "low1": 15.0},
            chart=_chart)
        _t = Path(html_out).read_text(encoding="utf-8")
        check("报告有曲线图区", 'id="chart-svg"' in _t)
        check("报告曲线图图例可点", 'class="chart-btn' in _t)
        check("报告曲线图有图例开关 JS", "chart-btn" in _t and "querySelectorAll('.chart-btn')" in _t)
        check("报告曲线图温度只作快照标注", "录前 52℃" in _t and "录后 61℃" in _t)
        check("报告无外链", 'src="http' not in _t and 'href="http' not in _t)
        _m = re.search(r'<script type="application/json" id="chart-data">(.*?)</script>', _t, re.S)
        check("报告曲线图内嵌 JSON 可解析", _m is not None)
        _cd = _json.loads(_m.group(1))
        check("报告曲线图每条线不超过 600 点",
              all(len(s["t"]) <= 600 for s in _cd["series"]))
        check("报告曲线图卡顿点在数据里", len(_cd["events"]) == 1 and _cd["events"][0]["i"] == 0)
        html_out2 = recorder.generate_report_html(
            Path(td), "SampleGame", "2026-01-01T00:00:00", analysis, True,
            frames=[{"ft": f["ft"], "fps": f["fps"]} for f in frames])
        check("无 chart 时不画曲线区",
              'id="chart-svg"' not in Path(html_out2).read_text(encoding="utf-8"))
    # 端到端：缺 vram/PDH 列的传感器文件，报告里这些线标灰字、不编数据
    with tempfile.TemporaryDirectory() as td:
        session = Path(td) / "session"
        session.mkdir()
        sensors = Path(td) / "sensors.csv"
        sensors.write_text(
            "Timestamp,ElapsedSec,CPU_Load_Pct,Memory_Load_Pct,GPU_Temp_C,"
            "GPU_Clock_MHz,GPU_Load_Pct,GPU_Memory_Used_MB\n"
            "2026-01-01T00:00:00,0,30,50,60,1800,70,4000\n"
            "2026-01-01T00:00:01,1,35,52,61,1800,72,4100\n",
            encoding="utf-8")
        report, _m2, _s2 = app_wizard._do_analysis(
            sample, sensors, session, "SampleGame", "2026-01-01T00:00:00")
        _t = Path(report).read_text(encoding="utf-8")
        check("端到端报告有曲线图区", 'id="chart-svg"' in _t)
        check("端到端缺失维度标灰字", "这一维没采到" in _t)
        _m = re.search(r'<script type="application/json" id="chart-data">(.*?)</script>', _t, re.S)
        _cd = _json.loads(_m.group(1))
        _cd_keys = {s["key"] for s in _cd["series"]}
        check("端到端缺显存列时显存线缺失", "vram" not in _cd_keys)
        check("端到端缺 PDH 列时磁盘线缺失", "disk_ms" not in _cd_keys)
        check("端到端 GPU 温度线还在", "gpu_temp" in _cd_keys)

    # 10. v1.4.0 回审 BLOCK 修：时间轴压扁、红点错卡、shell 窗口截断、
    #    样式洗白、设置裁字、组合键误录、JSON 转义
    # 10a. 2000 帧长序列：时间轴与曲线都不压扁（真实 33.4 秒，不是 8.35 秒）
    with tempfile.TemporaryDirectory() as td:
        session = Path(td) / "session"
        session.mkdir()
        long_csv = Path(td) / "long.csv"
        _lines = ["Application,TimeInSeconds,MsBetweenPresents,MsBetweenDisplayChange,MsGPUBusy"]
        for _i in range(2000):
            _lines.append(f"TestGame.exe,{_i * 0.0167:.3f},16.70,16.70,7.00")
        long_csv.write_text("\n".join(_lines), encoding="utf-8")
        report, _m3, _s3 = app_wizard._do_analysis(
            long_csv, None, session, "LongGame", "2026-01-01T00:00:00")
        _t = Path(report).read_text(encoding="utf-8")
        _m = re.search(r'<script type="application/json" id="chart-data">(.*?)</script>', _t, re.S)
        _cd = _json.loads(_m.group(1))
        check("2000 帧曲线总时长不压扁",
              abs(_cd["duration"] - 33.4) < 0.1, str(_cd["duration"]))
        _fps_line = next(s for s in _cd["series"] if s["key"] == "fps")
        check("2000 帧曲线末点时间是真实时间",
              abs(_fps_line["t"][-1] - 33.33) < 0.1, str(_fps_line["t"][-1]))
        _m = re.search(r'<script type="application/json" id="tl-data">(.*?)</script>', _t, re.S)
        _td = _json.loads(_m.group(1))
        check("2000 帧时间轴总时长不压扁",
              abs(_td["duration"] - 33.4) < 0.1, str(_td["duration"]))
        check("2000 帧时间轴末点时间是真实时间",
              abs(_td["points"][-1][0] - 33.33) < 0.1, str(_td["points"][-1]))
    # 10b. 红点下标 = 证据卡下标（时间序与严重度序不一致时也不错位）
    _ev_a = {"approx_elapsed": 1.0, "max_ft": 40.0, "cause": "原因A",
             "peak": {"fps": 25.0}, "evidence": {}, "why": "A"}
    _ev_b = {"approx_elapsed": 5.0, "max_ft": 120.0, "cause": "原因B",
             "peak": {"fps": 8.0}, "evidence": {}, "why": "B"}
    _analysis2 = dict(analysis)  # 以真实分析打底，只换事件（保证结论函数要的键都在）
    _analysis2["events"] = [_ev_a, _ev_b]
    _analysis2["cause_counts"] = {"原因A": 1, "原因B": 1}
    _analysis2["cause_whys"] = {"原因A": "", "原因B": ""}
    _analysis2["top_cause"] = "原因B"
    _analysis2["top_share"] = 50
    _analysis2["max_ft"] = 120.0
    _fs = [{"ft": 8.0, "fps": 125.0, "t": 0.0}, {"ft": 40.0, "fps": 25.0, "t": 1.0},
           {"ft": 8.0, "fps": 125.0, "t": 2.0}, {"ft": 120.0, "fps": 8.0, "t": 5.0}]
    _chart_ab = app_wizard._build_chart_series(_fs, None, [_ev_a, _ev_b])
    check("红点下标跟证据卡下标一致（轻卡顿在后）",
          _chart_ab["events"][0]["i"] == 1 and _chart_ab["events"][1]["i"] == 0,
          str(_chart_ab["events"]))
    with tempfile.TemporaryDirectory() as td:
        html_out = recorder.generate_report_html(
            Path(td), "SampleGame", "2026-01-01T00:00:00", _analysis2, True,
            frames=_fs, chart=_chart_ab)
        _t = Path(html_out).read_text(encoding="utf-8")
        _m = re.search(r'<script type="application/json" id="tl-data">(.*?)</script>', _t, re.S)
        _td = _json.loads(_m.group(1))
        check("时间轴红点下标也跟证据卡一致",
              _td["events"][0]["i"] == 1 and _td["events"][1]["i"] == 0,
              str(_td["events"]))
        _m0 = re.search(r'<div class="ev" id="ev-0">(.*?)</div>\s*<div class="ev" id="ev-1">', _t, re.S)
        check("严重卡顿的卡在 ev-0",
              _m0 is not None and "00:05" in _m0.group(1) and "原因B" in _m0.group(1), "")
        _m1 = re.search(r'<div class="ev" id="ev-1">(.*?)</div>\s*(?:<p class=\'muted\'>|</div>)', _t, re.S)
        check("轻卡顿的卡在 ev-1",
              _m1 is not None and "00:01" in _m1.group(1) and "原因A" in _m1.group(1), "")
    # 前 20 名之外的卡顿没有卡片，红点下标为 None（点开不跳转、不崩）
    _many_events = [{"approx_elapsed": float(i), "max_ft": float(30 + i),
                     "cause": f"原因{i}", "peak": {}, "evidence": {}, "why": ""}
                    for i in range(21)]
    _chart_many = app_wizard._build_chart_series(_fs, None, _many_events)
    _mildest = min(_chart_many["events"], key=lambda e: e["ft"])
    check("前 20 名之外的卡顿红点下标为空",
          _mildest["i"] is None, str(_mildest))
    # 10c. 身后窗口探测：shell 窗口跳过、疑似游戏才算
    check("explorer 窗口不算身后游戏",
          app_wizard._second_foreground_candidate("explorer.exe") is False)
    check("搜索宿主窗口不算身后游戏",
          app_wizard._second_foreground_candidate("SearchHost.exe") is False)
    check("开始菜单窗口不算身后游戏",
          app_wizard._second_foreground_candidate("StartMenuExperienceHost.exe") is False)
    check("游戏进程算身后游戏",
          app_wizard._second_foreground_candidate("MyGame.exe") is True)
    check("空名不算身后游戏",
          app_wizard._second_foreground_candidate("") is False)
    check("自身 exe 不算身后游戏",
          app_wizard._second_foreground_candidate("GameStutterRecorder-1.4.0.exe") is False)
    # 10d. 样式洗白：容器上不许有无作用域的 background: transparent
    check("容器上没有无作用域的透明背景",
          re.search(r'setStyleSheet\("background: transparent;"\)', _wizard_src) is None, "")
    for _obj in ("central", "stack", "page1", "page2", "page3"):
        check(f"#{_obj} 透明只作用于自身",
              re.search(rf'setStyleSheet\("#{re.escape(_obj)} \{{ background: transparent; \}}"\)',
                        _wizard_src) is not None, _obj)
    check("保存按钮与向导主按钮同高 48",
          "save_btn.setMinimumHeight(48)" in _wizard_src, "")
    check("卸载确认主按钮同高 48",
          "do_btn.setMinimumHeight(48)" in _wizard_src, "")
    # 10e. 设置裁字：#small/#muted 13px + 设置页有滚动区
    check("QLabel#muted 是 13px",
          re.search(r"QLabel#muted \{[^}]*font-size: 13px", _lq) is not None, "")
    check("QLabel#small 是 13px",
          re.search(r"QLabel#small \{[^}]*font-size: 13px", _lq) is not None, "")
    check("设置页用了 QScrollArea", "QScrollArea" in _wizard_src, "")
    # 10f. 改键捕获忽略带修饰键的组合键
    check("改键捕获忽略修饰键",
          "event.modifiers() != _Qt.NoModifier" in _wizard_src, "")
    # 10g. 内嵌 JSON 里的 "</script>" 已转义、解析后原样回来
    _ev_x = {"approx_elapsed": 2.0, "max_ft": 60.0, "cause": "a</script>b",
             "peak": {"fps": 16.0}, "evidence": {}, "why": ""}
    _analysis3 = dict(_analysis2)
    _analysis3["events"] = [_ev_x]
    _analysis3["cause_counts"] = {"a</script>b": 1}
    with tempfile.TemporaryDirectory() as td:
        html_out = recorder.generate_report_html(
            Path(td), "SampleGame", "2026-01-01T00:00:00", _analysis3, True,
            frames=_fs, chart=app_wizard._build_chart_series(_fs, None, [_ev_x]))
        _t = Path(html_out).read_text(encoding="utf-8")
        _m = re.search(r'<script type="application/json" id="tl-data">(.*?)</script>', _t, re.S)
        check("时间轴 JSON 里没有裸露的 </script>",
              _m is not None and "</script>" not in _m.group(1), "")
        _td = _json.loads(_m.group(1))
        check("时间轴 JSON 解析后原因原样回来",
              _td["events"][0]["cause"] == "a</script>b", str(_td["events"]))
        _m = re.search(r'<script type="application/json" id="chart-data">(.*?)</script>', _t, re.S)
        check("曲线图 JSON 里没有裸露的 </script>",
              _m is not None and "</script>" not in _m.group(1), "")

    print("向导版测试全部通过")


if __name__ == "__main__":
    main()
