# -*- coding: utf-8 -*-
"""克制动效（v1.4.0 新增）。

4 处动效，全部 QEasingCurve.OutCubic（呼吸点用 InOutSine 做往复脉冲）：
  1. 切步：220ms 淡入 + 12px 横向滑入；finished 回调里清掉
     QGraphicsOpacityEffect（不清掉高分屏下会发虚）。
  2. 步骤指示器：200ms 淡入（状态变化的圆圈）。
  3. 呼吸指示点：仅待机可见的低频透明度脉冲。
  4. 按钮/卡片交互态：走 QSS（ui/theme.py），这里不另起动画。

静默规则：录制开始或窗口最小化时停掉全部周期性动画（呼吸点）；
1 秒功能看门狗（更新已录时长 + 盯 PresentMon）是功能定时器，不归这里管、
不停它。切步这类一次性动效是用户操作的直接反馈，不停。
"""
from PySide6.QtCore import (
    QEasingCurve, QObject, QParallelAnimationGroup, Property,
    QPropertyAnimation,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect

STEP_MS = 220
INDICATOR_MS = 200
BREATH_MS = 1600
SLIDE_PX = 12


class _SlideHelper(QObject):
    """滑入辅助：把 QStackedWidget 的内容边距当作位移用。

    正值 = 左边距（内容从右滑入），负值 = 右边距（内容从左滑入）。
    直接改页面的 pos 会和布局打架，改边距不会。
    """

    def __init__(self, stack):
        super().__init__()
        self._stack = stack
        self._value = 0

    def _get_slide(self):
        return self._value

    def _set_slide(self, value):
        self._value = value
        if value >= 0:
            self._stack.setContentsMargins(value, 0, 0, 0)
        else:
            self._stack.setContentsMargins(0, 0, -value, 0)

    slide = Property(int, _get_slide, _set_slide)


def _stop_transition(stack):
    group = getattr(stack, "_ui_transition", None)
    if group is not None:
        try:
            group.stop()
        except Exception:
            pass
        stack._ui_transition = None
    # 滑入辅助也要一起摘掉，否则它会被 _SlideHelper 提前回收。
    try:
        stack._ui_slide_helper = None
    except Exception:
        pass
    page = stack.currentWidget()
    if page is not None:
        try:
            page.setGraphicsEffect(None)
        except Exception:
            pass
    try:
        stack.setContentsMargins(0, 0, 0, 0)
    except Exception:
        pass


def animate_page_change(stack, new_index, forward=True):
    """切步动效：新页 220ms 淡入 + 12px 横向滑入（OutCubic）。

    forward=True（往下一步）从右滑入，False 从左滑入。
    窗口不可见时直接切页，不启动画。结束后清掉 OpacityEffect、
    复位边距，否则高分屏下页面会一直发虚。
    """
    if stack.currentIndex() == new_index:
        return
    _stop_transition(stack)
    stack.setCurrentIndex(new_index)
    page = stack.currentWidget()
    if page is None or not stack.isVisible():
        return
    effect = QGraphicsOpacityEffect(page)
    effect.setOpacity(0.0)
    page.setGraphicsEffect(effect)
    helper = _SlideHelper(stack)
    # 辅助对象必须挂在 stack 上保活：它是 slide 动画的 target，
    # 局部变量在函数返回后会被 Python 回收，动画就没了 target
    # （QPropertyAnimation 会报 Changing state of an animation without target）。
    stack._ui_slide_helper = helper
    slide_anim = QPropertyAnimation(helper, b"slide")
    slide_anim.setDuration(STEP_MS)
    slide_anim.setStartValue(SLIDE_PX if forward else -SLIDE_PX)
    slide_anim.setEndValue(0)
    slide_anim.setEasingCurve(QEasingCurve.OutCubic)
    fade_anim = QPropertyAnimation(effect, b"opacity")
    fade_anim.setDuration(STEP_MS)
    fade_anim.setStartValue(0.0)
    fade_anim.setEndValue(1.0)
    fade_anim.setEasingCurve(QEasingCurve.OutCubic)
    group = QParallelAnimationGroup(stack)
    group.addAnimation(slide_anim)
    group.addAnimation(fade_anim)

    def _done():
        page.setGraphicsEffect(None)
        stack.setContentsMargins(0, 0, 0, 0)
        stack._ui_transition = None
        stack._ui_slide_helper = None

    group.finished.connect(_done)
    stack._ui_transition = group
    group.start()


def fade_in(widget, ms=INDICATOR_MS):
    """步骤指示器 200ms 淡入：状态变化的圆圈用，结束后清掉 Effect。"""
    if widget is None or not widget.isVisible():
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity")
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)

    def _done():
        widget.setGraphicsEffect(None)

    anim.finished.connect(_done)
    widget._ui_fade = anim
    anim.start()


class BreathingDot:
    """呼吸指示点：透明度 1.0↔0.35 低频脉冲，只在待机且窗口可见时跑。

    stop() 后把 Effect 也摘掉，不留半透明残留、不留高分屏发虚。
    """

    def __init__(self, label):
        self.label = label
        self._effect = None
        self._anim = None
        self._running = False

    def start(self):
        if self._running:
            return
        self._running = True
        self._effect = QGraphicsOpacityEffect(self.label)
        self.label.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity")
        self._anim.setDuration(BREATH_MS)
        self._anim.setLoopCount(-1)
        self._anim.setKeyValueAt(0.0, 1.0)
        self._anim.setKeyValueAt(0.5, 0.35)
        self._anim.setKeyValueAt(1.0, 1.0)
        self._anim.setEasingCurve(QEasingCurve.InOutSine)
        self._anim.start()

    def stop(self):
        if not self._running:
            return
        self._running = False
        try:
            if self._anim is not None:
                self._anim.stop()
        except Exception:
            pass
        self._anim = None
        self._effect = None
        try:
            self.label.setGraphicsEffect(None)
            self.label.setStyleSheet(self.label.styleSheet())
        except Exception:
            pass

    def is_running(self):
        return self._running


class SilenceManager:
    """静默管理器：录制开始 / 窗口最小化时停呼吸点，回到待机且可见时恢复。

    只管周期性动画；1 秒功能看门狗不在这里。
    """

    def __init__(self, dot):
        self._dot = dot
        self._recording = False
        self._minimized = False
        self._dot_visible = True

    def set_recording(self, recording):
        self._recording = bool(recording)
        self.refresh()

    def set_minimized(self, minimized):
        self._minimized = bool(minimized)
        self.refresh()

    def set_dot_visible(self, visible):
        self._dot_visible = bool(visible)
        self.refresh()

    def refresh(self):
        if self._recording or self._minimized or not self._dot_visible:
            self._dot.stop()
        else:
            self._dot.start()
