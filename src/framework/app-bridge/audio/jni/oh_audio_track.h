/*
 * oh_audio_track.h — the in-process IAudioTrack the AudioFlingerAdapter hands
 * back from createTrack(): AOSP's client/server shared-memory contract on one
 * side, an OpenHarmony AudioRenderer (audio_server SA 3001) on the other.
 *
 * Design: doc/design/sub-service/audio_adapter_design_v2.html 5.2 "OhAudioTrack".
 *
 * Data plane.  The cblk + PCM ring live in one ashmem region laid out exactly
 * as AudioFlinger's Track does it (audio_track_cblk_t first, frames after it,
 * or the caller's shared buffer for MODE_STATIC).  The client side keeps its
 * stock AudioTrackClientProxy; this side drives AOSP's own
 * AudioTrackServerProxy / StaticAudioTrackServerProxy (vendored
 * AudioTrackShared.cpp), so futex wake-ups, flush/stop/underrun accounting,
 * position and timestamp queues all keep their AudioFlinger semantics.  One
 * consumer thread per track pulls frames with obtainBuffer(), pushes them into
 * the OH renderer with the blocking Write(), and releases them; when the
 * client has nothing ready it writes silence and tallies the underrun, as the
 * mixer does for a streaming track.
 *
 * Control plane.  start -> OH Start (the renderer is created lazily on the
 * first start); pause -> OH Pause; stop -> let the ring drain, OH Drain + Stop
 * ("play out what was written", AudioTrack.stop() contract); flush -> discard
 * the ring (ackFlush) + OH Flush; binder death / destructor -> OH Release.
 *
 * Volume: AudioTrack::setVolume writes cblk->mVolumeLR; the consumer thread
 * forwards changes as OH SetVolume.  Timestamp: GetAudioPosition (IPC) feeds
 * both the cblk ExtendedTimestamp queue and IAudioTrack::getTimestamp.
 */
#ifndef ADAPTER_AUDIO_OH_AUDIO_TRACK_H
#define ADAPTER_AUDIO_OH_AUDIO_TRACK_H

#include <atomic>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include <android/media/BnAudioTrack.h>
#include <android/media/CreateTrackRequest.h>
#include <binder/IMemory.h>
#include <system/audio.h>
#include <utils/RefBase.h>

namespace android {
class AudioTrackServerProxy;
struct audio_track_cblk_t;
}

namespace adapter {
namespace audio {

class OhRenderer;
struct OhRendererParams;

class OhAudioTrack : public ::android::media::BnAudioTrack {
public:
    struct Config {
        uint32_t sampleRate = 48000;
        audio_format_t format = AUDIO_FORMAT_PCM_16_BIT;
        uint32_t channelCount = 2;
        size_t frameCount = 0;               // ring size in frames (already policy-adjusted)
        bool isStatic = false;               // MODE_STATIC: ring is the caller's shared buffer
        ::android::sp<::android::IMemory> sharedBuffer;   // static mode only
        int32_t ohUsage = 1;                 // OH StreamUsage
        int32_t ohContentType = 2;           // OH ContentType
        int32_t portId = 0;
        int32_t sessionId = 0;
        std::string tag;                     // for logs
    };

    // nullptr when the shared memory cannot be allocated.
    static ::android::sp<OhAudioTrack> Create(const Config& cfg);
    ~OhAudioTrack() override;

    // IAudioTrack
    ::android::binder::Status getCblk(::std::optional<::android::media::SharedFileRegion>* _aidl_return) override;
    ::android::binder::Status start(int32_t* _aidl_return) override;
    ::android::binder::Status stop() override;
    ::android::binder::Status flush() override;
    ::android::binder::Status pause() override;
    ::android::binder::Status attachAuxEffect(int32_t effectId, int32_t* _aidl_return) override;
    ::android::binder::Status setParameters(const ::std::string& keyValuePairs, int32_t* _aidl_return) override;
    ::android::binder::Status selectPresentation(int32_t presentationId, int32_t programId, int32_t* _aidl_return) override;
    ::android::binder::Status getTimestamp(::android::media::AudioTimestampInternal* timestamp, int32_t* _aidl_return) override;
    ::android::binder::Status signal() override;
    ::android::binder::Status applyVolumeShaper(const ::android::media::VolumeShaperConfiguration& configuration, const ::android::media::VolumeShaperOperation& operation, int32_t* _aidl_return) override;
    ::android::binder::Status getVolumeShaperState(int32_t id, ::std::optional<::android::media::VolumeShaperState>* _aidl_return) override;
    ::android::binder::Status getDualMonoMode(::android::media::audio::common::AudioDualMonoMode* _aidl_return) override;
    ::android::binder::Status setDualMonoMode(::android::media::audio::common::AudioDualMonoMode mode) override;
    ::android::binder::Status getAudioDescriptionMixLevel(float* _aidl_return) override;
    ::android::binder::Status setAudioDescriptionMixLevel(float leveldB) override;
    ::android::binder::Status getPlaybackRateParameters(::android::media::audio::common::AudioPlaybackRate* _aidl_return) override;
    ::android::binder::Status setPlaybackRateParameters(const ::android::media::audio::common::AudioPlaybackRate& playbackRate) override;

    size_t frameCount() const { return mCfg.frameCount; }
    int32_t portId() const { return mCfg.portId; }

private:
    explicit OhAudioTrack(const Config& cfg);
    bool init();
    void consumerLoop();
    bool ensureRendererLocked();
    void publishTimestampLocked(int64_t framesReleased);
    void teardownRenderer();

    enum State { IDLE, ACTIVE, PAUSED, STOPPING, STOPPED, RELEASED };

    Config mCfg;
    size_t mFrameSize = 4;
    ::android::sp<::android::IMemory> mCblkMemory;      // cblk (+ ring when not static)
    ::android::audio_track_cblk_t* mCblk = nullptr;
    void* mBuffers = nullptr;
    ::android::sp<::android::AudioTrackServerProxy> mProxy;   // static-mode subclass when isStatic

    std::mutex mLock;
    std::condition_variable mCv;
    State mState = IDLE;
    bool mThreadExit = false;
    std::thread mThread;
    std::unique_ptr<OhRenderer> mRenderer;
    size_t mOhSpanBytes = 0;
    uint64_t mFramesWrittenToOh = 0;
    uint32_t mLastVolumeLR = 0xFFFFFFFFu;
    uint64_t mLatencyUs = 0;
    // Interrupt from OH (audio focus lost/regained); forwarded to Java via the
    // AudioServiceAdapter static hook, see audio_service_jni.cpp.
    static void onOhInterrupt(int32_t forceType, int32_t hint, int32_t portId);
};

}  // namespace audio
}  // namespace adapter

#endif  // ADAPTER_AUDIO_OH_AUDIO_TRACK_H
