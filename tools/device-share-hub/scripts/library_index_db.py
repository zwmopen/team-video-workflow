# -*- coding: utf-8 -*-
"""SQLite Incremental Index for 300k+ Image Libraries (P20 / P23).

Uses directory/file stat metadata (size + mtime_ns) so cold builds and
incremental updates never hash full media bytes or generate thumbnails at idle.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".heif"})
MAX_CHANGE_LOG_ROWS = 10_000
_NAT_SPLIT_RE = re.compile(r"(\d+)")


def natural_image_sort_key(filename: str) -> Tuple:
    """Sort cover / P1 before P2..P10 naturally (P10 never before P2)."""
    low = filename.lower()
    stem = os.path.splitext(low)[0]
    is_cover = 0 if (stem in ("cover", "封面") or stem.startswith(("p1-", "p1_", "p01", "01-", "01_")) or stem == "p1") else 1
    parts = [int(tok) if tok.isdigit() else tok for tok in _NAT_SPLIT_RE.split(low)]
    return (is_cover, [str(p) if isinstance(p, int) is False else f"{p:012d}" for p in parts], low)


def stable_id(prefix: str, rel_path: str) -> str:
    digest = hashlib.sha256(rel_path.replace("\\", "/").encode("utf-8")).hexdigest()[:20]
    return f"{prefix}_{digest}"


class LibraryIndexDB:
    """Thread-safe SQLite incremental library index."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                k TEXT PRIMARY KEY,
                v TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS categories (
                category_id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                sort_order INTEGER NOT NULL DEFAULT 0,
                work_count INTEGER NOT NULL DEFAULT 0,
                updated_seq INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS works (
                work_id TEXT PRIMARY KEY,
                category_id TEXT NOT NULL,
                category_name TEXT NOT NULL,
                rel_path TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                cover_asset TEXT NOT NULL DEFAULT '',
                asset_count INTEGER NOT NULL DEFAULT 0,
                copy_count INTEGER NOT NULL DEFAULT 0,
                labels_json TEXT NOT NULL DEFAULT '{}',
                mtime_ns INTEGER NOT NULL DEFAULT 0,
                dir_mtime_ns INTEGER NOT NULL DEFAULT 0,
                content_version TEXT NOT NULL DEFAULT '',
                updated_seq INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS assets (
                asset_id TEXT PRIMARY KEY,
                work_id TEXT NOT NULL,
                rel_path TEXT NOT NULL,
                file_name TEXT NOT NULL,
                sort_index INTEGER NOT NULL DEFAULT 0,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                mtime_ns INTEGER NOT NULL DEFAULT 0,
                content_version TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS change_log (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                op TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_works_cat_title ON works(category_id, title);
            CREATE INDEX IF NOT EXISTS idx_works_seq ON works(updated_seq);
            CREATE INDEX IF NOT EXISTS idx_assets_work_sort ON assets(work_id, sort_index);
            """
        )
        if self._get_meta_locked("index_epoch") is None:
            self._set_meta_locked("index_epoch", uuid.uuid4().hex[:16])
            self._set_meta_locked("sequence", "0")
        self._conn.commit()

    def _get_meta_locked(self, key: str) -> Optional[str]:
        row = self._conn.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
        return str(row["v"]) if row else None

    def _set_meta_locked(self, key: str, val: str) -> None:
        self._conn.execute(
            "INSERT INTO meta(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v",
            (key, str(val)),
        )

    def status(self) -> Dict[str, Any]:
        with self._lock:
            epoch = self._get_meta_locked("index_epoch") or ""
            seq = int(self._get_meta_locked("sequence") or "0")
            work_count = self._conn.execute("SELECT COUNT(*) FROM works").fetchone()[0]
            asset_count = self._conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
            cat_count = self._conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
            return {
                "indexEpoch": epoch,
                "sequence": seq,
                "categories": cat_count,
                "works": work_count,
                "assets": asset_count,
            }

    def _append_change_locked(self, entity_type: str, entity_id: str, op: str, payload: Dict[str, Any]) -> int:
        now_ms = int(time.time() * 1000)
        cur = self._conn.execute(
            "INSERT INTO change_log(entity_type, entity_id, op, payload_json, created_at) VALUES(?, ?, ?, ?, ?)",
            (entity_type, entity_id, op, json.dumps(payload, ensure_ascii=False), now_ms),
        )
        seq = int(cur.lastrowid)
        self._set_meta_locked("sequence", str(seq))
        return seq

    def _prune_changelog_locked(self) -> None:
        row = self._conn.execute("SELECT COUNT(*) FROM change_log").fetchone()
        total = int(row[0]) if row else 0
        if total > MAX_CHANGE_LOG_ROWS:
            cutoff_row = self._conn.execute(
                "SELECT seq FROM change_log ORDER BY seq DESC LIMIT 1 OFFSET ?",
                (MAX_CHANGE_LOG_ROWS // 2,),
            ).fetchone()
            if cutoff_row:
                self._conn.execute("DELETE FROM change_log WHERE seq < ?", (int(cutoff_row[0]),))

    def _inspect_generic_work(self, cat_name: str, work_name: str, work_dir: Path) -> Tuple[List[Dict[str, Any]], int, str, int]:
        explicit_order: List[str] = []
        meta_path = work_dir / "metadata.json"
        if meta_path.is_file():
            try:
                mdata = json.loads(meta_path.read_text(encoding="utf-8-sig"))
                if isinstance(mdata, dict):
                    for key in ("pages", "pageMap"):
                        val = mdata.get(key)
                        if isinstance(val, list):
                            for entry in val:
                                fn = entry.get("file") if isinstance(entry, dict) else (entry if isinstance(entry, str) else None)
                                if fn:
                                    explicit_order.append(os.path.basename(fn))
            except Exception:
                pass

        assets: List[Tuple[str, int, int]] = []
        max_mtime = 0
        try:
            dir_st = work_dir.stat()
            dir_mtime_ns = int(getattr(dir_st, "st_mtime_ns", int(dir_st.st_mtime * 1e9)))
            with os.scandir(work_dir) as it:
                for entry in it:
                    if entry.name.startswith((".", "_")):
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    ext = os.path.splitext(entry.name)[1].lower()
                    if ext not in IMAGE_EXTS:
                        continue
                    st = entry.stat(follow_symlinks=False)
                    m_ns = int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)))
                    if m_ns > max_mtime:
                        max_mtime = m_ns
                    assets.append((entry.name, int(st.st_size), m_ns))
        except OSError:
            return [], 0, "", 0

        order_map = {fn.lower(): idx for idx, fn in enumerate(explicit_order)}
        assets.sort(key=lambda a: (0, order_map[a[0].lower()]) if a[0].lower() in order_map else (1, natural_image_sort_key(a[0])))

        fp_parts = [f"{fn}:{sz}:{mt}" for fn, sz, mt in assets]
        content_ver = hashlib.sha1("|".join(fp_parts).encode("utf-8")).hexdigest()[:16]
        out_assets = []
        for idx, (fn, sz, mt) in enumerate(assets):
            rel = f"{cat_name}/{work_name}/{fn}"
            out_assets.append({
                "assetId": stable_id("ast", rel),
                "relPath": rel,
                "fileName": fn,
                "sortIndex": idx,
                "sizeBytes": sz,
                "mtimeNs": mt,
                "contentVersion": hashlib.sha1(f"{fn}:{sz}:{mt}".encode("utf-8")).hexdigest()[:12],
            })
        return out_assets, max(dir_mtime_ns, max_mtime), content_ver, dir_mtime_ns

    def sync_generic_root(self, root_dir: Path, force_full: bool = False) -> Dict[str, Any]:
        """Incremental two-level scan of root/category/work; ignores '_' & '.' subtrees."""
        root_dir = Path(root_dir)
        if not root_dir.is_dir():
            raise FileNotFoundError(f"Library root not found: {root_dir}")

        t0 = time.perf_counter()
        discovered_cats: Dict[str, str] = {}
        discovered_works: Dict[str, Tuple[str, str, Path, int]] = {}

        with os.scandir(root_dir) as cat_it:
            for c_ent in cat_it:
                if c_ent.name.startswith((".", "_")):
                    continue
                if not c_ent.is_dir(follow_symlinks=False):
                    continue
                cid = stable_id("cat", c_ent.name)
                discovered_cats[c_ent.name] = cid
                with os.scandir(c_ent.path) as w_it:
                    for w_ent in w_it:
                        if w_ent.name.startswith((".", "_")):
                            continue
                        if not w_ent.is_dir(follow_symlinks=False):
                            continue
                        rel = f"{c_ent.name}/{w_ent.name}"
                        wid = stable_id("wrk", rel)
                        st = w_ent.stat(follow_symlinks=False)
                        d_mtime = int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)))
                        discovered_works[wid] = (c_ent.name, w_ent.name, Path(w_ent.path), d_mtime)

        added = updated = deleted = 0
        with self._lock:
            stored_root = self._get_meta_locked("root")
            if stored_root and os.path.normcase(stored_root) != os.path.normcase(str(root_dir)):
                # Root changed -> new indexEpoch
                self._conn.execute("DELETE FROM assets")
                self._conn.execute("DELETE FROM works")
                self._conn.execute("DELETE FROM categories")
                self._conn.execute("DELETE FROM change_log")
                self._set_meta_locked("index_epoch", uuid.uuid4().hex[:16])
                self._set_meta_locked("sequence", "0")
            self._set_meta_locked("root", str(root_dir))
            self._set_meta_locked("profile", "generic")

            existing_cats = {
                r["name"]: dict(r)
                for r in self._conn.execute("SELECT category_id, name, work_count FROM categories")
            }
            existing_works = {
                r["work_id"]: (r["dir_mtime_ns"], r["content_version"], r["category_name"], r["title"])
                for r in self._conn.execute("SELECT work_id, dir_mtime_ns, content_version, category_name, title FROM works")
            }

            # Deleted categories
            for cname, crow in existing_cats.items():
                if cname not in discovered_cats:
                    self._conn.execute("DELETE FROM categories WHERE category_id = ?", (crow["category_id"],))
                    self._append_change_locked("category", crow["category_id"], "delete", {"name": cname})

            # Upsert categories
            cat_counts: Dict[str, int] = {c: 0 for c in discovered_cats}
            for wid, (cname, _, _, _) in discovered_works.items():
                cat_counts[cname] = cat_counts.get(cname, 0) + 1

            for idx, (cname, cid) in enumerate(sorted(discovered_cats.items(), key=lambda x: (x[0].casefold(), x[0]))):
                cnt = cat_counts.get(cname, 0)
                if cname not in existing_cats:
                    seq = self._append_change_locked("category", cid, "upsert", {"name": cname, "workCount": cnt})
                    self._conn.execute(
                        "INSERT INTO categories(category_id, name, sort_order, work_count, updated_seq) VALUES(?, ?, ?, ?, ?)",
                        (cid, cname, idx, cnt, seq),
                    )
                elif existing_cats[cname]["work_count"] != cnt:
                    seq = self._append_change_locked("category", cid, "upsert", {"name": cname, "workCount": cnt})
                    self._conn.execute(
                        "UPDATE categories SET sort_order = ?, work_count = ?, updated_seq = ? WHERE category_id = ?",
                        (idx, cnt, seq, cid),
                    )

            # Deleted works
            for wid in list(existing_works.keys()):
                if wid not in discovered_works:
                    self._conn.execute("DELETE FROM assets WHERE work_id = ?", (wid,))
                    self._conn.execute("DELETE FROM works WHERE work_id = ?", (wid,))
                    self._append_change_locked("work", wid, "delete", {})
                    deleted += 1

            # Added or modified works
            for wid, (cname, wname, wpath, d_mtime) in discovered_works.items():
                prev = existing_works.get(wid)
                if not force_full and prev is not None and prev[0] == d_mtime:
                    continue
                assets, max_mtime, content_ver, actual_dir_mtime = self._inspect_generic_work(cname, wname, wpath)
                if prev is not None and prev[1] == content_ver and prev[0] == actual_dir_mtime:
                    continue
                cid = discovered_cats[cname]
                rel_path = f"{cname}/{wname}"
                cover = assets[0]["fileName"] if assets else ""
                seq = self._append_change_locked(
                    "work", wid, "upsert", {"category": cname, "title": wname, "assetCount": len(assets), "contentVersion": content_ver}
                )
                self._conn.execute(
                    """
                    INSERT INTO works(work_id, category_id, category_name, rel_path, title, cover_asset, asset_count,
                                      mtime_ns, dir_mtime_ns, content_version, updated_seq)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(work_id) DO UPDATE SET
                        category_id=excluded.category_id,
                        category_name=excluded.category_name,
                        rel_path=excluded.rel_path,
                        title=excluded.title,
                        cover_asset=excluded.cover_asset,
                        asset_count=excluded.asset_count,
                        mtime_ns=excluded.mtime_ns,
                        dir_mtime_ns=excluded.dir_mtime_ns,
                        content_version=excluded.content_version,
                        updated_seq=excluded.updated_seq
                    """,
                    (wid, cid, cname, rel_path, wname, cover, len(assets), max_mtime, actual_dir_mtime, content_ver, seq),
                )
                self._conn.execute("DELETE FROM assets WHERE work_id = ?", (wid,))
                if assets:
                    self._conn.executemany(
                        "INSERT INTO assets(asset_id, work_id, rel_path, file_name, sort_index, size_bytes, mtime_ns, content_version) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                        [(a["assetId"], wid, a["relPath"], a["fileName"], a["sortIndex"], a["sizeBytes"], a["mtimeNs"], a["contentVersion"]) for a in assets],
                    )
                if prev is None:
                    added += 1
                else:
                    updated += 1

            self._prune_changelog_locked()
            self._conn.commit()
            seq_now = int(self._get_meta_locked("sequence") or "0")
            epoch_now = self._get_meta_locked("index_epoch") or ""

        return {
            "indexEpoch": epoch_now,
            "sequence": seq_now,
            "added": added,
            "updated": updated,
            "deleted": deleted,
            "elapsedMs": round((time.perf_counter() - t0) * 1000, 2),
        }

    def increment_work_touch(self, root_dir: Path, rel_work_paths: List[str]) -> Dict[str, Any]:
        """Targeted incremental refresh for specific work directories without scanning whole tree."""
        root_dir = Path(root_dir)
        t0 = time.perf_counter()
        updated = 0
        with self._lock:
            for rel in rel_work_paths:
                parts = rel.replace("\\", "/").strip("/").split("/")
                if len(parts) != 2 or any(p.startswith((".", "_")) for p in parts):
                    continue
                cname, wname = parts
                wpath = root_dir / cname / wname
                wid = stable_id("wrk", f"{cname}/{wname}")
                cid = stable_id("cat", cname)
                if not wpath.is_dir():
                    self._conn.execute("DELETE FROM assets WHERE work_id = ?", (wid,))
                    self._conn.execute("DELETE FROM works WHERE work_id = ?", (wid,))
                    self._append_change_locked("work", wid, "delete", {})
                    updated += 1
                    continue
                assets, max_mtime, content_ver, dir_mtime = self._inspect_generic_work(cname, wname, wpath)
                cover = assets[0]["fileName"] if assets else ""
                seq = self._append_change_locked("work", wid, "upsert", {"category": cname, "title": wname, "assetCount": len(assets)})
                self._conn.execute(
                    """
                    INSERT INTO works(work_id, category_id, category_name, rel_path, title, cover_asset, asset_count,
                                      mtime_ns, dir_mtime_ns, content_version, updated_seq)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(work_id) DO UPDATE SET
                        cover_asset=excluded.cover_asset, asset_count=excluded.asset_count,
                        mtime_ns=excluded.mtime_ns, dir_mtime_ns=excluded.dir_mtime_ns,
                        content_version=excluded.content_version, updated_seq=excluded.updated_seq
                    """,
                    (wid, cid, cname, f"{cname}/{wname}", wname, cover, len(assets), max_mtime, dir_mtime, content_ver, seq),
                )
                self._conn.execute("DELETE FROM assets WHERE work_id = ?", (wid,))
                if assets:
                    self._conn.executemany(
                        "INSERT INTO assets(asset_id, work_id, rel_path, file_name, sort_index, size_bytes, mtime_ns, content_version) "
                        "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                        [(a["assetId"], wid, a["relPath"], a["fileName"], a["sortIndex"], a["sizeBytes"], a["mtimeNs"], a["contentVersion"]) for a in assets],
                    )
                updated += 1
            self._conn.commit()
            seq_now = int(self._get_meta_locked("sequence") or "0")
        return {"updated": updated, "sequence": seq_now, "elapsedMs": round((time.perf_counter() - t0) * 1000, 2)}

    def get_changes(self, client_epoch: str, since_sequence: int, limit: int = 200) -> Dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        with self._lock:
            epoch = self._get_meta_locked("index_epoch") or ""
            cur_seq = int(self._get_meta_locked("sequence") or "0")
            if client_epoch and client_epoch != epoch:
                return {"indexEpoch": epoch, "currentSequence": cur_seq, "resetRequired": True, "changes": []}
            min_row = self._conn.execute("SELECT MIN(seq) FROM change_log").fetchone()
            min_seq = int(min_row[0]) if min_row and min_row[0] is not None else cur_seq
            if since_sequence > 0 and since_sequence < min_seq - 1:
                return {"indexEpoch": epoch, "currentSequence": cur_seq, "resetRequired": True, "changes": []}
            rows = self._conn.execute(
                "SELECT seq, entity_type, entity_id, op, payload_json, created_at FROM change_log WHERE seq > ? ORDER BY seq ASC LIMIT ?",
                (int(since_sequence), limit),
            ).fetchall()
            changes = [
                {
                    "seq": r["seq"],
                    "entityType": r["entity_type"],
                    "entityId": r["entity_id"],
                    "op": r["op"],
                    "payload": json.loads(r["payload_json"]),
                    "createdAt": r["created_at"],
                }
                for r in rows
            ]
            return {
                "indexEpoch": epoch,
                "currentSequence": cur_seq,
                "resetRequired": False,
                "hasMore": len(changes) == limit and changes[-1]["seq"] < cur_seq,
                "changes": changes,
            }

    def list_works_page(self, category_name: str = "", offset: int = 0, limit: int = 50) -> Dict[str, Any]:
        limit = max(1, min(200, int(limit)))
        offset = max(0, int(offset))
        with self._lock:
            if category_name and category_name != "全部":
                total = self._conn.execute("SELECT COUNT(*) FROM works WHERE category_name = ?", (category_name,)).fetchone()[0]
                rows = self._conn.execute(
                    "SELECT work_id, category_name, title, cover_asset, asset_count, content_version FROM works WHERE category_name = ? ORDER BY title ASC LIMIT ? OFFSET ?",
                    (category_name, limit, offset),
                ).fetchall()
            else:
                total = self._conn.execute("SELECT COUNT(*) FROM works").fetchone()[0]
                rows = self._conn.execute(
                    "SELECT work_id, category_name, title, cover_asset, asset_count, content_version FROM works ORDER BY category_name ASC, title ASC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
            items = [dict(r) for r in rows]
            next_cursor = offset + len(items) if offset + len(items) < total else None
            return {"total": total, "offset": offset, "nextCursor": next_cursor, "works": items}

    def get_work_assets(self, work_id: str, offset: int = 0, limit: int = 50) -> Dict[str, Any]:
        limit = max(1, min(200, int(limit)))
        offset = max(0, int(offset))
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM assets WHERE work_id = ?", (work_id,)).fetchone()[0]
            rows = self._conn.execute(
                "SELECT asset_id, file_name, sort_index, size_bytes, mtime_ns, content_version FROM assets WHERE work_id = ? ORDER BY sort_index ASC LIMIT ? OFFSET ?",
                (work_id, limit, offset),
            ).fetchall()
            items = [dict(r) for r in rows]
            next_cursor = offset + len(items) if offset + len(items) < total else None
            return {"workId": work_id, "total": total, "offset": offset, "nextCursor": next_cursor, "assets": items}
