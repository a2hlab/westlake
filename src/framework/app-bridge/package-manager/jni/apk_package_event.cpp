/*
 * apk_package_event.cpp — the "publish the change" half of PMS, played from
 * inside the OH BMS process.
 *
 * On Android, PMS both answers package queries and announces every change
 * (PackageManagerService.invalidatePackageInfoCache + the PACKAGE_* broadcasts).
 * On OH the announcement exists (BundleCommonEventMgr publishes
 * usual.event.PACKAGE_ADDED / REMOVED / CHANGED) but is deliberately delivered
 * only to system subscribers, LISTEN_BUNDLE_CHANGE holders, or the bundle the
 * event is about (bundle_common_event_mgr.cpp PublishCommonEvent:
 * SYSTEM_SUBSCRIBER_TYPE + LISTEN_BUNDLE_CHANGE, ValidationRule::OR;
 * common_event_subscriber_manager.cpp CheckSubscriberWhetherMatched).  An
 * Android app process is a normal HAP and matches none of the three, so it
 * can never learn that another package changed — measured 2026-09-16: the
 * app-side subscriber was accepted by CES and then never delivered to.
 *
 * This library already runs inside BMS (dlopen'ed by the adapter's installer
 * patch), i.e. it is the adapter's one privileged foothold.  So it publishes
 * the same facts once more under the adapter namespace, without the subscriber
 * restriction — the announcement PMS would have made:
 *
 *   adapter.event.PACKAGE_ADDED / PACKAGE_CHANGED / PACKAGE_REMOVED
 *   Want element bundleName = the package; param "userId".
 *
 * usual.event.* is not touched; what OH apps can see is unchanged.  Consumers:
 * package_cache_invalidator.cpp in every Android app process.  Call sites:
 * base_bundle_installer.cpp.patch, after BMS has committed the install (so a
 * subscriber that evicts and re-queries sees the new state) and after a
 * successful uninstall.
 *
 * Not covered here (registered in package_manager_adapter_design_v2 W-list):
 * HAP installs / updates / enable-disable do not pass through the adapter's
 * hook and publish no adapter event.
 */
#include <cstring>
#include <string>

#include "common_event_data.h"
#include "common_event_manager.h"
#include "common_event_publish_info.h"
#include "want.h"

#include <hilog/log.h>

#undef LOG_DOMAIN
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#undef LOG_TAG
#define LOG_TAG "OH_AdapterPkgEvent"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace {

constexpr const char* kEventPrefix = "adapter.event.PACKAGE_";

// Accepts "ADDED" / "CHANGED" / "REMOVED" (the suffix) or the full
// "adapter.event.PACKAGE_<X>" name; anything else is refused loudly.
bool ResolveAction(const char* action, std::string* out) {
    if (action == nullptr || *action == '\0') return false;
    std::string a(action);
    if (a.rfind(kEventPrefix, 0) == 0) a = a.substr(std::strlen(kEventPrefix));
    if (a != "ADDED" && a != "CHANGED" && a != "REMOVED") return false;
    *out = std::string(kEventPrefix) + a;
    return true;
}

}  // namespace

/**
 * Publish adapter.event.PACKAGE_<action> for bundleName to userId.
 * Returns 0 on success, -1 on bad arguments, -2 when CES refused the publish.
 * dlsym'ed by libbms (base_bundle_installer.cpp.patch); never called from the
 * app side.
 */
extern "C" int oh_adapter_publish_package_event(const char* action, const char* bundleName,
                                                int userId) {
    std::string event;
    if (!ResolveAction(action, &event) || bundleName == nullptr || *bundleName == '\0') {
        LOGE("publish_package_event: bad arguments (action=%{public}s bundle=%{public}s)",
             action ? action : "<null>", bundleName ? bundleName : "<null>");
        return -1;
    }
    OHOS::AAFwk::Want want;
    want.SetAction(event);
    want.SetElementName(bundleName, "");
    want.SetParam(std::string("bundleName"), std::string(bundleName));
    want.SetParam(std::string("userId"), userId);
    OHOS::EventFwk::CommonEventData data(want);
    // Default publish info: not sticky, not ordered, no subscriber type /
    // permission / uid filter -- every subscriber of this action receives it.
    OHOS::EventFwk::CommonEventPublishInfo info;
    if (!OHOS::EventFwk::CommonEventManager::PublishCommonEventAsUser(data, info, userId)) {
        LOGE("publish %{public}s for %{public}s (user %{public}d) refused by CES",
             event.c_str(), bundleName, userId);
        return -2;
    }
    LOGI("published %{public}s for %{public}s (user %{public}d)", event.c_str(), bundleName, userId);
    return 0;
}
