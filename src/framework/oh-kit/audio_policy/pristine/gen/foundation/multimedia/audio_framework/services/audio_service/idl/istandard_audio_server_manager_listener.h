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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDAUDIOSERVERMANAGERLISTENER_H
#define OHOS_AUDIOSTANDARD_ISTANDARDAUDIOSERVERMANAGERLISTENER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_stutter.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioRendererDataTransferStateChangeInfo;

namespace OHOS {
namespace AudioStandard {

enum class IStandardAudioServerManagerListenerIpcCode {
    COMMAND_ON_AUDIO_PARAMETER_CHANGE = 1,
    COMMAND_ON_CAPTURER_STATE,
    COMMAND_ON_WAKEUP_CLOSE,
    COMMAND_ON_DATA_TRANSFER_STATE_CHANGE,
    COMMAND_ON_HDI_ROUTE_STATE_CHANGE,
    COMMAND_ON_MUTE_STATE_CHANGE,
};

class IStandardAudioServerManagerListener : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardAudioServerManagerListener");

    virtual ErrCode OnAudioParameterChange(
        const std::string& networkId,
        int32_t key,
        const std::string& condition,
        const std::string& value) = 0;

    virtual ErrCode OnCapturerState(
        bool isActive) = 0;

    virtual ErrCode OnWakeupClose() = 0;

    virtual ErrCode OnDataTransferStateChange(
        int32_t callbackId,
        const AudioRendererDataTransferStateChangeInfo& info) = 0;

    virtual ErrCode OnHdiRouteStateChange(
        const std::string& networkId,
        bool enable) = 0;

    virtual ErrCode OnMuteStateChange(
        int32_t callbackId,
        int32_t uid,
        uint32_t sessionId,
        bool isMuted) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDAUDIOSERVERMANAGERLISTENER_H

