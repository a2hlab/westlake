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

#ifndef OHOS_CAMERASTANDARD_STREAMCAPTURECALLBACKPROXY_H
#define OHOS_CAMERASTANDARD_STREAMCAPTURECALLBACKPROXY_H

#include <iremote_proxy.h>
#include "istream_capture_callback.h"

namespace OHOS {
namespace CameraStandard {

class StreamCaptureCallbackProxy : public IRemoteProxy<IStreamCaptureCallback> {
public:
    explicit StreamCaptureCallbackProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamCaptureCallback>(remote)
    {}

    virtual ~StreamCaptureCallbackProxy()
    {}

    ErrCode OnCaptureStarted(
        int32_t captureId) override;

    ErrCode OnCaptureEnded(
        int32_t captureId,
        int32_t frameCount) override;

    ErrCode OnCaptureError(
        int32_t captureId,
        int32_t errorType) override;

    ErrCode OnFrameShutter(
        int32_t captureId,
        uint64_t timestamp) override;

    ErrCode OnCaptureStarted(
        int32_t captureId,
        uint32_t exposureTime) override;

    ErrCode OnFrameShutterEnd(
        int32_t captureId,
        uint64_t timestamp) override;

    ErrCode OnCaptureReady(
        int32_t captureId,
        uint64_t timestamp) override;

    ErrCode OnOfflineDeliveryFinished(
        int32_t captureId) override;

private:
    static inline BrokerDelegator<StreamCaptureCallbackProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMCAPTURECALLBACKPROXY_H

