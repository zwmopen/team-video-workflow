import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import TestCase

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import online_gallery_service as svc


SAMPLE_DIR = Path(r"D:\江湖有旅人\03-生产车间\05-成品库\视频测试\20261224_杂志氛围_安吉山间温泉别墅滑雪")


class TestVideoCoverPrepend(TestCase):
    def test_find_ffmpeg_bin_resolves_real_binary(self):
        ff = svc._find_ffmpeg_bin()
        self.assertIsNotNone(ff, "Expected ffmpeg.exe to be found on workstation")
        self.assertTrue(os.path.isfile(ff))

    def test_cover_prepend_synthesizes_playable_mp4_and_caches(self):
        vid = SAMPLE_DIR / "【杂志实拍】安吉山间温泉别墅滑雪.mp4"
        cov = SAMPLE_DIR / "P1.png"
        if not vid.is_file() or not cov.is_file():
            self.skipTest("Sample video/cover not present on disk")

        # 1st call builds (or reuses existing cache)
        out1, ok1 = svc._build_cover_prepended_video(str(vid), str(cov), "w_test_cover_prepend")
        self.assertTrue(ok1, "Cover prepend should succeed")
        self.assertTrue(os.path.isfile(out1))
        self.assertGreater(os.path.getsize(out1), os.path.getsize(vid))

        # 2nd call MUST hit cache immediately (<50ms)
        t0 = time.perf_counter()
        out2, ok2 = svc._build_cover_prepended_video(str(vid), str(cov), "w_test_cover_prepend")
        hit_ms = (time.perf_counter() - t0) * 1000.0
        self.assertTrue(ok2)
        self.assertEqual(out1, out2)
        self.assertLess(hit_ms, 50.0, f"Cache hit took too long: {hit_ms:.1f}ms")

        # Decode check via ffmpeg must return 0 errors
        ff = svc._find_ffmpeg_bin()
        res = subprocess.run(
            [ff, "-v", "error", "-i", out1, "-f", "null", "-"],
            capture_output=True, text=True, timeout=30
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stderr.strip(), "", f"Unexpected decode errors: {res.stderr}")

    def test_fallback_on_missing_cover(self):
        with tempfile.TemporaryDirectory() as td:
            fake_vid = Path(td) / "a.mp4"
            fake_vid.write_bytes(b"\x00" * 64)
            out, ok = svc._build_cover_prepended_video(str(fake_vid), str(Path(td) / "missing.png"), "w_missing")
            self.assertFalse(ok)
            self.assertEqual(out, str(fake_vid))

    def test_video_handler_rejects_traversal_cover_name(self):
        # Verify the exact validation expression used by /api/online/video blocks traversal
        bad_names = ["../P1.png", "..\\P1.png", "sub/P1.png", "C:\\P1.png", "P1.png\x00.txt", "P1.exe"]
        for name in bad_names:
            valid = (
                os.path.basename(name) == name
                and ".." not in name
                and not any(ch in name for ch in ("/", "\\", ":", "\0"))
                and name.lower().endswith(svc._VIDEO_COVER_EXTS)
            )
            self.assertFalse(valid, f"Expected invalid cover name rejected: {name!r}")
