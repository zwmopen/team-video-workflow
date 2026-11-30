#!/usr/bin/env python3
"""Read-only APK/IPA/ZIP package audit. No extraction or installation.
Usage: python audit-package-size.py old.apk new.apk --output package-audit.json
Attribution is by archive member name, not by linked code; use controlled builds for causal differences.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import zipfile

def classify(name):
    n = name.lower()
    base = n.rsplit("/", 1)[-1]
    if "webrtc" in n or "libjingle" in n:
        return "webrtc_named"
    if "image_processing" in n or "image-processing" in n:
        return "image_processing_named"
    if "live-core" in n or "livecore" in n:
        return "live_named"
    if base.endswith(".dex"):
        return "dex_shared"
    if base.endswith(".so") or base.endswith(".dylib") or ".framework/" in n:
        return "other_native"
    if n.startswith(("res/", "assets/")) or base == "resources.arsc":
        return "resources_assets"
    if n.startswith("meta-inf/") or "_codesignature/" in n:
        return "signature_metadata"
    return "other_unattributed"

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def audit(path):
    record = {"file": str(path), "bytes": path.stat().st_size, "sha256": sha256(path)}
    if not zipfile.is_zipfile(path):
        record["note"] = "Not a ZIP archive; use PE/installer or platform-specific analysis."
        return record
    groups = collections.defaultdict(lambda: [0, 0, 0])
    abis = collections.defaultdict(lambda: [0, 0, 0])
    entries = []
    with zipfile.ZipFile(path) as z:
        for f in z.infolist():
            if f.is_dir():
                continue
            g = classify(f.filename)
            sizes = (f.compress_size, f.file_size, 1)
            for i, value in enumerate(sizes):
                groups[g][i] += value
            parts = f.filename.split("/")
            if len(parts) >= 3 and parts[0] == "lib":
                for i, value in enumerate(sizes):
                    abis[parts[1]][i] += value
            entries.append({"path": f.filename, "group": g, "compressed_bytes": f.compress_size,
                            "uncompressed_bytes": f.file_size})
    def summary(d):
        return {k: dict(zip(("compressed_bytes", "uncompressed_bytes", "entries"), v))
                for k, v in sorted(d.items(), key=lambda kv: -kv[1][0])}
    compressed = sum(e["compressed_bytes"] for e in entries)
    record.update({"archive_member_compressed_bytes": compressed,
                   "archive_overhead_bytes": record["bytes"] - compressed,
                   "archive_member_uncompressed_bytes": sum(e["uncompressed_bytes"] for e in entries),
                   "groups": summary(groups), "abi_breakdown_nonadditive": summary(abis),
                   "largest_members": sorted(entries, key=lambda e: -e["compressed_bytes"])[:50],
                   "note": "Groups sum to member bytes. ABI is a separate overlapping view. Static libraries, DEX and iOS executables require controlled build/link-map attribution."})
    return record

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packages", nargs="+", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    records = []
    for path in args.packages:
        try:
            records.append(audit(path))
        except (OSError, zipfile.BadZipFile, ValueError) as e:
            records.append({"file": str(path), "error": str(e)})
    result = json.dumps(records, ensure_ascii=False, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            f.write(result + "\n")
    else:
        print(result)
    return int(any("error" in r for r in records))

if __name__ == "__main__":
    raise SystemExit(main())
