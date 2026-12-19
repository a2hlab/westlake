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

#ifndef OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_2_BUFFERHANDLEMETAKEYTYPE_H
#define OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_2_BUFFERHANDLEMETAKEYTYPE_H

#include <cstdbool>
#include <cstdint>
#include "display/graphic/common/v2_1/buffer_handle_meta_key_type.h"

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
namespace V2_2 {

using namespace OHOS;
using namespace OHOS::HDI::Display::Graphic::Common::V2_1;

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
    ATTRKEY_VIDEO_TV_PQ = 14,
    ATTRKEY_ADAPTIVE_FOV_METADATA = 15,
    ATTRKEY_VIDEO_AI_HDR_LUT = 4099,
    ATTRKEY_EXTERNAL_LOWDELAY_INFO = 4100,
    ATTRKEY_ROI_METADATA = 4101,
};

struct ExternalLowDelayInfo {
    uint32_t enhanceLayerFlag;
} __attribute__ ((aligned(8)));

bool ExternalLowDelayInfoBlockMarshalling(OHOS::MessageParcel &data, const OHOS::HDI::Display::Graphic::Common::V2_2::ExternalLowDelayInfo& dataBlock);

bool ExternalLowDelayInfoBlockUnmarshalling(OHOS::MessageParcel &data, OHOS::HDI::Display::Graphic::Common::V2_2::ExternalLowDelayInfo& dataBlock);

} // V2_2
} // Common
} // Graphic
} // Display
} // HDI
} // OHOS

#endif // OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_2_BUFFERHANDLEMETAKEYTYPE_H

