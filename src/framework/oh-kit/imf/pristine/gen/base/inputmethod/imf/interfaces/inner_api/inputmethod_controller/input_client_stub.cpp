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

#include "input_client_stub.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

int32_t InputClientStub::OnRemoteRequest(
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
    switch (static_cast<IInputClientIpcCode>(code)) {
        case IInputClientIpcCode::COMMAND_ON_INPUT_READY: {
            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            BindImeInfo imeInfo;
            if (BindImeInfoBlockUnmarshalling(data, imeInfo) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = OnInputReady(agent, imeInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_ON_INPUT_STOP: {
            bool isStopInactiveClient = data.ReadInt32() == 1 ? true : false;
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                return ERR_INVALID_DATA;
            }

            bool isSendKeyboardStatus = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnInputStop(isStopInactiveClient, object, isSendKeyboardStatus);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_ON_INPUT_STOP_ASYNC: {
            bool isStopInactiveClient = data.ReadInt32() == 1 ? true : false;
            bool isSendKeyboardStatus = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = OnInputStopAsync(isStopInactiveClient, isSendKeyboardStatus);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_ON_SWITCH_INPUT: {
            std::unique_ptr<Property> property(data.ReadParcelable<Property>());
            if (!property) {
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<SubProperty> subProperty(data.ReadParcelable<SubProperty>());
            if (!subProperty) {
                return ERR_INVALID_DATA;
            }

            int32_t userId = data.ReadInt32();
            ErrCode errCode = OnSwitchInput(*property, *subProperty, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_ON_PANEL_STATUS_CHANGE: {
            uint32_t status = data.ReadUint32();
            std::unique_ptr<ImeWindowInfo> info(data.ReadParcelable<ImeWindowInfo>());
            if (!info) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnPanelStatusChange(status, *info);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_NOTIFY_INPUT_START: {
            std::unique_ptr<InputStartInfo> inputStartInfo(data.ReadParcelable<InputStartInfo>());
            if (!inputStartInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifyInputStart(*inputStartInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_NOTIFY_INPUT_STOP: {
            std::unique_ptr<InputStopInfo> inputStopInfo(data.ReadParcelable<InputStopInfo>());
            if (!inputStopInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifyInputStop(*inputStopInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_NOTIFY_SOFT_KEY_BOARD_INFO_CHANGED: {
            int32_t userId = data.ReadInt32();
            std::unique_ptr<BoundImeInfo> oldImeInfo(data.ReadParcelable<BoundImeInfo>());
            if (!oldImeInfo) {
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<BoundImeInfo> newImeInfo(data.ReadParcelable<BoundImeInfo>());
            if (!newImeInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifySoftKeyBoardInfoChanged(userId, *oldImeInfo, *newImeInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_DEACTIVATE_CLIENT: {
            ErrCode errCode = DeactivateClient();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_ON_IME_MIRROR_STOP: {
            sptr<IRemoteObject> object = data.ReadRemoteObject();
            if (!object) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = OnImeMirrorStop(object);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputClientIpcCode::COMMAND_GET_CURRENT_CURSOR_INFO: {
            CursorInfoInner cursorInfo;
            ErrCode errCode = GetCurrentCursorInfo(cursorInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&cursorInfo)) {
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
} // namespace MiscServices
} // namespace OHOS
