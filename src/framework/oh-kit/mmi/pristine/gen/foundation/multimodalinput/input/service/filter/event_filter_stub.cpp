/*
 * Copyright (c) 2021-2025 Huawei Device Co., Ltd.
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

#include "event_filter_stub.h"

namespace OHOS {
namespace MMI {

int32_t EventFilterStub::OnRemoteRequest(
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
    switch (static_cast<IEventFilterIpcCode>(code)) {
        case IEventFilterIpcCode::COMMAND_HANDLE_KEY_EVENT: {
            std::shared_ptr<KeyEvent> event = std::shared_ptr<KeyEvent>(data.ReadParcelable<KeyEvent>());
            if (!event) {
                return ERR_INVALID_DATA;
            }
            bool resultValue;
            ErrCode errCode = HandleKeyEvent(event, resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IEventFilterIpcCode::COMMAND_HANDLE_POINTER_EVENT: {
            std::shared_ptr<PointerEvent> event = std::shared_ptr<PointerEvent>(data.ReadParcelable<PointerEvent>());
            if (!event) {
                return ERR_INVALID_DATA;
            }
            bool resultValue;
            ErrCode errCode = HandlePointerEvent(event, resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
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
} // namespace MMI
} // namespace OHOS
