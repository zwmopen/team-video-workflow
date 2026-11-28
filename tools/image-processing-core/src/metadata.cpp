#include "metadata.hpp"

#include <algorithm>
#include <array>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <zlib.h>

namespace ipc {
namespace {

using Bytes = std::vector<uint8_t>;
constexpr size_t metadata_limit = 16 * 1024 * 1024;
constexpr std::string_view exif_id("Exif\0\0", 6);
constexpr std::string_view xmp_id("http://ns.adobe.com/xap/1.0/\0", 29);
constexpr std::string_view xmp_extended_id("http://ns.adobe.com/xmp/extension/\0", 35);
constexpr std::string_view icc_id("ICC_PROFILE\0", 12);
constexpr std::string_view photoshop_id("Photoshop 3.0\0", 14);
constexpr std::string_view png_sig("\x89PNG\r\n\x1a\n", 8);
constexpr std::string_view xmp_png_key("XML:com.adobe.xmp\0", 18);

struct View {
    const uint8_t* data;
    size_t size;

    bool contains(size_t offset, size_t count) const {
        return offset <= size && count <= size - offset;
    }

    View sub(size_t offset, size_t count) const {
        if (!contains(offset, count)) throw std::runtime_error("metadata offset out of bounds");
        return {offset == 0 ? data : data + offset, count};
    }

    bool at(size_t offset, std::string_view value) const {
        return contains(offset, value.size()) &&
            std::memcmp(data + offset, value.data(), value.size()) == 0;
    }
};

View view(const Bytes& bytes) {
    return {bytes.data(), bytes.size()};
}

uint16_t u16(View bytes, size_t at, bool little = false) {
    const auto* p = bytes.sub(at, 2).data;
    if (little) return static_cast<uint16_t>(p[0] | (p[1] << 8));
    return static_cast<uint16_t>((p[0] << 8) | p[1]);
}

uint32_t u32(View bytes, size_t at, bool little = false) {
    const uint32_t a = u16(bytes, at, little);
    const uint32_t b = u16(bytes, at + 2, little);
    return little ? (b << 16) | a : (a << 16) | b;
}

uint32_t u24_le(View bytes, size_t at) {
    const auto* p = bytes.sub(at, 3).data;
    return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) |
        (static_cast<uint32_t>(p[2]) << 16);
}

void put16(Bytes& bytes, uint16_t value, bool little = false) {
    bytes.push_back(static_cast<uint8_t>(little ? value : value >> 8));
    bytes.push_back(static_cast<uint8_t>(little ? value >> 8 : value));
}

void put32(Bytes& bytes, uint32_t value, bool little = false) {
    put16(bytes, static_cast<uint16_t>(little ? value : value >> 16), little);
    put16(bytes, static_cast<uint16_t>(little ? value >> 16 : value), little);
}

void set32(Bytes& bytes, size_t offset, uint32_t value, bool little = false) {
    for (size_t i = 0; i < 4; ++i) {
        bytes.at(offset + i) = static_cast<uint8_t>(value >> ((little ? i : 3 - i) * 8));
    }
}

void append(Bytes& out, View bytes) {
    if (bytes.size != 0) out.insert(out.end(), bytes.data, bytes.data + bytes.size);
}

void append(Bytes& out, std::string_view text) {
    out.insert(out.end(), text.begin(), text.end());
}

Bytes copy_metadata(View bytes) {
    if (bytes.size > metadata_limit) throw std::runtime_error("image metadata exceeds the limit");
    Bytes result;
    append(result, bytes);
    return result;
}

enum class Format { jpeg, png, webp };

Format detect(View bytes) {
    if (bytes.at(0, "\xff\xd8")) return Format::jpeg;
    if (bytes.at(0, png_sig)) return Format::png;
    if (bytes.at(0, "RIFF") && bytes.at(8, "WEBP")) return Format::webp;
    throw std::runtime_error("unsupported image metadata container");
}

struct JpegSegment {
    uint8_t marker;
    size_t first;
    size_t last;
    View payload;
};

template <class Callback>
size_t scan_jpeg(View bytes, Callback callback) {
    size_t pos = 2;
    bool entropy = false;
    while (pos < bytes.size) {
        if (entropy) {
            const auto* next = static_cast<const uint8_t*>(
                std::memchr(bytes.data + pos, 0xff, bytes.size - pos));
            if (!next) break;
            pos = static_cast<size_t>(next - bytes.data);
        } else if (bytes.data[pos] != 0xff) {
            throw std::runtime_error("invalid JPEG marker");
        }
        const size_t first = pos;
        do { ++pos; } while (pos < bytes.size && bytes.data[pos] == 0xff);
        if (pos == bytes.size) break;
        const uint8_t marker = bytes.data[pos++];
        if (entropy && (marker == 0 || (marker >= 0xd0 && marker <= 0xd7))) continue;
        if (marker == 0xd9) return pos;
        if (marker == 0x01 && entropy) continue;
        if (marker == 0 || marker == 0xd8 || (marker >= 0xd0 && marker <= 0xd7)) {
            throw std::runtime_error("unexpected JPEG marker");
        }
        if (marker == 0x01) continue;
        const uint16_t length = u16(bytes, pos);
        if (length < 2) throw std::runtime_error("invalid JPEG segment length");
        const auto payload = bytes.sub(pos + 2, length - 2);
        pos += length;
        callback(JpegSegment{marker, first, pos, payload});
        // DNL may appear within scan data, with entropy data continuing after it.
        entropy = marker == 0xda || (entropy && marker == 0xdc);
    }
    throw std::runtime_error("JPEG end marker missing");
}

struct Chunk {
    std::string_view tag;
    View payload;
    size_t first;
    size_t last;
};

template <class Callback>
void scan_png(View bytes, Callback callback) {
    for (size_t pos = 8; pos < bytes.size;) {
        if (!bytes.contains(pos, 12)) throw std::runtime_error("PNG chunk header truncated");
        const uint32_t size = u32(bytes, pos);
        if (size > 0x7fffffffu || !bytes.contains(pos + 8, static_cast<size_t>(size) + 4)) {
            throw std::runtime_error("PNG chunk payload truncated");
        }
        const auto* tag = reinterpret_cast<const char*>(bytes.data + pos + 4);
        Chunk chunk{{tag, 4}, bytes.sub(pos + 8, size), pos, pos + 12 + size};
        if (pos == 8 && (chunk.tag != "IHDR" || size != 13)) {
            throw std::runtime_error("PNG image header missing");
        }
        callback(chunk);
        if (chunk.tag == "IEND") {
            if (size != 0) throw std::runtime_error("invalid PNG end chunk");
            return;
        }
        pos = chunk.last;
    }
    throw std::runtime_error("PNG end chunk missing");
}

template <class Callback>
void scan_webp(View bytes, Callback callback) {
    const uint32_t riff_size = u32(bytes, 4, true);
    if (riff_size < 4 || !bytes.contains(8, riff_size)) {
        throw std::runtime_error("invalid WebP RIFF size");
    }
    const size_t end = 8 + static_cast<size_t>(riff_size);
    for (size_t pos = 12; pos < end;) {
        if (end - pos < 8) throw std::runtime_error("WebP chunk header truncated");
        const uint32_t size = u32(bytes, pos + 4, true);
        const size_t available = end - pos - 8;
        if (size > available || (size == available && (size & 1))) {
            throw std::runtime_error("WebP chunk payload truncated");
        }
        const auto* tag = reinterpret_cast<const char*>(bytes.data + pos);
        Chunk chunk{{tag, 4}, bytes.sub(pos + 8, size), pos, pos + 8 + size + (size & 1)};
        callback(chunk);
        pos = chunk.last;
    }
}

struct TiffEntry {
    uint16_t tag;
    uint16_t type;
    uint32_t count;
    Bytes value;
};

using Directory = std::vector<TiffEntry>;

class Tiff {
public:
    explicit Tiff(View bytes) : bytes_(bytes), little_(bytes.at(0, "II")) {
        if ((!little_ && !bytes.at(0, "MM")) || u16(bytes, 2, little_) != 42) {
            throw std::runtime_error("invalid EXIF TIFF header");
        }
    }

    size_t first_ifd() const { return u32(bytes_, 4, little_); }
    bool little() const { return little_; }

    Directory read(size_t offset, uint32_t* next = nullptr) const {
        if (offset == 0) return {};
        if (offset < 8) throw std::runtime_error("invalid EXIF directory location");
        const uint16_t count = u16(bytes_, offset, little_);
        if (count > 1024 || !bytes_.contains(offset, 6u + count * 12u)) {
            throw std::runtime_error("invalid EXIF directory");
        }
        if (next) *next = u32(bytes_, offset + 2 + count * 12u, little_);
        Directory result;
        result.reserve(count);
        size_t total = 0;
        for (size_t i = 0; i < count; ++i) {
            const size_t at = offset + 2 + i * 12;
            const uint16_t type = u16(bytes_, at + 2, little_);
            const uint32_t n = u32(bytes_, at + 4, little_);
            constexpr std::array<size_t, 14> widths{{0, 1, 1, 2, 4, 8, 1, 1, 2, 4, 8, 4, 8, 4}};
            if (type >= widths.size() || !widths[type] || !n) continue;
            const size_t width = widths[type];
            if (n > (metadata_limit - total) / width) throw std::runtime_error("EXIF data too large");
            const size_t size = n * width;
            const size_t location = size <= 4 ? at + 8 : u32(bytes_, at + 8, little_);
            if (size > 4 && location < 8) throw std::runtime_error("invalid EXIF field location");
            result.push_back({u16(bytes_, at, little_), type, n,
                copy_metadata(bytes_.sub(location, size))});
            total += size;
        }
        return result;
    }

    uint32_t scalar(const Directory& entries, uint16_t tag) const {
        for (const auto& entry : entries) {
            if (entry.tag != tag || entry.count != 1) continue;
            if (entry.type == 3) return u16(view(entry.value), 0, little_);
            if (entry.type == 4 || entry.type == 13) return u32(view(entry.value), 0, little_);
        }
        return 0;
    }

    Bytes thumbnail(uint32_t offset) const {
        const auto ifd = read(offset);
        const auto at = scalar(ifd, 0x0201);
        const auto count = scalar(ifd, 0x0202);
        if (!at || !count) return {};
        const auto data = bytes_.sub(at, count);
        return data.at(0, "\xff\xd8") ? copy_metadata(data) : Bytes{};
    }

private:
    View bytes_;
    bool little_;
};

void read_exif(Metadata& result, View data) {
    if (data.at(0, exif_id)) data = data.sub(exif_id.size(), data.size - exif_id.size());
    result.exif = copy_metadata(data);
    const Tiff tiff(data);
    uint32_t thumbnail = 0;
    const auto ifd = tiff.read(tiff.first_ifd(), &thumbnail);
    const auto orientation = tiff.scalar(ifd, 0x0112);
    if (orientation >= 1 && orientation <= 8) result.orientation = static_cast<uint16_t>(orientation);
    result.thumbnail = tiff.thumbnail(thumbnail);
}

TiffEntry scalar_tag(uint16_t tag, uint32_t value, bool little, bool short_value = false) {
    Bytes bytes;
    if (short_value) put16(bytes, static_cast<uint16_t>(value), little);
    else put32(bytes, value, little);
    return {tag, static_cast<uint16_t>(short_value ? 3 : 4), 1, std::move(bytes)};
}

size_t add_ifd(Bytes& output, Directory entries, bool little) {
    std::sort(entries.begin(), entries.end(),
        [](const auto& a, const auto& b) { return a.tag < b.tag; });
    const size_t first = output.size();
    put16(output, static_cast<uint16_t>(entries.size()), little);
    const size_t data_start = output.size() + entries.size() * 12 + 4;
    Bytes data;
    for (const auto& entry : entries) {
        put16(output, entry.tag, little);
        put16(output, entry.type, little);
        put32(output, entry.count, little);
        if (entry.value.size() <= 4) {
            append(output, view(entry.value));
            output.resize(output.size() + 4 - entry.value.size());
        } else {
            put32(output, static_cast<uint32_t>(data_start + data.size()), little);
            append(data, view(entry.value));
            if (data.size() & 1) data.push_back(0);
        }
    }
    put32(output, 0, little);
    append(output, view(data));
    return first;
}

template <size_t N>
Directory keep_tags(const Directory& entries, const std::array<uint16_t, N>& allowed) {
    Directory safe;
    for (const auto& entry : entries) {
        if (entry.type < 13 && std::find(allowed.begin(), allowed.end(), entry.tag) != allowed.end() &&
            std::none_of(safe.begin(), safe.end(), [&](const auto& e) { return e.tag == entry.tag; })) {
            safe.push_back(entry);
        }
    }
    return safe;
}

Bytes rebuilt_exif(const Metadata& source, const Bytes& thumbnail, bool preserve_source_location) {
    if (source.exif.empty() && thumbnail.empty()) return {};
    if (thumbnail.size() > 60 * 1024) throw std::runtime_error("EXIF thumbnail is too large");
    constexpr std::array<uint16_t, 16> primary_tags{{0x010e, 0x010f, 0x0110, 0x011a, 0x011b, 0x0128,
        0x0131, 0x0132, 0x013b, 0x013e, 0x013f, 0x0211, 0x0212, 0x0213, 0x0214, 0x8298}};
    constexpr std::array<uint16_t, 37> exif_tags{{0x829a, 0x829d, 0x8822, 0x8827, 0x8830, 0x8831,
        0x8832, 0x8833, 0x8834, 0x8835, 0x9000, 0x9003, 0x9004, 0x9010, 0x9011, 0x9012,
        0x9101, 0x9201, 0x9202, 0x9203, 0x9204, 0x9205, 0x9206, 0x9207, 0x9208, 0x9209,
        0x920a, 0x9290, 0x9291, 0x9292, 0xa000, 0xa001, 0xa402, 0xa403, 0xa405, 0xa433, 0xa434}};
    bool little = true;
    Directory primary, exif, gps;
    if (!source.exif.empty()) {
        const Tiff tiff(view(source.exif));
        little = tiff.little();
        const auto ifd = tiff.read(tiff.first_ifd());
        primary = keep_tags(ifd, primary_tags);
        exif = keep_tags(tiff.read(tiff.scalar(ifd, 0x8769)), exif_tags);
        if (preserve_source_location) {
            constexpr std::array<uint16_t, 8> location_tags{{0, 1, 2, 3, 4, 5, 6, 18}};
            gps = keep_tags(tiff.read(tiff.scalar(ifd, 0x8825)), location_tags);
            const auto valid_field = [&](uint16_t tag, uint16_t type, uint32_t count) {
                return std::any_of(gps.begin(), gps.end(), [&](const auto& field) {
                    return field.tag == tag && field.type == type && field.count == count;
                });
            };
            if (!valid_field(1, 2, 2) || !valid_field(2, 5, 3) ||
                !valid_field(3, 2, 2) || !valid_field(4, 5, 3)) gps.clear();
            for (const auto& field : gps) {
                if (field.tag != 2 && field.tag != 4) continue;
                const auto values = view(field.value);
                if (!u32(values, 4, little) || !u32(values, 12, little) || !u32(values, 20, little)) {
                    gps.clear();
                    break;
                }
            }
        }
    }
    // Rebuild source metadata with fresh offsets for the derived container.
    // Emit only fields that remain meaningful for the normalized derivative.
    primary.push_back(scalar_tag(0x0112, 1, little, true));
    Bytes output;
    append(output, little ? "II" : "MM");
    put16(output, 42, little);
    put32(output, 8, little);
    if (!exif.empty()) primary.push_back(scalar_tag(0x8769, 0, little));
    if (!gps.empty()) primary.push_back(scalar_tag(0x8825, 0, little));
    const size_t primary_count = primary.size();
    add_ifd(output, primary, little);
    const auto append_subdir = [&](const Directory& directory, uint16_t tag) {
        if (directory.empty()) return;
        const uint32_t at = static_cast<uint32_t>(add_ifd(output, directory, little));
        const auto bytes = view(output);
        for (size_t i = 0; i < primary_count; ++i) {
            const size_t entry = 10 + 12 * i;
            if (u16(bytes, entry, little) == tag) set32(output, entry + 8, at, little);
        }
    };
    append_subdir(exif, 0x8769);
    append_subdir(gps, 0x8825);
    if (!thumbnail.empty()) {
        const size_t first = output.size();
        constexpr uint32_t thumb_directory_size = 2 + 3 * 12 + 4;
        Directory ifd{
            scalar_tag(0x0103, 6, little, true),
            scalar_tag(0x0201, static_cast<uint32_t>(first + thumb_directory_size), little),
            scalar_tag(0x0202, static_cast<uint32_t>(thumbnail.size()), little)
        };
        set32(output, 10 + primary_count * 12, static_cast<uint32_t>(first), little);
        add_ifd(output, std::move(ifd), little);
        append(output, view(thumbnail));
    }
    return output;
}

Bytes inflate_metadata(View data) {
    if (data.size == 0 || data.size > metadata_limit) {
        throw std::runtime_error("invalid compressed metadata size");
    }
    z_stream stream{};
    stream.next_in = const_cast<Bytef*>(data.data);
    stream.avail_in = static_cast<uInt>(data.size);
    if (inflateInit(&stream) != Z_OK) throw std::runtime_error("cannot initialize metadata inflater");
    struct Cleanup {
        z_stream& stream;
        ~Cleanup() { inflateEnd(&stream); }
    } cleanup{stream};
    std::array<uint8_t, 16384> block{};
    Bytes result;
    for (;;) {
        stream.next_out = block.data();
        stream.avail_out = static_cast<uInt>(block.size());
        const int status = inflate(&stream, Z_NO_FLUSH);
        const size_t produced = block.size() - stream.avail_out;
        if (produced > metadata_limit - result.size()) throw std::runtime_error("inflated metadata exceeds the limit");
        append(result, {block.data(), produced});
        if (status == Z_STREAM_END && stream.avail_in == 0) return result;
        if (status != Z_OK) throw std::runtime_error("invalid compressed metadata");
    }
}

Bytes deflate_metadata(const Bytes& data) {
    if (data.size() > metadata_limit) throw std::runtime_error("metadata exceeds the limit");
    uLongf length = compressBound(static_cast<uLong>(data.size()));
    Bytes result(length);
    if (compress2(result.data(), &length, data.data(), static_cast<uLong>(data.size()), 9) != Z_OK) {
        throw std::runtime_error("cannot compress metadata");
    }
    result.resize(length);
    return result;
}

size_t after_nul(View data, size_t from) {
    if (from >= data.size) throw std::runtime_error("invalid PNG metadata string");
    const auto* end = static_cast<const uint8_t*>(std::memchr(data.data + from, 0, data.size - from));
    if (!end) throw std::runtime_error("unterminated PNG metadata string");
    return static_cast<size_t>(end - data.data) + 1;
}

void read_jpeg(Metadata& result, View bytes) {
    std::array<Bytes, 255> icc_parts;
    size_t icc_count = 0;
    scan_jpeg(bytes, [&](const JpegSegment& segment) {
        const auto data = segment.payload;
        if (segment.marker == 0xe1 && data.at(0, exif_id) && result.exif.empty()) {
            read_exif(result, data);
        } else if (segment.marker == 0xe1 && data.at(0, xmp_id) && result.xmp.empty()) {
            result.xmp = copy_metadata(data.sub(xmp_id.size(), data.size - xmp_id.size()));
        } else if (segment.marker == 0xe1 && data.at(0, xmp_extended_id)) {
            result.has_extended_xmp = true;
        } else if (segment.marker == 0xe2 && data.at(0, icc_id)) {
            const auto* index = data.sub(icc_id.size(), 2).data;
            if (!index[0] || index[0] > index[1] || (icc_count && icc_count != index[1]) ||
                !icc_parts[index[0] - 1].empty()) throw std::runtime_error("invalid JPEG ICC sequence");
            icc_count = index[1];
            const size_t at = icc_id.size() + 2;
            icc_parts[index[0] - 1] = copy_metadata(data.sub(at, data.size - at));
        } else if (segment.marker == 0xe2 && data.at(0, std::string_view("MPF\0", 4))) {
            result.has_additional_images = true;
        } else if (segment.marker == 0xeb && data.at(0, "JP")) {
            result.has_c2pa = true;
        } else if (segment.marker == 0xed && data.at(0, photoshop_id) && result.iptc.empty()) {
            for (size_t pos = photoshop_id.size(); pos < data.size;) {
                if (!data.contains(pos, 7) || !data.at(pos, "8BIM")) break;
                const uint16_t type = u16(data, pos + 4);
                const size_t name_size = 1 + data.data[pos + 6];
                const size_t length_pos = pos + 6 + name_size + (name_size & 1);
                const uint32_t length = u32(data, length_pos);
                const auto resource = data.sub(length_pos + 4, length);
                if (type == 0x0404) {
                    result.iptc = copy_metadata(resource);
                    break;
                }
                pos = length_pos + 4 + length + (length & 1);
            }
        }
    });
    for (size_t i = 0; i < icc_count; ++i) {
        if (icc_parts[i].empty()) throw std::runtime_error("JPEG ICC fragment missing");
        append(result.icc, view(icc_parts[i]));
    }
}

void read_png(Metadata& result, View bytes) {
    scan_png(bytes, [&](const Chunk& chunk) {
        const auto data = chunk.payload;
        if (chunk.tag == "eXIf" || chunk.tag == "iCCP" ||
            (chunk.tag == "iTXt" && data.at(0, xmp_png_key))) {
            if (data.size > metadata_limit) throw std::runtime_error("PNG metadata exceeds the limit");
            const auto crc = crc32(0, bytes.data + chunk.first + 4, static_cast<uInt>(4 + data.size));
            if (u32(bytes, chunk.last - 4) != crc) throw std::runtime_error("invalid PNG metadata CRC");
        }
        if (chunk.tag == "eXIf" && result.exif.empty()) {
            read_exif(result, data);
        } else if (chunk.tag == "iCCP" && result.icc.empty()) {
            const size_t at = after_nul(data, 0);
            if (at < 2 || at > 80 || *data.sub(at, 1).data != 0) {
                throw std::runtime_error("invalid PNG ICC profile");
            }
            result.icc = inflate_metadata(data.sub(at + 1, data.size - at - 1));
        } else if (chunk.tag == "iTXt" && data.at(0, xmp_png_key) && result.xmp.empty()) {
            const auto* compression = data.sub(xmp_png_key.size(), 2).data;
            const size_t at = after_nul(data, after_nul(data, xmp_png_key.size() + 2));
            const auto packet = data.sub(at, data.size - at);
            if (compression[0] > 1 || compression[1] != 0) throw std::runtime_error("invalid PNG XMP compression");
            result.xmp = compression[0] ? inflate_metadata(packet) : copy_metadata(packet);
        } else if (chunk.tag == "caBX") {
            result.has_c2pa = true;
        } else if (chunk.tag == "acTL") {
            result.has_additional_images = true;
        }
    });
}

void read_webp(Metadata& result, View bytes) {
    scan_webp(bytes, [&](const Chunk& chunk) {
        if (chunk.tag == "EXIF" && result.exif.empty()) read_exif(result, chunk.payload);
        else if (chunk.tag == "XMP " && result.xmp.empty()) result.xmp = copy_metadata(chunk.payload);
        else if (chunk.tag == "ICCP" && result.icc.empty()) result.icc = copy_metadata(chunk.payload);
        else if (chunk.tag == "C2PA") result.has_c2pa = true;
        else if (chunk.tag == "ANIM" || chunk.tag == "ANMF") result.has_additional_images = true;
    });
}

std::string ascii_lower(const Bytes& bytes) {
    std::string out(bytes.begin(), bytes.end());
    for (auto& c : out) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return out;
}

bool xmp_provenance(const std::string& xmp) {
    return xmp.find("c2pa") != std::string::npos ||
        xmp.find("provenance") != std::string::npos ||
        xmp.find("contentauthenticity") != std::string::npos;
}

bool safe_xmp(const Bytes& data) {
    if (data.empty()) return false;
    const auto text = ascii_lower(data);
    // This core does not rewrite arbitrary XML. Keep descriptive packets only.
    constexpr std::array<std::string_view, 15> stale{{
        "orientation", "pixelxdimension", "pixelydimension", "imagewidth",
        "imagelength", "thumbnail", "hasextendedxmp", "<!doctype", "<!entity",
        "motionphoto", "microvideo", "contentidentifier", "gps", std::string_view("\0", 1), "&#"
    }};
    return !xmp_provenance(text) && std::none_of(stale.begin(), stale.end(),
        [&](std::string_view field) { return text.find(field) != std::string::npos; });
}

void jpeg_segment(Bytes& out, uint8_t marker, std::string_view prefix, View payload) {
    if (prefix.size() + payload.size > 65533u) throw std::runtime_error("JPEG metadata segment is too large");
    out.push_back(0xff);
    out.push_back(marker);
    put16(out, static_cast<uint16_t>(2 + prefix.size() + payload.size));
    append(out, prefix);
    append(out, payload);
}

Bytes write_jpeg(View bytes, const Metadata& metadata, const Bytes& exif, bool keep_xmp) {
    // Rebuild metadata after any codec-provided JFIF header. No source APP11
    // or extra JPEG data after EOI is copied into the derivative.
    Bytes payload;
    if (!exif.empty()) jpeg_segment(payload, 0xe1, exif_id, view(exif));
    if (keep_xmp) jpeg_segment(payload, 0xe1, xmp_id, view(metadata.xmp));
    if (!metadata.icc.empty()) {
        constexpr size_t part_size = 65533 - 14;
        const size_t total = (metadata.icc.size() + part_size - 1) / part_size;
        if (total > 255) throw std::runtime_error("JPEG ICC profile is too large");
        for (size_t i = 0; i < total; ++i) {
            const size_t offset = i * part_size;
            Bytes part{static_cast<uint8_t>(i + 1), static_cast<uint8_t>(total)};
            append(part, view(metadata.icc).sub(offset, std::min(part_size, metadata.icc.size() - offset)));
            jpeg_segment(payload, 0xe2, icc_id, view(part));
        }
    }
    if (!metadata.iptc.empty()) {
        Bytes iptc;
        append(iptc, "8BIM");
        put16(iptc, 0x0404);
        put16(iptc, 0);
        put32(iptc, static_cast<uint32_t>(metadata.iptc.size()));
        append(iptc, view(metadata.iptc));
        if (iptc.size() & 1) iptc.push_back(0);
        jpeg_segment(payload, 0xed, photoshop_id, view(iptc));
    }
    Bytes out;
    out.reserve(bytes.size);
    size_t offset = 0;
    bool inserted = false;
    const auto end = scan_jpeg(bytes, [&](const JpegSegment& segment) {
        const bool jfif = segment.marker == 0xe0 && segment.payload.at(0, std::string_view("JFIF\0", 5));
        if (jfif) {
            append(out, bytes.sub(offset, segment.first - offset));
            // Keep JFIF density fields and remove any old RGB thumbnail.
            if (segment.payload.size < 14) throw std::runtime_error("invalid JPEG JFIF header");
            Bytes header = copy_metadata(segment.payload.sub(0, 14));
            header[12] = 0;
            header[13] = 0;
            jpeg_segment(out, 0xe0, {}, view(header));
            offset = segment.last;
            return;
        }
        if (!inserted) {
            append(out, bytes.sub(offset, segment.first - offset));
            append(out, view(payload));
            offset = segment.first;
            inserted = true;
        }
        const bool app = segment.marker >= 0xe0 && segment.marker <= 0xef;
        const bool adobe = segment.marker == 0xee && segment.payload.size == 12 &&
            segment.payload.at(0, "Adobe");
        if ((app && !adobe) || segment.marker == 0xfe) {
            append(out, bytes.sub(offset, segment.first - offset));
            offset = segment.last;
        }
    });
    append(out, bytes.sub(offset, end - offset));
    return out;
}

void png_chunk(Bytes& out, std::string_view tag, View payload) {
    put32(out, static_cast<uint32_t>(payload.size));
    const size_t begin = out.size();
    append(out, tag);
    append(out, payload);
    const auto checksum = crc32(0, out.data() + begin, static_cast<uInt>(tag.size() + payload.size));
    put32(out, static_cast<uint32_t>(checksum));
}

Bytes write_png(View bytes, const Metadata& metadata, const Bytes& exif, bool keep_xmp) {
    Bytes out;
    out.reserve(bytes.size);
    append(out, png_sig);
    scan_png(bytes, [&](const Chunk& chunk) {
        const auto type = chunk.tag;
        constexpr std::array<std::string_view, 13> retained{{
            "IHDR", "PLTE", "IDAT", "IEND", "tRNS", "sBIT", "sRGB", "gAMA",
            "cHRM", "cICP", "mDCV", "cLLI", "bKGD"
        }};
        if (type == "acTL" || type == "fcTL" || type == "fdAT") {
            throw std::runtime_error("animated PNG metadata rewriting is unsupported");
        }
        if (std::find(retained.begin(), retained.end(), type) == retained.end() ||
            (type == "sRGB" && !metadata.icc.empty())) return;
        append(out, bytes.sub(chunk.first, chunk.last - chunk.first));
        if (type != "IHDR") return;
        if (!metadata.icc.empty()) {
            Bytes iccp{'I','C','C',0,0};
            const auto compressed = deflate_metadata(metadata.icc);
            append(iccp, view(compressed));
            png_chunk(out, "iCCP", view(iccp));
        }
        if (!exif.empty()) png_chunk(out, "eXIf", view(exif));
        if (keep_xmp) {
            Bytes xmp;
            append(xmp, xmp_png_key);
            xmp.resize(xmp.size() + 4);
            append(xmp, view(metadata.xmp));
            png_chunk(out, "iTXt", view(xmp));
        }
    });
    return out;
}

void riff_chunk(Bytes& out, std::string_view tag, View payload) {
    append(out, tag);
    put32(out, static_cast<uint32_t>(payload.size), true);
    append(out, payload);
    if (payload.size & 1) out.push_back(0);
}

Bytes write_webp(View bytes, const Metadata& metadata, const Bytes& exif, bool keep_xmp) {
    Bytes out;
    out.reserve(bytes.size);
    append(out, "RIFF");
    put32(out, 0, true);
    append(out, "WEBP");
    uint32_t width = 0, height = 0;
    uint8_t flags = 0;
    bool extended = false;
    scan_webp(bytes, [&](const Chunk& chunk) {
        const auto data = chunk.payload;
        if (chunk.tag == "VP8X") {
            extended = true;
            if (data.size != 10) throw std::runtime_error("invalid WebP extended header");
            width = 1 + u24_le(data, 4);
            height = 1 + u24_le(data, 7);
        } else if (chunk.tag == "VP8L") {
            const auto bits = u32(data, 1, true);
            if (!data.at(0, "\x2f")) throw std::runtime_error("invalid WebP lossless header");
            if (!extended) {
                width = 1 + (bits & 0x3fffu);
                height = 1 + ((bits >> 14) & 0x3fffu);
            }
            if ((bits >> 28) & 1u) flags |= 0x10;
        } else if (chunk.tag == "VP8 " && !extended) {
            if (!data.at(3, "\x9d\x01\x2a")) throw std::runtime_error("invalid WebP key frame");
            width = u16(data, 6, true) & 0x3fffu;
            height = u16(data, 8, true) & 0x3fffu;
        } else if (chunk.tag == "ALPH") {
            flags |= 0x10;
        } else if (chunk.tag == "ANIM" || chunk.tag == "ANMF") {
            throw std::runtime_error("animated WebP metadata rewriting is unsupported");
        }
    });
    if (!width || !height) throw std::runtime_error("missing WebP image dimensions");
    if (!metadata.icc.empty()) flags |= 0x20;
    if (!exif.empty()) flags |= 0x08;
    if (keep_xmp) flags |= 0x04;
    if (flags) {
        Bytes vp8x{flags, 0, 0, 0};
        for (const uint32_t dim : {width - 1, height - 1}) {
            for (unsigned b = 0; b < 3; ++b) vp8x.push_back(static_cast<uint8_t>(dim >> (8 * b)));
        }
        riff_chunk(out, "VP8X", view(vp8x));
    }
    if (!metadata.icc.empty()) riff_chunk(out, "ICCP", view(metadata.icc));
    scan_webp(bytes, [&](const Chunk& chunk) {
        if (chunk.tag == "ALPH" || chunk.tag == "VP8 " || chunk.tag == "VP8L") {
            append(out, bytes.sub(chunk.first, chunk.last - chunk.first));
        }
    });
    if (!exif.empty()) riff_chunk(out, "EXIF", view(exif));
    if (keep_xmp) riff_chunk(out, "XMP ", view(metadata.xmp));
    if (out.size() - 8 > std::numeric_limits<uint32_t>::max()) {
        throw std::runtime_error("WebP RIFF output too large");
    }
    set32(out, 4, static_cast<uint32_t>(out.size() - 8), true);
    return out;
}

} // namespace

Metadata read_metadata(const Bytes& bytes) {
    Metadata result;
    const auto data = view(bytes);
    switch (detect(data)) {
    case Format::jpeg: read_jpeg(result, data); break;
    case Format::png: read_png(result, data); break;
    case Format::webp: read_webp(result, data); break;
    }
    result.has_c2pa = result.has_c2pa || (!result.xmp.empty() && xmp_provenance(ascii_lower(result.xmp)));
    return result;
}

Bytes write_metadata(const Bytes& encoded, const Metadata& source, MetadataPolicy policy,
                     const Bytes& new_thumbnail, bool preserve_source_location) {
    const bool preserve = policy == MetadataPolicy::preserve;
    const auto data = view(encoded);
    const auto format = detect(data);
    const Metadata stripped;
    const Metadata& metadata = preserve ? source : stripped;
    Bytes clean_thumbnail;
    if (preserve && format == Format::jpeg && !new_thumbnail.empty()) {
        const auto thumb = view(new_thumbnail);
        if (detect(thumb) != Format::jpeg) throw std::runtime_error("EXIF thumbnail must be JPEG");
        clean_thumbnail = write_jpeg(thumb, stripped, {}, false);
    }
    const auto exif = preserve ? rebuilt_exif(metadata, clean_thumbnail, preserve_source_location) : Bytes{};
    const bool xmp = preserve && !metadata.has_extended_xmp && safe_xmp(metadata.xmp);
    switch (format) {
    case Format::jpeg: return write_jpeg(data, metadata, exif, xmp);
    case Format::png: return write_png(data, metadata, exif, xmp);
    case Format::webp: return write_webp(data, metadata, exif, xmp);
    }
    throw std::runtime_error("unsupported image metadata container");
}

} // namespace ipc
