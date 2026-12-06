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

#include "v1_2/mapper_stub.h"
#include <hdf_base.h>
#include <hdf_core_log.h>
#include <hdi_support.h>
#include <securec.h>
#include <string_ex.h>

#define HDF_LOG_TAG    mapper_stub

namespace OHOS {
namespace HDI {
namespace Display {
namespace Buffer {
namespace V1_2 {


sptr<OHOS::HDI::Display::Buffer::V1_2::IMapper> OHOS::HDI::Display::Buffer::V1_2::IMapper::Get(bool isStub)
{
    return OHOS::HDI::Display::Buffer::V1_2::IMapper::Get("mapper_service", isStub);
}

sptr<OHOS::HDI::Display::Buffer::V1_2::IMapper> OHOS::HDI::Display::Buffer::V1_2::IMapper::Get(const std::string& serviceName, bool isStub)
{
    if (!isStub) {
        return nullptr;
    }
    std::string desc = Str16ToStr8(OHOS::HDI::Display::Buffer::V1_2::IMapper::GetDescriptor());
    void *impl = LoadHdiImpl(desc.c_str(), serviceName == "mapper_service" ? "service" : serviceName.c_str());
    if (impl == nullptr) {
        HDF_LOGE("failed to load hdi impl %{public}s", desc.c_str());
        return nullptr;
    }
    return reinterpret_cast<OHOS::HDI::Display::Buffer::V1_2::IMapper *>(impl);
}


OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStub(const sptr<OHOS::HDI::Display::Buffer::V1_2::IMapper> &impl)
    : IPCObjectStub(OHOS::HDI::Display::Buffer::V1_2::IMapper::GetDescriptor()), impl_(impl)
{
}

OHOS::HDI::Display::Buffer::V1_2::MapperStub::~MapperStub()
{
    HDF_LOGI("%{public}s enter", __func__);
    ObjectCollector::GetInstance().RemoveObject(impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::OnRemoteRequest(uint32_t code, MessageParcel& data, MessageParcel& reply, MessageOption& option)
{
    switch (code) {
        case CMD_MAPPER_GET_VERSION:
            return MapperStubGetVersion(data, reply, option);
        case CMD_MAPPER_GET_IMAGE_LAYOUT:
            return MapperStubGetImageLayout(data, reply, option);
        case CMD_MAPPER_FREE_MEM:
            return MapperStubFreeMem(data, reply, option);
        case CMD_MAPPER_MMAP:
            return MapperStubMmap(data, reply, option);
        case CMD_MAPPER_UNMAP:
            return MapperStubUnmap(data, reply, option);
        case CMD_MAPPER_FLUSH_CACHE:
            return MapperStubFlushCache(data, reply, option);
        case CMD_MAPPER_INVALIDATE_CACHE:
            return MapperStubInvalidateCache(data, reply, option);
        default: {
            HDF_LOGE("%{public}s: cmd %{public}d is not supported", __func__, code);
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
        }
    }
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubGetImageLayout(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubGetImageLayout_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubFreeMem(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperStub::MapperStubFreeMem_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubMmap(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperStub::MapperStubMmap_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubUnmap(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperStub::MapperStubUnmap_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubFlushCache(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperStub::MapperStubFlushCache_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubInvalidateCache(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperStub::MapperStubInvalidateCache_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubGetVersion(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperStub::MapperStubGetVersion_(mapperData, mapperReply, mapperOption, impl_);
}

int32_t OHOS::HDI::Display::Buffer::V1_2::MapperStub::MapperStubGetImageLayout_(MessageParcel& mapperData, MessageParcel& mapperReply, MessageOption& mapperOption, sptr<OHOS::HDI::Display::Buffer::V1_2::IMapper> impl)
{
    if (mapperData.ReadInterfaceToken() != OHOS::HDI::Display::Buffer::V1_2::IMapper::GetDescriptor()) {
        HDF_LOGE("%{public}s: interface token check failed!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    sptr<NativeBuffer> handle = mapperData.ReadStrongParcelable<NativeBuffer>();

    OHOS::HDI::Display::Buffer::V1_2::ImageLayout layout;

    if (impl == nullptr) {
        HDF_LOGE("%{public}s: impl is nullptr!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    int32_t mapperRet = impl->GetImageLayout(handle, layout);
    if (mapperRet != HDF_SUCCESS) {
        HDF_LOGD("%{public}s failed, error code is %{public}d", __func__, mapperRet);
        return mapperRet;
    }

    if (!OHOS::HDI::Display::Buffer::V1_2::ImageLayoutBlockMarshalling(mapperReply, layout)) {
        HDF_LOGE("%{public}s: write layout failed!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    return mapperRet;
}
} // V1_2
} // Buffer
} // Display
} // HDI
} // OHOS
