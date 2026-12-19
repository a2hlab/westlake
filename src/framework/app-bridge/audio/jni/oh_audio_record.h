/*
 * oh_audio_record.h — in-process BnAudioRecord backed by OH SA 3001 CapturerInClient.
 *
 * Mirrors OhAudioTrack (oh_audio_track.h): allocates the AOSP audio_track_cblk_t
 * shared ring buffer (AudioRecordServerProxy) and pumps live PCM frames from
 * OhCapturer (liboh_kit_audio_renderer.so) into the ring while recording.
 */
#ifndef ADAPTER_AUDIO_OH_AUDIO_RECORD_H
#define ADAPTER_AUDIO_OH_AUDIO_RECORD_H

#include <android/media/BnAudioRecord.h>
#include <binder/IMemory.h>
#include <system/audio.h>
#include <utils/RefBase.h>

#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include "oh_audio_port.h"

namespace android {
struct audio_track_cblk_t;
class AudioRecordServerProxy;
}  // namespace android

namespace adapter {
namespace audio {

class OhAudioRecord : public ::android::media::BnAudioRecord {
public:
    struct Config {
        uint32_t sampleRate = 16000;
        audio_format_t format = AUDIO_FORMAT_PCM_16_BIT;
        uint32_t channelCount = 1;
        size_t frameCount = 0;
        int32_t ohSourceType = 0;  // OH SourceType (SOURCE_TYPE_MIC=0)
        int32_t portId = 0;
        int32_t sessionId = 0;
        std::string tag;
    };

    static ::android::sp<OhAudioRecord> Create(const Config& cfg);
    ~OhAudioRecord() override;

    size_t frameCount() const { return mCfg.frameCount; }
    ::android::sp<::android::IMemory> cblkMemory() const { return mCblkMemory; }

    // --- IAudioRecord AIDL ---
    ::android::binder::Status start(int32_t event, int32_t triggerSession) override;
    ::android::binder::Status stop() override;
    ::android::binder::Status getActiveMicrophones(
        ::std::vector<::android::media::MicrophoneInfoFw>* activeMicrophones) override;
    ::android::binder::Status setPreferredMicrophoneDirection(int32_t direction) override;
    ::android::binder::Status setPreferredMicrophoneFieldDimension(float zoom) override;
    ::android::binder::Status shareAudioHistory(
        const ::std::string& sharedAudioPackageName, int64_t sharedAudioStartMs) override;
    ::android::binder::Status setParameters(const ::std::string& keyValuePairs) override;

private:
    explicit OhAudioRecord(const Config& cfg);
    bool init();
    bool ensureCapturerLocked();
    void teardownCapturer();
    void producerLoop();
    void wakeClientFutex();

    enum State { IDLE, ACTIVE, STOPPED, RELEASED };

    Config mCfg;
    size_t mFrameSize = 2;
    size_t mOhSpanBytes = 0;

    ::android::sp<::android::IMemory> mCblkMemory;
    ::android::audio_track_cblk_t* mCblk = nullptr;
    void* mBuffers = nullptr;
    ::android::sp<::android::AudioRecordServerProxy> mProxy;

    std::mutex mLock;
    std::condition_variable mCv;
    State mState = IDLE;
    bool mThreadExit = false;
    std::unique_ptr<OhCapturer> mCapturer;
    std::thread mThread;
};

}  // namespace audio
}  // namespace adapter

#endif  // ADAPTER_AUDIO_OH_AUDIO_RECORD_H
