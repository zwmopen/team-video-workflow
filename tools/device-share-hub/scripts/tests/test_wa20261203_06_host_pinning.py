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

    ps = svc._build_windows_access_prompt_ps("Xiaomi 15", "192.168.10.88", "主工作电脑'A", timeout_sec=30)
    assert "允许（是）" in ps
    assert "拒绝（否）" in ps
    assert "打开权限页" in ps
    assert "Xiaomi 15" in ps
    assert "主工作电脑''A" in ps  # single-quote escaped safely for PowerShell literal
    assert "exit $script:resultCode" in ps
    encoded = base64.b64encode(ps.encode("utf-16le")).decode("ascii")
    assert base64.b64decode(encoded).decode("utf-16le") == ps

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
