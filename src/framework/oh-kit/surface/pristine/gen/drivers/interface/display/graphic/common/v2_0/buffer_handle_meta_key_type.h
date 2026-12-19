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

#ifndef OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_0_BUFFERHANDLEMETAKEYTYPE_H
#define OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_0_BUFFERHANDLEMETAKEYTYPE_H

#include <cstdbool>
#include <cstdint>

#ifndef HDI_BUFF_MAX_SIZE
#define HDI_BUFF_MAX_SIZE (1024 * 200)
#endif

#ifndef HDI_VECTOR_MAX_SIZE
#define HDI_VECTOR_MAX_SIZE 102400000
#endif

#ifndef HDI_MAP_MAX_SIZE
#define HDI_MAP_MAX_SIZE 102400000
#endif

#ifndef HDI_CHECK_VALUE_RETURN
#define HDI_CHECK_VALUE_RETURN(lv, compare, rv, ret) do { \
    if ((lv) compare (rv)) { \
        return ret; \
    } \
} while (false)
#endif

#ifndef HDI_CHECK_VALUE_RET_GOTO
#define HDI_CHECK_VALUE_RET_GOTO(lv, compare, rv, ret, value, table) do { \
    if ((lv) compare (rv)) { \
        ret = value; \
        goto table; \
    } \
} while (false)
#endif

namespace OHOS {
class MessageParcel;
}

namespace OHOS {
namespace HDI {
namespace Display {
namespace Graphic {
namespace Common {
namespace V2_0 {

using namespace OHOS;

struct BufferHandleMetaRegion {
    uint32_t left;
    uint32_t top;
    uint32_t width;
    uint32_t height;
} __attribute__ ((aligned(8)));

enum BufferHandleAttrKey : int32_t {
    ATTRKEY_COLORSPACE_INFO = 1,
    ATTRKEY_COLORSPACE_TYPE,
    ATTRKEY_HDR_METADATA_TYPE,
    ATTRKEY_HDR_STATIC_METADATA,
    ATTRKEY_HDR_DYNAMIC_METADATA,
    ATTRKEY_HDR_PROCESSED,
    ATTRKEY_CROP_REGION,
    ATTRKEY_EXPECT_FPS,
    ATTRKEY_DATA_ACCESS,
    ATTRKEY_REQUEST_ACCESS_TYPE = 10,
    ATTRKEY_ACCESS_TYPE = 11,
    ATTRKEY_FORCE_GLOBAL_ALPHA = 12,
    ATTRKEY_VIDEO_DECODER_MV = 13,
    ATTRKEY_GPU_DIRTY_REGION = 17,
    ATTRKEY_VENDOR_EXT_START = 2048,
    ATTRKEY_OEM_EXT_START = 4096,
    ATTRKEY_EXTERNAL_METADATA_001 = 4097,
    ATTRKEY_EXTERNAL_METADATA_002 = 4098,
    ATTRKEY_END = 8192,
};

enum HebcAccessType : int32_t {
    HEBC_ACCESS_UNINIT = 0,
    HEBC_ACCESS_CPU_ACCESS,
    HEBC_ACCESS_HW_ONLY,
};

enum CacheOption : int32_t {
    CACHE_NOOP = 0x0,
    CACHE_INVALIDATE,
    CACHE_FLUSH,
};

struct BlobDataType {
    uint64_t vaddr;
    uint32_t offset;
    uint32_t length;
    uint32_t capacity;
    OHOS::HDI::Display::Graphic::Common::V2_0::CacheOption cacheOp;
} __attribute__ ((aligned(8)));

struct ExternalMetadata001 {
    uint32_t sliceNum;
    uint32_t srcEvent;
    uint32_t dstEvent;
    uint32_t hasGamma;
    uint32_t alignment;
    uint32_t isHtsEnable;
    uint32_t uvOrder;
    uint32_t actualSliceNum;
} __attribute__ ((aligned(8)));

bool BufferHandleMetaRegionBlockMarshalling(OHOS::MessageParcel &data, const OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion& dataBlock);

bool BufferHandleMetaRegionBlockUnmarshalling(OHOS::MessageParcel &data, OHOS::HDI::Display::Graphic::Common::V2_0::BufferHandleMetaRegion& dataBlock);

bool BlobDataTypeBlockMarshalling(OHOS::MessageParcel &data, const OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType& dataBlock);

bool BlobDataTypeBlockUnmarshalling(OHOS::MessageParcel &data, OHOS::HDI::Display::Graphic::Common::V2_0::BlobDataType& dataBlock);

bool ExternalMetadata001BlockMarshalling(OHOS::MessageParcel &data, const OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001& dataBlock);

bool ExternalMetadata001BlockUnmarshalling(OHOS::MessageParcel &data, OHOS::HDI::Display::Graphic::Common::V2_0::ExternalMetadata001& dataBlock);

} // V2_0
} // Common
} // Graphic
} // Display
} // HDI
} // OHOS

#endif // OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_0_BUFFERHANDLEMETAKEYTYPE_H

