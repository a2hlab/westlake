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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDVIDEOPROCESSINGSESSION_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDVIDEOPROCESSINGSESSION_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "ideferred_video_processing_session_callback.h"
#include "ipc_file_descriptor.h"

using OHOS::IPCFileDescriptor;

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

enum class IDeferredVideoProcessingSessionIpcCode {
    COMMAND_BEGIN_SYNCHRONIZE = 1,
    COMMAND_END_SYNCHRONIZE = 2,
    COMMAND_ADD_VIDEO = 3,
    COMMAND_REMOVE_VIDEO = 4,
    COMMAND_RESTORE_VIDEO = 5,
    COMMAND_ADD_VIDEO_IN_STRING_IN_STRING_IN_STRING_IN_STRING_IN_STRING = 6,
    COMMAND_PROCESS_VIDEO = 7,
    COMMAND_CANCEL_PROCESS_VIDEO = 8,
    COMMAND_ADD_VIDEO_IN_STRING_IN_LIST_STRING_IN_STRING_IN_STRING = 9,
    COMMAND_ADD_VIDEO_IN_STRING_IN_LIST_STRING_IN_STRING_IN_STRING_IN_STRING = 10,
};

class IDeferredVideoProcessingSession : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.DeferredProcessing.IDeferredVideoProcessingSession");

    virtual ErrCode BeginSynchronize() = 0;

    virtual ErrCode EndSynchronize() = 0;

    virtual ErrCode AddVideo(
        const std::string& videoId,
        const std::string& srcPath,
        const std::string& temp1Path,
        const std::string& temp2Path) = 0;

    virtual ErrCode RemoveVideo(
        const std::string& videoId,
        bool restorable) = 0;

    virtual ErrCode RestoreVideo(
        const std::string& videoId) = 0;

    virtual ErrCode AddVideo(
        const std::string& videoId,
        const std::string& srcPath,
        const std::string& temp1Path,
        const std::string& temp2Path,
        const std::string& editPath) = 0;

    virtual ErrCode ProcessVideo(
        const std::string& appName,
        const std::string& videoId) = 0;

    virtual ErrCode CancelProcessVideo(
        const std::string& videoId) = 0;

    virtual ErrCode AddVideo(
        const std::string& videoId,
        const std::vector<std::string>& srcPaths,
        const std::string& temp1Path,
        const std::string& temp2Path) = 0;

    virtual ErrCode AddVideo(
        const std::string& videoId,
        const std::vector<std::string>& srcPaths,
        const std::string& temp1Path,
        const std::string& temp2Path,
        const std::string& editPath) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_IDEFERREDVIDEOPROCESSINGSESSION_H

