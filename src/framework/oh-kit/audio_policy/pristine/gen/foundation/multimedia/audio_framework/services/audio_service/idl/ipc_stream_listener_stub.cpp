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

#include "ipc_stream_listener_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

int32_t IpcStreamListenerStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ZAUDIO, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IIpcStreamListenerIpcCode>(code)) {
        case IIpcStreamListenerIpcCode::COMMAND_ON_OPERATION_HANDLED: {
            int32_t operation = data.ReadInt32();
            int64_t operationResult = data.ReadInt64();
            ErrCode errCode = OnOperationHandled(operation, operationResult);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamListenerIpcCode::COMMAND_ON_META_DATA: {
            std::vector<uint8_t> metaData;
            int32_t metaDataSize = data.ReadInt32();
            if (metaDataSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < metaDataSize; ++i1) {
                uint8_t value1 = data.ReadUint8();
                metaData.push_back(value1);
            }
            ErrCode errCode = OnMetaData(metaData);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcStreamListenerIpcCode::COMMAND_ON_OPERATION_HANDLED_LAZY: {
            int32_t operation = data.ReadInt32();
            int64_t operationResult = data.ReadInt64();
            ErrCode errCode = OnOperationHandledLazy(operation, operationResult);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace AudioStandard
} // namespace OHOS
