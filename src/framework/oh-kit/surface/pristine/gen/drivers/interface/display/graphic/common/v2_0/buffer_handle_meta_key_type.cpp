/*
 * Copyright (c) 2024 Huawei Device Co., Ltd.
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

#include "v2_0/buffer_handle_meta_key_type.h"
#include <hdf_core_log.h>
#include <message_parcel.h>
#include <securec.h>

namespace OHOS {
namespace HDI {
namespace Display {
namespace Graphic {
namespace Common {
namespace V2_0 {



bool BufferHandleMetaRegionBlockMarshalling(OHOS::MessageParcel& data, const OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion& dataBlock)
{
    if (!data.WriteUnpadBuffer((const void*)&dataBlock, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion))) {
        return false;
    }
    return true;
}

bool BufferHandleMetaRegionBlockUnmarshalling(OHOS::MessageParcel& data, OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion& dataBlock)
{
    const OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion *dataBlockPtr = reinterpret_cast<const OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion*>(data.ReadUnpadBuffer(sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion)));
    if (dataBlockPtr == NULL) {
        return false;
    }

    if (memcpy_s(&dataBlock, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion), dataBlockPtr, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion)) != EOK) {
        return false;
    }
    return true;
}

bool BlobDataTypeBlockMarshalling(OHOS::MessageParcel& data, const OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType& dataBlock)
{
    if (!data.WriteUnpadBuffer((const void*)&dataBlock, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType))) {
        return false;
    }
    return true;
}

bool BlobDataTypeBlockUnmarshalling(OHOS::MessageParcel& data, OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType& dataBlock)
{
    const OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType *dataBlockPtr = reinterpret_cast<const OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType*>(data.ReadUnpadBuffer(sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType)));
    if (dataBlockPtr == NULL) {
        return false;
    }

    if (memcpy_s(&dataBlock, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType), dataBlockPtr, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType)) != EOK) {
        return false;
    }
    return true;
}

bool ExternalMetadata001BlockMarshalling(OHOS::MessageParcel& data, const OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001& dataBlock)
{
    if (!data.WriteUnpadBuffer((const void*)&dataBlock, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001))) {
        return false;
    }
    return true;
}

bool ExternalMetadata001BlockUnmarshalling(OHOS::MessageParcel& data, OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001& dataBlock)
{
    const OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001 *dataBlockPtr = reinterpret_cast<const OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001*>(data.ReadUnpadBuffer(sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001)));
    if (dataBlockPtr == NULL) {
        return false;
    }

    if (memcpy_s(&dataBlock, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001), dataBlockPtr, sizeof(OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001)) != EOK) {
        return false;
    }
    return true;
}

} // V2_0
} // Common
} // Graphic
} // Display
} // HDI
} // OHOS
