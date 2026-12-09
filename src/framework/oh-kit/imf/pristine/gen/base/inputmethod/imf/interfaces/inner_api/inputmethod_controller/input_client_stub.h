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

#ifndef OHOS_MISCSERVICES_INPUTCLIENTSTUB_H
#define OHOS_MISCSERVICES_INPUTCLIENTSTUB_H

#include <iremote_stub.h>
#include <securec.h>
#include "iinput_client.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

class InputClientStub : public IRemoteStub<IInputClient> {
public:
    InputClientStub(bool serialInvokeFlag = false): IRemoteStub(serialInvokeFlag){};
    int32_t OnRemoteRequest(
        uint32_t code,
        MessageParcel& data,
        MessageParcel& reply,
        MessageOption& option) override;
};
} // namespace MiscServices
} // namespace OHOS
#endif // OHOS_MISCSERVICES_INPUTCLIENTSTUB_H

