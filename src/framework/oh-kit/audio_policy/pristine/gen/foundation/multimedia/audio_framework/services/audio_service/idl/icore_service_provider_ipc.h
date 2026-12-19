/*
 * Copyright (c) 2025-2026 Huawei Device Co., Ltd.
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

#ifndef OHOS_AUDIOSTANDARD_ICORESERVICEPROVIDERIPC_H
#define OHOS_AUDIOSTANDARD_ICORESERVICEPROVIDERIPC_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_device_descriptor.h"
#include "audio_info.h"
#include "audio_service_types.h"
#include "audio_stream_info.h"
#include "hilog/log.h"

using OHOS::AudioStandard::AudioStreamInfo;
using OHOS::AudioStandard::AudioDeviceDescriptor;
using OHOS::AudioStandard::AudioProcessConfig;

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

enum class ICoreServiceProviderIpcIpcCode {
    COMMAND_UPDATE_SESSION_OPERATION = 0,
    COMMAND_SET_DEFAULT_OUTPUT_DEVICE,
    COMMAND_GET_ADAPTER_NAME_BY_SESSION_ID,
    COMMAND_GET_PROCESS_DEVICE_INFO_BY_SESSION_ID,
    COMMAND_GENERATE_SESSION_ID,
    COMMAND_RELOAD_CAPTURE_SESSION,
    COMMAND_SET_WAKE_UP_AUDIO_CAPTURER_FROM_AUDIO_SERVER,
    COMMAND_GET_PA_INDEX_BY_PORT_NAME,
    COMMAND_SET_RENDERER_TARGET,
    COMMAND_START_INJECTION,
    COMMAND_REMOVE_ID_FOR_INJECTOR,
    COMMAND_RELEASE_CAPTURE_INJECTOR,
    COMMAND_REBUILD_CAPTURE_INJECTOR,
    COMMAND_A2DP_OFFLOAD_GET_RENDER_POSITION,
    COMMAND_ON_CHECK_ACTIVE_MUSIC_TIME,
    COMMAND_CAPTURE_CONCURRENT_CHECK,
    COMMAND_GET_MODULE_NAME_BY_SESSION_ID,
    COMMAND_SET_CAPTURER_MUTE_HINT,
    COMMAND_RECORD_BOOT_STATE_TIME,
    COMMAND_NOTIFY_SESSION_STANDBY_STATUS,
    COMMAND_NOTIFY_STREAM_STANDBY,
    COMMAND_NOTIFY_STREAM_STANDBY_RESUME,
    COMMAND_IS_SUPPORT_INDEPENDENT_PIPE,
    COMMAND_NOTIFY_DEVICE_STATE_CHANGE,
    COMMAND_NOTIFY_SILENT_STATE_CHANGE,
};

class ICoreServiceProviderIpc : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.ICoreServiceProviderIpc");

    virtual ErrCode UpdateSessionOperation(
        uint32_t sessionId,
        uint32_t operation,
        uint32_t operationMsg,
        bool needRemoveFromMap) = 0;

    virtual ErrCode SetDefaultOutputDevice(
        int32_t defaultOutputDevice,
        uint32_t sessionID,
        int32_t streamUsage,
        bool isRunning,
        bool skipForce) = 0;

    virtual ErrCode GetAdapterNameBySessionId(
        uint32_t sessionID,
        std::string& name) = 0;

    virtual ErrCode GetProcessDeviceInfoBySessionId(
        uint32_t sessionID,
        AudioDeviceDescriptor& deviceInfo,
        AudioStreamInfo& streamInfo,
        bool& isUltraFast,
        bool isReloadProcess) = 0;

    virtual ErrCode GenerateSessionId(
        uint32_t& sessionId) = 0;

    virtual ErrCode ReloadCaptureSession(
        uint32_t sessionId,
        uint32_t operation) = 0;

    virtual ErrCode SetWakeUpAudioCapturerFromAudioServer(
        const AudioProcessConfig& config,
        int32_t& ret) = 0;

    virtual ErrCode GetPaIndexByPortName(
        const std::string& portName,
        uint32_t& ret) = 0;

    virtual ErrCode SetRendererTarget(
        uint32_t target,
        uint32_t lastTarget,
        uint32_t sessionId,
        int32_t targetUid,
        uint32_t targetStreamId,
        int32_t& ret) = 0;

    virtual ErrCode StartInjection(
        uint32_t target,
        int32_t& ret) = 0;

    virtual ErrCode RemoveIdForInjector(
        uint32_t sessionId) = 0;

    virtual ErrCode ReleaseCaptureInjector() = 0;

    virtual ErrCode RebuildCaptureInjector(
        uint32_t sessionId) = 0;

    virtual ErrCode A2dpOffloadGetRenderPosition(
        uint32_t& delayValue,
        uint64_t& sendDataSize,
        uint32_t& timeStamp,
        int32_t& ret) = 0;

    virtual ErrCode OnCheckActiveMusicTime(
        const std::string& reason) = 0;

    virtual ErrCode CaptureConcurrentCheck(
        uint32_t sessionID) = 0;

    virtual ErrCode GetModuleNameBySessionId(
        uint32_t sessionID,
        std::string& name) = 0;

    virtual ErrCode SetCapturerMuteHint(
        uint32_t sessionId,
        bool mute) = 0;

    virtual ErrCode RecordBootStateTime(
        int32_t state,
        int32_t uid,
        int64_t curTime) = 0;

    virtual ErrCode NotifySessionStandbyStatus(
        uint32_t sessionId,
        bool standbyStatus) = 0;

    virtual ErrCode NotifyStreamStandby(
        int32_t pid,
        uint32_t streamId,
        int32_t& ret) = 0;

    virtual ErrCode NotifyStreamStandbyResume(
        int32_t pid,
        uint32_t streamId,
        int32_t& ret) = 0;

    virtual ErrCode IsSupportIndependentPipe(
        bool& support) = 0;

    virtual ErrCode NotifyDeviceStateChange(
        const std::string& networkId,
        int32_t role,
        bool isAvailable) = 0;

    virtual ErrCode NotifySilentStateChange(
        uint32_t sessionId,
        bool isSilent) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ICORESERVICEPROVIDERIPC_H

