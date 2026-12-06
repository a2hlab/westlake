/*
 * AdapterLog.java
 *
 * One logging vocabulary for every Framework-service adapter, and the single
 * gate for the "Adapter_Java" log switch item.
 *
 * Each adapter method is classified, and the classification is visible both in
 * the source (the tag in the javadoc/comment) and at runtime (this logger).
 * Before this class existed, ActivityManagerAdapter had its own
 * logBridged()/logStub() pair, the four sub-service adapters (jobscheduler /
 * appops / user / storage) had none at all, and a newly written adapter
 * invented a third set -- so "which methods are actually bridged" could not be
 * answered by grepping or by reading a log.
 *
 * The four classes, and what each one asserts:
 *
 *   BRIDGED    the call reaches an OH service and the answer comes from it.
 *   PARTIAL    OH covers part of the semantics; the remainder is DERIVED from
 *              what OH does report (never invented).  The message must say what
 *              was derived and from what.
 *   NO-EQUIV   OH has no such capability.  The method returns the value AOSP
 *              itself returns on a device lacking it (empty list, "unsupported"
 *              error code, an explicitly-defined "unknown" constant) -- never a
 *              fabricated success.
 *   SYSTEM     the AIDL method is system_server / signature-permission only.
 *              AOSP rejects ordinary callers with SecurityException; so do we.
 *
 * Note there is deliberately no STUB level.  The older
 * aosp_subsystem_adapter_design template had logStub() for "return a safe
 * default so framework does not NPE"; the No-Stub rule (CLAUDE.md) retired that
 * strategy, and NO_EQUIV replaced it -- the difference is that NO_EQUIV commits
 * to returning AOSP's own "cannot" answer rather than any convenient default.
 *
 * THE SWITCH (debug_bridge_design_v2.html section 3.6).  Every line written
 * through this class belongs to the "Adapter_Java" switch item (hilog domain
 * 0xD000F00 in the transport).  Its threshold defaults to WARN -- the
 * [BRIDGED]/[PARTIAL]/[STUB] traffic is output that does not exist on a real
 * Android device -- and is changed at runtime with OH's own command:
 *
 *     hdc shell "hilog -b I -T Adapter_Java"            open to INFO
 *     hdc shell "hilog -b X -T Adapter_Java"            off
 *     hdc shell "hilog -b D -T Adapter_Java --persist"  DEBUG, survives reboot
 *
 * on(level) compares against a cached threshold that is refreshed from the
 * native gate (OHEnvironment.nativeAdapterLogThreshold, backed by the hilog
 * level parameters) at most once per second, so a call site costs one
 * volatile read.  Inventory-class entries (NO-EQUIV / DEFERRED / SYSTEM) are
 * written at WARN so they stay visible in the default state.
 *
 * Design: doc/design/sub-service/aosp_subsystem_adapter_design.html §4.3
 */
package adapter.core;

import android.os.SystemClock;
import android.util.Log;

public final class AdapterLog {
    private AdapterLog() {}

    /** hilog domain of this switch item; mirrors oh_adapter_log_domains.h. */
    public static final int DOMAIN_JAVA = 0xD000F00;
    /** Adapter_Probe item (bring-up probes, default off); see probeOn(). */
    public static final int DOMAIN_PROBE = 0xD000F06;

    /** hilog level numbering (log_c.h); 8 is what "X" (off) resolves to. */
    public static final int DEBUG = 3;
    public static final int INFO = 4;
    public static final int WARN = 5;
    public static final int ERROR = 6;
    public static final int OFF = 8;

    private static final long REFRESH_MS = 1000;

    private static volatile int sThreshold = WARN;
    private static volatile long sNextRefreshMs = 0;
    // Set by a failed native lookup.  NOT sticky any more (2026-11-11): it only
    // marks that the LAST refresh failed; the next refresh (1 s later) asks the
    // native gate again.  The old sticky flag turned a single early failure --
    // e.g. a call before liboh_adapter_bridge.so is registered -- into WARN for
    // the rest of the process (Adapter_Java at I produced no INFO line at all,
    // device 2026-11-11; it worked in the 32-bit build, report PI-62).
    private static volatile boolean sNativeUnavailable = false;
    /**
     * Diagnostic switch (engineering rule 2): when true, each process writes ONE
     * WARN line "OH_AdapterLogGate" after its first successful threshold read and
     * after every failed one (bounded), stating pid, threshold and the failure.
     */
    static final boolean DIAG_GATE = true;
    private static volatile boolean sDiagFirstOkLogged = false;
    private static volatile int sDiagFailLogged = 0;
    private static volatile int sProbeThreshold = OFF;
    private static volatile long sProbeNextRefreshMs = 0;

    /**
     * True when a line of the given level would be written.  Call this
     * before building an expensive message.
     */
    public static boolean on(int level) {
        long now = SystemClock.uptimeMillis();
        if (now >= sNextRefreshMs) {
            sNextRefreshMs = now + REFRESH_MS;
            try {
                sThreshold = OHEnvironment.nativeAdapterLogThreshold(DOMAIN_JAVA);
                sNativeUnavailable = false;
                if (DIAG_GATE && !sDiagFirstOkLogged) {
                    sDiagFirstOkLogged = true;
                    Log.w("OH_AdapterLogGate", "pid=" + android.os.Process.myPid()
                            + " Adapter_Java threshold=" + sThreshold + " (3=D 4=I 5=W 8=X)");
                }
            } catch (UnsatisfiedLinkError e) {
                // Gate not reachable yet (library not loaded / natives not
                // registered): keep the compile-time default for this refresh
                // only and ask again next second.
                sNativeUnavailable = true;
                sThreshold = WARN;
                if (DIAG_GATE && sDiagFailLogged < 3) {
                    sDiagFailLogged++;
                    Log.w("OH_AdapterLogGate", "pid=" + android.os.Process.myPid()
                            + " native gate unavailable (" + e + "), default WARN, retry in 1 s");
                }
            }
        }
        return level >= sThreshold;
    }

    /**
     * True while the Adapter_Probe item is open ("hilog -b D -T Adapter_Probe").
     * Bring-up probes (AppSchedulerBridge.probeLog and friends) check this and
     * are silent by default; same 1 s refresh as on().
     */
    public static boolean probeOn() {
        long now = SystemClock.uptimeMillis();
        if (now >= sProbeNextRefreshMs) {
            sProbeNextRefreshMs = now + REFRESH_MS;
            try {
                sProbeThreshold = OHEnvironment.nativeAdapterLogThreshold(DOMAIN_PROBE);
            } catch (UnsatisfiedLinkError e) {
                // Same non-sticky rule as on(): off for this refresh, retry next second.
                sProbeThreshold = OFF;
            }
        }
        return DEBUG >= sProbeThreshold;
    }

    // ---- plain levels, for direct Log.* call sites routed here (phase 1) ----

    public static void d(String tag, String msg) {
        if (on(DEBUG)) Log.d(tag, msg);
    }

    public static void i(String tag, String msg) {
        if (on(INFO)) Log.i(tag, msg);
    }

    public static void w(String tag, String msg) {
        if (on(WARN)) Log.w(tag, msg);
    }

    public static void w(String tag, String msg, Throwable tr) {
        if (on(WARN)) Log.w(tag, msg, tr);
    }

    public static void e(String tag, String msg) {
        if (on(ERROR)) Log.e(tag, msg);
    }

    public static void e(String tag, String msg, Throwable tr) {
        if (on(ERROR)) Log.e(tag, msg, tr);
    }

    // ---- classification vocabulary ----

    /** The call is really served by an OH service. */
    public static void bridged(String tag, String msg) {
        if (on(INFO)) Log.i(tag, "[BRIDGED] " + msg);
    }

    /**
     * OH covers part of the semantics.  State what was derived and from what,
     * e.g. "getActiveNetworkInfo -> synthesised from bearerTypes+VALIDATED".
     */
    public static void partial(String tag, String msg) {
        if (on(INFO)) Log.i(tag, "[PARTIAL] " + msg);
    }

    /**
     * OH has no equivalent.  Written at WARN: these are the entries an
     * inventory pass looks for, and they must survive the default (WARN)
     * switch state.
     */
    public static void noEquiv(String tag, String msg) {
        if (on(WARN)) Log.w(tag, "[NO-EQUIV] " + msg);
    }

    /**
     * OH HAS the capability but this adapter does not bridge it yet -- a
     * planned Phase, not a dead end.  Distinct from NO_EQUIV on purpose: an
     * inventory pass must be able to tell "OH cannot" from "we have not".
     * WARN for the same reason as noEquiv.
     */
    public static void deferred(String tag, String msg) {
        if (on(WARN)) Log.w(tag, "[DEFERRED] " + msg);
    }

    /**
     * OH-side concept with no Android counterpart at all (the reverse direction
     * of NO_EQUIV): used by the reverse bridges when an OH callback carries
     * something Android has nowhere to deliver.
     */
    public static void ohOnly(String tag, String msg) {
        if (on(INFO)) Log.i(tag, "[OH_ONLY] " + msg);
    }

    /**
     * @deprecated Legacy catch-all inherited from the pre-No-Stub design, still
     *     called from ~520 sites in the four main bridges (AMS / ATMS / PMS /
     *     WMS / WindowSession).  It conflates three different situations that
     *     the current vocabulary keeps apart: OH cannot do it (NO_EQUIV), we
     *     have not bridged it yet (DEFERRED), and the caller is not allowed to
     *     ask (SYSTEM).  Re-classifying those sites needs per-method judgement,
     *     so they keep calling this for now; it is routed here rather than left
     *     as a private method per class so the backlog has one handle.
     *     <p><b>New code must not use it.</b>
     */
    @Deprecated
    public static void stub(String tag, String msg) {
        if (on(INFO)) Log.i(tag, "[STUB] " + msg);
    }

    /**
     * The method is system_server / signature-permission only.  Returns the
     * exception for the caller to throw, so the call site reads
     * `throw AdapterLog.systemOnly(TAG, "setUidFirewallRule");` and cannot
     * forget to actually reject.  WARN: inventory-class, kept in the default
     * state.
     */
    public static SecurityException systemOnly(String tag, String method) {
        if (on(WARN)) Log.w(tag, "[SYSTEM] " + method + " -- rejecting unprivileged caller");
        return new SecurityException(method + ": requires a system/signature permission "
                + "that no app process holds on this device");
    }


    // ---- gate evidence ----
    //
    // A board gate needs "this adapter path reached its recorded return" from the
    // app's own log without changing the Adapter_Java threshold.  An emitted line
    // is positive evidence only: a missing line means NOT_OBSERVED (suppressed
    // later sample, log gate, drop, lifecycle), never "not called".

    /** Compile-time switch for the [ROUTED] lines (engineering rule 2). */
    static final boolean ROUTED_LOG = true;
    static final String ROUTED_TAG = "OH_AdapterRouted";
    /** Hard per-process bounds: distinct registered keys (one line each) and fields per line. */
    static final int ROUTED_MAX_KEYS = 128;
    static final int ROUTED_MAX_FIELDS = 6;
    private static final int ROUTED_TOKEN_MAX = 40;
    private static final java.util.regex.Pattern ROUTED_NAME =
            java.util.regex.Pattern.compile("[a-z][a-z0-9_.]{0,39}");
    private static final java.util.regex.Pattern ROUTED_METHOD =
            java.util.regex.Pattern.compile("[a-zA-Z][a-zA-Z0-9_]{0,47}");
    private static final java.util.regex.Pattern ROUTED_TOKEN =
            java.util.regex.Pattern.compile("[A-Z][A-Z0-9_]{0,39}");

    /** Field names a line may carry. */
    public enum RoutedField { RESULT, BRANCH, FLAG, SOURCE, OWNER, USER_ID }

    /** Distinct registered tuples, interned so identical (svc, method, case) share one key. */
    private static final java.util.concurrent.ConcurrentHashMap<String, RoutedKey> sRoutedKeys =
            new java.util.concurrent.ConcurrentHashMap<>();
    private static final RoutedKey INVALID_KEY = new RoutedKey("invalid", "invalid", "INVALID", false);

    /**
     * A registered first-sample key: service, method and a finite case token chosen
     * by the call site (e.g. SYSTEM_GALLERY versus OTHER).  Identity is the tuple:
     * registering the same tuple twice returns the same key.  Create these as
     * static final constants; never from app-provided strings.
     */
    public static final class RoutedKey {
        final String svc, method, kase;
        final boolean valid;

        private RoutedKey(String svc, String method, String kase, boolean valid) {
            this.svc = svc;
            this.method = method;
            this.kase = kase;
            this.valid = valid;
        }

        @Override
        public boolean equals(Object o) {
            if (!(o instanceof RoutedKey)) return false;
            RoutedKey k = (RoutedKey) o;
            return svc.equals(k.svc) && method.equals(k.method) && kase.equals(k.kase);
        }

        @Override
        public int hashCode() {
            return (svc.hashCode() * 31 + method.hashCode()) * 31 + kase.hashCode();
        }
    }

    /**
     * Registers (or returns the already registered) key for a tuple.  A malformed
     * tuple, or a new tuple beyond {@link #ROUTED_MAX_KEYS}, yields a key that never
     * logs.  Never throws.
     */
    public static RoutedKey routedKey(String svc, String method, String kase) {
        try {
            if (svc == null || method == null || kase == null
                    || !ROUTED_NAME.matcher(svc).matches()
                    || !ROUTED_METHOD.matcher(method).matches()
                    || !ROUTED_TOKEN.matcher(kase).matches()) {
                return INVALID_KEY;
            }
            String id = svc + "." + method + "[" + kase + "]";
            RoutedKey known = sRoutedKeys.get(id);
            if (known != null) return known;
            synchronized (sRoutedKeys) {
                // Internal registration lock only: no service, PM or caller lock is involved.
                known = sRoutedKeys.get(id);
                if (known != null) return known;
                if (sRoutedKeys.size() >= ROUTED_MAX_KEYS) return INVALID_KEY;
                RoutedKey key = new RoutedKey(svc, method, kase, true);
                sRoutedKeys.put(id, key);
                return key;
            }
        } catch (Throwable ignored) {
            return INVALID_KEY;
        }
    }

    /** The first-sample set and the pid that owns it; replaced by compare-and-set after a fork. */
    private static final class RoutedState {
        final int pid;
        final java.util.Set<RoutedKey> seen = java.util.concurrent.ConcurrentHashMap.newKeySet();
        RoutedState(int pid) { this.pid = pid; }
    }

    private static final java.util.concurrent.atomic.AtomicReference<RoutedState> sRoutedState =
            new java.util.concurrent.atomic.AtomicReference<>(new RoutedState(-1));

    /**
     * Claims the first sample of {@code key} in this process.  Returns a line builder
     * for exactly one caller, or null (not first, disabled, gate off, invalid key).
     * Uses a concurrent set and compare-and-set only; never throws.  When the gate
     * is off the sample is not consumed.
     */
    public static Routed routedFirst(RoutedKey key) {
        if (!ROUTED_LOG || key == null || !key.valid) return null;
        try {
            if (!on(WARN)) return null;
            int pid = android.os.Process.myPid();
            RoutedState state = sRoutedState.get();
            while (state.pid != pid) {
                // A forked child starts a fresh set instead of inheriting the zygote's.
                sRoutedState.compareAndSet(state, new RoutedState(pid));
                state = sRoutedState.get();
            }
            return state.seen.add(key) ? new Routed(key, pid) : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * One [ROUTED] line.  Values are typed and bounded: booleans, integers,
     * non-negative sizes, exception class names and upper-case tokens from the call
     * site's own constants; anything else is written as INVALID.  Identity is
     * recorded as separate facts: process pid, native uid, calling uid and the
     * process package (UNKNOWN before bind); a verified owner comes only from the
     * call site's existing ownership check (OWNER field).  {@link #emit} writes at
     * most once per builder.  No builder method throws.
     */
    public static final class Routed {
        // Field kinds, stored raw; nothing is formatted or validated until emit().
        private static final byte K_BOOL = 1, K_NUM = 2, K_NULL = 3, K_SIZE = 4, K_THROWN = 5, K_TOKEN = 6;

        private final RoutedKey key;
        private final int pid;
        private final RoutedField[] names = new RoutedField[ROUTED_MAX_FIELDS];
        private final byte[] kinds = new byte[ROUTED_MAX_FIELDS];
        private final long[] nums = new long[ROUTED_MAX_FIELDS];
        private final Object[] refs = new Object[ROUTED_MAX_FIELDS];   // Class or String only
        private final java.util.concurrent.atomic.AtomicBoolean emitted =
                new java.util.concurrent.atomic.AtomicBoolean();
        private int count;

        private Routed(RoutedKey key, int pid) {
            this.key = key;
            this.pid = pid;
        }

        /** Records a raw field; performs no formatting and never throws. */
        private Routed slot(RoutedField f, byte kind, long num, Object ref) {
            try {
                if (f == null || count >= ROUTED_MAX_FIELDS) return this;
                names[count] = f;
                kinds[count] = kind;
                nums[count] = num;
                refs[count] = ref;
                count++;
            } catch (Throwable ignored) {
                // Evidence only.
            }
            return this;
        }

        public Routed bool(RoutedField f, boolean v) { return slot(f, K_BOOL, v ? 1 : 0, null); }
        public Routed num(RoutedField f, long v) { return slot(f, K_NUM, v, null); }
        public Routed isNull(RoutedField f) { return slot(f, K_NULL, 0, null); }
        /** A size of a known kind; a negative size is not evidence of anything and is written INVALID. */
        public Routed size(RoutedField f, String kind, int n) { return slot(f, K_SIZE, n, kind); }
        /** The exception class; its name is read only inside emit(). */
        public Routed thrown(RoutedField f, Class<? extends Throwable> c) { return slot(f, K_THROWN, 0, c); }
        /** An upper-case constant token (e.g. BOUND_PACKAGE, SYSTEM_GALLERY); anything else is INVALID. */
        public Routed token(RoutedField f, String t) { return slot(f, K_TOKEN, 0, t); }

        private static String formatToken(String t, boolean className) {
            if (t == null || t.length() > ROUTED_TOKEN_MAX) return "INVALID";
            if (className) return t.matches("[A-Za-z][A-Za-z0-9_]*") ? t : "INVALID";
            return ROUTED_TOKEN.matcher(t).matches() ? t : "INVALID";
        }

        /** Formats one recorded field as name=value; a value that cannot be formatted is INVALID. */
        private String format(int i) {
            String name;
            try {
                name = names[i].name().toLowerCase(java.util.Locale.ROOT);
            } catch (Throwable ignored) {
                name = "invalid";
            }
            return name + "=" + formatValue(i);
        }

        /** The value of one recorded field; any failure (e.g. a class name that cannot be read) is INVALID. */
        private String formatValue(int i) {
            try {
                switch (kinds[i]) {
                    case K_BOOL: return nums[i] != 0 ? "true" : "false";
                    case K_NUM: return Long.toString(nums[i]);
                    case K_NULL: return "null";
                    case K_SIZE: {
                        Object k = refs[i];
                        boolean known = "list".equals(k) || "map".equals(k) || "bundle".equals(k)
                                || "array".equals(k) || "str".equals(k);
                        return !known || nums[i] < 0 ? "INVALID" : k + "(" + nums[i] + ")";
                    }
                    case K_THROWN: {
                        Object c = refs[i];
                        return c instanceof Class
                                ? "throw:" + formatToken(((Class<?>) c).getSimpleName(), true) : "INVALID";
                    }
                    case K_TOKEN: return refs[i] instanceof String ? formatToken((String) refs[i], false) : "INVALID";
                    default: return "INVALID";
                }
            } catch (Throwable ignored) {
                return "INVALID";
            }
        }

        /**
         * Writes the line at most once: the emission is claimed before any log side
         * effect, so a failed or repeated call never writes again.  All validation and
         * formatting happen here, inside the boundary.  Never throws and never changes
         * the caller's answer or exception.
         */
        public void emit() {
            try {
                if (!emitted.compareAndSet(false, true)) return;
                StringBuilder fields = new StringBuilder(64);
                for (int i = 0; i < count; i++) {
                    fields.append(' ').append(format(i));
                }
                String pkg = android.app.ActivityThread.currentPackageName();
                String proc = pkg != null && pkg.length() <= 128 && pkg.matches("[A-Za-z0-9_.]+") ? pkg : "UNKNOWN";
                Log.w(ROUTED_TAG, "[ROUTED] " + key.svc + "." + key.method + "[" + key.kase + "] FIRST_SAMPLE"
                        + " pid=" + pid + " nativeUid=" + android.os.Process.myUid()
                        + " callingUid=" + android.os.Binder.getCallingUid()
                        + " proc=" + proc + fields);
            } catch (Throwable ignored) {
                // Evidence only.
            }
        }
    }
}
