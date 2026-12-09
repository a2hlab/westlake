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

#include "audio_service_types.h"

#include "hitrace_meter.h"
#include "hilog/log.h"
using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace AudioStandard {

[[maybe_unused]] static constexpr int VECTOR_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int LIST_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int SET_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int MAP_MAX_SIZE = 102400;

ErrCode StringPairBlockMarshalling(OHOS::MessageParcel& data, const StringPair& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.firstParam))) {
        HiLog::Error(AUDIOSERVICETYPES_LABEL, "Write [dataBlock.firstParam] failed!");
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.secondParam))) {
        HiLog::Error(AUDIOSERVICETYPES_LABEL, "Write [dataBlock.secondParam] failed!");
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode StringPairBlockUnmarshalling(OHOS::MessageParcel& data, StringPair& dataBlock)
{
    std::string firstParamCp = Str16ToStr8(data.ReadString16());
    dataBlock.firstParam = firstParamCp;

    std::string secondParamCp = Str16ToStr8(data.ReadString16());
    dataBlock.secondParam = secondParamCp;
    return ERR_NONE;
}

ErrCode IntPairBlockMarshalling(OHOS::MessageParcel& data, const IntPair& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(IntPair))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode IntPairBlockUnmarshalling(OHOS::MessageParcel& data, IntPair& dataBlock)
{
    const IntPair *dataBlockPtr = reinterpret_cast<const IntPair *>(data.ReadUnpadBuffer(sizeof(IntPair)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(IntPair), dataBlockPtr, sizeof(IntPair)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}
} // namespace AudioStandard
} // namespace OHOS
