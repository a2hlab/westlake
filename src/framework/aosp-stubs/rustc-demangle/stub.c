#include <stddef.h>
char* rustc_demangle(const char *mangled __attribute__((unused)),
                     char *buf __attribute__((unused)),
                     size_t *len __attribute__((unused)),
                     int *status __attribute__((unused))) {
    if (status) *status = -2;
    return (void*)0;
}
