#include "probe.h"

_Static_assert(__STDC_VERSION__ >= 201710L, "C17 is required");

size_t fm_probe_count(const unsigned char *data, size_t length, unsigned char value) {
    size_t matches = 0;
    for (size_t i = 0; i < length; ++i) {
        if (data[i] == value) {
            ++matches;
        }
    }
    return matches;
}
