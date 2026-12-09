/* oh-shim common: real subset port of libselinux procattr getcon()/freecon().
 * Semantics identical to libselinux: getcon() returns the caller's SELinux
 * context read from /proc/self/attr/current in a malloc'd buffer — which is
 * precisely how libselinux implements it on Linux. Used by ipc_skeleton.cpp
 * GetSid() — the single selinux call site in the ported ipc source set. */
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int getcon(char **con)
{
    if (con == NULL) {
        return -1;
    }
    *con = NULL;
    int fd = open("/proc/self/attr/current", O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        return -1;
    }
    char buf[256];
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) {
        return -1;
    }
    buf[n] = '\0';
    /* kernel may include a trailing NUL / newline inside the payload */
    size_t len = strnlen(buf, (size_t)n);
    char *out = (char *)malloc(len + 1);
    if (out == NULL) {
        return -1;
    }
    memcpy(out, buf, len);
    out[len] = '\0';
    *con = out;
    return 0;
}

void freecon(char *con)
{
    free(con);
}
