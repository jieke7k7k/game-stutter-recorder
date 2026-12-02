# -*- coding: utf-8 -*-
"""v1.4.0 Step 3 预览截图脚本：10 张真实渲染图。

向导步骤 1/2/3 + 设置 × 浅色/深色 = 8 张（Qt offscreen 抓窗），
报告.html × 浅色/深色 = 2 张（headless Chrome/Edge 截图）。

注意：这是 Step 3 的脚本，Step 2 只建文件、不运行。
Qt offscreen 需要 libEGL 等图形库（本机 VM 可能没有，须在有图形环境的
Windows 或装好 libEGL 的 Linux 上跑）；DWM 暗黑标题栏 offscreen 抓不到，
须真机目视确认。
用法：python scripts/capture_ui_preview.py [输出目录，默认 previews/]
"""
import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def capture_wizard(out_dir):
    """抓向导 8 张：步骤 1/2/3 + 设置，各 × 浅深。"""
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    import app_wizard

    app = QApplication.instance() or QApplication(sys.argv)
    win = app_wizard.RecorderWindow(app)
    win.window.resize(720, 860)
    win.window.show()
    app.processEvents()

    def shot(name):
        app.processEvents()
        pix = win.window.grab()
        path = out_dir / name
        pix.save(str(path))
        print(f"saved {path}")

    def _wait_ms(ms):
        """等指定毫秒（让 220ms 切步动效跑完、effect 清掉再抓图，
        否则抓到动效中途的半透明帧）。"""
        from PySide6.QtCore import QEventLoop as _EL, QTimer as _QT2
        _loop = _EL()
        _QT2.singleShot(ms, _loop.quit)
        _loop.exec()

    for theme, dark in (("light", False), ("dark", True)):
        win.dark = dark
        win._apply_theme()
        for step in (1, 2, 3):
            win.step = step
            win._refresh_all()
            app.processEvents()
            # v1.4.0 回审：切步后等 300ms 再抓，动效已跑完。
            _wait_ms(300)
            shot(f"wizard-step{step}-{theme}.png")
        # _open_settings() 阻塞在 dialog.exec()；offscreen 下没人点关闭，
        # 用定时器在 exec() 的事件循环里先抓图再关掉，exec() 随之返回。
        from PySide6.QtWidgets import QApplication as _QA
        from PySide6.QtCore import QTimer as _QTimer

        def _grab_and_close_settings(theme=theme):
            _dlg = _QA.activeModalWidget()
            if _dlg is not None:
                _dlg.grab().save(str(out_dir / f"settings-{theme}.png"))
                print(f"saved {out_dir / f'settings-{theme}.png'}")
                _dlg.close()
            else:
                print("WARN: settings dialog not found, skipped")

        _QTimer.singleShot(500, _grab_and_close_settings)
        win._open_settings()
        app.processEvents()
    win.window.close()


def capture_report(out_dir):
    """抓报告 2 张：用 headless Chrome/Edge 截报告.html（浅/深各一）。

    样本只有帧数据、没有传感器文件，所以曲线图的传感器线用下面这组
    仅预览演示数据（确定性正弦波，非真实采集），只为让预览里能看到
    多线曲线长什么样；真实报告里的线只来自真实采集，缺失标灰字。
    """
    import math
    import recorder
    import app_wizard
    (ROOT / "previews-tmp").mkdir(parents=True, exist_ok=True)
    sample = ROOT / "tests" / "sample_presentmon.csv"
    headers, rows = recorder.parse_csv_file(sample)
    frames = recorder.parse_frames(headers, rows)
    analysis = recorder.analyze_frames(frames, None)
    # 帧序列带真实 t（全量累加再抽稀，与 _do_analysis 同一路），
    # 让预览走新的 prefer-t 路径。
    _cum = 0.0
    frame_series = []
    for _f in frames:
        frame_series.append({"ft": _f["ft"], "fps": _f["fps"], "t": round(_cum, 2)})
        _cum += _f["ft"] / 1000.0
    _demo_sensors = []
    for _i in range(11):
        _t = _i * 0.25
        _demo_sensors.append({
            "elapsed": _t, "mem": 58.0 + 4.0 * math.sin(_t),
            "gpu_temp": 55.0 + 8.0 * _t / 2.5,
            "gpu_clock": 1800.0 + 120.0 * math.sin(_t * 2.0),
            "gpu_load": 72.0 + 20.0 * math.sin(_t * 3.0),
            "gpu_mem_used": 4000.0 + 300.0 * _t / 2.5,
            "gpu_mem_total": 8192.0,
            "vram_pct": 48.8 + 12.0 * _t / 2.5,
            "gpu_power": 120.0 + 25.0 * math.sin(_t * 2.0),
            "pdh_cpu_perf": 96.0 + 4.0 * math.sin(_t),
            "pdh_dpc": 1.0, "pdh_faults": 10.0 + 40.0 * max(0.0, math.sin(_t * 5.0)),
            "pdh_disk_sec": 0.002 + 0.001 * max(0.0, math.sin(_t * 4.0)),
        })
    chart = app_wizard._build_chart_series(
        frame_series, _demo_sensors, analysis.get("events"),
        temp_before=54.0, temp_after=63.0)
    report = recorder.generate_report_html(
        ROOT / "previews-tmp", "SampleGame", "2026-01-01T00:00:00",
        analysis, True, frames=frame_series,
        previous={"stutter_count": 3, "avg_fps": 110.0, "low1": 15.0},
        chart=chart)
    # 报告深色靠页面右上角的主题按钮切换（localStorage 记忆），
    # --force-prefers-color-scheme=dark 在 headless 下实测不生效，
    # 所以用 Playwright 打开页面：先截浅色，点主题按钮再截深色。
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("WARN: no playwright, report screenshots skipped")
        return
    _chrome = (Path.home() / ".cache/ms-playwright/chromium-1248"
               / "chrome-linux64" / "chrome")
    if not _chrome.exists():
        print("WARN: no playwright chromium found, report screenshots skipped")
        return
    with sync_playwright() as _pw:
        _b = _pw.chromium.launch(executable_path=str(_chrome), args=["--no-sandbox"])
        _pg = _b.new_page(viewport={"width": 900, "height": 1400})
        _pg.goto(report.as_uri())
        _pg.wait_for_timeout(500)
        _pg.screenshot(path=str(out_dir / "report-light.png"))
        print(f"saved {out_dir / 'report-light.png'}")
        _pg.click("#theme-btn")
        _pg.wait_for_timeout(400)
        _pg.screenshot(path=str(out_dir / "report-dark.png"))
        print(f"saved {out_dir / 'report-dark.png'}")
        _b.close()


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    capture_wizard(out_dir)
    capture_report(out_dir)
    print("done")


if __name__ == "__main__":
    main()
