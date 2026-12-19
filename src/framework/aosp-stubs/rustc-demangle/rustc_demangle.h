#pragma once
#ifdef __cplusplus
extern "C" {
#endif
char* rustc_demangle(const char *mangled, char *buf, size_t *len, int *status);
#ifdef __cplusplus
}
#endif
