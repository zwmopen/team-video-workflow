"""Local settings shared by the desktop and command-line entry points."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


VERSION = "0.1.3"

APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DeviceShareHub" / "Gallery"
SETTINGS = APP_DIR / "settings.json"
DEFAULTS = {
    "root": "", "port": 45835, "access": "approval", "profile": "folders",
    "processing": False, "auto_live": False, "remote_bridge": False,
    "legacy_writes": False,
}


def settings_owner():
    config_directory = os.path.normcase(str(APP_DIR.resolve()))
    return hashlib.sha256(config_directory.encode("utf-8")).hexdigest()


def load_settings():
    try:
        config = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        config = {}
    return validate({**DEFAULTS, **config})


def validate(config):
    if config["access"] not in ("direct", "approval"):
        raise ValueError("手机访问方式无效")
    if config["profile"] not in ("folders", "legacy"):
        raise ValueError("目录格式无效")
    if type(config["port"]) is not int or not 1 <= config["port"] <= 65535:
        raise ValueError("端口无效")
    for key in ("processing", "auto_live", "remote_bridge", "legacy_writes"):
        if type(config[key]) is not bool:
            raise ValueError(f"{key} 应为布尔值")
    if config["root"] and not Path(config["root"]).is_absolute():
        raise ValueError("请选择完整的相册目录")
    return config


def save_settings(config):
    config = validate(config)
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
