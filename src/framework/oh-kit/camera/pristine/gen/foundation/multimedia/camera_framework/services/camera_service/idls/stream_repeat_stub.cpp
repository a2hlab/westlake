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

#include "stream_repeat_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t StreamRepeatStub::OnRemoteRequest(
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

int32_t StreamRepeatStub::OnRemoteRequestInner(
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
    switch (static_cast<IStreamRepeatIpcCode>(code)) {
        case IStreamRepeatIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_CALLBACK: {
            sptr<IStreamRepeatCallback> callbackFunc = iface_cast<IStreamRepeatCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_ADD_DEFERRED_SURFACE: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = AddDeferredSurface(producer);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_FORK_SKETCH_STREAM_REPEAT: {
            int32_t width = data.ReadInt32();
            int32_t height = data.ReadInt32();
            sptr<IRemoteObject> sketchStream;
            float sketchRatio = data.ReadFloat();
            ErrCode errCode = ForkSketchStreamRepeat(width, height, sketchStream, sketchRatio);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(sketchStream)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_REMOVE_SKETCH_STREAM_REPEAT: {
            ErrCode errCode = RemoveSketchStreamRepeat();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_UPDATE_SKETCH_RATIO: {
            float sketchRatio = data.ReadFloat();
            ErrCode errCode = UpdateSketchRatio(sketchRatio);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_FRAME_RATE: {
            int32_t minFrameRate = data.ReadInt32();
            int32_t maxFrameRate = data.ReadInt32();
            ErrCode errCode = SetFrameRate(minFrameRate, maxFrameRate);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_ENABLE_SECURE: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableSecure(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_ENABLE_STITCHING: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableStitching(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_MIRROR: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetMirror(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_ATTACH_META_SURFACE: {
            sptr<IBufferProducer> producer = iface_cast<IBufferProducer>(data.ReadRemoteObject());
            if (producer == nullptr) {
                return ERR_INVALID_DATA;
            }

            int32_t videoMetaType = data.ReadInt32();
            ErrCode errCode = AttachMetaSurface(producer, videoMetaType);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_CAMERA_ROTATION: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            int32_t rotation = data.ReadInt32();
            ErrCode errCode = SetCameraRotation(isEnable, rotation);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_CAMERA_API: {
            uint32_t apiCompatibleVersion = data.ReadUint32();
            ErrCode errCode = SetCameraApi(apiCompatibleVersion);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_GET_MIRROR: {
            bool isEnable;
            ErrCode errCode = GetMirror(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isEnable ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_UN_SET_CALLBACK: {
            ErrCode errCode = UnSetCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_OUTPUT_SETTINGS: {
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
        case IStreamRepeatIpcCode::COMMAND_GET_SUPPORTED_VIDEO_CODEC_TYPES: {
            std::vector<int32_t> supportedVideoCodecTypes;
            ErrCode errCode = GetSupportedVideoCodecTypes(supportedVideoCodecTypes);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (supportedVideoCodecTypes.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(supportedVideoCodecTypes.size());
                for (auto it1 = supportedVideoCodecTypes.begin(); it1 != supportedVideoCodecTypes.end(); ++it1) {
                    if (!reply.WriteInt32((*it1))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_SET_BANDWIDTH_COMPRESSION: {
            bool isEnabled = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = SetBandwidthCompression(isEnabled);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IStreamRepeatIpcCode::COMMAND_REMOVE_DEFERRED_SURFACE: {
            ErrCode errCode = RemoveDeferredSurface();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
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
