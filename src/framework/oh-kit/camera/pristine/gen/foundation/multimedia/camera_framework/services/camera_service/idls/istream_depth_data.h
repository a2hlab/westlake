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

#ifndef OHOS_CAMERASTANDARD_ISTREAMDEPTHDATA_H
#define OHOS_CAMERASTANDARD_ISTREAMDEPTHDATA_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "istream_common.h"
#include "istream_depth_data_callback.h"

using OHOS::CameraStandard::IStreamCommon;

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

enum class IStreamDepthDataIpcCode {
    COMMAND_START = 0,
    COMMAND_STOP = 1,
    COMMAND_SET_CALLBACK = 2,
    COMMAND_SET_DATA_ACCURACY = 3,
    COMMAND_RELEASE = 4,
    COMMAND_UN_SET_CALLBACK = 5,
};

class IStreamDepthData : public IStreamCommon {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.CameraStandard.IStreamDepthData");

    virtual ErrCode Start() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode SetCallback(
        const sptr<IStreamDepthDataCallback>& callbackFunc) = 0;

    virtual ErrCode SetDataAccuracy(
        int32_t dataAccuracy) = 0;

    virtual ErrCode Release() = 0;

    virtual ErrCode UnSetCallback() = 0;
protected:
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_ISTREAMDEPTHDATA_H

