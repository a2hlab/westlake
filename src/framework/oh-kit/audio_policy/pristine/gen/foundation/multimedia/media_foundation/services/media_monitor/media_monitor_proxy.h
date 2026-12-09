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

#ifndef OHOS_MEDIA_MEDIAMONITOR_MEDIAMONITORPROXY_H
#define OHOS_MEDIA_MEDIAMONITOR_MEDIAMONITORPROXY_H

#include <iremote_proxy.h>
#include "imedia_monitor.h"

namespace OHOS {
namespace Media {
namespace MediaMonitor {

class MediaMonitorProxy : public IRemoteProxy<IMediaMonitor> {
public:
    explicit MediaMonitorProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IMediaMonitor>(remote)
    {}

    virtual ~MediaMonitorProxy()
    {}

    ErrCode WriteLogMsg(
        const EventBean& bean) override;

    ErrCode GetAudioRouteMsg(
        std::unordered_map<int32_t, MonitorDeviceInfo>& preferredDevices,
        int32_t& funcResult) override;

    ErrCode WriteAudioBuffer(
        const std::string& fileName,
        const AudioDumpBuffer& buffer,
        int32_t& funcResult) override;

    ErrCode SetMediaParameters(
        const std::string& dumpType,
        const std::string& dumpEnable,
        int32_t& funcResult) override;

    ErrCode GetPcmDumpStatus(
        int32_t& dumpEnable,
        int32_t& funcResult) override;

    ErrCode ErasePreferredDeviceByType(
        int32_t preferredType,
        int32_t& funcResult) override;

    ErrCode GetAudioExcludedDevicesMsg(
        std::unordered_map<int32_t, std::vector<MonitorDeviceInfo>>& excludedDevices,
        int32_t& funcResult) override;

    ErrCode GetCollaborativeDeviceState(
        std::unordered_map<std::string, uint32_t>& addressToCollaborativeEnabledMap,
        int32_t& funcResult) override;

    ErrCode GetAudioAppSessionMsg(
        std::unordered_map<int32_t, bool>& avSessionMap,
        int32_t& funcResult) override;

    ErrCode GetAudioAppBackTaskMsg(
        std::unordered_map<int32_t, bool>& backTaskMap,
        int32_t& funcResult) override;

    ErrCode GetDistributedDeviceInfo(
        std::vector<std::string>& deviceInfos,
        int32_t& funcResult) override;

    ErrCode GetDistributedSceneInfo(
        std::string& sceneInfo,
        int32_t& funcResult) override;

    ErrCode GetDmDeviceInfo(
        std::vector<MonitorDmDeviceInfo>& dmDeviceInfos,
        int32_t& funcResult) override;

    ErrCode GetUnifiedFaultCodeRecords(
        std::vector<std::string>& faultRecords,
        int32_t& funcResult) override;

private:
    static inline BrokerDelegator<MediaMonitorProxy> delegator_;
};
} // namespace MediaMonitor
} // namespace Media
} // namespace OHOS
#endif // OHOS_MEDIA_MEDIAMONITOR_MEDIAMONITORPROXY_H

