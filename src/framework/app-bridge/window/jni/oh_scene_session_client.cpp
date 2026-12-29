/*
 * oh_scene_session_client.cpp
 *
 * See oh_scene_session_client.h.  Design: SceneBoard_Window_Bridge_design.html
 * 5.2 / 8.1 / 4.3 / 5.3.
 */
#include "oh_scene_session_client.h"

#include <chrono>
#include <condition_variable>
#include <deque>
#include <functional>
#include <set>
#include <thread>
#include <utility>

#include "oh_session_registry.h"         // design 5.1: ISession + identityToken from AMS SessionInfo
#include "oh_session_stage.h"            // ISessionStage stub (design ch.7)
#include "oh_window_event_channel.h"     // IWindowEventChannel stub (design 7.9)
#include "rs_property_wire.h"            // node ids, OhRsAddChild / bounds / flush (C-5)

#include "session_proxy.h"               // BrokerDelegator<SessionProxy> for iface_cast<ISession>
#include "iservice_registry.h"            // SA 4606 lookup (P2.2)
#include "imock_session_manager_interface.h"                                     // gen-idl wmserver
#include "session_manager_service/include/session_manager_service_interface.h"   // ISessionManagerService
#include "surface.h"
#include "parameters.h"                  // OHOS::system::GetParameter (B-4 switch)
#include "common/rs_common_def.h"        // RSSurfaceRenderNodeConfig, RSSurfaceNodeType
#include "property/rs_properties_def.h"  // OHOS::Rosen::Gravity (B-4 Part 2: layer frame gravity)
#include "platform/ohos/rs_render_service_connect_hub.h"

#include "oh_br_trace.h"                 // OH_BR_IPC_SCOPE

#define LOG_TAG "OH_SceneSessionClient"
#include "oh_adapter_log.h"              // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// graphic_surface window.h is ambiguous on the include path (10+ files named
// window.h); the C signature is stable: pSurface is an OHOS::sptr<OHOS::Surface>*.
struct NativeWindow;
typedef struct NativeWindow OHNativeWindow;
extern "C" OHNativeWindow* CreateNativeWindowFromSurface(void* pSurface);
// oh_anativewindow_bridge.cpp: AOSP-ABI ANativeWindow wrapper around an OH NativeWindow.
extern "C" struct ANativeWindow* oh_anw_wrap(OHNativeWindow* oh);
extern "C" int oh_anw_try_release(struct ANativeWindow* aosp);
extern "C" void oh_anw_mark_layer(struct ANativeWindow* aosp);
extern "C" void oh_anw_unref_counted(void* window);
extern "C" void oh_anw_ref_counted(void* window);
extern "C" int32_t OH_NativeWindow_NativeObjectUnreference(void* obj);   // OH external_window.h
extern "C" int oh_anw_set_buffers_dimensions(struct ANativeWindow* anw, int width, int height);
extern "C" void oh_anw_mark_abandoned(struct ANativeWindow* aosp);   // B-4 layers; declared in
extern "C" void oh_anw_abandon(struct ANativeWindow* aosp);          // oh_anativewindow_bridge.h

namespace oh_adapter {

namespace {

using OHOS::Rosen::WSError;
using OHOS::Rosen::WMError;
using OHOS::Rosen::WSPropertyChangeAction;

// 7.0.0.39 window_session_impl.cpp:85 - OH's own client waits this long for the
// first UpdateRect after Connect; the same bound is used for the foreground ack.
constexpr auto kConnectTimeout = std::chrono::milliseconds(1000);

// system_ability_definition.h WINDOW_MANAGER_SERVICE_ID: on a SceneBoard device
// it hosts IMockSessionManagerInterface (OH session_manager.cpp InitMockSMSProxy).
constexpr int32_t kWindowManagerServiceId = 4606;

// Death of the ISceneSessionManager remote (SceneBoard restart): drop the cache.
class SsmDeathRecipient : public OHOS::IRemoteObject::DeathRecipient {
public:
    explicit SsmDeathRecipient(std::function<void()> onDied) : onDied_(std::move(onDied)) {}
    void OnRemoteDied(const OHOS::wptr<OHOS::IRemoteObject>&) override
    {
        if (onDied_) onDied_();
    }
private:
    std::function<void()> onDied_;
};

// ActivityInfo.screenOrientation -> OH Orientation (orientation_adapter_design
// ch.6; migrated from the legacy client).  UNSPECIFIED / USER / BEHIND / LOCKED /
// NOSENSOR fall through to UNSPECIFIED (= release a previous request).
OHOS::Rosen::Orientation mapAndroidToOh(int32_t androidOrientation)
{
    using OHOS::Rosen::Orientation;
    switch (androidOrientation) {
        case 0:  return Orientation::HORIZONTAL;          // SCREEN_ORIENTATION_LANDSCAPE
        case 1:  return Orientation::VERTICAL;            // SCREEN_ORIENTATION_PORTRAIT
        case 4:  return Orientation::SENSOR;              // SCREEN_ORIENTATION_SENSOR
        case 6:  return Orientation::SENSOR_HORIZONTAL;   // SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        case 7:  return Orientation::SENSOR_VERTICAL;     // SCREEN_ORIENTATION_SENSOR_PORTRAIT
        case 8:  return Orientation::REVERSE_HORIZONTAL;  // SCREEN_ORIENTATION_REVERSE_LANDSCAPE
        case 9:  return Orientation::REVERSE_VERTICAL;    // SCREEN_ORIENTATION_REVERSE_PORTRAIT
        case 10: return Orientation::SENSOR;              // SCREEN_ORIENTATION_FULL_SENSOR
        case 11: return Orientation::HORIZONTAL;          // SCREEN_ORIENTATION_USER_LANDSCAPE
        case 12: return Orientation::VERTICAL;            // SCREEN_ORIENTATION_USER_PORTRAIT
        default: return Orientation::UNSPECIFIED;
    }
}

// Process-global "last attached session" hint for SurfaceControls built without
// a session id (one app per appspawn-x child, so it is unambiguous).  Holds a
// window id: a persistentId or, after attachTaskWindow, a task-window alias.
std::atomic<int32_t> g_lastAttachedSession{0};

}  // namespace

OhSceneSessionClient& OhSceneSessionClient::getInstance()
{
    static OhSceneSessionClient instance;
    return instance;
}

OhSceneSessionClient::RecordPtr OhSceneSessionClient::find(int32_t persistentId)
{
    std::lock_guard<std::mutex> lock(tableMutex_);
    auto it = sessions_.find(persistentId);
    if (it != sessions_.end()) {
        return it->second;
    }
    // Task-window alias -> the session that owns it.
    auto a = windowAlias_.find(persistentId);
    if (a == windowAlias_.end()) {
        return nullptr;
    }
    it = sessions_.find(a->second);
    return it == sessions_.end() ? nullptr : it->second;
}

OhSceneSessionClient::RecordPtr OhSceneSessionClient::take(int32_t persistentId)
{
    std::lock_guard<std::mutex> lock(tableMutex_);
    auto it = sessions_.find(persistentId);
    if (it == sessions_.end()) {
        return nullptr;
    }
    RecordPtr rec = it->second;
    sessions_.erase(it);
    return rec;
}

OhSceneSessionClient::RecordPtr OhSceneSessionClient::takeIf(int32_t persistentId, const RecordPtr& expected)
{
    std::lock_guard<std::mutex> lock(tableMutex_);
    auto it = sessions_.find(persistentId);
    if (expected == nullptr || it == sessions_.end() || it->second != expected) {
        return nullptr;
    }
    sessions_.erase(it);
    return expected;
}

bool OhSceneSessionClient::isAlias(int32_t windowId)
{
    std::lock_guard<std::mutex> lock(tableMutex_);
    return windowAlias_.find(windowId) != windowAlias_.end();
}

bool OhSceneSessionClient::resolveWindow(int32_t windowId, RecordPtr& rec, ChildPtr& child)
{
    rec = nullptr;
    child = nullptr;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto it = sessions_.find(windowId);
        if (it != sessions_.end()) {
            rec = it->second;      // root window: child stays nullptr
            return true;
        }
        auto a = windowAlias_.find(windowId);
        if (a == windowAlias_.end()) {
            return false;
        }
        it = sessions_.find(a->second);
        if (it == sessions_.end()) {
            return false;
        }
        rec = it->second;
    }
    std::lock_guard<std::mutex> lk(rec->m);
    for (const std::vector<ChildPtr>* list : { &rec->extraWindows, &rec->layerSurfaces }) {
        for (const ChildPtr& c : *list) {
            if (c->windowId == windowId) {
                child = c;
                return true;
            }
        }
    }
    rec = nullptr;
    return false;
}

bool OhSceneSessionClient::resolveWindowOrdered(int32_t windowId, RecordPtr& rec, ChildPtr& child,
                                                std::unique_lock<std::mutex>& order)
{
    if (!resolveWindow(windowId, rec, child)) {
        return false;
    }
    order = std::unique_lock<std::mutex>(rec->rsOrder);
    RecordPtr again;
    if (!resolveWindow(windowId, again, child) || again != rec) {
        order.unlock();
        rec = nullptr;
        child = nullptr;
        return false;
    }
    return true;
}

OhSceneSessionClient::RecordPtr OhSceneSessionClient::recordOfAlias(int32_t windowId)
{
    std::lock_guard<std::mutex> lock(tableMutex_);
    auto a = windowAlias_.find(windowId);
    if (a == windowAlias_.end()) {
        return nullptr;
    }
    auto it = sessions_.find(a->second);
    return it != sessions_.end() ? it->second : nullptr;
}

std::vector<uint64_t> OhSceneSessionClient::rootOrderLocked(const RecordPtr& rec)
{
    RootOrderInput in;
    const size_t rootPos = std::min(rec->rootWindowPos, rec->extraWindows.size());
    for (size_t i = 0; i <= rec->extraWindows.size(); ++i) {
        if (i == rootPos) {
            in.windows.push_back({rec->persistentId, rec->childNodeId});
        }
        if (i < rec->extraWindows.size()) {
            in.windows.push_back({rec->extraWindows[i]->windowId, rec->extraWindows[i]->nodeId});
        }
    }
    for (const ChildPtr& l : rec->layerSurfaces) {
        in.layers.push_back({l->layerOwner, l->subLayer, l->layerSeq, l->nodeId});
    }
    if (rec->dimPlace == SessionRecord::DimPlace::ROOT) {
        in.dimNode = rec->dimBlurNodeId;
        in.dimBelowWindow = rec->dimBelowWindow;
    }
    return BuildRootOrder(in);
}

int OhSceneSessionClient::windowVisibilityLocked(const RecordPtr& rec, int32_t windowId)
{
    if (windowId == rec->persistentId) {
        return rec->rootChildVisible ? 1 : 0;
    }
    for (const ChildPtr& c : rec->extraWindows) {
        if (c->windowId == windowId) {
            return c->visible ? 1 : 0;
        }
    }
    return -1;
}

float OhSceneSessionClient::windowAlphaLocked(const RecordPtr& rec, int32_t windowId)
{
    if (windowId == rec->persistentId) {
        return rec->rootChildAlpha;
    }
    for (const ChildPtr& c : rec->extraWindows) {
        if (c->windowId == windowId) {
            return c->alpha;
        }
    }
    return 1.0f;
}

bool OhSceneSessionClient::childListedLocked(const RecordPtr& rec, const ChildPtr& child)
{
    for (const std::vector<ChildPtr>* list : { &rec->extraWindows, &rec->layerSurfaces }) {
        if (std::find(list->begin(), list->end(), child) != list->end()) {
            return true;
        }
    }
    return false;
}

std::string OhSceneSessionClient::readParam(const char* key)
{
    return OHOS::system::GetParameter(std::string(key), "");
}

std::vector<OhSceneSessionClient::ChildPtr> OhSceneSessionClient::takeLayersLocked(
        const RecordPtr& rec, int32_t owner, std::vector<void*>& anws)
{
    std::vector<ChildPtr> taken;
    for (auto it = rec->layerSurfaces.begin(); it != rec->layerSurfaces.end();) {
        if (owner == 0 || (*it)->layerOwner == owner) {
            anws.push_back((*it)->ohNativeWindow);
            (*it)->ohNativeWindow = nullptr;
            taken.push_back(*it);
            it = rec->layerSurfaces.erase(it);
        } else {
            ++it;
        }
    }
    return taken;
}

void OhSceneSessionClient::destroyLayerNodes(uint64_t rootId, const std::vector<ChildPtr>& layers)
{
    for (const ChildPtr& l : layers) {
        if (rootId != 0) {
            oh_shim::OhRsRemoveChild(rootId, l->nodeId);
        }
        oh_shim::OhRsDestroyNode(l->nodeId);
    }
}

void OhSceneSessionClient::markLayerWindowsAbandoned(const std::vector<void*>& anws)
{
    // Engines keep the ANativeWindow past surfaceDestroyed: abandoned, not freed
    // (PHASE1-DESIGN.md Part 5).  Flag only, no IPC: runs under rsOrder.
    for (void* anw : anws) {
        if (anw != nullptr) {
            oh_anw_mark_abandoned(reinterpret_cast<struct ANativeWindow*>(anw));
        }
    }
}

void OhSceneSessionClient::disconnectLayerWindows(const std::vector<void*>& anws,
                                                  const std::vector<OHOS::sptr<OHOS::Surface>>& producers)
{
    // The producer disconnect waits for the producer's mutex, which a blocked
    // RequestBuffer holds for up to 3 s: never under rsOrder (PR #142 review SF2).
    // Strictly first: OH's RequestBuffer reconnects a producer that was only
    // disconnected, so a GPU producer on the OH window would keep allocating
    // (review SF1); DisconnectStrictly makes the queue refuse every later connect.
    // producers[i] and anws[i] are the same layer (takeLayersLocked / releaseLayers walk the same list).
    std::vector<bool> strictRefused(producers.size(), false);
    for (size_t i = 0; i < producers.size(); ++i) {
        const OHOS::sptr<OHOS::Surface>& p = producers[i];
        if (p != nullptr) {
            const auto rc = p->DisconnectStrictly();
            if (static_cast<int32_t>(rc) != 0) {
                // refused: a GPU producer could still reconnect through RequestBuffer
                strictRefused[i] = true;
                LOGW("disconnectLayerWindows: DisconnectStrictly uniqueId=0x%{public}llx rc=%{public}d",
                     (unsigned long long)p->GetUniqueId(), static_cast<int32_t>(rc));
            }
        }
    }
    for (void* anw : anws) {
        if (anw != nullptr) {
            oh_anw_abandon(reinterpret_cast<struct ANativeWindow*>(anw));
        }
    }
    // B-4 Part 5: only now the session's reference goes, so the shim -- not only the
    // producer -- outlives the strict disconnect and the disconnect (PR #157 review).
    // A Java Surface still holding the window keeps it until Surface.release(); the
    // last reference destroys the shim and the layer's OH window.
    for (size_t i = 0; i < anws.size(); ++i) {
        if (anws[i] == nullptr) {
            continue;
        }
        if (i < strictRefused.size() && strictRefused[i]) {
            // A producer that may still reconnect must not lose its window: the session's
            // reference is kept -- a leak, logged -- rather than a free under a live
            // producer (PR-B review SF4).
            LOGW("disconnectLayerWindows: anw=%{public}p kept (leaked): its strict disconnect was refused",
                 anws[i]);
            continue;
        }
        oh_anw_unref_counted(anws[i]);
    }
}

std::vector<OHOS::sptr<OHOS::Surface>> OhSceneSessionClient::releaseLayers(const RecordPtr& rec,
                                                                          const std::vector<ChildPtr>& layers)
{
    std::vector<OHOS::sptr<OHOS::Surface>> producers;
    if (layers.empty()) {
        return producers;
    }
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        for (const ChildPtr& l : layers) {
            windowAlias_.erase(l->windowId);
        }
    }
    std::lock_guard<std::mutex> lk(rec->m);
    for (const ChildPtr& l : layers) {
        producers.push_back(l->producer);
        l->producer = nullptr;
    }
    return producers;
}

void OhSceneSessionClient::applyRootSteps(uint64_t rootId, const std::vector<RootOrderStep>& steps)
{
    for (const RootOrderStep& st : steps) {
        if (st.add) {
            oh_shim::OhRsAddChild(rootId, st.node, st.index);
        } else {
            oh_shim::OhRsRemoveChild(rootId, st.node);
        }
    }
}

// ============================================================================
// Connect (design 5.2) + child node (design 8.1)
// ============================================================================

OhMainSessionResult OhSceneSessionClient::connectMainSession(uint64_t ohTokenAddr,
                                                             const std::string& bundleName,
                                                             const std::string& moduleName,
                                                             const std::string& abilityName,
                                                             const std::string& windowName,
                                                             int32_t displayId,
                                                             int32_t requestedWidth, int32_t requestedHeight,
                                                             JavaVM* jvm, jobject javaWindow)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.connectMainSession",
                    "ohToken=0x%{public}llx bundle=%{public}s ability=%{public}s name=%{public}s",
                    (unsigned long long)ohTokenAddr, bundleName.c_str(), abilityName.c_str(),
                    windowName.c_str());
    OhMainSessionResult result;
    result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);

    // 1. SessionInfo from AMS (design 5.1).
    OhAbilitySessionRecord info;
    if (ohTokenAddr == 0 || !OhSessionRegistry::GetInstance().Find(ohTokenAddr, info)) {
        LOGE("connectMainSession: no SessionInfo for ohToken=0x%{public}llx - AMS did not deliver "
             "a sessionInfo with ScheduleAbilityTransaction (window %{public}s not connected)",
             (unsigned long long)ohTokenAddr, windowName.c_str());
        return result;
    }
    if (find(info.persistentId) != nullptr) {
        LOGE("connectMainSession: persistentId=%{public}d already connected (ohToken=0x%{public}llx)",
             info.persistentId, (unsigned long long)ohTokenAddr);
        return result;
    }

    // 2. ISession proxy.
    OHOS::sptr<OHOS::Rosen::ISession> session = OHOS::iface_cast<OHOS::Rosen::ISession>(info.sessionToken);
    if (session == nullptr) {
        LOGE("connectMainSession: sessionToken is not an ISession (persistentId=%{public}d)",
             info.persistentId);
        result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_NULLPTR);
        return result;
    }

    // 3-5. Record first, so an UpdateRect arriving during Connect finds it.
    auto rec = std::make_shared<SessionRecord>();
    rec->persistentId = info.persistentId;
    rec->ohTokenAddr = ohTokenAddr;
    rec->session = session;
    rec->identityToken = info.identityToken;
    rec->bundleName = bundleName;
    rec->windowNodeId = oh_shim::GenerateNodeId();
    rec->displayId = displayId;
    rec->width = requestedWidth;
    rec->height = requestedHeight;

    OHOS::sptr<OHOS::Rosen::WindowSessionProperty> property = new OHOS::Rosen::WindowSessionProperty();
    OHOS::Rosen::SessionInfo sessionInfo;
    sessionInfo.bundleName_ = bundleName;
    sessionInfo.moduleName_ = moduleName;
    sessionInfo.abilityName_ = abilityName;
    property->SetSessionInfo(sessionInfo);
    property->SetWindowName(windowName);
    property->SetWindowType(OHOS::Rosen::WindowType::WINDOW_TYPE_APP_MAIN_WINDOW);
    property->SetDisplayId(static_cast<uint64_t>(displayId));
    property->SetTokenState(true);
    rec->property = property;
    rec->stage = new OhSessionStage(info.persistentId, jvm, javaWindow);
    rec->channel = new OhWindowEventChannel(info.persistentId);
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        sessions_[info.persistentId] = rec;
    }

    // 6. Connect, then wait for the first UpdateRect (silent-failure guard, 5.2).
    OHOS::sptr<OHOS::IRemoteObject> abilityToken(reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr));
    OHOS::Rosen::SystemSessionConfig systemConfig;
    OHOS::sptr<OHOS::IRemoteObject> renderSession;
    std::shared_ptr<OHOS::Rosen::RSSurfaceNode> surfaceNode;   // wm patch 0011: never constructed
    WSError ret = session->Connect(rec->stage, rec->channel, rec->windowNodeId, systemConfig,
                                   renderSession, surfaceNode, property, abilityToken,
                                   rec->identityToken);
    const int32_t replyId = property->GetPersistentId();
    if (ret != WSError::WS_OK || replyId <= 0 || replyId != info.persistentId) {
        LOGE("connectMainSession: Connect failed ret=%{public}d replyPersistentId=%{public}d "
             "expected=%{public}d name=%{public}s",
             static_cast<int32_t>(ret), replyId, info.persistentId, windowName.c_str());
        take(info.persistentId);
        result.wsErr = static_cast<int32_t>(ret != WSError::WS_OK ? ret : WSError::WS_ERROR_INVALID_SESSION);
        return result;
    }
    {
        std::unique_lock<std::mutex> lk(rec->m);
        rec->renderSession = renderSession;
        rec->displayId = static_cast<int32_t>(property->GetDisplayId());
        if (!rec->cv.wait_for(lk, kConnectTimeout, [&rec] { return rec->rectArrived; })) {
            lk.unlock();
            LOGE("connectMainSession: no UpdateRect within %{public}lld ms after Connect "
                 "(persistentId=%{public}d) - disconnecting",
                 static_cast<long long>(kConnectTimeout.count()), info.persistentId);
            take(info.persistentId);
            session->Disconnect(true, rec->identityToken);
            result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
            return result;
        }
    }

    // 7. SELF_DRAWING child node carrying the hwui buffers (design 8.1).
    if (!createChildNode(rec, windowName)) {
        take(info.persistentId);
        session->Disconnect(true, rec->identityToken);
        result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_NULLPTR);
        return result;
    }

    g_lastAttachedSession.store(info.persistentId, std::memory_order_release);
    {
        std::lock_guard<std::mutex> lk(rec->m);
        result.persistentId = rec->persistentId;
        result.displayId = rec->displayId;
        result.x = rec->x;
        result.y = rec->y;
        result.width = rec->width;
        result.height = rec->height;
    }
    result.valid = true;
    result.wsErr = 0;
    LOGI("connectMainSession: persistentId=%{public}d windowNode=%{public}llu childNode=%{public}llu "
         "rect=[%{public}d,%{public}d %{public}dx%{public}d] display=%{public}d name=%{public}s",
         result.persistentId, (unsigned long long)rec->windowNodeId,
         (unsigned long long)rec->childNodeId, result.x, result.y, result.width, result.height,
         result.displayId, windowName.c_str());
    return result;
}

// ============================================================================
// Sub sessions (P2.2, design 7.4)
// ============================================================================

OHOS::sptr<OHOS::Rosen::ISceneSessionManager> OhSceneSessionClient::sceneSessionManager()
{
    std::lock_guard<std::mutex> lock(ssmMutex_);
    if (ssm_ != nullptr) {
        return ssm_;
    }
    // OH session_manager.cpp: InitMockSMSProxy -> InitSessionManagerServiceProxy
    // -> InitSceneSessionManagerProxy.
    auto samgr = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (samgr == nullptr) {
        LOGE("sceneSessionManager: no samgr");
        return nullptr;
    }
    OHOS::sptr<OHOS::IRemoteObject> mockObj = samgr->GetSystemAbility(kWindowManagerServiceId);
    auto mock = OHOS::iface_cast<OHOS::Rosen::IMockSessionManagerInterface>(mockObj);
    if (mock == nullptr) {
        LOGE("sceneSessionManager: SA %{public}d is not an IMockSessionManagerInterface (obj=%{public}p)",
             kWindowManagerServiceId, (void*)mockObj.GetRefPtr());
        return nullptr;
    }
    OHOS::sptr<OHOS::IRemoteObject> smsObj;
    OHOS::ErrCode ec = mock->GetSessionManagerService(smsObj);
    auto sms = OHOS::iface_cast<OHOS::Rosen::ISessionManagerService>(smsObj);
    if (ec != OHOS::ERR_OK || sms == nullptr) {
        LOGE("sceneSessionManager: GetSessionManagerService ec=%{public}d sms=%{public}p",
             (int)ec, (void*)sms.GetRefPtr());
        return nullptr;
    }
    OHOS::sptr<OHOS::IRemoteObject> ssmObj = sms->GetSceneSessionManager();
    auto ssm = OHOS::iface_cast<OHOS::Rosen::ISceneSessionManager>(ssmObj);
    if (ssm == nullptr) {
        LOGE("sceneSessionManager: GetSceneSessionManager returned %{public}p, not an ISceneSessionManager",
             (void*)ssmObj.GetRefPtr());
        return nullptr;
    }
    if (ssmDeath_ == nullptr) {
        ssmDeath_ = new SsmDeathRecipient([this] {
            std::lock_guard<std::mutex> l(ssmMutex_);
            ssm_ = nullptr;
            LOGW("sceneSessionManager: remote died, proxy dropped");
        });
    }
    if (!ssmObj->AddDeathRecipient(ssmDeath_)) {
        LOGW("sceneSessionManager: AddDeathRecipient failed (proxy kept)");
    }
    ssm_ = ssm;
    LOGI("sceneSessionManager: ISceneSessionManager acquired through SA %{public}d", kWindowManagerServiceId);
    return ssm_;
}

OhMainSessionResult OhSceneSessionClient::connectSubSession(int32_t parentWindowId, bool focusable,
                                                            bool touchable, const std::string& windowName,
                                                            int32_t x, int32_t y,
                                                            int32_t width, int32_t height,
                                                            JavaVM* jvm, jobject javaWindow,
                                                            bool internalDim, int32_t forcedZLevel,
                                                            uint32_t ohWindowFlags, int32_t zBand)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.connectSubSession",
                    "parent=%{public}d name=%{public}s rect=[%{public}d,%{public}d %{public}dx%{public}d]",
                    parentWindowId, windowName.c_str(), x, y, width, height);
    OhMainSessionResult result;
    result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_INVALID_PARENT);

    // 1. Parent: an alias resolves to its session (SceneBoard knows sessions only).
    RecordPtr parent = parentWindowId > 0 ? find(parentWindowId) : nullptr;
    if (parent == nullptr) {
        LOGE("connectSubSession: parent window %{public}d is not connected in this process "
             "(window %{public}s not created)", parentWindowId, windowName.c_str());
        return result;
    }
    int32_t parentId = 0;
    int32_t displayId = 0;
    uint64_t ohTokenAddr = 0;
    OHOS::Rosen::SessionInfo parentInfo;
    {
        std::lock_guard<std::mutex> lk(parent->m);
        parentId = parent->persistentId;
        displayId = parent->displayId;
        ohTokenAddr = parent->ohTokenAddr;
        if (parent->property != nullptr) {
            parentInfo = parent->property->GetSessionInfo();
        }
    }

    // 2. ISceneSessionManager.
    OHOS::sptr<OHOS::Rosen::ISceneSessionManager> ssm = sceneSessionManager();
    if (ssm == nullptr) {
        result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_NULLPTR);
        return result;
    }

    // 3. Property, as WindowSessionImpl::InitPropertyFromOption and
    //    WindowSceneSessionImpl::CreateAndConnectSpecificSession set it for an
    //    APP_SUB_WINDOW (parent from the in-process map, display of the parent,
    //    session info of the ability).
    OHOS::sptr<OHOS::Rosen::WindowSessionProperty> property = new OHOS::Rosen::WindowSessionProperty();
    OHOS::Rosen::SessionInfo info;
    info.bundleName_ = parentInfo.bundleName_;
    info.moduleName_ = parentInfo.moduleName_;
    info.abilityName_ = parentInfo.abilityName_;
    info.appIndex_ = parentInfo.appIndex_;
    property->SetSessionInfo(info);
    property->SetWindowName(windowName);
    property->SetWindowType(OHOS::Rosen::WindowType::WINDOW_TYPE_APP_SUB_WINDOW);
    // OH sub windows are moved / resized only in FLOATING mode (MoveTo checks it).
    property->SetWindowMode(OHOS::Rosen::WindowMode::WINDOW_MODE_FLOATING);
    property->SetDisplayId(static_cast<uint64_t>(displayId));
    property->SetParentId(parentId);
    property->SetParentPersistentId(parentId);
    property->SetFocusable(focusable);
    property->SetTouchable(touchable);
    if (ohWindowFlags != 0) {
        // P2.3: e.g. WINDOW_FLAG_IS_TOAST -- SceneBoard then parents the session
        // to the main window and treats it as a toast (SubWindowModalType::TYPE_TOAST).
        property->SetWindowFlags(property->GetWindowFlags() | ohWindowFlags);
    }
    // Sibling z order (P2.2): AOSP stacks a later window above an earlier one;
    // SceneBoard orders sibling sub sessions by subWindowZLevel.
    int32_t zLevel = forcedZLevel;
    if (zLevel == 0) {
        std::lock_guard<std::mutex> lk(parent->m);
        int32_t& next = parent->nextSubZOffset[zBand];
        if (next == 0) next = 2;
        zLevel = zBand + next;
        next += 2;
    }
    property->SetSubWindowZLevel(zLevel);
    OHOS::Rosen::Rect req = { x, y, static_cast<uint32_t>(width > 0 ? width : 0),
                              static_cast<uint32_t>(height > 0 ? height : 0) };
    property->SetRequestRect(req);
    OHOS::sptr<OHOS::IRemoteObject> token(reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr));
    property->SetTokenState(token != nullptr);

    // 4. Stage / channel / node, then connect.  The persistentId is known only
    //    from the reply, so stage and channel start unkeyed and are keyed right
    //    after it; the record goes into the table before any Show.  The first
    //    UpdateRect is not awaited: the request rect stands until SceneBoard
    //    pushes its own (OH's client does not wait for sub windows either).
    const uint64_t windowNodeId = oh_shim::GenerateNodeId();
    OHOS::sptr<OhSessionStage> stage = new OhSessionStage(0, jvm, javaWindow);
    OHOS::sptr<OhWindowEventChannel> channel = new OhWindowEventChannel(0);
    int32_t persistentId = 0;
    OHOS::sptr<OHOS::Rosen::ISession> session;
    OHOS::Rosen::SystemSessionConfig systemConfig;
    OHOS::sptr<OHOS::IRemoteObject> renderSession;
    std::shared_ptr<OHOS::Rosen::RSSurfaceNode> surfaceNode;   // wm patch 0015: never constructed
    OHOS::Rosen::WSErrorResult wr = ssm->CreateAndConnectSpecificSession(stage, channel, windowNodeId,
            property, persistentId, session, systemConfig, renderSession, surfaceNode, token);
    if (wr.errCode != WSError::WS_OK || persistentId <= 0 || session == nullptr) {
        LOGE("connectSubSession: CreateAndConnectSpecificSession failed ret=%{public}d msg=%{public}s "
             "persistentId=%{public}d session=%{public}p parent=%{public}d name=%{public}s",
             static_cast<int32_t>(wr.errCode), wr.errMsg.c_str(), persistentId,
             (void*)session.GetRefPtr(), parentId, windowName.c_str());
        if (wr.errCode == WSError::WS_OK && persistentId > 0) {
            ssm->DestroyAndDisconnectSpecificSession(persistentId);
        }
        result.wsErr = static_cast<int32_t>(wr.errCode != WSError::WS_OK ? wr.errCode
                                                                         : WSError::WS_ERROR_NULLPTR);
        return result;
    }
    stage->setPersistentId(persistentId);
    channel->setPersistentId(persistentId);
    property->SetPersistentId(persistentId);

    auto rec = std::make_shared<SessionRecord>();
    rec->persistentId = persistentId;
    rec->ohTokenAddr = ohTokenAddr;
    rec->session = session;
    rec->bundleName = parentInfo.bundleName_;
    rec->property = property;
    rec->stage = stage;
    rec->channel = channel;
    rec->renderSession = renderSession;
    rec->windowNodeId = windowNodeId;
    rec->displayId = static_cast<int32_t>(property->GetDisplayId());
    rec->x = x;
    rec->y = y;
    rec->width = width;
    rec->height = height;
    rec->rectArrived = true;
    rec->isSub = true;
    rec->parentPersistentId = parentId;
    rec->subZLevel = zLevel;
    rec->rectRequested = true;
    rec->reqX = x;
    rec->reqY = y;
    rec->reqW = width;
    rec->reqH = height;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        sessions_[persistentId] = rec;
    }

    // 5. SELF_DRAWING child node under the sub session's window node.
    if (!createChildNode(rec, windowName)) {
        take(persistentId);
        OHOS::Rosen::WSErrorResult dr = ssm->DestroyAndDisconnectSpecificSession(persistentId);
        LOGE("connectSubSession: child node failed, sub session %{public}d destroyed ret=%{public}d",
             persistentId, static_cast<int32_t>(dr.errCode));
        result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_NULLPTR);
        return result;
    }

    result.persistentId = persistentId;
    result.displayId = rec->displayId;
    result.x = x;
    result.y = y;
    result.width = width;
    result.height = height;
    result.valid = true;
    result.wsErr = 0;
    LOGI("connectSubSession: persistentId=%{public}d parent=%{public}d windowNode=%{public}llu "
         "childNode=%{public}llu rect=[%{public}d,%{public}d %{public}dx%{public}d] focusable=%{public}d "
         "touchable=%{public}d zLevel=%{public}d%{public}s name=%{public}s", persistentId, parentId,
         (unsigned long long)windowNodeId, (unsigned long long)rec->childNodeId, x, y, width, height,
         focusable ? 1 : 0, touchable ? 1 : 0, zLevel, internalDim ? " (adapter dim)" : "",
         windowName.c_str());
    return result;
}

bool OhSceneSessionClient::isSubSession(int32_t persistentId)
{
    std::lock_guard<std::mutex> lock(tableMutex_);
    auto it = sessions_.find(persistentId);
    return it != sessions_.end() && it->second->isSub;
}

int32_t OhSceneSessionClient::updateSessionRect(int32_t persistentId, int32_t x, int32_t y,
                                                int32_t width, int32_t height)
{
    RecordPtr rec;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto it = sessions_.find(persistentId);
        if (it == sessions_.end() || !it->second->isSub) {
            return 1;   // main window / alias: SceneBoard owns the geometry
        }
        rec = it->second;
    }
    if (width <= 0 || height <= 0) {
        return 0;
    }
    // SceneSession::UpdateSessionRectInner takes only the size from RESIZE and
    // only the position from MOVE, so OH's client sends them separately
    // (WindowSceneSessionImpl::Resize / MoveTo).  A frame whose size and
    // position both changed is sent as RESIZE then MOVE.
    bool sizeChanged = false;
    bool posChanged = false;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        sizeChanged = !rec->rectRequested || rec->reqW != width || rec->reqH != height;
        posChanged = !rec->rectRequested || rec->reqX != x || rec->reqY != y;
        if (!sizeChanged && !posChanged) {
            return 0;
        }
        rec->rectRequested = true;
        rec->reqX = x;
        rec->reqY = y;
        rec->reqW = width;
        rec->reqH = height;
        if (rec->property != nullptr) {
            OHOS::Rosen::Rect req = { x, y, static_cast<uint32_t>(width), static_cast<uint32_t>(height) };
            rec->property->SetRequestRect(req);
        }
    }
    OHOS::Rosen::WSRect rect = { x, y, width, height };
    WSError result = WSError::WS_OK;
    if (sizeChanged) {
        WSError r = rec->session->UpdateSessionRect(rect, OHOS::Rosen::SizeChangeReason::RESIZE);
        LOGI("updateSessionRect: sub %{public}d rect=[%{public}d,%{public}d %{public}dx%{public}d] "
             "RESIZE ret=%{public}d", persistentId, x, y, width, height, static_cast<int32_t>(r));
        if (r != WSError::WS_OK) {
            result = r;
        }
    }
    if (posChanged) {
        WSError r = rec->session->UpdateSessionRect(rect, OHOS::Rosen::SizeChangeReason::MOVE);
        LOGI("updateSessionRect: sub %{public}d rect=[%{public}d,%{public}d %{public}dx%{public}d] "
             "MOVE ret=%{public}d", persistentId, x, y, width, height, static_cast<int32_t>(r));
        if (r != WSError::WS_OK && result == WSError::WS_OK) {
            result = r;
        }
    }
    return static_cast<int32_t>(result);
}

bool OhSceneSessionClient::createSurfaceNode(int32_t windowId, const std::string& windowName,
                                             uint64_t& outNodeId, OHOS::sptr<OHOS::Surface>& outProducer)
{
    using OHOS::Rosen::RSRenderServiceConnectHub;
    outNodeId = 0;
    outProducer = nullptr;
    auto conn = RSRenderServiceConnectHub::GetClientToRenderConnection(
        RSRenderServiceConnectHub::GetDefaultTokenMaskId());
    if (conn == nullptr) {
        LOGE("createChildNode: no RS render connection (persistentId=%{public}d)", windowId);
        return false;
    }
    const uint64_t childId = oh_shim::GenerateNodeId();
    OHOS::Rosen::RSSurfaceRenderNodeConfig cfg;
    cfg.id = childId;
    cfg.name = windowName;
    cfg.nodeType = OHOS::Rosen::RSSurfaceNodeType::SELF_DRAWING_NODE;
    OHOS::sptr<OHOS::Surface> producer;
    int ec = conn->CreateNodeAndSurface(cfg, producer, /*unobscured=*/false);
    if (ec != 0 || producer == nullptr) {
        LOGE("createChildNode: CREATE_NODE_AND_SURFACE failed ec=%{public}d producer=%{public}p "
             "(persistentId=%{public}d)", ec, (void*)producer.GetRefPtr(), windowId);
        return false;
    }
    outNodeId = childId;
    outProducer = producer;
    return true;
}

void OhSceneSessionClient::attachSurfaceNode(uint64_t parentId, uint64_t childId, int32_t index,
                                             int32_t w, int32_t h)
{
    oh_shim::OhRsAddChild(parentId, childId, index);
    oh_shim::OhRsSetBounds(childId, 0.0f, 0.0f, static_cast<float>(w), static_cast<float>(h));
    oh_shim::OhRsSetFrame(childId, 0.0f, 0.0f, static_cast<float>(w), static_cast<float>(h));
}

bool OhSceneSessionClient::createChildNode(const RecordPtr& rec, const std::string& windowName)
{
    uint64_t childId = 0;
    OHOS::sptr<OHOS::Surface> producer;
    if (!createSurfaceNode(rec->persistentId, windowName, childId, producer)) {
        return false;
    }
    std::lock_guard<std::mutex> order(rec->rsOrder);   // the root id is published with its RS commands
    const uint64_t rootId = oh_shim::GenerateNodeId();
    int32_t w = 0;
    int32_t h = 0;
    bool live = false;
    {
        // Lock order tableMutex_ -> rec->m: publish only into the live record --
        // a disconnect / onDestroy that took it (and ran destroyChildNode) before
        // this point would otherwise leave the new nodes orphaned in RS (PR #142
        // review, DeepSeek SF1).
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto it = sessions_.find(rec->persistentId);
        live = it != sessions_.end() && it->second == rec;
    }
    if (!live) {
        LOGE("createChildNode: persistentId=%{public}d torn down before its nodes were placed - dropping "
             "child %{public}llu", rec->persistentId, (unsigned long long)childId);
        oh_shim::OhRsDestroyNode(childId);   // never added anywhere
        oh_shim::OhRsFlush();
        return false;
    }
    {
        std::lock_guard<std::mutex> lk(rec->m);
        rec->rootNodeId = rootId;
        rec->rootFrameSet = false;
        rec->childNodeId = childId;
        rec->emptyRectNoted = false;   // a new content node: its first empty-rect refusal is said (PR #195 review N4)
        rec->producer = producer;
        w = rec->width;
        h = rec->height;
    }
    // One transaction, OH ArkUI order (RSRootNode::Create -> RSUIDirector
    // AttachSurface / SetEnableRender): root node under the window node, then
    // the SELF_DRAWING child under the root.  The root's FRAME is left unset
    // here: RS's IsFirstFrameReadyToDraw needs a root frame > 0, so setting it
    // at the first drawn frame (notifyFirstFrame) keeps SceneBoard's starting
    // window up until there is content to show.
    oh_shim::OhRsCreateRootNode(rootId);
    oh_shim::OhRsSetBounds(rootId, 0.0f, 0.0f, static_cast<float>(w), static_cast<float>(h));
    oh_shim::OhRsAttachRootToSurface(rootId, rec->windowNodeId);
    oh_shim::OhRsSetRootEnableRender(rootId, true);
    attachSurfaceNode(rootId, childId, 0, w, h);
    oh_shim::OhRsFlush();
    LOGI("createChildNode: persistentId=%{public}d child=%{public}llu under root=%{public}llu "
         "under window=%{public}llu size=%{public}dx%{public}d producer uniqueId=0x%{public}llx",
         rec->persistentId, (unsigned long long)childId, (unsigned long long)rootId,
         (unsigned long long)rec->windowNodeId, w, h, (unsigned long long)producer->GetUniqueId());
    return true;
}

void OhSceneSessionClient::destroyChildNode(const RecordPtr& rec)
{
    std::unique_lock<std::mutex> order(rec->rsOrder);
    uint64_t childId = 0;
    uint64_t rootId = 0;
    uint64_t dimBlurId = 0;
    uint64_t dimColorId = 0;
    void* anw = nullptr;
    std::vector<ChildPtr> extras;
    std::vector<void*> extraAnws;
    std::vector<ChildPtr> layers;
    std::vector<void*> layerAnws;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        childId = rec->childNodeId;
        rootId = rec->rootNodeId;
        dimBlurId = rec->dimBlurNodeId;
        dimColorId = rec->dimColorNodeId;
        rec->dimBlurNodeId = 0;
        rec->dimColorNodeId = 0;
        anw = rec->ohNativeWindow;
        rec->ohNativeWindow = nullptr;
        rec->childNodeId = 0;
        rec->rootNodeId = 0;
        rec->rootFrameSet = false;
        extras.swap(rec->extraWindows);
        rec->rootWindowPos = 0;
        for (const ChildPtr& c : extras) {
            extraAnws.push_back(c->ohNativeWindow);
            c->ohNativeWindow = nullptr;
        }
        layers = takeLayersLocked(rec, 0, layerAnws);
    }
    if (!extras.empty()) {
        std::lock_guard<std::mutex> lock(tableMutex_);
        for (const ChildPtr& c : extras) {
            windowAlias_.erase(c->windowId);
        }
    }
    markLayerWindowsAbandoned(layerAnws);
    if (childId != 0 || rootId != 0 || !extras.empty() || !layers.empty() || dimBlurId != 0) {
        // The dim layer (P2.2) hangs under the root node: it goes before it.
        if (dimBlurId != 0) {
            if (dimColorId != 0) {
                oh_shim::OhRsRemoveChild(dimBlurId, dimColorId);
                oh_shim::OhRsDestroyNode(dimColorId);
            }
            if (rootId != 0) {
                oh_shim::OhRsRemoveChild(rootId, dimBlurId);
            }
            oh_shim::OhRsDestroyNode(dimBlurId);
        }
        // Layer surfaces (B-4) and task windows hang under the root node: they go before it.
        destroyLayerNodes(rootId, layers);
        for (const ChildPtr& c : extras) {
            if (rootId != 0) {
                oh_shim::OhRsRemoveChild(rootId, c->nodeId);
            }
            oh_shim::OhRsDestroyNode(c->nodeId);
        }
        if (childId != 0) {
            oh_shim::OhRsRemoveChild(rootId != 0 ? rootId : rec->windowNodeId, childId);
            oh_shim::OhRsDestroyNode(childId);
        }
        if (rootId != 0) {
            oh_shim::OhRsRemoveChild(rec->windowNodeId, rootId);
            oh_shim::OhRsDestroyNode(rootId);
        }
        oh_shim::OhRsFlush();
    }
    // Refcount-aware: frees the wrapper only when no other holder (hwui
    // RenderThread) still has it acquired.
    if (anw != nullptr) {
        oh_anw_try_release(reinterpret_cast<struct ANativeWindow*>(anw));
    }
    for (void* extraAnw : extraAnws) {
        if (extraAnw != nullptr) {
            oh_anw_try_release(reinterpret_cast<struct ANativeWindow*>(extraAnw));
        }
    }
    const auto layerProducers = releaseLayers(rec, layers);
    order.unlock();
    disconnectLayerWindows(layerAnws, layerProducers);
    if (!layers.empty()) {
        LOGI("destroyChildNode: persistentId=%{public}d also tore down %{public}zu layer surface(s)",
             rec->persistentId, layers.size());
    }
    for (const ChildPtr& c : extras) {
        int32_t expected = c->windowId;
        g_lastAttachedSession.compare_exchange_strong(expected, 0, std::memory_order_acq_rel);
    }
    if (!extras.empty()) {
        LOGI("destroyChildNode: persistentId=%{public}d also tore down %{public}zu task window(s)",
             rec->persistentId, extras.size());
    }
    std::lock_guard<std::mutex> lk(rec->m);
    rec->producer = nullptr;
    for (const ChildPtr& c : extras) {
        c->producer = nullptr;
    }
}

// ============================================================================
// Task windows (Android task in-process, stage T1)
// ============================================================================

int32_t OhSceneSessionClient::attachTaskWindow(int32_t sessionId, const std::string& windowName,
                                               OhMainSessionResult* out)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.attachTaskWindow", "session=%{public}d name=%{public}s",
                    sessionId, windowName.c_str());
    OhMainSessionResult local;
    OhMainSessionResult& result = (out != nullptr) ? *out : local;
    result = OhMainSessionResult();
    result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);

    RecordPtr rec = find(sessionId);
    if (rec == nullptr) {
        LOGE("attachTaskWindow: unknown session=%{public}d (name=%{public}s)", sessionId, windowName.c_str());
        return -1;
    }
    uint64_t rootId = 0;
    int32_t w = 0;
    int32_t h = 0;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        rootId = rec->rootNodeId;
        w = rec->width;
        h = rec->height;
    }
    if (rootId == 0) {
        LOGE("attachTaskWindow: session persistentId=%{public}d has no root node (name=%{public}s)",
             rec->persistentId, windowName.c_str());
        return -1;
    }

    uint64_t nodeId = 0;
    OHOS::sptr<OHOS::Surface> producer;
    if (!createSurfaceNode(rec->persistentId, windowName, nodeId, producer)) {
        result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_NULLPTR);
        return -1;
    }
    // The node goes into the record and under the root in one operation: no
    // other operation computes root indices without it, and nothing is sent to a
    // root torn down since rootId was read (PR #142 review, DeepSeek SF1).
    std::lock_guard<std::mutex> order(rec->rsOrder);

    auto child = std::make_shared<ChildWindow>();
    child->windowId = -1;
    child->nodeId = nodeId;
    child->producer = producer;

    int32_t windowId = -1;
    bool registered = false;
    bool idExhausted = false;
    int32_t curW = w;
    int32_t curH = h;
    {
        // Lock order tableMutex_ -> rec->m: the record must still be the live
        // one (not taken by disconnect / onDestroy) and keep the same root node.
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto it = sessions_.find(rec->persistentId);
        if (it != sessions_.end() && it->second == rec) {
            std::lock_guard<std::mutex> lk(rec->m);
            if (rec->rootNodeId == rootId) {
                const int32_t id = nextWindowId_.fetch_add(1);
                if (id < kFirstTaskWindowId) {
                    idExhausted = true;   // wrapped past INT32_MAX: ids are never reused
                } else {
                    windowId = id;
                    child->windowId = windowId;
                    rec->extraWindows.push_back(child);
                    windowAlias_[windowId] = rec->persistentId;
                    registered = true;
                    curW = rec->width;
                    curH = rec->height;
                    result.displayId = rec->displayId;
                    result.x = rec->x;
                    result.y = rec->y;
                    result.width = rec->width;
                    result.height = rec->height;
                }
            }
        }
    }
    if (!registered) {
        LOGE("attachTaskWindow: %{public}s (session persistentId=%{public}d name=%{public}s) - "
             "dropping node %{public}llu",
             idExhausted ? "window id space exhausted" : "session torn down while attaching",
             rec->persistentId, windowName.c_str(), (unsigned long long)nodeId);
        oh_shim::OhRsDestroyNode(nodeId);   // never added under the root
        oh_shim::OhRsFlush();
        result = OhMainSessionResult();
        result.wsErr = static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
        return -1;
    }
    // Appended last under the root node = drawn above the root child and every
    // earlier task window, and above their layer surfaces (root_child_order.h:
    // a new window's group is the top one).
    // A new top window lands above the dim layer, which stays right below its
    // dimming window (P2.2, AOSP relative layer).
    attachSurfaceNode(rootId, nodeId, -1, w, h);
    oh_shim::OhRsFlush();
    // An UpdateRect that landed between the size read and the registration did
    // not see this window: catch up.
    if ((curW != w || curH != h) && curW > 0 && curH > 0) {
        oh_shim::OhRsSetBounds(nodeId, 0.0f, 0.0f, static_cast<float>(curW), static_cast<float>(curH));
        oh_shim::OhRsSetFrame(nodeId, 0.0f, 0.0f, static_cast<float>(curW), static_cast<float>(curH));
        oh_shim::OhRsFlush();
        setProducerBufferGeometry(windowId, curW, curH);
    }

    g_lastAttachedSession.store(windowId, std::memory_order_release);
    result.persistentId = windowId;
    result.valid = true;
    result.wsErr = 0;
    LOGI("attachTaskWindow: window=%{public}d session=%{public}d child=%{public}llu on top under "
         "root=%{public}llu size=%{public}dx%{public}d producer uniqueId=0x%{public}llx name=%{public}s",
         windowId, rec->persistentId, (unsigned long long)nodeId, (unsigned long long)rootId,
         curW, curH, (unsigned long long)producer->GetUniqueId(), windowName.c_str());
    return windowId;
}

// ============================================================================
// Layer surfaces (B-4 Phase 1: SurfaceView BLAST layers)
// ============================================================================

// B-4 Part 3 review: a refused attach is said once per (package, layer name) -- the trigger tries each new layer,
// and SurfaceView re-creates its layer on every traversal while it has no surface (the C1 dedupe's case).
namespace {
bool FirstB4Note(const std::string& pkg, const std::string& name, const char* what)
{
    static std::mutex mu;
    static std::set<std::string> noted;
    std::lock_guard<std::mutex> lock(mu);
    return noted.insert(std::string(what) + '\n' + pkg + '\n' + name).second;
}
}  // namespace

int32_t OhSceneSessionClient::attachLayerSurface(int32_t ownerWindowId, const std::string& name, int32_t width,
                                                 int32_t height, int32_t subLayer)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.attachLayerSurface", "owner=%{public}d name=%{public}s",
                    ownerWindowId, name.c_str());
    RecordPtr rec;
    ChildPtr ownerChild;
    if (width <= 0 || height <= 0 || !resolveWindow(ownerWindowId, rec, ownerChild)) {
        LOGE("attachLayerSurface: unknown owner window=%{public}d or empty size %{public}dx%{public}d "
             "(name=%{public}s)", ownerWindowId, width, height, name.c_str());
        return -1;
    }
    if (ownerChild != nullptr && ownerChild->layerOwner != 0) {
        LOGE("attachLayerSurface: owner %{public}d is a layer surface, not a window (name=%{public}s)",
             ownerWindowId, name.c_str());
        return -1;
    }
    uint64_t rootId = 0;
    std::string pkg;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        rootId = rec->rootNodeId;
        pkg = rec->bundleName;
    }
    const char* placement = subLayer < 0 ? "below" : "above";
    const B4LayerDecision decision = DecideB4Layer(readParam(kB4LayerParam), readParam(kB4LayerOffParam), pkg);
    if (!decision.layer) {
        if (FirstB4Note(pkg, name, "switch"))
        LOGW("[B-4] attachLayerSurface %{public}s %{public}s placement=%{public}s switch=%{public}s - no layer "
             "surface (C1 answer)", pkg.c_str(), name.c_str(), placement, decision.why);
        return -1;
    }
    if (rootId == 0) {
        if (FirstB4Note(pkg, name, "noroot"))
        LOGE("attachLayerSurface: session persistentId=%{public}d has no root node (owner=%{public}d "
             "name=%{public}s)", rec->persistentId, ownerWindowId, name.c_str());
        return -1;
    }
    uint64_t nodeId = 0;
    OHOS::sptr<OHOS::Surface> producer;
    if (!createSurfaceNode(ownerWindowId, name, nodeId, producer)) {
        return -1;
    }
    // The record change and its RS commands run under rec->rsOrder (PR #142 review
    // B1 / S1).  The node above is created before it -- a synchronous RS IPC -- so
    // an onUpdateRect or a detach on this session does not queue behind it (PR #157
    // review); the owner is resolved again under the lock.
    std::unique_lock<std::mutex> order;
    RecordPtr again;
    ChildPtr againChild;
    if (!resolveWindowOrdered(ownerWindowId, again, againChild, order) || again != rec) {
        LOGE("attachLayerSurface: owner window=%{public}d went away while its node was created - dropping node "
             "%{public}llu (name=%{public}s)", ownerWindowId, (unsigned long long)nodeId, name.c_str());
        oh_shim::OhRsDestroyNode(nodeId);   // never added under the root
        oh_shim::OhRsFlush();
        return -1;
    }
    auto layer = std::make_shared<ChildWindow>();
    layer->windowId = -1;
    layer->nodeId = nodeId;
    layer->producer = producer;
    layer->layerOwner = ownerWindowId;
    layer->subLayer = subLayer;
    layer->hasRect = true;   // the bounds / frame sent below
    layer->rectW = static_cast<float>(width);
    layer->rectH = static_cast<float>(height);

    int32_t alias = -1;
    bool idExhausted = false;
    bool ownerVisible = true;
    float ownerAlpha = 1.0f;
    std::vector<RootOrderStep> steps;
    {
        // Lock order tableMutex_ -> rec->m: the record must still be the live
        // one, keep the same root node and still hold the owner window.
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto it = sessions_.find(rec->persistentId);
        if (it != sessions_.end() && it->second == rec) {
            std::lock_guard<std::mutex> lk(rec->m);
            const int ownerState = windowVisibilityLocked(rec, ownerWindowId);
            if (rec->rootNodeId == rootId && ownerState >= 0) {
                const int32_t id = nextWindowId_.fetch_add(1);
                if (id < kFirstTaskWindowId) {
                    idExhausted = true;   // wrapped past INT32_MAX: ids are never reused
                } else {
                    alias = id;
                    layer->windowId = id;
                    layer->layerSeq = rec->nextLayerSeq++;
                    rec->layerSurfaces.push_back(layer);
                    windowAlias_[id] = rec->persistentId;
                    ownerVisible = ownerState == 1;
                    ownerAlpha = windowAlphaLocked(rec, ownerWindowId);
                    steps = PlaceInRootOrder(rootOrderLocked(rec), {nodeId}, false);
                }
            }
        }
    }
    if (alias < 0) {
        LOGE("attachLayerSurface: %{public}s (owner=%{public}d session=%{public}d name=%{public}s) - "
             "dropping node %{public}llu",
             idExhausted ? "window id space exhausted" : "owner window or session torn down while attaching",
             ownerWindowId, rec->persistentId, name.c_str(), (unsigned long long)nodeId);
        oh_shim::OhRsDestroyNode(nodeId);   // never added under the root
        oh_shim::OhRsFlush();
        return -1;
    }
    applyRootSteps(rootId, steps);
    oh_shim::OhRsSetBounds(nodeId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
    oh_shim::OhRsSetFrame(nodeId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
    // B-4 Part 2: the buffer (BBQ size, possibly setFixedSize-smaller) is scaled to
    // the node, as SurfaceFlinger scales a SurfaceView layer; RS's default is
    // TOP_LEFT for a SELF_DRAWING node (FrameGravity 5 in the O3 dumps).
    oh_shim::OhRsSetFrameGravity(nodeId, static_cast<int32_t>(OHOS::Rosen::Gravity::RESIZE));
    if (!ownerVisible) {
        oh_shim::OhRsSetVisible(nodeId, false);
    }
    if (ownerAlpha != 1.0f) {
        oh_shim::OhRsSetAlpha(nodeId, ownerAlpha);   // the layer follows its owner's alpha (Part 4)
    }
    oh_shim::OhRsFlush();
    LOGI("attachLayerSurface: alias=%{public}d owner=%{public}d session=%{public}d node=%{public}llu "
         "subLayer=%{public}d index=%{public}d under root=%{public}llu size=%{public}dx%{public}d "
         "visible=%{public}d producer uniqueId=0x%{public}llx name=%{public}s",
         alias, ownerWindowId, rec->persistentId, (unsigned long long)nodeId, subLayer,
         steps.empty() ? -1 : steps.back().index, (unsigned long long)rootId, width, height,
         ownerVisible ? 1 : 0, (unsigned long long)producer->GetUniqueId(), name.c_str());
    LOGW("[B-4] attachLayerSurface %{public}s %{public}s placement=%{public}s switch=%{public}s alias=%{public}d "
         "owner=%{public}d", pkg.c_str(), name.c_str(), placement, decision.why, alias, ownerWindowId);
    return alias;
}

void OhSceneSessionClient::detachLayerSurface(int32_t alias)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.detachLayerSurface", "alias=%{public}d", alias);
    RecordPtr rec = recordOfAlias(alias);
    if (rec == nullptr) {
        LOGW("detachLayerSurface: alias=%{public}d is not a live layer surface", alias);
        return;
    }
    // The record change reaches RS before any later operation on this record is
    // decided (PR #142 review B1 / S1: commands sent after unlock reached RS out
    // of order -- a stale ability bg alpha, and below-layers out of z order).
    std::unique_lock<std::mutex> order(rec->rsOrder);
    ChildPtr layer;
    uint64_t rootId = 0;
    std::vector<void*> anws;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto a = windowAlias_.find(alias);
        auto it = (a != windowAlias_.end()) ? sessions_.find(a->second) : sessions_.end();
        if (it != sessions_.end() && it->second == rec) {
            std::lock_guard<std::mutex> lk(it->second->m);
            for (auto l = it->second->layerSurfaces.begin(); l != it->second->layerSurfaces.end(); ++l) {
                if ((*l)->windowId == alias) {
                    layer = *l;
                    it->second->layerSurfaces.erase(l);
                    break;
                }
            }
            if (layer != nullptr) {
                rootId = rec->rootNodeId;
                anws.push_back(layer->ohNativeWindow);
                layer->ohNativeWindow = nullptr;
            }
        }
    }
    if (layer == nullptr) {
        LOGW("detachLayerSurface: alias=%{public}d is not a live layer surface", alias);
        return;
    }
    markLayerWindowsAbandoned(anws);
    destroyLayerNodes(rootId, {layer});
    oh_shim::OhRsFlush();
    const auto producers = releaseLayers(rec, {layer});
    order.unlock();
    disconnectLayerWindows(anws, producers);
    LOGI("detachLayerSurface: alias=%{public}d owner=%{public}d session=%{public}d node=%{public}llu removed",
         alias, layer->layerOwner, rec->persistentId, (unsigned long long)layer->nodeId);
}

void OhSceneSessionClient::detachTaskWindow(int32_t windowId)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.detachTaskWindow", "window=%{public}d", windowId);
    // The window and its layer surfaces leave the record and RS in one operation:
    // no layer operation decides against this owner in between (PR #142 review).
    RecordPtr held = recordOfAlias(windowId);
    std::unique_lock<std::mutex> order;
    if (held != nullptr) {
        order = std::unique_lock<std::mutex>(held->rsOrder);
    }
    RecordPtr rec;
    int32_t ownerId = 0;
    enum class Refusal { NONE, UNKNOWN, MOVED, LAYER } refusal = Refusal::NONE;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        auto a = windowAlias_.find(windowId);
        if (a == windowAlias_.end()) {
            refusal = Refusal::UNKNOWN;
        } else {
            ownerId = a->second;
            auto it = sessions_.find(ownerId);
            if (it != sessions_.end()) {
                rec = it->second;
            }
            bool isLayer = false;
            if (rec != nullptr && rec == held) {
                std::lock_guard<std::mutex> lk(rec->m);   // lock order tableMutex_ -> rec->m
                for (const ChildPtr& l : rec->layerSurfaces) {
                    isLayer = isLayer || l->windowId == windowId;
                }
            }
            if (rec != nullptr && rec != held) {
                refusal = Refusal::MOVED;   // not the record this call was ordered for
            } else if (isLayer) {
                refusal = Refusal::LAYER;
            } else {
                windowAlias_.erase(a);
            }
        }
    }
    if (refusal == Refusal::UNKNOWN) {
        LOGW("detachTaskWindow: unknown window=%{public}d", windowId);
        return;
    }
    if (refusal == Refusal::MOVED) {
        LOGW("detachTaskWindow: window=%{public}d changed owner record while waiting - not detached", windowId);
        return;
    }
    if (refusal == Refusal::LAYER) {
        LOGW("detachTaskWindow: window=%{public}d is a layer surface of session=%{public}d, not a task "
             "window - left to detachLayerSurface", windowId, ownerId);
        return;
    }
    if (rec == nullptr) {
        LOGW("detachTaskWindow: window=%{public}d owner session=%{public}d already gone", windowId, ownerId);
        return;
    }
    ChildPtr child;
    uint64_t rootId = 0;
    void* anw = nullptr;
    std::vector<ChildPtr> layers;
    std::vector<void*> layerAnws;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        for (size_t i = 0; i < rec->extraWindows.size(); ++i) {
            if (rec->extraWindows[i]->windowId != windowId) {
                continue;
            }
            child = rec->extraWindows[i];
            // A ROOT dim layer right below this window stays where it is in RS,
            // which is right below the next window up once this group is gone.
            if (rec->dimPlace == SessionRecord::DimPlace::ROOT && rec->dimBelowWindow == windowId) {
                // The window right above in z order: the root window when it sits
                // at i + 1, else the next task window; none = the dim stays on top
                // (root_child_order.h).
                int32_t next = 0;
                if (rec->rootWindowPos == i + 1) {
                    next = rec->persistentId;
                } else if (i + 1 < rec->extraWindows.size()) {
                    next = rec->extraWindows[i + 1]->windowId;
                }
                rec->dimBelowWindow = next;
            }
            rec->extraWindows.erase(rec->extraWindows.begin() + static_cast<std::ptrdiff_t>(i));
            if (i < rec->rootWindowPos) {
                --rec->rootWindowPos;
            }
            break;
        }
        if (child != nullptr) {
            rootId = rec->rootNodeId;
            anw = child->ohNativeWindow;
            child->ohNativeWindow = nullptr;
            layers = takeLayersLocked(rec, windowId, layerAnws);
        }
    }
    if (child == nullptr) {
        LOGW("detachTaskWindow: window=%{public}d not attached to session=%{public}d", windowId, ownerId);
        return;
    }
    markLayerWindowsAbandoned(layerAnws);
    destroyLayerNodes(rootId, layers);   // the window's layer surfaces go with it, before it
    if (rootId != 0) {
        oh_shim::OhRsRemoveChild(rootId, child->nodeId);
    }
    oh_shim::OhRsDestroyNode(child->nodeId);
    oh_shim::OhRsFlush();
    // Refcount-aware, as in destroyChildNode.
    if (anw != nullptr) {
        oh_anw_try_release(reinterpret_cast<struct ANativeWindow*>(anw));
    }
    const auto layerProducers = releaseLayers(rec, layers);
    {
        std::lock_guard<std::mutex> lk(rec->m);
        child->producer = nullptr;
    }
    order.unlock();
    disconnectLayerWindows(layerAnws, layerProducers);
    // The session's root window is still alive: it becomes the hint again.
    int32_t expected = windowId;
    g_lastAttachedSession.compare_exchange_strong(expected, ownerId, std::memory_order_acq_rel);
    LOGI("detachTaskWindow: window=%{public}d session=%{public}d child=%{public}llu removed "
         "(%{public}zu layer surface(s) with it)", windowId, ownerId, (unsigned long long)child->nodeId,
         layers.size());
}

int32_t OhSceneSessionClient::setTaskWindowVisible(int32_t windowId, bool visible)
{
    return setWindowVisible(windowId, visible, true);
}

int32_t OhSceneSessionClient::setWindowVisible(int32_t windowId, bool visible, bool flush)
{
    RecordPtr rec;
    ChildPtr child;
    std::unique_lock<std::mutex> order;
    if (!resolveWindowOrdered(windowId, rec, child, order)) {
        LOGE("setTaskWindowVisible: unknown window=%{public}d", windowId);
        return -1;
    }
    uint64_t nodeId = 0;
    std::vector<std::pair<uint64_t, bool>> layerNodes;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        nodeId = (child != nullptr) ? child->nodeId : rec->childNodeId;
        if (nodeId != 0 && child != nullptr && child->layerOwner != 0) {
            // One layer surface: shown only while its container and its owner window are.
            child->visible = visible;
            visible = visible && child->containerVisible && windowVisibilityLocked(rec, child->layerOwner) == 1;
        } else if (nodeId != 0) {
            if (child != nullptr) {
                child->visible = visible;
            } else {
                rec->rootChildVisible = visible;
            }
            for (const ChildPtr& l : rec->layerSurfaces) {
                if (l->layerOwner == windowId) {
                    layerNodes.emplace_back(l->nodeId, visible && l->visible && l->containerVisible);
                }
            }
        }
    }
    if (nodeId == 0) {
        LOGE("setTaskWindowVisible: window=%{public}d has no child node", windowId);
        return -1;
    }
    oh_shim::OhRsSetVisible(nodeId, visible);
    for (const auto& ln : layerNodes) {
        oh_shim::OhRsSetVisible(ln.first, ln.second);
    }
    if (flush) {
        oh_shim::OhRsFlush();
        LOGI("setWindowVisible: window=%{public}d session=%{public}d node=%{public}llu visible=%{public}d",
             windowId, rec->persistentId, (unsigned long long)nodeId, visible ? 1 : 0);
    }
    return 0;
}

int32_t OhSceneSessionClient::setLayerState(int32_t alias, uint64_t version, const LayerState& s)
{
    RecordPtr rec;
    ChildPtr child;
    std::unique_lock<std::mutex> order;
    if (!resolveWindowOrdered(alias, rec, child, order) || child == nullptr || child->layerOwner == 0) {
        LOGE("setLayerState: alias=%{public}d is not a layer surface", alias);
        return -1;
    }
    uint64_t nodeId = 0;
    uint64_t rootId = 0;
    bool sendRect = false;
    bool sayRect = false;
    bool sendAlpha = false;
    bool sendVisible = false;
    float nodeAlpha = 1.0f;
    bool nodeVisible = true;
    std::vector<RootOrderStep> steps;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        if (child->nodeId == 0) {
            return -1;   // nothing changed: no state, no version
        }
        if (version <= child->stateVersion) {
            LOGI("setLayerState: alias=%{public}d version %{public}llu not newer than %{public}llu - dropped",
                 alias, (unsigned long long)version, (unsigned long long)child->stateVersion);
            return 1;
        }
        child->stateVersion = version;
        nodeId = child->nodeId;
        const float alphaBefore = child->alpha * child->containerAlpha * windowAlphaLocked(rec, child->layerOwner);
        const bool visibleBefore = child->visible && child->containerVisible
                && windowVisibilityLocked(rec, child->layerOwner) == 1;
        // F3 (PR #195 review S1): an empty rect is dropped -- no hasRect, nothing sent -- and the rest of the update
        // still applies; said once per layer (its own flag, so setWindowBounds' line for the alias stays its own).
        const bool rectRefused = (s.mask & kLayerRect) != 0
                && RefuseEmptyRectLocked(s.w, s.h, child->stateEmptyRectNoted, sayRect);
        if ((s.mask & kLayerRect) != 0 && !rectRefused && !(child->hasRect && child->rectX == s.x && child->rectY == s.y
                                            && child->rectW == s.w && child->rectH == s.h)) {
            child->hasRect = true;
            child->rectX = s.x;
            child->rectY = s.y;
            child->rectW = s.w;
            child->rectH = s.h;
            sendRect = true;
        }
        if ((s.mask & kLayerContainerAlpha) != 0) {
            child->containerAlpha = s.containerAlpha;
        }
        if ((s.mask & kLayerContainerVisible) != 0) {
            child->containerVisible = s.containerVisible;
        }
        if ((s.mask & kLayerAlpha) != 0) {
            child->alpha = s.alpha;
        }
        if ((s.mask & kLayerVisible) != 0) {
            child->visible = s.visible;
        }
        nodeAlpha = child->alpha * child->containerAlpha * windowAlphaLocked(rec, child->layerOwner);
        nodeVisible = child->visible && child->containerVisible && windowVisibilityLocked(rec, child->layerOwner) == 1;
        sendAlpha = nodeAlpha != alphaBefore;
        sendVisible = nodeVisible != visibleBefore;
        if ((s.mask & kLayerSubLayer) != 0 && child->subLayer != s.subLayer) {
            child->subLayer = s.subLayer;
            rootId = rec->rootNodeId;
            steps = PlaceInRootOrder(rootOrderLocked(rec), {child->nodeId}, true);
        }
    }
    if (sendRect) {
        oh_shim::OhRsSetBounds(nodeId, s.x, s.y, s.w, s.h);   // bounds and frame as a pair, as oh_rs_set_layer_bounds
        oh_shim::OhRsSetFrame(nodeId, s.x, s.y, s.w, s.h);
    }
    if (sayRect) {
        LOGW("setLayerState: alias=%{public}d empty rect [%{public}.1f,%{public}.1f,%{public}.1f,%{public}.1f] not written "
             "(invariant: an empty rectangle never overwrites a layer node; the rest of the update applied; westlake "
             "6b80c26)", alias, s.x, s.y, s.w, s.h);
    }
    if (sendAlpha) {
        oh_shim::OhRsSetAlpha(nodeId, nodeAlpha);
    }
    if (sendVisible) {
        oh_shim::OhRsSetVisible(nodeId, nodeVisible);
    }
    if (rootId != 0) {
        applyRootSteps(rootId, steps);
        LOGI("setLayerState: alias=%{public}d subLayer=%{public}d (%{public}s its owner's hwui node)", alias,
             s.subLayer, s.subLayer < 0 ? "below" : "above");
    }
    return 0;
}

int32_t OhSceneSessionClient::setWindowBounds(int32_t windowId, float x, float y, float w, float h)
{
    RecordPtr rec;
    ChildPtr child;
    std::unique_lock<std::mutex> order;
    if (!resolveWindowOrdered(windowId, rec, child, order)) {
        LOGE("setWindowBounds: unknown window=%{public}d", windowId);
        return -1;
    }
    // Surface design F3 (invariant, RefuseEmptyRectLocked): an empty rectangle never overwrites a window / content
    // node or a layer node.  Android hides a layer by visibility, never by a 0x0 rect; a 0x0 bounds + frame on a
    // window's content node hides every View it draws (westlake 6b80c26: a SurfaceView container's 0x0 size, sent
    // with setPosition, left only the SurfaceView on screen; WESTLAKE-DAILY-20261121 card B3).  The caller-side twin
    // is SC_nativeSetWindowCrop's empty-crop check (surfacecontrol_bridge.cpp, device 2026-11-11 session=31 0x0);
    // this and setLayerState are the last line, the writers every transaction's bounds go through.  Nothing recorded,
    // nothing sent, -2; said once per window (per layer / task window, or the record's own content node -- reset
    // when createChildNode makes a new one).  A window without a node answers -1 first (PR #195 review N3), so it
    // never spends that line.
    uint64_t nodeId = 0;
    bool refused = false;
    bool say = false;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        nodeId = (child != nullptr) ? child->nodeId : rec->childNodeId;
        if (nodeId != 0) {
            refused = RefuseEmptyRectLocked(w, h, (child != nullptr) ? child->emptyRectNoted : rec->emptyRectNoted, say);
        }
        if (child != nullptr && child->layerOwner != 0 && !refused && !RectEmpty(w, h)) {
            child->hasRect = true;
            child->rectX = x;
            child->rectY = y;
            child->rectW = w;
            child->rectH = h;
        }
    }
    if (nodeId == 0) {
        LOGE("setWindowBounds: window=%{public}d has no child node", windowId);
        return -1;
    }
    if (refused) {
        if (say) {
            LOGW("setWindowBounds: window=%{public}d empty rect [%{public}.1f,%{public}.1f,%{public}.1f,%{public}.1f] "
                 "not written (invariant: an empty rectangle never overwrites a window / content node or a layer node; "
                 "Android hides by visibility, not by a 0x0 rect; westlake 6b80c26)", windowId, x, y, w, h);
        }
        return -2;
    }
    // Bounds and frame as a pair (RSObjGeometry defaults to -INFINITY).
    oh_shim::OhRsSetBounds(nodeId, x, y, w, h);
    oh_shim::OhRsSetFrame(nodeId, x, y, w, h);
    return 0;
}

int32_t OhSceneSessionClient::setWindowAlpha(int32_t windowId, float alpha)
{
    RecordPtr rec;
    ChildPtr child;
    std::unique_lock<std::mutex> order;
    if (!resolveWindowOrdered(windowId, rec, child, order)) {
        LOGE("setWindowAlpha: unknown window=%{public}d", windowId);
        return -1;
    }
    uint64_t nodeId = 0;
    float nodeAlpha = alpha;
    std::vector<std::pair<uint64_t, float>> layerNodes;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        nodeId = (child != nullptr) ? child->nodeId : rec->childNodeId;
        if (nodeId != 0 && child != nullptr && child->layerOwner != 0) {
            // One layer surface: its own alpha times its owner window's (B-4 Part 4; AOSP composes a
            // SurfaceView's layer with its window's alpha).
            child->alpha = alpha;
            nodeAlpha = alpha * child->containerAlpha * windowAlphaLocked(rec, child->layerOwner);
        } else if (nodeId != 0) {
            if (child != nullptr) {
                child->alpha = alpha;
            } else {
                rec->rootChildAlpha = alpha;
            }
            for (const ChildPtr& l : rec->layerSurfaces) {
                if (l->layerOwner == windowId) {
                    layerNodes.emplace_back(l->nodeId, l->alpha * l->containerAlpha * alpha);
                }
            }
        }
    }
    if (nodeId == 0) {
        LOGE("setWindowAlpha: window=%{public}d has no child node", windowId);
        return -1;
    }
    oh_shim::OhRsSetAlpha(nodeId, nodeAlpha);
    for (const auto& ln : layerNodes) {
        oh_shim::OhRsSetAlpha(ln.first, ln.second);
    }
    return 0;
}

int32_t OhSceneSessionClient::moveTaskWindowToTop(int32_t windowId)
{
    RecordPtr rec;
    ChildPtr child;
    std::unique_lock<std::mutex> order;
    if (!resolveWindowOrdered(windowId, rec, child, order)) {
        LOGE("moveTaskWindowToTop: unknown window=%{public}d", windowId);
        return -1;
    }
    if (child != nullptr && child->layerOwner != 0) {
        LOGE("moveTaskWindowToTop: window=%{public}d is a layer surface, not a window", windowId);
        return -1;
    }
    uint64_t nodeId = 0;
    uint64_t rootId = 0;
    std::vector<RootOrderStep> steps;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        nodeId = (child != nullptr) ? child->nodeId : rec->childNodeId;
        rootId = rec->rootNodeId;
        if (nodeId != 0 && rootId != 0) {
            // Keep the window order (extraWindows bottom->top, rootWindowPos) in
            // step with the node order.
            if (child != nullptr) {
                for (size_t i = 0; i < rec->extraWindows.size(); ++i) {
                    if (rec->extraWindows[i] == child) {
                        rec->extraWindows.erase(rec->extraWindows.begin() + static_cast<std::ptrdiff_t>(i));
                        if (i < rec->rootWindowPos) {
                            --rec->rootWindowPos;
                        }
                        break;
                    }
                }
                rec->extraWindows.push_back(child);
            } else {
                rec->rootWindowPos = rec->extraWindows.size();
            }
            // The window's group (its layer surfaces and node) goes on top; a
            // ROOT dim layer follows its window (P2.2) and keeps its place otherwise.
            std::vector<uint64_t> group{nodeId};
            for (const ChildPtr& l : rec->layerSurfaces) {
                if (l->layerOwner == windowId) {
                    group.push_back(l->nodeId);
                }
            }
            if (rec->dimPlace == SessionRecord::DimPlace::ROOT && rec->dimBlurNodeId != 0) {
                group.push_back(rec->dimBlurNodeId);
            }
            steps = PlaceInRootOrder(rootOrderLocked(rec), group, true);
        }
    }
    if (nodeId == 0 || rootId == 0) {
        LOGE("moveTaskWindowToTop: window=%{public}d has no child/root node", windowId);
        return -1;
    }
    applyRootSteps(rootId, steps);
    oh_shim::OhRsFlush();
    LOGI("moveTaskWindowToTop: window=%{public}d session=%{public}d node=%{public}llu now on top",
         windowId, rec->persistentId, (unsigned long long)nodeId);
    return 0;
}

// ============================================================================
// Lifecycle (design 5.3)
// ============================================================================

int32_t OhSceneSessionClient::show(int32_t persistentId)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.show", "persistentId=%{public}d", persistentId);
    if (isAlias(persistentId)) {
        LOGE("show: id=%{public}d is a task-window alias, not a session - showing its child node "
             "instead (no Foreground)", persistentId);
        return setTaskWindowVisible(persistentId, true);
    }
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("show: unknown persistentId=%{public}d", persistentId);
        return static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
    }
    {
        std::lock_guard<std::mutex> lk(rec->m);
        if (rec->visible) {
            return 0;
        }
        rec->foregroundAcked = false;
    }
    // OH WindowSceneSessionImpl::Show: a sub window uses ISession::Show(property),
    // a main window Foreground.
    const bool isSub = rec->isSub;
    WSError ret = isSub ? rec->session->Show(rec->property)
                        : rec->session->Foreground(rec->property, true, rec->identityToken);
    if (ret != WSError::WS_OK) {
        LOGE("show: %{public}s failed ret=%{public}d persistentId=%{public}d", isSub ? "Show" : "Foreground",
             static_cast<int32_t>(ret), persistentId);
        return static_cast<int32_t>(ret);
    }
    // OH WindowSceneSessionImpl::Show: WS_OK from ISession::Foreground is the
    // answer -- the window is SHOWN right away.  NotifySessionForeground is
    // not a reply to Foreground; SceneBoard sends it only when it brings a
    // session up on its own (SceneSessionManager paths), so it may never come.
    // Waiting for it blocked the app main thread 1000 ms on every show.
#ifdef OH_SCB_SHOW_WAIT_FG_DIAG
    // Diagnostic (off by default): measure whether NotifySessionForeground
    // follows this Foreground, without changing the outcome.
    {
        std::unique_lock<std::mutex> lk(rec->m);
        if (!rec->cv.wait_for(lk, kConnectTimeout, [&rec] { return rec->foregroundAcked; })) {
            LOGW("show diag: no NotifySessionForeground within %{public}lld ms "
                 "(persistentId=%{public}d)", static_cast<long long>(kConnectTimeout.count()),
                 persistentId);
        }
    }
#endif
    {
        std::lock_guard<std::mutex> lk(rec->m);
        rec->visible = true;
    }
    LOGI("show: %{public}s accepted, persistentId=%{public}d shown", isSub ? "Show" : "Foreground",
         persistentId);
    return 0;
}

int32_t OhSceneSessionClient::hide(int32_t persistentId)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.hide", "persistentId=%{public}d", persistentId);
    if (isAlias(persistentId)) {
        LOGE("hide: id=%{public}d is a task-window alias, not a session - hiding its child node "
             "instead (no Background)", persistentId);
        return setTaskWindowVisible(persistentId, false);
    }
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("hide: unknown persistentId=%{public}d", persistentId);
        return static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
    }
    {
        std::lock_guard<std::mutex> lk(rec->m);
        if (!rec->visible) {
            return 0;
        }
    }
    // OH WindowSceneSessionImpl::Hide: a sub window uses ISession::Hide().
    WSError ret = rec->isSub ? rec->session->Hide() : rec->session->Background(true, rec->identityToken);
    if (ret != WSError::WS_OK) {
        LOGE("hide: %{public}s failed ret=%{public}d persistentId=%{public}d", rec->isSub ? "Hide" : "Background",
             static_cast<int32_t>(ret), persistentId);
        return static_cast<int32_t>(ret);
    }
    std::lock_guard<std::mutex> lk(rec->m);
    rec->visible = false;
    return 0;
}

void OhSceneSessionClient::disconnect(int32_t persistentId)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.disconnect", "persistentId=%{public}d", persistentId);
    if (isAlias(persistentId)) {
        LOGE("disconnect: id=%{public}d is a task-window alias, not a session - detaching the task "
             "window instead (no Disconnect)", persistentId);
        detachTaskWindow(persistentId);
        return;
    }
    RecordPtr rec = take(persistentId);
    if (rec == nullptr) {
        LOGW("disconnect: unknown persistentId=%{public}d", persistentId);
        return;
    }
    disconnectTaken(persistentId, rec);
}

void OhSceneSessionClient::disconnectTaken(int32_t persistentId, const RecordPtr& rec)
{
    if (!rec->isSub) {
        removeDim(rec);   // P2.2: the task's dim layer goes with its main session
    }
    bool visible = false;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        visible = rec->visible;
    }
    if (rec->isSub) {
        // OH WindowSceneSessionImpl::DestroyInner for a sub window: Hide, then
        // DestroyAndDisconnectSpecificSession (SceneBoard only checks that the
        // caller pid created it).  The WithDetachCallback variant adds a wait
        // that OH's own client skips for sub windows.
        if (visible) {
            WSError h = rec->session->Hide();
            if (h != WSError::WS_OK) {
                LOGW("disconnect: Hide ret=%{public}d sub %{public}d", static_cast<int32_t>(h), persistentId);
            }
        }
        destroyChildNode(rec);
        OHOS::sptr<OHOS::Rosen::ISceneSessionManager> ssm = sceneSessionManager();
        OHOS::Rosen::WSErrorResult dr;
        dr.errCode = WSError::WS_ERROR_NULLPTR;
        if (ssm != nullptr) {
            dr = ssm->DestroyAndDisconnectSpecificSession(persistentId);
        }
        LOGI("disconnect: sub %{public}d (parent %{public}d) DestroyAndDisconnectSpecificSession ret=%{public}d",
             persistentId, rec->parentPersistentId, static_cast<int32_t>(dr.errCode));
        int32_t expectedSub = persistentId;
        g_lastAttachedSession.compare_exchange_strong(expectedSub, 0, std::memory_order_acq_rel);
        return;
    }
    if (visible) {
        WSError bg = rec->session->Background(true, rec->identityToken);
        if (bg != WSError::WS_OK) {
            LOGW("disconnect: Background ret=%{public}d persistentId=%{public}d",
                 static_cast<int32_t>(bg), persistentId);
        }
    }
    destroyChildNode(rec);
    WSError ret = rec->session->Disconnect(true, rec->identityToken);
    LOGI("disconnect: persistentId=%{public}d Disconnect ret=%{public}d", persistentId,
         static_cast<int32_t>(ret));
    int32_t expected = persistentId;
    g_lastAttachedSession.compare_exchange_strong(expected, 0, std::memory_order_acq_rel);
}

int32_t OhSceneSessionClient::notifyFirstFrame(int32_t persistentId)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("notifyFirstFrame: unknown persistentId=%{public}d", persistentId);
        return static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
    }
    int32_t w = 0, h = 0;
    uint64_t rootId = 0;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        if (rec->firstFrameSent) {
            return 0;
        }
        rec->firstFrameSent = true;
        w = rec->width;
        h = rec->height;
        rootId = rec->rootNodeId;
        if (rootId != 0 && w > 0 && h > 0) {
            rec->rootFrameSet = true;
        }
    }
    // Root frame first: from the next RS frame on, IsFirstFrameReadyToDraw holds
    // for the window node, RS sends it NotifyUIBufferAvailable, and SceneBoard's
    // BufferAvailableCallback can pass its surfaceNode->IsBufferAvailable() check.
    if (rootId != 0 && w > 0 && h > 0) {
        oh_shim::OhRsSetFrame(rootId, 0.0f, 0.0f, static_cast<float>(w), static_cast<float>(h));
        oh_shim::OhRsFlush();
    }
    // OH order (WindowSessionImpl): the first layout is flushed (FlushLayoutSize ->
    // NotifyFrameLayoutFinishFromApp) before the app asks for its starting window
    // to go.  ArkUI WindowScene's removal task returns early unless the session's
    // layoutRect_ equals the window frame (isWindowSizeEqual), and only this call
    // sets layoutRect_ after Connect (device 2026-11-11: "isWindowSizeEqual: 0").
    reportLayoutSize(rec, w, h);
    // DrawingCompleted is NOT sent: OH Session::DrawingCompleted is system-app
    // only (IsSystemAppCall, WS_ERROR_INVALID_PERMISSION=7 for any other caller)
    // and OH's own client uses it on the system-app path alone.
    if (rec->isSub) {
        // SceneBoard keeps a starting window for main sessions only.
        LOGI("notifyFirstFrame: sub %{public}d layout=%{public}dx%{public}d", persistentId, w, h);
        return 0;
    }
    WSError rs = rec->session->RemoveStartingWindow();
    LOGI("notifyFirstFrame: persistentId=%{public}d layout=%{public}dx%{public}d RemoveStartingWindow=%{public}d",
         persistentId, w, h, static_cast<int32_t>(rs));
    return static_cast<int32_t>(rs);
}

void OhSceneSessionClient::reportLayoutSize(const RecordPtr& rec, int32_t width, int32_t height)
{
    if (rec == nullptr || rec->session == nullptr || width <= 0 || height <= 0) {
        return;
    }
    bool notifyListener = false;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        if (rec->layoutReported && rec->reportedLayoutW == width && rec->reportedLayoutH == height) {
            return;
        }
        // FlushLayoutSize: notifyListener (enableFrameLayoutFinishCb_) is true on
        // the first report only.
        notifyListener = !rec->layoutReported;
        rec->layoutReported = true;
        rec->reportedLayoutW = width;
        rec->reportedLayoutH = height;
    }
    OHOS::Rosen::WSRect rect = { 0, 0, width, height };
    WSError ret = rec->session->NotifyFrameLayoutFinishFromApp(notifyListener, rect);
    LOGI("reportLayoutSize: persistentId=%{public}d NotifyFrameLayoutFinishFromApp(%{public}d, "
         "[0,0 %{public}dx%{public}d]) = %{public}d", rec->persistentId, notifyListener ? 1 : 0,
         width, height, static_cast<int32_t>(ret));
}

int32_t OhSceneSessionClient::requestFocus(int32_t persistentId)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("requestFocus: unknown persistentId=%{public}d", persistentId);
        return static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
    }
    WSError ret = rec->session->RequestFocus(true);
    LOGI("requestFocus: persistentId=%{public}d ret=%{public}d", persistentId, static_cast<int32_t>(ret));
    return static_cast<int32_t>(ret);
}

int32_t OhSceneSessionClient::requestSessionBack(int32_t persistentId, bool moveToBackground)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr || rec->session == nullptr) {
        LOGE("requestSessionBack: unknown persistentId=%{public}d", persistentId);
        return static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
    }
    WSError ret = rec->session->RequestSessionBack(moveToBackground);
    LOGI("requestSessionBack: persistentId=%{public}d (session %{public}d) moveToBackground=%{public}d "
         "ret=%{public}d", persistentId, rec->persistentId, moveToBackground ? 1 : 0,
         static_cast<int32_t>(ret));
    return static_cast<int32_t>(ret);
}

int32_t OhSceneSessionClient::terminateSession(int32_t persistentId, int32_t resultCode)
{
    return terminateSessionWithResult(persistentId, resultCode, "", "", "", "", false);
}

int32_t OhSceneSessionClient::terminateSessionWithResult(
        int32_t persistentId, int32_t resultCode,
        const std::string& action, const std::string& uri, const std::string& type,
        const std::string& extrasJson, bool hasData)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr || rec->session == nullptr) {
        LOGE("terminateSession: unknown persistentId=%{public}d", persistentId);
        return static_cast<int32_t>(WSError::WS_ERROR_INVALID_SESSION);
    }
    // Same shape as AbilityContextImpl::TerminateSelfWithResult: result code
    // and Android result Intent payload travel in SessionInfo::{resultCode,want}
    // so OH AMS delivers them via AbilitySchedulerAdapter::SendResult (RC-52).
    OHOS::sptr<OHOS::AAFwk::SessionInfo> info = OHOS::sptr<OHOS::AAFwk::SessionInfo>::MakeSptr();
    OHOS::AAFwk::Want resultWant;
    resultWant.SetParam("__android_adapter_app", true);
    resultWant.SetParam("__android_result_code", resultCode);
    resultWant.SetParam("__android_result_has_data", hasData);
    if (!action.empty()) {
        resultWant.SetAction(action);
        resultWant.SetParam("__android_action", action);
    }
    if (!uri.empty()) {
        resultWant.SetUri(uri);
    }
    if (!type.empty()) {
        resultWant.SetType(type);
    }
    if (!extrasJson.empty()) {
        resultWant.SetParam("android_extras_json", extrasJson);
    }
    info->want = resultWant;
    // OpenHarmony SceneBoard treats resultCode == -1 as "no result" and wipes
    // SessionInfo::want (scene_session_manager.cpp), which collides with
    // Android Activity.RESULT_OK (-1). Send wire code 0 when Android resultCode
    // is -1; the exact Android resultCode is preserved in __android_result_code.
    info->resultCode = (resultCode == -1) ? 0 : resultCode;
    WSError ret = rec->session->TerminateSession(info);
    LOGI("terminateSession: persistentId=%{public}d (session %{public}d) resultCode=%{public}d "
         "hasData=%{public}d ret=%{public}d", persistentId, rec->persistentId, resultCode,
         hasData ? 1 : 0, static_cast<int32_t>(ret));
    return static_cast<int32_t>(ret);
}

int32_t OhSceneSessionClient::requestFocusByOhToken(uint64_t ohTokenAddr)
{
    int32_t persistentId = 0;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        for (const auto& kv : sessions_) {
            if (kv.second->ohTokenAddr == ohTokenAddr) {
                persistentId = kv.first;
                break;
            }
        }
    }
    if (persistentId == 0) {
        LOGW("requestFocusByOhToken: no main session for ohToken=0x%{public}llx",
             (unsigned long long)ohTokenAddr);
        return -1;
    }
    return requestFocus(persistentId);
}

// ============================================================================
// Properties (ch.7 UpdateSessionPropertyByAction)
// ============================================================================

int32_t OhSceneSessionClient::updateInputTruth(int32_t persistentId, bool touchable,
                                               const int32_t* hotRects, int32_t rectCount)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("updateInputTruth: unknown persistentId=%{public}d", persistentId);
        return -1;
    }
    std::vector<OHOS::Rosen::Rect> rects;
    if (hotRects != nullptr) {
        for (int32_t i = 0; i + 3 < rectCount; i += 4) {
            if (hotRects[i + 2] <= 0 || hotRects[i + 3] <= 0) {
                continue;
            }
            rects.push_back(OHOS::Rosen::Rect { hotRects[i], hotRects[i + 1],
                static_cast<uint32_t>(hotRects[i + 2]), static_cast<uint32_t>(hotRects[i + 3]) });
        }
    }
    rec->property->SetTouchable(touchable);
    rec->property->SetTouchHotAreas(rects);
    WMError r1 = rec->session->UpdateSessionPropertyByAction(rec->property,
        WSPropertyChangeAction::ACTION_UPDATE_TOUCHABLE);
    WMError r2 = rec->session->UpdateSessionPropertyByAction(rec->property,
        WSPropertyChangeAction::ACTION_UPDATE_TOUCH_HOT_AREA);
    LOGI("updateInputTruth: persistentId=%{public}d touchable=%{public}d hotAreas=%{public}zu "
         "rc=%{public}d/%{public}d", persistentId, touchable ? 1 : 0, rects.size(),
         static_cast<int32_t>(r1), static_cast<int32_t>(r2));
    return static_cast<int32_t>(r1 != WMError::WM_OK ? r1 : r2);
}

int32_t OhSceneSessionClient::updateOrientation(int32_t persistentId, int32_t androidOrientation)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("updateOrientation: unknown persistentId=%{public}d", persistentId);
        return -1;
    }
    const OHOS::Rosen::Orientation ohOrientation = mapAndroidToOh(androidOrientation);
    rec->property->SetRequestedOrientation(ohOrientation);
    WMError rc = rec->session->UpdateSessionPropertyByAction(rec->property,
        WSPropertyChangeAction::ACTION_UPDATE_ORIENTATION);
    LOGI("updateOrientation: persistentId=%{public}d android=%{public}d -> oh=%{public}u rc=%{public}d",
         persistentId, androidOrientation, static_cast<uint32_t>(ohOrientation), static_cast<int32_t>(rc));
    return static_cast<int32_t>(rc);
}

int32_t OhSceneSessionClient::setSystemBarEnable(int32_t persistentId, bool statusEnable, bool navEnable)
{
    using OHOS::Rosen::WindowType;
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGE("setSystemBarEnable: unknown persistentId=%{public}d", persistentId);
        return -1;
    }
    auto bars = rec->property->GetSystemBarProperty();
    int32_t rc = 0;
    struct Bar { WindowType type; bool enable; WSPropertyChangeAction action; };
    const Bar wanted[] = {
        { WindowType::WINDOW_TYPE_STATUS_BAR, statusEnable, WSPropertyChangeAction::ACTION_UPDATE_STATUS_PROPS },
        { WindowType::WINDOW_TYPE_NAVIGATION_BAR, navEnable, WSPropertyChangeAction::ACTION_UPDATE_NAVIGATION_PROPS },
    };
    for (const Bar& b : wanted) {
        OHOS::Rosen::SystemBarProperty prop;
        auto it = bars.find(b.type);
        if (it != bars.end()) {
            prop = it->second;
        }
        if (it != bars.end() && prop.enable_ == b.enable) {
            continue;   // only enable_ changes; colors keep the OH defaults
        }
        prop.enable_ = b.enable;
        rec->property->SetSystemBarProperty(b.type, prop);
        WMError r = rec->session->UpdateSessionPropertyByAction(rec->property, b.action);
        LOGI("setSystemBarEnable: persistentId=%{public}d type=%{public}u enable=%{public}d rc=%{public}d",
             persistentId, static_cast<uint32_t>(b.type), b.enable ? 1 : 0, static_cast<int32_t>(r));
        if (r != WMError::WM_OK && rc == 0) {
            rc = static_cast<int32_t>(r);
        }
    }
    return rc;
}

bool OhSceneSessionClient::getSystemBarInsets(int32_t persistentId, int32_t out[8])
{
    for (int i = 0; i < 8; ++i) {
        out[i] = 0;
    }
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGW("getSystemBarInsets: unknown persistentId=%{public}d", persistentId);
        return false;
    }
    // TYPE_SYSTEM = the SystemUI area: status bar = topRect_, 3-button nav bar = bottomRect_.
    // On OHOS 7.0 SceneBoard with gesture navigation, TYPE_SYSTEM.bottomRect_ is empty while
    // SCBGestureNavBar (e.g. 78px, Z=2200) is reported in TYPE_NAVIGATION_INDICATOR.bottomRect_.
    // Falling back to TYPE_NAVIGATION_INDICATOR gives Android 15+ edge-to-edge apps truthful
    // navigationBars().bottom insets so bottom actions stay above the gesture bar and clickable.
    OHOS::Rosen::AvoidArea area = rec->session->GetAvoidAreaByType(OHOS::Rosen::AvoidAreaType::TYPE_SYSTEM);
    bool any = false;
    const OHOS::Rosen::Rect& s = area.topRect_;
    if (s.width_ > 0 && s.height_ > 0) {
        out[0] = s.posX_;
        out[1] = s.posY_;
        out[2] = s.posX_ + static_cast<int32_t>(s.width_);
        out[3] = s.posY_ + static_cast<int32_t>(s.height_);
        any = true;
    }
    OHOS::Rosen::Rect n = area.bottomRect_;
    if (n.width_ == 0 || n.height_ == 0) {
        OHOS::Rosen::AvoidArea navInd = rec->session->GetAvoidAreaByType(
            OHOS::Rosen::AvoidAreaType::TYPE_NAVIGATION_INDICATOR);
        if (navInd.bottomRect_.width_ > 0 && navInd.bottomRect_.height_ > 0) {
            n = navInd.bottomRect_;
            // TYPE_NAVIGATION_INDICATOR returns only the centered gesture pill (e.g. [351,2262,378x78])
            // while SCBGestureNavBar spans the full display width. AOSP InsetsSource.calculateInsets()
            // only produces a non-zero bottom inset when the bar covers the window's horizontal span
            // (left <= frame.left && right >= frame.right); a centered pill yields navigationBars().bottom == 0.
            // Expand horizontally to the session/status-bar span while preserving OHOS's exact top Y & height.
            int32_t spanX = 0;
            int32_t spanW = 0;
            {
                std::lock_guard<std::mutex> lock(rec->m);
                if (rec->width > 0) {
                    spanX = rec->x;
                    spanW = rec->width;
                }
            }
            if (spanW <= 0 && s.width_ > 0) {
                spanX = s.posX_;
                spanW = static_cast<int32_t>(s.width_);
            }
            if (spanW > static_cast<int32_t>(n.width_)) {
                n.posX_ = spanX;
                n.width_ = static_cast<uint32_t>(spanW);
            }
        }
    }
    navBarPresent_.store(n.width_ > 0 && n.height_ > 0);
    navBarKnown_.store(true);
    if (n.width_ > 0 && n.height_ > 0) {
        out[4] = n.posX_;
        out[5] = n.posY_;
        out[6] = n.posX_ + static_cast<int32_t>(n.width_);
        out[7] = n.posY_ + static_cast<int32_t>(n.height_);
        any = true;
    }
    LOGI("getSystemBarInsets: persistentId=%{public}d status=[%{public}d,%{public}d,%{public}d,%{public}d] "
         "nav=[%{public}d,%{public}d,%{public}d,%{public}d]", persistentId,
         out[0], out[1], out[2], out[3], out[4], out[5], out[6], out[7]);
    return any;
}

bool OhSceneSessionClient::hasNavigationBar(int32_t displayId)
{
    if (navBarKnown_.load()) {
        return navBarPresent_.load();
    }
    int32_t anyId = 0;
    {
        std::lock_guard<std::mutex> lock(tableMutex_);
        if (!sessions_.empty()) {
            anyId = sessions_.begin()->first;
        }
    }
    if (anyId == 0) {
        // No connected session yet: SceneBoard exposes no display-scoped
        // nav-bar query to an app (the legacy IWindowManager path does not
        // exist here).  Honest "cannot tell"; AOSP reads false as "no nav bar",
        // which only costs layout insets.
        LOGI("hasNavigationBar: display=%{public}d -> false (no connected session yet, cannot tell)",
             displayId);
        return false;
    }
    int32_t out[8];
    getSystemBarInsets(anyId, out);
    return navBarPresent_.load();
}

// ============================================================================
// Surface face (per window: root persistentId or task-window alias)
// ============================================================================

OHOS::sptr<OHOS::Surface> OhSceneSessionClient::getProducerSurface(int32_t persistentId)
{
    RecordPtr rec;
    ChildPtr child;
    if (!resolveWindow(persistentId, rec, child)) {
        LOGE("getProducerSurface: unknown persistentId=%{public}d", persistentId);
        return nullptr;
    }
    std::lock_guard<std::mutex> lk(rec->m);
    return child != nullptr ? child->producer : rec->producer;
}

uint64_t OhSceneSessionClient::getChildNodeId(int32_t persistentId)
{
    RecordPtr rec;
    ChildPtr child;
    if (!resolveWindow(persistentId, rec, child)) {
        return 0;
    }
    std::lock_guard<std::mutex> lk(rec->m);
    return child != nullptr ? child->nodeId : rec->childNodeId;
}

uint64_t OhSceneSessionClient::getWindowNodeId(int32_t persistentId)
{
    RecordPtr rec = find(persistentId);
    return rec == nullptr ? 0 : rec->windowNodeId;
}

void* OhSceneSessionClient::getOhNativeWindow(int32_t persistentId)
{
    OH_BR_IPC_SCOPE("SceneSessionClient.getOhNativeWindow", "persistentId=%{public}d", persistentId);
    RecordPtr rec;
    ChildPtr child;
    if (!resolveWindow(persistentId, rec, child)) {
        LOGE("getOhNativeWindow: unknown persistentId=%{public}d", persistentId);
        return nullptr;
    }
    std::lock_guard<std::mutex> lk(rec->m);
    if (child != nullptr && !childListedLocked(rec, child)) {
        // Detached between the resolve and this lock: a window made now would
        // never be abandoned or released (PR #142 review).
        LOGW("getOhNativeWindow: persistentId=%{public}d was detached - no window", persistentId);
        return nullptr;
    }
    // The window's own slots: the root child's live in the record, a task
    // window's in its ChildWindow (both guarded by rec->m).
    OHOS::sptr<OHOS::Surface>& producer = (child != nullptr) ? child->producer : rec->producer;
    void*& nativeWindow = (child != nullptr) ? child->ohNativeWindow : rec->ohNativeWindow;
    bool& hasPendingGeometry = (child != nullptr) ? child->hasPendingGeometry : rec->hasPendingGeometry;
    int32_t& pendingWidth = (child != nullptr) ? child->pendingWidth : rec->pendingWidth;
    int32_t& pendingHeight = (child != nullptr) ? child->pendingHeight : rec->pendingHeight;
    const uint64_t nodeId = (child != nullptr) ? child->nodeId : rec->childNodeId;
    if (nativeWindow != nullptr) {
        oh_anw_ref_counted(nativeWindow);   // the caller's reference, under rec->m (see below)
        return nativeWindow;
    }
    if (producer == nullptr) {
        LOGE("getOhNativeWindow: persistentId=%{public}d has no child-node producer", persistentId);
        return nullptr;
    }
    // Pass the address of the record-held sptr: the native window keeps a
    // reference, and hwui increments it asynchronously.
    OHNativeWindow* nw = ::CreateNativeWindowFromSurface(&producer);
    if (nw == nullptr) {
        LOGE("getOhNativeWindow: CreateNativeWindowFromSurface failed persistentId=%{public}d", persistentId);
        return nullptr;
    }
    // hwui needs the AOSP ANativeWindow POD layout, not OH's RefBase class.
    struct ANativeWindow* anw = ::oh_anw_wrap(nw);
    if (anw == nullptr) {
        LOGE("getOhNativeWindow: oh_anw_wrap failed persistentId=%{public}d", persistentId);
        OH_NativeWindow_NativeObjectUnreference(nw);   // CreateNativeWindowFromSurface's reference
        return nullptr;
    }
    nativeWindow = anw;
    if (child != nullptr && child->layerOwner != 0) {
        // B-4 Part 5: a layer surface's window is counted; this slot holds the
        // session's reference, given back after the producer disconnect
        // (disconnectLayerWindows).  Only a ChildWindow attachLayerSurface made has
        // a layerOwner: a task window's or the root's window is never counted.
        oh_anw_mark_layer(anw);
    }
    if (hasPendingGeometry) {
        hasPendingGeometry = false;
        int rc = oh_anw_set_buffers_dimensions(anw, pendingWidth, pendingHeight);
        LOGI("getOhNativeWindow: persistentId=%{public}d SET_BUFFERS_DIMENSIONS %{public}dx%{public}d "
             "(first size) rc=%{public}d", persistentId, pendingWidth, pendingHeight, rc);
    }
    LOGI("getOhNativeWindow: persistentId=%{public}d -> ANativeWindow=%{public}p (oh=%{public}p child=%{public}llu)",
         persistentId, (void*)anw, (void*)nw, (unsigned long long)nodeId);
    // B-4 Part 5 (PR-B review B1): a counted layer window is handed out with the
    // caller's reference, taken here under rec->m -- a detach takes the slot under
    // the same lock, so the window cannot be freed between this hand-off and the
    // caller's use (in AOSP, SurfaceControl::getSurface takes the incStrong inside
    // the getter too).  The caller gives it back (oh_anw_unref_counted, or a Java
    // Surface's release).  No reference for a session window.
    oh_anw_ref_counted(anw);
    return anw;
}

int OhSceneSessionClient::setProducerBufferGeometry(int32_t persistentId, int32_t width, int32_t height)
{
    if (width <= 0 || height <= 0) {
        return -1;
    }
    RecordPtr rec;
    ChildPtr child;
    if (!resolveWindow(persistentId, rec, child)) {
        LOGE("setProducerBufferGeometry: unknown persistentId=%{public}d", persistentId);
        return -1;
    }
    void* anw = nullptr;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        anw = (child != nullptr) ? child->ohNativeWindow : rec->ohNativeWindow;
        if (anw == nullptr) {
            // Surface::SetDefaultWidthAndHeight is consumer-only
            // (GSERROR_NOT_SUPPORT from a producer): hold the size until
            // getOhNativeWindow creates the window.
            if (child != nullptr) {
                child->hasPendingGeometry = true;
                child->pendingWidth = width;
                child->pendingHeight = height;
            } else {
                rec->hasPendingGeometry = true;
                rec->pendingWidth = width;
                rec->pendingHeight = height;
            }
            return 0;
        }
        // A scoped reference (B-4 Part 5, PR-B review B1): a concurrent detach must
        // not free a layer window while it is resized below, outside rec->m.
        oh_anw_ref_counted(anw);
    }
    int rc = oh_anw_set_buffers_dimensions(reinterpret_cast<struct ANativeWindow*>(anw), width, height);
    oh_anw_unref_counted(anw);
    LOGI("setProducerBufferGeometry: persistentId=%{public}d SET_BUFFERS_DIMENSIONS %{public}dx%{public}d rc=%{public}d",
         persistentId, width, height, rc);
    if (child != nullptr) {
        // Layout reporting (NotifyFrameLayoutFinishFromApp) is a session-level
        // concern carried by the root window only.
        return rc;
    }
    // A later resize is a new layout: report it like OH's FlushLayoutSize does
    // (before the first frame the first report is made by notifyFirstFrame).
    bool firstReported = false;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        firstReported = rec->layoutReported;
    }
    if (firstReported) {
        reportLayoutSize(rec, width, height);
    }
    return rc;
}

// ============================================================================
// Dim / blur-behind layer (P2.2, AOSP Dimmer)
// ============================================================================

void OhSceneSessionClient::disconnectDimSub(int32_t persistentId, const RecordPtr& expected)
{
    // The id may map to another record by now: take only the one bound to the dim,
    // in one table lock (PR #157 review B2 follow-up).
    RecordPtr rec = takeIf(persistentId, expected);
    if (rec == nullptr) {
        LOGW("setDim: dim sub session %{public}d is no longer the record placed - not disconnected", persistentId);
        return;
    }
    disconnectTaken(persistentId, rec);
}

void OhSceneSessionClient::removeDim(const RecordPtr& main)
{
    std::unique_lock<std::mutex> order(main->rsOrder);
    SessionRecord::DimPlace place;
    uint64_t blurId = 0;
    uint64_t colorId = 0;
    uint64_t rootId = 0;
    int32_t dimSub = 0;
    RecordPtr bound;   // SUB: the dim sub session's record as placed (its id may map to another one now)
    {
        std::lock_guard<std::mutex> lk(main->m);
        place = main->dimPlace;
        bound = main->dimSubRecord.lock();
        blurId = main->dimBlurNodeId;
        colorId = main->dimColorNodeId;
        rootId = main->rootNodeId;
        dimSub = main->dimSubSession;
        main->dimPlace = SessionRecord::DimPlace::NONE;
        main->dimBlurNodeId = 0;
        main->dimColorNodeId = 0;
        main->dimBelowWindow = 0;
        main->dimSubSession = 0;
        main->dimSubRecord.reset();
        main->dimSubParent = 0;
        main->dimSubZLevel = 0;
    }
    if (place == SessionRecord::DimPlace::NONE) {
        return;
    }
    uint64_t holderRoot = rootId;
    std::unique_lock<std::mutex> subOrder;   // a main's rsOrder before its dim sub session's
    if (place == SessionRecord::DimPlace::SUB) {
        const RecordPtr& sub = bound;   // never find(dimSub): identity, not the id
        holderRoot = 0;
        if (sub != nullptr) {
            // the sub's teardown runs under its own rsOrder: hold it while the dim
            // leaves the sub's root, so the root read here is still live (PR #157 review B1)
            subOrder = std::unique_lock<std::mutex>(sub->rsOrder);
            std::lock_guard<std::mutex> lk(sub->m);
            holderRoot = sub->rootNodeId;
        }
    }
    if (blurId != 0) {
        if (colorId != 0) {
            oh_shim::OhRsRemoveChild(blurId, colorId);
            oh_shim::OhRsDestroyNode(colorId);
        }
        if (holderRoot != 0) {
            oh_shim::OhRsRemoveChild(holderRoot, blurId);
        }
        oh_shim::OhRsDestroyNode(blurId);
        oh_shim::OhRsFlush();
    }
    if (subOrder.owns_lock()) {
        subOrder.unlock();
    }
    order.unlock();   // the dim sub session goes through SceneBoard: not under rsOrder
    if (place == SessionRecord::DimPlace::SUB && dimSub != 0) {
        disconnectDimSub(dimSub, bound);   // Hide + DestroyAndDisconnectSpecificSession
    }
    LOGI("setDim: session %{public}d dim layer removed", main->persistentId);
}

void OhSceneSessionClient::reinsertRootDim(const RecordPtr& main)
{
    uint64_t rootId = 0;
    std::vector<RootOrderStep> steps;
    {
        std::lock_guard<std::mutex> lk(main->m);
        if (main->dimPlace != SessionRecord::DimPlace::ROOT || main->dimBlurNodeId == 0) {
            return;
        }
        rootId = main->rootNodeId;
        // Right below dimBelowWindow's group, its layer surfaces included (root_child_order.h).
        steps = PlaceInRootOrder(rootOrderLocked(main), {main->dimBlurNodeId}, true);
    }
    if (rootId == 0) {
        return;
    }
    applyRootSteps(rootId, steps);
}

int32_t OhSceneSessionClient::setDim(int32_t taskKey, int32_t windowId, uint32_t rgb, float alpha,
                                     float blurRadius)
{
    // The top dimming window W and the task's main session (AOSP: the Task's
    // Dimmer; a sub session walks up its parents).
    RecordPtr wRec;
    ChildPtr wChild;
    RecordPtr main;
    if (windowId < 0) {
        main = find(taskKey);
    } else {
        if (!resolveWindow(windowId, wRec, wChild)) {
            wRec = find(windowId);
            wChild = nullptr;
        }
        if (wChild != nullptr && wChild->layerOwner != 0) {
            LOGE("setDim: window %{public}d is a layer surface, not a dimming window", windowId);
            return -1;
        }
        main = wRec;
        for (int hops = 0; main != nullptr && main->isSub && hops < 16; ++hops) {
            main = find(main->parentPersistentId);
        }
    }
    if (main == nullptr || main->isSub) {
        LOGE("setDim: task %{public}d / window %{public}d has no main session", taskKey, windowId);
        return -1;
    }
    if (!(alpha > 0.0f) && !(blurRadius > 0.0f)) {
        removeDim(main);
        return 0;
    }

    // windowId < 0 (no dimming window left): the layer keeps its place.
    if (windowId >= 0) {
        // Where the layer must be: right below W (Dimmer.adjustPosition).
        SessionRecord::DimPlace want;
        int32_t wantBelow = 0;
        int32_t wantParent = 0;
        int32_t wantZ = 0;
        if (wRec != nullptr && wRec->isSub) {
            want = SessionRecord::DimPlace::SUB;
            wantParent = wRec->parentPersistentId;
            {
                std::lock_guard<std::mutex> lk(wRec->m);
                wantZ = wRec->subZLevel - 1;
            }
        } else {
            want = SessionRecord::DimPlace::ROOT;
            wantBelow = (wChild != nullptr) ? wChild->windowId : main->persistentId;
        }

        SessionRecord::DimPlace have;
        int32_t haveBelow = 0;
        int32_t haveParent = 0;
        int32_t haveZ = 0;
        int32_t haveSub = 0;
        {
            std::lock_guard<std::mutex> lk(main->m);
            have = main->dimPlace;
            haveBelow = main->dimBelowWindow;
            haveParent = main->dimSubParent;
            haveZ = main->dimSubZLevel;
            haveSub = main->dimSubSession;
        }
        if (have == SessionRecord::DimPlace::SUB) {
            // The dim sub session can go on its own (its teardown, SceneBoard) while
            // the main still records it.  Same holder must not mean "done" then:
            // clean the dead state and place a new layer (PR #157 review B2).  Live =
            // the id still maps to the record bound at placement, and it has a root.
            RecordPtr bound;
            {
                std::lock_guard<std::mutex> lk(main->m);
                bound = main->dimSubRecord.lock();
            }
            bool live = false;
            if (bound != nullptr && find(haveSub) == bound) {
                std::lock_guard<std::mutex> lk(bound->m);
                live = bound->rootNodeId != 0;
            }
            if (!live) {
                LOGW("setDim: session %{public}d dim sub session %{public}d is gone - its dim state is cleaned "
                     "and a new layer placed", main->persistentId, haveSub);
                removeDim(main);
                have = SessionRecord::DimPlace::NONE;
            }
        }
        const bool sameHolder = (have == want)
                && ((want == SessionRecord::DimPlace::ROOT) || (haveParent == wantParent));
        if (!sameHolder) {
            removeDim(main);
            have = SessionRecord::DimPlace::NONE;
        }

        int32_t mx = 0, my = 0, mw = 0, mh = 0;
        uint64_t mainRoot = 0;
        {
            std::lock_guard<std::mutex> lk(main->m);
            mx = main->x;
            my = main->y;
            mw = main->width;
            mh = main->height;
            mainRoot = main->rootNodeId;
        }

        if (have == SessionRecord::DimPlace::NONE) {
            // Create the layer at its place.
            uint64_t holderRoot = 0;
            int32_t dimSub = 0;
            RecordPtr subRec;
            if (want == SessionRecord::DimPlace::SUB) {
                OhMainSessionResult r = connectSubSession(wantParent, false /* focusable */, false /* touchable */,
                                                          "AdapterDim", mx, my, mw, mh, nullptr, nullptr,
                                                          true /* internalDim */, wantZ);
                if (!r.valid) {
                    LOGE("setDim: dim sub session under %{public}d failed wsErr=%{public}d", wantParent, r.wsErr);
                    return -1;
                }
                dimSub = r.persistentId;
                // No content of its own and no hit area: input goes through to the
                // windows below, as with AOSP's dim layer.
                updateInputTruth(dimSub, false, nullptr, 0);
                subRec = find(dimSub);
                if (subRec != nullptr) {
                    std::lock_guard<std::mutex> lk(subRec->m);
                    holderRoot = subRec->rootNodeId;
                }
            } else {
                holderRoot = mainRoot;
            }
            if (holderRoot == 0) {
                LOGE("setDim: no root node to hold the dim layer (window %{public}d)", windowId);
                if (dimSub != 0) {
                    disconnectDimSub(dimSub, subRec);
                }
                return -1;
            }
            // Decide again and re-validate under rsOrder (B-4 pre-caller gate): the
            // state read above may be stale -- another setDim may have placed a dim
            // layer, the session or (SUB) the dim sub session may be gone.  Lock order
            // rsOrder -> tableMutex_ -> m; for SUB the dim sub session's rsOrder is
            // taken right after the main's (a main's before its dim sub session's).
            std::unique_lock<std::mutex> order(main->rsOrder);
            // SUB: the dim sub session's own rsOrder too, from the validation through
            // the placement -- its teardown runs under it, and a teardown between the
            // two would leave the dim under a destroyed root (PR #157 review B1).
            // Lock order: a main's rsOrder before its dim sub session's.
            std::unique_lock<std::mutex> subOrder;
            if (want == SessionRecord::DimPlace::SUB && subRec != nullptr) {
                subOrder = std::unique_lock<std::mutex>(subRec->rsOrder);
            }
            const char* stale = nullptr;
            {
                std::lock_guard<std::mutex> lock(tableMutex_);
                auto it = sessions_.find(main->persistentId);
                if (it == sessions_.end() || it->second != main) {
                    stale = "session torn down";
                } else if (want == SessionRecord::DimPlace::SUB) {
                    auto st = sessions_.find(dimSub);
                    if (subRec == nullptr || st == sessions_.end() || st->second != subRec) {
                        stale = "dim sub session torn down";
                    }
                }
            }
            if (stale == nullptr) {
                std::lock_guard<std::mutex> lk(main->m);
                if (main->dimPlace != SessionRecord::DimPlace::NONE) {
                    stale = "another setDim placed a dim layer";
                } else if (want == SessionRecord::DimPlace::ROOT && main->rootNodeId != holderRoot) {
                    stale = "session root node replaced";
                }
            }
            if (stale == nullptr && want == SessionRecord::DimPlace::SUB) {
                std::lock_guard<std::mutex> lk(subRec->m);
                if (subRec->rootNodeId != holderRoot) {
                    stale = "dim sub session root node replaced";
                }
            }
            if (stale != nullptr) {
                if (subOrder.owns_lock()) {
                    subOrder.unlock();
                }
                order.unlock();
                LOGE("setDim: session %{public}d: %{public}s while this call waited - no dim layer placed",
                     main->persistentId, stale);
                if (dimSub != 0) {
                    disconnectDimSub(dimSub, subRec);   // through SceneBoard: not under rsOrder
                }
                return -1;
            }
            if (want == SessionRecord::DimPlace::SUB) {
                // No app frame will ever set the dim sub session's root frame: set it
                // now, so RS treats the window's first frame as ready (under the sub's
                // rsOrder, on the root just validated).
                {
                    std::lock_guard<std::mutex> lk(subRec->m);
                    subRec->rootFrameSet = true;
                }
                oh_shim::OhRsSetFrame(holderRoot, 0.0f, 0.0f, static_cast<float>(mw), static_cast<float>(mh));
            }
            const uint64_t blurId = oh_shim::GenerateNodeId();
            const uint64_t colorId = oh_shim::GenerateNodeId();
            oh_shim::OhRsCreateCanvasNode(blurId);
            oh_shim::OhRsCreateCanvasNode(colorId);
            for (uint64_t id : { blurId, colorId }) {
                oh_shim::OhRsSetBounds(id, 0.0f, 0.0f, static_cast<float>(mw), static_cast<float>(mh));
                oh_shim::OhRsSetFrame(id, 0.0f, 0.0f, static_cast<float>(mw), static_cast<float>(mh));
            }
            oh_shim::OhRsAddChild(blurId, colorId, -1);
            oh_shim::OhRsAddChild(holderRoot, blurId, -1);
            {
                std::lock_guard<std::mutex> lk(main->m);
                main->dimPlace = want;
                main->dimBlurNodeId = blurId;
                main->dimColorNodeId = colorId;
                main->dimBelowWindow = wantBelow;
                main->dimSubSession = dimSub;
                main->dimSubRecord = subRec;
                main->dimSubParent = wantParent;
                main->dimSubZLevel = wantZ;
            }
            if (want == SessionRecord::DimPlace::ROOT) {
                reinsertRootDim(main);
                order.unlock();
            } else {
                subOrder.unlock();
                order.unlock();
                show(dimSub);
            }
            LOGI("setDim: session %{public}d dim layer created %{public}s below window %{public}d "
                 "(sub=%{public}d zLevel=%{public}d) blur=%{public}llu color=%{public}llu %{public}dx%{public}d",
                 main->persistentId, want == SessionRecord::DimPlace::SUB ? "as sub session" : "in root",
                 windowId, dimSub, wantZ, (unsigned long long)blurId, (unsigned long long)colorId, mw, mh);
        } else if (want == SessionRecord::DimPlace::ROOT && haveBelow != wantBelow) {
            {
                std::lock_guard<std::mutex> order(main->rsOrder);
                bool stillRoot = false;
                {
                    std::lock_guard<std::mutex> lk(main->m);
                    // decided outside rsOrder: still the same ROOT layer?
                    stillRoot = main->dimPlace == SessionRecord::DimPlace::ROOT && main->dimBlurNodeId != 0;
                    if (stillRoot) {
                        main->dimBelowWindow = wantBelow;
                    }
                }
                if (stillRoot) {
                    reinsertRootDim(main);
                }
            }
            LOGI("setDim: session %{public}d dim layer moved below window %{public}d", main->persistentId, wantBelow);
        } else if (want == SessionRecord::DimPlace::SUB && haveZ != wantZ) {
            RecordPtr sub = find(haveSub);
            if (sub != nullptr && sub->property != nullptr) {
                sub->property->SetSubWindowZLevel(wantZ);
                WMError zr = sub->session->UpdateSessionPropertyByAction(sub->property,
                        WSPropertyChangeAction::ACTION_UPDATE_SUB_WINDOW_Z_LEVEL);
                {
                    std::lock_guard<std::mutex> lk(sub->m);
                    sub->subZLevel = wantZ;
                }
                LOGI("setDim: dim sub session %{public}d moved to zLevel %{public}d (below window %{public}d) "
                     "ret=%{public}d", haveSub, wantZ, windowId, static_cast<int32_t>(zr));
            }
            std::lock_guard<std::mutex> lk(main->m);
            main->dimSubZLevel = wantZ;
        }

    }

    // The properties go to the nodes the record holds at that moment, under
    // rsOrder: a removeDim cannot destroy them between the read and the commands.
    std::lock_guard<std::mutex> order(main->rsOrder);
    uint64_t blurId = 0;
    uint64_t colorId = 0;
    {
        std::lock_guard<std::mutex> lk(main->m);
        blurId = main->dimBlurNodeId;
        colorId = main->dimColorNodeId;
    }
    if (blurId == 0) {
        return 0;   // nothing to keep (windowId < 0 and no layer)
    }
    // SurfaceFlinger draws the blur at full strength (alpha 1) and the color
    // on top at the layer alpha; the blur node keeps the default alpha 1 and
    // the color node's background carries the alpha.
    const float a = alpha < 0.0f ? 0.0f : (alpha > 1.0f ? 1.0f : alpha);
    const uint32_t argb = (static_cast<uint32_t>(a * 255.0f + 0.5f) << 24) | (rgb & 0x00FFFFFFu);
    oh_shim::OhRsSetBackgroundBlurRadius(blurId, blurRadius > 0.0f ? blurRadius : 0.0f);
    oh_shim::OhRsSetBackgroundColor(colorId, argb);
    oh_shim::OhRsFlush();
    LOGD("setDim: session %{public}d argb=0x%{public}08x blur=%{public}.1f", main->persistentId, argb,
         blurRadius);
    return 0;
}

// ============================================================================
// Session stage face (binder threads; record updates only)
// ============================================================================

void OhSceneSessionClient::onUpdateRect(int32_t persistentId, int32_t x, int32_t y,
                                        int32_t width, int32_t height, uint32_t reason)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGW("onUpdateRect: unknown persistentId=%{public}d", persistentId);
        return;
    }
    // The record update and its RS bounds / frames run under rsOrder: a teardown
    // or a task-window detach cannot destroy a node between the read and the
    // command (B-4 pre-caller gate).  The dim sub session's rect goes through
    // SceneBoard, after rsOrder is released.
    std::unique_lock<std::mutex> order(rec->rsOrder);
    bool sizeChanged = false;
    uint64_t childId = 0;
    uint64_t rootId = 0;
    bool rootFrameSet = false;
    uint64_t dimBlurId = 0;
    uint64_t dimColorId = 0;
    std::vector<ChildPtr> extras;
    {
        std::lock_guard<std::mutex> lk(rec->m);
        sizeChanged = (rec->width != width || rec->height != height);
        dimBlurId = rec->dimBlurNodeId;
        dimColorId = rec->dimColorNodeId;
        rec->x = x;
        rec->y = y;
        rec->width = width;
        rec->height = height;
        childId = rec->childNodeId;
        rootId = rec->rootNodeId;
        rootFrameSet = rec->rootFrameSet;
        if (sizeChanged) {
            extras = rec->extraWindows;
        }
        if (!rec->rectArrived) {
            rec->rectArrived = true;
            rec->cv.notify_all();
        }
    }
    LOGI("onUpdateRect: persistentId=%{public}d rect=[%{public}d,%{public}d %{public}dx%{public}d] "
         "reason=%{public}u", persistentId, x, y, width, height, reason);
    // Child node follows the window size (design 8.1 step 4); the window node's
    // own geometry is SceneBoard's.  Task windows follow it the same way.
    if (sizeChanged && childId != 0 && width > 0 && height > 0) {
        if (rootId != 0) {
            oh_shim::OhRsSetBounds(rootId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
            if (rootFrameSet) {
                oh_shim::OhRsSetFrame(rootId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
            }
        }
        oh_shim::OhRsSetBounds(childId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
        oh_shim::OhRsSetFrame(childId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
        for (const ChildPtr& c : extras) {
            oh_shim::OhRsSetBounds(c->nodeId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
            oh_shim::OhRsSetFrame(c->nodeId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
        }
        // The dim layer covers the whole session (AOSP: the Task bounds).
        for (uint64_t dimId : { dimBlurId, dimColorId }) {
            if (dimId != 0) {
                oh_shim::OhRsSetBounds(dimId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
                oh_shim::OhRsSetFrame(dimId, 0.0f, 0.0f, static_cast<float>(width), static_cast<float>(height));
            }
        }
        int32_t dimSub = 0;
        {
            std::lock_guard<std::mutex> lk(rec->m);
            dimSub = rec->dimPlace == SessionRecord::DimPlace::SUB ? rec->dimSubSession : 0;
        }
        oh_shim::OhRsFlush();
        order.unlock();
        if (dimSub != 0) {
            updateSessionRect(dimSub, x, y, width, height);
        }
        setProducerBufferGeometry(persistentId, width, height);
        for (const ChildPtr& c : extras) {
            setProducerBufferGeometry(c->windowId, width, height);
        }
    }
}

void OhSceneSessionClient::onForeground(int32_t persistentId)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGW("onForeground: unknown persistentId=%{public}d", persistentId);
        return;
    }
    std::lock_guard<std::mutex> lk(rec->m);
    rec->visible = true;
    rec->foregroundAcked = true;
    rec->cv.notify_all();
}

void OhSceneSessionClient::onBackground(int32_t persistentId)
{
    RecordPtr rec = find(persistentId);
    if (rec == nullptr) {
        LOGW("onBackground: unknown persistentId=%{public}d", persistentId);
        return;
    }
    std::lock_guard<std::mutex> lk(rec->m);
    rec->visible = false;
}

void OhSceneSessionClient::onDestroy(int32_t persistentId)
{
    RecordPtr rec = take(persistentId);
    if (rec == nullptr) {
        return;
    }
    if (!rec->isSub) {
        removeDim(rec);   // P2.2
    }
    destroyChildNode(rec);
    LOGI("onDestroy: persistentId=%{public}d released by the server", persistentId);
}

}  // namespace oh_adapter

// ============================================================================
// Cross-.so C face (surface/jni; migrated from the legacy client).  The
// sessionId argument is a window id: the session's persistentId for the root
// window, or a task-window alias (attachTaskWindow); both resolve to that
// window's own child node.  Layer setters address the CHILD node (the buffer
// node), in window-local coordinates: the window node's own position belongs
// to SceneBoard.
// ============================================================================

extern "C" __attribute__((visibility("default")))
void* oh_wm_get_native_window(int32_t sessionId)
{
    return oh_adapter::OhSceneSessionClient::getInstance().getOhNativeWindow(sessionId);
}

// B-4 Phase 1: a SurfaceView BLAST layer's own surface in its owner window's
// z band (surface/jni/blast_buffer_queue_bridge.cpp, surfacecontrol_bridge.cpp).
extern "C" __attribute__((visibility("default")))
int32_t oh_wm_attach_layer_surface(int32_t ownerWindowId, const char* name, int32_t width, int32_t height,
                                   int32_t subLayer)
{
    return oh_adapter::OhSceneSessionClient::getInstance().attachLayerSurface(
            ownerWindowId, name != nullptr ? name : "", width, height, subLayer);
}

// B-4 (PR-B review B3 / B4): a layer surface's state from a SurfaceControl transaction or the replay at its stamp
// (surfacecontrol_bridge.cpp); the mask bits are OhSceneSessionClient::kLayer*.  0 / 1 stale / -1.
extern "C" __attribute__((visibility("default")))
int32_t oh_wm_set_layer_state(int32_t alias, uint64_t version, uint32_t mask, float x, float y, float w, float h,
                              float containerAlpha, int32_t containerVisible, int32_t subLayer, float alpha,
                              int32_t visible)
{
    oh_adapter::OhSceneSessionClient::LayerState s;
    s.mask = mask;
    s.x = x;
    s.y = y;
    s.w = w;
    s.h = h;
    s.containerAlpha = containerAlpha;
    s.containerVisible = containerVisible != 0;
    s.subLayer = subLayer;
    s.alpha = alpha;
    s.visible = visible != 0;
    return oh_adapter::OhSceneSessionClient::getInstance().setLayerState(alias, version, s);
}

extern "C" __attribute__((visibility("default")))
void oh_wm_detach_layer_surface(int32_t alias)
{
    oh_adapter::OhSceneSessionClient::getInstance().detachLayerSurface(alias);
}

// B-4 Part 4: the detach of a released layer runs on one worker thread, never on the
// caller's: the last release of a SurfaceView's layer is on the UI thread
// (surfaceDestroyed), and the detach can wait up to 3 s on the producer's mutex
// (DisconnectStrictly and the disconnect, PR #157 review).  In order; the worker is
// started on first use and lives with the process (it calls no Java).  Its state is never
// destroyed: the worker waits on the condition variable for the life of the process, and
// destroying one with a waiter blocks (glibc's pthread_cond_destroy waits for its waiters),
// so exit-time destructors would hang exit() (host test under g++ / glibc, 2026-11-19).
namespace {
std::mutex& g_detachMutex = *new std::mutex();
std::condition_variable& g_detachCv = *new std::condition_variable();
std::deque<int32_t>& g_detachQueue = *new std::deque<int32_t>();
bool g_detachWorker = false;
}  // namespace

extern "C" __attribute__((visibility("default")))
void oh_wm_detach_layer_surface_async(int32_t alias)
{
    std::unique_lock<std::mutex> lock(g_detachMutex);
    g_detachQueue.push_back(alias);
    if (!g_detachWorker) {
        std::thread([]() {
            for (;;) {
                int32_t next = 0;
                {
                    std::unique_lock<std::mutex> l(g_detachMutex);
                    g_detachCv.wait(l, []() { return !g_detachQueue.empty(); });
                    next = g_detachQueue.front();
                    g_detachQueue.pop_front();
                }
                oh_adapter::OhSceneSessionClient::getInstance().detachLayerSurface(next);
            }
        }).detach();
        g_detachWorker = true;   // only once the worker exists (std::thread may throw)
    }
    lock.unlock();
    g_detachCv.notify_one();
}

extern "C" __attribute__((visibility("default")))
int32_t oh_wm_get_last_session()
{
    return oh_adapter::g_lastAttachedSession.load(std::memory_order_acquire);
}

extern "C" __attribute__((visibility("default")))
void oh_wm_set_last_session(int32_t sessionId)
{
    OH_BR_IPC_SCOPE("oh_wm_set_last_session", "session=%{public}d", sessionId);
    oh_adapter::g_lastAttachedSession.store(sessionId, std::memory_order_release);
}

extern "C" __attribute__((visibility("default")))
void oh_rs_set_layer_bounds(int32_t sessionId, float x, float y, float w, float h)
{
    OH_BR_IPC_SCOPE("oh_rs_set_layer_bounds",
                    "session=%{public}d xywh=[%{public}.1f,%{public}.1f,%{public}.1f,%{public}.1f]",
                    sessionId, x, y, w, h);
    // Ordered against a detach of the window (PR-B review B3): resolved again under its rsOrder.  Logs a refusal.
    (void)oh_adapter::OhSceneSessionClient::getInstance().setWindowBounds(sessionId, x, y, w, h);
}

extern "C" __attribute__((visibility("default")))
void oh_rs_set_layer_alpha(int32_t sessionId, float alpha)
{
    OH_BR_IPC_SCOPE("oh_rs_set_layer_alpha", "session=%{public}d alpha=%{public}.2f", sessionId, alpha);
    // A window's alpha reaches its layer surfaces; a layer's is its own times its owner's (B-4 Part 4).
    (void)oh_adapter::OhSceneSessionClient::getInstance().setWindowAlpha(sessionId, alpha);   // logs a refusal
}

extern "C" __attribute__((visibility("default")))
void oh_rs_set_layer_visible(int32_t sessionId, int32_t visible)
{
    OH_BR_IPC_SCOPE("oh_rs_set_layer_visible", "session=%{public}d visible=%{public}d", sessionId, visible);
    // A window's visibility reaches its layer surfaces; a layer is shown only while its owner is (B-4 Part 4).
    (void)oh_adapter::OhSceneSessionClient::getInstance().setWindowVisible(sessionId, visible != 0, false);   // logs a refusal
}

extern "C" __attribute__((visibility("default")))
void oh_rs_flush_transaction()
{
    OH_BR_IPC_SCOPE("oh_rs_flush_transaction", "");
    oh_shim::OhRsFlush();
}

// ASurfaceControl_create (hwui WebViewFunctorManager child surfaces).  Not on
// the main-window path: a child SurfaceControl needs its own parent resolution
// and node design (registered gap, surface_adapter_design_v2).  Loud failure.
extern "C" __attribute__((visibility("default")))
void* oh_rs_create_subsurface(const char* name)
{
    OH_BR_IPC_SCOPE("oh_rs_create_subsurface", "name=%{public}s", name ? name : "(null)");
    LOGE("oh_rs_create_subsurface: child SurfaceControl not supported (no sub-surface node design yet); "
         "name=%{public}s", (name && *name) ? name : "(null)");
    return nullptr;
}

extern "C" __attribute__((visibility("default")))
void oh_rs_destroy_subsurface(void* opaque)
{
    OH_BR_IPC_SCOPE("oh_rs_destroy_subsurface", "holder=%p", opaque);
    if (opaque != nullptr) {
        // oh_rs_create_subsurface never hands out a holder, so a non-null one is
        // a caller bug; it is not ours to free.
        LOGE("oh_rs_destroy_subsurface: unexpected holder %{public}p (create never returns one)", opaque);
    }
}
