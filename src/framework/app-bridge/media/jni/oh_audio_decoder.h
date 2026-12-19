#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

namespace android::oh_audio {

enum class Kind { Aac, Opus };
enum class Result { Ok, BadFormat, BadPacket, NoMemory };

inline constexpr char kAacName[] = "oh.audio.aac.decoder";
inline constexpr char kOpusName[] = "oh.audio.opus.decoder";
inline constexpr char kAacMime[] = "audio/mp4a-latm";
inline constexpr char kOpusMime[] = "audio/opus";
inline constexpr int kAacMaxChannels = 6;
inline constexpr int kOpusMaxChannels = 2;
inline constexpr int kOpusSampleRate = 48000;
inline constexpr size_t kMaxInputSize = 64 * 1024;
inline constexpr size_t kMaxCsdSize = 256;

struct Format {
    Kind kind;
    int sampleRate;
    int channels;
    bool adts;
    std::array<std::vector<uint8_t>, 3> csd;
};

struct Frame {
    std::vector<int16_t> samples;
    int sampleRate;
    int channels;
    int64_t timeUs;
};

class Decoder {
public:
    Decoder();
    ~Decoder();

    Result configure(const Format& format);
    Result setCodecConfig(size_t index, const uint8_t* data, size_t size);
    Result flush();
    Result decode(const uint8_t* data, size_t size, int64_t timeUs, std::vector<Frame>& output);

private:
    struct State;
    std::unique_ptr<State> mState;
};

}  // namespace android::oh_audio
