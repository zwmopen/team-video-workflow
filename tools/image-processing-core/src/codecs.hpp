#pragma once

#include <array>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace ipc {

// Packed, straight RGBA samples in source channel order. Container metadata
// and EXIF orientation are handled separately from codec I/O.
struct Image {
    uint32_t width{};
    uint32_t height{};
    std::vector<uint8_t> rgba;
};

struct JpegOptions {
    enum class Sampling { yuv444, yuv422, yuv420 };

    Sampling sampling = Sampling::yuv420;
    // Values are in natural row-major 8x8 order. All zeros selects the
    // standard table for the requested quality.
    std::array<unsigned, 64> luma{};
    std::array<unsigned, 64> chroma{};
};

using CodecCheckpoint = std::function<void()>;

Image decode(const std::vector<uint8_t>& bytes, uint64_t max_pixels, const CodecCheckpoint& checkpoint = {});
std::vector<uint8_t> encode(const Image& image, const std::string& format, int quality);
std::vector<uint8_t> encode(const Image& image, const std::string& format, int quality,
                            const JpegOptions& jpeg, const CodecCheckpoint& checkpoint = {});

}  // namespace ipc
