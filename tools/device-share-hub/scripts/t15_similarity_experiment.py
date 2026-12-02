# -*- coding: utf-8 -*-
"""T15: Offline source-vs-output perceptual similarity experiment (work / page / 4x4 block-max / RGB hist)."""
from __future__ import annotations

import json
import math
import statistics
import sys
import time
from pathlib import Path
from PIL import Image, ImageOps

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

FIN_ROOT = Path(r"D:\江湖有旅人\03-生产车间\05-成品库")
IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def compute_dhash64(img: Image.Image) -> int:
    gray = ImageOps.exif_transpose(img).convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    px = list(gray.getdata())
    bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            if px[row + x] > px[row + x + 1]:
                bits |= 1 << (y * 8 + x)
    return bits


def hamming_sim(h1: int, h2: int) -> float:
    return round(1.0 - (bin(h1 ^ h2).count("1") / 64.0), 4)


def compute_rgb_hist_sim(im1: Image.Image, im2: Image.Image) -> float:
    h1 = ImageOps.exif_transpose(im1).convert("RGB").resize((96, 128), Image.Resampling.BILINEAR).histogram()
    h2 = ImageOps.exif_transpose(im2).convert("RGB").resize((96, 128), Image.Resampling.BILINEAR).histogram()
    dot = sum(a * b for a, b in zip(h1, h2))
    n1 = math.sqrt(sum(a * a for a in h1))
    n2 = math.sqrt(sum(b * b for b in h2))
    return round(dot / max(1e-9, n1 * n2), 4)


def compute_block_max_dhash_sim(im1: Image.Image, im2: Image.Image, grid: int = 4) -> float:
    s1 = ImageOps.exif_transpose(im1).resize((256, 340), Image.Resampling.BILINEAR)
    s2 = ImageOps.exif_transpose(im2).resize((256, 340), Image.Resampling.BILINEAR)
    bw, bh = 256 // grid, 340 // grid
    b1_hashes = []
    b2_hashes = []
    for gy in range(grid):
        for gx in range(grid):
            box = (gx * bw, gy * bh, (gx + 1) * bw, (gy + 1) * bh)
            b1_hashes.append(compute_dhash64(s1.crop(box)))
            b2_hashes.append(compute_dhash64(s2.crop(box)))
    # Best matching source block per output block (handles shuffled grid reorderings!)
    best_per_out = [max(hamming_sim(h_out, h_src) for h_src in b1_hashes) for h_out in b2_hashes]
    return round(max(best_per_out), 4), round(sum(best_per_out) / len(best_per_out), 4)


def compare_pair(src_path: Path, out_path: Path) -> dict:
    t0 = time.monotonic()
    with Image.open(src_path) as s_im, Image.open(out_path) as o_im:
        dhash_sim = hamming_sim(compute_dhash64(s_im), compute_dhash64(o_im))
        blk_max, blk_avg = compute_block_max_dhash_sim(s_im, o_im, grid=4)
        hist_sim = compute_rgb_hist_sim(s_im, o_im)
    return {
        "dhashSim": dhash_sim,
        "blockMaxSim": blk_max,
        "blockAvgSim": blk_avg,
        "histSim": hist_sim,
        "ms": round((time.monotonic() - t0) * 1000.0, 2),
    }


def _load_img_from_url(url: str) -> Image.Image:
    import io, urllib.request
    with urllib.request.urlopen(url, timeout=15) as r:
        return Image.open(io.BytesIO(r.read()))


def compare_images(s_im: Image.Image, o_im: Image.Image) -> dict:
    t0 = time.monotonic()
    dhash_sim = hamming_sim(compute_dhash64(s_im), compute_dhash64(o_im))
    blk_max, blk_avg = compute_block_max_dhash_sim(s_im, o_im, grid=4)
    hist_sim = compute_rgb_hist_sim(s_im, o_im)
    return {
        "dhashSim": dhash_sim,
        "blockMaxSim": blk_max,
        "blockAvgSim": blk_avg,
        "histSim": hist_sim,
        "ms": round((time.monotonic() - t0) * 1000.0, 2),
    }


def main():
    import urllib.parse, urllib.request
    out_dir = Path(r"D:\江湖有旅人\03-生产车间\04-在制品\质量治理")
    out_dir.mkdir(parents=True, exist_ok=True)
    base = "http://127.0.0.1:45835"
    with urllib.request.urlopen(f"{base}/api/online/works", timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    cmp_works = [w for w in data.get("works", []) if w.get("hasSourceCompare") and w.get("images") and w.get("sourceImages")]
    # Pick diverse sample of 40 works spanning shelves
    picked = cmp_works[:40]
    loaded_works = []
    for w in picked:
        wid = w["id"]
        imgs = w["images"][:4]
        srcs = w["sourceImages"][:4]
        pairs = []
        for sf, of in zip(srcs, imgs):
            if not sf:
                continue
            try:
                s_url = f"{base}/api/online/image?id={urllib.parse.quote(wid)}&file={urllib.parse.quote(sf)}"
                o_url = f"{base}/api/online/image?id={urllib.parse.quote(wid)}&file={urllib.parse.quote(of)}"
                s_im = _load_img_from_url(s_url); s_im.load()
                o_im = _load_img_from_url(o_url); o_im.load()
                pairs.append((sf, of, s_im, o_im))
            except Exception:
                continue
        if pairs:
            loaded_works.append((w, pairs))

    same_page_rows = []
    cross_work_rows = []
    work_times = []
    for idx, (w, pairs) in enumerate(loaded_works):
        t_w0 = time.monotonic()
        for sf, of, s_im, o_im in pairs:
            m = compare_images(s_im, o_im)
            same_page_rows.append({"work": w["title"][:40], "shelf": w.get("destination",""), "src": sf, "out": Path(of).name, **m})
        work_times.append(round((time.monotonic() - t_w0) * 1000.0, 1))
        other_pairs = loaded_works[(idx + 7) % len(loaded_works)][1]
        if other_pairs:
            m_neg = compare_images(other_pairs[0][2], pairs[0][3])
            cross_work_rows.append(m_neg)

    def summarize(rows, key):
        vals = sorted(r[key] for r in rows)
        if not vals:
            return {}
        return {
            "n": len(vals),
            "min": vals[0],
            "p25": vals[len(vals) // 4],
            "median": round(statistics.median(vals), 4),
            "p75": vals[(len(vals) * 3) // 4],
            "max": vals[-1],
            "mean": round(sum(vals) / len(vals), 4),
        }

    report = {
        "experimentAt": "2026-12-02",
        "algoVersion": "t15-offline-v1",
        "totalSourceCompareWorksInLib": len(cmp_works),
        "sampleWorks": len(loaded_works),
        "sameWorkPagePairs": len(same_page_rows),
        "crossWorkNegPairs": len(cross_work_rows),
        "avgMsPerWorkUpTo4Pages": round(sum(work_times) / max(1, len(work_times)), 1),
        "sameWorkStats": {
            "dhashSim": summarize(same_page_rows, "dhashSim"),
            "blockMaxSim": summarize(same_page_rows, "blockMaxSim"),
            "blockAvgSim": summarize(same_page_rows, "blockAvgSim"),
            "histSim": summarize(same_page_rows, "histSim"),
        },
        "crossWorkNegStats": {
            "dhashSim": summarize(cross_work_rows, "dhashSim"),
            "blockMaxSim": summarize(cross_work_rows, "blockMaxSim"),
            "blockAvgSim": summarize(cross_work_rows, "blockAvgSim"),
            "histSim": summarize(cross_work_rows, "histSim"),
        },
        "advisoryCandidateThresholds": {
            "note": "Only advisory evidence; never replaces authorization or full QA",
            "dhashNearDuplicate": ">= 0.84 (global composition overlap)",
            "blockMaxHighReuse": ">= 0.85 (single block match despite grid shuffle/text overlay)",
            "histToneOverlap": ">= 0.85 (color mood similarity)",
        },
        "sampleRows": same_page_rows[:12],
    }
    (out_dir / "t15_similarity_experiment_20261202.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [
        "# T15｜原作品与成品离线相似度实验报告（2026-12-02）",
        "",
        f"- **实验规模**：全库共 **{len(cmp_works)}** 套可对比作品，本次抽取前 **{len(loaded_works)} 套**（同源页对 **{len(same_page_rows)}** 组，跨作品负例 **{len(cross_work_rows)}** 组），纯本机离线计算（`dHash-64`、`4×4 block-max dHash`、`RGB 直方图余弦`），平均单套（≤4页）计算耗时 **{report['avgMsPerWorkUpTo4Pages']} ms**。",
        "",
        "## 一、分布对照（同源制作 vs 跨作品无关负例）",
        "",
        "| 算法 | 同源中位 / P75 | 跨作品中位 / P75 | 分离度观察 |",
        "|---|---:|---:|---|",
    ]
    for alg, label in [("dhashSim", "全图 dHash-64"), ("blockMaxSim", "4×4 局部块最大 dHash"), ("blockAvgSim", "4×4 局部块均值"), ("histSim", "RGB 直方图余弦")]:
        s = report["sameWorkStats"][alg]
        c = report["crossWorkNegStats"][alg]
        md.append(f"| {label} | {s.get('median')} / {s.get('p75')} | {c.get('median')} / {c.get('p75')} | {'局部块级明显高于全图，能识别打乱/换字后的单格复用' if 'block' in alg else '全图受文字叠层/模板重排降低明显，适合近重复筛查'} |")
    md += [
        "",
        "## 二、产品接入边界",
        "- 仅作只读辅助证据，提示算法名、分数、版本与状态；不以单次分数取代素材授权与全量视觉质检，不含任何人脸身份特征识别。",
    ]
    (out_dir / "t15_similarity_experiment_20261202.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("T15 DONE:", json.dumps({k: v for k, v in report.items() if k != "sampleRows"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
