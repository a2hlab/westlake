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

#include "v1_3/mapper_proxy.h"
#include <hdf_base.h>
#include <hdf_core_log.h>
#include <hdi_support.h>
#include <iservmgr_hdi.h>
#include <message_option.h>
#include <message_parcel.h>
#include <string_ex.h>

#define HDF_LOG_TAG    mapper_proxy

namespace OHOS {
namespace HDI {
namespace Display {
namespace Buffer {
namespace V1_3 {


template<typename ChildType, typename ParentType>
static sptr<ChildType> CastFromTemplate(const sptr<ParentType> &parent)
{
    if (parent == nullptr) {
        HDF_LOGE("%{public}s:parent is nullptr!", __func__);
        return nullptr;
    }

    if (!parent->IsProxy()) {
        HDF_LOGE("%{public}s:not proxy, not support castfrom!", __func__);
        return nullptr;
    }

    sptr<IRemoteObject> remote = OHOS::HDI::hdi_objcast<ParentType>(parent);
    if (remote == nullptr) {
        HDF_LOGE("%{public}s:hdi_objcast failed!", __func__);
        return nullptr;
    }

    sptr<ChildType> proxy = OHOS::HDI::hdi_facecast<ChildType>(remote);
    if (proxy == nullptr) {
        HDF_LOGE("%{public}s:hdi_facecast failed!", __func__);
        return nullptr;
    }

    uint32_t serMajorVer = 0;
    uint32_t serMinorVer = 0;
    int32_t mapperRet = proxy->GetVersion(serMajorVer, serMinorVer);
    if (mapperRet != HDF_SUCCESS) {
        HDF_LOGE("%{public}s:get version failed!", __func__);
        return nullptr;
    }

    if (serMajorVer != 1) {
        HDF_LOGE("%{public}s:check version failed! version of service:%{public}u.%{public}u, version of client:1.3", __func__, serMajorVer, serMinorVer);
        return nullptr;
    }
    if (serMinorVer < 3) {
        HDF_LOGE("%{public}s:check Minor version failed! "
            "client minor version(3) should be less or equal to server minor version(%{public}u).", __func__, serMinorVer);
        return nullptr;
    }


    return proxy;
}

sptr<OHOS::HDI::Display::Buffer::V1_3::IMapper> OHOS::HDI::Display::Buffer::V1_3::IMapper::Get(bool isStub)
{
    return IMapper::Get("mapper_service", isStub);
}

sptr<OHOS::HDI::Display::Buffer::V1_3::IMapper> OHOS::HDI::Display::Buffer::V1_3::IMapper::Get(const std::string& serviceName, bool isStub)
{
    if (isStub) {
        std::string desc = Str16ToStr8(OHOS::HDI::Display::Buffer::V1_3::IMapper::GetDescriptor());
        std::string svrName = (serviceName == "mapper_service") ? "service" : serviceName;
        sptr<OHOS::HDI::Display::Buffer::V1_3::IMapper> impl = \
            reinterpret_cast<OHOS::HDI::Display::Buffer::V1_3::IMapper *>(LoadHdiImpl(desc.c_str(), svrName.c_str()));
        if (impl == nullptr) {
            HDF_LOGE("failed to load hdi impl %{public}s", desc.data());
            return nullptr;
        }
        uint32_t serMajorVer = 0;
        uint32_t serMinorVer = 0;
        int32_t mapperRet = impl->GetVersion(serMajorVer, serMinorVer);
        if (mapperRet != HDF_SUCCESS) {
            HDF_LOGE("%{public}s: get version failed!", __func__);
            return nullptr;
        }

        if (serMajorVer != 1) {
            HDF_LOGE("%{public}s:check version failed! version of service:%{public}u.%{public}u, version of client:1.3", __func__, serMajorVer, serMinorVer);
            return nullptr;
        }
        if (serMinorVer < 3) {
            HDF_LOGE("%{public}s:check Minor version failed! "
                "client minor version(3) should be less or equal to implementation minor version(%{public}u).", __func__, serMinorVer);
            return nullptr;
        }

        return impl;
    }

    using namespace OHOS::HDI::ServiceManager::V1_0;
    auto servMgr = IServiceManager::Get();
    if (servMgr == nullptr) {
        HDF_LOGE("%{public}s:get IServiceManager failed!", __func__);
        return nullptr;
    }

    sptr<IRemoteObject> remote = servMgr->GetService(serviceName.c_str());
    if (remote == nullptr) {
        HDF_LOGE("%{public}s:get remote object failed!", __func__);
        return nullptr;
    }

    sptr<OHOS::HDI::Display::Buffer::V1_3::MapperProxy> proxy = new OHOS::HDI::Display::Buffer::V1_3::MapperProxy(remote);
    if (proxy == nullptr) {
        HDF_LOGE("%{public}s:iface_cast failed!", __func__);
        return nullptr;
    }

    proxy->servMgr_ = OHOS::HDI::hdi_objcast<IServiceManager>(servMgr);
    proxy->deathRecipient_ = new OHOS::HDI::Display::Buffer::V1_3::MapperProxy::IServiceManagerDeathRecipient(proxy);
    proxy->servMgr_->AddDeathRecipient(proxy->deathRecipient_);
    proxy->isReconnected_ = false;
    proxy->serviceName_ = serviceName;
    uint32_t serMajorVer = 0;
    uint32_t serMinorVer = 0;
    int32_t mapperRet = proxy->GetVersion(serMajorVer, serMinorVer);
    if (mapperRet != HDF_SUCCESS) {
        HDF_LOGE("%{public}s:get version failed!", __func__);
        return nullptr;
    }

    if (serMajorVer != 1) {
        HDF_LOGE("%{public}s:check version failed! version of service:%{public}u.%{public}u, version of client:1.3", __func__, serMajorVer, serMinorVer);
        return nullptr;
    }

    if (serMinorVer < 3) {
        HDF_LOGE("%{public}s:check Minor version failed! "
            "client minor version(3) should be less or equal to server minor version(%{public}u).", __func__, serMinorVer);
        return nullptr;
    }

    return proxy;
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::Reconnect(
    sptr<OHOS::HDI::Display::Buffer::V1_3::MapperProxy> proxy) 
{
    if (proxy == nullptr) {
        HDF_LOGW("Reconnect failed : input proxy is null");
        return HDF_FAILURE;
    }
    using namespace OHOS::HDI::ServiceManager::V1_0;
    proxy->isReconnected_ = false;
    auto iServMgr = IServiceManager::Get();
    if (iServMgr == nullptr) {
        HDF_LOGW("Reconnect failed : iServMgr is null");
        return HDF_FAILURE;
    };
    proxy->reconnectRemote_ = iServMgr->GetService(proxy->serviceName_.c_str());
    if (proxy->reconnectRemote_ == nullptr) {
        HDF_LOGW("Reconnect failed : reconnectRemote_ is null");
        return HDF_FAILURE;
    }
    proxy->servMgr_ = OHOS::HDI::hdi_objcast<IServiceManager>(iServMgr);
    if (proxy->servMgr_ == nullptr) {
        HDF_LOGE("%{public}s:get IServiceManager failed!", __func__);
        return HDF_FAILURE;
    }
    proxy->servMgr_->AddDeathRecipient(
        new OHOS::HDI::Display::Buffer::V1_3::MapperProxy::IServiceManagerDeathRecipient(proxy));
    proxy->isReconnected_ = true;
    return HDF_SUCCESS;
}

sptr<OHOS::HDI::Display::Buffer::V1_3::IMapper> OHOS::HDI::Display::Buffer::V1_3::IMapper::CastFrom(const sptr<OHOS::HDI::Display::Buffer::V1_2::IMapper> &parent)
{
    return CastFromTemplate<OHOS::HDI::Display::Buffer::V1_3::IMapper, OHOS::HDI::Display::Buffer::V1_2::IMapper>(parent);
}

sptr<OHOS::HDI::Display::Buffer::V1_3::IMapper> OHOS::HDI::Display::Buffer::V1_3::IMapper::CastFrom(const sptr<OHOS::HDI::Display::Buffer::V1_0::IMapper> &parent)
{
    return CastFromTemplate<OHOS::HDI::Display::Buffer::V1_3::IMapper, OHOS::HDI::Display::Buffer::V1_0::IMapper>(parent);
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::AllocMem(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info,
     sptr<NativeBuffer>& handle)
{
    return OHOS::HDI::Display::Buffer::V1_3::MapperProxy::AllocMem_(info, handle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::ReAllocMem(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info, const sptr<NativeBuffer>& inHandle, sptr<NativeBuffer>& outHandle)
{
    return OHOS::HDI::Display::Buffer::V1_3::MapperProxy::ReAllocMem_(info, inHandle, outHandle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::IsSupportAllocPassthrough(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info)
{
    return OHOS::HDI::Display::Buffer::V1_3::MapperProxy::IsSupportAllocPassthrough_(info, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::GetImageLayout(const sptr<NativeBuffer>& handle,
     OHOS::HDI::Display::Buffer::V1_2::ImageLayout& layout)
{
    return OHOS::HDI::Display::Buffer::V1_2::MapperProxy::GetImageLayout_(handle, layout, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::FreeMem(const sptr<NativeBuffer>& handle)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperProxy::FreeMem_(handle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::Mmap(const sptr<NativeBuffer>& handle)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperProxy::Mmap_(handle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::Unmap(const sptr<NativeBuffer>& handle)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperProxy::Unmap_(handle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::FlushCache(const sptr<NativeBuffer>& handle)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperProxy::FlushCache_(handle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::InvalidateCache(const sptr<NativeBuffer>& handle)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperProxy::InvalidateCache_(handle, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::GetVersion(uint32_t& majorVer, uint32_t& minorVer)
{
    return OHOS::HDI::Display::Buffer::V1_0::MapperProxy::GetVersion_(majorVer, minorVer, GetCurrentRemote());
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::AllocMem_(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info, sptr<NativeBuffer>& handle, const sptr<IRemoteObject> remote)
{
    MessageParcel mapperData;
    MessageParcel mapperReply;
    MessageOption mapperOption(MessageOption::TF_SYNC);

    if (!mapperData.WriteInterfaceToken(OHOS::HDI::Display::Buffer::V1_3::IMapper::GetDescriptor())) {
        HDF_LOGE("%{public}s: failed to write interface descriptor!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (!OHOS::HDI::Display::Buffer::V1_0::AllocInfoBlockMarshalling(mapperData, info)) {
        HDF_LOGE("%{public}s: write info failed!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (remote == nullptr) {
        HDF_LOGE("%{public}s: invalid remote object!", __func__);
        return HDF_ERR_INVALID_OBJECT;
    }

    int32_t mapperRet = remote->SendRequest(CMD_MAPPER_ALLOC_MEM, mapperData, mapperReply, mapperOption);
    if (mapperRet != HDF_SUCCESS) {
        HDF_LOGE("%{public}s failed, error code is %{public}d", __func__, mapperRet);
        return mapperRet;
    }

    handle = mapperReply.ReadStrongParcelable<NativeBuffer>();

    return mapperRet;
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::ReAllocMem_(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info, const sptr<NativeBuffer>& inHandle, sptr<NativeBuffer>& outHandle, const sptr<IRemoteObject> remote)
{
    MessageParcel mapperData;
    MessageParcel mapperReply;
    MessageOption mapperOption(MessageOption::TF_SYNC);

    if (!mapperData.WriteInterfaceToken(OHOS::HDI::Display::Buffer::V1_3::IMapper::GetDescriptor())) {
        HDF_LOGE("%{public}s: failed to write interface descriptor!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (!OHOS::HDI::Display::Buffer::V1_0::AllocInfoBlockMarshalling(mapperData, info)) {
        HDF_LOGE("%{public}s: write info failed!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (!mapperData.WriteStrongParcelable(inHandle)) {
        HDF_LOGE("%{public}s: failed to write inHandle", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (remote == nullptr) {
        HDF_LOGE("%{public}s: invalid remote object!", __func__);
        return HDF_ERR_INVALID_OBJECT;
    }

    int32_t mapperRet = remote->SendRequest(CMD_MAPPER_RE_ALLOC_MEM, mapperData, mapperReply, mapperOption);
    if (mapperRet != HDF_SUCCESS) {
        HDF_LOGE("%{public}s failed, error code is %{public}d", __func__, mapperRet);
        return mapperRet;
    }

    outHandle = mapperReply.ReadStrongParcelable<NativeBuffer>();

    return mapperRet;
}

int32_t OHOS::HDI::Display::Buffer::V1_3::MapperProxy::IsSupportAllocPassthrough_(const OHOS::HDI::Display::Buffer::V1_0::AllocInfo& info, const sptr<IRemoteObject> remote)
{
    MessageParcel mapperData;
    MessageParcel mapperReply;
    MessageOption mapperOption(MessageOption::TF_SYNC);

    if (!mapperData.WriteInterfaceToken(OHOS::HDI::Display::Buffer::V1_3::IMapper::GetDescriptor())) {
        HDF_LOGE("%{public}s: failed to write interface descriptor!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (!OHOS::HDI::Display::Buffer::V1_0::AllocInfoBlockMarshalling(mapperData, info)) {
        HDF_LOGE("%{public}s: write info failed!", __func__);
        return HDF_ERR_INVALID_PARAM;
    }

    if (remote == nullptr) {
        HDF_LOGE("%{public}s: invalid remote object!", __func__);
        return HDF_ERR_INVALID_OBJECT;
    }

    int32_t mapperRet = remote->SendRequest(CMD_MAPPER_IS_SUPPORT_ALLOC_PASSTHROUGH, mapperData, mapperReply, mapperOption);
    if (mapperRet != HDF_SUCCESS) {
        HDF_LOGE("%{public}s failed, error code is %{public}d", __func__, mapperRet);
        return mapperRet;
    }

    return mapperRet;
}

} // V1_3
} // Buffer
} // Display
} // HDI
} // OHOS
