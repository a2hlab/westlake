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

#ifndef OHOS_MISCSERVICES_INPUTMETHODCLIENTTYPES_H
#define OHOS_MISCSERVICES_INPUTMETHODCLIENTTYPES_H

#include <cstdbool>
#include <cstdint>
#include <iremote_proxy.h>
#include <message_parcel.h>
#include <string_ex.h>

namespace OHOS {
namespace MiscServices {

struct BindImeInfo {
    int64_t pid;
    std::string bundleName;
};

ErrCode BindImeInfoBlockMarshalling(OHOS::MessageParcel &data, const BindImeInfo& dataBlock);

ErrCode BindImeInfoBlockUnmarshalling(OHOS::MessageParcel &data, BindImeInfo& dataBlock);

} // namespace MiscServices
} // namespace OHOS

#endif // OHOS_MISCSERVICES_INPUTMETHODCLIENTTYPES_H

