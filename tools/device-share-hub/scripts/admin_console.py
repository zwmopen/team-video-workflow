# -*- coding: utf-8 -*-
"""V19 Desktop Admin Console Backend (Permissions, File Transfer, Event Logs, Settings & Backup).

Keeps all business logic cleanly separated from HTTP boilerplate and supports isolated testing.
"""
from __future__ import annotations

import base64
from collections import deque
import copy
import hashlib
import http.client
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

import gallery_settings


PERMISSION_VALUES = ("unconfirmed", "rw", "ro", "banned")
LOG_CATEGORIES = ("all", "device", "transfer", "change", "runtime")

_SECRET_PATTERN = re.compile(
    r"(?i)(token|secret|password|authorization|api[_-]?key|private[_-]?key|cookie)\s*[:=]\s*[^\s,;\"']+"
)


def redact_text(text: str) -> str:
    """Mask sensitive secrets before persisting or exporting logs."""
    return _SECRET_PATTERN.sub(lambda m: f"{m.group(1)}=[REDACTED]", str(text or ""))


def short_device_id(device_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", str(device_id or "")).upper()
    if len(cleaned) >= 4:
        return cleaned[-4:]
    return cleaned or "0000"


def normalize_permission(item: Optional[Dict[str, Any]]) -> str:
    """Resolve effective permission from stored device entry (backward-compatible).

    历史上本机把「已自动放行」的设备写为 allowed_at（没有 permission/approved_at）。
    这类设备是用户日常在用的本机设备，不能因为升级版本就退回「待确认」重新授权，
    因此 allowed_at 与 approved_at 一样按可读可写处理。
    """
    if not isinstance(item, dict):
        return "unconfirmed"
    perm = str(item.get("permission") or "").strip().lower()
    if perm in PERMISSION_VALUES:
        return perm
    if item.get("banned_at"):
        return "banned"
    if item.get("approved_at") or item.get("allowed_at"):
        return "rw"
    return "unconfirmed"


def _startup_link_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "DSH-OnlineGallery-AutoStart.lnk"


def query_autostart_enabled(startup_link: Optional[Path] = None) -> bool:
    link = startup_link or _startup_link_path()
    return link.is_file()


def set_autostart_enabled(enabled: bool, startup_link: Optional[Path] = None) -> Tuple[bool, str]:
    """Register or remove real Windows Startup shortcut for OnlineGallery."""
    link = startup_link or _startup_link_path()
    if not enabled:
        try:
            if link.exists():
                link.unlink()
            return False, ""
        except OSError as exc:
            return query_autostart_enabled(link), f"取消开机自启失败：{exc}"

    script_dir = Path(__file__).resolve().parent
    restart_ps1 = script_dir / "restart_online_gallery.ps1"
    if os.name != "nt":
        return False, "仅 Windows 支持注册开机自启"
    if not restart_ps1.is_file():
        return False, f"缺少启动脚本：{restart_ps1}"
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        ps_cmd = (
            "$ws = New-Object -ComObject WScript.Shell; "
            f"$sc = $ws.CreateShortcut('{str(link).replace(chr(39), chr(39)*2)}'); "
            "$sc.TargetPath = (Get-Command powershell.exe).Source; "
            f"$sc.Arguments = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"{str(restart_ps1)}\"'; "
            f"$sc.WorkingDirectory = '{str(script_dir)}'; "
            "$sc.WindowStyle = 7; "
            "$sc.Description = '工作相册开机自启'; "
            "$sc.Save()"
        )
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return query_autostart_enabled(link), ""
    except Exception as exc:
        return query_autostart_enabled(link), f"注册开机自启失败：{exc}"


def _default_pause_flag() -> Path:
    return Path(r"D:\AICode\运行数据\应用状态\后台服务控制\online-gallery.paused")


def set_keep_alive_state(enabled: bool, pause_flag: Optional[Path] = None) -> Tuple[bool, str]:
    """Persist real keep-alive control state compatible with online_gallery_supervisor.py."""
    flag = pause_flag or Path(os.environ.get("DSH_PAUSE_FLAG") or _default_pause_flag())
    try:
        flag.parent.mkdir(parents=True, exist_ok=True)
        if enabled:
            flag.write_text("off", encoding="utf-8")
        else:
            flag.write_text("paused_by_settings", encoding="utf-8")
        return enabled, ""
    except OSError as exc:
        return False, f"更新保活状态失败：{exc}"


class AdminEventLog:
    """Bounded, categorized, secret-redacted local event log store."""

    def __init__(self, log_path: Path, max_entries: int = 1500, max_bytes: int = 2 * 1024 * 1024):
        self.log_path = Path(log_path)
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._entries: deque[Dict[str, Any]] = deque(maxlen=max_entries)
        self._load()

    def _load(self) -> None:
        if not self.log_path.is_file():
            return
        try:
            with self.log_path.open("r", encoding="utf-8", errors="replace") as fp:
                for line in fp:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        if isinstance(item, dict):
                            self._entries.append(item)
                    except json.JSONDecodeError:
                        continue
        except OSError:
            pass

    def _rotate_if_needed_locked(self) -> None:
        try:
            if not self.log_path.is_file() or self.log_path.stat().st_size < self.max_bytes:
                return
            recent = list(self._entries)[- (self.max_entries // 2):]
            tmp = self.log_path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as fp:
                for item in recent:
                    fp.write(json.dumps(item, ensure_ascii=False) + "\n")
            os.replace(tmp, self.log_path)
        except OSError:
            pass

    def record(
        self,
        category: str,
        message: str,
        status: str = "正常",
        level: str = "info",
        device_id: str = "",
        task_id: str = "",
        detail: str = "",
    ) -> Dict[str, Any]:
        cat = category if category in ("device", "transfer", "change", "runtime") else "runtime"
        now_ms = int(time.time() * 1000)
        entry = {
            "id": uuid.uuid4().hex[:12],
            "ts": now_ms,
            "time": time.strftime("%H:%M:%S", time.localtime(now_ms / 1000)),
            "dateTime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_ms / 1000)),
            "category": cat,
            "level": level,
            "status": redact_text(status),
            "message": redact_text(message)[:300],
            "deviceId": short_device_id(device_id) if device_id else "",
            "taskId": str(task_id or "")[:32],
            "detail": redact_text(detail)[:300],
        }
        with self._lock:
            self._entries.append(entry)
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                self._rotate_if_needed_locked()
                with self.log_path.open("a", encoding="utf-8") as fp:
                    fp.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError:
                pass
        return entry

    def query(self, category: str = "all", q: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        cat = (category or "all").strip().lower()
        needle = (q or "").strip().lower()
        with self._lock:
            items = list(self._entries)
        items.reverse()
        out = []
        for item in items:
            if cat != "all" and item.get("category") != cat:
                continue
            if needle:
                hay = f"{item.get('message','')} {item.get('status','')} {item.get('detail','')} {item.get('deviceId','')}".lower()
                if needle not in hay:
                    continue
            out.append(item)
            if len(out) >= limit:
                break
        return out

    def export_redacted(self) -> Dict[str, Any]:
        return {
            "exportedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "hostId": gallery_settings.get_host_id(),
            "count": len(self._entries),
            "events": self.query(category="all", limit=self.max_entries),
        }


class TransferQueueManager:
    """Manages desktop-to-device file/folder transfers over Protocol V2 (LAN/USB/P2P)."""

    MAX_ZIP_BATCH_BYTES = 1_800_000_000  # ~1.68 GiB, safely under 32-bit ZIP 4 GiB limit
    MAX_ZIP_BATCH_FILES = 9_500          # safely under Android DocumentTreeExporter 10,000 entry limit
    STREAM_CHUNK_BYTES = 1024 * 1024     # 1 MiB streaming buffer

    def __init__(
        self,
        event_log: AdminEventLog,
        staging_dir: Path,
        stats_recorder: Optional[Callable[..., None]] = None,
        *,
        max_zip_batch_bytes: Optional[int] = None,
        max_zip_batch_files: Optional[int] = None,
    ):
        self.event_log = event_log
        self.staging_dir = Path(staging_dir)
        self.stats_recorder = stats_recorder
        self.max_zip_batch_bytes = int(max_zip_batch_bytes or self.MAX_ZIP_BATCH_BYTES)
        self.max_zip_batch_files = int(max_zip_batch_files or self.MAX_ZIP_BATCH_FILES)
        self._lock = threading.Lock()
        self._tasks: Dict[str, Dict[str, Any]] = {}
        self._order: deque[str] = deque(maxlen=120)
        self._cancel_flags: Dict[str, threading.Event] = {}

    def list_tasks(self) -> List[Dict[str, Any]]:
        with self._lock:
            result = []
            for tid in reversed(list(self._order)):
                task = self._tasks.get(tid)
                if task:
                    tcopy = {k: v for k, v in task.items() if k != "_file_specs"}
                    result.append(tcopy)
            return result

    @staticmethod
    def _is_reparse_point(path: Path) -> bool:
        try:
            st = os.lstat(path)
            return bool(getattr(st, "st_file_attributes", 0) & 0x400) or os.path.islink(path)
        except OSError:
            return False

    def collect_local_file_specs(
        self,
        paths: List[str],
        *,
        exclude_dirs: Optional[List[str]] = None,
        exclude_files: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        ex_dirs = {str(x).strip() for x in (exclude_dirs or []) if str(x).strip()}
        ex_files = {str(x).strip() for x in (exclude_files or []) if str(x).strip()}
        collected: List[Dict[str, Any]] = []
        for raw in paths:
            p = Path(str(raw))
            if p.is_file():
                if p.name in ex_files:
                    continue
                collected.append({
                    "name": p.name,
                    "relName": p.name,
                    "path": str(p),
                    "size": p.stat().st_size,
                })
            elif p.is_dir():
                base = p.parent
                for root, dirnames, files in os.walk(p, topdown=True, followlinks=False):
                    root_path = Path(root)
                    pruned = []
                    for d in sorted(dirnames):
                        if root_path == p and d in ex_dirs:
                            continue
                        if self._is_reparse_point(root_path / d):
                            continue
                        pruned.append(d)
                    dirnames[:] = pruned
                    for fn in sorted(files):
                        if root_path == p and fn in ex_files:
                            continue
                        if fn.startswith("~$") or fn.lower() in ("thumbs.db", "desktop.ini", ".ds_store"):
                            continue
                        fp = root_path / fn
                        if not fp.is_file() or self._is_reparse_point(fp):
                            continue
                        rel = fp.relative_to(base).as_posix()
                        collected.append({
                            "name": fn,
                            "relName": rel,
                            "path": str(fp),
                            "size": fp.stat().st_size,
                        })
        return collected

    def _collect_local_files(self, paths: List[str]) -> List[Tuple[str, Path]]:
        return [(s["relName"], Path(s["path"])) for s in self.collect_local_file_specs(paths)]

    @staticmethod
    def _needs_folder_zip(specs: List[Dict[str, Any]]) -> bool:
        if not specs:
            return False
        if len(specs) == 1 and str(specs[0].get("relName") or specs[0].get("name") or "").lower().endswith(".zip"):
            return False
        return any("/" in str(s.get("relName") or "") for s in specs)

    def _build_zip_batches(
        self,
        specs: List[Dict[str, Any]],
        task_id: str,
        cancel_ev: Optional[threading.Event] = None,
    ) -> Tuple[List[List[Dict[str, Any]]], Path]:
        """Pack nested directory trees into <=1.8 GiB ZIP batches so Android SAF preserves full hierarchy
        without exceeding the 32-bit 4 GiB ZIP limit."""
        groups: List[List[Dict[str, Any]]] = []
        cur: List[Dict[str, Any]] = []
        cur_bytes = 0
        for spec in specs:
            sz = int(spec.get("size") or Path(spec["path"]).stat().st_size)
            est = sz + 256
            if cur and (cur_bytes + est > self.max_zip_batch_bytes or len(cur) >= self.max_zip_batch_files):
                groups.append(cur)
                cur = []
                cur_bytes = 0
            cur.append(spec)
            cur_bytes += est
        if cur:
            groups.append(cur)

        batch_dir = self.staging_dir / f"zips-{task_id}"
        batch_dir.mkdir(parents=True, exist_ok=True)
        batches: List[List[Dict[str, Any]]] = []
        for idx, group in enumerate(groups, start=1):
            if cancel_ev and cancel_ev.is_set():
                break
            zip_name = f"folder-{task_id}-part{idx}of{len(groups)}.zip"
            zip_path = batch_dir / zip_name
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED, allowZip64=False) as zf:
                for item in group:
                    if cancel_ev and cancel_ev.is_set():
                        break
                    arcname = str(item.get("relName") or item.get("name") or Path(item["path"]).name).replace("\\", "/").lstrip("/")
                    zf.write(item["path"], arcname=arcname)
            batches.append([{
                "name": zip_name,
                "relName": zip_name,
                "path": str(zip_path),
                "size": zip_path.stat().st_size,
                "_sourceFileCount": len(group),
            }])
        return batches, batch_dir

    @classmethod
    def _sha256_file_stream(cls, fp: Path, cancel_ev: Optional[threading.Event] = None) -> Tuple[str, int]:
        h = hashlib.sha256()
        total = 0
        with fp.open("rb") as f:
            while True:
                if cancel_ev and cancel_ev.is_set():
                    raise RuntimeError("用户取消传送")
                chunk = f.read(cls.STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                h.update(chunk)
                total += len(chunk)
        return h.hexdigest(), total

    @classmethod
    def _put_file_streaming(
        cls,
        ip: str,
        port: int,
        route: str,
        fp: Path,
        rel_name: str,
        mime: str,
        sha: str,
        size: int,
        cancel_ev: Optional[threading.Event],
        on_chunk: Callable[[int], None],
    ) -> None:
        conn = http.client.HTTPConnection(ip, port, timeout=120)
        try:
            conn.putrequest("PUT", route)
            conn.putheader("Content-Type", "application/octet-stream")
            conn.putheader("Content-Length", str(size))
            conn.putheader("X-File-Name", urllib.parse.quote(rel_name, safe=""))
            conn.putheader("X-File-Mime", mime)
            conn.putheader("X-File-Sha256", sha)
            conn.endheaders()
            with fp.open("rb") as f:
                while True:
                    if cancel_ev and cancel_ev.is_set():
                        raise RuntimeError("用户取消传送")
                    chunk = f.read(cls.STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    conn.send(chunk)
                    on_chunk(len(chunk))
            resp = conn.getresponse()
            body = resp.read()
            if resp.status not in (200, 201, 204):
                msg = body.decode("utf-8", errors="ignore")[:200]
                raise OSError(f"上传分片失败 HTTP {resp.status} {msg}".strip())
        finally:
            conn.close()

    def enqueue_transfer(
        self,
        targets: List[Dict[str, Any]],
        file_specs: List[Dict[str, Any]],
        channel: str = "LAN",
        text: str = "",
        pack_zip: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if not targets:
            raise ValueError("请至少选择一台在线设备")
        if not file_specs:
            raise ValueError("请先选择或拖入要传送的文件")

        if pack_zip is None:
            pack_zip = len(file_specs) > 1 and any("/" in str(s.get("relName") or "") for s in file_specs)

        task_id = f"tx-{uuid.uuid4().hex[:12]}"
        total_bytes = sum(int(f.get("size") or 0) for f in file_specs)
        names = [str(f.get("relName") or f.get("name") or "file") for f in file_specs]
        summary_name = names[0] if len(names) == 1 else f"{names[0]} 等 {len(names)} 个文件"

        task = {
            "taskId": task_id,
            "fileName": summary_name,
            "fileCount": len(file_specs),
            "totalBytes": total_bytes,
            "sentBytes": 0,
            "progressPct": 0,
            "speedBps": 0,
            "channel": channel,
            "status": "queued",
            "error": "",
            "targets": [
                {
                    "deviceId": t.get("deviceId", ""),
                    "name": t.get("displayName") or t.get("deviceName") or t.get("ip") or "设备",
                    "ip": t.get("ip", ""),
                    "port": int(t.get("port") or 45833),
                }
                for t in targets
            ],
            "text": text,
            "createdAt": int(time.time() * 1000),
            "_pack_zip": bool(pack_zip),
            "_file_specs": file_specs,
        }
        cancel_ev = threading.Event()
        with self._lock:
            self._tasks[task_id] = task
            self._cancel_flags[task_id] = cancel_ev
            self._order.append(task_id)

        self.event_log.record(
            "transfer",
            f"已加入传送队列：{summary_name} → {len(targets)} 台设备",
            status="排队中",
            task_id=task_id,
        )
        worker = threading.Thread(target=self._run_task, args=(task_id,), daemon=True)
        worker.start()
        return {k: v for k, v in task.items() if k != "_file_specs"}

    def cancel_task(self, task_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(task_id)
            ev = self._cancel_flags.get(task_id)
            if not task:
                return False
            if ev:
                ev.set()
            if task["status"] in ("queued", "running"):
                task["status"] = "cancelled"
                task["error"] = "用户取消传送"
                self.event_log.record("transfer", f"已取消传送：{task['fileName']}", status="已取消", task_id=task_id)
            return True

    def retry_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            old = self._tasks.get(task_id)
            if not old:
                return None
            specs = [s for s in old.get("_file_specs", []) if Path(s["path"]).is_file()]
            targets = [{"deviceId": t["deviceId"], "displayName": t["name"], "ip": t["ip"], "port": t["port"]} for t in old["targets"]]
            channel = old.get("channel", "LAN")
            text = old.get("text", "")
        if not specs:
            raise ValueError("原临时文件已清理，请重新拖入或选择文件")
        return self.enqueue_transfer(targets, specs, channel=channel, text=text)

    def _run_task(self, task_id: str) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            cancel_ev = self._cancel_flags.get(task_id)
            if not task:
                return
            task["status"] = "running"
            specs = list(task["_file_specs"])
            targets = list(task["targets"])
            want_zip = bool(task.get("_pack_zip"))

        started = time.monotonic()
        sent_acc = 0
        errors: List[str] = []
        zip_dir: Optional[Path] = None
        try:
            if want_zip and self._needs_folder_zip(specs):
                batches, zip_dir = self._build_zip_batches(specs, task_id, cancel_ev=cancel_ev)
            else:
                batches = [specs]
            batch_total_bytes = sum(int(s.get("size") or 0) for b in batches for s in b)
            total_all = max(1, batch_total_bytes * max(1, len(targets)))
            with self._lock:
                task["batchCount"] = len(batches)

            for target in targets:
                if cancel_ev and cancel_ev.is_set():
                    break
                ip = target.get("ip")
                port = int(target.get("port") or 45833)
                if not ip:
                    errors.append(f"{target['name']} 缺少局域网地址")
                    continue
                base_url = f"http://{ip}:{port}"
                target_short = short_device_id(target["deviceId"] or ip)
                try:
                    for b_idx, batch_specs in enumerate(batches, start=1):
                        if cancel_ev and cancel_ev.is_set():
                            break
                        sub_task_id = f"{task_id}-{target_short}" if len(batches) == 1 else f"{task_id}-{target_short}-b{b_idx}"
                        create_body = json.dumps({
                            "taskId": sub_task_id,
                            "text": task.get("text") or "",
                            "autoShare": False,
                            "fileCount": len(batch_specs),
                        }).encode("utf-8")
                        req = urllib.request.Request(
                            f"{base_url}/v2/tasks",
                            data=create_body,
                            method="POST",
                            headers={"Content-Type": "application/json; charset=utf-8"},
                        )
                        with urllib.request.urlopen(req, timeout=15) as resp:
                            if resp.status not in (200, 201, 202):
                                raise OSError(f"创建传送任务失败 HTTP {resp.status}")

                        for idx, spec in enumerate(batch_specs):
                            if cancel_ev and cancel_ev.is_set():
                                try:
                                    urllib.request.urlopen(
                                        urllib.request.Request(f"{base_url}/v2/tasks/{sub_task_id}/cancel", data=b"{}", method="POST"),
                                        timeout=3,
                                    )
                                except Exception:
                                    pass
                                break
                            fp = Path(spec["path"])
                            sha, size = self._sha256_file_stream(fp, cancel_ev=cancel_ev)
                            mime = mimetypes.guess_type(spec["relName"])[0] or "application/octet-stream"

                            def _on_chunk(n: int) -> None:
                                nonlocal sent_acc
                                sent_acc += n
                                elapsed = max(0.05, time.monotonic() - started)
                                with self._lock:
                                    task["sentBytes"] = sent_acc
                                    task["progressPct"] = min(99, int(sent_acc * 100 / total_all))
                                    task["speedBps"] = int(sent_acc / elapsed)

                            self._put_file_streaming(
                                ip,
                                port,
                                f"/v2/tasks/{sub_task_id}/files/{idx}",
                                fp,
                                spec["relName"],
                                mime,
                                sha,
                                size,
                                cancel_ev,
                                _on_chunk,
                            )

                        if cancel_ev and cancel_ev.is_set():
                            break

                        commit_req = urllib.request.Request(
                            f"{base_url}/v2/tasks/{sub_task_id}/commit",
                            data=b"{}",
                            method="POST",
                            headers={"Content-Type": "application/json"},
                        )
                        with urllib.request.urlopen(commit_req, timeout=600) as c_resp:
                            if c_resp.status not in (200, 201, 202):
                                raise OSError(f"确认落盘失败 HTTP {c_resp.status}")

                    if self.stats_recorder and not (cancel_ev and cancel_ev.is_set()):
                        try:
                            self.stats_recorder(
                                channel=task.get("channel", "lan").lower(),
                                bytes_count=task["totalBytes"],
                                objects=len(specs),
                                works=1,
                                success=True,
                                duration_ms=int((time.monotonic() - started) * 1000),
                                device_id=target.get("deviceId", ""),
                                device_name=target.get("name", ""),
                            )
                        except Exception:
                            pass
                except Exception as exc:
                    errors.append(f"{target['name']}: {exc}")
        except Exception as exc:
            errors.append(str(exc))
        finally:
            if zip_dir is not None and zip_dir.exists():
                shutil.rmtree(zip_dir, ignore_errors=True)

        with self._lock:
            if cancel_ev and cancel_ev.is_set():
                task["status"] = "cancelled"
                task["error"] = "用户取消传送"
            elif errors:
                task["status"] = "failed"
                task["error"] = "；".join(errors)
                self.event_log.record("transfer", f"传送失败：{task['fileName']}", status="失败", level="error", detail=task["error"], task_id=task_id)
            else:
                task["status"] = "completed"
                task["progressPct"] = 100
                task["sentBytes"] = task["totalBytes"] * max(1, len(targets))
                self.event_log.record(
                    "transfer",
                    f"{task['fileName']} · {len(specs)} 项传送完成",
                    status="成功",
                    task_id=task_id,
                )


def build_settings_backup(
    settings_data: Dict[str, Any],
    authorized_devices: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Build portable settings backup strictly excluding logs, transfer history, media & caches (P9.1)."""
    aliases = {}
    auth_export = {}
    for did, info in (authorized_devices or {}).items():
        if not isinstance(info, dict):
            continue
        if info.get("alias"):
            aliases[did] = str(info["alias"])
        perm = normalize_permission(info)
        auth_entry = {
            "device_name": str(info.get("device_name") or ""),
            "permission": perm,
            "approved_at": int(info.get("approved_at") or 0),
        }
        if info.get("approval_key"):
            auth_entry["approval_key"] = str(info["approval_key"])
        if info.get("signing_public_key"):
            auth_entry["signing_public_key"] = info["signing_public_key"]
        auth_export[did] = auth_entry

    core = {
        "schemaVersion": 1,
        "product": "工作相册",
        "appVersion": gallery_settings.VERSION,
        "exportedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "sourceHostId": gallery_settings.get_host_id(),
        "settings": {k: v for k, v in settings_data.items() if k in gallery_settings.DEFAULTS},
        "deviceAliases": aliases,
        "authorizations": auth_export,
    }
    digest = hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    core["sha256"] = digest
    return core


def preview_settings_backup(
    backup_obj: Any,
    current_settings: Dict[str, Any],
    current_devices: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Validate backup structure/checksum and compute diff preview without mutating anything."""
    if not isinstance(backup_obj, dict) or backup_obj.get("schemaVersion") != 1:
        raise ValueError("备份文件格式或版本号无效")
    if backup_obj.get("product") != "工作相册" or not isinstance(backup_obj.get("settings"), dict):
        raise ValueError("不是有效的工作相册设置备份")
    expected_sha = str(backup_obj.get("sha256") or "")
    check_copy = {k: v for k, v in backup_obj.items() if k != "sha256"}
    actual_sha = hashlib.sha256(
        json.dumps(check_copy, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if expected_sha and expected_sha != actual_sha:
        raise ValueError("备份文件校验失败，内容可能已损坏或被篡改")

    same_host = str(backup_obj.get("sourceHostId") or "") == gallery_settings.get_host_id()
    incoming = {**gallery_settings.DEFAULTS, **backup_obj["settings"]}
    gallery_settings.validate(incoming)

    missing_paths = []
    for key in ("root", "receive_dir"):
        val = str(incoming.get(key) or "").strip()
        if val and not Path(val).is_dir():
            missing_paths.append({"field": key, "path": val})

    diffs = []
    for k, v in incoming.items():
        if current_settings.get(k) != v:
            diffs.append({"key": k, "from": current_settings.get(k), "to": v})

    return {
        "ok": True,
        "sameHost": same_host,
        "sourceHostId": backup_obj.get("sourceHostId", ""),
        "exportedAt": backup_obj.get("exportedAt", ""),
        "missingPaths": missing_paths,
        "diffs": diffs,
        "aliasCount": len(backup_obj.get("deviceAliases") or {}),
        "authCount": len(backup_obj.get("authorizations") or {}),
        "remoteNotice": "" if same_host else "跨机导入不会继承远程连接开关或原主机设备授权，需重新确认路径和配对。",
    }


def apply_settings_backup(
    backup_obj: Any,
    current_settings: Dict[str, Any],
    load_devices_fn: Callable[[], Dict[str, Dict[str, Any]]],
    save_devices_fn: Callable[[Dict[str, Dict[str, Any]]], None],
    save_settings_fn: Callable[[Dict[str, Any]], None],
    path_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Atomically apply validated settings backup with full rollback on error."""
    preview = preview_settings_backup(backup_obj, current_settings, load_devices_fn())
    prev_settings = copy.deepcopy(current_settings)
    prev_devices = copy.deepcopy(load_devices_fn())

    new_settings = {**gallery_settings.DEFAULTS, **backup_obj["settings"]}
    overrides = path_overrides or {}
    for field in ("root", "receive_dir"):
        if field in overrides and overrides[field] is not None:
            new_settings[field] = str(overrides[field]).strip()
    if not preview["sameHost"]:
        # Cross-machine import must never silently turn on remote exposure.
        new_settings["remote_bridge"] = False
        for field in ("root", "receive_dir"):
            val = str(new_settings.get(field) or "").strip()
            if val and not Path(val).is_dir():
                if field == "receive_dir":
                    new_settings[field] = gallery_settings.default_receive_dir()
                else:
                    raise ValueError(f"新电脑缺少原目录 {val}，请重新选择成品库目录后再导入")

    gallery_settings.validate(new_settings)

    aliases = backup_obj.get("deviceAliases") or {}
    auths = backup_obj.get("authorizations") or {}
    new_devices = copy.deepcopy(prev_devices)
    if preview["sameHost"]:
        for did, info in auths.items():
            if not isinstance(info, dict):
                continue
            merged = dict(new_devices.get(did, {}))
            merged.update(info)
            if did in aliases:
                merged["alias"] = str(aliases[did])
            new_devices[did] = merged
        for did, alias in aliases.items():
            if did in new_devices:
                new_devices[did]["alias"] = str(alias)
    else:
        # Cross-host import: preserve device aliases only for display; never grant old auth tokens.
        for did, info in auths.items():
            if not isinstance(info, dict):
                continue
            entry = dict(new_devices.get(did, {}))
            entry.setdefault("device_name", str(info.get("device_name") or ""))
            entry["permission"] = "unconfirmed"
            entry["approved_at"] = 0
            if did in aliases:
                entry["alias"] = str(aliases[did])
            new_devices[did] = entry

    try:
        save_settings_fn(new_settings)
        save_devices_fn(new_devices)
    except Exception as exc:
        try:
            save_settings_fn(prev_settings)
        except Exception:
            pass
        try:
            save_devices_fn(prev_devices)
        except Exception:
            pass
        raise RuntimeError(f"导入失败并已回滚：{exc}") from exc

    return {"ok": True, "sameHost": preview["sameHost"], "appliedSettings": new_settings}
