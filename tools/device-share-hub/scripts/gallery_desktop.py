"""Windows desktop and script entry points for the same online gallery service."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

import psutil

from gallery_resources import install_engine
from gallery_settings import VERSION, APP_DIR, engine_path, load_settings, save_settings, settings_owner, validate


LOOPBACK_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def desktop_probe(port):
    try:
        with LOOPBACK_HTTP.open(f"http://127.0.0.1:{port}/gallery-desktop/status", timeout=1) as response:
            data = json.load(response)
            return data if data.get("desktopVersion") else None
    except (OSError, ValueError):
        return None


def service_state(port):
    reported = desktop_probe(port)
    if reported is not None:
        if reported.get("desktopVersion") == VERSION and reported.get("settingsOwner") == settings_owner():
            return reported, True
        return None, True
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return None, True
    except OSError:
        return None, False


def status(port):
    return service_state(port)[0]


def service_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--serve"]
    return [sys.executable, str(Path(__file__).resolve()), "--serve"]


def start_background():
    return subprocess.Popen(service_command(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def stop_background(port):
    current, occupied = service_state(port)
    if current is None:
        if occupied:
            raise RuntimeError(f"端口 {port} 已由其他服务使用，请到原程序停止。")
        return
    process = psutil.Process(current["pid"])
    args = process.cmdline()
    expected = service_command()
    if (Path(process.exe()).resolve() != Path(sys.executable).resolve()
            or args[1:] != expected[1:]):
        raise RuntimeError("当前服务由其他程序启动，请到原程序停止")
    process.terminate()
    process.wait(timeout=6)


def serve(config, preview=False):
    root = Path(config["root"])
    if not config["root"] or not root.is_dir():
        raise ValueError("请先选择可读取的相册目录")
    if config["processing"] and not engine_path().is_file():
        raise ValueError("图片加工资源尚未安装")
    APP_DIR.mkdir(parents=True, exist_ok=True)
    log_dir = APP_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    os.environ["DSH_GALLERY_LOG_DIR"] = str(log_dir)
    os.environ.setdefault("DSH_LEGACY_RUNTIME_DIR", str(log_dir))
    if config["profile"] == "folders":
        os.environ["DSH_GALLERY_AUTH_FILE"] = str(APP_DIR / "authorized-devices.json")
    os.environ["DSH_MANAGED_GALLERY"] = "1"
    os.environ["DSH_GALLERY_LIVE_CONFIG"] = str(APP_DIR / "live-settings.json")
    os.environ["DSH_GALLERY_ENGINE"] = str(engine_path()) if config["processing"] else ""
    if preview:
        os.environ["DSH_GALLERY_PREVIEW"] = "1"
    import online_gallery_service

    online_gallery_service.run_service(config["port"], str(root), managed=config, local_preview=preview)


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    app = tk.Tk()
    app.title(f"工作相册 {VERSION}")
    app.geometry("620x510")
    _apply_window_icon(app)
    app.minsize(550, 500)
    app.configure(bg="#e8eef2")
    app.option_add("*Font", ("Microsoft YaHei UI", 10))
    style = ttk.Style(app)
    style.theme_use("clam")
    style.configure("TFrame", background="#e8eef2")
    style.configure("TLabel", background="#e8eef2", foreground="#25333e")
    style.configure("Title.TLabel", font=("Microsoft YaHei UI", 21, "bold"))
    style.configure("Primary.TButton", background="#275f8d", foreground="white", padding=8)
    style.map("Primary.TButton", background=[("active", "#3474a6")])

    try:
        config = load_settings()
    except (OSError, ValueError, TypeError) as error:
        messagebox.showerror("在线相册", f"无法读取设置。\n{error}\n设置文件位于 {APP_DIR}", parent=app)
        app.destroy()
        return

    body = ttk.Frame(app, padding=24)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="工作相册", style="Title.TLabel").pack(anchor="w")
    hint = tk.StringVar(value="正在读取服务状态…")
    ttk.Label(body, textvariable=hint).pack(anchor="w", pady=(4, 16))

    path = tk.StringVar(value=config["root"])
    ttk.Label(body, text="相册目录").pack(anchor="w")
    row = ttk.Frame(body)
    row.pack(fill="x", pady=(4, 14))
    ttk.Entry(row, textvariable=path).pack(side="left", fill="x", expand=True)
    def choose():
        selected = filedialog.askdirectory(parent=app, initialdir=path.get() or str(Path.home()))
        if selected:
            path.set(str(Path(selected)))
    ttk.Button(row, text="选择文件夹", command=choose).pack(side="left", padx=(8, 0))

    def open_folder():
        selected = Path(path.get())
        if not path.get() or not selected.is_dir():
            messagebox.showinfo("在线相册", "请先选择相册目录。", parent=app)
            return
        os.startfile(selected)
    ttk.Button(row, text="打开目录", command=open_folder).pack(side="left", padx=(8, 0))

    access = tk.StringVar(value=config["access"])
    ttk.Label(body, text="手机访问").pack(anchor="w")
    ttk.Radiobutton(body, text="同一局域网直接浏览（只读）", variable=access, value="direct").pack(anchor="w")
    ttk.Radiobutton(body, text="在电脑批准后浏览", variable=access, value="approval").pack(anchor="w")
    ttk.Label(body, text="直接浏览允许同一局域网内的设备读取所选目录。", foreground="#485b69").pack(anchor="w", pady=(2, 14))

    processing = tk.BooleanVar(value=config["processing"])
    auto_live = tk.BooleanVar(value=config["auto_live"])
    ttk.Label(body, text="可选功能").pack(anchor="w")
    resources = ttk.Frame(body)
    resources.pack(fill="x")
    process_check = ttk.Checkbutton(resources, text="启用本机图片加工", variable=processing)
    process_check.pack(side="left")
    resource_button = ttk.Button(resources, text="下载资源包")
    resource_button.pack(side="left", padx=(8, 0))
    live_check = ttk.Checkbutton(body, text="分享静图时自动生成 LIVE", variable=auto_live)
    live_check.pack(anchor="w", pady=(3, 12))

    cancel = threading.Event()
    downloading = False
    def resource_state():
        installed = engine_path().is_file()
        process_check.configure(state="normal" if installed else "disabled")
        live_check.configure(state="normal" if installed and processing.get() else "disabled")
        if not processing.get():
            auto_live.set(False)
        resource_button.configure(text="取消下载" if downloading else ("资源包已安装" if installed else "下载资源包"),
                                  state="normal" if downloading or not installed else "disabled")
    processing.trace_add("write", lambda *_: resource_state())
    resource_state()

    foot = ttk.Frame(body)
    foot.pack(fill="x", pady=(4, 0))
    busy = False
    def manage(start):
        nonlocal busy, config
        if busy:
            return
        previous = config.copy()
        if start:
            try:
                current, occupied = service_state(config["port"])
                if occupied and current is None:
                    raise ValueError(f"端口 {config['port']} 已由其他服务使用，请先在原程序中停止。")
                root = Path(path.get()).expanduser()
                if not path.get().strip() or not root.is_absolute() or not root.is_dir():
                    raise ValueError("请选择本机上可读取的相册文件夹")
                selected = str(root.resolve(strict=True))
                with os.scandir(selected) as entries:
                    next(entries, None)
                updated = {**config, "root": selected, "access": access.get(),
                           "processing": processing.get(), "auto_live": auto_live.get()}
                if not config["root"] or Path(config["root"]).resolve() != Path(selected):
                    updated.update(profile="folders", remote_bridge=False, legacy_writes=False)
                save_settings(updated)
                config = updated
            except (OSError, ValueError) as error:
                messagebox.showerror("相册设置", str(error), parent=app)
                return
        busy = True
        hint.set("正在启动相册…" if start else "正在停止相册…")

        def action():
            problem = ""
            try:
                stop_background(config["port"])
                if start:
                    launch_and_wait(config)
            except (OSError, RuntimeError, psutil.Error) as error:
                problem = str(error)
                if start and previous["root"]:
                    try:
                        save_settings(previous)
                        launch_and_wait(previous)
                        problem += "\n已恢复上一份相册设置。"
                    except (OSError, ValueError, RuntimeError) as rollback:
                        problem += f"\n恢复失败：{rollback}"
            finally:
                def done():
                    nonlocal busy, config
                    busy = False
                    config = load_settings()
                    if problem:
                        messagebox.showerror("在线相册", problem, parent=app)
                app.after(0, done)
        threading.Thread(target=action, daemon=True).start()

    def launch_and_wait(settings):
        process = start_background()
        deadline = time.monotonic() + 22
        while time.monotonic() < deadline:
            current = status(settings["port"])
            if current and current["pid"] == process.pid and Path(current["root"]) == Path(settings["root"]):
                return
            if process.poll() is not None:
                break
            time.sleep(.25)
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=6)
        raise RuntimeError("相册未启动。请检查目录、端口占用，或打开诊断日志。")

    def download():
        nonlocal downloading
        if downloading:
            cancel.set()
            return
        consent = messagebox.askokcancel(
            "下载图片加工资源",
            "将从 PyPI 下载约 31.2 MB 的 FFmpeg 资源包，需要至少 150 MB 可用空间。\n"
            "用于本机生成实况照片，处理时照片留在电脑。安装完成后可直接打开工坊。",
            parent=app)
        if not consent:
            return
        downloading = True
        cancel.clear()
        resource_state()

        def progress(received, total):
            message = f"正在下载图片加工资源 {received / total:.0%}" if total else f"已下载 {received // 1024**2} MB"
            app.after(0, lambda: hint.set(message))

        def worker():
            def done(installed, error):
                nonlocal downloading
                downloading = False
                resource_state()
                if error:
                    messagebox.showerror("资源包下载失败", error, parent=app)
                elif installed:
                    processing.set(True)
                    manage(True)
            try:
                installed = install_engine(progress, cancel)
                app.after(0, done, installed, "")
            except (OSError, ValueError, RuntimeError) as error:
                app.after(0, done, False, str(error))
        threading.Thread(target=worker, daemon=True).start()

    def local_page(route):
        if not status(config["port"]):
            messagebox.showinfo("在线相册", "请先启动相册服务。", parent=app)
            return
        webbrowser.open(f"http://127.0.0.1:{config['port']}{route}")

    resource_button.configure(command=download)
    ttk.Button(foot, text="保存并启动", style="Primary.TButton", command=lambda: manage(True)).pack(side="left")
    ttk.Button(foot, text="停止", command=lambda: manage(False)).pack(side="left", padx=6)
    ttk.Button(foot, text="设备批准", command=lambda: local_page("/device-permissions")).pack(side="left")
    ttk.Button(foot, text="打开工坊", command=lambda: local_page("/live-studio")).pack(side="left", padx=6)
    def diagnostics():
        folder = APP_DIR / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)
    ttk.Button(foot, text="日志", command=diagnostics).pack(side="right")

    def poll():
        if not busy and not downloading:
            current, occupied = service_state(config["port"])
            if current:
                hint.set(f"正在运行 · {current['total']} 组 · {current['ip']}:{config['port']}")
            elif occupied:
                hint.set(f"端口 {config['port']} 已由其他服务使用")
            else:
                hint.set("已停止。保存设置后启动相册。")
        app.after(2500, poll)
    app.after(100, poll)
    app.mainloop()
    cancel.set()


def app_icon_path():
    base = Path(__file__).resolve().parent.parent
    for cand in (base / "assets" / "app.ico", base / "windows-native" / "assets" / "app.ico"):
        if cand.is_file():
            return str(cand)
    return ""


def _resolve_pythonw_path():
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        pyw = exe.with_name("pythonw.exe")
        if pyw.is_file():
            return str(pyw)
    return str(exe)


def _quote_win_arg(value):
    s = str(value)
    return '"' + s.replace('"', '\\"') + '"'


def build_windows_context_menu_entries(devices, *, python_exe=None, script_path=None, icon_path=None):
    py_cmd = str(python_exe or _resolve_pythonw_path())
    scr_cmd = str(script_path or Path(__file__).resolve())
    ico = str(icon_path if icon_path is not None else app_icon_path())
    approved_online = [
        d for d in (devices or [])
        if d.get("online") and str(d.get("permission") or "banned").strip().lower() != "banned"
    ]
    approved_online.sort(key=lambda d: (str(d.get("displayName") or ""), str(d.get("deviceId") or "")))
    entries = []
    for idx, d in enumerate(approved_online[:12], start=1):
        did = str(d.get("deviceId") or "").strip()
        if not did:
            continue
        name = str(d.get("displayName") or did).strip()
        ip = str(d.get("ip") or "").strip()
        label = f"● {name} ({ip})" if ip else f"● {name}"
        entries.append({
            "key": f"{idx:02d}_dev_{re.sub(r'[^A-Za-z0-9_-]+', '', did)[:20] or idx}",
            "muiverb": label[:96],
            "icon": f"{ico},0" if ico else "",
            "command": f"{_quote_win_arg(py_cmd)} {_quote_win_arg(scr_cmd)} --send-to-device {_quote_win_arg(did)} \"%1\"",
            "command_flags": 0,
            "multiselect_model": "Player",
        })
    if not entries:
        entries.append({
            "key": "01_empty",
            "muiverb": "暂未发现在线手机（点此刷新选择）",
            "icon": f"{ico},0" if ico else "",
            "command": f"{_quote_win_arg(py_cmd)} {_quote_win_arg(scr_cmd)} --send-to \"%1\"",
            "command_flags": 0,
            "multiselect_model": "Player",
        })
    entries.append({
        "key": "99_picker",
        "muiverb": "选择多台设备 / 刷新在线手机…",
        "icon": f"{ico},0" if ico else "",
        "command": f"{_quote_win_arg(py_cmd)} {_quote_win_arg(scr_cmd)} --send-to \"%1\"",
        "command_flags": 0x20,
        "multiselect_model": "Player",
    })
    return entries


_CTX_MENU_LOCK = threading.Lock()
_CTX_MENU_FINGERPRINT = ""


def _delete_reg_tree(winreg_mod, root, subkey):
    try:
        with winreg_mod.OpenKey(root, subkey, 0, winreg_mod.KEY_READ | winreg_mod.KEY_WRITE) as key:
            while True:
                try:
                    child = winreg_mod.EnumKey(key, 0)
                except OSError:
                    break
                _delete_reg_tree(winreg_mod, root, f"{subkey}\\{child}")
        winreg_mod.DeleteKey(root, subkey)
    except FileNotFoundError:
        return
    except OSError:
        return


def sync_windows_context_menu(devices, *, force=False):
    global _CTX_MENU_FINGERPRINT
    if sys.platform != "win32":
        return False
    import winreg

    ico = app_icon_path()
    entries = build_windows_context_menu_entries(devices, icon_path=ico)
    payload = json.dumps({"ico": ico, "entries": entries}, ensure_ascii=False, sort_keys=True)
    with _CTX_MENU_LOCK:
        if not force and payload == _CTX_MENU_FINGERPRINT:
            return False
        for target_root in (r"Software\Classes\*\shell\WorkAlbumSendTo", r"Software\Classes\Directory\shell\WorkAlbumSendTo"):
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, target_root, 0, winreg.KEY_WRITE) as parent:
                winreg.SetValueEx(parent, "MUIVerb", 0, winreg.REG_SZ, "发送到工作相册")
                winreg.SetValueEx(parent, "SubCommands", 0, winreg.REG_SZ, "")
                winreg.SetValueEx(parent, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
                if ico:
                    winreg.SetValueEx(parent, "Icon", 0, winreg.REG_SZ, f"{ico},0")
            shell_path = f"{target_root}\\shell"
            _delete_reg_tree(winreg, winreg.HKEY_CURRENT_USER, shell_path)
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, shell_path, 0, winreg.KEY_WRITE):
                pass
            for item in entries:
                item_path = f"{shell_path}\\{item['key']}"
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, item_path, 0, winreg.KEY_WRITE) as ikey:
                    winreg.SetValueEx(ikey, "MUIVerb", 0, winreg.REG_SZ, item["muiverb"])
                    winreg.SetValueEx(ikey, "MultiSelectModel", 0, winreg.REG_SZ, item["multiselect_model"])
                    if item["icon"]:
                        winreg.SetValueEx(ikey, "Icon", 0, winreg.REG_SZ, item["icon"])
                    if item["command_flags"]:
                        winreg.SetValueEx(ikey, "CommandFlags", 0, winreg.REG_DWORD, int(item["command_flags"]))
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, f"{item_path}\\command", 0, winreg.KEY_WRITE) as ckey:
                    winreg.SetValueEx(ckey, "", 0, winreg.REG_SZ, item["command"])
        _CTX_MENU_FINGERPRINT = payload
    return True


def _log_sendto_error(context, exc):
    try:
        import traceback
        log_dir = Path(os.environ.get("LOCALAPPDATA", str(APP_DIR))) / "DeviceShareHub"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "send_to_error.log"
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(log_file, "a", encoding="utf-8") as fp:
            fp.write(f"[{stamp}] {context}: {exc}\n{traceback.format_exc()}\n")
    except Exception:
        pass


def ensure_service_running(port):
    current, occupied = service_state(port)
    if current is None and not occupied:
        config = load_settings()
        if config.get("root") and Path(config["root"]).is_dir():
            proc = start_background()
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                cur, _ = service_state(port)
                if cur:
                    current = cur
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.25)
    return current


def coalesce_send_to_paths(device_id, resolved_paths, *, queue_dir=None, wait_sec=0.45):
    qdir = Path(queue_dir) if queue_dir else (Path(os.environ.get("LOCALAPPDATA", str(APP_DIR))) / "DeviceShareHub" / "sendto_queue")
    qdir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(device_id or "picker"))
    stamp = int(time.time() * 1000)
    batch_file = qdir / f"{safe_id}.{stamp}.{os.getpid()}.{threading.get_ident()}.json"
    batch_file.write_text(json.dumps([str(p) for p in resolved_paths], ensure_ascii=False), encoding="utf-8")

    lock_file = qdir / f"{safe_id}.leader.lock"
    is_leader = False
    try:
        fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, f"{os.getpid()}".encode("utf-8"))
        finally:
            os.close(fd)
        is_leader = True
    except FileExistsError:
        try:
            if (time.time() - lock_file.stat().st_mtime) > 10:
                lock_file.unlink(missing_ok=True)
                fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                is_leader = True
        except OSError:
            pass

    if not is_leader:
        return None

    try:
        time.sleep(max(0.05, float(wait_sec)))
        merged = []
        seen = set()
        for f in sorted(qdir.glob(f"{safe_id}.*.json")):
            try:
                items = json.loads(f.read_text(encoding="utf-8"))
                for item in items:
                    if item not in seen:
                        seen.add(item)
                        merged.append(item)
            except Exception:
                pass
            finally:
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
        return merged or list(resolved_paths)
    finally:
        try:
            lock_file.unlink(missing_ok=True)
        except OSError:
            pass


def fetch_online_send_targets(port, refresh=True):
    suffix = "?refresh=1" if refresh else ""
    with LOOPBACK_HTTP.open(f"http://127.0.0.1:{port}/api/admin/devices{suffix}", timeout=8) as response:
        payload = json.load(response)
    devices = payload.get("devices") or []
    return [d for d in devices if d.get("online")]


def fetch_all_devices(port, refresh=False):
    suffix = "?refresh=1" if refresh else ""
    with LOOPBACK_HTTP.open(f"http://127.0.0.1:{port}/api/admin/devices{suffix}", timeout=8) as response:
        payload = json.load(response)
    return payload.get("devices") or []


def fetch_transfer_task(port, task_id):
    with LOOPBACK_HTTP.open(f"http://127.0.0.1:{port}/api/admin/transfers", timeout=6) as response:
        payload = json.load(response)
    for t in payload.get("tasks") or []:
        if str(t.get("taskId") or "") == str(task_id):
            return t
    return None


def fetch_admin_csrf(port):
    for route in ("/admin", "/device-permissions"):
        try:
            with LOOPBACK_HTTP.open(f"http://127.0.0.1:{port}{route}", timeout=6) as response:
                html = response.read().decode("utf-8", errors="ignore")
        except Exception:
            continue
        m = re.search(r'CSRF_TOKEN\s*=\s*"([^"]+)"', html) or re.search(r'name="csrf"\s+value="([^"]+)"', html)
        if m:
            return m.group(1)
    raise RuntimeError("未能获取本机管理会话令牌")


def dispatch_send_to_transfer(port, target_ids, paths):
    csrf_token = fetch_admin_csrf(port)
    body = json.dumps({
        "targetIds": list(target_ids),
        "paths": [str(p) for p in paths],
        "channel": "LAN",
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/admin/transfers/send",
        data=body,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "X-CSRF-Token": csrf_token,
        },
        method="POST",
    )
    with LOOPBACK_HTTP.open(req, timeout=12) as response:
        return json.load(response)


def _apply_window_icon(win):
    ico = app_icon_path()
    if ico:
        try:
            win.iconbitmap(ico)
        except Exception:
            pass


def _bring_window_front(win):
    try:
        win.deiconify()
        win.lift()
        win.attributes("-topmost", True)
        win.focus_force()
        win.after(300, lambda: win.attributes("-topmost", False))
    except Exception:
        pass


def _format_paths_summary(resolved_paths):
    first = Path(resolved_paths[0])
    tag = "文件夹" if first.is_dir() else "文件"
    if len(resolved_paths) == 1:
        return f"{tag}：{first.name}"
    return f"{first.name} 等 {len(resolved_paths)} 项"


def send_to_device(device_id, raw_paths):
    import tkinter as tk
    from tkinter import messagebox, ttk

    resolved_paths = [str(Path(p).expanduser().resolve()) for p in (raw_paths or []) if p and Path(p).expanduser().exists()]
    if not resolved_paths:
        return 1

    merged_paths = coalesce_send_to_paths(device_id, resolved_paths)
    if merged_paths is None:
        return 0
    resolved_paths = merged_paths

    config = load_settings()
    port = int(config["port"])
    ensure_service_running(port)

    app = tk.Tk()
    _apply_window_icon(app)
    app.overrideredirect(True)
    app.configure(bg="#d6e2ef")
    app.option_add("*Font", ("Microsoft YaHei UI", 10))
    width, height = 390, 146
    sw = app.winfo_screenwidth()
    sh = app.winfo_screenheight()
    app.geometry(f"{width}x{height}+{max(12, sw - width - 24)}+{max(12, sh - height - 64)}")
    app.attributes("-topmost", True)

    card = tk.Frame(app, bg="#ffffff", padx=16, pady=13)
    card.pack(fill="both", expand=True, padx=1, pady=1)

    head = tk.Frame(card, bg="#ffffff")
    head.pack(fill="x")
    title_var = tk.StringVar(value="正在连接到工作相册…")
    title_lbl = tk.Label(head, textvariable=title_var, bg="#ffffff", fg="#1f2d3d", font=("Microsoft YaHei UI", 10, "bold"), anchor="w")
    title_lbl.pack(side="left", fill="x", expand=True)
    close_btn = tk.Label(head, text="✕", bg="#ffffff", fg="#7c8b99", cursor="hand2", padx=4)
    close_btn.pack(side="right")
    close_btn.bind("<Button-1>", lambda _e: app.destroy())

    summary_lbl = tk.Label(card, text=_format_paths_summary(resolved_paths), bg="#ffffff", fg="#546575", font=("Microsoft YaHei UI", 9), anchor="w")
    summary_lbl.pack(fill="x", pady=(4, 6))

    bar = ttk.Progressbar(card, mode="indeterminate", length=340)
    bar.pack(fill="x", pady=(0, 6))
    bar.start(14)

    sub_var = tk.StringVar(value="正在准备发送队列…")
    sub_lbl = tk.Label(card, textvariable=sub_var, bg="#ffffff", fg="#3b6e9c", font=("Microsoft YaHei UI", 9), anchor="w")
    sub_lbl.pack(fill="x")

    action_row = tk.Frame(card, bg="#ffffff")
    device_name = device_id
    state = {"task_id": "", "done": False}

    def show_error(msg):
        bar.stop()
        bar.configure(mode="determinate", value=0)
        title_lbl.configure(fg="#c0392b")
        title_var.set(f"发送未成功 · {device_name}")
        sub_lbl.configure(fg="#c0392b")
        sub_var.set(str(msg)[:72])
        for w in action_row.winfo_children():
            w.destroy()
        action_row.pack(fill="x", pady=(4, 0))
        ttk.Button(action_row, text="改选其他设备", command=lambda: (app.destroy(), send_to_picker(resolved_paths))).pack(side="left")
        ttk.Button(action_row, text="重试", command=start_dispatch).pack(side="left", padx=6)
        ttk.Button(action_row, text="关闭", command=app.destroy).pack(side="right")
        app.geometry(f"{width}x{height + 28}+{max(12, sw - width - 24)}+{max(12, sh - height - 92)}")

    def poll_task():
        if state["done"] or not state["task_id"]:
            return
        try:
            task = fetch_transfer_task(port, state["task_id"])
            if task:
                st = str(task.get("status") or "")
                pct = int(task.get("progress") or 0)
                if st in ("completed", "done"):
                    state["done"] = True
                    bar.stop()
                    bar.configure(mode="determinate", value=100)
                    title_lbl.configure(fg="#18794e")
                    title_var.set(f"✓ 已发送到 {device_name}")
                    sub_lbl.configure(fg="#18794e")
                    sub_var.set("手机已接收完成（点击右上角可立即关闭）")
                    app.after(2400, app.destroy)
                    return
                if st in ("failed", "error", "cancelled"):
                    show_error(task.get("error") or f"传输状态：{st}")
                    return
                if pct > 0:
                    bar.stop()
                    bar.configure(mode="determinate", value=min(99, pct))
                sub_var.set(f"传输中 {pct}% …")
        except Exception:
            pass
        app.after(450, poll_task)

    def start_dispatch():
        nonlocal device_name
        action_row.pack_forget()
        title_lbl.configure(fg="#1f2d3d")
        sub_lbl.configure(fg="#3b6e9c")
        bar.configure(mode="indeterminate")
        bar.start(14)

        def worker():
            try:
                devices = fetch_all_devices(port, refresh=False)
                match = next((d for d in devices if str(d.get("deviceId") or "") == str(device_id)), None)
                if match:
                    device_name = str(match.get("displayName") or device_id)
                app.after(0, lambda: title_var.set(f"正在发送到 {device_name}"))
                res = dispatch_send_to_transfer(port, [device_id], resolved_paths)
                if not res.get("ok"):
                    raise RuntimeError(res.get("error") or "发送排队失败")
                task = res.get("task") or {}
                state["task_id"] = str(task.get("taskId") or "")
                app.after(0, lambda: sub_var.set("已提交到发送通道，正在传输…"))
                app.after(250, poll_task)
            except Exception as exc:
                _log_sendto_error(f"send_to_device({device_id})", exc)
                app.after(0, lambda err=str(exc): show_error(err))

        threading.Thread(target=worker, daemon=True).start()

    app.after(40, start_dispatch)
    app.mainloop()
    return 0


def send_to_picker(raw_paths):
    import tkinter as tk
    from tkinter import messagebox, ttk

    resolved_paths = [str(Path(p).expanduser().resolve()) for p in (raw_paths or []) if p and Path(p).expanduser().exists()]
    if not resolved_paths:
        root_tmp = tk.Tk()
        _apply_window_icon(root_tmp)
        root_tmp.withdraw()
        messagebox.showwarning("发送到工作相册", "未找到可发送的有效文件或文件夹。", parent=root_tmp)
        root_tmp.destroy()
        return 1

    merged_paths = coalesce_send_to_paths("__picker__", resolved_paths)
    if merged_paths is None:
        return 0
    resolved_paths = merged_paths

    config = load_settings()
    port = int(config["port"])
    ensure_service_running(port)

    app = tk.Tk()
    _apply_window_icon(app)
    app.title("发送到工作相册 · 选择接收设备")
    width, height = 520, 420
    sx = max(40, (app.winfo_screenwidth() - width) // 2)
    sy = max(40, (app.winfo_screenheight() - height) // 2)
    app.geometry(f"{width}x{height}+{sx}+{sy}")
    app.minsize(460, 340)
    app.configure(bg="#eef3f8")
    app.option_add("*Font", ("Microsoft YaHei UI", 10))
    style = ttk.Style(app)
    style.theme_use("clam")
    style.configure("TFrame", background="#eef3f8")
    style.configure("TLabel", background="#eef3f8", foreground="#22303c")

    frame = ttk.Frame(app, padding=16)
    frame.pack(fill="both", expand=True)

    tk.Label(frame, text="发送到工作相册", bg="#eef3f8", fg="#1a2634", font=("Microsoft YaHei UI", 14, "bold"), anchor="w").pack(anchor="w")
    tk.Label(frame, text=_format_paths_summary(resolved_paths), bg="#eef3f8", fg="#4a5d70", font=("Microsoft YaHei UI", 10), anchor="w").pack(anchor="w", pady=(2, 8))

    status_var = tk.StringVar(value="正在探测同一局域网在线设备…")
    status_lbl = tk.Label(frame, textvariable=status_var, bg="#eef3f8", fg="#2b5d8f", font=("Microsoft YaHei UI", 9), anchor="w")
    status_lbl.pack(anchor="w", pady=(0, 8))

    list_frame = tk.Frame(frame, bg="#ffffff", highlightbackground="#d5dfea", highlightthickness=1)
    list_frame.pack(fill="both", expand=True)
    canvas = tk.Canvas(list_frame, bg="#ffffff", highlightthickness=0)
    scroll = ttk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
    dev_box = tk.Frame(canvas, bg="#ffffff")
    dev_box.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    win_id = canvas.create_window((0, 0), window=dev_box, anchor="nw")
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))
    canvas.configure(yscrollcommand=scroll.set)
    canvas.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    selected_vars = {}
    device_names = {}
    progress_bar = ttk.Progressbar(frame, mode="determinate", value=0)
    sending_state = {"active": False, "task_id": "", "target_label": ""}

    def reload_devices(refresh=True):
        if sending_state["active"]:
            return
        for child in dev_box.winfo_children():
            child.destroy()
        selected_vars.clear()
        device_names.clear()
        status_var.set("正在探测同一局域网在线设备…")

        def worker():
            try:
                devices = fetch_online_send_targets(port, refresh=refresh)
                if sys.platform == "win32":
                    try:
                        sync_windows_context_menu(fetch_all_devices(port, refresh=False))
                    except Exception:
                        pass
                app.after(0, lambda devs=devices: render_devices(devs))
            except Exception as exc:
                _log_sendto_error("picker.reload_devices", exc)
                app.after(0, lambda e=str(exc): status_var.set(f"连接本机工作相册服务失败：{e}"))

        threading.Thread(target=worker, daemon=True).start()

    def render_devices(devices):
        for child in dev_box.winfo_children():
            child.destroy()
        selected_vars.clear()
        device_names.clear()
        if not devices:
            status_var.set("暂未发现同一局域网在线设备，请确认手机已打开工作相册并处于同一 Wi-Fi。")
            tk.Label(dev_box, text="暂无在线设备\n请打开手机端「工作相册」保持亮屏后点左下角刷新", bg="#ffffff", fg="#708090", pady=36, justify="center").pack(fill="both", expand=True)
            return
        approved = [d for d in devices if str(d.get("permission") or "banned").lower() != "banned"]
        status_var.set(f"发现 {len(devices)} 台在线设备（双击设备卡片可直接发送）：")
        for d in devices:
            did = str(d.get("deviceId") or "")
            perm = str(d.get("permission") or "banned").lower()
            name = str(d.get("displayName") or did)
            ip = str(d.get("ip") or "")
            port_num = d.get("port", 45833)
            device_names[did] = name
            default_on = (perm != "banned" and len(approved) == 1)
            var = tk.BooleanVar(value=default_on)

            row_card = tk.Frame(dev_box, bg="#f8fafd", highlightbackground="#e1e8f0", highlightthickness=1, padx=10, pady=8, cursor=("arrow" if perm == "banned" else "hand2"))
            row_card.pack(fill="x", padx=8, pady=5)
            cb = ttk.Checkbutton(row_card, variable=var, state=("disabled" if perm == "banned" else "normal"))
            cb.pack(side="left")
            dot_color = "#16a34a" if perm != "banned" else "#d97706"
            tk.Label(row_card, text="●", bg="#f8fafd", fg=dot_color, font=("Microsoft YaHei UI", 10)).pack(side="left", padx=(4, 6))
            suffix = f"{ip}:{port_num}" + ("  [未批准]" if perm == "banned" else "")
            lbl = tk.Label(row_card, text=f"{name}   ({suffix})", bg="#f8fafd", fg=("#8b98a6" if perm == "banned" else "#1a2634"), anchor="w")
            lbl.pack(side="left", fill="x", expand=True)

            if perm != "banned":
                selected_vars[did] = var
                def toggle(_e, v=var):
                    if not sending_state["active"]:
                        v.set(not v.get())
                def send_one(_e, target_id=did):
                    if sending_state["active"]:
                        return
                    for k, v in selected_vars.items():
                        v.set(k == target_id)
                    submit()
                row_card.bind("<Button-1>", toggle)
                lbl.bind("<Button-1>", toggle)
                row_card.bind("<Double-Button-1>", send_one)
                lbl.bind("<Double-Button-1>", send_one)

    def poll_picker_task():
        if not sending_state["task_id"]:
            return
        try:
            task = fetch_transfer_task(port, sending_state["task_id"])
            if task:
                st = str(task.get("status") or "")
                pct = int(task.get("progress") or 0)
                if st in ("completed", "done"):
                    progress_bar.stop()
                    progress_bar.configure(mode="determinate", value=100)
                    status_lbl.configure(fg="#18794e")
                    status_var.set(f"✓ 已完成发送到 {sending_state['target_label']}，即将关闭…")
                    app.after(1800, app.destroy)
                    return
                if st in ("failed", "error", "cancelled"):
                    sending_state["active"] = False
                    progress_bar.stop()
                    send_btn.configure(state="normal")
                    status_lbl.configure(fg="#c0392b")
                    status_var.set(f"发送失败：{task.get('error') or st}")
                    return
                if pct > 0:
                    progress_bar.stop()
                    progress_bar.configure(mode="determinate", value=min(99, pct))
                status_var.set(f"正在发送到 {sending_state['target_label']} ({pct}%) …")
        except Exception:
            pass
        app.after(450, poll_picker_task)

    def submit(_event=None):
        if sending_state["active"]:
            return
        picked = [did for did, var in selected_vars.items() if var.get()]
        if not picked:
            messagebox.showinfo("发送到工作相册", "请至少勾选一台已批准的在线设备。", parent=app)
            return
        sending_state["active"] = True
        sending_state["target_label"] = "、".join(device_names.get(d, d) for d in picked)
        send_btn.configure(state="disabled")
        status_lbl.configure(fg="#2b5d8f")
        status_var.set(f"正在发送到 {sending_state['target_label']}…")
        progress_bar.pack(fill="x", pady=(8, 0))
        progress_bar.configure(mode="indeterminate")
        progress_bar.start(14)

        def worker():
            try:
                res = dispatch_send_to_transfer(port, picked, resolved_paths)
                if not res.get("ok"):
                    raise RuntimeError(res.get("error") or "发送排队失败")
                task = res.get("task") or {}
                sending_state["task_id"] = str(task.get("taskId") or "")
                app.after(200, poll_picker_task)
            except Exception as exc:
                _log_sendto_error("picker.submit", exc)
                def on_err(err=str(exc)):
                    sending_state["active"] = False
                    progress_bar.stop()
                    send_btn.configure(state="normal")
                    status_lbl.configure(fg="#c0392b")
                    status_var.set(f"发送失败：{err}")
                    messagebox.showerror("发送失败", err, parent=app)
                app.after(0, on_err)

        threading.Thread(target=worker, daemon=True).start()

    btn_row = ttk.Frame(frame)
    btn_row.pack(fill="x", pady=(10, 0))
    ttk.Button(btn_row, text="刷新在线设备", command=lambda: reload_devices(True)).pack(side="left")
    ttk.Button(btn_row, text="关闭", command=app.destroy).pack(side="right")
    send_btn = ttk.Button(btn_row, text="发送到选中设备", command=submit)
    send_btn.pack(side="right", padx=6)

    app.bind("<Return>", submit)
    app.bind("<Escape>", lambda _e: app.destroy())
    app.after(30, lambda: (_bring_window_front(app), reload_devices(True)))
    app.mainloop()
    return 0


def _show_sendto_fatal(title, exc):
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        _apply_window_icon(root)
        root.withdraw()
        messagebox.showerror(title, f"发送过程遇到问题：{exc}\n\n详细信息已记录到本机日志。", parent=root)
        root.destroy()
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="电脑在线相册")
    parser.add_argument("--stop", action="store_true", help="停止当前本机相册服务")
    parser.add_argument("--serve", action="store_true", help="从本机设置启动后台服务")
    parser.add_argument("--send-to", nargs="+", metavar="PATH", help="发送到工作相册在线设备")
    parser.add_argument("--send-to-device", nargs="+", metavar="ARG", help="直接发送到指定设备 (DEVICE_ID PATH...)")
    parser.add_argument("--sync-context-menu", action="store_true", help="同步 Windows 右键级联菜单")
    parser.add_argument("--root", help="指定相册目录，保存到本机设置")
    parser.add_argument("--access", choices=("direct", "approval"))
    parser.add_argument("--port", type=int, help="指定服务监听端口")
    parser.add_argument("--local-preview", type=int, metavar="PORT", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stop:
        stop_background(load_settings()["port"])
    elif args.sync_context_menu:
        config = load_settings()
        ensure_service_running(config["port"])
        devices = fetch_all_devices(config["port"], refresh=True)
        sync_windows_context_menu(devices, force=True)
    elif args.send_to_device:
        if len(args.send_to_device) < 2:
            parser.error("--send-to-device 需要提供 <deviceId> 与至少一个文件或文件夹路径")
        device_id, raw_paths = args.send_to_device[0], args.send_to_device[1:]
        try:
            sys.exit(send_to_device(device_id, raw_paths))
        except Exception as exc:
            _log_sendto_error(f"main(--send-to-device {device_id})", exc)
            _show_sendto_fatal("发送到工作相册", exc)
            sys.exit(1)
    elif args.send_to:
        try:
            sys.exit(send_to_picker(args.send_to))
        except Exception as exc:
            _log_sendto_error("main(--send-to)", exc)
            _show_sendto_fatal("发送到工作相册", exc)
            sys.exit(1)
    elif args.serve or args.local_preview:
        config = load_settings()
        if args.root:
            config.update(root=str(Path(args.root).expanduser().resolve()), profile="folders",
                          legacy_writes=False, remote_bridge=False)
        if args.access:
            config["access"] = args.access
        if args.local_preview:
            config.update(port=args.local_preview, remote_bridge=False, legacy_writes=False)
        else:
            if args.port is not None:
                config["port"] = args.port
            if args.root or args.access or args.port is not None:
                validate(config)
                current, occupied = service_state(config["port"])
                if occupied:
                    parser.error(f"端口 {config['port']} 已有一个服务，请先停止它")
                save_settings(config)
        serve(config, preview=bool(args.local_preview))
    else:
        config = load_settings()
        current, occupied = service_state(config["port"])
        if current:
            webbrowser.open(f"http://127.0.0.1:{config['port']}/admin")
            return
        if not occupied and config.get("root") and Path(config["root"]).is_dir():
            proc = start_background()
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                cur, _ = service_state(config["port"])
                if cur:
                    webbrowser.open(f"http://127.0.0.1:{config['port']}/admin")
                    return
                if proc.poll() is not None:
                    break
                time.sleep(0.25)
        gui()


if __name__ == "__main__":
    main()
