#pragma once

#include "pipeline.hpp"
#include <lcms2.h>

namespace ipc {

class ColorProfile {
public:
    explicit ColorProfile(const std::vector<std::uint8_t>& profile);
    ~ColorProfile();
    ColorProfile(const ColorProfile&) = delete;
    ColorProfile& operator=(const ColorProfile&) = delete;
    void convert(Image& image, bool to_srgb, const Deadline& deadline) const;
private:
    cmsHPROFILE original_ = nullptr;
    cmsHPROFILE srgb_ = nullptr;
};

}
