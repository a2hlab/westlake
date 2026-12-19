#include <cstdlib>
#include <cstdio>
#include <vector>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

extern "C" void oh_adapter_bind_apk_read_views(const char *, const unsigned char *, size_t, int);
extern "C" int oh_adapter_verify_apk_install_set(const char *const *, size_t, unsigned, bool, char *, size_t);

int main(int argc, char **argv)
{
    if (argc < 4) return 2;
    std::vector<const char *> paths;
    for (int i = 3; i < argc; ++i) {
        const int fd = open(argv[i], O_RDONLY | O_CLOEXEC);
        struct stat st {};
        if (fd < 0 || fstat(fd, &st) != 0 || st.st_size <= 0) return 2;
        void *data = mmap(nullptr, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        if (close(fd) != 0 || data == MAP_FAILED) return 2;
        paths.push_back(argv[i]);
        oh_adapter_bind_apk_read_views(argv[i], static_cast<const unsigned char *>(data), st.st_size, -1);
    }
    char fingerprint[65]{};
    const auto rc = oh_adapter_verify_apk_install_set(paths.data(), paths.size(), std::strtoul(argv[1], nullptr, 10),
        argv[2][0] == '1', fingerprint, sizeof(fingerprint));
    if (rc == 0) std::puts(fingerprint);
    return rc == 0 ? 0 : 1;
}
