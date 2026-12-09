# -*- coding: utf-8 -*-
"""
DSH-205: POST /api/online/open-work-folder 安全白名单与路由回归测试

覆盖场景：
1. 合法货架作品 workId -> 200 且调用 opener 打开精确目录；
2. 合法回收站（_已发送 / _垃圾作品样本）作品 workId -> 200 且调用 opener 打开精确目录；
3. 越界路径（库外目录/系统目录）-> 403 path_outside_root，不调用 opener；
4. 不存在 workId -> 404 folder_not_found，不调用 opener；
5. 非本机未授权请求 -> 403 device_approval_required；已授权只读(ro) LAN 设备 -> 200 放行。
"""

import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
HUB_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
SCRIPTS_DIR = os.path.join(HUB_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import online_gallery_service as ogs
from online_gallery_service import OnlineGalleryHandler, WorkScanner


def _make_sample_work(parent_dir: str, work_name: str) -> str:
    work_dir = os.path.join(parent_dir, work_name)
    os.makedirs(work_dir, exist_ok=True)
    with open(os.path.join(work_dir, "P1.png"), "wb") as fp:
        fp.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    copy_text = (
        "<<<COPY_FORMAT:3>>>\n"
        "<<<XHS_START>>>\n"
        "安吉团建测试标题\n"
        "这是一段长度超过三十个字符的合法测试文案内容，用于保证作品被扫描器正常识别。\n"
        "<<<XHS_END>>>\n"
    )
    with open(os.path.join(work_dir, "文案.txt"), "w", encoding="utf-8") as fp:
        fp.write(copy_text)
    return work_dir


class TestDSHOpenWorkFolder(unittest.TestCase):
    def setUp(self):
        self.parent_tmp = tempfile.mkdtemp(prefix="gallery_open_folder_test_")
        self.test_dir = os.path.join(self.parent_tmp, "成品库")
        self.outside_dir = os.path.join(self.parent_tmp, "库外敏感目录")
        os.makedirs(self.test_dir, exist_ok=True)
        os.makedirs(self.outside_dir, exist_ok=True)

        self.shelf_dir = os.path.join(self.test_dir, "安吉成品")
        os.makedirs(self.shelf_dir, exist_ok=True)
        self.work_id = "20261209_安吉测试打开文件夹_001"
        self.work_dir = _make_sample_work(self.shelf_dir, self.work_id)

        self.sent_dir = os.path.join(self.test_dir, ogs.SENT_FOLDER)
        os.makedirs(self.sent_dir, exist_ok=True)
        self.sent_work_id = "20261209_已发送测试作品_002"
        self.sent_work_dir = _make_sample_work(self.sent_dir, self.sent_work_id)

        self.opened_paths = []
        self._orig_opener = ogs._open_local_folder_in_explorer
        ogs._open_local_folder_in_explorer = lambda p: self.opened_paths.append(p)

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
        ogs._open_local_folder_in_explorer = self._orig_opener
        OnlineGalleryHandler.scanner = self._orig_scanner
        OnlineGalleryHandler.bridge = self._orig_bridge
        OnlineGalleryHandler.managed = self._orig_managed
        shutil.rmtree(self.parent_tmp, ignore_errors=True)

    def _post_open(self, payload: dict):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(raw)),
            "Accept-Encoding": "identity",
        }
        conn.request("POST", "/api/online/open-work-folder", body=raw, headers=headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
        conn.close()
        return resp.status, data

    def test_open_shelf_work_by_id(self):
        status, data = self._post_open({"workId": self.work_id, "path": self.work_dir})
        self.assertEqual(status, 200)
        self.assertTrue(data.get("ok"))
        self.assertEqual(os.path.realpath(data.get("path", "")), os.path.realpath(self.work_dir))
        self.assertEqual(len(self.opened_paths), 1)
        self.assertEqual(os.path.realpath(self.opened_paths[0]), os.path.realpath(self.work_dir))

    def test_open_recycle_stage_work_by_id(self):
        status, data = self._post_open({"workId": self.sent_work_id, "path": self.sent_work_dir})
        self.assertEqual(status, 200)
        self.assertTrue(data.get("ok"))
        self.assertEqual(len(self.opened_paths), 1)
        self.assertEqual(os.path.realpath(self.opened_paths[0]), os.path.realpath(self.sent_work_dir))

    def test_reject_outside_root_path(self):
        status, data = self._post_open({"workId": "", "path": self.outside_dir})
        self.assertEqual(status, 403)
        self.assertEqual(data.get("code"), "path_outside_root")
        self.assertEqual(self.opened_paths, [])

        win_sys = os.environ.get("SystemRoot", r"C:\Windows")
        if os.path.isdir(win_sys):
            status2, data2 = self._post_open({"workId": "", "path": win_sys})
            self.assertEqual(status2, 403)
            self.assertEqual(data2.get("code"), "path_outside_root")
            self.assertEqual(self.opened_paths, [])

    def test_non_existent_work_returns_404(self):
        status, data = self._post_open({"workId": "not_exist_work_999"})
        self.assertEqual(status, 404)
        self.assertEqual(data.get("code"), "folder_not_found")
        self.assertEqual(self.opened_paths, [])

    def test_lan_auth_blocks_unapproved_and_allows_approved_readonly(self):
        with mock.patch.object(OnlineGalleryHandler, "_local_admin_request", return_value=False), \
             mock.patch.object(OnlineGalleryHandler, "_is_trusted_lan_client", return_value=True), \
             mock.patch.object(OnlineGalleryHandler, "_approved_lan_request", return_value=False):
            status, data = self._post_open({"workId": self.work_id})
            self.assertEqual(status, 403)
            self.assertEqual(data.get("code"), "device_approval_required")
            self.assertEqual(self.opened_paths, [])

        def _fake_approved(handler_self, method, body=None):
            handler_self._lan_permission = "ro"
            return True

        with mock.patch.object(OnlineGalleryHandler, "_local_admin_request", return_value=False), \
             mock.patch.object(OnlineGalleryHandler, "_is_trusted_lan_client", return_value=True), \
             mock.patch.object(OnlineGalleryHandler, "_approved_lan_request", new=_fake_approved):
            status, data = self._post_open({"workId": self.work_id})
            self.assertEqual(status, 200)
            self.assertTrue(data.get("ok"))
            self.assertEqual(len(self.opened_paths), 1)


if __name__ == "__main__":
    unittest.main()
