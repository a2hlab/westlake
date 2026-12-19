/*
 * oh_codec.cpp — OhCodec, the OpenHarmony-backed CodecBase for
 * android::MediaCodec (see oh_codec.h and video_decode_adapter_design.html).
 *
 * What it is: the third codec backend next to ACodec (OMX) and CCodec
 * (Codec2).  Neither of those has a provider in this process; this one drives
 * OH_VideoDecoder — the OH av_codec IPC client ported to Bionic in
 * liboh_kit_avcodec.so — and the hardware decoder runs in the OH av_codec
 * service (SA 3011).  Every MediaCodec state transition and buffer arrives
 * through the CodecBase / BufferChannelBase contract; nothing here is
 * face-specific, so Java android.media.MediaCodec and NDK AMediaCodec are
 * served alike.
 *
 * Threads (design 4.4):
 *   - MediaCodec calls initiateXxx / signalXxx on its own looper; each is turned
 *     into a message on this handler (registered by MediaCodec::init on the
 *     CodecLooper), so the OH state machine is only ever driven from one
 *     thread.
 *   - OH callbacks (onNeedInputBuffer / onNewOutputBuffer / onStreamChanged /
 *     onError) fire on the av_codec IPC listener thread; they record the
 *     OH_AVBuffer and post to this handler, never touching MediaCodec directly.
 *   - BufferChannel entry points (queueInputBuffer / renderOutputBuffer /
 *     discardBuffer) run on the MediaCodec looper and call OH directly (the
 *     OH client serialises internally); only the index tables are locked.
 *
 * Buffers (design 7.3): the OH buffer index IS the MediaCodec port index.
 * Input MediaCodecBuffers wrap the OH_AVBuffer memory (ABuffer over
 * OH_AVBuffer_GetAddr / GetCapacity) so the client writes in place; output
 * buffers in surface mode wrap a CPU placeholder of the frame size with the
 * range set to the filled length (ACodec's shape): MediaCodec renders only
 * buffers whose size() is non-zero, and Java's getOutputBuffer is not meant
 * to read decoded pixels in surface mode anyway.
 *
 * Output format (design 2.3): MediaCodec detects INFO_OUTPUT_FORMAT_CHANGED by
 * comparing buffer->format() with its current format BY POINTER, so every
 * output buffer carries the same sp<AMessage> until OH reports a stream change,
 * at which point a new object replaces it.
 *
 * Windows (design ch6): an adapter-owned Surface is an ANativeWindow-layout
 * shim (oh_anw_wrap), not an android::Surface; MediaCodec keeps its mSurface
 * empty and hands the raw pointer here ("oh-native-window" in the configure
 * format, or CodecBase::setOhWindow at runtime).  oh_anw_get_oh() recovers
 * the OHNativeWindow for OH_VideoDecoder_SetSurface.
 *
 * Every OH entry point is bound with dlsym at first use: liboh_kit_avcodec.so
 * must not become a DT_NEEDED of libstagefright (it is loaded by the zygote's
 * bridge, not by the Bionic linker's namespace search for AOSP libraries).
 */

#define LOG_TAG "OhCodec"

#include "oh_codec.h"

#include <dlfcn.h>
#include <inttypes.h>
#include <string.h>

#include <algorithm>
#include <atomic>
#include <limits>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include <media/MediaCodecBuffer.h>
#include <media/stagefright/foundation/ABuffer.h>
#include <media/stagefright/foundation/ADebug.h>
#include <media/stagefright/foundation/AMessage.h>
#include <media/stagefright/MediaCodec.h>
#include <media/stagefright/MediaCodecConstants.h>
#include <media/stagefright/MediaErrors.h>
#include <media/stagefright/PersistentSurface.h>
#include <system/window.h>
#include <log/oh_probe.h>   // oh_adapter_probe_on(): the Adapter_Probe switch
#include <utils/Log.h>
#include <utils/Timers.h>
#include <utils/Vector.h>

// Forensic trace = the shared OH_PROBE (log/oh_probe.h: Adapter_Probe switch,
// tag OH_Probe, domain 0xD000F06, structured liblog entry that survives the
// head-line app's __android_log_print hook).
#define OH_TRACE(...) OH_PROBE("[OhCodec] " __VA_ARGS__)

// Real OH NDK headers (oh_include/, copied by apply_aosp_native_patches.sh).
#include "native_avcodec_base.h"
#include "native_avcodec_videodecoder.h"

namespace android {

namespace {

enum class OhConfigureDecision { ALLOW, REJECT_BLOCK_MODEL, REJECT_CRYPTO_ASYNC };
inline OhConfigureDecision evaluateConfigureFlags(int32_t flags, bool hasCrypto) {
    if (flags & MediaCodec::CONFIGURE_FLAG_USE_BLOCK_MODEL) return OhConfigureDecision::REJECT_BLOCK_MODEL;
    if ((flags & MediaCodec::CONFIGURE_FLAG_USE_CRYPTO_ASYNC) && hasCrypto) return OhConfigureDecision::REJECT_CRYPTO_ASYNC;
    return OhConfigureDecision::ALLOW;
}

bool isOhSoftwareDecoder(const std::string& name) {
    return name.rfind("OH.Media.Codec.Decoder.Video.", 0) == 0;
}

constexpr const char* kOhKitAvcodec = "liboh_kit_avcodec.so";
constexpr const char* kOhBridge = "liboh_adapter_bridge.so";
constexpr const char* kOhWindowKey = "oh-native-window";
constexpr const char* kOhProtectionKey = "oh-configure-protection";
constexpr uint32_t kBufferMagic = 0x4f48434f;  // 'OHCO'

// ---------------------------------------------------------------------------
// OH backend binding
// ---------------------------------------------------------------------------
#define OH_FN_LIST(X)                            \
    X(OH_VideoDecoder_CreateByName)               \
    X(OH_VideoDecoder_Destroy)                    \
    X(OH_VideoDecoder_RegisterCallback)           \
    X(OH_VideoDecoder_SetSurface)                 \
    X(OH_VideoDecoder_Configure)                  \
    X(OH_VideoDecoder_Start)                      \
    X(OH_VideoDecoder_Stop)                       \
    X(OH_VideoDecoder_Flush)                      \
    X(OH_VideoDecoder_Reset)                      \
    X(OH_VideoDecoder_GetOutputDescription)       \
    X(OH_VideoDecoder_SetParameter)               \
    X(OH_VideoDecoder_PushInputBuffer)            \
    X(OH_VideoDecoder_RenderOutputBuffer)         \
    X(OH_VideoDecoder_RenderOutputBufferAtTime)   \
    X(OH_VideoDecoder_FreeOutputBuffer)           \
    X(OH_AVFormat_Create)                         \
    X(OH_AVFormat_Destroy)                        \
    X(OH_AVFormat_SetIntValue)                    \
    X(OH_AVFormat_SetDoubleValue)                 \
    X(OH_AVFormat_GetIntValue)                    \
    X(OH_AVFormat_DumpInfo)                       \
    X(OH_AVBuffer_GetAddr)                        \
    X(OH_AVBuffer_GetCapacity)                    \
    X(OH_AVBuffer_GetBufferAttr)                  \
    X(OH_AVBuffer_SetBufferAttr)

struct OhApi {
#define OH_DECL(name) decltype(&name) name = nullptr;
    OH_FN_LIST(OH_DECL)
#undef OH_DECL
    void* handle = nullptr;
    bool ok = false;
    // OH_MD_KEY_* are `extern const char*` data symbols of the same library;
    // read through dlsym so the strings can never drift from the OH build.
    const char* kWidth = nullptr;
    const char* kHeight = nullptr;
    const char* kPixelFormat = nullptr;
    const char* kFrameRate = nullptr;
    const char* kRotation = nullptr;
    const char* kMaxInputSize = nullptr;
    const char* kLowLatency = nullptr;
    const char* kStride = nullptr;
    const char* kSliceHeight = nullptr;
    const char* kPicWidth = nullptr;
    const char* kPicHeight = nullptr;
    const char* kCropTop = nullptr;
    const char* kCropBottom = nullptr;
    const char* kCropLeft = nullptr;
    const char* kCropRight = nullptr;
    const char* kRangeFlag = nullptr;
    const char* kColorPrimaries = nullptr;
    const char* kTransfer = nullptr;
    const char* kScalingMode = nullptr;
};

const char* ohKey(void* h, const char* sym) {
    void* p = dlsym(h, sym);
    if (p == nullptr) {
        ALOGE("OH key symbol %s missing in %s", sym, kOhKitAvcodec);
        return nullptr;
    }
    return *reinterpret_cast<const char* const*>(p);
}

OhApi& ohApi() {
    static OhApi api;
    static std::once_flag once;
    std::call_once(once, [] {
        api.handle = dlopen(kOhKitAvcodec, RTLD_NOW);
        if (api.handle == nullptr) {
            ALOGE("dlopen(%s) failed: %s — MediaCodec has no OH decoder backend",
                  kOhKitAvcodec, dlerror());
            return;
        }
        bool complete = true;
#define OH_BIND(name)                                                            \
        api.name = reinterpret_cast<decltype(&name)>(dlsym(api.handle, #name)); \
        if (api.name == nullptr) {                                               \
            ALOGE("dlsym(%s) failed in %s", #name, kOhKitAvcodec);               \
            complete = false;                                                    \
        }
        OH_FN_LIST(OH_BIND)
#undef OH_BIND
        api.kWidth = ohKey(api.handle, "OH_MD_KEY_WIDTH");
        api.kHeight = ohKey(api.handle, "OH_MD_KEY_HEIGHT");
        api.kPixelFormat = ohKey(api.handle, "OH_MD_KEY_PIXEL_FORMAT");
        api.kFrameRate = ohKey(api.handle, "OH_MD_KEY_FRAME_RATE");
        api.kRotation = ohKey(api.handle, "OH_MD_KEY_ROTATION");
        api.kMaxInputSize = ohKey(api.handle, "OH_MD_KEY_MAX_INPUT_SIZE");
        api.kLowLatency = ohKey(api.handle, "OH_MD_KEY_VIDEO_ENABLE_LOW_LATENCY");
        api.kStride = ohKey(api.handle, "OH_MD_KEY_VIDEO_STRIDE");
        api.kSliceHeight = ohKey(api.handle, "OH_MD_KEY_VIDEO_SLICE_HEIGHT");
        api.kPicWidth = ohKey(api.handle, "OH_MD_KEY_VIDEO_PIC_WIDTH");
        api.kPicHeight = ohKey(api.handle, "OH_MD_KEY_VIDEO_PIC_HEIGHT");
        api.kCropTop = ohKey(api.handle, "OH_MD_KEY_VIDEO_CROP_TOP");
        api.kCropBottom = ohKey(api.handle, "OH_MD_KEY_VIDEO_CROP_BOTTOM");
        api.kCropLeft = ohKey(api.handle, "OH_MD_KEY_VIDEO_CROP_LEFT");
        api.kCropRight = ohKey(api.handle, "OH_MD_KEY_VIDEO_CROP_RIGHT");
        api.kRangeFlag = ohKey(api.handle, "OH_MD_KEY_RANGE_FLAG");
        api.kColorPrimaries = ohKey(api.handle, "OH_MD_KEY_COLOR_PRIMARIES");
        api.kTransfer = ohKey(api.handle, "OH_MD_KEY_TRANSFER_CHARACTERISTICS");
        api.kScalingMode = ohKey(api.handle, "OH_MD_KEY_SCALING_MODE");
        complete = complete && api.kWidth && api.kHeight && api.kFrameRate &&
                   api.kStride && api.kSliceHeight;
        api.ok = complete;
        ALOGI("OH decoder backend bound: %s", complete ? "ok" : "INCOMPLETE");
    });
    return api;
}

// oh_anw_get_oh(): the OHNativeWindow behind the adapter's ANativeWindow shim
// (oh_anativewindow_bridge.h).  RTLD_NOLOAD: attach only to the bridge the
// zygote already loaded; this must never be what loads it.
using OhAnwGetOhFn = OHNativeWindow* (*)(ANativeWindow*);
OhAnwGetOhFn ohAnwGetOh() {
    static OhAnwGetOhFn fn = [] {
        void* h = dlopen(kOhBridge, RTLD_NOW | RTLD_NOLOAD);
        if (h == nullptr) {
            ALOGE("%s not loaded — cannot resolve output windows", kOhBridge);
            return static_cast<OhAnwGetOhFn>(nullptr);
        }
        return reinterpret_cast<OhAnwGetOhFn>(dlsym(h, "oh_anw_get_oh"));
    }();
    return fn;
}

status_t translateOh(OH_AVErrCode err) {
    switch (err) {
        case AV_ERR_OK:                 return OK;
        case AV_ERR_NO_MEMORY:          return NO_MEMORY;
        case AV_ERR_OPERATE_NOT_PERMIT:
        case AV_ERR_INVALID_STATE:      return INVALID_OPERATION;
        case AV_ERR_INVALID_VAL:        return BAD_VALUE;
        case AV_ERR_IO:                 return ERROR_IO;
        case AV_ERR_UNSUPPORT:
        case AV_ERR_UNSUPPORTED_FORMAT: return ERROR_UNSUPPORTED;
        case AV_ERR_SERVICE_DIED:       return DEAD_OBJECT;
        case AV_ERR_TRY_AGAIN_LATER:    return WOULD_BLOCK;
        default:                        return UNKNOWN_ERROR;
    }
}

// MediaCodec::BUFFER_FLAG_* <-> OH AVCODEC_BUFFER_FLAGS_*
uint32_t flagsFromOh(uint32_t oh) {
    uint32_t f = 0;
    if (oh & AVCODEC_BUFFER_FLAGS_SYNC_FRAME)       f |= MediaCodec::BUFFER_FLAG_SYNCFRAME;
    if (oh & AVCODEC_BUFFER_FLAGS_CODEC_DATA)       f |= MediaCodec::BUFFER_FLAG_CODECCONFIG;
    if (oh & AVCODEC_BUFFER_FLAGS_EOS)              f |= MediaCodec::BUFFER_FLAG_EOS;
    if (oh & AVCODEC_BUFFER_FLAGS_INCOMPLETE_FRAME) f |= MediaCodec::BUFFER_FLAG_PARTIAL_FRAME;
    return f;
}

int32_t colorFormatFromOh(int32_t pf) {
    switch (pf) {
        case AV_PIXEL_FORMAT_YUVI420:        return COLOR_FormatYUV420Planar;
        case AV_PIXEL_FORMAT_NV12:
        case AV_PIXEL_FORMAT_NV21:           return COLOR_FormatYUV420SemiPlanar;
        case AV_PIXEL_FORMAT_SURFACE_FORMAT: return COLOR_FormatSurface;
        case AV_PIXEL_FORMAT_RGBA:           return COLOR_Format32bitABGR8888;
        default:                             return COLOR_FormatYUV420Flexible;
    }
}

int32_t colorFormatToOh(int32_t cf) {
    switch (cf) {
        case COLOR_FormatYUV420Planar:     return AV_PIXEL_FORMAT_YUVI420;
        case COLOR_FormatYUV420SemiPlanar: return AV_PIXEL_FORMAT_NV12;
        case COLOR_Format32bitABGR8888:    return AV_PIXEL_FORMAT_RGBA;
        default:                           return -1;
    }
}

// The one MediaCodecBuffer type this backend hands out: remembers which OH
// slot it stands for so the channel can map it back without a side table.
struct OhCodecBuffer : public MediaCodecBuffer {
    OhCodecBuffer(const sp<AMessage>& format, const sp<ABuffer>& data, bool input, uint32_t index)
        : MediaCodecBuffer(format, data), mInput(input), mIndex(index) {}
    const uint32_t mMagic = kBufferMagic;
    const bool mInput;
    const uint32_t mIndex;
    // What the ABuffer currently wraps; refreshed if OH ever moves a slot.
    uint8_t* mBase = nullptr;
    int32_t mCapacity = 0;
    sp<ABuffer> mSurfaceStorage;  // keeps each private range view's backing alive
};

OhCodecBuffer* asOhBuffer(const sp<MediaCodecBuffer>& b) {
    OhCodecBuffer* ob = static_cast<OhCodecBuffer*>(b.get());
    if (ob == nullptr || ob->mMagic != kBufferMagic) {
        ALOGE("buffer %p is not an OhCodec buffer", b.get());
        return nullptr;
    }
    return ob;
}

}  // namespace

class OhCodec;

// ---------------------------------------------------------------------------
// BufferChannel: MediaCodec's data-plane entry, forwarded to the codec.
// ---------------------------------------------------------------------------
class OhBufferChannel : public BufferChannelBase {
public:
    explicit OhBufferChannel(OhCodec* codec) : mCodec(codec) {}

    void detach() {
        std::lock_guard<std::mutex> l(mLock);
        mCodec = nullptr;
    }

    void setCrypto(const sp<ICrypto>& crypto) override { mHasCrypto.store(crypto != nullptr); }
    bool hasCrypto() const { return mHasCrypto.load(); }
    void setDescrambler(const sp<IDescrambler>& descrambler) override {
        mHasDescrambler.store(descrambler != nullptr);
    }
    bool hasDescrambler() const { return mHasDescrambler.load(); }
    status_t queueInputBuffer(const sp<MediaCodecBuffer>& buffer) override;
    status_t queueSecureInputBuffer(
            const sp<MediaCodecBuffer>& /*buffer*/, bool /*secure*/, const uint8_t* /*key*/,
            const uint8_t* /*iv*/, CryptoPlugin::Mode /*mode*/, CryptoPlugin::Pattern /*pattern*/,
            const CryptoPlugin::SubSample* /*subSamples*/, size_t /*numSubSamples*/,
            AString* errorDetailMsg) override {
        // DRM is not bridged (design 9.3): the OH decryption config path exists
        // but has no consumer here yet.  Honest failure, never silent success.
        if (errorDetailMsg) *errorDetailMsg = "secure playback is not bridged on this platform";
        ALOGE("queueSecureInputBuffer: secure playback is not bridged");
        return ERROR_UNSUPPORTED;
    }
    status_t renderOutputBuffer(const sp<MediaCodecBuffer>& buffer, int64_t timestampNs) override;
    void pollForRenderedBuffers() override {}   // OH has no rendered-frame feedback (design 7.3)
    status_t discardBuffer(const sp<MediaCodecBuffer>& buffer) override;
    void getInputBufferArray(Vector<sp<MediaCodecBuffer>>* array) override;
    void getOutputBufferArray(Vector<sp<MediaCodecBuffer>>* array) override;

    // Codec -> MediaCodec deliveries (codec looper thread).
    void deliverInput(uint32_t index, const sp<MediaCodecBuffer>& buffer) {
        if (mCallback) mCallback->onInputBufferAvailable(index, buffer);
    }
    void deliverOutput(uint32_t index, const sp<MediaCodecBuffer>& buffer) {
        if (mCallback) mCallback->onOutputBufferAvailable(index, buffer);
    }

private:
    std::mutex mLock;
    OhCodec* mCodec;   // cleared by OhCodec's destructor
    std::atomic<bool> mHasCrypto{false};
    std::atomic<bool> mHasDescrambler{false};
};

// ---------------------------------------------------------------------------
// OhCodec
// ---------------------------------------------------------------------------
class OhCodec : public CodecBase {
public:
    OhCodec();

    // CodecBase (MediaCodec looper thread)
    std::shared_ptr<BufferChannelBase> getBufferChannel() override { return mChannel; }
    void initiateAllocateComponent(const sp<AMessage>& msg) override;
    void initiateConfigureComponent(const sp<AMessage>& msg) override;
    void initiateCreateInputSurface() override;
    void initiateSetInputSurface(const sp<PersistentSurface>& surface) override;
    void initiateStart() override;
    void initiateShutdown(bool keepComponentAllocated) override;
    void onMessageReceived(const sp<AMessage>& msg) override;
    // AOSP 17 signature: CodecBase::setSurface(surface, generation).
    status_t setSurface(const sp<Surface>& /*surface*/, uint32_t /*generation*/) override {
        // An android::Surface can only reach us from a non-adapter Surface,
        // which no display path of this project produces.
        ALOGE("setSurface(android::Surface) is not supported; use setOhWindow");
        return INVALID_OPERATION;
    }
    status_t setOhWindow(ANativeWindow* window) override;
    void signalFlush() override;
    void signalResume() override;
    void signalRequestIDRFrame() override {}   // decoder: nothing to request
    void signalSetParameters(const sp<AMessage>& msg) override;
    void signalEndOfInputStream() override;

    // Channel entry points (MediaCodec looper thread)
    status_t queueInput(const sp<MediaCodecBuffer>& buffer);
    status_t renderOutput(const sp<MediaCodecBuffer>& buffer, int64_t timestampNs);
    status_t discard(const sp<MediaCodecBuffer>& buffer);
    void inputArray(Vector<sp<MediaCodecBuffer>>* array);
    void outputArray(Vector<sp<MediaCodecBuffer>>* array);

protected:
    ~OhCodec() override;

private:
    enum {
        kWhatAllocate = 'ohAl',
        kWhatConfigure = 'ohCf',
        kWhatStart = 'ohSt',
        kWhatShutdown = 'ohSd',
        kWhatFlush = 'ohFl',
        kWhatResume = 'ohRs',
        kWhatSetParameters = 'ohSP',
        kWhatOhInput = 'ohIn',
        kWhatOhOutput = 'ohOu',
        kWhatOhFormat = 'ohFm',
        kWhatOhError = 'ohEr',
        kWhatRedeliverInput = 'ohRd',
    };
    enum State { kUninitialized, kAllocated, kConfigured, kRunning, kFlushed };

    // OH callbacks (IPC listener thread)
    static void ohOnError(OH_AVCodec* codec, int32_t errorCode, void* userData);
    static void ohOnStreamChanged(OH_AVCodec* codec, OH_AVFormat* format, void* userData);
    static void ohOnNeedInputBuffer(OH_AVCodec* codec, uint32_t index, OH_AVBuffer* buffer, void* userData);
    static void ohOnNewOutputBuffer(OH_AVCodec* codec, uint32_t index, OH_AVBuffer* buffer, void* userData);

    // handler-thread bodies
    void onAllocate(const sp<AMessage>& msg);
    void onConfigure(const sp<AMessage>& msg);
    void onStart();
    void onShutdown(bool keepComponentAllocated);
    void onFlush();
    void onResume();
    void onSetParameters(const sp<AMessage>& params);
    sp<OhCodecBuffer> makeInputBufferLocked(uint32_t index, uint8_t* base, int32_t cap);
    void onOhInput(uint32_t index, OH_AVBuffer* buffer);
    void onOhOutput(uint32_t index, OH_AVBuffer* buffer, const OH_AVCodecBufferAttr& attr);
    void onOhError(int32_t errorCode);

    bool stale(const sp<AMessage>& msg) const {
        int32_t gen = 0;
        return !msg->findInt32("generation", &gen) || gen != (int32_t)mGeneration.load();
    }
    OH_AVFormat* formatToOh(const sp<AMessage>& format, bool* surfaceRgba);
    sp<AMessage> outputFormatFromOh(OH_AVFormat* f);
    OH_AVErrCode resetOhLocked();         // Reset + drop buffers + bump generation
    void dropBuffersLocked();
    void releaseWindowLocked();
    status_t bindWindowLocked(ANativeWindow* window);   // acquire + SetSurface

    std::shared_ptr<OhBufferChannel> mChannel;
    std::mutex mLock;                     // buffer tables, window, state
    OH_AVCodec* mCodec = nullptr;
    std::string mName;
    std::string mMime;
    State mState = kUninitialized;
    bool mSurfaceRgba = false;
    bool mHadSurfaceRgba = false;
    bool mPendingEosAfterPayload = false;
    bool mInputEnded = false;
    bool mConfiguredSinceReset = false;   // OH accepts Configure only from INITIALIZED
    std::atomic<uint32_t> mGeneration{0}; // bumped on Reset/Destroy to drop in-flight callbacks
    ANativeWindow* mWindow = nullptr;     // adapter shim, ref held (common.incRef)
    OHNativeWindow* mOhWindow = nullptr;
    int32_t mWidth = 0;
    int32_t mHeight = 0;
    sp<AMessage> mInputFormat;
    sp<AMessage> mOutputFormat;           // the ONE object every output buffer carries
    std::map<uint32_t, OH_AVBuffer*> mInAv;
    std::map<uint32_t, OH_AVBuffer*> mOutAv;
    std::map<uint32_t, sp<OhCodecBuffer>> mInBufs;
    std::map<uint32_t, sp<OhCodecBuffer>> mOutBufs;
    std::vector<uint8_t> mPendingCsd;
};

sp<CodecBase> CreateOhCodec() {
    return new OhCodec;
}

OhCodec::OhCodec() : mChannel(std::make_shared<OhBufferChannel>(this)) {}

OhCodec::~OhCodec() {
    mChannel->detach();
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec != nullptr) {
        OhApi& oh = ohApi();
        mGeneration++;
        OH_AVErrCode rc = oh.OH_VideoDecoder_Destroy(mCodec);
        ALOGW("[%s] destroyed from destructor (release() not seen) rc=%d", mName.c_str(), rc);
        mCodec = nullptr;
    }
    releaseWindowLocked();
}

// ---- CodecBase entry points: turn into handler messages -------------------

void OhCodec::initiateAllocateComponent(const sp<AMessage>& msg) {
    sp<AMessage> m = msg->dup();
    m->setWhat(kWhatAllocate);
    m->setTarget(this);
    m->post();
}

void OhCodec::initiateConfigureComponent(const sp<AMessage>& msg) {
    sp<AMessage> m = msg->dup();
    m->setWhat(kWhatConfigure);
    // MediaCodec delivers crypto and CAS state before posting this request.
    // A later releaseCrypto must not change what this request authorized.
    m->setInt32(kOhProtectionKey, (mChannel->hasCrypto() ? 1 : 0) |
            (mChannel->hasDescrambler() ? 2 : 0));
    m->setTarget(this);
    m->post();
}

void OhCodec::initiateCreateInputSurface() {
    // Input surfaces belong to encoders; this backend decodes only (design 9.3).
    ALOGE("[%s] createInputSurface: encoder input surfaces are not bridged", mName.c_str());
    mCallback->onInputSurfaceCreationFailed(INVALID_OPERATION);
}

void OhCodec::initiateSetInputSurface(const sp<PersistentSurface>& /*surface*/) {
    ALOGE("[%s] setInputSurface: encoder input surfaces are not bridged", mName.c_str());
    mCallback->onInputSurfaceDeclined(INVALID_OPERATION);
}

void OhCodec::initiateStart() {
    (new AMessage(kWhatStart, this))->post();
}

void OhCodec::initiateShutdown(bool keepComponentAllocated) {
    sp<AMessage> m = new AMessage(kWhatShutdown, this);
    m->setInt32("keep", keepComponentAllocated ? 1 : 0);
    m->post();
}

void OhCodec::signalFlush() {
    (new AMessage(kWhatFlush, this))->post();
}

void OhCodec::signalResume() {
    (new AMessage(kWhatResume, this))->post();
}

void OhCodec::signalSetParameters(const sp<AMessage>& msg) {
    sp<AMessage> m = new AMessage(kWhatSetParameters, this);
    m->setMessage("params", msg);
    m->post();
}

void OhCodec::signalEndOfInputStream() {
    ALOGE("[%s] signalEndOfInputStream without an input surface", mName.c_str());
    mCallback->onSignaledInputEOS(INVALID_OPERATION);
}

status_t OhCodec::setOhWindow(ANativeWindow* window) {
    // Synchronous on the MediaCodec looper: OH_VideoDecoder_SetSurface is
    // accepted in Configured / Running / Flushed states and serialised by the
    // OH client, so no round trip through this handler is needed.
    std::lock_guard<std::mutex> l(mLock);
    if (window == nullptr) {
        // OH cannot detach a surface once set (measured: SetSurface(null) is
        // refused); Android likewise rejects unsetting (kWhatSetSurface).
        ALOGE("[%s] setOhWindow(null) is not supported", mName.c_str());
        OH_TRACE("[%s] setOhWindow(null) rejected", mName.c_str());
        return BAD_VALUE;
    }
    if (mState != kConfigured && mState != kRunning && mState != kFlushed) {
        ALOGE("[%s] setOhWindow in state %d", mName.c_str(), mState);
        OH_TRACE("[%s] setOhWindow(%p) rejected in state %d", mName.c_str(), window, mState);
        return INVALID_OPERATION;
    }
    if (window == mWindow) {
        OH_TRACE("[%s] setOhWindow(%p): same window", mName.c_str(), window);
        return OK;
    }
    status_t err = bindWindowLocked(window);
    OH_TRACE("[%s] setOhWindow(%p) old=%p -> %d", mName.c_str(), window, mWindow, err);
    return err;
}

// ---- handler ---------------------------------------------------------------

void OhCodec::onMessageReceived(const sp<AMessage>& msg) {
    switch (msg->what()) {
        case kWhatAllocate:      onAllocate(msg); break;
        case kWhatConfigure:     onConfigure(msg); break;
        case kWhatStart:         onStart(); break;
        case kWhatShutdown: {
            int32_t keep = 0;
            msg->findInt32("keep", &keep);
            onShutdown(keep != 0);
            break;
        }
        case kWhatFlush:         onFlush(); break;
        case kWhatResume:        onResume(); break;
        case kWhatSetParameters: {
            sp<AMessage> params;
            if (msg->findMessage("params", &params)) onSetParameters(params);
            break;
        }
        case kWhatOhInput: {
            if (stale(msg)) break;
            int32_t index = 0;
            void* buffer = nullptr;
            msg->findInt32("index", &index);
            msg->findPointer("buffer", &buffer);
            onOhInput((uint32_t)index, static_cast<OH_AVBuffer*>(buffer));
            break;
        }
        case kWhatOhOutput: {
            if (stale(msg)) break;
            int32_t index = 0, offset = 0, size = 0, flags = 0;
            int64_t pts = 0;
            void* buffer = nullptr;
            msg->findInt32("index", &index);
            msg->findPointer("buffer", &buffer);
            msg->findInt32("offset", &offset);
            msg->findInt32("size", &size);
            msg->findInt64("pts", &pts);
            msg->findInt32("ohflags", &flags);
            OH_AVCodecBufferAttr attr = {};
            attr.pts = pts;
            attr.size = size;
            attr.offset = offset;
            attr.flags = (uint32_t)flags;
            onOhOutput((uint32_t)index, static_cast<OH_AVBuffer*>(buffer), attr);
            break;
        }
        case kWhatOhFormat: {
            if (stale(msg)) break;
            sp<AMessage> format;
            if (msg->findMessage("format", &format)) {
                std::lock_guard<std::mutex> l(mLock);
                mOutputFormat = format;   // new object => FORMAT_CHANGED on the next output
                ALOGI("[%s] output format changed: %s", mName.c_str(), format->debugString(0).c_str());
            }
            break;
        }
        case kWhatOhError: {
            if (stale(msg)) break;
            int32_t err = 0;
            msg->findInt32("err", &err);
            onOhError(err);
            break;
        }
        case kWhatRedeliverInput: {
            int32_t index;
            if (!msg->findInt32("index", &index)) break;
            sp<OhCodecBuffer> mcb;
            {
                std::lock_guard<std::mutex> l(mLock);
                if (stale(msg) || mState != kRunning || !mInAv.count(index)) break;
                auto it = mInBufs.find(index);
                if (it == mInBufs.end()) break;
                mcb = makeInputBufferLocked(index, it->second->mBase, it->second->mCapacity);
            }
            mChannel->deliverInput(index, mcb);
            break;
        }
        default:
            ALOGE("[%s] unexpected message %d", mName.c_str(), msg->what());
            break;
    }
}

void OhCodec::onAllocate(const sp<AMessage>& msg) {
    AString name;
    CHECK(msg->findString("componentName", &name));
    OhApi& oh = ohApi();
    if (!oh.ok) {
        ALOGE("allocate(%s): OH decoder backend unavailable", name.c_str());
        mCallback->onError(NO_INIT, ACTION_CODE_FATAL);
        return;
    }
    // The name comes straight from the OH capability list (the MediaCodecList
    // builder publishes OH names verbatim), so CreateByName needs no mapping.
    OH_AVCodec* codec = oh.OH_VideoDecoder_CreateByName(name.c_str());
    if (codec == nullptr) {
        // CreateByName reports no reason; on this device the only names that
        // reach here are listed ones, so a refusal is the av_codec service's
        // instance limit -> NO_MEMORY, MediaCodec's resource-error path
        // (design 5.2 / 7.4).
        ALOGE("OH_VideoDecoder_CreateByName(%s) failed", name.c_str());
        OH_TRACE("[%s] allocate FAILED", name.c_str());
        mCallback->onError(NO_MEMORY, ACTION_CODE_FATAL);
        return;
    }
    {
        std::lock_guard<std::mutex> l(mLock);
        mCodec = codec;
        mName = name.c_str();
        mHadSurfaceRgba = false;
        mState = kAllocated;
        mConfiguredSinceReset = false;
    }
    ALOGI("[%s] allocated OH decoder %p", mName.c_str(), codec);
    OH_TRACE("[%s] allocated %p", mName.c_str(), codec);
    mCallback->onComponentAllocated(mName.c_str());
}

OH_AVFormat* OhCodec::formatToOh(const sp<AMessage>& format, bool* surfaceRgba) {
    OhApi& oh = ohApi();
    OH_AVFormat* of = oh.OH_AVFormat_Create();
    if (of == nullptr) return nullptr;
    int32_t v = 0;
    float fv = 0;
    if (format->findInt32("width", &v))  oh.OH_AVFormat_SetIntValue(of, oh.kWidth, v);
    if (format->findInt32("height", &v)) oh.OH_AVFormat_SetIntValue(of, oh.kHeight, v);
    if (format->findInt32("frame-rate", &v)) {
        oh.OH_AVFormat_SetDoubleValue(of, oh.kFrameRate, (double)v);
    } else if (format->findFloat("frame-rate", &fv)) {
        oh.OH_AVFormat_SetDoubleValue(of, oh.kFrameRate, (double)fv);
    }
    if (oh.kRotation && format->findInt32("rotation-degrees", &v)) {
        oh.OH_AVFormat_SetIntValue(of, oh.kRotation, v);
    }
    if (oh.kMaxInputSize && format->findInt32("max-input-size", &v)) {
        oh.OH_AVFormat_SetIntValue(of, oh.kMaxInputSize, v);
    }
    if (oh.kLowLatency && format->findInt32("low-latency", &v) && v) {
        oh.OH_AVFormat_SetIntValue(of, oh.kLowLatency, 1);
    }
    // Buffer-mode output: honour the requested colour format when OH has it.
    void* w = nullptr;
    bool surfaceOut = format->findPointer(kOhWindowKey, &w) && w != nullptr;
    bool pixelFmtSet = false;
    if (!surfaceOut && oh.kPixelFormat && format->findInt32("color-format", &v)) {
        int32_t pf = colorFormatToOh(v);
        pixelFmtSet = pf >= 0 && oh.OH_AVFormat_SetIntValue(of, oh.kPixelFormat, pf);
    } else if (surfaceOut && surfaceRgba && oh.kPixelFormat && isOhSoftwareDecoder(mName)) {
        // Four bytes per pixel preserves the Adreno 64-byte stride alignment.
        *surfaceRgba = pixelFmtSet = oh.OH_AVFormat_SetIntValue(of, oh.kPixelFormat, AV_PIXEL_FORMAT_RGBA);
        if (!pixelFmtSet) {
            oh.OH_AVFormat_Destroy(of);
            return nullptr;
        }
    }
    if (!pixelFmtSet && mHadSurfaceRgba && oh.kPixelFormat &&
               !oh.OH_AVFormat_SetIntValue(of, oh.kPixelFormat, AV_PIXEL_FORMAT_NV12)) {
        // FCodec Reset preserves its previous output pixel format.
        oh.OH_AVFormat_Destroy(of);
        return nullptr;
    }
    // No OH counterpart for a decoder — said out loud, not silently dropped.
    if (format->findInt32("max-width", &v)) {
        ALOGI("[%s] configure: max-width=%d has no OH counterpart (resolution changes reach the app as FORMAT_CHANGED)", mName.c_str(), v);
    }
    if (format->findInt32("operating-rate", &v)) {
        ALOGI("[%s] configure: operating-rate=%d has no OH counterpart", mName.c_str(), v);
    }
    return of;
}

sp<AMessage> OhCodec::outputFormatFromOh(OH_AVFormat* f) {
    OhApi& oh = ohApi();
    sp<AMessage> out = new AMessage;
    out->setString("mime", mMime.c_str());
    int32_t width = mWidth, height = mHeight, v = 0;
    if (f != nullptr) {
        oh.OH_AVFormat_GetIntValue(f, oh.kWidth, &width);
        oh.OH_AVFormat_GetIntValue(f, oh.kHeight, &height);
    }
    out->setInt32("width", width);
    out->setInt32("height", height);
    int32_t stride = width, sliceHeight = height;
    if (f != nullptr) {
        if (oh.kStride) oh.OH_AVFormat_GetIntValue(f, oh.kStride, &stride);
        if (oh.kSliceHeight) oh.OH_AVFormat_GetIntValue(f, oh.kSliceHeight, &sliceHeight);
    }
    out->setInt32("stride", stride);
    out->setInt32("slice-height", sliceHeight);
    if (mOhWindow != nullptr) {
        out->setInt32("color-format", COLOR_FormatSurface);
    } else if (f != nullptr && oh.kPixelFormat && oh.OH_AVFormat_GetIntValue(f, oh.kPixelFormat, &v)) {
        out->setInt32("color-format", colorFormatFromOh(v));
    } else {
        out->setInt32("color-format", COLOR_FormatYUV420Flexible);
    }
    int32_t l = 0, t = 0, r = width - 1, b = height - 1;
    if (f != nullptr && oh.kCropLeft && oh.kCropTop && oh.kCropRight && oh.kCropBottom) {
        int32_t cl, ct, cr, cb;
        if (oh.OH_AVFormat_GetIntValue(f, oh.kCropLeft, &cl) && oh.OH_AVFormat_GetIntValue(f, oh.kCropTop, &ct) &&
            oh.OH_AVFormat_GetIntValue(f, oh.kCropRight, &cr) && oh.OH_AVFormat_GetIntValue(f, oh.kCropBottom, &cb)) {
            l = cl; t = ct; r = cr; b = cb;
        }
    }
    out->setRect("crop", l, t, r, b);
    if (f != nullptr) {
        if (oh.kRangeFlag && oh.OH_AVFormat_GetIntValue(f, oh.kRangeFlag, &v)) {
            out->setInt32("color-range", v ? COLOR_RANGE_FULL : COLOR_RANGE_LIMITED);
        }
        if (oh.kColorPrimaries && oh.OH_AVFormat_GetIntValue(f, oh.kColorPrimaries, &v)) {
            int32_t std_ = 0;
            switch (v) {
                case COLOR_PRIMARY_BT709:     std_ = COLOR_STANDARD_BT709; break;
                case COLOR_PRIMARY_BT601_625: std_ = COLOR_STANDARD_BT601_PAL; break;
                case COLOR_PRIMARY_BT601_525: std_ = COLOR_STANDARD_BT601_NTSC; break;
                case COLOR_PRIMARY_BT2020:    std_ = COLOR_STANDARD_BT2020; break;
                default: break;
            }
            if (std_) out->setInt32("color-standard", std_);
        }
        if (oh.kTransfer && oh.OH_AVFormat_GetIntValue(f, oh.kTransfer, &v)) {
            int32_t tr = 0;
            switch (v) {
                case TRANSFER_CHARACTERISTIC_LINEAR: tr = COLOR_TRANSFER_LINEAR; break;
                case TRANSFER_CHARACTERISTIC_BT709:
                case TRANSFER_CHARACTERISTIC_BT601:  tr = COLOR_TRANSFER_SDR_VIDEO; break;
                case TRANSFER_CHARACTERISTIC_PQ:     tr = COLOR_TRANSFER_ST2084; break;
                case TRANSFER_CHARACTERISTIC_HLG:    tr = COLOR_TRANSFER_HLG; break;
                default: break;
            }
            if (tr) out->setInt32("color-transfer", tr);
        }
    }
    return out;
}

void OhCodec::dropBuffersLocked() {
    mInAv.clear();
    mOutAv.clear();
    mInBufs.clear();
    mOutBufs.clear();
    mPendingCsd.clear();
    mPendingEosAfterPayload = mInputEnded = false;
}

OH_AVErrCode OhCodec::resetOhLocked() {
    OhApi& oh = ohApi();
    mGeneration++;
    dropBuffersLocked();
    OH_AVErrCode rc = oh.OH_VideoDecoder_Reset(mCodec);
    ALOGI("[%s] OH Reset rc=%d", mName.c_str(), rc);
    mConfiguredSinceReset = false;
    mSurfaceRgba = false;
    mInputFormat = nullptr;
    mOutputFormat = nullptr;
    mState = kAllocated;
    if (rc != AV_ERR_OK) {
        const auto destroy = oh.OH_VideoDecoder_Destroy(mCodec);
        if (destroy != AV_ERR_OK) {
            ALOGE("[%s] OH Destroy after failed Reset rc=%d", mName.c_str(), destroy);
        }
        mCodec = nullptr;
        mState = kUninitialized;
        mHadSurfaceRgba = false;
    }
    releaseWindowLocked();
    return rc;
}

void OhCodec::releaseWindowLocked() {
    if (mWindow != nullptr) {
        mWindow->common.decRef(&mWindow->common);
        mWindow = nullptr;
        mOhWindow = nullptr;
    }
}

status_t OhCodec::bindWindowLocked(ANativeWindow* window) {
    OhAnwGetOhFn getOh = ohAnwGetOh();
    OHNativeWindow* ohw = getOh ? getOh(window) : nullptr;
    if (ohw == nullptr) {
        ALOGE("[%s] output window %p is not an adapter window (oh_anw_get_oh -> null)",
              mName.c_str(), window);
        return BAD_VALUE;
    }
    OH_AVErrCode rc = ohApi().OH_VideoDecoder_SetSurface(mCodec, ohw);
    ALOGI("[%s] OH SetSurface(%p -> OH %p) rc=%d", mName.c_str(), window, ohw, rc);
    if (rc != AV_ERR_OK) return translateOh(rc);
    releaseWindowLocked();
    window->common.incRef(&window->common);
    mWindow = window;
    mOhWindow = ohw;
    return OK;
}

void OhCodec::onConfigure(const sp<AMessage>& msg) {
    OhApi& oh = ohApi();
    std::lock_guard<std::mutex> l(mLock);
    mPendingCsd.clear();
    mPendingEosAfterPayload = mInputEnded = false;
    mSurfaceRgba = false;
    if (mCodec == nullptr) {
        mCallback->onError(NO_INIT, ACTION_CODE_FATAL);
        return;
    }
    int32_t encoder = 0;
    if (msg->findInt32("encoder", &encoder) && encoder) {
        ALOGE("[%s] configure: encoders are not bridged", mName.c_str());
        mCallback->onError(ERROR_UNSUPPORTED, ACTION_CODE_FATAL);
        return;
    }
    int32_t flags = 0;
    msg->findInt32("flags", &flags);
    int32_t protection = 1;
    msg->findInt32(kOhProtectionKey, &protection);
    const bool hasCrypto = (protection & 1) != 0;
    const auto decision = evaluateConfigureFlags(flags, protection != 0);
    if (decision == OhConfigureDecision::REJECT_BLOCK_MODEL) {
        ALOGE("[%s] configure: block model unsupported (flags=0x%x, hasCrypto=%d)",
              mName.c_str(), static_cast<unsigned>(flags), hasCrypto);
        mCallback->onError(ERROR_UNSUPPORTED, ACTION_CODE_FATAL);
        return;
    }
    if (decision == OhConfigureDecision::REJECT_CRYPTO_ASYNC) {
        ALOGE("[%s] configure: crypto-async with MediaCrypto unsupported (flags=0x%x, hasCrypto=%d)",
              mName.c_str(), static_cast<unsigned>(flags), hasCrypto);
        mCallback->onError(ERROR_UNSUPPORTED, ACTION_CODE_FATAL);
        return;
    }
    if (flags & MediaCodec::CONFIGURE_FLAG_USE_CRYPTO_ASYNC) {
        ALOGI("[%s] configure: ignoring CONFIGURE_FLAG_USE_CRYPTO_ASYNC on clear stream (flags=0x%x)",
              mName.c_str(), static_cast<unsigned>(flags));
    }
    // OH accepts Configure only from INITIALIZED: a second configure (after
    // stop) goes through Reset first.
    if (mConfiguredSinceReset) {
        const auto reset = resetOhLocked();
        if (reset != AV_ERR_OK) {
            mCallback->onError(translateOh(reset), ACTION_CODE_FATAL);
            return;
        }
    }

    AString mime;
    if (msg->findString("mime", &mime)) mMime = mime.c_str();
    msg->findInt32("width", &mWidth);
    msg->findInt32("height", &mHeight);

    OH_AVCodecCallback cb = { ohOnError, ohOnStreamChanged, ohOnNeedInputBuffer, ohOnNewOutputBuffer };
    OH_AVErrCode rc = oh.OH_VideoDecoder_RegisterCallback(mCodec, cb, this);
    if (rc != AV_ERR_OK) {
        ALOGE("[%s] OH RegisterCallback rc=%d", mName.c_str(), rc);
        mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);
        return;
    }
    auto configure = [&](bool* surfaceRgba) -> OH_AVErrCode {
        OH_AVFormat* of = formatToOh(msg, surfaceRgba);
        if (of == nullptr) return AV_ERR_NO_MEMORY;
        if (surfaceRgba && *surfaceRgba) mHadSurfaceRgba = true;
        ALOGI("[%s] OH Configure: %s", mName.c_str(), oh.OH_AVFormat_DumpInfo(of));
        const auto result = oh.OH_VideoDecoder_Configure(mCodec, of);
        oh.OH_AVFormat_Destroy(of);
        return result;
    };
    bool surfaceRgba = false;
    rc = configure(&surfaceRgba);
    if (rc != AV_ERR_OK && surfaceRgba) {
        ALOGW("[%s] surface RGBA configure rc=%d; retrying with default pixel format", mName.c_str(), rc);
        surfaceRgba = false;
        // A rejected Configure can put the OH object in ERROR.
        rc = resetOhLocked();
        if (rc == AV_ERR_OK) rc = oh.OH_VideoDecoder_RegisterCallback(mCodec, cb, this);
        if (rc == AV_ERR_OK) rc = configure(nullptr);
    }
    if (rc != AV_ERR_OK) {
        ALOGE("[%s] OH Configure rc=%d, format: %s", mName.c_str(), rc, msg->debugString(0).c_str());
        if (mCodec != nullptr) resetOhLocked();
        mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);
        return;
    }

    // Surface output: SetSurface must follow Configure (OH state machine).
    void* w = nullptr;
    if (msg->findPointer(kOhWindowKey, &w) && w != nullptr) {
        status_t err = bindWindowLocked(static_cast<ANativeWindow*>(w));
        if (err != OK) {
            // MediaCodec can return INVALID_OPERATION without resetting the component.
            resetOhLocked();
            mCallback->onError(err, ACTION_CODE_FATAL);
            return;
        }
    } else {
        releaseWindowLocked();
    }

    mConfiguredSinceReset = true;
    mSurfaceRgba = surfaceRgba;
    mInputFormat = msg->dup();
    mInputFormat->removeEntryByName(kOhWindowKey);
    mInputFormat->removeEntryByName(kOhProtectionKey);
    mInputFormat->removeEntryByName("native-window");
    mInputFormat->removeEntryByName("flags");
    mOutputFormat = outputFormatFromOh(nullptr);
    mState = kConfigured;
    ALOGI("[%s] configured (%dx%d, %s output)", mName.c_str(), mWidth, mHeight,
          mOhWindow ? "surface" : "buffer");
    OH_TRACE("[%s] configured %dx%d window=%p oh=%p", mName.c_str(), mWidth, mHeight, mWindow, mOhWindow);
    mCallback->onComponentConfigured(mInputFormat, mOutputFormat);
}

void OhCodec::onStart() {
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec == nullptr || mState != kConfigured) {
        ALOGE("[%s] start in state %d", mName.c_str(), mState);
        mCallback->onError(INVALID_OPERATION, ACTION_CODE_FATAL);
        return;
    }
    OH_AVErrCode rc = ohApi().OH_VideoDecoder_Start(mCodec);
    ALOGI("[%s] OH Start rc=%d", mName.c_str(), rc);
    OH_TRACE("[%s] start rc=%d", mName.c_str(), rc);
    if (rc != AV_ERR_OK) {
        mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);
        return;
    }
    mState = kRunning;
    mCallback->onStartCompleted();
}

void OhCodec::onShutdown(bool keepComponentAllocated) {
    OhApi& oh = ohApi();
    OH_TRACE("[%s] shutdown(%s) in state %d", mName.c_str(), keepComponentAllocated ? "stop" : "release", mState);
    {
        std::lock_guard<std::mutex> l(mLock);
        if (mCodec != nullptr) {
            if (mState == kRunning || mState == kFlushed) {
                OH_AVErrCode rc = oh.OH_VideoDecoder_Stop(mCodec);
                ALOGI("[%s] OH Stop rc=%d", mName.c_str(), rc);
            }
            mGeneration++;
            dropBuffersLocked();
            if (keepComponentAllocated) {
                // OH: Stop leaves the codec Configured; MediaCodec will
                // configure again before the next start (Reset happens there).
                mState = kConfigured;
            } else {
                OH_AVErrCode rc = oh.OH_VideoDecoder_Destroy(mCodec);
                ALOGI("[%s] OH Destroy rc=%d", mName.c_str(), rc);
                mCodec = nullptr;
                mState = kUninitialized;
                releaseWindowLocked();
            }
        }
    }
    if (keepComponentAllocated) {
        mCallback->onStopCompleted();
    } else {
        mCallback->onReleaseCompleted();
    }
}

void OhCodec::onFlush() {
    {
        std::lock_guard<std::mutex> l(mLock);
        if (mCodec == nullptr || mState != kRunning) {
            ALOGE("[%s] flush in state %d", mName.c_str(), mState);
            mCallback->onError(INVALID_OPERATION, ACTION_CODE_FATAL);
            return;
        }
        // MediaCodec has already discarded every buffer it held; OH drops its
        // own queues in Flush and re-offers input slots after Start.
        mGeneration++;
        dropBuffersLocked();
        OH_AVErrCode rc = ohApi().OH_VideoDecoder_Flush(mCodec);
        ALOGI("[%s] OH Flush rc=%d", mName.c_str(), rc);
        OH_TRACE("[%s] flush rc=%d", mName.c_str(), rc);
        if (rc != AV_ERR_OK) {
            mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);
            return;
        }
        mState = kFlushed;
    }
    mCallback->onFlushCompleted();
}

void OhCodec::onResume() {
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec == nullptr || mState != kFlushed) {
        ALOGW("[%s] resume in state %d ignored", mName.c_str(), mState);
        return;
    }
    OH_AVErrCode rc = ohApi().OH_VideoDecoder_Start(mCodec);
    ALOGI("[%s] OH Start after flush rc=%d", mName.c_str(), rc);
    OH_TRACE("[%s] resume rc=%d", mName.c_str(), rc);
    if (rc != AV_ERR_OK) {
        mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);
        return;
    }
    mState = kRunning;
}

void OhCodec::onSetParameters(const sp<AMessage>& params) {
    OhApi& oh = ohApi();
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec == nullptr) return;
    OH_AVFormat* of = oh.OH_AVFormat_Create();
    if (of == nullptr) return;
    bool any = false;
    int32_t v = 0;
    float fv = 0;
    if (oh.kScalingMode && params->findInt32("android._video-scaling", &v)) {
        // NATIVE_WINDOW_SCALING_MODE_SCALE_TO_WINDOW=1 / SCALE_CROP=2 == OH values
        oh.OH_AVFormat_SetIntValue(of, oh.kScalingMode, v == 2 ? SCALING_MODE_SCALE_CROP
                                                              : SCALING_MODE_SCALE_TO_WINDOW);
        any = true;
    }
    if (params->findInt32("frame-rate", &v)) {
        oh.OH_AVFormat_SetDoubleValue(of, oh.kFrameRate, (double)v);
        any = true;
    } else if (params->findFloat("frame-rate", &fv)) {
        oh.OH_AVFormat_SetDoubleValue(of, oh.kFrameRate, (double)fv);
        any = true;
    }
    if (oh.kLowLatency && params->findInt32("low-latency", &v)) {
        oh.OH_AVFormat_SetIntValue(of, oh.kLowLatency, v ? 1 : 0);
        any = true;
    }
    if (any) {
        OH_AVErrCode rc = oh.OH_VideoDecoder_SetParameter(mCodec, of);
        ALOGI("[%s] OH SetParameter rc=%d (%s)", mName.c_str(), rc, oh.OH_AVFormat_DumpInfo(of));
    } else {
        ALOGI("[%s] setParameters: no OH counterpart for %s", mName.c_str(), params->debugString(0).c_str());
    }
    oh.OH_AVFormat_Destroy(of);
}

// ---- OH callbacks (IPC listener thread): record and post ------------------

void OhCodec::ohOnError(OH_AVCodec* /*codec*/, int32_t errorCode, void* userData) {
    OhCodec* self = static_cast<OhCodec*>(userData);
    ALOGE("[%s] OH decoder error %d", self->mName.c_str(), errorCode);
    sp<AMessage> msg = new AMessage(kWhatOhError, self);
    msg->setInt32("generation", (int32_t)self->mGeneration.load());
    msg->setInt32("err", errorCode);
    msg->post();
}

void OhCodec::ohOnStreamChanged(OH_AVCodec* /*codec*/, OH_AVFormat* format, void* userData) {
    OhCodec* self = static_cast<OhCodec*>(userData);
    // `format` is only valid during this callback: convert now, deliver later.
    sp<AMessage> converted = self->outputFormatFromOh(format);
    sp<AMessage> msg = new AMessage(kWhatOhFormat, self);
    msg->setInt32("generation", (int32_t)self->mGeneration.load());
    msg->setMessage("format", converted);
    msg->post();
}

void OhCodec::ohOnNeedInputBuffer(OH_AVCodec* /*codec*/, uint32_t index, OH_AVBuffer* buffer, void* userData) {
    OhCodec* self = static_cast<OhCodec*>(userData);
    sp<AMessage> msg = new AMessage(kWhatOhInput, self);
    msg->setInt32("generation", (int32_t)self->mGeneration.load());
    msg->setInt32("index", (int32_t)index);
    msg->setPointer("buffer", buffer);
    msg->post();
}

void OhCodec::ohOnNewOutputBuffer(OH_AVCodec* /*codec*/, uint32_t index, OH_AVBuffer* buffer, void* userData) {
    OhCodec* self = static_cast<OhCodec*>(userData);
    OH_AVCodecBufferAttr attr = {};
    ohApi().OH_AVBuffer_GetBufferAttr(buffer, &attr);
    sp<AMessage> msg = new AMessage(kWhatOhOutput, self);
    msg->setInt32("generation", (int32_t)self->mGeneration.load());
    msg->setInt32("index", (int32_t)index);
    msg->setPointer("buffer", buffer);
    msg->setInt32("offset", attr.offset);
    msg->setInt32("size", attr.size);
    msg->setInt64("pts", attr.pts);
    msg->setInt32("ohflags", (int32_t)attr.flags);
    msg->post();
}

// ---- handler-thread buffer delivery ----------------------------------------

sp<OhCodecBuffer> OhCodec::makeInputBufferLocked(uint32_t index, uint8_t* base, int32_t cap) {
    // The MediaCodec looper may still read the just-queued wrapper for metrics.
    sp<OhCodecBuffer> buffer = new OhCodecBuffer(mInputFormat, new ABuffer(base, (size_t)cap), true, index);
    buffer->mBase = base;
    buffer->mCapacity = cap;
    buffer->setRange(0, 0);
    mInBufs[index] = buffer;
    return buffer;
}

void OhCodec::onOhInput(uint32_t index, OH_AVBuffer* buffer) {
    OhApi& oh = ohApi();
    sp<OhCodecBuffer> mcb;
    {
        std::unique_lock<std::mutex> l(mLock);
        if (mState != kRunning) {
            ALOGW("[%s] input slot %u offered in state %d; dropped", mName.c_str(), index, mState);
            return;
        }
        uint8_t* base = oh.OH_AVBuffer_GetAddr(buffer);
        int32_t cap = oh.OH_AVBuffer_GetCapacity(buffer);
        if (mInAv.count(index)) return;
        if (mPendingEosAfterPayload) {
            OH_AVCodec* codec = mCodec;
            mPendingEosAfterPayload = false;
            // The handler serializes this call with codec destruction.
            l.unlock();
            OH_AVCodecBufferAttr attr = {};
            attr.flags = AVCODEC_BUFFER_FLAGS_EOS;
            auto rc = oh.OH_AVBuffer_SetBufferAttr(buffer, &attr);
            if (rc == AV_ERR_OK) rc = oh.OH_VideoDecoder_PushInputBuffer(codec, index);
            if (rc != AV_ERR_OK) mCallback->onError(translateOh(rc), ACTION_CODE_FATAL);
            return;
        }
        if (mInputEnded) return;
        mInAv[index] = buffer;
        mcb = makeInputBufferLocked(index, base, cap);
    }
    mChannel->deliverInput(index, mcb);
}

void OhCodec::onOhOutput(uint32_t index, OH_AVBuffer* buffer, const OH_AVCodecBufferAttr& attr) {
    OhApi& oh = ohApi();
    sp<OhCodecBuffer> mcb;
    bool eos = (attr.flags & AVCODEC_BUFFER_FLAGS_EOS) != 0;
    {
        std::lock_guard<std::mutex> l(mLock);
        if (mState != kRunning) {
            ALOGW("[%s] output %u offered in state %d; freed", mName.c_str(), index, mState);
            oh.OH_VideoDecoder_FreeOutputBuffer(mCodec, index);
            return;
        }
        mOutAv[index] = buffer;
        // Surface mode: the frame lives in a graphic buffer the app never
        // touches, but MediaCodec::onReleaseOutputBuffer only renders when
        // buffer->size() != 0 (measured 2026-09-20: size-0 buffers were
        // discarded, the service reported "discard 100%").  ACodec's shape
        // for the same case is a CPU placeholder ABuffer of the frame size
        // with the range set to the filled length; do the same here.
        uint8_t* base = nullptr;
        int32_t cap = 0;
        bool placeholder = (mOhWindow != nullptr);
        // In surface mode the OH client reports no payload size for the
        // graphic buffer (attr.size == 0 measured 2026-09-20 on RK AVC); the
        // configured pixel format supplies a nominal, nonzero filled length.
        int32_t frameBytes = attr.size < 0 ? 0 : attr.size;
        if (placeholder && frameBytes == 0 && (!eos || !isOhSoftwareDecoder(mName))) {
            const int64_t pixels = int64_t(mWidth) * mHeight;
            const int32_t numerator = mSurfaceRgba ? 4 : 3;
            const int32_t denominator = mSurfaceRgba ? 1 : 2;
            const int64_t limit = int64_t(std::numeric_limits<int32_t>::max()) * denominator;
            frameBytes = mWidth > 0 && mHeight > 0 && pixels <= limit / numerator
                    ? pixels * numerator / denominator : 1;
        }
        if (!placeholder) {
            base = oh.OH_AVBuffer_GetAddr(buffer);
            cap = oh.OH_AVBuffer_GetCapacity(buffer);
        } else {
            cap = frameBytes;
        }
        if (mOutBufs.empty()) {
            ALOGI("[%s] first output: idx %u attr size %d offset %d pts %" PRId64 " flags 0x%x (%s)",
                  mName.c_str(), index, attr.size, attr.offset, attr.pts, attr.flags,
                  placeholder ? "surface" : "buffer");
            OH_TRACE("[%s] first output idx %u pts %" PRId64 " (%s)", mName.c_str(), index, attr.pts,
                     placeholder ? "surface" : "buffer");
        }
        sp<ABuffer> storage;
        if (placeholder) {
            auto old = mOutBufs.find(index);
            if (old != mOutBufs.end()) storage = old->second->mSurfaceStorage;
            if (!storage || storage->capacity() < (size_t)cap) storage = new ABuffer((size_t)cap);
            base = storage->base();
        }
        sp<ABuffer> data = new ABuffer(base, (size_t)cap);
        mcb = new OhCodecBuffer(mOutputFormat, data, false, index);
        mcb->mSurfaceStorage = storage;
        mcb->mBase = base;
        mcb->mCapacity = cap;
        mOutBufs[index] = mcb;
        if (placeholder) {
            mcb->setRange(0, (size_t)frameBytes);
        } else if (base != nullptr && attr.offset >= 0 && attr.size >= 0 &&
                   (size_t)attr.offset + (size_t)attr.size <= (size_t)cap) {
            mcb->setRange((size_t)attr.offset, (size_t)attr.size);
        } else {
            mcb->setRange(0, 0);
        }
        mcb->meta()->setInt64("timeUs", attr.pts);
        mcb->meta()->setInt32("flags", (int32_t)flagsFromOh(attr.flags));
    }
    mChannel->deliverOutput(index, mcb);
    if (eos) mCallback->onEos(OK);
}

void OhCodec::onOhError(int32_t errorCode) {
    ALOGE("[%s] fatal OH error %d", mName.c_str(), errorCode);
    OH_TRACE("[%s] OH error %d", mName.c_str(), errorCode);
    mCallback->onError(errorCode == AV_ERR_SERVICE_DIED ? DEAD_OBJECT : UNKNOWN_ERROR,
                       ACTION_CODE_FATAL);
}

// ---- channel bodies (MediaCodec looper thread) ------------------------------

status_t OhCodec::queueInput(const sp<MediaCodecBuffer>& buffer) {
    OhApi& oh = ohApi();
    OhCodecBuffer* ob = asOhBuffer(buffer);
    if (ob == nullptr || !ob->mInput) return BAD_VALUE;
    int64_t timeUs = 0;
    int32_t eos = 0, csd = 0, decodeOnly = 0;
    buffer->meta()->findInt64("timeUs", &timeUs);
    buffer->meta()->findInt32("eos", &eos);
    buffer->meta()->findInt32("csd", &csd);
    buffer->meta()->findInt32("decode-only", &decodeOnly);
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec == nullptr || mState != kRunning) {
        ALOGE("[%s] queueInputBuffer in state %d", mName.c_str(), mState);
        return INVALID_OPERATION;
    }
    auto it = mInAv.find(ob->mIndex);
    auto owned = mInBufs.find(ob->mIndex);
    if (it == mInAv.end() || owned == mInBufs.end() || owned->second.get() != ob) {
        ALOGE("[%s] queueInputBuffer(%u): slot not owned by client", mName.c_str(), ob->mIndex);
        return BAD_VALUE;
    }

    uint8_t* dst = oh.OH_AVBuffer_GetAddr(it->second);
    const int32_t capacity = oh.OH_AVBuffer_GetCapacity(it->second);
    const size_t offset = buffer->offset();
    const size_t size = buffer->size();
    const size_t pending = mPendingCsd.size();
    const bool soft = isOhSoftwareDecoder(mName);
    if (mInputEnded) return INVALID_OPERATION;
    const size_t cap = capacity < 0 ? 0 : static_cast<size_t>(capacity);
    // MediaCodec owns the slot on failure and sets only true flags on retry.
    auto retry = [&](status_t error) {
        buffer->meta()->clear();
        return error;
    };
    if (offset > cap || size > cap - offset || (size && !dst)) return retry(NO_MEMORY);

    // Coalesce Annex B data, absorb libvpx metadata, and preserve other CSD packets.
    const bool annexB = mMime == "video/avc" || mMime == "video/hevc";
    const bool vpx = mMime == "video/x-vnd.on2.vp9";
    if (soft && csd && !eos && (annexB || vpx)) {
        if (size && annexB) {
            if (pending > cap || size > cap - pending) return retry(NO_MEMORY);
            mPendingCsd.insert(mPendingCsd.end(), dst + offset, dst + offset + size);
        }
        sp<AMessage> msg = new AMessage(kWhatRedeliverInput, this);
        msg->setInt32("index", ob->mIndex);
        msg->setInt32("generation", static_cast<int32_t>(mGeneration.load()));
        status_t rc = msg->post();
        if (rc == OK) return OK;
        mPendingCsd.resize(pending);
        return retry(rc);
    }

    // OH flags: EOS=0x1, SYNC_FRAME=0x2, INCOMPLETE_FRAME=0x4,
    // CODEC_DATA=0x8, DISCARD=0x10. These are independent of MediaCodec flags.
    OH_AVCodecBufferAttr attr = {};
    attr.pts = timeUs;
    // FCodec turns any EOS-marked packet into an empty FFmpeg drain packet.
    const bool splitEos = soft && eos && size;
    if (eos && !splitEos) attr.flags |= AVCODEC_BUFFER_FLAGS_EOS;
    if (csd && (!soft || !eos)) attr.flags |= AVCODEC_BUFFER_FLAGS_CODEC_DATA;
    if (decodeOnly && (!soft || !eos)) attr.flags |= AVCODEC_BUFFER_FLAGS_DISCARD;
    const size_t prefix = soft && size ? pending : 0;
    if (size && prefix > cap - size) return retry(NO_MEMORY);
    std::vector<uint8_t> saved;
    if (soft && size && (prefix || offset)) {
        const size_t dirtyEnd = std::max(prefix + size, offset + size);
        saved.assign(dst, dst + dirtyEnd);
        // FCodec reads from address zero regardless of the buffer offset.
        memmove(dst + prefix, dst + offset, size);
        if (prefix) memcpy(dst, mPendingCsd.data(), prefix);
    }
    attr.offset = soft ? 0 : static_cast<int32_t>(offset);
    attr.size = static_cast<int32_t>(prefix + size);
    auto rc = oh.OH_AVBuffer_SetBufferAttr(it->second, &attr);
    if (rc == AV_ERR_OK) rc = oh.OH_VideoDecoder_PushInputBuffer(mCodec, ob->mIndex);
    if (rc != AV_ERR_OK) {
        if (!saved.empty()) memcpy(dst, saved.data(), saved.size());
        ALOGE("[%s] queue input (%u, size %d, flags 0x%x) rc=%d", mName.c_str(),
              ob->mIndex, attr.size, attr.flags, rc);
        return retry(translateOh(rc));
    }
    if (soft && (size || eos)) mPendingCsd.clear();
    mPendingEosAfterPayload = splitEos;
    mInputEnded = soft && eos;
    mInAv.erase(it);
    return OK;
}

status_t OhCodec::renderOutput(const sp<MediaCodecBuffer>& buffer, int64_t timestampNs) {
    OhApi& oh = ohApi();
    OhCodecBuffer* ob = asOhBuffer(buffer);
    if (ob == nullptr || ob->mInput) return BAD_VALUE;
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec == nullptr) return NO_INIT;
    auto it = mOutAv.find(ob->mIndex);
    if (it == mOutAv.end()) {
        ALOGE("[%s] renderOutputBuffer(%u): not owned by client", mName.c_str(), ob->mIndex);
        return BAD_VALUE;
    }
    mOutAv.erase(it);
    if (mOhWindow == nullptr) {
        // Buffer-mode output: "render" means hand the slot back.
        return translateOh(oh.OH_VideoDecoder_FreeOutputBuffer(mCodec, ob->mIndex));
    }
    // MediaCodec passes mediaTimeUs*1000 when the app gave no render time
    // (onReleaseOutputBuffer) — a stream clock, not CLOCK_MONOTONIC.  OH's
    // AtTime variant schedules against the system clock, so only a timestamp
    // that plausibly IS a system time (within 10 s of now) is forwarded as a
    // schedule; anything else renders immediately, as Android does.
    const int64_t now = systemTime(SYSTEM_TIME_MONOTONIC);
    const int64_t window = 10LL * 1000 * 1000 * 1000;
    OH_AVErrCode rc;
    if (timestampNs > now - window && timestampNs < now + window) {
        rc = oh.OH_VideoDecoder_RenderOutputBufferAtTime(mCodec, ob->mIndex, timestampNs);
    } else {
        rc = oh.OH_VideoDecoder_RenderOutputBuffer(mCodec, ob->mIndex);
    }
    if (rc != AV_ERR_OK) {
        ALOGE("[%s] RenderOutputBuffer(%u) rc=%d", mName.c_str(), ob->mIndex, rc);
    }
    return translateOh(rc);
}

status_t OhCodec::discard(const sp<MediaCodecBuffer>& buffer) {
    OhApi& oh = ohApi();
    OhCodecBuffer* ob = asOhBuffer(buffer);
    if (ob == nullptr) return BAD_VALUE;
    std::lock_guard<std::mutex> l(mLock);
    if (ob->mInput) {
        // A stale wrapper cannot withdraw a newly delivered slot.
        auto active = mInBufs.find(ob->mIndex);
        if (active != mInBufs.end() && active->second.get() == ob) mInAv.erase(ob->mIndex);
        return OK;
    }
    auto it = mOutAv.find(ob->mIndex);
    if (it == mOutAv.end()) return OK;   // already returned (flush/stop)
    mOutAv.erase(it);
    if (mCodec == nullptr) return OK;
    OH_AVErrCode rc = oh.OH_VideoDecoder_FreeOutputBuffer(mCodec, ob->mIndex);
    return rc == AV_ERR_OK ? OK : translateOh(rc);
}

void OhCodec::inputArray(Vector<sp<MediaCodecBuffer>>* array) {
    // Legacy getInputBuffers(): the OH slot set is fixed per configure, so the
    // slots seen so far are the array; unseen indices are left empty (design
    // 9.3 registers the "array before first offer" corner).
    std::lock_guard<std::mutex> l(mLock);
    array->clear();
    if (mInBufs.empty()) return;
    array->insertAt(nullptr, 0, mInBufs.rbegin()->first + 1);
    for (const auto& kv : mInBufs) array->editItemAt(kv.first) = kv.second;
}

void OhCodec::outputArray(Vector<sp<MediaCodecBuffer>>* array) {
    std::lock_guard<std::mutex> l(mLock);
    array->clear();
    if (mOutBufs.empty()) return;
    array->insertAt(nullptr, 0, mOutBufs.rbegin()->first + 1);
    for (const auto& kv : mOutBufs) array->editItemAt(kv.first) = kv.second;
}

// ---- channel forwarding -----------------------------------------------------

status_t OhBufferChannel::queueInputBuffer(const sp<MediaCodecBuffer>& buffer) {
    std::lock_guard<std::mutex> l(mLock);
    return mCodec ? mCodec->queueInput(buffer) : NO_INIT;
}

status_t OhBufferChannel::renderOutputBuffer(const sp<MediaCodecBuffer>& buffer, int64_t timestampNs) {
    std::lock_guard<std::mutex> l(mLock);
    return mCodec ? mCodec->renderOutput(buffer, timestampNs) : NO_INIT;
}

status_t OhBufferChannel::discardBuffer(const sp<MediaCodecBuffer>& buffer) {
    std::lock_guard<std::mutex> l(mLock);
    return mCodec ? mCodec->discard(buffer) : NO_INIT;
}

void OhBufferChannel::getInputBufferArray(Vector<sp<MediaCodecBuffer>>* array) {
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec) mCodec->inputArray(array); else array->clear();
}

void OhBufferChannel::getOutputBufferArray(Vector<sp<MediaCodecBuffer>>* array) {
    std::lock_guard<std::mutex> l(mLock);
    if (mCodec) mCodec->outputArray(array); else array->clear();
}

}  // namespace android
