import sys
import hashlib
import io
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from remote_catalog_bridge import (
    LocalTransferStatsStore,
    RemoteCatalogBridge,
    sign_es256_p1363,
    verify_es256_p1363,
)
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from remote_catalog_bridge import jwk_from_public_key
import online_gallery_service as gallery_service


def test_mobile_enrollment_issues_valid_es256_certificate(tmp_path: Path):
    bridge = RemoteCatalogBridge(state_dir=tmp_path)
    mobile_priv = ec.generate_private_key(ec.SECP256R1())
    mobile_jwk = jwk_from_public_key(mobile_priv.public_key())

    enrolled = bridge.enroll_mobile_device("phone_test_001", "小米15", mobile_jwk, mobile_jwk)
    assert enrolled["ok"] is True
    assert enrolled["workspaceId"] == bridge.workspace_id
    cert = enrolled["certificate"]
    assert cert["role"] == "member"
    assert cert["deviceId"] == "phone_test_001"
    assert "d" not in cert["signingPublicKey"]

    admin_cert, _ = bridge.admin_certificate()
    assert verify_es256_p1363(admin_cert["signingPublicKey"], cert, enrolled["certificateSignature"])


def test_resolve_safe_work_file_rejects_traversal(tmp_path: Path):
    lib = tmp_path / "library"
    work_dir = lib / "A手动制作" / "work_01"
    work_dir.mkdir(parents=True)
    img = work_dir / "P1-封面.jpg"
    img.write_bytes(b"original-hd-bytes")
    secret = tmp_path / "secret.txt"
    secret.write_text("nope", encoding="utf-8")

    bridge = RemoteCatalogBridge(state_dir=tmp_path / "state")
    assert bridge.resolve_safe_work_file(str(lib), "A手动制作/work_01", "P1-封面.jpg") == img.resolve()
    assert bridge.resolve_safe_work_file(str(lib), "A手动制作/work_01", "../../secret.txt") is None
    assert bridge.resolve_safe_work_file(str(lib), "../../", "secret.txt") is None


def test_local_transfer_stats_store_records_channels(tmp_path: Path):
    store = LocalTransferStatsStore(tmp_path / "stats.json")
    store.record("lan", bytes_count=1024 * 1024, objects=2, works=1, duration_ms=500)
    store.record("r2", bytes_count=2048 * 1024, objects=3, works=1, duration_ms=1200)
    snap = store.snapshot()
    assert snap["today"]["lanBytes"] == 1024 * 1024
    assert snap["today"]["r2Bytes"] == 2048 * 1024
    assert snap["month"]["totalObjects"] == 5
    assert snap["month"]["totalWorks"] == 2


def test_sync_uses_scanner_fields_and_uploads_only_listed_files(tmp_path):
    library = tmp_path / "library"
    folder = library / "city" / "work"
    folder.mkdir(parents=True)
    (folder / "P1.png").write_bytes(b"original")
    (folder / "private.json").write_bytes(b"private")
    work = {"id": "work", "path": str(folder), "title": "团建", "shelf": "城市", "images": ["city/work/P1.png"]}
    bridge = RemoteCatalogBridge(tmp_path / "state", get_works_fn=lambda: (1, [work], str(library)))
    bridge.ensure_session = lambda: "session"
    calls = {}

    def http(path, **kwargs):
        calls[path] = kwargs
        if path.endswith("/pending"):
            return 200, {}, b'{"pulls":[{"pullId":"good","workId":"work","fileName":"city/work/P1.png"},{"pullId":"bad","workId":"work","fileName":"private.json"}]}'
        return 200, {}, b'{}'

    bridge._http = http
    bridge.sync_once()
    import json
    item = json.loads(calls["/v1/catalog"]["raw_body"])["works"][0]
    assert (item["name"], item["category"]) == ("团建", "城市")
    assert str(folder) not in str(item)
    assert calls["/v1/catalog/pulls/good/file"]["raw_body"] == b"original"
    assert "/v1/catalog/pulls/bad/file" not in calls


def test_approved_lan_get_is_signed_and_nonce_cannot_be_replayed():
    private_key = ec.generate_private_key(ec.SECP256R1())
    device_id = "android-test-device"
    handler_type = type("TestGalleryHandler", (gallery_service.OnlineGalleryHandler,), {})
    handler_type.lan_members = {device_id: jwk_from_public_key(private_key.public_key())}
    handler_type.lan_members_expires = int(time.time() * 1000) + 10_000
    handler_type.lan_cloud_device_ids = {device_id}
    handler_type.lan_nonces = {}

    handler = handler_type.__new__(handler_type)
    handler.headers = {}
    handler.path = "/api/online/works?category=all"
    handler.bridge = None
    handler.server = SimpleNamespace(server_port=45835)
    handler.client_address = ("192.168.1.20", 40000)
    nonce = str(uuid.uuid4())
    now = int(time.time() * 1000)
    payload = {
        "method": "GET",
        "targetHash": hashlib.sha256(handler.path.encode("utf-8")).hexdigest(),
        "deviceId": device_id,
        "time": now,
        "nonce": nonce,
    }
    handler.headers = {
        "X-Album-Device": device_id,
        "X-Album-Nonce": nonce,
        "X-Album-Time": str(now),
        "X-Album-Signature": sign_es256_p1363(private_key, payload),
    }

    assert handler._approved_lan_request("GET") is True
    assert handler._approved_lan_request("GET") is False


def test_approved_lan_post_binds_body_and_preserves_it_for_handler():
    private_key = ec.generate_private_key(ec.SECP256R1())
    device_id = "android-test-device"
    handler_type = type("TestGalleryPostHandler", (gallery_service.OnlineGalleryHandler,), {})
    handler_type.lan_members = {device_id: jwk_from_public_key(private_key.public_key())}
    handler_type.lan_members_expires = int(time.time() * 1000) + 10_000
    handler_type.lan_cloud_device_ids = {device_id}
    handler_type.lan_nonces = {}

    handler = handler_type.__new__(handler_type)
    handler.path = "/api/online/update-copy"
    handler.bridge = None
    handler.headers = {}
    handler._is_trusted_lan_client = lambda: True
    handler._local_admin_request = lambda: False
    handler.send_json = lambda status, body: setattr(handler, "rejection", (status, body))
    body = b'{"workId":"work-1","copyText":"updated"}'
    handler.rfile = io.BytesIO(body)
    now = int(time.time() * 1000)
    nonce = str(uuid.uuid4())
    payload = {
        "method": "POST",
        "targetHash": hashlib.sha256(handler.path.encode("utf-8")).hexdigest(),
        "deviceId": device_id,
        "time": now,
        "nonce": nonce,
        "bodyHash": hashlib.sha256(body).hexdigest(),
    }
    handler.headers = {
        "Content-Length": str(len(body)),
        "X-Album-Device": device_id,
        "X-Album-Nonce": nonce,
        "X-Album-Time": str(now),
        "X-Album-Signature": sign_es256_p1363(private_key, payload),
    }

    assert handler._allow_gallery_request("/api/online/update-copy", "POST") is True
    assert handler.rfile.read() == body
