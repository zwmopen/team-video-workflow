# -*- coding: utf-8 -*-
"""Tests for bidirectional Phone -> PC file share/transfer (/api/online/phones pcPeer + /v2/tasks)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

HUB_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = HUB_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gallery_settings  # noqa: E402
import online_gallery_service as svc  # noqa: E402
from remote_catalog_bridge import jwk_from_public_key  # noqa: E402


def _sign_es256_p1363(private_key, payload: dict) -> str:
    msg = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    der = private_key.sign(msg, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    raw = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _lan_headers(device_id: str, priv_key, method: str, target_path: str, body: bytes | None) -> dict[str, str]:
    ts = int(time.time() * 1000)
    nonce = str(uuid.uuid4())
    proof = {
        "method": method,
        "targetHash": hashlib.sha256(target_path.encode("utf-8")).hexdigest(),
        "deviceId": device_id,
        "time": ts,
        "nonce": nonce,
    }
    if body is not None:
        proof["bodyHash"] = hashlib.sha256(body).hexdigest()
    return {
        "Host": "lan-client",
        "X-Sim-Lan": "1",
        "X-Album-Device": device_id,
        "X-Album-Time": str(ts),
        "X-Album-Nonce": nonce,
        "X-Album-Signature": _sign_es256_p1363(priv_key, proof),
    }


def _start_test_server(tmp_path: Path, auth_records: dict):
    lib_root = tmp_path / "library"
    lib_root.mkdir(parents=True, exist_ok=True)
    app_dir = tmp_path / "gallery_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    receive_dir = tmp_path / "received_files"
    auth_file = tmp_path / "authorized-devices.json"
    auth_file.write_text(json.dumps(auth_records, ensure_ascii=False), encoding="utf-8")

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

        def _local_admin_request(self, allow_embedded_page=False):
            return self.headers.get("X-Sim-Lan") != "1"

    TestHandler.scanner = svc.WorkScanner(
        str(lib_root), library_profile="generic", enable_legacy_writes=True, enable_source_compare=False
    )
    TestHandler.scanner.scan(force=True)
    TestHandler.phone_cache = type(
        "_StubPhoneCache",
        (),
        {"get": staticmethod(lambda force=False: [{"deviceId": "android-p1", "name": "Redmi", "ip": "192.168.10.189", "port": 45833, "verified": True}])},
    )()
    return app_dir, receive_dir, auth_file, TestHandler


def test_phones_endpoint_exposes_pc_peer_and_v2_tasks_receive_end_to_end(tmp_path: Path):
    priv_rw = ec.generate_private_key(ec.SECP256R1())
    jwk_rw = jwk_from_public_key(priv_rw.public_key())
    priv_ro = ec.generate_private_key(ec.SECP256R1())
    jwk_ro = jwk_from_public_key(priv_ro.public_key())
    priv_ban = ec.generate_private_key(ec.SECP256R1())
    jwk_ban = jwk_from_public_key(priv_ban.public_key())

    auth_records = {
        "android-rw-1": {"device_name": "小米 15", "permission": "rw", "approved_at": 100, "signing_public_key": jwk_rw},
        "ios-ro-1": {"device_name": "iPhone 15", "permission": "ro", "approved_at": 100, "signing_public_key": jwk_ro},
        "android-ban-1": {"device_name": "Banned", "permission": "banned", "approved_at": 0, "signing_public_key": jwk_ban},
    }
    app_dir, receive_dir, auth_file, TestHandler = _start_test_server(tmp_path, auth_records)

    with (
        patch.object(gallery_settings, "APP_DIR", app_dir),
        patch.object(gallery_settings, "SETTINGS", app_dir / "settings.json"),
        patch.object(svc, "AUTHORIZED_DEVICES_FILE", str(auth_file)),
        patch.dict(os.environ, {"DSH_GALLERY_LOG_DIR": str(app_dir / "logs")}),
    ):
        gallery_settings.save_settings({"device_name": "主力电脑ZWM", "receive_dir": str(receive_dir)})
        with ThreadingHTTPServer(("127.0.0.1", 0), TestHandler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                # 1) /api/online/phones returns pcPeer separately while keeping devices strictly phones
                hdrs = _lan_headers("android-rw-1", priv_rw, "GET", "/api/online/phones", None)
                with urllib.request.urlopen(urllib.request.Request(base + "/api/online/phones", headers=hdrs), timeout=5) as r:
                    phones_res = json.loads(r.read().decode("utf-8"))
                assert phones_res["ok"] is True
                assert len(phones_res["devices"]) == 1
                assert phones_res["devices"][0]["deviceId"] == "android-p1"
                pc = phones_res["pcPeer"]
                assert pc["isPc"] is True
                assert pc["name"] == "主力电脑ZWM"
                assert pc["port"] == server.server_port

                # 2) Unapproved/banned device blocked with 403
                bad_create = json.dumps({"taskId": "android-bad-1", "fileCount": 1}).encode("utf-8")
                bad_hdrs = {
                    **_lan_headers("android-ban-1", priv_ban, "POST", "/v2/tasks", bad_create),
                    "Content-Type": "application/json",
                }
                with pytest.raises(urllib.error.HTTPError) as exc:
                    urllib.request.urlopen(urllib.request.Request(base + "/v2/tasks", data=bad_create, headers=bad_hdrs, method="POST"), timeout=5)
                assert exc.value.code == 403

                # 3) Approved rw device sends two files (one with path traversal attempt -> sanitized + deduped)
                tid = "android-test-001"
                create_body = json.dumps({"taskId": tid, "text": "hello", "fileCount": 2}).encode("utf-8")
                create_hdrs = {**_lan_headers("android-rw-1", priv_rw, "POST", "/v2/tasks", create_body), "Content-Type": "application/json"}
                with urllib.request.urlopen(urllib.request.Request(base + "/v2/tasks", data=create_body, headers=create_hdrs, method="POST"), timeout=5) as r:
                    assert json.loads(r.read())["ok"] is True

                payload_a = b"photo-bytes-A-123"
                sha_a = hashlib.sha256(payload_a).hexdigest()
                put_path = f"/v2/tasks/{tid}/files/0"
                put_hdrs = {
                    **_lan_headers("android-rw-1", priv_rw, "PUT", put_path, None),
                    "Content-Type": "image/jpeg",
                    "X-File-Name": urllib.parse.quote("../../evil:test.jpg"),
                    "X-File-Sha256": sha_a,
                }
                with urllib.request.urlopen(urllib.request.Request(base + put_path, data=payload_a, headers=put_hdrs, method="PUT"), timeout=5) as r:
                    assert json.loads(r.read())["ok"] is True

                # SHA-256 mismatch rejected cleanly with 400
                bad_put_path = f"/v2/tasks/{tid}/files/1"
                bad_put_hdrs = {
                    **_lan_headers("android-rw-1", priv_rw, "PUT", bad_put_path, None),
                    "Content-Type": "text/plain",
                    "X-File-Name": "note.txt",
                    "X-File-Sha256": "0" * 64,
                }
                with pytest.raises(urllib.error.HTTPError) as exc2:
                    urllib.request.urlopen(urllib.request.Request(base + bad_put_path, data=b"actual", headers=bad_put_hdrs, method="PUT"), timeout=5)
                assert exc2.value.code == 400

                # Commit task -> saved file in receive_dir
                commit_path = f"/v2/tasks/{tid}/commit"
                commit_hdrs = {**_lan_headers("android-rw-1", priv_rw, "POST", commit_path, b""), "Content-Type": "text/plain"}
                with urllib.request.urlopen(urllib.request.Request(base + commit_path, data=b"", headers=commit_hdrs, method="POST"), timeout=5) as r:
                    commit_res = json.loads(r.read().decode("utf-8"))
                assert commit_res["savedCount"] == 1
                assert commit_res["files"] == ["evil_test.jpg"]
                assert (receive_dir / "evil_test.jpg").read_bytes() == payload_a

                # 4) Approved ro device (iPhone) can also send to PC download dir without clobbering existing file
                tid2 = "ios-test-002"
                c2 = json.dumps({"taskId": tid2, "text": "", "fileCount": 1}).encode("utf-8")
                with urllib.request.urlopen(urllib.request.Request(base + "/v2/tasks", data=c2, headers={**_lan_headers("ios-ro-1", priv_ro, "POST", "/v2/tasks", c2), "Content-Type": "application/json"}, method="POST"), timeout=5) as r:
                    assert json.loads(r.read())["ok"] is True
                payload_b = b"second-copy-from-iphone"
                p2 = f"/v2/tasks/{tid2}/files/0"
                h2 = {**_lan_headers("ios-ro-1", priv_ro, "PUT", p2, None), "Content-Type": "image/jpeg", "X-File-Name": "evil_test.jpg", "X-File-Sha256": hashlib.sha256(payload_b).hexdigest()}
                with urllib.request.urlopen(urllib.request.Request(base + p2, data=payload_b, headers=h2, method="PUT"), timeout=5) as r:
                    assert json.loads(r.read())["ok"] is True
                with urllib.request.urlopen(urllib.request.Request(base + f"/v2/tasks/{tid2}/commit", data=b"", headers={**_lan_headers("ios-ro-1", priv_ro, "POST", f"/v2/tasks/{tid2}/commit", b""), "Content-Type": "text/plain"}, method="POST"), timeout=5) as r:
                    res2 = json.loads(r.read().decode("utf-8"))
                assert res2["files"] == ["evil_test (1).jpg"]
                assert (receive_dir / "evil_test (1).jpg").read_bytes() == payload_b
            finally:
                server.shutdown()


def test_mobile_pc_first_and_parity_wiring():
    android_peer = (HUB_DIR / "android/app/src/main/java/com/zwm/gallery/PeerDevice.java").read_text(encoding="utf-8")
    android_srv = (HUB_DIR / "android/app/src/main/java/com/zwm/gallery/OnlineService.java").read_text(encoding="utf-8")
    android_share = (HUB_DIR / "android/app/src/main/java/com/zwm/gallery/ShareImportActivity.java").read_text(encoding="utf-8")
    android_xfer = (HUB_DIR / "android/app/src/main/java/com/zwm/gallery/TransferActivity.java").read_text(encoding="utf-8")
    android_tc = (HUB_DIR / "android/app/src/main/java/com/zwm/gallery/TransferClient.java").read_text(encoding="utf-8")

    assert "public final boolean isPc;" in android_peer
    assert 'optJSONObject("pcPeer")' in android_srv
    assert "if (left.isPc != right.isPc) return left.isPc ? -1 : 1;" in android_srv
    assert "OnlineGalleryClient.signLanConnection" in android_srv
    assert "OnlineGalleryClient.signLanConnection" in android_tc
    assert 'peer.isPc ? "💻"' in android_share
    assert 'peer.isPc ? "💻 "' in android_xfer

    ios_peer = (HUB_DIR / "ios/Album/PeerDirectory.swift").read_text(encoding="utf-8")
    ios_svc = (HUB_DIR / "ios/Album/IncomingTransferService.swift").read_text(encoding="utf-8")
    ios_tc = (HUB_DIR / "ios/Album/OutgoingTransferClient.swift").read_text(encoding="utf-8")
    ios_vc = (HUB_DIR / "ios/Album/TransferViewController.swift").read_text(encoding="utf-8")

    assert 'root["pcPeer"]' in ios_peer
    assert "if $0.isPc != $1.isPc { return $0.isPc }" in ios_peer
    assert "applyLanAuthHeaders" in ios_svc
    assert "applyLanAuthHeaders" in ios_tc
    assert "💻" in ios_vc


def test_windows_receive_prompt_card_and_actions(tmp_path: Path):
    ps_single = svc._build_windows_receive_prompt_ps(
        sender_name="Redmi'K60",
        files=["示例文档（测试）.md"],
        receive_dir=r"C:\Users\demo\Downloads\DeviceShareHub",
        timeout_sec=15,
        dark_mode=False,
    )
    assert 'Content="打开文件"' in ps_single
    assert 'Content="打开位置"' in ps_single
    assert 'Content="忽略"' in ps_single
    assert 'ShowActivated="False"' in ps_single
    assert "Redmi''K60" in ps_single
    assert "ShowBalloonTip" not in ps_single
    assert "NotifyIcon" not in ps_single
    assert "$openFileBtn.Add_Click(" in ps_single
    assert "$locateBtn.Add_Click(" in ps_single
    assert "$infoCard.Add_MouseLeftButtonUp(" in ps_single

    ps_multi = svc._build_windows_receive_prompt_ps(
        sender_name="iPhone 15",
        files=["a.jpg", "b.png", "c.md"],
        receive_dir=r"C:\Users\demo\Downloads\DeviceShareHub",
        timeout_sec=15,
        dark_mode=True,
    )
    assert 'Content="打开文件夹"' in ps_multi
    assert 'Content="忽略"' in ps_multi
    assert 'Content="打开文件"' not in ps_multi
    assert "#172338" in ps_multi
    assert "ShowBalloonTip" not in ps_multi and "NotifyIcon" not in ps_multi

    opened_files = []
    opened_folders = []
    assert svc._handle_windows_receive_prompt_result(
        svc._RECEIVE_EXIT_OPEN_FILE,
        str(tmp_path),
        ["note.md"],
        open_folder_fn=lambda d, f: opened_folders.append((d, f)),
        open_file_fn=lambda d, f: opened_files.append((d, f)),
    ) == "opened_file"
    assert opened_files == [(str(tmp_path), ["note.md"])]
    assert opened_folders == []

    assert svc._handle_windows_receive_prompt_result(
        svc._RECEIVE_EXIT_LOCATE,
        str(tmp_path),
        ["note.md"],
        open_folder_fn=lambda d, f: opened_folders.append((d, f)),
        open_file_fn=lambda d, f: opened_files.append((d, f)),
    ) == "opened_folder"
    assert opened_folders == [(str(tmp_path), ["note.md"])]

    assert svc._handle_windows_receive_prompt_result(
        0,
        str(tmp_path),
        ["note.md"],
        open_folder_fn=lambda d, f: opened_folders.append((d, f)),
        open_file_fn=lambda d, f: opened_files.append((d, f)),
    ) == "dismissed"
    assert len(opened_files) == 1 and len(opened_folders) == 1

    # Executable files must NOT be launched directly; fall back to locating in folder.
    exe_file = tmp_path / "payload.exe"
    exe_file.write_bytes(b"MZ")
    doc_file = tmp_path / "notes.md"
    doc_file.write_text("hello", encoding="utf-8")
    launched = []
    located = []
    assert svc._open_local_file_safely(
        str(tmp_path),
        ["payload.exe"],
        open_file_path_fn=launched.append,
        fallback_locate_fn=lambda d, f: located.append((d, f)),
    ) == "opened_folder"
    assert launched == []
    assert located == [(str(tmp_path), ["payload.exe"])]

    assert svc._open_local_file_safely(
        str(tmp_path),
        ["notes.md"],
        open_file_path_fn=launched.append,
        fallback_locate_fn=lambda d, f: located.append((d, f)),
    ) == "opened_file"
    assert launched == [os.path.normpath(str(doc_file))]
