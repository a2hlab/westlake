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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDSLEAUDIOOPERATIONCALLBACK_H
#define OHOS_AUDIOSTANDARD_ISTANDARDSLEAUDIOOPERATIONCALLBACK_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_device_descriptor.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioDeviceDescriptor;

namespace OHOS {
namespace AudioStandard {

enum class IStandardSleAudioOperationCallbackIpcCode {
    COMMAND_GET_SLE_AUDIO_DEVICE_LIST = 1,
    COMMAND_GET_SLE_VIRTUAL_AUDIO_DEVICE_LIST,
    COMMAND_IS_IN_BAND_RING_OPEN,
    COMMAND_GET_SUPPORT_STREAM_TYPE,
    COMMAND_SET_ACTIVE_SINK_DEVICE,
    COMMAND_START_PLAYING,
    COMMAND_STOP_PLAYING,
    COMMAND_CONNECT_ALLOWED_PROFILES,
    COMMAND_SET_DEVICE_ABS_VOLUME,
    COMMAND_SEND_USER_SELECTION,
    COMMAND_GET_RENDER_POSITION,
    COMMAND_GET_DEVICE_PRODUCT_ID,
    COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED,
};

class IStandardSleAudioOperationCallback : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardSleAudioOperationCallback");

    virtual ErrCode GetSleAudioDeviceList(
        std::vector<AudioDeviceDescriptor>& devices) = 0;

    virtual ErrCode GetSleVirtualAudioDeviceList(
        std::vector<AudioDeviceDescriptor>& devices) = 0;

    virtual ErrCode IsInBandRingOpen(
        const std::string& device,
        bool& ret) = 0;

    virtual ErrCode GetSupportStreamType(
        const std::string& device,
        uint32_t& retType) = 0;

    virtual ErrCode SetActiveSinkDevice(
        const std::string& device,
        uint32_t streamType,
        int32_t& ret) = 0;

    virtual ErrCode StartPlaying(
        const std::string& device,
        uint32_t streamType,
        int32_t timeoutMs,
        int32_t& ret) = 0;

    virtual ErrCode StopPlaying(
        const std::string& device,
        uint32_t streamType,
        int32_t& ret) = 0;

    virtual ErrCode ConnectAllowedProfiles(
        const std::string& remoteAddr,
        int32_t& ret) = 0;

    virtual ErrCode SetDeviceAbsVolume(
        const std::string& remoteAddr,
        uint32_t volume,
        uint32_t streamType,
        int32_t& ret) = 0;

    virtual ErrCode SendUserSelection(
        const std::string& device,
        uint32_t sleStreamType,
        int32_t eventType,
        int32_t& ret) = 0;

    virtual ErrCode GetRenderPosition(
        const std::string& device,
        uint32_t& delayValue) = 0;

    virtual ErrCode GetDeviceProductId(
        const std::string& remoteAddr,
        std::string& productId) = 0;

    virtual ErrCode IsAudioLoopbackSupported(
        const std::string& remoteAddr,
        bool& ret) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDSLEAUDIOOPERATIONCALLBACK_H

