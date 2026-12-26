// FinalMaybe toolchain smoke test. This tiny test vector is NOT a snapshot format.
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <string_view>

namespace fs = std::filesystem;
#ifdef _WIN32
constexpr auto host = "Windows";
#else
constexpr auto host = "Linux";
#endif

std::string sample(std::string_view origin) {
    if (origin != "Windows" && origin != "Linux") throw std::runtime_error("bad source OS");
    std::string bytes = "FinalMaybe M0/";
    bytes += origin;
    bytes += "\r\n";
    // This includes NUL, LF, CR, Ctrl-Z and non-UTF-8 byte sequences.
    for (unsigned int i = 0; i < 256; ++i)
        bytes.push_back(static_cast<char>(static_cast<unsigned char>(i)));
    return bytes;
}

void write_sample(const fs::path& file) {
    std::ofstream output(file, std::ios::binary | std::ios::trunc);
    const auto bytes = sample(host);
    output.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    output.close();
    if (!output) throw std::runtime_error("failed to save synthetic sample");
}

void verify(const fs::path& file, std::string_view origin) {
    const auto expected = sample(origin);
    if (fs::file_size(file) != expected.size()) throw std::runtime_error("wrong byte count");
    std::ifstream input(file, std::ios::binary);
    if (!input) throw std::runtime_error("cannot open synthetic sample");
    const std::string actual{std::istreambuf_iterator<char>{input}, std::istreambuf_iterator<char>{}};
    if (input.bad() || actual != expected) throw std::runtime_error("unexpected bytes or source OS");
    std::cout << origin << " -> " << host << " verified " << actual.size() << " bytes\n";
}

int main(int argc, char** argv) try {
    const std::string_view mode = argc > 1 ? argv[1] : "";
    if (argc == 2 && mode == "self") {
        const fs::path area = fs::path{u8"测试 目录"} / u8"模型 🐦";
        fs::create_directories(area / "empty");
        const auto file = area / u8"带空格 文件.bin";
        write_sample(file);
        verify(file, host);
        if (!fs::is_empty(area / "empty")) throw std::runtime_error("empty directory check failed");
        std::ofstream zero(area / "no_extension", std::ios::binary | std::ios::trunc);
        zero.close();
        if (!zero || fs::file_size(area / "no_extension") != 0)
            throw std::runtime_error("empty file check failed");
    } else if (argc == 2 && mode == "write") {
        write_sample("local.bin");
    } else if (argc == 4 && mode == "verify") {
        verify(argv[2], argv[3]);
    } else {
        throw std::runtime_error("expected self, write, or verify <file> Windows|Linux");
    }
    return 0;
} catch (const std::exception& error) {
    std::cerr << "FAIL: " << error.what() << '\n';
    return 1;
}
