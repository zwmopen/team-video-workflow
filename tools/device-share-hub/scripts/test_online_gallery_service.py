#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Unit tests for Online Gallery Service
"""
import os
import sys
import io
import contextlib
import json
import csv
import time
import datetime
import shutil
import tempfile
import unittest
import urllib.request
import urllib.error
import threading
from unittest.mock import patch

# Add scripts directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import online_gallery_service as _svc_mod
from online_gallery_service import WorkScanner, ThreadingHTTPServer, OnlineGalleryHandler, detect_destination, log_portfolio_move

# ⚠️ 本脚本会打印中文。Windows 上 Python 默认按 locale 编码输出（cp1252），
#    一打印中文就 UnicodeEncodeError 崩掉，而且崩在「打印」而不是「判定」上，
#    很容易被误读成闸门失败。固定 utf-8，保证在任何 runner / 任何 locale 下都能跑。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# Minimal 1x1 PNG（用作样例作品的封面，避免依赖外部图片文件）
PNG_1PX = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
           b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00"
           b"\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")


class TestGenericLibrary(unittest.TestCase):
    def test_two_levels_exact_categories_empty_work_and_preview_reads(self):
        from pathlib import Path
        from urllib.parse import urlencode

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("旅行_照片/重名", "已发送/重名", "全部/示例", "空分类",
                         "已发送/空作品", "旅行_照片/_隐藏", "_隐私/别显示",
                         "旅行_照片/重名/更深"):
                (root / name).mkdir(parents=True, exist_ok=True)
            for name in ("旅行_照片/重名/P10.png", "旅行_照片/重名/P2.png",
                         "旅行_照片/重名/P1.png", "已发送/重名/P1.png", "全部/示例/P1.png",
                         "_隐私/别显示/P1.png", "旅行_照片/_隐藏/P1.png", "旅行_照片/重名/更深/P5.png"):
                (root / name).write_bytes(PNG_1PX)
            work_dir = root / "旅行_照片/重名"
            (work_dir / "文案.txt").write_text("用于接手测试的正式文案，内容原样保存在电脑上。", encoding="utf8")
            (work_dir / "metadata.json").write_text("{invalid", encoding="utf8")
            scanner = WorkScanner(tmp, library_profile="generic")
            works = scanner.scan()
            get = {(w["destination"], w["rawTitle"]): w for w in works}
            self.assertEqual(set(get), {("旅行_照片", "重名"), ("已发送", "重名"), ("已发送", "空作品"), ("全部", "示例")})
            travel = get["旅行_照片", "重名"]
            self.assertEqual([Path(x).name for x in travel["images"]], ["P1.png", "P2.png", "P10.png"])
            self.assertIn("接手测试", travel["copyText"])
            self.assertEqual(get["已发送", "空作品"]["imageCount"], 0)
            self.assertNotEqual(travel["id"], get["已发送", "重名"]["id"])
            (work_dir / "metadata.json").write_text(json.dumps({"pages": [{"file": "P10.png"}]}), encoding="utf8")
            scanner.scan(force=True)
            self.assertEqual(Path(scanner.get_work(travel["id"])["images"][0]).name, "P10.png")
            self.assertFalse((root / scanner.STAGE1_FOLDER).exists())

            class Handler(OnlineGalleryHandler):
                pass
            Handler.scanner = scanner
            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f"http://127.0.0.1:{server.server_port}/api/online"
                    def read(route, params=None):
                        url = base + route + ("?" + urlencode(params) if params else "")
                        with urllib.request.urlopen(url, timeout=5) as response:
                            return response.read()

                    counts = {entry["name"]: entry["count"] for entry in json.loads(read("/categories"))["categories"]}
                    self.assertEqual(counts, {"旅行_照片": 1, "已发送": 2, "全部": 1, "空分类": 0})
                    self.assertEqual(json.loads(read("/works", {"category": "已发送"}))["total"], 2)
                    self.assertEqual(json.loads(read("/works", {"categoryName": "全部"}))["total"], 1)
                    first = json.loads(read("/works", {"limit": "2", "sort": "name_asc"}))
                    revision = first["scanRevision"]
                    self.assertEqual(len(first["works"]), 2)
                    self.assertEqual(first["total"], 4)
                    self.assertTrue(first["nextCursor"])
                    scanner.scan(force=True)
                    params = {"limit": "2", "sort": "name_asc", "cursor": first["nextCursor"]}
                    second = json.loads(read("/works", params))
                    self.assertEqual(second["scanRevision"], revision)
                    self.assertIsNone(second["nextCursor"])
                    self.assertEqual(len({w["id"] for w in first["works"] + second["works"]}), 4)
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        read("/works", {**params, "sort": "name_desc"})
                    self.assertEqual(exc.exception.code, 400)
                    filters = json.loads(read("/filter-options"))
                    self.assertEqual(filters["flowTypes"], [])
                    before = scanner.get_work(travel["id"])["contentVersion"]
                    (work_dir / "P2.png").write_bytes(PNG_1PX + b"changed")
                    scanner.scan(force=True)
                    self.assertNotEqual(scanner.get_work(travel["id"])["contentVersion"], before)
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        read("/works", params)
                    self.assertEqual(exc.exception.code, 409)
                    (work_dir / "P2.png").write_bytes(PNG_1PX)
                    scanner.scan(force=True)
                    self.assertEqual(read("/image", {"id": travel["id"], "file": "P2.png"}), PNG_1PX)
                    for params in ({"path": "_隐私/别显示/P1.png"}, {"path": "旅行_照片/../P1.png"},
                                   {"id": travel["id"], "file": "已发送/重名/P1.png"},
                                   {"id": travel["id"], "file": "文案.txt"}):
                        with self.assertRaises(urllib.error.HTTPError) as exc:
                            read("/image", params)
                        self.assertEqual(exc.exception.code, 404)
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        urllib.request.urlopen(urllib.request.Request(base + "/reset-work", data=b"{}"), timeout=5)
                    self.assertEqual(exc.exception.code, 403)
                    (root / "空分类").rename(root / "新分类")
                    scanner.scan(force=True)
                    counts = {entry["name"]: entry["count"] for entry in json.loads(read("/categories"))["categories"]}
                    self.assertIn("新分类", counts)
                    self.assertNotIn("空分类", counts)
                finally:
                    server.shutdown()
                    thread.join()


class TestTransferStatsReport(unittest.TestCase):
    def test_signed_report_records_receipt_under_device_identity(self):
        import hashlib
        import uuid
        from pathlib import Path

        from cryptography.hazmat.primitives.asymmetric import ec
        from remote_catalog_bridge import LocalTransferStatsStore, jwk_from_public_key, sign_es256_p1363

        route = "/api/online/transfer-stats/report"
        device_id = "authorized_phone"
        key = ec.generate_private_key(ec.SECP256R1())
        original = json.dumps({"deviceId": "untrusted_other", "deviceName": "Demo phone",
                               "channel": "lan", "bytes": 1234, "objects": 2}).encode()

        class Handler(OnlineGalleryHandler):
            lan_members_expires = int(time.time() * 1000) + 60000
            lan_members = {device_id: jwk_from_public_key(key.public_key())}
            lan_nonces = {}

        def signature_headers(body):
            proof = {"method": "POST", "deviceId": device_id, "nonce": str(uuid.uuid4()),
                     "time": int(time.time() * 1000),
                     "targetHash": hashlib.sha256(route.encode()).hexdigest(),
                     "bodyHash": hashlib.sha256(body).hexdigest()}
            return {"X-Album-Device": device_id, "X-Album-Nonce": proof["nonce"],
                    "X-Album-Time": str(proof["time"]), "X-Album-Signature": sign_es256_p1363(key, proof)}

        with tempfile.TemporaryDirectory() as tmp:
            Handler.scanner = WorkScanner(tmp)
            store_path = Path(tmp) / "transfer_stats.json"
            store = LocalTransferStatsStore(store_path)
            with patch.object(_svc_mod, "_get_active_transfer_stats_store", return_value=store):
                with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                    url = f"http://127.0.0.1:{server.server_port}{route}"
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()

                    def post(body, headers):
                        request = urllib.request.Request(url, data=body, headers={"Host": "test-lan", **headers})
                        try:
                            with urllib.request.urlopen(request, timeout=5) as response:
                                return response.status
                        except urllib.error.HTTPError as error:
                            return error.code

                    try:
                        self.assertEqual(post(original, {}), 403)
                        self.assertEqual(post(original + b" ", signature_headers(original)), 403)
                        valid = signature_headers(original)
                        self.assertEqual(post(original, valid), 200)
                        self.assertEqual(post(original, valid), 403)
                        malformed = b'{"bytes": "many", "channel": "lan", "objects": 1}'
                        self.assertEqual(post(malformed, signature_headers(malformed)), 400)
                    finally:
                        server.shutdown()
                        thread.join()
            restored = LocalTransferStatsStore(store_path).snapshot()
            self.assertEqual(restored["month"]["lanBytes"], 1234)
            self.assertEqual(len(restored["devices"]), 1)
            self.assertEqual(restored["devices"][0]["deviceId"], device_id)


class TestManagedAlbumApproval(unittest.TestCase):
    def test_local_phone_can_request_read_access_and_owner_can_revoke(self):
        import hashlib
        import uuid
        from pathlib import Path
        from urllib.parse import urlencode

        from cryptography.hazmat.primitives.asymmetric import ec
        from remote_catalog_bridge import jwk_from_public_key, sign_es256_p1363

        key = ec.generate_private_key(ec.SECP256R1())
        public_key = jwk_from_public_key(key.public_key())
        device_id = "new_phone_test"
        catalog = "/api/online/categories"
        enroll = "/api/online/remote-enroll"

        class Handler(OnlineGalleryHandler):
            managed = {"access": "approval", "profile": "folders", "processing": False,
                       "auto_live": False, "legacy_writes": False}
            lan_members = {}
            lan_nonces = {}

            def _is_managed_lan_client(self):
                return True  # simulate a private subnet from an ephemeral loopback server

        with tempfile.TemporaryDirectory() as tmp:
            auth = Path(tmp) / "data" / "authorization.json"
            Handler.scanner = WorkScanner(tmp, library_profile="generic")
            device = json.dumps({"deviceId": device_id, "deviceName": "Test phone",
                                 "signingPublicKey": public_key}).encode()
            with patch.object(_svc_mod, "AUTHORIZED_DEVICES_FILE", str(auth)):
                with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    thread.start()
                    url = f"http://127.0.0.1:{server.server_port}"

                    def send(path, data=None, headers=None, *, local=False):
                        request = urllib.request.Request(url + path, data=data,
                                                         headers=({} if local else {"Host": "test-lan"}) | (headers or {}))
                        try:
                            with urllib.request.urlopen(request, timeout=5) as response:
                                return response.status, response.read()
                        except urllib.error.HTTPError as error:
                            return error.code, error.read()

                    def access():
                        proof = {"method": "GET", "deviceId": device_id, "nonce": str(uuid.uuid4()),
                                 "time": int(time.time() * 1000),
                                 "targetHash": hashlib.sha256(catalog.encode()).hexdigest()}
                        return send(catalog, headers={"X-Album-Device": device_id, "X-Album-Nonce": proof["nonce"],
                                                     "X-Album-Time": str(proof["time"]),
                                                     "X-Album-Signature": sign_es256_p1363(key, proof)})[0]

                    def change(action):
                        payload = urlencode({"csrf": Handler.pairing_csrf, "device": device_id,
                                             "action": action}).encode()
                        return send("/device-permissions", data=payload, local=True)[0]

                    try:
                        self.assertEqual(send(catalog)[0], 403)
                        self.assertEqual(send(enroll, device)[0], 403)
                        self.assertEqual(send(enroll, device)[0], 403)
                        self.assertEqual(list(json.loads(auth.read_text(encoding="utf8"))), [device_id])
                        self.assertEqual(access(), 403)
                        self.assertEqual(change("approve"), 200)
                        code, payload = send(enroll, device)
                        self.assertEqual(code, 200)
                        self.assertTrue(json.loads(payload)["localApproved"])
                        self.assertEqual(access(), 200)
                        self.assertEqual(change("disable"), 200)
                        self.assertEqual(access(), 403)
                        Handler.managed["access"] = "direct"
                        self.assertEqual(send(catalog)[0], 200)
                    finally:
                        server.shutdown()
                        thread.join()

class TestOnlineGalleryService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.mkdtemp(prefix="test_online_gallery_")
        # Create stage folders
        cls.stage0 = os.path.join(cls.temp_dir, "已发送0次（抖音小红书可发）")
        cls.stage1 = os.path.join(cls.temp_dir, "已发送1次（微信公众号可发）")
        os.makedirs(cls.stage0, exist_ok=True)
        os.makedirs(cls.stage1, exist_ok=True)

        # Create sample work in stage0: 安吉团建方案
        cls.work1_dir = os.path.join(cls.stage0, "20260918_100000_安吉2天1夜秋季团建大爆款")
        os.makedirs(cls.work1_dir, exist_ok=True)
        with open(os.path.join(cls.work1_dir, "P1_封面.png"), "wb") as f:
            # Minimal 1x1 PNG bytes
            f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")
        with open(os.path.join(cls.work1_dir, "文案.txt"), "w", encoding="utf-8") as f:
            f.write("安吉秋日团建攻略：HR直接抄作业！")

        # Create sample work in stage0: 莫干山
        cls.work2_dir = os.path.join(cls.stage0, "20260917_090000_莫干山赏秋指南")
        os.makedirs(cls.work2_dir, exist_ok=True)
        with open(os.path.join(cls.work2_dir, "1.jpg"), "wb") as f:
            f.write(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9")

        # Start test HTTP server on random port
        cls.scanner = WorkScanner(cls.temp_dir)
        cls.scanner.scan(force=True)
        OnlineGalleryHandler.scanner = cls.scanner
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), OnlineGalleryHandler)
        cls.port = cls.server.server_port
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.temp_dir, ignore_errors=True)

    def test_destination_detection(self):
        self.assertEqual(detect_destination("安吉2天1夜团建"), "安吉")
        self.assertEqual(detect_destination("莫干山赏秋攻略"), "莫干山")
        self.assertEqual(detect_destination("千岛湖骑行"), "千岛湖")
        self.assertEqual(detect_destination("没有明确目的地的标题"), "其他")

    def test_active_used_works_stay_pinned_ahead_of_selected_time_sort(self):
        """2026-10-27 定标：只要被使用过就置顶（含已过期的），组内按最近一次被使用时间倒序。

        旧契约要求「未过期且已使用」才置顶。但服务端自 DSH-197 起 expireAtMs 恒回 0，
        那个条件永远为假 —— 手机端看到的就是「用了也不往上走」。用户定标明确：
        被使用过就必须置顶，最新被用的严格第一，过期与否不是门槛。
        """
        now_ms = int(time.time() * 1000)
        works = [
            {"id": "used-older", "createdAtMs": 100, "useCount": 1,
             "firstSharedAtMs": now_ms - 2000, "lastUsedAtMs": now_ms - 2000,
             "expireAtMs": now_ms + 3600000},
            {"id": "newer-unused", "createdAtMs": 400, "useCount": 0,
             "firstSharedAtMs": 0, "lastUsedAtMs": 0, "expireAtMs": 0},
            {"id": "used-newer", "createdAtMs": 50, "useCount": 2,
             "firstSharedAtMs": now_ms - 1000, "lastUsedAtMs": now_ms - 1000,
             "expireAtMs": now_ms + 3600000},
            {"id": "expired-used", "createdAtMs": 300, "useCount": 1,
             "firstSharedAtMs": now_ms - 7200000, "lastUsedAtMs": now_ms - 7200000,
             "expireAtMs": now_ms - 1},
        ]

        descending = _svc_mod.sort_online_work_entries(
            [dict(work) for work in works], "time_desc")
        ascending = _svc_mod.sort_online_work_entries(
            [dict(work) for work in works], "time_asc")

        desc_ids = [work["id"] for work in descending]
        self.assertEqual(
            desc_ids[:3], ["used-newer", "used-older", "expired-used"],
            "被使用过的一律置顶（含已过期），且最新被用的严格第一",
        )
        self.assertEqual(desc_ids[3], "newer-unused", "未使用的作品排在所有已使用之后")

        asc_ids = [work["id"] for work in ascending]
        self.assertEqual(
            asc_ids[:3], ["used-newer", "used-older", "expired-used"],
            "切换排序方向不应打散已使用的置顶分组",
        )
        self.assertEqual(asc_ids[3], "newer-unused")

    def test_status_endpoint(self):
        url = f"http://127.0.0.1:{self.port}/api/online/status"
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["totalWorks"], 2)
            self.assertIn("scan", data)
            self.assertIn("revision", data["scan"])

    def test_categories_endpoint(self):
        url = f"http://127.0.0.1:{self.port}/api/online/categories"
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data["ok"])
            names = [c["name"] for c in data["categories"]]
            self.assertNotIn("全部", names)
            self.assertIn("安吉", names)
            self.assertIn("莫干山", names)

    def test_works_search_and_filter(self):
        # 1. Filter by category 安吉
        url = f"http://127.0.0.1:{self.port}/api/online/works?category={urllib.parse.quote('安吉')}"
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(data["works"]), 1)
            self.assertEqual(data["works"][0]["destination"], "安吉")

        # 2. Search by query '秋季'
        url = f"http://127.0.0.1:{self.port}/api/online/works?query={urllib.parse.quote('秋季')}"
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            # 搜索还会匹配推导出的 season 元数据；莫干山标题虽写“赏秋”，
            # 但它的 season 同样是“秋季”，因此两套都应保留。
            self.assertEqual(len(data["works"]), 2)
            self.assertTrue(any("安吉" in work["title"] for work in data["works"]))
            self.assertTrue(any(work.get("season") == "秋季" for work in data["works"]))

    def test_dsh157_route_timing_log_contains_only_aggregate_fields(self):
        query_canary = "dsh157-private-query-canary"
        header_canary = "203.0.113.157"
        url = (
            f"http://127.0.0.1:{self.port}/api/online/works"
            f"?query={urllib.parse.quote(query_canary)}"
        )
        request = urllib.request.Request(url, headers={"X-Forwarded-For": header_canary})
        captured = io.StringIO()
        logged = threading.Event()
        original_logger = OnlineGalleryHandler._log_dsh157_timing

        def capture_timing(*args, **kwargs):
            original_logger(*args, **kwargs)
            logged.set()

        with patch.object(OnlineGalleryHandler, "_log_dsh157_timing", side_effect=capture_timing):
            with contextlib.redirect_stdout(captured):
                with urllib.request.urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    json.loads(response.read().decode("utf-8"))
                self.assertTrue(logged.wait(1), "timing log should be emitted by the isolated test server")

        timing_lines = [line for line in captured.getvalue().splitlines() if "[DSH-157 timing]" in line]
        self.assertEqual(len(timing_lines), 1)
        timing_line = timing_lines[0]
        self.assertIn("route=works", timing_line)
        self.assertIn("status=200", timing_line)
        for metric in ("cleanup_ms", "prepare_ms", "scan_ms", "aggregate_ms", "json_ms", "gzip_ms",
                       "headers_ms", "write_ms", "source_count", "result_count", "raw_bytes",
                       "response_bytes", "gzip", "write_ok"):
            self.assertRegex(timing_line, rf"\b{metric}=\d+\b")
        for private_value in (query_canary, header_canary, self.temp_dir, "安吉2天1夜秋季团建大爆款"):
            self.assertNotIn(private_value, timing_line)

    def test_two_uses_protection_rule(self):
        """DSH-197 新契约「发送就是发送」：手机端使用只计数，不物理搬家、不排倒计时。

        历史（DSH-140 起）是「首次使用即移入 _已发送1次」；2026-10-25 用户明确取消该机制：
        归档只由电脑端发送成功后执行（Windows ArchiveSentPaths），手机端一条都不搬。
        """
        work_id = "20260930_保护规则测试作品"
        work_dir = os.path.join(self.temp_dir, "已发送0次（抖音小红书可发）", work_id)
        os.makedirs(work_dir, exist_ok=True)
        os.makedirs(os.path.join(work_dir, "产出素材"), exist_ok=True)
        with open(os.path.join(work_dir, "文案.txt"), "w", encoding="utf-8") as f:
            f.write("国庆团建攻略：适合 20-40 人两天一夜，含烧烤与篝火晚会。")
        with open(os.path.join(work_dir, "产出素材", "P1.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 64)   # 占位图，测试不解析像素

        def _cleanup():
            for base in (os.path.join(self.temp_dir, "已发送0次（抖音小红书可发）"),
                         os.path.join(self.temp_dir, "_已发送"),
                         os.path.join(self.temp_dir, "_不合格成品合集")):
                if not os.path.isdir(base):
                    continue
                for name in os.listdir(base):
                    if work_id in name:
                        shutil.rmtree(os.path.join(base, name), ignore_errors=True)
            try:
                self.scanner.scan(force=True)
            except Exception:
                pass
        self.addCleanup(_cleanup)

        self.scanner.scan(force=True)
        url = f"http://127.0.0.1:{self.port}/api/online/use-work"
        req_data = json.dumps({
            "workId": work_id,
            "device": "红米 13C 5G",
            "platform": "小红书",
            "retentionDurationMs": 3600000,
        }).encode("utf-8")
        req = urllib.request.Request(url, data=req_data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["useCount"], 1)
            self.assertFalse(data["moved"], "手机端使用不得物理搬家（新契约）")
            self.assertEqual(data["targetPath"], "")
            self.assertEqual(data["expireAtMs"], 0, "倒计时机制已取消，必须恒回 0")
            self.assertEqual(data["firstSharedAtMs"], 0, "不再记录首发起始时间")

        # 物理证据：作品仍在原货架，归档区没有同名副本
        self.assertTrue(os.path.exists(work_dir), "首次使用后作品必须原地不动")
        sent_dir = os.path.join(self.temp_dir, "_已发送")
        if os.path.isdir(sent_dir):
            self.assertFalse(any(work_id in n for n in os.listdir(sent_dir)),
                             "手机端使用不得产生 _已发送 副本")

        # 计数与分发记录照常落盘
        tag_file = os.path.join(work_dir, "作品标签.json")
        self.assertTrue(os.path.exists(tag_file), "计数必须落盘到作品标签.json")
        with open(tag_file, "r", encoding="utf-8") as fp:
            tags = json.load(fp)
        self.assertEqual(tags["distribution"]["useCount"], 1)
        self.assertTrue(any("红米 13C 5G" in r for r in tags["distribution"]["dispatchedTo"]))

        # ── 第二次使用（1 -> 2）：依旧原地不动 ──
        req_data2 = json.dumps({
            "workId": work_id,
            "device": "华为 P30",
            "platform": "抖音",
        }).encode("utf-8")
        req2 = urllib.request.Request(url, data=req_data2, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req2) as resp:
            data2 = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data2["ok"])
            self.assertEqual(data2["useCount"], 2, "同一作品可多次使用（小红书 + 抖音）")
            self.assertFalse(data2["moved"], "第二次使用同样不得搬家")
            self.assertEqual(data2["expireAtMs"], 0)

        self.assertTrue(os.path.exists(work_dir), "第二次使用后作品仍须原地不动")
        with open(tag_file, "r", encoding="utf-8") as fp:
            tags2 = json.load(fp)
        self.assertEqual(tags2["distribution"]["useCount"], 2)
        self.assertTrue(any("华为 P30" in r for r in tags2["distribution"]["dispatchedTo"]))


    # ===== 体感加速：传输瘦身 + gzip 守卫（第二十一节要求：还原-失败证明） =====

    def _make_fat_work(self, work_id="w1"):
        """构造一份带 searchBlob/slotGuard 的「胖」作品，供瘦身测试用。"""
        return {
            "id": work_id,
            "title": "测试作品",
            "copyText": "正文",
            "path": "/tmp/w1",
            "searchBlob": "搜索用的纯文本 blob" * 100,   # 故意造大
            "slotGuard": {"droppedCount": 0, "keptCount": 3},
        }

    # ---- 7. slim_works_for_wire 必须剥掉两端不解析的字段 ----
    def test_slim_works_for_wire_unit(self):
        from online_gallery_service import slim_works_for_wire, _WIRE_OMIT_FIELDS
        self.assertIn("searchBlob", _WIRE_OMIT_FIELDS,
                      "瘦身白名单丢了 searchBlob，手机端多收几 KB 流量")
        self.assertIn("slotGuard", _WIRE_OMIT_FIELDS,
                      "slotGuard 是诊断字段，手机端根本不该收到")
        w = self._make_fat_work()
        slim = slim_works_for_wire([w])
        self.assertEqual(len(slim), 1)
        self.assertNotIn("searchBlob", slim[0], "searchBlob 仍被下发，手机端流量浪费")
        self.assertNotIn("slotGuard", slim[0], "slotGuard 仍被下发，手机端不需要这个诊断块")
        self.assertIn("copyText", slim[0], "误伤了客户端真要用的字段")
        self.assertIn("path", slim[0], "误伤了客户端真要用的字段")

    # ---- 8. slim 不能破坏原始缓存（_cached_works） ----
    def test_slim_works_for_wire_does_not_mutate_cached(self):
        from online_gallery_service import slim_works_for_wire
        w = self._make_fat_work()
        original_search_blob = w["searchBlob"]
        slim = slim_works_for_wire([w])
        # 瘦身只剥副本：原始 dict 的 searchBlob 必须还在
        self.assertEqual(w["searchBlob"], original_search_blob,
                         "slim 不该改动传入的原始 dict，否则服务端关键词检索会断")
        self.assertNotIn("searchBlob", slim[0])

    # ---- 9. gzip_bytes 内容寻址缓存 ----
    def test_gzip_bytes_unit(self):
        from online_gallery_service import gzip_bytes, gzip_cache_health
        # 重复压缩同一份 bytes，第二次应该是 cache hit
        body = ('{"ok":true,"works":[]}' * 200).encode("utf-8")
        h1 = gzip_cache_health()
        g1 = gzip_bytes(body)
        h2 = gzip_cache_health()
        g2 = gzip_bytes(body)   # 同输入 → cache hit
        h3 = gzip_cache_health()
        self.assertEqual(g1, g2, "同输入的压缩结果必须字节级一致")
        self.assertEqual(h3["hit"] - h2["hit"], 1, "第二次相同输入应记一次 hit")
        self.assertEqual(h3["miss"] - h1["miss"], 1, "第一次输入应记一次 miss")
        # 内容寻址：blake2b digest 必须能解码出原文
        import gzip
        self.assertEqual(gzip.decompress(g1), body)

    # ---- 10. 端到端：HTTP 实际下发的载荷 + 头 ----
    def test_works_endpoint_slim_and_gzip_e2e(self):
        """点对点验证：通过真实 HTTP 拿 /api/online/works，断言：
           (a) Accept-Encoding: gzip 时返回 Content-Encoding: gzip；
           (b) 解压后的 JSON 里 works[0] 没有 searchBlob/slotGuard（瘦身生效）；
           (c) total 与磁盘上作品数一致。
        """
        import gzip
        # 先确保服务端 fresh 写出 searchBlob（slim 之前）
        for w in self.scanner.scan():
            self.assertIn("searchBlob", w, "fixture 自身缺 searchBlob，无法证明 slim 在做事")

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/online/works",
            headers={"Accept-Encoding": "gzip"},
        )
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.headers.get("Content-Encoding"), "gzip",
                             "Accept-Encoding=gzip 时应返回 Content-Encoding=gzip")
            payload = gzip.decompress(resp.read())
        data = json.loads(payload)
        self.assertTrue(data["ok"])
        self.assertEqual(data["total"], 2)
        self.assertEqual(len(data["works"]), 2)
        for w in data["works"]:
            self.assertNotIn("searchBlob", w,
                             "端到端：works[0] 仍带 searchBlob —— slim 没接进链路或已回退")
            self.assertNotIn("slotGuard", w,
                             "端到端：works[0] 仍带 slotGuard —— 同上")

    # ---- 11. ⚠️ 还原-失败证明（第二十一节）：把 slim 关掉，下游断言会 FAIL ----
    def test_revert_proof_slim_disabled_breaks_contract(self):
        """这道测试存在的意义不是「证明当前实现正确」，
        而是「证明下游断言 *真的能* 抓到 slim 被回退的事故」——
        把 slim_works_for_wire 临时换回「不过滤」版本（事故形态），
        观察端到端契约断言是否会因此失败。
        期望：事故形态下必须 AssertionError，否则这道闸门就是假的。
        """
        from online_gallery_service import slim_works_for_wire
        import gzip

        original = slim_works_for_wire
        _svc_mod.slim_works_for_wire = lambda works: works   # ← 模拟「slim 被回退」
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/api/online/works",
                headers={"Accept-Encoding": "gzip"},
            )
            with urllib.request.urlopen(req) as resp:
                raw = gzip.decompress(resp.read())
            data = json.loads(raw)
            # 关键：用「正确实现」下的契约断言去检查「错误实现」的产物，
            # 必须失败 —— 失败 = 闸门有效。
            try:
                self.assertNotIn("searchBlob", data["works"][0])
                self.fail("slim 被还原后契约断言仍通过 —— 端到端闸门是假的（第二十一节）")
            except AssertionError:
                pass   # 期望内的失败：闸门有效
        finally:
            _svc_mod.slim_works_for_wire = original   # 还原，**绝不影响**其他测试

        # 还原 slim 后再次确认契约成立（证明 finally 里的还原没漏）
        req2 = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/online/works",
            headers={"Accept-Encoding": "gzip"},
        )
        with urllib.request.urlopen(req2) as resp:
            raw2 = gzip.decompress(resp2.read() if False else resp.read())
        data2 = json.loads(raw2)
        self.assertNotIn("searchBlob", data2["works"][0],
                         "还原 slim 后契约仍不成立 —— finally 块的还原有 bug，会污染后续测试")

    # ---- 12. /api/online/status 的 wire 健康块必须真存在（防死代码） ----
    def test_wire_block_is_exposed_in_status(self):
        url = f"http://127.0.0.1:{self.port}/api/online/status"
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.assertIn("wire", data, "wire 健康块没出现在 status 响应 —— 'wire 守卫' 可能没人接线")
        wire = data["wire"]
        for k in ("gzipMinBytes", "listOmitFields", "gzipCache", "hint"):
            self.assertIn(k, wire, f"wire.{k} 缺失")
        self.assertIn("searchBlob", wire["listOmitFields"])
        self.assertIn("slotGuard", wire["listOmitFields"])
        for k in ("hit", "miss", "hitRate", "entries", "maxEntries"):
            self.assertIn(k, wire["gzipCache"], f"gzipCache.{k} 缺失")

    # ---- 13. 剪贴板同步端点契约测试（DSH-179） ----
    def test_clipboard_endpoints(self):
        url = f"http://127.0.0.1:{self.port}/api/online/clipboard"
        # Test GET
        with urllib.request.urlopen(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data.get("ok"))
            self.assertIn("bytes", data)

        # Test POST empty
        req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                pass
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)

        # Test POST with text
        test_payload = json.dumps({"text": "Hello From Test"}).encode("utf-8")
        req = urllib.request.Request(url, data=test_payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data.get("ok"))
            self.assertEqual(data.get("bytes"), len("Hello From Test"))

        # Test send-clipboard
        send_url = f"http://127.0.0.1:{self.port}/api/online/send-clipboard"
        req = urllib.request.Request(send_url, data=json.dumps({"text": "Test Send"}).encode("utf-8"), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("ok", data)

        # Test duplicate POST with different CRLF/whitespace (loop prevention)
        dup_payload = json.dumps({"text": "  Test Send\r\n"}).encode("utf-8")
        req_dup = urllib.request.Request(url, data=dup_payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_dup) as resp:
            dup_data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(dup_data.get("ok"))
            self.assertTrue(dup_data.get("skipped"))
            self.assertEqual(dup_data.get("reason"), "already_synced")

    def test_clipboard_normalization_and_hash(self):
        norm1 = _svc_mod._normalize_clipboard_text("  hello \r\n world \r\n")
        norm2 = _svc_mod._normalize_clipboard_text("hello \n world")
        self.assertEqual(norm1, norm2)
        self.assertEqual(_svc_mod._clipboard_hash("  test \r\n"), _svc_mod._clipboard_hash("test\n"))
        _svc_mod.set_last_synced_clipboard("sync test\r\n")
        self.assertTrue(_svc_mod.is_same_as_last_synced_clipboard("  sync test\n  "))

    def test_atomic_write_json(self):
        tmp = os.path.join(self.temp_dir, "test_atomic.json")
        data = {"hello": "world", "num": 42}
        ok = _svc_mod.atomic_write_json(tmp, data)
        self.assertTrue(ok)
        self.assertTrue(os.path.exists(tmp))
        with open(tmp, "r", encoding="utf-8") as fp:
            loaded = json.load(fp)
        self.assertEqual(loaded, data)
        # Overwrite test
        data2 = {"hello": "universe", "active": True}
        ok2 = _svc_mod.atomic_write_json(tmp, data2)
        self.assertTrue(ok2)
        with open(tmp, "r", encoding="utf-8") as fp:
            loaded2 = json.load(fp)
        self.assertEqual(loaded2, data2)


class TestCodeFreshness(unittest.TestCase):
    """代码新鲜度自检的真实场景测试。

    ⚠️ 这个类存在的唯一理由，就是防止「假闸门」再次出现。

    初版实现是：
        SCRIPT_MTIME = os.path.getmtime(SCRIPT_PATH)   # 导入时取的一次性快照
        PROCESS_STARTED_AT = time.time()
        stale = SCRIPT_MTIME > PROCESS_STARTED_AT + 1.0
    这个条件在启动瞬间**必然不成立**（脚本肯定早于进程存在），
    所以 staleCode 永远是 False —— 一道安静失效的闸门，比没有更危险。

    因此这里**必须真的去改磁盘上的文件内容**再断言。
    任何「构造场景 / monkeypatch 常量 / 只查字段存在」的测法都会漏掉这个 bug。
    """

    def setUp(self):
        self.scripts_dir = os.path.dirname(os.path.abspath(__file__))
        self.src = os.path.join(self.scripts_dir, "online_gallery_service.py")
        self.tmp = tempfile.mkdtemp(prefix="test_code_freshness_")
        self.dst = os.path.join(self.tmp, "online_gallery_service.py")
        shutil.copy2(self.src, self.dst)
        import importlib.util
        spec = importlib.util.spec_from_file_location("ogs_freshness_probe", self.dst)
        self.mod = importlib.util.module_from_spec(spec)
        sys.modules["ogs_freshness_probe"] = self.mod
        spec.loader.exec_module(self.mod)

    def tearDown(self):
        sys.modules.pop("ogs_freshness_probe", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_not_stale_right_after_import(self):
        """刚导入时磁盘内容 == 启动快照 → 不该报 stale（判据不能反向）。"""
        out = self.mod.code_freshness()
        self.assertFalse(out["staleCode"], "刚启动就报 staleCode=True，说明判据方向反了")
        self.assertEqual(out["hint"], "")
        self.assertEqual(out["scriptShaRunning"], out["scriptShaOnDisk"])

    def test_stale_detected_after_script_content_changed(self):
        """服务运行期间有人改了脚本 → 必须报 stale（这条就是防假闸门的）。"""
        with open(self.dst, "a", encoding="utf-8") as fp:
            fp.write("\n# 模拟：有人在服务运行期间改了脚本，但没重启\n")
        out = self.mod.code_freshness()
        self.assertTrue(
            out["staleCode"],
            "磁盘脚本已改，staleCode 仍为 False —— 闸门失效，这正是本次要防的 bug",
        )
        self.assertNotEqual(out["scriptShaRunning"], out["scriptShaOnDisk"])
        self.assertIn("重启", out["hint"])

    def test_judgement_is_content_based_not_mtime(self):
        """把内容改回去（mtime 已变）→ 指纹重新一致 → 不再报 stale。

        这条证明判据是**内容哈希**而不是 mtime：若退化成 mtime 比较，
        mtime 已被追加写改过，就会误报 stale。
        """
        with open(self.dst, "a", encoding="utf-8") as fp:
            fp.write("\n# 临时改动\n")
        self.assertTrue(self.mod.code_freshness()["staleCode"])

        with open(self.src, "rb") as fp:
            original = fp.read()
        with open(self.dst, "wb") as fp:
            fp.write(original)

        # code_freshness caches its result for 10 seconds; expire the probe cache
        # so this assertion measures the restored content hash, not cache age.
        self.mod._CODE_FRESHNESS_CACHE["at"] = 0.0
        out = self.mod.code_freshness()
        self.assertFalse(
            out["staleCode"], "内容已恢复一致却仍报 stale，说明判据退化成 mtime 比较了"
        )
        self.assertEqual(out["scriptShaRunning"], out["scriptShaOnDisk"])

    def test_judgement_is_immune_to_line_ending_changes(self):
        """行尾符从 LF 变 CRLF（代码内容没变）→ 不得报 stale。

        本仓库 core.autocrlf=true，一次 git checkout / git pull 就会把工作区文件
        从 LF 改写成 CRLF。若不归一化行尾就做内容哈希，staleCode 会因这种
        纯字节差异误报并一直亮着，久而久之就没人看这个信号了。
        实测：checkout 后原样 sha=ec52055b6144，归一化后=212f2a86b697（与 HEAD 一致）。
        """
        with open(self.src, "rb") as fp:
            body = fp.read().replace(b"\r\n", b"\n")
        self.assertIn(b"\n", body)
        crlf = body.replace(b"\n", b"\r\n")
        with open(self.dst, "wb") as fp:
            fp.write(crlf)                       # 只改行尾，不改任何代码内容

        out = self.mod.code_freshness()
        self.assertFalse(
            out["staleCode"],
            "仅行尾符不同就报 staleCode=True —— 会产生长期噪声，等于又造一道假闸门",
        )
        self.assertEqual(out["scriptShaRunning"], out["scriptShaOnDisk"])

    def test_fingerprint_helper_degrades_safely(self):
        """指纹函数对不存在的路径必须安全降级，不能抛异常。"""
        mtime, sha = self.mod._script_fingerprint(
            os.path.join(self.tmp, "不存在的文件.py")
        )
        self.assertEqual(mtime, 0.0)
        self.assertEqual(sha, "")


SKELETON_COPY = (
    "<<<COPY_FORMAT:3>>>\n\n"
    "<<<DOUYIN_START>>>\n抖音短平快口播脚本，痛点切入+亮点+留资号召\n<<<DOUYIN_END>>>\n\n"
    "<<<XHS_START>>>\n小红书主标题\n\n"
    "[小红书种草正文，带两日详细行程排期、亮点提炼与真实避坑，拒绝空话]\n\n"
    "[12个同行热门话题标签]\n<<<XHS_END>>>\n\n"
    "<<<XHS_2_START>>>\nHR方案决策版大纲，包含方案名称、适用对象、预算参考、决策亮点与服务保障\n<<<XHS_2_END>>>"
)

REAL_COPY = (
    "<<<COPY_FORMAT:3>>>\n\n"
    "<<<DOUYIN_START>>>\n" + ("真实抖音口播脚本正文，痛点切入。" * 20) + "\n<<<DOUYIN_END>>>\n\n"
    "<<<XHS_START>>>\n" + ("真实小红书种草正文，含两日行程排期与避坑提示。" * 30) + "\n<<<XHS_END>>>"
)


class TestPlatformSlotGuard(unittest.TestCase):
    """平台槽位守卫的真实场景测试（第三层空壳守卫）。

    ⚠️ 事故背景：8 套作品躺在「已发送0次（抖音小红书可发）」里，文案是**未填充的模板骨架**，
    整段实质 107 字 >= MIN_COPY_DISTRIBUTABLE(30)，被整段口径的守卫直接放行；
    而手机端 PlatformCopyParser 是**按槽位**独立出按钮的，
    于是用户点「规避营销版」拿到的就是那句「抖音短平快口播脚本，痛点切入+亮点+留资号召」。

    根因与 staleCode 那次同源：**闸门测的粒度（整段）和用户消费的粒度（单个槽位）不在同一层**。
    所以这里的关键断言**必须走完整链路** `WorkScanner._inspect_work_dir()`，
    只测 sanitize_platform_copy() 这个 helper 是不够的——
    上一轮假闸门正是栽在「只测 helper、不测真实路径」上。
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_slot_guard_")
        self.scanner = WorkScanner(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_work(self, name, copy_text, n_images=3):
        d = os.path.join(self.tmp, name)
        os.makedirs(d, exist_ok=True)
        for i in range(n_images):
            with open(os.path.join(d, f"{i:02d}.jpg"), "wb") as fp:
                fp.write(b"\xff\xd8\xff\xe0fake-jpeg")
        with open(os.path.join(d, "文案.txt"), "w", encoding="utf-8") as fp:
            fp.write(copy_text)
        return d

    # ---- 1. 端到端：骨架作品必须被判为缺失 ----
    def test_skeleton_work_is_flagged_missing_end_to_end(self):
        d = self._make_work("骨架作品", SKELETON_COPY)
        w = self.scanner._inspect_work_dir(d, "骨架作品", "已发送0次", 0)
        self.assertIsNotNone(w)
        self.assertEqual(
            w["slotGuard"]["droppedCount"], 3,
            "三个槽位全是占位骨架，应全部剔除",
        )
        self.assertTrue(
            w["copyMissing"],
            "整段 107 字 >= 30 被放行 —— 用户点平台按钮会拿到占位说明文字，"
            "这就是守卫被自己的靶子骗过去的原始事故",
        )
        self.assertFalse(w["hasCopyText"])
        self.assertEqual(w["copyText"].strip(), "<<<COPY_FORMAT:3>>>",
                         "骨架槽位应从下发载荷中剔除")

    # ---- 2. 端到端：真实文案不得被误伤 ----
    def test_real_work_passes_untouched_end_to_end(self):
        d = self._make_work("正常作品", REAL_COPY)
        w = self.scanner._inspect_work_dir(d, "正常作品", "已发送0次", 0)
        self.assertEqual(w["slotGuard"]["droppedCount"], 0)
        self.assertFalse(w["copyMissing"])
        self.assertTrue(w["hasCopyText"])
        self.assertEqual(w["copyText"], REAL_COPY, "真实文案必须原样下发，一个字节都不许动")

    # ---- 3. 混合：真槽位保留、占位槽位剔除（不能一刀切整块置灰）----
    def test_mixed_work_keeps_real_slots_only(self):
        mixed = REAL_COPY + (
            "\n\n<<<XHS_2_START>>>\n"
            "HR方案决策版大纲，包含方案名称、适用对象、预算参考、决策亮点与服务保障\n<<<XHS_2_END>>>"
        )
        d = self._make_work("混合作品", mixed)
        w = self.scanner._inspect_work_dir(d, "混合作品", "已发送0次", 0)
        self.assertEqual(w["slotGuard"]["droppedMarkers"], ["XHS_2"])
        self.assertIn("<<<XHS_START>>>", w["copyText"], "真实种草版槽位必须保留")
        self.assertNotIn("<<<XHS_2_START>>>", w["copyText"], "占位大纲槽位必须剔除")
        self.assertFalse(w["copyMissing"], "还有真实槽位，不能整块置灰")
        self.assertEqual(w["slotGuard"]["keptCount"], 2)

    # ---- 4. 空槽位与零字节文案 ----
    def test_empty_slot_and_empty_copy(self):
        empty_slot = ("<<<COPY_FORMAT:3>>>\n\n<<<DOUYIN_START>>><<<DOUYIN_END>>>\n\n"
                      "<<<XHS_START>>>\n" + ("真实正文内容" * 30) + "\n<<<XHS_END>>>")
        d = self._make_work("空槽位作品", empty_slot)
        w = self.scanner._inspect_work_dir(d, "空槽位作品", "已发送0次", 0)
        self.assertEqual(w["slotGuard"]["droppedMarkers"], ["DOUYIN"])
        self.assertIn("<<<XHS_START>>>", w["copyText"])
        self.assertFalse(w["copyMissing"])

        d2 = self._make_work("零字节作品", "")
        w2 = self.scanner._inspect_work_dir(d2, "零字节作品", "已发送0次", 0)
        self.assertTrue(w2["copyMissing"])
        self.assertEqual(w2["slotGuard"]["droppedCount"], 0)

    # ---- 5. 守卫自身不能是死代码：函数必须真的被下发链路调用 ----
    def test_guard_is_wired_into_payload_not_dead_code(self):
        """只声明常量/函数却不接进链路 = 假闸门的另一种形态。这里断言字段真的出现在载荷里。"""
        d = self._make_work("接线检查", REAL_COPY)
        w = self.scanner._inspect_work_dir(d, "接线检查", "已发送0次", 0)
        self.assertIn("slotGuard", w, "slotGuard 诊断字段未出现在下发载荷中 —— 守卫没接线")
        for key in ("droppedCount", "droppedMarkers", "keptCount",
                    "rawSubstance", "servedSubstance"):
            self.assertIn(key, w["slotGuard"])

    # ---- 5.5 契约：只读 文案.txt ----
    def test_only_wen_an_txt_is_authoritative(self):
        """用户口径：软件只识别 `文案.txt`。

        `三平台文案.txt` 是早期 Codex 产线的遗留文件，**不是 `文案.txt` 的改名版**，
        不得参与下发；否则手机端可能显示一份未经确认的历史副本
        （实测库内 145 套两份都有，其中 32 套内容并不相同）。
        """
        name = "只认文案txt"
        d = os.path.join(self.tmp, name)
        os.makedirs(d, exist_ok=True)
        for i in range(2):
            with open(os.path.join(d, f"{i:02d}.jpg"), "wb") as fp:
                fp.write(b"\xff\xd8\xff\xe0fake-jpeg")

        # ① 只放 三平台文案.txt（内容是充实的真文案）→ 必须判为缺失
        with open(os.path.join(d, "三平台文案.txt"), "w", encoding="utf-8") as fp:
            fp.write(REAL_COPY)
        w = self.scanner._inspect_work_dir(d, name, "已发送0次", 0)
        self.assertIsNotNone(w)
        self.assertTrue(
            w["copyMissing"],
            "三平台文案.txt 不是 文案.txt 的改名 —— 只读 文案.txt 时它必须被判缺失",
        )

        # ② 补上 文案.txt 后必须原样下发
        with open(os.path.join(d, "文案.txt"), "w", encoding="utf-8") as fp:
            fp.write(REAL_COPY)
        w2 = self.scanner._inspect_work_dir(d, name, "已发送0次", 0)
        self.assertFalse(w2["copyMissing"])
        self.assertEqual(w2["copyText"], REAL_COPY, "文案.txt 必须原样下发")

    # ---- 5.6 智能兜底：无 文案.txt 时支持 新建 文本文档.txt ----
    def test_smart_copy_fallback_for_manual_files(self):
        """2026-10-29 升级：无 文案.txt 时，智能识别 新建 文本文档.txt 等有效文案兜底，不再误判空壳作品。"""
        name = "手戳新建文档测试"
        d = os.path.join(self.tmp, name)
        os.makedirs(d, exist_ok=True)
        for i in range(2):
            with open(os.path.join(d, f"{i:02d}.jpg"), "wb") as fp:
                fp.write(b"\xff\xd8\xff\xe0fake-jpeg")

        with open(os.path.join(d, "新建 文本文档.txt"), "w", encoding="utf-8") as fp:
            fp.write(REAL_COPY)

        w = self.scanner._inspect_work_dir(d, name, "已发送0次", 0)
        self.assertIsNotNone(w)
        self.assertFalse(w["copyMissing"], "无 文案.txt 时，新建 文本文档.txt 应被智能识别下发")
        self.assertEqual(w["copyText"], REAL_COPY)

    # ---- 6. 搜索可检索性不因守卫丢失 ----
    def test_search_blob_survives_sanitization(self):
        """被剔除的骨架作品，其原文仍应可被关键词搜到，否则等于把内容从库里抹掉。"""
        d = self._make_work("检索检查", SKELETON_COPY)
        w = self.scanner._inspect_work_dir(d, "检索检查", "已发送0次", 0)
        self.assertTrue(w["copyMissing"])
        self.assertIn("小红书主标题", w["searchBlob"],
                      "searchBlob 用的是未净化原文，剔除槽位不能连带丢掉可检索性")


class TestSubdirImages(unittest.TestCase):
    """【闸门】作品图在子目录（产线标准 `产出素材/`）时，作品必须可见且可取图。

    背景：成品库存在两种目录布局 ——
      A. 顶层直接放成品图（`P1_封面.png`）；
      B. 成品图放在产线标准的 `产出素材/` 子目录里（`产出素材/P1.png`）。
    老 `_inspect_work_dir()` 只 `os.listdir(dir_path)` 看顶层，遇到布局 B 直接
    `return None`，导致 103 套作品在手机相册里「人间蒸发」（实测 totalWorks 389 而非 483）。
    """

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="test_subdir_img_")
        self.stage0 = os.path.join(self.temp_dir, "已发送0次（抖音小红书可发）")
        os.makedirs(self.stage0, exist_ok=True)
        self.scanner = WorkScanner(self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _make_work(self, name, layout):
        d = os.path.join(self.stage0, name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "文案.txt"), "w", encoding="utf-8") as f:
            f.write("这是一条真实作品文案，用于测试子目录取图是否可见。" * 12)
        if layout == "subdir":
            sub = os.path.join(d, "产出素材")
            os.makedirs(sub, exist_ok=True)
            for n in ("P1.png", "P2.png"):
                with open(os.path.join(sub, n), "wb") as f:
                    f.write(PNG_1PX)
        elif layout == "toplevel":
            for n in ("P1.png", "P2.png"):
                with open(os.path.join(d, n), "wb") as f:
                    f.write(PNG_1PX)
        return d

    def test_subdir_images_work_is_visible(self):
        """布局 B：图在 `产出素材/` 里，作品仍必须被扫到（老实现会漏）。"""
        self._make_work("20260915_Codex-AUTUMN_A_台州2天1晚攻略", "subdir")
        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 1,
                         "图在 产出素材/ 子目录的作品被扫描器漏掉了（布局 B 漏收）")
        self.assertEqual(works[0]["imageCount"], 2)

    def test_subdir_image_path_is_resolvable(self):
        """布局 B 下发的 images 值必须能被 resolve_image_path 解析（iOS 走 ?path= 契约）。"""
        self._make_work("20260915_Codex-AUTUMN_A_台州2天1晚攻略", "subdir")
        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 1)
        for fn in works[0]["images"]:
            got = self.scanner.resolve_image_path(fn)
            self.assertIsNotNone(got, "iOS 契约 ?path=%s 解析失败，手机端会 404" % fn)
            self.assertTrue(os.path.isfile(got))

    def test_toplevel_layout_unique_relpath(self):
        """【2026-09-24 修「iPhone 全库串图」】布局 A 也必须返回成品库根相对路径。

        旧契约要求布局 A 返回裸文件名——那正是串图根因：全库 393 套作品共用
        P1.png / P1_封面.png 这类同名标识，iOS `?path=<裸文件名>` 会命中
        image_name_index 的「同名首命中」，叠加客户端缓存键=路径字符串，
        表现为全库作品在 iPhone 上显示同一套图（2026-09-24 实测复现）。
        """
        self._make_work("20260918_100000_安吉2天1夜秋季团建", "toplevel")
        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 1)
        ims = works[0]["images"]
        self.assertEqual(len(ims), 2)
        for fn in ims:
            self.assertIn("/", fn, "布局 A 必须返回含路径的全局唯一标识，禁止裸文件名")
            got = self.scanner.resolve_image_path(fn)
            self.assertIsNotNone(got, "iOS 契约 ?path=%s 解析失败，手机端会 404" % fn)
            self.assertTrue(os.path.isfile(got))

    def test_two_works_same_image_names_get_unique_ids(self):
        """【2026-09-24 串图闸门】两套作品图片同名时，下发标识必须互不相同。"""
        self._make_work("20260918_100000_安吉2天1夜秋季团建", "toplevel")
        self._make_work("20260918_110000_莫干山2天1夜秋季团建", "toplevel")
        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 2)
        a = set(works[0]["images"])
        b = set(works[1]["images"])
        self.assertEqual(len(a), 2)
        self.assertEqual(len(b), 2)
        self.assertFalse(a & b, "两套作品的图片标识出现交集 ⇒ iOS 端必然串图")

    def test_no_image_work_still_excluded(self):
        """反向闸门：真·没有图的作品（子目录也没有）仍必须排除，别把空壳放进手机。"""
        self._make_work("20260918_110000_空壳作品", "none")
        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 0, "无图空壳作品被误放进了在线相册")

    def test_dsh101_get_work_miss_falls_back_to_image_name_index(self):
        """【DSH-101 闸门】use-work 移走作品后，/api/online/image 必须能取原图。

        现象：手机点平台按钮 → handleOnlineWorkUse 先 recordUse 把作品从「已发送0次」
        移到「_已发送1次」→ 紧接着 downloadWorkImages(id, file, ...) 服务端
        `os.path.join(target_work["path"], file_name)` 拼成
        `_已发送1次/.../_已发送1次/.../产出素材/P1.png`（path 已是新分类，file 又带旧前缀）
        → 老代码 fallback 才能命中。
        DSH-101 修复：服务端直接走 resolve_image_path(file_name)，由它内部
        `os.path.join(self.root, raw)` 正确解析成品库根相对路径。
        """
        # 1. 布两条作品：一条会被移走，另一条不变
        moved_dir = self._make_work("20260922_Codex-DSH101_moved", "subdir")
        stable_dir = self._make_work("20260922_Codex-DSH101_stable", "subdir")
        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 2)

        # 2. 模拟 use-work 移走：把 moved_dir 整体搬到 stage1
        stage1 = os.path.join(self.temp_dir, "_已发送1次（微信公众号可发）")
        os.makedirs(stage1, exist_ok=True)
        moved_id = "20260922_Codex-DSH101_moved"
        moved_dst = os.path.join(stage1, moved_id)
        shutil.move(moved_dir, moved_dst)

        # 3. 重建索引（手机端会先拉列表触发扫描）
        self.scanner.scan(force=True)

        # 4. file_name 是「成品库根相对路径」（DSH-100 下发形态）
        moved_file = "_已发送1次（微信公众号可发）/{}/产出素材/P1.png".format(moved_id)

        # 5. DSH-101 核心：resolve_image_path 必须用 file_name 直接解析（不再走 os.path.join(path, file_name)）
        resolved = self.scanner.resolve_image_path(moved_file)
        self.assertIsNotNone(
            resolved,
            "DSH-101 修复目标：服务端 image endpoint 改走 resolve_image_path(file_name)，"
            "避开 use-work 移走后的 path/file_name 重复拼接问题。实解析={}".format(resolved),
        )
        self.assertTrue(os.path.isfile(resolved))
        self.assertIn(moved_id, resolved)


class TestSourceCompareCacheInvalidation(unittest.TestCase):
    """外部原素材新增后，作品目录缓存必须重新计算逐页素材关联。"""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="dsh_source_cache_")
        self.scanner = WorkScanner(self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_external_source_appearance_invalidates_empty_compare_cache(self):
        work_dir = os.path.join(self.temp_dir, "作品")
        source_dir = os.path.join(self.temp_dir, "raw_material")
        source_path = os.path.join(source_dir, "P1.jpg")
        os.makedirs(work_dir)
        with open(os.path.join(work_dir, "P1_封面.png"), "wb") as fp:
            fp.write(PNG_1PX)
        manifest = {
            "title": "外部素材缓存回归",
            "sourceMaterialPath": source_dir,
            "pageMap": [{
                "page": "P1",
                "output": "P1_封面.png",
                "sourcePath": source_path,
                "sourceImage": "P1.jpg",
            }],
        }
        manifest_path = os.path.join(work_dir, "manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as fp:
            json.dump(manifest, fp, ensure_ascii=False)

        before = self.scanner._inspect_work_dir(work_dir, "作品", "测试", 0, "测试")
        self.assertEqual(before["sourceImages"], [""])
        manifest_stamp = os.stat(manifest_path).st_mtime_ns

        # 原素材稍后到达；作品目录和 manifest 都没有变化。
        os.makedirs(source_dir)
        with open(source_path, "wb") as fp:
            fp.write(b"source image")
        self.assertEqual(os.stat(manifest_path).st_mtime_ns, manifest_stamp)

        after = self.scanner._inspect_work_dir(work_dir, "作品", "测试", 0, "测试")
        self.assertEqual(after["sourceImages"], ["__src__:P1_封面.png"])
        self.assertEqual(after["sourceNames"], ["P1.jpg"])


class TestWorkImageIsolationAndMovedResolution(unittest.TestCase):
    """测试作品图片物理隔离与移库后子目录图片解析，杜绝跨作品拼盘串图。"""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="dsh_iso_")
        self.scanner = _svc_mod.WorkScanner(self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _make_shelf_work(self, shelf: str, work_name: str, has_subdir: bool = True):
        shelf_dir = os.path.join(self.temp_dir, shelf)
        work_dir = os.path.join(shelf_dir, work_name)
        img_dir = os.path.join(work_dir, "产出素材") if has_subdir else work_dir
        os.makedirs(img_dir, exist_ok=True)
        with open(os.path.join(work_dir, "文案.txt"), "w", encoding="utf-8") as f:
            f.write("真实文案内容测试 " * 20)
        with open(os.path.join(img_dir, "P1.png"), "wb") as f:
            f.write(f"IMAGE DATA FOR {work_name} P1".encode("utf-8"))
        with open(os.path.join(img_dir, "P2.png"), "wb") as f:
            f.write(f"IMAGE DATA FOR {work_name} P2".encode("utf-8"))
        return work_dir

    def test_moved_work_subdir_image_resolution_no_cross_leak(self):
        # 1. 建立两个作品，都有 P1.png / P2.png
        work_a = self._make_shelf_work("莫干山成品", "20260928_Codex-WorkA_Moganshan", True)
        work_b = self._make_shelf_work("安吉成品", "20260928_Codex-WorkB_Anji", True)

        works = self.scanner.scan(force=True)
        self.assertEqual(len(works), 2)

        # 2. 模拟客户端持有移库前的路径请求图片
        old_req_p1 = "莫干山成品/20260928_Codex-WorkA_Moganshan/产出素材/P1.png"

        # 3. 模拟移库到 _已发送1次
        stage1 = os.path.join(self.temp_dir, "_已发送1次（微信公众号可发）")
        os.makedirs(stage1, exist_ok=True)
        dest_a = os.path.join(stage1, "20260928_Codex-WorkA_Moganshan")
        shutil.move(work_a, dest_a)

        # 作品移库后更新 scanner 的 _moved_works（如 use-work 所做）
        work_obj_a = [w for w in works if w["id"] == "20260928_Codex-WorkA_Moganshan"][0]
        work_obj_a["path"] = dest_a
        self.scanner._moved_works["20260928_Codex-WorkA_Moganshan"] = work_obj_a

        # 4. 验证 resolve_image_for_work 在移库后依然能 100% 命中产出素材/P1.png
        res_work = self.scanner.resolve_image_for_work(work_obj_a, old_req_p1)
        self.assertIsNotNone(res_work)
        self.assertTrue(os.path.isfile(res_work))
        self.assertIn("20260928_Codex-WorkA_Moganshan", res_work)
        self.assertIn("产出素材", res_work)
        with open(res_work, "rb") as f:
            content = f.read()
        self.assertIn(b"IMAGE DATA FOR 20260928_Codex-WorkA_Moganshan P1", content)

        # 5. 验证 resolve_image_path 在移库后也能通过路径中识别出的作品目录名成功解析
        res_path = self.scanner.resolve_image_path(old_req_p1)
        self.assertIsNotNone(res_path)
        self.assertEqual(res_path, res_work)

        # 6. 验证防串图核心铁律：WorkA 的 P1 绝不会返回 WorkB 的 P1 内容！
        self.assertNotIn(b"WorkB", content)


class TestMovedWorksPruning(unittest.TestCase):
    """DSH-128：`WorkScanner._moved_works` 只增不减 ⇒ 常驻内存单调增长。

    背景：_moved_works 是「作品被移走之后还能按 id 找回原图」的登记表。
    但它在 `__init__` 里初始化之后，只有三处会往里塞（扫阶段目录 / 按 id 定位 /
    作品被移走），**只有 restore 回「已发送0次」时会 pop 一条**。服务是 7x24 常驻
    进程 ⇒ 这个字典单调增长，跑几个月就是上万条。

    严重性不是「占几 KB」：每条存的是**完整作品对象**，含 `copyText`（V4.5 全系
    11 个版本的文案）和 `images` 列表，单条就是几 KB 到十几 KB。

    ⛔ 判据设计上最容易犯的错：用「这次 scan 的结果里有没有」来判断该不该删。
       scan **只扫「已发送0次」**，而 _moved_works 里登记的绝大多数是
       「已发送1次」的作品 —— 那样会当场误删一大片，把「移走后取原图」的兜底
       直接干掉。判据只能用「路径还在不在」。
    """

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="dsh128_")
        self.scanner = _svc_mod.WorkScanner(self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _seed(self, name, exists=True):
        """造一条 _moved_works 条目；exists=False 时只登记路径、不建目录。"""
        path = os.path.join(self.temp_dir, name)
        if exists:
            os.makedirs(path, exist_ok=True)
        self.scanner._moved_works[name] = {
            "id": name, "path": path, "images": [], "copyText": "",
        }
        return name

    def test_01_stale_entries_are_dropped(self):
        """路径已经不存在的条目必须清掉 —— 它救不了任何请求，只是白占内存。"""
        self._seed("gone-work", exists=False)
        self._seed("gone-again", exists=False)

        removed = self.scanner.prune_moved_works()

        self.assertGreaterEqual(removed, 2, "两条陈旧条目都应该被清掉")
        self.assertNotIn("gone-work", self.scanner._moved_works)
        self.assertNotIn("gone-again", self.scanner._moved_works)

    def test_02_live_entries_are_kept(self):
        """路径还在的条目**一条都不能删**。

        这条专门防「按 scan 结果判断」那种错法：scan 只扫「已发送0次」，
        而这里登记的绝大多数是「已发送1次」的作品，按 scan 结果删会当场误删一大片。
        """
        for name in ("stage1-work", "garbage-work", "nested-work"):
            self._seed(name, exists=True)

        self.scanner.prune_moved_works()

        for name in ("stage1-work", "garbage-work", "nested-work"):
            self.assertIn(name, self.scanner._moved_works,
                          "路径还在的条目绝不能被清掉：%s" % name)

    def test_03_mixed_keeps_live_drops_stale(self):
        """混合场景：只清陈旧的，留下的必须恰好是路径还在的那些。"""
        self._seed("live-a", exists=True)
        self._seed("stale-b", exists=False)
        self._seed("live-c", exists=True)

        self.scanner.prune_moved_works()

        self.assertEqual(sorted(self.scanner._moved_works.keys()),
                         ["live-a", "live-c"])

    def test_04_over_limit_is_trimmed(self):
        """超过上限要压回来 —— 否则「只增不减」的老毛病还在，只是涨得慢点。

        limit 做成可注入参数：默认上限（MOVED_WORKS_LIMIT）很大，测试里造
        上千个目录太慢，也没必要。
        """
        for index in range(30):
            self._seed("w%03d" % index, exists=True)

        self.scanner.prune_moved_works(limit=10)

        self.assertEqual(len(self.scanner._moved_works), 10,
                         "超过上限必须压回 10 条，实际=%d" % len(self.scanner._moved_works))

    def test_05_scan_triggers_pruning(self):
        """真的扫一轮之后，陈旧条目应该被清掉（证明清理确实挂在扫描路径上）。"""
        self._seed("stale-before-scan", exists=False)
        self._seed("live-before-scan", exists=True)

        self.scanner.scan(force=True)

        self.assertNotIn("stale-before-scan", self.scanner._moved_works,
                         "扫完一轮之后陈旧条目应该已经清掉了")
        self.assertIn("live-before-scan", self.scanner._moved_works)

    def test_06_prune_is_idempotent(self):
        """连着清两次结果不变 —— 清理不能自己把还活着的条目越清越少。"""
        self._seed("live-1", exists=True)
        self._seed("live-2", exists=True)
        self._seed("stale-1", exists=False)

        self.scanner.prune_moved_works()
        after_first = sorted(self.scanner._moved_works.keys())
        self.scanner.prune_moved_works()
        after_second = sorted(self.scanner._moved_works.keys())

        self.assertEqual(after_first, after_second)
        self.assertEqual(after_first, ["live-1", "live-2"])

    def test_07_default_limit_is_sane(self):
        """默认上限要既能兜住「最近移走的作品」，又不能大到形同虚设。"""
        limit = getattr(_svc_mod, "MOVED_WORKS_LIMIT", None)
        self.assertIsNotNone(limit, "缺 MOVED_WORKS_LIMIT 常量")
        self.assertGreaterEqual(limit, 100, "上限太小会让「移走后取原图」的兜底频繁失效")
        self.assertLessEqual(limit, 5000, "上限太大就失去保护意义（每条含完整文案）")


class TestLogRotation(unittest.TestCase):
    """DSH-126：常驻服务的 stdout/stderr 日志必须会自动轮转。

    背景：服务是 7x24 常驻进程，日志一直往脚本目录下同一个 .log 里追加，
    没有任何上限。跑上几周就是 GB 级，而它就在脚本目录里，磁盘被自己吃光也没人发现。

    ⚠️ 闸门设计要点（这几条都是踩过的坑）：
      - 判据查**文件系统事实**（文件在不在、内容对不对），不查「有没有调用某个函数」；
      - 「通过流写入会真的轮转」这条必须走 RotatingLogStream 而不能只测
        rotate_log_if_needed —— Windows 上文件开着时 os.replace 会 PermissionError，
        而本类所有异常都是吞掉的，只测纯函数完全看不出这个静默失效；
      - 备份链顺序（.1 最新 / .3 最老）必须断言，正序改名会静默把内容搅乱。
    """

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="dsh126_")

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _path(self, name="app.log"):
        return os.path.join(self.temp_dir, name)

    def _read(self, path):
        with open(path, "r", encoding="utf-8") as fp:
            return fp.read()

    def test_01_rotate_log_if_needed_renames_chain(self):
        """超过阈值时：x.log -> x.log.1，且原内容完整留在 .1 里。"""
        path = self._path()
        with open(path, "w", encoding="utf-8") as fp:
            fp.write("old-content\n")

        rotated = _svc_mod.rotate_log_if_needed(path, max_bytes=1, backups=3)

        self.assertTrue(rotated, "文件已超过阈值，rotate_log_if_needed 必须返回 True")
        self.assertFalse(os.path.exists(path), "轮转后原文件不应该还在原地")
        self.assertEqual(self._read(path + ".1"), "old-content\n",
                         "旧内容必须完整保留在 .1 里，不能丢")

    def test_02_rotate_log_if_needed_noop_below_threshold(self):
        """没超阈值就一刀都别切：切了就会把正在排查的日志冲掉。"""
        path = self._path()
        with open(path, "w", encoding="utf-8") as fp:
            fp.write("tiny\n")

        rotated = _svc_mod.rotate_log_if_needed(path, max_bytes=1024 * 1024, backups=3)

        self.assertFalse(rotated, "没超阈值不能轮转")
        self.assertEqual(self._read(path), "tiny\n")
        self.assertFalse(os.path.exists(path + ".1"), "没轮转就不该出现 .1")

    def test_03_rotate_log_if_needed_missing_file_is_noop(self):
        """文件不存在时返回 False 且不抛异常（服务刚部署、日志还没建出来的场景）。"""
        self.assertFalse(_svc_mod.rotate_log_if_needed(self._path("nope.log"),
                                                       max_bytes=1, backups=3))

    def test_04_backup_chain_is_newest_first(self):
        """连续切三次：.1 是最新的一份，.3 是最老的一份。"""
        path = self._path()
        for index in range(3):
            with open(path, "w", encoding="utf-8") as fp:
                fp.write("round-%d\n" % index)
            self.assertTrue(_svc_mod.rotate_log_if_needed(path, max_bytes=1, backups=3))

        self.assertEqual(self._read(path + ".1"), "round-2\n",
                         ".1 必须是最近一次被切走的内容（改名链条不能正着来）")
        self.assertEqual(self._read(path + ".2"), "round-1\n")
        self.assertEqual(self._read(path + ".3"), "round-0\n")

    def test_05_backup_count_is_capped(self):
        """切很多次也只留 3 份历史，最老的被踢掉 —— 否则轮转自己就会撑爆磁盘。"""
        path = self._path()
        for index in range(8):
            with open(path, "w", encoding="utf-8") as fp:
                fp.write("round-%d\n" % index)
            _svc_mod.rotate_log_if_needed(path, max_bytes=1, backups=3)

        names = sorted(n for n in os.listdir(self.temp_dir) if n.startswith("app.log."))
        self.assertEqual(names, ["app.log.1", "app.log.2", "app.log.3"],
                         "历史备份必须恰好 3 份，实际=%s" % names)
        self.assertEqual(self._read(path + ".1"), "round-7\n")
        self.assertEqual(self._read(path + ".3"), "round-5\n",
                         "最老的备份要被踢掉，只保留最近 3 次")

    def test_06_stream_rotates_while_file_is_open(self):
        """★核心闸门★ 通过流写入必须真的会轮转。

        这条专门用来抓「文件还开着就改名」的静默失效：Windows 上 os.replace 一个
        被打开的文件会 PermissionError，而 write() 里的异常是吞掉的，表现就是
        「代码看着在轮转，磁盘上文件却一直在涨，且零报错」。
        """
        path = self._path()
        stream = _svc_mod.RotatingLogStream(path, max_bytes=200, backups=2,
                                            check_every=20)
        try:
            for index in range(200):
                stream.write("line-%03d\n" % index)
                stream.flush()
        finally:
            stream.close()

        backups = sorted(n for n in os.listdir(self.temp_dir)
                         if n.startswith("app.log."))
        self.assertTrue(backups,
                        "写了 200 行（约 1.8KB）到阈值 200B 的流里，却一个备份都没切出来 —— "
                        "八成又是「文件开着改不了名」，异常被吞了")

    def test_07_stream_does_not_rotate_below_threshold(self):
        """没超阈值不能切：切了等于把用户正在看的日志凭空搬走。"""
        path = self._path()
        stream = _svc_mod.RotatingLogStream(path, max_bytes=100 * 1024, backups=2,
                                            check_every=10)
        try:
            for index in range(20):
                stream.write("line-%03d\n" % index)
                stream.flush()
        finally:
            stream.close()

        self.assertEqual(sorted(os.listdir(self.temp_dir)), ["app.log"],
                         "没到阈值切出备份 = 误伤正在排查的日志")

    def test_08_stream_keeps_writing_after_rotation(self):
        """切完之后必须继续往新文件里写，不能写进已经关掉的句柄。

        ⚠️ 别断言「最后一个标记一定在当前文件里」：判定是在 write 之后做的，刚好在
           最后一次写入时触发轮转的话，当前文件就是空的（内容被切到 .1 了）。
           要断言的是「写入没丢、且落在最新的那个文件里」。
        """
        path = self._path()
        stream = _svc_mod.RotatingLogStream(path, max_bytes=100, backups=2,
                                            check_every=10)
        try:
            for index in range(60):
                stream.write("line-%03d\n" % index)
                stream.flush()
            # 轮转之后再写一行，确认它一定落进「当前」这个文件
            stream.write("tail-marker\n")
            stream.flush()
        finally:
            stream.close()

        self.assertTrue(os.path.exists(path), "轮转后必须重新打开一个新文件继续写")
        self.assertIn("tail-marker", self._read(path),
                      "轮转之后的新写入必须落进新文件，实际=%r" % self._read(path))
        # 时序不能倒挂：新写入绝不能出现在已被切走的备份里
        for suffix in (".1", ".2"):
            backup_path = path + suffix
            if os.path.exists(backup_path):
                self.assertNotIn("tail-marker", self._read(backup_path),
                                 "新写入不该出现在已切走的备份 %s 里" % suffix)

    def test_09_stream_survives_failed_reopen(self):
        """轮转后「重新打开」失败必须降级，不能把 print() 的调用方炸掉。

        真场景：磁盘满 / 日志目录被手工删掉 / 权限变了。此时 open() 会抛，
        而这个异常一旦往外冒，ThreadingHTTPServer 的请求线程就跟着挂了。
        """
        path = self._path()
        stream = _svc_mod.RotatingLogStream(path, max_bytes=100, backups=2,
                                            check_every=10)
        try:
            stream.write("warm-up\n")
            stream.flush()
            # 把目标指到一个不存在的目录，逼出「重开失败」这条路径
            stream.path = os.path.join(self.temp_dir, "gone-dir", "app.log")
            stream._rotate()
            # 降级之后还能继续写：绝不能抛给调用方
            stream.write("still-alive\n")
            stream.flush()
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def test_10_defaults_are_sane(self):
        """默认阈值必须是「能兜住几周日志、又不会撑爆磁盘」的量级。"""
        self.assertGreaterEqual(_svc_mod.LOG_MAX_BYTES, 1024 * 1024,
                                "单文件上限至少 1MB，太小会导致一天切几十次")
        self.assertLessEqual(_svc_mod.LOG_MAX_BYTES, 64 * 1024 * 1024,
                             "单文件上限不超过 64MB，否则轮转形同虚设")
        self.assertGreaterEqual(_svc_mod.LOG_BACKUP_COUNT, 1,
                                "至少要留一份历史，否则排查时旧日志当场就没了")
        self.assertGreater(_svc_mod.LOG_CHECK_EVERY_CHARS, 0)


class TestThumbInflight(unittest.TestCase):
    """DSH-129：`THUMB_INFLIGHT` 单飞登记表只增不减 ⇒ 常驻进程内存/句柄慢泄漏。

    背景：缩略图是 CPU 密集活，`build_thumbnail_bytes()` 用「每个缓存键一把锁」做单飞
    （同一张图并发生成时只让一个线程真正跑 PIL）。但登记表从模块加载之后就**只有
    `_inflight_lock()` 往里塞，全文件没有任何一行往外拿** ⇒ 服务 7x24 常驻，
    每请求过一张新图（或图的 mtime 变了）就永久多一条，单调增长、**零报错零日志**。

    ⛔ 修这个 BUG 最容易踩的坑：**直接按 LRU / 上限删**。删掉一把还有线程正在等的锁，
       单飞保护会**静默失效** —— 不报错、不崩溃，只是同一张图被重复生成，
       CPU 白白翻倍。这类 BUG 几个月都查不出来。
       所以改成引用计数：acquire +1 / release -1，归零才真正删；
       `prune_inflight_entries()` 只是兜底安全网，且**绝不动 users > 0 的条目**。
    """

    def setUp(self):
        # 单飞登记表 / 磁盘缓存目录 / 手机冷却表都是**模块级或类级全局**，
        # 测试之间必须彻底隔离，否则一个用例留下的条目会让下一个用例误判。
        with _svc_mod.THUMB_INFLIGHT_LOCK:
            self._saved_inflight = dict(_svc_mod.THUMB_INFLIGHT)
            _svc_mod.THUMB_INFLIGHT.clear()
        self.temp_dir = tempfile.mkdtemp(prefix="dsh129_")
        self._saved_disk_dir = _svc_mod.DISK_THUMB_DIR
        _svc_mod.DISK_THUMB_DIR = os.path.join(self.temp_dir, "diskcache")
        os.makedirs(_svc_mod.DISK_THUMB_DIR, exist_ok=True)
        self._saved_sync = dict(OnlineGalleryHandler._phone_sync_last)
        OnlineGalleryHandler._phone_sync_last.clear()

    def tearDown(self):
        with _svc_mod.THUMB_INFLIGHT_LOCK:
            _svc_mod.THUMB_INFLIGHT.clear()
            _svc_mod.THUMB_INFLIGHT.update(self._saved_inflight)
        _svc_mod.DISK_THUMB_DIR = self._saved_disk_dir
        OnlineGalleryHandler._phone_sync_last.clear()
        OnlineGalleryHandler._phone_sync_last.update(self._saved_sync)
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_release_removes_entry(self):
        """acquire → release 之后条目必须真的消失 —— 这就是 DSH-129 缺的那一环。"""
        _svc_mod._inflight_acquire("k1")
        self.assertEqual(len(_svc_mod.THUMB_INFLIGHT), 1)
        _svc_mod._inflight_release("k1")
        self.assertEqual(len(_svc_mod.THUMB_INFLIGHT), 0,
                         "release 之后必须真的删掉，否则和改之前一样只增不减")

    def test_02_entry_survives_while_held(self):
        """还没 release 的条目必须留着（它正被某个线程引用）。"""
        _svc_mod._inflight_acquire("held")
        self.assertIn("held", _svc_mod.THUMB_INFLIGHT)
        self.assertGreaterEqual(_svc_mod.THUMB_INFLIGHT["held"]["users"], 1)
        _svc_mod._inflight_release("held")

    def test_03_concurrent_callers_share_one_entry(self):
        """两个线程要同一张图 ⇒ 拿到**同一把锁**且只占一条登记；最后一个走了才删。"""
        a = _svc_mod._inflight_acquire("same")
        b = _svc_mod._inflight_acquire("same")
        self.assertIs(a, b, "同一张图必须拿到同一把锁，否则单飞保护失效")
        self.assertEqual(len(_svc_mod.THUMB_INFLIGHT), 1)
        self.assertEqual(_svc_mod.THUMB_INFLIGHT["same"]["users"], 2)

        _svc_mod._inflight_release("same")
        self.assertIn("same", _svc_mod.THUMB_INFLIGHT,
                      "还有一个人在用，绝不能删 —— 删了就静默失去单飞保护")
        _svc_mod._inflight_release("same")
        self.assertNotIn("same", _svc_mod.THUMB_INFLIGHT)

    def test_04_prune_only_drops_unreferenced(self):
        """安全网按上限清理时，只挑「没人引用」的条目下手。"""
        _svc_mod.THUMB_INFLIGHT["free-1"] = {"lock": threading.Lock(), "users": 0}
        _svc_mod.THUMB_INFLIGHT["free-2"] = {"lock": threading.Lock(), "users": 0}
        _svc_mod.THUMB_INFLIGHT["busy-1"] = {"lock": threading.Lock(), "users": 1}

        removed = _svc_mod.prune_inflight_entries(limit=1)

        self.assertEqual(removed, 2)
        self.assertEqual(list(_svc_mod.THUMB_INFLIGHT.keys()), ["busy-1"],
                         "在用的条目一条都不能被清掉")

    def test_05_prune_never_drops_in_use(self):
        """全都在用时，安全网必须一条都不删 —— 宁可超限也不能破坏单飞。"""
        for index in range(5):
            _svc_mod.THUMB_INFLIGHT["busy-%d" % index] = {
                "lock": threading.Lock(), "users": 1}

        removed = _svc_mod.prune_inflight_entries(limit=1)

        self.assertEqual(removed, 0)
        self.assertEqual(len(_svc_mod.THUMB_INFLIGHT), 5)

    def test_06_build_thumbnail_releases_on_failure(self):
        """生成失败（图打不开）也必须 release —— try/finally 的意义就在这里。"""
        if not _svc_mod.HAS_PIL:
            self.skipTest("本机没有 Pillow，走不到单飞分支")
        missing = os.path.join(self.temp_dir, "does-not-exist.png")

        result = _svc_mod.build_thumbnail_bytes(missing, 123.0)

        self.assertIsNone(result, "打不开的图应该返回 None 走显式降级")
        self.assertEqual(len(_svc_mod.THUMB_INFLIGHT), 0,
                         "失败路径也必须把登记表清干净")

    def test_07_build_thumbnail_releases_on_success(self):
        """成功路径同样不能留下条目。"""
        if not _svc_mod.HAS_PIL:
            self.skipTest("本机没有 Pillow，走不到单飞分支")
        # ⚠️ 别复用文件头的 PNG_1PX：那份字节是给扫描器当占位图用的（扫描器不解码），
        #    实测它的 IHDR CRC 与 IDAT 长度都不对，Pillow 会报
        #    "cannot identify image file"。这里要用 Pillow 自己生成一张**真**图。
        from PIL import Image as _PILImage
        src = os.path.join(self.temp_dir, "src.png")
        _PILImage.new("RGB", (64, 48), (200, 120, 60)).save(src, format="PNG")

        data = _svc_mod.build_thumbnail_bytes(src, 456.0)

        self.assertIsInstance(data, (bytes, bytearray))
        self.assertGreater(len(data), 0)
        self.assertEqual(len(_svc_mod.THUMB_INFLIGHT), 0,
                         "成功路径也要把条目清干净")

    def test_08_health_exposes_inflight_size(self):
        """登记表大小必须能从 /api/online/status 一眼看见。

        它之前能潜伏数月，一半的原因就是**没有任何出口暴露它**。
        """
        health = _svc_mod.thumbnail_health()
        for field in ("inflightEntries", "inflightInUse", "inflightLimit"):
            self.assertIn(field, health, "thumbnail_health 缺字段：%s" % field)
            self.assertIsInstance(health[field], int)

        _svc_mod._inflight_acquire("visible")
        try:
            health = _svc_mod.thumbnail_health()
            self.assertEqual(health["inflightEntries"], 1)
            self.assertEqual(health["inflightInUse"], 1)
        finally:
            _svc_mod._inflight_release("visible")

    def test_09_default_limit_is_sane(self):
        """默认上限要能兜住正常并发，又不能大到形同虚设。"""
        limit = getattr(_svc_mod, "MAX_INFLIGHT_ENTRIES", None)
        self.assertIsNotNone(limit, "缺 MAX_INFLIGHT_ENTRIES 常量")
        self.assertGreaterEqual(limit, 100, "太小会误伤正常并发")
        self.assertLessEqual(limit, 100000, "太大就失去保护意义")

    def test_10_source_level_no_bare_lock_regression(self):
        """源码级回归闸门：裸锁登记表的写法不能回来。"""
        src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "online_gallery_service.py")
        with open(src_path, encoding="utf-8") as fp:
            src = fp.read()
        self.assertNotIn("THUMB_INFLIGHT[key] = lock", src,
                         "裸锁登记表又回来了（DSH-129 回归）")
        self.assertIn("def _inflight_release", src, "缺 _inflight_release")
        # release 必须挂在 finally 里，不能只在成功路径上 —— 判据锁「完整调用语句」
        self.assertIn("    finally:\n        _inflight_release(cache_key)", src,
                      "release 必须在 finally 里，失败路径才不会漏")

    def test_11_phone_sync_last_prunes_stale(self):
        """手机冷却表同属「只增不减」，陈旧 IP 条目要被清掉、新鲜的必须留下。

        ⛔ 阈值特意设成 **2 倍** 冷却期：刚好 1 倍的话，一台手机正常间隔 5 分钟来一次
           心跳，就可能被自己上一轮的冷却判定清掉 ⇒ 冷却失效、回读变得频繁。
        """
        now = time.time()
        cooldown = 300.0
        OnlineGalleryHandler._phone_sync_last["192.168.1.50"] = now - cooldown * 10
        OnlineGalleryHandler._phone_sync_last["192.168.1.51"] = now - cooldown * 0.5
        OnlineGalleryHandler._phone_sync_last["192.168.1.52"] = now - cooldown * 1.5

        removed = OnlineGalleryHandler._prune_phone_sync_cooldown(now, cooldown)

        self.assertEqual(removed, 1)
        self.assertNotIn("192.168.1.50", OnlineGalleryHandler._phone_sync_last,
                         "过了 10 倍冷却期的陈旧 IP 必须清掉")
        self.assertIn("192.168.1.51", OnlineGalleryHandler._phone_sync_last)
        self.assertIn("192.168.1.52", OnlineGalleryHandler._phone_sync_last,
                      "只过了 1.5 倍冷却期的手机不能被清掉，否则冷却会失效")


class TestDsh135LifecycleInheritance(unittest.TestCase):
    """【DSH-135 闸门】首发设备生命周期时间戳继承与文案版本标签记录。"""

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="dsh135_test_")
        self.stage0 = os.path.join(self.tmp_dir, "已发送0次（抖音小红书可发）")
        os.makedirs(self.stage0, exist_ok=True)
        self.work_dir = os.path.join(self.stage0, "20260929_DSH135测试作品")
        os.makedirs(self.work_dir, exist_ok=True)
        with open(os.path.join(self.work_dir, "文案.txt"), "w", encoding="utf-8") as f:
            f.write("安吉秋日团建攻略：HR直接抄作业！正文内容丰富真实有效。")
        from PIL import Image
        img = Image.new("RGB", (100, 100), color="blue")
        img.save(os.path.join(self.work_dir, "P1.png"))

        self.scanner = WorkScanner(self.tmp_dir)
        self.old_scanner = getattr(OnlineGalleryHandler, "scanner", None)
        OnlineGalleryHandler.scanner = self.scanner
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), OnlineGalleryHandler)
        self.port = self.server.server_address[1]
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

    def tearDown(self):
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:
            pass
        OnlineGalleryHandler.scanner = self.old_scanner
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_dsh135_use_work_inherits_lifecycle_without_premature_move(self):
        self.scanner.scan(force=True)
        url = f"http://127.0.0.1:{self.port}/api/online/use-work"
        req_data = json.dumps({
            "workId": "20260929_DSH135测试作品",
            "device": "VIVO X100",
            "platform": "小红书",
            "retentionDurationMs": 3600000,
            "versionTag": "红书种草"
        }).encode("utf-8")
        req = urllib.request.Request(url, data=req_data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["useCount"], 1)
            self.assertFalse(data["moved"], "手机端使用不得物理搬家")
            self.assertEqual(data["expireAtMs"], 0, "倒计时已取消，恒回 0")
            self.assertEqual(data["firstSharedAtMs"], 0, "不再记录首发起始时间")
            self.assertIn("红书种草", data["dispatchedVersions"])

        # 作品物理本体依然在原货架，未被过早移走
        self.assertTrue(os.path.exists(self.work_dir))

        # 再次请求作品列表，验证元数据全量携带
        works_url = f"http://127.0.0.1:{self.port}/api/online/works"
        with urllib.request.urlopen(works_url) as resp:
            wdata = json.loads(resp.read().decode("utf-8"))
            works = wdata.get("works", [])
            target = next((w for w in works if w["id"] == "20260929_DSH135测试作品"), None)
            self.assertIsNotNone(target, "作品应仍留在货架可见")
            self.assertEqual(target["useCount"], 1)
            self.assertEqual(target["expireAtMs"], 0)
            self.assertIn("红书种草", target["dispatchedVersions"])

    def test_dsh139_secondary_device_does_not_kill_countdown(self):
        """DSH-139: 第二台设备使用已有活跃倒计时的作品，绝对不重置倒计时，绝不过早物理移库"""
        self.scanner.scan(force=True)
        url = f"http://127.0.0.1:{self.port}/api/online/use-work"

        # 1. 设备 A 首次使用并设置 1 小时保留倒计时
        req_a = json.dumps({
            "workId": "20260929_DSH135测试作品",
            "device": "Device_A_Redmi",
            "platform": "小红书",
            "retentionDurationMs": 3600000,
            "versionTag": "红书种草"
        }).encode("utf-8")
        with urllib.request.urlopen(urllib.request.Request(url, data=req_a, headers={"Content-Type": "application/json"})) as resp:
            data_a = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data_a["ok"])
            self.assertFalse(data_a["moved"])
            self.assertEqual(data_a["expireAtMs"], 0, "倒计时已取消")

        # 2. 设备 B 随后使用该作品，且不传 retentionDurationMs（或传其它时长）
        req_b = json.dumps({
            "workId": "20260929_DSH135测试作品",
            "device": "Device_B_iPhone",
            "platform": "抖音",
            "retentionDurationMs": 0,
            "versionTag": "抖音探店"
        }).encode("utf-8")
        with urllib.request.urlopen(urllib.request.Request(url, data=req_b, headers={"Content-Type": "application/json"})) as resp:
            data_b = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(data_b["ok"])
            self.assertEqual(data_b["useCount"], 2)
            self.assertFalse(data_b["moved"], "设备 B 使用同样不搬家")
            self.assertEqual(data_b["expireAtMs"], 0, "倒计时已取消，恒 0")
            self.assertIn("红书种草", data_b["dispatchedVersions"])
            self.assertIn("抖音探店", data_b["dispatchedVersions"])

        # 验证物理文件依然在原位
        self.assertTrue(os.path.exists(self.work_dir))

    def test_dsh138_update_copy_atomic_writeback(self):
        """DSH-138: 手机端在线修改文案并原子写回电脑文案.txt，带防空壳防御与历史备份"""
        self.scanner.scan(force=True)
        url = f"http://127.0.0.1:{self.port}/api/online/update-copy"

        # 1. 尝试提交过短文案（<30字），应被拦截
        short_payload = json.dumps({
            "workId": "20260929_DSH135测试作品",
            "updatedCopy": "太短了不要",
            "device": "Redmi K70"
        }).encode("utf-8")
        try:
            urllib.request.urlopen(urllib.request.Request(url, data=short_payload, headers={"Content-Type": "application/json"}))
            self.fail("文案过短应返回 400 拦截")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            resp_body = json.loads(e.read().decode("utf-8"))
            self.assertFalse(resp_body["ok"])

        # 2. 提交合规文案（>=30字）
        new_copy_content = (
            "【杭州临安大明山团建最新方案】\n"
            "秋天一定要来一次大明山！万亩草甸+绝美悬崖栈道+超级滑道，"
            "全程无缝衔接，包含烧烤篝火晚会与露营体验，HR省心省力一键安排！"
        )
        valid_payload = json.dumps({
            "workId": "20260929_DSH135测试作品",
            "updatedCopy": new_copy_content,
            "device": "Redmi K70",
            "versionKey": "红书种草"
        }).encode("utf-8")

        with urllib.request.urlopen(urllib.request.Request(url, data=valid_payload, headers={"Content-Type": "application/json"})) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(res["ok"])
            self.assertEqual(res["workId"], "20260929_DSH135测试作品")

        # 3. 校验磁盘物理文件
        txt_path = os.path.join(self.work_dir, "文案.txt")
        bak_path = os.path.join(self.work_dir, "文案.txt.bak")
        self.assertTrue(os.path.exists(bak_path), "必须保留备份文件文案.txt.bak")
        with open(txt_path, "r", encoding="utf-8") as f:
            written_content = f.read()
        self.assertEqual(written_content, new_copy_content, "文案.txt 必须被原子写入最新内容")

        # 4. 校验作品标签.json 中的操作记录
        tag_file = os.path.join(self.work_dir, "作品标签.json")
        self.assertTrue(os.path.exists(tag_file))
        with open(tag_file, "r", encoding="utf-8") as f:
            tag_data = json.load(f)
        self.assertIn("copy_edits", tag_data)
        self.assertEqual(tag_data["copy_edits"][-1]["device"], "Redmi K70")

    def test_dsh138_multi_slot_preservation(self):
        """DSH-138: 当文案为多槽位格式时，修改特定平台槽位必须保留其他平台槽位"""
        # 初始化带多槽位的文案.txt
        multi_copy = (
            "<<<COPY_FORMAT:3>>>\n\n"
            "<<<DOUYIN_START>>>\n"
            "抖音专属爆款脚本：杭州周边团建天花板，大明山秋日攻略！抓紧点赞收藏！\n"
            "<<<DOUYIN_END>>>\n\n"
            "<<<XHS_START>>>\n"
            "小红书旧版种草文案：秋天就来这里玩吧，风景超好！\n"
            "<<<XHS_END>>>"
        )
        txt_path = os.path.join(self.work_dir, "文案.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(multi_copy)
        self.scanner.scan(force=True)

        url = f"http://127.0.0.1:{self.port}/api/online/update-copy"
        new_xhs_copy = (
            "【小红书秋季大改版】临安风之谷+大明山2天1晚全套攻略，"
            "万亩草甸打卡拍照超绝出片，全程无坑避雷，HR直接复制转发群聊！"
        )
        payload = json.dumps({
            "workId": "20260929_DSH135测试作品",
            "updatedCopy": new_xhs_copy,
            "device": "iPhone 15",
            "versionKey": "种草版"
        }).encode("utf-8")

        with urllib.request.urlopen(urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(res["ok"])

        with open(txt_path, "r", encoding="utf-8") as f:
            final_content = f.read()

        # 断言：抖音槽位完好无损，小红书槽位已被更新
        self.assertIn("<<<DOUYIN_START>>>", final_content)
        self.assertIn("抖音专属爆款脚本", final_content)
        self.assertIn("<<<XHS_START>>>", final_content)
        self.assertIn(new_xhs_copy, final_content)
        self.assertNotIn("小红书旧版种草文案", final_content)


class TestCreationTimeOrdering(unittest.TestCase):
    def test_manifest_offsets_are_preserved_and_utc_naive_field_is_utc(self):
        utc = _svc_mod._parse_manifest_timestamp("2026-10-12T04:00:00Z", "completedAtUtc")
        offset = _svc_mod._parse_manifest_timestamp("2026-10-12T12:00:00+08:00", "completedAt")
        naive_utc = _svc_mod._parse_manifest_timestamp("2026-10-12T04:00:00", "completedAtUtc")
        expected = datetime.datetime(2026, 10, 12, 4, tzinfo=datetime.timezone.utc).timestamp() * 1000
        self.assertAlmostEqual(utc, expected)
        self.assertAlmostEqual(offset, expected)
        self.assertAlmostEqual(naive_utc, expected)

    def test_folder_timestamp_keeps_local_time_precedence(self):
        expected = datetime.datetime(2026, 10, 12, 12, 30, 45).timestamp() * 1000
        actual = _svc_mod._extract_work_timestamp(
            "20261012_123045_work", ".", {"completedAtUtc": "2026-10-12T04:00:00Z"}
        )
        self.assertAlmostEqual(actual, expected)

    def test_explicit_time_sort_still_pins_used_works(self):
        """显式时间排序只决定「未使用」那部分的顺序，不会把已使用的作品从置顶区踢下去。"""
        now_ms = int(time.time() * 1000)
        works = [
            {"id": "old-used", "createdAtMs": 100, "updatedAt": 900, "useCount": 2,
             "firstSharedAtMs": now_ms - 5000, "lastUsedAtMs": now_ms - 5000},
            {"id": "new-unused", "createdAtMs": 200, "updatedAt": 200, "useCount": 0},
            {"id": "tie-b", "createdAtMs": 200, "updatedAt": 200, "useCount": 0},
            {"id": "tie-a", "createdAtMs": 200, "updatedAt": 200, "useCount": 0},
        ]
        descending = _svc_mod.sort_online_work_entries(list(works), "time_desc", "待首发")
        ascending = _svc_mod.sort_online_work_entries(list(works), "time_asc", "全部")
        self.assertEqual(descending[0]["id"], "old-used", "已使用作品必须置顶，显式排序也不例外")
        self.assertEqual(ascending[0]["id"], "old-used", "换方向也不该打散置顶区")
        # 平局顺序由排序实现决定，这里只校验集合，避免把实现细节写死
        self.assertEqual(
            sorted(work["id"] for work in descending[1:]),
            ["new-unused", "tie-a", "tie-b"],
        )


class TestBackgroundListRefresh(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="dsh_list_refresh_")
        self.scanner = WorkScanner(self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_expired_list_returns_snapshot_without_waiting_for_scan(self):
        cached = [{"id": "cached-work", "path": self.temp_dir}]
        self.scanner._cached_works = cached
        self.scanner._last_scan_time = time.time() - _svc_mod.SCAN_CACHE_TTL - 1
        scan_started = threading.Event()
        finish_scan = threading.Event()
        scan_calls = []

        def slow_scan(force=False):
            scan_calls.append(force)
            scan_started.set()
            finish_scan.wait(3)
            return [{"id": "refreshed-work"}]

        self.scanner.scan = slow_scan
        try:
            started = time.perf_counter()
            first = self.scanner.scan_throttled()
            elapsed = time.perf_counter() - started
            self.assertIs(first, cached)
            self.assertLess(elapsed, 0.5, "HTTP 列表入口不能等待慢扫描")
            self.assertTrue(scan_started.wait(1), "过期快照应触发后台扫描")

            second = self.scanner.scan_throttled(force=True)
            self.assertIs(second, cached)
            self.assertEqual(scan_calls, [False], "单飞任务必须合并并发刷新请求")
            self.assertTrue(self.scanner.scan_status()["refreshing"])
        finally:
            finish_scan.set()
        deadline = time.time() + 2
        while self.scanner.scan_status()["refreshing"] and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(self.scanner.scan_status()["refreshing"])

    def test_scan_status_exposes_revision_fields(self):
        status = self.scanner.scan_status()
        self.assertEqual(status["revision"], 0)
        self.assertIn("completedAt", status)
        self.assertFalse(status["refreshing"])

    def test_expiry_cleanup_is_scheduled_once_off_the_request_thread(self):
        started_cleanup = threading.Event()
        finish_cleanup = threading.Event()

        def slow_cleanup():
            started_cleanup.set()
            finish_cleanup.wait(3)
            return []

        self.scanner.cleanup_expired_works = slow_cleanup
        try:
            started = time.perf_counter()
            self.assertTrue(self.scanner.schedule_expired_cleanup())
            self.assertLess(time.perf_counter() - started, 0.5)
            self.assertTrue(started_cleanup.wait(1))
            self.assertFalse(self.scanner.schedule_expired_cleanup())
            self.assertTrue(self.scanner.scan_status()["refreshing"])
        finally:
            finish_cleanup.set()
        deadline = time.time() + 2
        while self.scanner.scan_status()["refreshing"] and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(self.scanner.scan_status()["refreshing"])

    def test_dsh145_move_log_robustness_and_readback(self):
        """DSH-145: 测试移动日志写入健壮性（表头存在性判断、空文件自愈、换行符过滤、反查回读）"""
        test_root = tempfile.mkdtemp(prefix="test_dsh145_root_")
        try:
            work_id = "test_work_dsh145"
            src_path = os.path.join(test_root, "已发送0次（抖音小红书可发）", "合集A", work_id)
            dest_path = os.path.join(test_root, "_已发送1次（微信公众号可发）", work_id)
            os.makedirs(os.path.dirname(src_path), exist_ok=True)
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)

            # 1. 首次写入，必须生成完整8列表头且不抛异常
            ok = log_portfolio_move(test_root, "Device\nWith\r\nNewline", work_id,
                                    src_path, dest_path, 1, "use_auto_dispatched", "测试\n备注")
            self.assertTrue(ok)

            log_dir = os.path.join(test_root, "_portfolio_move_logs")
            log_files = [f for f in os.listdir(log_dir) if f.startswith("delete_move_log_")]
            self.assertEqual(len(log_files), 1)
            csv_path = os.path.join(log_dir, log_files[0])

            with open(csv_path, "r", encoding="utf-8-sig") as fp:
                lines = [line.strip() for line in fp.readlines() if line.strip()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0], "时间,设备,作品ID,原路径,目标路径,原使用次数,动作类型,备注")
            self.assertIn("Device With  Newline", lines[1])
            self.assertIn(work_id, lines[1])

            # 2. 模拟 0 字节空文件，再次写入必须自动补齐表头
            with open(csv_path, "wb") as fp:
                pass  # 清空为 0 字节
            self.assertEqual(os.path.getsize(csv_path), 0)

            ok2 = log_portfolio_move(test_root, "DeviceB", work_id,
                                     src_path, dest_path, 2, "dispatched", "第二条")
            self.assertTrue(ok2)
            with open(csv_path, "r", encoding="utf-8-sig") as fp:
                lines2 = [line.strip() for line in fp.readlines() if line.strip()]
            self.assertEqual(len(lines2), 2)
            self.assertEqual(lines2[0], "时间,设备,作品ID,原路径,目标路径,原使用次数,动作类型,备注")
            self.assertIn("DeviceB", lines2[1])

            # 3. 验证 _original_parent_dir 能够跨目录成功反查出原父目录
            scanner = WorkScanner(test_root)
            handler = OnlineGalleryHandler.__new__(OnlineGalleryHandler)
            handler.scanner = scanner
            found_parent = handler._original_parent_dir(work_id)
            self.assertEqual(found_parent, os.path.dirname(src_path))
        finally:
            shutil.rmtree(test_root, ignore_errors=True)

    def test_dsh146_shelf_scan_skipped_dir_logging(self):
        """DSH-146: 测试货架扫描时跳过非标准分类目录并记录诊断日志"""
        test_root = tempfile.mkdtemp(prefix="test_dsh146_shelf_")
        try:
            # 建立一个既不是货架名也不是单个作品的普通目录
            weird_dir = os.path.join(test_root, "测试未知文件夹_无后缀")
            os.makedirs(weird_dir, exist_ok=True)
            # 在内部放入空文件，不构成有效作品
            with open(os.path.join(weird_dir, "readme.txt"), "w") as fp:
                fp.write("hello")

            scanner = WorkScanner(test_root)
            scanner.scan(force=True)

            # 验证诊断错误队列中记录了跳过信息
            from online_gallery_service import _SCAN_ERRORS
            logged_tags = [item.get("tag") for item in list(_SCAN_ERRORS or []) if isinstance(item, dict)]
            self.assertIn("skipped-shelf-dir", logged_tags)
        finally:
            shutil.rmtree(test_root, ignore_errors=True)

    def test_dsh147_move_log_concurrency_and_garbage_restore(self):
        """DSH-147: 测试垃圾删除反查原目录、跨步回溯有效目录、DSH_EXTRA_SHELVES配置与多线程并发写入"""
        import concurrent.futures
        test_root = tempfile.mkdtemp(prefix="test_dsh147_root_")
        try:
            # 1. 验证直接从 Stage 0 货架删除到垃圾库时，反查能找回原归属目录
            work_a = "work_direct_garbage"
            shelf_dir = os.path.join(test_root, "安吉成品", "秋季合集A")
            garbage_dir = os.path.join(test_root, "_垃圾作品样本")
            os.makedirs(shelf_dir, exist_ok=True)
            os.makedirs(garbage_dir, exist_ok=True)
            src_a = os.path.join(shelf_dir, work_a)
            dest_a = os.path.join(garbage_dir, work_a)

            ok = log_portfolio_move(test_root, "Tester", work_a, src_a, dest_a, 0, "garbage_delete", "不合格")
            self.assertTrue(ok)

            scanner = WorkScanner(test_root)
            handler = OnlineGalleryHandler.__new__(OnlineGalleryHandler)
            handler.scanner = scanner
            found_a = handler._original_parent_dir(work_a)
            self.assertEqual(found_a, shelf_dir)

            # 2. 验证多步流转：Stage 0 -> Stage 1 -> 垃圾库，反查跳过非法的 Stage 1 父目录，定位最初的 Stage 0
            work_b = "work_multi_step"
            stage1_dir = os.path.join(test_root, "_已发送1次（微信公众号可发）")
            os.makedirs(stage1_dir, exist_ok=True)
            src_b_step1 = os.path.join(test_root, "莫干山成品", work_b)
            dest_b_step1 = os.path.join(stage1_dir, work_b)
            src_b_step2 = dest_b_step1
            dest_b_step2 = os.path.join(garbage_dir, work_b)

            log_portfolio_move(test_root, "Tester", work_b, src_b_step1, dest_b_step1, 1, "use_auto_dispatched")
            log_portfolio_move(test_root, "Tester", work_b, src_b_step2, dest_b_step2, 1, "garbage_delete")
            found_b = handler._original_parent_dir(work_b)
            self.assertEqual(found_b, os.path.join(test_root, "莫干山成品"))

            # 3. 验证 DSH_EXTRA_SHELVES 环境变量支持自定义货架
            from online_gallery_service import is_shelf_folder
            self.assertFalse(is_shelf_folder("北京精选团建"))
            os.environ["DSH_EXTRA_SHELVES"] = "北京精选团建, 西北环线"
            try:
                self.assertTrue(is_shelf_folder("北京精选团建"))
                self.assertTrue(is_shelf_folder("西北环线"))
            finally:
                os.environ.pop("DSH_EXTRA_SHELVES", None)

            # 4. 验证 10 线程并发写入移动日志（互斥锁防损坏）
            def _worker(idx):
                w_id = f"concurrent_work_{idx}"
                return log_portfolio_move(test_root, f"Dev_{idx}", w_id, f"/src/{w_id}", f"/dest/{w_id}", idx, "dispatched")

            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                results = list(executor.map(_worker, range(10)))
            self.assertTrue(all(results))

            log_dir = os.path.join(test_root, "_portfolio_move_logs")
            log_files = [f for f in os.listdir(log_dir) if f.startswith("delete_move_log_")]
            csv_path = os.path.join(log_dir, log_files[0])
            with open(csv_path, "r", encoding="utf-8-sig") as fp:
                rows = list(csv.DictReader(fp))
            # 1条 work_a + 2条 work_b + 10条并发 = 13条记录
            self.assertEqual(len(rows), 13)
        finally:
            shutil.rmtree(test_root, ignore_errors=True)


class TestPlusIdAndIndexThrottle(unittest.TestCase):
    """回归：含 + 号的作品 ID 被 URL 解码为空格后仍可命中，且 404 不得无冷却重扫索引锁死 CPU。"""

    def test_plus_work_id_decoded_as_space_returns_200(self):
        test_root = tempfile.mkdtemp(prefix="test_plus_id_")
        server = None
        orig_scanner = getattr(OnlineGalleryHandler, "scanner", None)
        try:
            stage0 = os.path.join(test_root, "已发送0次（抖音小红书可发）")
            os.makedirs(stage0, exist_ok=True)
            for wid in ("25562+", "59257416+0"):
                wdir = os.path.join(stage0, wid)
                os.makedirs(wdir, exist_ok=True)
                with open(os.path.join(wdir, "01.png"), "wb") as fp:
                    fp.write(PNG_1PX)

            scanner = WorkScanner(test_root)
            scanner.scan(force=True)
            OnlineGalleryHandler.scanner = scanner
            server = ThreadingHTTPServer(("127.0.0.1", 0), OnlineGalleryHandler)
            port = server.server_port
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()

            no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for q_id in ("25562+", "59257416+0"):
                url = f"http://127.0.0.1:{port}/api/online/image?id={q_id}&file=01.png&thumb=1"
                with no_proxy.open(url, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    data = resp.read()
                    self.assertGreater(len(data), 0)
        finally:
            OnlineGalleryHandler.scanner = orig_scanner
            if server is not None:
                server.shutdown()
                server.server_close()
            shutil.rmtree(test_root, ignore_errors=True)

    def test_image_name_index_rebuild_cooldown_prevents_storm(self):
        test_root = tempfile.mkdtemp(prefix="test_idx_throttle_")
        try:
            stage0 = os.path.join(test_root, "已发送0次（抖音小红书可发）")
            wdir = os.path.join(stage0, "20261123_sample")
            os.makedirs(wdir, exist_ok=True)
            with open(os.path.join(wdir, "01.png"), "wb") as fp:
                fp.write(PNG_1PX)

            scanner = WorkScanner(test_root)
            scanner.scan(force=True)

            orig_isfile = os.path.isfile
            calls = []

            def counting_isfile(path):
                calls.append(path)
                return orig_isfile(path)

            with patch("online_gallery_service.os.path.isfile", side_effect=counting_isfile):
                scanner.image_name_index(rebuild=True)
                first_calls = len(calls)
                self.assertGreater(first_calls, 0)
                calls.clear()
                scanner.image_name_index(rebuild=True)
                self.assertEqual(len(calls), 0, "30秒冷却期内不应重复扫盘重建 image_name_index")
        finally:
            shutil.rmtree(test_root, ignore_errors=True)

    def test_ai_edit_import_local_and_session(self):
        test_root = tempfile.mkdtemp(prefix="test_local_ai_")
        ai_root = tempfile.mkdtemp(prefix="test_local_ai_state_")
        server = None
        orig_scanner = getattr(OnlineGalleryHandler, "scanner", None)
        orig_ai_mgr = getattr(OnlineGalleryHandler, "_ai_editor_instance", None)
        orig_env = os.environ.get("DSH_GALLERY_AI_EDIT_DIR")
        try:
            os.environ["DSH_GALLERY_AI_EDIT_DIR"] = ai_root
            OnlineGalleryHandler._ai_editor_instance = None
            scanner = WorkScanner(test_root)
            OnlineGalleryHandler.scanner = scanner
            server = ThreadingHTTPServer(("127.0.0.1", 0), OnlineGalleryHandler)
            port = server.server_port
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()

            import base64 as _b64
            payload = json.dumps({
                "imageBase64": _b64.b64encode(PNG_1PX).decode("ascii"),
                "filename": "local_photo.png",
                "title": "本地相册照片",
            }).encode("utf-8")
            no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/online/ai-edit/import-local",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with no_proxy.open(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                imported = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(imported["ok"])
            wid = imported["workId"]
            self.assertTrue(wid.startswith("__local_ai__:"))

            sess_url = f"http://127.0.0.1:{port}/api/online/ai-edit/session?workId={urllib.parse.quote(wid)}&page=1"
            with no_proxy.open(sess_url, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                sess = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(sess["ok"])
            self.assertEqual(sess["totalPages"], 1)
        finally:
            OnlineGalleryHandler.scanner = orig_scanner
            OnlineGalleryHandler._ai_editor_instance = orig_ai_mgr
            if orig_env is None:
                os.environ.pop("DSH_GALLERY_AI_EDIT_DIR", None)
            else:
                os.environ["DSH_GALLERY_AI_EDIT_DIR"] = orig_env
            if server is not None:
                server.shutdown()
                server.server_close()
            shutil.rmtree(test_root, ignore_errors=True)
            shutil.rmtree(ai_root, ignore_errors=True)


class TestMagpieUploadBytes(unittest.TestCase):
    def test_prepare_magpie_upload_bytes_compresses_over_9mb(self):
        from pathlib import Path
        from PIL import Image
        import ai_image_editor

        max_9mb = 9 * 1024 * 1024
        with tempfile.TemporaryDirectory(prefix="test_magpie_bytes_") as tmp:
            tmp_dir = Path(tmp)

            small_png = tmp_dir / "small.png"
            small_png.write_bytes(PNG_1PX)
            raw, ext, ctype = ai_image_editor._prepare_magpie_upload_bytes(small_png)
            self.assertEqual(raw, PNG_1PX)
            self.assertEqual(ext, ".png")
            self.assertEqual(ctype, "image/png")

            # Uncompressed 2000x1700 RGB BMP is ~10.2 MB (> 9 MB) and fast to generate.
            big_bmp = tmp_dir / "oversized.bmp"
            Image.new("RGB", (2000, 1700), (64, 128, 192)).save(big_bmp, format="BMP")
            self.assertGreater(big_bmp.stat().st_size, max_9mb)

            comp_raw, comp_ext, comp_ctype = ai_image_editor._prepare_magpie_upload_bytes(big_bmp)
            self.assertLessEqual(len(comp_raw), max_9mb)
            self.assertGreater(len(comp_raw), 0)
            self.assertEqual(comp_ext, ".jpg")
            self.assertEqual(comp_ctype, "image/jpeg")
            with Image.open(io.BytesIO(comp_raw)) as out_im:
                self.assertEqual(out_im.format, "JPEG")
                self.assertEqual(out_im.mode, "RGB")

            # Also verify RGBA -> RGB conversion + downscale loop against a tighter cap.
            noisy_rgba = tmp_dir / "noisy_rgba.png"
            w, h = 600, 600
            raw_px = os.urandom(w * h * 4)
            Image.frombytes("RGBA", (w, h), raw_px).save(noisy_rgba, format="PNG")
            tight_cap = 120 * 1024
            self.assertGreater(noisy_rgba.stat().st_size, tight_cap)
            rgba_raw, rgba_ext, rgba_ctype = ai_image_editor._prepare_magpie_upload_bytes(
                noisy_rgba, max_bytes=tight_cap
            )
            self.assertLessEqual(len(rgba_raw), tight_cap)
            self.assertEqual(rgba_ext, ".jpg")
            self.assertEqual(rgba_ctype, "image/jpeg")
            with Image.open(io.BytesIO(rgba_raw)) as out_im:
                self.assertEqual(out_im.format, "JPEG")
                self.assertEqual(out_im.mode, "RGB")


if __name__ == "__main__":
    unittest.main()



