"""深色主题常量（参考千川混剪复刻版的配色与样式）。"""

# 背景层级
BG_BASE = "#020711"
BG_SHELL = "#030a13"
BG_PANEL = "#04101c"

# 卡片层级
CARD_1 = "#06111f"
CARD_2 = "#061421"
CARD_3 = "#071626"
CARD_4 = "#071827"
CARD_HOVER = "#0a1e30"
SLOT_BG = "#0a1826"
SLOT_BORDER = "#0b2137"

# 品牌青
TEAL = "#0f766e"
TEAL_BRIGHT = "#11998e"
TEAL_DEEP = "#0a5a54"
ACCENT = "#32dcff"
ACCENT_GLOW = "#39ffd7"
ACCENT_MINT = "#73f4c3"

# 文字
TEXT_PRIMARY = "#e7f0f2"
TEXT_MAIN = "#d8fbff"
TEXT_BODY = "#c8e7f4"
TEXT_DIM = "#b8d5df"
TEXT_MUTED = "#9cc8dc"
TEXT_GHOST = "#567486"

# 状态
WARN = "#ffd166"
DANGER = "#ff6f9f"
DANGER_BG = "#3b111d"
OK = ACCENT_MINT

# 布局
WINDOW_DEFAULT_W = 1280
WINDOW_DEFAULT_H = 820
WINDOW_MIN_W = 1080
WINDOW_MIN_H = 600
LEFT_PANE_W = 470
PAD_OUTER = (22, 18, 22, 16)

# 字号
_FONT_CANDIDATES = {
    "darwin": ["PingFang SC", "Hiragino Sans GB", "Heiti SC", "Helvetica Neue", "Arial"],
    "win32": ["Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "SimHei", "Arial"],
}
_FONT_CANDIDATES_DEFAULT = ["Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Micro Hei", "Arial"]

FONT_FAMILY = "PingFang SC"
FONT_TITLE = (FONT_FAMILY, 17, "bold")
FONT_HEAD = (FONT_FAMILY, 13, "bold")
FONT_LABEL = (FONT_FAMILY, 11)
FONT_BODY = (FONT_FAMILY, 11)
FONT_SMALL = (FONT_FAMILY, 10)
FONT_TINY = (FONT_FAMILY, 9)
FONT_MONO = ("Menlo", 10)


def init_fonts(root=None):
    global FONT_FAMILY, FONT_TITLE, FONT_HEAD, FONT_LABEL, FONT_BODY, FONT_SMALL, FONT_TINY, FONT_MONO
    try:
        import sys
        from tkinter import font as tkfont
        families = set(tkfont.families(root))
    except Exception:
        return FONT_FAMILY
    cands = _FONT_CANDIDATES.get(sys.platform, _FONT_CANDIDATES_DEFAULT)
    picked = next((n for n in cands if n in families), None)
    if not picked:
        return FONT_FAMILY
    FONT_FAMILY = picked
    FONT_TITLE = (picked, 17, "bold")
    FONT_HEAD = (picked, 13, "bold")
    FONT_LABEL = (picked, 11)
    FONT_BODY = (picked, 11)
    FONT_SMALL = (picked, 10)
    FONT_TINY = (picked, 9)
    if sys.platform == "darwin":
        FONT_MONO = ("Menlo", 10)
    elif sys.platform == "win32":
        FONT_MONO = ("Consolas", 10)
    return picked
