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

#ifndef OHOS_AUDIOSTANDARD_AUDIOSERVICETYPES_H
#define OHOS_AUDIOSTANDARD_AUDIOSERVICETYPES_H

#include <cstdbool>
#include <cstdint>
#include <iremote_proxy.h>
#include <message_parcel.h>
#include <securec.h>
#include <string_ex.h>
#include "hilog/log.h"
static constexpr OHOS::HiviewDFX::HiLogLabel AUDIOSERVICETYPES_LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};

namespace OHOS {
namespace AudioStandard {

struct StringPair {
    std::string firstParam;
    std::string secondParam;
};

struct IntPair {
    int32_t firstParam;
    int32_t secondParam;
};

ErrCode StringPairBlockMarshalling(OHOS::MessageParcel &data, const StringPair& dataBlock);

ErrCode StringPairBlockUnmarshalling(OHOS::MessageParcel &data, StringPair& dataBlock);

ErrCode IntPairBlockMarshalling(OHOS::MessageParcel &data, const IntPair& dataBlock);

ErrCode IntPairBlockUnmarshalling(OHOS::MessageParcel &data, IntPair& dataBlock);

} // namespace AudioStandard
} // namespace OHOS

#endif // OHOS_AUDIOSTANDARD_AUDIOSERVICETYPES_H

