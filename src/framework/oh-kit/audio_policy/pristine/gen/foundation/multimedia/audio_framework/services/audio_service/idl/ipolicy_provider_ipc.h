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

#ifndef OHOS_AUDIOSTANDARD_IPOLICYPROVIDERIPC_H
#define OHOS_AUDIOSTANDARD_IPOLICYPROVIDERIPC_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_device_descriptor.h"
#include "audio_info.h"
#include "audio_shared_memory.h"
#include "audio_stream_info.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioProcessConfig;
using OHOS::AudioStandard::AudioDeviceDescriptor;
using OHOS::AudioStandard::AudioSharedMemory;
using OHOS::AudioStandard::AudioStreamInfo;
using OHOS::AudioStandard::AudioCapturerInfo;

namespace OHOS {
namespace AudioStandard {

enum class IPolicyProviderIpcIpcCode {
    COMMAND_GET_PROCESS_DEVICE_INFO = 0,
    COMMAND_GET_REMOTE_DEVICE_NAME,
    COMMAND_INIT_SHARED_VOLUME,
    COMMAND_NOTIFY_CAPTURER_ADDED,
    COMMAND_NOTIFY_WAKE_UP_CAPTURER_REMOVED,
    COMMAND_IS_ABS_VOLUME_SUPPORTED,
    COMMAND_OFFLOAD_GET_RENDER_POSITION,
    COMMAND_NEARLINK_GET_RENDER_POSITION,
    COMMAND_GET_AND_SAVE_CLIENT_TYPE,
    COMMAND_GET_MAX_RENDERER_INSTANCES,
    COMMAND_IS_SUPPORT_INNER_CAPTURE_OFFLOAD,
    COMMAND_NOTIFY_CAPTURER_REMOVED,
    COMMAND_LOAD_MODERN_INNER_CAP_SINK,
    COMMAND_UNLOAD_MODERN_INNER_CAP_SINK,
    COMMAND_LOAD_MODERN_OFFLOAD_CAP_SOURCE,
    COMMAND_UNLOAD_MODERN_OFFLOAD_CAP_SOURCE,
    COMMAND_CLEAR_AUDIO_FOCUS_BY_SESSION_I_D,
    COMMAND_IS_VALID_NETWORK_ID_FOR_SEND_EFFECT_PARAM,
    COMMAND_NOTIFY_UPDATE_PERSONALIZED_SPATIALIZATION_STATE_RESULT,
};

class IPolicyProviderIpc : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IPolicyProviderIpc");

    virtual ErrCode GetProcessDeviceInfo(
        const AudioProcessConfig& config,
        bool lockFlag,
        AudioDeviceDescriptor& deviceInfo) = 0;

    virtual ErrCode GetRemoteDeviceName(
        const std::string& deviceId,
        std::string& deviceName) = 0;

    virtual ErrCode InitSharedVolume(
        std::shared_ptr<AudioSharedMemory>& buffer) = 0;

    virtual ErrCode NotifyCapturerAdded(
        const AudioCapturerInfo& capturerInfo,
        const AudioStreamInfo& streamInfo,
        uint32_t sessionId) = 0;

    virtual ErrCode NotifyWakeUpCapturerRemoved() = 0;

    virtual ErrCode IsAbsVolumeSupported(
        bool& isSupported) = 0;

    virtual ErrCode OffloadGetRenderPosition(
        uint32_t& delayValue,
        uint64_t& sendDataSize,
        uint32_t& timeStamp) = 0;

    virtual ErrCode NearlinkGetRenderPosition(
        uint32_t& delayValue) = 0;

    virtual ErrCode GetAndSaveClientType(
        uint32_t uid,
        const std::string& bundleName) = 0;

    virtual ErrCode GetMaxRendererInstances(
        int32_t& maxInstances) = 0;

    virtual ErrCode IsSupportInnerCaptureOffload(
        bool& isSupported) = 0;

    virtual ErrCode NotifyCapturerRemoved(
        uint64_t sessionId) = 0;

    virtual ErrCode LoadModernInnerCapSink(
        int32_t innerCapId) = 0;

    virtual ErrCode UnloadModernInnerCapSink(
        int32_t innerCapId) = 0;

    virtual ErrCode LoadModernOffloadCapSource() = 0;

    virtual ErrCode UnloadModernOffloadCapSource() = 0;

    virtual ErrCode ClearAudioFocusBySessionID(
        int32_t sessionID) = 0;

    virtual ErrCode IsValidNetworkIdForSendEffectParam(
        const std::string& networkId,
        bool& ret) = 0;

    virtual ErrCode NotifyUpdatePersonalizedSpatializationStateResult(
        int32_t ret) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IPOLICYPROVIDERIPC_H

