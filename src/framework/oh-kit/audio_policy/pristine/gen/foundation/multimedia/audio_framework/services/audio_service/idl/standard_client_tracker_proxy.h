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

#ifndef OHOS_AUDIOSTANDARD_STANDARDCLIENTTRACKERPROXY_H
#define OHOS_AUDIOSTANDARD_STANDARDCLIENTTRACKERPROXY_H

#include <iremote_proxy.h>
#include "istandard_client_tracker.h"

namespace OHOS {
namespace AudioStandard {

class StandardClientTrackerProxy : public IRemoteProxy<IStandardClientTracker> {
public:
    explicit StandardClientTrackerProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStandardClientTracker>(remote)
    {}

    virtual ~StandardClientTrackerProxy()
    {}

    ErrCode SetLowPowerVolumeImpl(
        float volume) override;

    ErrCode GetLowPowerVolumeImpl(
        float& volume) override;

    ErrCode PausedStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) override;

    ErrCode ResumeStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) override;

    ErrCode MuteStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) override;

    ErrCode UnmuteStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) override;

    ErrCode GetSingleStreamVolumeImpl(
        float& volume) override;

    ErrCode SetOffloadModeImpl(
        int32_t state,
        bool isAppBack) override;

    ErrCode UnsetOffloadModeImpl() override;

private:
    static inline BrokerDelegator<StandardClientTrackerProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_STANDARDCLIENTTRACKERPROXY_H

