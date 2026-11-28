#include "image_processing_core.h"
#include "digest.hpp"

#include <array>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <nlohmann/json.hpp>

namespace fs = std::filesystem;
using Json = nlohmann::json;

namespace {

std::vector<uint8_t> read_bytes(const fs::path& path, std::uintmax_t limit) {
    const auto size = fs::file_size(path);
    if (!size || size > limit) throw std::runtime_error("input exceeds size limit or is empty");
    std::vector<uint8_t> bytes(static_cast<std::size_t>(size));
    std::ifstream stream(path, std::ios::binary);
    if (!stream.read(reinterpret_cast<char*>(bytes.data()), static_cast<std::streamsize>(bytes.size())) ||
        stream.peek() != std::char_traits<char>::eof()) throw std::runtime_error("input changed or could not be read");
    return bytes;
}

std::string hash_file(const fs::path& path) {
    std::ifstream stream(path, std::ios::binary);
    if (!stream) throw std::runtime_error("could not verify file");
    ipc::Sha256 hash;
    std::array<uint8_t, 65536> buffer;
    while (stream.read(reinterpret_cast<char*>(buffer.data()), buffer.size()) || stream.gcount()) {
        hash.update(buffer.data(), static_cast<std::size_t>(stream.gcount()));
    }
    if (!stream.eof() || stream.bad()) throw std::runtime_error("could not verify file");
    return hash.finish();
}

class Staging {
public:
    explicit Staging(const fs::path& directory) {
        const auto nonce = std::chrono::steady_clock::now().time_since_epoch().count();
        for (int attempt = 0; attempt < 100; ++attempt) {
            root_ = directory / (".ipc-" + std::to_string(nonce) + "-" + std::to_string(attempt));
            if (fs::create_directory(root_)) return;
        }
        throw std::runtime_error("could not create staging directory");
    }
    ~Staging() {
        std::error_code error;
        fs::remove(root_ / "pending", error);
        fs::remove(root_, error);
    }
    void publish(const fs::path& destination, const uint8_t* data, std::size_t size,
                 const fs::path* source = nullptr, const std::string& source_hash = {}) const {
        const auto pending = root_ / "pending";
        try {
            std::ofstream stream(pending, std::ios::binary | std::ios::trunc);
            stream.write(reinterpret_cast<const char*>(data), static_cast<std::streamsize>(size));
            stream.close();
            if (!stream || hash_file(pending) != ipc::sha256(data, size)) {
                throw std::runtime_error("staged output failed verification");
            }
            if (source && hash_file(*source) != source_hash) throw std::runtime_error("source changed during processing");
            // Linking the completed staging file atomically publishes without replacing any existing name.
            fs::create_hard_link(pending, destination);
        } catch (...) {
            std::error_code error;
            fs::remove(pending, error);
            throw;
        }
        std::error_code error;
        fs::remove(pending, error);
        if (error) throw std::runtime_error("could not release completed staging file");
    }
private:
    fs::path root_;
};

struct Result {
    ipc_result value{};
    ~Result() { ipc_release_result(&value); }
};

int run(const std::vector<fs::path>& args) {
    if (args.size() < 6 || args[1] != "--preset" || args[3] != "--output") {
        std::cerr << "Usage: image-process --preset <preset.json> --output <directory> <input>...\n";
        return 2;
    }
    const auto recipe_bytes = read_bytes(args[2], 65536);
    const std::string recipe(recipe_bytes.begin(), recipe_bytes.end());
    if (recipe.find('\0') != std::string::npos) throw std::runtime_error("preset contains a null byte");
    const Json preset = Json::parse(recipe);
    const auto directory = fs::absolute(args[4]);
    fs::create_directories(directory);
    const auto manifest_path = directory / "image-processing-manifest.json";
    if (fs::symlink_status(manifest_path).type() != fs::file_type::not_found) {
        throw std::runtime_error("output already contains a manifest, choose a fresh directory");
    }
    Staging staging(directory);
    Json manifests = Json::array();
    bool failed = false;
    for (std::size_t i = 5; i < args.size(); ++i) {
        const auto& path = args[i];
        const auto started = std::chrono::steady_clock::now();
        Json record = {{"input", path.filename().u8string()}};
        try {
            const auto bytes = read_bytes(path, 64 * 1024 * 1024);
            Result result;
            const ipc_limits limits{40'000'000, 60'000, nullptr, nullptr};
            const auto status = ipc_process(bytes.data(), bytes.size(), recipe.c_str(), &limits, &result.value);
            if (status != IPC_OK) {
                throw std::runtime_error(result.value.error ? result.value.error : "processing failed");
            }
            record.update(Json::parse(result.value.manifest_json));
            auto filename = path.filename().stem();
            filename += fs::u8path(".processed-" + std::to_string(i - 4) + "." + record.at("format").get<std::string>());
            staging.publish(directory / filename, result.value.data, result.value.size, &path,
                            record.at("sourceSha256").get<std::string>());
            record["output"] = filename.u8string();
            record["status"] = "ok";
        } catch (const std::exception& error) {
            failed = true;
            record["status"] = "failed";
            record["error"] = error.what();
            std::cerr << path.filename().u8string() << ": " << error.what() << '\n';
        }
        record["elapsedMs"] = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - started).count();
        manifests.push_back(std::move(record));
    }
    const auto payload = Json{{"pipelineVersion", preset.at("pipelineVersion")},
        {"presetSchemaVersion", preset.at("presetSchemaVersion")}, {"seed", preset.at("seed")},
        {"preset", preset}, {"files", manifests}}.dump(2) + "\n";
    staging.publish(manifest_path, reinterpret_cast<const uint8_t*>(payload.data()), payload.size());
    return failed ? 1 : 0;
}

}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    try {
        return run(std::vector<fs::path>(argv, argv + argc));
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
