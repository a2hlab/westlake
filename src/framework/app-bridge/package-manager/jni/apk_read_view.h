#ifndef OH_ADAPTER_APK_READ_VIEW_H
#define OH_ADAPTER_APK_READ_VIEW_H

#include <unzip.h>

#ifdef OH_ADAPTER_APK_READ_VIEWS
#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <limits>
#include <new>
#include <vector>
#include <unistd.h>
#endif

namespace oh_adapter {

#ifdef OH_ADAPTER_APK_READ_VIEWS
// ABI shared with libbms. A binding lives only inside the synchronous
// admission call on the current thread. Its storage is owned by libbms.
struct ApkReadView {
    const char *path;
    const uint8_t *bytes;
    size_t size;
    int fd;
};

inline thread_local std::vector<ApkReadView> apkReadViews;

inline const ApkReadView *FindApkReadView(const char *path)
{
    for (const auto &view : apkReadViews) {
        if (std::strcmp(path, view.path) == 0) {
            return &view;
        }
    }
    return nullptr;
}

struct ApkReadCursor {
    const ApkReadView &view;
    size_t offset = 0;
    bool error = false;
};

inline voidpf ZCALLBACK ReadViewOpen(voidpf context, const void *, int mode)
{
    if ((mode & ZLIB_FILEFUNC_MODE_READWRITEFILTER) != ZLIB_FILEFUNC_MODE_READ) {
        return nullptr;
    }
    return new (std::nothrow) ApkReadCursor {*static_cast<const ApkReadView *>(context)};
}

inline uLong ZCALLBACK ReadViewRead(voidpf, voidpf stream, void *out, uLong count)
{
    auto &cursor = *static_cast<ApkReadCursor *>(stream);
    const size_t bytes = std::min<size_t>(count, cursor.view.size - cursor.offset);
    if (cursor.view.bytes != nullptr) {
        std::memcpy(out, cursor.view.bytes + cursor.offset, bytes);
        cursor.offset += bytes;
        return static_cast<uLong>(bytes);
    }
    ssize_t result;
    do {
        result = pread(cursor.view.fd, out, bytes, static_cast<off_t>(cursor.offset));
    } while (result < 0 && errno == EINTR);
    if (result < 0) {
        cursor.error = true;
        return 0;
    }
    cursor.offset += static_cast<size_t>(result);
    return static_cast<uLong>(result);
}

inline ZPOS64_T ZCALLBACK ReadViewTell(voidpf, voidpf stream)
{
    return static_cast<ApkReadCursor *>(stream)->offset;
}

inline long ZCALLBACK ReadViewSeek(voidpf, voidpf stream, ZPOS64_T offset, int origin)
{
    auto &cursor = *static_cast<ApkReadCursor *>(stream);
    size_t base = 0;
    switch (origin) {
        case ZLIB_FILEFUNC_SEEK_SET: break;
        case ZLIB_FILEFUNC_SEEK_CUR: base = cursor.offset; break;
        case ZLIB_FILEFUNC_SEEK_END: base = cursor.view.size; break;
        default: return -1;
    }
    // Minizip passes negative relative seeks through its unsigned offset ABI.
    if (offset > static_cast<ZPOS64_T>(std::numeric_limits<int64_t>::max())) {
        const ZPOS64_T back = ZPOS64_T{0} - offset;
        if (back > base) {
            return -1;
        }
        cursor.offset = base - static_cast<size_t>(back);
        return 0;
    }
    if (offset > cursor.view.size - base) {
        return -1;
    }
    cursor.offset = base + static_cast<size_t>(offset);
    return 0;
}

inline int ZCALLBACK ReadViewClose(voidpf, voidpf stream)
{
    delete static_cast<ApkReadCursor *>(stream);
    return 0;
}

inline int ZCALLBACK ReadViewError(voidpf, voidpf stream)
{
    return static_cast<ApkReadCursor *>(stream)->error ? 1 : 0;
}
inline uLong ZCALLBACK ReadViewWrite(voidpf, voidpf, const void *, uLong) { return 0; }
#endif

inline unzFile OpenApkInput(const char *path)
{
#ifdef OH_ADAPTER_APK_READ_VIEWS
    if (!apkReadViews.empty()) {
        const auto *view = FindApkReadView(path);
        if (view == nullptr) {
            return nullptr;
        }
        zlib_filefunc64_def funcs {
            ReadViewOpen, ReadViewRead, ReadViewWrite, ReadViewTell, ReadViewSeek, ReadViewClose,
            ReadViewError, const_cast<ApkReadView *>(view),
        };
        return unzOpen2_64(path, &funcs);
    }
#endif
    return unzOpen(path);
}
} // namespace oh_adapter

#endif
