/*
 * oh_audio_port.h — the adapter's plain-C++ face over the ported OpenHarmony
 * audio client stack (oh-kit audio_policy + audio_renderer).
 *
 * Design: doc/design/sub-service/audio_adapter_design_v2.html 5.2 / 5.4 / 7.2.
 *
 * Why a facade: the OH inner API headers (OHOS::AudioStandard, OHOS::Parcel,
 * hilog) and the AOSP audio headers (android::, private/media/AudioTrackShared.h)
 * do not share a translation unit comfortably.  This header uses only plain
 * types, so oh_audio_track.cpp (AOSP world) and audio_service_jni.cpp (JNI)
 * stay free of OH includes; oh_audio_port.cpp is the only TU that sees them.
 *
 * All enum values here are the OH ones (audio_stream_info.h / audio_info.h /
 * audio_device_info.h) so the mapping tables live at the Android-side callers.
 */
#ifndef ADAPTER_AUDIO_OH_AUDIO_PORT_H
#define ADAPTER_AUDIO_OH_AUDIO_PORT_H

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace adapter {
namespace audio {

// OH AudioSampleFormat values (audio_stream_info.h): U8=0 S16LE=1 S24LE=2 S32LE=3 F32LE=4
struct OhRendererParams {
    int32_t sampleRate = 48000;     // must be an OH AudioSamplingRate enumerator
    int32_t channels = 2;           // OH AudioChannel (MONO=1 .. CHANNEL_16)
    int32_t format = 1;             // OH AudioSampleFormat
    int32_t usage = 1;              // OH StreamUsage (MUSIC=1, MOVIE=10, GAME=11, ...)
    int32_t contentType = 2;        // OH ContentType (MUSIC=2, MOVIE=3, SPEECH=1, ...)
};

// OH InterruptHint (audio_interrupt_info.h): NONE=0 RESUME=1 PAUSE=2 STOP=3 DUCK=4 UNDUCK=5
using OhInterruptCb = std::function<void(int32_t forceType, int32_t hint)>;

// One OH AudioRenderer (a playback stream in audio_server SA 3001).
class OhRenderer {
public:
    virtual ~OhRenderer() = default;
    // nullptr when OH refuses the stream (rate/format outside its enums, policy
    // denial, service unavailable) — the reason is logged.
    static std::unique_ptr<OhRenderer> Create(const OhRendererParams& p, OhInterruptCb cb);
    virtual bool Start() = 0;
    virtual bool Pause() = 0;
    virtual bool Stop() = 0;
    virtual bool Flush() = 0;
    virtual bool Drain() = 0;
    virtual bool Release() = 0;
    // Blocking write of whole PCM frames; returns bytes accepted or <0 on error.
    virtual int32_t Write(const uint8_t* data, size_t bytes) = 0;
    // Frames the sink has consumed (OH GetAudioPosition, MONOTONIC) + the clock
    // reading that goes with it.  false when the stream is not running.
    virtual bool GetPosition(uint64_t* frames, int64_t* timeNs) = 0;
    virtual bool GetLatencyUs(uint64_t* us) = 0;
    virtual size_t GetBufferSize() = 0;          // bytes per OH write span
    virtual bool SetVolume(float volume) = 0;    // 0.0 .. 1.0
    virtual uint32_t GetStreamId() = 0;
};

struct OhCapturerParams {
    int32_t sampleRate = 16000;     // OH AudioSamplingRate
    int32_t channels = 1;           // OH AudioChannel (MONO=1, STEREO=2)
    int32_t format = 1;             // OH AudioSampleFormat (U8=0, S16LE=1, ...)
    int32_t sourceType = 0;         // OH SourceType (SOURCE_TYPE_MIC=0, ...)
};

// One OH AudioCapturer (a record stream in audio_server SA 3001 via CapturerInClient).
class OhCapturer {
public:
    virtual ~OhCapturer() = default;
    static std::unique_ptr<OhCapturer> Create(const OhCapturerParams& p);
    virtual bool Start() = 0;
    virtual bool Stop() = 0;
    virtual bool Release() = 0;
    // Blocking read of PCM bytes; returns bytes read (>0) or <=0 on error/stop.
    virtual int32_t Read(uint8_t* data, size_t bytes, bool blocking) = 0;
    virtual size_t GetBufferSize() = 0;
    virtual uint32_t GetStreamId() = 0;
};

// OH AudioSystemManager / AudioStreamManager faces used by AudioServiceAdapter.
// Stream / device / ringer / scene arguments are OH enum values.
namespace oh_audio_sys {
int32_t GetVolume(int32_t ohStream);
int32_t SetVolume(int32_t ohStream, int32_t level);
int32_t GetMaxVolume(int32_t ohStream);
int32_t GetMinVolume(int32_t ohStream);
bool    IsStreamMute(int32_t ohStream);
int32_t SetStreamMute(int32_t ohStream, bool mute);
int32_t GetRingerMode();                 // OH AudioRingerMode SILENT=0 VIBRATE=1 NORMAL=2
int32_t SetRingerMode(int32_t mode);
int32_t GetAudioScene();                 // OH AudioScene DEFAULT=0 RINGING=1 PHONE_CALL=2 PHONE_CHAT=3
int32_t SetAudioScene(int32_t scene);
bool    IsDeviceActive(int32_t ohDeviceType);
int32_t SetDeviceActive(int32_t ohDeviceType, bool active);
int32_t GetActiveOutputDevice();         // OH DeviceType
bool    IsMicrophoneMute();
int32_t SetMicrophoneMute(bool mute);
bool    IsStreamActive(int32_t ohStream);

struct OhDeviceInfo {
    int32_t deviceType;   // OH DeviceType
    int32_t deviceRole;   // OH DeviceRole INPUT_DEVICE=1 OUTPUT_DEVICE=2
    int32_t deviceId;
    std::string name;
    std::string address;
    std::vector<int32_t> sampleRates;
    std::vector<int32_t> channelCounts;
};
// flag: OH DeviceFlag OUTPUT_DEVICES_FLAG=1 INPUT_DEVICES_FLAG=2 ALL_DEVICES_FLAG=3
std::vector<OhDeviceInfo> GetDevices(int32_t flag);
}  // namespace oh_audio_sys

}  // namespace audio
}  // namespace adapter

#endif  // ADAPTER_AUDIO_OH_AUDIO_PORT_H
