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

#ifndef OHOS_CAMERASTANDARD_CAMERADEVICESERVICEPROXY_H
#define OHOS_CAMERASTANDARD_CAMERADEVICESERVICEPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "icamera_device_service.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class CameraDeviceServiceProxy : public IRemoteProxy<ICameraDeviceService> {
public:
    explicit CameraDeviceServiceProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICameraDeviceService>(remote)
    {}

    virtual ~CameraDeviceServiceProxy()
    {}

    ErrCode Open() override;

    ErrCode Close() override;

    ErrCode Release() override;

    ErrCode SetCallback(
        const sptr<ICameraDeviceServiceCallback>& callbackFunc) override;

    ErrCode UpdateSetting(
        const std::shared_ptr<CameraMetadata>& settings) override;

    ErrCode GetEnabledResults(
        std::vector<int32_t>& results) override;

    ErrCode EnableResult(
        const std::vector<int32_t>& results) override;

    ErrCode DisableResult(
        const std::vector<int32_t>& results) override;

    ErrCode GetStatus(
        const std::shared_ptr<CameraMetadata>& metaIn,
        std::shared_ptr<CameraMetadata>& metaOut) override;

    ErrCode SetUsedAsPosition(
        uint8_t value) override;

    ErrCode closeDelayed() override;

    ErrCode UnSetCallback() override;

    ErrCode Open(
        int32_t concurrentTypeofcamera) override;

    ErrCode SetDeviceRetryTime() override;

    ErrCode OpenSecureCamera(
        uint64_t& secureSeqId) override;

    ErrCode SetUsePhysicalCameraOrientation(
        bool isUsed) override;

    ErrCode GetNaturalDirectionCorrect(
        bool& isNaturalDirectionCorrect) override;

    ErrCode SetMdmCheck(
        bool mdmCheck) override;

    ErrCode SetCameraIdTransform(
        const std::string& originCameraId) override;

    ErrCode SetFirstCallerTokenID(
        uint32_t tokenId) override;

    ErrCode Open(
        const CallerDeviceInfo& callerInfo) override;

private:
    static inline BrokerDelegator<CameraDeviceServiceProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CAMERADEVICESERVICEPROXY_H

