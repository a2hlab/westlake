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

#include "input_method_client_types.h"

namespace OHOS {
namespace MiscServices {

[[maybe_unused]] static constexpr int VECTOR_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int LIST_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int SET_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int MAP_MAX_SIZE = 102400;

ErrCode BindImeInfoBlockMarshalling(OHOS::MessageParcel& data, const BindImeInfo& dataBlock)
{
    if (!data.WriteInt64(dataBlock.pid)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.bundleName))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode BindImeInfoBlockUnmarshalling(OHOS::MessageParcel& data, BindImeInfo& dataBlock)
{
    dataBlock.pid = data.ReadInt64();

    std::string bundleNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.bundleName = bundleNameCp;
    return ERR_NONE;
}
} // namespace MiscServices
} // namespace OHOS
