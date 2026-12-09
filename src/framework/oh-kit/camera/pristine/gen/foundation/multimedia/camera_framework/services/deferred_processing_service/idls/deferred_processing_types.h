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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPROCESSINGTYPES_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPROCESSINGTYPES_H

#include <cstdbool>
#include <cstdint>
#include <iremote_proxy.h>
#include <message_parcel.h>
#include <string_ex.h>

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {

enum class ErrorCode : int32_t {
    ERROR_SESSION_SYNC_NEEDED = 0,
    ERROR_SESSION_NOT_READY_TEMPORARILY = 1,
    ERROR_IMAGE_PROC_INVALID_PHOTO_ID = 2,
    ERROR_IMAGE_PROC_FAILED = 3,
    ERROR_IMAGE_PROC_TIMEOUT = 4,
    ERROR_IMAGE_PROC_ABNORMAL = 5,
    ERROR_IMAGE_PROC_INTERRUPTED = 6,
    ERROR_VIDEO_PROC_INVALID_VIDEO_ID = 7,
    ERROR_VIDEO_PROC_FAILED = 8,
    ERROR_VIDEO_PROC_TIMEOUT = 9,
    ERROR_VIDEO_PROC_INTERRUPTED = 10,
};

enum class StatusCode : int32_t {
    SESSION_STATE_IDLE = 0,
    SESSION_STATE_RUNNABLE,
    SESSION_STATE_RUNNING,
    SESSION_STATE_SUSPENDED,
    SESSION_STATE_PREEMPTED,
};

enum class FdType : int32_t {
    SRC = 0,
    DST = 1,
    MOVIE = 2,
    MOVIE_COPY = 3,
};


} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS

#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDPROCESSINGTYPES_H

