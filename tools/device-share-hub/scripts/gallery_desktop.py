"""Windows desktop and script entry points for the same online gallery service."""
import argparse
import json
import os
from pathlib import Path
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


def fetch_online_send_targets(port, refresh=True):
    suffix = "?refresh=1" if refresh else ""
    with LOOPBACK_HTTP.open(f"http://127.0.0.1:{port}/api/admin/devices{suffix}", timeout=8) as response:
        payload = json.load(response)
    devices = payload.get("devices") or []
    return [d for d in devices if d.get("online")]


def fetch_admin_csrf(port):
    import re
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


def send_to_picker(raw_paths):
    import tkinter as tk
    from tkinter import messagebox, ttk

    resolved_paths = [str(Path(p).expanduser().resolve()) for p in (raw_paths or []) if p and Path(p).expanduser().exists()]
    if not resolved_paths:
        root_tmp = tk.Tk()
        root_tmp.withdraw()
        messagebox.showwarning("发送到工作相册", "未找到可发送的有效文件或文件夹。", parent=root_tmp)
        root_tmp.destroy()
        return 1

    config = load_settings()
    port = int(config["port"])
    current, occupied = service_state(port)
    if current is None and not occupied and config.get("root") and Path(config["root"]).is_dir():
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

    app = tk.Tk()
    app.title("发送到工作相册 · 选择在线手机")
    app.geometry("500x400")
    app.resizable(True, True)
    frame = ttk.Frame(app, padding=14)
    frame.pack(fill="both", expand=True)

    summary = f"准备发送 {len(resolved_paths)} 项：{Path(resolved_paths[0]).name}"
    if len(resolved_paths) > 1:
        summary += f" 等 {len(resolved_paths)} 项"
    ttk.Label(frame, text=summary).pack(anchor="w")
    status_var = tk.StringVar(value="正在探测同一局域网在线设备…")
    ttk.Label(frame, textvariable=status_var).pack(anchor="w", pady=(6, 8))

    list_frame = ttk.Frame(frame)
    list_frame.pack(fill="both", expand=True)
    canvas = tk.Canvas(list_frame, highlightthickness=0)
    scroll = ttk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
    dev_box = ttk.Frame(canvas)
    dev_box.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=dev_box, anchor="nw")
    canvas.configure(yscrollcommand=scroll.set)
    canvas.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    selected_vars = {}

    def reload_devices(refresh=True):
        for child in dev_box.winfo_children():
            child.destroy()
        selected_vars.clear()
        try:
            devices = fetch_online_send_targets(port, refresh=refresh)
        except Exception as exc:
            status_var.set(f"连接本机工作相册服务失败：{exc}")
            return
        if not devices:
            status_var.set("暂未发现同一局域网在线设备，请确认手机已打开工作相册并处于同一 Wi-Fi。")
            return
        status_var.set(f"发现 {len(devices)} 台在线设备，请勾选接收设备：")
        for d in devices:
            did = str(d.get("deviceId") or "")
            perm = str(d.get("permission") or "banned")
            label = f"{d.get('displayName') or did}  ({d.get('ip')}:{d.get('port', 45833)})"
            if perm == "banned":
                label += "  [未批准]"
            var = tk.BooleanVar(value=(perm != "banned" and len(devices) == 1))
            cb = ttk.Checkbutton(dev_box, text=label, variable=var, state=("disabled" if perm == "banned" else "normal"))
            cb.pack(anchor="w", pady=3)
            if perm != "banned":
                selected_vars[did] = var

    def submit():
        picked = [did for did, var in selected_vars.items() if var.get()]
        if not picked:
            messagebox.showinfo("发送到工作相册", "请至少勾选一台已批准的在线设备。", parent=app)
            return
        try:
            res = dispatch_send_to_transfer(port, picked, resolved_paths)
            if not res.get("ok"):
                raise RuntimeError(res.get("error") or "发送排队失败")
            task = res.get("task") or {}
            messagebox.showinfo(
                "已开始发送",
                f"已通过工作相册投送 {len(resolved_paths)} 项到 {len(picked)} 台设备（任务 {task.get('taskId', '')}）。",
                parent=app,
            )
            app.destroy()
        except Exception as exc:
            messagebox.showerror("发送失败", str(exc), parent=app)

    btn_row = ttk.Frame(frame)
    btn_row.pack(fill="x", pady=(10, 0))
    ttk.Button(btn_row, text="刷新在线设备", command=lambda: reload_devices(True)).pack(side="left")
    ttk.Button(btn_row, text="取消", command=app.destroy).pack(side="right")
    ttk.Button(btn_row, text="发送到选中设备", command=submit).pack(side="right", padx=6)

    app.after(80, lambda: reload_devices(True))
    app.mainloop()
    return 0


def main():
    parser = argparse.ArgumentParser(description="电脑在线相册")
    parser.add_argument("--stop", action="store_true", help="停止当前本机相册服务")
    parser.add_argument("--serve", action="store_true", help="从本机设置启动后台服务")
    parser.add_argument("--send-to", nargs="+", metavar="PATH", help="发送到工作相册在线设备")
    parser.add_argument("--root", help="指定相册目录，保存到本机设置")
    parser.add_argument("--access", choices=("direct", "approval"))
    parser.add_argument("--port", type=int, help="指定服务监听端口")
    parser.add_argument("--local-preview", type=int, metavar="PORT", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.stop:
        stop_background(load_settings()["port"])
    elif args.send_to:
        sys.exit(send_to_picker(args.send_to))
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
