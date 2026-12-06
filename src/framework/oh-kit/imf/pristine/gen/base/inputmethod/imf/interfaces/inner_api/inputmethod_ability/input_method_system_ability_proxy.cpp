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

#include "input_method_system_ability_proxy.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

ErrCode InputMethodSystemAbilityProxy::StartInput(
    const InputClientInfoInner& inputClientInfoInner,
    std::vector<sptr<IRemoteObject>>& agents,
    std::vector<BindImeInfo>& imeInfos)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&inputClientInfoInner)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_START_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t agentsSize = reply.ReadInt32();
    if (agentsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i1 = 0; i1 < agentsSize; ++i1) {
        sptr<IRemoteObject> value1 = reply.ReadRemoteObject();
        if (!value1) {
            return ERR_INVALID_DATA;
        }

        agents.push_back(value1);
    }
    int32_t imeInfosSize = reply.ReadInt32();
    if (imeInfosSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i2 = 0; i2 < imeInfosSize; ++i2) {
        BindImeInfo value2;
        if (BindImeInfoBlockUnmarshalling(reply, value2) != ERR_NONE) {
            return ERR_INVALID_DATA;
        }
        imeInfos.push_back(value2);
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ShowCurrentInput(
    uint32_t type)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(type)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_CURRENT_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::HideCurrentInput()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_CURRENT_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::StopInputSession(
    uint32_t windowId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_STOP_INPUT_SESSION), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ShowInput(
    const sptr<IInputClient>& client,
    uint32_t windowId,
    uint32_t type,
    int32_t requestKeyboardReason)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (client == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(client->AsObject())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(type)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(requestKeyboardReason)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::HideInput(
    const sptr<IInputClient>& client,
    uint32_t windowId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (client == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(client->AsObject())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ReleaseInput(
    const sptr<IInputClient>& client,
    uint32_t sessionId,
    int32_t clientSessionId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (client == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(client->AsObject())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(sessionId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(clientSessionId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_RELEASE_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::RequestHideInput(
    uint32_t windowId,
    uint64_t displayId,
    bool isFocusTriggered,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isFocusTriggered ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_REQUEST_HIDE_INPUT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetDefaultInputMethod(
    Property& prop,
    bool isBrief,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(isBrief ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_DEFAULT_INPUT_METHOD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<Property> propInfo(reply.ReadParcelable<Property>());
    if (propInfo != nullptr) {
        prop = *propInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetInputMethodConfig(
    ElementName& inputMethodConfig,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_INPUT_METHOD_CONFIG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<ElementName> inputMethodConfigInfo(reply.ReadParcelable<ElementName>());
    if (inputMethodConfigInfo != nullptr) {
        inputMethodConfig = *inputMethodConfigInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetCurrentInputMethod(
    int32_t userId,
    Property& resultValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_CURRENT_INPUT_METHOD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<Property> resultValueInfo(reply.ReadParcelable<Property>());
    if (resultValueInfo != nullptr) {
        resultValue = *resultValueInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetCurrentInputMethodSubtype(
    SubProperty& resultValue,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_CURRENT_INPUT_METHOD_SUBTYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<SubProperty> resultValueInfo(reply.ReadParcelable<SubProperty>());
    if (resultValueInfo != nullptr) {
        resultValue = *resultValueInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ListInputMethod(
    uint32_t status,
    std::vector<Property>& props,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(status)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_LIST_INPUT_METHOD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t propsSize = reply.ReadInt32();
    if (propsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i3 = 0; i3 < propsSize; ++i3) {
        std::unique_ptr<Property> value3(reply.ReadParcelable<Property>());
        if (!value3) {
            return ERR_INVALID_DATA;
        }

        props.push_back(*value3);
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::DisplayOptionalInputMethod()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_DISPLAY_OPTIONAL_INPUT_METHOD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::SetCoreAndAgent(
    const sptr<IInputMethodCore>& core,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (core == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(core->AsObject())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SET_CORE_AND_AGENT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::InitConnect()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_INIT_CONNECT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ListCurrentInputMethodSubtype(
    std::vector<SubProperty>& subProps,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_LIST_CURRENT_INPUT_METHOD_SUBTYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t subPropsSize = reply.ReadInt32();
    if (subPropsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i4 = 0; i4 < subPropsSize; ++i4) {
        std::unique_ptr<SubProperty> value4(reply.ReadParcelable<SubProperty>());
        if (!value4) {
            return ERR_INVALID_DATA;
        }

        subProps.push_back(*value4);
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ListInputMethodSubtype(
    const std::string& name,
    std::vector<SubProperty>& subProps,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(name))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_LIST_INPUT_METHOD_SUBTYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    int32_t subPropsSize = reply.ReadInt32();
    if (subPropsSize > static_cast<int32_t>(VECTOR_MAX_SIZE)) {
        return ERR_INVALID_DATA;
    }
    for (int32_t i5 = 0; i5 < subPropsSize; ++i5) {
        std::unique_ptr<SubProperty> value5(reply.ReadParcelable<SubProperty>());
        if (!value5) {
            return ERR_INVALID_DATA;
        }

        subProps.push_back(*value5);
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::SwitchInputMethod(
    const std::string& bundleName,
    const std::string& name,
    uint32_t trigger,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(name))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(trigger)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SWITCH_INPUT_METHOD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::PanelStatusChange(
    uint32_t status,
    const ImeWindowInfo& info)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(status)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&info)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_PANEL_STATUS_CHANGE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::UpdateListenEventFlag(
    const InputClientInfoInner& clientInfoInner,
    uint32_t eventFlag)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&clientInfoInner)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(eventFlag)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_UPDATE_LISTEN_EVENT_FLAG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsCurrentIme(
    bool& resultValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_IMAGE);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_CURRENT_IME), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    resultValue = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsInputTypeSupported(
    int32_t type,
    bool& resultValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(type)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_INPUT_TYPE_SUPPORTED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    resultValue = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsCurrentImeByPid(
    int32_t pid,
    bool& resultValue,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(pid)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_CURRENT_IME_BY_PID), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    resultValue = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::StartInputType(
    int32_t type,
    bool isPersistence)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(type)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isPersistence ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_START_INPUT_TYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::StartInputTypeAsync(
    int32_t type,
    bool isPersistence)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(type)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(isPersistence ? 1 : 0)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_START_INPUT_TYPE_ASYNC), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ExitCurrentInputType()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_EXIT_CURRENT_INPUT_TYPE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsPanelShown(
    const PanelInfo& panelInfo,
    bool& isShown)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&panelInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_PANEL_SHOWN), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    isShown = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetSecurityMode(
    int32_t& security)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_SECURITY_MODE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    security = reply.ReadInt32();
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsDefaultIme()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_DEFAULT_IME), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsDefaultImeSet(
    bool& resultValue,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_DEFAULT_IME_SET), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    resultValue = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::EnableIme(
    const std::string& bundleName,
    const std::string& extensionName,
    int32_t status,
    int32_t userId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(bundleName))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteString16(Str8ToStr16(extensionName))) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(status)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_ENABLE_IME), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ConnectSystemCmd(
    const sptr<IRemoteObject>& channel,
    sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteRemoteObject(channel)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_CONNECT_SYSTEM_CMD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    agent = reply.ReadRemoteObject();

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetInputMethodState(
    int32_t& state)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_INPUT_METHOD_STATE), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    state = reply.ReadInt32();
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsSystemApp(
    bool& resultValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_SYSTEM_APP), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    resultValue = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::HideCurrentInputDeprecated(
    uint32_t windowId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_CURRENT_INPUT_DEPRECATED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ShowCurrentInputDeprecated(
    uint32_t windowId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_CURRENT_INPUT_DEPRECATED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::SetCallingWindow(
    uint32_t windowId,
    const sptr<IInputClient>& client)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }
    if (client == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(client->AsObject())) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SET_CALLING_WINDOW), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetInputStartInfo(
    InputStartInfo& inputStartInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }


    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_INPUT_START_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<InputStartInfo> inputStartInfoInfo(reply.ReadParcelable<InputStartInfo>());
    if (inputStartInfoInfo != nullptr) {
        inputStartInfo = *inputStartInfoInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetSoftKeyboardInfo(
    int32_t userId,
    BoundImeInfo& imeInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_SOFT_KEYBOARD_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<BoundImeInfo> imeInfoInfo(reply.ReadParcelable<BoundImeInfo>());
    if (imeInfoInfo != nullptr) {
        imeInfo = *imeInfoInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::NotifyInputStart(
    const InputStartInfo& inputStartInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&inputStartInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_NOTIFY_INPUT_START), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::NotifyInputStop(
    const InputStopInfo& inputStopInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&inputStopInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_NOTIFY_INPUT_STOP), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::NotifySoftKeyBoardInfoChanged(
    const BoundImeInfo& oldImeInfo,
    const BoundImeInfo& newImeInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_ASYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&oldImeInfo)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&newImeInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_NOTIFY_SOFT_KEY_BOARD_INFO_CHANGED), data, reply, option);
    if (FAILED(result)) {
        return result;
    }
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::RegisterProxyIme(
    uint64_t displayId,
    const sptr<IInputMethodCore>& core,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }
    if (core == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(core->AsObject())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_REGISTER_PROXY_IME), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::UnregisterProxyIme(
    uint64_t displayId,
    int32_t type)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteInt32(type)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_UNREGISTER_PROXY_IME), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::SendPrivateData(
    const Value& value)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteParcelable(&value)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SEND_PRIVATE_DATA), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsRestrictedDefaultImeByDisplay(
    uint64_t displayId,
    bool& resultValue)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_RESTRICTED_DEFAULT_IME_BY_DISPLAY), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    resultValue = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsKeyboardCallingProcess(
    int32_t pid,
    uint32_t windowId,
    bool& isKeyboardCallingProcess)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(pid)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(windowId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_KEYBOARD_CALLING_PROCESS), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    isKeyboardCallingProcess = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsCapacitySupport(
    int32_t capacity,
    bool& isSupport)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(capacity)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_CAPACITY_SUPPORT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    isSupport = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::BindImeMirror(
    const sptr<IInputMethodCore>& core,
    const sptr<IRemoteObject>& agent)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (core == nullptr) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(core->AsObject())) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteRemoteObject(agent)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_BIND_IME_MIRROR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::UnbindImeMirror()
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_UNBIND_IME_MIRROR), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::ShowCurrentInput(
    uint64_t displayId,
    uint32_t type)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteUint32(type)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_CURRENT_INPUT_IN_UNSIGNED_LONG_IN_UNSIGNED_INT), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::HideCurrentInput(
    uint64_t displayId)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_CURRENT_INPUT_IN_UNSIGNED_LONG), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::IsPanelShown(
    uint64_t displayId,
    const PanelInfo& panelInfo,
    bool& isShown)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteUint64(displayId)) {
        return ERR_INVALID_DATA;
    }
    if (!data.WriteParcelable(&panelInfo)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_IS_PANEL_SHOWN_IN_UNSIGNED_LONG_IN_PANELINFO_OUT_BOOLEAN), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    isShown = reply.ReadInt32() == 1 ? true : false;
    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::GetCursorInfo(
    int32_t userId,
    CursorInfoInner& cursorInfo)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteInt32(userId)) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_GET_CURSOR_INFO), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    std::unique_ptr<CursorInfoInner> cursorInfoInfo(reply.ReadParcelable<CursorInfoInner>());
    if (cursorInfoInfo != nullptr) {
        cursorInfo = *cursorInfoInfo;
    }

    return ERR_OK;
}

ErrCode InputMethodSystemAbilityProxy::SetEDCDefaultInputMethod(
    const std::string& edcBackupImeName)
{
    MessageParcel data;
    MessageParcel reply;
    MessageOption option(MessageOption::TF_SYNC);

    if (!data.WriteInterfaceToken(GetDescriptor())) {
        return ERR_INVALID_VALUE;
    }

    if (!data.WriteString16(Str8ToStr16(edcBackupImeName))) {
        return ERR_INVALID_DATA;
    }

    sptr<IRemoteObject> remote = Remote();
    if (!remote) {
        return ERR_INVALID_DATA;
    }
    int32_t result = remote->SendRequest(
        static_cast<uint32_t>(IInputMethodSystemAbilityIpcCode::COMMAND_SET_E_D_C_DEFAULT_INPUT_METHOD), data, reply, option);
    if (FAILED(result)) {
        return result;
    }

    ErrCode errCode = reply.ReadInt32();
    if (FAILED(errCode)) {
        return errCode;
    }

    return ERR_OK;
}
} // namespace MiscServices
} // namespace OHOS
