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

#ifndef OHOS_CAMERASTANDARD_STREAMREPEATPROXY_H
#define OHOS_CAMERASTANDARD_STREAMREPEATPROXY_H

#include <iremote_proxy.h>
#include <securec.h>
#include "istream_repeat.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

class StreamRepeatProxy : public IRemoteProxy<IStreamRepeat> {
public:
    explicit StreamRepeatProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IStreamRepeat>(remote)
    {}

    virtual ~StreamRepeatProxy()
    {}

    ErrCode Start() override;

    ErrCode Stop() override;

    ErrCode SetCallback(
        const sptr<IStreamRepeatCallback>& callbackFunc) override;

    ErrCode Release() override;

    ErrCode AddDeferredSurface(
        const sptr<IBufferProducer>& producer) override;

    ErrCode ForkSketchStreamRepeat(
        int32_t width,
        int32_t height,
        sptr<IRemoteObject>& sketchStream,
        float sketchRatio) override;

    ErrCode RemoveSketchStreamRepeat() override;

    ErrCode UpdateSketchRatio(
        float sketchRatio) override;

    ErrCode SetFrameRate(
        int32_t minFrameRate,
        int32_t maxFrameRate) override;

    ErrCode EnableSecure(
        bool isEnable) override;

    ErrCode EnableStitching(
        bool isEnable) override;

    ErrCode SetMirror(
        bool isEnable) override;

    ErrCode AttachMetaSurface(
        const sptr<IBufferProducer>& producer,
        int32_t videoMetaType) override;

    ErrCode SetCameraRotation(
        bool isEnable,
        int32_t rotation) override;

    ErrCode SetCameraApi(
        uint32_t apiCompatibleVersion) override;

    ErrCode GetMirror(
        bool& isEnable) override;

    ErrCode UnSetCallback() override;

    ErrCode SetOutputSettings(
        const MovieSettings& movieSettings) override;

    ErrCode GetSupportedVideoCodecTypes(
        std::vector<int32_t>& supportedVideoCodecTypes) override;

    ErrCode SetBandwidthCompression(
        bool isEnabled) override;

    ErrCode RemoveDeferredSurface() override;

private:
    static inline BrokerDelegator<StreamRepeatProxy> delegator_;
};
} // namespace CameraStandard
} // namespace OHOS
#endif // OHOS_CAMERASTANDARD_STREAMREPEATPROXY_H

