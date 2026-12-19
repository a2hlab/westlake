#define LOG_TAG "OhAudioCodec"

#include "oh_audio_codec.h"
#include "oh_audio_decoder.h"

#include <algorithm>
#include <array>
#include <cstring>
#include <deque>
#include <mutex>
#include <utility>

#include <media/MediaCodecBuffer.h>
#include <media/stagefright/CodecBase.h>
#include <media/stagefright/MediaCodec.h>
#include <media/stagefright/MediaErrors.h>
#include <media/stagefright/foundation/ABuffer.h>
#include <media/stagefright/foundation/AMessage.h>
#include <media/stagefright/foundation/AString.h>
#include <utils/Log.h>
#include <utils/Vector.h>

namespace android {
namespace {

using oh_audio::Kind;
using oh_audio::Result;

constexpr size_t kInputSlots = 4;
constexpr size_t kMinInputCapacity = 4096;
constexpr size_t kOutputSlots = 8;
constexpr size_t kMaxPcmBytes = 6 * 4096 * sizeof(int16_t);
constexpr int32_t kPcm16 = 2;

enum : uint32_t {
    kAllocate = 'oaAl', kConfigure = 'oaCf', kStart = 'oaSt', kShutdown = 'oaSd',
    kFlush = 'oaFl', kResume = 'oaRs', kInput = 'oaIn', kOutputReleased = 'oaOu',
};

status_t statusFor(Result result) {
    switch (result) {
        case Result::Ok: return OK;
        case Result::BadFormat: return BAD_VALUE;
        case Result::BadPacket: return ERROR_MALFORMED;
        case Result::NoMemory: return NO_MEMORY;
    }
    return UNKNOWN_ERROR;
}

class OhAudioCodec;

class AudioChannel final : public BufferChannelBase {
public:
    void attach(const sp<OhAudioCodec>& codec);
    bool hasCrypto();
    void setCrypto(const sp<ICrypto>& crypto) override;
    void setDescrambler(const sp<IDescrambler>& descrambler) override;

    status_t queueInputBuffer(const sp<MediaCodecBuffer>& buffer) override;
    status_t queueSecureInputBuffer(const sp<MediaCodecBuffer>&, bool, const uint8_t*,
                                    const uint8_t*, CryptoPlugin::Mode, CryptoPlugin::Pattern,
                                    const CryptoPlugin::SubSample*, size_t, AString*) override {
        return ERROR_UNSUPPORTED;
    }
    status_t renderOutputBuffer(const sp<MediaCodecBuffer>&, int64_t) override {
        return ERROR_UNSUPPORTED;
    }
    void pollForRenderedBuffers() override {}
    status_t discardBuffer(const sp<MediaCodecBuffer>& buffer) override;
    void getInputBufferArray(Vector<sp<MediaCodecBuffer>>* array) override;
    void getOutputBufferArray(Vector<sp<MediaCodecBuffer>>* array) override;

    bool allocateBuffers(const sp<AMessage>& inputFormat, const sp<AMessage>& outputFormat,
                         size_t inputCapacity);
    void renewBuffers(const sp<AMessage>& inputFormat, const sp<AMessage>& outputFormat);
    void invalidate();
    void offerInput(size_t index);
    sp<MediaCodecBuffer> takeOutput(size_t* index);
    void offerOutput(size_t index, const sp<MediaCodecBuffer>& buffer) {
        mCallback->onOutputBufferAvailable(index, buffer);
    }
    bool isCurrentInput(size_t index, const sp<MediaCodecBuffer>& buffer);

private:
    struct Slot {
        sp<ABuffer> storage;
        sp<MediaCodecBuffer> buffer;
        bool offered = false;
    };

    template<size_t N>
    static void copyArray(Vector<sp<MediaCodecBuffer>>* array, const std::array<Slot, N>& slots) {
        array->clear();
        for (const auto& slot : slots) array->push(slot.buffer);
    }

    std::mutex mLock;
    wp<OhAudioCodec> mCodec;
    bool mCrypto = false;
    bool mDescrambler = false;
    std::array<Slot, kInputSlots> mInputs;
    std::array<Slot, kOutputSlots> mOutputs;
};

class OhAudioCodec final : public CodecBase {
public:
    OhAudioCodec() : mChannel(std::make_shared<AudioChannel>()) {}
    void attach(const sp<OhAudioCodec>& codec) { mChannel->attach(codec); }
    std::shared_ptr<BufferChannelBase> getBufferChannel() override { return mChannel; }

    void initiateAllocateComponent(const sp<AMessage>& message) override { post(kAllocate, message); }
    void initiateConfigureComponent(const sp<AMessage>& message) override { post(kConfigure, message); }
    void initiateStart() override { post(kStart); }
    void initiateShutdown(bool keepComponentAllocated) override {
        sp<AMessage> message = new AMessage(kShutdown, this);
        message->setInt32("keep", keepComponentAllocated);
        message->post();
    }
    void signalFlush() override { post(kFlush); }
    void signalResume() override { post(kResume); }
    void signalRequestIDRFrame() override {}
    void signalSetParameters(const sp<AMessage>&) override {
        // Audio entries expose no optional dynamic codec parameters.
    }
    void initiateCreateInputSurface() override {
        mCallback->onInputSurfaceCreationFailed(ERROR_UNSUPPORTED);
    }
    void initiateSetInputSurface(const sp<PersistentSurface>&) override {
        mCallback->onInputSurfaceDeclined(ERROR_UNSUPPORTED);
    }
    void signalEndOfInputStream() override { mCallback->onSignaledInputEOS(INVALID_OPERATION); }
    void onMessageReceived(const sp<AMessage>& message) override;

private:
    enum class State { Unallocated, Allocated, Configured, Running, Flushed, Error };

    struct PendingInput {
        size_t index;
        sp<MediaCodecBuffer> buffer;
    };

    void post(uint32_t what, const sp<AMessage>& original = nullptr) {
        sp<AMessage> message = original ? original->dup() : new AMessage;
        message->setTarget(this);
        message->setWhat(what);
        message->post();
    }

    void allocate(const sp<AMessage>& message);
    void configure(const sp<AMessage>& message);
    void start(bool resume);
    void stop(bool keep);
    void flush();
    void pump();
    bool decodeInput();
    bool deliverFrame();
    void resetQueues();
    void setOutputFormat(int sampleRate, int channels);
    void error(status_t status);

    std::shared_ptr<AudioChannel> mChannel;
    State mState = State::Unallocated;
    Kind mKind = Kind::Aac;
    size_t mInputCapacity = oh_audio::kMaxInputSize;
    std::unique_ptr<oh_audio::Decoder> mDecoder;
    sp<AMessage> mInputFormat;
    sp<AMessage> mOutputFormat;
    std::deque<PendingInput> mInputs;
    std::vector<oh_audio::Frame> mFrames;
    size_t mNextFrame = 0;
    size_t mNextCsd = 0;
    bool mCollectingCsd = false;
    bool mInputDecoded = false;
    bool mReceivedEos = false;
    bool mPendingEos = false;
    bool mPublishedFormat = false;
    int64_t mEosTimeUs = 0;
};

void AudioChannel::attach(const sp<OhAudioCodec>& codec) {
    std::lock_guard<std::mutex> lock(mLock);
    mCodec = codec;
}

void AudioChannel::setCrypto(const sp<ICrypto>& crypto) {
    std::lock_guard<std::mutex> lock(mLock);
    mCrypto = crypto != nullptr;
}

void AudioChannel::setDescrambler(const sp<IDescrambler>& descrambler) {
    std::lock_guard<std::mutex> lock(mLock);
    mDescrambler = descrambler != nullptr;
}

bool AudioChannel::hasCrypto() {
    std::lock_guard<std::mutex> lock(mLock);
    return mCrypto || mDescrambler;
}

bool AudioChannel::allocateBuffers(const sp<AMessage>& inputFormat,
                                   const sp<AMessage>& outputFormat, size_t inputCapacity) {
    std::array<Slot, kInputSlots> inputs;
    std::array<Slot, kOutputSlots> outputs;
    for (auto& slot : inputs) {
        slot.storage = new ABuffer(inputCapacity);
        if (slot.storage->capacity() != inputCapacity) return false;
        slot.buffer = new MediaCodecBuffer(inputFormat, slot.storage);
    }
    for (auto& slot : outputs) {
        slot.storage = new ABuffer(kMaxPcmBytes);
        if (slot.storage->capacity() != kMaxPcmBytes) return false;
        slot.buffer = new MediaCodecBuffer(outputFormat, slot.storage);
    }
    std::lock_guard<std::mutex> lock(mLock);
    mInputs = std::move(inputs);
    mOutputs = std::move(outputs);
    return true;
}

void AudioChannel::renewBuffers(const sp<AMessage>& inputFormat, const sp<AMessage>& outputFormat) {
    std::lock_guard<std::mutex> lock(mLock);
    // Legacy Java buffer arrays retain the native addresses across flush.
    // Replace the native wrappers so late messages still fail the ownership check.
    for (auto& slot : mInputs) {
        slot.buffer = new MediaCodecBuffer(inputFormat, slot.storage);
        slot.offered = false;
    }
    for (auto& slot : mOutputs) {
        slot.buffer = new MediaCodecBuffer(outputFormat, slot.storage);
        slot.offered = false;
    }
}

void AudioChannel::invalidate() {
    std::lock_guard<std::mutex> lock(mLock);
    mInputs = {};
    mOutputs = {};
}

void AudioChannel::offerInput(size_t index) {
    sp<MediaCodecBuffer> buffer;
    {
        std::lock_guard<std::mutex> lock(mLock);
        auto& slot = mInputs[index];
        slot.buffer->meta()->clear();
        slot.buffer->setRange(0, slot.buffer->capacity());
        slot.offered = true;
        buffer = slot.buffer;
    }
    mCallback->onInputBufferAvailable(index, buffer);
}

sp<MediaCodecBuffer> AudioChannel::takeOutput(size_t* index) {
    std::lock_guard<std::mutex> lock(mLock);
    for (size_t i = 0; i < mOutputs.size(); ++i) {
        auto& slot = mOutputs[i];
        if (!slot.offered && slot.buffer) {
            slot.offered = true;
            *index = i;
            return slot.buffer;
        }
    }
    return nullptr;
}

bool AudioChannel::isCurrentInput(size_t index, const sp<MediaCodecBuffer>& buffer) {
    std::lock_guard<std::mutex> lock(mLock);
    return index < mInputs.size() && mInputs[index].buffer == buffer && !mInputs[index].offered;
}

status_t AudioChannel::queueInputBuffer(const sp<MediaCodecBuffer>& buffer) {
    if (!buffer || buffer->size() > oh_audio::kMaxInputSize) return BAD_VALUE;
    sp<OhAudioCodec> codec;
    size_t index = 0;
    {
        std::lock_guard<std::mutex> lock(mLock);
        codec = mCodec.promote();
        if (!codec) return NO_INIT;
        while (index < mInputs.size() && mInputs[index].buffer != buffer) ++index;
        if (index == mInputs.size() || !mInputs[index].offered) return BAD_VALUE;
        mInputs[index].offered = false;
    }
    sp<AMessage> message = new AMessage(kInput, codec);
    message->setSize("index", index);
    message->setObject("buffer", buffer);
    return message->post();
}

status_t AudioChannel::discardBuffer(const sp<MediaCodecBuffer>& buffer) {
    if (!buffer) return BAD_VALUE;
    sp<OhAudioCodec> codec;
    bool output = false;
    {
        std::lock_guard<std::mutex> lock(mLock);
        codec = mCodec.promote();
        if (!codec) return NO_INIT;
        for (auto& slot : mOutputs) {
            if (slot.buffer == buffer && slot.offered) {
                slot.offered = false;
                output = true;
                break;
            }
        }
        if (!output) {
            for (auto& slot : mInputs) {
                if (slot.buffer == buffer && slot.offered) {
                    // MediaCodec returns input slots before flush/stop.  They
                    // stay retired until the next buffer generation.
                    slot.offered = false;
                    return OK;
                }
            }
            return BAD_VALUE;
        }
    }
    return (new AMessage(kOutputReleased, codec))->post();
}

void AudioChannel::getInputBufferArray(Vector<sp<MediaCodecBuffer>>* array) {
    std::lock_guard<std::mutex> lock(mLock);
    copyArray(array, mInputs);
}

void AudioChannel::getOutputBufferArray(Vector<sp<MediaCodecBuffer>>* array) {
    std::lock_guard<std::mutex> lock(mLock);
    copyArray(array, mOutputs);
}

void OhAudioCodec::allocate(const sp<AMessage>& message) {
    AString name;
    if (mState != State::Unallocated) {
        error(INVALID_OPERATION);
        return;
    }
    if (!message->findString("componentName", &name) ||
            (name != oh_audio::kAacName && name != oh_audio::kOpusName)) {
        error(NAME_NOT_FOUND);
        return;
    }
    mKind = name == oh_audio::kOpusName ? Kind::Opus : Kind::Aac;
    mState = State::Allocated;
    mCallback->onComponentAllocated(name.c_str());
}

void OhAudioCodec::configure(const sp<AMessage>& message) {
    if (mState != State::Allocated) {
        error(INVALID_OPERATION);
        return;
    }
    void* window = nullptr;
    sp<RefBase> surface;
    int32_t flags = 0, encoder = 0;
    message->findInt32("flags", &flags);
    message->findInt32("encoder", &encoder);
    if (encoder || (flags & (MediaCodec::CONFIGURE_FLAG_ENCODE |
                              MediaCodec::CONFIGURE_FLAG_USE_BLOCK_MODEL |
                              MediaCodec::CONFIGURE_FLAG_USE_CRYPTO_ASYNC |
                              MediaCodec::CONFIGURE_FLAG_DETACHED_SURFACE)) ||
            (message->findPointer("oh-native-window", &window) && window) ||
            (message->findObject("native-window", &surface) && surface) || mChannel->hasCrypto()) {
        error(ERROR_UNSUPPORTED);
        return;
    }
    AString mime;
    if (!message->findString("mime", &mime) ||
            mime != (mKind == Kind::Aac ? oh_audio::kAacMime : oh_audio::kOpusMime)) {
        error(BAD_VALUE);
        return;
    }

    oh_audio::Format format{mKind, 0, 0, false, {}};
    int32_t adts = 0;
    if (!message->findInt32("sample-rate", &format.sampleRate) && mKind == Kind::Opus) {
        format.sampleRate = oh_audio::kOpusSampleRate;
    }
    message->findInt32("channel-count", &format.channels);
    message->findInt32("is-adts", &adts);
    format.adts = adts != 0;
    size_t minCapacity = kMinInputCapacity;
    constexpr const char* configKeys[] = {"csd-0", "csd-1", "csd-2"};
    for (size_t i = 0; i < format.csd.size(); ++i) {
        sp<ABuffer> csd;
        if (!message->findBuffer(configKeys[i], &csd)) continue;
        if (!csd || csd->size() == 0 || csd->size() > oh_audio::kMaxCsdSize) {
            error(BAD_VALUE);
            return;
        }
        format.csd[i].assign(csd->data(), csd->data() + csd->size());
        minCapacity = std::max(minCapacity, csd->size());
    }

    int32_t inputCapacity = oh_audio::kMaxInputSize;
    message->findInt32("max-input-size", &inputCapacity);
    mInputCapacity = inputCapacity <= 0 ? oh_audio::kMaxInputSize
            : std::clamp(static_cast<size_t>(inputCapacity), minCapacity, oh_audio::kMaxInputSize);
    mDecoder = std::make_unique<oh_audio::Decoder>();
    const status_t status = statusFor(mDecoder->configure(format));
    if (status != OK) {
        error(status);
        return;
    }
    mInputFormat = message->dup();
    mInputFormat->setInt32("max-input-size", static_cast<int32_t>(mInputCapacity));
    mNextCsd = 0;
    mCollectingCsd = !format.adts && format.csd[0].empty();
    mPublishedFormat = false;
    setOutputFormat(mKind == Kind::Opus ? oh_audio::kOpusSampleRate : format.sampleRate,
                    format.channels);
    mState = State::Configured;
    mCallback->onComponentConfigured(mInputFormat, mOutputFormat);
}

void OhAudioCodec::setOutputFormat(int sampleRate, int channels) {
    sp<AMessage> format = new AMessage;
    format->setString("mime", "audio/raw");
    format->setInt32("pcm-encoding", kPcm16);
    format->setInt32("sample-rate", sampleRate);
    format->setInt32("channel-count", channels);
    mOutputFormat = format;
}

void OhAudioCodec::resetQueues() {
    mInputs.clear();
    mFrames.clear();
    mNextFrame = 0;
    mInputDecoded = false;
    mReceivedEos = false;
    mPendingEos = false;
}

void OhAudioCodec::start(bool resume) {
    if (mState == State::Running) return;
    const bool initialStart = mState == State::Configured && !resume;
    if (!initialStart && mState != State::Flushed) {
        error(INVALID_OPERATION);
        return;
    }
    if (initialStart && !mChannel->allocateBuffers(mInputFormat, mOutputFormat, mInputCapacity)) {
        error(NO_MEMORY);
        return;
    }
    mState = State::Running;
    if (initialStart) mCallback->onStartCompleted();
    for (size_t i = 0; i < kInputSlots; ++i) mChannel->offerInput(i);
}

void OhAudioCodec::stop(bool keep) {
    mChannel->invalidate();
    resetQueues();
    mDecoder.reset();
    mInputFormat.clear();
    mOutputFormat.clear();
    mState = keep ? State::Allocated : State::Unallocated;
    if (keep) mCallback->onStopCompleted();
    else mCallback->onReleaseCompleted();
}

void OhAudioCodec::flush() {
    if (mState == State::Flushed) {
        mCallback->onFlushCompleted();
        return;
    }
    if (mState != State::Running) {
        error(INVALID_OPERATION);
        return;
    }
    const status_t status = statusFor(mDecoder->flush());
    if (status != OK) {
        error(status);
        return;
    }
    mChannel->renewBuffers(mInputFormat, mOutputFormat);
    resetQueues();
    mState = State::Flushed;
    mCallback->onFlushCompleted();
}

void OhAudioCodec::error(status_t status) {
    mChannel->invalidate();
    resetQueues();
    mDecoder.reset();
    mState = State::Error;
    mCallback->onError(status, ACTION_CODE_FATAL);
}

bool OhAudioCodec::decodeInput() {
    const auto& input = mInputs.front().buffer;
    int32_t csd = 0, eos = 0, decodeOnly = 0;
    int64_t timeUs = 0;
    input->meta()->findInt32("csd", &csd);
    input->meta()->findInt32("eos", &eos);
    input->meta()->findInt32("decode-only", &decodeOnly);
    if (input->size() && !csd && !input->meta()->findInt64("timeUs", &timeUs)) {
        error(BAD_VALUE);
        return false;
    }
    if (eos) input->meta()->findInt64("timeUs", &timeUs);
    Result result = Result::Ok;
    if (csd) {
        if (mCollectingCsd) {
            const auto* data = input->data();
            const bool bundled = mKind == Kind::Opus && input->size() >= 8 &&
                    std::memcmp(data, "AOPUSHDR", 8) == 0;
            result = mDecoder->setCodecConfig(mNextCsd, data, input->size());
            if (result == Result::Ok) {
                ++mNextCsd;
                mCollectingCsd = mKind == Kind::Opus && !bundled && mNextCsd < 3;
            }
        }
    } else if (input->size()) {
        result = mDecoder->decode(input->data(), input->size(), timeUs, mFrames);
        if (result != Result::BadFormat) mCollectingCsd = false;
        if (decodeOnly) mFrames.clear();
        if (result == Result::BadPacket) {
            ALOGW("Ignoring malformed audio access unit");
            result = Result::Ok;
        }
    }
    if (result == Result::Ok && eos && mKind == Kind::Aac && mCollectingCsd) {
        result = Result::BadFormat;
    }
    if (result != Result::Ok) {
        error(statusFor(result));
        return false;
    }
    mPendingEos = eos != 0;
    mEosTimeUs = timeUs;
    mNextFrame = 0;
    mInputDecoded = true;
    return true;
}

bool OhAudioCodec::deliverFrame() {
    size_t slot = 0;
    sp<MediaCodecBuffer> buffer = mChannel->takeOutput(&slot);
    if (!buffer) return false;

    size_t size = 0;
    int64_t timeUs = mEosTimeUs;
    if (mNextFrame < mFrames.size()) {
        const auto& frame = mFrames[mNextFrame++];
        int32_t rate = 0, channels = 0;
        mOutputFormat->findInt32("sample-rate", &rate);
        mOutputFormat->findInt32("channel-count", &channels);
        if (!mPublishedFormat || rate != frame.sampleRate || channels != frame.channels) {
            setOutputFormat(frame.sampleRate, frame.channels);
            mPublishedFormat = true;
        }
        timeUs = frame.timeUs;
        size = frame.samples.size() * sizeof(int16_t);
        if (size > buffer->capacity()) {
            error(ERROR_MALFORMED);
            return false;
        }
        std::memcpy(buffer->base(), frame.samples.data(), size);
    }
    buffer->setFormat(mOutputFormat);
    buffer->setRange(0, size);
    buffer->meta()->clear();
    buffer->meta()->setInt64("timeUs", timeUs);
    const bool eos = mPendingEos && mNextFrame == mFrames.size();
    buffer->meta()->setInt32("flags", eos ? MediaCodec::BUFFER_FLAG_EOS : 0);
    mChannel->offerOutput(slot, buffer);
    if (eos) {
        mPendingEos = false;
        mReceivedEos = true;
        mCallback->onEos(OK);
    }
    return true;
}

void OhAudioCodec::pump() {
    while (mState == State::Running && !mReceivedEos && !mInputs.empty()) {
        if (!mInputDecoded && !decodeInput()) return;
        while (mNextFrame < mFrames.size() || mPendingEos) {
            if (!deliverFrame()) return;
        }
        const size_t index = mInputs.front().index;
        mInputs.pop_front();
        mFrames.clear();
        mInputDecoded = false;
        if (!mReceivedEos) mChannel->offerInput(index);
    }
}

void OhAudioCodec::onMessageReceived(const sp<AMessage>& message) {
    switch (message->what()) {
        case kAllocate: allocate(message); break;
        case kConfigure: configure(message); break;
        case kStart: start(false); break;
        case kResume: start(true); break;
        case kShutdown: {
            int32_t keep = 0;
            message->findInt32("keep", &keep);
            stop(keep != 0);
            break;
        }
        case kFlush: flush(); break;
        case kInput: {
            size_t index = 0;
            sp<RefBase> object;
            if (mState != State::Running || mReceivedEos ||
                    !message->findSize("index", &index) ||
                    !message->findObject("buffer", &object)) break;
            sp<MediaCodecBuffer> buffer = static_cast<MediaCodecBuffer*>(object.get());
            if (!mChannel->isCurrentInput(index, buffer)) break;
            mInputs.push_back({index, std::move(buffer)});
            pump();
            break;
        }
        case kOutputReleased: pump(); break;
        default: ALOGW("Unexpected audio codec message: %#x", message->what()); break;
    }
}

}  // namespace

sp<CodecBase> CreateOhAudioCodec() {
    sp<OhAudioCodec> codec = new OhAudioCodec;
    codec->attach(codec);
    return codec;
}

}  // namespace android
