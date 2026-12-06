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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDCLIENTTRACKER_H
#define OHOS_AUDIOSTANDARD_ISTANDARDCLIENTTRACKER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_info.h"
#include "hilog/log.h"

using OHOS::AudioStandard::StreamSetStateEventInternal;

namespace OHOS {
namespace AudioStandard {

enum class IStandardClientTrackerIpcCode {
    COMMAND_SET_LOW_POWER_VOLUME_IMPL = 2,
    COMMAND_GET_LOW_POWER_VOLUME_IMPL,
    COMMAND_PAUSED_STREAM_IMPL,
    COMMAND_RESUME_STREAM_IMPL,
    COMMAND_MUTE_STREAM_IMPL,
    COMMAND_UNMUTE_STREAM_IMPL,
    COMMAND_GET_SINGLE_STREAM_VOLUME_IMPL,
    COMMAND_SET_OFFLOAD_MODE_IMPL,
    COMMAND_UNSET_OFFLOAD_MODE_IMPL,
};

class IStandardClientTracker : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardClientTracker");

    virtual ErrCode SetLowPowerVolumeImpl(
        float volume) = 0;

    virtual ErrCode GetLowPowerVolumeImpl(
        float& volume) = 0;

    virtual ErrCode PausedStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) = 0;

    virtual ErrCode ResumeStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) = 0;

    virtual ErrCode MuteStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) = 0;

    virtual ErrCode UnmuteStreamImpl(
        const StreamSetStateEventInternal& streamSetStateEventInternal) = 0;

    virtual ErrCode GetSingleStreamVolumeImpl(
        float& volume) = 0;

    virtual ErrCode SetOffloadModeImpl(
        int32_t state,
        bool isAppBack) = 0;

    virtual ErrCode UnsetOffloadModeImpl() = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDCLIENTTRACKER_H

