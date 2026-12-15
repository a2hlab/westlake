#include <jni.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

static void fail(JNIEnv *env, int error) {
    jclass type = (*env)->FindClass(env, "android/system/ErrnoException");
    jmethodID init = (*env)->GetMethodID(env, type, "<init>", "(ILjava/lang/Throwable;)V");
    jthrowable value = (*env)->NewObject(env, type, init, error, NULL);
    (*env)->Throw(env, value);
}

static jlongArray stat_result(JNIEnv *env, const struct stat *value) {
#ifdef __APPLE__
    struct timespec modified = value->st_mtimespec, changed = value->st_ctimespec;
#else
    struct timespec modified = value->st_mtim, changed = value->st_ctim;
#endif
    jlong data[] = {value->st_dev, value->st_ino, value->st_size, value->st_mode,
                    modified.tv_sec, modified.tv_nsec, changed.tv_sec, changed.tv_nsec,
                    value->st_nlink};
    jsize length = sizeof(data) / sizeof(data[0]);
    jlongArray result = (*env)->NewLongArray(env, length);
    (*env)->SetLongArrayRegion(env, result, 0, length, data);
    return result;
}

JNIEXPORT jlongArray JNICALL Java_android_system_Os_nStat(
        JNIEnv *env, jclass type, jstring path, jboolean follow) {
    (void) type;
    const char *name = (*env)->GetStringUTFChars(env, path, NULL);
    struct stat value;
    int rc = follow ? stat(name, &value) : lstat(name, &value);
    int error = errno;
    (*env)->ReleaseStringUTFChars(env, path, name);
    if (rc) {
        fail(env, error);
        return NULL;
    }
    return stat_result(env, &value);
}

JNIEXPORT jlongArray JNICALL Java_android_system_Os_nFstat(JNIEnv *env, jclass type, jint fd) {
    (void) type;
    struct stat value;
    if (fstat(fd, &value)) {
        fail(env, errno);
        return NULL;
    }
    return stat_result(env, &value);
}

JNIEXPORT jint JNICALL Java_android_system_Os_nOpen(
        JNIEnv *env, jclass type, jstring path, jint flags, jint mode) {
    (void) type;
    const char *name = (*env)->GetStringUTFChars(env, path, NULL);
    // Translate the Linux constants exposed by the Java ABI to the host flags.
    int native_flags = (flags & 1) ? O_WRONLY : O_RDONLY;
    if (flags & 64) native_flags |= O_CREAT;
    if (flags & 128) native_flags |= O_EXCL;
    if (flags & 0400000) native_flags |= O_NOFOLLOW;
    if (flags & 04000) native_flags |= O_NONBLOCK;
    int fd = open(name, native_flags, mode);
    int error = errno;
    (*env)->ReleaseStringUTFChars(env, path, name);
    if (fd < 0) fail(env, error);
    return fd;
}

JNIEXPORT void JNICALL Java_android_system_Os_nRename(
        JNIEnv *env, jclass type, jstring from, jstring to) {
    (void) type;
    const char *source = (*env)->GetStringUTFChars(env, from, NULL);
    const char *target = (*env)->GetStringUTFChars(env, to, NULL);
    int rc = rename(source, target), error = errno;
    (*env)->ReleaseStringUTFChars(env, from, source);
    (*env)->ReleaseStringUTFChars(env, to, target);
    if (rc) fail(env, error);
}

JNIEXPORT void JNICALL Java_android_system_Os_nUnlink(JNIEnv *env, jclass type, jstring path) {
    (void) type;
    const char *name = (*env)->GetStringUTFChars(env, path, NULL);
    int rc = unlink(name), error = errno;
    (*env)->ReleaseStringUTFChars(env, path, name);
    if (rc) fail(env, error);
}

JNIEXPORT void JNICALL Java_android_system_Os_nFsync(JNIEnv *env, jclass type, jint fd) {
    (void) type;
    if (fsync(fd)) fail(env, errno);
}

JNIEXPORT void JNICALL Java_android_system_Os_nFchmod(JNIEnv *env, jclass type, jint fd, jint mode) {
    (void) type;
    if (fchmod(fd, mode)) fail(env, errno);
}

JNIEXPORT void JNICALL Java_android_system_Os_nClose(JNIEnv *env, jclass type, jint fd) {
    (void) type;
    if (close(fd)) fail(env, errno);
}
