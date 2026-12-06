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

#ifndef OHOS_CAMERASTANDARD_ICAMERARECORDER_H
#define OHOS_CAMERASTANDARD_ICAMERARECORDER_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_types.h"
#include "icamera_recorder_callback.h"
#include "istream_metadata.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class ICameraRecorderIpcCode {
    COMMAND_PREPARE = 0,
    COMMAND_START = 1,
    COMMAND_PAUSE = 2,
    COMMAND_RESUME = 3,
    COMMAND_STOP = 4,
    COMMAND_RELEASE = 5,
    COMMAND_SET_ROTATION = 6,
    COMMAND_SET_OUTPUT_SETTINGS = 7,
    COMMAND_GET_SUPPORTED_VIDEO_FILTERS = 8,
    COMMAND_SET_RECORDER_CALLBACK = 9,
    COMMAND_SET_VIDEO_FILTER = 10,
    COMMAND_ENABLE_MIRROR = 11,
    COMMAND_SET_USER_META = 12,
    COMMAND_UPDATE_PHOTO_PROXY = 13,
    COMMAND_RESET = 14,
    COMMAND_ENABLE_VIRTUAL_APERTURE = 15,
    COMMAND_STOP_IN_BOOLEAN = 16,
    COMMAND_SET_USER_META_IN_STRING_IN_LIST_UNSIGNED_CHAR = 17,
    COMMAND_GET_FIRST_FRAME_TIMESTAMP = 18,
    COMMAND_SET_METADATA_STREAM = 19,
    COMMAND_GET_DETECTED_OBJECT_LIFECYCLE_BUFFER = 20,
};

class ICameraRecorder : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.ICameraRecorder");

    virtual ErrCode Prepare() = 0;

    virtual ErrCode Start() = 0;

    virtual ErrCode Pause() = 0;

    virtual ErrCode Resume() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode SetRotation(
        int32_t rotation) = 0;

    virtual ErrCode SetOutputSettings(
        const MovieSettings& movieSettings) = 0;

    virtual ErrCode GetSupportedVideoFilters(
        std::vector<std::string>& supportedVideoFilters) = 0;

    virtual ErrCode SetRecorderCallback(
        const sptr<ICameraRecorderCallback>& callbackFunc) = 0;

    virtual ErrCode SetVideoFilter(
        const std::string& filter,
        const std::string& filterParam) = 0;

    virtual ErrCode EnableMirror(
        bool isEnable) = 0;

    virtual ErrCode SetUserMeta(
        const std::string& key,
        const std::string& val) = 0;

    virtual ErrCode UpdatePhotoProxy(
        const std::string& videoId,
        int32_t videoEnhancementType) = 0;

    virtual ErrCode Reset() = 0;

    virtual ErrCode EnableVirtualAperture(
        bool isVirtualApertureEnabled) = 0;

    virtual ErrCode Stop(
        bool needWait) = 0;

    virtual ErrCode SetUserMeta(
        const std::string& key,
        const std::vector<uint8_t>& val) = 0;

    virtual ErrCode GetFirstFrameTimestamp(
        int64_t& firstFrameTimestamp) = 0;

    virtual ErrCode SetMetadataStream(
        const sptr<IStreamMetadata>& stream) = 0;

    virtual ErrCode GetDetectedObjectLifecycleBuffer(
        std::vector<uint8_t>& buffer) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ICAMERARECORDER_H

