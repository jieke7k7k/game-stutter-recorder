# -*- coding: utf-8 -*-
"""主题：由 Tokens 拼 QSS + DWM 暗黑标题栏 + 报告深色注入（v1.4.0 新增）。

build_qss(t) 保持 v1.1 的签名（传 LIGHT/DARK 字典），但按新 Tokens
重写：主按钮实色胶囊（默认/悬停/按下/禁用四态齐全）、卡片 16 圆角、
输入框焦点边框用 Tokens 的 focus 色。
detect_system_dark()、DARK_CSS_FOR_REPORT、inject_report_dark_css
从 app_wizard.py / app_qt.py 搬过来，逻辑不变，只更新色值到新 Tokens；
两个入口文件改从这里 re-export，消灭双份实现漂移。
"""
from .tokens import FONT_FAMILY, RADIUS


def build_qss(t):
    """根据主题字典拼 QSS，下拉仍用 Fusion 系统箭头，不用字母 v 冒充。

    四态：primary（默认/悬停/按下/禁用）、secondary、toggle、link 都有
    hover/pressed/disabled；输入框有 focus 态。QSS 不支持变量，
    每次切换主题就重新拼一份重设。
    """
    return f"""
QWidget {{ background: {t['window']}; color: {t['text']};
  font-family: {FONT_FAMILY}; font-size: 17px; }}
QFrame#card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: {RADIUS['card']}px; }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {t['muted']}; font-size: 13px; }}
QLabel#small {{ color: {t['small']}; font-size: 13px; }}
QLabel#pill {{ background: {t['pill']}; border-radius: {RADIUS['pill']}px; padding: 8px 16px; }}
QLineEdit, QComboBox {{ background: {t['input_bg']}; color: {t['text']};
  border: 1px solid {t['border']}; border-radius: {RADIUS['input']}px; padding: 8px 10px; min-height: 28px; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {t['focus']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QLineEdit {{ border: none; background: transparent; }}
QComboBox QAbstractItemView {{ background: {t['input_bg']}; color: {t['text']};
  border: 1px solid {t['border']}; selection-background-color: {t['accent']};
  selection-color: {t['on_accent']}; outline: 0; }}
QComboBox:disabled {{ color: {t['faint']}; background: {t['pill']}; }}
QPushButton#primary {{ background: {t['accent']}; color: {t['on_accent']};
  border: none; border-radius: {RADIUS['primary']}px; padding: 12px 20px; font-weight: 600; }}
QPushButton#primary:hover {{ background: {t['accent_hover']}; }}
QPushButton#primary:pressed {{ background: {t['accent_pressed']}; }}
QPushButton#primary:disabled {{ background: {t['hover']}; color: {t['faint']}; }}
QPushButton#secondary {{ background: {t['card']}; color: {t['text']};
  border: 1px solid {t['border']}; border-radius: {RADIUS['secondary']}px; padding: 8px 14px; }}
QPushButton#secondary:hover {{ background: {t['hover']}; }}
QPushButton#secondary:pressed {{ background: {t['hover']}; }}
QPushButton#secondary:disabled {{ color: {t['faint']}; }}
QPushButton#link {{ background: transparent; border: none; color: {t['text']};
  text-decoration: underline; padding: 0px; text-align: left; }}
QPushButton#link:hover {{ color: {t['accent']}; }}
QPushButton#link:disabled {{ color: {t['faint']}; text-decoration: none; }}
QPushButton#toggle {{ background: transparent; color: {t['small']};
  border: 1px solid {t['border']}; border-radius: {RADIUS['pill']}px; padding: 6px 14px; }}
QPushButton#toggle:hover {{ background: {t['hover']}; color: {t['text']}; }}
QPushButton#toggle:pressed {{ background: {t['hover']}; }}
QDialog {{ background: {t['window']}; }}
"""


def detect_system_dark():
    """跟随系统。Qt 6.5+ 有 colorScheme，老版本没有就默认浅色，不崩溃。"""
    try:
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import Qt
        scheme = QApplication.styleHints().colorScheme()
        return scheme == Qt.ColorScheme.Dark
    except Exception:
        return False


def apply_dark_title_bar(window, dark):
    """DWM 沉浸式暗黑标题栏（Windows 才有，失败静默跳过）。

    DWMWA_USE_IMMERSIVE_DARK_MODE = 20（Win 11），失败回落 19（Win 10
    20H1+）；全程 try/except，标题栏颜色不对也不影响功能。
    须真机目视确认：Linux offscreen 截不到标题栏。
    """
    try:
        import ctypes
        import sys
        if sys.platform != "win32":
            return False
        hwnd = int(window.winId())
        value = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):
            try:
                res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
                if res == 0:
                    return True
            except Exception:
                continue
        return False
    except Exception:
        return False


# v1.1 的 P0-1 修复原样保留（色值已换新 Tokens）：原注入 CSS 盖不住内联样式，
# 深色下次要文字在深色卡片上对比度不够，必须用 !important 覆盖。
# 新报告模板自带 prefers-color-scheme 暗色，inject_report_dark_css 遇到它会
# 直接返回；这里只作旧报告/旧调用方的安全网。
DARK_CSS_FOR_REPORT = """<style>
@media (prefers-color-scheme: dark) {
  body { background: #0B0C0E; color: #F3F4F6; }
  .box, .conclusion { background: #14161A; border-color: rgba(255,255,255,0.08); }
  th { color: #9CA3AF; border-color: rgba(255,255,255,0.08); }
  td { border-color: rgba(255,255,255,0.08); }
  td[style] { color: #F3F4F6 !important; }
  .muted { color: #9CA3AF; }
  .conclusion { border-left-color: #3B82F6; }
}
</style>
"""


def inject_report_dark_css(report_path):
    """报告 HTML 追加深色媒体查询，失败静默跳过，不影响分析结果。

    新模板已含 prefers-color-scheme: dark 时直接返回，不重复注入。
    """
    try:
        from pathlib import Path
        p = Path(report_path)
        text = p.read_text(encoding="utf-8")
        if "prefers-color-scheme: dark" in text:
            return
        if "</head>" in text:
            text = text.replace("</head>", DARK_CSS_FOR_REPORT + "</head>", 1)
            p.write_text(text, encoding="utf-8")
    except Exception:
        pass
