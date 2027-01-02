#include "audio_flinger_adapter.h"

// Log macros come from oh_adapter_log.h alone: a direct hilog/log.h include here
// would expand OH log_c.h before its Bionic <syslog.h> guard (LOG_DEBUG /
// LOG_INFO clash), and this file uses no HiLog C++ API (2026-11-05).
#undef LOG_TAG
#define LOG_TAG "OH_AudioFlinger"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ALOGI(...) LOGI(__VA_ARGS__)
#define ALOGE(...) LOGE(__VA_ARGS__)
#include <atomic>
#include <algorithm>
#include <optional>
#include "audio_output_registry.h"
#if __has_include("oh_audio_record.h")
#include "oh_audio_record.h"
#define OH_AUDIO_HAS_RECORD 1
#else
#define OH_AUDIO_HAS_RECORD 0
#endif
#include "oh_audio_track.h"
#include <media/ShmemCompat.h>
#include <system/audio.h>
// Honest-degradation logging: these methods have no OH backend yet and return
// EX_UNSUPPORTED_OPERATION.  Callers (libaudioclient / OpenSL ES) retry them in
// tight loops -- getOutput alone emitted 12k+ E lines during one video open
// (2026-09-16).  Log each call site once instead of flooding hilog; behaviour
// (the returned Status) is unchanged.
#define ALOGE_UNSUPPORTED_ONCE(name) do {     static std::atomic<bool> _honestLogged{false};     if (!_honestLogged.exchange(true))         ALOGE(name ": unsupported in audio adapter (honest 规范报错, logged once)"); } while (0)

namespace adapter {
namespace audio {

using ::android::binder::Status;

AudioFlingerAdapter::AudioFlingerAdapter() {
    ALOGI("AudioFlingerAdapter constructed (A1)");
}

// ============================ A1 real subset ============================
Status AudioFlingerAdapter::registerClient(
        const ::android::sp<::android::media::IAudioFlingerClient>& client) {
    std::lock_guard<std::mutex> l(mLock_);
    mClient_ = client;
    ALOGI("registerClient: held (A1)");
    return Status::ok();
}

// Output params sized for OH's default 48k stereo path; support
// AudioTrack.getMinBufferSize (android_media_AudioTrack.cpp:1133) returning >0.
Status AudioFlingerAdapter::sampleRate(int32_t /*ioHandle*/, int32_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kAfSampleRate;
    return Status::ok();
}

Status AudioFlingerAdapter::frameCount(int32_t /*ioHandle*/, int64_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kAfFrameCount;  // OH server span, 20 ms @ 48k (design 7.4)
    return Status::ok();
}

Status AudioFlingerAdapter::latency(int32_t /*output*/, int32_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kAfLatencyMs;  // OH_AudioRenderer_GetLatency(ALL) on rk3568 (design 7.4)
    return Status::ok();
}

Status AudioFlingerAdapter::newAudioUniqueId(
        ::android::media::AudioUniqueIdUse /*use*/, int32_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = mNextUniqueId_.fetch_add(1);
    return Status::ok();
}

// ==================== honest 规范报错 (generated) ====================
namespace {

// AIDL AudioUsage -> OH StreamUsage / ContentType (audio_stream_info.h)
void OhUsageFor(const ::android::media::audio::common::AudioAttributes& attr, int32_t* ohUsage, int32_t* ohContent) {
    using U = ::android::media::audio::common::AudioUsage;
    using C = ::android::media::audio::common::AudioContentType;
    int32_t u = 1;   // STREAM_USAGE_MUSIC
    switch (attr.usage) {
        case U::MEDIA:                          u = (attr.contentType == C::MOVIE) ? 10 : 1; break;  // MOVIE / MUSIC
        case U::VOICE_COMMUNICATION:            u = 2;  break;   // VOICE_COMMUNICATION
        case U::VOICE_COMMUNICATION_SIGNALLING: u = 14; break;   // DTMF
        case U::ALARM:                          u = 4;  break;   // ALARM
        case U::NOTIFICATION:
        case U::NOTIFICATION_EVENT:             u = 7;  break;   // NOTIFICATION
        case U::NOTIFICATION_TELEPHONY_RINGTONE: u = 6; break;   // RINGTONE
        case U::ASSISTANCE_ACCESSIBILITY:       u = 8;  break;   // ACCESSIBILITY
        case U::ASSISTANCE_NAVIGATION_GUIDANCE: u = 13; break;   // NAVIGATION
        case U::ASSISTANCE_SONIFICATION:        u = 9;  break;   // SYSTEM
        case U::GAME:                           u = 11; break;   // GAME
        case U::ASSISTANT:                      u = 3;  break;   // VOICE_ASSISTANT
        default:                                u = 1;  break;
    }
    int32_t c = 2;   // CONTENT_TYPE_MUSIC
    switch (attr.contentType) {
        case C::SPEECH:       c = 1; break;
        case C::MUSIC:        c = 2; break;
        case C::MOVIE:        c = 3; break;
        case C::SONIFICATION: c = 4; break;
        default:              c = (u == 11) ? 7 : 2; break;   // GAME content for game usage
    }
    if (ohUsage) *ohUsage = u;
    if (ohContent) *ohContent = c;
}

// AIDL AudioFormatDescription -> audio_format_t (PCM only; OH renders PCM)
audio_format_t LegacyFormat(const ::android::media::audio::common::AudioFormatDescription& f) {
    using T = ::android::media::audio::common::AudioFormatType;
    using P = ::android::media::audio::common::PcmType;
    if (f.type != T::DEFAULT && f.type != T::PCM) return AUDIO_FORMAT_INVALID;
    switch (f.pcm) {
        case P::UINT_8_BIT:   return AUDIO_FORMAT_PCM_8_BIT;
        case P::INT_16_BIT:   return AUDIO_FORMAT_PCM_16_BIT;
        case P::INT_32_BIT:   return AUDIO_FORMAT_PCM_32_BIT;
        case P::FIXED_Q_8_24: return AUDIO_FORMAT_PCM_8_24_BIT;
        case P::FLOAT_32_BIT: return AUDIO_FORMAT_PCM_FLOAT;
        case P::INT_24_BIT:   return AUDIO_FORMAT_PCM_24_BIT_PACKED;
        default:              return AUDIO_FORMAT_PCM_16_BIT;   // DEFAULT == UINT_8_BIT numerically; AudioTrack sends INT_16_BIT explicitly
    }
}

uint32_t ChannelCount(const ::android::media::audio::common::AudioChannelLayout& l) {
    using L = ::android::media::audio::common::AudioChannelLayout;
    switch (l.getTag()) {
        case L::layoutMask: return static_cast<uint32_t>(__builtin_popcount(static_cast<uint32_t>(l.get<L::layoutMask>())));
        case L::indexMask:  return static_cast<uint32_t>(__builtin_popcount(static_cast<uint32_t>(l.get<L::indexMask>())));
        default:            return 2;
    }
}

uint32_t InputChannelCount(const ::android::media::audio::common::AudioChannelLayout& l) {
    using L = ::android::media::audio::common::AudioChannelLayout;
    switch (l.getTag()) {
        case L::layoutMask: return static_cast<uint32_t>(__builtin_popcount(static_cast<uint32_t>(l.get<L::layoutMask>())));
        case L::indexMask:  return static_cast<uint32_t>(__builtin_popcount(static_cast<uint32_t>(l.get<L::indexMask>())));
        default:            return 0;
    }
}

#if OH_AUDIO_HAS_RECORD
int32_t OhSourceFor(::android::media::audio::common::AudioSource src) {
    using S = ::android::media::audio::common::AudioSource;
    switch (src) {
        case S::VOICE_RECOGNITION:   return 1;   // SOURCE_TYPE_VOICE_RECOGNITION
        case S::VOICE_CALL:          return 4;   // SOURCE_TYPE_VOICE_CALL
        case S::VOICE_COMMUNICATION: return 7;   // SOURCE_TYPE_VOICE_COMMUNICATION
        case S::CAMCORDER:           return 13;  // SOURCE_TYPE_CAMCORDER
        case S::UNPROCESSED:         return 14;  // SOURCE_TYPE_UNPROCESSED
        default:                     return 0;   // SOURCE_TYPE_MIC
    }
}
#endif

}  // namespace

::android::binder::Status AudioFlingerAdapter::createTrack(const ::android::media::CreateTrackRequest& request, ::android::media::CreateTrackResponse* _aidl_return) {
    // A2 (design 5.2): AudioFlinger::createTrack in-process.  The policy step
    // (getOutputForAttr) allocates the port; the track owns the cblk ring and
    // an OH AudioRenderer.
    if (_aidl_return == nullptr) return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    uint32_t sampleRate = static_cast<uint32_t>(request.config.base.sampleRate);
    // AOSP AudioTrack.Builder allows AudioFormat.SAMPLE_RATE_UNSPECIFIED (0),
    // which AudioFlinger resolves to the output mixer's native sample rate.
    if (sampleRate == 0) {
        sampleRate = static_cast<uint32_t>(AudioOutputRegistry::kAfSampleRate);
    }
    const audio_format_t format = LegacyFormat(request.config.base.format);
    const uint32_t channels = ChannelCount(request.config.base.channelMask);
    if (format == AUDIO_FORMAT_INVALID || sampleRate < 4000 || sampleRate > 192000 || channels == 0) {
        ALOGE("createTrack: unsupported config rate=%{public}u fmt=%{public}#x ch=%{public}u", sampleRate, format, channels);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unsupported track config");
    }
    int32_t session = request.sessionId;
    if (session <= 0) session = AudioOutputRegistry::Get().newSessionId();
    const int32_t uid = request.clientInfo.attributionSource.uid;
    const int32_t portId = AudioOutputRegistry::Get().allocatePort(
        session, static_cast<int32_t>(request.attr.usage), static_cast<int32_t>(request.attr.contentType), uid);

    OhAudioTrack::Config cfg;
    cfg.sampleRate = sampleRate;
    cfg.format = format;
    cfg.channelCount = channels;
    OhUsageFor(request.attr, &cfg.ohUsage, &cfg.ohContentType);
    cfg.portId = portId;
    cfg.sessionId = session;
    cfg.tag = "port" + std::to_string(portId) + "/" + request.opPackageName;
    if (request.sharedBuffer.has_value()) {
        ::android::sp<::android::IMemory> mem;
        if (!::android::media::convertSharedFileRegionToIMemory(request.sharedBuffer.value(), &mem) || mem == nullptr) {
            AudioOutputRegistry::Get().release(portId);
            return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "bad shared buffer");
        }
        cfg.isStatic = true;
        cfg.sharedBuffer = mem;
        cfg.frameCount = 0;   // derived from the buffer size
    } else {
        // Normal OH IPC path strips AUDIO_OUTPUT_FLAG_FAST and drains in 20 ms
        // server spans (~105 ms sink latency). Give streaming tracks at least
        // four server spans (80 ms, ceiling-rounded for 44.1 kHz -> 3528 frames)
        // so AAudio/OpenSL low-latency game streams have headroom against
        // GC/render jitter and can expand mBufferSizeInFrames via Oboe tuning.
        const int64_t minFrames = (4 * AudioOutputRegistry::kAfFrameCount * static_cast<int64_t>(sampleRate)
                + AudioOutputRegistry::kAfSampleRate - 1) / AudioOutputRegistry::kAfSampleRate;
        int64_t frames = std::max<int64_t>(request.frameCount, minFrames);
        cfg.frameCount = static_cast<size_t>(frames);
    }
    ::android::sp<OhAudioTrack> track = OhAudioTrack::Create(cfg);
    if (track == nullptr) {
        AudioOutputRegistry::Get().release(portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_STATE, "track allocation failed");
    }
    AudioOutputRegistry::Get().setHasTrack(portId, true);

    _aidl_return->flags = request.flags & ~static_cast<int32_t>(AUDIO_OUTPUT_FLAG_FAST);   // no fast path on this output
    _aidl_return->frameCount = static_cast<int64_t>(track->frameCount());
    int64_t notif = request.notificationFrameCount;
    if (notif <= 0 || notif > _aidl_return->frameCount) notif = _aidl_return->frameCount / 2;
    _aidl_return->notificationFrameCount = notif;
    _aidl_return->selectedDeviceIds.clear();   // no routed device (AUDIO_PORT_HANDLE_NONE) until A1.5 device ports
    _aidl_return->sessionId = session;
    _aidl_return->sampleRate = static_cast<int32_t>(sampleRate);
    _aidl_return->streamType = ::android::media::audio::common::AudioStreamType::MUSIC;
    _aidl_return->afFrameCount = AudioOutputRegistry::kAfFrameCount;
    _aidl_return->afSampleRate = AudioOutputRegistry::kAfSampleRate;
    _aidl_return->afChannelMask = request.config.base.channelMask;
    _aidl_return->afFormat = request.config.base.format;
    _aidl_return->afLatencyMs = AudioOutputRegistry::kAfLatencyMs;
    _aidl_return->outputId = AudioOutputRegistry::kPrimaryOutput;
    _aidl_return->portId = portId;
    _aidl_return->audioTrack = track;
    ALOGI("createTrack: %{public}s rate=%{public}u fmt=%{public}#x ch=%{public}u frames=%{public}lld (req %{public}lld) usage=%{public}d -> port=%{public}d session=%{public}d",
          cfg.tag.c_str(), sampleRate, format, channels, static_cast<long long>(_aidl_return->frameCount),
          static_cast<long long>(request.frameCount), cfg.ohUsage, portId, session);
    return Status::ok();
}
::android::binder::Status AudioFlingerAdapter::createRecord(const ::android::media::CreateRecordRequest& request, ::android::media::CreateRecordResponse* _aidl_return) {
#if OH_AUDIO_HAS_RECORD
    if (_aidl_return == nullptr) return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    uint32_t sampleRate = static_cast<uint32_t>(request.config.sampleRate);
    if (sampleRate == 0) {
        sampleRate = static_cast<uint32_t>(AudioOutputRegistry::kAfSampleRate);
    }
    const audio_format_t format = LegacyFormat(request.config.format);
    const uint32_t channels = InputChannelCount(request.config.channelMask);
    if (format == AUDIO_FORMAT_INVALID || sampleRate < 8000 || sampleRate > 192000 ||
        channels == 0 || channels > 2) {
        ALOGE("createRecord: unsupported config rate=%{public}u fmt=%{public}#x ch=%{public}u",
              sampleRate, format, channels);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unsupported record config");
    }
    int32_t session = request.sessionId;
    if (session <= 0) session = AudioOutputRegistry::Get().newSessionId();
    const int32_t uid = request.clientInfo.attributionSource.uid;
    const int32_t portId = AudioOutputRegistry::Get().allocatePort(
        session, static_cast<int32_t>(request.attr.source), static_cast<int32_t>(request.attr.contentType), uid);

    const int64_t minFrames = (4 * AudioOutputRegistry::kAfFrameCount * static_cast<int64_t>(sampleRate)
            + AudioOutputRegistry::kAfSampleRate - 1) / AudioOutputRegistry::kAfSampleRate;
    const int64_t frames = std::max<int64_t>(request.frameCount, minFrames);

    OhAudioRecord::Config cfg;
    cfg.sampleRate = sampleRate;
    cfg.format = format;
    cfg.channelCount = channels;
    cfg.frameCount = static_cast<size_t>(frames);
    cfg.ohSourceType = OhSourceFor(request.attr.source);
    cfg.portId = portId;
    cfg.sessionId = session;
    cfg.tag = "rec" + std::to_string(portId);

    ::android::sp<OhAudioRecord> rec = OhAudioRecord::Create(cfg);
    if (rec == nullptr) {
        AudioOutputRegistry::Get().release(portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_STATE, "record allocation failed");
    }
    ::android::media::SharedFileRegion sfr;
    if (!::android::media::convertIMemoryToSharedFileRegion(rec->cblkMemory(), &sfr)) {
        AudioOutputRegistry::Get().release(portId);
        return Status::fromExceptionCode(Status::EX_ILLEGAL_STATE, "record cblk export failed");
    }
    AudioOutputRegistry::Get().setHasTrack(portId, true);

    _aidl_return->flags = request.flags & ~static_cast<int32_t>(AUDIO_INPUT_FLAG_FAST);
    _aidl_return->frameCount = static_cast<int64_t>(rec->frameCount());
    int64_t notif = request.notificationFrameCount;
    if (notif <= 0 || notif > _aidl_return->frameCount) notif = _aidl_return->frameCount / 2;
    _aidl_return->notificationFrameCount = notif;
    _aidl_return->selectedDeviceId = 0;
    _aidl_return->sessionId = session;
    _aidl_return->sampleRate = static_cast<int32_t>(sampleRate);
    _aidl_return->inputId = AudioOutputRegistry::kPrimaryInput;
    _aidl_return->cblk = std::move(sfr);
    _aidl_return->buffers = std::nullopt;
    _aidl_return->portId = portId;
    _aidl_return->audioRecord = rec;
    _aidl_return->serverConfig = request.config;
    _aidl_return->serverConfig.sampleRate = static_cast<int32_t>(sampleRate);
    _aidl_return->halConfig = request.config;
    _aidl_return->halConfig.sampleRate = static_cast<int32_t>(sampleRate);

    ALOGI("createRecord: %{public}s rate=%{public}u fmt=%{public}#x ch=%{public}u frames=%{public}lld (req %{public}lld) src=%{public}d -> port=%{public}d session=%{public}d",
          cfg.tag.c_str(), sampleRate, format, channels, static_cast<long long>(_aidl_return->frameCount),
          static_cast<long long>(request.frameCount), cfg.ohSourceType, portId, session);
    return Status::ok();
#else
    (void)request; (void)_aidl_return;
    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION, "host stub");
#endif
}

::android::binder::Status AudioFlingerAdapter::format(int32_t output, ::android::media::audio::common::AudioFormatDescription* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("format");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setMasterVolume(float value) {
    ALOGE_UNSUPPORTED_ONCE("setMasterVolume");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setMasterMute(bool muted) {
    ALOGE_UNSUPPORTED_ONCE("setMasterMute");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::masterVolume(float* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("masterVolume");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::masterMute(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("masterMute");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setMasterBalance(float balance) {
    ALOGE_UNSUPPORTED_ONCE("setMasterBalance");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getMasterBalance(float* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMasterBalance");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setMode(::android::media::audio::common::AudioMode mode) {
    ALOGE_UNSUPPORTED_ONCE("setMode");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setMicMute(bool state) {
    ALOGE_UNSUPPORTED_ONCE("setMicMute");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getMicMute(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMicMute");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setRecordSilenced(int32_t portId, bool silenced) {
    ALOGE_UNSUPPORTED_ONCE("setRecordSilenced");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setParameters(int32_t ioHandle, const ::std::string& keyValuePairs) {
    ALOGE_UNSUPPORTED_ONCE("setParameters");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getParameters(int32_t ioHandle, const ::std::string& keys, ::std::string* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getParameters");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getInputBufferSize(int32_t sampleRate, const ::android::media::audio::common::AudioFormatDescription& format, const ::android::media::audio::common::AudioChannelLayout& channelMask, int64_t* _aidl_return) {
    if (_aidl_return == nullptr) {
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    }
    const audio_format_t fmt = LegacyFormat(format);
    const uint32_t channels = InputChannelCount(channelMask);
    if (fmt == AUDIO_FORMAT_INVALID || sampleRate < 8000 || sampleRate > 192000 ||
        channels == 0 || channels > 2) {
        *_aidl_return = 0;
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unsupported input config");
    }
    const size_t frameSize = audio_bytes_per_frame(channels, fmt);
    if (frameSize == 0) {
        *_aidl_return = 0;
        return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT, "unsupported input frame size");
    }
    // One 20 ms OH audio_server span; AudioRecord::getMinFrameCount doubles it for ping-pong buffering.
    const int64_t spanFrames = (static_cast<int64_t>(sampleRate) * 20 + 999) / 1000;
    *_aidl_return = spanFrames * static_cast<int64_t>(frameSize);
    return Status::ok();
}

::android::binder::Status AudioFlingerAdapter::openOutput(const ::android::media::OpenOutputRequest& request, ::android::media::OpenOutputResponse* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("openOutput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::openDuplicateOutput(int32_t output1, int32_t output2, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("openDuplicateOutput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::closeOutput(int32_t output) {
    ALOGE_UNSUPPORTED_ONCE("closeOutput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::suspendOutput(int32_t output) {
    ALOGE_UNSUPPORTED_ONCE("suspendOutput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::restoreOutput(int32_t output) {
    ALOGE_UNSUPPORTED_ONCE("restoreOutput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::openInput(const ::android::media::OpenInputRequest& request, ::android::media::OpenInputResponse* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("openInput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::closeInput(int32_t input) {
    ALOGE_UNSUPPORTED_ONCE("closeInput");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setVoiceVolume(float volume) {
    ALOGE_UNSUPPORTED_ONCE("setVoiceVolume");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getRenderPosition(int32_t output, ::android::media::RenderPosition* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getRenderPosition");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getInputFramesLost(int32_t ioHandle, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getInputFramesLost");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::acquireAudioSessionId(int32_t audioSession, int32_t pid, int32_t uid) {
    ALOGE_UNSUPPORTED_ONCE("acquireAudioSessionId");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::releaseAudioSessionId(int32_t audioSession, int32_t pid) {
    ALOGE_UNSUPPORTED_ONCE("releaseAudioSessionId");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::queryNumberEffects(int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("queryNumberEffects");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::queryEffect(int32_t index, ::android::media::EffectDescriptor* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("queryEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getEffectDescriptor(const ::android::media::audio::common::AudioUuid& effectUUID, const ::android::media::audio::common::AudioUuid& typeUUID, int32_t preferredTypeFlag, ::android::media::EffectDescriptor* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getEffectDescriptor");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::createEffect(const ::android::media::CreateEffectRequest& request, ::android::media::CreateEffectResponse* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("createEffect");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::moveEffects(int32_t session, int32_t srcOutput, int32_t dstOutput) {
    ALOGE_UNSUPPORTED_ONCE("moveEffects");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setEffectSuspended(int32_t effectId, int32_t sessionId, bool suspended) {
    ALOGE_UNSUPPORTED_ONCE("setEffectSuspended");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::loadHwModule(const ::std::string& name, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("loadHwModule");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getPrimaryOutputSamplingRate(int32_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kAfSampleRate;
    return Status::ok();
}
::android::binder::Status AudioFlingerAdapter::getPrimaryOutputFrameCount(int64_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kAfFrameCount;
    return Status::ok();
}
::android::binder::Status AudioFlingerAdapter::setLowRamDevice(bool isLowRamDevice, int64_t totalMemory) {
    ALOGE_UNSUPPORTED_ONCE("setLowRamDevice");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getAudioPort(const ::android::media::AudioPortFw& port, ::android::media::AudioPortFw* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getAudioPort");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::createAudioPatch(const ::android::media::AudioPatchFw& patch, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("createAudioPatch");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::releaseAudioPatch(int32_t handle) {
    ALOGE_UNSUPPORTED_ONCE("releaseAudioPatch");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::listAudioPatches(int32_t maxCount, ::std::vector<::android::media::AudioPatchFw>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("listAudioPatches");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setAudioPortConfig(const ::android::media::AudioPortConfigFw& config) {
    ALOGE_UNSUPPORTED_ONCE("setAudioPortConfig");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getAudioHwSyncForSession(int32_t sessionId, int32_t* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getAudioHwSyncForSession");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::systemReady() {
    ALOGE_UNSUPPORTED_ONCE("systemReady");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::audioPolicyReady() {
    ALOGE_UNSUPPORTED_ONCE("audioPolicyReady");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::frameCountHAL(int32_t ioHandle, int64_t* _aidl_return) {
    (void)ioHandle;
    if (_aidl_return) *_aidl_return = AudioOutputRegistry::kAfFrameCount;
    return Status::ok();
}

::android::binder::Status AudioFlingerAdapter::getMicrophones(::std::vector<::android::media::MicrophoneInfoFw>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMicrophones");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setAudioHalPids(const ::std::vector<int32_t>& pids) {
    ALOGE_UNSUPPORTED_ONCE("setAudioHalPids");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setVibratorInfos(const ::std::vector<::android::media::AudioVibratorInfo>& vibratorInfos) {
    ALOGE_UNSUPPORTED_ONCE("setVibratorInfos");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::updateSecondaryOutputs(const ::std::vector<::android::media::TrackSecondaryOutputInfo>& trackSecondaryOutputInfos) {
    ALOGE_UNSUPPORTED_ONCE("updateSecondaryOutputs");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getMmapPolicyInfos(::android::media::audio::common::AudioMMapPolicyType policyType, ::std::vector<::android::media::audio::common::AudioMMapPolicyInfo>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getMmapPolicyInfos");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getAAudioMixerBurstCount(int32_t* _aidl_return) {
    // Two 20 ms OH spans (40 ms) baseline burst count for Legacy AAudio streams.
    if (_aidl_return) *_aidl_return = 2;
    return Status::ok();
}

::android::binder::Status AudioFlingerAdapter::getAAudioHardwareBurstMinUsec(int32_t* _aidl_return) {
    // OH HPAE primary sink unified span is 20 ms (960 frames @ 48 kHz).
    if (_aidl_return) *_aidl_return = 20000;
    return Status::ok();
}

::android::binder::Status AudioFlingerAdapter::setDeviceConnectedState(const ::android::media::AudioPortFw& devicePort, ::android::media::DeviceConnectedState state) {
    ALOGE_UNSUPPORTED_ONCE("setDeviceConnectedState");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setSimulateDeviceConnections(bool enabled) {
    ALOGE_UNSUPPORTED_ONCE("setSimulateDeviceConnections");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setRequestedLatencyMode(int32_t output, ::android::media::audio::common::AudioLatencyMode latencyMode) {
    ALOGE_UNSUPPORTED_ONCE("setRequestedLatencyMode");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getSupportedLatencyModes(int32_t output, ::std::vector<::android::media::audio::common::AudioLatencyMode>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getSupportedLatencyModes");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::supportsBluetoothVariableLatency(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("supportsBluetoothVariableLatency");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setBluetoothVariableLatencyEnabled(bool enabled) {
    ALOGE_UNSUPPORTED_ONCE("setBluetoothVariableLatencyEnabled");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::isBluetoothVariableLatencyEnabled(bool* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("isBluetoothVariableLatencyEnabled");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getSoundDoseInterface(const ::android::sp<::android::media::ISoundDoseCallback>& callback, ::android::sp<::android::media::ISoundDose>* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getSoundDoseInterface");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::invalidateTracks(const ::std::vector<int32_t>& portIds) {
    ALOGE_UNSUPPORTED_ONCE("invalidateTracks");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getAudioPolicyConfig(::android::media::AudioPolicyConfig* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getAudioPolicyConfig");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

// ==================== AOSP 17 additions ====================
// Callers are audioserver-internal (AudioPolicyService / Threads / MMAP
// service), fuzzers and tests; no app-process path reaches them.
::android::binder::Status AudioFlingerAdapter::setPortsVolume(const ::std::vector<int32_t>& portIds, float volume, bool muted, int32_t output) {
    ALOGE_UNSUPPORTED_ONCE("setPortsVolume");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::openMmapStream(const ::android::media::OpenMmapRequest& request, ::android::media::OpenMmapResponse* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("openMmapStream");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getAudioMixPort(const ::android::media::AudioPortFw& devicePort, const ::android::media::AudioPortFw& mixPort, int32_t mixPortHalId, ::android::media::AudioPortFw* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getAudioMixPort");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::setTracksInternalMute(const ::std::vector<::android::media::TrackInternalMuteInfo>& tracksInternalMute) {
    ALOGE_UNSUPPORTED_ONCE("setTracksInternalMute");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::resetReferencesForTest() {
    ALOGE_UNSUPPORTED_ONCE("resetReferencesForTest");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

::android::binder::Status AudioFlingerAdapter::getFlushFromFrameSupport(int32_t module, const ::android::media::audio::common::AudioPortConfig& config, ::android::media::audio::common::FlushFromFrameSupport* _aidl_return) {
    ALOGE_UNSUPPORTED_ONCE("getFlushFromFrameSupport");
    return ::android::binder::Status::fromExceptionCode(
        ::android::binder::Status::EX_UNSUPPORTED_OPERATION, "audio adapter: not implemented");
}

}  // namespace audio
}  // namespace adapter
