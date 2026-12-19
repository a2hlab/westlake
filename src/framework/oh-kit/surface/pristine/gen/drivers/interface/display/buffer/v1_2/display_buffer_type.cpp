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

#include "v1_2/display_buffer_type.h"
#include <hdf_core_log.h>
#include <message_parcel.h>
#include <securec.h>

namespace OHOS {
namespace HDI {
namespace Display {
namespace Buffer {
namespace V1_2 {

template<typename ElementType>
static bool ReadPodArray(MessageParcel &parcel, std::vector<ElementType> &data);
template<typename ElementType>
static bool WritePodArray(MessageParcel &parcel, const std::vector<ElementType> &data);


template<typename ElementType>
static bool ReadPodArray(MessageParcel &parcel, std::vector<ElementType> &data)
{
    data.clear();
    uint32_t size = 0;
    if (!parcel.ReadUint32(size)) {
        HDF_LOGE("%{public}s: failed to read size", __func__);
        return false;
    }

    if (size == 0) {
        return true;
    }
    size_t sz;
    bool ok = __builtin_mul_overflow(sizeof(ElementType), size, &sz);
    if (ok) { return false; }
    const ElementType *dataPtr = reinterpret_cast<const ElementType*>(parcel.ReadUnpadBuffer(sz));
    if (dataPtr == nullptr) {
        HDF_LOGI("%{public}s: failed to read data", __func__);
        return false;
    }
    data.assign(dataPtr, dataPtr + size);
    return true;
}

template<typename ElementType>
static bool WritePodArray(MessageParcel &parcel, const std::vector<ElementType> &data)
{
    if (!parcel.WriteUint32(data.size())) {
        HDF_LOGE("%{public}s: failed to write data size", __func__);
        return false;
    }
    if (data.empty()) {
        return true;
    }
    size_t sz;
    bool ok = __builtin_mul_overflow(sizeof(ElementType), data.size(), &sz);
    if (ok) { return false; }
    if (!parcel.WriteUnpadBuffer((const void*)data.data(), sz)) {
        HDF_LOGE("%{public}s: failed to write array", __func__);
        return false;
    }
    return true;
}

bool ImagePlaneBlockMarshalling(OHOS::MessageParcel& data, const OHOS::HDI::Display::Buffer::V1_2::ImagePlane& dataBlock)
{
    if (!data.WriteUnpadBuffer((const void*)&dataBlock, sizeof(OHOS::HDI::Display::Buffer::V1_2::ImagePlane))) {
        return false;
    }
    return true;
}

bool ImagePlaneBlockUnmarshalling(OHOS::MessageParcel& data, OHOS::HDI::Display::Buffer::V1_2::ImagePlane& dataBlock)
{
    const OHOS::HDI::Display::Buffer::V1_2::ImagePlane *dataBlockPtr = reinterpret_cast<const OHOS::HDI::Display::Buffer::V1_2::ImagePlane*>(data.ReadUnpadBuffer(sizeof(OHOS::HDI::Display::Buffer::V1_2::ImagePlane)));
    if (dataBlockPtr == NULL) {
        return false;
    }

    if (memcpy_s(&dataBlock, sizeof(OHOS::HDI::Display::Buffer::V1_2::ImagePlane), dataBlockPtr, sizeof(OHOS::HDI::Display::Buffer::V1_2::ImagePlane)) != EOK) {
        return false;
    }
    return true;
}

bool ImageLayoutBlockMarshalling(OHOS::MessageParcel& data, const OHOS::HDI::Display::Buffer::V1_2::ImageLayout& dataBlock)
{
    if (!data.WriteUint32(dataBlock.pixelFormat)) {
        HDF_LOGE("%{public}s: write dataBlock.pixelFormat failed!", __func__);
        return false;
    }

    if (!WritePodArray(data, dataBlock.planes)) {
        HDF_LOGE("%{public}s: failed to write dataBlock.planes", __func__);
        return false;
    }
    return true;
}

bool ImageLayoutBlockUnmarshalling(OHOS::MessageParcel& data, OHOS::HDI::Display::Buffer::V1_2::ImageLayout& dataBlock)
{
    if (!data.ReadUint32(dataBlock.pixelFormat)) {
        HDF_LOGE("%{public}s: read dataBlock.pixelFormat failed!", __func__);
        return false;
    }

    if (!ReadPodArray(data, dataBlock.planes)) {
        HDF_LOGE("%{public}s: failed to read dataBlock.planes", __func__);
        return false;
    }
    return true;
}

} // V1_2
} // Buffer
} // Display
} // HDI
} // OHOS
