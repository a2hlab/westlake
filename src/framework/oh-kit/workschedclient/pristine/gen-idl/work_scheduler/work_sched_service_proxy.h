/*
 * Copyright (c) 2025-2026 Huawei Device Co., Ltd.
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

#ifndef OHOS_WORKSCHEDULER_WORKSCHEDSERVICEPROXY_H
#define OHOS_WORKSCHEDULER_WORKSCHEDSERVICEPROXY_H

#include <iremote_proxy.h>
#include "iwork_sched_service.h"

namespace OHOS {
namespace WorkScheduler {

class WorkSchedServiceProxy : public IRemoteProxy<IWorkSchedService> {
public:
    explicit WorkSchedServiceProxy(
        const sptr<IRemoteObject>& remote)
        : IRemoteProxy<IWorkSchedService>(remote)
    {}

    virtual ~WorkSchedServiceProxy()
    {}

    ErrCode StartWork(
        const WorkInfo& workInfo) override;

    ErrCode StartWorkForInner(
        const WorkInfo& workInfo) override;

    ErrCode StopWork(
        const WorkInfo& workInfo) override;

    ErrCode StopWorkForInner(
        const WorkInfo& workInfo,
        bool needCancel) override;

    ErrCode StopAndCancelWork(
        const WorkInfo& workInfo) override;

    ErrCode StopAndClearWorks() override;

    ErrCode IsLastWorkTimeout(
        int32_t workId,
        bool& isTimeout) override;

    ErrCode ObtainAllWorks(
        std::vector<WorkInfo>& workInfos) override;

    ErrCode ObtainWorksByUidAndWorkIdForInner(
        int32_t uid,
        std::vector<WorkInfo>& workInfos,
        int32_t workId) override;

    ErrCode GetWorkStatus(
        int32_t workId,
        WorkInfo& workInfo) override;

    ErrCode GetAllRunningWorks(
        std::vector<WorkInfo>& workInfos) override;

    ErrCode PauseRunningWorks(
        int32_t uid) override;

    ErrCode ResumePausedWorks(
        int32_t uid) override;

    ErrCode SetWorkSchedulerConfig(
        const std::string& configData,
        int32_t sourceType) override;

    ErrCode StopWorkForSA(
        int32_t saId) override;

    ErrCode RegisterTask(
        const BackgroundLoaderTaskInfo& taskInfo) override;

    ErrCode UnregisterTask(
        const BackgroundLoaderTaskInfo& taskInfo) override;

    ErrCode FinishTask(
        const BackgroundLoaderTaskInfo& taskInfo) override;

    ErrCode GetTaskInfo(
        int32_t taskId,
        BackgroundLoaderTaskInfo& taskInfo) override;

    ErrCode SetExecFrequency(
        const FrequencyInfo& frequencyInfo) override;

    ErrCode ResetExecFrequency(
        int32_t uid) override;

private:
    static inline BrokerDelegator<WorkSchedServiceProxy> delegator_;
};
} // namespace WorkScheduler
} // namespace OHOS
#endif // OHOS_WORKSCHEDULER_WORKSCHEDSERVICEPROXY_H

