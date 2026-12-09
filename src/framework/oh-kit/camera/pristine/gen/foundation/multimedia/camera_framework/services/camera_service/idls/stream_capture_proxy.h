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

#ifndef OHOS_CAMERASTANDARD_STREAMCAPTUREPROXY_H
#define OHOS_CAMERASTANDARD_STREAMCAPTUREPROXY_H

#include <iremote_proxy.h>
#include "istream_capture.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class StreamCaptureProxy : public IRemoteProxy<IStreamCapture> {
public:
    explicit StreamCaptureProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamCapture>(remote)
    {}

    virtual ~StreamCaptureProxy()
    {}

    ErrCode Capture(
        const std::shared_ptr<CameraMetadata>& captureSettings) override;

    ErrCode CancelCapture() override;

    ErrCode SetCallback(
        const sptr<IStreamCaptureCallback>& callbackFunc) override;

    ErrCode Release() override;

    ErrCode SetThumbnail(
        bool isEnabled) override;

    ErrCode ConfirmCapture() override;

    ErrCode DeferImageDeliveryFor(
        int32_t type) override;

    ErrCode IsDeferredPhotoEnabled() override;

    ErrCode IsDeferredVideoEnabled() override;

    ErrCode SetBufferProducerInfo(
        const std::string& bufName,
        const sptr<IBufferProducer>& producer) override;

    ErrCode SetMovingPhotoVideoCodecType(
        int32_t videoCodecType) override;

    ErrCode EnableRawDelivery(
        bool enabled) override;

    ErrCode SetCameraPhotoRotation(
        bool isEnable) override;

    ErrCode EnableMovingPhoto(
        bool enabled) override;

    ErrCode UnSetCallback() override;

    ErrCode EnableOfflinePhoto(
        bool isEnable) override;

    ErrCode SetPhotoAvailableCallback(
        const sptr<IStreamCapturePhotoCallback>& callbackFunc) override;

    ErrCode SetPhotoAssetAvailableCallback(
        const sptr<IStreamCapturePhotoAssetCallback>& callbackFunc) override;

    ErrCode SetThumbnailCallback(
        const sptr<IStreamCaptureThumbnailCallback>& callbackFunc) override;

    ErrCode UnSetPhotoAvailableCallback() override;

    ErrCode UnSetPhotoAssetAvailableCallback() override;

    ErrCode UnSetThumbnailCallback() override;

    ErrCode CreateMediaLibrary(
        const sptr<CameraPhotoProxy>& photoProxy,
        std::string& uri,
        int32_t& cameraShotType,
        std::string& burstKey,
        int64_t timestamp) override;

private:
    static inline BrokerDelegator<StreamCaptureProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMCAPTUREPROXY_H

