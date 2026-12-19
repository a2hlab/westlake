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

#include "common_event_proxy.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace EventFwk {

ErrCode CommonEventProxy::PublishCommonEvent(
    const CommonEventData& event,
    const CommonEventPublishInfo& publishInfo,
    int32_t userId,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&event)) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&publishInfo)) {
        HiLog::Error(LABEL, "Write [publishInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        HiLog::Error(LABEL, "Write [userId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::PublishCommonEvent(
    const CommonEventData& event,
    const CommonEventPublishInfo& publishInfo,
    const sptr<IRemoteObject>& commonEventListener,
    int32_t userId,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&event)) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&publishInfo)) {
        HiLog::Error(LABEL, "Write [publishInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(commonEventListener)) {
        HiLog::Error(LABEL, "Write [commonEventListener] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        HiLog::Error(LABEL, "Write [userId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_INT_OUT_INT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_INT_OUT_INT));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::PublishCommonEvent(
    const CommonEventData& event,
    const CommonEventPublishInfo& publishInfo,
    uint32_t uid,
    int32_t callerToken,
    int32_t userId,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&event)) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&publishInfo)) {
        HiLog::Error(LABEL, "Write [publishInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(callerToken)) {
        HiLog::Error(LABEL, "Write [callerToken] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        HiLog::Error(LABEL, "Write [userId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::PublishCommonEvent(
    const CommonEventData& event,
    const CommonEventPublishInfo& publishInfo,
    const sptr<IRemoteObject>& commonEventListener,
    uint32_t uid,
    int32_t callerToken,
    int32_t userId,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&event)) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&publishInfo)) {
        HiLog::Error(LABEL, "Write [publishInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(commonEventListener)) {
        HiLog::Error(LABEL, "Write [commonEventListener] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(callerToken)) {
        HiLog::Error(LABEL, "Write [callerToken] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        HiLog::Error(LABEL, "Write [userId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::SubscribeCommonEvent(
    const CommonEventSubscribeInfo& subscribeInfo,
    const sptr<IRemoteObject>& commonEventListener,
    int32_t instanceKey,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_IMAGE);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&subscribeInfo)) {
        HiLog::Error(LABEL, "Write [subscribeInfo] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(commonEventListener)) {
        HiLog::Error(LABEL, "Write [commonEventListener] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(instanceKey)) {
        HiLog::Error(LABEL, "Write [instanceKey] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SUBSCRIBE_COMMON_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SUBSCRIBE_COMMON_EVENT));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::UnsubscribeCommonEvent(
    const sptr<IRemoteObject>& commonEventListener,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(commonEventListener)) {
        HiLog::Error(LABEL, "Write [commonEventListener] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNSUBSCRIBE_COMMON_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNSUBSCRIBE_COMMON_EVENT));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::UnsubscribeCommonEventSync(
    const sptr<IRemoteObject>& commonEventListener,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(commonEventListener)) {
        HiLog::Error(LABEL, "Write [commonEventListener] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNSUBSCRIBE_COMMON_EVENT_SYNC), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNSUBSCRIBE_COMMON_EVENT_SYNC));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::GetStickyCommonEvent(
    const std::string& event,
    CommonEventData& eventData,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(event))) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_GET_STICKY_COMMON_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_GET_STICKY_COMMON_EVENT));
        return errCode;
    }

    std::unique_ptr<CommonEventData> eventDataInfo(reply.ReadParcelable<CommonEventData>());
    if (eventDataInfo != nullptr) {
        eventData = *eventDataInfo;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::FinishReceiver(
    const sptr<IRemoteObject>& proxy,
    int32_t code,
    const std::string& receiverData,
    bool abortEvent,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(proxy)) {
        HiLog::Error(LABEL, "Write [proxy] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(code)) {
        HiLog::Error(LABEL, "Write [code] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(receiverData))) {
        HiLog::Error(LABEL, "Write [receiverData] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(abortEvent ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [abortEvent] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_FINISH_RECEIVER), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_FINISH_RECEIVER));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::Freeze(
    uint32_t uid,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_FREEZE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_FREEZE));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::Unfreeze(
    uint32_t uid,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(uid)) {
        HiLog::Error(LABEL, "Write [uid] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNFREEZE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNFREEZE));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::UnfreezeAll(
    bool& funcResult)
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
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNFREEZE_ALL), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_UNFREEZE_ALL));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode CommonEventProxy::RemoveStickyCommonEvent(
    const std::string& event,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(event))) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_REMOVE_STICKY_COMMON_EVENT), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_REMOVE_STICKY_COMMON_EVENT));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::SetStaticSubscriberState(
    bool enable,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SET_STATIC_SUBSCRIBER_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SET_STATIC_SUBSCRIBER_STATE));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::SetStaticSubscriberStateByEvents(
    const std::vector<std::string>& events,
    bool enable,
    int32_t& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (events.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(events.size());
    for (auto it1 = events.begin(); it1 != events.end(); ++it1) {
        if (!data.WriteString16(Str8ToStr16((*it1)))) {
            HiLog::Error(LABEL, "Write [(*it1)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(enable ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [enable] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SET_STATIC_SUBSCRIBER_STATE_BY_EVENTS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SET_STATIC_SUBSCRIBER_STATE_BY_EVENTS));
        return errCode;
    }

    funcResult = reply.ReadInt32();
    return ERR_OK;
}

ErrCode CommonEventProxy::SetFreezeStatus(
    const std::set<int32_t>& pidList,
    bool isFreeze,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (pidList.size() > static_cast<size_t>(SET_MAX_SIZE)) {
        HiLog::Error(LABEL, "The set size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    data.WriteInt32(pidList.size());
    for (auto it2 = pidList.begin(); it2 != pidList.end(); ++it2) {
        if (!data.WriteInt32((*it2))) {
            HiLog::Error(LABEL, "Write [(*it2)] failed!");
            return ERR_INVALID_DATA;
        }
    }
    if (!data.WriteInt32(isFreeze ? 1 : 0)) {
        HiLog::Error(LABEL, "Write [isFreeze] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SET_FREEZE_STATUS), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_SET_FREEZE_STATUS));
        return errCode;
    }

    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

#ifdef CEM_SUPPORT_DUMP
ErrCode CommonEventProxy::DumpState(
    uint8_t dumpType,
    const std::string& event,
    int32_t userId,
    std::vector<std::string>& state,
    bool& funcResult)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        HiLog::Error(LABEL, "Write interface token failed!");
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint8(dumpType)) {
        HiLog::Error(LABEL, "Write [dumpType] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(event))) {
        HiLog::Error(LABEL, "Write [event] failed!");
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        HiLog::Error(LABEL, "Write [userId] failed!");
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        HiLog::Error(LABEL, "Remote is nullptr!");
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_DUMP_STATE), data, reply, option);
    if (FAILED(result)) {
        HiLog::Error(LABEL, "Send request failed! result = %{public}d", result);
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        HiLog::Error(LABEL, "Read result failed, code is: %{public}d.",
            static_cast<uint32_t>(ICommonEventIpcCode::COMMAND_DUMP_STATE));
        return errCode;
    }

    int32_t stateSize = reply.ReadInt32();
    if (stateSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
        return ERR_INVALID_DATA;
    }
    for (int32_t i3 = 0; i3 < stateSize; ++i3) {
        std::string value3 = Str16ToStr8(reply.ReadString16());
        state.push_back(value3);
    }
    funcResult = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}
#endif
} // namespace EventFwk
} // namespace OHOS
