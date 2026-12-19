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

#ifndef OHOS_ROSEN_IMOCKSESSIONMANAGERINTERFACE_H
#define OHOS_ROSEN_IMOCKSESSIONMANAGERINTERFACE_H

#include <cstdint>
#include <unordered_map>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"

namespace OHOS {
namespace Rosen {

enum class IMockSessionManagerInterfaceIpcCode {
    COMMAND_GET_SESSION_MANAGER_SERVICE = 0,
    COMMAND_GET_SESSION_MANAGER_SERVICE_BY_USER_ID,
    COMMAND_GET_SCREEN_SESSION_MANAGER_LITE,
    COMMAND_NOTIFY_SCENE_BOARD_AVAILABLE,
    COMMAND_REGISTER_S_M_S_RECOVER_LISTENER,
    COMMAND_UNREGISTER_S_M_S_RECOVER_LISTENER,
    COMMAND_SET_SNAPSHOT_SKIP_BY_USER_ID_AND_BUNDLE_NAMES,
    COMMAND_SET_SNAPSHOT_SKIP_BY_ID_NAMES_MAP,
    COMMAND_GET_SCENE_SESSION_MANAGER_LITE_BY_CLIENT,
    COMMAND_GET_SCENE_SESSION_MANAGER_BY_CLIENT,
    COMMAND_NOTIFY_SET_SPECIFIC_WINDOW_Z_INDEX,
    COMMAND_GET_ACTIVE_USER_IDS,
};

class IMockSessionManagerInterface : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.IMockSessionManager");

    virtual ErrCode GetSessionManagerService(
        sptr<IRemoteObject>& sessionManageService) = 0;

    virtual ErrCode GetSessionManagerServiceByUserId(
        int32_t userId,
        sptr<IRemoteObject>& sessionManageService) = 0;

    virtual ErrCode GetScreenSessionManagerLite(
        sptr<IRemoteObject>& screenSessionManagerLite) = 0;

    virtual ErrCode NotifySceneBoardAvailable() = 0;

    virtual ErrCode RegisterSMSRecoverListener(
        int32_t userId,
        bool isLite,
        const sptr<IRemoteObject>& listener) = 0;

    virtual ErrCode UnregisterSMSRecoverListener(
        int32_t userId,
        bool isLite) = 0;

    virtual ErrCode SetSnapshotSkipByUserIdAndBundleNames(
        int32_t userId,
        const std::vector<std::string>& bundleNameList) = 0;

    virtual ErrCode SetSnapshotSkipByIdNamesMap(
        const std::unordered_map<int32_t, std::vector<std::string>>& userIdAndBundleNames) = 0;

    virtual ErrCode GetSceneSessionManagerLiteByClient(
        int32_t userId,
        sptr<IRemoteObject>& sceneSessionManagerLite) = 0;

    virtual ErrCode GetSceneSessionManagerByClient(
        int32_t userId,
        sptr<IRemoteObject>& sceneSessionManager) = 0;

    virtual ErrCode NotifySetSpecificWindowZIndex() = 0;

    virtual ErrCode GetActiveUserIds(
        std::vector<int32_t>& activeUserIds) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD004200, "IMockSessionManager"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace Rosen
} // namespace OHOS
#endif // OHOS_ROSEN_IMOCKSESSIONMANAGERINTERFACE_H

