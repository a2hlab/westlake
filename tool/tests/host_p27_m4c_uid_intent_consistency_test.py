#!/usr/bin/env python3
# host-suite: darwin-safe
# host-suite: covers tool/tests/host_p27_m4c_uid_intent_consistency_test.py
# host-suite: covers src/framework/app-bridge/package-manager/java/GmsPackageQueries.java
# host-suite: covers src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java
# host-suite: covers src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java
# host-suite: covers src/framework/app-bridge/package-manager/java/PackageInfoBuilder.java
# host-suite: covers src/framework/app-bridge/package-manager/java/GmsModernMetadata.java
"""UR1-M4C-FIX: UID, intent, provider, cache-flip and cross-user consistency under M403+D2+visibility.

Compiles REAL production code:
  - Whole files: GmsPackageQueries, GmsProviderDirectory, GmsPackageTrust,
    BmsInstallationIdentity, BmsMinimalPackageRecord, GmsPackageVisibility,
    UserQueryPolicy, GservicesProviderPolicy.
  - Real sliced methods from PackageManagerAdapter, AndroidPackageResolver, and
    PackageInfoBuilder (including real resolveInfosFromAbilityInfos, locateApk,
    canResolve, canResolveForFallback, targetsResolvable, parseAdmittedForeignPackage,
    candidatePackages, implicitCandidates, packageNameForUid, devicePathsFor,
    normalize, resolveContentProvider, getProvidersForPackage,
    getProvidersForProcess, queryActivities/Receivers/Services/Providers,
    collectComponentMatch, buildResolveInfo, syncVisibilityRoute, invalidate,
    isAndroidBundle, visiblePackagesForUid, isVisibleGmsSharedUid,
    foreignPackagesForUid, getPackagesForUid, getNameForUid,
    queryContentProviders, resolveContentProvider, queryIntent*, resolveIntent,
    resolveService).

Covers all 48 cells of M4C-AUDIT.md plus all 8 Codex self-review findings
(unknown-type OH fallback fail-closed, Vending UID visibility filter, self
implicit rediscovery across visibility flip, monolithic v1->v2 pre-parse
identity binding, AOSP queryContentProviders null-process/metaDataKey filters,
AOSP resolveService/queryIntentContentProviders cross-user semantics, real
PackageInfoBuilder OH fallback DENIED handling, fail-closed mutation runner).
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[1]
sys.path.insert(0, str(TESTS))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

PM = "src/framework/app-bridge/package-manager/java/"
CP = "src/framework/app-bridge/contentprovider/java/"
QUERIES = PM + "GmsPackageQueries.java"
DIRECTORY = PM + "GmsProviderDirectory.java"
TRUST = PM + "GmsPackageTrust.java"
IDENTITY = PM + "BmsInstallationIdentity.java"
RECORD = PM + "BmsMinimalPackageRecord.java"
VISIBILITY = PM + "GmsPackageVisibility.java"
USER_POLICY = PM + "UserQueryPolicy.java"
GSERVICES = CP + "GservicesProviderPolicy.java"
ADAPTER = PM + "PackageManagerAdapter.java"
RESOLVER = PM + "AndroidPackageResolver.java"
BUILDER = PM + "PackageInfoBuilder.java"
MODERN = PM + "GmsModernMetadata.java"

WHOLE_FILES = [
    QUERIES, DIRECTORY, TRUST, IDENTITY, RECORD, VISIBILITY, USER_POLICY, GSERVICES,
]
ALL_FILES = WHOLE_FILES + [ADAPTER, RESOLVER, BUILDER, MODERN]

MUTANTS = [
    # F1: explicit intent visibility gates, BMS fallback fail-closed, isAndroidBundle, implicit admitted core,
    # Finding (a) OH fallback canResolveForFallback, pre-parse v1->v2 identity binding, dataDir redaction
    (
        "M4C_F1_explicit_act_gate",
        ADAPTER,
        "        if (explicitTarget != null && route.visibility() && !m403Visible(explicitTarget, route)) {\n"
        "            out = new ArrayList<>();\n"
        "        } else {",
        "        if (false) {\n"
        "            out = new ArrayList<>();\n"
        "        } else {",
    ),
    (
        "M4C_F1_explicit_svc_gate",
        ADAPTER,
        "        if (explicitTarget != null && route.visibility() && !m403Visible(explicitTarget, route)) {\n"
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }\n"
        "        List<ResolveInfo> parsed = AndroidPackageResolver.queryServices",
        "        List<ResolveInfo> parsed = AndroidPackageResolver.queryServices",
    ),
    (
        "M4C_F1_bms_fallback_unknown_drop",
        ADAPTER,
        "                    if (route.visibility() && !safeM403Visible(p, route)) return true;\n"
        "                    return androidBundle == null && route.admitted();",
        "                    return false;",
    ),
    (
        "M4C_F1_bms_fallback_admitted_null_kept",
        ADAPTER,
        "                    return androidBundle == null && route.admitted();",
        "                    return false;",
    ),
    (
        "M4C_A2_bms_fallback_false_bypasses_vis",
        ADAPTER,
        "                    if (route.visibility() && !safeM403Visible(p, route)) return true;\n"
        "                    return androidBundle == null && route.admitted();",
        "                    return androidBundle == null && (route.admitted() || (route.visibility() && !safeM403Visible(p, route)));",
    ),
    (
        "M4C_F1_can_resolve_fallback_fail_open",
        RESOLVER,
        "        } catch (SecurityException | IllegalStateException unverified) {\n"
        "            if (route.admitted() || GmsPackageQueries.foreignCoreCandidate(pkgName, route)) return true;\n"
        "            throw unverified;\n"
        "        }",
        "        } catch (SecurityException | IllegalStateException unverified) {\n"
        "            if (route.admitted() || GmsPackageQueries.foreignCoreCandidate(pkgName, route)) return false;\n"
        "            throw unverified;\n"
        "        }",
    ),
    (
        "M4C_F1_is_android_bundle_foreign",
        ADAPTER,
        "        if (route.m403() && !GmsPackageQueries.isBoundOwnPackage(packageName)\n"
        "                && (packageName == null || !packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName()))) {\n"
        "            return null;\n"
        "        }",
        "        // mutant: allow non-core foreign package into self-only ohApplicationInfoJson",
    ),
    (
        "M4C_F1_implicit_skips_admitted_core",
        RESOLVER,
        "        if (route.m403() && route.d2() && route.visibility()) {\n"
        "            Map<PackageParser.Package, ForeignCandidate> scope = sForeignBeforeScope.get();\n"
        "            for (BmsMinimalPackageRecord rec : GmsPackageQueries.admittedForeignCoreRecords(route)) {",
        "        if (false) {\n"
        "            Map<PackageParser.Package, ForeignCandidate> scope = sForeignBeforeScope.get();\n"
        "            for (BmsMinimalPackageRecord rec : GmsPackageQueries.admittedForeignCoreRecords(route)) {",
    ),
    (
        "M4C_F1_assert_oh_native_throws",
        BUILDER,
        "    private static void assertOhNative(String packageName, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        if (AndroidPackageResolver.canResolveForFallback(packageName, route)) {",
        "    private static void assertOhNative(String packageName, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        if (AndroidPackageResolver.canResolve(packageName, route)) {",
    ),
    (
        "M4C_F1_split_gms_dropped",
        RESOLVER,
        "        if (foreignCore) {\n"
        "            if (!foreignSplitSnapshotCurrent(fc)) return null;\n"
        "        } else {",
        "        if (foreignCore) {\n"
        "            if (owner.splitNames != null && !currentSplitSnapshot(owner)) return null;\n"
        "        } else {",
    ),
    (
        "M4C_F1_split_gms_reval_removed",
        RESOLVER,
        "        if (foreignCore) {\n"
        "            if (!foreignSplitSnapshotCurrent(fc)) return null;\n"
        "        } else {",
        "        if (foreignCore) {\n"
        "            // mutant: skip split snapshot revalidation on buildResolveInfo\n"
        "        } else {",
    ),
    (
        "M4C_F1_foreign_scans_unverified_splits",
        RESOLVER,
        "        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {\n"
        "            if (pkg != null && pkg.splitNames != null && pkg.splitCodePaths != null\n"
        "                    && pkg.splitNames.length == pkg.splitCodePaths.length) {\n"
        "                d.splitNames = pkg.splitNames.clone();\n"
        "                d.splitPaths = pkg.splitCodePaths.clone();\n"
        "            }\n"
        "        } else {\n"
        "            findSplitsBesideBase(apkPath, d);\n"
        "        }",
        "        findSplitsBesideBase(apkPath, d);",
    ),
    (
        "M4C_F1_foreign_drops_verified_splits",
        RESOLVER,
        "            if (pkg != null && pkg.splitNames != null && pkg.splitCodePaths != null\n"
        "                    && pkg.splitNames.length == pkg.splitCodePaths.length) {\n"
        "                d.splitNames = pkg.splitNames.clone();\n"
        "                d.splitPaths = pkg.splitCodePaths.clone();\n"
        "            }",
        "            // mutant: drop verified foreign split paths",
    ),
    (
        "M4C_F1_foreign_stale_isolated_splits",
        RESOLVER,
        "        boolean freshSplits = GmsPackageQueries.foreignCoreCandidate(ai.packageName, route);\n"
        "        applyDevicePaths(ai, apk, d, freshSplits, route);",
        "        applyDevicePaths(ai, apk, d, false, route);",
    ),
    (
        "M4C_F1_query_services_unsorted_priority",
        RESOLVER,
        "                for (PackageParser.Service s : pkg.services) {\n"
        "                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);\n"
        "                }\n"
        "            }\n"
        "            if (route.d2()) {\n"
        "                out.sort((a, b) -> {\n"
        "                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);\n"
        "                    if (a.isDefault != b.isDefault) return a.isDefault ? -1 : 1;\n"
        "                    if (a.match != b.match) return Integer.compare(b.match, a.match);\n"
        "                    boolean sa = a.serviceInfo != null && a.serviceInfo.applicationInfo != null\n"
        "                            && (a.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;\n"
        "                    boolean sb = b.serviceInfo != null && b.serviceInfo.applicationInfo != null\n"
        "                            && (b.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;\n"
        "                    if (sa != sb) return sa ? -1 : 1;\n"
        '                    String pa = a.serviceInfo != null && a.serviceInfo.packageName != null ? a.serviceInfo.packageName : "";\n'
        '                    String pb = b.serviceInfo != null && b.serviceInfo.packageName != null ? b.serviceInfo.packageName : "";\n'
        "                    return pa.compareTo(pb);\n"
        "                });\n"
        "            }",
        "                for (PackageParser.Service s : pkg.services) {\n"
        "                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);\n"
        "                }\n"
        "            }",
    ),
    (
        "M4C_F1_sort_skips_is_default",
        RESOLVER,
        "                for (PackageParser.Service s : pkg.services) {\n"
        "                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);\n"
        "                }\n"
        "            }\n"
        "            if (route.d2()) {\n"
        "                out.sort((a, b) -> {\n"
        "                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);\n"
        "                    if (a.isDefault != b.isDefault) return a.isDefault ? -1 : 1;\n"
        "                    if (a.match != b.match) return Integer.compare(b.match, a.match);\n"
        "                    boolean sa = a.serviceInfo != null && a.serviceInfo.applicationInfo != null\n"
        "                            && (a.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;\n"
        "                    boolean sb = b.serviceInfo != null && b.serviceInfo.applicationInfo != null\n"
        "                            && (b.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;\n"
        "                    if (sa != sb) return sa ? -1 : 1;\n"
        '                    String pa = a.serviceInfo != null && a.serviceInfo.packageName != null ? a.serviceInfo.packageName : "";\n'
        '                    String pb = b.serviceInfo != null && b.serviceInfo.packageName != null ? b.serviceInfo.packageName : "";\n'
        "                    return pa.compareTo(pb);\n"
        "                });\n"
        "            }",
        "                for (PackageParser.Service s : pkg.services) {\n"
        "                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);\n"
        "                }\n"
        "            }\n"
        "            if (route.d2()) {\n"
        "                out.sort((a, b) -> {\n"
        "                    if (a.priority != b.priority) return Integer.compare(b.priority, a.priority);\n"
        "                    if (a.match != b.match) return Integer.compare(b.match, a.match);\n"
        '                    String pa = a.serviceInfo != null && a.serviceInfo.packageName != null ? a.serviceInfo.packageName : "";\n'
        '                    String pb = b.serviceInfo != null && b.serviceInfo.packageName != null ? b.serviceInfo.packageName : "";\n'
        "                    return pa.compareTo(pb);\n"
        "                });\n"
        "            }",
    ),
    (
        "M4C_F1_sort_skips_system_rank",
        RESOLVER,
        "                    boolean sa = a.serviceInfo != null && a.serviceInfo.applicationInfo != null\n"
        "                            && (a.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;\n"
        "                    boolean sb = b.serviceInfo != null && b.serviceInfo.applicationInfo != null\n"
        "                            && (b.serviceInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;\n"
        "                    if (sa != sb) return sa ? -1 : 1;",
        "                    // mutant: skip system-before-data tie-break in queryServices",
    ),
    (
        "M4C_F1_sort_skips_package_tiebreak",
        RESOLVER,
        '                    String pa = a.serviceInfo != null && a.serviceInfo.packageName != null ? a.serviceInfo.packageName : "";\n'
        '                    String pb = b.serviceInfo != null && b.serviceInfo.packageName != null ? b.serviceInfo.packageName : "";\n'
        "                    return pa.compareTo(pb);",
        "                    return 0;",
    ),
    (
        "M4C_F1_parsed_for_device_paths_prefers_stale_cache",
        RESOLVER,
        "    private static PackageParser.Package parsedForDevicePaths(\n"
        "            String pkgName, String apk, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {",
        "    private static PackageParser.Package parsedForDevicePaths(\n"
        "            String pkgName, String apk, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        PackageParser.Package cached = sParsed.get(cachePath(apk));\n"
        "        if (cached != null) return cached;\n"
        "        if (GmsPackageQueries.foreignCoreCandidate(pkgName, route)) {",
    ),
    (
        "M4C_F1_implicit_unreadable_catalogue_aborts",
        QUERIES,
        "                if(own.getTargetSdkVersion()<30\n"
        "                        ||own.getRequestedPermissions().contains(GmsPackageVisibility.QUERY_ALL)\n"
        "                        ||own.getQueriesPackages().contains(name)){\n"
        "                    visible=true;\n"
        "                }else{",
        "                if(false){\n"
        "                    visible=true;\n"
        "                }else{",
    ),
    (
        "M4C_F2_get_providers_ignores_direct_boot",
        RESOLVER,
        "                if (route.d2()) {\n"
        "                    int bootMask = PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;\n"
        "                    int effBoot = (f & bootMask) == 0 ? bootMask : (f & bootMask);\n"
        "                    boolean matchesAware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_AWARE) != 0 && pi.directBootAware;\n"
        "                    boolean matchesUnaware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_UNAWARE) != 0 && !pi.directBootAware;\n"
        "                    if (!matchesAware && !matchesUnaware) continue;\n"
        "                }",
        "                // mutant: ignore MATCH_DIRECT_BOOT_AWARE/UNAWARE in getProvidersForProcess",
    ),
    (
        "M4C_F3_split_gms_resolve_reval_removed",
        RESOLVER,
        "                                if (!foreignSplitSnapshotCurrent(fc)) return null;",
        "                                // mutant: skip split snapshot revalidation on resolveContentProvider",
    ),
    (
        "M4C_F2_split_gms_qcp_reval_removed",
        RESOLVER,
        "                if (!foreignSplitSnapshotCurrent(fc)) out.clear();",
        "                // mutant: skip split snapshot revalidation on getProvidersForProcess",
    ),
    (
        "M4C_F2_cold_qcp_drops_splits",
        RESOLVER,
        "        if (foreignCore && fc != null) {\n"
        "            Map<PackageParser.Package, ForeignCandidate> scoped = new java.util.IdentityHashMap<>();\n"
        "            scoped.put(fc.pkg(), fc);\n"
        "            sForeignBeforeScope.set(scoped);\n"
        "        }",
        "        if (false) {}",
    ),
    (
        "M4C_F1_fallback_can_resolve_throws",
        BUILDER,
        "                if (bundleName.isEmpty() || AndroidPackageResolver.canResolveForFallback(bundleName, route)) {",
        "                if (bundleName.isEmpty() || AndroidPackageResolver.canResolve(bundleName, route)) {",
    ),
    (
        "M4C_F1_implicit_self_throws_on_read_fail",
        RESOLVER,
        "            if (selfPkg != null && !selfPkg.isEmpty() && !seenPackages.contains(selfPkg)) {\n"
        "                try {\n"
        "                    if (PackageManagerAdapter.isM403Visible(selfPkg, route)) {\n"
        "                        PackageParser.Package selfParsed = getParsedPackage(selfPkg, route);\n"
        "                        if (selfParsed != null && selfPkg.equals(selfParsed.packageName) && seenPackages.add(selfPkg)) {\n"
        "                            out.add(selfParsed);\n"
        "                        }\n"
        "                    }\n"
        "                } catch (SecurityException | IllegalStateException unavailable) {\n"
        '                    AdapterLog.w(TAG, "implicitCandidates: self lookup unavailable for " + selfPkg + ": " + unavailable);\n'
        "                }\n"
        "            }",
        "            if (selfPkg != null && !selfPkg.isEmpty() && !seenPackages.contains(selfPkg)) {\n"
        "                if (PackageManagerAdapter.isM403Visible(selfPkg, route)) {\n"
        "                    PackageParser.Package selfParsed = getParsedPackage(selfPkg, route);\n"
        "                    if (selfParsed != null && selfPkg.equals(selfParsed.packageName) && seenPackages.add(selfPkg)) {\n"
        "                        out.add(selfParsed);\n"
        "                    }\n"
        "                }\n"
        "            }",
    ),
    (
        "M4C_F1_normalize_redaction",
        RESOLVER,
        "        if (ci.applicationInfo != null && route.visibility()) {\n"
        "            ci.applicationInfo = PackageManagerAdapter.redactApplicationInfoForRoute(ci.applicationInfo, route);\n"
        "        }",
        "        // mutant: skip foreign ComponentInfo dataDir redaction",
    ),
    (
        "M4C_F3_content0_ignores_direct_boot",
        RESOLVER,
        "                                int bootMask = PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;\n"
        "                                int effBoot = (f & bootMask) == 0 ? bootMask : (f & bootMask);\n"
        "                                boolean matchesAware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_AWARE) != 0 && pi.directBootAware;\n"
        "                                boolean matchesUnaware = (effBoot & PackageManager.MATCH_DIRECT_BOOT_UNAWARE) != 0 && !pi.directBootAware;\n"
        "                                if (!matchesAware && !matchesUnaware) return null;",
        "                                // mutant: ignore MATCH_DIRECT_BOOT_AWARE/UNAWARE in content=0 resolveContentProvider",
    ),
    (
        "M4C_F1_build_resolve_info_drift",
        RESOLVER,
        "            if (foreignCore) {\n"
        "                foreignBefore.requireSame(GmsPackageQueries.admittedForeignRecord(ci.packageName, route));\n"
        "            }",
        "            // mutant: skip post-normalize identity recheck",
    ),
    (
        "M4C_F1_preparse_record_rebound",
        RESOLVER,
        "        if (foreignCore && (foreignBefore == null || foreignBefore.status() != BmsMinimalPackageRecord.Status.PRESENT)) {\n"
        "            return null;\n"
        "        }",
        "        if (foreignCore) { foreignBefore = GmsPackageQueries.admittedForeignRecord(ci.packageName, route); }",
    ),
    # F2: getPackagesForUid / getNameForUid / foreignPackagesForUid / queryContentProviders
    (
        "M4C_F2_gms_shared_uid_skip_visible",
        ADAPTER,
        "            for (String m : shared) {\n"
        "                if (safeM403Visible(m, route)) visible.add(m);\n"
        "            }",
        "            for (String m : shared) {\n"
        "                visible.add(m);\n"
        "            }",
    ),
    (
        "M4C_F2_core_caller_skips_vis",
        ADAPTER,
        "                    for (String m : coreRes) {\n"
        "                        if (safeM403Visible(m, route)) visible.add(m);\n"
        "                    }",
        "                    for (String m : coreRes) {\n"
        "                        visible.add(m);\n"
        "                    }",
    ),
    (
        "M4C_F2_vending_uid_missing",
        ADAPTER,
        "        } else {\n"
        "            visible.addAll(GmsPackageQueries.admittedForeignCorePackagesForUid(uid, route));\n"
        "        }",
        "        } else {\n"
        "            // mutant: drop admitted foreign core UIDs\n"
        "        }",
    ),
    (
        "M4C_F2_vending_core_caller_denied",
        ADAPTER,
        '        if (!"com.google.android.gms".equals(owner) && !"com.google.android.gsf".equals(owner)\n'
        '                && !"com.android.vending".equals(owner)) return null;',
        '        if (!"com.google.android.gms".equals(owner) && !"com.google.android.gsf".equals(owner)) return null;',
    ),
    (
        "M4C_F2_get_name_for_uid_no_gate",
        ADAPTER,
        "        if (route.visibility()) {\n"
        "            String[] pkgs = visiblePackagesForUid(arg0, route);",
        "        if (false) {\n"
        "            String[] pkgs = visiblePackagesForUid(arg0, route);",
    ),
    (
        "M4C_F2_shared_uid_single_visible_member",
        ADAPTER,
        '        return nativeGetUidByBundleName("@android:" + GMS_SHARED_USER) == uid;',
        "        return false;",
    ),
    (
        "M4C_F2_qcp_per_pkg_isolation",
        ADAPTER,
        "                    try {\n"
        "                        rp = AndroidPackageResolver.getProvidersForPackage(pkg, readFlags, route);\n"
        "                    } catch (SecurityException | IllegalStateException unavailable) {\n"
        '                        AdapterLog.w(TAG, "queryContentProviders: skipping unavailable package " + pkg + ": " + unavailable);\n'
        "                        continue;\n"
        "                    }",
        "                    rp = AndroidPackageResolver.getProvidersForPackage(pkg, readFlags, route);",
    ),
    (
        "M4C_F2_query_content_providers_no_vis",
        ADAPTER,
        "        if (route.visibility()) {\n"
        "            int userId = processName != null",
        "        if (false) {\n"
        "            int userId = processName != null",
    ),
    (
        "M4C_F5_qcp_xuser_order",
        ADAPTER,
        '            sUsers.enforceCrossUserPermission(userId, false, false, "queryContentProviders");\n'
        "            if (!sUsers.exists(userId)) {\n"
        "                return new android.content.pm.ParceledListSlice<>(result);\n"
        "            }",
        '            if (!sUsers.admitResolve(userId, "queryContentProviders")) {\n'
        "                return new android.content.pm.ParceledListSlice<>(result);\n"
        "            }",
    ),
    (
        "M4C_F2_qcp_metadata_filter",
        ADAPTER,
        "                            if (metaDataKey != null\n"
        "                                    && (pi.metaData == null || !pi.metaData.containsKey(metaDataKey))) continue;",
        "                            // mutant: ignore metaDataKey filter",
    ),
    (
        "M4C_F2_qcp_app_metadata_leak",
        ADAPTER,
        "                                if (pi.applicationInfo != null) {\n"
        "                                    pi.applicationInfo.metaData = null;\n"
        "                                }",
        "                                // mutant: leave applicationInfo.metaData populated when flags==0",
    ),
    (
        "M4C_F2_qcp_uid_mismatch",
        ADAPTER,
        "                            if (processName != null && (!processName.equals(pi.processName)\n"
        "                                    || pi.applicationInfo == null || pi.applicationInfo.uid != uid)) continue;",
        "                            if (processName != null && !processName.equals(pi.processName)) continue;",
    ),
    # F3: resolveContentProvider (content=1 GmsProviderDirectory & content=0 AndroidPackageResolver)
    (
        "M4C_F3_gpd_missing_d2",
        DIRECTORY,
        "        GmsPackageQueries.View view=new GmsPackageQueries.View(null, route.m403(), route.d2(), route.targetUser());",
        "        GmsPackageQueries.View view=new GmsPackageQueries.View(null, route.m403());",
    ),
    (
        "M4C_F3_gpd_no_populate_core",
        DIRECTORY,
        "        if(!view.complete)GmsPackageQueries.populateAdmittedCoreEntries(view,route);",
        "        // mutant: omit admitted core population",
    ),
    (
        "M4C_F3_gpd_require_current_skip",
        DIRECTORY,
        "            if(foreignCore){\n"
        '                if(route==null)throw new SecurityException("Foreign core provider owner unproven");\n'
        "                GmsPackageQueries.requireAdmittedForeignCurrent(identity,route);",
        "            if(false){\n"
        '                if(route==null)throw new SecurityException("Foreign core provider owner unproven");\n'
        "                GmsPackageQueries.requireAdmittedForeignCurrent(identity,route);",
    ),
    (
        "M4C_F3_modern_signer_not_pinned",
        MODERN,
        "            if (!hex.toString().equals(identity.signerFingerprint)) {\n"
        '                throw new SecurityException("APK signer does not match BMS identity");\n'
        "            }",
        "            // mutant: accept any validly signed APK regardless of BMS signerFingerprint",
    ),
    (
        "M4C_F3_modern_version_mismatch",
        MODERN,
        "        if (Integer.toUnsignedLong((int) result.getLongVersionCode()) != expectedVersionCode) {\n"
        '            throw new SecurityException("APK version does not match BMS identity");\n'
        "        }",
        "        // mutant: accept wrong APK version in readPinnedForeign",
    ),
    (
        "M4C_F3_modern_post_parse_stamp",
        MODERN,
        '        if (!beforeStamp.equals(apkClusterStamp(parseTarget))) throw new SecurityException("APK cluster changed during parse");',
        "        // mutant: skip post-parse cluster stamp check in readPinnedForeign",
    ),
    (
        "M4C_F3_modern_monolithic_passes_dir",
        MODERN,
        "        File parseTarget = committed.isDirectory() ? committed : base;",
        "        File parseTarget = base.getParentFile();",
    ),
    (
        "M4C_F3_gpd_require_current_skips_apk_recheck",
        DIRECTORY,
        "                com.android.server.pm.pkg.AndroidPackage fresh=GmsModernMetadata.readPinnedForeign(\n"
        "                        identity,versionCode,()->GmsPackageQueries.requireAdmittedForeignCurrent(identity,route));\n"
        "                boolean declared=false;\n"
        "                for(ParsedProvider d:fresh.getProviders()){\n"
        "                    if(info.name.equals(d.getName())&&d.getAuthority()!=null\n"
        '                            &&java.util.Arrays.asList(d.getAuthority().split(";")).contains(matchedAuthority)\n'
        "                            &&d.isEnabled()==info.enabled){\n"
        "                        declared=true;\n"
        "                        break;\n"
        "                    }\n"
        "                }\n"
        '                if(!declared)throw new SecurityException("Foreign core provider declaration changed");',
        "                // mutant: skip APK signer/cluster re-verification on requireEnabledCurrent",
    ),
    (
        "M4C_F3_provider_revalidate_ignores_fresh_pkg",
        DIRECTORY,
        '                if(!declared)throw new SecurityException("Foreign core provider declaration changed");',
        "                // mutant: ignore fresh parsed provider declarations during requireOwnerCurrent",
    ),
    (
        "M4C_F3_populate_unreadable_core_dropped_flag",
        QUERIES,
        "            } catch (IllegalStateException | SecurityException unverified) {\n"
        "                view.entries.remove(pkg);\n"
        "                view.foreignCoreUnreadable = true;\n"
        "            }",
        "            } catch (IllegalStateException | SecurityException unverified) {\n"
        "                view.entries.remove(pkg);\n"
        "            }",
    ),
    (
        "M4C_F3_d2_discover_swallows_malformed",
        ADAPTER,
        "        } catch (org.json.JSONException | LinkageError malformed) {\n"
        '            throw new IllegalStateException("Malformed BMS D2 installation for " + packageName, malformed);\n'
        "        }",
        "        } catch (org.json.JSONException | LinkageError malformed) {\n"
        "            return null;\n"
        "        }",
    ),
    (
        "M4C_F2_qcp_ignores_system_only",
        ADAPTER,
        "                            if ((flags & android.content.pm.PackageManager.MATCH_SYSTEM_ONLY) != 0\n"
        "                                    && (pi.applicationInfo == null\n"
        "                                        || (pi.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) == 0)) {\n"
        "                                continue;\n"
        "                            }",
        "                            // mutant: ignore MATCH_SYSTEM_ONLY in queryContentProviders",
    ),
    (
        "M4C_F2_get_name_for_uid_fabricates_shared",
        ADAPTER,
        "            if (sharedUid) {\n"
        "                for (String p : pkgs) {\n"
        "                    String sharedUser = AndroidPackageResolver.sharedUserIdForPackage(p, route);\n"
        "                    if (sharedUser != null && !sharedUser.isEmpty()) {\n"
        '                        return sharedUser + ":" + (arg0 % 200000);\n'
        "                    }\n"
        "                }\n"
        '                logStub("getNameForUid", "uid=" + arg0 + " shared user name unknown");\n'
        "                return null;\n"
        "            }",
        "            if (sharedUid) {\n"
        '                return "shared:" + arg0;\n'
        "            }",
    ),
    (
        "M4C_F2_visible_uid_drops_preinstalled",
        ADAPTER,
        "        if (route.visibility()) {\n"
        "            String resolved = AndroidPackageResolver.packageNameForUid(uid, route);\n"
        "            if (resolved != null && !resolved.isEmpty() && safeM403Visible(resolved, route)) {\n"
        "                visible.add(resolved);\n"
        "            }\n"
        "        }",
        "        // mutant: skip AndroidPackageResolver.packageNameForUid in visiblePackagesForUid",
    ),
    (
        "M4C_F2_cold_webview_uid_missing",
        RESOLVER,
        "        if (route.d2()) {\n"
        "            String webviewPkg = adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE;\n"
        "            if (uid == adapter.webview.PreinstalledApkInfoBuilder.uidFor(webviewPkg)\n"
        "                    && verifiedPreinstalledApk(webviewPkg)\n"
        "                    && (!route.visibility() || PackageManagerAdapter.isM403Visible(webviewPkg, route))) {\n"
        "                return webviewPkg;\n"
        "            }\n"
        "        }",
        "        // mutant: omit cold verified preinstalled WebView UID lookup",
    ),
    (
        "M4C_F3_view_parsed_skips_pinned_foreign",
        QUERIES,
        "            found=foreignCore\n"
        "                    ?GmsModernMetadata.readPinnedForeign(e.identity,e.versionCode,()->requireEntryCurrent(e))\n"
        "                    :GmsModernMetadata.read(e.identity,()->requireEntryCurrent(e));",
        "            found=GmsModernMetadata.read(e.identity,()->requireEntryCurrent(e));",
    ),
    (
        "M4C_F3_content1_ignores_system_only_flag",
        ADAPTER,
        "        if ((flags & android.content.pm.PackageManager.MATCH_SYSTEM_ONLY) != 0) {\n"
        "            if (src.applicationInfo == null\n"
        "                    || (src.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) == 0) {\n"
        "                return null;\n"
        "            }\n"
        "        }",
        "        if (false) {}",
    ),
    (
        "M4C_F3_content1_ignores_direct_boot_flag",
        ADAPTER,
        "        long directBoot = flags & (android.content.pm.PackageManager.MATCH_DIRECT_BOOT_AWARE\n"
        "                | android.content.pm.PackageManager.MATCH_DIRECT_BOOT_UNAWARE);\n"
        "        if (directBoot != 0) {\n"
        "            boolean matchesAware = (directBoot & android.content.pm.PackageManager.MATCH_DIRECT_BOOT_AWARE) != 0\n"
        "                    && src.directBootAware;\n"
        "            boolean matchesUnaware = (directBoot & android.content.pm.PackageManager.MATCH_DIRECT_BOOT_UNAWARE) != 0\n"
        "                    && !src.directBootAware;\n"
        "            if (!matchesAware && !matchesUnaware) return null;\n"
        "        }",
        "        // mutant: ignore MATCH_DIRECT_BOOT_AWARE/UNAWARE flags",
    ),
    (
        "M4C_F3_gpd_drops_split_name",
        DIRECTORY,
        "                info.splitName=declaration.getSplitName();",
        "                // mutant: omit splitName on ProviderInfo",
    ),
    (
        "M4C_F3_unreadable_peer_collision_bypass",
        DIRECTORY,
        "            if(view.foreignCoreUnreadable&&(selected.foreignCore||GservicesProviderPolicy.GSERVICES.equals(authority)||GservicesProviderPolicy.SETTINGS.equals(authority))){\n"
        '                throw new SecurityException("Provider authority ambiguous with unreadable foreign core peer");\n'
        "            }",
        "            // mutant: allow foreign/gservices resolution when another core peer is unreadable",
    ),
    (
        "M4C_F3_content1_ignores_disabled_flag",
        ADAPTER,
        "        if (!provider.enabled) {\n"
        "            if ((flags & android.content.pm.PackageManager.MATCH_DISABLED_COMPONENTS) == 0) return null;\n"
        "            if (src.applicationInfo == null) return null;\n"
        "            provider.requireOwnerCurrent();\n"
        "        }",
        "        if (!provider.enabled) return null;",
    ),
    (
        "M4C_F3_content1_ignores_meta_flag",
        ADAPTER,
        "        if ((flags & android.content.pm.PackageManager.GET_META_DATA) == 0) {\n"
        "            pi.metaData = null;\n"
        "            if (pi.applicationInfo != null) {\n"
        "                pi.applicationInfo.metaData = null;\n"
        "            }\n"
        "        }",
        "        if (false) {}",
    ),
    (
        "M4C_F3_content1_ignores_uri_patterns_flag",
        ADAPTER,
        "        if ((flags & android.content.pm.PackageManager.GET_URI_PERMISSION_PATTERNS) == 0) {\n"
        "            pi.uriPermissionPatterns = null;\n"
        "        }",
        "        // mutant: return uriPermissionPatterns even when GET_URI_PERMISSION_PATTERNS is clear",
    ),
    (
        "M4C_F3_unreadable_foreign_breaks_self",
        DIRECTORY,
        "            if(foreignCore){\n"
        "                try{parsedPkg=view.parsed(e.identity.packageName);}catch(IllegalStateException|SecurityException unreadable){view.foreignCoreUnreadable=true;continue;}\n"
        "            }else{\n"
        "                parsedPkg=view.parsed(e.identity.packageName);\n"
        "            }",
        "            parsedPkg=view.parsed(e.identity.packageName);",
    ),
    (
        "M4C_F3_content0_drift_ignored",
        RESOLVER,
        "                                    before.requireSame(GmsPackageQueries.admittedForeignRecord(pkg.packageName, route));",
        "                                    // mutant: skip content=0 post-parse drift check",
    ),
    # F4: visibility 0->1 invalidation, self implicit rediscovery, read-side cache gates
    (
        "M4C_F4_no_sync_visibility_route",
        ADAPTER,
        "        AndroidPackageResolver.syncVisibilityRoute(d2, visibility);",
        "        // mutant: skip visibility transition invalidation",
    ),
    (
        "M4C_F4_d2_toggle_wipes_vis_off",
        RESOLVER,
        "        int state = visibility ? (d2 ? 2 : 1) : 0;",
        "        int state = (d2 ? 2 : 0) | (visibility ? 1 : 0);",
    ),
    (
        "M4C_F4_implicit_drops_self",
        RESOLVER,
        "        if (route.d2() && route.visibility()) {\n"
        "            String selfPkg = PackageManagerAdapter.currentSelfPackageName();",
        "        if (false) {\n"
        "            String selfPkg = PackageManagerAdapter.currentSelfPackageName();",
    ),
    (
        "M4C_F4_core_implicit_drops_visible_peer",
        RESOLVER,
        "            for (String visiblePkg : GmsPackageQueries.visibleCoreCataloguePackages(route)) {",
        "            for (String visiblePkg : java.util.Collections.<String>emptyList()) {",
    ),
    (
        "M4C_F4_vis_off_drops_warm_peer",
        RESOLVER,
        "                    sWarmPackagesBeforeFlip.addAll(preserved);",
        "                    // mutant: drop preserved warm peers on flip",
    ),
    (
        "M4C_F4_locate_apk_stale_cache",
        RESOLVER,
        "        if (!route.admitted() && route.visibility()\n"
        "                && adapter.webview.PreinstalledApkInfoBuilder.apkPathFor(pkgName) == null\n"
        "                && !PackageManagerAdapter.isM403Visible(pkgName, route)) {\n"
        "            return null;\n"
        "        }",
        "        // mutant: read sApkPathByPkg before visibility gate",
    ),
    (
        "M4C_F4_pkg_for_uid_no_vis",
        RESOLVER,
        "                if (route.visibility() && !PackageManagerAdapter.isM403Visible(e.getKey(), route)) continue;",
        "                // mutant: ignore visibility in packageNameForUid",
    ),
    # F5: AOSP cross-user checks on receivers / services / content providers
    (
        "M4C_F5_admit_receivers",
        ADAPTER,
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent receivers")) {\n'
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }",
        "        // mutant: skip admitResolve in queryIntentReceivers",
    ),
    (
        "M4C_F5_admit_query_services",
        ADAPTER,
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {\n'
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }",
        "        // mutant: skip admitResolve in queryIntentServices",
    ),
    (
        "M4C_F5_admit_query_providers_explicit",
        ADAPTER,
        "            if (explicitComp) {\n"
        '                sUsers.enforceCrossUserPermission(arg3, false, false, "get provider info");\n'
        "            }",
        "            if (false) {}",
    ),
    (
        "M4C_F5_admit_query_providers_implicit",
        ADAPTER,
        "            } else if (sUsers.canonicalUserId(arg3) != sUsers.callingUserId()) {\n"
        "                try {\n"
        '                    sUsers.enforceCrossUserPermission(arg3, false, false, "query intent content providers");\n'
        "                } catch (SecurityException filtered) {\n"
        "                    return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "                }\n"
        "            }",
        "            }",
    ),
    # Codex R1 formal review A1-A6 + B1 blocking mutants
    (
        "M4C_A1_core_invisible_provider_throws",
        DIRECTORY,
        "        if(!allRecords.isEmpty()&&records.isEmpty()){\n"
        "            view.requireSnapshotCurrent();\n"
        "            if(!rejectHiddenOwner)return null;\n"
        "            selected=allRecords.get(0);\n"
        '            if(!view.visible(selected.info.packageName))throw new SecurityException("Android provider owner is not visible");\n'
        "        }",
        "        if(!allRecords.isEmpty()&&records.isEmpty()){\n"
        "            view.requireSnapshotCurrent();\n"
        "            if(false)return null;\n"
        "            selected=allRecords.get(0);\n"
        '            if(!view.visible(selected.info.packageName))throw new SecurityException("Android provider owner is not visible");\n'
        "        }",
    ),
    (
        "M4C_A3_core_foreign_getPackageUid_throws",
        ADAPTER,
        "            if (route.admitted() && route.d2()\n"
        "                    && !GmsPackageQueries.isBoundOwnPackage(packageName)\n"
        "                    && !packageName.equals(adapter.core.GmsM403Runtime.preparedPackageName())) {\n"
        "                ApplicationInfo foreignApp = getApplicationInfo(packageName, flags, userId, route);\n"
        "                return foreignApp == null ? android.os.Process.INVALID_UID : foreignApp.uid;\n"
        "            }",
        "            // mutant: fall through to self-only d2InstalledIdentity for core caller foreign package",
    ),
    (
        "M4C_A4_inflight_intent_no_post_filter",
        ADAPTER,
        "        PackageReadRoute post = packageReadRoute();\n"
        "        if (!post.visibility()) return post;\n"
        "        post = post.forUser(targetUser);\n"
        "        if (list == null || list.isEmpty()) return post;\n"
        "        PackageReadRoute bound = post;\n"
        "        List<String> cand = new ArrayList<>(list.size());\n"
        "        for (ResolveInfo ri : list) {\n"
        "            android.content.pm.ComponentInfo ci = resolveComponentInfo(ri);\n"
        "            if (ci != null) cand.add(ci.packageName);\n"
        "        }\n"
        "        java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, bound, hasRemotePmScope());\n"
        "        list.removeIf(ri -> {\n"
        "            android.content.pm.ComponentInfo ci = resolveComponentInfo(ri);\n"
        "            if (ci == null || (batch != null ? !batch.contains(ci.packageName) : !safeM403Visible(ci.packageName, bound))) return true;\n"
        "            if (((bound.d2() && !initialRoute.d2()) || (bound.visibility() && !initialRoute.visibility()))\n"
        "                    && ci.applicationInfo != null) {\n"
        "                if (ri.activityInfo != null) ci = ri.activityInfo = new ActivityInfo(ri.activityInfo);\n"
        "                else if (ri.serviceInfo != null) ci = ri.serviceInfo = new ServiceInfo(ri.serviceInfo);\n"
        "                else if (ri.providerInfo != null) ci = ri.providerInfo = new ProviderInfo(ri.providerInfo);\n"
        "                ci.applicationInfo = redactApplicationDataDirs(ci.applicationInfo, bound);\n"
        "            }\n"
        "            return false;\n"
        "        });\n"
        "        return bound;",
        "        return initialRoute;",
    ),
    (
        "M4C_A4_inflight_provider_no_post_filter",
        ADAPTER,
        "        if (pi == null) return null;\n"
        "        PackageReadRoute post = packageReadRoute();\n"
        "        if (!post.visibility()) return pi;\n"
        "        post = post.forUser(targetUser);\n"
        "        if (!safeM403Visible(pi.packageName, post)) return null;",
        "        if (pi == null) return null;\n"
        "        PackageReadRoute post = initialRoute;",
    ),
    (
        "M4C_A4_inflight_qcp_no_post_filter",
        ADAPTER,
        "        if (list == null || list.isEmpty()) return;\n"
        "        PackageReadRoute post = packageReadRoute();\n"
        "        if (!post.visibility()) return;\n"
        "        post = post.forUser(targetUser);\n"
        "        PackageReadRoute bound = post;\n"
        "        List<String> cand = new ArrayList<>(list.size());\n"
        "        for (android.content.pm.ProviderInfo pi : list) {\n"
        "            if (pi != null) cand.add(pi.packageName);\n"
        "        }\n"
        "        java.util.Set<String> batch = GmsPackageQueries.batchVisibleLocalCore(cand, bound, hasRemotePmScope());\n"
        "        for (int i = list.size() - 1; i >= 0; i--) {\n"
        "            android.content.pm.ProviderInfo pi = list.get(i);\n"
        "            if (pi == null || (batch != null ? !batch.contains(pi.packageName) : !safeM403Visible(pi.packageName, bound))) {",
        "        if (true) return;\n"
        "        PackageReadRoute bound = initialRoute;\n"
        "        for (int i = list.size() - 1; i >= 0; i--) {\n"
        "            android.content.pm.ProviderInfo pi = list.get(i);\n"
        "            if (pi == null || !safeM403Visible(pi.packageName, bound)) {",
    ),
    (
        "M4C_A4_inflight_uid_no_post_filter",
        ADAPTER,
        "        if (uid != android.os.Process.INVALID_UID) {\n"
        "            PackageReadRoute post = packageReadRoute();\n"
        "            if (post.visibility() && !m403Visible(packageName, post.forUser(targetUser))) {\n"
        "                return android.os.Process.INVALID_UID;\n"
        "            }\n"
        "        }",
        "        // mutant: skip post-read visibility check in getPackageUid",
    ),
    (
        "M4C_A5_off_implicit_self_lookup",
        RESOLVER,
        "        if (route.d2() && route.visibility()) {\n"
        "            String selfPkg = PackageManagerAdapter.currentSelfPackageName();",
        "        if (true) {\n"
        "            String selfPkg = PackageManagerAdapter.currentSelfPackageName();",
    ),
    (
        "M4C_A5_off_sorts_services",
        RESOLVER,
        "                for (PackageParser.Service s : pkg.services) {\n"
        "                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);\n"
        "                }\n"
        "            }\n"
        "            if (route.d2()) {\n"
        "                out.sort((a, b) -> {",
        "                for (PackageParser.Service s : pkg.services) {\n"
        "                    collectComponentMatch(out, s.intents, null, s, null, intent, resolvedType, flags, route);\n"
        "                }\n"
        "            }\n"
        "            if (true) {\n"
        "                out.sort((a, b) -> {",
    ),
    (
        "M4C_A5_off_user_gate_services",
        ADAPTER,
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {',
        '        if (!sUsers.admitResolve(arg3, "query intent services")) {',
    ),
    (
        "M4C_A5_off_user_gate_receivers",
        ADAPTER,
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent receivers")) {',
        '        if (!sUsers.admitResolve(arg3, "query intent receivers")) {',
    ),
    (
        "M4C_A5_off_user_gate_providers",
        ADAPTER,
        "        if (rawRoute.d2()) {\n"
        "            if (!sUsers.exists(arg3)) {",
        "        if (true) {\n"
        "            if (!sUsers.exists(arg3)) {",
    ),
    (
        "M4C_A6_services_drops_target_user",
        ADAPTER,
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {\n'
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }\n"
        "        int targetUser = sUsers.canonicalUserId(arg3);\n"
        "        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())\n"
        "                ? rawRoute.forUser(targetUser) : rawRoute;",
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {\n'
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }\n"
        "        int targetUser = sUsers.canonicalUserId(arg3);\n"
        "        PackageReadRoute route = rawRoute;",
    ),
    (
        "M4C_A6_resolve_provider_drops_target_user",
        ADAPTER,
        '        if (!sUsers.admitResolve(arg2, "resolveContentProvider")) return null;\n'
        "        PackageReadRoute route = packageReadRoute();\n"
        "        int targetUser = sUsers.canonicalUserId(arg2);\n"
        "        if (route.visibility() || route.d2() || route.content()) {\n"
        "            route = route.forUser(targetUser);\n"
        "        }",
        '        if (!sUsers.admitResolve(arg2, "resolveContentProvider")) return null;\n'
        "        PackageReadRoute route = packageReadRoute();\n"
        "        int targetUser = sUsers.canonicalUserId(arg2);",
    ),
    (
        "M4C_A6_view_visible_ignores_target_user",
        QUERIES,
        "        boolean visible(String name) {\n"
        "            if(name==null||name.isEmpty())return false;\n"
        "            if(targetUser!=user)return false;",
        "        boolean visible(String name) {\n"
        "            if(name==null||name.isEmpty())return false;",
    ),
    (
        "M4C_A6_directory_ignores_target_user",
        DIRECTORY,
        "        GmsPackageQueries.View view=new GmsPackageQueries.View(null, route.m403(), route.d2(), route.targetUser());",
        "        GmsPackageQueries.View view=new GmsPackageQueries.View(null, route.m403(), route.d2());",
    ),
    (
        "M4C_B1_sync_logs_under_lock",
        RESOLVER,
        "                sLastVisibilityRoute = state;\n"
        "            }\n"
        "        }\n"
        "        if (invalidatedCount >= 0) {\n"
        '            AdapterLog.i(TAG, "[RESOLVE] invalidated all (" + invalidatedCount + " entries)");\n'
        "        }",
        "                if (invalidatedCount >= 0) {\n"
        '                    AdapterLog.i(TAG, "[RESOLVE] invalidated all (" + invalidatedCount + " entries)");\n'
        "                }\n"
        "                sLastVisibilityRoute = state;\n"
        "            }\n"
        "        }",
    ),
    (
        "M4C_R2_foreign_flags0_shared_alias",
        RESOLVER,
        "        if (foreignCore || route.d2() || route.visibility()) {\n"
        "            if (act != null) ci = ri.activityInfo = new ActivityInfo((ActivityInfo) ci);\n"
        "            else if (svc != null) ci = ri.serviceInfo = new ServiceInfo((ServiceInfo) ci);\n"
        "            else ci = ri.providerInfo = new ProviderInfo((ProviderInfo) ci);\n"
        "            ci.applicationInfo = new ApplicationInfo(ci.applicationInfo);\n"
        "        }",
        "        // mutant: share cached ComponentInfo/ApplicationInfo across flags-0 foreign queries",
    ),
    (
        "M4C_R2_targets_resolvable_vis_flip",
        ADAPTER,
        "            if (targetResolvable) {\n"
        "                out = parsed == null ? new ArrayList<>() : parsed;\n"
        "                fromManifest = true;\n"
        "            }",
        "            if (targetResolvable) {\n"
        "                return new ParceledListSlice<>(parsed == null ? new ArrayList<>() : parsed);\n"
        "            }",
    ),
    (
        "M4C_R2_build_resolve_info_system_only",
        RESOLVER,
        "            if (route.d2() && (flags & PackageManager.MATCH_SYSTEM_ONLY) != 0\n"
        "                    && (ci.applicationInfo == null\n"
        "                        || (ci.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) == 0)) {\n"
        "                return null;\n"
        "            }",
        "            // mutant: ignore MATCH_SYSTEM_ONLY in buildResolveInfo",
    ),
    (
        "M4C_R2_content0_system_only",
        RESOLVER,
        "                                if ((flags & PackageManager.MATCH_SYSTEM_ONLY) != 0\n"
        "                                        && (pi.applicationInfo == null\n"
        "                                            || (pi.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) == 0)) {\n"
        "                                    return null;\n"
        "                                }",
        "                                // mutant: ignore MATCH_SYSTEM_ONLY in content=0 resolveContentProvider",
    ),
    (
        "M4C_R2_foreign_incomplete_split_required",
        RESOLVER,
        "            File codeFile = new File(identity.codePath);\n"
        '            File baseFile = codeFile.isDirectory() ? new File(codeFile, "base.apk") : codeFile;\n'
        '            if (beforeCluster.stream().noneMatch(member -> member.name().startsWith("split_"))\n'
        '                    && "base.apk".equals(baseFile.getName())) {\n'
        "                var lite = android.content.pm.parsing.ApkLiteParseUtils.parseApkLite(\n"
        "                        ParseTypeImpl.forParsingWithoutPlatformCompat(), baseFile, 0);\n"
        "                if (lite.isError() || lite.getResult() == null || lite.getResult().isSplitRequired()) {\n"
        "                    return null;\n"
        "                }\n"
        "            }",
        "            // mutant: allow incomplete split-required base.apk in parseAdmittedForeignCandidate",
    ),
    (
        "M4C_R2_get_name_for_uid_single_shared",
        ADAPTER,
        "            boolean sharedUid = pkgs.length > 1;\n"
        "            if (!sharedUid && GmsPackageQueries.isCorePackage(GmsM403Runtime.preparedPackageName())) {\n"
        "                String[] raw = foreignPackagesForUid(arg0);\n"
        "                sharedUid = raw != null && raw.length > 1;\n"
        "            }\n"
        "            if (sharedUid) {\n"
        "                for (String p : pkgs) {\n"
        "                    String sharedUser = AndroidPackageResolver.sharedUserIdForPackage(p, route);\n"
        "                    if (sharedUser != null && !sharedUser.isEmpty()) {\n"
        '                        return sharedUser + ":" + (arg0 % 200000);\n'
        "                    }\n"
        "                }\n"
        '                logStub("getNameForUid", "uid=" + arg0 + " shared user name unknown");\n'
        "                return null;\n"
        "            }",
        "            boolean sharedUid = pkgs.length > 1;\n"
        "            if (sharedUid) {\n"
        "                for (String p : pkgs) {\n"
        "                    String sharedUser = AndroidPackageResolver.sharedUserIdForPackage(p, route);\n"
        "                    if (sharedUser != null && !sharedUser.isEmpty()) {\n"
        '                        return sharedUser + ":" + (arg0 % 200000);\n'
        "                    }\n"
        "                }\n"
        '                logStub("getNameForUid", "uid=" + arg0 + " shared user name unknown");\n'
        "                return null;\n"
        "            }",
    ),
    (
        "M4C_R2_vis_flip_redacts_paths",
        ADAPTER,
        "            if (((bound.d2() && !initialRoute.d2()) || (bound.visibility() && !initialRoute.visibility()))\n"
        "                    && ci.applicationInfo != null) {\n"
        "                if (ri.activityInfo != null) ci = ri.activityInfo = new ActivityInfo(ri.activityInfo);\n"
        "                else if (ri.serviceInfo != null) ci = ri.serviceInfo = new ServiceInfo(ri.serviceInfo);\n"
        "                else if (ri.providerInfo != null) ci = ri.providerInfo = new ProviderInfo(ri.providerInfo);\n"
        "                ci.applicationInfo = redactApplicationDataDirs(ci.applicationInfo, bound);\n"
        "            }",
        "            if (bound.d2() && !initialRoute.d2() && ci.applicationInfo != null) {\n"
        "                ci.applicationInfo = redactApplicationDataDirs(ci.applicationInfo, bound);\n"
        "            }",
    ),
    # Codex R2 -> R3 -> R4 prescribed closure mutants (A1, A4, A5 x2, A6 x2, R-1 x2, R-2)
    (
        "M4C_R3_a1_filter_visible_before_collision",
        DIRECTORY,
        "        List<Resolved> records=new ArrayList<>();\n"
        "        for(Resolved r:allRecords){\n"
        "            if(view.visible(r.info.packageName))records.add(r);\n"
        "        }\n"
        "        if(!allRecords.isEmpty()&&records.isEmpty()){\n"
        "            view.requireSnapshotCurrent();\n"
        "            if(!rejectHiddenOwner)return null;\n"
        "            selected=allRecords.get(0);\n"
        '            if(!view.visible(selected.info.packageName))throw new SecurityException("Android provider owner is not visible");\n'
        "        }",
        "        List<Resolved> records=allRecords;",
    ),
    (
        "M4C_R3_a4_targets_false_vis_flip",
        ADAPTER,
        "            } else if (explicitTarget != null && parsed != null && !parsed.isEmpty()) {\n"
        "                out = new ArrayList<>();\n"
        "            }",
        "            } else if (explicitTarget != null && parsed != null && !parsed.isEmpty()) {\n"
        "                return new ParceledListSlice<>(parsed);\n"
        "            }",
    ),
    (
        "M4C_R4_a4_early_return_parsed_nonempty",
        ADAPTER,
        "            } else if (parsed != null && !parsed.isEmpty()) {\n"
        '                AdapterLog.d(TAG, "[BRIDGED-manifest] queryIntentActivities -> " + parsed.size());\n'
        "                out = parsed;\n"
        "                fromManifest = true;\n"
        "            }",
        "            } else if (parsed != null && !parsed.isEmpty()) {\n"
        '                AdapterLog.d(TAG, "[BRIDGED-manifest] queryIntentActivities -> " + parsed.size());\n'
        "                return new ParceledListSlice<>(parsed);\n"
        "            }",
    ),
    (
        "M4C_R4_a4_finish_skips_targets_recheck",
        ADAPTER,
        "            if (fromManifest && !list.isEmpty() && post != null && post.visibility()\n"
        "                    && !initialRoute.visibility() && explicitTarget != null\n"
        "                    && !AndroidPackageResolver.targetsResolvable(intent, post)) {\n"
        "                list.clear();\n"
        "            }",
        "            // mutant: skip manifest targetsResolvable recheck in finishQueryIntentActivities",
    ),
    (
        "M4C_R3_a5_cold_webview_uid_off",
        RESOLVER,
        "        if (route.d2()) {\n"
        "            String webviewPkg = adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE;",
        "        if (true) {\n"
        "            String webviewPkg = adapter.webview.PreinstalledApkInfoBuilder.PROVIDER_PACKAGE;",
    ),
    (
        "M4C_R3_a5_off_preserves_device_paths",
        RESOLVER,
        "                    if (visibility) {\n"
        "                        List<String> preserved = new ArrayList<>();",
        "                    if (true) {\n"
        "                        List<String> preserved = new ArrayList<>();",
    ),
    (
        "M4C_R4_a5_off_clears_shared_cache",
        RESOLVER,
        "                        // Switching OFF preserves shared parse/path/device caches (matching main);\n"
        "                        // only clear D2/visibility-specific flip tracking.\n"
        "                        sWarmPackagesBeforeFlip.clear();",
        "                        sParsed.clear();\n"
        "                        sApkPathByPkg.clear();\n"
        "                        sKnownClusters.clear();\n"
        "                        sWarmPackagesBeforeFlip.clear();",
    ),
    (
        "M4C_R4_r1_find_declared_no_copy",
        RESOLVER,
        "                        ProviderInfo pi = PackageParser.generateProviderInfo(p, f,\n"
        "                                FrameworkPackageUserState.DEFAULT, 0);\n"
        "                        if (pi != null) {\n"
        "                            pi = new ProviderInfo(pi);\n"
        "                            if (pi.applicationInfo != null) {\n"
        "                                pi.applicationInfo = new ApplicationInfo(pi.applicationInfo);\n"
        "                            }\n"
        "                        }\n"
        "                        normalize(pi, route);",
        "                        ProviderInfo pi = PackageParser.generateProviderInfo(p, f,\n"
        "                                FrameworkPackageUserState.DEFAULT, 0);\n"
        "                        normalize(pi, route);",
    ),
    (
        "M4C_R3_a6_d2_vis0_service_user",
        ADAPTER,
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {\n'
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }\n"
        "        int targetUser = sUsers.canonicalUserId(arg3);\n"
        "        PackageReadRoute route = (rawRoute.visibility() || rawRoute.d2())\n"
        "                ? rawRoute.forUser(targetUser) : rawRoute;",
        '        if (rawRoute.d2() && !sUsers.admitResolve(arg3, "query intent services")) {\n'
        "            return new ParceledListSlice<>(new ArrayList<ResolveInfo>());\n"
        "        }\n"
        "        int targetUser = sUsers.canonicalUserId(arg3);\n"
        "        PackageReadRoute route = rawRoute.visibility() ? rawRoute.forUser(targetUser) : rawRoute;",
    ),
    (
        "M4C_R3_a6_d2_vis0_provider_user",
        ADAPTER,
        '        if (!sUsers.admitResolve(arg2, "resolveContentProvider")) return null;\n'
        "        PackageReadRoute route = packageReadRoute();\n"
        "        int targetUser = sUsers.canonicalUserId(arg2);\n"
        "        if (route.visibility() || route.d2() || route.content()) {\n"
        "            route = route.forUser(targetUser);\n"
        "        }",
        '        if (!sUsers.admitResolve(arg2, "resolveContentProvider")) return null;\n'
        "        PackageReadRoute route = packageReadRoute();\n"
        "        int targetUser = sUsers.canonicalUserId(arg2);\n"
        "        if (route.visibility()) {\n"
        "            route = route.forUser(targetUser);\n"
        "        }",
    ),
    (
        "M4C_R3_r1_flags0_nonforeign_copy",
        RESOLVER,
        "        if (foreignCore || route.d2() || route.visibility()) {\n"
        "            if (act != null) ci = ri.activityInfo = new ActivityInfo((ActivityInfo) ci);\n"
        "            else if (svc != null) ci = ri.serviceInfo = new ServiceInfo((ServiceInfo) ci);\n"
        "            else ci = ri.providerInfo = new ProviderInfo((ProviderInfo) ci);\n"
        "            ci.applicationInfo = new ApplicationInfo(ci.applicationInfo);\n"
        "        }",
        "        if (foreignCore) {\n"
        "            if (act != null) ci = ri.activityInfo = new ActivityInfo((ActivityInfo) ci);\n"
        "            else if (svc != null) ci = ri.serviceInfo = new ServiceInfo((ServiceInfo) ci);\n"
        "            else ci = ri.providerInfo = new ProviderInfo((ProviderInfo) ci);\n"
        "            ci.applicationInfo = new ApplicationInfo(ci.applicationInfo);\n"
        "        }",
    ),
    (
        "M4C_R3_r2_atomic_owner_enabled",
        DIRECTORY,
        "            }else if(catalogueBacked){\n"
        "                GmsBmsCatalogue.Entry current=GmsBmsCatalogue.current(m403Enabled).get(identity.packageName);\n"
        '                if(current==null||(requireEnabled&&!current.enabled))throw new SecurityException("Provider owner disabled/unproven");\n'
        "                identity.requireSame(current.identity);\n"
        "            }",
        "            }else if(catalogueBacked){\n"
        "                GmsBmsCatalogue.Entry current=GmsBmsCatalogue.current(m403Enabled).get(identity.packageName);\n"
        '                if(current==null)throw new SecurityException("Provider owner unproven");\n'
        "                identity.requireSame(current.identity);\n"
        "                if(requireEnabled){\n"
        "                    GmsBmsCatalogue.Entry enabledCheck=GmsBmsCatalogue.current(m403Enabled).get(identity.packageName);\n"
        '                    if(enabledCheck==null||!enabledCheck.enabled)throw new SecurityException("Provider owner disabled/unproven");\n'
        "                }\n"
        "            }",
    ),
]


def extract_method(src: str, sig: str) -> str:
    idx = src.find(sig)
    if idx < 0:
        raise ValueError(f"signature not found: {sig}")
    start = src.rfind("\n", 0, idx)
    start = 0 if start < 0 else start + 1
    brace = src.find("{", idx)
    if brace < 0:
        raise ValueError(f"opening brace not found: {sig}")
    depth = 0
    in_str = False
    in_chr = False
    in_line_comment = False
    in_block_comment = False
    i = brace
    n = len(src)
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_str:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_str = False
        elif in_chr:
            if ch == "\\":
                i += 1
            elif ch == "'":
                in_chr = False
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch == '"':
                in_str = True
            elif ch == "'":
                in_chr = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[start : i + 1]
        i += 1
    raise ValueError(f"unbalanced braces for: {sig}")


def build_pma_harness(pma_src: str) -> str:
    sigs = [
        "public Boolean isAndroidBundle(String packageName)",
        "private Boolean isAndroidBundle(String packageName, PackageReadRoute route)",
        "public ApplicationInfo getApplicationInfo(String packageName, long flags, int userId)",
        "private ApplicationInfo getApplicationInfo(String packageName, long flags, int userId, PackageReadRoute route)",
        "private ApplicationInfo getApplicationInfoRouted(String packageName, long flags, int userId, PackageReadRoute route)",
        "private static boolean localOrdinaryQuery(PackageReadRoute route)",
        "private static ApplicationInfo boundApplicationInfo(String packageName, long flags)",
        "private static ApplicationInfo redactApplicationDataDirs(ApplicationInfo info, PackageReadRoute route)",
        "static ApplicationInfo redactApplicationInfoForRoute(ApplicationInfo info, PackageReadRoute route)",
        "private static ApplicationInfo redactForeignApplicationDataDirs(ApplicationInfo info, int callerUid, boolean d2, boolean m403)",
        "private ApplicationInfo applicationInfoFor(String packageName, long flags, PackageReadRoute route)",
        "static PackageReadRoute packageReadRoute()",
        "static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, PackageReadRoute route)",
        "public ResolveInfo resolveIntent(Intent intent, String resolvedType, long flags, int userId)",
        "public ParceledListSlice<ResolveInfo> queryIntentActivities(Intent intent, String resolvedType,",
        "private static ParceledListSlice<ResolveInfo> finishQueryIntentActivities(",
        "public int getPackageUid(String packageName, long flags, int userId)",
        "public java.lang.String[] getPackagesForUid(int arg0)",
        "static D2Installation d2DiscoverInstallation(String packageName)",
        "private static String[] visiblePackagesForUid(int uid, PackageReadRoute route)",
        "private static boolean isVisibleGmsSharedUid(int uid, String[] visiblePkgs)",
        "private static String[] foreignPackagesForUid(int uid)",
        "public java.lang.String getNameForUid(int arg0)",
        "private static boolean isGmsUidPackage(String name)",
        "private static String[] gmsPackagesForUid(int uid)",
        "public android.content.pm.ParceledListSlice queryIntentReceivers(",
        "public android.content.pm.ResolveInfo resolveService(",
        "public android.content.pm.ParceledListSlice queryIntentServices(",
        "public android.content.pm.ParceledListSlice queryIntentContentProviders(",
        "public android.content.pm.ProviderInfo resolveContentProvider(",
        "private static android.content.pm.ProviderInfo applyProviderFlags(",
        "public android.content.pm.ParceledListSlice queryContentProviders(",
        "private static boolean hasRemotePmScope()",
        "static String currentSelfPackageName()",
        "static boolean isM403Visible(String packageName, PackageReadRoute route)",
        "static boolean isCrossUserQuery(PackageReadRoute route)",
        "private static boolean safeM403Visible(String packageName, PackageReadRoute route)",
        "private static android.content.pm.ComponentInfo resolveComponentInfo(ResolveInfo ri)",
        "private static PackageReadRoute filterResolveInfosPost(List<ResolveInfo> list, int targetUser,",
        "private static android.content.pm.ProviderInfo filterProviderInfoPost(",
        "private static void filterProviderInfosPost(List<android.content.pm.ProviderInfo> list,",
        "private static boolean m403Visible(String packageName, PackageReadRoute route)",
    ]
    methods = "\n\n".join(extract_method(pma_src, s) for s in sigs)
    return (
        "package adapter.packagemanager;\n"
        "import adapter.activity.IntentWantConverter;\n"
        "import adapter.activity.D2OperationPermission;\n"
        "import adapter.core.AdapterLog;\n"
        "import adapter.core.GmsM403Flags;\n"
        "import adapter.core.GmsM403Runtime;\n"
        "import android.content.ComponentName;\n"
        "import android.content.Intent;\n"
        "import android.content.pm.*;\n"
        "import android.os.Binder;\n"
        "import android.os.Process;\n"
        "import android.os.RemoteException;\n"
        "import android.os.UserHandle;\n"
        "import java.util.*;\n"
        "public class PackageManagerAdapter {\n"
        '    private static final String TAG = "PackageManagerAdapter";\n'
        '    static final String GMS_PACKAGE = "com.google.android.gms";\n'
        '    static final String GSF_PACKAGE = "com.google.android.gsf";\n'
        '    static final String GMS_SHARED_USER = "com.google.uid.shared";\n'
        "    static boolean bmsAttestsSettingsAbsent() { return false; }\n"
        "    record PackageReadRoute(boolean admitted, boolean visibility, boolean content, boolean m403, boolean d2, int targetUser) {\n"
        "        static final int CALLER_USER = -10000;\n"
        "        PackageReadRoute(boolean a, boolean v, boolean c, boolean m, boolean d) { this(a, v, c, m, d, CALLER_USER); }\n"
        "        PackageReadRoute forUser(int u) { return new PackageReadRoute(admitted, visibility, content, m403, d2, u); }\n"
        "        boolean hasTargetUser() { return targetUser != CALLER_USER; }\n"
        "    }\n"
        "    record D2Installation(String bundle, int uid, int user, int token, String codePath, String fingerprint, long installTime, long updateTime, long version, List<String> uidMembers) {\n"
        "        D2Installation(String bundle, int uid, int user, long token, String codePath, String fingerprint, long installTime, long updateTime, long version) {\n"
        "            this(bundle, uid, user, (int) token, codePath, fingerprint, installTime, updateTime, version, Collections.emptyList());\n"
        "        }\n"
        "    }\n"
        "    public static final Map<String, D2Installation> d2Installations = new HashMap<>();\n"
        "    public static final Map<String, String> malformedD2DiscoveryJson = new HashMap<>();\n"
        "    public static final Map<String, BmsMinimalPackageRecord> admittedRecords = new HashMap<>();\n"
        "    public static final Map<String, Boolean> enabledFlags = new HashMap<>();\n"
        "    public static final Map<Integer, String[]> nativeGmsUidMap = new HashMap<>();\n"
        "    public static final Map<String, String> ohAppJsonMap = new HashMap<>();\n"
        "    public static final Map<String, String> ohAbilityJsonMap = new HashMap<>();\n"
        "    public static final Map<String, String> ohBundleJsonMap = new HashMap<>();\n"
        "    public static final Map<String, Integer> ohBundleUidMap = new HashMap<>();\n"
        "    public static final Set<String> throwOnAdmittedRead = new HashSet<>();\n"
        "    public static final Set<String> readFailOnAdmittedRead = new HashSet<>();\n"
        "    public static final Map<String, Integer> readFailAfterN = new HashMap<>();\n"
        "    public static final Set<String> throwOnSelfOnlyJson = new HashSet<>();\n"
        "    public static String catalogueJson = \"{}\";\n"
        "    public static int catalogueReads = 0;\n"
        "    public static int selfOnlyJsonReads = 0;\n"
        "    public static int d2DiscoveryReads = 0;\n"
        "    public static int ohAbilityQueries = 0;\n"
        "    public static int ohBundleQueries = 0;\n"
        "    public static Runnable onOhAbilityQueryHook = null;\n"
        "    public static Runnable onAdmittedReadHook = null;\n"
        "    public static boolean coreCallerAdmitted = false;\n"
        "    public static int vendUidFlipCountdown = 0;\n"
        "    public static final Set<Integer> knownUsers = new HashSet<>(Arrays.asList(0, 200, 300));\n"
        "    public static final Set<Integer> authorizedCrossUsers = new HashSet<>();\n"
        "    public static int crossUserPermChecks = 0;\n"
        "    public static final UserQueryPolicy sUsers = new UserQueryPolicy(\n"
        "        new UserQueryPolicy.Host() {\n"
        "            public int callingUid() { return Binder.getCallingUid(); }\n"
        "            public boolean userExists(int userId) { return knownUsers.contains(userId); }\n"
        "            public boolean hasPermission(String perm) { crossUserPermChecks++; return authorizedCrossUsers.contains(Binder.getCallingUid()); }\n"
        "        }\n"
        "    );\n"
        "    public static final class ScopedD2Peer {\n"
        "        public static final class PeerInstall {\n"
        "            private final String b; PeerInstall(String b){this.b=b;}\n"
        "            public String bundle(){return b;}\n"
        "        }\n"
        "        public final BmsInstallationIdentity identity;\n"
        "        public final PeerInstall installation;\n"
        "        ScopedD2Peer(BmsInstallationIdentity id) { identity = id; installation = new PeerInstall(id.packageName); }\n"
        "        static ScopedD2Peer capture(int user) {\n"
        "            String p = D2OperationPermission.authenticatedPackage();\n"
        "            if (p == null) return null;\n"
        "            GmsBmsCatalogue.Entry e = GmsBmsCatalogue.catalogue.get(p);\n"
        "            return e == null ? null : new ScopedD2Peer(e.identity);\n"
        "        }\n"
        "        boolean matchesCatalogue(GmsBmsCatalogue.Entry e) { return e != null && identity.equals(e.identity); }\n"
        "        boolean isCurrent() { return true; }\n"
        "    }\n"
        "    public static void reset() {\n"
        "        d2Installations.clear(); malformedD2DiscoveryJson.clear(); admittedRecords.clear(); enabledFlags.clear();\n"
        "        nativeGmsUidMap.clear(); ohAppJsonMap.clear(); ohAbilityJsonMap.clear();\n"
        "        ohBundleJsonMap.clear(); ohBundleUidMap.clear(); throwOnAdmittedRead.clear();\n"
        "        readFailOnAdmittedRead.clear(); readFailAfterN.clear();\n"
        "        throwOnSelfOnlyJson.clear(); catalogueJson = \"{}\";\n"
        "        catalogueReads = 0; selfOnlyJsonReads = 0; d2DiscoveryReads = 0; ohAbilityQueries = 0; ohBundleQueries = 0; onOhAbilityQueryHook = null; onAdmittedReadHook = null;\n"
        "        coreCallerAdmitted = false; sharedUserAllocatedUid = -1; vendUidFlipCountdown = 0;\n"
        "        knownUsers.clear(); knownUsers.add(0); knownUsers.add(200); knownUsers.add(300);\n"
        "        authorizedCrossUsers.clear(); crossUserPermChecks = 0; onNativeUidHook = null;\n"
        "    }\n"
        "    private static boolean noPackageName(String s) { return s == null || s.isEmpty(); }\n"
        "    private static boolean admittedPackageReadCaller() { return coreCallerAdmitted; }\n"
        "    private static String nativeGetD2Installation(int uid, String pkg) {\n"
        "        d2DiscoveryReads++;\n"
        "        if (malformedD2DiscoveryJson.containsKey(pkg)) return malformedD2DiscoveryJson.get(pkg);\n"
        "        D2Installation cur = d2Installations.get(pkg);\n"
        "        if (vendUidFlipCountdown > 0 && \"com.android.vending\".equals(pkg) && cur != null) {\n"
        "            vendUidFlipCountdown--;\n"
        "            if (vendUidFlipCountdown == 0) {\n"
        "                d2Installations.put(pkg, new D2Installation(cur.bundle(), cur.uid() + 1, cur.user(), cur.token(), cur.codePath(), cur.fingerprint(), cur.installTime(), cur.updateTime() + 1, cur.version()));\n"
        "            }\n"
        "        }\n"
        "        if (cur == null) return null;\n"
        "        try {\n"
        "            org.json.JSONObject o = new org.json.JSONObject();\n"
        "            o.put(\"bundle\", cur.bundle()); o.put(\"uid\", cur.uid()); o.put(\"user\", cur.user());\n"
        "            o.put(\"token\", (long) cur.token()); o.put(\"path\", cur.codePath());\n"
        "            o.put(\"fingerprint\", cur.fingerprint()); o.put(\"installTime\", cur.installTime());\n"
        "            o.put(\"updateTime\", cur.updateTime()); o.put(\"version\", cur.version());\n"
        "            o.put(\"members\", new org.json.JSONArray(cur.uidMembers()));\n"
        "            return o.toString();\n"
        "        } catch (org.json.JSONException impossible) { throw new AssertionError(impossible); }\n"
        "    }\n"
        "    private static BmsMinimalPackageRecord readAdmittedPackageMinimalRecord(String packageName, boolean enabled) {\n"
        "        if (onAdmittedReadHook != null) onAdmittedReadHook.run();\n"
        "        if (!enabled) throw new IllegalStateException(\"admitted read disabled\");\n"
        "        if (throwOnAdmittedRead.contains(packageName)) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.DENIED);\n"
        "        if (readFailOnAdmittedRead.contains(packageName)) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.READ_FAILED);\n"
        "        Integer rem = readFailAfterN.get(packageName);\n"
        "        if (rem != null) {\n"
        "            if (rem <= 0) return BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.READ_FAILED);\n"
        "            readFailAfterN.put(packageName, rem - 1);\n"
        "        }\n"
        "        BmsMinimalPackageRecord r = admittedRecords.get(packageName);\n"
        "        return r != null ? r : BmsMinimalPackageRecord.failed(BmsMinimalPackageRecord.Status.ABSENT);\n"
        "    }\n"
        "    static String gmsBundleCatalogue(String selfPackage) {\n"
        "        catalogueReads++;\n"
        "        return catalogueJson;\n"
        "    }\n"
        "    static String gmsBundleCatalogue() { return gmsBundleCatalogue(GmsM403Runtime.preparedPackageName()); }\n"
        "    static BmsInstallationIdentity d2InstalledIdentity(String pkg) {\n"
        "        String self = GmsM403Runtime.preparedPackageName();\n"
        "        if (self != null && !self.equals(pkg)) throw new SecurityException(\"UNSUPPORTED_FOREIGN_SINGLE_PACKAGE_METADATA: \" + pkg);\n"
        "        D2Installation d = d2Installations.get(pkg);\n"
        "        if (d == null) throw new SecurityException(\"no d2 identity for \" + pkg);\n"
        "        return new BmsInstallationIdentity(d.bundle(), d.uid(), d.installTime(), d.updateTime(), d.codePath(), d.fingerprint());\n"
        "    }\n"
        "    public static boolean gmsInstallationEnabled(String pkg) {\n"
        "        Boolean b = enabledFlags.get(pkg);\n"
        "        return b != null && b;\n"
        "    }\n"
        "    static String ohApplicationInfoJson(String packageName, PackageReadRoute route) {\n"
        "        if (route.admitted() && !(route.m403() && packageName.equals(GmsM403Runtime.preparedPackageName()))) {\n"
        "            return readAdmittedPackageMinimalRecord(packageName, route).applicationInfoJson();\n"
        "        }\n"
        "        selfOnlyJsonReads++;\n"
        "        if (route.m403() && throwOnSelfOnlyJson.contains(packageName)) {\n"
        "            throw new SecurityException(\"self-only gmsCommittedBundleInfo rejected foreign: \" + packageName);\n"
        "        }\n"
        "        return ohAppJsonMap.get(packageName);\n"
        "    }\n"
        "    static String ordinaryApplicationInfoJson(String packageName, PackageReadRoute route) {\n"
        "        return ohApplicationInfoJson(packageName, route);\n"
        "    }\n"
        "    static String gmsCommittedBundleInfo(String packageName) {\n"
        "        D2Installation d = d2Installations.get(packageName);\n"
        "        if (d == null) throw new SecurityException(\"no committed bundle for \" + packageName);\n"
        "        boolean en = gmsInstallationEnabled(packageName);\n"
        "        return \"{\\\"versionCode\\\":\" + d.version() + \",\\\"applicationInfo\\\":{\\\"enabled\\\":\" + en + \",\\\"bundleType\\\":10}}\";\n"
        "    }\n"
        "    public static Runnable onNativeUidHook = null;\n"
        "    private static ActivityInfo getActivityInfo(ComponentName c, long flags, int userId, PackageReadRoute route) {\n"
        "        return null;\n"
        "    }\n"
        "    private static String nativeGetApplicationInfo(String pkg, int flags) {\n"
        "        return ohAppJsonMap.get(pkg);\n"
        "    }\n"
        "    private static void logPartial(String m, String d) {}\n"
        "    private static String buildWantJson(adapter.activity.IntentWantConverter.WantParams w) {\n"
        "        return w.bundleName != null ? w.bundleName : (w.action != null ? w.action : \"\");\n"
        "    }\n"
        "    private static String nativeQueryAbilityInfos(String wantJson, int flags) {\n"
        "        ohAbilityQueries++;\n"
        "        if (onOhAbilityQueryHook != null) { Runnable h = onOhAbilityQueryHook; onOhAbilityQueryHook = null; h.run(); }\n"
        "        return ohAbilityJsonMap.get(wantJson);\n"
        "    }\n"
        "    private static boolean hasValidFilter(Intent i) { return i != null; }\n"
        "    private static String nativeGetBundleInfo(String pkg, int flags) {\n"
        "        ohBundleQueries++;\n"
        "        return ohBundleJsonMap.get(pkg);\n"
        "    }\n"
        "    private static String nativeGetAllBundleInfos(int flags) {\n"
        "        StringBuilder sb = new StringBuilder(\"[\");\n"
        "        boolean first = true;\n"
        "        for (Map.Entry<String, Integer> e : ohBundleUidMap.entrySet()) {\n"
        "            if (!first) sb.append(',');\n"
        "            first = false;\n"
        "            sb.append(\"{\\\"name\\\":\\\"\").append(e.getKey()).append(\"\\\",\\\"uid\\\":\").append(e.getValue()).append('}');\n"
        "        }\n"
        "        sb.append(']');\n"
        "        return sb.toString();\n"
        "    }\n"
        "    private static String nativeGetGmsPackagesForUid(int uid) {\n"
        "        String[] arr = nativeGmsUidMap.get(uid);\n"
        "        if (arr == null) return null;\n"
        "        StringBuilder sb = new StringBuilder(\"[\");\n"
        "        for (int i = 0; i < arr.length; i++) { if (i > 0) sb.append(','); sb.append('\"').append(arr[i]).append('\"'); }\n"
        "        sb.append(']');\n"
        "        return sb.toString();\n"
        "    }\n"
        "    private static String selfPackageName() {\n"
        "        String p = GmsM403Runtime.preparedPackageName();\n"
        "        return p != null ? p : android.app.ActivityThread.currentPackageName();\n"
        "    }\n"
        "    private static String packageNameForUid(int uid) {\n"
        "        if (uid == Process.myUid()) return selfPackageName();\n"
        "        return AndroidPackageResolver.packageNameForUid(uid);\n"
        "    }\n"
        "    public static int sharedUserAllocatedUid = -1;\n"
        "    private static int gmsSharedUid(String name) { return -1; }\n"
        "    private static int nativeGetUidByBundleName(String name) {\n"
        "        if (onNativeUidHook != null) { Runnable h = onNativeUidHook; onNativeUidHook = null; h.run(); }\n"
        "        if ((\"@android:\" + GMS_SHARED_USER).equals(name)) return sharedUserAllocatedUid;\n"
        "        Integer u = ohBundleUidMap.get(name);\n"
        "        return u != null ? u : -1;\n"
        "    }\n"
        "    private static void logStub(String m, String d) {}\n"
        "    private static void logBridged(String m, String d) {}\n"
        "    private static int toOhFlags(long f) { return (int) f; }\n"
        + methods
        + "\n}\n"
    )


def build_resolver_harness(res_src: str) -> str:
    sigs = [
        "static void syncVisibilityRoute(boolean d2, boolean visibility)",
        "static void invalidate(String pkgName)",
        "static boolean isSystemPartition(String apk)",  # #626 Part 2: GmsPackageQueries.peerUid MATCH_SYSTEM_ONLY
        "private static String locateApk(String pkgName, PackageManagerAdapter.PackageReadRoute route)",
        "static boolean canResolve(String pkgName, PackageManagerAdapter.PackageReadRoute route)",
        "static boolean canResolveForFallback(String pkgName, PackageManagerAdapter.PackageReadRoute route)",
        "static boolean targetsResolvable(Intent intent, PackageManagerAdapter.PackageReadRoute route)",
        "static String targetPackage(Intent intent)",
        "private static PackageParser.Package getParsedPackage(String pkgName, PackageManagerAdapter.PackageReadRoute route)",
        "private static ForeignCandidate parseAdmittedForeignCandidate(",
        "private static boolean foreignSplitSnapshotCurrent(",
        "private static List<PackageParser.Package> implicitCandidates(PackageManagerAdapter.PackageReadRoute route)",
        "private static void findSplitsBesideBase(String baseApk, DevicePaths d)",
        "public static String packageNameForUid(int uid)",
        "static String packageNameForUid(int uid, PackageManagerAdapter.PackageReadRoute route)",
        "private static DevicePaths devicePathsFor(String pkgName, String apkPath,",
        "private static DevicePaths readDevicePaths(String pkgName, String apkPath,",
        "private static PackageParser.Package parsedForDevicePaths(",
        "static String sharedUserIdForPackage(String pkgName, PackageManagerAdapter.PackageReadRoute route)",
        "private static void applyDevicePaths(ApplicationInfo ai, PackageManagerAdapter.PackageReadRoute route)",
        "private static void normalize(android.content.pm.ComponentInfo ci, PackageManagerAdapter.PackageReadRoute route)",
        "static ProviderInfo resolveContentProvider(String authority, int flags,",
        "public static ProviderInfo findDeclaredProvider(String pkgName, String authority)",
        "static List<ProviderInfo> getProvidersForPackage(String pkgName, int flags,",
        "static List<ProviderInfo> getProvidersForProcess(String pkgName, String processName, int flags,",
        "private static List<PackageParser.Package> candidatePackages(Intent intent,",
        "static List<ResolveInfo> queryActivities(Intent intent, String resolvedType, long flags,",
        "static List<ResolveInfo> queryReceivers(Intent intent, String resolvedType, long flags,",
        "static List<ResolveInfo> queryServices(Intent intent, String resolvedType, long flags,",
        "static List<ResolveInfo> queryProviders(Intent intent, String resolvedType, long flags,",
        "private static <II extends IntentFilter> void collectComponentMatch(",
        "private static ResolveInfo buildResolveInfo(",
    ]
    methods = "\n\n".join(extract_method(res_src, s) for s in sigs)
    return (
        "package adapter.packagemanager;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.content.Intent;\n"
        "import android.content.IntentFilter;\n"
        "import android.content.pm.*;\n"
        "import android.content.pm.parsing.result.ParseTypeImpl;\n"
        "import java.io.File;\n"
        "import java.util.*;\n"
        "import java.util.concurrent.ConcurrentHashMap;\n"
        "import org.json.JSONObject;\n"
        "public final class AndroidPackageResolver {\n"
        '    private static final String TAG = "AndroidPackageResolver";\n'
        '    static final String PLATFORM_PACKAGE = "android";\n'
        '    static final String FRAMEWORK_RES = "/system/framework/framework-res.apk";\n'
        '    public static void applyNativeServiceFlag(ServiceInfo si) {}\n'
        '    static void invalidateAuxiliary(String pkgName) {}\n'
        "    static final class IsolatedSplitsFailure extends RuntimeException { IsolatedSplitsFailure(String m){super(m);} }\n"
        "    public static final class StaleProviderDeclaration extends IllegalStateException { private StaleProviderDeclaration(){super(\"stale\");} }\n"
        "    static final class ApkMemberStamp { final String s; ApkMemberStamp(String s){this.s=s;} String name(){return s;} @Override public boolean equals(Object o){return o instanceof ApkMemberStamp a && Objects.equals(s,a.s);} @Override public int hashCode(){return Objects.hashCode(s);} }\n"
        "    static final class DevicePaths {\n"
        "        int uid = -1; String dataDir, nativeLibraryDir, primaryCpuAbi;\n"
        "        String[] splitNames, splitPaths;\n"
        "        DevicePaths() {}\n"
        "        DevicePaths(int uid, String d){this.uid=uid;this.dataDir=d;this.nativeLibraryDir=d+\"/lib\";}\n"
        "    }\n"
        "    static final Object sParsePublicationLock = new Object();\n"
        "    static final ConcurrentHashMap<String, String> sApkPathByPkg = new ConcurrentHashMap<>();\n"
        "    static final ConcurrentHashMap<String, PackageParser.Package> sParsed = new ConcurrentHashMap<>();\n"
        "    static final Set<String> sParseFailed = ConcurrentHashMap.newKeySet();\n"
        "    static final Set<String> sCertsFailed = new HashSet<>();\n"
        "    static final ConcurrentHashMap<String, List<ApkMemberStamp>> sApkClusters = new ConcurrentHashMap<>();\n"
        "    static final Set<String> sKnownClusters = ConcurrentHashMap.newKeySet();\n"
        "    static final ConcurrentHashMap<String, DevicePaths> sDevicePaths = new ConcurrentHashMap<>();\n"
        "    static final Map<String, Long> sParsePackageEpochs = new HashMap<>();\n"
        "    static final Map<String, Long> sParsePathEpochs = new HashMap<>();\n"
        "    static long sParseEpoch = 0;\n"
        "    static int sAdmittedReadsInFlight = 0;\n"
        "    private record ForeignCandidate(PackageParser.Package pkg, BmsMinimalPackageRecord record, List<ApkMemberStamp> clusterStamp) {}\n"
        "    static volatile int sLastVisibilityRoute = -1;\n"
        "    static final Set<String> sWarmPackagesBeforeFlip = ConcurrentHashMap.newKeySet();\n"
        "    static final ThreadLocal<Map<PackageParser.Package, ForeignCandidate>> sForeignBeforeScope = new ThreadLocal<>();\n"
        "    static volatile Object sVerifiedPreinstalled = null;\n"
        "    public static final Map<String, PackageParser.Package> apkFixtures = new HashMap<>();\n"
        "    public static final Map<String, byte[]> apkSignerBytes = new HashMap<>();\n"
        "    public static final Map<String, String> legacyApkByPkg = new HashMap<>();\n"
        "    public static final Map<String, Integer> legacyUidByPkg = new HashMap<>();\n"
        "    public static Runnable onNormalizeHook = null;\n"
        "    public static Runnable onAfterParseHook = null;\n"
        "    public static Runnable onBeforeMatchHook = null;\n"
        "    public static void reset() {\n"
        "        synchronized (sParsePublicationLock) {\n"
        "            sApkPathByPkg.clear(); sParsed.clear(); sParseFailed.clear();\n"
        "            sApkClusters.clear(); sKnownClusters.clear(); sDevicePaths.clear();\n"
        "            sParsePackageEpochs.clear(); sParsePathEpochs.clear();\n"
        "            sParseEpoch = 0; sAdmittedReadsInFlight = 0; sLastVisibilityRoute = -1; sWarmPackagesBeforeFlip.clear();\n"
        "        }\n"
        "        apkFixtures.clear(); apkSignerBytes.clear(); legacyApkByPkg.clear(); legacyUidByPkg.clear(); verifiedPreinstalledPkgs.clear();\n"
        "        onNormalizeHook = null; onAfterParseHook = null; onBeforeMatchHook = null; lastApplyFreshSplits = false;\n"
        "    }\n"
        "    private static void invalidateIsolatedSplits(String pkgName) {}\n"
        "    private static String cachePath(String p) { return p; }\n"
        "    private static String platformApk() { return null; }\n"
        "    private static PackageParser.Package preinstalledPackage(String n) { return null; }\n"
        "    static final Set<String> verifiedPreinstalledPkgs = new HashSet<>();\n"
        "    static boolean verifiedPreinstalledApk(String n) { return verifiedPreinstalledPkgs.contains(n); }\n"
        "    static boolean isEnabledNow(ComponentInfo ci) { return ci != null && ci.enabled; }\n"
        "    private static boolean enabledFor(ComponentInfo ci, long flags) { return ci != null && ci.enabled; }\n"
        "    private static int adjustFlags(int f) { return f; }\n"
        "    private static boolean currentSplitSnapshot(PackageParser.Package p) {\n"
        "        return p != null && p.baseCodePath != null && p == sParsed.get(p.baseCodePath);\n"
        "    }\n"
        "    private static List<ApkMemberStamp> clusterStamps(String apkPath) { return Collections.emptyList(); }\n"
        "    private static List<ApkMemberStamp> admittedApkStamp(String codePath) {\n"
        "        File f = new File(codePath);\n"
        "        if (f.isDirectory()) {\n"
        "            File[] apks = f.listFiles((dir, name) -> name.endsWith(\".apk\"));\n"
        "            if (apks == null || apks.length == 0) throw new IllegalStateException(\"empty split dir\");\n"
        "            Arrays.sort(apks, Comparator.comparing(File::getName));\n"
        "            List<ApkMemberStamp> out = new ArrayList<>(apks.length);\n"
        "            for (File a : apks) out.add(new ApkMemberStamp(a.getName() + \":\" + a.length() + \":\" + a.lastModified()));\n"
        "            return out;\n"
        "        }\n"
        "        if (!f.isFile()) throw new IllegalStateException(\"missing apk \" + codePath);\n"
        "        return Collections.singletonList(new ApkMemberStamp(codePath + \":\" + f.length() + \":\" + f.lastModified()));\n"
        "    }\n"
        "    private static PackageParser.Package d2ReadManifest(String bundle, String path, long version, boolean verifySigning, String bmsFingerprint) {\n"
        "        return readManifest(bundle, path, version, verifySigning, false);\n"
        "    }\n"
        "    private static PackageParser.Package readManifest(String bundle, String path, long version, boolean verifySigning, boolean fullVersion) {\n"
        "        PackageParser.Package p = apkFixtures.get(path);\n"
        "        if (p == null || !bundle.equals(p.packageName)) return null;\n"
        "        byte[] sig = apkSignerBytes.get(path);\n"
        "        if (verifySigning && sig != null) {\n"
        "            p.mSigningDetails = new PackageParser.SigningDetails(new PackageParser.Signature[] { new PackageParser.Signature(sig) });\n"
        "        }\n"
        "        if (onAfterParseHook != null) { Runnable h = onAfterParseHook; onAfterParseHook = null; h.run(); }\n"
        "        return p;\n"
        "    }\n"
        "    private static String resolveBaseApkPath(String codePath, String pkgName) {\n"
        "        if (codePath == null || codePath.isEmpty()) return null;\n"
        "        return codePath.endsWith(\".apk\") ? codePath : new File(codePath, \"base.apk\").getPath();\n"
        "    }\n"
        "    private static String findApk(String pkgName, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        return legacyApkByPkg.get(pkgName);\n"
        "    }\n"
        "    private static PackageParser.Package parseApk(String apkPath) {\n"
        "        return parseApk(apkPath, false);\n"
        "    }\n"
        "    private static PackageParser.Package parseApk(String apkPath, boolean knownOnly) {\n"
        "        if (knownOnly && !sKnownClusters.contains(apkPath) && !sParsed.containsKey(apkPath)) return null;\n"
        "        PackageParser.Package p = apkFixtures.get(apkPath);\n"
        "        if (p != null) { sParsed.put(apkPath, p); sKnownClusters.add(apkPath); sApkClusters.put(apkPath, Collections.emptyList()); }\n"
        "        return p;\n"
        "    }\n"
        "    private static PackageParser.Package parseApk(String apkPath, boolean knownOnly, String expectedPkg) {\n"
        "        return parseApk(apkPath, knownOnly);\n"
        "    }\n"
        "    public static boolean lastApplyFreshSplits = false;\n"
        "    private static String mapAbi(String abi) { return (abi == null || abi.isEmpty()) ? null : abi; }\n"
        "    private static String deriveAbiFromApk(String apkDir, String apkPath) { return null; }\n"
        "    private static boolean applyPlatformPaths(ApplicationInfo ai, String apk) { return false; }\n"
        "    private static void applyDevicePaths(ApplicationInfo ai, String apk, DevicePaths dp, boolean freshSplits, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        lastApplyFreshSplits = freshSplits;\n"
        "        if (onNormalizeHook != null) { Runnable h = onNormalizeHook; onNormalizeHook = null; h.run(); }\n"
        "        if (dp != null) {\n"
        "            ai.uid = dp.uid >= 0 ? dp.uid : legacyUidByPkg.getOrDefault(ai.packageName, 20019999);\n"
        "            ai.dataDir = dp.dataDir;\n"
        "            ai.credentialProtectedDataDir = dp.dataDir;\n"
        "            ai.deviceProtectedDataDir = dp.dataDir;\n"
        "            ai.nativeLibraryDir = dp.nativeLibraryDir;\n"
        "            ai.sourceDir = apk;\n"
        "            ai.publicSourceDir = apk;\n"
        "            if (dp.splitNames != null && ai.splitSourceDirs == null) {\n"
        "                ai.splitNames = dp.splitNames.clone();\n"
        "                ai.splitSourceDirs = dp.splitPaths.clone();\n"
        "                ai.splitPublicSourceDirs = dp.splitPaths.clone();\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "    private static void applyComponentProcess(ComponentInfo ci) {\n"
        "        if (ci != null && (ci.processName == null || ci.processName.isEmpty())) ci.processName = ci.packageName;\n"
        "    }\n"
        "    static PackageInfo getAdmittedPackageInfo(String pkgName, int flags, BmsMinimalPackageRecord record, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        if (record == null || record.status() != BmsMinimalPackageRecord.Status.PRESENT) return null;\n"
        "        ApplicationInfo ai = getApplicationInfo(pkgName, flags, route);\n"
        "        if (ai == null) return null;\n"
        "        ai.uid = record.identity().uid;\n"
        "        PackageInfo pi = new PackageInfo();\n"
        "        pi.packageName = pkgName;\n"
        "        pi.applicationInfo = ai;\n"
        "        return pi;\n"
        "    }\n"
        "    static ApplicationInfo getApplicationInfo(String pkgName, int flags, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        PackageParser.Package p = getParsedPackage(pkgName, route);\n"
        "        if (p == null) return null;\n"
        "        ApplicationInfo ai = new ApplicationInfo(p.applicationInfo);\n"
        "        applyDevicePaths(ai, route);\n"
        "        return ai;\n"
        "    }\n"
        "    private static int matchFilter(IntentFilter f, Intent intent, String resolvedType) {\n"
        "        if (onBeforeMatchHook != null) { Runnable h = onBeforeMatchHook; onBeforeMatchHook = null; h.run(); }\n"
        "        if (f == null || intent == null) return -1;\n"
        "        return (f.action != null && f.action.equals(intent.getAction())) ? f.matchScore : -1;\n"
        "    }\n"
        + methods.replace("private static volatile int sLastVisibilityRoute = -1;", "")
                 .replace("private static final Set<String> sWarmPackagesBeforeFlip = ConcurrentHashMap.newKeySet();", "")
        + "\n}\n"
    )


def build_modern_metadata_harness(modern_src: str) -> str:
    verify_sig = extract_method(
        modern_src,
        "static void verifySigningMatchesIdentity(android.content.pm.SigningDetails signing, BmsInstallationIdentity identity)",
    )
    cluster_stamp = extract_method(
        modern_src,
        "static List<String> apkClusterStamp(File target)",
    )
    read_pinned = extract_method(
        modern_src,
        "static AndroidPackage readPinnedForeign(BmsInstallationIdentity identity, long expectedVersionCode, Runnable requireCurrent)",
    )
    cached_sig = extract_method(
        modern_src,
        "static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity identity, long expectedVersionCode)",
    )
    return (
        "package adapter.packagemanager;\n"
        "import android.content.Context;\n"
        "import android.content.pm.parsing.result.ParseResult;\n"
        "import android.content.pm.parsing.result.ParseTypeImpl;\n"
        "import android.content.res.TypedArray;\n"
        "import android.permission.PermissionManager;\n"
        "import com.android.internal.pm.parsing.pkg.PackageImpl;\n"
        "import com.android.internal.pm.parsing.pkg.ParsedPackage;\n"
        "import com.android.internal.pm.pkg.parsing.ParsingPackage;\n"
        "import com.android.internal.pm.pkg.parsing.ParsingPackageUtils;\n"
        "import com.android.server.pm.pkg.AndroidPackage;\n"
        "import java.io.File;\n"
        "import java.util.*;\n"
        "public final class GmsModernMetadata {\n"
        "    private record CachedForeignPackage(AndroidPackage pkg, List<String> apkStamp) {}\n"
        "    private static final LinkedHashMap<String, CachedForeignPackage> FOREIGN_CACHE = new LinkedHashMap<>();\n"
        "    public static final Map<String, AndroidPackage> parsed = new HashMap<>();\n"
        "    public static final Map<String, android.content.pm.SigningDetails> signingByPkg = new HashMap<>();\n"
        "    public static final Map<String, AndroidPackage> parsedByPath = new HashMap<>();\n"
        "    public static Runnable onParseHook = null;\n"
        "    static void reset() { parsed.clear(); signingByPkg.clear(); parsedByPath.clear(); onParseHook = null; synchronized (FOREIGN_CACHE) { FOREIGN_CACHE.clear(); } }\n"
        "    static Context parsingContext() { return new Context(); }\n"
        "    static AndroidPackage read(BmsInstallationIdentity id, Runnable verify) {\n"
        "        AndroidPackage p = parsed.get(id.packageName);\n"
        "        if (p == null) throw new IllegalStateException(\"missing parsed metadata for \" + id.packageName);\n"
        "        if (verify != null) verify.run();\n"
        "        return p;\n"
        "    }\n"
        "    static AndroidPackage parse(BmsInstallationIdentity id) { return read(id, null); }\n"
        "    static File committedBase(BmsInstallationIdentity id) {\n"
        "        return new File(id.codePath.endsWith(\".apk\") ? id.codePath : id.codePath + \"/base.apk\");\n"
        "    }\n"
        "    static boolean componentsMatch(AndroidPackage a, AndroidPackage b, Set<String> pb) { return false; }\n"
        "    static boolean providerDeclared(AndroidPackage a, AndroidPackage b) { return false; }\n"
        + verify_sig
        + "\n"
        + cluster_stamp
        + "\n"
        + read_pinned
        + "\n"
        + cached_sig
        + "\n}\n"
    )


def build_builder_harness(builder_src: str) -> str:
    assert_oh = extract_method(
        builder_src,
        "private static void assertOhNative(String packageName, PackageManagerAdapter.PackageReadRoute route)",
    )
    act_from_ab = extract_method(
        builder_src,
        "    static ActivityInfo activityInfoFromAbility(JSONObject abilityJson,",
    )
    resolve_abilities = extract_method(
        builder_src,
        "static List<ResolveInfo> resolveInfosFromAbilityInfos(String abilityInfosJson,",
    )
    return (
        "package adapter.packagemanager;\n"
        "import adapter.activity.IntentWantConverter;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.content.pm.*;\n"
        "import java.util.*;\n"
        "import org.json.*;\n"
        "public final class PackageInfoBuilder {\n"
        '    private static final String TAG = "PackageInfoBuilder";\n'
        "    public static final Map<String, List<ResolveInfo>> ohServiceResults = new HashMap<>();\n"
        "    public static PackageInfo fromBundleInfo(String json, PackageManagerAdapter.PackageReadRoute route) {\n"
        "        if (json == null || json.isEmpty()) return null;\n"
        "        try {\n"
        "            JSONObject o = new JSONObject(json);\n"
        "            JSONObject app = o.optJSONObject(\"applicationInfo\");\n"
        "            if (app == null) return null;\n"
        "            PackageInfo pi = new PackageInfo();\n"
        "            pi.packageName = app.optString(\"bundleName\", o.optString(\"name\", \"\"));\n"
        "            pi.applicationInfo = new ApplicationInfo();\n"
        "            pi.applicationInfo.packageName = pi.packageName;\n"
        "            pi.applicationInfo.uid = app.optInt(\"uid\", -1);\n"
        "            return pi;\n"
        "        } catch (JSONException e) { return null; }\n"
        "    }\n"
        + assert_oh
        + "\n\n"
        + act_from_ab
        + "\n\n"
        + resolve_abilities
        + "\n"
        "    public static List<ResolveInfo> serviceResolveInfosFromBundle(String json, String pkg, ApplicationInfo appInfo) {\n"
        "        List<ResolveInfo> src = ohServiceResults.get(json);\n"
        "        return src == null ? new ArrayList<>() : new ArrayList<>(src);\n"
        "    }\n"
        "    public static String parsePackageNameFromBundleJson(String json) { return null; }\n"
        "}\n"
    )


STUBS = {
    "android/os/Binder.java": """package android.os;
public class Binder {
    public static volatile int callingUid = 20010099;
    public static volatile int callingPid = 1001;
    public static int getCallingUid() { return callingUid; }
    public static int getCallingPid() { return callingPid; }
}
""",
    "android/os/Process.java": """package android.os;
public final class Process {
    public static final int INVALID_UID = -1;
    public static volatile int uid = 20010099;
    public static volatile int pid = 1001;
    public static int myUid() { return uid; }
    public static int myPid() { return pid; }
}
""",
    "android/os/UserHandle.java": """package android.os;
public final class UserHandle {
    public static final int USER_CURRENT = -2;
    public static final int USER_ALL = -1;
    public static final int USER_NULL = -10000;
    public static int getUserId(int uid) { return uid / 100000; }
}
""",
    "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception {}",
    "android/os/Build.java": "package android.os; public final class Build { public static final String[] SUPPORTED_ABIS = {\"arm64-v8a\"}; public static final class VERSION { public static volatile int SDK_INT = 35; } }",
    "dalvik/system/VMRuntime.java": "package dalvik.system; public final class VMRuntime { public static String getInstructionSet(String abi) { return \"arm64\"; } }",
    "android/os/Bundle.java": """package android.os;
import java.util.*;
public class Bundle {
    private final Map<String, Object> m = new HashMap<>();
    public Bundle() {}
    public Bundle(Bundle b) { if (b != null) m.putAll(b.m); }
    public void putString(String k, String v) { m.put(k, v); }
    public boolean containsKey(String k) { return m.containsKey(k); }
    public boolean isEmpty() { return m.isEmpty(); }
}
""",
    "android/os/PatternMatcher.java": "package android.os; public class PatternMatcher {}",
    "android/app/Application.java": """package android.app;
public class Application extends android.content.Context {
    public android.content.pm.ApplicationInfo getApplicationInfo() { return null; }
}
""",
    "android/app/LoadedApk.java": """package android.app;
public class LoadedApk {
    public android.content.pm.ApplicationInfo getApplicationInfo() { return null; }
}
""",
    "android/app/ActivityThread.java": """package android.app;
public final class ActivityThread {
    public static volatile String pkg = "com.example.app";
    public static String currentPackageName() { return pkg; }
    public static Application currentApplication() { return null; }
    public static ActivityThread currentActivityThread() { return null; }
    public LoadedApk peekPackageInfo(String pkg, boolean includeCode) { return null; }
    public android.content.Context getSystemContext() { return null; }
}
""",
    "android/content/Context.java": """package android.content;
public class Context {
    private final android.content.res.Resources res = new android.content.res.Resources();
    private final android.content.pm.PackageManager pm = new android.content.pm.PackageManager();
    public android.content.pm.PackageManager getPackageManager() { return pm; }
    public android.content.res.Resources getResources() { return res; }
    @SuppressWarnings("unchecked")
    public <T> T getSystemService(Class<T> cls) {
        if (cls == android.permission.PermissionManager.class) return (T) new android.permission.PermissionManager();
        return null;
    }
}
""",
    "android/content/res/Resources.java": """package android.content.res;
public class Resources {
    public static class NotFoundException extends RuntimeException {}
    public int getIdentifier(String a,String b,String c){return 0;}
    public boolean getBoolean(int id){return true;}
    public String getConfiguration() { return "cfg0"; }
    public Object getDisplayMetrics() { return new Object(); }
}
""",
    "android/content/res/TypedArray.java": "package android.content.res; public class TypedArray {}",
    "android/permission/PermissionManager.java": "package android.permission; public class PermissionManager { public java.util.List<Object> getSplitPermissions(boolean b) { return java.util.Collections.emptyList(); } }",
    "android/content/pm/parsing/result/ParseResult.java": """package android.content.pm.parsing.result;
public class ParseResult<T> {
    private final T val; private final String err;
    public ParseResult(T v, String e) { this.val = v; this.err = e; }
    public boolean isSuccess() { return err == null && val != null; }
    public T getResult() { return val; }
    public String getErrorMessage() { return err; }
}
""",
    "android/content/pm/parsing/result/ParseTypeImpl.java": "package android.content.pm.parsing.result; public class ParseTypeImpl { public static ParseTypeImpl forParsingWithoutPlatformCompat() { return new ParseTypeImpl(); } }",
    "com/android/internal/pm/parsing/pkg/ParsedPackage.java": """package com.android.internal.pm.parsing.pkg;
public class ParsedPackage extends AndroidPackageHidden {
    public android.content.pm.SigningDetails signingDetails;
    public String getPackageName() { return packageName; }
    public void setSigningDetails(android.content.pm.SigningDetails s) { this.signingDetails = s; }
    @Override public android.content.pm.SigningDetails getSigningDetails() { return signingDetails; }
    public void hideAsFinal() {}
}
""",
    "com/android/internal/pm/pkg/parsing/ParsingPackage.java": """package com.android.internal.pm.pkg.parsing;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
public class ParsingPackage {
    private final ParsedPackage pkg;
    public ParsingPackage(ParsedPackage p) { this.pkg = p; }
    public ParsedPackage hideAsParsed() { return pkg; }
}
""",
    "com/android/internal/pm/parsing/pkg/PackageImpl.java": """package com.android.internal.pm.parsing.pkg;
import com.android.internal.pm.pkg.parsing.ParsingPackage;
public class PackageImpl {
    public static ParsingPackage forParsing(String n, String b, String c, android.content.res.TypedArray a, boolean core, Object cb) {
        return new ParsingPackage(new ParsedPackage());
    }
}
""",
    "com/android/internal/pm/pkg/parsing/ParsingPackageUtils.java": """package com.android.internal.pm.pkg.parsing;
import android.content.pm.parsing.result.ParseResult;
import android.content.pm.parsing.result.ParseTypeImpl;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import java.io.File;
import java.util.*;
public class ParsingPackageUtils {
    public interface Callback {
        boolean hasFeature(String feature);
        ParsingPackage startParsingPackage(String name, String basePath, String code, android.content.res.TypedArray attrs, boolean core);
        Set<String> getHiddenApiWhitelistedApps();
        Set<String> getInstallConstraintsAllowlist();
    }
    public ParsingPackageUtils(Object a, Object b, Object c, Callback cb) {}
    public ParseResult<ParsingPackage> parsePackage(ParseTypeImpl input, File target, int flags) {
        ParsedPackage pp = null;
        try {
            if (target.isDirectory() && new File(target, "split_extra.apk").exists()) {
                return new ParseResult<>(null, "stale split_extra.apk rejected in cluster parse");
            }
            String key = target.getCanonicalPath();
            var byPath = adapter.packagemanager.GmsModernMetadata.parsedByPath.get(key);
            if (byPath instanceof ParsedPackage p) pp = p;
            if (pp == null && target.isDirectory()) {
                var byBase = adapter.packagemanager.GmsModernMetadata.parsedByPath.get(new File(target, "base.apk").getCanonicalPath());
                if (byBase instanceof ParsedPackage p) pp = p;
            }
        } catch (Exception ignored) {}
        if (adapter.packagemanager.GmsModernMetadata.onParseHook != null) {
            Runnable h = adapter.packagemanager.GmsModernMetadata.onParseHook;
            adapter.packagemanager.GmsModernMetadata.onParseHook = null;
            h.run();
        }
        if (pp == null) return new ParseResult<>(null, "unreadable fixture " + target);
        return new ParseResult<>(new ParsingPackage(pp), null);
    }
    public static ParseResult<android.content.pm.SigningDetails> getSigningDetails(ParseTypeImpl input, ParsedPackage pkg, boolean skipVerify) {
        android.content.pm.SigningDetails sd = adapter.packagemanager.GmsModernMetadata.signingByPkg.get(pkg.getPackageName());
        if (sd == null) return new ParseResult<>(null, "no signing fixture");
        return new ParseResult<>(sd, null);
    }
}
""",
    "android/content/ComponentName.java": """package android.content;
public class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
}
""",
    "android/content/Intent.java": """package android.content;
public class Intent {
    public static final String CATEGORY_DEFAULT = "android.intent.category.DEFAULT";
    private String action, pkg, type, data;
    private ComponentName comp;
    private Intent selector;
    public Intent() {}
    public Intent(String action) { this.action = action; }
    public Intent setPackage(String p) { this.pkg = p; return this; }
    public Intent setComponent(ComponentName c) { this.comp = c; return this; }
    public Intent setSelector(Intent s) { this.selector = s; return this; }
    public String getAction() { return action; }
    public String getPackage() { return pkg; }
    public ComponentName getComponent() { return comp; }
    public Intent getSelector() { return selector; }
    public String getType() { return type; }
    public String getDataString() { return data; }
}
""",
    "android/content/IntentFilter.java": """package android.content;
public class IntentFilter {
    public final String action;
    public int priority = 0;
    public int matchScore = 100;
    private final java.util.Set<String> categories = new java.util.HashSet<>();
    public IntentFilter(String action) { this.action = action; }
    public IntentFilter addCategory(String c) { categories.add(c); return this; }
    public boolean hasCategory(String c) { return categories.contains(c); }
    public int getPriority() { return priority; }
}
""",
    "android/content/pm/PackageManager.java": """package android.content.pm;
public class PackageManager {
    public static final int GET_META_DATA = 128;
    public static final int GET_SHARED_LIBRARY_FILES = 1024;
    public static final int MATCH_DISABLED_COMPONENTS = 0x00000200;
    public static final int GET_URI_PERMISSION_PATTERNS = 0x00000800;
    public static final int MATCH_DIRECT_BOOT_UNAWARE = 0x00040000;
    public static final int MATCH_DIRECT_BOOT_AWARE = 0x00080000;
    public static final int MATCH_SYSTEM_ONLY = 0x00100000;
    public static class NameNotFoundException extends Exception {}
    public boolean hasSystemFeature(String f) { return false; }
    public android.content.res.Resources getResourcesForApplication(String p) throws NameNotFoundException { throw new NameNotFoundException(); }
}
""",
    "android/content/pm/PathPermission.java": "package android.content.pm; public class PathPermission extends android.os.PatternMatcher {}",
    "android/content/pm/ParceledListSlice.java": """package android.content.pm;
import java.util.*;
public class ParceledListSlice<T> {
    private final List<T> list;
    public ParceledListSlice(List<T> list) { this.list = list; }
    public List<T> getList() { return list; }
}
""",
    "android/content/pm/ApplicationInfo.java": """package android.content.pm;
public class ApplicationInfo {
    public static final int FLAG_SYSTEM = 1 << 0;
    public static final int FLAG_EXTRACT_NATIVE_LIBS = 1 << 28;
    public String packageName, sourceDir, publicSourceDir, dataDir, credentialProtectedDataDir, deviceProtectedDataDir, nativeLibraryDir, processName;
    public String[] splitNames, splitSourceDirs, splitPublicSourceDirs, sharedLibraryFiles;
    public java.util.List<Object> sharedLibraryInfos;
    public int uid, flags;
    public boolean enabled = true;
    public boolean isSystemApp() { return (flags & FLAG_SYSTEM) != 0; }
    public android.os.Bundle metaData;
    public ApplicationInfo() {}
    public ApplicationInfo(ApplicationInfo o) {
        if (o == null) return;
        packageName = o.packageName; sourceDir = o.sourceDir; publicSourceDir = o.publicSourceDir;
        dataDir = o.dataDir; credentialProtectedDataDir = o.credentialProtectedDataDir;
        deviceProtectedDataDir = o.deviceProtectedDataDir; nativeLibraryDir = o.nativeLibraryDir;
        processName = o.processName; uid = o.uid; flags = o.flags; enabled = o.enabled;
        splitNames = o.splitNames == null ? null : o.splitNames.clone();
        splitSourceDirs = o.splitSourceDirs == null ? null : o.splitSourceDirs.clone();
        splitPublicSourceDirs = o.splitPublicSourceDirs == null ? null : o.splitPublicSourceDirs.clone();
        metaData = o.metaData == null ? null : new android.os.Bundle(o.metaData);
    }
}
""",
    "android/content/pm/Signature.java": """package android.content.pm;
public class Signature {
    private final byte[] bytes;
    public Signature(byte[] b) { this.bytes = b; }
    public byte[] toByteArray() { return bytes; }
}
""",
    "android/content/pm/SigningDetails.java": """package android.content.pm;
public class SigningDetails {
    private final Signature[] sigs;
    public SigningDetails(Signature[] s) { this.sigs = s; }
    public boolean hasSignatures() { return sigs != null && sigs.length > 0; }
    public Signature[] getSignatures() { return sigs; }
}
""",
    "android/content/pm/ComponentInfo.java": """package android.content.pm;
public class ComponentInfo {
    public String packageName, name, processName, splitName;
    public boolean enabled = true, exported = true;
    public ApplicationInfo applicationInfo;
    public android.os.Bundle metaData;
    public ComponentInfo() {}
    public ComponentInfo(ComponentInfo o) {
        if (o == null) return;
        packageName = o.packageName; name = o.name; processName = o.processName; splitName = o.splitName;
        enabled = o.enabled; exported = o.exported;
        applicationInfo = o.applicationInfo == null ? null : new ApplicationInfo(o.applicationInfo);
        metaData = o.metaData == null ? null : new android.os.Bundle(o.metaData);
    }
}
""",
    "android/content/pm/ActivityInfo.java": """package android.content.pm;
public class ActivityInfo extends ComponentInfo {
    public static final int LAUNCH_MULTIPLE = 0, LAUNCH_SINGLE_TASK = 2;
    public static final int SCREEN_ORIENTATION_UNSPECIFIED = -1, SCREEN_ORIENTATION_LANDSCAPE = 0, SCREEN_ORIENTATION_PORTRAIT = 1;
    public int launchMode, screenOrientation;
    public ActivityInfo(){}
    public ActivityInfo(ActivityInfo o){super(o);}
}
""",
    "android/content/pm/ServiceInfo.java": "package android.content.pm; public class ServiceInfo extends ComponentInfo { public ServiceInfo(){} public ServiceInfo(ServiceInfo o){super(o);} }",
    "android/content/pm/ProviderInfo.java": """package android.content.pm;
public class ProviderInfo extends ComponentInfo {
    public String authority, readPermission, writePermission;
    public boolean grantUriPermissions, forceUriPermissions, multiprocess, directBootAware;
    public int initOrder;
    public PathPermission[] pathPermissions;
    public android.os.PatternMatcher[] uriPermissionPatterns;
    public ProviderInfo() {}
    public ProviderInfo(ProviderInfo o) {
        super(o); if (o == null) return;
        authority = o.authority; initOrder = o.initOrder;
        pathPermissions = o.pathPermissions == null ? null : o.pathPermissions.clone();
        uriPermissionPatterns = o.uriPermissionPatterns == null ? null : o.uriPermissionPatterns.clone();
    }
}
""",
    "android/content/pm/PackageInfo.java": """package android.content.pm;
public class PackageInfo {
    public String packageName;
    public ApplicationInfo applicationInfo;
}
""",
    "android/content/pm/ResolveInfo.java": """package android.content.pm;
public class ResolveInfo {
    public ActivityInfo activityInfo;
    public ServiceInfo serviceInfo;
    public ProviderInfo providerInfo;
    public android.content.IntentFilter filter;
    public int match, priority;
    public boolean isDefault;
}
""",
    "android/content/pm/FrameworkPackageUserState.java": "package android.content.pm; public class FrameworkPackageUserState { public static final FrameworkPackageUserState DEFAULT = new FrameworkPackageUserState(); }",
    "android/content/pm/PackageParser.java": """package android.content.pm;
import android.content.IntentFilter;
import java.util.*;
public class PackageParser {
    public static class Signature {
        private final byte[] bytes;
        public Signature(byte[] b) { this.bytes = b; }
        public byte[] toByteArray() { return bytes; }
    }
    public static class SigningDetails {
        public final Signature[] signatures;
        public SigningDetails(Signature[] s) { this.signatures = s; }
        public static final SigningDetails UNKNOWN = new SigningDetails(null);
    }
    public static class Package {
        public String packageName;
        public String baseCodePath;
        public String mSharedUserId;
        public String[] splitNames;
        public String[] splitCodePaths;
        public SigningDetails mSigningDetails = SigningDetails.UNKNOWN;
        public ApplicationInfo applicationInfo = new ApplicationInfo();
        public List<Activity> activities = new ArrayList<>();
        public List<Activity> receivers = new ArrayList<>();
        public List<Service> services = new ArrayList<>();
        public List<Provider> providers = new ArrayList<>();
    }
    public static class Activity {
        public Package owner; public String className;
        public ActivityInfo info = new ActivityInfo();
        public List<IntentFilter> intents = new ArrayList<>();
    }
    public static class Service {
        public Package owner; public String className;
        public ServiceInfo info = new ServiceInfo();
        public List<IntentFilter> intents = new ArrayList<>();
    }
    public static class Provider {
        public Package owner; public String className;
        public ProviderInfo info = new ProviderInfo();
        public List<IntentFilter> intents = new ArrayList<>();
    }
    public static ActivityInfo generateActivityInfo(Activity a, int f, FrameworkPackageUserState s, int u) { return new ActivityInfo(a.info); }
    public static ServiceInfo generateServiceInfo(Service s, int f, FrameworkPackageUserState st, int u) {
        // Mirror AOSP PackageParser.java:8351: flags==0 (after adjustFlags direct-boot bits) can return shared s.info!
        int realFlags = f & ~(PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE);
        return realFlags == 0 ? s.info : new ServiceInfo(s.info);
    }
    public static ProviderInfo generateProviderInfo(Provider p, int f, FrameworkPackageUserState st, int u) {
        if ((f & PackageManager.GET_META_DATA) == 0 && p.info.metaData == null) {
            return p.info;
        }
        ProviderInfo pi = new ProviderInfo(p.info);
        if ((f & PackageManager.GET_META_DATA) == 0) {
            pi.metaData = null;
            if (pi.applicationInfo != null) pi.applicationInfo.metaData = null;
        }
        return pi;
    }
}
""",
    "android/content/pm/parsing/ApkLiteParseUtils.java": """package android.content.pm.parsing;
import java.io.File;
import java.util.*;
public final class ApkLiteParseUtils {
    public static final Set<String> splitRequiredPaths = new HashSet<>();
    public static final class ApkLite {
        private final boolean splitRequired;
        public ApkLite(boolean splitRequired) { this.splitRequired = splitRequired; }
        public boolean isSplitRequired() { return splitRequired; }
    }
    public static final class ParseResult {
        private final ApkLite result;
        private final boolean error;
        public ParseResult(ApkLite result, boolean error) { this.result = result; this.error = error; }
        public boolean isError() { return error; }
        public ApkLite getResult() { return result; }
    }
    public static ParseResult parseApkLite(android.content.pm.parsing.result.ParseTypeImpl input, File base, int flags) {
        boolean req = base != null && splitRequiredPaths.contains(base.getPath());
        return new ParseResult(new ApkLite(req), false);
    }
}
""",
    "com/android/internal/pm/pkg/component/ParsedProvider.java": """package com.android.internal.pm.pkg.component;
import java.util.*;
public class ParsedProvider {
    public String name, authority, processName, readPermission, writePermission, splitName;
    public boolean exported = true, enabled = true, directBootAware, grantUriPermissions, forceUriPermissions, multiProcess;
    public int initOrder;
    public final List<android.content.pm.PathPermission> pathPermissions = new ArrayList<>();
    public final List<android.os.PatternMatcher> uriPermissionPatterns = new ArrayList<>();
    public android.os.Bundle metaData = new android.os.Bundle();
    public String getName() { return name; }
    public String getAuthority() { return authority; }
    public String getProcessName() { return processName; }
    public String getSplitName() { return splitName; }
    public boolean isExported() { return exported; }
    public boolean isEnabled() { return enabled; }
    public boolean isDirectBootAware() { return directBootAware; }
    public String getReadPermission() { return readPermission; }
    public String getWritePermission() { return writePermission; }
    public boolean isGrantUriPermissions() { return grantUriPermissions; }
    public boolean isForceUriPermissions() { return forceUriPermissions; }
    public int getInitOrder() { return initOrder; }
    public boolean isMultiProcess() { return multiProcess; }
    public List<android.content.pm.PathPermission> getPathPermissions() { return pathPermissions; }
    public List<android.os.PatternMatcher> getUriPermissionPatterns() { return uriPermissionPatterns; }
    public android.os.Bundle getMetaData() { return metaData; }
}
""",
    "com/android/server/pm/pkg/AndroidPackage.java": """package com.android.server.pm.pkg;
import com.android.internal.pm.pkg.component.ParsedProvider;
import java.util.*;
public class AndroidPackage {
    public String packageName;
    public long longVersionCode = 1;
    public final Set<String> queries = new HashSet<>();
    public final Set<String> permissions = new HashSet<>();
    public final Set<String> protectedBroadcasts = new HashSet<>();
    public final List<ParsedProvider> providers = new ArrayList<>();
    public boolean forceQueryable = false;
    public int targetSdk = 35;
    public long getLongVersionCode() { return longVersionCode; }
    public android.content.pm.SigningDetails getSigningDetails() { return null; }
    public Set<String> getQueriesPackages() { return queries; }
    public Set<String> getRequestedPermissions() { return permissions; }
    public Set<String> getProtectedBroadcasts() { return protectedBroadcasts; }
    public Set<String> getUsesLibraries() { return Collections.emptySet(); }
    public Set<String> getUsesOptionalLibraries() { return Collections.emptySet(); }
    public Set<String> getLibraryNames() { return Collections.emptySet(); }
    public int getTargetSdkVersion() { return targetSdk; }
    public boolean isForceQueryable() { return forceQueryable; }
    public List<ParsedProvider> getProviders() { return providers; }
}
""",
    "com/android/internal/pm/parsing/pkg/AndroidPackageHidden.java": """package com.android.internal.pm.parsing.pkg;
import android.content.pm.ApplicationInfo;
import com.android.server.pm.pkg.AndroidPackage;
public class AndroidPackageHidden extends AndroidPackage {
    public ApplicationInfo toAppInfoWithoutState() {
        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = packageName;
        ai.dataDir = "/data/app/el2/100/base/" + packageName;
        ai.credentialProtectedDataDir = ai.dataDir;
        ai.deviceProtectedDataDir = "/data/app/el1/100/base/" + packageName;
        ai.enabled = true;
        ai.metaData = new android.os.Bundle();
        ai.metaData.putString("app.META", "secret");
        return ai;
    }
}
""",
    "adapter/core/AdapterLog.java": """package adapter.core;
public final class AdapterLog {
    public static Runnable onInfoHook = null;
    public static void d(String t, String m) {}
    public static void i(String t, String m) { if (onInfoHook != null) onInfoHook.run(); }
    public static void w(String t, String m) {}
    public static void e(String t, String m) {}
    public static void e(String t, String m, Throwable tr) {}
}
""",
    "adapter/core/GmsM403Flags.java": """package adapter.core;
public final class GmsM403Flags {
    public record PackageReadFlags(boolean visibility, boolean content, boolean anyEnabled, boolean d2) {}
    public static volatile boolean visibility = true;
    public static volatile boolean content = true;
    public static volatile boolean anyEnabled = true;
    public static volatile boolean d2 = true;
    public static int packageReadFlagsCalls = 0;
    public static boolean visibility() { return visibility; }
    public static boolean content() { return content; }
    public static boolean anyEnabled() { return anyEnabled; }
    public static boolean d2() { return d2; }
    public static PackageReadFlags packageReadFlags() {
        packageReadFlagsCalls++;
        return new PackageReadFlags(visibility, content, anyEnabled, d2);
    }
}
""",
    "adapter/core/GmsM403Runtime.java": """package adapter.core;
import adapter.packagemanager.BmsInstallationIdentity;
public final class GmsM403Runtime {
    public static final class Session {
        public final BmsInstallationIdentity identity;
        public final int user;
        public Session(BmsInstallationIdentity id, int user) { this.identity = id; this.user = user; }
        public void requireCurrent() {}
    }
    public static volatile BmsInstallationIdentity self;
    public static String preparedPackageName() { return self == null ? null : self.packageName; }
    public static Session session() {
        if (self == null) throw new IllegalStateException("session unavailable");
        return new Session(self, android.os.UserHandle.getUserId(self.uid));
    }
    public static BmsInstallationIdentity principal() { return principal(GmsM403Flags.anyEnabled()); }
    public static BmsInstallationIdentity principal(boolean m403) {
        if (!m403 || self == null) throw new IllegalStateException("principal unavailable");
        return self;
    }
}
""",
    "adapter/activity/IntentWantConverter.java": """package adapter.activity;
import android.content.Intent;
public final class IntentWantConverter {
    public static final class WantParams {
        public String action, bundleName, abilityName, uri, type;
    }
    public static WantParams intentToWant(Intent intent) {
        WantParams w = new WantParams();
        if (intent != null) {
            w.action = intent.getAction();
            w.bundleName = intent.getPackage();
        }
        return w;
    }
    public static String abilityNameToClassName(String pkg, String ability) {
        return ability != null && ability.contains(".") ? ability : pkg + "." + ability;
    }
}
""",
    "adapter/activity/D2OperationPermission.java": """package adapter.activity;
public final class D2OperationPermission {
    public static volatile boolean scoped = false;
    public static volatile String peer = null;
    public static boolean hasOperationScope() { return scoped; }
    public static String authenticatedPackage() { return peer; }
}
""",
    "adapter/webview/PreinstalledApkInfoBuilder.java": """package adapter.webview;
public final class PreinstalledApkInfoBuilder {
    public static final String PROVIDER_PACKAGE = "com.android.webview";
    public static final String WEBVIEW_APK_PATH = "/system/android/app/webview/webview.apk";
    public static String apkPathFor(String pkg) { return PROVIDER_PACKAGE.equals(pkg) ? WEBVIEW_APK_PATH : null; }
    public static int uidFor(String pkg) { return PROVIDER_PACKAGE.equals(pkg) ? 20010088 : -1; }
}
""",
    "adapter/packagemanager/GmsBmsCatalogue.java": """package adapter.packagemanager;
import java.util.*;
final class GmsBmsCatalogue {
    static final class Entry {
        final BmsInstallationIdentity identity;
        final boolean enabled;
        final long versionCode;
        final String fingerprint;
        Entry(BmsInstallationIdentity id, boolean en, long vc, String fp) {
            identity = id; enabled = en; versionCode = vc; fingerprint = fp;
        }
    }
    static final Map<String, Entry> catalogue = new LinkedHashMap<>();
    static volatile boolean catalogueAvailable = true;
    static volatile Runnable onCurrentHook = null;
    private final Map<String, Entry> entries;
    private GmsBmsCatalogue(Map<String, Entry> e) { this.entries = e; }
    static GmsBmsCatalogue current() { return current(true); }
    static GmsBmsCatalogue current(boolean m403) {
        if (onCurrentHook != null) onCurrentHook.run();
        PackageManagerAdapter.gmsBundleCatalogue();
        if (!catalogueAvailable) throw new IllegalStateException("catalogue unavailable");
        return new GmsBmsCatalogue(new LinkedHashMap<>(catalogue));
    }
    Entry get(String pkg) { return entries.get(pkg); }
    Collection<Entry> all() { return entries.values(); }
    void requireCurrent() { if (!catalogueAvailable) throw new IllegalStateException("catalogue unavailable"); }
}
""",
    "android/annotation/SystemApi.java": "package android.annotation; public @interface SystemApi { enum Client { PRIVILEGED_APPS, MODULE_LIBRARIES, SYSTEM_SERVER } Client client() default Client.PRIVILEGED_APPS; }",
    "android/compat/annotation/UnsupportedAppUsage.java": "package android.compat.annotation; public @interface UnsupportedAppUsage { long maxTargetSdk() default 0; String trackingBug() default \"\"; }",
    "libcore/util/NonNull.java": "package libcore.util; import java.lang.annotation.*; @Target({ElementType.TYPE_USE, ElementType.PARAMETER, ElementType.METHOD, ElementType.FIELD}) public @interface NonNull {}",
    "libcore/util/Nullable.java": "package libcore.util; import java.lang.annotation.*; @Target({ElementType.TYPE_USE, ElementType.PARAMETER, ElementType.METHOD, ElementType.FIELD}) public @interface Nullable {}",
}

DRIVER = r"""package adapter.packagemanager;
import adapter.activity.D2OperationPermission;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import android.app.ActivityThread;
import android.content.ComponentName;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.*;
import android.os.Binder;
import android.os.Bundle;
import android.os.Process;
import com.android.internal.pm.parsing.pkg.AndroidPackageHidden;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import com.android.internal.pm.pkg.component.ParsedProvider;
import java.io.File;
import java.security.MessageDigest;
import java.util.*;

public final class M4cConsistencyTest {
    static final String APP = "com.example.app";
    static final String GMS = "com.google.android.gms";
    static final String GSF = "com.google.android.gsf";
    static final String VENDING = "com.android.vending";
    static final String THIRD = "com.other.thirdparty";
    static final String OH_NATIVE = "com.ohos.settings";

    static final int APP_UID = 20010099;
    static final int GMS_UID = 20010010;
    static final int VENDING_UID = 20010020;
    static final int THIRD_UID = 20010030;
    static final int USER = 200;
    static final int OH_USER = 100;

    static final byte[] GMS_CERT_BYTES = "gms-test-cert".getBytes(java.nio.charset.StandardCharsets.UTF_8);
    static final byte[] GSF_CERT_BYTES = "gsf-test-cert".getBytes(java.nio.charset.StandardCharsets.UTF_8);
    static final byte[] VENDING_CERT_BYTES = "vending-test-cert".getBytes(java.nio.charset.StandardCharsets.UTF_8);
    static final String BAD_PIN = "0000000000000000000000000000000000000000000000000000000000000000";

    static File tempDir;
    static int checks = 0;

    static void check(boolean ok, String msg) {
        checks++;
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    static String sha256Hex(byte[] data) throws Exception {
        byte[] d = MessageDigest.getInstance("SHA-256").digest(data);
        StringBuilder sb = new StringBuilder();
        for (byte b : d) sb.append(String.format(Locale.ROOT, "%02x", b & 255));
        return sb.toString();
    }

    static String pinFor(String pkg) {
        return GmsPackageTrust.corePin(pkg);
    }

    static byte[] fakeCertMatchingPin(String pkg) {
        // Not reversible; for parseAdmittedForeignPackage we verify SHA-256 matches identity.signerFingerprint,
        // so we use real SHA-256 of cert bytes ONLY when we don't need pinned core, OR we override cert bytes
        // Wait: GmsPackageTrust.corePin(pkg) is a real SHA-256 pin! So in the test we cannot invent preimages
        // of Google's real SHA-256 pins — wait: let's check if GmsPackageTrust.corePin is constant!
        return null;
    }

    static File apkFile(String name) throws Exception {
        File f = new File(tempDir, name + ".apk");
        if (!f.exists()) f.createNewFile();
        return f;
    }

    static PackageParser.Package makeParsedPkg(String pkg, String actAction, String svcAction,
                                               String rcvAction, String prvAction, String auth,
                                               String procName, int initOrder, String metaKey) {
        PackageParser.Package p = new PackageParser.Package();
        p.packageName = pkg;
        p.applicationInfo.packageName = pkg;
        p.applicationInfo.enabled = true;
        p.applicationInfo.metaData = new Bundle();
        p.applicationInfo.metaData.putString("app.META", "1");
        if (actAction != null) {
            PackageParser.Activity a = new PackageParser.Activity();
            a.owner = p; a.className = pkg + ".MainActivity";
            a.info.packageName = pkg; a.info.name = a.className; a.info.applicationInfo = p.applicationInfo;
            a.intents.add(new IntentFilter(actAction));
            p.activities.add(a);
        }
        if (svcAction != null) {
            PackageParser.Service s = new PackageParser.Service();
            s.owner = p; s.className = pkg + ".MainService";
            s.info.packageName = pkg; s.info.name = s.className; s.info.applicationInfo = p.applicationInfo;
            s.intents.add(new IntentFilter(svcAction));
            p.services.add(s);
        }
        if (rcvAction != null) {
            PackageParser.Activity r = new PackageParser.Activity();
            r.owner = p; r.className = pkg + ".MainReceiver";
            r.info.packageName = pkg; r.info.name = r.className; r.info.applicationInfo = p.applicationInfo;
            r.intents.add(new IntentFilter(rcvAction));
            p.receivers.add(r);
        }
        if (auth != null) {
            PackageParser.Provider pr = new PackageParser.Provider();
            pr.owner = p; pr.className = pkg + ".MainProvider";
            pr.info.packageName = pkg; pr.info.name = pr.className; pr.info.authority = auth;
            pr.info.processName = procName != null ? procName : pkg;
            pr.info.initOrder = initOrder;
            pr.info.applicationInfo = p.applicationInfo;
            if (metaKey != null) {
                pr.info.metaData = new Bundle();
                pr.info.metaData.putString(metaKey, "1");
            }
            if (prvAction != null) pr.intents.add(new IntentFilter(prvAction));
            p.providers.add(pr);
        }
        return p;
    }

    static ParsedPackage makeModernPkg(String pkg, long versionCode, boolean forceQueryable, String auth, String... queries) {
        ParsedPackage ap = new ParsedPackage();
        ap.packageName = pkg;
        ap.longVersionCode = versionCode;
        ap.forceQueryable = forceQueryable;
        ap.queries.addAll(Arrays.asList(queries));
        if (auth != null) {
            ParsedProvider pp = new ParsedProvider();
            pp.name = pkg + ".MainProvider";
            pp.authority = auth;
            pp.processName = pkg;
            pp.metaData = new Bundle();
            pp.metaData.putString("example.KEY", "val");
            pp.uriPermissionPatterns.add(new android.os.PatternMatcher());
            pp.pathPermissions.add(new PathPermission());
            ap.providers.add(pp);
        }
        return ap;
    }

    static ParsedPackage makeModernPkg(String pkg, boolean forceQueryable, String auth, String... queries) {
        return makeModernPkg(pkg, 100L, forceQueryable, auth, queries);
    }

    static void setupWorld(boolean appQueriesCore, boolean gmsPinned, boolean gsfPinned, boolean vendingPinned) throws Exception {
        PackageManagerAdapter.reset();
        AndroidPackageResolver.reset();
        GmsBmsCatalogue.catalogue.clear();
        GmsBmsCatalogue.catalogueAvailable = true;
        GmsBmsCatalogue.onCurrentHook = null;
        GmsModernMetadata.reset();
        PackageInfoBuilder.ohServiceResults.clear();
        D2OperationPermission.scoped = false;
        D2OperationPermission.peer = null;

        GmsM403Flags.visibility = true;
        GmsM403Flags.content = true;
        GmsM403Flags.anyEnabled = true;
        GmsM403Flags.d2 = true;

        File appApk = apkFile("app");
        File gmsDir = new File(tempDir, "gms_cluster");
        gmsDir.mkdirs();
        File gmsBaseApk = new File(gmsDir, "base.apk");
        if (!gmsBaseApk.exists()) gmsBaseApk.createNewFile();
        File gmsSplitApk = new File(gmsDir, "split_config.arm64_v8a.apk");
        if (!gmsSplitApk.exists()) gmsSplitApk.createNewFile();
        File gmsApk = gmsDir;
        File gsfApk = apkFile("gsf");
        File vendApk = apkFile("vending");
        File thirdApk = apkFile("third");

        String gmsPin = gmsPinned ? pinFor(GMS) : BAD_PIN;
        String gsfPin = gsfPinned ? pinFor(GSF) : BAD_PIN;
        String vendPin = vendingPinned ? pinFor(VENDING) : BAD_PIN;

        BmsInstallationIdentity appId = new BmsInstallationIdentity(APP, APP_UID, 10, 10, appApk.getPath(), "app-fp");
        BmsInstallationIdentity gmsId = new BmsInstallationIdentity(GMS, GMS_UID, 20, 20, gmsApk.getPath(), gmsPin);
        BmsInstallationIdentity gsfId = new BmsInstallationIdentity(GSF, GMS_UID, 21, 21, gsfApk.getPath(), gsfPin);
        BmsInstallationIdentity vendId = new BmsInstallationIdentity(VENDING, VENDING_UID, 22, 22, vendApk.getPath(), vendPin);
        BmsInstallationIdentity thirdId = new BmsInstallationIdentity(THIRD, THIRD_UID, 30, 30, thirdApk.getPath(), "third-fp");

        GmsM403Runtime.self = appId;
        ActivityThread.pkg = APP;
        Process.uid = APP_UID;
        Process.pid = 1001;
        Binder.callingUid = APP_UID;
        Binder.callingPid = 1001;
        PackageManagerAdapter.coreCallerAdmitted = false;

        PackageManagerAdapter.d2Installations.put(APP, new PackageManagerAdapter.D2Installation(APP, APP_UID, OH_USER, 1001L, appApk.getPath(), "app-fp", 10, 10, 1));
        PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(GMS, GMS_UID, OH_USER, 1002L, gmsApk.getPath(), gmsPin, 20, 20, 100));
        PackageManagerAdapter.d2Installations.put(GSF, new PackageManagerAdapter.D2Installation(GSF, GMS_UID, OH_USER, 1003L, gsfApk.getPath(), gsfPin, 21, 21, 101));
        PackageManagerAdapter.d2Installations.put(VENDING, new PackageManagerAdapter.D2Installation(VENDING, VENDING_UID, OH_USER, 1004L, vendApk.getPath(), vendPin, 22, 22, 102));
        PackageManagerAdapter.d2Installations.put(THIRD, new PackageManagerAdapter.D2Installation(THIRD, THIRD_UID, OH_USER, 1005L, thirdApk.getPath(), "third-fp", 30, 30, 200));

        PackageManagerAdapter.enabledFlags.put(APP, true);
        PackageManagerAdapter.enabledFlags.put(GMS, true);
        PackageManagerAdapter.enabledFlags.put(GSF, true);
        PackageManagerAdapter.enabledFlags.put(VENDING, true);
        PackageManagerAdapter.enabledFlags.put(THIRD, true);

        GmsBmsCatalogue.catalogue.put(APP, new GmsBmsCatalogue.Entry(appId, true, 1, "app-fp"));
        GmsBmsCatalogue.catalogue.put(GMS, new GmsBmsCatalogue.Entry(gmsId, true, 100, gmsPin));
        GmsBmsCatalogue.catalogue.put(GSF, new GmsBmsCatalogue.Entry(gsfId, true, 101, gsfPin));
        GmsBmsCatalogue.catalogue.put(VENDING, new GmsBmsCatalogue.Entry(vendId, true, 102, vendPin));
        GmsBmsCatalogue.catalogue.put(THIRD, new GmsBmsCatalogue.Entry(thirdId, true, 200, "third-fp"));

        PackageManagerAdapter.admittedRecords.put(APP, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, appId, true, 1));
        PackageManagerAdapter.admittedRecords.put(GMS, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, gmsId, true, 100));
        PackageManagerAdapter.admittedRecords.put(GSF, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, gsfId, true, 101));
        PackageManagerAdapter.admittedRecords.put(VENDING, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, vendId, true, 102));
        PackageManagerAdapter.admittedRecords.put(THIRD, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, thirdId, true, 200));

        PackageManagerAdapter.nativeGmsUidMap.put(GMS_UID, new String[] {GMS, GSF});
        PackageManagerAdapter.ohBundleUidMap.put(GMS, GMS_UID);
        PackageManagerAdapter.ohBundleUidMap.put(GSF, GMS_UID);
        PackageManagerAdapter.ohBundleUidMap.put(VENDING, VENDING_UID);
        PackageManagerAdapter.ohBundleUidMap.put(THIRD, THIRD_UID);

        PackageManagerAdapter.throwOnSelfOnlyJson.add(THIRD);
        PackageManagerAdapter.throwOnSelfOnlyJson.add(OH_NATIVE);
        PackageManagerAdapter.throwOnSelfOnlyJson.add(GMS);
        PackageManagerAdapter.throwOnSelfOnlyJson.add(GSF);
        PackageManagerAdapter.throwOnSelfOnlyJson.add(VENDING);
        PackageManagerAdapter.ohAppJsonMap.put(APP, "{\"applicationInfo\":{\"codePath\":\"" + appApk.getPath() + "\",\"bundleType\":10}}");
        PackageManagerAdapter.ohAppJsonMap.put(THIRD, "{\"applicationInfo\":{\"codePath\":\"" + thirdApk.getPath() + "\",\"bundleType\":10}}");

        PackageParser.Package gmsParsed = makeParsedPkg(GMS, "act.SHARED", "svc.SHARED", "rcv.SHARED", "prv.SHARED", "com.google.android.gms.chimera", GMS, 20, "example.KEY");
        gmsParsed.baseCodePath = gmsBaseApk.getPath();
        gmsParsed.mSharedUserId = PackageManagerAdapter.GMS_SHARED_USER;
        gmsParsed.splitNames = new String[] {"config.arm64_v8a"};
        gmsParsed.splitCodePaths = new String[] {gmsSplitApk.getPath()};
        AndroidPackageResolver.apkFixtures.put(appApk.getPath(), makeParsedPkg(APP, "act.APP", "svc.APP", "example.REFRESH", "prv.APP", "auth.app", APP, 10, "example.KEY"));
        AndroidPackageResolver.apkFixtures.put(gmsApk.getPath(), gmsParsed);
        AndroidPackageResolver.apkFixtures.put(gmsBaseApk.getPath(), gmsParsed);
        PackageParser.Package gsfParsed = makeParsedPkg(GSF, "act.GSF", "svc.GSF", "rcv.GSF", "prv.GSF", "com.google.android.gsf.gservices", GSF, 5, null);
        gsfParsed.mSharedUserId = PackageManagerAdapter.GMS_SHARED_USER;
        AndroidPackageResolver.apkFixtures.put(gsfApk.getPath(), gsfParsed);
        AndroidPackageResolver.apkFixtures.put(vendApk.getPath(), makeParsedPkg(VENDING, "act.VENDING", "svc.VENDING", "rcv.VENDING", "prv.VENDING", "com.android.vending.prov", VENDING, 15, null));
        AndroidPackageResolver.apkFixtures.put(thirdApk.getPath(), makeParsedPkg(THIRD, "act.SHARED", "svc.SHARED", "rcv.SHARED", "prv.SHARED", "com.other.auth", THIRD, 1, "example.KEY"));

        AndroidPackageResolver.apkSignerBytes.put(gmsApk.getPath(), GMS_CERT_BYTES);
        AndroidPackageResolver.apkSignerBytes.put(gmsBaseApk.getPath(), GMS_CERT_BYTES);
        AndroidPackageResolver.apkSignerBytes.put(gsfApk.getPath(), GSF_CERT_BYTES);
        AndroidPackageResolver.apkSignerBytes.put(vendApk.getPath(), GSF_CERT_BYTES);

        AndroidPackageResolver.legacyApkByPkg.put(APP, appApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(GMS, gmsBaseApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(GSF, gsfApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(VENDING, vendApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(THIRD, thirdApk.getPath());
        AndroidPackageResolver.legacyUidByPkg.put(APP, APP_UID);
        AndroidPackageResolver.legacyUidByPkg.put(GMS, GMS_UID);
        AndroidPackageResolver.legacyUidByPkg.put(GSF, GMS_UID);
        AndroidPackageResolver.legacyUidByPkg.put(VENDING, VENDING_UID);
        AndroidPackageResolver.legacyUidByPkg.put(THIRD, THIRD_UID);

        if (appQueriesCore) {
            GmsModernMetadata.parsed.put(APP, makeModernPkg(APP, 1L, false, "auth.app", GMS, GSF, VENDING));
        } else {
            GmsModernMetadata.parsed.put(APP, makeModernPkg(APP, 1L, false, "auth.app"));
        }
        ParsedPackage gmsModern = makeModernPkg(GMS, 100L, false, "com.google.android.gms.chimera");
        ParsedPackage gsfModern = makeModernPkg(GSF, 101L, false, "com.google.android.gsf.gservices");
        ParsedPackage vendModern = makeModernPkg(VENDING, 102L, false, "com.android.vending.prov");
        ParsedPackage thirdModern = makeModernPkg(THIRD, 200L, false, "com.other.auth");
        GmsModernMetadata.parsed.put(GMS, gmsModern);
        GmsModernMetadata.parsed.put(GSF, gsfModern);
        GmsModernMetadata.parsed.put(VENDING, vendModern);
        GmsModernMetadata.parsed.put(THIRD, thirdModern);
        GmsModernMetadata.parsedByPath.put(gmsApk.getCanonicalPath(), gmsModern);
        GmsModernMetadata.parsedByPath.put(gmsBaseApk.getCanonicalPath(), gmsModern);
        GmsModernMetadata.parsedByPath.put(gsfApk.getCanonicalPath(), gsfModern);
        GmsModernMetadata.parsedByPath.put(vendApk.getCanonicalPath(), vendModern);
        GmsModernMetadata.parsedByPath.put(thirdApk.getCanonicalPath(), thirdModern);
        GmsModernMetadata.signingByPkg.put(GMS, new SigningDetails(new Signature[] { new Signature(GMS_CERT_BYTES) }));
        GmsModernMetadata.signingByPkg.put(GSF, new SigningDetails(new Signature[] { new Signature(GSF_CERT_BYTES) }));
        GmsModernMetadata.signingByPkg.put(VENDING, new SigningDetails(new Signature[] { new Signature(GSF_CERT_BYTES) }));
    }

    static void switchCaller(String pkg, int uid, boolean admitted) {
        GmsM403Runtime.self = GmsBmsCatalogue.catalogue.get(pkg).identity;
        ActivityThread.pkg = pkg;
        Process.uid = uid;
        Process.pid = 2001;
        Binder.callingUid = uid;
        Binder.callingPid = 2001;
        PackageManagerAdapter.coreCallerAdmitted = admitted;
        PackageManagerAdapter.throwOnSelfOnlyJson.remove(pkg);
    }

    public static void main(String[] args) throws Exception {
        System.out.println("M4C_RUNNER_STARTED");
        System.out.flush();
        try {
            runAll(args);
        } catch (SecurityException unexpected) {
            throw new AssertionError("FAIL: unexpected SecurityException: " + unexpected, unexpected);
        }
    }

    static void runAll(String[] args) throws Exception {
        tempDir = new File(args[0]);
        PackageManagerAdapter pm = new PackageManagerAdapter();

        // === F1: Non-core caller with <queries> to GMS/GSF/Vending ===
        setupWorld(true, true, true, true);
        List<ResolveInfo> acts = pm.queryIntentActivities(new Intent("act.SHARED").setPackage(GMS), null, 0, USER).getList();
        check(acts.size() == 1 && GMS.equals(acts.get(0).activityInfo.packageName), "F1 explicit visible GMS activity");
        // BLOCKER #1 (Codex R5): Verified split GMS MUST preserve splitNames/splitSourceDirs on foreign ApplicationInfo!
        String expectedGmsSplit = new File(new File(tempDir, "gms_cluster"), "split_config.arm64_v8a.apk").getPath();
        check(acts.get(0).activityInfo.applicationInfo.splitSourceDirs != null
                && acts.get(0).activityInfo.applicationInfo.splitSourceDirs.length == 1
                && expectedGmsSplit.equals(acts.get(0).activityInfo.applicationInfo.splitSourceDirs[0]),
                "F1+#1R5 verified split GMS preserves splitSourceDirs on ApplicationInfo");
        // Finding #1 (Codex R6): Foreign normalization MUST pass freshSplits=true so isolated-split cache never goes stale!
        check(AndroidPackageResolver.lastApplyFreshSplits,
                "F1+#1R6 foreign intent normalization requests freshSplits=true");
        // Finding #2 (Codex R6): Cold queryContentProviders on split GMS MUST preserve verified splitSourceDirs!
        AndroidPackageResolver.invalidate("");
        List<ProviderInfo> coldSplitProvs = pm.queryContentProviders(GMS, GMS_UID, 0, null).getList();
        check(coldSplitProvs.size() == 1
                && coldSplitProvs.get(0).applicationInfo.splitSourceDirs != null
                && coldSplitProvs.get(0).applicationInfo.splitSourceDirs.length == 1
                && expectedGmsSplit.equals(coldSplitProvs.get(0).applicationInfo.splitSourceDirs[0]),
                "F2+#2R6 cold queryContentProviders preserves verified splitSourceDirs for split GMS");
        // Finding #6 (Codex R6): Implicit resolveService MUST sort by priority descending (GSF 100 beats GMS 0)!
        PackageParser.Service gsfHiSvc = new PackageParser.Service();
        gsfHiSvc.owner = AndroidPackageResolver.apkFixtures.get(apkFile("gsf").getPath());
        gsfHiSvc.className = GSF + ".HighPrioService";
        gsfHiSvc.info.packageName = GSF; gsfHiSvc.info.name = gsfHiSvc.className; gsfHiSvc.info.applicationInfo = gsfHiSvc.owner.applicationInfo;
        IntentFilter gsfHiFilter = new IntentFilter("svc.PRIO"); gsfHiFilter.priority = 100;
        gsfHiSvc.intents.add(gsfHiFilter);
        gsfHiSvc.owner.services.add(gsfHiSvc);
        PackageParser.Service gmsLoSvc = new PackageParser.Service();
        gmsLoSvc.owner = AndroidPackageResolver.apkFixtures.get(new File(tempDir, "gms_cluster").getPath());
        gmsLoSvc.className = GMS + ".LowPrioService";
        gmsLoSvc.info.packageName = GMS; gmsLoSvc.info.name = gmsLoSvc.className; gmsLoSvc.info.applicationInfo = gmsLoSvc.owner.applicationInfo;
        IntentFilter gmsLoFilter = new IntentFilter("svc.PRIO"); gmsLoFilter.priority = 0;
        gmsLoSvc.intents.add(gmsLoFilter);
        gmsLoSvc.owner.services.add(gmsLoSvc);
        ResolveInfo prioWinner = pm.resolveService(new Intent("svc.PRIO"), null, 0, USER);
        check(prioWinner != null && GSF.equals(prioWinner.serviceInfo.packageName),
                "F1+#6R6 implicit resolveService picks higher-priority GSF (100) over earlier-discovered GMS (0)");
        check("/nonexistent/redacted/com.google.android.gms".equals(acts.get(0).activityInfo.applicationInfo.dataDir),
                "F1 GMS activity dataDir redacted: " + acts.get(0).activityInfo.applicationInfo.dataDir);
        check(pm.resolveIntent(new Intent("act.SHARED").setPackage(GMS), null, 0, USER) != null, "F1 resolveIntent visible GMS");
        List<ResolveInfo> compActs = pm.queryIntentActivities(new Intent().setComponent(new ComponentName(GMS, GMS + ".MainActivity")), null, 0, USER).getList();
        check(compActs.size() == 1, "F1 explicit GMS ComponentName activity");
        List<ResolveInfo> svcs = pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, USER).getList();
        check(svcs.size() == 1 && GMS.equals(svcs.get(0).serviceInfo.packageName), "F1 explicit visible GMS service");
        check(pm.resolveService(new Intent("svc.SHARED").setPackage(GMS), null, 0, USER) != null, "F1 resolveService visible GMS");
        List<ResolveInfo> rcvs = pm.queryIntentReceivers(new Intent("rcv.SHARED").setPackage(GMS), null, 0, USER).getList();
        check(rcvs.size() == 1 && GMS.equals(rcvs.get(0).activityInfo.packageName), "F1 explicit visible GMS receiver");
        List<ResolveInfo> prvs = pm.queryIntentContentProviders(new Intent("prv.SHARED").setPackage(GMS), null, 0, USER).getList();
        check(prvs.size() == 1 && GMS.equals(prvs.get(0).providerInfo.packageName), "F1 explicit visible GMS provider");

        // Invisible third-party explicit queries: empty / null, NEVER throw SecurityException, NEVER leak via BMS fallback!
        AndroidPackageResolver.sApkPathByPkg.put(THIRD, apkFile("third").getPath());
        AndroidPackageResolver.sKnownClusters.add(apkFile("third").getPath());
        PackageManagerAdapter.ohAbilityJsonMap.put(THIRD, "[{\"bundleName\":\"" + THIRD + "\",\"name\":\"MainAbility\"}]");
        ResolveInfo thirdBmsSvc = new ResolveInfo();
        thirdBmsSvc.serviceInfo = new ServiceInfo();
        thirdBmsSvc.serviceInfo.packageName = THIRD;
        PackageManagerAdapter.ohBundleJsonMap.put(THIRD, "THIRD_BMS_SVC");
        PackageInfoBuilder.ohServiceResults.put("THIRD_BMS_SVC", Collections.singletonList(thirdBmsSvc));
        int abilityQueriesBefore = PackageManagerAdapter.ohAbilityQueries;
        check(pm.queryIntentActivities(new Intent("act.SHARED").setPackage(THIRD), null, 0, USER).getList().isEmpty(), "F1 explicit invisible THIRD activity empty");
        check(PackageManagerAdapter.ohAbilityQueries == abilityQueriesBefore, "F1 explicit invisible THIRD never hits OH BMS fallback");
        check(pm.resolveIntent(new Intent("act.SHARED").setPackage(THIRD), null, 0, USER) == null, "F1 resolveIntent invisible THIRD null");
        check(pm.queryIntentServices(new Intent("svc.SHARED").setPackage(THIRD), null, 0, USER).getList().isEmpty(), "F1 explicit invisible THIRD service empty");
        check(pm.resolveService(new Intent("svc.SHARED").setPackage(THIRD), null, 0, USER) == null, "F1 resolveService invisible THIRD null");
        check(pm.queryIntentReceivers(new Intent("rcv.SHARED").setPackage(THIRD), null, 0, USER).getList().isEmpty(), "F1 explicit invisible THIRD receiver empty");
        check(pm.queryIntentContentProviders(new Intent("prv.SHARED").setPackage(THIRD), null, 0, USER).getList().isEmpty(), "F1 explicit invisible THIRD provider empty");

        // Finding #1 (Codex): Hidden non-core Android activity returned in implicit OH BMS fallback under visibility=1
        // has isAndroidBundle == null (unknown) and !safeM403Visible -> MUST BE DROPPED (fail-closed)!
        PackageManagerAdapter.throwOnSelfOnlyJson.add("com.example.hidden");
        PackageManagerAdapter.ohAbilityJsonMap.put("act.HOME_HIDDEN", "[{\"bundleName\":\"com.example.hidden\",\"name\":\"HomeAbility\"}]");
        check(pm.queryIntentActivities(new Intent("act.HOME_HIDDEN"), null, 0, USER).getList().isEmpty(),
                "F1 unknown-type hidden Android row dropped from OH fallback under visibility=1");
        int beforeHiddenIsAndroid = PackageManagerAdapter.selfOnlyJsonReads;
        check(pm.isAndroidBundle("com.example.hidden") == null, "F1 isAndroidBundle(hidden) null");
        check(PackageManagerAdapter.selfOnlyJsonReads == beforeHiddenIsAndroid,
                "F1 isAndroidBundle never hit self-only JSON for foreign com.example.hidden");
        check(Boolean.TRUE.equals(pm.isAndroidBundle(GMS)), "F1 isAndroidBundle(GMS) TRUE when visible");

        // Implicit queries discover admitted GMS even with cold sKnownClusters, and exclude invisible THIRD!
        AndroidPackageResolver.invalidate("");
        List<ResolveInfo> impActs = pm.queryIntentActivities(new Intent("act.SHARED"), null, 0, USER).getList();
        check(impActs.size() == 1 && GMS.equals(impActs.get(0).activityInfo.packageName), "F1 implicit activity finds GMS without THIRD");
        List<ResolveInfo> impSvcs = pm.queryIntentServices(new Intent("svc.SHARED"), null, 0, USER).getList();
        check(impSvcs.size() == 1 && GMS.equals(impSvcs.get(0).serviceInfo.packageName), "F1 implicit service finds GMS without THIRD");
        List<ResolveInfo> impRcvs = pm.queryIntentReceivers(new Intent("rcv.SHARED"), null, 0, USER).getList();
        check(impRcvs.size() == 1 && GMS.equals(impRcvs.get(0).activityInfo.packageName), "F1 implicit receiver finds GMS without THIRD");
        List<ResolveInfo> impPrvs = pm.queryIntentContentProviders(new Intent("prv.SHARED"), null, 0, USER).getList();
        check(impPrvs.size() == 1 && GMS.equals(impPrvs.get(0).providerInfo.packageName), "F1 implicit provider finds GMS without THIRD");

        // Finding #4 (Codex): Monolithic GMS v1 parsed, THEN v2 (without act.SHARED, new updateTime) commits
        // BEFORE buildResolveInfo -> pre-parse foreignBefore (v1) != current (v2) -> MUST DROP (never return v1 under v2)!
        AndroidPackageResolver.onAfterParseHook = () -> {
            PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                    GMS, GMS_UID, OH_USER, 1002L, PackageManagerAdapter.d2Installations.get(GMS).codePath(), pinFor(GMS), 20, 999, 101));
        };
        check(pm.queryIntentActivities(new Intent("act.SHARED").setPackage(GMS), null, 0, USER).getList().isEmpty(),
                "F1 monolithic v1->v2 update right after parse dropped cleanly");
        // Also commit v2 AFTER parseAdmittedForeignPackage returns v1 and BEFORE buildResolveInfo starts!
        setupWorld(true, true, true, true);
        AndroidPackageResolver.onBeforeMatchHook = () -> {
            PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                    GMS, GMS_UID, OH_USER, 1002L, PackageManagerAdapter.d2Installations.get(GMS).codePath(), pinFor(GMS), 20, 998, 101));
        };
        check(pm.queryIntentActivities(new Intent("act.SHARED").setPackage(GMS), null, 0, USER).getList().isEmpty(),
                "F1+#4 monolithic v1->v2 update after parse and before buildResolveInfo dropped cleanly");

        // Concurrent drift during normalize inside buildResolveInfo -> dropped cleanly
        setupWorld(true, true, true, true);
        AndroidPackageResolver.onNormalizeHook = () -> {
            PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                    GMS, GMS_UID, OH_USER, 1002L, PackageManagerAdapter.d2Installations.get(GMS).codePath(), pinFor(GMS), 20, 999, 100));
        };
        check(pm.queryIntentActivities(new Intent("act.SHARED").setPackage(GMS), null, 0, USER).getList().isEmpty(),
                "F1 concurrent drift in buildResolveInfo dropped cleanly");

        // Finding (a) + Finding #2 (Codex R3):
        // 1) Core caller querying genuine OH-native (ABSENT from Android admitted records) succeeds.
        // 2) Core caller querying implicit MAIN/HOME with visibility=0 when BMS returns an Android HOME row whose
        //    admitted read returns READ_FAILED MUST NOT fabricate an OH-native match and MUST NOT throw!
        setupWorld(true, true, true, true);
        switchCaller(GMS, GMS_UID, true);
        GmsM403Flags.visibility = false;
        PackageManagerAdapter.ohAbilityJsonMap.put(OH_NATIVE, "[{\"bundleName\":\"" + OH_NATIVE + "\",\"name\":\"SettingsAbility\"}]");
        List<ResolveInfo> coreOhActs = pm.queryIntentActivities(new Intent("act.OH").setPackage(OH_NATIVE), null, 0, USER).getList();
        check(coreOhActs.size() == 1 && OH_NATIVE.equals(coreOhActs.get(0).activityInfo.packageName),
                "F1(a) core caller real PackageInfoBuilder OH-native activity fallback");
        ResolveInfo ohSvc = new ResolveInfo();
        ohSvc.serviceInfo = new ServiceInfo();
        ohSvc.serviceInfo.packageName = OH_NATIVE;
        PackageManagerAdapter.ohBundleJsonMap.put(OH_NATIVE, "OH_SVC_JSON");
        PackageInfoBuilder.ohServiceResults.put("OH_SVC_JSON", Collections.singletonList(ohSvc));
        List<ResolveInfo> coreOhSvcs = pm.queryIntentServices(new Intent("svc.OH").setPackage(OH_NATIVE), null, 0, USER).getList();
        check(coreOhSvcs.size() == 1 && OH_NATIVE.equals(coreOhSvcs.get(0).serviceInfo.packageName),
                "F1(a) core caller OH-native service fallback");

        // READ_FAILED on Android HOME row under D2=1, visibility=0, GMS caller -> MUST return empty, NEVER OH match or throw!
        PackageManagerAdapter.readFailOnAdmittedRead.add("com.example.androidhome");
        PackageManagerAdapter.ohAbilityJsonMap.put("android.intent.action.MAIN",
                "[{\"bundleName\":\"com.example.androidhome\",\"name\":\"HomeAbility\"}]");
        List<ResolveInfo> readFailHome = pm.queryIntentActivities(new Intent("android.intent.action.MAIN"), null, 0, USER).getList();
        check(readFailHome.isEmpty(), "F1+#2R3 READ_FAILED Android HOME row MUST NOT become OH-native match");
        // Direct PackageInfoBuilder.activityInfoFromAbility on READ_FAILED under admitted route -> fail-closed IllegalStateException (not SecurityException)
        boolean assertOhFailedClosed = false;
        try {
            PackageInfoBuilder.activityInfoFromAbility(
                    new org.json.JSONObject("{\"name\":\"HomeAbility\"}"), "com.example.androidhome", null,
                    PackageManagerAdapter.packageReadRoute());
        } catch (IllegalStateException expected) {
            assertOhFailedClosed = true;
        }
        check(assertOhFailedClosed, "F1+#2R3 assertOhNative fails closed with IllegalStateException on READ_FAILED");
        // Defense-in-depth at PackageManagerAdapter.queryIntentActivities: even if admitted read flips from ABSENT to
        // READ_FAILED right after PackageInfoBuilder accepted a row, isAndroidBundle == null under route.admitted() drops it!
        PackageManagerAdapter.readFailOnAdmittedRead.remove("com.example.androidhome");
        PackageManagerAdapter.ohAbilityJsonMap.put("act.RACE_HOME",
                "[{\"bundleName\":\"com.example.racehome\",\"name\":\"HomeAbility\"}]");
        // Flip racehome to READ_FAILED after resolveInfosFromAbilityInfos's 2 checks (canResolveForFallback + assertOhNative)!
        PackageManagerAdapter.readFailAfterN.put("com.example.racehome", 2);
        List<ResolveInfo> raceHome = pm.queryIntentActivities(new Intent("act.RACE_HOME"), null, 0, USER).getList();
        check(raceHome.isEmpty(), "F1+#2R3 defense-in-depth drops null isAndroidBundle row when route.admitted() && !visibility");

        // Finding #3 (Codex R3): Cold GMS implicit queryIntentServices("example.NO_MATCH") while BMS returns READ_FAILED
        // for GMS itself -> MUST return empty list, NOT throw SecurityException!
        setupWorld(true, true, true, true);
        switchCaller(GMS, GMS_UID, true);
        AndroidPackageResolver.invalidate("");
        PackageManagerAdapter.readFailOnAdmittedRead.add(GMS);
        List<ResolveInfo> coldUnmatched = pm.queryIntentServices(new Intent("example.NO_MATCH"), null, 0, USER).getList();
        check(coldUnmatched.isEmpty(), "F1+#3R3 cold implicit query with self READ_FAILED returns empty without throwing");

        // Finding #6 (Codex R3): Split GMS APK disappears AFTER parse and BEFORE final revalidation while BMS record stays
        // 100% unchanged -> ALL THREE (buildResolveInfo, resolveContentProvider, getProvidersForProcess) MUST reject!
        setupWorld(true, true, true, true);
        File splitFile = new File(new File(tempDir, "gms_cluster"), "split_config.arm64_v8a.apk");
        check(splitFile.exists(), "F1+#6R3 split file exists before parse");
        AndroidPackageResolver.onNormalizeHook = () -> { splitFile.delete(); };
        check(pm.queryIntentActivities(new Intent("act.SHARED").setPackage(GMS), null, 0, USER).getList().isEmpty(),
                "F1+#6R3 disappearing split with unchanged BMS rejected in buildResolveInfo");
        splitFile.createNewFile();
        GmsM403Flags.content = false;
        AndroidPackageResolver.onNormalizeHook = () -> { splitFile.delete(); };
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER) == null,
                "F3+#6R3 disappearing split with unchanged BMS rejected in resolveContentProvider");
        splitFile.createNewFile();
        AndroidPackageResolver.onNormalizeHook = () -> { splitFile.delete(); };
        check(pm.queryContentProviders(GMS, GMS_UID, 0, null).getList().isEmpty(),
                "F2+#6R3 disappearing split with unchanged BMS rejected in getProvidersForProcess");
        splitFile.createNewFile();

        // BLOCKER #1 (Codex R4): Monolithic pinned GMS codePath=/pkg/base.apk with an unverified /pkg/split_extra.apk
        // beside it MUST NOT attach split_extra.apk to ApplicationInfo.splitSourceDirs!
        setupWorld(true, true, true, true);
        File monoDir = new File(tempDir, "gms_mono");
        monoDir.mkdirs();
        File monoBase = new File(monoDir, "base.apk");
        if (!monoBase.exists()) monoBase.createNewFile();
        File unsignedExtra = new File(monoDir, "split_extra.apk");
        if (!unsignedExtra.exists()) unsignedExtra.createNewFile();
        BmsInstallationIdentity monoGmsId = new BmsInstallationIdentity(GMS, GMS_UID, 20, 20, monoBase.getPath(), pinFor(GMS));
        PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                GMS, GMS_UID, OH_USER, 1002L, monoBase.getPath(), pinFor(GMS), 20, 20, 100));
        GmsBmsCatalogue.catalogue.put(GMS, new GmsBmsCatalogue.Entry(monoGmsId, true, 100, pinFor(GMS)));
        PackageParser.Package monoParsed = makeParsedPkg(GMS, "act.SHARED", "svc.SHARED", "rcv.SHARED", "prv.SHARED",
                "com.google.android.gms.chimera", GMS, 20, "example.KEY");
        monoParsed.baseCodePath = monoBase.getPath();
        monoParsed.splitNames = null; // monolithic parse verified ONLY base.apk
        AndroidPackageResolver.apkFixtures.put(monoBase.getPath(), monoParsed);
        AndroidPackageResolver.apkSignerBytes.put(monoBase.getPath(), GMS_CERT_BYTES);
        List<ResolveInfo> monoActs = pm.queryIntentActivities(new Intent("act.SHARED").setPackage(GMS), null, 0, USER).getList();
        check(monoActs.size() == 1, "F1+#1R4 monolithic pinned GMS still resolves");
        check(monoActs.get(0).activityInfo.applicationInfo.splitSourceDirs == null
                && monoActs.get(0).activityInfo.applicationInfo.splitNames == null,
                "F1+#1R4 unverified sibling split_extra.apk MUST NOT be attached to foreign ApplicationInfo");

        // === F2: getPackagesForUid / getNameForUid / foreignPackagesForUid / queryContentProviders ===
        setupWorld(true, true, true, true);
        String[] gmsPkgs = pm.getPackagesForUid(GMS_UID);
        check(gmsPkgs != null && Arrays.asList(gmsPkgs).contains(GMS) && Arrays.asList(gmsPkgs).contains(GSF),
                "F2 visible GMS+GSF shared UID");
        check((PackageManagerAdapter.GMS_SHARED_USER + ":" + (GMS_UID % 200000)).equals(pm.getNameForUid(GMS_UID)),
                "F2 getNameForUid visible GMS shared UID");
        String[] vendPkgs = pm.getPackagesForUid(VENDING_UID);
        check(vendPkgs != null && vendPkgs.length == 1 && VENDING.equals(vendPkgs[0]), "F2 visible Vending UID");
        check(VENDING.equals(pm.getNameForUid(VENDING_UID)), "F2 getNameForUid visible Vending");
        check(pm.getPackagesForUid(THIRD_UID) == null, "F2 invisible THIRD UID null");
        check(pm.getNameForUid(THIRD_UID) == null, "F2 getNameForUid invisible THIRD null");

        // Finding #5 (Codex): AOSP queryContentProviders filters!
        // 1) processName == null, uid == -1, metaDataKey == "example.KEY" -> returns visible caller-user providers declaring example.KEY (APP + GMS), excludes GSF (no key) & THIRD (invisible)!
        //    And strips metaData because GET_META_DATA flag was 0!
        List<ProviderInfo> allKeyProvs = pm.queryContentProviders(null, -1, 0, "example.KEY").getList();
        check(allKeyProvs.size() == 2, "F2+#5 queryContentProviders(null,-1,0,example.KEY) returns APP+GMS, got " + allKeyProvs.size());
        check(GMS.equals(allKeyProvs.get(0).packageName) && APP.equals(allKeyProvs.get(1).packageName), "F2+#5 initOrder desc");
        check(allKeyProvs.get(0).metaData == null && allKeyProvs.get(1).metaData == null, "F2+#5 strips metaData when GET_META_DATA absent");
        check(allKeyProvs.get(0).applicationInfo.metaData == null && allKeyProvs.get(1).applicationInfo.metaData == null,
                "F2+#4R3 strips applicationInfo.metaData when GET_META_DATA absent");
        check("/nonexistent/redacted/com.google.android.gms".equals(allKeyProvs.get(0).applicationInfo.dataDir), "F2+#5 redacts GMS dataDir");
        // 2) processName == GMS, uid == GMS_UID, absent metaDataKey -> MUST return empty!
        check(pm.queryContentProviders(GMS, GMS_UID, 0, "absent.KEY").getList().isEmpty(),
                "F2+#5 queryContentProviders excludes matching proc/uid when metaDataKey absent");
        // 3) processName == GMS, uid == GMS_UID, matching metaDataKey -> returns GMS provider
        List<ProviderInfo> gmsOnly = pm.queryContentProviders(GMS, GMS_UID, 0, "example.KEY").getList();
        check(gmsOnly.size() == 1 && GMS.equals(gmsOnly.get(0).packageName), "F2+#5 queryContentProviders matching proc+uid+key");
        // 4) processName == null, uid == -1, metaDataKey == null -> returns all visible (APP, GMS, GSF, VENDING; NOT THIRD!)
        List<ProviderInfo> allVis = pm.queryContentProviders(null, -1, 0, null).getList();
        check(allVis.size() == 4, "F2+#5 queryContentProviders(null,-1,0,null) returns all 4 visible providers, got " + allVis.size());
        check(pm.queryContentProviders(THIRD, THIRD_UID, 0, null).getList().isEmpty(), "F2 queryContentProviders invisible THIRD empty");

        // Unpinned/re-signed GMS & GSF MUST NOT leak in getPackagesForUid / getNameForUid / queryContentProviders
        setupWorld(true, false, false, true);
        check(pm.getPackagesForUid(GMS_UID) == null, "F2 unpinned GMS+GSF blocked in getPackagesForUid");
        check(pm.getNameForUid(GMS_UID) == null, "F2 unpinned GMS+GSF blocked in getNameForUid");
        check(pm.queryContentProviders(GMS, GMS_UID, 0, null).getList().isEmpty(), "F2 unpinned GMS blocked in queryContentProviders");

        // Partially pinned (GMS pinned, GSF re-signed) -> only GMS returned;
        // 1) Shared UID allocated in OH BMS (sharedUserAllocatedUid == GMS_UID) with null native group lookup -> com.google.uid.shared:10010 (Codex R3 #5)
        // 2) Standalone GMS install (OH shared-UID off, sharedUserAllocatedUid == -1) -> com.google.android.gms (Codex R4 #4)
        setupWorld(true, true, false, true);
        String[] partialGms = pm.getPackagesForUid(GMS_UID);
        check(partialGms != null && partialGms.length == 1 && GMS.equals(partialGms[0]), "F2 only pinned GMS returned when GSF re-signed");
        PackageManagerAdapter.nativeGmsUidMap.clear();
        PackageManagerAdapter.sharedUserAllocatedUid = GMS_UID;
        check((PackageManagerAdapter.GMS_SHARED_USER + ":" + (GMS_UID % 200000)).equals(pm.getNameForUid(GMS_UID)),
                "F2+#5R3 single visible shared-UID GMS with null native group lookup returns shared UID name");
        PackageManagerAdapter.sharedUserAllocatedUid = -1;
        check(GMS.equals(pm.getNameForUid(GMS_UID)),
                "F2+#4R4 standalone GMS install with shared-UID off returns package name, not shared UID");

        // Finding #5 (Codex R4): In a core process, one READ_FAILED package in catalogue MUST NOT truncate
        // queryContentProviders(null, -1, 0, null) or skip the healthy package or bypass the final initOrder sort!
        setupWorld(true, true, true, true);
        switchCaller(GMS, GMS_UID, true);
        GmsModernMetadata.parsed.put(GMS, makeModernPkg(GMS, 100L, false, "com.google.android.gms.chimera", APP, THIRD));
        // Catalogue order: APP (initOrder 10), GMS (initOrder 20), GSF (5), VENDING (15), THIRD (READ_FAILED!)
        // Put THIRD BEFORE APP in catalogue order so if THIRD throws without per-pkg catch, APP is skipped & sort bypassed!
        GmsBmsCatalogue.catalogue.clear();
        BmsInstallationIdentity gId = PackageManagerAdapter.admittedRecords.get(GMS).identity();
        BmsInstallationIdentity tId = PackageManagerAdapter.admittedRecords.get(THIRD).identity();
        BmsInstallationIdentity aId = PackageManagerAdapter.admittedRecords.get(APP).identity();
        GmsBmsCatalogue.catalogue.put(GMS, new GmsBmsCatalogue.Entry(gId, true, 100, pinFor(GMS)));
        GmsBmsCatalogue.catalogue.put(THIRD, new GmsBmsCatalogue.Entry(tId, true, 200, "third-fp"));
        GmsBmsCatalogue.catalogue.put(APP, new GmsBmsCatalogue.Entry(aId, true, 1, "app-fp"));
        PackageManagerAdapter.readFailOnAdmittedRead.add(THIRD);
        // Also make APP have higher initOrder (50) than GMS (20) so sorting is verified!
        AndroidPackageResolver.apkFixtures.get(aId.codePath).providers.get(0).info.initOrder = 50;
        List<ProviderInfo> resilientProvs = pm.queryContentProviders(null, -1, 0, null).getList();
        check(resilientProvs.size() == 2 && APP.equals(resilientProvs.get(0).packageName) && GMS.equals(resilientProvs.get(1).packageName),
                "F2+#5R4 READ_FAILED middle package skips only itself, preserves healthy APP, and sorts by initOrder desc");

        // Finding #5 (Codex R5): Reinstall Vending at VENDING_UID+1 after UID membership read and before provider metadata
        // fetch -> queryContentProviders(VENDING, VENDING_UID, 0, null) MUST reject the mismatched UID!
        setupWorld(true, true, true, true);
        AndroidPackageResolver.onNormalizeHook = () -> {
            BmsInstallationIdentity movedVend = new BmsInstallationIdentity(
                    VENDING, VENDING_UID + 1, 22, 999, PackageManagerAdapter.d2Installations.get(VENDING).codePath(), pinFor(VENDING));
            PackageManagerAdapter.d2Installations.put(VENDING, new PackageManagerAdapter.D2Installation(
                    VENDING, VENDING_UID + 1, OH_USER, 1004L, movedVend.codePath, pinFor(VENDING), 22, 999, 102));
        };
        check(pm.queryContentProviders(VENDING, VENDING_UID, 0, null).getList().isEmpty(),
                "F2+#5R5 queryContentProviders drops provider when package reinstalled under different UID");
        // Also when Vending is reinstalled at VENDING_UID+1 right after visiblePackagesForUid(VENDING_UID) returns:
        setupWorld(true, true, true, true);
        PackageManagerAdapter.vendUidFlipCountdown = 3;
        check(pm.queryContentProviders(VENDING, VENDING_UID, 0, null).getList().isEmpty(),
                "F2+#5R5 queryContentProviders checks pi.applicationInfo.uid == uid after UID lookup");

        // Non-core WITHOUT <queries> -> GMS/GSF/Vending invisible in UID APIs
        setupWorld(false, true, true, true);
        check(pm.getPackagesForUid(GMS_UID) == null, "F2 no-queries blocks GMS UID");
        check(pm.getNameForUid(GMS_UID) == null, "F2 no-queries blocks GMS getNameForUid");
        check(pm.getPackagesForUid(VENDING_UID) == null, "F2 no-queries blocks Vending UID");
        check(pm.getNameForUid(VENDING_UID) == null, "F2 no-queries blocks Vending getNameForUid");

        // Finding #2 (Codex): Core Vending caller queries APP (visible via <queries>) vs THIRD (hidden!)
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, false, "com.android.vending.prov", APP));
        String[] vendToApp = pm.getPackagesForUid(APP_UID);
        check(vendToApp != null && vendToApp.length == 1 && APP.equals(vendToApp[0]), "F2 core Vending resolves visible APP UID");
        check(APP.equals(pm.getNameForUid(APP_UID)), "F2 core Vending getNameForUid visible APP");
        check(pm.getPackagesForUid(THIRD_UID) == null, "F2+#2 core Vending MUST NOT see hidden THIRD UID in getPackagesForUid");
        check(pm.getNameForUid(THIRD_UID) == null, "F2+#2 core Vending MUST NOT see hidden THIRD UID in getNameForUid");

        // Unscoped remote caller returns null with ZERO catalogue reads
        int catBefore = PackageManagerAdapter.catalogueReads;
        Binder.callingUid = APP_UID;
        Binder.callingPid = 9999;
        D2OperationPermission.scoped = false;
        check(pm.getPackagesForUid(APP_UID) == null, "F2 unscoped remote caller null");
        check(pm.getNameForUid(APP_UID) == null, "F2 unscoped remote getNameForUid null");
        check(PackageManagerAdapter.catalogueReads == catBefore, "F2 unscoped remote zero catalogue reads");

        // === F3: resolveContentProvider (content=1 & content=0) ===
        setupWorld(true, true, true, true);
        ProviderInfo gmsPi = pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER);
        check(gmsPi != null && GMS.equals(gmsPi.packageName), "F3 content=1 resolves visible GMS authority");
        check("/nonexistent/redacted/com.google.android.gms".equals(gmsPi.applicationInfo.dataDir), "F3 content=1 redacts GMS dataDir");
        // Finding #3 (Codex R4): content=1 resolveContentProvider MUST honor caller flags (AOSP PackageInfoUtils:754-763)!
        check(gmsPi.metaData == null && gmsPi.applicationInfo.metaData == null,
                "F3+#3R4 content=1 flags=0 strips provider.metaData and applicationInfo.metaData");
        check(gmsPi.uriPermissionPatterns == null, "F3+#3R4 content=1 flags=0 strips uriPermissionPatterns");
        check(gmsPi.pathPermissions != null && gmsPi.pathPermissions.length == 1, "F3+#3R4 content=1 keeps pathPermissions");
        ProviderInfo gmsPiWithFlags = pm.resolveContentProvider("com.google.android.gms.chimera",
                PackageManager.GET_META_DATA | PackageManager.GET_URI_PERMISSION_PATTERNS, USER);
        check(gmsPiWithFlags != null && gmsPiWithFlags.metaData != null && gmsPiWithFlags.metaData.containsKey("example.KEY"),
                "F3+#3R4 content=1 with GET_META_DATA returns provider.metaData");
        check(gmsPiWithFlags.uriPermissionPatterns != null && gmsPiWithFlags.uriPermissionPatterns.length == 1,
                "F3+#3R4 content=1 with GET_URI_PERMISSION_PATTERNS returns uriPermissionPatterns");
        // Finding #2 (Codex R5) + Finding #3 (Codex R6): content=1 honors MATCH_SYSTEM_ONLY, MATCH_DIRECT_BOOT_AWARE/UNAWARE, splitName, and MATCH_DISABLED_COMPONENTS!
        check(pm.resolveContentProvider("com.google.android.gms.chimera", PackageManager.MATCH_SYSTEM_ONLY, USER) == null,
                "F3+#2R5 content=1 MATCH_SYSTEM_ONLY rejects data-installed GMS provider");
        setupWorld(true, true, true, true);
        ParsedPackage gmsSplitProv = makeModernPkg(GMS, 100L, false, "com.google.android.gms.chimera");
        gmsSplitProv.providers.get(0).splitName = "feature_chimera";
        gmsSplitProv.providers.get(0).directBootAware = false;
        GmsModernMetadata.parsed.put(GMS, gmsSplitProv);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), gmsSplitProv);
        GmsModernMetadata.parsedByPath.put(new File(new File(tempDir, "gms_cluster"), "base.apk").getCanonicalPath(), gmsSplitProv);
        check(pm.resolveContentProvider("com.google.android.gms.chimera", PackageManager.MATCH_DIRECT_BOOT_AWARE, USER) == null,
                "F3+#3R6 content=1 MATCH_DIRECT_BOOT_AWARE rejects directBootAware=false provider");
        ProviderInfo dbUnaware = pm.resolveContentProvider("com.google.android.gms.chimera", PackageManager.MATCH_DIRECT_BOOT_UNAWARE, USER);
        check(dbUnaware != null && "feature_chimera".equals(dbUnaware.splitName),
                "F3+#3R6 content=1 MATCH_DIRECT_BOOT_UNAWARE matches and preserves splitName");
        // Finding #4 (Codex R6): Unreadable GSF APK MUST reject GMS winning com.google.android.gsf.gservices (potential collision)
        // while still allowing caller's own auth.app!
        setupWorld(true, true, true, true);
        ParsedPackage gmsGservices = makeModernPkg(GMS, 100L, false, "com.google.android.gsf.gservices");
        GmsModernMetadata.parsed.put(GMS, gmsGservices);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), gmsGservices);
        GmsModernMetadata.parsedByPath.put(new File(new File(tempDir, "gms_cluster"), "base.apk").getCanonicalPath(), gmsGservices);
        GmsModernMetadata.parsed.remove(GSF);
        GmsModernMetadata.parsedByPath.remove(apkFile("gsf").getCanonicalPath());
        check(pm.resolveContentProvider("com.google.android.gsf.gservices", 0, USER) == null,
                "F3+#4R6 unreadable GSF blocks GMS from resolving gservices authority without proving no collision");
        check(pm.resolveContentProvider("auth.app", 0, USER) != null,
                "F3+#4R6 unreadable GSF still allows caller's own auth.app");
        setupWorld(true, true, true, true);
        ParsedPackage gmsDisabledComp = makeModernPkg(GMS, 100L, false, "com.google.android.gms.disabled");
        gmsDisabledComp.providers.get(0).enabled = false;
        GmsModernMetadata.parsed.put(GMS, gmsDisabledComp);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), gmsDisabledComp);
        GmsModernMetadata.parsedByPath.put(new File(new File(tempDir, "gms_cluster"), "base.apk").getCanonicalPath(), gmsDisabledComp);
        check(pm.resolveContentProvider("com.google.android.gms.disabled", 0, USER) == null,
                "F3+#2R5 content=1 flags=0 drops disabled GMS provider component");
        ProviderInfo disabledMatch = pm.resolveContentProvider("com.google.android.gms.disabled",
                PackageManager.MATCH_DISABLED_COMPONENTS, USER);
        check(disabledMatch != null && GMS.equals(disabledMatch.packageName),
                "F3+#2R5 content=1 MATCH_DISABLED_COMPONENTS returns disabled GMS provider component");
        // Finding #3 (Codex R5): Monolithic file codePath=/pkg/base.apk with stale /pkg/split_extra.apk beside it
        // MUST parse base.apk (NOT directory /pkg), so the valid provider succeeds!
        setupWorld(true, true, true, true);
        File monoProvDir = new File(tempDir, "gms_mono_prov");
        monoProvDir.mkdirs();
        File monoProvBase = new File(monoProvDir, "base.apk");
        if (!monoProvBase.exists()) monoProvBase.createNewFile();
        File staleSibling = new File(monoProvDir, "split_extra.apk");
        if (!staleSibling.exists()) staleSibling.createNewFile();
        PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                GMS, GMS_UID, OH_USER, 1002L, monoProvBase.getPath(), pinFor(GMS), 20, 20, 100));
        ParsedPackage monoProvModern = makeModernPkg(GMS, 100L, false, "com.google.android.gms.mono");
        GmsModernMetadata.parsed.put(GMS, monoProvModern);
        GmsModernMetadata.parsedByPath.put(monoProvBase.getCanonicalPath(), monoProvModern);
        ProviderInfo monoProv = pm.resolveContentProvider("com.google.android.gms.mono", 0, USER);
        check(monoProv != null && GMS.equals(monoProv.packageName),
                "F3+#3R5 monolithic codePath file ignores stale sibling split_extra.apk in readPinnedForeign");
        setupWorld(true, true, true, true);

        GmsProviderDirectory.Resolved resolvedGms = GmsProviderDirectory.resolve("com.google.android.gms.chimera");
        check(resolvedGms != null, "F3 GmsProviderDirectory.resolve returns Resolved");
        resolvedGms.requireEnabledCurrent();
        PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                GMS, GMS_UID, OH_USER, 1002L, PackageManagerAdapter.d2Installations.get(GMS).codePath(), pinFor(GMS), 20, 777, 100));
        boolean threwDrift = false;
        try { resolvedGms.requireEnabledCurrent(); } catch (SecurityException expected) { threwDrift = true; }
        check(threwDrift, "F3 requireEnabledCurrent catches foreignCore drift");

        // Finding #1 (Codex R3) + Finding #2 & #6 (Codex R4): REAL GmsModernMetadata.readPinnedForeign checks:
        // (a) different-signer valid APK rejected on resolve & requireEnabledCurrent,
        // (b) same-signer wrong-version APK (BMS v200 vs APK v199) rejected,
        // (c) post-parse APK cluster mutation during readPinnedForeign rejected!
        setupWorld(true, true, true, true);
        GmsProviderDirectory.Resolved resolvedBeforeSwap = GmsProviderDirectory.resolve("com.google.android.gms.chimera");
        check(resolvedBeforeSwap != null, "F3+#1R3 resolve succeeds with matching GMS signer");
        // Invalidate cache by changing split file mtime/content or deleting+recreating so real readPinnedForeign re-parses
        File gmsSplitSwap = new File(new File(tempDir, "gms_cluster"), "split_config.arm64_v8a.apk");
        java.nio.file.Files.writeString(gmsSplitSwap.toPath(), "swapped-apk-bytes");
        GmsModernMetadata.signingByPkg.put(GMS, new SigningDetails(new Signature[] {
                new Signature("different-valid-signer-cert".getBytes(java.nio.charset.StandardCharsets.UTF_8)) }));
        boolean threwSwap = false;
        try { resolvedBeforeSwap.requireEnabledCurrent(); } catch (SecurityException expected) { threwSwap = true; }
        check(threwSwap, "F3+#1R3 requireEnabledCurrent rejects post-resolve APK signer swap with unchanged BMS");
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER) == null,
                "F3+#1R3 content=1 rejects validly signed APK with different signer");
        check(pm.resolveContentProvider("auth.app", 0, USER) != null,
                "F3+#1R3 wrong-signer foreign GMS does not break caller's own auth.app lookup");
        // (b) Finding #2 (Codex R4): BMS reports GMS v200 while APK at committed path is same-signer v199 -> REJECT!
        setupWorld(true, true, true, true);
        File gmsClusterDir = new File(tempDir, "gms_cluster");
        PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                GMS, GMS_UID, OH_USER, 1002L, gmsClusterDir.getPath(), pinFor(GMS), 20, 20, 200));
        ParsedPackage staleV199 = makeModernPkg(GMS, 199L, false, "com.google.android.gms.chimera.v199");
        GmsModernMetadata.parsed.put(GMS, staleV199);
        GmsModernMetadata.parsedByPath.put(gmsClusterDir.getCanonicalPath(), staleV199);
        GmsModernMetadata.parsedByPath.put(new File(gmsClusterDir, "base.apk").getCanonicalPath(), staleV199);
        check(pm.resolveContentProvider("com.google.android.gms.chimera.v199", 0, USER) == null,
                "F3+#2R4 content=1 rejects same-signer v199 APK when BMS reports v200");
        // (c) Finding #6 (Codex R4): Post-parse APK cluster mutation inside REAL GmsModernMetadata.readPinnedForeign -> REJECT!
        setupWorld(true, true, true, true);
        File splitForRace = new File(new File(tempDir, "gms_cluster"), "split_config.arm64_v8a.apk");
        GmsModernMetadata.onParseHook = () -> {
            try { java.nio.file.Files.writeString(splitForRace.toPath(), "mutated-during-parse-" + System.nanoTime()); } catch (Exception ignored) {}
        };
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER) == null,
                "F3+#6R4 real readPinnedForeign rejects post-parse APK cluster mutation");
        // Without <queries>, an attacker APK claiming forceQueryable=true with a different valid signer MUST NOT pass View.visible!
        setupWorld(false, true, true, true);
        ParsedPackage evilFq = makeModernPkg(GMS, 100L, true, "com.google.android.gms.chimera");
        GmsModernMetadata.parsed.put(GMS, evilFq);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), evilFq);
        GmsModernMetadata.parsedByPath.put(new File(new File(tempDir, "gms_cluster"), "base.apk").getCanonicalPath(), evilFq);
        GmsModernMetadata.signingByPkg.put(GMS, new SigningDetails(new Signature[] {
                new Signature("different-valid-signer-cert".getBytes(java.nio.charset.StandardCharsets.UTF_8)) }));
        boolean fqVisible = false;
        try { fqVisible = PackageManagerAdapter.isM403Visible(GMS, PackageManagerAdapter.packageReadRoute()); } catch (SecurityException expected) { fqVisible = false; }
        check(!fqVisible, "F3+#1R3 wrong-signer APK claiming forceQueryable=true MUST NOT grant visibility");

        // Finding #5 (Codex): Unreadable GSF APK must NOT break caller's own auth.app provider lookup under content=1+visibility=1!
        setupWorld(true, true, true, true);
        GmsModernMetadata.parsed.remove(GSF);
        GmsModernMetadata.parsedByPath.remove(apkFile("gsf").getCanonicalPath());
        ProviderInfo ownPi = pm.resolveContentProvider("auth.app", 0, USER);
        check(ownPi != null && APP.equals(ownPi.packageName),
                "F3+#5 unreadable foreign GSF APK must not break caller's own provider lookup");
        // Even if GSF entry is already in view.entries and its APK becomes unreadable before records(), records() skips it!
        GmsPackageQueries.View manualView = new GmsPackageQueries.View(null, true, true);
        manualView.entries.put(GSF, GmsBmsCatalogue.catalogue.get(GSF));
        // resolve("auth.app") via GmsProviderDirectory still resolves own provider when GSF metadata missing
        check(GmsProviderDirectory.resolve("auth.app") != null, "F3+#5 GmsProviderDirectory skips unreadable foreign core");

        setupWorld(false, true, true, true);
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER) == null, "F3 content=1 invisible GMS returns null");

        setupWorld(true, true, true, true);
        GmsM403Flags.content = false;
        AndroidPackageResolver.invalidate("");
        ProviderInfo c0Gms = pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER);
        check(c0Gms != null && GMS.equals(c0Gms.packageName), "F3 content=0 resolves visible GMS authority");
        check("/nonexistent/redacted/com.google.android.gms".equals(c0Gms.applicationInfo.dataDir), "F3 content=0 redacts GMS dataDir");
        AndroidPackageResolver.onNormalizeHook = () -> {
            PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                    GMS, GMS_UID, OH_USER, 1002L, PackageManagerAdapter.d2Installations.get(GMS).codePath(), pinFor(GMS), 20, 888, 100));
        };
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER) == null, "F3 content=0 concurrent drift returns null");

        // === F4: Live visibility 0 -> 1 flip invalidation + self implicit rediscovery (Finding #3) + read-side gates ===
        setupWorld(false, true, true, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.d2 = false;
        GmsM403Flags.anyEnabled = false;
        GmsM403Flags.content = false;
        PackageManagerAdapter.PackageReadRoute offRoute = PackageManagerAdapter.packageReadRoute();
        check(AndroidPackageResolver.canResolve(THIRD, offRoute), "F4 warm THIRD while visibility=0");
        check(pm.queryIntentReceivers(new Intent("example.REFRESH").setPackage(APP), null, 0, USER).getList().size() == 1,
                "F4 warm APP manifest while visibility=0");
        check(pm.queryIntentReceivers(new Intent("example.REFRESH"), null, 0, USER).getList().size() == 1,
                "F4 warm own example.REFRESH receiver while visibility=0");
        AndroidPackageResolver.sDevicePaths.put(THIRD, new AndroidPackageResolver.DevicePaths(THIRD_UID, "/data/app/third"));
        check(THIRD.equals(AndroidPackageResolver.packageNameForUid(THIRD_UID)), "F4 warm packageNameForUid THIRD while visibility=0");

        // Flip visibility 0 -> 1 (D2 ON)
        GmsM403Flags.visibility = true;
        GmsM403Flags.d2 = true;
        GmsM403Flags.anyEnabled = true;
        PackageManagerAdapter.PackageReadRoute onRoute = PackageManagerAdapter.packageReadRoute();
        check(AndroidPackageResolver.sApkPathByPkg.isEmpty(), "F4 visibility 0->1 cleared sApkPathByPkg");
        check(AndroidPackageResolver.sDevicePaths.isEmpty(), "F4 visibility 0->1 cleared sDevicePaths");
        check(AndroidPackageResolver.sKnownClusters.isEmpty(), "F4 visibility 0->1 cleared sKnownClusters");

        // Finding #3 (Codex): After visibility 0->1 cleared sKnownClusters, caller's own example.REFRESH MUST still resolve!
        List<ResolveInfo> ownRefresh = pm.queryIntentReceivers(new Intent("example.REFRESH"), null, 0, USER).getList();
        check(ownRefresh.size() == 1 && APP.equals(ownRefresh.get(0).activityInfo.packageName),
                "F4+#3 own example.REFRESH receiver rediscovered after visibility 0->1 flip");

        // Finding #4 (Codex R2): Flipping visibility 1->0 clears sKnownClusters too; caller's own example.REFRESH MUST STILL resolve!
        GmsM403Flags.visibility = false;
        List<ResolveInfo> ownRefreshAfterOff = pm.queryIntentReceivers(new Intent("example.REFRESH"), null, 0, USER).getList();
        check(ownRefreshAfterOff.size() == 1 && APP.equals(ownRefreshAfterOff.get(0).activityInfo.packageName),
                "F4+#4 own example.REFRESH receiver rediscovered after visibility 1->0 flip");
        GmsM403Flags.visibility = true;
        onRoute = PackageManagerAdapter.packageReadRoute();

        // Re-seeding stale cache without transition still blocked by read-side gates
        AndroidPackageResolver.sApkPathByPkg.put(THIRD, apkFile("third").getPath());
        AndroidPackageResolver.sDevicePaths.put(THIRD, new AndroidPackageResolver.DevicePaths(THIRD_UID, "/data/app/third"));
        check(!AndroidPackageResolver.canResolve(THIRD, onRoute), "F4 locateApk read-side gate blocks warm THIRD");
        check(AndroidPackageResolver.packageNameForUid(THIRD_UID, onRoute) == null, "F4 packageNameForUid read-side gate blocks warm THIRD");

        // Finding #4 (Codex R5): Toggling D2 while visibility=0 (d2=1,vis=0 -> d2=0,vis=0) MUST NOT wipe warm peer
        // or bump sParseEpoch!
        setupWorld(false, true, true, true);
        GmsM403Flags.d2 = true;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        GmsM403Flags.anyEnabled = false;
        check(pm.queryIntentServices(new Intent("svc.SHARED").setPackage(THIRD), null, 0, USER).getList().size() == 1,
                "F4+#4R5 warm THIRD service with d2=1, visibility=0");
        long epochBeforeD2Toggle = AndroidPackageResolver.sParseEpoch;
        GmsM403Flags.d2 = false;
        List<ResolveInfo> peerAfterD2Off = pm.queryIntentServices(new Intent("svc.SHARED"), null, 0, USER).getList();
        check(peerAfterD2Off.size() == 1 && THIRD.equals(peerAfterD2Off.get(0).serviceInfo.packageName)
                && AndroidPackageResolver.sParseEpoch == epochBeforeD2Toggle,
                "F4+#4R5 toggling d2 1->0 with visibility=0 preserves warm peer without invalidating resolver epoch");
        // Cold cache under D2 OFF (d2=0, visibility=0): exact main behavior does NOT auto-lookup selfPkg (Codex R1 A5)
        AndroidPackageResolver.invalidate("");
        List<ResolveInfo> coldSelfVisOff = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        check(coldSelfVisOff.isEmpty(),
                "F4/A5 cold cache under D2 OFF does not auto-lookup selfPkg (main parity)");
        // Cold self rediscovery under D2+visibility ON after full invalidation (kills M4C_F4_implicit_drops_self)
        GmsM403Flags.d2 = true;
        GmsM403Flags.visibility = true;
        GmsM403Flags.anyEnabled = true;
        AndroidPackageResolver.invalidate("");
        List<ResolveInfo> coldSelfVisOn = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        check(coldSelfVisOn.size() == 1 && APP.equals(coldSelfVisOn.get(0).serviceInfo.packageName),
                "F4 cold self rediscovery under D2+visibility ON after full invalidation");

        // Finding #5 (Codex R6) + Finding #7 (Codex R7): Cold Play Store (core caller) with visibility=1 & d2=1
        // queries APP's unique service action implicitly WITHOUT warming APP first and WITHOUT setPackage(APP) ->
        // MUST find APP via visibleCoreCataloguePackages!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        List<ResolveInfo> coldCoreVisPeer = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        check(coldCoreVisPeer.size() == 1 && APP.equals(coldCoreVisPeer.get(0).serviceInfo.packageName),
                "F4+#5R6+#7R7 cold Play Store visibility=1 discovers APP via visibleCoreCataloguePackages without setPackage");

        // Finding #5 (Codex R7): Play Store warms visible peer while visibility=1, flips visibility 1->0, then queries
        // peer's unique action implicitly WITHOUT setPackage() -> MUST NOT drop warm peer!
        GmsM403Flags.visibility = false;
        List<ResolveInfo> peerAfterVisOff = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        check(peerAfterVisOff.size() == 1 && APP.equals(peerAfterVisOff.get(0).serviceInfo.packageName),
                "F4+#5R7 Play Store visibility 1->0 preserves warm peer for implicit service query");

        // Finding #1 (Codex R7): With D2+visibility ON, GMS queries implicit action served by warm APP while an
        // unrelated catalogue APK (THIRD) is unreadable -> MUST return healthy match without aborting!
        setupWorld(true, true, true, true);
        switchCaller(GMS, GMS_UID, true);
        GmsModernMetadata.parsed.put(GMS, makeModernPkg(GMS, 100L, false, "com.google.android.gms.chimera", APP));
        GmsModernMetadata.parsed.remove(THIRD);
        GmsModernMetadata.parsedByPath.remove(apkFile("third").getCanonicalPath());
        List<ResolveInfo> healthyWithBrokenSibling = null;
        try {
            check(pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, USER).getList().size() == 1,
                    "F1+#1R7 warm healthy APP in GMS before implicit query");
            healthyWithBrokenSibling = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        } catch (RuntimeException unexpected) {
            check(false, "F1+#1R7 unreadable unrelated catalogue APK aborted healthy GMS query: " + unexpected);
        }
        check(healthyWithBrokenSibling != null && healthyWithBrokenSibling.size() == 1
                && APP.equals(healthyWithBrokenSibling.get(0).serviceInfo.packageName),
                "F1+#1R7 unreadable unrelated catalogue APK does not abort healthy GMS implicit query");

        // Finding #2 (Codex R7): Ordinary caller has <queries> for GMS only (NOT GSF); GMS declares gservices while
        // GSF is pinned & installed in BMS with an unreadable APK -> populateAdmittedCoreEntries MUST set
        // foreignCoreUnreadable=true so GMS cannot silently win gservices!
        setupWorld(true, true, true, true);
        GmsM403Flags.content = true;
        GmsModernMetadata.parsed.put(APP, makeModernPkg(APP, 1L, false, "com.example.app.prov", GMS));
        ParsedPackage gmsGsvOnly = makeModernPkg(GMS, 100L, true, "com.google.android.gsf.gservices");
        GmsModernMetadata.parsed.put(GMS, gmsGsvOnly);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), gmsGsvOnly);
        GmsModernMetadata.parsedByPath.put(new File(new File(tempDir, "gms_cluster"), "base.apk").getCanonicalPath(), gmsGsvOnly);
        GmsModernMetadata.parsed.remove(GSF);
        GmsModernMetadata.parsedByPath.remove(apkFile("gsf").getCanonicalPath());
        check(pm.resolveContentProvider("com.google.android.gsf.gservices", 0, USER) == null,
                "F3+#2R7 pinned unreadable GSF blocks GMS from winning gservices when caller only queries GMS");

        // Finding #3 (Codex R7): Resolve com.google.android.gms.chimera, then replace GMS's APK cluster on disk with
        // a same-signer, same-version variant that OMITS chimera while BMS still reports original identity ->
        // requireEnabledCurrent MUST reject stale declaration!
        setupWorld(true, true, true, true);
        GmsM403Flags.content = true;
        GmsProviderDirectory.Resolved resolvedChimera = GmsProviderDirectory.resolve("com.google.android.gms.chimera",
                PackageManagerAdapter.packageReadRoute());
        check(resolvedChimera != null && GMS.equals(resolvedChimera.info.packageName),
                "F3+#3R7 initial resolve of com.google.android.gms.chimera succeeds");
        // Mutate GMS APK cluster on disk (size changes cluster stamp) AND update parsed fixture to omit chimera
        // while keeping identical signer & versionCode=100!
        File gmsBaseFile = new File(new File(tempDir, "gms_cluster"), "base.apk");
        java.nio.file.Files.writeString(gmsBaseFile.toPath(), "gms-replaced-without-chimera-different-size");
        ParsedPackage gmsNoChimera = makeModernPkg(GMS, 100L, true, "com.google.android.gms.other");
        GmsModernMetadata.parsed.put(GMS, gmsNoChimera);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), gmsNoChimera);
        GmsModernMetadata.parsedByPath.put(gmsBaseFile.getCanonicalPath(), gmsNoChimera);
        boolean staleDeclRejected = false;
        try {
            resolvedChimera.requireEnabledCurrent();
        } catch (SecurityException expected) {
            staleDeclRejected = true;
        }
        check(staleDeclRejected, "F3+#3R7 requireEnabledCurrent rejects same-signer same-version APK omitting resolved authority");

        // Finding #4 (Codex R7): queryContentProviders on admitted GMS honors MATCH_DIRECT_BOOT_AWARE / UNAWARE
        setupWorld(true, true, true, true);
        PackageParser.Package gmsDbPkg = AndroidPackageResolver.apkFixtures.get(new File(tempDir, "gms_cluster").getPath());
        gmsDbPkg.providers.get(0).info.directBootAware = false;
        check(pm.queryContentProviders(GMS, GMS_UID, PackageManager.MATCH_DIRECT_BOOT_AWARE, null).getList().isEmpty(),
                "F2+#4R7 queryContentProviders MATCH_DIRECT_BOOT_AWARE excludes directBootAware=false GMS provider");
        check(pm.queryContentProviders(GMS, GMS_UID, PackageManager.MATCH_DIRECT_BOOT_UNAWARE, null).getList().size() == 1,
                "F2+#4R7 queryContentProviders MATCH_DIRECT_BOOT_UNAWARE includes directBootAware=false GMS provider");

        // Finding #6 (Codex R7): Equal-priority DEFAULT service (lower match) beats non-default service (higher match)
        // per AOSP ComponentResolver.java:119 (RESOLVE_PRIORITY_SORTER).
        setupWorld(true, true, true, true);
        PackageParser.Package sortPkg = AndroidPackageResolver.apkFixtures.get(new File(tempDir, "gms_cluster").getPath());
        PackageParser.Service defSvc = new PackageParser.Service();
        defSvc.owner = sortPkg; defSvc.className = GMS + ".DefSvc";
        defSvc.info.packageName = GMS; defSvc.info.name = defSvc.className; defSvc.info.applicationInfo = sortPkg.applicationInfo;
        IntentFilter defFilter = new IntentFilter("svc.DEFAULT_VS_MATCH");
        defFilter.priority = 0;
        defFilter.matchScore = 100;
        defFilter.addCategory(Intent.CATEGORY_DEFAULT);
        defSvc.intents.add(defFilter);
        PackageParser.Service nonDefSvc = new PackageParser.Service();
        nonDefSvc.owner = sortPkg; nonDefSvc.className = GMS + ".NonDefSvc";
        nonDefSvc.info.packageName = GMS; nonDefSvc.info.name = nonDefSvc.className; nonDefSvc.info.applicationInfo = sortPkg.applicationInfo;
        IntentFilter nonDefFilter = new IntentFilter("svc.DEFAULT_VS_MATCH");
        nonDefFilter.priority = 0;
        nonDefFilter.matchScore = 500;
        nonDefSvc.intents.add(nonDefFilter);
        sortPkg.services.add(defSvc);
        sortPkg.services.add(nonDefSvc);
        ResolveInfo picked = pm.resolveService(new Intent("svc.DEFAULT_VS_MATCH").setPackage(GMS), null, 0, USER);
        check(picked != null && (GMS + ".DefSvc").equals(picked.serviceInfo.name),
                "F1+#6R7 equal-priority DEFAULT service beats higher-match non-default service (AOSP ComponentResolver:119)");

        // === Codex R8 #1-#7 regression tests ===
        // R8 #1: Warm stale GMS package in sParsed (e.g. from hasSigningCertificate), replace split on disk,
        // then query GMS service -> parsedForDevicePaths MUST use sForeignBeforeScope (fresh splits), NEVER stale sParsed!
        setupWorld(true, true, true, true);
        File r8Cluster = new File(tempDir, "gms_cluster");
        File r8OldSplit = new File(r8Cluster, "split_config.arm64_v8a.apk");
        File r8NewSplit = new File(r8Cluster, "split_newfeature.apk");
        PackageParser.Package staleGms = makeParsedPkg(GMS, "act.SHARED", "svc.SHARED", "rcv.SHARED", "prv.SHARED", "com.google.android.gms.chimera", GMS, 0, null);
        staleGms.splitNames = new String[] { "config.arm64_v8a" };
        staleGms.splitCodePaths = new String[] { r8OldSplit.getPath() };
        AndroidPackageResolver.sParsed.put(new File(r8Cluster, "base.apk").getPath(), staleGms);
        java.nio.file.Files.writeString(r8NewSplit.toPath(), "new-split-bytes");
        PackageParser.Package freshGms = AndroidPackageResolver.apkFixtures.get(r8Cluster.getPath());
        freshGms.splitNames = new String[] { "newfeature" };
        freshGms.splitCodePaths = new String[] { r8NewSplit.getPath() };
        freshGms.applicationInfo.splitNames = null;
        freshGms.applicationInfo.splitSourceDirs = null;
        freshGms.applicationInfo.splitPublicSourceDirs = null;
        List<ResolveInfo> freshSvcRes = pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, USER).getList();
        check(freshSvcRes.size() == 1
                && freshSvcRes.get(0).serviceInfo.applicationInfo.splitSourceDirs != null
                && freshSvcRes.get(0).serviceInfo.applicationInfo.splitSourceDirs.length == 1
                && r8NewSplit.getPath().equals(freshSvcRes.get(0).serviceInfo.applicationInfo.splitSourceDirs[0]),
                "F1+#1R8 parsedForDevicePaths ignores stale sParsed and attaches fresh foreign split paths");
        if (r8NewSplit.exists()) r8NewSplit.delete();

        // R8 #2: Ordinary caller with <queries> GMS + GSF resolves gservices while GSF BMS discovery JSON is malformed ->
        // d2DiscoverInstallation throws IllegalStateException -> populateAdmittedCoreEntries sets foreignCoreUnreadable=true ->
        // GMS CANNOT win gservices!
        setupWorld(true, true, true, true);
        GmsM403Flags.content = true;
        ParsedPackage gmsGsvMalformed = makeModernPkg(GMS, 100L, true, "com.google.android.gsf.gservices");
        GmsModernMetadata.parsed.put(GMS, gmsGsvMalformed);
        GmsModernMetadata.parsedByPath.put(new File(tempDir, "gms_cluster").getCanonicalPath(), gmsGsvMalformed);
        GmsModernMetadata.parsedByPath.put(new File(new File(tempDir, "gms_cluster"), "base.apk").getCanonicalPath(), gmsGsvMalformed);
        PackageManagerAdapter.malformedD2DiscoveryJson.put(GSF, "{not-valid-json");
        check(pm.resolveContentProvider("com.google.android.gsf.gservices", 0, USER) == null,
                "F3+#2R8 malformed BMS discovery JSON for GSF sets foreignCoreUnreadable and blocks GMS gservices");
        PackageManagerAdapter.malformedD2DiscoveryJson.clear();

        // R8 #3: queryContentProviders with MATCH_SYSTEM_ONLY excludes data-installed GMS!
        setupWorld(true, true, true, true);
        check(pm.queryContentProviders(GMS, GMS_UID, PackageManager.MATCH_SYSTEM_ONLY, null).getList().isEmpty(),
                "F2+#3R8 queryContentProviders MATCH_SYSTEM_ONLY excludes data-installed GMS provider");

        // R8 #5: Non-GMS multi-package shared UID in core caller returns "<sharedUserId>:<appId>", NEVER "shared:<uid>"!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        int TEAM_UID = 20010056;
        String TEAM_A = "com.example.teama";
        String TEAM_B = "com.example.teamb";
        File teamAApk = apkFile("teama");
        File teamBApk = apkFile("teamb");
        PackageParser.Package teamAPkg = makeParsedPkg(TEAM_A, null, "svc.TEAMA", null, null, null, TEAM_A, 0, null);
        teamAPkg.mSharedUserId = "com.example.team";
        PackageParser.Package teamBPkg = makeParsedPkg(TEAM_B, null, "svc.TEAMB", null, null, null, TEAM_B, 0, null);
        teamBPkg.mSharedUserId = "com.example.team";
        AndroidPackageResolver.apkFixtures.put(teamAApk.getPath(), teamAPkg);
        AndroidPackageResolver.apkFixtures.put(teamBApk.getPath(), teamBPkg);
        AndroidPackageResolver.legacyApkByPkg.put(TEAM_A, teamAApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(TEAM_B, teamBApk.getPath());
        BmsInstallationIdentity teamAId = new BmsInstallationIdentity(TEAM_A, TEAM_UID, 1L, 1L, teamAApk.getPath(), "team-signer");
        BmsInstallationIdentity teamBId = new BmsInstallationIdentity(TEAM_B, TEAM_UID, 1L, 1L, teamBApk.getPath(), "team-signer");
        PackageManagerAdapter.admittedRecords.put(TEAM_A, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, teamAId, true, 1L));
        PackageManagerAdapter.admittedRecords.put(TEAM_B, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, teamBId, true, 1L));
        GmsBmsCatalogue.catalogue.put(TEAM_A, new GmsBmsCatalogue.Entry(teamAId, true, 1L, "team-signer"));
        GmsBmsCatalogue.catalogue.put(TEAM_B, new GmsBmsCatalogue.Entry(teamBId, true, 1L, "team-signer"));
        GmsModernMetadata.parsed.put(TEAM_A, makeModernPkg(TEAM_A, 1L, false, null));
        GmsModernMetadata.parsed.put(TEAM_B, makeModernPkg(TEAM_B, 1L, false, null));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", TEAM_A, TEAM_B));
        String teamUidName = pm.getNameForUid(TEAM_UID);
        check("com.example.team:10056".equals(teamUidName),
                "F2+#5R8 getNameForUid returns <sharedUserId>:<appId> instead of fabricated shared:<uid>, got=" + teamUidName);

        // R8 #6 + R9 #6: Verified preinstalled package (com.android.webview) reverse UID lookup works on COLD start
        // (empty sDevicePaths!) with visibility=1!
        setupWorld(true, true, true, true);
        String WEBVIEW = "com.android.webview";
        int WEBVIEW_UID = 20010088;
        AndroidPackageResolver.verifiedPreinstalledPkgs.add(WEBVIEW);
        String[] wvPkgs = pm.getPackagesForUid(WEBVIEW_UID);
        check(wvPkgs != null && wvPkgs.length == 1 && WEBVIEW.equals(wvPkgs[0]),
                "F2+#6R8+#6R9 cold getPackagesForUid preserves verified preinstalled com.android.webview under visibility=1");
        check(WEBVIEW.equals(pm.getNameForUid(WEBVIEW_UID)),
                "F2+#6R8+#6R9 cold getNameForUid preserves verified preinstalled com.android.webview under visibility=1");

        // R9 #3: Core caller (Vending) cold implicit service query of visible peer redacts peer dataDir fields!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        List<ResolveInfo> vendPeerSvc = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        check(vendPeerSvc.size() == 1 && vendPeerSvc.get(0).serviceInfo.applicationInfo.dataDir == null,
                "F1+#3R9 core caller cold implicit service query redacts foreign peer dataDir");

        // R9 #5b: With content=0, resolveContentProvider on admitted GMS honors MATCH_DIRECT_BOOT_AWARE!
        setupWorld(true, true, true, true);
        GmsM403Flags.content = false;
        PackageParser.Package gmsC0Pkg = AndroidPackageResolver.apkFixtures.get(new File(tempDir, "gms_cluster").getPath());
        gmsC0Pkg.providers.get(0).info.directBootAware = false;
        check(pm.resolveContentProvider("com.google.android.gms.chimera", PackageManager.MATCH_DIRECT_BOOT_AWARE, USER) == null,
                "F3+#5bR9 content=0 resolveContentProvider MATCH_DIRECT_BOOT_AWARE excludes directBootAware=false GMS provider");
        check(pm.resolveContentProvider("com.google.android.gms.chimera", PackageManager.MATCH_DIRECT_BOOT_UNAWARE, USER) != null,
                "F3+#5bR9 content=0 resolveContentProvider MATCH_DIRECT_BOOT_UNAWARE includes directBootAware=false GMS provider");

        // R9 #7: Equal-ranked system service beats alphabetically earlier data service (AOSP ComponentResolver.java:128)!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        String AA_DATA = "com.aa.data";
        String ZZ_SYS = "com.zz.system";
        int AA_UID = 20010071, ZZ_UID = 20010072;
        File aaApk = apkFile("aadata"), zzApk = apkFile("zzsys");
        PackageParser.Package aaPkg = makeParsedPkg(AA_DATA, null, "svc.SYS_VS_DATA", null, null, null, AA_DATA, 0, null);
        PackageParser.Package zzPkg = makeParsedPkg(ZZ_SYS, null, "svc.SYS_VS_DATA", null, null, null, ZZ_SYS, 0, null);
        zzPkg.applicationInfo.flags |= ApplicationInfo.FLAG_SYSTEM;
        AndroidPackageResolver.apkFixtures.put(aaApk.getPath(), aaPkg);
        AndroidPackageResolver.apkFixtures.put(zzApk.getPath(), zzPkg);
        AndroidPackageResolver.legacyApkByPkg.put(AA_DATA, aaApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(ZZ_SYS, zzApk.getPath());
        BmsInstallationIdentity aaId = new BmsInstallationIdentity(AA_DATA, AA_UID, 1L, 1L, aaApk.getPath(), "aa-signer");
        BmsInstallationIdentity zzId = new BmsInstallationIdentity(ZZ_SYS, ZZ_UID, 1L, 1L, zzApk.getPath(), "zz-signer");
        PackageManagerAdapter.admittedRecords.put(AA_DATA, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, aaId, true, 1L));
        PackageManagerAdapter.admittedRecords.put(ZZ_SYS, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, zzId, true, 1L));
        GmsBmsCatalogue.catalogue.put(AA_DATA, new GmsBmsCatalogue.Entry(aaId, true, 1L, "aa-signer"));
        GmsBmsCatalogue.catalogue.put(ZZ_SYS, new GmsBmsCatalogue.Entry(zzId, true, 1L, "zz-signer"));
        GmsModernMetadata.parsed.put(AA_DATA, makeModernPkg(AA_DATA, 1L, false, null));
        GmsModernMetadata.parsed.put(ZZ_SYS, makeModernPkg(ZZ_SYS, 1L, false, null));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", AA_DATA, ZZ_SYS));
        ResolveInfo sysWinner = pm.resolveService(new Intent("svc.SYS_VS_DATA"), null, 0, USER);
        check(sysWinner != null && ZZ_SYS.equals(sysWinner.serviceInfo.packageName),
                "F1+#7R9 equal-ranked system service beats alphabetically earlier data service (AOSP ComponentResolver:128)");

        // R8 #7: Equal-ranked services tie-break by packageName ascending (AOSP ComponentResolver.java:131-139):
        // Cold Play Store (com.android.vending) + visible com.aaa.peer both declare equal-ranked "svc.EQUAL_TIE" ->
        // MUST pick com.aaa.peer before com.android.vending!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        String AAA_PEER = "com.aaa.peer";
        int AAA_UID = 20010077;
        File aaaApk = apkFile("aaapeer");
        PackageParser.Package aaaPkg = makeParsedPkg(AAA_PEER, null, "svc.EQUAL_TIE", null, null, null, AAA_PEER, 0, null);
        AndroidPackageResolver.apkFixtures.put(aaaApk.getPath(), aaaPkg);
        AndroidPackageResolver.legacyApkByPkg.put(AAA_PEER, aaaApk.getPath());
        PackageParser.Package vendTiePkg = AndroidPackageResolver.apkFixtures.get(apkFile("vending").getPath());
        PackageParser.Service vendTieSvc = new PackageParser.Service();
        vendTieSvc.owner = vendTiePkg; vendTieSvc.className = VENDING + ".TieSvc";
        vendTieSvc.info.packageName = VENDING; vendTieSvc.info.name = vendTieSvc.className; vendTieSvc.info.applicationInfo = vendTiePkg.applicationInfo;
        vendTieSvc.intents.add(new IntentFilter("svc.EQUAL_TIE"));
        vendTiePkg.services.add(vendTieSvc);
        BmsInstallationIdentity aaaId = new BmsInstallationIdentity(AAA_PEER, AAA_UID, 1L, 1L, aaaApk.getPath(), "aaa-signer");
        PackageManagerAdapter.admittedRecords.put(AAA_PEER, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, aaaId, true, 1L));
        GmsBmsCatalogue.catalogue.put(AAA_PEER, new GmsBmsCatalogue.Entry(aaaId, true, 1L, "aaa-signer"));
        GmsModernMetadata.parsed.put(AAA_PEER, makeModernPkg(AAA_PEER, 1L, false, null));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", AAA_PEER));
        ResolveInfo tieWinner = pm.resolveService(new Intent("svc.EQUAL_TIE"), null, 0, USER);
        check(tieWinner != null && AAA_PEER.equals(tieWinner.serviceInfo.packageName),
                "F1+#7R8 equal-ranked services tie-break by packageName ascending (AOSP ComponentResolver:131)");

        // === F5: AOSP cross-user alignment (Finding #6) ===
        setupWorld(true, true, true, true);
        int NONEXISTENT_USER = 999;
        int OTHER_USER = 300;
        check(pm.queryIntentReceivers(new Intent("rcv.SHARED").setPackage(GMS), null, 0, NONEXISTENT_USER).getList().isEmpty(), "F5 receivers nonexistent user empty");
        check(pm.resolveService(new Intent("svc.SHARED").setPackage(GMS), null, 0, NONEXISTENT_USER) == null, "F5 resolveService nonexistent user null");
        check(pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, NONEXISTENT_USER).getList().isEmpty(), "F5 queryServices nonexistent user empty");
        check(pm.queryIntentContentProviders(new Intent("prv.SHARED").setPackage(GMS), null, 0, NONEXISTENT_USER).getList().isEmpty(), "F5 queryProviders nonexistent user empty");

        boolean rcvSec = false;
        try { pm.queryIntentReceivers(new Intent("rcv.SHARED").setPackage(GMS), null, 0, OTHER_USER); } catch (SecurityException e) { rcvSec = e.getMessage() != null && e.getMessage().contains("query intent receivers"); }
        check(rcvSec, "F5 queryIntentReceivers unauthorized cross-user throws SecurityException");

        boolean resSvcSec = false;
        try { pm.resolveService(new Intent("svc.SHARED").setPackage(GMS), null, 0, OTHER_USER); } catch (SecurityException e) { resSvcSec = e.getMessage() != null && e.getMessage().contains("query intent services"); }
        check(resSvcSec, "F5+#6 resolveService unauthorized cross-user delegates to queryIntentServices message");

        boolean qSvcSec = false;
        try { pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, OTHER_USER); } catch (SecurityException e) { qSvcSec = e.getMessage() != null && e.getMessage().contains("query intent services"); }
        check(qSvcSec, "F5 queryIntentServices unauthorized cross-user throws SecurityException");

        // Finding #6 (Codex): AOSP implicit queryIntentContentProviders on unauthorized other user returns EMPTY (does NOT throw!)
        int permBeforeNoMatch = PackageManagerAdapter.crossUserPermChecks;
        check(pm.queryIntentContentProviders(new Intent("example.NO_MATCH"), null, 0, OTHER_USER).getList().isEmpty(),
                "F5+#6 implicit queryIntentContentProviders unauthorized otherUser returns empty (no throw)");
        check(PackageManagerAdapter.crossUserPermChecks > permBeforeNoMatch,
                "F5+#6 implicit queryIntentContentProviders unauthorized otherUser enforces cross-user permission check");
        int permBeforeMatch = PackageManagerAdapter.crossUserPermChecks;
        check(pm.queryIntentContentProviders(new Intent("prv.SHARED"), null, 0, OTHER_USER).getList().isEmpty(),
                "F5+#6 implicit matching queryIntentContentProviders unauthorized otherUser filtered to empty");
        check(PackageManagerAdapter.crossUserPermChecks > permBeforeMatch,
                "F5+#6 implicit matching queryIntentContentProviders unauthorized otherUser enforces cross-user permission check");
        // Verify AOSP cross-user filter independently when d2=true, visibility=false (kills M4C_F5_admit_query_providers_implicit)
        GmsM403Flags.visibility = false;
        PackageManagerAdapter.packageReadRoute(); // settle visibility transition before seeding sParsed
        AndroidPackageResolver.sParsed.put(apkFile("app").getPath(), AndroidPackageResolver.apkFixtures.get(apkFile("app").getPath()));
        AndroidPackageResolver.sKnownClusters.add(apkFile("app").getPath());
        check(pm.queryIntentContentProviders(new Intent("prv.APP"), null, 0, OTHER_USER).getList().isEmpty(),
                "F5+#6 implicit queryIntentContentProviders unauthorized otherUser filtered even with visibility=false");
        GmsM403Flags.visibility = true;
        // While explicit ComponentName queryIntentContentProviders on unauthorized other user THROWS SecurityException (AOSP getProviderInfo)!
        boolean qPrvExpSec = false;
        try {
            pm.queryIntentContentProviders(new Intent().setComponent(new ComponentName(GMS, GMS + ".MainProvider")), null, 0, OTHER_USER);
        } catch (SecurityException e) {
            qPrvExpSec = e.getMessage() != null && e.getMessage().contains("get provider info");
        }
        check(qPrvExpSec, "F5+#6 explicit component queryIntentContentProviders unauthorized otherUser throws SecurityException");

        // Finding #6 (Codex R2): queryContentProviders checks cross-user permission BEFORE !exists(userId) (AOSP ComputerEngine:4922)!
        // User 201 is ABSENT (not in knownUsers); unprivileged user-200 caller querying uid 20110056 MUST throw SecurityException!
        boolean qcpAbsentXuserSec = false;
        try {
            pm.queryContentProviders("example", 20110056, 0, null);
        } catch (SecurityException e) {
            qcpAbsentXuserSec = e.getMessage() != null && e.getMessage().contains("queryContentProviders");
        }
        check(qcpAbsentXuserSec, "F5+#6 queryContentProviders absent other user throws SecurityException before exists()");

        // === D2 OFF = main parity (Codex R1 A5) ===
        setupWorld(false, false, false, false);
        GmsM403Flags.visibility = false;
        GmsM403Flags.d2 = false;
        GmsM403Flags.anyEnabled = false;
        GmsM403Flags.content = false;
        String[] offGms = pm.getPackagesForUid(GMS_UID);
        check(offGms != null && offGms.length == 2, "D2 OFF retains main gmsPackagesForUid");
        check((PackageManagerAdapter.GMS_SHARED_USER + ":" + (GMS_UID % 200000)).equals(pm.getNameForUid(GMS_UID)), "D2 OFF retains main getNameForUid");
        // A5(1): Cold cache under D2 OFF does NOT auto-populate selfPkg in implicitCandidates (exact main behavior)
        AndroidPackageResolver.sParsed.clear();
        AndroidPackageResolver.sKnownClusters.clear();
        AndroidPackageResolver.sWarmPackagesBeforeFlip.clear();
        check(pm.queryIntentServices(new Intent("svc.SHARED"), null, 0, USER).getList().isEmpty(),
                "A5(1) D2 OFF cold cache does not auto-lookup selfPkg in implicitCandidates");
        // A5(2): Service order under D2 OFF is NOT re-sorted by priority (resolveService keeps first parsed winner as main)
        File offLowApk = apkFile("off_low_prio");
        File offHighApk = apkFile("off_high_prio");
        PackageParser.Package offLowPkg = makeParsedPkg("com.off.low", null, "svc.OFF_ORDER", null, null, null, "com.off.low", 0, null);
        offLowPkg.services.get(0).intents.get(0).priority = 1;
        PackageParser.Package offHighPkg = makeParsedPkg("com.off.high", null, "svc.OFF_ORDER", null, null, null, "com.off.high", 0, null);
        offHighPkg.services.get(0).intents.get(0).priority = 999;
        AndroidPackageResolver.apkFixtures.put(offLowApk.getPath(), offLowPkg);
        AndroidPackageResolver.apkFixtures.put(offHighApk.getPath(), offHighPkg);
        AndroidPackageResolver.sParsed.put(offLowApk.getPath(), offLowPkg);
        AndroidPackageResolver.sKnownClusters.add(offLowApk.getPath());
        AndroidPackageResolver.sParsed.put(offHighApk.getPath(), offHighPkg);
        AndroidPackageResolver.sKnownClusters.add(offHighApk.getPath());
        List<ResolveInfo> offOrdered = pm.queryIntentServices(new Intent("svc.OFF_ORDER"), null, 0, USER).getList();
        check(offOrdered.size() == 2, "A5(2) D2 OFF returns both warm services");
        // Find which one came first in sParsed iteration order, and verify D2 OFF keeps insertion/map order (not priority sort)
        // Put two services inside ONE package (deterministic declaration order: low prio first, high prio second!)
        PackageParser.Service offSecondHigh = new PackageParser.Service();
        offSecondHigh.owner = offLowPkg;
        offSecondHigh.className = "com.off.low.HighSecond";
        offSecondHigh.info.packageName = "com.off.low";
        offSecondHigh.info.name = offSecondHigh.className;
        offSecondHigh.info.applicationInfo = offLowPkg.applicationInfo;
        IntentFilter offHighF = new IntentFilter("svc.OFF_DECL_ORDER");
        offHighF.priority = 500;
        offSecondHigh.intents.add(offHighF);
        PackageParser.Service offFirstLow = new PackageParser.Service();
        offFirstLow.owner = offLowPkg;
        offFirstLow.className = "com.off.low.LowFirst";
        offFirstLow.info.packageName = "com.off.low";
        offFirstLow.info.name = offFirstLow.className;
        offFirstLow.info.applicationInfo = offLowPkg.applicationInfo;
        IntentFilter offLowF = new IntentFilter("svc.OFF_DECL_ORDER");
        offLowF.priority = 1;
        offFirstLow.intents.add(offLowF);
        offLowPkg.services.add(offFirstLow);
        offLowPkg.services.add(offSecondHigh);
        AndroidPackageResolver.legacyApkByPkg.put("com.off.low", offLowApk.getPath());
        PackageManagerAdapter.ohAppJsonMap.put("com.off.low",
                "{\"applicationInfo\":{\"codePath\":\"" + offLowApk.getPath() + "\",\"uid\":20010081}}");
        ResolveInfo offSvcPick = pm.resolveService(new Intent("svc.OFF_DECL_ORDER").setPackage("com.off.low"), null, 0, USER);
        check(offSvcPick != null && "com.off.low.LowFirst".equals(offSvcPick.serviceInfo.name),
                "A5(2) D2 OFF preserves main declaration order in resolveService (no re-sort) got="
                        + (offSvcPick == null ? "null" : offSvcPick.serviceInfo.name));
        // A5(3): Under D2 OFF, receiver/service/provider userId checks do NOT newly reject OTHER_USER / NONEXISTENT_USER
        boolean offXuserThrew = false;
        try {
            check(pm.queryIntentServices(new Intent("svc.OFF_DECL_ORDER").setPackage("com.off.low"), null, 0, OTHER_USER).getList().size() == 2,
                    "A5(3) D2 OFF queryIntentServices does not add userId rejection");
            check(pm.queryIntentReceivers(new Intent("rcv.NONE"), null, 0, OTHER_USER).getList().isEmpty(),
                    "A5(3) D2 OFF queryIntentReceivers does not throw on otherUser");
            check(pm.queryIntentContentProviders(new Intent().setComponent(new ComponentName("com.off.low", "com.off.low.P")), null, 0, OTHER_USER).getList().isEmpty(),
                    "A5(3) D2 OFF queryIntentContentProviders does not throw on otherUser");
        } catch (SecurityException unexpected) {
            offXuserThrew = true;
        }
        check(!offXuserThrew, "A5(3) D2 OFF never throws new cross-user SecurityException");

        // === Codex R1 A1: Invisible provider authority indistinguishable from absent for core caller ===
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.content = true;
        String HIDDEN_PEER = "com.hidden.peer";
        int HIDDEN_UID = 20010079;
        File hiddenApk = apkFile("hidden_peer");
        BmsInstallationIdentity hiddenId = new BmsInstallationIdentity(HIDDEN_PEER, HIDDEN_UID, 1L, 1L, hiddenApk.getPath(), "hidden-signer");
        GmsBmsCatalogue.catalogue.put(HIDDEN_PEER, new GmsBmsCatalogue.Entry(hiddenId, true, 1L, "hidden-signer"));
        GmsModernMetadata.parsed.put(HIDDEN_PEER, makeModernPkg(HIDDEN_PEER, 1L, false, "com.hidden.peer.secret"));
        // Vending does NOT declare <queries><package name="com.hidden.peer"/> -> invisible!
        ProviderInfo a1Hidden = null;
        boolean a1Threw = false;
        try {
            a1Hidden = pm.resolveContentProvider("com.hidden.peer.secret", 0, USER);
        } catch (SecurityException unexpected) {
            a1Threw = true;
        }
        ProviderInfo a1Absent = pm.resolveContentProvider("com.nonexistent.authority", 0, USER);
        check(!a1Threw && a1Hidden == null && a1Absent == null,
                "A1 core caller invisible provider authority returns null identically to absent (no SecurityException probe)");

        // === Codex R1 A2: Implicit queryIntentActivities BMS fallback filters OH-native rows (isAndroidBundle=false) ===
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        // Core caller has route.admitted()==true; OH-native bundle "com.ohos.hidden" is ABSENT from Android admittedRecords -> isAndroidBundle returns Boolean.FALSE!
        PackageManagerAdapter.ohAbilityJsonMap.put("act.OH_NATIVE_HIDDEN",
                "[{\"bundleName\":\"com.ohos.hidden\",\"name\":\"MainAbility\",\"exported\":true}]");
        List<ResolveInfo> a2Res = pm.queryIntentActivities(new Intent("act.OH_NATIVE_HIDDEN"), null, 0, USER).getList();
        check(a2Res.isEmpty(), "A2 implicit queryIntentActivities BMS fallback drops invisible OH-native row (isAndroidBundle=false)");
        // Verify BMS fallback row filter itself (independently of post-filter) when visibility relaxes after BMS query
        PackageManagerAdapter.onOhAbilityQueryHook = () -> { GmsM403Flags.visibility = false; };
        List<ResolveInfo> a2SingleRouteRes = pm.queryIntentActivities(new Intent("act.OH_NATIVE_HIDDEN"), null, 0, USER).getList();
        GmsM403Flags.visibility = true;
        check(a2SingleRouteRes.isEmpty(), "A2 BMS fallback filter itself drops invisible OH-native row under entry route");
        // Verify pre-query explicit visibility gates short-circuit BEFORE parsing invisible APK (kills M4C_F1_explicit_act_gate / M4C_F1_explicit_svc_gate)
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        File hiddenExplicitApk = apkFile("hidden_explicit_gate");
        PackageParser.Package hiddenExplicitPkg = makeParsedPkg("com.hidden.explicit", "act.HE", "svc.HE", null, null, null, "com.hidden.explicit", 0, null);
        AndroidPackageResolver.apkFixtures.put(hiddenExplicitApk.getPath(), hiddenExplicitPkg);
        BmsInstallationIdentity hiddenExplicitId = new BmsInstallationIdentity("com.hidden.explicit", 20010076, 1L, 1L, hiddenExplicitApk.getPath(), "he-signer");
        PackageManagerAdapter.admittedRecords.put("com.hidden.explicit", new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, hiddenExplicitId, true, 1L));
        GmsBmsCatalogue.catalogue.put("com.hidden.explicit", new GmsBmsCatalogue.Entry(hiddenExplicitId, true, 1L, "he-signer"));
        GmsModernMetadata.parsed.put("com.hidden.explicit", makeModernPkg("com.hidden.explicit", 1L, false, null));
        int flagsBeforeAct = GmsM403Flags.packageReadFlagsCalls;
        check(pm.queryIntentActivities(new Intent("act.HE").setPackage("com.hidden.explicit"), null, 0, USER).getList().isEmpty(),
                "F1 explicit activity pre-gate rejects invisible target");
        check(GmsM403Flags.packageReadFlagsCalls == flagsBeforeAct + 1,
                "F1 explicit activity pre-gate short-circuits before resolver and post-check");
        int flagsBeforeSvc = GmsM403Flags.packageReadFlagsCalls;
        check(pm.queryIntentServices(new Intent("svc.HE").setPackage("com.hidden.explicit"), null, 0, USER).getList().isEmpty(),
                "F1 explicit service pre-gate rejects invisible target");
        check(GmsM403Flags.packageReadFlagsCalls == flagsBeforeSvc + 1,
                "F1 explicit service pre-gate short-circuits before resolver and post-check");

        // === Codex R1 A3 + B2: Real production getPackageUid & getApplicationInfo agree for core caller querying visible foreign pkg ===
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        String VIS_FOREIGN = "com.thirdparty.vis";
        int VIS_FOREIGN_UID = 20010078;
        File visForeignApk = apkFile("vis_foreign");
        PackageParser.Package visForeignPkg = makeParsedPkg(VIS_FOREIGN, "act.VIS", "svc.VIS", "rcv.VIS", "prv.VIS", "auth.vis", VIS_FOREIGN, 0, null);
        AndroidPackageResolver.apkFixtures.put(visForeignApk.getPath(), visForeignPkg);
        AndroidPackageResolver.legacyApkByPkg.put(VIS_FOREIGN, visForeignApk.getPath());
        BmsInstallationIdentity visForeignId = new BmsInstallationIdentity(VIS_FOREIGN, VIS_FOREIGN_UID, 1L, 1L, visForeignApk.getPath(), "vis-signer");
        PackageManagerAdapter.admittedRecords.put(VIS_FOREIGN, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, visForeignId, true, 1L));
        GmsBmsCatalogue.catalogue.put(VIS_FOREIGN, new GmsBmsCatalogue.Entry(visForeignId, true, 1L, "vis-signer"));
        GmsModernMetadata.parsed.put(VIS_FOREIGN, makeModernPkg(VIS_FOREIGN, 1L, false, "auth.vis"));
        // Vending declares <queries><package name="com.thirdparty.vis"/>
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", VIS_FOREIGN, GMS));
        ApplicationInfo a3AppInfo = pm.getApplicationInfo(VIS_FOREIGN, 0, USER);
        int a3Uid = Process.INVALID_UID;
        boolean a3Threw = false;
        try {
            a3Uid = pm.getPackageUid(VIS_FOREIGN, 0, USER);
        } catch (SecurityException unexpected) {
            a3Threw = true;
        }
        check(!a3Threw && a3AppInfo != null && a3AppInfo.uid == VIS_FOREIGN_UID && a3Uid == VIS_FOREIGN_UID,
                "A3+B2 real production getPackageUid matches real production getApplicationInfo for core caller's visible foreign package");
        // Invisible foreign package: both getApplicationInfo==null and getPackageUid==INVALID_UID
        check(pm.getApplicationInfo(HIDDEN_PEER, 0, USER) == null
                && pm.getPackageUid(HIDDEN_PEER, 0, USER) == Process.INVALID_UID,
                "A3+B2 invisible foreign package returns null / INVALID_UID consistently");
        // Sibling core package GMS visible to Vending: real getPackageUid == GMS_UID
        int a3GmsUid = Process.INVALID_UID;
        boolean a3GmsThrew = false;
        try {
            a3GmsUid = pm.getPackageUid(GMS, 0, USER);
        } catch (SecurityException unexpected) {
            a3GmsThrew = true;
        }
        check(!a3GmsThrew && a3GmsUid == GMS_UID, "A3+B2 core caller getPackageUid on visible sibling core GMS returns GMS_UID");

        // === Codex R1 A4: In-flight visibility tightening (0 -> 1) before return drops invisible results ===
        // 1) queryIntentServices / resolveService
        setupWorld(false, false, false, false);
        GmsM403Flags.d2 = false; GmsM403Flags.visibility = false; GmsM403Flags.anyEnabled = false; GmsM403Flags.content = false;
        // Put a third-party invisible package in sParsed while vis=0
        String INFLIGHT_PKG = "com.inflight.secret";
        int INFLIGHT_UID = 20010085;
        File inflightApk = apkFile("inflight_secret");
        PackageParser.Package inflightPkg = makeParsedPkg(INFLIGHT_PKG, "act.INFLIGHT", "svc.INFLIGHT", "rcv.INFLIGHT", "prv.INFLIGHT", "auth.inflight", INFLIGHT_PKG, 0, null);
        AndroidPackageResolver.apkFixtures.put(inflightApk.getPath(), inflightPkg);
        AndroidPackageResolver.legacyApkByPkg.put(INFLIGHT_PKG, inflightApk.getPath());
        PackageManagerAdapter.ohAppJsonMap.put(INFLIGHT_PKG,
                "{\"applicationInfo\":{\"codePath\":\"" + inflightApk.getPath() + "\",\"uid\":" + INFLIGHT_UID + "}}");
        AndroidPackageResolver.legacyUidByPkg.put(INFLIGHT_PKG, INFLIGHT_UID);
        PackageManagerAdapter.ohBundleUidMap.put(INFLIGHT_PKG, INFLIGHT_UID);
        AndroidPackageResolver.sParsed.put(inflightApk.getPath(), inflightPkg);
        AndroidPackageResolver.sKnownClusters.add(inflightApk.getPath());
        // Flip vis 0 -> 1 mid-flight during normalize (AFTER component matched under vis=0!)
        Runnable flipTight = () -> {
            GmsM403Flags.d2 = true;
            GmsM403Flags.visibility = true;
            GmsM403Flags.anyEnabled = true;
            AndroidPackageResolver.syncVisibilityRoute(true, true);
        };
        AndroidPackageResolver.onNormalizeHook = flipTight;
        check(pm.queryIntentServices(new Intent("svc.INFLIGHT").setPackage(INFLIGHT_PKG), null, 0, USER).getList().isEmpty(),
                "A4 in-flight queryIntentServices tightened 0->1 drops newly invisible service");
        // Reset to vis=0 for queryIntentActivities
        GmsM403Flags.d2 = false; GmsM403Flags.visibility = false; GmsM403Flags.anyEnabled = false;
        AndroidPackageResolver.syncVisibilityRoute(false, false);
        AndroidPackageResolver.sParsed.put(inflightApk.getPath(), inflightPkg);
        AndroidPackageResolver.sKnownClusters.add(inflightApk.getPath());
        AndroidPackageResolver.onNormalizeHook = flipTight;
        check(pm.queryIntentActivities(new Intent("act.INFLIGHT").setPackage(INFLIGHT_PKG), null, 0, USER).getList().isEmpty(),
                "A4 in-flight queryIntentActivities tightened 0->1 drops newly invisible activity");
        // Reset to vis=0 for resolveContentProvider (content=0)
        GmsM403Flags.d2 = false; GmsM403Flags.visibility = false; GmsM403Flags.anyEnabled = false;
        AndroidPackageResolver.syncVisibilityRoute(false, false);
        AndroidPackageResolver.sParsed.put(inflightApk.getPath(), inflightPkg);
        AndroidPackageResolver.sKnownClusters.add(inflightApk.getPath());
        AndroidPackageResolver.onNormalizeHook = flipTight;
        check(pm.resolveContentProvider("auth.inflight", 0, USER) == null,
                "A4 in-flight resolveContentProvider tightened 0->1 returns null for newly invisible provider");
        // Reset to vis=0 for queryContentProviders
        GmsM403Flags.d2 = false; GmsM403Flags.visibility = false; GmsM403Flags.anyEnabled = false;
        AndroidPackageResolver.syncVisibilityRoute(false, false);
        AndroidPackageResolver.sParsed.put(inflightApk.getPath(), inflightPkg);
        AndroidPackageResolver.sKnownClusters.add(inflightApk.getPath());
        AndroidPackageResolver.onNormalizeHook = flipTight;
        check(pm.queryContentProviders(INFLIGHT_PKG, INFLIGHT_UID, 0, null).getList().isEmpty(),
                "A4 in-flight queryContentProviders tightened 0->1 drops newly invisible provider");
        // Reset to vis=0 for getPackageUid
        GmsM403Flags.d2 = false; GmsM403Flags.visibility = false; GmsM403Flags.anyEnabled = false;
        AndroidPackageResolver.syncVisibilityRoute(false, false);
        PackageManagerAdapter.onNativeUidHook = flipTight;
        check(pm.getPackageUid(INFLIGHT_PKG, 0, USER) == Process.INVALID_UID,
                "A4 in-flight getPackageUid tightened 0->1 returns INVALID_UID for newly invisible package");

        // === Codex R1 A6: Authorized cross-user query binds targetUser into route & View ===
        // 1) Non-core caller (user 200) authorized for user 300 MUST NOT receive user-200 candidates OR probe user-200 D2 discovery!
        setupWorld(true, true, true, true);
        GmsM403Flags.content = true;
        PackageManagerAdapter.authorizedCrossUsers.add(APP_UID);
        int discBeforeSvc = PackageManagerAdapter.d2DiscoveryReads;
        check(pm.queryIntentServices(new Intent("svc.SHARED"), null, 0, OTHER_USER).getList().isEmpty(),
                "A6 authorized cross-user implicit queryIntentServices(user=300) does not return user-200 candidates");
        check(PackageManagerAdapter.d2DiscoveryReads == discBeforeSvc,
                "A6 queryIntentServices(user=300) binds targetUser into route (zero user-200 D2 discovery reads)");
        check(pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, OTHER_USER).getList().isEmpty(),
                "A6 authorized cross-user explicit queryIntentServices(GMS, user=300) does not return user-200 GMS");
        check(pm.resolveService(new Intent("svc.SHARED").setPackage(APP), null, 0, OTHER_USER) == null,
                "A6 authorized cross-user resolveService(self, user=300) does not return user-200 self");
        check(pm.queryIntentActivities(new Intent("act.SHARED"), null, 0, OTHER_USER).getList().isEmpty(),
                "A6 authorized cross-user queryIntentActivities(user=300) does not return user-200 candidates");
        check(pm.queryIntentReceivers(new Intent("rcv.SHARED"), null, 0, OTHER_USER).getList().isEmpty(),
                "A6 authorized cross-user queryIntentReceivers(user=300) does not return user-200 candidates");
        check(pm.queryIntentContentProviders(new Intent("prv.SHARED"), null, 0, OTHER_USER).getList().isEmpty(),
                "A6 authorized cross-user queryIntentContentProviders(user=300) does not return user-200 candidates");
        int discBeforePrv = PackageManagerAdapter.d2DiscoveryReads;
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, OTHER_USER) == null,
                "A6 authorized cross-user resolveContentProvider(content=1, GMS, user=300) returns null");
        check(PackageManagerAdapter.d2DiscoveryReads == discBeforePrv,
                "A6 resolveContentProvider(user=300) binds targetUser into route (zero user-200 D2 discovery reads)");
        check(pm.resolveContentProvider("auth.app", 0, OTHER_USER) == null,
                "A6 authorized cross-user resolveContentProvider(content=1, self, user=300) returns null");
        GmsM403Flags.content = false;
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, OTHER_USER) == null,
                "A6 authorized cross-user resolveContentProvider(content=0, GMS, user=300) returns null");
        check(pm.getPackageUid(GMS, 0, OTHER_USER) == Process.INVALID_UID,
                "A6 authorized cross-user getPackageUid(GMS, user=300) returns INVALID_UID");
        check(pm.getApplicationInfo(GMS, 0, OTHER_USER) == null,
                "A6 authorized cross-user getApplicationInfo(GMS, user=300) returns null");
        // Same authorized caller querying own user (200) still succeeds!
        GmsM403Flags.content = true;
        check(pm.resolveContentProvider("com.google.android.gms.chimera", 0, USER) != null,
                "A6 same-user resolveContentProvider(user=200) still resolves");
        check(!pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, USER).getList().isEmpty(),
                "A6 same-user queryIntentServices(user=200) still resolves");
        // 2) Core caller (Vending in user 200) authorized for user 300 MUST NOT receive user-200 catalogue candidates!
        switchCaller(VENDING, VENDING_UID, true);
        PackageManagerAdapter.authorizedCrossUsers.add(VENDING_UID);
        GmsPackageQueries.View coreCrossUserView = new GmsPackageQueries.View(null, true, true, OTHER_USER);
        check(!coreCrossUserView.visible(VENDING) && !coreCrossUserView.visible(GMS),
                "A6 core View(targetUser=300) rejects user-200 self and GMS");
        check(GmsProviderDirectory.resolve("com.android.vending.prov",
                new PackageManagerAdapter.PackageReadRoute(true, true, true, true, true, OTHER_USER)) == null,
                "A6 GmsProviderDirectory.resolve directly honors route.targetUser=300");
        check(pm.resolveContentProvider("com.android.vending.prov", 0, OTHER_USER) == null,
                "A6 core authorized cross-user resolveContentProvider(content=1, user=300) returns null");
        check(pm.queryIntentServices(new Intent("svc.SHARED"), null, 0, OTHER_USER).getList().isEmpty(),
                "A6 core authorized cross-user queryIntentServices(user=300) returns empty");

        // === Codex R1 B1: syncVisibilityRoute / invalidate NEVER calls AdapterLog.i while holding sParsePublicationLock ===
        setupWorld(true, true, true, true);
        AndroidPackageResolver.syncVisibilityRoute(false, false);
        final boolean[] loggedUnderLock = { false };
        final int[] infoLogCount = { 0 };
        adapter.core.AdapterLog.onInfoHook = () -> {
            infoLogCount[0]++;
            if (Thread.holdsLock(AndroidPackageResolver.sParsePublicationLock)) {
                loggedUnderLock[0] = true;
            }
        };
        try {
            AndroidPackageResolver.syncVisibilityRoute(true, true);
            AndroidPackageResolver.invalidate("");
        } finally {
            adapter.core.AdapterLog.onInfoHook = null;
        }
        check(infoLogCount[0] >= 2 && !loggedUnderLock[0],
                "B1 syncVisibilityRoute and invalidate invoke AdapterLog.i strictly outside sParsePublicationLock");

        // =========================================================================
        // R2 Codex self-review closures (6 deterministic checks + 6 mutants):
        // =========================================================================
        // 1. Foreign flags-0 queries must NOT alias shared ServiceInfo/ApplicationInfo and leak private dataDir on 2nd query.
        setupWorld(true, true, true, true);
        Intent svcFlags0 = new Intent("svc.SHARED");
        svcFlags0.setPackage(GMS);
        List<ResolveInfo> aliasQ1 = pm.queryIntentServices(svcFlags0, null, 0, USER).getList();
        check(aliasQ1.size() == 1 && aliasQ1.get(0).serviceInfo != null && aliasQ1.get(0).serviceInfo.applicationInfo != null,
                "R2-1 flags-0 foreign query 1 returns GMS service");
        ApplicationInfo heldAi1 = aliasQ1.get(0).serviceInfo.applicationInfo;
        check("/nonexistent/redacted/com.google.android.gms".equals(heldAi1.dataDir),
                "R2-1 flags-0 foreign query 1 redacts dataDir to placeholder, got=" + heldAi1.dataDir);
        List<ResolveInfo> aliasQ2 = pm.queryIntentServices(svcFlags0, null, 0, USER).getList();
        check(aliasQ2.size() == 1 && aliasQ2.get(0).serviceInfo != aliasQ1.get(0).serviceInfo,
                "R2-1 flags-0 foreign query 2 returns distinct ServiceInfo copy");
        check("/nonexistent/redacted/com.google.android.gms".equals(heldAi1.dataDir),
                "R2-1 flags-0 foreign query 2 MUST NOT mutate earlier result ApplicationInfo.dataDir, got=" + heldAi1.dataDir);

        // 2. Visibility flip 0->1 DURING targetsResolvable in queryIntentActivities must NOT return pre-built activity.
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        String TR_PEER = "com.hidden.tr";
        int TR_UID = 20010087;
        File trApk = apkFile("hidden_tr");
        PackageParser.Package trPkg = makeParsedPkg(TR_PEER, "act.HIDDEN_TR", null, null, null, null, TR_PEER, 0, null);
        AndroidPackageResolver.apkFixtures.put(trApk.getPath(), trPkg);
        AndroidPackageResolver.legacyApkByPkg.put(TR_PEER, trApk.getPath());
        BmsInstallationIdentity trId = new BmsInstallationIdentity(TR_PEER, TR_UID, 1L, 1L, trApk.getPath(), "tr-signer");
        PackageManagerAdapter.admittedRecords.put(TR_PEER, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, trId, true, 1L));
        GmsBmsCatalogue.catalogue.put(TR_PEER, new GmsBmsCatalogue.Entry(trId, true, 1L, "tr-signer"));
        GmsModernMetadata.parsed.put(TR_PEER, makeModernPkg(TR_PEER, 1L, false, null));
        // Clear sApkPathByPkg so both queryActivities and targetsResolvable hit readAdmittedPackageMinimalRecord (or flip on targetsResolvable's call)
        AndroidPackageResolver.sApkPathByPkg.remove(TR_PEER);
        Intent trFlipIntent = new Intent("act.HIDDEN_TR");
        trFlipIntent.setPackage(TR_PEER);
        // Positive control: without visibility flip, explicit query resolves TR_PEER and counts exact admitted reads.
        final int[] trReadCount = {0};
        PackageManagerAdapter.onAdmittedReadHook = () -> { trReadCount[0]++; };
        List<ResolveInfo> trPosRes;
        try {
            trPosRes = pm.queryIntentActivities(trFlipIntent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        int totalTrReads = trReadCount[0];
        check(trPosRes.size() == 1 && totalTrReads >= 2,
                "R2-2 positive control resolves TR_PEER under vis=0 (reads=" + totalTrReads + ")");
        // Now flip visibility 0->1 on the VERY LAST admitted read (inside targetsResolvable -> canResolve -> locateApk)!
        trReadCount[0] = 0;
        PackageManagerAdapter.onAdmittedReadHook = () -> {
            trReadCount[0]++;
            if (trReadCount[0] == totalTrReads) {
                GmsM403Flags.visibility = true;
            }
        };
        List<ResolveInfo> trFlipRes;
        try {
            trFlipRes = pm.queryIntentActivities(trFlipIntent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        check(trReadCount[0] == totalTrReads && trFlipRes.isEmpty(),
                "R2-2 visibility flip 0->1 during targetsResolvable blocks activity escape (reads=" + trReadCount[0] + ")");

        // 3. Foreign intent matches must honor MATCH_SYSTEM_ONLY in buildResolveInfo.
        setupWorld(true, true, true, true);
        Intent sysOnlySvc = new Intent("svc.SHARED");
        sysOnlySvc.setPackage(GMS);
        check(pm.queryIntentServices(sysOnlySvc, null, PackageManager.MATCH_SYSTEM_ONLY, USER).getList().isEmpty(),
                "R2-3 MATCH_SYSTEM_ONLY rejects data-installed foreign GMS service in buildResolveInfo");

        // 4. content=0 resolveContentProvider must honor MATCH_SYSTEM_ONLY under D2 ON.
        setupWorld(true, true, true, true);
        GmsM403Flags.content = false;
        check(pm.resolveContentProvider("com.google.android.gms.chimera", PackageManager.MATCH_SYSTEM_ONLY, USER) == null,
                "R2-4 content=0 MATCH_SYSTEM_ONLY rejects data-installed foreign GMS provider");

        // 5. Incomplete split-required base.apk without any split_*.apk must be rejected by parseAdmittedForeignCandidate.
        setupWorld(true, true, true, true);
        File incSplitDir = new File(tempDir, "gms_incomplete_split");
        incSplitDir.mkdirs();
        File incSplitBase = new File(incSplitDir, "base.apk");
        if (!incSplitBase.exists()) incSplitBase.createNewFile();
        PackageManagerAdapter.d2Installations.put(GMS, new PackageManagerAdapter.D2Installation(
                GMS, GMS_UID, OH_USER, 1003L, incSplitDir.getPath(), pinFor(GMS), 20, 20, 100));
        PackageParser.Package incPkg = makeParsedPkg(GMS, "com.google.android.gms.TEST_ACT", "com.google.android.gms.TEST_SVC",
                null, null, null, GMS, 0, null);
        incPkg.baseCodePath = incSplitBase.getPath();
        AndroidPackageResolver.apkFixtures.put(incSplitDir.getPath(), incPkg);
        AndroidPackageResolver.apkFixtures.put(incSplitBase.getPath(), incPkg);
        AndroidPackageResolver.apkSignerBytes.put(incSplitDir.getPath(), GMS_CERT_BYTES);
        AndroidPackageResolver.apkSignerBytes.put(incSplitBase.getPath(), GMS_CERT_BYTES);
        Intent incIntent = new Intent("com.google.android.gms.TEST_SVC");
        incIntent.setPackage(GMS);
        // Positive control: when base.apk is NOT split-required, the monolithic base resolves!
        check(pm.queryIntentServices(incIntent, null, 0, USER).getList().size() == 1,
                "R2-5 positive control: non-split-required monolithic foreign base.apk resolves");
        android.content.pm.parsing.ApkLiteParseUtils.splitRequiredPaths.add(incSplitBase.getPath());
        try {
            check(pm.queryIntentServices(incIntent, null, 0, USER).getList().isEmpty(),
                    "R2-5 incomplete split-required foreign base.apk without splits is rejected");
        } finally {
            android.content.pm.parsing.ApkLiteParseUtils.splitRequiredPaths.remove(incSplitBase.getPath());
        }

        // 6. getNameForUid returns <sharedUserId>:<appId> even when only 1 of 2 shared-UID packages is visible.
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        int singleVisSharedUid = 20010088;
        String SH_VIS = "com.example.sh.vis";
        String SH_HID = "com.example.sh.hid";
        File shVisApk = apkFile("sh_vis");
        File shHidApk = apkFile("sh_hid");
        PackageParser.Package shVisPkg = makeParsedPkg(SH_VIS, null, null, null, null, null, SH_VIS, 0, null);
        shVisPkg.mSharedUserId = "com.example.team";
        PackageParser.Package shHidPkg = makeParsedPkg(SH_HID, null, null, null, null, null, SH_HID, 0, null);
        shHidPkg.mSharedUserId = "com.example.team";
        AndroidPackageResolver.apkFixtures.put(shVisApk.getPath(), shVisPkg);
        AndroidPackageResolver.apkFixtures.put(shHidApk.getPath(), shHidPkg);
        AndroidPackageResolver.legacyApkByPkg.put(SH_VIS, shVisApk.getPath());
        AndroidPackageResolver.legacyApkByPkg.put(SH_HID, shHidApk.getPath());
        BmsInstallationIdentity shVisId = new BmsInstallationIdentity(SH_VIS, singleVisSharedUid, 1L, 1L, shVisApk.getPath(), "team-signer");
        BmsInstallationIdentity shHidId = new BmsInstallationIdentity(SH_HID, singleVisSharedUid, 1L, 1L, shHidApk.getPath(), "team-signer");
        PackageManagerAdapter.admittedRecords.put(SH_VIS, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, shVisId, true, 1L));
        PackageManagerAdapter.admittedRecords.put(SH_HID, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, shHidId, true, 1L));
        GmsBmsCatalogue.catalogue.put(SH_VIS, new GmsBmsCatalogue.Entry(shVisId, true, 1L, "team-signer"));
        GmsBmsCatalogue.catalogue.put(SH_HID, new GmsBmsCatalogue.Entry(shHidId, true, 1L, "team-signer"));
        GmsModernMetadata.parsed.put(SH_VIS, makeModernPkg(SH_VIS, 1L, false, null));
        GmsModernMetadata.parsed.put(SH_HID, makeModernPkg(SH_HID, 1L, false, null));
        // Vending queries ONLY SH_VIS (not SH_HID) -> only 1 member is visible, yet sharedUserId="com.example.team"!
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", SH_VIS));
        String singleShName = pm.getNameForUid(singleVisSharedUid);
        check("com.example.team:10088".equals(singleShName),
                "R2-6 getNameForUid returns sharedUserId:appId even when only one shared-UID member is visible, got=" + singleShName);

        // 7. content=1 MATCH_DISABLED_COMPONENTS accepts disabled ordinary application (AOSP PackageUserStateUtils:143).
        setupWorld(true, true, true, true);
        ParsedPackage disabledAppProv = makeModernPkg(APP, 100L, false, "auth.app.disabledapp");
        GmsModernMetadata.parsed.put(APP, disabledAppProv);
        GmsModernMetadata.parsedByPath.put(apkFile("app").getCanonicalPath(), disabledAppProv);
        GmsBmsCatalogue.Entry origApp = GmsBmsCatalogue.catalogue.get(APP);
        GmsBmsCatalogue.catalogue.put(APP, new GmsBmsCatalogue.Entry(origApp.identity, false, origApp.versionCode, origApp.identity.signerFingerprint));
        PackageManagerAdapter.enabledFlags.put(APP, false);
        check(pm.resolveContentProvider("auth.app.disabledapp", 0, USER) == null,
                "R2-7 content=1 flags=0 rejects provider on disabled ordinary app");
        ProviderInfo disAppPi = pm.resolveContentProvider("auth.app.disabledapp", PackageManager.MATCH_DISABLED_COMPONENTS, USER);
        check(disAppPi != null && APP.equals(disAppPi.packageName) && disAppPi.applicationInfo != null && !disAppPi.applicationInfo.enabled,
                "R2-7 content=1 MATCH_DISABLED_COMPONENTS returns provider even when ordinary application is disabled");

        // 8. Keeping D2 ON while visibility tightens 0->1 mid-flight during queryIntentServices MUST still redact returned paths!
        setupWorld(true, true, true, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.d2 = true;
        // Pre-warm GMS in legacy sParsed + sDevicePaths so queryIntentServices starts with vis=0, d2=1 (unredacted normalize)
        File gmsBaseWarm = new File(new File(tempDir, "gms_cluster"), "base.apk");
        AndroidPackageResolver.sApkPathByPkg.put(GMS, gmsBaseWarm.getPath());
        AndroidPackageResolver.sParsed.put(gmsBaseWarm.getPath(), AndroidPackageResolver.apkFixtures.get(gmsBaseWarm.getPath()));
        AndroidPackageResolver.sDevicePaths.put(GMS, new AndroidPackageResolver.DevicePaths(GMS_UID, "/data/user/0/com.google.android.gms"));
        AndroidPackageResolver.onNormalizeHook = () -> { GmsM403Flags.visibility = true; };
        List<ResolveInfo> visFlipRedactRes;
        try {
            visFlipRedactRes = pm.queryIntentServices(new Intent("svc.SHARED").setPackage(GMS), null, 0, USER).getList();
        } finally {
            AndroidPackageResolver.onNormalizeHook = null;
        }
        check(visFlipRedactRes.size() == 1 && visFlipRedactRes.get(0).serviceInfo != null
                && visFlipRedactRes.get(0).serviceInfo.applicationInfo != null
                && "/nonexistent/redacted/com.google.android.gms".equals(visFlipRedactRes.get(0).serviceInfo.applicationInfo.dataDir),
                "R2-8 D2=1 visibility tightening 0->1 mid-flight redacts returned service dataDir, got="
                        + (visFlipRedactRes.isEmpty() ? "empty" : visFlipRedactRes.get(0).serviceInfo.applicationInfo.dataDir));

        // === Codex R2 -> R3 prescribed closure tests (A1, A4, A5 x2, A6, R-1, R-2) ===

        // R3-A1: Two invisible enabled owners declaring the SAME ordinary authority -> Vending receives null (indistinguishable from absent), NEVER SecurityException!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        String HID_ONE = "com.hidden.owner.one";
        String HID_TWO = "com.hidden.owner.two";
        int HID_ONE_UID = 20010091;
        int HID_TWO_UID = 20010092;
        File hidOneApk = apkFile("hid_one");
        File hidTwoApk = apkFile("hid_two");
        BmsInstallationIdentity hidOneId = new BmsInstallationIdentity(HID_ONE, HID_ONE_UID, 41L, 41L, hidOneApk.getPath(), "hid1-fp");
        BmsInstallationIdentity hidTwoId = new BmsInstallationIdentity(HID_TWO, HID_TWO_UID, 42L, 42L, hidTwoApk.getPath(), "hid2-fp");
        GmsBmsCatalogue.catalogue.put(HID_ONE, new GmsBmsCatalogue.Entry(hidOneId, true, 1L, "hid1-fp"));
        GmsBmsCatalogue.catalogue.put(HID_TWO, new GmsBmsCatalogue.Entry(hidTwoId, true, 1L, "hid2-fp"));
        GmsModernMetadata.parsed.put(HID_ONE, makeModernPkg(HID_ONE, 1L, false, "double.hidden.auth"));
        GmsModernMetadata.parsed.put(HID_TWO, makeModernPkg(HID_TWO, 1L, false, "double.hidden.auth"));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        ProviderInfo absentAuthRes = pm.resolveContentProvider("no.such.authority.r3", 0, USER);
        ProviderInfo doubleHiddenRes = null;
        boolean doubleHiddenThrew = false;
        try {
            doubleHiddenRes = pm.resolveContentProvider("double.hidden.auth", 0, USER);
        } catch (SecurityException unexpected) {
            doubleHiddenThrew = true;
        }
        check(absentAuthRes == null && !doubleHiddenThrew && doubleHiddenRes == null,
                "R3-A1 two invisible enabled owners on same ordinary authority return null like absent (no collision throw)");

        // R3-A4: Extend R2-2 — in queryIntentActivities, on the VERY LAST admitted read inside targetsResolvable,
        // flip visibility 0->1 AND return ABSENT so targetsResolvable returns false! Previously matched parsed MUST be discarded!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        String TR2_PEER = "com.hidden.tr2.peer";
        int TR2_UID = 20010093;
        File tr2Apk = apkFile("hidden_tr2");
        PackageParser.Package tr2Pkg = makeParsedPkg(TR2_PEER, "act.HIDDEN_TR2", null, null, null, null, TR2_PEER, 0, null);
        AndroidPackageResolver.apkFixtures.put(tr2Apk.getPath(), tr2Pkg);
        AndroidPackageResolver.legacyApkByPkg.put(TR2_PEER, tr2Apk.getPath());
        BmsInstallationIdentity tr2Id = new BmsInstallationIdentity(TR2_PEER, TR2_UID, 1L, 1L, tr2Apk.getPath(), "tr2-signer");
        PackageManagerAdapter.admittedRecords.put(TR2_PEER, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, tr2Id, true, 1L));
        GmsBmsCatalogue.catalogue.put(TR2_PEER, new GmsBmsCatalogue.Entry(tr2Id, true, 1L, "tr2-signer"));
        GmsModernMetadata.parsed.put(TR2_PEER, makeModernPkg(TR2_PEER, 1L, false, null));
        AndroidPackageResolver.sApkPathByPkg.remove(TR2_PEER);
        Intent tr2Intent = new Intent("act.HIDDEN_TR2");
        tr2Intent.setPackage(TR2_PEER);
        final int[] tr2ReadCount = {0};
        PackageManagerAdapter.onAdmittedReadHook = () -> { tr2ReadCount[0]++; };
        List<ResolveInfo> tr2PosRes;
        try {
            tr2PosRes = pm.queryIntentActivities(tr2Intent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        int tr2TotalReads = tr2ReadCount[0];
        check(tr2PosRes.size() == 1 && tr2TotalReads >= 2,
                "R3-A4 positive control resolves TR2_PEER under vis=0 (reads=" + tr2TotalReads + ")");
        tr2ReadCount[0] = 0;
        PackageManagerAdapter.onAdmittedReadHook = () -> {
            tr2ReadCount[0]++;
            if (tr2ReadCount[0] == tr2TotalReads) {
                GmsM403Flags.visibility = true;
                PackageManagerAdapter.admittedRecords.put(TR2_PEER,
                        new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.ABSENT, null, false, 0L));
            }
        };
        List<ResolveInfo> tr2FlipFalseRes;
        try {
            tr2FlipFalseRes = pm.queryIntentActivities(tr2Intent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        check(tr2ReadCount[0] == tr2TotalReads && tr2FlipFalseRes.isEmpty(),
                "R3-A4 targetsResolvable returning false after visibility 0->1 flip discards stale parsed activity");

        // R3-A5 (1): Pure D2 OFF cold start — verified WebView UID reverse lookup returns null on BOTH getPackagesForUid & getNameForUid (matching main)!
        setupWorld(true, true, true, true);
        GmsM403Flags.d2 = false;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        GmsM403Flags.anyEnabled = false;
        AndroidPackageResolver.syncVisibilityRoute(false, false);
        AndroidPackageResolver.sDevicePaths.clear();
        AndroidPackageResolver.verifiedPreinstalledPkgs.add(WEBVIEW);
        check(pm.getPackagesForUid(WEBVIEW_UID) == null && pm.getNameForUid(WEBVIEW_UID) == null,
                "R3-A5(1) pure D2 OFF cold cache WebView UID returns null on getPackagesForUid & getNameForUid (main parity)");
        // Positive contrast: with D2 ON, verified cold WebView UID resolves!
        GmsM403Flags.d2 = true;
        GmsM403Flags.visibility = true;
        GmsM403Flags.anyEnabled = true;
        String[] wvPkgsOn = pm.getPackagesForUid(WEBVIEW_UID);
        check(wvPkgsOn != null && wvPkgsOn.length == 1 && WEBVIEW.equals(wvPkgsOn[0]),
                "R3-A5(1) positive contrast: D2 ON cold WebView UID still resolves");

        // R3-A5 (2): Warm ordinary package UID in sDevicePaths, switch D2=1,vis=1 -> OFF (0,0) -> BOTH getPackagesForUid & getNameForUid still return the package!
        setupWorld(true, true, true, true);
        AndroidPackageResolver.syncVisibilityRoute(true, true);
        AndroidPackageResolver.sDevicePaths.put(THIRD, new AndroidPackageResolver.DevicePaths(THIRD_UID, "/data/app/third"));
        GmsM403Flags.d2 = false;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        GmsM403Flags.anyEnabled = false;
        String[] thirdOffPkgs = pm.getPackagesForUid(THIRD_UID);
        String thirdOffName = pm.getNameForUid(THIRD_UID);
        check(thirdOffPkgs != null && thirdOffPkgs.length == 1 && THIRD.equals(thirdOffPkgs[0])
                && THIRD.equals(thirdOffName),
                "R3-A5(2) switching D2=1,vis=1 -> OFF preserves warm sDevicePaths for getPackagesForUid & getNameForUid");

        // R3-A6: Authorized user 200/300 fixture with D2=1, visibility=0, content=1 -> user 200 gets service & authority, user 300 gets empty/null!
        setupWorld(true, true, true, true);
        GmsM403Flags.d2 = true;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = true;
        GmsM403Flags.anyEnabled = true;
        PackageManagerAdapter.authorizedCrossUsers.add(APP_UID);
        // Warm APP in sParsed so user 200 resolves via AndroidPackageResolver
        check(!pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, USER).getList().isEmpty(),
                "R3-A6 same-user (200) queryIntentServices resolves under d2=1,vis=0");
        check(pm.resolveService(new Intent("svc.APP").setPackage(APP), null, 0, USER) != null,
                "R3-A6 same-user (200) resolveService resolves under d2=1,vis=0");
        check(pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, OTHER_USER).getList().isEmpty(),
                "R3-A6 cross-user (300) explicit queryIntentServices returns empty under d2=1,vis=0");
        check(pm.queryIntentServices(new Intent("svc.APP"), null, 0, OTHER_USER).getList().isEmpty(),
                "R3-A6 cross-user (300) implicit queryIntentServices returns empty under d2=1,vis=0");
        check(pm.resolveService(new Intent("svc.APP").setPackage(APP), null, 0, OTHER_USER) == null,
                "R3-A6 cross-user (300) resolveService returns null under d2=1,vis=0");
        check(pm.resolveContentProvider("auth.app", 0, USER) != null,
                "R3-A6 same-user (200) resolveContentProvider(content=1) resolves under d2=1,vis=0");
        check(pm.resolveContentProvider("auth.app", 0, OTHER_USER) == null,
                "R3-A6 cross-user (300) resolveContentProvider(content=1) returns null under d2=1,vis=0");
        GmsM403Flags.content = false;
        check(pm.resolveContentProvider("auth.app", 0, OTHER_USER) == null,
                "R3-A6 cross-user (300) resolveContentProvider(content=0) returns null under d2=1,vis=0");
        // Core caller Vending (user 200 authorized for user 300) with d2=1, vis=0, content=1
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.d2 = true;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = true;
        GmsM403Flags.anyEnabled = true;
        PackageManagerAdapter.authorizedCrossUsers.add(VENDING_UID);
        check(pm.resolveContentProvider("com.android.vending.prov", 0, USER) != null,
                "R3-A6 core same-user (200) resolveContentProvider(content=1) resolves under d2=1,vis=0");
        check(pm.resolveContentProvider("com.android.vending.prov", 0, OTHER_USER) == null,
                "R3-A6 core cross-user (300) resolveContentProvider(content=1) returns null under d2=1,vis=0");
        check(pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, OTHER_USER).getList().isEmpty(),
                "R3-A6 core cross-user (300) queryIntentServices returns empty under d2=1,vis=0");

        // R3-R1: Core caller (Vending) queries visible ordinary APP (!foreignCore) TWICE with flags=0.
        // Hold 1st returned ApplicationInfo; after 2nd query, dataDir/CE/DE on 1st ApplicationInfo MUST STILL be redacted!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        List<ResolveInfo> r1First = pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, USER).getList();
        check(r1First.size() == 1 && r1First.get(0).serviceInfo != null && r1First.get(0).serviceInfo.applicationInfo != null,
                "R3-R1 1st flags=0 Vending->APP query returns service");
        ServiceInfo r1Svc1 = r1First.get(0).serviceInfo;
        ApplicationInfo r1Ai1 = r1Svc1.applicationInfo;
        check(r1Ai1.dataDir == null
                && r1Ai1.credentialProtectedDataDir == null
                && r1Ai1.deviceProtectedDataDir == null,
                "R3-R1 1st flags=0 Vending->APP query returns redacted dataDir/CE/DE, got=" + r1Ai1.dataDir);
        List<ResolveInfo> r1Second = pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, USER).getList();
        check(r1Second.size() == 1 && r1Second.get(0).serviceInfo != null && r1Second.get(0).serviceInfo != r1Svc1,
                "R3-R1 2nd flags=0 Vending->APP query returns distinct ServiceInfo copy");
        check(r1Ai1.dataDir == null
                && r1Ai1.credentialProtectedDataDir == null
                && r1Ai1.deviceProtectedDataDir == null,
                "R3-R1 2nd flags=0 query does NOT overwrite real private paths onto 1st redacted ApplicationInfo, got="
                        + r1Ai1.dataDir + " / " + r1Ai1.credentialProtectedDataDir + " / " + r1Ai1.deviceProtectedDataDir);

        // R3-R2: Spliced two-generation catalogue read in requireEnabledCurrent() MUST throw SecurityException!
        // Hold enabled gen-A Resolved (catalogueBacked=true); 1st catalogue read returns gen-A disabled, 2nd returns gen-B enabled.
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        GmsProviderDirectory.Resolved genAResolved = GmsProviderDirectory.resolve("auth.app");
        check(genAResolved != null && genAResolved.enabled, "R3-R2 setup resolves enabled gen-A Resolved for auth.app");
        BmsInstallationIdentity genAId = genAResolved.identity;
        BmsInstallationIdentity genBId = new BmsInstallationIdentity(
                APP, APP_UID, genAId.installTime + 500L, genAId.updateTime + 500L, genAId.codePath, genAId.signerFingerprint);
        final int[] r2CatReads = {0};
        GmsBmsCatalogue.onCurrentHook = () -> {
            r2CatReads[0]++;
            if (r2CatReads[0] == 1) {
                GmsBmsCatalogue.catalogue.put(APP, new GmsBmsCatalogue.Entry(genAId, false, 1L, genAId.signerFingerprint));
            } else {
                GmsBmsCatalogue.catalogue.put(APP, new GmsBmsCatalogue.Entry(genBId, true, 2L, genBId.signerFingerprint));
            }
        };
        boolean spliceRejected = false;
        try {
            genAResolved.requireEnabledCurrent();
        } catch (SecurityException expected) {
            spliceRejected = true;
        } finally {
            GmsBmsCatalogue.onCurrentHook = null;
        }
        check(spliceRejected && r2CatReads[0] == 1,
                "R3-R2 requireEnabledCurrent atomically verifies identity+enabled in single read and rejects genA-disabled/genB-enabled splice (reads=" + r2CatReads[0] + ")");

        // === Codex R3 -> R4 prescribed closure tests (A1 Option 1, A4, A5, R-1) ===

        // R4-A1 (Option 1): 2-arg GmsProviderDirectory.resolve(authority, route) returns null directly for 0 visible owners
        // (no SecurityException, no PM catch-and-fold); 1-arg resolve(authority) retains OWNER_NOT_VISIBLE gate (blocking acquireOhBridge)
        // and still filters visible owners before collision check (never throws "Provider authority collision").
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsBmsCatalogue.catalogue.put(HID_ONE, new GmsBmsCatalogue.Entry(hidOneId, true, 1L, "hid1-fp"));
        GmsBmsCatalogue.catalogue.put(HID_TWO, new GmsBmsCatalogue.Entry(hidTwoId, true, 1L, "hid2-fp"));
        GmsModernMetadata.parsed.put(HID_ONE, makeModernPkg(HID_ONE, 1L, false, "double.hidden.auth"));
        GmsModernMetadata.parsed.put(HID_TWO, makeModernPkg(HID_TWO, 1L, false, "double.hidden.auth"));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        PackageManagerAdapter.PackageReadRoute r4Route = PackageManagerAdapter.packageReadRoute();
        GmsProviderDirectory.Resolved r4DirDirect = null;
        boolean r4DirDirectThrew = false;
        try {
            r4DirDirect = GmsProviderDirectory.resolve("double.hidden.auth", r4Route);
        } catch (SecurityException unexpected) {
            r4DirDirectThrew = true;
        }
        check(!r4DirDirectThrew && r4DirDirect == null,
                "R4-A1 direct 2-arg GmsProviderDirectory.resolve(authority, route) returns null for 0 visible owners (no throw)");
        String r4OneArgMsg = null;
        try {
            GmsProviderDirectory.resolve("double.hidden.auth");
        } catch (SecurityException expected) {
            r4OneArgMsg = expected.getMessage();
        }
        check("Android provider owner is not visible".equals(r4OneArgMsg),
                "R4-A1 1-arg GmsProviderDirectory.resolve(authority) keeps OWNER_NOT_VISIBLE gate without collision throw, got=" + r4OneArgMsg);

        // R4-A4: Codex exact repro — add TR2_PEER into Vending's visible declarations; on the 4th admitted read
        // (inside targetsResolvable), flip vis 0->1 AND set TR2_PEER to ABSENT! queryIntentActivities MUST return 0 items!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        AndroidPackageResolver.apkFixtures.put(tr2Apk.getPath(), tr2Pkg);
        AndroidPackageResolver.legacyApkByPkg.put(TR2_PEER, tr2Apk.getPath());
        PackageManagerAdapter.admittedRecords.put(TR2_PEER, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, tr2Id, true, 1L));
        GmsBmsCatalogue.catalogue.put(TR2_PEER, new GmsBmsCatalogue.Entry(tr2Id, true, 1L, "tr2-signer"));
        GmsModernMetadata.parsed.put(TR2_PEER, makeModernPkg(TR2_PEER, 1L, false, null));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP, TR2_PEER));
        AndroidPackageResolver.sApkPathByPkg.remove(TR2_PEER);
        final int[] r4Tr2Reads = {0};
        PackageManagerAdapter.onAdmittedReadHook = () -> { r4Tr2Reads[0]++; };
        List<ResolveInfo> r4Tr2Pos;
        try {
            r4Tr2Pos = pm.queryIntentActivities(tr2Intent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        int r4Tr2Total = r4Tr2Reads[0];
        check(r4Tr2Pos.size() == 1 && r4Tr2Total >= 2,
                "R4-A4 positive control resolves visibly-declared TR2_PEER under vis=0 (reads=" + r4Tr2Total + ")");
        r4Tr2Reads[0] = 0;
        PackageManagerAdapter.onAdmittedReadHook = () -> {
            r4Tr2Reads[0]++;
            if (r4Tr2Reads[0] == r4Tr2Total) {
                GmsM403Flags.visibility = true;
                PackageManagerAdapter.admittedRecords.put(TR2_PEER,
                        new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.ABSENT, null, false, 0L));
            }
        };
        List<ResolveInfo> r4Tr2Flip;
        try {
            r4Tr2Flip = pm.queryIntentActivities(tr2Intent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        check(r4Tr2Reads[0] == r4Tr2Total && r4Tr2Flip.isEmpty(),
                "R4-A4 visibly-declared TR2_PEER turning vis 0->1 + ABSENT on last admitted read returns 0 items");
        // Also cover non-explicit implicit queryIntentActivities vis 0->1 mid-flight (kills early return on parsed != null)
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        AndroidPackageResolver.apkFixtures.put(tr2Apk.getPath(), tr2Pkg);
        AndroidPackageResolver.legacyApkByPkg.put(TR2_PEER, tr2Apk.getPath());
        PackageManagerAdapter.admittedRecords.put(TR2_PEER, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, tr2Id, true, 1L));
        AndroidPackageResolver.sApkPathByPkg.put(TR2_PEER, tr2Apk.getPath());
        AndroidPackageResolver.sParsed.put(tr2Apk.getPath(), tr2Pkg);
        AndroidPackageResolver.sKnownClusters.add(tr2Apk.getPath());
        AndroidPackageResolver.sDevicePaths.put(TR2_PEER, new AndroidPackageResolver.DevicePaths(TR2_UID, "/data/user/0/" + TR2_PEER));
        GmsBmsCatalogue.catalogue.put(TR2_PEER, new GmsBmsCatalogue.Entry(tr2Id, true, 1L, "tr2-signer"));
        GmsModernMetadata.parsed.put(TR2_PEER, makeModernPkg(TR2_PEER, 1L, false, null));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        AndroidPackageResolver.onNormalizeHook = () -> { GmsM403Flags.visibility = true; };
        List<ResolveInfo> r4ImplicitFlip;
        try {
            r4ImplicitFlip = pm.queryIntentActivities(new Intent("act.HIDDEN_TR2"), null, 0, USER).getList();
        } finally {
            AndroidPackageResolver.onNormalizeHook = null;
        }
        check(GmsM403Flags.visibility && r4ImplicitFlip.isEmpty(),
                "R4-A4 implicit queryIntentActivities vis 0->1 mid-flight routes through finishQueryIntentActivities and returns 0");
        // Also cover targetsResolvable=true then vis 0->1 + ABSENT right before finishQueryIntentActivities (kills M4C_R4_a4_finish_skips_targets_recheck)
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        AndroidPackageResolver.apkFixtures.put(tr2Apk.getPath(), tr2Pkg);
        AndroidPackageResolver.legacyApkByPkg.put(TR2_PEER, tr2Apk.getPath());
        PackageManagerAdapter.admittedRecords.put(TR2_PEER, new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.PRESENT, tr2Id, true, 1L));
        GmsBmsCatalogue.catalogue.put(TR2_PEER, new GmsBmsCatalogue.Entry(tr2Id, true, 1L, "tr2-signer"));
        GmsModernMetadata.parsed.put(TR2_PEER, makeModernPkg(TR2_PEER, 1L, false, null));
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP, TR2_PEER));
        AndroidPackageResolver.sApkPathByPkg.remove(TR2_PEER);
        final int[] r4PostReads = {0};
        PackageManagerAdapter.onAdmittedReadHook = () -> {
            r4PostReads[0]++;
            if (r4PostReads[0] == r4Tr2Total) {
                // targetsResolvable still sees PRESENT and returns true, while visibility flips 0->1
                GmsM403Flags.visibility = true;
            } else if (r4PostReads[0] == r4Tr2Total + 1) {
                // finishQueryIntentActivities's post-recheck sees ABSENT
                PackageManagerAdapter.admittedRecords.put(TR2_PEER,
                        new BmsMinimalPackageRecord(BmsMinimalPackageRecord.Status.ABSENT, null, false, 0L));
            }
        };
        List<ResolveInfo> r4PostTargetFlip;
        try {
            r4PostTargetFlip = pm.queryIntentActivities(tr2Intent, null, 0, USER).getList();
        } finally {
            PackageManagerAdapter.onAdmittedReadHook = null;
        }
        check(r4PostReads[0] >= r4Tr2Total + 1 && r4PostTargetFlip.isEmpty(),
                "R4-A4 finishQueryIntentActivities re-verifies manifest explicitTarget when vis flips 0->1 + ABSENT (reads=" + r4PostReads[0] + ")");

        // R4-A5: Codex exact repro — warm shared parse cache (sParsed/sApkPathByPkg), switch D2=1,vis=1 -> OFF (0,0),
        // with BMS path lookup returning empty/null -> OFF MUST retain 1 implicit candidate just like main!
        setupWorld(true, true, true, true);
        AndroidPackageResolver.syncVisibilityRoute(true, true);
        File thirdApkR4 = apkFile("third");
        PackageParser.Package thirdPkgR4 = AndroidPackageResolver.apkFixtures.get(thirdApkR4.getPath());
        AndroidPackageResolver.sApkPathByPkg.put(THIRD, thirdApkR4.getPath());
        AndroidPackageResolver.sParsed.put(thirdApkR4.getPath(), thirdPkgR4);
        AndroidPackageResolver.sKnownClusters.add(thirdApkR4.getPath());
        AndroidPackageResolver.sDevicePaths.put(THIRD, new AndroidPackageResolver.DevicePaths(THIRD_UID, "/data/app/third"));
        // Remove BMS path sources so any cache wipe cannot be masked by BMS path re-discovery
        AndroidPackageResolver.legacyApkByPkg.remove(THIRD);
        PackageManagerAdapter.ohAppJsonMap.remove(THIRD);
        PackageManagerAdapter.admittedRecords.remove(THIRD);
        GmsM403Flags.d2 = false;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        GmsM403Flags.anyEnabled = false;
        List<ResolveInfo> r4OffImplicit = pm.queryIntentServices(new Intent("svc.SHARED"), null, 0, USER).getList();
        check(r4OffImplicit.size() == 1 && THIRD.equals(r4OffImplicit.get(0).serviceInfo.packageName)
                && AndroidPackageResolver.sParsed.containsKey(thirdApkR4.getPath())
                && AndroidPackageResolver.sApkPathByPkg.containsKey(THIRD),
                "R4-A5 switching to OFF preserves shared parse cache (1 implicit candidate when BMS path query returns empty), got=" + r4OffImplicit.size());
        // Also ensure vis 0->1 (d2=0, vis=1) preserves warm self APP via sWarmPackagesBeforeFlip (kills M4C_F4_vis_off_drops_warm_peer)
        setupWorld(false, true, true, true);
        GmsM403Flags.d2 = false;
        GmsM403Flags.visibility = false;
        GmsM403Flags.content = false;
        GmsM403Flags.anyEnabled = false;
        PackageManagerAdapter.packageReadRoute();
        check(pm.queryIntentServices(new Intent("svc.APP").setPackage(APP), null, 0, USER).getList().size() == 1,
                "R4-A5 warm self APP before vis 0->1");
        GmsM403Flags.d2 = false;
        GmsM403Flags.visibility = true;
        GmsM403Flags.anyEnabled = true;
        List<ResolveInfo> r4VisOnWarmSelf = pm.queryIntentServices(new Intent("svc.APP"), null, 0, USER).getList();
        check(r4VisOnWarmSelf.size() == 1 && APP.equals(r4VisOnWarmSelf.get(0).serviceInfo.packageName),
                "R4-A5 vis 0->1 (d2=0) preserves warm self APP via sWarmPackagesBeforeFlip");

        // R4-R1: Codex exact repro — declarative provider path (findDeclaredProvider) MUST deep-copy ProviderInfo + ApplicationInfo
        // before normalize; mutating the externally-returned ProviderInfo (as in ContentProviderHolder.info) MUST NOT corrupt
        // the parser's cached ProviderInfo/ApplicationInfo, and a 2nd query MUST still return clean redacted paths!
        setupWorld(true, true, true, true);
        switchCaller(VENDING, VENDING_UID, true);
        GmsModernMetadata.parsed.put(VENDING, makeModernPkg(VENDING, 102L, false, "com.android.vending.prov", APP));
        PackageParser.Package appParsedR4 = AndroidPackageResolver.apkFixtures.get(apkFile("app").getPath());
        ProviderInfo cachedDeclInfo = appParsedR4.providers.get(0).info;
        cachedDeclInfo.metaData = null; // Mirror AOSP generateProviderInfo returning shared p.info when no metadata
        ApplicationInfo cachedDeclApp = cachedDeclInfo.applicationInfo;
        String origCachedDataDir = cachedDeclApp.dataDir;
        ProviderInfo decl1 = AndroidPackageResolver.findDeclaredProvider(APP, "auth.app");
        check(decl1 != null && decl1 != cachedDeclInfo && decl1.applicationInfo != null && decl1.applicationInfo != cachedDeclApp,
                "R4-R1 findDeclaredProvider deep-copies ProviderInfo and ApplicationInfo away from parser cache");
        check(decl1.applicationInfo.dataDir == null
                && decl1.applicationInfo.credentialProtectedDataDir == null
                && decl1.applicationInfo.deviceProtectedDataDir == null,
                "R4-R1 1st findDeclaredProvider returns redacted foreign dataDir/CE/DE, got=" + decl1.applicationInfo.dataDir);
        // Simulate external caller mutating ContentProviderHolder.info / info.applicationInfo
        decl1.authority = "mutated.by.holder";
        decl1.applicationInfo.dataDir = "/mutated/holder/dataDir";
        decl1.applicationInfo.credentialProtectedDataDir = "/mutated/holder/ce";
        check("auth.app".equals(cachedDeclInfo.authority) && Objects.equals(origCachedDataDir, cachedDeclApp.dataDir),
                "R4-R1 mutating returned ProviderInfo/ApplicationInfo leaves parser cache untouched");
        ProviderInfo decl2 = AndroidPackageResolver.findDeclaredProvider(APP, "auth.app");
        check(decl2 != null && decl2 != decl1 && "auth.app".equals(decl2.authority)
                && decl2.applicationInfo != null && decl2.applicationInfo != decl1.applicationInfo
                && decl2.applicationInfo.dataDir == null
                && decl2.applicationInfo.credentialProtectedDataDir == null
                && decl2.applicationInfo.deviceProtectedDataDir == null,
                "R4-R1 2nd findDeclaredProvider returns fresh redacted copy unaffected by prior holder mutation");

        System.out.println("M4C_CONSISTENCY_PASS assertions=" + checks);
    }
}
"""


def compile_and_run(jdk: Path, aosp: Path, work: Path, texts: dict[str, str], label: str) -> str:
    d = work / label
    src = d / "src"
    cls = d / "classes"
    tmp_apks = d / "apks"
    cls.mkdir(parents=True)
    tmp_apks.mkdir(parents=True)

    files = dict(STUBS)
    for jf in sorted((aosp / "libcore/json/src/main/java/org/json").glob("*.java")):
        files["org/json/" + jf.name] = jf.read_text()
    for rel in WHOLE_FILES:
        body = texts[rel]
        m = re.search(r"^package\s+([\w.]+);", body, re.M)
        if not m:
            raise ValueError(f"no package declaration in {rel}")
        files[m.group(1).replace(".", "/") + "/" + Path(rel).name] = body

    # For test fixtures only: bind test cert SHA-256 pins in GmsPackageTrust so parseAdmittedForeignPackage's real
    # SHA-256 certificate verification runs end-to-end against real SHA-256 digests of our test certificates!
    import hashlib
    gms_pin_test = hashlib.sha256(b"gms-test-cert").hexdigest()
    gsf_pin_test = hashlib.sha256(b"gsf-test-cert").hexdigest()
    vend_pin_test = hashlib.sha256(b"vending-test-cert").hexdigest()
    trust_key = "adapter/packagemanager/GmsPackageTrust.java"
    trust_body = files[trust_key]
    # Replace the two real Google SHA-256 literals in the test copy ONLY with our test cert SHA-256 digests so
    # real MessageDigest.getInstance("SHA-256") verification in parseAdmittedForeignPackage runs unmodified!
    pins = re.findall(r'"([0-9a-f]{64})"', trust_body)
    if len(pins) >= 2:
        trust_body = trust_body.replace(pins[0], gms_pin_test, 1)
        trust_body = trust_body.replace(pins[1], gsf_pin_test, 1)
    files[trust_key] = trust_body

    files["adapter/packagemanager/PackageManagerAdapter.java"] = build_pma_harness(texts[ADAPTER])
    files["adapter/packagemanager/AndroidPackageResolver.java"] = build_resolver_harness(texts[RESOLVER])
    files["adapter/packagemanager/PackageInfoBuilder.java"] = build_builder_harness(texts[BUILDER])
    files["adapter/packagemanager/GmsModernMetadata.java"] = build_modern_metadata_harness(texts[MODERN])
    files["adapter/packagemanager/M4cConsistencyTest.java"] = DRIVER

    java_files = []
    for rel, body in files.items():
        dest = src / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body)
        java_files.append(str(dest))

    cp = subprocess.run([str(jdk / "javac"), "-nowarn", "-d", str(cls)] + java_files, capture_output=True, text=True)
    if cp.returncode != 0:
        sys.stderr.write(f"[{label}] javac failed:\n{cp.stderr}\n")
        return "NOCOMPILE"
    rn = subprocess.run([str(jdk / "java"), "-cp", str(cls), "adapter.packagemanager.M4cConsistencyTest", str(tmp_apks)],
                        capture_output=True, text=True)
    if rn.returncode == 0 and "M4C_RUNNER_STARTED" in rn.stdout and "M4C_CONSISTENCY_PASS" in rn.stdout:
        if label == "baseline":
            for line in rn.stdout.splitlines():
                if line.startswith("M4C_CONSISTENCY_PASS"):
                    print(line)
        return "PASS"
    # Fail-closed (Finding #7/#8): ONLY count as KILLED when JVM started our test and failed with our behavioral AssertionError!
    if (
        label != "baseline"
        and rn.returncode > 0
        and rn.returncode != 127
        and "M4C_RUNNER_STARTED" in rn.stdout
        and "java.lang.AssertionError: FAIL:" in rn.stderr
    ):
        return "KILLED"
    sys.stderr.write(f"[{label}] infra/unexpected failure rc={rn.returncode}\nSTDOUT:\n{rn.stdout}\nSTDERR:\n{rn.stderr}\n")
    return "INFRA_ERROR" if label != "baseline" else "FAIL"


def main() -> int:
    originals = {rel: (ROOT / rel).read_text() for rel in ALL_FILES}
    if mutanchors is not None and mutanchors.only():
        for name, rel, old, _ in MUTANTS:
            mutanchors.check(name, originals[rel], old)
        mutanchors.done(len(MUTANTS))
        return 0

    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    jdk = hostreq.jdk_bin("host_p27_m4c_uid_intent_consistency_test.py")
    aosp_env = os.environ.get("AOSP_ROOT")
    aosp_candidates = [Path(aosp_env)] if aosp_env else []
    aosp_candidates += [Path("~/aosp"), ROOT.parent / "aosp.17.0.0.r1"]
    aosp = next((p for p in aosp_candidates if (p / "libcore/json/src/main/java/org/json").is_dir()), None)
    if aosp is None:
        hostreq.skip("host_p27_m4c_uid_intent_consistency_test.py", "AOSP_ROOT org.json not found")
    with tempfile.TemporaryDirectory(prefix="m4c-consistency-") as td:
        work = Path(td)
        v = compile_and_run(jdk, aosp, work, originals, "baseline")
        if v != "PASS":
            print(f"baseline: {v}")
            return 1
        if not args.selftest_mutations:
            print("host_p27_m4c_uid_intent_consistency_test: PASS")
            return 0
        killed = 0
        failed_muts = []
        for name, rel, old, new in MUTANTS:
            if originals[rel].count(old) != 1:
                print(f"MUTANT {name}: BADPAT (count={originals[rel].count(old)})")
                failed_muts.append(name)
                continue
            mutated = dict(originals)
            mutated[rel] = originals[rel].replace(old, new, 1)
            mv = compile_and_run(jdk, aosp, work, mutated, name)
            print(f"mutant {name}: {mv}", flush=True)
            if mv == "KILLED":
                killed += 1
            else:
                failed_muts.append(f"{name}={mv}")
        if failed_muts:
            print(f"host_p27_m4c_uid_intent_consistency_test: FAIL killed={killed}/{len(MUTANTS)} survivors={failed_muts}")
            return 1
        print(f"host_p27_m4c_uid_intent_consistency_test: PASS mutants={killed}/{len(MUTANTS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
