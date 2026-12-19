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

#ifndef OHOS_AUDIOSTANDARD_POLICYPROVIDERIPCPROXY_H
#define OHOS_AUDIOSTANDARD_POLICYPROVIDERIPCPROXY_H

#include <iremote_proxy.h>
#include "ipolicy_provider_ipc.h"

namespace OHOS {
namespace AudioStandard {

class PolicyProviderIpcProxy : public IRemoteProxy<IPolicyProviderIpc> {
public:
    explicit PolicyProviderIpcProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IPolicyProviderIpc>(remote)
    {}

    virtual ~PolicyProviderIpcProxy()
    {}

    ErrCode GetProcessDeviceInfo(
        const AudioProcessConfig& config,
        bool lockFlag,
        AudioDeviceDescriptor& deviceInfo) override;

    ErrCode GetRemoteDeviceName(
        const std::string& deviceId,
        std::string& deviceName) override;

    ErrCode InitSharedVolume(
        std::shared_ptr<AudioSharedMemory>& buffer) override;

    ErrCode NotifyCapturerAdded(
        const AudioCapturerInfo& capturerInfo,
        const AudioStreamInfo& streamInfo,
        uint32_t sessionId) override;

    ErrCode NotifyWakeUpCapturerRemoved() override;

    ErrCode IsAbsVolumeSupported(
        bool& isSupported) override;

    ErrCode OffloadGetRenderPosition(
        uint32_t& delayValue,
        uint64_t& sendDataSize,
        uint32_t& timeStamp) override;

    ErrCode NearlinkGetRenderPosition(
        uint32_t& delayValue) override;

    ErrCode GetAndSaveClientType(
        uint32_t uid,
        const std::string& bundleName) override;

    ErrCode GetMaxRendererInstances(
        int32_t& maxInstances) override;

    ErrCode IsSupportInnerCaptureOffload(
        bool& isSupported) override;

    ErrCode NotifyCapturerRemoved(
        uint64_t sessionId) override;

    ErrCode LoadModernInnerCapSink(
        int32_t innerCapId) override;

    ErrCode UnloadModernInnerCapSink(
        int32_t innerCapId) override;

    ErrCode LoadModernOffloadCapSource() override;

    ErrCode UnloadModernOffloadCapSource() override;

    ErrCode ClearAudioFocusBySessionID(
        int32_t sessionID) override;

    ErrCode IsValidNetworkIdForSendEffectParam(
        const std::string& networkId,
        bool& ret) override;

    ErrCode NotifyUpdatePersonalizedSpatializationStateResult(
        int32_t ret) override;

private:
    static inline BrokerDelegator<PolicyProviderIpcProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_POLICYPROVIDERIPCPROXY_H

