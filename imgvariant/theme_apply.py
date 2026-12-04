"""Tk 主题注册与深色卡片辅助函数。"""
import tkinter as tk
from tkinter import ttk

from . import theme as T


def apply_theme(root: tk.Tk) -> ttk.Style:
    T.init_fonts(root)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=T.BG_BASE)

    style.configure("TFrame", background=T.BG_PANEL)
    style.configure("Shell.TFrame", background=T.BG_SHELL)
    style.configure("Card.TFrame", background=T.CARD_1)
    style.configure("CardAlt.TFrame", background=T.CARD_2)

    style.configure("TLabel", background=T.BG_PANEL, foreground=T.TEXT_BODY, font=T.FONT_BODY)
    style.configure("Shell.TLabel", background=T.BG_SHELL, foreground=T.TEXT_MAIN)
    style.configure("Card.TLabel", background=T.CARD_1, foreground=T.TEXT_BODY, font=T.FONT_BODY)
    style.configure("Head.TLabel", background=T.CARD_1, foreground=T.TEXT_MAIN, font=T.FONT_HEAD)
    style.configure("Title.TLabel", background=T.BG_SHELL, foreground=T.TEXT_MAIN, font=T.FONT_TITLE)
    style.configure("Sub.TLabel", background=T.BG_SHELL, foreground=T.TEXT_MUTED, font=T.FONT_SMALL)
    style.configure("Muted.TLabel", background=T.CARD_1, foreground=T.TEXT_GHOST, font=T.FONT_TINY)
    style.configure("CardAlt.TLabel", background=T.CARD_2, foreground=T.TEXT_BODY, font=T.FONT_BODY)

    style.configure("TCheckbutton", background=T.CARD_1, foreground=T.TEXT_BODY,
                    font=T.FONT_BODY, focuscolor=T.CARD_1)
    style.map("TCheckbutton",
              background=[("active", T.CARD_2)],
              foreground=[("disabled", T.TEXT_GHOST)])

    style.configure("Primary.TButton", background=T.TEAL, foreground=T.TEXT_MAIN,
                    font=(T.FONT_FAMILY, 11, "bold"), borderwidth=0,
                    focusthickness=0, padding=(18, 9))
    style.map("Primary.TButton",
              background=[("active", T.TEAL_BRIGHT), ("pressed", T.TEAL_DEEP),
                          ("disabled", T.CARD_3)],
              foreground=[("disabled", T.TEXT_GHOST)])

    style.configure("Neutral.TButton", background=T.CARD_3, foreground=T.TEXT_BODY,
                    font=T.FONT_BODY, borderwidth=0, padding=(14, 7))
    style.map("Neutral.TButton",
              background=[("active", T.CARD_4), ("disabled", T.CARD_2)],
              foreground=[("disabled", T.TEXT_GHOST)])

    style.configure("Tiny.TButton", background=T.CARD_3, foreground=T.TEXT_MUTED,
                    font=T.FONT_TINY, borderwidth=0, padding=(8, 3))
    style.map("Tiny.TButton", background=[("active", T.CARD_4)])

    style.configure("TEntry", fieldbackground=T.CARD_2, background=T.CARD_2,
                    foreground=T.TEXT_PRIMARY, insertcolor=T.ACCENT,
                    bordercolor=T.SLOT_BORDER, lightcolor=T.SLOT_BORDER,
                    darkcolor=T.SLOT_BORDER, padding=(6, 4))
    style.map("TEntry", fieldbackground=[("readonly", T.CARD_1)])

    style.configure("Accent.TEntry", fieldbackground=T.CARD_3, background=T.CARD_3,
                    foreground=T.TEXT_PRIMARY, insertcolor=T.ACCENT,
                    bordercolor=T.CARD_3, lightcolor=T.CARD_3, darkcolor=T.CARD_3,
                    focuswidth=0, focuscolor=T.CARD_3, padding=(6, 4))
    style.map("Accent.TEntry", fieldbackground=[("readonly", T.CARD_1)])

    style.configure("Tab.TButton", background=T.BG_SHELL, foreground=T.TEXT_MUTED,
                    font=(T.FONT_FAMILY, 11), borderwidth=0, focusthickness=0,
                    padding=(16, 7))
    style.map("Tab.TButton", background=[("active", T.CARD_2)],
              foreground=[("active", T.TEXT_MAIN)])
    style.configure("TabActive.TButton", background=T.TEAL, foreground=T.TEXT_MAIN,
                    font=(T.FONT_FAMILY, 11, "bold"), borderwidth=0, focusthickness=0,
                    padding=(16, 7))
    style.map("TabActive.TButton", background=[("active", T.TEAL_BRIGHT)])

    style.configure("ToggleOn.TButton", background=T.TEAL, foreground=T.TEXT_MAIN,
                    font=(T.FONT_FAMILY, 10), borderwidth=0, focusthickness=0,
                    padding=(8, 3))
    style.map("ToggleOn.TButton", background=[("active", T.TEAL_BRIGHT)])
    style.configure("ToggleOff.TButton", background=T.CARD_2, foreground=T.TEXT_MUTED,
                    font=(T.FONT_FAMILY, 10), borderwidth=0, focusthickness=0,
                    padding=(8, 3))
    style.map("ToggleOff.TButton", background=[("active", T.CARD_3)])

    style.configure("TSpinbox", fieldbackground=T.CARD_2, background=T.CARD_2,
                    foreground=T.TEXT_PRIMARY, insertcolor=T.ACCENT,
                    arrowcolor=T.TEXT_MUTED, bordercolor=T.SLOT_BORDER,
                    lightcolor=T.SLOT_BORDER, darkcolor=T.SLOT_BORDER,
                    padding=(6, 4))

    style.configure("TProgressbar", background=T.TEAL_BRIGHT,
                    troughcolor=T.CARD_2, bordercolor=T.CARD_2,
                    lightcolor=T.TEAL_BRIGHT, darkcolor=T.TEAL_BRIGHT, thickness=6)

    style.configure("TSeparator", background=T.SLOT_BORDER)

    style.configure("Dark.Horizontal.TScrollbar", background=T.CARD_3,
                    troughcolor=T.BG_SHELL, bordercolor=T.BG_SHELL,
                    arrowcolor=T.TEXT_GHOST, lightcolor=T.CARD_3,
                    darkcolor=T.CARD_3, gripcount=0, arrowsize=12, width=8)
    style.map("Dark.Horizontal.TScrollbar", background=[("active", T.TEAL_DEEP)])

    style.configure("Dark.Vertical.TScrollbar", background=T.CARD_3,
                    troughcolor=T.BG_SHELL, bordercolor=T.BG_SHELL,
                    arrowcolor=T.TEXT_GHOST, lightcolor=T.CARD_3,
                    darkcolor=T.CARD_3, gripcount=0, arrowsize=12, width=8)
    style.map("Dark.Vertical.TScrollbar", background=[("active", T.TEAL_DEEP)])

    root.option_add("*TCombobox*Listbox.background", T.CARD_2)
    root.option_add("*TCombobox*Listbox.foreground", T.TEXT_PRIMARY)
    root.option_add("*TCombobox*Listbox.selectBackground", T.TEAL)
    root.option_add("*TCombobox*Listbox.selectForeground", T.TEXT_MAIN)
    return style


def card_frame(parent, alt: bool = False) -> ttk.Frame:
    return ttk.Frame(parent, style="CardAlt.TFrame" if alt else "Card.TFrame")


def card_head(parent, text: str, hint: str = "", center: bool = False) -> ttk.Frame:
    """卡片标题行：默认左侧标题 + 右侧提示；center=True 时标题与提示居中。"""
    row = ttk.Frame(parent, style="Card.TFrame")
    row.pack(fill="x", padx=12, pady=(10, 2))
    if center:
        ttk.Label(row, text=text, style="Head.TLabel").pack()
        if hint:
            ttk.Label(row, text=hint, style="Muted.TLabel").pack()
    else:
        ttk.Label(row, text=text, style="Head.TLabel").pack(side="left")
        if hint:
            ttk.Label(row, text=hint, style="Muted.TLabel").pack(side="right")
    return row


def plain_text(widget: tk.Text) -> None:
    widget.configure(
        bg=T.CARD_1, fg=T.TEXT_BODY, insertbackground=T.ACCENT,
        selectbackground=T.TEAL_DEEP, selectforeground=T.TEXT_MAIN,
        relief="flat", borderwidth=0, highlightthickness=0,
        font=T.FONT_MONO, wrap="word", padx=10, pady=8)


def plain_canvas(widget: tk.Canvas) -> None:
    widget.configure(bg=T.BG_PANEL, highlightthickness=0, borderwidth=0, relief="flat")
