/*
 * BootFlags -- the AOSP aconfig flags the adapter reads, through the names framework.jar really carries.
 *
 * AOSP 17 framework.jar keeps its generated aconfig Flags classes only under their jarjar names,
 * com.android.internal.hidden_from_bootclasspath.<package>.Flags.  The original names (for example
 * android.app.admin.flags.Flags) exist only in the header jar the adapter compiles against.  This class
 * is on the BCP, so a direct call to an original name fails at run time in the boot class loader with
 * "NoClassDefFoundError: Class not found using the boot class loader; no stack trace available"; on the
 * r11 gate WeChat died of exactly that once device_policy was routed.
 *
 * Each flag therefore resolves the jarjar name reflectively, once, and every later read returns the cached
 * answer.  When the class or the method is missing, or the read throws, the value AOSP 17 builds in is
 * cached instead and one [PARTIAL] line is logged.  Nothing a read meets escapes to the calling app thread
 * except VirtualMachineError and ThreadDeath.
 *
 * No lock is held while resolving (Class.forName may run a Flags.<clinit>).  The thread that claims the
 * flag resolves it and publishes the answer; a read on that thread during its own resolution (a <clinit>
 * calling back here) and a read on another thread meanwhile both get the build value instead of waiting,
 * so no lock order or recursion exists.  A claim left by a thread that died while resolving is released by
 * the next reader, which claims once more.  The jarjar answer and the build value come from the same build;
 * they differ only if framework.jar does not match this product.  All eight flags are
 * read-only in the release this product uses (cp2a); the build values are the generated
 * out/soong/.intermediates/frameworks/base/{device_policy_aconfig_flags_lib, android.app.usage.flags-aconfig-java,
 * com.android.media.flags.bettertogether-aconfig-java, android.view.flags-aconfig-java} Flags.java answers.
 *
 * tool/tests/host_bcp_refs_test.py fails the build's jar on any type no BCP jar defines, so a new direct
 * reference to an original Flags name cannot ship again.
 */
package adapter.core;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.concurrent.atomic.AtomicReference;

public final class BootFlags {
    private static final String TAG = "OH_BootFlags";
    static final String HIDDEN = "com.android.internal.hidden_from_bootclasspath.";

    private static final Flag REMOVE_DEVICE_ADMIN_FEATURE_CHECKS =
            new Flag("android.app.admin.flags", "removeDeviceAdminFeatureChecks", true);
    private static final Flag GET_APP_BYTES_BY_DATA_TYPE_API =
            new Flag("android.app.usage", "getAppBytesByDataTypeApi", true);
    private static final Flag ENABLE_PRIVILEGED_ROUTING_FOR_MEDIA_ROUTING_CONTROL =
            new Flag("com.android.media.flags", "enablePrivilegedRoutingForMediaRoutingControl", true);
    private static final Flag HIDE_BT_ADDRESS_FROM_APPS_WITHOUT_BT_PERMISSION =
            new Flag("com.android.media.flags", "hideBtAddressFromAppsWithoutBtPermission", false);
    private static final Flag ENABLE_MIRRORING_IN_MEDIA_ROUTER_2 =
            new Flag("com.android.media.flags", "enableMirroringInMediaRouter2", false);
    private static final Flag ENABLE_FULL_SCAN_WITH_MEDIA_CONTENT_CONTROL =
            new Flag("com.android.media.flags", "enableFullScanWithMediaContentControl", true);
    private static final Flag ENABLE_ROUTE_VISIBILITY_CONTROL_API =
            new Flag("com.android.media.flags", "enableRouteVisibilityControlApi", true);
    private static final Flag REDACT_WEB_OTP_SMS_API =
            new Flag("android.view.flags", "redactWebOtpSmsApi", true);

    private BootFlags() {}

    /** android.app.admin.flags.Flags.removeDeviceAdminFeatureChecks(); AOSP 17 builds it true. */
    public static boolean removeDeviceAdminFeatureChecks() {
        return REMOVE_DEVICE_ADMIN_FEATURE_CHECKS.get();
    }

    /** android.app.usage.Flags.getAppBytesByDataTypeApi(); AOSP 17 builds it true. */
    public static boolean getAppBytesByDataTypeApi() {
        return GET_APP_BYTES_BY_DATA_TYPE_API.get();
    }

    /** com.android.media.flags.Flags.enablePrivilegedRoutingForMediaRoutingControl(); built true. */
    public static boolean enablePrivilegedRoutingForMediaRoutingControl() {
        return ENABLE_PRIVILEGED_ROUTING_FOR_MEDIA_ROUTING_CONTROL.get();
    }

    /** com.android.media.flags.Flags.hideBtAddressFromAppsWithoutBtPermission(); built false. */
    public static boolean hideBtAddressFromAppsWithoutBtPermission() {
        return HIDE_BT_ADDRESS_FROM_APPS_WITHOUT_BT_PERMISSION.get();
    }

    /** com.android.media.flags.Flags.enableMirroringInMediaRouter2(); built false. */
    public static boolean enableMirroringInMediaRouter2() {
        return ENABLE_MIRRORING_IN_MEDIA_ROUTER_2.get();
    }

    /** com.android.media.flags.Flags.enableFullScanWithMediaContentControl(); built true. */
    public static boolean enableFullScanWithMediaContentControl() {
        return ENABLE_FULL_SCAN_WITH_MEDIA_CONTENT_CONTROL.get();
    }

    /** com.android.media.flags.Flags.enableRouteVisibilityControlApi(); built true. */
    public static boolean enableRouteVisibilityControlApi() {
        return ENABLE_ROUTE_VISIBILITY_CONTROL_API.get();
    }

    /** android.view.flags.Flags.redactWebOtpSmsApi(); AOSP 17 builds it true. */
    public static boolean redactWebOtpSmsApi() {
        return REDACT_WEB_OTP_SMS_API.get();
    }

    /** One flag: resolved by the first reader, then answered from the cache. */
    private static final class Flag {
        private final String mPackage;
        private final String mName;
        private final boolean mBuildValue;
        /** null: unresolved; a Thread: that thread is resolving; a Boolean: the answer. */
        private final AtomicReference<Object> mState = new AtomicReference<>();

        Flag(String flagPackage, String name, boolean buildValue) {
            mPackage = flagPackage;
            mName = name;
            mBuildValue = buildValue;
        }

        boolean get() {
            Thread me = Thread.currentThread();
            for (int attempt = 0; ; attempt++) {
                Object s = mState.get();
                if (s instanceof Boolean) {
                    return (Boolean) s;
                }
                if (s instanceof Thread && s != me && !((Thread) s).isAlive() && attempt == 0) {
                    // A claim left by a thread that died while resolving: release it and claim once more.
                    mState.compareAndSet(s, null);
                    continue;
                }
                if (s != null || !mState.compareAndSet(null, me)) {
                    // Being resolved: by this thread (re-entered from a <clinit>) or by another one.
                    Object now = mState.get();
                    return now instanceof Boolean ? (Boolean) now : mBuildValue;
                }
                boolean published = false;
                try {
                    boolean v = read(mPackage, mName, mBuildValue);
                    mState.set(v);
                    published = true;
                    return v;
                } finally {
                    if (!published) {
                        mState.compareAndSet(me, null);   // VirtualMachineError / ThreadDeath: a later read retries
                    }
                }
            }
        }
    }

    /** The jarjar Flags class's answer for {@code name}; {@code buildValue} (logged) when it has none. */
    static boolean read(String flagPackage, String name, boolean buildValue) {
        String cls = HIDDEN + flagPackage + ".Flags";
        try {
            // A null loader (this class on the BCP) is the boot class loader, which holds framework.jar.
            Method m = Class.forName(cls, true, BootFlags.class.getClassLoader()).getMethod(name);
            return (Boolean) m.invoke(null);
        } catch (Throwable e) {
            Throwable c = e instanceof InvocationTargetException ? e.getCause() : e;
            if (c instanceof VirtualMachineError || c instanceof ThreadDeath) {
                throw (Error) c;
            }
            AdapterLog.partial(TAG, cls + "." + name + "() unavailable (" + e
                    + "); using the AOSP 17 build value " + buildValue);
            return buildValue;
        }
    }
}
