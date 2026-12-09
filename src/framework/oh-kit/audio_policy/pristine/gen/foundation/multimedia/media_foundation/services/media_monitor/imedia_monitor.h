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

#ifndef OHOS_MEDIA_MEDIAMONITOR_IMEDIAMONITOR_H
#define OHOS_MEDIA_MEDIAMONITOR_IMEDIAMONITOR_H

#include <cstdint>
#include <unordered_map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_dump_buffer.h"
#include "event_bean.h"
#include "media_monitor_info.h"

using OHOS::Media::MediaMonitor::EventBean;
using OHOS::Media::MediaMonitor::MonitorDeviceInfo;
using OHOS::Media::MediaMonitor::MonitorDmDeviceInfo;
using OHOS::Media::MediaMonitor::AudioDumpBuffer;

namespace OHOS {
namespace Media {
namespace MediaMonitor {

enum class IMediaMonitorIpcCode {
    COMMAND_WRITE_LOG_MSG = MIN_TRANSACTION_ID,
    COMMAND_GET_AUDIO_ROUTE_MSG,
    COMMAND_WRITE_AUDIO_BUFFER,
    COMMAND_SET_MEDIA_PARAMETERS,
    COMMAND_GET_PCM_DUMP_STATUS,
    COMMAND_ERASE_PREFERRED_DEVICE_BY_TYPE,
    COMMAND_GET_AUDIO_EXCLUDED_DEVICES_MSG,
    COMMAND_GET_COLLABORATIVE_DEVICE_STATE,
    COMMAND_GET_AUDIO_APP_SESSION_MSG,
    COMMAND_GET_AUDIO_APP_BACK_TASK_MSG,
    COMMAND_GET_DISTRIBUTED_DEVICE_INFO,
    COMMAND_GET_DISTRIBUTED_SCENE_INFO,
    COMMAND_GET_DM_DEVICE_INFO,
    COMMAND_GET_UNIFIED_FAULT_CODE_RECORDS,
};

class IMediaMonitor : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.Media.MediaMonitor.IMediaMonitor");

    virtual ErrCode WriteLogMsg(
        const EventBean& bean) = 0;

    virtual ErrCode GetAudioRouteMsg(
        std::unordered_map<int32_t, MonitorDeviceInfo>& preferredDevices,
        int32_t& funcResult) = 0;

    virtual ErrCode WriteAudioBuffer(
        const std::string& fileName,
        const AudioDumpBuffer& buffer,
        int32_t& funcResult) = 0;

    virtual ErrCode SetMediaParameters(
        const std::string& dumpType,
        const std::string& dumpEnable,
        int32_t& funcResult) = 0;

    virtual ErrCode GetPcmDumpStatus(
        int32_t& dumpEnable,
        int32_t& funcResult) = 0;

    virtual ErrCode ErasePreferredDeviceByType(
        int32_t preferredType,
        int32_t& funcResult) = 0;

    virtual ErrCode GetAudioExcludedDevicesMsg(
        std::unordered_map<int32_t, std::vector<MonitorDeviceInfo>>& excludedDevices,
        int32_t& funcResult) = 0;

    virtual ErrCode GetCollaborativeDeviceState(
        std::unordered_map<std::string, uint32_t>& addressToCollaborativeEnabledMap,
        int32_t& funcResult) = 0;

    virtual ErrCode GetAudioAppSessionMsg(
        std::unordered_map<int32_t, bool>& avSessionMap,
        int32_t& funcResult) = 0;

    virtual ErrCode GetAudioAppBackTaskMsg(
        std::unordered_map<int32_t, bool>& backTaskMap,
        int32_t& funcResult) = 0;

    virtual ErrCode GetDistributedDeviceInfo(
        std::vector<std::string>& deviceInfos,
        int32_t& funcResult) = 0;

    virtual ErrCode GetDistributedSceneInfo(
        std::string& sceneInfo,
        int32_t& funcResult) = 0;

    virtual ErrCode GetDmDeviceInfo(
        std::vector<MonitorDmDeviceInfo>& dmDeviceInfos,
        int32_t& funcResult) = 0;

    virtual ErrCode GetUnifiedFaultCodeRecords(
        std::vector<std::string>& faultRecords,
        int32_t& funcResult) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MediaMonitor
} // namespace Media
} // namespace OHOS
#endif // OHOS_MEDIA_MEDIAMONITOR_IMEDIAMONITOR_H

