# -*- coding: utf-8 -*-
"""Regression tests for WA-20261203-06: same-LAN hostId & hostName in beacon & /api/online/status."""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gallery_settings  # noqa: E402
import online_gallery_service as svc  # noqa: E402


def test_build_lan_beacon_payload_includes_host_id_and_name(tmp_path: Path):
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
    ):
        host_id = gallery_settings.get_host_id()
        payload = svc.build_lan_beacon_payload("192.168.10.226", 45835)
        assert payload["service"] == "DeviceShareHub-OnlineGallery"
        assert payload["url"] == "http://192.168.10.226:45835"
        assert payload["hostId"] == host_id and len(host_id) >= 8
        assert payload["hostName"] == socket.gethostname()


def test_online_status_returns_host_id_and_name_for_managed_and_local_clients(tmp_path: Path):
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
        expected_host_id = gallery_settings.get_host_id()
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) Managed LAN client path (line 5610)
                req_lan = urllib.request.Request(
                    base + "/api/online/status",
                    headers={"Host": "lan-client", "X-Sim-Lan": "1"},
                )
                with urllib.request.urlopen(req_lan, timeout=5) as resp:
                    body_lan = json.loads(resp.read().decode("utf-8"))
                assert body_lan["ok"] is True
                assert body_lan["hostId"] == expected_host_id
                assert body_lan["hostName"] == socket.gethostname()

                # 2) Full status path (line 6281)
                req_local = urllib.request.Request(base + "/api/online/status")
                with urllib.request.urlopen(req_local, timeout=5) as resp:
                    body_local = json.loads(resp.read().decode("utf-8"))
                assert body_local["ok"] is True
                assert body_local["hostId"] == expected_host_id
                assert body_local["hostName"] == socket.gethostname()
            finally:
                server.shutdown()
