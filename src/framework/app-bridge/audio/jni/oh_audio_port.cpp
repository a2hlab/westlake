/*
 * oh_audio_port.cpp — the only adapter TU that includes the OpenHarmony audio
 * inner API (oh-kit audio_policy / audio_renderer staging headers).  See
 * oh_audio_port.h for why.
 *
 * Design: doc/design/sub-service/audio_adapter_design_v2.html 5.2 / 5.4 / 7.4.
 * Facts used here (7.4, selftest 2026-09-18):
 *   - AudioRenderer::Write blocks until the OH client ring accepts the bytes;
 *     GetBufferSize() is one server span (960 frames @48k).
 *   - GetAudioPosition (IPC) is the live position; GetAudioTime reads the
 *     shared-buffer handle info, which the server only refreshes on position
 *     callbacks, so it stays 0 for a plain stream.
 */
#include "oh_audio_port.h"

// Log macros come from oh_adapter_log.h alone: a direct hilog/log.h include here
// would expand OH log_c.h before its Bionic <syslog.h> guard (LOG_DEBUG /
// LOG_INFO clash), and this file uses no HiLog C++ API (2026-11-05).
#undef LOG_TAG
#define LOG_TAG "OH_AudioPort"
#include "oh_adapter_log.h"

#include "audio_renderer.h"
#include "audio_system_manager.h"
#include "audio_stream_manager.h"
#include "audio_info.h"
#include "audio_stream_info.h"
#include "audio_device_info.h"
#include "audio_device_descriptor.h"
#include "audio_interrupt_info.h"
#include "audio_errors.h"

#include <mutex>

namespace adapter {
namespace audio {

using namespace OHOS::AudioStandard;

namespace {

class PortRendererCallback : public AudioRendererCallback {
public:
    explicit PortRendererCallback(OhInterruptCb cb) : cb_(std::move(cb)) {}
    void OnInterrupt(const InterruptEvent& ev) override {
        LOGI("OnInterrupt type=%{public}d force=%{public}d hint=%{public}d",
             static_cast<int>(ev.eventType), static_cast<int>(ev.forceType), static_cast<int>(ev.hintType));
        if (cb_) cb_(static_cast<int32_t>(ev.forceType), static_cast<int32_t>(ev.hintType));
    }
    void OnStateChange(const RendererState state, const StateChangeCmdType) override {
        LOGD("OnStateChange state=%{public}d", static_cast<int>(state));
    }
private:
    OhInterruptCb cb_;
};

bool IsOhSamplingRate(int32_t r) {
    switch (r) {
        case 8000: case 11025: case 12000: case 16000: case 22050: case 24000: case 32000:
        case 44100: case 48000: case 64000: case 88200: case 96000: case 176400: case 192000:
        case 384000:
            return true;
        default:
            return false;
    }
}

class OhRendererImpl : public OhRenderer {
public:
    OhRendererImpl(std::unique_ptr<AudioRenderer> r, std::shared_ptr<PortRendererCallback> cb,
                   const OhRendererParams& params)
        : r_(std::move(r)), cb_(std::move(cb)), params_(params) {}
    ~OhRendererImpl() override {
        if (r_ != nullptr && !released_) {
            r_->Release();
        }
    }
    bool Start() override {
        const bool ok = r_->Start();
        if (!ok) {
            uint32_t sid = 0;
            r_->GetAudioStreamId(sid);
            LOGW("Start: OH AudioRenderer::Start failed stream=%{public}u rate=%{public}d ch=%{public}d fmt=%{public}d usage=%{public}d",
                 sid, params_.sampleRate, params_.channels, params_.format, params_.usage);
        }
        return ok;
    }
    bool Pause() override { return r_->Pause(); }
    bool Stop() override { return r_->Stop(); }
    bool Flush() override { return r_->Flush(); }
    bool Drain() override { return r_->Drain(); }
    bool Release() override {
        if (released_) return true;
        released_ = r_->Release();
        return released_;
    }
    int32_t Write(const uint8_t* data, size_t bytes) override {
        return r_->Write(const_cast<uint8_t*>(data), bytes);
    }
    bool GetPosition(uint64_t* frames, int64_t* timeNs) override {
        Timestamp ts;
        if (!r_->GetAudioPosition(ts, Timestamp::Timestampbase::MONOTONIC)) return false;
        if (frames) *frames = ts.framePosition;
        if (timeNs) *timeNs = static_cast<int64_t>(ts.time.tv_sec) * 1000000000LL + ts.time.tv_nsec;
        return true;
    }
    bool GetLatencyUs(uint64_t* us) override {
        uint64_t v = 0;
        if (r_->GetLatency(v) != 0) return false;
        if (us) *us = v;
        return true;
    }
    size_t GetBufferSize() override {
        size_t n = 0;
        if (r_->GetBufferSize(n) != 0) return 0;
        return n;
    }
    bool SetVolume(float volume) override { return r_->SetVolume(volume) == 0; }
    uint32_t GetStreamId() override {
        uint32_t id = 0;
        r_->GetAudioStreamId(id);
        return id;
    }
private:
    std::unique_ptr<AudioRenderer> r_;
    std::shared_ptr<PortRendererCallback> cb_;
    OhRendererParams params_;
    bool released_ = false;
};

}  // namespace

std::unique_ptr<OhRenderer> OhRenderer::Create(const OhRendererParams& p, OhInterruptCb cb) {
    if (!IsOhSamplingRate(p.sampleRate)) {
        LOGW("Create: sample rate %{public}d is not an OH AudioSamplingRate", p.sampleRate);
        return nullptr;
    }
    if (p.channels < MONO || p.channels > CHANNEL_16) {
        LOGW("Create: channel count %{public}d out of OH range", p.channels);
        return nullptr;
    }
    if (p.format < SAMPLE_U8 || p.format > SAMPLE_F32LE) {
        LOGW("Create: sample format %{public}d out of OH range", p.format);
        return nullptr;
    }
    AudioRendererOptions opt;
    opt.streamInfo.samplingRate = static_cast<AudioSamplingRate>(p.sampleRate);
    opt.streamInfo.encoding = ENCODING_PCM;
    opt.streamInfo.format = static_cast<AudioSampleFormat>(p.format);
    opt.streamInfo.channels = static_cast<AudioChannel>(p.channels);
    opt.rendererInfo.contentType = static_cast<ContentType>(p.contentType);
    opt.rendererInfo.streamUsage = static_cast<StreamUsage>(p.usage);
    opt.rendererInfo.rendererFlags = AUDIO_FLAG_NORMAL;
    std::unique_ptr<AudioRenderer> r = AudioRenderer::Create(opt);
    if (r == nullptr) {
        LOGW("Create: AudioRenderer::Create refused rate=%{public}d ch=%{public}d fmt=%{public}d usage=%{public}d",
             p.sampleRate, p.channels, p.format, p.usage);
        return nullptr;
    }
    auto pcb = std::make_shared<PortRendererCallback>(std::move(cb));
    int32_t rc = r->SetRendererCallback(pcb);
    if (rc != 0) {
        LOGW("Create: SetRendererCallback rc=%{public}d (interrupts will not be forwarded)", rc);
    }
    LOGI("Create: OH renderer rate=%{public}d ch=%{public}d fmt=%{public}d usage=%{public}d content=%{public}d",
         p.sampleRate, p.channels, p.format, p.usage, p.contentType);
    return std::make_unique<OhRendererImpl>(std::move(r), pcb, p);
}

// ---------------------------------------------------------------------------
// AudioSystemManager / AudioStreamManager faces
// ---------------------------------------------------------------------------
namespace oh_audio_sys {

int32_t GetVolume(int32_t s) { return AudioSystemManager::GetInstance()->GetVolume(static_cast<AudioVolumeType>(s)); }
int32_t SetVolume(int32_t s, int32_t level) { return AudioSystemManager::GetInstance()->SetVolume(static_cast<AudioVolumeType>(s), level); }
int32_t GetMaxVolume(int32_t s) { return AudioSystemManager::GetInstance()->GetMaxVolume(static_cast<AudioVolumeType>(s)); }
int32_t GetMinVolume(int32_t s) { return AudioSystemManager::GetInstance()->GetMinVolume(static_cast<AudioVolumeType>(s)); }
bool    IsStreamMute(int32_t s) { return AudioSystemManager::GetInstance()->IsStreamMute(static_cast<AudioVolumeType>(s)); }
int32_t SetStreamMute(int32_t s, bool m) { return AudioSystemManager::GetInstance()->SetMute(static_cast<AudioVolumeType>(s), m); }
int32_t GetRingerMode() { return static_cast<int32_t>(AudioSystemManager::GetInstance()->GetRingerMode()); }
int32_t SetRingerMode(int32_t m) { return AudioSystemManager::GetInstance()->SetRingerMode(static_cast<AudioRingerMode>(m)); }
int32_t GetAudioScene() { return static_cast<int32_t>(AudioSystemManager::GetInstance()->GetAudioScene()); }
int32_t SetAudioScene(int32_t sc) { return AudioSystemManager::GetInstance()->SetAudioScene(static_cast<AudioScene>(sc)); }
bool    IsDeviceActive(int32_t d) { return AudioSystemManager::GetInstance()->IsDeviceActive(static_cast<DeviceType>(d)); }
int32_t SetDeviceActive(int32_t d, bool a) { return AudioSystemManager::GetInstance()->SetDeviceActive(static_cast<DeviceType>(d), a); }
int32_t GetActiveOutputDevice() { return static_cast<int32_t>(AudioSystemManager::GetInstance()->GetActiveOutputDevice()); }
bool    IsMicrophoneMute() { return AudioSystemManager::GetInstance()->IsMicrophoneMute(); }
int32_t SetMicrophoneMute(bool m) { return AudioSystemManager::GetInstance()->SetMicrophoneMute(m); }
bool    IsStreamActive(int32_t s) { return AudioSystemManager::GetInstance()->IsStreamActive(static_cast<AudioVolumeType>(s)); }

std::vector<OhDeviceInfo> GetDevices(int32_t flag) {
    std::vector<OhDeviceInfo> out;
    auto descs = AudioSystemManager::GetInstance()->GetDevices(static_cast<DeviceFlag>(flag));
    for (const auto& d : descs) {
        if (d == nullptr) continue;
        OhDeviceInfo info;
        info.deviceType = static_cast<int32_t>(d->deviceType_);
        info.deviceRole = static_cast<int32_t>(d->deviceRole_);
        info.deviceId = d->deviceId_;
        info.name = d->deviceName_;
        info.address = d->macAddress_;
        for (const auto& si : d->audioStreamInfo_) {
            for (auto r : si.samplingRate) info.sampleRates.push_back(static_cast<int32_t>(r));
            for (auto c : si.GetChannels()) info.channelCounts.push_back(static_cast<int32_t>(c));
        }
        out.push_back(std::move(info));
    }
    return out;
}

}  // namespace oh_audio_sys

}  // namespace audio
}  // namespace adapter
