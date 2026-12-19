/*
 * oh_form_mgr_client.cpp
 *
 * JNI backend for AppWidgetServiceAdapter.nativeGetAppWidgetIds (batch 2 of the
 * appwidget -> OH Form bridge).  Real-bridges Android's
 *   getAppWidgetIds(ComponentName)  [provider's bound widget instance ids]
 * to OH FormMgr
 *   GetRunningFormInfosByBundleName(bundleName, isUnusedIncluded, out)
 *     [a bundle's currently running form instances]
 * via SystemAbilityManager -> FORM_MGR_SERVICE_ID (403) -> iface_cast<IFormMgr>,
 * mirroring package-manager/jni/oh_bundle_mgr_client.cpp:162-174.
 *
 * Links against liboh_kit_form (IFormMgr proxy closure — framework/oh-kit/form).
 *
 * Phase 0: getAppWidgetIds only.  The RunningFormInfo.formId (int64) -> int
 * AppWidgetId narrowing here is the Phase-0 minimal mapping; Phase 1 replaces it
 * with a persistent int<->int64 bidirectional table (appwidget_adapter_design_v2
 * ch5) so bind/update/getAppWidgetInfo can round-trip the real formId.
 */
#include <jni.h>

#include <string>
#include <vector>

// OH IPC / samgr
#include "iservice_registry.h"
#include "system_ability_definition.h"   // FORM_MGR_SERVICE_ID

// OH Form client (oh-kit form). iface_cast<IFormMgr> resolves via the
// BrokerDelegator<FormMgrProxy> that is static-inline in form_mgr_proxy.h and
// compiled into liboh_kit_form.so (self-registers at .so load) — so the JNI
// only needs the IFormMgr interface header here, and links -loh_kit_form.
#include "iremote_object.h"              // OHOS::iface_cast
#include "form_mgr_interface.h"          // OHOS::AppExecFwk::IFormMgr
#include "running_form_info.h"           // OHOS::AppExecFwk::RunningFormInfo

#include "hilog/log.h"

// OH ninja-harvested defines inject project-wide LOG_DOMAIN / LOG_TAG that
// collide with our per-file constexpr names — undef before local definitions
// (same treatment as oh_bundle_mgr_client.cpp).
#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OHFormMgrClient"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

namespace {



// Resolve the FormMgr (FMS SA 403) proxy.  Not cached: FMS may not be up during
// early app init; re-resolving each call keeps the bridge robust to service
// restarts (getAppWidgetIds is not hot enough for caching to matter in Phase 0).
OHOS::sptr<OHOS::AppExecFwk::IFormMgr> GetFormMgr() {
    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGE("GetSystemAbilityManager() returned null");
        return nullptr;
    }
    auto remote = samgr->GetSystemAbility(OHOS::FORM_MGR_SERVICE_ID);
    if (remote == nullptr) {
        LOGW("GetSystemAbility(FORM_MGR_SERVICE_ID=403) null (FMS not up?)");
        return nullptr;
    }
    return OHOS::iface_cast<OHOS::AppExecFwk::IFormMgr>(remote);
}

}  // namespace

// ---------------------------------------------------------------------------
// int[] AppWidgetServiceAdapter.nativeGetAppWidgetIds(String bundleName)
// ---------------------------------------------------------------------------
extern "C" JNIEXPORT jintArray JNICALL
Java_adapter_appwidget_AppWidgetServiceAdapter_nativeGetAppWidgetIds(
        JNIEnv* env, jclass /*clazz*/, jstring jBundleName) {
    if (jBundleName == nullptr) {
        return env->NewIntArray(0);
    }
    const char* c = env->GetStringUTFChars(jBundleName, nullptr);
    std::string bundleName(c != nullptr ? c : "");
    if (c != nullptr) {
        env->ReleaseStringUTFChars(jBundleName, c);
    }

    auto formMgr = GetFormMgr();
    if (formMgr == nullptr) {
        // FMS unavailable — empty is the truthful "cannot enumerate now" result
        // (a provider tolerates an empty id set); not a placeholder stub.
        return env->NewIntArray(0);
    }

    std::vector<OHOS::AppExecFwk::RunningFormInfo> infos;
    // isUnusedIncluded=false: only currently running (bound) form instances,
    // which is the getAppWidgetIds semantics (a provider's live widget ids).
    OHOS::ErrCode ec = formMgr->GetRunningFormInfosByBundleName(bundleName, false, infos);
    if (ec != OHOS::ERR_OK) {
        LOGW("GetRunningFormInfosByBundleName(%{public}s) ec=%{public}d -> empty",
             bundleName.c_str(), static_cast<int>(ec));
        return env->NewIntArray(0);
    }

    const jsize n = static_cast<jsize>(infos.size());
    jintArray result = env->NewIntArray(n);
    if (result == nullptr) {
        return env->NewIntArray(0);
    }
    if (n > 0) {
        std::vector<jint> ids;
        ids.reserve(infos.size());
        for (const auto& info : infos) {
            // Phase 0 narrowing: formId(int64) -> int AppWidgetId.
            ids.push_back(static_cast<jint>(info.formId));
        }
        env->SetIntArrayRegion(result, 0, n, ids.data());
    }
    LOGI("getAppWidgetIds(%{public}s) -> %{public}d running form instance(s)",
         bundleName.c_str(), static_cast<int>(n));
    return result;
}

// ---------------------------------------------------------------------------
// RegisterNatives hook — invoked from adapter_bridge.cpp's kRegJNI[] table.
// Returns JNI_OK (0) on success, non-zero on failure, matching the RegJNIRec
// proc contract (registerNatives() compares against JNI_OK).
// ---------------------------------------------------------------------------
int register_FormMgrClient(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/appwidget/AppWidgetServiceAdapter");
    if (cls == nullptr) {
        LOGE("FindClass(adapter/appwidget/AppWidgetServiceAdapter) failed");
        if (env->ExceptionCheck()) {
            env->ExceptionClear();
        }
        return -1;
    }
    static const JNINativeMethod methods[] = {
        {"nativeGetAppWidgetIds", "(Ljava/lang/String;)[I",
         reinterpret_cast<void*>(
             Java_adapter_appwidget_AppWidgetServiceAdapter_nativeGetAppWidgetIds)},
    };
    if (env->RegisterNatives(cls, methods, 1) != JNI_OK) {
        LOGE("RegisterNatives(AppWidgetServiceAdapter) failed");
        return -1;
    }
    LOGI("RegisterNatives(AppWidgetServiceAdapter.nativeGetAppWidgetIds) OK");
    return JNI_OK;
}

}  // namespace oh_adapter
