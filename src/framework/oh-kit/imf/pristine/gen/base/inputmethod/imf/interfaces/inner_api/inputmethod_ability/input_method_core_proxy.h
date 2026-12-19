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

#ifndef OHOS_MISCSERVICES_INPUTMETHODCOREPROXY_H
#define OHOS_MISCSERVICES_INPUTMETHODCOREPROXY_H

#include <iremote_proxy.h>
#include "iinput_method_core.h"

namespace OHOS {
namespace MiscServices {

class InputMethodCoreProxy : public IRemoteProxy<IInputMethodCore> {
public:
    explicit InputMethodCoreProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IInputMethodCore>(remote)
    {}

    virtual ~InputMethodCoreProxy()
    {}

    ErrCode StartInput(
        const InputClientInfoInner& clientInfoInner,
        bool isBindFromClient) override;

    ErrCode StopInput(
        const sptr<IRemoteObject>& channel,
        uint32_t sessionId,
        int32_t clientSessionId) override;

    ErrCode ShowKeyboard(
        int32_t requestKeyboardReason) override;

    ErrCode HideKeyboard() override;

    ErrCode InitInputControlChannel(
        const sptr<IInputControlChannel>& inputControlChannel) override;

    ErrCode StopInputService(
        bool isTerminateIme) override;

    ErrCode SetSubtype(
        const SubProperty& property) override;

    ErrCode IsEnable(
        bool& resultValue,
        uint64_t displayId) override;

    ErrCode IsPanelShown(
        const PanelInfo& panelInfo,
        bool& isShown) override;

    ErrCode OnSecurityChange(
        int32_t security) override;

    ErrCode OnConnectSystemCmd(
        const sptr<IRemoteObject>& channel) override;

    ErrCode OnClientInactive(
        const sptr<IRemoteObject>& channel) override;

    ErrCode OnSetInputType(
        int32_t inputType,
        uint64_t displayId) override;

    ErrCode OnCallingDisplayIdChanged(
        uint64_t editorDisplayId,
        uint64_t keyboardDisplayId) override;

    ErrCode OnCallingWindowIdChanged(
        uint32_t rawEditorWindowId,
        const FocusedInfo& focusedInfo) override;

    ErrCode GetSoftKeyboardInfo(
        BoundImeInfo& imeInfo) override;

    ErrCode OnSendPrivateData(
        const Value& value) override;

    ErrCode NotifyPreemption() override;

private:
    static inline BrokerDelegator<InputMethodCoreProxy> delegator_;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_INPUTMETHODCOREPROXY_H

