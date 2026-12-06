/*
 * Copyright (c) 2021-2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#include "anco_channel_stub.h"

namespace OHOS {
namespace MMI {

int32_t AncoChannelStub::OnRemoteRequest(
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
    switch (static_cast<IAncoChannelIpcCode>(code)) {
        case IAncoChannelIpcCode::COMMAND_SYNC_INPUT_POINT_EVENT: {
            std::unique_ptr<PointerEvent> pointerEvent(data.ReadParcelable<PointerEvent>());
            if (!pointerEvent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SyncInputPointEvent(*pointerEvent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAncoChannelIpcCode::COMMAND_SYNC_INPUT_KEY_EVENT: {
            std::unique_ptr<KeyEvent> keyEvent(data.ReadParcelable<KeyEvent>());
            if (!keyEvent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SyncInputKeyEvent(*keyEvent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAncoChannelIpcCode::COMMAND_UPDATE_WINDOW_INFO: {
            std::unique_ptr<AncoWindows> windows(data.ReadParcelable<AncoWindows>());
            if (!windows) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateWindowInfo(*windows);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAncoChannelIpcCode::COMMAND_SYNC_KNUCKLE_STATUS: {
            bool isKnuckleEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SyncKnuckleStatus(isKnuckleEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAncoChannelIpcCode::COMMAND_UPDATE_ONE_HAND_DATA: {
            std::unique_ptr<AncoOneHandData> oneHandData(data.ReadParcelable<AncoOneHandData>());
            if (!oneHandData) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateOneHandData(*oneHandData);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAncoChannelIpcCode::COMMAND_UPDATE_EXCLUDED_KEY_EVENT_WINDOW: {
            std::unique_ptr<AncoExcludedKeyEventWindow> excludedKeyEventWindow(data.ReadParcelable<AncoExcludedKeyEventWindow>());
            if (!excludedKeyEventWindow) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateExcludedKeyEventWindow(*excludedKeyEventWindow);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IAncoChannelIpcCode::COMMAND_UPDATE_TRIPLE_FINGER_SNAPSHOT_STATE: {
            std::unique_ptr<AncoTripleFingerSnapshotState> snapshotState(data.ReadParcelable<AncoTripleFingerSnapshotState>());
            if (!snapshotState) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = UpdateTripleFingerSnapshotState(*snapshotState);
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
} // namespace MMI
} // namespace OHOS
