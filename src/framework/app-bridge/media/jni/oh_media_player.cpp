/*
 * oh_media_player.cpp
 *
 * FFmpeg + Android AudioTrack + ANativeWindow backed android.media.MediaPlayer
 * JNI bridge. Unblocks apps using MediaPlayer / VideoView (e.g. Duolingo)
 * without requiring AOSP's absent media.player Binder service.
 */

#include "oh_media_bridge_common.h"

#include <android/native_window.h>
#include <string.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

static const char* kTag = "OH_MediaPlayer";

namespace oh_media {

namespace {

// MediaPlayer event codes (android/media/MediaPlayer.java).
constexpr jint kMediaPrepared          = 1;
constexpr jint kMediaPlaybackComplete  = 2;
constexpr jint kMediaSeekComplete      = 4;
constexpr jint kMediaVideoSizeChanged  = 5;
constexpr jint kMediaError             = 100;

jclass gPlayerCls = nullptr;
jfieldID gFidNativeContext = nullptr;
jmethodID gMidPostEvent = nullptr;

// Global atomic session id counter.
std::atomic<int32_t> gNextSessionId{100};

struct MediaPlayerCtx {
    std::mutex mu;
    std::condition_variable cv;

    jobject weakThis = nullptr;  // GlobalRef to WeakReference<MediaPlayer>

    // Data source parameters.
    enum class SourceKind { kNone, kPath, kFd, kDataSource };
    SourceKind sourceKind = SourceKind::kNone;
    std::string sourcePath;
    int sourceDupFd = -1;
    int64_t sourceOffset = 0;
    int64_t sourceLength = 0;
    jobject sourceJavaDs = nullptr;

    // Optional video output surface.
    ANativeWindow* videoWindow = nullptr;

    // FFmpeg state (created in prepare).
    AVFormatContext* fmtCtx = nullptr;
    CustomAvioHandle* avioHandle = nullptr;
    int audioStreamIdx = -1;
    int videoStreamIdx = -1;
    AVCodecContext* audioDec = nullptr;
    AVCodecContext* videoDec = nullptr;
    SwrContext* swr = nullptr;
    int swrInFmt = AV_SAMPLE_FMT_NONE;
    int swrInSr = 0;
    int64_t swrInLayout = 0;
    int swrOutCh = 0;
    int swrOutSr = 0;
    SwsContext* sws = nullptr;
    int swsSrcW = 0;
    int swsSrcH = 0;
    int swsSrcFmt = AV_PIX_FMT_NONE;
    int swsW = 0;
    int swsH = 0;
    int swsDstFmt = AV_PIX_FMT_NONE;

    int32_t durationMs = 0;
    int32_t videoWidth = 0;
    int32_t videoHeight = 0;
    int32_t audioStreamType = 3;  // STREAM_MUSIC
    int32_t audioSessionId = 0;
    float leftVol = 1.0f;
    float rightVol = 1.0f;
    bool volumeDirty = false;
    bool looping = false;

    std::atomic<bool> prepared{false};
    std::atomic<bool> playing{false};
    std::atomic<bool> paused{false};
    std::atomic<bool> stopRequested{false};
    std::atomic<int32_t> currentPosMs{0};

    bool seekPending = false;
    int64_t seekTargetMs = 0;

    std::thread playThread;
    std::thread prepThread;

    MediaPlayerCtx() {
        audioSessionId = gNextSessionId.fetch_add(1);
    }

    ~MediaPlayerCtx() {
        shutdown();
    }

    void postEvent(jint what, jint arg1 = 0, jint arg2 = 0) {
        if (!weakThis || !gPlayerCls || !gMidPostEvent) return;
        JniEnvGuard guard;
        if (!guard.valid()) return;
        JNIEnv* env = guard.env();
        env->CallStaticVoidMethod(gPlayerCls, gMidPostEvent, weakThis, what, arg1, arg2, nullptr);
        if (env->ExceptionCheck()) env->ExceptionClear();
    }

    void stopPlaybackThread() {
        {
            std::lock_guard<std::mutex> lk(mu);
            stopRequested.store(true);
            playing.store(false);
            paused.store(false);
        }
        cv.notify_all();
        if (playThread.joinable()) {
            playThread.join();
        }
    }

    void joinPrepThread() {
        if (prepThread.joinable()) {
            prepThread.join();
        }
    }

    void closeMediaLocked() {
        if (sws) { sws_freeContext(sws); sws = nullptr; }
        swsSrcW = 0; swsSrcH = 0; swsSrcFmt = AV_PIX_FMT_NONE;
        swsW = 0; swsH = 0; swsDstFmt = AV_PIX_FMT_NONE;
        if (swr) { swr_free(&swr); swr = nullptr; }
        swrInFmt = AV_SAMPLE_FMT_NONE; swrInSr = 0; swrInLayout = 0;
        swrOutCh = 0; swrOutSr = 0;
        if (audioDec) { avcodec_free_context(&audioDec); audioDec = nullptr; }
        if (videoDec) { avcodec_free_context(&videoDec); videoDec = nullptr; }
        if (fmtCtx) { avformat_close_input(&fmtCtx); fmtCtx = nullptr; }
        if (avioHandle) { delete avioHandle; avioHandle = nullptr; }
        audioStreamIdx = -1;
        videoStreamIdx = -1;
        durationMs = 0;
        videoWidth = 0;
        videoHeight = 0;
        prepared.store(false);
        currentPosMs.store(0);
    }

    void clearSourceLocked() {
        sourceKind = SourceKind::kNone;
        sourcePath.clear();
        if (sourceDupFd >= 0) {
            ::close(sourceDupFd);
            sourceDupFd = -1;
        }
        if (sourceJavaDs) {
            JniEnvGuard guard;
            if (guard.valid()) guard.env()->DeleteGlobalRef(sourceJavaDs);
            sourceJavaDs = nullptr;
        }
    }

    void shutdown() {
        stopPlaybackThread();
        joinPrepThread();
        ANativeWindow* winToRelease = nullptr;
        {
            std::lock_guard<std::mutex> lk(mu);
            closeMediaLocked();
            clearSourceLocked();
            winToRelease = videoWindow;
            videoWindow = nullptr;
            if (weakThis) {
                JniEnvGuard guard;
                if (guard.valid()) guard.env()->DeleteGlobalRef(weakThis);
                weakThis = nullptr;
            }
        }
        if (winToRelease) {
            ANativeWindow_release(winToRelease);
        }
    }

    bool ensureSwr(int inFmt, int inSr, int inCh, int64_t inLayout, int outCh, int outSr) {
        if (inFmt < 0 || inSr <= 0 || inCh <= 0 || outCh <= 0 || outSr <= 0) {
            return false;
        }
        int64_t layout = inLayout ? inLayout : av_get_default_channel_layout(inCh);
        if (layout == 0) {
            layout = (inCh == 1) ? AV_CH_LAYOUT_MONO : AV_CH_LAYOUT_STEREO;
        }
        if (swr && swrInFmt == inFmt && swrInSr == inSr && swrInLayout == layout &&
            swrOutCh == outCh && swrOutSr == outSr) {
            return true;
        }
        if (swr) {
            swr_free(&swr);
            swr = nullptr;
        }
        int64_t outLayout = (outCh == 1) ? AV_CH_LAYOUT_MONO : AV_CH_LAYOUT_STEREO;
        SwrContext* next = swr_alloc_set_opts(
            nullptr, outLayout, AV_SAMPLE_FMT_S16, outSr,
            layout, static_cast<AVSampleFormat>(inFmt), inSr, 0, nullptr);
        if (!next || swr_init(next) < 0) {
            if (next) swr_free(&next);
            swrInFmt = AV_SAMPLE_FMT_NONE;
            swrInSr = 0;
            swrInLayout = 0;
            swrOutCh = 0;
            swrOutSr = 0;
            return false;
        }
        swr = next;
        swrInFmt = inFmt;
        swrInSr = inSr;
        swrInLayout = layout;
        swrOutCh = outCh;
        swrOutSr = outSr;
        return true;
    }

    int prepareInternal() {
        stopPlaybackThread();
        std::lock_guard<std::mutex> lk(mu);
        closeMediaLocked();

        int rc = AVERROR(EINVAL);
        if (sourceKind == SourceKind::kPath) {
            rc = openAvFormatFromPath(sourcePath, &fmtCtx);
        } else if (sourceKind == SourceKind::kFd && sourceDupFd >= 0) {
            rc = openAvFormatFromFd(sourceDupFd, sourceOffset, sourceLength, &fmtCtx, &avioHandle);
        } else if (sourceKind == SourceKind::kDataSource && sourceJavaDs) {
            JniEnvGuard guard;
            if (guard.valid()) {
                rc = openAvFormatFromMediaDataSource(guard.env(), sourceJavaDs, &fmtCtx, &avioHandle);
            }
        }
        if (rc < 0 || !fmtCtx) {
            MBLOGE(kTag, "prepareInternal open failed: %d", rc);
            return rc < 0 ? rc : -1;
        }

        for (unsigned i = 0; i < fmtCtx->nb_streams; ++i) {
            AVStream* st = fmtCtx->streams[i];
            if (st->codecpar->codec_type == AVMEDIA_TYPE_AUDIO && audioStreamIdx < 0) {
                audioStreamIdx = static_cast<int>(i);
            } else if (st->codecpar->codec_type == AVMEDIA_TYPE_VIDEO &&
                       !(st->disposition & AV_DISPOSITION_ATTACHED_PIC) &&
                       videoStreamIdx < 0) {
                videoStreamIdx = static_cast<int>(i);
            }
        }

        if (audioStreamIdx >= 0) {
            AVStream* ast = fmtCtx->streams[audioStreamIdx];
            const AVCodec* ac = avcodec_find_decoder(ast->codecpar->codec_id);
            if (ac) {
                audioDec = avcodec_alloc_context3(ac);
                if (audioDec &&
                    avcodec_parameters_to_context(audioDec, ast->codecpar) >= 0 &&
                    avcodec_open2(audioDec, ac, nullptr) >= 0) {
                    int outCh = std::min(2, std::max(1, audioDec->channels));
                    int outSr = audioDec->sample_rate > 0 ? audioDec->sample_rate : 44100;
                    if (audioDec->sample_fmt != AV_SAMPLE_FMT_NONE &&
                        audioDec->sample_rate > 0 && audioDec->channels > 0) {
                        ensureSwr(audioDec->sample_fmt, audioDec->sample_rate,
                                  audioDec->channels,
                                  static_cast<int64_t>(audioDec->channel_layout),
                                  outCh, outSr);
                    }
                } else {
                    avcodec_free_context(&audioDec);
                }
            }
        }

        if (videoStreamIdx >= 0) {
            AVStream* vst = fmtCtx->streams[videoStreamIdx];
            videoWidth = vst->codecpar->width;
            videoHeight = vst->codecpar->height;
            const AVCodec* vc = avcodec_find_decoder(vst->codecpar->codec_id);
            if (vc) {
                videoDec = avcodec_alloc_context3(vc);
                if (!videoDec ||
                    avcodec_parameters_to_context(videoDec, vst->codecpar) < 0 ||
                    avcodec_open2(videoDec, vc, nullptr) < 0) {
                    avcodec_free_context(&videoDec);
                }
            }
        }

        if (fmtCtx->duration != AV_NOPTS_VALUE && fmtCtx->duration > 0) {
            durationMs = static_cast<int32_t>(
                av_rescale_q(fmtCtx->duration, AVRational{1, AV_TIME_BASE}, AVRational{1, 1000}));
        }
        prepared.store(true);
        MBLOGI(kTag, "prepare ok: dur=%dms audio=%d video=%d (%dx%d)",
               durationMs, audioStreamIdx, videoStreamIdx, videoWidth, videoHeight);
        return 0;
    }

    void renderVideoFrame(AVFrame* frame) {
        if (!frame || frame->width <= 0 || frame->height <= 0 ||
            frame->format == AV_PIX_FMT_NONE || !frame->data[0]) {
            return;
        }
        ANativeWindow* win = nullptr;
        {
            std::lock_guard<std::mutex> lk(mu);
            win = videoWindow;
            if (win) ANativeWindow_acquire(win);
        }
        if (!win) return;

        ANativeWindow_Buffer buf{};
        if (ANativeWindow_setBuffersGeometry(win, frame->width, frame->height,
                                             AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM) != 0) {
            // Proceed anyway; OH window may already be configured.
        }
        if (ANativeWindow_lock(win, &buf, nullptr) != 0 || !buf.bits ||
            buf.width <= 0 || buf.height <= 0 || buf.stride < buf.width) {
            ANativeWindow_release(win);
            return;
        }

        int dstW = buf.width;
        int dstH = buf.height;
        AVPixelFormat dstFmt = AV_PIX_FMT_RGBA;
        int bpp = 4;
        if (buf.format == AHARDWAREBUFFER_FORMAT_R5G6B5_UNORM) {
            dstFmt = AV_PIX_FMT_RGB565;
            bpp = 2;
        } else if (buf.format == AHARDWAREBUFFER_FORMAT_R8G8B8X8_UNORM) {
            dstFmt = AV_PIX_FMT_RGB0;
            bpp = 4;
        }
        if (!sws || swsSrcW != frame->width || swsSrcH != frame->height ||
            swsSrcFmt != frame->format || swsW != dstW || swsH != dstH ||
            swsDstFmt != static_cast<int>(dstFmt)) {
            if (sws) sws_freeContext(sws);
            sws = sws_getContext(frame->width, frame->height,
                                 static_cast<AVPixelFormat>(frame->format),
                                 dstW, dstH, dstFmt, SWS_BILINEAR,
                                 nullptr, nullptr, nullptr);
            swsSrcW = frame->width;
            swsSrcH = frame->height;
            swsSrcFmt = frame->format;
            swsW = dstW;
            swsH = dstH;
            swsDstFmt = static_cast<int>(dstFmt);
        }
        if (sws) {
            uint8_t* dstData[4] = {static_cast<uint8_t*>(buf.bits), nullptr, nullptr, nullptr};
            int dstLinesize[4] = {buf.stride * bpp, 0, 0, 0};
            sws_scale(sws, frame->data, frame->linesize, 0, frame->height, dstData, dstLinesize);
        }
        ANativeWindow_unlockAndPost(win);
        ANativeWindow_release(win);
    }

    void playbackLoop() {
        JniEnvGuard guard;
        JNIEnv* env = guard.env();

        // Create Java AudioTrack if we have an audio stream.
        jobject audioTrack = nullptr;
        jmethodID midPlay = nullptr, midPause = nullptr, midFlush = nullptr;
        jmethodID midStop = nullptr, midRelease = nullptr, midWrite = nullptr;
        jmethodID midSetVol = nullptr;
        int outCh = 2;
        int outSr = 44100;

        if (env && audioDec) {
            outCh = std::min(2, std::max(1, audioDec->channels));
            outSr = audioDec->sample_rate > 0 ? audioDec->sample_rate : 44100;
            int chMask = (outCh == 1) ? 4 /* CHANNEL_OUT_MONO */ : 12 /* CHANNEL_OUT_STEREO */;
            int enc = 2; /* ENCODING_PCM_16BIT */

            jclass atCls = env->FindClass("android/media/AudioTrack");
            if (atCls) {
                jmethodID midMinBuf = env->GetStaticMethodID(atCls, "getMinBufferSize", "(III)I");
                jmethodID midInit = env->GetMethodID(atCls, "<init>", "(IIIIII)V");
                midPlay = env->GetMethodID(atCls, "play", "()V");
                midPause = env->GetMethodID(atCls, "pause", "()V");
                midFlush = env->GetMethodID(atCls, "flush", "()V");
                midStop = env->GetMethodID(atCls, "stop", "()V");
                midRelease = env->GetMethodID(atCls, "release", "()V");
                midWrite = env->GetMethodID(atCls, "write", "([BII)I");
                midSetVol = env->GetMethodID(atCls, "setStereoVolume", "(FF)I");

                jint minBuf = env->CallStaticIntMethod(atCls, midMinBuf, outSr, chMask, enc);
                if (minBuf < 8192) minBuf = 8192;
                audioTrack = env->NewObject(atCls, midInit, audioStreamType, outSr, chMask, enc,
                                            minBuf * 2, 1 /* MODE_STREAM */);
                if (env->ExceptionCheck()) {
                    env->ExceptionClear();
                    audioTrack = nullptr;
                }
                if (audioTrack && midPlay) {
                    env->CallVoidMethod(audioTrack, midPlay);
                    if (midSetVol) env->CallIntMethod(audioTrack, midSetVol, leftVol, rightVol);
                    if (env->ExceptionCheck()) env->ExceptionClear();
                }
                env->DeleteLocalRef(atCls);
            }
        }

        AVPacket* pkt = av_packet_alloc();
        AVFrame* frame = av_frame_alloc();
        std::vector<uint8_t> pcmBuf;
        jbyteArray jPcm = nullptr;
        int jPcmCap = 0;

        auto wallStart = std::chrono::steady_clock::now();
        int64_t baseMediaMs = currentPosMs.load();

        while (!stopRequested.load()) {
            // Wait while paused.
            {
                std::unique_lock<std::mutex> lk(mu);
                if (paused.load() && !stopRequested.load() && !seekPending) {
                    if (audioTrack && midPause && env) {
                        lk.unlock();
                        env->CallVoidMethod(audioTrack, midPause);
                        if (env->ExceptionCheck()) env->ExceptionClear();
                        lk.lock();
                    }
                    cv.wait(lk, [&] {
                        return stopRequested.load() || !paused.load() || seekPending;
                    });
                    if (!stopRequested.load() && !paused.load() && audioTrack && midPlay && env) {
                        lk.unlock();
                        env->CallVoidMethod(audioTrack, midPlay);
                        if (env->ExceptionCheck()) env->ExceptionClear();
                        lk.lock();
                        wallStart = std::chrono::steady_clock::now();
                        baseMediaMs = currentPosMs.load();
                    }
                }
                if (stopRequested.load()) break;

                if (volumeDirty && audioTrack && midSetVol && env) {
                    float l = leftVol, r = rightVol;
                    volumeDirty = false;
                    lk.unlock();
                    env->CallIntMethod(audioTrack, midSetVol, l, r);
                    if (env->ExceptionCheck()) env->ExceptionClear();
                    lk.lock();
                }

                if (seekPending && fmtCtx) {
                    int64_t targetMs = seekTargetMs;
                    seekPending = false;
                    int64_t ts = av_rescale_q(targetMs, AVRational{1, 1000}, AVRational{1, AV_TIME_BASE});
                    av_seek_frame(fmtCtx, -1, ts, AVSEEK_FLAG_BACKWARD);
                    if (audioDec) avcodec_flush_buffers(audioDec);
                    if (videoDec) avcodec_flush_buffers(videoDec);
                    currentPosMs.store(static_cast<int32_t>(targetMs));
                    baseMediaMs = targetMs;
                    wallStart = std::chrono::steady_clock::now();
                    lk.unlock();
                    if (audioTrack && midFlush && env) {
                        env->CallVoidMethod(audioTrack, midFlush);
                        if (env->ExceptionCheck()) env->ExceptionClear();
                    }
                    postEvent(kMediaSeekComplete);
                    continue;
                }
            }

            av_packet_unref(pkt);
            int rc;
            {
                std::lock_guard<std::mutex> lk(mu);
                rc = fmtCtx ? av_read_frame(fmtCtx, pkt) : AVERROR_EOF;
            }
            if (rc < 0) {
                bool loop = false;
                {
                    std::lock_guard<std::mutex> lk(mu);
                    loop = looping;
                    if (loop && fmtCtx) {
                        av_seek_frame(fmtCtx, -1, 0, AVSEEK_FLAG_BACKWARD);
                        if (audioDec) avcodec_flush_buffers(audioDec);
                        if (videoDec) avcodec_flush_buffers(videoDec);
                        currentPosMs.store(0);
                        baseMediaMs = 0;
                        wallStart = std::chrono::steady_clock::now();
                    }
                }
                if (loop) continue;
                playing.store(false);
                if (!stopRequested.load()) {
                    postEvent(kMediaPlaybackComplete);
                }
                break;
            }

            if (pkt->stream_index == audioStreamIdx && audioDec) {
                if (avcodec_send_packet(audioDec, pkt) == 0) {
                    while (!stopRequested.load() && avcodec_receive_frame(audioDec, frame) == 0) {
                        int64_t pts = (frame->pts != AV_NOPTS_VALUE) ? frame->pts : frame->best_effort_timestamp;
                        if (pts != AV_NOPTS_VALUE && fmtCtx &&
                            audioStreamIdx >= 0 &&
                            static_cast<unsigned>(audioStreamIdx) < fmtCtx->nb_streams) {
                            int32_t ms = static_cast<int32_t>(
                                av_rescale_q(pts, fmtCtx->streams[audioStreamIdx]->time_base, AVRational{1, 1000}));
                            if (ms >= 0) currentPosMs.store(ms);
                        }
                        int inFmt = (frame->format != AV_SAMPLE_FMT_NONE) ? frame->format : audioDec->sample_fmt;
                        int inSr = frame->sample_rate > 0 ? frame->sample_rate
                                                          : (audioDec->sample_rate > 0 ? audioDec->sample_rate : outSr);
                        int inCh = frame->channels > 0 ? frame->channels
                                                       : (audioDec->channels > 0 ? audioDec->channels : outCh);
                        int64_t inLayout = frame->channel_layout
                            ? static_cast<int64_t>(frame->channel_layout)
                            : static_cast<int64_t>(audioDec->channel_layout);
                        if (frame->nb_samples > 0 && frame->extended_data && inSr > 0 &&
                            ensureSwr(inFmt, inSr, inCh, inLayout, outCh, outSr)) {
                            int64_t delay = swr_get_delay(swr, inSr);
                            if (delay < 0) delay = 0;
                            int64_t maxOut64 = av_rescale_rnd(delay + frame->nb_samples,
                                                              outSr, inSr, AV_ROUND_UP);
                            if (maxOut64 > 0 && maxOut64 <= 4 * 1024 * 1024) {
                                int maxOutSamples = static_cast<int>(maxOut64);
                                size_t needBytes = static_cast<size_t>(maxOutSamples) *
                                                   static_cast<size_t>(outCh) * 2;
                                if (pcmBuf.size() < needBytes) pcmBuf.resize(needBytes);
                                uint8_t* outPtr[1] = {pcmBuf.data()};
                                int gotSamples = swr_convert(
                                    swr, outPtr, maxOutSamples,
                                    const_cast<const uint8_t**>(frame->extended_data),
                                    frame->nb_samples);
                                int outBytes = gotSamples > 0 ? (gotSamples * outCh * 2) : 0;
                                if (outBytes > 0 &&
                                    static_cast<size_t>(outBytes) <= pcmBuf.size() &&
                                    audioTrack && midWrite && env) {
                                    if (!jPcm || jPcmCap < outBytes) {
                                        if (jPcm) env->DeleteLocalRef(jPcm);
                                        jPcm = env->NewByteArray(outBytes);
                                        jPcmCap = jPcm ? outBytes : 0;
                                    }
                                    if (jPcm) {
                                        env->SetByteArrayRegion(
                                            jPcm, 0, outBytes,
                                            reinterpret_cast<const jbyte*>(pcmBuf.data()));
                                        env->CallIntMethod(audioTrack, midWrite, jPcm, 0, outBytes);
                                        if (env->ExceptionCheck()) env->ExceptionClear();
                                    }
                                }
                            }
                        }
                        av_frame_unref(frame);
                    }
                }
            } else if (pkt->stream_index == videoStreamIdx && videoDec) {
                if (avcodec_send_packet(videoDec, pkt) == 0) {
                    while (!stopRequested.load() && avcodec_receive_frame(videoDec, frame) == 0) {
                        int64_t pts = (frame->pts != AV_NOPTS_VALUE) ? frame->pts : frame->best_effort_timestamp;
                        int64_t frameMs = 0;
                        if (pts != AV_NOPTS_VALUE && fmtCtx) {
                            frameMs = av_rescale_q(pts, fmtCtx->streams[videoStreamIdx]->time_base, AVRational{1, 1000});
                        }
                        if (audioStreamIdx < 0 && frameMs > 0) {
                            currentPosMs.store(static_cast<int32_t>(frameMs));
                            auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                                std::chrono::steady_clock::now() - wallStart).count();
                            int64_t waitMs = (frameMs - baseMediaMs) - elapsed;
                            if (waitMs > 1 && waitMs < 2000) {
                                usleep(static_cast<useconds_t>(waitMs * 1000));
                            }
                        }
                        renderVideoFrame(frame);
                        av_frame_unref(frame);
                    }
                }
            }
        }

        if (jPcm && env) env->DeleteLocalRef(jPcm);
        if (audioTrack && env) {
            if (midStop) env->CallVoidMethod(audioTrack, midStop);
            if (midRelease) env->CallVoidMethod(audioTrack, midRelease);
            if (env->ExceptionCheck()) env->ExceptionClear();
            env->DeleteLocalRef(audioTrack);
        }
        av_frame_free(&frame);
        av_packet_free(&pkt);
    }
};

MediaPlayerCtx* getCtx(JNIEnv* env, jobject thiz) {
    if (!gFidNativeContext) return nullptr;
    return reinterpret_cast<MediaPlayerCtx*>(static_cast<uintptr_t>(
        env->GetLongField(thiz, gFidNativeContext)));
}

void setCtx(JNIEnv* env, jobject thiz, MediaPlayerCtx* ctx) {
    if (gFidNativeContext) {
        env->SetLongField(thiz, gFidNativeContext,
                          static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx)));
    }
}

void JniNativeInit(JNIEnv*, jclass) {}

void JniNativeSetup(JNIEnv* env, jobject thiz, jobject weakThis, jobject /*attribParcel*/, jint /*flags*/) {
    auto* ctx = new MediaPlayerCtx();
    ctx->weakThis = weakThis ? env->NewGlobalRef(weakThis) : nullptr;
    setCtx(env, thiz, ctx);
}

std::mutex gReleaseMu;

void JniRelease(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = nullptr;
    {
        std::lock_guard<std::mutex> lk(gReleaseMu);
        ctx = getCtx(env, thiz);
        if (ctx) {
            setCtx(env, thiz, nullptr);
        }
    }
    delete ctx;
}

void JniNativeFinalize(JNIEnv* env, jobject thiz) {
    JniRelease(env, thiz);
}

void JniReset(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    ctx->stopPlaybackThread();
    ctx->joinPrepThread();
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->closeMediaLocked();
    ctx->clearSourceLocked();
}

void JniSetDataSourcePath(JNIEnv* env, jobject thiz, jobject /*binder*/, jstring jpath,
                          jobjectArray /*keys*/, jobjectArray /*vals*/) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) { throwIllegalState(env, "MediaPlayer released"); return; }
    std::string p = jstringToString(env, jpath);
    if (p.empty()) { throwIllegalArgument(env, "Empty data source path"); return; }
    ctx->stopPlaybackThread();
    ctx->joinPrepThread();
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->closeMediaLocked();
    ctx->clearSourceLocked();
    ctx->sourceKind = MediaPlayerCtx::SourceKind::kPath;
    ctx->sourcePath = p;
}

void JniSetDataSourceFd(JNIEnv* env, jobject thiz, jobject fdObj, jlong offset, jlong length) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) { throwIllegalState(env, "MediaPlayer released"); return; }
    int fd = getFdFromFileDescriptor(env, fdObj);
    if (fd < 0) { throwIllegalArgument(env, "Invalid FileDescriptor"); return; }
    int dupFd = dup(fd);
    if (dupFd < 0) { throwIOException(env, "dup(fd) failed"); return; }
    ctx->stopPlaybackThread();
    ctx->joinPrepThread();
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->closeMediaLocked();
    ctx->clearSourceLocked();
    ctx->sourceKind = MediaPlayerCtx::SourceKind::kFd;
    ctx->sourceDupFd = dupFd;
    ctx->sourceOffset = offset;
    ctx->sourceLength = length;
}

void JniSetDataSourceDs(JNIEnv* env, jobject thiz, jobject ds) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx || !ds) { throwIllegalArgument(env, "Null MediaDataSource"); return; }
    ctx->stopPlaybackThread();
    ctx->joinPrepThread();
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->closeMediaLocked();
    ctx->clearSourceLocked();
    ctx->sourceKind = MediaPlayerCtx::SourceKind::kDataSource;
    ctx->sourceJavaDs = env->NewGlobalRef(ds);
}

void JniSetVideoSurface(JNIEnv* env, jobject thiz, jobject surface) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    // acquireSurfaceNativeWindow returns a +1 reference via ANativeWindow_fromSurface.
    ANativeWindow* anw = acquireSurfaceNativeWindow(env, surface);
    ANativeWindow* prev = nullptr;
    {
        std::lock_guard<std::mutex> lk(ctx->mu);
        prev = ctx->videoWindow;
        ctx->videoWindow = anw;
    }
    if (prev) ANativeWindow_release(prev);
}

jint JniPrepare(JNIEnv* env, jobject thiz, jobject /*parcel*/) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) { throwIllegalState(env, "MediaPlayer released"); return -1; }
    ctx->joinPrepThread();
    int rc = ctx->prepareInternal();
    if (rc < 0) {
        throwIOException(env, "MediaPlayer prepare failed");
        return rc;
    }
    if (ctx->videoWidth > 0 && ctx->videoHeight > 0) {
        ctx->postEvent(kMediaVideoSizeChanged, ctx->videoWidth, ctx->videoHeight);
    }
    return 0;
}

jint JniPrepareAsync(JNIEnv* env, jobject thiz, jobject /*parcel*/) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return -1;
    ctx->stopPlaybackThread();
    ctx->joinPrepThread();
    ctx->prepThread = std::thread([ctx]() {
        int rc = ctx->prepareInternal();
        if (rc == 0) {
            if (ctx->videoWidth > 0 && ctx->videoHeight > 0) {
                ctx->postEvent(kMediaVideoSizeChanged, ctx->videoWidth, ctx->videoHeight);
            }
            ctx->postEvent(kMediaPrepared);
        } else {
            ctx->postEvent(kMediaError, 1 /* MEDIA_ERROR_UNKNOWN */, rc);
        }
    });
    return 0;
}

void JniStart(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx || !ctx->prepared.load()) return;
    if (ctx->paused.load() && ctx->playThread.joinable()) {
        {
            std::lock_guard<std::mutex> lk(ctx->mu);
            ctx->paused.store(false);
            ctx->playing.store(true);
        }
        ctx->cv.notify_all();
        return;
    }
    if (ctx->playing.load()) return;
    if (ctx->playThread.joinable()) ctx->playThread.join();
    ctx->stopRequested.store(false);
    ctx->paused.store(false);
    ctx->playing.store(true);
    ctx->playThread = std::thread([ctx]() { ctx->playbackLoop(); });
}

void JniPause(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    {
        std::lock_guard<std::mutex> lk(ctx->mu);
        ctx->paused.store(true);
        ctx->playing.store(false);
    }
    ctx->cv.notify_all();
}

void JniStop(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    ctx->stopPlaybackThread();
}

void JniSeekTo(JNIEnv* env, jobject thiz, jlong msec, jint /*mode*/) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    bool notifyNow = false;
    {
        std::lock_guard<std::mutex> lk(ctx->mu);
        if (ctx->playThread.joinable() && !ctx->stopRequested.load()) {
            ctx->seekTargetMs = std::max<int64_t>(0, msec);
            ctx->seekPending = true;
        } else if (ctx->fmtCtx) {
            int64_t ts = av_rescale_q(std::max<int64_t>(0, msec), AVRational{1, 1000},
                                      AVRational{1, AV_TIME_BASE});
            av_seek_frame(ctx->fmtCtx, -1, ts, AVSEEK_FLAG_BACKWARD);
            if (ctx->audioDec) avcodec_flush_buffers(ctx->audioDec);
            if (ctx->videoDec) avcodec_flush_buffers(ctx->videoDec);
            ctx->currentPosMs.store(static_cast<int32_t>(std::max<int64_t>(0, msec)));
            notifyNow = true;
        }
    }
    ctx->cv.notify_all();
    if (notifyNow) ctx->postEvent(kMediaSeekComplete);
}

jboolean JniIsPlaying(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return (ctx && ctx->playing.load()) ? JNI_TRUE : JNI_FALSE;
}

jint JniGetCurrentPosition(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return ctx ? ctx->currentPosMs.load() : 0;
}

jint JniGetDuration(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return ctx ? ctx->durationMs : 0;
}

jint JniGetVideoWidth(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return ctx ? ctx->videoWidth : 0;
}

jint JniGetVideoHeight(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return ctx ? ctx->videoHeight : 0;
}

void JniSetLooping(JNIEnv* env, jobject thiz, jboolean looping) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->looping = (looping == JNI_TRUE);
}

jboolean JniIsLooping(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return JNI_FALSE;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->looping ? JNI_TRUE : JNI_FALSE;
}

void JniSetVolume(JNIEnv* env, jobject thiz, jfloat left, jfloat right) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->leftVol = left;
    ctx->rightVol = right;
    ctx->volumeDirty = true;
}

void JniSetAudioStreamType(JNIEnv* env, jobject thiz, jint type) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (ctx) ctx->audioStreamType = type;
}

jint JniGetAudioStreamType(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return ctx ? ctx->audioStreamType : 3;
}

jint JniGetAudioSessionId(JNIEnv* env, jobject thiz) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    return ctx ? ctx->audioSessionId : 0;
}

void JniSetAudioSessionId(JNIEnv* env, jobject thiz, jint id) {
    MediaPlayerCtx* ctx = getCtx(env, thiz);
    if (ctx) ctx->audioSessionId = id;
}

jobject JniGetPlaybackParams(JNIEnv* env, jobject) {
    jclass cls = env->FindClass("android/media/PlaybackParams");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject obj = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return obj;
}

jobject JniGetSyncParams(JNIEnv* env, jobject) {
    jclass cls = env->FindClass("android/media/SyncParams");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject obj = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return obj;
}

jobject JniGetMetrics(JNIEnv* env, jobject) {
    jclass cls = env->FindClass("android/os/PersistableBundle");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject obj = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return obj;
}

void JniVoidNoOp1(JNIEnv*, jobject, jfloat) {}
void JniVoidNoOpInt(JNIEnv*, jobject, jint) {}
void JniVoidNoOpLong(JNIEnv*, jobject, jlong) {}
void JniVoidNoOpBool(JNIEnv*, jobject, jboolean) {}
void JniVoidNoOpObj(JNIEnv*, jobject, jobject) {}
void JniVoidNoOp2Obj(JNIEnv*, jobject, jobject, jobject) {}
void JniVoidNoOp0(JNIEnv*, jobject) {}
jboolean JniBoolFalse1(JNIEnv*, jobject, jint) { return JNI_FALSE; }
jboolean JniBoolFalse2(JNIEnv*, jobject, jint, jobject) { return JNI_FALSE; }
jboolean JniBoolFalse3(JNIEnv*, jobject, jboolean, jboolean, jobject) { return JNI_FALSE; }
jint JniIntZero1(JNIEnv*, jobject, jobject) { return 0; }
jint JniIntZero2(JNIEnv*, jobject, jobject, jobject) { return 0; }
jint JniIntZeroStatic1(JNIEnv*, jclass, jobject) { return 0; }
jint JniIntZeroStrInt(JNIEnv*, jobject, jstring, jint) { return 0; }
jintArray JniGetRoutedDeviceIds(JNIEnv* env, jobject) { return env->NewIntArray(0); }
jobject JniGetVolumeShaperState(JNIEnv*, jobject, jint) { return nullptr; }

const JNINativeMethod kMethods[] = {
    {"native_init", "()V", reinterpret_cast<void*>(JniNativeInit)},
    {"native_setup", "(Ljava/lang/Object;Landroid/os/Parcel;I)V",
     reinterpret_cast<void*>(JniNativeSetup)},
    {"native_finalize", "()V", reinterpret_cast<void*>(JniNativeFinalize)},
    {"_release", "()V", reinterpret_cast<void*>(JniRelease)},
    {"_reset", "()V", reinterpret_cast<void*>(JniReset)},
    {"nativeSetDataSource",
     "(Landroid/os/IBinder;Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;)V",
     reinterpret_cast<void*>(JniSetDataSourcePath)},
    {"_setDataSource", "(Ljava/io/FileDescriptor;JJ)V",
     reinterpret_cast<void*>(JniSetDataSourceFd)},
    {"_setDataSource", "(Landroid/media/MediaDataSource;)V",
     reinterpret_cast<void*>(JniSetDataSourceDs)},
    {"_setVideoSurface", "(Landroid/view/Surface;)V",
     reinterpret_cast<void*>(JniSetVideoSurface)},
    {"_prepare", "(Landroid/os/Parcel;)I", reinterpret_cast<void*>(JniPrepare)},
    {"_prepareAsync", "(Landroid/os/Parcel;)I", reinterpret_cast<void*>(JniPrepareAsync)},
    {"_start", "()V", reinterpret_cast<void*>(JniStart)},
    {"_pause", "()V", reinterpret_cast<void*>(JniPause)},
    {"_stop", "()V", reinterpret_cast<void*>(JniStop)},
    {"_seekTo", "(JI)V", reinterpret_cast<void*>(JniSeekTo)},
    {"isPlaying", "()Z", reinterpret_cast<void*>(JniIsPlaying)},
    {"getCurrentPosition", "()I", reinterpret_cast<void*>(JniGetCurrentPosition)},
    {"getDuration", "()I", reinterpret_cast<void*>(JniGetDuration)},
    {"getVideoWidth", "()I", reinterpret_cast<void*>(JniGetVideoWidth)},
    {"getVideoHeight", "()I", reinterpret_cast<void*>(JniGetVideoHeight)},
    {"setLooping", "(Z)V", reinterpret_cast<void*>(JniSetLooping)},
    {"isLooping", "()Z", reinterpret_cast<void*>(JniIsLooping)},
    {"_setVolume", "(FF)V", reinterpret_cast<void*>(JniSetVolume)},
    {"_setAudioStreamType", "(I)V", reinterpret_cast<void*>(JniSetAudioStreamType)},
    {"_getAudioStreamType", "()I", reinterpret_cast<void*>(JniGetAudioStreamType)},
    {"getAudioSessionId", "()I", reinterpret_cast<void*>(JniGetAudioSessionId)},
    {"native_setAudioSessionId", "(I)V", reinterpret_cast<void*>(JniSetAudioSessionId)},
    {"_setAuxEffectSendLevel", "(F)V", reinterpret_cast<void*>(JniVoidNoOp1)},
    {"attachAuxEffect", "(I)V", reinterpret_cast<void*>(JniVoidNoOpInt)},
    {"_notifyAt", "(J)V", reinterpret_cast<void*>(JniVoidNoOpLong)},
    {"_prepareDrm", "([B[B)V", reinterpret_cast<void*>(JniVoidNoOp2Obj)},
    {"_releaseDrm", "()V", reinterpret_cast<void*>(JniVoidNoOp0)},
    {"setNextMediaPlayer", "(Landroid/media/MediaPlayer;)V",
     reinterpret_cast<void*>(JniVoidNoOpObj)},
    {"setPlaybackParams", "(Landroid/media/PlaybackParams;)V",
     reinterpret_cast<void*>(JniVoidNoOpObj)},
    {"getPlaybackParams", "()Landroid/media/PlaybackParams;",
     reinterpret_cast<void*>(JniGetPlaybackParams)},
    {"setSyncParams", "(Landroid/media/SyncParams;)V",
     reinterpret_cast<void*>(JniVoidNoOpObj)},
    {"getSyncParams", "()Landroid/media/SyncParams;",
     reinterpret_cast<void*>(JniGetSyncParams)},
    {"setParameter", "(ILandroid/os/Parcel;)Z", reinterpret_cast<void*>(JniBoolFalse2)},
    {"native_invoke", "(Landroid/os/Parcel;Landroid/os/Parcel;)I",
     reinterpret_cast<void*>(JniIntZero2)},
    {"native_getMetadata", "(ZZLandroid/os/Parcel;)Z", reinterpret_cast<void*>(JniBoolFalse3)},
    {"native_setMetadataFilter", "(Landroid/os/Parcel;)I", reinterpret_cast<void*>(JniIntZero1)},
    {"native_getMetrics", "()Landroid/os/PersistableBundle;",
     reinterpret_cast<void*>(JniGetMetrics)},
    {"native_enableDeviceCallback", "(Z)V", reinterpret_cast<void*>(JniVoidNoOpBool)},
    {"native_setOutputDevice", "(I)Z", reinterpret_cast<void*>(JniBoolFalse1)},
    {"native_getRoutedDeviceIds", "()[I", reinterpret_cast<void*>(JniGetRoutedDeviceIds)},
    {"native_applyVolumeShaper",
     "(Landroid/media/VolumeShaper$Configuration;Landroid/media/VolumeShaper$Operation;)I",
     reinterpret_cast<void*>(JniIntZero2)},
    {"native_getVolumeShaperState", "(I)Landroid/media/VolumeShaper$State;",
     reinterpret_cast<void*>(JniGetVolumeShaperState)},
    {"native_setRetransmitEndpoint", "(Ljava/lang/String;I)I",
     reinterpret_cast<void*>(JniIntZeroStrInt)},
    {"native_pullBatteryData", "(Landroid/os/Parcel;)I",
     reinterpret_cast<void*>(JniIntZeroStatic1)},
};

}  // namespace

bool registerMediaPlayer(JNIEnv* env) {
    jclass local = env->FindClass("android/media/MediaPlayer");
    if (!local) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        MBLOGE(kTag, "FindClass android/media/MediaPlayer failed");
        return false;
    }
    if (env->ExceptionCheck()) env->ExceptionClear();
    gPlayerCls = static_cast<jclass>(env->NewGlobalRef(local));
    gFidNativeContext = env->GetFieldID(local, "mNativeContext", "J");
    gMidPostEvent = env->GetStaticMethodID(
        local, "postEventFromNative", "(Ljava/lang/Object;IIILjava/lang/Object;)V");
    jint rc = env->RegisterNatives(local, kMethods,
                                   static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    env->DeleteLocalRef(local);
    if (rc != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(MediaPlayer) failed: %d", rc);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

}  // namespace oh_media
