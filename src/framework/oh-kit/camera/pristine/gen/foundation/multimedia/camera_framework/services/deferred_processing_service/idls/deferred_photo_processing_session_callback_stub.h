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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPHOTOPROCESSINGSESSIONCALLBACKSTUB_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPHOTOPROCESSINGSESSIONCALLBACKSTUB_H

#include <iremote_stub.h>
#include "ideferred_photo_processing_session_callback.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

class DeferredPhotoProcessingSessionCallbackStub : public IRemoteStub<IDeferredPhotoProcessingSessionCallback> {
public:
    DeferredPhotoProcessingSessionCallbackStub(bool serialInvokeFlag = false): IRemoteStub(serialInvokeFlag){};
    int32_t OnRemoteRequest(
        uint32_t code,
        MessageParcel& data,
        MessageParcel& reply,
        MessageOption& option) override;
    virtual int32_t CallbackParcel(
        [[maybe_unused]] uint32_t code,
        [[maybe_unused]] MessageParcel& data,
        [[maybe_unused]] MessageParcel& reply,
        [[maybe_unused]] MessageOption& option) = 0;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPHOTOPROCESSINGSESSIONCALLBACKSTUB_H

