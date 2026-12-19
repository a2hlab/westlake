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

#ifndef OHOS_MISCSERVICES_IINPUTDATACHANNEL_H
#define OHOS_MISCSERVICES_IINPUTDATACHANNEL_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "input_method_utils.h"

using OHOS::MiscServices::TextTotalConfigInner;
using OHOS::MiscServices::KeyboardStatus;
using OHOS::MiscServices::PanelStatusInfoInner;
using OHOS::MiscServices::FunctionKey;
using OHOS::MiscServices::Value;
using OHOS::MiscServices::RangeInner;
using OHOS::MiscServices::ArrayBuffer;

namespace OHOS {
namespace MiscServices {

enum class IInputDataChannelIpcCode {
    COMMAND_INSERT_TEXT = 0,
    COMMAND_DELETE_FORWARD,
    COMMAND_DELETE_BACKWARD,
    COMMAND_GET_TEXT_BEFORE_CURSOR,
    COMMAND_GET_TEXT_AFTER_CURSOR,
    COMMAND_GET_TEXT_CONFIG,
    COMMAND_SEND_KEYBOARD_STATUS,
    COMMAND_SEND_FUNCTION_KEY,
    COMMAND_MOVE_CURSOR,
    COMMAND_GET_ENTER_KEY_TYPE,
    COMMAND_GET_INPUT_PATTERN,
    COMMAND_SELECT_BY_RANGE,
    COMMAND_SELECT_BY_MOVEMENT,
    COMMAND_HANDLE_EXTEND_ACTION,
    COMMAND_GET_TEXT_INDEX_AT_CURSOR,
    COMMAND_NOTIFY_PANEL_STATUS_INFO,
    COMMAND_NOTIFY_KEYBOARD_HEIGHT,
    COMMAND_SEND_PRIVATE_COMMAND,
    COMMAND_SET_PREVIEW_TEXT,
    COMMAND_FINISH_TEXT_PREVIEW,
    COMMAND_SEND_MESSAGE,
    COMMAND_HANDLE_KEY_EVENT_RESULT,
};

class IInputDataChannel : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.MiscServices.IInputDataChannel");

    virtual ErrCode InsertText(
        const std::string& text,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode DeleteForward(
        int32_t length,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode DeleteBackward(
        int32_t length,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode GetTextBeforeCursor(
        int32_t number,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode GetTextAfterCursor(
        int32_t number,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode GetTextConfig(
        TextTotalConfigInner& textConfiginner) = 0;

    virtual ErrCode SendKeyboardStatus(
        int32_t status) = 0;

    virtual ErrCode SendFunctionKey(
        int32_t funcKey,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode MoveCursor(
        int32_t keyCode,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode GetEnterKeyType(
        int32_t& keyType) = 0;

    virtual ErrCode GetInputPattern(
        int32_t& inputPattern) = 0;

    virtual ErrCode SelectByRange(
        int32_t start,
        int32_t end,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode SelectByMovement(
        int32_t direction,
        int32_t cursorMoveSkip,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode HandleExtendAction(
        int32_t action,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode GetTextIndexAtCursor(
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode NotifyPanelStatusInfo(
        const PanelStatusInfoInner& info) = 0;

    virtual ErrCode NotifyKeyboardHeight(
        uint32_t height) = 0;

    virtual ErrCode SendPrivateCommand(
        const Value& value) = 0;

    virtual ErrCode SetPreviewText(
        const std::string& text,
        const RangeInner& rangeInner,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode FinishTextPreview(
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) = 0;

    virtual ErrCode SendMessage(
        const ArrayBuffer& arraybuffer) = 0;

    virtual ErrCode HandleKeyEventResult(
        uint64_t cbId,
        bool consumeResult) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_IINPUTDATACHANNEL_H

