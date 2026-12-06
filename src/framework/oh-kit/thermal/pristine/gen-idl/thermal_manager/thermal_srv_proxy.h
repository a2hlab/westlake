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

#ifndef OHOS_POWERMGR_THERMALSRVPROXY_H
#define OHOS_POWERMGR_THERMALSRVPROXY_H

#include <iremote_proxy.h>
#include "ithermal_srv.h"

namespace OHOS {
namespace PowerMgr {

class ThermalSrvProxy : public IRemoteProxy<IThermalSrv> {
public:
    explicit ThermalSrvProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IThermalSrv>(remote)
    {}

    virtual ~ThermalSrvProxy()
    {}

    ErrCode SubscribeThermalTempCallback(
        const std::vector<std::string>& typeList,
        const sptr<IThermalTempCallback>& callbackParam) override;

    ErrCode UnSubscribeThermalTempCallback(
        const sptr<IThermalTempCallback>& callbackParam) override;

    ErrCode SubscribeThermalLevelCallback(
        const sptr<IThermalLevelCallback>& callbackParam,
        bool isSync) override;

    ErrCode UnSubscribeThermalLevelCallback(
        const sptr<IThermalLevelCallback>& callbackParam) override;

    ErrCode SubscribeThermalActionCallback(
        const std::vector<std::string>& actionList,
        const std::string& desc,
        const sptr<IThermalActionCallback>& callbackParam) override;

    ErrCode UnSubscribeThermalActionCallback(
        const sptr<IThermalActionCallback>& callbackParam) override;

    ErrCode GetThermalSrvSensorInfo(
        int32_t type,
        ThermalSrvSensorInfo& sensorInfo,
        bool& sensorInfoRet) override;

    ErrCode GetThermalLevel(
        int32_t& level) override;

    ErrCode GetThermalInfo() override;

    ErrCode SetScene(
        const std::string& scene) override;

    ErrCode UpdateThermalState(
        const std::string& tag,
        const std::string& val,
        bool isImmed) override;

    ErrCode ShellDump(
        const std::vector<std::string>& args,
        uint32_t argc,
        std::string& dumpShell) override;

private:
    static inline BrokerDelegator<ThermalSrvProxy> delegator_;
};
} // namespace PowerMgr
} // namespace OHOS
#endif // OHOS_POWERMGR_THERMALSRVPROXY_H

