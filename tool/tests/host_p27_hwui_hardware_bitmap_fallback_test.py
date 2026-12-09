#!/usr/bin/env python3
"""Compile patched AOSP HWUI methods with recording EGL, gralloc and Skia boundaries."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
AOSP_DEFAULT = Path("~/aosp")
HWUI = Path("frameworks/base/libs/hwui")
COMPILED_FILES = (HWUI / "HardwareBitmapUploader.cpp", HWUI / "hwui/Bitmap.cpp")
FILES = (*COMPILED_FILES, *(HWUI / name for name in (
    "Gainmap.cpp", "Gainmap.h", "jni/ImageDecoder.cpp", "jni/BitmapFactory.cpp", "jni/Bitmap.cpp",
)))
REGISTRY = "build/inner/apply_aosp_native_patches.sh"
MUTANTS = [
    ("HB1", 0, "if (usingGL && sEglNativeBufferUnsupported.load(std::memory_order_relaxed))",
     "if (false)"),
    ("HB2", 0, "if (err == EGL_BAD_PARAMETER)", "if (true)"),
    ("HB3", 1, "dest->setImmutable();", "(void)dest;"),
    ("HB4", 1, "if (!computeAllocationSize(rowBytes, bitmap.height(), &size))",
     "if (computeAllocationSize(rowBytes, bitmap.height(), &size) && false)"),
    ("HB5", 1, "if (hw) return hw;", "(void)hw;"),
    ("HB6", 0, "sEglNativeBufferUnsupported.store(false, std::memory_order_relaxed);", "/* keep latch */"),
]

GAINMAP_MUTANTS = (
    ("GM-null", "if (hardwareDestination) {",
     "return nullptr;\n    if (hardwareDestination) {", "software"),
    ("GM-drop-source", "return srcGainmap;", "return {};", "upload-failure"),
    ("GM-always-hardware", "if (hardwareDestination) {", "if (true) {", "software"),
)
JNI_CALLS = (
    ("GM-JNI-ImageDecoder", "jni/ImageDecoder.cpp", "nativeBitmap->gainmap()", "hwBitmap"),
    ("GM-JNI-BitmapFactory", "jni/BitmapFactory.cpp", "gainmap", "hardwareBitmap"),
    ("GM-JNI-Bitmap-copy", "jni/Bitmap.cpp", "original.gainmap()", "bitmap"),
)

JNI_BLOCKS = (
    (r"^\s*if \(isHardware\) \{(?=\n +sk_sp<Bitmap> hwBitmap)",
     "if (nativeBitmap->hasGainmap()) {",
     "const int kHardware_Allocator = 3, allocator = 0; const SkBitmap bm;"),
    (r"^\s*if \(isHardware\) \{(?=\n +sk_sp<Bitmap> hardwareBitmap)",
     "if (hasGainmap) {",
     "const SkBitmap outputBitmap; const auto gainmap = nativeBitmap->gainmap();"),
    (r"^\s*if \(dstConfigHandle == GraphicsJNI::hardwareLegacyBitmapConfig\(\)\)",
     "if (hasGainmap) {",
     "const SkBitmap src; const Bitmap& original = *nativeBitmap; const int dstConfigHandle = 1;"),
)
HWUI_REGISTRATIONS = "".join(f'        "{relative}.patch"\n' for relative in sorted(FILES))
A2C_ORDER_MUTANT = "GM-A2C-order"
DEBUGGERD_FILES = (
    "system/core/debuggerd/handler/debuggerd_handler.cpp",
    "system/core/debuggerd/tombstoned/tombstoned_client.cpp",
    "system/core/debuggerd/Android.bp",
)

STUBS = r'''
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <limits>
#include <memory>
#include <vector>
#define ATRACE_CALL() ((void)0)
#define ATRACE_FORMAT(...) ((void)0)
#define ALOGW(...) logWarning(__VA_ARGS__)
#define ALOGE_IF(...) ((void)0)
#define LOG_ALWAYS_FATAL_IF(cond, ...) do { if (cond) std::abort(); } while (0)
template<class T> using sk_sp = std::shared_ptr<T>;
static int warnings, allocCalls, liveBuffers, heapCalls, vkCalls, destroyCalls, formatCalls;
template<class... Args> void logWarning(Args&&...) { ++warnings; }
static bool grallocFail, readFail, heapFail, readSucceeded, frozenAfterCopy;
using EGLint = int;
using EGLDisplay = int;
using EGLClientBuffer = void*;
using EGLSyncKHR = int;
constexpr int EGL_NO_DISPLAY = 0, EGL_NO_IMAGE_KHR = 0, EGL_NO_SYNC_KHR = 0;
constexpr EGLint EGL_SUCCESS = 0x3000, EGL_BAD_PARAMETER = 0x300c, EGL_BAD_ALLOC = 0x3003;
constexpr EGLint EGL_CONTEXT_LOST = 0x300e;
constexpr int GL_TEXTURE_2D = 0, EGL_SYNC_FENCE_KHR = 0, EGL_CONDITION_SATISFIED_KHR = 1;
constexpr uint64_t FENCE_TIMEOUT = 2000000000;
static EGLint injected = EGL_SUCCESS, pending = EGL_SUCCESS;
EGLint eglGetError() { EGLint err = pending; pending = EGL_SUCCESS; return err; }
EGLDisplay eglGetCurrentDisplay() { return 1; }
EGLSyncKHR eglCreateSyncKHR(...) { return 1; }
EGLint eglClientWaitSyncKHR(...) { return EGL_CONDITION_SATISFIED_KHR; }
void eglDestroySyncKHR(...) {}
void glEGLImageTargetTexture2DOES(...) {}
void glTexSubImage2D(...) {}
void glFlush() {}
struct AutoSkiaGlTexture {};
struct AutoEglImage {
    int image;
    AutoEglImage(EGLDisplay, EGLClientBuffer) : image(injected == EGL_SUCCESS) { pending = injected; }
};
namespace GLUtils { bool dumpGLErrors() { return false; } }
constexpr int kUnknown_SkColorType = 0;
struct SkImageInfo { size_t bytes; size_t minRowBytes() const { return bytes; } };
struct Pixmap {
    int h;
    size_t row, width;
    unsigned char* data;
    bool readPixels(const Pixmap& dst) const {
        if (readFail || !data || !dst.data || width > row || width > dst.row) return false;
        for (int y = 0; y < h; ++y) std::memcpy(dst.data + y * dst.row, data + y * row, width);
        readSucceeded = true;
        return true;
    }
};
struct SkBitmap {
    Pixmap p;
    int w = 2, color = 1;
    bool empty = false;
    bool isNull() const { return empty; }
    void* getPixels() const { return p.data; }
    int width() const { return w; }
    int height() const { return p.h; }
    int colorType() const { return color; }
    int alphaType() const { return 0; }
    int refColorSpace() const { return 0; }
    SkImageInfo info() const { return {p.width}; }
    Pixmap pixmap() const { return p; }
};
struct AHardwareBuffer : std::enable_shared_from_this<AHardwareBuffer> {
    AHardwareBuffer() { ++liveBuffers; }
    ~AHardwareBuffer() { --liveBuffers; }
};
struct AHardwareBuffer_Desc { uint32_t width, height, layers, format; uint64_t usage; };
constexpr uint64_t AHARDWAREBUFFER_USAGE_CPU_READ_NEVER = 0, AHARDWAREBUFFER_USAGE_CPU_WRITE_NEVER = 0,
                   AHARDWAREBUFFER_USAGE_GPU_SAMPLED_IMAGE = 1;
using UniqueAHardwareBuffer = std::shared_ptr<AHardwareBuffer>;
UniqueAHardwareBuffer allocateAHardwareBuffer(const AHardwareBuffer_Desc&) {
    ++allocCalls;
    return grallocFail ? nullptr : std::make_shared<AHardwareBuffer>();
}
EGLClientBuffer eglGetNativeClientBufferANDROID(AHardwareBuffer* p) { return p; }
struct Bitmap {
    static sk_sp<Bitmap> allocateHardwareBitmap(const SkBitmap&);
    static bool computeAllocationSize(size_t, int, size_t*);
    static sk_sp<Bitmap> allocateHeapBitmap(size_t, const SkImageInfo&, size_t);
    static sk_sp<Bitmap> createFrom(AHardwareBuffer*, int, int, int, int);
    static int computePalette(const SkBitmap&) { return 0; }
    SkBitmap getSkBitmap() {
        return {{static_cast<int>(pixels.size()/row), row, row, pixels.data()}};
    }
    void setImmutable() { immutable = true; frozenAfterCopy = readSucceeded; }
    std::vector<unsigned char> pixels;
    UniqueAHardwareBuffer hardware;
    size_t row = 1;
    bool immutable = false;
};
static sk_sp<Bitmap> hardwareResult;
sk_sp<Bitmap> Bitmap::createFrom(AHardwareBuffer* buffer, int, int, int, int) {
    hardwareResult = std::make_shared<Bitmap>();
    hardwareResult->hardware = buffer->shared_from_this();
    return hardwareResult;
}
sk_sp<Bitmap> Bitmap::allocateHeapBitmap(size_t size, const SkImageInfo& info, size_t row) {
    ++heapCalls;
    if (heapFail || size > 4096 || info.minRowBytes() == 0) return nullptr;
    auto bitmap = std::make_shared<Bitmap>();
    bitmap->pixels.resize(size);
    bitmap->row = row;
    return bitmap;
}
namespace android::uirenderer {
enum class RenderPipelineType { SkiaGL, SkiaVulkan };
static RenderPipelineType pipeline = RenderPipelineType::SkiaGL;
struct Properties { static RenderPipelineType getRenderPipelineType() { return pipeline; } };
struct FormatInfo { bool valid = true; uint32_t bufferFormat = 1; int format = 0, type = 0; };
FormatInfo determineFormat(const SkImageInfo&, bool) { ++formatCalls; return {}; }
SkBitmap makeHwCompatible(const FormatInfo&, const SkBitmap& source) { return source; }
namespace renderthread {
struct EglManager {
    static const char* eglErrorString() { (void)eglGetError(); return "stub EGL"; }
    void destroy() { ++destroyCalls; }
};
}
struct Queue {
    Queue& queue() { return *this; }
    template<class F> auto runSync(F f) { return f(); }
};
@LATCH@
struct UploadHooks {
    virtual ~UploadHooks() = default;
    virtual void onIdle() = 0;
    virtual void onDestroy() = 0;
    virtual bool onUploadHardwareBitmap(const SkBitmap&, const FormatInfo&, AHardwareBuffer*) = 0;
};
struct EGLUploader : UploadHooks {
    EGLDisplay getUploadEglDisplay() const { return 1; }
    renderthread::EglManager mEglManager;
    Queue queue;
    Queue* mUploadThread = &queue;
'''

BRIDGE = r'''
    void destroy() { onDestroy(); }
    bool uploadHardwareBitmap(const SkBitmap& b, const FormatInfo& f, AHardwareBuffer* p) {
        if (pipeline == RenderPipelineType::SkiaVulkan) { ++vkCalls; return true; }
        return onUploadHardwareBitmap(b, f, p);
    }
};
static std::unique_ptr<EGLUploader> sUploader;
void createUploader(bool) { if (!sUploader) sUploader = std::make_unique<EGLUploader>(); }
struct HardwareBitmapUploader {
    static sk_sp<Bitmap> allocateHardwareBitmap(const SkBitmap&);
    static void terminate();
};
'''

DRIVER = r'''
using namespace android::uirenderer;
using Uploader = HardwareBitmapUploader;
static unsigned char bytes[] = {10, 20, 99, 98, 97, 30, 40, 96, 95, 94};
static SkBitmap source{{2, 5, 2, bytes}};
bool hb1() {
    injected = EGL_BAD_PARAMETER;
    bool first = !Uploader::allocateHardwareBitmap(source) && allocCalls == 1 && liveBuffers == 0;
    injected = EGL_SUCCESS;
    bool second = !Uploader::allocateHardwareBitmap(source) && allocCalls == 1 && formatCalls == 1 && warnings == 1;
    pipeline = RenderPipelineType::SkiaVulkan;
    return first && second && Uploader::allocateHardwareBitmap(source) && allocCalls == 2 && vkCalls == 1;
}
bool hb2() {
    for (EGLint error : {EGL_BAD_ALLOC, EGL_CONTEXT_LOST}) {
        injected = error;
        if (Uploader::allocateHardwareBitmap(source) || liveBuffers != 0) return false;
    }
    injected = EGL_SUCCESS;
    auto hw = Uploader::allocateHardwareBitmap(source);
    return hw && hw->hardware && allocCalls == 3 && warnings == 2;
}
bool hb3() {
    injected = EGL_BAD_PARAMETER;
    auto bitmap = Bitmap::allocateHardwareBitmap(source);
    return bitmap && !bitmap->hardware && bitmap->immutable && frozenAfterCopy && bitmap->row == 2 &&
           bitmap->pixels == std::vector<unsigned char>{10,20,30,40} && liveBuffers == 0 && heapCalls == 1;
}
bool hb4() {
    grallocFail = true;
    SkBitmap bad = source;
    bad.empty = true;
    if (Bitmap::allocateHardwareBitmap(bad)) return false;
    bad = source; bad.p.data = nullptr;
    if (Bitmap::allocateHardwareBitmap(bad)) return false;
    bad = source; bad.w = 0;
    if (Bitmap::allocateHardwareBitmap(bad)) return false;
    bad = source; bad.p.h = -1;
    if (Bitmap::allocateHardwareBitmap(bad)) return false;
    bad = source; bad.color = kUnknown_SkColorType;
    if (Bitmap::allocateHardwareBitmap(bad)) return false;
    bad = source; bad.p.width = std::numeric_limits<size_t>::max();
    if (Bitmap::allocateHardwareBitmap(bad) || heapCalls != 0) return false;
    heapFail = true;
    if (Bitmap::allocateHardwareBitmap(source)) return false;
    heapFail = false; readFail = true;
    return !Bitmap::allocateHardwareBitmap(source) && heapCalls == 2;
}
bool hb5() {
    auto bitmap = Bitmap::allocateHardwareBitmap(source);
    return bitmap && bitmap == hardwareResult && bitmap->hardware && heapCalls == 0;
}
bool hb6() {
    injected = EGL_BAD_PARAMETER;
    if (Uploader::allocateHardwareBitmap(source) || !sUploader) return false;
    sUploader->onIdle();
    if (Uploader::allocateHardwareBitmap(source) || allocCalls != 1 || destroyCalls != 1) return false;
    Uploader::terminate();
    injected = EGL_SUCCESS;
    return Uploader::allocateHardwareBitmap(source) && allocCalls == 2 && destroyCalls == 2;
}
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    bool (*cases[])() = {hb1,hb2,hb3,hb4,hb5,hb6};
    int index = std::atoi(argv[1]);
    if (index < 1 || index > 6) return 2;
    bool pass = cases[index - 1]();
    std::cout << (pass ? "PASS" : "FAIL") << " HB" << index
              << " alloc=" << allocCalls << " heap=" << heapCalls << " warnings=" << warnings << '\n';
    return pass ? 0 : 1;
}
'''

# Compile the patched Gainmap methods below. Skia alpha conversion, bitmap upload,
# and reference counting are host substitutes. The production Soong build uses the real headers.
GAINMAP_STUBS = r'''
#include <cstdlib>
#include <iostream>
#include <memory>
#include <string_view>

template<class T> struct sk_sp : std::shared_ptr<T> {
    using std::shared_ptr<T>::shared_ptr;
    sk_sp(std::shared_ptr<T> value) : std::shared_ptr<T>(std::move(value)) {}
    sk_sp() = default;
    static sk_sp make() { return std::make_shared<T>(); }
    sk_sp release() { return std::move(*this); }
};
template<class T> using sp = sk_sp<T>;

static bool conversionFails, uploadFails;
static int conversions, uploads, orKeepCalls, bitmapAllocations;
static bool jniFixture;
constexpr int kAlpha_8_SkColorType = 1, kN32_SkColorType = 2;
struct SkImageInfo {
    int colorType() const { return kAlpha_8_SkColorType; }
    SkImageInfo makeColorType(int) const { return {}; }
};
struct SkBitmap {
    SkImageInfo info() const { return {}; }
    bool tryAllocPixels(const SkImageInfo&) { ++conversions; return !conversionFails; }
};
struct SkSamplingOptions {};
struct SkColorFilters {
    enum class Clamp { kNo };
    static int Matrix(const float*, Clamp) { return 0; }
};
struct SkPaint { void setColorFilter(int) {} };
struct SkImages { static int RasterFromBitmapNoCopy(const SkBitmap&) { return 0; } };
struct SkCanvas {
    explicit SkCanvas(SkBitmap&) {}
    void drawImage(int, int, int, SkSamplingOptions, const SkPaint*) {}
};

namespace android::uirenderer {
struct Gainmap;
struct Bitmap {
    bool hardware = false;
    bool immutable = false;
    sp<Gainmap> attached;
    SkBitmap getSkBitmap() const { return {}; }
    bool isHardware() const { return hardware; }
    bool hasGainmap() const { return bool(attached); }
    sp<Gainmap> gainmap() const { return attached; }
    void setGainmap(sp<Gainmap> value) { attached = std::move(value); }
    void setImmutable() { immutable = true; }
    static sk_sp<Bitmap> allocateHardwareBitmap(const SkBitmap&) {
        // The JNI fixture injects the heap result of a failed hardware allocation.
        if (!jniFixture) std::abort();
        ++bitmapAllocations;
        auto result = sk_sp<Bitmap>::make();
        result->setImmutable();
        return result;
    }
};
struct HardwareBitmapUploader {
    static bool hasAlpha8Support() { return false; }
    static sk_sp<Bitmap> allocateHardwareBitmap(const SkBitmap&) {
        ++uploads;
        if (uploadFails) return nullptr;
        auto bitmap = sk_sp<Bitmap>::make();
        bitmap->hardware = true;
        return bitmap;
    }
};
struct Gainmap {
    static sp<Gainmap> allocateHardwareGainmap(const sp<Gainmap>&);
    static sp<Gainmap> allocateHardwareGainmapOrKeep(const sp<Gainmap>&, bool);
    int info = 0;
    sk_sp<Bitmap> bitmap;
};
void logBitmapDecode(const Bitmap&);
'''

GAINMAP_DRIVER = r'''
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    const std::string_view test = argv[1];
    conversionFails = test == "conversion-failure";
    uploadFails = test == "upload-failure";
    const bool software = test == "software";
    const bool success = test == "hardware-success";
    if (!(software || success || conversionFails || uploadFails)) return 2;

    using namespace android::uirenderer;
    auto original = sp<Gainmap>::make();
    original->info = 53;
    original->bitmap = sk_sp<Bitmap>::make();
    auto output = Gainmap::allocateHardwareGainmapOrKeep(original, !software);
    const bool retained = output == original;
    const bool hardware = output && output->bitmap && output->bitmap->hardware;
    const bool correct = output && output->info == 53 &&
            retained == !success && hardware == success && !original->bitmap->hardware && orKeepCalls == 1 &&
            conversions == (software ? 0 : 1) && uploads == (success || uploadFails ? 1 : 0);
    std::cout << (correct ? "PASS " : "FAIL ") << test << " retained=" << retained
              << " hardware=" << hardware << " conversions=" << conversions << " uploads=" << uploads << '\n';
    return correct ? 0 : 1;
}
'''


JNI_STUBS = r'''
using namespace android;
using uirenderer::Bitmap;
void uirenderer::logBitmapDecode(const Bitmap&) {}
namespace bitmap {
sk_sp<Bitmap> createBitmap(int, sk_sp<Bitmap> result, int, int = 0, int = 0, int = 0) { return result; }
}
using bitmap::createBitmap;
struct GraphicsJNI { static int hardwareLegacyBitmapConfig() { return 1; } };
void doThrowOOME(int, const char*) {}
void traceSliceEnd() {}
int getPremulBitmapCreateFlags(bool) { return 0; }
auto nullObjectReturn(const char*) { return nullptr; }
'''

JNI_DRIVER = r'''
int main(int argc, char**) {
    if (argc != 1) return 2;
    jniFixture = true;
    auto input = sk_sp<Bitmap>::make();
    auto original = sp<uirenderer::Gainmap>::make();
    original->info = 53;
    original->bitmap = sk_sp<Bitmap>::make();
    input->setGainmap(original);
    auto output = callJni(input);
    const bool retained = output && output->gainmap() == original;
    const bool heap = output && output != input && output->immutable && !output->isHardware();
    const bool pass = heap && retained && orKeepCalls == 1 &&
                      bitmapAllocations == 1 && conversions == 0 && uploads == 0;
    std::cout << (pass ? "PASS" : "FAIL") << " heap=" << heap << " retained=" << retained
              << " orKeepCalls=" << orKeepCalls << " conversions=" << conversions
              << " uploads=" << uploads << '\n';
    return pass ? 0 : 1;
}
'''


def block(text, start):
    match = re.search(start, text, re.M)
    if not match:
        raise ValueError(f"missing method: {start}")
    begin = text.index("{", match.start())
    depth = 0
    for brace in re.finditer(r"[{}]", text[begin:]):
        depth += 1 if brace.group() == "{" else -1
        if depth == 0:
            return text[match.start():begin + brace.end()] + "\n"
    raise ValueError(f"unterminated method: {start}")


def capture(argv, folder, name):
    result = subprocess.run(argv, cwd=folder, capture_output=True, text=True, timeout=120)
    for field, data in (("stdout", result.stdout), ("stderr", result.stderr), ("rc", f"{result.returncode}\n")):
        (folder / f"{name}.{field}").write_text(data)
    return result


def materialize(aosp, folder, patched):
    folder.mkdir()
    outputs = []
    registry = (ROOT / REGISTRY).read_text()
    array = re.search(r"^    local A2C_PATCHES=\(\n(.*?)^    \)$", registry, re.M | re.S)
    if patched and array is None:
        raise ValueError(f"A2C_PATCHES array is missing from {REGISTRY}")
    entries = [line.strip() for line in array[1].splitlines()] if array else []
    for i, relative in enumerate(FILES):
        dest = folder / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(aosp / relative, dest)
        entry = f"{relative}.patch"
        flags = ["patch", "-p1", "-f", "-i", str(ROOT / "src/aosp_patches" / entry)]
        if capture(flags + ["--dry-run", "-R"], folder, f"patch{i}-input-reverse").returncode == 0:
            result = capture(flags + ["-R"], folder, f"patch{i}-normalize")
            if result.returncode:
                raise ValueError(f"{entry} normalization failed: {result.stdout}{result.stderr}")
        if patched:
            key = f'"{entry}"'
            if entries.count(key) != 1:
                raise ValueError(f"patch must be registered exactly once in {REGISTRY}: {entry}")
            for phase, opts in (("forward", ["--forward"]), ("reverse", ["--dry-run", "-R"])):
                result = capture(flags + opts, folder, f"patch{i}-{phase}")
                if result.returncode:
                    raise ValueError(f"{entry} {phase} failed: {result.stdout}{result.stderr}")
        if relative in COMPILED_FILES:
            outputs.append(dest.read_text())
    return outputs


def build_and_run(texts, folder, cxx, cases):
    uploader, bitmap = texts
    latch = re.search(r"^static std::atomic<bool> sEglNativeBufferUnsupported.*$", uploader, re.M)
    egl = uploader[uploader.index("class EGLUploader :"):uploader.index("class VkUploader :")]
    code = STUBS.replace("@LATCH@", latch.group() if latch else "")
    code += block(egl, r"^    void onIdle\(") + block(egl, r"^    void onDestroy\(")
    code += block(egl, r"^    bool onUploadHardwareBitmap\(") + BRIDGE
    for signature in (r"^sk_sp<Bitmap> HardwareBitmapUploader::allocateHardwareBitmap\(",
                      r"^void HardwareBitmapUploader::terminate\("):
        code += block(uploader, signature)
    code += "}\nnamespace uirenderer = android::uirenderer;\n"
    code += block(bitmap, r"^bool Bitmap::computeAllocationSize\(")
    code += block(bitmap, r"^sk_sp<Bitmap> Bitmap::allocateHardwareBitmap\(")
    folder.mkdir()
    (folder / "probe.cpp").write_text(code + DRIVER)
    result = capture([cxx, "-std=c++20", "-D__ANDROID__", "probe.cpp", "-o", "probe"], folder, "compile")
    if result.returncode:
        raise RuntimeError(result.stderr)
    actual = []
    for case in cases:
        result = capture(["./probe", case[2:]], folder, case)
        print(result.stdout, end="")
        if result.returncode not in (0, 1) or f"{['PASS', 'FAIL'][result.returncode]} {case} " not in result.stdout:
            raise RuntimeError(f"{case}: unexpected result rc {result.returncode}\n{result.stderr}")
        if result.returncode == 1:
            actual.append(case)
    return actual


def jni_call(argument, receiver):
    return f"Gainmap::allocateHardwareGainmapOrKeep({argument}, {receiver}->isHardware())"


def has_jni_call(source, argument, receiver):
    statement = "auto gm = uirenderer::" + jni_call(argument, receiver) + ";"
    attach = rf"\s+if \(gm\) \{{\s+{receiver}->setGainmap\(std::move\(gm\)\);"
    return len(re.findall(r"^\s*" + re.escape(statement) + attach, source, re.M)) == 1


def check_jni_calls(folder, gainmap, out, cxx, mutations):
    for (name, relative, argument, receiver), (pattern, guard, setup) in zip(JNI_CALLS, JNI_BLOCKS):
        source = (folder / HWUI / relative).read_text()
        branch = block(source, pattern)
        if not has_jni_call(branch, argument, receiver):
            raise ValueError(f"{name}: missing unique OrKeep call passing destination isHardware()")
        run_jni(gainmap, branch, setup, out / name, cxx, expected=0)
        if mutations:
            anchor = jni_call(argument, receiver)
            if branch.count(anchor) != 1 or branch.count(guard) != 1:
                raise ValueError(f"{name}: non-unique branch anchors")
            without_call = branch.replace(anchor, f"Gainmap::allocateHardwareGainmap({argument})", 1)
            run_jni(gainmap, without_call, setup, out / f"{name}-old-call", cxx, expected=1)
            print(f"{name} KILLED")
            unreachable = branch.replace(guard, "if (false) {", 1)
            if not has_jni_call(unreachable, argument, receiver):
                raise ValueError(f"{name}: unreachable control must retain the source anchor")
            run_jni(gainmap, unreachable, setup, out / f"{name}-unreachable", cxx, expected=1)
            print(f"{name}-unreachable KILLED")


def gainmap_code(source):
    converted = block(source, r"^static sp<Gainmap> allocateGainmap\(")
    legacy = block(source, r"^sp<Gainmap> Gainmap::allocateHardwareGainmap\(")
    keep = block(source, r"^sp<Gainmap> Gainmap::allocateHardwareGainmapOrKeep\(")
    # Observe entry into the actual method without replacing its implementation.
    keep = keep.replace("{", "{\n    ++orKeepCalls;", 1)
    return GAINMAP_STUBS + converted + legacy + keep + "}\n"


def compile_gainmap(folder, cxx, code):
    folder.mkdir(parents=True)
    (folder / "probe.cpp").write_text(code)
    result = capture([cxx, "-std=c++20", "-D__ANDROID__", "probe.cpp", "-o", "probe"], folder, "compile")
    if result.returncode:
        raise RuntimeError(result.stderr)


def run_jni(gainmap, branch, setup, folder, cxx, expected):
    # The prefixes supply the state at the start of each real JNI allocation branch.
    wrapper = """
sk_sp<Bitmap> callJni(sk_sp<Bitmap> nativeBitmap) {
    constexpr int env = 0, bitmapCreateFlags = 0, ninePatchChunk = 0, ninePatchInsets = 0;
    constexpr bool isHardware = true, isMutable = false;
    const bool hasGainmap = nativeBitmap->hasGainmap();
"""
    wrapper += setup + "\n" + branch + "    return nullptr;\n}\n"
    compile_gainmap(folder, cxx, gainmap_code(gainmap) + JNI_STUBS + wrapper + JNI_DRIVER)
    result = capture(["./probe"], folder, "entry")
    print(folder.name, result.stdout, end="")
    if result.returncode != expected or not result.stdout.startswith(("PASS ", "FAIL ")[expected]):
        raise RuntimeError(f"{folder.name}: expected rc {expected}, got {result.returncode}\n{result.stderr}")


def gainmap_cases(source, folder, cxx, cases):
    compile_gainmap(folder, cxx, gainmap_code(source) + GAINMAP_DRIVER)
    failed = []
    for case in cases:
        result = capture(["./probe", case], folder, case)
        print(result.stdout, end="")
        if result.returncode not in (0, 1) or not result.stdout.startswith(
                f"{['PASS', 'FAIL'][result.returncode]} {case} "):
            raise RuntimeError(f"{case}: unexpected result rc {result.returncode}\n{result.stderr}")
        if result.returncode:
            failed.append(case)
    return failed


def check_registration_order(aosp, folder, mutations, base_path):
    registry = (ROOT / REGISTRY).read_text()
    derived_base = registry.replace(HWUI_REGISTRATIONS, "", 1)
    if base_path is not None and derived_base != base_path.read_text():
        raise ValueError("shared registry differs from BASE beyond the seven HWUI registrations")
    copies = re.search(r"^    local A2C_COPIES=\(\n(.*?)^    \)$", registry, re.M | re.S)[1]
    targets = re.findall(r'^        "[^"|]+\|([^"]+)"$', copies, re.M)
    if not targets:
        raise ValueError("shared registry contains no copy entries")
    bash = hostreq.bash4(Path(__file__).name, "run production A2C registry")
    states = [("base", derived_base), ("head", registry)]
    if mutations:
        anchor = f'        "{DEBUGGERD_FILES[0]}.patch"'
        states.append(("mid-array", derived_base.replace(anchor, HWUI_REGISTRATIONS + anchor, 1)))

    debuggerd_results = {}
    for label, script in states:
        case = folder / label
        adapter, aosp_root = case / "adapter", case / "aosp"
        patch_root = adapter / "src/aosp_patches"
        patch_root.mkdir(parents=True)
        (adapter / "src/framework").symlink_to(ROOT / "src/framework", target_is_directory=True)
        for target in targets:
            (aosp_root / target).parent.mkdir(parents=True, exist_ok=True)
        for target in (*DEBUGGERD_FILES, str(HWUI / "Gainmap.cpp")):
            current, patch_path = aosp_root / target, patch_root / f"{target}.patch"
            current.parent.mkdir(parents=True, exist_ok=True)
            patch_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "src/aosp_patches" / f"{target}.patch", patch_path)
            if target in DEBUGGERD_FILES:
                shutil.copyfile(aosp / target, current)
                reverse = ["git", "-C", str(aosp_root), "apply", "--reverse"]
                if capture(reverse + ["--check", str(patch_path)], case, "input-reverse-" + current.name).returncode == 0:
                    result = capture(reverse + [str(patch_path)], case, "normalize-" + current.name)
                    if result.returncode:
                        raise RuntimeError(result.stderr)
            else:
                current.write_text("injected unrelated source; real Gainmap patch cannot apply\n")
        (case / "registry.sh").write_text(script)
        runner = r'''
set -e
export ADAPTER_ROOT="$1" AOSP_ROOT="$2"
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_PREFIX
export GIT_CEILING_DIRECTORIES="$PWD"
log_info() { printf '%s\n' "$*"; }
log_ok() { log_info "$@"; }
log_warn() { log_info "$@"; }
log_error() { log_info "$@" >&2; }
run() { eval "$1"; }
source ./registry.sh
apply_aosp_singlefile_patches
'''
        result = capture(["env", "-u", "BASH_ENV", "-u", "ENV", bash, "-c", runner,
                          "registry", str(adapter), str(aosp_root)], case, "entry")
        if label == "base":
            if result.returncode != 0:
                raise RuntimeError(result.stderr)
        elif result.returncode != 1 or "FAILED for frameworks/base/libs/hwui/Gainmap.cpp.patch" not in result.stderr:
            raise RuntimeError(f"{label}: expected only the injected Gainmap failure: {result.stderr}")
        debuggerd = {}
        for target in DEBUGGERD_FILES:
            path = aosp_root / target
            reverse = ["git", "-C", str(aosp_root), "apply", "--reverse", "--check"]
            check = capture(reverse + [str(patch_root / f"{target}.patch")], case, "after-" + path.name)
            debuggerd[target] = (check.returncode, path.read_bytes())
        debuggerd_results[label] = debuggerd
        print(f"{label} A2C rc={result.returncode} debuggerd reverse rc={[value[0] for value in debuggerd.values()]}")
    base = debuggerd_results["base"]
    if any(rc != 0 for rc, _ in base.values()) or debuggerd_results["head"] != base:
        raise RuntimeError("HWUI registration changes the debuggerd patch result")
    if mutations:
        if debuggerd_results["mid-array"] == base:
            raise RuntimeError(f"{A2C_ORDER_MUTANT} SURVIVED")
        print(f"{A2C_ORDER_MUTANT} KILLED")


def patch_additions(relative):
    patch = ROOT / "src/aosp_patches" / f"{relative}.patch"
    return "\n".join(line[1:] for line in patch.read_text().splitlines()
                     if line.startswith("+") and not line.startswith("+++"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aosp", type=Path, default=os.environ.get("AOSP_ROOT"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--order-base-registry", type=Path)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if len(JNI_CALLS) != len(JNI_BLOCKS):
        raise ValueError("JNI call sites and allocation blocks are out of sync")
    if mutanchors is None:
        raise RuntimeError("mutanchors.py is missing")
    if mutanchors.only():
        additions = [patch_additions(relative) for relative in COMPILED_FILES]
        for case, index, old, _ in MUTANTS:
            mutanchors.check(case, additions[index], old)
        gainmap = patch_additions(HWUI / "Gainmap.cpp")
        for name, old, _, _ in GAINMAP_MUTANTS:
            mutanchors.check(name, gainmap, old)
        for (name, relative, argument, receiver), (_, guard, _) in zip(JNI_CALLS, JNI_BLOCKS):
            mutanchors.check(name, patch_additions(HWUI / relative), jni_call(argument, receiver))
            patch = ROOT / "src/aosp_patches" / f"{HWUI / relative}.patch"
            mutanchors.check(f"{name}-unreachable", patch.read_text(), guard)
        mutanchors.check(A2C_ORDER_MUTANT, (ROOT / REGISTRY).read_text(),
                         HWUI_REGISTRATIONS + "    )")
        mutanchors.done(len(MUTANTS) + len(GAINMAP_MUTANTS) + 2 * len(JNI_CALLS) + 1)
    aosp = args.aosp or AOSP_DEFAULT
    if args.aosp is None and not aosp.is_dir():
        hostreq.skip(Path(__file__).name, "no AOSP 17 source tree (set AOSP_ROOT)")
    cxx = shutil.which("clang++") or shutil.which("g++")
    if not cxx:
        hostreq.skip(Path(__file__).name, "no C++ compiler")
    out = (args.out or Path(tempfile.mkdtemp(prefix="hb-fallback-"))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    cases = [m[0] for m in MUTANTS]
    materialized = out / "materialized"
    patched = materialize(aosp, materialized, True)
    gainmap = (materialized / HWUI / "Gainmap.cpp").read_text()
    check_jni_calls(materialized, gainmap, out / "jni", cxx, args.selftest_mutations)
    check_registration_order(aosp, out / "registration-order", args.selftest_mutations, args.order_base_registry)
    gainmap_positive = ("software", "conversion-failure", "upload-failure", "hardware-success")
    if gainmap_cases(gainmap, out / "gainmap", cxx, gainmap_positive):
        return 1
    if build_and_run(patched, out / "head", cxx, cases):
        return 1
    if args.selftest_mutations:
        old_source = materialize(aosp, out / "original", False)
        if build_and_run(old_source, out / "base", cxx, cases) != ["HB1", "HB3", "HB4", "HB6"]:
            return 1
        for case, index, old, new in MUTANTS:
            changed = list(patched)
            if changed[index].count(old) != 1:
                raise ValueError(f"{case}: non-unique source anchor")
            changed[index] = changed[index].replace(old, new, 1)
            if build_and_run(changed, out / case, cxx, [case]) != [case]:
                print(f"{case} SURVIVED")
                return 1
            print(f"{case} KILLED")
        for name, old, new, case in GAINMAP_MUTANTS:
            if gainmap.count(old) != 1:
                raise ValueError(f"{name}: non-unique source anchor")
            if gainmap_cases(gainmap.replace(old, new, 1), out / name, cxx, [case]) != [case]:
                print(f"{name} SURVIVED")
                return 1
            print(f"{name} KILLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
