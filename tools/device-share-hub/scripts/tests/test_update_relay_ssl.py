import importlib.util
import os
import ssl
import urllib.request

SVC_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "online_gallery_service.py"))


def _load_svc():
    spec = importlib.util.spec_from_file_location("online_gallery_service_ssl_test", SVC_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_update_ssl_context_enforces_verification():
    svc = _load_svc()
    ctx = svc._update_ssl_context()
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_update_openers_attach_verified_https_handler():
    svc = _load_svc()
    openers = svc._update_openers()
    assert len(openers) >= 3
    for label, opener in openers:
        https_handlers = [h for h in opener.handlers if isinstance(h, urllib.request.HTTPSHandler)]
        assert len(https_handlers) >= 1, f"missing HTTPSHandler for {label}"
        ctx = getattr(https_handlers[0], "_context", None)
        assert ctx is not None, f"missing SSLContext for {label}"
        assert ctx.verify_mode == ssl.CERT_REQUIRED, f"verify_mode weakened for {label}"
        assert ctx.check_hostname is True, f"check_hostname weakened for {label}"
