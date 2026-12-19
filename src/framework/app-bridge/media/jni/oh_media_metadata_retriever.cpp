/*
 * oh_media_metadata_retriever.cpp
 *
 * Full FFmpeg libavformat + libavcodec + libswscale backed
 * android.media.MediaMetadataRetriever JNI bridge.
 */

#include "oh_media_bridge_common.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#include <algorithm>
#include <mutex>
#include <string>
#include <vector>

static const char* kTag = "OH_MediaMetadataRetriever";

namespace oh_media {

namespace {

jfieldID gFidNativeContext = nullptr;

struct MmrCtx {
    std::mutex mu;
    AVFormatContext* fmtCtx = nullptr;
    CustomAvioHandle* avioHandle = nullptr;
    int videoStreamIdx = -1;
    int audioStreamIdx = -1;

    ~MmrCtx() {
        resetLocked();
    }

    void resetLocked() {
        if (fmtCtx) {
            avformat_close_input(&fmtCtx);
            fmtCtx = nullptr;
        }
        if (avioHandle) {
            delete avioHandle;
            avioHandle = nullptr;
        }
        videoStreamIdx = -1;
        audioStreamIdx = -1;
    }

    void scanStreamsLocked() {
        videoStreamIdx = -1;
        audioStreamIdx = -1;
        if (!fmtCtx) return;
        for (unsigned i = 0; i < fmtCtx->nb_streams; ++i) {
            AVStream* st = fmtCtx->streams[i];
            if (st->codecpar->codec_type == AVMEDIA_TYPE_VIDEO &&
                !(st->disposition & AV_DISPOSITION_ATTACHED_PIC) &&
                videoStreamIdx < 0) {
                videoStreamIdx = static_cast<int>(i);
            } else if (st->codecpar->codec_type == AVMEDIA_TYPE_AUDIO &&
                       audioStreamIdx < 0) {
                audioStreamIdx = static_cast<int>(i);
            }
        }
    }
};

MmrCtx* getCtx(JNIEnv* env, jobject thiz) {
    if (!gFidNativeContext) return nullptr;
    return reinterpret_cast<MmrCtx*>(static_cast<uintptr_t>(
        env->GetLongField(thiz, gFidNativeContext)));
}

void setCtx(JNIEnv* env, jobject thiz, MmrCtx* ctx) {
    if (gFidNativeContext) {
        env->SetLongField(thiz, gFidNativeContext,
                          static_cast<jlong>(reinterpret_cast<uintptr_t>(ctx)));
    }
}

const char* findTag(const AVFormatContext* fmtCtx, const char* key) {
    if (!fmtCtx) return nullptr;
    if (fmtCtx->metadata) {
        AVDictionaryEntry* e = av_dict_get(fmtCtx->metadata, key, nullptr, 0);
        if (e && e->value && e->value[0] != '\0') return e->value;
    }
    for (unsigned i = 0; i < fmtCtx->nb_streams; ++i) {
        if (fmtCtx->streams[i]->metadata) {
            AVDictionaryEntry* e = av_dict_get(fmtCtx->streams[i]->metadata, key, nullptr, 0);
            if (e && e->value && e->value[0] != '\0') return e->value;
        }
    }
    return nullptr;
}

jobject createBitmapFromRgba(JNIEnv* env, const uint8_t* rgba, int w, int h) {
    if (!rgba || w <= 0 || h <= 0) return nullptr;
    jclass bmpCls = env->FindClass("android/graphics/Bitmap");
    jclass cfgCls = env->FindClass("android/graphics/Bitmap$Config");
    if (!bmpCls || !cfgCls) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        return nullptr;
    }
    jfieldID fidArgb8888 = env->GetStaticFieldID(cfgCls, "ARGB_8888",
                                                 "Landroid/graphics/Bitmap$Config;");
    jobject cfgObj = env->GetStaticObjectField(cfgCls, fidArgb8888);
    jmethodID midCreate = env->GetStaticMethodID(
        bmpCls, "createBitmap",
        "(IILandroid/graphics/Bitmap$Config;)Landroid/graphics/Bitmap;");
    jmethodID midCopy = env->GetMethodID(bmpCls, "copyPixelsFromBuffer", "(Ljava/nio/Buffer;)V");

    jobject bmp = env->CallStaticObjectMethod(bmpCls, midCreate, w, h, cfgObj);
    if (bmp && !env->ExceptionCheck()) {
        jobject bb = env->NewDirectByteBuffer(const_cast<uint8_t*>(rgba),
                                              static_cast<jlong>(w) * h * 4);
        if (bb) {
            env->CallVoidMethod(bmp, midCopy, bb);
            env->DeleteLocalRef(bb);
        }
    }
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        if (bmp) env->DeleteLocalRef(bmp);
        bmp = nullptr;
    }
    env->DeleteLocalRef(cfgObj);
    env->DeleteLocalRef(cfgCls);
    env->DeleteLocalRef(bmpCls);
    return bmp;
}

jobject decodeVideoFrameToBitmapLocked(JNIEnv* env, MmrCtx* ctx, int64_t timeUs,
                                       int option, int dstW, int dstH) {
    if (!ctx->fmtCtx || ctx->videoStreamIdx < 0) return nullptr;
    AVStream* st = ctx->fmtCtx->streams[ctx->videoStreamIdx];
    const AVCodec* codec = avcodec_find_decoder(st->codecpar->codec_id);
    if (!codec) {
        MBLOGE(kTag, "No FFmpeg decoder for codec_id=%d", st->codecpar->codec_id);
        return nullptr;
    }
    AVCodecContext* dec = avcodec_alloc_context3(codec);
    if (!dec) return nullptr;
    if (avcodec_parameters_to_context(dec, st->codecpar) < 0 ||
        avcodec_open2(dec, codec, nullptr) < 0) {
        avcodec_free_context(&dec);
        return nullptr;
    }

    int64_t targetUs = timeUs >= 0 ? timeUs : 0;
    int seekFlags = AVSEEK_FLAG_BACKWARD;
    // OPTION_NEXT_SYNC = 1 -> forward seek
    if (option == 1) seekFlags = 0;

    int64_t seekTs = av_rescale_q(targetUs, AVRational{1, 1000000}, st->time_base);
    if (st->start_time != AV_NOPTS_VALUE) seekTs += st->start_time;
    av_seek_frame(ctx->fmtCtx, ctx->videoStreamIdx, seekTs, seekFlags);
    avcodec_flush_buffers(dec);

    AVPacket* pkt = av_packet_alloc();
    AVFrame* frame = av_frame_alloc();
    AVFrame* bestFrame = av_frame_alloc();
    bool gotFrame = false;
    bool wantExact = (option == 3 && timeUs > 0);  // OPTION_CLOSEST = 3

    int maxPackets = wantExact ? 300 : 120;
    for (int i = 0; i < maxPackets; ++i) {
        av_packet_unref(pkt);
        int rc = av_read_frame(ctx->fmtCtx, pkt);
        if (rc < 0) break;
        if (pkt->stream_index != ctx->videoStreamIdx) continue;
        if (avcodec_send_packet(dec, pkt) < 0) continue;
        while (avcodec_receive_frame(dec, frame) == 0) {
            int64_t pts = (frame->pts != AV_NOPTS_VALUE) ? frame->pts : frame->best_effort_timestamp;
            int64_t frameUs = (pts != AV_NOPTS_VALUE)
                ? av_rescale_q(pts, st->time_base, AVRational{1, 1000000})
                : 0;
            av_frame_unref(bestFrame);
            av_frame_move_ref(bestFrame, frame);
            gotFrame = true;
            if (!wantExact || frameUs >= targetUs) {
                goto done_decode;
            }
        }
    }
    // Flush decoder if nothing decoded yet (e.g. single-frame / short clip).
    if (!gotFrame) {
        avcodec_send_packet(dec, nullptr);
        if (avcodec_receive_frame(dec, frame) == 0) {
            av_frame_move_ref(bestFrame, frame);
            gotFrame = true;
        }
    }

done_decode:
    jobject bitmap = nullptr;
    if (gotFrame && bestFrame->width > 0 && bestFrame->height > 0) {
        int outW = (dstW > 0) ? dstW : bestFrame->width;
        int outH = (dstH > 0) ? dstH : bestFrame->height;
        SwsContext* sws = sws_getContext(
            bestFrame->width, bestFrame->height, static_cast<AVPixelFormat>(bestFrame->format),
            outW, outH, AV_PIX_FMT_RGBA, SWS_BILINEAR, nullptr, nullptr, nullptr);
        if (sws) {
            std::vector<uint8_t> rgba(static_cast<size_t>(outW) * outH * 4);
            uint8_t* dstData[4] = {rgba.data(), nullptr, nullptr, nullptr};
            int dstLinesize[4] = {outW * 4, 0, 0, 0};
            sws_scale(sws, bestFrame->data, bestFrame->linesize, 0, bestFrame->height,
                      dstData, dstLinesize);
            sws_freeContext(sws);
            bitmap = createBitmapFromRgba(env, rgba.data(), outW, outH);
        }
    }

    av_frame_free(&bestFrame);
    av_frame_free(&frame);
    av_packet_free(&pkt);
    avcodec_free_context(&dec);
    return bitmap;
}

void JniNativeInit(JNIEnv* env, jclass clazz) {
    gFidNativeContext = env->GetFieldID(clazz, "mNativeContext", "J");
}

void JniNativeSetup(JNIEnv* env, jobject thiz) {
    setCtx(env, thiz, new MmrCtx());
}

void JniRelease(JNIEnv* env, jobject thiz) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (ctx) {
        setCtx(env, thiz, nullptr);
        delete ctx;
    }
}

void JniNativeFinalize(JNIEnv* env, jobject thiz) {
    JniRelease(env, thiz);
}

void JniSetDataSourcePath(JNIEnv* env, jobject thiz, jobject /*httpBinder*/,
                          jstring jpath, jobjectArray /*keys*/, jobjectArray /*vals*/) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) {
        throwIllegalState(env, "MediaMetadataRetriever not initialized");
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
        MBLOGE(kTag, "setDataSource(%s) failed: %s", path.c_str(), errBuf);
        throwRuntimeException(env, errBuf);
        return;
    }
    ctx->scanStreamsLocked();
    MBLOGI(kTag, "setDataSource(%s) ok: vIdx=%d aIdx=%d dur=%lldus",
           path.c_str(), ctx->videoStreamIdx, ctx->audioStreamIdx,
           (long long)ctx->fmtCtx->duration);
}

void JniSetDataSourceFd(JNIEnv* env, jobject thiz, jobject fdObj, jlong offset, jlong length) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) {
        throwIllegalState(env, "MediaMetadataRetriever not initialized");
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
        throwRuntimeException(env, errBuf);
        return;
    }
    ctx->scanStreamsLocked();
}

void JniSetDataSourceMediaDataSource(JNIEnv* env, jobject thiz, jobject ds) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) {
        throwIllegalState(env, "MediaMetadataRetriever not initialized");
        return;
    }
    std::lock_guard<std::mutex> lk(ctx->mu);
    ctx->resetLocked();
    int rc = openAvFormatFromMediaDataSource(env, ds, &ctx->fmtCtx, &ctx->avioHandle);
    if (rc < 0) {
        char errBuf[128] = {};
        av_strerror(rc, errBuf, sizeof(errBuf));
        throwRuntimeException(env, errBuf);
        return;
    }
    ctx->scanStreamsLocked();
}

jstring JniExtractMetadata(JNIEnv* env, jobject thiz, jint keyCode) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->fmtCtx) return nullptr;

    char buf[128] = {};
    const char* val = nullptr;
    AVStream* vst = (ctx->videoStreamIdx >= 0) ? ctx->fmtCtx->streams[ctx->videoStreamIdx] : nullptr;
    AVStream* ast = (ctx->audioStreamIdx >= 0) ? ctx->fmtCtx->streams[ctx->audioStreamIdx] : nullptr;

    switch (keyCode) {
        case 0:  val = findTag(ctx->fmtCtx, "track"); break;           // CD_TRACK_NUMBER
        case 1:  val = findTag(ctx->fmtCtx, "album"); break;           // ALBUM
        case 2:  val = findTag(ctx->fmtCtx, "artist"); break;          // ARTIST
        case 3:  val = findTag(ctx->fmtCtx, "author"); break;          // AUTHOR
        case 4:  val = findTag(ctx->fmtCtx, "composer"); break;        // COMPOSER
        case 5:  val = findTag(ctx->fmtCtx, "creation_time"); break;   // DATE
        case 6:  val = findTag(ctx->fmtCtx, "genre"); break;           // GENRE
        case 7:  val = findTag(ctx->fmtCtx, "title"); break;           // TITLE
        case 8:  val = findTag(ctx->fmtCtx, "date"); break;            // YEAR
        case 9: {  // METADATA_KEY_DURATION (milliseconds)
            int64_t durMs = 0;
            if (ctx->fmtCtx->duration != AV_NOPTS_VALUE && ctx->fmtCtx->duration > 0) {
                durMs = av_rescale_q(ctx->fmtCtx->duration, AVRational{1, AV_TIME_BASE}, AVRational{1, 1000});
            } else if (vst && vst->duration != AV_NOPTS_VALUE && vst->duration > 0) {
                durMs = av_rescale_q(vst->duration, vst->time_base, AVRational{1, 1000});
            } else if (ast && ast->duration != AV_NOPTS_VALUE && ast->duration > 0) {
                durMs = av_rescale_q(ast->duration, ast->time_base, AVRational{1, 1000});
            }
            snprintf(buf, sizeof(buf), "%lld", (long long)durMs);
            val = buf;
            break;
        }
        case 10: {  // METADATA_KEY_NUM_TRACKS
            snprintf(buf, sizeof(buf), "%u", ctx->fmtCtx->nb_streams);
            val = buf;
            break;
        }
        case 12:  // METADATA_KEY_MIMETYPE
            val = containerFormatToMime(ctx->fmtCtx);
            break;
        case 13: val = findTag(ctx->fmtCtx, "album_artist"); break;
        case 14: val = findTag(ctx->fmtCtx, "disc"); break;
        case 16:  // METADATA_KEY_HAS_AUDIO
            if (ast) val = "yes";
            break;
        case 17:  // METADATA_KEY_HAS_VIDEO
            if (vst) val = "yes";
            break;
        case 18:  // METADATA_KEY_VIDEO_WIDTH
            if (vst && vst->codecpar->width > 0) {
                snprintf(buf, sizeof(buf), "%d", vst->codecpar->width);
                val = buf;
            }
            break;
        case 19:  // METADATA_KEY_VIDEO_HEIGHT
            if (vst && vst->codecpar->height > 0) {
                snprintf(buf, sizeof(buf), "%d", vst->codecpar->height);
                val = buf;
            }
            break;
        case 20: {  // METADATA_KEY_BITRATE
            int64_t br = ctx->fmtCtx->bit_rate;
            if (br <= 0 && vst) br = vst->codecpar->bit_rate;
            if (br <= 0 && ast) br = ast->codecpar->bit_rate;
            if (br > 0) {
                snprintf(buf, sizeof(buf), "%lld", (long long)br);
                val = buf;
            }
            break;
        }
        case 24:  // METADATA_KEY_VIDEO_ROTATION
            if (vst) {
                snprintf(buf, sizeof(buf), "%d", getStreamRotation(vst));
                val = buf;
            }
            break;
        case 25:  // METADATA_KEY_CAPTURE_FRAMERATE
            if (vst) {
                AVRational fr = av_guess_frame_rate(ctx->fmtCtx, vst, nullptr);
                if (fr.num > 0 && fr.den > 0) {
                    snprintf(buf, sizeof(buf), "%.2f", av_q2d(fr));
                    val = buf;
                }
            }
            break;
        case 32:  // METADATA_KEY_VIDEO_FRAME_COUNT
            if (vst && vst->nb_frames > 0) {
                snprintf(buf, sizeof(buf), "%lld", (long long)vst->nb_frames);
                val = buf;
            }
            break;
        case 38:  // METADATA_KEY_SAMPLERATE
            if (ast && ast->codecpar->sample_rate > 0) {
                snprintf(buf, sizeof(buf), "%d", ast->codecpar->sample_rate);
                val = buf;
            }
            break;
        case 39:  // METADATA_KEY_BITS_PER_SAMPLE
            if (ast) {
                int bps = ast->codecpar->bits_per_raw_sample;
                if (bps <= 0) bps = 16;
                snprintf(buf, sizeof(buf), "%d", bps);
                val = buf;
            }
            break;
        default:
            break;
    }
    return val ? env->NewStringUTF(val) : nullptr;
}

jobject JniGetFrameAtTime(JNIEnv* env, jobject thiz, jlong timeUs, jint option,
                          jint dstW, jint dstH, jobject /*params*/) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return decodeVideoFrameToBitmapLocked(env, ctx, timeUs, option, dstW, dstH);
}

jobject JniGetFrameAtIndex(JNIEnv* env, jobject thiz, jint frameIndex, jint numFrames,
                           jobject /*params*/) {
    jclass listCls = env->FindClass("java/util/ArrayList");
    jmethodID init = env->GetMethodID(listCls, "<init>", "()V");
    jmethodID add = env->GetMethodID(listCls, "add", "(Ljava/lang/Object;)Z");
    jobject list = env->NewObject(listCls, init);
    MmrCtx* ctx = getCtx(env, thiz);
    if (ctx && numFrames > 0) {
        std::lock_guard<std::mutex> lk(ctx->mu);
        int64_t approxUs = static_cast<int64_t>(frameIndex) * 33333LL;
        jobject bmp = decodeVideoFrameToBitmapLocked(env, ctx, approxUs, 3, -1, -1);
        if (bmp) {
            env->CallBooleanMethod(list, add, bmp);
            env->DeleteLocalRef(bmp);
        }
    }
    env->DeleteLocalRef(listCls);
    return list;
}

jobject JniGetImageAtIndex(JNIEnv* env, jobject thiz, jint /*imageIndex*/, jobject /*params*/) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    return decodeVideoFrameToBitmapLocked(env, ctx, 0, 2, -1, -1);
}

jobject JniGetThumbnailImageAtIndex(JNIEnv* env, jobject thiz, jint /*imageIndex*/,
                                    jobject /*params*/, jint targetSize, jint /*maxPixels*/) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    int dim = targetSize > 0 ? targetSize : -1;
    return decodeVideoFrameToBitmapLocked(env, ctx, 0, 2, dim, dim);
}

jbyteArray JniGetEmbeddedPicture(JNIEnv* env, jobject thiz, jint /*pictureType*/) {
    MmrCtx* ctx = getCtx(env, thiz);
    if (!ctx) return nullptr;
    std::lock_guard<std::mutex> lk(ctx->mu);
    if (!ctx->fmtCtx) return nullptr;
    for (unsigned i = 0; i < ctx->fmtCtx->nb_streams; ++i) {
        AVStream* st = ctx->fmtCtx->streams[i];
        if ((st->disposition & AV_DISPOSITION_ATTACHED_PIC) && st->attached_pic.size > 0) {
            jbyteArray arr = env->NewByteArray(st->attached_pic.size);
            if (arr) {
                env->SetByteArrayRegion(arr, 0, st->attached_pic.size,
                                        reinterpret_cast<const jbyte*>(st->attached_pic.data));
            }
            return arr;
        }
    }
    return nullptr;
}

const JNINativeMethod kMethods[] = {
    {"native_init", "()V", reinterpret_cast<void*>(JniNativeInit)},
    {"native_setup", "()V", reinterpret_cast<void*>(JniNativeSetup)},
    {"native_finalize", "()V", reinterpret_cast<void*>(JniNativeFinalize)},
    {"release", "()V", reinterpret_cast<void*>(JniRelease)},
    {"_setDataSource",
     "(Landroid/os/IBinder;Ljava/lang/String;[Ljava/lang/String;[Ljava/lang/String;)V",
     reinterpret_cast<void*>(JniSetDataSourcePath)},
    {"_setDataSource", "(Ljava/io/FileDescriptor;JJ)V",
     reinterpret_cast<void*>(JniSetDataSourceFd)},
    {"_setDataSource", "(Landroid/media/MediaDataSource;)V",
     reinterpret_cast<void*>(JniSetDataSourceMediaDataSource)},
    {"nativeExtractMetadata", "(I)Ljava/lang/String;",
     reinterpret_cast<void*>(JniExtractMetadata)},
    {"_getFrameAtTime",
     "(JIIILandroid/media/MediaMetadataRetriever$BitmapParams;)Landroid/graphics/Bitmap;",
     reinterpret_cast<void*>(JniGetFrameAtTime)},
    {"_getFrameAtIndex",
     "(IILandroid/media/MediaMetadataRetriever$BitmapParams;)Ljava/util/List;",
     reinterpret_cast<void*>(JniGetFrameAtIndex)},
    {"_getImageAtIndex",
     "(ILandroid/media/MediaMetadataRetriever$BitmapParams;)Landroid/graphics/Bitmap;",
     reinterpret_cast<void*>(JniGetImageAtIndex)},
    {"getThumbnailImageAtIndex",
     "(ILandroid/media/MediaMetadataRetriever$BitmapParams;II)Landroid/graphics/Bitmap;",
     reinterpret_cast<void*>(JniGetThumbnailImageAtIndex)},
    {"getEmbeddedPicture", "(I)[B", reinterpret_cast<void*>(JniGetEmbeddedPicture)},
};

}  // namespace

bool registerMediaMetadataRetriever(JNIEnv* env) {
    jclass cls = env->FindClass("android/media/MediaMetadataRetriever");
    if (!cls) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        MBLOGE(kTag, "FindClass android/media/MediaMetadataRetriever failed");
        return false;
    }
    if (env->ExceptionCheck()) env->ExceptionClear();
    gFidNativeContext = env->GetFieldID(cls, "mNativeContext", "J");
    jint rc = env->RegisterNatives(cls, kMethods,
                                   static_cast<jint>(sizeof(kMethods) / sizeof(kMethods[0])));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        MBLOGE(kTag, "RegisterNatives(MediaMetadataRetriever) failed: %d", rc);
        if (env->ExceptionCheck()) env->ExceptionClear();
        return false;
    }
    return true;
}

}  // namespace oh_media
