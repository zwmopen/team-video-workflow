"""Exercise the actual CLI using deterministic generated photo-like input."""
import argparse
import hashlib
import json
import math
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
import psutil
from PIL import Image, ImageOps
from skimage.metrics import structural_similarity


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixtures(root, width, height, count):
    x = np.arange(width, dtype=np.uint32)[None, :]
    y = np.arange(height, dtype=np.uint32)[:, None]
    files = []
    for index in range(count):
        frame = np.stack([
            (x // 8 + y // 16 + index) % 256,
            (x // 16 + y // 8 + index * 3) % 256,
            (x // 10 + y // 10 + index * 5 + (x // 64 % 2) * 40) % 256,
        ], axis=2).astype(np.uint8)
        path = root / f'fixture-{index:03d}.jpg'
        Image.fromarray(frame).save(path, quality=96)
        files.append(path)
    return files


def run(cli, preset, directory, inputs):
    command = [str(cli), '--preset', str(preset), '--output', str(directory), *map(str, inputs)]
    started = time.perf_counter()
    with subprocess.Popen(command) as process:
        sample = psutil.Process(process.pid)
        peak = 0
        while process.poll() is None:
            try:
                memory = sample.memory_info()
                peak = max(peak, getattr(memory, 'peak_wset', memory.rss))
            except psutil.NoSuchProcess:
                break
            time.sleep(0.02)
        if process.wait() != 0:
            raise RuntimeError(f'CLI exited {process.returncode}')
    elapsed = time.perf_counter() - started
    result = json.loads((directory / 'image-processing-manifest.json').read_text(encoding='utf-8'))
    return result, elapsed, peak


def quality(before, after):
    with Image.open(before) as source, Image.open(after) as derived:
        expected = np.asarray(ImageOps.exif_transpose(source).convert('RGB'))
        actual = np.asarray(ImageOps.exif_transpose(derived).convert('RGB'))
        mse = float(np.mean(np.square(expected.astype(np.float32) - actual.astype(np.float32))))
        return {
            'ssim': float(structural_similarity(expected, actual, channel_axis=2, data_range=255)),
            'psnrDb': 10 * math.log10(255 * 255 / mse) if mse else None,
            'losslessPixels': mse == 0,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cli', type=Path)
    parser.add_argument('preset', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--count', type=int, default=100)
    parser.add_argument('--width', type=int, default=4000)
    parser.add_argument('--height', type=int, default=3000)
    args = parser.parse_args()
    if args.count <= 0 or min(args.width, args.height) < 7:
        parser.error('count must be positive and each dimension must be at least seven')
    with tempfile.TemporaryDirectory(prefix='ipc-bench-') as temporary:
        root = Path(temporary)
        inputs = fixtures(root, args.width, args.height, args.count)
        original = [digest(path) for path in inputs]
        single, single_seconds, single_peak = run(args.cli.absolute(), args.preset.absolute(), root / 'one', inputs[:1])
        batch, batch_seconds, peak = run(args.cli.absolute(), args.preset.absolute(), root / 'batch', inputs)
        assert [digest(path) for path in inputs] == original, 'source files changed'
        assert batch['files'][0]['outputSha256'] == single['files'][0]['outputSha256'], 'output differs between requests'
        for row, source_hash in zip(batch['files'], original, strict=True):
            assert row['status'] == 'ok' and row['sourceSha256'] == source_hash
            assert digest(root / 'batch' / row['output']) == row['outputSha256']
        times = sorted(row['elapsedMs'] for row in batch['files'])
        report = {
            'input': {'generator': 'deterministic RGB gradients', 'width': args.width,
                      'height': args.height, 'count': args.count},
            'cliBytes': args.cli.stat().st_size,
            'cliSha256': digest(args.cli),
            'presetSha256': batch['files'][0]['presetSha256'],
            'singleSeconds': single_seconds,
            'batchSeconds': batch_seconds,
            'singlePeakWorkingSetBytes': single_peak,
            'batchPeakWorkingSetBytes': peak,
            'perImageMedianMs': statistics.median(times),
            'perImageP95Ms': times[math.ceil(len(times) * .95) - 1],
            'qualityFirstImage': quality(inputs[0], root / 'batch' / batch['files'][0]['output']),
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
