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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDSPATIALIZATIONSTATECHANGELISTENER_H
#define OHOS_AUDIOSTANDARD_ISTANDARDSPATIALIZATIONSTATECHANGELISTENER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_effect.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioSpatializationState;

namespace OHOS {
namespace AudioStandard {

enum class IStandardSpatializationStateChangeListenerIpcCode {
    COMMAND_ON_SPATIALIZATION_STATE_CHANGE = 1,
};

class IStandardSpatializationStateChangeListener : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardSpatializationStateChangeListener");

    virtual ErrCode OnSpatializationStateChange(
        const AudioSpatializationState& spatializationState) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDSPATIALIZATIONSTATECHANGELISTENER_H

