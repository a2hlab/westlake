/*
 * oh_audio_record.cpp — see oh_audio_record.h.
 */
#include "oh_audio_record.h"

#undef LOG_TAG
#define LOG_TAG "OH_AudioRecord"
#include "oh_adapter_log.h"

#include <limits.h>
#include <linux/futex.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

#include <algorithm>
#include <chrono>
#include <new>
#include <vector>

#include <binder/MemoryBase.h>
#include <binder/MemoryHeapBase.h>
#include <private/media/AudioTrackShared.h>

extern "C" unsigned roundup(unsigned v);

namespace adapter {
namespace audio {

using ::android::binder::Status;
using ::android::sp;

namespace {

int32_t OhFormatFor(audio_format_t f) {
    switch (f) {
        case AUDIO_FORMAT_PCM_8_BIT:         return 0;
        case AUDIO_FORMAT_PCM_16_BIT:        return 1;
        case AUDIO_FORMAT_PCM_24_BIT_PACKED: return 2;
        case AUDIO_FORMAT_PCM_32_BIT:        return 3;
        case AUDIO_FORMAT_PCM_FLOAT:         return 4;
        default:                             return -1;
    }
}

}  // namespace

sp<OhAudioRecord> OhAudioRecord::Create(const Config& cfg) {
    sp<OhAudioRecord> rec = new OhAudioRecord(cfg);
    if (!rec->init()) {
        return nullptr;
    }
    return rec;
}

OhAudioRecord::OhAudioRecord(const Config& cfg) : mCfg(cfg) {}

OhAudioRecord::~OhAudioRecord() {
    OhCapturer* capToStop = nullptr;
    {
        std::lock_guard<std::mutex> l(mLock);
        mThreadExit = true;
        if (mState == ACTIVE) {
            capToStop = mCapturer.get();
        }
        mState = RELEASED;
    }
    if (capToStop != nullptr) {
        (void)capToStop->Stop();
    }
    mCv.notify_all();
    wakeClientFutex();
    if (mThread.joinable()) {
        mThread.join();
    }
    teardownCapturer();
    mProxy.clear();
    if (mCblk != nullptr) {
        mCblk->~audio_track_cblk_t();
        mCblk = nullptr;
    }
    LOGI("[%{public}s] destroyed", mCfg.tag.c_str());
}

bool OhAudioRecord::init() {
    mFrameSize = audio_bytes_per_frame(mCfg.channelCount, mCfg.format);
    if (mFrameSize == 0 || mCfg.frameCount == 0) {
        LOGW("[%{public}s] init: invalid layout ch=%{public}u fmt=%{public}#x frames=%{public}zu",
             mCfg.tag.c_str(), mCfg.channelCount, mCfg.format, mCfg.frameCount);
        return false;
    }
    const size_t ringBytes =
        static_cast<size_t>(roundup(static_cast<unsigned>(mCfg.frameCount))) * mFrameSize;
    const size_t totalSize = sizeof(::android::audio_track_cblk_t) + ringBytes;

    sp<::android::MemoryHeapBase> heap = new ::android::MemoryHeapBase(totalSize, 0, "OhAudioRecord");
    if (heap->getBase() == MAP_FAILED || heap->getBase() == nullptr) {
        LOGW("[%{public}s] init: ashmem %{public}zu B failed", mCfg.tag.c_str(), totalSize);
        return false;
    }
    mCblkMemory = new ::android::MemoryBase(heap, 0, totalSize);
    mCblk = static_cast<::android::audio_track_cblk_t*>(mCblkMemory->unsecurePointer());
    if (mCblk == nullptr) {
        return false;
    }
    new (mCblk) ::android::audio_track_cblk_t();
    mBuffers = reinterpret_cast<char*>(mCblk) + sizeof(::android::audio_track_cblk_t);
    ::memset(mBuffers, 0, ringBytes);
    mProxy = new ::android::AudioRecordServerProxy(
        mCblk, mBuffers, mCfg.frameCount, mFrameSize, false /*clientInServer*/);

    mThread = std::thread([this] { producerLoop(); });
    LOGI("[%{public}s] created: rate=%{public}u fmt=%{public}#x ch=%{public}u frames=%{public}zu (%{public}zu B/frame) port=%{public}d session=%{public}d",
         mCfg.tag.c_str(), mCfg.sampleRate, mCfg.format, mCfg.channelCount, mCfg.frameCount,
         mFrameSize, mCfg.portId, mCfg.sessionId);
    return true;
}

bool OhAudioRecord::ensureCapturerLocked() {
    if (mCapturer != nullptr) return true;
    OhCapturerParams p;
    p.sampleRate = static_cast<int32_t>(mCfg.sampleRate);
    p.channels = static_cast<int32_t>(mCfg.channelCount);
    p.format = OhFormatFor(mCfg.format);
    p.sourceType = mCfg.ohSourceType;
    if (p.format < 0) {
        LOGW("[%{public}s] format %{public}#x has no OH sample format", mCfg.tag.c_str(), mCfg.format);
        return false;
    }
    mCapturer = OhCapturer::Create(p);
    if (mCapturer == nullptr) {
        return false;
    }
    mOhSpanBytes = mCapturer->GetBufferSize();
    if (mOhSpanBytes == 0) {
        const size_t fallbackFrames = (static_cast<size_t>(mCfg.sampleRate) * 20u + 999u) / 1000u;
        mOhSpanBytes = (fallbackFrames > 0 ? fallbackFrames : 320u) * mFrameSize;
    }
    LOGI("[%{public}s] OH capturer stream=%{public}u span=%{public}zu B",
         mCfg.tag.c_str(), mCapturer->GetStreamId(), mOhSpanBytes);
    return true;
}

void OhAudioRecord::teardownCapturer() {
    std::unique_ptr<OhCapturer> c;
    {
        std::lock_guard<std::mutex> l(mLock);
        c = std::move(mCapturer);
    }
    if (c != nullptr) {
        c->Release();
    }
}

void OhAudioRecord::wakeClientFutex() {
    if (mCblk == nullptr) return;
    const int32_t old = __atomic_fetch_or(
        &mCblk->mFutex, static_cast<int32_t>(::android::CBLK_FUTEX_WAKE), __ATOMIC_SEQ_CST);
    if (!(old & ::android::CBLK_FUTEX_WAKE)) {
        (void)syscall(__NR_futex, const_cast<int32_t*>(&mCblk->mFutex), FUTEX_WAKE, INT_MAX);
    }
}

Status OhAudioRecord::start(int32_t /*event*/, int32_t /*triggerSession*/) {
    std::lock_guard<std::mutex> l(mLock);
    if (mState == RELEASED) {
        return Status::fromStatusT(::android::INVALID_OPERATION);
    }
    if (mState == ACTIVE) {
        return Status::ok();
    }
    if (!ensureCapturerLocked()) {
        LOGW("[%{public}s] start: OH capturer unavailable", mCfg.tag.c_str());
        return Status::fromStatusT(::android::PERMISSION_DENIED);
    }
    if (mCblk != nullptr) {
        __atomic_fetch_and(&mCblk->mFlags, static_cast<int32_t>(~CBLK_INVALID),
                           __ATOMIC_SEQ_CST);
    }
    if (!mCapturer->Start()) {
        LOGW("[%{public}s] start: OH StartAudioStream failed", mCfg.tag.c_str());
        if (mCblk != nullptr) {
            __atomic_fetch_or(&mCblk->mFlags, static_cast<int32_t>(CBLK_INVALID),
                              __ATOMIC_SEQ_CST);
            wakeClientFutex();
        }
        return Status::fromStatusT(::android::PERMISSION_DENIED);
    }
    mState = ACTIVE;
    mCv.notify_all();
    LOGI("[%{public}s] started", mCfg.tag.c_str());
    return Status::ok();
}

Status OhAudioRecord::stop() {
    {
        std::lock_guard<std::mutex> l(mLock);
        if (mState == ACTIVE) {
            mState = STOPPED;
            if (mCapturer != nullptr) {
                (void)mCapturer->Stop();
            }
        }
    }
    mCv.notify_all();
    wakeClientFutex();
    LOGI("[%{public}s] stopped", mCfg.tag.c_str());
    return Status::ok();
}

Status OhAudioRecord::getActiveMicrophones(
    ::std::vector<::android::media::MicrophoneInfoFw>* activeMicrophones) {
    if (activeMicrophones != nullptr) {
        activeMicrophones->clear();
    }
    return Status::ok();
}

Status OhAudioRecord::setPreferredMicrophoneDirection(int32_t /*direction*/) {
    return Status::ok();
}

Status OhAudioRecord::setPreferredMicrophoneFieldDimension(float /*zoom*/) {
    return Status::ok();
}

Status OhAudioRecord::shareAudioHistory(const ::std::string& /*sharedAudioPackageName*/,
                                        int64_t /*sharedAudioStartMs*/) {
    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION,
                                     "audio record adapter: shareAudioHistory unsupported");
}

Status OhAudioRecord::setParameters(const ::std::string& /*keyValuePairs*/) {
    return Status::ok();
}

void OhAudioRecord::producerLoop() {
    prctl(PR_SET_NAME, "OhAudioRec", 0, 0, 0);
    std::vector<uint8_t> chunk;

    while (true) {
        OhCapturer* cap = nullptr;
        size_t spanBytes = 0;
        {
            std::unique_lock<std::mutex> l(mLock);
            mCv.wait(l, [this] { return mThreadExit || mState == ACTIVE; });
            if (mThreadExit) break;
            cap = mCapturer.get();
            spanBytes = mOhSpanBytes;
        }
        if (cap == nullptr || spanBytes == 0) {
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
            continue;
        }
        if (chunk.size() < spanBytes) {
            chunk.resize(spanBytes);
        }
        // Non-blocking read from OH SA 3001 audio capturer so stop() and
        // ~OhAudioRecord() teardown can never deadlock inside CapturerInClient::Read.
        const int32_t nBytes = cap->Read(chunk.data(), spanBytes, false /*blocking*/);
        if (nBytes <= 0) {
            std::unique_lock<std::mutex> l(mLock);
            if (mThreadExit) break;
            if (mState != ACTIVE) continue;
            mCv.wait_for(l, std::chrono::milliseconds(5),
                         [this] { return mThreadExit || mState != ACTIVE; });
            continue;
        }

        const size_t totalFrames = static_cast<size_t>(nBytes) / mFrameSize;
        size_t pushedFrames = 0;
        while (pushedFrames < totalFrames) {
            {
                std::lock_guard<std::mutex> l(mLock);
                if (mThreadExit || mState != ACTIVE) break;
            }
            ::android::ServerProxy::Buffer buf;
            buf.mFrameCount = totalFrames - pushedFrames;
            buf.mRaw = nullptr;
            if (mProxy->obtainBuffer(&buf) != ::android::NO_ERROR ||
                buf.mFrameCount == 0 || buf.mRaw == nullptr) {
                // Client ring is momentarily full — wake client and drop tail or retry briefly.
                wakeClientFutex();
                std::this_thread::sleep_for(std::chrono::milliseconds(2));
                continue;
            }
            const size_t n = buf.mFrameCount;
            ::memcpy(buf.mRaw, chunk.data() + pushedFrames * mFrameSize, n * mFrameSize);
            mProxy->releaseBuffer(&buf);
            pushedFrames += n;
            wakeClientFutex();
        }
    }
}

}  // namespace audio
}  // namespace adapter
