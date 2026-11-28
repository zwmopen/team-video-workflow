# Image Processing Core

The C++17 library exposes the same C API to the Windows CLI, Android JNI and iOS Swift. Exports are generated offline. Source files are opened read-only.

```powershell
cmake -S tools/image-processing-core -B image-build -A x64
cmake --build image-build --config Release --target image-process
image-build/Release/image-process.exe --preset tools/image-processing-core/presets/natural-detail.json --output export .\photo.jpg
```

Pass multiple input paths to process a batch. Use a fresh output directory on a filesystem with hard-link support. The output manifest records source and derived SHA-256, seed, pipeline and schema versions, and each item's outcome. Exit 1 indicates one or more failed images. Exit 2 indicates a batch or invocation error. Existing output paths are never replaced.

This development candidate supports JPEG, PNG and WebP. Alpha is preserved where the output supports it. JPEG output with non-opaque alpha, animated/multi-image input, and stripping embedded ICC without a color conversion provider return an explicit error. Metadata rewriting covers compatible EXIF, XMP, IPTC and ICC fields and does not carry forward invalid content credentials. HEIC, ICC conversion, full metadata mapping and device templates require further work.

The Windows benchmark requires Python 3.11+, Pillow, numpy, psutil and scikit-image. It generates its own input images and verifies the derived and source digests.

```powershell
python tools/image-processing-core/benchmarks/benchmark.py image-build/Release/image-process.exe tools/image-processing-core/presets/natural-detail.json --report benchmark.json
```

For a local iOS build, execute `adapters/ios/build.sh` for the device or simulator SDK before building the XcodeGen project. The CI workflow builds both libraries. The Android project uses NDK 27.2.12479018 and CMake 3.22.1.
