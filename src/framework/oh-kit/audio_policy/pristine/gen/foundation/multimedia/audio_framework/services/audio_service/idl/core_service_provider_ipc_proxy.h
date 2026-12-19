/*
 * Copyright (c) 2025-2026 Huawei Device Co., Ltd.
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

#ifndef OHOS_AUDIOSTANDARD_CORESERVICEPROVIDERIPCPROXY_H
#define OHOS_AUDIOSTANDARD_CORESERVICEPROVIDERIPCPROXY_H

#include <iremote_proxy.h>
#include "icore_service_provider_ipc.h"

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

class CoreServiceProviderIpcProxy : public IRemoteProxy<ICoreServiceProviderIpc> {
public:
    explicit CoreServiceProviderIpcProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICoreServiceProviderIpc>(remote)
    {}

    virtual ~CoreServiceProviderIpcProxy()
    {}

    ErrCode UpdateSessionOperation(
        uint32_t sessionId,
        uint32_t operation,
        uint32_t operationMsg,
        bool needRemoveFromMap) override;

    ErrCode SetDefaultOutputDevice(
        int32_t defaultOutputDevice,
        uint32_t sessionID,
        int32_t streamUsage,
        bool isRunning,
        bool skipForce) override;

    ErrCode GetAdapterNameBySessionId(
        uint32_t sessionID,
        std::string& name) override;

    ErrCode GetProcessDeviceInfoBySessionId(
        uint32_t sessionID,
        AudioDeviceDescriptor& deviceInfo,
        AudioStreamInfo& streamInfo,
        bool& isUltraFast,
        bool isReloadProcess) override;

    ErrCode GenerateSessionId(
        uint32_t& sessionId) override;

    ErrCode ReloadCaptureSession(
        uint32_t sessionId,
        uint32_t operation) override;

    ErrCode SetWakeUpAudioCapturerFromAudioServer(
        const AudioProcessConfig& config,
        int32_t& ret) override;

    ErrCode GetPaIndexByPortName(
        const std::string& portName,
        uint32_t& ret) override;

    ErrCode SetRendererTarget(
        uint32_t target,
        uint32_t lastTarget,
        uint32_t sessionId,
        int32_t targetUid,
        uint32_t targetStreamId,
        int32_t& ret) override;

    ErrCode StartInjection(
        uint32_t target,
        int32_t& ret) override;

    ErrCode RemoveIdForInjector(
        uint32_t sessionId) override;

    ErrCode ReleaseCaptureInjector() override;

    ErrCode RebuildCaptureInjector(
        uint32_t sessionId) override;

    ErrCode A2dpOffloadGetRenderPosition(
        uint32_t& delayValue,
        uint64_t& sendDataSize,
        uint32_t& timeStamp,
        int32_t& ret) override;

    ErrCode OnCheckActiveMusicTime(
        const std::string& reason) override;

    ErrCode CaptureConcurrentCheck(
        uint32_t sessionID) override;

    ErrCode GetModuleNameBySessionId(
        uint32_t sessionID,
        std::string& name) override;

    ErrCode SetCapturerMuteHint(
        uint32_t sessionId,
        bool mute) override;

    ErrCode RecordBootStateTime(
        int32_t state,
        int32_t uid,
        int64_t curTime) override;

    ErrCode NotifySessionStandbyStatus(
        uint32_t sessionId,
        bool standbyStatus) override;

    ErrCode NotifyStreamStandby(
        int32_t pid,
        uint32_t streamId,
        int32_t& ret) override;

    ErrCode NotifyStreamStandbyResume(
        int32_t pid,
        uint32_t streamId,
        int32_t& ret) override;

    ErrCode IsSupportIndependentPipe(
        bool& support) override;

    ErrCode NotifyDeviceStateChange(
        const std::string& networkId,
        int32_t role,
        bool isAvailable) override;

    ErrCode NotifySilentStateChange(
        uint32_t sessionId,
        bool isSilent) override;

private:
    static inline BrokerDelegator<CoreServiceProviderIpcProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_CORESERVICEPROVIDERIPCPROXY_H

