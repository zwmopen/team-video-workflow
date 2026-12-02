# -*- coding: utf-8 -*-
"""Comprehensive tests for V19 Desktop 4-Tab Admin Console & Backend Enforcement."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from cryptography.hazmat.primitives.asymmetric import ec
import admin_console
import gallery_settings
import online_gallery_service as svc
from remote_catalog_bridge import jwk_from_public_key, sign_es256_p1363


PNG_1PX = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00"
    b"\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _MockPhoneV2Server:
    def __init__(self):
        self.tasks = {}
        self.files = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                if self.path == "/v2/tasks":
                    tid = body["taskId"]
                    outer.tasks[tid] = {"meta": body, "committed": False, "cancelled": False}
                    self.send_response(201)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                    return
                if self.path.endswith("/commit"):
                    tid = self.path.split("/")[3]
                    outer.tasks[tid]["committed"] = True
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                    return
                if self.path.endswith("/cancel"):
                    tid = self.path.split("/")[3]
                    if tid in outer.tasks:
                        outer.tasks[tid]["cancelled"] = True
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'{"ok":true}')
                    return
                self.send_response(404)
                self.end_headers()

            def do_PUT(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length)
                tid = self.path.split("/")[3]
                idx = self.path.split("/")[5]
                outer.files[(tid, idx)] = {
                    "bytes": raw,
                    "sha256": self.headers.get("X-File-Sha256"),
                    "name": self.headers.get("X-File-Name"),
                }
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class TestAdminConsoleEndToEnd(unittest.TestCase):
    def test_permissions_alias_transfer_logs_settings_and_backup(self):
        key = ec.generate_private_key(ec.SECP256R1())
        pub_jwk = jwk_from_public_key(key.public_key())
        device_id = "phone_v19_001"
        phone_srv = _MockPhoneV2Server()

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            app_dir = tmp_path / "appdata"
            lib_root = tmp_path / "library"
            cat_dir = lib_root / "旅行" / "作品A"
            cat_dir.mkdir(parents=True, exist_ok=True)
            (cat_dir / "P1.png").write_bytes(PNG_1PX)
            (cat_dir / "文案.txt").write_text("一段保密文案正文不应出现在日志导出或设置备份里", encoding="utf-8")
            recv_dir = tmp_path / "recv"
            recv_dir.mkdir()
            auth_file = app_dir / "authorized-devices.json"
            startup_lnk = tmp_path / "Startup" / "DSH-OnlineGallery-AutoStart.lnk"
            pause_flag = tmp_path / "pause.flag"

            class TestHandler(svc.OnlineGalleryHandler):
                managed = {
                    "root": str(lib_root),
                    "port": 45849,
                    "access": "approval",
                    "profile": "folders",
                    "processing": False,
                    "auto_live": False,
                    "remote_bridge": False,
                    "legacy_writes": True,
                    "library_enabled": True,
                    "device_name": "测试主电脑",
                    "receive_dir": str(recv_dir),
                    "autostart": False,
                    "keep_alive": False,
                }
                lan_members = {}
                lan_nonces = {}
                _event_log_instance = None
                _transfer_mgr_instance = None

                def _is_managed_lan_client(self):
                    return self.headers.get("X-Sim-Lan") == "1"

            TestHandler.scanner = svc.WorkScanner(
                str(lib_root),
                library_profile="generic",
                enable_legacy_writes=True,
                enable_source_compare=True,
            )
            TestHandler.scanner.scan(force=True)
            work_id = TestHandler.scanner.scan()[0]["id"]

            fake_phone = [{
                "deviceId": device_id,
                "name": "小米 15",
                "ip": "127.0.0.1",
                "port": phone_srv.port,
                "online": True,
                "lastSeen": "2026-11-30 22:00:00",
            }]

            with (
                patch.object(gallery_settings, "APP_DIR", app_dir),
                patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
                patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
                patch.object(admin_console, "_startup_link_path", return_value=startup_lnk),
                patch.object(admin_console, "_default_pause_flag", return_value=pause_flag),
                patch.object(TestHandler.phone_cache, "get", return_value=fake_phone),
                patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs"), "DSH_GALLERY_STAGING_DIR": str(app_dir / "staging")}),
            ):
                gallery_settings.save_settings(dict(TestHandler.managed))
                with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
                    t = threading.Thread(target=server.serve_forever, daemon=True)
                    t.start()
                    base = f"http://127.0.0.1:{server.server_port}"

                    def http_call(path, method="GET", data=None, headers=None):
                        raw = json.dumps(data).encode("utf-8") if isinstance(data, dict) else data
                        req = urllib.request.Request(base + path, data=raw, method=method, headers=headers or {})
                        if isinstance(data, dict):
                            req.add_header("Content-Type", "application/json")
                        try:
                            with urllib.request.urlopen(req, timeout=5) as resp:
                                return resp.status, dict(resp.headers), resp.read()
                        except urllib.error.HTTPError as err:
                            return err.code, dict(err.headers), err.read()

                    def signed_lan(path, method="GET", body_dict=None):
                        import uuid
                        raw = json.dumps(body_dict).encode("utf-8") if body_dict is not None else None
                        proof = {
                            "method": method,
                            "deviceId": device_id,
                            "nonce": str(uuid.uuid4()),
                            "time": int(time.time() * 1000),
                            "targetHash": hashlib.sha256(path.encode()).hexdigest(),
                        }
                        if raw is not None:
                            proof["bodyHash"] = hashlib.sha256(raw).hexdigest()
                        hdrs = {
                            "Host": "lan-client",
                            "X-Sim-Lan": "1",
                            "X-Album-Device": device_id,
                            "X-Album-Nonce": proof["nonce"],
                            "X-Album-Time": str(proof["time"]),
                            "X-Album-Signature": sign_es256_p1363(key, proof),
                        }
                        return http_call(path, method=method, data=raw, headers=hdrs)

                    try:
                        # 1. Admin HTML & embedded CSP
                        st, hdrs, html_bytes = http_call("/admin?embedded=1")
                        self.assertEqual(st, 200)
                        html_txt = html_bytes.decode("utf-8")
                        self.assertIn("工作相册", html_txt)
                        self.assertIn("http://127.0.0.1:4300", hdrs.get("Content-Security-Policy", ""))
                        m = re.search(r'const CSRF_TOKEN = "([^"]+)"', html_txt)
                        self.assertIsNotNone(m)
                        csrf = m.group(1)
                        adm_hdr = {"X-CSRF-Token": csrf}

                        # Missing CSRF rejected
                        st_no_csrf, _, _ = http_call(f"/api/admin/devices/{device_id}/permission", "POST", {"permission": "ro"}, {})
                        self.assertEqual(st_no_csrf, 403)

                        # 2. Idempotent request-access counting
                        req_payload = {"deviceId": device_id, "deviceName": "小米 15", "signingPublicKey": pub_jwk, "requestId": "req-1"}
                        st_r1, _, _ = http_call("/api/online/request-access", "POST", req_payload, {"Host": "lan-client", "X-Sim-Lan": "1"})
                        self.assertEqual(st_r1, 403)
                        # Retry same requestId must NOT increment pendingCount
                        http_call("/api/online/request-access", "POST", req_payload, {"Host": "lan-client", "X-Sim-Lan": "1"})
                        st_d1, _, b_d1 = http_call("/api/admin/devices")
                        self.assertEqual(st_d1, 200)
                        dev1 = json.loads(b_d1)["devices"][0]
                        self.assertEqual(dev1["pendingCount"], 1)
                        self.assertEqual(dev1["permission"], "banned")

                        # Second distinct request increments to 2
                        http_call("/api/online/request-access", "POST", {**req_payload, "requestId": "req-2"}, {"Host": "lan-client", "X-Sim-Lan": "1"})
                        dev2 = json.loads(http_call("/api/admin/devices")[2])["devices"][0]
                        self.assertEqual(dev2["pendingCount"], 2)

                        # Default-banned/unapproved phone cannot read categories
                        self.assertEqual(signed_lan("/api/online/categories")[0], 403)

                        # 3. Set Read-Only ("ro"): clears pendingCount, allows GET, denies POST write (reset & delete & use)
                        st_p, _, _ = http_call(f"/api/admin/devices/{device_id}/permission", "POST", {"permission": "ro"}, adm_hdr)
                        self.assertEqual(st_p, 200)
                        dev3 = json.loads(http_call("/api/admin/devices")[2])["devices"][0]
                        self.assertEqual(dev3["pendingCount"], 0)
                        self.assertEqual(dev3["permission"], "ro")

                        self.assertEqual(signed_lan("/api/online/categories")[0], 200)
                        st_ro_write, _, b_ro_write = signed_lan("/api/online/reset-work", "POST", {"workId": work_id})
                        self.assertEqual(st_ro_write, 403)
                        self.assertEqual(json.loads(b_ro_write)["code"], "device_readonly")
                        st_ro_del, _, b_ro_del = signed_lan("/api/online/delete-work", "POST", {"workId": work_id})
                        self.assertEqual(st_ro_del, 403)
                        self.assertEqual(json.loads(b_ro_del)["code"], "device_readonly")
                        st_ro_use, _, b_ro_use = signed_lan("/api/online/use-work", "POST", {"workId": work_id, "platform": "小红书"})
                        self.assertEqual(st_ro_use, 403)
                        self.assertEqual(json.loads(b_ro_use)["code"], "device_readonly")

                        # 4. Set Read-Write ("rw"): T12 cross-device use-work + reset-work + T11 delete-work & idempotency & restore
                        http_call(f"/api/admin/devices/{device_id}/permission", "POST", {"permission": "rw"}, adm_hdr)
                        st_use, _, b_use = signed_lan("/api/online/use-work", "POST", {
                            "workId": work_id, "device": "iPhone A", "platform": "小红书", "versionTag": "小红书1"
                        })
                        self.assertEqual(st_use, 200)
                        self.assertTrue(json.loads(b_use)["ok"])
                        self.assertEqual(json.loads(b_use)["useCount"], 1)
                        works_after_use = json.loads(signed_lan("/api/online/works")[2])["works"]
                        self.assertEqual(works_after_use[0]["useCount"], 1)
                        self.assertIn("小红书1", works_after_use[0]["dispatchedVersions"])
                        self.assertEqual(signed_lan("/api/online/reset-work", "POST", {"workId": work_id})[0], 200)
                        works_after_reset = json.loads(signed_lan("/api/online/works")[2])["works"]
                        self.assertEqual(works_after_reset[0]["useCount"], 0)

                        # T11: delete-work in folders+legacy_writes mode -> moves to _垃圾作品样本 + idempotent retry + recycle & restore
                        st_del, _, b_del = signed_lan("/api/online/delete-work", "POST", {"workId": work_id, "remark": "t11-smoke"})
                        self.assertEqual(st_del, 200)
                        d_del = json.loads(b_del)
                        self.assertTrue(d_del["ok"])
                        self.assertEqual(d_del["action"], "garbage_deleted")
                        self.assertFalse(cat_dir.exists())
                        trash_dir = lib_root / "_垃圾作品样本" / "作品A"
                        self.assertTrue(trash_dir.is_dir())
                        qtag = json.loads((trash_dir / "quality_tag.json").read_text(encoding="utf-8"))
                        self.assertEqual(qtag.get("original_work_id"), work_id)
                        self.assertEqual(qtag.get("original_path"), str(cat_dir))

                        # Idempotent second delete-work must return ok:True alreadyArchived:True
                        st_del2, _, b_del2 = signed_lan("/api/online/delete-work", "POST", {"workId": work_id})
                        self.assertEqual(st_del2, 200)
                        self.assertTrue(json.loads(b_del2)["ok"])
                        self.assertTrue(json.loads(b_del2).get("alreadyArchived"))

                        # Recycle tab lists it & restore returns it to 旅行/作品A
                        st_rec, _, b_rec = signed_lan("/api/online/recycle?tab=garbage&refresh=1")
                        self.assertEqual(st_rec, 200)
                        self.assertEqual(json.loads(b_rec)["total"], 1)
                        st_res, _, b_res = signed_lan("/api/online/restore", "POST", {"workId": work_id})
                        self.assertEqual(st_res, 200)
                        self.assertTrue(json.loads(b_res)["ok"])
                        self.assertTrue(cat_dir.is_dir())
                        self.assertFalse(trash_dir.exists())

                        # 5. Set Banned ("banned"): rejects categories and enroll
                        http_call(f"/api/admin/devices/{device_id}/permission", "POST", {"permission": "banned"}, adm_hdr)
                        self.assertEqual(signed_lan("/api/online/categories")[0], 403)
                        self.assertEqual(signed_lan("/api/online/reset-work", "POST", {"workId": work_id})[0], 403)

                        # 6. Alias rename & clear
                        http_call(f"/api/admin/devices/{device_id}/alias", "POST", {"alias": "主力测试机"}, adm_hdr)
                        dev4 = json.loads(http_call("/api/admin/devices")[2])["devices"][0]
                        self.assertEqual(dev4["displayName"], "主力测试机")
                        self.assertEqual(dev4["originalName"], "小米 15")
                        http_call(f"/api/admin/devices/{device_id}/alias", "POST", {"alias": ""}, adm_hdr)
                        dev5 = json.loads(http_call("/api/admin/devices")[2])["devices"][0]
                        self.assertEqual(dev5["displayName"], "小米 15")

                        # 7. Real File Transfer over Protocol V2 to mock phone
                        payload_bytes = b"hello-v19-transfer-data"
                        st_tx, _, b_tx = http_call("/api/admin/transfers/send", "POST", {
                            "targetIds": [device_id],
                            "channel": "LAN",
                            "files": [{"name": "demo.txt", "relName": "sub/demo.txt", "size": len(payload_bytes), "dataB64": base64.b64encode(payload_bytes).decode("ascii")}],
                        }, adm_hdr)
                        self.assertEqual(st_tx, 200)
                        tid = json.loads(b_tx)["task"]["taskId"]
                        for _ in range(30):
                            tasks = json.loads(http_call("/api/admin/transfers")[2])["tasks"]
                            cur = next(x for x in tasks if x["taskId"] == tid)
                            if cur["status"] in ("completed", "failed"):
                                break
                            time.sleep(0.05)
                        self.assertEqual(cur["status"], "completed")
                        self.assertEqual(cur["progressPct"], 100)
                        self.assertTrue(any(v["committed"] for v in phone_srv.tasks.values()))
                        received = list(phone_srv.files.values())[0]
                        self.assertEqual(received["bytes"], payload_bytes)
                        self.assertEqual(received["sha256"], hashlib.sha256(payload_bytes).hexdigest())

                        # 8. Turn off library_enabled: library read blocked, file transfer still succeeds!
                        http_call(f"/api/admin/devices/{device_id}/permission", "POST", {"permission": "rw"}, adm_hdr)
                        http_call("/api/admin/settings", "POST", {"library_enabled": False}, adm_hdr)
                        st_lib_off, _, b_lib_off = signed_lan("/api/online/categories")
                        self.assertEqual(st_lib_off, 403)
                        self.assertEqual(json.loads(b_lib_off)["code"], "library_disabled")
                        st_tx2, _, _ = http_call("/api/admin/transfers/send", "POST", {
                            "targetIds": [device_id],
                            "channel": "LAN",
                            "files": [{"name": "ok.txt", "relName": "ok.txt", "size": 2, "dataB64": base64.b64encode(b"ok").decode()}],
                        }, adm_hdr)
                        self.assertEqual(st_tx2, 200)

                        # Unconfigured remote_bridge refused
                        st_rem, _, _ = http_call("/api/admin/settings", "POST", {"remote_bridge": True}, adm_hdr)
                        self.assertEqual(st_rem, 400)

                        # Keep-alive toggle writes real flag
                        http_call("/api/admin/settings", "POST", {"keep_alive": True}, adm_hdr)
                        self.assertEqual(pause_flag.read_text(encoding="utf-8"), "off")

                        # 9. Logs exclude copy text & redact tokens
                        TestHandler._admin_event_log().record("runtime", "auth failed token=secret12345", status="失败")
                        log_export = json.loads(http_call("/api/admin/logs/export")[2])
                        log_dump = json.dumps(log_export, ensure_ascii=False)
                        self.assertNotIn("secret12345", log_dump)
                        self.assertIn("[REDACTED]", log_dump)
                        self.assertNotIn("保密文案正文", log_dump)

                        # 10. Backup export excludes logs/history/media; tamper rejected; cross-host safe
                        backup = json.loads(http_call("/api/admin/backup/export", "POST", {}, adm_hdr)[2])["backup"]
                        b_dump = json.dumps(backup, ensure_ascii=False)
                        self.assertNotIn("events", backup)
                        self.assertNotIn("tasks", backup)
                        self.assertNotIn("保密文案正文", b_dump)

                        tampered = dict(backup)
                        tampered["settings"] = {**backup["settings"], "device_name": "被篡改"}
                        st_tamp, _, _ = http_call("/api/admin/backup/import", "POST", {"preview": True, "backup": tampered}, adm_hdr)
                        self.assertEqual(st_tamp, 400)

                        # Valid preview + cross-host check
                        cross = dict(backup)
                        cross.pop("sha256", None)
                        cross["sourceHostId"] = "other_pc_9999"
                        cross["settings"] = {**backup["settings"], "remote_bridge": True}
                        cross["sha256"] = hashlib.sha256(json.dumps(cross, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                        pv_cross = json.loads(http_call("/api/admin/backup/import", "POST", {"preview": True, "backup": cross}, adm_hdr)[2])
                        self.assertFalse(pv_cross["sameHost"])
                        app_cross = json.loads(http_call("/api/admin/backup/import", "POST", {"apply": True, "backup": cross}, adm_hdr)[2])
                        self.assertFalse(app_cross["appliedSettings"]["remote_bridge"])
                        # Cross-host auth reset to unconfirmed
                        self.assertEqual(json.loads(auth_file.read_text(encoding="utf-8"))[device_id]["permission"], "unconfirmed")
                    finally:
                        server.shutdown()
                        server.server_close()
                        t.join(timeout=2)
        phone_srv.close()

    def test_permission_backward_compat_keeps_daily_devices_rw(self):
        """历史上自动放行的设备（allowed_at）升级后不能退回待确认。"""
        self.assertEqual(admin_console.normalize_permission({"allowed_at": 1700000000}), "rw")
        self.assertEqual(admin_console.normalize_permission({"approved_at": 1700000000}), "rw")
        self.assertEqual(admin_console.normalize_permission({"permission": "ro"}), "ro")
        self.assertEqual(admin_console.normalize_permission({"permission": "banned"}), "banned")
        self.assertEqual(admin_console.normalize_permission({"banned_at": 1700000000}), "banned")
        self.assertEqual(admin_console.normalize_permission({"allowed_at": 1700000000, "banned_at": 1700000000}), "banned")
        self.assertEqual(admin_console.normalize_permission({}), "banned")
        self.assertEqual(admin_console.normalize_permission(None), "banned")

    def test_large_nested_folder_transfer_preserves_hierarchy_and_splits_batches(self):
        """大目录直传自动打包为多个不超过上限的 ZIP 批次，保留完整子目录结构且全部提交落盘。"""
        import zipfile

        phone_srv = _MockPhoneV2Server()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            hr_dir = tmp_path / "行政HR资料"
            (hr_dir / "001.制度").mkdir(parents=True)
            (hr_dir / "002.方案" / "子目录").mkdir(parents=True)
            (hr_dir / "001.制度" / "制度A.pdf").write_bytes(b"%PDF-1.4-A-" + b"x" * 900)
            (hr_dir / "002.方案" / "子目录" / "方案B.pptx").write_bytes(b"PK-PPTX-B-" + b"y" * 900)
            (hr_dir / "HR产线资料库").mkdir()
            (hr_dir / "HR产线资料库" / "ignore.md").write_text("skip", encoding="utf-8")
            (hr_dir / "001.制度" / "~$lock.doc").write_text("lock", encoding="utf-8")

            log = admin_console.AdminEventLog(tmp_path / "events.jsonl")
            # Force 2 batches by setting max_zip_batch_bytes=1200
            mgr = admin_console.TransferQueueManager(
                log,
                tmp_path / "staging",
                max_zip_batch_bytes=1200,
                max_zip_batch_files=10,
            )
            specs = mgr.collect_local_file_specs(
                [str(hr_dir)],
                exclude_dirs=["HR产线资料库"],
            )
            rels = sorted(s["relName"] for s in specs)
            self.assertEqual(
                rels,
                ["行政HR资料/001.制度/制度A.pdf", "行政HR资料/002.方案/子目录/方案B.pptx"],
            )
            task = mgr.enqueue_transfer(
                [{"deviceId": "huawei_test", "displayName": "华为手机", "ip": "127.0.0.1", "port": phone_srv.port}],
                specs,
                channel="LAN",
                pack_zip=True,
            )
            tid = task["taskId"]
            for _ in range(60):
                cur = next(x for x in mgr.list_tasks() if x["taskId"] == tid)
                if cur["status"] in ("completed", "failed"):
                    break
                time.sleep(0.05)
            self.assertEqual(cur["status"], "completed", msg=cur.get("error"))
            self.assertEqual(cur["batchCount"], 2)
            self.assertEqual(len(phone_srv.tasks), 2)
            self.assertTrue(all(v["committed"] for v in phone_srv.tasks.values()))

            extracted_names = []
            for idx, fobj in enumerate(phone_srv.files.values()):
                zp = tmp_path / f"recv_{idx}.zip"
                zp.write_bytes(fobj["bytes"])
                with zipfile.ZipFile(zp, "r") as zf:
                    extracted_names.extend(zf.namelist())
            self.assertEqual(sorted(extracted_names), rels)
        phone_srv.close()


if __name__ == "__main__":
    unittest.main()
