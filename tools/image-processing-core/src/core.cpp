#include "image_processing_core.h"
#include "metadata.hpp"
#include "pipeline.hpp"
#include "digest.hpp"
#include "color.hpp"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <memory>

namespace {

using namespace ipc;
constexpr char current_pipeline_version[] = "1.1.0";
constexpr std::uint64_t max_input_bytes = 64ULL * 1024 * 1024;
constexpr std::uint64_t max_preset_bytes = 64ULL * 1024;

template<class Char>
Char* duplicate(const Char* input, std::size_t count) {
    auto* ptr = static_cast<Char*>(std::malloc(count));
    if (!ptr) throw std::bad_alloc();
    std::memcpy(ptr, input, count);
    return ptr;
}

std::uint64_t unsigned_value(const Json& object, const char* key,
                             std::uint64_t fallback, std::uint64_t low, std::uint64_t high) {
    if (!object.contains(key)) return fallback;
    const auto& value = object.at(key);
    if (!value.is_number_unsigned() || value.get<std::uint64_t>() < low || value.get<std::uint64_t>() > high) {
        throw std::invalid_argument(std::string(key) + " out of range");
    }
    return value.get<std::uint64_t>();
}

void quant_table(const Json& options, const char* key, std::array<unsigned, 64>& output) {
    if (!options.contains(key)) return;
    const auto& table = options.at(key);
    if (!table.is_array() || table.size() != 64) throw std::invalid_argument("invalid JPEG quantization table");
    for (std::size_t i = 0; i < 64; ++i) {
        if (!table[i].is_number_unsigned() || table[i].get<std::uint64_t>() < 1 ||
            table[i].get<std::uint64_t>() > 255) throw std::invalid_argument("JPEG quantization values must be 1–255");
        output[i] = table[i].get<unsigned>();
    }
}

JpegOptions jpeg_options(const Json& value) {
    if (!value.is_object()) throw std::invalid_argument("jpeg settings must be an object");
    JpegOptions options;
    const auto sampling = value.value("sampling", std::string("420"));
    if (sampling == "444") options.sampling = JpegOptions::Sampling::yuv444;
    else if (sampling == "422") options.sampling = JpegOptions::Sampling::yuv422;
    else if (sampling != "420") throw std::invalid_argument("JPEG sampling must be 444, 422 or 420");
    quant_table(value, "lumaQuantization", options.luma);
    quant_table(value, "chromaQuantization", options.chroma);
    return options;
}

ipc_status error(ipc_result* result, ipc_status status, const char* message) noexcept {
    ipc_release_result(result);
    try { result->error = duplicate(message, std::strlen(message) + 1); } catch (...) {}
    return status;
}

}

extern "C" uint32_t ipc_abi_version(void) { return IPC_ABI_VERSION; }

extern "C" void ipc_release_result(ipc_result* result) {
    if (!result) return;
    std::free(result->data);
    std::free(result->manifest_json);
    std::free(result->error);
    *result = {};
}

extern "C" ipc_status ipc_process(const uint8_t* input, size_t size, const char* preset_json,
                                    const ipc_limits* requested, ipc_result* result) {
    if (!result) return IPC_INVALID_ARGUMENT;
    *result = {};
    try {
        if (!input || !size || size > max_input_bytes || !preset_json) {
            throw std::invalid_argument("missing image or preset, or image exceeds input byte limit");
        }
        std::size_t length = 0;
        while (length <= max_preset_bytes && preset_json[length]) ++length;
        if (length > max_preset_bytes) throw std::invalid_argument("preset exceeds byte limit");
        auto preset = Json::parse(preset_json, preset_json + length);
        const auto pipeline_version = preset.is_object() ? preset.value("pipelineVersion", std::string{}) : "";
        if ((pipeline_version != current_pipeline_version && pipeline_version != "1.0.0") ||
            unsigned_value(preset, "presetSchemaVersion", 0, 1, 1) != 1 ||
            !preset.contains("seed") || !preset.at("seed").is_number_unsigned() ||
            !preset.contains("operators") || !preset.at("operators").is_array() ||
            preset.at("operators").size() > 32) {
            throw std::invalid_argument("invalid pipeline version, schema version, seed, or operator list");
        }
        const auto format = preset.value("format", std::string("png"));
        if (format != "jpeg" && format != "png" && format != "webp") {
            throw std::invalid_argument("output format provider is unavailable");
        }
        const auto policy = preset.value("metadata", std::string("preserve"));
        const auto preserve_source_location = preset.value("preserveSourceLocation", false);
        if (policy != "strip" && policy != "preserve") throw std::invalid_argument("unsupported metadata policy");
        const auto quality = static_cast<int>(unsigned_value(preset, "quality", 95, 1, 100));
        const auto rounds = unsigned_value(preset, "jpegRounds", 1, 1, 8);
        if (rounds > 1 && format != "jpeg") throw std::invalid_argument("jpegRounds requires JPEG output");
        const auto jpeg = jpeg_options(preset.value("jpeg", Json::object()));
        const bool rebuild_thumbnail = preset.value("regenerateThumbnail", false);
        if (rebuild_thumbnail && (format != "jpeg" || policy == "strip")) {
            throw std::invalid_argument("thumbnail regeneration requires JPEG with preserved metadata");
        }
        const auto limits = requested ? *requested : ipc_limits{8'000'000, 30'000, nullptr, nullptr};
        if (!limits.max_pixels || limits.max_pixels > 100'000'000 || !limits.timeout_ms) {
            throw std::invalid_argument("invalid processing limits");
        }
        const Deadline deadline(limits);
        deadline.check();
        const std::vector<std::uint8_t> source(input, input + size);
        const auto metadata = read_metadata(source);
        if (metadata.has_additional_images) throw std::invalid_argument("multi-image or animated input is unsupported");
        const ColorProfile color(metadata.icc);
        deadline.check();
        const auto checkpoint = [&deadline] { deadline.check(); };
        auto image = decode(source, limits.max_pixels, checkpoint);
        orient(image, metadata.orientation, deadline);
        color.convert(image, true, deadline);
        apply_operators(image, preset, deadline);
        if (policy == "preserve") color.convert(image, false, deadline);

        std::vector<std::uint8_t> encoded;
        for (std::uint64_t round = 0; round < rounds; ++round) {
            deadline.check();
            encoded = encode(image, format, quality, jpeg, checkpoint);
            if (round + 1 < rounds) image = decode(encoded, limits.max_pixels, checkpoint);
        }
        deadline.check();
        std::vector<std::uint8_t> thumbnail;
        if (rebuild_thumbnail) {
            const auto longest = std::max(image.width, image.height);
            const auto width = static_cast<unsigned>(std::max<std::uint64_t>(
                1, std::uint64_t(image.width) * std::min(longest, 160u) / longest));
            const auto height = static_cast<unsigned>(std::max<std::uint64_t>(
                1, std::uint64_t(image.height) * std::min(longest, 160u) / longest));
            Image preview{width, height, std::vector<std::uint8_t>(std::size_t(width) * height * 4)};
            for (std::uint32_t y = 0; y < height; ++y) {
                deadline.check();
                for (std::uint32_t x = 0; x < width; ++x) {
                    const auto src = (static_cast<std::uint64_t>(y) * image.height / height * image.width
                        + static_cast<std::uint64_t>(x) * image.width / width) * 4;
                    std::copy_n(image.rgba.data() + src, 4, preview.rgba.data() + (std::size_t(y) * width + x) * 4);
                }
            }
            thumbnail = encode(preview, format, 80, JpegOptions{}, checkpoint);
        }
        encoded = write_metadata(encoded, metadata, policy == "strip" ? MetadataPolicy::strip : MetadataPolicy::preserve,
                                 thumbnail, preserve_source_location);
        deadline.check();
        const auto recipe = preset.dump();
        const Json manifest = {
            {"pipelineVersion", pipeline_version}, {"presetSchemaVersion", 1}, {"seed", preset.at("seed")},
            {"preset", preset}, {"presetSha256", sha256(reinterpret_cast<const std::uint8_t*>(recipe.data()), recipe.size())},
            {"sourceSha256", sha256(input, size)}, {"outputSha256", sha256(encoded.data(), encoded.size())},
            {"width", image.width}, {"height", image.height}, {"format", format},
            {"orientationApplied", metadata.orientation}, {"metadata", policy},
            {"sourceContainedC2pa", metadata.has_c2pa}, {"outputBytes", encoded.size()},
            {"outputColor", policy == "preserve" && !metadata.icc.empty() ? "embedded-icc" : "srgb"}
        };
        const auto json = manifest.dump();
        deadline.check();
        result->data = duplicate(encoded.data(), encoded.size());
        result->size = encoded.size();
        result->manifest_json = duplicate(json.c_str(), json.size() + 1);
        return IPC_OK;
    } catch (const Cancelled& e) {
        return error(result, IPC_CANCELLED, e.what());
    } catch (const TimedOut& e) {
        return error(result, IPC_TIMEOUT, e.what());
    } catch (const std::invalid_argument& e) {
        return error(result, IPC_INVALID_ARGUMENT, e.what());
    } catch (const Json::exception& e) {
        return error(result, IPC_INVALID_ARGUMENT, e.what());
    } catch (const std::exception& e) {
        return error(result, IPC_PROCESSING_ERROR, e.what());
    } catch (...) {
        return error(result, IPC_PROCESSING_ERROR, "unknown image processing error");
    }
}
