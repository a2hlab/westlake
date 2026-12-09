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

#ifndef OHOS_CAMERASTANDARD_CAMERASERVICEPROXY_H
#define OHOS_CAMERASTANDARD_CAMERASERVICEPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "icamera_service.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class CameraServiceProxy : public IRemoteProxy<ICameraService> {
public:
    explicit CameraServiceProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICameraService>(remote)
    {}

    virtual ~CameraServiceProxy()
    {}

    ErrCode CreateCameraDevice(
        const std::string& cameraId,
        sptr<ICameraDeviceService>& device) override;

    ErrCode SetCameraCallback(
        const sptr<ICameraServiceCallback>& callbackFunc,
        bool executeCallbackNow) override;

    ErrCode SetMuteCallback(
        const sptr<ICameraMuteServiceCallback>& callbackFunc) override;

    ErrCode SetTorchCallback(
        const sptr<ITorchServiceCallback>& callbackFunc) override;

    ErrCode GetCameras(
        std::vector<std::string>& cameraIds,
        std::vector<std::shared_ptr<CameraMetadata>>& cameraAbilityList) override;

    ErrCode CreateCaptureSession(
        sptr<ICaptureSession>& session,
        int32_t operationMode) override;

    ErrCode CreatePhotoOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamCapture>& photoOutput) override;

    ErrCode CreatePreviewOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& previewOutput) override;

    ErrCode CreateDeferredPreviewOutput(
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& previewOutput) override;

    ErrCode CreateVideoOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& videoOutput) override;

    ErrCode SetListenerObject(
        const sptr<IRemoteObject>& object) override;

    ErrCode CreateMetadataOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        const std::vector<int32_t>& metadataTypes,
        sptr<IStreamMetadata>& metadataOutput) override;

    ErrCode MuteCamera(
        bool muteMode) override;

    ErrCode IsCameraMuted(
        bool& muteMode) override;

    ErrCode IsTorchSupported(
        bool& isTorchSupported) override;

    ErrCode IsCameraMuteSupported(
        bool& isCameraMuteSupported) override;

    ErrCode PrelaunchCamera(
        int32_t flag) override;

    ErrCode ResetRssPriority() override;

    ErrCode SetPrelaunchConfig(
        const std::string& cameraId,
        RestoreParamTypeOhos restoreParamType,
        int32_t activeTime,
        const EffectParam& effectParam) override;

    ErrCode SetTorchLevel(
        float level) override;

    ErrCode PreSwitchCamera(
        const std::string& cameraId) override;

    ErrCode CreateDeferredPhotoProcessingSession(
        int32_t userId,
        const sptr<IDeferredPhotoProcessingSessionCallback>& callbackFunc,
        sptr<IDeferredPhotoProcessingSession>& session) override;

    ErrCode GetCameraIds(
        std::vector<std::string>& cameraIds) override;

    ErrCode GetCameraAbility(
        const std::string& cameraId,
        std::shared_ptr<CameraMetadata>& cameraAbility) override;

    ErrCode DestroyStubObj() override;

    ErrCode MuteCameraPersist(
        PolicyType policyType,
        bool isMute) override;

    ErrCode ProxyForFreeze(
        const std::set<int32_t>& pidList,
        bool isProxy) override;

    ErrCode ResetAllFreezeStatus() override;

    ErrCode GetDmDeviceInfo(
        std::vector<dmDeviceInfo>& deviceInfos) override;

    ErrCode SetFoldStatusCallback(
        const sptr<IFoldServiceCallback>& callbackFunc,
        bool isInnerCallback) override;

    ErrCode GetCameraOutputStatus(
        int32_t pid,
        int32_t& status) override;

    ErrCode CreateDepthDataOutput(
        const sptr<IBufferProducer>& producer,
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamDepthData>& depthDataOutput) override;

    ErrCode CreateDeferredVideoProcessingSession(
        int32_t userId,
        const sptr<IDeferredVideoProcessingSessionCallback>& callbackFunc,
        sptr<IDeferredVideoProcessingSession>& session) override;

    ErrCode RequireMemorySize(
        int32_t memSize) override;

    ErrCode GetIdforCameraConcurrentType(
        int32_t cameraPosition,
        std::string& cameraId) override;

    ErrCode GetConcurrentCameraAbility(
        const std::string& cameraId,
        std::shared_ptr<CameraMetadata>& cameraAbility) override;

    ErrCode GetTorchStatus(
        int32_t& status) override;

    ErrCode UnSetCameraCallback() override;

    ErrCode UnSetMuteCallback() override;

    ErrCode UnSetTorchCallback() override;

    ErrCode UnSetFoldStatusCallback() override;

    ErrCode CheckWhiteList(
        bool& isInWhiteList) override;

    ErrCode CloseDelayed(
        const std::string& cameraId) override;

    ErrCode CreatePhotoOutput(
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamCapture>& photoOutput) override;

    ErrCode CreateMovieFileOutput(
        int32_t format,
        int32_t width,
        int32_t height,
        sptr<IStreamRepeat>& movieFileOutput) override;

    ErrCode GetCameraStorageSize(
        int64_t& size) override;

    ErrCode CreateMechSession(
        int32_t userId,
        sptr<IMechSession>& session) override;

    ErrCode IsMechSupported(
        bool& isMechSupported) override;

    ErrCode CreateMovieFileOutput(
        const IpcVideoProfile& videoProfile,
        sptr<IMovieFileOutput>& movieFileOutput) override;

    ErrCode GetVideoSessionForControlCenter(
        sptr<ICaptureSession>& session) override;

    ErrCode SetControlCenterCallback(
        const sptr<IControlCenterStatusCallback>& callbackFunc) override;

    ErrCode UnSetControlCenterStatusCallback() override;

    ErrCode EnableControlCenter(
        bool status,
        bool needPersistEnable) override;

    ErrCode SetControlCenterPrecondition(
        bool condition) override;

    ErrCode SetDeviceControlCenterAbility(
        bool ability) override;

    ErrCode GetControlCenterStatus(
        bool& status) override;

    ErrCode CheckControlCenterPermission() override;

    ErrCode SetUsePhysicalCameraOrientation(
        bool isUsed) override;

    ErrCode CreateCameraSwitchSession(
        sptr<ICameraSwitchSession>& session) override;

    ErrCode GetDeviceControlCenterAbility(
        bool& ability) override;

    ErrCode IsTorchLevelControlSupported(
        bool& isTorchLevelControlSupported) override;

    ErrCode GetOnBoardDisplayId(
        int32_t& displayId) override;

    ErrCode GetAppNaturalDirection(
        int32_t& naturalDirection) override;

    ErrCode GetLogicCameraConfig(
        const std::string& clientName,
        std::vector<int32_t>& useLogicCamera,
        std::vector<int32_t>& customLogicDirection) override;

    ErrCode SetParameters(
        const std::unordered_map<std::string, std::string>& kvPairs) override;

    ErrCode GetParameters(
        const std::string& key,
        std::vector<std::string>& values) override;

    ErrCode GetSupportedKeys(
        std::vector<std::string>& keys) override;

    ErrCode GetActiveParameter(
        const std::string& key,
        std::string& value) override;

    ErrCode SetCameraSharedStatusCallback(
        const sptr<ICameraSharedServiceCallback>& callbackFunc) override;

    ErrCode UnSetCameraSharedStatusCallback() override;

    ErrCode GetNaturalDirectionCorrect(
        bool& isCorrect) override;

    ErrCode AllowOpenByOHSide(
        const std::string& cameraId,
        int32_t state,
        bool& canOpenCamera) override;

    ErrCode NotifyCameraState(
        const std::string& cameraId,
        int32_t state) override;

    ErrCode SetPeerCallback(
        const sptr<ICameraBroker>& callbackFunc) override;

    ErrCode UnsetPeerCallback() override;

    ErrCode PrelaunchScanCamera(
        const std::string& bundleName,
        const std::string& pageName,
        PrelaunchScanModeOhos prelaunchScanMode) override;

    ErrCode RequireMemorySizeWithReason(
        const std::string& reason,
        int32_t requiredMemSizeKB) override;

    ErrCode GetPhysicalCameraIds(
        std::vector<std::string>& cameraIds) override;

    ErrCode SetSpectrumCallback(
        const SpectrumCallerInfo& info,
        const sptr<ICameraSpectrumInfoCallback>& callbackFunc) override;

    ErrCode UnsetSpectrumCallback(
        const SpectrumCallerInfo& info) override;

    ErrCode GetCameraIdByDisPlugin(
        int32_t cameraPosition,
        int32_t cameraType,
        std::string& cameraId) override;

private:
    static inline BrokerDelegator<CameraServiceProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CAMERASERVICEPROXY_H

