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

#ifndef OHOS_POWERMGR_POWERMGRPROXY_H
#define OHOS_POWERMGR_POWERMGRPROXY_H

#include <iremote_proxy.h>
#include "ipower_mgr.h"

namespace OHOS {
namespace PowerMgr {

class PowerMgrProxy : public IRemoteProxy<IPowerMgr> {
public:
    explicit PowerMgrProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IPowerMgr>(remote)
    {}

    virtual ~PowerMgrProxy()
    {}

    ErrCode CreateRunningLockIpc(
        const sptr<IRemoteObject>& remoteObj,
        const RunningLockInfo& runningLockInfo,
        int32_t& powerError) override;

    ErrCode ReleaseRunningLockIpc(
        const sptr<IRemoteObject>& remoteObj,
        const std::string& name) override;

    ErrCode IsRunningLockTypeSupportedIpc(
        int32_t lockType,
        bool& lockTypesSupported) override;

    ErrCode UpdateWorkSourceIpc(
        const sptr<IRemoteObject>& remoteObj,
        const std::vector<int32_t>& workSources) override;

    ErrCode LockIpc(
        const sptr<IRemoteObject>& remoteObj,
        int32_t timeOutMs,
        int32_t& powerError) override;

    ErrCode UnLockIpc(
        const sptr<IRemoteObject>& remoteObj,
        const std::string& name,
        int32_t& powerError) override;

    ErrCode QueryRunningLockListsIpc(
        uint64_t displayId,
        std::map<std::string, RunningLockInfo>& runningLockLists) override;

    ErrCode IsUsedIpc(
        const sptr<IRemoteObject>& remoteObj,
        bool& isUsed) override;

    ErrCode ProxyRunningLockIpc(
        bool isProxied,
        int32_t pid,
        int32_t uid) override;

    ErrCode ProxyRunningLocksIpc(
        bool isProxied,
        const VectorPair& vectorPairInfos) override;

    ErrCode ResetRunningLocksIpc() override;

    ErrCode RebootDeviceIpc(
        const std::string& reason,
        int32_t& powerError) override;

    ErrCode RebootDeviceForDeprecatedIpc(
        const std::string& reason,
        int32_t& powerError) override;

    ErrCode ForceRebootDeviceIpc(
        const std::string& reason,
        int32_t& powerError) override;

    ErrCode ShutDownDeviceIpc(
        const std::string& reason,
        int32_t& powerError) override;

    ErrCode SetSuspendTagIpc(
        const std::string& tag,
        int32_t& powerError) override;

    ErrCode SuspendDeviceIpc(
        int64_t callTimeMs,
        int32_t reasonValue,
        bool suspendImmed,
        const std::string& apiVersion,
        int32_t& powerError) override;

    ErrCode WakeupDeviceIpc(
        int64_t callTimeMs,
        int32_t reasonValue,
        const std::string& details,
        const std::string& apiVersion,
        int32_t& powerError) override;

    ErrCode WakeupDeviceAsyncIpc(
        int64_t callTimeMs,
        int32_t reasonValue,
        const std::string& details,
        const std::string& apiVersion) override;

    ErrCode RefreshActivityIpc(
        int64_t callTimeMs,
        int32_t activityType,
        bool needChangeBacklight) override;

    ErrCode OverrideScreenOffTimeIpc(
        int64_t timeout,
        const std::string& apiVersion,
        int32_t& powerError) override;

    ErrCode RestoreScreenOffTimeIpc(
        const std::string& apiVersion,
        int32_t& powerError) override;

    ErrCode GetStateIpc(
        int32_t& powerState) override;

    ErrCode IsScreenOnIpc(
        bool needPrintLog,
        bool& isScreenOn) override;

    ErrCode IsFoldScreenOnIpc(
        bool& screenOn) override;

    ErrCode IsCollaborationScreenOnIpc(
        bool& collaborationScreenOn) override;

    ErrCode ForceSuspendDeviceIpc(
        int64_t callTimeMs,
        const std::string& apiVersion,
        const sptr<IPowerMgrAsync>& powerProxy) override;

    ErrCode RegisterPowerStateCallbackIpc(
        const sptr<IPowerStateCallback>& powerCallback,
        bool isSync) override;

    ErrCode UnRegisterPowerStateCallbackIpc(
        const sptr<IPowerStateCallback>& powerCallback) override;

    ErrCode RegisterSyncSleepCallbackIpc(
        const sptr<ISyncSleepCallback>& powerCallback,
        int32_t priorityValue) override;

    ErrCode UnRegisterSyncSleepCallbackIpc(
        const sptr<ISyncSleepCallback>& powerCallback) override;

    ErrCode RegisterSuspendTakeoverCallbackIpc(
        const sptr<ITakeOverSuspendCallback>& takeOverSuspendCallback,
        int32_t priority) override;

    ErrCode UnRegisterSuspendTakeoverCallbackIpc(
        const sptr<ITakeOverSuspendCallback>& takeOverSuspendCallback) override;

    ErrCode RegisterSyncHibernateCallbackIpc(
        const sptr<ISyncHibernateCallback>& powerCallback,
        int32_t priorityValue) override;

    ErrCode UnRegisterSyncHibernateCallbackIpc(
        const sptr<ISyncHibernateCallback>& powerCallback) override;

    ErrCode RegisterPowerModeCallbackIpc(
        const sptr<IPowerModeCallback>& powerCallback) override;

    ErrCode UnRegisterPowerModeCallbackIpc(
        const sptr<IPowerModeCallback>& powerCallback) override;

    ErrCode RegisterScreenStateCallbackIpc(
        int32_t remainTime,
        const sptr<IScreenOffPreCallback>& powerCallback) override;

    ErrCode UnRegisterScreenStateCallbackIpc(
        const sptr<IScreenOffPreCallback>& powerCallback) override;

    ErrCode SetDisplaySuspendIpc(
        bool enable) override;

    ErrCode HibernateIpc(
        bool clearMemory,
        const std::string& reason,
        const std::string& apiVersion,
        const sptr<IPowerMgrAsync>& powerProxy) override;

    ErrCode SetDeviceModeIpc(
        int32_t modeValue,
        int32_t& powerError) override;

    ErrCode GetDeviceModeIpc(
        int32_t& powerMode) override;

    ErrCode ShellDumpIpc(
        const std::vector<std::string>& args,
        uint32_t argc,
        std::string& returnDump) override;

    ErrCode IsStandbyIpc(
        bool& isStandby,
        int32_t& powerError) override;

    ErrCode SetForceTimingOutIpc(
        bool enabled,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) override;

    ErrCode LockScreenAfterTimingOutIpc(
        bool enabledLockScreen,
        bool checkLock,
        bool sendScreenOffEvent,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) override;

    ErrCode LockScreenAfterTimingOutWithAppidIpc(
        int32_t appid,
        bool lockScreen,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) override;

    ErrCode RegisterShutdownCallbackIpc(
        const sptr<ITakeOverShutdownCallback>& powerCallback,
        int32_t priorityValue) override;

    ErrCode UnRegisterShutdownCallbackIpc(
        const sptr<ITakeOverShutdownCallback>& powerCallback) override;

    ErrCode RegisterShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback,
        int32_t priorityValue) override;

    ErrCode UnRegisterShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback) override;

    ErrCode RegisterShutdownCallbackIpc(
        const sptr<ISyncShutdownCallback>& powerCallback,
        int32_t priorityValue) override;

    ErrCode UnRegisterShutdownCallbackIpc(
        const sptr<ISyncShutdownCallback>& powerCallback) override;

    ErrCode RegisterRunningLockCallbackIpc(
        const sptr<IPowerRunninglockCallback>& powerCallback) override;

    ErrCode UnRegisterRunningLockCallbackIpc(
        const sptr<IPowerRunninglockCallback>& powerCallback) override;

    ErrCode IsRunningLockEnabledIpc(
        int32_t lockType,
        uint64_t displayId,
        bool& lockEnabledResult,
        int32_t& powerError) override;

    ErrCode IsForceSleepingIpc(
        bool& isForceSleeping) override;

    ErrCode RefreshActivityIpc(
        int64_t callTimeMs,
        int32_t activityType,
        const std::string& refreshReason,
        int32_t& powerError) override;

    ErrCode SetPowerKeyFilteringStrategyIpc(
        int32_t strategy,
        int32_t& powerError) override;

    ErrCode GetShutdownReasonIpc(
        std::string& reason,
        int32_t& powerError) override;

    ErrCode RegisterUlsrCallbackIpc(
        const sptr<IUlsrCallback>& ulsrCallback,
        int32_t priorityValue,
        int32_t& powerError) override;

    ErrCode UnRegisterUlsrCallbackIpc(
        const sptr<IUlsrCallback>& ulsrCallback,
        int32_t& powerError) override;

    ErrCode RegisterAsyncShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback,
        int32_t priorityValue,
        int32_t& powerError) override;

    ErrCode UnRegisterAsyncShutdownCallbackIpc(
        const sptr<IAsyncShutdownCallback>& powerCallback,
        int32_t& powerError) override;

    ErrCode SetProxFilteringStrategyIpc(
        int32_t strategy,
        const sptr<IRemoteObject>& token,
        int32_t& powerError) override;

    ErrCode GetPowerConfigIpc(
        const std::string& sceneName,
        std::string& configVal,
        int32_t& powerError) override;

    ErrCode SetPowerConfigIpc(
        const std::string& sceneName,
        const std::string& configVal,
        int32_t& powerError) override;

    ErrCode RegisterRunningLockChangedCallbackIpc(
        const sptr<IRunningLockChangedCallback>& powerCallback,
        uint64_t displayId,
        int32_t& powerError) override;

    ErrCode UnRegisterRunningLockChangedCallbackIpc(
        const sptr<IRunningLockChangedCallback>& powerCallback,
        uint64_t displayId,
        int32_t& powerError) override;

private:
    static inline BrokerDelegator<PowerMgrProxy> delegator_;
};
} // namespace PowerMgr
} // namespace OHOS
#endif // OHOS_POWERMGR_POWERMGRPROXY_H

