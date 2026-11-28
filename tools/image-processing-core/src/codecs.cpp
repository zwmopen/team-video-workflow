#include "codecs.hpp"

#include <algorithm>
#include <csetjmp>
#include <cstdio>
#include <cstring>
#include <exception>
#include <limits>
#include <memory>
#include <stdexcept>
#include <utility>

#include <jpeglib.h>
#include <jerror.h>
#include <png.h>
#include <webp/decode.h>
#include <webp/encode.h>

namespace ipc {
namespace {

using Bytes = std::vector<uint8_t>;

void check_row(const CodecCheckpoint& checkpoint, uint32_t row) {
    if (checkpoint && row % 32 == 0) checkpoint();
}

size_t image_bytes(uint32_t width, uint32_t height, uint64_t max_pixels) {
    const auto pixels = static_cast<uint64_t>(width) * height;
    if (pixels == 0 || pixels > max_pixels || pixels > Bytes{}.max_size() / 4) {
        throw std::runtime_error("Image dimensions exceed the processing budget");
    }
    return static_cast<size_t>(pixels) * 4;
}

struct JpegError {
    jpeg_error_mgr callbacks{};
    std::jmp_buf jump;
    char message[JMSG_LENGTH_MAX]{};
};

void jpeg_fail(j_common_ptr codec) {
    auto* error = reinterpret_cast<JpegError*>(codec->err);
    codec->err->format_message(codec, error->message);
    std::longjmp(error->jump, 1);
}

void jpeg_message(j_common_ptr codec, int level) {
    if (level < 0) jpeg_fail(codec);
}

struct JpegReader {
    jpeg_decompress_struct codec{};
    JpegError error;
    Image image;
    Bytes row;

    ~JpegReader() {
        if (codec.mem) jpeg_destroy_decompress(&codec);
    }
};

Image decode_jpeg(const Bytes& bytes, uint64_t max_pixels, const CodecCheckpoint& checkpoint) {
    if (bytes.size() > std::numeric_limits<unsigned long>::max()) {
        throw std::runtime_error("JPEG input exceeds the codec size limit");
    }
    auto reader = std::make_unique<JpegReader>();
    auto& codec = reader->codec;
    auto& error = reader->error;
    codec.err = jpeg_std_error(&error.callbacks);
    codec.err->error_exit = jpeg_fail;
    codec.err->emit_message = jpeg_message;
    if (setjmp(error.jump)) throw std::runtime_error(error.message);

    jpeg_create_decompress(&codec);
    jpeg_mem_src(&codec, bytes.data(), static_cast<unsigned long>(bytes.size()));
    jpeg_read_header(&codec, TRUE);
    if (codec.data_precision != 8) throw std::runtime_error("Unsupported JPEG precision");
    const size_t size = image_bytes(codec.image_width, codec.image_height, max_pixels);
    if (codec.jpeg_color_space == JCS_CMYK || codec.jpeg_color_space == JCS_YCCK) {
        throw std::runtime_error("CMYK JPEG requires a CMYK color-profile conversion");
    }

    codec.out_color_space = JCS_RGB;
    codec.dct_method = JDCT_ISLOW;
    jpeg_start_decompress(&codec);
    auto& image = reader->image;
    image.width = codec.output_width;
    image.height = codec.output_height;
    image.rgba.resize(size);
    reader->row.resize(static_cast<size_t>(image.width) * 3);
    while (codec.output_scanline < codec.output_height) {
        check_row(checkpoint, codec.output_scanline);
        auto* output = image.rgba.data() + static_cast<size_t>(codec.output_scanline) * image.width * 4;
        auto* row = reader->row.data();
        if (jpeg_read_scanlines(&codec, &row, 1) != 1) jpeg_fail(reinterpret_cast<j_common_ptr>(&codec));
        for (uint32_t x = 0; x < image.width; ++x) {
            std::copy_n(row, 3, output);
            output[3] = 255;
            row += 3;
            output += 4;
        }
    }
    jpeg_finish_decompress(&codec);
    return std::move(image);
}

struct JpegWriter {
    jpeg_compress_struct codec{};
    JpegError error;
    Bytes row;
    struct {
        jpeg_destination_mgr callbacks{};
        std::array<JOCTET, 32 * 1024> buffer{};
    } destination;
    Bytes output;

    ~JpegWriter() {
        if (codec.mem) jpeg_destroy_compress(&codec);
    }
};

void reset_jpeg_destination(j_compress_ptr codec) {
    auto* writer = static_cast<JpegWriter*>(codec->client_data);
    codec->dest->next_output_byte = writer->destination.buffer.data();
    codec->dest->free_in_buffer = writer->destination.buffer.size();
}

void flush_jpeg_destination(j_compress_ptr codec) {
    auto* writer = static_cast<JpegWriter*>(codec->client_data);
    const auto& buffer = writer->destination.buffer;
    const auto used = buffer.size() - codec->dest->free_in_buffer;
    try {
        writer->output.insert(writer->output.end(), buffer.data(), buffer.data() + used);
        return;
    } catch (...) {
        // Invoke the libjpeg error callback after unwinding the exception.
    }
    ERREXIT(codec, JERR_OUT_OF_MEMORY);
}

boolean refill_jpeg_destination(j_compress_ptr codec) {
    flush_jpeg_destination(codec);
    reset_jpeg_destination(codec);
    return TRUE;
}

void set_quantization(jpeg_compress_struct& codec, int index, const std::array<unsigned, 64>& table) {
    if (std::all_of(table.begin(), table.end(), [](unsigned value) { return value == 0; })) return;
    if (std::any_of(table.begin(), table.end(), [](unsigned value) { return value == 0 || value > 255; })) {
        throw std::runtime_error("JPEG quantization entries must be within 1–255");
    }
    jpeg_add_quant_table(&codec, index, table.data(), 100, TRUE);
}

Bytes encode_jpeg(const Image& image, int quality, const JpegOptions& options,
                  const CodecCheckpoint& checkpoint) {
    if (image.width > JPEG_MAX_DIMENSION || image.height > JPEG_MAX_DIMENSION) {
        throw std::runtime_error("JPEG output exceeds the codec dimension limit");
    }
    for (size_t alpha = 3; alpha < image.rgba.size(); alpha += 4) {
        if (image.rgba[alpha] != 255) {
            throw std::runtime_error("JPEG requires opaque input or explicit alpha compositing");
        }
    }
    auto writer = std::make_unique<JpegWriter>();
    auto& codec = writer->codec;
    auto& error = writer->error;
    codec.err = jpeg_std_error(&error.callbacks);
    codec.err->error_exit = jpeg_fail;
    codec.err->emit_message = jpeg_message;
    if (setjmp(error.jump)) throw std::runtime_error(error.message);

    jpeg_create_compress(&codec);
    codec.client_data = writer.get();
    codec.dest = &writer->destination.callbacks;
    codec.dest->init_destination = reset_jpeg_destination;
    codec.dest->empty_output_buffer = refill_jpeg_destination;
    codec.dest->term_destination = flush_jpeg_destination;
    codec.image_width = image.width;
    codec.image_height = image.height;
    codec.input_components = 3;
    codec.in_color_space = JCS_RGB;
    jpeg_set_defaults(&codec);
    jpeg_set_quality(&codec, quality, TRUE);
    codec.dct_method = JDCT_ISLOW;
    codec.comp_info[0].h_samp_factor = options.sampling == JpegOptions::Sampling::yuv444 ? 1 : 2;
    codec.comp_info[0].v_samp_factor = options.sampling == JpegOptions::Sampling::yuv420 ? 2 : 1;
    set_quantization(codec, 0, options.luma);
    set_quantization(codec, 1, options.chroma);
    writer->row.resize(static_cast<size_t>(image.width) * 3);

    jpeg_start_compress(&codec, TRUE);
    while (codec.next_scanline < codec.image_height) {
        check_row(checkpoint, codec.next_scanline);
        const auto* input = image.rgba.data() + static_cast<size_t>(codec.next_scanline) * image.width * 4;
        auto* row = writer->row.data();
        for (uint32_t x = 0; x < image.width; ++x) {
            std::copy_n(input, 3, row + static_cast<size_t>(x) * 3);
            input += 4;
        }
        if (jpeg_write_scanlines(&codec, &row, 1) != 1) {
            throw std::runtime_error("JPEG encoder rejected a scanline");
        }
    }
    jpeg_finish_compress(&codec);
    return std::move(writer->output);
}

struct PngError {
    char message[160]{};
};

void png_fail(png_structp codec, png_const_charp message) {
    auto* error = static_cast<PngError*>(png_get_error_ptr(codec));
    std::snprintf(error->message, sizeof(error->message), "%s", message);
    png_longjmp(codec, 1);
}

void png_warning(png_structp, png_const_charp) {}

struct PngReader {
    png_structp codec = nullptr;
    png_infop info = nullptr;
    PngError error;
    const Bytes& bytes;
    size_t offset = 0;
    Image image;

    explicit PngReader(const Bytes& input) : bytes(input) {}
    ~PngReader() {
        if (codec) png_destroy_read_struct(&codec, &info, nullptr);
    }
};

void read_png(png_structp codec, png_bytep target, png_size_t count) {
    auto& reader = *static_cast<PngReader*>(png_get_io_ptr(codec));
    if (count > reader.bytes.size() - reader.offset) png_error(codec, "Truncated PNG input");
    std::memcpy(target, reader.bytes.data() + reader.offset, count);
    reader.offset += count;
}

// Animation must be selected explicitly by a future frame-aware API.
void require_single_png_frame(const Bytes& bytes) {
    size_t offset = 8;
    while (bytes.size() - offset >= 12) {
        const auto* chunk = bytes.data() + offset;
        const auto length = (uint32_t(chunk[0]) << 24) | (uint32_t(chunk[1]) << 16) |
                            (uint32_t(chunk[2]) << 8) | chunk[3];
        if (length > bytes.size() - offset - 12) break;
        if (std::memcmp(chunk + 4, "acTL", 4) == 0) {
            throw std::runtime_error("Animated PNG is unsupported");
        }
        offset += static_cast<size_t>(length) + 12;
    }
}

Image decode_png(const Bytes& bytes, uint64_t max_pixels, const CodecCheckpoint& checkpoint) {
    require_single_png_frame(bytes);
    auto reader = std::make_unique<PngReader>(bytes);
    reader->codec = png_create_read_struct(PNG_LIBPNG_VER_STRING, &reader->error, png_fail, png_warning);
    if (!reader->codec) throw std::runtime_error("Could not initialize the PNG decoder");
    const auto codec = reader->codec;
    if (setjmp(png_jmpbuf(codec))) throw std::runtime_error(reader->error.message);
    reader->info = png_create_info_struct(codec);
    if (!reader->info) throw std::runtime_error("Could not initialize the PNG decoder");
    png_set_read_fn(codec, reader.get(), read_png);
    png_set_chunk_malloc_max(codec, 4 * 1024 * 1024);
    png_set_chunk_cache_max(codec, 64);
    png_set_crc_action(codec, PNG_CRC_ERROR_QUIT, PNG_CRC_ERROR_QUIT);
    png_read_info(codec, reader->info);
    auto& image = reader->image;
    image.width = png_get_image_width(codec, reader->info);
    image.height = png_get_image_height(codec, reader->info);
    const size_t size = image_bytes(image.width, image.height, max_pixels);
    const int depth = png_get_bit_depth(codec, reader->info);
    if (depth > 8) throw std::runtime_error("16-bit PNG requires a high-precision processing path");
    const auto color = png_get_color_type(codec, reader->info);
    const bool transparent = png_get_valid(codec, reader->info, PNG_INFO_tRNS);
    png_set_expand(codec);
    if (color == PNG_COLOR_TYPE_GRAY || color == PNG_COLOR_TYPE_GRAY_ALPHA) png_set_gray_to_rgb(codec);
    if ((color & PNG_COLOR_MASK_ALPHA) == 0 && !transparent) png_set_add_alpha(codec, 255, PNG_FILLER_AFTER);
    const int passes = png_set_interlace_handling(codec);
    png_read_update_info(codec, reader->info);
    const auto stride = static_cast<size_t>(image.width) * 4;
    if (png_get_rowbytes(codec, reader->info) != stride) throw std::runtime_error("Unexpected PNG pixel layout");
    image.rgba.resize(size);
    for (int pass = 0; pass < passes; ++pass) {
        for (uint32_t y = 0; y < image.height; ++y) {
            check_row(checkpoint, y);
            png_read_row(codec, image.rgba.data() + y * stride, nullptr);
        }
    }
    png_read_end(codec, nullptr);
    return std::move(image);
}

struct PngWriter {
    png_structp codec = nullptr;
    png_infop info = nullptr;
    PngError error;
    Bytes bytes;

    ~PngWriter() {
        if (codec) png_destroy_write_struct(&codec, &info);
    }
};

void write_png(png_structp codec, png_bytep data, png_size_t size) {
    auto& writer = *static_cast<PngWriter*>(png_get_io_ptr(codec));
    try {
        writer.bytes.insert(writer.bytes.end(), data, data + size);
        return;
    } catch (...) {
        // libpng reports this once the C++ exception has been handled.
    }
    png_error(codec, "Could not allocate PNG output");
}

Bytes encode_png(const Image& image, const CodecCheckpoint& checkpoint) {
    auto writer = std::make_unique<PngWriter>();
    writer->codec = png_create_write_struct(PNG_LIBPNG_VER_STRING, &writer->error, png_fail, png_warning);
    if (!writer->codec) throw std::runtime_error("Could not initialize the PNG encoder");
    const auto codec = writer->codec;
    if (setjmp(png_jmpbuf(codec))) throw std::runtime_error(writer->error.message);
    writer->info = png_create_info_struct(codec);
    if (!writer->info) throw std::runtime_error("Could not initialize the PNG encoder");
    png_set_write_fn(codec, writer.get(), write_png, nullptr);
    png_set_IHDR(codec, writer->info, image.width, image.height, 8, PNG_COLOR_TYPE_RGBA,
                 PNG_INTERLACE_NONE, PNG_COMPRESSION_TYPE_BASE, PNG_FILTER_TYPE_BASE);
    png_set_compression_level(codec, 6);
    png_write_info(codec, writer->info);
    const auto stride = static_cast<size_t>(image.width) * 4;
    for (uint32_t y = 0; y < image.height; ++y) {
        check_row(checkpoint, y);
        png_write_row(codec, image.rgba.data() + y * stride);
    }
    png_write_end(codec, writer->info);
    return std::move(writer->bytes);
}

Image decode_webp(const Bytes& bytes, uint64_t max_pixels, const CodecCheckpoint& checkpoint) {
    WebPBitstreamFeatures info{};
    if (WebPGetFeatures(bytes.data(), bytes.size(), &info) != VP8_STATUS_OK) {
        throw std::runtime_error("Invalid WebP header");
    }
    if (info.has_animation) throw std::runtime_error("Animated WebP is unsupported");
    Image image;
    image.width = static_cast<uint32_t>(info.width);
    image.height = static_cast<uint32_t>(info.height);
    image.rgba.resize(image_bytes(image.width, image.height, max_pixels));
    std::unique_ptr<WebPIDecoder, decltype(&WebPIDelete)> decoder(
        WebPINewRGB(MODE_RGBA, image.rgba.data(), image.rgba.size(), info.width * 4), WebPIDelete);
    if (!decoder) throw std::runtime_error("Could not initialize the WebP decoder");
    size_t offset = 0;
    while (offset < bytes.size()) {
        if (checkpoint) checkpoint();
        const auto count = std::min<size_t>(256 * 1024, bytes.size() - offset);
        const auto status = WebPIAppend(decoder.get(), bytes.data() + offset, count);
        if (status == VP8_STATUS_OK) return image;
        if (status != VP8_STATUS_SUSPENDED) break;
        offset += count;
    }
    throw std::runtime_error("Could not decode WebP pixels");
}

struct WebpWriter {
    WebPPicture picture{};
    WebPMemoryWriter output{};
    const CodecCheckpoint& checkpoint;
    std::exception_ptr aborted;

    explicit WebpWriter(const CodecCheckpoint& control) : checkpoint(control) {
        if (!WebPPictureInit(&picture)) throw std::runtime_error("WebP codec ABI mismatch");
        WebPMemoryWriterInit(&output);
    }
    ~WebpWriter() {
        WebPPictureFree(&picture);
        WebPMemoryWriterClear(&output);
    }
};

int check_webp_progress(int, const WebPPicture* picture) {
    auto& writer = *static_cast<WebpWriter*>(picture->user_data);
    try {
        writer.checkpoint();
        return 1;
    } catch (...) {
        writer.aborted = std::current_exception();
        return 0;
    }
}

Bytes encode_webp(const Image& image, int quality, const CodecCheckpoint& checkpoint) {
    if (image.width > WEBP_MAX_DIMENSION || image.height > WEBP_MAX_DIMENSION) {
        throw std::runtime_error("WebP output exceeds the codec dimension limit");
    }
    WebPConfig config{};
    if (!WebPConfigInit(&config)) throw std::runtime_error("WebP codec ABI mismatch");
    config.lossless = 1;
    config.quality = static_cast<float>(quality);
    config.exact = 1;
    if (!WebPValidateConfig(&config)) throw std::runtime_error("Invalid WebP encoder parameters");
    WebpWriter writer(checkpoint);
    auto& picture = writer.picture;
    picture.use_argb = 1;
    picture.width = static_cast<int>(image.width);
    picture.height = static_cast<int>(image.height);
    picture.writer = WebPMemoryWrite;
    picture.custom_ptr = &writer.output;
    if (checkpoint) {
        picture.progress_hook = check_webp_progress;
        picture.user_data = &writer;
    }
    if (!WebPPictureImportRGBA(&picture, image.rgba.data(), picture.width * 4) ||
        !WebPEncode(&config, &picture)) {
        if (writer.aborted) std::rethrow_exception(writer.aborted);
        throw std::runtime_error("Could not encode WebP pixels");
    }
    return Bytes(writer.output.mem, writer.output.mem + writer.output.size);
}

}  // namespace

Image decode(const Bytes& bytes, uint64_t max_pixels, const CodecCheckpoint& checkpoint) {
    if (checkpoint) checkpoint();
    if (bytes.size() >= 2 && bytes[0] == 0xff && bytes[1] == 0xd8) return decode_jpeg(bytes, max_pixels, checkpoint);
    if (bytes.size() >= 8 && png_sig_cmp(bytes.data(), 0, 8) == 0) return decode_png(bytes, max_pixels, checkpoint);
    if (bytes.size() >= 12 && std::memcmp(bytes.data(), "RIFF", 4) == 0 &&
        std::memcmp(bytes.data() + 8, "WEBP", 4) == 0) return decode_webp(bytes, max_pixels, checkpoint);
    throw std::runtime_error("Unsupported image format. Supported formats: JPEG, PNG, WebP");
}

Bytes encode(const Image& image, const std::string& format, int quality) {
    return encode(image, format, quality, JpegOptions{});
}

Bytes encode(const Image& image, const std::string& format, int quality, const JpegOptions& jpeg,
             const CodecCheckpoint& checkpoint) {
    if (checkpoint) checkpoint();
    if (image.rgba.size() != image_bytes(image.width, image.height, std::numeric_limits<uint64_t>::max())) {
        throw std::runtime_error("Invalid packed RGBA image");
    }
    if (quality < 1 || quality > 100) throw std::runtime_error("Quality must be within 1–100");
    if (format == "jpeg" || format == "jpg") return encode_jpeg(image, quality, jpeg, checkpoint);
    if (format == "png") return encode_png(image, checkpoint);
    if (format == "webp") return encode_webp(image, quality, checkpoint);
    throw std::runtime_error("Unsupported output format");
}

}  // namespace ipc
