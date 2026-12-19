/*
 * oh_app_mgr_client.h
 *
 * OpenHarmony AppMgr IPC client.
 * Wraps remote calls to OH AppMgrService (application process management).
 */
#ifndef OH_APP_MGR_CLIENT_H
#define OH_APP_MGR_CLIENT_H

#include <jni.h>
#include <string>
#include "iremote_object.h"
#include "app_mgr_interface.h"
#include "mem_dump_callback_interface.h"   // IMemDumpCallback (ScheduleMem result channel, 7.0.0.39)

namespace oh_adapter {

class AppSchedulerAdapter;

// App state constants (maps to OH ApplicationState)
enum class AppState : int {
    STATE_FOREGROUND = 2,
    STATE_BACKGROUND = 4,
    STATE_TERMINATED = 5,
};

class OHAppMgrClient {
public:
    static OHAppMgrClient& getInstance();

    /**
     * Connect to OH AppMgrService.
     */
    bool connect();

    /**
     * Disconnect from service.
     */
    void disconnect();

    /**
     * Register current App process with OH AppMgr.
     * Creates an AppSchedulerAdapter (OH IAppScheduler stub) and passes it
     * to AppMgr via AttachApplication. The stub receives lifecycle callbacks
     * from OH system and bridges them to Android IApplicationThread via JNI.
     *
     * @param jvm           JavaVM pointer for JNI in callback threads.
     * @param appThread     Java IApplicationThread instance (local ref).
     * @param pid           Process ID.
     * @param uid           User ID.
     * @param bundleName    OH bundle name / Android package name.
     */
    bool attachApplication(JavaVM* jvm, jobject appThread,
                           int pid, int uid, const std::string& bundleName);

    /**
     * Legacy overload (no JNI context). Used when JVM/appThread are set separately.
     */
    bool attachApplication(int pid, int uid, const std::string& bundleName);

    /**
     * Notify App state change.
     * Corresponds to OH IAppMgr.ApplicationForegrounded/Backgrounded/Terminated().
     */
    void notifyAppState(int state);

    /**
     * Report the result of an IAppScheduler::ScheduleMem dump back to AppMgr
     * (IAppMgr::ReportDumpMemResult), the channel OH's own app process uses
     * (DumpRuntimeHelper::DumpMem -> AppMgrClient::ReportDumpMemResult).
     * Returns the IPC result; negative when not connected.
     */
    int32_t reportDumpMemResult(const OHOS::sptr<OHOS::AppExecFwk::IMemDumpCallback>& callback,
                                const std::string& dumpResult);

    /**
     * G2.14i: cache the recordId received via ScheduleLaunchApplication.AppLaunchData
     * so subsequent ApplicationForegrounded/Backgrounded calls reach the right
     * AppRunningRecord on the OH AppMS side. Default -1 hits "get appRecord fail".
     */
    /**
     * IAppMgr::AddAbilityStageDone(recordId): the answer to
     * IAppScheduler::ScheduleAbilityStage.  AppMgr kills the process when it
     * does not arrive (ADD_ABILITY_STAGE_INFO_TIMEOUT).
     */
    void addAbilityStageDone();

    /**
     * IAppMgr::ScheduleAcceptWantDone(recordId, want, flag): the answer to
     * IAppScheduler::ScheduleAcceptWant (SPECIFIED launch).  AppMgr kills the
     * process when it does not arrive (START_SPECIFIED_ABILITY_TIMEOUT).
     */
    void scheduleAcceptWantDone(const OHOS::AAFwk::Want& want, const std::string& flag);

    /**
     * IAppMgr::AbilityCleaned(token): the answer to IAppScheduler::ScheduleCleanAbility
     * (OH MainThread::HandleCleanAbility).  AppMgr clears the terminating ability
     * record and cancels its terminate timer on it.
     */
    void abilityCleaned(const OHOS::sptr<OHOS::IRemoteObject>& token);

    void setRecordId(int32_t recordId) { recordId_ = recordId; }
    int32_t getRecordId() const { return recordId_; }

    /**
     * Get the AppScheduler adapter (for external use / testing).
     */
    OHOS::sptr<AppSchedulerAdapter> getAppSchedulerAdapter() const { return appScheduler_; }

    bool isConnected() const { return connected_; }

private:
    OHAppMgrClient() = default;
    ~OHAppMgrClient() = default;

    bool connected_ = false;
    int pid_ = 0;
    int uid_ = 0;
    int32_t recordId_ = -1;
    std::string bundleName_;
    OHOS::sptr<OHOS::AppExecFwk::IAppMgr> proxy_ = nullptr;
    OHOS::sptr<AppSchedulerAdapter> appScheduler_ = nullptr;
};

}  // namespace oh_adapter

#endif  // OH_APP_MGR_CLIENT_H
