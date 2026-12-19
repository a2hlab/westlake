/*
 * Copyright (c) 2021-2025 Huawei Device Co., Ltd.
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

#ifndef OHOS_MMI_EVENTFILTERPROXY_H
#define OHOS_MMI_EVENTFILTERPROXY_H

#include <iremote_proxy.h>
#include "ievent_filter.h"

namespace OHOS {
namespace MMI {

class EventFilterProxy : public IRemoteProxy<IEventFilter> {
public:
    explicit EventFilterProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IEventFilter>(remote)
    {}

    virtual ~EventFilterProxy()
    {}

    ErrCode HandleKeyEvent(
        const std::shared_ptr<KeyEvent>& event,
        bool& resultValue) override;

    ErrCode HandlePointerEvent(
        const std::shared_ptr<PointerEvent>& event,
        bool& resultValue) override;

private:
    static inline BrokerDelegator<EventFilterProxy> delegator_;
};
} // namespace MMI
} // namespace OHOS
#endif // OHOS_MMI_EVENTFILTERPROXY_H

