/*
 * oh_media_bridge_common.cpp
 *
 * Shared JNI utilities, FFmpeg AVIO adapters, CSD/MIME/MediaFormat helpers,
 * and JNI_OnLoad registration entry point for liboh_media_bridge.so.
 */

#include "oh_media_bridge_common.h"

#include <android/native_window_jni.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <mutex>

static const char* kTag = "OH_MediaBridge";

namespace oh_media {

static JavaVM* gVm = nullptr;

namespace {

struct CachedClasses {
    jclass hashMap = nullptr;
    jmethodID hashMapInit = nullptr;
    jmethodID hashMapPut = nullptr;

    jclass integerCls = nullptr;
    jmethodID integerValueOf = nullptr;

    jclass longCls = nullptr;
    jmethodID longValueOf = nullptr;

    jclass floatCls = nullptr;
    jmethodID floatValueOf = nullptr;

    jclass byteBufferCls = nullptr;
    jmethodID bbAllocateDirect = nullptr;
    jmethodID bbOrder = nullptr;
    jmethodID bbPosition = nullptr;
    jmethodID bbSetPosition = nullptr;
    jmethodID bbLimit = nullptr;
    jmethodID bbSetLimit = nullptr;
    jmethodID bbCapacity = nullptr;
    jmethodID bbHasArray = nullptr;
    jmethodID bbArray = nullptr;
    jmethodID bbArrayOffset = nullptr;

    jclass byteOrderCls = nullptr;
    jmethodID boNativeOrder = nullptr;

    jclass fdCls = nullptr;
    jfieldID fdDescriptor = nullptr;
};

CachedClasses gCls;

bool initCachedClasses(JNIEnv* env) {
    auto cacheClass = [&](const char* name) -> jclass {
        jclass local = env->FindClass(name);
        if (!local) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            MBLOGE(kTag, "FindClass(%s) failed", name);
            return nullptr;
        }
        jclass global = static_cast<jclass>(env->NewGlobalRef(local));
        env->DeleteLocalRef(local);
        return global;
    };

    gCls.hashMap = cacheClass("java/util/HashMap");
    if (!gCls.hashMap) return false;
    gCls.hashMapInit = env->GetMethodID(gCls.hashMap, "<init>", "()V");
    gCls.hashMapPut = env->GetMethodID(gCls.hashMap, "put",
                                       "(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;");

    gCls.integerCls = cacheClass("java/lang/Integer");
    gCls.integerValueOf = env->GetStaticMethodID(gCls.integerCls, "valueOf", "(I)Ljava/lang/Integer;");

    gCls.longCls = cacheClass("java/lang/Long");
    gCls.longValueOf = env->GetStaticMethodID(gCls.longCls, "valueOf", "(J)Ljava/lang/Long;");

    gCls.floatCls = cacheClass("java/lang/Float");
    gCls.floatValueOf = env->GetStaticMethodID(gCls.floatCls, "valueOf", "(F)Ljava/lang/Float;");

    gCls.byteBufferCls = cacheClass("java/nio/ByteBuffer");
    gCls.bbAllocateDirect = env->GetStaticMethodID(gCls.byteBufferCls, "allocateDirect",
                                                   "(I)Ljava/nio/ByteBuffer;");
    gCls.bbOrder = env->GetMethodID(gCls.byteBufferCls, "order",
                                    "(Ljava/nio/ByteOrder;)Ljava/nio/ByteBuffer;");
    gCls.bbPosition = env->GetMethodID(gCls.byteBufferCls, "position", "()I");
    gCls.bbSetPosition = env->GetMethodID(gCls.byteBufferCls, "position", "(I)Ljava/nio/Buffer;");
    gCls.bbLimit = env->GetMethodID(gCls.byteBufferCls, "limit", "()I");
    gCls.bbSetLimit = env->GetMethodID(gCls.byteBufferCls, "limit", "(I)Ljava/nio/Buffer;");
    gCls.bbCapacity = env->GetMethodID(gCls.byteBufferCls, "capacity", "()I");
    gCls.bbHasArray = env->GetMethodID(gCls.byteBufferCls, "hasArray", "()Z");
    gCls.bbArray = env->GetMethodID(gCls.byteBufferCls, "array", "()[B");
    gCls.bbArrayOffset = env->GetMethodID(gCls.byteBufferCls, "arrayOffset", "()I");

    gCls.byteOrderCls = cacheClass("java/nio/ByteOrder");
    gCls.boNativeOrder = env->GetStaticMethodID(gCls.byteOrderCls, "nativeOrder",
                                                "()Ljava/nio/ByteOrder;");

    gCls.fdCls = cacheClass("java/io/FileDescriptor");
    gCls.fdDescriptor = env->GetFieldID(gCls.fdCls, "descriptor", "I");

    return gCls.hashMapPut && gCls.bbAllocateDirect && gCls.fdDescriptor;
}

// --- Custom AVIO callbacks for FileDescriptor ---
int fdReadPacket(void* opaque, uint8_t* buf, int bufSize) {
    auto* h = static_cast<CustomAvioHandle*>(opaque);
    if (!h || h->dupFd < 0 || bufSize <= 0) return AVERROR_EOF;
    int64_t remaining = h->length - h->pos;
    if (remaining <= 0) return AVERROR_EOF;
    size_t toRead = static_cast<size_t>(std::min<int64_t>(bufSize, remaining));
    ssize_t n;
    do {
        n = pread(h->dupFd, buf, toRead, static_cast<off_t>(h->offset + h->pos));
    } while (n < 0 && errno == EINTR);
    if (n <= 0) return (n == 0) ? AVERROR_EOF : AVERROR(errno);
    h->pos += n;
    return static_cast<int>(n);
}

int64_t fdSeek(void* opaque, int64_t offset, int whence) {
    auto* h = static_cast<CustomAvioHandle*>(opaque);
    if (!h || h->dupFd < 0) return -1;
    if (whence == AVSEEK_SIZE) {
        return h->length;
    }
    int64_t newPos = h->pos;
    int base = whence & ~AVSEEK_FORCE;
    if (base == SEEK_SET) newPos = offset;
    else if (base == SEEK_CUR) newPos = h->pos + offset;
    else if (base == SEEK_END) newPos = h->length + offset;
    else return -1;
    if (newPos < 0) return -1;
    if (newPos > h->length) newPos = h->length;
    h->pos = newPos;
    return h->pos;
}

// --- Custom AVIO callbacks for Java MediaDataSource ---
int dsReadPacket(void* opaque, uint8_t* buf, int bufSize) {
    auto* h = static_cast<CustomAvioHandle*>(opaque);
    if (!h || !h->javaDataSource || bufSize <= 0) return AVERROR_EOF;
    JniEnvGuard guard;
    if (!guard.valid()) return AVERROR(EIO);
    JNIEnv* env = guard.env();

    jbyteArray jbuf = env->NewByteArray(bufSize);
    if (!jbuf) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        return AVERROR(ENOMEM);
    }
    jint n = env->CallIntMethod(h->javaDataSource, h->midReadAt,
                                static_cast<jlong>(h->pos), jbuf, 0, bufSize);
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        env->DeleteLocalRef(jbuf);
        return AVERROR(EIO);
    }
    if (n <= 0) {
        env->DeleteLocalRef(jbuf);
        return AVERROR_EOF;
    }
    env->GetByteArrayRegion(jbuf, 0, n, reinterpret_cast<jbyte*>(buf));
    env->DeleteLocalRef(jbuf);
    h->pos += n;
    return n;
}

int64_t dsSeek(void* opaque, int64_t offset, int whence) {
    auto* h = static_cast<CustomAvioHandle*>(opaque);
    if (!h || !h->javaDataSource) return -1;
    if (whence == AVSEEK_SIZE) {
        return h->dataSourceSize;
    }
    int64_t newPos = h->pos;
    int base = whence & ~AVSEEK_FORCE;
    if (base == SEEK_SET) newPos = offset;
    else if (base == SEEK_CUR) newPos = h->pos + offset;
    else if (base == SEEK_END) {
        if (h->dataSourceSize < 0) return -1;
        newPos = h->dataSourceSize + offset;
    } else {
        return -1;
    }
    if (newPos < 0) return -1;
    if (h->dataSourceSize >= 0 && newPos > h->dataSourceSize) newPos = h->dataSourceSize;
    h->pos = newPos;
    return h->pos;
}

int aacSampleRateIndex(int sr) {
    static const int kRates[] = {
        96000, 88200, 64000, 48000, 44100, 32000,
        24000, 22050, 16000, 12000, 11025, 8000, 7350
    };
    for (int i = 0; i < 13; ++i) {
        if (kRates[i] == sr) return i;
    }
    return 4;  // 44100 fallback
}

}  // namespace

JavaVM* getJavaVM() { return gVm; }

JniEnvGuard::JniEnvGuard() {
    if (!gVm) return;
    jint r = gVm->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6);
    if (r == JNI_EDETACHED) {
        if (gVm->AttachCurrentThread(&env_, nullptr) == JNI_OK) {
            attached_ = true;
        } else {
            env_ = nullptr;
        }
    } else if (r != JNI_OK) {
        env_ = nullptr;
    }
}

JniEnvGuard::~JniEnvGuard() {
    if (attached_ && gVm) {
        gVm->DetachCurrentThread();
    }
}

void throwException(JNIEnv* env, const char* className, const char* msg) {
    if (!env) return;
    if (env->ExceptionCheck()) return;
    jclass cls = env->FindClass(className);
    if (cls) {
        env->ThrowNew(cls, msg ? msg : "");
        env->DeleteLocalRef(cls);
    }
}

void throwIOException(JNIEnv* env, const char* msg) {
    throwException(env, "java/io/IOException", msg);
}

void throwIllegalArgument(JNIEnv* env, const char* msg) {
    throwException(env, "java/lang/IllegalArgumentException", msg);
}

void throwIllegalState(JNIEnv* env, const char* msg) {
    throwException(env, "java/lang/IllegalStateException", msg);
}

void throwRuntimeException(JNIEnv* env, const char* msg) {
    throwException(env, "java/lang/RuntimeException", msg);
}

int getFdFromFileDescriptor(JNIEnv* env, jobject fdObj) {
    if (!env || !fdObj || !gCls.fdDescriptor) return -1;
    return env->GetIntField(fdObj, gCls.fdDescriptor);
}

std::string jstringToString(JNIEnv* env, jstring s) {
    if (!env || !s) return {};
    const char* utf = env->GetStringUTFChars(s, nullptr);
    if (!utf) return {};
    std::string out(utf);
    env->ReleaseStringUTFChars(s, utf);
    return out;
}

jobject makeJavaDirectByteBuffer(JNIEnv* env, const uint8_t* data, size_t len) {
    jobject bb = env->CallStaticObjectMethod(gCls.byteBufferCls, gCls.bbAllocateDirect,
                                             static_cast<jint>(len));
    if (!bb || env->ExceptionCheck()) return nullptr;
    jobject nativeOrder = env->CallStaticObjectMethod(gCls.byteOrderCls, gCls.boNativeOrder);
    if (nativeOrder) {
        jobject ordered = env->CallObjectMethod(bb, gCls.bbOrder, nativeOrder);
        if (ordered) env->DeleteLocalRef(ordered);
        env->DeleteLocalRef(nativeOrder);
    }
    if (data && len > 0) {
        void* dst = env->GetDirectBufferAddress(bb);
        if (dst) {
            memcpy(dst, data, len);
        }
    }
    return bb;
}

bool readJavaByteBuffer(JNIEnv* env, jobject byteBuf, std::vector<uint8_t>& out) {
    out.clear();
    if (!env || !byteBuf) return false;
    jint pos = env->CallIntMethod(byteBuf, gCls.bbPosition);
    jint lim = env->CallIntMethod(byteBuf, gCls.bbLimit);
    if (env->ExceptionCheck()) { env->ExceptionClear(); return false; }
    if (lim <= pos) return true;
    size_t len = static_cast<size_t>(lim - pos);
    void* direct = env->GetDirectBufferAddress(byteBuf);
    if (direct) {
        out.resize(len);
        memcpy(out.data(), static_cast<const uint8_t*>(direct) + pos, len);
        return true;
    }
    if (env->CallBooleanMethod(byteBuf, gCls.bbHasArray)) {
        auto arr = static_cast<jbyteArray>(env->CallObjectMethod(byteBuf, gCls.bbArray));
        jint arrOff = env->CallIntMethod(byteBuf, gCls.bbArrayOffset);
        if (arr) {
            out.resize(len);
            env->GetByteArrayRegion(arr, arrOff + pos, static_cast<jsize>(len),
                                    reinterpret_cast<jbyte*>(out.data()));
            env->DeleteLocalRef(arr);
            return true;
        }
    }
    return false;
}

jint writeJavaByteBuffer(JNIEnv* env, jobject byteBuf, jint offset,
                         const uint8_t* data, size_t len) {
    if (!env || !byteBuf || offset < 0) {
        throwIllegalArgument(env, "Invalid ByteBuffer or negative offset");
        return -1;
    }
    jint cap = env->CallIntMethod(byteBuf, gCls.bbCapacity);
    if (env->ExceptionCheck()) return -1;
    if (static_cast<int64_t>(offset) + static_cast<int64_t>(len) > cap) {
        throwIllegalArgument(env, "ByteBuffer capacity too small for sample");
        return -1;
    }
    void* direct = env->GetDirectBufferAddress(byteBuf);
    if (direct) {
        if (len > 0 && data) {
            memcpy(static_cast<uint8_t*>(direct) + offset, data, len);
        }
    } else if (env->CallBooleanMethod(byteBuf, gCls.bbHasArray)) {
        auto arr = static_cast<jbyteArray>(env->CallObjectMethod(byteBuf, gCls.bbArray));
        jint arrOff = env->CallIntMethod(byteBuf, gCls.bbArrayOffset);
        if (!arr) {
            throwIllegalArgument(env, "ByteBuffer has no backing array");
            return -1;
        }
        if (len > 0 && data) {
            env->SetByteArrayRegion(arr, arrOff + offset, static_cast<jsize>(len),
                                    reinterpret_cast<const jbyte*>(data));
        }
        env->DeleteLocalRef(arr);
    } else {
        throwIllegalArgument(env, "Unsupported ByteBuffer type (neither direct nor array-backed)");
        return -1;
    }
    // Standard Android MediaExtractor contract: limit = offset + size, position = offset.
    jobject r1 = env->CallObjectMethod(byteBuf, gCls.bbSetLimit,
                                       static_cast<jint>(offset + len));
    if (r1) env->DeleteLocalRef(r1);
    jobject r2 = env->CallObjectMethod(byteBuf, gCls.bbSetPosition, offset);
    if (r2) env->DeleteLocalRef(r2);
    return static_cast<jint>(len);
}

jobject createHashMap(JNIEnv* env) {
    return env->NewObject(gCls.hashMap, gCls.hashMapInit);
}

void mapPutString(JNIEnv* env, jobject map, const char* key, const char* val) {
    if (!key || !val) return;
    jstring jk = env->NewStringUTF(key);
    jstring jv = env->NewStringUTF(val);
    jobject prev = env->CallObjectMethod(map, gCls.hashMapPut, jk, jv);
    if (prev) env->DeleteLocalRef(prev);
    env->DeleteLocalRef(jk);
    env->DeleteLocalRef(jv);
}

void mapPutInt(JNIEnv* env, jobject map, const char* key, int32_t val) {
    jstring jk = env->NewStringUTF(key);
    jobject jv = env->CallStaticObjectMethod(gCls.integerCls, gCls.integerValueOf, val);
    jobject prev = env->CallObjectMethod(map, gCls.hashMapPut, jk, jv);
    if (prev) env->DeleteLocalRef(prev);
    env->DeleteLocalRef(jk);
    env->DeleteLocalRef(jv);
}

void mapPutLong(JNIEnv* env, jobject map, const char* key, int64_t val) {
    jstring jk = env->NewStringUTF(key);
    jobject jv = env->CallStaticObjectMethod(gCls.longCls, gCls.longValueOf, val);
    jobject prev = env->CallObjectMethod(map, gCls.hashMapPut, jk, jv);
    if (prev) env->DeleteLocalRef(prev);
    env->DeleteLocalRef(jk);
    env->DeleteLocalRef(jv);
}

void mapPutFloat(JNIEnv* env, jobject map, const char* key, float val) {
    jstring jk = env->NewStringUTF(key);
    jobject jv = env->CallStaticObjectMethod(gCls.floatCls, gCls.floatValueOf, val);
    jobject prev = env->CallObjectMethod(map, gCls.hashMapPut, jk, jv);
    if (prev) env->DeleteLocalRef(prev);
    env->DeleteLocalRef(jk);
    env->DeleteLocalRef(jv);
}

void mapPutByteBuffer(JNIEnv* env, jobject map, const char* key,
                      const uint8_t* data, size_t len) {
    if (!data || len == 0) return;
    jobject bb = makeJavaDirectByteBuffer(env, data, len);
    if (!bb) return;
    jstring jk = env->NewStringUTF(key);
    jobject prev = env->CallObjectMethod(map, gCls.hashMapPut, jk, bb);
    if (prev) env->DeleteLocalRef(prev);
    env->DeleteLocalRef(jk);
    env->DeleteLocalRef(bb);
}

const char* avCodecIdToMime(AVCodecID id) {
    switch (id) {
        case AV_CODEC_ID_H264:        return "video/avc";
        case AV_CODEC_ID_HEVC:        return "video/hevc";
        case AV_CODEC_ID_VP8:         return "video/x-vnd.on2.vp8";
        case AV_CODEC_ID_VP9:         return "video/x-vnd.on2.vp9";
        case AV_CODEC_ID_MPEG4:       return "video/mp4v-es";
        case AV_CODEC_ID_MPEG2VIDEO:  return "video/mpeg2";
        case AV_CODEC_ID_H263:        return "video/3gpp";
        case AV_CODEC_ID_MJPEG:       return "image/jpeg";
        case AV_CODEC_ID_AAC:
        case AV_CODEC_ID_AAC_LATM:    return "audio/mp4a-latm";
        case AV_CODEC_ID_MP3:         return "audio/mpeg";
        case AV_CODEC_ID_OPUS:        return "audio/opus";
        case AV_CODEC_ID_VORBIS:      return "audio/vorbis";
        case AV_CODEC_ID_FLAC:        return "audio/flac";
        case AV_CODEC_ID_AMR_NB:      return "audio/3gpp";
        case AV_CODEC_ID_AMR_WB:      return "audio/amr-wb";
        case AV_CODEC_ID_PCM_S16LE:
        case AV_CODEC_ID_PCM_S16BE:
        case AV_CODEC_ID_PCM_U8:
        case AV_CODEC_ID_PCM_F32LE:   return "audio/raw";
        default:                      return "application/octet-stream";
    }
}

AVCodecID mimeToAvCodecId(const std::string& mime) {
    if (mime == "video/avc")             return AV_CODEC_ID_H264;
    if (mime == "video/hevc")            return AV_CODEC_ID_HEVC;
    if (mime == "video/x-vnd.on2.vp8")   return AV_CODEC_ID_VP8;
    if (mime == "video/x-vnd.on2.vp9")   return AV_CODEC_ID_VP9;
    if (mime == "video/mp4v-es")         return AV_CODEC_ID_MPEG4;
    if (mime == "video/mpeg2")           return AV_CODEC_ID_MPEG2VIDEO;
    if (mime == "audio/mp4a-latm")       return AV_CODEC_ID_AAC;
    if (mime == "audio/mpeg")            return AV_CODEC_ID_MP3;
    if (mime == "audio/opus")            return AV_CODEC_ID_OPUS;
    if (mime == "audio/vorbis")          return AV_CODEC_ID_VORBIS;
    if (mime == "audio/flac")            return AV_CODEC_ID_FLAC;
    if (mime == "audio/3gpp")            return AV_CODEC_ID_AMR_NB;
    if (mime == "audio/amr-wb")          return AV_CODEC_ID_AMR_WB;
    if (mime == "audio/raw")             return AV_CODEC_ID_PCM_S16LE;
    return AV_CODEC_ID_NONE;
}

const char* containerFormatToMime(const AVFormatContext* fmtCtx) {
    if (!fmtCtx || !fmtCtx->iformat || !fmtCtx->iformat->name) return "application/octet-stream";
    const char* name = fmtCtx->iformat->name;
    bool hasVideo = false;
    for (unsigned i = 0; i < fmtCtx->nb_streams; ++i) {
        if (fmtCtx->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_VIDEO &&
            !(fmtCtx->streams[i]->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
            hasVideo = true;
            break;
        }
    }
    if (strstr(name, "mp4") || strstr(name, "mov") || strstr(name, "3gp") || strstr(name, "m4a")) {
        return hasVideo ? "video/mp4" : "audio/mp4";
    }
    if (strstr(name, "matroska") || strstr(name, "webm")) {
        return strstr(name, "webm") ? (hasVideo ? "video/webm" : "audio/webm")
                                    : (hasVideo ? "video/x-matroska" : "audio/x-matroska");
    }
    if (strstr(name, "mp3"))    return "audio/mpeg";
    if (strstr(name, "aac"))    return "audio/aac-adts";
    if (strstr(name, "ogg"))    return "application/ogg";
    if (strstr(name, "flac"))   return "audio/flac";
    if (strstr(name, "wav"))    return "audio/x-wav";
    if (strstr(name, "mpegts")) return "video/mp2ts";
    if (strstr(name, "flv"))    return "video/x-flv";
    if (strstr(name, "amr"))    return "audio/amr";
    return hasVideo ? "video/mp4" : "audio/mpeg";
}

void extractCsdBuffers(const AVCodecParameters* par,
                       std::vector<uint8_t>& csd0,
                       std::vector<uint8_t>& csd1) {
    csd0.clear();
    csd1.clear();
    if (!par) return;
    const uint8_t* extra = par->extradata;
    int size = par->extradata_size;
    static const uint8_t kStartCode[4] = {0x00, 0x00, 0x00, 0x01};

    if (par->codec_id == AV_CODEC_ID_H264) {
        if (extra && size >= 7 && extra[0] == 1) {
            // AVCDecoderConfigurationRecord -> Annex-B SPS in csd-0, PPS in csd-1.
            int pos = 5;
            int numSps = extra[pos++] & 0x1F;
            for (int i = 0; i < numSps && pos + 2 <= size; ++i) {
                int len = (extra[pos] << 8) | extra[pos + 1];
                pos += 2;
                if (pos + len > size) break;
                csd0.insert(csd0.end(), kStartCode, kStartCode + 4);
                csd0.insert(csd0.end(), extra + pos, extra + pos + len);
                pos += len;
            }
            if (pos < size) {
                int numPps = extra[pos++];
                for (int i = 0; i < numPps && pos + 2 <= size; ++i) {
                    int len = (extra[pos] << 8) | extra[pos + 1];
                    pos += 2;
                    if (pos + len > size) break;
                    csd1.insert(csd1.end(), kStartCode, kStartCode + 4);
                    csd1.insert(csd1.end(), extra + pos, extra + pos + len);
                    pos += len;
                }
            }
            return;
        } else if (extra && size > 0) {
            csd0.assign(extra, extra + size);
            return;
        }
    } else if (par->codec_id == AV_CODEC_ID_HEVC) {
        if (extra && size >= 23 && extra[0] == 1) {
            // HEVCDecoderConfigurationRecord -> Annex-B VPS+SPS+PPS in csd-0.
            int numArrays = extra[22];
            int pos = 23;
            for (int a = 0; a < numArrays && pos + 3 <= size; ++a) {
                pos += 1;  // array_completeness + nal_unit_type
                int numNalus = (extra[pos] << 8) | extra[pos + 1];
                pos += 2;
                for (int n = 0; n < numNalus && pos + 2 <= size; ++n) {
                    int len = (extra[pos] << 8) | extra[pos + 1];
                    pos += 2;
                    if (pos + len > size) break;
                    csd0.insert(csd0.end(), kStartCode, kStartCode + 4);
                    csd0.insert(csd0.end(), extra + pos, extra + pos + len);
                    pos += len;
                }
            }
            return;
        } else if (extra && size > 0) {
            csd0.assign(extra, extra + size);
            return;
        }
    } else if (par->codec_id == AV_CODEC_ID_AAC || par->codec_id == AV_CODEC_ID_AAC_LATM) {
        if (extra && size > 0) {
            csd0.assign(extra, extra + size);
        } else {
            // Synthesize 2-byte AudioSpecificConfig (AAC-LC).
            int aot = 2;  // AAC-LC
            int sri = aacSampleRateIndex(par->sample_rate > 0 ? par->sample_rate : 44100);
            int ch = ffGetChannels(par) > 0 ? ffGetChannels(par) : 2;
            uint16_t asc = static_cast<uint16_t>(((aot & 0x1F) << 11) |
                                                 ((sri & 0x0F) << 7) |
                                                 ((ch  & 0x0F) << 3));
            csd0.push_back(static_cast<uint8_t>((asc >> 8) & 0xFF));
            csd0.push_back(static_cast<uint8_t>(asc & 0xFF));
        }
        return;
    } else if (par->codec_id == AV_CODEC_ID_VORBIS && extra && size > 2 && extra[0] == 2) {
        // Xiph lacing (3 packets: id, comment, setup) -> Android puts id in csd-0, setup in csd-1.
        int pos = 1;
        auto readLace = [&]() -> int {
            int val = 0;
            while (pos < size) {
                uint8_t b = extra[pos++];
                val += b;
                if (b < 255) break;
            }
            return val;
        };
        int len1 = readLace();
        int len2 = readLace();
        int len3 = size - pos - len1 - len2;
        if (len1 > 0 && len3 > 0 && pos + len1 + len2 + len3 <= size) {
            csd0.assign(extra + pos, extra + pos + len1);
            csd1.assign(extra + pos + len1 + len2, extra + pos + len1 + len2 + len3);
            return;
        }
    }

    if (extra && size > 0) {
        csd0.assign(extra, extra + size);
    }
}

int getStreamRotation(const AVStream* stream) {
    if (!stream) return 0;
    const uint8_t* dm = nullptr;
#if LIBAVFORMAT_VERSION_MAJOR >= 61
    if (stream->codecpar && stream->codecpar->coded_side_data) {
        const AVPacketSideData* sd = av_packet_side_data_get(
            stream->codecpar->coded_side_data,
            stream->codecpar->nb_coded_side_data,
            AV_PKT_DATA_DISPLAYMATRIX);
        if (sd) dm = sd->data;
    }
#else
    dm = av_stream_get_side_data(stream, AV_PKT_DATA_DISPLAYMATRIX, nullptr);
#endif
    if (dm) {
        double theta = -av_display_rotation_get(reinterpret_cast<const int32_t*>(dm));
        int deg = static_cast<int>(lround(theta)) % 360;
        if (deg < 0) deg += 360;
        if (deg == 90 || deg == 180 || deg == 270) return deg;
    }
    if (stream->metadata) {
        AVDictionaryEntry* e = av_dict_get(stream->metadata, "rotate", nullptr, 0);
        if (e && e->value) {
            int deg = atoi(e->value) % 360;
            if (deg < 0) deg += 360;
            return deg;
        }
    }
    return 0;
}

CustomAvioHandle::~CustomAvioHandle() {
    close();
}

void CustomAvioHandle::close() {
    if (avio) {
        av_freep(&avio->buffer);
        avio_context_free(&avio);
        avio = nullptr;
    }
    if (dupFd >= 0) {
        ::close(dupFd);
        dupFd = -1;
    }
    if (javaDataSource) {
        JniEnvGuard guard;
        if (guard.valid()) {
            guard.env()->DeleteGlobalRef(javaDataSource);
        }
        javaDataSource = nullptr;
    }
}

int openAvFormatFromPath(const std::string& path, AVFormatContext** outCtx) {
    if (!outCtx) return AVERROR(EINVAL);
    *outCtx = nullptr;
    std::string realPath = path;
    if (realPath.rfind("file://", 0) == 0) {
        realPath = realPath.substr(7);
    }
    AVFormatContext* ctx = nullptr;
    int rc = avformat_open_input(&ctx, realPath.c_str(), nullptr, nullptr);
    if (rc < 0) return rc;
    rc = avformat_find_stream_info(ctx, nullptr);
    if (rc < 0) {
        avformat_close_input(&ctx);
        return rc;
    }
    *outCtx = ctx;
    return 0;
}

int openAvFormatFromFd(int rawFd, int64_t offset, int64_t length,
                       AVFormatContext** outCtx, CustomAvioHandle** outAvio) {
    if (!outCtx || !outAvio || rawFd < 0) return AVERROR(EINVAL);
    *outCtx = nullptr;
    *outAvio = nullptr;

    int dupFd = dup(rawFd);
    if (dupFd < 0) return AVERROR(errno);

    struct stat st{};
    int64_t fileSize = -1;
    if (fstat(dupFd, &st) == 0) {
        fileSize = static_cast<int64_t>(st.st_size);
    }
    int64_t effOffset = offset < 0 ? 0 : offset;
    int64_t effLen = length;
    if (effLen <= 0 || effLen == INT64_MAX || effLen >= 0x7ffffffffffffffLL) {
        effLen = (fileSize >= effOffset) ? (fileSize - effOffset) : INT64_MAX;
    } else if (fileSize >= 0 && effOffset + effLen > fileSize) {
        effLen = std::max<int64_t>(0, fileSize - effOffset);
    }

    auto* handle = new CustomAvioHandle();
    handle->dupFd = dupFd;
    handle->offset = effOffset;
    handle->length = effLen;
    handle->pos = 0;

    constexpr int kBufSize = 32768;
    uint8_t* avioBuf = static_cast<uint8_t*>(av_malloc(kBufSize));
    if (!avioBuf) {
        delete handle;
        return AVERROR(ENOMEM);
    }
    handle->avio = avio_alloc_context(avioBuf, kBufSize, 0, handle, fdReadPacket, nullptr, fdSeek);
    if (!handle->avio) {
        av_free(avioBuf);
        delete handle;
        return AVERROR(ENOMEM);
    }

    AVFormatContext* ctx = avformat_alloc_context();
    if (!ctx) {
        delete handle;
        return AVERROR(ENOMEM);
    }
    ctx->pb = handle->avio;
    ctx->flags |= AVFMT_FLAG_CUSTOM_IO;

    int rc = avformat_open_input(&ctx, nullptr, nullptr, nullptr);
    if (rc < 0) {
        // avformat_open_input frees ctx on failure, but leaves our custom pb intact.
        delete handle;
        return rc;
    }
    rc = avformat_find_stream_info(ctx, nullptr);
    if (rc < 0) {
        avformat_close_input(&ctx);
        delete handle;
        return rc;
    }
    *outCtx = ctx;
    *outAvio = handle;
    return 0;
}

int openAvFormatFromMediaDataSource(JNIEnv* env, jobject dataSource,
                                    AVFormatContext** outCtx, CustomAvioHandle** outAvio) {
    if (!env || !dataSource || !outCtx || !outAvio) return AVERROR(EINVAL);
    *outCtx = nullptr;
    *outAvio = nullptr;

    jclass cls = env->GetObjectClass(dataSource);
    jmethodID midReadAt = env->GetMethodID(cls, "readAt", "(J[BII)I");
    jmethodID midGetSize = env->GetMethodID(cls, "getSize", "()J");
    env->DeleteLocalRef(cls);
    if (!midReadAt || !midGetSize) {
        if (env->ExceptionCheck()) env->ExceptionClear();
        return AVERROR(EINVAL);
    }
    jlong sz = env->CallLongMethod(dataSource, midGetSize);
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        return AVERROR(EIO);
    }

    auto* handle = new CustomAvioHandle();
    handle->javaDataSource = env->NewGlobalRef(dataSource);
    handle->midReadAt = midReadAt;
    handle->midGetSize = midGetSize;
    handle->dataSourceSize = sz;
    handle->pos = 0;

    constexpr int kBufSize = 32768;
    uint8_t* avioBuf = static_cast<uint8_t*>(av_malloc(kBufSize));
    if (!avioBuf) {
        delete handle;
        return AVERROR(ENOMEM);
    }
    handle->avio = avio_alloc_context(avioBuf, kBufSize, 0, handle, dsReadPacket, nullptr, dsSeek);
    if (!handle->avio) {
        av_free(avioBuf);
        delete handle;
        return AVERROR(ENOMEM);
    }

    AVFormatContext* ctx = avformat_alloc_context();
    if (!ctx) {
        delete handle;
        return AVERROR(ENOMEM);
    }
    ctx->pb = handle->avio;
    ctx->flags |= AVFMT_FLAG_CUSTOM_IO;

    int rc = avformat_open_input(&ctx, nullptr, nullptr, nullptr);
    if (rc < 0) {
        delete handle;
        return rc;
    }
    rc = avformat_find_stream_info(ctx, nullptr);
    if (rc < 0) {
        avformat_close_input(&ctx);
        delete handle;
        return rc;
    }
    *outCtx = ctx;
    *outAvio = handle;
    return 0;
}

jobject buildTrackFormatMap(JNIEnv* env, const AVFormatContext* fmtCtx, int streamIndex) {
    if (!fmtCtx || streamIndex < 0 || static_cast<unsigned>(streamIndex) >= fmtCtx->nb_streams) {
        return nullptr;
    }
    const AVStream* st = fmtCtx->streams[streamIndex];
    const AVCodecParameters* par = st->codecpar;
    jobject map = createHashMap(env);
    if (!map) return nullptr;

    const char* mime = avCodecIdToMime(par->codec_id);
    mapPutString(env, map, "mime", mime);
    mapPutInt(env, map, "track-id", streamIndex + 1);

    int64_t durationUs = -1;
    if (st->duration != AV_NOPTS_VALUE && st->duration > 0) {
        durationUs = av_rescale_q(st->duration, st->time_base, AVRational{1, 1000000});
    } else if (fmtCtx->duration != AV_NOPTS_VALUE && fmtCtx->duration > 0) {
        durationUs = av_rescale_q(fmtCtx->duration, AVRational{1, AV_TIME_BASE}, AVRational{1, 1000000});
    }
    if (durationUs >= 0) {
        mapPutLong(env, map, "durationUs", durationUs);
    }

    if (par->bit_rate > 0) {
        mapPutInt(env, map, "bitrate", static_cast<int32_t>(std::min<int64_t>(par->bit_rate, INT32_MAX)));
    }

    if (par->codec_type == AVMEDIA_TYPE_VIDEO) {
        int w = par->width > 0 ? par->width : 0;
        int h = par->height > 0 ? par->height : 0;
        mapPutInt(env, map, "width", w);
        mapPutInt(env, map, "height", h);
        AVRational fr = av_guess_frame_rate(const_cast<AVFormatContext*>(fmtCtx),
                                            const_cast<AVStream*>(st), nullptr);
        if (fr.num > 0 && fr.den > 0) {
            int fps = static_cast<int>(lround(av_q2d(fr)));
            if (fps > 0) mapPutInt(env, map, "frame-rate", fps);
        }
        int maxIn = std::max(w * h * 3 / 2, 262144);
        mapPutInt(env, map, "max-input-size", maxIn);
        int rot = getStreamRotation(st);
        if (rot != 0) {
            mapPutInt(env, map, "rotation-degrees", rot);
        }
    } else if (par->codec_type == AVMEDIA_TYPE_AUDIO) {
        if (par->sample_rate > 0) mapPutInt(env, map, "sample-rate", par->sample_rate);
        if (ffGetChannels(par) > 0) mapPutInt(env, map, "channel-count", ffGetChannels(par));
        mapPutInt(env, map, "max-input-size", 65536);
        if (par->codec_id == AV_CODEC_ID_AAC || par->codec_id == AV_CODEC_ID_AAC_LATM) {
            mapPutInt(env, map, "aac-profile", 2);  // AACObjectLC
        }
        if (fmtCtx->iformat && fmtCtx->iformat->name && strstr(fmtCtx->iformat->name, "aac")) {
            mapPutInt(env, map, "is-adts", 1);
        }
    }

    std::vector<uint8_t> csd0, csd1;
    extractCsdBuffers(par, csd0, csd1);
    if (!csd0.empty()) {
        mapPutByteBuffer(env, map, "csd-0", csd0.data(), csd0.size());
    }
    if (!csd1.empty()) {
        mapPutByteBuffer(env, map, "csd-1", csd1.data(), csd1.size());
    }

    if (st->metadata) {
        AVDictionaryEntry* lang = av_dict_get(st->metadata, "language", nullptr, 0);
        if (lang && lang->value) {
            mapPutString(env, map, "language", lang->value);
        }
    }

    return map;
}

ANativeWindow* acquireSurfaceNativeWindow(JNIEnv* env, jobject surfaceObj) {
    if (!env || !surfaceObj) return nullptr;
    ANativeWindow* anw = ANativeWindow_fromSurface(env, surfaceObj);
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        return nullptr;
    }
    return anw;
}

}  // namespace oh_media

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM* vm, void* /*reserved*/) {
    JNIEnv* env = nullptr;
    if (vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6) != JNI_OK || !env) {
        return JNI_ERR;
    }

    // Store VM before any module registration.
    oh_media::gVm = vm;
    av_log_set_level(AV_LOG_WARNING);

    if (!oh_media::initCachedClasses(env)) {
        MBLOGE(kTag, "JNI_OnLoad: initCachedClasses failed");
        return JNI_ERR;
    }

    bool ok1 = oh_media::registerMediaExtractor(env);
    bool ok2 = oh_media::registerMediaMetadataRetriever(env);
    bool ok3 = oh_media::registerImageReader(env);
    bool ok4 = oh_media::registerMediaCodec(env);
    bool ok5 = oh_media::registerMediaPlayer(env);
    bool ok6 = oh_media::registerAudioDevices(env);
    bool ok7 = oh_media::registerMediaDrm(env);
    bool ok8 = oh_media::fixDisplayEventReceiverFinalizer(env);
    bool ok9 = oh_media::registerSoundPool(env);

    MBLOGI(kTag, "JNI_OnLoad complete: ext=%d mmr=%d img=%d codec=%d player=%d audio=%d drm=%d derFin=%d sp=%d",
           ok1, ok2, ok3, ok4, ok5, ok6, ok7, ok8, ok9);

    if (env->ExceptionCheck()) {
        env->ExceptionClear();
    }
    return JNI_VERSION_1_6;
}
