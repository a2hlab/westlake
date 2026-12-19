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

#include "camera_types.h"

#include "hitrace_meter.h"
namespace OHOS {
namespace CameraStandard {

[[maybe_unused]] static constexpr int VECTOR_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int LIST_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int SET_MAX_SIZE = 102400;
[[maybe_unused]] static constexpr int MAP_MAX_SIZE = 102400;

ErrCode EffectParamBlockMarshalling(OHOS::MessageParcel& data, const EffectParam& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(EffectParam))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode EffectParamBlockUnmarshalling(OHOS::MessageParcel& data, EffectParam& dataBlock)
{
    const EffectParam *dataBlockPtr = reinterpret_cast<const EffectParam *>(data.ReadUnpadBuffer(sizeof(EffectParam)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(EffectParam), dataBlockPtr, sizeof(EffectParam)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode SketchStatusDataBlockMarshalling(OHOS::MessageParcel& data, const SketchStatusData& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(SketchStatusData))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode SketchStatusDataBlockUnmarshalling(OHOS::MessageParcel& data, SketchStatusData& dataBlock)
{
    const SketchStatusData *dataBlockPtr = reinterpret_cast<const SketchStatusData *>(data.ReadUnpadBuffer(sizeof(SketchStatusData)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(SketchStatusData), dataBlockPtr, sizeof(SketchStatusData)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CaptureEndedInfoExtBlockMarshalling(OHOS::MessageParcel& data, const CaptureEndedInfoExt& dataBlock)
{
    if (!data.WriteInt32(dataBlock.streamId)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.frameCount)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.isDeferredVideoEnhancementAvailable ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.videoId))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteUint32(dataBlock.deferredVideoEnhanceFlag)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.eisStartInfo))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.cinemaKeyPts))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CaptureEndedInfoExtBlockUnmarshalling(OHOS::MessageParcel& data, CaptureEndedInfoExt& dataBlock)
{
    dataBlock.streamId = data.ReadInt32();

    dataBlock.frameCount = data.ReadInt32();

    dataBlock.isDeferredVideoEnhancementAvailable = data.ReadInt32() == 1 ? true : false;

    std::string videoIdCp = Str16ToStr8(data.ReadString16());
    dataBlock.videoId = videoIdCp;

    dataBlock.deferredVideoEnhanceFlag = data.ReadUint32();

    std::string eisStartInfoCp = Str16ToStr8(data.ReadString16());
    dataBlock.eisStartInfo = eisStartInfoCp;

    std::string cinemaKeyPtsCp = Str16ToStr8(data.ReadString16());
    dataBlock.cinemaKeyPts = cinemaKeyPtsCp;
    return ERR_NONE;
}

ErrCode ControlCenterStatusInfoBlockMarshalling(OHOS::MessageParcel& data, const ControlCenterStatusInfo& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(ControlCenterStatusInfo))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode ControlCenterStatusInfoBlockUnmarshalling(OHOS::MessageParcel& data, ControlCenterStatusInfo& dataBlock)
{
    const ControlCenterStatusInfo *dataBlockPtr = reinterpret_cast<const ControlCenterStatusInfo *>(data.ReadUnpadBuffer(sizeof(ControlCenterStatusInfo)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(ControlCenterStatusInfo), dataBlockPtr, sizeof(ControlCenterStatusInfo)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode IpcVideoProfileBlockMarshalling(OHOS::MessageParcel& data, const IpcVideoProfile& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(IpcVideoProfile))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode IpcVideoProfileBlockUnmarshalling(OHOS::MessageParcel& data, IpcVideoProfile& dataBlock)
{
    const IpcVideoProfile *dataBlockPtr = reinterpret_cast<const IpcVideoProfile *>(data.ReadUnpadBuffer(sizeof(IpcVideoProfile)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(IpcVideoProfile), dataBlockPtr, sizeof(IpcVideoProfile)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode LocationBlockMarshalling(OHOS::MessageParcel& data, const Location& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(Location))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode LocationBlockUnmarshalling(OHOS::MessageParcel& data, Location& dataBlock)
{
    const Location *dataBlockPtr = reinterpret_cast<const Location *>(data.ReadUnpadBuffer(sizeof(Location)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(Location), dataBlockPtr, sizeof(Location)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode MovieSettingsBlockMarshalling(OHOS::MessageParcel& data, const MovieSettings& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(MovieSettings))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode MovieSettingsBlockUnmarshalling(OHOS::MessageParcel& data, MovieSettings& dataBlock)
{
    const MovieSettings *dataBlockPtr = reinterpret_cast<const MovieSettings *>(data.ReadUnpadBuffer(sizeof(MovieSettings)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(MovieSettings), dataBlockPtr, sizeof(MovieSettings)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode OutputInfoBlockMarshalling(OHOS::MessageParcel& data, const OutputInfo& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(OutputInfo))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode OutputInfoBlockUnmarshalling(OHOS::MessageParcel& data, OutputInfo& dataBlock)
{
    const OutputInfo *dataBlockPtr = reinterpret_cast<const OutputInfo *>(data.ReadUnpadBuffer(sizeof(OutputInfo)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(OutputInfo), dataBlockPtr, sizeof(OutputInfo)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode ZoomInfoBlockMarshalling(OHOS::MessageParcel& data, const ZoomInfo& dataBlock)
{
    if (!data.WriteUnpadBuffer(&dataBlock, sizeof(ZoomInfo))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode ZoomInfoBlockUnmarshalling(OHOS::MessageParcel& data, ZoomInfo& dataBlock)
{
    const ZoomInfo *dataBlockPtr = reinterpret_cast<const ZoomInfo *>(data.ReadUnpadBuffer(sizeof(ZoomInfo)));
    if (dataBlockPtr == nullptr) {
        return ERR_INVALID_DATA;
    }

    if (memcpy_s(&dataBlock, sizeof(ZoomInfo), dataBlockPtr, sizeof(ZoomInfo)) != EOK) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CaptureSessionInfoBlockMarshalling(OHOS::MessageParcel& data, const CaptureSessionInfo& dataBlock)
{
    if (!data.WriteInt32(dataBlock.sessionId)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.callerTokenId)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.cameraId))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.position)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.sessionMode)) {
        return ERR_INVALID_DATA;
    }

    if (dataBlock.outputInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(dataBlock.outputInfos.size());
    for (auto it1 = dataBlock.outputInfos.begin(); it1 != dataBlock.outputInfos.end(); ++it1) {
        if (OutputInfoBlockMarshalling(data, (*it1)) != ERR_NONE) {
            return ERR_INVALID_DATA;
        }
    }

    if (!data.WriteInt32(dataBlock.colorSpace)) {
        return ERR_INVALID_DATA;
    }

    if (ZoomInfoBlockMarshalling(data, dataBlock.zoomInfo) != ERR_NONE) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.sessionStatus ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CaptureSessionInfoBlockUnmarshalling(OHOS::MessageParcel& data, CaptureSessionInfo& dataBlock)
{
    dataBlock.sessionId = data.ReadInt32();

    dataBlock.callerTokenId = data.ReadInt32();

    std::string cameraIdCp = Str16ToStr8(data.ReadString16());
    dataBlock.cameraId = cameraIdCp;

    dataBlock.position = data.ReadInt32();

    dataBlock.sessionMode = data.ReadInt32();

    int32_t outputInfosSize = data.ReadInt32();
    if (outputInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < outputInfosSize; ++i2) {
        OutputInfo value2;
        if (OutputInfoBlockUnmarshalling(data, value2) != ERR_NONE) {
            return ERR_INVALID_DATA;
        }
        dataBlock.outputInfos.push_back(value2);
    }

    dataBlock.colorSpace = data.ReadInt32();

    if (ZoomInfoBlockUnmarshalling(data, dataBlock.zoomInfo) != ERR_NONE) {
        return ERR_INVALID_DATA;
    }

    dataBlock.sessionStatus = data.ReadInt32() == 1 ? true : false;
    return ERR_NONE;
}

ErrCode CameraStatusDataBlockMarshalling(OHOS::MessageParcel& data, const CameraStatusData& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.cameraId))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.cameraStatus)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.flashStatus)) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CameraStatusDataBlockUnmarshalling(OHOS::MessageParcel& data, CameraStatusData& dataBlock)
{
    std::string cameraIdCp = Str16ToStr8(data.ReadString16());
    dataBlock.cameraId = cameraIdCp;

    dataBlock.cameraStatus = data.ReadInt32();

    dataBlock.flashStatus = data.ReadInt32();
    return ERR_NONE;
}

ErrCode dmDeviceInfoBlockMarshalling(OHOS::MessageParcel& data, const dmDeviceInfo& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.deviceName))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.deviceTypeId)) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.networkId))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode dmDeviceInfoBlockUnmarshalling(OHOS::MessageParcel& data, dmDeviceInfo& dataBlock)
{
    std::string deviceNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.deviceName = deviceNameCp;

    dataBlock.deviceTypeId = data.ReadInt32();

    std::string networkIdCp = Str16ToStr8(data.ReadString16());
    dataBlock.networkId = networkIdCp;
    return ERR_NONE;
}

ErrCode CallerDeviceInfoBlockMarshalling(OHOS::MessageParcel& data, const CallerDeviceInfo& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.deviceId))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteString16(Str8ToStr16(dataBlock.deviceName))) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode CallerDeviceInfoBlockUnmarshalling(OHOS::MessageParcel& data, CallerDeviceInfo& dataBlock)
{
    std::string deviceIdCp = Str16ToStr8(data.ReadString16());
    dataBlock.deviceId = deviceIdCp;

    std::string deviceNameCp = Str16ToStr8(data.ReadString16());
    dataBlock.deviceName = deviceNameCp;
    return ERR_NONE;
}

ErrCode SpectrumCallerInfoBlockMarshalling(OHOS::MessageParcel& data, const SpectrumCallerInfo& dataBlock)
{
    if (!data.WriteString16(Str8ToStr16(dataBlock.cameraId))) {
        return ERR_INVALID_DATA;
    }

    if (!data.WriteInt32(dataBlock.userId)) {
        return ERR_INVALID_DATA;
    }
    return ERR_NONE;
}

ErrCode SpectrumCallerInfoBlockUnmarshalling(OHOS::MessageParcel& data, SpectrumCallerInfo& dataBlock)
{
    std::string cameraIdCp = Str16ToStr8(data.ReadString16());
    dataBlock.cameraId = cameraIdCp;

    dataBlock.userId = data.ReadInt32();
    return ERR_NONE;
}
} // namespace CameraStandard
} // namespace OHOS
