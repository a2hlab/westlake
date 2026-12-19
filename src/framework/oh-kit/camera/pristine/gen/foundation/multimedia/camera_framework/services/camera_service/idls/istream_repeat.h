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

#ifndef OHOS_CAMERASTANDARD_ISTREAMREPEAT_H
#define OHOS_CAMERASTANDARD_ISTREAMREPEAT_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "camera_types.h"
#include "ibuffer_producer.h"
#include "istream_common.h"
#include "istream_repeat_callback.h"

using OHOS::IBufferProducer;
using OHOS::CameraStandard::IStreamCommon;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class IStreamRepeatIpcCode {
    COMMAND_START = 0,
    COMMAND_STOP = 1,
    COMMAND_SET_CALLBACK = 2,
    COMMAND_RELEASE = 3,
    COMMAND_ADD_DEFERRED_SURFACE = 4,
    COMMAND_FORK_SKETCH_STREAM_REPEAT = 5,
    COMMAND_REMOVE_SKETCH_STREAM_REPEAT = 6,
    COMMAND_UPDATE_SKETCH_RATIO = 7,
    COMMAND_SET_FRAME_RATE = 8,
    COMMAND_ENABLE_SECURE = 9,
    COMMAND_ENABLE_STITCHING = 10,
    COMMAND_SET_MIRROR = 11,
    COMMAND_ATTACH_META_SURFACE = 12,
    COMMAND_SET_CAMERA_ROTATION = 13,
    COMMAND_SET_CAMERA_API = 14,
    COMMAND_GET_MIRROR = 15,
    COMMAND_UN_SET_CALLBACK = 16,
    COMMAND_SET_OUTPUT_SETTINGS = 17,
    COMMAND_GET_SUPPORTED_VIDEO_CODEC_TYPES = 18,
    COMMAND_SET_BANDWIDTH_COMPRESSION = 19,
    COMMAND_REMOVE_DEFERRED_SURFACE = 20,
};

class IStreamRepeat : public IStreamCommon {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IStreamRepeat");

    virtual ErrCode Start() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode SetCallback(
        const sptr<IStreamRepeatCallback>& callbackFunc) = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode AddDeferredSurface(
        const sptr<IBufferProducer>& producer) = 0;

    virtual ErrCode ForkSketchStreamRepeat(
        int32_t width,
        int32_t height,
        sptr<IRemoteObject>& sketchStream,
        float sketchRatio) = 0;

    virtual ErrCode RemoveSketchStreamRepeat() = 0;

    virtual ErrCode UpdateSketchRatio(
        float sketchRatio) = 0;

    virtual ErrCode SetFrameRate(
        int32_t minFrameRate,
        int32_t maxFrameRate) = 0;

    virtual ErrCode EnableSecure(
        bool isEnable) = 0;

    virtual ErrCode EnableStitching(
        bool isEnable) = 0;

    virtual ErrCode SetMirror(
        bool isEnable) = 0;

    virtual ErrCode AttachMetaSurface(
        const sptr<IBufferProducer>& producer,
        int32_t videoMetaType) = 0;

    virtual ErrCode SetCameraRotation(
        bool isEnable,
        int32_t rotation) = 0;

    virtual ErrCode SetCameraApi(
        uint32_t apiCompatibleVersion) = 0;

    virtual ErrCode GetMirror(
        bool& isEnable) = 0;

    virtual ErrCode UnSetCallback() = 0;

    virtual ErrCode SetOutputSettings(
        const MovieSettings& movieSettings) = 0;

    virtual ErrCode GetSupportedVideoCodecTypes(
        std::vector<int32_t>& supportedVideoCodecTypes) = 0;

    virtual ErrCode SetBandwidthCompression(
        bool isEnabled) = 0;

    virtual ErrCode RemoveDeferredSurface() = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ISTREAMREPEAT_H

