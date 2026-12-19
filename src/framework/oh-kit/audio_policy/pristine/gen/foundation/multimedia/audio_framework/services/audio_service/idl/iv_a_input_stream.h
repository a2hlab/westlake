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
 * See the License for the specific language governing permissions and.idlIVAInputStream.idl
 * limitations under the License.
 */

#ifndef OHOS_AUDIOSTANDARD_IVAINPUTSTREAM_H
#define OHOS_AUDIOSTANDARD_IVAINPUTSTREAM_H

#include <cstdint>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"
#include "va_device_info.h"

using OHOS::AudioStandard::VAAudioStreamProperty;
using OHOS::AudioStandard::VASharedMemInfo;

namespace OHOS {
namespace AudioStandard {

enum class IVAInputStreamIpcCode {
    COMMAND_GET_STREAM_PROPERTY = MIN_TRANSACTION_ID,
    COMMAND_REQUEST_SHARED_MEM,
    COMMAND_START,
    COMMAND_STOP,
    COMMAND_CLOSE,
    COMMAND_GET_CAPTURE_POSITION,
};

class IVAInputStream : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IVAInputStream");

    virtual ErrCode GetStreamProperty(
        VAAudioStreamProperty& streamProp) = 0;

    virtual ErrCode RequestSharedMem(
        const VASharedMemInfo& memInfo) = 0;

    virtual ErrCode Start() = 0;

    virtual ErrCode Stop() = 0;

    virtual ErrCode Close() = 0;

    virtual ErrCode GetCapturePosition(
        uint64_t& attr_1,
        uint64_t& attr_2) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B87, "AudioPolicyIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IVAINPUTSTREAM_H

