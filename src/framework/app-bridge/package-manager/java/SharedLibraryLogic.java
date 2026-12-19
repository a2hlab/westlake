/*
 * SharedLibraryLogic.java
 *
 * <uses-library> as AOSP 17 resolves it for an app (R-ADP-076): which shared libraries exist on the device, how a
 * package's requested lists are adjusted for backward compatibility, and which libraries end up on its class loader.
 * Until now nothing resolved them: ApplicationInfo.sharedLibraryFiles / sharedLibraryInfos stayed null and LoadedApk
 * never added a library (ColorNote, handoff42, ctm: NoClassDefFoundError for org.apache.http.* classes).
 * No Android types: tool/tests/host_shared_library_test.py drives it.
 *
 * Source: frameworks/base android-17.0.0_r1
 *   services/core/java/com/android/server/SystemConfig.java          readLibrary :1235, SharedLibraryEntry :205-220
 *   services/core/java/com/android/server/pm/parsing/library/        PackageBackwardCompatibility :47-79 (order),
 *       PackageSharedLibraryUpdater (prefixRequiredLibrary / prefixImplicitDependency / removeLibrary),
 *       WearSdkUpdater, AndroidNetIpSecIkeUpdater, ComGoogleAndroidMapsUpdater, OrgApacheHttpLegacyUpdater,
 *       AndroidHidlUpdater, AndroidTestRunnerSplitUpdater, AndroidTestBaseUpdater, ApexSharedLibraryUpdater
 *   services/core/java/com/android/server/pm/SharedLibrariesImpl.java collectSharedLibraryInfos :1009,
 *       executeSharedLibrariesUpdateLPw :572, addSharedLibraryLPr :498; PackageManagerService :2215-2237 (builtin
 *       dependencies attached when they exist)
 *
 * Not modelled: WindowManagerExtensionsUpdater (flag-gated and HAS_WINDOW_EXTENSIONS_ON_DEVICE is false here),
 * static / SDK / native libraries (none on this device), platform_compat for AndroidTestBaseUpdater (the service is
 * absent here, so AOSP's own fallback applies: targetSdk > Q).  A required library this device does not have is not an
 * install failure here (AOSP: INSTALL_FAILED_MISSING_SHARED_LIBRARY) -- the app is already installed: it is reported
 * (Resolution.missingRequired, [PARTIAL] by the caller) and left out.
 */
package adapter.packagemanager;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class SharedLibraryLogic {

    // SharedLibraryNames
    public static final String ORG_APACHE_HTTP_LEGACY = "org.apache.http.legacy";
    public static final String ANDROID_TEST_BASE = "android.test.base";
    public static final String ANDROID_TEST_MOCK = "android.test.mock";
    public static final String ANDROID_TEST_RUNNER = "android.test.runner";
    public static final String ANDROID_HIDL_BASE = "android.hidl.base-V1.0-java";
    public static final String ANDROID_HIDL_MANAGER = "android.hidl.manager-V1.0-java";
    static final String COM_GOOGLE_ANDROID_MAPS = "com.google.android.maps";
    static final String WEAR_SDK = "wear-sdk";
    static final String ANDROID_NET_IPSEC_IKE = "android.net.ipsec.ike";
    static final int P = 28;   // Build.VERSION_CODES.P
    static final int Q = 29;   // Build.VERSION_CODES.Q

    private SharedLibraryLogic() {}

    /** SystemConfig.SharedLibraryEntry: a library this device has (its file exists). */
    public static final class Entry {
        public final String name;
        public final String file;
        public final String[] dependencies;
        final String onBootclasspathSince;
        final String onBootclasspathBefore;
        final boolean canBeSafelyIgnored;

        Entry(String name, String file, String[] dependencies, String since, String before, int sdkInt) {
            this.name = name;
            this.file = file;
            this.dependencies = dependencies;
            this.onBootclasspathSince = since;
            this.onBootclasspathBefore = before;
            this.canBeSafelyIgnored = (since != null && isAtLeast(since, sdkInt))
                    || (before != null && !isAtLeast(before, sdkInt));
        }
    }

    // -------------------------------------------------------------- the device's libraries

    private static final Pattern COMMENT = Pattern.compile("<!--.*?-->", Pattern.DOTALL);
    // <library> and <apex-library> alike (SystemConfig :968)
    private static final Pattern LIBRARY = Pattern.compile("<(?:apex-)?library\\b([^>]*)>");
    private static final Pattern ATTR = Pattern.compile("([\\w:-]+)\\s*=\\s*\"([^\"]*)\"");

    /**
     * SystemConfig.readLibrary over one permissions file: each <library> / <apex-library> name file [dependency] [min-device-sdk]
     * [max-device-sdk] [on-bootclasspath-since] [on-bootclasspath-before]/> whose sdk bounds admit this device and
     * whose file exists becomes an entry of `out` (a later one of the same name replaces the earlier, as
     * mSharedLibraries.put); the others are logged.
     */
    public static void readLibraries(String xml, int sdkInt, Predicate<String> fileExists,
                                     Map<String, Entry> out, List<String> log) {
        Matcher m = LIBRARY.matcher(COMMENT.matcher(xml).replaceAll(""));
        while (m.find()) {
            Map<String, String> a = new LinkedHashMap<>();
            Matcher am = ATTR.matcher(m.group(1));
            while (am.find()) a.put(am.group(1), am.group(2));
            String name = a.get("name");
            String file = a.get("file");
            if (name == null || file == null) {
                log.add("<library> without " + (name == null ? "name" : "file") + ": ignored");
                continue;
            }
            String min = a.get("min-device-sdk");
            String max = a.get("max-device-sdk");
            boolean allowedMin = min == null || isAtLeast(min, sdkInt);
            boolean allowedMax = max == null || isAtMost(max, sdkInt);
            boolean exists = fileExists.test(file);
            if (allowedMin && allowedMax && exists) {
                String dep = a.get("dependency");
                out.put(name, new Entry(name, file, dep == null ? new String[0] : dep.split(":"),
                        a.get("on-bootclasspath-since"), a.get("on-bootclasspath-before"), sdkInt));
            } else {
                log.add("Ignore shared library " + name + ":" + (allowedMin ? "" : " min-device-sdk=" + min)
                        + (allowedMax ? "" : " max-device-sdk=" + max) + (exists ? "" : " " + file + " does not exist"));
            }
        }
    }

    /** UnboundedSdkLevel.isAtLeast for a numeric level; a codename counts as unreleased (not yet reached). */
    static boolean isAtLeast(String version, int sdkInt) {
        Integer v = parseLevel(version);
        return v != null && sdkInt >= v;
    }

    static boolean isAtMost(String version, int sdkInt) {
        Integer v = parseLevel(version);
        return v == null || sdkInt <= v;
    }

    private static Integer parseLevel(String v) {
        try {
            return Integer.parseInt(v.trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    // -------------------------------------------------------------- PackageBackwardCompatibility

    /** The two requested lists of a package, updated in place (getUsesLibraries / getUsesOptionalLibraries). */
    public static final class Requested {
        public final List<String> required = new ArrayList<>();
        public final List<String> optional = new ArrayList<>();

        public Requested(List<String> required, List<String> optional) {
            if (required != null) for (String s : required) if (!this.required.contains(s)) this.required.add(s);
            if (optional != null) {
                for (String s : optional) {
                    if (!this.required.contains(s) && !this.optional.contains(s)) this.optional.add(s);
                }
            }
        }

        boolean present(String lib) {
            return required.contains(lib) || optional.contains(lib);
        }

        void remove(String lib) {
            required.remove(lib);
            optional.remove(lib);
        }

        void prefixRequired(String lib) {
            if (!present(lib)) required.add(0, lib);
        }

        void prefixImplicitDependency(String existing, String implicit) {
            if (present(implicit)) return;
            if (required.contains(existing)) {
                required.add(0, implicit);
            } else if (optional.contains(existing)) {
                optional.add(0, implicit);
            }
        }
    }

    /** PackageBackwardCompatibility.updatePackage: the updaters, in AOSP's order (sdkInt: the device's level). */
    public static void update(Requested r, int targetSdk, boolean isSystemApp, int sdkInt,
                              Map<String, Entry> libraries) {
        if (r.present(WEAR_SDK)) r.remove(WEAR_SDK);                 // WearSdkUpdater (on the BCP since Baklava)
        r.remove(ANDROID_NET_IPSEC_IKE);                              // AndroidNetIpSecIkeUpdater (BCP since S)
        r.remove(COM_GOOGLE_ANDROID_MAPS);                            // ComGoogleAndroidMapsUpdater
        if (targetSdk < P) r.prefixRequired(ORG_APACHE_HTTP_LEGACY);  // OrgApacheHttpLegacyUpdater
        if (targetSdk <= P && isSystemApp) {                          // AndroidHidlUpdater
            r.prefixRequired(ANDROID_HIDL_BASE);
            r.prefixRequired(ANDROID_HIDL_MANAGER);
        } else {
            r.remove(ANDROID_HIDL_BASE);
            r.remove(ANDROID_HIDL_MANAGER);
        }
        r.prefixImplicitDependency(ANDROID_TEST_RUNNER, ANDROID_TEST_MOCK);   // AndroidTestRunnerSplitUpdater
        if (targetSdk <= Q) {                                         // AndroidTestBaseUpdater (fallback: > Q)
            r.prefixRequired(ANDROID_TEST_BASE);
        } else {
            r.prefixImplicitDependency(ANDROID_TEST_RUNNER, ANDROID_TEST_BASE);
        }
        for (Entry e : libraries.values()) {                          // ApexSharedLibraryUpdater
            if (e.onBootclasspathBefore != null && isTargetSdkAtMost(targetSdk, e.onBootclasspathBefore)
                    && isAtLeast(e.onBootclasspathBefore, sdkInt)) {
                r.prefixRequired(e.name);
            }
            if (e.canBeSafelyIgnored) r.remove(e.name);
        }
    }

    private static boolean isTargetSdkAtMost(int targetSdk, String onBcpBefore) {
        Integer v = parseLevel(onBcpBefore);
        return v == null ? targetSdk < 10000 : targetSdk < v;
    }

    // -------------------------------------------------------------- collectSharedLibraryInfos

    /** What a package gets: its libraries (each with its dependencies), their files, and what it lacks. */
    public static final class Resolution {
        /** usesLibraryInfos: required then optional, the ones present. */
        public final List<Entry> libraries = new ArrayList<>();
        /** usesLibraryFiles: the libraries' own files, in that order (addSharedLibraryLPr: a builtin's path). */
        public final List<String> files = new ArrayList<>();
        /** Required libraries this device does not have (AOSP would refuse the install). */
        public final List<String> missingRequired = new ArrayList<>();
    }

    public static Resolution resolve(Requested r, Map<String, Entry> libraries) {
        Resolution out = new Resolution();
        LinkedHashSet<String> files = new LinkedHashSet<>();
        for (int pass = 0; pass < 2; pass++) {
            for (String name : pass == 0 ? r.required : r.optional) {
                Entry e = libraries.get(name);
                if (e == null) {
                    if (pass == 0) out.missingRequired.add(name);   // optional: "desires unavailable ...; ignoring"
                    continue;
                }
                out.libraries.add(e);
                files.add(e.file);
            }
        }
        out.files.addAll(files);
        return out;
    }

    /** A builtin library's dependencies that exist (PackageManagerService: attached only when present). */
    public static List<Entry> presentDependencies(Entry e, Map<String, Entry> libraries) {
        List<Entry> out = new ArrayList<>();
        for (String d : e.dependencies) {
            Entry de = libraries.get(d);
            if (de != null) out.add(de);
        }
        return out;
    }
}
