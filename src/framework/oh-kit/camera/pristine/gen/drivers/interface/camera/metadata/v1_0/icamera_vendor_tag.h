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

#ifndef OHOS_HDI_CAMERA_METADATA_V1_0_ICAMERAVENDORTAG_H
#define OHOS_HDI_CAMERA_METADATA_V1_0_ICAMERAVENDORTAG_H

#include <stdint.h>
#include <vector>
#include <hdf_base.h>
#include <hdi_base.h>
#include "camera/metadata/v1_0/vendor_tag_type.h"

namespace OHOS {
namespace HDI {
namespace Camera {
namespace Metadata {
namespace V1_0 {
using namespace OHOS;
using namespace OHOS::HDI;

class ICameraVendorTag : public HdiBase {
public:
    DECLARE_HDI_DESCRIPTOR(u"ohos.hdi.camera.metadata.v1_0.ICameraVendorTag");

    virtual ~ICameraVendorTag() = default;

    static sptr<OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag> Get(bool isStub = false);
    static sptr<OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag> Get(const std::string &serviceName, bool isStub = false);

    virtual int32_t GetVendorTagName(uint32_t tagId, void*& tagName) = 0;

    virtual int32_t GetVendorTagType(uint32_t tagId, int8_t& tagType) = 0;

    virtual int32_t GetAllVendorTags(std::vector<OHOS::HDI::Camera::Metadata::V1_0::VendorTag>& tagVec) = 0;

    virtual int32_t GetVersion(uint32_t& majorVer, uint32_t& minorVer)
    {
        majorVer = 1;
        minorVer = 0;
        return HDF_SUCCESS;
    }

    virtual bool IsProxy()
    {
        return false;
    }

    virtual const std::u16string GetDesc()
    {
        return metaDescriptor_;
    }
};
} // V1_0
} // Metadata
} // Camera
} // HDI
} // OHOS

#endif // OHOS_HDI_CAMERA_METADATA_V1_0_ICAMERAVENDORTAG_H

