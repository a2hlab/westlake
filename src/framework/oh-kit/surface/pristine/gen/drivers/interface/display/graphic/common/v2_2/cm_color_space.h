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

#ifndef OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_2_CMCOLORSPACE_H
#define OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_2_CMCOLORSPACE_H

#include <cstdbool>
#include <cstdint>
#include "display/graphic/common/v2_1/cm_color_space.h"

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

enum CM_HDR_Metadata_Type : int32_t {
    CM_METADATA_NONE,
    CM_VIDEO_HLG,
    CM_VIDEO_HDR10,
    CM_VIDEO_HDR_VIVID,
    CM_IMAGE_HDR_VIVID_SDR = 20,
    CM_IMAGE_HDR_VIVID_GAINMAP,
    CM_IMAGE_HDR_VIVID_HDR,
    CM_IMAGE_HDR_ISO_SDR = 40,
    CM_IMAGE_HDR_ISO_GAINMAP,
    CM_IMAGE_HDR_ISO_HDR,
    CM_VIDEO_AI_HDR = 60,
    CM_VIDEO_AI_HDR_HIGH_LIGHT = 61,
    CM_VIDEO_AI_HDR_COLOR_ENHANCE = 62,
    CM_COMPONENT_EDR = 63,
    CM_IMAGE_HDR_CANVAS = 64,
};


} // V2_2
} // Common
} // Graphic
} // Display
} // HDI
} // OHOS

#endif // OHOS_HDI_DISPLAY_GRAPHIC_COMMON_V2_2_CMCOLORSPACE_H

