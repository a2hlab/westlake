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

#ifndef OHOS_EVENTFWK_ICOMMONEVENT_H
#define OHOS_EVENTFWK_ICOMMONEVENT_H

#include <cstdint>
#include <set>
#include <vector>
#include <iremote_broker.h>
#include <string_ex.h>
#include "common_event_data.h"
#include "common_event_publish_info.h"
#include "common_event_subscribe_info.h"
#include "hilog/log.h"

using OHOS::EventFwk::CommonEventData;
using OHOS::EventFwk::CommonEventSubscribeInfo;
using OHOS::EventFwk::CommonEventPublishInfo;

namespace OHOS {
namespace EventFwk {

enum class ICommonEventIpcCode {
    COMMAND_PUBLISH_COMMON_EVENT = MIN_TRANSACTION_ID,
    COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_INT_OUT_INT,
    COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN,
    COMMAND_PUBLISH_COMMON_EVENT_IN_COMMONEVENTDATA_IN_COMMONEVENTPUBLISHINFO_IN_IREMOTEOBJECT_IN_UNSIGNED_INT_IN_INT_IN_INT_OUT_BOOLEAN,
    COMMAND_SUBSCRIBE_COMMON_EVENT,
    COMMAND_UNSUBSCRIBE_COMMON_EVENT,
    COMMAND_UNSUBSCRIBE_COMMON_EVENT_SYNC,
    COMMAND_GET_STICKY_COMMON_EVENT,
    COMMAND_FINISH_RECEIVER,
    COMMAND_FREEZE,
    COMMAND_UNFREEZE,
    COMMAND_UNFREEZE_ALL,
    COMMAND_REMOVE_STICKY_COMMON_EVENT,
    COMMAND_SET_STATIC_SUBSCRIBER_STATE,
    COMMAND_SET_STATIC_SUBSCRIBER_STATE_BY_EVENTS,
    COMMAND_SET_FREEZE_STATUS,
    COMMAND_DUMP_STATE,
};

class ICommonEvent : public IRemoteBroker {
public:
    DECLARE_INTERFACE_DESCRIPTOR(u"OHOS.EventFwk.ICommonEvent");

    virtual ErrCode PublishCommonEvent(
        const CommonEventData& event,
        const CommonEventPublishInfo& publishInfo,
        int32_t userId,
        int32_t& funcResult) = 0;

    virtual ErrCode PublishCommonEvent(
        const CommonEventData& event,
        const CommonEventPublishInfo& publishInfo,
        const sptr<IRemoteObject>& commonEventListener,
        int32_t userId,
        int32_t& funcResult) = 0;

    virtual ErrCode PublishCommonEvent(
        const CommonEventData& event,
        const CommonEventPublishInfo& publishInfo,
        uint32_t uid,
        int32_t callerToken,
        int32_t userId,
        bool& funcResult) = 0;

    virtual ErrCode PublishCommonEvent(
        const CommonEventData& event,
        const CommonEventPublishInfo& publishInfo,
        const sptr<IRemoteObject>& commonEventListener,
        uint32_t uid,
        int32_t callerToken,
        int32_t userId,
        bool& funcResult) = 0;

    virtual ErrCode SubscribeCommonEvent(
        const CommonEventSubscribeInfo& subscribeInfo,
        const sptr<IRemoteObject>& commonEventListener,
        int32_t instanceKey,
        int32_t& funcResult) = 0;

    virtual ErrCode UnsubscribeCommonEvent(
        const sptr<IRemoteObject>& commonEventListener,
        int32_t& funcResult) = 0;

    virtual ErrCode UnsubscribeCommonEventSync(
        const sptr<IRemoteObject>& commonEventListener,
        int32_t& funcResult) = 0;

    virtual ErrCode GetStickyCommonEvent(
        const std::string& event,
        CommonEventData& eventData,
        bool& funcResult) = 0;

    virtual ErrCode FinishReceiver(
        const sptr<IRemoteObject>& proxy,
        int32_t code,
        const std::string& receiverData,
        bool abortEvent,
        bool& funcResult) = 0;

    virtual ErrCode Freeze(
        uint32_t uid,
        bool& funcResult) = 0;

    virtual ErrCode Unfreeze(
        uint32_t uid,
        bool& funcResult) = 0;

    virtual ErrCode UnfreezeAll(
        bool& funcResult) = 0;

    virtual ErrCode RemoveStickyCommonEvent(
        const std::string& event,
        int32_t& funcResult) = 0;

    virtual ErrCode SetStaticSubscriberState(
        bool enable,
        int32_t& funcResult) = 0;

    virtual ErrCode SetStaticSubscriberStateByEvents(
        const std::vector<std::string>& events,
        bool enable,
        int32_t& funcResult) = 0;

    virtual ErrCode SetFreezeStatus(
        const std::set<int32_t>& pidList,
        bool isFreeze,
        bool& funcResult) = 0;

#ifdef CEM_SUPPORT_DUMP
    virtual ErrCode DumpState(
        uint8_t dumpType,
        const std::string& event,
        int32_t userId,
        std::vector<std::string>& state,
        bool& funcResult) = 0;
#endif
protected:
    static constexpr OHOS::HiviewDFX::HiLogLabel LABEL = {LOG_CORE, 0xD001202, "Ces"};
    const int VECTOR_MAX_SIZE = 102400;
    const int LIST_MAX_SIZE = 102400;
    const int SET_MAX_SIZE = 102400;
    const int MAP_MAX_SIZE = 102400;
};
} // namespace EventFwk
} // namespace OHOS
#endif // OHOS_EVENTFWK_ICOMMONEVENT_H

