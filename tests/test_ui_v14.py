# -*- coding: utf-8 -*-
"""v1.4.0 UI 测试：窗口可拉大小、主题切换、说明页、热键映射、动效与静默。

Qt offscreen 测试：必须在 import PySide6 之前置 QT_QPA_PLATFORM=offscreen。
无 Qt / 无 libEGL 的环境跳过（Windows CI 上真跑，见 build-windows-v13.yml
Regression 步骤里的 $LASTEXITCODE 检查）。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from PySide6.QtWidgets import QApplication, QLabel
    from PySide6.QtCore import Qt
    import app_wizard
    from ui import animations as anim
    from ui.tokens import DARK, LIGHT
except ImportError as e:
    print(f"SKIP v1.4.0 UI 测试（PySide6 不可用：{e}）")
    sys.exit(0)

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, ok))
    print(f"{'OK' if ok else 'FAIL'} {name}" + (f"：{detail}" if detail and not ok else ""))
    if not ok:
        raise AssertionError(f"{name} 失败：{detail}")


def _wait_until(cond, timeout_ms=2000):
    """等动效跑完再断言：固定 sleep 在负载大的机器上会抢跑（220ms 动效
    在机器跑满时 400ms 未必够，本地实测 15 次里 1 次抢跑），轮询等完成、
    超时才放弃；断言本身一字不变，动效真不结束仍会失败。"""
    from PySide6.QtCore import QEventLoop, QTimer as _QTW
    loop = QEventLoop()
    timer = _QTW()
    timer.setInterval(20)
    timer.timeout.connect(lambda: loop.quit() if cond() else None)
    _QTW.singleShot(timeout_ms, loop.quit)
    timer.start()
    loop.exec()
    timer.stop()


def main():
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. 动效常量与静默管理器（纯 Qt 对象，不依赖窗口）
    check("动效常量 220/200/12", anim.STEP_MS == 220 and anim.INDICATOR_MS == 200 and anim.SLIDE_PX == 12)
    dot = QLabel("●")
    bd = anim.BreathingDot(dot)
    sm = anim.SilenceManager(bd)
    sm.set_recording(True)
    check("录制时呼吸点停", not bd._running)
    sm.set_recording(False)
    sm.set_dot_visible(True)
    check("停止录制后呼吸点恢复", bd._running)
    sm.set_minimized(True)
    check("最小化时呼吸点停", not bd._running)
    sm.set_minimized(False)
    check("恢复窗口后呼吸点恢复", bd._running)
    sm.set_dot_visible(False)
    check("隐藏点后呼吸点停", not bd._running)
    bd.stop()

    # 2. 窗口可拉大小：最小尺寸 != 最大尺寸（fixed size 时两者相等）
    win = app_wizard.RecorderWindow(app)
    check("窗口不是 fixed size",
          win.window.minimumSize() != win.window.maximumSize())
    _min = win.window.minimumSize()
    check("窗口最小尺寸 680x780", _min.width() == 680 and _min.height() == 780,
          f"{_min.width()}x{_min.height()}")
    _size = win.window.size()
    check("窗口默认尺寸 720x860", _size.width() == 720 and _size.height() == 860,
          f"{_size.width()}x{_size.height()}")

    # 3. 主题切换改样式表（浅色 ↔ 深色）
    win.dark = False
    win._apply_theme()
    check("浅色样式含白卡片", "#FFFFFF" in app.styleSheet())
    win.dark = True
    win._apply_theme()
    check("深色样式含新卡片色", "#14161A" in app.styleSheet())

    # 4. 说明页只显示一次的标志位逻辑（不弹真实对话框，只验 QSettings 读写）
    win.settings.setValue("intro_shown", True)
    check("说明页已读标志可写", win.settings.value("intro_shown", False) in (True, "true", "True"))

    # 5. 热键映射（纯函数）
    check("热键映射 F9", app_wizard.vk_name_for_qt_key(0x01000038) == (0x78, "F9"))
    check("热键映射 F1", app_wizard.vk_name_for_qt_key(0x01000030) == (0x70, "F1"))
    check("热键映射 Z", app_wizard.vk_name_for_qt_key(0x5A) == (0x5A, "Z"))
    check("热键映射数字 5", app_wizard.vk_name_for_qt_key(0x35) == (0x35, "5"))
    check("热键映射修饰键返回空", app_wizard.vk_name_for_qt_key(Qt.Key_Shift) is None)

    # 6. 呼吸点只在待机可见（窗口未 show 时用 isHidden 验显式隐藏状态，
    #    isVisible 要求整条祖先链都可见，未 show 的窗口上恒为假，不能用）
    win.step = 2
    win.recording = True
    win._refresh_all()
    check("记录中呼吸点隐藏", win.idle_dot.isHidden())
    win.step = 1
    win.recording = False
    win._refresh_all()
    check("待机时呼吸点不隐藏", not win.idle_dot.isHidden())

    # 7. 切步动效跑完不出错、效果清干净（HiDPI 发虚的根因就是不清 effect）
    from PySide6.QtWidgets import QStackedWidget, QWidget
    from PySide6.QtCore import QEventLoop, QTimer as _QT
    stack = QStackedWidget()
    stack.addWidget(QWidget())
    stack.addWidget(QWidget())
    stack.show()
    anim.animate_page_change(stack, 1, forward=True)
    check("切步动效启动后页已切", stack.currentIndex() == 1)
    _wait_until(lambda: stack.currentWidget().graphicsEffect() is None)
    check("切步动效结束后 effect 已清", stack.currentWidget().graphicsEffect() is None)
    check("切步动效结束后边距已复位", stack.contentsMargins().left() == 0)
    # 指示器淡入：可见控件上跑完清 effect
    circle = QLabel("1")
    circle.show()
    anim.fade_in(circle)
    _wait_until(lambda: circle.graphicsEffect() is None)
    check("指示器淡入后 effect 已清", circle.graphicsEffect() is None)

    # 8. 回审修：主按钮实色蓝底真渲染出来（不是样式表写了、实际被洗白）。
    #    取开始记录按钮内边距里的像素点（避开居中的白字），应接近浅色强调蓝。
    from PySide6.QtCore import QPoint as _QPoint
    from PySide6.QtGui import QColor as _QColor
    win.dark = False
    win._apply_theme()
    win.window.show()
    app.processEvents()
    _loop3 = QEventLoop()
    _QT.singleShot(300, _loop3.quit)
    _loop3.exec()
    app.processEvents()
    _pix = win.window.grab()
    _img = _pix.toImage()
    _btn = win.start_btn
    _pt = _btn.mapTo(win.window, _QPoint(8, _btn.height() // 2))
    _c = _QColor(_img.pixel(_pt))
    check("开始记录主按钮真渲染出蓝色底",
          abs(_c.red() - 0x25) < 16 and abs(_c.green() - 0x63) < 16
          and abs(_c.blue() - 0xEB) < 16,
          f"RGB=({_c.red()},{_c.green()},{_c.blue()})")
    # 主按钮 48 高、圆角 24 = 胶囊；保存/卸载确认按钮同高（静态断言在
    # test_wizard §10d，这里只验向导三处主按钮的高）。
    check("向导主按钮高 48",
          win.start_btn.minimumHeight() == 48 and win.stop_btn.minimumHeight() == 48
          and win.open_report_btn.minimumHeight() == 48, "")

    print("v1.4.0 UI 测试全部通过")


if __name__ == "__main__":
    main()
