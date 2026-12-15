/*
 * ServiceTargetClassifier.java
 *
 * Classify the target of a service Intent BEFORE any OH IPC is issued.
 *
 * Without this step every startService/bindService target is treated as an OH
 * ServiceExtensionAbility, which is wrong for every Android <service>: the
 * module.json synthesized when an Android APK is installed carries no
 * per-service extensionAbility entry, a preinstalled system APK is not an OH
 * bundle at all, and an uninstalled package exists nowhere.  OH AMS then fails
 * with "extensionInfo empty" / "generate request error" for targets that never
 * belonged to it.
 *
 * Design: doc/design/core-service/service_extension_design_v2.html section 4.5.1
 */

package adapter.activity;

import android.app.ActivityThread;
import android.app.LoadedApk;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ParceledListSlice;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.os.Process;
import adapter.core.AdapterLog;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.PackageManagerAdapter;

import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

public final class ServiceTargetClassifier {

    private static final String TAG = "OH_SvcTarget";

    /** Cache of "does OH BMS know this bundle" — the probe costs a BMS IPC. */
    private static final Map<String, Boolean> sOhBundleKnown = new ConcurrentHashMap<>();

    public enum Kind {
        /** A: declared in an Android APK whose service runs in THIS process. */
        LOCAL_ANDROID,
        /** B: declared in an Android APK that runs in another process. */
        REMOTE_ANDROID,
        /** C: no APK declares it and OH BMS knows no such bundle. */
        ABSENT,
        /** D: not an Android component; an OH bundle owns the name. */
        OH_ABILITY
    }

    public static final class Target {
        public final Kind kind;
        /** Resolved component; null only when nothing could be resolved. */
        public final ComponentName component;
        /** Real manifest ServiceInfo; non-null for LOCAL_ANDROID / REMOTE_ANDROID. */
        public final ServiceInfo serviceInfo;

        Target(Kind kind, ComponentName component, ServiceInfo serviceInfo) {
            this.kind = kind;
            this.component = component;
            this.serviceInfo = serviceInfo;
        }

        @Override
        public String toString() {
            return kind + "[" + (component != null ? component.flattenToShortString() : "unresolved")
                    + (serviceInfo != null ? " proc=" + serviceInfo.processName : "") + "]";
        }
    }

    private ServiceTargetClassifier() {}

    /**
     * Classify a service Intent.  Never throws: an unusable target is reported
     * as ABSENT, which the caller turns into the AOSP "service not found"
     * answer (bindService -> false), not into an OH IPC.
     */
    public static Target classify(Intent service, String resolvedType) {
        if (service == null) {
            return new Target(Kind.ABSENT, null, null);
        }
        ComponentName cn = service.getComponent();
        if (cn == null) {
            // Class E: implicit Intent.  AOSP resolves it in AMS before the
            // service is ever touched; do the same here instead of shipping a
            // Want whose bundleName and abilityName are both empty.
            cn = resolveImplicit(service, resolvedType);
            if (cn == null) {
                AdapterLog.w(TAG, "classify: implicit service intent resolves to nothing: " + service);
                return new Target(Kind.ABSENT, null, null);
            }
        }

        ServiceInfo si = serviceInfoOf(cn);
        if (si != null) {
            boolean d2 = GmsD2Feature.enabled();
            if (d2 && !adapter.packagemanager.AndroidPackageResolver.canResolve(cn.getPackageName())) {
                return new Target(Kind.OH_ABILITY, cn, null);
            }
            final String servicePackage = cn.getPackageName();
            Kind kind = resolvedKind(d2, d2 ? ActivityThread.currentPackageName() : null, selfProcessName(),
                    cn, si, Process.myUid(), () -> sharesInstalledProcess(servicePackage));
            return new Target(kind, cn, si);
        }

        // An Android package (its APK parses) has no enabled service of that name: not
        // declared, or disabled (android:enabled="false" / a DISABLED setting), for which
        // getServiceInfo returns null.  AOSP retrieveServiceLocked then finds nothing and
        // startService returns null / bindService false -- never an OH ability.
        if (adapter.packagemanager.AndroidPackageResolver.canResolve(cn.getPackageName())) {
            AdapterLog.w(TAG, "classify: " + cn.flattenToShortString()
                    + " is not an enabled service of Android package " + cn.getPackageName() + " -> ABSENT");
            return new Target(Kind.ABSENT, cn, null);
        }
        // No Android APK declares it.  Only now is an OH bundle plausible.
        return new Target(ohBundleKnown(cn.getPackageName()) ? Kind.OH_ABILITY : Kind.ABSENT,
                cn, null);
    }

    // ------------------------------------------------------------------

    /** LOCAL or REMOTE for a resolved Android service (D2: GMS Chimera labels map to GMS's process). */
    static Kind resolvedKind(boolean d2, String ownPackage, String self, ComponentName cn, ServiceInfo si,
            int myUid, java.util.function.BooleanSupplier sharesInstalledProcess) {
        String declared = (si.processName != null && !si.processName.isEmpty()) ? si.processName : cn.getPackageName();
        String targetProc = D2ServiceRouter.hostProcess(d2, cn.getPackageName(), declared);
        D2ServiceRouter.Route route = D2ServiceRouter.route(d2, ownPackage, self, cn.getPackageName(), targetProc);
        boolean local = route == D2ServiceRouter.Route.LOCAL;
        if (d2) {
            local = si.applicationInfo != null && si.applicationInfo.uid == myUid
                    && (si.flags & (ServiceInfo.FLAG_ISOLATED_PROCESS
                            | ServiceInfo.FLAG_EXTERNAL_SERVICE)) == 0
                    && (local || (targetProc.equals(self) && sharesInstalledProcess.getAsBoolean()));
        }
        return local ? Kind.LOCAL_ANDROID : Kind.REMOTE_ANDROID;
    }

    private static boolean sharesInstalledProcess(String packageName) {
        if (PackageManagerAdapter.d2InstalledUid(packageName) != Process.myUid()) return false;
        // Android's ordinary process key is (uid, processName). A fresh same-UID
        // manifest can load here even when this process has not loaded the package yet.
        ActivityThread thread = ActivityThread.currentActivityThread();
        LoadedApk loaded = thread == null ? null : thread.peekPackageInfo(packageName, true);
        return loaded == null || loaded.getApplicationInfo().uid == Process.myUid();
    }

    private static ComponentName resolveImplicit(Intent service, String resolvedType) {
        try {
            ParceledListSlice<?> slice = ActivityThread.getPackageManager()
                    .queryIntentServices(service, resolvedType,
                            PackageManager.GET_META_DATA, 0);
            if (slice == null) return null;
            List<?> list = slice.getList();
            if (list == null || list.isEmpty()) return null;
            Object first = list.get(0);
            if (!(first instanceof ResolveInfo)) return null;
            ServiceInfo si = ((ResolveInfo) first).serviceInfo;
            if (si == null || si.packageName == null || si.name == null) return null;
            return new ComponentName(si.packageName, si.name);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "resolveImplicit failed: " + t);
            return null;
        }
    }

    private static ServiceInfo serviceInfoOf(ComponentName cn) {
        try {
            return ActivityThread.getPackageManager()
                    .getServiceInfo(cn, PackageManager.GET_META_DATA, 0);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "getServiceInfo(" + cn.flattenToShortString() + ") failed: " + t);
            return null;
        }
    }

    private static boolean ohBundleKnown(String pkg) {
        if (pkg == null || pkg.isEmpty()) return false;
        Boolean cached = sOhBundleKnown.get(pkg);
        if (cached != null) return cached;
        boolean known = false;
        try {
            known = ActivityThread.getPackageManager().getPackageInfo(pkg, 0, 0) != null;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "ohBundleKnown(" + pkg + ") failed: " + t);
        }
        sOhBundleKnown.put(pkg, known);
        return known;
    }

    private static String selfProcessName() {
        try {
            String p = ActivityThread.currentProcessName();
            if (p != null && !p.isEmpty()) return p;
        } catch (Throwable ignored) {
        }
        try {
            ActivityThread at = ActivityThread.currentActivityThread();
            if (at != null && at.getApplication() != null) {
                return at.getApplication().getPackageName();
            }
        } catch (Throwable ignored) {
        }
        return null;
    }
}
