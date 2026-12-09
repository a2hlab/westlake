/*
 * oh_audio_track.cpp — see oh_audio_track.h.
 * Design: doc/design/sub-service/audio_adapter_design_v2.html 5.2.
 */
#include "oh_audio_track.h"

// Log macros come from oh_adapter_log.h alone: a direct hilog/log.h include here
// would expand OH log_c.h before its Bionic <syslog.h> guard (LOG_DEBUG /
// LOG_INFO clash), and this file uses no HiLog C++ API (2026-11-05).
#undef LOG_TAG
#define LOG_TAG "OH_AudioTrack"
#include "oh_adapter_log.h"

#include <inttypes.h>
#include <limits.h>
#include <linux/futex.h>
#include <pthread.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#include <chrono>
#include <limits>
#include <math.h>
#include <new>
#include <sys/mman.h>
#include <vector>

#include <audio_utils/minifloat.h>
#include <binder/MemoryBase.h>
#include <binder/MemoryHeapBase.h>
#include <media/AudioTimestamp.h>
#include <media/ShmemCompat.h>
#include <private/media/AudioTrackShared.h>

#include "oh_audio_port.h"

// roundup() as in AOSP system/media/audio_utils/roundup.c (next power of two, 1 for 0):
// the vendored AudioTrackShared.cpp calls it and libaudioutils.so stays outside the
// bridge DT_NEEDED whitelist.
extern "C" unsigned roundup(unsigned v) {
    if (v == 0) v = 1;
    const int lz = __builtin_clz(static_cast<int>(v));
    unsigned rounded = static_cast<unsigned>(0x80000000u) >> lz;
    if (rounded < v) rounded <<= 1;
    return rounded;
}

namespace adapter {
namespace audio {

using ::android::binder::Status;
using ::android::sp;

namespace {

int64_t NowNs() {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

// AOSP audio_format_t -> OH AudioSampleFormat (U8=0 S16LE=1 S24LE=2 S32LE=3 F32LE=4)
int32_t OhFormatFor(audio_format_t f) {
    switch (f) {
        case AUDIO_FORMAT_PCM_8_BIT:          return 0;
        case AUDIO_FORMAT_PCM_16_BIT:         return 1;
        case AUDIO_FORMAT_PCM_24_BIT_PACKED:  return 2;
        case AUDIO_FORMAT_PCM_32_BIT:         return 3;
        case AUDIO_FORMAT_PCM_FLOAT:          return 4;
        default:                              return -1;
    }
}

// float_from_gain() as in AOSP system/media/audio_utils/minifloat.c (3-bit exponent,
// 13-bit mantissa, excess-6): inlined because the bridge's DT_NEEDED whitelist
// does not carry libaudioutils.so and this is the only symbol we need from it.
float GainFromMinifloat(gain_minifloat_t a) {
    constexpr int kExponentBits = 3, kExponentMax = (1 << kExponentBits) - 1, kExcess = (1 << kExponentBits) - 2;
    constexpr int kMantissaBits = 13, kMantissaMax = (1 << kMantissaBits) - 1, kHiddenBit = 1 << kMantissaBits;
    constexpr float kOneFloat = static_cast<float>(1 << (kMantissaBits + 1));
    const int mantissa = a & kMantissaMax;
    const int exponent = (a >> kMantissaBits) & kExponentMax;
    return ldexpf((exponent > 0 ? (kHiddenBit | mantissa) : (mantissa << 1)) / kOneFloat, exponent - kExcess);
}

Status Unsupported(const char* what) {
    LOGW("%{public}s: not bridged (audio_adapter_design_v2 5.2, honest 规范报错)", what);
    return Status::fromExceptionCode(Status::EX_UNSUPPORTED_OPERATION, what);
}

}  // namespace

// Set by audio_service_jni.cpp when the Java side registers; forwards OH
// interrupts to AudioServiceAdapter.onOhInterrupt(forceType, hint, portId).
void (*g_ohAudioInterruptSink)(int32_t forceType, int32_t hint, int32_t portId) = nullptr;

void OhAudioTrack::onOhInterrupt(int32_t forceType, int32_t hint, int32_t portId) {
    if (g_ohAudioInterruptSink != nullptr) {
        g_ohAudioInterruptSink(forceType, hint, portId);
    } else {
        LOGW("OH interrupt force=%{public}d hint=%{public}d on port %{public}d: no Java sink registered",
             forceType, hint, portId);
    }
}

sp<OhAudioTrack> OhAudioTrack::Create(const Config& cfg) {
    sp<OhAudioTrack> t = new OhAudioTrack(cfg);
    if (!t->init()) {
        return nullptr;
    }
    return t;
}

OhAudioTrack::OhAudioTrack(const Config& cfg) : mCfg(cfg) {}

OhAudioTrack::~OhAudioTrack() {
    {
        std::lock_guard<std::mutex> l(mLock);
        mThreadExit = true;
        mState = RELEASED;
        {
            std::lock_guard<std::mutex> ql(mSink.mu);
            mSink.exitReq = true;
            mSink.queue.clear();
            mSink.queuedFrames = 0;
            mSink.drainStopReq = false;
            mSink.drainCancelled = true;
            ++mSink.runGen;
        }
    }
    mSink.cv.notify_all();
    mCv.notify_all();
    if (mThread.joinable()) {
        // Pacer sets mSink.exitReq and joins the async writer before returning,
        // so mRenderer stays alive for any in-flight OH Write/Drain call.
        mThread.join();
    }
    teardownRenderer();
    mProxy.clear();
    if (mCblk != nullptr) {
        mCblk->~audio_track_cblk_t();
        mCblk = nullptr;
    }
    LOGI("[%{public}s] destroyed", mCfg.tag.c_str());
}

bool OhAudioTrack::init() {
    mFrameSize = audio_bytes_per_frame(mCfg.channelCount, mCfg.format);
    if (mFrameSize == 0) {
        LOGW("[%{public}s] init: unsupported frame layout ch=%{public}u fmt=%{public}#x",
             mCfg.tag.c_str(), mCfg.channelCount, mCfg.format);
        return false;
    }
    size_t size = sizeof(::android::audio_track_cblk_t);
    size_t ringBytes = 0;
    if (!mCfg.isStatic) {
        // AudioFlinger TrackBase: the streaming ring is roundup(frameCount) frames
        // because both proxies index it modulo the power of two
        // (AudioTrackShared.cpp: rear &= mFrameCountP2 - 1) — a ring of exactly
        // frameCount frames lets the client memcpy run off the mapping (SEGV_ACCERR
        // at the page after it, HelloWorld 2026-09-18 17:20).
        ringBytes = static_cast<size_t>(roundup(static_cast<unsigned>(mCfg.frameCount))) * mFrameSize;
        size += ringBytes;
    }
    sp<::android::MemoryHeapBase> heap = new ::android::MemoryHeapBase(size, 0, "OhAudioTrack");
    if (heap->getBase() == MAP_FAILED || heap->getBase() == nullptr) {
        LOGW("[%{public}s] init: ashmem %{public}zu B failed", mCfg.tag.c_str(), size);
        return false;
    }
    mCblkMemory = new ::android::MemoryBase(heap, 0, size);
    mCblk = static_cast<::android::audio_track_cblk_t*>(mCblkMemory->unsecurePointer());
    if (mCblk == nullptr) {
        return false;
    }
    new (mCblk) ::android::audio_track_cblk_t();
    if (mCfg.isStatic) {
        if (mCfg.sharedBuffer == nullptr || mCfg.sharedBuffer->unsecurePointer() == nullptr) {
            LOGW("[%{public}s] init: static track without a shared buffer", mCfg.tag.c_str());
            return false;
        }
        mBuffers = mCfg.sharedBuffer->unsecurePointer();
        mCfg.frameCount = mCfg.sharedBuffer->size() / mFrameSize;
        mCblk->mFlags = CBLK_FORCEREADY;   // AudioFlinger does the same for static tracks
        mProxy = new ::android::StaticAudioTrackServerProxy(mCblk, mBuffers, mCfg.frameCount,
                                                           mFrameSize, mCfg.sampleRate);
    } else {
        mBuffers = reinterpret_cast<char*>(mCblk) + sizeof(::android::audio_track_cblk_t);
        memset(mBuffers, 0, ringBytes);
        mProxy = new ::android::AudioTrackServerProxy(mCblk, mBuffers, mCfg.frameCount, mFrameSize,
                                                     false /*clientInServer*/, mCfg.sampleRate);
    }
    mThread = std::thread([this] { consumerLoop(); });
    LOGI("[%{public}s] created: rate=%{public}u fmt=%{public}#x ch=%{public}u frames=%{public}zu (%{public}zu B/frame) %{public}s port=%{public}d session=%{public}d",
         mCfg.tag.c_str(), mCfg.sampleRate, mCfg.format, mCfg.channelCount, mCfg.frameCount, mFrameSize,
         mCfg.isStatic ? "static" : "streaming", mCfg.portId, mCfg.sessionId);
    return true;
}

// Called with mLock held.
bool OhAudioTrack::ensureRendererLocked() {
    if (mRenderer != nullptr) return true;
    OhRendererParams p;
    p.sampleRate = static_cast<int32_t>(mCfg.sampleRate);
    p.channels = static_cast<int32_t>(mCfg.channelCount);
    p.format = OhFormatFor(mCfg.format);
    p.usage = mCfg.ohUsage;
    p.contentType = mCfg.ohContentType;
    if (p.format < 0) {
        LOGW("[%{public}s] format %{public}#x has no OH sample format", mCfg.tag.c_str(), mCfg.format);
        return false;
    }
    const int32_t portId = mCfg.portId;
    mRenderer = OhRenderer::Create(p, [portId](int32_t force, int32_t hint) {
        OhAudioTrack::onOhInterrupt(force, hint, portId);
    });
    if (mRenderer == nullptr) {
        return false;
    }
    mOhSpanBytes = mRenderer->GetBufferSize();
    if (mOhSpanBytes == 0) {
        // 20 ms fallback scaled to track sample rate (960 @ 48 kHz, 882 @ 44.1 kHz).
        const size_t fallbackFrames = (static_cast<size_t>(mCfg.sampleRate) * 20u + 999u) / 1000u;
        mOhSpanBytes = (fallbackFrames > 0 ? fallbackFrames : 960u) * mFrameSize;
    }
    uint64_t us = 0;
    if (mRenderer->GetLatencyUs(&us)) mLatencyUs = us;
    mFramesWrittenToOh = 0;
    {
        std::lock_guard<std::mutex> ql(mSink.mu);
        mSink.framesWritten = 0;
        mSink.queuedFrames = 0;
        mSink.inFlightFrames = 0;
    }
    LOGI("[%{public}s] OH renderer stream=%{public}u span=%{public}zu B latency=%{public}" PRIu64 " us",
         mCfg.tag.c_str(), mRenderer->GetStreamId(), mOhSpanBytes, mLatencyUs);
    return true;
}

void OhAudioTrack::teardownRenderer() {
    std::unique_ptr<OhRenderer> r;
    {
        std::lock_guard<std::mutex> l(mLock);
        r = std::move(mRenderer);
    }
    if (r != nullptr) {
        r->Release();
    }
}

void OhAudioTrack::publishTimestamp(int64_t framesReleased, uint64_t framesWrittenToOh,
                                    uint64_t pendingInSink, bool haveSinkPos,
                                    uint64_t sinkFrames, int64_t sinkTime) {
    ::android::ExtendedTimestamp ts;
    const int64_t now = NowNs();
    ts.mPosition[::android::ExtendedTimestamp::LOCATION_SERVER] = framesReleased;
    ts.mTimeNs[::android::ExtendedTimestamp::LOCATION_SERVER] = now;
    if (haveSinkPos) {
        // Frames still queued between this track and the OH sink: what we pushed
        // to OH minus what OH consumed, plus frames buffered in our async queue.
        const int64_t ohQueued = static_cast<int64_t>(framesWrittenToOh) - static_cast<int64_t>(sinkFrames);
        const int64_t totalQueued = (ohQueued > 0 ? ohQueued : 0) + static_cast<int64_t>(pendingInSink);
        int64_t kernelPos = framesReleased - totalQueued;
        if (kernelPos < 0) kernelPos = 0;
        ts.mPosition[::android::ExtendedTimestamp::LOCATION_KERNEL] = kernelPos;
        ts.mTimeNs[::android::ExtendedTimestamp::LOCATION_KERNEL] = sinkTime != 0 ? sinkTime : now;
    }
    mProxy->setTimestamp(ts);
}

void* OhAudioTrack::sinkWriterEntry(void* arg) {
    static_cast<OhAudioTrack*>(arg)->sinkWriterLoop();
    return nullptr;
}

void OhAudioTrack::sinkWriterLoop() {
    prctl(PR_SET_NAME, "OhAudioSink", 0, 0, 0);
    (void)setpriority(PRIO_PROCESS, 0, -19);

    while (true) {
        std::vector<uint8_t> chunk;
        OhRenderer* r = nullptr;
        bool doVol = false;
        float vol = 1.0f;
        bool doDrainStop = false;
        size_t fsize = 4;
        uint64_t myGen = 0;

        {
            std::unique_lock<std::mutex> ql(mSink.mu);
            mSink.cv.wait(ql, [this] {
                return mSink.exitReq || mSink.hasPendingVol || !mSink.queue.empty() || mSink.drainStopReq;
            });
            if (mSink.exitReq) break;
            r = mSink.renderer;
            fsize = mSink.frameSize;
            myGen = mSink.runGen;
            if (mSink.hasPendingVol) {
                doVol = true;
                vol = mSink.pendingVol;
                mSink.hasPendingVol = false;
            } else if (!mSink.queue.empty()) {
                chunk = std::move(mSink.queue.front());
                mSink.queue.pop_front();
                const size_t chunkFrames = (fsize > 0) ? (chunk.size() / fsize) : 0;
                mSink.queuedFrames = (mSink.queuedFrames >= chunkFrames) ? (mSink.queuedFrames - chunkFrames) : 0;
                mSink.inFlightFrames = chunkFrames;
            } else if (mSink.drainStopReq) {
                doDrainStop = true;
                mSink.drainStopReq = false;
            }
        }

        if (doVol) {
            if (r != nullptr) (void)r->SetVolume(vol);
            std::lock_guard<std::mutex> ql(mSink.mu);
            mSink.cv.notify_all();
            continue;
        }

        if (!chunk.empty()) {
            const int32_t wrote = (r != nullptr) ? r->Write(chunk.data(), chunk.size()) : -1;
            std::lock_guard<std::mutex> ql(mSink.mu);
            mSink.inFlightFrames = 0;
            if (wrote > 0 && fsize > 0) {
                mSink.framesWritten += static_cast<uint64_t>(wrote) / fsize;
            } else if (wrote < 0 && mSink.runGen == myGen) {
                LOGW("[%{public}s] OH Write failed rc=%{public}d, stopping", mCfg.tag.c_str(), wrote);
                mSink.writeFailed = true;
                mSink.queue.clear();
                mSink.queuedFrames = 0;
            }
            mSink.cv.notify_all();
            continue;
        }

        if (doDrainStop) {
            if (r != nullptr) {
                (void)r->Drain();
                bool stillValid = false;
                {
                    std::lock_guard<std::mutex> ql(mSink.mu);
                    stillValid = !mSink.exitReq && !mSink.drainCancelled && (mSink.runGen == myGen);
                }
                if (stillValid) {
                    (void)r->Stop();
                }
            }
            std::lock_guard<std::mutex> ql(mSink.mu);
            if (mSink.runGen == myGen && !mSink.drainCancelled) {
                mSink.drainedDone = true;
            }
            mSink.cv.notify_all();
        }
    }
}

void OhAudioTrack::consumerLoop() {
    prctl(PR_SET_NAME, "OhAudioConsumer", 0, 0, 0);
    (void)setpriority(PRIO_PROCESS, 0, -19);

    {
        std::lock_guard<std::mutex> ql(mSink.mu);
        mSink.frameSize = mFrameSize > 0 ? mFrameSize : 4;
    }
    pthread_t writerTid{};
    const bool writerStarted = (pthread_create(&writerTid, nullptr, &OhAudioTrack::sinkWriterEntry, this) == 0);
    if (!writerStarted) {
        LOGW("[%{public}s] OhAudioSink pthread_create failed; falling back to inline OH write",
             mCfg.tag.c_str());
    }

    ::android::AudioTrackServerProxy* proxy = mProxy.get();
    std::vector<uint8_t> stageBuf;
    uint32_t cycles = 0;
    bool clockRunning = false;
    uint64_t seenStartGen = 0;
    int64_t nextTickNs = 0;

    while (true) {
        std::unique_lock<std::mutex> l(mLock);
        if (mState != ACTIVE && mState != STOPPING && !mThreadExit) {
            if (clockRunning) {
                clockRunning = false;
                std::lock_guard<std::mutex> ql(mSink.mu);
                mSink.queue.clear();
                mSink.queuedFrames = 0;
                mSink.drainStopReq = false;
            }
            mCv.wait(l, [this] { return mThreadExit || mState == ACTIVE || mState == STOPPING; });
        }
        if (mThreadExit) break;
        if (mRenderer == nullptr) {   // start() failed to create it
            mState = STOPPED;
            clockRunning = false;
            continue;
        }

        uint32_t sampleRate = mCfg.sampleRate;
        if (sampleRate < 8000 || sampleRate > 384000) sampleRate = 48000;
        const size_t spanFrames = (mFrameSize > 0 && mOhSpanBytes >= mFrameSize)
                                      ? (mOhSpanBytes / mFrameSize)
                                      : 960;
        const size_t spanBytes = spanFrames * mFrameSize;
        int64_t spanNs = (static_cast<int64_t>(spanFrames) * 1000000000LL) /
                         static_cast<int64_t>(sampleRate);
        if (spanNs < 4000000LL) spanNs = 4000000LL;
        if (spanNs > 40000000LL) spanNs = 40000000LL;
        if (stageBuf.size() < spanBytes) stageBuf.resize(spanBytes);

        if (!clockRunning || seenStartGen != mStartGen) {
            {
                std::lock_guard<std::mutex> ql(mSink.mu);
                mSink.renderer = mRenderer.get();
                mSink.frameSize = mFrameSize > 0 ? mFrameSize : 4;
                mSink.writeFailed = false;
                mSink.drainedDone = false;
                mSink.drainStopReq = false;
                mSink.drainCancelled = false;
                mSink.queue.clear();
                mSink.queuedFrames = 0;
                ++mSink.runGen;
            }
            nextTickNs = NowNs() + spanNs;
            clockRunning = true;
            seenStartGen = mStartGen;
        }

        // Check async writer errors & sync frame counter.
        {
            std::lock_guard<std::mutex> ql(mSink.mu);
            mFramesWrittenToOh = mSink.framesWritten;
            if (mSink.writeFailed) {
                if (mState == STOPPING) proxy->setDrained(true);
                mState = STOPPED;
                clockRunning = false;
                continue;
            }
        }

        // Wait until next exact monotonic 20 ms metronome tick (waking immediately on pause/stop/exit/restart).
        const int64_t nowBeforeWait = NowNs();
        if (nextTickNs > nowBeforeWait) {
            mCv.wait_for(l, std::chrono::nanoseconds(nextTickNs - nowBeforeWait), [this, seenStartGen] {
                return mThreadExit || (mState != ACTIVE && mState != STOPPING) || seenStartGen != mStartGen;
            });
            if (mThreadExit) break;
            if (mState != ACTIVE && mState != STOPPING) continue;
            if (seenStartGen != mStartGen) continue;
        }
        nextTickNs += spanNs;
        const int64_t nowAfterWait = NowNs();
        if (nowAfterWait - nextTickNs > 3 * spanNs) {
            nextTickNs = nowAfterWait + spanNs;
        }

        size_t copiedFrames = 0;
        auto pullAvailable = [&]() {
            while (copiedFrames < spanFrames) {
                ::android::ServerProxy::Buffer buf;
                buf.mFrameCount = spanFrames - copiedFrames;
                buf.mRaw = nullptr;
                if (proxy->obtainBuffer(&buf) != ::android::NO_ERROR ||
                    buf.mFrameCount == 0 || buf.mRaw == nullptr) {
                    break;
                }
                const size_t n = buf.mFrameCount;
                memcpy(stageBuf.data() + copiedFrames * mFrameSize, buf.mRaw, n * mFrameSize);
                proxy->releaseBuffer(&buf);
                copiedFrames += n;
            }
        };

        pullAvailable();

        // Short bounded grace wait (max 4 ms) if producer is mid-write on this 20 ms tick.
        if (copiedFrames < spanFrames && mState == ACTIVE && !mCfg.isStatic) {
            if (mCblk != nullptr) {
                const int32_t old = __atomic_fetch_or(&mCblk->mFutex, static_cast<int32_t>(::android::CBLK_FUTEX_WAKE), __ATOMIC_SEQ_CST);
                if (!(old & ::android::CBLK_FUTEX_WAKE)) {
                    (void)syscall(__NR_futex, const_cast<int32_t*>(&mCblk->mFutex), FUTEX_WAKE, INT_MAX);
                }
            }
            const int64_t graceDeadline = NowNs() + 4000000LL;
            while (copiedFrames < spanFrames && mState == ACTIVE && !mThreadExit && seenStartGen == mStartGen) {
                const int64_t rem = graceDeadline - NowNs();
                if (rem <= 0) break;
                const int64_t step = rem < 500000LL ? rem : 500000LL;
                mCv.wait_for(l, std::chrono::nanoseconds(step),
                             [this, seenStartGen] { return mThreadExit || mState != ACTIVE || seenStartGen != mStartGen; });
                if (mThreadExit || mState == PAUSED || mState == STOPPED || mState == RELEASED || seenStartGen != mStartGen) {
                    break;
                }
                pullAvailable();
            }
            if (mThreadExit) break;
            if (mState == PAUSED || mState == STOPPED || mState == RELEASED || seenStartGen != mStartGen) continue;
        }

        const bool stopping = (mState == STOPPING);
        if (copiedFrames > 0) {
            proxy->tallyUnderrunFrames(0);
            const size_t bytes = copiedFrames * mFrameSize;
            if (writerStarted) {
                std::lock_guard<std::mutex> ql(mSink.mu);
                while (mSink.queue.size() >= AsyncSinkState::kMaxQueuedChunks) {
                    const size_t droppedFrames = (mFrameSize > 0) ? (mSink.queue.front().size() / mFrameSize) : 0;
                    mSink.queuedFrames = (mSink.queuedFrames >= droppedFrames) ? (mSink.queuedFrames - droppedFrames) : 0;
                    mSink.queue.pop_front();
                }
                mSink.queue.emplace_back(stageBuf.data(), stageBuf.data() + bytes);
                mSink.queuedFrames += copiedFrames;
                mSink.cv.notify_one();
            } else {
                OhRenderer* r = mRenderer.get();
                l.unlock();
                const int32_t wrote = r->Write(stageBuf.data(), bytes);
                l.lock();
                if (wrote > 0 && mFrameSize > 0) {
                    std::lock_guard<std::mutex> ql(mSink.mu);
                    mSink.framesWritten += static_cast<uint64_t>(wrote) / mFrameSize;
                    mFramesWrittenToOh = mSink.framesWritten;
                } else if (wrote < 0) {
                    LOGW("[%{public}s] OH Write failed rc=%{public}d, stopping", mCfg.tag.c_str(), wrote);
                    mState = STOPPED;
                    clockRunning = false;
                    continue;
                }
            }
        } else if (stopping) {
            // Ring drained: play out queued PCM and what the sink still holds, then stop (AudioTrack.stop()).
            if (writerStarted) {
                uint64_t drainGen = 0;
                {
                    std::lock_guard<std::mutex> ql(mSink.mu);
                    mSink.drainedDone = false;
                    mSink.drainCancelled = false;
                    mSink.drainStopReq = true;
                    drainGen = mSink.runGen;
                }
                mSink.cv.notify_all();
                l.unlock();
                {
                    std::unique_lock<std::mutex> ql(mSink.mu);
                    mSink.cv.wait_for(ql, std::chrono::milliseconds(1500), [this, drainGen] {
                        return mSink.drainedDone || mSink.drainCancelled || mSink.exitReq ||
                               mSink.writeFailed || mSink.runGen != drainGen;
                    });
                }
                l.lock();
            } else {
                OhRenderer* r = mRenderer.get();
                l.unlock();
                (void)r->Drain();
                (void)r->Stop();
                l.lock();
            }
            if (mThreadExit) break;
            clockRunning = false;
            if (mState == STOPPING) {
                mState = STOPPED;
                proxy->setDrained(true);
                LOGI("[%{public}s] drained and stopped (released=%{public}" PRId64 " frames)",
                     mCfg.tag.c_str(), proxy->framesReleased());
            }
            continue;
        } else {
            // Active stream produced 0 frames during this 20 ms tick: tally underrun & feed 1 span silence.
            proxy->tallyUnderrunFrames(static_cast<uint32_t>(spanFrames));
            if (writerStarted) {
                std::lock_guard<std::mutex> ql(mSink.mu);
                if (mSink.queue.size() < 4) {
                    mSink.queue.emplace_back(spanBytes, 0);
                    mSink.queuedFrames += spanFrames;
                    mSink.cv.notify_one();
                }
            } else {
                std::vector<uint8_t> silence(spanBytes, 0);
                OhRenderer* r = mRenderer.get();
                l.unlock();
                const int32_t wrote = r->Write(silence.data(), spanBytes);
                l.lock();
                if (wrote > 0 && mFrameSize > 0) {
                    std::lock_guard<std::mutex> ql(mSink.mu);
                    mSink.framesWritten += static_cast<uint64_t>(wrote) / mFrameSize;
                    mFramesWrittenToOh = mSink.framesWritten;
                }
            }
        }

        // Volume from the cblk (AudioTrack::setVolume writes mVolumeLR).
        const uint32_t vlr = proxy->getVolumeLR();
        if (vlr != mLastVolumeLR) {
            mLastVolumeLR = vlr;
            const float left = GainFromMinifloat(gain_minifloat_unpack_left(vlr));
            const float right = GainFromMinifloat(gain_minifloat_unpack_right(vlr));
            float v = left > right ? left : right;
            if (v > 1.0f) v = 1.0f;
            if (v < 0.0f) v = 0.0f;
            if (writerStarted) {
                std::lock_guard<std::mutex> ql(mSink.mu);
                mSink.pendingVol = v;
                mSink.hasPendingVol = true;
                mSink.cv.notify_one();
            } else if (OhRenderer* r = mRenderer.get(); r != nullptr) {
                l.unlock();
                (void)r->SetVolume(v);
                l.lock();
            }
        }

        // GetAudioPosition is an IPC; refresh the timestamp queue every ~200 ms
        // (10 spans) outside mLock so audio_server latency spikes never stall control calls.
        if (++cycles % 10 == 0) {
            OhRenderer* r = mRenderer.get();
            uint64_t sinkFrames = 0;
            int64_t sinkTime = 0;
            bool haveSinkPos = false;
            if (r != nullptr) {
                l.unlock();
                haveSinkPos = r->GetPosition(&sinkFrames, &sinkTime);
                l.lock();
            }
            if (mThreadExit) break;
            uint64_t writtenToOh = 0;
            uint64_t pendingInSink = 0;
            {
                std::lock_guard<std::mutex> ql(mSink.mu);
                writtenToOh = mSink.framesWritten;
                pendingInSink = mSink.queuedFrames + mSink.inFlightFrames;
            }
            mFramesWrittenToOh = writtenToOh;
            publishTimestamp(proxy->framesReleased(), writtenToOh, pendingInSink,
                             haveSinkPos, sinkFrames, sinkTime);
        }
    }

    if (writerStarted) {
        {
            std::lock_guard<std::mutex> ql(mSink.mu);
            mSink.exitReq = true;
            mSink.queue.clear();
            mSink.queuedFrames = 0;
            mSink.drainStopReq = false;
            mSink.drainCancelled = true;
            ++mSink.runGen;
            mSink.cv.notify_all();
        }
        pthread_join(writerTid, nullptr);
    }
}

// ---------------------------------------------------------------------------
// IAudioTrack
// ---------------------------------------------------------------------------
Status OhAudioTrack::getCblk(::std::optional<::android::media::SharedFileRegion>* _aidl_return) {
    if (_aidl_return == nullptr) return Status::fromExceptionCode(Status::EX_ILLEGAL_ARGUMENT);
    ::android::media::SharedFileRegion sfr;
    if (!::android::media::convertIMemoryToSharedFileRegion(mCblkMemory, &sfr)) {
        LOGW("[%{public}s] getCblk: shared region conversion failed", mCfg.tag.c_str());
        _aidl_return->reset();
        return Status::fromExceptionCode(Status::EX_ILLEGAL_STATE);
    }
    *_aidl_return = std::move(sfr);
    return Status::ok();
}

Status OhAudioTrack::start(int32_t* _aidl_return) {
    std::lock_guard<std::mutex> l(mLock);
    ::android::status_t st = ::android::NO_ERROR;
    if (mState == RELEASED) {
        st = ::android::DEAD_OBJECT;
    } else if (!ensureRendererLocked()) {
        st = ::android::NO_INIT;
    } else if (mState == ACTIVE) {
        st = ::android::NO_ERROR;      // ALREADY_EXISTS is folded to NO_ERROR by AudioFlinger too
    } else {
        // AudioFlinger: acknowledge any pending flush before the ring refills.
        if (mCblk != nullptr) {
            __atomic_fetch_and(&mCblk->mFlags, static_cast<int32_t>(~CBLK_INVALID), __ATOMIC_SEQ_CST);
        }
        mProxy->flushBufferIfNeeded();
        mProxy->start();
        mProxy->setDrained(false);
        const bool ok = mRenderer->Start();
        if (!ok) {
            LOGW("[%{public}s] OH Start failed", mCfg.tag.c_str());
            // Mark cblk invalid and wake any client blocked on mFutex so Java
            // AudioTrack.write() fails cleanly with ERROR_DEAD_OBJECT instead of
            // deadlocking when OH audio_server rejects StartAudioStream.
            if (mCblk != nullptr) {
                __atomic_fetch_or(&mCblk->mFlags, static_cast<int32_t>(CBLK_INVALID), __ATOMIC_SEQ_CST);
                __atomic_fetch_or(&mCblk->mFutex, static_cast<int32_t>(::android::CBLK_FUTEX_WAKE), __ATOMIC_SEQ_CST);
                (void)syscall(__NR_futex, const_cast<int32_t*>(&mCblk->mFutex), FUTEX_WAKE, INT_MAX);
            }
            st = ::android::INVALID_OPERATION;
        } else {
            mState = ACTIVE;
            ++mStartGen;
            {
                std::lock_guard<std::mutex> ql(mSink.mu);
                mSink.drainStopReq = false;
                mSink.drainCancelled = true;
                ++mSink.runGen;
            }
            mSink.cv.notify_all();
            LOGI("[%{public}s] start", mCfg.tag.c_str());
        }
    }
    if (_aidl_return) *_aidl_return = st;
    mCv.notify_all();
    return Status::ok();
}

Status OhAudioTrack::stop() {
    std::lock_guard<std::mutex> l(mLock);
    if (mState == ACTIVE || mState == PAUSED) {
        if (mState == PAUSED && mRenderer != nullptr) {
            // Paused ring will not drain on its own; AudioFlinger stops it outright.
            {
                std::lock_guard<std::mutex> ql(mSink.mu);
                mSink.queue.clear();
                mSink.queuedFrames = 0;
                mSink.drainStopReq = false;
                mSink.drainCancelled = true;
                ++mSink.runGen;
            }
            mSink.cv.notify_all();
            mRenderer->Stop();
            mState = STOPPED;
            mProxy->setDrained(true);
        } else {
            mState = STOPPING;
        }
        LOGI("[%{public}s] stop -> %{public}s", mCfg.tag.c_str(), mState == STOPPING ? "draining" : "stopped");
    }
    mCv.notify_all();
    return Status::ok();
}

Status OhAudioTrack::pause() {
    std::lock_guard<std::mutex> l(mLock);
    if (mState == ACTIVE || mState == STOPPING) {
        mState = PAUSED;
        {
            std::lock_guard<std::mutex> ql(mSink.mu);
            mSink.queue.clear();
            mSink.queuedFrames = 0;
            mSink.drainStopReq = false;
            mSink.drainCancelled = true;
            ++mSink.runGen;
        }
        mSink.cv.notify_all();
        if (mRenderer != nullptr) mRenderer->Pause();
        LOGI("[%{public}s] pause", mCfg.tag.c_str());
    }
    mCv.notify_all();
    return Status::ok();
}

Status OhAudioTrack::flush() {
    std::lock_guard<std::mutex> l(mLock);
    if (mState == ACTIVE) {
        // AudioFlinger ignores flush on an active streaming track (the client
        // side already moved its pointers); the server acks it on the next obtain.
        return Status::ok();
    }
    {
        std::lock_guard<std::mutex> ql(mSink.mu);
        mSink.queue.clear();
        mSink.queuedFrames = 0;
        mSink.drainStopReq = false;
        mSink.drainCancelled = true;
        ++mSink.runGen;
    }
    mSink.cv.notify_all();
    mProxy->flushBufferIfNeeded();   // AudioFlinger Track::flush() on an inactive track
    if (mRenderer != nullptr) mRenderer->Flush();
    LOGI("[%{public}s] flush", mCfg.tag.c_str());
    return Status::ok();
}

Status OhAudioTrack::signal() {
    mCv.notify_all();
    return Status::ok();
}

Status OhAudioTrack::getTimestamp(::android::media::AudioTimestampInternal* timestamp, int32_t* _aidl_return) {
    OhRenderer* r = nullptr;
    {
        std::lock_guard<std::mutex> l(mLock);
        if (mRenderer != nullptr && mState != IDLE && mState != RELEASED) {
            r = mRenderer.get();
        }
    }
    ::android::status_t st = ::android::INVALID_OPERATION;
    uint64_t frames = 0;
    int64_t timeNs = 0;
    if (r != nullptr && r->GetPosition(&frames, &timeNs)) {
        int64_t framesReleased = 0;
        uint64_t writtenToOh = 0;
        uint64_t pendingInSink = 0;
        {
            std::lock_guard<std::mutex> l(mLock);
            if (mProxy != nullptr) framesReleased = mProxy->framesReleased();
            std::lock_guard<std::mutex> ql(mSink.mu);
            writtenToOh = mSink.framesWritten;
            pendingInSink = mSink.queuedFrames + mSink.inFlightFrames;
        }
        // Sink position in this track's frames: what we released minus what the
        // sink and async queue have not consumed yet (same arithmetic as publishTimestamp).
        const int64_t ohQueued = static_cast<int64_t>(writtenToOh) - static_cast<int64_t>(frames);
        const int64_t totalQueued = (ohQueued > 0 ? ohQueued : 0) + static_cast<int64_t>(pendingInSink);
        int64_t pos = framesReleased - totalQueued;
        if (pos < 0) pos = 0;
        if (timestamp != nullptr) {
            timestamp->position = static_cast<int32_t>(pos);
            const int64_t t = timeNs != 0 ? timeNs : NowNs();
            timestamp->sec = t / 1000000000LL;
            timestamp->nsec = static_cast<int32_t>(t % 1000000000LL);
        }
        st = ::android::NO_ERROR;
    }
    if (_aidl_return) *_aidl_return = st;
    return Status::ok();
}

Status OhAudioTrack::setParameters(const ::std::string& keyValuePairs, int32_t* _aidl_return) {
    LOGI("[%{public}s] setParameters(%{public}s): no OH per-stream parameter face, ignored",
         mCfg.tag.c_str(), keyValuePairs.c_str());
    if (_aidl_return) *_aidl_return = ::android::INVALID_OPERATION;
    return Status::ok();
}

Status OhAudioTrack::attachAuxEffect(int32_t effectId, int32_t* _aidl_return) {
    // AudioTrack::createTrack_l calls this with the current aux id (0 when
    // none); 0 is "detach" and needs no OH action.
    if (_aidl_return) *_aidl_return = (effectId == 0) ? ::android::NO_ERROR : ::android::INVALID_OPERATION;
    if (effectId != 0) LOGW("[%{public}s] attachAuxEffect(%{public}d): aux effects not bridged", mCfg.tag.c_str(), effectId);
    return Status::ok();
}

Status OhAudioTrack::selectPresentation(int32_t, int32_t, int32_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = ::android::INVALID_OPERATION;
    return Status::ok();
}

Status OhAudioTrack::applyVolumeShaper(const ::android::media::VolumeShaperConfiguration&,
                                       const ::android::media::VolumeShaperOperation&, int32_t* _aidl_return) {
    if (_aidl_return) *_aidl_return = ::android::INVALID_OPERATION;
    return Unsupported("applyVolumeShaper");
}

Status OhAudioTrack::getVolumeShaperState(int32_t, ::std::optional<::android::media::VolumeShaperState>* _aidl_return) {
    if (_aidl_return) _aidl_return->reset();
    return Status::ok();
}

Status OhAudioTrack::getDualMonoMode(::android::media::audio::common::AudioDualMonoMode* _aidl_return) {
    if (_aidl_return) *_aidl_return = ::android::media::audio::common::AudioDualMonoMode::OFF;
    return Status::ok();
}

Status OhAudioTrack::setDualMonoMode(::android::media::audio::common::AudioDualMonoMode) {
    return Unsupported("setDualMonoMode");
}

Status OhAudioTrack::getAudioDescriptionMixLevel(float* _aidl_return) {
    if (_aidl_return) *_aidl_return = -std::numeric_limits<float>::infinity();
    return Status::ok();
}

Status OhAudioTrack::setAudioDescriptionMixLevel(float) {
    return Unsupported("setAudioDescriptionMixLevel");
}

Status OhAudioTrack::getPlaybackRateParameters(::android::media::audio::common::AudioPlaybackRate* _aidl_return) {
    if (_aidl_return) {
        _aidl_return->speed = 1.0f;
        _aidl_return->pitch = 1.0f;
    }
    return Status::ok();
}

Status OhAudioTrack::setPlaybackRateParameters(const ::android::media::audio::common::AudioPlaybackRate&) {
    return Unsupported("setPlaybackRateParameters");
}

}  // namespace audio
}  // namespace adapter
