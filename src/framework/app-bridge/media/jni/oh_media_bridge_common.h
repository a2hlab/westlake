/*
 * oh_media_bridge_common.h
 *
 * Shared utilities for liboh_media_bridge.so — the OH-native JNI media bridge
 * for MediaExtractor, MediaMetadataRetriever, ImageReader, MediaCodecList /
 * MediaCodec (FFmpeg audio + OH hardware video), and MediaPlayer.
 */
#pragma once

#include <jni.h>
#include <stdint.h>
#include <stddef.h>
#include <string>
#include <vector>

#include <android/log.h>
#include <android/native_window.h>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/avutil.h>
#include <libavutil/channel_layout.h>
#include <libavutil/display.h>
#include <libavutil/imgutils.h>
#include <libavutil/mathematics.h>
#include <libavutil/opt.h>
#include <libavutil/pixdesc.h>
#include <libswresample/swresample.h>
#include <libswscale/swscale.h>
}

#define MBLOGI(tag, fmt, ...) __android_log_print(ANDROID_LOG_INFO,  tag, fmt, ##__VA_ARGS__)
#define MBLOGW(tag, fmt, ...) __android_log_print(ANDROID_LOG_WARN,  tag, fmt, ##__VA_ARGS__)
#define MBLOGE(tag, fmt, ...) __android_log_print(ANDROID_LOG_ERROR, tag, fmt, ##__VA_ARGS__)

namespace oh_media {

// Process-wide JavaVM captured in JNI_OnLoad.
JavaVM* getJavaVM();

// RAII JNIEnv attachment for native callback / worker threads.
class JniEnvGuard {
public:
    JniEnvGuard();
    ~JniEnvGuard();
    JNIEnv* env() const { return env_; }
    bool valid() const { return env_ != nullptr; }
private:
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

// Exception helpers.
void throwException(JNIEnv* env, const char* className, const char* msg);
void throwIOException(JNIEnv* env, const char* msg);
void throwIllegalArgument(JNIEnv* env, const char* msg);
void throwIllegalState(JNIEnv* env, const char* msg);
void throwRuntimeException(JNIEnv* env, const char* msg);

// Extract POSIX fd from java.io.FileDescriptor.
int getFdFromFileDescriptor(JNIEnv* env, jobject fdObj);

// Convert jstring to std::string safely (empty string if null).
std::string jstringToString(JNIEnv* env, jstring s);

// Create a DirectByteBuffer (java.nio.ByteBuffer.allocateDirect) and copy bytes into it.
// Owned by Java GC (not backed by a C++ pointer that might dangle).
jobject makeJavaDirectByteBuffer(JNIEnv* env, const uint8_t* data, size_t len);

// Read bytes from any Java ByteBuffer (direct or heap) starting at its position() up to limit().
bool readJavaByteBuffer(JNIEnv* env, jobject byteBuf, std::vector<uint8_t>& out);

// Write bytes into a Java ByteBuffer at given offset; updates position=offset, limit=offset+len.
// Returns bytes written, or -1 on error (with exception thrown if capacity insufficient).
jint writeJavaByteBuffer(JNIEnv* env, jobject byteBuf, jint offset, const uint8_t* data, size_t len);

// HashMap helpers for MediaFormat construction.
jobject createHashMap(JNIEnv* env);
void mapPutString(JNIEnv* env, jobject map, const char* key, const char* val);
void mapPutInt(JNIEnv* env, jobject map, const char* key, int32_t val);
void mapPutLong(JNIEnv* env, jobject map, const char* key, int64_t val);
void mapPutFloat(JNIEnv* env, jobject map, const char* key, float val);
void mapPutByteBuffer(JNIEnv* env, jobject map, const char* key, const uint8_t* data, size_t len);

// MIME <-> AVCodecID helpers.
const char* avCodecIdToMime(AVCodecID id);
AVCodecID mimeToAvCodecId(const std::string& mime);
const char* containerFormatToMime(const AVFormatContext* fmtCtx);

// Extract Android csd-0 (and optional csd-1 for H.264 PPS / Vorbis) from AVCodecParameters.
void extractCsdBuffers(const AVCodecParameters* par,
                       std::vector<uint8_t>& csd0,
                       std::vector<uint8_t>& csd1);

// Extract stream rotation degrees (0, 90, 180, 270) from side data / metadata.
int getStreamRotation(const AVStream* stream);

// Custom AVIO sources for FileDescriptor (+offset/+length) and Java MediaDataSource.
struct CustomAvioHandle {
    AVIOContext* avio = nullptr;
    int dupFd = -1;
    int64_t offset = 0;
    int64_t length = 0;
    int64_t pos = 0;
    jobject javaDataSource = nullptr;  // GlobalRef to android.media.MediaDataSource
    jmethodID midReadAt = nullptr;
    jmethodID midGetSize = nullptr;
    int64_t dataSourceSize = -1;

    ~CustomAvioHandle();
    void close();
};

// Open AVFormatContext from path/URI, FD+offset+length, or MediaDataSource.
// Returns 0 on success, negative FFmpeg error code on failure.
int openAvFormatFromPath(const std::string& path,
                         AVFormatContext** outCtx);
int openAvFormatFromFd(int rawFd, int64_t offset, int64_t length,
                       AVFormatContext** outCtx,
                       CustomAvioHandle** outAvio);
int openAvFormatFromMediaDataSource(JNIEnv* env, jobject dataSource,
                                    AVFormatContext** outCtx,
                                    CustomAvioHandle** outAvio);

// Populate a Java HashMap representing a track's MediaFormat.
jobject buildTrackFormatMap(JNIEnv* env, const AVFormatContext* fmtCtx, int streamIndex);

// Acquire an ANativeWindow* from a Java android.view.Surface via NDK
// ANativeWindow_fromSurface() so both OH adapter Surfaces and real AOSP
// android::Surface objects receive the proper ANativeWindow* base offset
// (+16 on android::Surface) and a balanced +1 reference. Caller MUST pair
// any non-null return with ANativeWindow_release().
ANativeWindow* acquireSurfaceNativeWindow(JNIEnv* env, jobject surfaceObj);

// Module JNI registration entry points (invoked from JNI_OnLoad).
bool registerMediaExtractor(JNIEnv* env);
bool registerMediaMetadataRetriever(JNIEnv* env);
bool registerImageReader(JNIEnv* env);
bool registerMediaCodec(JNIEnv* env);
bool registerMediaPlayer(JNIEnv* env);
bool registerAudioDevices(JNIEnv* env);
bool registerMediaDrm(JNIEnv* env);
bool fixDisplayEventReceiverFinalizer(JNIEnv* env);

}  // namespace oh_media
