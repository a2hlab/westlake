/*
 * oh_audio_capturer_port.cpp — OpenHarmony SA 3001 AudioCapturer facade
 * (CapturerInClient via IAudioStream::GetRecordStream in liboh_kit_audio_renderer.so).
 *
 * Kept separate from oh_audio_port.cpp so host_audio_metronome_test.py can
 * continue compiling oh_audio_port.cpp against its renderer-only host mocks.
 */
#include "oh_audio_port.h"

#undef LOG_TAG
#define LOG_TAG "OH_AudioCapturerPort"
#include "oh_adapter_log.h"

#include "audio_errors.h"
#include "audio_info.h"
#include "audio_policy_manager.h"
#include "audio_stream_descriptor.h"
#include "audio_stream_info.h"
#include "i_audio_stream.h"
#include "ipc_skeleton.h"

#include <unistd.h>

namespace adapter {
namespace audio {

using namespace OHOS::AudioStandard;

namespace {

bool IsOhCaptureSamplingRate(int32_t r) {
    switch (r) {
        case 8000: case 11025: case 12000: case 16000: case 22050: case 24000: case 32000:
        case 44100: case 48000: case 64000: case 88200: case 96000: case 176400: case 192000:
            return true;
        default:
            return false;
    }
}

class OhCapturerImpl final : public OhCapturer {
public:
    OhCapturerImpl(std::shared_ptr<IAudioStream> s, const OhCapturerParams& params)
        : s_(std::move(s)), params_(params) {}
    ~OhCapturerImpl() override {
        if (s_ != nullptr && !released_) {
            s_->ReleaseAudioStream();
        }
    }
    bool Start() override {
        const bool ok = s_->StartAudioStream();
        if (!ok) {
            uint32_t sid = 0;
            s_->GetAudioSessionID(sid);
            LOGW("Start: OH Capturer StartAudioStream failed stream=%{public}u rate=%{public}d ch=%{public}d fmt=%{public}d src=%{public}d",
                 sid, params_.sampleRate, params_.channels, params_.format, params_.sourceType);
        }
        return ok;
    }
    bool Stop() override { return s_->StopAudioStream(); }
    bool Release() override {
        released_ = true;
        return s_->ReleaseAudioStream();
    }
    int32_t Read(uint8_t* data, size_t bytes, bool blocking) override {
        if (data == nullptr || bytes == 0) return 0;
        return s_->Read(*data, bytes, blocking);
    }
    size_t GetBufferSize() override {
        size_t sz = 0;
        return (s_->GetBufferSize(sz) == SUCCESS) ? sz : 0;
    }
    uint32_t GetStreamId() override {
        uint32_t id = 0;
        s_->GetAudioSessionID(id);
        return id;
    }
private:
    std::shared_ptr<IAudioStream> s_;
    OhCapturerParams params_;
    bool released_ = false;
};

}  // namespace

std::unique_ptr<OhCapturer> OhCapturer::Create(const OhCapturerParams& p) {
    if (!IsOhCaptureSamplingRate(p.sampleRate)) {
        LOGW("OhCapturer::Create: sample rate %{public}d is not an OH AudioSamplingRate", p.sampleRate);
        return nullptr;
    }
    if (p.channels < MONO || p.channels > STEREO) {
        LOGW("OhCapturer::Create: channel count %{public}d out of OH capturer range", p.channels);
        return nullptr;
    }
    if (p.format < SAMPLE_U8 || p.format > SAMPLE_F32LE) {
        LOGW("OhCapturer::Create: sample format %{public}d out of OH range", p.format);
        return nullptr;
    }
    AudioStreamParams sp{};
    sp.samplingRate = static_cast<uint32_t>(p.sampleRate);
    sp.encoding = ENCODING_PCM;
    sp.format = static_cast<uint8_t>(p.format);
    sp.channels = static_cast<uint8_t>(p.channels);
    sp.channelLayout = (p.channels == 1) ? CH_LAYOUT_MONO : CH_LAYOUT_STEREO;

    const int32_t uid = static_cast<int32_t>(::getuid());
    const int32_t pid = static_cast<int32_t>(::getpid());
    const uint64_t fullTok = OHOS::IPCSkeleton::GetSelfTokenID();
    const uint32_t tok = static_cast<uint32_t>(fullTok);

    AudioCapturerInfo cinfo{};
    cinfo.sourceType = static_cast<SourceType>(p.sourceType);
    cinfo.capturerFlags = AUDIO_FLAG_NORMAL;

    auto streamDesc = std::make_shared<AudioStreamDescriptor>();
    streamDesc->streamInfo_.format = static_cast<AudioSampleFormat>(sp.format);
    streamDesc->streamInfo_.samplingRate = static_cast<AudioSamplingRate>(sp.samplingRate);
    streamDesc->streamInfo_.channels = static_cast<AudioChannel>(sp.channels);
    streamDesc->streamInfo_.encoding = static_cast<AudioEncodingType>(sp.encoding);
    streamDesc->streamInfo_.channelLayout = static_cast<AudioChannelLayout>(sp.channelLayout);
    streamDesc->audioMode_ = AUDIO_MODE_RECORD;
    streamDesc->capturerInfo_ = cinfo;
    streamDesc->appInfo_.appUid = uid;
    streamDesc->appInfo_.appPid = pid;
    streamDesc->appInfo_.appTokenId = tok;
    streamDesc->appInfo_.appFullTokenId = fullTok;
    streamDesc->callerUid_ = uid;
    streamDesc->callerPid_ = pid;

    uint32_t flag = AUDIO_INPUT_FLAG_NORMAL;
    const int32_t cret = AudioPolicyManager::GetInstance().CreateCapturerClient(
        streamDesc, flag, sp.originalSessionId);
    if (cret != SUCCESS) {
        LOGW("OhCapturer::Create: CreateCapturerClient failed rc=%{public}d rate=%{public}d ch=%{public}d fmt=%{public}d src=%{public}d",
             cret, p.sampleRate, p.channels, p.format, p.sourceType);
        return nullptr;
    }
    LOGI("OhCapturer::Create: CreateCapturerClient ok origSession=%{public}u flag=%{public}u",
         sp.originalSessionId, flag);

    auto stream = IAudioStream::GetRecordStream(IAudioStream::PA_STREAM, sp, STREAM_MUSIC, uid);
    if (stream == nullptr) {
        LOGW("OhCapturer::Create: GetRecordStream returned null");
        return nullptr;
    }
    stream->SetCapturerInfo(cinfo);
    stream->SetClientID(pid, uid, tok, fullTok);
    const int32_t rc = stream->SetAudioStreamInfo(sp, nullptr);
    if (rc != SUCCESS) {
        LOGW("OhCapturer::Create: SetAudioStreamInfo failed rc=%{public}d rate=%{public}d ch=%{public}d fmt=%{public}d src=%{public}d",
             rc, p.sampleRate, p.channels, p.format, p.sourceType);
        stream->ReleaseAudioStream();
        return nullptr;
    }
    LOGI("OhCapturer::Create: OH capturer rate=%{public}d ch=%{public}d fmt=%{public}d src=%{public}d",
         p.sampleRate, p.channels, p.format, p.sourceType);
    return std::make_unique<OhCapturerImpl>(std::move(stream), p);
}

}  // namespace audio
}  // namespace adapter
