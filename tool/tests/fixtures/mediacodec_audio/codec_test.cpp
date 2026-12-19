#include "host_media.h"
#include "oh_audio_codec.h"
#include "oh_audio_decoder.h"

#include <aacdecoder_lib.h>
#include <aacenc_lib.h>
#include <opus.h>

#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstring>
#include <iostream>

using namespace android;

// Inject only the decoder result after FDK has consumed the first AU.
// Following AUs still use the real library and must reach it in this call.
static bool reportInsufficientBits;
extern "C" AAC_DECODER_ERROR __real_aacDecoder_DecodeFrame(
        HANDLE_AACDECODER, INT_PCM*, INT, UINT);
extern "C" AAC_DECODER_ERROR __wrap_aacDecoder_DecodeFrame(
        HANDLE_AACDECODER decoder, INT_PCM* output, INT size, UINT flags) {
    const auto result = __real_aacDecoder_DecodeFrame(decoder, output, size, flags);
    if (!reportInsufficientBits) return result;
    assert(result == AAC_DEC_OK);
    reportInsufficientBits = false;
    return AAC_DEC_NOT_ENOUGH_BITS;
}

void requireCase(bool condition, const char* marker, int code) {
    if (condition) return;
    std::cerr << marker << '\n';
    std::exit(code);
}

struct Stream {
    const char* name;
    const char* mime;
    std::vector<uint8_t> csd;
    std::vector<std::vector<uint8_t>> packets;
    int rate;
    int channels;
};

Stream makeOpus() {
    Stream stream{oh_audio::kOpusName, oh_audio::kOpusMime,
                  {'O','p','u','s','H','e','a','d', 1,2,120,0,128,187,0,0,0,0,0},
                  {},48000,2};
    int error = 0;
    auto* encoder = opus_encoder_create(48000, 2, OPUS_APPLICATION_AUDIO, &error);
    assert(encoder && error == OPUS_OK);
    std::array<opus_int16, 960 * 2> pcm{};
    for (size_t i = 0; i < pcm.size(); ++i) pcm[i] = static_cast<int16_t>(12000 * std::sin(i * 0.08));
    for (int i = 0; i < 4; ++i) {
        std::vector<uint8_t> packet(1275);
        int used = opus_encode(encoder, pcm.data(), 960, packet.data(), packet.size());
        assert(used > 0);
        packet.resize(used);
        stream.packets.push_back(std::move(packet));
    }
    opus_encoder_destroy(encoder);
    return stream;
}

Stream makeAac() {
    Stream stream{oh_audio::kAacName, oh_audio::kAacMime, {}, {},44100,1};
    HANDLE_AACENCODER encoder = nullptr;
    assert(aacEncOpen(&encoder, 0, 1) == AACENC_OK);
    assert(aacEncoder_SetParam(encoder, AACENC_AOT, 2) == AACENC_OK);
    assert(aacEncoder_SetParam(encoder, AACENC_SAMPLERATE, stream.rate) == AACENC_OK);
    assert(aacEncoder_SetParam(encoder, AACENC_CHANNELMODE, MODE_1) == AACENC_OK);
    assert(aacEncoder_SetParam(encoder, AACENC_BITRATE, 64000) == AACENC_OK);
    assert(aacEncoder_SetParam(encoder, AACENC_TRANSMUX, TT_MP4_RAW) == AACENC_OK);
    assert(aacEncEncode(encoder, nullptr, nullptr, nullptr, nullptr) == AACENC_OK);
    AACENC_InfoStruct info{};
    assert(aacEncInfo(encoder, &info) == AACENC_OK && info.confSize > 0);
    stream.csd.assign(info.confBuf, info.confBuf + info.confSize);
    std::vector<INT_PCM> tone(info.frameLength);
    for (size_t i = 0; i < tone.size(); ++i) tone[i] = static_cast<INT_PCM>(12000 * std::sin(i * 0.08));
    for (int i = 0; i < 8; ++i) {
        std::vector<uint8_t> packet(info.maxOutBufBytes);
        void* pcm = tone.data();
        void* encoded = packet.data();
        int pcmId = IN_AUDIO_DATA, encodedId = OUT_BITSTREAM_DATA;
        int pcmBytes = tone.size() * sizeof(INT_PCM), encodedBytes = packet.size();
        int pcmWidth = sizeof(INT_PCM), encodedWidth = 1;
        AACENC_BufDesc input{1, &pcm, &pcmId, &pcmBytes, &pcmWidth};
        AACENC_BufDesc output{1, &encoded, &encodedId, &encodedBytes, &encodedWidth};
        AACENC_InArgs in{};
        in.numInSamples = tone.size();
        AACENC_OutArgs out{};
        assert(aacEncEncode(encoder, &input, &output, &in, &out) == AACENC_OK);
        if (out.numOutBytes) {
            packet.resize(out.numOutBytes);
            stream.packets.push_back(std::move(packet));
        }
    }
    assert(stream.packets.size() > 2);
    assert(aacEncClose(&encoder) == AACENC_OK);
    return stream;
}

struct Session final : CodecBase::Callback, BufferChannelBase::Callback {
    sp<CodecBase> codec = CreateOhAudioCodec();
    std::shared_ptr<BufferChannelBase> channel = codec->getBufferChannel();
    sp<AMessage> seenFormat;
    std::array<sp<MediaCodecBuffer>, 4> inputs;
    std::vector<sp<MediaCodecBuffer>> outputs;
    std::vector<std::string> events;
    status_t error = OK;
    int changes = 0;
    int flushes = 0;
    bool nonzero = false;
    int32_t outRate = 0, outChannels = 0;

    Session(const Stream& stream, const std::vector<uint8_t>& csd, int capacity = 65536,
            bool adts = false) {
        codec->mCallback = this;
        channel->mCallback = this;
        sp<AMessage> format = new AMessage;
        format->setString("componentName", stream.name);
        codec->initiateAllocateComponent(format);
        format->setString("mime", stream.mime);
        format->setInt32("channel-count", stream.channels);
        // Exercise the Opus default and a real AAC format change.
        if (stream.rate != 48000) format->setInt32("sample-rate", 48000);
        format->setInt32("max-input-size", capacity);
        if (adts) format->setInt32("is-adts", 1);
        if (!csd.empty()) {
            sp<ABuffer> config = new ABuffer(csd.size());
            std::memcpy(config->data(), csd.data(), csd.size());
            format->setBuffer("csd-0", config);
        }
        codec->initiateConfigureComponent(format);
        AMessage::drain();
        if (error == OK) {
            codec->initiateStart();
            AMessage::drain();
        }
    }
    void onComponentConfigured(const sp<AMessage>&, const sp<AMessage>& out) override {
        seenFormat = out;
    }
    void onInputBufferAvailable(size_t i, const sp<MediaCodecBuffer>& buffer) override {
        inputs.at(i) = buffer;
    }
    void onOutputBufferAvailable(size_t, const sp<MediaCodecBuffer>& buffer) override {
        if (seenFormat != buffer->format()) {
            seenFormat = buffer->format();
            AString mime;
            int32_t pcm = 0;
            assert(seenFormat->findString("mime", &mime) && mime == "audio/raw");
            assert(seenFormat->findInt32("pcm-encoding", &pcm) && pcm == 2);
            assert(seenFormat->findInt32("sample-rate", &outRate));
            assert(seenFormat->findInt32("channel-count", &outChannels));
            ++changes;
            events.emplace_back("format");
        }
        for (size_t i = 0; i < buffer->size(); ++i) nonzero |= buffer->data()[i] != 0;
        outputs.push_back(buffer);
        events.emplace_back("buffer");
    }
    void onFlushCompleted() override { ++flushes; }
    void onError(status_t status, int) override { error = status; }
    void onEos(status_t status) override {
        assert(status == OK);
        events.emplace_back("eos");
    }
    void queue(const std::vector<uint8_t>& packet, int64_t time, const char* flag = nullptr) {
        auto buffer = inputs[0];
        assert(buffer && packet.size() <= buffer->capacity());
        if (!packet.empty()) std::memcpy(buffer->base(), packet.data(), packet.size());
        buffer->setRange(0, packet.size());
        buffer->meta()->setInt64("timeUs", time);
        if (flag) buffer->meta()->setInt32(flag, 1);
        assert(channel->queueInputBuffer(buffer) == OK);
        AMessage::drain();
    }
    void releaseOutputs() {
        for (const auto& buffer : outputs) assert(channel->discardBuffer(buffer) == OK);
        outputs.clear();
        AMessage::drain();
    }
};

void verify(const Stream& stream) {
    const bool opus = stream.rate == 48000;
    Session test(stream, stream.csd);
    assert(test.error == OK);
    test.queue({}, 0);
    assert(test.error == OK && test.outputs.empty());
    if (opus) {
        test.queue({0x03, 0x00}, 0);  // Code 3 with an invalid zero frame count.
        assert(test.error == OK && test.outputs.empty());
    }
    for (size_t i = 0; i < stream.packets.size(); ++i) {
        const int64_t time = i * 20000;
        test.queue(stream.packets[i], time);
        assert(test.error == OK && test.outputs.size() == 1);
        assert(test.outRate == stream.rate && test.outChannels == stream.channels && test.changes == 1);
        int64_t observed = 0;
        assert(test.outputs[0]->meta()->findInt64("timeUs", &observed));
        assert(observed == (opus && i > 0 ? time - 2500 : time));
        if (opus && i == 0) assert(test.outputs[0]->size() == (960 - 120) * 2 * sizeof(int16_t));
        test.releaseOutputs();
    }
    assert(test.nonzero && test.events[0] == "format" && test.events[1] == "buffer");
    const auto retired = test.inputs[0];
    const auto originalFormat = test.seenFormat;
    android::Vector<sp<MediaCodecBuffer>> previousOutputs;
    test.channel->getOutputBufferArray(&previousOutputs);
    test.codec->signalFlush();
    test.codec->signalFlush();
    AMessage::drain();
    if (test.error != OK || test.flushes != 2) {
        std::cerr << "REPEATED_FLUSH_REJECTED\n";
        std::exit(22);
    }
    test.codec->signalResume();
    AMessage::drain();
    assert(test.error == OK && test.channel->queueInputBuffer(retired) == BAD_VALUE);
    android::Vector<sp<MediaCodecBuffer>> resumedOutputs;
    test.channel->getOutputBufferArray(&resumedOutputs);
    requireCase(test.inputs[0] != retired && test.inputs[0]->base() == retired->base() &&
                resumedOutputs[0] != previousOutputs[0] &&
                resumedOutputs[0]->base() == previousOutputs[0]->base(),
                "FLUSH_REPLACED_BUFFER_STORAGE", 29);
    for (int i = 0; i < 5; ++i) {
        test.queue(stream.packets[i % stream.packets.size()], 500000 + i * 20000);
        if (test.error != OK) {
            std::cerr << "FLUSH_CSD_NOT_RETAINED " << stream.mime << '\n';
            std::exit(21);
        }
        if (opus) assert(test.outputs.size() == (i == 4 ? 1 : 0));
        test.releaseOutputs();
    }
    assert(test.changes == 1 && test.seenFormat == originalFormat);
    test.queue({}, 600000, "eos");
    assert(test.error == OK && test.outputs.size() == 1 && test.outputs[0]->size() == 0);
    int32_t flags = 0;
    assert(test.outputs[0]->meta()->findInt32("flags", &flags) && flags == MediaCodec::BUFFER_FLAG_EOS);
    assert(test.events.back() == "eos");
    test.releaseOutputs();
    test.codec->initiateShutdown(false);
    AMessage::drain();
    Session bad(stream, {0xff});
    assert(bad.error == BAD_VALUE);
    Session missing(stream, {});
    assert(missing.error == OK);
    missing.queue(stream.packets[0], 0);
    assert(missing.error == BAD_VALUE && missing.outputs.empty());
    if (!opus) {
        Session missingAtEos(stream, {});
        missingAtEos.queue({}, 0, "eos");
        assert(missingAtEos.error == BAD_VALUE && missingAtEos.outputs.empty());
    }
    // MediaCodec can deliver CSD as a configuration buffer at start.
    Session late(stream, {});
    late.queue(stream.csd, 0, "csd");
    assert(late.error == OK && late.outputs.empty());
    late.queue(stream.packets[0], 0, "eos");
    assert(late.error == OK && late.outputs.size() == 1 && late.events.back() == "eos");
    int32_t lastFlags = 0;
    assert(late.outputs[0]->meta()->findInt32("flags", &lastFlags) && lastFlags == MediaCodec::BUFFER_FLAG_EOS);
    std::cout << stream.mime << " real decode, CSD rejection, flush, format notification and EOS passed\n";
}

std::vector<uint8_t> little64(uint64_t value) {
    std::vector<uint8_t> bytes;
    for (int i = 0; i < 8; ++i) bytes.push_back(static_cast<uint8_t>(value >> (8 * i)));
    return bytes;
}

std::vector<uint8_t> bundledOpus(const Stream& opus, uint64_t delay) {
    std::vector<uint8_t> result;
    const auto append = [&](const char* tag, const std::vector<uint8_t>& bytes) {
        result.insert(result.end(), tag, tag + 8);
        auto size = little64(bytes.size());
        result.insert(result.end(), size.begin(), size.end());
        result.insert(result.end(), bytes.begin(), bytes.end());
    };
    append("AOPUSHDR", opus.csd);
    append("AOPUSDLY", little64(delay));
    append("AOPUSPRL", little64(80000000));
    return result;
}

void checkCsdReplay(const Stream& opus) {
    const auto bundle = bundledOpus(opus, 6500000);
    Session test(opus, bundle);
    test.queue(opus.packets[0], 0);
    assert(test.outputs.size() == 1 && test.outputs[0]->size() == (960 - 312) * 4);
    test.releaseOutputs();
    test.queue(bundle, 0, "csd");
    test.queue(opus.packets[1], 20000);
    int64_t timestamp = -1;
    requireCase(test.error == OK && test.outputs.size() == 1 &&
                test.outputs[0]->size() == 960 * 4 &&
                test.outputs[0]->meta()->findInt64("timeUs", &timestamp) && timestamp == 13500,
                "OPUS_CSD_REPLAY_CHANGED_STREAM", 27);
    test.releaseOutputs();
    for (const auto& bytes : {opus.csd, little64(6500000), little64(80000000), little64(5000000)}) {
        test.queue(bytes, 0, "csd");
        assert(test.error == OK && test.outputs.empty());
    }
    test.codec->signalFlush();
    test.codec->initiateStart();
    AMessage::drain();
    const auto resumed = test.inputs[0];
    test.codec->signalResume();
    test.codec->initiateStart();
    AMessage::drain();
    assert(test.error == OK && test.inputs[0] == resumed);
    test.queue(little64(0), 0, "csd");
    test.queue(opus.packets[0], 0);
    assert(test.outputs.size() == 1 && test.outputs[0]->size() == (960 - 312) * 4);
    std::cout << "Opus CSD replay preserves delay and timestamps; flush/start/resume is idempotent\n";
}

std::vector<uint8_t> withAdts(const std::vector<uint8_t>& raw) {
    const size_t n = raw.size() + 7;
    assert(n < 8192);
    // MPEG-4 AAC-LC, 44.1 kHz, mono, no CRC.
    std::vector<uint8_t> adts{0xff, 0xf1, 0x50, static_cast<uint8_t>(0x40 | n >> 11),
                              static_cast<uint8_t>(n >> 3),
                              static_cast<uint8_t>((n & 7) << 5 | 0x1f), 0xfc};
    adts.insert(adts.end(), raw.begin(), raw.end());
    return adts;
}

void checkInputSizing(const Stream& opus) {
    for (int capacity : {0, -1, 131072, 262144, 8}) {
        Session test(opus, opus.csd, capacity);
        requireCase(test.error == OK && test.inputs[0] &&
                    test.inputs[0]->capacity() >= 4096 &&
                    test.inputs[0]->capacity() >= opus.csd.size(),
                    "INPUT_SLOT_TOO_SMALL_FOR_CSD", 25);
        test.queue(opus.csd, 0, "csd");
        test.queue(opus.packets[0], 0);
        assert(test.error == OK && test.outputs.size() == 1);
    }
}

void checkAdtsRecovery(const Stream& aac) {
    const auto adts = withAdts(aac.packets[0]);
    Session test(aac, {}, 65536, true);
    test.queue({adts.begin(), adts.begin() + 8}, 1234);
    assert(test.error == OK && test.outputs.empty());
    test.queue({adts.begin() + 8, adts.end()}, 9999);
    assert(test.error == OK && test.outputs.size() == 1);
    int64_t timestamp = 0;
    assert(test.outputs[0]->meta()->findInt64("timeUs", &timestamp) && timestamp == 1234);
    test.releaseOutputs();
    test.queue({0xff, 0xf1, 0x00}, 40000);
    assert(test.error == OK && test.outputs.empty());
    test.queue(adts, 62000);
    requireCase(test.error == OK && test.outputs.size() == 1 &&
                test.outputs[0]->meta()->findInt64("timeUs", &timestamp) && timestamp == 62000,
                "ADTS_BAD_PREFIX_SWALLOWED_FRAME", 26);
    test.releaseOutputs();
    std::vector<uint8_t> batch;
    for (int i = 0; i < 33; ++i) {
        const auto frame = withAdts(aac.packets[i % aac.packets.size()]);
        batch.insert(batch.end(), frame.begin(), frame.end());
    }
    for (bool injectShortage : {false, true}) {
        reportInsufficientBits = injectShortage;
        test.queue(batch, 100000);
        size_t count = 0;
        while (!test.outputs.empty()) {
            count += test.outputs.size();
            test.releaseOutputs();
        }
        requireCase(test.error == OK && !reportInsufficientBits &&
                    count == (injectShortage ? 32u : 33u), "ADTS_BATCH_LOST_FRAMES", 28);
    }
    std::cout << "AAC ADTS resync, partial packet and 33-frame input with and without FDK bit shortage passed\n";
}

void checkAdtsHeaderOnlyResync(const Stream& aac) {
    // Use an intact FDK access unit to reproduce the exact C522 header.
    const auto payload = std::find_if(aac.packets.begin(), aac.packets.end(),
                                      [](const auto& packet) { return packet.size() == 193; });
    assert(payload != aac.packets.end());
    const auto frame = withAdts(*payload);
    const std::vector<uint8_t> header{0xff, 0xf1, 0x50, 0x40, 0x19, 0x1f, 0xfc};
    assert(std::equal(header.begin(), header.end(), frame.begin()));

    Session clean(aac, {}, 65536, true);
    clean.queue(frame, 62000);
    assert(clean.error == OK && clean.outputs.size() == 1 && clean.outputs[0]->size() > 0);

    Session split(aac, {}, 65536, true);
    split.queue({0xff, 0xf1, 0x00}, 40000);
    assert(split.error == OK && split.outputs.empty());
    split.queue(header, 62000);
    assert(split.error == OK && split.outputs.empty());
    split.queue(*payload, 83000);
    int64_t timestamp = 0;
    requireCase(split.error == OK && split.outputs.size() == 1 &&
                split.outputs[0]->size() == clean.outputs[0]->size() &&
                std::memcmp(split.outputs[0]->data(), clean.outputs[0]->data(),
                            clean.outputs[0]->size()) == 0 &&
                split.outputs[0]->meta()->findInt64("timeUs", &timestamp) && timestamp == 62000,
                "ADTS_SPLIT_HEADER_SWALLOWED_FRAME", 30);
    std::cout << "ADTS three-packet resync emits the same PCM as the intact frame\n";
}

int main() {
    const auto opus = makeOpus();
    const auto aac = makeAac();
    verify(opus);
    verify(aac);
    checkInputSizing(opus);
    checkAdtsRecovery(aac);
    checkAdtsHeaderOnlyResync(aac);
    checkCsdReplay(opus);
}
