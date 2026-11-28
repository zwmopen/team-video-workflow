# Image Processing Core

The C++17 library exposes the same C API to the Windows CLI, Android JNI and iOS Swift. Exports are generated offline. Source files are opened read-only.

```powershell
cmake -S tools/image-processing-core -B image-build -A x64
cmake --build image-build --config Release --target image-process
image-build/Release/image-process.exe --preset tools/image-processing-core/presets/natural-detail.json --output export .\photo.jpg
```

Pass multiple input paths to process a batch. Use a fresh output directory on a filesystem with hard-link support. The output manifest records source and derived SHA-256, seed, pipeline and schema versions, and each item's outcome. Exit 1 indicates one or more failed images. Exit 2 indicates a batch or invocation error. Existing output paths are never replaced.

This development candidate supports JPEG, PNG and WebP. Alpha is preserved where the output supports it. JPEG output with non-opaque alpha and animated or multi-image input return explicit errors. RGB ICC inputs are converted into sRGB for processing. Preserve mode converts back to the source ICC. Strip mode exports sRGB and removes the profile. Metadata rewriting covers compatible EXIF, XMP, IPTC and ICC fields and removes invalid content credentials. HEIC, full metadata mapping and device templates require further work.

Run the optional offline Windows image workspace with `powershell -STA -File tools/image-processing-core/adapters/windows/ImageProcessing.ps1 -Cli image-build/Release/image-process.exe`. The extracted CI artifact locates its bundled CLI automatically. Select one or more files, preview the selected image with an optional temporary strength, compare original and processed views, inspect actual image details, or export the batch. Export always reads the full-resolution source. Temporary previews use PNG and are cleared when superseded or after the window closes. Copying a file places the original or verified export on the Windows clipboard for an explicit paste. Viewing uses Windows image support and shows an unavailable state for unsupported formats.

The Windows benchmark requires Python 3.11+, Pillow, numpy, psutil and scikit-image. It generates its own input images and verifies the derived and source digests.

```powershell
python tools/image-processing-core/benchmarks/benchmark.py image-build/Release/image-process.exe tools/image-processing-core/presets/natural-detail.json --report benchmark.json
```

For a local iOS build, execute `adapters/ios/build.sh` for the device or simulator SDK before building the XcodeGen project. The CI workflow builds both libraries. The Android project uses NDK 27.2.12479018 and CMake 3.22.1.

For mobile performance, first record an idle baseline and then a separate 100-image run with the same device, local files, preset, fixed display brightness and ambient conditions. Disable wireless radios where the measurement connection allows, and record charging state. Android can collect PSS, battery temperature, level and thermal state with `benchmarks/android_probe.py --serial DEVICE --report report.json`. On iPhone use Instruments Allocations/VM Tracker and Energy Log, capture the same processing interval and export the trace. Report the entire process peak separately from the idle baseline and identify any sample or package that cannot be measured. A temperature/power observation needs repeated loads and an idle control.
