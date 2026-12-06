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

#include "ipc_offline_stream_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t IpcOfflineStreamStub::OnRemoteRequest(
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
    switch (static_cast<IIpcOfflineStreamIpcCode>(code)) {
        case IIpcOfflineStreamIpcCode::COMMAND_CREATE_OFFLINE_EFFECT_CHAIN: {
            std::string chainName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = CreateOfflineEffectChain(chainName);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcOfflineStreamIpcCode::COMMAND_CONFIGURE_OFFLINE_EFFECT_CHAIN: {
            std::unique_ptr<AudioStreamInfo> inInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!inInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<AudioStreamInfo> outInfo(data.ReadParcelable<AudioStreamInfo>());
            if (!outInfo) {
                HiLog::Error(LABEL, "Read [AudioStreamInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = ConfigureOfflineEffectChain(*inInfo, *outInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcOfflineStreamIpcCode::COMMAND_SET_PARAM_OFFLINE_EFFECT_CHAIN: {
            std::vector<uint8_t> param;
            int32_t paramSize = data.ReadInt32();
            if (paramSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < paramSize; ++i1) {
                uint8_t value1 = data.ReadUint8();
                param.push_back(value1);
            }
            ErrCode errCode = SetParamOfflineEffectChain(param);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcOfflineStreamIpcCode::COMMAND_GET_PARAM_OFFLINE_EFFECT_CHAIN: {
            std::vector<uint8_t> param;
            int32_t paramSize = data.ReadInt32();
            if (paramSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < paramSize; ++i2) {
                uint8_t value2 = data.ReadUint8();
                param.push_back(value2);
            }
            ErrCode errCode = GetParamOfflineEffectChain(param);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (param.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The list size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(param.size());
                for (auto it3 = param.begin(); it3 != param.end(); ++it3) {
                    if (!reply.WriteUint8((*it3))) {
                        HiLog::Error(LABEL, "Write [(*it3)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IIpcOfflineStreamIpcCode::COMMAND_PREPARE_OFFLINE_EFFECT_CHAIN: {
            std::shared_ptr<AudioSharedMemory> inBuffer;
            std::shared_ptr<AudioSharedMemory> outBuffer;
            ErrCode errCode = PrepareOfflineEffectChain(inBuffer, outBuffer);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(inBuffer.get())) {
                    HiLog::Error(LABEL, "Write [inBuffer] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteParcelable(outBuffer.get())) {
                    HiLog::Error(LABEL, "Write [outBuffer] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IIpcOfflineStreamIpcCode::COMMAND_PROCESS_OFFLINE_EFFECT_CHAIN: {
            uint32_t inSize = data.ReadUint32();
            uint32_t outSize = data.ReadUint32();
            ErrCode errCode = ProcessOfflineEffectChain(inSize, outSize);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IIpcOfflineStreamIpcCode::COMMAND_RELEASE_OFFLINE_EFFECT_CHAIN: {
            ErrCode errCode = ReleaseOfflineEffectChain();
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
