#include "DisplaySnapshotHost.h"

int register_DisplayManagerAdapter(JNIEnv* env);

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM* vm, void*) {
    JNIEnv* env = nullptr;
    if (vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6) != JNI_OK) return JNI_ERR;
    return register_DisplayManagerAdapter(env) == JNI_OK ? JNI_VERSION_1_6 : JNI_ERR;
}

extern "C" JNIEXPORT jint JNICALL Java_adapter_window_WindowContextHost_readCount(JNIEnv*, jclass) {
    return OHOS::Rosen::reads;
}

extern "C" JNIEXPORT void JNICALL Java_adapter_window_WindowContextHost_invertDisplay(JNIEnv*, jclass) {
    OHOS::Rosen::invert = true;
}
