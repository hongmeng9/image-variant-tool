#!/usr/bin/env python3
"""命令行入口：python run_cli.py --source 素材 --out 输出 --count 50"""
import argparse

from imgvariant import generator


def main():
    ap = argparse.ArgumentParser(description="主图/SKU/详情页批量差异化图片生成")
    ap.add_argument("--source", required=True, help="素材目录（可含 主图/ SKU/ 详情页/ 子目录）")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--count", type=int, default=10, help="生成套数")
    ap.add_argument("--seed", type=int, default=2026, help="随机种子")
    ap.add_argument("--no-recompose", action="store_true", help="关闭构图变化")
    ap.add_argument("--no-background", action="store_true", help="关闭背景替换")
    ap.add_argument("--no-color", action="store_true", help="关闭色彩分级")
    ap.add_argument("--no-badge", action="store_true", help="关闭角标")
    ap.add_argument("--no-mirror", action="store_true", help="关闭镜像")
    ap.add_argument("--frame", action="store_true", help="开启边框")
    ap.add_argument("--watermark", action="store_true", help="开启水印")
    ap.add_argument("--watermark-image", default="", help="水印图片路径（透明PNG）")
    ap.add_argument("--badge-dir", default="", help="角标图片目录（PNG，随机选取）")
    ap.add_argument("--background-dir", default="", help="背景图目录（随机铺满）")
    ap.add_argument("--ref", action="store_true", help="开启参照物叠加")
    ap.add_argument("--ref-dir", default="", help="参照物目录（透明PNG，如硬币/直尺/手腕）")
    ap.add_argument("--dimension", action="store_true", help="开启尺寸标注线")
    ap.add_argument("--dimension-text", default="宽 22mm,厚 3mm", help="标注文字，逗号分隔")
    ap.add_argument("--max-edge", type=int, default=0, help="输出最长边像素，0=不限制")
    ap.add_argument("--intensity", choices=["弱", "中", "强"], default="中", help="差异强度")
    ap.add_argument("--shop-prefix", default="店铺", help="店铺文件夹名前缀")
    ap.add_argument("--zip", action="store_true", help="生成后打包 zip")
    ap.add_argument("--no-protect-color", action="store_true", help="关闭产品色彩保护（允许整体调色）")
    ap.add_argument("--no-manifest", action="store_true", help="不写 manifest.json")
    ap.add_argument("--badge-texts", default="新品,热卖,包邮,正品,限时,爆款", help="角标词，逗号分隔")
    ap.add_argument("--watermark-text", default="", help="水印文字")
    args = ap.parse_args()

    options = {
        "recompose": not args.no_recompose,
        "background": not args.no_background,
        "color": not args.no_color,
        "badge": not args.no_badge,
        "mirror": not args.no_mirror,
        "frame": args.frame,
        "watermark": args.watermark,
        "watermark_text": args.watermark_text,
        "badge_texts": [s.strip() for s in args.badge_texts.split(",") if s.strip()],
        "watermark_image": args.watermark_image,
        "badge_dir": args.badge_dir,
        "background_dir": args.background_dir,
        "ref": args.ref,
        "ref_dir": args.ref_dir,
        "dimension": args.dimension,
        "dimension_texts": [t.strip() for t in args.dimension_text.split(",") if t.strip()],
        "manifest": not args.no_manifest,
        "max_edge": args.max_edge,
        "intensity": {"弱": 0.5, "中": 1.0, "强": 1.5}[args.intensity],
        "shop_prefix": args.shop_prefix,
        "zip": args.zip,
        "protect_color": not args.no_protect_color,
    }
    n_imgs, n_sets, report = generator.generate(
        args.source, args.out, count=args.count, seed=args.seed, options=options,
        progress_cb=lambda done, total: print(f"\r[{done}/{total}]", end="", flush=True))
    print(f"\n完成：{n_sets} 套 × {n_imgs} 张 -> {args.out}")
    if report:
        if report.get("psd_skipped"):
            print(f"\n⚠ 跳过 {report['psd_skipped']} 个 PSD 源文件（请转 JPG/PNG）")
        print("\n相似度自检（dHash 汉明距离，越大差异越明显）：")
        for p in report["per_variant"]:
            print(f"  {p['variant']}: 与原图平均差异 {p['avg_diff']}")
        if report["min_pair"]:
            mp = report["min_pair"]
            print(f"  套间最小差异: {mp['a']} vs {mp['b']} = {mp['distance']}")
        for w in report["warnings"]:
            print(f"  警告: {w}")


if __name__ == "__main__":
    main()
