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
 * See the License for the specific language governing permissions and.idlIVAInputStream.idl
 * limitations under the License.
 */

#include "va_input_stream_stub.h"
#include "hilog/log.h"
#include "hitrace_meter.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

int32_t VAInputStreamStub::OnRemoteRequest(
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
    switch (static_cast<IVAInputStreamIpcCode>(code)) {
        case IVAInputStreamIpcCode::COMMAND_GET_STREAM_PROPERTY: {
            VAAudioStreamProperty streamProp;
            ErrCode errCode = GetStreamProperty(streamProp);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&streamProp)) {
                    HiLog::Error(LABEL, "Write [streamProp] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IVAInputStreamIpcCode::COMMAND_REQUEST_SHARED_MEM: {
            std::unique_ptr<VASharedMemInfo> memInfo(data.ReadParcelable<VASharedMemInfo>());
            if (!memInfo) {
                HiLog::Error(LABEL, "Read [VASharedMemInfo] failed!");
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RequestSharedMem(*memInfo);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVAInputStreamIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVAInputStreamIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVAInputStreamIpcCode::COMMAND_CLOSE: {
            ErrCode errCode = Close();
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IVAInputStreamIpcCode::COMMAND_GET_CAPTURE_POSITION: {
            uint64_t attr_1;
            uint64_t attr_2;
            ErrCode errCode = GetCapturePosition(attr_1, attr_2);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteUint64(attr_1)) {
                    HiLog::Error(LABEL, "Write [attr_1] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteUint64(attr_2)) {
                    HiLog::Error(LABEL, "Write [attr_2] failed!");
                    return ERR_INVALID_DATA;
                }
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
