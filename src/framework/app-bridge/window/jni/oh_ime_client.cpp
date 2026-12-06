/*
 * oh_ime_client.cpp -- OH input method framework client for the App process.
 *
 * Design: doc/design/core-service/input_method_adapter_design_v2.html ch6.
 *
 * Outbound (Java InputMethodManagerAdapter, always on its "OhImeClient"
 * thread, design I4): the short-named entry points below drive
 * OHOS::MiscServices::InputMethodController (liboh_kit_imf.so):
 *   ime_attach -> Attach(listener, AttachOptions, TextConfig)
 *   ime_show / ime_hide / ime_close -> ShowTextInput / HideTextInput / Close
 *   ime_selection / ime_cursor / ime_config -> OnSelectionChange / OnCursorUpdate /
 *                                             OnConfigurationChange
 *   ime_picker / ime_current / ime_list / ime_calling_window
 *
 * Reverse (OH IPC threads, design I5): OhTextListener implements the whole
 * OnTextChangedListener contract and forwards every callback to the static
 * methods of adapter.window.ImeTextListenerBridge, which turn them into
 * IRemoteInputConnection calls.  GetEventHandler() stays null on purpose:
 * the Java side posts to the editor's handler itself, and the three
 * synchronous Get* calls must answer on the IPC thread.
 *
 * Registration: register_InputMethodManagerAdapter (kRegJNI, module IMF).
 */

#include <jni.h>

#include <mutex>
#include <string>
#include <unordered_map>
#include <variant>
#include <vector>

#include "input_client_info.h"
#include "input_method_controller.h"
#include "input_method_property.h"
#include "input_method_utils.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_ImeJni"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

using OHOS::sptr;
using OHOS::MiscServices::AttachOptions;
using OHOS::MiscServices::ClientType;
using OHOS::MiscServices::Configuration;
using OHOS::MiscServices::CursorInfo;
using OHOS::MiscServices::Direction;
using OHOS::MiscServices::EnterKeyType;
using OHOS::MiscServices::FunctionKey;
using OHOS::MiscServices::InputMethodController;
using OHOS::MiscServices::KeyboardStatus;
using OHOS::MiscServices::KeyEvent;
using OHOS::MiscServices::OnTextChangedListener;
using OHOS::MiscServices::PanelStatusInfo;
using OHOS::MiscServices::PrivateDataValue;
using OHOS::MiscServices::Property;
using OHOS::MiscServices::Range;
using OHOS::MiscServices::TextConfig;
using OHOS::MiscServices::TextInputType;

namespace {

constexpr const char* kAdapterClass = "adapter/window/InputMethodManagerAdapter";
constexpr const char* kBridgeClass = "adapter/window/ImeTextListenerBridge";

JavaVM* g_vm = nullptr;
jclass g_bridgeClass = nullptr;   // global ref
jmethodID g_mInsertText = nullptr;
jmethodID g_mDeleteBackward = nullptr;
jmethodID g_mDeleteForward = nullptr;
jmethodID g_mSendFunctionKey = nullptr;
jmethodID g_mMoveCursor = nullptr;
jmethodID g_mSetSelection = nullptr;
jmethodID g_mSelect = nullptr;
jmethodID g_mExtendAction = nullptr;
jmethodID g_mLeftText = nullptr;
jmethodID g_mRightText = nullptr;
jmethodID g_mTextIndexAtCursor = nullptr;
jmethodID g_mSetPreviewText = nullptr;
jmethodID g_mFinishTextPreview = nullptr;
jmethodID g_mKeyboardStatus = nullptr;
jmethodID g_mKeyboardHeight = nullptr;
jmethodID g_mOnDetach = nullptr;
jmethodID g_mPrivateCommand = nullptr;

/**
 * RAII attach for the OH IPC threads that deliver IInputDataChannel: they
 * are created by the OH IPC runtime and unknown to the JVM, so every reverse
 * callback attaches and (only if it attached) detaches.
 */
class ScopedAttach {
public:
    ScopedAttach()
    {
        if (g_vm == nullptr) {
            return;
        }
        jint r = g_vm->GetEnv(reinterpret_cast<void**>(&env_), JNI_VERSION_1_6);
        if (r == JNI_EDETACHED) {
            JavaVMAttachArgs args;
            args.version = JNI_VERSION_1_6;
            args.name = const_cast<char*>("OH_ImeClient");
            args.group = nullptr;
            if (g_vm->AttachCurrentThread(&env_, &args) == JNI_OK) {
                attached_ = true;
            } else {
                env_ = nullptr;
            }
        } else if (r != JNI_OK) {
            env_ = nullptr;
        }
    }
    ~ScopedAttach()
    {
        if (attached_ && g_vm != nullptr) {
            g_vm->DetachCurrentThread();
        }
    }
    JNIEnv* env() const { return env_; }

private:
    JNIEnv* env_ = nullptr;
    bool attached_ = false;
};

std::u16string ToU16(JNIEnv* env, jstring s)
{
    if (s == nullptr) {
        return std::u16string();
    }
    const jchar* c = env->GetStringChars(s, nullptr);
    jsize n = env->GetStringLength(s);
    std::u16string out = (c != nullptr) ? std::u16string(reinterpret_cast<const char16_t*>(c), n)
                                        : std::u16string();
    if (c != nullptr) {
        env->ReleaseStringChars(s, c);
    }
    return out;
}

std::string ToUtf8(JNIEnv* env, jstring s)
{
    if (s == nullptr) {
        return std::string();
    }
    const char* c = env->GetStringUTFChars(s, nullptr);
    std::string out = (c != nullptr) ? std::string(c) : std::string();
    if (c != nullptr) {
        env->ReleaseStringUTFChars(s, c);
    }
    return out;
}

jstring FromU16(JNIEnv* env, const std::u16string& s)
{
    return env->NewString(reinterpret_cast<const jchar*>(s.data()), static_cast<jsize>(s.size()));
}

bool ClearException(JNIEnv* env, const char* what)
{
    if (env->ExceptionCheck()) {
        LOGW("%{public}s: Java exception in bridge callback (cleared)", what);
        env->ExceptionDescribe();
        env->ExceptionClear();
        return true;
    }
    return false;
}

// ---------------------------------------------------------------------------
// OnTextChangedListener -> ImeTextListenerBridge
// ---------------------------------------------------------------------------
class OhTextListener : public OnTextChangedListener {
public:
    void InsertText(const std::u16string& text) override
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr) {
            LOGW("InsertText: no JNIEnv");
            return;
        }
        jstring js = FromU16(env, text);
        env->CallStaticVoidMethod(g_bridgeClass, g_mInsertText, js);
        ClearException(env, "InsertText");
        env->DeleteLocalRef(js);
    }

    void DeleteForward(int32_t length) override { CallInt(g_mDeleteForward, length, "DeleteForward"); }
    void DeleteBackward(int32_t length) override { CallInt(g_mDeleteBackward, length, "DeleteBackward"); }

    void SendKeyEventFromInputMethod(const KeyEvent& /*event*/) override
    {
        // MiscServices::KeyEvent is an empty placeholder type (input_method_utils.h):
        // there is no payload to translate (design 5.6).
        LOGD("SendKeyEventFromInputMethod: empty OH KeyEvent type, nothing to forward");
    }

    void SendKeyboardStatus(const KeyboardStatus& status) override
    {
        CallInt(g_mKeyboardStatus, static_cast<int32_t>(status), "SendKeyboardStatus");
    }

    void NotifyPanelStatusInfo(const PanelStatusInfo& info) override
    {
        LOGD("NotifyPanelStatusInfo: visible=%{public}d trigger=%{public}d",
             static_cast<int>(info.visible), static_cast<int>(info.trigger));
    }

    void NotifyKeyboardHeight(uint32_t height) override
    {
        CallInt(g_mKeyboardHeight, static_cast<int32_t>(height), "NotifyKeyboardHeight");
    }

    void SendFunctionKey(const FunctionKey& functionKey) override
    {
        CallInt(g_mSendFunctionKey, static_cast<int32_t>(functionKey.GetEnterKeyType()), "SendFunctionKey");
    }

    void SetKeyboardStatus(bool status) override
    {
        LOGD("SetKeyboardStatus(%{public}d)", static_cast<int>(status));
    }

    void MoveCursor(const Direction direction) override
    {
        CallInt(g_mMoveCursor, static_cast<int32_t>(direction), "MoveCursor");
    }

    void HandleSetSelection(int32_t start, int32_t end) override
    {
        CallInt2(g_mSetSelection, start, end, "HandleSetSelection");
    }

    void HandleExtendAction(int32_t action) override { CallInt(g_mExtendAction, action, "HandleExtendAction"); }

    void HandleSelect(int32_t keyCode, int32_t cursorMoveSkip) override
    {
        CallInt2(g_mSelect, keyCode, cursorMoveSkip, "HandleSelect");
    }

    std::u16string GetLeftTextOfCursor(int32_t number) override
    {
        return CallText(g_mLeftText, number, "GetLeftTextOfCursor");
    }

    std::u16string GetRightTextOfCursor(int32_t number) override
    {
        return CallText(g_mRightText, number, "GetRightTextOfCursor");
    }

    int32_t GetTextIndexAtCursor() override
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr) {
            return 0;
        }
        jint idx = env->CallStaticIntMethod(g_bridgeClass, g_mTextIndexAtCursor);
        if (ClearException(env, "GetTextIndexAtCursor")) {
            return 0;
        }
        return static_cast<int32_t>(idx);
    }

    int32_t ReceivePrivateCommand(const std::unordered_map<std::string, PrivateDataValue>& privateCommand) override
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr) {
            return -1;
        }
        jclass strCls = env->FindClass("java/lang/String");
        jsize n = static_cast<jsize>(privateCommand.size());
        jobjectArray keys = env->NewObjectArray(n, strCls, nullptr);
        jobjectArray vals = env->NewObjectArray(n, strCls, nullptr);
        jsize i = 0;
        for (const auto& kv : privateCommand) {
            std::string v;
            if (std::holds_alternative<std::string>(kv.second)) {
                v = std::get<std::string>(kv.second);
            } else if (std::holds_alternative<bool>(kv.second)) {
                v = std::get<bool>(kv.second) ? "true" : "false";
            } else if (std::holds_alternative<int32_t>(kv.second)) {
                v = std::to_string(std::get<int32_t>(kv.second));
            }
            jstring jk = env->NewStringUTF(kv.first.c_str());
            jstring jv = env->NewStringUTF(v.c_str());
            env->SetObjectArrayElement(keys, i, jk);
            env->SetObjectArrayElement(vals, i, jv);
            env->DeleteLocalRef(jk);
            env->DeleteLocalRef(jv);
            ++i;
        }
        jint rc = env->CallStaticIntMethod(g_bridgeClass, g_mPrivateCommand, keys, vals);
        bool threw = ClearException(env, "ReceivePrivateCommand");
        env->DeleteLocalRef(keys);
        env->DeleteLocalRef(vals);
        env->DeleteLocalRef(strCls);
        return threw ? -1 : static_cast<int32_t>(rc);
    }

    int32_t SetPreviewText(const std::u16string& text, const Range& range) override
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr) {
            return -1;
        }
        jstring js = FromU16(env, text);
        jint rc = env->CallStaticIntMethod(g_bridgeClass, g_mSetPreviewText, js,
                                           static_cast<jint>(range.start), static_cast<jint>(range.end));
        bool threw = ClearException(env, "SetPreviewText");
        env->DeleteLocalRef(js);
        return threw ? -1 : static_cast<int32_t>(rc);
    }

    void FinishTextPreview() override
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr) {
            return;
        }
        env->CallStaticVoidMethod(g_bridgeClass, g_mFinishTextPreview);
        ClearException(env, "FinishTextPreview");
    }

    void OnDetach() override
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr) {
            return;
        }
        env->CallStaticVoidMethod(g_bridgeClass, g_mOnDetach);
        ClearException(env, "OnDetach");
    }

    bool IsFromTs() override { return false; }
    std::shared_ptr<OHOS::AppExecFwk::EventHandler> GetEventHandler() override { return nullptr; }

private:
    static void CallInt(jmethodID m, int32_t a, const char* what)
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr || m == nullptr) {
            LOGW("%{public}s: no JNIEnv/method", what);
            return;
        }
        env->CallStaticVoidMethod(g_bridgeClass, m, static_cast<jint>(a));
        ClearException(env, what);
    }

    static void CallInt2(jmethodID m, int32_t a, int32_t b, const char* what)
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr || m == nullptr) {
            LOGW("%{public}s: no JNIEnv/method", what);
            return;
        }
        env->CallStaticVoidMethod(g_bridgeClass, m, static_cast<jint>(a), static_cast<jint>(b));
        ClearException(env, what);
    }

    static std::u16string CallText(jmethodID m, int32_t a, const char* what)
    {
        ScopedAttach sa;
        JNIEnv* env = sa.env();
        if (env == nullptr || g_bridgeClass == nullptr || m == nullptr) {
            return std::u16string();
        }
        jstring js = static_cast<jstring>(env->CallStaticObjectMethod(g_bridgeClass, m, static_cast<jint>(a)));
        if (ClearException(env, what) || js == nullptr) {
            return std::u16string();
        }
        std::u16string out = ToU16(env, js);
        env->DeleteLocalRef(js);
        return out;
    }
};

std::mutex g_listenerMu;
sptr<OhTextListener> g_listener;

sptr<OhTextListener> Listener()
{
    std::lock_guard<std::mutex> lk(g_listenerMu);
    if (g_listener == nullptr) {
        g_listener = new OhTextListener();
    }
    return g_listener;
}

sptr<InputMethodController> Imc()
{
    return InputMethodController::GetInstance();
}

jobjectArray PropertyToArray(JNIEnv* env, const Property& p)
{
    jclass strCls = env->FindClass("java/lang/String");
    jobjectArray arr = env->NewObjectArray(3, strCls, nullptr);
    jstring a = env->NewStringUTF(p.name.c_str());
    jstring b = env->NewStringUTF(p.id.c_str());
    jstring c = env->NewStringUTF(p.label.c_str());
    env->SetObjectArrayElement(arr, 0, a);
    env->SetObjectArrayElement(arr, 1, b);
    env->SetObjectArrayElement(arr, 2, c);
    env->DeleteLocalRef(a);
    env->DeleteLocalRef(b);
    env->DeleteLocalRef(c);
    env->DeleteLocalRef(strCls);
    return arr;
}

// ---------------------------------------------------------------------------
// Outbound entry points (Java natives, OhImeClient thread)
// ---------------------------------------------------------------------------

jint ime_attach(JNIEnv* env, jclass, jint windowId, jint inputPattern, jint enterKeyType,
                jboolean preview, jstring placeholder, jstring bundle, jstring ability,
                jint selStart, jint selEnd, jboolean show, jdouble positionY, jdouble height)
{
    auto imc = Imc();
    if (imc == nullptr) {
        LOGE("ime_attach: InputMethodController::GetInstance() null");
        return -1;
    }
    TextConfig cfg;
    cfg.inputAttribute.inputPattern = inputPattern;
    cfg.inputAttribute.enterKeyType = enterKeyType;
    cfg.inputAttribute.isTextPreviewSupported = (preview == JNI_TRUE);
    cfg.inputAttribute.placeholder = ToU16(env, placeholder);
    cfg.inputAttribute.bundleName = ToUtf8(env, bundle);
    cfg.inputAttribute.abilityName = ToU16(env, ability);
    cfg.range.start = selStart;
    cfg.range.end = selEnd;
    cfg.windowId = static_cast<uint32_t>(windowId);
    cfg.positionY = positionY;
    cfg.height = height;
    cfg.newEditBox = true;
    AttachOptions opt;
    opt.isShowKeyboard = (show == JNI_TRUE);
    int32_t rc = imc->Attach(Listener(), opt, cfg, ClientType::INNER_KIT);
    if (rc != 0) {
        LOGW("ime_attach: Attach rc=%{public}d windowId=%{public}d pattern=%{public}d enter=%{public}d show=%{public}d",
             rc, windowId, inputPattern, enterKeyType, static_cast<int>(show));
    } else {
        LOGI("ime_attach: OK windowId=%{public}d pattern=%{public}d enter=%{public}d show=%{public}d",
             windowId, inputPattern, enterKeyType, static_cast<int>(show));
    }
    return rc;
}

jint ime_show(JNIEnv*, jclass)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    int32_t rc = imc->ShowTextInput(ClientType::INNER_KIT);
    if (rc != 0) LOGW("ime_show: ShowTextInput rc=%{public}d", rc);
    return rc;
}

jint ime_hide(JNIEnv*, jclass)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    int32_t rc = imc->HideTextInput();
    if (rc != 0) LOGW("ime_hide: HideTextInput rc=%{public}d", rc);
    return rc;
}

jint ime_close(JNIEnv*, jclass)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    int32_t rc = imc->Close();
    if (rc != 0) LOGW("ime_close: Close rc=%{public}d", rc);
    return rc;
}

jint ime_selection(JNIEnv* env, jclass, jstring text, jint start, jint end)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    return imc->OnSelectionChange(ToU16(env, text), start, end);
}

jint ime_cursor(JNIEnv*, jclass, jdouble left, jdouble top, jdouble width, jdouble height)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    CursorInfo ci;
    ci.left = left;
    ci.top = top;
    ci.width = width;
    ci.height = height;
    return imc->OnCursorUpdate(ci);
}

jint ime_config(JNIEnv*, jclass, jint enterKeyType, jint textInputType)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    Configuration c;
    c.SetEnterKeyType(static_cast<EnterKeyType>(enterKeyType));
    c.SetTextInputType(static_cast<TextInputType>(textInputType));
    return imc->OnConfigurationChange(c);
}

jint ime_picker(JNIEnv*, jclass)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    return imc->DisplayOptionalInputMethod();
}

jobjectArray ime_current(JNIEnv* env, jclass)
{
    auto imc = Imc();
    if (imc == nullptr) return nullptr;
    std::shared_ptr<Property> p = imc->GetCurrentInputMethod();
    if (p == nullptr) {
        LOGW("ime_current: GetCurrentInputMethod null");
        return nullptr;
    }
    return PropertyToArray(env, *p);
}

jobjectArray ime_list(JNIEnv* env, jclass, jboolean enabledOnly)
{
    auto imc = Imc();
    if (imc == nullptr) return nullptr;
    std::vector<Property> props;
    int32_t rc = (enabledOnly == JNI_TRUE) ? imc->ListInputMethod(true, props) : imc->ListInputMethod(props);
    if (rc != 0) {
        LOGW("ime_list(enabled=%{public}d): rc=%{public}d", static_cast<int>(enabledOnly), rc);
        return nullptr;
    }
    jclass arrCls = env->FindClass("[Ljava/lang/String;");
    jobjectArray out = env->NewObjectArray(static_cast<jsize>(props.size()), arrCls, nullptr);
    for (size_t i = 0; i < props.size(); ++i) {
        jobjectArray row = PropertyToArray(env, props[i]);
        env->SetObjectArrayElement(out, static_cast<jsize>(i), row);
        env->DeleteLocalRef(row);
    }
    env->DeleteLocalRef(arrCls);
    return out;
}

jint ime_calling_window(JNIEnv*, jclass, jint windowId)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    return imc->SetCallingWindow(static_cast<uint32_t>(windowId));
}

// {name, id, label, locale, language, mode} -- what Java toSubtype() expects.
jobjectArray SubPropertyToArray(JNIEnv* env, const OHOS::MiscServices::SubProperty& s)
{
    jclass strCls = env->FindClass("java/lang/String");
    jobjectArray arr = env->NewObjectArray(6, strCls, nullptr);
    const std::string* fields[6] = { &s.name, &s.id, &s.label, &s.locale, &s.language, &s.mode };
    for (jsize i = 0; i < 6; ++i) {
        jstring v = env->NewStringUTF(fields[i]->c_str());
        env->SetObjectArrayElement(arr, i, v);
        env->DeleteLocalRef(v);
    }
    env->DeleteLocalRef(strCls);
    return arr;
}

jobjectArray ime_current_subtype(JNIEnv* env, jclass)
{
    auto imc = Imc();
    if (imc == nullptr) return nullptr;
    std::shared_ptr<OHOS::MiscServices::SubProperty> s = imc->GetCurrentInputMethodSubtype();
    if (s == nullptr) {
        LOGW("ime_current_subtype: GetCurrentInputMethodSubtype null");
        return nullptr;
    }
    return SubPropertyToArray(env, *s);
}

jobjectArray ime_list_subtypes(JNIEnv* env, jclass, jstring name, jstring id)
{
    auto imc = Imc();
    if (imc == nullptr) return nullptr;
    std::vector<OHOS::MiscServices::SubProperty> subs;
    std::string bundle = ToUtf8(env, name);
    int32_t rc;
    if (bundle.empty()) {
        rc = imc->ListCurrentInputMethodSubtype(subs);
    } else {
        Property p;
        p.name = bundle;
        p.id = ToUtf8(env, id);
        rc = imc->ListInputMethodSubtype(p, subs);
    }
    if (rc != 0) {
        LOGW("ime_list_subtypes(%{public}s): rc=%{public}d", bundle.c_str(), rc);
        return nullptr;
    }
    jclass arrCls = env->FindClass("[Ljava/lang/String;");
    jobjectArray out = env->NewObjectArray(static_cast<jsize>(subs.size()), arrCls, nullptr);
    for (size_t i = 0; i < subs.size(); ++i) {
        jobjectArray row = SubPropertyToArray(env, subs[i]);
        env->SetObjectArrayElement(out, static_cast<jsize>(i), row);
        env->DeleteLocalRef(row);
    }
    env->DeleteLocalRef(arrCls);
    return out;
}

jint ime_private_command(JNIEnv* env, jclass, jobjectArray keys, jobjectArray vals)
{
    auto imc = Imc();
    if (imc == nullptr) return -1;
    std::unordered_map<std::string, PrivateDataValue> cmd;
    jsize n = (keys == nullptr) ? 0 : env->GetArrayLength(keys);
    jsize m = (vals == nullptr) ? 0 : env->GetArrayLength(vals);
    for (jsize i = 0; i < n && i < m; ++i) {
        jstring k = static_cast<jstring>(env->GetObjectArrayElement(keys, i));
        jstring v = static_cast<jstring>(env->GetObjectArrayElement(vals, i));
        cmd[ToUtf8(env, k)] = PrivateDataValue(ToUtf8(env, v));
        if (k != nullptr) env->DeleteLocalRef(k);
        if (v != nullptr) env->DeleteLocalRef(v);
    }
    int32_t rc = imc->SendPrivateCommand(cmd, true);
    if (rc != 0) LOGW("ime_private_command: SendPrivateCommand rc=%{public}d (%{public}zu entries)", rc, cmd.size());
    return rc;
}

bool CacheBridge(JNIEnv* env)
{
    jclass local = env->FindClass(kBridgeClass);
    if (local == nullptr) {
        env->ExceptionClear();
        LOGW("FindClass %{public}s failed", kBridgeClass);
        return false;
    }
    g_bridgeClass = static_cast<jclass>(env->NewGlobalRef(local));
    env->DeleteLocalRef(local);
    struct M { jmethodID* id; const char* name; const char* sig; };
    const M methods[] = {
        { &g_mInsertText, "insertText", "(Ljava/lang/String;)V" },
        { &g_mDeleteBackward, "deleteBackward", "(I)V" },
        { &g_mDeleteForward, "deleteForward", "(I)V" },
        { &g_mSendFunctionKey, "sendFunctionKey", "(I)V" },
        { &g_mMoveCursor, "moveCursor", "(I)V" },
        { &g_mSetSelection, "setSelection", "(II)V" },
        { &g_mSelect, "select", "(II)V" },
        { &g_mExtendAction, "extendAction", "(I)V" },
        { &g_mLeftText, "leftText", "(I)Ljava/lang/String;" },
        { &g_mRightText, "rightText", "(I)Ljava/lang/String;" },
        { &g_mTextIndexAtCursor, "textIndexAtCursor", "()I" },
        { &g_mSetPreviewText, "setPreviewText", "(Ljava/lang/String;II)I" },
        { &g_mFinishTextPreview, "finishTextPreview", "()V" },
        { &g_mKeyboardStatus, "keyboardStatus", "(I)V" },
        { &g_mKeyboardHeight, "keyboardHeight", "(I)V" },
        { &g_mOnDetach, "onDetach", "()V" },
        { &g_mPrivateCommand, "privateCommand", "([Ljava/lang/String;[Ljava/lang/String;)I" },
    };
    for (const auto& m : methods) {
        *m.id = env->GetStaticMethodID(g_bridgeClass, m.name, m.sig);
        if (*m.id == nullptr) {
            env->ExceptionClear();
            LOGW("ImeTextListenerBridge.%{public}s%{public}s not found", m.name, m.sig);
            return false;
        }
    }
    return true;
}

}  // namespace

int register_InputMethodManagerAdapter(JNIEnv* env)
{
    if (env->GetJavaVM(&g_vm) != JNI_OK || g_vm == nullptr) {
        LOGW("register_InputMethodManagerAdapter: GetJavaVM failed");
        return -1;
    }
    jclass cls = env->FindClass(kAdapterClass);
    if (cls == nullptr) {
        env->ExceptionClear();
        LOGW("register_InputMethodManagerAdapter: FindClass %{public}s failed", kAdapterClass);
        return -1;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeAttach"),
          const_cast<char*>("(IIIZLjava/lang/String;Ljava/lang/String;Ljava/lang/String;IIZDD)I"),
          reinterpret_cast<void*>(ime_attach) },
        { const_cast<char*>("nativeShow"), const_cast<char*>("()I"), reinterpret_cast<void*>(ime_show) },
        { const_cast<char*>("nativeHide"), const_cast<char*>("()I"), reinterpret_cast<void*>(ime_hide) },
        { const_cast<char*>("nativeClose"), const_cast<char*>("()I"), reinterpret_cast<void*>(ime_close) },
        { const_cast<char*>("nativeSelection"), const_cast<char*>("(Ljava/lang/String;II)I"),
          reinterpret_cast<void*>(ime_selection) },
        { const_cast<char*>("nativeCursor"), const_cast<char*>("(DDDD)I"), reinterpret_cast<void*>(ime_cursor) },
        { const_cast<char*>("nativeConfig"), const_cast<char*>("(II)I"), reinterpret_cast<void*>(ime_config) },
        { const_cast<char*>("nativePicker"), const_cast<char*>("()I"), reinterpret_cast<void*>(ime_picker) },
        { const_cast<char*>("nativeCurrentIme"), const_cast<char*>("()[Ljava/lang/String;"),
          reinterpret_cast<void*>(ime_current) },
        { const_cast<char*>("nativeListIme"), const_cast<char*>("(Z)[[Ljava/lang/String;"),
          reinterpret_cast<void*>(ime_list) },
        { const_cast<char*>("nativeSetCallingWindow"), const_cast<char*>("(I)I"),
          reinterpret_cast<void*>(ime_calling_window) },
        { const_cast<char*>("nativeCurrentSubtype"), const_cast<char*>("()[Ljava/lang/String;"),
          reinterpret_cast<void*>(ime_current_subtype) },
        { const_cast<char*>("nativeListSubtypes"),
          const_cast<char*>("(Ljava/lang/String;Ljava/lang/String;)[[Ljava/lang/String;"),
          reinterpret_cast<void*>(ime_list_subtypes) },
        { const_cast<char*>("nativePrivateCommand"),
          const_cast<char*>("([Ljava/lang/String;[Ljava/lang/String;)I"),
          reinterpret_cast<void*>(ime_private_command) },
    };
    jint rc = env->RegisterNatives(cls, kMethods, sizeof(kMethods) / sizeof(kMethods[0]));
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        env->ExceptionClear();
        LOGW("register_InputMethodManagerAdapter: RegisterNatives failed rc=%{public}d", rc);
        return -1;
    }
    if (!CacheBridge(env)) {
        return -1;
    }
    LOGI("register_InputMethodManagerAdapter: %{public}zu natives + bridge cached",
         sizeof(kMethods) / sizeof(kMethods[0]));
    return JNI_OK;
}
