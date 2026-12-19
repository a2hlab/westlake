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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPHOTOPROCESSINGSESSIONPROXY_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPHOTOPROCESSINGSESSIONPROXY_H

#include <iremote_proxy.h>
#include "ideferred_photo_processing_session.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

class DeferredPhotoProcessingSessionProxy : public IRemoteProxy<IDeferredPhotoProcessingSession> {
public:
    explicit DeferredPhotoProcessingSessionProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IDeferredPhotoProcessingSession>(remote)
    {}

    virtual ~DeferredPhotoProcessingSessionProxy()
    {}

    ErrCode BeginSynchronize() override;

    ErrCode EndSynchronize() override;

    ErrCode AddImage(
        const std::string& imageId,
        const DpsMetadata& metadata,
        bool discardable,
        const std::string& bundleName) override;

    ErrCode RemoveImage(
        const std::string& imageId,
        bool restorable) override;

    ErrCode RestoreImage(
        const std::string& imageId) override;

    ErrCode ProcessImage(
        const std::string& appName,
        const std::string& imageId) override;

    ErrCode CancelProcessImage(
        const std::string& imageId) override;

    ErrCode NotifyProcessImage() override;

private:
    static inline BrokerDelegator<DeferredPhotoProcessingSessionProxy> delegator_;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPHOTOPROCESSINGSESSIONPROXY_H

