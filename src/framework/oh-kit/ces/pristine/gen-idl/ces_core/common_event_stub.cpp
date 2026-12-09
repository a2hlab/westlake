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

#include "common_event_stub.h"
#include "hilog/log.h"

using OHOS::HiviewDFX::HiLog;

namespace OHOS {
namespace EventFwk {

int32_t CommonEventStub::OnRemoteRequest(
    uint32_t code,
    MessageParcel& data,
    MessageParcel& reply,
    MessageOption& option)
{
    std::u16string localDescriptor = GetDescriptor();
    std::u16string remoteDescriptor = data.ReadInterfaceToken();
    if (localDescriptor != remoteDescriptor) {
        return ERR_TRANSACTION_FAILED;
    }
    switch (static_cast<ICommonEventIpcCode>(code)) {
        case ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT: {
            std::unique_ptr<CommonEventData> event(data.ReadParcelable<CommonEventData>());
            if (!event) {
                HiLog::Error(LABEL, "Read [CommonEventData] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<CommonEventPublishInfo> publishInfo(data.ReadParcelable<CommonEventPublishInfo>());
            if (!publishInfo) {
                HiLog::Error(LABEL, "Read [CommonEventPublishInfo] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t userId = data.ReadInt32();
            int32_t result;
            ErrCode errCode = PublishCommonEvent(*event, *publishInfo, userId, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_INT_OUT_INT: {
            std::unique_ptr<CommonEventData> event(data.ReadParcelable<CommonEventData>());
            if (!event) {
                HiLog::Error(LABEL, "Read [CommonEventData] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<CommonEventPublishInfo> publishInfo(data.ReadParcelable<CommonEventPublishInfo>());
            if (!publishInfo) {
                HiLog::Error(LABEL, "Read [CommonEventPublishInfo] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> commonEventListener = data.ReadRemoteObject();
            if (!commonEventListener) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t userId = data.ReadInt32();
            int32_t result;
            ErrCode errCode = PublishCommonEvent(*event, *publishInfo, commonEventListener, userId, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN: {
            std::unique_ptr<CommonEventData> event(data.ReadParcelable<CommonEventData>());
            if (!event) {
                HiLog::Error(LABEL, "Read [CommonEventData] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<CommonEventPublishInfo> publishInfo(data.ReadParcelable<CommonEventPublishInfo>());
            if (!publishInfo) {
                HiLog::Error(LABEL, "Read [CommonEventPublishInfo] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t uid = data.ReadUint32();
            int32_t callerToken = data.ReadInt32();
            int32_t userId = data.ReadInt32();
            bool result;
            ErrCode errCode = PublishCommonEvent(*event, *publishInfo, uid, callerToken, userId, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN: {
            std::unique_ptr<CommonEventData> event(data.ReadParcelable<CommonEventData>());
            if (!event) {
                HiLog::Error(LABEL, "Read [CommonEventData] failed!");
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<CommonEventPublishInfo> publishInfo(data.ReadParcelable<CommonEventPublishInfo>());
            if (!publishInfo) {
                HiLog::Error(LABEL, "Read [CommonEventPublishInfo] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> commonEventListener = data.ReadRemoteObject();
            if (!commonEventListener) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            uint32_t uid = data.ReadUint32();
            int32_t callerToken = data.ReadInt32();
            int32_t userId = data.ReadInt32();
            bool result;
            ErrCode errCode = PublishCommonEvent(*event, *publishInfo, commonEventListener, uid, callerToken, userId, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_SUBSCRIBE_COMMON_EVENT: {
            std::unique_ptr<CommonEventSubscribeInfo> subscribeInfo(data.ReadParcelable<CommonEventSubscribeInfo>());
            if (!subscribeInfo) {
                HiLog::Error(LABEL, "Read [CommonEventSubscribeInfo] failed!");
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> commonEventListener = data.ReadRemoteObject();
            if (!commonEventListener) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t instanceKey = data.ReadInt32();
            int32_t result;
            ErrCode errCode = SubscribeCommonEvent(*subscribeInfo, commonEventListener, instanceKey, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_UNSUBSCRIBE_COMMON_EVENT: {
            sptr<IRemoteObject> commonEventListener = data.ReadRemoteObject();
            if (!commonEventListener) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t result;
            ErrCode errCode = UnsubscribeCommonEvent(commonEventListener, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_UNSUBSCRIBE_COMMON_EVENT_SYNC: {
            sptr<IRemoteObject> commonEventListener = data.ReadRemoteObject();
            if (!commonEventListener) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t result;
            ErrCode errCode = UnsubscribeCommonEventSync(commonEventListener, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_GET_STICKY_COMMON_EVENT: {
            std::string event = Str16ToStr8(data.ReadString16());
            CommonEventData eventData;
            bool result;
            ErrCode errCode = GetStickyCommonEvent(event, eventData, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&eventData)) {
                    HiLog::Error(LABEL, "Write [eventData] failed!");
                    return ERR_INVALID_DATA;
                }
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_FINISH_RECEIVER: {
            sptr<IRemoteObject> proxy = data.ReadRemoteObject();
            if (!proxy) {
                HiLog::Error(LABEL, "Read [IRemoteObject] failed!");
                return ERR_INVALID_DATA;
            }

            int32_t code = data.ReadInt32();
            std::string receiverData = Str16ToStr8(data.ReadString16());
            bool abortEvent = data.ReadInt32() == 1 ? true : false;
            bool result;
            ErrCode errCode = FinishReceiver(proxy, code, receiverData, abortEvent, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_FREEZE: {
            uint32_t uid = data.ReadUint32();
            bool result;
            ErrCode errCode = Freeze(uid, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_UNFREEZE: {
            uint32_t uid = data.ReadUint32();
            bool result;
            ErrCode errCode = Unfreeze(uid, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_UNFREEZE_ALL: {
            bool result;
            ErrCode errCode = UnfreezeAll(result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_REMOVE_STICKY_COMMON_EVENT: {
            std::string event = Str16ToStr8(data.ReadString16());
            int32_t result;
            ErrCode errCode = RemoveStickyCommonEvent(event, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_SET_STATIC_SUBSCRIBER_STATE: {
            bool enable = data.ReadInt32() == 1 ? true : false;
            int32_t result;
            ErrCode errCode = SetStaticSubscriberState(enable, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_SET_STATIC_SUBSCRIBER_STATE_BY_EVENTS: {
            std::vector<std::string> events;
            int32_t eventsSize = data.ReadInt32();
            if (eventsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
                HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i1 = 0; i1 < eventsSize; ++i1) {
                std::string value1 = Str16ToStr8(data.ReadString16());
                events.push_back(value1);
            }
            bool enable = data.ReadInt32() == 1 ? true : false;
            int32_t result;
            ErrCode errCode = SetStaticSubscriberStateByEvents(events, enable, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case ICommonEventIpcCode::COMMAND_SET_FREEZE_STATUS: {
            std::set<int32_t> pidList;
            int32_t pidListSize = data.ReadInt32();
            if (pidListSize > static_cast<int32_t>(SET_MAX_SIZE)) {
                HiLog::Error(LABEL, "The set size exceeds the security limit!");
                return ERR_INVALID_DATA;
            }
            for (int32_t i2 = 0; i2 < pidListSize; ++i2) {
                int32_t value2 = data.ReadInt32();
                pidList.insert(value2);
            }
            bool isFreeze = data.ReadInt32() == 1 ? true : false;
            bool result;
            ErrCode errCode = SetFreezeStatus(pidList, isFreeze, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#ifdef CEM_SUPPORT_DUMP
        case ICommonEventIpcCode::COMMAND_DUMP_STATE: {
            uint8_t dumpType = data.ReadUint8();
            std::string event = Str16ToStr8(data.ReadString16());
            int32_t userId = data.ReadInt32();
            std::vector<std::string> state;
            bool result;
            ErrCode errCode = DumpState(dumpType, event, userId, state, result);
            if (!reply.WriteInt32(errCode)) {
                HiLog::Error(LABEL, "Write Int32 failed!");
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (state.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    HiLog::Error(LABEL, "The vector/array size exceeds the security limit!");
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(state.size());
                for (auto it3 = state.begin(); it3 != state.end(); ++it3) {
                    if (!reply.WriteString16(Str8ToStr16((*it3)))) {
                        HiLog::Error(LABEL, "Write [(*it3)] failed!");
                        return ERR_INVALID_DATA;
                    }
                }
                if (!reply.WriteInt32(result ? 1 : 0)) {
                    HiLog::Error(LABEL, "Write [result] failed!");
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
#endif
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace EventFwk
} // namespace OHOS
