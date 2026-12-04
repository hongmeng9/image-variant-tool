"""批量生成引擎：读入素材 -> 按套生成差异化变体 -> 按店铺分组导出。
生成时收集每张图的参数明细，并写出 manifest.json。"""
import json
import os
import random
from PIL import Image

from . import transforms

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _dhash(img, size=8):
    """差值哈希：返回 64 位列表，用于感知相似度比较。"""
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(g.get_flattened_data())
    bits = []
    for y in range(size):
        row = px[y * (size + 1):(y + 1) * (size + 1)]
        for x in range(size):
            bits.append(1 if row[x] < row[x + 1] else 0)
    return bits


def _ahash(img, size=8):
    """平均哈希：按整块亮度均值阈值化，返回 64 位列表，对纯色块/logo/水印更敏感。"""
    g = img.convert("L").resize((size, size), Image.LANCZOS)
    px = list(g.get_flattened_data())
    mean = sum(px) / len(px)
    return [1 if p > mean else 0 for p in px]


def _hamming(a, b):
    return sum(x != y for x, y in zip(a, b))


_BLOCK_GRID = 3


def _bits_to_int(bits):
    value = 0
    for bit in bits:
        value = (value << 1) | (1 if bit else 0)
    return value


def _int_to_bits(value, n=64):
    return [(value >> (n - 1 - i)) & 1 for i in range(n)]


def _block_hashes(img, grid=_BLOCK_GRID):
    """把图片切成 grid×grid 块，逐块返回 64 位 aHash 列表。"""
    w, h = img.size
    out = []
    for gy in range(grid):
        for gx in range(grid):
            box = (gx * w // grid, gy * h // grid,
                   (gx + 1) * w // grid, (gy + 1) * h // grid)
            out.append(_ahash(img.crop(box)))
    return out


def _block_weight(gx, gy, grid=_BLOCK_GRID):
    edge_x = gx in (0, grid - 1)
    edge_y = gy in (0, grid - 1)
    if edge_x and edge_y:
        return 1.5
    if edge_x or edge_y:
        return 1.25
    return 1.0


def _block_distance(hashes_a, hashes_b, grid=_BLOCK_GRID):
    """分块加权 RMS 距离：每块算 dhash 汉明距离，边缘/角落加权后取均方根，
    让 logo/工具/水印等局部变化不被整图平均稀释，范围 0-64。"""
    acc = 0.0
    total_w = 0.0
    for idx in range(grid * grid):
        gx = idx % grid
        gy = idx // grid
        weight = _block_weight(gx, gy, grid)
        d = _hamming(hashes_a[idx], hashes_b[idx])
        acc += weight * d * d
        total_w += weight
    return round((acc / total_w) ** 0.5, 1)


def _blend(global_dist, block_dist):
    if global_dist is None:
        return block_dist
    if block_dist is None:
        return global_dist
    return round(0.5 * global_dist + 0.5 * block_dist, 1)


SIM_VS_ORIGINAL_MIN = 10
SIM_PAIR_MIN = 12


def _similarity_report(variants):
    """计算每套与原图的差异距离（全局+分块），以及套间最小距离，返回报告 dict。"""
    report = {"per_variant": [], "min_pair": None, "warnings": []}
    n = len(variants)
    for v in variants:
        diffs = [im.get("diff") for im in v["images"] if im.get("diff") is not None]
        blocks = [im.get("diff_block") for im in v["images"] if im.get("diff_block") is not None]
        blends = [im.get("diff_blend") for im in v["images"] if im.get("diff_blend") is not None]
        avg = round(sum(diffs) / len(diffs), 1) if diffs else None
        avg_block = round(sum(blocks) / len(blocks), 1) if blocks else None
        avg_blend = round(sum(blends) / len(blends), 1) if blends else None
        report["per_variant"].append({
            "variant": v["variant"],
            "avg_diff": avg,
            "avg_diff_block": avg_block,
            "avg_diff_blend": avg_blend,
        })
        v["avg_diff"] = avg_blend if avg_blend is not None else avg
        if avg_blend is not None and avg_blend < SIM_VS_ORIGINAL_MIN:
            report["warnings"].append(
                f"{v['variant']} 与原图差异过小（综合={avg_blend}，全局={avg}，"
                f"分块={avg_block}，阈值 {SIM_VS_ORIGINAL_MIN}），建议开启更多差异化手段")
    best = None
    for i in range(n):
        for j in range(i + 1, n):
            res = _pair_distance(variants[i], variants[j])
            if res is None:
                continue
            if best is None or res["distance"] < best[0]["distance"]:
                best = (res, variants[i]["variant"], variants[j]["variant"])
    if best:
        report["min_pair"] = dict(best[0], a=best[1], b=best[2])
        if best[0]["distance"] < SIM_PAIR_MIN:
            weak = min(best[0]["by_category"].items(), key=lambda kv: kv[1])
            report["warnings"].append(
                f"{best[1]} 与 {best[2]} 之间相似度过高（综合={best[0]['distance']}，"
                f"阈值 {SIM_PAIR_MIN}），最像的是 {weak[0]}（{weak[1]}），可能被平台判定")
    report["thresholds"] = {
        "metric": "全局 dhash-64 汉明距离 + 3×3 分块 aHash 加权均方根（边缘/角落加权），综合=0.5全局+0.5分块，范围 0-64",
        "vs_original_min": SIM_VS_ORIGINAL_MIN,
        "pair_min": SIM_PAIR_MIN,
    }
    return report


def _pair_distance(va, vb):
    """按同一源文件比较两套图，返回全局/分块/综合距离与各分类距离。"""
    g_a = {im.get("file"): im.get("dhash") for im in va["images"] if im.get("dhash") is not None}
    g_b = {im.get("file"): im.get("dhash") for im in vb["images"] if im.get("dhash") is not None}
    b_a = {im.get("file"): im.get("blockhash") for im in va["images"] if im.get("blockhash") is not None}
    b_b = {im.get("file"): im.get("blockhash") for im in vb["images"] if im.get("blockhash") is not None}
    common = [f for f in g_a if f in g_b and f in b_a and f in b_b]
    if not common:
        return None
    g_total = 0.0
    b_total = 0.0
    blend_total = 0.0
    per_cat = {}
    for f in common:
        gd = _hamming(g_a[f], g_b[f])
        bd = _block_distance([_int_to_bits(x) for x in b_a[f]],
                             [_int_to_bits(x) for x in b_b[f]])
        bl = _blend(gd, bd)
        g_total += gd
        b_total += bd
        blend_total += bl
        cat = f.split("/")[0] if "/" in f else "其他"
        per_cat.setdefault(cat, []).append(bl)
    size = len(common)
    per_cat = {c: round(sum(v) / len(v), 1) for c, v in per_cat.items()}
    return {
        "distance": round(blend_total / size, 1),
        "global": round(g_total / size, 1),
        "block": round(b_total / size, 1),
        "by_category": per_cat,
    }


def _normalize_category(folder):
    f = (folder or "").strip()
    if not f:
        return ""
    low = f.lower()
    if "主图" in f or low == "main":
        return "主图"
    if "sku" in low:
        return "SKU"
    if "详情" in f or low == "detail":
        return "详情页"
    return f


def _iter_images(folder):
    for fn in sorted(os.listdir(folder)):
        if os.path.splitext(fn)[1].lower() in IMAGE_EXTS:
            yield fn


def load_source(source_dir):
    """返回 [(category, subfolder, filename, PIL.Image), ...]"""
    entries = []
    subdirs = [d for d in sorted(os.listdir(source_dir))
               if os.path.isdir(os.path.join(source_dir, d))]
    has_known = any(_normalize_category(d) in ("主图", "SKU", "详情页") for d in subdirs)
    if has_known:
        for d in subdirs:
            cat = _normalize_category(d)
            folder = os.path.join(source_dir, d)
            for fn in _iter_images(folder):
                path = os.path.join(folder, fn)
                entries.append((cat, d, fn, Image.open(path).convert("RGB")))
    else:
        for fn in _iter_images(source_dir):
            path = os.path.join(source_dir, fn)
            entries.append(("", "", fn, Image.open(path).convert("RGB")))
    return entries


def _load_overlays(badge_dir=None, watermark_path=None):
    """载入角标图片列表与水印图片（透明通道）。"""
    badge_imgs = []
    if badge_dir and os.path.isdir(badge_dir):
        for fn in sorted(os.listdir(badge_dir)):
            if os.path.splitext(fn)[1].lower() in IMAGE_EXTS:
                try:
                    badge_imgs.append(Image.open(os.path.join(badge_dir, fn)).convert("RGBA"))
                except Exception:
                    continue
    wm = None
    if watermark_path and os.path.isfile(watermark_path):
        try:
            wm = Image.open(watermark_path).convert("RGBA")
        except Exception:
            wm = None
    return badge_imgs, wm


def _entries_from_map(sources):
    """按 {'主图': path, 'SKU': path, '详情页': path} 读取，返回 entries。"""
    entries = []
    for cat, path in (sources or {}).items():
        if not path or not os.path.isdir(path):
            continue
        for fn in _iter_images(path):
            entries.append((cat, "", fn,
                            Image.open(os.path.join(path, fn)).convert("RGB")))
    return entries


def _load_single_image(path):
    """载入单张图（RGBA），失败返回 None。"""
    if path and os.path.isfile(path):
        try:
            return Image.open(path).convert("RGBA")
        except Exception:
            return None
    return None


def _load_backgrounds(bg_dir=None):
    """载入自定义背景图列表（RGB）。"""
    bgs = []
    if bg_dir and os.path.isdir(bg_dir):
        for fn in sorted(os.listdir(bg_dir)):
            if os.path.splitext(fn)[1].lower() in IMAGE_EXTS:
                try:
                    bgs.append(Image.open(os.path.join(bg_dir, fn)).convert("RGB"))
                except Exception:
                    continue
    return bgs


def _load_background_images(paths):
    """载入指定背景图列表（RGB，保持顺序）。"""
    bgs = []
    for p in (paths or []):
        if p and os.path.isfile(p):
            try:
                bgs.append(Image.open(p).convert("RGB"))
            except Exception:
                continue
    return bgs


def _load_tool_imgs(paths):
    """载入工具图列表（保持顺序，透明 PNG/JPG）。"""
    imgs = []
    for p in (paths or []):
        if p and os.path.isfile(p):
            try:
                imgs.append(Image.open(p).convert("RGBA"))
            except Exception:
                continue
    return imgs



def _resolve_category_materials(category_rules):
    """为每个分类加载各自的角标/水印/背景，合并进规则。"""
    resolved = {}
    for cat, rule in (category_rules or {}).items():
        rule = dict(rule)
        if rule.get("badge_dir") or rule.get("watermark_image"):
            badge_imgs, wm = _load_overlays(rule.get("badge_dir"), rule.get("watermark_image"))
            rule["badge_imgs"] = badge_imgs
            rule["watermark_img"] = wm
        if rule.get("logo_fixed"):
            rule["logo_fixed_img"] = _load_single_image(rule.get("logo_fixed"))
        if rule.get("tool_images"):
            rule["tool_imgs"] = _load_tool_imgs(rule.get("tool_images"))
        if rule.get("background_images"):
            rule["background_imgs"] = _load_background_images(rule.get("background_images"))
        elif rule.get("background_dir"):
            rule["background_imgs"] = _load_backgrounds(rule.get("background_dir"))
        resolved[cat] = rule
    return resolved


def generate(source_dir, out_dir, count=10, seed=2026, options=None,
             progress_cb=None, sources=None):
    """生成 count 套变体，并写 manifest.json 记录每张图的参数。"""
    options = dict(options or {})
    badge_imgs, wm = _load_overlays(options.get("badge_dir"), options.get("watermark_image"))
    options["badge_imgs"] = badge_imgs
    options["watermark_img"] = wm
    options["background_imgs"] = _load_backgrounds(options.get("background_dir"))
    if sources:
        entries = _entries_from_map(sources)
    else:
        entries = load_source(source_dir)
    if not entries:
        raise ValueError(f"未在 {source_dir or '所选目录'} 找到任何图片（支持 jpg/png/webp/bmp）")
    os.makedirs(out_dir, exist_ok=True)
    category_rules = _resolve_category_materials(options.get("category_rules") or {})

    psd_total = 0
    for _cat, spath in (sources or {}).items():
        if spath and os.path.isdir(spath):
            try:
                psd_total += sum(1 for f in os.listdir(spath) if f.lower().endswith(".psd"))
            except OSError:
                pass

    shop_prefix = (options.get("shop_prefix") or "店铺").strip() or "店铺"
    manifest = {"seed": seed, "count": count, "variants": []}
    for i in range(count):
        shop_name = f"{shop_prefix}_{i + 1:02d}"
        variant_dir = os.path.join(out_dir, shop_name)
        rng_v = random.Random(seed + i * 7919)
        accent = rng_v.choice(transforms.ACCENT_COLORS)
        frame_color = transforms.random_silver(rng_v)
        bg_pool = []
        for rule in category_rules.values():
            if rule.get("background", True):
                bg_pool.extend(rule.get("background_imgs") or [])
        store_bg = rng_v.choice(bg_pool) if bg_pool else None
        vrec = {"variant": shop_name, "accent": accent, "images": []}
        for j, (cat, subfolder, fn, img) in enumerate(entries):
            rng = random.Random(seed * 1000003 + i * 1009 + j * 131)
            trace = []
            eff = dict(options)
            rule = category_rules.get(cat)
            if rule:
                eff.update(rule)
            if store_bg is not None and eff.get("background", True):
                eff["background_imgs"] = [store_bg]
            eff["frame_color"] = frame_color
            out_img = transforms.build_variant(img, rng, eff, accent, trace)
            target_dir = os.path.join(variant_dir, cat) if cat else variant_dir
            os.makedirs(target_dir, exist_ok=True)
            out_path = os.path.join(target_dir, fn)
            ext = os.path.splitext(fn)[1].lower()
            if ext in (".jpg", ".jpeg"):
                out_img.save(out_path, quality=95, subsampling=0)
            else:
                out_img.save(out_path)
            rel = os.path.join(cat, fn) if cat else fn
            rec = {"file": rel, "steps": trace}
            if options.get("similarity_check", True):
                oh = _dhash(out_img)
                rec["diff"] = _hamming(_dhash(img), oh)
                rec["dhash"] = oh
                out_blocks = _block_hashes(out_img)
                rec["blockhash"] = [_bits_to_int(b) for b in out_blocks]
                rec["diff_block"] = _block_distance(_block_hashes(img), out_blocks)
                rec["diff_blend"] = _blend(rec["diff"], rec["diff_block"])
            vrec["images"].append(rec)
        manifest["variants"].append(vrec)
        if progress_cb:
            progress_cb(i + 1, count)

    report = None
    if options.get("similarity_check", True):
        report = _similarity_report(manifest["variants"])
        manifest["similarity_check"] = report
    if psd_total:
        manifest["notice"] = {
            "psd_skipped": psd_total,
            "hint": "PSD 源文件已跳过，请转成 JPG/PNG 后再导入",
        }
        if report is not None:
            report["psd_skipped"] = psd_total
    if options.get("manifest", True):
        with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)
    return len(entries), count, report


def preview(source_dir, seed=2026, options=None, max_images=6, sources=None):
    """生成第 1 套变体的缩略图预览，返回 [(说明, PIL.Image, 参数明细), ...]"""
    options = dict(options or {})
    badge_imgs, wm = _load_overlays(options.get("badge_dir"), options.get("watermark_image"))
    options["badge_imgs"] = badge_imgs
    options["watermark_img"] = wm
    options["background_imgs"] = _load_backgrounds(options.get("background_dir"))
    if sources:
        entries = _entries_from_map(sources)
    else:
        entries = load_source(source_dir)
    if not entries:
        return []
    category_rules = _resolve_category_materials(options.get("category_rules") or {})
    rng_v = random.Random(seed)
    accent = rng_v.choice(transforms.ACCENT_COLORS)
    frame_color = transforms.random_silver(rng_v)
    bg_pool = []
    for rule in category_rules.values():
        if rule.get("background", True):
            bg_pool.extend(rule.get("background_imgs") or [])
    store_bg = rng_v.choice(bg_pool) if bg_pool else None
    result = []
    for j, (cat, subfolder, fn, img) in enumerate(entries[:max_images]):
        rng = random.Random(seed * 1000003 + j * 131)
        trace = []
        eff = dict(options)
        rule = category_rules.get(cat)
        if rule:
            eff.update(rule)
        if store_bg is not None and eff.get("background", True):
            eff["background_imgs"] = [store_bg]
        eff["frame_color"] = frame_color
        out = transforms.build_variant(img, rng, eff, accent, trace)
        label = f"{cat}/{fn}" if cat else fn
        result.append((label, out, trace))
    return result
