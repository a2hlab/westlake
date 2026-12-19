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

#include "event_receive_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace EventFwk {

ErrCode EventReceiveProxy::NotifyEvent(
    const CommonEventData& commonEventData,
    bool ordered,
    bool sticky)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&commonEventData)) {
        HiLog::Error(LABEL, "Write [commonEventData] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(ordered ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [ordered] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(sticky ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [sticky] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IEventReceiveIpcCode::COMMAND_NOTIFY_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }
    return ERR_OK;
}
} // namespace EventFwk
} // namespace OHOS
