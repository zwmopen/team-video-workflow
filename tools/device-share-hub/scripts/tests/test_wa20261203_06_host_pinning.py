# -*- coding: utf-8 -*-
"""Regression tests for WA-20261203-06: custom hostName, multi-host pinning & access alert."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import ec

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gallery_settings  # noqa: E402
import online_gallery_service as svc  # noqa: E402
from remote_catalog_bridge import jwk_from_public_key  # noqa: E402


def test_build_lan_beacon_payload_uses_custom_device_name(tmp_path: Path):
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
    ):
        gallery_settings.save_settings({"device_name": "团建主力主机A"})
        host_id = gallery_settings.get_host_id()
        payload = svc.build_lan_beacon_payload("192.168.10.226", 45835)
        assert payload["service"] == "DeviceShareHub-OnlineGallery"
        assert payload["url"] == "http://192.168.10.226:45835"
        assert payload["hostId"] == host_id and len(host_id) >= 8
        assert payload["hostName"] == "团建主力主机A"


def test_online_status_returns_custom_host_name_for_managed_and_local_clients(tmp_path: Path):
    lib_root = tmp_path / "library"
    lib_root.mkdir(parents=True, exist_ok=True)
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"

    class TestHandler(svc.OnlineGalleryHandler):
        managed = {
            "profile": "legacy",
            "library_enabled": True,
            "legacy_writes": True,
            "access": "approval",
            "processing": False,
            "auto_live": False,
        }

        def _is_managed_lan_client(self):
            return self.headers.get("X-Sim-Lan") == "1"

        def _local_admin_request(self):
            return self.headers.get("X-Sim-Lan") != "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    TestHandler.scanner.scan(force=True)

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings({"device_name": "我的工作电脑A"})
        expected_host_id = gallery_settings.get_host_id()
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) Managed LAN client path
                req_lan = urllib.request.Request(
                    base + "/api/online/status",
                    headers={"Host": "lan-client", "X-Sim-Lan": "1"},
                )
                with urllib.request.urlopen(req_lan, timeout=5) as resp:
                    body_lan = json.loads(resp.read().decode("utf-8"))
                assert body_lan["ok"] is True
                assert body_lan["hostId"] == expected_host_id
                assert body_lan["hostName"] == "我的工作电脑A"

                # 2) Full status path
                req_local = urllib.request.Request(base + "/api/online/status")
                with urllib.request.urlopen(req_local, timeout=5) as resp:
                    body_local = json.loads(resp.read().decode("utf-8"))
                assert body_local["ok"] is True
                assert body_local["hostId"] == expected_host_id
                assert body_local["hostName"] == "我的工作电脑A"
            finally:
                server.shutdown()


def test_access_notify_cooldown_and_remote_enroll_triggers_alert(tmp_path: Path):
    svc._ACCESS_NOTIFY_COOLDOWN.clear()
    assert svc._should_emit_access_notify("dev-1", now=100.0) is True
    assert svc._should_emit_access_notify("dev-1", now=110.0) is False
    assert svc._should_emit_access_notify("dev-1", now=131.0) is True
    assert svc._should_emit_access_notify("dev-2", now=110.0) is True

    lib_root = tmp_path / "library"
    lib_root.mkdir(parents=True, exist_ok=True)
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"

    class TestHandler(svc.OnlineGalleryHandler):
        managed = {
            "profile": "legacy",
            "library_enabled": True,
            "legacy_writes": True,
            "access": "approval",
            "processing": False,
            "auto_live": False,
        }

        def _is_managed_lan_client(self):
            return self.headers.get("X-Sim-Lan") == "1"

        def _local_admin_request(self):
            return self.headers.get("X-Sim-Lan") != "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    TestHandler.scanner.scan(force=True)

    priv = ec.generate_private_key(ec.SECP256R1())
    jwk = jwk_from_public_key(priv.public_key())
    notified = []

    def fake_notify(device_id: str, device_name: str, client_ip: str, port: int, **kwargs) -> bool:
        notified.append((device_id, device_name, client_ip, port))
        return True

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.object(svc, "_notify_windows_access_request", side_effect=fake_notify),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings({"device_name": "电脑B"})
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                raw = json.dumps({
                    "deviceId": "xiaomi-15-test",
                    "deviceName": "Xiaomi 15",
                    "publicKey": jwk,
                    "signingPublicKey": jwk,
                    "requestId": "req-001",
                }).encode("utf-8")
                req = urllib.request.Request(
                    base + "/api/online/remote-enroll",
                    data=raw,
                    method="POST",
                    headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"},
                )
                try:
                    urllib.request.urlopen(req, timeout=5)
                    assert False, "Expected 403 approval_pending"
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                assert len(notified) == 1 and notified[0][0] == "xiaomi-15-test"
                saved_auth = json.loads(auth_file.read_text(encoding="utf-8"))
                assert saved_auth["xiaomi-15-test"]["pending_count"] == 1
            finally:
                server.shutdown()


def test_windows_access_prompt_builder_and_result_actions(tmp_path: Path):
    import base64

    ps = svc._build_windows_access_prompt_ps(
        "Xiaomi 15", "192.168.10.88", "主工作电脑'A", timeout_sec=30, dark_mode=False
    )
    assert "PresentationFramework" in ps
    assert 'CornerRadius="16"' in ps
    assert "#FFFFFF" in ps
    assert "#2563EB" in ps
    assert 'Content="允许"' in ps
    assert 'Content="拒绝"' in ps
    assert 'Content="权限页"' in ps
    assert "Xiaomi 15" in ps
    assert "主工作电脑''A" in ps  # single-quote escaped safely for PowerShell literal
    assert 'ShowInTaskbar="True"' in ps
    assert "FromPoint" in ps
    assert "TransformToDevice" in ps
    assert "SetWindowPos" in ps
    assert "Exclamation" in ps
    assert "ShowBalloonTip" not in ps and "NotifyIcon" not in ps
    assert "exit $script:resultCode" in ps
    encoded = base64.b64encode(ps.encode("utf-16le")).decode("ascii")
    assert base64.b64decode(encoded).decode("utf-16le") == ps

    ps_km = svc._build_windows_access_prompt_ps(
        "vivo 手机", "192.168.1.184", "zwm", timeout_sec=60, key_changed=True, dark_mode=True
    )
    assert "#172338" in ps_km
    assert "#3B82F6" in ps_km
    assert "设备密钥已变更" in ps_km
    assert "ProgressFill" in ps_km

    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"
    auth_file.write_text(
        json.dumps(
            {
                "dev-pop": {
                    "device_name": "Xiaomi 15",
                    "permission": "banned",
                    "approved_at": 0,
                    "pending_count": 2,
                    "pending_signing_public_key": {"kty": "EC"},
                    "pending_key_candidate": "k-new",
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
    ):
        opened_urls = []
        assert (
            svc._handle_windows_access_prompt_result(0, "dev-pop", 45835, open_url_fn=opened_urls.append)
            == "dismissed"
        )
        assert json.loads(auth_file.read_text(encoding="utf-8"))["dev-pop"]["pending_count"] == 2

        assert (
            svc._handle_windows_access_prompt_result(12, "dev-pop", 45835, open_url_fn=opened_urls.append)
            == "opened_admin"
        )
        assert opened_urls == ["http://127.0.0.1:45835/admin?device=dev-pop"]

        assert svc._handle_windows_access_prompt_result(10, "dev-pop", 45835) == "approved"
        approved_state = json.loads(auth_file.read_text(encoding="utf-8"))["dev-pop"]
        assert approved_state["permission"] == "rw"
        assert approved_state["approved_at"] > 0
        assert approved_state["pending_count"] == 0
        assert approved_state["approval_key"] == "k-new"

        assert svc._handle_windows_access_prompt_result(11, "dev-pop", 45835) == "denied"
        denied_state = json.loads(auth_file.read_text(encoding="utf-8"))["dev-pop"]
        assert denied_state["permission"] == "banned"
        assert denied_state["approved_at"] == 0
        assert denied_state["pending_count"] == 0


def test_banned_existing_device_access_request_triggers_popup_without_requiring_request_id(tmp_path: Path):
    lib_root = tmp_path / "library"
    lib_root.mkdir(parents=True, exist_ok=True)
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"

    class TestHandler(svc.OnlineGalleryHandler):
        managed = {
            "profile": "legacy",
            "library_enabled": True,
            "legacy_writes": True,
            "access": "approval",
            "processing": False,
            "auto_live": False,
        }

        def _is_managed_lan_client(self):
            return self.headers.get("X-Sim-Lan") == "1"

        def _local_admin_request(self):
            return self.headers.get("X-Sim-Lan") != "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    TestHandler.scanner.scan(force=True)

    priv = ec.generate_private_key(ec.SECP256R1())
    jwk = jwk_from_public_key(priv.public_key())
    jwk_hash = hashlib.sha256(json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    notified = []

    def fake_notify(device_id: str, device_name: str, client_ip: str, port: int, **kwargs) -> bool:
        notified.append((device_id, device_name, client_ip, port))
        return True

    auth_file.write_text(
        json.dumps(
            {
                "android-banned-1": {
                    "device_name": "Xiaomi 15",
                    "approval_key": jwk_hash,
                    "approved_at": 0,
                    "permission": "banned",
                    "pending_count": 0,
                    "signing_public_key": jwk,
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.object(svc, "_notify_windows_access_request", side_effect=fake_notify),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings({"device_name": "主机A"})
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) Silent enroll without requestId/purpose must NOT pop or increment pending_count
                silent_raw = json.dumps({"deviceId": "android-banned-1", "deviceName": "Xiaomi 15", "signingPublicKey": jwk}).encode("utf-8")
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(base + "/api/online/remote-enroll", data=silent_raw, method="POST",
                                               headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"}),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                assert len(notified) == 0

                # 2) Explicit purpose="access_request" (even without requestId) MUST pop and increment
                req_raw = json.dumps({"deviceId": "android-banned-1", "deviceName": "Xiaomi 15", "purpose": "access_request", "signingPublicKey": jwk}).encode("utf-8")
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(base + "/api/online/remote-enroll", data=req_raw, method="POST",
                                               headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"}),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                assert len(notified) == 1 and notified[0][0] == "android-banned-1"
                saved_auth = json.loads(auth_file.read_text(encoding="utf-8"))
                assert saved_auth["android-banned-1"]["pending_count"] == 1
            finally:
                server.shutdown()


def test_key_mismatch_access_request_triggers_popup_and_approve_promotes_key(tmp_path: Path):
    lib_root = tmp_path / "library"
    lib_root.mkdir(parents=True, exist_ok=True)
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"

    class TestHandler(svc.OnlineGalleryHandler):
        managed = {
            "profile": "legacy",
            "library_enabled": True,
            "legacy_writes": True,
            "access": "approval",
            "processing": False,
            "auto_live": False,
        }

        def _is_managed_lan_client(self):
            return self.headers.get("X-Sim-Lan") == "1"

        def _local_admin_request(self):
            return self.headers.get("X-Sim-Lan") != "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    TestHandler.scanner.scan(force=True)

    priv_old = ec.generate_private_key(ec.SECP256R1())
    jwk_old = jwk_from_public_key(priv_old.public_key())
    jwk_old_hash = hashlib.sha256(json.dumps(jwk_old, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    priv_new = ec.generate_private_key(ec.SECP256R1())
    jwk_new = jwk_from_public_key(priv_new.public_key())
    dev_id = "android-key-mismatch-1"
    notified = []

    def fake_notify(device_id: str, device_name: str, client_ip: str, port: int, **kwargs) -> bool:
        notified.append((device_id, device_name, client_ip, port, bool(kwargs.get("key_changed"))))
        return True

    auth_file.write_text(
        json.dumps(
            {
                dev_id: {
                    "device_name": "vivo 手机 (V2327A)",
                    "approval_key": jwk_old_hash,
                    "approved_at": 1700000000,
                    "permission": "rw",
                    "pending_count": 0,
                    "request_ids": [],
                    "signing_public_key": jwk_old,
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.object(svc, "_notify_windows_access_request", side_effect=fake_notify),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings({"device_name": "主机A"})
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) Background probe without requestId/purpose="access_request" must NOT pop
                probe_raw = json.dumps({
                    "deviceId": dev_id,
                    "deviceName": "vivo 手机 (V2327A)",
                    "signingPublicKey": jwk_new,
                }).encode("utf-8")
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "/api/online/remote-enroll",
                            data=probe_raw,
                            method="POST",
                            headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"},
                        ),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                    assert json.loads(err.read().decode("utf-8")).get("code") == "device_key_mismatch"
                assert notified == []

                # 2) Explicit /api/online/request-access with requestId MUST pop with key_changed=True
                req_raw = json.dumps({
                    "deviceId": dev_id,
                    "deviceName": "vivo 手机 (V2327A)",
                    "purpose": "access_request",
                    "requestId": "req-km-1",
                    "signingPublicKey": jwk_new,
                }).encode("utf-8")
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "/api/online/request-access",
                            data=req_raw,
                            method="POST",
                            headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"},
                        ),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                    assert json.loads(err.read().decode("utf-8")).get("code") == "device_key_mismatch"
                assert len(notified) == 1
                assert notified[0][0] == dev_id
                assert notified[0][4] is True

                # 3) Resending same requestId="req-km-1" must deduplicate
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "/api/online/request-access",
                            data=req_raw,
                            method="POST",
                            headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"},
                        ),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                assert len(notified) == 1

                # 4) Approving via Windows prompt promotes pending key and clears pending state
                outcome = svc._handle_windows_access_prompt_result(10, dev_id, server.server_port)
                assert outcome == "approved"
                saved_auth = json.loads(auth_file.read_text(encoding="utf-8"))[dev_id]
                assert saved_auth["permission"] == "rw"
                assert saved_auth["signing_public_key"] == jwk_new
                assert saved_auth["pending_count"] == 0
                assert "pending_signing_public_key" not in saved_auth
                assert "pending_key_candidate" not in saved_auth
            finally:
                server.shutdown()


def test_get_broadcast_targets_filters_virtual_tun_and_apipa():
    with patch.object(
        svc,
        "get_all_local_ips",
        return_value=["192.168.10.226", "198.18.0.1", "169.254.71.102", "10.0.0.5"],
    ):
        targets = svc.get_broadcast_targets()
        assert "198.18.0.255" not in targets
        assert "169.254.71.255" not in targets
        assert targets[0] == "192.168.10.255"
        assert "10.0.0.255" in targets
        assert targets[-1] == "255.255.255.255"


def test_apply_device_permission_local_does_not_block_on_slow_bridge(tmp_path: Path):
    import time
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"
    auth_file.write_text(
        json.dumps(
            {
                "android-slow-1": {
                    "device_name": "小米 15",
                    "permission": "rw",
                    "approved_at": 1700000000,
                },
                "slow-1": {
                    "device_name": "小米 15",
                    "permission": "rw",
                    "approved_at": 1700000000,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    bridge_called = threading.Event()

    class SlowBridge:
        def ensure_session(self):
            return "tok"

        def _http(self, path, method, json_body=None, token=None, timeout=4):
            time.sleep(1.5)
            bridge_called.set()
            return 200, {}, b"{}"

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
    ):
        gallery_settings.save_settings({"device_name": "主机A"})
        t0 = time.monotonic()
        svc._apply_device_permission_local("android-slow-1", "banned", bridge=SlowBridge())
        elapsed = time.monotonic() - t0
        assert elapsed < 0.25, f"_apply_device_permission_local blocked for {elapsed:.3f}s"

        saved = json.loads(auth_file.read_text(encoding="utf-8"))
        assert saved["android-slow-1"]["permission"] == "banned"
        assert saved["slow-1"]["permission"] == "banned"
        assert not bridge_called.is_set()
        assert bridge_called.wait(timeout=3.0), "background bridge sync did not run"


def test_manually_banned_device_explicit_rerequest_triggers_popup(tmp_path: Path):
    lib_root = tmp_path / "library"
    lib_root.mkdir(parents=True, exist_ok=True)
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    auth_file = tmp_path / "authorized-devices.json"

    class TestHandler(svc.OnlineGalleryHandler):
        managed = {
            "profile": "legacy",
            "library_enabled": True,
            "legacy_writes": True,
            "access": "approval",
            "processing": False,
            "auto_live": False,
        }

        def _is_managed_lan_client(self):
            return self.headers.get("X-Sim-Lan") == "1"

        def _local_admin_request(self):
            return self.headers.get("X-Sim-Lan") != "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    TestHandler.scanner.scan(force=True)

    priv = ec.generate_private_key(ec.SECP256R1())
    jwk = jwk_from_public_key(priv.public_key())
    jwk_hash = hashlib.sha256(json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    dev_id = "android-manual-ban-1"
    notified = []

    def fake_notify(device_id: str, device_name: str, client_ip: str, port: int, **kwargs) -> bool:
        notified.append((device_id, device_name, client_ip, port))
        return True

    auth_file.write_text(
        json.dumps(
            {
                dev_id: {
                    "device_name": "小米 15",
                    "approval_key": jwk_hash,
                    "approved_at": 0,
                    "banned_at": 1700000000,
                    "permission": "banned",
                    "pending_count": 0,
                    "request_ids": [],
                    "signing_public_key": jwk,
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.object(svc, "_notify_windows_access_request", side_effect=fake_notify),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings({"device_name": "zwm主机"})
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) Silent probe stays blocked silently with device_banned
                silent_raw = json.dumps({
                    "deviceId": dev_id,
                    "deviceName": "小米 15",
                    "signingPublicKey": jwk,
                }).encode("utf-8")
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "/api/online/remote-enroll",
                            data=silent_raw,
                            method="POST",
                            headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"},
                        ),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                    assert json.loads(err.read().decode("utf-8")).get("code") == "device_banned"
                assert notified == []

                # 2) Explicit /api/online/request-access pops and shows host name in message
                req_raw = json.dumps({
                    "deviceId": dev_id,
                    "deviceName": "小米 15",
                    "purpose": "access_request",
                    "requestId": "req-mb-1",
                    "signingPublicKey": jwk,
                }).encode("utf-8")
                try:
                    urllib.request.urlopen(
                        urllib.request.Request(
                            base + "/api/online/request-access",
                            data=req_raw,
                            method="POST",
                            headers={"Host": "lan-client", "X-Sim-Lan": "1", "Content-Type": "application/json"},
                        ),
                        timeout=5,
                    )
                    assert False
                except urllib.error.HTTPError as err:
                    assert err.code == 403
                    body = json.loads(err.read().decode("utf-8"))
                    assert body.get("code") == "approval_pending", body
                    assert "zwm主机" in body.get("message", ""), body
                assert len(notified) == 1 and notified[0][0] == dev_id
                saved = json.loads(auth_file.read_text(encoding="utf-8"))[dev_id]
                assert saved["pending_count"] == 1
                assert saved["permission"] == "banned"
            finally:
                server.shutdown()


def test_ban_cascades_to_peer_instance_without_loop_or_phantom_entry(tmp_path: Path):
    import re
    import subprocess
    import sys
    import time

    dir_a = tmp_path / "inst_a"
    dir_b = tmp_path / "inst_b"
    lib_a = dir_a / "lib"
    lib_b = dir_b / "lib"
    for d in (dir_a, dir_b, lib_a, lib_b):
        d.mkdir(parents=True, exist_ok=True)

    auth_a = dir_a / "authorized-devices.json"
    auth_b = dir_b / "authorized-devices.json"
    auth_a.write_text(
        json.dumps(
            {
                "android-cascade-1": {"device_name": "小米 15", "permission": "rw", "approved_at": 1700000000},
                "android-only-a": {"device_name": "华为 P30", "permission": "rw", "approved_at": 1700000000},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    auth_b.write_text(
        json.dumps(
            {
                "android-cascade-1": {"device_name": "小米 15", "permission": "rw", "approved_at": 1700000000},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    scripts_dir = str(Path(svc.__file__).resolve().parent)
    peer_code = "\n".join([
        "import os, sys",
        "from pathlib import Path",
        "from http.server import ThreadingHTTPServer",
        f"sys.path.insert(0, {scripts_dir!r})",
        "import gallery_settings, online_gallery_service as svc",
        f"app_b = Path({str(dir_b)!r})",
        "gallery_settings.APP_DIR = app_b",
        "gallery_settings.SETTINGS = app_b / 'settings.json'",
        f"svc.AUTHORIZED_DEVICES_FILE = {str(auth_b)!r}",
        "gallery_settings.save_settings({'device_name': 'PeerB'})",
        "class H(svc.OnlineGalleryHandler):",
        "    managed = {'profile': 'legacy', 'library_enabled': True, 'legacy_writes': True, 'access': 'approval', 'processing': False, 'auto_live': False}",
        "    def _local_admin_request(self, *args, **kwargs): return True",
        f"H.scanner = svc.WorkScanner({str(lib_b)!r}, library_profile='generic', enable_legacy_writes=True, enable_source_compare=False)",
        "H.scanner.scan(force=True)",
        "s = ThreadingHTTPServer(('127.0.0.1', 0), H)",
        "print(s.server_port, flush=True)",
        "s.serve_forever()",
    ])
    peer_env = dict(os.environ)
    peer_env["DSH_GALLERY_LOG_DIR"] = str(dir_b / "logs")
    peer_env["DSH_PEER_ADMIN_PORTS"] = "99999"  # invalid/unreachable sentinel; noCascade also blocks loop
    peer_proc = subprocess.Popen(
        [sys.executable, "-c", peer_code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=peer_env,
        text=True,
    )
    try:
        port_line = peer_proc.stdout.readline().strip()
        assert port_line.isdigit(), f"peer failed to start: {port_line!r} err={peer_proc.stderr.read()}"
        port_b = int(port_line)

        class HandlerA(svc.OnlineGalleryHandler):
            managed = {
                "profile": "legacy",
                "library_enabled": True,
                "legacy_writes": True,
                "access": "approval",
                "processing": False,
                "auto_live": False,
            }

            def _local_admin_request(self, *args, **kwargs):
                return True

        HandlerA.scanner = svc.WorkScanner(
            str(lib_a), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
        )
        HandlerA.scanner.scan(force=True)

        with (
            patch.object(gallery_settings, "APP_DIR", dir_a),
            patch.object(gallery_settings, "SETTINGS", dir_a / "settings.json"),
            patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_a)),
            patch.dict(
                os.environ,
                {
                    "DSH_GALLERY_LOG_DIR": str(dir_a / "logs"),
                    "DSH_PEER_ADMIN_PORTS": str(port_b),
                },
            ),
        ):
            gallery_settings.save_settings({"device_name": "HostA"})
            with ThreadingHTTPServer(("127.0.0.1", 0), HandlerA) as server_a:
                t = threading.Thread(target=server_a.serve_forever, daemon=True)
                t.start()
                base_a = f"http://127.0.0.1:{server_a.server_port}"
                try:
                    adm_html = urllib.request.urlopen(base_a + "/admin", timeout=5).read().decode("utf-8")
                    csrf = re.search(r'CSRF_TOKEN\s*=\s*"([^"]+)"', adm_html).group(1)

                    def ban_on_a(dev_id: str) -> float:
                        t0 = time.monotonic()
                        req = urllib.request.Request(
                            f"{base_a}/api/admin/devices/{dev_id}/permission",
                            data=json.dumps({"permission": "banned"}).encode("utf-8"),
                            method="POST",
                            headers={"Content-Type": "application/json", "X-CSRF-Token": csrf},
                        )
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            assert resp.status == 200
                        return time.monotonic() - t0

                    dt1 = ban_on_a("android-cascade-1")
                    assert dt1 < 0.3, f"ban took too long: {dt1:.3f}s"

                    # Wait up to 2.5s for background peer cascade to ban android-cascade-1 in auth_b
                    deadline = time.monotonic() + 2.5
                    b_perm = None
                    while time.monotonic() < deadline:
                        b_data = json.loads(auth_b.read_text(encoding="utf-8"))
                        b_perm = b_data.get("android-cascade-1", {}).get("permission")
                        if b_perm == "banned":
                            break
                        time.sleep(0.05)
                    assert b_perm == "banned", f"peer cascade failed, auth_b={auth_b.read_text(encoding='utf-8')}"

                    # Ban android-only-a on A -> must NOT create phantom entry in B
                    ban_on_a("android-only-a")
                    time.sleep(0.35)
                    b_after = json.loads(auth_b.read_text(encoding="utf-8"))
                    assert "android-only-a" not in b_after
                    a_after = json.loads(auth_a.read_text(encoding="utf-8"))
                    assert a_after["android-only-a"]["permission"] == "banned"
                finally:
                    server_a.shutdown()
    finally:
        peer_proc.terminate()
        try:
            peer_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            peer_proc.kill()
