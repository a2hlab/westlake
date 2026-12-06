#include <openssl/evp.h>

#include <cstdio>
#include <memory>

#ifdef OH_ADAPTER_APK_READ_VIEWS
#include "apk_read_view.h"

extern "C" void oh_adapter_bind_apk_read_views(const char *path, const uint8_t *bytes, size_t size, int fd)
{
    if (path == nullptr) {
        oh_adapter::apkReadViews.clear();
        return;
    }
    oh_adapter::apkReadViews.push_back({path, bytes, size, fd});
}
#endif

// Used for path preflight and for authenticating the installer-owned bytes
// that BMS later deploys.
extern "C" int oh_adapter_apk_sha256(const char *path, char *hex, int hexSize)
{
    if (path == nullptr || hex == nullptr || hexSize < 65) {
        return -1;
    }
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> ctx(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    if (!ctx || EVP_DigestInit_ex(ctx.get(), EVP_sha256(), nullptr) != 1) {
        return -1;
    }
#ifdef OH_ADAPTER_APK_READ_VIEWS
    if (!oh_adapter::apkReadViews.empty()) {
        const auto *view = oh_adapter::FindApkReadView(path);
        if (view == nullptr) {
            return -1;
        }
        if (view->bytes != nullptr && EVP_DigestUpdate(ctx.get(), view->bytes, view->size) != 1) {
            return -1;
        }
        if (view->bytes == nullptr) {
            uint8_t buffer[32768];
            size_t offset = 0;
            while (offset < view->size) {
                const size_t size = std::min(sizeof(buffer), view->size - offset);
                const ssize_t readSize = pread(view->fd, buffer, size, static_cast<off_t>(offset));
                if (readSize < 0 && errno == EINTR) {
                    continue;
                }
                if (readSize <= 0 || EVP_DigestUpdate(ctx.get(), buffer, static_cast<size_t>(readSize)) != 1) {
                    return -1;
                }
                offset += static_cast<size_t>(readSize);
            }
        }
    } else
#endif
    {
        const auto closeFile = [](FILE *file) { std::fclose(file); };
        std::unique_ptr<FILE, decltype(closeFile)> file(std::fopen(path, "rb"), closeFile);
        if (!file) {
            return -1;
        }
        unsigned char buffer[32768];
        size_t size;
        while ((size = std::fread(buffer, 1, sizeof(buffer), file.get())) != 0) {
            if (EVP_DigestUpdate(ctx.get(), buffer, size) != 1) {
                return -1;
            }
        }
        if (std::ferror(file.get())) {
            return -1;
        }
    }
    unsigned char digest[32];
    unsigned int length = 0;
    if (EVP_DigestFinal_ex(ctx.get(), digest, &length) != 1 || length != sizeof(digest)) {
        return -1;
    }
    constexpr char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < sizeof(digest); ++i) {
        hex[2 * i] = digits[digest[i] >> 4];
        hex[2 * i + 1] = digits[digest[i] & 0xf];
    }
    hex[64] = '\0';
    return 0;
}
