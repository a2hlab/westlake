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

#ifndef OHOS_AUDIOSTANDARD_IIPCOFFLINESTREAM_H
#define OHOS_AUDIOSTANDARD_IIPCOFFLINESTREAM_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_shared_memory.h"
#include "audio_stream_info.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioStreamInfo;
using OHOS::AudioStandard::AudioSharedMemory;

namespace OHOS {
namespace AudioStandard {

enum class IIpcOfflineStreamIpcCode {
    COMMAND_CREATE_OFFLINE_EFFECT_CHAIN = 0,
    COMMAND_CONFIGURE_OFFLINE_EFFECT_CHAIN,
    COMMAND_SET_PARAM_OFFLINE_EFFECT_CHAIN,
    COMMAND_GET_PARAM_OFFLINE_EFFECT_CHAIN,
    COMMAND_PREPARE_OFFLINE_EFFECT_CHAIN,
    COMMAND_PROCESS_OFFLINE_EFFECT_CHAIN,
    COMMAND_RELEASE_OFFLINE_EFFECT_CHAIN,
};

class IIpcOfflineStream : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IIpcOfflineStream");

    virtual ErrCode CreateOfflineEffectChain(
        const std::string& chainName) = 0;

    virtual ErrCode ConfigureOfflineEffectChain(
        const AudioStreamInfo& inInfo,
        const AudioStreamInfo& outInfo) = 0;

    virtual ErrCode SetParamOfflineEffectChain(
        const std::vector<uint8_t>& param) = 0;

    virtual ErrCode GetParamOfflineEffectChain(
        std::vector<uint8_t>& param) = 0;

    virtual ErrCode PrepareOfflineEffectChain(
        std::shared_ptr<AudioSharedMemory>& inBuffer,
        std::shared_ptr<AudioSharedMemory>& outBuffer) = 0;

    virtual ErrCode ProcessOfflineEffectChain(
        uint32_t inSize,
        uint32_t outSize) = 0;

    virtual ErrCode ReleaseOfflineEffectChain() = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IIPCOFFLINESTREAM_H

