/*
 * oh_app_mgr_client.cpp
 *
 * OpenHarmony AppMgr IPC client implementation.
 *
 * Connects to OH AppMgrService via SystemAbilityManager. On attachApplication,
 * creates an AppSchedulerAdapter (OH IAppScheduler stub) and registers it with
 * OH AppMgr. The AppSchedulerAdapter receives all lifecycle callbacks from OH
 * system services and bridges them to Android IApplicationThread via JNI.
 *
 * Reference:
 *   OH: ability_rt/interfaces/inner_api/app_manager/include/appmgr/app_mgr_interface.h
 *   OH: ability_rt/interfaces/inner_api/app_manager/include/appmgr/app_mgr_proxy.h
 */
#include "oh_app_mgr_client.h"
#include "app_scheduler_adapter.h"
#include <android/log.h>
#include "running_process_info.h"

#include "ipc_skeleton.h"
#include "iservice_registry.h"
#include "system_ability_manager_proxy.h"

#define LOG_TAG "OH_AppMgrClient"
// B.37 (2026-04-29 EOD+2): direct HiLogPrint bypass for child diagnostics.
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#include "jni_utf.h"

// OH system ability ID for AppMgrService
static constexpr int32_t APP_MGR_SERVICE_ID = 501;

namespace oh_adapter {

OHAppMgrClient& OHAppMgrClient::getInstance() {
    static OHAppMgrClient instance;
    return instance;
}

bool OHAppMgrClient::connect() {
    LOGI("Connecting to OH AppMgrService...");

    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGE("Failed to get SystemAbilityManager");
        return false;
    }

    auto remoteObject = samgr->GetSystemAbility(APP_MGR_SERVICE_ID);
    if (remoteObject == nullptr) {
        LOGE("Failed to get AppMgrService remote object (SA ID=%{public}d)", APP_MGR_SERVICE_ID);
        return false;
    }

    proxy_ = OHOS::iface_cast<OHOS::AppExecFwk::IAppMgr>(remoteObject);
    if (proxy_ == nullptr) {
        LOGE("Failed to cast remote object to IAppMgr");
        return false;
    }

    connected_ = true;
    LOGI("Connected to OH AppMgrService successfully");
    return true;
}

void OHAppMgrClient::disconnect() {
    LOGI("Disconnecting from OH AppMgrService");
    appScheduler_ = nullptr;
    proxy_ = nullptr;
    connected_ = false;
}

bool OHAppMgrClient::attachApplication(JavaVM* jvm, jobject appThread,
                                        int pid, int uid, const std::string& bundleName) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AppMgrService");
        return false;
    }

    pid_ = pid;
    uid_ = uid;
    bundleName_ = bundleName;

    LOGI("AttachApplication: pid=%{public}d, uid=%{public}d, bundle=%{public}s", pid, uid, bundleName.c_str());

    // Create AppSchedulerAdapter (implements OH IAppScheduler / AppSchedulerHost)
    // This stub receives all callbacks from OH AppMgr and bridges them to Android
    appScheduler_ = new AppSchedulerAdapter(jvm, appThread);

    // Register the scheduler with OH AppMgr
    // After this call, OH AppMgr will invoke callbacks on appScheduler_:
    //   - ScheduleLaunchApplication(appLaunchData, config)
    //   - ScheduleLaunchAbility(abilityInfo, token, want, recordId)
    //   - ScheduleForegroundApplication()
    //   - ScheduleBackgroundApplication()
    //   - etc.
    proxy_->AttachApplication(appScheduler_);

    LOGI("AttachApplication completed: AppSchedulerAdapter registered with OH AppMgr");
    return true;
}

bool OHAppMgrClient::attachApplication(int pid, int uid, const std::string& bundleName) {
    // Legacy path without JNI context. The AppSchedulerAdapter should have been
    // created separately if this path is used.
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AppMgrService");
        return false;
    }

    pid_ = pid;
    uid_ = uid;
    bundleName_ = bundleName;

    LOGI("AttachApplication (legacy): pid=%{public}d, uid=%{public}d, bundle=%{public}s", pid, uid, bundleName.c_str());

    if (appScheduler_ != nullptr) {
        proxy_->AttachApplication(appScheduler_);
        LOGI("AttachApplication completed with existing AppSchedulerAdapter");
    } else {
        LOGE("No AppSchedulerAdapter available. Use the JNI-aware overload.");
        return false;
    }

    return true;
}

void OHAppMgrClient::notifyAppState(int state) {
    if (!connected_ || proxy_ == nullptr) return;

    LOGI("NotifyAppState: state=%{public}d", state);

    switch (static_cast<AppState>(state)) {
        case AppState::STATE_FOREGROUND:
            proxy_->ApplicationForegrounded(recordId_);
            break;
        case AppState::STATE_BACKGROUND:
            proxy_->ApplicationBackgrounded(recordId_);
            break;
        case AppState::STATE_TERMINATED:
            proxy_->ApplicationTerminated(recordId_);
            break;
        default:
            LOGI("Unknown app state %{public}d, ignored", state);
            break;
    }
}

void OHAppMgrClient::addAbilityStageDone() {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("addAbilityStageDone: not connected to AppMgrService");
        return;
    }
    proxy_->AddAbilityStageDone(recordId_);
    LOGI("AddAbilityStageDone(recordId=%{public}d) sent", recordId_);
}

void OHAppMgrClient::abilityCleaned(const OHOS::sptr<OHOS::IRemoteObject>& token) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("abilityCleaned: not connected to AppMgrService");
        return;
    }
    proxy_->AbilityCleaned(token);
    LOGI("AbilityCleaned sent");
}

void OHAppMgrClient::scheduleAcceptWantDone(const OHOS::AAFwk::Want& want,
                                            const std::string& flag) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("scheduleAcceptWantDone: not connected to AppMgrService");
        return;
    }
    proxy_->ScheduleAcceptWantDone(recordId_, want, flag);
    LOGI("ScheduleAcceptWantDone(recordId=%{public}d, flag=%{public}s) sent",
         recordId_, flag.c_str());
}

int32_t OHAppMgrClient::reportDumpMemResult(const OHOS::sptr<OHOS::AppExecFwk::IMemDumpCallback>& callback,
                                            const std::string& dumpResult) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("reportDumpMemResult: not connected to AppMgrService");
        return -1;
    }
    int rc = proxy_->ReportDumpMemResult(callback, dumpResult);
    LOGI("reportDumpMemResult: callback=%{public}p resultLen=%{public}zu rc=%{public}d",
         callback.GetRefPtr(), dumpResult.size(), rc);
    return rc;
}

}  // namespace oh_adapter

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_D2PeerIdentity_nativeMatchesProcess(JNIEnv* env, jclass,
        jint pid, jint uid, jint token, jstring bundle, jstring process)
{
    if (pid <= 0 || uid < 0 || token == 0) return JNI_FALSE;
    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (!samgr) return JNI_FALSE;
    auto appMgr = OHOS::iface_cast<OHOS::AppExecFwk::IAppMgr>(
            samgr->GetSystemAbility(APP_MGR_SERVICE_ID));
    if (!appMgr) return JNI_FALSE;
    OHOS::AppExecFwk::RunningProcessInfo info{};
    if (appMgr->GetRunningProcessInfoByPid(pid, info) != 0
            || info.pid_ <= 0 || info.uid_ < 0 || info.accessTokenId_ == 0
            || info.isExiting || info.bundleNames.empty() || info.processName_.empty()) {
        return JNI_FALSE;
    }
    int match = oh_adapter::JniIntCall(env, bundle, "D2 process bundle", 0,
            [&](const char* name) {
                return info.bundleNames.size() == 1 && info.bundleNames.front() == name ? 1 : -1;
            });
    if (match > 0 && process) {
        match = oh_adapter::JniIntCall(env, process, "D2 process name", 0,
                [&](const char* name) { return info.processName_ == name ? 1 : -1; });
    }
    // Complete authoritative identity mismatches are terminal. Missing proof
    // (including an exiting process) cannot establish a mismatch.
    if (match < 0 || (match > 0 && (info.pid_ != pid || info.uid_ != uid
            || info.accessTokenId_ != static_cast<uint32_t>(token)))) {
        jclass denied = env->FindClass("java/lang/SecurityException");
        if (denied != nullptr) env->ThrowNew(denied, "D2 peer process identity does not match");
        return JNI_FALSE;
    }
    return match > 0 ? JNI_TRUE : JNI_FALSE;
}
