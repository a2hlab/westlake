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

#ifndef OHOS_CAMERASTANDARD_CAPTURESESSIONPROXY_H
#define OHOS_CAMERASTANDARD_CAPTURESESSIONPROXY_H

#include <iremote_proxy.h>
#include "icapture_session.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class CaptureSessionProxy : public IRemoteProxy<ICaptureSession> {
public:
    explicit CaptureSessionProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICaptureSession>(remote)
    {}

    virtual ~CaptureSessionProxy()
    {}

    ErrCode BeginConfig() override;

    ErrCode AddInput(
        const sptr<ICameraDeviceService>& cameraDevice) override;

    ErrCode CanAddInput(
        const sptr<ICameraDeviceService>& cameraDevice,
        bool& results) override;

    ErrCode AddOutput(
        StreamType streamType,
        const sptr<IRemoteObject>& stream) override;

    ErrCode RemoveInput(
        const sptr<ICameraDeviceService>& cameraDevice) override;

    ErrCode RemoveOutput(
        StreamType streamType,
        const sptr<IRemoteObject>& stream) override;

    ErrCode CommitConfig() override;

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode Release() override;

    ErrCode SetCallback(
        const sptr<ICaptureSessionCallback>& callbackFunc) override;

    ErrCode SetPressureCallback(
        const sptr<IPressureStatusCallback>& callbackFunc) override;

    ErrCode GetSessionState(
        CaptureSessionState& sessionState) override;

    ErrCode GetActiveColorSpace(
        int32_t& colorSpace) override;

    ErrCode SetColorSpace(
        int32_t colorSpace,
        bool isNeedUpdate) override;

    ErrCode SetSmoothZoom(
        int32_t smoothZoomType,
        int32_t operationMode,
        float targetZoomRatio,
        float& duration) override;

    ErrCode SetFeatureMode(
        int32_t featureMode) override;

    ErrCode EnableMovingPhoto(
        bool isEnable) override;

    ErrCode EnableMovingPhotoMirror(
        bool isMirror,
        bool isConfig) override;

    ErrCode SetPreviewRotation(
        const std::string& deviceClass) override;

    ErrCode UnSetCallback() override;

    ErrCode UnSetPressureCallback() override;

    ErrCode SetCommitConfigFlag(
        bool isNeedCommitting) override;

    ErrCode SetHasFitedRotation(
        bool isHasFitedRotation) override;

    ErrCode CreateRecorder(
        const sptr<IRemoteObject>& stream,
        sptr<ICameraRecorder>& recorder) override;

    ErrCode AddMultiStreamOutput(
        const sptr<IRemoteObject>& multiStreamOutput,
        int32_t opMode) override;

    ErrCode RemoveMultiStreamOutput(
        const sptr<IRemoteObject>& multiStreamOutput) override;

    ErrCode GetVirtualApertureMetadata(
        std::vector<float>& virtualApertureMetadata) override;

    ErrCode GetVirtualApertureValue(
        float& value) override;

    ErrCode SetVirtualApertureValue(
        float value,
        bool needPersist) override;

    ErrCode GetBeautyMetadata(
        std::vector<int32_t>& beautyApertureMetadata) override;

    ErrCode GetBeautyRange(
        std::vector<int32_t>& range,
        int32_t type) override;

    ErrCode GetBeautyValue(
        int32_t type,
        int32_t& value) override;

    ErrCode SetBeautyValue(
        int32_t type,
        int32_t value,
        bool needPersist) override;

    ErrCode SetControlCenterEffectStatusCallback(
        const sptr<IControlCenterEffectStatusCallback>& callbackFunc) override;

    ErrCode UnSetControlCenterEffectStatusCallback() override;

    ErrCode EnableKeyFrameReport(
        bool isKeyFrameReportEnabled) override;

    ErrCode SetXtStyleStatus(
        bool status) override;

    ErrCode SetCameraSwitchRequestCallback(
        const sptr<ICameraSwitchSessionCallback>& callbackFunc) override;

    ErrCode UnSetCameraSwitchRequestCallback() override;

    ErrCode GetCompositionStream(
        sptr<IRemoteObject>& compositionStreamRemote) override;

    ErrCode GetSensorRotationOnce(
        int32_t& sensorRotation) override;

    ErrCode IsAutoFramingSupported(
        bool& value) override;

    ErrCode GetAutoFramingStatus(
        bool& value) override;

    ErrCode EnableAutoFraming(
        bool value,
        bool needPersist) override;

    ErrCode GetColorEffectsMetadata(
        std::vector<int32_t>& colorEffectMetadata) override;

    ErrCode GetColorEffect(
        int32_t& colourEffect) override;

    ErrCode SetColorEffect(
        int32_t colourEffect) override;

private:
    static inline BrokerDelegator<CaptureSessionProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CAPTURESESSIONPROXY_H

