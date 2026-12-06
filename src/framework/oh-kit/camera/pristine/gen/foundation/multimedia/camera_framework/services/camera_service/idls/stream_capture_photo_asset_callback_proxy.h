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

#ifndef OHOS_CAMERASTANDARD_STREAMCAPTUREPHOTOASSETCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_STREAMCAPTUREPHOTOASSETCALLBACKPROXY_H

#include <iremote_proxy.h>
#include "istream_capture_photo_asset_callback.h"

namespace OHOS {
namespace CameraStandard {

class StreamCapturePhotoAssetCallbackProxy : public IRemoteProxy<IStreamCapturePhotoAssetCallback> {
public:
    explicit StreamCapturePhotoAssetCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamCapturePhotoAssetCallback>(remote)
    {}

    virtual ~StreamCapturePhotoAssetCallbackProxy()
    {}

    ErrCode OnPhotoAssetAvailable(
        int32_t captureId,
        const std::string& uri,
        int32_t cameraShotType,
        const std::string& burstKey) override;

private:
    static inline BrokerDelegator<StreamCapturePhotoAssetCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMCAPTUREPHOTOASSETCALLBACKPROXY_H

