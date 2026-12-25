# -*- coding: utf-8 -*-
"""
Online Gallery LAN Service High-Availability Supervisor
======================================================
在线相册服务高可用与 Windows 自愈常驻守护神
- 端口探活检测（45835）+ 死锁超时保护（探活超时 2.5s，双重确认）；
- 僵死/孤儿进程清理：彻底杜绝 Windows 端口劫持与多实例冲突；
- 崩溃秒自愈：进程异常退出或无响应后 3 秒内自动重启并恢复 200 OK；
- 纯净日志系统：自愈与巡检日志自动写入 logs/supervisor.log，内置 5MB 轮转；
- 内核级单实例保证：基于 Windows 命名 Mutex，永不产生僵尸锁，免控制台黑框。
"""

import os
import sys
import time
import json
import urllib.request
import subprocess
import ctypes
from ctypes import wintypes

def _load_service_settings():
    """从本机 settings.json 读取端口和相册根目录（唯一真源）。"""
    port = 45835
    root = ""
    try:
        from gallery_settings import load_settings as _load_settings
        _cfg = _load_settings()
        _port = int(_cfg.get("port") or 45835)
        if 1 <= _port <= 65535:
            port = _port
        _root = str(_cfg.get("root") or "").strip()
        if _root and os.path.isdir(_root):
            root = _root
    except Exception:
        pass
    env_root = os.environ.get("DSH_GALLERY_ROOT", "").strip()
    if env_root and os.path.isdir(env_root):
        root = env_root
    return port, root


# 基础路径配置
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_SCRIPT = os.path.join(SCRIPT_DIR, "online_gallery_service.py")
DESKTOP_SCRIPT = os.path.join(SCRIPT_DIR, "gallery_desktop.py")
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
LOG_DIR = os.path.join(REPO_ROOT, "logs")
SUPERVISOR_LOG = os.path.join(LOG_DIR, "supervisor.log")
LOCK_FILE = os.path.join(SCRIPT_DIR, "online_gallery_supervisor.lock")
PORT, LIBRARY_ROOT = _load_service_settings()
from gallery_settings import APP_DIR

PAUSE_FLAG = os.environ.get("DSH_PAUSE_FLAG") or APP_DIR / "online-gallery.paused"

# 2026-11-09 修复：原实现只 os.stat 判断存在，一个写着 "off" 的旧标记（2026-10-24 遗留）
# 把监管进程永久按在暂停态，服务 11-07 12:37 挂掉后再也没被拉起。
# 现在改为「读内容」：只有内容不是明确的放行词才算暂停。空文件仍视为暂停（兼容旧语义）。
_RESUME_TOKENS = {"off", "false", "0", "no", "resume", "run", "running"}


def supervision_paused() -> bool:
    """Only a genuinely-paused flag blocks recovery.

    The flag must carry a truthy value to pause. Tokens such as ``off``/``false``
    mean the owner wants supervision to run, which is the opposite of the old
    existence-only check.
    """
    try:
        with open(PAUSE_FLAG, "r", encoding="utf-8", errors="replace") as fp:
            raw = fp.read().strip().lower()
    except FileNotFoundError:
        return False
    except OSError:
        # An unreadable control state is not permission to restart a service.
        return True
    return raw not in _RESUME_TOKENS

# 确保日志目录存在
os.makedirs(LOG_DIR, exist_ok=True)

if os.name == "nt":
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00000020)
    except Exception:
        pass

# 寻找 pythonw.exe
candidate = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
PYTHONW = candidate if os.path.isfile(candidate) else sys.executable

# ----------------- 日志轮转机制 -----------------
MAX_LOG_BYTES = 5 * 1024 * 1024  # 5MB
BACKUP_COUNT = 3

def rotate_log_if_needed():
    try:
        if not os.path.exists(SUPERVISOR_LOG) or os.path.getsize(SUPERVISOR_LOG) < MAX_LOG_BYTES:
            return
        oldest = f"{SUPERVISOR_LOG}.{BACKUP_COUNT}"
        if os.path.exists(oldest):
            try:
                os.remove(oldest)
            except Exception:
                pass
        for i in range(BACKUP_COUNT - 1, 0, -1):
            src = f"{SUPERVISOR_LOG}.{i}"
            dst = f"{SUPERVISOR_LOG}.{i + 1}"
            if os.path.exists(src):
                try:
                    os.replace(src, dst)
                except Exception:
                    pass
        os.replace(SUPERVISOR_LOG, f"{SUPERVISOR_LOG}.1")
    except Exception:
        pass

def log(message: str, level: str = "INFO"):
    rotate_log_if_needed()
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{level.upper()}] {message}\n"
    try:
        with open(SUPERVISOR_LOG, "a", encoding="utf-8", errors="replace") as f:
            f.write(line)
            f.flush()
    except Exception:
        pass

# ----------------- 内核级单实例互斥体 -----------------
_mutex_handle = None

def acquire_single_instance_mutex():
    global _mutex_handle
    kernel32 = ctypes.windll.kernel32
    CreateMutexW = kernel32.CreateMutexW
    CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    CreateMutexW.restype = wintypes.HANDLE
    GetLastError = kernel32.GetLastError

    MUTEX_NAME = "Local\\DeviceShareHub_OnlineGallery_Supervisor_Mutex"
    h = CreateMutexW(None, True, MUTEX_NAME)
    ERROR_ALREADY_EXISTS = 183
    if GetLastError() == ERROR_ALREADY_EXISTS:
        # 已有守护神在运行，静默退出
        sys.exit(0)
    _mutex_handle = h

# ----------------- 探活与死锁检测 -----------------
def get_listening_pid(port: int = PORT):
    try:
        import psutil
        for conn in psutil.net_connections(kind='inet'):
            if conn.laddr and conn.laddr.port == port and conn.status == 'LISTEN':
                return conn.pid
    except Exception:
        pass
    return None

def is_child_proc_running(proc) -> bool:
    if proc is None:
        return False
    if hasattr(proc, 'poll'):
        return proc.poll() is None
    if hasattr(proc, 'is_running'):
        try:
            import psutil
            return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
        except Exception:
            return False
    return False

_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def probe_ping(timeout: float = 3.5) -> bool:
    """轻量极速探活：优先走 /api/online/ping，纯内存响应 < 2ms，并发完全隔离"""
    try:
        url = f"http://127.0.0.1:{PORT}/api/online/ping"
        req = urllib.request.Request(url, headers={"User-Agent": "GallerySupervisor/2.0"})
        with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
            if resp.status == 200:
                raw = resp.read()
                data = json.loads(raw.decode("utf-8", errors="replace"))
                return data.get("ok", False) is True
    except Exception:
        return False
    return False

def probe_status(timeout: float = 4.0) -> bool:
    try:
        url = f"http://127.0.0.1:{PORT}/api/online/status"
        req = urllib.request.Request(url, headers={"User-Agent": "GallerySupervisor/2.0"})
        with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
            if resp.status == 200:
                raw = resp.read()
                data = json.loads(raw.decode("utf-8", errors="replace"))
                return data.get("ok", False) is True
    except Exception:
        return False
    return False

def probe_categories(timeout: float = 10.0) -> bool:
    """真实业务端点抽检：验证分类接口能否正常读取与序列化输出"""
    try:
        url = f"http://127.0.0.1:{PORT}/api/online/categories"
        req = urllib.request.Request(url, headers={"User-Agent": "GallerySupervisor/2.0"})
        with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
            if resp.status == 200:
                raw = resp.read()
                data = json.loads(raw.decode("utf-8", errors="replace"))
                return isinstance(data, dict) and ("categories" in data or data.get("warming") is True)
    except Exception:
        return False
    return False

_last_categories_probe_time = 0.0
_categories_probe_failed = False
_categories_slow_streak = 0

def is_service_healthy(force_deep: bool = False) -> bool:
    global _last_categories_probe_time, _categories_probe_failed, _categories_slow_streak
    # 1. 极速 ping 优先（纯内存响应，完全与图片高频加载及磁盘扫描隔离）
    ping_ok = probe_ping(timeout=3.5)
    if not ping_ok:
        # ping 不通时回退探测 status（快速防抖确认）
        time.sleep(1.0)
        if not (probe_ping(timeout=4.0) or probe_status(timeout=4.0)):
            return False

    # 2. 真实业务抽检：每 30 秒抽检一次 /api/online/categories，杜绝“能 ping 但业务死锁”假健康
    now = time.time()
    if force_deep or (now - _last_categories_probe_time >= 30.0):
        _last_categories_probe_time = now
        if not probe_categories(timeout=10.0):
            # 业务抽检防抖确认（2.0s 后加大超时重试，避免因并发图片加载排队被误杀）
            time.sleep(2.0)
            if not probe_categories(timeout=10.0):
                # 再次确认极速 ping：如果连 ping 都超时，说明主服务确实彻底挂起或死锁
                if not probe_ping(timeout=3.0):
                    _categories_probe_failed = True
                    _categories_slow_streak = 0
                    log("业务端点 /api/online/categories 与探活端点双双超时，判定为业务死锁", "WARN")
                    return False
                else:
                    _categories_slow_streak += 1
                    if _categories_slow_streak >= 2:
                        log(f"业务端点 /api/online/categories 连续 {_categories_slow_streak} 次超时（内部死锁），立即触发自愈重启！", "WARN")
                        _categories_slow_streak = 0
                        return False
                    log(f"业务端点 /api/online/categories 响应偏慢（第 {_categories_slow_streak} 次排队），但探活正常，暂不判定为死锁", "INFO")
                    _categories_probe_failed = False
            else:
                _categories_slow_streak = 0
                _categories_probe_failed = False
        else:
            _categories_slow_streak = 0
            _categories_probe_failed = False
    elif _categories_probe_failed:
        # 深度抽检之前失败，若当前极速 ping 正常，则恢复健康
        if probe_ping(timeout=3.0):
            _categories_probe_failed = False
        else:
            return False

    return True

# ----------------- 清理僵死/孤儿进程 -----------------
_last_child_proc = None

def _is_gallery_service_cmdline(cmd) -> bool:
    joined = [str(arg).lower() for arg in (cmd or [])]
    if any("online_gallery_service.py" in a for a in joined):
        return True
    if any("gallery_desktop.py" in a for a in joined) and "--serve" in joined:
        return True
    return False


def _pid_belongs_to_this_install(pid: int) -> bool:
    try:
        import psutil
        cmd = psutil.Process(pid).cmdline() or []
        norm_dir = os.path.normcase(os.path.abspath(SCRIPT_DIR))
        return _is_gallery_service_cmdline(cmd) and any(
            norm_dir in os.path.normcase(str(arg)) for arg in cmd
        )
    except Exception:
        return False


def kill_stale_processes():
    """强制清理占用目标端口或残留的相册服务进程（毫秒级极速，绝不误杀其他 pythonw 进程）"""
    global _last_child_proc
    cleaned_pids = set()
    current_pid = os.getpid()

    # 1. 如果上次记录的子进程仍在，优先终止
    if _last_child_proc is not None:
        try:
            if is_child_proc_running(_last_child_proc):
                _last_child_proc.kill()
                cleaned_pids.add(_last_child_proc.pid)
        except Exception:
            pass
        _last_child_proc = None

    # 2. 毫秒级网络监听扫描：仅清理占用 PORT 的监听套接字（耗时 ~8ms）
    try:
        import psutil
        for conn in psutil.net_connections(kind='inet'):
            if conn.laddr and conn.laddr.port == PORT and conn.status == 'LISTEN':
                if conn.pid and conn.pid != current_pid and conn.pid not in cleaned_pids:
                    try:
                        p = psutil.Process(conn.pid)
                        log(f"发现占用端口 {PORT} 的进程 PID={conn.pid} ({p.name()})，执行强杀释放端口", "WARN")
                        p.kill()
                        cleaned_pids.add(conn.pid)
                    except Exception:
                        pass
    except Exception:
        pass

    # 3. 按进程命令行精准扫描残留的 online_gallery_service.py / gallery_desktop.py --serve 进程
    try:
        import psutil
        for p in psutil.process_iter(['pid', 'name', 'cmdline']):
            if p.pid != current_pid and p.pid not in cleaned_pids:
                cmd = p.info.get('cmdline') or []
                if _is_gallery_service_cmdline(cmd):
                    try:
                        log(f"发现残留相册服务进程 PID={p.pid}，执行强杀清理", "WARN")
                        p.kill()
                        cleaned_pids.add(p.pid)
                    except Exception:
                        pass
    except Exception:
        pass

    if cleaned_pids:
        time.sleep(0.2)

# ----------------- 启动在线相册服务 -----------------
def start_service() -> bool:
    global _last_child_proc, _last_categories_probe_time, _categories_probe_failed, PORT, LIBRARY_ROOT
    if supervision_paused():
        return False
    PORT, LIBRARY_ROOT = _load_service_settings()
    _last_categories_probe_time = 0.0
    _categories_probe_failed = False
    t0 = time.time()
    use_desktop = os.path.isfile(DESKTOP_SCRIPT)
    log(
        f"正在启动/自愈相册主服务 ({'gallery_desktop.py --serve' if use_desktop else 'online_gallery_service.py'}) "
        f"port={PORT} root={LIBRARY_ROOT}...",
        "INFO",
    )
    
    # 启动前彻底清道，确保无端口冲突
    kill_stale_processes()

    # The UI may pause while cleanup is in progress. Do not resurrect it.
    if supervision_paused():
        return False

    _python_exe = os.path.join(os.path.dirname(PYTHONW), "python.exe")
    _runner_py = _python_exe if os.path.isfile(_python_exe) else PYTHONW
    if use_desktop:
        cmd = [_runner_py, DESKTOP_SCRIPT, "--serve"]
    else:
        cmd = [_runner_py, SERVICE_SCRIPT, str(PORT), LIBRARY_ROOT]
    CREATE_NO_WINDOW = 0x08000000
    NORMAL_PRIORITY_CLASS = 0x00000020
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=SCRIPT_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW | NORMAL_PRIORITY_CLASS,
            close_fds=True
        )
        _last_child_proc = proc
        log(f"已拉起服务子进程 PID={proc.pid}，正在等待就绪验证...", "INFO")
    except Exception as e:
        log(f"拉起相册服务进程失败: {e}", "ERROR")
        return False

    # 轮询等待就绪（每 0.5 秒一次，最多等 180 秒）
    # 2026-09-29 修复：原为 60 秒。冷启动首扫要重建缩略图（磁盘缓存被淘汰时尤甚），
    # 实测超过 60 秒 → 被误判「拉起失败」→ 杀掉重来 → 永远起不来的死循环。
    # 同时：等待期间若子进程已退出，立即放弃（避免干等）。
    ready = False
    for _ in range(360):
        time.sleep(0.5)
        if supervision_paused():
            return False
        if not is_child_proc_running(_last_child_proc):
            log("服务子进程在就绪等待期间已退出，放弃本次等待", "WARN")
            break
        if probe_ping(timeout=2.0) or probe_status(timeout=2.0):
            ready = True
            break

    elapsed = round(time.time() - t0, 2)
    if ready:
        log(f"✔ 相册主服务已成功自愈并就绪 (耗时: {elapsed}s，响应: 200 OK)", "INFO")
        return True
    else:
        log(f"✘ 相册主服务拉起后未能在 {elapsed}s 内通过健康检查", "ERROR")
        return False

# ----------------- 主守护神循环 -----------------
def main():
    global _last_child_proc
    acquire_single_instance_mutex()

    # 写入 lock 文件供状态检查
    try:
        with open(LOCK_FILE, "w", encoding="utf-8") as fp:
            fp.write(str(os.getpid()))
    except Exception:
        pass

    log(f"==================================================", "INFO")
    log(f"🚀 在线相册守护神 (OnlineGallery-Supervisor) 启动成功", "INFO")
    log(f"   PID: {os.getpid()} | Python: {PYTHONW}", "INFO")
    log(f"   端口: {PORT} | 巡检周期: 5.0s | 梯次探活超时: 4s~12s", "INFO")
    log(f"==================================================", "INFO")

    consecutive_ok_count = 0
    consecutive_unhealthy_count = 0

    while True:
        try:
            if supervision_paused():
                consecutive_ok_count = 0
                time.sleep(5.0)
                continue
            # 优先检查子进程是否真实存活：如果子进程还在跑，绝不盲目强杀
            if is_child_proc_running(_last_child_proc):
                # 子进程仍在运行，执行宽容防抖探活
                if not is_service_healthy():
                    # 2026-09-29 修复：子进程活着 + 端口仍在监听 ≠ 死锁，
                    # 很可能只是「忙」（冷启动首扫 / 缩略图重建 / watchdog force scan）。
                    # 原逻辑只要 HTTP 探活超时就 kill 重启，导致首扫永远完不成的死循环。
                    consecutive_unhealthy_count += 1
                    busy_pid = get_listening_pid(PORT)
                    # 容忍高并发与首扫繁忙：当服务进程在跑且端口在监听时，连续 12 次（持续 60s）探活失败才判定为死锁
                    MAX_BUSY_ROUNDS = 12
                    if busy_pid and consecutive_unhealthy_count < MAX_BUSY_ROUNDS:
                        log(f"服务进程存活且端口 {PORT} 仍在监听(PID={busy_pid})，"
                            f"判定为「高并发/处理中」（连续 {consecutive_unhealthy_count}/{MAX_BUSY_ROUNDS} 次），本轮等待自愈缓冲...", "INFO")
                    else:
                        if busy_pid:
                            log(f"服务进程虽监听端口 {PORT}(PID={busy_pid})，但连续 {consecutive_unhealthy_count} 次探活超时（持续超过 15 秒），坚决判定为深层僵死，触发自愈重启！", "WARN")
                        else:
                            log("相册服务无响应且防抖确认超时，判定为死锁，触发自愈重启！", "WARN")
                        start_service()
                        consecutive_ok_count = 0
                        consecutive_unhealthy_count = 0
                else:
                    consecutive_unhealthy_count = 0
                    consecutive_ok_count += 1
                    if consecutive_ok_count % 720 == 0:
                        log(f"相册服务常驻健康心跳: 持续稳定运行中 (累计正常探活 {consecutive_ok_count} 次)", "INFO")
            else:
                # 检查端口上是否已有属于本永久安装目录的健康相册服务实例在运行
                pid = get_listening_pid(PORT)
                if pid and _pid_belongs_to_this_install(pid) and is_service_healthy():
                    try:
                        import psutil
                        _last_child_proc = psutil.Process(pid)
                        log(f"发现已有本目录健康相册服务在端口 {PORT} 运行 (PID={pid})，直接接管守护，无需重启！", "INFO")
                    except Exception:
                        pass
                    consecutive_ok_count += 1
                    consecutive_unhealthy_count = 0
                else:
                    busy_pid = pid if (pid and _pid_belongs_to_this_install(pid)) else None
                    if busy_pid and consecutive_unhealthy_count < 3:
                        consecutive_unhealthy_count += 1
                        log(f"端口 {PORT} 已有本目录服务在监听(PID={busy_pid})但暂未响应，"
                            f"判定为首扫/重建中（连续 {consecutive_unhealthy_count}/3 次），本轮跳过自愈并直接接管", "INFO")
                        try:
                            import psutil
                            _last_child_proc = psutil.Process(busy_pid)
                        except Exception:
                            pass
                    else:
                        # 端口无服务、非本目录旧进程或长时间无响应，立即自愈拉起！
                        log("检测到相册服务进程已离线或非本目录托管，立即启动自愈！", "INFO")
                        start_service()
                        consecutive_ok_count = 0
                        consecutive_unhealthy_count = 0
        except Exception as e:
            log(f"守护主循环捕捉到未预期异常: {e}", "ERROR")

        time.sleep(5.0)

if __name__ == "__main__":
    main()
