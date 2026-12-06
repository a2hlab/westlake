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

#ifndef OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDVIDEOPROCESSINGSESSIONPROXY_H
#define OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDVIDEOPROCESSINGSESSIONPROXY_H

#include <iremote_proxy.h>
#include "ideferred_video_processing_session.h"

namespace OHOS {
namespace CameraStandard {
namespace DeferredProcessing {
using namespace OHOS::CameraStandard::DeferredProcessing;

class DeferredVideoProcessingSessionProxy : public IRemoteProxy<IDeferredVideoProcessingSession> {
public:
    explicit DeferredVideoProcessingSessionProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IDeferredVideoProcessingSession>(remote)
    {}

    virtual ~DeferredVideoProcessingSessionProxy()
    {}

    ErrCode BeginSynchronize() override;

    ErrCode EndSynchronize() override;

    ErrCode AddVideo(
        const std::string& videoId,
        const std::string& srcPath,
        const std::string& temp1Path,
        const std::string& temp2Path) override;

    ErrCode RemoveVideo(
        const std::string& videoId,
        bool restorable) override;

    ErrCode RestoreVideo(
        const std::string& videoId) override;

    ErrCode AddVideo(
        const std::string& videoId,
        const std::string& srcPath,
        const std::string& temp1Path,
        const std::string& temp2Path,
        const std::string& editPath) override;

    ErrCode ProcessVideo(
        const std::string& appName,
        const std::string& videoId) override;

    ErrCode CancelProcessVideo(
        const std::string& videoId) override;

    ErrCode AddVideo(
        const std::string& videoId,
        const std::vector<std::string>& srcPaths,
        const std::string& temp1Path,
        const std::string& temp2Path) override;

    ErrCode AddVideo(
        const std::string& videoId,
        const std::vector<std::string>& srcPaths,
        const std::string& temp1Path,
        const std::string& temp2Path,
        const std::string& editPath) override;

private:
    static inline BrokerDelegator<DeferredVideoProcessingSessionProxy> delegator_;
};
} // namespace DeferredProcessing
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_DEFERREDPROCESSING_DEFERREDVIDEOPROCESSINGSESSIONPROXY_H

