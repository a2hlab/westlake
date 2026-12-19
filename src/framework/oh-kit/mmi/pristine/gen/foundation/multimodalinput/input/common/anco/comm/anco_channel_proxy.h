/*
 * Copyright (c) 2021-2025 Huawei Device Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#ifndef OHOS_MMI_ANCOCHANNELPROXY_H
#define OHOS_MMI_ANCOCHANNELPROXY_H

#include <iremote_proxy.h>
#include "ianco_channel.h"

namespace OHOS {
namespace MMI {

class AncoChannelProxy : public IRemoteProxy<IAncoChannel> {
public:
    explicit AncoChannelProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IAncoChannel>(remote)
    {}

    virtual ~AncoChannelProxy()
    {}

    ErrCode SyncInputPointEvent(
        const PointerEvent& pointerEvent) override;

    ErrCode SyncInputKeyEvent(
        const KeyEvent& keyEvent) override;

    ErrCode UpdateWindowInfo(
        const AncoWindows& windows) override;

    ErrCode SyncKnuckleStatus(
        bool isKnuckleEnable) override;

    ErrCode UpdateOneHandData(
        const AncoOneHandData& oneHandData) override;

    ErrCode UpdateExcludedKeyEventWindow(
        const AncoExcludedKeyEventWindow& excludedKeyEventWindow) override;

    ErrCode UpdateTripleFingerSnapshotState(
        const AncoTripleFingerSnapshotState& snapshotState) override;

private:
    static inline BrokerDelegator<AncoChannelProxy> delegator_;
};
} // namespace MMI
} // namespace OHOS
#endif // OHOS_MMI_ANCOCHANNELPROXY_H

