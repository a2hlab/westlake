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

#ifndef OHOS_AUDIOSTANDARD_VASTREAMPROXY_H
#define OHOS_AUDIOSTANDARD_VASTREAMPROXY_H

#include <iremote_proxy.h>
#include "iv_a_stream.h"

namespace OHOS {
namespace AudioStandard {

class VAStreamProxy : public IRemoteProxy<IVAStream> {
public:
    explicit VAStreamProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IVAStream>(remote)
    {}

    virtual ~VAStreamProxy()
    {}

    ErrCode GetStreamProperty(
        VAAudioStreamProperty& streamProp) override;

    ErrCode RequestSharedMem(
        VASharedMemInfo& memInfo) override;

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode Close() override;

private:
    static inline BrokerDelegator<VAStreamProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_VASTREAMPROXY_H

