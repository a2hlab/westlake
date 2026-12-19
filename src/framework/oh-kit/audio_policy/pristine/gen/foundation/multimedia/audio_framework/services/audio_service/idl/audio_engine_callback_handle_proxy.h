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

#ifndef OHOS_AUDIOSTANDARD_AUDIOENGINECALLBACKHANDLEPROXY_H
#define OHOS_AUDIOSTANDARD_AUDIOENGINECALLBACKHANDLEPROXY_H

#include <iremote_proxy.h>
#include "iaudio_engine_callback_handle.h"

namespace OHOS {
namespace AudioStandard {

class AudioEngineCallbackHandleProxy : public IRemoteProxy<IAudioEngineCallbackHandle> {
public:
    explicit AudioEngineCallbackHandleProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IAudioEngineCallbackHandle>(remote)
    {}

    virtual ~AudioEngineCallbackHandleProxy()
    {}

    ErrCode OnOutputPipeChange(
        int32_t changeType,
        const std::shared_ptr<AudioOutputPipeInfo>& changedPipeInfo) override;

    ErrCode OnInputPipeChange(
        int32_t changeType,
        const std::shared_ptr<AudioInputPipeInfo>& changedPipeInfo) override;

private:
    static inline BrokerDelegator<AudioEngineCallbackHandleProxy> delegator_;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_AUDIOENGINECALLBACKHANDLEPROXY_H

