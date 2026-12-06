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

#include "work_sched_service_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace WorkScheduler {

ErrCode WorkSchedServiceProxy::StartWork(
    const WorkInfo& workInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&workInfo)) {
        HiLog::Error(LABEL, "Write [workInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_START_WORK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_START_WORK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::StartWorkForInner(
    const WorkInfo& workInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&workInfo)) {
        HiLog::Error(LABEL, "Write [workInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_START_WORK_FOR_INNER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_START_WORK_FOR_INNER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::StopWork(
    const WorkInfo& workInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&workInfo)) {
        HiLog::Error(LABEL, "Write [workInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_WORK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_WORK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::StopWorkForInner(
    const WorkInfo& workInfo,
    bool needCancel)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&workInfo)) {
        HiLog::Error(LABEL, "Write [workInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(needCancel ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [needCancel] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_WORK_FOR_INNER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_WORK_FOR_INNER));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::StopAndCancelWork(
    const WorkInfo& workInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&workInfo)) {
        HiLog::Error(LABEL, "Write [workInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_AND_CANCEL_WORK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_AND_CANCEL_WORK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::StopAndClearWorks()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_AND_CLEAR_WORKS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_AND_CLEAR_WORKS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::IsLastWorkTimeout(
    int32_t workId,
    bool& isTimeout)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workId)) {
        HiLog::Error(LABEL, "Write [workId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_IS_LAST_WORK_TIMEOUT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_IS_LAST_WORK_TIMEOUT));
        return errCode;
    }

    isTimeout = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::ObtainAllWorks(
    std::vector<WorkInfo>& workInfos)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_OBTAIN_ALL_WORKS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_OBTAIN_ALL_WORKS));
        return errCode;
    }

    int32_t workInfosSize = reply.ReadInt32();
    if (workInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < workInfosSize; ++i1) {
        std::unique_ptr<WorkInfo> value1(reply.ReadParcelable<WorkInfo>());
        if (!value1) {
            HiLog::Error(LABEL, "Read [WorkInfo] failed!");
            return ERR_INVALID_DATA;
        }

        workInfos.push_back(*value1);
    }
    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::ObtainWorksByUidAndWorkIdForInner(
    int32_t uid,
    std::vector<WorkInfo>& workInfos,
    int32_t workId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(workId)) {
        HiLog::Error(LABEL, "Write [workId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_OBTAIN_WORKS_BY_UID_AND_WORK_ID_FOR_INNER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_OBTAIN_WORKS_BY_UID_AND_WORK_ID_FOR_INNER));
        return errCode;
    }

    int32_t workInfosSize = reply.ReadInt32();
    if (workInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < workInfosSize; ++i2) {
        std::unique_ptr<WorkInfo> value2(reply.ReadParcelable<WorkInfo>());
        if (!value2) {
            HiLog::Error(LABEL, "Read [WorkInfo] failed!");
            return ERR_INVALID_DATA;
        }

        workInfos.push_back(*value2);
    }
    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::GetWorkStatus(
    int32_t workId,
    WorkInfo& workInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(workId)) {
        HiLog::Error(LABEL, "Write [workId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_GET_WORK_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_GET_WORK_STATUS));
        return errCode;
    }

    std::unique_ptr<WorkInfo> workInfoInfo(reply.ReadParcelable<WorkInfo>());
    if (workInfoInfo != nullptr) {
        workInfo = *workInfoInfo;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::GetAllRunningWorks(
    std::vector<WorkInfo>& workInfos)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_GET_ALL_RUNNING_WORKS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_GET_ALL_RUNNING_WORKS));
        return errCode;
    }

    int32_t workInfosSize = reply.ReadInt32();
    if (workInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i3 = 0; i3 < workInfosSize; ++i3) {
        std::unique_ptr<WorkInfo> value3(reply.ReadParcelable<WorkInfo>());
        if (!value3) {
            HiLog::Error(LABEL, "Read [WorkInfo] failed!");
            return ERR_INVALID_DATA;
        }

        workInfos.push_back(*value3);
    }
    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::PauseRunningWorks(
    int32_t uid)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_PAUSE_RUNNING_WORKS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_PAUSE_RUNNING_WORKS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::ResumePausedWorks(
    int32_t uid)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_RESUME_PAUSED_WORKS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_RESUME_PAUSED_WORKS));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::SetWorkSchedulerConfig(
    const std::string& configData,
    int32_t sourceType)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(configData))) {
        HiLog::Error(LABEL, "Write [configData] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(sourceType)) {
        HiLog::Error(LABEL, "Write [sourceType] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_SET_WORK_SCHEDULER_CONFIG), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_SET_WORK_SCHEDULER_CONFIG));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::StopWorkForSA(
    int32_t saId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(saId)) {
        HiLog::Error(LABEL, "Write [saId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_WORK_FOR_S_A), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_STOP_WORK_FOR_S_A));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::RegisterTask(
    const BackgroundLoaderTaskInfo& taskInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&taskInfo)) {
        HiLog::Error(LABEL, "Write [taskInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_REGISTER_TASK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_REGISTER_TASK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::UnregisterTask(
    const BackgroundLoaderTaskInfo& taskInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&taskInfo)) {
        HiLog::Error(LABEL, "Write [taskInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_UNREGISTER_TASK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_UNREGISTER_TASK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::FinishTask(
    const BackgroundLoaderTaskInfo& taskInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&taskInfo)) {
        HiLog::Error(LABEL, "Write [taskInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_FINISH_TASK), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_FINISH_TASK));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::GetTaskInfo(
    int32_t taskId,
    BackgroundLoaderTaskInfo& taskInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(taskId)) {
        HiLog::Error(LABEL, "Write [taskId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_GET_TASK_INFO), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_GET_TASK_INFO));
        return errCode;
    }

    std::unique_ptr<BackgroundLoaderTaskInfo> taskInfoInfo(reply.ReadParcelable<BackgroundLoaderTaskInfo>());
    if (taskInfoInfo != nullptr) {
        taskInfo = *taskInfoInfo;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::SetExecFrequency(
    const FrequencyInfo& frequencyInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&frequencyInfo)) {
        HiLog::Error(LABEL, "Write [frequencyInfo] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_SET_EXEC_FREQUENCY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_SET_EXEC_FREQUENCY));
        return errCode;
    }

    return ERR_OK;
}

ErrCode WorkSchedServiceProxy::ResetExecFrequency(
    int32_t uid)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_RESET_EXEC_FREQUENCY), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(IWorkSchedServiceIpcCode::COMMAND_RESET_EXEC_FREQUENCY));
        return errCode;
    }

    return ERR_OK;
}
} // namespace WorkScheduler
} // namespace OHOS
