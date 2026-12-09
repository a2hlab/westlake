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

#ifndef OHOS_MISCSERVICES_INPUTCLIENTPROXY_H
#define OHOS_MISCSERVICES_INPUTCLIENTPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "iinput_client.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

class InputClientProxy : public IRemoteProxy<IInputClient> {
public:
    explicit InputClientProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IInputClient>(remote)
    {}

    virtual ~InputClientProxy()
    {}

    ErrCode OnInputReady(
        const sptr<IRemoteObject>& agent,
        const BindImeInfo& imeInfo) override;

    ErrCode OnInputStop(
        bool isStopInactiveClient,
        const sptr<IRemoteObject>& object,
        bool isSendKeyboardStatus) override;

    ErrCode OnInputStopAsync(
        bool isStopInactiveClient,
        bool isSendKeyboardStatus) override;

    ErrCode OnSwitchInput(
        const Property& property,
        const SubProperty& subProperty,
        int32_t userId) override;

    ErrCode OnPanelStatusChange(
        uint32_t status,
        const ImeWindowInfo& info) override;

    ErrCode NotifyInputStart(
        const InputStartInfo& inputStartInfo) override;

    ErrCode NotifyInputStop(
        const InputStopInfo& inputStopInfo) override;

    ErrCode NotifySoftKeyBoardInfoChanged(
        int32_t userId,
        const BoundImeInfo& oldImeInfo,
        const BoundImeInfo& newImeInfo) override;

    ErrCode DeactivateClient() override;

    ErrCode OnImeMirrorStop(
        const sptr<IRemoteObject>& object) override;

    ErrCode GetCurrentCursorInfo(
        CursorInfoInner& cursorInfo) override;

private:
    static inline BrokerDelegator<InputClientProxy> delegator_;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_INPUTCLIENTPROXY_H

