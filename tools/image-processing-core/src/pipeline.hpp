#pragma once

#include "codecs.hpp"
#include "image_processing_core.h"

#include <chrono>
#include <cstdint>
#include <nlohmann/json.hpp>
#include <stdexcept>

namespace ipc {

using Json = nlohmann::json;

struct Cancelled : std::runtime_error { using std::runtime_error::runtime_error; };
struct TimedOut : std::runtime_error { using std::runtime_error::runtime_error; };

class Deadline {
public:
    explicit Deadline(const ipc_limits& limits);
    void check() const;
private:
    ipc_limits limits_;
    std::chrono::steady_clock::time_point expiry_;
};

void apply_operators(Image& image, const Json& preset, const Deadline& deadline);
void orient(Image& image, unsigned orientation, const Deadline& deadline);

}
