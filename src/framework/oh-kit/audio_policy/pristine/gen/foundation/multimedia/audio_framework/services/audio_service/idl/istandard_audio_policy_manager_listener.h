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

#ifndef OHOS_AUDIOSTANDARD_ISTANDARDAUDIOPOLICYMANAGERLISTENER_H
#define OHOS_AUDIOSTANDARD_ISTANDARDAUDIOPOLICYMANAGERLISTENER_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_device_info.h"
#include "audio_interrupt_info.h"
#include "audio_policy_interface.h"
#include "hilog/log.h"

using OHOS::AudioStandard::VolumeBehavior;
using OHOS::AudioStandard::InterruptEventInternal;
using OHOS::AudioStandard::DeviceChangeAction;

namespace OHOS {
namespace AudioStandard {

enum class IStandardAudioPolicyManagerListenerIpcCode {
    COMMAND_ON_INTERRUPT = 1,
    COMMAND_ON_ROUTE_UPDATE,
    COMMAND_ON_AVAILABLE_DEVICE_CHANGE,
    COMMAND_ON_QUERY_CLIENT_TYPE,
    COMMAND_ON_CHECK_CLIENT_INFO,
    COMMAND_ON_CHECK_MEDIA_CONTROLLER_BUNDLE,
    COMMAND_ON_QUERY_IS_FORCE_GET_ZONE_DEVICE,
    COMMAND_ON_CHECK_V_K_B_INFO,
    COMMAND_ON_QUERY_ALLOWED_PLAYBACK,
    COMMAND_ON_BACKGROUND_MUTE,
    COMMAND_ON_QUERY_BUNDLE_NAME_IS_IN_LIST,
    COMMAND_ON_QUERY_DEVICE_VOLUME_BEHAVIOR,
    COMMAND_ON_QUERY_IS_FORCE_GET_DEV_BY_VOLUME_TYPE,
    COMMAND_ON_QUERY_USE_SYSTEM_PREFERRED_DEVICE_FOR_VOLUME,
    COMMAND_START_VOICE_BROADCAST,
};

class IStandardAudioPolicyManagerListener : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IStandardAudioPolicyManagerListener");

    virtual ErrCode OnInterrupt(
        const InterruptEventInternal& interruptEvent) = 0;

    virtual ErrCode OnRouteUpdate(
        uint32_t routeFlag,
        const std::string& networkId) = 0;

    virtual ErrCode OnAvailableDeviceChange(
        uint32_t usage,
        const DeviceChangeAction& deviceChangeAction) = 0;

    virtual ErrCode OnQueryClientType(
        const std::string& bundleName,
        uint32_t uid,
        bool& ret) = 0;

    virtual ErrCode OnCheckClientInfo(
        const std::string& bundleName,
        int32_t& uid,
        int32_t pid,
        bool& ret) = 0;

    virtual ErrCode OnCheckMediaControllerBundle(
        const std::string& bundleName,
        bool& ret) = 0;

    virtual ErrCode OnQueryIsForceGetZoneDevice(
        const std::string& bundleName,
        bool& ret) = 0;

    virtual ErrCode OnCheckVKBInfo(
        const std::string& bundleName,
        bool& isValid) = 0;

    virtual ErrCode OnQueryAllowedPlayback(
        int32_t uid,
        int32_t pid,
        bool& ret) = 0;

    virtual ErrCode OnBackgroundMute(
        int32_t uid) = 0;

    virtual ErrCode OnQueryBundleNameIsInList(
        const std::string& bundleName,
        const std::string& listType,
        bool& ret) = 0;

    virtual ErrCode OnQueryDeviceVolumeBehavior(
        VolumeBehavior& volumeBehavior) = 0;

    virtual ErrCode OnQueryIsForceGetDevByVolumeType(
        const std::string& bundleName,
        bool& ret) = 0;

    virtual ErrCode OnQueryUseSystemPreferredDeviceForVolume(
        const std::string& bundleName,
        bool& ret) = 0;

    virtual ErrCode StartVoiceBroadcast(
        uint32_t sessionId,
        const std::string& cellularRecordPhoneNum) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_ISTANDARDAUDIOPOLICYMANAGERLISTENER_H

