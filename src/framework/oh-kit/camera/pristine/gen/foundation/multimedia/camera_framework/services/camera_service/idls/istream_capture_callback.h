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

#ifndef OHOS_CAMERASTANDARD_ISTREAMCAPTURECALLBACK_H
#define OHOS_CAMERASTANDARD_ISTREAMCAPTURECALLBACK_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>

namespace OHOS {
namespace CameraStandard {

enum class IStreamCaptureCallbackIpcCode {
    COMMAND_ON_CAPTURE_STARTED = 0,
    COMMAND_ON_CAPTURE_ENDED = 1,
    COMMAND_ON_CAPTURE_ERROR = 2,
    COMMAND_ON_FRAME_SHUTTER = 3,
    COMMAND_ON_CAPTURE_STARTED_IN_INT_IN_UNSIGNED_INT = 4,
    COMMAND_ON_FRAME_SHUTTER_END = 5,
    COMMAND_ON_CAPTURE_READY = 6,
    COMMAND_ON_OFFLINE_DELIVERY_FINISHED = 7,
};

class IStreamCaptureCallback : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IStreamCaptureCallback");

    virtual ErrCode OnCaptureStarted(
        int32_t captureId) = 0;

    virtual ErrCode OnCaptureEnded(
        int32_t captureId,
        int32_t frameCount) = 0;

    virtual ErrCode OnCaptureError(
        int32_t captureId,
        int32_t errorType) = 0;

    virtual ErrCode OnFrameShutter(
        int32_t captureId,
        uint64_t timestamp) = 0;

    virtual ErrCode OnCaptureStarted(
        int32_t captureId,
        uint32_t exposureTime) = 0;

    virtual ErrCode OnFrameShutterEnd(
        int32_t captureId,
        uint64_t timestamp) = 0;

    virtual ErrCode OnCaptureReady(
        int32_t captureId,
        uint64_t timestamp) = 0;

    virtual ErrCode OnOfflineDeliveryFinished(
        int32_t captureId) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ISTREAMCAPTURECALLBACK_H

