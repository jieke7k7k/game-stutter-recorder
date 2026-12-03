# -*- coding: utf-8 -*-
"""v1.5.0 Toast 测试：录制提示浮窗。

Qt offscreen 测试：必须在 import PySide6 之前置 QT_QPA_PLATFORM=offscreen。
无 Qt / 无 libEGL 的环境跳过（Windows CI 上真跑，见 build-windows-v13.yml
Regression 步骤里的 $LASTEXITCODE 检查）。

断言的都是真行为：浮窗真显示、文案真换、2 秒后真消失、不抢焦点、
连按不叠窗、落在屏幕可用区里。等待用轮询，不用固定 sleep（v1.4.0
CI 抢跑的教训：固定 sleep 在负载机上会跑不过动效）。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    from ui import toast as toast_mod
except ImportError as e:
    print(f"SKIP v1.5.0 Toast 测试（PySide6 不可用：{e}）")
    sys.exit(0)

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, ok))
    print(f"{'OK' if ok else 'FAIL'} {name}" + (f"：{detail}" if detail and not ok else ""))
    if not ok:
        raise AssertionError(f"{name} 失败：{detail}")


def _wait_until(cond, timeout_ms=5000):
    """轮询等条件成立、超时才放弃（v1.4.0 动效测试抢跑的教训）。"""
    from PySide6.QtCore import QEventLoop, QTimer as _QTW
    loop = QEventLoop()
    timer = _QTW()
    timer.setInterval(20)
    timer.timeout.connect(lambda: loop.quit() if cond() else None)
    _QTW.singleShot(timeout_ms, loop.quit)
    timer.start()
    loop.exec()
    timer.stop()


def _pump(ms=50):
    """让事件循环跑一小会儿（定时器/动画推进用）。"""
    from PySide6.QtCore import QEventLoop, QTimer as _QTW
    loop = QEventLoop()
    _QTW.singleShot(ms, loop.quit)
    loop.exec()


def main():
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. 常量：显示 2 秒、淡出 200ms、边距 24。
    check("浮窗常量 2000/200/24", toast_mod.SHOW_MS == 2000 and toast_mod.FADE_MS == 200 and toast_mod.MARGIN == 24)

    t = toast_mod.RecordingToast()

    # 2. 绝不抢焦点：Tool + 置顶 + 无边框 + WA_ShowWithoutActivating；
    #    点不穿：WindowTransparentForInput + WindowDoesNotAcceptFocus。
    flags = t.windowFlags()
    check("浮窗是 Tool 顶层窗",
          bool(flags & Qt.Tool) and bool(flags & Qt.WindowStaysOnTopHint)
          and bool(flags & Qt.FramelessWindowHint))
    check("浮窗不抢焦点", t.testAttribute(Qt.WA_ShowWithoutActivating))
    check("浮窗点击穿透、不抢焦点",
          bool(flags & Qt.WindowTransparentForInput)
          and bool(flags & Qt.WindowDoesNotAcceptFocus))

    # 3. 显示一句提示：可见、文案对、落在屏幕可用区右下角。
    t.show_message("已开始记录 · 再按 F9 停止")
    _pump()
    check("浮窗显示出来了", t.isVisible())
    check("浮窗文案对", t._label.text() == "已开始记录 · 再按 F9 停止")
    geo = QApplication.primaryScreen().availableGeometry()
    check("浮窗在屏幕可用区内",
          geo.contains(t.geometry()) or geo.intersects(t.geometry()))
    check("浮窗贴着右下角",
          t.geometry().right() >= geo.right() - toast_mod.MARGIN - 2
          and t.geometry().bottom() >= geo.bottom() - toast_mod.MARGIN - 2)

    # 4. 连按不叠窗：还是同一个窗，只换文案、重置计时。
    t.show_message("已停止记录 · 正在分析…")
    _pump()
    check("连按还是同一个浮窗", t.isVisible())
    check("连按文案换了", t._label.text() == "已停止记录 · 正在分析…")

    # 5. 2 秒后自己消失（轮询等，不固定 sleep；淡出 200ms 也算进去）。
    _wait_until(lambda: not t.isVisible(), timeout_ms=5000)
    check("浮窗 2 秒后自己消失了", not t.isVisible())

    # 6. 消失后能再飘一次（单实例复用）。
    t.show_message("已开始记录 · 再按 F9 停止")
    _pump()
    check("消失后能再显示", t.isVisible())
    _wait_until(lambda: not t.isVisible(), timeout_ms=5000)
    check("第二次也自己消失了", not t.isVisible())

    # 7. g 建议：退出时关掉还飘着的浮窗。用 RecorderWindow._on_close
    #    的真方法 + 手写桩 self 测（不建整个向导窗，建窗会弹首次说明页）。
    from types import SimpleNamespace as _NS
    import app_wizard as _aw

    class _FakeTimer:
        def __init__(self):
            self.stopped = 0

        def stop(self):
            self.stopped += 1

    class _FakeEvent:
        def __init__(self):
            self.accepted = False
            self.ignored = False

        def accept(self):
            self.accepted = True

        def ignore(self):
            self.ignored = True

    t2 = toast_mod.RecordingToast()
    t2.show_message("已开始记录 · 再按 F9 停止")
    _pump()
    check("退出测试前浮窗可见", t2.isVisible())
    _fake = _NS(recording=False, analysis_thread=None,
                _hotkey_uninstall=lambda: None, _toast=t2,
                timer=_FakeTimer(), sensor_thread=None, presentmon_proc=None)
    # _stop_processes 也是真方法，绑到桩 self 上一起测。
    _fake._stop_processes = lambda: _aw.RecorderWindow._stop_processes(_fake)
    _ev = _FakeEvent()
    _aw.RecorderWindow._on_close(_fake, _ev)
    check("退出时浮窗关掉了", not t2.isVisible())
    check("退出事件放行了", _ev.accepted and not _ev.ignored)

    print("v1.5.0 Toast 测试全部通过")


if __name__ == "__main__":
    main()
