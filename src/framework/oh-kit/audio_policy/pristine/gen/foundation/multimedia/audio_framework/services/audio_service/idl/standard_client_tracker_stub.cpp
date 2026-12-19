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

#include "standard_client_tracker_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t StandardClientTrackerStub::OnRemoteRequest(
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
    switch (static_cast<IStandardClientTrackerIpcCode>(code)) {
        case IStandardClientTrackerIpcCode::COMMAND_SET_LOW_POWER_VOLUME_IMPL: {
            float volume = data.ReadFloat();
            ErrCode errCode = SetLowPowerVolumeImpl(volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_GET_LOW_POWER_VOLUME_IMPL: {
            float volume;
            ErrCode errCode = GetLowPowerVolumeImpl(volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(volume)) {
                    HiLog::Error(LABEL, "Write [volume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_PAUSED_STREAM_IMPL: {
            std::unique_ptr<StreamSetStateEventInternal> streamSetStateEventInternal(data.ReadParcelable<StreamSetStateEventInternal>());
            if (!streamSetStateEventInternal) {
                HiLog::Error(LABEL, "Read [StreamSetStateEventInternal] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = PausedStreamImpl(*streamSetStateEventInternal);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_RESUME_STREAM_IMPL: {
            std::unique_ptr<StreamSetStateEventInternal> streamSetStateEventInternal(data.ReadParcelable<StreamSetStateEventInternal>());
            if (!streamSetStateEventInternal) {
                HiLog::Error(LABEL, "Read [StreamSetStateEventInternal] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = ResumeStreamImpl(*streamSetStateEventInternal);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_MUTE_STREAM_IMPL: {
            std::unique_ptr<StreamSetStateEventInternal> streamSetStateEventInternal(data.ReadParcelable<StreamSetStateEventInternal>());
            if (!streamSetStateEventInternal) {
                HiLog::Error(LABEL, "Read [StreamSetStateEventInternal] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = MuteStreamImpl(*streamSetStateEventInternal);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_UNMUTE_STREAM_IMPL: {
            std::unique_ptr<StreamSetStateEventInternal> streamSetStateEventInternal(data.ReadParcelable<StreamSetStateEventInternal>());
            if (!streamSetStateEventInternal) {
                HiLog::Error(LABEL, "Read [StreamSetStateEventInternal] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UnmuteStreamImpl(*streamSetStateEventInternal);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_GET_SINGLE_STREAM_VOLUME_IMPL: {
            float volume;
            ErrCode errCode = GetSingleStreamVolumeImpl(volume);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteFloat(volume)) {
                    HiLog::Error(LABEL, "Write [volume] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_SET_OFFLOAD_MODE_IMPL: {
            int32_t state = data.ReadInt32();
            bool isAppBack = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetOffloadModeImpl(state, isAppBack);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStandardClientTrackerIpcCode::COMMAND_UNSET_OFFLOAD_MODE_IMPL: {
            ErrCode errCode = UnsetOffloadModeImpl();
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
