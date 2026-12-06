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

#ifndef OHOS_MISCSERVICES_IINPUTCLIENT_H
#define OHOS_MISCSERVICES_IINPUTCLIENT_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "input_method_client_types.h"
#include "input_method_property.h"
#include "input_method_utils.h"
#include "input_status_info.h"
#include "input_window_info.h"

using OHOS::MiscServices::Property;
using OHOS::MiscServices::SubProperty;
using OHOS::MiscServices::CursorInfoInner;
using OHOS::MiscServices::InputWindowStatus;
using OHOS::MiscServices::ImeWindowInfo;
using OHOS::MiscServices::InputStartInfo;
using OHOS::MiscServices::InputStopInfo;
using OHOS::MiscServices::BoundImeInfo;

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

enum class IInputClientIpcCode {
    COMMAND_ON_INPUT_READY = MIN_TRANSACTION_ID,
    COMMAND_ON_INPUT_STOP,
    COMMAND_ON_INPUT_STOP_ASYNC,
    COMMAND_ON_SWITCH_INPUT,
    COMMAND_ON_PANEL_STATUS_CHANGE,
    COMMAND_NOTIFY_INPUT_START,
    COMMAND_NOTIFY_INPUT_STOP,
    COMMAND_NOTIFY_SOFT_KEY_BOARD_INFO_CHANGED,
    COMMAND_DEACTIVATE_CLIENT,
    COMMAND_ON_IME_MIRROR_STOP,
    COMMAND_GET_CURRENT_CURSOR_INFO,
};

class IInputClient : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MiscServices.IInputClient");

    virtual ErrCode OnInputReady(
        const sptr<IRemoteObject>& agent,
        const BindImeInfo& imeInfo) = 0;

    virtual ErrCode OnInputStop(
        bool isStopInactiveClient,
        const sptr<IRemoteObject>& object,
        bool isSendKeyboardStatus) = 0;

    virtual ErrCode OnInputStopAsync(
        bool isStopInactiveClient,
        bool isSendKeyboardStatus) = 0;

    virtual ErrCode OnSwitchInput(
        const Property& property,
        const SubProperty& subProperty,
        int32_t userId) = 0;

    virtual ErrCode OnPanelStatusChange(
        uint32_t status,
        const ImeWindowInfo& info) = 0;

    virtual ErrCode NotifyInputStart(
        const InputStartInfo& inputStartInfo) = 0;

    virtual ErrCode NotifyInputStop(
        const InputStopInfo& inputStopInfo) = 0;

    virtual ErrCode NotifySoftKeyBoardInfoChanged(
        int32_t userId,
        const BoundImeInfo& oldImeInfo,
        const BoundImeInfo& newImeInfo) = 0;

    virtual ErrCode DeactivateClient() = 0;

    virtual ErrCode OnImeMirrorStop(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode GetCurrentCursorInfo(
        CursorInfoInner& cursorInfo) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_IINPUTCLIENT_H

