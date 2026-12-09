#include "oh_audio_decoder.h"

#include <aacdecoder_lib.h>
#include <opus_multistream.h>

#include <algorithm>
#include <cstring>
#include <limits>
#include <new>
#include <utility>

namespace android::oh_audio {
namespace {

constexpr int kOpusMaxFrames = 5760;  // Maximum duration of one packet: 120 ms.
constexpr int kAacMaxFrames = 4096;
constexpr size_t kAdtsHeaderSize = 7;  // Fixed header and length fields, excluding CRC.
constexpr uint64_t kNsPerSecond = 1000000000;
constexpr int64_t kUsPerSecond = 1000000;
constexpr uint64_t kDefaultSeekPrerollNs = 80000000;

uint16_t little16(const uint8_t* data) {
    return static_cast<uint16_t>(data[0] | (data[1] << 8));
}

uint64_t little64(const uint8_t* data) {
    uint64_t value = 0;
    for (int i = 0; i < 8; ++i) value |= uint64_t{data[i]} << (i * 8);
    return value;
}

bool takeOpusConfig(std::array<std::vector<uint8_t>, 3>& csd) {
    const auto& original = csd[0];
    if (original.size() < 8 || std::memcmp(original.data(), "AOPUS", 5) != 0) return true;

    constexpr const char* markers[] = {"AOPUSHDR", "AOPUSDLY", "AOPUSPRL"};
    std::array<std::vector<uint8_t>, 3> parsed;
    for (size_t offset = 0; offset < original.size();) {
        if (original.size() - offset < 16) return false;
        const uint8_t* entry = original.data() + offset;
        size_t index = 0;
        while (index < parsed.size() && std::memcmp(entry, markers[index], 8) != 0) ++index;
        const uint64_t size = little64(entry + 8);
        if (index == parsed.size() || !parsed[index].empty() ||
                size > original.size() - offset - 16 ||
                (index == 0 ? size < 19 : size != 8)) {
            return false;
        }
        parsed[index].assign(entry + 16, entry + 16 + size);
        offset += 16 + static_cast<size_t>(size);
    }
    if (parsed[0].empty()) return false;
    for (size_t i = 1; i < csd.size(); ++i) {
        if (csd[i].empty()) continue;
        if (!parsed[i].empty() && csd[i] != parsed[i]) return false;
        parsed[i] = csd[i];
    }
    csd = std::move(parsed);
    return true;
}

bool delaySamples(const std::vector<uint8_t>& data, int& samples) {
    if (data.empty()) return true;
    if (data.size() != 8) return false;
    const uint64_t delayNs = little64(data.data());
    if (delayNs > 120 * kNsPerSecond) return false;
    samples = static_cast<int>(delayNs * kOpusSampleRate / kNsPerSecond);
    return true;
}

size_t adtsFrameSize(const uint8_t* data) {
    if (data[0] != 0xff || (data[1] & 0xf6) != 0xf0 ||
            (data[2] & 0x3c) >= 0x34 || (data[6] & 3) != 0) {
        return 0;
    }
    const size_t frame = (static_cast<size_t>(data[3] & 3) << 11) |
            (size_t{data[4]} << 3) | (data[5] >> 5);
    const size_t header = (data[1] & 1) ? kAdtsHeaderSize : kAdtsHeaderSize + 2;
    return frame > header ? frame : 0;
}

int64_t frameTime(int64_t timeUs, int64_t frames, int sampleRate) {
    const int64_t delta = frames / sampleRate * kUsPerSecond +
            frames % sampleRate * kUsPerSecond / sampleRate;
    return timeUs > std::numeric_limits<int64_t>::max() - delta
            ? std::numeric_limits<int64_t>::max() : timeUs + delta;
}

}  // namespace

struct Decoder::State {
    ~State() {
        if (aac) aacDecoder_Close(aac);
        if (opus) opus_multistream_decoder_destroy(opus);
    }

    Result openAac();
    Result openOpus();
    Result decodeAac(const uint8_t* data, size_t size, int64_t timeUs, std::vector<Frame>& output);
    Result decodeOpus(const uint8_t* data, size_t size, int64_t timeUs, std::vector<Frame>& output);

    Format format{};
    HANDLE_AACDECODER aac = nullptr;
    OpusMSDecoder* opus = nullptr;
    std::vector<uint8_t> pendingAdts;
    int64_t pendingAdtsTimeUs = 0;
    int codecDelay = 0;
    int seekPreroll = static_cast<int>(kDefaultSeekPrerollNs * kOpusSampleRate / kNsPerSecond);
    int discardFrames = 0;
    int64_t anchorTimeUs = 0;
    int64_t framesOutput = 0;
    bool firstPacket = true;
    bool afterSeek = false;
};

Result Decoder::State::openAac() {
    aac = aacDecoder_Open(format.adts ? TT_MP4_ADTS : TT_MP4_RAW, 1);
    if (!aac) return Result::NoMemory;
    if (aacDecoder_SetParam(aac, AAC_PCM_MAX_OUTPUT_CHANNELS, kAacMaxChannels) != AAC_DEC_OK) {
        return Result::BadFormat;
    }
    auto& csd = format.csd[0];
    if (!csd.empty()) {
        UCHAR* raw = csd.data();
        UINT size = static_cast<UINT>(csd.size());
        if (aacDecoder_ConfigRaw(aac, &raw, &size) != AAC_DEC_OK) return Result::BadFormat;
    }
    return Result::Ok;
}

Result Decoder::State::openOpus() {
    const auto& header = format.csd[0];
    if (header.empty()) return Result::Ok;
    if (header.size() < 19 || std::memcmp(header.data(), "OpusHead", 8) != 0 ||
            header[8] > 15 || header[9] != format.channels) {
        return Result::BadFormat;
    }

    const int channels = format.channels;
    int streams = 1;
    int coupled = channels == 2;
    uint8_t mapping[kOpusMaxChannels] = {0, 1};
    if (header[18] == 1) {
        if (header.size() < 21 + static_cast<size_t>(channels)) return Result::BadFormat;
        streams = header[19];
        coupled = header[20];
        if (streams == 0 || coupled > streams || streams + coupled != channels) {
            return Result::BadFormat;
        }
        for (int i = 0; i < channels; ++i) {
            mapping[i] = header[21 + i];
            if (mapping[i] != 255 && mapping[i] >= channels) return Result::BadFormat;
        }
    } else if (header[18] != 0) {
        return Result::BadFormat;
    }
    codecDelay = little16(header.data() + 10);
    if (!delaySamples(format.csd[1], codecDelay) || !delaySamples(format.csd[2], seekPreroll)) {
        return Result::BadFormat;
    }
    int error = OPUS_OK;
    opus = opus_multistream_decoder_create(kOpusSampleRate, channels, streams, coupled, mapping, &error);
    if (!opus) return error == OPUS_ALLOC_FAIL ? Result::NoMemory : Result::BadFormat;
    const int gain = static_cast<int16_t>(little16(header.data() + 16));
    return opus_multistream_decoder_ctl(opus, OPUS_SET_GAIN(gain)) == OPUS_OK
            ? Result::Ok : Result::BadFormat;
}

Decoder::Decoder() = default;
Decoder::~Decoder() = default;

Result Decoder::configure(const Format& format) {
    const bool isOpus = format.kind == Kind::Opus;
    if (format.channels < 1 || format.channels > (isOpus ? kOpusMaxChannels : kAacMaxChannels) ||
            format.sampleRate < 8000 || format.sampleRate > (isOpus ? kOpusSampleRate : 96000) ||
            (isOpus && format.adts)) {
        return Result::BadFormat;
    }
    for (const auto& csd : format.csd) {
        if (csd.size() > kMaxCsdSize) return Result::BadFormat;
    }
    auto next = std::unique_ptr<State>(new (std::nothrow) State);
    if (!next) return Result::NoMemory;
    next->format = format;
    if (isOpus) {
        if (!takeOpusConfig(next->format.csd)) return Result::BadFormat;
        if ((!format.csd[1].empty() && format.csd[1].size() != 8) ||
                (!format.csd[2].empty() && format.csd[2].size() != 8)) return Result::BadFormat;
    } else if (!format.csd[1].empty() || !format.csd[2].empty()) {
        return Result::BadFormat;
    }
    const Result result = isOpus ? next->openOpus() : next->openAac();
    if (result == Result::Ok) mState = std::move(next);
    return result;
}

Result Decoder::setCodecConfig(size_t index, const uint8_t* data, size_t size) {
    if (!mState || !data || size == 0 || size > kMaxCsdSize ||
            index >= mState->format.csd.size()) return Result::BadFormat;

    const auto& current = mState->format.csd[index];
    if (size == current.size() && std::equal(current.begin(), current.end(), data)) {
        return Result::Ok;
    }
    Format next = mState->format;
    if (next.kind == Kind::Opus && index == 0 && size >= 8 &&
            std::memcmp(data, "AOPUSHDR", 8) == 0) {
        next.csd[1].clear();
        next.csd[2].clear();
    }
    next.csd[index].assign(data, data + size);
    const bool afterSeek = mState->afterSeek;
    const Result result = configure(next);
    if (result == Result::Ok) mState->afterSeek = afterSeek;
    return result;
}

Result Decoder::flush() {
    if (!mState) return Result::BadFormat;
    Format format = mState->format;
    const Result result = configure(format);
    if (result == Result::Ok) mState->afterSeek = true;
    return result;
}

Result Decoder::State::decodeAac(const uint8_t* data, size_t size, int64_t timeUs,
                                std::vector<Frame>& output) {
    if (!format.adts && format.csd[0].empty()) return Result::BadFormat;
    std::vector<uint8_t> joined;
    if (!pendingAdts.empty()) {
        // Prefer a valid header at the new input boundary over a length
        // synthesized by joining an unverified prefix to that header.
        // The new frame's payload may arrive in another input.
        const size_t freshFrame = size >= kAdtsHeaderSize ? adtsFrameSize(data) : 0;
        if (pendingAdts.size() < kAdtsHeaderSize && freshFrame != 0) {
            pendingAdts.clear();
        } else {
            joined.swap(pendingAdts);
            joined.insert(joined.end(), data, data + size);
            data = joined.data();
            size = joined.size();
            timeUs = pendingAdtsTimeUs;
        }
    }
    bool hadBadFrame = false;
    while (size != 0) {
        const size_t frameSize = !format.adts ? size
                : size < kAdtsHeaderSize ? kAdtsHeaderSize : adtsFrameSize(data);
        if (frameSize == 0) {
            // Search forward within this input. In particular, a malformed
            // frame after valid frames cannot discard their output.
            hadBadFrame = true;
            ++data;
            --size;
            continue;
        }
        if (frameSize > size) {
            if (data[0] == 0xff && (size == 1 || (data[1] & 0xf6) == 0xf0)) {
                pendingAdts.assign(data, data + size);
                pendingAdtsTimeUs = timeUs;
            } else {
                hadBadFrame = true;
            }
            break;
        }
        UCHAR* input = const_cast<UCHAR*>(data);
        UINT available = static_cast<UINT>(frameSize);
        UINT remaining = available;
        data += frameSize;
        size -= frameSize;
        if (aacDecoder_Fill(aac, &input, &available, &remaining) != AAC_DEC_OK || remaining != 0) {
            aacDecoder_SetParam(aac, AAC_TPDEC_CLEAR_BUFFER, 1);
            hadBadFrame = true;
            continue;
        }

        static_assert(sizeof(INT_PCM) == sizeof(int16_t));
        std::vector<int16_t> samples(kAacMaxChannels * kAacMaxFrames);
        const auto status = aacDecoder_DecodeFrame(aac, samples.data(),
                                                   static_cast<INT>(samples.size()), 0);
        if (status == AAC_DEC_NOT_ENOUGH_BITS) {
            // The current frame was already supplied to FDK. Continue with
            // the rest of the bounded input instead of dropping that tail.
            if (!format.adts) aacDecoder_SetParam(aac, AAC_TPDEC_CLEAR_BUFFER, 1);
            continue;
        }
        if (status != AAC_DEC_OK) {
            aacDecoder_SetParam(aac, AAC_TPDEC_CLEAR_BUFFER, 1);
            hadBadFrame = true;
            continue;
        }
        const CStreamInfo* info = aacDecoder_GetStreamInfo(aac);
        if (!info || info->sampleRate < 8000 || info->sampleRate > 96000 ||
                info->numChannels < 1 || info->numChannels > kAacMaxChannels ||
                info->frameSize < 1 || info->frameSize > kAacMaxFrames) {
            hadBadFrame = true;
            continue;
        }
        samples.resize(static_cast<size_t>(info->numChannels * info->frameSize));
        output.push_back({std::move(samples), info->sampleRate, info->numChannels, timeUs});
        timeUs = frameTime(timeUs, info->frameSize, info->sampleRate);
    }
    return hadBadFrame && output.empty() ? Result::BadPacket : Result::Ok;
}

Result Decoder::State::decodeOpus(const uint8_t* data, size_t size, int64_t timeUs,
                                 std::vector<Frame>& output) {
    if (!opus) return Result::BadFormat;
    const int channels = format.channels;
    std::vector<int16_t> samples(kOpusMaxFrames * channels);
    const int frames = opus_multistream_decode(opus, data, static_cast<opus_int32>(size),
                                                samples.data(), kOpusMaxFrames, 0);
    if (frames < 0) return Result::BadPacket;
    if (firstPacket) {
        discardFrames = afterSeek && timeUs != 0 ? seekPreroll : codecDelay;
        anchorTimeUs = timeUs;
        firstPacket = false;
    }
    const int discard = std::min(discardFrames, frames);
    discardFrames -= discard;
    if (discard == frames) return Result::Ok;

    samples.resize(static_cast<size_t>(frames * channels));
    samples.erase(samples.begin(), samples.begin() + discard * channels);
    output.push_back({std::move(samples), kOpusSampleRate, channels,
                      frameTime(anchorTimeUs, framesOutput, kOpusSampleRate)});
    framesOutput += frames - discard;
    return Result::Ok;
}

Result Decoder::decode(const uint8_t* data, size_t size, int64_t timeUs, std::vector<Frame>& output) {
    if (!mState) return Result::BadFormat;
    if (!data || !size || size > kMaxInputSize) return Result::BadPacket;
    std::vector<Frame> decoded;
    const Result result = mState->format.kind == Kind::Opus
            ? mState->decodeOpus(data, size, timeUs, decoded)
            : mState->decodeAac(data, size, timeUs, decoded);
    if (result == Result::Ok) output = std::move(decoded);
    return result;
}

}  // namespace android::oh_audio
