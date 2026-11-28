#include "color.hpp"

namespace ipc {

ColorProfile::ColorProfile(const std::vector<std::uint8_t>& profile) {
    if (profile.empty()) return;
    original_ = cmsOpenProfileFromMem(profile.data(), static_cast<cmsUInt32Number>(profile.size()));
    if (!original_ || cmsGetColorSpace(original_) != cmsSigRgbData) {
        if (original_) cmsCloseProfile(original_);
        throw std::invalid_argument("unsupported or invalid ICC RGB profile");
    }
    srgb_ = cmsCreate_sRGBProfile();
    if (!srgb_) {
        cmsCloseProfile(original_);
        throw std::runtime_error("could not initialize sRGB color conversion");
    }
}

ColorProfile::~ColorProfile() {
    if (original_) cmsCloseProfile(original_);
    if (srgb_) cmsCloseProfile(srgb_);
}

void ColorProfile::convert(Image& image, bool to_srgb, const Deadline& deadline) const {
    if (!original_) return;
    const auto transform = cmsCreateTransform(to_srgb ? original_ : srgb_, TYPE_RGBA_8,
        to_srgb ? srgb_ : original_, TYPE_RGBA_8, INTENT_RELATIVE_COLORIMETRIC,
        cmsFLAGS_COPY_ALPHA | cmsFLAGS_NOOPTIMIZE | cmsFLAGS_NOCACHE);
    if (!transform) throw std::invalid_argument("ICC color conversion is unavailable");
    try {
        for (std::uint32_t y = 0; y < image.height; ++y) {
            deadline.check();
            auto* row = image.rgba.data() + static_cast<std::size_t>(y) * image.width * 4;
            cmsDoTransform(transform, row, row, image.width);
        }
    } catch (...) {
        cmsDeleteTransform(transform);
        throw;
    }
    cmsDeleteTransform(transform);
}

}
