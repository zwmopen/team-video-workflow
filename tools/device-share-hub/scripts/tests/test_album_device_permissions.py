"""Permission acceptance against the production gallery handler and a fake relay."""
import json
import re
import sys
import threading
import time
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import online_gallery_service as gallery


DEVICE = "device_phone_01"


class Relay:
    def __init__(self, devices=()):
        self.devices = {d["deviceId"]: d for d in devices}
        self.calls = []
        self.failure = False

    def ensure_session(self):
        return "test-session"

    def _http(self, path, method="GET", *, json_body=None, token, timeout):
        self.calls.append((path, method, json_body))
        if self.failure:
            return 503, {}, b""
        if path == "/v1/devices":
            return 200, {}, json.dumps({"devices": list(self.devices.values())}).encode()
        _, _, _, device_id, action = path.split("/")
        if action == "revoke" and json_body == {"retain": True}:
            if device_id in self.devices:
                self.devices[device_id]["revoked"] = True
        elif action == "remote":
            if device_id in self.devices:
                self.devices[device_id]["remoteAllowed"] = json_body["allowed"]
            else:
                assert json_body["retain"]
        else:
            raise AssertionError(f"unexpected relay action: {path}")
        return 200, {}, b"{}"


@pytest.fixture
def endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(gallery, "AUTHORIZED_DEVICES_FILE", str(tmp_path / "devices.json"))
    relay = Relay()
    monkeypatch.setattr(gallery.OnlineGalleryHandler, "bridge", relay)
    content = {"device_name": "<phone>", "approval_key": "ab" * 32, "approved_at": 0,
               "requested_at": int(time.time())}
    gallery.save_authorized_devices({DEVICE: content, "legacy_phone": {"allowed_at": 1}})
    with gallery.ThreadingHTTPServer(("127.0.0.1", 0), gallery.OnlineGalleryHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", relay
        finally:
            server.shutdown()
            thread.join(timeout=5)


def request(base, path, method="GET", data=None, headers=None):
    status, body, _ = request_response(base, path, method, data, headers)
    return status, body


def request_response(base, path, method="GET", data=None, headers=None):
    connection = HTTPConnection(urlsplit(base).netloc, timeout=5)
    try:
        connection.request(method, path, body=data, headers=headers or {})
        reply = connection.getresponse()
        return reply.status, reply.read().decode(), dict(reply.getheaders())
    finally:
        connection.close()


def action(base, action, device=DEVICE, **extra):
    csrf = extra.pop("csrf", gallery.OnlineGalleryHandler.pairing_csrf)
    data = urlencode({"csrf": csrf, "device": device, "action": action, **extra})
    return request(base, "/device-permissions", "POST", data)[0]


def test_approve_and_revoke_unenrolled_certificate(endpoint):
    base, relay = endpoint
    status, page = request(base, "/device-permissions")
    assert status == 200
    assert "&lt;phone&gt;" in page and "legacy_phone" not in page
    assert 'id="pendingApprovalDialog"' in page
    assert "showModal()" in page
    assert 'href="/device-permissions?dismiss=1#device-device_phone_01"' in page
    assert "ab" * 32 not in page
    assert action(base, "approve") == 303
    assert gallery.load_authorized_devices()[DEVICE]["approved_at"]
    assert 'id="pendingApprovalDialog"' not in request(base, "/device-permissions")[1]
    confirm = urlencode({"csrf": gallery.OnlineGalleryHandler.pairing_csrf,
                         "device": DEVICE, "action": "confirm-revoke"})
    status, page = request(base, "/device-permissions", "POST", confirm)
    assert status == 200 and "确认撤销" in page
    assert gallery.load_authorized_devices()[DEVICE]["approved_at"]
    assert action(base, "revoke") == 303
    assert relay.calls[-1] == (f"/v1/devices/{DEVICE}/revoke", "POST", {"retain": True})
    record = gallery.load_authorized_devices()[DEVICE]
    assert record["revoked_at"] and not record["approved_at"]
    assert action(base, "approve") == 409
    request_body = json.dumps({
        "deviceId": DEVICE, "deviceName": "Test",
        "signingPublicKey": {"kty": "EC", "crv": "P-256", "x": "a"*43, "y": "b"*43},
    })
    status, body = request(base, "/api/online/remote-enroll", "POST", request_body)
    assert status == 403 and json.loads(body)["code"] == "device_revoked"
    status, _ = request(base, f"/api/online/authorized-devices/{DEVICE}/revoke", "POST")
    assert status == 409
    assert gallery.load_authorized_devices()[DEVICE]["revoked_at"]


def test_old_cloud_pairing_pauses_and_resumes_without_local_auto_enrollment(endpoint):
    base, relay = endpoint
    relay.devices[DEVICE] = {"deviceId": DEVICE, "role": "member", "remoteAllowed": True}
    assert action(base, "disable", kind="local") == 303
    assert not relay.devices[DEVICE]["remoteAllowed"]
    assert gallery.load_authorized_devices()[DEVICE]["paused_at"]
    assert action(base, "approve") == 303
    assert relay.devices[DEVICE]["remoteAllowed"]
    assert not gallery.load_authorized_devices()[DEVICE]["paused_at"]


def test_permission_actions_fail_closed(endpoint):
    base, relay = endpoint
    admin = "device_admin_01"
    relay.devices[admin] = {"deviceId": admin, "role": "admin", "remoteAllowed": True}
    assert action(base, "disable", device=admin, kind="cloud") == 404
    assert action(base, "approve", device="legacy_phone") == 404
    assert action(base, "approve", csrf="错误的令牌") == 403
    status, _ = request(base, "/device-permissions", headers={
        "Origin": "https://external.invalid", "Sec-Fetch-Site": "cross-site",
    })
    assert status == 403
    assert all(method == "GET" for _, method, _ in relay.calls)
    relay.failure = True
    assert action(base, "approve") == 502
    assert not gallery.load_authorized_devices()[DEVICE]["approved_at"]


def test_share_page_announces_pending_access_requests_in_app(endpoint):
    base, _ = endpoint
    status, page = request(base, "/share")
    assert status == 200
    assert 'id="approvalDialog"' in page
    assert 'id="pendingCard"' in page
    assert 'id="approvalRequestList"' in page
    assert 'href="/device-permissions?dismiss=1"' in page
    assert "updateApprovalRequests(devices)" in page
    assert "dialog.showModal()" in page
    assert "strictMode" not in page

    status, body = request(base, "/api/online/authorized-devices")
    assert status == 200
    devices = json.loads(body)["devices"]
    pending = next(item for item in devices if item["device_id"] == DEVICE)
    assert pending["approval_key"] and not pending["approved_at"]


def test_permission_page_pending_dialog_is_nonce_protected_and_dismissible(endpoint):
    base, _ = endpoint
    status, page, headers = request_response(base, "/device-permissions")
    assert status == 200
    nonce = re.search(r'<script nonce="([^"]+)"', page)
    assert nonce
    policy = next(value for key, value in headers.items() if key.lower() == "content-security-policy")
    assert f"script-src 'nonce-{nonce.group(1)}'" in policy

    status, dismissed = request(base, "/device-permissions?dismiss=1")
    assert status == 200
    assert 'id="pendingApprovalDialog"' not in dismissed
    assert 'id="device-device_phone_01"' in dismissed
    assert "待批准" in dismissed


def test_paused_approved_device_keeps_its_paused_state(endpoint):
    base, _ = endpoint
    devices = gallery.load_authorized_devices()
    devices["device_pause_01"] = {
        "device_name": "已暂停手机", "approval_key": "cd" * 32,
        "approved_at": int(time.time()), "paused_at": int(time.time()),
    }
    gallery.save_authorized_devices(devices)

    status, page = request(base, "/device-permissions")
    assert status == 200
    row = re.search(r'<tr id="device-device_pause_01">.*?</tr>', page)
    assert row and "已暂停" in row.group(0)
    assert 'value="approve">恢复授权' in row.group(0)


def test_unenrolled_pause_and_resume_propagate_to_relay(endpoint):
    base, relay = endpoint
    assert action(base, "approve") == 303
    assert action(base, "disable") == 303
    path = f"/v1/devices/{DEVICE}/remote"
    assert relay.calls[-1] == (path, "POST", {"allowed": False, "retain": True})
    assert action(base, "approve") == 303
    assert relay.calls[-1] == (path, "POST", {"allowed": True, "retain": True})
