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

#ifndef OHOS_ROSEN_IDISPLAYMANAGER_H
#define OHOS_ROSEN_IDISPLAYMANAGER_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "cutout_info.h"
#include "display_info.h"
#include "dm_common.h"
#include "dm_rs_surface_node.h"
#include "dm_virtual_screen_option.h"
#include "hilog/log.h"
#include "ibuffer_producer.h"
#include "pixel_map.h"
#include "screen_group_info.h"
#include "screen_info.h"
#include "zidl/idisplay_manager_agent.h"

using OHOS::Media::PixelMap;
using OHOS::Rosen::DisplayInfo;
using OHOS::Rosen::DmVirtualScreenOption;
using OHOS::Rosen::CutoutInfo;
using OHOS::Rosen::DmRsSurfaceNode;
using OHOS::Rosen::ScreenInfo;
using OHOS::Rosen::ScreenGroupInfo;
using OHOS::Rosen::Point;
using OHOS::Rosen::DisplayPhysicalResolution;
using OHOS::Rosen::DmsScreenBrightnessData;
using OHOS::IBufferProducer;
using OHOS::Rosen::IDisplayManagerAgent;

namespace OHOS {
namespace Rosen {

enum class IDisplayManagerIpcCode {
    COMMAND_GET_DEFAULT_DISPLAY_INFO = MIN_TRANSACTION_ID,
    COMMAND_GET_DISPLAY_INFO_BY_ID,
    COMMAND_GET_VISIBLE_AREA_DISPLAY_INFO_BY_ID,
    COMMAND_GET_DISPLAY_INFO_BY_SCREEN,
    COMMAND_CREATE_VIRTUAL_SCREEN,
    COMMAND_CREATE_VIRTUAL_SCREEN_IN_DMVIRTUALSCREENOPTION_IN_IREMOTEOBJECT_OUT_UNSIGNED_LONG_IN_IBUFFERPRODUCER,
    COMMAND_DESTROY_VIRTUAL_SCREEN,
    COMMAND_SET_VIRTUAL_SCREEN_SURFACE,
    COMMAND_SET_ORIENTATION,
    COMMAND_GET_DISPLAY_SNAPSHOT,
    COMMAND_GET_SCREEN_SUPPORTED_COLOR_GAMUTS,
    COMMAND_GET_SCREEN_COLOR_GAMUT,
    COMMAND_SET_SCREEN_COLOR_GAMUT,
    COMMAND_GET_SCREEN_GAMUT_MAP,
    COMMAND_SET_SCREEN_GAMUT_MAP,
    COMMAND_SET_SCREEN_COLOR_TRANSFORM,
    COMMAND_REGISTER_DISPLAY_MANAGER_AGENT,
    COMMAND_UNREGISTER_DISPLAY_MANAGER_AGENT,
    COMMAND_WAKE_UP_BEGIN,
    COMMAND_WAKE_UP_END,
    COMMAND_SUSPEND_BEGIN,
    COMMAND_SUSPEND_END,
    COMMAND_SET_SCREEN_POWER_FOR_ALL,
    COMMAND_SET_SPECIFIED_SCREEN_POWER,
    COMMAND_GET_SCREEN_POWER,
    COMMAND_SET_DISPLAY_STATE,
    COMMAND_GET_DISPLAY_STATE,
    COMMAND_TRY_TO_CANCEL_SCREEN_OFF,
    COMMAND_GET_ALL_DISPLAY_IDS,
    COMMAND_GET_CUTOUT_INFO,
    COMMAND_ADD_SURFACE_NODE_TO_DISPLAY,
    COMMAND_REMOVE_SURFACE_NODE_FROM_DISPLAY,
    COMMAND_HAS_PRIVATE_WINDOW,
    COMMAND_NOTIFY_DISPLAY_EVENT,
    COMMAND_SET_FREEZE,
    COMMAND_MAKE_MIRROR,
    COMMAND_STOP_MIRROR,
    COMMAND_GET_SCREEN_INFO_BY_ID,
    COMMAND_GET_SCREEN_GROUP_INFO_BY_ID,
    COMMAND_GET_ALL_SCREEN_INFOS,
    COMMAND_MAKE_EXPAND,
    COMMAND_STOP_EXPAND,
    COMMAND_REMOVE_VIRTUAL_SCREEN_FROM_GROUP,
    COMMAND_SET_SCREEN_ACTIVE_MODE,
    COMMAND_SET_VIRTUAL_PIXEL_RATIO,
    COMMAND_SET_RESOLUTION,
    COMMAND_GET_DENSITY_IN_CUR_RESOLUTION,
    COMMAND_IS_SCREEN_ROTATION_LOCKED,
    COMMAND_SET_SCREEN_ROTATION_LOCKED,
    COMMAND_SET_SCREEN_ROTATION_LOCKED_FROM_JS,
    COMMAND_GET_ALL_DISPLAY_PHYSICAL_RESOLUTION,
    COMMAND_SET_SCREEN_BRIGHTNESS,
    COMMAND_GET_SCREEN_BRIGHTNESS,
    COMMAND_SET_VIRTUAL_SCREEN_AS_DEFAULT,
};

class IDisplayManager : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.Rosen.IDisplayManager");

    virtual ErrCode GetDefaultDisplayInfo(
        sptr<DisplayInfo>& displayInfo) = 0;

    virtual ErrCode GetDisplayInfoById(
        uint64_t displayId,
        sptr<DisplayInfo>& displayInfo) = 0;

    virtual ErrCode GetVisibleAreaDisplayInfoById(
        uint64_t displayId,
        sptr<DisplayInfo>& displayInfo) = 0;

    virtual ErrCode GetDisplayInfoByScreen(
        uint64_t screenId,
        sptr<DisplayInfo>& displayInfo) = 0;

    virtual ErrCode CreateVirtualScreen(
        const DmVirtualScreenOption& virtualOption,
        const sptr<IRemoteObject>& displayManagerAgent,
        uint64_t& screenId) = 0;

    virtual ErrCode CreateVirtualScreen(
        const DmVirtualScreenOption& virtualOption,
        const sptr<IRemoteObject>& displayManagerAgent,
        uint64_t& screenId,
        const sptr<IBufferProducer>& surface) = 0;

    virtual ErrCode DestroyVirtualScreen(
        uint64_t screenId,
        int32_t& dmError) = 0;

    virtual ErrCode SetVirtualScreenSurface(
        uint64_t screenId,
        const sptr<IBufferProducer>& surface,
        int32_t& dmError) = 0;

    virtual ErrCode SetOrientation(
        uint64_t screenId,
        uint32_t orientation,
        int32_t& dmError) = 0;

    virtual ErrCode GetDisplaySnapshot(
        uint64_t displayId,
        int32_t& errorCode,
        bool isUseDma,
        bool isCaptureFullOfScreen,
        std::shared_ptr<PixelMap>& pixelMap) = 0;

    virtual ErrCode GetScreenSupportedColorGamuts(
        uint64_t screenId,
        std::vector<uint32_t>& colorGamuts,
        int32_t& dmError) = 0;

    virtual ErrCode GetScreenColorGamut(
        uint64_t screenId,
        uint32_t& colorGamut,
        int32_t& dmError) = 0;

    virtual ErrCode SetScreenColorGamut(
        uint64_t screenId,
        int32_t colorGamutIdx,
        int32_t& dmError) = 0;

    virtual ErrCode GetScreenGamutMap(
        uint64_t screenId,
        uint32_t& gamutMap,
        int32_t& dmError) = 0;

    virtual ErrCode SetScreenGamutMap(
        uint64_t screenId,
        uint32_t gamutMap,
        int32_t& dmError) = 0;

    virtual ErrCode SetScreenColorTransform(
        uint64_t screenId) = 0;

    virtual ErrCode RegisterDisplayManagerAgent(
        const sptr<IDisplayManagerAgent>& displayManagerAgent,
        uint32_t type,
        int32_t& dmError) = 0;

    virtual ErrCode UnregisterDisplayManagerAgent(
        const sptr<IDisplayManagerAgent>& displayManagerAgent,
        uint32_t type,
        int32_t& dmError) = 0;

    virtual ErrCode WakeUpBegin(
        uint32_t reason,
        bool& isSucc) = 0;

    virtual ErrCode WakeUpEnd(
        bool& isSucc) = 0;

    virtual ErrCode SuspendBegin(
        uint32_t reason,
        bool& isSucc) = 0;

    virtual ErrCode SuspendEnd(
        bool& isSucc) = 0;

    virtual ErrCode SetScreenPowerForAll(
        uint32_t screenPowerState,
        uint32_t reason,
        bool& isSucc) = 0;

    virtual ErrCode SetSpecifiedScreenPower(
        uint64_t screenId,
        uint32_t screenPowerState,
        uint32_t reason,
        bool& isSucc) = 0;

    virtual ErrCode GetScreenPower(
        uint64_t dmsScreenId,
        uint32_t& screenPowerState) = 0;

    virtual ErrCode SetDisplayState(
        uint32_t displayState,
        bool& isSucc) = 0;

    virtual ErrCode GetDisplayState(
        uint64_t displayId,
        uint32_t& displayState) = 0;

    virtual ErrCode TryToCancelScreenOff(
        bool& isSucc) = 0;

    virtual ErrCode GetAllDisplayIds(
        std::vector<uint64_t>& displayIds) = 0;

    virtual ErrCode GetCutoutInfo(
        uint64_t displayId,
        sptr<CutoutInfo>& cutoutInfo) = 0;

    virtual ErrCode AddSurfaceNodeToDisplay(
        uint64_t displayId,
        const std::shared_ptr<DmRsSurfaceNode>& dmRsSurfaceNode,
        int32_t& dmError) = 0;

    virtual ErrCode RemoveSurfaceNodeFromDisplay(
        uint64_t displayId,
        const std::shared_ptr<DmRsSurfaceNode>& dmRsSurfaceNode,
        int32_t& dmError) = 0;

    virtual ErrCode HasPrivateWindow(
        uint64_t displayId,
        bool& hasPrivateWindow,
        int32_t& dmError) = 0;

    virtual ErrCode NotifyDisplayEvent(
        uint32_t displayEvent) = 0;

    virtual ErrCode SetFreeze(
        const std::vector<uint64_t>& displayIds,
        bool isFreeze,
        bool& isSucc) = 0;

    virtual ErrCode MakeMirror(
        uint64_t mainScreenId,
        const std::vector<uint64_t>& mirrorScreenId,
        uint64_t& screenGroupId,
        int32_t& dmError) = 0;

    virtual ErrCode StopMirror(
        const std::vector<uint64_t>& mirrorScreenIds,
        int32_t& dmError) = 0;

    virtual ErrCode GetScreenInfoById(
        uint64_t screenId,
        sptr<ScreenInfo>& screenInfo) = 0;

    virtual ErrCode GetScreenGroupInfoById(
        uint64_t screenId,
        sptr<ScreenGroupInfo>& screenGroupInfo) = 0;

    virtual ErrCode GetAllScreenInfos(
        std::vector<sptr<ScreenInfo>>& screenInfos,
        int32_t& dmError) = 0;

    virtual ErrCode MakeExpand(
        const std::vector<uint64_t>& screenId,
        const std::vector<Point>& startPoint,
        uint64_t& screenGroupId,
        int32_t& dmError) = 0;

    virtual ErrCode StopExpand(
        const std::vector<uint64_t>& expandScreenIds,
        int32_t& dmError) = 0;

    virtual ErrCode RemoveVirtualScreenFromGroup(
        const std::vector<uint64_t>& screens) = 0;

    virtual ErrCode SetScreenActiveMode(
        uint64_t screenId,
        uint32_t modeId,
        int32_t& dmError) = 0;

    virtual ErrCode SetVirtualPixelRatio(
        uint64_t screenId,
        float virtualPixelRatio,
        int32_t& dmError) = 0;

    virtual ErrCode SetResolution(
        uint64_t screenId,
        uint32_t width,
        uint32_t height,
        float virtualPixelRatio,
        int32_t& dmError) = 0;

    virtual ErrCode GetDensityInCurResolution(
        uint64_t screenId,
        float& virtualPixelRatio,
        int32_t& dmError) = 0;

    virtual ErrCode IsScreenRotationLocked(
        bool& isLocked,
        int32_t& dmError) = 0;

    virtual ErrCode SetScreenRotationLocked(
        bool isLocked,
        int32_t& dmError) = 0;

    virtual ErrCode SetScreenRotationLockedFromJs(
        bool isLocked,
        int32_t& dmError) = 0;

    virtual ErrCode GetAllDisplayPhysicalResolution(
        std::vector<DisplayPhysicalResolution>& displayPhysicalResolutions) = 0;

    virtual ErrCode SetScreenBrightness(
        const DmsScreenBrightnessData& brightnessData,
        bool& isSucc) = 0;

    virtual ErrCode GetScreenBrightness(
        uint64_t screenId,
        uint32_t& level) = 0;

    virtual ErrCode SetVirtualScreenAsDefault(
        uint64_t screenId,
        bool& isSucc) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD004201, "IDisplayManager"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace Rosen
} // namespace OHOS
#endif // OHOS_ROSEN_IDISPLAYMANAGER_H

