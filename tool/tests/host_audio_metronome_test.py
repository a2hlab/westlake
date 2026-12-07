#!/usr/bin/env python3
"""Host C++ behavioral + ASan/UBSan + mutation test for RC-73 decoupled audio metronome.

Compiles the real production translation units unmodified against minimal host
AOSP/OH header stubs:
  - src/framework/app-bridge/audio/jni/oh_audio_track.cpp (+ oh_audio_track.h)
  - src/framework/app-bridge/audio/jni/audio_flinger_adapter.cpp (+ audio_flinger_adapter.h)
  - src/framework/app-bridge/audio/jni/oh_audio_port.cpp (+ oh_audio_port.h)

Behavioral coverage:
  T1. 250 ms bursty OH sink simulation (12 fast spans then 235 ms DMA sleep):
      verifies Android blocking producer draining 2000 ms of 48 kHz PCM sees
      maxStall < 60 ms, underruns == 0, framesWrittenToOh == 96000, wallMs in
      [1850, 2250] ms, volume forwarding, timestamps, and clean Drain+Stop.
  T2. 44.1 kHz (882 frames/span) & 48 kHz (960 frames/span) pacing math, initial
      +spanNs metronome tick delay (>= 15 ms before first drain), and GetBufferSize()==0
      sample-rate-scaled 20 ms fallback.
  T3. Pause / Flush stale-queue clearing before OH Pause()/Flush() unblocks a
      blocked Write(); Stop-Drain and ~OhAudioTrack() teardown while Write() is
      actively blocked (0 leaks, 0 races, 0 UAF under ASan/UBSan).
  T4. start() failure sets CBLK_INVALID, sets CBLK_FUTEX_WAKE, wakes a real
      FUTEX_WAIT sleeper thread promptly, and logs stream id/params from
      OhRendererImpl::Start() in oh_audio_port.cpp; subsequent start() clears
      CBLK_INVALID.
  T5. AudioFlingerAdapter 4-span streaming minFrames floor (3840 @ 48 kHz,
      3528 @ 44.1 kHz, 1764 @ 22.05 kHz, preserving larger client requests,
      stripping AUDIO_OUTPUT_FLAG_FAST) plus frameCountHAL (960),
      getAAudioMixerBurstCount (2), and getAAudioHardwareBurstMinUsec (20000).

Run: python3 tool/tests/host_audio_metronome_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
AUDIO_JNI = ROOT / "src/framework/app-bridge/audio/jni"
TRACK_CPP = "src/framework/app-bridge/audio/jni/oh_audio_track.cpp"
ADAPTER_CPP = "src/framework/app-bridge/audio/jni/audio_flinger_adapter.cpp"
PORT_CPP = "src/framework/app-bridge/audio/jni/oh_audio_port.cpp"

# Each entry: (name, rel_path, old_anchor, replacement, target_case)
MUTANTS = [
    (
        "bypass-async-queue-inline-write",
        TRACK_CPP,
        "const bool writerStarted = (pthread_create(&writerTid, nullptr, &OhAudioTrack::sinkWriterEntry, this) == 0);",
        "const bool writerStarted = false; (void)writerTid;",
        "T1",
    ),
    (
        "drop-initial-tick-pace",
        TRACK_CPP,
        "nextTickNs = NowNs() + spanNs;\n            clockRunning = true;",
        "nextTickNs = NowNs();\n            clockRunning = true;",
        "T2",
    ),
    (
        "drop-queue-clear-on-pause",
        TRACK_CPP,
        "        mState = PAUSED;\n        {\n            std::lock_guard<std::mutex> ql(mSink.mu);\n            mSink.queue.clear();\n            mSink.queuedFrames = 0;",
        "        mState = PAUSED;\n        {\n            std::lock_guard<std::mutex> ql(mSink.mu);\n            // mutant: stale chunks left queued across pause\n            mSink.queuedFrames = 0;",
        "T3",
    ),
    (
        "drop-queue-clear-on-flush",
        TRACK_CPP,
        "    {\n        std::lock_guard<std::mutex> ql(mSink.mu);\n        mSink.queue.clear();\n        mSink.queuedFrames = 0;\n        mSink.drainStopReq = false;\n        mSink.drainCancelled = true;\n        ++mSink.runGen;\n    }\n    mSink.cv.notify_all();\n    mProxy->flushBufferIfNeeded();",
        "    // mutant: stale chunks left queued across flush\n    mProxy->flushBufferIfNeeded();",
        "T3",
    ),
    (
        "skip-cblk-invalid-on-start-fail",
        TRACK_CPP,
        "            if (mCblk != nullptr) {\n                __atomic_fetch_or(&mCblk->mFlags, static_cast<int32_t>(CBLK_INVALID), __ATOMIC_SEQ_CST);\n                __atomic_fetch_or(&mCblk->mFutex, static_cast<int32_t>(::android::CBLK_FUTEX_WAKE), __ATOMIC_SEQ_CST);\n                (void)syscall(__NR_futex, const_cast<int32_t*>(&mCblk->mFutex), FUTEX_WAKE, INT_MAX);\n            }",
        "            // mutant: CBLK_INVALID and futex wake omitted on Start failure",
        "T4",
    ),
    (
        "teardown-before-join-uaf",
        TRACK_CPP,
        "    if (mThread.joinable()) {\n        // Pacer sets mSink.exitReq and joins the async writer before returning,\n        // so mRenderer stays alive for any in-flight OH Write/Drain call.\n        mThread.join();\n    }\n    teardownRenderer();",
        "    teardownRenderer();\n    if (mThread.joinable()) {\n        mThread.join();\n    }",
        "T3",
    ),
    (
        "drop-4span-floor-to-2span",
        ADAPTER_CPP,
        "        const int64_t minFrames = (4 * AudioOutputRegistry::kAfFrameCount * static_cast<int64_t>(sampleRate)\n                + AudioOutputRegistry::kAfSampleRate - 1) / AudioOutputRegistry::kAfSampleRate;",
        "        const int64_t minFrames = 2 * AudioOutputRegistry::kAfFrameCount * static_cast<int64_t>(sampleRate) / AudioOutputRegistry::kAfSampleRate;",
        "T5",
    ),
    (
        "drop-aaudio-hardware-burst-min-usec",
        ADAPTER_CPP,
        "    // OH HPAE primary sink unified span is 20 ms (960 frames @ 48 kHz).\n    if (_aidl_return) *_aidl_return = 20000;",
        "    // mutant: hardware burst min usec zeroed\n    if (_aidl_return) *_aidl_return = 0;",
        "T5",
    ),
    (
        "drop-oh-port-start-fail-log",
        PORT_CPP,
        '            LOGW("Start: OH AudioRenderer::Start failed stream=%{public}u rate=%{public}d ch=%{public}d fmt=%{public}d usage=%{public}d",\n                 sid, params_.sampleRate, params_.channels, params_.format, params_.usage);',
        "            (void)sid;",
        "T4",
    ),
]

STUB_OH_ADAPTER_LOG_H = r"""
#ifndef HOST_OH_ADAPTER_LOG_H
#define HOST_OH_ADAPTER_LOG_H
#include <cstdarg>
#include <cstdio>
#include <mutex>
#include <string>
#include <vector>

namespace host_audio_test {
inline std::mutex& logMutex() {
    static std::mutex m;
    return m;
}
inline std::vector<std::string>& warnLogs() {
    static std::vector<std::string> v;
    return v;
}
inline void ignoreLog(const char*, ...) {}
inline void recordWarn(const char* fmt, ...) {
    // Strip OH "%{public}" privacy specifier before vsnprintf.
    std::string clean;
    for (const char* p = fmt; *p; ++p) {
        if (p[0] == '%' && p[1] == '{') {
            const char* end = p + 2;
            while (*end && *end != '}') ++end;
            if (*end == '}') {
                clean.push_back('%');
                p = end;
                continue;
            }
        }
        clean.push_back(*p);
    }
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    std::vsnprintf(buf, sizeof(buf), clean.c_str(), ap);
    va_end(ap);
    std::lock_guard<std::mutex> l(logMutex());
    warnLogs().emplace_back(buf);
}
}  // namespace host_audio_test

#define LOGD(...) ::host_audio_test::ignoreLog(__VA_ARGS__)
#define LOGI(...) ::host_audio_test::ignoreLog(__VA_ARGS__)
#define LOGW(...) ::host_audio_test::recordWarn(__VA_ARGS__)
#define LOGE(...) ::host_audio_test::ignoreLog(__VA_ARGS__)
#endif
"""

STUB_ANDROID_BASE_H = r"""
#ifndef HOST_ANDROID_STUBS_H
#define HOST_ANDROID_STUBS_H

#include <atomic>
#include <cerrno>
#include <climits>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <linux/futex.h>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <vector>

extern "C" unsigned roundup(unsigned v);

using audio_format_t = uint32_t;
constexpr audio_format_t AUDIO_FORMAT_INVALID = 0xFFFFFFFFu;
constexpr audio_format_t AUDIO_FORMAT_PCM_16_BIT = 0x1u;
constexpr audio_format_t AUDIO_FORMAT_PCM_8_BIT = 0x2u;
constexpr audio_format_t AUDIO_FORMAT_PCM_32_BIT = 0x3u;
constexpr audio_format_t AUDIO_FORMAT_PCM_8_24_BIT = 0x4u;
constexpr audio_format_t AUDIO_FORMAT_PCM_FLOAT = 0x5u;
constexpr audio_format_t AUDIO_FORMAT_PCM_24_BIT_PACKED = 0x6u;
constexpr int32_t AUDIO_OUTPUT_FLAG_FAST = 0x4;

inline size_t audio_bytes_per_sample(audio_format_t f) {
    switch (f) {
        case AUDIO_FORMAT_PCM_8_BIT:         return 1;
        case AUDIO_FORMAT_PCM_16_BIT:        return 2;
        case AUDIO_FORMAT_PCM_24_BIT_PACKED: return 3;
        case AUDIO_FORMAT_PCM_32_BIT:
        case AUDIO_FORMAT_PCM_8_24_BIT:
        case AUDIO_FORMAT_PCM_FLOAT:         return 4;
        default:                             return 0;
    }
}
inline size_t audio_bytes_per_frame(uint32_t ch, audio_format_t f) {
    return static_cast<size_t>(ch) * audio_bytes_per_sample(f);
}

using gain_minifloat_t = uint16_t;
using gain_minifloat_packed_t = uint32_t;
constexpr gain_minifloat_t GAIN_MINIFLOAT_UNITY = 0xE000u;
constexpr gain_minifloat_packed_t GAIN_MINIFLOAT_PACKED_UNITY = 0xE000E000u;
inline gain_minifloat_t gain_minifloat_unpack_left(gain_minifloat_packed_t p) {
    return static_cast<gain_minifloat_t>(p & 0xFFFFu);
}
inline gain_minifloat_t gain_minifloat_unpack_right(gain_minifloat_packed_t p) {
    return static_cast<gain_minifloat_t>((p >> 16) & 0xFFFFu);
}

namespace android {

using status_t = int32_t;
constexpr status_t NO_ERROR = 0;
constexpr status_t OK = 0;
constexpr status_t NO_INIT = -ENODEV;
constexpr status_t INVALID_OPERATION = -ENOSYS;
constexpr status_t DEAD_OBJECT = -EPIPE;
constexpr status_t WOULD_BLOCK = -EAGAIN;

class RefBase {
public:
    RefBase() = default;
    virtual ~RefBase() = default;
    void incStrong(const void* = nullptr) const {
        mRefs.fetch_add(1, std::memory_order_relaxed);
    }
    void decStrong(const void* = nullptr) const {
        if (mRefs.fetch_sub(1, std::memory_order_acq_rel) == 1) {
            delete this;
        }
    }
private:
    mutable std::atomic<int32_t> mRefs{0};
};

template <typename T>
class sp {
public:
    sp() = default;
    sp(std::nullptr_t) {}
    sp(T* p) : mPtr(p) { if (mPtr) mPtr->incStrong(this); }
    sp(const sp& o) : mPtr(o.mPtr) { if (mPtr) mPtr->incStrong(this); }
    sp(sp&& o) noexcept : mPtr(o.mPtr) { o.mPtr = nullptr; }
    template <typename U>
    sp(const sp<U>& o) : mPtr(o.get()) { if (mPtr) mPtr->incStrong(this); }
    ~sp() { if (mPtr) mPtr->decStrong(this); }
    sp& operator=(const sp& o) {
        T* other = o.mPtr;
        if (other) other->incStrong(this);
        if (mPtr) mPtr->decStrong(this);
        mPtr = other;
        return *this;
    }
    sp& operator=(sp&& o) noexcept {
        if (this != &o) {
            if (mPtr) mPtr->decStrong(this);
            mPtr = o.mPtr;
            o.mPtr = nullptr;
        }
        return *this;
    }
    sp& operator=(T* p) {
        if (p) p->incStrong(this);
        if (mPtr) mPtr->decStrong(this);
        mPtr = p;
        return *this;
    }
    void clear() {
        if (mPtr) {
            mPtr->decStrong(this);
            mPtr = nullptr;
        }
    }
    T* get() const { return mPtr; }
    T* operator->() const { return mPtr; }
    T& operator*() const { return *mPtr; }
    bool operator==(std::nullptr_t) const { return mPtr == nullptr; }
    bool operator!=(std::nullptr_t) const { return mPtr != nullptr; }
private:
    T* mPtr = nullptr;
};

class IMemory : public RefBase {
public:
    virtual void* unsecurePointer() const = 0;
    virtual size_t size() const = 0;
};

class MemoryHeapBase : public RefBase {
public:
    MemoryHeapBase(size_t size, uint32_t = 0, const char* = nullptr) : mBuf(size, 0) {}
    void* getBase() const { return mBuf.empty() ? nullptr : const_cast<uint8_t*>(mBuf.data()); }
    size_t getSize() const { return mBuf.size(); }
private:
    std::vector<uint8_t> mBuf;
};

class MemoryBase : public IMemory {
public:
    MemoryBase(const sp<MemoryHeapBase>& heap, ssize_t offset, size_t size)
        : mHeap(heap), mOffset(offset), mSize(size) {}
    void* unsecurePointer() const override {
        if (mHeap == nullptr || mHeap->getBase() == nullptr) return nullptr;
        return static_cast<uint8_t*>(mHeap->getBase()) + mOffset;
    }
    size_t size() const override { return mSize; }
private:
    sp<MemoryHeapBase> mHeap;
    ssize_t mOffset = 0;
    size_t mSize = 0;
};

namespace binder {
class Status {
public:
    enum {
        EX_NONE = 0,
        EX_ILLEGAL_ARGUMENT = -3,
        EX_ILLEGAL_STATE = -5,
        EX_UNSUPPORTED_OPERATION = -7,
    };
    static Status ok() { return Status(EX_NONE, ""); }
    static Status fromExceptionCode(int32_t code, const char* msg = "") {
        return Status(code, msg ? msg : "");
    }
    bool isOk() const { return mCode == EX_NONE; }
    int32_t exceptionCode() const { return mCode; }
private:
    Status(int32_t c, std::string m) : mCode(c), mMsg(std::move(m)) {}
    int32_t mCode = EX_NONE;
    std::string mMsg;
};
}  // namespace binder

struct ExtendedTimestamp {
    enum Location { LOCATION_CLIENT = 0, LOCATION_SERVER = 1, LOCATION_KERNEL = 2, LOCATION_MAX = 4 };
    int64_t mPosition[LOCATION_MAX]{};
    int64_t mTimeNs[LOCATION_MAX]{};
};

#define CBLK_UNDERRUN   0x01
#define CBLK_FORCEREADY 0x02
#define CBLK_INVALID    0x04
#define CBLK_DISABLED   0x08
enum { CBLK_FUTEX_WAKE = 0x01 };

struct audio_track_cblk_t {
    volatile int32_t mServer = 0;
    volatile int32_t mFutex = 0;
    uint32_t mMinimum = 0;
    volatile uint32_t mVolumeLR = GAIN_MINIFLOAT_PACKED_UNITY;
    uint32_t mSampleRate = 0;
    uint16_t mSendLevel = 0;
    uint32_t mBufferSizeInFrames = 0;
    uint32_t mStartThresholdInFrames = 0;
    volatile int32_t mFlags = 0;
    struct {
        struct {
            volatile int32_t mFront = 0;
            volatile int32_t mRear = 0;
            volatile int32_t mFlush = 0;
            volatile int32_t mStop = 0;
        } mStreaming;
    } u{};
    // Host-test observability fields (never used by production code):
    std::atomic<uint64_t> testUnderrunFrames{0};
    std::atomic<uint64_t> testUnderrunEvents{0};
    std::atomic<bool> testDrained{false};
    std::atomic<int64_t> testFirstReleaseNs{0};
    std::atomic<int64_t> testLastReleased{0};
    std::atomic<int64_t> testLastKernelPos{0};
    std::atomic<uint64_t> testTsPublishes{0};
};

class ServerProxy : public RefBase {
public:
    struct Buffer {
        size_t mFrameCount = 0;
        void* mRaw = nullptr;
        size_t mNonContig = 0;
    };
    ServerProxy(audio_track_cblk_t* cblk, void* buffers, size_t frameCount, size_t frameSize, bool isStatic)
        : mCblk(cblk), mBuffers(buffers), mFrameCount(frameCount),
          mFrameCountP2(isStatic ? frameCount : roundup(static_cast<unsigned>(frameCount))),
          mFrameSize(frameSize), mIsStatic(isStatic) {}

    virtual status_t obtainBuffer(Buffer* buffer, bool ackFlush = false) {
        (void)ackFlush;
        if (!buffer || buffer->mFrameCount == 0) return INVALID_OPERATION;
        if (mIsStatic) {
            const size_t rem = (mStaticPos < mFrameCount) ? (mFrameCount - mStaticPos) : 0;
            const size_t n = rem < buffer->mFrameCount ? rem : buffer->mFrameCount;
            buffer->mFrameCount = n;
            buffer->mRaw = n > 0 ? static_cast<uint8_t*>(mBuffers) + mStaticPos * mFrameSize : nullptr;
            buffer->mNonContig = 0;
            return n > 0 ? NO_ERROR : WOULD_BLOCK;
        }
        const int32_t rear = __atomic_load_n(&mCblk->u.mStreaming.mRear, __ATOMIC_ACQUIRE);
        const int32_t front = __atomic_load_n(&mCblk->u.mStreaming.mFront, __ATOMIC_RELAXED);
        const int32_t filled = rear - front;
        if (filled <= 0) {
            buffer->mFrameCount = 0;
            buffer->mRaw = nullptr;
            buffer->mNonContig = 0;
            return WOULD_BLOCK;
        }
        const size_t avail = static_cast<size_t>(filled);
        const size_t fidx = static_cast<size_t>(front) & (mFrameCountP2 - 1);
        size_t part1 = mFrameCountP2 - fidx;
        if (part1 > avail) part1 = avail;
        if (part1 > buffer->mFrameCount) part1 = buffer->mFrameCount;
        mAvailToClient = (mFrameCount > avail) ? (mFrameCount - avail) : 0;
        buffer->mFrameCount = part1;
        buffer->mRaw = static_cast<uint8_t*>(mBuffers) + fidx * mFrameSize;
        buffer->mNonContig = avail - part1;
        return NO_ERROR;
    }

    virtual void releaseBuffer(Buffer* buffer) {
        if (!buffer || buffer->mFrameCount == 0) return;
        const size_t step = buffer->mFrameCount;
        if (mIsStatic) {
            mStaticPos += step;
        } else {
            const int32_t front = __atomic_load_n(&mCblk->u.mStreaming.mFront, __ATOMIC_RELAXED);
            __atomic_store_n(&mCblk->u.mStreaming.mFront, front + static_cast<int32_t>(step), __ATOMIC_RELEASE);
        }
        mReleased += static_cast<int64_t>(step);
        mCblk->testLastReleased.store(mReleased, std::memory_order_release);
        if (mCblk->testFirstReleaseNs.load(std::memory_order_relaxed) == 0) {
            struct timespec ts{};
            clock_gettime(CLOCK_MONOTONIC, &ts);
            int64_t expected = 0;
            const int64_t now = static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
            mCblk->testFirstReleaseNs.compare_exchange_strong(expected, now, std::memory_order_acq_rel);
        }
        if (!mIsStatic) {
            size_t half = mFrameCount / 2;
            if (half == 0) half = 1;
            size_t minimum = mCblk->mMinimum;
            if (minimum == 0) minimum = half;
            else if (minimum > half) minimum = half;
            if (mAvailToClient + step >= minimum) {
                const int32_t old = __atomic_fetch_or(&mCblk->mFutex, CBLK_FUTEX_WAKE, __ATOMIC_SEQ_CST);
                if (!(old & CBLK_FUTEX_WAKE)) {
                    (void)syscall(__NR_futex, const_cast<int32_t*>(&mCblk->mFutex), FUTEX_WAKE, INT_MAX);
                }
            }
        }
        buffer->mFrameCount = 0;
        buffer->mRaw = nullptr;
    }

    virtual void flushBufferIfNeeded() {
        if (mIsStatic) {
            mStaticPos = 0;
            return;
        }
        const int32_t flush = __atomic_load_n(&mCblk->u.mStreaming.mFlush, __ATOMIC_ACQUIRE);
        if (flush != mFlush) {
            const int32_t rear = __atomic_load_n(&mCblk->u.mStreaming.mRear, __ATOMIC_ACQUIRE);
            __atomic_store_n(&mCblk->u.mStreaming.mFront, rear, __ATOMIC_RELEASE);
            mFlush = flush;
            const int32_t old = __atomic_fetch_or(&mCblk->mFutex, CBLK_FUTEX_WAKE, __ATOMIC_SEQ_CST);
            if (!(old & CBLK_FUTEX_WAKE)) {
                (void)syscall(__NR_futex, const_cast<int32_t*>(&mCblk->mFutex), FUTEX_WAKE, INT_MAX);
            }
        }
    }

    virtual void start() {}
    virtual int64_t framesReleased() const { return mReleased; }
    virtual void tallyUnderrunFrames(uint32_t frames) {
        if (frames > 0) {
            mCblk->testUnderrunFrames.fetch_add(frames, std::memory_order_relaxed);
            mCblk->testUnderrunEvents.fetch_add(1, std::memory_order_relaxed);
        }
    }
    virtual void setDrained(bool drained) {
        mCblk->testDrained.store(drained, std::memory_order_release);
    }
    virtual uint32_t getVolumeLR() const {
        return __atomic_load_n(&mCblk->mVolumeLR, __ATOMIC_ACQUIRE);
    }
    virtual void setTimestamp(const ExtendedTimestamp& ts) {
        mCblk->testLastKernelPos.store(ts.mPosition[ExtendedTimestamp::LOCATION_KERNEL], std::memory_order_release);
        mCblk->testTsPublishes.fetch_add(1, std::memory_order_relaxed);
    }

protected:
    audio_track_cblk_t* mCblk = nullptr;
    void* mBuffers = nullptr;
    size_t mFrameCount = 0;
    size_t mFrameCountP2 = 0;
    size_t mFrameSize = 4;
    bool mIsStatic = false;
    size_t mStaticPos = 0;
    size_t mAvailToClient = 0;
    int32_t mFlush = 0;
    int64_t mReleased = 0;
};

class AudioTrackServerProxy : public ServerProxy {
public:
    AudioTrackServerProxy(audio_track_cblk_t* cblk, void* buffers, size_t frameCount,
                          size_t frameSize, bool /*clientInServer*/, uint32_t /*sampleRate*/)
        : ServerProxy(cblk, buffers, frameCount, frameSize, false) {}
};

class StaticAudioTrackServerProxy : public AudioTrackServerProxy {
public:
    StaticAudioTrackServerProxy(audio_track_cblk_t* cblk, void* buffers, size_t frameCount,
                                size_t frameSize, uint32_t sampleRate)
        : AudioTrackServerProxy(cblk, buffers, frameCount, frameSize, false, sampleRate) {
        mIsStatic = true;
        mFrameCountP2 = frameCount;
    }
};

namespace media {

struct SharedFileRegion {
    sp<IMemory> hostMem;
};

inline bool convertIMemoryToSharedFileRegion(const sp<IMemory>& mem, SharedFileRegion* out) {
    if (mem == nullptr || out == nullptr) return false;
    out->hostMem = mem;
    return true;
}
inline bool convertSharedFileRegionToIMemory(const SharedFileRegion& sfr, sp<IMemory>* out) {
    if (sfr.hostMem == nullptr || out == nullptr) return false;
    *out = sfr.hostMem;
    return true;
}

namespace audio::common {
enum class AudioUsage : int32_t {
    MEDIA = 1, VOICE_COMMUNICATION = 2, VOICE_COMMUNICATION_SIGNALLING = 3,
    ALARM = 4, NOTIFICATION = 5, NOTIFICATION_TELEPHONY_RINGTONE = 6,
    NOTIFICATION_EVENT = 10, ASSISTANCE_ACCESSIBILITY = 11,
    ASSISTANCE_NAVIGATION_GUIDANCE = 12, ASSISTANCE_SONIFICATION = 13,
    GAME = 14, ASSISTANT = 16
};
enum class AudioContentType : int32_t { UNKNOWN = 0, SPEECH = 1, MUSIC = 2, MOVIE = 3, SONIFICATION = 4 };
enum class AudioFormatType : int32_t { DEFAULT = 0, PCM = 1 };
enum class PcmType : int32_t { UINT_8_BIT = 0, INT_16_BIT = 1, INT_24_BIT = 2, INT_32_BIT = 3, FIXED_Q_8_24 = 4, FLOAT_32_BIT = 5 };
enum class AudioStreamType : int32_t { MUSIC = 3 };
enum class AudioDualMonoMode : int32_t { OFF = 0 };
enum class AudioMode : int32_t { NORMAL = 0 };
enum class AudioLatencyMode : int32_t { FREE = 0 };
enum class AudioMMapPolicyType : int32_t { DEFAULT = 1 };

struct AudioFormatDescription { AudioFormatType type = AudioFormatType::PCM; PcmType pcm = PcmType::INT_16_BIT; };
struct AudioChannelLayout {
    enum Tag { none = 0, layoutMask = 1, indexMask = 2 };
    Tag tag = layoutMask;
    int32_t mask = 0x3;  // stereo
    Tag getTag() const { return tag; }
    template <Tag> int32_t get() const { return mask; }
};
struct AudioConfigBase {
    int32_t sampleRate = 48000;
    AudioChannelLayout channelMask;
    AudioFormatDescription format;
};
struct AudioConfig { AudioConfigBase base; };
struct AudioAttributes { AudioContentType contentType = AudioContentType::MUSIC; AudioUsage usage = AudioUsage::MEDIA; };
struct AudioPlaybackRate { float speed = 1.0f; float pitch = 1.0f; };
struct AudioUuid {};
struct AudioMMapPolicyInfo {};
struct AudioPortConfig {};
struct FlushFromFrameSupport {};
}  // namespace audio::common

struct AudioTimestampInternal { int32_t position = 0; int64_t sec = 0; int32_t nsec = 0; };
struct VolumeShaperConfiguration {};
struct VolumeShaperOperation {};
struct VolumeShaperState {};
struct AttributionSourceState { int32_t uid = 1000; };
struct AudioClient { AttributionSourceState attributionSource; };

class IAudioTrack : public RefBase {
public:
    virtual binder::Status getCblk(std::optional<SharedFileRegion>*) = 0;
    virtual binder::Status start(int32_t*) = 0;
    virtual binder::Status stop() = 0;
    virtual binder::Status flush() = 0;
    virtual binder::Status pause() = 0;
    virtual binder::Status attachAuxEffect(int32_t, int32_t*) = 0;
    virtual binder::Status setParameters(const std::string&, int32_t*) = 0;
    virtual binder::Status selectPresentation(int32_t, int32_t, int32_t*) = 0;
    virtual binder::Status getTimestamp(AudioTimestampInternal*, int32_t*) = 0;
    virtual binder::Status signal() = 0;
    virtual binder::Status applyVolumeShaper(const VolumeShaperConfiguration&, const VolumeShaperOperation&, int32_t*) = 0;
    virtual binder::Status getVolumeShaperState(int32_t, std::optional<VolumeShaperState>*) = 0;
    virtual binder::Status getDualMonoMode(audio::common::AudioDualMonoMode*) = 0;
    virtual binder::Status setDualMonoMode(audio::common::AudioDualMonoMode) = 0;
    virtual binder::Status getAudioDescriptionMixLevel(float*) = 0;
    virtual binder::Status setAudioDescriptionMixLevel(float) = 0;
    virtual binder::Status getPlaybackRateParameters(audio::common::AudioPlaybackRate*) = 0;
    virtual binder::Status setPlaybackRateParameters(const audio::common::AudioPlaybackRate&) = 0;
};
class BnAudioTrack : public IAudioTrack {};

struct CreateTrackRequest {
    audio::common::AudioAttributes attr;
    audio::common::AudioConfig config;
    AudioClient clientInfo;
    std::optional<SharedFileRegion> sharedBuffer;
    int64_t frameCount = 0;
    int64_t notificationFrameCount = 0;
    int32_t flags = 0;
    int32_t sessionId = 0;
    std::string opPackageName = "host.test";
};
struct CreateTrackResponse {
    int32_t flags = 0;
    int64_t frameCount = 0;
    int64_t notificationFrameCount = 0;
    std::vector<int32_t> selectedDeviceIds;
    int32_t sessionId = 0;
    int32_t sampleRate = 0;
    audio::common::AudioStreamType streamType = audio::common::AudioStreamType::MUSIC;
    int64_t afFrameCount = 0;
    int32_t afSampleRate = 0;
    audio::common::AudioChannelLayout afChannelMask;
    audio::common::AudioFormatDescription afFormat;
    int32_t afLatencyMs = 0;
    int32_t outputId = 0;
    int32_t portId = 0;
    sp<IAudioTrack> audioTrack;
};

struct CreateRecordRequest {};
struct CreateRecordResponse {};
struct OpenOutputRequest {};
struct OpenOutputResponse {};
struct OpenInputRequest {};
struct OpenInputResponse {};
struct OpenMmapRequest {};
struct OpenMmapResponse {};
struct RenderPosition {};
enum class AudioUniqueIdUse : int32_t { UNSPECIFIED = 0 };
struct EffectDescriptor {};
struct CreateEffectRequest {};
struct CreateEffectResponse {};
struct AudioPortFw {};
struct AudioPatchFw {};
struct AudioPortConfigFw {};
struct MicrophoneInfoFw {};
struct AudioVibratorInfo {};
struct TrackSecondaryOutputInfo {};
enum class DeviceConnectedState : int32_t { DISCONNECTED = 0 };
struct AudioPolicyConfig {};
struct TrackInternalMuteInfo {};
class IAudioFlingerClient : public RefBase {};
class ISoundDoseCallback : public RefBase {};
class ISoundDose : public RefBase {};

class BnAudioFlingerService : public RefBase {
public:
    virtual binder::Status createTrack(const CreateTrackRequest&, CreateTrackResponse*) = 0;
    virtual binder::Status createRecord(const CreateRecordRequest&, CreateRecordResponse*) = 0;
    virtual binder::Status sampleRate(int32_t, int32_t*) = 0;
    virtual binder::Status format(int32_t, audio::common::AudioFormatDescription*) = 0;
    virtual binder::Status frameCount(int32_t, int64_t*) = 0;
    virtual binder::Status latency(int32_t, int32_t*) = 0;
    virtual binder::Status setMasterVolume(float) = 0;
    virtual binder::Status setMasterMute(bool) = 0;
    virtual binder::Status masterVolume(float*) = 0;
    virtual binder::Status masterMute(bool*) = 0;
    virtual binder::Status setMasterBalance(float) = 0;
    virtual binder::Status getMasterBalance(float*) = 0;
    virtual binder::Status setPortsVolume(const std::vector<int32_t>&, float, bool, int32_t) = 0;
    virtual binder::Status setMode(audio::common::AudioMode) = 0;
    virtual binder::Status setMicMute(bool) = 0;
    virtual binder::Status getMicMute(bool*) = 0;
    virtual binder::Status setRecordSilenced(int32_t, bool) = 0;
    virtual binder::Status setParameters(int32_t, const std::string&) = 0;
    virtual binder::Status getParameters(int32_t, const std::string&, std::string*) = 0;
    virtual binder::Status registerClient(const sp<IAudioFlingerClient>&) = 0;
    virtual binder::Status getInputBufferSize(int32_t, const audio::common::AudioFormatDescription&, const audio::common::AudioChannelLayout&, int64_t*) = 0;
    virtual binder::Status openOutput(const OpenOutputRequest&, OpenOutputResponse*) = 0;
    virtual binder::Status openDuplicateOutput(int32_t, int32_t, int32_t*) = 0;
    virtual binder::Status closeOutput(int32_t) = 0;
    virtual binder::Status suspendOutput(int32_t) = 0;
    virtual binder::Status restoreOutput(int32_t) = 0;
    virtual binder::Status openInput(const OpenInputRequest&, OpenInputResponse*) = 0;
    virtual binder::Status closeInput(int32_t) = 0;
    virtual binder::Status openMmapStream(const OpenMmapRequest&, OpenMmapResponse*) = 0;
    virtual binder::Status setVoiceVolume(float) = 0;
    virtual binder::Status getRenderPosition(int32_t, RenderPosition*) = 0;
    virtual binder::Status getInputFramesLost(int32_t, int32_t*) = 0;
    virtual binder::Status newAudioUniqueId(AudioUniqueIdUse, int32_t*) = 0;
    virtual binder::Status acquireAudioSessionId(int32_t, int32_t, int32_t) = 0;
    virtual binder::Status releaseAudioSessionId(int32_t, int32_t) = 0;
    virtual binder::Status queryNumberEffects(int32_t*) = 0;
    virtual binder::Status queryEffect(int32_t, EffectDescriptor*) = 0;
    virtual binder::Status getEffectDescriptor(const audio::common::AudioUuid&, const audio::common::AudioUuid&, int32_t, EffectDescriptor*) = 0;
    virtual binder::Status createEffect(const CreateEffectRequest&, CreateEffectResponse*) = 0;
    virtual binder::Status moveEffects(int32_t, int32_t, int32_t) = 0;
    virtual binder::Status setEffectSuspended(int32_t, int32_t, bool) = 0;
    virtual binder::Status loadHwModule(const std::string&, int32_t*) = 0;
    virtual binder::Status getPrimaryOutputSamplingRate(int32_t*) = 0;
    virtual binder::Status getPrimaryOutputFrameCount(int64_t*) = 0;
    virtual binder::Status setLowRamDevice(bool, int64_t) = 0;
    virtual binder::Status getAudioPort(const AudioPortFw&, AudioPortFw*) = 0;
    virtual binder::Status createAudioPatch(const AudioPatchFw&, int32_t*) = 0;
    virtual binder::Status releaseAudioPatch(int32_t) = 0;
    virtual binder::Status listAudioPatches(int32_t, std::vector<AudioPatchFw>*) = 0;
    virtual binder::Status setAudioPortConfig(const AudioPortConfigFw&) = 0;
    virtual binder::Status getAudioHwSyncForSession(int32_t, int32_t*) = 0;
    virtual binder::Status systemReady() = 0;
    virtual binder::Status audioPolicyReady() = 0;
    virtual binder::Status frameCountHAL(int32_t, int64_t*) = 0;
    virtual binder::Status getMicrophones(std::vector<MicrophoneInfoFw>*) = 0;
    virtual binder::Status setAudioHalPids(const std::vector<int32_t>&) = 0;
    virtual binder::Status setVibratorInfos(const std::vector<AudioVibratorInfo>&) = 0;
    virtual binder::Status updateSecondaryOutputs(const std::vector<TrackSecondaryOutputInfo>&) = 0;
    virtual binder::Status getMmapPolicyInfos(audio::common::AudioMMapPolicyType, std::vector<audio::common::AudioMMapPolicyInfo>*) = 0;
    virtual binder::Status getAAudioMixerBurstCount(int32_t*) = 0;
    virtual binder::Status getAAudioHardwareBurstMinUsec(int32_t*) = 0;
    virtual binder::Status setDeviceConnectedState(const AudioPortFw&, DeviceConnectedState) = 0;
    virtual binder::Status setSimulateDeviceConnections(bool) = 0;
    virtual binder::Status setRequestedLatencyMode(int32_t, audio::common::AudioLatencyMode) = 0;
    virtual binder::Status getSupportedLatencyModes(int32_t, std::vector<audio::common::AudioLatencyMode>*) = 0;
    virtual binder::Status supportsBluetoothVariableLatency(bool*) = 0;
    virtual binder::Status setBluetoothVariableLatencyEnabled(bool) = 0;
    virtual binder::Status isBluetoothVariableLatencyEnabled(bool*) = 0;
    virtual binder::Status getSoundDoseInterface(const sp<ISoundDoseCallback>&, sp<ISoundDose>*) = 0;
    virtual binder::Status invalidateTracks(const std::vector<int32_t>&) = 0;
    virtual binder::Status getAudioPolicyConfig(AudioPolicyConfig*) = 0;
    virtual binder::Status getAudioMixPort(const AudioPortFw&, const AudioPortFw&, int32_t, AudioPortFw*) = 0;
    virtual binder::Status setTracksInternalMute(const std::vector<TrackInternalMuteInfo>&) = 0;
    virtual binder::Status resetReferencesForTest() = 0;
    virtual binder::Status getFlushFromFrameSupport(int32_t, const audio::common::AudioPortConfig&, audio::common::FlushFromFrameSupport*) = 0;
};

}  // namespace media
}  // namespace android

#endif
"""

STUB_OH_AUDIO_H = r"""
#ifndef HOST_OH_AUDIO_STUBS_H
#define HOST_OH_AUDIO_STUBS_H

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <time.h>
#include <vector>

namespace OHOS {
namespace AudioStandard {

enum AudioSamplingRate : int32_t {
    SAMPLE_RATE_8000 = 8000, SAMPLE_RATE_44100 = 44100, SAMPLE_RATE_48000 = 48000,
};
enum AudioEncodingType : int32_t { ENCODING_PCM = 0 };
enum AudioSampleFormat : int32_t { SAMPLE_U8 = 0, SAMPLE_S16LE = 1, SAMPLE_S24LE = 2, SAMPLE_S32LE = 3, SAMPLE_F32LE = 4 };
enum AudioChannel : int32_t { MONO = 1, STEREO = 2, CHANNEL_16 = 16 };
enum ContentType : int32_t { CONTENT_TYPE_MUSIC = 2 };
enum StreamUsage : int32_t { STREAM_USAGE_MUSIC = 1 };
constexpr int32_t AUDIO_FLAG_NORMAL = 0;

enum RendererState : int32_t { RENDERER_PREPARED = 1 };
enum StateChangeCmdType : int32_t { CMD_FROM_CLIENT = 0 };
enum AudioVolumeType : int32_t { STREAM_MUSIC = 1 };
enum AudioRingerMode : int32_t { RINGER_MODE_NORMAL = 2 };
enum AudioScene : int32_t { AUDIO_SCENE_DEFAULT = 0 };
enum DeviceType : int32_t { DEVICE_TYPE_SPEAKER = 2 };
enum DeviceFlag : int32_t { OUTPUT_DEVICES_FLAG = 1 };

struct InterruptEvent {
    int32_t eventType = 0;
    int32_t forceType = 0;
    int32_t hintType = 0;
};

struct Timestamp {
    enum Timestampbase { MONOTONIC = 0 };
    uint64_t framePosition = 0;
    struct timespec time{};
};

struct AudioStreamInfo {
    AudioSamplingRate samplingRate = SAMPLE_RATE_48000;
    AudioEncodingType encoding = ENCODING_PCM;
    AudioSampleFormat format = SAMPLE_S16LE;
    AudioChannel channels = STEREO;
};
struct AudioRendererInfo {
    ContentType contentType = CONTENT_TYPE_MUSIC;
    StreamUsage streamUsage = STREAM_USAGE_MUSIC;
    int32_t rendererFlags = AUDIO_FLAG_NORMAL;
};
struct AudioRendererOptions {
    AudioStreamInfo streamInfo;
    AudioRendererInfo rendererInfo;
};

class AudioRendererCallback {
public:
    virtual ~AudioRendererCallback() = default;
    virtual void OnInterrupt(const InterruptEvent& ev) = 0;
    virtual void OnStateChange(const RendererState state, const StateChangeCmdType cmd) = 0;
};

class AudioRenderer {
public:
    virtual ~AudioRenderer() = default;
    static std::unique_ptr<AudioRenderer> Create(const AudioRendererOptions& opt);
    virtual int32_t SetRendererCallback(const std::shared_ptr<AudioRendererCallback>&) = 0;
    virtual bool Start() = 0;
    virtual bool Pause() = 0;
    virtual bool Stop() = 0;
    virtual bool Flush() = 0;
    virtual bool Drain() = 0;
    virtual bool Release() = 0;
    virtual int32_t Write(uint8_t* buffer, size_t bufferSize) = 0;
    virtual bool GetAudioPosition(Timestamp& ts, Timestamp::Timestampbase base) = 0;
    virtual int32_t GetLatency(uint64_t& latency) = 0;
    virtual int32_t GetBufferSize(size_t& bufferSize) = 0;
    virtual int32_t SetVolume(float volume) = 0;
    virtual int32_t GetAudioStreamId(uint32_t& sessionID) = 0;
};

struct DeviceStreamInfo {
    std::vector<AudioSamplingRate> samplingRate;
    std::vector<AudioChannel> channels;
    const std::vector<AudioChannel>& GetChannels() const { return channels; }
};
struct AudioDeviceDescriptor {
    int32_t deviceType_ = 0;
    int32_t deviceRole_ = 0;
    int32_t deviceId_ = 0;
    std::string deviceName_;
    std::string macAddress_;
    std::vector<DeviceStreamInfo> audioStreamInfo_;
};
class AudioSystemManager {
public:
    static AudioSystemManager* GetInstance() {
        static AudioSystemManager inst;
        return &inst;
    }
    int32_t GetVolume(AudioVolumeType) { return 0; }
    int32_t SetVolume(AudioVolumeType, int32_t) { return 0; }
    int32_t GetMaxVolume(AudioVolumeType) { return 15; }
    int32_t GetMinVolume(AudioVolumeType) { return 0; }
    bool IsStreamMute(AudioVolumeType) { return false; }
    int32_t SetMute(AudioVolumeType, bool) { return 0; }
    AudioRingerMode GetRingerMode() { return RINGER_MODE_NORMAL; }
    int32_t SetRingerMode(AudioRingerMode) { return 0; }
    AudioScene GetAudioScene() { return AUDIO_SCENE_DEFAULT; }
    int32_t SetAudioScene(AudioScene) { return 0; }
    bool IsDeviceActive(DeviceType) { return false; }
    int32_t SetDeviceActive(DeviceType, bool) { return 0; }
    DeviceType GetActiveOutputDevice() { return DEVICE_TYPE_SPEAKER; }
    bool IsMicrophoneMute() { return false; }
    int32_t SetMicrophoneMute(bool) { return 0; }
    bool IsStreamActive(AudioVolumeType) { return false; }
    std::vector<std::shared_ptr<AudioDeviceDescriptor>> GetDevices(DeviceFlag) { return {}; }
};

}  // namespace AudioStandard
}  // namespace OHOS

namespace host_audio_test {
using RendererFactory = std::function<std::unique_ptr<OHOS::AudioStandard::AudioRenderer>(
    const OHOS::AudioStandard::AudioRendererOptions&)>;
inline RendererFactory& rendererFactory() {
    static RendererFactory fn;
    return fn;
}
}  // namespace host_audio_test

#endif
"""

HARNESS_CPP = r"""
#include "audio_flinger_adapter.h"
#include "audio_output_registry.h"
#include "oh_adapter_log.h"
#include "oh_audio_port.h"
#include "oh_audio_track.h"
#include "host_oh_stubs.h"

#include <atomic>
#include <chrono>
#include <climits>
#include <condition_variable>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <linux/futex.h>
#include <memory>
#include <mutex>
#include <string>
#include <sys/syscall.h>
#include <thread>
#include <time.h>
#include <unistd.h>
#include <vector>

namespace OHOS::AudioStandard {
std::unique_ptr<AudioRenderer> AudioRenderer::Create(const AudioRendererOptions& opt) {
    auto& fn = ::host_audio_test::rendererFactory();
    return fn ? fn(opt) : nullptr;
}
}  // namespace OHOS::AudioStandard

namespace {

int64_t MonoNs() {
    struct timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

double NsToMs(int64_t ns) { return static_cast<double>(ns) / 1000000.0; }

int g_pass = 0;
int g_fail = 0;

void Check(bool cond, const char* id, const char* msg) {
    if (cond) {
        ++g_pass;
    } else {
        ++g_fail;
        std::fprintf(stderr, "FAIL %s: %s\n", id, msg);
    }
}

using ::adapter::audio::AudioFlingerAdapter;
using ::adapter::audio::AudioOutputRegistry;
using ::adapter::audio::OhAudioTrack;
using ::android::audio_track_cblk_t;
using ::android::media::AudioTimestampInternal;
using ::android::media::CreateTrackRequest;
using ::android::media::CreateTrackResponse;
using ::android::media::SharedFileRegion;
using ::android::media::audio::common::AudioChannelLayout;
using ::android::media::audio::common::AudioFormatType;
using ::android::media::audio::common::PcmType;

struct TrackMemoryView {
    audio_track_cblk_t* cblk = nullptr;
    uint8_t* buffers = nullptr;
    size_t frameCount = 0;
    size_t frameCountP2 = 0;
    size_t frameSize = 4;
};

TrackMemoryView GetTrackView(const ::android::sp<::android::media::IAudioTrack>& track,
                             size_t frameCount, size_t frameSize) {
    std::optional<SharedFileRegion> sfr;
    auto st = track->getCblk(&sfr);
    Check(st.isOk() && sfr.has_value() && sfr->hostMem != nullptr, "VIEW", "getCblk returned valid memory");
    TrackMemoryView v;
    v.cblk = static_cast<audio_track_cblk_t*>(sfr->hostMem->unsecurePointer());
    v.buffers = reinterpret_cast<uint8_t*>(v.cblk) + sizeof(audio_track_cblk_t);
    v.frameCount = frameCount;
    v.frameCountP2 = roundup(static_cast<unsigned>(frameCount));
    v.frameSize = frameSize;
    return v;
}

struct ProducerStats {
    double maxStallMs = 0.0;
    bool hitInvalid = false;
    bool timedOut = false;
    size_t framesWritten = 0;
};

// Blocking AudioTrackClientProxy-equivalent ring writer using real FUTEX_WAIT.
ProducerStats WriteFramesBlocking(const TrackMemoryView& v, size_t totalFrames, size_t chunkFrames,
                                  uint8_t fillByte, bool encodeSeq = false) {
    ProducerStats stats;
    std::vector<uint8_t> tmp(chunkFrames * v.frameSize, fillByte);
    size_t written = 0;
    size_t seqIndex = 0;
    size_t chunksSent = 0;

    while (written < totalFrames) {
        const size_t want = (totalFrames - written < chunkFrames) ? (totalFrames - written) : chunkFrames;
        if (encodeSeq) {
            uint32_t* words = reinterpret_cast<uint32_t*>(tmp.data());
            for (size_t i = 0; i < want; ++i) {
                words[i] = static_cast<uint32_t>(seqIndex + i);
            }
        }
        size_t chunkDone = 0;
        const int64_t chunkStartNs = MonoNs();
        while (chunkDone < want) {
            const int32_t flags = __atomic_load_n(&v.cblk->mFlags, __ATOMIC_ACQUIRE);
            if (flags & CBLK_INVALID) {
                stats.hitInvalid = true;
                return stats;
            }
            const int32_t front = __atomic_load_n(&v.cblk->u.mStreaming.mFront, __ATOMIC_ACQUIRE);
            const int32_t rear = __atomic_load_n(&v.cblk->u.mStreaming.mRear, __ATOMIC_RELAXED);
            const int32_t filled = rear - front;
            const size_t freeFrames = (filled < static_cast<int32_t>(v.frameCount))
                                          ? (v.frameCount - static_cast<size_t>(filled))
                                          : 0;
            if (freeFrames == 0) {
                const int32_t old = __atomic_fetch_and(&v.cblk->mFutex, ~android::CBLK_FUTEX_WAKE, __ATOMIC_SEQ_CST);
                if (!(old & android::CBLK_FUTEX_WAKE)) {
                    struct timespec ts{2, 0};
                    const long rc = syscall(__NR_futex, const_cast<int32_t*>(&v.cblk->mFutex),
                                            FUTEX_WAIT, old & ~android::CBLK_FUTEX_WAKE, &ts);
                    if (rc == -1 && errno == ETIMEDOUT) {
                        stats.timedOut = true;
                        return stats;
                    }
                }
                continue;
            }
            const size_t ridx = static_cast<size_t>(rear) & (v.frameCountP2 - 1);
            size_t part = v.frameCountP2 - ridx;
            if (part > freeFrames) part = freeFrames;
            if (part > want - chunkDone) part = want - chunkDone;
            std::memcpy(v.buffers + ridx * v.frameSize, tmp.data() + chunkDone * v.frameSize, part * v.frameSize);
            __atomic_store_n(&v.cblk->u.mStreaming.mRear, rear + static_cast<int32_t>(part), __ATOMIC_RELEASE);
            chunkDone += part;
        }
        const double stallMs = NsToMs(MonoNs() - chunkStartNs);
        // Skip the first buffer-fill burst (which fills empty ring immediately) or measure all chunks.
        if (chunksSent >= 4 && stallMs > stats.maxStallMs) {
            stats.maxStallMs = stallMs;
        }
        written += want;
        seqIndex += want;
        ++chunksSent;
    }
    stats.framesWritten = written;
    return stats;
}

bool WaitForDrained(const TrackMemoryView& v, int timeoutMs) {
    const int64_t deadline = MonoNs() + static_cast<int64_t>(timeoutMs) * 1000000LL;
    while (MonoNs() < deadline) {
        if (v.cblk->testDrained.load(std::memory_order_acquire)) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return v.cblk->testDrained.load(std::memory_order_acquire);
}

// Configurable fake OHOS::AudioStandard::AudioRenderer
struct FakeSinkControl {
    size_t bufferSizeBytes = 960 * 4;
    uint32_t streamId = 4201;
    bool startResult = true;
    bool burstyDmaMode = false;
    bool verifySeqWords = false;

    // Blocking/synchronization controls for T3:
    std::mutex mu;
    std::condition_variable cv;
    bool blockFirstWrite = false;
    bool unblockWrites = false;
    bool inBlockedWrite = false;
    bool unblockInPause = false;
    bool unblockInFlush = false;
    int sleepInWriteMs = 0;

    // Telemetry:
    std::atomic<uint64_t> totalBytesWritten{0};
    std::atomic<uint64_t> writeCalls{0};
    std::atomic<uint64_t> drainCalls{0};
    std::atomic<uint64_t> stopCalls{0};
    std::atomic<uint64_t> pauseCalls{0};
    std::atomic<uint64_t> flushCalls{0};
    std::atomic<uint64_t> releaseCalls{0};
    std::atomic<bool> seqMismatch{false};
    std::atomic<bool> writeCompletedBeforeDestroy{false};
    std::atomic<float> lastVolume{-1.0f};
    std::atomic<uint32_t> expectedSeqWord{0};
    std::vector<uint8_t> writtenFirstBytes;  // guarded by mu
};

class FakeOhAudioRenderer : public OHOS::AudioStandard::AudioRenderer {
public:
    explicit FakeOhAudioRenderer(std::shared_ptr<FakeSinkControl> ctrl)
        : mCtrl(std::move(ctrl)), mHeapGuard(4096, 0x7E) {}

    ~FakeOhAudioRenderer() override {
        // Poison guard before freeing so any UAF fails deterministically + under ASan.
        std::fill(mHeapGuard.begin(), mHeapGuard.end(), 0xDE);
    }

    int32_t SetRendererCallback(const std::shared_ptr<OHOS::AudioStandard::AudioRendererCallback>&) override {
        return 0;
    }
    bool Start() override { return mCtrl->startResult; }
    bool Pause() override {
        mCtrl->pauseCalls.fetch_add(1, std::memory_order_relaxed);
        bool shouldYield = false;
        {
            std::lock_guard<std::mutex> l(mCtrl->mu);
            if (mCtrl->unblockInPause) {
                mCtrl->unblockWrites = true;
                shouldYield = true;
            }
        }
        if (shouldYield) {
            mCtrl->cv.notify_all();
            // Give OhAudioSink time to wake and attempt another pop while Pause() holds mLock.
            std::this_thread::sleep_for(std::chrono::milliseconds(30));
        }
        return true;
    }
    bool Stop() override {
        mCtrl->stopCalls.fetch_add(1, std::memory_order_relaxed);
        return true;
    }
    bool Flush() override {
        mCtrl->flushCalls.fetch_add(1, std::memory_order_relaxed);
        bool shouldYield = false;
        {
            std::lock_guard<std::mutex> l(mCtrl->mu);
            if (mCtrl->unblockInFlush) {
                mCtrl->unblockWrites = true;
                shouldYield = true;
            }
        }
        if (shouldYield) {
            mCtrl->cv.notify_all();
            std::this_thread::sleep_for(std::chrono::milliseconds(30));
        }
        return true;
    }
    bool Drain() override {
        mCtrl->drainCalls.fetch_add(1, std::memory_order_relaxed);
        return true;
    }
    bool Release() override {
        mCtrl->releaseCalls.fetch_add(1, std::memory_order_relaxed);
        return true;
    }
    int32_t Write(uint8_t* buffer, size_t bufferSize) override {
        const uint64_t callNum = mCtrl->writeCalls.fetch_add(1, std::memory_order_acq_rel) + 1;

        if (mCtrl->sleepInWriteMs > 0) {
            {
                std::lock_guard<std::mutex> l(mCtrl->mu);
                mCtrl->inBlockedWrite = true;
            }
            mCtrl->cv.notify_all();
            std::this_thread::sleep_for(std::chrono::milliseconds(mCtrl->sleepInWriteMs));
            // Touch owned heap memory after sleeping: triggers ASan heap-use-after-free
            // if ~OhAudioTrack() tore down mRenderer before joining OhAudioSink!
            bool guardOk = !mHeapGuard.empty();
            for (uint8_t b : mHeapGuard) {
                if (b != 0x7E) guardOk = false;
            }
            if (guardOk) {
                mCtrl->writeCompletedBeforeDestroy.store(true, std::memory_order_release);
            }
        }

        if (mCtrl->blockFirstWrite && callNum == 1) {
            std::unique_lock<std::mutex> l(mCtrl->mu);
            mCtrl->inBlockedWrite = true;
            mCtrl->cv.notify_all();
            mCtrl->cv.wait_for(l, std::chrono::seconds(3), [&] { return mCtrl->unblockWrites; });
        }

        if (mCtrl->burstyDmaMode) {
            // Reproduce real OH ALSA primary_output: 12 fast spans (~0.2 ms each),
            // then a 235 ms DMA period block every 12th span.
            if (callNum % 12 == 0) {
                std::this_thread::sleep_for(std::chrono::milliseconds(235));
            } else {
                std::this_thread::sleep_for(std::chrono::microseconds(200));
            }
        }

        if (mCtrl->verifySeqWords && bufferSize >= 4) {
            const size_t words = bufferSize / 4;
            const uint32_t* p = reinterpret_cast<const uint32_t*>(buffer);
            uint32_t expect = mCtrl->expectedSeqWord.load(std::memory_order_relaxed);
            for (size_t i = 0; i < words; ++i) {
                if (p[i] != expect + static_cast<uint32_t>(i)) {
                    mCtrl->seqMismatch.store(true, std::memory_order_release);
                    break;
                }
            }
            mCtrl->expectedSeqWord.store(expect + static_cast<uint32_t>(words), std::memory_order_relaxed);
        }

        if (bufferSize > 0) {
            std::lock_guard<std::mutex> l(mCtrl->mu);
            mCtrl->writtenFirstBytes.push_back(buffer[0]);
        }
        mCtrl->totalBytesWritten.fetch_add(bufferSize, std::memory_order_release);
        return static_cast<int32_t>(bufferSize);
    }
    bool GetAudioPosition(OHOS::AudioStandard::Timestamp& ts,
                          OHOS::AudioStandard::Timestamp::Timestampbase) override {
        const uint64_t frames = mCtrl->totalBytesWritten.load(std::memory_order_acquire) / 4;
        ts.framePosition = frames > 960 ? frames - 960 : 0;
        clock_gettime(CLOCK_MONOTONIC, &ts.time);
        return true;
    }
    int32_t GetLatency(uint64_t& latency) override {
        latency = 105000;
        return 0;
    }
    int32_t GetBufferSize(size_t& bufferSize) override {
        bufferSize = mCtrl->bufferSizeBytes;
        return 0;
    }
    int32_t SetVolume(float volume) override {
        mCtrl->lastVolume.store(volume, std::memory_order_release);
        return 0;
    }
    int32_t GetAudioStreamId(uint32_t& sessionID) override {
        sessionID = mCtrl->streamId;
        return 0;
    }

private:
    std::shared_ptr<FakeSinkControl> mCtrl;
    std::vector<uint8_t> mHeapGuard;
};

CreateTrackRequest MakeStreamingRequest(int32_t sampleRate, int64_t frameCount, int32_t flags = 0) {
    CreateTrackRequest req;
    req.config.base.sampleRate = sampleRate;
    req.config.base.channelMask.tag = AudioChannelLayout::layoutMask;
    req.config.base.channelMask.mask = 0x3;  // stereo
    req.config.base.format.type = AudioFormatType::PCM;
    req.config.base.format.pcm = PcmType::INT_16_BIT;
    req.frameCount = frameCount;
    req.flags = flags;
    req.opPackageName = "rc73.host.test";
    return req;
}

// ---------------------------------------------------------------------------
// T1: 250 ms bursty OH sink simulation (2000 ms @ 48 kHz)
// ---------------------------------------------------------------------------
void RunT1() {
    auto ctrl = std::make_shared<FakeSinkControl>();
    ctrl->bufferSizeBytes = 960 * 4;
    ctrl->burstyDmaMode = true;
    ctrl->verifySeqWords = true;
    host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
        return std::make_unique<FakeOhAudioRenderer>(ctrl);
    };

    AudioFlingerAdapter af;
    CreateTrackResponse resp;
    auto st = af.createTrack(MakeStreamingRequest(48000, 960), &resp);
    Check(st.isOk() && resp.audioTrack != nullptr, "T1", "createTrack succeeded");
    Check(resp.frameCount == 3840, "T1", "4-span floor applied at 48 kHz (3840 frames)");

    auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);
    // Match AudioTrack transfer granularity (1 span = 960 frames, 20 ms) for cblk futex wakes.
    view.cblk->mMinimum = 960;
    int32_t startRc = -1;
    st = resp.audioTrack->start(&startRc);
    Check(st.isOk() && startRc == ::android::NO_ERROR, "T1", "start() succeeded");

    // Exercise volume forwarding via OhAudioSink (~0.5 gain: exp=6, mant=0 -> 0xC000).
    __atomic_store_n(&view.cblk->mVolumeLR, 0xC000C000u, __ATOMIC_RELEASE);

    const int64_t t0 = MonoNs();
    const size_t totalFrames = 100 * 960;  // 2000 ms @ 48 kHz
    const ProducerStats ps = WriteFramesBlocking(view, totalFrames, 960, 0x11, true);
    Check(!ps.hitInvalid && !ps.timedOut && ps.framesWritten == totalFrames, "T1", "all 96000 frames pushed");

    // Verify getTimestamp works without deadlocking while OH Write() is bursty.
    AudioTimestampInternal ts{};
    int32_t tsRc = -1;
    st = resp.audioTrack->getTimestamp(&ts, &tsRc);
    Check(st.isOk() && tsRc == ::android::NO_ERROR && ts.position >= 0, "T1", "getTimestamp succeeded");

    st = resp.audioTrack->stop();
    Check(st.isOk(), "T1", "stop() succeeded");
    const bool drained = WaitForDrained(view, 3000);
    const double wallMs = NsToMs(MonoNs() - t0);

    const uint64_t framesWrittenToOh = ctrl->totalBytesWritten.load(std::memory_order_acquire) / 4;
    const uint64_t underruns = view.cblk->testUnderrunEvents.load(std::memory_order_acquire);
    const float vol = ctrl->lastVolume.load(std::memory_order_acquire);

    std::printf("T1 metrics: maxStall=%.1fms wallMs=%.1fms framesWrittenToOh=%llu underruns=%llu vol=%.2f\n",
                ps.maxStallMs, wallMs, static_cast<unsigned long long>(framesWrittenToOh),
                static_cast<unsigned long long>(underruns), vol);

    Check(drained, "T1", "track drained cleanly after stop()");
    Check(ps.maxStallMs < 60.0, "T1", "maxStall < 60 ms despite 235 ms OH DMA sleeps");
    Check(underruns == 0, "T1", "zero underruns during 2000 ms bursty stream");
    Check(framesWrittenToOh == totalFrames, "T1", "framesWrittenToOh matches produced PCM exactly");
    Check(!ctrl->seqMismatch.load(std::memory_order_acquire), "T1", "PCM samples delivered in exact order");
    Check(wallMs >= 1850.0 && wallMs <= 2250.0, "T1", "wallMs within [1850, 2250] ms");
    Check(ctrl->drainCalls.load() == 1 && ctrl->stopCalls.load() == 1, "T1", "Drain+Stop called once");
    Check(vol > 0.45f && vol < 0.55f, "T1", "SetVolume forwarded through OhAudioSink");
    Check(view.cblk->testTsPublishes.load() >= 5, "T1", "periodic timestamps published");
}

// ---------------------------------------------------------------------------
// T2: 44.1 kHz & 48 kHz span pacing math + initial +spanNs tick delay
// ---------------------------------------------------------------------------
void RunT2() {
    auto runRate = [](int32_t rate, size_t expectedSpanFrames, size_t ohReportedBytes,
                      size_t numSpans, const char* tag) {
        auto ctrl = std::make_shared<FakeSinkControl>();
        ctrl->bufferSizeBytes = ohReportedBytes;
        host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
            return std::make_unique<FakeOhAudioRenderer>(ctrl);
        };

        AudioFlingerAdapter af;
        CreateTrackResponse resp;
        auto st = af.createTrack(MakeStreamingRequest(rate, static_cast<int64_t>(expectedSpanFrames)), &resp);
        Check(st.isOk() && resp.audioTrack != nullptr, tag, "createTrack succeeded");

        auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);
        // Pre-fill ring BEFORE start() so if nextTickNs failed to add +spanNs,
        // the pacer would drain immediately at t~0 ms instead of waiting 20 ms!
        const size_t prefillFrames = expectedSpanFrames * 2;
        const ProducerStats pre = WriteFramesBlocking(view, prefillFrames, expectedSpanFrames, 0x22);
        Check(pre.framesWritten == prefillFrames, tag, "prefill succeeded");

        const int64_t startNs = MonoNs();
        int32_t startRc = -1;
        st = resp.audioTrack->start(&startRc);
        Check(st.isOk() && startRc == ::android::NO_ERROR, tag, "start() succeeded");

        const size_t remFrames = (numSpans - 2) * expectedSpanFrames;
        const ProducerStats ps = WriteFramesBlocking(view, remFrames, expectedSpanFrames, 0x22);
        Check(!ps.hitInvalid && !ps.timedOut && ps.framesWritten == remFrames, tag, "remaining frames written");

        resp.audioTrack->stop();
        const bool drained = WaitForDrained(view, 2000);
        const double wallMs = NsToMs(MonoNs() - startNs);
        const int64_t firstRelNs = view.cblk->testFirstReleaseNs.load(std::memory_order_acquire);
        const double firstDrainMs = firstRelNs > 0 ? NsToMs(firstRelNs - startNs) : -1.0;
        const uint64_t framesWrittenToOh = ctrl->totalBytesWritten.load(std::memory_order_acquire) / 4;
        const uint64_t underruns = view.cblk->testUnderrunEvents.load(std::memory_order_acquire);
        const uint64_t writes = ctrl->writeCalls.load(std::memory_order_acquire);
        const double expectedMs = static_cast<double>(numSpans) * 20.0;

        std::printf("%s metrics: rate=%d span=%zu firstDrain=%.1fms wallMs=%.1fms frames=%llu writes=%llu underruns=%llu\n",
                    tag, rate, expectedSpanFrames, firstDrainMs, wallMs,
                    static_cast<unsigned long long>(framesWrittenToOh),
                    static_cast<unsigned long long>(writes),
                    static_cast<unsigned long long>(underruns));

        Check(drained, tag, "drained after stop()");
        Check(firstDrainMs >= 15.0, tag, "initial nextTickNs = NowNs() + spanNs delayed first drain >= 15 ms");
        Check(underruns == 0, tag, "zero underruns");
        Check(framesWrittenToOh == numSpans * expectedSpanFrames, tag, "exact total frames written to OH");
        Check(writes == numSpans, tag, "exact span-sized writes");
        Check(wallMs >= expectedMs * 0.85 && wallMs <= expectedMs * 1.30, tag, "wall time matches 20 ms/span pacing");
    };

    runRate(44100, 882, 882 * 4, 20, "T2_44100");
    runRate(44100, 882, 0, 12, "T2_44100_fallback");
    runRate(48000, 960, 960 * 4, 20, "T2_48000");
}

// ---------------------------------------------------------------------------
// T3: Pause / Flush stale-queue clear + blocked-Write teardown UAF safety
// ---------------------------------------------------------------------------
void RunT3() {
    // 3a: pause() clears queued stale chunks BEFORE OH Pause() unblocks Write().
    {
        auto ctrl = std::make_shared<FakeSinkControl>();
        ctrl->bufferSizeBytes = 960 * 4;
        ctrl->blockFirstWrite = true;
        ctrl->unblockInPause = true;
        host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
            return std::make_unique<FakeOhAudioRenderer>(ctrl);
        };

        AudioFlingerAdapter af;
        CreateTrackResponse resp;
        af.createTrack(MakeStreamingRequest(48000, 960), &resp);
        auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);
        int32_t rc = -1;
        resp.audioTrack->start(&rc);

        // Push 6 tagged spans (0xAA) into ring; span 1 blocks inside Write(), spans 2..6 queue up.
        std::thread prod([&] { WriteFramesBlocking(view, 6 * 960, 960, 0xAA); });
        {
            std::unique_lock<std::mutex> l(ctrl->mu);
            ctrl->cv.wait_for(l, std::chrono::seconds(2), [&] { return ctrl->inBlockedWrite; });
        }
        // Let pacer enqueue several stale 0xAA spans behind the blocked Write().
        std::this_thread::sleep_for(std::chrono::milliseconds(140));
        resp.audioTrack->pause();
        prod.join();

        size_t writesAfterPause = 0;
        {
            std::lock_guard<std::mutex> l(ctrl->mu);
            writesAfterPause = ctrl->writtenFirstBytes.size();
        }
        Check(writesAfterPause == 1, "T3_pause", "pause() cleared queued stale chunks before Pause() unblocked Write()");

        // Resume and write fresh 0x55 chunks; confirm only fresh 0x55 arrives next.
        // Client-side AudioTrack::flush() advances cblk->u.mStreaming.mFlush to mRear before binder flush().
        __atomic_store_n(&view.cblk->u.mStreaming.mFlush,
                         __atomic_load_n(&view.cblk->u.mStreaming.mRear, __ATOMIC_ACQUIRE),
                         __ATOMIC_RELEASE);
        resp.audioTrack->flush();
        resp.audioTrack->start(&rc);
        WriteFramesBlocking(view, 3 * 960, 960, 0x55);
        resp.audioTrack->stop();
        Check(WaitForDrained(view, 1500), "T3_pause", "resumed track drained cleanly");
        {
            std::lock_guard<std::mutex> l(ctrl->mu);
            Check(ctrl->writtenFirstBytes.size() == 4, "T3_pause", "1 pre-pause + 3 post-resume chunks written");
            bool freshOk = ctrl->writtenFirstBytes.size() == 4 &&
                           ctrl->writtenFirstBytes[0] == 0xAA &&
                           ctrl->writtenFirstBytes[1] == 0x55 &&
                           ctrl->writtenFirstBytes[2] == 0x55 &&
                           ctrl->writtenFirstBytes[3] == 0x55;
            Check(freshOk, "T3_pause", "no stale 0xAA leaked after pause/resume");
        }
    }

    // 3b: flush() on STOPPING (inactive for flush) clears queued stale chunks BEFORE OH Flush() unblocks Write().
    {
        auto ctrl = std::make_shared<FakeSinkControl>();
        ctrl->bufferSizeBytes = 960 * 4;
        ctrl->blockFirstWrite = true;
        ctrl->unblockInFlush = true;
        host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
            return std::make_unique<FakeOhAudioRenderer>(ctrl);
        };

        AudioFlingerAdapter af;
        CreateTrackResponse resp;
        af.createTrack(MakeStreamingRequest(48000, 960), &resp);
        auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);
        int32_t rc = -1;
        resp.audioTrack->start(&rc);

        std::thread prod([&] { WriteFramesBlocking(view, 6 * 960, 960, 0xBB); });
        {
            std::unique_lock<std::mutex> l(ctrl->mu);
            ctrl->cv.wait_for(l, std::chrono::seconds(2), [&] { return ctrl->inBlockedWrite; });
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(140));
        // Transition to STOPPING (not ACTIVE), then flush() must clear stale queued chunks before Flush().
        resp.audioTrack->stop();
        resp.audioTrack->flush();
        prod.join();

        size_t writesAfterFlush = 0;
        {
            std::lock_guard<std::mutex> l(ctrl->mu);
            writesAfterFlush = ctrl->writtenFirstBytes.size();
        }
        Check(writesAfterFlush == 1, "T3_flush", "flush() cleared queued stale chunks before Flush() unblocked Write()");
    }

    // 3c: ~OhAudioTrack() while Write() is actively sleeping 120 ms (ASan/UBSan UAF test).
    {
        auto ctrl = std::make_shared<FakeSinkControl>();
        ctrl->bufferSizeBytes = 960 * 4;
        ctrl->sleepInWriteMs = 120;
        host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
            return std::make_unique<FakeOhAudioRenderer>(ctrl);
        };

        {
            AudioFlingerAdapter af;
            CreateTrackResponse resp;
            af.createTrack(MakeStreamingRequest(48000, 960), &resp);
            auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);
            int32_t rc = -1;
            resp.audioTrack->start(&rc);
            WriteFramesBlocking(view, 2 * 960, 960, 0x33);

            std::unique_lock<std::mutex> l(ctrl->mu);
            ctrl->cv.wait_for(l, std::chrono::seconds(2), [&] { return ctrl->inBlockedWrite; });
            Check(ctrl->inBlockedWrite, "T3_uaf", "writer entered blocked Write()");
            // Destroy resp.audioTrack RIGHT NOW while Write() is mid-sleep!
        }

        Check(ctrl->writeCompletedBeforeDestroy.load(std::memory_order_acquire),
              "T3_uaf", "Write() finished on live mRenderer before teardownRenderer() destroyed it");
        Check(ctrl->releaseCalls.load() == 1, "T3_uaf", "mRenderer->Release() called exactly once");
    }

    // 3d: ~OhAudioTrack() during stop() drain wakes promptly without 1500 ms hang.
    {
        auto ctrl = std::make_shared<FakeSinkControl>();
        ctrl->bufferSizeBytes = 960 * 4;
        ctrl->sleepInWriteMs = 80;
        host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
            return std::make_unique<FakeOhAudioRenderer>(ctrl);
        };

        int64_t destroyStartNs = 0;
        {
            AudioFlingerAdapter af;
            CreateTrackResponse resp;
            af.createTrack(MakeStreamingRequest(48000, 960), &resp);
            auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);
            int32_t rc = -1;
            resp.audioTrack->start(&rc);
            WriteFramesBlocking(view, 960, 960, 0x44);
            {
                std::unique_lock<std::mutex> l(ctrl->mu);
                ctrl->cv.wait_for(l, std::chrono::seconds(2), [&] { return ctrl->inBlockedWrite; });
            }
            resp.audioTrack->stop();
            std::this_thread::sleep_for(std::chrono::milliseconds(30));
            destroyStartNs = MonoNs();
        }
        const double destroyMs = NsToMs(MonoNs() - destroyStartNs);
        Check(destroyMs < 500.0, "T3_stop_destroy", "~OhAudioTrack() during drain finished promptly without 1500 ms hang");
        Check(ctrl->writeCompletedBeforeDestroy.load(std::memory_order_acquire),
              "T3_stop_destroy", "in-flight Write() completed safely before destroy");
    }
}

// ---------------------------------------------------------------------------
// T4: start() failure sets CBLK_INVALID, wakes FUTEX_WAIT sleeper, logs stream/params
// ---------------------------------------------------------------------------
void RunT4() {
    {
        std::lock_guard<std::mutex> l(host_audio_test::logMutex());
        host_audio_test::warnLogs().clear();
    }
    auto ctrl = std::make_shared<FakeSinkControl>();
    ctrl->bufferSizeBytes = 960 * 4;
    ctrl->streamId = 7788;
    ctrl->startResult = false;
    host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
        return std::make_unique<FakeOhAudioRenderer>(ctrl);
    };

    AudioFlingerAdapter af;
    CreateTrackResponse resp;
    auto st = af.createTrack(MakeStreamingRequest(44100, 882), &resp);
    Check(st.isOk() && resp.audioTrack != nullptr, "T4", "createTrack succeeded");
    auto view = GetTrackView(resp.audioTrack, static_cast<size_t>(resp.frameCount), 4);

    // Park a real FUTEX_WAIT thread on mCblk->mFutex (simulating blocked AudioTrack.write).
    __atomic_store_n(&view.cblk->mFutex, 0, __ATOMIC_SEQ_CST);
    std::atomic<bool> waiterEntered{false};
    std::atomic<bool> waiterTimedOut{false};
    std::atomic<bool> waiterSawInvalid{false};
    std::atomic<int64_t> wakeElapsedNs{0};

    std::thread sleeper([&] {
        waiterEntered.store(true, std::memory_order_release);
        const int64_t w0 = MonoNs();
        struct timespec ts{1, 500000000};  // 1.5 s timeout
        const long rc = syscall(__NR_futex, const_cast<int32_t*>(&view.cblk->mFutex), FUTEX_WAIT, 0, &ts);
        wakeElapsedNs.store(MonoNs() - w0, std::memory_order_release);
        if (rc == -1 && errno == ETIMEDOUT) {
            waiterTimedOut.store(true, std::memory_order_release);
        }
        const int32_t flags = __atomic_load_n(&view.cblk->mFlags, __ATOMIC_ACQUIRE);
        if (flags & CBLK_INVALID) {
            waiterSawInvalid.store(true, std::memory_order_release);
        }
    });

    while (!waiterEntered.load(std::memory_order_acquire)) {
        std::this_thread::yield();
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(20));

    int32_t startRc = 0;
    st = resp.audioTrack->start(&startRc);
    sleeper.join();

    const int32_t flagsAfterFail = __atomic_load_n(&view.cblk->mFlags, __ATOMIC_ACQUIRE);
    const int32_t futexAfterFail = __atomic_load_n(&view.cblk->mFutex, __ATOMIC_ACQUIRE);
    const double wakeMs = NsToMs(wakeElapsedNs.load(std::memory_order_acquire));

    Check(st.isOk() && startRc == ::android::INVALID_OPERATION, "T4", "start() returns INVALID_OPERATION on OH Start failure");
    Check((flagsAfterFail & CBLK_INVALID) != 0, "T4", "CBLK_INVALID set on start() failure");
    Check((futexAfterFail & android::CBLK_FUTEX_WAKE) != 0, "T4", "CBLK_FUTEX_WAKE set on start() failure");
    Check(!waiterTimedOut.load() && wakeMs < 400.0, "T4", "FUTEX_WAIT sleeper woken promptly");
    Check(waiterSawInvalid.load(), "T4", "woken sleeper observed CBLK_INVALID");

    // Verify OhRendererImpl::Start() diagnostic warning in oh_audio_port.cpp.
    bool sawStartFailDiag = false;
    {
        std::lock_guard<std::mutex> l(host_audio_test::logMutex());
        for (const auto& line : host_audio_test::warnLogs()) {
            if (line.find("OH AudioRenderer::Start failed") != std::string::npos &&
                line.find("stream=7788") != std::string::npos &&
                line.find("rate=44100") != std::string::npos) {
                sawStartFailDiag = true;
            }
        }
    }
    Check(sawStartFailDiag, "T4", "oh_audio_port.cpp logged stream id and rate on Start() failure");

    // Verify subsequent successful start() clears CBLK_INVALID.
    ctrl->startResult = true;
    st = resp.audioTrack->start(&startRc);
    const int32_t flagsAfterOk = __atomic_load_n(&view.cblk->mFlags, __ATOMIC_ACQUIRE);
    Check(st.isOk() && startRc == ::android::NO_ERROR, "T4", "retry start() succeeded");
    Check((flagsAfterOk & CBLK_INVALID) == 0, "T4", "CBLK_INVALID cleared on retry start()");
}

// ---------------------------------------------------------------------------
// T5: AudioFlingerAdapter 4-span minFrames floor + AAudio burst / HAL methods
// ---------------------------------------------------------------------------
void RunT5() {
    auto ctrl = std::make_shared<FakeSinkControl>();
    host_audio_test::rendererFactory() = [ctrl](const OHOS::AudioStandard::AudioRendererOptions&) {
        return std::make_unique<FakeOhAudioRenderer>(ctrl);
    };

    AudioFlingerAdapter af;
    {
        CreateTrackResponse r48;
        auto st = af.createTrack(MakeStreamingRequest(48000, 960, AUDIO_OUTPUT_FLAG_FAST), &r48);
        Check(st.isOk() && r48.frameCount == 3840, "T5", "48 kHz floor == 3840 frames (4 spans)");
        Check((r48.flags & AUDIO_OUTPUT_FLAG_FAST) == 0, "T5", "AUDIO_OUTPUT_FLAG_FAST stripped");
    }
    {
        CreateTrackResponse r44;
        auto st = af.createTrack(MakeStreamingRequest(44100, 882), &r44);
        Check(st.isOk() && r44.frameCount == 3528, "T5", "44.1 kHz floor == 3528 frames (4 spans)");
    }
    {
        CreateTrackResponse r22;
        auto st = af.createTrack(MakeStreamingRequest(22050, 100), &r22);
        Check(st.isOk() && r22.frameCount == 1764, "T5", "22.05 kHz floor == 1764 frames (ceiling-rounded 4 spans)");
    }
    {
        CreateTrackResponse rBig;
        auto st = af.createTrack(MakeStreamingRequest(48000, 8192), &rBig);
        Check(st.isOk() && rBig.frameCount == 8192, "T5", "client request > floor is preserved");
    }
    {
        int64_t halFrames = 0;
        auto st = af.frameCountHAL(1, &halFrames);
        Check(st.isOk() && halFrames == AudioOutputRegistry::kAfFrameCount && halFrames == 960,
              "T5", "frameCountHAL returns kAfFrameCount (960)");
    }
    {
        int32_t burstCount = 0;
        auto st = af.getAAudioMixerBurstCount(&burstCount);
        Check(st.isOk() && burstCount == 2, "T5", "getAAudioMixerBurstCount returns 2");
    }
    {
        int32_t burstUsec = 0;
        auto st = af.getAAudioHardwareBurstMinUsec(&burstUsec);
        Check(st.isOk() && burstUsec == 20000, "T5", "getAAudioHardwareBurstMinUsec returns 20000");
    }
}

}  // namespace

int main(int argc, char** argv) {
    const std::string only = (argc >= 2) ? argv[1] : "";
    auto runIf = [&](const char* name, void (*fn)()) {
        if (only.empty() || only == name) {
            fn();
            std::printf("DONE %s (pass=%d fail=%d)\n", name, g_pass, g_fail);
        }
    };
    runIf("T1", RunT1);
    runIf("T2", RunT2);
    runIf("T3", RunT3);
    runIf("T4", RunT4);
    runIf("T5", RunT5);
    std::printf("HOST_AUDIO_METRONOME passed=%d failed=%d\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
"""


def write_stubs(stub_dir: Path) -> None:
    (stub_dir / "oh_adapter_log.h").write_text(STUB_OH_ADAPTER_LOG_H)
    (stub_dir / "host_android_stubs.h").write_text(STUB_ANDROID_BASE_H)
    (stub_dir / "host_oh_stubs.h").write_text(STUB_OH_AUDIO_H)

    android_wrappers = (
        "android/media/BnAudioTrack.h",
        "android/media/CreateTrackRequest.h",
        "android/media/BnAudioFlingerService.h",
        "android/media/IAudioFlingerClient.h",
        "audio_utils/minifloat.h",
        "binder/IMemory.h",
        "binder/MemoryBase.h",
        "binder/MemoryHeapBase.h",
        "media/AudioTimestamp.h",
        "media/ShmemCompat.h",
        "private/media/AudioTrackShared.h",
        "system/audio.h",
        "utils/RefBase.h",
    )
    for rel in android_wrappers:
        p = stub_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('#include "host_android_stubs.h"\n')

    oh_wrappers = (
        "audio_renderer.h",
        "audio_system_manager.h",
        "audio_stream_manager.h",
        "audio_info.h",
        "audio_stream_info.h",
        "audio_device_info.h",
        "audio_device_descriptor.h",
        "audio_interrupt_info.h",
        "audio_errors.h",
    )
    for rel in oh_wrappers:
        (stub_dir / rel).write_text('#include "host_oh_stubs.h"\n')


_SAN_CACHE = {}


def detect_sanitizers(cxx: str):
    if cxx in _SAN_CACHE:
        return _SAN_CACHE[cxx]
    flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"]
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "probe.cpp"
        exe = Path(td) / "probe"
        src.write_text("int main() { return 0; }\n")
        comp = subprocess.run([cxx, "-std=c++17", *flags, str(src), "-o", str(exe)],
                              capture_output=True, text=True, timeout=60)
        if comp.returncode != 0:
            _SAN_CACHE[cxx] = ([], {})
            return _SAN_CACHE[cxx]
        # Prefer leak detection when ptrace/LSan is permitted in the container/kernel.
        for lsan in ("1", "0"):
            env = dict(
                os.environ,
                ASAN_OPTIONS=f"detect_leaks={lsan}:abort_on_error=0:exitcode=23",
                UBSAN_OPTIONS="print_stacktrace=1",
            )
            run = subprocess.run([str(exe)], env=env, capture_output=True, text=True, timeout=30)
            if run.returncode == 0:
                _SAN_CACHE[cxx] = (flags, {
                    "ASAN_OPTIONS": env["ASAN_OPTIONS"],
                    "UBSAN_OPTIONS": env["UBSAN_OPTIONS"],
                })
                return _SAN_CACHE[cxx]
    _SAN_CACHE[cxx] = ([], {})
    return _SAN_CACHE[cxx]


class BuildEnv:
    """Compiles unchanged TUs once so baseline + all mutants reuse object files."""

    def __init__(self, cxx: str):
        self.cxx = cxx
        self.san_flags, self.san_env = detect_sanitizers(cxx)
        self._tmp = tempfile.TemporaryDirectory(prefix="host-audio-metronome-")
        self.tdir = Path(self._tmp.name)
        self.stub_dir = self.tdir / "stubs"
        self.src_dir = self.tdir / "src"
        self.stub_dir.mkdir()
        self.src_dir.mkdir()
        write_stubs(self.stub_dir)

        for fname in (
            "oh_audio_track.h",
            "oh_audio_track.cpp",
            "audio_flinger_adapter.h",
            "audio_flinger_adapter.cpp",
            "audio_output_registry.h",
            "oh_audio_port.h",
            "oh_audio_port.cpp",
        ):
            (self.src_dir / fname).write_text((AUDIO_JNI / fname).read_text())

        self.harness = self.tdir / "harness.cpp"
        self.harness.write_text(HARNESS_CPP)
        self.common = [
            cxx, "-std=c++17", "-O1", "-g", "-fno-exceptions", "-pthread",
            "-Wall", "-Wextra", "-Werror",
            f"-I{self.src_dir}", f"-I{self.stub_dir}",
            *self.san_flags,
        ]
        self.tu_spec = {
            TRACK_CPP: (self.src_dir / "oh_audio_track.cpp", []),
            PORT_CPP: (self.src_dir / "oh_audio_port.cpp", []),
            ADAPTER_CPP: (self.src_dir / "audio_flinger_adapter.cpp", ["-Wno-unused-parameter"]),
            "harness": (self.harness, []),
        }
        self.base_objs = {}

    def close(self):
        self._tmp.cleanup()

    def _compile_tu(self, src_path: Path, obj_path: Path, extra: list):
        r = subprocess.run([*self.common, *extra, "-c", str(src_path), "-o", str(obj_path)],
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return f"COMPILE FAILED ({src_path.name}):\n{r.stderr[-3000:]}"
        return None

    def compile_baseline(self):
        for key, (src_path, extra) in self.tu_spec.items():
            obj = self.tdir / f"base_{src_path.stem}.o"
            err = self._compile_tu(src_path, obj, extra)
            if err:
                return err
            self.base_objs[key] = obj
        return None

    def run_variant(self, tag: str, overrides: dict, case_filter: str = ""):
        objs = []
        for key, (src_path, extra) in self.tu_spec.items():
            if key in overrides:
                mut_src = self.tdir / f"{tag}_{src_path.name}"
                mut_obj = self.tdir / f"{tag}_{src_path.stem}.o"
                mut_src.write_text(overrides[key])
                err = self._compile_tu(mut_src, mut_obj, extra)
                if err:
                    return 2, "", err
                objs.append(str(mut_obj))
            else:
                objs.append(str(self.base_objs[key]))
        exe = self.tdir / f"bin_{tag}"
        link = subprocess.run([self.cxx, "-pthread", *self.san_flags, *objs, "-o", str(exe)],
                              capture_output=True, text=True, timeout=60)
        if link.returncode != 0:
            return 2, "", f"LINK FAILED:\n{link.stderr[-3000:]}"
        env = dict(os.environ, **self.san_env)
        cmd = [str(exe)] + ([case_filter] if case_filter else [])
        run = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30)
        return run.returncode, run.stdout, run.stderr


def check_anchors_only() -> None:
    if mutanchors is None:
        raise RuntimeError("mutation checks require mutanchors.py")
    cache = {}
    for name, rel, old, _, _ in MUTANTS:
        if rel not in cache:
            cache[rel] = (ROOT / rel).read_text()
        mutanchors.check(name, cache[rel], old)
    mutanchors.done(len(MUTANTS))


def main() -> int:
    mutate = "--selftest-mutations" in sys.argv
    if mutate and os.environ.get("NH_MUT_ANCHORS_ONLY") == "1":
        check_anchors_only()
        return 0

    hostreq.require_linux(Path(__file__).name, "futex/prctl in oh_audio_track.cpp")
    cxx = shutil.which("g++") or shutil.which("clang++") or shutil.which("c++")
    if cxx is None:
        hostreq.skip(Path(__file__).name, "no C++ compiler (g++/clang++)")

    env = BuildEnv(cxx)
    try:
        print(f"compiler={cxx} sanitizers={' '.join(env.san_flags) if env.san_flags else 'none'} "
              f"asan={env.san_env.get('ASAN_OPTIONS', 'none')}", flush=True)
        cerr = env.compile_baseline()
        if cerr:
            print(cerr, file=sys.stderr)
            return 1

        rc, out, err = env.run_variant("base", {})
        if out:
            print(out, end="")
        if err:
            print(err, end="", file=sys.stderr)
        if rc != 0:
            print(f"FAIL baseline rc={rc}", file=sys.stderr)
            return 1

        if not mutate:
            return 0

        if mutanchors is None:
            raise RuntimeError("mutation checks require mutanchors.py")

        killed = 0
        for idx, (name, rel, old, new, case_id) in enumerate(MUTANTS, 1):
            orig = (ROOT / rel).read_text()
            if not mutanchors.check(name, orig, old):
                print(f"BADPAT {name}: anchor did not match exactly once in {rel}", file=sys.stderr)
                return 1
            mutated = orig.replace(old, new, 1)
            mrc, mout, merr = env.run_variant(f"m{idx}", {rel: mutated}, case_filter=case_id)
            if mrc == 0:
                print(f"SURVIVED {name} (case {case_id}):\n{mout}", file=sys.stderr)
                return 1
            reason = (merr.strip().splitlines()[0] if merr.strip() else f"rc={mrc}")[:140]
            print(f"KILLED {name} ({case_id}, rc={mrc}): {reason}", flush=True)
            killed += 1

        print(f"MUTATIONS PASS: {killed}/{len(MUTANTS)} killed", flush=True)
        return 0
    finally:
        env.close()


if __name__ == "__main__":
    sys.exit(main())
