# -*- coding: utf-8 -*-
"""T15 (offline compare similarity) & T16 (3-level mobile conversational AI image editor + atomic replacement)."""
from __future__ import annotations

import base64
import hashlib
import http.client
import io
import json
import math
import os
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from PIL import Image, ImageOps

try:
    sys_stdout_reconf = __import__("sys").stdout.reconfigure
    sys_stdout_reconf(encoding="utf-8", errors="replace")
except Exception:
    pass

DEFAULT_MAGPIE_BASE = "http://127.0.0.1:3425/v1"
DEFAULT_MAGPIE_IMAGE_MODEL = "gptfree-pool/gpt-image-2.6"

DEFAULT_PRESETS: List[Dict[str, str]] = [
    {
        "id": "de_ai",
        "label": "去AI味",
        "prompt": "彻底去除AI生成感与塑料棚拍感：改为真实手机原相机日常日光/自然光直出质感；去掉过度暖黄滤镜、油腻高饱和HDR、蜡像磨皮和背景油画涂抹感；保留自然皮肤纹理、真实衣物褶皱与环境轻微颗粒感；严禁改动画面原有文字内容、人物数量和整体构图。",
    },
    {
        "id": "fix_face",
        "label": "修复人脸",
        "prompt": "精准修复画面中人物五官模糊、歪斜、眼神涣散、牙齿异常和手指畸形，还原自然真实的亚洲人面容比例与皮肤质感，保持原人物神态、发型与穿着不变，禁止整容式换脸。",
    },
    {
        "id": "reduce_filter",
        "label": "降低滤镜",
        "prompt": "去除过重网红滤镜、过度饱和、刺眼高光和暗部死黑，恢复克制通透的自然白平衡与真实环境色温，保持画面细节层次。",
    },
    {
        "id": "clear_text",
        "label": "文字清晰",
        "prompt": "修复图中文字模糊、笔画粘连、错字乱码、边缘毛刺或遮挡，保持原有中文文案内容、模板排版位置、字号层级与配色描边清晰锐利可读。",
    },
    {
        "id": "no_white_lines",
        "label": "消除白线",
        "prompt": "彻底消除非母版设计的拼图缝隙白线、四周细白边、意外斜切分割线和拼接裂痕，让相邻画面自然无缝衔接，不裁切有效主体和文字。",
    },
    {
        "id": "upscale_clarity",
        "label": "提升清晰度",
        "prompt": "消除涂抹糊片、低清锯齿与压缩噪点，清晰还原人物细节、衣物纹理、草木和建筑轮廓，保持自然光学质感，避免生硬锐化白边。",
    },
    {
        "id": "clean_clutter",
        "label": "去杂物路人",
        "prompt": "自然移除画面边缘抢镜路人、杂乱电线、垃圾桶或多余角落杂物/水印，按周围真实环境纹理自然补全背景，不改变核心主体与文字。",
    },
    {
        "id": "lighting_natural",
        "label": "自然光线",
        "prompt": "修正逆光人脸发黑、阴阳脸或天空/高光过曝泛白，让人物面部与场地环境曝光均衡通透，呈现自然柔和的户外真实光感。",
    },
    {
        "id": "full_qa_fix",
        "label": "全面质检修复",
        "prompt": "按小红书团建图文现役质检标准一次全面修复：彻底去AI味还原手机自然实拍质感、修复人物五官与手指自然度、确保中文字体清晰无乱码、消除非母版白线白边与杂物，严格保留原构图、文案内容与核心场景信息不变。",
    },
]

_REV_RE = re.compile(r"（修改版\s*(\d+)）$")


def next_revision_filename(current_filename: str, current_revision: int = 0) -> Tuple[str, int]:
    """Return (<baseStem>（修改版N）.<ext>, N) without stacking suffixes."""
    p = Path(current_filename)
    ext = p.suffix or ".png"
    stem = p.stem
    m = _REV_RE.search(stem)
    prev_n = int(m.group(1)) if m else max(0, int(current_revision or 0))
    base_stem = _REV_RE.sub("", stem).strip() or "P1"
    next_n = prev_n + 1
    return f"{base_stem}（修改版{next_n}）{ext}", next_n


def _safe_key(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or ""))[:96] or "item"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fp:
        while True:
            chunk = fp.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


# ---------------- T15: Offline Perceptual Similarity ----------------

def _dhash64(img: Image.Image) -> int:
    gray = ImageOps.exif_transpose(img).convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    px = list(gray.get_flattened_data()) if hasattr(gray, "get_flattened_data") else list(gray.getdata())
    bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            if px[row + x] > px[row + x + 1]:
                bits |= 1 << (y * 8 + x)
    return bits


def _hamming_sim(h1: int, h2: int) -> float:
    return round(1.0 - (bin(h1 ^ h2).count("1") / 64.0), 4)


def _block_max_dhash(im1: Image.Image, im2: Image.Image, grid: int = 4) -> float:
    s1 = ImageOps.exif_transpose(im1).resize((256, 340), Image.Resampling.BILINEAR)
    s2 = ImageOps.exif_transpose(im2).resize((256, 340), Image.Resampling.BILINEAR)
    bw, bh = 256 // grid, 340 // grid
    b1 = [_dhash64(s1.crop((gx * bw, gy * bh, (gx + 1) * bw, (gy + 1) * bh))) for gy in range(grid) for gx in range(grid)]
    b2 = [_dhash64(s2.crop((gx * bw, gy * bh, (gx + 1) * bw, (gy + 1) * bh))) for gy in range(grid) for gx in range(grid)]
    return round(max(max(_hamming_sim(o, s) for s in b1) for o in b2), 4)


def _rgb_hist_sim(im1: Image.Image, im2: Image.Image) -> float:
    h1 = ImageOps.exif_transpose(im1).convert("RGB").resize((96, 128), Image.Resampling.BILINEAR).histogram()
    h2 = ImageOps.exif_transpose(im2).convert("RGB").resize((96, 128), Image.Resampling.BILINEAR).histogram()
    dot = sum(a * b for a, b in zip(h1, h2))
    n1 = math.sqrt(sum(a * a for a in h1))
    n2 = math.sqrt(sum(b * b for b in h2))
    return round(dot / max(1e-9, n1 * n2), 4)


def compute_work_similarity(page_pairs: List[Tuple[int, Optional[Path], Optional[Path]]]) -> Dict[str, Any]:
    """Compute read-only advisory similarity metrics across page pairs [(pageNum, srcPath, outPath)]."""
    t0 = time.monotonic()
    pages = []
    valid_dhash = []
    valid_block = []
    valid_hist = []
    for pno, src_p, out_p in page_pairs:
        if not out_p or not out_p.is_file():
            pages.append({"page": pno, "status": "no_output"})
            continue
        if not src_p or not src_p.is_file():
            pages.append({"page": pno, "status": "no_source"})
            continue
        try:
            with Image.open(src_p) as s_im, Image.open(out_p) as o_im:
                dh = _hamming_sim(_dhash64(s_im), _dhash64(o_im))
                bm = _block_max_dhash(s_im, o_im, grid=4)
                hs = _rgb_hist_sim(s_im, o_im)
            valid_dhash.append(dh)
            valid_block.append(bm)
            valid_hist.append(hs)
            flag = "近重复提醒" if (dh >= 0.78 or bm >= 0.85) else "仅作参考"
            pages.append({
                "page": pno,
                "status": "ok",
                "dhashSim": dh,
                "blockMaxSim": bm,
                "histSim": hs,
                "advisoryLabel": flag,
            })
        except Exception as exc:
            pages.append({"page": pno, "status": "error", "error": type(exc).__name__})

    return {
        "ok": True,
        "algoVersion": "t15-offline-v1",
        "elapsedMs": round((time.monotonic() - t0) * 1000.0, 1),
        "hasSourceCount": len(valid_dhash),
        "avgDhashSim": round(sum(valid_dhash) / len(valid_dhash), 4) if valid_dhash else None,
        "maxBlockSim": round(max(valid_block), 4) if valid_block else None,
        "avgHistSim": round(sum(valid_hist) / len(valid_hist), 4) if valid_hist else None,
        "advisoryNote": "仅供辅助审阅，不替代授权核验与完整质检",
        "pages": pages,
    }


# ---------------- T16: Magpie Local Conversational AI Editor ----------------

def _load_magpie_key() -> str:
    val = os.environ.get("MAGPIE_API_KEY", "").strip()
    if val:
        return val
    for cfg in (
        Path(r"D:\AICode\AI\secrets\平台服务\Magpie\Magpie.md"),
        Path.home() / ".config" / "magpie" / "api_key",
    ):
        if cfg.is_file():
            m = re.search(r"sk-[A-Za-z0-9_-]{12,}", cfg.read_text(encoding="utf-8", errors="ignore"))
            if m:
                return m.group(0)
    return "magpie-local-free-pool"


def _format_magpie_http_error(status: int, raw_text: str) -> str:
    msg = raw_text.strip()
    try:
        err_obj = json.loads(raw_text).get("error")
        if isinstance(err_obj, dict) and err_obj.get("message"):
            msg = str(err_obj["message"]).strip()
    except Exception:
        pass
    if "mfa_verify_failed_403" in msg or "GPTFree 账号生图失败" in msg or "DSH HTTP 授权未完成" in msg:
        return "Magpie GPTFree 号池登录授权失效（mfa_verify_failed_403），请在电脑打开 Magpie 重新验证号池账号后重试"
    if status == 429 or "rate_limit_error" in msg or "Too Many Requests" in msg:
        return "AI 生图免费路由已触发限流（429），请稍后再试"
    if status == 504:
        return "Magpie 号池生图等待超时（504），请检查电脑 Magpie 号池状态后重试"
    return f"Magpie HTTP {status}: {msg[:220]}"


def _prepare_magpie_upload_bytes(
    img_p: Path,
    max_bytes: int = 9 * 1024 * 1024,
) -> Tuple[bytes, str, str]:
    """Return (raw_bytes, ext, content_type), compressing oversized images to JPEG <= max_bytes."""
    ext = img_p.suffix.lower()
    ctype = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    if img_p.stat().st_size <= max_bytes:
        return img_p.read_bytes(), ext, ctype

    with Image.open(img_p) as src_im:
        im = ImageOps.exif_transpose(src_im)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")

        work = im
        last_data = b""
        for _ in range(12):
            for quality in (92, 86, 80, 75):
                buf = io.BytesIO()
                work.save(buf, format="JPEG", quality=quality, optimize=True)
                last_data = buf.getvalue()
                if len(last_data) <= max_bytes:
                    return last_data, ".jpg", "image/jpeg"
            nw = max(1, int(round(work.width * 0.88)))
            nh = max(1, int(round(work.height * 0.88)))
            if nw == work.width and nh == work.height:
                break
            work = work.resize((nw, nh), Image.Resampling.LANCZOS)

        for quality in (65, 50, 35):
            buf = io.BytesIO()
            work.save(buf, format="JPEG", quality=quality, optimize=True)
            last_data = buf.getvalue()
            if len(last_data) <= max_bytes:
                return last_data, ".jpg", "image/jpeg"
        return last_data, ".jpg", "image/jpeg"


def _choose_edit_size(img_path: Path, is_local: bool) -> Tuple[str, str]:
    """Choose Magpie output size and ratio instruction matching official 3:4 or local aspect ratio."""
    if not is_local:
        return "1152x1536", "严格3:4竖版"
    try:
        with Image.open(img_path) as raw_im:
            w, h = ImageOps.exif_transpose(raw_im).size
        if w > h * 1.1:
            return "1536x1152", "保持原图横版画幅比例不变"
        if abs(w - h) <= max(w, h) * 0.12:
            return "1024x1024", "保持原图方形画幅比例不变"
    except Exception:
        pass
    return "1152x1536", "保持原图竖版画幅比例不变"


def call_magpie_edit_image(
    active_image: Path,
    prompt_text: str,
    dest_path: Path,
    *,
    extra_refs: Optional[List[Path]] = None,
    api_base: str = DEFAULT_MAGPIE_BASE,
    model: str = DEFAULT_MAGPIE_IMAGE_MODEL,
    size: str = "1152x1536",
    timeout: int = 305,
) -> Path:
    """Call local Magpie gateway /v1/images/edits (n=1, lossless PNG output)."""
    boundary = f"----DSHAiEdit{uuid.uuid4().hex}"
    parts: List[bytes] = []

    def add_field(name: str, value: str) -> None:
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode("utf-8")
        )

    add_field("model", model)
    add_field("prompt", prompt_text)
    add_field("n", "1")
    add_field("size", size)
    add_field("response_format", "b64_json")

    refs = [active_image] + [Path(r) for r in (extra_refs or []) if Path(r).is_file()]
    for idx, img_p in enumerate(refs[:4]):
        raw, ext, ctype = _prepare_magpie_upload_bytes(img_p)
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image[]\"; filename=\"ref_{idx}{ext}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n".encode("utf-8") + raw + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    url = api_base.rstrip("/") + "/images/edits"
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    conn_cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(host, port, timeout=timeout)
    try:
        conn.request("POST", parsed.path or "/v1/images/edits", body=body, headers={
            "Authorization": f"Bearer {_load_magpie_key()}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        })
        resp = conn.getresponse()
        raw_resp = resp.read()
        if resp.status < 200 or resp.status >= 300:
            raise RuntimeError(_format_magpie_http_error(resp.status, raw_resp.decode("utf-8", "ignore")))
        payload = json.loads(raw_resp.decode("utf-8"))
    finally:
        conn.close()

    item = (payload.get("data") or [{}])[0]
    if item.get("b64_json"):
        img_bytes = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(item["url"], timeout=60) as r:
            img_bytes = r.read()
    else:
        raise RuntimeError("Magpie 响应缺少图像数据")

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = dest_path.with_suffix(".tmp")
    tmp_p.write_bytes(img_bytes)
    with Image.open(tmp_p) as im:
        im.load()
        im.save(dest_path, format="PNG", compress_level=1)
    tmp_p.unlink(missing_ok=True)
    return dest_path


class AiImageEditorManager:
    """Thread-safe manager for per-page sessions, presets, async Magpie tasks, and atomic confirmed replacements."""

    def __init__(
        self,
        state_dir: Path,
        *,
        magpie_base: str = DEFAULT_MAGPIE_BASE,
        image_model: str = DEFAULT_MAGPIE_IMAGE_MODEL,
        edit_fn: Optional[Callable[..., Path]] = None,
    ) -> None:
        self.state_dir = Path(state_dir)
        self.sessions_dir = self.state_dir / "ai_edit_sessions"
        self.staging_dir = self.state_dir / "ai_edit_staging"
        self.presets_path = self.state_dir / "ai-edit-presets.json"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.magpie_base = magpie_base
        self.image_model = image_model
        self.edit_fn = edit_fn or call_magpie_edit_image
        self._lock = threading.RLock()
        self._tasks: Dict[str, Dict[str, Any]] = {}

    def probe_gateway(self, timeout: float = 1.5) -> Dict[str, Any]:
        """Fast check whether local free Magpie image gateway is online."""
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request(
                f"{self.magpie_base.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {_load_magpie_key()}"},
            )
            with opener.open(req, timeout=timeout) as r:
                d = json.loads(r.read().decode("utf-8", "ignore"))
            ids = [m.get("id", "") for m in d.get("data", []) if isinstance(m, dict)]
            has_img = self.image_model in ids
            return {"online": True, "route": "Magpie 免费路由（本机代理）", "model": self.image_model, "modelAvailable": has_img}
        except Exception as exc:
            return {"online": False, "route": "本机网关未连接", "model": self.image_model, "error": str(exc)[:120]}

    def get_presets(self) -> Dict[str, Any]:
        with self._lock:
            custom: List[Dict[str, str]] = []
            instant_send = False
            if self.presets_path.is_file():
                try:
                    raw = json.loads(self.presets_path.read_text(encoding="utf-8"))
                    custom = [x for x in (raw.get("customPresets") or []) if isinstance(x, dict) and x.get("label")]
                    instant_send = bool(raw.get("instantSend", False))
                except Exception:
                    pass
            return {
                "ok": True,
                "presets": list(DEFAULT_PRESETS) + custom,
                "defaultCount": len(DEFAULT_PRESETS),
                "customPresets": custom,
                "instantSend": instant_send,
                "gateway": self.probe_gateway(),
            }

    def update_presets(self, *, add_preset: Optional[Dict[str, str]] = None, delete_id: Optional[str] = None, instant_send: Optional[bool] = None) -> Dict[str, Any]:
        with self._lock:
            cur = self.get_presets()
            custom = list(cur["customPresets"])
            inst = cur["instantSend"] if instant_send is None else bool(instant_send)
            if delete_id:
                custom = [p for p in custom if p.get("id") != delete_id]
            if add_preset and str(add_preset.get("label", "")).strip() and str(add_preset.get("prompt", "")).strip():
                pid = str(add_preset.get("id") or f"custom_{uuid.uuid4().hex[:8]}")
                custom = [p for p in custom if p.get("id") != pid]
                custom.append({"id": pid, "label": str(add_preset["label"]).strip(), "prompt": str(add_preset["prompt"]).strip(), "custom": True})
            self.presets_path.write_text(json.dumps({"customPresets": custom, "instantSend": inst}, ensure_ascii=False, indent=2), encoding="utf-8")
            return self.get_presets()

    def _session_id(self, work_id: str, page_index: int) -> str:
        return f"{_safe_key(work_id)}__p{int(page_index)}"

    def _session_path(self, session_id: str) -> Path:
        return self.sessions_dir / f"{_safe_key(session_id)}.json"

    def load_session(self, work_id: str, page_index: int, *, work_title: str = "", active_file: str = "") -> Dict[str, Any]:
        with self._lock:
            sid = self._session_id(work_id, page_index)
            sp = self._session_path(sid)
            if sp.is_file():
                try:
                    data = json.loads(sp.read_text(encoding="utf-8"))
                    if active_file:
                        data["activeFile"] = active_file
                    if work_title:
                        data["workTitle"] = work_title
                    tid = data.get("activeTaskId")
                    if tid and tid not in self._tasks:
                        data["activeTaskId"] = None
                    return data
                except Exception:
                    pass
            m = _REV_RE.search(Path(active_file).stem) if active_file else None
            rev = int(m.group(1)) if m else 0
            data = {
                "sessionId": sid,
                "workId": work_id,
                "workTitle": work_title or work_id,
                "pageIndex": int(page_index),
                "activeFile": active_file,
                "revision": rev,
                "revisionLabel": f"正式修改版{rev}" if rev > 0 else "正式原版",
                "selectedCandidateId": None,
                "activeTaskId": None,
                "nextCandSeq": 1,
                "messages": [],
                "candidates": {},
            }
            sp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return data

    def _save_session(self, session: Dict[str, Any]) -> None:
        sp = self._session_path(session["sessionId"])
        tmp = sp.with_suffix(".tmp")
        tmp.write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(sp)

    def start_generate_task(
        self,
        *,
        work_id: str,
        page_index: int,
        work_title: str,
        active_image_path: Path,
        prompt: str,
        base_candidate_id: Optional[str] = None,
        extra_refs: Optional[List[Path]] = None,
        device_name: str = "",
    ) -> Dict[str, Any]:
        prompt_clean = str(prompt or "").strip()
        if not prompt_clean:
            raise ValueError("请输入修改要求")
        if not active_image_path.is_file():
            raise FileNotFoundError(f"当前正式图片不存在: {active_image_path.name}")

        with self._lock:
            session = self.load_session(work_id, page_index, work_title=work_title, active_file=active_image_path.name)
            source_for_edit = active_image_path
            if base_candidate_id and base_candidate_id in session["candidates"]:
                cand_p = Path(session["candidates"][base_candidate_id]["stagingPath"])
                if cand_p.is_file():
                    source_for_edit = cand_p
            cand_num = int(session.get("nextCandSeq") or 1)
            session["nextCandSeq"] = cand_num + 1
            cand_id = f"cand_{cand_num}_{uuid.uuid4().hex[:6]}"
            task_id = f"task_{uuid.uuid4().hex[:12]}"
            now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
            session["messages"].append({
                "role": "user",
                "text": prompt_clean,
                "baseCandidateId": base_candidate_id,
                "device": device_name,
                "createdAt": now_iso,
            })
            session["activeTaskId"] = task_id
            self._save_session(session)

            task = {
                "ok": True,
                "taskId": task_id,
                "sessionId": session["sessionId"],
                "workId": work_id,
                "pageIndex": int(page_index),
                "candidateId": cand_id,
                "candidateNum": cand_num,
                "status": "queued",
                "startedMono": time.monotonic(),
                "elapsedSec": 0.0,
                "error": "",
                "model": self.image_model,
            }
            self._tasks[task_id] = task

        staged_out = self.staging_dir / f"{session['sessionId']}_{cand_id}.png"
        is_local = str(work_id).startswith("__local_ai__:")
        edit_size, ratio_phrase = _choose_edit_size(source_for_edit, is_local)
        full_prompt = (
            "保持原图整体构图、真实人物与场地信息、字体风格与版式层级不变，仅按以下要求精准自然局部修图"
            f"（{ratio_phrase}、自然实拍质感、无白线白边、无额外水印）："
            + prompt_clean
        )

        def _worker() -> None:
            with self._lock:
                self._tasks[task_id]["status"] = "running"
            try:
                self.edit_fn(
                    source_for_edit,
                    full_prompt,
                    staged_out,
                    extra_refs=extra_refs,
                    api_base=self.magpie_base,
                    model=self.image_model,
                    size=edit_size,
                )
                with Image.open(staged_out) as im:
                    w, h = im.size
                sha = _sha256_file(staged_out)
                cand_obj = {
                    "candidateId": cand_id,
                    "candidateNum": cand_num,
                    "stagingPath": str(staged_out),
                    "baseFile": active_image_path.name,
                    "baseCandidateId": base_candidate_id,
                    "prompt": prompt_clean,
                    "model": self.image_model,
                    "width": w,
                    "height": h,
                    "sha256": sha,
                    "createdAt": datetime.now().astimezone().isoformat(timespec="seconds"),
                }
                with self._lock:
                    sess = self.load_session(work_id, page_index, work_title=work_title, active_file=active_image_path.name)
                    sess["candidates"][cand_id] = cand_obj
                    sess["selectedCandidateId"] = cand_id
                    if sess.get("activeTaskId") == task_id:
                        sess["activeTaskId"] = None
                    sess["messages"].append({
                        "role": "assistant",
                        "candidateId": cand_id,
                        "candidateNum": cand_num,
                        "text": f"候选图 {cand_num} · {w}×{h} 已生成",
                        "model": self.image_model,
                        "createdAt": cand_obj["createdAt"],
                    })
                    self._save_session(sess)
                    t = self._tasks[task_id]
                    t["status"] = "done"
                    t["elapsedSec"] = round(time.monotonic() - t["startedMono"], 1)
                    t["candidate"] = {k: v for k, v in cand_obj.items() if k != "stagingPath"}
            except Exception as exc:
                err_msg = str(exc)
                if isinstance(exc, TimeoutError) or "timed out" in err_msg.lower():
                    err_msg = "Magpie 号池生图等待超时，请检查电脑 Magpie 号池是否正常登录后重试"
                with self._lock:
                    sess = self.load_session(work_id, page_index, work_title=work_title, active_file=active_image_path.name)
                    if sess.get("activeTaskId") == task_id:
                        sess["activeTaskId"] = None
                    sess["messages"].append({
                        "role": "error",
                        "text": f"生成失败：{err_msg}",
                        "createdAt": datetime.now().astimezone().isoformat(timespec="seconds"),
                    })
                    self._save_session(sess)
                    t = self._tasks[task_id]
                    t["status"] = "error"
                    t["error"] = err_msg
                    t["elapsedSec"] = round(time.monotonic() - t["startedMono"], 1)

        threading.Thread(target=_worker, daemon=True).start()
        return self.get_task_status(task_id)

    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            t = self._tasks.get(task_id)
            if not t:
                return None
            out = dict(t)
            if out["status"] in ("queued", "running"):
                out["elapsedSec"] = round(time.monotonic() - out["startedMono"], 1)
            out.pop("startedMono", None)
            return out

    def get_candidate_path(self, session_id: str, candidate_id: str) -> Optional[Path]:
        with self._lock:
            sp = self._session_path(session_id)
            if not sp.is_file():
                return None
            sess = json.loads(sp.read_text(encoding="utf-8"))
            cand = (sess.get("candidates") or {}).get(candidate_id)
            if not cand:
                return None
            p = Path(cand["stagingPath"])
            return p if p.is_file() else None

    def confirm_candidate(
        self,
        *,
        work_id: str,
        page_index: int,
        candidate_id: str,
        active_image_path: Path,
        expected_base_file: str = "",
        device_name: str = "",
    ) -> Dict[str, Any]:
        """Atomically promote staged candidate to official formal file `<baseStem>（修改版N）.<ext>` with backup."""
        with self._lock:
            sess = self.load_session(work_id, page_index, active_file=active_image_path.name)
            cand = (sess.get("candidates") or {}).get(candidate_id)
            if not cand:
                raise FileNotFoundError("找不到选中的候选图，可能已过期")
            staged_p = Path(cand["stagingPath"])
            if not staged_p.is_file():
                raise FileNotFoundError("候选图临时文件丢失")
            if expected_base_file and Path(expected_base_file).name != active_image_path.name:
                raise RuntimeError(f"conflict: 当前正式图已变更为 {active_image_path.name}，请刷新后重试")
            if not active_image_path.is_file():
                raise FileNotFoundError("正式图片文件已移动或不存在")

            # Verify staged image integrity before overwriting official work
            with Image.open(staged_p) as im:
                im.verify()

            work_dir = active_image_path.parent
            new_name, new_rev = next_revision_filename(active_image_path.name, sess.get("revision", 0))
            new_path = work_dir / new_name
            while new_path.exists() and new_path != active_image_path:
                new_name, new_rev = next_revision_filename(new_name, new_rev)
                new_path = work_dir / new_name

            history_dir = work_dir / "_ai_edit_history"
            history_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = history_dir / f"{active_image_path.stem}.{stamp}{active_image_path.suffix}"
            shutil.copy2(active_image_path, backup_path)

            tmp_target = work_dir / f".tmp_{uuid.uuid4().hex}_{new_name}"
            shutil.copy2(staged_p, tmp_target)
            tmp_target.replace(new_path)
            if active_image_path != new_path and active_image_path.is_file():
                active_image_path.unlink()

            new_sha = _sha256_file(new_path)
            # Update work metadata.json / manifest.json page references non-destructively
            for mf_name in ("metadata.json", "manifest.json"):
                mf_p = work_dir / mf_name
                if not mf_p.is_file():
                    continue
                try:
                    mdata = json.loads(mf_p.read_text(encoding="utf-8", errors="ignore"))
                    if not isinstance(mdata, dict):
                        continue
                    pm = mdata.get("pageMap")
                    if isinstance(pm, list):
                        for row in pm:
                            if isinstance(row, dict) and Path(str(row.get("outputImage") or "")).name == active_image_path.name:
                                row["outputImage"] = new_name
                    imgs_list = mdata.get("images")
                    if isinstance(imgs_list, list):
                        for idx_im, item_im in enumerate(imgs_list):
                            if isinstance(item_im, dict):
                                if Path(str(item_im.get("filename") or "")).name == active_image_path.name:
                                    item_im["filename"] = new_name
                            elif isinstance(item_im, str):
                                if Path(item_im).name == active_image_path.name:
                                    parent_rel = item_im.rsplit("/", 1)[0] if "/" in item_im else ""
                                    imgs_list[idx_im] = f"{parent_rel}/{new_name}" if parent_rel else new_name
                    can_out = (mdata.get("canonical") or {}).get("outputs") if isinstance(mdata.get("canonical"), dict) else None
                    if isinstance(can_out, list):
                        for row in can_out:
                            if isinstance(row, dict) and Path(str(row.get("filename") or "")).name == active_image_path.name:
                                row["filename"] = new_name
                                row["sha256"] = new_sha
                    hist_list = mdata.setdefault("aiEditHistory", [])
                    if isinstance(hist_list, list):
                        hist_list.append({
                            "pageIndex": int(page_index),
                            "oldFile": active_image_path.name,
                            "newFile": new_name,
                            "revision": new_rev,
                            "backupFile": str(backup_path.relative_to(work_dir)),
                            "model": cand.get("model", self.image_model),
                            "prompt": cand.get("prompt", ""),
                            "device": device_name,
                            "sha256": new_sha,
                            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
                        })
                    mf_p.write_text(json.dumps(mdata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                except Exception:
                    pass

            sess["activeFile"] = new_name
            sess["revision"] = new_rev
            sess["revisionLabel"] = f"正式修改版{new_rev}"
            sess["selectedCandidateId"] = None
            sess["messages"].append({
                "role": "system",
                "text": f"已确认替换：P{page_index} → {new_name}（正式修改版{new_rev}）",
                "createdAt": datetime.now().astimezone().isoformat(timespec="seconds"),
            })
            self._save_session(sess)
            return {
                "ok": True,
                "workId": work_id,
                "pageIndex": int(page_index),
                "oldFile": active_image_path.name,
                "newFile": new_name,
                "revision": new_rev,
                "revisionLabel": f"正式修改版{new_rev}",
                "sha256": new_sha,
                "backupRelPath": str(backup_path.relative_to(work_dir)),
            }
