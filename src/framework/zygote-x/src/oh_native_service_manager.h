/*
 * oh_native_service_manager.h — L1 router installed into AOSP's
 * android::defaultServiceManager() on OpenHarmony.
 *
 * Design: doc/design/core-service/service_manager_adapter_design_v2.html
 *   chapter 4 (invariants), 5.3 (three tiers), 6.1/6.2 (placement).
 *
 * Why this exists at all: on a Bionic build, defaultServiceManager() runs
 *   while (!WaitForProperty("servicemanager.ready", "true", 1s)) ...
 * before it hands back anything (IServiceManager.cpp, guarded by
 * #if defined(__BIONIC__)).  That property is never created here -- the
 * property area is seeded by oh_zygote_bootstrap.cpp and nothing on the
 * device writes Android properties afterwards -- so the first C++ caller of
 * defaultServiceManager() never returns.  Direction 1 (musl) did not have
 * this failure mode: the guard was false and the loop was preprocessed away.
 *
 * Installing our own IServiceManager through the official
 * setDefaultServiceManager() entry point skips that loop entirely, which is
 * the whole point.  We deliberately do NOT patch IServiceManager.cpp
 * (invariant I-1).
 *
 * The router answers in three tiers (design 5.3):
 *   A  a local C++ object implementing the AOSP interface, backed by oh-kit
 *   B  pass-through of an OH remote handle   -- currently empty, and provably
 *      so: OH's IPCProcessSkeleton and AOSP's ProcessState each open
 *      /dev/binder separately, so handle numbers live in two unrelated
 *      binder_proc spaces and cannot be moved across by value
 *   C  nullptr, immediately
 *
 * Tier C is the default and covers ~20 names.  That is not a shortfall: the
 * value of this router is turning twenty unattributable hangs into twenty
 * attributable failures.  Real capability is added elsewhere (JNI bridges,
 * oh-kit modules); this layer only promises never to swallow the calling
 * thread again (invariant I-6).
 */
#ifndef OH_NATIVE_SERVICE_MANAGER_H
#define OH_NATIVE_SERVICE_MANAGER_H

#include <binder/IServiceManager.h>
#include <utils/String16.h>
#include <utils/Vector.h>

#include <atomic>
#include <optional>
#include <string>
#include <vector>

namespace oh_adapter {

class OhNativeServiceManager : public android::IServiceManager {
public:
    // Invariant I-2: the constructor touches nothing.  It runs before any OH
    // library is in the process, so it must not dlopen, connect, spawn a
    // thread or read an OH parameter.
    OhNativeServiceManager() = default;
    ~OhNativeServiceManager() override = default;

    // Invariant I-6: both of these are checkService(); neither polls nor waits.
    android::sp<android::IBinder> getService(const android::String16& name) const override;
    android::sp<android::IBinder> checkService(const android::String16& name) const override;
    android::sp<android::IBinder> waitForService(const android::String16& name) override;

    android::status_t addService(const android::String16& name,
                                 const android::sp<android::IBinder>& service,
                                 bool allowIsolated, int dumpsysPriority) override;
    android::Vector<android::String16> listServices(int dumpsysPriority) override;

    bool isDeclared(const android::String16& name) override;
    android::Vector<android::String16> getDeclaredInstances(
            const android::String16& interface) override;
    std::optional<android::String16> updatableViaApex(const android::String16& name) override;
    android::Vector<android::String16> getUpdatableNames(
            const android::String16& apexName) override;
    std::optional<android::IServiceManager::ConnectionInfo> getConnectionInfo(
            const android::String16& name) override;

    android::status_t registerForNotifications(
            const android::String16& name,
            const android::sp<LocalRegistrationCallback>& callback) override;
    android::status_t unregisterForNotifications(
            const android::String16& name,
            const android::sp<LocalRegistrationCallback>& callback) override;

    std::vector<android::IServiceManager::ServiceDebugInfo> getServiceDebugInfo() override;

    // AOSP 17 additions to IServiceManager.  Both answer from this router's own
    // registry model (tier A names served, nothing ever added), never from a
    // servicemanager that does not exist in this process.
    void enableAddServiceCache(bool value) override;
    bool checkServiceAccess(const android::String16& callerSid, pid_t callerDebugPid,
                            uid_t callerUid, const android::String16& name,
                            const android::String16& permission) override;

    // This router is not itself reachable over binder.  Returning nullptr is
    // honest; handing back some unrelated binder would be exactly the kind of
    // "looks usable" object invariant I-3 forbids.
    android::IBinder* onAsBinder() override { return nullptr; }

private:
    // Value last passed to enableAddServiceCache(); libbinder's default is on.
    std::atomic<bool> add_service_cache_enabled_{true};
};

// Installs the router via setDefaultServiceManager().  Must be called before
// anything in the process calls defaultServiceManager(), otherwise libbinder
// aborts with "setDefaultServiceManager() called after defaultServiceManager()".
// Call site: OhZygoteBootstrap(), after the property area is up so that log
// output has somewhere to go (design 6.2).
void InstallOhNativeServiceManager();

}  // namespace oh_adapter

#endif  // OH_NATIVE_SERVICE_MANAGER_H
