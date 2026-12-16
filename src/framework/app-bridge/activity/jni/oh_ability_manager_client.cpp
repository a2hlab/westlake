/*
 * oh_ability_manager_client.cpp
 *
 * OpenHarmony AbilityManager IPC client implementation.
 *
 * Connects to OH AbilityManagerService via SystemAbilityManager and sends
 * IPC requests (StartAbility, ConnectAbility, etc.) using OH IPC framework.
 *
 * Reference paths:
 *   OH: ability_rt/interfaces/inner_api/ability_manager/include/ability_manager_interface.h
 *   OH: ability_rt/services/abilitymgr/include/ability_manager_proxy.h
 */
#include "oh_ability_manager_client.h"
#include "oh_app_mgr_client.h"  // G2.14i: ApplicationForegrounded reverse IPC
#include "oh_callback_handler.h"
#include <android/log.h>
#include <cstdlib>
#include <dlfcn.h>
#include <new>

#include "ipc_skeleton.h"
#include "iservice_registry.h"
#include "system_ability_manager_proxy.h"
#include "ability_manager_interface.h"
#include "ability_manager_proxy.h"
#include "want.h"

#define LOG_TAG "OH_AbilityMgrClient"
// B.37 (2026-04-29 EOD+2): direct HiLogPrint bypass for child diagnostics.
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// OH system ability ID for AbilityManagerService
static constexpr int32_t ABILITY_MGR_SERVICE_ID = 180;

namespace oh_adapter {

OHAbilityManagerClient& OHAbilityManagerClient::getInstance() {
    static OHAbilityManagerClient instance;
    return instance;
}

bool OHAbilityManagerClient::connect() {
    LOGI("Connecting to OH AbilityManagerService...");

    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGE("Failed to get SystemAbilityManager");
        return false;
    }
    LOGI("[G4probe] samgr proxy ok (%{public}p)", samgr.GetRefPtr());

    auto remoteObject = samgr->GetSystemAbility(ABILITY_MGR_SERVICE_ID);
    if (remoteObject == nullptr) {
        LOGE("Failed to get AbilityManagerService remote object (SA ID=%{public}d)", ABILITY_MGR_SERVICE_ID);
        return false;
    }
    LOGI("[G4probe] GetSystemAbility(180) returned %{public}p", remoteObject.GetRefPtr());

    // G4 vtable probe (2026-08-06): the crash is a `bx r2` tail-dispatch of the
    // virtual OnFirstStrongRef inside RefBase::IncStrongRef, with r2 = vptr[12]
    // of the RefBase virtual-base subobject reading 0 — while the ability .so's
    // exported vtable and its relocations are statically sound.  Build a bare
    // proxy (plain new, never wrapped in sptr, so IncStrongRef is not called)
    // and dump which vtable the RefBase subobject actually carries and what its
    // slot 12 holds.  The object is intentionally leaked: deleting it would
    // walk the same broken vtable.
    {
        auto* vtprobe = new (std::nothrow) OHOS::AAFwk::AbilityManagerProxy(remoteObject);
        if (vtprobe != nullptr) {
            const unsigned long* words = reinterpret_cast<const unsigned long*>(vtprobe);
            unsigned long vbaseVptr = words[4];  // RefBase subobject at this+16, vptr is its word 0
            LOGI("[G4vt] bare proxy=%{public}p refbase.vptr=0x%{public}lx", vtprobe, vbaseVptr);
            Dl_info di;
            if (vbaseVptr != 0 && dladdr(reinterpret_cast<void*>(vbaseVptr), &di) &&
                di.dli_fname != nullptr) {
                LOGI("[G4vt] vptr inside %{public}s +0x%{public}lx", di.dli_fname,
                     vbaseVptr - reinterpret_cast<unsigned long>(di.dli_fbase));
            }
            if (vbaseVptr != 0) {
                unsigned long slot12 = reinterpret_cast<const unsigned long*>(vbaseVptr)[3];
                LOGI("[G4vt] vptr[12] (OnFirstStrongRef dispatch target) = 0x%{public}lx", slot12);
                Dl_info d2;
                if (slot12 != 0 && dladdr(reinterpret_cast<void*>(slot12), &d2) &&
                    d2.dli_fname != nullptr) {
                    LOGI("[G4vt] slot12 -> %{public}s +0x%{public}lx", d2.dli_fname,
                         slot12 - reinterpret_cast<unsigned long>(d2.dli_fbase));
                }
            }
        }
    }

    proxy_ = OHOS::iface_cast<OHOS::AAFwk::IAbilityManager>(remoteObject);
    if (proxy_ == nullptr) {
        LOGE("Failed to cast remote object to IAbilityManager");
        return false;
    }
    LOGI("[G4probe] iface_cast<IAbilityManager> ok (%{public}p)", proxy_.GetRefPtr());

    connected_ = true;
    LOGI("Connected to OH AbilityManagerService successfully");
    return true;
}

void OHAbilityManagerClient::disconnect() {
    LOGI("Disconnecting from OH AbilityManagerService");
    proxy_ = nullptr;
    connected_ = false;
}

int OHAbilityManagerClient::startAbility(const WantParams& want) {
    // Legacy entry: no caller token.  Kept for callers that genuinely lack
    // one (e.g., system-initiated cold-start paths).  For App-initiated
    // startActivity() — which is the helloworld user button case — use
    // startAbilityWithCaller() so OH AMS [ABMS1361]caller-invalid check
    // passes.  See 2026-05-19 doc/build_patch_log.html "Start SecondActivity"
    // entry for the full diagnosis.
    return startAbilityWithCaller(want, /*callerOhTokenAddr=*/0);
}

int OHAbilityManagerClient::startAbilityWithCaller(const WantParams& want,
                                                    jlong callerOhTokenAddr) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("StartAbility: bundle=%{public}s, ability=%{public}s, action=%{public}s, callerOhTokenAddr=0x%{public}llx",
         want.bundleName.c_str(), want.abilityName.c_str(), want.action.c_str(),
         static_cast<unsigned long long>(callerOhTokenAddr));

    // Construct OH Want object
    OHOS::AAFwk::Want ohWant;
    OHOS::AppExecFwk::ElementName element("", want.bundleName, want.abilityName);
    ohWant.SetElement(element);

    if (!want.action.empty()) {
        ohWant.SetAction(want.action);
    }
    if (!want.uri.empty()) {
        ohWant.SetUri(want.uri);
    }
    if (!want.type.empty()) {
        ohWant.SetType(want.type);
    }
    for (const auto& e : want.entities) {
        ohWant.AddEntity(e);
    }
    if (!want.parametersJson.empty()) {
        // Pass extras as a string parameter for Java-side parsing
        ohWant.SetParam("android_extras_json", want.parametersJson);
    }
    // OH-facing parameters (e.g. Settings app detail pushParams) are top-level
    // Want parameters, read by the OH target from want.parameters.
    // Internal adapter key "__android_oh_request_code" carries startActivityForResult's
    // requestCode so OH AMS binds a caller record for SendResult delivery (RC-52).
    int32_t requestCode = OHOS::AAFwk::DEFAULT_INVAL_VALUE;
    for (size_t i = 0; i + 1 < want.ohParams.size(); i += 2) {
        if (want.ohParams[i] == "__android_oh_request_code") {
            requestCode = static_cast<int32_t>(std::strtol(want.ohParams[i + 1].c_str(), nullptr, 10));
            LOGI("StartAbility: requestCode=%{public}d", requestCode);
            continue;
        }
        ohWant.SetParam(want.ohParams[i], want.ohParams[i + 1]);
        LOGI("StartAbility: oh param %{public}s=%{public}s",
             want.ohParams[i].c_str(), want.ohParams[i + 1].c_str());
    }

    // 2026-05-25 1D: mark this as an Android adapter app + carry the Android
    // Intent launch flags so OH MissionListManager::StartAbility performs
    // server-side task grouping (caller's-task primary / bundle-affinity
    // fallback), mirroring AOSP ATMS ActivityStarter.  OH-native callers never
    // set these markers, so their mission behavior is unchanged.
    ohWant.SetParam("__android_adapter_app", true);
    ohWant.SetParam("__android_launch_flags", want.androidLaunchFlags);

    // Call AbilityManager.StartAbility via IPC.  Two overloads:
    //   - StartAbility(want, userId, requestCode, ...) — system caller path,
    //     rejected by OH AMS for normal-apl App callers with [ABMS1361]
    //     caller invalid.
    //   - StartAbility(want, callerToken, userId, requestCode, ...) —
    //     App-caller path, validates callerToken against existing ability
    //     nodes server-side.
    // We pick based on callerOhTokenAddr non-zero (App caller path).
    int result;
    if (callerOhTokenAddr != 0) {
        OHOS::IRemoteObject* raw =
            reinterpret_cast<OHOS::IRemoteObject*>(callerOhTokenAddr);
        OHOS::sptr<OHOS::IRemoteObject> callerToken(raw);
        if (requestCode >= 0) {
            result = proxy_->StartAbility(ohWant, callerToken,
                    OHOS::AAFwk::DEFAULT_INVAL_VALUE, requestCode);
        } else {
            result = proxy_->StartAbility(ohWant, callerToken);
        }
    } else {
        result = proxy_->StartAbility(ohWant);
    }

    LOGI("StartAbility returned %{public}d (0=success)", result);
    return result;
}

int OHAbilityManagerClient::connectAbility(const WantParams& want, int connectionId) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("ConnectAbility: bundle=%{public}s, ability=%{public}s, connId=%{public}d",
         want.bundleName.c_str(), want.abilityName.c_str(), connectionId);

    // Construct OH Want
    OHOS::AAFwk::Want ohWant;
    OHOS::AppExecFwk::ElementName element("", want.bundleName, want.abilityName);
    ohWant.SetElement(element);

    // Get per-connection AbilityConnection stub from OHCallbackHandler
    auto connection = OHCallbackHandler::getInstance().getAbilityConnection(connectionId);
    if (connection == nullptr) {
        LOGE("Failed to create AbilityConnection for connId=%{public}d", connectionId);
        return -1;
    }

    // V7 ConnectAbility(want, connect, callerToken, userId). We have no
    // meaningful caller token from the Android side; pass nullptr.
    int result = proxy_->ConnectAbility(ohWant, connection, nullptr, -1);
    // Normalise here, at the boundary: OH AAFwk error codes are positive
    // (ability_manager_errors.h:41,48; ERR_OK == 0) but the Java side follows the
    // AOSP bindService contract, where negative means SecurityException and any
    // non-zero means "connection accepted, a callback will follow".  Returning
    // the raw code would make every OH failure look like success and leave the
    // app waiting for an onServiceConnected that can never arrive.
    LOGI("ConnectAbility returned %{public}d (%{public}s)", result, result == 0 ? "ERR_OK" : "error");
    return (result == 0) ? 1 : 0;
}

int OHAbilityManagerClient::disconnectAbility(int connectionId) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("DisconnectAbility: connectionId=%{public}d", connectionId);

    auto connection = OHCallbackHandler::getInstance().getAbilityConnection(connectionId);
    if (connection == nullptr) {
        LOGE("AbilityConnection not found for connId=%{public}d", connectionId);
        return -1;
    }

    int result = proxy_->DisconnectAbility(connection);
    // Clean up the connection adapter
    OHCallbackHandler::getInstance().removeAbilityConnection(connectionId);
    LOGI("DisconnectAbility returned %{public}d (%{public}s)", result, result == 0 ? "ERR_OK" : "error");
    return (result == 0) ? 1 : 0;
}

int OHAbilityManagerClient::stopServiceAbility(const WantParams& want) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("StopServiceAbility: bundle=%{public}s, ability=%{public}s",
         want.bundleName.c_str(), want.abilityName.c_str());

    OHOS::AAFwk::Want ohWant;
    OHOS::AppExecFwk::ElementName element("", want.bundleName, want.abilityName);
    ohWant.SetElement(element);

    int result = proxy_->StopServiceAbility(ohWant);

    LOGI("StopServiceAbility returned %{public}d (0=success)", result);
    return result;
}

int OHAbilityManagerClient::startAbilityInMission(const WantParams& want, int32_t missionId) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("StartAbilityInMission: bundle=%{public}s, ability=%{public}s, missionId=%{public}d",
         want.bundleName.c_str(), want.abilityName.c_str(), missionId);

    OHOS::AAFwk::Want ohWant;
    OHOS::AppExecFwk::ElementName element("", want.bundleName, want.abilityName);
    ohWant.SetElement(element);

    if (!want.action.empty()) {
        ohWant.SetAction(want.action);
    }
    if (!want.uri.empty()) {
        ohWant.SetUri(want.uri);
    }
    if (!want.type.empty()) {
        ohWant.SetType(want.type);
    }
    for (const auto& e : want.entities) {
        ohWant.AddEntity(e);
    }
    if (!want.parametersJson.empty()) {
        ohWant.SetParam("android_extras_json", want.parametersJson);
    }

    // ABI-safe routing: use standard IAbilityManager::StartAbility IPC with a
    // marker parameter. AMS-side patch (mission_list_manager) reads the marker
    // and routes to MissionListManager::StartAbilityInMission internally.
    // Never modifies IAbilityManager vtable.
    ohWant.SetParam("__android_in_mission_id", missionId);
    int result = proxy_->StartAbility(ohWant);

    LOGI("StartAbilityInMission returned %{public}d (0=success)", result);
    return result;
}

int OHAbilityManagerClient::cleanMission(int32_t missionId) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("CleanMission: missionId=%{public}d", missionId);
    int result = proxy_->CleanMission(missionId);
    LOGI("CleanMission returned %{public}d", result);
    return result;
}

int32_t OHAbilityManagerClient::getMissionIdByToken(jlong ohTokenAddr) {
    if (!connected_ || proxy_ == nullptr || ohTokenAddr == 0) {
        return -1;
    }
    OHOS::IRemoteObject* raw = reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr);
    OHOS::sptr<OHOS::IRemoteObject> token(raw);
    int32_t id = proxy_->GetMissionIdByToken(token);
    LOGI("GetMissionIdByToken(token=0x%{public}llx) -> %{public}d",
         static_cast<unsigned long long>(ohTokenAddr), id);
    return id > 0 ? id : -1;
}

int OHAbilityManagerClient::moveMissionToFront(int32_t missionId) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("MoveMissionToFront: missionId=%{public}d", missionId);
    int result = proxy_->MoveMissionToFront(missionId);
    LOGI("MoveMissionToFront returned %{public}d", result);
    return result;
}

int OHAbilityManagerClient::setMultiAbilityMode(int32_t missionId, bool enabled) {
    // This is set on the Mission object via the StartAbility return path.
    // The adapter stores the mapping locally; the actual flag is set
    // via a custom parameter in the StartAbility Want.
    LOGI("setMultiAbilityMode: missionId=%{public}d, enabled=%{public}d", missionId, enabled);
    // The flag is set on the OH side during Mission creation when
    // the Want contains the android adapter marker.
    return 0;
}

bool OHAbilityManagerClient::isTopAbility(int32_t missionId, const std::string& abilityName) {
    if (!connected_ || proxy_ == nullptr) {
        return false;
    }

    // Query the Mission's top Ability via GetMissionInfo
    OHOS::AAFwk::MissionInfo missionInfo;
    int result = proxy_->GetMissionInfo("", missionId, missionInfo);
    if (result != 0) {
        return false;
    }

    auto element = missionInfo.want.GetElement();
    return element.GetAbilityName() == abilityName;
}

int OHAbilityManagerClient::clearAbilitiesAbove(int32_t missionId, const std::string& abilityName) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("ClearAbilitiesAbove: missionId=%{public}d, abilityName=%{public}s", missionId, abilityName.c_str());

    // This operation is handled within OH MissionListManager via a custom IPC call.
    // The adapter sets a Want parameter that triggers stack clearing in the patched
    // TerminateAbilityLocked / StartAbilityInMission path.
    //
    // Approach: start the target ability with a CLEAR_TOP marker in the Want.
    // The patched MissionListManager.StartAbilityInMission checks this marker
    // and calls Mission::PopAbilitiesAbove before pushing.
    OHOS::AAFwk::Want ohWant;
    // Use existing mission's bundle from MissionInfo
    OHOS::AAFwk::MissionInfo missionInfo;
    int result = proxy_->GetMissionInfo("", missionId, missionInfo);
    if (result != 0) {
        LOGE("ClearAbilitiesAbove: failed to get MissionInfo for %{public}d", missionId);
        return -1;
    }

    auto element = missionInfo.want.GetElement();
    OHOS::AppExecFwk::ElementName newElement("", element.GetBundleName(), abilityName);
    ohWant.SetElement(newElement);
    ohWant.SetParam("android_clear_top", true);
    // ABI-safe routing: marker param read by patched MissionListManager.
    ohWant.SetParam("__android_in_mission_id", missionId);

    result = proxy_->StartAbility(ohWant);
    LOGI("ClearAbilitiesAbove returned %{public}d", result);
    return result;
}

int32_t OHAbilityManagerClient::getMissionIdForBundle(const std::string& bundleName) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("Not connected to AbilityManagerService");
        return -1;
    }

    LOGI("GetMissionIdForBundle: bundle=%{public}s", bundleName.c_str());

    // Query recent missions and find one matching the bundle name
    std::vector<OHOS::AAFwk::MissionInfo> missionInfos;
    int result = proxy_->GetMissionInfos("", 100, missionInfos);
    if (result != 0) {
        LOGE("GetMissionIdForBundle: GetMissionInfos failed with %{public}d", result);
        return -1;
    }

    // Search for a mission whose Want element matches the bundle name
    for (const auto& info : missionInfos) {
        auto element = info.want.GetElement();
        if (element.GetBundleName() == bundleName) {
            LOGI("GetMissionIdForBundle: found missionId=%{public}d for bundle=%{public}s",
                 info.id, bundleName.c_str());
            return info.id;
        }
    }

    LOGW("GetMissionIdForBundle: no mission found for bundle=%{public}s", bundleName.c_str());
    return -1;
}

// 2026-04-30 (B.48 §1.2.4.3 P2): TerminateAbility for App finish() reverse callback.
// AppSchedulerBridge OhTokenRegistry stores OH IRemoteObject addr at launch;
// when ActivityClientControllerAdapter.finishActivity gets Android IBinder, it
// looks up the OH token addr and calls this entry to drive OH AbilityMS::TerminateAbility.
int32_t OHAbilityManagerClient::terminateAbilityByTokenAddr(jlong ohTokenAddr, int32_t resultCode) {
    return terminateAbilityWithResultByTokenAddr(ohTokenAddr, resultCode, "", "", "", "", false);
}

int32_t OHAbilityManagerClient::terminateAbilityWithResultByTokenAddr(
        jlong ohTokenAddr, int32_t resultCode,
        const std::string& action, const std::string& uri, const std::string& type,
        const std::string& extrasJson, bool hasData) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("terminateAbility: Not connected to AbilityManagerService");
        return -1;
    }
    if (ohTokenAddr == 0) {
        LOGE("terminateAbility: null token addr");
        return -2;
    }
    OHOS::IRemoteObject* raw = reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr);
    OHOS::sptr<OHOS::IRemoteObject> token(raw);
    OHOS::AAFwk::Want resultWant;
    resultWant.SetParam("__android_adapter_app", true);
    resultWant.SetParam("__android_result_code", resultCode);
    resultWant.SetParam("__android_result_has_data", hasData);
    if (!action.empty()) {
        resultWant.SetAction(action);
        resultWant.SetParam("__android_action", action);
    }
    if (!uri.empty()) {
        resultWant.SetUri(uri);
    }
    if (!type.empty()) {
        resultWant.SetType(type);
    }
    if (!extrasJson.empty()) {
        resultWant.SetParam("android_extras_json", extrasJson);
    }
    // OH AMS / SceneBoard treats resultCode == -1 as "no result" and discards
    // resultWant, colliding with Android Activity.RESULT_OK (-1). Preserve the
    // exact Android resultCode in __android_result_code and send wire code 0.
    int ohWireResultCode = (resultCode == -1) ? 0 : resultCode;
    int result = proxy_->TerminateAbility(token, ohWireResultCode, &resultWant);
    LOGI("TerminateAbility(token=0x%{public}llx, code=%{public}d, hasData=%{public}d) returned %{public}d",
         static_cast<unsigned long long>(ohTokenAddr), resultCode, hasData ? 1 : 0, result);
    return result;
}

// 2026-06-01 (back-key blocker fix, option B): MinimizeAbility for the
// IActivityClientController.onBackPressed reverse callback.  AOSP routes a
// root-activity back press through ATMS, which (for a task root that is not
// finishing) moves the task to the background.  On legacy OH WindowManager the
// equivalent is AbilityMS::MinimizeAbility(token, fromUser=true): the ability's
// window is hidden and the home/launcher comes forward, WITHOUT killing the
// process (distinct from TerminateAbility, which destroys the ability).
int32_t OHAbilityManagerClient::minimizeAbilityByTokenAddr(jlong ohTokenAddr) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("MinimizeAbility: Not connected to AbilityManagerService");
        return -1;
    }
    if (ohTokenAddr == 0) {
        LOGE("MinimizeAbility: null token addr");
        return -2;
    }
    OHOS::IRemoteObject* raw = reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr);
    OHOS::sptr<OHOS::IRemoteObject> token(raw);
    int result = proxy_->MinimizeAbility(token, /*fromUser=*/true);
    LOGI("MinimizeAbility(token=0x%{public}llx, fromUser=true) returned %{public}d",
         static_cast<unsigned long long>(ohTokenAddr), result);
    return result;
}

// 2026-06-01 (back-key fix, native-semantic redesign): the Android back press is
// routed to OH TerminateAbility -- the OH-native back method (Ability::OnBackPressed
// -> TerminateAbility), distinct from recents/multitask which uses MinimizeAbility.
// A marker Want ("ohAdapter.androidBack") tags this as an Android back so OH can
// apply the Android-specific root-Activity semantic (single-stack root back ->
// moveTaskToBack / minimize keep-alive instead of destroy). For a non-root Activity
// (multi-Ability stack) OH pops the top. The whole root/non-root decision lives in
// OH MissionListManager::TerminateAbility; the adapter just makes one call.
int32_t OHAbilityManagerClient::backPressedByTokenAddr(jlong ohTokenAddr) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("backPressed: Not connected to AbilityManagerService");
        return -1;
    }
    if (ohTokenAddr == 0) {
        LOGE("backPressed: null token addr");
        return -2;
    }
    OHOS::IRemoteObject* raw = reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr);
    OHOS::sptr<OHOS::IRemoteObject> token(raw);
    OHOS::AAFwk::Want backWant;
    backWant.SetParam("ohAdapter.androidBack", true);
    int result = proxy_->TerminateAbility(token, -1 /*resultCode*/, &backWant);
    LOGI("backPressed -> TerminateAbility(token=0x%{public}llx, marker=androidBack) returned %{public}d",
         static_cast<unsigned long long>(ohTokenAddr), result);
    return result;
}

// 2026-04-30 (G2.1 LIFECYCLE_HALF_TIMEOUT fix):
// After Android lifecycle transitions complete (onCreate/onResume/onPause/...)
// AOSP framework calls IActivityClientController.activityResumed(token,...).
// We need to forward this to OH IAbilityManager::AbilityTransitionDone(token,
// state, saveData) so OH AMS knows the app finished the transition; otherwise
// OH AMS triggers LIFECYCLE_HALF_TIMEOUT (~1s) and kills the app.
// Spec: doc/ability_manager_ipc_adapter_design.html (planned §3.x reverse).
int32_t OHAbilityManagerClient::abilityTransitionDoneByTokenAddr(jlong ohTokenAddr, int32_t ohState) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("AbilityTransitionDone: Not connected to AbilityManagerService");
        return -1;
    }
    if (ohTokenAddr == 0) {
        LOGE("AbilityTransitionDone: null token addr");
        return -2;
    }
    OHOS::IRemoteObject* raw = reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr);
    OHOS::sptr<OHOS::IRemoteObject> token(raw);
    OHOS::AAFwk::PacMap saveData;  // empty — Android lifecycle doesn't carry OH PacMap
    int result = proxy_->AbilityTransitionDone(token, ohState, saveData);
    LOGI("AbilityTransitionDone(token=0x%{public}llx, ohState=%{public}d) returned %{public}d",
         static_cast<unsigned long long>(ohTokenAddr), ohState, result);
    return result;
}

int32_t OHAbilityManagerClient::dumpAbilityInfoDoneByTokenAddr(
        jlong ohTokenAddr, std::vector<std::string>& infos) {
    if (!connected_ || proxy_ == nullptr) {
        LOGE("DumpAbilityInfoDone: Not connected to AbilityManagerService");
        return -1;
    }
    if (ohTokenAddr == 0) {
        LOGE("DumpAbilityInfoDone: null token addr");
        return -2;
    }
    OHOS::IRemoteObject* raw = reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr);
    OHOS::sptr<OHOS::IRemoteObject> token(raw);
    int result = proxy_->DumpAbilityInfoDone(infos, token);
    LOGI("DumpAbilityInfoDone(token=0x%{public}llx, lines=%{public}zu) returned %{public}d",
         static_cast<unsigned long long>(ohTokenAddr), infos.size(), result);
    return result;
}

}  // namespace oh_adapter

extern "C" {

// JNI entry for ActivityClientControllerAdapter.finishActivity reverse callback.
// adapter.activity.ActivityClientControllerAdapter -> nativeTerminateAbilityByTokenAddr
JNIEXPORT jint JNICALL
Java_adapter_activity_ActivityClientControllerAdapter_nativeTerminateAbilityByTokenAddr(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong ohTokenAddr, jint resultCode) {
    return oh_adapter::OHAbilityManagerClient::getInstance()
        .terminateAbilityByTokenAddr(ohTokenAddr, resultCode);
}

JNIEXPORT jint JNICALL
Java_adapter_activity_ActivityClientControllerAdapter_nativeTerminateAbilityWithResult(
        JNIEnv* env, jclass /*clazz*/, jlong ohTokenAddr, jint resultCode,
        jstring jAction, jstring jUri, jstring jType, jstring jExtrasJson, jboolean jHasData) {
    auto toStr = [env](jstring s) -> std::string {
        if (!s) return {};
        const char* p = env->GetStringUTFChars(s, nullptr);
        std::string out = p ? p : "";
        if (p) env->ReleaseStringUTFChars(s, p);
        return out;
    };
    return oh_adapter::OHAbilityManagerClient::getInstance()
        .terminateAbilityWithResultByTokenAddr(
            ohTokenAddr, resultCode,
            toStr(jAction), toStr(jUri), toStr(jType), toStr(jExtrasJson),
            jHasData == JNI_TRUE);
}

// 2026-06-01 (back-key blocker fix, option B): JNI entry for
// ActivityClientControllerAdapter.onBackPressed reverse callback (task-root
// minimize / back-to-home path).
JNIEXPORT jint JNICALL
Java_adapter_activity_ActivityClientControllerAdapter_nativeMinimizeAbilityByTokenAddr(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong ohTokenAddr) {
    return oh_adapter::OHAbilityManagerClient::getInstance()
        .minimizeAbilityByTokenAddr(ohTokenAddr);
}

// 2026-06-01 (back-key fix): JNI entry for ActivityClientControllerAdapter.onBackPressed.
// Routes the Android back press to OH TerminateAbility (with androidBack marker);
// OH decides root (minimize keep-alive) vs non-root (pop) by mission stack size.
JNIEXPORT jint JNICALL
Java_adapter_activity_ActivityClientControllerAdapter_nativeBackPressedByTokenAddr(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong ohTokenAddr) {
    return oh_adapter::OHAbilityManagerClient::getInstance()
        .backPressedByTokenAddr(ohTokenAddr);
}

// 2026-04-30 (G2.1): JNI for ActivityClientControllerAdapter.activityResumed
// reverse callback.  Forwards to OH AbilityMS::AbilityTransitionDone.
//
// G2.14j (2026-05-01): translate AbilityState (internal AMS enum, what the Java
// caller passes) → AbilityLifeCycleState (IPC wire enum the AMS server expects).
// AMS calls StateUtils::ConvertStateMap(AbilityLifeCycleState) → AbilityState
// internally before dispatch. Sending FOREGROUND(9) directly is interpreted as
// AbilityLifeCycleState::ABILITY_STATE_BACKGROUND_FAILED(=9) → DispatchBackground
// → expects BACKGROUNDING → fails with rc=22. Correct value is
// ABILITY_STATE_FOREGROUND_NEW(=5).
//
// AbilityState (input from Java)         | AbilityLifeCycleState (IPC wire)
//   INITIAL=0                            | ABILITY_STATE_INITIAL=0      (same)
//   INACTIVE=1                           | ABILITY_STATE_INACTIVE=1     (same)
//   FOREGROUND=9                         | ABILITY_STATE_FOREGROUND_NEW=5
//   BACKGROUND=10                        | ABILITY_STATE_BACKGROUND_NEW=6
JNIEXPORT jint JNICALL
Java_adapter_activity_ActivityClientControllerAdapter_nativeAbilityTransitionDone(
        JNIEnv* /*env*/, jclass /*clazz*/, jlong ohTokenAddr, jint ohState) {
    int wireState = ohState;
    switch (ohState) {
        case 9:  wireState = 5; break;   // FOREGROUND -> ABILITY_STATE_FOREGROUND_NEW
        case 10: wireState = 6; break;   // BACKGROUND -> ABILITY_STATE_BACKGROUND_NEW
        case 1:  wireState = 1; break;   // INACTIVE   -> ABILITY_STATE_INACTIVE (identity)
        // INITIAL -> ABILITY_STATE_INITIAL (identity).  Explicit rather than left
        // to the default branch: since 2026-07-21 this value carries the terminate
        // completion ack (activityDestroyed), so it must not depend on pass-through.
        case 0:  wireState = 0; break;   // INITIAL    -> ABILITY_STATE_INITIAL (identity)
        default:
            // pass through unknown values; OH ConvertStateMap returns DEFAULT_INVAL_VALUE
            // for unrecognized values, AMS will reject explicitly.
            break;
    }
    LOGI("[G2.14j] nativeAbilityTransitionDone: ohState=%{public}d -> wireState=%{public}d", ohState, wireState);
    return oh_adapter::OHAbilityManagerClient::getInstance()
        .abilityTransitionDoneByTokenAddr(ohTokenAddr, wireState);
}

// Alias for AppSchedulerBridge usage (PathClassLoader scope, RegisterNatives).
JNIEXPORT jint JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeTerminateAbility(
        JNIEnv* env, jclass clazz, jlong ohTokenAddr, jint resultCode) {
    return Java_adapter_activity_ActivityClientControllerAdapter_nativeTerminateAbilityByTokenAddr(
        env, clazz, ohTokenAddr, resultCode);
}

// G2.14i (2026-05-01): JNI for AppSchedulerBridge.notifyForegroundDeferred main-looper
// callback. Routes ApplicationForegrounded reverse IPC to OH AppMS. Called from
// Java main-looper Runnable that was posted by AppSchedulerAdapter::ScheduleForegroundApplication.
// By the time this fires, AppMS::AbilityForeground has already finished
// foregroundingAbilityTokens_.insert(token), so PopForegroundingAbilityTokens →
// OnAbilityRequestDone → AMS::ForegroundLifecycle works.
JNIEXPORT void JNICALL
Java_adapter_activity_AppSchedulerBridge_nativeNotifyApplicationForegrounded(
        JNIEnv* /*env*/, jclass /*clazz*/, jint recordId) {
    // Update the cached recordId so subsequent calls also use the latest.
    if (recordId >= 0) {
        oh_adapter::OHAppMgrClient::getInstance().setRecordId(recordId);
    }
    oh_adapter::OHAppMgrClient::getInstance().notifyAppState(
        static_cast<int>(oh_adapter::AppState::STATE_FOREGROUND));
}

// 2026-04-30 (B.48): stub for AOSP ActivityThread.nInitZygoteChildHeapProfiling.
// handleBindApplication line ~6856 calls this when isAppDebuggable || Build.IS_DEBUGGABLE.
// AOSP impl reads SystemProperties to enable malloc heap profiling — OH has no
// equivalent infrastructure. Stub return is safe (no caller relies on side effect).
// Registered via RegisterNatives from appspawnx_runtime.cpp (BCP class).
JNIEXPORT void JNICALL
Java_android_app_ActivityThread_nInitZygoteChildHeapProfiling(
        JNIEnv* /*env*/, jclass /*clazz*/) {
    // no-op
}

}  // extern "C"
