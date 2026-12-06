/*
 * Copyright (c) 2025-2025 Huawei Device Co., Ltd.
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

#ifndef OHOS_CAMERASTANDARD_IMOVIEFILEOUTPUT_H
#define OHOS_CAMERASTANDARD_IMOVIEFILEOUTPUT_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_types.h"
#include "icamera_multi_stream_output.h"
#include "imovie_file_output_callback.h"
#include "media_capability_proxy.h"

using OHOS::CameraStandard::MediaCapabilityProxy;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class IMovieFileOutputIpcCode {
    COMMAND_START = 0,
    COMMAND_STOP = 1,
    COMMAND_PAUSE = 2,
    COMMAND_RESUME = 3,
    COMMAND_SET_OUTPUT_SETTINGS = 4,
    COMMAND_GET_SUPPORTED_VIDEO_FILTERS = 5,
    COMMAND_SET_MOVIE_FILE_OUTPUT_CALLBACK = 6,
    COMMAND_UNSET_MOVIE_FILE_OUTPUT_CALLBACK = 7,
    COMMAND_ADD_VIDEO_FILTER = 8,
    COMMAND_REMOVE_VIDEO_FILTER = 9,
    COMMAND_ENABLE_MIRROR = 10,
    COMMAND_IS_MIRROR_ENABLED = 11,
    COMMAND_RELEASE = 12,
    COMMAND_GET_SUPPORTED_VIDEO_CAPABILITY = 13,
};

class IMovieFileOutput : public ICameraMultiStreamOutput {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IMovieFileOutput");

    virtual ErrCode Start() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode Pause() = 0;

    virtual ErrCode Resume() = 0;

    virtual ErrCode SetOutputSettings(
        const MovieSettings& movieSettings) = 0;

    virtual ErrCode GetSupportedVideoFilters(
        std::vector<std::string>& supportedVideoFilters) = 0;

    virtual ErrCode SetMovieFileOutputCallback(
        const sptr<IMovieFileOutputCallback>& callbackFunc) = 0;

    virtual ErrCode UnsetMovieFileOutputCallback() = 0;

    virtual ErrCode AddVideoFilter(
        const std::string& filter,
        const std::string& filterParam) = 0;

    virtual ErrCode RemoveVideoFilter(
        const std::string& filter) = 0;

    virtual ErrCode EnableMirror(
        bool isEnable) = 0;

    virtual ErrCode IsMirrorEnabled(
        bool& isEnable) = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode GetSupportedVideoCapability(
        int32_t videoCodecType,
        std::shared_ptr<MediaCapabilityProxy>& mediaCapability) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_IMOVIEFILEOUTPUT_H

