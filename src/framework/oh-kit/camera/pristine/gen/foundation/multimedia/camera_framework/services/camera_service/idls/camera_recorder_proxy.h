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

#ifndef OHOS_CAMERASTANDARD_CAMERARECORDERPROXY_H
#define OHOS_CAMERASTANDARD_CAMERARECORDERPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "icamera_recorder.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class CameraRecorderProxy : public IRemoteProxy<ICameraRecorder> {
public:
    explicit CameraRecorderProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<ICameraRecorder>(remote)
    {}

    virtual ~CameraRecorderProxy()
    {}

    ErrCode Prepare() override;

    ErrCode Start() override;

    ErrCode Pause() override;

    ErrCode Resume() override;

    ErrCode Stop() override;

    ErrCode Release() override;

    ErrCode SetRotation(
        int32_t rotation) override;

    ErrCode SetOutputSettings(
        const MovieSettings& movieSettings) override;

    ErrCode GetSupportedVideoFilters(
        std::vector<std::string>& supportedVideoFilters) override;

    ErrCode SetRecorderCallback(
        const sptr<ICameraRecorderCallback>& callbackFunc) override;

    ErrCode SetVideoFilter(
        const std::string& filter,
        const std::string& filterParam) override;

    ErrCode EnableMirror(
        bool isEnable) override;

    ErrCode SetUserMeta(
        const std::string& key,
        const std::string& val) override;

    ErrCode UpdatePhotoProxy(
        const std::string& videoId,
        int32_t videoEnhancementType) override;

    ErrCode Reset() override;

    ErrCode EnableVirtualAperture(
        bool isVirtualApertureEnabled) override;

    ErrCode Stop(
        bool needWait) override;

    ErrCode SetUserMeta(
        const std::string& key,
        const std::vector<uint8_t>& val) override;

    ErrCode GetFirstFrameTimestamp(
        int64_t& firstFrameTimestamp) override;

    ErrCode SetMetadataStream(
        const sptr<IStreamMetadata>& stream) override;

    ErrCode GetDetectedObjectLifecycleBuffer(
        std::vector<uint8_t>& buffer) override;

private:
    static inline BrokerDelegator<CameraRecorderProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_CAMERARECORDERPROXY_H

