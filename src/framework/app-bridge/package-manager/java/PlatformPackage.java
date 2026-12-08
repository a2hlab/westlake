/*
 * PlatformPackage.java
 *
 * The platform package "android" -- framework-res.apk -- parsed as AOSP 17 parses it: PackageParser2
 * (ParsingPackageUtils) and PackageInfoCommonUtils.generate, exactly as PackageManager.getPackageArchiveInfo(String,
 * PackageInfoFlags) does (frameworks/base android-17.0.0_r1 core/java/android/content/pm/PackageManager.java
 * :9289-9339), then PMS's device facts for the platform (AndroidPackageResolver.applyPlatformPaths).
 *
 * Why not the legacy android.content.pm.PackageParser the resolver uses for apps: it rejects framework-res.  Its
 * parsePermission (PackageParser.java :3270-3278) refuses a protection flag on any base but signature, and
 * framework-res declares ~140 "internal|..." and "normal|appop" permissions, which the current rule accepts
 * (ParsedPermissionUtils.parsePermission: flags other than appop / instant / runtimeOnly need signature or internal).
 * On r5 every parse of framework-res failed ("<permission>  protectionLevel specifies a non-instant flag but is not
 * based on signature type"), so "android" stayed unresolved (R-ADP-062) and the framework permission table was
 * empty (R-ADP-060: no normal permission granted).  AOSP scans framework-res with PackageParser2 too.
 *
 * One parse per process, without certificates; the certificates are then verified separately
 * (ParsingPackageUtils.getSigningDetails, full verification) in their own try, so an unsigned framework-res -- or a
 * certificate check that throws -- still gives its permission definitions but never resolves as "android" (no
 * made-up signature: [PARTIAL], once).  The parse input is ParseTypeImpl.forParsingWithoutPlatformCompat(), AOSP's
 * input for parsing outside PMS without the platform_compat service (which an app process here does not have:
 * forDefaultParsing would look it up and fail its first query).  A parse failure that reads the file (an IOException
 * in the cause chain) or an Error is retried on the next call; any other parse failure is decided for the process.
 */
package adapter.packagemanager;

import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.SigningDetails;
import android.content.pm.parsing.result.ParseResult;
import android.content.pm.parsing.result.ParseTypeImpl;
import android.os.UserHandle;

import adapter.core.AdapterLog;

import com.android.internal.pm.parsing.PackageInfoCommonUtils;
import com.android.internal.pm.parsing.PackageParser2;
import com.android.internal.pm.parsing.PackageParserException;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import com.android.internal.pm.pkg.component.ParsedPermission;
import com.android.internal.pm.pkg.parsing.ParsingPackageUtils;
import com.android.server.pm.pkg.AndroidPackage;

import java.io.File;
import java.util.Collections;
import java.util.Map;
import java.util.Set;

final class PlatformPackage {

    private static final String TAG = "OH_PkgResolver";
    private static final Object sLock = new Object();
    /** framework-res parsed (certificates set when they verified); null until parsed. */
    private static volatile AndroidPackage sPkg;
    /** A parse failure that is not retried: framework-res stays unparsed for the process. */
    private static volatile boolean sFailed;
    private static volatile Map<String, Integer> sPermissionLevels;
    private static volatile Map<String, ParsedPermission> sPermissions;

    private PlatformPackage() {}

    /** framework-res as parsed (signed or not), or null when it cannot be parsed. */
    static AndroidPackage parsed() {
        AndroidPackage p = sPkg;
        if (p != null || sFailed) return p;
        synchronized (sLock) {
            if (sPkg != null || sFailed) return sPkg;
            PackageParser2 parser = new PackageParser2(null, null, null, parsingCallback(feature -> false));
            try {
                ParsedPackage pp = parser.parsePackage(new File(AndroidPackageResolver.FRAMEWORK_RES), 0, false);
                String noCerts = collectCertificates(pp);
                if (noCerts != null) {
                    AdapterLog.partial(TAG, "getPackageInfo(\"android\"): framework-res.apk carries no platform "
                            + "signature (" + noCerts + "): the platform package stays unresolved "
                            + "(NameNotFoundException), never a made-up signature; its permissions are still known");
                }
                pp.hideAsFinal();
                AdapterLog.i(TAG, "[RESOLVE] framework-res parsed once for the process: " + pp.getPermissions().size()
                        + " permissions, " + pp.getActivities().size() + " activities retained");
                sPkg = pp;
                return pp;
            } catch (PackageParserException e) {
                if (AndroidPackageResolver.ioCause(e)) {
                    AdapterLog.w(TAG, "[RESOLVE] framework-res parse failed reading the file, retried on the next "
                            + "call: " + e);
                    return null;
                }
                fail(e);
                return null;
            } catch (Error e) {
                AdapterLog.w(TAG, "[RESOLVE] framework-res parse failed, retried on the next call: " + e);
                return null;
            } catch (RuntimeException e) {
                fail(e);
                return null;
            } finally {
                parser.close();
            }
        }
    }

    /**
     * Verifies framework-res's certificates and sets them on the parsed package; the reason when it has none.  Its own
     * try: a certificate check that throws only leaves "android" unresolved, never the permission table empty.
     */
    private static String collectCertificates(ParsedPackage pp) {
        try {
            ParseResult<SigningDetails> certs = ParsingPackageUtils.getSigningDetails(
                    ParseTypeImpl.forParsingWithoutPlatformCompat(), pp, false /* skipVerify */);
            if (!certs.isSuccess()) return certs.getErrorMessage();
            pp.setSigningDetails(certs.getResult());
            return null;
        } catch (RuntimeException e) {
            return String.valueOf(e);
        }
    }

    private static void fail(Throwable t) {
        sFailed = true;
        AdapterLog.partial(TAG, "framework-res.apk cannot be parsed (" + t + "): the platform package \"android\" "
                + "stays unresolved and no framework permission is known");
    }

    /** framework-res when its certificates verified: what resolves as "android"; else null. */
    static AndroidPackage signed() {
        AndroidPackage p = parsed();
        if (p == null) return null;
        SigningDetails d = p.getSigningDetails();
        return d != null && d.hasSignatures() ? p : null;
    }

    /**
     * getPackageInfo("android", flags): PackageInfoCommonUtils.generate, the direct-boot padding of
     * getPackageArchiveInfo, then the platform's device facts on the ApplicationInfo every component shares.
     */
    static PackageInfo packageInfo(long flags) {
        AndroidPackage p = signed();
        if (p == null) return null;
        PackageInfo pi = PackageInfoCommonUtils.generate(p, padDirectBoot(flags), UserHandle.myUserId());
        if (pi != null && pi.applicationInfo != null) {
            AndroidPackageResolver.applyPlatformPaths(pi.applicationInfo, AndroidPackageResolver.FRAMEWORK_RES);
        }
        return pi;
    }

    /** getApplicationInfo("android", flags): the ApplicationInfo of packageInfo (no component asked for). */
    static ApplicationInfo applicationInfo(long flags) {
        PackageInfo pi = packageInfo(flags & ~COMPONENTS);
        return pi == null ? null : pi.applicationInfo;
    }

    private static final long COMPONENTS = PackageManager.GET_ACTIVITIES | PackageManager.GET_RECEIVERS
            | PackageManager.GET_SERVICES | PackageManager.GET_PROVIDERS | PackageManager.GET_INSTRUMENTATION
            | PackageManager.GET_PERMISSIONS | PackageManager.GET_SIGNATURES | PackageManager.GET_SIGNING_CERTIFICATES;

    /** PackageManager.getPackageArchiveInfo: no direct-boot preference -> match both. */
    static long padDirectBoot(long flags) {
        if ((flags & (PackageManager.MATCH_DIRECT_BOOT_UNAWARE | PackageManager.MATCH_DIRECT_BOOT_AWARE)) == 0) {
            flags |= PackageManager.MATCH_DIRECT_BOOT_AWARE | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
        }
        return flags;
    }

    /** The platform's signing details for SigningLogic; null when "android" does not resolve. */
    static SigningLogic.Signing signing() {
        AndroidPackage p = signed();
        if (p == null) return null;
        SigningDetails d = p.getSigningDetails();
        return new SigningLogic.Signing(AndroidPackageResolver.certBytes(d.getSignatures()),
                d.hasPastSigningCertificates() ? AndroidPackageResolver.certBytes(d.getPastSigningCertificates()) : null);
    }

    /** framework-res's permission definitions, name -> protectionLevel (NormalPermissionPolicy.mergeDefinition). */
    static Map<String, Integer> permissionLevels() {
        Map<String, Integer> m = sPermissionLevels;
        if (m != null) return m;
        AndroidPackage p = parsed();
        if (p == null) return Collections.emptyMap();   // not cached: a retried failure may still parse
        Map<String, Integer> out = new java.util.HashMap<>();
        for (ParsedPermission perm : p.getPermissions()) {
            if (perm.getName() != null) NormalPermissionPolicy.mergeDefinition(out, perm.getName(), perm.getProtectionLevel());
        }
        AdapterLog.i(TAG, "[RESOLVE] framework-res permissions: " + out.size());
        m = Collections.unmodifiableMap(out);
        sPermissionLevels = m;
        return m;
    }

    /**
     * Real PermissionInfo declared by AOSP platform package "android" (framework-res.apk).
     * Returns a fresh copy on each call; never fabricates or relaxes protection levels, and
     * returns null for unknown or non-platform permissions.
     */
    static android.content.pm.PermissionInfo permissionInfo(String permissionName, int flags) {
        if (permissionName == null || permissionName.isEmpty()) return null;
        Map<String, ParsedPermission> map = sPermissions;
        if (map == null) {
            AndroidPackage p = parsed();
            if (p == null) return null;
            Map<String, ParsedPermission> built = new java.util.HashMap<>();
            for (ParsedPermission perm : p.getPermissions()) {
                if (perm != null && perm.getName() != null) {
                    built.putIfAbsent(perm.getName(), perm);
                }
            }
            map = Collections.unmodifiableMap(built);
            sPermissions = map;
        }
        ParsedPermission perm = map.get(permissionName);
        if (perm == null) return null;
        android.content.pm.PermissionInfo pi = new android.content.pm.PermissionInfo(perm.getBackgroundPermission());
        pi.name = perm.getName();
        pi.packageName = "android";
        pi.labelRes = perm.getLabelRes();
        pi.nonLocalizedLabel = perm.getNonLocalizedLabel();
        pi.icon = perm.getIcon();
        pi.banner = perm.getBanner();
        pi.logo = perm.getLogo();
        pi.group = perm.getGroup();
        pi.requestRes = perm.getRequestRes();
        pi.protectionLevel = perm.getProtectionLevel();
        pi.descriptionRes = perm.getDescriptionRes();
        pi.flags = perm.getFlags();
        Set<String> certs = perm.getKnownCerts();
        pi.knownCerts = (certs == null || certs.isEmpty())
                ? Collections.emptySet()
                : Collections.unmodifiableSet(new java.util.HashSet<>(certs));
        if ((flags & PackageManager.GET_META_DATA) != 0) {
            android.os.Bundle meta = perm.getMetaData();
            pi.metaData = (meta == null || meta.isEmpty()) ? null : new android.os.Bundle(meta);
        }
        return pi;
    }

    /** PackageManager.getPackageArchiveInfo's callback: no hidden-API / install-constraint lists, no change on. */
    static PackageParser2.Callback parsingCallback(java.util.function.Predicate<String> hasFeature) {
        return new PackageParser2.Callback() {
            @Override
            public boolean hasFeature(String feature) {
                return hasFeature.test(feature);
            }

            @Override
            public Set<String> getHiddenApiWhitelistedApps() {
                return Collections.emptySet();
            }

            @Override
            public Set<String> getInstallConstraintsAllowlist() {
                return Collections.emptySet();
            }

            @Override
            public boolean isChangeEnabled(long changeId, ApplicationInfo appInfo) {
                return false;
            }
        };
    }
}
