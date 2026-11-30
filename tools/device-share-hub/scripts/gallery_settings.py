"""Local settings shared by the desktop and command-line entry points."""
import hashlib
import json
import os
from pathlib import Path
import socket
import tempfile
import uuid


VERSION = "0.1.3"

APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DeviceShareHub" / "Gallery"
SETTINGS = APP_DIR / "settings.json"
DEFAULTS = {
    "root": "",
    "port": 45835,
    "access": "approval",
    "profile": "folders",
    "processing": False,
    "auto_live": False,
    "remote_bridge": False,
    "legacy_writes": False,
    "device_name": "",
    "library_enabled": True,
    "receive_dir": "",
    "autostart": False,
    "keep_alive": False,
    "network_policy": "auto",
    "update_source": "github",
    "log_limit_mb": 8,
    "cache_limit_mb": 256,
}


def settings_owner():
    config_directory = os.path.normcase(str(APP_DIR.resolve()))
    return hashlib.sha256(config_directory.encode("utf-8")).hexdigest()


def get_host_id() -> str:
    """Return a persistent unique hostId for this installation."""
    host_file = APP_DIR / "host-id.txt"
    try:
        existing = host_file.read_text(encoding="utf-8").strip()
        if len(existing) >= 8:
            return existing
    except FileNotFoundError:
        pass
    except OSError:
        pass
    APP_DIR.mkdir(parents=True, exist_ok=True)
    new_id = f"pc_{uuid.uuid4().hex[:16]}"
    try:
        host_file.write_text(new_id, encoding="utf-8")
    except OSError:
        pass
    return new_id


def default_device_name() -> str:
    return socket.gethostname() or "我的电脑"


def default_receive_dir() -> str:
    return str(Path.home() / "Downloads" / "DeviceShareHub")


def load_settings():
    try:
        config = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        config = {}
    merged = {**DEFAULTS, **config}
    if not merged.get("device_name"):
        merged["device_name"] = default_device_name()
    if not merged.get("receive_dir"):
        merged["receive_dir"] = default_receive_dir()
    return validate(merged)


def validate(config):
    if config["access"] not in ("direct", "approval"):
        raise ValueError("手机访问方式无效")
    if config["profile"] not in ("folders", "legacy"):
        raise ValueError("目录格式无效")
    if type(config["port"]) is not int or not 1 <= config["port"] <= 65535:
        raise ValueError("端口无效")
    for key in ("processing", "auto_live", "remote_bridge", "legacy_writes",
                "library_enabled", "autostart", "keep_alive"):
        if key in config and type(config[key]) is not bool:
            raise ValueError(f"{key} 应为布尔值")
    if config["root"] and not Path(config["root"]).is_absolute():
        raise ValueError("请选择完整的相册目录")
    if config.get("receive_dir") and not Path(config["receive_dir"]).is_absolute():
        raise ValueError("请选择完整的文件接收目录")
    if config.get("device_name") is not None:
        name = str(config["device_name"]).strip()
        if len(name) > 48:
            raise ValueError("设备名称不能超过 48 个字符")
        config["device_name"] = name
    for num_key, lo, hi in (("log_limit_mb", 1, 512), ("cache_limit_mb", 32, 8192)):
        val = config.get(num_key, DEFAULTS[num_key])
        if type(val) is not int or not lo <= val <= hi:
            raise ValueError(f"{num_key} 必须在 {lo}–{hi} 之间")
    return config


def save_settings(config):
    config = validate({**DEFAULTS, **config})
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=APP_DIR, delete=False) as out:
        temporary = Path(out.name)
        json.dump(config, out, ensure_ascii=False, indent=2)
    try:
        os.replace(temporary, SETTINGS)
    finally:
        temporary.unlink(missing_ok=True)


def engine_path():
    return APP_DIR / "engines" / "ffmpeg.exe"
