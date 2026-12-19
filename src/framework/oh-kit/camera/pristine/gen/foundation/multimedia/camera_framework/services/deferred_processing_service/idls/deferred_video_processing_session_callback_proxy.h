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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDVIDEOPROCESSINGSESSIONCALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDVIDEOPROCESSINGSESSIONCALLBACKPROXY_H

#include <iremote_proxy.h>
#include "ideferred_video_processing_session_callback.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

class DeferredVideoProcessingSessionCallbackProxy : public IRemoteProxy<IDeferredVideoProcessingSessionCallback> {
public:
    explicit DeferredVideoProcessingSessionCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IDeferredVideoProcessingSessionCallback>(remote)
    {}

    virtual ~DeferredVideoProcessingSessionCallbackProxy()
    {}

    ErrCode OnProcessVideoDone(
        const std::string& videoId) override;

    ErrCode OnError(
        const std::string& videoId,
        ErrorCode errorCode) override;

    ErrCode OnStateChanged(
        StatusCode status) override;

    ErrCode OnProcessingProgress(
        const std::string& videoId,
        float progress) override;

private:
    static inline BrokerDelegator<DeferredVideoProcessingSessionCallbackProxy> delegator_;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDVIDEOPROCESSINGSESSIONCALLBACKPROXY_H

