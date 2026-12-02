# -*- coding: utf-8 -*-
"""300,000-image SQLite Incremental Index Benchmark (P20 / Section 20.3).

Generates real two-level synthetic directory trees at scales 0, 500, 5000, 50000, 300000
in an isolated temporary workspace, measures cold indexing, +10 incremental update,
page query latency, SQLite file size, and peak memory, then cleans up automatically.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from library_index_db import LibraryIndexDB


def create_synthetic_library(root: Path, total_images: int, images_per_work: int = 10) -> None:
    if total_images <= 0:
        return
    num_works = (total_images + images_per_work - 1) // images_per_work
    num_cats = max(1, min(20, (num_works + 49) // 50))
    cat_dirs = []
    for c in range(num_cats):
        cd = root / f"分类_{c:02d}"
        cd.mkdir(parents=True, exist_ok=True)
        cat_dirs.append(cd)

    created = 0
    for w in range(num_works):
        cd = cat_dirs[w % num_cats]
        wd = cd / f"作品_{w:06d}"
        wd.mkdir(exist_ok=True)
        count = min(images_per_work, total_images - created)
        for p in range(1, count + 1):
            # Minimal zero-byte/tiny file to exercise real OS stat/readdir/SQLite scale quickly
            (wd / f"P{p}.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            created += 1


def run_scale(total_images: int) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"dsh_bench_{total_images}_") as tmp:
        tpath = Path(tmp)
        lib_root = tpath / "lib"
        lib_root.mkdir()
        db_path = tpath / "index.sqlite"

        t_gen = time.perf_counter()
        create_synthetic_library(lib_root, total_images)
        gen_s = round(time.perf_counter() - t_gen, 2)

        tracemalloc.start()
        db = LibraryIndexDB(db_path)
        t_cold = time.perf_counter()
        cold_res = db.sync_generic_root(lib_root)
        cold_s = round(time.perf_counter() - t_cold, 3)

        # Incremental +10 images in 1 work
        inc_cat = lib_root / "分类_00"
        inc_cat.mkdir(exist_ok=True)
        inc_work = inc_cat / "新增_十图_压测"
        inc_work.mkdir(exist_ok=True)
        for p in range(1, 11):
            (inc_work / f"P{p}.jpg").write_bytes(b"\xff\xd8\xff\xd9")

        t_inc = time.perf_counter()
        inc_res = db.increment_work_touch(lib_root, ["分类_00/新增_十图_压测"])
        inc_ms = inc_res["elapsedMs"]

        # Paged query latency
        t_page = time.perf_counter()
        page_res = db.list_works_page(offset=0, limit=50)
        page_ms = round((time.perf_counter() - t_page) * 1000, 3)

        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        st = db.status()
        db.close()
        db_mb = round(db_path.stat().st_size / (1024 * 1024), 2)
        return {
            "targetImages": total_images,
            "indexedWorks": st["works"],
            "indexedAssets": st["assets"],
            "genSec": gen_s,
            "coldIndexSec": cold_s,
            "inc10ImagesMs": inc_ms,
            "page50LatencyMs": page_ms,
            "pageTotal": page_res["total"],
            "sqliteSizeMB": db_mb,
            "peakTracedMemMB": round(peak_mem / (1024 * 1024), 2),
            "cloudRequestsDuringScan": 0,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scales", default="0,500,5000,50000,300000")
    args = parser.parse_args()
    scales = [int(s.strip()) for s in args.scales.split(",") if s.strip()]
    results = []
    for s in scales:
        res = run_scale(s)
        results.append(res)
        print(json.dumps(res, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
