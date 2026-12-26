#ifndef FM_TOOLCHAIN_PROBE_H
#define FM_TOOLCHAIN_PROBE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

size_t fm_probe_count(const unsigned char *data, size_t length, unsigned char value);

#ifdef __cplusplus
}
#endif

#endif
