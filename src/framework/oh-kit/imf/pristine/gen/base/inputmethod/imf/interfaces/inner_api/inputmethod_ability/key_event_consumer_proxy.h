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

#ifndef OHOS_MISCSERVICES_KEYEVENTCONSUMERPROXY_H
#define OHOS_MISCSERVICES_KEYEVENTCONSUMERPROXY_H

#include <iremote_proxy.h>
#include "ikey_event_consumer.h"

namespace OHOS {
namespace MiscServices {

class KeyEventConsumerProxy : public IRemoteProxy<IKeyEventConsumer> {
public:
    explicit KeyEventConsumerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IKeyEventConsumer>(remote)
    {}

    virtual ~KeyEventConsumerProxy()
    {}

    ErrCode OnKeyEventResult(
        bool isConsumed) override;

private:
    static inline BrokerDelegator<KeyEventConsumerProxy> delegator_;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_KEYEVENTCONSUMERPROXY_H

