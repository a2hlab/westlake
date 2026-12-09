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

#ifndef OHOS_CAMERASTANDARD_ISTREAMMETADATA_H
#define OHOS_CAMERASTANDARD_ISTREAMMETADATA_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "istream_common.h"
#include "istream_metadata_callback.h"

using OHOS::CameraStandard::IStreamCommon;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class IStreamMetadataIpcCode {
    COMMAND_START = 0,
    COMMAND_STOP = 1,
    COMMAND_RELEASE = 2,
    COMMAND_SET_CALLBACK = 3,
    COMMAND_ENABLE_METADATA_TYPE = 4,
    COMMAND_DISABLE_METADATA_TYPE = 5,
    COMMAND_UN_SET_CALLBACK = 6,
    COMMAND_ADD_METADATA_TYPE = 7,
    COMMAND_REMOVE_METADATA_TYPE = 8,
};

class IStreamMetadata : public IStreamCommon {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IStreamMetadata");

    virtual ErrCode Start() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode SetCallback(
        const sptr<IStreamMetadataCallback>& callbackFunc) = 0;

    virtual ErrCode EnableMetadataType(
        const std::vector<int32_t>& metadataTypes) = 0;

    virtual ErrCode DisableMetadataType(
        const std::vector<int32_t>& metadataTypes) = 0;

    virtual ErrCode UnSetCallback() = 0;

    virtual ErrCode AddMetadataType(
        const std::vector<int32_t>& metadataTypes) = 0;

    virtual ErrCode RemoveMetadataType(
        const std::vector<int32_t>& metadataTypes) = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ISTREAMMETADATA_H

