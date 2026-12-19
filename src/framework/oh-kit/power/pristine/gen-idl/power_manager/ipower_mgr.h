/*
 * Copyright (c) 2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef OHOS_POWERMGR_IPOWERMGR_H
#define OHOS_POWERMGR_IPOWERMGR_H

#include <cstdint>
#include <map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"
#include "iasync_shutdown_callback.h"
#include "ipower_mgr_async.h"
#include "ipower_mode_callback.h"
#include "ipower_runninglock_callback.h"
#include "ipower_state_callback.h"
#include "irunning_lock_changed_callback.h"
#include "iscreen_off_pre_callback.h"
#include "isync_hibernate_callback.h"
#include "isync_shutdown_callback.h"
#include "isync_sleep_callback.h"
#include "itake_over_shutdown_callback.h"
#include "itake_over_suspend_callback.h"
#include "iulsr_callback.h"
#include "running_lock_info.h"

using OHOS::PowerMgr::RunningLockInfo;
using OHOS::PowerMgr::VectorPair;
using OHOS::PowerMgr::IPowerStateCallback;
using OHOS::PowerMgr::ISyncSleepCallback;
using OHOS::PowerMgr::ISyncHibernateCallback;
using OHOS::PowerMgr::IPowerModeCallback;
using OHOS::PowerMgr::IScreenOffPreCallback;
using OHOS::PowerMgr::ITakeOverShutdownCallback;
using OHOS::PowerMgr::IAsyncShutdownCallback;
using OHOS::PowerMgr::ISyncShutdownCallback;
using OHOS::PowerMgr::IPowerRunninglockCallback;
using OHOS::PowerMgr::IPowerMgrAsync;
using OHOS::PowerMgr::ITakeOverSuspendCallback;
using OHOS::PowerMgr::IUlsrCallback;
using OHOS::PowerMgr::IRunningLockChangedCallback;

namespace OHOS {
namespace PowerMgr {

enum class IPowerMgrIpcCode {
    COMMAND_CREATE_RUNNING_LOCK_IPC = 0,
    COMMAND_RELEASE_RUNNING_LOCK_IPC,
    COMMAND_IS_RUNNING_LOCK_TYPE_SUPPORTED_IPC,
    COMMAND_UPDATE_WORK_SOURCE_IPC,
    COMMAND_LOCK_IPC,
    COMMAND_UN_LOCK_IPC,
    COMMAND_QUERY_RUNNING_LOCK_LISTS_IPC,
    COMMAND_IS_USED_IPC,
    COMMAND_PROXY_RUNNING_LOCK_IPC,
    COMMAND_PROXY_RUNNING_LOCKS_IPC,
    COMMAND_RESET_RUNNING_LOCKS_IPC,
    COMMAND_REBOOT_DEVICE_IPC,
    COMMAND_REBOOT_DEVICE_FOR_DEPRECATED_IPC,
    COMMAND_FORCE_REBOOT_DEVICE_IPC,
    COMMAND_SHUT_DOWN_DEVICE_IPC,
    COMMAND_SET_SUSPEND_TAG_IPC,
    COMMAND_SUSPEND_DEVICE_IPC,
    COMMAND_WAKEUP_DEVICE_IPC,
    COMMAND_WAKEUP_DEVICE_ASYNC_IPC,
    COMMAND_REFRESH_ACTIVITY_IPC,
    COMMAND_OVERRIDE_SCREEN_OFF_TIME_IPC,
    COMMAND_RESTORE_SCREEN_OFF_TIME_IPC,
    COMMAND_GET_STATE_IPC,
    COMMAND_IS_SCREEN_ON_IPC,
    COMMAND_IS_FOLD_SCREEN_ON_IPC,
    COMMAND_IS_COLLABORATION_SCREEN_ON_IPC,
    COMMAND_FORCE_SUSPEND_DEVICE_IPC,
    COMMAND_REGISTER_POWER_STATE_CALLBACK_IPC,
    COMMAND_UN_REGISTER_POWER_STATE_CALLBACK_IPC,
    COMMAND_REGISTER_SYNC_SLEEP_CALLBACK_IPC,
    COMMAND_UN_REGISTER_SYNC_SLEEP_CALLBACK_IPC,
    COMMAND_REGISTER_SUSPEND_TAKEOVER_CALLBACK_IPC,
    COMMAND_UN_REGISTER_SUSPEND_TAKEOVER_CALLBACK_IPC,
    COMMAND_REGISTER_SYNC_HIBERNATE_CALLBACK_IPC,
    COMMAND_UN_REGISTER_SYNC_HIBERNATE_CALLBACK_IPC,
    COMMAND_REGISTER_POWER_MODE_CALLBACK_IPC,
    COMMAND_UN_REGISTER_POWER_MODE_CALLBACK_IPC,
    COMMAND_REGISTER_SCREEN_STATE_CALLBACK_IPC,
    COMMAND_UN_REGISTER_SCREEN_STATE_CALLBACK_IPC,
    COMMAND_SET_DISPLAY_SUSPEND_IPC,
    COMMAND_HIBERNATE_IPC,
    COMMAND_SET_DEVICE_MODE_IPC,
    COMMAND_GET_DEVICE_MODE_IPC,
    COMMAND_SHELL_DUMP_IPC,
    COMMAND_IS_STANDBY_IPC,
    COMMAND_SET_FORCE_TIMING_OUT_IPC,
    COMMAND_LOCK_SCREEN_AFTER_TIMING_OUT_IPC,
    COMMAND_LOCK_SCREEN_AFTER_TIMING_OUT_WITH_APPID_IPC,
    COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC,
    COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC,
    COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_IASYNCSHUTDOWNCALLBACK_IN_INT,
    COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_IASYNCSHUTDOWNCALLBACK,
    COMMAND_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_ISYNCSHUTDOWNCALLBACK_IN_INT,
    COMMAND_UN_REGISTER_SHUTDOWN_CALLBACK_IPC_IN_ISYNCSHUTDOWNCALLBACK,
    COMMAND_REGISTER_RUNNING_LOCK_CALLBACK_IPC,
    COMMAND_UN_REGISTER_RUNNING_LOCK_CALLBACK_IPC,
    COMMAND_IS_RUNNING_LOCK_ENABLED_IPC,
    COMMAND_IS_FORCE_SLEEPING_IPC,
    COMMAND_REFRESH_ACTIVITY_IPC_IN_LONG_IN_INT_IN_STRING_OUT_INT,
    COMMAND_SET_POWER_KEY_FILTERING_STRATEGY_IPC,
    COMMAND_GET_SHUTDOWN_REASON_IPC,
    COMMAND_REGISTER_ULSR_CALLBACK_IPC,
    COMMAND_UN_REGISTER_ULSR_CALLBACK_IPC,
    COMMAND_REGISTER_ASYNC_SHUTDOWN_CALLBACK_IPC,
    COMMAND_UN_REGISTER_ASYNC_SHUTDOWN_CALLBACK_IPC,
    COMMAND_SET_PROX_FILTERING_STRATEGY_IPC,
    COMMAND_GET_POWER_CONFIG_IPC,
    COMMAND_SET_POWER_CONFIG_IPC,
    COMMAND_REGISTER_RUNNING_LOCK_CHANGED_CALLBACK_IPC,
    COMMAND_UN_REGISTER_RUNNING_LOCK_CHANGED_CALLBACK_IPC,
};

class IPowerMgr : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.PowerMgr.IPowerMgr");

    virtual ErrCode CreateRunningLockIpc(
        const sptr<IRemoteObject>& remoteObj,
        const RunningLockInfo& runningLockInfo,
        int32_t& powerError) = 0;

    virtual ErrCode ReleaseRunningLockIpc(
        const sptr<IRemoteObject>& remoteObj,
        const std::string& name) = 0;

    virtual ErrCode IsRunningLockTypeSupportedIpc(
        int32_t lockType,
        bool& lockTypesSupported) = 0;

    virtual ErrCode UpdateWorkSourceIpc(
        const sptr<IRemoteObject>& remoteObj,
        const std::vector<int32_t>& workSources) = 0;

    virtual ErrCode LockIpc(
        const sptr<IRemoteObject>& remoteObj,
        int32_t timeOutMs,
        int32_t& powerError) = 0;

    virtual ErrCode UnLockIpc(
        const sptr<IRemoteObject>& remoteObj,
        const std::string& name,
        int32_t& powerError) = 0;

    virtual ErrCode QueryRunningLockListsIpc(
        uint64_t displayId,
        std::map<std::string, RunningLockInfo>& runningLockLists) = 0;

    virtual ErrCode IsUsedIpc(
        const sptr<IRemoteObject>& remoteObj,
        bool& isUsed) = 0;

    virtual ErrCode ProxyRunningLockIpc(
        bool isProxied,
        int32_t pid,
        int32_t uid) = 0;

    virtual ErrCode ProxyRunningLocksIpc(
        bool isProxied,
        const VectorPair& vectorPairInfos) = 0;

    virtual ErrCode ResetRunningLocksIpc() = 0;

    virtual ErrCode RebootDeviceIpc(
        const std::string& reason,
        int32_t& powerError) = 0;

    virtual ErrCode RebootDeviceForDeprecatedIpc(
        const std::string& reason,
        int32_t& powerError) = 0;

    virtual ErrCode ForceRebootDeviceIpc(
        const std::string& reason,
        int32_t& powerError) = 0;

    virtual ErrCode ShutDownDeviceIpc(
        const std::string& reason,
        int32_t& powerError) = 0;

    virtual ErrCode SetSuspendTagIpc(
        const std::string& tag,
        int32_t& powerError) = 0;

    virtual ErrCode SuspendDeviceIpc(
        int64_t callTimeMs,
        int32_t reasonValue,
        bool suspendImmed,
        const std::string& apiVersion,
        int32_t& powerError) = 0;

    virtual ErrCode WakeupDeviceIpc(
        int64_t callTimeMs,
        int32_t reasonValue,
        const std::string& details,
        const std::string& apiVersion,
        int32_t& powerError) = 0;

    virtual ErrCode WakeupDeviceAsyncIpc(
        int64_t callTimeMs,
        int32_t reasonValue,
        const std::string& details,
        const std::string& apiVersion) = 0;

    virtual ErrCode RefreshActivityIpc(
        int64_t callTimeMs,
        int32_t activityType,
        bool needChangeBacklight) = 0;

    virtual ErrCode OverrideScreenOffTimeIpc(
        int64_t timeout,
        const std::string& apiVersion,
        int32_t& powerError) = 0;

    virtual ErrCode RestoreScreenOffTimeIpc(
        const std::string& apiVersion,
        int32_t& powerError) = 0;

    virtual ErrCode GetStateIpc(
        int32_t& powerState) = 0;

    virtual ErrCode IsScreenOnIpc(
        bool needPrintLog,
        bool& isScreenOn) = 0;

    virtual ErrCode IsFoldScreenOnIpc(
        bool& screenOn) = 0;

    virtual ErrCode IsCollaborationScreenOnIpc(
        bool& collaborationScreenOn) = 0;

    virtual ErrCode ForceSuspendDeviceIpc(
        int64_t callTimeMs,
        const std::string& apiVersion,
        const sptr<IPowerMgrAsync>& powerProxy) = 0;

    virtual ErrCode RegisterPowerStateCallbackIpc(
        const sptr<IPowerStateCallback>& powerCallback,
        bool isSync) = 0;

    virtual ErrCode UnRegisterPowerStateCallbackIpc(
        const sptr<IPowerStateCallback>& powerCallback) = 0;

    virtual ErrCode RegisterSyncSleepCallbackIpc(
        const sptr<ISyncSleepCallback>& powerCallback,
        int32_t priorityValue) = 0;

    virtual ErrCode UnRegisterSyncSleepCallbackIpc(
        const sptr<ISyncSleepCallback>& powerCallback) = 0;

    virtual ErrCode RegisterSuspendTakeoverCallbackIpc(
        const sptr<ITakeOverSuspendCallback>& takeOverSuspendCallback,
        int32_t priority) = 0;

    virtual ErrCode UnRegisterSuspendTakeoverCallbackIpc(
        const sptr<ITakeOverSuspendCallback>& takeOverSuspendCallback) = 0;

    virtual ErrCode RegisterSyncHibernateCallbackIpc(
        const sptr<ISyncHibernateCallback>& powerCallback,
        int32_t priorityValue) = 0;

    virtual ErrCode UnRegisterSyncHibernateCallbackIpc(
        const sptr<ISyncHibernateCallback>& powerCallback) = 0;

    virtual ErrCode RegisterPowerModeCallbackIpc(
        const sptr<IPowerModeCallback>& powerCallback) = 0;

    virtual ErrCode UnRegisterPowerModeCallbackIpc(
        const sptr<IPowerModeCallback>& powerCallback) = 0;

    virtual ErrCode RegisterScreenStateCallbackIpc(
        int32_t remainTime,
        const sptr<IScreenOffPreCallback>& powerCallback) = 0;

    virtual ErrCode UnRegisterScreenStateCallbackIpc(
        const sptr<IScreenOffPreCallback>& powerCallback) = 0;

    virtual ErrCode SetDisplaySuspendIpc(
        bool enable) = 0;

    virtual ErrCode HibernateIpc(
        bool clearMemory,
        const std::string& reason,
        const std::string& apiVersion,
        const sptr<IPowerMgrAsync>& powerProxy) = 0;

    virtual ErrCode SetDeviceModeIpc(
        int32_t modeValue,
        int32_t& powerError) = 0;

    virtual ErrCode GetDeviceModeIpc(
        int32_t& powerMode) = 0;

    virtual ErrCode ShellDumpIpc(
        const std::vector<std::string>& args,
        uint32_t argc,
        std::string& returnDump) = 0;

    virtual ErrCode IsStandbyIpc(
        bool& isStandby,
        int32_t& powerError) = 0;

    virtual ErrCode SetForceTimingOutIpc(
        bool enabled,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) = 0;

    virtual ErrCode LockScreenAfterTimingOutIpc(
        bool enabledLockScreen,
        bool checkLock,
        bool sendScreenOffEvent,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) = 0;

    virtual ErrCode LockScreenAfterTimingOutWithAppidIpc(
        int32_t appid,
        bool lockScreen,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) = 0;

    virtual ErrCode RegisterShutdownCallbackIpc(
        const sptr<ITakeOverShutdownCallback>& powerCallback,
        int32_t priorityValue) = 0;

    virtual ErrCode UnRegisterShutdownCallbackIpc(
        const sptr<ITakeOverShutdownCallback>& powerCallback) = 0;

    virtual ErrCode RegisterShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback,
        int32_t priorityValue) = 0;

    virtual ErrCode UnRegisterShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback) = 0;

    virtual ErrCode RegisterShutdownCallbackIpc(
        const sptr<ISyncShutdownCallback>& powerCallback,
        int32_t priorityValue) = 0;

    virtual ErrCode UnRegisterShutdownCallbackIpc(
        const sptr<ISyncShutdownCallback>& powerCallback) = 0;

    virtual ErrCode RegisterRunningLockCallbackIpc(
        const sptr<IPowerRunninglockCallback>& powerCallback) = 0;

    virtual ErrCode UnRegisterRunningLockCallbackIpc(
        const sptr<IPowerRunninglockCallback>& powerCallback) = 0;

    virtual ErrCode IsRunningLockEnabledIpc(
        int32_t lockType,
        uint64_t displayId,
        bool& lockEnabledResult,
        int32_t& powerError) = 0;

    virtual ErrCode IsForceSleepingIpc(
        bool& isForceSleeping) = 0;

    virtual ErrCode RefreshActivityIpc(
        int64_t callTimeMs,
        int32_t activityType,
        const std::string& refreshReason,
        int32_t& powerError) = 0;

    virtual ErrCode SetPowerKeyFilteringStrategyIpc(
        int32_t strategy,
        int32_t& powerError) = 0;

    virtual ErrCode GetShutdownReasonIpc(
        std::string& reason,
        int32_t& powerError) = 0;

    virtual ErrCode RegisterUlsrCallbackIpc(
        const sptr<IUlsrCallback>& ulsrCallback,
        int32_t priorityValue,
        int32_t& powerError) = 0;

    virtual ErrCode UnRegisterUlsrCallbackIpc(
        const sptr<IUlsrCallback>& ulsrCallback,
        int32_t& powerError) = 0;

    virtual ErrCode RegisterAsyncShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback,
        int32_t priorityValue,
        int32_t& powerError) = 0;

    virtual ErrCode UnRegisterAsyncShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback,
        int32_t& powerError) = 0;

    virtual ErrCode SetProxFilteringStrategyIpc(
        int32_t strategy,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) = 0;

    virtual ErrCode GetPowerConfigIpc(
        const std::string& sceneName,
        std::string& configVal,
        int32_t& powerError) = 0;

    virtual ErrCode SetPowerConfigIpc(
        const std::string& sceneName,
        const std::string& configVal,
        int32_t& powerError) = 0;

    virtual ErrCode RegisterRunningLockChangedCallbackIpc(
        const sptr<IRunningLockChangedCallback>& powerCallback,
        uint64_t displayId,
        int32_t& powerError) = 0;

    virtual ErrCode UnRegisterRunningLockChangedCallbackIpc(
        const sptr<IRunningLockChangedCallback>& powerCallback,
        uint64_t displayId,
        int32_t& powerError) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002902, "PowerSvc"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace PowerMgr
} // namespace OHOS
#endif // OHOS_POWERMGR_IPOWERMGR_H

