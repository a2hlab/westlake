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

#include "camera_recorder_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t CameraRecorderStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    int32_t enterRet = CallbackEnter(code);
    if (enterRet != ERR_NONE) {
        return enterRet;
    }
    int32_t ret = OnRemoteRequestInner(code, data, reply, option);

    int32_t exitRet = CallbackExit(code, ret);
    if (exitRet != ERR_NONE) {
        return exitRet;
    }
    return ret;
}

int32_t CameraRecorderStub::OnRemoteRequestInner(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    HITRACE_METER_NAME(HITRACE_TAG_ABILITY_MANAGER, __PRETTY_FUNCTION__);
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<ICameraRecorderIpcCode>(code)) {
        case ICameraRecorderIpcCode::COMMAND_PREPARE: {
            ErrCode errCode = Prepare();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_PAUSE: {
            ErrCode errCode = Pause();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_RESUME: {
            ErrCode errCode = Resume();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_ROTATION: {
            int32_t rotation = data.ReadInt32();
            ErrCode errCode = SetRotation(rotation);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_OUTPUT_SETTINGS: {
            MovieSettings movieSettings;
            if (MovieSettingsBlockUnmarshalling(data, movieSettings) != ERR_NONE) {
                return ERR_INVALID_DATA;
            }
            ErrCode errCode = SetOutputSettings(movieSettings);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_GET_SUPPORTED_VIDEO_FILTERS: {
            std::vector<std::string> supportedVideoFilters;
            ErrCode errCode = GetSupportedVideoFilters(supportedVideoFilters);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (supportedVideoFilters.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(supportedVideoFilters.size());
                for (auto it1 = supportedVideoFilters.begin(); it1 != supportedVideoFilters.end(); ++it1) {
                    if (!reply.WriteString16(Str8ToStr16((*it1)))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_RECORDER_CALLBACK: {
            sptr<ICameraRecorderCallback> callbackFunc = iface_cast<ICameraRecorderCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetRecorderCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_VIDEO_FILTER: {
            std::string filter = Str16ToStr8(data.ReadString16());
            std::string filterParam = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetVideoFilter(filter, filterParam);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_ENABLE_MIRROR: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableMirror(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_USER_META: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::string val = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetUserMeta(key, val);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_UPDATE_PHOTO_PROXY: {
            std::string videoId = Str16ToStr8(data.ReadString16());
            int32_t videoEnhancementType = data.ReadInt32();
            ErrCode errCode = UpdatePhotoProxy(videoId, videoEnhancementType);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_RESET: {
            ErrCode errCode = Reset();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_ENABLE_VIRTUAL_APERTURE: {
            bool isVirtualApertureEnabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableVirtualAperture(isVirtualApertureEnabled);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_STOP_IN_BOOLEAN: {
            bool needWait = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = Stop(needWait);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_USER_META_IN_STRING_IN_LIST_UNSIGNED_CHAR: {
            std::string key = Str16ToStr8(data.ReadString16());
            std::vector<uint8_t> val;
            int32_t valSize = data.ReadInt32();
            if (valSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < valSize; ++i2) {
                uint8_t value2 = data.ReadUint8();
                val.push_back(value2);
            }
            ErrCode errCode = SetUserMeta(key, val);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_GET_FIRST_FRAME_TIMESTAMP: {
            int64_t firstFrameTimestamp;
            ErrCode errCode = GetFirstFrameTimestamp(firstFrameTimestamp);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt64(firstFrameTimestamp)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_SET_METADATA_STREAM: {
            sptr<IStreamMetadata> stream = iface_cast<IStreamMetadata>(data.ReadRemoteObject());
            if (stream == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetMetadataStream(stream);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case ICameraRecorderIpcCode::COMMAND_GET_DETECTED_OBJECT_LIFECYCLE_BUFFER: {
            std::vector<uint8_t> buffer;
            ErrCode errCode = GetDetectedObjectLifecycleBuffer(buffer);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (buffer.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(buffer.size());
                for (auto it3 = buffer.begin(); it3 != buffer.end(); ++it3) {
                    if (!reply.WriteUint8((*it3))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace CameraStandard
} // namespace OHOS
