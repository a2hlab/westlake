/*
 * package_cache_invalidator.h
 *
 * The "change" half of the PackageManager contract that the adapter took
 * over from PMS.
 *
 * On Android, PMS answers package queries AND publishes every change: it bumps
 * the cache_key.package_info nonce (PackageManager.invalidatePackageInfoCache)
 * on install / uninstall / enable / permission grant, which clears every
 * PropertyInvalidatedCache keyed on it in every process, and it mutates its
 * own in-memory package state in the same call.  The adapter answers from OH
 * BMS / AccessToken instead, so the change half has to come from those two
 * services' own notification faces:
 *
 *   OH BMS   -> CommonEvent usual.event.PACKAGE_ADDED / REMOVED / CHANGED
 *               (bundle_common_event_mgr.cpp, BundleCommonEventMgr::Init)
 *   OH ATM   -> AccessTokenKit::RegisterSelfPermStateChangeCallback
 *               (own HAP token, every permission)
 *
 * Both feed one hub (this file) that, per event:
 *   1. evicts the bundle from the native BMS JSON cache (OHBundleMgrClient),
 *   2. tells the Java side (PackageManagerAdapter.onPackageChanged) so
 *      AndroidPackageResolver drops its parsed-APK / device-path entries,
 *   3. bumps the cache_key.package_info nonce in the zygote-owned property
 *      area (shared RW mapping, so every Android process sees it) — the exact
 *      operation PMS performs, done with the libc platform API instead of the
 *      property_service socket that does not exist here.
 *
 * Gating: while the change sources are not up, the caches they protect must
 * not serve — the native BMS cache stays in bypass (see
 * PackageCacheInvalidatorReady) and the nonce is forced to NONCE_DISABLED,
 * which is what AOSP's PropertyInvalidatedCache.disableSystemWide writes.
 * Design: doc/design/core-service/package_manager_adapter_design_v2.html 6.4.
 */
#ifndef PACKAGE_CACHE_INVALIDATOR_H
#define PACKAGE_CACHE_INVALIDATOR_H

#include <jni.h>

namespace oh_adapter {

/**
 * Bring up both change sources.  Idempotent and thread-safe; a source that
 * failed to register is retried on the next call.  Called by
 * OHBundleMgrClient after its first successful BMS connection, i.e. only in
 * an app process, never in zygote before fork (OH clients must not be
 * initialised pre-fork: feedback_zygote_prefork_no_oh_hilog).
 *
 * @return true when the package-change source (CES) is subscribed.
 */
bool PackageCacheInvalidatorStart();

/** True once the package-change source is subscribed; gates the BMS cache. */
bool PackageCacheInvalidatorReady();

/**
 * Generic nonce writers for the other AOSP PropertyInvalidatedCache keys whose
 * change source lives in another adapter (e.g. cache_key.display_info, bumped
 * by the DisplayManager bridge on OH IDisplayListener events).  Same property
 * area, same libc platform API, same logging.  Bump writes a fresh random
 * non-reserved value; Disable writes NONCE_DISABLED (what
 * PropertyInvalidatedCache.disableSystemWide writes) for a key whose change
 * source could not be brought up.
 */
void AdapterNonceBump(const char* key, const char* why);
void AdapterNonceDisable(const char* key, const char* why);

/**
 * Bind the Java upcall.  Must run where the PathClassLoader class object is at
 * hand (adapter_bridge.cpp, right after RegisterNatives(PackageManagerAdapter))
 * because a binder thread's FindClass cannot see runtime-jar classes.
 */
void PackageCacheBindJava(JNIEnv* env, jclass pmClass);

}  // namespace oh_adapter

#endif  // PACKAGE_CACHE_INVALIDATOR_H
