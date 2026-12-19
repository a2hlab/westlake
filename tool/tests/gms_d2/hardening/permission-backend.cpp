#include <jni.h>

#include <atomic>

static std::atomic<int> permission{0};

extern "C" JNIEXPORT void JNICALL Java_adapter_activity_D2Hardening_permission(
        JNIEnv*, jclass, jint value)
{
    permission.store(value);
}

extern "C" JNIEXPORT jboolean JNICALL Java_adapter_activity_D2PeerIdentity_nativeMatchesProcess(
        JNIEnv*, jclass, jint, jint, jint, jstring, jstring)
{
    return JNI_TRUE;
}

extern "C" JNIEXPORT jint JNICALL Java_adapter_activity_D2PeerIdentity_nativePermissionState(
        JNIEnv*, jclass, jint, jstring)
{
    return permission.load();
}

extern "C" JNIEXPORT jobject JNICALL Java_adapter_activity_D2Hardening_fixturePermission(
        JNIEnv* env, jclass)
{
    jclass type = env->FindClass("adapter/activity/D2OperationPermission$Decision");
    int state = permission.load();
    const char* name = state == 0 ? "GRANTED" : state == -1 ? "DENIED" : "UNKNOWN";
    jfieldID value = env->GetStaticFieldID(type, name, "Ladapter/activity/D2OperationPermission$Decision;");
    return env->GetStaticObjectField(type, value);
}
