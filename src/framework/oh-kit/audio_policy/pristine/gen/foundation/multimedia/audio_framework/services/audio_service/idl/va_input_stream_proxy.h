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
 * See the License for the specific language governing permissions and.idlIVAInputStream.idl
 * limitations under the License.
 */

#ifndef OHOS_AUDIOSTANDARD_VAINPUTSTREAMPROXY_H
#define OHOS_AUDIOSTANDARD_VAINPUTSTREAMPROXY_H

#include <iremote_proxy.h>
#include "iv_a_input_stream.h"

namespace OHOS {
namespace AudioStandard {

class VAInputStreamProxy : public IRemoteProxy<IVAInputStream> {
public:
    explicit VAInputStreamProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IVAInputStream>(remote)
    {}

    virtual ~VAInputStreamProxy()
    {}

    ErrCode GetStreamProperty(
        VAAudioStreamProperty& streamProp) override;

    ErrCode RequestSharedMem(
        const VASharedMemInfo& memInfo) override;

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode Close() override;

    ErrCode GetCapturePosition(
        uint64_t& attr_1,
        uint64_t& attr_2) override;

private:
    static inline BrokerDelegator<VAInputStreamProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_VAINPUTSTREAMPROXY_H

