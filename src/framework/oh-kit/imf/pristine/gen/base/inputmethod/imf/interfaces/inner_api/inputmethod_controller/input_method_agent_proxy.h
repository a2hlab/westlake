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

#ifndef OHOS_MISCSERVICES_INPUTMETHODAGENTPROXY_H
#define OHOS_MISCSERVICES_INPUTMETHODAGENTPROXY_H

#include <iremote_proxy.h>
#include "iinput_method_agent.h"

namespace OHOS {
namespace MiscServices {

class InputMethodAgentProxy : public IRemoteProxy<IInputMethodAgent> {
public:
    explicit InputMethodAgentProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IInputMethodAgent>(remote)
    {}

    virtual ~InputMethodAgentProxy()
    {}

    ErrCode DispatchKeyEvent(
        const KeyEventValue& keyEvent,
        uint64_t cbId,
        const sptr<IRemoteObject>& channelObject) override;

    ErrCode OnCursorUpdate(
        int32_t positionX,
        int32_t positionY,
        int32_t height) override;

    ErrCode OnSelectionChange(
        const std::string& text,
        int32_t oldBegin,
        int32_t oldEnd,
        int32_t newBegin,
        int32_t newEnd) override;

    ErrCode SetCallingWindow(
        uint32_t windowId) override;

    ErrCode OnAttributeChange(
        const InputAttributeInner& attributeInner) override;

    ErrCode SendPrivateCommand(
        const Value& value) override;

    ErrCode SendMessage(
        const ArrayBuffer& arraybuffer) override;

    ErrCode DiscardTypingText() override;

    ErrCode ResponseDataChannel(
        uint64_t msgId,
        int32_t code,
        const ResponseDataInner& msg) override;

    ErrCode OnFunctionKey(
        int32_t funcKey) override;

private:
    static inline BrokerDelegator<InputMethodAgentProxy> delegator_;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_INPUTMETHODAGENTPROXY_H

