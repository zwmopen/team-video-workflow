# -*- coding: utf-8 -*-
"""
DSH-204: 在线相册写接口异步秒回 & _stage_cache 锁解耦回归测试

覆盖场景：
1. 人工持锁 `scanner._lock` 模拟全盘扫描阻塞 1.5s 期间，验证
   GET /api/online/categories 与 POST /api/online/use-work 均在 <200ms 返回 HTTP 200，
   且随后 GET /api/online/works 立即可见 useCount == 1 与写入的 作品标签.json。
2. 后台扫描正在进行到一半（仍持有 旧快照）时调用 POST /api/online/use-work，
   验证 _scan_pending_force 触发合并续扫，最终内存快照仍保持 useCount == 1（不会被旧扫描回滚）。
3. 慢扫描场景下验证 POST /api/online/reset-work、POST /api/online/delete-work、
   POST /api/online/restore、POST /api/online/delete-image 均在 <200ms 返回 HTTP 200 且磁盘/内存一致。
"""

import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
HUB_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
SCRIPTS_DIR = os.path.join(HUB_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import online_gallery_service as ogs
from online_gallery_service import OnlineGalleryHandler, WorkScanner


def _make_sample_work(shelf_dir: str, work_name: str, num_images: int = 2) -> str:
    work_dir = os.path.join(shelf_dir, work_name)
    os.makedirs(work_dir, exist_ok=True)
    for i in range(1, num_images + 1):
        with open(os.path.join(work_dir, f"P{i}.png"), "wb") as fp:
            fp.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 128)
    copy_text = (
        "<<<COPY_FORMAT:3>>>\n"
        "<<<XHS_START>>>\n"
        "安吉两天一夜团建方案｜包栋民宿＋森林徒步全攻略\n"
        "公司团建不知道去哪儿？这套安吉两天一夜攻略直接抄作业，含住宿餐饮与活动安排！\n"
        "<<<XHS_END>>>\n"
    )
    with open(os.path.join(work_dir, "文案.txt"), "w", encoding="utf-8") as fp:
        fp.write(copy_text)
    return work_dir


class TestDSHAsyncWriteLatency(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="gallery_async_write_test_")
        self.shelf_dir = os.path.join(self.test_dir, "安吉成品")
        os.makedirs(self.shelf_dir, exist_ok=True)
        self.work_id = "20261209_安吉测试作品_001"
        self.work_dir = _make_sample_work(self.shelf_dir, self.work_id, num_images=2)

        # 避免写全局数据中心日志污染工作台真实日志
        self._orig_usage_log_fn = ogs._get_device_usage_log_file
        ogs._get_device_usage_log_file = lambda _root: os.path.join(self.test_dir, "device-usage-log.csv")

        self._orig_scanner = OnlineGalleryHandler.scanner
        self._orig_bridge = OnlineGalleryHandler.bridge
        self._orig_managed = OnlineGalleryHandler.managed

        self.scanner = WorkScanner(self.test_dir, library_profile="legacy", enable_legacy_writes=False)
        self.scanner.scan(force=True)

        OnlineGalleryHandler.scanner = self.scanner
        OnlineGalleryHandler.bridge = None
        OnlineGalleryHandler.managed = None

        class _TestServer(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.server = _TestServer(("127.0.0.1", 0), OnlineGalleryHandler)
        self.port = self.server.server_address[1]
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

    def tearDown(self):
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception:
            pass
        # 等待可能正在跑的后台扫描收尾，防止删除临时目录报占用
        deadline = time.time() + 5.0
        while self.scanner._scan_refreshing and time.time() < deadline:
            time.sleep(0.05)
        OnlineGalleryHandler.scanner = self._orig_scanner
        OnlineGalleryHandler.bridge = self._orig_bridge
        OnlineGalleryHandler.managed = self._orig_managed
        ogs._get_device_usage_log_file = self._orig_usage_log_fn
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _request(self, method: str, path: str, body: dict = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Accept-Encoding": "identity"}
        raw = None
        if body is not None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
            headers["Content-Length"] = str(len(raw))
        t0 = time.perf_counter()
        conn.request(method, path, body=raw, headers=headers)
        resp = conn.getresponse()
        data = resp.read().decode("utf-8", errors="replace")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        conn.close()
        return resp.status, json.loads(data), elapsed_ms

    def test_categories_and_use_work_do_not_block_on_scanner_lock(self):
        lock_acquired = threading.Event()
        release_lock = threading.Event()

        def _hold_lock():
            with self.scanner._lock:
                lock_acquired.set()
                release_lock.wait(timeout=3.0)

        holder = threading.Thread(target=_hold_lock, daemon=True)
        holder.start()
        self.assertTrue(lock_acquired.wait(timeout=2.0))

        try:
            # 1. 先作废 stage 缓存与 wire 缓存，再请求 categories，仍不得抢 self._lock
            self.scanner.invalidate_stage_cache()
            st_cat, cat_json, cat_ms = self._request("GET", "/api/online/categories")
            self.assertEqual(st_cat, 200)
            self.assertTrue(cat_json.get("ok"))
            self.assertLess(cat_ms, 200.0, f"/api/online/categories took {cat_ms:.1f}ms while _lock held")

            # 2. 持锁期间调用 POST /api/online/use-work 必须 <200ms 秒回
            st_use, use_json, use_ms = self._request("POST", "/api/online/use-work", {
                "workId": self.work_id,
                "device": "Redmi K60 Test",
                "platform": "小红书3",
                "versionTag": "小红书3",
            })
            self.assertEqual(st_use, 200)
            self.assertTrue(use_json.get("ok"))
            self.assertEqual(use_json.get("useCount"), 1)
            self.assertLess(use_ms, 200.0, f"/api/online/use-work took {use_ms:.1f}ms while _lock held")

            # 3. 紧接着读取 /api/online/works 立即可见 useCount == 1，且磁盘 作品标签.json 已落盘
            st_works, works_json, works_ms = self._request("GET", "/api/online/works")
            self.assertEqual(st_works, 200)
            self.assertLess(works_ms, 200.0)
            matched = [w for w in works_json.get("works", []) if w.get("id") == self.work_id]
            self.assertEqual(len(matched), 1)
            self.assertEqual(matched[0].get("useCount"), 1)

            tag_file = os.path.join(self.work_dir, "作品标签.json")
            self.assertTrue(os.path.isfile(tag_file))
            with open(tag_file, "r", encoding="utf-8") as fp:
                tag_data = json.load(fp)
            self.assertEqual(tag_data["distribution"]["useCount"], 1)
        finally:
            release_lock.set()
            holder.join(timeout=2.0)

    def test_pending_force_rescan_prevents_stale_scan_rollback(self):
        scan_started = threading.Event()
        allow_scan_finish = threading.Event()
        orig_inspect = self.scanner._inspect_work_dir
        call_counter = {"n": 0}

        def _slow_first_inspect(*args, **kwargs):
            call_counter["n"] += 1
            if call_counter["n"] == 1:
                scan_started.set()
                allow_scan_finish.wait(timeout=3.0)
            return orig_inspect(*args, **kwargs)

        self.scanner._inspect_work_dir = _slow_first_inspect
        try:
            # 触发后台扫描，并在其读取出旧磁盘状态时卡住
            self.assertTrue(self.scanner._schedule_background_scan(force=True))
            self.assertTrue(scan_started.wait(timeout=2.0))

            # 在首轮扫描完成前写入 useCount=1：应标记 _scan_pending_force=True
            st_use, use_json, use_ms = self._request("POST", "/api/online/use-work", {
                "workId": self.work_id,
                "device": "Redmi K60 Race",
                "platform": "抖音",
                "versionTag": "抖音",
            })
            self.assertEqual(st_use, 200)
            self.assertTrue(use_json.get("ok"))
            self.assertLess(use_ms, 200.0)
            self.assertTrue(self.scanner._scan_pending_force)

            # 放行首轮扫描，等待合并续扫完成
            allow_scan_finish.set()
            deadline = time.time() + 5.0
            while (self.scanner._scan_refreshing or self.scanner._scan_pending_force) and time.time() < deadline:
                time.sleep(0.02)
            self.assertFalse(self.scanner._scan_refreshing)

            st_works, works_json, _ = self._request("GET", "/api/online/works")
            self.assertEqual(st_works, 200)
            matched = [w for w in works_json.get("works", []) if w.get("id") == self.work_id]
            self.assertEqual(len(matched), 1)
            self.assertEqual(matched[0].get("useCount"), 1)
        finally:
            allow_scan_finish.set()
            self.scanner._inspect_work_dir = orig_inspect

    def test_reset_delete_restore_and_delete_image_fast_under_slow_scan(self):
        # 1. 先标记使用 1 次，并在持锁期间测 delete-image (<200ms)
        st_u, _, ms_u = self._request("POST", "/api/online/use-work", {
            "workId": self.work_id,
            "device": "Redmi K60",
            "platform": "小红书",
        })
        self.assertEqual(st_u, 200)
        self.assertLess(ms_u, 200.0)

        # 等待前一轮后台扫结束再持锁模拟慢扫描
        deadline = time.time() + 3.0
        while self.scanner._scan_refreshing and time.time() < deadline:
            time.sleep(0.02)

        lock_held = threading.Event()
        release_lock = threading.Event()

        def _hold():
            with self.scanner._lock:
                lock_held.set()
                release_lock.wait(timeout=3.0)

        t = threading.Thread(target=_hold, daemon=True)
        t.start()
        self.assertTrue(lock_held.wait(timeout=2.0))
        try:
            # delete-image
            st_di, di_json, ms_di = self._request("POST", "/api/online/delete-image", {
                "workId": self.work_id,
                "image": "P2.png",
                "device": "Redmi K60",
            })
            self.assertEqual(st_di, 200)
            self.assertTrue(di_json.get("ok"), di_json)
            self.assertLess(ms_di, 200.0)
            self.assertEqual(len(di_json.get("remainingImages", [])), 1)

            # reset-work
            st_rs, rs_json, ms_rs = self._request("POST", "/api/online/reset-work", {
                "workId": self.work_id,
            })
            self.assertEqual(st_rs, 200)
            self.assertTrue(rs_json.get("ok"), rs_json)
            self.assertEqual(rs_json.get("useCount"), 0)
            self.assertLess(ms_rs, 200.0)

            # delete-work (没用过 -> 移入 _垃圾作品样本)
            st_del, del_json, ms_del = self._request("POST", "/api/online/delete-work", {
                "workId": self.work_id,
                "device": "Redmi K60",
                "remark": "测试下架",
            })
            self.assertEqual(st_del, 200)
            self.assertTrue(del_json.get("ok"), del_json)
            self.assertLess(ms_del, 200.0)
            self.assertEqual(del_json.get("remainingWorks"), 0)

            # restore
            st_res, res_json, ms_res = self._request("POST", "/api/online/restore", {
                "workId": self.work_id,
                "device": "Redmi K60",
            })
            self.assertEqual(st_res, 200)
            self.assertTrue(res_json.get("ok"), res_json)
            self.assertLess(ms_res, 200.0)

            # 恢复后立即可在 /api/online/works 查到
            st_w, w_json, _ = self._request("GET", "/api/online/works")
            self.assertEqual(st_w, 200)
            self.assertEqual(len([w for w in w_json.get("works", []) if w.get("id") == self.work_id]), 1)
        finally:
            release_lock.set()
            t.join(timeout=2.0)


if __name__ == "__main__":
    unittest.main()
