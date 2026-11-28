#pragma once

#include <cstdint>
#include <vector>

namespace ipc {

enum class MetadataPolicy {
    preserve,
    strip,
};

struct Metadata {
    uint16_t orientation = 1;
    bool has_c2pa = false;
    bool has_additional_images = false;
    bool has_extended_xmp = false;
    std::vector<uint8_t> exif;
    std::vector<uint8_t> xmp;
    std::vector<uint8_t> iptc;
    std::vector<uint8_t> icc;
    std::vector<uint8_t> thumbnail;
};

Metadata read_metadata(const std::vector<uint8_t>& bytes);

// The caller must apply source orientation to the pixels before encoding.
// An optional new JPEG thumbnail must be a clean, normalized derivative.
std::vector<uint8_t> write_metadata(
    const std::vector<uint8_t>& encoded,
    const Metadata& source,
    MetadataPolicy policy,
    const std::vector<uint8_t>& new_thumbnail = {},
    bool preserve_source_location = false);

} // namespace ipc
