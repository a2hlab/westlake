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

#ifndef OHOS_POWERMGR_ITHERMALSRV_H
#define OHOS_POWERMGR_ITHERMALSRV_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "hilog/log.h"
#include "ithermal_action_callback.h"
#include "ithermal_level_callback.h"
#include "ithermal_temp_callback.h"
#include "thermal_srv_sensor_info.h"

using OHOS::PowerMgr::ThermalSrvSensorInfo;
using OHOS::PowerMgr::IThermalActionCallback;
using OHOS::PowerMgr::IThermalLevelCallback;
using OHOS::PowerMgr::IThermalTempCallback;

namespace OHOS {
namespace PowerMgr {

enum class IThermalSrvIpcCode {
    COMMAND_SUBSCRIBE_THERMAL_TEMP_CALLBACK = 0,
    COMMAND_UN_SUBSCRIBE_THERMAL_TEMP_CALLBACK,
    COMMAND_SUBSCRIBE_THERMAL_LEVEL_CALLBACK,
    COMMAND_UN_SUBSCRIBE_THERMAL_LEVEL_CALLBACK,
    COMMAND_SUBSCRIBE_THERMAL_ACTION_CALLBACK,
    COMMAND_UN_SUBSCRIBE_THERMAL_ACTION_CALLBACK,
    COMMAND_GET_THERMAL_SRV_SENSOR_INFO,
    COMMAND_GET_THERMAL_LEVEL,
    COMMAND_GET_THERMAL_INFO,
    COMMAND_SET_SCENE,
    COMMAND_UPDATE_THERMAL_STATE,
    COMMAND_SHELL_DUMP,
};

class IThermalSrv : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.PowerMgr.IThermalSrv");

    virtual ErrCode SubscribeThermalTempCallback(
        const std::vector<std::string>& typeList,
        const sptr<IThermalTempCallback>& callbackParam) = 0;

    virtual ErrCode UnSubscribeThermalTempCallback(
        const sptr<IThermalTempCallback>& callbackParam) = 0;

    virtual ErrCode SubscribeThermalLevelCallback(
        const sptr<IThermalLevelCallback>& callbackParam,
        bool isSync) = 0;

    virtual ErrCode UnSubscribeThermalLevelCallback(
        const sptr<IThermalLevelCallback>& callbackParam) = 0;

    virtual ErrCode SubscribeThermalActionCallback(
        const std::vector<std::string>& actionList,
        const std::string& desc,
        const sptr<IThermalActionCallback>& callbackParam) = 0;

    virtual ErrCode UnSubscribeThermalActionCallback(
        const sptr<IThermalActionCallback>& callbackParam) = 0;

    virtual ErrCode GetThermalSrvSensorInfo(
        int32_t type,
        ThermalSrvSensorInfo& sensorInfo,
        bool& sensorInfoRet) = 0;

    virtual ErrCode GetThermalLevel(
        int32_t& level) = 0;

    virtual ErrCode GetThermalInfo() = 0;

    virtual ErrCode SetScene(
        const std::string& scene) = 0;

    virtual ErrCode UpdateThermalState(
        const std::string& tag,
        const std::string& val,
        bool isImmed) = 0;

    virtual ErrCode ShellDump(
        const std::vector<std::string>& args,
        uint32_t argc,
        std::string& dumpShell) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD002942, "ThermalSvc"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace PowerMgr
} // namespace OHOS
#endif // OHOS_POWERMGR_ITHERMALSRV_H

