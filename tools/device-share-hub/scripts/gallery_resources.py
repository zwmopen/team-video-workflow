"""Download the optional Windows x64 local renderer on explicit request."""
import hashlib
import os
import shutil
import tempfile
import urllib.request
import zipfile

from gallery_settings import engine_path

URL = ("https://files.pythonhosted.org/packages/2c/c6/"
       "fa760e12a2483469e2bf5058c5faff664acf66cadb4df2ad6205b016a73d/"
       "imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl")
SHA256 = "02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a"
LIMIT = 34_000_000


def install_engine(progress, cancel):
    target = engine_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target.parent).free < 150_000_000:
        raise OSError("至少需要 150 MB 剩余空间")
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        from pathlib import Path
        archive, executable = Path(work) / "engine.whl", Path(work) / "ffmpeg.exe"
        digest = hashlib.sha256()
        size = 0
        with urllib.request.urlopen(URL, timeout=15) as response, archive.open("wb") as out:
            total = int(response.headers.get("Content-Length", 0))
            while True:
                if cancel.is_set():
                    return False
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("资源包超出预期大小")
                digest.update(chunk)
                out.write(chunk)
                progress(size, total)
        if digest.hexdigest() != SHA256:
            raise ValueError("资源包校验失败")
        with zipfile.ZipFile(archive) as package:
            candidates = [item for item in package.infolist()
                          if item.filename.startswith("imageio_ffmpeg/binaries/")
                          and item.filename.endswith(".exe")]
            if len(candidates) != 1 or candidates[0].file_size > 100_000_000:
                raise ValueError("资源包内容无效")
            with package.open(candidates[0]) as source, executable.open("wb") as out:
                shutil.copyfileobj(source, out)
        if cancel.is_set():
            return False
        os.replace(executable, target)
        return True
