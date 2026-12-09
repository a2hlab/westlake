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

#ifndef OHOS_AUDIOSTANDARD_IIPCSTREAMLISTENER_H
#define OHOS_AUDIOSTANDARD_IIPCSTREAMLISTENER_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "audio_service_types.h"
#include "hilog/log.h"

namespace OHOS {
namespace AudioStandard {
using namespace OHOS::AudioStandard;

enum class IIpcStreamListenerIpcCode {
    COMMAND_ON_OPERATION_HANDLED = 0,
    COMMAND_ON_META_DATA = 1,
    COMMAND_ON_OPERATION_HANDLED_LAZY = 2,
};

class IIpcStreamListener : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.AudioStandard.IIpcStreamListener");

    virtual ErrCode OnOperationHandled(
        int32_t operation,
        int64_t operationResult) = 0;

    virtual ErrCode OnMetaData(
        const std::vector<uint8_t>& metaData) = 0;

    virtual ErrCode OnOperationHandledLazy(
        int32_t operation,
        int64_t operationResult) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002B8B, "AudioServiceIdl"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace AudioStandard
} // namespace OHOS
#endif // OHOS_AUDIOSTANDARD_IIPCSTREAMLISTENER_H

