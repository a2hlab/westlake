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

#ifndef OHOS_CAMERASTANDARD_STREAMMETADATAPROXY_H
#define OHOS_CAMERASTANDARD_STREAMMETADATAPROXY_H

#include <iremote_proxy.h>
#include "istream_metadata.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class StreamMetadataProxy : public IRemoteProxy<IStreamMetadata> {
public:
    explicit StreamMetadataProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamMetadata>(remote)
    {}

    virtual ~StreamMetadataProxy()
    {}

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode Release() override;

    ErrCode SetCallback(
        const sptr<IStreamMetadataCallback>& callbackFunc) override;

    ErrCode EnableMetadataType(
        const std::vector<int32_t>& metadataTypes) override;

    ErrCode DisableMetadataType(
        const std::vector<int32_t>& metadataTypes) override;

    ErrCode UnSetCallback() override;

    ErrCode AddMetadataType(
        const std::vector<int32_t>& metadataTypes) override;

    ErrCode RemoveMetadataType(
        const std::vector<int32_t>& metadataTypes) override;

private:
    static inline BrokerDelegator<StreamMetadataProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMMETADATAPROXY_H

