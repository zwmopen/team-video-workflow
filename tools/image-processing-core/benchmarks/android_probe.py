"""Sample app PSS and device temperature without changing phone settings."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True, help="Already connected adb device")
    parser.add_argument("--seconds", type=int, default=90)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("seconds must be positive")

    def shell(*command):
        return subprocess.check_output(["adb", "-s", args.serial, "shell", *command],
                                       text=True, timeout=8, errors="replace")

    def get_number(pattern, text):
        found = re.search(pattern, text, re.MULTILINE)
        return int(found.group(1)) if found else None

    samples = []
    started = time.monotonic()
    while time.monotonic() - started <= args.seconds:
        mem = shell("dumpsys", "meminfo", "com.zwm.gallery")
        battery = shell("dumpsys", "battery")
        thermal = shell("dumpsys", "thermalservice")
        samples.append({
            "elapsedMs": round((time.monotonic() - started) * 1000),
            "pssKib": get_number(r"TOTAL PSS:\s+(\d+)", mem),
            "batteryPercent": get_number(r"^\s+level:\s+(\d+)", battery),
            "batteryTempTenthsC": get_number(r"^\s+temperature:\s+(-?\d+)", battery),
            "thermalStatus": get_number(r"Thermal Status:\s+(\d+)", thermal),
        })
        time.sleep(1)

    valid = [sample["pssKib"] for sample in samples if sample["pssKib"] is not None]
    report = {
        "app": "com.zwm.gallery",
        "model": shell("getprop", "ro.product.model").strip(),
        "android": shell("getprop", "ro.build.version.release").strip(),
        "peakPssBytes": max(valid) * 1024 if valid else None,
        "samples": samples,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(samples)} samples. Peak PSS: {report['peakPssBytes']} bytes.")


if __name__ == "__main__":
    main()
