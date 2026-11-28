import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageCms, ImageOps, PngImagePlugin
from PIL.TiffImagePlugin import IFDRational


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    executable = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / "测试.png"
        fixture = Image.new("RGBA", (32, 24))
        fixture.putdata([(x * 7, y * 9, (x + y) * 3, (y * 17 + x) % 256 or 1)
                         for y in range(24) for x in range(32)])
        exif = Image.Exif()
        exif[274] = 6
        fixture.save(source, exif=exif)
        original = checksum(source)
        recipe = root / "preset.json"

        def run(name, format_name, options, expected=0):
            recipe.write_text(json.dumps({
                "pipelineVersion": "1.0.0", "presetSchemaVersion": 1, "seed": 188,
                "format": format_name, "metadata": "strip", "operators": [],
                **options,
            }), encoding="utf-8")
            output = root / name
            result = subprocess.run([str(executable), "--preset", str(recipe), "--output", str(output), str(source)],
                                    capture_output=True)
            assert result.returncode == expected, result.stderr.decode(errors="replace")
            record = json.loads((output / "image-processing-manifest.json").read_text(encoding="utf-8"))["files"][0]
            assert checksum(source) == original
            if expected:
                assert record["status"] == "failed"
                assert len(list(output.iterdir())) == 1
                return None
            image = output / record["output"]
            assert record["sourceSha256"] == original and record["outputSha256"] == checksum(image)
            return image

        png = run("png", "png", {})
        with Image.open(png) as output, Image.open(source) as reference:
            assert output.size == (24, 32)
            assert output.getchannel("A").tobytes() == ImageOps.exif_transpose(reference).getchannel("A").tobytes()
            assert output.getexif().get(274) in (None, 1)
        webp = run("webp", "webp", {"quality": 100})
        with Image.open(webp) as output, Image.open(png) as reference:
            assert output.getchannel("A").tobytes() == reference.getchannel("A").tobytes()
        run("reject-alpha", "jpeg", {}, expected=1)

        rgb = fixture.convert("RGB")
        source = root / "camera-location.jpeg"
        camera = Image.Exif()
        camera[271] = "Fixture Camera"
        camera[34853] = {1: "N", 2: (IFDRational(30), IFDRational(32), IFDRational(10)),
                         3: "E", 4: (IFDRational(120), IFDRational(9), IFDRational(20))}
        rgb.save(source, exif=camera)
        original = checksum(source)
        with_location = run("with-location", "png", {"metadata": "preserve", "preserveSourceLocation": True})
        without_location = run("without-location", "png", {"metadata": "preserve"})
        with Image.open(with_location) as output, Image.open(without_location) as no_location:
            assert output.getexif()[271] == "Fixture Camera"
            assert output.getexif().get_ifd(34853)[2] == (30, 32, 10)
            assert output.getexif().get_ifd(34853)[4] == (120, 9, 20)
            assert not no_location.getexif().get_ifd(34853)
        source = root / "content-credentials.png"
        chunks = PngImagePlugin.PngInfo()
        chunks.add(b"caBX", b"synthetic container marker for stripping test")
        rgb.save(source, pnginfo=chunks)
        original = checksum(source)
        assert b"caBX" in source.read_bytes()
        unsigned = run("stripped-credentials", "png", {"metadata": "preserve"})
        assert b"caBX" not in unsigned.read_bytes()
        manifest = json.loads((root / "stripped-credentials" / "image-processing-manifest.json").read_text())
        assert manifest["files"][0]["sourceContainedC2pa"]

        source = root / "profile.png"
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        rgb.save(source, icc_profile=srgb)
        original = checksum(source)
        stripped = run("stripped-profile", "png", {})
        with Image.open(stripped) as output:
            assert "icc_profile" not in output.info
            assert output.convert("RGB").tobytes() == rgb.tobytes()
        source = root / "camera.png"
        rgb.save(source)
        original = checksum(source)
        settings = {"metadata": "preserve", "regenerateThumbnail": True, "jpegRounds": 2,
                    "jpeg": {"sampling": "444", "lumaQuantization": [23] * 64},
                    "operators": [{"id": "sensor", "amount": 10}, {"id": "luma_frequency", "gain": 12}]}
        jpeg = run("jpeg", "jpeg", settings)
        repeated = run("repeated", "jpeg", settings)
        assert checksum(jpeg) == checksum(repeated)
        with Image.open(jpeg) as output:
            assert output.quantization[0] == [23] * 64
            assert output.layer[0][1:3] == (1, 1)
            assert output.size == rgb.size

        collision = subprocess.run([str(executable), "--preset", str(recipe), "--output", str(root / "jpeg"), str(source)],
                                   capture_output=True)
        assert collision.returncode == 2 and checksum(jpeg) == checksum(repeated)

        source = root / "operator-fixture.png"
        reference = Image.new("RGB", (64, 48))
        reference.putdata([(36 + 125 * (x // 2 % 2), 45 + 110 * (y // 3 % 2), 52 + (x * y) % 180)
                           for y in range(48) for x in range(64)])
        reference.save(source)
        original = checksum(source)
        stages = [
            {"id": "exposure", "amount": 8}, {"id": "white_balance", "red": 104, "blue": 96},
            {"id": "crf", "amount": 12}, {"id": "texture", "amount": 12},
            {"id": "edges", "amount": 12}, {"id": "denoise", "amount": 12},
            {"id": "sharpen", "amount": 12}, {"id": "sensor", "readNoise": 8},
            {"id": "vignette", "amount": 12}, {"id": "lens", "radial": 5, "dispersion": 3},
            {"id": "luma_frequency", "gain": 8},
        ]
        for stage in stages:
            output = run(stage["id"], "png", {"pipelineVersion": "1.1.0", "strength": 45, "operators": [stage]})
            with Image.open(output) as image:
                assert ImageChops.difference(reference, image.convert("RGB")).getbbox(), stage["id"]
        output = run("zero-strength", "png", {"pipelineVersion": "1.1.0", "strength": 0, "operators": stages})
        with Image.open(output) as image:
            assert image.convert("RGB").tobytes() == reference.tobytes()
    print("PASS: three formats, all 11 mobile operators, zero strength, original metadata and SHA-256")


if __name__ == "__main__":
    main()
