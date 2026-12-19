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

#ifndef OHOS_CAMERASTANDARD_STREAMDEPTHDATAPROXY_H
#define OHOS_CAMERASTANDARD_STREAMDEPTHDATAPROXY_H

#include <iremote_proxy.h>
#include "istream_depth_data.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class StreamDepthDataProxy : public IRemoteProxy<IStreamDepthData> {
public:
    explicit StreamDepthDataProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamDepthData>(remote)
    {}

    virtual ~StreamDepthDataProxy()
    {}

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode SetCallback(
        const sptr<IStreamDepthDataCallback>& callbackFunc) override;

    ErrCode SetDataAccuracy(
        int32_t dataAccuracy) override;

    ErrCode Release() override;

    ErrCode UnSetCallback() override;

private:
    static inline BrokerDelegator<StreamDepthDataProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMDEPTHDATAPROXY_H

