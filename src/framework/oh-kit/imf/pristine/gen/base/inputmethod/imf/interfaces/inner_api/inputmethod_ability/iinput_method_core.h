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

#ifndef OHOS_MISCSERVICES_IINPUTMETHODCORE_H
#define OHOS_MISCSERVICES_IINPUTMETHODCORE_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "iinput_control_channel.h"
#include "input_client_info.h"
#include "input_method_property.h"
#include "input_method_utils.h"
#include "input_status_info.h"
#include "panel_info.h"

using OHOS::MiscServices::InputClientInfoInner;
using OHOS::MiscServices::SubProperty;
using OHOS::MiscServices::Value;
using OHOS::MiscServices::FocusedInfo;
using OHOS::MiscServices::BoundImeInfo;
using OHOS::MiscServices::PanelInfo;
using OHOS::MiscServices::IInputControlChannel;

namespace OHOS {
namespace MiscServices {

enum class IInputMethodCoreIpcCode {
    COMMAND_START_INPUT = 0,
    COMMAND_STOP_INPUT,
    COMMAND_SHOW_KEYBOARD,
    COMMAND_HIDE_KEYBOARD,
    COMMAND_INIT_INPUT_CONTROL_CHANNEL,
    COMMAND_STOP_INPUT_SERVICE,
    COMMAND_SET_SUBTYPE,
    COMMAND_IS_ENABLE,
    COMMAND_IS_PANEL_SHOWN,
    COMMAND_ON_SECURITY_CHANGE,
    COMMAND_ON_CONNECT_SYSTEM_CMD,
    COMMAND_ON_CLIENT_INACTIVE,
    COMMAND_ON_SET_INPUT_TYPE,
    COMMAND_ON_CALLING_DISPLAY_ID_CHANGED,
    COMMAND_ON_CALLING_WINDOW_ID_CHANGED,
    COMMAND_GET_SOFT_KEYBOARD_INFO,
    COMMAND_ON_SEND_PRIVATE_DATA,
    COMMAND_NOTIFY_PREEMPTION,
};

class IInputMethodCore : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MiscServices.IInputMethodCore");

    virtual ErrCode StartInput(
        const InputClientInfoInner& clientInfoInner,
        bool isBindFromClient) = 0;

    virtual ErrCode StopInput(
        const sptr<IRemoteObject>& channel,
        uint32_t sessionId,
        int32_t clientSessionId) = 0;

    virtual ErrCode ShowKeyboard(
        int32_t requestKeyboardReason) = 0;

    virtual ErrCode HideKeyboard() = 0;

    virtual ErrCode InitInputControlChannel(
        const sptr<IInputControlChannel>& inputControlChannel) = 0;

    virtual ErrCode StopInputService(
        bool isTerminateIme) = 0;

    virtual ErrCode SetSubtype(
        const SubProperty& property) = 0;

    virtual ErrCode IsEnable(
        bool& resultValue,
        uint64_t displayId) = 0;

    virtual ErrCode IsPanelShown(
        const PanelInfo& panelInfo,
        bool& isShown) = 0;

    virtual ErrCode OnSecurityChange(
        int32_t security) = 0;

    virtual ErrCode OnConnectSystemCmd(
        const sptr<IRemoteObject>& channel) = 0;

    virtual ErrCode OnClientInactive(
        const sptr<IRemoteObject>& channel) = 0;

    virtual ErrCode OnSetInputType(
        int32_t inputType,
        uint64_t displayId) = 0;

    virtual ErrCode OnCallingDisplayIdChanged(
        uint64_t editorDisplayId,
        uint64_t keyboardDisplayId) = 0;

    virtual ErrCode OnCallingWindowIdChanged(
        uint32_t rawEditorWindowId,
        const FocusedInfo& focusedInfo) = 0;

    virtual ErrCode GetSoftKeyboardInfo(
        BoundImeInfo& imeInfo) = 0;

    virtual ErrCode OnSendPrivateData(
        const Value& value) = 0;

    virtual ErrCode NotifyPreemption() = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_IINPUTMETHODCORE_H

