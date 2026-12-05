# -*- coding: utf-8 -*-
"""Regression tests for WA-20261203-03, WA-20261203-11, WA-20261203-12, and Windows SendTo wiring."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import ec
from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import admin_console  # noqa: E402
import ai_image_editor as aie  # noqa: E402
import gallery_desktop  # noqa: E402
import gallery_settings  # noqa: E402
import online_gallery_service as svc  # noqa: E402
from remote_catalog_bridge import jwk_from_public_key, sign_es256_p1363  # noqa: E402


def _make_png(path: Path, color: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 80), color).save(path, format="PNG")
    return path


def test_ai_edit_two_consecutive_confirm_rounds_update_manifest_images(tmp_path: Path):
    """WA-20261203-03: Round 1 -> confirm -> Round 2 -> confirm updates manifest.json images & avoids stale V0."""
    work_dir = tmp_path / "shelf" / "TEST_WA20261203_ROUND2"
    p1 = _make_png(work_dir / "01.png", (200, 40, 40))
    _make_png(work_dir / "02.png", (40, 200, 40))
    manifest_path = work_dir / "manifest.json"
    manifest_path.write_text(json.dumps({
        "id": "W_R2",
        "title": "TEST_WA20261203_ROUND2",
        "images": ["01.png", {"filename": "02.png", "page": 2}],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    calls = []

    def fake_edit(src: Path, prompt: str, dest: Path, **_kw) -> Path:
        calls.append(src.name)
        return _make_png(dest, (30, 80, 210))

    mgr = aie.AiImageEditorManager(tmp_path / "state", edit_fn=fake_edit)

    # Round 1
    t1 = mgr.start_generate_task(
        work_id="W_R2", page_index=1, work_title="TEST_WA20261203_ROUND2",
        active_image_path=p1, prompt="第1轮去路人", device_name="Xiaomi-15",
    )
    for _ in range(40):
        st1 = mgr.get_task_status(t1["taskId"])
        if st1 and st1["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert st1["status"] == "done"
    assert calls[0] == "01.png"

    res1 = mgr.confirm_candidate(
        work_id="W_R2", page_index=1, candidate_id=st1["candidateId"],
        active_image_path=p1, expected_base_file="01.png", device_name="Xiaomi-15",
    )
    assert res1["newFile"] == "01（修改版1）.png"
    assert res1["revision"] == 1
    p1_v1 = work_dir / res1["newFile"]
    assert p1_v1.is_file() and not p1.exists()

    m1 = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert m1["images"][0] == "01（修改版1）.png"

    # Round 2 starting from V1 formal file (not stale V0)
    t2 = mgr.start_generate_task(
        work_id="W_R2", page_index=1, work_title="TEST_WA20261203_ROUND2",
        active_image_path=p1_v1, prompt="第2轮提亮人物", device_name="Xiaomi-15",
    )
    for _ in range(40):
        st2 = mgr.get_task_status(t2["taskId"])
        if st2 and st2["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert st2["status"] == "done"
    assert calls[1] == "01（修改版1）.png"

    res2 = mgr.confirm_candidate(
        work_id="W_R2", page_index=1, candidate_id=st2["candidateId"],
        active_image_path=p1_v1, expected_base_file="01（修改版1）.png", device_name="Xiaomi-15",
    )
    assert res2["newFile"] == "01（修改版2）.png"
    assert res2["revision"] == 2
    assert (work_dir / "01（修改版2）.png").is_file()
    assert not p1_v1.exists()
    m2 = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert m2["images"][0] == "01（修改版2）.png"


def test_http_remote_enroll_legacy_rw_reset_and_single_image_delete(tmp_path: Path):
    """WA-20261203-11 & WA-20261203-12 end-to-end HTTP checks on OnlineGalleryHandler."""
    app_dir = tmp_path / "appdata"
    lib_root = tmp_path / "library"
    work_dir = lib_root / "团建游戏成品" / "TEST_WA20261203_FIX"
    _make_png(work_dir / "01.png", (100, 100, 100))
    _make_png(work_dir / "02（修改版1）.png", (120, 120, 120))
    (work_dir / "文案.txt").write_text("回归测试文案内容，确保字数充足不被判为空壳作品。", encoding="utf-8")

    auth_file = app_dir / "authorized-devices.json"
    app_dir.mkdir(parents=True, exist_ok=True)
    legacy_dev_id = "android-eb65565332ffba46"
    auth_file.write_text(json.dumps({
        legacy_dev_id: {
            "device_name": "小米 15 (24129PN74C)",
            "permission": "rw",
            "approved_at": 1700000000,
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")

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
            "device_name": "测试主机",
            "receive_dir": str(tmp_path / "recv"),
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
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    works = TestHandler.scanner.scan(force=True)
    assert len(works) == 1
    work_id = works[0]["id"]
    assert len(works[0]["images"]) == 2

    priv_rw = ec.generate_private_key(ec.SECP256R1())
    jwk_rw = jwk_from_public_key(priv_rw.public_key())
    priv_new = ec.generate_private_key(ec.SECP256R1())
    jwk_new = jwk_from_public_key(priv_new.public_key())
    new_dev_id = "android-unapproved-guest"

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings(dict(TestHandler.managed))
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"

            def call(path, method="GET", body_dict=None, headers=None):
                raw = json.dumps(body_dict).encode("utf-8") if body_dict is not None else None
                req = urllib.request.Request(base + path, data=raw, method=method, headers=headers or {})
                if body_dict is not None:
                    req.add_header("Content-Type", "application/json")
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as err:
                    return err.code, json.loads(err.read().decode("utf-8"))

            def signed_call(path, dev_id, priv_key, body_dict):
                raw = json.dumps(body_dict).encode("utf-8")
                proof = {
                    "method": "POST",
                    "deviceId": dev_id,
                    "nonce": str(uuid.uuid4()),
                    "time": int(time.time() * 1000),
                    "targetHash": hashlib.sha256(path.encode("utf-8")).hexdigest(),
                    "bodyHash": hashlib.sha256(raw).hexdigest(),
                }
                hdrs = {
                    "Host": "lan-client",
                    "X-Sim-Lan": "1",
                    "X-Album-Device": dev_id,
                    "X-Album-Nonce": proof["nonce"],
                    "X-Album-Time": str(proof["time"]),
                    "X-Album-Signature": sign_es256_p1363(priv_key, proof),
                    "Content-Type": "application/json",
                }
                req = urllib.request.Request(base + path, data=raw, method="POST", headers=hdrs)
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as err:
                    return err.code, json.loads(err.read().decode("utf-8"))

            try:
                # 1) Legacy rw device enrolling with new signing key MUST stay rw (not banned!)
                st, res = call("/api/online/remote-enroll", "POST", {
                    "deviceId": legacy_dev_id,
                    "deviceName": "小米 15",
                    "publicKey": jwk_rw,
                    "signingPublicKey": jwk_rw,
                }, headers={"X-Sim-Lan": "1"})
                assert st == 200 and res.get("localApproved") is True and res.get("permission") == "rw", res

                # 2) New unknown device enrolling remains banned -> reset-work gets 403 device_approval_required
                st_new, res_new = call("/api/online/remote-enroll", "POST", {
                    "deviceId": new_dev_id,
                    "deviceName": "陌生同事手机",
                    "publicKey": jwk_new,
                    "signingPublicKey": jwk_new,
                }, headers={"X-Sim-Lan": "1"})
                assert st_new == 403 and res_new.get("code") == "approval_pending", res_new

                st_deny, res_deny = signed_call("/api/online/reset-work", new_dev_id, priv_new, {
                    "workId": work_id, "device": "陌生同事手机"
                })
                assert st_deny == 403 and res_deny.get("code") == "device_approval_required", (st_deny, res_deny)

                # 3) Legacy rw device can sign reset-work cleanly without device_approval_required
                st_rst, res_rst = signed_call("/api/online/reset-work", legacy_dev_id, priv_rw, {
                    "workId": work_id, "device": "小米 15"
                })
                assert st_rst == 200 and res_rst.get("ok") is True, (st_rst, res_rst)

                # 4) Delete missing image returns refreshed remainingImages
                st_miss, res_miss = signed_call("/api/online/delete-image", legacy_dev_id, priv_rw, {
                    "workId": work_id, "image": "stale_v0.png", "device": "小米 15"
                })
                assert st_miss == 200 and res_miss.get("ok") is False
                assert "不存在" in res_miss.get("error", "")
                assert len(res_miss.get("remainingImages", [])) == 2

                # 5) Delete nested outputs/ image succeeds and returns remaining 1 image
                target_rel = works[0]["images"][1]
                st_del, res_del = signed_call("/api/online/delete-image", legacy_dev_id, priv_rw, {
                    "workId": work_id, "image": target_rel, "device": "小米 15"
                })
                assert st_del == 200 and res_del.get("ok") is True, res_del
                assert res_del.get("remainingImages") == [works[0]["images"][0]]
            finally:
                server.shutdown()


def test_gallery_desktop_send_to_helpers():
    """Windows P0 Phase 1: SendTo target filtering and dispatch payload contract."""
    fake_devices = {
        "ok": True,
        "devices": [
            {"deviceId": "dev-1", "displayName": "小米 15", "online": True, "permission": "rw"},
            {"deviceId": "dev-2", "displayName": "离线机", "online": False, "permission": "rw"},
        ],
    }

    class _FakeResp:
        def __init__(self, raw_bytes):
            self._raw = raw_bytes if isinstance(raw_bytes, bytes) else json.dumps(raw_bytes).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    seen = []

    def fake_open(req_or_url, timeout=8):
        seen.append(req_or_url)
        if isinstance(req_or_url, str) and "/api/admin/devices" in req_or_url:
            return _FakeResp(fake_devices)
        if isinstance(req_or_url, str) and ("/admin" in req_or_url or "/device-permissions" in req_or_url):
            return _FakeResp(b'<script>const CSRF_TOKEN = "tok_abc123";</script>')
        return _FakeResp({"ok": True, "task": {"taskId": "t1"}})

    with patch.object(gallery_desktop.LOOPBACK_HTTP, "open", side_effect=fake_open):
        online = gallery_desktop.fetch_online_send_targets(45835, refresh=True)
        assert [d["deviceId"] for d in online] == ["dev-1"]
        res = gallery_desktop.dispatch_send_to_transfer(45835, ["dev-1"], ["C:/tmp/a.png"])
        assert res["ok"] is True and res["task"]["taskId"] == "t1"
        post_req = seen[2]
        assert post_req.headers.get("X-csrf-token") == "tok_abc123"
        sent_body = json.loads(post_req.data.decode("utf-8"))
        assert sent_body == {"targetIds": ["dev-1"], "paths": ["C:/tmp/a.png"], "channel": "LAN"}



def test_http_key_mismatch_requires_explicit_admin_approval(tmp_path: Path):
    """Same deviceId presenting a new key must fail closed until localhost admin re-approves."""
    app_dir = tmp_path / "appdata"
    lib_root = tmp_path / "library"
    work_dir = lib_root / "团建游戏成品" / "TEST_WA20261203_MISMATCH"
    _make_png(work_dir / "01.png", (90, 100, 110))
    (work_dir / "文案.txt").write_text("密钥轮换隔离验证测试文案内容。", encoding="utf-8")

    priv_old = ec.generate_private_key(ec.SECP256R1())
    jwk_old = jwk_from_public_key(priv_old.public_key())
    priv_new = ec.generate_private_key(ec.SECP256R1())
    jwk_new = jwk_from_public_key(priv_new.public_key())
    dev_id = "android-mismatch-test"

    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = app_dir / "authorized-devices.json"
    auth_file.write_text(json.dumps({
        dev_id: {
            "device_name": "小米 15",
            "permission": "rw",
            "approved_at": 1700000000,
            "approval_key": json.dumps(jwk_old, sort_keys=True, separators=(",", ":")),
            "signing_public_key": jwk_old,
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    class TestHandler(svc.OnlineGalleryHandler):
        managed = {
            "root": str(lib_root),
            "port": 45850,
            "access": "approval",
            "profile": "folders",
            "processing": False,
            "auto_live": False,
            "remote_bridge": False,
            "legacy_writes": True,
            "library_enabled": True,
            "device_name": "测试主机",
            "receive_dir": str(tmp_path / "recv"),
            "autostart": False,
            "keep_alive": False,
        }
        lan_members = {}
        lan_nonces = {}
        _event_log_instance = None
        _transfer_mgr_instance = None

        def _is_managed_lan_client(self):
            return self.headers.get("X-Sim-Lan") == "1"

        def _is_loopback_client(self):
            return self.headers.get("X-Sim-Loopback") == "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    works = TestHandler.scanner.scan(force=True)
    work_id = works[0]["id"]

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings(dict(TestHandler.managed))
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) New key on existing rw deviceId must return 403 device_key_mismatch and keep old key intact
                req = urllib.request.Request(
                    base + "/api/online/remote-enroll",
                    data=json.dumps({
                        "deviceId": dev_id,
                        "deviceName": "小米 15",
                        "publicKey": jwk_new,
                        "signingPublicKey": jwk_new,
                    }).encode("utf-8"),
                    method="POST",
                    headers={"Content-Type": "application/json", "X-Sim-Lan": "1"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=5):
                        raise AssertionError("expected 403 device_key_mismatch")
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                    body = json.loads(err.read().decode("utf-8"))
                    assert body.get("code") == "device_key_mismatch", body

                saved = json.loads(auth_file.read_text(encoding="utf-8"))[dev_id]
                assert saved["signing_public_key"] == jwk_old
                assert saved.get("pending_signing_public_key") == jwk_new
                assert int(saved.get("pending_count", 0)) >= 1

                # 2) Signed write with the unapproved new key must still be blocked
                raw_rst = json.dumps({"workId": work_id, "device": "小米 15"}).encode("utf-8")
                proof = {
                    "method": "POST",
                    "deviceId": dev_id,
                    "nonce": str(uuid.uuid4()),
                    "time": int(time.time() * 1000),
                    "targetHash": hashlib.sha256(b"/api/online/reset-work").hexdigest(),
                    "bodyHash": hashlib.sha256(raw_rst).hexdigest(),
                }
                req_deny = urllib.request.Request(
                    base + "/api/online/reset-work",
                    data=raw_rst,
                    method="POST",
                    headers={
                        "Host": "lan-client",
                        "X-Sim-Lan": "1",
                        "X-Album-Device": dev_id,
                        "X-Album-Nonce": proof["nonce"],
                        "X-Album-Time": str(proof["time"]),
                        "X-Album-Signature": sign_es256_p1363(priv_new, proof),
                        "Content-Type": "application/json",
                    },
                )
                try:
                    with urllib.request.urlopen(req_deny, timeout=5):
                        raise AssertionError("expected 403 device_approval_required")
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                    assert json.loads(err.read().decode("utf-8")).get("code") == "device_approval_required"

                # 3) Localhost admin explicitly approves rw -> pending key promoted -> signed write succeeds
                with urllib.request.urlopen(
                    urllib.request.Request(base + "/admin", headers={"X-Sim-Loopback": "1"}), timeout=5
                ) as adm:
                    adm_html = adm.read().decode("utf-8")
                import re as _re
                m = _re.search(r'CSRF_TOKEN\s*=\s*"([^"]+)"', adm_html)
                assert m, "CSRF_TOKEN missing in /admin"
                req_adm = urllib.request.Request(
                    base + f"/api/admin/devices/{dev_id}/permission",
                    data=json.dumps({"permission": "rw"}).encode("utf-8"),
                    method="POST",
                    headers={
                        "Content-Type": "application/json",
                        "X-Sim-Loopback": "1",
                        "X-CSRF-Token": m.group(1),
                    },
                )
                with urllib.request.urlopen(req_adm, timeout=5) as resp_adm:
                    assert resp_adm.status == 200

                saved_after = json.loads(auth_file.read_text(encoding="utf-8"))[dev_id]
                assert saved_after["signing_public_key"] == jwk_new
                assert "pending_signing_public_key" not in saved_after

                proof2 = {
                    "method": "POST",
                    "deviceId": dev_id,
                    "nonce": str(uuid.uuid4()),
                    "time": int(time.time() * 1000),
                    "targetHash": hashlib.sha256(b"/api/online/reset-work").hexdigest(),
                    "bodyHash": hashlib.sha256(raw_rst).hexdigest(),
                }
                req_ok = urllib.request.Request(
                    base + "/api/online/reset-work",
                    data=raw_rst,
                    method="POST",
                    headers={
                        "Host": "lan-client",
                        "X-Sim-Lan": "1",
                        "X-Album-Device": dev_id,
                        "X-Album-Nonce": proof2["nonce"],
                        "X-Album-Time": str(proof2["time"]),
                        "X-Album-Signature": sign_es256_p1363(priv_new, proof2),
                        "Content-Type": "application/json",
                    },
                )
                with urllib.request.urlopen(req_ok, timeout=5) as resp_ok:
                    assert resp_ok.status == 200
                    assert json.loads(resp_ok.read().decode("utf-8")).get("ok") is True
            finally:
                server.shutdown()


def test_windows_context_menu_entries_filter_and_fallback():
    import gallery_desktop

    devices = [
        {"deviceId": "dev-off", "displayName": "OfflinePhone", "ip": "192.168.1.9", "online": False, "permission": "rw"},
        {"deviceId": "dev-ban", "displayName": "BannedPhone", "ip": "192.168.1.10", "online": True, "permission": "banned"},
        {"deviceId": "dev-b", "displayName": "小米15", "ip": "192.168.1.100", "online": True, "permission": "rw"},
        {"deviceId": "dev-a", "displayName": "华为Mate", "ip": "192.168.1.101", "online": True, "permission": "ro"},
    ]
    entries = gallery_desktop.build_windows_context_menu_entries(
        devices,
        python_exe=r"C:\py\pythonw.exe",
        script_path=r"C:\app\gallery_desktop.py",
        icon_path=r"C:\app\app.ico",
    )
    keys = [e["key"] for e in entries]
    assert len(entries) == 3
    assert entries[0]["muiverb"] == "● 华为Mate (192.168.1.101)"
    assert "--send-to-device \"dev-a\" \"%1\"" in entries[0]["command"]
    assert entries[1]["muiverb"] == "● 小米15 (192.168.1.100)"
    assert keys[-1] == "99_picker"
    assert entries[-1]["command_flags"] == 0x20
    assert entries[-1]["multiselect_model"] == "Player"

    empty_entries = gallery_desktop.build_windows_context_menu_entries(
        [d for d in devices if not d["online"] or d["permission"] == "banned"],
        python_exe=r"C:\py\pythonw.exe",
        script_path=r"C:\app\gallery_desktop.py",
        icon_path="",
    )
    assert [e["key"] for e in empty_entries] == ["01_empty", "99_picker"]
    assert "--send-to \"%1\"" in empty_entries[0]["command"]


def test_coalesce_send_to_paths_batches_concurrent_invocations():
    import tempfile
    import threading
    from pathlib import Path
    import gallery_desktop

    with tempfile.TemporaryDirectory() as td:
        qdir = Path(td)
        results = []
        barrier = threading.Barrier(3)

        def _worker(path_val):
            barrier.wait(timeout=3)
            res = gallery_desktop.coalesce_send_to_paths(
                "dev-phone-1",
                [path_val],
                queue_dir=qdir,
                wait_sec=0.25,
            )
            results.append(res)

        threads = [
            threading.Thread(target=_worker, args=(rf"D:\tmp\f{i}.jpg",))
            for i in range(3)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)

        non_none = [r for r in results if r is not None]
        assert len(non_none) == 1
        assert sorted(non_none[0]) == [r"D:\tmp\f0.jpg", r"D:\tmp\f1.jpg", r"D:\tmp\f2.jpg"]
        assert results.count(None) == 2


def test_direct_mode_blocks_banned_device_and_migrates_bare_legacy_android_id():
    import hashlib
    import json
    import tempfile
    import threading
    import time
    import urllib.error
    import urllib.request
    import uuid
    from http.server import ThreadingHTTPServer
    from pathlib import Path
    from unittest.mock import patch

    from cryptography.hazmat.primitives.asymmetric import ec
    import online_gallery_service as svc
    from remote_catalog_bridge import sign_es256_p1363

    def _gen():
        priv = ec.generate_private_key(ec.SECP256R1())
        return priv, jwk_from_public_key(priv.public_key())

    priv_banned, jwk_banned = _gen()
    priv_mig, jwk_mig = _gen()
    priv_new, jwk_new = _gen()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        lib = root / "lib"
        work_dir = lib / "杭州" / "已发送0次（抖音小红书可发）" / "测试作品_20261205"
        work_dir.mkdir(parents=True, exist_ok=True)
        (work_dir / "P1.jpg").write_bytes(b"\xff\xd8\xff\xd9")
        (work_dir / "文案.txt").write_text(
            "<<<XHS_START>>>\n杭州团建真实行程测试文案，包含足够字数以通过实质字数校验。\n<<<XHS_END>>>",
            encoding="utf-8",
        )
        auth_file = root / "authorized-devices.json"
        bare_legacy_id = "44cd3c06cff5aabb"
        prefixed_mig_id = f"android-{bare_legacy_id}"
        banned_id = "android-banned-dev-01"
        new_unknown_id = "android-unknown-dev-99"
        auth_file.write_text(
            json.dumps({
                bare_legacy_id: {"device_name": "Redmi Note 8", "permission": "rw", "approved_at": 1700000000},
                banned_id: {
                    "device_name": "Banned Phone",
                    "permission": "banned",
                    "approved_at": 0,
                    "approval_key": hashlib.sha256(json.dumps(jwk_banned, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                    "signing_public_key": jwk_banned,
                },
            }),
            encoding="utf-8",
        )

        class TestHandler(svc.OnlineGalleryHandler):
            managed = {
                "access": "direct",
                "profile": "folders",
                "legacy_writes": True,
                "processing": False,
                "auto_live": False,
                "library_enabled": True,
            }

            def _is_managed_lan_client(self):
                return self.headers.get("X-Sim-Lan") == "1" or bool(self.headers.get("X-Album-Device"))

        TestHandler.scanner = svc.WorkScanner(str(lib), enable_legacy_writes=True, enable_source_compare=True)
        TestHandler.scanner.scan(force=True)

        with patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)), \
             patch.dict("os.environ", {"DSH_GALLERY_LOG_DIR": str(root / "logs")}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                def call(path, method="GET", body_dict=None, dev_id=None, priv_key=None, sim_lan=True):
                    raw = json.dumps(body_dict).encode("utf-8") if body_dict is not None else None
                    hdrs = {"Host": "lan-client" if sim_lan else f"127.0.0.1:{server.server_port}"}
                    if sim_lan:
                        hdrs["X-Sim-Lan"] = "1"
                    if raw is not None:
                        hdrs["Content-Type"] = "application/json"
                    if dev_id and priv_key:
                        proof = {
                            "method": method,
                            "deviceId": dev_id,
                            "nonce": str(uuid.uuid4()),
                            "time": int(time.time() * 1000),
                            "targetHash": hashlib.sha256(path.encode("utf-8")).hexdigest(),
                        }
                        if raw is not None:
                            proof["bodyHash"] = hashlib.sha256(raw).hexdigest()
                        hdrs["X-Album-Device"] = dev_id
                        hdrs["X-Album-Nonce"] = proof["nonce"]
                        hdrs["X-Album-Time"] = str(proof["time"])
                        hdrs["X-Album-Signature"] = sign_es256_p1363(priv_key, proof)
                    req = urllib.request.Request(base + path, data=raw, method=method, headers=hdrs)
                    try:
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            return resp.status, json.loads(resp.read().decode("utf-8"))
                    except urllib.error.HTTPError as err:
                        return err.code, json.loads(err.read().decode("utf-8"))

                # 1) Even under access=="direct", an explicitly banned device CANNOT read works/categories (both LAN & USB loopback)
                for sim_lan in (True, False):
                    st_w, res_w = call("/api/online/works", dev_id=banned_id, priv_key=priv_banned, sim_lan=sim_lan)
                    assert st_w == 403 and res_w.get("code") == "device_approval_required", (sim_lan, st_w, res_w)
                    st_c, res_c = call("/api/online/categories", dev_id=banned_id, priv_key=priv_banned, sim_lan=sim_lan)
                    assert st_c == 403 and res_c.get("code") == "device_approval_required", (sim_lan, st_c, res_c)

                # 2) Bare legacy rw ID auto-migrates to android-<id> with permission=="rw" on remote-enroll
                st_m, res_m = call("/api/online/remote-enroll", "POST", {
                    "deviceId": prefixed_mig_id,
                    "deviceName": "Redmi Note 8",
                    "signingPublicKey": jwk_mig,
                })
                assert st_m == 200 and res_m.get("localApproved") is True and res_m.get("permission") == "rw", (st_m, res_m)

                # 3) Unknown new android-<id> without bare legacy entry stays banned
                st_u, res_u = call("/api/online/remote-enroll", "POST", {
                    "deviceId": new_unknown_id,
                    "deviceName": "New Phone",
                    "signingPublicKey": jwk_new,
                })
                assert st_u == 403 and res_u.get("code") == "approval_pending", (st_u, res_u)
            finally:
                server.shutdown()


def test_normalize_season_label():
    assert svc._normalize_season_label("winter") == "冬季"
    assert svc._normalize_season_label("WINTER") == "冬季"
    assert svc._normalize_season_label("autumn") == "秋季"
    assert svc._normalize_season_label("fall") == "秋季"
    assert svc._normalize_season_label("spring") == "春季"
    assert svc._normalize_season_label("summer") == "夏季"
    assert svc._normalize_season_label("all_season") == "四季通用"
    assert svc._normalize_season_label(["winter", "autumn"]) == "冬季"
    assert svc._normalize_season_label("冬季") == "冬季"
    assert svc._normalize_season_label("") == ""


def test_fetch_altstore_manifest_rewrites_download_url_to_lan():
    sample = {
        "name": "相册更新源",
        "apps": [
            {
                "bundleIdentifier": "com.zwm.album",
                "versions": [
                    {
                        "version": "0.9.16",
                        "buildVersion": "284",
                        "downloadURL": "https://github.com/zwmopen/gallery-updates/releases/download/v0.9.16/album-iOS-v0.9.16-altstore.ipa",
                    }
                ],
            }
        ],
    }

    class _FakeResp:
        def read(self):
            return json.dumps(sample).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    svc._ALTSTORE_SOURCE_CACHE["at"] = 0.0
    svc._ALTSTORE_SOURCE_CACHE["data"] = None
    with patch.object(svc, "_update_fetch", return_value=_FakeResp()), patch.object(
        svc, "get_local_ip", return_value="192.168.10.226"
    ):
        res = svc.fetch_altstore_manifest(force=True)
    v0 = res["apps"][0]["versions"][0]
    assert v0["downloadURL"] == f"http://192.168.10.226:{svc.DEFAULT_PORT}/download/ipa"
    assert v0["lanDownloadURL"] == v0["downloadURL"]
    assert v0["upstreamDownloadURL"].startswith("https://github.com/")
    svc._ALTSTORE_SOURCE_CACHE["at"] = 0.0
    svc._ALTSTORE_SOURCE_CACHE["data"] = None
