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

#ifndef OHOS_CAMERASTANDARD_MOVIEFILEOUTPUTPROXY_H
#define OHOS_CAMERASTANDARD_MOVIEFILEOUTPUTPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "imovie_file_output.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class MovieFileOutputProxy : public IRemoteProxy<IMovieFileOutput> {
public:
    explicit MovieFileOutputProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IMovieFileOutput>(remote)
    {}

    virtual ~MovieFileOutputProxy()
    {}

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode Pause() override;

    ErrCode Resume() override;

    ErrCode SetOutputSettings(
        const MovieSettings& movieSettings) override;

    ErrCode GetSupportedVideoFilters(
        std::vector<std::string>& supportedVideoFilters) override;

    ErrCode SetMovieFileOutputCallback(
        const sptr<IMovieFileOutputCallback>& callbackFunc) override;

    ErrCode UnsetMovieFileOutputCallback() override;

    ErrCode AddVideoFilter(
        const std::string& filter,
        const std::string& filterParam) override;

    ErrCode RemoveVideoFilter(
        const std::string& filter) override;

    ErrCode EnableMirror(
        bool isEnable) override;

    ErrCode IsMirrorEnabled(
        bool& isEnable) override;

    ErrCode Release() override;

    ErrCode GetSupportedVideoCapability(
        int32_t videoCodecType,
        std::shared_ptr<MediaCapabilityProxy>& mediaCapability) override;

private:
    static inline BrokerDelegator<MovieFileOutputProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_MOVIEFILEOUTPUTPROXY_H

