# -*- coding: utf-8 -*-
"""Data contract (20.1) + SQLite Incremental Index + Batch Thumbnail & Change Feed tests."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import library_index_db as idx_mod
import online_gallery_service as svc

PNG_1PX = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00"
    b"\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class TestLibraryIndexAndDataContract(unittest.TestCase):
    def test_sqlite_incremental_index_and_all_20_1_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp) / "lib"
            # 1. Normal category without "成品" suffix + empty category + _hidden cat + _hidden work + middle underscore
            (root / "莫干山").mkdir(parents=True)
            (root / "空分类").mkdir()
            (root / "旅行_定制").mkdir()
            (root / "_内部归档" / "作品X").mkdir(parents=True)
            (root / "_内部归档" / "作品X" / "P1.png").write_bytes(PNG_1PX)
            (root / "莫干山" / "_草稿").mkdir()
            (root / "莫干山" / "_草稿" / "P1.png").write_bytes(PNG_1PX)

            w1 = root / "莫干山" / "同名作品"
            w2 = root / "旅行_定制" / "同名作品"
            w1.mkdir()
            w2.mkdir()
            # Natural order: P1, P2, P10
            for fn in ("P10.png", "P2.png", "P1-封面.png"):
                (w1 / fn).write_bytes(PNG_1PX)
            (w2 / "P1.png").write_bytes(PNG_1PX)

            # Multi-version copy & metadata
            (w1 / "文案.txt").write_text(
                "<<<VERSION_START:小红书>>>\n安吉小红书正文内容。\n<<<VERSION_END>>>\n"
                "<<<VERSION_START:抖音>>>\n抖音口播正文。\n<<<VERSION_END>>>\n"
                "<<<VERSION_START:HR>>>\nHR决策正文。\n<<<VERSION_END>>>\n"
                "<<<VERSION_START:朋友圈>>>\n朋友圈文案。\n<<<VERSION_END>>>\n"
                "<<<VERSION_START:定制版>>>\n第五版文案。\n<<<VERSION_END>>>\n",
                encoding="utf-8",
            )
            (w1 / "metadata.json").write_text("{bad json", encoding="utf-8")
            (w2 / "文案.txt").write_text("单篇有效文案内容超过十个字", encoding="utf-8")

            db = idx_mod.LibraryIndexDB(Path(tmp) / "idx.sqlite")
            resources.callback(db.close)
            res1 = db.sync_generic_root(root)
            self.assertEqual(res1["added"], 2)
            st = db.status()
            self.assertEqual(st["categories"], 3)  # 莫干山, 空分类, 旅行_定制 (_内部归档 ignored)
            self.assertEqual(st["works"], 2)
            self.assertEqual(st["assets"], 4)

            wid1 = idx_mod.stable_id("wrk", "莫干山/同名作品")
            wid2 = idx_mod.stable_id("wrk", "旅行_定制/同名作品")
            self.assertNotEqual(wid1, wid2)
            assets1 = db.get_work_assets(wid1)
            self.assertEqual([a["file_name"] for a in assets1["assets"]], ["P1-封面.png", "P2.png", "P10.png"])

            # Add 10 images to a new work -> incremental sync touches only 1 work
            w3 = root / "莫干山" / "新增十图"
            w3.mkdir()
            for i in range(1, 11):
                (w3 / f"P{i}.png").write_bytes(PNG_1PX)
            seq_before = db.status()["sequence"]
            res2 = db.sync_generic_root(root)
            self.assertEqual(res2["added"], 1)
            self.assertEqual(res2["updated"], 0)
            changes = db.get_changes(res1["indexEpoch"], seq_before)
            self.assertFalse(changes["resetRequired"])
            self.assertTrue(any(c["op"] == "upsert" and c["entityType"] == "work" for c in changes["changes"]))

            # Rename & delete category
            (root / "空分类").rename(root / "新空分类")
            res3 = db.sync_generic_root(root)
            cats = db.list_works_page()
            self.assertEqual(cats["total"], 3)

            # Test HTTP endpoints: /api/online/changes, /api/online/work-assets, /api/online/thumbnails/batch
            class H(svc.OnlineGalleryHandler):
                _library_index_instance = db
            H.scanner = svc.WorkScanner(str(root), library_profile="generic")
            H.scanner.scan(force=True)
            with ThreadingHTTPServer(("127.0.0.1", 0), H) as srv:
                t = threading.Thread(target=srv.serve_forever, daemon=True)
                t.start()
                base = f"http://127.0.0.1:{srv.server_port}"
                try:
                    chg = json.loads(urllib.request.urlopen(f"{base}/api/online/changes?indexEpoch={res1['indexEpoch']}&sinceSequence=0").read())
                    self.assertTrue(chg["ok"])
                    self.assertFalse(chg["resetRequired"])
                    self.assertGreaterEqual(len(chg["changes"]), 2)

                    wa = json.loads(urllib.request.urlopen(f"{base}/api/online/work-assets?id={wid1}&cursor=0&limit=2").read())
                    self.assertEqual(wa["total"], 3)
                    self.assertEqual(len(wa["assets"]), 2)
                    self.assertEqual(wa["nextCursor"], 2)

                    # Batch thumbnails with knownVersion skip
                    work_obj = H.scanner.get_work(H.scanner.scan()[0]["id"])
                    fn = work_obj["images"][0]
                    ver = work_obj["contentVersion"]
                    req1 = urllib.request.Request(
                        f"{base}/api/online/thumbnails/batch",
                        data=json.dumps({"items": [{"workId": work_obj["id"], "file": fn}]}).encode(),
                        headers={"Content-Type": "application/json"},
                    )
                    b1 = json.loads(urllib.request.urlopen(req1).read())
                    self.assertTrue(b1["items"][0]["ok"])
                    self.assertFalse(b1["items"][0]["unchanged"])

                    req2 = urllib.request.Request(
                        f"{base}/api/online/thumbnails/batch",
                        data=json.dumps({"items": [{"workId": work_obj["id"], "file": fn, "knownVersion": ver}]}).encode(),
                        headers={"Content-Type": "application/json"},
                    )
                    b2 = json.loads(urllib.request.urlopen(req2).read())
                    self.assertTrue(b2["items"][0]["unchanged"])

                    # Path traversal rejected
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"{base}/api/online/image?path=" + urllib.parse.quote("_内部归档/作品X/P1.png"))
                    self.assertEqual(ctx.exception.code, 404)
                finally:
                    srv.shutdown()
                    srv.server_close()


if __name__ == "__main__":
    unittest.main()
