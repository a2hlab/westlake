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

#ifndef OHOS_MISCSERVICES_INPUTMETHODSYSTEMABILITYPROXY_H
#define OHOS_MISCSERVICES_INPUTMETHODSYSTEMABILITYPROXY_H

#include <iremote_proxy.h>
#include "iinput_method_system_ability.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

class InputMethodSystemAbilityProxy : public IRemoteProxy<IInputMethodSystemAbility> {
public:
    explicit InputMethodSystemAbilityProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IInputMethodSystemAbility>(remote)
    {}

    virtual ~InputMethodSystemAbilityProxy()
    {}

    ErrCode StartInput(
        const InputClientInfoInner& inputClientInfoInner,
        std::vector<sptr<IRemoteObject>>& agents,
        std::vector<BindImeInfo>& imeInfos) override;

    ErrCode ShowCurrentInput(
        uint32_t type) override;

    ErrCode HideCurrentInput() override;

    ErrCode StopInputSession(
        uint32_t windowId) override;

    ErrCode ShowInput(
        const sptr<IInputClient>& client,
        uint32_t windowId,
        uint32_t type,
        int32_t requestKeyboardReason) override;

    ErrCode HideInput(
        const sptr<IInputClient>& client,
        uint32_t windowId) override;

    ErrCode ReleaseInput(
        const sptr<IInputClient>& client,
        uint32_t sessionId,
        int32_t clientSessionId) override;

    ErrCode RequestHideInput(
        uint32_t windowId,
        uint64_t displayId,
        bool isFocusTriggered,
        int32_t userId) override;

    ErrCode GetDefaultInputMethod(
        Property& prop,
        bool isBrief,
        int32_t userId) override;

    ErrCode GetInputMethodConfig(
        ElementName& inputMethodConfig,
        int32_t userId) override;

    ErrCode GetCurrentInputMethod(
        int32_t userId,
        Property& resultValue) override;

    ErrCode GetCurrentInputMethodSubtype(
        SubProperty& resultValue,
        int32_t userId) override;

    ErrCode ListInputMethod(
        uint32_t status,
        std::vector<Property>& props,
        int32_t userId) override;

    ErrCode DisplayOptionalInputMethod() override;

    ErrCode SetCoreAndAgent(
        const sptr<IInputMethodCore>& core,
        const sptr<IRemoteObject>& agent) override;

    ErrCode InitConnect() override;

    ErrCode ListCurrentInputMethodSubtype(
        std::vector<SubProperty>& subProps,
        int32_t userId) override;

    ErrCode ListInputMethodSubtype(
        const std::string& name,
        std::vector<SubProperty>& subProps,
        int32_t userId) override;

    ErrCode SwitchInputMethod(
        const std::string& bundleName,
        const std::string& name,
        uint32_t trigger,
        int32_t userId) override;

    ErrCode PanelStatusChange(
        uint32_t status,
        const ImeWindowInfo& info) override;

    ErrCode UpdateListenEventFlag(
        const InputClientInfoInner& clientInfoInner,
        uint32_t eventFlag) override;

    ErrCode IsCurrentIme(
        bool& resultValue) override;

    ErrCode IsInputTypeSupported(
        int32_t type,
        bool& resultValue) override;

    ErrCode IsCurrentImeByPid(
        int32_t pid,
        bool& resultValue,
        int32_t userId) override;

    ErrCode StartInputType(
        int32_t type,
        bool isPersistence) override;

    ErrCode StartInputTypeAsync(
        int32_t type,
        bool isPersistence) override;

    ErrCode ExitCurrentInputType() override;

    ErrCode IsPanelShown(
        const PanelInfo& panelInfo,
        bool& isShown) override;

    ErrCode GetSecurityMode(
        int32_t& security) override;

    ErrCode IsDefaultIme() override;

    ErrCode IsDefaultImeSet(
        bool& resultValue,
        int32_t userId) override;

    ErrCode EnableIme(
        const std::string& bundleName,
        const std::string& extensionName,
        int32_t status,
        int32_t userId) override;

    ErrCode ConnectSystemCmd(
        const sptr<IRemoteObject>& channel,
        sptr<IRemoteObject>& agent) override;

    ErrCode GetInputMethodState(
        int32_t& state) override;

    ErrCode IsSystemApp(
        bool& resultValue) override;

    ErrCode HideCurrentInputDeprecated(
        uint32_t windowId) override;

    ErrCode ShowCurrentInputDeprecated(
        uint32_t windowId) override;

    ErrCode SetCallingWindow(
        uint32_t windowId,
        const sptr<IInputClient>& client) override;

    ErrCode GetInputStartInfo(
        InputStartInfo& inputStartInfo) override;

    ErrCode GetSoftKeyboardInfo(
        int32_t userId,
        BoundImeInfo& imeInfo) override;

    ErrCode NotifyInputStart(
        const InputStartInfo& inputStartInfo) override;

    ErrCode NotifyInputStop(
        const InputStopInfo& inputStopInfo) override;

    ErrCode NotifySoftKeyBoardInfoChanged(
        const BoundImeInfo& oldImeInfo,
        const BoundImeInfo& newImeInfo) override;

    ErrCode RegisterProxyIme(
        uint64_t displayId,
        const sptr<IInputMethodCore>& core,
        const sptr<IRemoteObject>& agent) override;

    ErrCode UnregisterProxyIme(
        uint64_t displayId,
        int32_t type) override;

    ErrCode SendPrivateData(
        const Value& value) override;

    ErrCode IsRestrictedDefaultImeByDisplay(
        uint64_t displayId,
        bool& resultValue) override;

    ErrCode IsKeyboardCallingProcess(
        int32_t pid,
        uint32_t windowId,
        bool& isKeyboardCallingProcess) override;

    ErrCode IsCapacitySupport(
        int32_t capacity,
        bool& isSupport) override;

    ErrCode BindImeMirror(
        const sptr<IInputMethodCore>& core,
        const sptr<IRemoteObject>& agent) override;

    ErrCode UnbindImeMirror() override;

    ErrCode ShowCurrentInput(
        uint64_t displayId,
        uint32_t type) override;

    ErrCode HideCurrentInput(
        uint64_t displayId) override;

    ErrCode IsPanelShown(
        uint64_t displayId,
        const PanelInfo& panelInfo,
        bool& isShown) override;

    ErrCode GetCursorInfo(
        int32_t userId,
        CursorInfoInner& cursorInfo) override;

    ErrCode SetEDCDefaultInputMethod(
        const std::string& edcBackupImeName) override;

private:
    static inline BrokerDelegator<InputMethodSystemAbilityProxy> delegator_;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_INPUTMETHODSYSTEMABILITYPROXY_H

