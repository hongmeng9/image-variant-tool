"""图像变换原语：颜色分级、背景替换、构图变化、角标/水印/边框。
每个函数可选接收 trace 列表，把本次抽到的具体参数以人类可读文本追加进去。"""
import os
import colorsys
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BG_COLORS = [
    # 留白 / 低饱和浅灰
    (247, 247, 246), (245, 245, 244), (243, 243, 241), (240, 240, 240),
    # 冷调
    (232, 238, 244), (226, 236, 242), (220, 232, 240), (235, 246, 250),
    # 暖调
    (242, 235, 226), (240, 230, 220), (236, 228, 216), (247, 245, 235),
    # 低饱和色
    (240, 244, 238), (238, 243, 241), (244, 240, 246), (242, 242, 248),
]
# 强档：更明显的低饱和彩色背景
BG_COLORS_STRONG = [
    (188, 218, 238), (166, 212, 214), (178, 222, 188), (214, 226, 166),
    (240, 210, 168), (236, 188, 168), (214, 188, 230), (240, 188, 200),
]
ACCENT_COLORS = [
    (214, 69, 65), (224, 130, 40), (52, 152, 219), (46, 139, 87),
    (155, 89, 182), (231, 76, 60), (26, 188, 156), (108, 92, 231),
]
BADGE_COLORS = [
    (214, 69, 65), (224, 100, 30), (30, 110, 190), (30, 130, 80),
    (140, 70, 170), (200, 60, 50), (20, 150, 140), (90, 80, 200),
]

_FONT_CACHE = {}


def _font(size):
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    candidates = [
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
        ("/Library/Fonts/Arial Unicode.ttf", 0),
        ("C:/Windows/Fonts/msyh.ttc", 0),
        ("C:/Windows/Fonts/msyhbd.ttc", 0),
        ("C:/Windows/Fonts/simhei.ttf", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ]
    for path, idx in candidates:
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, size, index=idx)
                _FONT_CACHE[size] = f
                return f
            except Exception:
                continue
    _FONT_CACHE[size] = ImageFont.load_default()
    return _FONT_CACHE[size]


def add_vignette(img, rng, strength=1.0, trace=None):
    """轻微暗角，只压暗四角；强档才明显。"""
    amount = 0.14 * max(0.0, strength - 1.0)
    if amount < 0.005:
        return img
    im = img.convert("RGB")
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    factor = 1.0 - amount * np.clip(d, 0, 1) ** 2
    arr = np.asarray(im).astype(np.float32) * factor[..., None]
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if trace is not None:
        trace.append(f"暗角: {amount * 100:.0f}%")
    return out


def _gradient(w, h, c1, c2, vertical):
    arr = np.zeros((h, w, 3), np.uint8)
    t = np.linspace(0.0, 1.0, h)[:, None] if vertical else np.linspace(0.0, 1.0, w)[None, :]
    for i in range(3):
        arr[..., i] = (c1[i] + (c2[i] - c1[i]) * t).astype(np.uint8)
    return Image.fromarray(arr)


def _radial(w, h, c1, c2):
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = w / 2.0, h / 2.0
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    d = d / max(d.max(), 1.0)
    arr = np.zeros((h, w, 3), np.uint8)
    for i in range(3):
        arr[..., i] = (c1[i] + (c2[i] - c1[i]) * d).astype(np.uint8)
    return Image.fromarray(arr)


def make_background(w, h, rng, strength=1.0):
    """生成随机背景，返回 (图片, 描述)。strength 越大背景越有对比。"""
    if strength <= 0.75:
        palette = BG_COLORS[:4]
        kinds = ["solid", "paper"]
    elif strength <= 1.25:
        palette = BG_COLORS
        kinds = ["solid", "vgrad", "hgrad", "radial", "paper"]
    else:
        palette = BG_COLORS_STRONG
        kinds = ["vgrad", "hgrad", "radial", "solid"]
    kind = rng.choice(kinds)
    c1, c2 = rng.choice(palette), rng.choice(palette)
    if kind == "solid":
        return Image.new("RGB", (w, h), c1), f"纯色 RGB{c1}"
    if kind == "paper":
        base = rng.choice([(248, 248, 247), (247, 247, 246), (249, 248, 246)])
        c2 = tuple(max(0, c - 9) for c in base)
        return _gradient(w, h, c2, base, True), f"留白质感 RGB{base}"
    if kind == "vgrad":
        return _gradient(w, h, c1, c2, True), f"垂直渐变 RGB{c1}→RGB{c2}"
    if kind == "hgrad":
        return _gradient(w, h, c1, c2, False), f"水平渐变 RGB{c1}→RGB{c2}"
    return _radial(w, h, c1, c2), f"径向渐变 RGB{c1}→RGB{c2}"


def cover_crop(img, w, h):
    """等比缩放并中心裁切，把自定义背景图铺满 w×h。"""
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    im = img.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    return im.crop((x, y, x + w, y + h))


def replace_background(img, rng, tolerance=None, trace=None, custom_bgs=None,
                       strength=1.0, protect_pixels=False):
    """检测近纯色背景并替换为新背景；透明图直接合成。
    custom_bgs：可选的自定义背景图列表，优先从中随机取一张铺满。
    strength：控制新背景的颜色对比度。"""

    def pick_bg(w, h):
        if custom_bgs:
            return cover_crop(rng.choice(custom_bgs), w, h), "自定义背景图"
        return make_background(w, h, rng, strength)

    if img.mode == "RGBA":
        bg, desc = pick_bg(img.size[0], img.size[1])
        if trace is not None:
            trace.append("背景替换(透明图): " + desc)
        return Image.alpha_composite(bg.convert("RGBA"), img).convert("RGB")
    rgb = img.convert("RGB")
    arr = np.asarray(rgb).astype(np.int16)
    h, w = arr.shape[:2]
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    mean = border.mean(axis=0)
    var = ((border - mean) ** 2).sum()
    if tolerance is None:
        if var > 900:
            if trace is not None:
                trace.append("背景替换: 跳过（边缘背景不够统一）")
            return rgb
        tolerance = 48
    dist = np.sqrt(((arr - mean) ** 2).sum(axis=2))
    binary = (dist < tolerance).astype(np.uint8)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    keep = np.zeros((h, w), np.uint8)
    for i in range(1, num):
        x, y, ww, hh, _ = stats[i]
        if x == 0 or y == 0 or x + ww == w or y + hh == h:
            keep[labels == i] = 1
    if keep.sum() < 0.02 * h * w:
        if trace is not None:
            trace.append("背景替换: 跳过（背景区域占比太小）")
        return rgb
    if protect_pixels:
        keep_f = keep.astype(np.float32)[..., None]
    else:
        keep_f = cv2.GaussianBlur(keep.astype(np.float32), (5, 5), 0)[..., None]
    bg, desc = pick_bg(w, h)
    bg_arr = np.asarray(bg).astype(np.float32)
    out = arr.astype(np.float32) * (1 - keep_f) + bg_arr * keep_f
    if trace is not None:
        trace.append("背景替换: " + desc)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def _detect_bg_color(img):
    arr = np.asarray(img.convert("RGB")).astype(np.int16)
    h, w = arr.shape[:2]
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    return tuple(int(x) for x in border.mean(axis=0))


def recompose(img, rng, trace=None):
    """构图变化：放大裁切 / 留边 / 平移 / 轻微旋转。"""
    w, h = img.size
    op = rng.choice(["zoom", "pad", "offset", "rotate", "detail", "thirds"])
    if op == "detail":
        s = rng.uniform(0.18, 0.30)
        region = rng.choice(["center", "top", "bottom", "left", "right",
                             "tl", "tr", "bl", "br"])
        centers = {"center": (0.5, 0.5), "top": (0.5, 0.32), "bottom": (0.5, 0.68),
                   "left": (0.32, 0.5), "right": (0.68, 0.5), "tl": (0.32, 0.32),
                   "tr": (0.68, 0.32), "bl": (0.32, 0.68), "br": (0.68, 0.68)}
        cx, cy = centers[region]
        cw, chh = int(w * (1 - s)), int(h * (1 - s))
        x0 = max(0, min(int(w * cx - cw / 2), w - cw))
        y0 = max(0, min(int(h * cy - chh / 2), h - chh))
        box = (x0, y0, x0 + cw, y0 + chh)
        if trace is not None:
            trace.append(f"构图: 特写裁切({region}) {s * 100:.0f}%")
        return img.crop(box).resize((w, h), Image.LANCZOS)
    if op == "thirds":
        side = rng.choice(["left", "right", "top", "bottom"])
        m = rng.uniform(0.10, 0.18)
        color = _detect_bg_color(img)
        nw, nh = int(w * (1 + m)), int(h * (1 + m))
        canvas = Image.new("RGB", (nw, nh), color)
        if side == "left":
            canvas.paste(img, (0, (nh - h) // 2))
        elif side == "right":
            canvas.paste(img, (nw - w, (nh - h) // 2))
        elif side == "top":
            canvas.paste(img, ((nw - w) // 2, 0))
        else:
            canvas.paste(img, ((nw - w) // 2, nh - h))
        if trace is not None:
            trace.append(f"构图: 三分留白({side}) {m * 100:.0f}%")
        return canvas.resize((w, h), Image.LANCZOS)
    if op == "zoom":
        s = rng.uniform(0.05, 0.15)
        box = (int(w * s), int(h * s), w - int(w * s), h - int(h * s))
        if trace is not None:
            trace.append(f"构图: 中心放大 {s * 100:.0f}%")
        return img.crop(box).resize((w, h), Image.LANCZOS)
    if op == "pad":
        m = rng.uniform(0.03, 0.08)
        color = rng.choice(BG_COLORS)
        nw, nh = int(w * (1 + m)), int(h * (1 + m))
        canvas = Image.new("RGB", (nw, nh), color)
        canvas.paste(img, ((nw - w) // 2, (nh - h) // 2))
        if trace is not None:
            trace.append(f"构图: 留边 {m * 100:.0f}% 底色RGB{color}")
        return canvas.resize((w, h), Image.LANCZOS)
    if op == "offset":
        dx = int(w * rng.uniform(-0.04, 0.04))
        dy = int(h * rng.uniform(-0.04, 0.04))
        color = _detect_bg_color(img)
        canvas = Image.new("RGB", (w, h), color)
        canvas.paste(img, (dx, dy))
        if trace is not None:
            trace.append(f"构图: 平移 ({dx:+d}, {dy:+d}) 像素")
        return canvas
    angle = rng.uniform(-2.0, 2.0)
    color = _detect_bg_color(img)
    rotated = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=color)
    rw, rh = rotated.size
    box = ((rw - w) // 2, (rh - h) // 2, (rw - w) // 2 + w, (rh - h) // 2 + h)
    if trace is not None:
        trace.append(f"构图: 旋转 {angle:+.1f}°")
    return rotated.crop(box)


def random_silver(rng):
    """为单个店铺生成一个连续的金属银调颜色：色相/明暗/饱和度随机，店铺多时不重复。"""
    hue = rng.random()
    light = rng.uniform(0.68, 0.87)
    sat = rng.uniform(0.16, 0.40)
    r, g, b = colorsys.hls_to_rgb(hue, light, sat)
    return (int(r * 255), int(g * 255), int(b * 255))


def add_frame(img, rng, accent, trace=None, color=None):
    """银色纤细圆角边框：优先用每个店铺的独立银调 color，缺省时按 accent 混合。"""
    w, h = img.size
    t = 3
    if color:
        c = color
    elif accent:
        base = (210, 213, 218)
        c = (int(base[0] * 0.5 + accent[0] * 0.5),
             int(base[1] * 0.5 + accent[1] * 0.5),
             int(base[2] * 0.5 + accent[2] * 0.5))
    else:
        c = (208, 211, 217)
    radius = max(8, int(round(min(w, h) * 0.02)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=c, width=t)
    if trace is not None:
        trace.append(f"边框: 银调 {t}px 圆角{radius}px RGB{c}")
    return img


def logo_box(img_w, img_h, overlay, margin=28, width=120):
    """返回 logo 在目标图上的渲染尺寸 (nw, nh)。"""
    if overlay is None:
        return (0, 0)
    ow, oh = overlay.size
    nw = width
    if nw > img_w - 2 * margin:
        nw = max(1, img_w - 2 * margin)
    nh = max(1, int(oh * nw / ow))
    if nh > img_h - 2 * margin:
        nh = max(1, img_h - 2 * margin)
        nw = max(1, int(ow * nh / oh))
    return (nw, nh)


def _sharpen(im, radius=2, percent=90, threshold=2):
    """只锐化 RGB，保留透明通道，避免透明边缘出现光晕。"""
    if im.mode == "RGBA":
        alpha = im.getchannel("A")
        rgb = im.convert("RGB").filter(
            ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=threshold))
        out = rgb.convert("RGBA")
        out.putalpha(alpha)
        return out
    return im.filter(ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=threshold))


def tools_box(img_w, img_h, tool_imgs, gap=12, margin=10, size_frac=0.35):
    """返回工具组包围盒 (gw, gh) 与每张图尺寸列表。

    size_frac = 工具最长边占图片短边的比例（0.03~1.0），等比缩放保持原始像素。
    """
    sizes = []
    max_long = min(img_w - 2 * margin, img_h - 2 * margin,
                   int(min(img_w, img_h) * size_frac))
    if max_long <= 1:
        max_long = max(1, min(img_w - 2 * margin, img_h - 2 * margin))
    for tool in tool_imgs or []:
        if tool is None:
            continue
        if tool.mode != "RGBA":
            tool = tool.convert("RGBA")
        tw, th = tool.size
        scale = max_long / max(tw, th)
        tw = max(1, int(tw * scale))
        th = max(1, int(th * scale))
        sizes.append((tw, th))
    if not sizes:
        return (0, 0), []
    gw = sum(tw for tw, _ in sizes) + gap * (len(sizes) - 1)
    gh = max(th for _, th in sizes)
    max_w = img_w - 2 * margin
    sum_tw = sum(tw for tw, _ in sizes)
    if gw > max_w and sum_tw > 0:
        avail = max_w - gap * (len(sizes) - 1)
        factor = avail / sum_tw
        sizes = [(max(1, int(tw * factor)), max(1, int(th * factor))) for tw, th in sizes]
        gw = sum(tw for tw, _ in sizes) + gap * (len(sizes) - 1)
        gh = max(th for _, th in sizes)
    return (gw, gh), sizes


def overlay_logo(img, overlay, trace=None, margin=28, width=120, pos=(0.0, 0.0)):
    """店铺 logo：宽 width px；pos=(fx,fy) 在安全区内归一化定位（默认左上）。"""
    if overlay is None:
        return img
    if overlay.mode != "RGBA":
        overlay = overlay.convert("RGBA")
    im = img.convert("RGBA")
    w, h = im.size
    nw, nh = logo_box(w, h, overlay, margin, width)
    if nw <= 0 or nh <= 0:
        return img
    ov = overlay.resize((nw, nh), Image.LANCZOS)
    ov = _sharpen(ov)
    fx, fy = pos
    x = margin + fx * max(0, w - nw - 2 * margin)
    y = margin + fy * max(0, h - nh - 2 * margin)
    im.alpha_composite(ov, (int(x), int(y)))
    if trace is not None:
        trace.append(f"logo: 宽{nw}px 位置({fx:.2f},{fy:.2f})")
    return im.convert("RGB")


def overlay_tools(img, tool_imgs, trace=None, gap=12, margin=10, pos=(1.0, 1.0), size_frac=0.35):
    """工具图：pos=(fx,fy) 在安全区内归一化定位（默认右下），多张向右水平排列。"""
    im = img.convert("RGBA")
    w, h = im.size
    (gw, gh), sizes = tools_box(w, h, tool_imgs, gap, margin, size_frac)
    if not sizes:
        if trace is not None:
            trace.append("工具: 未提供图片")
        return im.convert("RGB")
    fx, fy = pos
    gx = margin + fx * max(0, w - gw - 2 * margin)
    gy = margin + fy * max(0, h - gh - 2 * margin)
    x, y = int(gx), int(gy)
    for tool, (tw, th) in zip([t for t in tool_imgs if t is not None], sizes):
        if tool.mode != "RGBA":
            tool = tool.convert("RGBA")
        tool = tool.resize((tw, th), Image.LANCZOS)
        tool = _sharpen(tool)
        im.alpha_composite(tool, (x, y))
        x += tw + gap
    if trace is not None:
        trace.append(f"工具: {len(sizes)} 张 位置({fx:.2f},{fy:.2f}) 尺寸{gw}x{gh}px")
    return im.convert("RGB")


def _brand_lockup(text, font_size):
    """把品牌文字排版成上下结构的白色 lockup：英文主标（加字距）+ 中文副标。"""
    text = (text or "").strip()
    if not text:
        return None
    if "\n" in text:
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        sizes = [font_size] * len(lines)
    else:
        cjk = "".join(ch for ch in text if "\u4e00" <= ch <= "\u9fff")
        lat = "".join(ch for ch in text if (ch.isascii() and not ch.isspace()))
        if cjk and lat:
            lines = [lat, cjk]
            sizes = [font_size, max(10, int(font_size * 0.58))]
        else:
            lines = [cjk or lat or text]
            sizes = [font_size]

    rendered = []
    max_w = 0
    for ln, sz in zip(lines, sizes):
        f = _font(sz)
        stroke = max(1, int(round(sz * 0.08)))
        display = " ".join(ln) if all(ch.isascii() for ch in ln) else ln
        probe = ImageDraw.Draw(Image.new("RGBA", (8, 8), (0, 0, 0, 0)))
        l, t, r, b = probe.textbbox((0, 0), display, font=f, stroke_width=stroke)
        w, h = r - l, b - t
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((-l, -t), display, font=f, fill=(255, 255, 255, 255),
                                stroke_width=stroke, stroke_fill=(255, 255, 255, 255))
        rendered.append(img)
        max_w = max(max_w, img.width)

    gap = max(2, int(font_size * 0.22))
    total_h = sum(i.height for i in rendered) + gap * (len(rendered) - 1)
    lockup = Image.new("RGBA", (max_w, total_h), (0, 0, 0, 0))
    y = 0
    for img in rendered:
        lockup.alpha_composite(img, ((max_w - img.width) // 2, y))
        y += img.height + gap
    return lockup


def overlay_darkwm_text(img, text, rng, trace=None, opacity=0.05, coverage=0.09,
                         angle=-45, shift=20):
    """暗水印文字：整体固定旋转 angle°（默认 -45°），按目标覆盖率平铺，
    每张图整体平移 ±shift 像素，使不同图的位置错开。"""
    text = (text or "").strip()
    if not text:
        if trace is not None:
            trace.append("暗水印: 未填写文字")
        return img
    im = img.convert("RGBA")
    w, h = im.size
    base = min(w, h)
    font_size = max(8, int(base * 0.04) - 10)
    ov = _brand_lockup(text, font_size)
    if ov is None:
        return img
    # 整体固定旋转 angle°
    if angle:
        ov = ov.rotate(angle, expand=True, resample=Image.BICUBIC)
    ov.putalpha(ov.split()[3].point(lambda x: int(x * opacity)))
    # 密度：按 面积/覆盖率 求步长，与原来一致
    area = ov.width * ov.height
    step = max(int((area / max(coverage, 0.01)) ** 0.5), 1)
    step_x = max(ov.width + 1, step)
    step_y = max(ov.height + 1, step)
    # 每张图整体平移 ±shift 像素
    ox = int(rng.uniform(-shift, shift))
    oy = int(rng.uniform(-shift, shift))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = oy - step_y
    while y < h:
        x = ox - step_x
        while x < w:
            layer.alpha_composite(ov, (x, y))
            x += step_x
        y += step_y
    out = Image.alpha_composite(im, layer)
    if trace is not None:
        trace.append(
            f"暗水印: 「{text}」字号{font_size}px 透明度{opacity*100:.0f}% "
            f"固定旋转{angle}° 步长{step_x}x{step_y} 平移({ox},{oy})")
    return out.convert("RGB")


def build_variant(img, rng, options, accent, trace=None):
    """按启用的变换组合生成一张变体图，trace 记录每一步的具体参数。"""
    if trace is None:
        trace = []
    out = img
    # 镜像只在产品层先做：后续背景/logo/工具/暗水印/边框不再镜像
    mirror_mode = options.get("mirror_mode")
    if mirror_mode in ("h", "horizontal"):
        out = out.transpose(Image.FLIP_LEFT_RIGHT)
        trace.append("镜像: 横向(产品)")
    elif mirror_mode in ("v", "vertical"):
        out = out.transpose(Image.FLIP_TOP_BOTTOM)
        trace.append("镜像: 纵向(产品)")
    else:
        trace.append("镜像: 未启用")
    protect_pixels = options.get("protect_pixels", False)
    if options.get("recompose", True) and not protect_pixels:
        out = recompose(out, rng, trace)
    else:
        trace.append("构图变化: 未启用" + ("（保护像素）" if protect_pixels else ""))
    intensity = options.get("intensity", 1.0)
    if options.get("background", True):
        out = replace_background(out, rng, strength=intensity, trace=trace,
                                 custom_bgs=options.get("background_imgs"),
                                 protect_pixels=protect_pixels)
    else:
        trace.append("背景替换: 未启用")
    if intensity >= 1.2:
        out = add_vignette(out, rng, strength=intensity, trace=trace)
    if options.get("darkwm", False):
        darkwm_text = (options.get("darkwm_text") or "").strip()
        if darkwm_text:
            out = overlay_darkwm_text(out, darkwm_text, rng, trace=trace,
                                      opacity=options.get("darkwm_opacity", 0.05),
                                      coverage=options.get("darkwm_coverage", 0.09))
        else:
            trace.append("暗水印: 未填写文字")
    else:
        trace.append("暗水印: 未启用")

    max_edge = options.get("max_edge", 0)
    if max_edge and max(out.size) > max_edge:
        scale = max_edge / max(out.size)
        nw = max(1, int(round(out.width * scale)))
        nh = max(1, int(round(out.height * scale)))
        out = out.resize((nw, nh), Image.LANCZOS)
        if trace is not None:
            trace.append(f"输出缩放: 最长边 {max_edge}px → {nw}x{nh}")

    if options.get("frame", False):
        out = add_frame(out, rng, accent, trace=trace,
                         color=options.get("frame_color"))
    else:
        trace.append("边框: 未启用")

    # logo / 工具在最终输出尺寸上叠加：logo 固定 120px 宽，工具按比例，单次缩放更清晰
    if options.get("badge", True):
        fixed = options.get("logo_fixed_img")
        if fixed is not None:
            out = overlay_logo(out, fixed, trace=trace,
                               pos=options.get("logo_pos", (0.0, 0.0)))
        else:
            badge_imgs = options.get("badge_imgs")
            if badge_imgs:
                out = overlay_logo(out, rng.choice(badge_imgs), trace=trace,
                                   pos=options.get("logo_pos", (0.0, 0.0)))
            else:
                trace.append("logo: 未提供图片")
    else:
        trace.append("logo: 未启用")
    if options.get("watermark", False):
        tool_imgs = list(options.get("tool_imgs") or [])
        wm = options.get("watermark_img")
        if wm is not None:
            tool_imgs = [wm] + tool_imgs
        tool_imgs = [t for t in tool_imgs if t is not None]
        if tool_imgs:
            out = overlay_tools(out, tool_imgs, trace=trace,
                                pos=options.get("tool_pos", (1.0, 1.0)),
                                size_frac=options.get("tool_size", 0.35))
        else:
            trace.append("工具: 未提供图片")
    else:
        trace.append("工具: 未启用")

    return out
