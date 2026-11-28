#include "pipeline.hpp"

#include <algorithm>
#include <array>
#include <functional>
#include <string>

namespace ipc {

Deadline::Deadline(const ipc_limits& limits)
    : limits_(limits),
      expiry_(std::chrono::steady_clock::now() + std::chrono::milliseconds(limits.timeout_ms)) {}

void Deadline::check() const {
    if (limits_.is_cancelled && limits_.is_cancelled(limits_.context)) {
        throw Cancelled("image processing cancelled");
    }
    if (std::chrono::steady_clock::now() >= expiry_) {
        throw TimedOut("image processing timed out");
    }
}

namespace {

std::size_t pixel(const Image& image, int x, int y) {
    return (static_cast<std::size_t>(y) * image.width + x) * 4;
}

int param(const Json& op, const char* key, int fallback, int min, int max) {
    if (!op.contains(key)) return fallback;
    if (!op.at(key).is_number_integer()) {
        throw std::invalid_argument(std::string(key) + " must be an integer");
    }
    const auto& value = op.at(key);
    if ((value.is_number_unsigned() && value.get<std::uint64_t>() > static_cast<std::uint64_t>(max)) ||
        value.get<std::int64_t>() < min || value.get<std::int64_t>() > max) {
        throw std::invalid_argument(std::string(key) + " out of range");
    }
    return value.get<int>();
}

int luma(const std::uint8_t* c) {
    return (54 * c[0] + 183 * c[1] + 19 * c[2] + 128) / 256;
}

int round_divide(int value, int divisor) {
    return value >= 0 ? (value + divisor / 2) / divisor : -((-value + divisor / 2) / divisor);
}

std::uint8_t mix(int original, int adjusted, int strength) {
    return static_cast<std::uint8_t>(std::clamp(original + (adjusted - original) * strength / 100, 0, 255));
}

template<class Operation>
void per_pixel(Image& image, int strength, const Deadline& deadline, Operation op) {
    for (unsigned y = 0; y < image.height; ++y) {
        deadline.check();
        for (unsigned x = 0; x < image.width; ++x) {
            auto* p = &image.rgba[pixel(image, x, y)];
            if (!p[3]) continue;
            for (unsigned c = 0; c < 3; ++c) p[c] = mix(p[c], op(p[c], c, x, y), strength);
        }
    }
}

std::uint64_t random_bits(std::uint64_t value) {
    value += UINT64_C(0x9e3779b97f4a7c15);
    value = (value ^ (value >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    value = (value ^ (value >> 27)) * UINT64_C(0x94d049bb133111eb);
    return value ^ (value >> 31);
}

int normal_sample(std::uint64_t seed) {
    int sum = 0;
    for (int i = 0; i < 12; ++i) {
        seed = random_bits(seed);
        sum += static_cast<int>(seed >> 56);
    }
    return sum - 1530;
}

constexpr std::uint16_t srgb_to_linear[] = {
    0, 20, 40, 60, 80, 99, 119, 139, 159, 179, 199, 219, 241, 264, 288, 313,
    340, 367, 396, 427, 458, 491, 526, 562, 599, 637, 677, 718, 761, 805, 851, 898,
    947, 997, 1048, 1101, 1156, 1212, 1270, 1330, 1391, 1453, 1517, 1583, 1651, 1720, 1790, 1863,
    1937, 2013, 2090, 2170, 2250, 2333, 2418, 2504, 2592, 2681, 2773, 2866, 2961, 3058, 3157, 3258,
    3360, 3464, 3570, 3678, 3788, 3900, 4014, 4129, 4247, 4366, 4488, 4611, 4736, 4864, 4993, 5124,
    5257, 5392, 5530, 5669, 5810, 5953, 6099, 6246, 6395, 6547, 6700, 6856, 7014, 7174, 7335, 7500,
    7666, 7834, 8004, 8177, 8352, 8528, 8708, 8889, 9072, 9258, 9445, 9635, 9828, 10022, 10219, 10417,
    10619, 10822, 11028, 11235, 11446, 11658, 11873, 12090, 12309, 12530, 12754, 12980, 13209, 13440, 13673, 13909,
    14146, 14387, 14629, 14874, 15122, 15371, 15623, 15878, 16135, 16394, 16656, 16920, 17187, 17456, 17727, 18001,
    18277, 18556, 18837, 19121, 19407, 19696, 19987, 20281, 20577, 20876, 21177, 21481, 21787, 22096, 22407, 22721,
    23038, 23357, 23678, 24002, 24329, 24658, 24990, 25325, 25662, 26001, 26344, 26688, 27036, 27386, 27739, 28094,
    28452, 28813, 29176, 29542, 29911, 30282, 30656, 31033, 31412, 31794, 32179, 32567, 32957, 33350, 33745, 34143,
    34544, 34948, 35355, 35764, 36176, 36591, 37008, 37429, 37852, 38278, 38706, 39138, 39572, 40009, 40449, 40891,
    41337, 41785, 42236, 42690, 43147, 43606, 44069, 44534, 45002, 45473, 45947, 46423, 46903, 47385, 47871, 48359,
    48850, 49344, 49841, 50341, 50844, 51349, 51858, 52369, 52884, 53401, 53921, 54445, 54971, 55500, 56032, 56567,
    57105, 57646, 58190, 58737, 59287, 59840, 60396, 60955, 61517, 62082, 62650, 63221, 63795, 64372, 64952, 65535,
};

int to_srgb(int value) {
    const auto* end = srgb_to_linear + 256;
    const auto* high = std::lower_bound(srgb_to_linear, end, std::clamp(value, 0, 65535));
    if (high == srgb_to_linear) return 0;
    if (high == end) return 255;
    return static_cast<int>(high - srgb_to_linear) - (value - high[-1] <= *high - value ? 1 : 0);
}

unsigned cfa(int x, int y) {
    return (y & 1) ? ((x & 1) ? 2 : 1) : ((x & 1) ? 1 : 0);
}

int poisson(int mean, std::uint64_t seed) {
    constexpr std::uint64_t unit = UINT64_C(1) << 31;
    int total = 0;
    while (mean > 0) {
        const auto segment = std::min(mean, 10);
        auto cutoff = unit;
        for (int i = 0; i < segment; ++i) cutoff = (cutoff * 790015084) >> 31;  // exp(-1), Q31
        auto product = unit;
        int draws = 0;
        do {
            seed = random_bits(seed);
            product = (product * ((seed >> 33) + 1)) >> 31;
            ++draws;
        } while (product > cutoff && draws < 128);
        total += draws - 1;
        mean -= segment;
    }
    return total;
}

void simulate_sensor(Image& image, const Json& op, int strength, std::uint64_t seed, const Deadline& deadline) {
    const int photon_budget = param(op, "photons", 64, 16, 1024);
    const int shot = param(op, "shot", 16, 0, 100);
    const int read = param(op, "readNoise", 8, 0, 100);
    if (!strength) return;
    const int w = static_cast<int>(image.width), h = static_cast<int>(image.height);
    std::vector<std::uint16_t> mosaic(static_cast<std::size_t>(w) * h);
    for (int y = 0; y < h; ++y) {
        deadline.check();
        for (int x = 0; x < w; ++x) {
            const auto p = static_cast<std::size_t>(y) * w + x;
            const int linear = srgb_to_linear[image.rgba[p * 4 + cfa(x, y)]];
            const int mean = (linear * photon_budget + 32767) / 65535;
            const auto spatial = random_bits(seed ^ p);
            int signal = linear;
            if (shot) signal += (poisson(mean, spatial) - mean) * 65535 / photon_budget * shot / 100;
            if (read) signal += normal_sample(spatial ^ UINT64_C(0xf942d309b16737a3)) * read / 4;
            mosaic[p] = static_cast<std::uint16_t>(std::clamp(signal, 0, 65535));
        }
    }
    for (int y = 0; y < h; ++y) {
        deadline.check();
        for (int x = 0; x < w; ++x) {
            const auto index = pixel(image, x, y);
            auto* current = &image.rgba[index];
            if (!current[3]) continue;
            int sum[3] = {}, weight[3] = {};
            for (int ny = std::max(0, y - 1); ny <= std::min(h - 1, y + 1); ++ny) {
                for (int nx = std::max(0, x - 1); nx <= std::min(w - 1, x + 1); ++nx) {
                    const auto near = pixel(image, nx, ny);
                    const auto color = cfa(nx, ny);
                    sum[color] += mosaic[near / 4] * image.rgba[near + 3];
                    weight[color] += image.rgba[near + 3];
                }
            }
            for (unsigned c = 0; c < 3; ++c) {
                if (c == cfa(x,y)) current[c] = mix(current[c], to_srgb(mosaic[index / 4]), strength);
                else if (weight[c]) current[c] = mix(current[c], to_srgb(sum[c] / weight[c]), strength);
            }
        }
    }
}

// Local detail bands use alpha-weighted sampling so fully transparent RGB cannot
// contaminate neighboring visible pixels.
void local_filter(Image& image, const std::string& kind, int amount, int strength, bool round_effects,
                  const Deadline& deadline) {
    const auto original = image.rgba;
    for (int y = 0; y < static_cast<int>(image.height); ++y) {
        deadline.check();
        for (int x = 0; x < static_cast<int>(image.width); ++x) {
            const auto index = pixel(image, x, y);
            const auto* current = original.data() + index;
            if (!current[3]) continue;
            int sums[4] = {}, weight = 0;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    const auto* near = original.data() + pixel(image,
                        std::clamp(x + dx, 0, static_cast<int>(image.width) - 1),
                        std::clamp(y + dy, 0, static_cast<int>(image.height) - 1));
                    weight += near[3];
                    for (int c = 0; c < 3; ++c) sums[c] += near[c] * near[3];
                    sums[3] += luma(near) * near[3];
                }
            }
            const int detail = luma(current) - sums[3] / weight;
            for (int c = 0; c < 3; ++c) {
                int delta = current[c] - sums[c] / weight;
                if (kind == "denoise") delta = -delta;
                if (kind == "edges") delta = std::abs(detail);
                if (kind == "texture" || kind == "luma_detail") delta = std::clamp(detail, -24, 24);
                if (round_effects) {
                    image.rgba[index + c] = static_cast<std::uint8_t>(
                        std::clamp(current[c] + round_divide(delta * amount * strength, 10000), 0, 255));
                } else {
                    image.rgba[index + c] = mix(current[c], current[c] + delta * amount / 100, strength);
                }
            }
        }
    }
}

constexpr int dct_basis[8][8] = {
    {1448, 1448, 1448, 1448, 1448, 1448, 1448, 1448},
    {2009, 1703, 1138, 400, -400, -1138, -1703, -2009},
    {1892, 784, -784, -1892, -1892, -784, 784, 1892},
    {1703, -400, -2009, -1138, 1138, 2009, 400, -1703},
    {1448, -1448, -1448, 1448, 1448, -1448, -1448, 1448},
    {1138, -2009, 400, 1703, -1703, -400, 2009, -1138},
    {784, -1892, 1892, -784, -784, 1892, -1892, 784},
    {400, -1138, 1703, -2009, 2009, -1703, 1138, -400},
};

void luma_frequency(Image& image, const Json& op, int strength, bool round_effects, const Deadline& deadline) {
    const int scaled = param(op, "gain", 8, -40, 40) * strength;
    const int gain = round_effects ? round_divide(scaled, 100) : scaled / 100;
    const int min_band = param(op, "minBand", 4, 3, 14);
    const int max_band = param(op, "maxBand", 12, min_band, 14);
    if (!gain) return;
    for (unsigned by = 0; by + 8 <= image.height; by += 8) {
        deadline.check();
        for (unsigned bx = 0; bx + 8 <= image.width; bx += 8) {
            int values[8][8], horizontal[8][8] = {}, band[8][8] = {}, vertical[8][8] = {};
            bool opaque = true;
            for (int y = 0; y < 8; ++y) {
                for (int x = 0; x < 8; ++x) {
                    const auto* p = &image.rgba[pixel(image, bx + x, by + y)];
                    opaque = opaque && p[3] == 255;
                    values[y][x] = luma(p) - 128;
                }
            }
            if (!opaque) continue;
            for (int y = 0; y < 8; ++y) {
                for (int u = 0; u < 8; ++u) {
                    for (int x = 0; x < 8; ++x) horizontal[y][u] += values[y][x] * dct_basis[u][x];
                    horizontal[y][u] /= 256;
                }
            }
            for (int v = 0; v < 8; ++v) {
                for (int u = 0; u < 8; ++u) {
                    if (u + v < min_band || u + v > max_band) continue;
                    for (int y = 0; y < 8; ++y) band[v][u] += horizontal[y][u] * dct_basis[v][y];
                    band[v][u] = band[v][u] / 4096 * gain / 100;
                }
            }
            for (int y = 0; y < 8; ++y) {
                for (int u = 0; u < 8; ++u) {
                    for (int v = 0; v < 8; ++v) vertical[y][u] += band[v][u] * dct_basis[v][y];
                    vertical[y][u] /= 4096;
                }
                for (int x = 0; x < 8; ++x) {
                    int delta = 0;
                    for (int u = 0; u < 8; ++u) delta += vertical[y][u] * dct_basis[u][x];
                    delta = std::clamp(round_effects ? round_divide(delta, 65536) : delta / 65536, -12, 12);
                    auto* p = &image.rgba[pixel(image, bx + x, by + y)];
                    for (unsigned c = 0; c < 3; ++c) p[c] = mix(p[c], p[c] + delta, 100);
                }
            }
        }
    }
}

std::int64_t coordinate(unsigned n, unsigned length) {
    return length < 2 ? 0 : static_cast<std::int64_t>(n) * 2000 / (length - 1) - 1000;
}

std::array<int, 4> sample(const Image& image, std::int64_t x, std::int64_t y) {
    constexpr int scale = 256;
    const auto w = static_cast<int>(image.width), h = static_cast<int>(image.height);
    x = std::clamp<std::int64_t>(x, 0, static_cast<std::int64_t>(w - 1) * scale);
    y = std::clamp<std::int64_t>(y, 0, static_cast<std::int64_t>(h - 1) * scale);
    const auto ix = static_cast<int>(x / scale), iy = static_cast<int>(y / scale);
    const auto dx = static_cast<int>(x % scale), dy = static_cast<int>(y % scale);
    const int weights[] = {(scale - dx) * (scale - dy), dx * (scale - dy),
                           (scale - dx) * dy, dx * dy};
    const int xs[] = {ix, std::min(ix + 1, w - 1), ix, std::min(ix + 1, w - 1)};
    const int ys[] = {iy, iy, std::min(iy + 1, h - 1), std::min(iy + 1, h - 1)};
    std::int64_t alpha = 0, rgb[3] = {};
    for (int i = 0; i < 4; ++i) {
        const auto* rgba = &image.rgba[pixel(image, xs[i], ys[i])];
        const std::int64_t contribution = weights[i] * rgba[3];
        alpha += contribution;
        for (int c = 0; c < 3; ++c) rgb[c] += contribution * rgba[c];
    }
    if (!alpha) return {};
    return {int((rgb[0] + alpha / 2) / alpha), int((rgb[1] + alpha / 2) / alpha),
            int((rgb[2] + alpha / 2) / alpha), int((alpha + 32768) / 65536)};
}

void lens(Image& image, const Json& op, int strength, const Deadline& deadline) {
    const int radial = param(op, "radial", 0, -50, 50) * strength / 100;
    const int perspective = param(op, "perspective", 0, -40, 40) * strength / 100;
    const int dispersion = param(op, "dispersion", 0, -20, 20) * strength / 100;
    if (!radial && !perspective && !dispersion) return;
    const auto original = image.rgba.size();
    Image out{image.width, image.height, std::vector<std::uint8_t>(original)};
    const auto cx = static_cast<std::int64_t>(image.width - 1) * 128;
    const auto cy = static_cast<std::int64_t>(image.height - 1) * 128;
    for (unsigned y = 0; y < image.height; ++y) {
        deadline.check();
        for (unsigned x = 0; x < image.width; ++x) {
            const auto u = coordinate(x, image.width), v = coordinate(y, image.height);
            const auto radius = u * u + v * v;
            const auto f = 1000000 + radius * radial / 100 + v * perspective * 10;
            const auto dx = x * INT64_C(256) - cx, dy = y * INT64_C(256) - cy;
            const auto sx = cx + dx * f / 1000000, sy = cy + dy * f / 1000000;
            auto color = sample(image, sx, sy);
            if (dispersion && color[3]) {
                const auto ox = dx * dispersion / 2000, oy = dy * dispersion / 2000;
                const auto red = sample(image, sx + ox, sy + oy);
                const auto blue = sample(image, sx - ox, sy - oy);
                if (red[3]) color[0] = red[0];
                if (blue[3]) color[2] = blue[2];
            }
            const auto index = pixel(out, x, y);
            for (int c = 0; c < 4; ++c) out.rgba[index + c] = static_cast<std::uint8_t>(color[c]);
        }
    }
    image = std::move(out);
}

}

void orient(Image& image, unsigned orientation, const Deadline& deadline) {
    if (orientation < 2 || orientation > 8) return;
    const bool transpose = orientation >= 5;
    Image out{transpose ? image.height : image.width, transpose ? image.width : image.height,
              std::vector<std::uint8_t>(image.rgba.size())};
    for (unsigned y = 0; y < image.height; ++y) {
        deadline.check();
        for (unsigned x = 0; x < image.width; ++x) {
            auto tx = transpose ? y : x;
            auto ty = transpose ? x : y;
            if (orientation == 2 || orientation == 3 || orientation == 6 || orientation == 7) tx = out.width - 1 - tx;
            if (orientation == 3 || orientation == 4 || orientation == 7 || orientation == 8) ty = out.height - 1 - ty;
            std::copy_n(image.rgba.data() + pixel(image, x, y), 4, out.rgba.data() + pixel(out, tx, ty));
        }
    }
    image = std::move(out);
}

void apply_operators(Image& image, const Json& preset, const Deadline& deadline) {
    const int strength = param(preset, "strength", 100, 0, 100);
    const bool round_effects = preset.at("pipelineVersion") == "1.1.0";
    auto seed = preset.at("seed").get<std::uint64_t>();
    for (const auto& op : preset.at("operators")) {
        deadline.check();
        seed = random_bits(seed);
        const auto kind = op.at("id").get<std::string>();
        if (!op.value("enabled", true)) continue;
        const int amount = param(op, "amount", 20, -100, 400);
        if (kind == "exposure" || kind == "white_balance" || kind == "crf") {
            std::array<int, 3> scale{};
            scale.fill(100 + amount);
            if (kind == "white_balance") scale = { param(op, "red", 100, 0, 500),
                param(op, "green", 100, 0, 500), param(op, "blue", 100, 0, 500) };
            if (!strength) continue;
            per_pixel(image, strength, deadline, [&](int v, unsigned c, unsigned, unsigned) {
                if (kind == "crf") return v + (2 * v - 255) * v * (255 - v) * amount / 1625625;
                return to_srgb(srgb_to_linear[v] * scale[c] / 100);
            });
        } else if (kind == "vignette") {
            if (!strength) continue;
            per_pixel(image, strength, deadline, [&](int v, unsigned, unsigned x, unsigned y) {
                const auto dx = coordinate(x, image.width), dy = coordinate(y, image.height);
                return v - static_cast<int>(v * (dx * dx + dy * dy) * amount / 200000000);
            });
        } else if (kind == "sensor") {
            simulate_sensor(image, op, strength, seed, deadline);
        } else if (kind == "lens") {
            lens(image, op, strength, deadline);
        } else if (kind == "luma_frequency") {
            luma_frequency(image, op, strength, round_effects, deadline);
        } else if (kind == "read_noise") {
            if (!strength) continue;
            per_pixel(image, strength, deadline, [&](int v, unsigned c, unsigned x, unsigned y) {
                const auto spatial = static_cast<std::uint64_t>(y) * image.width + x;
                return v + normal_sample(seed ^ (spatial * 4 + c)) * amount / 25600;
            });
        } else if (kind == "sharpen" || kind == "denoise" || kind == "texture" ||
                   kind == "edges" || kind == "luma_detail") {
            if (strength) local_filter(image, kind, amount, strength, round_effects, deadline);
        } else {
            throw std::invalid_argument("unknown operator: " + kind);
        }
    }
}

}
