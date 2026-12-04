"""桌面界面：深色双栏布局（参考千川混剪复刻版风格）。"""
import json
import os
import queue
import sys
import random
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

from . import generator


def _open_path(path):
    """跨平台打开文件/文件夹。"""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            _open_path(path)
        else:
            os.system(f'xdg-open "{path}"')
    except Exception:
        pass
from . import transforms
from . import theme as T
from .theme_apply import apply_theme, card_frame, card_head, plain_text, plain_canvas

class ToggleCard:
    """带边框的开关卡片：整卡可点击，亮起即开启。"""
    def __init__(self, parent, text, variable):
        self.text = text
        self.var = variable
        self.frame = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                              highlightbackground=T.SLOT_BORDER, cursor="hand2")
        self.inner = tk.Frame(self.frame, bg=T.CARD_2)
        self.inner.pack(expand=True)
        self.label = tk.Label(self.inner, text=text, bg=T.CARD_2, fg=T.TEXT_MUTED,
                              font=T.FONT_BODY)
        self.label.pack(padx=10, pady=6)
        for w in (self.frame, self.inner, self.label):
            w.bind("<Button-1>", lambda e: self._flip())
        variable.trace_add("write", lambda *a: self._sync())
        self._sync()

    def _flip(self):
        self.var.set(not self.var.get())

    def _sync(self):
        on = bool(self.var.get())
        bg = T.TEAL_DEEP if on else T.CARD_2
        border = T.TEAL_BRIGHT if on else T.SLOT_BORDER
        self.label.configure(bg=bg, fg=(T.TEXT_MAIN if on else T.TEXT_MUTED))
        self.inner.configure(bg=bg)
        self.frame.configure(bg=bg, highlightbackground=border)

    def grid(self, **kw):
        return self.frame.grid(**kw)


class MirrorCard:
    """三态镜像卡片：点击循环 关闭 → 横向 → 纵向。"""
    def __init__(self, parent, text, variable):
        self.text = text
        self.var = variable
        self.frame = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                              highlightbackground=T.SLOT_BORDER, cursor="hand2")
        self.inner = tk.Frame(self.frame, bg=T.CARD_2)
        self.inner.pack(expand=True)
        self.label = tk.Label(self.inner, text=text, bg=T.CARD_2, fg=T.TEXT_MUTED,
                              font=T.FONT_BODY)
        self.label.pack(padx=10, pady=6)
        for w in (self.frame, self.inner, self.label):
            w.bind("<Button-1>", lambda e: self._cycle())
        variable.trace_add("write", lambda *a: self._sync())
        self._sync()

    def _cycle(self):
        nxt = {"off": "h", "h": "v", "v": "off"}.get(self.var.get(), "off")
        self.var.set(nxt)

    def _sync(self):
        mode = self.var.get()
        if mode == "h":
            bg, border = T.TEAL_DEEP, T.TEAL_BRIGHT
            self.label.configure(text=self.text + "·横向", bg=bg, fg=T.TEXT_MAIN)
        elif mode == "v":
            bg, border = T.TEAL_DEEP, T.TEAL_BRIGHT
            self.label.configure(text=self.text + "·纵向", bg=bg, fg=T.TEXT_MAIN)
        else:
            bg, border = T.CARD_2, T.SLOT_BORDER
            self.label.configure(text=self.text, bg=bg, fg=T.TEXT_MUTED)
        self.inner.configure(bg=bg)
        self.frame.configure(bg=bg, highlightbackground=border)

    def grid(self, **kw):
        return self.frame.grid(**kw)


CAT_TOGGLE_DEFAULTS = {
    "主图": {"recompose": False, "frame": False, "watermark": False, "darkwm": True},
    "SKU": {"recompose": False, "frame": True, "watermark": True, "darkwm": True},
    "详情页": {"recompose": False, "frame": False, "watermark": False, "darkwm": True},
}

class App:
    def __init__(self, root):
        self.root = root
        apply_theme(root)
        self.root.title("主图 / SKU / 详情页 批量差异化生成器")
        self.root.geometry(f"{T.WINDOW_DEFAULT_W}x{T.WINDOW_DEFAULT_H}")
        self.root.minsize(T.WINDOW_MIN_W, T.WINDOW_MIN_H)
        self.root.configure(bg=T.BG_BASE)
        self._msg_q = queue.Queue()
        self._thumbs = []
        self.thumb_canvases = {}
        self.thumb_frames = {}
        self.src_vars = {c: tk.StringVar() for c in ("主图", "SKU", "详情页")}
        self.allow_bg = {"主图": tk.BooleanVar(value=False),
                         "SKU": tk.BooleanVar(value=False),
                         "详情页": tk.BooleanVar(value=False)}
        self.allow_badge = {"主图": tk.BooleanVar(value=True),
                            "SKU": tk.BooleanVar(value=True),
                            "详情页": tk.BooleanVar(value=False)}
        self.mirror_mode_var = {"主图": tk.StringVar(value="off"),
                                 "SKU": tk.StringVar(value="off"),
                                 "详情页": tk.StringVar(value="off")}
        cats = ("主图", "SKU", "详情页")
        self.intensity_vars = {c: tk.StringVar(value="中") for c in cats}
        self.protect_color_vars = {c: tk.BooleanVar(value=True) for c in cats}
        self.protect_pixels_vars = {c: tk.BooleanVar(value=True) for c in cats}
        self.opt_vars = {c: {} for c in cats}

        # 自定义素材存放文件夹：自动建立并预填路径；打包后放在 exe 同目录，便于用户增删素材
        if getattr(sys, "frozen", False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assets_root = os.path.join(base_dir, "custom_assets")
        old_badge_dir = os.path.join(self.assets_root, "角标")
        logo_dir = os.path.join(self.assets_root, "logo")
        if os.path.isdir(old_badge_dir) and not os.path.isdir(logo_dir):
            try:
                os.rename(old_badge_dir, logo_dir)
            except OSError:
                pass
        old_wm_dir = os.path.join(self.assets_root, "水印")
        tool_dir = os.path.join(self.assets_root, "工具")
        if os.path.isdir(old_wm_dir) and not os.path.isdir(tool_dir):
            try:
                os.rename(old_wm_dir, tool_dir)
            except OSError:
                pass
        for sub in ("工具", "logo", "背景"):
            os.makedirs(os.path.join(self.assets_root, sub), exist_ok=True)
        wm_dir = tool_dir
        badge_dir = logo_dir
        bg_dir = os.path.join(self.assets_root, "背景", "存色背景")
        self.tool_imgs_var = {c: tk.StringVar(value="") for c in cats}
        self.tool_count_label = {}
        self.logo_fixed_var = {c: tk.StringVar(value="") for c in cats}
        self.logo_count_label = {}
        self.bg_imgs_var = {c: tk.StringVar(value="") for c in cats}
        self.bg_count_label = {}
        self.badge_dir_var = {c: tk.StringVar(value=badge_dir) for c in cats}
        self.bg_dir_var = {c: tk.StringVar(value=bg_dir) for c in cats}
        self.darkwm_text_var = {c: tk.StringVar(value="百达手表表带") for c in cats}
        self.darkwm_opacity_var = {c: tk.StringVar(value="标准") for c in cats}
        self.darkwm_density_var = {c: tk.StringVar(value="中") for c in cats}
        self.logo_pos_var = {c: tk.StringVar(value="0,0") for c in cats}
        self.tool_pos_var = {c: tk.StringVar(value="1,1") for c in cats}
        self.tool_size_var = {c: tk.DoubleVar(value=0.6) for c in cats}
        self.out_var = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Desktop", "变体输出"))
        self._build_ui()
        self.root.after(200, self._poll)

    # ---------- UI ----------
    def _build_ui(self):
        # 整窗滚动容器
        wrap = ttk.Frame(self.root, style="Shell.TFrame")
        wrap.pack(fill="both", expand=True)
        self.main_canvas = tk.Canvas(wrap, highlightthickness=0, bg=T.BG_SHELL)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.main_canvas.yview,
                            style="Dark.Vertical.TScrollbar")
        self.main_canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.main_canvas.pack(side="left", fill="both", expand=True)

        shell = ttk.Frame(self.main_canvas, style="Shell.TFrame")
        self._shell = shell
        self._shell_win = self.main_canvas.create_window((0, 0), window=shell, anchor="nw")
        shell.bind("<Configure>", self._on_shell_configure)
        self.main_canvas.bind("<Configure>", self._on_main_canvas_configure)
        self.root.bind_all("<MouseWheel>", self._wheel_main, add="+")
        self.root.bind_all("<Button-4>", self._wheel_main, add="+")
        self.root.bind_all("<Button-5>", self._wheel_main, add="+")

        inner = ttk.Frame(shell, style="Shell.TFrame")
        inner.pack(fill="both", expand=True, padx=T.PAD_OUTER[0], pady=T.PAD_OUTER[1])

        # 顶部：标题 + 状态 + 预览/生成按钮
        head = ttk.Frame(inner, style="Shell.TFrame")
        head.pack(fill="x", pady=(2, 10))
        lhead = ttk.Frame(head, style="Shell.TFrame")
        lhead.pack(side="left", fill="x", expand=True)
        lrow = ttk.Frame(lhead, style="Shell.TFrame")
        lrow.pack(anchor="w")
        ttk.Label(lrow, text="主图变体生成器", style="Title.TLabel").pack(side="left")
        ttk.Label(lrow, text="一套原图 → N 套差异化变体", style="Sub.TLabel").pack(side="left", padx=(12, 0))
        self.status_label = ttk.Label(lrow, text="● 就绪", style="Sub.TLabel")
        self.status_label.pack(side="left", padx=(16, 0))
        self.status_label.configure(foreground=T.OK)
        self.preview_btn = ttk.Button(head, text="预览一组", style="Neutral.TButton",
                                      command=self._preview)
        self.preview_btn.pack(side="right", anchor="s", padx=(8, 0), ipady=6)
        self.gen_btn = ttk.Button(head, text="开始生成", style="Primary.TButton",
                                  command=self._generate)
        self.gen_btn.pack(side="right", anchor="s", padx=(8, 0), ipadx=22, ipady=6)

        # Tab 栏：主图 / SKU / 详情页
        tabbar = ttk.Frame(inner, style="Shell.TFrame")
        tabbar.pack(fill="x", pady=(0, 10))
        self.tab_btns = {}
        self.tab_frames = {}
        for key in ("主图", "SKU", "详情页"):
            b = ttk.Button(tabbar, text=key, style="Tab.TButton",
                           command=lambda k=key: self._show_tab(k))
            b.pack(side="left", padx=(0, 6))
            self.tab_btns[key] = b
        ttk.Button(tabbar, text="自动归类导入", style="Neutral.TButton",
                   command=self._auto_import).pack(side="right")
        ttk.Button(tabbar, text="加载预设", style="Neutral.TButton",
                   command=self._load_preset).pack(side="right", padx=(0, 6))
        ttk.Button(tabbar, text="保存预设", style="Neutral.TButton",
                   command=self._save_preset).pack(side="right", padx=(0, 6))

        # 内容区：三个分类 Tab
        body = ttk.Frame(inner, style="Shell.TFrame")
        body.pack(fill="both", expand=True)
        for cat in ("主图", "SKU", "详情页"):
            self.tab_frames[cat] = self._build_cat_tab(body, cat)

        # 底部固定区：全局设置（左）+ 明细/日志（右），所有 Tab 可见
        bottom = ttk.Frame(inner, style="Shell.TFrame")
        bottom.pack(side="bottom", fill="x", pady=(10, 0))

        bleft = ttk.Frame(bottom, style="Shell.TFrame")
        bleft.pack(side="left", fill="both", expand=True)

        c1 = card_frame(bleft)
        c1.pack(fill="x", pady=(0, 6))
        card_head(c1, "输出目录", "最长边像素")
        self._dir_row(c1, "输出目录", self.out_var, self._pick_out)
        mrow = ttk.Frame(c1, style="Card.TFrame")
        mrow.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Label(mrow, text="最长边", style="Card.TLabel").pack(side="left")
        self.max_edge_var = tk.IntVar(value=2000)
        ttk.Spinbox(mrow, from_=0, to=8000, increment=100, textvariable=self.max_edge_var,
                    width=8).pack(side="left", padx=8)
        ttk.Label(mrow, text="px（0=不限制）", style="Muted.TLabel").pack(side="left")

        c2 = card_frame(bleft)
        c2.pack(fill="x", pady=(0, 6))
        card_head(c2, "生成参数", "随机种子可复现")
        row = ttk.Frame(c2, style="Card.TFrame")
        row.pack(fill="x", padx=12, pady=(4, 10))
        ttk.Label(row, text="套数", style="Card.TLabel").pack(side="left")
        self.count_var = tk.IntVar(value=10)
        ttk.Spinbox(row, from_=1, to=200, textvariable=self.count_var, width=6).pack(side="left", padx=(8, 14))
        ttk.Label(row, text="种子", style="Card.TLabel").pack(side="left")
        self.seed_var = tk.StringVar(value="2026")
        ttk.Entry(row, textvariable=self.seed_var, width=10).pack(side="left", padx=8)
        ttk.Button(row, text="随机", style="Tiny.TButton",
                   command=lambda: self.seed_var.set(str(random.randint(1, 10 ** 9)))).pack(side="left")
        prow = ttk.Frame(c2, style="Card.TFrame")
        prow.pack(fill="x", padx=12, pady=(0, 10))
        ttk.Label(prow, text="店铺前缀", style="Card.TLabel").pack(side="left")
        self.shop_prefix_var = tk.StringVar(value="店铺")
        ttk.Entry(prow, textvariable=self.shop_prefix_var, width=12).pack(side="left", padx=8)

        bright = ttk.Frame(bottom, style="Shell.TFrame")
        bright.pack(side="left", fill="both", expand=True, padx=(12, 0))
        det = card_frame(bright)
        det.pack(fill="both", expand=True, pady=(0, 6))
        card_head(det, "参数明细 · 第 1 套", "每一步的具体数值")
        self.detail = tk.Text(det, height=4, state="disabled")
        plain_text(self.detail)
        self.detail.pack(fill="both", expand=True, padx=12, pady=(4, 10))
        log = card_frame(bright)
        log.pack(fill="x")
        card_head(log, "日志")
        self.log = tk.Text(log, height=4, state="disabled")
        plain_text(self.log)
        self.log.pack(fill="x", padx=12, pady=(4, 10))

        self._show_tab("主图")
        self.root.after(150, self._refresh_scroll)

    def _refresh_scroll(self):
        content_h = max(self._shell.winfo_reqheight(), 1)
        view_h = self.main_canvas.winfo_height() or 1
        self.main_canvas.itemconfigure(self._shell_win, height=max(view_h, content_h))
        self.main_canvas.configure(scrollregion=self.main_canvas.bbox("all"))

    def _on_shell_configure(self, event):
        self._refresh_scroll()

    def _on_main_canvas_configure(self, event):
        self.main_canvas.itemconfigure(self._shell_win, width=event.width)
        self._refresh_scroll()

    def _wheel_main(self, event):
        if getattr(event, "num", None) == 4:
            self.main_canvas.yview_scroll(-1, "units")
            return
        if getattr(event, "num", None) == 5:
            self.main_canvas.yview_scroll(1, "units")
            return
        delta = getattr(event, "delta", 0)
        if not delta:
            return
        if abs(delta) >= 120:
            step = -1 if delta > 0 else 1
        else:
            step = int(-delta)
        self.main_canvas.yview_scroll(step, "units")

    def _build_cat_tab(self, parent, cat):
        tab = ttk.Frame(parent, style="Shell.TFrame")

        left = ttk.Frame(tab, style="Shell.TFrame")

        c1 = card_frame(left)
        c1.pack(fill="x", pady=(0, 8))
        card_head(c1, f"{cat} · 目录")
        self._src_row(c1, f"{cat}目录", self.src_vars[cat], cat)

        c2 = card_frame(left)
        c2.pack(fill="x", pady=(0, 8))
        card_head(c2, "差异化设置", "本页独立配置", center=True)

        toprow = ttk.Frame(c2, style="Card.TFrame")
        toprow.pack(fill="x", padx=12, pady=(4, 8))
        toprow.grid_columnconfigure(0, weight=1)
        toprow.grid_columnconfigure(1, weight=1)
        toprow.grid_columnconfigure(2, weight=1)

        icard = tk.Frame(toprow, bg=T.CARD_2, highlightthickness=1,
                         highlightbackground=T.SLOT_BORDER)
        icard.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        irow = tk.Frame(icard, bg=T.CARD_2)
        irow.pack(padx=10, pady=(5, 0))
        tk.Label(irow, text="差异强度", bg=T.CARD_2, fg=T.TEXT_MUTED,
                 font=T.FONT_TINY).pack(side="left")
        ttk.Combobox(irow, textvariable=self.intensity_vars[cat], values=("弱", "中", "强"),
                     state="readonly", width=6).pack(side="left", padx=(8, 0))
        tk.Label(icard, text="弱=近色背景+微光影 · 中=换色+明暗 · 强=对比背景+暗角",
                 bg=T.CARD_2, fg=T.TEXT_GHOST,
                 font=T.FONT_TINY).pack(padx=10, pady=(2, 7))

        pcard = tk.Frame(toprow, bg=T.CARD_2, highlightthickness=1,
                         highlightbackground=T.SLOT_BORDER, cursor="hand2")
        pcard.grid(row=0, column=1, sticky="nsew", padx=(0, 6))
        ptitle = tk.Label(pcard, text="保护产品色彩", bg=T.CARD_2, fg=T.TEXT_MUTED,
                          font=T.FONT_BODY)
        ptitle.pack(padx=10, pady=(9, 9))

        def _sync_protect(*_a):
            on = bool(self.protect_color_vars[cat].get())
            bg = T.TEAL_DEEP if on else T.CARD_2
            border = T.TEAL_BRIGHT if on else T.SLOT_BORDER
            pcard.configure(bg=bg, highlightbackground=border)
            ptitle.configure(bg=bg, fg=(T.TEXT_MAIN if on else T.TEXT_MUTED))

        def _flip_protect(_e=None):
            self.protect_color_vars[cat].set(not self.protect_color_vars[cat].get())

        for _w in (pcard, ptitle):
            _w.bind("<Button-1>", _flip_protect)
        self.protect_color_vars[cat].trace_add("write", _sync_protect)
        _sync_protect()

        ppcard = tk.Frame(toprow, bg=T.CARD_2, highlightthickness=1,
                          highlightbackground=T.SLOT_BORDER, cursor="hand2")
        ppcard.grid(row=0, column=2, sticky="nsew")
        pptitle = tk.Label(ppcard, text="保护像素", bg=T.CARD_2, fg=T.TEXT_MUTED,
                           font=T.FONT_BODY)
        pptitle.pack(padx=10, pady=(9, 9))

        def _sync_ppix(*_a):
            on = bool(self.protect_pixels_vars[cat].get())
            bg = T.TEAL_DEEP if on else T.CARD_2
            border = T.TEAL_BRIGHT if on else T.SLOT_BORDER
            ppcard.configure(bg=bg, highlightbackground=border)
            pptitle.configure(bg=bg, fg=(T.TEXT_MAIN if on else T.TEXT_MUTED))

        def _flip_ppix(_e=None):
            self.protect_pixels_vars[cat].set(not self.protect_pixels_vars[cat].get())

        for _w in (ppcard, pptitle):
            _w.bind("<Button-1>", _flip_ppix)
        self.protect_pixels_vars[cat].trace_add("write", _sync_ppix)
        _sync_ppix()

        grid = ttk.Frame(c2, style="Card.TFrame")
        grid.pack(fill="x", padx=12, pady=(4, 10))
        self.opt_vars[cat] = {}
        items = [
            ("badge", "logo", self.allow_badge[cat], "toggle"),
        ]
        if cat != "详情页":
            items.append(("mirror", "镜像", self.mirror_mode_var[cat], "mirror"))
        items.append(("recompose", "构图变化", None, "toggle"))
        if cat != "详情页":
            items.append(("frame", "边框", None, "toggle"))
            items.append(("watermark", "工具", None, "toggle"))
        items.append(("darkwm", "暗水印", None, "toggle"))
        if cat == "SKU":
            items.insert(0, ("bg", "背景", self.allow_bg[cat], "toggle"))
        for idx, (key, label, var, kind) in enumerate(items):
            if key in ("recompose", "frame", "watermark", "darkwm"):
                var = tk.BooleanVar(value=CAT_TOGGLE_DEFAULTS.get(cat, {}).get(key, False))
                self.opt_vars[cat][key] = var
            card_cls = MirrorCard if kind == "mirror" else ToggleCard
            card_cls(grid, label, var).grid(
                row=idx // 3, column=idx % 3, sticky="ew", padx=(0, 8), pady=3)
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)
        grid.grid_columnconfigure(2, weight=1)

        c3 = card_frame(left)
        c3.pack(fill="x")
        card_head(c3, "素材库", "logo / 工具 / 背景", center=True)
        self._material_rows(c3, cat)

        # 右侧预览固定 420 宽，左侧占剩余空间
        right = ttk.Frame(tab, style="Shell.TFrame", width=420)
        right.pack(side="right", fill="both", padx=(12, 0))
        right.pack_propagate(False)
        pv = card_frame(right)
        pv.pack(fill="both", expand=True)
        card_head(pv, f"{cat} · 预览", "预览后显示前 10 张")
        posrow = ttk.Frame(pv, style="Card.TFrame")
        posrow.pack(fill="x", padx=12, pady=(2, 0))
        poscard = tk.Frame(posrow, bg=T.CARD_2, highlightthickness=1,
                           highlightbackground=T.SLOT_BORDER, cursor="hand2")
        poscard.pack(fill="x")
        poslbl = tk.Label(poscard, text="调整 logo / 工具位置", bg=T.CARD_2,
                          fg=T.TEXT_MUTED, font=T.FONT_BODY, cursor="hand2")
        poslbl.pack(padx=8, pady=9)
        for w in (poscard, poslbl):
            w.bind("<Button-1>", lambda e, c=cat: self._edit_positions(c))
        wrap = ttk.Frame(pv, style="Card.TFrame")
        wrap.pack(fill="both", expand=True, padx=12, pady=(4, 10))
        canvas = tk.Canvas(wrap, height=320)
        plain_canvas(canvas)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview,
                            style="Dark.Vertical.TScrollbar")
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        tf = ttk.Frame(canvas, style="Card.TFrame")
        win_id = canvas.create_window((0, 0), window=tf, anchor="nw")
        tf.bind("<Configure>", lambda e, c=canvas: c.configure(scrollregion=c.bbox("all")))

        def _sync_width(e, c=canvas, wid=win_id):
            c.itemconfigure(wid, width=e.width)

        canvas.bind("<Configure>", _sync_width)
        self.thumb_canvases[cat] = canvas
        self.thumb_frames[cat] = tf

        left.pack(side="left", fill="both", expand=True)
        return tab

    def _show_tab(self, key):
        for k, f in self.tab_frames.items():
            if k == key:
                f.pack(fill="both", expand=True)
            else:
                f.pack_forget()
        for k, b in self.tab_btns.items():
            b.configure(style="TabActive.TButton" if k == key else "Tab.TButton")
        self.main_canvas.after_idle(self._refresh_scroll)

    def _dir_row(self, parent, label, var, cmd):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", padx=12, pady=3)
        ttk.Label(row, text=label, style="Card.TLabel", width=9).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(row, text="…", style="Tiny.TButton", width=3, command=cmd).pack(side="left")

    def _src_row(self, parent, label, var, cat):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", padx=12, pady=3)
        ttk.Label(row, text=label, style="Card.TLabel", width=9).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(row, text="清除", style="Tiny.TButton",
                   command=lambda v=var: v.set("")).pack(side="left", padx=(0, 4))
        ttk.Button(row, text="导入", style="Tiny.TButton",
                   command=lambda c=cat: self._pick_src(c)).pack(side="left")

    def _text_row(self, parent, label, var):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", padx=12, pady=3)
        ttk.Label(row, text=label, style="Card.TLabel", width=9).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)

    def _entry_card(self, parent, title, var, row, col):
        f = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                     highlightbackground=T.SLOT_BORDER)
        f.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        tk.Label(f, text=title, bg=T.CARD_2, fg=T.TEXT_MUTED,
                 font=T.FONT_TINY).pack(padx=8, pady=(5, 0))
        ttk.Entry(f, textvariable=var).pack(fill="x", padx=8, pady=(2, 8))

    def _asset_card(self, parent, title, sub, row, col):
        f = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                     highlightbackground=T.SLOT_BORDER, cursor="hand2")
        f.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        lbl = tk.Label(f, text=title, bg=T.CARD_2, fg=T.TEXT_MUTED,
                       font=T.FONT_BODY, cursor="hand2")
        lbl.pack(padx=8, pady=(11, 11))
        for w in (f, lbl):
            w.bind("<Button-1>", lambda e, s=sub: self._open_asset_dir(s))

    def _logo_card(self, parent, cat, row, col):
        f = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                     highlightbackground=T.SLOT_BORDER)
        f.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        title = tk.Label(f, text="logo", bg=T.CARD_2, fg=T.TEXT_MUTED,
                         font=T.FONT_TINY)
        title.pack(padx=8, pady=(5, 0))
        status = tk.Label(f, text="", bg=T.CARD_2, fg=T.ACCENT_MINT,
                          cursor="hand2", font=T.FONT_TINY)
        status.pack(padx=8, pady=(2, 2))
        self.logo_count_label[cat] = status
        for w in (f, title, status):
            w.bind("<Button-1>", lambda e, c=cat: self._open_logo_dir(c))
        btns = tk.Frame(f, bg=T.CARD_2)
        btns.pack(padx=8, pady=(0, 8))
        tk.Button(btns, text="指定", relief="flat", bg=T.CARD_3, fg=T.TEXT_MUTED,
                  activebackground=T.CARD_4, activeforeground=T.TEXT_MAIN, bd=0,
                  highlightthickness=0, font=T.FONT_TINY, cursor="hand2",
                  command=lambda c=cat: self._pick_logo(c)).pack(side="left", padx=(0, 4))
        tk.Button(btns, text="随机", relief="flat", bg=T.CARD_3, fg=T.TEXT_MUTED,
                  activebackground=T.CARD_4, activeforeground=T.TEXT_MAIN, bd=0,
                  highlightthickness=0, font=T.FONT_TINY, cursor="hand2",
                  command=lambda c=cat: self._pick_logo_dir(c)).pack(side="left")
        self._refresh_logo_label(cat)

    def _pick_logo(self, cat):
        logo_dir = self.badge_dir_var[cat].get().strip() or os.path.join(self.assets_root, "logo")
        os.makedirs(logo_dir, exist_ok=True)
        path = filedialog.askopenfilename(
            title="指定一张 logo",
            initialdir=logo_dir,
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"),
                       ("所有文件", "*.*")])
        if path:
            self.logo_fixed_var[cat].set(path)
            self._refresh_logo_label(cat)

    def _pick_logo_dir(self, cat):
        start = self.badge_dir_var[cat].get().strip() or os.path.join(self.assets_root, "logo")
        path = filedialog.askdirectory(title="选择 logo 文件夹（随机取）", initialdir=start)
        if path:
            self.badge_dir_var[cat].set(path)
            self.logo_fixed_var[cat].set("")
            self._refresh_logo_label(cat)

    def _open_logo_dir(self, cat):
        path = self.badge_dir_var[cat].get().strip() or os.path.join(self.assets_root, "logo")
        os.makedirs(path, exist_ok=True)
        _open_path(path)

    def _refresh_logo_label(self, cat):
        if cat not in self.logo_count_label:
            return
        fixed = self.logo_fixed_var[cat].get().strip()
        if fixed and os.path.isfile(fixed):
            name = os.path.basename(fixed)
            if len(name) > 10:
                name = name[:8] + "…"
            self.logo_count_label[cat].configure(text="固定·" + name, fg=T.ACCENT_MINT)
        else:
            logo_dir = self.badge_dir_var[cat].get().strip() or os.path.join(self.assets_root, "logo")
            try:
                n = sum(1 for fn in os.listdir(logo_dir)
                        if os.path.splitext(fn)[1].lower() in generator.IMAGE_EXTS)
            except OSError:
                n = 0
            self.logo_count_label[cat].configure(text=str(n), fg=T.ACCENT)

    def _material_rows(self, card, cat):
        grid = ttk.Frame(card, style="Card.TFrame")
        grid.pack(fill="x", padx=12, pady=(4, 10))
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1, uniform="mat")
        self._tool_card(grid, "工具", cat, 0, 0)
        self._logo_card(grid, cat, 0, 1)
        self._bg_card(grid, cat, 0, 2)
        self._darkwm_card(grid, cat, 1, 1)

    # ---------- 行为 ----------
    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_status(self, text, color):
        self.status_label.configure(text=text, foreground=color)

    def _pick_src(self, cat):
        path = filedialog.askdirectory(title=f"选择{cat}目录")
        if path:
            self.src_vars[cat].set(path)

    def _auto_import(self):
        path = filedialog.askdirectory(title="选择素材总目录（自动识别主图/SKU/详情页）")
        if not path:
            return
        cats = {"主图": None, "SKU": None, "详情页": None}
        top_has_images = any(
            os.path.isfile(os.path.join(path, f))
            and os.path.splitext(f)[1].lower() in generator.IMAGE_EXTS
            for f in os.listdir(path))
        for d in sorted(os.listdir(path)):
            full = os.path.join(path, d)
            if not os.path.isdir(full):
                continue
            low = d.lower()
            if "主图" in d or low == "main":
                if cats["主图"] is None:
                    cats["主图"] = full
            elif "sku" in low or "选项" in d:
                if cats["SKU"] is None:
                    cats["SKU"] = full
            elif "详情" in d or low == "detail":
                if cats["详情页"] is None:
                    cats["详情页"] = full
        if top_has_images and not cats["主图"]:
            cats["主图"] = path
        for cat, full in cats.items():
            if full:
                self.src_vars[cat].set(full)
        desc = "，".join(f"{k}={os.path.basename(v)}" for k, v in cats.items() if v)
        messagebox.showinfo("自动归类", f"识别结果：{desc or '未识别到分类目录'}")

    def _collect_preset(self):
        cats = ("主图", "SKU", "详情页")
        return {
            "sources": {c: self.src_vars[c].get() for c in cats},
            "allow_bg": {c: self.allow_bg[c].get() for c in cats},
            "allow_badge": {c: self.allow_badge[c].get() for c in cats},
            "mirror_mode": {c: self.mirror_mode_var[c].get() for c in cats},
            "tool_imgs_var": {c: self.tool_imgs_var[c].get() for c in cats},
            "bg_imgs_var": {c: self.bg_imgs_var[c].get() for c in cats},
            "badge_dir_var": {c: self.badge_dir_var[c].get() for c in cats},
            "logo_fixed_var": {c: self.logo_fixed_var[c].get() for c in cats},
            "bg_dir_var": {c: self.bg_dir_var[c].get() for c in cats},
            "logo_pos_var": {c: self.logo_pos_var[c].get() for c in cats},
            "tool_pos_var": {c: self.tool_pos_var[c].get() for c in cats},
            "tool_size": {c: self.tool_size_var[c].get() for c in cats},
            "darkwm_text_var": {c: self.darkwm_text_var[c].get() for c in cats},
            "darkwm_opacity_var": {c: self.darkwm_opacity_var[c].get() for c in cats},
            "darkwm_density_var": {c: self.darkwm_density_var[c].get() for c in cats},
            "out_var": self.out_var.get(),
            "count": int(self.count_var.get()),
            "seed": self.seed_var.get(),
            "max_edge": int(self.max_edge_var.get()),
            "intensity": {c: self.intensity_vars[c].get() for c in cats},
            "protect_color": {c: self.protect_color_vars[c].get() for c in cats},
            "protect_pixels": {c: self.protect_pixels_vars[c].get() for c in cats},
            "opt_vars": {c: {k: v.get() for k, v in self.opt_vars.get(c, {}).items()} for c in cats},
        }

    def _save_preset(self):
        path = filedialog.asksaveasfilename(
            title="保存预设", defaultextension=".json",
            filetypes=[("JSON 预设", "*.json")], initialfile="变体预设.json")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._collect_preset(), f, ensure_ascii=False, indent=2)
            messagebox.showinfo("保存成功", f"预设已保存：{path}")
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))

    def _load_preset(self):
        path = filedialog.askopenfilename(title="加载预设", filetypes=[("JSON 预设", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            cats = ("主图", "SKU", "详情页")
            for c in cats:
                self.src_vars[c].set(d.get("sources", {}).get(c, ""))
                self.allow_bg[c].set(d.get("allow_bg", {}).get(c, False))
                self.allow_badge[c].set(d.get("allow_badge", {}).get(c, False))
                self.mirror_mode_var[c].set(d.get("mirror_mode", {}).get(c, "off"))
                self.tool_imgs_var[c].set(d.get("tool_imgs_var", {}).get(c, ""))
                self.bg_imgs_var[c].set(d.get("bg_imgs_var", {}).get(c, ""))
                self.badge_dir_var[c].set(d.get("badge_dir_var", {}).get(c, ""))
                self.logo_fixed_var[c].set(d.get("logo_fixed_var", {}).get(c, ""))
                self.bg_dir_var[c].set(d.get("bg_dir_var", {}).get(c, ""))
                self.logo_pos_var[c].set(d.get("logo_pos_var", {}).get(c, "0,0"))
                self.tool_pos_var[c].set(d.get("tool_pos_var", {}).get(c, "1,1"))
                self.tool_size_var[c].set(float(d.get("tool_size", {}).get(c, 0.6)))
                self.darkwm_text_var[c].set(d.get("darkwm_text_var", {}).get(c, "百达手表表带"))
                self.darkwm_opacity_var[c].set(d.get("darkwm_opacity_var", {}).get(c, "标准"))
                self.darkwm_density_var[c].set(d.get("darkwm_density_var", {}).get(c, "中"))
                self._refresh_tool_label(c)
                self._refresh_bg_label(c)
                self._refresh_logo_label(c)
            self.out_var.set(d.get("out_var", self.out_var.get()))
            self.count_var.set(int(d.get("count", 10)))
            self.seed_var.set(str(d.get("seed", "2026")))
            self.max_edge_var.set(int(d.get("max_edge", 2000)))
            for c in cats:
                self.intensity_vars[c].set(d.get("intensity", {}).get(c, "中"))
                self.protect_color_vars[c].set(bool(d.get("protect_color", {}).get(c, True)))
                self.protect_pixels_vars[c].set(bool(d.get("protect_pixels", {}).get(c, True)))
                for k, v in (d.get("opt_vars", {}).get(c, {}) or {}).items():
                    if k in self.opt_vars.get(c, {}):
                        self.opt_vars[c][k].set(bool(v))
            messagebox.showinfo("加载成功", f"预设已加载：{path}")
        except Exception as exc:
            messagebox.showerror("加载失败", str(exc))

    def _pick_out(self):
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.out_var.set(path)

    def _open_out(self):
        path = self.out_var.get().strip()
        if path and os.path.isdir(path):
            _open_path(path)
        else:
            messagebox.showinfo("提示", "输出目录还不存在，请先生成。")

    def _open_asset_dir(self, sub):
        path = os.path.join(self.assets_root, sub)
        os.makedirs(path, exist_ok=True)
        _open_path(path)

    def _tool_card(self, parent, title, cat, row, col):
        f = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                     highlightbackground=T.SLOT_BORDER)
        f.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        tk.Label(f, text=title, bg=T.CARD_2, fg=T.TEXT_MUTED,
                 font=T.FONT_TINY).pack(padx=8, pady=(5, 0))
        status = tk.Label(f, text="", bg=T.CARD_2, fg=T.ACCENT_MINT, cursor="hand2",
                          font=T.FONT_TINY)
        status.pack(padx=8, pady=(2, 2))
        self.tool_count_label[cat] = status
        for w in (f, status):
            w.bind("<Button-1>", lambda e, c=cat: self._pick_tools(c))
        btns = tk.Frame(f, bg=T.CARD_2)
        btns.pack(padx=8, pady=(0, 8))
        tk.Button(btns, text="指定", relief="flat", bg=T.CARD_3, fg=T.TEXT_MUTED,
                  activebackground=T.CARD_4, activeforeground=T.TEXT_MAIN, bd=0,
                  highlightthickness=0, font=T.FONT_TINY, cursor="hand2",
                  command=lambda c=cat: self._pick_tools(c)).pack(side="left")
        self._refresh_tool_label(cat)

    def _darkwm_card(self, parent, cat, row, col):
        f = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                     highlightbackground=T.SLOT_BORDER)
        f.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        tk.Label(f, text="暗水印", bg=T.CARD_2, fg=T.TEXT_MUTED,
                 font=T.FONT_TINY).pack(padx=8, pady=(5, 0))
        wrap = tk.Frame(f, bg=T.ACCENT)
        wrap.pack(fill="x", padx=8, pady=(2, 0))
        e = ttk.Entry(wrap, textvariable=self.darkwm_text_var[cat],
                      style="Accent.TEntry", font=T.FONT_TINY)
        e.pack(fill="x", padx=1, pady=1)
        r = tk.Frame(f, bg=T.CARD_2)
        r.pack(fill="x", padx=8, pady=(2, 6))
        tk.Label(r, text="透明", bg=T.CARD_2, fg=T.TEXT_GHOST,
                 font=T.FONT_TINY).pack(side="left")
        ttk.Combobox(r, textvariable=self.darkwm_opacity_var[cat],
                     values=("极淡", "标准", "稍明显"), state="readonly",
                     width=5).pack(side="left", padx=(4, 0))
        tk.Label(r, text="密度", bg=T.CARD_2, fg=T.TEXT_GHOST,
                 font=T.FONT_TINY).pack(side="left", padx=(8, 0))
        ttk.Combobox(r, textvariable=self.darkwm_density_var[cat],
                     values=("疏", "中", "密"), state="readonly",
                     width=4).pack(side="left", padx=(4, 0))

    def _pick_tools(self, cat):
        tool_dir = os.path.join(self.assets_root, "工具")
        os.makedirs(tool_dir, exist_ok=True)
        paths = filedialog.askopenfilenames(
            title="选择工具图片（可单选/多选）",
            initialdir=tool_dir,
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp"), ("所有文件", "*.*")])
        if paths:
            self.tool_imgs_var[cat].set("|".join(paths))
            self._refresh_tool_label(cat)

    def _refresh_tool_label(self, cat):
        if cat not in self.tool_count_label:
            return
        sel = self.tool_imgs_var[cat].get().strip()
        if sel:
            n = len([p for p in sel.split("|") if p.strip() and os.path.isfile(p.strip())])
            self.tool_count_label[cat].configure(text="已选·" + str(n), fg=T.ACCENT_MINT)
        else:
            n = len(self._tool_images(cat))
            self.tool_count_label[cat].configure(text=str(n), fg=T.ACCENT)

    def _tool_images(self, cat):
        sel = self.tool_imgs_var[cat].get().strip()
        if sel:
            paths = [p.strip() for p in sel.split("|") if p.strip()]
            paths = [p for p in paths if os.path.isfile(p)]
            if paths:
                return paths
        tool_dir = os.path.join(self.assets_root, "工具")
        try:
            return sorted(os.path.join(tool_dir, fn) for fn in os.listdir(tool_dir)
                          if os.path.splitext(fn)[1].lower() in (".png", ".jpg", ".jpeg", ".webp"))
        except OSError:
            return []

    def _bg_card(self, parent, cat, row, col):
        f = tk.Frame(parent, bg=T.CARD_2, highlightthickness=1,
                     highlightbackground=T.SLOT_BORDER)
        f.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        title = tk.Label(f, text="背景图", bg=T.CARD_2, fg=T.TEXT_MUTED,
                         font=T.FONT_TINY)
        title.pack(padx=8, pady=(5, 0))
        status = tk.Label(f, text="", bg=T.CARD_2, fg=T.ACCENT_MINT, cursor="hand2",
                          font=T.FONT_TINY)
        status.pack(padx=8, pady=(2, 2))
        self.bg_count_label[cat] = status
        for w in (f, title, status):
            w.bind("<Button-1>", lambda e, c=cat: self._open_bg_dir(c))
        btns = tk.Frame(f, bg=T.CARD_2)
        btns.pack(padx=8, pady=(0, 8))
        tk.Button(btns, text="指定", relief="flat", bg=T.CARD_3, fg=T.TEXT_MUTED,
                  activebackground=T.CARD_4, activeforeground=T.TEXT_MAIN, bd=0,
                  highlightthickness=0, font=T.FONT_TINY, cursor="hand2",
                  command=lambda c=cat: self._pick_bg(c)).pack(side="left", padx=(0, 4))
        tk.Button(btns, text="随机", relief="flat", bg=T.CARD_3, fg=T.TEXT_MUTED,
                  activebackground=T.CARD_4, activeforeground=T.TEXT_MAIN, bd=0,
                  highlightthickness=0, font=T.FONT_TINY, cursor="hand2",
                  command=lambda c=cat: self._pick_bg_dir(c)).pack(side="left")
        self._refresh_bg_label(cat)

    def _pick_bg(self, cat):
        bg_dir = self.bg_dir_var[cat].get().strip() or os.path.join(self.assets_root, "背景", "存色背景")
        os.makedirs(bg_dir, exist_ok=True)
        path = filedialog.askopenfilename(
            title="指定一张背景图",
            initialdir=bg_dir,
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp"), ("所有文件", "*.*")])
        if path:
            self.bg_imgs_var[cat].set(path)
            self._refresh_bg_label(cat)

    def _pick_bg_dir(self, cat):
        start = self.bg_dir_var[cat].get().strip() or os.path.join(self.assets_root, "背景", "存色背景")
        path = filedialog.askdirectory(title="选择背景图文件夹（随机取）", initialdir=start)
        if path:
            self.bg_dir_var[cat].set(path)
            self.bg_imgs_var[cat].set("")
            self._refresh_bg_label(cat)

    def _open_bg_dir(self, cat):
        path = self.bg_dir_var[cat].get().strip() or os.path.join(self.assets_root, "背景", "存色背景")
        os.makedirs(path, exist_ok=True)
        _open_path(path)

    def _refresh_bg_label(self, cat):
        if cat not in self.bg_count_label:
            return
        sel = self.bg_imgs_var[cat].get().strip()
        if sel:
            paths = [p.strip() for p in sel.split("|") if p.strip() and os.path.isfile(p.strip())]
            if paths:
                name = os.path.basename(paths[0])
                if len(name) > 10:
                    name = name[:8] + "…"
                self.bg_count_label[cat].configure(text="固定·" + name, fg=T.ACCENT_MINT)
                return
        bg_dir = self.bg_dir_var[cat].get().strip() or os.path.join(self.assets_root, "背景", "存色背景")
        try:
            n = sum(1 for fn in os.listdir(bg_dir)
                    if os.path.splitext(fn)[1].lower() in (".png", ".jpg", ".jpeg", ".webp"))
        except OSError:
            n = 0
        self.bg_count_label[cat].configure(text=str(n), fg=T.ACCENT)

    def _bg_images(self, cat):
        sel = self.bg_imgs_var[cat].get().strip()
        if sel:
            paths = [p.strip() for p in sel.split("|") if p.strip()]
            paths = [p for p in paths if os.path.isfile(p)]
            if paths:
                return paths
        bg_dir = self.bg_dir_var[cat].get().strip() or os.path.join(self.assets_root, "背景", "存色背景")
        try:
            return sorted(os.path.join(bg_dir, fn) for fn in os.listdir(bg_dir)
                          if os.path.splitext(fn)[1].lower() in (".png", ".jpg", ".jpeg", ".webp"))
        except OSError:
            return []

    def _parse_pos(self, text, default):
        try:
            parts = (text or "").replace("，", ",").split(",")
            fx = float(parts[0].strip())
            fy = float(parts[1].strip())
            return (min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0))
        except Exception:
            return default

    def _first_image(self, path):
        if not path or not os.path.isdir(path):
            return None
        for fn in sorted(os.listdir(path)):
            if os.path.splitext(fn)[1].lower() in generator.IMAGE_EXTS:
                return os.path.join(path, fn)
        return None

    def _edit_positions(self, cat):
        src = self._first_image(self.src_vars[cat].get().strip())
        if not src:
            messagebox.showwarning("提示", f"请先选择「{cat}」目录（且目录里有图片）。")
            return
        try:
            base = Image.open(src).convert("RGB")
        except Exception as exc:
            messagebox.showerror("错误", f"无法读取图片：{exc}")
            return

        max_dim = 540
        scale = max_dim / max(base.size)
        dw = max(1, int(base.width * scale))
        dh = max(1, int(base.height * scale))
        disp = base.resize((dw, dh), Image.LANCZOS)

        try:
            logo_path = self._first_image(self.badge_dir_var[cat].get().strip())
            logo_img = Image.open(logo_path).convert("RGBA") if logo_path else None
        except Exception:
            logo_img = None
        tool_imgs = []
        for tp in self._tool_images(cat):
            try:
                tool_imgs.append(Image.open(tp).convert("RGBA"))
            except Exception:
                continue

        logo_w, logo_h = transforms.logo_box(base.width, base.height, logo_img)
        if logo_w <= 0 or logo_h <= 0:
            logo_w, logo_h = 120, 40

        def cur_tool_size():
            (gw, gh), _ = transforms.tools_box(
                base.width, base.height, tool_imgs,
                size_frac=self.tool_size_var[cat].get())
            if gw <= 0 or gh <= 0:
                gw, gh = 200, 60
            return gw, gh

        tg_w, tg_h = cur_tool_size()

        win = tk.Toplevel(self.root)
        win.title(f"调整位置 - {cat}")
        win.resizable(False, False)
        win.configure(bg=T.BG_SHELL)

        top = tk.Frame(win, bg=T.BG_SHELL)
        top.pack(fill="x", padx=8, pady=(8, 0))
        sel = {"key": "logo" if logo_img else "tool"}
        sel_btn = {}
        pos_lbl = tk.Label(top, text="", bg=T.BG_SHELL, fg=T.TEXT_GHOST, font=T.FONT_TINY)
        pos_lbl.pack(side="right")

        def pixel_pos(key):
            if key == "logo":
                fx, fy = self._parse_pos(self.logo_pos_var[cat].get(), (0.0, 0.0))
                bw, bh = logo_w, logo_h
            else:
                fx, fy = self._parse_pos(self.tool_pos_var[cat].get(), (1.0, 1.0))
                bw, bh = cur_tool_size()
            m0 = 28 if key == "logo" else 10
            x = m0 + fx * max(0, base.width - bw - 2 * m0)
            y = m0 + fy * max(0, base.height - bh - 2 * m0)
            return x, y

        def sync_readout():
            lpx, lpy = pixel_pos("logo")
            tpx, tpy = pixel_pos("tool")
            frac = self.tool_size_var[cat].get()
            pos_lbl.configure(text=f"logo({lpx:.0f},{lpy:.0f}px) 工具{frac*100:.0f}% ({tpx:.0f},{tpy:.0f}px)")

        def set_sel(key):
            sel["key"] = key
            for k, b in sel_btn.items():
                on = (k == key)
                b.configure(bg=(T.TEAL if on else T.CARD_3),
                            fg=(T.TEXT_MAIN if on else T.TEXT_MUTED))
            if tool_imgs:
                canvas.itemconfigure(tool_handle, state=("normal" if key == "tool" else "hidden"))
            sync_readout()

        def make_sel(key, label):
            b = tk.Button(top, text=label, command=lambda: set_sel(key), relief="flat",
                          bg=T.CARD_3, fg=T.TEXT_MUTED, activebackground=T.TEAL_DEEP,
                          activeforeground=T.TEXT_MAIN, font=T.FONT_TINY, padx=10, pady=3)
            b.pack(side="left", padx=(0, 6))
            sel_btn[key] = b

        make_sel("logo", "logo")
        make_sel("tool", "工具")

        canvas = tk.Canvas(win, width=dw, height=dh, bg=T.BG_PANEL,
                           highlightthickness=0, borderwidth=0)
        canvas.pack(padx=8, pady=8)
        photo = ImageTk.PhotoImage(disp)
        canvas.create_image(0, 0, anchor="nw", image=photo)
        win._photo = photo

        logo_m = 28 * scale
        tool_m = 10 * scale
        HANDLE = 12
        PAD = 10

        def anchor(fx, fy, bw, bh, margin):
            safe_w = max(0, dw - bw - 2 * margin)
            safe_h = max(0, dh - bh - 2 * margin)
            return margin + fx * safe_w, margin + fy * safe_h

        lw = max(1, int(logo_w * scale))
        lh = max(1, int(logo_h * scale))
        tw_ = max(1, int(tg_w * scale))
        th_ = max(1, int(tg_h * scale))

        fx, fy = self._parse_pos(self.logo_pos_var[cat].get(), (0.0, 0.0))
        x, y = anchor(fx, fy, lw, lh, logo_m)
        logo_item = canvas.create_rectangle(x, y, x + lw, y + lh, outline=T.ACCENT,
                                            fill=T.ACCENT, stipple="gray25", width=2)
        fx, fy = self._parse_pos(self.tool_pos_var[cat].get(), (1.0, 1.0))
        x, y = anchor(fx, fy, tw_, th_, tool_m)
        tool_item = canvas.create_rectangle(x, y, x + tw_, y + th_, outline=T.ACCENT_MINT,
                                            fill=T.ACCENT_MINT, stipple="gray25", width=2)
        tool_handle = canvas.create_rectangle(0, 0, 0, 0, fill=T.ACCENT_MINT,
                                               outline=T.BG_PANEL, width=1)
        items = {"logo": (logo_item, lw, lh), "tool": (tool_item, tw_, th_)}

        drag = {"key": None, "mode": "move", "dx": 0, "dy": 0}

        def handle_coords(x0, y0, x1, y1, fx, fy):
            """缩放手柄放在锚定角的对角，拖动它才真正改变尺寸。"""
            if fx < 0.5:
                hx1, hx2 = x1 - HANDLE, x1
            else:
                hx1, hx2 = x0, x0 + HANDLE
            if fy < 0.5:
                hy1, hy2 = y1 - HANDLE, y1
            else:
                hy1, hy2 = y0, y0 + HANDLE
            return hx1, hy1, hx2, hy2

        def place_handle():
            fx, fy = self._parse_pos(self.tool_pos_var[cat].get(), (1.0, 1.0))
            c = canvas.coords(tool_item)
            canvas.coords(tool_handle, *handle_coords(c[0], c[1], c[2], c[3], fx, fy))
            canvas.tag_raise(tool_handle)

        def redraw_tool():
            tg_w2, tg_h2 = cur_tool_size()
            tw2 = max(1, int(tg_w2 * scale))
            th2 = max(1, int(tg_h2 * scale))
            fx2, fy2 = self._parse_pos(self.tool_pos_var[cat].get(), (1.0, 1.0))
            x2, y2 = anchor(fx2, fy2, tw2, th2, tool_m)
            canvas.coords(tool_item, x2, y2, x2 + tw2, y2 + th2)
            items["tool"] = (tool_item, tw2, th2)
            place_handle()
            sync_readout()

        def move_box(key, x, y):
            item, bw, bh = items[key]
            mm = logo_m if key == "logo" else tool_m
            safe_w = max(0, dw - bw - 2 * mm)
            safe_h = max(0, dh - bh - 2 * mm)
            x = min(max(x, mm), mm + safe_w)
            y = min(max(y, mm), mm + safe_h)
            canvas.coords(item, x, y, x + bw, y + bh)
            fx = (x - mm) / safe_w if safe_w > 0 else 0.0
            fy = (y - mm) / safe_h if safe_h > 0 else 0.0
            fx = min(max(fx, 0.0), 1.0)
            fy = min(max(fy, 0.0), 1.0)
            if key == "tool" and tool_imgs:
                canvas.coords(tool_handle, *handle_coords(x, y, x + bw, y + bh, fx, fy))
                canvas.tag_raise(tool_handle)
            var = self.logo_pos_var[cat] if key == "logo" else self.tool_pos_var[cat]
            var.set(f"{fx:.3f},{fy:.3f}")
            sync_readout()

        def resize_tool(e):
            c = canvas.coords(tool_item)
            x0, y0, x1, y1 = c
            fx, fy = self._parse_pos(self.tool_pos_var[cat].get(), (1.0, 1.0))
            ax = x0 if fx < 0.5 else x1
            ay = y0 if fy < 0.5 else y1
            bw, bh = items["tool"][1], items["tool"][2]
            ratio = bw / bh if bh else 1.0
            if ratio >= 1.0:
                new_w = max(16, abs(e.x - ax))
                new_h = new_w / ratio
            else:
                new_h = max(16, abs(e.y - ay))
                new_w = new_h * ratio
            long_base = (new_w / scale) if ratio >= 1.0 else (new_h / scale)
            size_frac = long_base / min(base.width, base.height)
            size_frac = min(max(size_frac, 0.03), 1.0)
            self.tool_size_var[cat].set(size_frac)
            redraw_tool()

        def hit_key(e):
            for key in ("tool", "logo"):
                item, bw, bh = items[key]
                c = canvas.coords(item)
                if c[0] - PAD <= e.x <= c[2] + PAD and c[1] - PAD <= e.y <= c[3] + PAD:
                    return key
            return None

        def on_press(e):
            if tool_imgs:
                c = canvas.coords(tool_item)
                if c:
                    fx, fy = self._parse_pos(self.tool_pos_var[cat].get(), (1.0, 1.0))
                    hx1, hy1, hx2, hy2 = handle_coords(c[0], c[1], c[2], c[3], fx, fy)
                    if hx1 - PAD <= e.x <= hx2 + PAD and hy1 - PAD <= e.y <= hy2 + PAD:
                        set_sel("tool")
                        drag["key"] = "tool"
                        drag["mode"] = "resize"
                        return
            key = hit_key(e)
            if key:
                set_sel(key)
                item, bw, bh = items[key]
                c = canvas.coords(item)
                drag["key"] = key
                drag["mode"] = "move"
                drag["dx"] = e.x - c[0]
                drag["dy"] = e.y - c[1]
                canvas.tag_raise(item)
            else:
                key = sel["key"]
                item, bw, bh = items[key]
                move_box(key, e.x - bw / 2, e.y - bh / 2)

        def on_move(e):
            key = drag["key"]
            if key is None:
                return
            if drag["mode"] == "resize":
                resize_tool(e)
            else:
                item, bw, bh = items[key]
                move_box(key, e.x - drag["dx"], e.y - drag["dy"])

        def on_release(_e):
            drag["key"] = None
            drag["mode"] = "move"

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_move)
        canvas.bind("<ButtonRelease-1>", on_release)

        tk.Label(win, text="点选 logo/工具 → 在图上点击定位；拖动色块移动；拖动工具对角绿色方块同比例缩放。改动即时保存。",
                 bg=T.BG_SHELL, fg=T.TEXT_MUTED, font=T.FONT_TINY).pack(pady=(0, 8))

        if tool_imgs:
            place_handle()
        sync_readout()
        set_sel("logo" if logo_img else "tool")


    def _collect_options(self):
        sources = {c: v.get().strip() for c, v in self.src_vars.items() if v.get().strip()}
        category_rules = {}
        for c in ("主图", "SKU", "详情页"):
            ov = self.opt_vars.get(c, {})
            category_rules[c] = {
                "background": self.allow_bg[c].get() if c == "SKU" else False,
                "badge": self.allow_badge[c].get(),
                "mirror_mode": (self.mirror_mode_var[c].get() if c != "详情页" else "off"),
                "recompose": ov.get("recompose", tk.BooleanVar(value=True)).get(),
                "frame": (ov.get("frame", tk.BooleanVar(value=False)).get() if c != "详情页" else False),
                "watermark": (ov.get("watermark", tk.BooleanVar(value=False)).get() if c != "详情页" else False),
                "intensity": {"弱": 0.5, "中": 1.0, "强": 1.5}.get(self.intensity_vars[c].get(), 1.0),
                "protect_color": self.protect_color_vars[c].get(),
                "protect_pixels": self.protect_pixels_vars[c].get(),
                "tool_images": self._tool_images(c),
                "badge_dir": self.badge_dir_var[c].get().strip(),
                "logo_fixed": self.logo_fixed_var[c].get().strip(),
                "background_dir": self.bg_dir_var[c].get().strip(),
                "background_images": self._bg_images(c),
                "logo_pos": self._parse_pos(self.logo_pos_var[c].get(), (0.0, 0.0)),
                "tool_pos": self._parse_pos(self.tool_pos_var[c].get(), (1.0, 1.0)),
                "tool_size": float(self.tool_size_var[c].get()),
                "darkwm": ov.get("darkwm", tk.BooleanVar(value=False)).get(),
                "darkwm_text": self.darkwm_text_var[c].get().strip(),
                "darkwm_opacity": {"极淡": 0.03, "标准": 0.05, "稍明显": 0.08}.get(
                    self.darkwm_opacity_var[c].get(), 0.05),
                "darkwm_coverage": {"疏": 0.08, "中": 0.12, "密": 0.18}.get(
                    self.darkwm_density_var[c].get(), 0.12),
            }
        return {
            "sources": sources,
            "category_rules": category_rules,
            "max_edge": int(self.max_edge_var.get()),
            "shop_prefix": self.shop_prefix_var.get().strip() or "店铺",
        }

    def _validate(self):
        selected = [v.get().strip() for v in self.src_vars.values() if v.get().strip()]
        if not selected:
            messagebox.showwarning("提示", "请至少选择一个素材目录（主图/SKU/详情页）。")
            return False
        for pth in selected:
            if not os.path.isdir(pth):
                messagebox.showwarning("提示", f"目录不存在：{pth}")
                return False
        try:
            int(self.seed_var.get().strip())
        except ValueError:
            messagebox.showwarning("提示", "随机种子需要是整数。")
            return False
        return True

    def _show_thumbs(self, thumbs):
        for cat in ("主图", "SKU", "详情页"):
            for child in self.thumb_frames[cat].winfo_children():
                child.destroy()
        self._thumbs = []
        detail_lines = []
        counters = {c: [0, 0] for c in ("主图", "SKU", "详情页")}
        for label, img, trace in thumbs:
            cat = label.split("/", 1)[0] if "/" in label else "主图"
            if cat not in self.thumb_frames:
                cat = "主图"
            th = img.copy()
            th.thumbnail((175, 175), Image.LANCZOS)
            photo = ImageTk.PhotoImage(th)
            self._thumbs.append(photo)
            row, col = counters[cat]
            cell = ttk.Frame(self.thumb_frames[cat], style="CardAlt.TFrame")
            cell.grid(row=row, column=col, padx=4, pady=4, sticky="n")
            ttk.Label(cell, image=photo, style="CardAlt.TLabel").pack(padx=3, pady=(3, 0))
            ttk.Label(cell, text=label.split("/", 1)[-1][:12], style="CardAlt.TLabel").pack(pady=(0, 3))
            col += 1
            if col >= 2:
                col = 0
                row += 1
            counters[cat] = [row, col]
            detail_lines.append("▍ " + label)
            for step in trace:
                detail_lines.append("    · " + step)
            detail_lines.append("")
        for cat in ("主图", "SKU", "详情页"):
            self.thumb_frames[cat].grid_columnconfigure(0, weight=1)
            self.thumb_frames[cat].grid_columnconfigure(1, weight=1)
            self.thumb_canvases[cat].configure(scrollregion=self.thumb_canvases[cat].bbox("all"))
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", "\n".join(detail_lines))
        self.detail.configure(state="disabled")

    def _preview(self):
        if not self._validate():
            return
        seed = int(self.seed_var.get().strip())
        opts = self._collect_options()
        self._set_status("● 预览中…", T.WARN)
        try:
            thumbs = generator.preview("", seed=seed, options=opts, max_images=10,
                                       sources=opts.get("sources"))
        except Exception as exc:
            self._set_status("● 出错", T.DANGER)
            self._log("错误：" + str(exc))
            messagebox.showerror("错误", str(exc))
            return
        if not thumbs:
            self._set_status("● 就绪", T.OK)
            messagebox.showinfo("提示", "素材目录里没有找到图片。")
            return
        self._show_thumbs(thumbs)
        self._set_status("● 就绪", T.OK)
        self._log(f"预览完成，共 {len(thumbs)} 张。")

    def _generate(self):
        if not self._validate():
            return
        out = self.out_var.get().strip()
        count = int(self.count_var.get())
        seed = int(self.seed_var.get().strip())
        options = self._collect_options()
        self.gen_btn.configure(state="disabled")
        self.preview_btn.configure(state="disabled")
        self._set_status("● 生成中…", T.WARN)
        self._log(f"开始生成 {count} 套…")

        def work():
            try:
                n_imgs, n_sets, report = generator.generate(
                    "", out, count=count, seed=seed, options=options,
                    progress_cb=lambda done, total: self._msg_q.put(("progress", done, total)),
                    sources=options.get("sources"))
                self._msg_q.put(("done", n_imgs, n_sets, report))
            except Exception as exc:
                self._msg_q.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                msg = self._msg_q.get_nowait()
                if msg[0] == "progress":
                    _, done, total = msg
                    self._log(f"已完成 {done}/{total} 套")
                elif msg[0] == "done":
                    _, n_imgs, n_sets, report = msg
                    self._set_status("● 完成", T.OK)
                    self._log(f"完成：{n_sets} 套 × {n_imgs} 张，输出到 {self.out_var.get()}（参数见 manifest.json）")
                    if report:
                        if report.get("zip_path"):
                            self._log(f"已打包 zip：{report['zip_path']}")
                        if report.get("zip_error"):
                            self._log("⚠ 打包 zip 失败（图片已正常生成）：" + report["zip_error"])
                        if report.get("psd_skipped"):
                            self._log(f"⚠ 跳过 {report['psd_skipped']} 个 PSD 源文件（请转 JPG/PNG 后再导入）")
                        if report.get("per_variant"):
                            self._log("相似度自检（dHash 距离，越大差异越明显）：")
                            for p in report["per_variant"]:
                                self._log(f"  {p['variant']} 与原图平均差异 {p['avg_diff']}")
                        if report.get("min_pair"):
                            mp = report["min_pair"]
                            self._log(f"  套间最小差异 {mp['distance']}（{mp['a']} vs {mp['b']}）")
                        for w in report.get("warnings", []):
                            self._log("⚠ " + w)
                    self.gen_btn.configure(state="normal")
                    self.preview_btn.configure(state="normal")
                    messagebox.showinfo("完成", f"已生成 {n_sets} 套变体图。")
                elif msg[0] == "error":
                    self._set_status("● 出错", T.DANGER)
                    self._log("错误：" + msg[1])
                    self.gen_btn.configure(state="normal")
                    self.preview_btn.configure(state="normal")
                    messagebox.showerror("错误", msg[1])
        except queue.Empty:
            pass
        self.root.after(200, self._poll)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
