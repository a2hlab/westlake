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

#include "v1_3/mapper_service.h"
#include <hdf_base.h>

#define HDF_LOG_TAG    mapper_service

namespace OHOS {
namespace HDI {
namespace Display {
namespace Buffer {
namespace V1_3 {
extern "C" IMapper *MapperImplGetInstance(void)
{
    return new (std::nothrow) MapperService();
}

int32_t MapperService::AllocMem(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info, sptr<NativeBuffer>& handle)
{
    return HDF_SUCCESS;
}

int32_t MapperService::ReAllocMem(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info,
     const sptr<NativeBuffer>& inHandle, sptr<NativeBuffer>& outHandle)
{
    return HDF_SUCCESS;
}

int32_t MapperService::IsSupportAllocPassthrough(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info)
{
    return HDF_SUCCESS;
}

int32_t MapperService::GetImageLayout(const sptr<NativeBuffer>& handle,
     OHOS::HDI::Display::Buffer::V1_2::ImageLayout& layout)
{
    return HDF_SUCCESS;
}

int32_t MapperService::FreeMem(const sptr<NativeBuffer>& handle)
{
    return HDF_SUCCESS;
}

int32_t MapperService::Mmap(const sptr<NativeBuffer>& handle)
{
    return HDF_SUCCESS;
}

int32_t MapperService::Unmap(const sptr<NativeBuffer>& handle)
{
    return HDF_SUCCESS;
}

int32_t MapperService::FlushCache(const sptr<NativeBuffer>& handle)
{
    return HDF_SUCCESS;
}

int32_t MapperService::InvalidateCache(const sptr<NativeBuffer>& handle)
{
    return HDF_SUCCESS;
}

} // V1_3
} // Buffer
} // Display
} // HDI
} // OHOS
