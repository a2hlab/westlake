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

#ifndef OHOS_AUDIOSTANDARD_IAUDIOPOLICY_H
#define OHOS_AUDIOSTANDARD_IAUDIOPOLICY_H

#include <cstdint>
#include <map>
#include <set>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_debug_info.h"
#include "audio_device_descriptor.h"
#include "audio_device_info.h"
#include "audio_effect.h"
#include "audio_info.h"
#include "audio_interrupt_info.h"
#include "audio_stream_change_info.h"
#include "audio_stream_descriptor.h"
#include "audio_stream_info.h"
#include "audio_system_manager.h"
#include "audio_zone_info.h"
#include "hilog/log.h"
#include "microphone_descriptor.h"

using OHOS::AudioStandard::AudioRendererInfo;
using OHOS::AudioStandard::AudioCapturerInfo;
using OHOS::AudioStandard::AudioStreamInfo;
using OHOS::AudioStandard::AudioDeviceDescriptor;
using OHOS::AudioStandard::AudioRendererFilter;
using OHOS::AudioStandard::AudioCapturerFilter;
using OHOS::AudioStandard::AudioInterrupt;
using OHOS::AudioStandard::AudioStreamDescriptor;
using OHOS::AudioStandard::AudioStreamChangeInfo;
using OHOS::AudioStandard::AudioRendererChangeInfo;
using OHOS::AudioStandard::AudioCapturerChangeInfo;
using OHOS::AudioStandard::VolumeGroupInfo;
using OHOS::AudioStandard::SupportedEffectConfig;
using OHOS::AudioStandard::MicrophoneDescriptor;
using OHOS::AudioStandard::AudioSpatializationState;
using OHOS::AudioStandard::AudioSpatialDeviceState;
using OHOS::AudioStandard::AudioZoneContext;
using OHOS::AudioStandard::AudioZoneDescriptor;
using OHOS::AudioStandard::ConverterConfig;
using OHOS::AudioStandard::AudioStreamDeviceChangeReasonExt;
using OHOS::AudioStandard::InterruptEvent;
using OHOS::AudioStandard::AudioEffectPropertyArray;
using OHOS::AudioStandard::ToneInfo;
using OHOS::AudioStandard::AudioZoneStream;
using OHOS::AudioStandard::VolumeBehavior;
using OHOS::AudioStandard::AudioZoneMix;
using OHOS::AudioStandard::ActiveStreamVolumeInfo;
using OHOS::AudioStandard::AudioZoneVolumeConfig;
using OHOS::AudioStandard::AudioDebugInfo;
using OHOS::AudioStandard::AudioSessionDebugInfo;
using OHOS::AudioStandard::SystemVolumeFilter;
using OHOS::AudioStandard::SystemRecordControllerConfig;
using OHOS::AudioStandard::SystemRecordControllerChangeInfo;

namespace OHOS {
namespace AudioStandard {

enum class IAudioPolicyIpcCode {
    COMMAND_GET_MAX_VOLUME_LEVEL = 0,
    COMMAND_GET_MIN_VOLUME_LEVEL,
    COMMAND_SET_SYSTEM_VOLUME_LEVEL_LEGACY,
    COMMAND_SET_SYSTEM_VOLUME_LEVEL,
    COMMAND_SET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID,
    COMMAND_SET_APP_VOLUME_MUTED,
    COMMAND_SET_APP_RING_MUTED,
    COMMAND_SET_ADJUST_VOLUME_FOR_ZONE,
    COMMAND_IS_APP_VOLUME_MUTE,
    COMMAND_SET_SELF_APP_VOLUME_LEVEL,
    COMMAND_SET_SYSTEM_VOLUME_LEVEL_WITH_DEVICE,
    COMMAND_GET_SYSTEM_VOLUME_LEVEL,
    COMMAND_GET_SYSTEM_APP_VOLUME_PERCENTAGE_FOR_UID,
    COMMAND_GET_SELF_APP_VOLUME_LEVEL,
    COMMAND_SET_STREAM_MUTE_LEGACY,
    COMMAND_SET_STREAM_MUTE,
    COMMAND_GET_STREAM_MUTE,
    COMMAND_IS_STREAM_ACTIVE,
    COMMAND_IS_STREAM_ACTIVE_BY_STREAM_USAGE,
    COMMAND_SET_DEVICE_ACTIVE,
    COMMAND_IS_DEVICE_ACTIVE,
    COMMAND_GET_ACTIVE_OUTPUT_DEVICE,
    COMMAND_GET_ACTIVE_INPUT_DEVICE,
    COMMAND_SET_RINGER_MODE_LEGACY,
    COMMAND_SET_RINGER_MODE,
    COMMAND_GET_RINGER_MODE,
    COMMAND_SET_AUDIO_SCENE,
    COMMAND_GET_AUDIO_SCENE,
    COMMAND_SET_MICROPHONE_MUTE,
    COMMAND_SET_MICROPHONE_MUTE_AUDIO_CONFIG,
    COMMAND_IS_MICROPHONE_MUTE_LEGACY,
    COMMAND_IS_MICROPHONE_MUTE,
    COMMAND_SET_AUDIO_INTERRUPT_CALLBACK,
    COMMAND_UNSET_AUDIO_INTERRUPT_CALLBACK,
    COMMAND_SET_AUDIO_ROUTE_CALLBACK,
    COMMAND_UNSET_AUDIO_ROUTE_CALLBACK,
    COMMAND_SET_QUERY_CLIENT_TYPE_CALLBACK,
    COMMAND_SET_AUDIO_CLIENT_INFO_MGR_CALLBACK,
    COMMAND_SET_AUDIO_V_K_B_INFO_MGR_CALLBACK,
    COMMAND_CHECK_V_K_B_INFO,
    COMMAND_SET_QUERY_BUNDLE_NAME_LIST_CALLBACK,
    COMMAND_ACTIVATE_AUDIO_INTERRUPT,
    COMMAND_DEACTIVATE_AUDIO_INTERRUPT,
    COMMAND_SET_AUDIO_MANAGER_INTERRUPT_CALLBACK,
    COMMAND_UNSET_AUDIO_MANAGER_INTERRUPT_CALLBACK,
    COMMAND_REQUEST_AUDIO_FOCUS,
    COMMAND_ABANDON_AUDIO_FOCUS,
    COMMAND_GET_STREAM_IN_FOCUS,
    COMMAND_GET_SESSION_INFO_IN_FOCUS,
    COMMAND_GET_DEVICES,
    COMMAND_IS_ENHANCED_ROUTING_SUPPORTED,
    COMMAND_SELECT_OUTPUT_DEVICE,
    COMMAND_GET_SELECTED_DEVICE_INFO,
    COMMAND_SELECT_INPUT_DEVICE,
    COMMAND_CREATE_RENDERER_CLIENT,
    COMMAND_CREATE_CAPTURER_CLIENT,
    COMMAND_REGISTER_TRACKER,
    COMMAND_UPDATE_TRACKER,
    COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS,
    COMMAND_GET_CURRENT_CAPTURER_CHANGE_INFOS,
    COMMAND_SET_LOW_POWER_VOLUME,
    COMMAND_GET_LOW_POWER_VOLUME,
    COMMAND_UPDATE_STREAM_STATE,
    COMMAND_GET_SINGLE_STREAM_VOLUME,
    COMMAND_GET_VOLUME_GROUP_INFOS,
    COMMAND_GET_NETWORK_ID_BY_GROUP_ID,
    COMMAND_GET_TONE_CONFIG,
    COMMAND_GET_SUPPORTED_TONES,
    COMMAND_GET_PREFERRED_OUTPUT_DEVICE_DESCRIPTORS,
    COMMAND_GET_PREFERRED_INPUT_DEVICE_DESCRIPTORS,
    COMMAND_SET_CLIENT_CALLBACKS_ENABLE,
    COMMAND_GET_AUDIO_FOCUS_INFO_LIST,
    COMMAND_SET_SYSTEM_SOUND_URI,
    COMMAND_GET_SYSTEM_SOUND_URI,
    COMMAND_GET_SYSTEM_SOUND_PATH,
    COMMAND_GET_MIN_STREAM_VOLUME,
    COMMAND_GET_MAX_STREAM_VOLUME,
    COMMAND_GET_MAX_RENDERER_INSTANCES,
    COMMAND_IS_VOLUME_UNADJUSTABLE,
    COMMAND_ADJUST_VOLUME_BY_STEP,
    COMMAND_ADJUST_SYSTEM_VOLUME_BY_STEP,
    COMMAND_GET_SYSTEM_VOLUME_IN_DB,
    COMMAND_QUERY_EFFECT_SCENE_MODE,
    COMMAND_GET_HARDWARE_OUTPUT_SAMPLING_RATE,
    COMMAND_GET_AUDIO_CAPTURER_MICROPHONE_DESCRIPTORS,
    COMMAND_GET_AVAILABLE_MICROPHONES,
    COMMAND_SET_DEVICE_ABS_VOLUME_SUPPORTED,
    COMMAND_IS_ABS_VOLUME_SCENE,
    COMMAND_SET_A2DP_DEVICE_VOLUME,
    COMMAND_SET_NEARLINK_DEVICE_VOLUME,
    COMMAND_GET_AVAILABLE_DEVICES,
    COMMAND_SET_AVAILABLE_DEVICE_CHANGE_CALLBACK,
    COMMAND_UNSET_AVAILABLE_DEVICE_CHANGE_CALLBACK,
    COMMAND_IS_SPATIALIZATION_ENABLED,
    COMMAND_IS_SPATIALIZATION_ENABLED_IN_STRING_OUT_BOOLEAN,
    COMMAND_SET_SPATIALIZATION_ENABLED,
    COMMAND_SET_SPATIALIZATION_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN,
    COMMAND_IS_HEAD_TRACKING_ENABLED,
    COMMAND_IS_HEAD_TRACKING_ENABLED_IN_STRING_OUT_BOOLEAN,
    COMMAND_SET_HEAD_TRACKING_ENABLED,
    COMMAND_SET_HEAD_TRACKING_ENABLED_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR_IN_BOOLEAN,
    COMMAND_GET_SPATIALIZATION_STATE,
    COMMAND_IS_SPATIALIZATION_SUPPORTED,
    COMMAND_IS_SPATIALIZATION_SUPPORTED_FOR_DEVICE,
    COMMAND_IS_HEAD_TRACKING_SUPPORTED,
    COMMAND_IS_HEAD_TRACKING_SUPPORTED_FOR_DEVICE,
    COMMAND_UPDATE_SPATIAL_DEVICE_STATE,
    COMMAND_REGISTER_SPATIALIZATION_STATE_EVENT_LISTENER,
    COMMAND_CONFIG_DISTRIBUTED_ROUTING_ROLE,
    COMMAND_SET_DISTRIBUTED_ROUTING_ROLE_CALLBACK,
    COMMAND_UNSET_DISTRIBUTED_ROUTING_ROLE_CALLBACK,
    COMMAND_UNREGISTER_SPATIALIZATION_STATE_EVENT_LISTENER,
    COMMAND_REGISTER_POLICY_CALLBACK_CLIENT,
    COMMAND_REGISTER_AUDIO_ZONE_CLIENT,
    COMMAND_CREATE_AUDIO_ZONE,
    COMMAND_RELEASE_AUDIO_ZONE,
    COMMAND_GET_ALL_AUDIO_ZONE,
    COMMAND_GET_AUDIO_ZONE,
    COMMAND_BIND_DEVICE_TO_AUDIO_ZONE,
    COMMAND_UN_BIND_DEVICE_TO_AUDIO_ZONE,
    COMMAND_ENABLE_AUDIO_ZONE_REPORT,
    COMMAND_ENABLE_AUDIO_ZONE_CHANGE_REPORT,
    COMMAND_ADD_UID_TO_AUDIO_ZONE,
    COMMAND_REMOVE_UID_FROM_AUDIO_ZONE,
    COMMAND_ADD_STREAM_TO_AUDIO_ZONE,
    COMMAND_REMOVE_STREAM_FROM_AUDIO_ZONE,
    COMMAND_SET_ZONE_DEVICE_VISIBLE,
    COMMAND_ENABLE_SYSTEM_VOLUME_PROXY,
    COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE,
    COMMAND_GET_AUDIO_INTERRUPT_FOR_ZONE_IN_INT_IN_STRING_OUT_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT,
    COMMAND_ENABLE_AUDIO_ZONE_INTERRUPT_REPORT,
    COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE,
    COMMAND_INJECT_INTERRUPT_TO_AUDIO_ZONE_IN_INT_IN_STRING_IN_LIST_ORDEREDMAP_AUDIO_INTERRUPT_AUDIOINTERRUPT_INT,
    COMMAND_SET_CALL_DEVICE_ACTIVE,
    COMMAND_GET_CONVERTER_CONFIG,
    COMMAND_GET_ACTIVE_BLUETOOTH_DEVICE,
    COMMAND_IS_HIGH_RESOLUTION_EXIST,
    COMMAND_SET_HIGH_RESOLUTION_EXIST,
    COMMAND_GET_SPATIALIZATION_SCENE_TYPE,
    COMMAND_SET_SPATIALIZATION_SCENE_TYPE,
    COMMAND_GET_MAX_AMPLITUDE,
    COMMAND_IS_HEAD_TRACKING_DATA_REQUESTED,
    COMMAND_SET_AUDIO_DEVICE_REFINER_CALLBACK,
    COMMAND_UNSET_AUDIO_DEVICE_REFINER_CALLBACK,
    COMMAND_TRIGGER_FETCH_DEVICE,
    COMMAND_DISABLE_SAFE_MEDIA_VOLUME,
    COMMAND_GET_DEVICES_INNER,
    COMMAND_SET_MICROPHONE_MUTE_PERSISTENT,
    COMMAND_GET_PERSISTENT_MIC_MUTE_STATE,
    COMMAND_GET_SUPPORTED_AUDIO_EFFECT_PROPERTY,
    COMMAND_GET_AUDIO_EFFECT_PROPERTY,
    COMMAND_SET_AUDIO_EFFECT_PROPERTY,
    COMMAND_INJECT_INTERRUPTION,
    COMMAND_ACTIVATE_AUDIO_SESSION,
    COMMAND_DEACTIVATE_AUDIO_SESSION,
    COMMAND_IS_AUDIO_SESSION_ACTIVATED,
    COMMAND_SET_INPUT_DEVICE,
    COMMAND_SET_SPLIT_MODE_READY,
    COMMAND_LOAD_SPLIT_MODULE,
    COMMAND_GET_SYSTEM_ACTIVE_VOLUME_TYPE,
    COMMAND_GET_OUTPUT_DEVICE,
    COMMAND_GET_INPUT_DEVICE,
    COMMAND_SET_AUDIO_DEVICE_ANAHS_CALLBACK,
    COMMAND_UNSET_AUDIO_DEVICE_ANAHS_CALLBACK,
    COMMAND_IS_ALLOWED_PLAYBACK,
    COMMAND_SET_VOICE_RINGTONE_MUTE,
    COMMAND_SET_CALLBACK_RENDERER_INFO,
    COMMAND_SET_CALLBACK_CAPTURER_INFO,
    COMMAND_GET_STREAM_IN_FOCUS_BY_UID,
    COMMAND_SET_PREFERRED_DEVICE,
    COMMAND_SET_DEVICE_VOLUME_BEHAVIOR,
    COMMAND_SET_VIRTUAL_CALL,
    COMMAND_SET_DEVICE_CONNECTION_STATUS,
    COMMAND_EXCLUDE_OUTPUT_DEVICES,
    COMMAND_UNEXCLUDE_OUTPUT_DEVICES,
    COMMAND_GET_EXCLUDED_DEVICES,
    COMMAND_IS_SPATIALIZATION_ENABLED_FOR_CURRENT_DEVICE,
    COMMAND_SET_QUERY_ALLOWED_PLAYBACK_CALLBACK,
    COMMAND_ACTIVATE_PREEMPT_MODE,
    COMMAND_DEACTIVATE_PREEMPT_MODE,
    COMMAND_IS_FAST_PLAYBACK_SUPPORTED,
    COMMAND_IS_FAST_RECORDING_SUPPORTED,
    COMMAND_IS_MULTICHANNEL_PLAYBACK_SUPPORTED,
    COMMAND_IS_DIRECT_PLAYBACK_SUPPORTED,
    COMMAND_IS_OFFLOAD_PLAYBACK_SUPPORTED,
    COMMAND_GET_DM_DEVICE_TYPE,
    COMMAND_GET_DIRECT_PLAYBACK_SUPPORT,
    COMMAND_NOTIFY_SESSION_STATE_CHANGE,
    COMMAND_NOTIFY_FREEZE_STATE_CHANGE,
    COMMAND_RESET_ALL_PROXY,
    COMMAND_NOTIFY_PROCESS_BACKGROUND_STATE,
    COMMAND_SET_BACKGROUND_MUTE_CALLBACK,
    COMMAND_IS_ACOUSTIC_ECHO_CANCELER_SUPPORTED,
    COMMAND_FORCE_STOP_AUDIO_STREAM,
    COMMAND_IS_CAPTURER_FOCUS_AVAILABLE,
    COMMAND_GET_MAX_VOLUME_LEVEL_BY_USAGE,
    COMMAND_GET_MIN_VOLUME_LEVEL_BY_USAGE,
    COMMAND_GET_VOLUME_LEVEL_BY_USAGE,
    COMMAND_GET_STREAM_MUTE_BY_USAGE,
    COMMAND_GET_VOLUME_IN_DB_BY_STREAM,
    COMMAND_GET_SUPPORTED_AUDIO_VOLUME_TYPES,
    COMMAND_GET_AUDIO_VOLUME_TYPE_BY_STREAM_USAGE,
    COMMAND_GET_STREAM_USAGES_BY_VOLUME_TYPE,
    COMMAND_SET_CALLBACK_STREAM_USAGE_INFO,
    COMMAND_UPDATE_DEVICE_INFO,
    COMMAND_SET_SLE_AUDIO_OPERATION_CALLBACK,
    COMMAND_SET_KARAOKE_PARAMETERS,
    COMMAND_SET_LOOPBACK_VOLUME,
    COMMAND_GET_LOOPBACK_VOLUME,
    COMMAND_IS_AUDIO_LOOPBACK_SUPPORTED,
    COMMAND_GET_LOOPBACK_SUPPORTED_DEVICE_PAIRS,
    COMMAND_GET_LOOPBACK_PREFERRED_DEVICE_PAIR,
    COMMAND_SET_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE,
    COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED,
    COMMAND_IS_COLLABORATIVE_PLAYBACK_SUPPORTED_FOR_DEVICE,
    COMMAND_IS_COLLABORATIVE_PLAYBACK_ENABLED_FOR_DEVICE,
    COMMAND_SET_AUDIO_SESSION_SCENE,
    COMMAND_GET_DEFAULT_OUTPUT_DEVICE,
    COMMAND_SET_DEFAULT_OUTPUT_DEVICE,
    COMMAND_FORCE_VOLUME_KEY_CONTROL_TYPE,
    COMMAND_SET_QUERY_DEVICE_VOLUME_BEHAVIOR_CALLBACK,
    COMMAND_GET_V_A_DEVICE_BROKER,
    COMMAND_GET_V_A_DEVICE_CONTROLLER,
    COMMAND_SET_APP_CONCURRENCY_MODE,
    COMMAND_SET_APP_SILENT_ON_DISPLAY,
    COMMAND_IS_INTELLIGENT_NOISE_REDUCTION_ENABLED_FOR_CURRENT_DEVICE,
    COMMAND_SET_SYSTEM_VOLUME_DEGREE,
    COMMAND_GET_SYSTEM_VOLUME_DEGREE,
    COMMAND_GET_MIN_VOLUME_DEGREE,
    COMMAND_SET_ANCO_SOURCE_OUTPUT_STREAM_MUTE,
    COMMAND_UPDATE_SAFE_VOLUME_BY_STR_MODE,
    COMMAND_SET_OFFLOAD_ALLOWED_FOR_UID,
    COMMAND_RECORD_BOOT_ANIMATION_CLIENT_STATE_TIME,
    COMMAND_GET_AUDIO_DEBUG_INFO,
    COMMAND_GET_AUDIO_ZONE_BY_NAME,
    COMMAND_ADD_STREAMS_TO_AUDIO_ZONE,
    COMMAND_REMOVE_STREAMS_FROM_AUDIO_ZONE,
    COMMAND_SELECT_INPUT_DEVICE_IN_SHARED_PTR_AUDIO_DEVICE_AUDIODEVICEDESCRIPTOR,
    COMMAND_GET_SELECTED_INPUT_DEVICE,
    COMMAND_CLEAR_SELECTED_INPUT_DEVICE,
    COMMAND_PREFER_BLUETOOTH_AND_NEARLINK_RECORD,
    COMMAND_GET_PREFER_BLUETOOTH_AND_NEARLINK_RECORD,
    COMMAND_RESTORE_OUTPUT_DEVICE,
    COMMAND_RELOAD_LOUD_VOLUME_MODE,
    COMMAND_IS_SUPPORT_INNER_CAPTURE_OFFLOAD,
    COMMAND_SELECT_PRIVATE_DEVICE,
    COMMAND_FORCE_SELECT_DEVICE,
    COMMAND_SET_ACTIVE_HFP_DEVICE,
    COMMAND_RESTORE_DISTRIBUTED_DEVICE_INFO,
    COMMAND_SET_SLE_VOICE_STATUS_FLAG,
    COMMAND_GET_VIRTUAL_CALL,
    COMMAND_ADD_UID_USAGES_TO_AUDIO_ZONE,
    COMMAND_REMOVE_UID_USAGES_FROM_AUDIO_ZONE,
    COMMAND_ENABLE_MUTE_SUGGESTION_WHEN_MIX_WITH_OTHERS,
    COMMAND_SET_AUDIO_SESSION_CAPTURER_MUTE_HINT,
    COMMAND_IS_OTHER_MEDIA_PLAYING,
    COMMAND_GET_AUDIO_SCENE_FROM_ALL_ZONES,
    COMMAND_UPDATE_CONTEXT_FOR_AUDIO_ZONE,
    COMMAND_SET_CUSTOM_AUDIO_MIX,
    COMMAND_NOTIFY_STREAM_SILENT_CHANGE,
    COMMAND_IS_ADAPTIVE_SPATIAL_RENDERING_ENABLED,
    COMMAND_SET_ADAPTIVE_SPATIAL_RENDERING_ENABLED,
    COMMAND_GET_CURRENT_SPATIAL_AUDIO_SOURCE_TYPE,
    COMMAND_SET_AUDIO_SESSION_BEHAVIOR,
    COMMAND_SET_DECLARED_DEVICE_TYPES,
    COMMAND_GET_ACTIVE_STREAMS_VOLUME_INFO,
    COMMAND_SET_AUDIO_ZONE_VOLUME_CONFIG,
    COMMAND_TRIGGER_AUDIO_ZONE_VOLUME_SYNC,
    COMMAND_SET_MEDIA_OUTPUT_DEVICE,
    COMMAND_SET_REGISTER_INTERRUPT_CALLBACK_FLAG,
    COMMAND_SET_REGISTER_STATE_CHANGE_CALLBACK_FLAG,
    COMMAND_GET_SESSION_DEBUG_INFO,
    COMMAND_GET_CURRENT_RENDERER_CHANGE_INFOS_FOR_ZONE,
    COMMAND_CREATE_LOOPBACK,
    COMMAND_DESTROY_LOOPBACK,
    COMMAND_GET_AUDIO_ZONE_FOR_APP,
    COMMAND_ADD_STREAM_ID_TO_AUDIO_ZONE,
    COMMAND_REMOVE_STREAM_ID_FROM_AUDIO_ZONE,
    COMMAND_IS_PERSONALIZED_SPATIALIZATION_SUPPORTED,
    COMMAND_IS_PERSONALIZED_SPATIALIZATION_ENABLED,
    COMMAND_SET_PERSONALIZED_SPATIALIZATION_ENABLED,
    COMMAND_DOWNLOAD_PERSONALIZED_H_R_T_F,
    COMMAND_IS_AUDIO_SEPARATION_EFFECT_SUPPORTED,
    COMMAND_SET_AUDIO_SEPARATION_EFFECT_ENABLED,
    COMMAND_SET_AUDIO_SEPARATION_EFFECT_VOLUME,
    COMMAND_SET_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO,
    COMMAND_REMOVE_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO,
    COMMAND_REMOVE_ALL_SYSTEM_VOLUME_CHANGE_CALLBACK_INFO,
    COMMAND_PAUSE_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE,
    COMMAND_RESUME_AUDIO_FOCUS_FOR_EXT_AUDIO_ZONE,
    COMMAND_ENABLE_SYSTEM_RECORD_CONTROLLER,
    COMMAND_GET_SYSTEM_VOLUME_DEGREE_WITH_DEVICE,
    COMMAND_SKIP_DEVICE_TYPES,
    COMMAND_SET_VOIP_RENDERER_MUTE,
    COMMAND_SET_VOIP_CAPTURER_MUTE,
};

class IAudioPolicy : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IAudioPolicy");

    virtual ErrCode GetMaxVolumeLevel(
        int32_t volumeType,
        int32_t& volumeLevel,
        int32_t deviceType) = 0;

    virtual ErrCode GetMinVolumeLevel(
        int32_t volumeType,
        int32_t& volumeLevel,
        int32_t deviceType) = 0;

    virtual ErrCode SetSystemVolumeLevelLegacy(
        int32_t streamTypeIn,
        int32_t volumeLevel) = 0;

    virtual ErrCode SetSystemVolumeLevel(
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t volumeFlag,
        int32_t uid) = 0;

    virtual ErrCode SetSystemAppVolumePercentageForUid(
        int32_t appUid,
        int32_t volumePercentage) = 0;

    virtual ErrCode SetAppVolumeMuted(
        int32_t appUid,
        bool muted,
        int32_t volumeFlag) = 0;

    virtual ErrCode SetAppRingMuted(
        int32_t appUid,
        bool muted) = 0;

    virtual ErrCode SetAdjustVolumeForZone(
        int32_t zoneId) = 0;

    virtual ErrCode IsAppVolumeMute(
        int32_t appUid,
        bool muted,
        bool& isMute) = 0;

    virtual ErrCode SetSelfAppVolumeLevel(
        int32_t volumeLevel,
        int32_t volumeFlag) = 0;

    virtual ErrCode SetSystemVolumeLevelWithDevice(
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t deviceType,
        int32_t volumeFlag) = 0;

    virtual ErrCode GetSystemVolumeLevel(
        int32_t volumeType,
        int32_t uid,
        int32_t& volumeLevel) = 0;

    virtual ErrCode GetSystemAppVolumePercentageForUid(
        int32_t appUid,
        int32_t& volumePercentage) = 0;

    virtual ErrCode GetSelfAppVolumeLevel(
        int32_t& volumeLevel) = 0;

    virtual ErrCode SetStreamMuteLegacy(
        int32_t volumeType,
        bool mute,
        int32_t deviceType) = 0;

    virtual ErrCode SetStreamMute(
        int32_t volumeType,
        bool mute,
        int32_t deviceType,
        int32_t volumeFlag) = 0;

    virtual ErrCode GetStreamMute(
        int32_t volumeType,
        bool& retMute) = 0;

    virtual ErrCode IsStreamActive(
        int32_t volumeType,
        bool& retActive) = 0;

    virtual ErrCode IsStreamActiveByStreamUsage(
        int32_t streamUsage,
        bool& active) = 0;

    virtual ErrCode SetDeviceActive(
        int32_t deviceType,
        bool active,
        int32_t uid) = 0;

    virtual ErrCode IsDeviceActive(
        int32_t deviceType,
        bool& retActive) = 0;

    virtual ErrCode GetActiveOutputDevice(
        int32_t& retDeviceType) = 0;

    virtual ErrCode GetActiveInputDevice(
        int32_t& deviceType) = 0;

    virtual ErrCode SetRingerModeLegacy(
        int32_t ringMode) = 0;

    virtual ErrCode SetRingerMode(
        int32_t ringMode) = 0;

    virtual ErrCode GetRingerMode(
        int32_t& retRingMode) = 0;

    virtual ErrCode SetAudioScene(
        int32_t scene) = 0;

    virtual ErrCode GetAudioScene(
        int32_t& retScene) = 0;

    virtual ErrCode SetMicrophoneMute(
        bool isMute) = 0;

    virtual ErrCode SetMicrophoneMuteAudioConfig(
        bool isMute) = 0;

    virtual ErrCode IsMicrophoneMuteLegacy(
        bool& retIsMute) = 0;

    virtual ErrCode IsMicrophoneMute(
        bool& retIsMute) = 0;

    virtual ErrCode SetAudioInterruptCallback(
        uint32_t sessionID,
        const sptr<IRemoteObject>& object,
        uint32_t clientUid,
        int32_t zoneId) = 0;

    virtual ErrCode UnsetAudioInterruptCallback(
        uint32_t sessionID,
        int32_t zoneID) = 0;

    virtual ErrCode SetAudioRouteCallback(
        uint32_t sessionID,
        const sptr<IRemoteObject>& object,
        uint32_t clientUid) = 0;

    virtual ErrCode UnsetAudioRouteCallback(
        uint32_t sessionID) = 0;

    virtual ErrCode SetQueryClientTypeCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode SetAudioClientInfoMgrCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode SetAudioVKBInfoMgrCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode CheckVKBInfo(
        const std::string& bundleName,
        bool& isValid) = 0;

    virtual ErrCode SetQueryBundleNameListCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode ActivateAudioInterrupt(
        const AudioInterrupt& audioInterrupt,
        int32_t zoneID,
        bool isUpdatedAudioStrategy) = 0;

    virtual ErrCode DeactivateAudioInterrupt(
        const AudioInterrupt& audioInterrupt,
        int32_t zoneId,
        bool isRemoveFocusHis) = 0;

    virtual ErrCode SetAudioManagerInterruptCallback(
        int32_t clientId,
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UnsetAudioManagerInterruptCallback(
        int32_t clientId) = 0;

    virtual ErrCode RequestAudioFocus(
        int32_t clientId,
        const AudioInterrupt& audioInterrupt) = 0;

    virtual ErrCode AbandonAudioFocus(
        int32_t clientId,
        const AudioInterrupt& audioInterrupt) = 0;

    virtual ErrCode GetStreamInFocus(
        int32_t zoneId,
        int32_t& retStreamType) = 0;

    virtual ErrCode GetSessionInfoInFocus(
        AudioInterrupt& audioInterrupt,
        int32_t zoneId) = 0;

    virtual ErrCode GetDevices(
        int32_t deviceFlag,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) = 0;

    virtual ErrCode IsEnhancedRoutingSupported(
        bool& ret) = 0;

    virtual ErrCode SelectOutputDevice(
        const sptr<AudioRendererFilter>& audioRendererFilter,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors,
        int32_t audioDeviceSelectMode) = 0;

    virtual ErrCode GetSelectedDeviceInfo(
        int32_t uid,
        int32_t pid,
        int32_t streamType,
        std::string& retStr) = 0;

    virtual ErrCode SelectInputDevice(
        const sptr<AudioCapturerFilter>& audioCapturerFilter,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors) = 0;

    virtual ErrCode CreateRendererClient(
        std::shared_ptr<AudioStreamDescriptor>& streamDesc,
        uint32_t& flag,
        uint32_t& sessionId,
        std::string& networkId) = 0;

    virtual ErrCode CreateCapturerClient(
        const std::shared_ptr<AudioStreamDescriptor>& streamDesc,
        uint32_t& flag,
        uint32_t& sessionId) = 0;

    virtual ErrCode RegisterTracker(
        int32_t mode,
        const AudioStreamChangeInfo& streamChangeInfo,
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UpdateTracker(
        int32_t mode,
        const AudioStreamChangeInfo& streamChangeInfo) = 0;

    virtual ErrCode GetCurrentRendererChangeInfos(
        std::vector<std::shared_ptr<AudioRendererChangeInfo>>& audioRendererChangeInfos) = 0;

    virtual ErrCode GetCurrentCapturerChangeInfos(
        std::vector<std::shared_ptr<AudioCapturerChangeInfo>>& audioCapturerChangeInfos) = 0;

    virtual ErrCode SetLowPowerVolume(
        int32_t streamId,
        float volume) = 0;

    virtual ErrCode GetLowPowerVolume(
        int32_t streamId,
        float& retVolume) = 0;

    virtual ErrCode UpdateStreamState(
        int32_t clientUid,
        int32_t streamSetState,
        int32_t streamUsage) = 0;

    virtual ErrCode GetSingleStreamVolume(
        int32_t streamId,
        float& retVolume) = 0;

    virtual ErrCode GetVolumeGroupInfos(
        const std::string& networkId,
        std::vector<sptr<VolumeGroupInfo>>& infos) = 0;

    virtual ErrCode GetNetworkIdByGroupId(
        int32_t groupId,
        std::string& networkId) = 0;

    virtual ErrCode GetToneConfig(
        int32_t ltonetype,
        const std::string& countryCode,
        std::shared_ptr<ToneInfo>& config) = 0;

    virtual ErrCode GetSupportedTones(
        const std::string& countryCode,
        std::vector<int32_t>& tones) = 0;

    virtual ErrCode GetPreferredOutputDeviceDescriptors(
        const AudioRendererInfo& rendererInfo,
        bool forceNoBTPermission,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList) = 0;

    virtual ErrCode GetPreferredInputDeviceDescriptors(
        const AudioCapturerInfo& captureInfo,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList) = 0;

    virtual ErrCode SetClientCallbacksEnable(
        int32_t callbackchange,
        bool enable) = 0;

    virtual ErrCode GetAudioFocusInfoList(
        std::vector<std::map<AudioInterrupt, int32_t>>& focusInfoList,
        int32_t zoneId) = 0;

    virtual ErrCode SetSystemSoundUri(
        const std::string& key,
        const std::string& uri) = 0;

    virtual ErrCode GetSystemSoundUri(
        const std::string& key,
        std::string& retUri) = 0;

    virtual ErrCode GetSystemSoundPath(
        int32_t systemSoundType,
        std::string& retUri) = 0;

    virtual ErrCode GetMinStreamVolume(
        float& retVolume) = 0;

    virtual ErrCode GetMaxStreamVolume(
        float& retVolume) = 0;

    virtual ErrCode GetMaxRendererInstances(
        int32_t& ret) = 0;

    virtual ErrCode IsVolumeUnadjustable(
        bool& retIsUnadjustable) = 0;

    virtual ErrCode AdjustVolumeByStep(
        int32_t adjustType) = 0;

    virtual ErrCode AdjustSystemVolumeByStep(
        int32_t volumeType,
        int32_t adjustType) = 0;

    virtual ErrCode GetSystemVolumeInDb(
        int32_t volumeType,
        int32_t volumeLevel,
        int32_t deviceType,
        float& retVolume) = 0;

    virtual ErrCode QueryEffectSceneMode(
        SupportedEffectConfig& supportedEffectConfig) = 0;

    virtual ErrCode GetHardwareOutputSamplingRate(
        const std::shared_ptr<AudioDeviceDescriptor>& desc,
        int32_t& ret) = 0;

    virtual ErrCode GetAudioCapturerMicrophoneDescriptors(
        int32_t sessionId,
        std::vector<sptr<MicrophoneDescriptor>>& retMicList) = 0;

    virtual ErrCode GetAvailableMicrophones(
        std::vector<sptr<MicrophoneDescriptor>>& retMicList) = 0;

    virtual ErrCode SetDeviceAbsVolumeSupported(
        const std::string& macAddress,
        bool support,
        int32_t volume) = 0;

    virtual ErrCode IsAbsVolumeScene(
        bool& retVolume) = 0;

    virtual ErrCode SetA2dpDeviceVolume(
        const std::string& macAddress,
        int32_t volume,
        bool updateUi) = 0;

    virtual ErrCode SetNearlinkDeviceVolume(
        const std::string& macAddress,
        int32_t volumeType,
        int32_t volume,
        bool updateUi) = 0;

    virtual ErrCode GetAvailableDevices(
        int32_t usage,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDeviceList) = 0;

    virtual ErrCode SetAvailableDeviceChangeCallback(
        int32_t clientId,
        int32_t usage,
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UnsetAvailableDeviceChangeCallback(
        int32_t clientId,
        int32_t usage) = 0;

    virtual ErrCode IsSpatializationEnabled(
        bool& ret) = 0;

    virtual ErrCode IsSpatializationEnabled(
        const std::string& address,
        bool& ret) = 0;

    virtual ErrCode SetSpatializationEnabled(
        bool enable) = 0;

    virtual ErrCode SetSpatializationEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) = 0;

    virtual ErrCode IsHeadTrackingEnabled(
        bool& ret) = 0;

    virtual ErrCode IsHeadTrackingEnabled(
        const std::string& address,
        bool& ret) = 0;

    virtual ErrCode SetHeadTrackingEnabled(
        bool enable) = 0;

    virtual ErrCode SetHeadTrackingEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) = 0;

    virtual ErrCode GetSpatializationState(
        int32_t streamUsage,
        AudioSpatializationState& retState) = 0;

    virtual ErrCode IsSpatializationSupported(
        bool& ret) = 0;

    virtual ErrCode IsSpatializationSupportedForDevice(
        const std::string& address,
        bool& ret) = 0;

    virtual ErrCode IsHeadTrackingSupported(
        bool& ret) = 0;

    virtual ErrCode IsHeadTrackingSupportedForDevice(
        const std::string& address,
        bool& ret) = 0;

    virtual ErrCode UpdateSpatialDeviceState(
        const AudioSpatialDeviceState& audioSpatialDeviceState) = 0;

    virtual ErrCode RegisterSpatializationStateEventListener(
        uint32_t sessionID,
        int32_t streamUsage,
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode ConfigDistributedRoutingRole(
        const std::shared_ptr<AudioDeviceDescriptor>& descriptor,
        int32_t type) = 0;

    virtual ErrCode SetDistributedRoutingRoleCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UnsetDistributedRoutingRoleCallback() = 0;

    virtual ErrCode UnregisterSpatializationStateEventListener(
        uint32_t sessionID) = 0;

    virtual ErrCode RegisterPolicyCallbackClient(
        const sptr<IRemoteObject>& object,
        int32_t zoneID) = 0;

    virtual ErrCode RegisterAudioZoneClient(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode CreateAudioZone(
        const std::string& name,
        const AudioZoneContext& context,
        int32_t& zoneId,
        int32_t clientPid) = 0;

    virtual ErrCode ReleaseAudioZone(
        int32_t zoneId) = 0;

    virtual ErrCode GetAllAudioZone(
        std::vector<std::shared_ptr<AudioZoneDescriptor>>& retZoneDesc) = 0;

    virtual ErrCode GetAudioZone(
        int32_t zoneId,
        std::shared_ptr<AudioZoneDescriptor>& desc) = 0;

    virtual ErrCode BindDeviceToAudioZone(
        int32_t zoneId,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& devices) = 0;

    virtual ErrCode UnBindDeviceToAudioZone(
        int32_t zoneId,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& devices) = 0;

    virtual ErrCode EnableAudioZoneReport(
        bool enable) = 0;

    virtual ErrCode EnableAudioZoneChangeReport(
        int32_t zoneId,
        bool enable) = 0;

    virtual ErrCode AddUidToAudioZone(
        int32_t zoneId,
        int32_t uid) = 0;

    virtual ErrCode RemoveUidFromAudioZone(
        int32_t zoneId,
        int32_t uid) = 0;

    virtual ErrCode AddStreamToAudioZone(
        int32_t zoneId,
        const AudioZoneStream& stream) = 0;

    virtual ErrCode RemoveStreamFromAudioZone(
        int32_t zoneId,
        const AudioZoneStream& stream) = 0;

    virtual ErrCode SetZoneDeviceVisible(
        bool visible) = 0;

    virtual ErrCode EnableSystemVolumeProxy(
        int32_t zoneId,
        int32_t deviceType,
        bool enable) = 0;

    virtual ErrCode GetAudioInterruptForZone(
        int32_t zoneId,
        std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) = 0;

    virtual ErrCode GetAudioInterruptForZone(
        int32_t zoneId,
        const std::string& deviceTag,
        std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) = 0;

    virtual ErrCode EnableAudioZoneInterruptReport(
        int32_t zoneId,
        const std::string& deviceTag,
        bool enable) = 0;

    virtual ErrCode InjectInterruptToAudioZone(
        int32_t zoneId,
        const std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) = 0;

    virtual ErrCode InjectInterruptToAudioZone(
        int32_t zoneId,
        const std::string& deviceTag,
        const std::vector<std::map<AudioInterrupt, int32_t>>& interrupts) = 0;

    virtual ErrCode SetCallDeviceActive(
        int32_t deviceType,
        bool active,
        const std::string& address,
        int32_t uid) = 0;

    virtual ErrCode GetConverterConfig(
        ConverterConfig& retCnf) = 0;

    virtual ErrCode GetActiveBluetoothDevice(
        std::shared_ptr<AudioDeviceDescriptor>& descs) = 0;

    virtual ErrCode IsHighResolutionExist(
        bool& ret) = 0;

    virtual ErrCode SetHighResolutionExist(
        bool highResExist) = 0;

    virtual ErrCode GetSpatializationSceneType(
        int32_t& type) = 0;

    virtual ErrCode SetSpatializationSceneType(
        int32_t spatializationSceneType) = 0;

    virtual ErrCode GetMaxAmplitude(
        int32_t deviceId,
        float& retMaxAmplitude) = 0;

    virtual ErrCode IsHeadTrackingDataRequested(
        const std::string& macAddress,
        bool& ret) = 0;

    virtual ErrCode SetAudioDeviceRefinerCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UnsetAudioDeviceRefinerCallback() = 0;

    virtual ErrCode TriggerFetchDevice(
        const AudioStreamDeviceChangeReasonExt& reason) = 0;

    virtual ErrCode DisableSafeMediaVolume() = 0;

    virtual ErrCode GetDevicesInner(
        int32_t deviceFlag,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) = 0;

    virtual ErrCode SetMicrophoneMutePersistent(
        bool isMute,
        int32_t type) = 0;

    virtual ErrCode GetPersistentMicMuteState(
        bool& retMuteState) = 0;

    virtual ErrCode GetSupportedAudioEffectProperty(
        AudioEffectPropertyArray& propertyArray) = 0;

    virtual ErrCode GetAudioEffectProperty(
        AudioEffectPropertyArray& propertyArray) = 0;

    virtual ErrCode SetAudioEffectProperty(
        const AudioEffectPropertyArray& propertyArray) = 0;

    virtual ErrCode InjectInterruption(
        const std::string& networkId,
        const InterruptEvent& event) = 0;

    virtual ErrCode ActivateAudioSession(
        int32_t strategy,
        bool stateChangeCallbackFlag) = 0;

    virtual ErrCode DeactivateAudioSession() = 0;

    virtual ErrCode IsAudioSessionActivated(
        bool& retIsActivated) = 0;

    virtual ErrCode SetInputDevice(
        int32_t deviceType,
        uint32_t session_ID,
        int32_t sourceType,
        bool isRunning) = 0;

    virtual ErrCode SetSplitModeReady() = 0;

    virtual ErrCode LoadSplitModule(
        const std::string& splitArgs,
        const std::string& networkId) = 0;

    virtual ErrCode GetSystemActiveVolumeType(
        int32_t clientUid,
        int32_t& audioStreamType) = 0;

    virtual ErrCode GetOutputDevice(
        const sptr<AudioRendererFilter>& audioRendererFilter,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) = 0;

    virtual ErrCode GetInputDevice(
        const sptr<AudioCapturerFilter>& audioCapturerFilter,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevicesList) = 0;

    virtual ErrCode SetAudioDeviceAnahsCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode UnsetAudioDeviceAnahsCallback() = 0;

    virtual ErrCode IsAllowedPlayback(
        int32_t uid,
        int32_t pid,
        uint32_t sessionId,
        int32_t streamUsage,
        bool& isAllowed,
        bool& silentControl) = 0;

    virtual ErrCode SetVoiceRingtoneMute(
        bool isMute) = 0;

    virtual ErrCode SetCallbackRendererInfo(
        const AudioRendererInfo& rendererInfo,
        int32_t uid) = 0;

    virtual ErrCode SetCallbackCapturerInfo(
        const AudioCapturerInfo& capturerInfo,
        int32_t uid) = 0;

    virtual ErrCode GetStreamInFocusByUid(
        int32_t uid,
        int32_t zoneId,
        int32_t& retStreamType) = 0;

    virtual ErrCode SetPreferredDevice(
        int32_t preferredType,
        const std::shared_ptr<AudioDeviceDescriptor>& desc,
        int32_t uid) = 0;

    virtual ErrCode SetDeviceVolumeBehavior(
        const std::string& networkId,
        int32_t deviceType,
        const VolumeBehavior& volumeBehavior) = 0;

    virtual ErrCode SetVirtualCall(
        bool isVirtual) = 0;

    virtual ErrCode SetDeviceConnectionStatus(
        const std::shared_ptr<AudioDeviceDescriptor>& desc,
        bool isConnected) = 0;

    virtual ErrCode ExcludeOutputDevices(
        int32_t audioDevUsage,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors) = 0;

    virtual ErrCode UnexcludeOutputDevices(
        int32_t audioDevUsage,
        const std::vector<std::shared_ptr<AudioDeviceDescriptor>>& audioDeviceDescriptors) = 0;

    virtual ErrCode GetExcludedDevices(
        int32_t audioDevUsage,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& retDevList) = 0;

    virtual ErrCode IsSpatializationEnabledForCurrentDevice(
        bool& ret) = 0;

    virtual ErrCode SetQueryAllowedPlaybackCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode ActivatePreemptMode() = 0;

    virtual ErrCode DeactivatePreemptMode() = 0;

    virtual ErrCode IsFastPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t usage,
        bool& retSupported) = 0;

    virtual ErrCode IsFastRecordingSupported(
        const AudioStreamInfo& streamInfo,
        int32_t source,
        bool& retSupported) = 0;

    virtual ErrCode IsMultichannelPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        bool& retSupported) = 0;

    virtual ErrCode IsDirectPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        bool& retSupported) = 0;

    virtual ErrCode IsOffloadPlaybackSupported(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        bool& retSupported) = 0;

    virtual ErrCode GetDmDeviceType(
        uint16_t& retDeviceType) = 0;

    virtual ErrCode GetDirectPlaybackSupport(
        const AudioStreamInfo& streamInfo,
        int32_t streamUsage,
        int32_t& retMode) = 0;

    virtual ErrCode NotifySessionStateChange(
        int32_t uid,
        int32_t pid,
        bool hasSession) = 0;

    virtual ErrCode NotifyFreezeStateChange(
        const std::set<int32_t>& pidList,
        bool isFreeze) = 0;

    virtual ErrCode ResetAllProxy() = 0;

    virtual ErrCode NotifyProcessBackgroundState(
        int32_t uid,
        int32_t pid) = 0;

    virtual ErrCode SetBackgroundMuteCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode IsAcousticEchoCancelerSupported(
        int32_t sourceType,
        bool& ret) = 0;

    virtual ErrCode ForceStopAudioStream(
        int32_t audioType) = 0;

    virtual ErrCode IsCapturerFocusAvailable(
        const AudioCapturerInfo& capturerInfo,
        bool& ret) = 0;

    virtual ErrCode GetMaxVolumeLevelByUsage(
        int32_t streamUsage,
        int32_t& retMaxVolumeLevel) = 0;

    virtual ErrCode GetMinVolumeLevelByUsage(
        int32_t streamUsage,
        int32_t& retMinVolumeLevel) = 0;

    virtual ErrCode GetVolumeLevelByUsage(
        int32_t streamUsage,
        int32_t& retVolumeLevel) = 0;

    virtual ErrCode GetStreamMuteByUsage(
        int32_t streamUsage,
        bool& isMute) = 0;

    virtual ErrCode GetVolumeInDbByStream(
        int32_t streamUsage,
        int32_t volumeLevel,
        int32_t deviceType,
        float& ret) = 0;

    virtual ErrCode GetSupportedAudioVolumeTypes(
        std::vector<int32_t>& ret) = 0;

    virtual ErrCode GetAudioVolumeTypeByStreamUsage(
        int32_t streamUsage,
        int32_t& volumeType) = 0;

    virtual ErrCode GetStreamUsagesByVolumeType(
        int32_t audioVolumeType,
        std::vector<int32_t>& ret) = 0;

    virtual ErrCode SetCallbackStreamUsageInfo(
        const std::set<int32_t>& streamUsages) = 0;

    virtual ErrCode UpdateDeviceInfo(
        const std::shared_ptr<AudioDeviceDescriptor>& deviceDesc,
        int32_t command) = 0;

    virtual ErrCode SetSleAudioOperationCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode SetKaraokeParameters(
        int32_t deviceType,
        int32_t paramType,
        int32_t value,
        bool& ret) = 0;

    virtual ErrCode SetLoopbackVolume(
        float volume,
        bool& ret) = 0;

    virtual ErrCode GetLoopbackVolume(
        float& volume,
        bool& ret) = 0;

    virtual ErrCode IsAudioLoopbackSupported(
        int32_t mode,
        int32_t deviceType,
        bool& isSupported) = 0;

    virtual ErrCode GetLoopbackSupportedDevicePairs(
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& inputDevices,
        std::vector<std::shared_ptr<AudioDeviceDescriptor>>& outputDevices,
        int32_t& ret) = 0;

    virtual ErrCode GetLoopbackPreferredDevicePair(
        std::shared_ptr<AudioDeviceDescriptor>& inputDevice,
        std::shared_ptr<AudioDeviceDescriptor>& outputDevice,
        int32_t& ret) = 0;

    virtual ErrCode SetCollaborativePlaybackEnabledForDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enabled) = 0;

    virtual ErrCode IsCollaborativePlaybackSupported(
        bool& ret) = 0;

    virtual ErrCode IsCollaborativePlaybackSupportedForDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool& isSupported) = 0;

    virtual ErrCode IsCollaborativePlaybackEnabledForDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool& enabled) = 0;

    virtual ErrCode SetAudioSessionScene(
        int32_t audioSessionScene) = 0;

    virtual ErrCode GetDefaultOutputDevice(
        int32_t& deviceType) = 0;

    virtual ErrCode SetDefaultOutputDevice(
        int32_t deviceType) = 0;

    virtual ErrCode ForceVolumeKeyControlType(
        int32_t volumeType,
        int32_t duration,
        int32_t& ret) = 0;

    virtual ErrCode SetQueryDeviceVolumeBehaviorCallback(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode GetVADeviceBroker(
        sptr<IRemoteObject>& client) = 0;

    virtual ErrCode GetVADeviceController(
        const std::string& macAddress,
        sptr<IRemoteObject>& controller) = 0;

    virtual ErrCode SetAppConcurrencyMode(
        int32_t appUid,
        int32_t mode) = 0;

    virtual ErrCode SetAppSilentOnDisplay(
        int32_t displayId) = 0;

    virtual ErrCode IsIntelligentNoiseReductionEnabledForCurrentDevice(
        int32_t sourceType,
        bool& ret) = 0;

    virtual ErrCode SetSystemVolumeDegree(
        int32_t volumeType,
        int32_t volumeDegree,
        int32_t volumeFlag,
        int32_t uid) = 0;

    virtual ErrCode GetSystemVolumeDegree(
        int32_t volumeType,
        int32_t uid,
        int32_t& volumeDegree) = 0;

    virtual ErrCode GetMinVolumeDegree(
        int32_t volumeType,
        int32_t deviceType,
        int32_t& volumeDegree) = 0;

    virtual ErrCode SetAncoSourceOutputStreamMute(
        int32_t uid,
        bool setMute) = 0;

    virtual ErrCode UpdateSafeVolumeByStrMode() = 0;

    virtual ErrCode SetOffloadAllowedForUid(
        uint32_t uid,
        bool allowed) = 0;

    virtual ErrCode RecordBootAnimationClientStateTime(
        const std::vector<int64_t>& info) = 0;

    virtual ErrCode GetAudioDebugInfo(
        uint32_t sessionId,
        std::shared_ptr<AudioDebugInfo>& audioDebugInfo) = 0;

    virtual ErrCode GetAudioZoneByName(
        const std::string& name,
        int32_t& zoneId) = 0;

    virtual ErrCode AddStreamsToAudioZone(
        int32_t zoneId,
        const std::vector<AudioZoneStream>& streams) = 0;

    virtual ErrCode RemoveStreamsFromAudioZone(
        int32_t zoneId,
        const std::vector<AudioZoneStream>& streams) = 0;

    virtual ErrCode SelectInputDevice(
        const std::shared_ptr<AudioDeviceDescriptor>& audioDeviceDescriptor) = 0;

    virtual ErrCode GetSelectedInputDevice(
        std::shared_ptr<AudioDeviceDescriptor>& audioDeviceDescriptor) = 0;

    virtual ErrCode ClearSelectedInputDevice() = 0;

    virtual ErrCode PreferBluetoothAndNearlinkRecord(
        uint32_t category) = 0;

    virtual ErrCode GetPreferBluetoothAndNearlinkRecord(
        uint32_t& category) = 0;

    virtual ErrCode RestoreOutputDevice(
        const sptr<AudioRendererFilter>& audioRendererFilter) = 0;

    virtual ErrCode ReloadLoudVolumeMode(
        int32_t streamInFocus,
        int32_t setVolMode,
        bool& ret) = 0;

    virtual ErrCode IsSupportInnerCaptureOffload(
        bool& ret) = 0;

    virtual ErrCode SelectPrivateDevice(
        int32_t devType,
        const std::string& macAddress) = 0;

    virtual ErrCode ForceSelectDevice(
        int32_t devType,
        const std::string& macAddress,
        const sptr<AudioRendererFilter>& filter) = 0;

    virtual ErrCode SetActiveHfpDevice(
        const std::string& macAddress) = 0;

    virtual ErrCode RestoreDistributedDeviceInfo() = 0;

    virtual ErrCode SetSleVoiceStatusFlag(
        bool isSleVoiceStatus) = 0;

    virtual ErrCode GetVirtualCall(
        bool& isVirtualCall) = 0;

    virtual ErrCode AddUidUsagesToAudioZone(
        int32_t zoneId,
        int32_t uid,
        const std::set<int32_t>& usages) = 0;

    virtual ErrCode RemoveUidUsagesFromAudioZone(
        int32_t zoneId,
        int32_t uid,
        const std::set<int32_t>& usages) = 0;

    virtual ErrCode EnableMuteSuggestionWhenMixWithOthers(
        bool enable) = 0;

    virtual ErrCode SetAudioSessionCapturerMuteHint(
        bool mute) = 0;

    virtual ErrCode IsOtherMediaPlaying(
        bool& retIsExistence) = 0;

    virtual ErrCode GetAudioSceneFromAllZones(
        int32_t& audioScene) = 0;

    virtual ErrCode UpdateContextForAudioZone(
        int32_t zoneId,
        const AudioZoneContext& context) = 0;

    virtual ErrCode SetCustomAudioMix(
        const std::string& zoneName,
        const std::vector<AudioZoneMix>& audioMixes) = 0;

    virtual ErrCode NotifyStreamSilentChange(
        int32_t clientPid,
        uint32_t streamId) = 0;

    virtual ErrCode IsAdaptiveSpatialRenderingEnabled(
        const std::string& address,
        bool& ret) = 0;

    virtual ErrCode SetAdaptiveSpatialRenderingEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) = 0;

    virtual ErrCode GetCurrentSpatialAudioSourceType(
        int32_t& ret) = 0;

    virtual ErrCode SetAudioSessionBehavior(
        uint32_t behavior) = 0;

    virtual ErrCode SetDeclaredDeviceTypes(
        const std::set<int32_t>& deviceTypes) = 0;

    virtual ErrCode GetActiveStreamsVolumeInfo(
        std::vector<ActiveStreamVolumeInfo>& ActiveStreamsVolumeInfo) = 0;

    virtual ErrCode SetAudioZoneVolumeConfig(
        const std::string& zoneName,
        const std::vector<AudioZoneVolumeConfig>& configs) = 0;

    virtual ErrCode TriggerAudioZoneVolumeSync() = 0;

    virtual ErrCode SetMediaOutputDevice(
        int32_t deviceType) = 0;

    virtual ErrCode SetRegisterInterruptCallbackFlag(
        uint32_t streamId,
        bool interruptCallbackFlag) = 0;

    virtual ErrCode SetRegisterStateChangeCallbackFlag(
        bool stateChangeCallbackFlag) = 0;

    virtual ErrCode GetSessionDebugInfo(
        std::shared_ptr<AudioSessionDebugInfo>& sessionDebugInfo) = 0;

    virtual ErrCode GetCurrentRendererChangeInfosForZone(
        int32_t zoneId,
        std::vector<std::shared_ptr<AudioRendererChangeInfo>>& infos) = 0;

    virtual ErrCode CreateLoopback(
        int32_t mode,
        int32_t type,
        const sptr<IRemoteObject>& cbObject,
        sptr<IRemoteObject>& loopback,
        int32_t& ret) = 0;

    virtual ErrCode DestroyLoopback(
        int32_t type,
        int32_t& ret) = 0;

    virtual ErrCode GetAudioZoneForApp(
        const std::vector<int32_t>& userIds,
        std::vector<int32_t>& retUserIds) = 0;

    virtual ErrCode AddStreamIdToAudioZone(
        int32_t zoneId,
        uint32_t streamId) = 0;

    virtual ErrCode RemoveStreamIdFromAudioZone(
        int32_t zoneId,
        uint32_t streamId) = 0;

    virtual ErrCode IsPersonalizedSpatializationSupported(
        bool& ret) = 0;

    virtual ErrCode IsPersonalizedSpatializationEnabled(
        const std::string& address,
        bool& ret) = 0;

    virtual ErrCode SetPersonalizedSpatializationEnabled(
        const std::shared_ptr<AudioDeviceDescriptor>& selectedAudioDevice,
        bool enable) = 0;

    virtual ErrCode DownloadPersonalizedHRTF(
        int fd,
        int64_t length) = 0;

    virtual ErrCode IsAudioSeparationEffectSupported(
        bool& ret) = 0;

    virtual ErrCode SetAudioSeparationEffectEnabled(
        bool enabled,
        int32_t uid,
        int64_t streamId) = 0;

    virtual ErrCode SetAudioSeparationEffectVolume(
        int32_t type,
        double volume) = 0;

    virtual ErrCode SetSystemVolumeChangeCallbackInfo(
        const SystemVolumeFilter& filter) = 0;

    virtual ErrCode RemoveSystemVolumeChangeCallbackInfo(
        const SystemVolumeFilter& filter) = 0;

    virtual ErrCode RemoveAllSystemVolumeChangeCallbackInfo() = 0;

    virtual ErrCode PauseAudioFocusForExtAudioZone() = 0;

    virtual ErrCode ResumeAudioFocusForExtAudioZone() = 0;

    virtual ErrCode EnableSystemRecordController(
        bool show,
        const SystemRecordControllerConfig& config) = 0;

    virtual ErrCode GetSystemVolumeDegreeWithDevice(
        int32_t volumeType,
        int32_t deviceType,
        const std::string& networkId,
        int32_t& volumeDegree) = 0;

    virtual ErrCode SkipDeviceTypes(
        bool skipped,
        const std::vector<int32_t>& deviceTypes) = 0;

    virtual ErrCode SetVoipRendererMute(
        int32_t appUid,
        int64_t streamId,
        bool muted,
        const sptr<IRemoteObject>& callerObj) = 0;

    virtual ErrCode SetVoipCapturerMute(
        int32_t appUid,
        int64_t streamId,
        bool muted,
        const sptr<IRemoteObject>& callerObj) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IAUDIOPOLICY_H

