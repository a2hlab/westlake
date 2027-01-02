/*
 * oh_sound_pool.cpp
 *
 * FFmpeg + SoundPoolEngine + Android AudioTrack backed android.media.SoundPool
 * JNI bridge. Unblocks apps and games using SoundPool (OGG/Vorbis, WAV, MP3,
 * AAC, FLAC, Opus) without requiring AOSP's absent media.extractor Binder
 * service (`MediaExtractorFactory: extractor service not running`).
 */

#include "oh_media_bridge_common.h"
#include "sound_pool_mixer.h"

#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

static const char* kTag = "OH_SoundPool";

namespace oh_media {

namespace {

constexpr jint kSampleLoaded = 1;
constexpr int kOutputSampleRate = SoundBuffer::kSampleRate;  // 48000 Hz
constexpr int kOutputChannels = SoundBuffer::kChannels;      // Stereo
constexpr size_t kChunkFrames = 960;                         // 20 ms @ 48 kHz
constexpr int kIdleReleaseChunks = 8;                        // ~160 ms grace before AudioTrack stop
// Cap decoded PCM at 60 s stereo @ 48 kHz (~11.5 MB) to protect memory while
// easily accommodating ambient loops and game sound effects.
constexpr size_t kMaxDecodedSamples =
    static_cast<size_t>(kOutputSampleRate) * 60 * static_cast<size_t>(kOutputChannels);

jfieldID gFidNativeContext = nullptr;
jmethodID gMidPostEvent = nullptr;

struct DecodeJob {
    int soundId = 0;
    int dupFd = -1;
    int64_t offset = 0;
    int64_t length = 0;
};

std::shared_ptr<SoundBuffer> decodeFdToStereo48k(int dupFd, int64_t offset, int64_t length) {
    AVFormatContext* fmtCtx = nullptr;
    CustomAvioHandle* avioHandle = nullptr;
    int rc = openAvFormatFromFd(dupFd, offset, length, &fmtCtx, &avioHandle);
    if (rc < 0 || !fmtCtx) {
        MBLOGW(kTag, "decodeFdToStereo48k: openAvFormatFromFd failed rc=%d", rc);
        return nullptr;
    }

    int audioIdx = -1;
    for (unsigned i = 0; i < fmtCtx->nb_streams; ++i) {
        if (fmtCtx->streams[i] && fmtCtx->streams[i]->codecpar &&
            fmtCtx->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_AUDIO) {
            audioIdx = static_cast<int>(i);
            break;
        }
    }
    if (audioIdx < 0) {
        avformat_close_input(&fmtCtx);
        delete avioHandle;
        return nullptr;
    }

    AVCodecParameters* par = fmtCtx->streams[audioIdx]->codecpar;
    const AVCodec* codec = avcodec_find_decoder(par->codec_id);
    if (!codec) {
        MBLOGW(kTag, "decodeFdToStereo48k: no decoder for codec_id=%d", static_cast<int>(par->codec_id));
        avformat_close_input(&fmtCtx);
        delete avioHandle;
        return nullptr;
    }

    AVCodecContext* dec = avcodec_alloc_context3(codec);
    if (!dec || avcodec_parameters_to_context(dec, par) < 0 || avcodec_open2(dec, codec, nullptr) < 0) {
        if (dec) avcodec_free_context(&dec);
        avformat_close_input(&fmtCtx);
        delete avioHandle;
        return nullptr;
    }

    auto outBuf = std::make_shared<SoundBuffer>();
    AVPacket* pkt = av_packet_alloc();
    AVFrame* frame = av_frame_alloc();
    SwrContext* swr = nullptr;
    int swrInFmt = AV_SAMPLE_FMT_NONE;
    int swrInSr = 0;
    int swrInCh = 0;
    int64_t swrInLayout = 0;

    auto ensureSwr = [&](int inFmt, int inSr, int inCh, int64_t inLayout) -> bool {
        if (swr && swrInFmt == inFmt && swrInSr == inSr && swrInCh == inCh && swrInLayout == inLayout) {
            return true;
        }
        if (swr) swr_free(&swr);
        swr = ffAllocSwrToS16(kOutputChannels, kOutputSampleRate, inLayout, inCh,
                              static_cast<AVSampleFormat>(inFmt), inSr);
        if (!swr || swr_init(swr) < 0) {
            if (swr) swr_free(&swr);
            return false;
        }
        swrInFmt = inFmt;
        swrInSr = inSr;
        swrInCh = inCh;
        swrInLayout = inLayout;
        return true;
    };

    std::vector<int16_t> tmpPcm;
    auto drainFrame = [&](AVFrame* f) {
        if (!f || f->nb_samples <= 0 || !f->extended_data) return;
        if (outBuf->samples.size() >= kMaxDecodedSamples) return;
        int inFmt = (f->format != AV_SAMPLE_FMT_NONE) ? f->format : dec->sample_fmt;
        int inSr = f->sample_rate > 0 ? f->sample_rate : (dec->sample_rate > 0 ? dec->sample_rate : kOutputSampleRate);
        int fCh = ffGetChannels(f);
        int dCh = ffGetChannels(dec);
        int inCh = fCh > 0 ? fCh : (dCh > 0 ? dCh : kOutputChannels);
        int64_t inLayout = ffGetChannelLayoutMask(f) ? ffGetChannelLayoutMask(f) : ffGetChannelLayoutMask(dec);
        if (!ensureSwr(inFmt, inSr, inCh, inLayout)) return;

        int64_t delay = swr_get_delay(swr, inSr);
        if (delay < 0) delay = 0;
        int64_t maxOut = av_rescale_rnd(delay + f->nb_samples, kOutputSampleRate, inSr, AV_ROUND_UP);
        if (maxOut <= 0 || maxOut > 4 * 1024 * 1024) return;

        size_t needSamples = static_cast<size_t>(maxOut) * static_cast<size_t>(kOutputChannels);
        if (tmpPcm.size() < needSamples) tmpPcm.resize(needSamples);
        uint8_t* outPtr[1] = {reinterpret_cast<uint8_t*>(tmpPcm.data())};
        int gotFrames = swr_convert(swr, outPtr, static_cast<int>(maxOut),
                                    const_cast<const uint8_t**>(f->extended_data), f->nb_samples);
        if (gotFrames > 0) {
            size_t gotSamples = static_cast<size_t>(gotFrames) * static_cast<size_t>(kOutputChannels);
            size_t remain = kMaxDecodedSamples - outBuf->samples.size();
            size_t take = std::min(gotSamples, remain);
            outBuf->samples.insert(outBuf->samples.end(), tmpPcm.begin(), tmpPcm.begin() + take);
        }
    };

    while (pkt && frame && outBuf->samples.size() < kMaxDecodedSamples) {
        int r = av_read_frame(fmtCtx, pkt);
        if (r < 0) break;
        if (pkt->stream_index == audioIdx) {
            if (avcodec_send_packet(dec, pkt) == 0) {
                while (avcodec_receive_frame(dec, frame) == 0) {
                    drainFrame(frame);
                    av_frame_unref(frame);
                }
            }
        }
        av_packet_unref(pkt);
    }

    // Flush decoder and resampler tails.
    if (frame && outBuf->samples.size() < kMaxDecodedSamples) {
        avcodec_send_packet(dec, nullptr);
        while (avcodec_receive_frame(dec, frame) == 0) {
            drainFrame(frame);
            av_frame_unref(frame);
        }
    }
    if (swr && outBuf->samples.size() < kMaxDecodedSamples) {
        int64_t delay = swr_get_delay(swr, kOutputSampleRate);
        if (delay > 0 && delay <= 4 * 1024 * 1024) {
            size_t needSamples = static_cast<size_t>(delay) * static_cast<size_t>(kOutputChannels);
            if (tmpPcm.size() < needSamples) tmpPcm.resize(needSamples);
            uint8_t* outPtr[1] = {reinterpret_cast<uint8_t*>(tmpPcm.data())};
            int gotFrames = swr_convert(swr, outPtr, static_cast<int>(delay), nullptr, 0);
            if (gotFrames > 0) {
                size_t gotSamples = static_cast<size_t>(gotFrames) * static_cast<size_t>(kOutputChannels);
                size_t remain = kMaxDecodedSamples - outBuf->samples.size();
                size_t take = std::min(gotSamples, remain);
                outBuf->samples.insert(outBuf->samples.end(), tmpPcm.begin(), tmpPcm.begin() + take);
            }
        }
    }

    if (swr) swr_free(&swr);
    if (frame) av_frame_free(&frame);
    if (pkt) av_packet_free(&pkt);
    avcodec_free_context(&dec);
    avformat_close_input(&fmtCtx);
    delete avioHandle;

    if (outBuf->frameCount() == 0) return nullptr;
    return outBuf;
}

struct SoundPoolCtx {
    SoundPoolEngine engine;
    jweak weakThis = nullptr;
    jobject audioAttributes = nullptr;

    std::mutex decodeMu;
    std::condition_variable decodeCv;
    std::deque<DecodeJob> decodeQueue;
    std::vector<std::thread> decodeWorkers;

    std::mutex mixerMu;
    std::condition_variable mixerCv;
    std::thread mixerThread;

    std::atomic<bool> stopRequested{false};

    SoundPoolCtx(int maxStreams, jweak weakRef, jobject attrGlobal)
        : engine(maxStreams), weakThis(weakRef), audioAttributes(attrGlobal) {
        constexpr int kNumDecodeWorkers = 2;
        decodeWorkers.reserve(kNumDecodeWorkers);
        for (int i = 0; i < kNumDecodeWorkers; ++i) {
            decodeWorkers.emplace_back([this] { decodeLoop(); });
        }
        mixerThread = std::thread([this] { mixerLoop(); });
    }

    ~SoundPoolCtx() {
        shutdown();
    }

    void wakeMixer() {
        mixerCv.notify_all();
    }

    void enqueueDecode(DecodeJob job) {
        {
            std::lock_guard<std::mutex> lk(decodeMu);
            if (stopRequested.load()) {
                if (job.dupFd >= 0) ::close(job.dupFd);
                return;
            }
            decodeQueue.push_back(job);
        }
        decodeCv.notify_one();
    }

    void postLoadedEvent(int soundId, int status) {
        if (!weakThis || !gMidPostEvent || stopRequested.load()) return;
        JniEnvGuard guard;
        if (!guard.valid()) return;
        JNIEnv* env = guard.env();
        jobject localThis = env->NewLocalRef(weakThis);
        if (!localThis) return;
        env->CallVoidMethod(localThis, gMidPostEvent, kSampleLoaded,
                            static_cast<jint>(soundId), static_cast<jint>(status), nullptr);
        if (env->ExceptionCheck()) env->ExceptionClear();
        env->DeleteLocalRef(localThis);
    }

    void decodeLoop() {
        while (true) {
            DecodeJob job;
            {
                std::unique_lock<std::mutex> lk(decodeMu);
                decodeCv.wait(lk, [this] {
                    return stopRequested.load() || !decodeQueue.empty();
                });
                if (stopRequested.load()) break;
                job = decodeQueue.front();
                decodeQueue.pop_front();
            }

            std::shared_ptr<SoundBuffer> buf = decodeFdToStereo48k(job.dupFd, job.offset, job.length);
            if (job.dupFd >= 0) ::close(job.dupFd);

            if (stopRequested.load()) break;
            if (buf && buf->frameCount() > 0) {
                engine.registerSound(job.soundId, buf);
                MBLOGI(kTag, "loaded soundId=%d frames=%zu (48kHz stereo)", job.soundId, buf->frameCount());
                postLoadedEvent(job.soundId, 0);
            } else {
                MBLOGW(kTag, "failed to decode soundId=%d", job.soundId);
                postLoadedEvent(job.soundId, -1);
            }
        }
    }

    jobject createAudioTrackLocked(JNIEnv* env,
                                   jmethodID* outPlay,
                                   jmethodID* outStop,
                                   jmethodID* outRelease,
                                   jmethodID* outWrite) {
        jclass atCls = env->FindClass("android/media/AudioTrack");
        if (!atCls) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            return nullptr;
        }
        constexpr jint kChStereo = 12;      // AudioFormat.CHANNEL_OUT_STEREO
        constexpr jint kEncPcm16 = 2;       // AudioFormat.ENCODING_PCM_16BIT
        constexpr jint kModeStream = 1;     // AudioTrack.MODE_STREAM
        constexpr jint kStreamMusic = 3;    // AudioManager.STREAM_MUSIC

        jmethodID midMinBuf = env->GetStaticMethodID(atCls, "getMinBufferSize", "(III)I");
        *outPlay = env->GetMethodID(atCls, "play", "()V");
        *outStop = env->GetMethodID(atCls, "stop", "()V");
        *outRelease = env->GetMethodID(atCls, "release", "()V");
        *outWrite = env->GetMethodID(atCls, "write", "([BII)I");

        jint minBuf = midMinBuf
            ? env->CallStaticIntMethod(atCls, midMinBuf, kOutputSampleRate, kChStereo, kEncPcm16)
            : 16384;
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
            minBuf = 16384;
        }
        if (minBuf < 15360) minBuf = 15360;  // >= 4 x 20ms spans (3840 bytes each)

        jobject track = nullptr;
        // Prefer AudioAttributes constructor when valid AudioAttributes were provided.
        if (audioAttributes) {
            jclass afBuilderCls = env->FindClass("android/media/AudioFormat$Builder");
            jclass attrCls = env->FindClass("android/media/AudioAttributes");
            if (afBuilderCls && attrCls && env->IsInstanceOf(audioAttributes, attrCls)) {
                jmethodID midBInit = env->GetMethodID(afBuilderCls, "<init>", "()V");
                jmethodID midSetSr = env->GetMethodID(afBuilderCls, "setSampleRate",
                                                      "(I)Landroid/media/AudioFormat$Builder;");
                jmethodID midSetCh = env->GetMethodID(afBuilderCls, "setChannelMask",
                                                      "(I)Landroid/media/AudioFormat$Builder;");
                jmethodID midSetEnc = env->GetMethodID(afBuilderCls, "setEncoding",
                                                       "(I)Landroid/media/AudioFormat$Builder;");
                jmethodID midBuild = env->GetMethodID(afBuilderCls, "build",
                                                      "()Landroid/media/AudioFormat;");
                jmethodID midAtAttr = env->GetMethodID(
                    atCls, "<init>",
                    "(Landroid/media/AudioAttributes;Landroid/media/AudioFormat;III)V");
                if (midBInit && midSetSr && midSetCh && midSetEnc && midBuild && midAtAttr) {
                    jobject b = env->NewObject(afBuilderCls, midBInit);
                    if (b) {
                        jobject b1 = env->CallObjectMethod(b, midSetSr, kOutputSampleRate);
                        jobject b2 = b1 ? env->CallObjectMethod(b1, midSetCh, kChStereo) : nullptr;
                        jobject b3 = b2 ? env->CallObjectMethod(b2, midSetEnc, kEncPcm16) : nullptr;
                        jobject fmt = b3 ? env->CallObjectMethod(b3, midBuild) : nullptr;
                        if (fmt && !env->ExceptionCheck()) {
                            track = env->NewObject(atCls, midAtAttr, audioAttributes, fmt,
                                                   minBuf * 2, kModeStream, 0 /* SESSION_ID_GENERATE */);
                        }
                        if (env->ExceptionCheck()) {
                            env->ExceptionClear();
                            track = nullptr;
                        }
                        if (fmt) env->DeleteLocalRef(fmt);
                        if (b3 && b3 != b2) env->DeleteLocalRef(b3);
                        if (b2 && b2 != b1) env->DeleteLocalRef(b2);
                        if (b1 && b1 != b) env->DeleteLocalRef(b1);
                        env->DeleteLocalRef(b);
                    }
                }
            }
            if (afBuilderCls) env->DeleteLocalRef(afBuilderCls);
            if (attrCls) env->DeleteLocalRef(attrCls);
            if (env->ExceptionCheck()) env->ExceptionClear();
        }

        // Fallback to standard STREAM_MUSIC AudioTrack constructor (same path as MediaPlayer).
        if (!track) {
            jmethodID midInit = env->GetMethodID(atCls, "<init>", "(IIIIII)V");
            if (midInit) {
                track = env->NewObject(atCls, midInit, kStreamMusic, kOutputSampleRate,
                                       kChStereo, kEncPcm16, minBuf * 2, kModeStream);
                if (env->ExceptionCheck()) {
                    env->ExceptionClear();
                    track = nullptr;
                }
            }
        }

        if (track && *outPlay) {
            env->CallVoidMethod(track, *outPlay);
            if (env->ExceptionCheck()) {
                env->ExceptionClear();
                if (*outRelease) env->CallVoidMethod(track, *outRelease);
                if (env->ExceptionCheck()) env->ExceptionClear();
                env->DeleteLocalRef(track);
                track = nullptr;
            }
        }
        env->DeleteLocalRef(atCls);
        return track;
    }

    void mixerLoop() {
        JniEnvGuard guard;
        if (!guard.valid()) return;
        JNIEnv* env = guard.env();

        jobject track = nullptr;
        jmethodID midPlay = nullptr, midStop = nullptr, midRelease = nullptr, midWrite = nullptr;
        std::vector<int16_t> mixBuf(kChunkFrames * kOutputChannels, 0);
        const jint chunkBytes = static_cast<jint>(mixBuf.size() * sizeof(int16_t));
        jbyteArray jChunk = env->NewByteArray(chunkBytes);
        if (!jChunk) return;

        auto releaseTrack = [&]() {
            if (!track) return;
            if (midStop) env->CallVoidMethod(track, midStop);
            if (midRelease) env->CallVoidMethod(track, midRelease);
            if (env->ExceptionCheck()) env->ExceptionClear();
            env->DeleteLocalRef(track);
            track = nullptr;
        };

        int idleChunks = 0;
        while (!stopRequested.load()) {
            if (!engine.hasActiveStreams()) {
                if (track && ++idleChunks < kIdleReleaseChunks) {
                    std::fill(mixBuf.begin(), mixBuf.end(), static_cast<int16_t>(0));
                    env->SetByteArrayRegion(jChunk, 0, chunkBytes,
                                            reinterpret_cast<const jbyte*>(mixBuf.data()));
                    env->CallIntMethod(track, midWrite, jChunk, 0, chunkBytes);
                    if (env->ExceptionCheck()) {
                        env->ExceptionClear();
                        releaseTrack();
                    }
                    continue;
                }
                releaseTrack();
                idleChunks = 0;
                std::unique_lock<std::mutex> lk(mixerMu);
                mixerCv.wait(lk, [this] {
                    return stopRequested.load() || engine.hasActiveStreams();
                });
                continue;
            }

            idleChunks = 0;
            if (!track) {
                track = createAudioTrackLocked(env, &midPlay, &midStop, &midRelease, &midWrite);
                if (!track || !midWrite) {
                    releaseTrack();
                    std::this_thread::sleep_for(std::chrono::milliseconds(20));
                    continue;
                }
            }

            size_t mixed = engine.mixFrames(mixBuf.data(), kChunkFrames);
            if (mixed == 0) continue;

            env->SetByteArrayRegion(jChunk, 0, chunkBytes,
                                    reinterpret_cast<const jbyte*>(mixBuf.data()));
            jint written = env->CallIntMethod(track, midWrite, jChunk, 0, chunkBytes);
            if (env->ExceptionCheck() || written < 0) {
                if (env->ExceptionCheck()) env->ExceptionClear();
                releaseTrack();
                std::this_thread::sleep_for(std::chrono::milliseconds(10));
            }
        }

        releaseTrack();
        env->DeleteLocalRef(jChunk);
    }

    void shutdown() {
        bool alreadyStopped = stopRequested.exchange(true);
        if (alreadyStopped) return;

        engine.clearAll();
        {
            std::lock_guard<std::mutex> lk(decodeMu);
            while (!decodeQueue.empty()) {
                if (decodeQueue.front().dupFd >= 0) ::close(decodeQueue.front().dupFd);
                decodeQueue.pop_front();
            }
        }
        decodeCv.notify_all();
        mixerCv.notify_all();

        for (auto& w : decodeWorkers) {
            if (w.joinable()) w.join();
        }
        decodeWorkers.clear();
        if (mixerThread.joinable()) mixerThread.join();

        JniEnvGuard guard;
        if (guard.valid()) {
            JNIEnv* env = guard.env();
            if (weakThis) {
                env->DeleteWeakGlobalRef(weakThis);
                weakThis = nullptr;
            }
            if (audioAttributes) {
                env->DeleteGlobalRef(audioAttributes);
                audioAttributes = nullptr;
            }
        }
    }
};

SoundPoolCtx* getCtx(JNIEnv* env, jobject thiz) {
    if (!gFidNativeContext) return nullptr;
    return reinterpret_cast<SoundPoolCtx*>(static_cast<uintptr_t>(
        env->GetLongField(thiz, gFidNativeContext)));
}

void setCtx(JNIEnv* env, jobject thiz, SoundPoolCtx* ctx) {
    if (gFidNativeContext) {
        env->SetLongField(thiz, gFidNativeContext,
                          static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx)));
    }
}

jint JniNativeSetup(JNIEnv* env, jobject thiz, jint maxStreams, jobject attributes, jstring /*opPackageName*/) {
    if (auto* prev = getCtx(env, thiz)) {
        setCtx(env, thiz, nullptr);
        delete prev;
    }
    jweak weakRef = env->NewWeakGlobalRef(thiz);
    jobject attrGlobal = attributes ? env->NewGlobalRef(attributes) : nullptr;
    auto* ctx = new SoundPoolCtx(static_cast<int>(maxStreams), weakRef, attrGlobal);
    setCtx(env, thiz, ctx);
    MBLOGI(kTag, "native_setup: maxStreams=%d ctx=%p", static_cast<int>(maxStreams), ctx);
    return 0;
}

void JniNativeRelease(JNIEnv* env, jobject thiz) {
    auto* ctx = getCtx(env, thiz);
    setCtx(env, thiz, nullptr);
    delete ctx;
}

jint JniLoad(JNIEnv* env, jobject thiz, jobject fdObj, jlong offset, jlong length, jint /*priority*/) {
    auto* ctx = getCtx(env, thiz);
    if (!ctx || !fdObj) return 0;
    int rawFd = getFdFromFileDescriptor(env, fdObj);
    if (rawFd < 0) return 0;
    // Duplicate immediately: Java closes the caller's AssetFileDescriptor after _load returns.
    int dupFd = dup(rawFd);
    if (dupFd < 0) return 0;

    int soundId = ctx->engine.allocateSoundId();
    DecodeJob job;
    job.soundId = soundId;
    job.dupFd = dupFd;
    job.offset = static_cast<int64_t>(offset);
    job.length = static_cast<int64_t>(length);
    ctx->enqueueDecode(job);
    return static_cast<jint>(soundId);
}

jboolean JniUnload(JNIEnv* env, jobject thiz, jint soundId) {
    auto* ctx = getCtx(env, thiz);
    if (!ctx) return JNI_FALSE;
    return ctx->engine.unloadSound(static_cast<int>(soundId)) ? JNI_TRUE : JNI_FALSE;
}

jint JniPlay(JNIEnv* env, jobject thiz, jint soundId, jfloat leftVol, jfloat rightVol,
             jint priority, jint loop, jfloat rate, jint /*playerIId*/) {
    auto* ctx = getCtx(env, thiz);
    if (!ctx) return 0;
    int streamId = ctx->engine.play(static_cast<int>(soundId), leftVol, rightVol,
                                    static_cast<int>(priority), static_cast<int>(loop), rate);
    if (streamId > 0) ctx->wakeMixer();
    return static_cast<jint>(streamId);
}

void JniPause(JNIEnv* env, jobject thiz, jint streamId) {
    if (auto* ctx = getCtx(env, thiz)) ctx->engine.pause(static_cast<int>(streamId));
}

void JniResume(JNIEnv* env, jobject thiz, jint streamId) {
    if (auto* ctx = getCtx(env, thiz)) {
        ctx->engine.resume(static_cast<int>(streamId));
        ctx->wakeMixer();
    }
}

void JniAutoPause(JNIEnv* env, jobject thiz) {
    if (auto* ctx = getCtx(env, thiz)) ctx->engine.autoPause();
}

void JniAutoResume(JNIEnv* env, jobject thiz) {
    if (auto* ctx = getCtx(env, thiz)) {
        ctx->engine.autoResume();
        ctx->wakeMixer();
    }
}

void JniStop(JNIEnv* env, jobject thiz, jint streamId) {
    if (auto* ctx = getCtx(env, thiz)) ctx->engine.stop(static_cast<int>(streamId));
}

void JniSetVolume(JNIEnv* env, jobject thiz, jint streamId, jfloat leftVol, jfloat rightVol) {
    if (auto* ctx = getCtx(env, thiz)) {
        ctx->engine.setVolume(static_cast<int>(streamId), leftVol, rightVol);
    }
}

void JniMute(JNIEnv* env, jobject thiz, jboolean muting) {
    if (auto* ctx = getCtx(env, thiz)) ctx->engine.setMute(muting == JNI_TRUE);
}

void JniSetPriority(JNIEnv* env, jobject thiz, jint streamId, jint priority) {
    if (auto* ctx = getCtx(env, thiz)) {
        ctx->engine.setPriority(static_cast<int>(streamId), static_cast<int>(priority));
    }
}

void JniSetLoop(JNIEnv* env, jobject thiz, jint streamId, jint loop) {
    if (auto* ctx = getCtx(env, thiz)) {
        ctx->engine.setLoop(static_cast<int>(streamId), static_cast<int>(loop));
    }
}

void JniSetRate(JNIEnv* env, jobject thiz, jint streamId, jfloat rate) {
    if (auto* ctx = getCtx(env, thiz)) {
        ctx->engine.setRate(static_cast<int>(streamId), rate);
    }
}

// Exact AOSP 17 android.media.SoundPool JNINativeMethod table (15 methods).
const JNINativeMethod kMethods[] = {
    {"_load",          "(Ljava/io/FileDescriptor;JJI)I",       reinterpret_cast<void*>(JniLoad)},
    {"unload",         "(I)Z",                                 reinterpret_cast<void*>(JniUnload)},
    {"_play",          "(IFFIIFI)I",                           reinterpret_cast<void*>(JniPlay)},
    {"pause",          "(I)V",                                 reinterpret_cast<void*>(JniPause)},
    {"resume",         "(I)V",                                 reinterpret_cast<void*>(JniResume)},
    {"autoPause",      "()V",                                  reinterpret_cast<void*>(JniAutoPause)},
    {"autoResume",     "()V",                                  reinterpret_cast<void*>(JniAutoResume)},
    {"stop",           "(I)V",                                 reinterpret_cast<void*>(JniStop)},
    {"_setVolume",     "(IFF)V",                               reinterpret_cast<void*>(JniSetVolume)},
    {"_mute",          "(Z)V",                                 reinterpret_cast<void*>(JniMute)},
    {"setPriority",    "(II)V",                                reinterpret_cast<void*>(JniSetPriority)},
    {"setLoop",        "(II)V",                                reinterpret_cast<void*>(JniSetLoop)},
    {"setRate",        "(IF)V",                                reinterpret_cast<void*>(JniSetRate)},
    {"native_setup",   "(ILjava/lang/Object;Ljava/lang/String;)I", reinterpret_cast<void*>(JniNativeSetup)},
    {"native_release", "()V",                                  reinterpret_cast<void*>(JniNativeRelease)},
};

}  // namespace

bool registerSoundPool(JNIEnv* env) {
    jclass local = env->FindClass("android/media/SoundPool");
    if (!local) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        MBLOGE(kTag, "FindClass android/media/SoundPool failed");
        return false;
    }
    // GetFieldID / GetMethodID trigger SoundPool.<clinit> (System.loadLibrary("soundpool"))
    // BEFORE RegisterNatives, guaranteeing our override always wins.
    gFidNativeContext = env->GetFieldID(local, "mNativeContext", "J");
    gMidPostEvent = env->GetMethodID(local, "postEventFromNative", "(IIILjava/lang/Object;)V");
    if (!gFidNativeContext || !gMidPostEvent || env->ExceptionCheck()) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        MBLOGE(kTag, "Failed to resolve SoundPool mNativeContext/postEventFromNative");
        env->DeleteLocalRef(local);
        return false;
    }
    jint rc = env->RegisterNatives(local, kMethods,
                                   static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    env->DeleteLocalRef(local);
    if (rc != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(SoundPool) failed: %d", rc);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

}  // namespace oh_media
