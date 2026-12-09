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

#include "event_receive_stub.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace EventFwk {

int32_t EventReceiveStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<IEventReceiveIpcCode>(code)) {
        case IEventReceiveIpcCode::COMMAND_NOTIFY_EVENT: {
            std::unique_ptr<CommonEventData> commonEventData(data.ReadParcelable<CommonEventData>());
            if (!commonEventData) {
                HiLog::Error(LABEL, "Read [CommonEventData] failed!");
                return ERR_INVALID_DATA;
            }

            bool ordered = data.ReadInt32() == 1 ? true : false;
            bool sticky = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = NotifyEvent(*commonEventData, ordered, sticky);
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
} // namespace EventFwk
} // namespace OHOS
