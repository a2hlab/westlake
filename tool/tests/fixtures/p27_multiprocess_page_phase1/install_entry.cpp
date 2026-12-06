#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/stat.h>
#include <cstring>
#include <vector>
#include <unistd.h>
#include "apk_page_process.h"

extern "C" int oh_adapter_install_apk_with_manifest(
    const char* apkPath, int userId, char* outJsonBuf, int outJsonBufSize);
#ifdef P27_HOST_REAL_APK
extern "C" void oh_adapter_bind_apk_read_views(const char*, const uint8_t*, size_t, int);
extern "C" int oh_adapter_probe_page_apk(const char* apkPath);
extern "C" int oh_adapter_install_apk_page_manifest(
    const char* apkPath, int userId, char* outJsonBuf, int outJsonBufSize, bool pageEnabled, uid_t expectedOwner);
#endif

int projectBms(const char* inputPath, bool pageActive);

int main(int argc, char** argv)
{
    if (argc == 4 && std::strcmp(argv[1], "--project-bms") == 0) {
        return projectBms(argv[2], std::strcmp(argv[3], "on") == 0);
    }
#ifdef P27_HOST_REAL_APK
    if (argc == 4 && std::strcmp(argv[1], "--probe-page-apk-bound") == 0) {
        const int fd = std::atoi(argv[3]);
        struct stat st {};
        if (fstat(fd, &st) != 0) return 2;
        oh_adapter_bind_apk_read_views(argv[2], nullptr, static_cast<size_t>(st.st_size), fd);
        const int result = oh_adapter_probe_page_apk(argv[2]);
        oh_adapter_bind_apk_read_views(nullptr, nullptr, 0, -1);
        std::printf("%d\n", result);
        return result == 0 ? 0 : 3;
    }
#endif
    if (argc < 2 || argc > 3) return 2;
#ifdef P27_HOST_REAL_APK
    if (argc == 3 && std::strcmp(argv[1], "--probe-page-apk") == 0) {
        const int result = oh_adapter_probe_page_apk(argv[2]);
        std::printf("%d\n", result);
        return result == 0 ? 0 : 3;
    }
#endif

    const auto generate = [&](char* output, int size) {
        if (argc == 2) return oh_adapter_install_apk_with_manifest(argv[1], 100, output, size);
        if (std::strcmp(argv[1], "--page-fixture") == 0) {
            return oh_adapter::BuildApkManifestJson(argv[2], argv[2], 100, output, size, true);
        }
#ifdef P27_HOST_REAL_APK
        if (std::strcmp(argv[1], "--page-apk") == 0) {
            return oh_adapter_install_apk_page_manifest(argv[2], 100, output, size, true, getuid());
        }
#endif
        return -9;
    };
    std::vector<char> output(1);
    int rc = generate(output.data(), output.size());
    if (rc > 0 && rc <= (16 << 20)) {
        output.resize(rc);
        rc = generate(output.data(), output.size());
    }
    if (rc != 0) {
        std::fprintf(stderr, "live adapter entry returned %d\n", rc);
        return 3;
    }
    std::puts(output.data());
    return 0;
}
