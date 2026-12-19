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

#ifndef OHOS_EVENTFWK_EVENTRECEIVEPROXY_H
#define OHOS_EVENTFWK_EVENTRECEIVEPROXY_H

#include <iremote_proxy.h>
#include "ievent_receive.h"

namespace OHOS {
namespace EventFwk {

class EventReceiveProxy : public IRemoteProxy<IEventReceive> {
public:
    explicit EventReceiveProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IEventReceive>(remote)
    {}

    virtual ~EventReceiveProxy()
    {}

    ErrCode NotifyEvent(
        const CommonEventData& commonEventData,
        bool ordered,
        bool sticky) override;

private:
    static inline BrokerDelegator<EventReceiveProxy> delegator_;
};
} // namespace EventFwk
} // namespace OHOS
#endif // OHOS_EVENTFWK_EVENTRECEIVEPROXY_H

