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

#include "stream_metadata_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t StreamMetadataStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    int32_t enterRet = CallbackEnter(code);
    if (enterRet != ERR_NONE) {
        return enterRet;
    }
    int32_t ret = OnRemoteRequestInner(code, data, reply, option);

    int32_t exitRet = CallbackExit(code, ret);
    if (exitRet != ERR_NONE) {
        return exitRet;
    }
    return ret;
}

int32_t StreamMetadataStub::OnRemoteRequestInner(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IStreamMetadataIpcCode>(code)) {
        case IStreamMetadataIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_SET_CALLBACK: {
            sptr<IStreamMetadataCallback> callbackFunc = iface_cast<IStreamMetadataCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_ENABLE_METADATA_TYPE: {
            std::vector<int32_t> metadataTypes;
            int32_t metadataTypesSize = data.ReadInt32();
            if (metadataTypesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < metadataTypesSize; ++i1) {
                int32_t value1 = data.ReadInt32();
                metadataTypes.push_back(value1);
            }
            ErrCode errCode = EnableMetadataType(metadataTypes);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_DISABLE_METADATA_TYPE: {
            std::vector<int32_t> metadataTypes;
            int32_t metadataTypesSize = data.ReadInt32();
            if (metadataTypesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < metadataTypesSize; ++i2) {
                int32_t value2 = data.ReadInt32();
                metadataTypes.push_back(value2);
            }
            ErrCode errCode = DisableMetadataType(metadataTypes);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_UN_SET_CALLBACK: {
            ErrCode errCode = UnSetCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_ADD_METADATA_TYPE: {
            std::vector<int32_t> metadataTypes;
            int32_t metadataTypesSize = data.ReadInt32();
            if (metadataTypesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i3 = 0; i3 < metadataTypesSize; ++i3) {
                int32_t value3 = data.ReadInt32();
                metadataTypes.push_back(value3);
            }
            ErrCode errCode = AddMetadataType(metadataTypes);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamMetadataIpcCode::COMMAND_REMOVE_METADATA_TYPE: {
            std::vector<int32_t> metadataTypes;
            int32_t metadataTypesSize = data.ReadInt32();
            if (metadataTypesSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i4 = 0; i4 < metadataTypesSize; ++i4) {
                int32_t value4 = data.ReadInt32();
                metadataTypes.push_back(value4);
            }
            ErrCode errCode = RemoveMetadataType(metadataTypes);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace CameraStandard
} // namespace OHOS
