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

#ifndef OHOS_AUDIOSTANDARD_IAUDIOPROCESS_H
#define OHOS_AUDIOSTANDARD_IAUDIOPROCESS_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_info.h"
#include "hilog/log.h"
#include "oh_audio_buffer.h"

using OHOS::AudioStandard::OHAudioBufferBase;
using OHOS::AudioStandard::StaticBufferInfo;

namespace OHOS {
namespace AudioStandard {

enum class IAudioProcessIpcCode {
    COMMAND_RESOLVE_BUFFER_BASE_AND_GET_SERVER_SPAN_SIZE = 0,
    COMMAND_GET_SESSION_ID,
    COMMAND_START,
    COMMAND_PAUSE,
    COMMAND_RESUME,
    COMMAND_STOP,
    COMMAND_REQUEST_HANDLE_INFO,
    COMMAND_REQUEST_HANDLE_INFO_ASYNC,
    COMMAND_RELEASE,
    COMMAND_REGISTER_PROCESS_CB,
    COMMAND_REGISTER_THREAD_PRIORITY,
    COMMAND_SET_DEFAULT_OUTPUT_DEVICE,
    COMMAND_SET_SILENT_MODE_AND_MIX_WITH_OTHERS,
    COMMAND_SET_SOURCE_DURATION,
    COMMAND_SET_UNDERRUN_COUNT,
    COMMAND_SAVE_ADJUST_STREAM_VOLUME_INFO,
    COMMAND_SET_REBUILD_FLAG,
    COMMAND_GET_SERVER_KEEP_RUNNING,
    COMMAND_SET_AUDIO_HAPTICS_SYNC_ID,
    COMMAND_SET_LOOP_TIMES,
    COMMAND_SET_STATIC_RENDER_RATE,
    COMMAND_RESET_STATIC_PLAY_POSITION,
    COMMAND_SET_MUTE_HINT,
    COMMAND_UPDATE_UNDERRUN_INFO,
    COMMAND_SET_STATIC_PITCH,
};

class IAudioProcess : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IAudioProcess");

    virtual ErrCode ResolveBufferBaseAndGetServerSpanSize(
        std::shared_ptr<OHAudioBufferBase>& buffer,
        uint32_t& spanSizeInFrame) = 0;

    virtual ErrCode GetSessionId(
        uint32_t& sessionId) = 0;

    virtual ErrCode Start() = 0;

    virtual ErrCode Pause(
        bool isFlush) = 0;

    virtual ErrCode Resume() = 0;

    virtual ErrCode Stop(
        int32_t stage) = 0;

    virtual ErrCode RequestHandleInfo() = 0;

    virtual ErrCode RequestHandleInfoAsync() = 0;

    virtual ErrCode Release(
        bool isSwitchStream) = 0;

    virtual ErrCode RegisterProcessCb(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode RegisterThreadPriority(
        int32_t tid,
        const std::string& bundleName,
        uint32_t method,
        uint32_t threadPriority) = 0;

    virtual ErrCode SetDefaultOutputDevice(
        int32_t defaultOutputDevice,
        bool skipForce) = 0;

    virtual ErrCode SetSilentModeAndMixWithOthers(
        bool on) = 0;

    virtual ErrCode SetSourceDuration(
        int64_t duration) = 0;

    virtual ErrCode SetUnderrunCount(
        uint32_t underrunCnt) = 0;

    virtual ErrCode SaveAdjustStreamVolumeInfo(
        float volume,
        uint32_t sessionId,
        const std::string& adjustTime,
        uint32_t code) = 0;

    virtual ErrCode SetRebuildFlag() = 0;

    virtual ErrCode GetServerKeepRunning(
        bool& keepRunning) = 0;

    virtual ErrCode SetAudioHapticsSyncId(
        int32_t audioHapticsSyncId) = 0;

    virtual ErrCode SetLoopTimes(
        int64_t bufferLoopTimes) = 0;

    virtual ErrCode SetStaticRenderRate(
        uint32_t renderRate) = 0;

    virtual ErrCode ResetStaticPlayPosition() = 0;

    virtual ErrCode SetMuteHint(
        bool mute) = 0;

    virtual ErrCode UpdateUnderrunInfo(
        uint32_t underrunInfoKey,
        int32_t underrunInfoVal) = 0;

    virtual ErrCode SetStaticPitch(
        float pitch) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IAUDIOPROCESS_H

