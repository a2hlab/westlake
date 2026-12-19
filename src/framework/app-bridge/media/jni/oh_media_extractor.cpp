/*
 * oh_media_extractor.cpp
 *
 * Full FFmpeg libavformat-backed android.media.MediaExtractor JNI bridge.
 * Supports path/URI, FileDescriptor (+offset/length), and MediaDataSource,
 * multi-track selection, seeking, Annex-B bitstream filtering for H.264/HEVC,
 * and standard Android MediaFormat keys (including csd-0/csd-1).
 */

#include "oh_media_bridge_common.h"

#include <mutex>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

static const char* kTag = "OH_MediaExtractor";

namespace oh_media {

namespace {

jfieldID gFidNativeContext = nullptr;

struct ExtractorCtx {
    std::mutex mu;
    AVFormatContext* fmtCtx = nullptr;
    CustomAvioHandle* avioHandle = nullptr;
    std::set<int> selectedTracks;
    std::unordered_map<int, AVBSFContext*> bsfs;

    // Buffered current sample (pre-fetched so readSampleData / getSample* work immediately
    // after selectTrack() or seekTo(), matching AOSP NuMediaExtractor semantics).
    bool hasSample = false;
    bool eof = false;
    int curTrack = -1;
    int64_t curTimeUs = -1;
    int curFlags = 0;
    std::vector<uint8_t> curData;

    // Pending BSF output queue when one packet produces multiple filtered packets.
    int pendingBsfTrack = -1;

    ~ExtractorCtx() {
        resetLocked();
    }

    void resetLocked() {
        for (auto& kv : bsfs) {
            if (kv.second) av_bsf_free(&kv.second);
        }
        bsfs.clear();
        selectedTracks.clear();
        if (fmtCtx) {
            avformat_close_input(&fmtCtx);
            fmtCtx = nullptr;
        }
        if (avioHandle) {
            delete avioHandle;
            avioHandle = nullptr;
        }
        hasSample = false;
        eof = false;
        curTrack = -1;
        curTimeUs = -1;
        curFlags = 0;
        curData.clear();
        pendingBsfTrack = -1;
    }

    AVBSFContext* getOrCreateBsfLocked(int streamIndex) {
        auto it = bsfs.find(streamIndex);
        if (it != bsfs.end()) return it->second;

        AVStream* st = fmtCtx->streams[streamIndex];
        AVCodecParameters* par = st->codecpar;
        const char* bsfName = nullptr;
        if (par->codec_id == AV_CODEC_ID_H264 &&
            par->extradata && par->extradata_size >= 7 && par->extradata[0] == 1) {
            bsfName = "h264_mp4toannexb";
        } else if (par->codec_id == AV_CODEC_ID_HEVC &&
                   par->extradata && par->extradata_size >= 23 && par->extradata[0] == 1) {
            bsfName = "hevc_mp4toannexb";
        }
        if (!bsfName) {
            bsfs[streamIndex] = nullptr;
            return nullptr;
        }
        const AVBitStreamFilter* filter = av_bsf_get_by_name(bsfName);
        if (!filter) {
            MBLOGW(kTag, "BSF %s not found", bsfName);
            bsfs[streamIndex] = nullptr;
            return nullptr;
        }
        AVBSFContext* bsf = nullptr;
        if (av_bsf_alloc(filter, &bsf) < 0) {
            bsfs[streamIndex] = nullptr;
            return nullptr;
        }
        if (avcodec_parameters_copy(bsf->par_in, par) < 0 ||
            av_bsf_init(bsf) < 0) {
            av_bsf_free(&bsf);
            bsfs[streamIndex] = nullptr;
            return nullptr;
        }
        bsf->time_base_in = st->time_base;
        bsfs[streamIndex] = bsf;
        return bsf;
    }

    void storePacketLocked(int trackIdx, const AVPacket* pkt) {
        AVStream* st = fmtCtx->streams[trackIdx];
        int64_t ts = (pkt->pts != AV_NOPTS_VALUE) ? pkt->pts : pkt->dts;
        int64_t timeUs = 0;
        if (ts != AV_NOPTS_VALUE) {
            timeUs = av_rescale_q(ts, st->time_base, AVRational{1, 1000000});
            if (timeUs < 0) timeUs = 0;
        }
        curTrack = trackIdx;
        curTimeUs = timeUs;
        curFlags = (pkt->flags & AV_PKT_FLAG_KEY) ? 1 : 0;  // SAMPLE_FLAG_SYNC = 1
        curData.assign(pkt->data, pkt->data + pkt->size);
        hasSample = true;
    }

    bool fetchNextLocked() {
        hasSample = false;
        curTrack = -1;
        curTimeUs = -1;
        curFlags = 0;
        curData.clear();

        if (!fmtCtx || selectedTracks.empty() || eof) {
            return false;
        }

        AVPacket* pkt = av_packet_alloc();
        if (!pkt) return false;

        // First drain any pending BSF output packets.
        if (pendingBsfTrack >= 0) {
            AVBSFContext* bsf = bsfs[pendingBsfTrack];
            if (bsf && av_bsf_receive_packet(bsf, pkt) == 0) {
                storePacketLocked(pendingBsfTrack, pkt);
                av_packet_free(&pkt);
                return true;
            }
            pendingBsfTrack = -1;
        }

        while (true) {
            av_packet_unref(pkt);
            int rc = av_read_frame(fmtCtx, pkt);
            if (rc < 0) {
                eof = true;
                av_packet_free(&pkt);
                return false;
            }
            int trackIdx = pkt->stream_index;
            if (selectedTracks.find(trackIdx) == selectedTracks.end()) {
                continue;
            }
            AVBSFContext* bsf = getOrCreateBsfLocked(trackIdx);
            if (bsf) {
                int s = av_bsf_send_packet(bsf, pkt);
                if (s < 0) continue;
                av_packet_unref(pkt);
                int r = av_bsf_receive_packet(bsf, pkt);
                if (r == 0) {
                    pendingBsfTrack = trackIdx;
                    storePacketLocked(trackIdx, pkt);
                    av_packet_free(&pkt);
                    return true;
                }
                continue;
            }
            storePacketLocked(trackIdx, pkt);
            av_packet_free(&pkt);
            return true;
        }
    }
};

ExtractorCtx* getCtx(JNIEnv* env, jobject thiz) {
    if (!gFidNativeContext) return nullptr;
    return reinterpret_cast<ExtractorCtx*>(static_cast<uintptr_t>(
        env->GetLongField(thiz, gFidNativeContext)));
}

void setCtx(JNIEnv* env, jobject thiz, ExtractorCtx* ctx) {
    if (gFidNativeContext) {
        env->SetLongField(thiz, gFidNativeContext,
                          static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx)));
    }
}

void JniNativeInit(JNIEnv* env, jclass clazz) {
    gFidNativeContext = env->GetFieldID(clazz, "mNativeContext", "J");
}

void JniNativeSetup(JNIEnv* env, jobject thiz) {
    auto* ctx = new ExtractorCtx();
    setCtx(env, thiz, ctx);
}

void JniRelease(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (ctx) {
        setCtx(env, thiz, nullptr);
        delete ctx;
    }
}

void JniNativeFinalize(JNIEnv* env, jobject thiz) {
    JniRelease(env, thiz);
}

void JniNativeSetDataSourcePath(JNIEnv* env, jobject thiz, jobject /*httpServiceBinder*/,
                                jstring jpath, jobjectArray /*keys*/, jobjectArray /*vals*/) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) {
        throwIllegalState(env, "MediaExtractor not initialized");
        return;
    }
    std::string path = jstringToString(env, jpath);
    if (path.empty()) {
        throwIllegalArgument(env, "Empty path");
        return;
    }
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->resetLocked();
    int rc = openAvFormatFromPath(path, &ctx->fmtCtx);
    if (rc < 0) {
        char errBuf[128] = {};
        av_strerror(rc, errBuf, sizeof(errBuf));
        MBLOGE(kTag, "setDataSource(%s) failed: %s (%d)", path.c_str(), errBuf, rc);
        throwIOException(env, errBuf);
        return;
    }
    MBLOGI(kTag, "setDataSource(%s) ok: tracks=%u duration=%lldus",
           path.c_str(), ctx->fmtCtx->nb_streams, (long long)ctx->fmtCtx->duration);
}

void JniSetDataSourceFd(JNIEnv* env, jobject thiz, jobject fdObj, jlong offset, jlong length) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) {
        throwIllegalState(env, "MediaExtractor not initialized");
        return;
    }
    int fd = getFdFromFileDescriptor(env, fdObj);
    if (fd < 0) {
        throwIllegalArgument(env, "Invalid FileDescriptor");
        return;
    }
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->resetLocked();
    int rc = openAvFormatFromFd(fd, offset, length, &ctx->fmtCtx, &ctx->avioHandle);
    if (rc < 0) {
        char errBuf[128] = {};
        av_strerror(rc, errBuf, sizeof(errBuf));
        MBLOGE(kTag, "setDataSource(fd=%d, off=%lld, len=%lld) failed: %s",
               fd, (long long)offset, (long long)length, errBuf);
        throwIOException(env, errBuf);
        return;
    }
    MBLOGI(kTag, "setDataSource(fd=%d) ok: tracks=%u", fd, ctx->fmtCtx->nb_streams);
}

void JniSetDataSourceMediaDataSource(JNIEnv* env, jobject thiz, jobject dataSource) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) {
        throwIllegalState(env, "MediaExtractor not initialized");
        return;
    }
    if (!dataSource) {
        throwIllegalArgument(env, "MediaDataSource is null");
        return;
    }
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->resetLocked();
    int rc = openAvFormatFromMediaDataSource(env, dataSource, &ctx->fmtCtx, &ctx->avioHandle);
    if (rc < 0) {
        char errBuf[128] = {};
        av_strerror(rc, errBuf, sizeof(errBuf));
        MBLOGE(kTag, "setDataSource(MediaDataSource) failed: %s", errBuf);
        throwIOException(env, errBuf);
        return;
    }
}

jint JniGetTrackCount(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return 0;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->fmtCtx ? static_cast<jint>(ctx->fmtCtx->nb_streams) : 0;
}

jobject JniGetFileFormatNative(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    jobject map = createHashMap(env);
    if (!map || !ctx->fmtCtx) return map;
    mapPutString(env, map, "mime", containerFormatToMime(ctx->fmtCtx));
    return map;
}

jobject JniGetTrackFormatNative(JNIEnv* env, jobject thiz, jint index) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->fmtCtx || index < 0 || static_cast<unsigned>(index) >= ctx->fmtCtx->nb_streams) {
        throwIllegalArgument(env, "Invalid track index");
        return nullptr;
    }
    return buildTrackFormatMap(env, ctx->fmtCtx, index);
}

void JniSelectTrack(JNIEnv* env, jobject thiz, jint index) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->fmtCtx || index < 0 || static_cast<unsigned>(index) >= ctx->fmtCtx->nb_streams) {
        throwIllegalArgument(env, "Invalid track index");
        return;
    }
    bool wasEmpty = ctx->selectedTracks.empty();
    ctx->selectedTracks.insert(index);
    if ((wasEmpty || !ctx->hasSample) && !ctx->eof) {
        ctx->fetchNextLocked();
    }
}

void JniUnselectTrack(JNIEnv* env, jobject thiz, jint index) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->selectedTracks.erase(index);
    if (ctx->hasSample && ctx->curTrack == index) {
        ctx->fetchNextLocked();
    }
}

void JniSeekTo(JNIEnv* env, jobject thiz, jlong timeUs, jint mode) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return;
    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->fmtCtx) return;

    int flags = 0;
    // SEEK_TO_PREVIOUS_SYNC = 0, SEEK_TO_NEXT_SYNC = 1, SEEK_TO_CLOSEST_SYNC = 2
    if (mode == 0) flags = AVSEEK_FLAG_BACKWARD;
    else if (mode == 2) flags = AVSEEK_FLAG_BACKWARD;

    int64_t target = av_rescale_q(timeUs, AVRational{1, 1000000}, AVRational{1, AV_TIME_BASE});
    if (ctx->fmtCtx->start_time != AV_NOPTS_VALUE) {
        target += ctx->fmtCtx->start_time;
    }
    av_seek_frame(ctx->fmtCtx, -1, target, flags);
    // Flush BSFs after seek.
    for (auto& kv : ctx->bsfs) {
        if (kv.second) av_bsf_flush(kv.second);
    }
    ctx->pendingBsfTrack = -1;
    ctx->eof = false;
    ctx->hasSample = false;
    if (!ctx->selectedTracks.empty()) {
        ctx->fetchNextLocked();
    }
}

jboolean JniAdvance(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return JNI_FALSE;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->fetchNextLocked() ? JNI_TRUE : JNI_FALSE;
}

jint JniReadSampleData(JNIEnv* env, jobject thiz, jobject byteBuf, jint offset) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return -1;
    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->hasSample) return -1;
    return writeJavaByteBuffer(env, byteBuf, offset, ctx->curData.data(), ctx->curData.size());
}

jint JniGetSampleTrackIndex(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return -1;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->hasSample ? ctx->curTrack : -1;
}

jlong JniGetSampleTime(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return -1;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->hasSample ? ctx->curTimeUs : -1;
}

jlong JniGetSampleSize(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return -1;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->hasSample ? static_cast<jlong>(ctx->curData.size()) : -1;
}

jint JniGetSampleFlags(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return -1;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->hasSample ? ctx->curFlags : -1;
}

jboolean JniGetSampleCryptoInfo(JNIEnv*, jobject, jobject) {
    return JNI_FALSE;
}

jlong JniGetCachedDuration(JNIEnv*, jobject) {
    return -1;
}

jboolean JniHasCacheReachedEndOfStream(JNIEnv* env, jobject thiz) {
    ExtractorCtx* ctx = getCtx(env, thiz);
    if (!ctx) return JNI_TRUE;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return ctx->eof ? JNI_TRUE : JNI_FALSE;
}

void JniNativeSetMediaCas(JNIEnv*, jobject, jobject) {}

jobject JniNativeGetAudioPresentations(JNIEnv* env, jobject, jint) {
    jclass cls = env->FindClass("java/util/ArrayList");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject list = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return list;
}

jobject JniNativeGetMetrics(JNIEnv* env, jobject) {
    jclass cls = env->FindClass("android/os/PersistableBundle");
    jmethodID init = cls ? env->GetMethodID(cls, "<init>", "()V") : nullptr;
    jobject b = (cls && init) ? env->NewObject(cls, init) : nullptr;
    if (cls) env->DeleteLocalRef(cls);
    return b;
}

void JniNativeSetLogSessionId(JNIEnv*, jobject, jstring) {}

const JNINativeMethod kMethods[] = {
    {"native_init", "()V", reinterpret_cast<void*>(JniNativeInit)},
    {"native_setup", "()V", reinterpret_cast<void*>(JniNativeSetup)},
    {"native_finalize", "()V", reinterpret_cast<void*>(JniNativeFinalize)},
    {"release", "()V", reinterpret_cast<void*>(JniRelease)},
    {"nativeSetDataSource",
     "(Landroid/os/IBinder;Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;)V",
     reinterpret_cast<void*>(JniNativeSetDataSourcePath)},
    {"setDataSource", "(Ljava/io/FileDescriptor;JJ)V",
     reinterpret_cast<void*>(JniSetDataSourceFd)},
    {"setDataSource", "(Landroid/media/MediaDataSource;)V",
     reinterpret_cast<void*>(JniSetDataSourceMediaDataSource)},
    {"getTrackCount", "()I", reinterpret_cast<void*>(JniGetTrackCount)},
    {"getFileFormatNative", "()Ljava/util/Map;", reinterpret_cast<void*>(JniGetFileFormatNative)},
    {"getTrackFormatNative", "(I)Ljava/util/Map;", reinterpret_cast<void*>(JniGetTrackFormatNative)},
    {"selectTrack", "(I)V", reinterpret_cast<void*>(JniSelectTrack)},
    {"unselectTrack", "(I)V", reinterpret_cast<void*>(JniUnselectTrack)},
    {"seekTo", "(JI)V", reinterpret_cast<void*>(JniSeekTo)},
    {"advance", "()Z", reinterpret_cast<void*>(JniAdvance)},
    {"readSampleData", "(Ljava/nio/ByteBuffer;I)I", reinterpret_cast<void*>(JniReadSampleData)},
    {"getSampleTrackIndex", "()I", reinterpret_cast<void*>(JniGetSampleTrackIndex)},
    {"getSampleTime", "()J", reinterpret_cast<void*>(JniGetSampleTime)},
    {"getSampleSize", "()J", reinterpret_cast<void*>(JniGetSampleSize)},
    {"getSampleFlags", "()I", reinterpret_cast<void*>(JniGetSampleFlags)},
    {"getSampleCryptoInfo", "(Landroid/media/MediaCodec$CryptoInfo;)Z",
     reinterpret_cast<void*>(JniGetSampleCryptoInfo)},
    {"getCachedDuration", "()J", reinterpret_cast<void*>(JniGetCachedDuration)},
    {"hasCacheReachedEndOfStream", "()Z", reinterpret_cast<void*>(JniHasCacheReachedEndOfStream)},
    {"nativeSetMediaCas", "(Landroid/os/IHwBinder;)V",
     reinterpret_cast<void*>(JniNativeSetMediaCas)},
    {"native_getAudioPresentations", "(I)Ljava/util/List;",
     reinterpret_cast<void*>(JniNativeGetAudioPresentations)},
    {"native_getMetrics", "()Landroid/os/PersistableBundle;",
     reinterpret_cast<void*>(JniNativeGetMetrics)},
    {"native_setLogSessionId", "(Ljava/lang/String;)V",
     reinterpret_cast<void*>(JniNativeSetLogSessionId)},
};

}  // namespace

bool registerMediaExtractor(JNIEnv* env) {
    jclass cls = env->FindClass("android/media/MediaExtractor");
    if (!cls) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        MBLOGE(kTag, "FindClass android/media/MediaExtractor failed");
        return false;
    }
    if (env->ExceptionCheck()) env->ExceptionClear();
    gFidNativeContext = env->GetFieldID(cls, "mNativeContext", "J");
    jint rc = env->RegisterNatives(cls, kMethods,
                                   static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(MediaExtractor) failed: %d", rc);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

}  // namespace oh_media
