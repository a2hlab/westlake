/*
 * choreo_probe.c -- NDK AChoreographer probe (C2, native-crash CLUSTERS.md).
 *
 * On its own pthread with an ALooper (the shape of Flutter's 1.ui thread) it calls:
 *   1. AChoreographer_getInstance -- before the C2 fix this aborts the process: libgui's DisplayEventReceiver
 *      finds no SurfaceFlinger and initCheck() LOG_ALWAYS_FATALs "dead surfaceflinger";
 *   2. postFrameCallback64 again from each callback until `frames` callbacks arrived (10 s cap): count,
 *      callbacks per second, min / mean / max interval of frameTimeNanos;
 *   3. postVsyncCallback x 10 with the frame-data getters: timelines length, preferred index, vsyncId (must
 *      increase), deadline (must be after the frame time);
 *   4. postFrameCallbackDelayed64 with 100 ms: the latency from posting to the callback.
 * One RESULT line goes to the log (tag OhChoreoProbe) and back to Java.
 *
 * No NDK sysroot exists on the build hosts, so the few NDK / liblog / libc entry points used are declared here
 * (signatures from the AOSP 17 headers) and the library is linked -nostdlib against the board's own libandroid,
 * liblog, libc and libdl from out/ (tool/apk/build_choreographer_probe.sh).  Only jni.h comes from AOSP.
 */
#include <jni.h>
#include <stddef.h>
#include <stdint.h>

/* <android/choreographer.h> */
typedef struct AChoreographer AChoreographer;
typedef struct AChoreographerFrameCallbackData AChoreographerFrameCallbackData;
typedef void (*AChoreographer_frameCallback64)(int64_t frameTimeNanos, void* data);
typedef void (*AChoreographer_vsyncCallback)(const AChoreographerFrameCallbackData* data, void* user);
AChoreographer* AChoreographer_getInstance(void);
void AChoreographer_postFrameCallback64(AChoreographer*, AChoreographer_frameCallback64, void*);
void AChoreographer_postFrameCallbackDelayed64(AChoreographer*, AChoreographer_frameCallback64, void*, uint32_t);
void AChoreographer_postVsyncCallback(AChoreographer*, AChoreographer_vsyncCallback, void*);
size_t AChoreographerFrameCallbackData_getFrameTimelinesLength(const AChoreographerFrameCallbackData*);
size_t AChoreographerFrameCallbackData_getPreferredFrameTimelineIndex(const AChoreographerFrameCallbackData*);
int64_t AChoreographerFrameCallbackData_getFrameTimeNanos(const AChoreographerFrameCallbackData*);
int64_t AChoreographerFrameCallbackData_getFrameTimelineVsyncId(const AChoreographerFrameCallbackData*, size_t);
int64_t AChoreographerFrameCallbackData_getFrameTimelineDeadlineNanos(const AChoreographerFrameCallbackData*, size_t);
/* <android/looper.h> */
typedef struct ALooper ALooper;
ALooper* ALooper_prepare(int opts);
int ALooper_pollOnce(int timeoutMillis, int* outFd, int* outEvents, void** outData);
/* liblog / bionic libc */
int __android_log_print(int prio, const char* tag, const char* fmt, ...);
int snprintf(char* buf, size_t n, const char* fmt, ...);
struct timespec { long tv_sec; long tv_nsec; };
int clock_gettime(int clk, struct timespec* ts);
typedef long pthread_t;
int pthread_create(pthread_t* t, const void* attr, void* (*fn)(void*), void* arg);
int pthread_join(pthread_t t, void** ret);

#define TAG "OhChoreoProbe"
#define LOG_INFO 4
#define CLOCK_MONOTONIC 1

static int64_t nowNs(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000000LL + t.tv_nsec;
}

static struct {
    AChoreographer* c;
    int target, count, done;
    int64_t last, minD, maxD, sumD;
    int vsyncCount, vsyncTarget, tlLen, pref, idMonotonic, deadlineAfter;
    int64_t lastVsyncId;
    int delayedDone;
    int64_t delayedPostedAt, delayedLatency;
    char result[512];
} g;

static void onFrame(int64_t ts, void* data) {
    (void)data;
    if (g.count > 0) {
        int64_t d = ts - g.last;
        if (g.count == 1 || d < g.minD) g.minD = d;
        if (d > g.maxD) g.maxD = d;
        g.sumD += d;
    }
    g.last = ts;
    if (++g.count < g.target) {
        AChoreographer_postFrameCallback64(g.c, onFrame, NULL);
    } else {
        g.done = 1;
    }
}

static void onVsync(const AChoreographerFrameCallbackData* d, void* user) {
    (void)user;
    size_t len = AChoreographerFrameCallbackData_getFrameTimelinesLength(d);
    size_t pref = AChoreographerFrameCallbackData_getPreferredFrameTimelineIndex(d);
    int64_t ft = AChoreographerFrameCallbackData_getFrameTimeNanos(d);
    int64_t id = AChoreographerFrameCallbackData_getFrameTimelineVsyncId(d, pref);
    int64_t dl = AChoreographerFrameCallbackData_getFrameTimelineDeadlineNanos(d, pref);
    g.tlLen = (int)len;
    g.pref = (int)pref;
    if (g.vsyncCount > 0 && id <= g.lastVsyncId) g.idMonotonic = 0;
    if (dl <= ft) g.deadlineAfter = 0;
    g.lastVsyncId = id;
    if (++g.vsyncCount < g.vsyncTarget) AChoreographer_postVsyncCallback(g.c, onVsync, NULL);
}

static void onDelayed(int64_t ts, void* data) {
    (void)ts;
    (void)data;
    g.delayedLatency = nowNs() - g.delayedPostedAt;
    g.delayedDone = 1;
}

static void pollUntil(volatile int* flag, int64_t capNs) {
    int64_t start = nowNs();
    while (!*flag && nowNs() - start < capNs) ALooper_pollOnce(100, NULL, NULL, NULL);
}

static void* probeThread(void* arg) {
    (void)arg;
    ALooper_prepare(0);
    __android_log_print(LOG_INFO, TAG, "calling AChoreographer_getInstance on a native looper thread");
    g.c = AChoreographer_getInstance();
    if (g.c == NULL) {
        snprintf(g.result, sizeof(g.result), "RESULT getInstance=null");
        return NULL;
    }
    int64_t t0 = nowNs();
    AChoreographer_postFrameCallback64(g.c, onFrame, NULL);
    pollUntil(&g.done, 10000000000LL);
    int64_t secsX1000 = (nowNs() - t0) / 1000000;

    g.vsyncTarget = 10;
    g.idMonotonic = 1;
    g.deadlineAfter = 1;
    AChoreographer_postVsyncCallback(g.c, onVsync, NULL);
    int vdone = 0;
    int64_t vs = nowNs();
    while (g.vsyncCount < g.vsyncTarget && nowNs() - vs < 5000000000LL) ALooper_pollOnce(100, NULL, NULL, NULL);
    vdone = g.vsyncCount;

    g.delayedPostedAt = nowNs();
    AChoreographer_postFrameCallbackDelayed64(g.c, onDelayed, NULL, 100);
    pollUntil(&g.delayedDone, 3000000000LL);

    int intervals = g.count > 1 ? g.count - 1 : 1;
    long cps100 = secsX1000 > 0 ? (long)((int64_t)g.count * 100000 / secsX1000) : 0;
    snprintf(g.result, sizeof(g.result),
             "RESULT getInstance=ok frames=%d/%d secs=%ld.%03ld cps=%ld.%02ld interval_us min=%ld mean=%ld max=%ld "
             "vsync_cbs=%d/10 tl_len=%d pref=%d vsyncId_increasing=%d deadline_after_frame=%d "
             "delayed100_ms=%ld",
             g.count, g.target, (long)(secsX1000 / 1000), (long)(secsX1000 % 1000), cps100 / 100, cps100 % 100,
             (long)(g.minD / 1000), (long)(g.sumD / intervals / 1000), (long)(g.maxD / 1000), vdone, g.tlLen,
             g.pref, g.idMonotonic, g.deadlineAfter, g.delayedDone ? (long)(g.delayedLatency / 1000000) : -1L);
    return NULL;
}

JNIEXPORT jstring JNICALL Java_com_example_choreoprobe_MainActivity_nativeRun(JNIEnv* env, jclass cls, jint frames) {
    (void)cls;
    g.target = frames > 1 ? frames : 2;
    pthread_t t;
    if (pthread_create(&t, NULL, probeThread, NULL) != 0) {
        snprintf(g.result, sizeof(g.result), "RESULT pthread_create failed");
    } else {
        pthread_join(t, NULL);
    }
    __android_log_print(LOG_INFO, TAG, "%s", g.result);
    return (*env)->NewStringUTF(env, g.result);
}
