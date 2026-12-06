/*
 * Copyright (c) 2025-2026 Huawei Device Co., Ltd.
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

#ifndef OHOS_AUDIOSTANDARD_CORESERVICEPROVIDERIPCSTUB_H
#define OHOS_AUDIOSTANDARD_CORESERVICEPROVIDERIPCSTUB_H

#include <iremote_stub.h>
#include "icore_service_provider_ipc.h"

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

class CoreServiceProviderIpcStub : public IRemoteStub<ICoreServiceProviderIpc> {
public:
    CoreServiceProviderIpcStub(bool serialInvokeFlag = false): IRemoteStub(serialInvokeFlag){};
    int32_t OnRemoteRequest(
        uint32_t code,
        MessageParcel& data,
        MessageParcel& reply,
        MessageOption& option) override;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_CORESERVICEPROVIDERIPCSTUB_H

