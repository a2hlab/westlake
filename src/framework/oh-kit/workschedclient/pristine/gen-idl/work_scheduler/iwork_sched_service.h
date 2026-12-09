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

#ifndef OHOS_WORKSCHEDULER_IWORKSCHEDSERVICE_H
#define OHOS_WORKSCHEDULER_IWORKSCHEDSERVICE_H

#include <cstdint>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "background_loader_task_info.h"
#include "frequency_info.h"
#include "hilog/log.h"
#include "work_info.h"

using OHOS::WorkScheduler::WorkInfo;
using OHOS::WorkScheduler::BackgroundLoaderTaskInfo;
using OHOS::WorkScheduler::FrequencyInfo;

namespace OHOS {
namespace WorkScheduler {

enum class IWorkSchedServiceIpcCode {
    COMMAND_START_WORK = MIN_TRANSACTION_ID,
    COMMAND_START_WORK_FOR_INNER,
    COMMAND_STOP_WORK,
    COMMAND_STOP_WORK_FOR_INNER,
    COMMAND_STOP_AND_CANCEL_WORK,
    COMMAND_STOP_AND_CLEAR_WORKS,
    COMMAND_IS_LAST_WORK_TIMEOUT,
    COMMAND_OBTAIN_ALL_WORKS,
    COMMAND_OBTAIN_WORKS_BY_UID_AND_WORK_ID_FOR_INNER,
    COMMAND_GET_WORK_STATUS,
    COMMAND_GET_ALL_RUNNING_WORKS,
    COMMAND_PAUSE_RUNNING_WORKS,
    COMMAND_RESUME_PAUSED_WORKS,
    COMMAND_SET_WORK_SCHEDULER_CONFIG,
    COMMAND_STOP_WORK_FOR_S_A,
    COMMAND_REGISTER_TASK,
    COMMAND_UNREGISTER_TASK,
    COMMAND_FINISH_TASK,
    COMMAND_GET_TASK_INFO,
    COMMAND_SET_EXEC_FREQUENCY,
    COMMAND_RESET_EXEC_FREQUENCY,
};

class IWorkSchedService : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.WorkScheduler.IWorkSchedService");

    virtual ErrCode StartWork(
        const WorkInfo& workInfo) = 0;

    virtual ErrCode StartWorkForInner(
        const WorkInfo& workInfo) = 0;

    virtual ErrCode StopWork(
        const WorkInfo& workInfo) = 0;

    virtual ErrCode StopWorkForInner(
        const WorkInfo& workInfo,
        bool needCancel) = 0;

    virtual ErrCode StopAndCancelWork(
        const WorkInfo& workInfo) = 0;

    virtual ErrCode StopAndClearWorks() = 0;

    virtual ErrCode IsLastWorkTimeout(
        int32_t workId,
        bool& isTimeout) = 0;

    virtual ErrCode ObtainAllWorks(
        std::vector<WorkInfo>& workInfos) = 0;

    virtual ErrCode ObtainWorksByUidAndWorkIdForInner(
        int32_t uid,
        std::vector<WorkInfo>& workInfos,
        int32_t workId) = 0;

    virtual ErrCode GetWorkStatus(
        int32_t workId,
        WorkInfo& workInfo) = 0;

    virtual ErrCode GetAllRunningWorks(
        std::vector<WorkInfo>& workInfos) = 0;

    virtual ErrCode PauseRunningWorks(
        int32_t uid) = 0;

    virtual ErrCode ResumePausedWorks(
        int32_t uid) = 0;

    virtual ErrCode SetWorkSchedulerConfig(
        const std::string& configData,
        int32_t sourceType) = 0;

    virtual ErrCode StopWorkForSA(
        int32_t saId) = 0;

    virtual ErrCode RegisterTask(
        const BackgroundLoaderTaskInfo& taskInfo) = 0;

    virtual ErrCode UnregisterTask(
        const BackgroundLoaderTaskInfo& taskInfo) = 0;

    virtual ErrCode FinishTask(
        const BackgroundLoaderTaskInfo& taskInfo) = 0;

    virtual ErrCode GetTaskInfo(
        int32_t taskId,
        BackgroundLoaderTaskInfo& taskInfo) = 0;

    virtual ErrCode SetExecFrequency(
        const FrequencyInfo& frequencyInfo) = 0;

    virtual ErrCode ResetExecFrequency(
        int32_t uid) = 0;
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD001712, "WORK_SCHEDULER"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace WorkScheduler
} // namespace OHOS
#endif // OHOS_WORKSCHEDULER_IWORKSCHEDSERVICE_H

