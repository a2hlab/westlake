/*
 * oh_camera_session.cpp — stage C-2a: one opened OH camera, its capture
 * session, its preview stream, and the reverse callbacks.
 *
 * Shape of the OH side (all signatures from the generated IDL headers in
 * liboh_kit_camera):
 *   ICameraService::CreateCameraDevice(id)            -> ICameraDeviceService
 *   device->SetCallback(ICameraDeviceServiceCallback) + device->Open()
 *   ICameraService::CreateCaptureSession(operationMode) -> ICaptureSession
 *   session->BeginConfig()
 *   ICameraService::CreatePreviewOutput(producer, format, w, h) -> IStreamRepeat
 *   session->AddInput(device) / AddOutput(StreamType::REPEAT, stream)
 *   session->CommitConfig() / Start() / Stop() / Release()
 *
 * The producer comes from the App's own Surface, without any new mechanism:
 * android_view_Surface.cpp.patch stores an ANativeWindow* in
 * Surface.mNativeObject and identifies adapter-owned ones with
 * oh_anw_is_ours(); oh_anw_get_oh() hands back the OHNativeWindow, whose
 * `surface` is the OH consumer-side Surface, and GetProducer() is what the
 * camera service needs.  Both hooks already exist in this same .so
 * (surface/jni/oh_anativewindow_bridge.cpp), so they are declared, not built.
 *
 * Threading: the three callback stubs run on OH binder threads and only hand
 * data to Java.  No main-looper hop here on purpose -- the Java side calls
 * ICameraDeviceCallbacks, and CameraDeviceImpl is the component that owns the
 * App's Executor and does the dispatch, exactly as it does for a real
 * cameraserver.
 *
 * Design: doc/design/core-service/camera_adapter_design.html §5.3 / §6.2 / §6.4.
 */

#include "oh_camera_session.h"

#include <atomic>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "icamera_service.h"
#include "icamera_device_service.h"
#include "icapture_session.h"
#include "istream_repeat.h"
#include "camera_device_service_callback_stub.h"
#include "stream_repeat_callback_stub.h"
#include "capture_session_callback_stub.h"

// OH window -> OH Surface -> IBufferProducer.  Reading the existing `surface`
// field of struct NativeWindow is safe here (same pristine source, same
// toolchain as liboh_kit_surface); nothing is added to the struct.
#include "external_window.h"
#include "native_window.h"

// The stream format the camera service wants is the HDI camera_format_t, not
// the framework CameraFormat and not Android's: HCameraService feeds it to
// g_cameraToPixelFormat, whose keys are OHOS_CAMERA_FORMAT_* (camera_util.cpp).
// So the Android-side format has to be resolved against this camera's own
// advertised configurations -- see PickHdiFormat.
#include "camera_device_ability_items.h"
#include "camera_metadata_operator.h"

#include "oh_adapter_log_domains.h"

#ifdef LOG_TAG
#undef LOG_TAG
#endif
#ifdef LOG_DOMAIN
#undef LOG_DOMAIN
#endif
#define LOG_TAG "OH_CameraSession"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "hilog/log.h"

#define LOGI(fmt, ...) HILOG_INFO(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGW(fmt, ...) HILOG_WARN(LOG_CORE, fmt, ##__VA_ARGS__)
#define LOGE(fmt, ...) HILOG_ERROR(LOG_CORE, fmt, ##__VA_ARGS__)

// Implemented in surface/jni/oh_anativewindow_bridge.cpp, same library.
extern "C" int oh_anw_is_ours(const void* window);
extern "C" OHNativeWindow* oh_anw_get_oh(struct ANativeWindow* aosp);

// Implemented in oh_camera_client.cpp: the cached ICameraService handle.
namespace oh_adapter {
OHOS::sptr<OHOS::CameraStandard::ICameraService> CameraService();
}

namespace oh_adapter {
namespace {

using namespace OHOS::CameraStandard;
using OHOS::sptr;
// ErrCode / ERR_OK come from OHOS's errors.h, not from the CameraStandard
// namespace; the generated interfaces use them unqualified because they sit in
// namespace OHOS themselves.
using OHOS::ErrCode;
using OHOS::ERR_OK;

JavaVM* g_vm = nullptr;

/** Java entry points for the reverse callbacks (all static, all on the adapter). */
jclass g_deviceUserCls = nullptr;
jmethodID g_onDeviceError = nullptr;
jmethodID g_onDeviceResult = nullptr;
jmethodID g_onFrameStarted = nullptr;
jmethodID g_onFrameEnded = nullptr;
jmethodID g_onFrameError = nullptr;
jmethodID g_onSessionError = nullptr;

struct CamStream;

struct CamDevice {
    std::string cameraId;
    sptr<ICameraDeviceService> device;
    sptr<ICameraDeviceServiceCallback> deviceCb;
    sptr<ICaptureSession> session;
    sptr<ICaptureSessionCallback> sessionCb;
    std::map<int32_t, CamStream*> streams;   // streamId -> stream
    int32_t nextStreamId = 1;
    bool opened = false;
    std::mutex lock;
};

struct CamStream {
    int32_t streamId = 0;
    int32_t androidFormat = 0;
    sptr<IStreamRepeat> repeat;
    sptr<IStreamRepeatCallback> cb;
    CamDevice* owner = nullptr;
};

// --- JNI thread helper -----------------------------------------------------
class AttachedEnv {
public:
    AttachedEnv()
    {
        if (g_vm == nullptr) {
            return;
        }
        if (g_vm->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6) == JNI_OK) {
            return;
        }
        if (g_vm->AttachCurrentThread(&env_, nullptr) == JNI_OK) {
            attached_ = true;
        } else {
            env_ = nullptr;
        }
    }
    ~AttachedEnv()
    {
        if (attached_ && g_vm != nullptr) {
            g_vm->DetachCurrentThread();
        }
    }
    JNIEnv* get() const { return env_; }

private:
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

void CallStaticVoid(jmethodID m, jlong handle, jint a, jint b)
{
    if (m == nullptr || g_deviceUserCls == nullptr) {
        LOGE("callback method not bound (handle=0x%{public}llx)", (unsigned long long)handle);
        return;
    }
    AttachedEnv ae;
    JNIEnv* env = ae.get();
    if (env == nullptr) {
        LOGE("no JNIEnv for callback (handle=0x%{public}llx)", (unsigned long long)handle);
        return;
    }
    env->CallStaticVoidMethod(g_deviceUserCls, m, handle, a, b);
    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
    }
}

// --- reverse callback stubs ------------------------------------------------

class DeviceCallback : public CameraDeviceServiceCallbackStub {
public:
    explicit DeviceCallback(jlong handle) : handle_(handle) { }

    ErrCode OnError(int32_t errorType, int32_t errorMsg) override
    {
        LOGW("OnError type=%{public}d msg=%{public}d", errorType, errorMsg);
        CallStaticVoid(g_onDeviceError, handle_, errorType, errorMsg);
        return ERR_OK;
    }

    ErrCode OnResult(uint64_t timestamp, const std::shared_ptr<CameraMetadata>& results) override
    {
        // C-2a hands Java the fact and the timestamp; translating the result
        // metadata into ANDROID_* result keys is C-2b (design §5.6), and the
        // Java side says so once per session rather than silently dropping it.
        (void)results;
        AttachedEnv ae;
        JNIEnv* env = ae.get();
        if (env == nullptr || g_onDeviceResult == nullptr) {
            return ERR_OK;
        }
        env->CallStaticVoidMethod(g_deviceUserCls, g_onDeviceResult, handle_,
                                  static_cast<jlong>(timestamp));
        if (env->ExceptionCheck()) {
            env->ExceptionDescribe();
            env->ExceptionClear();
        }
        return ERR_OK;
    }

private:
    jlong handle_;
};

class RepeatCallback : public StreamRepeatCallbackStub {
public:
    RepeatCallback(jlong handle, int32_t streamId) : handle_(handle), streamId_(streamId) { }

    ErrCode OnFrameStarted() override
    {
        CallStaticVoid(g_onFrameStarted, handle_, streamId_, 0);
        return ERR_OK;
    }
    ErrCode OnFrameEnded(int32_t frameCount) override
    {
        CallStaticVoid(g_onFrameEnded, handle_, streamId_, frameCount);
        return ERR_OK;
    }
    ErrCode OnFrameError(int32_t errorCode) override
    {
        LOGW("stream %{public}d OnFrameError %{public}d", streamId_, errorCode);
        CallStaticVoid(g_onFrameError, handle_, streamId_, errorCode);
        return ERR_OK;
    }
    // The remaining callbacks describe OH-only concepts (sketch, deferred video
    // enhancement, pause/resume of a repeat stream) that Android's
    // ICameraDeviceCallbacks has nowhere to deliver.  Logged, not forwarded.
    ErrCode OnSketchStatusChanged(SketchStatus status) override
    {
        LOGI("stream %{public}d sketch status %{public}d (OH-only, not forwarded)",
             streamId_, static_cast<int32_t>(status));
        return ERR_OK;
    }
    ErrCode OnDeferredVideoEnhancementInfo(const CaptureEndedInfoExt& info) override
    {
        (void)info;
        LOGI("stream %{public}d deferred video enhancement info (OH-only)", streamId_);
        return ERR_OK;
    }
    ErrCode OnFramePaused() override
    {
        LOGI("stream %{public}d frame paused (OH-only)", streamId_);
        return ERR_OK;
    }
    ErrCode OnFrameResumed() override
    {
        LOGI("stream %{public}d frame resumed (OH-only)", streamId_);
        return ERR_OK;
    }

private:
    jlong handle_;
    int32_t streamId_;
};

class SessionCallback : public CaptureSessionCallbackStub {
public:
    explicit SessionCallback(jlong handle) : handle_(handle) { }
    ErrCode OnError(int32_t errorCode) override
    {
        LOGW("session OnError %{public}d", errorCode);
        CallStaticVoid(g_onSessionError, handle_, errorCode, 0);
        return ERR_OK;
    }

private:
    jlong handle_;
};

// --- helpers ---------------------------------------------------------------

CamDevice* AsDevice(jlong handle)
{
    return reinterpret_cast<CamDevice*>(handle);
}

// Android HAL formats, as they appear in SCALER_AVAILABLE_STREAM_CONFIGURATIONS.
constexpr int32_t ANDROID_FORMAT_BLOB = 0x21;
constexpr int32_t ANDROID_FORMAT_IMPLEMENTATION_DEFINED = 0x22;
constexpr int32_t ANDROID_FORMAT_YUV_420_888 = 0x23;

/** Is this HDI format a YUV 4:2:0 format consumable by OH_ConsumerSurface ImageReader? */
bool IsYuv420Format(int32_t hdiFormat)
{
    switch (hdiFormat) {
        case OHOS_CAMERA_FORMAT_YCRCB_420_SP:
        case OHOS_CAMERA_FORMAT_YCBCR_420_SP:
        case OHOS_CAMERA_FORMAT_YCBCR_420_888:
            return true;
        default:
            return false;
    }
}

/** Is this HDI format one that a window surface can consume? */
bool IsWindowFormat(int32_t hdiFormat)
{
    switch (hdiFormat) {
        case OHOS_CAMERA_FORMAT_RGBA_8888:
        case OHOS_CAMERA_FORMAT_YCRCB_420_SP:
        case OHOS_CAMERA_FORMAT_YCBCR_420_SP:
        case OHOS_CAMERA_FORMAT_YCBCR_420_888:
        case OHOS_CAMERA_FORMAT_422_YUYV:
        case OHOS_CAMERA_FORMAT_422_UYVY:
            return true;
        default:
            return false;
    }
}

/**
 * Resolve the Android stream format to the HDI format this camera advertises
 * for that size.
 *
 * Android's IMPLEMENTATION_DEFINED says "producer and consumer agree", so there
 * is no single HDI value it maps to: the right one is whichever window-capable
 * format the camera itself offers at this resolution (RGBA_8888 on one board,
 * YCRCB_420_SP on another).  Reading it out of the ability keeps the choice
 * device-independent.  BLOB maps to JPEG, which is unambiguous.
 *
 * Returns 0 when the camera offers nothing matching, which is a real
 * configuration error rather than something to paper over with a guess.
 */
int32_t PickHdiFormat(const std::string& cameraId, int32_t androidFormat,
                      int32_t width, int32_t height)
{
    if (androidFormat == ANDROID_FORMAT_BLOB) {
        return OHOS_CAMERA_FORMAT_JPEG;
    }
    const bool wantYuv420 = (androidFormat == ANDROID_FORMAT_YUV_420_888);
    if (androidFormat != ANDROID_FORMAT_IMPLEMENTATION_DEFINED && !wantYuv420) {
        LOGE("PickHdiFormat: android format 0x%{public}x is not bridged", androidFormat);
        return 0;
    }
    auto svc = CameraService();
    if (svc == nullptr) {
        return 0;
    }
    std::shared_ptr<CameraMetadata> ability;
    int32_t rc = svc->GetCameraAbility(cameraId, ability);
    if (rc != 0 || ability == nullptr || ability->get() == nullptr) {
        LOGE("PickHdiFormat: GetCameraAbility(%{public}s) rc=%{public}d", cameraId.c_str(), rc);
        return 0;
    }
    camera_metadata_item_t item {};
    if (OHOS::Camera::FindCameraMetadataItem(ability->get(),
            OHOS_ABILITY_STREAM_AVAILABLE_BASIC_CONFIGURATIONS, &item) != CAM_META_SUCCESS ||
        item.data_type != META_TYPE_INT32) {
        LOGE("PickHdiFormat: camera %{public}s reports no basic configurations",
             cameraId.c_str());
        return 0;
    }
    const uint32_t unitStep = 3;   // (format, width, height)
    int32_t fallback = 0;
    for (uint32_t i = 0; i + unitStep - 1 < item.count; i += unitStep) {
        int32_t f = item.data.i32[i];
        if (wantYuv420 ? !IsYuv420Format(f) : !IsWindowFormat(f)) {
            continue;
        }
        if (item.data.i32[i + 1] == width && item.data.i32[i + 2] == height) {
            return f;
        }
        if (fallback == 0) {
            fallback = f;
        }
    }
    if (fallback != 0) {
        // Size mismatch is the App's business (it asked for a size the camera
        // does not list); say so and keep the format choice, because the
        // service validates the size itself at CommitConfig.
        LOGW("PickHdiFormat: %{public}dx%{public}d not in this camera's window配置 list;"
             " using advertised format %{public}d", width, height, fallback);
    } else {
        LOGE("PickHdiFormat: camera %{public}s advertises no window-capable format",
             cameraId.c_str());
    }
    return fallback;
}

sptr<OHOS::IBufferProducer> ProducerOfSurface(jlong nativeSurface)
{
    if (nativeSurface == 0) {
        LOGE("createStream: Surface has no native object");
        return nullptr;
    }
    void* p = reinterpret_cast<void*>(nativeSurface);
    if (oh_anw_is_ours(p) == 0) {
        // A Surface this system did not create (e.g. an ImageReader's, whose
        // BufferQueue is AOSP's own): there is no OH producer to hand the
        // camera service.  Honest failure, named -- design §3.5 / §9.3.
        LOGE("createStream: Surface 0x%{public}llx is not adapter-owned (no OH producer)",
             (unsigned long long)nativeSurface);
        return nullptr;
    }
    OHNativeWindow* win = oh_anw_get_oh(reinterpret_cast<struct ANativeWindow*>(p));
    if (win == nullptr || win->surface == nullptr) {
        LOGE("createStream: adapter window 0x%{public}llx carries no OH surface",
             (unsigned long long)nativeSurface);
        return nullptr;
    }
    sptr<OHOS::IBufferProducer> producer = win->surface->GetProducer();
    if (producer == nullptr) {
        LOGE("createStream: OH surface has no producer");
    }
    return producer;
}

// --- natives ---------------------------------------------------------------

jlong cam_open(JNIEnv* env, jclass, jstring jCameraId)
{
    if (jCameraId == nullptr) {
        return 0;
    }
    auto svc = CameraService();
    if (svc == nullptr) {
        LOGE("cam_open: no camera service");
        return 0;
    }
    const char* chars = env->GetStringUTFChars(jCameraId, nullptr);
    if (chars == nullptr) {
        return 0;
    }
    std::string cameraId(chars);
    env->ReleaseStringUTFChars(jCameraId, chars);

    auto* dev = new CamDevice();
    dev->cameraId = cameraId;
    jlong handle = reinterpret_cast<jlong>(dev);

    int32_t rc = svc->CreateCameraDevice(cameraId, dev->device);
    if (rc != 0 || dev->device == nullptr) {
        LOGE("cam_open(%{public}s): CreateCameraDevice rc=%{public}d", cameraId.c_str(), rc);
        delete dev;
        return 0;
    }
    dev->deviceCb = new DeviceCallback(handle);
    rc = dev->device->SetCallback(dev->deviceCb);
    if (rc != 0) {
        LOGW("cam_open(%{public}s): SetCallback rc=%{public}d", cameraId.c_str(), rc);
    }
    rc = dev->device->Open();
    if (rc != 0) {
        LOGE("cam_open(%{public}s): Open rc=%{public}d", cameraId.c_str(), rc);
        dev->device->Release();
        delete dev;
        return 0;
    }
    dev->opened = true;
    LOGW("cam_open(%{public}s) -> handle=0x%{public}llx", cameraId.c_str(),
         (unsigned long long)handle);
    return handle;
}

void cam_close(JNIEnv*, jclass, jlong handle)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr) {
        return;
    }
    LOGW("cam_close(0x%{public}llx): %{public}zu stream(s)", (unsigned long long)handle,
         dev->streams.size());
    {
        std::lock_guard<std::mutex> g(dev->lock);
        for (auto& kv : dev->streams) {
            CamStream* s = kv.second;
            if (s->repeat != nullptr) {
                s->repeat->Stop();
                s->repeat->Release();
            }
            delete s;
        }
        dev->streams.clear();
        if (dev->session != nullptr) {
            dev->session->Stop();
            dev->session->Release();
            dev->session = nullptr;
        }
        if (dev->device != nullptr) {
            if (dev->opened) {
                dev->device->Close();
            }
            dev->device->Release();
            dev->device = nullptr;
        }
    }
    delete dev;
}

jint sess_new(JNIEnv*, jclass, jlong handle, jint operationMode)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr) {
        return -1;
    }
    auto svc = CameraService();
    if (svc == nullptr) {
        return -1;
    }
    std::lock_guard<std::mutex> g(dev->lock);
    if (dev->session != nullptr) {
        // A second configure on the same device reuses the session, which is
        // what Android's beginConfigure on an already-configured device means.
        return 0;
    }
    int32_t rc = svc->CreateCaptureSession(dev->session, operationMode);
    if (rc != 0 || dev->session == nullptr) {
        LOGE("sess_new: CreateCaptureSession(mode=%{public}d) rc=%{public}d", operationMode, rc);
        return rc != 0 ? rc : -1;
    }
    dev->sessionCb = new SessionCallback(handle);
    int32_t cbRc = dev->session->SetCallback(dev->sessionCb);
    if (cbRc != 0) {
        LOGW("sess_new: session SetCallback rc=%{public}d", cbRc);
    }
    LOGW("sess_new(mode=%{public}d) ok", operationMode);
    return 0;
}

jint sess_cfg(JNIEnv*, jclass, jlong handle)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr || dev->session == nullptr) {
        return -1;
    }
    int32_t rc = dev->session->BeginConfig();
    LOGW("sess_cfg (BeginConfig) rc=%{public}d", rc);
    return rc;
}

jint stream_new(JNIEnv*, jclass, jlong handle, jlong nativeSurface, jint format,
                jint width, jint height)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr || dev->session == nullptr) {
        return -1;
    }
    auto svc = CameraService();
    if (svc == nullptr) {
        return -1;
    }
    sptr<OHOS::IBufferProducer> producer = ProducerOfSurface(nativeSurface);
    if (producer == nullptr) {
        return -1;
    }
    auto* stream = new CamStream();
    std::lock_guard<std::mutex> g(dev->lock);
    stream->streamId = dev->nextStreamId++;
    stream->androidFormat = format;
    stream->owner = dev;

    int32_t hdiFormat = PickHdiFormat(dev->cameraId, format, width, height);
    if (hdiFormat == 0) {
        delete stream;
        return -1;
    }
    int32_t rc = svc->CreatePreviewOutput(producer, hdiFormat, width, height, stream->repeat);
    if (rc != 0 || stream->repeat == nullptr) {
        LOGE("stream_new: CreatePreviewOutput(hdiFmt=%{public}d %{public}dx%{public}d)"
             " rc=%{public}d", hdiFormat, width, height, rc);
        delete stream;
        return -1;
    }
    stream->cb = new RepeatCallback(handle, stream->streamId);
    int32_t cbRc = stream->repeat->SetCallback(stream->cb);
    if (cbRc != 0) {
        LOGW("stream_new: stream SetCallback rc=%{public}d", cbRc);
    }
    rc = dev->session->AddOutput(StreamType::REPEAT, stream->repeat->AsObject());
    if (rc != 0) {
        LOGE("stream_new: AddOutput rc=%{public}d", rc);
        stream->repeat->Release();
        delete stream;
        return -1;
    }
    dev->streams[stream->streamId] = stream;
    LOGW("stream_new: streamId=%{public}d androidFmt=0x%{public}x -> hdiFmt=%{public}d"
         " %{public}dx%{public}d", stream->streamId, format, hdiFormat, width, height);
    return stream->streamId;
}

jint sess_commit(JNIEnv*, jclass, jlong handle)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr || dev->session == nullptr || dev->device == nullptr) {
        return -1;
    }
    int32_t rc = dev->session->AddInput(dev->device);
    if (rc != 0) {
        LOGE("sess_commit: AddInput rc=%{public}d", rc);
        return rc;
    }
    rc = dev->session->CommitConfig();
    LOGW("sess_commit (AddInput + CommitConfig) rc=%{public}d", rc);
    return rc;
}

jint sess_start(JNIEnv*, jclass, jlong handle)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr || dev->session == nullptr) {
        return -1;
    }
    int32_t rc = dev->session->Start();
    LOGW("sess_start rc=%{public}d", rc);
    return rc;
}

jint sess_stop(JNIEnv*, jclass, jlong handle)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr || dev->session == nullptr) {
        return -1;
    }
    int32_t rc = dev->session->Stop();
    LOGW("sess_stop rc=%{public}d", rc);
    return rc;
}

CamStream* FindStream(CamDevice* dev, jint streamId)
{
    auto it = dev->streams.find(streamId);
    return it == dev->streams.end() ? nullptr : it->second;
}

jint stream_start(JNIEnv*, jclass, jlong handle, jint streamId)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr) {
        return -1;
    }
    std::lock_guard<std::mutex> g(dev->lock);
    CamStream* s = FindStream(dev, streamId);
    if (s == nullptr || s->repeat == nullptr) {
        LOGE("stream_start: no stream %{public}d", streamId);
        return -1;
    }
    int32_t rc = s->repeat->Start();
    LOGW("stream_start(%{public}d) rc=%{public}d", streamId, rc);
    return rc;
}

jint stream_stop(JNIEnv*, jclass, jlong handle, jint streamId)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr) {
        return -1;
    }
    std::lock_guard<std::mutex> g(dev->lock);
    CamStream* s = FindStream(dev, streamId);
    if (s == nullptr || s->repeat == nullptr) {
        return -1;
    }
    int32_t rc = s->repeat->Stop();
    LOGW("stream_stop(%{public}d) rc=%{public}d", streamId, rc);
    return rc;
}

jint stream_free(JNIEnv*, jclass, jlong handle, jint streamId)
{
    CamDevice* dev = AsDevice(handle);
    if (dev == nullptr) {
        return -1;
    }
    std::lock_guard<std::mutex> g(dev->lock);
    CamStream* s = FindStream(dev, streamId);
    if (s == nullptr) {
        return -1;
    }
    int32_t rc = 0;
    if (s->repeat != nullptr) {
        s->repeat->Stop();
        if (dev->session != nullptr) {
            rc = dev->session->RemoveOutput(StreamType::REPEAT, s->repeat->AsObject());
        }
        s->repeat->Release();
    }
    dev->streams.erase(streamId);
    delete s;
    LOGW("stream_free(%{public}d) rc=%{public}d", streamId, rc);
    return rc;
}

const JNINativeMethod kDeviceMethods[] = {
    { "nativeOpen",        "(Ljava/lang/String;)J", reinterpret_cast<void*>(cam_open) },
    { "nativeClose",       "(J)V",                  reinterpret_cast<void*>(cam_close) },
    { "nativeSessNew",     "(JI)I",                 reinterpret_cast<void*>(sess_new) },
    { "nativeSessCfg",     "(J)I",                  reinterpret_cast<void*>(sess_cfg) },
    { "nativeStreamNew",   "(JJIII)I",              reinterpret_cast<void*>(stream_new) },
    { "nativeSessCommit",  "(J)I",                  reinterpret_cast<void*>(sess_commit) },
    { "nativeSessStart",   "(J)I",                  reinterpret_cast<void*>(sess_start) },
    { "nativeSessStop",    "(J)I",                  reinterpret_cast<void*>(sess_stop) },
    { "nativeStreamStart", "(JI)I",                 reinterpret_cast<void*>(stream_start) },
    { "nativeStreamStop",  "(JI)I",                 reinterpret_cast<void*>(stream_stop) },
    { "nativeStreamFree",  "(JI)I",                 reinterpret_cast<void*>(stream_free) },
};

}  // namespace

int RegisterCameraDeviceNatives(JNIEnv* env)
{
    if (env->GetJavaVM(&g_vm) != JNI_OK) {
        LOGE("GetJavaVM failed");
        return -1;
    }
    jclass cls = env->FindClass("adapter/camera/CameraDeviceUserAdapter");
    if (cls == nullptr) {
        LOGE("FindClass(adapter/camera/CameraDeviceUserAdapter) failed");
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
        }
        return -1;
    }
    int n = static_cast<int>(sizeof(kDeviceMethods) / sizeof(kDeviceMethods[0]));
    if (env->RegisterNatives(cls, kDeviceMethods, n) != JNI_OK) {
        LOGE("RegisterNatives(CameraDeviceUserAdapter) failed");
        env->DeleteLocalRef(cls);
        return -1;
    }
    g_deviceUserCls = reinterpret_cast<jclass>(env->NewGlobalRef(cls));
    env->DeleteLocalRef(cls);

    // Bind the reverse entry points once.  A missing one is logged here rather
    // than on the first frame, when the binder thread has no good way to say so.
    g_onDeviceError  = env->GetStaticMethodID(g_deviceUserCls, "onDeviceError", "(JII)V");
    g_onDeviceResult = env->GetStaticMethodID(g_deviceUserCls, "onDeviceResult", "(JJ)V");
    g_onFrameStarted = env->GetStaticMethodID(g_deviceUserCls, "onFrameStarted", "(JII)V");
    g_onFrameEnded   = env->GetStaticMethodID(g_deviceUserCls, "onFrameEnded", "(JII)V");
    g_onFrameError   = env->GetStaticMethodID(g_deviceUserCls, "onFrameError", "(JII)V");
    g_onSessionError = env->GetStaticMethodID(g_deviceUserCls, "onSessionError", "(JII)V");
    if (env->ExceptionCheck()) {
        env->ExceptionDescribe();
        env->ExceptionClear();
    }
    if (g_onDeviceError == nullptr || g_onDeviceResult == nullptr ||
        g_onFrameStarted == nullptr || g_onFrameEnded == nullptr ||
        g_onFrameError == nullptr || g_onSessionError == nullptr) {
        LOGE("reverse callback method(s) missing on CameraDeviceUserAdapter");
        return -1;
    }
    LOGI("registered %{public}d camera device natives", n);
    return 0;
}

}  // namespace oh_adapter
