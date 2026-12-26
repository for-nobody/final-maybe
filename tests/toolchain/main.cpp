#include "probe.h"

#include <algorithm>
#include <cstddef>
#include <iostream>
#include <span>

static_assert(__cplusplus >= 202002L, "C++20 is required");

int main() {
    constexpr unsigned char bytes[] = {0x00, 0xff, 0x80, 0x0a, 0x00, 0xff};
    const std::span<const unsigned char> data{bytes};
    // Compare all prefixes, including zero length and embedded NULs, even in Release.
    for (std::size_t size = 0; size <= data.size(); ++size) {
        const auto prefix = data.first(size);
        for (unsigned int value = 0; value < 256; ++value) {
            const auto byte = static_cast<unsigned char>(value);
            const auto expected = static_cast<std::size_t>(std::ranges::count(prefix, byte));
            if (fm_probe_count(prefix.data(), prefix.size(), byte) != expected) {
                std::cerr << "C/C++ mismatch at length " << size << ", byte " << value << '\n';
                return 1;
            }
        }
    }
    return 0;
}
