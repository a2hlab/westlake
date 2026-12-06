/*
 * Copyright (c) 2025-2025 Huawei Device Co., Ltd.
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

#include "movie_file_output_stub.h"
#include "hitrace_meter.h"

namespace OHOS {
namespace CameraStandard {
using namespace OHOS::CameraStandard;

int32_t MovieFileOutputStub::OnRemoteRequest(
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

int32_t MovieFileOutputStub::OnRemoteRequestInner(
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
    switch (static_cast<IMovieFileOutputIpcCode>(code)) {
        case IMovieFileOutputIpcCode::COMMAND_START: {
            ErrCode errCode = Start();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_STOP: {
            ErrCode errCode = Stop();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_PAUSE: {
            ErrCode errCode = Pause();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_RESUME: {
            ErrCode errCode = Resume();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_SET_OUTPUT_SETTINGS: {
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
        case IMovieFileOutputIpcCode::COMMAND_GET_SUPPORTED_VIDEO_FILTERS: {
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
        case IMovieFileOutputIpcCode::COMMAND_SET_MOVIE_FILE_OUTPUT_CALLBACK: {
            sptr<IMovieFileOutputCallback> callbackFunc = iface_cast<IMovieFileOutputCallback>(data.ReadRemoteObject());
            if (callbackFunc == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetMovieFileOutputCallback(callbackFunc);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_UNSET_MOVIE_FILE_OUTPUT_CALLBACK: {
            ErrCode errCode = UnsetMovieFileOutputCallback();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_ADD_VIDEO_FILTER: {
            std::string filter = Str16ToStr8(data.ReadString16());
            std::string filterParam = Str16ToStr8(data.ReadString16());
            ErrCode errCode = AddVideoFilter(filter, filterParam);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_REMOVE_VIDEO_FILTER: {
            std::string filter = Str16ToStr8(data.ReadString16());
            ErrCode errCode = RemoveVideoFilter(filter);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_ENABLE_MIRROR: {
            bool isEnable = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = EnableMirror(isEnable);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_IS_MIRROR_ENABLED: {
            bool isEnable;
            ErrCode errCode = IsMirrorEnabled(isEnable);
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
        case IMovieFileOutputIpcCode::COMMAND_RELEASE: {
            ErrCode errCode = Release();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IMovieFileOutputIpcCode::COMMAND_GET_SUPPORTED_VIDEO_CAPABILITY: {
            int32_t videoCodecType = data.ReadInt32();
            std::shared_ptr<MediaCapabilityProxy> mediaCapability;
            ErrCode errCode = GetSupportedVideoCapability(videoCodecType, mediaCapability);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(mediaCapability.get())) {
                    return ERR_INVALID_DATA;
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
