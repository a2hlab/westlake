#!/usr/bin/env python3
# host-suite: darwin-safe
"""Run the D2 package metadata cache contract (AOSP PackageManager.java.patch,
PackageManagerAdapter, AndroidPackageResolver, and native OHBundleMgrClient
BMS cache) on a host JVM + host C++17 compiler.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None
import host_p27_m403b_unverified_query_test as pm_fixture
from host_p27_delta_pr3_test import method, run

ROOT = pm_fixture.ROOT
PM = pm_fixture.PM
APR = pm_fixture.APR
CORE = 'src/framework/app-bridge/core/java/'
ENV, FLAGS, D2 = (CORE + name + '.java' for name in
                  ('OHEnvironment', 'GmsM403Flags', 'GmsD2Feature'))
PM_PATCH = 'src/aosp_patches/frameworks/base/core/java/android/content/pm/PackageManager.java.patch'
FWK_APPLY = 'build/inner/apply_aosp_fwk_patches.sh'
BMS_CPP = 'src/framework/app-bridge/package-manager/jni/oh_bundle_mgr_client.cpp'
FIXTURES = ROOT / 'tool/tests/fixtures/d2_package_cache'

JAVA_MUTANTS = [
    ('no-package-bypass', PM_PATCH,
     '+                public boolean bypass(PackageInfoQuery query) {\n'
     '+                    if (d2PackageCacheBypassEnabled()) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return true;\n'
     '+                    }\n'
     '+                    return super.bypass(query);\n'
     '+                }',
     '+                public boolean bypass(PackageInfoQuery query) {\n'
     '+                    if (false) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return true;\n'
     '+                    }\n'
     '+                    return super.bypass(query);\n'
     '+                }',
     {'inflight-client-repop-package': 'warm PackageInfo escaped bypass() when D2 started ON'}),
    ('no-application-bypass', PM_PATCH,
     '+                public boolean bypass(ApplicationInfoQuery query) {\n'
     '+                    if (d2PackageCacheBypassEnabled()) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return true;\n'
     '+                    }\n'
     '+                    return super.bypass(query);\n'
     '+                }',
     '+                public boolean bypass(ApplicationInfoQuery query) {\n'
     '+                    if (false) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return true;\n'
     '+                    }\n'
     '+                    return super.bypass(query);\n'
     '+                }',
     {'inflight-client-repop-application': 'warm ApplicationInfo escaped bypass() when D2 started ON'}),
    ('no-post-query-bypass-package', PM_PATCH,
     '+                    if (d2PackageCacheBypassEnabled()) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return getPackageInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     '+                    if (false) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return getPackageInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     {'inflight-client-repop-package': 'warm PackageInfo escaped post-query D2 recheck'}),
    ('no-post-query-bypass-application', PM_PATCH,
     '+                    if (d2PackageCacheBypassEnabled()) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return getApplicationInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     '+                    if (false) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return getApplicationInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     {'inflight-client-repop-application': 'warm ApplicationInfo escaped post-query D2 recheck'}),
    ('no-post-query-epoch-check-package', PM_PATCH,
     '+                    if (sD2BypassEpoch.get() != epochBefore) {\n'
     '+                        return getPackageInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     '+                    if (false) {\n'
     '+                        return getPackageInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     {'inflight-client-repop-package': 'warm PackageInfo escaped post-query epoch recheck'}),
    ('no-post-query-epoch-check-application', PM_PATCH,
     '+                    if (sD2BypassEpoch.get() != epochBefore) {\n'
     '+                        return getApplicationInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     '+                    if (false) {\n'
     '+                        return getApplicationInfoAsUserUncached(\n'
     '+                                query.packageName, query.flags, query.userId);\n'
     '+                    }',
     {'inflight-client-repop-application': 'warm ApplicationInfo escaped post-query epoch recheck'}),
    ('no-clear-on-bypass', PM_PATCH,
     '+            sD2BypassEpoch.incrementAndGet();\n'
     '+            sPackageInfoCache.clear();\n'
     '+            sApplicationInfoCache.clear();\n'
     '+            sD2BypassEpoch.incrementAndGet();\n'
     '+        } finally {',
     '+            sD2BypassEpoch.incrementAndGet();\n'
     '+            // mutant: skip sPackageInfoCache.clear()\n'
     '+            sApplicationInfoCache.clear();\n'
     '+            sD2BypassEpoch.incrementAndGet();\n'
     '+        } finally {',
     {'flip-off-on-off': 'version for com.example.target'}),
    ('sticky-disable-breaks-on-off', PM_PATCH,
     '+                public boolean bypass(ApplicationInfoQuery query) {\n'
     '+                    if (d2PackageCacheBypassEnabled()) {\n'
     '+                        bumpD2CacheBypassEpoch();\n'
     '+                        return true;\n'
     '+                    }',
     '+                public boolean bypass(ApplicationInfoQuery query) {\n'
     '+                    if (d2PackageCacheBypassEnabled()) {\n'
     '+                        disableLocal();\n'
     '+                        return true;\n'
     '+                    }',
     {'flip-off-on-off': 'UID or sourceDir for com.example.target',
      'start-on-then-off': 'UID or sourceDir for com.example.target'}),
    ('broken-rwlock-init', PM_PATCH,
     '+    private static final java.util.concurrent.locks.ReentrantReadWriteLock sD2CacheRwLock =\n'
     '+            new java.util.concurrent.locks.ReentrantReadWriteLock();',
     '+    private static final java.util.concurrent.locks.ReentrantReadWriteLock sD2CacheRwLock =\n'
     '+            null;',
     {'default-off': 'Exception:java.lang.NullPointerException'}),
    ('no-recompute-epoch-guard-package', PM_PATCH,
     '+                    PackageInfo result = getPackageInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (d2After || epochChanged) {',
     '+                    PackageInfo result = getPackageInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (false && (d2After || epochChanged)) {',
     {'inflight-client-repop-package': 'in-flight PackageInfo repopulated cleared client cache with stale v31'}),
    ('no-recompute-epoch-guard-application', PM_PATCH,
     '+                    ApplicationInfo result = getApplicationInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (d2After || epochChanged) {',
     '+                    ApplicationInfo result = getApplicationInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (false && (d2After || epochChanged)) {',
     {'inflight-client-repop-application': 'in-flight ApplicationInfo repopulated cleared client cache with stale v31'}),
    ('no-adapter-enforced-recheck-package', PM_PATCH,
     '+                    PackageInfo result = getPackageInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (d2After || epochChanged) {\n'
     '+                        sD2CacheRwLock.readLock().unlock();\n'
     '+                        if (d2After) {\n'
     '+                            bumpD2CacheBypassEpoch();\n'
     '+                        }\n'
     '+                        throw new D2UncachedResult(result, !d2Before || !adapterEnforced);',
     '+                    PackageInfo result = getPackageInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (d2After || epochChanged) {\n'
     '+                        sD2CacheRwLock.readLock().unlock();\n'
     '+                        if (d2After) {\n'
     '+                            bumpD2CacheBypassEpoch();\n'
     '+                        }\n'
     '+                        throw new D2UncachedResult(result, !d2Before);',
     {'inflight-client-repop-package': 'PackageInfo leaked after D2 ON->OFF(adapter)->ON+vis flip'}),
    ('no-adapter-enforced-recheck-application', PM_PATCH,
     '+                    ApplicationInfo result = getApplicationInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (d2After || epochChanged) {\n'
     '+                        sD2CacheRwLock.readLock().unlock();\n'
     '+                        if (d2After) {\n'
     '+                            bumpD2CacheBypassEpoch();\n'
     '+                        }\n'
     '+                        throw new D2UncachedResult(result, !d2Before || !adapterEnforced);',
     '+                    ApplicationInfo result = getApplicationInfoAsUserUncached(\n'
     '                             query.packageName, query.flags, query.userId);\n'
     '+                    boolean adapterEnforced = Boolean.TRUE.equals(sD2LocalEnforced.get());\n'
     '+                    sD2LocalEnforced.set(Boolean.FALSE);\n'
     '+                    sD2CacheRwLock.readLock().lock();\n'
     '+                    boolean d2After = d2PackageCacheBypassEnabled();\n'
     '+                    boolean epochChanged = sD2BypassEpoch.get() != epochBefore;\n'
     '+                    if (d2After || epochChanged) {\n'
     '+                        sD2CacheRwLock.readLock().unlock();\n'
     '+                        if (d2After) {\n'
     '+                            bumpD2CacheBypassEpoch();\n'
     '+                        }\n'
     '+                        throw new D2UncachedResult(result, !d2Before);',
     {'inflight-client-repop-application': 'ApplicationInfo leaked after D2 ON->OFF(adapter)->ON+vis flip'}),
    ('ignore-d2-default', PM_PATCH,
     '+            return Boolean.TRUE.equals(method.invoke(null));',
     '+            return Boolean.TRUE.equals(method.invoke(null)) || true;',
     {'default-off': 'version for com.example.target'}),
    ('no-package-visibility', PM,
     'int userId, PackageReadRoute route) {\n'
     '        if (route.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '        }\n'
     '        if (!m403Visible(packageName, route)) return null;\n'
     '        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {\n'
     '            // PR-M4b: the admitted, identity-bound route; sharedUserId',
     'int userId, PackageReadRoute route) {\n'
     '        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {\n'
     '            // PR-M4b: the admitted, identity-bound route; sharedUserId',
     {'warm': 'revoked key reached metadata or depended on an eviction event'}),
    ('no-application-visibility', PM,
     'int userId, PackageReadRoute route) {\n'
     '        if (route.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '        }\n'
     '        if (!m403Visible(packageName, route)) return null;\n'
     '        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {\n'
     '            // PR-M4b: the admitted, identity-bound route.\n',
     'int userId, PackageReadRoute route) {\n'
     '        if (GmsPackageQueries.foreignCoreCandidate(packageName, route)) {\n'
     '            // PR-M4b: the admitted, identity-bound route.\n',
     {'warm': 'revoked key reached metadata or depended on an eviction event'}),
    ('no-package-post-visibility', PM,
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (route.d2() || post.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '            post = packageReadRoute();\n'
     '            if (!route.d2() || !post.d2()) {\n'
     '                try {\n'
     '                    Class.forName("android.content.pm.PackageManager").getMethod("clearD2LocalEnforcement").invoke(null);\n'
     '                } catch (ReflectiveOperationException ignored) {\n'
     '                    // Older framework stub without dynamic bypass epoch hook.\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));\n'
     '        if (!m403Visible(packageName, post)) return null;\n'
     '        if (post.d2() && !route.d2()) result = redactPackageDataDirs(result, post);',
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (post.d2() && !route.d2()) result = redactPackageDataDirs(result, post);',
     {'race-package': 'in-flight PackageInfo delivered after visibility revocation'}),
    ('no-package-post-reread-after-clear', PM,
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (route.d2() || post.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '            post = packageReadRoute();\n'
     '            if (!route.d2() || !post.d2()) {\n'
     '                try {\n'
     '                    Class.forName("android.content.pm.PackageManager").getMethod("clearD2LocalEnforcement").invoke(null);\n'
     '                } catch (ReflectiveOperationException ignored) {\n'
     '                    // Older framework stub without dynamic bypass epoch hook.\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));\n'
     '        if (!m403Visible(packageName, post)) return null;\n'
     '        if (post.d2() && !route.d2()) result = redactPackageDataDirs(result, post);',
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (route.d2() || post.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '        }\n'
     '        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));\n'
     '        if (!m403Visible(packageName, post)) return null;\n'
     '        if (post.d2() && !route.d2()) result = redactPackageDataDirs(result, post);',
     {'race-package': 'PackageInfo escaped post-clear route re-read'}),
    ('no-application-post-visibility', PM,
     '        ApplicationInfo result = redactApplicationDataDirs(info, route);\n'
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (route.d2() || post.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '            post = packageReadRoute();\n'
     '            if (!route.d2() || !post.d2()) {\n'
     '                try {\n'
     '                    Class.forName("android.content.pm.PackageManager").getMethod("clearD2LocalEnforcement").invoke(null);\n'
     '                } catch (ReflectiveOperationException ignored) {\n'
     '                    // Older framework stub without dynamic bypass epoch hook.\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));\n'
     '        if (!m403Visible(packageName, post)) return null;',
     '        ApplicationInfo result = redactApplicationDataDirs(info, route);\n'
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();',
     {'race-application': 'in-flight ApplicationInfo delivered after visibility revocation'}),
    ('no-application-post-reread-after-clear', PM,
     '        ApplicationInfo result = redactApplicationDataDirs(info, route);\n'
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (route.d2() || post.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '            post = packageReadRoute();\n'
     '            if (!route.d2() || !post.d2()) {\n'
     '                try {\n'
     '                    Class.forName("android.content.pm.PackageManager").getMethod("clearD2LocalEnforcement").invoke(null);\n'
     '                } catch (ReflectiveOperationException ignored) {\n'
     '                    // Older framework stub without dynamic bypass epoch hook.\n'
     '                }\n'
     '            }\n'
     '        }\n'
     '        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));\n'
     '        if (!m403Visible(packageName, post)) return null;',
     '        ApplicationInfo result = redactApplicationDataDirs(info, route);\n'
     '        if (result == null) return null;\n'
     '        PackageReadRoute post = packageReadRoute();\n'
     '        if (route.d2() || post.d2()) {\n'
     '            try {\n'
     '                Class.forName("android.content.pm.PackageManager").getMethod("bumpD2CacheBypassEpoch").invoke(null);\n'
     '            } catch (ReflectiveOperationException ignored) {\n'
     '                // Older framework stub without dynamic bypass epoch hook.\n'
     '            }\n'
     '        }\n'
     '        if (post.visibility()) post = post.forUser(sUsers.canonicalUserId(userId));\n'
     '        if (!m403Visible(packageName, post)) return null;',
     {'race-application': 'ApplicationInfo escaped post-clear route re-read'}),
    ('use-local-identity-for-peer', PM,
     'if (android.os.Binder.getCallingUid() != android.os.Process.myUid()) {\n'
     '            String peer = adapter.activity.D2OperationPermission.authenticatedPackage();',
     'if (false) {\n            String peer = adapter.activity.D2OperationPermission.authenticatedPackage();',
     {'identities': 'PackageInfo leaked for com.example.self'}),
    ('no-locate-apk-epoch-guard', APR,
     '                    synchronized (sParsePublicationLock) {\n'
     '                        if (startEpoch == sParseEpoch\n'
     '                                && startPackageEpoch == sParsePackageEpochs.getOrDefault(pkgName, 0L)) {\n'
     '                            sApkPathByPkg.put(pkgName, path);\n'
     '                            return path;\n'
     '                        }\n'
     '                    }\n'
     '                    // Generation invalidated while resolving: retry against fresh state\n'
     '                    // rather than caching the stale path or returning a false null.\n'
     '                    continue;',
     '                    sApkPathByPkg.put(pkgName, path);\n'
     '                    return path;',
     {'resolver-backfill': 'stale locateApk returned uninstalled path after PACKAGE_REMOVED'}),
    ('no-deleted-apk-retry', APR,
     '                synchronized (sParsePublicationLock) {\n'
     '                    if (startEpoch != sParseEpoch\n'
     '                            || startPackageEpoch != sParsePackageEpochs.getOrDefault(pkgName, 0L)) {\n'
     '                        continue;\n'
     '                    }\n'
     '                }\n'
     '                return null;',
     '                return null;',
     {'resolver-backfill': 'stale locateApk returned pre-update path after PACKAGE_CHANGED'}),
    ('no-device-paths-epoch-guard', APR,
     '                String currentApk = sApkPathByPkg.get(pkgName);\n'
     '                if (epoch != sParseEpoch || pathEpoch != sParsePathEpochs.getOrDefault(key, 0L)\n'
     '                        || packageEpoch != sParsePackageEpochs.getOrDefault(pkgName, 0L)\n'
     '                        || currentApk == null || !key.equals(cachePath(currentApk))\n'
     '                        || cluster != sApkClusters.get(key) || pkg != sParsed.get(key)) {',
     '                String currentApk = sApkPathByPkg.get(pkgName);\n'
     '                if (epoch != sParseEpoch || pathEpoch != sParsePathEpochs.getOrDefault(key, 0L)\n'
     '                        || currentApk == null || !key.equals(cachePath(currentApk))\n'
     '                        || cluster != sApkClusters.get(key) || pkg != sParsed.get(key)) {',
     {'device-paths-backfill': 'stale devicePathsFor must reject after PACKAGE_CHANGED packageEpoch bump'}),
    ('no-device-paths-apk-key-guard', APR,
     '                        || currentApk == null || !key.equals(cachePath(currentApk))\n'
     '                        || cluster != sApkClusters.get(key) || pkg != sParsed.get(key)) {',
     '                        || cluster != sApkClusters.get(key) || pkg != sParsed.get(key)) {',
     {'device-paths-backfill': 'obsolete /v1 devicePathsFor must reject when current APK is /v2'}),
]

CPP_MUTANTS = [
    ('no-bms-cache-epoch-guard', BMS_CPP,
     '    if (!hasSnap || !snap.valid || (enabled && !snap.cacheable)\n'
     '            || snap.global != g_globalEvictEpoch\n'
     '            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {\n'
     '        t_lastPutInvalidated = true;\n'
     '        return;\n'
     '    }',
     '    (void)hasSnap; (void)snap; (void)isQa;',
     'BMS_STALE_RETURN:'),
    ('no-bms-qa-epoch-guard', BMS_CPP,
     '            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {',
     '            || (isQa ? false : (snap.bundle != BundleEpochLocked(bundleName)))) {',
     'BMS_QA_STALE_RETURN:'),
    ('no-bms-inflight-retry-bi', BMS_CPP,
     '    InfoCachePut(key, "bi", bundleName, json);\n'
     '    if (InfoCacheLastPutInvalidated()) {\n'
     '        if (++attempt < 4) goto retry;\n'
     '        return "";\n'
     '    }\n'
     '    return json;',
     '    InfoCachePut(key, "bi", bundleName, json);\n'
     '    if (false && InfoCacheLastPutInvalidated()) {\n'
     '        if (++attempt < 4) goto retry;\n'
     '        return "";\n'
     '    }\n'
     '    return json;',
     'BMS_STALE_RETURN:'),
    ('no-bms-inflight-retry-ai', BMS_CPP,
     '        InfoCachePut(key, "ai", bundleName, json);\n'
     '        if (InfoCacheLastPutInvalidated()) {\n'
     '            if (++attempt < 4) goto retry;\n'
     '            return "";\n'
     '        }\n'
     '        return json;',
     '        InfoCachePut(key, "ai", bundleName, json);\n'
     '        if (false && InfoCacheLastPutInvalidated()) {\n'
     '            if (++attempt < 4) goto retry;\n'
     '            return "";\n'
     '        }\n'
     '        return json;',
     'BMS_STALE_RETURN:'),
    ('no-bms-inflight-retry-qa', BMS_CPP,
     '    InfoCachePut(key, "qa", "", json);\n'
     '    if (InfoCacheLastPutInvalidated()) {\n'
     '        if (++attempt < 4) goto retry;\n'
     '        return "";\n'
     '    }\n'
     '    return json;',
     '    InfoCachePut(key, "qa", "", json);\n'
     '    if (false && InfoCacheLastPutInvalidated()) {\n'
     '        if (++attempt < 4) goto retry;\n'
     '        return "";\n'
     '    }\n'
     '    return json;',
     'BMS_QA_STALE_RETURN:'),
    ('no-bms-unready-get-epoch-record', BMS_CPP,
     '    if (!enabled) {\n'
     '        RecordPendingCacheEpoch(kd, CacheEpoch{\n'
     '            true, false, g_globalEvictEpoch, BundleEpochLocked(BundleNameFromCacheKey(key)), g_qaEvictEpoch\n'
     '        });\n'
     '        return false;\n'
     '    }',
     '    if (!enabled) {\n'
     '        ErasePendingCacheEpoch(kd);\n'
     '        return false;\n'
     '    }',
     'BMS_UNREADY_STALE_RETURN:'),
    ('no-bms-unready-put-epoch-check', BMS_CPP,
     '    const bool enabled = CacheEnabled();\n'
     '    CacheEpoch snap{};\n'
     '    const bool hasSnap = TakePendingCacheEpoch(kd, &snap);\n'
     '    std::lock_guard<std::mutex> lk(g_infoCacheMu);\n'
     '    const bool isQa = (kind != nullptr && strcmp(kind, "qa") == 0);\n'
     '    if (!hasSnap || !snap.valid || (enabled && !snap.cacheable)\n'
     '            || snap.global != g_globalEvictEpoch\n'
     '            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {\n'
     '        t_lastPutInvalidated = true;\n'
     '        return;\n'
     '    }\n'
     '    if (!enabled) return;',
     '    const bool enabled = CacheEnabled();\n'
     '    if (!enabled) {\n'
     '        ErasePendingCacheEpoch(kd);\n'
     '        return;\n'
     '    }\n'
     '    CacheEpoch snap{};\n'
     '    const bool hasSnap = TakePendingCacheEpoch(kd, &snap);\n'
     '    std::lock_guard<std::mutex> lk(g_infoCacheMu);\n'
     '    const bool isQa = (kind != nullptr && strcmp(kind, "qa") == 0);\n'
     '    if (!hasSnap || !snap.valid || (enabled && !snap.cacheable)\n'
     '            || snap.global != g_globalEvictEpoch\n'
     '            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {\n'
     '        t_lastPutInvalidated = true;\n'
     '        return;\n'
     '    }',
     'BMS_UNREADY_STALE_RETURN:'),
    ('no-bms-recovery-transition-invalidate', BMS_CPP,
     '    if (!hasSnap || !snap.valid || (enabled && !snap.cacheable)\n'
     '            || snap.global != g_globalEvictEpoch\n'
     '            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {\n'
     '        t_lastPutInvalidated = true;\n'
     '        return;\n'
     '    }\n'
     '    if (!enabled) return;',
     '    if (!hasSnap || !snap.valid\n'
     '            || snap.global != g_globalEvictEpoch\n'
     '            || (isQa ? (snap.qa != g_qaEvictEpoch) : (snap.bundle != BundleEpochLocked(bundleName)))) {\n'
     '        t_lastPutInvalidated = true;\n'
     '        return;\n'
     '    }\n'
     '    if (!enabled || !snap.cacheable) return;',
     'BMS_UNREADY_RECOVERY_RETURN:'),
    ('no-bms-snap-cacheable-guard', BMS_CPP,
     '    if (!hasSnap || !snap.valid || (enabled && !snap.cacheable)\n'
     '            || snap.global != g_globalEvictEpoch',
     '    if (!hasSnap || !snap.valid\n'
     '            || snap.global != g_globalEvictEpoch',
     'BMS_UNREADY_RECOVERY_RETURN:'),
    ('pending-epoch-clear-wipes-outer', BMS_CPP,
     '    if (t_pendingCacheEpoch.size() >= 64) {\n'
     '        t_pendingCacheEpoch.erase(t_pendingCacheEpoch.begin());\n'
     '    }',
     '    if (t_pendingCacheEpoch.size() >= 64) {\n'
     '        t_pendingCacheEpoch.clear();\n'
     '    }',
     'BMS_OUTER_EPOCH_LOST:'),
    ('no-bms-put-retry-cadence', BMS_CPP,
     '    t_lastPutInvalidated = false;\n'
     '    const PendingKeyDigest kd = DigestPendingKey(key);\n'
     '    const bool enabled = CacheEnabled();\n'
     '    CacheEpoch snap{};\n'
     '    const bool hasSnap = TakePendingCacheEpoch(kd, &snap);',
     '    t_lastPutInvalidated = false;\n'
     '    const PendingKeyDigest kd = DigestPendingKey(key);\n'
     '    CacheEpoch snap{};\n'
     '    const bool hasSnap = TakePendingCacheEpoch(kd, &snap);\n'
     '    if (!hasSnap || !snap.cacheable) return;\n'
     '    const bool enabled = CacheEnabled();',
     'BMS_RECOVERY_CADENCE:'),
]

CASES = (
    'default-off',
    'warm',
    'flip-off-on-off',
    'start-on-then-off',
    'uninitialized-d2-on',
    'identities',
    'race-package',
    'race-application',
    'inflight-client-repop-package',
    'inflight-client-repop-application',
    'resolver-backfill',
    'device-paths-backfill',
)


def methods(text, *signatures):
    return '\n'.join(method(text, sig) for sig in signatures)


def apply_pm_patch(pm_orig, patch_text, work_dir):
    rel = Path('frameworks/base/core/java/android/content/pm/PackageManager.java')
    target = work_dir / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(pm_orig, encoding='utf-8')
    res = subprocess.run(
        ['patch', '-p1', '--forward', '--batch'],
        cwd=work_dir, input=patch_text.encode('utf-8'),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if res.returncode != 0:
        raise RuntimeError(f'PackageManager.java.patch failed to apply: {res.stderr.decode()}')
    return target.read_text(encoding='utf-8')


def framework_sources(aosp, pm_patch_text, work_dir):
    base = aosp / 'frameworks/base/core/java/android'
    paths = ['app/PropertyInvalidatedCache.java', 'content/pm/PackageManager.java',
             'app/ApplicationPackageManager.java']
    originals = {path: (base / path).read_text(encoding='utf-8') for path in paths}
    cache, pm_orig, client = originals.values()
    if 'sD2CacheRwLock' in pm_orig:
        # AOSP tree already has PackageManager.java.patch applied (e.g. post-build gate);
        # read the unpatched baseline from git HEAD so patch-application & mutation tests run cleanly.
        clean = subprocess.run(
            ['git', '-C', str(aosp / 'frameworks/base'), 'show',
             'HEAD:core/java/android/content/pm/PackageManager.java'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        if clean.returncode == 0:
            pm_orig = clean.stdout.decode('utf-8')
    pm = apply_pm_patch(pm_orig, pm_patch_text, work_dir)
    cache_methods = methods(
        cache, 'public final void clear()', 'public void disableInstance()',
        'private static final void disableLocal(', 'public void disableLocal()',
        'public void disableForCurrentProcess()', 'public boolean isDisabled()',
        'public @Nullable Result query(')
    d2_fields_start = pm.index(
        '    private static final java.util.concurrent.locks.ReentrantReadWriteLock sD2CacheRwLock')
    d2_fields_end = pm.index('    private static final class D2UncachedResult')
    package_methods = (
        pm[d2_fields_start:d2_fields_end]
        + methods(pm, 'private static final class D2UncachedResult',
                  'private static String packageInfoApi()',
                  'private static boolean d2PackageCacheBypassEnabled()',
                  'public static void bumpD2CacheBypassEpoch()',
                  'public static void clearD2LocalEnforcement()',
                  'public static void invalidatePackageInfoCache()')
    )
    entry_methods = []
    for kind in ('Package', 'Application'):
        name = kind + 'Info'
        package_methods += '\n' + methods(
            pm, f'private static final class {name}Query',
            f'private static {name} get{name}AsUserUncached(',
            f'public static {name} get{name}AsUserCached(',
            f'public static void disable{name}Cache()')
        package_methods += (f'\nprivate static final PropertyInvalidatedCache<{name}Query, {name}> '
                            + method(pm, f's{name}Cache = new') + ';')
        entry_methods.append(method(client, f'public {name} get{name}AsUser(String packageName, {name}Flags'))
    return originals, cache_methods, package_methods, '\n'.join(entry_methods)


def sources(original, framework):
    stubs = pm_fixture.sources(original)
    del stubs['adapter.packagemanager.Probe']  # The provider test has its own flags fixture.
    env = original[ENV]
    src = original[PM]
    apr_src = original[APR]
    key = 'adapter.packagemanager.PackageManagerAdapter'
    fixture = stubs[key].replace(
        pm_fixture.method(pm_fixture.PM_FIXTURE, 'static PackageReadRoute packageReadRoute()'),
        methods(src, 'static PackageReadRoute packageReadRoute()', 'private static boolean admittedPackageReadCaller()'))
    if 'static String ordinaryApplicationInfoJson(' in fixture:
        fixture = fixture.replace(
            method(fixture, 'static String ordinaryApplicationInfoJson('),
            'static String ordinaryApplicationInfoJson(String pkg, PackageReadRoute route) {'
            ' var hook = CacheProbe.bmsJsonHook;'
            ' return hook != null ? hook.apply(pkg) : null; }',
            1,
        )
    else:
        fixture = fixture.rstrip()[:-1] + (
            'static String ordinaryApplicationInfoJson(String pkg, PackageReadRoute route) {'
            ' var hook = CacheProbe.bmsJsonHook;'
            ' return hook != null ? hook.apply(pkg) : null; }'
        ) + '}'
    discover_stub = (
        '' if 'd2DiscoverInstallation(' in fixture
        else 'static D2Installation d2DiscoverInstallation(String pkg) { return null; }\n'
    )
    stubs[key] = (fixture.rstrip()[:-1]
                  + discover_stub
                  + method(src, 'static void onPackageChanged(') + '}').replace(
        'class PackageManagerAdapter {', 'class PackageManagerAdapter implements IPackageManager {')
    stubs['adapter.core.AdapterLog'] = stubs['adapter.core.AdapterLog'].replace(
        'class AdapterLog {', 'class AdapterLog {public static void i(String tag, String message) {}')
    stubs['adapter.core.OHEnvironment'] = (
        'package adapter.core; public final class OHEnvironment {'
        + method(env, 'public static void initialize()')
        + 'private static void nativeInitialize() {} private static void nativeConnectToOHServices() {} }')
    stubs['adapter.core.GmsM403Flags'] = original[FLAGS]
    # Live volatile switch modeling U1's runtime persist gate so the same process can flip OFF<->ON.
    stubs['adapter.core.GmsD2Feature'] = original[D2].replace(
        'public static boolean enabled() {',
        'public static boolean enabled() {\n'
        '        var hook = adapter.packagemanager.CacheProbe.d2Hook;\n'
        '        if (hook != null) return hook.getAsBoolean();\n'
        '        if (android.os.SystemProperties.d2) return true;', 1)
    stubs['android.app.ActivityThread'] = stubs['android.app.ActivityThread'].replace(
        'public static adapter.packagemanager.PackageManagerAdapter getPackageManager(){return new adapter.packagemanager.PackageManagerAdapter();}',
        'private static final adapter.packagemanager.PackageManagerAdapter PM = new adapter.packagemanager.PackageManagerAdapter();'
        ' public static android.content.pm.IPackageManager getPackageManager(){return PM;}')
    stubs['android.os.RemoteException'] = (
        'package android.os; public class RemoteException extends Exception {'
        'public RuntimeException rethrowFromSystemServer() { return new RuntimeException(this); }}')
    stubs['android.content.pm.IPackageManager'] = '''
        package android.content.pm;
        import android.os.RemoteException;
        public interface IPackageManager {
            PackageInfo getPackageInfo(String name, long flags, int userId) throws RemoteException;
            ApplicationInfo getApplicationInfo(String name, long flags, int userId) throws RemoteException;
        }
        '''
    stubs['org.json.JSONObject'] = stubs['org.json.JSONObject'].replace(
        'public String optString(String k,String fallback){return text;}',
        '''public JSONObject optJSONObject(String key) {
            String pat = "\\"" + key + "\\":{";
            int i = text.indexOf(pat);
            if (i < 0) return null;
            int start = i + pat.length() - 1;
            int end = text.indexOf("}", start);
            if (end < 0) return null;
            try { return new JSONObject(text.substring(start, end + 1)); } catch (JSONException e) { return null; }
        }
        public String optString(String key, String def) {
            String pat = "\\"" + key + "\\":\\"";
            int i = text.indexOf(pat);
            if (i < 0) return text.startsWith("{") ? def : text;
            int start = i + pat.length();
            int end = text.indexOf("\\"", start);
            return end < 0 ? def : text.substring(start, end);
        }''',
        1,
    )
    key = 'android.content.pm.PackageInfo'
    stubs[key] = stubs[key].replace('public String packageName;',
                                   'public String packageName, signingInfo; public String[] signatures; public long versionCode;')
    key = 'adapter.packagemanager.AndroidPackageResolver'
    real_locate = method(apr_src, 'private static String locateApk(String pkgName,')
    real_locate = real_locate.replace('private static String locateApk(', 'static String locateApk(', 1)
    real_invalidate = method(apr_src, 'static void invalidate(String pkgName)')
    real_invalidate = real_invalidate.replace('static void invalidate(', 'private static void realInvalidate(', 1)
    real_device_paths = method(apr_src, 'private static DevicePaths devicePathsFor(')
    real_device_paths = real_device_paths.replace('private static DevicePaths devicePathsFor(', 'static DevicePaths devicePathsFor(', 1)
    apr_fields_and_methods = (
        'static final java.util.concurrent.ConcurrentHashMap<String, String> sApkPathByPkg = new java.util.concurrent.ConcurrentHashMap<>();\n'
        'private static final java.util.Set<String> sParseFailed = java.util.concurrent.ConcurrentHashMap.newKeySet();\n'
        'private static final java.util.concurrent.ConcurrentHashMap<String, java.util.List<ApkMemberStamp>> sApkClusters = new java.util.concurrent.ConcurrentHashMap<>();\n'
        'static final java.util.concurrent.ConcurrentHashMap<String, DevicePaths> sDevicePaths = new java.util.concurrent.ConcurrentHashMap<>();\n'
        'private static final java.util.Set<Object> sCertsFailed = new java.util.HashSet<>();\n'
        'private static final Object sParsePublicationLock = new Object();\n'
        'private static long sParseEpoch;\n'
        'private static final java.util.HashMap<String, Long> sParsePathEpochs = new java.util.HashMap<>();\n'
        'private static final java.util.HashMap<String, Long> sParsePackageEpochs = new java.util.HashMap<>();\n'
        'private static int sAdmittedReadsInFlight;\n'
        'static final class DevicePaths { final String tag; DevicePaths(String t) { this.tag = t; } }\n'
        'static final class IsolatedSplitsFailure extends RuntimeException { IsolatedSplitsFailure(String m) { super(m); } }\n'
        'private static DevicePaths readDevicePaths(String pkgName, String apkPath, android.content.pm.PackageParser.Package pkg, Object ignored, PackageManagerAdapter.PackageReadRoute route) {'
        ' var hook = CacheProbe.devicePathsHook;'
        ' return hook != null ? hook.apply(pkgName) : new DevicePaths("default"); }\n'
        'private static String platformApk() { return null; }\n'
        'private static String cachePath(String p) { return p; }\n'
        'private static void invalidateIsolatedSplits(String dir) {}\n'
        + real_locate + '\n'
        + real_device_paths + '\n'
        + real_invalidate + '\n'
        + 'static void invalidate(String name) { CacheProbe.resolverEvictions++; realInvalidate(name); }\n'
        + 'static void invalidateAuxiliary(String name) {}\n'
    )
    apr_body = stubs[key]
    apr_body = apr_body.replace(
        'static final java.util.Set<String> sKnownClusters=java.util.Set.of();',
        'static final java.util.Set<String> sKnownClusters=java.util.concurrent.ConcurrentHashMap.newKeySet();',
        1,
    )
    apr_body = apr_body.replace(
        pm_fixture.method(pm_fixture.OVERRIDES[key], 'static boolean canResolve(String n,'),
        'static boolean canResolve(String name, PackageManagerAdapter.PackageReadRoute route) {'
        ' return !name.equals("com.example.absent"); }').replace(
        'var p=PackageInfoBuilder.fromBundleInfo(n);p.applicationInfo.uid=1000;return p;',
        'return CacheProbe.metadata(n);')
    # Strip any duplicate stub locateApk if present in OVERRIDES before adding real locateApk.
    for sig in ('static String locateApk(String n,PackageManagerAdapter.PackageReadRoute route)',
                'static String locateApk(String n)'):
        if sig in apr_body:
            apr_body = apr_body.replace(method(apr_body, sig), '')
    apr_body = apr_body.replace(
        'package adapter.packagemanager;',
        'package adapter.packagemanager; import org.json.JSONObject;',
        1,
    )
    stubs[key] = apr_body.rstrip()[:-1] + '\n' + apr_fields_and_methods + '}'
    for fixture_file in FIXTURES.glob('*.java'):
        text = fixture_file.read_text(encoding='utf-8')
        package = text.split('package ', 1)[1].split(';', 1)[0]
        stubs[package + '.' + fixture_file.stem] = text
    _, cache_methods, package_methods, entry_methods = framework
    stubs['android.app.PropertyInvalidatedCache'] = stubs['android.app.PropertyInvalidatedCache'].replace(
        '// AOSP cache methods', cache_methods)
    stubs['android.content.pm.PackageManager'] = (
        stubs['android.content.pm.PackageManager'][:-1] + '''
        private @interface Nullable {}
        private @interface VisibleForTesting {}
        private @interface PackageInfoFlagsBits {}
        private @interface ApplicationInfoFlagsBits {}
        private static final int MAX_INFO_CACHE_ENTRIES = 2048;
        private static final String MODULE_SYSTEM = "system";
        private static class PermissionManager {
            static final String CACHE_KEY_PACKAGE_INFO_CACHE = "cache_key.package_info";
        }
        ''' + package_methods + '}').replace(
            'package android.content.pm;',
            'package android.content.pm; import android.app.*; import android.os.RemoteException; import java.util.Objects;')
    stubs['android.app.ApplicationPackageManager'] = stubs['android.app.ApplicationPackageManager'].replace(
        '// AOSP public getters', entry_methods)
    return stubs


def pick_cxx():
    env_cxx = os.environ.get('CXX')
    if env_cxx and shutil.which(env_cxx):
        return env_cxx
    for cand in ('clang++', 'c++', 'g++'):
        found = shutil.which(cand)
        if found:
            return found
    return None


def extract_cpp_function(src, start_marker):
    idx = src.index(start_marker)
    brace = src.index('{', idx)
    depth = 0
    for i in range(brace, len(src)):
        c = src[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[idx:i + 1]
    raise ValueError(f'unclosed C++ block for {start_marker}')


def run_native_bms_cache_test(bms_src, out_dir, label):
    cxx = pick_cxx()
    if cxx is None:
        raise RuntimeError('no C++ compiler available for native BMS cache backfill test')
    cache_start = bms_src.index('constexpr size_t kInfoCacheMax = 512;')
    cache_end = bms_src.index('bool OHBundleMgrClient::readCommittedSelf(')
    cache_block = bms_src[cache_start:cache_end]
    # Wrap cache_block inside an anonymous namespace matching oh_bundle_mgr_client.cpp
    get_bi = extract_cpp_function(bms_src, 'std::string OHBundleMgrClient::getBundleInfo(')
    get_ai = extract_cpp_function(bms_src, 'std::string OHBundleMgrClient::getApplicationInfo(')
    query_ai = extract_cpp_function(bms_src, 'std::string OHBundleMgrClient::queryAbilityInfos(')

    harness = r'''
#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <iostream>
#include <map>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#define LOGI(...) do {} while (0)
#define LOGW(...) do {} while (0)
#define LOGE(...) do {} while (0)

namespace nlohmann {
struct json {
    struct exception : std::runtime_error { using std::runtime_error::runtime_error; };
    std::string raw;
    bool isArr = false;
    std::vector<json> items;
    static json array() { json j; j.isArr = true; return j; }
    static json parse(const std::string& s) { json j; j.raw = s; return j; }
    bool contains(const std::string& key) const { return raw.find("\"" + key + "\"") != std::string::npos; }
    bool is_array() const { return false; }
    const json& operator[](const std::string&) const { return *this; }
    template <typename T> T get() const { return raw; }
    void push_back(const json& v) { items.push_back(v); }
    std::vector<json>::const_iterator begin() const { return items.begin(); }
    std::vector<json>::const_iterator end() const { return items.end(); }
    std::string dump() const {
        if (!isArr) return raw;
        std::string out = "[";
        for (size_t i = 0; i < items.size(); ++i) {
            if (i > 0) out += ",";
            out += items[i].raw;
        }
        out += "]";
        return out;
    }
};
}  // namespace nlohmann

namespace OHOS::AppExecFwk {
struct ApplicationInfo {
    std::string bundleName;
    std::string version;
};
struct BundleInfo {
    std::string name;
    std::string version;
    ApplicationInfo applicationInfo;
};
struct ElementName {
    ElementName(const std::string&, const std::string&, const std::string&) {}
};
struct AbilityInfo {
    std::string bundleName;
    std::string version;
};
}  // namespace OHOS::AppExecFwk

namespace OHOS::AAFwk {
struct Want {
    std::string action;
    void SetElement(const OHOS::AppExecFwk::ElementName&) {}
    void SetAction(const std::string& a) { action = a; }
    void SetUri(const std::string&) {}
    void SetType(const std::string&) {}
    void AddEntity(const std::string&) {}
};
}  // namespace OHOS::AAFwk

static std::atomic<bool> g_invalReady{true};
static std::atomic<int> g_startCalls{0};
static bool PackageCacheInvalidatorReady() { return g_invalReady.load(); }
static bool PackageCacheInvalidatorStart() {
    g_startCalls.fetch_add(1);
    return g_invalReady.load();
}
static int32_t ActiveUserId() { return 100; }
static int32_t MapAndroidToOhBundleFlags(int32_t f) { return f; }
static int32_t MapAndroidToOhAppFlags(int32_t f) { return f; }
static int32_t MapAndroidToOhAbilityFlags(int32_t f) { return f; }
static std::string BundleInfoToJson(const OHOS::AppExecFwk::BundleInfo& b) {
    return "{\"bi\":\"" + b.name + ":" + b.version + "\"}";
}
static std::string ApplicationInfoOnlyToJson(const OHOS::AppExecFwk::ApplicationInfo& a) {
    return "{\"ai\":\"" + a.bundleName + ":" + a.version + "\"}";
}
static std::string AbilityInfoToJson(const OHOS::AppExecFwk::AbilityInfo& a) {
    return "{\"qa\":\"" + a.bundleName + ":" + a.version + "\"}";
}

struct MockBundleMgr {
    std::mutex mu;
    std::map<std::string, std::string> versions;
    std::atomic<int> biCalls{0};
    std::atomic<int> aiCalls{0};
    std::atomic<int> qaCalls{0};
    std::atomic<bool> failAiOnce{false};
    std::atomic<bool> failQa{false};
    std::function<void(const std::string&)> onBi;
    std::function<void(const std::string&)> onAi;
    std::function<void()> onQa;

    bool GetBundleInfo(const std::string& name, int32_t, OHOS::AppExecFwk::BundleInfo& out, int32_t) {
        biCalls.fetch_add(1);
        std::string ver;
        std::function<void(const std::string&)> hook;
        {
            std::lock_guard<std::mutex> lk(mu);
            auto it = versions.find(name);
            if (it != versions.end()) ver = it->second;
            hook = onBi;
        }
        if (hook) hook(name);
        if (ver.empty()) return false;
        out.name = name;
        out.version = ver;
        out.applicationInfo.bundleName = name;
        out.applicationInfo.version = ver;
        return true;
    }

    bool GetApplicationInfo(const std::string& name, int32_t, int32_t, OHOS::AppExecFwk::ApplicationInfo& out) {
        aiCalls.fetch_add(1);
        if (failAiOnce.exchange(false)) return false;
        std::string ver;
        std::function<void(const std::string&)> hook;
        {
            std::lock_guard<std::mutex> lk(mu);
            auto it = versions.find(name);
            if (it != versions.end()) ver = it->second;
            hook = onAi;
        }
        if (hook) hook(name);
        if (ver.empty()) return false;
        out.bundleName = name;
        out.version = ver;
        return true;
    }

    bool QueryAbilityInfos(const OHOS::AAFwk::Want&, int32_t, int32_t, std::vector<OHOS::AppExecFwk::AbilityInfo>& out) {
        qaCalls.fetch_add(1);
        if (failQa.load()) return false;
        std::vector<OHOS::AppExecFwk::AbilityInfo> snap;
        std::function<void()> hook;
        {
            std::lock_guard<std::mutex> lk(mu);
            for (const auto& kv : versions) {
                snap.push_back(OHOS::AppExecFwk::AbilityInfo{kv.first, kv.second});
            }
            hook = onQa;
        }
        if (hook) hook();
        out = std::move(snap);
        return true;
    }
};

struct OHBundleMgrClient {
    MockBundleMgr* bundleMgr_ = nullptr;
    bool connect() { return bundleMgr_ != nullptr; }
    size_t clearBundleInfoCache();
    size_t evictBundle(const std::string& bundleName);
    std::string getBundleInfo(const std::string& bundleName, int32_t flags);
    std::string getApplicationInfo(const std::string& bundleName, int32_t flags);
    std::string queryAbilityInfos(const std::string& wantJson, int32_t androidFlags);
};

namespace {
''' + cache_block + '\n' + get_bi + '\n' + get_ai + '\n' + query_ai + r'''

static void fail(const char* code, const std::string& msg) {
    std::cerr << code << ": " << msg << "\n";
    std::exit(42);
}

struct Gate {
    std::mutex mu;
    std::condition_variable cv;
    bool entered = false;
    bool released = false;
    void arrive() {
        std::unique_lock<std::mutex> lk(mu);
        entered = true;
        cv.notify_all();
        cv.wait(lk, [&] { return released; });
    }
    void waitEntered() {
        std::unique_lock<std::mutex> lk(mu);
        cv.wait(lk, [&] { return entered; });
    }
    void release() {
        std::unique_lock<std::mutex> lk(mu);
        released = true;
        cv.notify_all();
    }
};

int main() {
    MockBundleMgr bms;
    OHBundleMgrClient client;
    client.bundleMgr_ = &bms;
    const std::string target = "com.example.target";

    // 1. Normal cache hit when no package event occurs.
    {
        std::lock_guard<std::mutex> lk(bms.mu);
        bms.versions[target] = "v1";
    }
    if (client.getBundleInfo(target, 0) != "{\"bi\":\"com.example.target:v1\"}")
        fail("BMS_NORMAL", "initial getBundleInfo mismatch");
    if (client.getApplicationInfo(target, 0) != "{\"ai\":\"com.example.target:v1\"}")
        fail("BMS_NORMAL", "initial getApplicationInfo mismatch");
    const int biBefore = bms.biCalls.load(), aiBefore = bms.aiCalls.load();
    if (client.getBundleInfo(target, 0) != "{\"bi\":\"com.example.target:v1\"}" || bms.biCalls.load() != biBefore)
        fail("BMS_CACHE_HIT", "getBundleInfo did not hit cache");
    if (client.getApplicationInfo(target, 0) != "{\"ai\":\"com.example.target:v1\"}" || bms.aiCalls.load() != aiBefore)
        fail("BMS_CACHE_HIT", "getApplicationInfo did not hit cache");

    // 2. A4 Update race on getBundleInfo: stale v1 IPC finishes AFTER evictBundle(target).
    client.clearBundleInfoCache();
    {
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v1";
            bms.onBi = [&](const std::string& n) {
                if (n == target) g.arrive();
            };
        }
        std::string staleRet;
        std::thread worker([&] { staleRet = client.getBundleInfo(target, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v2";
            bms.onBi = nullptr;
        }
        client.evictBundle(target);
        g.release();
        worker.join();
        if (staleRet != "{\"bi\":\"com.example.target:v2\"}")
            fail("BMS_STALE_RETURN", "in-flight getBundleInfo returned stale v1 after update evict: got " + staleRet);
        const std::string after = client.getBundleInfo(target, 0);
        if (after != "{\"bi\":\"com.example.target:v2\"}")
            fail("BMS_STALE_BACKFILL", "getBundleInfo backfilled stale v1 after update evict: got " + after);
    }

    // 3. A4 Uninstall race on getApplicationInfo: stale v2 IPC finishes AFTER evictBundle(target).
    client.clearBundleInfoCache();
    {
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v2";
            bms.onAi = [&](const std::string& n) {
                if (n == target) g.arrive();
            };
        }
        std::string staleRet;
        std::thread worker([&] { staleRet = client.getApplicationInfo(target, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions.erase(target);
            bms.onAi = nullptr;
        }
        client.evictBundle(target);
        g.release();
        worker.join();
        if (!staleRet.empty())
            fail("BMS_STALE_RETURN", "in-flight getApplicationInfo returned stale v2 after uninstall evict: got " + staleRet);
        const std::string after = client.getApplicationInfo(target, 0);
        if (!after.empty())
            fail("BMS_STALE_BACKFILL", "getApplicationInfo backfilled stale v2 after uninstall evict: got " + after);
    }

    // 4. A4 Global clear + getApplicationInfo->getBundleInfo fallback race.
    client.clearBundleInfoCache();
    {
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v3";
            bms.failAiOnce.store(true);
            bms.onBi = [&](const std::string& n) {
                if (n == target) g.arrive();
            };
        }
        std::string staleRet;
        std::thread worker([&] { staleRet = client.getApplicationInfo(target, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v4";
            bms.onBi = nullptr;
        }
        client.clearBundleInfoCache();
        g.release();
        worker.join();
        if (staleRet != "{\"ai\":\"com.example.target:v4\"}")
            fail("BMS_STALE_RETURN", "in-flight getApplicationInfo fallback returned stale v3 after clear: got " + staleRet);
        const std::string afterAi = client.getApplicationInfo(target, 0);
        if (afterAi != "{\"ai\":\"com.example.target:v4\"}")
            fail("BMS_STALE_BACKFILL", "getApplicationInfo fallback backfilled stale v3 after clear: got " + afterAi);
    }

    // 5. Codex Edge Case 5: real OHBundleMgrClient::queryAbilityInfos eviction race after evictBundle(target).
    client.clearBundleInfoCache();
    {
        const std::string wantJson = "{\"action\":\"android.intent.action.VIEW\"}";
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions.clear();
            bms.versions[target] = "v5";
            bms.onQa = [&]() { g.arrive(); };
        }
        std::string staleRet;
        std::thread worker([&] { staleRet = client.queryAbilityInfos(wantJson, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v6";
            bms.onQa = nullptr;
        }
        client.evictBundle(target);  // bumps g_qaEvictEpoch
        g.release();
        worker.join();
        if (staleRet != "[{\"qa\":\"com.example.target:v6\"}]")
            fail("BMS_QA_STALE_RETURN", "in-flight queryAbilityInfos returned stale v5 after evictBundle: got " + staleRet);
        const std::string afterQa = client.queryAbilityInfos(wantJson, 0);
        if (afterQa != "[{\"qa\":\"com.example.target:v6\"}]")
            fail("BMS_QA_STALE_BACKFILL", "stale queryAbilityInfos backfilled qa cache after evictBundle: got " + afterQa);
    }

    // 6. R3 D2-OFF recovery cadence: when invalidator is not ready, BOTH InfoCacheGet and
    // InfoCachePut advance g_startAttempts so 17 uncached getBundleInfo calls trigger 2 start retries
    // (attempts 1 and 33, matching main's exact 32-step cadence).
    client.clearBundleInfoCache();
    {
        g_invalReady.store(false);
        g_startCalls.store(0);
        {
            std::lock_guard<std::mutex> lk(g_infoCacheMu);
            g_startAttempts = 0;
        }
        for (int i = 0; i < 17; ++i) {
            const std::string got = client.getBundleInfo(target, 0);
            if (got != "{\"bi\":\"com.example.target:v6\"}") {
                g_invalReady.store(true);
                fail("BMS_UNREADY_STALE_RETURN", "unready getBundleInfo without eviction returned wrong payload: " + got);
            }
        }
        const int starts = g_startCalls.load();
        g_invalReady.store(true);
        if (starts != 2)
            fail("BMS_RECOVERY_CADENCE", "expected 2 invalidator start attempts across 17 uncached calls (main cadence), got " + std::to_string(starts));
    }

    // 7. R3 Codex Finding: 63 prior no-match queryAbilityInfos misses on the same thread
    // must NOT cause the 64th nested getApplicationInfo -> getBundleInfo miss to wipe the
    // outer getApplicationInfo epoch (FIFO drops only the oldest entry, never the active outer).
    client.clearBundleInfoCache();
    {
        std::string outerErr;
        std::thread worker([&] {
            bms.failQa.store(true);
            for (int i = 0; i < 63; ++i) {
                (void)client.queryAbilityInfos("{\"action\":\"miss." + std::to_string(i) + "\"}", 0);
            }
            bms.failQa.store(false);
            const std::string aiKey = InfoCacheKey("ai", target, 0);
            const std::string biKey = InfoCacheKey("bi", target, 0);
            std::string dummy;
            (void)InfoCacheGet(aiKey, &dummy);  // entry #64 (outer ai)
            (void)InfoCacheGet(biKey, &dummy);  // entry #65 (nested bi -> evicts #1, MUST keep #64!)
            InfoCachePut(biKey, "bi", target, "{\"bi\":\"v7\"}");
            // With NO eviction, outer ai MUST still retain its snapshot and cache cleanly!
            InfoCachePut(aiKey, "ai", target, "{\"bi\":\"v7\"}");
            if (InfoCacheLastPutInvalidated()) {
                outerErr = "OUTER_EPOCH_WIPED";
            }
        });
        worker.join();
        if (!outerErr.empty())
            fail("BMS_OUTER_EPOCH_LOST", "nested miss wiped outer getApplicationInfo pending epoch after 63 qa misses");
    }

    // 8. R3b A4 Sub-path 1: invalidator starts NOT ready (g_invalReady=false) at InfoCacheGet,
    // then (a) recovers + evictBundle arrives before InfoCachePut, and (b) stays unready while
    // evictBundle arrives before InfoCachePut -> BOTH must reject stale in-flight JSON and retry!
    client.clearBundleInfoCache();
    {
        // (a) unready at Get -> recovers + update evict before Put
        g_invalReady.store(false);
        {
            std::lock_guard<std::mutex> lk(g_infoCacheMu);
            g_startAttempts = 31;  // Get -> 32 (false), Put -> 33 (Start -> true)
        }
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v8";
            bms.onBi = [&](const std::string& n) {
                if (n == target) g.arrive();
            };
        }
        std::string staleRet;
        std::thread worker([&] { staleRet = client.getBundleInfo(target, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v9";
            bms.onBi = nullptr;
        }
        g_invalReady.store(true);
        client.evictBundle(target);
        g.release();
        worker.join();
        if (staleRet != "{\"bi\":\"com.example.target:v9\"}")
            fail("BMS_UNREADY_STALE_RETURN", "unready-Get->recovered-Put returned stale v8 after evict: got " + staleRet);
        const std::string after = client.getBundleInfo(target, 0);
        if (after != "{\"bi\":\"com.example.target:v9\"}")
            fail("BMS_UNREADY_STALE_RETURN", "unready-Get->recovered-Put backfilled stale v8: got " + after);
    }
    client.clearBundleInfoCache();
    {
        // (b) unready at Get AND stays unready at Put while evictBundle arrives mid-read
        g_invalReady.store(false);
        {
            std::lock_guard<std::mutex> lk(g_infoCacheMu);
            g_startAttempts = 1;  // Get -> 2 (false), Put -> 3 (false)
        }
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v9";
            bms.onBi = [&](const std::string& n) {
                if (n == target) g.arrive();
            };
        }
        std::string staleRet;
        std::thread worker([&] { staleRet = client.getBundleInfo(target, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v10";
            bms.onBi = nullptr;
        }
        client.evictBundle(target);
        g.release();
        worker.join();
        g_invalReady.store(true);
        if (staleRet != "{\"bi\":\"com.example.target:v10\"}")
            fail("BMS_UNREADY_STALE_RETURN", "unready-Get->unready-Put returned stale v9 after evict: got " + staleRet);
    }
    client.clearBundleInfoCache();
    {
        // (c) unready at Get -> BMS updates v10->v11 with missed event (no evictBundle!) ->
        // invalidator recovers before Put -> snap.cacheable==false MUST prevent caching stale v10!
        g_invalReady.store(false);
        {
            std::lock_guard<std::mutex> lk(g_infoCacheMu);
            g_startAttempts = 31;  // Get -> 32 (false), Put -> 33 (Start -> true)
        }
        Gate g;
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v10";
            bms.onBi = [&](const std::string& n) {
                if (n == target) g.arrive();
            };
        }
        std::string ret;
        std::thread worker([&] { ret = client.getBundleInfo(target, 0); });
        g.waitEntered();
        {
            std::lock_guard<std::mutex> lk(bms.mu);
            bms.versions[target] = "v11";
            bms.onBi = nullptr;
        }
        // Invalidator recovers after the missed update (no evictBundle fired):
        // The unready -> ready transition itself MUST trigger invalidation + bounded retry
        // so THIS in-flight call returns fresh v11 (never stale v10) AND caches v11.
        g_invalReady.store(true);
        g.release();
        worker.join();
        if (ret != "{\"bi\":\"com.example.target:v11\"}")
            fail("BMS_UNREADY_RECOVERY_RETURN", "unready->ready transition returned stale v10 on in-flight read: got " + ret);
        const std::string after = client.getBundleInfo(target, 0);
        if (after != "{\"bi\":\"com.example.target:v11\"}")
            fail("BMS_UNREADY_STALE_BACKFILL", "pre-subscription unready read poisoned cache on recovery: got " + after);
    }

    std::cout << "PASS native_bms_cache_backfill\n";
    return 0;
}
'''
    cdir = out_dir / ('native_' + label)
    cdir.mkdir(parents=True, exist_ok=True)
    cpp_path = cdir / 'bms_cache_test.cpp'
    bin_path = cdir / 'bms_cache_test'
    cpp_path.write_text(harness, encoding='utf-8')
    comp = subprocess.run(
        [cxx, '-std=c++17', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-pthread',
         str(cpp_path), '-o', str(bin_path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=45,
    )
    if comp.returncode != 0:
        raise RuntimeError(f'native BMS test compile failed ({label}): {comp.stderr}')
    return subprocess.run([str(bin_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--selftest-mutations', action='store_true')
    args = parser.parse_args()
    paths = [PM, pm_fixture.APR, pm_fixture.OBS, pm_fixture.DISPATCH, pm_fixture.TRANSPORT,
             pm_fixture.CONTENT, pm_fixture.WEBVIEW, *pm_fixture.WHOLE,
             ENV, D2, FLAGS, PM_PATCH, FWK_APPLY, BMS_CPP]
    original = {name: (ROOT / name).read_text(encoding='utf-8') for name in paths}
    if mutanchors is not None and mutanchors.only():
        for name, path, before, _, _ in JAVA_MUTANTS:
            mutanchors.check(name, original[path], before)
        for name, path, before, _, _ in CPP_MUTANTS:
            mutanchors.check(name, original[path], before)
        mutanchors.done(len(JAVA_MUTANTS) + len(CPP_MUTANTS))
    # Verify apply_aosp_fwk_patches.sh registers PackageManager.java.patch on its own uncommented line.
    if not re.search(r'(?m)^\s*"frameworks/base/core/java/android/content/pm/PackageManager\.java\.patch"\s*$',
                     original[FWK_APPLY]):
        raise RuntimeError('apply_aosp_fwk_patches.sh does not list PackageManager.java.patch')
    aosp = Path(os.environ.get('AOSP_ROOT', str(Path.home() / 'aosp')))
    if not (aosp / 'frameworks/base/core/java/android/content/pm/PackageManager.java').is_file():
        hostreq.skip(Path(__file__).name, 'AOSP 17 framework source required')
    jdk = hostreq.jdk_bin(__file__)
    out = args.out.resolve() if args.out else Path(tempfile.mkdtemp(prefix='d2-cache-'))
    out.mkdir(parents=True, exist_ok=True)

    base_fwk = framework_sources(aosp, original[PM_PATCH], out / 'patch-baseline')
    (out / 'SOURCE-SHA256.json').write_text(json.dumps({
        path: hashlib.sha256(text.encode()).hexdigest()
        for path, text in (original | base_fwk[0]).items()
    }, indent=2) + '\n')

    failures = False
    for name, path, before, after, expected_failures in [('baseline', None, None, None, None)] + (
            JAVA_MUTANTS if args.selftest_mutations else []):
        case = out / name
        case.mkdir()
        variant = original.copy()
        if path:
            if variant[path].count(before) != 1:
                raise ValueError(f'anchor cardinality changed for {name}')
            variant[path] = variant[path].replace(before, after, 1)
        fwk = base_fwk if path != PM_PATCH else framework_sources(aosp, variant[PM_PATCH], case / 'patch')
        files = []
        for fqcn, body in sources(variant, fwk).items():
            dest = case / (fqcn.replace('.', '/') + '.java')
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body, encoding='utf-8')
            files.append(dest)
        result = run(case, 'javac', [jdk / 'javac', '-d', case / 'classes', *sorted(files)])
        if result.returncode != 0:
            print(name, 'NOCOMPILE', result.returncode, file=sys.stderr, flush=True)
            print(result.stderr.decode('utf-8', 'replace'), file=sys.stderr, flush=True)
            return 1
        for test in (expected_failures if path else CASES):
            result = run(case, test, [jdk / 'java', '-cp', case / 'classes',
                                      'adapter.packagemanager.CacheProbe', test])
            if path:
                want_msg = expected_failures[test]
                if want_msg.startswith('Exception:'):
                    expected = want_msg[len('Exception:'):].encode()
                else:
                    expected = f'AssertionError: cache contract: {want_msg}\n'.encode()
                match = result.returncode == 1 and expected in result.stderr
            else:
                match = result.returncode == 0
            failures |= not match
            print(name, test, ('KILLED' if path else 'PASS') if match else 'FAIL',
                  result.returncode, flush=True)
            if not match:
                print(result.stderr.decode('utf-8', 'replace'), file=sys.stderr, flush=True)

    # Native C++ BMS cache backfill test (baseline + mutations)
    res_cpp = run_native_bms_cache_test(original[BMS_CPP], out, 'baseline')
    cpp_ok = res_cpp.returncode == 0 and 'PASS native_bms_cache_backfill' in res_cpp.stdout
    failures |= not cpp_ok
    print('baseline', 'native-bms-backfill', 'PASS' if cpp_ok else 'FAIL', res_cpp.returncode, flush=True)
    if not cpp_ok:
        print(res_cpp.stderr, file=sys.stderr, flush=True)

    if args.selftest_mutations:
        for name, path, before, after, marker in CPP_MUTANTS:
            if original[path].count(before) != 1:
                raise ValueError(f'anchor cardinality changed for {name}')
            mut_src = original[path].replace(before, after, 1)
            mres = run_native_bms_cache_test(mut_src, out, name)
            killed = mres.returncode == 42 and marker in mres.stderr
            failures |= not killed
            print(name, 'native-bms-backfill', 'KILLED' if killed else 'FAIL', mres.returncode, flush=True)
            if not killed:
                print(mres.stderr, file=sys.stderr, flush=True)

    return int(failures)


if __name__ == '__main__':
    sys.exit(main())
