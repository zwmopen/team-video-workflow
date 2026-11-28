# Image processing dependencies

The core uses pinned archive checksums declared in CMake. The default build compiles the reference libraries into the product.

| Library | Use | Upstream license and notices |
| --- | --- | --- |
| libjpeg-turbo | JPEG codec and quantization tables | [IJG and BSD-style terms](https://github.com/libjpeg-turbo/libjpeg-turbo/blob/7b4993786d856cbccabfc0ed2f923ba000e326cc/LICENSE.md) |
| libpng | PNG codec | [PNG Reference Library license](https://github.com/pnggroup/libpng/blob/cd952f49f95bb27154ae77dbb103032d95f6e580/LICENSE) |
| zlib | PNG compression and metadata | [zlib license](https://github.com/madler/zlib/blob/dd9d5c2d62b52e8acb0e678de5768087eedce914/LICENSE) |
| libwebp | WebP codec | [BSD license and notices](https://github.com/webmproject/libwebp/blob/b7e29b9d75bd31422b00c2a446d49d7af06c328d/COPYING) · [patent grant](https://github.com/webmproject/libwebp/blob/b7e29b9d75bd31422b00c2a446d49d7af06c328d/PATENTS) |
| Little CMS | ICC color conversion | [MIT license](https://github.com/mm2/Little-CMS/blob/lcms2.17/LICENSE) |
| nlohmann/json | Shared preset and manifest JSON | [MIT license](https://github.com/nlohmann/json/blob/v3.11.3/LICENSE.MIT) |

The Windows candidate packages these upstream texts. Mobile release packaging also needs to carry the notices. HEIC is outside this dependency set while its reference codec and distribution conditions are evaluated.
