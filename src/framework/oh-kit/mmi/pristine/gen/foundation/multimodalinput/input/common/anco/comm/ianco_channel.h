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

#ifndef OHOS_MMI_IANCOCHANNEL_H
#define OHOS_MMI_IANCOCHANNEL_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "i_anco_consumer.h"
#include "key_event.h"
#include "pointer_event.h"

using OHOS::MMI::PointerEvent;
using OHOS::MMI::KeyEvent;
using OHOS::MMI::AncoWindows;
using OHOS::MMI::AncoOneHandData;
using OHOS::MMI::AncoExcludedKeyEventWindow;
using OHOS::MMI::AncoTripleFingerSnapshotState;

namespace OHOS {
namespace MMI {

enum class IAncoChannelIpcCode {
    COMMAND_SYNC_INPUT_POINT_EVENT = MIN_TRANSACTION_ID,
    COMMAND_SYNC_INPUT_KEY_EVENT,
    COMMAND_UPDATE_WINDOW_INFO,
    COMMAND_SYNC_KNUCKLE_STATUS,
    COMMAND_UPDATE_ONE_HAND_DATA,
    COMMAND_UPDATE_EXCLUDED_KEY_EVENT_WINDOW,
    COMMAND_UPDATE_TRIPLE_FINGER_SNAPSHOT_STATE,
};

class IAncoChannel : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MMI.IAncoChannel");

    virtual ErrCode SyncInputPointEvent(
        const PointerEvent& pointerEvent) = 0;

    virtual ErrCode SyncInputKeyEvent(
        const KeyEvent& keyEvent) = 0;

    virtual ErrCode UpdateWindowInfo(
        const AncoWindows& windows) = 0;

    virtual ErrCode SyncKnuckleStatus(
        bool isKnuckleEnable) = 0;

    virtual ErrCode UpdateOneHandData(
        const AncoOneHandData& oneHandData) = 0;

    virtual ErrCode UpdateExcludedKeyEventWindow(
        const AncoExcludedKeyEventWindow& excludedKeyEventWindow) = 0;

    virtual ErrCode UpdateTripleFingerSnapshotState(
        const AncoTripleFingerSnapshotState& snapshotState) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MMI
} // namespace OHOS
#endif // OHOS_MMI_IANCOCHANNEL_H

