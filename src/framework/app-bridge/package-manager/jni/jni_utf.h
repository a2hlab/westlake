/*
 * jni_utf.h -- Java string arguments of the BMS JNI entry points, null-safe (oh_bundle_mgr_client.cpp).
 *
 * A null jstring (Java passed null) must not reach GetStringUTFChars (a JNI error: CheckJNI aborts, release builds
 * crash), and a GetStringUTFChars that fails (it returns nullptr with OutOfMemoryError pending) must not reach
 * std::string(const char*) -- std::string(nullptr) is the SIGSEGV of round-3 N6 (viutv, getPackageInfo(null) into
 * nativeGetBundleInfo; the Java guards of #83 stop that caller, this stops every other one).  Either way the entry
 * point answers what its client method answers for an unknown bundle ("" / "[]" / -1) without asking BMS, or, with
 * an exception pending, returns at once and lets Java throw it.  Header-only: tool/tests/host_jni_utf_test.py drives
 * it against a fake JNIEnv.
 */
#ifndef OH_ADAPTER_JNI_UTF_H
#define OH_ADAPTER_JNI_UTF_H

#include <jni.h>

#include <string>

// Logs through the including file's LOGW: include this after its LOG_TAG / oh_adapter_log.h.
#ifndef LOGW
#error "include jni_utf.h after oh_adapter_log.h (it logs with the including file's LOGW)"
#endif

namespace oh_adapter {

/** A Java string's modified-UTF-8 chars for one JNI call; c_str() is null for a null jstring or a failed fetch. */
class JniUtf {
public:
    JniUtf(JNIEnv* env, jstring s)
        : env_(env), s_(s), chars_(s != nullptr ? env->GetStringUTFChars(s, nullptr) : nullptr) {}
    ~JniUtf() {
        if (chars_ != nullptr) env_->ReleaseStringUTFChars(s_, chars_);
    }
    JniUtf(const JniUtf&) = delete;
    JniUtf& operator=(const JniUtf&) = delete;
    const char* c_str() const { return chars_; }

private:
    JNIEnv* env_;
    jstring s_;
    const char* chars_;
};

/** An unusable argument: nullptr while an exception is pending (Java throws it), else the "unknown" answer. */
inline jstring JniUnknownString(JNIEnv* env, const char* what, const char* unknown) {
    if (env->ExceptionCheck()) return nullptr;
    LOGW("%{public}s: null argument -> unknown answer", what);
    return env->NewStringUTF(unknown);
}

/** String answer of one string argument: f(chars) -> std::string, or `unknown` for a null / unreadable argument. */
template <typename F>
jstring JniStringCall(JNIEnv* env, jstring arg, const char* what, const char* unknown, F f) {
    JniUtf a(env, arg);
    if (a.c_str() == nullptr) return JniUnknownString(env, what, unknown);
    const std::string result = f(a.c_str());
    return env->NewStringUTF(result.c_str());
}

/** int answer of one or two string arguments: f(chars...) -> jint, or `unknown` when any argument is unusable. */
template <typename F>
jint JniIntCall(JNIEnv* env, jstring arg, const char* what, jint unknown, F f) {
    JniUtf a(env, arg);
    if (a.c_str() == nullptr) {
        if (!env->ExceptionCheck()) LOGW("%{public}s: null argument -> unknown answer", what);
        return unknown;
    }
    return f(a.c_str());
}

template <typename F>
jint JniIntCall2(JNIEnv* env, jstring arg1, jstring arg2, const char* what, jint unknown, F f) {
    JniUtf a(env, arg1);
    if (a.c_str() == nullptr) {
        if (!env->ExceptionCheck()) LOGW("%{public}s: null first argument -> unknown", what);
        return unknown;
    }
    JniUtf b(env, arg2);
    if (b.c_str() == nullptr) {
        if (!env->ExceptionCheck()) LOGW("%{public}s: null second argument -> unknown", what);
        return unknown;
    }
    return f(a.c_str(), b.c_str());
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_JNI_UTF_H
