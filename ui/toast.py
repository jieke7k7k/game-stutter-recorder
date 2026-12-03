# -*- coding: utf-8 -*-
"""录制提示浮窗（v1.5.0 新增）。

热键（默认 F9）在游戏里按下时，向导窗口被游戏盖住，用户看不到
第 2 页的“● 正在记录”，等于静默开始——这是 v1.4.0 的体验缺口。
这个浮窗补上那一句提示：开始/停止时在屏幕右下角飘 2 秒。

关键约束（游戏里弹出来也不能添乱）：
  - 绝不抢焦点：Qt.Tool + WA_ShowWithoutActivating，游戏不会被顶掉、
    不会最小化；浮窗只是盖在上面一层。
  - 点不穿：WindowTransparentForInput + WindowDoesNotAcceptFocus——浮窗
    飘着的 2 秒里点游戏右下角（比如小地图），点击会穿过去，不会被浮窗
    吃掉、也不会激活浮窗。
  - 录制中不常驻：只在开始/停止那一刻出现一次，2 秒后自己淡出消失，
    不跟 v1.4.0 的录制静默规则冲突（没有周期性动画/重绘）。
  - 单实例复用：连按热键只换文案、重置计时，不叠窗。
  - 只有热键触发才飘：点按钮开始/停止时向导就在眼前，不需要它。
  - 始终深色药丸：游戏画面深浅不定，深色底 + 白字在任何画面上都看得清。
"""

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from ui.tokens import DARK

SHOW_MS = 2000
FADE_MS = 200
MARGIN = 24
RADIUS = 12


class RecordingToast(QWidget):
    """右下角一次性提示浮窗，可复用。"""

    def __init__(self):
        super().__init__(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._label = QLabel("", self)
        self._label.setStyleSheet(
            "background-color: %s;"
            "color: %s;"
            "border: 1px solid %s;"
            "border-radius: %dpx;"
            "padding: 12px 18px;"
            "font-size: 14px;" % (DARK["card"], DARK["text"], DARK["border"], RADIUS)
        )
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)
        self._fade = None

    def show_message(self, text):
        """显示一句提示，2 秒后淡出；正显示时再调只换文案、重置计时。"""
        self._label.setText(text)
        self._label.adjustSize()
        self.adjustSize()
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(
            geo.right() - self.width() - MARGIN,
            geo.bottom() - self.height() - MARGIN,
        )
        if self._fade is not None:
            self._fade.stop()
            self._fade = None
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self._hide_timer.start(SHOW_MS)

    def _fade_out(self):
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(FADE_MS)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.finished.connect(self.hide)
        self._fade.start()
