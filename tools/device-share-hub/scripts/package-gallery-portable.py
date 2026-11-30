"""Build the Windows source and portable ZIPs from an explicit file list."""
import argparse
import hashlib
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile, ZIP_DEFLATED


SCRIPTS = Path(__file__).resolve().parent
SOURCE = (
    "gallery_desktop.py", "gallery_resources.py", "gallery_settings.py",
    "online_gallery_service.py", "cross_shelf_linker.py", "motion_photo.py",
    "remote_catalog_bridge.py", "catalog_direct.py", "phone_sync.py",
    "live_studio.html", "share.html", "gallery-runtime-requirements.txt",
    "package-gallery-portable.py",
)
RUNTIME = (
    "python.exe", "pythonw.exe", "python3.dll", "python311.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt",
)


def archive(root, target, omit_runtime=False):
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=6) as package:
        for path in sorted(root.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            name = path.relative_to(root)
            if not (omit_runtime and name.parts[0] == "runtime"):
                package.write(path, f"OnlineGallery/{name.as_posix()}")
    with target.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    target.with_suffix(".sha256.txt").write_text(f"{digest}  {target.name}\n", encoding="ascii")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--guide", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "win32" or sys.version_info[:2] != (3, 11) or sys.maxsize <= 2**32:
        raise SystemExit("Use native Windows x64 CPython 3.11 in a clean virtual environment")
    args.output.mkdir(parents=True, exist_ok=True)
    root = args.workspace / "OnlineGallery"
    src = root / "src"
    src.mkdir(parents=True)
    for name in SOURCE:
        shutil.copy2(SCRIPTS / name, src / name)
    launcher = SCRIPTS / "Start-OnlineGallery.cmd"
    if not launcher.is_file():
        launcher = SCRIPTS.parent / launcher.name
    shutil.copy2(launcher, root)
    shutil.copy2(args.guide, root / "使用与交接说明.md")
    base = Path(sys.base_prefix)
    runtime = root / "runtime"
    runtime.mkdir()
    for name in RUNTIME:
        shutil.copy2(base / name, runtime / name)
    ignore = shutil.ignore_patterns("site-packages", "__pycache__", "*.pyc", "test", "tests", "idlelib", "ensurepip")
    for name in ("Lib", "DLLs", "tcl"):
        shutil.copytree(base / name, runtime / name, ignore=ignore)
    site = Path(sys.prefix) / "Lib" / "site-packages"
    target = runtime / "Lib" / "site-packages"
    target.mkdir()
    patterns = ("PIL", "pillow-*.dist-info", "psutil", "psutil-*.dist-info",
                "cryptography", "cryptography-*.dist-info", "websocket", "websocket_client-*.dist-info",
                "_cffi_backend*.pyd", "cffi", "cffi-*.dist-info", "pycparser", "pycparser-*.dist-info",
                "pywin32-*.dist-info", "pywin32.pth", "pywin32_bootstrap.py", "win32", "win32com",
                "win32comext", "pythonwin", "pywin32_system32")
    for pattern in patterns:
        for path in site.glob(pattern):
            if path.is_dir():
                shutil.copytree(path, target / path.name, ignore=ignore)
            else:
                shutil.copy2(path, target)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(src))
    from gallery_settings import VERSION
    basename = f"OnlineGallery-{VERSION}"
    archive(root, args.output / (basename + "-Source.zip"), omit_runtime=True)
    archive(root, args.output / (basename + "-Windows-x64-Portable.zip"))


if __name__ == "__main__":
    main()
