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

#ifndef OHOS_MISCSERVICES_INPUTDATACHANNELPROXY_H
#define OHOS_MISCSERVICES_INPUTDATACHANNELPROXY_H

#include <iremote_proxy.h>
#include "iinput_data_channel.h"

namespace OHOS {
namespace MiscServices {

class InputDataChannelProxy : public IRemoteProxy<IInputDataChannel> {
public:
    explicit InputDataChannelProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IInputDataChannel>(remote)
    {}

    virtual ~InputDataChannelProxy()
    {}

    ErrCode InsertText(
        const std::string& text,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode DeleteForward(
        int32_t length,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode DeleteBackward(
        int32_t length,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode GetTextBeforeCursor(
        int32_t number,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode GetTextAfterCursor(
        int32_t number,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode GetTextConfig(
        TextTotalConfigInner& textConfiginner) override;

    ErrCode SendKeyboardStatus(
        int32_t status) override;

    ErrCode SendFunctionKey(
        int32_t funcKey,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode MoveCursor(
        int32_t keyCode,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode GetEnterKeyType(
        int32_t& keyType) override;

    ErrCode GetInputPattern(
        int32_t& inputPattern) override;

    ErrCode SelectByRange(
        int32_t start,
        int32_t end,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode SelectByMovement(
        int32_t direction,
        int32_t cursorMoveSkip,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode HandleExtendAction(
        int32_t action,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode GetTextIndexAtCursor(
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode NotifyPanelStatusInfo(
        const PanelStatusInfoInner& info) override;

    ErrCode NotifyKeyboardHeight(
        uint32_t height) override;

    ErrCode SendPrivateCommand(
        const Value& value) override;

    ErrCode SetPreviewText(
        const std::string& text,
        const RangeInner& rangeInner,
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode FinishTextPreview(
        uint64_t msgId,
        const sptr<IRemoteObject>& agent) override;

    ErrCode SendMessage(
        const ArrayBuffer& arraybuffer) override;

    ErrCode HandleKeyEventResult(
        uint64_t cbId,
        bool consumeResult) override;

private:
    static inline BrokerDelegator<InputDataChannelProxy> delegator_;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_INPUTDATACHANNELPROXY_H

