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

#include "v1_0/icamera_vendor_tag.h"
#include <hdf_core_log.h>
#include <hdi_support.h>
#include <string_ex.h>

#define HDF_LOG_TAG    camera_vendor_tag_proxy

namespace OHOS {
namespace HDI {
namespace Camera {
namespace Metadata {
namespace V1_0 {
sptr<OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag> OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag::Get(bool isStub)
{
    return ICameraVendorTag::Get("camera_vendor_tag_service", isStub);
}

sptr<OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag> ICameraVendorTag::Get(const std::string &serviceName, bool isStub)
{
    if (isStub) {
        std::string desc = Str16ToStr8(OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag::GetDescriptor());
        std::string svrName = (serviceName == "camera_vendor_tag_service") ? "service" : serviceName;
        sptr<OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag> impl = \
            reinterpret_cast<OHOS::HDI::Camera::Metadata::V1_0::ICameraVendorTag *>(LoadHdiImpl(desc.c_str(), svrName.c_str()));
        if (impl == nullptr) {
            HDF_LOGE("failed to load hdi impl %{public}s", desc.data());
            return nullptr;
        }
        uint32_t serMajorVer = 0;
        uint32_t serMinorVer = 0;
        int32_t cameraVendorTagRet = impl->GetVersion(serMajorVer, serMinorVer);
        if (cameraVendorTagRet != HDF_SUCCESS) {
            HDF_LOGE("%{public}s: get version failed!", __func__);
            return nullptr;
        }

        if (serMajorVer != 1) {
            HDF_LOGE("%{public}s:check version failed! version of service:%{public}u.%{public}u, version of client:1.0", __func__, serMajorVer, serMinorVer);
            return nullptr;
        }
        if (serMinorVer < 0) {
            HDF_LOGE("%{public}s:check Minor version failed! "
                "client minor version(0) should be less or equal to implementation minor version(%{public}u).", __func__, serMinorVer);
            return nullptr;
        }

        return impl;
    }

    return nullptr;
}

} // V1_0
} // Metadata
} // Camera
} // HDI
} // OHOS
