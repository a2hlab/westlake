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

#ifndef OHOS_CAMERASTANDARD_ICAMERASERVICE_H
#define OHOS_CAMERASTANDARD_ICAMERASERVICE_H

#include <cstdint>
#include <set>
#include <unordered_map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_metadata_info.h"
#include "camera_types.h"
#include "ibuffer_producer.h"
#include "icamera_broker.h"
#include "icamera_device_service.h"
#include "icamera_mute_service_callback.h"
#include "icamera_service_callback.h"
#include "icamera_shared_service_callback.h"
#include "icamera_spectrum_info_callback.h"
#include "icamera_switch_session.h"
#include "icapture_session.h"
#include "icontrol_center_status_callback.h"
#include "ideferred_photo_processing_session.h"
#include "ideferred_photo_processing_session_callback.h"
#include "ideferred_video_processing_session.h"
#include "ideferred_video_processing_session_callback.h"
#include "ifold_service_callback.h"
#include "imech_session.h"
#include "imovie_file_output.h"
#include "istream_capture.h"
#include "istream_depth_data.h"
#include "istream_metadata.h"
#include "istream_repeat.h"
#include "itorch_service_callback.h"

using OHOS::Camera::CameraMetadata;
using OHOS::IBufferProducer;
using OHOS::CameraStandard::ICameraBroker;
using OHOS::CameraStandard::DeferredProcessing::IDeferredPhotoProcessingSession;
using OHOS::CameraStandard::DeferredProcessing::IDeferredVideoProcessingSession;
using OHOS::CameraStandard::DeferredProcessing::IDeferredVideoProcessingSessionCallback;
using OHOS::CameraStandard::DeferredProcessing::IDeferredPhotoProcessingSessionCallback;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class ICameraServiceIpcCode {
    COMMAND_CREATE_CAMERA_DEVICE = 0,
    COMMAND_SET_CAMERA_CALLBACK = 1,
    COMMAND_SET_MUTE_CALLBACK = 2,
    COMMAND_SET_TORCH_CALLBACK = 3,
    COMMAND_GET_CAMERAS = 4,
    COMMAND_CREATE_CAPTURE_SESSION = 5,
    COMMAND_CREATE_PHOTO_OUTPUT = 6,
    COMMAND_CREATE_PREVIEW_OUTPUT = 7,
    COMMAND_CREATE_DEFERRED_PREVIEW_OUTPUT = 8,
    COMMAND_CREATE_VIDEO_OUTPUT = 9,
    COMMAND_SET_LISTENER_OBJECT = 10,
    COMMAND_CREATE_METADATA_OUTPUT = 11,
    COMMAND_MUTE_CAMERA = 12,
    COMMAND_IS_CAMERA_MUTED = 13,
    COMMAND_IS_TORCH_SUPPORTED = 14,
    COMMAND_IS_CAMERA_MUTE_SUPPORTED = 15,
    COMMAND_PRELAUNCH_CAMERA = 16,
    COMMAND_RESET_RSS_PRIORITY = 17,
    COMMAND_SET_PRELAUNCH_CONFIG = 18,
    COMMAND_SET_TORCH_LEVEL = 19,
    COMMAND_PRE_SWITCH_CAMERA = 20,
    COMMAND_CREATE_DEFERRED_PHOTO_PROCESSING_SESSION = 21,
    COMMAND_GET_CAMERA_IDS = 22,
    COMMAND_GET_CAMERA_ABILITY = 23,
    COMMAND_DESTROY_STUB_OBJ = 24,
    COMMAND_MUTE_CAMERA_PERSIST = 25,
    COMMAND_PROXY_FOR_FREEZE = 26,
    COMMAND_RESET_ALL_FREEZE_STATUS = 27,
    COMMAND_GET_DM_DEVICE_INFO = 28,
    COMMAND_SET_FOLD_STATUS_CALLBACK = 29,
    COMMAND_GET_CAMERA_OUTPUT_STATUS = 30,
    COMMAND_CREATE_DEPTH_DATA_OUTPUT = 31,
    COMMAND_CREATE_DEFERRED_VIDEO_PROCESSING_SESSION = 32,
    COMMAND_REQUIRE_MEMORY_SIZE = 33,
    COMMAND_GET_IDFOR_CAMERA_CONCURRENT_TYPE = 34,
    COMMAND_GET_CONCURRENT_CAMERA_ABILITY = 35,
    COMMAND_GET_TORCH_STATUS = 36,
    COMMAND_UN_SET_CAMERA_CALLBACK = 37,
    COMMAND_UN_SET_MUTE_CALLBACK = 38,
    COMMAND_UN_SET_TORCH_CALLBACK = 39,
    COMMAND_UN_SET_FOLD_STATUS_CALLBACK = 40,
    COMMAND_CHECK_WHITE_LIST = 41,
    COMMAND_CLOSE_DELAYED = 42,
    COMMAND_CREATE_PHOTO_OUTPUT_IN_INT_IN_INT_IN_INT_OUT_ISTREAMCAPTURE = 43,
    COMMAND_CREATE_MOVIE_FILE_OUTPUT = 44,
    COMMAND_GET_CAMERA_STORAGE_SIZE = 45,
    COMMAND_CREATE_MECH_SESSION = 46,
    COMMAND_IS_MECH_SUPPORTED = 47,
    COMMAND_CREATE_MOVIE_FILE_OUTPUT_IN_IPCVIDEOPROFILE_OUT_IMOVIEFILEOUTPUT = 48,
    COMMAND_GET_VIDEO_SESSION_FOR_CONTROL_CENTER = 49,
    COMMAND_SET_CONTROL_CENTER_CALLBACK = 50,
    COMMAND_UN_SET_CONTROL_CENTER_STATUS_CALLBACK = 51,
    COMMAND_ENABLE_CONTROL_CENTER = 52,
    COMMAND_SET_CONTROL_CENTER_PRECONDITION = 53,
    COMMAND_SET_DEVICE_CONTROL_CENTER_ABILITY = 54,
    COMMAND_GET_CONTROL_CENTER_STATUS = 55,
    COMMAND_CHECK_CONTROL_CENTER_PERMISSION = 56,
    COMMAND_SET_USE_PHYSICAL_CAMERA_ORIENTATION = 57,
    COMMAND_CREATE_CAMERA_SWITCH_SESSION = 58,
    COMMAND_GET_DEVICE_CONTROL_CENTER_ABILITY = 60,
    COMMAND_IS_TORCH_LEVEL_CONTROL_SUPPORTED = 63,
    COMMAND_GET_ON_BOARD_DISPLAY_ID = 73,
    COMMAND_GET_APP_NATURAL_DIRECTION = 74,
    COMMAND_GET_LOGIC_CAMERA_CONFIG = 75,
    COMMAND_SET_PARAMETERS = 76,
    COMMAND_GET_PARAMETERS = 77,
    COMMAND_GET_SUPPORTED_KEYS = 78,
    COMMAND_GET_ACTIVE_PARAMETER = 79,
    COMMAND_SET_CAMERA_SHARED_STATUS_CALLBACK = 81,
    COMMAND_UN_SET_CAMERA_SHARED_STATUS_CALLBACK = 82,
    COMMAND_GET_NATURAL_DIRECTION_CORRECT = 83,
    COMMAND_ALLOW_OPEN_BY_O_H_SIDE = 101,
    COMMAND_NOTIFY_CAMERA_STATE = 102,
    COMMAND_SET_PEER_CALLBACK = 104,
    COMMAND_UNSET_PEER_CALLBACK = 105,
    COMMAND_PRELAUNCH_SCAN_CAMERA = 106,
    COMMAND_REQUIRE_MEMORY_SIZE_WITH_REASON = 107,
    COMMAND_GET_PHYSICAL_CAMERA_IDS = 108,
    COMMAND_SET_SPECTRUM_CALLBACK = 109,
    COMMAND_UNSET_SPECTRUM_CALLBACK = 110,
    COMMAND_GET_CAMERA_ID_BY_DIS_PLUGIN = 111,
};

class ICameraService : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.ICameraService");

    virtual ErrCode CreateCameraDevice(
        const std::string& cameraId,
        sptr<ICameraDeviceService>& device) = 0;

    virtual ErrCode SetCameraCallback(
        const sptr<ICameraServiceCallback>& callbackFunc,
        bool executeCallbackNow) = 0;

    virtual ErrCode SetMuteCallback(
        const sptr<ICameraMuteServiceCallback>& callbackFunc) = 0;

    virtual ErrCode SetTorchCallback(
        const sptr<ITorchServiceCallback>& callbackFunc) = 0;

    virtual ErrCode GetCameras(
        std::vector<std::string>& cameraIds,
        std::vector<std::shared_ptr<CameraMetadata>>& cameraAbilityList) = 0;

    virtual ErrCode CreateCaptureSession(
        sptr<ICaptureSession>& session,
        int32_t operationMode) = 0;

    virtual ErrCode CreatePhotoOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamCapture>& photoOutput) = 0;

    virtual ErrCode CreatePreviewOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& previewOutput) = 0;

    virtual ErrCode CreateDeferredPreviewOutput(
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& previewOutput) = 0;

    virtual ErrCode CreateVideoOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& videoOutput) = 0;

    virtual ErrCode SetListenerObject(
        const sptr<IRemoteObject>& object) = 0;

    virtual ErrCode CreateMetadataOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        const std::vector<int32_t>& metadataTypes,
        sptr<IStreamMetadata>& metadataOutput) = 0;

    virtual ErrCode MuteCamera(
        bool muteMode) = 0;

    virtual ErrCode IsCameraMuted(
        bool& muteMode) = 0;

    virtual ErrCode IsTorchSupported(
        bool& isTorchSupported) = 0;

    virtual ErrCode IsCameraMuteSupported(
        bool& isCameraMuteSupported) = 0;

    virtual ErrCode PrelaunchCamera(
        int32_t flag) = 0;

    virtual ErrCode ResetRssPriority() = 0;

    virtual ErrCode SetPrelaunchConfig(
        const std::string& cameraId,
        RestoreParamTypeOhos restoreParamType,
        int32_t activeTime,
        const EffectParam& effectParam) = 0;

    virtual ErrCode SetTorchLevel(
        float level) = 0;

    virtual ErrCode PreSwitchCamera(
        const std::string& cameraId) = 0;

    virtual ErrCode CreateDeferredPhotoProcessingSession(
        int32_t userId,
        const sptr<IDeferredPhotoProcessingSessionCallback>& callbackFunc,
        sptr<IDeferredPhotoProcessingSession>& session) = 0;

    virtual ErrCode GetCameraIds(
        std::vector<std::string>& cameraIds) = 0;

    virtual ErrCode GetCameraAbility(
        const std::string& cameraId,
        std::shared_ptr<CameraMetadata>& cameraAbility) = 0;

    virtual ErrCode DestroyStubObj() = 0;

    virtual ErrCode MuteCameraPersist(
        PolicyType policyType,
        bool isMute) = 0;

    virtual ErrCode ProxyForFreeze(
        const std::set<int32_t>& pidList,
        bool isProxy) = 0;

    virtual ErrCode ResetAllFreezeStatus() = 0;

    virtual ErrCode GetDmDeviceInfo(
        std::vector<dmDeviceInfo>& deviceInfos) = 0;

    virtual ErrCode SetFoldStatusCallback(
        const sptr<IFoldServiceCallback>& callbackFunc,
        bool isInnerCallback) = 0;

    virtual ErrCode GetCameraOutputStatus(
        int32_t pid,
        int32_t& status) = 0;

    virtual ErrCode CreateDepthDataOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamDepthData>& depthDataOutput) = 0;

    virtual ErrCode CreateDeferredVideoProcessingSession(
        int32_t userId,
        const sptr<IDeferredVideoProcessingSessionCallback>& callbackFunc,
        sptr<IDeferredVideoProcessingSession>& session) = 0;

    virtual ErrCode RequireMemorySize(
        int32_t memSize) = 0;

    virtual ErrCode GetIdforCameraConcurrentType(
        int32_t cameraPosition,
        std::string& cameraId) = 0;

    virtual ErrCode GetConcurrentCameraAbility(
        const std::string& cameraId,
        std::shared_ptr<CameraMetadata>& cameraAbility) = 0;

    virtual ErrCode GetTorchStatus(
        int32_t& status) = 0;

    virtual ErrCode UnSetCameraCallback() = 0;

    virtual ErrCode UnSetMuteCallback() = 0;

    virtual ErrCode UnSetTorchCallback() = 0;

    virtual ErrCode UnSetFoldStatusCallback() = 0;

    virtual ErrCode CheckWhiteList(
        bool& isInWhiteList) = 0;

    virtual ErrCode CloseDelayed(
        const std::string& cameraId) = 0;

    virtual ErrCode CreatePhotoOutput(
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamCapture>& photoOutput) = 0;

    virtual ErrCode CreateMovieFileOutput(
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& movieFileOutput) = 0;

    virtual ErrCode GetCameraStorageSize(
        int64_t& size) = 0;

    virtual ErrCode CreateMechSession(
        int32_t userId,
        sptr<IMechSession>& session) = 0;

    virtual ErrCode IsMechSupported(
        bool& isMechSupported) = 0;

    virtual ErrCode CreateMovieFileOutput(
        const IpcVideoProfile& videoProfile,
        sptr<IMovieFileOutput>& movieFileOutput) = 0;

    virtual ErrCode GetVideoSessionForControlCenter(
        sptr<ICaptureSession>& session) = 0;

    virtual ErrCode SetControlCenterCallback(
        const sptr<IControlCenterStatusCallback>& callbackFunc) = 0;

    virtual ErrCode UnSetControlCenterStatusCallback() = 0;

    virtual ErrCode EnableControlCenter(
        bool status,
        bool needPersistEnable) = 0;

    virtual ErrCode SetControlCenterPrecondition(
        bool condition) = 0;

    virtual ErrCode SetDeviceControlCenterAbility(
        bool ability) = 0;

    virtual ErrCode GetControlCenterStatus(
        bool& status) = 0;

    virtual ErrCode CheckControlCenterPermission() = 0;

    virtual ErrCode SetUsePhysicalCameraOrientation(
        bool isUsed) = 0;

    virtual ErrCode CreateCameraSwitchSession(
        sptr<ICameraSwitchSession>& session) = 0;

    virtual ErrCode GetDeviceControlCenterAbility(
        bool& ability) = 0;

    virtual ErrCode IsTorchLevelControlSupported(
        bool& isTorchLevelControlSupported) = 0;

    virtual ErrCode GetOnBoardDisplayId(
        int32_t& displayId) = 0;

    virtual ErrCode GetAppNaturalDirection(
        int32_t& naturalDirection) = 0;

    virtual ErrCode GetLogicCameraConfig(
        const std::string& clientName,
        std::vector<int32_t>& useLogicCamera,
        std::vector<int32_t>& customLogicDirection) = 0;

    virtual ErrCode SetParameters(
        const std::unordered_map<std::string, std::string>& kvPairs) = 0;

    virtual ErrCode GetParameters(
        const std::string& key,
        std::vector<std::string>& values) = 0;

    virtual ErrCode GetSupportedKeys(
        std::vector<std::string>& keys) = 0;

    virtual ErrCode GetActiveParameter(
        const std::string& key,
        std::string& value) = 0;

    virtual ErrCode SetCameraSharedStatusCallback(
        const sptr<ICameraSharedServiceCallback>& callbackFunc) = 0;

    virtual ErrCode UnSetCameraSharedStatusCallback() = 0;

    virtual ErrCode GetNaturalDirectionCorrect(
        bool& isCorrect) = 0;

    virtual ErrCode AllowOpenByOHSide(
        const std::string& cameraId,
        int32_t state,
        bool& canOpenCamera) = 0;

    virtual ErrCode NotifyCameraState(
        const std::string& cameraId,
        int32_t state) = 0;

    virtual ErrCode SetPeerCallback(
        const sptr<ICameraBroker>& callbackFunc) = 0;

    virtual ErrCode UnsetPeerCallback() = 0;

    virtual ErrCode PrelaunchScanCamera(
        const std::string& bundleName,
        const std::string& pageName,
        PrelaunchScanModeOhos prelaunchScanMode) = 0;

    virtual ErrCode RequireMemorySizeWithReason(
        const std::string& reason,
        int32_t requiredMemSizeKB) = 0;

    virtual ErrCode GetPhysicalCameraIds(
        std::vector<std::string>& cameraIds) = 0;

    virtual ErrCode SetSpectrumCallback(
        const SpectrumCallerInfo& info,
        const sptr<ICameraSpectrumInfoCallback>& callbackFunc) = 0;

    virtual ErrCode UnsetSpectrumCallback(
        const SpectrumCallerInfo& info) = 0;

    virtual ErrCode GetCameraIdByDisPlugin(
        int32_t cameraPosition,
        int32_t cameraType,
        std::string& cameraId) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ICAMERASERVICE_H

