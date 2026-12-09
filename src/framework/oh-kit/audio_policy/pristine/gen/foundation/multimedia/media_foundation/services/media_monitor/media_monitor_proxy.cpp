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

#include "media_monitor_proxy.h"

namespace OHOS {
namespace Media {
namespace MediaMonitor {

ErrCode MediaMonitorProxy::WriteLogMsg(
    const EventBean& bean)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&bean)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_WRITE_LOG_MSG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetAudioRouteMsg(
    std::unordered_map<int32_t, MonitorDeviceInfo>& preferredDevices,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_AUDIO_ROUTE_MSG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t preferredDevicesSize = reply.ReadInt32();
    if (preferredDevicesSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < preferredDevicesSize; ++i1) {
        int32_t key1 = reply.ReadInt32();
        std::unique_ptr<MonitorDeviceInfo> value1(reply.ReadParcelable<MonitorDeviceInfo>());
        if (!value1) {
            return ERR_INVALID_DATA;
        }

        preferredDevices[key1] = *value1;
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::WriteAudioBuffer(
    const std::string& fileName,
    const AudioDumpBuffer& buffer,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(fileName))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(buffer.size)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRawData(buffer.data, buffer.size)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_WRITE_AUDIO_BUFFER), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::SetMediaParameters(
    const std::string& dumpType,
    const std::string& dumpEnable,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(dumpType))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(dumpEnable))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_SET_MEDIA_PARAMETERS), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetPcmDumpStatus(
    int32_t& dumpEnable,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_PCM_DUMP_STATUS), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    dumpEnable = reply.ReadInt32();
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::ErasePreferredDeviceByType(
    int32_t preferredType,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(preferredType)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_ERASE_PREFERRED_DEVICE_BY_TYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetAudioExcludedDevicesMsg(
    std::unordered_map<int32_t, std::vector<MonitorDeviceInfo>>& excludedDevices,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_AUDIO_EXCLUDED_DEVICES_MSG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t excludedDevicesSize = reply.ReadInt32();
    if (excludedDevicesSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < excludedDevicesSize; ++i2) {
        int32_t key2 = reply.ReadInt32();
        std::vector<MonitorDeviceInfo> value2;
        int32_t value2Size = reply.ReadInt32();
        if (value2Size > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
            return ERR_INVALID_DATA;
        }
        for (int32_t i3 = 0; i3 < value2Size; ++i3) {
            std::unique_ptr<MonitorDeviceInfo> value3(reply.ReadParcelable<MonitorDeviceInfo>());
            if (!value3) {
                return ERR_INVALID_DATA;
            }

            value2.push_back(*value3);
        }
        excludedDevices[key2] = value2;
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetCollaborativeDeviceState(
    std::unordered_map<std::string, uint32_t>& addressToCollaborativeEnabledMap,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_COLLABORATIVE_DEVICE_STATE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t addressToCollaborativeEnabledMapSize = reply.ReadInt32();
    if (addressToCollaborativeEnabledMapSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < addressToCollaborativeEnabledMapSize; ++i4) {
        std::string key4 = Str16ToStr8(reply.ReadString16());
        uint32_t value4 = reply.ReadUint32();
        addressToCollaborativeEnabledMap[key4] = value4;
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetAudioAppSessionMsg(
    std::unordered_map<int32_t, bool>& avSessionMap,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_AUDIO_APP_SESSION_MSG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t avSessionMapSize = reply.ReadInt32();
    if (avSessionMapSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i5 = 0; i5 < avSessionMapSize; ++i5) {
        int32_t key5 = reply.ReadInt32();
        bool value5 = reply.ReadInt32() == 1 ? true : false;
        avSessionMap[key5] = value5;
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetAudioAppBackTaskMsg(
    std::unordered_map<int32_t, bool>& backTaskMap,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_AUDIO_APP_BACK_TASK_MSG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t backTaskMapSize = reply.ReadInt32();
    if (backTaskMapSize > static_cast<int32_t>(MAP_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i6 = 0; i6 < backTaskMapSize; ++i6) {
        int32_t key6 = reply.ReadInt32();
        bool value6 = reply.ReadInt32() == 1 ? true : false;
        backTaskMap[key6] = value6;
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetDistributedDeviceInfo(
    std::vector<std::string>& deviceInfos,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_DISTRIBUTED_DEVICE_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t deviceInfosSize = reply.ReadInt32();
    if (deviceInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i7 = 0; i7 < deviceInfosSize; ++i7) {
        std::string value7 = Str16ToStr8(reply.ReadString16());
        deviceInfos.push_back(value7);
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetDistributedSceneInfo(
    std::string& sceneInfo,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_DISTRIBUTED_SCENE_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    sceneInfo = Str16ToStr8(reply.ReadString16());
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetDmDeviceInfo(
    std::vector<MonitorDmDeviceInfo>& dmDeviceInfos,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_DM_DEVICE_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t dmDeviceInfosSize = reply.ReadInt32();
    if (dmDeviceInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i8 = 0; i8 < dmDeviceInfosSize; ++i8) {
        std::unique_ptr<MonitorDmDeviceInfo> value8(reply.ReadParcelable<MonitorDmDeviceInfo>());
        if (!value8) {
            return ERR_INVALID_DATA;
        }

        dmDeviceInfos.push_back(*value8);
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode MediaMonitorProxy::GetUnifiedFaultCodeRecords(
    std::vector<std::string>& faultRecords,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IMediaMonitorIpcCode::COMMAND_GET_UNIFIED_FAULT_CODE_RECORDS), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t faultRecordsSize = reply.ReadInt32();
    if (faultRecordsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i9 = 0; i9 < faultRecordsSize; ++i9) {
        std::string value9 = Str16ToStr8(reply.ReadString16());
        faultRecords.push_back(value9);
    }
    funcResult = reply.ReadInt32();
    return ERR_OK;
}
} // namespace MediaMonitor
} // namespace Media
} // namespace OHOS
