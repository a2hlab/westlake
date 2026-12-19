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

#ifndef OHOS_MISCSERVICES_IINPUTMETHODAGENT_H
#define OHOS_MISCSERVICES_IINPUTMETHODAGENT_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "input_attribute.h"
#include "input_method_utils.h"

using OHOS::MiscServices::InputAttributeInner;
using OHOS::MiscServices::Value;
using OHOS::MiscServices::KeyEventValue;
using OHOS::MiscServices::ArrayBuffer;
using OHOS::MiscServices::ResponseDataInner;

namespace OHOS {
namespace MiscServices {

enum class IInputMethodAgentIpcCode {
    COMMAND_DISPATCH_KEY_EVENT = 0,
    COMMAND_ON_CURSOR_UPDATE,
    COMMAND_ON_SELECTION_CHANGE,
    COMMAND_SET_CALLING_WINDOW,
    COMMAND_ON_ATTRIBUTE_CHANGE,
    COMMAND_SEND_PRIVATE_COMMAND,
    COMMAND_SEND_MESSAGE,
    COMMAND_DISCARD_TYPING_TEXT,
    COMMAND_RESPONSE_DATA_CHANNEL,
    COMMAND_ON_FUNCTION_KEY,
};

class IInputMethodAgent : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MiscServices.IInputMethodAgent");

    virtual ErrCode DispatchKeyEvent(
        const KeyEventValue& keyEvent,
        uint64_t cbId,
        const sptr<IRemoteObject>& channelObject) = 0;

    virtual ErrCode OnCursorUpdate(
        int32_t positionX,
        int32_t positionY,
        int32_t height) = 0;

    virtual ErrCode OnSelectionChange(
        const std::string& text,
        int32_t oldBegin,
        int32_t oldEnd,
        int32_t newBegin,
        int32_t newEnd) = 0;

    virtual ErrCode SetCallingWindow(
        uint32_t windowId) = 0;

    virtual ErrCode OnAttributeChange(
        const InputAttributeInner& attributeInner) = 0;

    virtual ErrCode SendPrivateCommand(
        const Value& value) = 0;

    virtual ErrCode SendMessage(
        const ArrayBuffer& arraybuffer) = 0;

    virtual ErrCode DiscardTypingText() = 0;

    virtual ErrCode ResponseDataChannel(
        uint64_t msgId,
        int32_t code,
        const ResponseDataInner& msg) = 0;

    virtual ErrCode OnFunctionKey(
        int32_t funcKey) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_IINPUTMETHODAGENT_H

