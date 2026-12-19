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

#include "input_method_system_ability_stub.h"

namespace OHOS {
namespace MiscServices {
using namespace OHOS::MiscServices;

int32_t InputMethodSystemAbilityStub::OnRemoteRequest(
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
    switch (static_cast<IInputMethodSystemAbilityIpcCode>(code)) {
        case IInputMethodSystemAbilityIpcCode::COMMAND_START_INPUT: {
            std::unique_ptr<InputClientInfoInner> inputClientInfoInner(data.ReadParcelable<InputClientInfoInner>());
            if (!inputClientInfoInner) {
                return ERR_INVALID_DATA;
            }

            std::vector<sptr<IRemoteObject>> agents;
            std::vector<BindImeInfo> imeInfos;
            ErrCode errCode = StartInput(*inputClientInfoInner, agents, imeInfos);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (agents.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(agents.size());
                for (auto it1 = agents.begin(); it1 != agents.end(); ++it1) {
                    if (!reply.WriteRemoteObject((*it1))) {
                        return ERR_INVALID_DATA;
                    }
                }
                if (imeInfos.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(imeInfos.size());
                for (auto it2 = imeInfos.begin(); it2 != imeInfos.end(); ++it2) {
                    if (BindImeInfoBlockMarshalling(reply, (*it2)) != ERR_NONE) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_CURRENT_INPUT: {
            uint32_t type = data.ReadUint32();
            ErrCode errCode = ShowCurrentInput(type);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_CURRENT_INPUT: {
            ErrCode errCode = HideCurrentInput();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_STOP_INPUT_SESSION: {
            uint32_t windowId = data.ReadUint32();
            ErrCode errCode = StopInputSession(windowId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_INPUT: {
            sptr<IInputClient> client = iface_cast<IInputClient>(data.ReadRemoteObject());
            if (client == nullptr) {
                return ERR_INVALID_DATA;
            }

            uint32_t windowId = data.ReadUint32();
            uint32_t type = data.ReadUint32();
            int32_t requestKeyboardReason = data.ReadInt32();
            ErrCode errCode = ShowInput(client, windowId, type, requestKeyboardReason);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_INPUT: {
            sptr<IInputClient> client = iface_cast<IInputClient>(data.ReadRemoteObject());
            if (client == nullptr) {
                return ERR_INVALID_DATA;
            }

            uint32_t windowId = data.ReadUint32();
            ErrCode errCode = HideInput(client, windowId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_RELEASE_INPUT: {
            sptr<IInputClient> client = iface_cast<IInputClient>(data.ReadRemoteObject());
            if (client == nullptr) {
                return ERR_INVALID_DATA;
            }

            uint32_t sessionId = data.ReadUint32();
            int32_t clientSessionId = data.ReadInt32();
            ErrCode errCode = ReleaseInput(client, sessionId, clientSessionId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_REQUEST_HIDE_INPUT: {
            uint32_t windowId = data.ReadUint32();
            uint64_t displayId = data.ReadUint64();
            bool isFocusTriggered = data.ReadInt32() == 1 ? true : false;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = RequestHideInput(windowId, displayId, isFocusTriggered, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_DEFAULT_INPUT_METHOD: {
            Property prop;
            bool isBrief = data.ReadInt32() == 1 ? true : false;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = GetDefaultInputMethod(prop, isBrief, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&prop)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_INPUT_METHOD_CONFIG: {
            ElementName inputMethodConfig;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = GetInputMethodConfig(inputMethodConfig, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&inputMethodConfig)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_CURRENT_INPUT_METHOD: {
            int32_t userId = data.ReadInt32();
            Property resultValue;
            ErrCode errCode = GetCurrentInputMethod(userId, resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&resultValue)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_CURRENT_INPUT_METHOD_SUBTYPE: {
            SubProperty resultValue;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = GetCurrentInputMethodSubtype(resultValue, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&resultValue)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_LIST_INPUT_METHOD: {
            uint32_t status = data.ReadUint32();
            std::vector<Property> props;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = ListInputMethod(status, props, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (props.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(props.size());
                for (auto it3 = props.begin(); it3 != props.end(); ++it3) {
                    if (!reply.WriteParcelable(&(*it3))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_DISPLAY_OPTIONAL_INPUT_METHOD: {
            ErrCode errCode = DisplayOptionalInputMethod();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SET_CORE_AND_AGENT: {
            sptr<IInputMethodCore> core = iface_cast<IInputMethodCore>(data.ReadRemoteObject());
            if (core == nullptr) {
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCoreAndAgent(core, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_INIT_CONNECT: {
            ErrCode errCode = InitConnect();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_LIST_CURRENT_INPUT_METHOD_SUBTYPE: {
            std::vector<SubProperty> subProps;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = ListCurrentInputMethodSubtype(subProps, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (subProps.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(subProps.size());
                for (auto it4 = subProps.begin(); it4 != subProps.end(); ++it4) {
                    if (!reply.WriteParcelable(&(*it4))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_LIST_INPUT_METHOD_SUBTYPE: {
            std::string name = Str16ToStr8(data.ReadString16());
            std::vector<SubProperty> subProps;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = ListInputMethodSubtype(name, subProps, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (subProps.size() > static_cast<size_t>(VECTOR_MAX_SIZE)) {
                    return ERR_INVALID_DATA;
                }
                reply.WriteInt32(subProps.size());
                for (auto it5 = subProps.begin(); it5 != subProps.end(); ++it5) {
                    if (!reply.WriteParcelable(&(*it5))) {
                        return ERR_INVALID_DATA;
                    }
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SWITCH_INPUT_METHOD: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            std::string name = Str16ToStr8(data.ReadString16());
            uint32_t trigger = data.ReadUint32();
            int32_t userId = data.ReadInt32();
            ErrCode errCode = SwitchInputMethod(bundleName, name, trigger, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_PANEL_STATUS_CHANGE: {
            uint32_t status = data.ReadUint32();
            std::unique_ptr<ImeWindowInfo> info(data.ReadParcelable<ImeWindowInfo>());
            if (!info) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = PanelStatusChange(status, *info);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_UPDATE_LISTEN_EVENT_FLAG: {
            std::unique_ptr<InputClientInfoInner> clientInfoInner(data.ReadParcelable<InputClientInfoInner>());
            if (!clientInfoInner) {
                return ERR_INVALID_DATA;
            }

            uint32_t eventFlag = data.ReadUint32();
            ErrCode errCode = UpdateListenEventFlag(*clientInfoInner, eventFlag);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_CURRENT_IME: {
            bool resultValue;
            ErrCode errCode = IsCurrentIme(resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_INPUT_TYPE_SUPPORTED: {
            int32_t type = data.ReadInt32();
            bool resultValue;
            ErrCode errCode = IsInputTypeSupported(type, resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_CURRENT_IME_BY_PID: {
            int32_t pid = data.ReadInt32();
            bool resultValue;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = IsCurrentImeByPid(pid, resultValue, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_START_INPUT_TYPE: {
            int32_t type = data.ReadInt32();
            bool isPersistence = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = StartInputType(type, isPersistence);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_START_INPUT_TYPE_ASYNC: {
            int32_t type = data.ReadInt32();
            bool isPersistence = data.ReadInt32() == 1 ? true : false;
            ErrCode errCode = StartInputTypeAsync(type, isPersistence);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_EXIT_CURRENT_INPUT_TYPE: {
            ErrCode errCode = ExitCurrentInputType();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_PANEL_SHOWN: {
            std::unique_ptr<PanelInfo> panelInfo(data.ReadParcelable<PanelInfo>());
            if (!panelInfo) {
                return ERR_INVALID_DATA;
            }

            bool isShown;
            ErrCode errCode = IsPanelShown(*panelInfo, isShown);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isShown ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_SECURITY_MODE: {
            int32_t security;
            ErrCode errCode = GetSecurityMode(security);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(security)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_DEFAULT_IME: {
            ErrCode errCode = IsDefaultIme();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_DEFAULT_IME_SET: {
            bool resultValue;
            int32_t userId = data.ReadInt32();
            ErrCode errCode = IsDefaultImeSet(resultValue, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_ENABLE_IME: {
            std::string bundleName = Str16ToStr8(data.ReadString16());
            std::string extensionName = Str16ToStr8(data.ReadString16());
            int32_t status = data.ReadInt32();
            int32_t userId = data.ReadInt32();
            ErrCode errCode = EnableIme(bundleName, extensionName, status, userId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_CONNECT_SYSTEM_CMD: {
            sptr<IRemoteObject> channel = data.ReadRemoteObject();
            if (!channel) {
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> agent;
            ErrCode errCode = ConnectSystemCmd(channel, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteRemoteObject(agent)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_INPUT_METHOD_STATE: {
            int32_t state;
            ErrCode errCode = GetInputMethodState(state);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(state)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_SYSTEM_APP: {
            bool resultValue;
            ErrCode errCode = IsSystemApp(resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_CURRENT_INPUT_DEPRECATED: {
            uint32_t windowId = data.ReadUint32();
            ErrCode errCode = HideCurrentInputDeprecated(windowId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_CURRENT_INPUT_DEPRECATED: {
            uint32_t windowId = data.ReadUint32();
            ErrCode errCode = ShowCurrentInputDeprecated(windowId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SET_CALLING_WINDOW: {
            uint32_t windowId = data.ReadUint32();
            sptr<IInputClient> client = iface_cast<IInputClient>(data.ReadRemoteObject());
            if (client == nullptr) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SetCallingWindow(windowId, client);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_INPUT_START_INFO: {
            InputStartInfo inputStartInfo;
            ErrCode errCode = GetInputStartInfo(inputStartInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&inputStartInfo)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_SOFT_KEYBOARD_INFO: {
            int32_t userId = data.ReadInt32();
            BoundImeInfo imeInfo;
            ErrCode errCode = GetSoftKeyboardInfo(userId, imeInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&imeInfo)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_NOTIFY_INPUT_START: {
            std::unique_ptr<InputStartInfo> inputStartInfo(data.ReadParcelable<InputStartInfo>());
            if (!inputStartInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifyInputStart(*inputStartInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_NOTIFY_INPUT_STOP: {
            std::unique_ptr<InputStopInfo> inputStopInfo(data.ReadParcelable<InputStopInfo>());
            if (!inputStopInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifyInputStop(*inputStopInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_NOTIFY_SOFT_KEY_BOARD_INFO_CHANGED: {
            std::unique_ptr<BoundImeInfo> oldImeInfo(data.ReadParcelable<BoundImeInfo>());
            if (!oldImeInfo) {
                return ERR_INVALID_DATA;
            }

            std::unique_ptr<BoundImeInfo> newImeInfo(data.ReadParcelable<BoundImeInfo>());
            if (!newImeInfo) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = NotifySoftKeyBoardInfoChanged(*oldImeInfo, *newImeInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_REGISTER_PROXY_IME: {
            uint64_t displayId = data.ReadUint64();
            sptr<IInputMethodCore> core = iface_cast<IInputMethodCore>(data.ReadRemoteObject());
            if (core == nullptr) {
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = RegisterProxyIme(displayId, core, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_UNREGISTER_PROXY_IME: {
            uint64_t displayId = data.ReadUint64();
            int32_t type = data.ReadInt32();
            ErrCode errCode = UnregisterProxyIme(displayId, type);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SEND_PRIVATE_DATA: {
            std::unique_ptr<Value> value(data.ReadParcelable<Value>());
            if (!value) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = SendPrivateData(*value);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_RESTRICTED_DEFAULT_IME_BY_DISPLAY: {
            uint64_t displayId = data.ReadUint64();
            bool resultValue;
            ErrCode errCode = IsRestrictedDefaultImeByDisplay(displayId, resultValue);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(resultValue ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_KEYBOARD_CALLING_PROCESS: {
            int32_t pid = data.ReadInt32();
            uint32_t windowId = data.ReadUint32();
            bool isKeyboardCallingProcess;
            ErrCode errCode = IsKeyboardCallingProcess(pid, windowId, isKeyboardCallingProcess);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isKeyboardCallingProcess ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_CAPACITY_SUPPORT: {
            int32_t capacity = data.ReadInt32();
            bool isSupport;
            ErrCode errCode = IsCapacitySupport(capacity, isSupport);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isSupport ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_BIND_IME_MIRROR: {
            sptr<IInputMethodCore> core = iface_cast<IInputMethodCore>(data.ReadRemoteObject());
            if (core == nullptr) {
                return ERR_INVALID_DATA;
            }

            sptr<IRemoteObject> agent = data.ReadRemoteObject();
            if (!agent) {
                return ERR_INVALID_DATA;
            }

            ErrCode errCode = BindImeMirror(core, agent);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_UNBIND_IME_MIRROR: {
            ErrCode errCode = UnbindImeMirror();
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SHOW_CURRENT_INPUT_IN_UNSIGNED_LONG_IN_UNSIGNED_INT: {
            uint64_t displayId = data.ReadUint64();
            uint32_t type = data.ReadUint32();
            ErrCode errCode = ShowCurrentInput(displayId, type);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_HIDE_CURRENT_INPUT_IN_UNSIGNED_LONG: {
            uint64_t displayId = data.ReadUint64();
            ErrCode errCode = HideCurrentInput(displayId);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_IS_PANEL_SHOWN_IN_UNSIGNED_LONG_IN_PANELINFO_OUT_BOOLEAN: {
            uint64_t displayId = data.ReadUint64();
            std::unique_ptr<PanelInfo> panelInfo(data.ReadParcelable<PanelInfo>());
            if (!panelInfo) {
                return ERR_INVALID_DATA;
            }

            bool isShown;
            ErrCode errCode = IsPanelShown(displayId, *panelInfo, isShown);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteInt32(isShown ? 1 : 0)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_GET_CURSOR_INFO: {
            int32_t userId = data.ReadInt32();
            CursorInfoInner cursorInfo;
            ErrCode errCode = GetCursorInfo(userId, cursorInfo);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            if (SUCCEEDED(errCode)) {
                if (!reply.WriteParcelable(&cursorInfo)) {
                    return ERR_INVALID_DATA;
                }
            }
            return ERR_NONE;
        }
        case IInputMethodSystemAbilityIpcCode::COMMAND_SET_E_D_C_DEFAULT_INPUT_METHOD: {
            std::string edcBackupImeName = Str16ToStr8(data.ReadString16());
            ErrCode errCode = SetEDCDefaultInputMethod(edcBackupImeName);
            if (!reply.WriteInt32(errCode)) {
                return ERR_INVALID_VALUE;
            }
            return ERR_NONE;
        }
        default:
            return IPCObjectStub::OnRemoteRequest(code, data, reply, option);
    }

    return ERR_TRANSACTION_FAILED;
}
} // namespace MiscServices
} // namespace OHOS
