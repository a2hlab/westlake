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

#ifndef OHOS_AUDIOSTANDARD_IAUDIOENGINECALLBACKHANDLE_H
#define OHOS_AUDIOSTANDARD_IAUDIOENGINECALLBACKHANDLE_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_engine_callback_types.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioOutputPipeInfo;
using OHOS::AudioStandard::AudioInputPipeInfo;

namespace OHOS {
namespace AudioStandard {

enum class IAudioEngineCallbackHandleIpcCode {
    COMMAND_ON_OUTPUT_PIPE_CHANGE = 0,
    COMMAND_ON_INPUT_PIPE_CHANGE,
};

class IAudioEngineCallbackHandle : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IAudioEngineCallbackHandle");

    virtual ErrCode OnOutputPipeChange(
        int32_t changeType,
        const std::shared_ptr<AudioOutputPipeInfo>& changedPipeInfo) = 0;

    virtual ErrCode OnInputPipeChange(
        int32_t changeType,
        const std::shared_ptr<AudioInputPipeInfo>& changedPipeInfo) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IAUDIOENGINECALLBACKHANDLE_H

