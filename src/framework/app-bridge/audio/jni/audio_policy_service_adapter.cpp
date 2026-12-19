#include "audio_policy_service_adapter.h"

// Log macros come from oh_adapter_log.h alone: a direct hilog/log.h include here
// would expand OH log_c.h before its Bionic <syslog.h> guard (LOG_DEBUG /
// LOG_INFO clash), and this file uses no HiLog C++ API (2026-11-05).
#undef LOG_TAG
#define LOG_TAG "OH_AudioPolicy"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ALOGI(...) LOGI(__VA_ARGS__)
#define ALOGE(...) LOGE(__VA_ARGS__)
#include <atomic>
#include "audio_output_registry.h"
#include "oh_audio_port.h"
// Honest-degradation logging: these methods have no OH backend yet and return
// EX_UNSUPPORTED_OPERATION.  Callers (libaudioclient / OpenSL ES) retry them in
// tight loops -- getOutput alone emitted 12k+ E lines during one video open
// (2026-09-16).  Log each call site once instead of flooding hilog; behaviour
// (the returned Status) is unchanged.
#define ALOGE_UNSUPPORTED_ONCE(name) do {     static std::atomic<bool> _honestLogged{false};     if (!_honestLogged.exchange(true))         ALOGE(name ": unsupported in audio adapter (honest 规范报错, logged once)"); } while (0)

namespace adapter {
namespace audio {

using ::android::binder::Status;

AudioPolicyServiceAdapter::AudioPolicyServiceAdapter() {
    ALOGI("AudioPolicyServiceAdapter constructed (A1)");
}

// ============================ A1 real subset ============================
Status AudioPolicyServiceAdapter::registerClient(
        const ::android::sp<::android::media::IAudioPolicyServiceClient>& client) {
    std::lock_guard<std::mutex> l(mLock_);
    mClient_ = client;
    ALOGI("registerClient: held (A1; device-change events wired in A1.5)");
    return Status::ok();
}

Status AudioPolicyServiceAdapter::setAudioPortCallbacksEnabled(bool enabled) {
    mPortCbEnabled_ = enabled;
    return Status::ok();
}

Status AudioPolicyServiceAdapter::setAudioVolumeGroupCallbacksEnabled(bool enabled) {
    mVolGroupCbEnabled_ = enabled;
    return Status::ok();
}

// RC-07: Populate AudioPortFw entries from live OH AudioSystemManager::GetDevices (SA 3009).
Status AudioPolicyServiceAdapter::listAudioPorts(
        ::android::media::AudioPortRole /*role*/, ::android::media::AudioPortType /*type*/,
        ::std::vector<::android::media::AudioPortFw>* ports, int32_t* _aidl_return) {
    // AOSP 17 dropped the in/out count: the vector size is the count.
    if (ports) {
        ports->clear();
        auto ohDevs = adapter::audio::oh_audio_sys::GetDevices(3 /* ALL_DEVICES_FLAG */);
        int32_t nextId = 1;
        for (const auto& d : ohDevs) {
            if (d.deviceType <= 0) continue;
            ::android::media::AudioPortFw p{};
            p.hal.id = (d.deviceId > 0) ? d.deviceId : nextId;
            nextId++;
            p.hal.name = d.name.empty() ? (d.deviceRole == 1 ? "Microphone" : "Speaker") : d.name;
            p.sys.role = (d.deviceRole == 1)
                ? ::android::media::AudioPortRole::SOURCE
                : ::android::media::AudioPortRole::SINK;
            p.sys.type = ::android::media::AudioPortType::DEVICE;
            ::android::media::audio::common::AudioPortDeviceExt devExt{};
            using DevType = ::android::media::audio::common::AudioDeviceType;
            if (d.deviceRole == 1) {
                devExt.device.type.type = (d.deviceType == 3)
                    ? DevType::IN_HEADSET : DevType::IN_MICROPHONE;
            } else {
                switch (d.deviceType) {
                    case 1:  devExt.device.type.type = DevType::OUT_SPEAKER_EARPIECE; break;
                    case 3:  devExt.device.type.type = DevType::OUT_HEADSET; break;
                    case 4:  devExt.device.type.type = DevType::OUT_HEADPHONE; break;
                    case 8:  devExt.device.type.type = DevType::OUT_DEVICE; break;
                    default: devExt.device.type.type = DevType::OUT_SPEAKER; break;
                }
            }
            p.hal.ext.set<::android::media::audio::common::AudioPortExt::device>(devExt);
            ports->push_back(std::move(p));
        }
        ALOGI("listAudioPorts: %zu OH audio device ports", ports->size());
    }
    if (_aidl_return) *_aidl_return = 1;  // stable generation
    return Status::ok();
}

Status AudioPolicyServiceAdapter::listAudioPatches(
        ::std::vector<::android::media::AudioPatchFw>* patches, int32_t* _aidl_return) {
    if (patches) patches->clear();
    if (_aidl_return) *_aidl_return = 1;
    return Status::ok();  // no audio patches in this environment (honest)
}

Status AudioPolicyServiceAdapter::getDevicesForAttributes(
        const ::android::media::audio::common::AudioAttributes& /*attr*/, int32_t /*uid*/, bool /*forVolume*/,
        ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) {
    if (_aidl_return) _aidl_return->clear();  // A1.5 fills from OH
    return Status::ok();
}

Status AudioPolicyServiceAdapter::getDeviceConnectionState(
        const ::android::media::audio::common::AudioDevice& /*device*/,
        ::android::media::AudioPolicyDeviceState* _aidl_return) {
    if (_aidl_return) *_aidl_return = ::android::media::AudioPolicyDeviceState::UNAVAILABLE;
    return Status::ok();
}

// ==================== honest 规范报错 (generated) ====================
::android::binder::Status AudioPolicyServiceAdapter::onNewAudioModulesAvailable() {
    ALOGE_UNSUPPORTED_ONCE("onNewAudioModulesAvailable");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setDeviceConnectionState(::android::media::AudioPolicyDeviceState state, const ::android::media::audio::common::AudioPort& port, const ::android::media::audio::common::AudioFormatDescription& encodedFormat, bool deviceSwitch) {
    ALOGE_UNSUPPORTED_ONCE("setDeviceConnectionState");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::handleDeviceConfigChange(const ::android::media::audio::common::AudioDevice& device, const ::std::string& deviceName, const ::android::media::audio::common::AudioFormatDescription& encodedFormat) {
    ALOGE_UNSUPPORTED_ONCE("handleDeviceConfigChange");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setPhoneState(::android::media::audio::common::AudioMode state, int32_t uid) {
    ALOGE_UNSUPPORTED_ONCE("setPhoneState");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig config) {
    ALOGE_UNSUPPORTED_ONCE("setForceUse");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getForceUse(::android::media::AudioPolicyForceUse usage, ::android::media::AudioPolicyForcedConfig* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getForceUse");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getOutput(::android::media::audio::common::AudioStreamType stream, int32_t* _aidl_return) {
    // A2 (design 5.1): one primary output for every stream type — OH routes per
    // stream by usage on its side, so Android's "output = hardware path" is a
    // single handle here.  Called by AudioSystem::getOutputSamplingRate /
    // getOutputFrameCount / getOutputLatency (AudioTrack::getMinFrameCount).
    (void)stream;
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kPrimaryOutput;
    return Status::ok();
}
::android::binder::Status AudioPolicyServiceAdapter::getOutputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfig& config, int32_t flags, const ::std::vector<int32_t>& selectedDeviceIds, ::android::media::GetOutputForAttrResponse* _aidl_return) {
    // A2 (design 5.1): output = primary, a fresh portId registered with the
    // attributes; the OhAudioTrack created for this port carries the real OH
    // usage.  Caller is our own AudioFlingerAdapter::createTrack (AOSP 14
    // AudioTrack::createTrack_l does not call it).
    (void)flags; (void)selectedDeviceIds;
    if (_aidl_return == nullptr) return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    const int32_t uid = attributionSource.uid;
    const int32_t portId = AudioOutputRegistry::Get().allocatePort(
        session, static_cast<int32_t>(attr.usage), static_cast<int32_t>(attr.contentType), uid);
    _aidl_return->output = AudioOutputRegistry::kPrimaryOutput;
    _aidl_return->stream = ::android::media::audio::common::AudioStreamType::MUSIC;
    _aidl_return->selectedDeviceIds.clear();   // no routed device (AUDIO_PORT_HANDLE_NONE) until A1.5 device ports (honest)
    _aidl_return->portId = portId;
    _aidl_return->secondaryOutputs.clear();
    _aidl_return->isSpatialized = false;
    _aidl_return->isBitPerfect = false;
    _aidl_return->configBase = config.base;
    _aidl_return->attr = attr;
    ALOGI("getOutputForAttr: usage=%{public}d content=%{public}d session=%{public}d uid=%{public}d -> output=%{public}d port=%{public}d",
          static_cast<int>(attr.usage), static_cast<int>(attr.contentType), session, uid,
          AudioOutputRegistry::kPrimaryOutput, portId);
    return Status::ok();
}
::android::binder::Status AudioPolicyServiceAdapter::startOutput(int32_t portId, ::android::media::StartOutputResponse* _aidl_return) {
    // A2: registry state only — the OH stream starts in OhAudioTrack::start.
    if (!AudioOutputRegistry::Get().setActive(portId, true)) {
        ALOGE("startOutput: unknown port %{public}d", portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unknown portId");
    }
    // AOSP 17 StartOutputResponse: port volume / mute.  The adapter applies no
    // port-level gain (volume is applied by the OH renderer itself), so the
    // port is at unity and unmuted (honest state).
    if (_aidl_return) {
        _aidl_return->volume = 1.0f;
        _aidl_return->muted = false;
    }
    return Status::ok();
}
::android::binder::Status AudioPolicyServiceAdapter::stopOutput(int32_t portId) {
    if (!AudioOutputRegistry::Get().setActive(portId, false)) {
        ALOGE("stopOutput: unknown port %{public}d", portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unknown portId");
    }
    return Status::ok();
}
::android::binder::Status AudioPolicyServiceAdapter::releaseOutput(int32_t portId) {
    if (!AudioOutputRegistry::Get().release(portId)) {
        ALOGE("releaseOutput: unknown port %{public}d", portId);
    }
    return Status::ok();
}
::android::binder::Status AudioPolicyServiceAdapter::getInputForAttr(const ::android::media::audio::common::AudioAttributes& attr, int32_t /*input*/, int32_t /*riid*/, int32_t session, const ::android::content::AttributionSourceState& attributionSource, const ::android::media::audio::common::AudioConfigBase& config, int32_t /*flags*/, int32_t /*selectedDeviceId*/, ::android::media::GetInputForAttrResponse* _aidl_return) {
    if (_aidl_return == nullptr) {
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    }
    const int32_t uid = attributionSource.uid;
    const int32_t portId = AudioOutputRegistry::Get().allocatePort(
        session, static_cast<int32_t>(attr.source), static_cast<int32_t>(attr.contentType), uid);
    _aidl_return->input = AudioOutputRegistry::kPrimaryInput;
    _aidl_return->selectedDeviceId = 0;
    _aidl_return->portId = portId;
    _aidl_return->virtualDeviceId = 0;
    _aidl_return->config = config;
    _aidl_return->source = attr.source;
    ALOGI("getInputForAttr: source=%{public}d rate=%{public}d session=%{public}d uid=%{public}d -> input=%{public}d port=%{public}d",
          static_cast<int>(attr.source), config.sampleRate, session, uid,
          AudioOutputRegistry::kPrimaryInput, portId);
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::startInput(int32_t portId) {
    if (!AudioOutputRegistry::Get().setActive(portId, true)) {
        ALOGE("startInput: unknown port %{public}d", portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unknown portId");
    }
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::stopInput(int32_t portId) {
    if (!AudioOutputRegistry::Get().setActive(portId, false)) {
        ALOGE("stopInput: unknown port %{public}d", portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unknown portId");
    }
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::releaseInput(int32_t portId) {
    if (!AudioOutputRegistry::Get().release(portId)) {
        ALOGE("releaseInput: unknown port %{public}d", portId);
    }
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::initStreamVolume(::android::media::audio::common::AudioStreamType stream, int32_t indexMin, int32_t indexMax) {
    ALOGE_UNSUPPORTED_ONCE("initStreamVolume");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) {
    ALOGE_UNSUPPORTED_ONCE("setStreamVolumeIndex");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getStreamVolumeIndex(::android::media::audio::common::AudioStreamType stream, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getStreamVolumeIndex");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) {
    ALOGE_UNSUPPORTED_ONCE("setVolumeIndexForAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getVolumeIndexForAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getMaxVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMaxVolumeIndexForAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getMinVolumeIndexForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMinVolumeIndexForAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getStrategyForStream(::android::media::audio::common::AudioStreamType stream, int32_t uid, int32_t* _aidl_return) {
    // AOSP's engine numbers strategies by product-strategy id; the value only
    // has to be stable per stream type for callers (AudioSystem::getStrategyForStream
    // callers use it as an opaque key).  Report the stream type itself; the
    // AOSP 17 uid argument (per-user zone selection) does not change it here.
    (void)uid;
    if (_aidl_return) *_aidl_return = static_cast<int32_t>(stream);
    return Status::ok();
}
::android::binder::Status AudioPolicyServiceAdapter::getOutputForEffect(const ::android::media::EffectDescriptor& desc, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getOutputForEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::registerEffect(const ::android::media::EffectDescriptor& desc, int32_t io, int32_t strategy, int32_t session, int32_t id) {
    ALOGE_UNSUPPORTED_ONCE("registerEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::unregisterEffect(int32_t id) {
    ALOGE_UNSUPPORTED_ONCE("unregisterEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setEffectEnabled(int32_t id, bool enabled) {
    ALOGE_UNSUPPORTED_ONCE("setEffectEnabled");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::moveEffectsToIo(const ::std::vector<int32_t>& ids, int32_t io) {
    ALOGE_UNSUPPORTED_ONCE("moveEffectsToIo");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isStreamActive(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isStreamActive");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isStreamActiveRemotely(::android::media::audio::common::AudioStreamType stream, int32_t inPastMs, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isStreamActiveRemotely");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isSourceActive(::android::media::audio::common::AudioSource source, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isSourceActive");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::queryDefaultPreProcessing(int32_t audioSession, ::android::media::audio::common::Int* count, ::std::vector<::android::media::EffectDescriptor>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("queryDefaultPreProcessing");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::addSourceDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioSource source, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("addSourceDefaultEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::addStreamDefaultEffect(const ::android::media::audio::common::AudioUuid& type, const ::std::string& opPackageName, const ::android::media::audio::common::AudioUuid& uuid, int32_t priority, ::android::media::audio::common::AudioUsage usage, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("addStreamDefaultEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::removeSourceDefaultEffect(int32_t id) {
    ALOGE_UNSUPPORTED_ONCE("removeSourceDefaultEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::removeStreamDefaultEffect(int32_t id) {
    ALOGE_UNSUPPORTED_ONCE("removeStreamDefaultEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setSupportedSystemUsages(const ::std::vector<::android::media::audio::common::AudioUsage>& systemUsages) {
    ALOGE_UNSUPPORTED_ONCE("setSupportedSystemUsages");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setAllowedCapturePolicy(int32_t uid, int32_t capturePolicy) {
    ALOGE_UNSUPPORTED_ONCE("setAllowedCapturePolicy");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getOffloadSupport(const ::android::media::audio::common::AudioOffloadInfo& info, ::android::media::AudioOffloadMode* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getOffloadSupport");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isDirectOutputSupported(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isDirectOutputSupported");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::listDeclaredDevicePorts(::android::media::AudioPortRole role, ::std::vector<::android::media::AudioPortFw>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("listDeclaredDevicePorts");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getAudioPort(int32_t portId, ::android::media::AudioPortFw* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getAudioPort");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t handle, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("createAudioPatch");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::releaseAudioPatch(int32_t handle) {
    ALOGE_UNSUPPORTED_ONCE("releaseAudioPatch");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) {
    ALOGE_UNSUPPORTED_ONCE("setAudioPortConfig");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::acquireSoundTriggerSession(::android::media::SoundTriggerSession* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("acquireSoundTriggerSession");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::releaseSoundTriggerSession(int32_t session) {
    ALOGE_UNSUPPORTED_ONCE("releaseSoundTriggerSession");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getPhoneState(::android::media::audio::common::AudioMode* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getPhoneState");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::registerPolicyMixes(const ::std::vector<::android::media::AudioMix>& mixes, bool registration) {
    ALOGE_UNSUPPORTED_ONCE("registerPolicyMixes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setUidDeviceAffinities(int32_t uid, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("setUidDeviceAffinities");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::removeUidDeviceAffinities(int32_t uid) {
    ALOGE_UNSUPPORTED_ONCE("removeUidDeviceAffinities");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setUserIdDeviceAffinities(int32_t userId, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("setUserIdDeviceAffinities");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::removeUserIdDeviceAffinities(int32_t userId) {
    ALOGE_UNSUPPORTED_ONCE("removeUserIdDeviceAffinities");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::startAudioSource(const ::android::media::AudioPortConfigFw& source, const ::android::media::audio::common::AudioAttributes& attributes, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("startAudioSource");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::stopAudioSource(int32_t portId) {
    ALOGE_UNSUPPORTED_ONCE("stopAudioSource");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setMasterMono(bool mono) {
    ALOGE_UNSUPPORTED_ONCE("setMasterMono");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getMasterMono(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMasterMono");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getStreamVolumeDB(::android::media::audio::common::AudioStreamType stream, int32_t index, const ::android::media::audio::common::AudioDeviceDescription& device, float* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getStreamVolumeDB");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats, ::std::vector<bool>* formatsEnabled) {
    ALOGE_UNSUPPORTED_ONCE("getSurroundFormats");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getReportedSurroundFormats(::android::media::audio::common::Int* count, ::std::vector<::android::media::audio::common::AudioFormatDescription>* formats) {
    ALOGE_UNSUPPORTED_ONCE("getReportedSurroundFormats");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getHwOffloadFormatsSupportedForBluetoothMedia(const ::android::media::audio::common::AudioDeviceDescription& device, ::std::vector<::android::media::audio::common::AudioFormatDescription>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getHwOffloadFormatsSupportedForBluetoothMedia");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setSurroundFormatEnabled(const ::android::media::audio::common::AudioFormatDescription& audioFormat, bool enabled) {
    ALOGE_UNSUPPORTED_ONCE("setSurroundFormatEnabled");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setAssistantServicesUids(const ::std::vector<int32_t>& uids) {
    ALOGE_UNSUPPORTED_ONCE("setAssistantServicesUids");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setActiveAssistantServicesUids(const ::std::vector<int32_t>& activeUids) {
    ALOGE_UNSUPPORTED_ONCE("setActiveAssistantServicesUids");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setA11yServicesUids(const ::std::vector<int32_t>& uids) {
    ALOGE_UNSUPPORTED_ONCE("setA11yServicesUids");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setCurrentImeUid(int32_t uid) {
    ALOGE_UNSUPPORTED_ONCE("setCurrentImeUid");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isHapticPlaybackSupported(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isHapticPlaybackSupported");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isUltrasoundSupported(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isUltrasoundSupported");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isHotwordStreamSupported(bool lookbackAudio, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isHotwordStreamSupported");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::listAudioProductStrategies(::std::vector<::android::media::AudioProductStrategy>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("listAudioProductStrategies");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getProductStrategyFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getProductStrategyFromAudioAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::listAudioVolumeGroups(::std::vector<::android::media::AudioVolumeGroup>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("listAudioVolumeGroups");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getVolumeGroupFromAudioAttributes(const ::android::media::audio::common::AudioAttributes& aa, bool fallbackOnDefault, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getVolumeGroupFromAudioAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setRttEnabled(bool enabled) {
    ALOGE_UNSUPPORTED_ONCE("setRttEnabled");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::isCallScreenModeSupported(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isCallScreenModeSupported");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("setDevicesRoleForStrategy");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::removeDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("removeDevicesRoleForStrategy");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::clearDevicesRoleForStrategy(int32_t strategy, ::android::media::DeviceRole role) {
    ALOGE_UNSUPPORTED_ONCE("clearDevicesRoleForStrategy");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getDevicesForRoleAndStrategy(int32_t strategy, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getDevicesForRoleAndStrategy");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("setDevicesRoleForCapturePreset");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::addDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("addDevicesRoleForCapturePreset");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::removeDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, const ::std::vector<::android::media::audio::common::AudioDevice>& devices) {
    ALOGE_UNSUPPORTED_ONCE("removeDevicesRoleForCapturePreset");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::clearDevicesRoleForCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role) {
    ALOGE_UNSUPPORTED_ONCE("clearDevicesRoleForCapturePreset");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getDevicesForRoleAndCapturePreset(::android::media::audio::common::AudioSource audioSource, ::android::media::DeviceRole role, ::std::vector<::android::media::audio::common::AudioDevice>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getDevicesForRoleAndCapturePreset");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::registerSoundTriggerCaptureStateListener(const ::android::sp<::android::media::ICaptureStateListener>& listener, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("registerSoundTriggerCaptureStateListener");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getSpatializer(const ::android::sp<::android::media::INativeSpatializerCallback>& callback, ::android::media::GetSpatializerResponse* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getSpatializer");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::canBeSpatialized(const ::std::optional<::android::media::audio::common::AudioAttributes>& attr, const ::std::optional<::android::media::audio::common::AudioConfig>& config, const ::std::vector<::android::media::audio::common::AudioDevice>& devices, bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("canBeSpatialized");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getDirectPlaybackSupport(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, const ::android::media::audio::common::AudioConfig& config, ::android::media::AudioDirectMode* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getDirectPlaybackSupport");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getDirectProfilesForAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t uid, ::std::vector<::android::media::audio::common::AudioProfile>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getDirectProfilesForAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getSupportedMixerAttributes(int32_t portId, ::std::vector<::android::media::AudioMixerAttributesInternal>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getSupportedMixerAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, const ::android::media::AudioMixerAttributesInternal& mixerAttr) {
    ALOGE_UNSUPPORTED_ONCE("setPreferredMixerAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid, ::std::optional<::android::media::AudioMixerAttributesInternal>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getPreferredMixerAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::clearPreferredMixerAttributes(const ::android::media::audio::common::AudioAttributes& attr, int32_t portId, int32_t uid) {
    ALOGE_UNSUPPORTED_ONCE("clearPreferredMixerAttributes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

// ==================== AOSP 17 additions ====================
namespace {

namespace AC = ::android::media::audio::common;

// Stream <-> attributes table of the AOSP default policy engine
// (frameworks/av/services/audiopolicy/engine/common/src/EngineDefaultConfig.h,
// gOrderedStrategies + gOrderedSystemStrategies, AOSP 17).  Rows are listed in
// ProductStrategyMap iteration order (std::map keyed by AudioProductStrategyType
// id: MEDIA 0, PHONE 1, SONIFICATION 2, SONIFICATION_RESPECTFUL 3, DTMF 4,
// ENFORCED_AUDIBLE 5, TRANSMITTED_THROUGH_SPEAKER 6, ACCESSIBILITY 7,
// SYS_RESERVED_REROUTING 8, CALL_ASSISTANT 9, SYS_RESERVED_PATCH 10,
// ASSISTANT 11), and within a strategy in table order.  This environment has no
// audio_policy_engine_configuration.xml, so the built-in default engine is the
// configuration AOSP itself would run with.
struct StreamAttrRow {
    AC::AudioStreamType stream;
    AC::AudioContentType contentType;
    AC::AudioUsage usage;
    int32_t flags;      // AudioFlag bitmask
    const char* tag;    // single tag, "" for none
};

constexpr int32_t kFlagEnforced = static_cast<int32_t>(AC::AudioFlag::AUDIBILITY_ENFORCED);
constexpr int32_t kFlagSco = static_cast<int32_t>(AC::AudioFlag::SCO);
constexpr int32_t kFlagBeacon = static_cast<int32_t>(AC::AudioFlag::BEACON);
// AUDIO_FLAGS_AFFECT_STRATEGY_SELECTION (system/audio.h)
constexpr int32_t kStrategyFlagsMask = kFlagEnforced | kFlagSco | kFlagBeacon;
// AUDIO_TAG_APM_RESERVED_INTERNAL (engine/config/include/EngineConfig.h)
constexpr const char kTagReservedInternal[] = "reserved_internal_strategy";

using S = AC::AudioStreamType;
using CT = AC::AudioContentType;
using U = AC::AudioUsage;

const StreamAttrRow kStreamAttrTable[] = {
    // STRATEGY_MEDIA
    {S::MUSIC, CT::UNKNOWN, U::MEDIA, 0, ""},
    {S::MUSIC, CT::UNKNOWN, U::GAME, 0, ""},
    {S::MUSIC, CT::UNKNOWN, U::ASSISTANCE_NAVIGATION_GUIDANCE, 0, ""},
    {S::MUSIC, CT::UNKNOWN, U::UNKNOWN, 0, ""},
    {S::SYSTEM, CT::UNKNOWN, U::ASSISTANCE_SONIFICATION, 0, ""},
    // STRATEGY_PHONE
    {S::VOICE_CALL, CT::UNKNOWN, U::VOICE_COMMUNICATION, 0, ""},
    {S::BLUETOOTH_SCO, CT::UNKNOWN, U::UNKNOWN, kFlagSco, ""},
    // STRATEGY_SONIFICATION
    {S::RING, CT::UNKNOWN, U::NOTIFICATION_TELEPHONY_RINGTONE, 0, ""},
    {S::ALARM, CT::UNKNOWN, U::ALARM, 0, ""},
    // STRATEGY_SONIFICATION_RESPECTFUL
    {S::NOTIFICATION, CT::UNKNOWN, U::NOTIFICATION, 0, ""},
    {S::NOTIFICATION, CT::UNKNOWN, U::NOTIFICATION_EVENT, 0, ""},
    // STRATEGY_DTMF
    {S::DTMF, CT::UNKNOWN, U::VOICE_COMMUNICATION_SIGNALLING, 0, ""},
    // STRATEGY_ENFORCED_AUDIBLE
    {S::ENFORCED_AUDIBLE, CT::UNKNOWN, U::UNKNOWN, kFlagEnforced, ""},
    // STRATEGY_TRANSMITTED_THROUGH_SPEAKER
    {S::TTS, CT::UNKNOWN, U::UNKNOWN, kFlagBeacon, ""},
    {S::TTS, CT::ULTRASOUND, U::UNKNOWN, 0, ""},
    {S::TTS, CT::UNKNOWN, U::SPEAKER_CLEANUP, 0, ""},
    {S::TTS, CT::UNKNOWN, U::NOTIFICATION_VIBRATION, 0, ""},
    {S::TTS, CT::UNKNOWN, U::RINGTONE_VIBRATION, 0, ""},
    // STRATEGY_ACCESSIBILITY
    {S::ACCESSIBILITY, CT::UNKNOWN, U::ASSISTANCE_ACCESSIBILITY, 0, ""},
    // STRATEGY_REROUTING (system)
    {S::SYS_RESERVED_REROUTING, CT::UNKNOWN, U::VIRTUAL_SOURCE, 0, kTagReservedInternal},
    // STRATEGY_CALL_ASSISTANT
    {S::CALL_ASSISTANT, CT::UNKNOWN, U::CALL_ASSISTANT, 0, ""},
    // STRATEGY_PATCH (system)
    {S::SYS_RESERVED_PATCH, CT::UNKNOWN, U::UNKNOWN, 0, kTagReservedInternal},
    // STRATEGY_ASSISTANT
    {S::ASSISTANT, CT::UNKNOWN, U::ASSISTANT, 0, ""},
};

// AudioProductStrategy match scores (libaudioclient AudioProductStrategy.h).
constexpr int kNoMatch = -1;
constexpr int kMatchOnContentType = 1 << 0;
constexpr int kMatchOnUsage = 1 << 1;
constexpr int kMatchOnFlags = 1 << 2;
constexpr int kMatchOnTags = 1 << 3;
constexpr int kMatchAttributesEquals = kMatchOnTags | kMatchOnFlags | kMatchOnUsage | kMatchOnContentType;

// Legacy audio_attributes_t carries the tags as one ';'-joined string
// (aidl2legacy_AudioTags_string); compare in that form.
std::string JoinTags(const std::vector<std::string>& tags) {
    std::string out;
    for (size_t i = 0; i < tags.size(); ++i) {
        if (i != 0) out += ';';
        out += tags[i];
    }
    return out;
}

// Port of AudioProductStrategy::attributesMatchesScore(ref, client) (AOSP 17
// libaudioclient AudioProductStrategy.cpp).  Attribute equality there ignores
// the source field (AudioCommonTypes.h operator==).
int AttributesMatchesScore(const StreamAttrRow& ref, const AC::AudioAttributes& client) {
    const int32_t refFlags = ref.flags & kStrategyFlagsMask;
    const int32_t clientFlags = client.flags & kStrategyFlagsMask;
    const std::string clientTags = JoinTags(client.tags);
    if (ref.usage == client.usage && ref.contentType == client.contentType &&
            refFlags == clientFlags && clientTags == ref.tag) {
        return kMatchAttributesEquals;
    }
    if (ref.usage == U::UNKNOWN && ref.contentType == CT::UNKNOWN && refFlags == 0 &&
            ref.tag[0] == '\0') {
        return 0;   // default-strategy row: fallback score
    }
    int score = 0;
    if (ref.usage != U::UNKNOWN) {
        if (client.usage != ref.usage) return kNoMatch;
        score |= kMatchOnUsage;
    }
    if (ref.contentType != CT::UNKNOWN) {
        if (client.contentType != ref.contentType) return kNoMatch;
        score |= kMatchOnContentType;
    }
    if (ref.tag[0] != '\0') {
        if (clientTags != ref.tag) return kNoMatch;
        score |= kMatchOnTags;
    }
    if (refFlags != 0) {
        if (clientFlags == 0 || (clientFlags & refFlags) != refFlags) return kNoMatch;
        score |= kMatchOnFlags;
    }
    return score;
}

}  // namespace

::android::binder::Status AudioPolicyServiceAdapter::getAttributesForStreamType(::android::media::audio::common::AudioStreamType stream, ::android::media::audio::common::AudioAttributes* _aidl_return) {
    // ProductStrategyMap::getAttributesForStreamType: first row of the strategy
    // that supports the stream; unknown stream -> default-constructed attributes.
    // Caller on the playback path: AudioTrack::createTrack_l for stream-type
    // constructed tracks (AOSP 17), whose usage then reaches OhUsageFor.
    if (_aidl_return == nullptr) return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    *_aidl_return = AC::AudioAttributes{};
    for (const auto& row : kStreamAttrTable) {
        if (row.stream != stream) continue;
        _aidl_return->contentType = row.contentType;
        _aidl_return->usage = row.usage;
        _aidl_return->source = AC::AudioSource::SYS_RESERVED_INVALID;   // AUDIO_SOURCE_INVALID in the table
        _aidl_return->flags = row.flags;
        if (row.tag[0] != '\0') _aidl_return->tags.push_back(row.tag);
        break;
    }
    ALOGI("getAttributesForStreamType: stream=%{public}d -> usage=%{public}d content=%{public}d flags=%{public}#x",
          static_cast<int>(stream), static_cast<int>(_aidl_return->usage),
          static_cast<int>(_aidl_return->contentType), _aidl_return->flags);
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::getStreamTypeForAttributes(const ::android::media::audio::common::AudioAttributes& attributes, ::android::media::audio::common::AudioStreamType* _aidl_return) {
    // ProductStrategyMap::getStreamTypeForAttributes: best-scoring row with
    // fallbackOnDefault=true (first exact match wins, otherwise the first row
    // with the highest score); no row at all -> AUDIO_STREAM_MUSIC.
    if (_aidl_return == nullptr) return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    int bestScore = kNoMatch;
    const StreamAttrRow* best = nullptr;
    for (const auto& row : kStreamAttrTable) {
        const int score = AttributesMatchesScore(row, attributes);
        if (score == kMatchAttributesEquals) { best = &row; break; }
        if (score > bestScore) { bestScore = score; best = &row; }
    }
    *_aidl_return = (best != nullptr) ? best->stream : AC::AudioStreamType::MUSIC;
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) {
    // Honest state: this environment has no MMAP-capable audio HAL, so the
    // policy list is empty (what AudioPolicyService reports when the HAL
    // declares none).  libaaudio AudioGlobal / AudioStreamBuilder then take the
    // legacy (AudioTrack) path.
    (void)policyType;
    if (_aidl_return) _aidl_return->clear();
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::getMmapPolicyForDevice(::android::media::audio::common::AudioMMapPolicyType policyType, ::android::media::audio::common::AudioMMapPolicyInfo* policyInfo) {
    // Honest state: no MMAP path for any device (see getMmapPolicyInfos).
    (void)policyType;
    if (policyInfo) policyInfo->mmapPolicy = AC::AudioMMapPolicy::NEVER;
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::useMmapForPcmOffload(bool* _aidl_return) {
    // Honest state: no MMAP path, so PCM offload never uses it
    // (android_media_AudioTrack.cpp then uses classical offload).
    if (_aidl_return) *_aidl_return = false;
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::getFlushFromFrameSupport(const ::android::media::audio::common::AudioConfigBase& config, const ::android::media::audio::common::AudioAttributes& attributes, int32_t uid, int32_t flags, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) {
    // Honest state: the OH AudioRenderer behind every track has no
    // flush-from-frame operation (callers: android_media_AudioTrack.cpp,
    // libaaudio AudioStream).
    (void)config; (void)attributes; (void)uid; (void)flags;
    if (_aidl_return) *_aidl_return = AC::FlushFromFrameSupport::UNSUPPORTED;
    return Status::ok();
}

::android::binder::Status AudioPolicyServiceAdapter::forceReleaseDirectOutput(int32_t output) {
    ALOGE_UNSUPPORTED_ONCE("forceReleaseDirectOutput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setDeviceAbsoluteVolumeEnabled(const ::android::media::audio::common::AudioDevice& device, bool enabled, ::android::media::audio::common::AudioStreamType streamToDriveAbs) {
    ALOGE_UNSUPPORTED_ONCE("setDeviceAbsoluteVolumeEnabled");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getMaxVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMaxVolumeIndexForGroup");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getMinVolumeIndexForGroup(int32_t groupId, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMinVolumeIndexForGroup");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setMaxVolumeIndexForGroup(int32_t groupId, int32_t maxIndex) {
    ALOGE_UNSUPPORTED_ONCE("setMaxVolumeIndexForGroup");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setMinVolumeIndexForGroup(int32_t groupId, int32_t minIndex) {
    ALOGE_UNSUPPORTED_ONCE("setMinVolumeIndexForGroup");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setVolumeIndexForGroup(int32_t groupId, int32_t uid, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t index, bool muted) {
    ALOGE_UNSUPPORTED_ONCE("setVolumeIndexForGroup");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getVolumeIndexForGroup(int32_t groupId, const ::android::media::audio::common::AudioDeviceDescription& device, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getVolumeIndexForGroup");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getRegisteredPolicyMixes(::std::vector<::android::media::AudioMix>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getRegisteredPolicyMixes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::updatePolicyMixes(const ::std::vector<::android::media::AudioMixUpdate>& updates) {
    ALOGE_UNSUPPORTED_ONCE("updatePolicyMixes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setProductStrategiesZoneIdForUserId(int32_t userId, int32_t zoneId) {
    ALOGE_UNSUPPORTED_ONCE("setProductStrategiesZoneIdForUserId");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::resetProductStrategiesZoneIdForUserId(int32_t userId) {
    ALOGE_UNSUPPORTED_ONCE("resetProductStrategiesZoneIdForUserId");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::getPermissionController(::android::sp<::com::android::media::permission::INativePermissionController>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getPermissionController");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioPolicyServiceAdapter::setHardeningOverride(::android::media::IAudioPolicyService::HardeningOverride hardeningOverride) {
    ALOGE_UNSUPPORTED_ONCE("setHardeningOverride");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

}  // namespace audio
}  // namespace adapter
