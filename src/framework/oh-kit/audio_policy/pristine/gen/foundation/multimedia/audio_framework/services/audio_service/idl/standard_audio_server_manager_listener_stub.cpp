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

#include "standard_audio_server_manager_listener_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t StandardAudioServerManagerListenerStub::OnRemoteRequest(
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
    switch (static_cast<IStandardAudioServerManagerListenerIpcCode>(code)) {
        case IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_AUDIO_PARAMETER_CHANGE: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            int32_t key = data.ReadInt32();
            std::string condition = Str16ToStr8(data.ReadString16());
            std::string value = Str16ToStr8(data.ReadString16());
            ErrCode errCode = OnAudioParameterChange(networkId, key, condition, value);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_CAPTURER_STATE: {
            bool isActive = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnCapturerState(isActive);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_WAKEUP_CLOSE: {
            ErrCode errCode = OnWakeupClose();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_DATA_TRANSFER_STATE_CHANGE: {
            int32_t callbackId = data.ReadInt32();
            std::unique_ptr<AudioRendererDataTransferStateChangeInfo> info(data.ReadParcelable<AudioRendererDataTransferStateChangeInfo>());
            if (!info) {
                HiLog::Error(LABEL, "Read [AudioRendererDataTransferStateChangeInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnDataTransferStateChange(callbackId, *info);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_HDI_ROUTE_STATE_CHANGE: {
            std::string networkId = Str16ToStr8(data.ReadString16());
            bool enable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnHdiRouteStateChange(networkId, enable);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardAudioServerManagerListenerIpcCode::COMMAND_ON_MUTE_STATE_CHANGE: {
            int32_t callbackId = data.ReadInt32();
            int32_t uid = data.ReadInt32();
            uint32_t sessionId = data.ReadUint32();
            bool isMuted = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnMuteStateChange(callbackId, uid, sessionId, isMuted);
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
