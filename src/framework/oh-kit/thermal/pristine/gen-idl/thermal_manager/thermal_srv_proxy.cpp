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

#include "thermal_srv_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace PowerMgr {

ErrCode ThermalSrvProxy::SubscribeThermalTempCallback(
    const std::vector<std::string>& typeList,
    const sptr<IThermalTempCallback>& callbackParam)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (typeList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(typeList.size());
    for (auto it1 = typeList.begin(); it1 != typeList.end(); ++it1) {
        if (!data.WriteString16(Str8ToStr16((*it1)))) {
            HiLog::Error(LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (callbackParam == nullptr) {
        HiLog::Error(LABEL, "callbackParam is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callbackParam->AsObject())) {
        HiLog::Error(LABEL, "Write [callbackParam] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SUBSCRIBE_THERMAL_TEMP_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SUBSCRIBE_THERMAL_TEMP_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::UnSubscribeThermalTempCallback(
    const sptr<IThermalTempCallback>& callbackParam)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (callbackParam == nullptr) {
        HiLog::Error(LABEL, "callbackParam is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callbackParam->AsObject())) {
        HiLog::Error(LABEL, "Write [callbackParam] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UN_SUBSCRIBE_THERMAL_TEMP_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UN_SUBSCRIBE_THERMAL_TEMP_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::SubscribeThermalLevelCallback(
    const sptr<IThermalLevelCallback>& callbackParam,
    bool isSync)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (callbackParam == nullptr) {
        HiLog::Error(LABEL, "callbackParam is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callbackParam->AsObject())) {
        HiLog::Error(LABEL, "Write [callbackParam] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isSync ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isSync] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SUBSCRIBE_THERMAL_LEVEL_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SUBSCRIBE_THERMAL_LEVEL_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::UnSubscribeThermalLevelCallback(
    const sptr<IThermalLevelCallback>& callbackParam)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (callbackParam == nullptr) {
        HiLog::Error(LABEL, "callbackParam is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callbackParam->AsObject())) {
        HiLog::Error(LABEL, "Write [callbackParam] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UN_SUBSCRIBE_THERMAL_LEVEL_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UN_SUBSCRIBE_THERMAL_LEVEL_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::SubscribeThermalActionCallback(
    const std::vector<std::string>& actionList,
    const std::string& desc,
    const sptr<IThermalActionCallback>& callbackParam)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (actionList.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(actionList.size());
    for (auto it2 = actionList.begin(); it2 != actionList.end(); ++it2) {
        if (!data.WriteString16(Str8ToStr16((*it2)))) {
            HiLog::Error(LABEL, "Write [(*it2)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteString16(Str8ToStr16(desc))) {
        HiLog::Error(LABEL, "Write [desc] failed!");
        return ERR_INVALID_DATA;
    }
    if (callbackParam == nullptr) {
        HiLog::Error(LABEL, "callbackParam is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callbackParam->AsObject())) {
        HiLog::Error(LABEL, "Write [callbackParam] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SUBSCRIBE_THERMAL_ACTION_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SUBSCRIBE_THERMAL_ACTION_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::UnSubscribeThermalActionCallback(
    const sptr<IThermalActionCallback>& callbackParam)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (callbackParam == nullptr) {
        HiLog::Error(LABEL, "callbackParam is nullptr!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(callbackParam->AsObject())) {
        HiLog::Error(LABEL, "Write [callbackParam] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UN_SUBSCRIBE_THERMAL_ACTION_CALLBACK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UN_SUBSCRIBE_THERMAL_ACTION_CALLBACK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::GetThermalSrvSensorInfo(
    int32_t type,
    ThermalSrvSensorInfo& sensorInfo,
    bool& sensorInfoRet)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(type)) {
        HiLog::Error(LABEL, "Write [type] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_GET_THERMAL_SRV_SENSOR_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_GET_THERMAL_SRV_SENSOR_INFO));
        return errCode;
    }

    std::unique_ptr<ThermalSrvSensorInfo> sensorInfoInfo(reply.ReadParcelable<ThermalSrvSensorInfo>());
    if (sensorInfoInfo != nullptr) {
        sensorInfo = *sensorInfoInfo;
    }

    sensorInfoRet = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode ThermalSrvProxy::GetThermalLevel(
    int32_t& level)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_GET_THERMAL_LEVEL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_GET_THERMAL_LEVEL));
        return errCode;
    }

    level = reply.ReadInt32();
    return ERR_OK;
}

ErrCode ThermalSrvProxy::GetThermalInfo()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_GET_THERMAL_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_GET_THERMAL_INFO));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::SetScene(
    const std::string& scene)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(scene))) {
        HiLog::Error(LABEL, "Write [scene] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SET_SCENE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SET_SCENE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::UpdateThermalState(
    const std::string& tag,
    const std::string& val,
    bool isImmed)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(tag))) {
        HiLog::Error(LABEL, "Write [tag] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(val))) {
        HiLog::Error(LABEL, "Write [val] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isImmed ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isImmed] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UPDATE_THERMAL_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_UPDATE_THERMAL_STATE));
        return errCode;
    }

    return ERR_OK;
}

ErrCode ThermalSrvProxy::ShellDump(
    const std::vector<std::string>& args,
    uint32_t argc,
    std::string& dumpShell)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (args.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(args.size());
    for (auto it3 = args.begin(); it3 != args.end(); ++it3) {
        if (!data.WriteString16(Str8ToStr16((*it3)))) {
            HiLog::Error(LABEL, "Write [(*it3)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteUint32(argc)) {
        HiLog::Error(LABEL, "Write [argc] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SHELL_DUMP), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IThermalSrvIpcCode::COMMAND_SHELL_DUMP));
        return errCode;
    }

    dumpShell = Str16ToStr8(reply.ReadString16());
    return ERR_OK;
}
} // namespace PowerMgr
} // namespace OHOS
