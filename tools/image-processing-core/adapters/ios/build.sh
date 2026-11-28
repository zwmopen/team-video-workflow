#!/bin/bash
set -euo pipefail

core="$(cd "$(dirname "$0")/../.." && pwd)"
destination="$1"
sdk="$2"
arch="$3"
build="$destination/$sdk-$arch"
cmake -S "$core" -B "$build" -G Ninja \
    -DIPC_BUILD_CLI=OFF -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=iOS \
    -DCMAKE_SYSTEM_PROCESSOR="$arch" \
    -DCMAKE_OSX_SYSROOT="$sdk" -DCMAKE_OSX_ARCHITECTURES="$arch" \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=12.0
cmake --build "$build" --target image_processing_core
libraries=()
while IFS= read -r library; do libraries+=("$library"); done < <(
    find "$build" -type f \( -name libimage_processing_core.a -o -name libjpeg.a \
        -o -name libpng16.a -o -name libz.a -o -name libwebp.a \
        -o -name libsharpyuv.a -o -name libipc_lcms.a \) | sort
)
if [ "${#libraries[@]}" -lt 7 ]; then
    echo "Expected core and codec static libraries in $build" >&2
    exit 1
fi
xcrun libtool -static -o "$destination/libimage_processing_core_$sdk.a" "${libraries[@]}"
