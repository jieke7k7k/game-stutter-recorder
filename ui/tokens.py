# -*- coding: utf-8 -*-
"""设计 Tokens：唯一事实来源（v1.4.0 新增）。

纯数据，不 import Qt，测试可直接断言。

色值：g 冻结任务单原样（浅/深两套 + 强调色 + 语义徽章色），一字不改。
形状与字号：按计划 §7.1，FlClash 补形状、层级与字号——
  卡片圆角 16（FlClash md，g 任务单的 12 在此让位，见计划 §7.1）、
  主按钮全胶囊（半径 = 高/2，QSS 里写 24，按钮高 ≤48 时即胶囊）、
  页标题 24 w600、正文 17、小标题 13、标签 12/11（iOS 刻度）。
表面层级：靠色阶深浅拉开（window < card < hover），描边只留 1px 淡边、
  只用在输入框/下拉上，卡片本身不靠描边（FlClash 做法）。
"""
# g 任务单色值（原样）
LIGHT = {
    "window": "#F6F7F9",
    "card": "#FFFFFF",
    "hover": "#F1F3F6",
    "border": "rgba(15,23,42,0.08)",
    "focus": "rgba(37,99,235,0.55)",
    "text": "#111827",
    "secondary": "#4B5563",
    "faint": "#9CA3AF",
    "accent": "#2563EB",
    "accent_hover": "#1D4ED8",
    "accent_pressed": "#1E40AF",
    "on_accent": "#FFFFFF",
    # 旧键名兼容（v1.1/v1.3 的 build_qss 与测试沿用这些键）：
    "muted": "#4B5563",
    "small": "#4B5563",
    "pill": "#F1F3F6",
    "primary_bg": "#2563EB",
    "primary_fg": "#FFFFFF",
    "input_bg": "#FFFFFF",
}
DARK = {
    "window": "#0B0C0E",
    "card": "#14161A",
    "hover": "#1C1F26",
    "border": "rgba(255,255,255,0.08)",
    "focus": "rgba(59,130,246,0.65)",
    "text": "#F3F4F6",
    "secondary": "#9CA3AF",
    "faint": "#6B7280",
    "accent": "#3B82F6",
    "accent_hover": "#60A5FA",
    "accent_pressed": "#2563EB",
    "on_accent": "#FFFFFF",
    # 旧键名兼容：
    "muted": "#9CA3AF",
    "small": "#9CA3AF",
    "pill": "#1C1F26",
    "primary_bg": "#3B82F6",
    "primary_fg": "#FFFFFF",
    "input_bg": "#14161A",
}

# 两套主题必须齐全的键（测试断言用）
REQUIRED_KEYS = (
    "window", "card", "hover", "border", "focus", "text", "secondary",
    "faint", "accent", "accent_hover", "accent_pressed", "on_accent",
    "muted", "small", "pill", "primary_bg", "primary_fg", "input_bg",
)

# 语义徽章色（g 任务单原样，只用于状态/结论徽章）
SEMANTIC = {
    "normal": "#10B981",
    "warning": "#F59E0B",
    "severe": "#EF4444",
}


def _hex_to_rgb(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def badge_colors(hex_color):
    """徽章三色：底色 = 色值 12% 透明度，边框 = 25% 透明度，文字 = 原色。

    返回 rgba() 写法，QSS 与报告 CSS 通用（QSS 的 8 位 hex 是 #AARRGGBB，
    与 CSS 的 #RRGGBBAA 顺序相反，所以不用 8 位 hex，统一用 rgba()）。
    """
    r, g, b = _hex_to_rgb(hex_color)
    return {
        "bg": f"rgba({r},{g},{b},0.12)",
        "border": f"rgba({r},{g},{b},0.25)",
        "text": hex_color,
    }


# 间距网格（g 任务单，单位 px）
SPACING = (4, 8, 12, 16, 20, 24)
CARD_PADDING = 20  # 卡片内边距下限（g 任务单：≥20px）

# 圆角（单位 px）：卡片 16（FlClash md）；主/次按钮胶囊（半径 ≥ 高/2，
# QSS 写死 24/18，按钮高 ≤48/36 时即全胶囊）；输入框 8（g 任务单原样）；
# 徽章 6（g 任务单原样）；弹窗 24（FlClash xl）。
RADIUS = {
    "card": 16,
    "input": 8,
    "primary": 24,
    "secondary": 18,
    "badge": 6,
    "dialog": 24,
    "pill": 16,
}

# 字体栈：Segoe UI Variable / Microsoft YaHei UI 优先（g 任务单）
FONT_FAMILY = '"Segoe UI Variable", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", system-ui, sans-serif'
# 数字等宽栈（FlClash 用 JetBrains Mono；Qt 侧用系统等宽字体，计时器等数字显示用）
MONO_FONT_FAMILY = '"Cascadia Mono", Consolas, "Microsoft YaHei UI", monospace'

# 字号刻度（FlClash / iOS Dynamic Type，单位 px）：(字号, 字重)
TYPE = {
    "page_title": (24, 600),
    "section": (20, 600),
    "headline": (17, 600),
    "body": (17, 400),
    "footnote": (13, 400),
    "caption": (12, 400),
}
