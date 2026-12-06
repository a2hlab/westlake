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

#ifndef OHOS_MISCSERVICES_IINPUTMETHODSYSTEMABILITY_H
#define OHOS_MISCSERVICES_IINPUTMETHODSYSTEMABILITY_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "element_name.h"
#include "iinput_client.h"
#include "iinput_method_core.h"
#include "input_client_info.h"
#include "input_method_client_types.h"
#include "input_method_property.h"
#include "input_method_utils.h"
#include "input_status_info.h"
#include "input_window_info.h"
#include "panel_info.h"

using OHOS::MiscServices::InputClientInfoInner;
using OHOS::MiscServices::Property;
using OHOS::MiscServices::SubProperty;
using OHOS::MiscServices::ImeWindowInfo;
using OHOS::MiscServices::Value;
using OHOS::MiscServices::CursorInfoInner;
using OHOS::MiscServices::InputStartInfo;
using OHOS::MiscServices::InputStopInfo;
using OHOS::MiscServices::BoundImeInfo;
using OHOS::MiscServices::PanelInfo;
using OHOS::AppExecFwk::ElementName;
using OHOS::MiscServices::IInputClient;
using OHOS::MiscServices::IInputMethodCore;

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

enum class IInputMethodSystemAbilityIpcCode {
    COMMAND_START_INPUT = MIN_TRANSACTION_ID,
    COMMAND_SHOW_CURRENT_INPUT,
    COMMAND_HIDE_CURRENT_INPUT,
    COMMAND_STOP_INPUT_SESSION,
    COMMAND_SHOW_INPUT,
    COMMAND_HIDE_INPUT,
    COMMAND_RELEASE_INPUT,
    COMMAND_REQUEST_HIDE_INPUT,
    COMMAND_GET_DEFAULT_INPUT_METHOD,
    COMMAND_GET_INPUT_METHOD_CONFIG,
    COMMAND_GET_CURRENT_INPUT_METHOD,
    COMMAND_GET_CURRENT_INPUT_METHOD_SUBTYPE,
    COMMAND_LIST_INPUT_METHOD,
    COMMAND_DISPLAY_OPTIONAL_INPUT_METHOD,
    COMMAND_SET_CORE_AND_AGENT,
    COMMAND_INIT_CONNECT,
    COMMAND_LIST_CURRENT_INPUT_METHOD_SUBTYPE,
    COMMAND_LIST_INPUT_METHOD_SUBTYPE,
    COMMAND_SWITCH_INPUT_METHOD,
    COMMAND_PANEL_STATUS_CHANGE,
    COMMAND_UPDATE_LISTEN_EVENT_FLAG,
    COMMAND_IS_CURRENT_IME,
    COMMAND_IS_INPUT_TYPE_SUPPORTED,
    COMMAND_IS_CURRENT_IME_BY_PID,
    COMMAND_START_INPUT_TYPE,
    COMMAND_START_INPUT_TYPE_ASYNC,
    COMMAND_EXIT_CURRENT_INPUT_TYPE,
    COMMAND_IS_PANEL_SHOWN,
    COMMAND_GET_SECURITY_MODE,
    COMMAND_IS_DEFAULT_IME,
    COMMAND_IS_DEFAULT_IME_SET,
    COMMAND_ENABLE_IME,
    COMMAND_CONNECT_SYSTEM_CMD,
    COMMAND_GET_INPUT_METHOD_STATE,
    COMMAND_IS_SYSTEM_APP,
    COMMAND_HIDE_CURRENT_INPUT_DEPRECATED,
    COMMAND_SHOW_CURRENT_INPUT_DEPRECATED,
    COMMAND_SET_CALLING_WINDOW,
    COMMAND_GET_INPUT_START_INFO,
    COMMAND_GET_SOFT_KEYBOARD_INFO,
    COMMAND_NOTIFY_INPUT_START,
    COMMAND_NOTIFY_INPUT_STOP,
    COMMAND_NOTIFY_SOFT_KEY_BOARD_INFO_CHANGED,
    COMMAND_REGISTER_PROXY_IME,
    COMMAND_UNREGISTER_PROXY_IME,
    COMMAND_SEND_PRIVATE_DATA,
    COMMAND_IS_RESTRICTED_DEFAULT_IME_BY_DISPLAY,
    COMMAND_IS_KEYBOARD_CALLING_PROCESS,
    COMMAND_IS_CAPACITY_SUPPORT,
    COMMAND_BIND_IME_MIRROR,
    COMMAND_UNBIND_IME_MIRROR,
    COMMAND_SHOW_CURRENT_INPUT_IN_UNSIGNED_LONG_IN_UNSIGNED_INT,
    COMMAND_HIDE_CURRENT_INPUT_IN_UNSIGNED_LONG,
    COMMAND_IS_PANEL_SHOWN_IN_UNSIGNED_LONG_IN_PANELINFO_OUT_BOOLEAN,
    COMMAND_GET_CURSOR_INFO,
    COMMAND_SET_E_D_C_DEFAULT_INPUT_METHOD,
};

class IInputMethodSystemAbility : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MiscServices.IInputMethodSystemAbility");

    virtual ErrCode StartInput(
        const InputClientInfoInner& inputClientInfoInner,
        std::vector<sptr<IRemoteObject>>& agents,
        std::vector<BindImeInfo>& imeInfos) = 0;

    virtual ErrCode ShowCurrentInput(
        uint32_t type) = 0;

    virtual ErrCode HideCurrentInput() = 0;

    virtual ErrCode StopInputSession(
        uint32_t windowId) = 0;

    virtual ErrCode ShowInput(
        const sptr<IInputClient>& client,
        uint32_t windowId,
        uint32_t type,
        int32_t requestKeyboardReason) = 0;

    virtual ErrCode HideInput(
        const sptr<IInputClient>& client,
        uint32_t windowId) = 0;

    virtual ErrCode ReleaseInput(
        const sptr<IInputClient>& client,
        uint32_t sessionId,
        int32_t clientSessionId) = 0;

    virtual ErrCode RequestHideInput(
        uint32_t windowId,
        uint64_t displayId,
        bool isFocusTriggered,
        int32_t userId) = 0;

    virtual ErrCode GetDefaultInputMethod(
        Property& prop,
        bool isBrief,
        int32_t userId) = 0;

    virtual ErrCode GetInputMethodConfig(
        ElementName& inputMethodConfig,
        int32_t userId) = 0;

    virtual ErrCode GetCurrentInputMethod(
        int32_t userId,
        Property& resultValue) = 0;

    virtual ErrCode GetCurrentInputMethodSubtype(
        SubProperty& resultValue,
        int32_t userId) = 0;

    virtual ErrCode ListInputMethod(
        uint32_t status,
        std::vector<Property>& props,
        int32_t userId) = 0;

    virtual ErrCode DisplayOptionalInputMethod() = 0;

    virtual ErrCode SetCoreAndAgent(
        const sptr<IInputMethodCore>& core,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode InitConnect() = 0;

    virtual ErrCode ListCurrentInputMethodSubtype(
        std::vector<SubProperty>& subProps,
        int32_t userId) = 0;

    virtual ErrCode ListInputMethodSubtype(
        const std::string& name,
        std::vector<SubProperty>& subProps,
        int32_t userId) = 0;

    virtual ErrCode SwitchInputMethod(
        const std::string& bundleName,
        const std::string& name,
        uint32_t trigger,
        int32_t userId) = 0;

    virtual ErrCode PanelStatusChange(
        uint32_t status,
        const ImeWindowInfo& info) = 0;

    virtual ErrCode UpdateListenEventFlag(
        const InputClientInfoInner& clientInfoInner,
        uint32_t eventFlag) = 0;

    virtual ErrCode IsCurrentIme(
        bool& resultValue) = 0;

    virtual ErrCode IsInputTypeSupported(
        int32_t type,
        bool& resultValue) = 0;

    virtual ErrCode IsCurrentImeByPid(
        int32_t pid,
        bool& resultValue,
        int32_t userId) = 0;

    virtual ErrCode StartInputType(
        int32_t type,
        bool isPersistence) = 0;

    virtual ErrCode StartInputTypeAsync(
        int32_t type,
        bool isPersistence) = 0;

    virtual ErrCode ExitCurrentInputType() = 0;

    virtual ErrCode IsPanelShown(
        const PanelInfo& panelInfo,
        bool& isShown) = 0;

    virtual ErrCode GetSecurityMode(
        int32_t& security) = 0;

    virtual ErrCode IsDefaultIme() = 0;

    virtual ErrCode IsDefaultImeSet(
        bool& resultValue,
        int32_t userId) = 0;

    virtual ErrCode EnableIme(
        const std::string& bundleName,
        const std::string& extensionName,
        int32_t status,
        int32_t userId) = 0;

    virtual ErrCode ConnectSystemCmd(
        const sptr<IRemoteObject>& channel,
        sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode GetInputMethodState(
        int32_t& state) = 0;

    virtual ErrCode IsSystemApp(
        bool& resultValue) = 0;

    virtual ErrCode HideCurrentInputDeprecated(
        uint32_t windowId) = 0;

    virtual ErrCode ShowCurrentInputDeprecated(
        uint32_t windowId) = 0;

    virtual ErrCode SetCallingWindow(
        uint32_t windowId,
        const sptr<IInputClient>& client) = 0;

    virtual ErrCode GetInputStartInfo(
        InputStartInfo& inputStartInfo) = 0;

    virtual ErrCode GetSoftKeyboardInfo(
        int32_t userId,
        BoundImeInfo& imeInfo) = 0;

    virtual ErrCode NotifyInputStart(
        const InputStartInfo& inputStartInfo) = 0;

    virtual ErrCode NotifyInputStop(
        const InputStopInfo& inputStopInfo) = 0;

    virtual ErrCode NotifySoftKeyBoardInfoChanged(
        const BoundImeInfo& oldImeInfo,
        const BoundImeInfo& newImeInfo) = 0;

    virtual ErrCode RegisterProxyIme(
        uint64_t displayId,
        const sptr<IInputMethodCore>& core,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode UnregisterProxyIme(
        uint64_t displayId,
        int32_t type) = 0;

    virtual ErrCode SendPrivateData(
        const Value& value) = 0;

    virtual ErrCode IsRestrictedDefaultImeByDisplay(
        uint64_t displayId,
        bool& resultValue) = 0;

    virtual ErrCode IsKeyboardCallingProcess(
        int32_t pid,
        uint32_t windowId,
        bool& isKeyboardCallingProcess) = 0;

    virtual ErrCode IsCapacitySupport(
        int32_t capacity,
        bool& isSupport) = 0;

    virtual ErrCode BindImeMirror(
        const sptr<IInputMethodCore>& core,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode UnbindImeMirror() = 0;

    virtual ErrCode ShowCurrentInput(
        uint64_t displayId,
        uint32_t type) = 0;

    virtual ErrCode HideCurrentInput(
        uint64_t displayId) = 0;

    virtual ErrCode IsPanelShown(
        uint64_t displayId,
        const PanelInfo& panelInfo,
        bool& isShown) = 0;

    virtual ErrCode GetCursorInfo(
        int32_t userId,
        CursorInfoInner& cursorInfo) = 0;

    virtual ErrCode SetEDCDefaultInputMethod(
        const std::string& edcBackupImeName) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_IINPUTMETHODSYSTEMABILITY_H

