#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Online Gallery LAN Service for Device Share Hub & Mobile Gallery
===============================================================
提供面向手机相册客户端的在线读取、缩略图流式分发、文案获取与协同打标服务。
端口：默认 45835
真源目录由本机设置或启动参数指定。

核心铁律：
- 严格仅扫描「已发送0次（抖音小红书可发）」与根目录直出合法成品；
- 彻底排除「_已发送」、历史「已发送1次/2次」及所有「_」或「.」开头的忽略目录；
- 「发送即归档」只由电脑端触发（发送成功后把本地源文件移入 `_已发送`）；手机端发送不搬家；
- 电脑真源安全防护：手机端在线浏览与取用均不破坏电脑文件。
"""

import os
import sys
import threading
import time
import html
import secrets

# ------------------------------ 日志轮转（DSH-126） ------------------------------
#
# 为什么需要：服务是常驻进程，stdout / stderr 一直往脚本目录下的同一个 .log 里追加，
# 从来没有任何上限。跑上几周就是几百 MB 甚至 GB 级，而且它就躺在脚本目录里，
# 磁盘被自己吃光了也不会有人发现（实测 online_gallery_service.log 已经 1MB）。
#
# 为什么不直接用 logging.handlers.RotatingFileHandler：这里接管的是**整个进程**的
# sys.stdout / sys.stderr（服务日志基本都是 print() 打出来的），只能自己写一个最小文本流。

LOG_MAX_BYTES = 8 * 1024 * 1024    # 单个日志超过 8MB 就切一刀
LOG_BACKUP_COUNT = 3               # 最多留 3 份历史：.1 / .2 / .3
LOG_CHECK_EVERY_CHARS = 200000     # 每累计写入约 20 万个字符才 stat 一次磁盘


def rotate_log_if_needed(path, max_bytes=LOG_MAX_BYTES, backups=LOG_BACKUP_COUNT):
    """日志文件超过阈值就轮转：x.log -> x.log.1 -> x.log.2 -> x.log.3（最老的丢掉）。

    返回 True 表示真的切过一刀。出错一律吞掉 —— 日志轮转失败绝不能把服务拖崩。
    """
    try:
        if not os.path.exists(path):
            return False
        if os.path.getsize(path) < max_bytes:
            return False
    except Exception:
        return False

    # 先把最老的踢掉，再从老到新逐级改名：必须倒着来，正着来会互相覆盖
    oldest = "%s.%d" % (path, backups)
    try:
        if os.path.exists(oldest):
            os.remove(oldest)
    except Exception:
        pass
    for index in range(backups - 1, 0, -1):
        src = "%s.%d" % (path, index)
        dst = "%s.%d" % (path, index + 1)
        if os.path.exists(src):
            try:
                os.replace(src, dst)
            except Exception:
                pass
    try:
        os.replace(path, "%s.%d" % (path, 1))
        return True
    except Exception:
        return False


class RotatingLogStream(object):
    """边写文件边按大小自动轮转的最小文本流，只实现 print() 真正会用到的那几个接口。

    线程安全：服务是 ThreadingHTTPServer，print() 可能同时从好几个线程进来；而轮转要
    关掉旧文件再开新的，跟并发写入撞上就会往已关闭的文件里写。所以写和切共用一把锁。
    """

    def __init__(self, path, max_bytes=LOG_MAX_BYTES, backups=LOG_BACKUP_COUNT,
                 check_every=LOG_CHECK_EVERY_CHARS):
        self.path = path
        self.max_bytes = max_bytes
        self.backups = backups
        self.check_every = check_every
        self.encoding = "utf-8"
        self.errors = "replace"
        self.name = path
        self._lock = threading.Lock()
        self._since_check = 0
        self._at_line_start = True
        # 启动时先切一次：上次跑大的文件别一直顶着，等写满 20 万字符才切太晚
        rotate_log_if_needed(path, max_bytes, backups)
        self._fp = open(path, "a", encoding="utf-8", errors="replace", buffering=1)

    def _is_too_big(self):
        try:
            return os.path.getsize(self.path) >= self.max_bytes
        except Exception:
            return False

    def _rotate(self):
        """关掉旧文件 -> 走一遍改名链条 -> 重新打开。

        ⚠️ Windows 上**不能**在文件还开着的时候改名：os.replace 会抛 PermissionError，
           而本类所有异常都是吞掉的，结果就是日志**永远轮转不了且零报错** —— 这正是
           DSH-126 第一版在真机上表现出的症状。顺序必须是「先关 -> 再切 -> 再开」，
           跟 Linux 上「先改名再关」的直觉恰好相反。
        """
        try:
            self._fp.close()
        except Exception:
            pass
        rotate_log_if_needed(self.path, self.max_bytes, self.backups)
        try:
            self._fp = open(self.path, "a", encoding="utf-8",
                            errors="replace", buffering=1)
        except Exception:
            # 重开失败也要保证 print() 不会把调用方（HTTP 请求线程）炸掉：
            # 磁盘满 / 日志目录被删 / 权限变了都会走到这里。日志没了能忍，服务挂了不行。
            try:
                self._fp = open(os.devnull, "w", encoding="utf-8")
            except Exception:
                pass

    def write(self, text):
        if not text:
            return
        with self._lock:
            try:
                # 智能按行增加 [HH:MM:SS] 时间戳并即时刷盘（彻底消灭 pythonw 下无时间戳和缓冲滞后）
                lines = text.split("\n")
                for idx, segment in enumerate(lines):
                    if idx > 0:
                        self._fp.write("\n")
                        self._at_line_start = True
                    if segment:
                        if self._at_line_start:
                            now_str = time.strftime("[%H:%M:%S] ")
                            self._fp.write(now_str)
                            self._at_line_start = False
                        self._fp.write(segment)
                self._fp.flush()
            except Exception:
                return
            # 按「字符数」而不是字节数估算：中文一个字 3 字节，逐条 stat 太亏
            self._since_check += len(text)
            if self._since_check >= self.check_every:
                self._since_check = 0
                if self._is_too_big():
                    self._rotate()

    def flush(self):
        with self._lock:
            try:
                self._fp.flush()
            except Exception:
                pass

    def fileno(self):
        return self._fp.fileno()

    def isatty(self):
        return False

    def writable(self):
        return True

    def close(self):
        try:
            self._fp.close()
        except Exception:
            pass


def _setup_streams():
    log_dir = os.environ.get("DSH_GALLERY_LOG_DIR") or os.path.dirname(__file__)
    for stream_name, log_name in [("stdout", "online_gallery_service.log"), ("stderr", "online_gallery_service_err.log")]:
        stream = getattr(sys, stream_name, None)
        needs_redirect = False
        if stream is None:
            needs_redirect = True
        else:
            try:
                # 在 pythonw 下 fileno 探测会抛出 io.UnsupportedOperation 或返回负数
                stream.write("")
                stream.flush()
            except Exception:
                needs_redirect = True
        if needs_redirect:
            try:
                # DSH-126：换成会自动轮转的流，常驻服务不再把日志写成无上限的巨文件
                f = RotatingLogStream(os.path.join(log_dir, log_name))
                setattr(sys, stream_name, f)
            except Exception:
                setattr(sys, stream_name, open(os.devnull, "w", encoding="utf-8"))
        else:
            if hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except Exception:
                    pass

_setup_streams()

import json
import csv
import gzip
import base64
import time
import socket
import threading
import hashlib
import urllib.parse
import urllib.request
import tempfile
import uuid
import zipfile
import re
from pathlib import Path
import datetime
import shutil
import subprocess
from io import BytesIO
from collections import OrderedDict
from http.server import HTTPServer, ThreadingHTTPServer, BaseHTTPRequestHandler
from typing import Dict, List, Any, Optional, Tuple, Set

try:
    from cross_shelf_linker import (
        is_junction_or_symlink,
        resolve_junction_source,
        unlink_junction,
        cleanup_junctions_for_source,
        prune_dangling_junctions,
        create_junction,
    )
except ImportError:
    _cur_dir = os.path.dirname(os.path.abspath(__file__))
    if _cur_dir not in sys.path:
        sys.path.insert(0, _cur_dir)
    from cross_shelf_linker import (
        is_junction_or_symlink,
        resolve_junction_source,
        unlink_junction,
        cleanup_junctions_for_source,
        prune_dangling_junctions,
        create_junction,
    )

try:
    from remote_catalog_bridge import RemoteCatalogBridge
except ImportError:
    try:
        from .remote_catalog_bridge import RemoteCatalogBridge  # type: ignore
    except ImportError:
        RemoteCatalogBridge = None  # type: ignore

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import motion_photo
except ImportError:
    try:
        from . import motion_photo  # type: ignore
    except ImportError:
        motion_photo = None  # type: ignore


def atomic_write_json(file_path: str, data: Any, ensure_ascii: bool = False, indent: int = 2) -> bool:
    """Windows 安全原子写 JSON 文件（防 WinError 32 独占锁冲突与损坏）。
    先写入同目录下临时文件，落盘刷缓存后通过 os.replace 原子替换目标文件。
    若遭遇 Windows 文件共享冲突或杀软扫描（WinError 32 / PermissionError），
    内置 5 次指数退避重试，确保多线程及高频并发读写下绝不丢数据或写半截 JSON。
    """
    dir_name = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(dir_name, exist_ok=True)
    tmp_path = os.path.join(
        dir_name,
        f".{os.path.basename(file_path)}.{os.getpid()}.{threading.get_ident()}.{time.time_ns()}.tmp"
    )
    try:
        with open(tmp_path, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=ensure_ascii, indent=indent)
            fp.flush()
            try:
                os.fsync(fp.fileno())
            except OSError:
                pass

        for attempt in range(5):
            try:
                os.replace(tmp_path, file_path)
                return True
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (2 ** attempt))
            except OSError as e:
                if getattr(e, "winerror", None) == 32:  # ERROR_SHARING_VIOLATION
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (2 ** attempt))
                else:
                    raise
        return True
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


# ── 代码新鲜度自检（2026-09-20 新增）────────────────────────────────────────
# 事故背景：服务进程启动于 06:58，而脚本在 14:44 被改过 —— 进程一直在跑旧代码，
# thumb=1 被静默忽略成原图，手机端在线回收站直接卡死，而没有任何信号提示这件事。
# 现在把「进程启动时的脚本指纹」与「磁盘上脚本的实时指纹」一起暴露到 /api/online/status，
# 两者不一致就说明该重启服务了（staleCode=true）。
SCRIPT_PATH = os.path.abspath(__file__)


def _script_fingerprint(path: str) -> "tuple[float, str]":
    """取脚本指纹 (mtime, sha12)；读不到时返回 (0.0, "")。

    ⚠️ 计算 sha 前**必须归一化行尾符**（CRLF -> LF）。
    本仓库 `core.autocrlf=true`，git 把工作区文件写成 CRLF、对象库存 LF，
    一次 `git checkout` / `git pull` 就会在**代码内容完全没变**的情况下改变文件字节。
    不归一化的话，staleCode 会因这种纯行尾差异误报并一直亮着，
    久而久之就没人再看这个信号了 —— 等于又造了一道噪声闸门。

    实测证据（2026-09-20）：`git checkout` 后磁盘文件原样 sha = ec52055b6144，
    归一化 LF 后 = 212f2a86b697，与 HEAD 内容 / 服务启动快照完全一致。
    """
    try:
        mtime = os.path.getmtime(path)
    except Exception:
        mtime = 0.0
    try:
        with open(path, "rb") as _fp:
            raw = _fp.read().replace(b"\r\n", b"\n")     # 归一化行尾，见上方说明
        sha = hashlib.sha1(raw).hexdigest()[:12]
    except Exception:
        sha = ""
    return mtime, sha


def _fmt_ts(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else ""


# 「进程启动那一刻」的脚本指纹快照，只在导入时取一次。
SCRIPT_MTIME_AT_START, SCRIPT_SHA_AT_START = _script_fingerprint(SCRIPT_PATH)
PROCESS_STARTED_AT = time.time()
PROCESS_STARTED_STR = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(PROCESS_STARTED_AT))


_CODE_FRESHNESS_CACHE = {"at": 0.0, "data": None}
_CODE_FRESHNESS_TTL = 10.0


def code_freshness() -> Dict[str, Any]:
    """判断「正在跑的进程」是否落后于磁盘上的脚本（带 10s TTL 缓存，杜绝高频 I/O 拖垮响应）。"""
    now = time.time()
    cached = _CODE_FRESHNESS_CACHE.get("data")
    if cached is not None and (now - float(_CODE_FRESHNESS_CACHE.get("at", 0.0)) < _CODE_FRESHNESS_TTL):
        return cached

    disk_mtime, disk_sha = _script_fingerprint(SCRIPT_PATH)
    if disk_sha and SCRIPT_SHA_AT_START:
        stale = disk_sha != SCRIPT_SHA_AT_START
    else:
        stale = False
    result = {
        "startedAt": PROCESS_STARTED_STR,
        "uptimeSeconds": int(now - PROCESS_STARTED_AT),
        "scriptPath": SCRIPT_PATH,
        "scriptShaRunning": SCRIPT_SHA_AT_START,
        "scriptShaOnDisk": disk_sha,
        "scriptMtime": _fmt_ts(disk_mtime),
        "scriptMtimeAtStart": _fmt_ts(SCRIPT_MTIME_AT_START),
        "staleCode": stale,
        "hint": "磁盘上的脚本已改动（内容 sha 不一致）：正在运行的是旧代码，请重启在线相册服务" if stale else "",
    }
    _CODE_FRESHNESS_CACHE["at"] = now
    _CODE_FRESHNESS_CACHE["data"] = result
    return result

# 手机端「使用次数」回读同步 + 局域网手机在线探测（见 phone_sync.py 顶部注释）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phone_sync  # noqa: E402

import gallery_settings
from gallery_settings import VERSION as GALLERY_DESKTOP_VERSION, settings_owner
import admin_console
import library_index_db

DEFAULT_PORT = 45835
# 2026-11-16 切换到统一新根
DEFAULT_LIBRARY_ROOT = os.environ.get("DSH_GALLERY_ROOT", "")

# ============================================================================
# 已授权设备白名单（用户最终决定：默认放行所有设备，无需扫码/弹框）
# 设计目标：
#   1) 任何手机首次连上 → 直接 allow + 写白名单（不弹框不扫码）
#   2) 白名单持久化（重启 PC 不丢），换电脑配置都在
#   3) PC 端 share.html 能列出所有已授权设备 + 单台移除
# ============================================================================
AUTHORIZED_DEVICES_FILE = os.environ.get("DSH_GALLERY_AUTH_FILE") or os.path.join(
    os.path.expanduser("~"), ".device-share-hub-authorized-devices.json"
)
AUTHORIZED_DEVICES_LOCK = threading.Lock()


_DEVICE_MODEL_ALIASES = {
    "24129PN74C": "小米 15 (24129PN74C)",
    "23013RK75C": "Redmi K60 (23013RK75C)",
    "23124RN87C": "Redmi 13C (23124RN87C)",
    "ELE-AL00": "华为 P30 (ELE-AL00)",
    "M2006C3LC": "Redmi 9A (M2006C3LC)",
    "V2327A": "vivo 手机 (V2327A)",
}
_UA_ANDROID_MODEL_RE = re.compile(r"Android\s+[^;)]+;\s*([^;)]+?)\s*(?:Build/|[;)])", re.IGNORECASE)
_MOJIBAKE_PUA_RE = re.compile(r"[\ue000-\uf8ff]")


def repair_mojibake_text(value: Any) -> str:
    """Safely recover UTF-8 text misdecoded as GBK/GB18030 without corrupting valid Chinese."""
    text = str(value or "").strip()
    if not text:
        return ""
    if _MOJIBAKE_PUA_RE.search(text):
        try:
            raw_bytes = text.encode("gb18030", errors="ignore")
            recovered = raw_bytes.decode("utf-8", errors="ignore").strip()
            if recovered and len(recovered) >= 2:
                text = recovered
        except Exception:
            pass
    else:
        try:
            recovered = text.encode("gbk").decode("utf-8").strip()
            if recovered and len([c for c in recovered if ord(c) > 127]) < len([c for c in text if ord(c) > 127]):
                text = recovered
        except Exception:
            pass
    text = "".join(ch for ch in text if not ("\ue000" <= ch <= "\uf8ff"))
    return " ".join(text.split())


def resolve_friendly_device_name(raw_name: Any, user_agent: Any = "", ip: Any = "") -> str:
    """Clean mojibake and replace generic Android placeholders with real phone model names."""
    name = repair_mojibake_text(raw_name)
    ua = str(user_agent or "").strip()
    ip_str = str(ip or "").strip()

    is_generic = (
        not name
        or name.lower().startswith("android (")
        or name.lower() == "android"
        or name.startswith("手机设备")
        or name in ("手机相册", "未命名设备")
    )
    if is_generic and ua:
        m = _UA_ANDROID_MODEL_RE.search(ua)
        if m:
            model = m.group(1).strip()
            if model:
                name = model
        elif "Darwin" in ua or "CFNetwork" in ua:
            if not name or name in ("手机相册", "未命名设备"):
                name = f"iPhone 设备 ({ip_str})" if ip_str else "iPhone 设备"

    if not name:
        return f"手机设备 ({ip_str})" if ip_str else "未命名设备"

    for code, friendly in _DEVICE_MODEL_ALIASES.items():
        if name.upper() == code.upper() or name.upper() in (f"XIAOMI {code}", f"HUAWEI {code}", f"VIVO {code}"):
            return friendly
    return name


def load_authorized_devices() -> Dict[str, Dict[str, Any]]:
    """从磁盘读取已授权设备列表并自动修复历史名称乱码/通用安卓占位名。"""
    try:
        with open(AUTHORIZED_DEVICES_FILE, "r", encoding="utf-8-sig") as fp:
            data = json.load(fp)
        if isinstance(data, dict):
            for entry in data.values():
                if isinstance(entry, dict) and entry.get("device_name"):
                    entry["device_name"] = resolve_friendly_device_name(
                        entry.get("device_name"),
                        entry.get("user_agent", ""),
                        entry.get("last_seen_ip", ""),
                    )
                if isinstance(entry, dict) and entry.get("alias"):
                    entry["alias"] = repair_mojibake_text(entry.get("alias"))
            return data
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError):
        return {}
    return {}


def save_authorized_devices(devices: Dict[str, Dict[str, Any]]) -> None:
    """原子写已授权设备列表到磁盘：tmp + rename，掉电不残留半截文件。"""
    AUTHORIZED_DEVICES_FILE_DIR = os.path.dirname(AUTHORIZED_DEVICES_FILE)
    os.makedirs(AUTHORIZED_DEVICES_FILE_DIR, exist_ok=True)
    tmp_path = AUTHORIZED_DEVICES_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fp:
        json.dump(devices, fp, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(tmp_path, AUTHORIZED_DEVICES_FILE)

# ============================================================================
# 【空壳文案守卫】判定真源优先复用 copy_formatter.assert_copy_usable 的阈值体系；
# 该服务以 pythonw 常驻运行，跨盘导入失败时退回本地等效实现，保证永不因缺依赖而放行空壳。
# 与 Android 端 MainActivity.isCopySubstanceMissing（阈值 30）严格一致。
# ============================================================================
MIN_COPY_DISTRIBUTABLE = 30
_COPY_MARKER_RE = re.compile(r"<<<[^>\n]*>>>")
_COPY_INVISIBLE_RE = re.compile(r"[\s\u2800\u200b\u200c\u200d\ufeff]+")


def _load_copy_formatter():
    try:
        fdir = os.environ.get("DSH_COPY_FORMATTER_DIR", "")
        if not fdir:
            return None
        if fdir not in sys.path:
            sys.path.insert(0, fdir)
        import copy_formatter  # type: ignore
        return copy_formatter
    except Exception:
        return None


_COPY_FORMATTER = _load_copy_formatter()


def copy_substance_len(text) -> int:
    """剔除全部 <<<...>>> 标记、空白与盲文/零宽占位符后的实质字数。"""
    if not text:
        return 0
    s = str(text)
    if _COPY_FORMATTER is not None:
        try:
            return len(_COPY_FORMATTER.copy_substance(s))
        except Exception:
            pass
    return len(_COPY_INVISIBLE_RE.sub("", _COPY_MARKER_RE.sub("", s)))


def copy_search_text(text) -> str:
    """搜索专用正文：仅剥离 <<<...>>> 协议标记，保留真实文字（含薄文案），供关键词检索。"""
    if not text:
        return ""
    return _COPY_MARKER_RE.sub(" ", str(text))


# ============================================================================
# 【未填模板守卫】2026-09-21 新增 —— 第四层空壳守卫（互补于「平台槽位守卫」）
#
# 事故：20260913_213026 等作品的文案**没有任何 <<<...>>> 标记**，长这样：
#     【小红书文案】
#     [小红书主标题]
#     [小红书种草正文，带两日详细行程排期、亮点提炼与真实避坑，拒绝空话]
#     [12个同行热门话题标签]
#     【HR方案决策版】
#     [HR方案决策版大纲，包含方案名称、适用对象、预算参考、决策亮点与服务保障]
#     【抖音口播脚本】
#     [抖音短平快口播脚本，痛点切入+亮点+留资号召]
#   实测线上：hasCopyText=True / copyMissing=False / copyText=158 字——一字正文都没有。
#
# 为什么「平台槽位守卫」漏了它：那道守卫按 <<<XHS_START>>> 之类**标记**切槽位，
#   而这份文案一个标记都没有 → 切不出槽位 → 不触发 → 整段 158 字照原样下发。
#   两者是正交的两类：有标记的未填模板 vs 无标记的未填模板（【】/[] 骨架）。
#
# 修法：整段粒度判定「剔除占位脚手架后还剩多少正文」，不依赖任何标记格式。
#   未填模板的有效正文趋近 0，而任何真实文案（数百字）几乎不受影响。
# ============================================================================


def copy_effective_len(text) -> int:
    """剔除占位脚手架行后的正文长度；未填模板在此口径下为 0。"""
    if not text:
        return 0
    s = str(text)
    if _COPY_FORMATTER is not None:
        try:
            return len(_COPY_FORMATTER.copy_substance_effective(s))
        except Exception:
            pass
    return copy_substance_len(s)


def is_placeholder_copy(text) -> bool:
    """整段只数得到占位指令、数不到正文 → 未填模板。"""
    if not text:
        return False
    s = str(text)
    if _COPY_FORMATTER is not None:
        try:
            return bool(_COPY_FORMATTER.is_placeholder_only(s))
        except Exception:
            pass
    return False


def copy_is_real(text, min_substance: int = MIN_COPY_DISTRIBUTABLE) -> bool:
    """下发总闸：正文（不含占位脚手架）达到下限，才算真有文案。"""
    return copy_effective_len(text) >= min_substance


# ============================================================================
# 【平台槽位守卫】2026-09-20 新增 —— 第三层空壳守卫，与 MIN_COPY_DISTRIBUTABLE 并列
#
# 事故：8 套作品躺在「已发送0次（抖音小红书可发）」里，文案是**未填充的模板骨架**：
#     <<<DOUYIN_START>>>  抖音短平快口播脚本，痛点切入+亮点+留资号召  <<<DOUYIN_END>>>
#     <<<XHS_START>>>     小红书主标题 / [小红书种草正文，带两日详细行程排期…]  <<<XHS_END>>>
#     <<<XHS_2_START>>>   HR方案决策版大纲，包含方案名称、适用对象、预算参考…  <<<XHS_2_END>>>
#   整段实质 107 字 >= 30，被 MIN_COPY_DISTRIBUTABLE 放行 ——
#   而该守卫第 147 行注释明写它的目的正是「杜绝标记齐全但正文全空」。
#
# 根因：**守卫的粒度是「整段」，用户消费的粒度是「单个平台槽位」**，两者不在同一层级。
#   手机端 `PlatformCopyParser.parseAvailablePlatforms` 是按槽位独立出按钮的，
#   于是用户点「规避营销版」拿到的就是那句说明文字。与 staleCode 那次同源：闸门测错了对象。
#
# 修法：按槽位判定，下发前把「占位骨架 / 实质不足」的槽位从文案里剔除（仅作用于下发载荷，
#   不动磁盘上的原始文件）。若剔除后已无真实槽位，整段实质字数自然 < 30，
#   手机端既有逻辑会整块置灰并标红「文案缺失」，无需更新 APK。
# ============================================================================
MIN_PLATFORM_SUBSTANCE = 30

# ============================================================================
# 【列表载荷瘦身】2026-09-20
# 实测 /api/online/works 全量响应 2751.8 KB 的构成：
#     copyText    1149.4 KB (41.8%)   ← 客户端要（渲染平台按钮），保留
#     searchBlob  1132.6 KB (41.2%)   ← **仅服务端关键词检索用**，两端客户端都不解析
#     path          91.4 KB ( 3.3%)   ← 客户端要（「复制路径」按钮），保留
#     slotGuard     39.0 KB ( 1.4%)   ← 槽位守卫诊断信息，两端客户端都不解析
# 已核对 android/ 与 ios/ 全仓：searchBlob / slotGuard 命中数为 0。
# 故从**列表响应**里剥离这两个字段（体积立减 ~43%），
# 服务端内部检索仍用完整 dict（work_text_blob 依赖 searchBlob），不受影响。
# ============================================================================
GZIP_MIN_BYTES = 1024
# 【DSH-114】作品扫描结果缓存时长（秒）。
# ⚠️ 之前写死 5.0，而一次全量扫描实测 **5.2~10 秒**（473 个作品，逐个读 文案.txt +
# 枚举图片 + 跑槽位守卫正则）。**扫描耗时 > 缓存时长 ⇒ 缓存永远命中不了**，
# 每一次 /api/online/status 都在全库重扫 —— 手机端「正在连接电脑在线相册…」
# 干等 8~11 秒的根因就在这里（实测三次间隔 7 秒的请求，分别耗时 11.4 / 10.6 / 8.0 秒）。
# 改成 30 秒后：命中即毫秒级返回。
# 新鲜度由 DSH-110 的 watchdog 与毫秒级剪枝兜底 —— 发现增删改立即作废缓存
# TTL 设为 120s，避免扫描耗时(>16s)超过缓存时长导致无限重扫；新鲜度由 60s watchdog 与写操作即时失效兜底
SCAN_CACHE_TTL = 120.0
# DSH-117：refresh=1（强制全盘扫描）的最小间隔。
# 手机端下拉刷新连点、或多部手机同一秒一起下拉，会在几秒内叠 N 次 5~10 秒的全盘
# 扫描 —— 每次都要读完 473 套作品的文案文件，请求直接堆积成假死。
# 限速后：窗口内的第二次及以后一律读缓存（数据新鲜度仍由 60 秒 watchdog 兜底）。
FORCE_SCAN_MIN_INTERVAL = 3.0
# DSH-128：「作品被移走后还能按 id 找回」登记表（WorkScanner._moved_works）的上限。
# 这里存的不是路径字符串，而是**完整作品对象**（含 copyText —— V4.5 全系 11 个版本
# 的文案，外加 images 列表），单条就是几 KB 到十几 KB。此前只增不减，
# 服务常驻几个月就是上万条 ⇒ 常驻内存单调涨到上百 MB 且零报错。
# 800 条足够覆盖「最近移走的作品」，按作品库现规模相当于几个月的使用量。
MOVED_WORKS_LIMIT = 800
_WIRE_OMIT_FIELDS = ("searchBlob", "slotGuard", "_sourceLookup", "_liveSources")

# ── 跨端视图模式实时联动状态 (手机端 <-> 电脑端双向同步) ──────────────────────
_VIEW_STATE_LOCK = threading.Lock()
_VIEW_STATE_FILE = str(Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DeviceShareHub" / "Gallery" / "view-state.json")
_VIEW_STATE_MEM: Optional[Dict[str, Any]] = None
VALID_VIEW_MODES = ("grid", "list", "compare")


def get_gallery_view_state() -> Dict[str, Any]:
    """读取当前全局跨端视图模式状态（grid=图标视图, list=列表视图, compare=对比视图）。"""
    global _VIEW_STATE_MEM
    with _VIEW_STATE_LOCK:
        if _VIEW_STATE_MEM is not None:
            return dict(_VIEW_STATE_MEM)
        state: Dict[str, Any] = {"viewMode": "grid", "updatedAt": 0, "updatedBy": "default"}
        try:
            if os.path.exists(_VIEW_STATE_FILE):
                with open(_VIEW_STATE_FILE, "r", encoding="utf-8-sig") as fp:
                    loaded = json.load(fp)
                if isinstance(loaded, dict) and loaded.get("viewMode") in VALID_VIEW_MODES:
                    state["viewMode"] = loaded["viewMode"]
                    state["updatedAt"] = int(loaded.get("updatedAt") or 0)
                    state["updatedBy"] = str(loaded.get("updatedBy") or "default")
        except Exception:
            pass
        _VIEW_STATE_MEM = state
        return dict(_VIEW_STATE_MEM)


def set_gallery_view_state(view_mode: str, updated_by: str = "unknown") -> Dict[str, Any]:
    """更新并持久化全局跨端视图模式状态。"""
    global _VIEW_STATE_MEM
    vm = (view_mode or "").strip().lower()
    if vm not in VALID_VIEW_MODES:
        vm = "grid"
    now_ms = int(time.time() * 1000)
    with _VIEW_STATE_LOCK:
        state: Dict[str, Any] = {
            "viewMode": vm,
            "updatedAt": now_ms,
            "updatedBy": (updated_by or "unknown").strip() or "unknown",
        }
        _VIEW_STATE_MEM = state
        try:
            os.makedirs(os.path.dirname(_VIEW_STATE_FILE), exist_ok=True)
            tmp_p = _VIEW_STATE_FILE + ".tmp"
            with open(tmp_p, "w", encoding="utf-8") as fp:
                json.dump(state, fp, ensure_ascii=False, indent=2)
            os.replace(tmp_p, _VIEW_STATE_FILE)
        except Exception:
            pass
        return dict(state)


_LIVE_STUDIO_LOCK = threading.Lock()
_LIVE_STUDIO_JOBS: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_LIVE_STUDIO_JOB_LIMIT = 30
_LIVE_ENGINE_CACHE_LOCK = threading.Lock()
_LIVE_ENGINE_CACHE: Dict[str, Any] = {"ts": 0.0, "data": None}
_LOCAL_STATS_LOCK = threading.Lock()
_LOCAL_STATS_FALLBACK = None


def _get_active_transfer_stats_store():
    global _LOCAL_STATS_FALLBACK
    bridge = getattr(OnlineGalleryHandler, "bridge", None)
    if bridge is not None and getattr(bridge, "stats_store", None) is not None:
        return bridge.stats_store
    with _LOCAL_STATS_LOCK:
        if _LOCAL_STATS_FALLBACK is None:
            from remote_catalog_bridge import LocalTransferStatsStore  # type: ignore
            local_app = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
            _LOCAL_STATS_FALLBACK = LocalTransferStatsStore(
                Path(local_app) / "zwm-device-share-hub" / "transfer_stats.json"
            )
        return _LOCAL_STATS_FALLBACK


def _zhipu_key_file_path() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(local_app) / "zwm-device-share-hub" / "zhipu_api_key.txt"


def _get_zhipu_api_key() -> str:
    env_key = os.environ.get("ZHIPUAI_API_KEY", "").strip()
    if env_key:
        return env_key
    p = _zhipu_key_file_path()
    try:
        if p.is_file():
            return p.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return ""


def _save_zhipu_api_key(raw_key: str) -> None:
    cleaned = (raw_key or "").strip()
    p = _zhipu_key_file_path()
    if not cleaned:
        try:
            if p.exists():
                p.unlink()
        except OSError:
            pass
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(cleaned, encoding="utf-8")
    with _LIVE_ENGINE_CACHE_LOCK:
        _LIVE_ENGINE_CACHE["ts"] = 0.0
        _LIVE_ENGINE_CACHE["data"] = None


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:4] + "..." + key[-4:]


def _load_live_lab():
    lab_dir = Path(__file__).resolve().parents[2] / "live-studio-app" / "experiments" / "live_lab"
    if lab_dir.is_dir() and str(lab_dir) not in sys.path:
        sys.path.insert(0, str(lab_dir))
    import live_lab  # type: ignore
    return live_lab


def _find_gflow_executable() -> Optional[str]:
    for candidate in (
        shutil.which("gflow"),
        os.path.join(os.path.expanduser("~"), ".local", "bin", "gflow.EXE"),
        os.path.join(os.path.expanduser("~"), ".local", "bin", "gflow.exe"),
        os.path.join(os.path.expanduser("~"), ".local", "bin", "gflow"),
    ):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _gflow_subprocess_env() -> Dict[str, str]:
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    if not (env.get("GFLOW_CLI_BROWSER_PROXY") or env.get("HTTPS_PROXY") or env.get("HTTP_PROXY")):
        default_proxy = "http://127.0.0.1:17897"
        env["GFLOW_CLI_BROWSER_PROXY"] = default_proxy
        env["HTTP_PROXY"] = default_proxy
        env["HTTPS_PROXY"] = default_proxy
    return env


def _probe_live_engines(force: bool = False) -> Dict[str, Any]:
    now = time.monotonic()
    with _LIVE_ENGINE_CACHE_LOCK:
        cached = _LIVE_ENGINE_CACHE.get("data")
        ttl = 300.0 if (cached and cached.get("google_flow", {}).get("ready")) else 60.0
        if not force and cached is not None and (now - float(_LIVE_ENGINE_CACHE.get("ts") or 0.0)) < ttl:
            return dict(cached)

    zhipu_key = _get_zhipu_api_key()
    zhipu_info: Dict[str, Any] = {
        "ready": bool(zhipu_key),
        "hasKey": bool(zhipu_key),
        "model": "cogvideox-flash",
        "keyMasked": _mask_key(zhipu_key),
    }

    gflow_cmd = _find_gflow_executable()
    prev_flow = (cached or {}).get("google_flow") if isinstance(cached, dict) else None
    flow_info: Dict[str, Any] = dict(prev_flow) if isinstance(prev_flow, dict) else {
        "ready": False,
        "installed": bool(gflow_cmd),
        "command": gflow_cmd or "",
        "credits": None,
        "reason": "未安装 gflow CLI" if not gflow_cmd else "后台检测中",
    }

    immediate = {
        "local": {"ready": True},
        "zhipu": zhipu_info,
        "google_flow": flow_info,
    }
    with _LIVE_ENGINE_CACHE_LOCK:
        _LIVE_ENGINE_CACHE["ts"] = now
        _LIVE_ENGINE_CACHE["data"] = immediate
        if _LIVE_ENGINE_CACHE.get("probing"):
            return dict(immediate)
        _LIVE_ENGINE_CACHE["probing"] = bool(gflow_cmd)

    if gflow_cmd:
        def _bg_probe() -> None:
            new_flow = {
                "ready": False,
                "installed": True,
                "command": gflow_cmd,
                "credits": None,
                "reason": "",
            }
            try:
                proc = subprocess.run(
                    [gflow_cmd, "credits", "list"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=_gflow_subprocess_env(),
                    timeout=5,
                    check=False,
                )
                combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                m = re.search(r"Total credits:\s*(\d+)", combined)
                if proc.returncode == 0 and m:
                    credits = int(m.group(1))
                    new_flow["credits"] = credits
                    new_flow["ready"] = credits > 0
                    new_flow["reason"] = "" if credits > 0 else "Google Flow 积分为 0"
                else:
                    auth_proc = subprocess.run(
                        [gflow_cmd, "auth", "status"],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        env=_gflow_subprocess_env(),
                        timeout=5,
                        check=False,
                    )
                    auth_out = ((auth_proc.stdout or "") + " " + (auth_proc.stderr or "")).lower()
                    if auth_proc.returncode == 0 and "not" not in auth_out and "expired" not in auth_out:
                        new_flow["ready"] = True
                    else:
                        new_flow["reason"] = (combined or auth_out or "Google Flow 未登录或网络不可达")[:160]
            except Exception as exc:
                new_flow["reason"] = str(exc)[:160]
            finally:
                with _LIVE_ENGINE_CACHE_LOCK:
                    cur = dict(_LIVE_ENGINE_CACHE.get("data") or immediate)
                    cur["google_flow"] = new_flow
                    _LIVE_ENGINE_CACHE["data"] = cur
                    _LIVE_ENGINE_CACHE["ts"] = time.monotonic()
                    _LIVE_ENGINE_CACHE["probing"] = False

        threading.Thread(target=_bg_probe, daemon=True).start()

    return dict(immediate)


class _UrllibZhipuVideos:
    """Zero-dependency fallback when zhipuai SDK package is absent."""

    def __init__(self, api_key: str, timeout: int = 25):
        self.api_key = api_key
        self.timeout = timeout

    def _req(self, url: str, body: Optional[Dict[str, Any]] = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST" if data is not None else "GET",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def generations(self, model: str, image_url: str, prompt: str):
        obj = self._req(
            "https://open.bigmodel.cn/api/paas/v4/videos/generations",
            {"model": model, "image_url": image_url, "prompt": prompt},
        )
        return type("Task", (), {"id": obj.get("id")})()

    def retrieve_videos_result(self, id: str):
        obj = self._req(f"https://open.bigmodel.cn/api/paas/v4/async-result/{id}")
        vids = [type("Vid", (), {"url": v.get("url", "")})() for v in (obj.get("video_result") or []) if isinstance(v, dict)]
        return type("Res", (), {"task_status": obj.get("task_status", ""), "video_result": vids})()


_COVER_PREP_LOCKS_GUARD = threading.Lock()
_COVER_PREP_LOCKS: Dict[str, threading.Lock] = {}
_VIDEO_COVER_CACHE_DIR = os.path.join(tempfile.gettempdir(), "dsh-video-cover-cache")
_VIDEO_COVER_CACHE_MAX_FILES = 20
_VIDEO_COVER_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def _find_ffmpeg_bin() -> Optional[str]:
    """Locate ffmpeg without requiring PATH on Windows workstations."""
    candidates = [
        os.environ.get("FFMPEG_BIN", "").strip(),
        motion_photo.find_ffmpeg() if motion_photo else None,
        shutil.which("ffmpeg"),
        r"D:\Program Files\江湖工具箱\JHlib\ffmpeg\ffmpeg.exe",
        r"D:\Program Files\JYToolBox剪大神\ffmpeg.exe",
        r"D:\Program Files\多多快剪\Tool\ffmpeg.exe",
        r"D:\Program Files\CR综合处理-首选（视频批量，不要更新）\CR综合处理-1652\ffmpeg\ffmpeg.exe",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return cand
    return None


def _probe_video_params(ffmpeg_bin: str, video_path: str) -> Dict[str, Any]:
    params: Dict[str, Any] = {
        "width": 1080,
        "height": 1440,
        "fps": "30",
        "tbn": "15360",
        "profile": "high",
        "has_audio": False,
        "sample_rate": "44100",
        "channels": 2,
        "channel_layout": "stereo",
    }
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-i", video_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        info = res.stderr or ""
        vm = re.search(r"Stream #.*Video:\s*([^,\s]+)(?:\s*\(([^)]+)\))?.*?(\d{2,5})x(\d{2,5})", info)
        if vm:
            prof = (vm.group(2) or "").strip().lower()
            if prof in ("baseline", "main", "high"):
                params["profile"] = prof
            w, h = int(vm.group(3)), int(vm.group(4))
            if w > 0 and h > 0:
                params["width"] = w - (w % 2)
                params["height"] = h - (h % 2)
            fps_m = re.search(r"(\d+(?:\.\d+)?)\s*fps", info)
            if fps_m:
                params["fps"] = fps_m.group(1)
            tbn_m = re.search(r"(\d+)\s*tbn", info)
            if tbn_m and int(tbn_m.group(1)) > 0:
                params["tbn"] = tbn_m.group(1)
        am = re.search(r"Stream #.*Audio:\s*.*?(\d{4,6})\s*Hz,\s*([^,\s]+)", info)
        if am:
            params["has_audio"] = True
            params["sample_rate"] = am.group(1)
            ch_txt = am.group(2).strip().lower()
            if ch_txt == "mono":
                params["channels"] = 1
                params["channel_layout"] = "mono"
            else:
                params["channels"] = 2
                params["channel_layout"] = "stereo"
    except Exception:
        pass
    return params


def _prune_video_cover_cache() -> None:
    try:
        if not os.path.isdir(_VIDEO_COVER_CACHE_DIR):
            return
        files = []
        for entry in os.scandir(_VIDEO_COVER_CACHE_DIR):
            if entry.is_file() and entry.name.lower().endswith(".mp4"):
                try:
                    files.append((entry.stat().st_mtime, entry.path))
                except OSError:
                    continue
        if len(files) <= _VIDEO_COVER_CACHE_MAX_FILES:
            return
        files.sort(reverse=True)
        for _, old_path in files[_VIDEO_COVER_CACHE_MAX_FILES:]:
            try:
                os.remove(old_path)
            except OSError:
                pass
    except Exception:
        pass


def _build_cover_prepended_video(video_path: str, cover_path: str, work_id: str) -> Tuple[str, bool]:
    """Prepend a 0.1s cover still as frame 1 without re-encoding the main video body.

    Returns `(path_to_serve, injected_bool)`. Any failure falls back to raw `video_path`.
    """
    try:
        v_st = os.stat(video_path)
        c_st = os.stat(cover_path)
        raw_key = f"{work_id}|{getattr(v_st, 'st_mtime_ns', int(v_st.st_mtime * 1e9))}|{v_st.st_size}|{os.path.basename(cover_path)}|{getattr(c_st, 'st_mtime_ns', int(c_st.st_mtime * 1e9))}|{c_st.st_size}|v1"
        digest = hashlib.sha256(raw_key.encode("utf-8", errors="replace")).hexdigest()[:20]
        os.makedirs(_VIDEO_COVER_CACHE_DIR, exist_ok=True)
        cached_path = os.path.join(_VIDEO_COVER_CACHE_DIR, f"{digest}.mp4")
        with _COVER_PREP_LOCKS_GUARD:
            key_lock = _COVER_PREP_LOCKS.setdefault(digest, threading.Lock())
        with key_lock:
            if os.path.isfile(cached_path) and os.path.getsize(cached_path) > 0:
                try:
                    os.utime(cached_path, None)
                except OSError:
                    pass
                return cached_path, True

            ffmpeg_bin = _find_ffmpeg_bin()
            if not ffmpeg_bin:
                return video_path, False

            meta = _probe_video_params(ffmpeg_bin, video_path)
            w, h = meta["width"], meta["height"]
            fps = meta["fps"]
            tbn = meta["tbn"]
            profile = meta["profile"]
            with tempfile.TemporaryDirectory(prefix="dsh_cov_") as td:
                head_mp4 = os.path.join(td, "head.mp4")
                list_txt = os.path.join(td, "list.txt")
                tmp_out = os.path.join(td, "out.mp4")
                cmd_head = [
                    ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                    "-loop", "1", "-framerate", str(fps), "-t", "0.1", "-i", cover_path,
                ]
                if meta["has_audio"]:
                    cmd_head += [
                        "-f", "lavfi", "-t", "0.1",
                        "-i", f"anullsrc=channel_layout={meta['channel_layout']}:sample_rate={meta['sample_rate']}",
                    ]
                cmd_head += [
                    "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,format=yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-profile:v", profile, "-level:v", "4.0",
                    "-video_track_timescale", str(tbn), "-pix_fmt", "yuv420p", "-r", str(fps),
                ]
                if meta["has_audio"]:
                    cmd_head += [
                        "-c:a", "aac", "-ar", str(meta["sample_rate"]),
                        "-ac", str(meta["channels"]), "-b:a", "192k",
                    ]
                cmd_head += ["-shortest", head_mp4]

                r1 = subprocess.run(cmd_head, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
                if r1.returncode != 0 or not os.path.isfile(head_mp4) or os.path.getsize(head_mp4) == 0:
                    print(f"[video-cover] head encode failed: {r1.stderr.strip()[:240]}")
                    return video_path, False

                def _ff_escape(p: str) -> str:
                    return p.replace("\\", "/").replace("'", "'\\''")

                with open(list_txt, "w", encoding="utf-8") as lf:
                    lf.write(f"file '{_ff_escape(head_mp4)}'\n")
                    lf.write(f"file '{_ff_escape(video_path)}'\n")

                r2 = subprocess.run(
                    [
                        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                        "-f", "concat", "-safe", "0", "-i", list_txt,
                        "-c", "copy", "-movflags", "+faststart", tmp_out,
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=25,
                )
                if r2.returncode != 0 or not os.path.isfile(tmp_out) or os.path.getsize(tmp_out) <= v_st.st_size * 0.5:
                    print(f"[video-cover] concat failed: {r2.stderr.strip()[:240]}")
                    return video_path, False

                part_target = cached_path + f".part.{os.getpid()}.{threading.get_ident()}"
                shutil.copyfile(tmp_out, part_target)
                os.replace(part_target, cached_path)
            _prune_video_cover_cache()
            return cached_path, True
    except Exception as exc:
        print(f"[video-cover] fallback to raw video: {exc}")
        return video_path, False


def _normalize_ai_clip_mp4(raw_mp4: Path, out_mp4: Path, target_duration: float = 2.2) -> Path:
    ffmpeg_bin = motion_photo.find_ffmpeg() if motion_photo else shutil.which("ffmpeg")
    if not ffmpeg_bin:
        shutil.copyfile(raw_mp4, out_mp4)
        return out_mp4
    dur = max(1.2, min(3.0, float(target_duration or 2.2)))
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-i",
            str(raw_mp4),
            "-t",
            f"{dur:.2f}",
            "-an",
            "-vf",
            "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        check=True,
        timeout=90,
    )
    return out_mp4


def _run_gflow_i2v(in_path: Path, out_mp4: Path, aspect: str, prompt: str, timeout: int = 180) -> Path:
    gflow_cmd = _find_gflow_executable()
    if not gflow_cmd:
        raise RuntimeError("电脑端未安装 gflow CLI")
    proc = subprocess.run(
        [
            gflow_cmd,
            "video",
            "i2v",
            prompt,
            "--initial-frame",
            str(in_path),
            "--aspect",
            aspect,
            "--out-file",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_gflow_subprocess_env(),
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 1024:
        err_msg = ((proc.stderr or "") or (proc.stdout or "")).strip() or f"gflow exit {proc.returncode}"
        raise RuntimeError(err_msg[:200])
    return out_mp4


def _run_zhipu_i2v(raw_bytes: bytes, ext: str, out_mp4: Path, prompt: str, timeout: int = 180) -> Path:
    api_key = _get_zhipu_api_key()
    if not api_key:
        raise RuntimeError("尚未配置智谱 API Key")
    lab = _load_live_lab()
    mime = "image/png" if ext.lower() == ".png" else "image/jpeg"
    data_url = f"data:{mime};base64,{base64.b64encode(raw_bytes).decode('ascii')}"
    try:
        from zhipuai import ZhipuAI  # type: ignore
        client = ZhipuAI(api_key=api_key, timeout=20, max_retries=0)
    except ImportError:
        client = type("FallbackClient", (), {"videos": _UrllibZhipuVideos(api_key)})()
    video_url = lab.request_zhipu(data_url, prompt, allow_network=True, client=client, timeout=timeout, poll=4)
    req = urllib.request.Request(video_url, headers={"User-Agent": "DeviceShareHub/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        out_mp4.write_bytes(resp.read())
    return out_mp4


def _get_live_config_payload() -> Dict[str, Any]:
    if motion_photo is not None:
        cfg = motion_photo.load_live_config()
        sig = motion_photo.config_signature(cfg)
        presets = list(motion_photo.MOTION_PRESETS)
    else:
        cfg = {"mode": "zoom_in", "ratio": 1.06, "duration": 2.5, "fps": 30}
        sig = "default"
        presets = []
    return {"config": cfg, "signature": sig, "presets": presets}


def _resolve_live_query_config(query: Dict[str, List[str]]) -> Dict[str, Any]:
    base = motion_photo.load_live_config() if motion_photo is not None else {"mode": "natural_hold", "ratio": 1.018, "duration": 1.6, "fps": 30}
    override: Dict[str, Any] = dict(base)
    if query.get("live_mode", [""])[0].strip():
        override["mode"] = query["live_mode"][0].strip()
        if override["mode"] != base.get("mode") and "handheld_push_drift_v1" in (override["mode"], base.get("mode")):
            override["ratio"] = 1.116 if override["mode"] == "handheld_push_drift_v1" else 1.018
            override["duration"] = 2.0 if override["mode"] == "handheld_push_drift_v1" else 1.6
    if query.get("live_ratio", [""])[0].strip():
        override["ratio"] = query["live_ratio"][0].strip()
    if query.get("live_duration", [""])[0].strip():
        override["duration"] = query["live_duration"][0].strip()
    return motion_photo.normalize_live_config(override) if motion_photo is not None else override

# gzip 结果缓存。实测瘦身后的全量列表 1568.5 KB，gzip.compress(body, 6) 要烧约 66 ms CPU，
# 而这份内容在两次扫描之间是**字节级不变**的（手机端一次进页面只发一次请求，
# 但计时探测/重试/多端同时打开都会重复打）。故缓存压缩结果。
# 键用**内容摘要**而非"扫描时间戳"：blake2b 摘要 1.5 MB 约 1~2 ms，
# 比重新压缩便宜 30 倍以上，且天然没有"数据变了但键没变"的陈旧风险。
_GZIP_CACHE: "OrderedDict[bytes, bytes]" = OrderedDict()
_GZIP_CACHE_MAX = 6
_GZIP_LOCK = threading.Lock()
_gzip_hit = 0
_gzip_miss = 0


def gzip_bytes(body: bytes, level: int = 6) -> bytes:
    """压缩并缓存结果（内容寻址）。"""
    global _gzip_hit, _gzip_miss
    key = hashlib.blake2b(body, digest_size=16).digest()
    with _GZIP_LOCK:
        hit = _GZIP_CACHE.get(key)
        if hit is not None:
            _GZIP_CACHE.move_to_end(key)
            _gzip_hit += 1
            return hit
        _gzip_miss += 1
    gz = gzip.compress(body, level)
    with _GZIP_LOCK:
        _GZIP_CACHE[key] = gz
        while len(_GZIP_CACHE) > _GZIP_CACHE_MAX:
            _GZIP_CACHE.popitem(last=False)
    return gz


def gzip_cache_health() -> Dict[str, Any]:
    with _GZIP_LOCK:
        total = _gzip_hit + _gzip_miss
        return {
            "hit": _gzip_hit,
            "miss": _gzip_miss,
            "hitRate": round(_gzip_hit / total, 4) if total else 0.0,
            "entries": len(_GZIP_CACHE),
            "maxEntries": _GZIP_CACHE_MAX,
        }


def slim_works_for_wire(works: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """列表接口下发给客户端前剥离客户端不解析的重字段。

    ⚠️ 只剥响应副本，不改 self._cached_works / _works_by_id 里的原始 dict，
    否则服务端的 searchBlob 关键词过滤会失效。
    """
    if not works:
        return works
    return [{k: v for k, v in w.items() if k not in _WIRE_OMIT_FIELDS} for w in works]


# 形如 <<<MK_START>>> … <<<MK_END>>>（MK 可为 XHS / XHS_2 / DOUYIN / 任意中文标记）
_PLATFORM_BLOCK_RE = re.compile(
    r"<<<([A-Za-z0-9_\u4e00-\u9fa5]+)_START>>>[\r\n]*(.*?)[\r\n]*<<<\1_END>>>",
    re.S,
)

# 模板占位语特征：产线只落了骨架、没跑填充步骤时出现的「指令式说明」，不是真实文案。
# 注意必须作用在**带括号的原文**上（占位语常被 [] 包裹）。
_PLACEHOLDER_SLOT_RE = re.compile(
    r"抖音短平快口播脚本"
    r"|痛点切入\s*[+＋]\s*亮点\s*[+＋]\s*留资号召"
    r"|小红书主标题"
    r"|\[小红书种草正文"
    r"|\[?\s*\d{1,3}\s*个?同行热门话题标签\s*\]?"
    r"|HR方案决策版大纲"
    r"|包含方案名称、适用对象、预算参考"
    r"|拒绝空话\]"
    r"|待补充|此处填写|请填写|【待填】|\bTODO\b"
)


def is_placeholder_slot(text: str) -> bool:
    """槽位正文是否为「模板占位说明」而非真实文案。"""
    return bool(text) and bool(_PLACEHOLDER_SLOT_RE.search(str(text)))


def audit_platform_slots(copy_text: str) -> Dict[str, Any]:
    """逐槽位体检（只读，不改文案）。用于 /status 诊断与测试断言。"""
    out = {"slots": [], "dropped": [], "keptCount": 0, "droppedCount": 0}
    if not copy_text:
        return out
    for m in _PLATFORM_BLOCK_RE.finditer(copy_text):
        marker, body = m.group(1), m.group(2)
        n = copy_substance_len(body)
        bad = (n < MIN_PLATFORM_SUBSTANCE) or is_placeholder_slot(body)
        rec = {"marker": marker, "substance": n,
               "head": body.strip()[:48], "placeholder": is_placeholder_slot(body)}
        out["slots"].append(rec)
        if bad:
            out["dropped"].append(rec)
        else:
            out["keptCount"] += 1
    out["droppedCount"] = len(out["dropped"])
    return out


def sanitize_platform_copy(copy_text: str) -> "tuple[str, Dict[str, Any]]":
    """剔除占位/过薄槽位，返回 (净化后文案, 诊断)。

    用「按 span 删除」而不是「按块重建」，这样可原样保留头部标记
    (`<<<COPY_FORMAT:n>>>`) 以及 `<<<VERSION_START:名>>>` 这类本函数不解析的块。
    """
    diag = audit_platform_slots(copy_text)
    if not copy_text or not diag["dropped"]:
        return copy_text, diag

    spans = []
    for m in _PLATFORM_BLOCK_RE.finditer(copy_text):
        body = m.group(2)
        if (copy_substance_len(body) < MIN_PLATFORM_SUBSTANCE) or is_placeholder_slot(body):
            spans.append(m.span())

    out = copy_text
    for s, e in reversed(spans):          # 从后往前删，避免下标位移
        out = out[:s] + out[e:]
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out, diag


def splice_platform_copy(original_full_text: str, version_key: str, new_slot_text: str) -> str:
    """DSH-138: 若原文是多槽位文案，且 new_slot_text 为单一版本内容，
    则精确定向替换对应槽位，保护其他平台槽位不丢失。
    支持 <<<VERSION_START>>>、<<<MK_START>>> 与 --- 方案X：... --- 三大协议。
    """
    if not original_full_text:
        return new_slot_text
    if "<<<COPY_FORMAT" in new_slot_text or "_START>>>" in new_slot_text:
        return new_slot_text

    v_trimmed = (version_key or "").strip()
    if not v_trimmed:
        return new_slot_text

    v_upper = v_trimmed.upper()
    alias_map = {
        "种草版": "XHS", "小红书": "XHS", "XHS": "XHS", "红书种草": "XHS", "自然种草": "XHS",
        "大纲方案版": "XHS_2", "方案版": "XHS_2", "XHS2": "XHS_2", "XHS_2": "XHS_2", "红书大纲": "XHS_2",
        "短文精选版": "XHS_3", "精选版": "XHS_3", "XHS3": "XHS_3", "XHS_3": "XHS_3",
        "规避营销版": "DOUYIN", "抖音": "DOUYIN", "抖音探店": "DOUYIN", "DOUYIN": "DOUYIN", "抖音无营销": "DOUYIN", "抖音避坑": "DOUYIN", "抖音攻略": "DOUYIN",
        "公众号版": "WECHAT", "微信": "WECHAT", "WECHAT": "WECHAT",
        "HR决策版": "HR", "HR": "HR", "决策版": "HR",
    }
    target_marker = alias_map.get(v_trimmed, v_upper)

    # 1. 尝试匹配 <<<VERSION_START: tag>>> ... <<<VERSION_END>>>
    version_pat = re.compile(r"(?s)<<<VERSION_START:\s*([^>\r\n]+?)\s*>>>[\r\n]*(.*?)[\r\n]*<<<VERSION_END>>>")
    def _repl_ver(m):
        tag = m.group(1).strip()
        matched = (tag == v_trimmed or tag.upper() == v_upper or tag.upper() == target_marker
                   or alias_map.get(tag) == target_marker
                   or v_trimmed in tag or tag in v_trimmed)
        if matched:
            return f"<<<VERSION_START:{tag}>>>\n{new_slot_text.strip()}\n<<<VERSION_END>>>"
        return m.group(0)

    replaced_ver, count_ver = version_pat.subn(_repl_ver, original_full_text)
    if count_ver > 0:
        return replaced_ver

    # 2. 尝试匹配 <<<MK_START>>> ... <<<MK_END>>>
    def _repl_marker(m):
        m_tag = m.group(1)
        matched = (m_tag.upper() == target_marker or m_tag.upper() == v_upper or m_tag == v_trimmed
                   or alias_map.get(m_tag) == target_marker)
        if matched:
            return f"<<<{m_tag}_START>>>\n{new_slot_text.strip()}\n<<<{m_tag}_END>>>"
        return m.group(0)

    replaced_mk, count_mk = _PLATFORM_BLOCK_RE.subn(_repl_marker, original_full_text)
    if count_mk > 0:
        return replaced_mk

    # 3. 尝试匹配 Format 3 方案分隔格式：--- 方案X：... ---
    plan_pat = re.compile(r"(?m)^(---+\s*方案(?:\d+|[一二三四五六七八九十]+)[：:]\s*([^\r\n]+?)\s*---+\s*$)")
    matches = list(plan_pat.finditer(original_full_text))
    if matches:
        target_idx = -1
        for idx, match in enumerate(matches):
            hdr_name = match.group(2).strip()
            if (v_trimmed in hdr_name or hdr_name in v_trimmed
                    or alias_map.get(hdr_name) == target_marker
                    or ("种草" in v_trimmed and "种草" in hdr_name)
                    or ("大纲" in v_trimmed and ("大纲" in hdr_name or "决策" in hdr_name))
                    or ("HR" in v_trimmed and "HR" in hdr_name)
                    or ("抖音" in v_trimmed and "抖音" in hdr_name)):
                target_idx = idx
                break

        if target_idx >= 0:
            target_match = matches[target_idx]
            content_start = target_match.end()
            content_end = matches[target_idx + 1].start() if target_idx + 1 < len(matches) else len(original_full_text)
            header_str = target_match.group(1)
            before = original_full_text[:content_start]
            after = original_full_text[content_end:]
            return f"{before}\n\n{new_slot_text.strip()}\n\n{after}"

    return new_slot_text




def work_text_blob(w: dict, with_title: bool = True) -> str:
    """作品的关键词匹配文本：标题/目的地 + 搜索专用正文（回退 copyText）。"""
    blob = (w.get("searchBlob") or w.get("copyText") or "")
    if with_title:
        return (w.get("rawTitle", "") or w.get("title", "")) + " " + blob
    return (w.get("title", "") or "") + " " + (w.get("destination", "") or "") + " " + blob

DESTINATIONS = [
    # 专题与游戏类优先
    "游戏", "中秋", "国庆",
    # 具体目的地与景区优先检测
    "舟山海岛", "舟山", "嵊泗", "安吉", "莫干山", "千岛湖", "桐庐", "象山", "临安",
    "余杭", "宜兴溧阳", "溧阳", "宜兴", "乌镇", "黄山", "崇明", "阳澄湖", "西山岛",
    "宁波", "绍兴", "温州", "台州", "金华", "义乌", "南京", "无锡", "湖州",
    # 核心大城市及宏观主题
    "苏州", "杭州", "上海", "江浙沪"
]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

# 【2026-10-25 治本一】「发送即归档」的落点统一为 `_已发送`。
# 规则（用户 10-25 明确定义）：
#   1. 电脑端把文件发送到设备成功后，由电脑把**本地源文件**物理移到 `成品库/_已发送/`；
#   2. 手机端发送就是发送，不计数、不排倒计时、不物理搬家；
#   3. `_已发送` 以 `_` 开头 ⇒ 天然不参与扫描；不存在时服务启动自动创建。
# 历史遗留名（`_已发送1次（微信公众号可发）` 等）继续列入忽略表，避免旧目录被扫进来。
SENT_FOLDER = "_已发送"
SENT_FOLDER_LEGACY = (
    "_已发送1次（微信公众号可发）",
    "已发送1次（微信公众号可发）",
    "_已发送2次（其他平台可发）",
    "已发送2次（其他平台可发）",
    "已发送一次",
)
# 【2026-11-17 用户口径】HR 成品进驻统一成品库，单独回收站物理隔离：携程与微信主业不分发 HR 资料，防止污染主业发稿池
HR_SENT_FOLDER = "_HR已发送"
HR_GARBAGE_FOLDER = "_HR垃圾作品样本"


def is_hr_work(work: Dict[str, Any]) -> bool:
    """判定作品是否属于行政 HR / HR资料体系（与携程/微信等团建主业物理隔离）。"""
    if not isinstance(work, dict):
        return False
    path = (work.get("path") or "").replace("/", "\\")
    dest = (work.get("destination") or "").strip()
    cat = (work.get("category") or "").strip()
    for kw in ("HR资料成品", "行政HR成品", "行政HR资料号", "行政HR", "HR资料"):
        if kw in path:
            return True
    for kw in ("HR资料", "行政HR", "HR"):
        if dest == kw or cat == kw:
            return True
    return False


def ensure_sent_folder(root: str) -> str:
    """确保普通与 HR 专属归档目录存在（不存在就创建），返回普通已发送绝对路径。

    只在服务启动/扫描时调用，失败不抛异常（只读盘、无网络时也不能拦住扫描）。
    """
    path = os.path.join(root, SENT_FOLDER)
    for folder_name in (SENT_FOLDER, HR_SENT_FOLDER, HR_GARBAGE_FOLDER, "_垃圾作品样本"):
        target_p = os.path.join(root, folder_name)
        try:
            os.makedirs(target_p, exist_ok=True)
        except Exception as exc:
            print(f"[Warn] 创建「{folder_name}」目录失败：{exc}")
    return path

# 产线标准布局：成品图不一定在作品根目录，也可能在 `产出素材/` 子目录里。
# 【2026-09-21 修】老实现只 os.listdir 看顶层 ⇒ 图在子目录的 103 套作品
# 在手机在线相册里完全不可见（实测 totalWorks 389，磁盘实为 483）。
IMAGE_SUBDIR_FALLBACKS = ("产出素材",)

# 内存缩略图缓存 (cache_key -> bytes)，带 LRU 淘汰。
# ⚠️ 2026-09-20 修复：此前 THUMB_CACHE 只有声明、从未被读取（死代码），
#    每个缩略图请求都要读磁盘、冷缓存时还要跑 PIL，是手机端「一直在读取」的放大器。
THUMB_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
THUMB_CACHE_LOCK = threading.Lock()
# DSH-182：500 → 1500。385 套作品 × 平均 8 图 ≈ 3000 张缩略图，500 条只覆盖最近浏览，
# 回头看旧作品仍会冷生成（0.3~0.7s/张）。1500 条 ≈ 45MB 内存，Windows 常驻无压力。
MAX_CACHE_ENTRIES = 1500

# 磁盘缓存的 key 是「路径 + mtime」，图片一改就生成新条目、旧条目永不失效。
# 不加上限的话，图库长到万张级会累积到几百 MB（且不会自动回收）。
# 2026-09-20 补：低频检查 + 超限时按 mtime 淘汰最旧的一批（只留 90%，避免刚淘汰完又立刻再触发）。
MAX_DISK_ENTRIES = 2000

# DSH-184：预热最小间隔（秒）。预热原本「每次扫描后全量重跑 385 张」，
# 实测 47s/轮且随扫描反复触发 —— 期间持续读 2.67MB 原图 + PIL 解码，把手机端的
# 原图请求挤到 D 盘 IO 队列后面，表现为「高清原图加载中」长时间停在低百分比、
# 以及分享拉图（串行下 4 张原图）超过读超时而失败。缩略图 key 含 mtime，
# 一旦落盘就不会失效，没必要每轮重扫；10 分钟节流足以覆盖新增作品。
PREWARM_MIN_INTERVAL_SEC = 600.0

DISK_EVICT_CHECK_EVERY = 200      # 每 N 次写盘才检查一次，避免每次写盘都全目录 stat
_disk_write_count = 0
DISK_EVICT_LOCK = threading.Lock()

# 同一张图并发生成去重：手机端一屏会同时要几十张图，无去重时会同时对同一文件跑 PIL（CPU 密集）
#
# 【DSH-129】这里原来是 `Dict[str, threading.Lock]`，只有 `_inflight_lock()` 往里塞、
# **全文件没有任何一行往外拿** ⇒ 服务是 7x24 常驻进程，跑几个月字典里就堆着每一个
# 曾经请求过的 (路径, mtime) 组合的锁对象，单调增长、零报错、零日志（典型慢变量隐患）。
# 现改成「带引用计数的票」：acquire 时 users+1，release 时 users-1，归零才真正删除。
# ⛔ 不能按 LRU / 上限直接删：删掉一把还有线程正在等的锁，单飞保护会**静默失效**
#    （不报错、不崩溃，只是同一张图被重复生成 —— 正是这类 BUG 最难查的地方）。
MAX_INFLIGHT_ENTRIES = 2000      # 安全网：正常路径靠引用计数归零回收，走不到这里
THUMB_INFLIGHT: "Dict[str, dict]" = {}
THUMB_INFLIGHT_LOCK = threading.Lock()

# 缩略图链路健康计数（供 /api/online/status 一眼诊断，避免同类静默失败再次发生）
THUMB_STATS: Dict[str, int] = {
    "memoryHit": 0, "diskHit": 0, "generated": 0,
    "fallbackOriginal": 0, "diskEvicted": 0,
}
THUMB_STATS_LOCK = threading.Lock()

# 【平台槽位守卫】计数：本轮扫描中有多少作品/槽位被净化（/api/online/status 暴露）
_SLOT_GUARD_STATS: Dict[str, int] = {"worksAffected": 0, "slotsDropped": 0}
_SLOT_GUARD_LOCK = threading.Lock()


def _slot_guard_reset() -> None:
    with _SLOT_GUARD_LOCK:
        _SLOT_GUARD_STATS["worksAffected"] = 0
        _SLOT_GUARD_STATS["slotsDropped"] = 0


def _slot_guard_stat(key: str, delta: int = 1) -> None:
    with _SLOT_GUARD_LOCK:
        _SLOT_GUARD_STATS[key] = _SLOT_GUARD_STATS.get(key, 0) + delta


def _thumb_stat(key: str, delta: int = 1) -> None:
    with THUMB_STATS_LOCK:
        THUMB_STATS[key] = THUMB_STATS.get(key, 0) + delta


def thumb_cache_get(key: str) -> Optional[bytes]:
    """取内存缩略图缓存（命中即刷新 LRU 位置）。"""
    with THUMB_CACHE_LOCK:
        data = THUMB_CACHE.get(key)
        if data is not None:
            THUMB_CACHE.move_to_end(key)
        return data


def thumb_cache_put(key: str, data: bytes) -> None:
    """写内存缩略图缓存，超限按 LRU 淘汰。"""
    with THUMB_CACHE_LOCK:
        THUMB_CACHE[key] = data
        THUMB_CACHE.move_to_end(key)
        while len(THUMB_CACHE) > MAX_CACHE_ENTRIES:
            THUMB_CACHE.popitem(last=False)


def evict_disk_cache_if_needed() -> int:
    """磁盘缩略图缓存上限淘汰：超过 MAX_DISK_ENTRIES 时按 mtime 删掉最旧的一批。

    低频触发（每 DISK_EVICT_CHECK_EVERY 次写盘才真扫目录），且只在超限时才排序，
    正常使用下这个函数几乎零开销。
    """
    global _disk_write_count
    with DISK_EVICT_LOCK:
        _disk_write_count += 1
        if _disk_write_count % DISK_EVICT_CHECK_EVERY != 0:
            return 0
        try:
            names = os.listdir(DISK_THUMB_DIR)
        except Exception:
            return 0
        if len(names) <= MAX_DISK_ENTRIES:
            return 0
        entries = []
        for n in names:
            p = os.path.join(DISK_THUMB_DIR, n)
            try:
                entries.append((os.path.getmtime(p), p))
            except OSError:
                pass
        entries.sort()                              # 最旧在前
        keep = int(MAX_DISK_ENTRIES * 0.9)
        removed = 0
        for _, p in entries[: max(0, len(entries) - keep)]:
            try:
                os.remove(p)
                removed += 1
            except OSError:
                pass
        if removed:
            _thumb_stat("diskEvicted", removed)
            print(f"[Thumb] 磁盘缓存淘汰 {removed} 个（{len(entries)} -> {len(entries) - removed}，上限 {MAX_DISK_ENTRIES}）")
        return removed


def _inflight_acquire(key: str) -> threading.Lock:
    """取某个缓存键的专属互斥锁（保证同一张图只被生成一次），并把引用计数 +1。

    必须与 `_inflight_release(key)` 成对调用（用 try/finally 包住），
    否则条目永远归不了零 —— DSH-129 之前那种「只增不减」的慢泄漏就又回来了。
    """
    with THUMB_INFLIGHT_LOCK:
        entry = THUMB_INFLIGHT.get(key)
        if entry is None:
            entry = {"lock": threading.Lock(), "users": 0}
            THUMB_INFLIGHT[key] = entry
        entry["users"] += 1
        return entry["lock"]


def _inflight_release(key: str) -> None:
    """引用计数 -1；归零时把条目真正删掉。

    这就是 DSH-129 要补的那个「谁负责往外拿」—— 之前整份文件里没有这一行。
    """
    with THUMB_INFLIGHT_LOCK:
        entry = THUMB_INFLIGHT.get(key)
        if entry is None:
            return
        entry["users"] -= 1
        if entry["users"] <= 0:
            THUMB_INFLIGHT.pop(key, None)


def prune_inflight_entries(limit: Optional[int] = None) -> int:
    """安全网：只清「当前没人引用」的条目，清到不超过 limit 为止。

    正常路径下引用计数会把条目清干净，所以这个函数平时几乎总是返回 0；
    它存在的意义是兜住「未来某处调用方忘了 release」这类回归。
    ⛔ 绝不能删 users > 0 的条目：正在等这把锁的线程会静默失去单飞保护。
    """
    cap = MAX_INFLIGHT_ENTRIES if limit is None else limit
    with THUMB_INFLIGHT_LOCK:
        if len(THUMB_INFLIGHT) <= cap:
            return 0
        removed = 0
        for key in list(THUMB_INFLIGHT.keys()):
            if len(THUMB_INFLIGHT) <= cap:
                break
            entry = THUMB_INFLIGHT.get(key)
            if entry is not None and int(entry.get("users", 0)) <= 0:
                THUMB_INFLIGHT.pop(key, None)
                removed += 1
        return removed


def inflight_entries_health() -> Dict[str, int]:
    """单飞登记表健康快照（供 thumbnail_health / /api/online/status 一眼看穿）。"""
    with THUMB_INFLIGHT_LOCK:
        return {
            "entries": len(THUMB_INFLIGHT),
            "inUse": sum(int(e.get("users", 0)) for e in THUMB_INFLIGHT.values()),
            "limit": MAX_INFLIGHT_ENTRIES,
        }


def build_thumbnail_bytes(img_path: str, mtime: float) -> Optional[bytes]:
    """生成 320×320 缩略图字节（内存 → 磁盘 → PIL 三级，同级并发去重）。

    返回 None 表示「本机无法生成缩略图」（通常是 Pillow 缺失），调用方据此走显式降级，
    而不是静默把几 MB 的原图当成缩略图发出去。
    """
    cache_key = hashlib.md5(f"{img_path}_{mtime}".encode("utf-8")).hexdigest()

    data = thumb_cache_get(cache_key)
    if data is not None:
        _thumb_stat("memoryHit")
        return data

    disk_path = os.path.join(DISK_THUMB_DIR, cache_key + ".jpg")
    if os.path.isfile(disk_path):
        try:
            with open(disk_path, "rb") as fp:
                data = fp.read()
            thumb_cache_put(cache_key, data)
            _thumb_stat("diskHit")
            return data
        except Exception:
            pass

    if not HAS_PIL:
        _thumb_stat("fallbackOriginal")
        return None

    # 单飞：并发的同一张图只让一个线程真正跑 PIL，其余等结果
    # DSH-129：锁改成「带引用计数的票」，用完必须 release（try/finally 保证）。
    #          否则登记表只增不减 —— 常驻几个月就堆出几万个锁对象、零报错。
    inflight = _inflight_acquire(cache_key)
    try:
        with inflight:
            data = thumb_cache_get(cache_key)          # 等锁期间别人可能已经生成好了
            if data is not None:
                _thumb_stat("memoryHit")
                return data
            if os.path.isfile(disk_path):
                try:
                    with open(disk_path, "rb") as fp:
                        data = fp.read()
                    thumb_cache_put(cache_key, data)
                    _thumb_stat("diskHit")
                    return data
                except Exception:
                    pass
            try:
                with Image.open(img_path) as im:
                    im.thumbnail((320, 320), Image.Resampling.LANCZOS)
                    buf = BytesIO()
                    im.convert("RGB").save(buf, format="JPEG", quality=82)
                    data = buf.getvalue()
            except Exception as e:
                print(f"[Thumb] 生成失败 {img_path}: {e}")
                _thumb_stat("fallbackOriginal")
                return None

            thumb_cache_put(cache_key, data)
            try:
                with open(disk_path, "wb") as fp:
                    fp.write(data)
                evict_disk_cache_if_needed()
            except Exception:
                pass
            _thumb_stat("generated")
            return data
    finally:
        _inflight_release(cache_key)


def build_scaled_image_bytes(img_path: str, mtime: float, max_w: int) -> Optional[bytes]:
    """DSH-186：按长边 max_w 缩放的预览图（内存 → 磁盘 → PIL 三级，与缩略图同套缓存）。

    大图查看场景：手机屏幕仅 ~1080 宽，1600px 缩放图与原图在屏幕上视觉无差别，
    但 2.9MB PNG → ~300KB JPEG；实测 WiFi 是 2.4GHz 802.11n（链路 65Mbps、
    实际吞吐 1~3MB/s），原图 ~3s/张、缩放图 ~0.3s/张，「高清原图加载中」从
    转圈数秒降到近乎秒开。仅用于「看」；分享/下载原图链路不受影响。
    返回 None 表示无法缩放（缺 Pillow），调用方据此显式降级回原图。
    """
    if max_w <= 0:
        return None
    cache_key = hashlib.md5(f"{img_path}_{mtime}_w{max_w}".encode("utf-8")).hexdigest()

    data = thumb_cache_get(cache_key)
    if data is not None:
        _thumb_stat("memoryHit")
        return data

    disk_path = os.path.join(DISK_THUMB_DIR, f"w{max_w}_{cache_key}.jpg")
    if os.path.isfile(disk_path):
        try:
            with open(disk_path, "rb") as fp:
                data = fp.read()
            thumb_cache_put(cache_key, data)
            _thumb_stat("diskHit")
            return data
        except Exception:
            pass

    if not HAS_PIL:
        _thumb_stat("fallbackOriginal")
        return None

    inflight = _inflight_acquire(cache_key)
    try:
        with inflight:
            data = thumb_cache_get(cache_key)
            if data is not None:
                _thumb_stat("memoryHit")
                return data
            if os.path.isfile(disk_path):
                try:
                    with open(disk_path, "rb") as fp:
                        data = fp.read()
                    thumb_cache_put(cache_key, data)
                    _thumb_stat("diskHit")
                    return data
                except Exception:
                    pass
            try:
                with Image.open(img_path) as im:
                    im.thumbnail((max_w, max_w), Image.Resampling.LANCZOS)
                    buf = BytesIO()
                    im.convert("RGB").save(buf, format="JPEG", quality=85)
                    data = buf.getvalue()
            except Exception as e:
                print(f"[Scaled] 生成失败 {img_path}: {e}")
                _thumb_stat("fallbackOriginal")
                return None

            thumb_cache_put(cache_key, data)
            try:
                with open(disk_path, "wb") as fp:
                    fp.write(data)
                evict_disk_cache_if_needed()
            except Exception:
                pass
            _thumb_stat("generated")
            return data
    finally:
        _inflight_release(cache_key)


def thumbnail_health() -> Dict[str, Any]:
    """缩略图链路健康快照（/api/online/status 暴露，供运维与手机端自检）。"""
    try:
        disk_files = len(os.listdir(DISK_THUMB_DIR))
    except Exception:
        disk_files = -1
    with THUMB_STATS_LOCK:
        stats = dict(THUMB_STATS)
    with THUMB_CACHE_LOCK:
        mem_entries = len(THUMB_CACHE)
    # DSH-129：单飞登记表大小要能一眼看见 —— 之前它只增不减且**没有任何出口暴露**，
    # 这正是这类慢变量能潜伏数月的原因。
    inflight = inflight_entries_health()
    return {
        "ok": bool(HAS_PIL),
        "pil": bool(HAS_PIL),
        "pilVersion": getattr(Image, "__version__", "") if HAS_PIL else "",
        "thumbSize": 320,
        "memoryCacheEntries": mem_entries,
        "memoryCacheLimit": MAX_CACHE_ENTRIES,
        "diskCacheDir": DISK_THUMB_DIR,
        "diskCacheFiles": disk_files,
        "diskCacheLimit": MAX_DISK_ENTRIES,
        "inflightEntries": inflight["entries"],
        "inflightInUse": inflight["inUse"],
        "inflightLimit": inflight["limit"],
        "stats": stats,
        "hint": "" if HAS_PIL else "Pillow 未安装：thumb=1 会降级返回原图，请在该服务的解释器里 pip install Pillow",
    }


def slot_guard_health() -> Dict[str, Any]:
    """平台槽位守卫健康快照（/api/online/status 暴露）。

    slotsDropped>0 说明有作品文案是「骨架未填充」，必须回流产线重生成——
    这是一条**响铃**，不是正常状态，不要当成噪音调低日志等级。
    """
    with _SLOT_GUARD_LOCK:
        stats = dict(_SLOT_GUARD_STATS)
    return {
        "minPlatformSubstance": MIN_PLATFORM_SUBSTANCE,
        "minWholeTextSubstance": MIN_COPY_DISTRIBUTABLE,
        "scanWorksAffected": stats.get("worksAffected", 0),
        "scanSlotsDropped": stats.get("slotsDropped", 0),
        "hint": ("本轮扫描剔除了占位/过薄槽位：文案骨架未填充，请回流产线重生成"
                 if stats.get("slotsDropped", 0) else ""),
    }


# -- DSH-113：局域网更新中转（手机拿不到 GitHub，让电脑代取）--------------------
# 踩到的坑（2026-09-25 实测）：手机端 UpdateChecker 会先问电脑要 /latest.json，
# 拿不到才回落 raw.githubusercontent.com。而本机实测：
#   直连 raw.githubusercontent.com -> **10 秒超时**（http_code=000）
#   PC 必须走 7897 代理才能通（0.46s / 200）
# 手机没有代理，所以永远拿不到清单 => 一直停在旧版本。
# 表现就是「我这边发版了，手机上还是旧的 / 苹果端按钮还是没有」——
# 不是没发布，是**发布根本没送到手机上**。
# 修法：电脑有代理，让电脑把 GitHub 的发布清单和安装包代取回来，从局域网发给手机。
UPDATE_MANIFEST_URL = "https://raw.githubusercontent.com/zwmopen/gallery-updates/main/latest.json"
ALTSTORE_SOURCE_URL = "https://raw.githubusercontent.com/zwmopen/gallery-updates/main/altstore.json"
_ALTSTORE_SOURCE_CACHE: Dict[str, Any] = {"at": 0.0, "data": None}
# 出网代理：环境变量显式指定时只用它。
# 【DSH-115】不再写死 7897 —— Clash 混合端口会在 7890/7897 之间回跳
# （2026-09-25 CDP 产线就因此停产过一次），节点还偶发掉线（实测 WinError 10054）。
# 所以每次出网按序轮试：上次成功的 > 显式指定 > 7897 > 7890 > 7891 > 7892 > 直连兜底。
UPDATE_UPSTREAM_PROXY = os.environ.get("DSH_UPDATE_PROXY", "")
_UPDATE_PROXY_CANDIDATES = (
    "http://127.0.0.1:7897",
    "http://127.0.0.1:7890",
    "http://127.0.0.1:7891",
    "http://127.0.0.1:7892",
)
_UPDATE_PROXY_HINT: Dict[str, str] = {"url": ""}
UPDATE_MANIFEST_TTL = 300.0
UPDATE_CACHE_DIR = os.path.join(tempfile.gettempdir(), "dsh-update-relay")

_UPDATE_LOCK = threading.Lock()
_UPDATE_MANIFEST_CACHE: Dict[str, Any] = {"at": 0.0, "data": None, "refreshStartedAt": 0.0}
# 改写前的**原始**下载地址（改写后 apk_url 变成 /download/apk，不能再拿去出网）
_UPDATE_ORIGIN_URLS: Dict[str, str] = {}
_UPDATE_RELAY_STATS: Dict[str, Any] = {
    "manifestFetches": 0, "manifestFailures": 0,
    "downloads": 0, "downloadFailures": 0,
    "shaMismatch": 0, "cachedSha": "",
    "lastError": "", "lastManifestAt": 0.0,
}


def _update_ssl_context():
    """Construct a verified SSLContext, loading Mozilla/certifi CA bundle when available."""
    import ssl
    ctx = ssl.create_default_context()
    candidates: List[str] = []
    try:
        import certifi  # type: ignore
        candidates.append(certifi.where())
    except Exception:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "cacert.pem"))
    candidates.append(os.path.abspath(os.path.join(here, "..", "cacert.pem")))
    env_ca = os.environ.get("SSL_CERT_FILE", "").strip()
    if env_ca:
        candidates.append(env_ca)
    for ca_path in candidates:
        if ca_path and os.path.isfile(ca_path):
            try:
                ctx.load_verify_locations(cafile=ca_path)
                break
            except Exception:
                continue
    return ctx


def _update_openers():
    """按优先级给出 (标签, opener) 列表：上次成功的最前，含代理、系统默认及真正直连兜底。"""
    cands: List[str] = []
    if UPDATE_UPSTREAM_PROXY:
        cands.append(UPDATE_UPSTREAM_PROXY)
    hint = _UPDATE_PROXY_HINT.get("url")
    if hint and hint not in cands:
        cands.insert(0, hint)
    cands += [c for c in _UPDATE_PROXY_CANDIDATES if c not in cands]
    if "system" not in cands:
        cands.append("system")
    if "direct" not in cands:
        cands.append("direct")
    https_handler = urllib.request.HTTPSHandler(context=_update_ssl_context())
    out = []
    for c in cands:
        if c == "direct":
            out.append(("direct", urllib.request.build_opener(
                urllib.request.ProxyHandler({}), https_handler)))
        elif c == "system":
            out.append(("system", urllib.request.build_opener(https_handler)))
        else:
            out.append((c, urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": c, "https": c}), https_handler)))
    return out


def _update_fetch(req, timeout):
    """带代理轮试的出网 GET。第一个成功的赢，并把它的地址记成下次的提示；
    全部失败才抛（抛最后一个异常，调用方自行降级，绝不拖垮主流程）。"""
    last_err: Optional[Exception] = None
    url = req.full_url
    headers = dict(req.header_items())
    method = req.get_method()
    data = req.data
    for proxy_url, opener in _update_openers():
        try:
            # urllib.request.Request is mutated in-place by ProxyHandler.set_proxy(), so rebuild per attempt.
            fresh_req = urllib.request.Request(url, data=data, headers=headers, method=method)
            resp = opener.open(fresh_req, timeout=timeout)
            _UPDATE_PROXY_HINT["url"] = proxy_url
            return resp
        except Exception as e:
            last_err = e
    assert last_err is not None
    raise last_err


def _rewrite_manifest_for_lan(data: Dict[str, Any]) -> Dict[str, Any]:
    """把 GitHub 清单里的下载地址改写成局域网地址。

    Android 端只读 version_name / apk_url / sha256 / source 四个字段，
    所以这里**只动 URL，不动版本号和校验值**：sha256 仍是 GitHub 原包的，
    而中转是逐字节转发，校验自然一致。
    """
    out = dict(data)
    if out.get("apk_url"):
        out["apk_url"] = "/download/apk"
    if out.get("url"):
        out["url"] = "/download/apk"
    if out.get("apk_lite_url"):
        out["apk_lite_url"] = "/download/apk"
    if out.get("apk_full_url"):
        out["apk_full_url"] = "/download/apk-full"
    ios = out.get("ios")
    if isinstance(ios, dict) and ios.get("ipa_url"):
        ios = dict(ios)
        ios["ipa_url"] = "/download/ipa"
        out["ios"] = ios
    out["source"] = "lan-relay"
    out["relayedBy"] = get_local_ip()
    return out


LOCAL_OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "android", "out"))
LOCAL_LATEST_JSON = os.path.join(LOCAL_OUT_DIR, "local_latest.json")


def _list_local_ipas() -> List[str]:
    """DSH-187：收集本机所有候选 IPA（仓库 _ipa/、桌面、_ipa_downloads* 目录）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    dirs = [
        os.path.abspath(os.path.join(here, "..", "_ipa")),
        str(Path.home() / "Desktop"),
    ]
    extra = os.environ.get("DSH_GALLERY_UPDATE_DIR", "").strip()
    if extra:
        dirs.append(extra)
    seen, out = set(), []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        try:
            names = os.listdir(d)
        except Exception:
            continue
        for f in names:
            low = f.lower()
            if not (low.startswith("album-ios") and low.endswith(".ipa")):
                continue
            p = os.path.join(d, f)
            if p in seen or not os.path.isfile(p) or os.path.getsize(p) < 1024 * 1024:
                continue
            seen.add(p)
            out.append(p)
    return out


def _ipa_version_tuple(path: str) -> Tuple[int, ...]:
    m = re.search(r"v(\d+)\.(\d+)\.(\d+)", os.path.basename(path), re.I)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _read_local_ipa_path(want_version: str = "", want_sha: str = "") -> Optional[str]:
    """挑本机「最新的、且与清单对得上」的 IPA（DSH-187）。

    ← 旧实现把桌面 v0.8.114 的绝对路径写死在候选首位、命中即返回，
      于是 /download/ipa 永远转发 0.8.114，而清单已升到更高版本，
      手机端 UpdatePackageValidator 必判校验失败（或装回旧包）。
    新口径：先按 want_version 精确匹配，没有再按文件名版本号从高到低排；
    给了 want_sha 就逐个验哈希，不匹配的跳过（宁可回源出网，也不发错包）。
    """
    cands = _list_local_ipas()
    if want_version:
        exact = [p for p in cands
                 if ("v" + want_version).lower() in os.path.basename(p).lower()]
        if exact:
            cands = exact
    cands.sort(key=_ipa_version_tuple, reverse=True)
    for p in cands:
        if want_sha:
            try:
                with open(p, "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest().lower() != want_sha.lower():
                        continue
            except Exception:
                continue
        return p
    return None

def _read_local_update_manifest() -> Optional[Dict[str, Any]]:
    """优先读取本机刚编译落盘的 local_latest.json（若存在且对应的本地 APK 文件真实有效）。"""
    try:
        if not os.path.isfile(LOCAL_LATEST_JSON):
            return None
        with open(LOCAL_LATEST_JSON, "r", encoding="utf-8-sig") as fp:
            data = json.load(fp)
        if not isinstance(data, dict):
            return None
        local_apk = data.get("local_apk_path") or ""
        if local_apk and os.path.isfile(local_apk) and os.path.getsize(local_apk) > 64 * 1024:
            return data
    except Exception:
        pass
    return None


def _seed_local_update_manifest() -> Optional[Dict[str, Any]]:
    """启动或探活时若本机存在合法 local_latest.json 与有效 APK，立即预热中转缓存。"""
    local_data = _read_local_update_manifest()
    if not local_data:
        return None
    rewritten = _rewrite_manifest_for_lan(
        {k: v for k, v in local_data.items() if k != "local_apk_path"}
    )
    now = time.time()
    with _UPDATE_LOCK:
        _UPDATE_ORIGIN_URLS["local_apk"] = local_data.get("local_apk_path", "")
        cached = _UPDATE_MANIFEST_CACHE.get("data")
        local_vc = int(local_data.get("version_code", local_data.get("versionCode", 0)) or 0)
        cached_vc = int((cached or {}).get("version_code", (cached or {}).get("versionCode", 0)) or 0)
        if not cached or local_vc >= cached_vc:
            _UPDATE_MANIFEST_CACHE["data"] = rewritten
            _UPDATE_MANIFEST_CACHE["at"] = now
            if int(_UPDATE_RELAY_STATS.get("manifestFetches", 0)) <= 0:
                _UPDATE_RELAY_STATS["manifestFetches"] = 1
            _UPDATE_RELAY_STATS["lastManifestAt"] = now
            _UPDATE_RELAY_STATS["cachedSha"] = str(rewritten.get("sha256") or "")
            _UPDATE_RELAY_STATS["lastError"] = ""
        return _UPDATE_MANIFEST_CACHE.get("data")


def fetch_update_manifest(force: bool = False, *, prefer_local: bool = False) -> Dict[str, Any]:
    """取发布清单（TTL 缓存 + 本地构建优先）。失败返回空 dict —— 中转挂了不能拖垮相册服务。"""
    local_data = _read_local_update_manifest()
    with _UPDATE_LOCK:
        now = time.time()
        cached = _UPDATE_MANIFEST_CACHE.get("data")
        if prefer_local and local_data:
            if now - max(_UPDATE_MANIFEST_CACHE["at"], _UPDATE_MANIFEST_CACHE["refreshStartedAt"]) >= UPDATE_MANIFEST_TTL:
                _UPDATE_MANIFEST_CACHE["refreshStartedAt"] = now
                threading.Thread(target=fetch_update_manifest, kwargs={"force": True}, daemon=True).start()
            local_vc = int(local_data.get("version_code", local_data.get("versionCode", 0)) or 0)
            cached_vc = int((cached or {}).get("version_code", (cached or {}).get("versionCode", 0)) or 0)
            if cached and cached_vc > local_vc:
                return cached
            merged = dict(cached or {})
            merged.update({k: v for k, v in local_data.items() if k != "local_apk_path"})
            rewritten = _rewrite_manifest_for_lan(merged)
            _UPDATE_ORIGIN_URLS["local_apk"] = local_data.get("local_apk_path", "")
            _UPDATE_MANIFEST_CACHE["data"] = rewritten
            _UPDATE_MANIFEST_CACHE["at"] = now
            _UPDATE_RELAY_STATS["manifestFetches"] = int(_UPDATE_RELAY_STATS.get("manifestFetches", 0)) + 1
            _UPDATE_RELAY_STATS["lastManifestAt"] = now
            _UPDATE_RELAY_STATS["cachedSha"] = str(rewritten.get("sha256") or "")
            _UPDATE_RELAY_STATS["lastError"] = ""
            return rewritten
        if (not force) and cached and (
                now - float(_UPDATE_MANIFEST_CACHE.get("at", 0.0)) < UPDATE_MANIFEST_TTL):
            if local_data:
                local_vc = int(local_data.get("version_code", local_data.get("versionCode", 0)) or 0)
                cached_vc = int(cached.get("version_code", cached.get("versionCode", 0)) or 0)
                if local_vc >= cached_vc:
                    _UPDATE_ORIGIN_URLS["local_apk"] = local_data.get("local_apk_path", "")
                    merged = dict(cached)
                    merged.update({k: v for k, v in local_data.items() if k != "local_apk_path"})
                    merged = _rewrite_manifest_for_lan(merged)
                    _UPDATE_MANIFEST_CACHE["data"] = merged
                    return merged
            return cached
    try:
        req = urllib.request.Request(
            UPDATE_MANIFEST_URL,
            headers={"User-Agent": "dsh-online-gallery", "Accept": "application/json"})
        with _update_fetch(req, 12) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not data.get("apk_url"):
            raise ValueError("发布清单里没有 apk_url")
        if local_data:
            local_vc = int(local_data.get("version_code", local_data.get("versionCode", 0)) or 0)
            remote_vc = int(data.get("version_code", data.get("versionCode", 0)) or 0)
            if local_vc >= remote_vc:
                for k, v in local_data.items():
                    if k != "local_apk_path":
                        data[k] = v
        with _UPDATE_LOCK:
            # 先把原始地址存下来（改写后就找不回来了）
            _UPDATE_ORIGIN_URLS["apk"] = data.get("apk_url", "")
            _UPDATE_ORIGIN_URLS["apk-full"] = data.get("apk_full_url", "")
            _UPDATE_ORIGIN_URLS["ipa"] = (data.get("ios") or {}).get("ipa_url", "")
            if local_data:
                _UPDATE_ORIGIN_URLS["local_apk"] = local_data.get("local_apk_path", "")
        data = _rewrite_manifest_for_lan(data)
        with _UPDATE_LOCK:
            _UPDATE_MANIFEST_CACHE["at"] = time.time()
            _UPDATE_MANIFEST_CACHE["data"] = data
            _UPDATE_RELAY_STATS["manifestFetches"] = int(
                _UPDATE_RELAY_STATS.get("manifestFetches", 0)) + 1
            _UPDATE_RELAY_STATS["lastManifestAt"] = time.time()
            _UPDATE_RELAY_STATS["lastError"] = ""
        return data
    except Exception as e:
        if local_data:
            with _UPDATE_LOCK:
                _UPDATE_ORIGIN_URLS["local_apk"] = local_data.get("local_apk_path", "")
                fallback = _rewrite_manifest_for_lan({k: v for k, v in local_data.items() if k != "local_apk_path"})
                _UPDATE_MANIFEST_CACHE["at"] = time.time()
                _UPDATE_MANIFEST_CACHE["data"] = fallback
                _UPDATE_RELAY_STATS["manifestFetches"] = int(
                    _UPDATE_RELAY_STATS.get("manifestFetches", 0)) + 1
                _UPDATE_RELAY_STATS["lastManifestAt"] = time.time()
                _UPDATE_RELAY_STATS["cachedSha"] = str(fallback.get("sha256") or "")
                _UPDATE_RELAY_STATS["lastError"] = ""
            return fallback
        with _UPDATE_LOCK:
            _UPDATE_RELAY_STATS["manifestFailures"] = int(
                _UPDATE_RELAY_STATS.get("manifestFailures", 0)) + 1
            _UPDATE_RELAY_STATS["lastError"] = str(e)
        print("[UpdateRelay] 取发布清单失败：%s" % e)
        return {}


def fetch_altstore_manifest(force: bool = False) -> Dict[str, Any]:
    """获取真正的 AltStore/SideStore 更新源 JSON，并重写 downloadURL 为局域网中转地址"""
    local_ip = get_local_ip()
    port = DEFAULT_PORT
    lan_download_url = f"http://{local_ip}:{port}/download/ipa"

    def _rewrite_lan_urls(payload: Dict[str, Any]) -> None:
        for app in payload.get("apps", []):
            if app.get("bundleIdentifier") == "com.zwm.album":
                versions = app.get("versions", [])
                if versions and isinstance(versions, list):
                    v0 = versions[0]
                    orig_url = str(v0.get("upstreamDownloadURL") or v0.get("downloadURL") or "").strip()
                    if orig_url and not orig_url.startswith(f"http://{local_ip}:"):
                        v0["upstreamDownloadURL"] = orig_url
                    v0["downloadURL"] = lan_download_url
                    v0["lanDownloadURL"] = lan_download_url

    with _UPDATE_LOCK:
        now = time.time()
        cached = _ALTSTORE_SOURCE_CACHE.get("data")
        if (not force) and cached and (now - float(_ALTSTORE_SOURCE_CACHE.get("at", 0.0)) < 300.0):
            _rewrite_lan_urls(cached)
            return cached

    req = urllib.request.Request(
        ALTSTORE_SOURCE_URL,
        headers={"User-Agent": "dsh-online-gallery-altstore", "Accept": "application/json"}
    )
    try:
        with _update_fetch(req, 12) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not data.get("apps"):
            raise ValueError("AltStore 源格式无效，缺失 apps 列表")

        _rewrite_lan_urls(data)

        with _UPDATE_LOCK:
            _ALTSTORE_SOURCE_CACHE["at"] = time.time()
            _ALTSTORE_SOURCE_CACHE["data"] = data
        return data
    except Exception as e:
        print("[AltStoreRelay] 拉取 AltStore 源失败: %s" % e)
        with _UPDATE_LOCK:
            if _ALTSTORE_SOURCE_CACHE.get("data"):
                fallback_cached = _ALTSTORE_SOURCE_CACHE["data"]
                _rewrite_lan_urls(fallback_cached)
                return fallback_cached

        manifest = fetch_update_manifest()
        ios_info = manifest.get("ios") or {}
        local_ip = get_local_ip()
        port = DEFAULT_PORT
        return {
            "name": "相册更新源",
            "subtitle": "相册 iPhone 局域网更新",
            "description": "相册 iPhone 客户端的局域网更新源。",
            "iconURL": "https://github.com/zwmopen.png?size=512",
            "apps": [
                {
                    "name": "相册",
                    "bundleIdentifier": "com.zwm.album",
                    "developerName": "zwmopen",
                    "subtitle": "局域网作品与文件传送",
                    "localizedDescription": "用于接收作品、查看内容和向电脑传送文件的自用 iPhone 客户端。",
                    "iconURL": "https://github.com/zwmopen.png?size=512",
                    "tintColor": "#4F9D69",
                    "category": "photo-video",
                    "versions": [
                        {
                            "version": ios_info.get("version_name", "0.8.114"),
                            "buildVersion": str(ios_info.get("build", 225)),
                            "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "localizedDescription": "局域网高速版本更新",
                            "downloadURL": f"http://{local_ip}:{port}/download/ipa",
                            "size": 22628300,
                            "sha256": ios_info.get("sha256", "")
                        }
                    ]
                }
            ]
        }


def _update_expected_sha(manifest: Dict[str, Any], kind: str) -> str:
    """清单里声明的该包 sha256（小写）；取不到就返回空，调用方跳过校验。"""
    if kind == "apk":
        return (manifest.get("apk_lite_sha256") or manifest.get("sha256") or "").strip().lower()
    if kind == "apk-full":
        return (manifest.get("apk_full_sha256") or "").strip().lower()
    ios = manifest.get("ios") or {}
    return (ios.get("sha256") or "").strip().lower()


def _update_cache_file(kind: str, version: str, sha: str) -> str:
    """缓存文件名把 sha256 编进去。

    【DSH-116】GitHub 会以同一个 version_name 重发**重新构建过**的包：
    实测 v0.8.61 被重发过一次，字节不同、体积却一模一样（都是 883308）。
    只按版本落名 ⇒ 命中旧字节、却配新清单里的 sha256 ⇒ 手机端
    UpdatePackageValidator 必判「更新包校验失败」并删包，
    而中转这边 downloads++、downloadFailures=0 —— 全绿，实则永远装不上。
    """
    tag = sha[:12] if sha else "nosha"
    if kind == "apk-full":
        return os.path.join(UPDATE_CACHE_DIR, "album-Android-full-%s-%s.apk" % (version, tag))
    return os.path.join(UPDATE_CACHE_DIR, "album-%s-%s-%s.%s"
                        % ("Android" if kind == "apk" else "iOS", version, tag, kind))


def _download_upstream(kind: str) -> Tuple[Optional[bytes], str]:
    """代取安装包（按版本落磁盘缓存，两台手机只出网一次；若本机有最新编译包则 0 秒直供）。"""
    manifest = fetch_update_manifest(prefer_local=(kind == "apk"))
    if not manifest:
        return None, "拿不到发布清单（检查 7897 代理）"
    if kind == "apk":
        local_data = _read_local_update_manifest()
        if local_data:
            local_apk = local_data.get("local_apk_path", "")
            expected_sha = _update_expected_sha(manifest, "apk")
            if local_apk and os.path.isfile(local_apk):
                try:
                    with open(local_apk, "rb") as lfh:
                        lpayload = lfh.read()
                    if (not expected_sha) or hashlib.sha256(lpayload).hexdigest().lower() == expected_sha:
                        with _UPDATE_LOCK:
                            _UPDATE_RELAY_STATS["downloads"] = int(
                                _UPDATE_RELAY_STATS.get("downloads", 0)) + 1
                            _UPDATE_RELAY_STATS["cachedSha"] = expected_sha
                        return lpayload, ""
                except Exception:
                    pass
    if kind == "ipa":
        # DSH-187：按清单版本 + 哈希挑本地 IPA，避免把旧包当新版发出去
        ios_meta = manifest.get("ios") or {}
        local_ipa = _read_local_ipa_path(
            want_version=(ios_meta.get("version_name") or "").strip(),
            want_sha=_update_expected_sha(manifest, "ipa"),
        )
        if local_ipa and os.path.isfile(local_ipa):
            try:
                with open(local_ipa, "rb") as ifh:
                    ipayload = ifh.read()
                if len(ipayload) > 1024 * 1024:
                    with _UPDATE_LOCK:
                        _UPDATE_RELAY_STATS["downloads"] = int(
                            _UPDATE_RELAY_STATS.get("downloads", 0)) + 1
                    return ipayload, ""
            except Exception:
                pass
    with _UPDATE_LOCK:
        url = _UPDATE_ORIGIN_URLS.get(kind, "")
    if not url:
        return None, "发布清单里没有 %s 下载地址" % ("APK" if kind in ("apk", "apk-full") else "IPA")
    version = (manifest.get("version_name") or manifest.get("tag_name") or "0").lstrip("vV")
    if kind == "ipa":
        version = (manifest.get("ios") or {}).get("version_name", version)
    try:
        os.makedirs(UPDATE_CACHE_DIR, exist_ok=True)
    except Exception:
        pass
    expected = _update_expected_sha(manifest, kind)
    cache_file = _update_cache_file(kind, version, expected)
    if os.path.isfile(cache_file) and os.path.getsize(cache_file) > 64 * 1024:
        try:
            with open(cache_file, "rb") as fh:
                payload = fh.read()
            if (not expected) or hashlib.sha256(payload).hexdigest().lower() == expected:
                with _UPDATE_LOCK:
                    _UPDATE_RELAY_STATS["downloads"] = int(
                        _UPDATE_RELAY_STATS.get("downloads", 0)) + 1
                    _UPDATE_RELAY_STATS["cachedSha"] = expected
                return payload, ""
            print("[UpdateRelay] %s 缓存字节与清单 sha256 不一致，丢弃重下" % kind.upper())
            with _UPDATE_LOCK:
                _UPDATE_RELAY_STATS["shaMismatch"] = int(
                    _UPDATE_RELAY_STATS.get("shaMismatch", 0)) + 1
            try:
                os.remove(cache_file)
            except Exception:
                pass
        except Exception:
            pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "dsh-online-gallery"})
        with _update_fetch(req, 180) as resp:
            payload = resp.read()
        if not payload or len(payload) < 64 * 1024:
            raise ValueError("下载到的安装包太小（%d 字节），疑似失败" % len(payload))
        # 判据用 sha256，**不用体积**：实测这个 APK 只有 0.86 MB，
        # 早先用「必须 >1MB」当闸门把它整包判废了（自创判据的代价）。
        # 清单里本来就带 sha256，手机端也会校验同一个值 —— 与客户端口径完全一致。
        actual = hashlib.sha256(payload).hexdigest()
        if expected and actual.lower() != expected.lower():
            raise ValueError("安装包校验不一致：期望 %s... 实际 %s..."
                             % (expected[:12], actual[:12]))
        tmp = cache_file + ".part"
        with open(tmp, "wb") as fh:
            fh.write(payload)
        os.replace(tmp, cache_file)
        with _UPDATE_LOCK:
            _UPDATE_RELAY_STATS["downloads"] = int(
                _UPDATE_RELAY_STATS.get("downloads", 0)) + 1
            _UPDATE_RELAY_STATS["cachedSha"] = expected
        return payload, ""
    except Exception as e:
        with _UPDATE_LOCK:
            _UPDATE_RELAY_STATS["downloadFailures"] = int(
                _UPDATE_RELAY_STATS.get("downloadFailures", 0)) + 1
            _UPDATE_RELAY_STATS["lastError"] = str(e)
        print("[UpdateRelay] 代取 %s 失败：%s" % (kind, e))
        return None, str(e)


def update_relay_health() -> Dict[str, Any]:
    """中转健康快照（/api/online/status 暴露，一条命令看出手机能不能更新）。"""
    if not _UPDATE_MANIFEST_CACHE.get("data"):
        _seed_local_update_manifest()
    with _UPDATE_LOCK:
        stats = dict(_UPDATE_RELAY_STATS)
        manifest = _UPDATE_MANIFEST_CACHE.get("data") or {}
    ios = manifest.get("ios") or {}
    return {
        "proxy": _UPDATE_PROXY_HINT.get("url") or UPDATE_UPSTREAM_PROXY or "",
        "manifestTtlSec": UPDATE_MANIFEST_TTL,
        "cachedVersion": manifest.get("version_name", ""),
        "cachedVersionCode": manifest.get("version_code", manifest.get("versionCode", 0)),
        "iosCachedVersion": ios.get("version_name", ""),
        "manifestFetches": stats.get("manifestFetches", 0),
        "manifestFailures": stats.get("manifestFailures", 0),
        "downloads": stats.get("downloads", 0),
        "downloadFailures": stats.get("downloadFailures", 0),
        "cachedSha": stats.get("cachedSha", ""),
        "shaMismatch": stats.get("shaMismatch", 0),
        "lastError": stats.get("lastError", ""),
        "hint": ("" if stats.get("manifestFetches")
                 else "还没成功取过清单：检查 7897 代理是否活着"),
    }


def get_local_ip() -> str:
    """获取当前真实物理局域网 IP（自动跳过 Clash TUN 198.18.* 与虚拟地址）。"""
    def _is_ignored(ip: str) -> bool:
        return (
            not ip
            or ip.startswith("127.")
            or ip.startswith("169.254.")
            or ip.startswith("198.18.")
            or ip.startswith("198.19.")
        )

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if not _is_ignored(ip):
            return ip
    except Exception:
        pass

    try:
        candidates = []
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            cand = info[4][0]
            if not _is_ignored(cand):
                candidates.append(cand)
        for prefix in ("192.168.", "10."):
            for cand in candidates:
                if cand.startswith(prefix):
                    return cand
        if candidates:
            return candidates[0]
    except Exception:
        pass
    return "127.0.0.1"


def is_game_work(title: str, dir_path: str = "") -> bool:
    """精准判断是否属于游戏/破冰/桌游专题"""
    norm_p = dir_path.replace("\\", "/")
    if "/团建游戏" in norm_p:
        return True
    game_keywords = ["小游戏", "破冰游戏", "聚会游戏", "年会游戏", "惩罚小游戏", "桌游", "晨会小游戏", "团建游戏", "互动游戏", "暖场小游戏", "爆笑小游戏", "无道具游戏"]
    return any(k in title for k in game_keywords)


def detect_destination(title: str, dir_path: str = "") -> str:
    """从作品标题或目录路径检测所属目的地/主题（剔除公司名称前缀干扰，优先具体风景点与游戏主题）"""
    if is_game_work(title, dir_path):
        return "游戏"
    cleaned = title
    for comp in ["杭州聚吧", "杭州聚米", "杭州聚航", "上海手工", "宣宋沙龙", "嗨森创意", "知合团建", "企星团建", "知旅团建", "趣定制", "翠羊湾"]:
        cleaned = cleaned.replace(comp, "")
    for dest in DESTINATIONS:
        if dest in ("游戏", "中秋", "国庆"):
            continue
        if dest in cleaned:
            return dest
    return "其他"


def extract_category_from_folder_name(folder_name: str) -> str:
    """去除目录名后缀（成品/作品/合集）作为默认分类（如 安吉成品 -> 安吉）"""
    cat = folder_name.strip()
    if cat.startswith("已发送0次"):
        return ""
    if "手动" in cat:
        return cat
    for suffix in ("成品", "作品", "合集", "制作"):
        if cat.endswith(suffix) and len(cat) > len(suffix):
            cat = cat[:-len(suffix)].strip()
            break
    return cat


# DSH-189：扫描长循环期间的 GIL 让出节奏（每处理 SCAN_YIELD_EVERY 个作品 sleep 一次）
_SCAN_YIELD_TICK = 0
SCAN_YIELD_EVERY = 4          # 每 4 个作品让出一次
SCAN_YIELD_SLEEP_SEC = 0.005  # 单次让出时长（足够 HTTP 线程拿到 GIL 完成一次 ping）


def _scan_yield_if_needed():
    """DSH-189：后台扫描期间主动让出 GIL。

    没有这一步时，354 套作品的扫描会把 HTTP 线程挤出 GIL 队列，实测 /api/online/ping
    最长被拖到 4.5s（supervisor 探活阈值 3.5s ⇒ 反复告警），手机端表现为「连接超时 /
    离线快照」。sleep 会释放 GIL，代价仅约 0.4s/轮。
    """
    global _SCAN_YIELD_TICK
    _SCAN_YIELD_TICK += 1
    if _SCAN_YIELD_TICK % SCAN_YIELD_EVERY == 0:
        time.sleep(SCAN_YIELD_SLEEP_SEC)


def is_shelf_folder(name: str) -> bool:
    """判定是否为标准成品货架目录，防止工作区/产线等非货架目录伪装成分类按钮或产出假作品。"""
    if not name or name.startswith(".") or name.startswith("_"):
        return False
    if "手动" in name:
        return True
    for kw in ("产线", "正在制作", "制作中", "暂存", "样本", "台账", "排产", "草稿", "工作区", "workspace", "pipeline", "draft", "backup", "cache"):
        if kw in name:
            return False
    if name.endswith(("成品", "作品", "合集", "制作")):
        return True
    if re.match(r"^\d{2}[_-]", name):
        return True
    if name in ("GPT API", "大合集素人号", "综合与其它城市", "已发送0次（抖音小红书可发）") or name.startswith("已发送0次"):
        return True
    extra = os.environ.get("DSH_EXTRA_SHELVES", "")
    if extra:
        for item in extra.split(","):
            s = item.strip()
            if s and s == name:
                return True
    return False



DISK_THUMB_DIR = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "gallery_thumb_cache")
try:
    os.makedirs(DISK_THUMB_DIR, exist_ok=True)
except Exception:
    pass

def read_garbage_meta(dir_path: str) -> Dict[str, Any]:
    """读取作品的垃圾标记信息。

    优先取 quality_tag.json（全渠道硬拦截标记），为空时回退到 manifest.json 的 garbage 块。
    两个文件都由 _move_work_to_garbage() 在手机端判垃圾时写入。
    """
    info: Dict[str, Any] = {"marked": False, "remark": "", "markedBy": "", "markedAt": ""}
    qt = os.path.join(dir_path, "quality_tag.json")
    if os.path.exists(qt):
        try:
            with open(qt, "r", encoding="utf-8-sig", errors="ignore") as fp:
                data = json.load(fp)
            if isinstance(data, dict):
                info["marked"] = bool(data.get("garbage"))
                info["remark"] = (data.get("garbage_remark") or "").strip()
                info["markedBy"] = data.get("marked_by") or ""
                info["markedAt"] = data.get("marked_at") or ""
        except Exception:
            pass

    mf = os.path.join(dir_path, "manifest.json")
    if os.path.exists(mf) and (not info["remark"] or not info["marked"]):
        try:
            with open(mf, "r", encoding="utf-8-sig", errors="ignore") as fp:
                data = json.load(fp)
            g = data.get("garbage") if isinstance(data, dict) else None
            if isinstance(g, dict):
                info["marked"] = info["marked"] or bool(g.get("marked"))
                info["remark"] = info["remark"] or (g.get("remark") or "").strip()
                info["markedBy"] = info["markedBy"] or (g.get("markedBy") or "")
                info["markedAt"] = info["markedAt"] or (g.get("markedAt") or "")
        except Exception:
            pass
    return info


# DSH-117：扫描期被跳过的异常目录留痕（Debug 回传铁律：错误路径必须有诊断日志）。
# 此前「一个目录炸掉 ⇒ 整轮扫描被外层 try 吞掉」是**零报错**的，用户只会看到
# 「作品少了」却查不到任何线索。这里保留最近 50 条，并由 /api/online/status 外抛。
_SCAN_ERRORS: "deque" = None  # 延迟到下方 import 完成后初始化


def _get_portfolio_move_logs_dir(root_dir: str) -> str:
    # 严格遵守规范：所有操作与移动流水日志一律归集到全局运行数据目录，严禁污染成品库！
    # 如果是临时测试目录，则落入测试目录下的 _portfolio_move_logs，避免污染生产环境数据
    if root_dir and not os.environ.get("DSH_PORTFOLIO_LOG_DIR") and os.path.abspath(root_dir) != os.path.abspath(DEFAULT_LIBRARY_ROOT or os.curdir):
        local_dir = os.path.join(root_dir, "_portfolio_move_logs")
        os.makedirs(local_dir, exist_ok=True)
        return local_dir
    runtime_dir = os.environ.get("DSH_PORTFOLIO_LOG_DIR") or str(Path(_VIEW_STATE_FILE).parent / "portfolio_move_logs")
    os.makedirs(runtime_dir, exist_ok=True)
    return runtime_dir


_MOVE_LOG_LOCK = threading.Lock()


def log_portfolio_move(root_dir: str, device_name: str, work_id: str,
                       src_path: str, dest_path: str, use_count: int,
                       action_type: str, remark: str = "") -> bool:
    """
    DSH-145: 移动与状态流转审计日志统一写入函数。
    1. 标准 8 列表头：时间,设备,作品ID,原路径,目标路径,原使用次数,动作类型,备注
    2. UTF-8 BOM 兼容检测：若文件不存在或大小 <= 3 字节（空文件/仅含BOM），补写标准表头
    3. 全字段换行清洗（\\r, \\n）与首尾空白剔除，避免破坏 CSV 行结构
    4. 线程安全互斥锁与 Windows 瞬时文件锁重试保护
    """
    log_dir = _get_portfolio_move_logs_dir(root_dir)
    safe_device = str(device_name or "").replace('\r', ' ').replace('\n', ' ').strip()
    safe_work_id = str(work_id or "").replace('\r', ' ').replace('\n', ' ').strip()
    safe_src = str(src_path or "").replace('\r', ' ').replace('\n', ' ').strip()
    safe_dest = str(dest_path or "").replace('\r', ' ').replace('\n', ' ').strip()
    safe_action = str(action_type or "").replace('\r', ' ').replace('\n', ' ').strip()
    safe_remark = str(remark or "").replace('\r', ' ').replace('\n', ' ').strip()

    with _MOVE_LOG_LOCK:
        for attempt in range(3):
            try:
                os.makedirs(log_dir, exist_ok=True)
                log_file = os.path.join(log_dir, f"delete_move_log_{time.strftime('%Y%m')}.csv")
                header_needed = not os.path.exists(log_file) or os.path.getsize(log_file) <= 3
                with open(log_file, "a", encoding="utf-8-sig", newline="") as fp:
                    writer = csv.writer(fp)
                    if header_needed:
                        writer.writerow(["时间", "设备", "作品ID", "原路径", "目标路径", "原使用次数", "动作类型", "备注"])
                    writer.writerow([
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                        safe_device,
                        safe_work_id,
                        safe_src,
                        safe_dest,
                        use_count,
                        safe_action,
                        safe_remark,
                    ])
                return True
            except Exception as e:
                if attempt < 2:
                    time.sleep(0.05 * (attempt + 1))
                    continue
                print(f"[log_portfolio_move] 写入移动日志失败: {e!r}")
                return False
        return False

def _get_device_usage_log_file(root_dir: str) -> str:
    runtime_dir = os.environ.get("DSH_LEGACY_RUNTIME_DIR") or root_dir
    os.makedirs(runtime_dir, exist_ok=True)
    return os.path.join(runtime_dir, "device-usage-log.csv")

def _scan_error(tag: str, path: str, exc: "Exception") -> None:
    """记录一次被跳过的扫描异常（有界，不增长、不落盘、不阻塞）。"""
    global _SCAN_ERRORS
    try:
        if _SCAN_ERRORS is None:
            from collections import deque as _dq
            _SCAN_ERRORS = _dq(maxlen=50)
        _SCAN_ERRORS.append({
            "t": int(time.time()),
            "tag": tag,
            "path": str(path)[:300],
            "err": "%s: %s" % (type(exc).__name__, exc),
        })
    except Exception:
        pass
    try:
        print("[Scan] 跳过异常目录 [%s] %s -> %s: %s" % (tag, path, type(exc).__name__, exc))
    except Exception:
        pass


def scan_errors() -> Dict[str, Any]:
    """供 /api/online/status 外抛：一眼看出扫描链路有没有在静默吞异常。"""
    items = list(_SCAN_ERRORS) if _SCAN_ERRORS else []
    return {"count": len(items), "recent": items[-10:]}


def _extract_v2_metadata_compare_fields(aux: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Extract sourceMaterialPath and pageMap from V2 metadata.json canonical structure."""
    if not isinstance(aux, dict):
        return "", []
    canonical = aux.get("canonical")
    if not isinstance(canonical, dict):
        return "", []
    src_obj = canonical.get("source") if isinstance(canonical.get("source"), dict) else {}
    src_mat_path = str(src_obj.get("materialPath") or "").strip()
    if not src_mat_path or not os.path.isdir(src_mat_path):
        mat_paths = src_obj.get("materialPaths")
        if isinstance(mat_paths, list):
            for cand in mat_paths:
                cand_s = str(cand or "").strip()
                if cand_s and os.path.isdir(cand_s):
                    src_mat_path = cand_s
                    break
    if src_mat_path and not os.path.isdir(src_mat_path):
        src_mat_path = ""

    outputs_obj = canonical.get("outputs") if isinstance(canonical.get("outputs"), dict) else {}
    out_pages = outputs_obj.get("pages")
    page_map: List[Dict[str, Any]] = []
    if isinstance(out_pages, list):
        for idx, item in enumerate(out_pages):
            if not isinstance(item, dict):
                continue
            src_path = str(item.get("sourcePath") or item.get("sourceImage") or "").strip()
            if not src_path:
                continue
            raw_page = item.get("page")
            if isinstance(raw_page, int):
                page_num = raw_page
            elif isinstance(raw_page, str) and raw_page.lstrip("Pp").isdigit():
                page_num = int(raw_page.lstrip("Pp"))
            else:
                page_num = idx + 1
            out_path = str(item.get("path") or item.get("output") or item.get("file") or "").strip()
            out_name = os.path.basename(out_path.replace("\\", "/")) if out_path else f"P{page_num}.png"
            page_map.append({
                "page": f"P{page_num}",
                "output": out_name,
                "path": out_path or out_name,
                "sourcePath": src_path,
            })
    return src_mat_path, page_map


def sort_work_images(images: List[str], manifest_data: Optional[Dict[str, Any]] = None) -> List[str]:
    """智能对作品图片进行语义排序：
    1. 优先对齐 manifest.json 中显式声明的 pageMap / pages 顺序；
    2. 语义与自然数字排序：封面/cover 永远置顶为第 1 张（P1），
       数字（P1..P10、内页1..内页10、01..10）按真实自然数大小排序，
       彻底根除 Unicode '内' < '封' 导致封面被甩到末尾的缺陷。
    """
    if not images or len(images) <= 1:
        return images

    if isinstance(manifest_data, dict):
        # 1. 尝试 pageMap
        page_map = manifest_data.get("pageMap")
        if isinstance(page_map, list) and page_map:
            pm_order: Dict[str, int] = {}
            for idx, item in enumerate(page_map):
                if isinstance(item, dict):
                    out_name = os.path.basename(
                        str(item.get("output") or item.get("outputName") or item.get("path") or "").strip().replace("\\", "/")
                    )
                    if out_name and out_name not in pm_order:
                        pm_order[out_name] = idx
            if pm_order:
                def _pm_key(path: str) -> Tuple[int, int, str]:
                    bn = os.path.basename(path.replace("\\", "/"))
                    if bn in pm_order:
                        return (0, pm_order[bn], bn)
                    low_bn = bn.lower()
                    if (low_bn.startswith(("p00", "p01.", "p01_", "p1.", "p1_", "p1（")) or "封面" in bn or "cover" in low_bn) and "backcover" not in low_bn and "封底" not in bn:
                        return (0, -2 if low_bn.startswith("p00") else -1, bn)
                    return (1, 9999, bn)
                return sorted(images, key=_pm_key)

        # 2. 尝试 pages
        pages = manifest_data.get("pages")
        if isinstance(pages, list) and pages:
            pg_order: Dict[str, int] = {}
            for idx, item in enumerate(pages):
                if isinstance(item, dict):
                    out_name = os.path.basename(
                        str(item.get("path") or item.get("file") or item.get("output") or "").strip().replace("\\", "/")
                    )
                    if out_name and out_name not in pg_order:
                        pg_order[out_name] = idx
            if pg_order:
                def _pg_key(path: str) -> Tuple[int, int, str]:
                    bn = os.path.basename(path.replace("\\", "/"))
                    if bn in pg_order:
                        return (0, pg_order[bn], bn)
                    low_bn = bn.lower()
                    if (low_bn.startswith(("p00", "p01.", "p01_", "p1.", "p1_", "p1（")) or "封面" in bn or "cover" in low_bn) and "backcover" not in low_bn and "封底" not in bn:
                        return (0, -2 if low_bn.startswith("p00") else -1, bn)
                    return (1, 9999, bn)
                return sorted(images, key=_pg_key)

    # 3. 语义与自然数字智能排序
    def _smart_key(path: str) -> Tuple[int, int, str]:
        bn = os.path.basename(path.replace("\\", "/"))
        name, _ = os.path.splitext(bn)
        lower_name = name.lower()

        # 封面无条件置顶
        if ("封面" in name or "cover" in lower_name) and "backcover" not in lower_name:
            m = re.search(r'[pP](\d+)', name)
            p_num = int(m.group(1)) if m else 0
            return (0, p_num, bn)

        # P1, P2 ... P10 ...
        m = re.match(r'^[pP](\d+)', name)
        if m:
            return (1, int(m.group(1)), bn)

        # 内页1, 内页2 ...
        m = re.search(r'内页(\d+)', name)
        if m:
            return (2, int(m.group(1)), bn)

        # 纯数字序号 1, 2, 01 ...
        m = re.match(r'^(\d+)', name)
        if m:
            return (3, int(m.group(1)), bn)

        # 封底放最后
        if "封底" in name or "backcover" in lower_name:
            return (5, 0, bn)

        return (4, 0, re.sub(r"\d+", lambda match: match.group().zfill(20), bn.casefold()))

    return sorted(images, key=_smart_key)


def work_has_been_used(work: Dict[str, Any]) -> bool:
    """作品是否「点过用过」——决定删除后去 `_已发送` 还是 `_垃圾作品样本`。

    用户口径（2026-11-06）：用过的作品无论是手动删还是自动删，都该进 `_已发送`；
    只有从没用过的才进垃圾样本库。

    判据优先级：内存字段（useCount / used / lastUsedAtMs / firstSharedAtMs）
    → 作品目录里的 `作品标签.json` / `manifest.json` 的 distribution。
    加这层文件兜底，是因为 `_moved_works` 里的旧对象可能缺字段：宁可多判一次
    「用过」，也不能把已经发出去的成品当废品埋进垃圾库。

    放在模块级（而不是挂某个类上）：`WorkScanner.cleanup_expired_works` 与
    `OnlineGalleryHandler /api/online/delete-work` 分属两个类，必须共用同一把尺子。
    """
    def _int(v: Any) -> int:
        try:
            return int(v or 0)
        except Exception:
            return 0

    if _int(work.get("useCount")) > 0:
        return True
    if work.get("used") is True:
        return True
    if _int(work.get("lastUsedAtMs")) > 0 or _int(work.get("firstSharedAtMs")) > 0:
        return True

    dir_path = work.get("path") or ""
    for name in ("作品标签.json", "manifest.json"):
        fp = os.path.join(dir_path, name)
        if not os.path.isfile(fp):
            continue
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                meta = json.load(f)
        except Exception:
            continue
        dist = meta.get("distribution") or {}
        if not isinstance(dist, dict):
            continue
        if _int(dist.get("useCount")) > 0:
            return True
        if _int(dist.get("lastUsedAtMs")) > 0 or _int(dist.get("firstSharedAtMs")) > 0:
            return True
        if dist.get("dispatchedTo"):
            return True
    return False


class WorkScanner:
    """负责扫描成品库「可发布」作品与元数据。

    注意：真正的在线相册列表只包含「已发送0次（抖音小红书可发）」与根目录直出成品；
    「已发送1次」「已发送2次」「_垃圾作品」都被 IGNORED_NAMES 排除，只能通过
    在线回收站接口（list_stage_works）按阶段库单独读取。
    """

    # 三个阶段库的物理目录名（与成品库实际结构一致）
    # 【2026-10-25】阶段一目录更名为 `_已发送`：手机端不再触发归档，改由电脑端发送成功后搬运。
    STAGE0_FOLDER = "已发送0次（抖音小红书可发）"
    STAGE1_FOLDER = SENT_FOLDER
    GARBAGE_FOLDER = "_垃圾作品样本"
    # 需要下钻一层的中间目录前缀（作品集/游戏类会在阶段库里再套一层）
    NESTED_PREFIXES = ("作品集", "团建游戏", "游戏", "游戏类")

    def __init__(self, root: str, *, library_profile: str = "legacy",
                 enable_legacy_writes: bool = False,
                 enable_source_compare: Optional[bool] = None):
        if library_profile not in ("legacy", "generic"):
            raise ValueError("Unsupported library profile")
        self.library_profile = library_profile
        self.enable_legacy_writes = bool(enable_legacy_writes) or (library_profile == "legacy")
        if enable_source_compare is None:
            self.enable_source_compare = (library_profile == "legacy")
        else:
            self.enable_source_compare = bool(enable_source_compare)
        self.root = os.path.realpath(root) if library_profile == "generic" else os.path.abspath(root)
        self._generic_categories: Tuple[str, ...] = ()
        self._generic_raw_to_display: Dict[str, str] = {}
        self._filter_rules_cache_key: Tuple[str, float] = ("", -1.0)
        self._filter_rules_cache: Dict[str, Any] = {"stripNumberPrefix": True, "dimensions": []}
        self.catalog_epoch = secrets.token_hex(8)
        # 【DSH-117】必须是**可重入锁**：get_work() 已经持有 _lock 时内部会再调
        # scan()，而 scan() 开头又要拿同一把锁 —— 普通 Lock 非重入 ⇒ 自死锁。
        # 现场：服务刚起、缓存还没建时，手机端点开任意一个作品详情，
        # 整个 45835 端口就此永久卡死（不报错、不超时、线程数只增不减）。
        self._lock = threading.RLock()
        self._cached_works: List[Dict[str, Any]] = []
        self._works_by_id: Dict[str, Dict[str, Any]] = {}
        self._moved_works: Dict[str, Dict[str, Any]] = {}
        self._last_scan_time = 0.0
        # DSH-157: HTTP 列表始终从上次完整快照读取；过期扫描在单飞后台线程执行。
        # 此锁与全盘扫描 _lock 分离，status/列表读取不等待磁盘扫描。
        # ⚠️ 必须是 RLock：快照更新与 wire 缓存作废可能会在同线程内重入嵌套！
        self._scan_state_lock = threading.RLock()
        self._scan_refreshing = False
        self._scan_pending_force: bool = False
        self._mutation_seq: int = 0
        self._scan_revision = 0
        self._cached_scan_revision = 0
        self._cleanup_refreshing = False
        self._last_cleanup_schedule_time = 0.0
        # DSH-182：扫描完成后后台限速预热「封面」缩略图（single-flight），
        # 让手机端滑动列表时磁盘缓存直接命中（~5ms），不再每张冷生成 0.3~0.7s。
        self._thumb_prewarming = False
        self._thumb_prewarm_stats: Dict[str, Any] = {
            "running": False, "warmed": 0, "total": 0, "lastRunAt": 0.0, "elapsedMs": 0,
            "skipped": 0,   # DSH-184：磁盘已命中直接跳过的张数
        }
        # DSH-117：HTTP 入口 refresh=1 的强制扫描限速（FORCE_SCAN_MIN_INTERVAL 秒一次）
        self._last_force_scan = 0.0
        self._force_scan_throttled = 0
        # 在线回收站各 Tab 的列表缓存：{folder: (时间戳, 作品列表)}
        # 阶段库作品数可达 500+，每条都要读文案文件，不缓存的话手机每次切 Tab 都要等 1.5s+
        self._stage_cache_lock = threading.RLock()
        self._stage_cache: Dict[str, Any] = {}
        self._stage_counts_cache: Dict[str, Tuple[float, int]] = {}
        # 单作品目录级 mtime+size 极速增量缓存：避免每次 force scan 重复跑 414 万次正则与磁盘递归
        self._inspect_cache: Dict[Tuple[str, str, str], Tuple[Any, Dict[str, Any], Dict[str, Any]]] = {}
        # 「文件名 -> 绝对路径」索引：兼容 iOS 旧契约 /api/online/image?path=<文件名>
        self._image_name_index: Optional[Dict[str, str]] = None
        self._last_image_index_build_at: float = 0.0
        self._image_index_building: bool = False
        # DSH-WireCache: 预压缩内存快照（秒开级响应保障，0ms序列化）
        self._wire_cat_raw: Optional[bytes] = None
        self._wire_cat_gz: Optional[bytes] = None
        self._wire_works_raw: Optional[bytes] = None
        self._wire_works_gz: Optional[bytes] = None
        self._wire_revision: int = -1
        # DSH-110：文件系统监听（轮询版，无第三方依赖）
        # - _watchdog_paths：上次轮询记录到的 (路径, mtime) 集合
        # - _watchdog_thread：daemon 线程，每 60 秒跑一次 _poll_diff()
        # - _watchdog_active：线程是否在跑（暴露给 /api/online/status）
        # - _watchdog_last_poll / _watchdog_last_change：状态字段
        self._watchdog_paths: Set[Tuple[str, float]] = set()
        self._watchdog_thread: Optional[threading.Thread] = None
        self._watchdog_active = False
        self._watchdog_last_poll: float = 0.0
        self._watchdog_last_change: float = 0.0
        self._watchdog_interval = 60.0
        self._watchdog_stop = threading.Event()

    def _generic_dirs(self, base: str) -> List[str]:
        try:
            with os.scandir(base) as entries:
                names = [
                    entry.name for entry in entries
                    if not entry.name.startswith((".", "_"))
                    and entry.is_dir(follow_symlinks=False)
                    and not is_junction_or_symlink(entry.path)
                ]
        except OSError as exc:
            _scan_error("generic-directory", base, exc)
            return []
        return sorted(names, key=lambda name: (name.casefold(), name))

    def _generic_image_path(self, raw: str) -> Optional[str]:
        return self._generic_file_path(raw, IMAGE_EXTENSIONS)

    def _generic_file_path(self, raw: str, extensions) -> Optional[str]:
        parts = raw.replace("\\", "/").split("/")
        if (not (3 <= len(parts) <= 5)
                or any(not part or part in (".", "..") or part.startswith((".", "_")) for part in parts[:-1])
                or any(":" in part or "\0" in part for part in parts)
                or os.path.splitext(parts[-1])[1].lower() not in extensions):
            return None
        candidate = self.root
        for part in parts:
            candidate = os.path.join(candidate, part)
            if is_junction_or_symlink(candidate):
                return None
        return candidate if os.path.isfile(candidate) else None

    @staticmethod
    def _build_generic_l1_display_map(
        raw_categories: Tuple[str, ...], strip_prefix: bool = True
    ) -> Tuple[Dict[str, str], Dict[str, str]]:
        """Map raw L1 folder names to clean display names with collision fallback."""
        raw_to_disp: Dict[str, str] = {}
        disp_to_raw: Dict[str, str] = {}
        if not strip_prefix:
            for raw in raw_categories:
                raw_to_disp[raw] = raw
                disp_to_raw[raw] = raw
            return raw_to_disp, disp_to_raw

        candidates: Dict[str, str] = {}
        counts: Dict[str, int] = {}
        for raw in raw_categories:
            stripped = re.sub(r"^\d+[_\-\s]+", "", raw).strip() or raw
            candidates[raw] = stripped
            counts[stripped] = counts.get(stripped, 0) + 1
        for raw in raw_categories:
            cand = candidates[raw]
            disp = cand if counts.get(cand, 0) == 1 else raw
            raw_to_disp[raw] = disp
            disp_to_raw[disp] = raw
        return raw_to_disp, disp_to_raw

    def _load_filter_rules(self) -> Dict[str, Any]:
        """Hot-load optional <root>/_gallery_filter_rules.json (underscore prefix = ignored as work)."""
        rules_path = os.path.join(self.root, "_gallery_filter_rules.json")
        try:
            mtime = os.path.getmtime(rules_path)
        except OSError:
            self._filter_rules_cache_key = (rules_path, -1.0)
            self._filter_rules_cache = {"stripNumberPrefix": True, "dimensions": []}
            return self._filter_rules_cache
        cache_key = (rules_path, mtime)
        if cache_key == self._filter_rules_cache_key:
            return self._filter_rules_cache
        parsed: Dict[str, Any] = {"stripNumberPrefix": True, "dimensions": []}
        try:
            with open(rules_path, "r", encoding="utf-8-sig") as fp:
                raw = json.load(fp)
            if isinstance(raw, dict):
                strip_pref = bool(raw.get("stripNumberPrefix", True))
                dims_out: List[Dict[str, Any]] = []
                for item in (raw.get("dimensions") or []):
                    if not isinstance(item, dict):
                        continue
                    key = str(item.get("key") or "").strip()
                    label = str(item.get("label") or key).strip()
                    if not key:
                        continue
                    match_from = [str(f).strip() for f in (item.get("matchFrom") or ["title", "subCategory", "thirdCategory", "tags"]) if str(f).strip()]
                    multi = bool(item.get("multi", True))
                    keywords = [str(k).strip() for k in (item.get("keywords") or []) if str(k).strip()]
                    groups_raw = item.get("groups") or {}
                    groups: Dict[str, List[str]] = {}
                    if isinstance(groups_raw, dict):
                        for gk, gv in groups_raw.items():
                            gname = str(gk).strip()
                            if not gname:
                                continue
                            if isinstance(gv, list):
                                kws = [str(x).strip() for x in gv if str(x).strip()]
                                if kws:
                                    groups[gname] = kws
                    if keywords or groups:
                        dims_out.append({
                            "key": key,
                            "label": label,
                            "multi": multi,
                            "matchFrom": match_from,
                            "keywords": keywords,
                            "groups": groups,
                        })
                parsed = {"stripNumberPrefix": strip_pref, "dimensions": dims_out}
        except Exception as exc:
            _scan_error("filter-rules", rules_path, exc)
        self._filter_rules_cache_key = cache_key
        self._filter_rules_cache = parsed
        return parsed

    @staticmethod
    def _extract_work_month(
        sub_category: str,
        third_category: str,
        title: str,
        formatted_date: str,
        created_at_ms: int,
    ) -> str:
        """Extract canonical '01月'..'12月' from folder path, title, date, or timestamp."""
        for src in (sub_category, third_category, title):
            m = re.search(r"(?<!\d)(0?[1-9]|1[0-2])月", str(src or ""))
            if m:
                return f"{int(m.group(1)):02d}月"
        fd = str(formatted_date or "")
        if len(fd) >= 7 and fd[4] == "-" and fd[5:7].isdigit():
            mm = int(fd[5:7])
            if 1 <= mm <= 12:
                return f"{mm:02d}月"
        if created_at_ms and created_at_ms > 0:
            try:
                sec = created_at_ms / 1000.0 if created_at_ms > 10_000_000_000 else float(created_at_ms)
                return f"{datetime.fromtimestamp(sec).month:02d}月"
            except Exception:
                pass
        return ""

    @staticmethod
    def _evaluate_work_facets(work: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, List[str]]:
        """Evaluate optional rule dimensions against a work dictionary."""
        dims = rules.get("dimensions") or []
        if not dims:
            return {}
        facets: Dict[str, List[str]] = {}
        for dim in dims:
            key = dim["key"]
            parts: List[str] = []
            for field in dim.get("matchFrom") or ("title", "tags"):
                val = work.get(field)
                if isinstance(val, list):
                    parts.extend(str(x) for x in val if x)
                elif val:
                    parts.append(str(val))
            blob = " ".join(parts)
            blob_low = blob.lower()
            hits: List[str] = []
            for kw in (dim.get("keywords") or []):
                if kw.lower() in blob_low and kw not in hits:
                    hits.append(kw)
            for gname, kws in (dim.get("groups") or {}).items():
                if any(kw.lower() in blob_low for kw in kws) and gname not in hits:
                    hits.append(gname)
            facets[key] = hits
        return facets

    def generic_category_entries(self, works: List[Dict[str, Any]], revision: int) -> List[Dict[str, Any]]:
        with self._scan_state_lock:
            raw_cats = self._generic_categories
            raw_to_disp = dict(self._generic_raw_to_display)
            use_ordered = (self._cached_scan_revision == revision) and bool(raw_cats)
        if not use_ordered:
            counts: Dict[str, int] = {}
            for work in works:
                name = work["destination"]
                counts[name] = counts.get(name, 0) + 1
            return [{"name": name, "count": count} for name, count in sorted(counts.items())]

        raw_counts: Dict[str, int] = {r: 0 for r in raw_cats}
        extra_counts: Dict[str, int] = {}
        for work in works:
            r = work.get("categoryRaw") or ""
            if r in raw_counts:
                raw_counts[r] += 1
            else:
                name = work["destination"]
                extra_counts[name] = extra_counts.get(name, 0) + 1
        entries: List[Dict[str, Any]] = []
        for raw in raw_cats:
            disp = raw_to_disp.get(raw, raw)
            entries.append({"name": disp, "rawName": raw, "count": raw_counts.get(raw, 0)})
        for name, count in sorted(extra_counts.items()):
            entries.append({"name": name, "rawName": name, "count": count})
        return entries

    def _iter_work_dirs(self, base: str):
        """遍历某个阶段库下的作品目录，兼容「作品集_xxx[转]」这类中间层。

        与 scan() 中「已发送0次」的层级规则保持一致：遇到作品集/游戏类目录再下钻一层。
        不做下钻的话，_已发送1次 里嵌套的作品会既列不出来、也拉不到缩略图。
        """
        if self.library_profile == "generic" and not self.enable_legacy_writes:
            return
        try:
            entries = os.listdir(base)
        except Exception:
            return
        for entry in entries:
            if entry.startswith(".") or entry.startswith("_"):
                continue
            full = os.path.join(base, entry)
            if not os.path.isdir(full):
                continue
            if entry.startswith(self.NESTED_PREFIXES):
                try:
                    subs = os.listdir(full)
                except Exception:
                    continue
                for sub in subs:
                    if sub.startswith(".") or sub.startswith("_"):
                        continue
                    sub_p = os.path.join(full, sub)
                    if os.path.isdir(sub_p):
                        yield sub, sub_p
            else:
                yield entry, full

    def list_stage_works(self, folder_name: str, stage_name: str, default_count: int,
                         force: bool = False) -> List[Dict[str, Any]]:
        """列出指定阶段库下的全部作品（在线回收站的两个 Tab 用）。

        结果缓存 5 秒：手机端在「已使用 / 已标记垃圾」之间来回切 Tab 时秒开。
        force=True（手机下拉刷新）时绕过缓存。
        """
        now = time.time()
        with self._stage_cache_lock:
            cached = self._stage_cache.get(folder_name)
            if cached and not force and (now - cached[0] < 300.0):
                return cached[1]

        base = os.path.join(self.root, folder_name)
        out: List[Dict[str, Any]] = []
        for name, full in self._iter_work_dirs(base):
            w = self._inspect_work_dir(full, name, stage_name, default_count)
            if not w:
                continue
            w["folder"] = folder_name
            gmeta = read_garbage_meta(full)
            w["garbage"] = gmeta
            orig_id = str(gmeta.get("original_work_id") or "").strip()
            if orig_id:
                w["originalWorkId"] = orig_id
                if self.library_profile == "generic":
                    w["id"] = orig_id
            # 登记到 _moved_works，保证 /api/online/image / restore / 幂等 delete 能按 id 或原 id 找回
            self._moved_works[w["id"]] = w
            if orig_id:
                self._moved_works[orig_id] = w
            self._moved_works[name] = w
            out.append(w)
        out.sort(key=lambda w: w.get("updatedAt", 0), reverse=True)

        with self._stage_cache_lock:
            self._stage_cache[folder_name] = (now, out)
        return out

    def get_stage_works_count(self, folder_name: str, force: bool = False) -> int:
        now = time.time()
        if not force:
            with self._stage_cache_lock:
                cached = self._stage_cache.get(folder_name)
                if cached:
                    return len(cached[1])
                cnt_cached = self._stage_counts_cache.get(folder_name)
                if cnt_cached and (now - cnt_cached[0] < 30.0):
                    return cnt_cached[1]
        base = os.path.join(self.root, folder_name)
        count = len(list(self._iter_work_dirs(base)))
        with self._stage_cache_lock:
            self._stage_counts_cache[folder_name] = (time.time(), count)
        return count

    def invalidate_stage_cache(self) -> None:
        """作废回收站两个 Tab 的缓存与计数缓存（不阻塞在扫描大锁上）。

        任何会改变阶段库内容的入口（重置 / 删除 / 使用）改完磁盘后都应调用，
        否则手机端紧接着的那次列表请求会拿到陈旧值。
        """
        with self._stage_cache_lock:
            self._stage_cache.clear()
            self._stage_counts_cache.clear()
        self.invalidate_wire_cache()

    def resolve_stage_work(self, work_id: str) -> Optional[Dict[str, Any]]:
        """在各阶段库与归档库（已发送0次 / _已发送 / _垃圾作品样本 / _HR已发送 / _HR垃圾作品样本）里按 id 定位作品。"""
        raw_id = work_id or ""
        candidates = []
        for c in (raw_id.strip(), raw_id.replace(" ", "+").strip() if " " in raw_id else ""):
            if c and c not in candidates:
                candidates.append(c)
        if not candidates:
            return None
        candidate_set = set(candidates)
        for c in candidates:
            mw = self._moved_works.get(c)
            if mw and os.path.isdir(mw.get("path", "")):
                return mw
        for folder, stage, base_count in (
            (self.STAGE1_FOLDER, "已发送1次", 1),
            (self.GARBAGE_FOLDER, "已废弃-垃圾", 0),
            (HR_SENT_FOLDER, "已发送1次", 1),
            (HR_GARBAGE_FOLDER, "已废弃-垃圾", 0),
            (self.STAGE0_FOLDER, "已发送0次", 0),
        ):
            base = os.path.join(self.root, folder)
            if not os.path.isdir(base):
                continue
            for name, full in self._iter_work_dirs(base):
                matched = name in candidate_set
                gmeta = read_garbage_meta(full) if not matched else {}
                orig_id = str(gmeta.get("original_work_id") or "").strip()
                if not matched and orig_id and orig_id in candidate_set:
                    matched = True
                if not matched and self.library_profile == "generic":
                    rel_stage = os.path.relpath(full, self.root).replace(os.sep, "/")
                    stage_wid = "w_" + hashlib.sha256(rel_stage.encode("utf-8")).hexdigest()[:32]
                    if stage_wid in candidate_set:
                        matched = True
                if not matched:
                    continue
                w = self._inspect_work_dir(full, name, stage, base_count)
                if w:
                    w["folder"] = folder
                    if not gmeta:
                        gmeta = read_garbage_meta(full)
                    w["garbage"] = gmeta
                    if gmeta.get("original_work_id"):
                        orig = str(gmeta["original_work_id"]).strip()
                        w["originalWorkId"] = orig
                        if self.library_profile == "generic":
                            w["id"] = orig
                    with self._lock:
                        self._moved_works[w["id"]] = w
                        self._moved_works[name] = w
                    return w
        return None

    def _resolve_source_compare_info(
        self, dir_path: str, images: List[str], manifest_data: Dict[str, Any]
    ) -> Tuple[List[str], List[str], Dict[str, str], float, str]:
        """解析作品每页对应的原素材对比图（供手机端与电脑端「对比视图」同框展示）。
        全兼容升级：
        1. 兼容 pageMap, sourcePageMap, pagePlan 多种元数据格式；
        2. 兼容 sourcePath(str), sourcePaths(list), sourceImages(list of dicts/str), sourceImage；
        3. 兼容 sourcePath, sourceMaterialPath, rawMaterialPath, sourceCurrentPath, sourceOriginalPath 根路径；
        4. 兼容作品内本地 '原素材' / '素材' / 'source' 目录；
        5. 兼容按 output 文件名、path、page (如 P1/P2)、以及页码下标 index 多级智能兜底。
        """
        source_images: List[str] = []
        source_names: List[str] = []
        source_lookup: Dict[str, str] = {}

        if not isinstance(manifest_data, dict):
            manifest_data = {}

        v2_src_root, v2_page_map = _extract_v2_metadata_compare_fields(manifest_data)

        raw_page_map = (
            manifest_data.get("pageMap")
            or manifest_data.get("sourcePageMap")
            or manifest_data.get("pagePlan")
            or v2_page_map
            or []
        )
        page_map = raw_page_map if isinstance(raw_page_map, list) else []

        src_root = str(
            manifest_data.get("sourcePath")
            or manifest_data.get("sourceMaterialPath")
            or manifest_data.get("rawMaterialPath")
            or manifest_data.get("sourceCurrentPath")
            or manifest_data.get("sourceOriginalPath")
            or v2_src_root
            or ""
        ).strip()

        # 本地作品内原素材目录检测（若产线随作品归档了原素材）
        local_src_imgs: List[str] = []
        if dir_path and os.path.isdir(dir_path):
            for cand_sub in ("原素材", "素材", "source", "_source"):
                sub_dir = os.path.join(dir_path, cand_sub)
                if os.path.isdir(sub_dir):
                    try:
                        cands: List[str] = []
                        for fn in os.listdir(sub_dir):
                            if os.path.splitext(fn)[1].lower() in IMAGE_EXTENSIONS:
                                full_s = os.path.join(sub_dir, fn)
                                if os.path.isfile(full_s):
                                    cands.append(full_s)
                        local_src_imgs = sort_work_images(cands)
                    except Exception:
                        pass
                    if local_src_imgs:
                        break

        pm_by_out: Dict[str, Dict[str, Any]] = {}
        for item in page_map:
            if isinstance(item, dict):
                for k in ("output", "path"):
                    v = item.get(k)
                    if isinstance(v, str) and v.strip():
                        bn = os.path.basename(v.strip().replace("\\", "/"))
                        if bn:
                            pm_by_out[bn] = item
                            pm_by_out[os.path.splitext(bn)[0]] = item
                page_k = str(item.get("page") or item.get("templateRole") or "").strip()
                if page_k:
                    pm_by_out[page_k] = item
                    pm_by_out[page_k.lower()] = item

        src_dir_imgs: List[str] = []
        if src_root and os.path.isdir(src_root):
            try:
                cands = []
                for fn in os.listdir(src_root):
                    if os.path.splitext(fn)[1].lower() in IMAGE_EXTENSIONS:
                        full_s = os.path.join(src_root, fn)
                        if os.path.isfile(full_s):
                            cands.append(full_s)
                src_dir_imgs = sort_work_images(cands)
            except Exception:
                pass

        def _extract_cands(pm_obj: Dict[str, Any]) -> List[str]:
            cands: List[str] = []
            if not isinstance(pm_obj, dict):
                return cands
            for k in ("sourcePath", "source_path", "srcPath", "sourceImage", "source_image"):
                v = pm_obj.get(k)
                if isinstance(v, str) and v.strip():
                    cands.append(v.strip())
            for k in ("sourcePaths", "source_paths"):
                v = pm_obj.get(k)
                if isinstance(v, list):
                    for x in v:
                        if isinstance(x, str) and x.strip():
                            cands.append(x.strip())
            for k in ("sourceImages", "source_images"):
                v = pm_obj.get(k)
                if isinstance(v, list):
                    for x in v:
                        if isinstance(x, dict):
                            p = str(x.get("path") or x.get("sourcePath") or x.get("url") or "").strip()
                            if p:
                                cands.append(p)
                        elif isinstance(x, str) and x.strip():
                            cands.append(x.strip())
            return cands

        for idx, img_rel in enumerate(images):
            out_bn = os.path.basename(str(img_rel).replace("\\", "/"))
            page_stem = os.path.splitext(out_bn)[0]
            cleaned_stem = re.sub(r'[（(]\s*修改版\s*\d+\s*[）)]', '', page_stem).strip()
            p_match = re.match(r'^([pP]\d+)', page_stem)
            p_tok = p_match.group(1) if p_match else ""

            pm = (
                pm_by_out.get(out_bn)
                or pm_by_out.get(page_stem)
                or pm_by_out.get(page_stem.lower())
                or (pm_by_out.get(cleaned_stem) if cleaned_stem else None)
                or (pm_by_out.get(p_tok.upper()) if p_tok else None)
                or (pm_by_out.get(p_tok.lower()) if p_tok else None)
            )
            if not pm and idx < len(page_map) and isinstance(page_map[idx], dict):
                pm = page_map[idx]

            src_phys = ""
            if pm:
                for cand in _extract_cands(pm):
                    if os.path.isfile(cand) and os.path.splitext(cand.lower())[1] in IMAGE_EXTENSIONS:
                        src_phys = cand
                        break
                    if src_root:
                        cand_full = os.path.join(src_root, cand)
                        if os.path.isfile(cand_full) and os.path.splitext(cand_full.lower())[1] in IMAGE_EXTENSIONS:
                            src_phys = cand_full
                            break

            if not src_phys and idx < len(src_dir_imgs):
                src_phys = src_dir_imgs[idx]

            if not src_phys and idx < len(local_src_imgs):
                src_phys = local_src_imgs[idx]

            if src_phys and os.path.splitext(src_phys.lower())[1] in IMAGE_EXTENSIONS:
                token = f"__src__:{out_bn}"
                source_images.append(token)
                source_names.append(os.path.basename(src_phys))
                source_lookup[token] = src_phys
                source_lookup[out_bn] = src_phys
            else:
                source_images.append("")
                source_names.append("")

        sim_audit = (
            manifest_data.get("similarityAudit")
            if isinstance(manifest_data.get("similarityAudit"), dict)
            else {}
        )
        try:
            max_sim = round(float(sim_audit.get("maxSimilarity") or 0.0), 4)
        except Exception:
            max_sim = 0.0
        sim_tag = str(sim_audit.get("warningTag") or "").strip()

        return source_images, source_names, source_lookup, max_sim, sim_tag

    def resolve_image_for_work(self, work: Dict[str, Any], file_name: str) -> Optional[str]:
        """严格在指定作品目录及其子目录内解析图片路径，绝对物理隔离，彻底杜绝跨作品串图。"""
        if not work:
            return None
        if str(work.get("id") or "").startswith("__local_ai__:"):
            wp = os.path.realpath(work.get("path") or "")
            bn = (file_name or "").replace("\\", "/").rsplit("/", 1)[-1]
            if wp and bn:
                cand = os.path.realpath(os.path.join(wp, bn))
                if os.path.commonpath([wp, cand]) == wp and os.path.isfile(cand):
                    return cand
            return None
        if self.library_profile == "generic":
            raw_f = (file_name or "").strip()
            if raw_f.startswith("__src__:") and self.enable_source_compare:
                target_out = raw_f[len("__src__:"):].strip().replace("\\", "/").rsplit("/", 1)[-1]
                lookup = work.get("_sourceLookup") or {}
                hit = lookup.get(raw_f) or lookup.get(target_out)
                if hit and os.path.isfile(hit):
                    return os.path.realpath(hit)
                wp = work.get("path") or ""
                for mf_name in ("manifest.json", "source-provenance.json", "metadata.json"):
                    mf = os.path.join(wp, mf_name)
                    if not os.path.isfile(mf):
                        continue
                    try:
                        with open(mf, "r", encoding="utf-8-sig", errors="ignore") as fp:
                            mdata = json.load(fp)
                        _, _, dyn_lookup, _, _ = self._resolve_source_compare_info(
                            wp, work.get("images") or [], mdata
                        )
                        hit = dyn_lookup.get(raw_f) or dyn_lookup.get(target_out)
                        if hit and os.path.isfile(hit):
                            return os.path.realpath(hit)
                    except Exception:
                        continue
                return None
            requested = (file_name or "").replace("\\", "/")
            for image in work.get("images", []):
                if requested in (image, image.rsplit("/", 1)[-1]):
                    hit = self._generic_image_path(image)
                    if hit:
                        return hit
                    if self.enable_legacy_writes:
                        wp = work.get("path") or ""
                        bn = image.rsplit("/", 1)[-1]
                        if wp and bn:
                            cand = os.path.join(wp, bn)
                            if os.path.isfile(cand) and not is_junction_or_symlink(cand):
                                return os.path.realpath(cand)
            return None
        work_path = work.get("path") or ""
        if not work_path or not os.path.exists(work_path):
            return None

        raw_f = (file_name or "").strip()
        if raw_f.startswith("__src__:"):
            target_out = raw_f[len("__src__:"):].strip().replace("\\", "/").rsplit("/", 1)[-1]
            lookup = work.get("_sourceLookup") or {}
            hit = lookup.get(raw_f) or lookup.get(target_out)
            if hit and os.path.isfile(hit):
                return os.path.realpath(hit)
            for mf_name in ("manifest.json", "source-provenance.json", "metadata.json"):
                mf = os.path.join(work_path, mf_name)
                if not os.path.isfile(mf):
                    continue
                try:
                    with open(mf, "r", encoding="utf-8-sig", errors="ignore") as fp:
                        mdata = json.load(fp)
                    _, _, dyn_lookup, _, _ = self._resolve_source_compare_info(
                        work_path, work.get("images") or [], mdata
                    )
                    hit = dyn_lookup.get(raw_f) or dyn_lookup.get(target_out)
                    if hit and os.path.isfile(hit):
                        return os.path.realpath(hit)
                except Exception:
                    continue
            return None

        clean_file = raw_f.replace("\\", "/")
        bn = clean_file.rsplit("/", 1)[-1]
        if not bn:
            return None

        # 1. 尝试直接作品根目录下寻找 bn (例如 "P1.png")
        cand = os.path.join(work_path, bn)
        if os.path.isfile(cand):
            return os.path.realpath(cand)

        # 2. 尝试标准产线素材子目录（IMAGE_SUBDIR_FALLBACKS，如 "产出素材/P1.png"）
        for subdir in IMAGE_SUBDIR_FALLBACKS:
            cand = os.path.join(work_path, subdir, bn)
            if os.path.isfile(cand):
                return os.path.realpath(cand)

        # 3. 常见其他素材子目录
        for subdir in ("素材", "images", "output", "imgs"):
            cand = os.path.join(work_path, subdir, bn)
            if os.path.isfile(cand):
                return os.path.realpath(cand)

        # 4. 如果 clean_file 中包含作品目录名之后的子相对路径（如 ".../20260928.../产出素材/P1.png"）
        work_name = os.path.basename(work_path)
        if work_name in clean_file:
            rel = clean_file.split(work_name, 1)[-1].lstrip("/\\")
            cand = os.path.join(work_path, rel)
            if os.path.isfile(cand):
                return os.path.realpath(cand)

        # 5. 如果 clean_file 直接是作品内相对路径（如 "产出素材/P1.png"）
        cand = os.path.join(work_path, clean_file)
        if os.path.isfile(cand):
            return os.path.realpath(cand)

        # 6. 对照 work["images"] 列表中的相对/绝对路径
        for img_entry in (work.get("images") or []):
            entry_clean = str(img_entry).replace("\\", "/")
            if entry_clean.endswith("/" + bn) or entry_clean == bn:
                cand = os.path.join(work_path, entry_clean)
                if os.path.isfile(cand):
                    return os.path.realpath(cand)
                cand_root = os.path.join(self.root, entry_clean)
                if os.path.isfile(cand_root):
                    return os.path.realpath(cand_root)

        # 7. 作品私有目录极速递归搜索（单作品通常 < 30 文件，os.walk 毫秒级命中且绝对杜绝跨作品逃逸）
        try:
            for root_dir, _, files in os.walk(work_path):
                if bn in files:
                    cand = os.path.join(root_dir, bn)
                    if os.path.isfile(cand):
                        return os.path.realpath(cand)
        except Exception:
            pass

        return None

    def resolve_image_path(self, raw: str) -> Optional[str]:
        """把客户端传来的图片定位信息解析成本机绝对路径。

        支持三种形态：
        1. 绝对路径（必须在成品库根目录内，防目录穿越）；
        2. 相对成品库根目录的路径（如「_已发送1次.../xxx/产出素材/P1.png」）；
        3. 移库前相对路径自动智能重映射（如客户端请求「莫干山成品/xxx/P1.png」，但作品已被移入「_已发送1次」）；
        4. 全库唯一文件名索引兜底（碰撞同名如 P1.png / P2.png 严禁盲目首命中，杜绝串图）。

        返回 None 表示无法定位或不安全。
        """
        if self.library_profile == "generic":
            return self._generic_image_path(raw or "")
        raw = (raw or "").strip().replace("\\", "/")
        if not raw:
            return None
        root = os.path.realpath(self.root)

        def _inside(p: str) -> bool:
            rp = os.path.realpath(p)
            return rp == root or rp.startswith(root + os.sep)

        cand = raw if os.path.isabs(raw) else os.path.join(root, raw)
        if _inside(cand) and os.path.isfile(cand):
            return os.path.realpath(cand)

        # 关键加固：如果 raw 不存在（典型于作品被移库，如从 莫干山成品 移到 _已发送1次）
        # 尝试从路径中识别出作品 ID / 目录名，并在该作品的最新物理路径下解析
        parts = raw.strip("/").split("/")
        if len(parts) >= 2:
            for part in reversed(parts[:-1]):
                matched_work = self.get_work(part) or self.resolve_stage_work(part)
                if matched_work:
                    hit = self.resolve_image_for_work(matched_work, raw)
                    if hit and os.path.isfile(hit):
                        return hit

        # 作品库完整相对路径索引直接命中：
        hit = self.image_name_index().get(raw)
        if hit and os.path.isfile(hit):
            return hit

        # 兜底到 basename（仅当 index 中该 basename 唯一无冲突时）
        if "/" in raw:
            bn = raw.rsplit("/", 1)[-1]
            hit = self.image_name_index().get(bn)
            if hit and os.path.isfile(hit):
                return hit
        return None

    def prune_moved_works(self, limit: Optional[int] = None) -> int:
        """清掉 _moved_works 里的陈旧条目，并把总量压回上限以内。返回清掉几条。

        【DSH-128】_moved_works 是「作品被移走之后还能按 id 找回原图」的登记表，
        但它在 __init__ 之后**只增不减**：扫阶段目录、按 id 定位、作品被移走都在往里
        塞，只有 restore 回「已发送0次」时 pop 一条。服务是 7x24 常驻进程 ⇒
        这个字典单调增长；而每条存的是**完整作品对象**（含 copyText 与 images），
        单条几 KB 到十几 KB，跑几个月就是上百 MB 常驻内存，**且没有任何报错**。

        ⛔ 判据只能用「路径还在不在」，**绝不能**按「这次 scan 的结果里有没有」来删：
           scan 只扫「已发送0次」，而这里登记的绝大多数是「已发送1次」/「垃圾作品」
           里的作品 —— 按 scan 结果删会当场误删一大片，把「移走后取原图」的兜底干掉。
           路径都没了的条目本来就救不了任何请求（get_work / image_name_index 里
           也都有 exists 校验），留着只是白占内存。

        limit 做成可注入参数，是为了让测试不必造上千个目录；生产一律用默认值。
        """
        cap = MOVED_WORKS_LIMIT if limit is None else limit
        with self._lock:
            stale = [key for key, work in list(self._moved_works.items())
                     if not os.path.exists(work.get("path", ""))]
            for key in stale:
                self._moved_works.pop(key, None)

            removed = len(stale)
            extra = len(self._moved_works) - cap
            if extra > 0:
                # 超限时按「先登记的先走」：dict 保序（Python 3.7+），
                # 最早登记的通常也是最久没被用到的
                for key in list(self._moved_works.keys())[:extra]:
                    self._moved_works.pop(key, None)
                removed += extra
            return removed

    def image_name_index(self, rebuild: bool = False) -> Dict[str, str]:
        """构建「文件名 -> 绝对路径」索引（只读快照，供路径兜底解析用）。

        数据源是已扫描到的作品表（_works_by_id + _moved_works）。
        重要防串图策略：
        对于全局重名/通用文件名（如 P1.png、P2.png、01.png 等），严禁盲目首命中覆盖！
        发生重名的 basename 一律剔除索引，避免不同作品间串图。
        并发保护：30 秒重建冷却 + single-flight 护栏，且全部磁盘 stat 在锁外执行，
        彻底防止 404 突发请求抢占 _lock 引发 CPU/线程雪崩。
        """
        now = time.time()
        with self._lock:
            if self._image_name_index is not None:
                if not rebuild:
                    return dict(self._image_name_index)
                if (now - getattr(self, "_last_image_index_build_at", 0.0)) < 30.0 or getattr(self, "_image_index_building", False):
                    return dict(self._image_name_index)
            self._image_index_building = True
            works_snap = list(self._works_by_id.values()) + list(self._moved_works.values())

        try:
            idx: Dict[str, str] = {}
            bn_seen: Dict[str, str] = {}
            bn_duplicates: Set[str] = set()

            for w in works_snap:
                base = w.get("path") or ""
                if not base:
                    continue
                for fn in (w.get("images") or []):
                    fp = os.path.join(base, fn)
                    if not os.path.isfile(fp):
                        alt = os.path.join(self.root, fn)
                        if os.path.isfile(alt):
                            fp = alt
                    if not os.path.isfile(fp):
                        continue
                    if fn not in idx:
                        idx[fn] = fp
                    bn = fn.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
                    if bn:
                        if bn in bn_seen and bn_seen[bn] != fp:
                            bn_duplicates.add(bn)
                        else:
                            bn_seen[bn] = fp

            # 仅将全局唯一的 basename 加入索引；重名的 basename 严禁注入，彻底斩断串图通道
            for bn, fp in bn_seen.items():
                if bn not in bn_duplicates and bn not in idx:
                    idx[bn] = fp

            with self._lock:
                self._image_name_index = idx
                self._last_image_index_build_at = time.time()
                return dict(self._image_name_index)
        finally:
            with self._lock:
                self._image_index_building = False

    def rescan_once(self, reason: str = "") -> bool:
        """强制重扫一次（8 秒节流 + 防重入）。

        【2026-11-11 P0】活产线目录被并行任务回写时，单次 scan() 可能漏掉某件作品，
        手机端持旧 id 请求图片/重置/打标会全部 404。重扫一次通常立刻恢复。
        注意：本方法内部会取 self._lock，调用方不得持锁。
        """
        now = time.time()
        # 2 秒节流：手机失败后会连续重试多张图，8 秒会让后续请求全被挡住。
        if now - getattr(self, "_last_rescue_scan_at", 0.0) < 2.0:
            return False
        if getattr(self, "_rescue_scan_running", False):
            return False
        self._last_rescue_scan_at = now
        self._rescue_scan_running = True
        try:
            self.scan(force=True)
            return True
        except Exception as e:
            try:
                print("[Warn] 兜底重扫失败 reason=%r: %r" % (reason, e))
            except Exception:
                pass
            return False
        finally:
            self._rescue_scan_running = False

    def lookup_after_rescan(self, work_id: str) -> Optional[Dict[str, Any]]:
        """重扫后二次寻址（含裸 id 前缀反查）。必须在锁外调用。"""
        if not self.rescan_once("get_work_miss:" + work_id[:40]):
            return None
        with self._lock:
            w = self._works_by_id.get(work_id)
            if w and os.path.exists(w.get("path", "")):
                return w
            if "__link_" not in work_id:
                prefix = work_id + "__link_"
                for k, v in self._works_by_id.items():
                    if k.startswith(prefix) and os.path.exists(v.get("path", "")):
                        return v
            if "__link_" in work_id:
                base = self._works_by_id.get(work_id.split("__link_")[0])
                if base and os.path.exists(base.get("path", "")):
                    return base
            mw = self._moved_works.get(work_id)
            if mw and os.path.exists(mw.get("path", "")):
                return mw
        return None

    def _find_work_in_memory(self, cand_id: str) -> Optional[Dict[str, Any]]:
        """在内存快照中精准匹配作品（含软链接镜像与已移动缓存）。"""
        work = self._works_by_id.get(cand_id)
        if work and os.path.exists(work.get("path", "")):
            return work
        if "__link_" in cand_id:
            base_id = cand_id.split("__link_")[0]
            base_work = self._works_by_id.get(base_id)
            if base_work and os.path.exists(base_work.get("path", "")):
                return base_work
        else:
            prefix = cand_id + "__link_"
            for k, v in list(self._works_by_id.items()):
                if k.startswith(prefix) and os.path.exists(v.get("path", "")):
                    return v
        if cand_id in self._moved_works:
            mw = self._moved_works[cand_id]
            if os.path.exists(mw.get("path", "")):
                return mw
        return None

    def get_work(self, work_id: str) -> Optional[Dict[str, Any]]:
        if self.library_profile == "generic":
            if not self._cached_scan_revision:
                self.scan()
            return self._works_by_id.get(work_id)
        raw_id = work_id or ""
        candidates = [raw_id]
        if " " in raw_id:
            plus_id = raw_id.replace(" ", "+")
            if plus_id not in candidates:
                candidates.append(plus_id)

        # 极速快路（无锁读取内存字典，0ms 避免并发阻塞 /api/online/image）
        if self._works_by_id:
            for cand in candidates:
                hit = self._find_work_in_memory(cand)
                if hit:
                    return hit

        with self._lock:
            if not self._works_by_id:
                self.scan()
            for cand in candidates:
                hit = self._find_work_in_memory(cand)
                if hit:
                    return hit

        # 锁外兜底到 _已发送1次 / _垃圾作品 查找（必须下钻作品集中间层），不阻塞 _lock
        cand_set = {c for c in candidates if c}
        for folder, stage, base_count in (
            (self.STAGE1_FOLDER, "已发送1次", 1),
            (self.GARBAGE_FOLDER, "已废弃-垃圾", 0),
        ):
            base = os.path.join(self.root, folder)
            if not os.path.isdir(base):
                continue
            for name, full in self._iter_work_dirs(base):
                if name not in cand_set:
                    continue
                w = self._inspect_work_dir(full, name, stage, base_count)
                if w:
                    with self._lock:
                        self._moved_works[name] = w
                    return w

        # 【2026-11-11 P0】锁外兜底：单次扫描漏件时强制重扫再查一次。
        # 不能放在 with self._lock 里 —— scan() 也会取同一把锁，会死锁。
        hit = self.lookup_after_rescan(candidates[0])
        if hit:
            return hit
        if len(candidates) > 1:
            with self._lock:
                for cand in candidates[1:]:
                    hit = self._find_work_in_memory(cand)
                    if hit:
                        return hit
        return None

    def snapshot_count(self) -> int:
        """只读计数：非阻塞毫秒级返回，绝不阻塞在全盘扫描锁上。"""
        cached = self._cached_works
        if cached:
            return len(cached)
        return 0

    def invalidate_wire_cache(self) -> None:
        """作废预压缩线缆快照，强制下次重新序列化"""
        with self._scan_state_lock:
            self._wire_revision = -1

    def update_wire_cache(self, works: List[Dict[str, Any]], scan_revision: int) -> None:
        """后台预压缩 categories 与全量 works 快照（0ms 极速下发）"""
        try:
            # 1. 纯净分类预压缩缓存
            counts: Dict[str, int] = {}
            for w in works:
                dest = w.get("destination", "其他")
                counts[dest] = counts.get(dest, 0) + 1
            priority_topics = ["中秋", "国庆", "中秋国庆", "团建游戏"]
            categories = []
            seen_cats = set()
            if os.path.isdir(os.path.join(self.root, "GPT API")):
                categories.append({"name": "GPT API", "count": counts.get("GPT API", 0)})
                seen_cats.add("GPT API")
            for topic in priority_topics:
                if topic in counts and counts[topic] > 0:
                    categories.append({"name": topic, "count": counts[topic]})
                    seen_cats.add(topic)
            dest_categories = []
            for d, cnt in counts.items():
                if d in seen_cats or d in ("其他", ""):
                    continue
                if cnt > 0:
                    dest_categories.append({"name": d, "count": cnt})
                    seen_cats.add(d)
            dest_categories.sort(key=lambda c: (-c["count"], c["name"]))
            categories.extend(dest_categories)
            if "其他" in counts and counts["其他"] > 0:
                categories.append({"name": "其他", "count": counts["其他"]})

            if self.library_profile == "generic":
                categories = self.generic_category_entries(works, scan_revision)

            count_sent = self.get_stage_works_count(self.STAGE1_FOLDER)
            count_garbage = self.get_stage_works_count(self.GARBAGE_FOLDER)
            stages = [
                {"name": "已发送", "count": count_sent},
                {"name": "已标记垃圾", "count": count_garbage},
            ]

            cat_resp = {
                "ok": True,
                "categories": categories,
                "stages": stages,
                "recycle": {"sent": count_sent, "garbage": count_garbage},
                "total": len(works),
                "scanRevision": scan_revision,
            }
            cat_raw = json.dumps(cat_resp, ensure_ascii=False).encode("utf-8")
            cat_gz = gzip_bytes(cat_raw, 6)

            # 2. 默认主列表预压缩缓存 (category=全部, sort=default)
            filtered_all = list(works)
            sort_online_work_entries(filtered_all, "default", "全部")
            works_resp = {
                "ok": True,
                "category": "全部",
                "total": len(filtered_all),
                "scanRevision": scan_revision,
                "viewState": {} if self.library_profile == "generic" else get_gallery_view_state(),
                "works": slim_works_for_wire(filtered_all)
            }
            works_raw = json.dumps(works_resp, ensure_ascii=False).encode("utf-8")
            works_gz = gzip_bytes(works_raw, 6)

            with self._scan_state_lock:
                self._wire_cat_raw = cat_raw
                self._wire_cat_gz = cat_gz
                self._wire_works_raw = works_raw
                self._wire_works_gz = works_gz
                self._wire_revision = scan_revision
        except Exception as e:
            print(f"[DSH-WireCache] 预压缩缓存生成异常：{e!r}")

    def prune_deleted_from_cache(self, specific_deleted_paths: Optional[Set[str]] = None) -> int:
        """从内存快照中瞬时剔除已被删除的物理作品，并作废 Wire 缓存。
        调用此方法后，手机端下一次请求绝不会拿到已不存在的作品，无需等待耗时的全库重扫。
        """
        with self._scan_state_lock:
            cached = list(self._cached_works)
        if not cached:
            return 0
        original_len = len(cached)
        if specific_deleted_paths:
            norm_deleted = {os.path.normcase(os.path.abspath(p)) for p in specific_deleted_paths}
            valid = [
                w for w in cached
                if os.path.normcase(os.path.abspath(w.get("path", ""))) not in norm_deleted
                and os.path.exists(w.get("path", ""))
            ]
        else:
            valid = [
                w for w in cached
                if os.path.exists(w.get("path", ""))
            ]
        pruned_count = original_len - len(valid)
        if pruned_count > 0:
            with self._scan_state_lock:
                self._cached_works = valid
                self._works_by_id = {w["id"]: w for w in valid}
                self._scan_revision += 1
                self._cached_scan_revision = self._scan_revision
                self._wire_revision = -1
            print(f"[WorkScanner] 瞬时剔除 {pruned_count} 套已物理删除的作品快照，当前保留 {len(valid)} 套")
        return pruned_count

    def apply_work_mutation_in_memory(
        self,
        work_id: str,
        updater=None,
        *,
        match_source_path: str = "",
        remove: bool = False,
        remove_source_path: str = "",
        moved_work: Optional[Dict[str, Any]] = None,
        insert_work: Optional[Dict[str, Any]] = None,
        clear_stage_cache: bool = False,
        schedule_bg_scan: bool = True,
    ) -> int:
        """毫秒级原地更新/剔除/插入内存作品快照并作废 wire 缓存，绝不申请扫描大锁 self._lock。"""
        def _norm_abs(p: str) -> str:
            return os.path.normcase(os.path.abspath(p)) if p else ""

        norm_match = _norm_abs(match_source_path)
        norm_remove_src = _norm_abs(remove_source_path)

        with self._scan_state_lock:
            cached = list(self._cached_works)
            new_works: List[Dict[str, Any]] = []
            if remove:
                for w in cached:
                    wid = w.get("id")
                    if wid == work_id:
                        continue
                    if norm_remove_src:
                        wp = _norm_abs(w.get("path", ""))
                        ws = _norm_abs(w.get("source_path", ""))
                        if wp == norm_remove_src or ws == norm_remove_src:
                            continue
                    new_works.append(w)
                if moved_work is not None:
                    self._moved_works[work_id] = moved_work
            elif insert_work is not None:
                ins = dict(insert_work)
                ins_id = ins.get("id") or work_id
                new_works.append(ins)
                for w in cached:
                    wid = w.get("id")
                    if wid == work_id or wid == ins_id:
                        continue
                    new_works.append(w)
                self._moved_works.pop(work_id, None)
                if ins_id:
                    self._moved_works.pop(ins_id, None)
            else:
                for w in cached:
                    wid = w.get("id")
                    matched = (wid == work_id)
                    if not matched and norm_match:
                        wp = _norm_abs(w.get("path", ""))
                        ws = _norm_abs(w.get("source_path", ""))
                        if wp == norm_match or ws == norm_match:
                            matched = True
                    if matched and updater is not None:
                        nw = dict(w)
                        updater(nw)
                        new_works.append(nw)
                    else:
                        new_works.append(w)

            self._cached_works = new_works
            self._works_by_id = {w["id"]: w for w in new_works if w.get("id")}
            self._mutation_seq += 1
            self._scan_revision += 1
            self._cached_scan_revision = self._scan_revision
            self._wire_revision = -1
            remaining = len(new_works)

        if clear_stage_cache:
            self.invalidate_stage_cache()
        if schedule_bg_scan:
            self._schedule_background_scan(force=True)
        return remaining

    def scan_throttled(self, force: bool = False) -> List[Dict[str, Any]]:
        """兼容现有 HTTP 调用方的快照入口。"""
        return self.scan_snapshot_throttled(force=force)[0]

    def scan_snapshot_throttled(self, force: bool = False) -> Tuple[List[Dict[str, Any]], int]:
        """HTTP 读路由返回现有快照，并把过期/强刷扫描合并到单个后台任务。

        服务启动时会先完成一次同步预热；若无快照则保留同步冷启动兜底。正常列表
        请求绝不等待 scanner._lock，避免 watchdog 或慢磁盘扫描把手机卡到读超时。
        """
        requested_force = force
        force_allowed = force
        if force:
            now = time.time()
            with self._scan_state_lock:
                if self._last_force_scan and (now - self._last_force_scan < FORCE_SCAN_MIN_INTERVAL):
                    self._force_scan_throttled += 1
                    force_allowed = False
                else:
                    self._last_force_scan = now
            # 主动刷新时，毫秒级自检剔除已不存在的物理作品
            self.prune_deleted_from_cache()

        with self._scan_state_lock:
            cached = self._cached_works
            cached_revision = self._cached_scan_revision
            is_refreshing = self._scan_refreshing
        has_snapshot = bool(cached_revision) if self.library_profile == "generic" else bool(cached)
        if not has_snapshot:
            # 如果已有启动线程或后台线程正在扫描，绝不阻塞当前 HTTP 线程！
            if is_refreshing:
                return [], cached_revision
            # run_service() 在开始接收请求前预热缓存；此分支仅用于测试/异常冷启动。
            works = self.scan(force=force_allowed)
            with self._scan_state_lock:
                return works, self._cached_scan_revision

        # refresh=1 被限速时不偷偷退化为 TTL 刷新，否则连续点击仍会反复触发全盘扫描。
        if requested_force and not force_allowed:
            return cached, cached_revision

        stale = (time.time() - self._last_scan_time) >= SCAN_CACHE_TTL
        with self._scan_state_lock:
            cleanup_active = self._cleanup_refreshing
        if (force_allowed or stale) and not cleanup_active:
            self._schedule_background_scan(force=force_allowed)
        return cached, cached_revision

    def _schedule_background_scan(self, force: bool = False) -> bool:
        """启动至多一个后台扫描（支持运行期间新写变更的 pending 合并续扫）；返回是否新启动了任务。"""
        with self._scan_state_lock:
            if self._scan_refreshing:
                if force:
                    self._scan_pending_force = True
                return False
            self._scan_refreshing = True

        def _run_scan():
            works: List[Dict[str, Any]] = []
            cur_force = force
            passes = 0
            try:
                while True:
                    passes += 1
                    started = time.perf_counter()
                    works = self.scan(force=cur_force)
                    print(f"[DSH-157] background scan complete: works={len(works)} elapsed_ms={_dsh157_elapsed_ms(started)}")
                    with self._scan_state_lock:
                        if self._scan_pending_force and passes < 3:
                            self._scan_pending_force = False
                            cur_force = True
                            continue
                        self._scan_refreshing = False
                        break
                # DSH-182：扫描完顺手预热封面缩略图（独立线程，不占用本线程退出）
                try:
                    if self.library_profile == "legacy":
                        self._schedule_thumb_prewarm(works)
                except Exception as _pw_exc:
                    print(f"[DSH-182] thumb prewarm schedule failed: {type(_pw_exc).__name__}")
            except Exception as exc:
                print(f"[DSH-157] background scan failed: {type(exc).__name__}")
            finally:
                with self._scan_state_lock:
                    self._scan_refreshing = False
                    self._scan_pending_force = False

        thread = threading.Thread(target=_run_scan, name="DSH157-list-scan", daemon=True)
        try:
            thread.start()
        except Exception:
            with self._scan_state_lock:
                self._scan_refreshing = False
                self._scan_pending_force = False
            raise
        return True

    def _schedule_thumb_prewarm(self, works: List[Dict[str, Any]]) -> bool:
        """DSH-182：后台限速预热每套作品的封面缩略图，让列表滑动磁盘命中（~5ms）。

        实测磁盘缓存命中 0 时冷生成 0.3~0.7s/张（PIL 解码 PNG），手机滑列表遇冷图即卡。
        只预热封面（列表唯一刚需，385 张 ≈ 3 分钟），每张间隔 sleep 限速避免 PIL 抢 GIL
        拖慢 HTTP 线程；single-flight，扫描 revision 更新会带新一轮。
        """
        if not HAS_PIL:
            return False
        # DSH-184：全局节流。上一轮跑完 10 分钟内不再重跑（详见 PREWARM_MIN_INTERVAL_SEC 注释）。
        last_run = float(self._thumb_prewarm_stats.get("lastRunAt") or 0.0)
        if last_run > 0 and (time.time() - last_run) < PREWARM_MIN_INTERVAL_SEC:
            return False
        with self._scan_state_lock:
            if self._thumb_prewarming:
                return False
            self._thumb_prewarming = True
        self._thumb_prewarm_stats["running"] = True
        self._thumb_prewarm_stats["warmed"] = 0
        self._thumb_prewarm_stats["total"] = 0
        self._thumb_prewarm_stats["skipped"] = 0

        def _run():
            started = time.perf_counter()
            try:
                for w in works:
                    images = w.get("images") or []
                    if not images:
                        continue
                    rel = images[0]  # 封面 = 列表唯一刚需
                    file_name = os.path.basename(rel)
                    try:
                        img_path = self.resolve_image_for_work(w, file_name) or ""
                    except Exception:
                        img_path = ""
                    if not img_path or not os.path.isfile(img_path):
                        continue
                    try:
                        mtime = os.path.getmtime(img_path)
                    except Exception:
                        mtime = 0
                    # DSH-184：磁盘缩略图已存在就跳过，不读原图、不跑 PIL、不 sleep。
                    # 没有这一步的话，即使有 10 分钟节流，每次跑仍是全量 385 张解码。
                    cache_key = hashlib.md5(f"{img_path}_{mtime}".encode("utf-8")).hexdigest()
                    if os.path.isfile(os.path.join(DISK_THUMB_DIR, cache_key + ".jpg")):
                        self._thumb_prewarm_stats["skipped"] += 1
                        continue
                    try:
                        build_thumbnail_bytes(img_path, mtime)
                    except Exception:
                        pass
                    self._thumb_prewarm_stats["warmed"] += 1
                    self._thumb_prewarm_stats["total"] += 1
                    time.sleep(0.12)  # 限速：PIL 解码是 CPU 密集，避免抢 GIL 拖慢 HTTP
                self._thumb_prewarm_stats["lastRunAt"] = time.time()
                self._thumb_prewarm_stats["elapsedMs"] = int((time.perf_counter() - started) * 1000)
                print(f"[DSH-184] thumb prewarm complete: generated={self._thumb_prewarm_stats['warmed']} "
                      f"skipped={self._thumb_prewarm_stats.get('skipped', 0)} "
                      f"elapsed_ms={self._thumb_prewarm_stats['elapsedMs']}")
            except Exception as exc:
                print(f"[DSH-182] thumb prewarm failed: {type(exc).__name__}")
            finally:
                with self._scan_state_lock:
                    self._thumb_prewarming = False
                self._thumb_prewarm_stats["running"] = False

        thread = threading.Thread(target=_run, name="DSH182-thumb-prewarm", daemon=True)
        try:
            thread.start()
        except Exception:
            with self._scan_state_lock:
                self._thumb_prewarming = False
            self._thumb_prewarm_stats["running"] = False
            raise
        return True

    def scan_status(self) -> Dict[str, Any]:
        """轻量只读扫描状态，供设备端在后台刷新完成后更新列表。"""
        with self._scan_state_lock:
            return {
                "revision": self._scan_revision,
                "completedAt": self._last_scan_time,
                "refreshing": self._scan_refreshing or self._cleanup_refreshing,
            }

    def schedule_expired_cleanup(self) -> bool:
        """把列表读取前的到期巡检移出 HTTP 线程，与 watchdog 的周期巡检合并。"""
        if self.library_profile == "generic":
            return False
        now = time.time()
        with self._scan_state_lock:
            if self._cleanup_refreshing or now - self._last_cleanup_schedule_time < 60.0:
                return False
            self._cleanup_refreshing = True
            self._last_cleanup_schedule_time = now

        def _run_cleanup():
            try:
                self.cleanup_expired_works()
            except Exception as exc:
                print(f"[DSH-157] background expiry cleanup failed: {type(exc).__name__}")
            finally:
                with self._scan_state_lock:
                    self._cleanup_refreshing = False
                    stale = bool(self._cached_works) and (time.time() - self._last_scan_time >= SCAN_CACHE_TTL)
                if stale:
                    self._schedule_background_scan(force=False)

        thread = threading.Thread(target=_run_cleanup, name="DSH157-expiry-cleanup", daemon=True)
        try:
            thread.start()
        except Exception:
            with self._scan_state_lock:
                self._cleanup_refreshing = False
            raise
        return True

    def _scan_generic(self, force: bool) -> List[Dict[str, Any]]:
        with self._lock:
            if not force and self._cached_scan_revision and time.time() - self._last_scan_time < SCAN_CACHE_TTL:
                return self._cached_works
            with self._scan_state_lock:
                start_mutation_seq = self._mutation_seq
            rules = self._load_filter_rules()
            rules_sig = (self._filter_rules_cache_key, json.dumps(rules, sort_keys=True, ensure_ascii=False))
            categories = tuple(self._generic_dirs(self.root))
            raw_to_disp, _ = self._build_generic_l1_display_map(
                categories, strip_prefix=bool(rules.get("stripNumberPrefix", True))
            )
            works = []
            active_paths = set()

            def _enrich_generic_work(w: Dict[str, Any], raw_l1: str, l2: str, l3: str) -> Dict[str, Any]:
                disp_l1 = raw_to_disp.get(raw_l1, raw_l1)
                w["categoryRaw"] = raw_l1
                w["destination"] = disp_l1
                w["shelf"] = disp_l1
                w["subCategory"] = l2
                w["thirdCategory"] = l3
                month = self._extract_work_month(
                    l2, l3, w.get("title", ""), w.get("formattedDate", ""), int(w.get("createdAtMs") or 0)
                )
                w["month"] = month
                facets = self._evaluate_work_facets(w, rules)
                w["facets"] = facets
                # Keep searchBlob aligned with extracted hierarchy/facet terms (in-memory only)
                extra_terms = [raw_l1, disp_l1, l2, l3, month]
                for vals in facets.values():
                    extra_terms.extend(vals)
                extra_str = " ".join(t for t in extra_terms if t)
                if extra_str:
                    w["searchBlob"] = (str(w.get("searchBlob") or "") + " " + extra_str).strip()
                return w

            for category in categories:
                disp_cat = raw_to_disp.get(category, category)
                directory = os.path.join(self.root, category)
                for name in self._generic_dirs(directory):
                    path = os.path.join(directory, name)
                    active_paths.add(path)
                    try:
                        work = self._inspect_work_dir(path, name, "待首发", 0, default_category=disp_cat)
                    except (OSError, ValueError, TypeError, AttributeError) as exc:
                        _scan_error("generic-work", path, exc)
                        work = None
                    if work is not None and (work.get("imageCount", 0) > 0 or not work.get("copyMissing", True)):
                        works.append(_enrich_generic_work(work, category, "", ""))
                    else:
                        # 兼容两级分类子目录（如 01_精准团建/01月/<作品>），保持一级归属不变
                        for child_name in self._generic_dirs(path):
                            child_path = os.path.join(path, child_name)
                            active_paths.add(child_path)
                            try:
                                c_work = self._inspect_work_dir(child_path, child_name, "待首发", 0, default_category=disp_cat)
                            except (OSError, ValueError, TypeError, AttributeError) as exc:
                                _scan_error("generic-child-work", child_path, exc)
                                continue
                            if c_work is not None and (c_work.get("imageCount", 0) > 0 or not c_work.get("copyMissing", True)):
                                works.append(_enrich_generic_work(c_work, category, name, ""))
                            else:
                                # 兼容三级分类子目录（如 01_精准团建/01月/桐庐/<作品>），保持一级归属不变
                                for grandchild_name in self._generic_dirs(child_path):
                                    grandchild_path = os.path.join(child_path, grandchild_name)
                                    active_paths.add(grandchild_path)
                                    try:
                                        gc_work = self._inspect_work_dir(grandchild_path, grandchild_name, "待首发", 0, default_category=disp_cat)
                                    except (OSError, ValueError, TypeError, AttributeError) as exc:
                                        _scan_error("generic-grandchild-work", grandchild_path, exc)
                                        continue
                                    if gc_work is not None and (gc_work.get("imageCount", 0) > 0 or not gc_work.get("copyMissing", True)):
                                        works.append(_enrich_generic_work(gc_work, category, name, child_name))

            self._inspect_cache = {
                key: value for key, value in self._inspect_cache.items() if key[0] in active_paths
            }
            with self._scan_state_lock:
                if self._mutation_seq != start_mutation_seq:
                    self._scan_pending_force = True
                    return list(self._cached_works)
                self._last_scan_time = time.time()
                if (
                    self._cached_scan_revision
                    and self._generic_categories == categories
                    and self._generic_raw_to_display == raw_to_disp
                    and getattr(self, "_generic_rules_sig", None) == rules_sig
                    and self._cached_works == works
                ):
                    return self._cached_works
                self._works_by_id = {work["id"]: work for work in works}
                self._generic_categories = categories
                self._generic_raw_to_display = raw_to_disp
                self._generic_rules_sig = rules_sig
                self._scan_revision += 1
                self._cached_scan_revision = self._scan_revision
                self._cached_works = works
                rev = self._cached_scan_revision
            self.update_wire_cache(works, rev)
            return works

    def scan(self, force: bool = False) -> List[Dict[str, Any]]:
        if self.library_profile == "generic":
            return self._scan_generic(force)
        now = time.time()
        if not force and self._cached_works and (now - self._last_scan_time < SCAN_CACHE_TTL):
            return self._cached_works
        with self._lock:
            if force:
                # 【2026-09-21 修复】force 的语义是「磁盘已变，缓存一律作废」。
                # 此前只清 _cached_works / _last_scan_time，漏了 _stage_cache
                # （回收站两个 Tab 的 5 秒缓存）⇒ 手机端点「重置」后立刻重拉列表，
                # 仍拿到 useCount=1 的旧值，表现为「重置失败」（5 秒后又自己好）。
                with self._stage_cache_lock:
                    self._stage_cache.clear()
                    self._stage_counts_cache.clear()
            if not force and self._cached_works and (now - self._last_scan_time < SCAN_CACHE_TTL):
                return self._cached_works
            with self._scan_state_lock:
                start_mutation_seq = self._mutation_seq

            # 自愈扫描：自动清理失效死链软链接 (DSH Junction Healer)，仅 force 或间隔 >300s 触发
            if force or (now - getattr(self, "_last_healer_time", 0) > 300):
                self._last_healer_time = now
                try:
                    prune_dangling_junctions(self.root)
                except Exception:
                    pass

            results = []
            seen_ids = set()
            _slot_guard_reset()   # 槽位守卫计数按「本轮扫描」统计，避免累积值误导

            IGNORED_NAMES = {
                "已发送1次（微信公众号可发）", "_已发送1次（微信公众号可发）",
                "_已发送一次", "已发送2次（其他平台可发）", "_已发送2次（其他平台可发）",
                "已废弃-负面样本库", "归档", "不合格成品", "temp", "cache", "scripts",
                "_portfolio_backup", "_portfolio_move_logs", "_不合格成品合集", "_作品历史数据",
                "_制作中", "_待补全_单封面作品集", "_测试验收", "_生产计划与排产参考", "_重复待处理",
                "_垃圾作品样本",
                "发布空间", "待制作待补全", "抖音小红书"
            }
            # 【2026-10-25】扫描前确保归档目录存在：用户要求「本地没有就创建一个」。
            # `_` 前缀 ⇒ 自动被下面的开始字符过滤挡掉，不参与扫描。
            ensure_sent_folder(self.root)

            try:
                root_entries = os.listdir(self.root)
            except Exception as _e:
                _scan_error("root-listdir", self.root, _e)
                root_entries = []

            for entry in root_entries:
                if entry.startswith(".") or entry.startswith("_") or entry in IGNORED_NAMES:
                    continue
                full_path = os.path.join(self.root, entry)
                if not os.path.isdir(full_path):
                    continue

                # 兼容根目录下直接出图的单个作品
                try:
                    direct_work = self._inspect_work_dir(full_path, entry, "待首发", 0)
                except Exception as _e:
                    _scan_error("root-entry", full_path, _e)
                    direct_work = None

                if direct_work:
                    if direct_work["id"] not in seen_ids:
                        seen_ids.add(direct_work["id"])
                        results.append(direct_work)
                    continue

                # 货架目录安全守卫：确保非货架/工作区目录（如未以_命名的产线/草稿/临时目录）绝对不进入货架扫描
                if not is_shelf_folder(entry):
                    _scan_error("skipped-shelf-dir", full_path, Exception("Directory skipped: not a recognized shelf"))
                    continue

                # 扫描各分类目录（如 安吉成品、莫干山成品、杭州成品、中秋国庆成品、团建游戏成品、综合与其它城市 等）
                default_cat = extract_category_from_folder_name(entry)
                try:
                    sub_entries = os.listdir(full_path)
                except Exception as _e:
                    _scan_error("cat-dir-list", full_path, _e)
                    continue

                for sub in sub_entries:
                    if sub.startswith(".") or sub.startswith("_"):
                        continue
                    sub_path = os.path.join(full_path, sub)
                    if not os.path.isdir(sub_path):
                        continue

                    try:
                        work = self._inspect_work_dir(sub_path, sub, "待首发", 0, default_category=default_cat)
                    except Exception as _e:
                        _scan_error("sub-entry", sub_path, _e)
                        work = None

                    if work:
                        if work["id"] not in seen_ids:
                            seen_ids.add(work["id"])
                            results.append(work)
                    else:
                        # 兼容两级分类子目录（如 01_精准团建/01月、03_团建泛流量合集/杭州、作品集_099 等）
                        _skip_sub_kws = ("产线", "正在制作", "制作中", "暂存", "样本", "台账", "排产", "草稿", "工作区", "workspace", "pipeline", "draft", "backup", "cache")
                        if not any(kw in sub for kw in _skip_sub_kws):
                            child_default_cat = extract_category_from_folder_name(sub) or default_cat
                            try:
                                child_entries = os.listdir(sub_path)
                                for child in child_entries:
                                    if child.startswith(".") or child.startswith("_"):
                                        continue
                                    child_path = os.path.join(sub_path, child)
                                    if not os.path.isdir(child_path):
                                        continue
                                    try:
                                        c_work = self._inspect_work_dir(child_path, child, "待首发", 0, default_category=child_default_cat)
                                    except Exception as _ce:
                                        _scan_error("child-entry", child_path, _ce)
                                        c_work = None
                                    if c_work:
                                        if c_work["id"] not in seen_ids:
                                            seen_ids.add(c_work["id"])
                                            results.append(c_work)
                                    elif not any(kw in child for kw in _skip_sub_kws):
                                        # 兼容三级分类子目录（如 01_精准团建/01月/桐庐/<作品>）
                                        grandchild_default_cat = extract_category_from_folder_name(child) or child_default_cat
                                        try:
                                            for grandchild in os.listdir(child_path):
                                                if grandchild.startswith(".") or grandchild.startswith("_"):
                                                    continue
                                                grandchild_path = os.path.join(child_path, grandchild)
                                                if not os.path.isdir(grandchild_path):
                                                    continue
                                                try:
                                                    gc_work = self._inspect_work_dir(grandchild_path, grandchild, "待首发", 0, default_category=grandchild_default_cat)
                                                except Exception as _gce:
                                                    _scan_error("grandchild-entry", grandchild_path, _gce)
                                                    gc_work = None
                                                if gc_work and gc_work["id"] not in seen_ids:
                                                    seen_ids.add(gc_work["id"])
                                                    results.append(gc_work)
                                        except Exception:
                                            pass
                            except Exception:
                                pass

            # 【2026-11-11 P0-1 d】多轮缺失保留缓冲机制（杜绝活产线并发写入瞬态掉件）：
            # 若上一轮已存在的作品在本次扫描因写入锁定/文件瞬态不可见而未扫到，
            # 只要其物理目录仍然存在，保留该作品（最多连续容忍 3 轮缺失），防止前端列表抖动和 404。
            new_ids = {w["id"] for w in results}
            if not hasattr(self, "_work_miss_counter"):
                self._work_miss_counter = {}
            current_miss_counter = {}
            if self._works_by_id:
                for old_id, old_work in self._works_by_id.items():
                    if old_id not in new_ids:
                        old_path = old_work.get("path", "")
                        if old_path and os.path.exists(old_path):
                            misses = self._work_miss_counter.get(old_id, 0) + 1
                            current_miss_counter[old_id] = misses
                            if misses <= 3:
                                results.append(old_work)
                                new_ids.add(old_id)
            self._work_miss_counter = current_miss_counter

            # 按时间倒序（标题通常带时间戳）
            results.sort(key=lambda w: w.get("title", ""), reverse=True)
            with self._scan_state_lock:
                if self._mutation_seq != start_mutation_seq:
                    self._scan_pending_force = True
                    return list(self._cached_works)
                self._works_by_id = {w["id"]: w for w in results}
                self._last_scan_time = time.time()
                self._scan_revision += 1
                self._cached_scan_revision = self._scan_revision
                self._cached_works = results
                rev = self._cached_scan_revision
            # DSH-128：_moved_works 只增不减，趁每轮**真的**全盘扫描顺手清一次。
            # 挂在这里而不是缓存命中的提前返回路径上：清理要 stat 每一条，
            # 没必要在「读缓存」这种高频短路径上反复跑。
            self.prune_moved_works()
            self.update_wire_cache(results, rev)
            return results

    # ==================== DSH-110：文件系统轮询监听 ====================
    # 用 stdlib os.scandir + mtime 对比实现，无第三方依赖。
    # 每 60 秒扫描一遍 self.root 下的 (path, mtime)，发现新增/删除/变更 → 触发 scan(force=True)
    # 这样 GPT API 实时产出的作品图只要落到 DEFAULT_LIBRARY_ROOT 下，
    # 最迟 60 秒内会被服务端扫到，手机端下次拉列表（refresh=1 或自动重扫）即看到最新。

    def _walk_root_paths(self) -> Set[Tuple[str, float]]:
        """遍历 self.root 下所有分类目录与作品目录的 (path, mtime)，跳过 ./_ 开头目录。"""
        out: Set[Tuple[str, float]] = set()
        if not os.path.isdir(self.root):
            return out

        def _safe_mtime(p: str) -> float:
            try:
                return os.path.getmtime(p)
            except (OSError, PermissionError):
                return 0.0

        IGNORED_NAMES = {
            SENT_FOLDER,
            "已发送1次（微信公众号可发）", "_已发送1次（微信公众号可发）",
            "_已发送一次", "已发送2次（其他平台可发）", "_已发送2次（其他平台可发）",
            "已废弃-负面样本库", "归档", "不合格成品", "temp", "cache", "scripts",
            "_portfolio_backup", "_portfolio_move_logs", "_不合格成品合集", "_作品历史数据",
            "_制作中", "_待补全_单封面作品集", "_测试验收", "_生产计划与排产参考", "_重复待处理",
            "_垃圾作品样本",
            "发布空间", "待制作待补全", "抖音小红书"
        }

        if self.library_profile == "generic":
            rules_path = os.path.join(self.root, "_gallery_filter_rules.json")
            if os.path.isfile(rules_path):
                out.add((rules_path, _safe_mtime(rules_path)))
            for category in self._generic_dirs(self.root):
                category_path = os.path.join(self.root, category)
                out.add((category_path, _safe_mtime(category_path)))
                for work in self._generic_dirs(category_path):
                    work_path = os.path.join(category_path, work)
                    out.add((work_path, _safe_mtime(work_path)))
                    for sub in self._generic_dirs(work_path):
                        sub_path = os.path.join(work_path, sub)
                        out.add((sub_path, _safe_mtime(sub_path)))
                        for gc in self._generic_dirs(sub_path):
                            gc_path = os.path.join(sub_path, gc)
                            out.add((gc_path, _safe_mtime(gc_path)))
            return out

        # 1. 扫描所有非 . 非 _ 开头的目录及根目录直出作品
        try:
            for entry in os.listdir(self.root):
                if entry.startswith(".") or entry.startswith("_") or entry in IGNORED_NAMES:
                    continue
                full = os.path.join(self.root, entry)
                if not os.path.isdir(full):
                    continue
                out.add((full, _safe_mtime(full)))
                # 遍历分类目录下的作品或中间层
                try:
                    for sub in os.listdir(full):
                        if sub.startswith(".") or sub.startswith("_"):
                            continue
                        sub_full = os.path.join(full, sub)
                        if os.path.isdir(sub_full):
                            out.add((sub_full, _safe_mtime(sub_full)))
                            # 兼容两级/三级分类中间层（如 01_精准团建/01月/桐庐、作品集_099、团建游戏 等）再下钻监听
                            try:
                                for child in os.listdir(sub_full):
                                    if child.startswith(".") or child.startswith("_"):
                                        continue
                                    child_full = os.path.join(sub_full, child)
                                    if os.path.isdir(child_full):
                                        out.add((child_full, _safe_mtime(child_full)))
                                        if re.match(r"^\d{2}月$|^四季通用$", sub):
                                            try:
                                                for gc in os.listdir(child_full):
                                                    if gc.startswith(".") or gc.startswith("_"):
                                                        continue
                                                    gc_full = os.path.join(child_full, gc)
                                                    if os.path.isdir(gc_full):
                                                        out.add((gc_full, _safe_mtime(gc_full)))
                                            except (OSError, PermissionError):
                                                pass
                            except (OSError, PermissionError):
                                pass
                except (OSError, PermissionError):
                    pass
        except (OSError, PermissionError):
            pass

        # 2. 「_已发送1次」回收站（监控其变更以便回收站界面即时同步）
        stage1 = os.path.join(self.root, self.STAGE1_FOLDER)
        if os.path.isdir(stage1):
            try:
                for entry in os.listdir(stage1):
                    if entry.startswith(".") or entry.startswith("_"):
                        continue
                    full = os.path.join(stage1, entry)
                    if os.path.isdir(full):
                        out.add((full, _safe_mtime(full)))
            except (OSError, PermissionError):
                pass

        return out

    def _poll_diff(self) -> bool:
        """单次轮询：对比 _watchdog_paths 与当前 _walk_root_paths()，有差异 → force scan。

        返回 True 表示本轮触发了重扫。
        """
        now = time.time()
        current = self._walk_root_paths()
        prev = self._watchdog_paths
        # 首次轮询：只记录不触发（避免启动时全量 noise）
        if not prev and (self.library_profile == "legacy" or not self._watchdog_last_poll):
            self._watchdog_paths = current
            self._watchdog_last_poll = now
            return False

        prev_by_path = {p: m for p, m in prev}
        curr_paths = {p for p, _ in current}
        prev_paths = {p for p, _ in prev}
        new_paths = curr_paths - prev_paths
        deleted_paths = prev_paths - curr_paths
        mtime_changed = {
            path
            for path, mtime in current
            if path in prev_by_path and prev_by_path[path] != mtime
        }

        # 上帝视角加固：只有真实发生作品文件夹新增或删除时才触发，绝不因单纯的 mtime 变动频繁全盘重扫
        has_structural_change = bool(new_paths or deleted_paths or
                                     (self.library_profile == "generic" and mtime_changed))
        self._watchdog_paths = current
        self._watchdog_last_poll = now

        # 若发现有物理目录被删除，立即毫秒级从内存快照剔除，避免手机读到残余幽灵
        if deleted_paths:
            self.prune_deleted_from_cache(deleted_paths)

        if has_structural_change:
            # 防抖与冷却：由 120s 缩短至 3s，保证电脑端文件变动即时感知与重扫
            if now - self._last_scan_time > 3.0:
                self._watchdog_last_change = now
                try:
                    scheduled = self._schedule_background_scan(force=True)
                    print(f"[DSH-110 watchdog] 检测到货架结构变更 → background scan {'scheduled' if scheduled else 'already active'}: +{len(new_paths)} / -{len(deleted_paths)}")
                except Exception as e:
                    print(f"[DSH-110 watchdog] scan 失败：{e!r}")
                return True
        return False

    def _start_watchdog_loop(self) -> None:
        """启动后台轮询线程（daemon 模式，服务退出时自动结束）。"""
        if self._watchdog_thread is not None and self._watchdog_thread.is_alive():
            return
        self._watchdog_stop.clear()

        def _run():
            self._watchdog_active = True
            # 启动后等 5 秒再做第一次轮询（让首次 force scan 先完成）
            time.sleep(5.0)
            while not self._watchdog_stop.is_set():
                # DSH-140: 每次轮询优先主动巡检货架上到期的作品并自动移入回收站
                try:
                    self.cleanup_expired_works()
                except Exception as e:
                    print(f"[DSH-140 watchdog] 到期巡检异常：{e!r}")
                try:
                    self._poll_diff()
                except Exception as e:
                    print(f"[DSH-110 watchdog] 轮询异常：{e!r}")
                # DSH-140 & DSH-AntiGhost: 改为每 10 秒轮询一次，保障作品到期/删除后快速同步下架
                if self._watchdog_stop.wait(10.0):
                    break
            self._watchdog_active = False

        self._watchdog_thread = threading.Thread(target=_run, name="DSH110-watchdog", daemon=True)
        self._watchdog_thread.start()
        print(f"[DSH-110 watchdog] 启动完成，每 10s 轮询一次")

    def stop_watchdog(self) -> None:
        self._watchdog_stop.set()
        if self._watchdog_thread is not None:
            self._watchdog_thread.join(timeout=3.0)

    def watchdog_status(self) -> Dict[str, Any]:
        """暴露给 /api/online/status：监控线程状态 + 上次轮询/变更时间。"""
        return {
            "active": self._watchdog_active,
            "intervalSec": 30.0,
            "lastPollAt": self._watchdog_last_poll,
            "lastChangeAt": self._watchdog_last_change,
            "trackedPaths": len(self._watchdog_paths),
            "rootDir": self.root,
        }

    def move_work_to_stage1(self, target_work: Dict[str, Any], device_name: str = "电脑端发送", action_type: str = "dispatched", target_folder: Optional[str] = None) -> Tuple[bool, str, str]:
        """把作品从货架物理移入归档目录（普通成品 -> `_已发送`；HR 成品 -> `_HR已发送`）。

        【2026-10-25 语义变更】归档只由**电脑端发送成功**触发；手机端 `/api/online/use-work`
        已不再调用本方法（发送就是发送，不搬家）。
        【2026-11-17 规则】HR 成品进驻统一成品库，单独落入 `_HR已发送` 物理隔离。
        """
        src_path = target_work.get("path", "")
        if not src_path or not os.path.exists(src_path):
            return False, "", "原作品路径不存在"
        folder_name = os.path.basename(src_path)
        use_count = target_work.get("useCount", 0)
        work_id = target_work.get("id", "")

        root_dir = self.root
        dest_folder = target_folder or (HR_SENT_FOLDER if is_hr_work(target_work) else SENT_FOLDER)
        dest_base = os.path.join(root_dir, dest_folder)
        os.makedirs(dest_base, exist_ok=True)

        target_dest = os.path.join(dest_base, folder_name)
        if os.path.exists(target_dest) and os.path.abspath(target_dest) != os.path.abspath(src_path):
            ts = time.strftime("%Y%m%d_%H%M%S")
            target_dest = os.path.join(dest_base, f"{folder_name}_{ts}")

        if os.path.abspath(target_dest) == os.path.abspath(src_path):
            return True, target_dest, f"作品已位于「{dest_folder}」"

        move_err = None
        for attempt in range(3):
            try:
                shutil.move(src_path, target_dest)
                move_err = None
                break
            except Exception as e:
                move_err = e
                time.sleep(0.3)

        if move_err is not None:
            try:
                shutil.copytree(src_path, target_dest, dirs_exist_ok=True)
                shutil.rmtree(src_path, ignore_errors=True)
                move_err = None
            except Exception as e2:
                move_err = e2

        if move_err is not None:
            return False, "", f"物理移动失败: {str(move_err)}"

        target_work["path"] = target_dest
        self._moved_works[work_id] = target_work
        self.invalidate_stage_cache()

        log_portfolio_move(root_dir, device_name, work_id, src_path, target_dest, use_count, action_type)

        return True, target_dest, f"已移入「{dest_folder}」"

    def cleanup_expired_works(self) -> List[Dict[str, Any]]:
        """DSH-140: 主动巡检货架上到期未下架的作品，自动移入回收站并清理软链接镜像。"""
        if self.library_profile == "generic":
            return []
        now = time.time()
        if now - getattr(self, "_last_cleanup_expired_time", 0.0) < 60.0:
            return []
        self._last_cleanup_expired_time = now
        now_ms = int(now * 1000)
        cleaned: List[Dict[str, Any]] = []
        with self._lock:
            works_to_check = list(self._cached_works)

        for work in works_to_check:
            expire_at = int(work.get("expireAtMs") or 0)
            if expire_at > 0 and now_ms >= expire_at:
                work_id = work.get("id", "")
                work_path = work.get("path", "")
                is_hr = is_hr_work(work)
                is_link = (work.get("is_symlink", False) or is_junction_or_symlink(work_path)) and not is_hr

                if is_link:
                    unlink_ok, unlink_msg = unlink_junction(work_path, self.root)
                    cleaned.append({
                        "workId": work_id,
                        "type": "symlink_unlinked",
                        "path": work_path,
                        "message": unlink_msg
                    })
                    continue

                # DSH-203：到期自动下架只对「用过」的作品成立 —— 与手动删除同一口径
                # （用过 → `_已发送` / `_HR已发送`；没用过的留在货架，绝不因为一个到期时间被搬走）。
                if not work_has_been_used(work):
                    continue
                target_f = HR_SENT_FOLDER if is_hr else SENT_FOLDER
                ok, dest_path, msg = self.move_work_to_stage1(work, "系统自动到期守护", "expired_auto_clean", target_folder=target_f)
                if ok:
                    try:
                        cleanup_junctions_for_source(work_path, self.root)
                    except Exception as ce:
                        print(f"[Warn] 清理关联软链接失败: {ce}")
                    cleaned.append({
                        "workId": work_id,
                        "type": "moved_to_stage1",
                        "path": dest_path,
                        "message": msg
                    })
                    print(f"[DSH-140] 作品倒计时已到期，系统守护已自动移入「{target_f}」: {work_id} -> {dest_path}")

        if cleaned:
            self.invalidate_stage_cache()
            self.scan(force=True)

        return cleaned

    def _collect_images(self, dir_path: str, files: List[str]) -> List[str]:
        """收集作品成品图的客户端标识列表。

        两级策略（2026-09-21 修「图在 产出素材/ 子目录 ⇒ 手机看不到」）：
        ① 作品根目录有图 → 返回**成品库根相对路径**（2026-09-24 起与 ② 同口径，全局唯一）；
        ② 根目录无图 → 回退到产线标准素材子目录（IMAGE_SUBDIR_FALLBACKS），
           返回**成品库根相对路径**，保证全局唯一：
             - iOS 走 `?path=`，resolve_image_path() 原生支持「相对根路径」形态；
             - Android 走 `?id=..&file=`，/api/online/image 拼接失败后回退同一解析器。
           若只返回作品内相对路径（`产出素材/P1.png`），103 套作品会共用同一个
           图片标识 ⇒ iOS 端磁盘/内存缓存键与文件名索引双重串图，故必须用根相对路径。
        """
        root_real = os.path.realpath(self.root)
        top = [f for f in files if os.path.splitext(f.lower())[1] in IMAGE_EXTENSIONS]
        if top:
            # 【2026-09-24 修「iPhone 全库串图」】布局 A 同样禁止返回裸文件名：
            # 393 套作品共用 P1_封面.png / P1.png 这类同名标识，iOS 走
            # /api/online/image?path=<裸文件名> 会命中 image_name_index 的「同名首命中」，
            # 叠加客户端缓存键=路径字符串 ⇒ 全库作品在 iPhone 上显示同一套图
            # （实测复现：path=P1_封面.png 返回的是「评371-浙江省旅游全攻略」的封面，
            #  而非请求作品自己的封面）。与 ② 同口径：统一返回成品库根相对路径，全局唯一。
            return [
                os.path.relpath(os.path.join(dir_path, f), root_real).replace(os.sep, "/")
                for f in top
            ]
        if self.library_profile == "generic":
            return []
        for sub in IMAGE_SUBDIR_FALLBACKS:
            sub_dir = os.path.join(dir_path, sub)
            if not os.path.isdir(sub_dir):
                continue
            try:
                sub_files = os.listdir(sub_dir)
            except Exception:
                continue
            hits = []
            for f in sub_files:
                if os.path.splitext(f.lower())[1] not in IMAGE_EXTENSIONS:
                    continue
                rel = os.path.relpath(os.path.join(sub_dir, f), root_real)
                hits.append(rel.replace(os.sep, "/"))
            if hits:
                return hits
        return []

    def _collect_live_photo_info(
        self,
        dir_path: str,
        files: List[str],
        images: List[str],
        video_file: str,
    ) -> Tuple[Dict[str, str], Dict[str, Dict[str, str]]]:
        """识别作品内每张图片的跨端实况源（同名 .mov/.mp4 伴生文件或已封包 Motion Photo）。"""
        live_photos: Dict[str, str] = {}
        live_sources: Dict[str, Dict[str, str]] = {}
        if not images:
            return live_photos, live_sources

        root_real = os.path.realpath(self.root)
        dir_real = os.path.realpath(dir_path)
        dir_cache: Dict[str, Dict[str, Dict[str, str]]] = {}

        def _scan_dir_videos(target_dir: str) -> Dict[str, Dict[str, str]]:
            cached = dir_cache.get(target_dir)
            if cached is not None:
                return cached
            mapping: Dict[str, Dict[str, str]] = {}
            try:
                entries = files if os.path.realpath(target_dir) == dir_real else os.listdir(target_dir)
            except OSError:
                entries = []
            same_work_root = os.path.realpath(target_dir) == dir_real
            for name in entries:
                lower = name.lower()
                if lower.endswith(".mov"):
                    ext_key = "mov"
                elif lower.endswith(".mp4"):
                    if same_work_root and video_file and name == video_file:
                        continue
                    ext_key = "mp4"
                else:
                    continue
                full_p = os.path.join(target_dir, name)
                if os.path.islink(full_p) or not os.path.isfile(full_p):
                    continue
                stem = os.path.splitext(name)[0].lower()
                mapping.setdefault(stem, {})[ext_key] = full_p
            dir_cache[target_dir] = mapping
            return mapping

        for img_rel in images:
            cand_abs = os.path.join(root_real, img_rel.replace("/", os.sep))
            if not os.path.isfile(cand_abs):
                cand_abs = os.path.join(dir_path, os.path.basename(img_rel))
            if not os.path.isfile(cand_abs) or os.path.islink(cand_abs):
                continue
            cand_real = os.path.realpath(cand_abs)
            if not (cand_real == dir_real or cand_real.startswith(dir_real + os.sep)):
                continue

            img_dir = os.path.dirname(cand_real)
            stem = os.path.splitext(os.path.basename(cand_real))[0].lower()
            companions = _scan_dir_videos(img_dir).get(stem)
            if companions:
                mov_p = companions.get("mov", "")
                mp4_p = companions.get("mp4", "")
                companion_path = mov_p or mp4_p
                if companion_path:
                    live_photos[img_rel] = os.path.basename(companion_path)
                    live_sources[img_rel] = {"mov": mov_p, "mp4": mp4_p}
                    continue

            if (
                cand_real.lower().endswith((".jpg", ".jpeg"))
                and motion_photo is not None
                and motion_photo.is_motion_photo_jpeg(cand_real)
            ):
                live_photos[img_rel] = "__embedded__"
                live_sources[img_rel] = {"embedded": cand_real}

        return live_photos, live_sources

    def _inspect_work_dir(self, dir_path: str, folder_name: str, stage_name: str, default_count: int, default_category: str = "") -> Optional[Dict[str, Any]]:
        _scan_yield_if_needed()   # DSH-189：让出 GIL，保证扫描期间 HTTP 仍能秒回
        # Junction / 软链接检测与解析
        is_symlink = False
        source_path = dir_path
        if is_junction_or_symlink(dir_path):
            if self.library_profile == "generic":
                return None
            real_src = resolve_junction_source(dir_path)
            if not real_src or not os.path.exists(real_src):
                # 死链软链接，跳过展示（后续自愈例程会自动清理）
                return None
            is_symlink = True
            source_path = real_src

        try:
            files = os.listdir(dir_path)
        except Exception:
            return None

        generic = self.library_profile == "generic"
        allow_compare = (not generic) or self.enable_source_compare
        if generic:
            files = [name for name in files if os.path.isfile(os.path.join(dir_path, name))
                     and not is_junction_or_symlink(os.path.join(dir_path, name))]
        images = self._collect_images(dir_path, files)
        if not images and not generic:
            return None

        # 提前载入 manifest.json，用于精准对齐 pageMap 声明顺序与智能排序
        manifest_file = os.path.join(dir_path, "manifest.json")
        manifest_data: Dict[str, Any] = {}
        if "manifest.json" in files or (not generic and os.path.exists(manifest_file)):
            try:
                with open(manifest_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                    loaded_manifest = json.load(fp)
                if isinstance(loaded_manifest, dict):
                    manifest_data = loaded_manifest
            except Exception:
                pass

        # 来源迁移后的旁车文件是非破坏性的溯源补充：不改写原 manifest，
        # 但让手机端读取到统一的原素材地址和逐页对照。metadata.json 作为旧包兜底。
        provenance_data: Dict[str, Any] = {}
        work_metadata: Dict[str, Any] = {}
        finished_package_work_id = ""
        for aux_name in ("source-provenance.json", "metadata.json"):
            aux_file = os.path.join(dir_path, aux_name)
            if aux_name not in files and (generic or not os.path.exists(aux_file)):
                continue
            try:
                with open(aux_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                    aux = json.load(fp)
                if not isinstance(aux, dict):
                    continue
                if aux_name == "source-provenance.json":
                    provenance_data = aux
                elif aux_name == "metadata.json":
                    work_metadata = aux
                    if generic and not manifest_data.get("pages") and isinstance(aux.get("pages"), list):
                        manifest_data["pages"] = aux["pages"]
                if aux_name == "metadata.json" and aux.get("metadataContract", {}).get("name") == "jianghu-finished-product":
                    canonical = aux.get("canonical", {})
                    finished_package_work_id = str(canonical.get("identity", {}).get("workId") or "")
                    source_refs = canonical.get("source", {}).get("refs", []) if allow_compare else []
                    material_root = Path(self.root).resolve().parent / "01-原料库"
                    if isinstance(source_refs, list) and not manifest_data.get("sourceMaterialPath"):
                        for ref in source_refs:
                            if not isinstance(ref, str) or not os.path.isabs(ref):
                                continue
                            candidate = Path(ref).resolve()
                            if candidate.is_relative_to(material_root.resolve()) and candidate.is_dir():
                                manifest_data["sourceMaterialPath"] = str(candidate)
                                break
                    if (allow_compare and re.fullmatch(r"[A-Za-z0-9_-]+", finished_package_work_id)
                            and not manifest_data.get("pageMap")):
                        canonical_evidence = Path(self.root).resolve().parent / "04-在制品/生产证据/Codex-API"
                        evidence_file = (canonical_evidence / finished_package_work_id / "manifest.json").resolve()
                        source_dir = manifest_data.get("sourceMaterialPath")
                        if source_dir and evidence_file.is_relative_to(canonical_evidence.resolve()) and evidence_file.is_file():
                            evidence = json.loads(evidence_file.read_text(encoding="utf-8-sig"))
                            if evidence.get("workId") == finished_package_work_id:
                                page_map = []
                                for page in evidence.get("sourcePageMap", []):
                                    inputs = page.get("sourceInputs") or []
                                    source_ref = page.get("sourcePath") or (inputs[0].get("path") if inputs else "")
                                    if not source_ref or not Path(source_ref).resolve().is_relative_to(Path(source_dir).resolve()):
                                        continue
                                    number = str(page.get("page", "")).lstrip("Pp")
                                    if number.isdigit():
                                        page_map.append({"page": f"P{int(number)}", "sourcePath": source_ref})
                                if page_map:
                                    manifest_data["pageMap"] = page_map
                # 仅补来源相关字段；原 manifest 的其他字段保持原样。
                if allow_compare and aux_name == "metadata.json":
                    v2_src_mat, v2_pm = _extract_v2_metadata_compare_fields(aux)
                    if v2_src_mat and not manifest_data.get("sourceMaterialPath"):
                        manifest_data["sourceMaterialPath"] = v2_src_mat
                    if v2_pm and not manifest_data.get("pageMap"):
                        manifest_data["pageMap"] = v2_pm
                for key in (
                    "sourcePath", "sourceMaterialPath", "sourceMaterialPaths",
                    "rawMaterialPath", "sourceCurrentPath", "sourceOriginalPath",
                    "pageMap", "sourcePageMap", "pagePlan", "similarityAudit"
                ):
                    value = aux.get(key)
                    if value and not manifest_data.get(key):
                        manifest_data[key] = value
                if not manifest_data.get("pageMap"):
                    nested = aux.get("sourceProvenance")
                    if isinstance(nested, dict) and nested.get("pageMap"):
                        manifest_data["pageMap"] = nested.get("pageMap")
            except Exception:
                continue

        images = sort_work_images(images, manifest_data)
        video_file = str(manifest_data.get("videoFilename") or "")
        if (
            manifest_data.get("workType") != "video"
            or not video_file.lower().endswith(".mp4")
            or os.path.basename(video_file) != video_file or any(char in video_file for char in ("/", "\\", ":", "\0"))
            or not os.path.isfile(os.path.join(dir_path, video_file))
            or os.path.islink(os.path.join(dir_path, video_file))
        ):
            video_file = ""

        cache_key = (dir_path, stage_name, default_category)
        cached_entry = self._inspect_cache.get(cache_key)

        def _f_stamp(p: str) -> Tuple[int, int]:
            try:
                st = os.stat(p)
                return (st.st_mtime_ns, st.st_size)
            except OSError:
                return (0, 0)

        file_stamps = {name: _f_stamp(os.path.join(dir_path, name)) for name in files} if generic else {}
        content_version = (hashlib.sha256(json.dumps(file_stamps, sort_keys=True).encode()).hexdigest()
                           if generic else None)
        txt_candidates = [f for f in files if f.lower().endswith(".txt")]
        live_video_candidates = [f for f in files if f.lower().endswith((".mov", ".mp4"))]
        live_video_stamps = tuple((f, _f_stamp(os.path.join(dir_path, f))) for f in sorted(live_video_candidates))

        # ⚡ 极速缓存短路径 (Fast Path)：
        # 若已有检查缓存，且作品目录 mtime、manifest.json、作品标签.json 均未变动：
        if cached_entry is not None:
            cached_dir_stamp, cached_work, cached_slot_diag = cached_entry
            dir_st_mtime = _f_stamp(dir_path)[0]
            if (
                default_count == cached_dir_stamp[0]
                and dir_st_mtime == cached_dir_stamp[1]
                and _f_stamp(os.path.join(dir_path, "manifest.json")) == cached_dir_stamp[5]
                and _f_stamp(os.path.join(dir_path, "作品标签.json")) == cached_dir_stamp[4]
                and len(cached_dir_stamp) > 9
                and live_video_stamps == cached_dir_stamp[8]
                and video_file == cached_dir_stamp[9]
                and (not generic or content_version == cached_work.get("contentVersion"))
                and cached_dir_stamp[7] == tuple(
                    (name, _f_stamp(os.path.join(dir_path, name)))
                    for name in ("source-provenance.json", "metadata.json")
                )
            ):
                txt_stamps = tuple((f, _f_stamp(os.path.join(dir_path, f))) for f in txt_candidates)
                if txt_stamps == cached_dir_stamp[3] and tuple(images) == cached_dir_stamp[2]:
                    # 若已有关联素材或无外部素材依赖，直接命中缓存，避免遍历外部上万个源素材文件
                    if cached_work.get("hasSourceCompare") or not cached_dir_stamp[6]:
                        if cached_slot_diag.get("droppedCount"):
                            _slot_guard_stat("worksAffected")
                            _slot_guard_stat("slotsDropped", cached_slot_diag["droppedCount"])
                        return dict(cached_work)

        if not allow_compare:
            for key in ("sourcePath", "sourceMaterialPath", "sourceMaterialPaths", "rawMaterialPath",
                        "sourceCurrentPath", "sourceOriginalPath", "sourceImage", "sourceImages", "sourcePageMap"):
                manifest_data.pop(key, None)
                provenance_data.pop(key, None)

        # 原素材通常位于作品目录外。只用作品目录/manifest 的时间戳做缓存键，
        # 会把“扫描时原图尚未到位”的空 sourceImages 长期缓存，即使素材后来已存在。
        source_root = str(
            manifest_data.get("sourceMaterialPath")
            or manifest_data.get("rawMaterialPath")
            or ""
        ).strip()
        page_map = manifest_data.get("pageMap") if allow_compare else []
        source_paths = set()
        if source_root:
            # 目录本身的时间戳能发现素材文件新增/移除。
            source_paths.add(source_root)
        if isinstance(page_map, list) and page_map:
            for item in page_map:
                if not isinstance(item, dict):
                    continue
                source_path = str(item.get("sourcePath") or "").strip()
                if source_path:
                    source_paths.add(source_path)
                source_image = str(item.get("sourceImage") or "").strip()
                if source_root and source_image:
                    # 同时追踪 fallback 路径：sourcePath 不可用时解析器会尝试它。
                    source_paths.add(os.path.join(source_root, source_image))
        elif source_root and os.path.isdir(source_root):
            # 旧 manifest 没有逐页 pageMap 时，解析器按目录内排序后的图片列表配对。
            try:
                for name in os.listdir(source_root):
                    if os.path.splitext(name)[1].lower() in IMAGE_EXTENSIONS:
                        source_paths.add(os.path.join(source_root, name))
            except OSError:
                pass
        source_compare_stamp = tuple(
            (path, _f_stamp(path)) for path in sorted(source_paths)
        )

        txt_candidates = [f for f in files if f.lower().endswith(".txt")]
        live_photos, live_sources = self._collect_live_photo_info(dir_path, files, images, video_file)
        cache_key = (dir_path, stage_name, default_category)
        dir_stamp = (
            default_count,
            _f_stamp(dir_path)[0],
            tuple(images),
            tuple((f, _f_stamp(os.path.join(dir_path, f))) for f in txt_candidates),
            _f_stamp(os.path.join(dir_path, "作品标签.json")),
            _f_stamp(os.path.join(dir_path, "manifest.json")),
            source_compare_stamp,
            tuple(
                (name, _f_stamp(os.path.join(dir_path, name)))
                for name in ("source-provenance.json", "metadata.json")
            ),
            live_video_stamps,
            video_file,
            content_version,
        )
        cached_entry = self._inspect_cache.get(cache_key)
        if cached_entry is not None and cached_entry[0] == dir_stamp:
            _, cached_work, cached_slot_diag = cached_entry
            if cached_slot_diag.get("droppedCount"):
                _slot_guard_stat("worksAffected")
                _slot_guard_stat("slotsDropped", cached_slot_diag["droppedCount"])
            return dict(cached_work)

        # 读取下发文案：
        # 1. 唯一真源【优先 = 文案.txt】（2026-09-22 用户口径）：只要存在「文案.txt」，绝对以其为准；
        #    严禁被 Codex 早期遗留的三平台文案等历史副本覆盖。
        # 2. 智能候选兜底识别（2026-10-29 升级）：
        #    若作品目录中【没有 文案.txt】（例如用户在 A手动制作 等目录手戳建立的「新建 文本文档.txt」、或自定义文案），
        #    按优先级智能候选兜底（新建 文本文档 > 包含文案的txt > 其他有效txt），
        #    避免手动制作的有效作品被误判为「文案缺失（空壳作品，不可分发）」。
        minimum_copy_length = 1 if generic else MIN_COPY_DISTRIBUTABLE
        copy_text = ""
        copy_search_blob = ""   # 搜索专用：即使判定为缺失也保留原文，避免空壳/薄文案失去关键词可检索性
        AUTHORITATIVE_COPY = "文案.txt"
        LEGACY_COPY_BLACKLIST = {
            "三平台文案.txt", "三平台文案_候选.txt", "11版本文案_候选.txt", "逐页迁移计划.txt"
        }

        def _candidate_rank(fn: str) -> int:
            if fn == AUTHORITATIVE_COPY:
                return 0
            if fn in LEGACY_COPY_BLACKLIST or fn.startswith((".", "_")):
                return 999
            if fn.startswith("新建") and "文本文档" in fn:
                return 1
            if "文案" in fn:
                return 2
            lower = fn.lower()
            if any(k in lower for k in ("copy", "draft", "caption", "text", "content")):
                return 3
            if any(k in lower for k in ("prompt", "syslog", "log", "qa", "test", "page_map", "plan")):
                return 999
            return 4

        has_authoritative = any(f == AUTHORITATIVE_COPY for f in txt_candidates)
        if has_authoritative:
            sorted_candidates = [f for f in txt_candidates if f == AUTHORITATIVE_COPY]
        else:
            sorted_candidates = sorted(
                [f for f in txt_candidates if _candidate_rank(f) < 999],
                key=lambda x: (_candidate_rank(x), -_f_stamp(os.path.join(dir_path, x))[1])
            )

        for f in txt_candidates:
            try:
                with open(os.path.join(dir_path, f), "r", encoding="utf-8", errors="ignore") as fp:
                    raw_c = fp.read().strip()
                if not copy_search_blob and raw_c:
                    copy_search_blob = copy_search_text(raw_c)
            except Exception:
                pass

        for f in sorted_candidates:
            try:
                with open(os.path.join(dir_path, f), "r", encoding="utf-8", errors="ignore") as fp:
                    raw_c = fp.read().strip()
                if copy_is_real(raw_c, minimum_copy_length):
                    copy_text = raw_c
                    break
            except Exception:
                pass

        # 若依然为空，尝试从 manifest.json 读取 rawMaterialPath 的文案
        if manifest_data and not generic:
            try:
                if not copy_text and copy_is_real(manifest_data.get("copy_content", "")):
                    copy_text = manifest_data.get("copy_content", "").strip()
                if not copy_text and manifest_data.get("rawMaterialPath"):
                    raw_p = manifest_data["rawMaterialPath"]
                    if os.path.exists(raw_p):
                        for rf in os.listdir(raw_p):
                            if rf.lower().endswith(".txt"):
                                try:
                                    with open(os.path.join(raw_p, rf), "r", encoding="utf-8", errors="ignore") as rfp:
                                        rc = rfp.read().strip()
                                    if not copy_search_blob:
                                        copy_search_blob = copy_search_text(rc)
                                    if copy_is_real(rc):
                                        copy_text = rc
                                        break
                                except Exception:
                                    pass
            except Exception:
                pass

        # 【文案缺失显式化】不再伪造通用文案：全无文案时保持 copy_text 为空，
        # 并以 copyMissing=true 通知手机端置灰文案按钮，杜绝空壳作品冒充有文案混进分发。
        copy_missing = not copy_text

        # 【平台槽位守卫】下发前剔除占位骨架/过薄槽位。
        # 只作用于下发载荷，不动磁盘原始文件；搜索仍用未净化的 copy_search_blob，
        # 保证「被剔除」的作品照样能被关键词搜到（可检索性不因守卫而丢失）。
        copy_raw = copy_text
        if generic:
            slot_diag = {"droppedCount": 0, "dropped": [], "keptCount": 0}
        else:
            copy_text, slot_diag = sanitize_platform_copy(copy_raw)
        if slot_diag["droppedCount"]:
            _slot_guard_stat("worksAffected")
            _slot_guard_stat("slotsDropped", slot_diag["droppedCount"])
            print(f"[SlotGuard] 剔除 {slot_diag['droppedCount']} 个占位/过薄槽位："
                  f"{[d['marker'] for d in slot_diag['dropped']]} <- {folder_name[:52]}")
        # 净化后若已无真实槽位，视为「骨架作品」：按缺失下发，手机端自动置灰标红
        if copy_raw and not copy_text.strip():
            copy_missing = True
        elif copy_raw and not copy_is_real(copy_text, minimum_copy_length):
            copy_missing = True

        # 读取作品标签.json 与 manifest.json（双源合并兜底，直接复用已加载的 manifest_data）
        tag_file = os.path.join(dir_path, "作品标签.json")
        tag_data = {}
        if (generic and "作品标签.json" in files) or (not generic and os.path.exists(tag_file)):
            try:
                with open(tag_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                    tag_data = json.load(fp)
            except Exception:
                pass

        manifest_dist = manifest_data.get("distribution") if isinstance(manifest_data, dict) else None
        if not isinstance(manifest_dist, dict):
            manifest_dist = {}

        distribution = tag_data.get("distribution") if isinstance(tag_data, dict) else None
        if not isinstance(distribution, dict):
            distribution = {}

        if not distribution and manifest_dist:
            distribution = dict(manifest_dist)
        elif distribution and manifest_dist:
            # 若作品标签已显式重置为 useCount == 0，则以作品标签为准，绝不把 manifest 旧残留合并回来
            if distribution.get("useCount") == 0 and not distribution.get("dispatchedTo") and not distribution.get("dispatchedVersions"):
                pass
            else:
                # 并集合并 dispatchedVersions 和 dispatchedTo，确保双源互补零遗漏
                d_vers = list(dict.fromkeys((distribution.get("dispatchedVersions") or []) + (manifest_dist.get("dispatchedVersions") or [])))
                d_to = list(dict.fromkeys((distribution.get("dispatchedTo") or []) + (manifest_dist.get("dispatchedTo") or [])))
                distribution["dispatchedVersions"] = d_vers
                distribution["dispatchedTo"] = d_to
                if not distribution.get("useCount") and manifest_dist.get("useCount"):
                    distribution["useCount"] = manifest_dist["useCount"]

        # 发送次数判定：优先从作品标签读取，其次以目录默认阶数为基准
        use_count = distribution.get("useCount")
        if use_count is None:
            dispatched = distribution.get("dispatchedTo", [])
            use_count = len(dispatched) if dispatched else default_count
        use_count_int = int(use_count or 0)

        if default_category:
            destination = default_category
        else:
            destination = detect_destination(folder_name, dir_path)

        # 优雅标题清洗：优先读取 manifest 中显式声明的 displayTitle，若无则剥离时间戳与机器流水线前缀
        clean_title = str(manifest_data.get("displayTitle") or manifest_data.get("title") or "").strip()
        if not clean_title or clean_title == folder_name:
            clean_title = folder_name
            clean_title = re.sub(r'^\d{8}[_\-]\d{6}[_\-]?', '', clean_title)
            clean_title = re.sub(r'^\d{8}[_\-]?', '', clean_title)
            clean_title = re.sub(r'^(网页CDP|CodexAPI|Codex|CDP|GPT\s*[a-zA-Z0-9]*)[_\-\s]?', '', clean_title, flags=re.I)
            clean_title = re.sub(r'^[（\(\[【_\-\s]+', '', clean_title)
            if clean_title.count('(') < clean_title.count(')') or clean_title.count('（') < clean_title.count('）'):
                clean_title = re.sub(r'[\)\]】_\-\s]+$', '', clean_title)
            else:
                clean_title = re.sub(r'[_\-\s]+$', '', clean_title)
            clean_title = re.sub(r'[\(（]?_{0,3}COPY_FORMAT_\d+_{0,3}[\)）]?', '', clean_title)
            clean_title = re.sub(r'<{1,3}COPY_FORMAT:\d+>{1,3}', '', clean_title)
            clean_title = clean_title.replace("[转]", "").strip()

        # 智能提取手戳目录的主题标题（若文件夹名为 1、新建文件夹 等纯序号/默认名，从文案提取第一行核心标题）
        is_generic_name = bool(
            re.match(r'^(新建文件夹(\s*\(\d+\))?|\d+|work\d*|temp\d*)$', clean_title, re.IGNORECASE)
        )
        if is_generic_name and copy_text:
            m_vtitle = re.search(r'<<<VERSION_START:[^>]+>>>\s*(.+)', copy_text)
            candidate_title = ""
            if m_vtitle:
                candidate_title = m_vtitle.group(1).strip()
            else:
                for line in copy_text.splitlines():
                    ls = line.strip()
                    if ls and not ls.startswith("<") and not ls.startswith("#"):
                        candidate_title = ls
                        break
            if candidate_title:
                clean_title = f"{candidate_title} ({folder_name})" if not folder_name.startswith("新建") else candidate_title

        if not clean_title:
            clean_title = folder_name

        # 针对软链接镜像，生成独立 workId 避免与主货架本体在前端排重时冲突
        work_id = f"{folder_name}__link_{default_category}" if is_symlink and default_category else folder_name

        # 解析原素材对比映射与相似度审计指标（供手机端与电脑端「对比视图」同框展示）
        if generic:
            relative = os.path.relpath(dir_path, self.root).replace(os.sep, "/")
            work_id = "w_" + hashlib.sha256(relative.encode("utf-8")).hexdigest()[:32]
        if allow_compare:
            src_imgs, src_names, src_lookup, max_sim, sim_tag = self._resolve_source_compare_info(
                dir_path, images, manifest_data
            )
        else:
            src_imgs, src_names, src_lookup, max_sim, sim_tag = [], [], {}, 0.0, ""

        created_at_ms = int(round(_extract_work_timestamp(folder_name, dir_path, manifest_data)))

        # 【2026-11-11 P1-2】maxUses 配置化与放宽：
        # 优先从 manifest / 作品标签读取，未指定时默认设为 10（避免失败重试即超限阻断）
        max_uses_val = manifest_data.get("maxUses") or distribution.get("maxUses") or 10
        try:
            max_uses_int = int(max_uses_val)
        except Exception:
            max_uses_int = 10

        work_result = {
            "id": work_id,
            **({"workId": finished_package_work_id} if finished_package_work_id else {}),
            "title": clean_title,
            "rawTitle": folder_name,
            "destination": destination,
            "stage": stage_name,
            "path": dir_path,
            "is_symlink": is_symlink,
            "source_path": source_path,
            "shelf": default_category or os.path.basename(os.path.dirname(dir_path)),
            "useCount": use_count_int,
            "maxUses": max_uses_int,
            "used": bool(use_count_int > 0),
            "remainingUses": max(0, max_uses_int - use_count_int),
            "statusLabel": "已使用" if use_count_int > 0 else "",
            "dispatchedTo": (distribution.get("dispatchedTo") or []) if use_count_int > 0 else [],
            "firstSharedAtMs": int(distribution.get("firstSharedAtMs") or 0) if use_count_int > 0 else 0,
            # 2026-10-27 定标：最近一次被使用时间（手机端置顶排序依据）；未用过则为 0
            "lastUsedAtMs": int(distribution.get("lastUsedAtMs") or 0) if use_count_int > 0 else 0,
            # 【2026-10-25】倒计时机制取消：恒 0 ⇒ 手机端不会再因「到期」隐藏任何作品
            "expireAtMs": 0,
            "originDevice": str(distribution.get("originDevice") or "") if use_count_int > 0 else "",
            "dispatchedVersions": (distribution.get("dispatchedVersions") or []) if use_count_int > 0 else [],
            "imageCount": len(images),
            "images": images,
            "livePhotos": live_photos,
            "hasLivePhotos": bool(live_photos),
            "liveCount": len(live_photos),
            "_liveSources": live_sources,
            "sourceImages": src_imgs,
            "sourceNames": src_names,
            "hasSourceCompare": any(bool(x) for x in src_imgs),
            "sourceMaterialPath": str(
                provenance_data.get("sourceMaterialPath")
                or manifest_data.get("sourceMaterialPath")
                or manifest_data.get("sourcePath")
                or ""
            ).strip(),
            "sourceMaterialPaths": provenance_data.get("sourceMaterialPaths") or manifest_data.get("sourceMaterialPaths") or [],
            "sourceMaterialStatus": str(
                provenance_data.get("sourceMaterialStatus")
                or provenance_data.get("comparison", {}).get("status")
                or manifest_data.get("sourceMaterialStatus")
                or "UNRESOLVED"
            ).strip(),
            "sourceMaterialName": os.path.basename(str(
                provenance_data.get("sourceMaterialPath")
                or manifest_data.get("sourceMaterialPath")
                or manifest_data.get("sourcePath")
                or ""
            ).rstrip("\\/")),
            "provenanceFile": os.path.join(dir_path, "source-provenance.json") if os.path.isfile(os.path.join(dir_path, "source-provenance.json")) else "",
            "maxSimilarity": max_sim,
            "similarityTag": sim_tag,
            "_sourceLookup": src_lookup,
            "copyText": copy_text,
            # 【未填模板守卫】判定口径 = 剔除占位脚手架后的正文，未填模板不再算"有文案"
            "hasCopyText": copy_is_real(copy_text, minimum_copy_length),
            "copyMissing": bool(copy_missing),
            "videoFilename": video_file,
            # 【平台槽位守卫】诊断：哪些槽位被判为占位/过薄并被剔除
            "slotGuard": {
                "droppedCount": slot_diag["droppedCount"],
                "droppedMarkers": [d["marker"] for d in slot_diag["dropped"]],
                "keptCount": slot_diag["keptCount"],
                "rawSubstance": copy_substance_len(copy_raw),
                "servedSubstance": copy_substance_len(copy_text),
                "effectiveSubstance": copy_effective_len(copy_text),
                "placeholderOnly": is_placeholder_copy(copy_raw),
            },
            "searchBlob": copy_search_blob,
            "createdAtMs": created_at_ms,
            "updatedAt": created_at_ms,
            # DSH-109：作品目录总字节数（含子目录，用于 size_desc/size_asc 排序）
            "sizeBytes": sum(size for _, size in file_stamps.values()) if generic else _dir_size_bytes(dir_path),
            **({"contentVersion": content_version} if generic else {}),
            # 标签与时令元数据 (季节 season / 流量类型 flowType / 完整标签 tags / 生产溯源与精品标杆)
            "workLabels": (_wl := project_work_labels(work_metadata, manifest_data, tag_data, provenance_data)),
            "season": _normalize_season_label(manifest_data.get("season")) or _normalize_season_label(_wl.get("seasons")) or ("" if generic else ("秋季" if any(k in folder_name for k in ["秋", "中秋", "国庆"]) else ("夏季" if any(k in folder_name for k in ["夏", "避暑", "溯溪"]) else ("冬季" if any(k in folder_name for k in ["冬", "年会", "滑雪", "温泉"]) else "四季通用")))),
            "flowType": manifest_data.get("flowType") or (_wl.get("flowType")[0] if _wl.get("flowType") else "") or ("" if generic else ("泛流量游戏攻略" if any(k in folder_name for k in ["游戏", "桌游", "破冰", "冷场"]) else "精准流量团建")),
            "tags": manifest_data.get("tags") or [],
            "pipeline": manifest_data.get("pipeline") or ("" if generic else ("CDP双浏览器产线" if "CDP" in folder_name else ("Codex-API产线" if "Codex" in folder_name else "GPT扩展+本地脚本产线"))),
            "pipelineBadge": "" if generic else _format_pipeline_badge(folder_name, manifest_data),
            "formattedDate": _format_work_date(created_at_ms),
            "imageCountText": f"{len(images)}图({len(live_photos)}实况)" if live_photos else f"{len(images)}图",
            "workflowVersion": manifest_data.get("workflowVersion") or manifest_data.get("packagerVersion") or ("gpt-ext-v2.0" if manifest_data.get("recordType") == "gpt_work_package" else "v2.0"),
            "productionMode": manifest_data.get("productionMode") or manifest_data.get("apiSubMode") or ("reuse-conversation" if manifest_data.get("conversationUrl") else "1_shuffle"),
            "productionModeName": manifest_data.get("productionModeName") or ("会话母版复刻模式" if manifest_data.get("conversationUrl") else "原图复刻打乱模式"),
            "templateId": manifest_data.get("templateId") or manifest_data.get("template") or ("会话锁定母版" if manifest_data.get("conversationUrl") else "原图自身构图"),
            "producedAt": manifest_data.get("producedAt") or manifest_data.get("completedAt") or manifest_data.get("created_at") or manifest_data.get("createdAt") or str(manifest_data.get("completedAtUtc") or ""),
            "accountName": manifest_data.get("accountName") or manifest_data.get("account") or "",
            "conversationUrl": manifest_data.get("conversationUrl") or "",
            "isStarred": bool(manifest_data.get("isStarred") or ("⭐精品标杆" in (manifest_data.get("tags") or []))),
            "starRemark": str(manifest_data.get("starRemark") or ""),
        }
        self._inspect_cache[cache_key] = (dir_stamp, work_result, slot_diag)
        return dict(work_result)


_SEASON_ALIASES = {
    "spring": "春季",
    "春": "春季",
    "春季": "春季",
    "summer": "夏季",
    "夏": "夏季",
    "夏季": "夏季",
    "autumn": "秋季",
    "fall": "秋季",
    "秋": "秋季",
    "秋季": "秋季",
    "winter": "冬季",
    "冬": "冬季",
    "冬季": "冬季",
    "all": "四季通用",
    "all_season": "四季通用",
    "all-season": "四季通用",
    "allseason": "四季通用",
    "general": "四季通用",
    "四季": "四季通用",
    "四季通用": "四季通用",
}


def _normalize_season_label(raw: Any) -> str:
    """Normalize English/variant season tags into canonical Chinese labels."""
    if isinstance(raw, list):
        for item in raw:
            norm = _normalize_season_label(item)
            if norm:
                return norm
        return ""
    if not isinstance(raw, str):
        return ""
    text = raw.strip()
    if not text:
        return ""
    if text in _SEASON_ALIASES:
        return _SEASON_ALIASES[text]
    low = text.lower()
    if low in _SEASON_ALIASES:
        return _SEASON_ALIASES[low]
    if "," in text:
        first = text.split(",", 1)[0].strip()
        return _SEASON_ALIASES.get(first.lower(), first)
    return text


# V1 compact album: a read-only projection of recorded production/classification metadata.
def project_work_labels(*documents: Any) -> Dict[str, Any]:
    def obj(value: Any) -> Dict[str, Any]:
        return value if isinstance(value, dict) else {}

    def values(value: Any) -> List[str]:
        items = value if isinstance(value, list) else [value]
        return list(dict.fromkeys(
            item.strip() for item in items if isinstance(item, str)
            and 0 < len(item.strip()) <= 80
            and not re.search(r"[:][/][/]|[\r\n=]|(?:sk-|Bearer\s)", item, re.I)
        ))

    output: Dict[str, Any] = {}
    for raw in documents:
        doc = obj(raw)
        canonical = obj(doc.get("canonical"))
        production = obj(canonical.get("production"))
        classification = obj(canonical.get("classification"))
        candidates = {
            "generationEngine": (production.get("engineId"), production.get("generationEngine"),
                                 doc.get("generationEngine")),
            "productionChannel": (production.get("channelId"), production.get("productionChannel"),
                                  doc.get("productionChannel")),
            "seasons": (classification.get("seasons"), classification.get("season"),
                        doc.get("seasons"), doc.get("season")),
            "applicableMonths": (classification.get("applicableMonths"), doc.get("applicableMonths")),
            "flowType": (classification.get("flowType"), doc.get("flowType")),
            "contentType": (classification.get("contentType"), doc.get("contentType")),
            "producedAt": (production.get("generatedAt"), production.get("producedAt"),
                           doc.get("producedAt"), doc.get("completedAt"), doc.get("completedAtUtc")),
        }
        for dimension, alternatives in candidates.items():
            if dimension in output:
                continue
            for value in alternatives:
                if dimension == "applicableMonths":
                    items = value if isinstance(value, list) else [value]
                    months = set()
                    for item in items:
                        raw_month = str(item).removesuffix("月")
                        if re.fullmatch(r"0?[1-9]|1[0-2]", raw_month):
                            months.add(int(raw_month))
                    if months:
                        output[dimension] = sorted(months)
                        break
                    continue
                labels = values(value)
                if not labels:
                    continue
                aliases = {
                    "generationEngine": {"magpie-http": "Magpie", "trueapi-image-direct": "True API",
                                         "codex-native-imagegen": "Codex 原生"},
                    "productionChannel": {"Codex native": "Codex"},
                    "seasons": _SEASON_ALIASES,
                    "flowType": {"精准流量团建": "精准流量", "泛流量游戏攻略": "泛流量"},
                }.get(dimension, {})
                if dimension == "producedAt":
                    date = next((label for label in labels if re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[T ])", label)), None)
                    if not date:
                        continue
                    output[dimension] = date
                elif dimension == "seasons":
                    output[dimension] = list(dict.fromkeys(_normalize_season_label(label) or label for label in labels))
                else:
                    output[dimension] = list(dict.fromkeys(aliases.get(label, label) for label in labels))
                break
    return output


# DSH-109：在线相册列表排序键（服务端 /api/online/works?sort=）
# - default（向后兼容）：保持 DSH-104 行为，useCount desc 已用置顶，其余保持扫描顺序
# - time_asc / time_desc：活跃已使用作品优先置顶，其余作品按创建时间升序/降序
# - name_asc / name_desc：按 title 字典序升降
# - size_desc / size_asc：按作品目录总字节数升降
SORT_KEYS = ("default", "time_asc", "time_desc", "name_asc", "name_desc", "size_desc", "size_asc")


class ReverseStr:
    """让字符串按字典序反序参与比较的轻量包装类（DSH-109 用于 name_desc）。"""

    __slots__ = ("value",)

    def __init__(self, value: str):
        self.value = value

    def __lt__(self, other: "ReverseStr") -> bool:
        return self.value > other.value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ReverseStr) and self.value == other.value


def _parse_manifest_timestamp(value: Any, field_name: str = "") -> Optional[float]:
    """Parse ISO dates without dropping an explicit UTC offset.

    Naive production timestamps retain the host-local convention used by legacy
    manifests. The explicitly UTC-named completedAtUtc field defaults to UTC
    when its value omits an offset.
    """
    text = str(value or "").strip()
    if not text:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
    except (TypeError, ValueError):
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        return None
    if parsed.tzinfo is None and field_name == "completedAtUtc":
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    try:
        return parsed.timestamp() * 1000.0
    except (OverflowError, OSError, ValueError):
        return None


def _format_pipeline_badge(folder_name: str, manifest_data: Dict[str, Any]) -> str:
    """标准产线来源展示标签（纯文字）：网页GPT-A、网页GPT-B、Codex-API、网页GPT"""
    f_upper = folder_name.upper()
    acc = str(manifest_data.get("accountName") or manifest_data.get("account") or "")
    pl = str(manifest_data.get("pipeline") or "")

    if "CDP-A" in folder_name or "网页GPT-A" in folder_name or "账号1" in acc or "orlandocardozo706" in folder_name:
        return "网页GPT-A"
    if "CDP-B" in folder_name or "网页GPT-B" in folder_name or "账号2" in acc or "账号3" in acc:
        return "网页GPT-B"
    if "CDP" in folder_name:
        return "网页GPT-A" if "A" in folder_name else "网页GPT-B"
    if "CODEX" in f_upper or "Codex" in pl:
        return "Codex-API"
    if "GPT-A" in folder_name:
        return "网页GPT-A"
    if "GPT-B" in folder_name:
        return "网页GPT-B"
    if "账号1" in acc or "zwmrpg" in acc:
        return "网页GPT-A"
    if "账号2" in acc or "账号3" in acc:
        return "网页GPT-B"
    return "网页GPT"


def _format_work_date(created_at_ms: float) -> str:
    """标准生产日期时间格式（精确到分）：YYYY-MM-DD-HH:mm"""
    if created_at_ms > 0:
        try:
            return datetime.datetime.fromtimestamp(created_at_ms / 1000.0).strftime("%Y-%m-%d-%H:%M")
        except (OverflowError, OSError, ValueError):
            pass
    return "2026-10-20-10:20"


def _extract_work_timestamp(folder_name: str, dir_path: str, manifest_data: Dict[str, Any]) -> float:
    """Get stable production time: folder-local timestamp, manifest time, then folder mtime."""
    if folder_name:
        match = re.search(r"(\d{8})[_-](\d{6}|\d{4})(?!\d)", folder_name)
        if match:
            try:
                parsed = datetime.datetime.strptime(
                    f"{match.group(1)}{match.group(2)}", "%Y%m%d%H%M%S" if len(match.group(2)) == 6 else "%Y%m%d%H%M"
                )
                return parsed.timestamp() * 1000.0
            except (OverflowError, OSError, ValueError):
                pass
        date_match = re.search(r"(\d{8})", folder_name)
        if date_match:
            try:
                parsed = datetime.datetime.strptime(date_match.group(1), "%Y%m%d")
                return parsed.timestamp() * 1000.0
            except (OverflowError, OSError, ValueError):
                pass
    if isinstance(manifest_data, dict):
        for field_name in ("archivedAt", "producedAt", "completedAt", "completedAtUtc", "createdAt", "created_at"):
            timestamp = _parse_manifest_timestamp(manifest_data.get(field_name), field_name)
            if timestamp is not None:
                return timestamp
    try:
        return os.path.getmtime(dir_path) * 1000.0
    except (OSError, TypeError, ValueError):
        return 0.0


def sort_online_work_entries(works: List[Dict[str, Any]], sort_key: str, category: str = "") -> List[Dict[str, Any]]:
    """Keep active used works pinned, then apply the selected ordering."""
    def created_at(work: Dict[str, Any]) -> float:
        try:
            return float(work.get("createdAtMs") or work.get("updatedAt") or 0.0)
        except (TypeError, ValueError):
            return 0.0

    if sort_key in ("time_desc", "time_asc"):
        now_ms = time.time() * 1000.0

        def is_active_used(work: Dict[str, Any]) -> bool:
            # 2026-10-27 定标：只要被使用过就置顶，不再要求「未过期」。
            # 旧条件 `useCount > 0 and expireAtMs > now` 自 DSH-197 起恒为假
            # （服务端 expireAtMs 恒回 0），导致「已使用置顶」这条契约三端全部空转。
            try:
                return int(work.get("useCount", 0) or 0) > 0
            except (TypeError, ValueError):
                return False

        def used_at(work: Dict[str, Any]) -> float:
            # 用「最近一次被使用」的时间排序：最新用过的严格置顶。
            # firstSharedAtMs 只记首次，重复发送不会变，排不到最上面。
            try:
                return float(work.get("lastUsedAtMs") or work.get("firstSharedAtMs")
                             or work.get("updatedAt") or 0.0)
            except (TypeError, ValueError):
                return 0.0

        active_used = [work for work in works if is_active_used(work)]
        remaining = [work for work in works if not is_active_used(work)]
        active_used.sort(key=lambda work: (-used_at(work), str(work.get("id") or "")))
        if sort_key == "time_desc":
            remaining.sort(key=lambda work: (-created_at(work), str(work.get("id") or "")))
        else:
            remaining.sort(key=lambda work: (created_at(work), str(work.get("id") or "")))
        # Keep in-place behavior: the /works handler intentionally ignores the return value.
        works[:] = active_used + remaining
        return works

    # Legacy stage buckets keep their natural membership order for non-time sorts.
    if category in ("待首发", "已发1次", "已发2次"):
        return works
    if sort_key == "default":
        works.sort(key=lambda work: -int(work.get("useCount", 0) or 0))
    elif sort_key == "size_asc":
        works.sort(key=lambda work: (-int(work.get("useCount", 0) or 0), int(work.get("sizeBytes") or 0)))
    elif sort_key == "size_desc":
        works.sort(key=lambda work: (-int(work.get("useCount", 0) or 0), -int(work.get("sizeBytes") or 0)))
    elif sort_key == "name_asc":
        works.sort(key=lambda work: (-int(work.get("useCount", 0) or 0), (work.get("title") or "").lower()))
    elif sort_key == "name_desc":
        works.sort(key=lambda work: (-int(work.get("useCount", 0) or 0), ReverseStr((work.get("title") or "").lower())))
    return works


def _dir_size_bytes(root_path: str) -> int:
    """累加 root_path 下的总字节数（含子目录、单文件）。

    DSH-109：size_desc/size_asc 排序用。一个坏文件不能挂掉整次扫描，
    用 os.scandir + 容错，单文件 stat 失败直接跳过。
    """
    total = 0
    try:
        for entry in os.scandir(root_path):
            try:
                if entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
                elif entry.is_dir(follow_symlinks=False):
                    total += _dir_size_bytes(entry.path)
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError):
        pass
    return total


def _normalize_sync_host(raw: str) -> Optional[str]:
    """把 "192.168.1.50" / "192.168.1.50:45833" 归一化成 "ip:port"；
    非私网地址一律返回 None（DSH-117 SSRF 收敛）。

    背景：/api/online/sync-phone-counts 会让**电脑端**主动向请求里的 host 发 HTTP。
    不加校验时，任何能访问 45835 的人都能拿这台电脑当跳板去打任意地址
    （内网端口扫描 + 探测路由器/NAS/摄像头），而电脑自己毫无察觉。
    """
    s = (raw or "").strip()
    if not s or "://" in s or "/" in s:
        return None
    host, port = s, None
    if ":" in s:
        host, _, p = s.rpartition(":")
        if not p.isdigit():
            return None
        port = int(p)
        if not (1 <= port <= 65535):
            return None
    octets = host.split(".")
    if len(octets) != 4 or not all(o.isdigit() for o in octets):
        return None
    nums = [int(o) for o in octets]
    if not all(0 <= n <= 255 for n in nums):
        return None
    private = (
        nums[0] == 10
        or (nums[0] == 172 and 16 <= nums[1] <= 31)
        or (nums[0] == 192 and nums[1] == 168)
        or (nums[0] == 169 and nums[1] == 254)
    )
    if not private:
        return None
    return "%s:%d" % (host, port or phone_sync.PHONE_ALBUM_PORT)


def _dsh157_elapsed_ms(started: float) -> int:
    return max(0, int(round((time.perf_counter() - started) * 1000)))


def _dsh157_nonnegative_int(value: Any) -> int:
    try:
        return max(0, int(round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return 0


def _normalize_clipboard_text(text: Any) -> str:
    """剪贴板文本归一化：统一替换 \\r\\n 与 \\r 为 \\n，剔除首尾空白，
    彻底消除 Windows (CRLF) 与 Android/iOS (LF) 换行差异及多余空白造成的误判。
    """
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _clipboard_hash(text: Any) -> str:
    norm = _normalize_clipboard_text(text)
    if not norm:
        return ""
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


_LAST_SYNCED_CLIPBOARD_TEXT = ""
_LAST_SYNCED_CLIPBOARD_HASH = ""
_LAST_SYNCED_CLIPBOARD_LOCK = threading.Lock()


def set_last_synced_clipboard(text: str):
    global _LAST_SYNCED_CLIPBOARD_TEXT, _LAST_SYNCED_CLIPBOARD_HASH
    norm = _normalize_clipboard_text(text)
    h = _clipboard_hash(norm)
    with _LAST_SYNCED_CLIPBOARD_LOCK:
        _LAST_SYNCED_CLIPBOARD_TEXT = norm
        _LAST_SYNCED_CLIPBOARD_HASH = h


def get_last_synced_clipboard() -> str:
    with _LAST_SYNCED_CLIPBOARD_LOCK:
        return _LAST_SYNCED_CLIPBOARD_TEXT


def get_last_synced_clipboard_hash() -> str:
    with _LAST_SYNCED_CLIPBOARD_LOCK:
        return _LAST_SYNCED_CLIPBOARD_HASH


def is_same_as_last_synced_clipboard(text: str) -> bool:
    norm = _normalize_clipboard_text(text)
    if not norm:
        return True
    h = _clipboard_hash(norm)
    with _LAST_SYNCED_CLIPBOARD_LOCK:
        return bool(_LAST_SYNCED_CLIPBOARD_HASH and h == _LAST_SYNCED_CLIPBOARD_HASH)

class OnlineGalleryHandler(BaseHTTPRequestHandler):
    timeout = 15.0  # 15秒 socket 读写超时，防手机息屏/脱网后 socket 挂在 CLOSE_WAIT 耗尽工作线程
    scanner: WorkScanner = None
    bridge: Any = None
    # 手机在线发现缓存（30s TTL）：面板与「顺手回读」共用，避免每次请求都全量扫网段
    phone_cache = phone_sync.DiscoverCache()
    # 「顺手回读」每台手机的冷却时间，防止手机每次轮询都触发一次同步
    _phone_sync_lock = threading.Lock()
    _phone_sync_last: Dict[str, float] = {}
    PHONE_SYNC_COOLDOWN = 300.0
    pairing_csrf = secrets.token_urlsafe(32)
    lan_read_routes = frozenset({
        "/api/online/works", "/api/online/categories", "/api/online/filter-options",
        "/api/online/image", "/api/online/video", "/api/online/live-video",
        "/api/online/recycle", "/api/online/view-state", "/api/online/transfer-stats",
        "/api/online/changes", "/api/online/work-assets",
        "/api/online/compare-similarity", "/api/online/ai-edit/presets",
        "/api/online/ai-edit/session", "/api/online/ai-edit/task", "/api/online/ai-edit/candidate",
    })
    lan_permissions_lock = threading.Lock()
    lan_members_expires = 0
    lan_members = {}
    lan_nonces = {}
    _incoming_transfer_lock = threading.Lock()
    _incoming_transfer_tasks: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def _parse_v2_transfer_route(path: str) -> Optional[Tuple[str, str, Optional[int]]]:
        """Parse /v2/tasks reverse-transfer routes into (action, task_id, file_index)."""
        if path == "/v2/tasks":
            return ("create", "", None)
        m_put = re.fullmatch(r"/v2/tasks/([A-Za-z0-9_.-]{4,128})/files/(\d+)", path)
        if m_put:
            return ("upload", m_put.group(1), int(m_put.group(2)))
        m_act = re.fullmatch(r"/v2/tasks/([A-Za-z0-9_.-]{4,128})/(commit|cancel)", path)
        if m_act:
            return (m_act.group(2), m_act.group(1), None)
        return None

    @classmethod
    def _is_v2_transfer_path(cls, path: str, method: str) -> bool:
        parsed = cls._parse_v2_transfer_route(path)
        if not parsed:
            return False
        action = parsed[0]
        if action == "upload":
            return method == "PUT"
        return method == "POST"

    def _is_explicitly_banned_lan_device(self) -> Tuple[bool, bool]:
        """Return (is_banned, hard_banned) if request carries a banned X-Album-Device."""
        device_id = (self.headers.get("X-Album-Device") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", device_id):
            return False, False
        with AUTHORIZED_DEVICES_LOCK:
            entry = load_authorized_devices().get(device_id)
        if not isinstance(entry, dict) or not entry:
            return False, False
        if admin_console.normalize_permission(entry) == "banned":
            return True, bool(entry.get("banned_at"))
        return False, False

    def _approved_lan_request(self, method, body=None):
        # Authenticate the specific request without sending a reusable relay token over HTTP.
        from remote_catalog_bridge import verify_es256_p1363
        device_id = self.headers.get("X-Album-Device", "")
        nonce = self.headers.get("X-Album-Nonce", "")
        signature = self.headers.get("X-Album-Signature", "")
        timestamp = self.headers.get("X-Album-Time", "")
        if (not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", device_id)
                or not re.fullmatch(r"[A-Fa-f0-9-]{36}", nonce)
                or not re.fullmatch(r"[A-Za-z0-9_-]{86}", signature)
                or not re.fullmatch(r"[0-9]{13}", timestamp)):
            return False
        now = int(time.time() * 1000)
        if abs(int(timestamp) - now) > 30000:
            return False
        cls = type(self)
        key = (device_id, nonce)
        with cls.lan_permissions_lock:
            if cls.lan_members_expires <= now:
                cls.lan_members = {}
                cls.lan_members_expires = now + 2000
                if self.bridge and self.managed is None:
                    try:
                        status, _, raw = self.bridge._http("/v1/devices",
                            token=self.bridge.ensure_session(), timeout=4)
                        if status == 200:
                            cls.lan_members = {d["deviceId"]: d["signingPublicKey"] for d in json.loads(raw)["devices"]
                                if d.get("role") == "member" and d.get("remoteAllowed")
                                and not d.get("revoked") and d.get("signingPublicKey")}
                            cls.lan_members_expires = now + 15000
                    except (OSError, ValueError, KeyError, RuntimeError):
                        pass
            pub = cls.lan_members.get(device_id)
            if self.managed is not None:
                with AUTHORIZED_DEVICES_LOCK:
                    approval = load_authorized_devices().get(device_id, {})
                perm = admin_console.normalize_permission(approval)
                pub = approval.get("signing_public_key") if perm in ("rw", "ro") else None
            else:
                perm = "rw"
            if not pub or key in cls.lan_nonces:
                return False
            payload = {"method": method, "targetHash": hashlib.sha256(self.path.encode("utf-8")).hexdigest(), "deviceId": device_id,
                       "time": int(timestamp), "nonce": nonce}
            if body is not None:
                payload["bodyHash"] = hashlib.sha256(body).hexdigest()
            if not verify_es256_p1363(pub, payload, signature):
                return False
            if len(cls.lan_nonces) >= 1024:
                cls.lan_nonces = {k: expiry for k, expiry in cls.lan_nonces.items() if expiry > now}
                if len(cls.lan_nonces) >= 4096:
                    return False
            cls.lan_nonces[key] = now + 65000
            self._lan_device_id = device_id
            self._lan_permission = perm
            return True

    def _local_admin_request(self, allow_embedded_page=False):
        if self.headers.get("X-Album-Device"):
            return False
        from ipaddress import ip_address
        host = self.headers.get("Host", "").lower()
        port = getattr(self.server, "server_port", DEFAULT_PORT)
        origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}", f"http://[::1]:{port}"}
        if not ip_address(self.client_address[0]).is_loopback or ("http://" + host) not in origins:
            return False
        if allow_embedded_page:
            return self.headers.get("Sec-Fetch-Site", "") not in ("cross-site",)
        return (self.headers.get("Origin", "http://" + host) in origins
                and self.headers.get("Sec-Fetch-Site", "") not in ("cross-site", "same-site"))

    def _require_admin_csrf(self):
        token = self.headers.get("X-CSRF-Token", "")
        if not token or not secrets.compare_digest(token, self.pairing_csrf):
            self.send_json(403, {"ok": False, "error": "管理会话令牌无效，请刷新页面"})
            return False
        return True

    @classmethod
    def _admin_event_log(cls):
        log = getattr(cls, "_event_log_instance", None)
        if log is None:
            log_dir = Path(os.environ.get("DSH_GALLERY_LOG_DIR") or (gallery_settings.APP_DIR / "logs"))
            log = admin_console.AdminEventLog(log_dir / "admin-events.jsonl")
            cls._event_log_instance = log
        return log

    @classmethod
    def _transfer_queue(cls):
        mgr = getattr(cls, "_transfer_mgr_instance", None)
        if mgr is None:
            staging = Path(os.environ.get("DSH_GALLERY_STAGING_DIR") or (gallery_settings.APP_DIR / "staging"))
            def _rec(**kw):
                try:
                    _get_active_transfer_stats_store().record(**kw)
                except Exception:
                    pass
            mgr = admin_console.TransferQueueManager(cls._admin_event_log(), staging, stats_recorder=_rec)
            cls._transfer_mgr_instance = mgr
        return mgr

    @classmethod
    def _library_index(cls):
        db = getattr(cls, "_library_index_instance", None)
        if db is None:
            idx_dir = Path(os.environ.get("DSH_GALLERY_INDEX_DIR") or (gallery_settings.APP_DIR / "index"))
            db = library_index_db.LibraryIndexDB(idx_dir / "library_index.sqlite")
            cls._library_index_instance = db
        return db

    @classmethod
    def _ai_editor(cls):
        mgr = getattr(cls, "_ai_editor_instance", None)
        if mgr is None:
            import ai_image_editor
            state_dir = Path(os.environ.get("DSH_GALLERY_AI_EDIT_DIR") or gallery_settings.APP_DIR)
            mgr = ai_image_editor.AiImageEditorManager(state_dir)
            cls._ai_editor_instance = mgr
        return mgr

    @classmethod
    def _local_ai_staging_root(cls) -> Path:
        root = Path(os.environ.get("DSH_GALLERY_AI_EDIT_DIR") or gallery_settings.APP_DIR) / "ai_edit_local"
        root.mkdir(parents=True, exist_ok=True)
        return root

    @classmethod
    def _cleanup_expired_local_ai_dirs(cls, root: Path, max_age_sec: float = 86400.0) -> None:
        cutoff = time.time() - max_age_sec
        try:
            for item in root.iterdir():
                if not item.is_dir():
                    continue
                try:
                    if item.stat().st_mtime < cutoff:
                        shutil.rmtree(item, ignore_errors=True)
                except OSError:
                    pass
        except OSError:
            pass

    def _resolve_online_work(self, work_id: str) -> Optional[Dict[str, Any]]:
        if work_id.startswith("__local_ai__:"):
            sid = work_id[len("__local_ai__:"):].strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", sid):
                return None
            root = self._local_ai_staging_root()
            wdir = (root / sid).resolve()
            if not wdir.is_dir():
                return None
            meta_file = wdir / "_local_meta.json"
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    imgs = [str(x) for x in (meta.get("images") or []) if str(x).strip()]
                    if imgs:
                        return {
                            "id": f"__local_ai__:{sid}",
                            "title": str(meta.get("title") or "本地照片"),
                            "path": str(wdir),
                            "images": imgs,
                            "sourceImages": [],
                        }
                except Exception:
                    pass
            return None
        w = self.scanner._find_work_in_memory(work_id)
        if not w:
            for item in self.scanner.scan(force=False):
                if item.get("id") == work_id or item.get("rawTitle") == work_id or item.get("title") == work_id:
                    w = item
                    break
        return w

    managed = None
    managed_read_routes = frozenset({
        "/api/online/categories", "/api/online/works", "/api/online/filter-options",
        "/api/online/image", "/api/online/video", "/api/online/live-video",
        "/api/online/recycle", "/api/online/live-config", "/api/online/live-engine-status",
        "/api/online/view-state", "/api/online/phones", "/api/online/clipboard",
        "/api/online/changes", "/api/online/work-assets",
        "/api/online/compare-similarity", "/api/online/ai-edit/presets",
        "/api/online/ai-edit/session", "/api/online/ai-edit/task", "/api/online/ai-edit/candidate",
    })
    managed_write_routes = frozenset({
        "/api/online/use-work", "/api/online/reset-work", "/api/online/restore",
        "/api/online/remark-garbage", "/api/online/update-copy",
        "/api/online/delete-work", "/api/online/delete",
        "/api/online/delete-image", "/api/online/delete-single-image",
        "/api/online/view-state", "/api/online/live-generate", "/api/online/live-engine-config",
        "/api/online/ai-edit/presets", "/api/online/ai-edit/generate",
        "/api/online/ai-edit/confirm", "/api/online/ai-edit/import-local",
    })

    def _allow_managed_request(self, path, method):
        cfg = self.managed
        if method == "GET" and path == "/api/online/ping":
            return True
        if method == "GET" and path in ("/admin", "/device-permissions") and self._local_admin_request(allow_embedded_page=True):
            return True
        if self._local_admin_request():
            return True
        if path.startswith("/api/admin/"):
            self.send_json(403, {"ok": False, "error": "仅允许本机管理界面访问"})
            return False
        if self._is_managed_lan_client():
            if method == "GET" and path in ("/", "/api/online/status"):
                features = ["livePhoto", "remoteEnroll", "pcReceive", "openWorkFolder"]
                if cfg["profile"] == "legacy" or cfg.get("legacy_writes"):
                    features.extend(("sourceCompare", "onlineRecycle", "lanUpdateRelay"))
                if cfg["processing"] and cfg["auto_live"]:
                    features.append("autoLiveOnShare")
                self.send_json(200, {"ok": True, "server": "DeviceShareHub-OnlineGallery",
                                     "ip": get_local_ip(), "port": self.server.server_port,
                                     "version": "1.2.18", "totalWorks": self.scanner.snapshot_count(),
                                     "hostId": gallery_settings.get_host_id(),
                                     "hostName": _resolve_host_name(),
                                     "libraryEnabled": cfg.get("library_enabled", True),
                                     "features": features,
                                     "approvalRequired": cfg["access"] == "approval"})
                return False
            if (method == "GET" and (cfg["profile"] == "legacy" or cfg.get("legacy_writes"))
                    and (path in ("/latest.json", "/altstore.json") or path.startswith("/download/"))):
                is_banned, hard_banned = self._is_explicitly_banned_lan_device()
                if is_banned:
                    self.send_json(403, {
                        "ok": False,
                        "code": "device_banned" if hard_banned else "device_approval_required",
                        "message": "该设备已被禁止访问电脑相册" if hard_banned else "该设备未获授权，请在电脑「设备权限」批准后访问",
                    })
                    return False
                if cfg["access"] == "direct" or self._approved_lan_request("GET"):
                    return True
            if method == "GET" and path == "/api/online/transfer-stats":
                is_banned, hard_banned = self._is_explicitly_banned_lan_device()
                if is_banned:
                    self.send_json(403, {
                        "ok": False,
                        "code": "device_banned" if hard_banned else "device_approval_required",
                        "message": "该设备已被禁止访问电脑相册" if hard_banned else "该设备未获授权，请在电脑「设备权限」批准后访问",
                    })
                    return False
                self._stats_device_approved = self._approved_lan_request("GET")
                if cfg["access"] == "direct" or self._stats_device_approved:
                    return True
            if method == "POST" and path == "/api/online/transfer-stats/report":
                return self._allow_legacy_request(path, method)
            if method == "GET" and path in self.managed_read_routes:
                if cfg.get("library_enabled") is False:
                    self.send_json(403, {"ok": False, "code": "library_disabled",
                                         "message": "电脑端已关闭在线相册读取"})
                    return False
                if self.scanner.library_profile == "generic" and path == "/api/online/live-video":
                    self.send_json(404, {"ok": False, "code": "live_video_unavailable"})
                    return False
                is_banned, hard_banned = self._is_explicitly_banned_lan_device()
                if is_banned:
                    self.send_json(403, {
                        "ok": False,
                        "code": "device_banned" if hard_banned else "device_approval_required",
                        "message": "该设备已被禁止访问电脑相册" if hard_banned else "该设备未获授权，请在电脑「设备权限」批准后访问",
                    })
                    return False
                if cfg["access"] == "direct" or self._approved_lan_request("GET"):
                    return True
            if method == "POST" and path in ("/api/online/remote-enroll", "/api/online/request-access"):
                return True
            if method == "POST" and path == "/api/online/thumbnails/batch":
                if cfg.get("library_enabled") is False:
                    self.send_json(403, {"ok": False, "code": "library_disabled",
                                         "message": "电脑端已关闭在线相册读取"})
                    return False
                is_banned, hard_banned = self._is_explicitly_banned_lan_device()
                if is_banned:
                    self.send_json(403, {
                        "ok": False,
                        "code": "device_banned" if hard_banned else "device_approval_required",
                        "message": "该设备已被禁止访问电脑相册" if hard_banned else "该设备未获授权，请在电脑「设备权限」批准后访问",
                    })
                    return False
                if cfg["access"] == "direct":
                    return True
                return True  # verified via _approved_lan_request in do_POST with body bytes
            if self._is_v2_transfer_path(path, method):
                is_banned, hard_banned = self._is_explicitly_banned_lan_device()
                if is_banned:
                    self.send_json(403, {
                        "ok": False,
                        "code": "device_banned" if hard_banned else "device_approval_required",
                        "message": "该设备已被禁止访问电脑相册" if hard_banned else "该设备未获授权，请在电脑「设备权限」批准后访问",
                    })
                    return False
                if cfg["access"] == "direct":
                    return True
                if method == "PUT":
                    if self._approved_lan_request("PUT", body=None):
                        return True
                    self.send_json(403, {"ok": False, "code": "device_approval_required",
                                         "message": "请在电脑相册批准这台手机"})
                    return False
                return True  # POST /v2/tasks* verified with body_bytes in _handle_v2_transfer_post
            if method == "POST" and path == "/api/online/open-work-folder":
                if cfg.get("library_enabled") is False:
                    self.send_json(403, {"ok": False, "code": "library_disabled",
                                         "message": "电脑端已关闭在线相册读取"})
                    return False
                is_banned, hard_banned = self._is_explicitly_banned_lan_device()
                if is_banned:
                    self.send_json(403, {
                        "ok": False,
                        "code": "device_banned" if hard_banned else "device_approval_required",
                        "message": "该设备已被禁止访问电脑相册" if hard_banned else "该设备未获授权，请在电脑「设备权限」批准后访问",
                    })
                    return False
                return True  # verified via _approved_lan_request in do_POST with body bytes
            if cfg.get("legacy_writes") and method == "POST" and path in self.managed_write_routes:
                if cfg.get("library_enabled") is False:
                    self.send_json(403, {"ok": False, "code": "library_disabled",
                                         "message": "电脑端已关闭在线相册"})
                    return False
                return True
        self.send_json(403, {"ok": False, "code": "device_approval_required" if method == "GET" else "device_readonly",
                             "message": "请在电脑批准此设备，或在电脑执行此操作。"})
        return False

    def _allow_gallery_request(self, path, method):
        if self.managed is not None:
            return self._allow_managed_request(path, method)
        if self.scanner is not None and self.scanner.library_profile == "generic":
            if (method == "GET" and path in {
                    "/", "/api/online/status", "/api/online/ping", "/api/online/categories",
                    "/api/online/works", "/api/online/image", "/api/online/filter-options",
                    "/api/online/changes", "/api/online/work-assets",
            } and self._local_admin_request()):
                return True
            if method == "POST" and path == "/api/online/thumbnails/batch" and self._local_admin_request():
                return True
            self.send_json(403, {"ok": False, "code": "generic_preview_read_only"})
            return False
        return self._allow_legacy_request(path, method)

    def _allow_legacy_request(self, path, method):
        if method == "GET" and path == "/api/online/ping":
            return True
        if method == "GET" and path in ("/admin", "/device-permissions") and self._local_admin_request(allow_embedded_page=True):
            return True
        if (method == "POST" and path in ("/api/online/remote-enroll", "/api/online/request-access")
                and self._is_trusted_lan_client()):
            return True
        if self._local_admin_request():
            return True
        if path.startswith("/api/admin/"):
            self.send_json(403, {"ok": False, "error": "仅允许本机管理界面访问"})
            return False
        if (method == "GET" and path in self.lan_read_routes and self._is_trusted_lan_client()
                and self._approved_lan_request("GET")):
            return True
        # These handlers verify the signed request body before mutating state.
        if (method == "POST" and path in (
                {"/api/online/reset-work", "/api/online/transfer-stats/report", "/api/online/open-work-folder"} | self.managed_write_routes)
                and self._is_trusted_lan_client()):
            return True
        if self._is_v2_transfer_path(path, method) and self._is_trusted_lan_client():
            if method == "PUT":
                if self._approved_lan_request("PUT", body=None):
                    return True
                self.send_json(403, {"ok": False, "code": "device_approval_required",
                                     "message": "请在电脑相册批准这台手机"})
                return False
            return True
        if method == "GET" and path in ("/", "/api/online/status"):
            self.send_json(200, {"ok": True, "server": "DeviceShareHub-OnlineGallery", "approvalRequired": True})
        else:
            self.send_json(403, {"ok": False, "code": "device_approval_required",
                                 "message": "此设备需经电脑批准，通过远程相册访问作品"})
        return False

    def _admin_console_page(self, query):
        admin_html = Path(__file__).resolve().parent.parent / "static" / "admin" / "index.html"
        if not admin_html.is_file():
            return self._pairing_page()
        html_text = admin_html.read_text(encoding="utf-8").replace("__ADMIN_CSRF__", self.pairing_csrf)
        data = html_text.encode("utf-8")
        embedded = query.get("embedded", ["0"])[0] == "1"
        ancestors = "'self' http://127.0.0.1:4300 http://localhost:4300" if embedded else "'none'"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'self' 'unsafe-inline' blob:; img-src 'self' data: blob:; frame-ancestors {ancestors}",
        )
        self.end_headers()
        self.wfile.write(data)

    def _pairing_page(self):
        with AUTHORIZED_DEVICES_LOCK:
            devices = load_authorized_devices()
        cloud_status = ""
        cloud_devices = {}
        if self.bridge and self.managed is None:
            try:
                status, _, raw = self.bridge._http("/v1/devices", token=self.bridge.ensure_session(), timeout=5)
                if status != 200:
                    raise OSError(f"HTTP {status}")
                cloud_devices = {item["deviceId"]: item for item in json.loads(raw)["devices"]
                                 if item.get("role") == "member" and not item.get("revoked")}
            except (OSError, ValueError, KeyError, RuntimeError):
                cloud_status = '<p role="status">暂时无法读取云端授权，请刷新重试。</p>'
        rows = []
        for device_id in dict.fromkeys((*cloud_devices, *devices)):
            item = devices.get(device_id, {})
            cloud = cloud_devices.get(device_id)
            key = item.get("approval_key")
            if not key and cloud is None:
                continue
            checked = bool(cloud.get("remoteAllowed")) if cloud is not None else bool(item.get("approved_at"))
            button = "暂停授权" if checked else "批准"
            action = "disable" if checked else "approve"
            name = html.escape(str((cloud or {}).get("name") or item.get("device_name", "手机相册")))
            fingerprint = html.escape(key[:12]) if key else "历史配对"
            state = "已授权" if checked else ("未授权" if cloud is not None else "待批准")
            kind = "cloud" if cloud is not None else "local"
            form = (
                '<form method="post" action="/device-permissions">'
                f'<input type="hidden" name="csrf" value="{self.pairing_csrf}">'
                f'<input type="hidden" name="device" value="{html.escape(device_id, quote=True)}">'
                f'<input type="hidden" name="kind" value="{kind}">'
                f'<input type="hidden" name="action" value="{action}"><button>{button}</button></form>'
            )
            rows.append(f"<tr><td>{name}</td><td>{fingerprint}</td>"
                        f"<td>{state}</td><td>{form}</td></tr>")
        body = ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                '<title>工作相册 · 设备权限</title><style>body{font:16px system-ui;margin:3rem auto;'
                'max-width:48rem;padding:0 1rem;color:#202723}table{width:100%;border-collapse:collapse}'
                'th,td{padding:.8rem;text-align:left;border-bottom:1px solid #e3e8e5}button{padding:.45rem .8rem}'
                '</style><h1>设备权限</h1><p>请核对本人设备再批准。已配对设备可暂停或恢复远程访问。</p>'
                + cloud_status +
                '<table><thead><tr><th>设备</th><th>公钥指纹</th><th>状态</th><th>操作</th></tr></thead>'
                '<tbody>' + ("".join(rows) or '<tr><td colspan="4">暂无配对申请</td></tr>') + '</tbody></table>')
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _pairing_change(self):
        try:
            count = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            return self.send_json(400, {"ok": False})
        if not 0 < count <= 2048:
            return self.send_json(400, {"ok": False})
        form = urllib.parse.parse_qs(self.rfile.read(count).decode("utf-8", "replace"))
        if not secrets.compare_digest(form.get("csrf", [""])[0], self.pairing_csrf):
            return self.send_json(403, {"ok": False})
        device_id = form.get("device", [""])[0]
        is_cloud_device = self.managed is None and form.get("kind", [""])[0] == "cloud"
        action = form.get("action", [""])[0]
        if action not in ("approve", "disable"):
            return self.send_json(400, {"ok": False})
        with AUTHORIZED_DEVICES_LOCK:
            devices = load_authorized_devices()
            device = devices.get(device_id)
            if not is_cloud_device and (not device or not device.get("approval_key")):
                return self.send_json(404, {"ok": False})
            if self.bridge and self.managed is None:
                quote = urllib.parse.quote(device_id, safe="")
                try:
                    status, _, _ = self.bridge._http(f"/v1/devices/{quote}/remote", "POST",
                        json_body={"allowed": action == "approve"}, token=self.bridge.ensure_session(), timeout=5)
                except (OSError, RuntimeError):
                    status = 0
                if status != 200 and (is_cloud_device or status != 404):
                    return self.send_json(502, {"ok": False, "message": "暂时无法更新云端授权，请重试"})
            elif is_cloud_device:
                return self.send_json(503, {"ok": False, "message": "云端授权服务不可用"})
            if device and device.get("approval_key"):
                device["approved_at"] = int(time.time()) if action == "approve" else 0
                device["permission"] = "rw" if action == "approve" else "banned"
                device["pending_count"] = 0
                if action == "approve" and device.get("pending_signing_public_key") and device.get("pending_key_candidate"):
                    device["signing_public_key"] = device.pop("pending_signing_public_key")
                    device["approval_key"] = device.pop("pending_key_candidate")
                else:
                    device.pop("pending_signing_public_key", None)
                    device.pop("pending_key_candidate", None)
                save_authorized_devices(devices)
                self._admin_event_log().record(
                    "device",
                    f"{device.get('device_name', device_id)} 权限已设为{'可读可写' if action == 'approve' else '禁止'}",
                    status="成功",
                    device_id=device_id,
                )
        with type(self).lan_permissions_lock:
            type(self).lan_members_expires = 0
        self.send_response(303)
        self.send_header("Location", "/device-permissions")
        self.end_headers()

    def address_string(self):
        # 彻底消除内网 DNS 反解造成的 9.5 秒网络雪崩与假死！
        # BaseHTTPRequestHandler 默认会调用 socket.getfqdn(host)，在 Windows 局域网
        # 且无内网 DNS 反解服务时，每次客户端请求都会阻塞 9.5 秒导致连接队列雪崩。
        return str(self.client_address[0]) if self.client_address else "127.0.0.1"

    def log_message(self, format, *args):
        # 彻底静默 HTTP 高频请求日志（如大量缩略图拉取），杜绝控制台刷屏与I/O开销
        pass

    def send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Requested-With")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def send_precompressed(self, raw_bytes: bytes, gz_bytes: Optional[bytes] = None, status: int = 200):
        """0ms 极速下发预压缩线缆快照（跳过 JSON 序列化与 Gzip 压缩）"""
        use_gz = bool(gz_bytes and "gzip" in (self.headers.get("Accept-Encoding") or "").lower())
        payload = gz_bytes if use_gz else raw_bytes
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if use_gz:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(payload)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, socket.error):
            pass
        finally:
            self.close_connection = True

    def send_json(self, status: int, data: Any, timing: Optional[Dict[str, Any]] = None):
        json_started = time.perf_counter()
        try:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        except Exception as _je:
            # 【DSH-117】目录名含代理项/非法 UTF-8 时 json.dumps 会抛异常，
            # 此前整条响应直接 500（连接被重置）⇒ 手机端「列表空白、无任何报错」。
            # 三级降级：留痕 → 未知类型 str() 化 → 最小可解析错误体。
            _scan_error("send_json", "", _je)
            try:
                body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8", "replace")
            except Exception:
                body = json.dumps(
                    {"ok": False, "error": "响应序列化失败（详见 status.scanErrors）"},
                    ensure_ascii=False).encode("utf-8")
        json_ms = _dsh157_elapsed_ms(json_started)
        # 【传输层瘦身】2026-09-20：/api/online/works 全量裸发实测 **2751.8 KB**，
        # 手机端「正在连接电脑在线相册…」的绝大部分时间其实是在等这 2.75 MB 过 Wi-Fi。
        # 两步治理（实测）：剥离 searchBlob/slotGuard → 1568.5 KB；再按协商开 gzip
        # → **419.9 KB（原始体积的 15.3%，减少 85%）**。
        # Android 的 HttpURLConnection(OkHttp) 在未显式设置 Accept-Encoding 时
        # 会自动协商 gzip 并透明解压，所以这里只需按请求头决定是否压缩即可，客户端零改动。
        gz = None
        gzip_ms = 0
        if len(body) >= GZIP_MIN_BYTES and "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
            gzip_started = time.perf_counter()
            try:
                gz = gzip_bytes(body, 6)
            except Exception:
                gz = None
            gzip_ms = _dsh157_elapsed_ms(gzip_started)
        payload = gz if gz is not None else body
        headers_ms = 0
        write_ms = 0
        write_ok = 0
        headers_started = None
        write_started = None
        try:
            headers_started = time.perf_counter()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if gz is not None:
                self.send_header("Content-Encoding", "gzip")
            # 无论压缩与否都要声明 Vary，否则中间层/代理可能缓存错版本
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.send_cors_headers()
            self.end_headers()
            headers_ms = _dsh157_elapsed_ms(headers_started)
            write_started = time.perf_counter()
            self.wfile.write(payload)
            write_ms = _dsh157_elapsed_ms(write_started)
            write_ok = 1
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, socket.error):
            if headers_started is not None and headers_ms == 0:
                headers_ms = _dsh157_elapsed_ms(headers_started)
            if write_started is not None:
                write_ms = _dsh157_elapsed_ms(write_started)
        finally:
            if timing is not None:
                self._log_dsh157_timing(
                    timing, status, json_ms, gzip_ms, headers_ms, write_ms,
                    len(body), len(payload), 1 if gz is not None else 0, write_ok)
            self.close_connection = True

    @staticmethod
    def _log_dsh157_timing(
        timing: Dict[str, Any], status: int, json_ms: int, gzip_ms: int,
        headers_ms: int, write_ms: int, raw_bytes: int, response_bytes: int,
        compressed: int, write_ok: int,
    ):
        route = timing.get("route")
        if route not in ("categories", "works"):
            return
        metric_names = (
            "cleanup_ms", "prepare_ms", "scan_ms", "aggregate_ms",
            "source_count", "result_count",
        )
        metrics = {name: _dsh157_nonnegative_int(timing.get(name, 0)) for name in metric_names}
        try:
            print(
                "[DSH-157 timing] route=%s status=%d cleanup_ms=%d prepare_ms=%d "
                "scan_ms=%d aggregate_ms=%d json_ms=%d gzip_ms=%d headers_ms=%d "
                "write_ms=%d source_count=%d result_count=%d raw_bytes=%d "
                "response_bytes=%d gzip=%d write_ok=%d" % (
                    route, _dsh157_nonnegative_int(status), metrics["cleanup_ms"],
                    metrics["prepare_ms"], metrics["scan_ms"], metrics["aggregate_ms"],
                    _dsh157_nonnegative_int(json_ms), _dsh157_nonnegative_int(gzip_ms),
                    _dsh157_nonnegative_int(headers_ms), _dsh157_nonnegative_int(write_ms),
                    metrics["source_count"], metrics["result_count"],
                    _dsh157_nonnegative_int(raw_bytes), _dsh157_nonnegative_int(response_bytes),
                    1 if compressed else 0, 1 if write_ok else 0,
                ),
                flush=True,
            )
        except Exception:
            # Timing logs must never break a gallery request.
            pass

    # ── 手机次数回读同步 / 在线探测（见 phone_sync.py）─────────────────
    def _computer_works_index(self, force: bool = False) -> Dict[str, Dict[str, Any]]:
        """电脑端全部作品的 id -> work 索引（三个阶段库都收进来）。

        在线相册只暴露 stage0，但回读同步要能覆盖「已发送1次 / 垃圾样本库」，
        否则手机端对已发送作品追加的分享次数会被判成「找不到对应作品」而丢失。
        """
        index: Dict[str, Dict[str, Any]] = {}
        s = self.scanner
        try:
            for w in s.scan(force=force):
                if w.get("id"):
                    index.setdefault(w["id"], w)
        except Exception:
            pass
        for folder, stage, base in (
            (s.STAGE1_FOLDER, "已发送1次", 1),
            (s.GARBAGE_FOLDER, "已废弃-垃圾", 0),
        ):
            try:
                for w in s.list_stage_works(folder, stage, base, force=force):
                    if w.get("id"):
                        index.setdefault(w["id"], w)
            except Exception:
                pass
        return index

    def _run_phone_sync(self, hosts: List[str], dry_run: bool = False) -> Dict[str, Any]:
        """对给定手机列表执行「次数回读同步」（只补次数，绝不搬文件）。"""
        index = self._computer_works_index()
        log_dir = _get_portfolio_move_logs_dir(self.scanner.root)
        results: List[Dict[str, Any]] = []
        total_applied = 0

        for host in hosts:
            ip, port = phone_sync.normalize_host(host)
            label = f"{ip}:{port}"
            ok, works, err = phone_sync.fetch_phone_works(ip, port)
            if not ok:
                results.append({
                    "phone": label, "ok": False,
                    "error": err or "手机相册服务不可达（确认同网段且相册 App 在前台）",
                    "appliedCount": 0,
                })
                continue
            rep = phone_sync.sync_phone_counts(
                index, works, phone_label=label, dry_run=dry_run, log_dir=log_dir)
            rep["ok"] = True
            results.append(rep)
            total_applied += rep.get("appliedCount", 0)

        if total_applied and not dry_run:
            self.scanner.scan(force=True)

        return {
            "ok": True,
            "dryRun": bool(dry_run),
            "phoneCount": len(hosts),
            "appliedCount": total_applied,
            "results": results,
        }

    @classmethod
    def _prune_phone_sync_cooldown(cls, now: float, cooldown: float) -> int:
        """DSH-129：清掉「超过 2 倍冷却期都没再出现」的 IP 条目，返回清掉几条。

        `_phone_sync_last` 原来只增不减 —— 手机 DHCP 每换一个 IP 就永久留一条。
        单条只有几十字节，但同属「没人负责往外拿」的慢变量，而且它挂在每次心跳上。

        ⚠️ 调用方必须已经持有 `_phone_sync_lock`。
        ⛔ 阈值必须是 **2 倍** 冷却期：刚好 1 倍的话，一台手机正常间隔 5 分钟来一次
           心跳，就有可能被自己上一轮的冷却判定给清掉 ⇒ 冷却失效、回读变频繁。
        """
        stale_ips = [k for k, t in cls._phone_sync_last.items()
                     if now - t > cooldown * 2]
        for k in stale_ips:
            cls._phone_sync_last.pop(k, None)
        return len(stale_ips)

    def _maybe_background_phone_sync(self, client_ip: str):
        """手机一联上 45835，就顺手回读它的本地分享次数（后台线程 + 冷却）。

        这是「上帝视角」的关键一环：不需要手机端新增任何按钮，也不需要用户记得
        手动点同步 —— 只要手机来读在线相册，电脑就自动把两端次数对齐。
        """
        ip = (client_ip or "").strip()
        if not ip or ip.startswith("127.") or ip.startswith("169.254."):
            return
        now = time.time()
        with OnlineGalleryHandler._phone_sync_lock:
            # DSH-129：顺手清掉过了冷却期的陈旧 IP 条目。这张表原来只增不减 ——
            # 手机 DHCP 每换一个 IP 就永久留一条。单条虽小，但同属「没人负责往外拿」，
            # 而且就在心跳路径上，一起清掉成本几乎为零。
            OnlineGalleryHandler._prune_phone_sync_cooldown(now, self.PHONE_SYNC_COOLDOWN)
            if now - OnlineGalleryHandler._phone_sync_last.get(ip, 0.0) < self.PHONE_SYNC_COOLDOWN:
                return
            OnlineGalleryHandler._phone_sync_last[ip] = now

        scanner = self.scanner

        def _worker():
            try:
                ok, works, _err = phone_sync.fetch_phone_works(ip)
                if not ok:
                    return
                index = self._computer_works_index()
                rep = phone_sync.sync_phone_counts(
                    index, works,
                    phone_label=f"{ip}:{phone_sync.PHONE_ALBUM_PORT}",
                    log_dir=_get_portfolio_move_logs_dir(scanner.root),
                )
                if rep.get("appliedCount"):
                    scanner.scan(force=True)
                    print(f"[PhoneSync] {ip} 自动回读补记 {rep['appliedCount']} 个作品的使用次数")
            except Exception as e:
                print(f"[PhoneSync] {ip} 自动回读失败：{e}")

        threading.Thread(target=_worker, name=f"phone-sync-{ip}", daemon=True).start()

    def _find_live_source_entry(
        self,
        work: Optional[Dict[str, Any]],
        img_path: str,
        file_name: str,
        raw_path: str,
    ) -> Optional[Dict[str, str]]:
        """查找图片对应的实况伴生源（mov/mp4 或 embedded）。"""
        def _is_safe_rel(value: str) -> bool:
            if not value or "\0" in value:
                return False
            norm_v = value.replace("\\", "/")
            if norm_v.startswith("/") or (len(norm_v) >= 2 and norm_v[1] == ":"):
                return False
            parts = norm_v.split("/")
            return ".." not in parts

        if work:
            sources = work.get("_liveSources") or {}
            candidates = []
            for key in (file_name, raw_path):
                if key and _is_safe_rel(key):
                    norm = key.replace("\\", "/").strip("/")
                    candidates.append(norm)
                    bn = norm.rsplit("/", 1)[-1]
                    if bn:
                        candidates.append(bn)
            for cand in candidates:
                if cand in sources:
                    return sources[cand]
            for k, val in sources.items():
                k_norm = k.replace("\\", "/")
                k_bn = k_norm.rsplit("/", 1)[-1]
                if k_bn in candidates or k_norm in candidates:
                    return val

        if img_path and os.path.isfile(img_path) and not os.path.islink(img_path):
            img_dir = os.path.dirname(img_path)
            stem = os.path.splitext(os.path.basename(img_path))[0].lower()
            vid_exclude = str((work or {}).get("videoFilename") or "")
            mov_p = ""
            mp4_p = ""
            try:
                for entry in os.listdir(img_dir):
                    lower = entry.lower()
                    if lower.endswith(".mov") and os.path.splitext(entry)[0].lower() == stem:
                        p = os.path.join(img_dir, entry)
                        if os.path.isfile(p) and not os.path.islink(p):
                            mov_p = p
                    elif lower.endswith(".mp4") and os.path.splitext(entry)[0].lower() == stem:
                        if vid_exclude and entry == vid_exclude and os.path.realpath(img_dir) == os.path.realpath((work or {}).get("path", "")):
                            continue
                        p = os.path.join(img_dir, entry)
                        if os.path.isfile(p) and not os.path.islink(p):
                            mp4_p = p
            except OSError:
                pass
            if mov_p or mp4_p:
                return {"mov": mov_p, "mp4": mp4_p}
            if (
                img_path.lower().endswith((".jpg", ".jpeg"))
                and motion_photo is not None
                and motion_photo.is_motion_photo_jpeg(img_path)
            ):
                return {"embedded": img_path}
        return None

    def _resolve_safe_work_image(
        self,
        work: Dict[str, Any],
        file_name: str,
    ) -> str:
        """安全解析作品目录内的静态原图路径（拦截穿越与软链）。"""
        work_path = work.get("path") or ""
        if not work_path or not file_name:
            return ""
        work_real = os.path.realpath(work_path)
        norm_f = file_name.replace("\\", "/")
        if norm_f.startswith("/") or (len(norm_f) >= 2 and norm_f[1] == ":") or "\0" in file_name or ".." in norm_f.split("/"):
            return ""
        bn = norm_f.rsplit("/", 1)[-1]
        cand = os.path.join(work_path, bn)
        if not os.path.isfile(cand):
            cand = self.scanner.resolve_image_for_work(work, file_name) or ""
        if not cand or os.path.islink(cand) or not os.path.isfile(cand):
            return ""
        cand_real = os.path.realpath(cand)
        if not cand_real.startswith(work_real + os.sep):
            return ""
        return cand_real

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        if not self._allow_gallery_request(path, "GET"):
            return
        if self.managed is not None:
            if path == "/gallery-desktop/status":
                return self.send_json(200, {
                    "ok": True, "pid": os.getpid(), "root": self.scanner.root,
                    "ip": get_local_ip(), "total": self.scanner.snapshot_count(),
                    "desktopVersion": GALLERY_DESKTOP_VERSION,
                    "settingsOwner": settings_owner(),
                })
            if not self.managed["processing"] and path in ("/live-studio", "/live-studio.html", "/api/online/live-export"):
                return self.send_json(403, {"ok": False, "message": "请在电脑设置中启用图片加工"})
            if not (self.managed["processing"] and self.managed["auto_live"]):
                query.pop("auto_live", None)
        if path in ("/admin", "/device-permissions"):
            return self._admin_console_page(query)
        if path.startswith("/api/admin/"):
            return self._handle_admin_get(path, query)

        if path == "/api/online/ping":
            # 极速轻量探活端点：纯内存响应，完全与耗时图片 I/O 与全盘扫描隔离
            lock_ok = True
            try:
                if hasattr(self.server, "scanner") and hasattr(self.server.scanner, "_lock"):
                    acquired = self.server.scanner._lock.acquire(blocking=False)
                    if acquired:
                        self.server.scanner._lock.release()
                    else:
                        # 锁正在被持有（例如后台扫描或到期巡检），属于正常业务行为
                        lock_ok = True
            except Exception:
                pass
            self.send_json(200, {
                "ok": True,
                "ping": "pong",
                "lockOk": lock_ok,
                "ts": int(time.time())
            })
            return

        if path == "/api/online/clipboard":
            text = ""
            try:
                import win32clipboard
                win32clipboard.OpenClipboard()
                if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                    text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                win32clipboard.CloseClipboard()
            except Exception:
                pass
            norm = _normalize_clipboard_text(text)
            self.send_json(200, {
                "ok": True,
                "text": text,
                "normalized": norm,
                "bytes": len(text),
                "hash": _clipboard_hash(norm),
                "lastSynced": get_last_synced_clipboard()
            })
            return

        if path == "/" or path == "/api/online/status":
            if self.scanner.library_profile == "generic" and self.managed is None:
                self.send_json(200, {"ok": True, "libraryProfile": "generic", "readOnly": True,
                                     "totalWorks": self.scanner.snapshot_count(),
                                     "scanRevision": self.scanner.scan_status()["revision"]})
                return
            # 【DSH-117】status 是手机端几秒一次的心跳，此前每次都走全量 scan()。
            # 改为只读缓存计数（启动预热 + 60 秒 watchdog 保证缓存恒非空）。
            total_works = self.scanner.snapshot_count()
            ip = get_local_ip()
            # 手机每次联上来都顺手回读一次它的本地分享次数（后台线程，不拖慢响应）
            if self.managed is None or self.managed["legacy_writes"]:
                self._maybe_background_phone_sync(self.client_address[0] if self.client_address else "")
            data = {
                "ok": True,
                "server": "DeviceShareHub-OnlineGallery",
                "version": "1.2.18",
                "ip": ip,
                "port": self.server.server_port,
                "hostId": gallery_settings.get_host_id(),
                "hostName": _resolve_host_name(),
                "totalWorks": total_works,
                "libraryRoot": self.scanner.root,
                "timestamp": int(time.time()),
                # 能力清单：手机端可据此决定是否显示「同步次数 / 在线状态」等入口，
                # 老版本电脑端没有这个字段，手机端按「不存在即不支持」降级即可。
                "features": [
                    "onlineRecycle",      # 在线回收站双 Tab（已使用 / 已标记垃圾）
                    "garbageRemark",      # 垃圾样本备注
                    "workPath",           # 作品文件夹路径（复制路径按钮）
                    "openWorkFolder",     # 长按「复制路径」在电脑打开作品文件夹
                    "phoneCountSync",     # 手机本地分享次数回读电脑
                    "phoneDiscovery",     # 电脑主动扫描在线手机
                    "lanUpdateRelay",     # 局域网更新中转：手机连不上 GitHub，电脑代取清单+安装包
                    "viewModeSync",       # 手机端与电脑端视图模式（图标/列表/对比）实时联动
                    "sourceCompare",      # 手机端原素材 vs 成品对比视图支持
                    "livePhoto",          # 跨端实况照片（Android Motion Photo + iOS 原生 Live Photo）
                    "autoLiveOnShare",    # 手机端「分享时静图自动转实况」开关 + 电脑端本地自动转实况
                    "liveStudio",         # 电脑端「实况图加工工坊」(/live-studio)
                    "remoteCatalog",      # 跨网受控远程在线相册（设备证书鉴权 + 按需高清拉取）
                    "transferStats",      # 传输通道统计与 R2 免费额度/预估成本面板
                    "remoteEnroll",       # 局域网自动签发远程工作区设备凭证
                    "pcReceive",          # 支持手机端通过 /v2/tasks 反向传文件到电脑接收目录
                ],
                "remoteCatalogStatus": {
                    "enabled": bool(OnlineGalleryHandler.bridge is not None),
                    "workspaceId": OnlineGalleryHandler.bridge.workspace_id if OnlineGalleryHandler.bridge else "",
                    "endpoint": OnlineGalleryHandler.bridge.endpoint if OnlineGalleryHandler.bridge else "",
                    "lastError": getattr(OnlineGalleryHandler.bridge, "_last_error", "") if OnlineGalleryHandler.bridge else "",
                },
                "viewState": get_gallery_view_state(),
                "liveConfig": _get_live_config_payload(),
                "phoneSyncApi": "/api/online/sync-phone-counts",
                "phonePanelApi": "/api/online/phones",
                # 缩略图链路自检：2026-09-20 曾因「进程跑的是旧代码 / Pillow 缺失」导致
                # thumb=1 静默回落成几 MB 原图，手机端在线回收站直接卡死。此字段让运维
                # 一条命令就能看出缩略图是否真的在生效，不再靠用户体感发现。
                "thumbnail": thumbnail_health(),
                # DSH-182：封面缩略图后台预热进度（running/warmed/total/elapsedMs），
                # 一眼看出预热是否在跑、跑到哪了，不再靠体感判断列表卡不卡。
                "thumbPrewarm": dict(self.scanner._thumb_prewarm_stats),
                # 代码新鲜度：一眼看出「正在跑的进程」有没有落后于磁盘上的脚本
                "code": code_freshness(),
                # 平台槽位守卫：剔除骨架/过薄槽位的计数。slotsDropped>0 是响铃，不是噪音。
                "slotGuard": slot_guard_health(),
                # DSH-110：文件系统轮询监听状态（手机端 statusText badge 用）
                "watchdog": self.scanner.watchdog_status(),
                # DSH-157：revision 在全盘扫描完成后变化，手机据此重拉过期快照。
                "scan": self.scanner.scan_status(),
                # DSH-113：手机 OTA 中转健康度（手机拿不到 GitHub，只能靠电脑代取）
                "updateRelay": update_relay_health(),
                # DSH-117：扫描链路有没有在静默吞异常（count>0 就是响铃，不是噪音）
                "scanErrors": scan_errors(),
                # DSH-117：refresh=1 被限速的次数（持续飙升说明有客户端在高频重刷）
                "scanThrottle": {"minIntervalSec": FORCE_SCAN_MIN_INTERVAL,
                                 "throttled": self.scanner._force_scan_throttled},
                # 传输层瘦身：列表响应剥离的字段 + gzip 阈值（手机端「正在连接」快的根因在此）
                "wire": {
                    "gzipMinBytes": GZIP_MIN_BYTES,
                    "listOmitFields": list(_WIRE_OMIT_FIELDS),
                    "gzipCache": gzip_cache_health(),
                    "hint": "列表接口已剥离 searchBlob/slotGuard，并按 Accept-Encoding 自动 gzip",
                },
            }
            self.send_json(200, data)
            return

        if path == "/api/online/view-state":
            self.send_json(200, {"ok": True, **get_gallery_view_state()})
            return

        if path == "/api/online/transfer-stats":
            month_key = query.get("month", [None])[0]
            if month_key is not None and not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", month_key):
                return self.send_json(400, {"ok": False, "code": "invalid_stats_month"})
            if self.managed is not None and not self._local_admin_request():
                self._send_managed_lan_stats(month_key)
                return
            if OnlineGalleryHandler.bridge is not None:
                include_cloud = query.get("includeCloud") == ["1"] and self._local_admin_request()
                self.send_json(200, OnlineGalleryHandler.bridge.get_combined_transfer_stats(include_cloud=include_cloud, month_key=month_key))
            else:
                snap = _get_active_transfer_stats_store().snapshot(month_key)
                self.send_json(200, {
                    "ok": True,
                    "local": snap,
                    "cloud": None,
                    "devices": snap.get("devices") or [],
                    "warnings": [],
                    "quotaAlert80": False,
                })
            return

        if path == "/api/online/live-config":
            self.send_json(200, {"ok": True, **_get_live_config_payload()})
            return

        if path == "/api/online/live-engine-status":
            force = query.get("refresh", [""])[0] in ("1", "true", "yes")
            self.send_json(200, {"ok": True, "engines": _probe_live_engines(force=force)})
            return

        if path == "/api/online/live-export":
            return self._handle_live_export_get(query)

        # -- DSH-113：局域网更新中转路由（必须在 /api 兜底之前） --
        if path in ("/latest.json", "/altstore.json"):
            if path == "/altstore.json":
                data = fetch_altstore_manifest()
            else:
                data = fetch_update_manifest(prefer_local=True)
            if not data:
                self.send_json(503, {"ok": False,
                                     "error": "电脑端代取发布清单失败（检查 7897 代理）"})
                return
            self.send_json(200, data)
            return

        if path.startswith("/download/"):
            kind = path.rsplit("/", 1)[-1].lower()
            if kind not in ("apk", "apk-full", "ipa"):
                self.send_error(404)
                return
            payload, err = _download_upstream(kind)
            if payload is None:
                self.send_json(502, {"ok": False, "error": err})
                return
            ctype = ("application/vnd.android.package-archive" if kind in ("apk", "apk-full")
                     else "application/octet-stream")
            try:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Connection", "close")
                self.send_cors_headers()
                self.end_headers()
                chunk_sz = 64 * 1024
                for off in range(0, len(payload), chunk_sz):
                    self.wfile.write(payload[off:off + chunk_sz])
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, socket.error):
                pass
            finally:
                self.close_connection = True
            return

        if path == "/api/online/phones":
            # 在线状态面板：主动扫本机所在 /24 网段探 45833，命中即算「此刻在线」。
            # 不依赖手机端广播，跨网段/手机切后台都能看见。
            force = query.get("refresh", ["0"])[0] == "1"
            try:
                devices = self.phone_cache.get(force=force)
            except Exception as e:
                devices = []
                print(f"[PhoneProbe] 扫描失败：{e}")

            for d in devices:
                d["lastSeen"] = d.get("lastSeen") or time.strftime("%Y-%m-%d %H:%M:%S")

            verified = [d for d in devices if d.get("verified")]
            pc_ip = self._resolve_request_pc_ip()
            cfg_now = gallery_settings.load_settings()
            receive_dir = str(cfg_now.get("receive_dir") or gallery_settings.default_receive_dir())
            pc_peer = {
                "deviceId": f"windows-{gallery_settings.get_host_id()}",
                "name": _resolve_host_name(),
                "model": "Windows PC",
                "ip": pc_ip,
                "port": self.server.server_port,
                "isPc": True,
                "lastSeenTs": time.time(),
                "receiveDir": receive_dir,
            }
            self.send_json(200, {
                "ok": True,
                "ip": pc_ip,
                "port": self.server.server_port,
                "scannedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
                "subnets": phone_sync.candidate_subnets(),
                "onlineCount": len(verified),
                "totalResponded": len(devices),
                "devices": devices,
                "pcPeer": pc_peer,
                "phonePort": phone_sync.PHONE_ALBUM_PORT,
                "ttlSeconds": phone_sync.DISCOVER_TTL,
            })
            return

        if path == "/api/online/cleanup-expired":
            # DSH-140: 显式触发到期作品清理接口
            cleaned = self.scanner.cleanup_expired_works()
            self.send_json(200, {
                "ok": True,
                "cleanedCount": len(cleaned),
                "cleanedWorks": cleaned,
                "timestamp": int(time.time() * 1000)
            })
            return

        if path == "/api/online/categories":
            route_timing = {"route": "categories"}
            force_refresh = query.get("refresh", ["0"])[0] == "1"
            # DSH-140: 聚合分类前快速巡检到期作品，防止已到期作品污染分类计数
            phase_started = time.perf_counter()
            try:
                self.scanner.schedule_expired_cleanup()
            except Exception as _ce:
                print(f"[DSH-140] categories 巡检异常: {_ce!r}")
            route_timing["cleanup_ms"] = _dsh157_elapsed_ms(phase_started)
            phase_started = time.perf_counter()
            works, scan_revision = self.scanner.scan_snapshot_throttled(force=force_refresh)
            route_timing["scan_ms"] = _dsh157_elapsed_ms(phase_started)

            # ⚡ 预热中放行（防止手机或看门狗抽检超时）
            with self.scanner._scan_state_lock:
                is_warming = self.scanner._scan_refreshing and not works
            if is_warming:
                self.send_json(200, {
                    "ok": True,
                    "categories": [],
                    "stages": [],
                    "total": 0,
                    "warming": True,
                    "scanRevision": scan_revision,
                }, timing=route_timing)
                return

            # ⚡ 预压缩线缆快照命中（0ms 极速下发）
            if not force_refresh:
                with self.scanner._scan_state_lock:
                    wire_raw = self.scanner._wire_cat_raw
                    wire_gz = self.scanner._wire_cat_gz
                    wire_rev = self.scanner._wire_revision
                if wire_rev == scan_revision and wire_raw is not None:
                    self.send_precompressed(wire_raw, wire_gz)
                    return

            phase_started = time.perf_counter()
            counts: Dict[str, int] = {}
            count_stage0 = 0
            count_stage1 = 0
            count_stage2 = 0
            for w in works:
                uc = w.get("useCount", 0)
                if uc == 0:
                    count_stage0 += 1
                elif uc == 1:
                    count_stage1 += 1
                else:
                    count_stage2 += 1
                dest = w.get("destination", "其他")
                counts[dest] = counts.get(dest, 0) + 1

            # 纯净分类聚合（严格 1:1 对齐本地 24 大货架目录，零 Emoji，纯净高雅）：
            # 1. 时令节日与特色专题优先置顶（中秋、国庆、中秋国庆、团建游戏）
            priority_topics = ["中秋", "国庆", "中秋国庆", "团建游戏"]
            categories = []
            seen_cats = set()
            if os.path.isdir(os.path.join(self.scanner.root, "GPT API")):
                categories.append({"name": "GPT API", "count": counts.get("GPT API", 0)})
                seen_cats.add("GPT API")
            for topic in priority_topics:
                if topic in counts and counts[topic] > 0:
                    categories.append({"name": topic, "count": counts[topic]})
                    seen_cats.add(topic)

            # 2. 其余目的地按作品数量倒序排列
            dest_categories = []
            for d, cnt in counts.items():
                if d in seen_cats or d in ("其他", ""):
                    continue
                if cnt > 0:
                    dest_categories.append({"name": d, "count": cnt})
                    seen_cats.add(d)
            dest_categories.sort(key=lambda c: (-c["count"], c["name"]))
            categories.extend(dest_categories)

            # 3. 兜底其它
            if "其他" in counts and counts["其他"] > 0:
                categories.append({"name": "其他", "count": counts["其他"]})

            if self.scanner.library_profile == "generic":
                categories = self.scanner.generic_category_entries(works, scan_revision)

            route_timing["aggregate_ms"] = _dsh157_elapsed_ms(phase_started)
            route_timing["source_count"] = len(works)
            route_timing["result_count"] = len(categories)

            count_sent = self.scanner.get_stage_works_count(self.scanner.STAGE1_FOLDER, force=force_refresh)
            count_garbage = self.scanner.get_stage_works_count(self.scanner.GARBAGE_FOLDER, force=force_refresh)
            stages = [
                {"name": "已发送", "count": count_sent},
                {"name": "已标记垃圾", "count": count_garbage},
            ]

            self.send_json(
                200,
                {"ok": True, "categories": categories, "stages": stages,
                 "recycle": {"sent": count_sent, "garbage": count_garbage},
                 "total": len(works), "scanRevision": scan_revision},
                timing=route_timing,
            )
            return

        if path == "/api/online/filter-options":
            works, scan_revision = self.scanner.scan_snapshot_throttled()
            season_counts: Dict[str, int] = {k: 0 for k in ("春季", "夏季", "秋季", "冬季", "四季通用")}
            flow_counts: Dict[str, int] = {k: 0 for k in ("精准流量团建", "泛流量游戏攻略")}
            generic = self.scanner.library_profile == "generic"
            if generic:
                season_counts.clear()
                flow_counts.clear()
            tag_counts: Dict[str, int] = {}
            month_counts: Dict[str, int] = {}
            sub_by_cat: Dict[str, Dict[str, int]] = {}
            rules = self.scanner._load_filter_rules() if generic else {"stripNumberPrefix": False, "dimensions": []}
            facet_counts: Dict[str, Dict[str, int]] = {d["key"]: {} for d in (rules.get("dimensions") or [])}
            for w in works:
                season = _normalize_season_label(w.get("season")) or ("" if generic else "四季通用")
                flow_type = w.get("flowType") or ("" if generic else "精准流量团建")
                if season:
                    season_counts[season] = season_counts.get(season, 0) + 1
                if flow_type:
                    flow_counts[flow_type] = flow_counts.get(flow_type, 0) + 1
                for t in w.get("tags") or []:
                    if t not in season_counts and t not in flow_counts:
                        tag_counts[t] = tag_counts.get(t, 0) + 1
                m_val = str(w.get("month") or "").strip()
                if m_val:
                    month_counts[m_val] = month_counts.get(m_val, 0) + 1
                sub_val = str(w.get("subCategory") or "").strip()
                if sub_val:
                    cat_key = str(w.get("destination") or "")
                    sub_bucket = sub_by_cat.setdefault(cat_key, {})
                    sub_bucket[sub_val] = sub_bucket.get(sub_val, 0) + 1
                w_facets = w.get("facets") or {}
                for d_key, bucket in facet_counts.items():
                    for fv in (w_facets.get(d_key) or []):
                        if fv:
                            bucket[fv] = bucket.get(fv, 0) + 1

            facet_defs = []
            for d in (rules.get("dimensions") or []):
                d_key = d["key"]
                bucket = facet_counts.get(d_key) or {}
                opts = [{"name": k, "count": v} for k, v in sorted(bucket.items(), key=lambda x: (-x[1], x[0]))]
                facet_defs.append({
                    "key": d_key,
                    "label": d.get("label") or d_key,
                    "multi": bool(d.get("multi", True)),
                    "options": opts,
                })

            self.send_json(200, {
                "ok": True,
                "seasons": [{"name": k, "count": season_counts.get(k, 0)} for k in (sorted(season_counts) if generic else ("春季", "夏季", "秋季", "冬季", "四季通用"))],
                "flowTypes": [{"name": k, "count": flow_counts.get(k, 0)} for k in (sorted(flow_counts) if generic else ("精准流量团建", "泛流量游戏攻略"))],
                "tags": [{"name": k, "count": v} for k, v in sorted(tag_counts.items(), key=lambda x: -x[1])[:20]],
                "months": [{"name": k, "count": v} for k, v in sorted(month_counts.items())],
                "subCategoriesByCategory": {
                    cat: [{"name": k, "count": v} for k, v in sorted(b.items(), key=lambda x: x[0])]
                    for cat, b in sorted(sub_by_cat.items())
                },
                "facetDefs": facet_defs,
                "stripNumberPrefix": bool(rules.get("stripNumberPrefix", True)),
                "total": len(works),
                "scanRevision": scan_revision,
            })
            return

        if path == "/api/online/works":
            route_timing = {"route": "works"}
            # DSH-140: 拉取作品列表前快速巡检到期作品，杜绝已到期僵尸作品滞留货架
            phase_started = time.perf_counter()
            try:
                self.scanner.schedule_expired_cleanup()
            except Exception as _we:
                print(f"[DSH-140] works 巡检异常: {_we!r}")
            route_timing["cleanup_ms"] = _dsh157_elapsed_ms(phase_started)
            phase_started = time.perf_counter()
            category = query.get("category", ["全部"])[0]
            search_query = query.get("query", [""])[0].strip().strip("\"'").strip().lower()
            is_path_search = ("\\" in search_query or "/" in search_query or ":" in search_query)
            if is_path_search:
                search_query = search_query.replace("/", "\\").rstrip("\\")
            force_refresh = query.get("refresh", ["0"])[0] == "1"
            # DSH-109：排序键 = default|time_asc|time_desc|name_asc|name_desc|size_desc|size_asc
            # 默认 default 保持 DSH-104 行为（useCount desc 已用置顶），向后兼容
            sort_key = query.get("sort", ["default"])[0]
            if sort_key not in SORT_KEYS:
                sort_key = "default"

            # 多选标签筛选参数（支持逗号分隔或多参数：seasons, flow_types, tags）
            seasons_raw = ",".join(query.get("seasons", []))
            target_seasons = {s.strip() for s in seasons_raw.split(",") if s.strip()}
            flow_raw = ",".join(query.get("flow_types", []) + query.get("flowTypes", []))
            target_flows = {f.strip() for f in flow_raw.split(",") if f.strip()}
            tags_raw = ",".join(query.get("tags", []))
            target_tags = {t.strip() for t in tags_raw.split(",") if t.strip()}

            route_timing["prepare_ms"] = _dsh157_elapsed_ms(phase_started)
            phase_started = time.perf_counter()
            works, scan_revision = self.scanner.scan_snapshot_throttled(force=force_refresh)
            route_timing["scan_ms"] = _dsh157_elapsed_ms(phase_started)
            phase_started = time.perf_counter()

            # ⚡ 预热中保护（冷启动时非阻塞返回，避免卡死客户端）
            with self.scanner._scan_state_lock:
                is_warming = self.scanner._scan_refreshing and not works
            if is_warming:
                self.send_json(200, {
                    "ok": True,
                    "category": category,
                    "total": 0,
                    "warming": True,
                    "scanRevision": scan_revision,
                    "works": [],
                }, timing=route_timing)
                return

            generic = self.scanner.library_profile == "generic"
            paged = generic and ("limit" in query or "cursor" in query)
            offset = 0
            if paged:
                limit = query.get("limit", ["50"])[0]
                if not re.fullmatch(r"[1-9][0-9]{0,2}", limit) or int(limit) > 200:
                    return self.send_json(400, {"ok": False, "code": "invalid_catalog_page_limit"})
                limit = int(limit)
                filters = {key: value for key, value in query.items() if key not in {"limit", "cursor", "refresh"}}
                selector = hashlib.sha256(json.dumps(filters, sort_keys=True).encode()).hexdigest()[:16]
                if "cursor" in query:
                    cursor = re.fullmatch(r"([0-9a-f]{16})\.([0-9]{1,12})\.([0-9]{1,12})\.([0-9a-f]{16})",
                                          query["cursor"][0])
                    if not cursor or cursor[4] != selector:
                        return self.send_json(400, {"ok": False, "code": "invalid_catalog_cursor"})
                    if cursor[1] != self.scanner.catalog_epoch or int(cursor[2]) != scan_revision:
                        return self.send_json(409, {"ok": False, "code": "catalog_snapshot_changed",
                                                    "scanRevision": scan_revision})
                    offset = int(cursor[3])

            tokens = [search_query] if is_path_search else (search_query.split() if search_query else [])

            # 手机打开在线相册（拉列表）也顺手回读一次本地分享次数
            if self.scanner.library_profile == "legacy":
                self._maybe_background_phone_sync(self.client_address[0] if self.client_address else "")

            # ⚡ 默认全量列表预压缩线缆快照命中（0ms 极速下发，跳过耗时的 JSON 序列化与 Gzip）
            is_default_all_req = (
                not paged
                and category in ("全部", "")
                and "categoryName" not in query
                and not tokens
                and not target_seasons
                and not target_flows
                and not target_tags
                and sort_key == "default"
                and not is_path_search
                and not force_refresh
            )
            if is_default_all_req:
                with self.scanner._scan_state_lock:
                    wire_raw = self.scanner._wire_works_raw
                    wire_gz = self.scanner._wire_works_gz
                    wire_rev = self.scanner._wire_revision
                if wire_rev == scan_revision and wire_raw is not None:
                    self.send_precompressed(wire_raw, wire_gz)
                    return

            filtered = []
            exact_category = query.get("categoryName", ["" if category == "全部" else category])[0]
            if not generic and category in ("已发送", "_已发送", "已使用", "回收站"):
                works = self.scanner.list_stage_works(self.scanner.STAGE1_FOLDER, "已发送1次", 1, force=force_refresh)

            for w in works:
                # 分类过滤（支持专题分类、游戏与地域分类，严格 1:1 匹配本地货架；若粘贴路径搜索则跨全部分类匹配）
                if generic:
                    if exact_category and w.get("destination") != exact_category and w.get("categoryRaw") != exact_category:
                        continue
                elif category and category != "全部" and category not in ("已发送", "_已发送", "已使用", "回收站") and not is_path_search:
                    clean_cat = category.replace("🌕", "").replace("🇨🇳", "").replace("🎮", "").replace("🏷️", "").strip()
                    # 游戏专题：客户端可能传「团建游戏」或「团建游戏成品」，
                    # 作品 shelf/destination 也可能是「团建游戏」或「团建游戏成品」，
                    # 双向前缀匹配，避免命名差异把整批作品过滤掉。
                    if clean_cat in ("游戏", "团建游戏") or clean_cat.startswith("团建游戏"):
                        _w_dest = w.get("destination") or ""
                        _w_shelf = w.get("shelf") or ""
                        _is_game = (
                            _w_dest in ("游戏", "团建游戏")
                            or _w_shelf in ("游戏", "团建游戏")
                            or _w_dest.startswith("团建游戏")
                            or _w_shelf.startswith("团建游戏")
                        )
                        if not _is_game:
                            continue
                    elif clean_cat == "待首发":
                        if w.get("useCount", 0) != 0:
                            continue
                    elif clean_cat in ("已发1次", "已发1"):
                        if w.get("useCount", 0) != 1:
                            continue
                    elif clean_cat in ("已发2次", "已发2", "已用满"):
                        if w.get("useCount", 0) < 2:
                            continue
                    else:
                        if (w.get("destination") != clean_cat and w.get("shelf") != clean_cat
                                and w.get("destination") != category and w.get("shelf") != category):
                            continue

                # 季节多选过滤
                if target_seasons:
                    w_season = _normalize_season_label(w.get("season")) or ("" if generic else "四季通用")
                    if w_season not in target_seasons:
                        continue

                # 流量类型多选过滤
                if target_flows:
                    w_flow = w.get("flowType") or ("" if generic else "精准流量团建")
                    if w_flow not in target_flows:
                        continue

                # 自定义标签多选过滤
                if target_tags:
                    w_tags = set(w.get("tags") or [])
                    if not target_tags.intersection(w_tags):
                        continue

                # 搜索关键词过滤（含标题、路径、ID、目录层级、月份、季节、流量类型、动态维度、标签与正文）
                if tokens:
                    facet_vals = " ".join(
                        v for vals in (w.get("facets") or {}).values() for v in (vals or [])
                    )
                    extra_meta = f"{w.get('title', '')} {w.get('rawTitle', '')} {w.get('categoryRaw', '')} {w.get('destination', '')} {w.get('subCategory', '')} {w.get('thirdCategory', '')} {w.get('month', '')} {facet_vals} {w.get('path', '')} {w.get('id', '')} {w.get('season', '')} {w.get('flowType', '')} {' '.join(w.get('tags') or [])}".lower()
                    text_blob = (extra_meta + " " + work_text_blob(w, with_title=False).lower())
                    if not all(token in text_blob for token in tokens):
                        continue

                filtered.append(w)

            # DSH-109 / DSH-178: keep active used works pinned, then order the
            # remaining filtered shelf by production time in the selected direction.
            sort_online_work_entries(filtered, sort_key, category)

            selected = filtered[offset:offset + limit] if paged else filtered
            response_data = {
                "ok": True,
                "category": category,
                "total": len(filtered),
                "scanRevision": scan_revision,
                "viewState": {} if generic else get_gallery_view_state(),
                # 剥离 searchBlob / slotGuard：两端客户端都不解析，47% 体积纯属白送
                "works": slim_works_for_wire(selected)
            }
            if paged:
                next_offset = offset + len(selected)
                response_data["nextCursor"] = (
                    f"{self.scanner.catalog_epoch}.{scan_revision}.{next_offset}.{selector}"
                    if next_offset < len(filtered) else None
                )
            route_timing["aggregate_ms"] = _dsh157_elapsed_ms(phase_started)
            route_timing["source_count"] = len(works)
            route_timing["result_count"] = len(filtered)
            self.send_json(200, response_data, timing=route_timing)
            return

        if path == "/api/online/changes":
            db = self._library_index()
            if query.get("sync", ["0"])[0] == "1" and self.scanner and self.scanner.root:
                db.sync_generic_root(Path(self.scanner.root))
            epoch = query.get("indexEpoch", [""])[0]
            try:
                since = int(query.get("sinceSequence", ["0"])[0])
                limit = int(query.get("limit", ["200"])[0])
            except ValueError:
                return self.send_json(400, {"ok": False, "error": "参数无效"})
            return self.send_json(200, {"ok": True, **db.get_changes(epoch, since, limit)})

        if path == "/api/online/work-assets":
            wid = query.get("id", [""])[0].strip()
            if not wid:
                return self.send_json(400, {"ok": False, "error": "缺少 workId"})
            try:
                offset = int(query.get("cursor", ["0"])[0])
                limit = int(query.get("limit", ["50"])[0])
            except ValueError:
                return self.send_json(400, {"ok": False, "error": "分页参数无效"})
            db = self._library_index()
            res = db.get_work_assets(wid, offset=offset, limit=limit)
            if res["total"] == 0 and self.scanner:
                work = self.scanner.get_work(wid)
                if work:
                    imgs = work.get("images") or []
                    slice_imgs = imgs[offset:offset + limit]
                    next_cur = offset + len(slice_imgs) if offset + len(slice_imgs) < len(imgs) else None
                    return self.send_json(200, {
                        "ok": True,
                        "workId": wid,
                        "total": len(imgs),
                        "offset": offset,
                        "nextCursor": next_cur,
                        "assets": [{"file_name": fn, "sort_index": offset + i} for i, fn in enumerate(slice_imgs)],
                    })
            return self.send_json(200, {"ok": True, **res})

        if path == "/api/online/compare-similarity":
            work_id = (query.get("id", [""])[0] or "").strip()
            work = self._resolve_online_work(work_id) if work_id else None
            if not work:
                return self.send_json(404, {"ok": False, "error": "作品不存在"})
            cache = getattr(type(self), "_t15_sim_cache", None)
            if cache is None:
                cache = {}
                type(self)._t15_sim_cache = cache
            ckey = (work.get("id"), work.get("contentVersion") or len(work.get("images") or []))
            if ckey in cache:
                return self.send_json(200, cache[ckey])
            import ai_image_editor
            imgs = list(work.get("images") or [])
            srcs = list(work.get("sourceImages") or [])
            pairs = []
            for idx, out_tok in enumerate(imgs):
                out_abs = self.scanner.resolve_image_for_work(work, out_tok)
                src_tok = srcs[idx] if idx < len(srcs) else ""
                src_abs = self.scanner.resolve_image_for_work(work, src_tok) if src_tok else None
                pairs.append((idx + 1, Path(src_abs) if src_abs else None, Path(out_abs) if out_abs else None))
            res = ai_image_editor.compute_work_similarity(pairs)
            res["workId"] = work.get("id")
            if len(cache) > 256:
                cache.clear()
            cache[ckey] = res
            return self.send_json(200, res)

        if path == "/api/online/ai-edit/presets":
            return self.send_json(200, self._ai_editor().get_presets())

        if path == "/api/online/ai-edit/session":
            work_id = (query.get("workId", [""])[0] or query.get("id", [""])[0] or "").strip()
            try:
                page_idx = max(1, int(query.get("page", ["1"])[0] or "1"))
            except ValueError:
                page_idx = 1
            work = self._resolve_online_work(work_id) if work_id else None
            if not work:
                return self.send_json(404, {"ok": False, "error": "作品不存在"})
            imgs = list(work.get("images") or [])
            if page_idx > len(imgs):
                return self.send_json(400, {"ok": False, "error": f"页码超出范围 P{page_idx}/{len(imgs)}"})
            out_abs = self.scanner.resolve_image_for_work(work, imgs[page_idx - 1])
            active_name = os.path.basename(out_abs) if out_abs else os.path.basename(imgs[page_idx - 1])
            sess = self._ai_editor().load_session(
                work.get("id") or work_id,
                page_idx,
                work_title=str(work.get("title") or work_id),
                active_file=active_name,
            )
            pub_cands = {k: {ck: cv for ck, cv in v.items() if ck != "stagingPath"} for k, v in (sess.get("candidates") or {}).items()}
            safe_sess = {**sess, "candidates": pub_cands, "ok": True, "totalPages": len(imgs)}
            return self.send_json(200, safe_sess)

        if path == "/api/online/ai-edit/task":
            task_id = (query.get("taskId", [""])[0] or "").strip()
            task = self._ai_editor().get_task_status(task_id) if task_id else None
            if not task:
                return self.send_json(404, {"ok": False, "error": "任务不存在或已重启清理"})
            return self.send_json(200, task)

        if path == "/api/online/ai-edit/candidate":
            sess_id = (query.get("sessionId", [""])[0] or "").strip()
            cand_id = (query.get("candidateId", [""])[0] or "").strip()
            cp = self._ai_editor().get_candidate_path(sess_id, cand_id)
            if not cp or not cp.is_file():
                return self.send_json(404, {"ok": False, "error": "候选图不存在"})
            data = cp.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/online/recycle":
            # 在线回收站：顶部两个 Tab —— 已使用（_已发送 / _HR已发送）/ 已标记垃圾（_垃圾作品样本 / _HR垃圾作品样本）
            tab_raw = (query.get("tab", ["sent"])[0] or "sent").strip().lower()
            scope_raw = (query.get("scope", [""])[0] or query.get("category", [""])[0] or "").strip().lower()
            is_hr_scope = scope_raw in ("hr", "hr_data", "行政hr", "hr资料")
            is_garbage = tab_raw in ("garbage", "trash", "已标记垃圾", "垃圾")
            force = query.get("refresh", ["0"])[0] == "1"

            if is_hr_scope:
                sent_f = HR_SENT_FOLDER
                trash_f = HR_GARBAGE_FOLDER
            else:
                sent_f = self.scanner.STAGE1_FOLDER
                trash_f = self.scanner.GARBAGE_FOLDER

            if is_garbage:
                folder, stage, base_count = trash_f, "已废弃-垃圾", 0
                tab, label = "garbage", ("HR已标记垃圾" if is_hr_scope else "已标记垃圾")
            else:
                folder, stage, base_count = sent_f, "已发送1次", 1
                tab, label = "sent", ("HR已使用" if is_hr_scope else "已使用")

            works = self.scanner.list_stage_works(folder, stage, base_count, force=force)
            for w in works:
                w["garbage"] = read_garbage_meta(w.get("path", ""))

            # 另一个 Tab 也列一遍（垃圾库很小，代价可忽略），
            # 让两个 Tab 的角标数字与各自列表的 total 严格一致。
            if is_garbage:
                other_works = self.scanner.list_stage_works(sent_f, "已发送1次", 1, force=force)
                counts = {"sent": len(other_works), "garbage": len(works)}
            else:
                other_works = self.scanner.list_stage_works(trash_f, "已废弃-垃圾", 0, force=force)
                counts = {"sent": len(works), "garbage": len(other_works)}

            self.send_json(200, {
                "ok": True,
                "tab": tab,
                "scope": ("hr" if is_hr_scope else "regular"),
                "label": label,
                "folder": folder,
                "total": len(works),
                "counts": counts,
                # 同 /api/online/works：剥离客户端不解析的重字段
                "works": slim_works_for_wire(works),
                "refreshed": force,
            })
            return

        if path == "/api/online/video":
            work_id = query.get("id", [""])[0]
            cover_name = (query.get("cover", [""])[0] or "").strip()
            work = self.scanner.get_work(work_id) if work_id else None
            name = work.get("videoFilename") if work else None
            if not name:
                self.send_error(404, "Video not found")
                return
            video_path = os.path.join(work["path"], name)
            generic = self.scanner.library_profile == "generic"
            if os.path.islink(video_path) or (generic and not self.scanner._generic_file_path(
                    os.path.relpath(video_path, self.scanner.root), frozenset({".mp4"}))):
                self.send_error(404, "Video not found")
                return
            cover_injected = False
            serve_path = video_path
            if cover_name:
                valid_cover = (
                    os.path.basename(cover_name) == cover_name
                    and ".." not in cover_name
                    and not any(ch in cover_name for ch in ("/", "\\", ":", "\0"))
                    and cover_name.lower().endswith(_VIDEO_COVER_EXTS)
                )
                if valid_cover:
                    cover_path = os.path.join(work["path"], cover_name)
                    if (
                        os.path.isfile(cover_path)
                        and not os.path.islink(cover_path)
                        and (not generic or self.scanner._generic_file_path(
                            os.path.relpath(cover_path, self.scanner.root), frozenset(_VIDEO_COVER_EXTS)))
                    ):
                        serve_path, cover_injected = _build_cover_prepended_video(video_path, cover_path, work_id)
            try:
                stream = open(serve_path, "rb")
            except OSError:
                self.send_error(404, "Video not found")
                return
            with stream:
                from email.utils import formatdate
                st = os.fstat(stream.fileno())
                total_size = st.st_size
                mtime_ns = getattr(st, "st_mtime_ns", int(st.st_mtime * 1_000_000_000))
                etag = f'"{mtime_ns}-{total_size}"'
                last_mod = formatdate(st.st_mtime, usegmt=True)

                range_hdr = (self.headers.get("Range") or "").strip()
                inm = (self.headers.get("If-None-Match") or "").strip()
                if inm and not range_hdr:
                    tokens = [t.strip() for t in inm.split(",") if t.strip()]
                    matched = any(t == "*" or t.removeprefix("W/").strip() == etag for t in tokens)
                    if matched:
                        self.send_response(304)
                        self.send_header("ETag", etag)
                        self.send_header("Last-Modified", last_mod)
                        self.send_header("Cache-Control", "no-cache, must-revalidate")
                        self.end_headers()
                        return

                if_range = (self.headers.get("If-Range") or "").strip()
                allow_range = (not if_range) or (if_range == etag) or (if_range == last_mod)

                start, end = 0, max(0, total_size - 1)
                is_partial = False
                if allow_range and range_hdr.startswith("bytes=") and total_size > 0:
                    spec = range_hdr[6:].split(",", 1)[0].strip()
                    if "-" in spec:
                        s_part, e_part = spec.split("-", 1)
                        try:
                            if s_part.strip() == "" and e_part.strip() != "":
                                suffix = int(e_part.strip())
                                start = max(0, total_size - suffix)
                                end = total_size - 1
                            else:
                                start = int(s_part.strip()) if s_part.strip() else 0
                                end = int(e_part.strip()) if e_part.strip() else total_size - 1
                            if 0 <= start <= end < total_size:
                                is_partial = True
                            else:
                                self.send_response(416)
                                self.send_header("Content-Range", f"bytes */{total_size}")
                                self.send_header("ETag", etag)
                                self.send_header("Last-Modified", last_mod)
                                self.end_headers()
                                return
                        except ValueError:
                            is_partial = False
                length = (end - start + 1) if total_size > 0 else 0
                self.send_response(206 if is_partial else 200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("X-Video-Cover-Injected", "1" if cover_injected else "0")
                self.send_header("ETag", etag)
                self.send_header("Last-Modified", last_mod)
                if is_partial:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
                self.send_header("Content-Length", str(length))
                self.send_header("Cache-Control", "no-cache, must-revalidate")
                self.end_headers()
                try:
                    stream.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = stream.read(min(256 * 1024, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            return

        if path == "/api/online/live-video":
            work_id = query.get("id", [""])[0] or query.get("workId", [""])[0]
            file_name = query.get("file", [""])[0] or query.get("path", [""])[0]
            prefer_fmt = query.get("format", [""])[0].strip().lower()
            auto_live = query.get("auto_live", ["0"])[0].strip() == "1"
            norm_f = file_name.replace("\\", "/")
            if (
                not work_id or not file_name or "\0" in file_name
                or norm_f.startswith("/") or (len(norm_f) >= 2 and norm_f[1] == ":")
                or ".." in norm_f.split("/")
            ):
                self.send_error(404, "Live video not found")
                return
            work = self.scanner.get_work(work_id) or self.scanner.resolve_stage_work(work_id)
            if not work:
                self.send_error(404, "Live video not found")
                return
            entry = self._find_live_source_entry(work, "", file_name, "")
            cand = ""
            synthesized = False
            if entry:
                cand = (entry.get("mp4") or entry.get("mov")) if prefer_fmt == "mp4" else (entry.get("mov") or entry.get("mp4"))
                if cand:
                    work_real = os.path.realpath(work["path"])
                    cand_real = os.path.realpath(cand)
                    if os.path.islink(cand) or not os.path.isfile(cand_real) or not cand_real.startswith(work_real + os.sep):
                        cand = ""
                    else:
                        cand = cand_real
            elif auto_live and motion_photo is not None:
                img_abs = self._resolve_safe_work_image(work, file_name)
                if img_abs:
                    try:
                        synth = motion_photo.synthesize_live_pair(img_abs, _resolve_live_query_config(query))
                        cand = synth["apple_mov"]
                        synthesized = True
                    except Exception as _lve:
                        print(f"[AutoLive] 合成伴生 MOV 失败 ({os.path.basename(img_abs)}): {_lve!r}")
                        cand = ""
            if not cand or not os.path.isfile(cand):
                self.send_error(404, "Live video not found")
                return
            try:
                stream = open(cand, "rb")
            except OSError:
                self.send_error(404, "Live video not found")
                return
            ctype = "video/mp4" if cand.lower().endswith(".mp4") else "video/quicktime"
            with stream:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(os.fstat(stream.fileno()).st_size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                if synthesized:
                    self.send_header("X-Live-Synthesized", "1")
                self.send_cors_headers()
                self.end_headers()
                try:
                    shutil.copyfileobj(stream, self.wfile, 256 * 1024)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            return

        if path == "/api/online/image":
            work_id = query.get("id", [""])[0] or query.get("workId", [""])[0]
            file_name = query.get("file", [""])[0]
            raw_path = query.get("path", [""])[0]
            thumb = query.get("thumb", ["0"])[0] == "1"
            target_work = None
            # DSH-186：大图查看缩放图。客户端传 w=1600 之类，服务端按需缩放（远小于原图）
            try:
                scaled_w = int(query.get("w", ["0"])[0] or 0)
            except Exception:
                scaled_w = 0

            img_path = ""
            if work_id.startswith("__local_ai__:") and file_name:
                target_work = self._resolve_online_work(work_id)
                img_path = self.scanner.resolve_image_for_work(target_work, file_name) or ""
            elif self.scanner.library_profile == "generic" and (work_id and file_name):
                target_work = self.scanner.get_work(work_id)
                if not target_work and self.scanner.enable_legacy_writes:
                    target_work = self.scanner.resolve_stage_work(work_id)
                img_path = self.scanner.resolve_image_for_work(target_work, file_name) or ""
            elif work_id and file_name:
                # 严格物理隔离：有 work_id 时，必须且只能在目标作品范围内解析
                target_work = self.scanner.get_work(work_id)
                if not target_work:
                    target_work = self.scanner.resolve_stage_work(work_id)

                if target_work:
                    if file_name.startswith("__src__:"):
                        img_path = self.scanner.resolve_image_for_work(target_work, file_name) or ""
                    else:
                        bn = file_name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
                        bn_cands = [bn] + ([bn.replace(" ", "+")] if " " in bn else [])
                        for cand_bn in bn_cands:
                            direct_p = os.path.join(target_work["path"], cand_bn)
                            if os.path.isfile(direct_p):
                                img_path = direct_p
                                break
                        if not img_path:
                            img_path = self.scanner.resolve_image_for_work(target_work, file_name) or ""
                            if not img_path and " " in file_name:
                                img_path = self.scanner.resolve_image_for_work(target_work, file_name.replace(" ", "+")) or ""

                if not img_path and "__link_" in work_id:
                    base_id = work_id.split("__link_")[0]
                    base_work = self.scanner.get_work(base_id) or self.scanner.resolve_stage_work(base_id)
                    if base_work:
                        img_path = self.scanner.resolve_image_for_work(base_work, file_name) or ""

                # 兜底：若目标作品解析未中，尝试在 file_name 中反查
                if not img_path:
                    resolved = self.scanner.resolve_image_path(file_name)
                    # 绝对铁律：解析出的路径必须属于目标作品，严禁返回其他作品图片
                    if resolved and target_work and target_work.get("path"):
                        tw_p = os.path.realpath(target_work["path"])
                        res_p = os.path.realpath(resolved)
                        if res_p.startswith(tw_p):
                            img_path = resolved
                    elif resolved and work_id in resolved:
                        img_path = resolved

                if not img_path:
                    # 触发一次索引重建尝试再次带 work_id 寻找
                    self.scanner.image_name_index(rebuild=True)
                    if target_work:
                        img_path = self.scanner.resolve_image_for_work(target_work, file_name) or ""
                    if not img_path:
                        print(f"[Image] !! 严防串图拦截：作品 [{work_id}] 找不到对应图片 [{file_name}]，坚决不降级为全库随机图片！")
            elif raw_path:
                img_path = self.scanner.resolve_image_path(raw_path) or ""
                if not img_path and self.scanner.library_profile == "legacy":
                    self.scanner.image_name_index(rebuild=True)
                    img_path = self.scanner.resolve_image_path(raw_path) or ""
            else:
                self.send_error(400, "Missing id+file or path")
                return

            if self.scanner.library_profile == "generic" and not img_path:
                self.send_error(404, "Image file not found")
                return

            if img_path and not os.path.isfile(img_path):
                # 【2026-11-11 P0-1 b】短瞬态重试：防止 Windows 独占锁/杀软扫描/原子 rename 导致的微秒级 isfile 假阴性
                for _ in range(3):
                    time.sleep(0.05)
                    if os.path.isfile(img_path):
                        break

            if self.scanner.library_profile == "legacy" and (not img_path or not os.path.isfile(img_path)):
                # 【2026-11-11 P0】竞态兜底：作品目录正被并行写入时，
                # resolved 可能正确但 isfile 瞬时为假、或作品暂时不在索引里。
                # 强制重扫一次后重解析，避免手机端直接拿到 404。
                try:
                    if self.scanner.rescan_once("image_miss"):
                        tw = ((self.scanner.get_work(work_id)
                               or self.scanner.resolve_stage_work(work_id))
                              if work_id else None)
                        if tw and file_name:
                            bn2 = file_name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
                            p2 = os.path.join(tw["path"], bn2)
                            if os.path.isfile(p2):
                                img_path = p2
                            else:
                                img_path = (self.scanner.resolve_image_for_work(tw, file_name)
                                            or self.scanner.resolve_image_path(file_name)
                                            or img_path)
                        elif raw_path:
                            img_path = self.scanner.resolve_image_path(raw_path) or img_path
                        if img_path and not os.path.isfile(img_path):
                            for _ in range(3):
                                time.sleep(0.05)
                                if os.path.isfile(img_path):
                                    break
                except Exception as _re:
                    try:
                        print("[Warn] 图片兜底重解析失败: %r" % (_re,))
                    except Exception:
                        pass
                # DSH-201：以前 404 只有 traceback，没有「谁要哪张」的记录，
                # 516 次 not found 完全无法归因。把请求参数原样打出来。
                try:
                    print(
                        f"[Image-404] ip={self.client_address[0]} id={work_id!r} file={file_name!r}"
                        f" path={raw_path!r} thumb={int(thumb)} resolved={img_path!r}"
                    )
                except Exception:
                    pass
                self.send_error(404, "Image file not found")
                return

            try:
                mtime = os.path.getmtime(img_path)
            except Exception:
                mtime = 0

            data = None
            mime = "image/jpeg"
            degraded = False
            live_format_header = ""
            live_synth_header = ""

            if thumb:
                # DSH-194：缩略图支持 w 按需缩放（64..320 夹紧）。手机端卡片缩略图
                # 实际显示长边仅 ~112dp（2x 屏 224px），固定发 320px 会多传约 2 倍字节，
                # 客户端解码耗时/显存/纹理上传同步放大（实测加载更多场景掉帧 5.26%、
                # Slow bitmap uploads 167）。旧客户端不传 w → 维持 320 原行为。
                if 0 < scaled_w < 320:
                    data = build_scaled_image_bytes(img_path, mtime, max(64, scaled_w))
                else:
                    data = build_thumbnail_bytes(img_path, mtime)
                if data is None:
                    # 本机无法生成缩略图（通常是 Pillow 缺失）：显式降级为原图 + 明确标记，
                    # 客户端与运维都能一眼看出「缩略图链路挂了」，不会再静默发几 MB 原图。
                    degraded = True
                    print(f"[Thumb] !! 缩略图不可用，已降级返回原图：{img_path}")
            elif scaled_w > 0:
                # DSH-186：缩放预览图。生成失败降级原图（不静默，打印 + X-Scaled 头标记）。
                data = build_scaled_image_bytes(img_path, mtime, scaled_w)
                if data is None:
                    degraded = True
                    print(f"[Scaled] !! 缩放图不可用，已降级返回原图：{img_path}")

            if data is None and not thumb and scaled_w == 0:
                live_mode = query.get("live", [""])[0].strip().lower()
                auto_live = query.get("auto_live", ["0"])[0].strip() == "1"
                ua = (self.headers.get("User-Agent") or "").lower()
                client_platform = (self.headers.get("X-Client-Platform") or "").strip().lower()
                wants_motion = (live_mode == "motion") or (
                    live_mode != "raw" and (client_platform == "android" or "dalvik" in ua or "android" in ua)
                )
                if motion_photo is not None:
                    live_entry = self._find_live_source_entry(target_work, img_path, file_name, raw_path)
                    if live_entry:
                        if wants_motion:
                            if live_entry.get("embedded"):
                                live_format_header = "motion-photo"
                            else:
                                vid_src = live_entry.get("mp4") or live_entry.get("mov") or ""
                                if vid_src and os.path.isfile(vid_src) and not os.path.islink(vid_src):
                                    try:
                                        data = motion_photo.get_or_build_motion_photo_bytes(img_path, vid_src)
                                        mime = "image/jpeg"
                                        live_format_header = "motion-photo"
                                    except Exception as _lpe:
                                        print(f"[LivePhoto] Motion Photo 封包降级返回原图 ({os.path.basename(img_path)}): {_lpe!r}")
                                        data = None
                    elif auto_live:
                        try:
                            synth = motion_photo.synthesize_live_pair(img_path, _resolve_live_query_config(query))
                            out_key = "motion_jpg" if wants_motion else "apple_jpg"
                            with open(synth[out_key], "rb") as fp:
                                data = fp.read()
                            mime = "image/jpeg"
                            live_synth_header = "1"
                            if wants_motion:
                                live_format_header = "motion-photo"
                        except Exception as _ale:
                            print(f"[AutoLive] 合成实况图降级返回原图 ({os.path.basename(img_path)}): {_ale!r}")
                            data = None

            if data is None:
                try:
                    with open(img_path, "rb") as fp:
                        data = fp.read()
                    mime = "image/jpeg" if img_path.lower().endswith((".jpg", ".jpeg")) else "image/png"
                except Exception:
                    self.send_error(500, "Failed to read image")
                    return

            # DSH-190：图片请求遥测（只记非缩略图，避免刷屏）。一眼看出客户端到底
            # 拉的是原图还是 w=1600 缩放图 —— 不用再靠猜。
            if not thumb:
                try:
                    print(f"[Image-bytes] file={os.path.basename(img_path)} w={scaled_w} bytes={len(data)} degraded={degraded}")
                except Exception:
                    pass
            # DSH-201：原图拉取「卡住/失败」一直查不清，因为这里只记了字节数、没记
            # 谁拉的、发完没有、用了多久。补一条结构化疗测：手机端一次拉取失败后，
            # 直接用 MB/s 判断是「链路本来就慢」还是「服务端发到一半被客户端掐断」。
            serve_t0 = time.time()
            sent_bytes = 0
            serve_ok = True
            try:
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache, must-revalidate")
                self.send_header("Connection", "close")
                if thumb:
                    # 健康标记：手机端可据此提示「电脑端缩略图未启用」；X-Thumb-Fallback=1 表示发的是原图
                    thumb_mark = "fallback" if degraded else "ok"
                    if 0 < scaled_w < 320:
                        thumb_mark += f";w={max(64, scaled_w)}"
                    self.send_header("X-Thumb", thumb_mark)
                if scaled_w > 0:
                    # DSH-186：标记本次发的是缩放图还是降级原图，便于客户端/运维核对
                    self.send_header("X-Scaled", ("fallback" if degraded else "ok") + f";w={scaled_w}")
                if live_format_header:
                    self.send_header("X-Live-Format", live_format_header)
                if live_synth_header:
                    self.send_header("X-Live-Synthesized", live_synth_header)
                self.send_cors_headers()
                self.end_headers()
                self.wfile.write(data)
                sent_bytes = len(data)
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, socket.error):
                # 客户端中途掐断：记成 aborted，并留下已经发出去多少 —— 这就是
                # 「手机显示卡住」的现场证据（发到 40% 被掐 vs 根本没开始发）。
                serve_ok = False
            finally:
                self.close_connection = True
                if not thumb:
                    try:
                        dt = max(time.time() - serve_t0, 1e-6)
                        mb = len(data) / 1048576.0
                        if sent_bytes > 0 and (self.managed is not None or self.bridge is not None):
                            _get_active_transfer_stats_store().record(
                                "lan",
                                bytes_count=sent_bytes,
                                objects=1,
                                success=serve_ok,
                                duration_ms=int(dt * 1000),
                            )
                        print(
                            f"[Image-serve] ip={self.client_address[0]} file={os.path.basename(img_path)}"
                            f" bytes={len(data)} sent={sent_bytes} ms={int(dt*1000)}"
                            f" MBps={mb/dt:.2f} ok={1 if serve_ok else 0}"
                        )
                    except Exception:
                        pass
            return

        # ===== 已授权设备白名单列表（GET · share.html 用）=====
        if path == "/api/online/authorized-devices":
            return self._handle_authorized_devices_get(query)

        # ===== 静态资源：share.html / live_studio.html =====
        if path == "/share.html" or path == "/share":
            return self._handle_static_html("share.html")

        if path == "/live-studio" or path == "/live-studio.html":
            return self._handle_static_html("live_studio.html")

        self.send_error(404, "Not Found")

    def _move_work_to_stage1(self, target_work: Dict[str, Any], device_name: str, action_type: str = "dispatched", target_folder: Optional[str] = None) -> Tuple[bool, str, str]:
        return self.scanner.move_work_to_stage1(target_work, device_name, action_type, target_folder=target_folder)

    def _move_work_to_stage0(self, target_work: Dict[str, Any]) -> Tuple[bool, str, str]:
        """把作品从「_已发送」或「_HR已发送」移回待发货架 ——「重置使用状态」的另一半。

        【2026-09-21 修复】此前 /api/online/reset-work 只把 useCount 归零、**不移动目录**，
        结果作品永远挂在「已使用」Tab，主页「全部」里也找不到它，与提示语
        「重置为待首发状态」不符。失败不致命：调用方仍返回「计数已归零」。
        【2026-11-17 规则】HR 成品重置时优先放回 行政HR成品 目录。
        """
        src_path = target_work["path"]
        folder_name = os.path.basename(src_path)
        work_id = target_work.get("id", "")
        root_dir = self.scanner.root

        # 优先反查原始归属目录（如 安吉成品、莫干山成品、作品集_xxx 等）
        dest_base = None
        home = self._original_parent_dir(work_id)
        if home and os.path.isdir(home) and self._is_valid_restore_parent(home):
            dest_base = home
        if not dest_base:
            if is_hr_work(target_work):
                for hr_c in ("行政HR成品", "HR资料成品"):
                    p = os.path.join(root_dir, hr_c)
                    if os.path.isdir(p):
                        dest_base = p
                        break
            if not dest_base:
                dest_base = self._find_target_shelf_dir(target_work.get("destination", ""), folder_name)

        os.makedirs(dest_base, exist_ok=True)

        target_dest = os.path.join(dest_base, folder_name)
        if os.path.abspath(target_dest) == os.path.abspath(src_path):
            return True, src_path, f"作品已位于「{os.path.basename(dest_base)}」"
        if os.path.exists(target_dest):
            ts_suffix = time.strftime("%Y%m%d_%H%M%S")
            target_dest = os.path.join(dest_base, f"{folder_name}_{ts_suffix}")

        move_err = None
        for _attempt in range(3):
            try:
                shutil.move(src_path, target_dest)
                move_err = None
                break
            except Exception as e:
                move_err = e
                time.sleep(0.3)

        if move_err is not None:
            try:
                shutil.copytree(src_path, target_dest, dirs_exist_ok=True)
                shutil.rmtree(src_path, ignore_errors=True)
                move_err = None
            except Exception as e2:
                move_err = e2

        if move_err is not None:
            return False, src_path, f"物理移动失败: {str(move_err)}"

        target_work["path"] = target_dest
        self.scanner._moved_works[work_id] = target_work

        log_portfolio_move(root_dir, "(重置按钮)", work_id, src_path, target_dest, 0, "reset_to_stage0")

        shelf_name = os.path.basename(dest_base)
        return True, target_dest, f"已移回待发货架「{shelf_name}」"

    def _work_has_been_used(self, work: Dict[str, Any]) -> bool:
        """薄包装：真正的判据在模块级 `work_has_been_used()`（与 WorkScanner 共用）。"""
        return work_has_been_used(work)

    def _move_work_to_garbage(self, target_work: Dict[str, Any], device_name: str, remark: str = "", target_folder: Optional[str] = None) -> Tuple[bool, str, str]:
        """
        未发送作品的人工判定删除：物理移入垃圾样本库（普通成品 -> `_垃圾作品样本`；HR 成品 -> `_HR垃圾作品样本`），
        并在元数据（manifest.json + quality_tag.json）永久标记为垃圾，全渠道分发引擎硬拦截。
        """
        src_path = target_work["path"]
        folder_name = os.path.basename(src_path)
        work_id = target_work.get("id", "")
        remark = (remark or "").strip()
        ts = time.strftime("%Y-%m-%d %H:%M:%S")

        root_dir = self.scanner.root
        dest_folder = target_folder or (HR_GARBAGE_FOLDER if is_hr_work(target_work) else "_垃圾作品样本")
        dest_base = os.path.join(root_dir, dest_folder)
        os.makedirs(dest_base, exist_ok=True)

        target_dest = os.path.join(dest_base, folder_name)
        if os.path.exists(target_dest) and os.path.abspath(target_dest) != os.path.abspath(src_path):
            ts_suffix = time.strftime("%Y%m%d_%H%M%S")
            target_dest = os.path.join(dest_base, f"{folder_name}_{ts_suffix}")

        if os.path.abspath(target_dest) == os.path.abspath(src_path):
            return True, target_dest, f"作品已位于垃圾样本库「{dest_folder}」"

        move_err = None
        for attempt in range(3):
            try:
                shutil.move(src_path, target_dest)
                move_err = None
                break
            except Exception as e:
                move_err = e
                time.sleep(0.3)

        if move_err is not None:
            try:
                shutil.copytree(src_path, target_dest, dirs_exist_ok=True)
                shutil.rmtree(src_path, ignore_errors=True)
                move_err = None
            except Exception as e2:
                move_err = e2

        if move_err is not None:
            return False, "", f"物理移动失败: {str(move_err)}"

        is_hr = is_hr_work(target_work)
        orig_dest = str(target_work.get("destination") or "")
        # 1) quality_tag.json：全渠道硬拦截标记
        try:
            quality = {
                "usable_for_wechat": False,
                "usable_for_other_platforms": False,
                "garbage": True,
                "garbage_remark": remark,
                "marked_by": device_name,
                "marked_at": ts,
                "source_stage": f"{target_work.get('stage', '未发送')}（手机端在线相册人工判定删除）",
                "is_hr": is_hr,
                "original_path": src_path,
                "original_work_id": work_id,
                "original_destination": orig_dest,
            }
            quality_file = os.path.join(target_dest, "quality_tag.json")
            atomic_write_json(quality_file, quality, ensure_ascii=False, indent=2)
        except Exception:
            pass

        # 2) manifest.json：写入 garbage 块
        try:
            manifest_file = os.path.join(target_dest, "manifest.json")
            if os.path.exists(manifest_file):
                with open(manifest_file, "r", encoding="utf-8-sig") as fp:
                    manifest = json.load(fp)
                manifest["garbage"] = {
                    "marked": True,
                    "remark": remark,
                    "markedBy": device_name,
                    "markedAt": ts,
                    "isHr": is_hr,
                    "originalPath": src_path,
                    "originalWorkId": work_id,
                    "originalDestination": orig_dest,
                }
                atomic_write_json(manifest_file, manifest, ensure_ascii=False, indent=2)
        except Exception:
            pass

        target_work["path"] = target_dest
        target_work["folder"] = dest_folder
        target_work["originalWorkId"] = work_id
        self.scanner._moved_works[work_id] = target_work
        self.scanner._moved_works[folder_name] = target_work
        self.scanner.invalidate_stage_cache()

        log_portfolio_move(root_dir, device_name, work_id, src_path, target_dest, 0, "garbage_delete", remark)

        msg = f"已移入垃圾样本库「{dest_folder}」并在元数据标记为垃圾"
        if remark:
            msg += f"（备注：{remark}）"
        return True, target_dest, msg

    def _delete_single_image(self, target_work: Dict[str, Any], image_name: str, device_name: str = "") -> Tuple[bool, str, List[str]]:
        """
        DSH-141: 预览界面直接删除单张图片
        - 安全移入 _垃圾作品样本（或 _HR垃圾作品样本）/_deleted_images/{work_id}/{image_name}（零丢失可恢复）
        - 联动清理缓存 (%TEMP%/gallery_thumb_cache)
        - 联动更新 manifest.json
        - 保证作品至少保留 1 张图（最后 1 张图拦截提醒整套删除）
        """
        src_path = target_work["path"]
        real_dir = os.path.realpath(src_path)
        work_id = target_work.get("id", "")
        raw_rel = str(image_name or "").strip().replace("\\", "/")
        img_name = os.path.basename(raw_rel).strip()

        file_path = None
        resolved_cand = self.scanner.resolve_image_for_work(target_work, raw_rel)
        if resolved_cand and os.path.isfile(resolved_cand):
            cand_real = os.path.realpath(resolved_cand)
            if os.path.commonpath([real_dir, cand_real]) == real_dir:
                file_path = cand_real
                img_name = os.path.basename(cand_real)

        if not file_path:
            direct_cand = os.path.join(real_dir, img_name)
            if os.path.isfile(direct_cand):
                file_path = os.path.realpath(direct_cand)
            else:
                for f in os.listdir(real_dir):
                    if f.lower() == img_name.lower() and os.path.isfile(os.path.join(real_dir, f)):
                        file_path = os.path.realpath(os.path.join(real_dir, f))
                        img_name = f
                        break

        if not file_path or not os.path.isfile(file_path):
            self.scanner.scan(force=True)
            refreshed = self.scanner.get_work(work_id)
            actual_images = refreshed.get("images", []) if refreshed else target_work.get("images", [])
            return False, f"图片文件 {img_name or raw_rel} 不存在（已同步最新列表）", actual_images

        current_images = [img for img in target_work.get("images", [])]
        if len(current_images) <= 1:
            return False, "作品至少需保留 1 张图片，如需整套下架请直接点击删除作品", current_images

        # 1. 物理备份移入 对应垃圾样本库/_deleted_images/ (零丢失)
        root_dir = self.scanner.root
        dest_folder = HR_GARBAGE_FOLDER if is_hr_work(target_work) else "_垃圾作品样本"
        trash_dir = os.path.join(root_dir, dest_folder, "_deleted_images", work_id)
        os.makedirs(trash_dir, exist_ok=True)
        dest_img_path = os.path.join(trash_dir, f"{time.strftime('%Y%m%d_%H%M%S')}_{img_name}")
        try:
            shutil.move(file_path, dest_img_path)
        except Exception as e:
            return False, f"删除图片失败: {e}", current_images

        # 2. 清理临时缩略图和预览图缓存
        try:
            thumb_cache_dir = os.path.join(tempfile.gettempdir(), "gallery_thumb_cache")
            if os.path.isdir(thumb_cache_dir):
                for cf in os.listdir(thumb_cache_dir):
                    if img_name in cf or work_id in cf:
                        try:
                            os.remove(os.path.join(thumb_cache_dir, cf))
                        except Exception:
                            pass
        except Exception:
            pass

        # 3. 联动更新 manifest.json
        manifest_path = os.path.join(real_dir, "manifest.json")
        if os.path.exists(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8-sig") as fp:
                    mdata = json.load(fp)
                if "images" in mdata and isinstance(mdata["images"], list):
                    new_m_imgs = []
                    for item in mdata["images"]:
                        if isinstance(item, dict):
                            fname = item.get("filename", "")
                            if fname != img_name:
                                new_m_imgs.append(item)
                        elif isinstance(item, str):
                            if os.path.basename(item) != img_name:
                                new_m_imgs.append(item)
                    mdata["images"] = new_m_imgs
                    mdata["image_count"] = len(new_m_imgs)
                atomic_write_json(manifest_path, mdata, ensure_ascii=False, indent=2)
            except Exception as _me:
                print(f"[Warn] 更新 manifest.json 失败: {_me}")

        # 4. 内存原地更新图片列表并触发后台异步对账（秒回不阻塞）
        remaining_images = [
            img for img in current_images
            if os.path.basename(str(img).replace("\\", "/")) != img_name and img != img_name
        ]
        target_work["images"] = list(remaining_images)
        target_work["imageCount"] = len(remaining_images)
        self.scanner.apply_work_mutation_in_memory(
            work_id,
            lambda w: w.update({
                "images": list(remaining_images),
                "imageCount": len(remaining_images),
            }),
            match_source_path=real_dir,
            clear_stage_cache=False,
            schedule_bg_scan=True,
        )

        return True, f"已成功删除图片 {img_name}", remaining_images

    def _find_target_shelf_dir(self, destination: str = "", folder_name: str = "") -> str:
        """智能查找作品在待发货架中的目标归属目录（支持 24 大细分货架与主题货架）"""
        root_dir = self.scanner.root
        dest_clean = (destination or "").strip()

        # 1. 明确专题与目的地映射表
        DEST_MAP = {
            "游戏": "团建游戏成品",
            "团建游戏": "团建游戏成品",
            "中秋": "中秋国庆成品",
            "国庆": "中秋国庆成品",
            "中秋国庆": "中秋国庆成品",
            "江浙沪": "江浙沪成品",
        }
        candidates = []
        if dest_clean in DEST_MAP:
            candidates.append(DEST_MAP[dest_clean])
        if dest_clean and dest_clean not in ("其他", ""):
            candidates.append(f"{dest_clean}成品")
            candidates.append(dest_clean)

        # 2. 从文件夹名 / 标题中提取关键词
        for kw, shelf_name in [
            ("安吉", "安吉成品"), ("莫干山", "莫干山成品"), ("杭州", "杭州成品"),
            ("上海", "上海成品"), ("苏州", "苏州成品"), ("千岛湖", "千岛湖成品"),
            ("桐庐", "桐庐成品"), ("宁波", "宁波成品"), ("南京", "南京成品"),
            ("宜兴", "宜兴溧阳成品"), ("溧阳", "宜兴溧阳成品"), ("舟山", "舟山海岛成品"),
            ("海岛", "舟山海岛成品"), ("绍兴", "绍兴成品"), ("无锡", "无锡成品"),
            ("湖州", "湖州成品"), ("台州", "台州成品"), ("金华", "金华成品"),
            ("义乌", "义乌成品"), ("乌镇", "乌镇成品"), ("游戏", "团建游戏成品"),
            ("中秋", "中秋国庆成品"), ("国庆", "中秋国庆成品"),
            ("HR", "行政HR成品"), ("人事", "行政HR成品"), ("行政", "行政HR成品"),
        ]:
            if kw in folder_name:
                candidates.append(shelf_name)

        for c in candidates:
            cand_p = os.path.join(root_dir, c)
            if os.path.isdir(cand_p):
                return cand_p

        # 3. 兜底货架：综合与其它城市 / 已发送0次（抖音小红书可发）
        for fallback_name in ("综合与其它城市", "已发送0次（抖音小红书可发）"):
            fb = os.path.join(root_dir, fallback_name)
            if os.path.isdir(fb):
                return fb

        return root_dir

    def _original_parent_dir(self, work_id: str, extra_ids: Tuple[str, ...] = ()) -> Optional[str]:
        """从移动日志里反查作品搬家前的父目录（供「恢复」放回原位）。

        _已发送1次 里的作品可能原本住在「已发送0次/作品集_xxx」这类合集子目录里；
        若直接恢复到 已发送0次 根目录，会把作品从它的合集里抖出来、破坏成品库结构。
        _move_work_to_stage1() 会把原路径写进 _portfolio_move_logs/delete_move_log_*.csv，
        这里反查最近一次「移出发布池」记录的原路径，取它的父目录。
        """
        match_ids = {cid.strip() for cid in (work_id, *extra_ids) if cid and cid.strip()}
        if not match_ids:
            return None
        candidate_dirs = []
        p_dir = _get_portfolio_move_logs_dir(self.scanner.root)
        if p_dir and os.path.isdir(p_dir):
            candidate_dirs.append(p_dir)
        local_dir = os.path.join(self.scanner.root, "_portfolio_move_logs")
        if os.path.isdir(local_dir) and local_dir not in candidate_dirs:
            candidate_dirs.append(local_dir)
        if not candidate_dirs:
            return None

        # 收集所有候选日志文件并全局按文件名（含年月）与修改时间倒序排序
        all_csv_files = []
        for log_dir in candidate_dirs:
            try:
                for f in os.listdir(log_dir):
                    if f.startswith("delete_move_log_") and f.lower().endswith(".csv"):
                        all_csv_files.append((f, os.path.join(log_dir, f)))
            except Exception:
                continue
        all_csv_files.sort(key=lambda item: (item[0], os.path.getmtime(item[1])), reverse=True)

        for _name, log_path in all_csv_files:
            try:
                with open(log_path, "r", encoding="utf-8-sig",
                          errors="ignore", newline="") as fp:
                    rows = list(csv.DictReader(fp))
            except Exception:
                continue
            for row in reversed(rows):
                if (row.get("作品ID") or "").strip() not in match_ids:
                    continue
                action = (row.get("动作类型") or "").strip()
                if action not in ("use_auto_dispatched", "dispatched", "garbage_delete"):
                    continue
                src = (row.get("原路径") or "").strip()
                parent = os.path.dirname(src) if src else ""
                if parent and self._is_valid_restore_parent(parent):
                    return parent
        return None

    def _is_valid_restore_parent(self, path: str) -> bool:
        """检查恢复目标父目录是否合法（必须在成品库内，且不是 _ 或 . 开头的系统阶段目录）"""
        try:
            target = os.path.abspath(path)
            root = os.path.abspath(self.scanner.root)
            if target == root:
                return True
            if os.path.commonpath([target, root]) != root:
                return False
            rel = os.path.relpath(target, root)
            first_part = rel.split(os.sep)[0]
            if first_part.startswith(".") or first_part.startswith("_"):
                return False
            return True
        except Exception:
            return False

    def _is_album_dir_under_stage0(self, path: str) -> bool:
        """向后兼容：检查是否为合法的成品库归属目录。"""
        return self._is_valid_restore_parent(path)

    def _record_work_usage(self, dir_path: str, device_name: str, platform: str, work_id: str, version_tag: str = "") -> None:
        """为物理作品目录更新使用标签和设备使用日志（软链接镜像被使用时触发）"""
        tag_file = os.path.join(dir_path, "作品标签.json")
        tag_data = {}
        if os.path.exists(tag_file):
            try:
                with open(tag_file, "r", encoding="utf-8-sig") as fp:
                    tag_data = json.load(fp)
            except Exception:
                pass
        if "distribution" not in tag_data:
            tag_data["distribution"] = {}
        dist = tag_data["distribution"]
        current_count = int(dist.get("useCount", 0))
        new_count = current_count + 1
        dist["useCount"] = new_count

        # 记录具体分发的文案版本标签（优先 version_tag，兜底 platform）
        v_tag = (version_tag or platform).strip()
        dispatched_versions = dist.get("dispatchedVersions", [])
        if v_tag and v_tag not in dispatched_versions:
            dispatched_versions.append(v_tag)
        dist["dispatchedVersions"] = dispatched_versions

        dispatched_list = dist.get("dispatchedTo", [])
        record_str = f"{device_name} ({platform} @ {time.strftime('%Y-%m-%d %H:%M:%S')})"
        if record_str not in dispatched_list:
            dispatched_list.append(record_str)
        dist["dispatchedTo"] = dispatched_list
        dist["lastDispatchedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S+08:00")
        dist["status"] = f"已使用{new_count}次"
        # 2026-10-27 定标：记录「最近一次被使用」的时间戳。
        # 手机端排序要用它把「最新用过的」严格置顶；firstSharedAtMs 只记首次，重复发送不会变。
        dist["lastUsedAtMs"] = int(time.time() * 1000)
        try:
            atomic_write_json(tag_file, tag_data, ensure_ascii=False, indent=2)
        except Exception:
            pass

        # 同步双写 manifest.json（如果存在）
        manifest_file = os.path.join(dir_path, "manifest.json")
        if os.path.exists(manifest_file):
            try:
                with open(manifest_file, "r", encoding="utf-8-sig") as mfp:
                    m_data = json.load(mfp)
                m_data["distribution"] = dist
                m_data["used"] = True
                atomic_write_json(manifest_file, m_data, ensure_ascii=False, indent=2)
            except Exception:
                pass

        log_file = _get_device_usage_log_file(self.scanner.root)
        try:
            exists = os.path.exists(log_file)
            with open(log_file, "a", encoding="utf-8") as fp:
                if not exists:
                    fp.write("时间,设备名,源作品,使用次数,平台,操作\n")
                fp.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')},{device_name},{work_id},{new_count},{platform},软链接镜像直用打标\n")
        except Exception:
            pass


    def _log_stage_move(self, root_dir: str, device_name: str, work_id: str,
                        src_path: str, dest_path: str, use_count: int,
                        action_type: str, remark: str = "") -> None:
        log_portfolio_move(root_dir, device_name, work_id, src_path, dest_path, use_count, action_type, remark)

    def _restore_work_to_stage0(self, target_work: Dict[str, Any], device_name: str) -> Tuple[bool, str, str]:
        """在线回收站「恢复」：移回原归属分类目录、使用次数归零、撤销垃圾标记。

        已与用户确认口径：两个 Tab（已使用 / 已标记垃圾）的「恢复」都是这个语义 ——
        让作品重新变回可发手机的全新作品。
        """
        src_path = target_work["path"]
        folder_name = os.path.basename(src_path)
        work_id = target_work.get("id", "")
        was_garbage = target_work.get("folder") in (self.scanner.GARBAGE_FOLDER, HR_GARBAGE_FOLDER)
        root_dir = self.scanner.root

        # 优先反查作品搬家前的父目录，放回原归属目录（安吉成品、莫干山成品、合集等）
        dest_base = None
        restored_to_album = False
        gmeta = read_garbage_meta(src_path)
        orig_p = str(gmeta.get("original_path") or "").strip()
        if orig_p:
            orig_parent = os.path.dirname(orig_p)
            if orig_parent and os.path.isdir(orig_parent) and self._is_valid_restore_parent(orig_parent):
                dest_base = orig_parent
                restored_to_album = True
        if not dest_base:
            home = self._original_parent_dir(
                work_id,
                (folder_name, str(target_work.get("rawTitle") or ""), str(target_work.get("originalWorkId") or "")),
            )
            if home and os.path.isdir(home) and self._is_valid_restore_parent(home):
                dest_base = home
                restored_to_album = True
        if not dest_base:
            if is_hr_work(target_work):
                for hr_c in ("行政HR成品", "HR资料成品"):
                    p = os.path.join(root_dir, hr_c)
                    if os.path.isdir(p):
                        dest_base = p
                        restored_to_album = True
                        break
            if not dest_base:
                dest_base = self._find_target_shelf_dir(target_work.get("destination", ""), folder_name)
        os.makedirs(dest_base, exist_ok=True)

        target_dest = os.path.join(dest_base, folder_name)
        if os.path.exists(target_dest) and os.path.abspath(target_dest) != os.path.abspath(src_path):
            target_dest = os.path.join(dest_base, f"{folder_name}_{time.strftime('%Y%m%d_%H%M%S')}")

        if os.path.abspath(target_dest) != os.path.abspath(src_path):
            move_err = None
            for _ in range(3):
                try:
                    shutil.move(src_path, target_dest)
                    move_err = None
                    break
                except Exception as e:
                    move_err = e
                    time.sleep(0.3)
            if move_err is not None:
                try:
                    shutil.copytree(src_path, target_dest, dirs_exist_ok=True)
                    shutil.rmtree(src_path, ignore_errors=True)
                    move_err = None
                except Exception as e2:
                    move_err = e2
            if move_err is not None:
                return False, "", f"物理移动失败: {move_err}"

        restored_at = time.strftime("%Y-%m-%d %H:%M:%S")

        # 1) 作品标签.json：使用次数归零，重回「待发手机」
        tag_file = os.path.join(target_dest, "作品标签.json")
        if os.path.exists(tag_file):
            try:
                with open(tag_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                    tag = json.load(fp)
                if isinstance(tag, dict):
                    dist = tag.get("distribution")
                    if not isinstance(dist, dict):
                        dist = {}
                        tag["distribution"] = dist
                    dist["useCount"] = 0
                    dist["dispatchedTo"] = []
                    dist["dispatchedVersions"] = []
                    dist["firstSharedAtMs"] = 0
                    dist["lastUsedAtMs"] = 0
                    dist["expireAtMs"] = 0
                    dist["originDevice"] = ""
                    dist["status"] = "待发手机"
                    dist["restoredAt"] = restored_at
                    atomic_write_json(tag_file, tag, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[Warn] restore tag write failed: {e}")

        # 2) manifest.json：清 shareCount、摘掉 garbage 块并留档
        #    注意：不要给本来就没有 manifest.json 的作品凭空造一个，
        #    否则会给成品库塞进只有 shareCount 的空壳，干扰其它脚本。
        manifest_file = os.path.join(target_dest, "manifest.json")
        if os.path.exists(manifest_file) or was_garbage:
            try:
                manifest = {}
                if os.path.exists(manifest_file):
                    with open(manifest_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                        manifest = json.load(fp)
                if isinstance(manifest, dict):
                    old = manifest.pop("garbage", None)
                    if isinstance(old, dict):
                        manifest.setdefault("restore_history", []).append({
                            "at": restored_at,
                            "by": device_name,
                            "from": target_work.get("stage", ""),
                            "previousRemark": old.get("remark", ""),
                        })
                    manifest["shareCount"] = 0
                    manifest["useCount"] = 0
                    manifest["used"] = False
                    if isinstance(manifest.get("distribution"), dict):
                        manifest["distribution"]["useCount"] = 0
                        manifest["distribution"]["dispatchedTo"] = []
                        manifest["distribution"]["dispatchedVersions"] = []
                        manifest["distribution"]["firstSharedAtMs"] = 0
                        manifest["distribution"]["lastUsedAtMs"] = 0
                        manifest["distribution"]["expireAtMs"] = 0
                        manifest["distribution"]["originDevice"] = ""
                        manifest["distribution"]["status"] = "待发手机"
                    atomic_write_json(manifest_file, manifest, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[Warn] restore manifest write failed: {e}")

        # 3) quality_tag.json：撤销全渠道垃圾硬拦截
        quality_file = os.path.join(target_dest, "quality_tag.json")
        needs_quality_write = was_garbage or os.path.exists(quality_file)
        if needs_quality_write:
            try:
                quality: Dict[str, Any] = {}
                if os.path.exists(quality_file):
                    with open(quality_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                        loaded = json.load(fp)
                    if isinstance(loaded, dict):
                        quality = loaded
                quality["usable_for_wechat"] = True
                quality["usable_for_other_platforms"] = True
                quality["garbage"] = False
                quality["restored_at"] = restored_at
                quality["restored_by"] = device_name
                atomic_write_json(quality_file, quality, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[Warn] restore quality write failed: {e}")

        self._log_stage_move(root_dir, device_name, work_id, src_path, target_dest,
                             int(target_work.get("useCount", 0) or 0), "restore_to_stage0")

        self.scanner._moved_works.pop(work_id, None)
        target_work["path"] = target_dest
        target_work["stage"] = "已发送0次"
        target_work["useCount"] = 0
        target_work["used"] = False
        target_work["dispatchedTo"] = []
        target_work["dispatchedVersions"] = []
        target_work["firstSharedAtMs"] = 0
        target_work["expireAtMs"] = 0
        target_work["originDevice"] = ""
        target_work["folder"] = self.scanner.STAGE0_FOLDER

        label = "垃圾样本库" if was_garbage else "已发送1次"
        where = f"原作品集合集「{os.path.basename(dest_base)}」" if restored_to_album else f"「{os.path.basename(dest_base)}」"
        return True, target_dest, f"已从「{label}」恢复：移回{where}，使用次数归零，可重新发布"

    def _annotate_garbage(self, target_work: Dict[str, Any], remark: str, device_name: str) -> Tuple[bool, str]:
        """给垃圾作品写/改人工判断备注（quality_tag.json + manifest.json 同时落盘）。"""
        dir_path = target_work["path"]
        remark = (remark or "").strip()
        ts = time.strftime("%Y-%m-%d %H:%M:%S")

        quality_file = os.path.join(dir_path, "quality_tag.json")
        try:
            quality: Dict[str, Any] = {}
            if os.path.exists(quality_file):
                with open(quality_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                    loaded = json.load(fp)
                if isinstance(loaded, dict):
                    quality = loaded
            if not quality.get("garbage"):
                quality.setdefault("garbage", True)
                quality.setdefault("usable_for_wechat", False)
                quality.setdefault("usable_for_other_platforms", False)
            quality["garbage_remark"] = remark
            quality["remark_updated_at"] = ts
            quality["remark_updated_by"] = device_name
            if not atomic_write_json(quality_file, quality, ensure_ascii=False, indent=2):
                return False, "写入 quality_tag.json 失败"
        except Exception as e:
            return False, f"写入 quality_tag.json 失败: {e}"

        manifest_file = os.path.join(dir_path, "manifest.json")
        if os.path.exists(manifest_file):
            try:
                with open(manifest_file, "r", encoding="utf-8-sig", errors="ignore") as fp:
                    manifest = json.load(fp)
                if isinstance(manifest, dict):
                    g = manifest.get("garbage")
                    if not isinstance(g, dict):
                        g = {"marked": True, "markedAt": ts, "markedBy": device_name}
                    g["remark"] = remark
                    g["remarkUpdatedAt"] = ts
                    manifest["garbage"] = g
                    atomic_write_json(manifest_file, manifest, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[Warn] annotate manifest write failed: {e}")

        return True, ("已记录垃圾备注" if remark else "已清空垃圾备注")

    def _resolve_request_pc_ip(self) -> str:
        """优先从请求 Host 头提取非回环 IPv4（兼容多网卡/直连客户端），否则回退本机局域网 IP。"""
        raw_host = (self.headers.get("Host") or "").strip()
        host_only = raw_host.split(":", 1)[0].strip()
        if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host_only) and not host_only.startswith("127.") and host_only != "0.0.0.0":
            return host_only
        return get_local_ip()

    @staticmethod
    def _sanitize_incoming_filename(raw_name: str, index: int) -> str:
        decoded = urllib.parse.unquote(str(raw_name or "")).replace("\\", "/").strip()
        name = decoded.rsplit("/", 1)[-1].strip()
        name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]', "_", name)
        name = name.strip(". ")
        if not name or name in (".", ".."):
            return f"file_{index}"
        return name[:180]

    @staticmethod
    def _unique_dest_path(target_dir: Path, filename: str) -> Path:
        cand = target_dir / filename
        if not cand.exists():
            return cand
        stem = cand.stem or "file"
        suffix = cand.suffix
        for n in range(1, 10000):
            nxt = target_dir / f"{stem} ({n}){suffix}"
            if not nxt.exists():
                return nxt
        return target_dir / f"{stem}_{uuid.uuid4().hex[:6]}{suffix}"

    def _get_receive_dir(self) -> Path:
        cfg = gallery_settings.load_settings()
        raw = str(cfg.get("receive_dir") or "").strip() or gallery_settings.default_receive_dir()
        target = Path(raw)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def _resolve_sender_label(self, device_id: str, client_ip: str) -> str:
        if device_id:
            with AUTHORIZED_DEVICES_LOCK:
                entry = load_authorized_devices().get(device_id)
            if isinstance(entry, dict):
                lbl = str(entry.get("alias") or entry.get("device_name") or "").strip()
                if lbl:
                    return lbl
        return client_ip or "手机设备"

    def _handle_v2_transfer_post(self, path: str) -> None:
        parsed = self._parse_v2_transfer_route(path)
        if not parsed:
            return self.send_json(404, {"ok": False, "error": "未知传送接口"})
        action, task_id, _ = parsed
        try:
            content_length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            content_length = -1
        if not 0 <= content_length <= 65536:
            return self.send_json(400, {"ok": False, "error": "请求体积无效"})
        body_bytes = self.rfile.read(content_length) if content_length > 0 else b""
        if len(body_bytes) != content_length:
            return self.send_json(400, {"ok": False, "error": "请求体不完整"})

        need_sig = not self._local_admin_request() and not (
            self.managed is not None and self.managed.get("access") == "direct"
        )
        if need_sig and not self._approved_lan_request("POST", body_bytes):
            return self.send_json(403, {"ok": False, "code": "device_approval_required",
                                        "message": "请在电脑相册批准这台手机"})
        client_ip = self.client_address[0] if self.client_address else ""
        device_id = (getattr(self, "_lan_device_id", "") or self.headers.get("X-Album-Device") or "").strip()

        if action == "create":
            try:
                req = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
            except Exception:
                return self.send_json(400, {"ok": False, "error": "JSON 格式无效"})
            tid = str(req.get("taskId") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9_.-]{4,128}", tid):
                return self.send_json(400, {"ok": False, "error": "taskId 无效"})
            try:
                file_count = int(req.get("fileCount") or 0)
            except (TypeError, ValueError):
                file_count = -1
            if not 0 <= file_count <= 10000:
                return self.send_json(400, {"ok": False, "error": "fileCount 无效"})
            receive_dir = self._get_receive_dir()
            staging_dir = receive_dir / ".incoming" / tid
            staging_dir.mkdir(parents=True, exist_ok=True)
            now = time.time()
            with self._incoming_transfer_lock:
                expired = [k for k, v in self._incoming_transfer_tasks.items() if now - float(v.get("createdAt") or 0) > 7200]
                for old_id in expired:
                    old_task = self._incoming_transfer_tasks.pop(old_id, None)
                    if old_task and old_task.get("stagingDir"):
                        shutil.rmtree(old_task["stagingDir"], ignore_errors=True)
                self._incoming_transfer_tasks[tid] = {
                    "taskId": tid,
                    "clientIp": client_ip,
                    "deviceId": device_id,
                    "senderName": self._resolve_sender_label(device_id, client_ip),
                    "text": str(req.get("text") or ""),
                    "fileCount": file_count,
                    "stagingDir": str(staging_dir),
                    "files": {},
                    "createdAt": now,
                }
            return self.send_json(200, {"ok": True, "taskId": tid})

        with self._incoming_transfer_lock:
            task = self._incoming_transfer_tasks.get(task_id)
            if task is None:
                return self.send_json(404, {"ok": False, "error": "传送任务不存在或已过期"})
            if task.get("clientIp") != client_ip or (task.get("deviceId") and device_id != task.get("deviceId")):
                return self.send_json(403, {"ok": False, "error": "任务归属设备不匹配"})
            self._incoming_transfer_tasks.pop(task_id, None)

        staging_dir = Path(task["stagingDir"])
        if action == "cancel":
            shutil.rmtree(staging_dir, ignore_errors=True)
            return self.send_json(200, {"ok": True, "cancelled": True})

        receive_dir = self._get_receive_dir()
        saved_files: List[str] = []
        total_bytes = 0
        try:
            for idx in sorted(task["files"].keys()):
                meta = task["files"][idx]
                part_path = Path(meta["partPath"])
                if not part_path.is_file():
                    continue
                dest = self._unique_dest_path(receive_dir, meta["name"])
                shutil.move(str(part_path), str(dest))
                saved_files.append(dest.name)
                total_bytes += int(meta.get("size") or 0)
        finally:
            shutil.rmtree(staging_dir, ignore_errors=True)

        sender_name = task.get("senderName") or client_ip or "手机"
        self._admin_event_log().record(
            "transfer",
            f"已接收来自 {sender_name} 的 {len(saved_files)} 个文件（{', '.join(saved_files[:3])}{' 等' if len(saved_files) > 3 else ''}）",
            status="成功",
            device_id=device_id,
            task_id=task_id,
            detail=f"{total_bytes} bytes -> {receive_dir}",
        )
        _notify_windows_files_received(sender_name, saved_files, str(receive_dir))
        return self.send_json(200, {
            "ok": True,
            "taskId": task_id,
            "savedCount": len(saved_files),
            "files": saved_files,
            "receiveDir": str(receive_dir),
        })

    def _handle_v2_task_upload(self, task_id: str, index: int) -> None:
        client_ip = self.client_address[0] if self.client_address else ""
        device_id = (getattr(self, "_lan_device_id", "") or self.headers.get("X-Album-Device") or "").strip()
        with self._incoming_transfer_lock:
            task = self._incoming_transfer_tasks.get(task_id)
            if task is None:
                return self.send_json(404, {"ok": False, "error": "传送任务不存在或已过期"})
            if task.get("clientIp") != client_ip or (task.get("deviceId") and device_id != task.get("deviceId")):
                return self.send_json(403, {"ok": False, "error": "任务归属设备不匹配"})
            staging_dir = Path(task["stagingDir"])

        try:
            content_length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            content_length = -1
        max_single = 4 * 1024 * 1024 * 1024
        if not 0 <= content_length <= max_single:
            return self.send_json(400, {"ok": False, "error": "文件大小无效"})

        part_path = staging_dir / f"{index}.part"
        staging_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        remaining = content_length
        received = 0
        try:
            with open(part_path, "wb") as out:
                while remaining > 0:
                    chunk = self.rfile.read(min(131072, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    remaining -= len(chunk)
        except Exception as exc:
            part_path.unlink(missing_ok=True)
            return self.send_json(500, {"ok": False, "error": f"写入临时文件失败: {exc}"})

        if received != content_length:
            part_path.unlink(missing_ok=True)
            return self.send_json(400, {"ok": False, "error": "文件传输中断或长度不匹配"})

        expected_sha = (self.headers.get("X-File-Sha256") or "").strip().lower()
        actual_sha = digest.hexdigest().lower()
        if expected_sha and expected_sha != actual_sha:
            part_path.unlink(missing_ok=True)
            return self.send_json(400, {"ok": False, "error": "文件 SHA-256 校验失败"})

        safe_name = self._sanitize_incoming_filename(self.headers.get("X-File-Name", ""), index)
        with self._incoming_transfer_lock:
            task = self._incoming_transfer_tasks.get(task_id)
            if task is None:
                part_path.unlink(missing_ok=True)
                return self.send_json(404, {"ok": False, "error": "传送任务已取消"})
            task["files"][index] = {
                "name": safe_name,
                "partPath": str(part_path),
                "size": received,
                "sha256": actual_sha,
            }
        return self.send_json(200, {"ok": True, "index": index, "name": safe_name, "bytes": received})

    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not self._allow_gallery_request(path, "PUT"):
            return
        route = self._parse_v2_transfer_route(path)
        if route and route[0] == "upload" and route[2] is not None:
            return self._handle_v2_task_upload(route[1], route[2])
        self.send_json(404, {"ok": False, "error": "不支持的 PUT 路径"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not self._allow_gallery_request(path, "POST"):
            return
        if self._is_v2_transfer_path(path, "POST"):
            return self._handle_v2_transfer_post(path)
        if self.managed is not None and path in (
            "/api/online/live-config", "/api/online/live-process", "/api/online/live-generate",
            "/api/online/live-engine-config", "/api/online/live-open-dir",
        ):
            if not self.managed["processing"]:
                return self.send_json(403, {"ok": False, "message": "请在电脑设置中启用图片加工"})
            if path in ("/api/online/live-generate", "/api/online/live-engine-config"):
                return self.send_json(403, {"ok": False, "message": "此版本使用本机加工引擎"})
        if path == "/device-permissions":
            return self._pairing_change()
        if path.startswith("/api/admin/"):
            return self._handle_admin_post(path)

        if path == "/api/online/open-work-folder" and not self._local_admin_request():
            content_length = int(self.headers.get("Content-Length", "0") or 0)
            if not 0 < content_length <= 8192:
                return self.send_json(400, {"ok": False, "message": "请求格式无效"})
            body_bytes = self.rfile.read(content_length)
            if not self._approved_lan_request("POST", body_bytes):
                return self.send_json(403, {"ok": False, "code": "device_approval_required",
                                            "message": "请在电脑相册批准这台手机"})
            self.rfile = BytesIO(body_bytes)

        if (self.managed is not None and not self._local_admin_request()
                and path in (
                    "/api/online/use-work", "/api/online/restore",
                    "/api/online/remark-garbage", "/api/online/update-copy",
                    "/api/online/delete-work", "/api/online/delete",
                    "/api/online/delete-image", "/api/online/delete-single-image",
                    "/api/online/ai-edit/presets", "/api/online/ai-edit/generate",
                    "/api/online/ai-edit/confirm", "/api/online/ai-edit/import-local",
                )):
            max_body = 8 * 1024 * 1024 if path == "/api/online/ai-edit/import-local" else 2 * 1024 * 1024
            content_length = int(self.headers.get("Content-Length", "0") or 0)
            if not 0 < content_length <= max_body:
                return self.send_json(400, {"ok": False, "message": "请求格式无效"})
            body_bytes = self.rfile.read(content_length)
            if not self._approved_lan_request("POST", body_bytes):
                return self.send_json(403, {"ok": False, "code": "device_approval_required",
                                            "message": "请在电脑相册批准这台手机"})
            if getattr(self, "_lan_permission", "ro") != "rw":
                return self.send_json(403, {"ok": False, "code": "device_readonly",
                                            "message": "该设备当前为只读权限，禁止修改电脑成品库"})
            # Put body back on rfile so downstream handlers read seamlessly
            self.rfile = BytesIO(body_bytes)

        elif (self.managed is None and not self._local_admin_request()
              and path in (
                  "/api/online/use-work", "/api/online/restore",
                  "/api/online/remark-garbage", "/api/online/update-copy",
                  "/api/online/delete-work", "/api/online/delete",
                  "/api/online/delete-image", "/api/online/delete-single-image",
                  "/api/online/ai-edit/presets", "/api/online/ai-edit/generate",
                  "/api/online/ai-edit/confirm", "/api/online/ai-edit/import-local",
              )):
            max_body = 8 * 1024 * 1024 if path == "/api/online/ai-edit/import-local" else 2 * 1024 * 1024
            content_length = int(self.headers.get("Content-Length", "0") or 0)
            if not 0 < content_length <= max_body:
                return self.send_json(400, {"ok": False, "message": "请求格式无效"})
            body_bytes = self.rfile.read(content_length)
            if not self._approved_lan_request("POST", body_bytes):
                return self.send_json(403, {"ok": False, "code": "device_approval_required",
                                            "message": "请在电脑相册批准这台手机"})
            self.rfile = BytesIO(body_bytes)

        if path in ("/api/online/remote-enroll", "/api/online/request-access"):
            is_access_req = (path == "/api/online/request-access")
            if not is_access_req and self.bridge is None and self.managed is None:
                self.send_json(503, {"ok": False, "error": "远程中继桥接未启动"})
                return
            content_length = int(self.headers.get("Content-Length", 0))
            if not 0 < content_length <= 8192:
                return self.send_json(400, {"ok": False, "error": "申请格式无效"})
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                client_ip = self.client_address[0] if self.client_address else ""
                req = json.loads(raw_body) if raw_body.strip() else {}
                is_access_req = is_access_req or (str(req.get("purpose") or "").strip().lower() == "access_request")
                device_id = str(req.get("deviceId") or "").strip()
                device_name = str(req.get("deviceName") or "手机相册").strip()[:48]
                request_id = str(req.get("requestId") or "").strip()[:64]
                signing_key = req.get("signingPublicKey")
                if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", device_id) or not isinstance(signing_key, dict):
                    return self.send_json(400, {"ok": False, "error": "设备身份无效"})
                if (set(signing_key) != {"kty", "crv", "x", "y"} or signing_key.get("kty") != "EC"
                        or signing_key.get("crv") != "P-256" or any(not isinstance(signing_key.get(k), str)
                        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", signing_key[k]) for k in ("x", "y"))):
                    return self.send_json(400, {"ok": False, "error": "设备公钥无效"})
                key = hashlib.sha256(json.dumps(signing_key, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                with AUTHORIZED_DEVICES_LOCK:
                    devices = load_authorized_devices()
                    item = devices.get(device_id, {})
                    if item.get("approval_key") and item["approval_key"] != key:
                        clean_name = resolve_friendly_device_name(device_name, self.headers.get("User-Agent", ""), client_ip)
                        item_upd = dict(item)
                        item_upd["pending_key_candidate"] = key
                        item_upd["pending_signing_public_key"] = signing_key
                        req_ids = list(item_upd.get("request_ids") or [])
                        should_notify = bool(request_id or is_access_req)
                        if request_id:
                            if request_id in req_ids:
                                should_notify = False
                            else:
                                req_ids.append(request_id)
                                item_upd["request_ids"] = req_ids[-64:]
                                item_upd["pending_count"] = int(item_upd.get("pending_count") or 0) + 1
                        else:
                            item_upd["pending_count"] = int(item_upd.get("pending_count") or 0) + 1
                        item_upd["last_seen_ip"] = client_ip
                        item_upd["requested_at"] = int(time.time())
                        devices[device_id] = item_upd
                        save_authorized_devices(devices)
                        self._admin_event_log().record(
                            "device",
                            f"{clean_name} 公钥指纹与旧登记不一致（可能重装过 App），已拦截并等待电脑重新批准",
                            status="待确认",
                            device_id=device_id,
                        )
                        if should_notify:
                            _notify_windows_access_request(
                                device_id,
                                clean_name,
                                client_ip,
                                self.server.server_port,
                                bridge=self.bridge,
                                event_log=self._admin_event_log(),
                                key_changed=True,
                            )
                        host_label = _resolve_host_name()
                        mismatch_msg = f"设备签名密钥已变更，已向「{host_label}」发送重新授权申请，请在电脑弹窗或工作台设备卡片中点击「允许」"
                        return self.send_json(403, {
                            "ok": False,
                            "code": "device_key_mismatch",
                            "error": mismatch_msg,
                            "message": mismatch_msg,
                        })
                    perm = admin_console.normalize_permission(item)
                    if item.get("approval_key") and perm == "banned" and not (request_id or is_access_req):
                        return self.send_json(403, {"ok": False, "code": "device_banned",
                                                    "message": "该设备已被禁止访问电脑成品库"})
                    if not item.get("approval_key"):
                        legacy_item = None
                        legacy_perm = "banned"
                        if perm == "banned" and device_id.startswith("android-") and not (isinstance(item, dict) and item.get("banned_at")):
                            bare_id = device_id[len("android-"):]
                            candidate = devices.get(bare_id)
                            if (isinstance(candidate, dict)
                                    and not candidate.get("signing_public_key")
                                    and not candidate.get("banned_at")):
                                cand_perm = admin_console.normalize_permission(candidate)
                                if cand_perm in ("rw", "ro"):
                                    legacy_item = candidate
                                    legacy_perm = cand_perm
                        if item and perm in ("rw", "ro"):
                            # Migrate legacy pre-approved device entry without revoking its existing permission.
                            clean_name = resolve_friendly_device_name(device_name, self.headers.get("User-Agent", ""), client_ip)
                            item["approval_key"] = key
                            item["signing_public_key"] = signing_key
                            if clean_name:
                                item["device_name"] = clean_name
                            item["last_seen_ip"] = client_ip
                            item["host_id"] = gallery_settings.get_host_id()
                            if not item.get("approved_at"):
                                item["approved_at"] = int(time.time())
                            devices[device_id] = item
                            save_authorized_devices(devices)
                        elif legacy_item is not None:
                            clean_name = resolve_friendly_device_name(device_name, self.headers.get("User-Agent", ""), client_ip)
                            devices[device_id] = {
                                "device_name": clean_name or legacy_item.get("device_name") or "Android 设备",
                                "approval_key": key,
                                "approved_at": int(legacy_item.get("approved_at") or int(time.time())),
                                "permission": legacy_perm,
                                "pending_count": 0,
                                "request_ids": [],
                                "signing_public_key": signing_key,
                                "requested_at": int(time.time()),
                                "last_seen_ip": client_ip,
                                "user_agent": str(self.headers.get("User-Agent") or ""),
                                "host_id": gallery_settings.get_host_id(),
                            }
                            item = devices[device_id]
                            perm = legacy_perm
                            save_authorized_devices(devices)
                            perm_label = "可读可写" if legacy_perm == "rw" else "只读"
                            self._admin_event_log().record(
                                "device",
                                f"{devices[device_id]['device_name']} 自动继承旧设备权限（{perm_label}）",
                                status="已授权",
                                device_id=device_id,
                            )
                        else:
                            cutoff = int(time.time()) - 24 * 60 * 60
                            devices = {did: device for did, device in devices.items()
                                       if not device.get("approval_key") or device.get("approved_at")
                                       or device.get("requested_at", 0) >= cutoff}
                            if sum(bool(device.get("approval_key")) for device in devices.values()) >= 128:
                                return self.send_json(429, {"ok": False, "error": "待审批设备已达上限"})
                            pending_init = 1 if (request_id or is_access_req) else 0
                            req_ids = [request_id] if request_id else []
                            clean_name = resolve_friendly_device_name(device_name, self.headers.get("User-Agent", ""), client_ip)
                            devices[device_id] = {
                                "device_name": clean_name,
                                "approval_key": key,
                                "approved_at": 0,
                                "permission": "banned",
                                "pending_count": pending_init,
                                "request_ids": req_ids,
                                "signing_public_key": signing_key,
                                "requested_at": int(time.time()),
                                "last_seen_ip": client_ip,
                                "user_agent": str(self.headers.get("User-Agent") or ""),
                                "host_id": gallery_settings.get_host_id(),
                            }
                            item = devices[device_id]
                            save_authorized_devices(devices)
                            self._admin_event_log().record(
                                "device",
                                f"{clean_name} 申请访问权限（默认禁止）",
                                status="已拦截",
                                device_id=device_id,
                            )
                            if request_id or is_access_req:
                                _notify_windows_access_request(
                                    device_id,
                                    clean_name,
                                    client_ip,
                                    self.server.server_port,
                                    bridge=self.bridge,
                                    event_log=self._admin_event_log(),
                                )
                    else:
                        changed = False
                        clean_name = resolve_friendly_device_name(device_name, self.headers.get("User-Agent", ""), client_ip)
                        if self.managed is not None and not item.get("signing_public_key"):
                            item["signing_public_key"] = signing_key
                            changed = True
                        if clean_name and item.get("device_name") != clean_name:
                            item["device_name"] = clean_name
                            changed = True
                        if perm == "banned" and (request_id or is_access_req):
                            req_ids = list(item.get("request_ids") or [])
                            should_record = True
                            if request_id:
                                if request_id in req_ids:
                                    should_record = False
                                else:
                                    req_ids.append(request_id)
                                    item["request_ids"] = req_ids[-64:]
                            if should_record:
                                item["pending_count"] = int(item.get("pending_count") or 0) + 1
                                changed = True
                                self._admin_event_log().record(
                                    "device",
                                    f"{clean_name} 申请访问权限（第 {item['pending_count']} 次）",
                                    status="待处理",
                                    device_id=device_id,
                                )
                                _notify_windows_access_request(
                                    device_id,
                                    clean_name,
                                    client_ip,
                                    self.server.server_port,
                                    bridge=self.bridge,
                                    event_log=self._admin_event_log(),
                                )
                        if changed:
                            devices[device_id] = item
                            save_authorized_devices(devices)
                        perm = admin_console.normalize_permission(item)
                    if perm not in ("rw", "ro"):
                        host_label = _resolve_host_name()
                        pending_cnt = int(item.get("pending_count") or 0)
                        return self.send_json(403, {"ok": False, "code": "approval_pending",
                                                    "pendingCount": pending_cnt,
                                                    "message": f"已向「{host_label}」发送在线相册访问申请（第 {pending_cnt} 次），请在电脑弹窗或工作台设备卡片中点击「允许」"})
                if is_access_req or self.bridge is None:
                    return self.send_json(200, {"ok": True, "localApproved": True, "permission": perm})
                try:
                    enrolled = self.bridge.enroll_mobile_device(
                        device_id=device_id,
                        device_name=device_name,
                        signing_pub_jwk=signing_key,
                        agreement_pub_jwk=req.get("agreementPublicKey") or signing_key,
                    )
                except (OSError, RuntimeError):
                    if self.managed is None:
                        raise
                    return self.send_json(200, {"ok": True, "localApproved": True, "permission": perm})
                self.send_json(200, enrolled)
            except ValueError as ve:
                self.send_json(400, {"ok": False, "error": str(ve)})
            except Exception as exc:
                self.send_json(500, {"ok": False, "error": str(exc)})
            return

        if path == "/api/online/thumbnails/batch":
            content_length = int(self.headers.get("Content-Length", "0") or 0)
            if not 0 < content_length <= 512 * 1024:
                return self.send_json(400, {"ok": False, "error": "批量请求格式无效"})
            body_bytes = self.rfile.read(content_length)
            if (self.managed is not None and self.managed.get("access", "approval") == "approval"
                    and not self._local_admin_request() and not self._approved_lan_request("POST", body_bytes)):
                return self.send_json(403, {"ok": False, "code": "device_approval_required",
                                            "message": "请在电脑批准此设备"})
            try:
                req = json.loads(body_bytes.decode("utf-8"))
            except Exception:
                return self.send_json(400, {"ok": False, "error": "Invalid JSON"})
            items = list(req.get("items") or [])[:64]
            results = []
            for it in items:
                wid = str(it.get("workId") or "").strip()
                fn = str(it.get("file") or "").strip()
                known_ver = str(it.get("knownVersion") or "").strip()
                work = self.scanner.get_work(wid) if self.scanner else None
                if not work:
                    results.append({"workId": wid, "file": fn, "ok": False, "code": "not_found"})
                    continue
                cur_ver = str(work.get("contentVersion") or "")
                if known_ver and cur_ver and known_ver == cur_ver:
                    results.append({"workId": wid, "file": fn, "ok": True, "unchanged": True, "contentVersion": cur_ver})
                    continue
                img_path = self.scanner.resolve_image_for_work(work, fn)
                if not img_path or not os.path.isfile(img_path):
                    results.append({"workId": wid, "file": fn, "ok": False, "code": "file_not_found"})
                    continue
                raw = build_thumbnail_bytes(img_path, os.path.getmtime(img_path))
                if raw is None:
                    try:
                        if os.path.getsize(img_path) <= 512 * 1024:
                            raw = Path(img_path).read_bytes()
                    except OSError:
                        raw = None
                if raw is None:
                    results.append({"workId": wid, "file": fn, "ok": False, "code": "thumb_failed"})
                    continue
                results.append({
                    "workId": wid,
                    "file": fn,
                    "ok": True,
                    "unchanged": False,
                    "contentVersion": cur_ver,
                    "dataB64": base64.b64encode(raw).decode("ascii"),
                })
            return self.send_json(200, {"ok": True, "items": results})

        if path == "/api/online/clipboard":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                client_ip = self.client_address[0] if self.client_address else ""
                req = json.loads(raw_body) if raw_body.strip() else {}
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return
            text = req.get("text", "")
            norm = _normalize_clipboard_text(text)
            if norm:
                # 检查是否与上次同步内容一致（归一化与哈希比对防回环）
                if is_same_as_last_synced_clipboard(norm):
                    self.send_json(200, {
                        "ok": True,
                        "bytes": len(text),
                        "skipped": True,
                        "reason": "already_synced",
                        "hash": _clipboard_hash(norm),
                    })
                    return
                try:
                    import win32clipboard
                    win32clipboard.OpenClipboard()
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
                    win32clipboard.CloseClipboard()
                    set_last_synced_clipboard(norm)
                    print(f"[ClipboardSync] 📥 电脑已收到来自手机的剪贴板文案 ({len(text)} 字符)")
                    self.send_json(200, {"ok": True, "bytes": len(text), "hash": _clipboard_hash(norm)})
                except Exception as e:
                    self.send_json(500, {"ok": False, "error": str(e)})
            else:
                self.send_json(400, {"ok": False, "error": "text is empty"})
            return

        if path == "/api/online/send-clipboard":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                client_ip = self.client_address[0] if self.client_address else ""
                req = json.loads(raw_body) if raw_body.strip() else {}
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return
            text = req.get("text", "")
            if not text:
                try:
                    import win32clipboard
                    win32clipboard.OpenClipboard()
                    text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                    win32clipboard.CloseClipboard()
                except Exception:
                    text = ""
            if not text:
                self.send_json(400, {"ok": False, "error": "剪贴板无文本内容"})
                return

            norm = _normalize_clipboard_text(text)
            set_last_synced_clipboard(norm)
            label = str(req.get("label", "PC-Sync") or "PC-Sync")
            auto_clear_sec = int(req.get("autoClearSec", 180) or 180)
            target_host = str(req.get("host", "") or "").strip()

            target_urls = []
            if target_host:
                norm = _normalize_sync_host(target_host)
                if norm:
                    target_urls.append(f"http://{norm}/v2/clipboard")
            else:
                try:
                    devices = self.phone_cache.get(force=False)
                except Exception:
                    devices = []
                for d in devices:
                    if d.get("ip"):
                        port = d.get("port", phone_sync.PHONE_ALBUM_PORT)
                        target_urls.append(f"http://{d['ip']}:{port}/v2/clipboard")

            if not target_urls:
                self.send_json(200, {"ok": False, "error": "未发现在线手机", "synced": 0})
                return

            synced_count = 0
            payload = json.dumps({"text": text, "label": label, "autoClearSec": auto_clear_sec}).encode("utf-8")
            for url in target_urls:
                try:
                    req_obj = urllib.request.Request(
                        url,
                        data=payload,
                        headers={"Content-Type": "application/json; charset=utf-8"},
                        method="POST"
                    )
                    with urllib.request.urlopen(req_obj, timeout=2.0) as resp:
                        if resp.status == 200:
                            synced_count += 1
                except Exception:
                    pass

            self.send_json(200, {"ok": True, "synced": synced_count, "bytes": len(text)})
            return

        if path == "/api/online/sync-phone-counts":
            # 手动/预演入口：手机在本地相册分享过的次数回写到电脑元数据。
            # 只补次数不搬文件；不传 host 时自动用刚扫出来的在线手机。
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                client_ip = self.client_address[0] if self.client_address else ""
                req = json.loads(raw_body) if raw_body.strip() else {}
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return
            if not isinstance(req, dict):
                req = {}

            dry_run = bool(req.get("dryRun", False))

            hosts = req.get("hosts")
            if not isinstance(hosts, list) or not hosts:
                single = str(req.get("host", "") or "").strip()
                hosts = [single] if single else []
            if not hosts:
                try:
                    devices = self.phone_cache.get(force=True)
                except Exception:
                    devices = []
                hosts = [
                    f"{d['ip']}:{d.get('port', phone_sync.PHONE_ALBUM_PORT)}"
                    for d in devices if d.get("ip")
                ]
            if not hosts:
                self.send_json(200, {
                    "ok": False,
                    "error": "未发现在线手机；可显式传 host（例如 192.168.1.200）",
                    "appliedCount": 0,
                })
                return

            # 【DSH-117】SSRF 收敛：只允许局域网私网地址。
            safe_hosts = []
            rejected = []
            for _h in hosts:
                _n = _normalize_sync_host(str(_h))
                (safe_hosts if _n else rejected).append(_n if _n else str(_h))
            if rejected:
                self.send_json(200, {
                    "ok": False,
                    "error": "host 只允许局域网私网地址（10.x / 172.16-31.x / 192.168.x / 169.254.x）",
                    "rejected": rejected,
                    "appliedCount": 0,
                })
                return
            report = self._run_phone_sync(safe_hosts, dry_run=dry_run)
            report["message"] = (
                f"共回写 {report['appliedCount']} 个作品的使用次数"
                + ("（预演，未落盘）" if dry_run else "")
            )
            self.send_json(200, report)
            return

        if path == "/api/online/ai-edit/import-local":
            content_length = int(self.headers.get("Content-Length", 0))
            if not 0 < content_length <= 8 * 1024 * 1024:
                return self.send_json(400, {"ok": False, "error": "图片体大小无效"})
            raw_body = self.rfile.read(content_length).decode("utf-8")
            try:
                req = json.loads(raw_body) if raw_body.strip() else {}
            except ValueError:
                return self.send_json(400, {"ok": False, "error": "JSON 无效"})
            b64 = str(req.get("imageBase64") or "").strip()
            if "," in b64 and b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            if not b64:
                return self.send_json(400, {"ok": False, "error": "缺少图片数据"})
            try:
                img_bytes = base64.b64decode(b64, validate=True)
            except Exception:
                try:
                    img_bytes = base64.b64decode(b64)
                except Exception:
                    return self.send_json(400, {"ok": False, "error": "图片 Base64 解码失败"})
            if not img_bytes:
                return self.send_json(400, {"ok": False, "error": "图片内容为空"})
            orig_name = Path(str(req.get("filename") or "local.jpg")).name
            ext = Path(orig_name).suffix.lower()
            if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                ext = ".jpg"
            active_file = f"P1_local{ext}"
            title = str(req.get("title") or "本地照片").strip()[:80] or "本地照片"
            sid = uuid.uuid4().hex[:16]
            root = self._local_ai_staging_root()
            self._cleanup_expired_local_ai_dirs(root)
            wdir = root / sid
            wdir.mkdir(parents=True, exist_ok=True)
            (wdir / active_file).write_bytes(img_bytes)
            work_id = f"__local_ai__:{sid}"
            (wdir / "_local_meta.json").write_text(
                json.dumps({"id": work_id, "title": title, "images": [active_file]}, ensure_ascii=False),
                encoding="utf-8",
            )
            return self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "page": 1,
                "activeFile": active_file,
                "title": title,
            })

        if path == "/api/online/ai-edit/presets":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body) if raw_body.strip() else {}
            except ValueError:
                return self.send_json(400, {"ok": False, "error": "JSON 无效"})
            add_obj = {"id": req.get("id"), "label": req.get("label"), "prompt": req.get("prompt")} if req.get("label") and req.get("prompt") else None
            res = self._ai_editor().update_presets(
                add_preset=add_obj,
                delete_id=req.get("deleteId"),
                instant_send=req.get("instantSend"),
            )
            return self.send_json(200, res)

        if path == "/api/online/ai-edit/generate":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body) if raw_body.strip() else {}
                work_id = str(req.get("workId") or "").strip()
                page_idx = max(1, int(req.get("page") or req.get("pageIndex") or 1))
                prompt = str(req.get("prompt") or "").strip()
                base_cand = str(req.get("baseCandidateId") or "").strip() or None
                device_name = str(req.get("device") or req.get("deviceName") or "手机端").strip()
            except ValueError:
                return self.send_json(400, {"ok": False, "error": "参数无效"})
            work = self._resolve_online_work(work_id) if work_id else None
            if not work:
                return self.send_json(404, {"ok": False, "error": "作品不存在"})
            imgs = list(work.get("images") or [])
            if page_idx > len(imgs):
                return self.send_json(400, {"ok": False, "error": "页码超出范围"})
            out_abs = self.scanner.resolve_image_for_work(work, imgs[page_idx - 1])
            if not out_abs or not os.path.isfile(out_abs):
                return self.send_json(404, {"ok": False, "error": "当前页图片文件不存在"})
            extra_refs = []
            srcs = list(work.get("sourceImages") or [])
            if page_idx - 1 < len(srcs) and srcs[page_idx - 1]:
                s_abs = self.scanner.resolve_image_for_work(work, srcs[page_idx - 1])
                if s_abs and os.path.isfile(s_abs):
                    extra_refs.append(Path(s_abs))
            try:
                task = self._ai_editor().start_generate_task(
                    work_id=work.get("id") or work_id,
                    page_index=page_idx,
                    work_title=str(work.get("title") or work_id),
                    active_image_path=Path(out_abs),
                    prompt=prompt,
                    base_candidate_id=base_cand,
                    extra_refs=extra_refs,
                    device_name=device_name,
                )
                return self.send_json(200, task)
            except Exception as exc:
                return self.send_json(400, {"ok": False, "error": str(exc)})

        if path == "/api/online/ai-edit/confirm":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body) if raw_body.strip() else {}
                work_id = str(req.get("workId") or "").strip()
                page_idx = max(1, int(req.get("page") or req.get("pageIndex") or 1))
                cand_id = str(req.get("candidateId") or "").strip()
                exp_base = str(req.get("expectedBaseFile") or "").strip()
                device_name = str(req.get("device") or req.get("deviceName") or "手机端").strip()
            except ValueError:
                return self.send_json(400, {"ok": False, "error": "参数无效"})
            work = self._resolve_online_work(work_id) if work_id else None
            if not work:
                return self.send_json(404, {"ok": False, "error": "作品不存在"})
            imgs = list(work.get("images") or [])
            if page_idx > len(imgs):
                return self.send_json(400, {"ok": False, "error": "页码超出范围"})
            out_abs = self.scanner.resolve_image_for_work(work, imgs[page_idx - 1])
            if not out_abs or not os.path.isfile(out_abs):
                return self.send_json(404, {"ok": False, "error": "正式图片文件不存在"})
            try:
                res = self._ai_editor().confirm_candidate(
                    work_id=work.get("id") or work_id,
                    page_index=page_idx,
                    candidate_id=cand_id,
                    active_image_path=Path(out_abs),
                    expected_base_file=exp_base,
                    device_name=device_name,
                )
                old_rel = imgs[page_idx - 1]
                new_rel = (old_rel.rsplit("/", 1)[0] + "/" + res["newFile"]) if "/" in old_rel else res["newFile"]
                imgs[page_idx - 1] = new_rel
                work["images"] = imgs
                if str(work.get("id") or "").startswith("__local_ai__:") and work.get("path"):
                    meta_file = Path(work["path"]) / "_local_meta.json"
                    if meta_file.is_file():
                        meta_file.write_text(
                            json.dumps({"id": work["id"], "title": work.get("title") or "本地照片", "images": imgs}, ensure_ascii=False),
                            encoding="utf-8",
                        )
                self.scanner.apply_work_mutation_in_memory(
                    work.get("id") or work_id,
                    lambda w: w.update({"images": list(imgs), "imageCount": len(imgs)}),
                    clear_stage_cache=False,
                    schedule_bg_scan=(not str(work.get("id") or "").startswith("__local_ai__:")),
                )
                try:
                    thumb_cache_dir = os.path.join(tempfile.gettempdir(), "gallery_thumb_cache")
                    wid_str = str(work.get("id") or work_id)
                    if os.path.isdir(thumb_cache_dir):
                        for cf in os.listdir(thumb_cache_dir):
                            if wid_str in cf or res["oldFile"] in cf or res["newFile"] in cf:
                                try:
                                    os.remove(os.path.join(thumb_cache_dir, cf))
                                except Exception:
                                    pass
                except Exception:
                    pass
                cache = getattr(type(self), "_t15_sim_cache", None)
                if isinstance(cache, dict):
                    cache.clear()
                res["images"] = imgs
                res["newImageToken"] = new_rel
                return self.send_json(200, res)
            except RuntimeError as conflict_exc:
                msg = str(conflict_exc)
                code = 409 if msg.startswith("conflict:") else 400
                return self.send_json(code, {"ok": False, "code": "version_conflict" if code == 409 else "confirm_failed", "error": msg})
            except Exception as exc:
                return self.send_json(400, {"ok": False, "error": str(exc)})

        if path == "/api/online/star-work":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body) if raw_body else {}
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return
            work_id = str(req.get("workId") or req.get("id") or "").strip()
            starred = bool(req.get("starred", True))
            remark = str(req.get("remark") or "").strip()
            device_name = str(req.get("deviceName") or "人工标注").strip()
            target_work = self.scanner.get_work(work_id) or self.scanner.resolve_stage_work(work_id)
            if not target_work or not target_work.get("path"):
                self.send_json(404, {"ok": False, "error": f"找不到作品: {work_id}"})
                return
            w_dir = os.path.realpath(target_work["path"])
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            for fname in ("manifest.json", "作品标签.json", "GPT作品记录.json"):
                fpath = os.path.join(w_dir, fname)
                if os.path.isfile(fpath):
                    try:
                        with open(fpath, "r", encoding="utf-8-sig", errors="ignore") as fp:
                            mdata = json.load(fp)
                        if isinstance(mdata, dict):
                            mdata["isStarred"] = starred
                            mdata["starRemark"] = remark
                            mdata["starredAt"] = ts if starred else ""
                            mdata["starredBy"] = device_name if starred else ""
                            tags = mdata.get("tags") if isinstance(mdata.get("tags"), list) else []
                            if starred and "⭐精品标杆" not in tags:
                                tags.insert(0, "⭐精品标杆")
                            elif not starred and "⭐精品标杆" in tags:
                                tags = [t for t in tags if t != "⭐精品标杆"]
                            mdata["tags"] = tags
                            with open(fpath, "w", encoding="utf-8") as fp:
                                json.dump(mdata, fp, ensure_ascii=False, indent=2)
                    except Exception:
                        pass
            self.scanner._inspect_cache.clear()
            self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "isStarred": starred,
                "starRemark": remark,
                "message": "已标注为「⭐精品标杆」好作品，支持一键追溯复现" if starred else "已取消「⭐精品标杆」标注"
            })
            return

        if path == "/api/online/view-state":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body) if raw_body else {}
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return
            if not isinstance(req, dict):
                req = {}
            view_mode = str(req.get("viewMode") or "grid").strip().lower()
            updated_by = str(req.get("device") or req.get("updatedBy") or "unknown").strip()
            st = set_gallery_view_state(view_mode, updated_by)
            self.send_json(200, {"ok": True, **st})
            return

        if path == "/api/online/live-config":
            return self._handle_live_config_post()

        if path == "/api/online/live-engine-config":
            return self._handle_live_engine_config_post()

        if path == "/api/online/live-generate":
            return self._handle_live_generate_post()

        if path == "/api/online/transfer-stats/report":
            return self._handle_transfer_stats_report_post()

        if path == "/api/online/live-process":
            return self._handle_live_process_post()

        if path == "/api/online/live-open-dir":
            return self._handle_live_open_dir_post()

        if path == "/api/online/open-work-folder":
            return self._handle_open_work_folder_post()

        if path == "/api/online/use-work":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body)
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return

            work_id = req.get("workId", "").strip()
            device_name = req.get("device", "手机端未知设备").strip()
            platform = req.get("platform", "小红书/抖音").strip()
            version_tag = req.get("versionTag", "").strip() or platform

            if not work_id:
                self.send_error(400, "Missing workId")
                return

            target_work = self.scanner.get_work(work_id)
            if not target_work:
                # 注意：HTTP 状态行按 latin-1 编码，中文作品名直接放进 reason 会抛
                # UnicodeEncodeError 并把请求打成 500，因此这里只回 ASCII 文案。
                self.send_error(404, "Work not found")
                return

            dir_path = target_work["path"]
            is_link = target_work.get("is_symlink", False) or is_junction_or_symlink(dir_path)

            if is_link:
                # 【软链接镜像使用】：原地打标记录，绝不摘除货架上的软链接（遵循手机端发送不归档/不破坏真源铁律）
                source_p = target_work.get("source_path") or resolve_junction_source(dir_path)
                if source_p and os.path.isdir(source_p):
                    dir_path = source_p


            tag_file = os.path.join(dir_path, "作品标签.json")
            tag_data = {}
            if os.path.exists(tag_file):
                try:
                    with open(tag_file, "r", encoding="utf-8-sig") as fp:
                        tag_data = json.load(fp)
                except Exception:
                    pass

            if "distribution" not in tag_data:
                tag_data["distribution"] = {}

            dist = tag_data["distribution"]
            current_count = int(dist.get("useCount", target_work.get("useCount", 0)))
            new_count = current_count + 1
            dist["useCount"] = new_count

            # DSH-135 & DSH-139 生命周期机制【2026-10-25 取消】：
            # 用户口径「发送就是发送」—— 手机端点平台按钮只做使用记录，
            # 不再排首发倒计时、不再因为倒计时到期把作品从货架搬走。
            # 保留字段仅用于历史统计展示，一律不再写入新的 expireAtMs。
            now_ms = int(time.time() * 1000)
            retention_duration_ms = 0

            # 历史遗留倒计时不再继承（统一视为无生命周期），避免老作品继续被隐藏/搬走
            has_active_lifecycle = False

            if not has_active_lifecycle:
                # 之前没有活跃倒计时（或已过期）：仅当本次显式要求保留时长时，才开启倒计时
                if retention_duration_ms > 0:
                    dist["firstSharedAtMs"] = now_ms
                    dist["expireAtMs"] = now_ms + retention_duration_ms
                    dist["originDevice"] = device_name
            else:
                # 继承原有首发生命周期：绝对保留原有 firstSharedAtMs、expireAtMs 与 originDevice！
                # 任何第二台设备的使用，绝不允许重置倒计时时间轴或覆盖首发设备标识
                pass

            # DSH-137: 记录具体分发的文案版本标签
            dispatched_versions = dist.get("dispatchedVersions", [])
            if version_tag and version_tag not in dispatched_versions:
                dispatched_versions.append(version_tag)
            dist["dispatchedVersions"] = dispatched_versions

            dispatched_list = dist.get("dispatchedTo", [])
            record_str = f"{device_name} ({platform} @ {time.strftime('%Y-%m-%d %H:%M:%S')})"
            if record_str not in dispatched_list:
                dispatched_list.append(record_str)
            dist["dispatchedTo"] = dispatched_list
            dist["lastDispatchedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S+08:00")
            dist["status"] = f"已使用{new_count}次"
            # 2026-10-27 定标：记录「最近一次被使用」的时间戳。
            # 手机端排序要用它把「最新用过的」严格置顶；firstSharedAtMs 只记首次，重复发送不会变。
            dist["lastUsedAtMs"] = int(time.time() * 1000)

            try:
                atomic_write_json(tag_file, tag_data, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[Warn] Failed to write tag file: {e}")

            # 同步写回 manifest.json（如果存在）
            manifest_file = os.path.join(dir_path, "manifest.json")
            if os.path.exists(manifest_file):
                try:
                    with open(manifest_file, "r", encoding="utf-8-sig") as mfp:
                        m_data = json.load(mfp)
                    m_data["distribution"] = dist
                    m_data["used"] = True
                    atomic_write_json(manifest_file, m_data, ensure_ascii=False, indent=2)
                except Exception as _me:
                    print(f"[Warn] Failed to sync manifest.json: {_me}")

            log_file = _get_device_usage_log_file(self.scanner.root)
            try:
                exists = os.path.exists(log_file)
                with open(log_file, "a", encoding="utf-8") as fp:
                    if not exists:
                        fp.write("时间,设备名,源作品,使用次数,平台,操作\n")
                    fp.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')},{device_name},{work_id},{new_count},{platform},手机在线直用打标\n")
            except Exception as e:
                print(f"[Warn] Failed to write usage log: {e}")

            # 【2026-10-25 取消自动搬家】手机端发送后作品原地不动：
            # 只有显式 forceMove（管理端/脚本）才搬；否则一律留在货架。
            # 归档容器 `_已发送` 只由电脑端发送成功后搬运（见 windows-native/main.cpp）。
            moved = False
            target_dest_path = ""
            max_u = int(target_work.get("maxUses") or 2)
            force_move = bool(req.get("forceMove", False))
            should_move = bool(force_move or new_count >= max_u)

            if should_move and new_count >= 1:
                ok, target_dest_path, move_msg = self._move_work_to_stage1(target_work, device_name, "use_auto_dispatched")
                moved = ok
                if moved:
                    # 联动清理：自动物理清除所有指向该本体的软链接镜像
                    try:
                        cleanup_junctions_for_source(dir_path, self.scanner.root)
                    except Exception as _ce:
                        print(f"[Warn] 清理关联软链接失败: {_ce}")

            msg = f"已记录第 {new_count} 次使用" + ("，已移入「_已发送」" if moved else "，作品保留在货架（手机端发送不归档）")

            max_u = int(target_work.get("maxUses") or 10)
            rem_uses = max(0, max_u - new_count)
            last_used_ms = dist.get("lastUsedAtMs", now_ms)
            status_label = "已发送" if new_count >= 2 else "已发1次"

            def _apply_use(w: Dict[str, Any]) -> None:
                w["useCount"] = new_count
                w["used"] = True
                w["maxUses"] = max_u
                w["remainingUses"] = rem_uses
                w["statusLabel"] = status_label
                w["dispatchedTo"] = list(dispatched_list)
                w["dispatchedVersions"] = list(dispatched_versions)
                w["firstSharedAtMs"] = dist.get("firstSharedAtMs", 0)
                w["expireAtMs"] = 0
                w["lastUsedAtMs"] = last_used_ms
                w["originDevice"] = dist.get("originDevice", "")

            _apply_use(target_work)
            if moved:
                self.scanner.apply_work_mutation_in_memory(
                    work_id,
                    remove=True,
                    remove_source_path=dir_path,
                    moved_work=target_work,
                    clear_stage_cache=True,
                    schedule_bg_scan=True,
                )
            else:
                self.scanner.apply_work_mutation_in_memory(
                    work_id,
                    _apply_use,
                    match_source_path=dir_path,
                    clear_stage_cache=False,
                    schedule_bg_scan=True,
                )

            self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "useCount": new_count,
                "remainingUses": rem_uses,
                "moved": moved,
                "targetPath": target_dest_path,
                "message": msg,
                "dispatchedTo": dispatched_list,
                "firstSharedAtMs": dist.get("firstSharedAtMs", 0),
                # 【2026-10-25】倒计时机制取消：恒回 0，手机端就不会再隐藏/归档任何作品
                "expireAtMs": 0,
                "originDevice": dist.get("originDevice", ""),
                "dispatchedVersions": dist.get("dispatchedVersions", [])
            })
            return

        if path == "/api/online/reset-work":
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                content_length = 0
            if not 0 < content_length <= 8192:
                return self.send_json(400, {"ok": False, "message": "重置请求格式无效"})
            body = self.rfile.read(content_length)
            if not self._local_admin_request() and not self._approved_lan_request("POST", body):
                return self.send_json(403, {"ok": False, "code": "device_approval_required",
                                            "message": "请在电脑相册批准这台手机，再重置作品状态"})
            if not self._local_admin_request() and getattr(self, "_lan_permission", "rw") != "rw":
                return self.send_json(403, {"ok": False, "code": "device_readonly",
                                            "message": "该设备当前为只读权限，禁止重置作品状态"})
            try:
                req = json.loads(body)
            except (ValueError, UnicodeError):
                req = None
            if not isinstance(req, dict) or not isinstance(req.get("workId"), str):
                return self.send_json(400, {"ok": False, "message": "重置请求缺少作品编号"})

            work_id = req.get("workId", "").strip()
            if not work_id:
                self.send_error(400, "Missing workId")
                return

            # 多重容错寻址：原ID -> 剥离软链接镜像ID -> 阶段库寻址
            target_work = self.scanner.get_work(work_id)
            if not target_work and "__link_" in work_id:
                target_work = self.scanner.get_work(work_id.split("__link_")[0])
            if not target_work:
                target_work = self.scanner.resolve_stage_work(work_id)

            if not target_work:
                self.send_error(404, "Work not found")
                return

            dir_path = target_work["path"]
            is_link = target_work.get("is_symlink", False) or is_junction_or_symlink(dir_path)

            if is_link:
                # 【软链接镜像重置】：定位到物理真源目录重置元数据，但绝对不摘除货架上的软链接
                source_p = target_work.get("source_path") or resolve_junction_source(dir_path)
                if source_p and os.path.isdir(source_p):
                    dir_path = source_p


            tag_file = os.path.join(dir_path, "作品标签.json")
            if os.path.exists(tag_file):
                try:
                    with open(tag_file, "r", encoding="utf-8-sig") as fp:
                        tag_data = json.load(fp)
                    if "distribution" in tag_data and isinstance(tag_data["distribution"], dict):
                        tag_data["distribution"]["useCount"] = 0
                        tag_data["distribution"]["dispatchedTo"] = []
                        tag_data["distribution"]["dispatchedVersions"] = []
                        tag_data["distribution"]["firstSharedAtMs"] = 0
                        tag_data["distribution"]["lastUsedAtMs"] = 0
                        tag_data["distribution"]["expireAtMs"] = 0
                        tag_data["distribution"]["originDevice"] = ""
                        tag_data["distribution"]["status"] = "待发手机"
                    atomic_write_json(tag_file, tag_data, ensure_ascii=False, indent=2)
                except Exception as e:
                    print(f"Error resetting tags: {e}")

            manifest_file = os.path.join(dir_path, "manifest.json")
            if os.path.exists(manifest_file):
                try:
                    with open(manifest_file, "r", encoding="utf-8-sig") as fp:
                        manifest = json.load(fp)
                    if isinstance(manifest, dict):
                        manifest["useCount"] = 0
                        manifest["used"] = False
                        if isinstance(manifest.get("distribution"), dict):
                            manifest["distribution"]["useCount"] = 0
                            manifest["distribution"]["dispatchedTo"] = []
                            manifest["distribution"]["dispatchedVersions"] = []
                            manifest["distribution"]["firstSharedAtMs"] = 0
                            manifest["distribution"]["lastUsedAtMs"] = 0
                            manifest["distribution"]["expireAtMs"] = 0
                            manifest["distribution"]["originDevice"] = ""
                            manifest["distribution"]["status"] = "待发手机"
                        manifest["resetAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
                        atomic_write_json(manifest_file, manifest, ensure_ascii=False, indent=2)
                except Exception as e:
                    print(f"Error resetting manifest: {e}")

            moved = False
            move_message = ""
            new_path = dir_path
            try:
                stage1_base = os.path.join(self.scanner.root, self.scanner.STAGE1_FOLDER)
                if os.path.abspath(dir_path).startswith(os.path.abspath(stage1_base)):
                    moved, new_path, move_message = self._move_work_to_stage0(target_work)
                else:
                    move_message = "作品不在「_已发送1次」，跳过回迁"
            except Exception as move_ex:
                move_message = f"回迁异常（计数已归零，不影响重置结果）: {move_ex}"

            # 极速局部内存原子更新（毫秒级响应，彻底消灭 13 秒全盘扫描阻塞与超时）：
            max_u = int(target_work.get("maxUses") or 10)
            orig_shelf = target_work.get("shelf") or target_work.get("destination") or ""
            target_work["useCount"] = 0
            target_work["used"] = False
            target_work["maxUses"] = max_u
            target_work["remainingUses"] = max_u
            target_work["statusLabel"] = ""
            target_work["dispatchedTo"] = []
            target_work["dispatchedVersions"] = []
            target_work["firstSharedAtMs"] = 0
            target_work["lastUsedAtMs"] = 0
            target_work["expireAtMs"] = 0
            target_work["originDevice"] = ""
            target_work["stage"] = "已发送0次"
            if not is_link:
                target_work["path"] = new_path
                shelf_candidate = os.path.basename(os.path.dirname(new_path))
                target_work["shelf"] = shelf_candidate
                target_work["folder"] = shelf_candidate
            elif orig_shelf:
                target_work["shelf"] = orig_shelf

            with self.scanner._scan_state_lock:
                in_active = work_id in self.scanner._works_by_id
            if moved or not in_active:
                self.scanner.apply_work_mutation_in_memory(
                    work_id,
                    insert_work=target_work,
                    clear_stage_cache=True,
                    schedule_bg_scan=True,
                )
            else:
                def _apply_reset(w: Dict[str, Any]) -> None:
                    w["useCount"] = 0
                    w["used"] = False
                    w["maxUses"] = max_u
                    w["remainingUses"] = max_u
                    w["statusLabel"] = ""
                    w["dispatchedTo"] = []
                    w["dispatchedVersions"] = []
                    w["firstSharedAtMs"] = 0
                    w["lastUsedAtMs"] = 0
                    w["expireAtMs"] = 0
                    w["originDevice"] = ""
                    w["stage"] = "已发送0次"
                    if not is_link:
                        w["path"] = target_work["path"]
                        w["shelf"] = target_work["shelf"]
                        w["folder"] = target_work["folder"]
                    elif orig_shelf:
                        w["shelf"] = orig_shelf

                self.scanner.apply_work_mutation_in_memory(
                    work_id,
                    _apply_reset,
                    match_source_path=dir_path,
                    clear_stage_cache=True,
                    schedule_bg_scan=True,
                )

            self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "useCount": 0,
                "remainingUses": max_u,
                "moved": moved,
                "newPath": new_path,
                "message": "已重置为待首发状态" + (f"；{move_message}" if move_message else ""),
            })
            return

        if path in ("/api/online/delete-work", "/api/online/delete"):
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body)
            except Exception:
                self.send_error(400, "Invalid JSON")
                return

            work_id = req.get("workId") or req.get("id") or ""
            work_id = work_id.strip()
            device_name = req.get("deviceName", "移动相册客户端")
            remark = str(req.get("remark", "") or "").strip()

            if not work_id:
                self.send_error(400, "Missing workId")
                return

            target_work = self.scanner.get_work(work_id)
            if not target_work and "__link_" in work_id:
                target_work = self.scanner.get_work(work_id.split("__link_")[0])
            if not target_work:
                stage_hit = self.scanner.resolve_stage_work(work_id)
                if stage_hit and stage_hit.get("folder") in (
                    self.scanner.GARBAGE_FOLDER, HR_GARBAGE_FOLDER,
                    self.scanner.STAGE1_FOLDER, HR_SENT_FOLDER,
                ):
                    self.send_json(200, {
                        "ok": True,
                        "alreadyArchived": True,
                        "workId": work_id,
                        "action": "already_archived",
                        "message": f"作品已在电脑端「{stage_hit.get('folder')}」归档",
                        "targetPath": stage_hit.get("path", ""),
                        "remainingWorks": self.scanner.snapshot_count(),
                    })
                    return
                if stage_hit:
                    target_work = stage_hit
            if not target_work:
                self.send_json(404, {"ok": False, "code": "work_not_found", "error": "作品不存在或已被移除", "message": "作品不存在或已被移除"})
                return

            dir_path = target_work["path"]
            is_hr = is_hr_work(target_work)
            is_link = (target_work.get("is_symlink", False) or is_junction_or_symlink(dir_path)) and not is_hr

            if is_link:
                # 【软链接镜像删除（仅限普通跨城市软链接镜像）】：
                # 仅解绑当前副货架上的软链接，绝对不污染/移走主货架物理本体！
                unlink_ok, unlink_msg = unlink_junction(dir_path, self.scanner.root)
                remaining_after_unlink = self.scanner.apply_work_mutation_in_memory(
                    work_id,
                    remove=True,
                    clear_stage_cache=False,
                    schedule_bg_scan=True,
                )
                self.send_json(200, {
                    "ok": True,
                    "workId": work_id,
                    "isSymlink": True,
                    "action": "junction_unlinked",
                    "message": "软链接镜像已从当前货架安全解绑移除，物理本体保留在原货架不受影响",
                    "remainingWorks": remaining_after_unlink
                })
                return

            # 【2026-11-06 / 2026-11-17 规则】删除落点按「有没有用过」分流：
            #   普通作品：
            #     用过 → 移入 `_已发送`
            #     没用过 → 移入 `_垃圾作品样本`
            #   HR 作品（独立回收站，携程和微信用不到，物理隔离防污染）：
            #     用过 → 移入 `_HR已发送`
            #     没用过 → 移入 `_HR垃圾作品样本`
            used_before = self._work_has_been_used(target_work)
            if is_hr:
                if used_before:
                    ok, target_dest, action_desc = self.scanner.move_work_to_stage1(
                        target_work, device_name, "deleted_after_use", target_folder=HR_SENT_FOLDER)
                    action = "archived_to_hr_sent"
                else:
                    ok, target_dest, action_desc = self._move_work_to_garbage(
                        target_work, device_name, remark, target_folder=HR_GARBAGE_FOLDER)
                    action = "garbage_deleted_to_hr_trash"
            else:
                if used_before:
                    ok, target_dest, action_desc = self.scanner.move_work_to_stage1(
                        target_work, device_name, "deleted_after_use")
                    action = "archived_to_sent"
                else:
                    ok, target_dest, action_desc = self._move_work_to_garbage(
                        target_work, device_name, remark)
                    action = "garbage_deleted"
            if not ok:
                self.send_json(200, {"ok": False, "error": action_desc})
                return

            # 联动清理：仅非 generic 模式存在软链接镜像，放到后台线程执行，避免删除接口阻塞全盘扫描
            if self.scanner.library_profile != "generic":
                def _bg_cleanup_junctions(src_path, root_path):
                    try:
                        cleanup_junctions_for_source(src_path, root_path)
                    except Exception as _ce:
                        print(f"[Warn] 清理关联软链接失败: {_ce}")
                threading.Thread(
                    target=_bg_cleanup_junctions,
                    args=(dir_path, self.scanner.root),
                    daemon=True,
                ).start()

            remaining_after_del = self.scanner.apply_work_mutation_in_memory(
                work_id,
                remove=True,
                remove_source_path=dir_path,
                moved_work=target_work,
                clear_stage_cache=True,
                schedule_bg_scan=True,
            )

            # 触发电脑端统一通知（异步不阻塞）
            try:
                def _do_desktop_notify(clean_title, dest_desc, dev_name, is_used, hr_flag):
                    try:
                        import sys
                        notify_dir = os.environ["DSH_NOTIFICATION_DIR"]
                        if notify_dir not in sys.path:
                            sys.path.insert(0, notify_dir)
                        from unified_notify import unified_notify
                        st = "info" if is_used else "warning"
                        tag = "【HR专属】" if hr_flag else ""
                        msg = f"手机端已删除{tag}《{clean_title}》\n已物理移入：{dest_desc}\n操作设备：{dev_name}"
                        unified_notify(msg, title=f"手机相册{tag}操作通知", status=st, channels=["desktop"])
                    except Exception as _ne:
                        print(f"[Warn] unified_notify error: {_ne}")

                clean_t = target_work.get("title") or target_work.get("rawTitle") or work_id
                if is_hr:
                    dest_str = f"HR专属归档「{HR_SENT_FOLDER}」" if used_before else f"HR专属垃圾库「{HR_GARBAGE_FOLDER}」"
                else:
                    dest_str = f"「{SENT_FOLDER}」归档" if used_before else "「_垃圾作品样本」"
                threading.Thread(target=_do_desktop_notify, args=(clean_t, dest_str, device_name, used_before, is_hr), daemon=True).start()
            except Exception as _te:
                print(f"[Warn] Failed to launch notify thread: {_te}")

            self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "isHr": is_hr,
                "action": action,
                "usedBeforeDelete": used_before,
                "message": action_desc,
                "targetPath": target_dest,
                "remark": remark,
                "remainingWorks": remaining_after_del
            })
            return

        if path in ("/api/online/delete-image", "/api/online/delete-single-image"):
            # DSH-141: 预览界面直接删除单张图片（零丢失安全物理备份至 _垃圾作品样本/_deleted_images/）
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body)
            except Exception:
                self.send_error(400, "Invalid JSON")
                return

            work_id = (req.get("workId") or req.get("id") or "").strip()
            image_name = (req.get("image") or req.get("imageName") or req.get("filename") or "").strip()
            device_name = (req.get("deviceName") or req.get("device") or "移动相册客户端").strip()

            if not work_id or not image_name:
                self.send_json(200, {"ok": False, "error": "缺少作品ID或图片文件名"})
                return

            target_work = self.scanner.get_work(work_id)
            if not target_work and "__link_" in work_id:
                target_work = self.scanner.get_work(work_id.split("__link_")[0])
            if not target_work:
                target_work = self.scanner.resolve_stage_work(work_id)
            if not target_work:
                self.send_json(200, {"ok": False, "error": "作品不存在或已被移除"})
                return

            ok, msg, remaining_images = self._delete_single_image(target_work, image_name, device_name)
            self.send_json(200, {
                "ok": ok,
                "workId": work_id,
                "image": image_name,
                "message": msg if ok else "",
                "error": "" if ok else msg,
                "remainingImages": remaining_images
            })
            return

        if path == "/api/online/restore":
            # 在线回收站「恢复」：两个 Tab 都适用，移回「已发送0次」+ 次数归零 + 撤销垃圾标记
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body)
            except Exception:
                self.send_error(400, "Invalid JSON")
                return

            work_id = (req.get("workId") or "").strip()
            device_name = (req.get("device") or "手机端在线回收站").strip()
            target_work = self.scanner.resolve_stage_work(work_id)
            if not target_work:
                self.send_json(404, {"ok": False, "workId": work_id,
                                     "message": "作品不存在（可能已被恢复或移走），请刷新后重试"})
                return

            ok, target_dest, msg = self._restore_work_to_stage0(target_work, device_name)
            if not ok:
                return self.send_json(500, {
                    "ok": False,
                    "workId": work_id,
                    "action": "restore",
                    "message": msg or "恢复失败",
                })

            # 局部内存更新 + 作废回收站缓存 + 后台异步对账（秒回不阻塞）
            target_work["useCount"] = 0
            target_work["used"] = False
            target_work["remainingUses"] = int(target_work.get("maxUses") or 10)
            target_work["statusLabel"] = ""
            target_work["dispatchedTo"] = []
            target_work["dispatchedVersions"] = []
            target_work["path"] = target_dest
            target_work["stage"] = "已发送0次"
            shelf_cand = os.path.basename(os.path.dirname(target_dest))
            target_work["shelf"] = shelf_cand
            target_work["destination"] = shelf_cand
            target_work["folder"] = shelf_cand
            self.scanner.apply_work_mutation_in_memory(
                work_id,
                insert_work=target_work,
                clear_stage_cache=True,
                schedule_bg_scan=True,
            )

            self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "action": "restore",
                "message": msg,
                "targetPath": target_dest,
                "useCount": 0,
            })
            return

        if path == "/api/online/remark-garbage":
            # 允许对垃圾特点标注人工判断（写入 quality_tag.json + manifest.json）
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body)
            except Exception:
                self.send_error(400, "Invalid JSON")
                return

            work_id = (req.get("workId") or "").strip()
            remark = (req.get("remark") or "").strip()
            device_name = (req.get("device") or "手机端在线回收站").strip()
            target_work = self.scanner.resolve_stage_work(work_id)
            if not target_work:
                self.send_json(404, {"ok": False, "workId": work_id, "message": "作品不存在，请刷新后重试"})
                return

            ok, msg = self._annotate_garbage(target_work, remark, device_name)
            if ok:
                self._log_stage_move(self.scanner.root, device_name, work_id,
                                     target_work["path"], target_work["path"],
                                     int(target_work.get("useCount", 0) or 0),
                                     "remark_garbage", remark)
            self.send_json(200 if ok else 500, {
                "ok": ok,
                "workId": work_id,
                "action": "remark_garbage",
                "remark": remark,
                "message": msg,
            })
        # ===== DSH-138: 手机端长按文案编辑在线写回真源 =====
        if path == "/api/online/update-copy":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                req = json.loads(raw_body)
            except Exception:
                self.send_error(400, "Invalid JSON")
                return

            work_id = (req.get("workId") or "").strip()
            updated_copy = req.get("updatedCopy", "")
            device_name = (req.get("device") or req.get("deviceName") or "移动端").strip()
            version_key = (req.get("versionKey") or req.get("versionTag") or "").strip()

            if not work_id:
                self.send_json(400, {"ok": False, "message": "缺少 workId"})
                return

            # 防空壳防御：至少 30 个有效字符
            if not updated_copy or len(updated_copy.strip()) < 30:
                self.send_json(400, {
                    "ok": False,
                    "message": "文案内容过少（至少30字），为防止误删破坏已拦截保存",
                    "length": len(updated_copy.strip()) if updated_copy else 0
                })
                return

            target_work = self.scanner.get_work(work_id)
            if not target_work and "__link_" in work_id:
                target_work = self.scanner.get_work(work_id.split("__link_")[0])
            if not target_work:
                target_work = self.scanner.resolve_stage_work(work_id)

            if not target_work:
                self.send_json(404, {"ok": False, "message": "作品不存在或已下架"})
                return

            dir_path = target_work.get("path")
            if not dir_path or not os.path.isdir(dir_path):
                self.send_json(404, {"ok": False, "message": "作品物理目录不存在"})
                return

            copy_file = os.path.join(dir_path, "文案.txt")

            final_text_to_write = updated_copy
            # 若原文件存在，先做备份并智能判定多槽位定向替换
            try:
                if os.path.exists(copy_file):
                    shutil.copy2(copy_file, copy_file + ".bak")
                    with open(copy_file, "r", encoding="utf-8-sig") as fp:
                        orig_text = fp.read()
                    final_text_to_write = splice_platform_copy(orig_text, version_key, updated_copy)
            except Exception as e:
                print(f"[Warn] 备份或解析原文案失败: {e}")

            # 写入文案真源（原子写入防断电损坏）
            try:
                tmp_file = copy_file + ".tmp"
                with open(tmp_file, "w", encoding="utf-8") as fp:
                    fp.write(final_text_to_write)
                if os.path.exists(copy_file):
                    os.replace(tmp_file, copy_file)
                else:
                    os.rename(tmp_file, copy_file)
            except Exception as e:
                return self.send_json(500, {"ok": False, "message": f"物理写盘失败: {e}"})

            # 更新内存缓存与时间戳（并同步更新快照 + 作废 wire 缓存）
            now_edit_ms = int(time.time() * 1000)
            target_work["copyText"] = final_text_to_write
            target_work["hasCopyText"] = True
            target_work["updatedAt"] = now_edit_ms
            self.scanner.apply_work_mutation_in_memory(
                work_id,
                lambda w: w.update({
                    "copyText": final_text_to_write,
                    "hasCopyText": True,
                    "updatedAt": now_edit_ms,
                }),
                match_source_path=dir_path,
                clear_stage_cache=False,
                schedule_bg_scan=False,
            )

            # 更新作品标签与操作记录
            tag_file = os.path.join(dir_path, "作品标签.json")
            tag_data = {}
            if os.path.exists(tag_file):
                try:
                    with open(tag_file, "r", encoding="utf-8-sig") as fp:
                        tag_data = json.load(fp)
                except Exception:
                    tag_data = {}
            if "copy_edits" not in tag_data or not isinstance(tag_data["copy_edits"], list):
                tag_data["copy_edits"] = []
            tag_data["copy_edits"].append({
                "device": device_name,
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "version": version_key,
                "length": len(updated_copy)
            })
            try:
                atomic_write_json(tag_file, tag_data, ensure_ascii=False, indent=2)
            except Exception:
                pass

            self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "message": "文案已成功同步保存至电脑真源，多端刷新即生效",
                "charCount": len(updated_copy),
                "device": device_name
            })
            return

        # ===== 设备注册（直接白名单 · 下载即用）=====
        if path == "/api/online/device-register":
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                client_ip = self.client_address[0] if self.client_address else ""
                req = json.loads(raw_body) if raw_body.strip() else {}
            except Exception:
                self.send_error(400, "Invalid JSON body")
                return
            return self._handle_device_register(req)

        # ===== PC 端 revoke 设备（POST · share.html 触发）=====
        if path.startswith("/api/online/authorized-devices/") and path.endswith("/revoke"):
            content_length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
            try:
                client_ip = self.client_address[0] if self.client_address else ""
                req = json.loads(raw_body) if raw_body.strip() else {}
            except Exception:
                self.send_error(400, "Invalid JSON")
                return
            device_id = path.split("/")[4]
            return self._handle_revoke(device_id, req)

        self.send_error(404, "Not Found")

    # ========================================================================
    # 设备注册 / 白名单管理（默认放行所有设备 · Phase 3 简化版）
    # ========================================================================
    # 设计决定（用户最终拍板）：
    #   - 不扫码 / 不弹框 / 不轮询；新设备首次连接时直接加入白名单
    #   - 后续同一 device_id 来访自动放行 + 更新 last_seen
    #   - PC 端 share.html 可查看白名单 + 单台 revoke
    #   - 白名单持久化到 ~/.device-share-hub-authorized-devices.json
    # ========================================================================

    def _handle_device_register(self, req: Dict[str, Any]) -> None:
        """POST /api/online/device-register {device_id, device_name} →
        默认放行所有设备：写入/更新白名单，立即返回 ok。
        后续移动端只需在首次启动时 POST 一次，之后凭 device_id 自动续期。
        """
        device_id = (req.get("device_id") or "").strip()
        device_name = (req.get("device_name") or "未命名设备").strip()
        if not device_id or len(device_id) < 8:
            self.send_json(400, {"ok": False, "message": "device_id 缺失或过短"})
            return

        client_ip = self.client_address[0] if self.client_address else ""
        user_agent = str(self.headers.get("User-Agent") or "")
        device_name = resolve_friendly_device_name(device_name, user_agent, client_ip)
        now = int(time.time())

        with AUTHORIZED_DEVICES_LOCK:
            devices = load_authorized_devices()
            existing = devices.get(device_id)
            if existing:
                existing["last_seen_at"] = now
                existing["last_seen_ip"] = client_ip
                if user_agent and not existing.get("user_agent"):
                    existing["user_agent"] = user_agent
                if existing.get("device_name") != device_name and device_name:
                    existing["device_name"] = device_name
                perm = admin_console.normalize_permission(existing)
                devices[device_id] = existing
                is_new = False
            else:
                # 新发现设备默认设为禁止，需管理员在工作相册权限页改为「可读可写」或「只读」
                devices[device_id] = {
                    "device_name": device_name,
                    "permission": "banned",
                    "approved_at": 0,
                    "last_seen_at": now,
                    "last_seen_ip": client_ip,
                    "user_agent": user_agent,
                }
                perm = "banned"
                is_new = True
            save_authorized_devices(devices)

        allowed = perm in ("rw", "ro")
        if is_new:
            print(f"🔒 [whitelist] 新设备已登记（默认禁止）：{device_name} ({device_id[:8]}…) 来自 {client_ip}")
        else:
            print(f"🔄 [whitelist] 已知设备续期：{device_name} ({device_id[:8]}…, perm={perm}) 来自 {client_ip}")

        self.send_json(200, {
            "ok": True,
            "device_id": device_id,
            "device_name": device_name,
            "permission": perm,
            "authorized": allowed,
            "is_new": is_new,
            "message": "新设备默认禁止，请在电脑端开启可读可写或只读" if not allowed else "欢迎回来，已在名单中",
        })

    def _handle_authorized_devices_get(self, query: Dict[str, List[str]]) -> None:
        """GET /api/online/authorized-devices → 列出已授权设备（share.html 用）。
        本机访问校验，避免被局域网外人枚举。"""
        client_ip = self.client_address[0] if self.client_address else ""
        if client_ip not in ("127.0.0.1", "::1", get_local_ip()):
            self.send_json(403, {"ok": False, "message": "仅允许本机访问"})
            return
        with AUTHORIZED_DEVICES_LOCK:
            devices = load_authorized_devices()
        # 排序：最近活跃优先
        ordered = sorted(
            [{"device_id": did, **info} for did, info in devices.items()],
            key=lambda x: x.get("last_seen_at", 0),
            reverse=True,
        )
        self.send_json(200, {"ok": True, "devices": ordered})

    def _handle_revoke(self, device_id: str, req: Dict[str, Any]) -> None:
        """POST /api/online/authorized-devices/{id}/revoke → 从白名单移除。"""
        client_ip = self.client_address[0] if self.client_address else ""
        if client_ip not in ("127.0.0.1", "::1", get_local_ip()):
            self.send_json(403, {"ok": False, "message": "仅允许本机访问"})
            return
        with AUTHORIZED_DEVICES_LOCK:
            devices = load_authorized_devices()
            removed = devices.pop(device_id, None)
            if removed:
                save_authorized_devices(devices)
                print(f"🚫 [whitelist] 移除已授权设备：{removed.get('device_name', device_id[:8])} ({device_id[:8]}…)")
        self.send_json(200, {"ok": True, "removed": removed is not None, "device_id": device_id})

    def _handle_static_html(self, filename: str) -> None:
        """返回脚本同目录下的静态控制台页面（share.html / live_studio.html）。"""
        page_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
        if not os.path.exists(page_path):
            self.send_error(503, f"{filename} not deployed")
            return
        try:
            with open(page_path, "r", encoding="utf-8-sig") as fp:
                html = fp.read()
        except OSError:
            self.send_error(500, f"{filename} read failed")
            return
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    _admin_device_cache_lock = threading.Lock()
    _admin_lan_devices: List[Dict[str, Any]] = []
    _admin_lan_at: float = 0.0
    _admin_cloud_devices: Dict[str, Any] = {}
    _admin_cloud_at: float = 0.0
    _admin_cloud_refreshing: bool = False
    _admin_lan_refreshing: bool = False
    _win_menu_sync_lock = threading.Lock()
    ADMIN_DEVICE_CACHE_TTL = 30.0

    @classmethod
    def _merge_device_list(cls, lan_list, cloud_by_id, auth_map):
        lan_by_id = {}
        for d in lan_list or ():
            did = str(d.get("deviceId") or d.get("id") or "").strip()
            if did:
                lan_by_id[did] = d

        all_ids = list(dict.fromkeys((*lan_by_id.keys(), *auth_map.keys(), *cloud_by_id.keys())))
        result = []
        for did in all_ids:
            auth_item = auth_map.get(did, {})
            lan_item = lan_by_id.get(did)
            cloud_item = cloud_by_id.get(did)
            original_name = resolve_friendly_device_name(
                (lan_item or {}).get("name")
                or (cloud_item or {}).get("name")
                or auth_item.get("device_name")
                or "",
                auth_item.get("user_agent", ""),
                (lan_item or {}).get("ip") or auth_item.get("last_seen_ip") or "",
            )
            alias = repair_mojibake_text(auth_item.get("alias") or "")
            perm = admin_console.normalize_permission(auth_item)
            if (
                cloud_item is not None
                and "remoteAllowed" in cloud_item
                and perm == "banned"
                and cloud_item.get("remoteAllowed")
                and not auth_item.get("banned_at")
                and str(auth_item.get("permission") or "").lower() != "banned"
            ):
                perm = "rw"
            online = bool((lan_item and lan_item.get("online", True)) or (cloud_item and cloud_item.get("online")))
            result.append({
                "deviceId": did,
                "shortId": admin_console.short_device_id(did),
                "originalName": original_name,
                "alias": alias,
                "displayName": alias or original_name,
                "online": online,
                "ip": (lan_item or {}).get("ip") or auth_item.get("last_seen_ip") or "",
                "port": int((lan_item or {}).get("port") or 45833),
                "permission": perm,
                "pendingCount": int(auth_item.get("pending_count") or 0),
                "lastSeen": (lan_item or {}).get("lastSeen") or "",
            })
        result.sort(key=lambda x: (0 if x["online"] else 1, -(x["pendingCount"]), x["displayName"]))
        return result

    @classmethod
    def _schedule_windows_context_menu_sync(cls, force: bool = False):
        if sys.platform != "win32":
            return None
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("DSH_GALLERY_DISABLE_SHELL_MENU") == "1":
            return None

        def _sync_worker():
            try:
                if not cls._win_menu_sync_lock.acquire(blocking=False):
                    return
                try:
                    with AUTHORIZED_DEVICES_LOCK:
                        auth_map = load_authorized_devices()
                    peek_list, peek_at = cls.phone_cache.peek()
                    with cls._admin_device_cache_lock:
                        lan_list = (
                            list(peek_list)
                            if peek_at >= cls._admin_lan_at and peek_list
                            else list(cls._admin_lan_devices)
                        )
                        cloud_by_id = dict(cls._admin_cloud_devices)
                    devices = cls._merge_device_list(lan_list, cloud_by_id, auth_map)
                    import gallery_desktop

                    gallery_desktop.sync_windows_context_menu(devices, force=force)
                finally:
                    cls._win_menu_sync_lock.release()
            except Exception:
                pass

        t = threading.Thread(target=_sync_worker, daemon=True, name="WinContextMenuSync")
        t.start()
        return t

    @classmethod
    def _trigger_admin_lan_refresh(cls, force: bool = False) -> Optional[threading.Thread]:
        with cls._admin_device_cache_lock:
            if cls._admin_lan_refreshing:
                return None
            cls._admin_lan_refreshing = True

        def _worker():
            fetched: Optional[List[Dict[str, Any]]] = None
            try:
                res = cls.phone_cache.get(force=force)
                if isinstance(res, list):
                    fetched = list(res)
            except Exception:
                pass
            finally:
                with cls._admin_device_cache_lock:
                    if fetched is not None:
                        cls._admin_lan_devices = fetched
                    cls._admin_lan_at = time.time()
                    cls._admin_lan_refreshing = False
                cls._schedule_windows_context_menu_sync()

        t = threading.Thread(target=_worker, daemon=True, name="AdminLanRefresh")
        t.start()
        return t

    @classmethod
    def _trigger_admin_cloud_refresh(cls, bridge) -> Optional[threading.Thread]:
        if bridge is None:
            return None
        with cls._admin_device_cache_lock:
            if cls._admin_cloud_refreshing:
                return None
            cls._admin_cloud_refreshing = True

        def _worker():
            fetched: Optional[Dict[str, Any]] = None
            try:
                status, _, raw = bridge._http("/v1/devices", token=bridge.ensure_session(), timeout=3)
                if status == 200:
                    fetched = {}
                    for item in json.loads(raw).get("devices", []):
                        if item.get("role") == "member" and not item.get("revoked"):
                            fetched[item["deviceId"]] = item
            except Exception:
                pass
            finally:
                with cls._admin_device_cache_lock:
                    if fetched is not None:
                        cls._admin_cloud_devices = fetched
                    cls._admin_cloud_at = time.time()
                    cls._admin_cloud_refreshing = False
                cls._schedule_windows_context_menu_sync()

        t = threading.Thread(target=_worker, daemon=True, name="AdminCloudRefresh")
        t.start()
        return t

    def _aggregate_admin_devices(self, refresh=False):
        with AUTHORIZED_DEVICES_LOCK:
            auth_map = load_authorized_devices()
        cls = type(self)
        now = time.time()

        if refresh:
            threads = []
            t_lan = cls._trigger_admin_lan_refresh(force=True)
            if t_lan is not None:
                threads.append(t_lan)
            if self.bridge:
                t_cloud = cls._trigger_admin_cloud_refresh(self.bridge)
                if t_cloud is not None:
                    threads.append(t_cloud)
            deadline = time.monotonic() + 1.5
            for t in threads:
                rem = deadline - time.monotonic()
                if rem > 0:
                    t.join(timeout=rem)
            peek_list, peek_at = self.phone_cache.peek()
            with cls._admin_device_cache_lock:
                lan_list = list(peek_list) if peek_at >= cls._admin_lan_at and peek_list else list(cls._admin_lan_devices)
                cloud_by_id = dict(cls._admin_cloud_devices)
        else:
            peek_list, peek_at = self.phone_cache.peek()
            with cls._admin_device_cache_lock:
                lan_at = max(peek_at, cls._admin_lan_at)
                lan_list = list(peek_list) if peek_at >= cls._admin_lan_at and peek_list else list(cls._admin_lan_devices)
                cloud_by_id = dict(cls._admin_cloud_devices)
                cloud_at = cls._admin_cloud_at
            if lan_at <= 0.0 or (now - lan_at) >= self.phone_cache.ttl:
                cls._trigger_admin_lan_refresh(force=False)
            if self.bridge and (cloud_at <= 0.0 or (now - cloud_at) >= cls.ADMIN_DEVICE_CACHE_TTL):
                cls._trigger_admin_cloud_refresh(self.bridge)

        return cls._merge_device_list(lan_list, cloud_by_id, auth_map)

    def _current_admin_settings_snapshot(self):
        try:
            cfg = gallery_settings.load_settings()
        except Exception:
            cfg = dict(gallery_settings.DEFAULTS)
        if self.managed is not None:
            cfg.update({k: v for k, v in self.managed.items() if k in cfg})
        if self.scanner is not None and self.scanner.root:
            cfg["root"] = self.scanner.root
        cfg["autostart"] = admin_console.query_autostart_enabled()
        return cfg

    def _handle_admin_get(self, path, query):
        if not self._local_admin_request():
            return self.send_json(403, {"ok": False, "error": "Local administrator access required"})
        if path == "/api/admin/devices":
            refresh = query.get("refresh", ["0"])[0] == "1"
            return self.send_json(200, {"ok": True, "devices": self._aggregate_admin_devices(refresh=refresh)})
        if path == "/api/admin/transfers":
            return self.send_json(200, {"ok": True, "tasks": self._transfer_queue().list_tasks()})
        if path == "/api/admin/logs":
            cat = query.get("category", ["all"])[0]
            q = query.get("q", [""])[0]
            return self.send_json(200, {"ok": True, "events": self._admin_event_log().query(cat, q)})
        if path == "/api/admin/logs/export":
            return self.send_json(200, {"ok": True, **self._admin_event_log().export_redacted()})
        if path == "/api/admin/settings":
            cfg = self._current_admin_settings_snapshot()
            return self.send_json(200, {
                "ok": True,
                "settings": cfg,
                "service": {
                    "ok": True,
                    "port": getattr(self.server, "server_port", DEFAULT_PORT),
                    "ip": get_local_ip(),
                    "totalWorks": self.scanner.snapshot_count() if self.scanner else 0,
                    "hostId": gallery_settings.get_host_id(),
                },
            })
        return self.send_json(404, {"ok": False, "error": "未知管理接口"})

    def _handle_admin_post(self, path):
        if not self._local_admin_request():
            return self.send_json(403, {"ok": False, "error": "Local administrator access required"})
        if not self._require_admin_csrf():
            return
        if path.startswith("/api/admin/devices/") and path.endswith("/permission"):
            device_id = urllib.parse.unquote(path.split("/")[4])
            req = self._read_json_body()
            if req is None:
                return
            perm = str(req.get("permission") or "").strip().lower()
            if perm not in ("rw", "ro", "banned"):
                return self.send_json(400, {"ok": False, "error": "权限选项必须是 可读可写 / 只读 / 禁止"})
            _apply_device_permission_local(
                device_id,
                perm,
                bridge=self.bridge,
                event_log=self._admin_event_log(),
                only_if_exists=bool(req.get("onlyIfExists")),
                cascade_peers=not bool(req.get("noCascade")),
                current_port=getattr(self.server, "server_port", 0),
                event_note="联动封禁" if bool(req.get("noCascade")) and perm == "banned" else "",
            )
            return self.send_json(200, {"ok": True, "deviceId": device_id, "permission": perm})

        if path.startswith("/api/admin/devices/") and path.endswith("/alias"):
            device_id = urllib.parse.unquote(path.split("/")[4])
            req = self._read_json_body()
            if req is None:
                return
            alias = re.sub(r"[\x00-\x1f\x7f]", "", str(req.get("alias") or "")).strip()[:48]
            with AUTHORIZED_DEVICES_LOCK:
                devices = load_authorized_devices()
                item = dict(devices.get(device_id, {}))
                if alias:
                    item["alias"] = alias
                else:
                    item.pop("alias", None)
                devices[device_id] = item
                save_authorized_devices(devices)
            self._admin_event_log().record(
                "change",
                f"设备 {admin_console.short_device_id(device_id)} 备注已" + (f"设为「{alias}」" if alias else "恢复原名"),
                status="成功",
                device_id=device_id,
            )
            type(self)._schedule_windows_context_menu_sync()
            return self.send_json(200, {"ok": True, "deviceId": device_id, "alias": alias})

        if path == "/api/admin/transfers/send":
            req = self._read_json_body()
            if req is None:
                return
            target_ids = list(req.get("targetIds") or [])
            files = list(req.get("files") or [])
            local_paths = list(req.get("paths") or [])
            exclude_dirs = list(req.get("excludeDirs") or [])
            exclude_files = list(req.get("excludeFiles") or [])
            channel = str(req.get("channel") or "LAN").strip().upper()
            if channel != "LAN":
                return self.send_json(400, {"ok": False, "error": "此入口目前只支持局域网传送；没有改走其他通道"})
            all_devs = {d["deviceId"]: d for d in self._aggregate_admin_devices(refresh=False)}
            targets = [all_devs[tid] for tid in target_ids if tid in all_devs and all_devs[tid].get("online")]
            if not targets and target_ids:
                all_devs = {d["deviceId"]: d for d in self._aggregate_admin_devices(refresh=True)}
                targets = [all_devs[tid] for tid in target_ids if tid in all_devs and all_devs[tid].get("online")]
            if not targets:
                return self.send_json(400, {"ok": False, "error": "所选设备当前不在线或不存在"})
            staging = Path(os.environ.get("DSH_GALLERY_STAGING_DIR") or (gallery_settings.APP_DIR / "staging")) / uuid.uuid4().hex[:10]
            staging.mkdir(parents=True, exist_ok=True)
            mgr = self._transfer_queue()
            specs = []
            if local_paths:
                specs.extend(mgr.collect_local_file_specs(local_paths, exclude_dirs=exclude_dirs, exclude_files=exclude_files))
            for idx, item in enumerate(files):
                rel = str(item.get("relName") or item.get("name") or f"file_{idx}").replace("\\", "/").lstrip("/")
                safe_parts = [p for p in rel.split("/") if p and p not in (".", "..")]
                rel_clean = "/".join(safe_parts) or f"file_{idx}"
                if "path" in item and Path(str(item["path"])).is_file():
                    fp = Path(str(item["path"]))
                    specs.append({"name": fp.name, "relName": rel_clean, "path": str(fp), "size": fp.stat().st_size})
                elif "dataB64" in item:
                    raw = base64.b64decode(item["dataB64"])
                    dst = staging / f"{idx}_{Path(rel_clean).name}"
                    dst.write_bytes(raw)
                    specs.append({"name": dst.name, "relName": rel_clean, "path": str(dst), "size": len(raw)})
            try:
                has_dir = any(Path(str(p)).is_dir() for p in local_paths)
                pack_zip = bool(req.get("packZip")) or has_dir or (len(specs) > 1 and any("/" in str(s.get("relName") or "") for s in specs))
                task = mgr.enqueue_transfer(targets, specs, channel=channel, text=str(req.get("text") or ""), pack_zip=pack_zip)
                return self.send_json(200, {"ok": True, "task": task})
            except ValueError as exc:
                return self.send_json(400, {"ok": False, "error": str(exc)})

        if path.startswith("/api/admin/transfers/") and path.endswith("/cancel"):
            tid = urllib.parse.unquote(path.split("/")[4])
            ok = self._transfer_queue().cancel_task(tid)
            return self.send_json(200 if ok else 404, {"ok": ok})

        if path.startswith("/api/admin/transfers/") and path.endswith("/retry"):
            tid = urllib.parse.unquote(path.split("/")[4])
            try:
                task = self._transfer_queue().retry_task(tid)
            except ValueError as exc:
                return self.send_json(400, {"ok": False, "error": str(exc)})
            if task is None:
                return self.send_json(404, {"ok": False, "error": "任务不存在"})
            return self.send_json(200, {"ok": True, "task": task})

        if path == "/api/admin/settings":
            req = self._read_json_body()
            if req is None:
                return
            current = self._current_admin_settings_snapshot()
            candidate = dict(current)
            for k, v in req.items():
                if k in gallery_settings.DEFAULTS:
                    candidate[k] = v
            if candidate.get("remote_bridge") and self.bridge is None and not os.environ.get("ALBUM_RELAY_ENDPOINT"):
                if req.get("remote_bridge") is True and not current.get("remote_bridge"):
                    # Only allow turning remote on if bridge is actually available or relay key exists
                    relay_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DeviceShareHub" / "remote_catalog"
                    if not (relay_dir / "admin-identity.json").is_file():
                        return self.send_json(400, {"ok": False, "error": "尚未配置远程中继工作区，无法开启远程连接"})
            if "autostart" in req:
                actual_auto, err = admin_console.set_autostart_enabled(bool(req["autostart"]))
                if err:
                    return self.send_json(500, {"ok": False, "error": err})
                candidate["autostart"] = actual_auto
            if "keep_alive" in req:
                actual_ka, err = admin_console.set_keep_alive_state(bool(req["keep_alive"]))
                if err:
                    return self.send_json(500, {"ok": False, "error": err})
                candidate["keep_alive"] = actual_ka
            if "root" in req and str(req["root"] or "").strip():
                rpath = Path(str(req["root"]).strip())
                if not rpath.is_absolute() or not rpath.is_dir():
                    return self.send_json(400, {"ok": False, "error": "成品库目录不存在或不是有效目录"})
                candidate["root"] = str(rpath.resolve())
            if "receive_dir" in req and str(req["receive_dir"] or "").strip():
                rdir = Path(str(req["receive_dir"]).strip())
                if not rdir.is_absolute():
                    return self.send_json(400, {"ok": False, "error": "接收目录必须是完整路径"})
                rdir.mkdir(parents=True, exist_ok=True)
                candidate["receive_dir"] = str(rdir.resolve())
            try:
                gallery_settings.save_settings(candidate)
            except ValueError as exc:
                return self.send_json(400, {"ok": False, "error": str(exc)})
            if self.managed is not None:
                self.managed.update(candidate)
            if "root" in req and candidate.get("root") and self.scanner is not None and self.scanner.root != candidate["root"]:
                self.scanner.root = candidate["root"]
                self.scanner.scan(force=True)
            if "profile" in req and self.scanner is not None:
                target_prof = "generic" if candidate["profile"] == "folders" else "legacy"
                legacy_w = (target_prof == "legacy") or bool(candidate.get("legacy_writes"))
                self.scanner.enable_legacy_writes = legacy_w
                self.scanner.enable_source_compare = legacy_w
                if self.scanner.library_profile != target_prof:
                    self.scanner.library_profile = target_prof
                    self.scanner.scan(force=True)
            self._admin_event_log().record("change", "本机设置已保存", status="成功")
            return self.send_json(200, {
                "ok": True,
                "settings": self._current_admin_settings_snapshot(),
                "service": {
                    "ok": True,
                    "port": getattr(self.server, "server_port", DEFAULT_PORT),
                    "ip": get_local_ip(),
                    "totalWorks": self.scanner.snapshot_count() if self.scanner else 0,
                    "hostId": gallery_settings.get_host_id(),
                },
            })

        if path == "/api/admin/pick-folder":
            req = self._read_json_body()
            if req is None:
                return
            initial = str(req.get("current") or str(Path.home()))
            selected = ""
            try:
                import tkinter as tk
                from tkinter import filedialog
                root_tk = tk.Tk()
                root_tk.withdraw()
                root_tk.attributes("-topmost", True)
                selected = filedialog.askdirectory(initialdir=initial if Path(initial).is_dir() else str(Path.home())) or ""
                root_tk.destroy()
            except Exception as exc:
                return self.send_json(500, {"ok": False, "error": f"打开目录选择器失败：{exc}"})
            return self.send_json(200, {"ok": True, "selected": str(Path(selected)) if selected else ""})

        if path == "/api/admin/backup/export":
            with AUTHORIZED_DEVICES_LOCK:
                devs = load_authorized_devices()
            backup = admin_console.build_settings_backup(self._current_admin_settings_snapshot(), devs)
            self._admin_event_log().record("change", "已导出本机设置备份", status="成功")
            return self.send_json(200, {"ok": True, "backup": backup})

        if path == "/api/admin/backup/import":
            req = self._read_json_body()
            if req is None:
                return
            backup_obj = req.get("backup")
            current = self._current_admin_settings_snapshot()
            with AUTHORIZED_DEVICES_LOCK:
                devs = load_authorized_devices()
            try:
                if req.get("preview"):
                    pv = admin_console.preview_settings_backup(backup_obj, current, devs)
                    return self.send_json(200, pv)
                res = admin_console.apply_settings_backup(
                    backup_obj,
                    current,
                    load_authorized_devices,
                    save_authorized_devices,
                    gallery_settings.save_settings,
                    path_overrides=req.get("overrides") or {},
                )
            except (ValueError, RuntimeError) as exc:
                return self.send_json(400, {"ok": False, "error": str(exc)})
            if self.managed is not None:
                self.managed.update(res["appliedSettings"])
            self._admin_event_log().record("change", "已导入设置备份并应用", status="成功")
            return self.send_json(200, res)

        return self.send_json(404, {"ok": False, "error": "未知管理接口"})

    def _read_json_body(self) -> Optional[Dict[str, Any]]:
        content_length = int(self.headers.get("Content-Length", 0) or 0)
        if content_length <= 0:
            return {}
        if content_length > 120 * 1024 * 1024:
            self.send_json(413, {"ok": False, "error": "请求体积过大"})
            return None
        raw_body = self.rfile.read(content_length).decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_body) if raw_body else {}
        except Exception:
            self.send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return None
        return parsed if isinstance(parsed, dict) else {}

    def _handle_live_config_post(self) -> None:
        if motion_photo is None:
            self.send_json(503, {"ok": False, "error": "motion_photo 模块未加载"})
            return
        req = self._read_json_body()
        if req is None:
            return
        motion_photo.save_live_config(req)
        self.send_json(200, {"ok": True, **_get_live_config_payload()})

    def _is_managed_lan_client(self):
        from ipaddress import IPv4Address, IPv4Network
        import psutil
        try:
            raw_ip = (self.client_address[0] if self.client_address else "").strip()
            if raw_ip in ("127.0.0.1", "::1") and self.headers.get("X-Album-Device"):
                return True
            address = IPv4Address(raw_ip)
            private = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")
            if not any(address in IPv4Network(network) for network in private):
                return False
            return any(address in IPv4Network((item.address, item.netmask), strict=False)
                       for interface in psutil.net_if_addrs().values() for item in interface
                       if item.family == socket.AF_INET and item.netmask
                       and not item.address.startswith("127."))
        except (ValueError, TypeError, OSError):
            return False

    def _is_trusted_lan_client(self) -> bool:
        try:
            host = (self.client_address[0] if self.client_address else "").strip()
            if not host:
                return False
            if host in ("127.0.0.1", "::1", "localhost"):
                return True
            import ipaddress
            ip = ipaddress.ip_address(host)
            return ip.is_loopback or ip.is_private
        except Exception:
            return False

    def _handle_live_engine_config_post(self) -> None:
        if not self._is_trusted_lan_client():
            self.send_json(403, {"ok": False, "error": "仅允许本机或局域网受信任设备修改引擎凭证"})
            return
        req = self._read_json_body()
        if req is None:
            return
        if "zhipuApiKey" in req:
            _save_zhipu_api_key(str(req.get("zhipuApiKey") or ""))
        self.send_json(200, {"ok": True, "engines": _probe_live_engines(force=True)})

    def _send_managed_lan_stats(self, month_key: Optional[str] = None) -> None:
        snapshot = _get_active_transfer_stats_store().snapshot(month_key)
        approved = getattr(self, "_stats_device_approved", False)
        devices = snapshot.pop("devices", [])
        if not approved:
            # The existing mobile UI renders device rows. Keep the usage data
            # but withhold all device IDs, names and activity timestamps.
            devices = [
                {"deviceName": f"匿名设备 {index}", **{
                    key: row.get(key, 0) for key in (
                        "todayBytes", "todayObjects", "monthBytes", "monthLanBytes", "monthR2Bytes"
                    )
                }}
                for index, row in enumerate(devices, 1)
            ]
        self.send_json(200, {
            "ok": True, "local": snapshot, "cloud": None, "devices": devices,
            "warnings": [], "quotaAlert80": False, "scope": "lan",
            "deviceLabels": "approved" if approved else "anonymous",
        })

    def _handle_transfer_stats_report_post(self) -> None:
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= 8192:
            return self.send_json(400, {"ok": False, "code": "invalid_transfer_stats"})
        body = self.rfile.read(size)
        admin = self._local_admin_request()
        if len(body) != size:
            return self.send_json(400, {"ok": False, "code": "invalid_transfer_stats"})
        if not admin and not self._approved_lan_request("POST", body):
            return self.send_json(403, {"ok": False, "code": "device_approval_required"})
        try:
            req = json.loads(body)
            if not isinstance(req, dict):
                raise ValueError("Expected a stats object")
            channel = req.get("channel")
            bytes_count = req.get("bytes")
            objects = req.get("objects")
            if (channel not in ("usb", "lan", "p2p", "r2") or type(bytes_count) is not int
                    or not 0 <= bytes_count <= 20 * 1024 ** 3 or type(objects) is not int
                    or not 0 <= objects <= 100_000 or not (bytes_count or objects)):
                raise ValueError("Invalid transfer counters")
        except (ValueError, UnicodeError):
            return self.send_json(400, {"ok": False, "code": "invalid_transfer_stats"})
        device_id = (str(req.get("deviceId") or "")[:128] if admin
                     else self.headers["X-Album-Device"])
        device_name = str(req.get("deviceName") or "").strip()[:128]
        store = _get_active_transfer_stats_store()
        store.record(
            channel=channel,
            bytes_count=bytes_count,
            objects=objects,
            device_id=device_id,
            device_name=device_name,
        )
        self.send_json(200, {"ok": True})

    def _handle_live_generate_post(self) -> None:
        if motion_photo is None:
            self.send_json(200, {"ok": False, "fallback": "local", "reason": "motion_photo 模块未加载"})
            return
        req = self._read_json_body()
        if req is None:
            return
        engine = str(req.get("engine") or "").strip().lower()
        if engine not in ("flow_first", "zhipu_first"):
            self.send_json(200, {"ok": False, "fallback": "local", "reason": "当前偏好为本地处理"})
            return
        b64_data = str(req.get("imageBase64") or "").strip()
        if not b64_data:
            self.send_json(400, {"ok": False, "fallback": "local", "reason": "缺少图片数据"})
            return
        try:
            raw_bytes = base64.b64decode(b64_data, validate=False)
        except Exception:
            self.send_json(400, {"ok": False, "fallback": "local", "reason": "图片 Base64 解码失败"})
            return
        if not raw_bytes or len(raw_bytes) > 25 * 1024 * 1024:
            self.send_json(400, {"ok": False, "fallback": "local", "reason": "图片大小超过 25 MB 限制"})
            return

        lab = _load_live_lab()
        prompt = str(req.get("prompt") or "").strip() or lab.DEFAULT_LIVE_PROMPT
        raw_name = os.path.basename(str(req.get("name") or "photo.jpg"))
        ext = os.path.splitext(raw_name)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png"):
            ext = ".jpg"
        try:
            duration = float(req.get("duration") or 2.2)
        except Exception:
            duration = 2.2

        with tempfile.TemporaryDirectory(prefix="zwm_live_ai_") as tmpdir_str:
            tmpdir = Path(tmpdir_str)
            in_path = tmpdir / f"cover{ext}"
            in_path.write_bytes(raw_bytes)

            # Convert PNG to clean JPEG cover if needed for lossless Motion Photo embedding
            cover_path = in_path
            aspect = "9:16"
            try:
                from PIL import Image  # type: ignore
                with Image.open(in_path) as im:
                    aspect = "9:16" if im.height >= im.width else "16:9"
                    if ext == ".png":
                        cover_path = tmpdir / "cover_conv.jpg"
                        im.convert("RGB").save(cover_path, format="JPEG", quality=98)
            except Exception:
                pass

            raw_mp4 = tmpdir / "raw_ai.mp4"
            norm_mp4 = tmpdir / "norm_ai.mp4"
            motion_out = tmpdir / "motion.jpg"
            try:
                if engine == "flow_first":
                    _run_gflow_i2v(cover_path, raw_mp4, aspect=aspect, prompt=prompt)
                    provider = "google_flow"
                else:
                    _run_zhipu_i2v(raw_bytes, ext, raw_mp4, prompt=prompt)
                    provider = "zhipu"
                _normalize_ai_clip_mp4(raw_mp4, norm_mp4, target_duration=duration)
                lab.wrap_external_video_with_cover(cover_path, norm_mp4, motion_out)
                motion_b64 = base64.b64encode(motion_out.read_bytes()).decode("ascii")
                mp4_b64 = base64.b64encode(norm_mp4.read_bytes()).decode("ascii")
                self.send_json(200, {
                    "ok": True,
                    "provider": provider,
                    "motionJpegBase64": motion_b64,
                    "mp4Base64": mp4_b64,
                })
            except Exception as exc:
                self.send_json(200, {
                    "ok": False,
                    "fallback": "local",
                    "reason": str(exc)[:200],
                })

    def _handle_live_process_post(self) -> None:
        if motion_photo is None:
            self.send_json(503, {"ok": False, "error": "motion_photo 模块未加载"})
            return
        req = self._read_json_body()
        if req is None:
            return
        images = req.get("images") or []
        if not isinstance(images, list) or not images:
            self.send_json(400, {"ok": False, "error": "请先选择至少一张图片"})
            return
        if len(images) > 20:
            self.send_json(400, {"ok": False, "error": "单批最多支持 20 张图片"})
            return

        cfg = motion_photo.normalize_live_config({
            "mode": req.get("mode"),
            "ratio": req.get("ratio"),
            "duration": req.get("duration"),
            "fps": req.get("fps", 30),
        })
        save_to_disk = bool(req.get("saveToDisk", True))
        job_id = f"{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

        if save_to_disk:
            export_dir = os.path.join(self.scanner.root, "_实况加工导出", job_id)
        else:
            export_dir = os.path.join(tempfile.gettempdir(), "zwm_live_studio_exports", job_id)
        os.makedirs(export_dir, exist_ok=True)
        in_dir = os.path.join(tempfile.gettempdir(), "zwm_live_studio_inputs", job_id)
        os.makedirs(in_dir, exist_ok=True)

        items: List[Dict[str, Any]] = []
        file_map: Dict[str, str] = {}
        try:
            for idx, item in enumerate(images, 1):
                if not isinstance(item, dict):
                    continue
                raw_name = os.path.basename(str(item.get("name") or f"image_{idx}.jpg"))
                stem_raw = os.path.splitext(raw_name)[0]
                stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stem_raw).strip() or f"live_{idx}"
                if stem in {it["stem"] for it in items}:
                    stem = f"{stem}_{idx}"
                b64_data = str(item.get("dataBase64") or "")
                try:
                    raw_bytes = base64.b64decode(b64_data, validate=False)
                except Exception:
                    raise ValueError(f"图片 {raw_name} 解码失败")
                if not raw_bytes or len(raw_bytes) > 25 * 1024 * 1024:
                    raise ValueError(f"图片 {raw_name} 大小无效或超过 25 MB 上限")

                ext = os.path.splitext(raw_name)[1].lower()
                if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                    ext = ".jpg"
                in_path = os.path.join(in_dir, f"{idx:02d}_{stem}{ext}")
                with open(in_path, "wb") as fp:
                    fp.write(raw_bytes)

                synth = motion_photo.synthesize_live_pair(in_path, cfg)
                motion_name = f"{stem}_android_motion.jpg"
                apple_jpg_name = f"{stem}.jpg"
                apple_mov_name = f"{stem}.mov"

                motion_out = os.path.join(export_dir, motion_name)
                apple_jpg_out = os.path.join(export_dir, apple_jpg_name)
                apple_mov_out = os.path.join(export_dir, apple_mov_name)

                shutil.copyfile(synth["motion_jpg"], motion_out)
                shutil.copyfile(synth["apple_jpg"], apple_jpg_out)
                shutil.copyfile(synth["apple_mov"], apple_mov_out)

                file_map[motion_name] = motion_out
                file_map[apple_jpg_name] = apple_jpg_out
                file_map[apple_mov_name] = apple_mov_out
                items.append({
                    "stem": stem,
                    "cached": bool(synth.get("cached")),
                    "motionJpgName": motion_name,
                    "appleJpgName": apple_jpg_name,
                    "appleMovName": apple_mov_name,
                })
        except Exception as err:
            self.send_json(400, {"ok": False, "error": str(err)})
            return
        finally:
            shutil.rmtree(in_dir, ignore_errors=True)

        with _LIVE_STUDIO_LOCK:
            _LIVE_STUDIO_JOBS[job_id] = {
                "jobId": job_id,
                "exportDir": export_dir,
                "files": file_map,
                "config": cfg,
            }
            while len(_LIVE_STUDIO_JOBS) > _LIVE_STUDIO_JOB_LIMIT:
                _LIVE_STUDIO_JOBS.popitem(last=False)

        self.send_json(200, {
            "ok": True,
            "jobId": job_id,
            "exportDir": export_dir,
            "config": cfg,
            "items": items,
        })

    def _handle_live_export_get(self, query: Dict[str, List[str]]) -> None:
        job_id = query.get("job", [""])[0].strip()
        file_name = query.get("file", [""])[0].strip()
        with _LIVE_STUDIO_LOCK:
            job = _LIVE_STUDIO_JOBS.get(job_id)
        if not job:
            self.send_error(404, "Export job not found")
            return
        files: Dict[str, str] = job.get("files") or {}
        if file_name:
            target = files.get(file_name)
            if not target or not os.path.isfile(target):
                self.send_error(404, "Export file not found")
                return
            ctype = "video/quicktime" if file_name.lower().endswith(".mov") else "image/jpeg"
            with open(target, "rb") as fp:
                payload = fp.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Disposition", f'inline; filename="{urllib.parse.quote(file_name)}"')
            self.send_header("Cache-Control", "no-store")
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(payload)
            return

        buf = BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fname, fpath in files.items():
                if os.path.isfile(fpath):
                    zf.write(fpath, arcname=fname)
        zip_bytes = buf.getvalue()
        zip_name = f"LiveStudio_{job_id}.zip"
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(zip_bytes)))
        self.send_header("Content-Disposition", f'attachment; filename="{zip_name}"')
        self.send_header("Cache-Control", "no-store")
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(zip_bytes)

    def _handle_live_open_dir_post(self) -> None:
        client_ip = self.client_address[0] if self.client_address else ""
        if client_ip not in ("127.0.0.1", "::1", get_local_ip()):
            self.send_json(403, {"ok": False, "error": "仅允许本机打开本地文件夹"})
            return
        req = self._read_json_body()
        if req is None:
            return
        job_id = str(req.get("jobId") or "").strip()
        with _LIVE_STUDIO_LOCK:
            job = _LIVE_STUDIO_JOBS.get(job_id)
        if not job or not os.path.isdir(job.get("exportDir", "")):
            self.send_json(404, {"ok": False, "error": "找不到对应的导出目录"})
            return
        try:
            if hasattr(os, "startfile"):
                os.startfile(job["exportDir"])
            self.send_json(200, {"ok": True, "exportDir": job["exportDir"]})
        except Exception as err:
            self.send_json(500, {"ok": False, "error": str(err)})

    def _handle_open_work_folder_post(self) -> None:
        try:
            content_length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            content_length = 0
        if not 0 < content_length <= 8192:
            return self.send_json(400, {"ok": False, "code": "invalid_request", "message": "打开目录请求格式无效"})
        raw_body = self.rfile.read(content_length).decode("utf-8", errors="replace")
        try:
            req = json.loads(raw_body)
        except Exception:
            return self.send_json(400, {"ok": False, "code": "invalid_json", "message": "Invalid JSON body"})
        if not isinstance(req, dict):
            return self.send_json(400, {"ok": False, "code": "invalid_request", "message": "打开目录请求格式无效"})

        work_id = str(req.get("workId") or "").strip()
        req_path = str(req.get("path") or "").strip()

        dir_path = ""
        if work_id:
            target_work = self.scanner.get_work(work_id)
            if not target_work and "__link_" in work_id:
                target_work = self.scanner.get_work(work_id.split("__link_")[0])
            if not target_work:
                target_work = self.scanner.resolve_stage_work(work_id)
            if target_work:
                cand = str(target_work.get("path") or "").strip()
                is_link = target_work.get("is_symlink", False) or (cand and is_junction_or_symlink(cand))
                if is_link:
                    source_p = target_work.get("source_path") or resolve_junction_source(cand)
                    if source_p and os.path.isdir(source_p):
                        cand = source_p
                if cand and os.path.isdir(cand):
                    dir_path = cand

        if not dir_path and req_path:
            real_root = os.path.realpath(self.scanner.root)
            real_req = os.path.realpath(req_path)
            try:
                inside_root = os.path.commonpath([real_root, real_req]) == real_root
            except ValueError:
                inside_root = False
            if not inside_root:
                return self.send_json(403, {
                    "ok": False,
                    "code": "path_outside_root",
                    "message": "仅允许打开电脑成品库内的作品文件夹",
                })
            if os.path.isdir(real_req):
                dir_path = real_req

        if not dir_path or not os.path.isdir(dir_path):
            return self.send_json(404, {
                "ok": False,
                "code": "folder_not_found",
                "message": "电脑端找不到该作品文件夹",
            })

        try:
            _open_local_folder_in_explorer(dir_path)
            return self.send_json(200, {
                "ok": True,
                "workId": work_id,
                "path": dir_path,
                "folderName": os.path.basename(dir_path),
                "message": "已在电脑打开文件夹",
            })
        except Exception as err:
            return self.send_json(500, {"ok": False, "error": str(err), "message": f"打开电脑文件夹失败: {err}"})


def _open_local_folder_in_explorer(dir_path: str) -> None:
    """Open a verified local folder on the host desktop (Windows Explorer / macOS Finder / Linux)."""
    norm_dir = os.path.normpath(dir_path)
    if sys.platform == "win32":
        try:
            if hasattr(os, "startfile"):
                os.startfile(norm_dir)
                return
        except Exception:
            pass
        subprocess.Popen(["explorer.exe", norm_dir], close_fds=True)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", norm_dir], close_fds=True)
    else:
        subprocess.Popen(["xdg-open", norm_dir], close_fds=True)


def start_adb_reverse_daemon(port: int):
    """
    后台静默守护线程：为所有已连接的 Android 设备自动配置 adb reverse tcp:port tcp:port。
    严格使用 0x08000000 (CREATE_NO_WINDOW)，100% 绝对无任何黑色 CMD 控制台窗口，纯静默安全执行。
    """
    import threading
    CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

    def _daemon_loop():
        adb_candidates = [
            str(Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Android" / "Sdk" / "platform-tools" / "adb.exe"),
            "adb"
        ]
        adb_bin = "adb"
        for c in adb_candidates:
            if os.path.exists(c):
                adb_bin = c
                break

        while True:
            try:
                res = subprocess.run(
                    [adb_bin, "devices"],
                    capture_output=True,
                    text=True,
                    creationflags=CREATE_NO_WINDOW,
                    timeout=5
                )
                lines = res.stdout.strip().splitlines()
                for line in lines[1:]:
                    parts = line.strip().split()
                    if len(parts) >= 2 and parts[1] == "device":
                        dev_id = parts[0]
                        subprocess.run(
                            [adb_bin, "-s", dev_id, "reverse", f"tcp:{port}", f"tcp:{port}"],
                            capture_output=True,
                            creationflags=CREATE_NO_WINDOW,
                            timeout=5
                        )
            except Exception:
                pass
            time.sleep(20)

    t = threading.Thread(target=_daemon_loop, daemon=True, name="AdbReverseDaemon")
    t.start()


# ============================ 局域网信标（手机零扫描秒级发现） ============================
BEACON_PORT = 45832
BEACON_MAGIC = "ZWMDS2_GALLERY_DISCOVER"
BEACON_INTERVAL = 2.0


def get_all_local_ips() -> List[str]:
    """枚举本机所有非回环 IPv4 地址"""
    ips: List[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    primary = get_local_ip()
    if primary and not primary.startswith("127.") and primary not in ips:
        ips.insert(0, primary)
    return ips


def get_broadcast_targets() -> List[str]:
    """本机实网段定向广播优先 + 全局广播（过滤 198.18.* 代理虚拟网卡与 169.254.* APIPA 地址）"""
    targets = []
    for ip in get_all_local_ips():
        if ip.startswith("198.18.") or ip.startswith("169.254."):
            continue
        parts = ip.split(".")
        if len(parts) == 4:
            b = ".".join(parts[:3] + ["255"])
            if b not in targets:
                targets.append(b)
    if "255.255.255.255" not in targets:
        targets.append("255.255.255.255")
    return targets


_ACCESS_NOTIFY_LOCK = threading.Lock()
_ACCESS_NOTIFY_COOLDOWN: Dict[str, float] = {}
_ACCESS_NOTIFY_ACTIVE: set = set()
_ACCESS_NOTIFY_COOLDOWN_SEC = 30.0
_ACCESS_EXIT_ALLOW = 10
_ACCESS_EXIT_DENY = 11
_ACCESS_EXIT_OPEN_ADMIN = 12


def _resolve_host_name() -> str:
    """优先读取本机基础设置里的自定义设备名称（device_name），为空时回退系统主机名。"""
    try:
        cfg = gallery_settings.load_settings()
        custom_name = str(cfg.get("device_name") or "").strip()
        if custom_name:
            return custom_name
    except Exception:
        pass
    return socket.gethostname() or "我的电脑"


def _get_peer_admin_ports(current_port: int) -> List[int]:
    """Return sibling local OnlineGallery admin ports excluding current_port."""
    raw = os.environ.get("DSH_PEER_ADMIN_PORTS", "").strip()
    ports: List[int] = []
    if raw:
        for tok in raw.split(","):
            tok = tok.strip()
            if tok.isdigit():
                val = int(tok)
                if 1 <= val <= 65535 and val != int(current_port or 0) and val not in ports:
                    ports.append(val)
        return ports
    for val in (45835, 45836):
        if val != int(current_port or 0) and val not in ports:
            ports.append(val)
    return ports


def _cascade_peer_ban_async(
    device_id: str, current_port: int, peer_ports: Optional[List[int]] = None
) -> None:
    """Asynchronously ban device_id across sibling local gallery instances without blocking or looping."""
    raw_env = os.environ.get("DSH_PEER_ADMIN_PORTS", "").strip()
    if peer_ports is None and not raw_env and os.environ.get("PYTEST_CURRENT_TEST"):
        return
    targets = peer_ports if peer_ports is not None else _get_peer_admin_ports(current_port)
    if not targets:
        return

    def _run():
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        q_dev = urllib.parse.quote(device_id, safe="")
        payload = json.dumps({"permission": "banned", "noCascade": True, "onlyIfExists": True}).encode("utf-8")
        for p in targets:
            try:
                with opener.open(urllib.request.Request(f"http://127.0.0.1:{int(p)}/admin"), timeout=2.0) as r:
                    adm_html = r.read().decode("utf-8", "replace")
                m = re.search(r'CSRF_TOKEN\s*=\s*"([^"]+)"', adm_html)
                if not m:
                    continue
                req = urllib.request.Request(
                    f"http://127.0.0.1:{int(p)}/api/admin/devices/{q_dev}/permission",
                    data=payload,
                    method="POST",
                    headers={"Content-Type": "application/json", "X-CSRF-Token": m.group(1)},
                )
                with opener.open(req, timeout=2.5):
                    pass
            except Exception:
                pass

    threading.Thread(target=_run, daemon=True, name="PeerBanCascade").start()


def _apply_device_permission_local(
    device_id: str,
    perm: str,
    bridge=None,
    event_log=None,
    *,
    only_if_exists: bool = False,
    cascade_peers: bool = True,
    current_port: int = 0,
    peer_ports: Optional[List[int]] = None,
    event_note: str = "",
) -> Dict[str, Any]:
    """Unified helper to approve (rw/ro) or deny (banned) a mobile device and invalidate caches."""
    clean_perm = str(perm or "").strip().lower()
    if clean_perm not in ("rw", "ro", "banned"):
        raise ValueError(f"invalid permission: {perm}")
    with AUTHORIZED_DEVICES_LOCK:
        devices = load_authorized_devices()
        bare_id = device_id[len("android-"):] if device_id.startswith("android-") else ""
        if only_if_exists and device_id not in devices and (not bare_id or bare_id not in devices):
            return {}
        item = dict(devices.get(device_id, {}))
        item["permission"] = clean_perm
        item["approved_at"] = int(time.time()) if clean_perm in ("rw", "ro") else 0
        if clean_perm == "banned":
            item["banned_at"] = int(time.time())
            item.pop("pending_signing_public_key", None)
            item.pop("pending_key_candidate", None)
            if bare_id and bare_id in devices and isinstance(devices[bare_id], dict):
                bare_item = dict(devices[bare_id])
                bare_item["permission"] = "banned"
                bare_item["approved_at"] = 0
                bare_item["banned_at"] = int(time.time())
                bare_item["pending_count"] = 0
                devices[bare_id] = bare_item
        elif item.get("pending_signing_public_key") and item.get("pending_key_candidate"):
            item["signing_public_key"] = item.pop("pending_signing_public_key")
            item["approval_key"] = item.pop("pending_key_candidate")
        item["pending_count"] = 0
        item["host_id"] = gallery_settings.get_host_id()
        if device_id in devices or not only_if_exists:
            devices[device_id] = item
        save_authorized_devices(devices)
    with OnlineGalleryHandler.lan_permissions_lock:
        OnlineGalleryHandler.lan_members_expires = 0
    label = {"rw": "可读可写", "ro": "只读", "banned": "禁止"}[clean_perm]
    note_suffix = f"（{event_note}）" if event_note else ""
    if event_log is not None:
        try:
            event_log.record(
                "device",
                f"{item.get('alias') or item.get('device_name') or device_id} 权限已设为「{label}」{note_suffix}",
                status="成功",
                device_id=device_id,
            )
        except Exception:
            pass
    try:
        OnlineGalleryHandler._schedule_windows_context_menu_sync()
    except Exception:
        pass
    if bridge:
        def _sync_remote_perm():
            try:
                q_id = urllib.parse.quote(device_id, safe="")
                bridge._http(
                    f"/v1/devices/{q_id}/remote",
                    "POST",
                    json_body={"allowed": clean_perm in ("rw", "ro")},
                    token=bridge.ensure_session(),
                    timeout=4,
                )
            except Exception:
                pass
        threading.Thread(target=_sync_remote_perm, daemon=True, name="RemotePermSync").start()
    if clean_perm == "banned" and cascade_peers:
        port_now = int(current_port or gallery_settings.load_settings().get("port") or DEFAULT_PORT)
        _cascade_peer_ban_async(device_id, port_now, peer_ports=peer_ports)
    return item


def _should_emit_access_notify(device_id: str, now: Optional[float] = None) -> bool:
    """按 device_id 做 30 秒节流及并发去重，防止重复请求刷屏桌面弹窗。"""
    key = (device_id or "").strip() or "_unknown"
    ts = time.monotonic() if now is None else float(now)
    with _ACCESS_NOTIFY_LOCK:
        if key in _ACCESS_NOTIFY_ACTIVE:
            return False
        last = _ACCESS_NOTIFY_COOLDOWN.get(key)
        if last is not None and (ts - last) < _ACCESS_NOTIFY_COOLDOWN_SEC:
            return False
        _ACCESS_NOTIFY_COOLDOWN[key] = ts
        if len(_ACCESS_NOTIFY_COOLDOWN) > 256:
            cutoff = ts - _ACCESS_NOTIFY_COOLDOWN_SEC
            for old_k in [k for k, v in _ACCESS_NOTIFY_COOLDOWN.items() if v < cutoff]:
                _ACCESS_NOTIFY_COOLDOWN.pop(old_k, None)
        return True


def _ps_single_quote(val: Any) -> str:
    return "'" + str(val or "").replace("'", "''") + "'"


def _wpf_prompt_palette(
    dark_mode: Optional[bool] = None,
    warn_accent: bool = False,
) -> Dict[str, str]:
    if dark_mode is None:
        bj_hour = (int(time.time()) // 3600 + 8) % 24
        is_dark = bj_hour >= 20 or bj_hour < 6
    else:
        is_dark = bool(dark_mode)

    if is_dark:
        return {
            "card_bg": "#172338",
            "card_border": "#2A3C59",
            "soft_bg": "#1F2E47",
            "soft_hover": "#2A3C59",
            "ink": "#F1F5F9",
            "muted": "#94A3B8",
            "icon_bg": "#3B2E1A" if warn_accent else "#1E3A5F",
            "icon_fg": "#FBBF24" if warn_accent else "#60A5FA",
            "primary_bg": "#3B82F6",
            "primary_hover": "#2563EB",
            "primary_fg": "#FFFFFF",
            "danger_bg": "#3B1D28",
            "danger_hover": "#4F2433",
            "danger_fg": "#FCA5A5",
            "neutral_bg": "#1F2E47",
            "neutral_hover": "#2A3C59",
            "neutral_fg": "#E2E8F0",
            "track_bg": "#243550",
            "bar_fg": "#FBBF24" if warn_accent else "#60A5FA",
            "shadow_opacity": "0.42",
        }
    return {
        "card_bg": "#FFFFFF",
        "card_border": "#E2E8F0",
        "soft_bg": "#F1F5F9",
        "soft_hover": "#E2E8F0",
        "ink": "#0F172A",
        "muted": "#64748B",
        "icon_bg": "#FEF3C7" if warn_accent else "#EFF6FF",
        "icon_fg": "#D97706" if warn_accent else "#2563EB",
        "primary_bg": "#2563EB",
        "primary_hover": "#1D4ED8",
        "primary_fg": "#FFFFFF",
        "danger_bg": "#FEE2E2",
        "danger_hover": "#FECACA",
        "danger_fg": "#B91C1C",
        "neutral_bg": "#F1F5F9",
        "neutral_hover": "#E2E8F0",
        "neutral_fg": "#0F172A",
        "track_bg": "#E2E8F0",
        "bar_fg": "#F59E0B" if warn_accent else "#2563EB",
        "shadow_opacity": "0.18",
    }


def _build_windows_access_prompt_ps(
    device_name: str,
    client_ip: str,
    host_name: str,
    timeout_sec: int = 60,
    key_changed: bool = False,
    dark_mode: Optional[bool] = None,
) -> str:
    """Build PowerShell WPF floating-card script for bottom-right Yes/No/OpenAdmin approval popup."""
    safe_dev = (device_name or "新手机").replace("\r", " ").replace("\n", " ").strip()
    safe_ip = (client_ip or "").replace("\r", " ").replace("\n", " ").strip()
    safe_host = (host_name or "本机电脑").replace("\r", " ").replace("\n", " ").strip()
    pal = _wpf_prompt_palette(dark_mode=dark_mode, warn_accent=key_changed)

    if key_changed:
        title_text = "设备密钥已变更"
        sub_text = "需重新确认后放行"
        meta_text = f"{safe_ip}  →  {safe_host} · 可能重装过 App"
    else:
        title_text = "新设备访问申请"
        sub_text = "工作相册 · 访问授权"
        meta_text = f"{safe_ip}  →  {safe_host}"

    balloon_title = f"工作相册 · {title_text}"
    balloon_body = f"{safe_dev}（{safe_ip}）→ {safe_host}"

    timeout_ms = max(5, int(timeout_sec)) * 1000
    xaml_lines = [
        '<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"',
        '        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"',
        '        WindowStyle="None" AllowsTransparency="True" Background="Transparent"',
        '        ResizeMode="NoResize" Topmost="True" ShowInTaskbar="True"',
        '        WindowStartupLocation="Manual" Left="-9999" Top="-9999"',
        '        SizeToContent="Height" Width="408"',
        '        FontFamily="Segoe UI Variable Text, Microsoft YaHei UI, Segoe UI"',
        '        UseLayoutRounding="True" SnapsToDevicePixels="True"',
        '        TextOptions.TextFormattingMode="Display">',
        '  <Grid Margin="14">',
        f'    <Border x:Name="CardBorder" Background="{pal["card_bg"]}" BorderBrush="{pal["card_border"]}"',
        '            BorderThickness="1" CornerRadius="16" Padding="16,14,16,14">',
        '      <Border.Effect>',
        f'        <DropShadowEffect BlurRadius="22" ShadowDepth="6" Direction="270" Color="#0F172A" Opacity="{pal["shadow_opacity"]}"/>',
        '      </Border.Effect>',
        '      <Grid>',
        '        <Grid.RowDefinitions>',
        '          <RowDefinition Height="Auto"/>',
        '          <RowDefinition Height="Auto"/>',
        '          <RowDefinition Height="Auto"/>',
        '          <RowDefinition Height="Auto"/>',
        '        </Grid.RowDefinitions>',
        '        <Grid Grid.Row="0">',
        '          <Grid.ColumnDefinitions>',
        '            <ColumnDefinition Width="Auto"/>',
        '            <ColumnDefinition Width="*"/>',
        '            <ColumnDefinition Width="Auto"/>',
        '          </Grid.ColumnDefinitions>',
        f'          <Border Grid.Column="0" Width="36" Height="36" CornerRadius="10" Background="{pal["icon_bg"]}" VerticalAlignment="Center">',
        '            <Path Data="M7,2 H17 A2,2 0 0 1 19,4 V20 A2,2 0 0 1 17,22 H7 A2,2 0 0 1 5,20 V4 A2,2 0 0 1 7,2 Z M10,18.5 H14"',
        f'                  Width="18" Height="18" Stretch="Uniform" Stroke="{pal["icon_fg"]}"',
        '                  StrokeThickness="1.8" StrokeStartLineCap="Round" StrokeEndLineCap="Round"',
        '                  HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '          </Border>',
        '          <StackPanel Grid.Column="1" Margin="11,0,8,0" VerticalAlignment="Center">',
        f'            <TextBlock x:Name="TitleText" FontSize="14.5" FontWeight="SemiBold" Foreground="{pal["ink"]}"/>',
        f'            <TextBlock x:Name="SubText" FontSize="11.5" Margin="0,1,0,0" Foreground="{pal["muted"]}"/>',
        '          </StackPanel>',
        f'          <Button x:Name="CloseBtn" Grid.Column="2" Width="28" Height="28" Content="×" FontSize="15"',
        f'                  Foreground="{pal["muted"]}" Background="Transparent" BorderThickness="0" Cursor="Hand" VerticalAlignment="Top">',
        '            <Button.Template>',
        '              <ControlTemplate TargetType="Button">',
        '                <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="8">',
        '                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '                </Border>',
        '                <ControlTemplate.Triggers>',
        '                  <Trigger Property="IsMouseOver" Value="True">',
        f'                    <Setter TargetName="Bd" Property="Background" Value="{pal["soft_bg"]}"/>',
        '                  </Trigger>',
        '                </ControlTemplate.Triggers>',
        '              </ControlTemplate>',
        '            </Button.Template>',
        '          </Button>',
        '        </Grid>',
        f'        <Border x:Name="InfoCard" Grid.Row="1" Background="{pal["soft_bg"]}" BorderBrush="{pal["card_border"]}"',
        '                BorderThickness="1" CornerRadius="12" Padding="12,10" Margin="0,12,0,12" Cursor="Hand">',
        '          <StackPanel>',
        f'            <TextBlock x:Name="DeviceNameText" FontSize="14" FontWeight="SemiBold" Foreground="{pal["ink"]}" TextTrimming="CharacterEllipsis"/>',
        f'            <TextBlock x:Name="MetaText" FontSize="12" Margin="0,3,0,0" Foreground="{pal["muted"]}" TextTrimming="CharacterEllipsis"/>',
        '          </StackPanel>',
        '        </Border>',
        '        <Grid Grid.Row="2">',
        '          <Grid.ColumnDefinitions>',
        '            <ColumnDefinition Width="1.25*"/>',
        '            <ColumnDefinition Width="*"/>',
        '            <ColumnDefinition Width="*"/>',
        '          </Grid.ColumnDefinitions>',
        f'          <Button x:Name="AllowBtn" Grid.Column="0" Height="36" Content="允许" FontSize="13" FontWeight="SemiBold"',
        f'                  Foreground="{pal["primary_fg"]}" Background="{pal["primary_bg"]}" BorderThickness="0" Cursor="Hand">',
        '            <Button.Template>',
        '              <ControlTemplate TargetType="Button">',
        '                <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="10">',
        '                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '                </Border>',
        '                <ControlTemplate.Triggers>',
        '                  <Trigger Property="IsMouseOver" Value="True">',
        f'                    <Setter TargetName="Bd" Property="Background" Value="{pal["primary_hover"]}"/>',
        '                  </Trigger>',
        '                </ControlTemplate.Triggers>',
        '              </ControlTemplate>',
        '            </Button.Template>',
        '          </Button>',
        f'          <Button x:Name="DenyBtn" Grid.Column="1" Height="36" Margin="8,0,0,0" Content="拒绝" FontSize="13" FontWeight="Medium"',
        f'                  Foreground="{pal["danger_fg"]}" Background="{pal["danger_bg"]}" BorderThickness="0" Cursor="Hand">',
        '            <Button.Template>',
        '              <ControlTemplate TargetType="Button">',
        '                <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="10">',
        '                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '                </Border>',
        '                <ControlTemplate.Triggers>',
        '                  <Trigger Property="IsMouseOver" Value="True">',
        f'                    <Setter TargetName="Bd" Property="Background" Value="{pal["danger_hover"]}"/>',
        '                  </Trigger>',
        '                </ControlTemplate.Triggers>',
        '              </ControlTemplate>',
        '            </Button.Template>',
        '          </Button>',
        f'          <Button x:Name="AdminBtn" Grid.Column="2" Height="36" Margin="8,0,0,0" Content="权限页" FontSize="13" FontWeight="Medium"',
        f'                  Foreground="{pal["neutral_fg"]}" Background="{pal["neutral_bg"]}" BorderThickness="0" Cursor="Hand">',
        '            <Button.Template>',
        '              <ControlTemplate TargetType="Button">',
        '                <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="10">',
        '                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '                </Border>',
        '                <ControlTemplate.Triggers>',
        '                  <Trigger Property="IsMouseOver" Value="True">',
        f'                    <Setter TargetName="Bd" Property="Background" Value="{pal["neutral_hover"]}"/>',
        '                  </Trigger>',
        '                </ControlTemplate.Triggers>',
        '              </ControlTemplate>',
        '            </Button.Template>',
        '          </Button>',
        '        </Grid>',
        '        <Grid x:Name="ProgressTrack" Grid.Row="3" Height="3" Margin="0,12,0,0">',
        f'          <Border Background="{pal["track_bg"]}" CornerRadius="2"/>',
        f'          <Border x:Name="ProgressFill" Background="{pal["bar_fg"]}" HorizontalAlignment="Left" CornerRadius="2"/>',
        '        </Grid>',
        '      </Grid>',
        '    </Border>',
        '  </Grid>',
        '</Window>',
    ]
    xaml_text = "\r\n".join(xaml_lines)

    return "\r\n".join([
        "$ProgressPreference = 'SilentlyContinue'",
        "Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Windows.Forms, System.Drawing",
        "try {",
        "  if (-not ('DshWin32' -as [type])) {",
        '    Add-Type -TypeDefinition @"',
        "using System;",
        "using System.Runtime.InteropServices;",
        "public static class DshWin32 {",
        '  [DllImport("user32.dll", SetLastError = true)]',
        "  public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);",
        '  [DllImport("user32.dll")]',
        "  [return: MarshalAs(UnmanagedType.Bool)]",
        "  public static extern bool FlashWindow(IntPtr hWnd, bool bInvert);",
        "}",
        '"@',
        "  }",
        "} catch {}",
        "$script:resultCode = 0",
        "$titleText = " + _ps_single_quote(title_text),
        "$subText = " + _ps_single_quote(sub_text),
        "$devText = " + _ps_single_quote(safe_dev),
        "$metaText = " + _ps_single_quote(meta_text),
        "$balloonTitle = " + _ps_single_quote(balloon_title),
        "$balloonBody = " + _ps_single_quote(balloon_body),
        "$softBg = [System.Windows.Media.BrushConverter]::new().ConvertFromString('" + pal["soft_bg"] + "')",
        "$softHover = [System.Windows.Media.BrushConverter]::new().ConvertFromString('" + pal["soft_hover"] + "')",
        "$xaml = @'",
        xaml_text,
        "'@",
        "$reader = [System.Xml.XmlNodeReader]::new([xml]$xaml)",
        "$win = [Windows.Markup.XamlReader]::Load($reader)",
        "$win.Title = $balloonTitle",
        "$win.FindName('TitleText').Text = $titleText",
        "$win.FindName('SubText').Text = $subText",
        "$win.FindName('DeviceNameText').Text = $devText",
        "$win.FindName('MetaText').Text = $metaText",
        "$infoCard = $win.FindName('InfoCard')",
        "$allowBtn = $win.FindName('AllowBtn')",
        "$denyBtn = $win.FindName('DenyBtn')",
        "$adminBtn = $win.FindName('AdminBtn')",
        "$closeBtn = $win.FindName('CloseBtn')",
        "$progressTrack = $win.FindName('ProgressTrack')",
        "$progressFill = $win.FindName('ProgressFill')",
        "$infoCard.Add_MouseEnter({ $infoCard.Background = $softHover })",
        "$infoCard.Add_MouseLeave({ $infoCard.Background = $softBg })",
        f"$infoCard.Add_MouseLeftButtonUp({{ $script:resultCode = {_ACCESS_EXIT_OPEN_ADMIN}; $win.Close() }})",
        f"$allowBtn.Add_Click({{ $script:resultCode = {_ACCESS_EXIT_ALLOW}; $win.Close() }})",
        f"$denyBtn.Add_Click({{ $script:resultCode = {_ACCESS_EXIT_DENY}; $win.Close() }})",
        f"$adminBtn.Add_Click({{ $script:resultCode = {_ACCESS_EXIT_OPEN_ADMIN}; $win.Close() }})",
        "$closeBtn.Add_Click({ $script:resultCode = 0; $win.Close() })",
        f"$totalMs = {timeout_ms}",
        "$startedAt = [System.Diagnostics.Stopwatch]::StartNew()",
        "$timer = New-Object System.Windows.Threading.DispatcherTimer",
        "$timer.Interval = [TimeSpan]::FromMilliseconds(100)",
        "$timer.Add_Tick({",
        "  $elapsed = $startedAt.ElapsedMilliseconds",
        "  $remain = [Math]::Max(0.0, 1.0 - ($elapsed / $totalMs))",
        "  $trackW = $progressTrack.ActualWidth",
        "  if ($trackW -gt 0) { $progressFill.Width = $trackW * $remain }",
        "  if ($elapsed -ge $totalMs) { $timer.Stop(); $win.Close() }",
        "})",
        "$placeBottomRight = {",
        "  try {",
        "    $scr = [System.Windows.Forms.Screen]::FromPoint([System.Windows.Forms.Cursor]::Position)",
        "    if (-not $scr) { $scr = [System.Windows.Forms.Screen]::PrimaryScreen }",
        "    $wa = $scr.WorkingArea",
        "    $src = [System.Windows.PresentationSource]::FromVisual($win)",
        "    $sx = 1.0; $sy = 1.0",
        "    if ($src -and $src.CompositionTarget) {",
        "      $m = $src.CompositionTarget.TransformToDevice",
        "      if ($m.M11 -gt 0) { $sx = $m.M11 }",
        "      if ($m.M22 -gt 0) { $sy = $m.M22 }",
        "    }",
        "    $w = if ($win.ActualWidth -gt 0) { $win.ActualWidth } else { 408 }",
        "    $h = if ($win.ActualHeight -gt 0) { $win.ActualHeight } else { 220 }",
        "    $win.Left = ($wa.Right / $sx) - $w - 4",
        "    $win.Top = ($wa.Bottom / $sy) - $h - 4",
        "  } catch {}",
        "}",
        "$win.Add_Loaded($placeBottomRight)",
        "$win.Add_ContentRendered({",
        "  & $placeBottomRight",
        "  try { [System.Media.SystemSounds]::Exclamation.Play() } catch {}",
        "  try {",
        "    $hwnd = (New-Object System.Windows.Interop.WindowInteropHelper($win)).Handle",
        "    if ($hwnd -ne [IntPtr]::Zero) {",
        "      [void][DshWin32]::SetWindowPos($hwnd, [IntPtr](-1), 0, 0, 0, 0, 0x0043)",
        "      [void][DshWin32]::FlashWindow($hwnd, $true)",
        "    }",
        "  } catch {}",
        "  $win.Activate()",
        "  $trackW = $progressTrack.ActualWidth",
        "  if ($trackW -gt 0) { $progressFill.Width = $trackW }",
        "  $startedAt.Restart()",
        "  $timer.Start()",
        "})",
        "try {",
        "  [void]$win.ShowDialog()",
        "} finally {",
        "  try { $timer.Stop() } catch {}",
        "}",
        "exit $script:resultCode",
    ])


def _open_local_url(url: str) -> None:
    if sys.platform == "win32":
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            return
        except Exception:
            pass
    import webbrowser
    webbrowser.open(url, new=2)


def _handle_windows_access_prompt_result(
    exit_code: int,
    device_id: str,
    port: int,
    bridge=None,
    event_log=None,
    open_url_fn=None,
) -> str:
    """Process user click outcome from Windows interactive access prompt."""
    if exit_code == _ACCESS_EXIT_ALLOW:
        _apply_device_permission_local(device_id, "rw", bridge=bridge, event_log=event_log)
        return "approved"
    if exit_code == _ACCESS_EXIT_DENY:
        _apply_device_permission_local(
            device_id, "banned", bridge=bridge, event_log=event_log, current_port=port
        )
        return "denied"
    if exit_code == _ACCESS_EXIT_OPEN_ADMIN:
        target = f"http://127.0.0.1:{int(port)}/admin?device={urllib.parse.quote(str(device_id or ''), safe='')}"
        opener = open_url_fn or _open_local_url
        opener(target)
        return "opened_admin"
    return "dismissed"


def _notify_windows_access_request(
    device_id: str,
    device_name: str,
    client_ip: str,
    port: int,
    bridge=None,
    event_log=None,
    key_changed: bool = False,
) -> bool:
    """收到手机「申请访问」时在 Windows 右下角弹出可交互确认框（允许是 / 拒绝否 / 点击跳转权限页）。"""
    if sys.platform != "win32" or os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    if not _should_emit_access_notify(device_id):
        print(f"[access-notify] throttled device_id={device_id}", flush=True)
        return False
    key = (device_id or "").strip() or "_unknown"
    with _ACCESS_NOTIFY_LOCK:
        _ACCESS_NOTIFY_ACTIVE.add(key)
    ps_script = _build_windows_access_prompt_ps(
        device_name=device_name,
        client_ip=client_ip,
        host_name=_resolve_host_name(),
        timeout_sec=60,
        key_changed=key_changed,
    )
    encoded_cmd = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")

    def _run():
        import subprocess
        try:
            print(
                f"[access-notify] spawning popup device_id={device_id} ip={client_ip} key_changed={int(bool(key_changed))}",
                flush=True,
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-STA", "-WindowStyle", "Hidden", "-EncodedCommand", encoded_cmd],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=70,
                check=False,
            )
            rc = int(proc.returncode or 0)
            outcome = _handle_windows_access_prompt_result(
                rc,
                device_id=device_id,
                port=port,
                bridge=bridge,
                event_log=event_log,
            )
            err_txt = (proc.stderr or b"").decode("utf-8", "replace").strip()
            print(f"[access-notify] done device_id={device_id} rc={rc} outcome={outcome} err={err_txt[:180]}", flush=True)
        except Exception as exc:
            print(f"[access-notify] failed device_id={device_id} err={exc}", flush=True)
        finally:
            with _ACCESS_NOTIFY_LOCK:
                _ACCESS_NOTIFY_ACTIVE.discard(key)

    threading.Thread(target=_run, daemon=True, name="AccessNotifyToast").start()
    return True


_RECEIVE_EXIT_OPEN_FOLDER = 10
_RECEIVE_EXIT_LOCATE = _RECEIVE_EXIT_OPEN_FOLDER
_RECEIVE_EXIT_OPEN_FILE = 11
_UNSAFE_DIRECT_OPEN_EXTS = frozenset({
    ".exe", ".bat", ".cmd", ".com", ".msi", ".msp", ".ps1", ".vbs", ".vbe",
    ".js", ".jse", ".wsf", ".wsh", ".scr", ".hta", ".reg", ".lnk", ".pif",
    ".cpl", ".msc", ".dll",
})


def _open_local_folder_or_select_file(receive_dir: str, files: Optional[List[str]] = None) -> None:
    """Open the received folder in Explorer/Finder, highlighting the single saved file when applicable."""
    norm_dir = os.path.normpath(str(receive_dir or "").strip())
    if not norm_dir or not os.path.isdir(norm_dir):
        return
    if sys.platform == "win32" and files and len(files) == 1:
        fname = os.path.basename(str(files[0] or "").strip())
        if fname:
            candidate = os.path.normpath(os.path.join(norm_dir, fname))
            try:
                in_root = os.path.commonpath([os.path.abspath(norm_dir), os.path.abspath(candidate)]) == os.path.abspath(norm_dir)
            except ValueError:
                in_root = False
            if in_root and os.path.isfile(candidate):
                try:
                    subprocess.Popen(["explorer.exe", "/select,", candidate], close_fds=True)
                    return
                except Exception:
                    pass
    _open_local_folder_in_explorer(norm_dir)


def _open_local_file_safely(
    receive_dir: str,
    files: Optional[List[str]] = None,
    open_file_path_fn=None,
    fallback_locate_fn=None,
) -> str:
    """Open a single non-executable received file with the OS default app, or fall back to folder/locate."""
    locate_fn = fallback_locate_fn or _open_local_folder_or_select_file
    norm_dir = os.path.normpath(str(receive_dir or "").strip())
    if norm_dir and os.path.isdir(norm_dir) and files and len(files) == 1:
        fname = os.path.basename(str(files[0] or "").strip())
        if fname:
            candidate = os.path.normpath(os.path.join(norm_dir, fname))
            try:
                in_root = os.path.commonpath([os.path.abspath(norm_dir), os.path.abspath(candidate)]) == os.path.abspath(norm_dir)
            except ValueError:
                in_root = False
            ext = os.path.splitext(candidate)[1].lower()
            if in_root and os.path.isfile(candidate) and ext not in _UNSAFE_DIRECT_OPEN_EXTS:
                if open_file_path_fn is not None:
                    open_file_path_fn(candidate)
                    return "opened_file"
                if sys.platform == "win32":
                    try:
                        if hasattr(os, "startfile"):
                            os.startfile(candidate)  # type: ignore[attr-defined]
                            return "opened_file"
                    except Exception:
                        pass
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", candidate], close_fds=True)
                    return "opened_file"
                else:
                    subprocess.Popen(["xdg-open", candidate], close_fds=True)
                    return "opened_file"
    locate_fn(norm_dir, files)
    return "opened_folder"


def _build_windows_receive_prompt_ps(
    sender_name: str,
    files: List[str],
    receive_dir: str,
    timeout_sec: int = 15,
    dark_mode: Optional[bool] = None,
) -> str:
    """Build PowerShell WPF floating-card script matching the access-request popup aesthetic."""
    safe_sender = (str(sender_name or "手机").replace("\r", " ").replace("\n", " ").strip()[:32]) or "手机"
    clean_files = [
        str(item).replace("\r", " ").replace("\n", " ").strip()
        for item in (files or [])
        if str(item).strip()
    ]
    is_single = len(clean_files) == 1
    if not clean_files:
        preview = "已保存新文件"
        sub_text = f"来自 {safe_sender} · 已保存"
    elif is_single:
        preview = clean_files[0]
        sub_text = f"来自 {safe_sender} · 点击卡片打开位置"
    elif len(clean_files) == 2:
        preview = f"{clean_files[0]}、{clean_files[1]}"
        sub_text = f"来自 {safe_sender} · 共 2 个文件"
    else:
        preview = f"{clean_files[0]}、{clean_files[1]} 等 {len(clean_files)} 个文件"
        sub_text = f"来自 {safe_sender} · 共 {len(clean_files)} 个文件"
    safe_dir = str(receive_dir or "").replace("\r", " ").replace("\n", " ").strip()
    pal = _wpf_prompt_palette(dark_mode=dark_mode, warn_accent=False)

    title_text = "已收到手机文件"
    win_title = "工作相册 · 已收到手机文件"
    timeout_ms = max(5, int(timeout_sec)) * 1000

    def _wpf_btn_lines(name: str, col: int, label: str, fg: str, bg: str, hover: str, bold: bool, margin: str = "") -> List[str]:
        weight = "SemiBold" if bold else "Medium"
        margin_attr = f' Margin="{margin}"' if margin else ""
        return [
            f'          <Button x:Name="{name}" Grid.Column="{col}" Height="36"{margin_attr} Content="{label}" FontSize="13" FontWeight="{weight}"',
            f'                  Foreground="{fg}" Background="{bg}" BorderThickness="0" Cursor="Hand">',
            '            <Button.Template>',
            '              <ControlTemplate TargetType="Button">',
            '                <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="10">',
            '                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>',
            '                </Border>',
            '                <ControlTemplate.Triggers>',
            '                  <Trigger Property="IsMouseOver" Value="True">',
            f'                    <Setter TargetName="Bd" Property="Background" Value="{hover}"/>',
            '                  </Trigger>',
            '                </ControlTemplate.Triggers>',
            '              </ControlTemplate>',
            '            </Button.Template>',
            '          </Button>',
        ]

    if is_single:
        col_defs = [
            '            <ColumnDefinition Width="1.25*"/>',
            '            <ColumnDefinition Width="*"/>',
            '            <ColumnDefinition Width="*"/>',
        ]
        action_btns = (
            _wpf_btn_lines("OpenFileBtn", 0, "打开文件", pal["primary_fg"], pal["primary_bg"], pal["primary_hover"], True)
            + _wpf_btn_lines("LocateBtn", 1, "打开位置", pal["neutral_fg"], pal["neutral_bg"], pal["neutral_hover"], False, "8,0,0,0")
            + _wpf_btn_lines("DismissBtn", 2, "忽略", pal["neutral_fg"], pal["neutral_bg"], pal["neutral_hover"], False, "8,0,0,0")
        )
        wire_btns = [
            "$openFileBtn = $win.FindName('OpenFileBtn')",
            "$locateBtn = $win.FindName('LocateBtn')",
            f"$openFileBtn.Add_Click({{ $script:resultCode = {_RECEIVE_EXIT_OPEN_FILE}; $win.Close() }})",
            f"$locateBtn.Add_Click({{ $script:resultCode = {_RECEIVE_EXIT_LOCATE}; $win.Close() }})",
        ]
    else:
        col_defs = [
            '            <ColumnDefinition Width="1.5*"/>',
            '            <ColumnDefinition Width="*"/>',
        ]
        action_btns = (
            _wpf_btn_lines("LocateBtn", 0, "打开文件夹", pal["primary_fg"], pal["primary_bg"], pal["primary_hover"], True)
            + _wpf_btn_lines("DismissBtn", 1, "忽略", pal["neutral_fg"], pal["neutral_bg"], pal["neutral_hover"], False, "8,0,0,0")
        )
        wire_btns = [
            "$locateBtn = $win.FindName('LocateBtn')",
            f"$locateBtn.Add_Click({{ $script:resultCode = {_RECEIVE_EXIT_LOCATE}; $win.Close() }})",
        ]

    xaml_lines = [
        '<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"',
        '        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"',
        '        WindowStyle="None" AllowsTransparency="True" Background="Transparent"',
        '        ResizeMode="NoResize" Topmost="True" ShowActivated="False" ShowInTaskbar="False"',
        '        WindowStartupLocation="Manual" Left="-9999" Top="-9999"',
        '        SizeToContent="Height" Width="408"',
        '        FontFamily="Segoe UI Variable Text, Microsoft YaHei UI, Segoe UI"',
        '        UseLayoutRounding="True" SnapsToDevicePixels="True"',
        '        TextOptions.TextFormattingMode="Display">',
        '  <Grid Margin="14">',
        f'    <Border x:Name="CardBorder" Background="{pal["card_bg"]}" BorderBrush="{pal["card_border"]}"',
        '            BorderThickness="1" CornerRadius="16" Padding="16,14,16,14">',
        '      <Border.Effect>',
        f'        <DropShadowEffect BlurRadius="22" ShadowDepth="6" Direction="270" Color="#0F172A" Opacity="{pal["shadow_opacity"]}"/>',
        '      </Border.Effect>',
        '      <Grid>',
        '        <Grid.RowDefinitions>',
        '          <RowDefinition Height="Auto"/>',
        '          <RowDefinition Height="Auto"/>',
        '          <RowDefinition Height="Auto"/>',
        '          <RowDefinition Height="Auto"/>',
        '        </Grid.RowDefinitions>',
        '        <Grid Grid.Row="0">',
        '          <Grid.ColumnDefinitions>',
        '            <ColumnDefinition Width="Auto"/>',
        '            <ColumnDefinition Width="*"/>',
        '            <ColumnDefinition Width="Auto"/>',
        '          </Grid.ColumnDefinitions>',
        f'          <Border Grid.Column="0" Width="36" Height="36" CornerRadius="10" Background="{pal["icon_bg"]}" VerticalAlignment="Center">',
        '            <Path Data="M3,7 A2,2 0 0 1 5,5 H9.2 L11,7 H19 A2,2 0 0 1 21,9 V18 A2,2 0 0 1 19,20 H5 A2,2 0 0 1 3,18 Z"',
        f'                  Width="18" Height="18" Stretch="Uniform" Stroke="{pal["icon_fg"]}"',
        '                  StrokeThickness="1.8" StrokeStartLineCap="Round" StrokeEndLineCap="Round"',
        '                  HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '          </Border>',
        '          <StackPanel Grid.Column="1" Margin="11,0,8,0" VerticalAlignment="Center">',
        f'            <TextBlock x:Name="TitleText" FontSize="14.5" FontWeight="SemiBold" Foreground="{pal["ink"]}"/>',
        f'            <TextBlock x:Name="SubText" FontSize="11.5" Margin="0,1,0,0" Foreground="{pal["muted"]}" TextTrimming="CharacterEllipsis"/>',
        '          </StackPanel>',
        f'          <Button x:Name="CloseBtn" Grid.Column="2" Width="28" Height="28" Content="×" FontSize="15"',
        f'                  Foreground="{pal["muted"]}" Background="Transparent" BorderThickness="0" Cursor="Hand" VerticalAlignment="Top">',
        '            <Button.Template>',
        '              <ControlTemplate TargetType="Button">',
        '                <Border x:Name="Bd" Background="{TemplateBinding Background}" CornerRadius="8">',
        '                  <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>',
        '                </Border>',
        '                <ControlTemplate.Triggers>',
        '                  <Trigger Property="IsMouseOver" Value="True">',
        f'                    <Setter TargetName="Bd" Property="Background" Value="{pal["soft_bg"]}"/>',
        '                  </Trigger>',
        '                </ControlTemplate.Triggers>',
        '              </ControlTemplate>',
        '            </Button.Template>',
        '          </Button>',
        '        </Grid>',
        f'        <Border x:Name="InfoCard" Grid.Row="1" Background="{pal["soft_bg"]}" BorderBrush="{pal["card_border"]}"',
        '                BorderThickness="1" CornerRadius="12" Padding="12,10" Margin="0,12,0,12" Cursor="Hand">',
        '          <StackPanel>',
        f'            <TextBlock x:Name="PreviewText" FontSize="13.5" FontWeight="SemiBold" Foreground="{pal["ink"]}" TextTrimming="CharacterEllipsis"/>',
        f'            <TextBlock x:Name="DirText" FontSize="11.5" Margin="0,3,0,0" Foreground="{pal["muted"]}" TextTrimming="CharacterEllipsis"/>',
        '          </StackPanel>',
        '        </Border>',
        '        <Grid Grid.Row="2">',
        '          <Grid.ColumnDefinitions>',
        *col_defs,
        '          </Grid.ColumnDefinitions>',
        *action_btns,
        '        </Grid>',
        '        <Grid x:Name="ProgressTrack" Grid.Row="3" Height="3" Margin="0,12,0,0">',
        f'          <Border Background="{pal["track_bg"]}" CornerRadius="2"/>',
        f'          <Border x:Name="ProgressFill" Background="{pal["bar_fg"]}" HorizontalAlignment="Left" CornerRadius="2"/>',
        '        </Grid>',
        '      </Grid>',
        '    </Border>',
        '  </Grid>',
        '</Window>',
    ]
    xaml_text = "\r\n".join(xaml_lines)

    return "\r\n".join([
        "$ProgressPreference = 'SilentlyContinue'",
        "Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Windows.Forms",
        "try {",
        "  if (-not ('DshWin32' -as [type])) {",
        '    Add-Type -TypeDefinition @"',
        "using System;",
        "using System.Runtime.InteropServices;",
        "public static class DshWin32 {",
        '  [DllImport("user32.dll", SetLastError = true)]',
        "  public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);",
        "}",
        '"@',
        "  }",
        "} catch {}",
        "$script:resultCode = 0",
        "$titleText = " + _ps_single_quote(title_text),
        "$subText = " + _ps_single_quote(sub_text),
        "$previewText = " + _ps_single_quote(preview),
        "$dirText = " + _ps_single_quote(safe_dir),
        "$winTitle = " + _ps_single_quote(win_title),
        "$softBg = [System.Windows.Media.BrushConverter]::new().ConvertFromString('" + pal["soft_bg"] + "')",
        "$softHover = [System.Windows.Media.BrushConverter]::new().ConvertFromString('" + pal["soft_hover"] + "')",
        "$xaml = @'",
        xaml_text,
        "'@",
        "$reader = [System.Xml.XmlNodeReader]::new([xml]$xaml)",
        "$win = [Windows.Markup.XamlReader]::Load($reader)",
        "$win.Title = $winTitle",
        "$win.FindName('TitleText').Text = $titleText",
        "$win.FindName('SubText').Text = $subText",
        "$win.FindName('PreviewText').Text = $previewText",
        "$win.FindName('DirText').Text = $dirText",
        "$infoCard = $win.FindName('InfoCard')",
        *wire_btns,
        "$dismissBtn = $win.FindName('DismissBtn')",
        "$closeBtn = $win.FindName('CloseBtn')",
        "$progressTrack = $win.FindName('ProgressTrack')",
        "$progressFill = $win.FindName('ProgressFill')",
        "$infoCard.Add_MouseEnter({ $infoCard.Background = $softHover })",
        "$infoCard.Add_MouseLeave({ $infoCard.Background = $softBg })",
        f"$infoCard.Add_MouseLeftButtonUp({{ $script:resultCode = {_RECEIVE_EXIT_LOCATE}; $win.Close() }})",
        "$dismissBtn.Add_Click({ $script:resultCode = 0; $win.Close() })",
        "$closeBtn.Add_Click({ $script:resultCode = 0; $win.Close() })",
        f"$totalMs = {timeout_ms}",
        "$activeMs = 0.0",
        "$lastTick = [System.Diagnostics.Stopwatch]::StartNew()",
        "$timer = New-Object System.Windows.Threading.DispatcherTimer",
        "$timer.Interval = [TimeSpan]::FromMilliseconds(100)",
        "$timer.Add_Tick({",
        "  $dt = $lastTick.Elapsed.TotalMilliseconds",
        "  $lastTick.Restart()",
        "  if (-not $win.IsMouseOver) { $activeMs += $dt }",
        "  $remain = [Math]::Max(0.0, 1.0 - ($activeMs / $totalMs))",
        "  $trackW = $progressTrack.ActualWidth",
        "  if ($trackW -gt 0) { $progressFill.Width = $trackW * $remain }",
        "  if ($activeMs -ge $totalMs) { $timer.Stop(); $win.Close() }",
        "})",
        "$placeBottomRight = {",
        "  try {",
        "    $scr = [System.Windows.Forms.Screen]::FromPoint([System.Windows.Forms.Cursor]::Position)",
        "    if (-not $scr) { $scr = [System.Windows.Forms.Screen]::PrimaryScreen }",
        "    $wa = $scr.WorkingArea",
        "    $src = [System.Windows.PresentationSource]::FromVisual($win)",
        "    $sx = 1.0; $sy = 1.0",
        "    if ($src -and $src.CompositionTarget) {",
        "      $m = $src.CompositionTarget.TransformToDevice",
        "      if ($m.M11 -gt 0) { $sx = $m.M11 }",
        "      if ($m.M22 -gt 0) { $sy = $m.M22 }",
        "    }",
        "    $w = if ($win.ActualWidth -gt 0) { $win.ActualWidth } else { 408 }",
        "    $h = if ($win.ActualHeight -gt 0) { $win.ActualHeight } else { 220 }",
        "    $win.Left = ($wa.Right / $sx) - $w - 4",
        "    $win.Top = ($wa.Bottom / $sy) - $h - 4",
        "  } catch {}",
        "}",
        "$win.Add_Loaded($placeBottomRight)",
        "$win.Add_ContentRendered({",
        "  & $placeBottomRight",
        "  try { [System.Media.SystemSounds]::Asterisk.Play() } catch {}",
        "  try {",
        "    $hwnd = (New-Object System.Windows.Interop.WindowInteropHelper($win)).Handle",
        "    if ($hwnd -ne [IntPtr]::Zero) {",
        "      [void][DshWin32]::SetWindowPos($hwnd, [IntPtr](-1), 0, 0, 0, 0, 0x0013)",
        "    }",
        "  } catch {}",
        "  $trackW = $progressTrack.ActualWidth",
        "  if ($trackW -gt 0) { $progressFill.Width = $trackW }",
        "  $lastTick.Restart()",
        "  $timer.Start()",
        "})",
        "try {",
        "  [void]$win.ShowDialog()",
        "} finally {",
        "  try { $timer.Stop() } catch {}",
        "}",
        "exit $script:resultCode",
    ])


def _handle_windows_receive_prompt_result(
    exit_code: int,
    receive_dir: str,
    files: Optional[List[str]] = None,
    open_folder_fn=None,
    open_file_fn=None,
) -> str:
    """Process user click outcome from Windows received-files floating card."""
    code = int(exit_code or 0)
    if code == _RECEIVE_EXIT_OPEN_FILE:
        opener = open_file_fn or _open_local_file_safely
        opener(receive_dir, files)
        return "opened_file"
    if code == _RECEIVE_EXIT_LOCATE:
        opener = open_folder_fn or _open_local_folder_or_select_file
        opener(receive_dir, files)
        return "opened_folder"
    return "dismissed"


def _notify_windows_files_received(sender_name: str, files: List[str], receive_dir: str) -> bool:
    """收到手机反传文件后弹出右下角悬浮卡片，点击卡片或「打开文件夹」直接打开接收目录。"""
    if sys.platform != "win32" or os.environ.get("PYTEST_CURRENT_TEST") or not files:
        return False
    ps_script = _build_windows_receive_prompt_ps(
        sender_name=sender_name,
        files=files,
        receive_dir=receive_dir,
        timeout_sec=15,
    )
    encoded_cmd = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")

    def _run():
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-STA", "-WindowStyle", "Hidden", "-EncodedCommand", encoded_cmd],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=45,
                check=False,
            )
            rc = int(proc.returncode or 0)
            outcome = _handle_windows_receive_prompt_result(
                rc,
                receive_dir=receive_dir,
                files=files,
            )
            err_txt = (proc.stderr or b"").decode("utf-8", "replace").strip()
            print(f"[receive-notify] done rc={rc} outcome={outcome} err={err_txt[:180]}", flush=True)
        except Exception as exc:
            print(f"[receive-notify] failed err={exc}", flush=True)

    threading.Thread(target=_run, daemon=True, name="ReceiveNotifyToast").start()
    return True


def build_lan_beacon_payload(ip: str, port: int = DEFAULT_PORT) -> Dict[str, Any]:
    """构建局域网信标 JSON 载荷（携带 hostId + hostName，供客户端 1:1 绑定防同网串连）。"""
    return {
        "service": "DeviceShareHub-OnlineGallery",
        "type": "beacon",
        "v": 1,
        "port": port,
        "url": f"http://{ip}:{port}",
        "ip": ip,
        "hostId": gallery_settings.get_host_id(),
        "hostName": _resolve_host_name(),
        "ts": int(time.time() * 1000),
    }


def start_lan_beacon(port: int = DEFAULT_PORT, beacon_port: int = BEACON_PORT):
    """
    后台线程：向局域网周期广播「在线相册服务」信标（UDP 45832），
    同时应答手机端主动探测。

    价值：
    - 手机端不必再全 /24 端口扫描，2 秒内即可拿到电脑地址；
    - 电脑 IP 变化后手机会自动跟随，在线相册读取稳定不掉线；
    - 不依赖 ADB 隧道，纯 Wi-Fi 设备（vivo / 华为 / 苹果）同样可用。
    """
    def _payload(ip: str) -> bytes:
        return json.dumps(build_lan_beacon_payload(ip, port), ensure_ascii=False).encode("utf-8")

    def _loop():
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("0.0.0.0", beacon_port))
            sock.settimeout(1.0)
        except Exception as exc:
            print(f"⚠️ 局域网信标启动失败（端口 {beacon_port}）：{exc}")
            return

        broadcast_targets = get_broadcast_targets()
        ip_cache = get_local_ip()
        local_ips = set(get_all_local_ips())
        last_broadcast = 0.0
        last_refresh = time.time()
        print(f"📣 局域网信标已启动：UDP {beacon_port} → {broadcast_targets}（每 {BEACON_INTERVAL:.0f}s 一次）")

        while True:
            now = time.time()
            # 每 30 秒刷新一次本机 IP 与广播目标（切换网络/IP 变化时自动跟上），并刷新在线手机右键菜单
            if now - last_refresh > 30:
                ip_cache = get_local_ip()
                local_ips = set(get_all_local_ips())
                broadcast_targets = get_broadcast_targets()
                last_refresh = now
                if sys.platform == "win32" and not os.environ.get("PYTEST_CURRENT_TEST"):
                    OnlineGalleryHandler._trigger_admin_lan_refresh(force=False)

            if now - last_broadcast >= BEACON_INTERVAL:
                data = _payload(ip_cache)
                for target in broadcast_targets:
                    try:
                        sock.sendto(data, (target, beacon_port))
                    except Exception:
                        pass
                last_broadcast = now

            # 应答手机主动探测（广播被路由器拦截时的兜底通路）
            try:
                packet, addr = sock.recvfrom(2048)
                text = packet.decode("utf-8", "ignore").strip()
                # 关键防护：信标本身是 JSON，若不排除会被误判成探测包，
                # 导致服务给自己回信、无限自问自答形成广播风暴。
                if text.startswith("{"):
                    continue
                # 同样忽略来自本机的报文（多网卡/回环场景）
                if addr and addr[0] in local_ips:
                    continue
                if BEACON_MAGIC in text or "ZWMDS2" in text.upper():
                    sock.sendto(_payload(ip_cache), addr)
            except socket.timeout:
                pass
            except Exception:
                pass

    t = threading.Thread(target=_loop, daemon=True, name="LanBeacon")
    t.start()

_FAILED_DEVICE_COOLDOWN: Dict[str, float] = {}
_FAILED_DEVICE_COOLDOWN_LOCK = threading.Lock()

def start_clipboard_watcher(port: int = DEFAULT_PORT):
    """电脑端 Windows 剪贴板自动监视守护线程：
    用户在电脑端 Ctrl+C 复制新文案时，自动下发给局域网中所有在线手机。
    若该文案正是从手机端刚刚同步过来的，则跳过避免回路反弹。
    同时对休眠/脱网设备实施 0.4s 快速超时和 30s 熔断保护，杜绝守护线程阻塞。
    """
    if os.name != "nt":
        return

    def _watcher_loop():
        time.sleep(2.0)
        while True:
            try:
                time.sleep(1.0)
                import win32clipboard
                text = ""
                try:
                    win32clipboard.OpenClipboard()
                    if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                        text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                    win32clipboard.CloseClipboard()
                except Exception:
                    pass

                norm = _normalize_clipboard_text(text)
                if not norm:
                    continue

                if is_same_as_last_synced_clipboard(norm):
                    continue

                set_last_synced_clipboard(norm)

                phone_cache = getattr(OnlineGalleryHandler, "phone_cache", None)
                if not phone_cache:
                    continue
                try:
                    devices = phone_cache.get(force=False)
                except Exception:
                    devices = []

                if not devices:
                    continue

                payload = json.dumps({"text": text, "label": "PC-AutoSync", "autoClearSec": 180}).encode("utf-8")
                now = time.time()
                for d in devices:
                    ip = d.get("ip")
                    if not ip:
                        continue
                    if not d.get("clipboardSyncEnabled", False):
                        continue
                    phone_port = d.get("port", phone_sync.PHONE_ALBUM_PORT)
                    dev_key = f"{ip}:{phone_port}"

                    with _FAILED_DEVICE_COOLDOWN_LOCK:
                        cooldown_until = _FAILED_DEVICE_COOLDOWN.get(dev_key, 0.0)
                        if now < cooldown_until:
                            continue

                    url = f"http://{ip}:{phone_port}/v2/clipboard"
                    try:
                        req_obj = urllib.request.Request(
                            url,
                            data=payload,
                            headers={"Content-Type": "application/json; charset=utf-8"},
                            method="POST",
                        )
                        # 0.4s 极速超时，杜绝休眠或离线设备阻塞守护线程
                        with urllib.request.urlopen(req_obj, timeout=0.4) as resp:
                            if resp.status == 200:
                                with _FAILED_DEVICE_COOLDOWN_LOCK:
                                    _FAILED_DEVICE_COOLDOWN.pop(dev_key, None)
                                print(f"[ClipboardSync] 📋 电脑剪贴板已自动同步至 {ip}:{phone_port} ({len(text)} 字符)")
                    except Exception:
                        # 熔断 30 秒，避免持续重试超时导致线程堆积卡顿
                        with _FAILED_DEVICE_COOLDOWN_LOCK:
                            _FAILED_DEVICE_COOLDOWN[dev_key] = time.time() + 30.0
            except Exception:
                pass

    t = threading.Thread(target=_watcher_loop, daemon=True, name="ClipboardWatcher")
    t.start()



_service_mutex = None

def record_work_usage_event(
    scanner: WorkScanner,
    work_id: str,
    device_name: str = "远程设备",
    platform: str = "小红书/抖音",
    version_tag: str = "",
    force_move: bool = False,
) -> Optional[Dict[str, Any]]:
    """Shared work-usage recorder for LAN HTTP /api/online/use-work and Cloudflare remote catalog events."""
    target_work = scanner.get_work(work_id)
    if not target_work:
        return None
    dir_path = target_work["path"]
    is_link = target_work.get("is_symlink", False) or is_junction_or_symlink(dir_path)
    if is_link:
        source_p = target_work.get("source_path") or resolve_junction_source(dir_path)
        if source_p and os.path.isdir(source_p):
            dir_path = source_p

    tag_file = os.path.join(dir_path, "作品标签.json")
    tag_data: Dict[str, Any] = {}
    if os.path.exists(tag_file):
        try:
            with open(tag_file, "r", encoding="utf-8-sig") as fp:
                tag_data = json.load(fp)
        except Exception:
            pass
    dist = tag_data.setdefault("distribution", {})
    current_count = int(dist.get("useCount", target_work.get("useCount", 0)))
    new_count = current_count + 1
    dist["useCount"] = new_count

    eff_tag = version_tag or platform
    dispatched_versions = dist.get("dispatchedVersions", [])
    if eff_tag and eff_tag not in dispatched_versions:
        dispatched_versions.append(eff_tag)
    dist["dispatchedVersions"] = dispatched_versions

    dispatched_list = dist.get("dispatchedTo", [])
    record_str = f"{device_name} ({platform} @ {time.strftime('%Y-%m-%d %H:%M:%S')})"
    if record_str not in dispatched_list:
        dispatched_list.append(record_str)
    dist["dispatchedTo"] = dispatched_list
    dist["lastDispatchedAt"] = time.strftime("%Y-%m-%dT%H:%M:%S+08:00")
    dist["status"] = f"已使用{new_count}次"
    dist["lastUsedAtMs"] = int(time.time() * 1000)

    try:
        atomic_write_json(tag_file, tag_data, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Warn] Failed to write tag file: {e}")

    manifest_file = os.path.join(dir_path, "manifest.json")
    if os.path.exists(manifest_file):
        try:
            with open(manifest_file, "r", encoding="utf-8-sig") as mfp:
                m_data = json.load(mfp)
            m_data["distribution"] = dist
            m_data["used"] = True
            atomic_write_json(manifest_file, m_data, ensure_ascii=False, indent=2)
        except Exception as _me:
            print(f"[Warn] Failed to sync manifest.json: {_me}")

    log_file = _get_device_usage_log_file(scanner.root)
    try:
        exists = os.path.exists(log_file)
        with open(log_file, "a", encoding="utf-8") as fp:
            if not exists:
                fp.write("时间,设备名,源作品,使用次数,平台,操作\n")
            fp.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')},{device_name},{work_id},{new_count},{platform},手机在线直用打标\n")
    except Exception as e:
        print(f"[Warn] Failed to write usage log: {e}")

    moved = False
    target_dest_path = ""
    max_u = int(target_work.get("maxUses") or 2)
    should_move = bool(force_move or new_count >= max_u)
    if should_move and new_count >= 1:
        moved, target_dest_path, _ = OnlineGalleryHandler._move_work_to_stage1(None, target_work, device_name, "use_auto_dispatched") if False else (False, "", "")
    return {
        "target_work": target_work,
        "dir_path": dir_path,
        "new_count": new_count,
        "dist": dist,
        "should_move": should_move,
    }


def _acquire_service_instance_mutex():
    global _service_mutex
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            MUTEX_NAME = "Local\\DeviceShareHub_OnlineGallery_Service_Instance_Mutex"
            kernel32 = ctypes.windll.kernel32
            CreateMutexW = kernel32.CreateMutexW
            CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
            CreateMutexW.restype = wintypes.HANDLE
            h = CreateMutexW(None, True, MUTEX_NAME)
            ERROR_ALREADY_EXISTS = 183
            if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
                print("[SingleInstance] Another online_gallery_service is already running. Exiting.")
                sys.exit(0)
            _service_mutex = h
        except Exception:
            pass

def _ensure_normal_process_priority():
    """Avoid BelowNormal I/O & CPU throttling when started under Task Scheduler."""
    if os.name == "nt":
        try:
            import ctypes
            NORMAL_PRIORITY_CLASS = 0x00000020
            kernel32 = ctypes.windll.kernel32
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), NORMAL_PRIORITY_CLASS)
        except Exception:
            pass

def run_service(port: int = DEFAULT_PORT, library_root: str = DEFAULT_LIBRARY_ROOT,
                enable_adb: bool = False, *, library_profile: str = "legacy", managed=None, local_preview=False):
    if managed and managed["profile"] == "folders":
        library_profile = "generic"
    generic = library_profile == "generic"
    if not library_root or not os.path.isdir(library_root):
        raise ValueError("请在设置中选择已有的相册目录，或传入 --root")
    if not local_preview:
        _acquire_service_instance_mutex()
    _ensure_normal_process_priority()

    legacy_writes_enabled = (library_profile == "legacy") or bool(managed and managed.get("legacy_writes"))
    scanner = WorkScanner(
        library_root,
        library_profile=library_profile,
        enable_legacy_writes=legacy_writes_enabled,
        enable_source_compare=legacy_writes_enabled,
    )
    OnlineGalleryHandler.scanner = scanner
    OnlineGalleryHandler.bridge = None
    OnlineGalleryHandler.managed = managed

    # 【DSH-117】默认 ThreadingHTTPServer 的 request_queue_size 只有 5：
    # 多部手机同时拉列表 + 缩略图时，第 6 个连接直接被内核拒掉，
    # 手机端表现为「正在连接电脑在线相册…」一直转圈直到超时，服务端零报错。
    # daemon_threads 保证退出时工作线程不把进程拖住。
    class _LanHTTPServer(ThreadingHTTPServer):
        daemon_threads = True
        request_queue_size = 128
        allow_reuse_address = True

        def server_bind(self):
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                try:
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 0)
                except Exception:
                    pass
            if self.allow_reuse_address:
                try:
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                except Exception:
                    pass
            super().server_bind()

    loopback_only = local_preview or (generic and managed is None)
    bind_host = "127.0.0.1" if loopback_only else "0.0.0.0"
    server = None
    for attempt in range(15):
        try:
            server = _LanHTTPServer((bind_host, port), OnlineGalleryHandler)
            break
        except OSError as e:
            if attempt < 14:
                time.sleep(1.0)
            else:
                raise e

    local_ip = bind_host if loopback_only else get_local_ip()
    print(f"================================================================")
    print(f"🚀 Device Share Hub - 电脑在线相册服务已就绪")
    print(f"📡 访问地址: http://{local_ip}:{port}")
    print(f"📂 作品真源目录: {library_root}")
    print(f"📁 成品库模式: {library_profile}")
    print(f"================================================================")

    # 立即启动 HTTP 监听循环（避免首次预热扫描耗时阻塞探活心跳）
    _seed_local_update_manifest()
    serve_thread = threading.Thread(target=server.serve_forever, daemon=True, name="HttpServe")
    serve_thread.start()
    if not loopback_only:
        OnlineGalleryHandler._schedule_windows_context_menu_sync(force=True)
        OnlineGalleryHandler._trigger_admin_lan_refresh(force=False)

    # 启动纯静默 ADB 隧道守护（0 弹窗 0 黑框）
    if enable_adb and not loopback_only:
        start_adb_reverse_daemon(port)

    # 启动局域网信标广播：手机端零扫描、秒级发现，IP 变化自动跟随
    if not loopback_only:
        start_lan_beacon(port)
        if not generic and (managed is None or managed["legacy_writes"]):
            start_clipboard_watcher(port)

    # 首次预热扫描
    works = scanner.scan(force=True)
    print(f"✨ 初始加载完成，共发现 {len(works)} 套存量成品作品")

    bridge = None
    if not loopback_only and RemoteCatalogBridge is not None and (managed is None or managed["remote_bridge"]):
        try:
            state_dir = Path(os.environ.get("LOCALAPPDATA", os.path.dirname(os.path.abspath(__file__)))) / "DeviceShareHub" / "remote_catalog"

            def _bridge_get_works():
                rev = int(getattr(scanner, "_scan_revision", 0))
                cur = scanner.scan(force=False)
                return rev, cur, scanner.root

            def _bridge_get_image_path(work_id: str, image_name: str):
                w_item = scanner.get_work(work_id)
                if not w_item:
                    return None
                return scanner.resolve_image_for_work(w_item, image_name)

            def _bridge_get_thumb(work_id: str, image_name: str):
                img_path = _bridge_get_image_path(work_id, image_name)
                if not img_path or not os.path.isfile(img_path):
                    return None
                return build_thumbnail_bytes(img_path, os.path.getmtime(img_path))

            def _bridge_mark_used(work_id: str, platform: str):
                record_work_usage_event(scanner, work_id, device_name="远程相册", platform=platform)
                scanner.scan(force=True)

            bridge = RemoteCatalogBridge(
                state_dir=state_dir,
                get_works_fn=_bridge_get_works,
                get_thumb_fn=_bridge_get_thumb,
                mark_work_used_fn=_bridge_mark_used,
                get_source_file_fn=_bridge_get_image_path,
            )
            bridge.catalog_direct_allowed = lambda device_id: (
                admin_console.normalize_permission(load_authorized_devices().get(device_id)) in ("rw", "ro")
            )
            OnlineGalleryHandler.bridge = bridge
            bridge.start()
            OnlineGalleryHandler._trigger_admin_cloud_refresh(bridge)
            print(f"[RemoteCatalog] 已启动受控远程在线相册桥接 workspaceId={bridge.workspace_id}")
        except Exception as _be:
            print(f"[RemoteCatalog] 启动失败（仅影响跨网远程目录，不影响局域网）: {_be}")

    # DSH-110：启动文件系统轮询线程（无第三方依赖，60 秒/次）
    scanner._start_watchdog_loop()

    try:
        serve_thread.join()
    except KeyboardInterrupt:
        print("\n服务正在平稳退出...")
    except Exception as e:
        import traceback
        traceback.print_exc()
        with open(os.path.join(os.environ.get("DSH_GALLERY_LOG_DIR") or os.path.dirname(__file__), "crash.log"), "w", encoding="utf-8") as fp:
            fp.write(traceback.format_exc())
    finally:
        if bridge is not None:
            try:
                bridge.stop()
            except Exception:
                pass
        scanner.stop_watchdog()
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass
        with open(os.path.join(os.environ.get("DSH_GALLERY_LOG_DIR") or os.path.dirname(__file__), "exit.log"), "w", encoding="utf-8") as fp:
            fp.write(f"Exited at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Online Gallery LAN Service")
    parser.add_argument("pos_port", nargs="?", type=int, default=None, help="Port (positional)")
    parser.add_argument("pos_root", nargs="?", type=str, default=None, help="Library root (positional)")
    parser.add_argument("--port", type=int, default=None, help="Port")
    parser.add_argument("--root", type=str, default=None, help="Library root")
    parser.add_argument("--enable-adb", action="store_true", default=False, help="Enable legacy ADB reverse daemon")
    parser.add_argument("--library-profile", choices=("legacy", "generic"), default="legacy")
    args = parser.parse_args()
    if args.library_profile == "generic" and not (args.root or args.pos_root):
        parser.error("--library-profile generic requires --root")

    target_port = args.port or args.pos_port or DEFAULT_PORT
    target_root = args.root or args.pos_root or DEFAULT_LIBRARY_ROOT
    run_service(target_port, target_root, enable_adb=args.enable_adb, library_profile=args.library_profile)
