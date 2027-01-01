#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host test of the reflective service routes: every adapter OHServiceManager hands out through getAdapterBinder(fqcn)
must satisfy what getAdapterBinder does at run time -- Class.forName(fqcn).getMethod("getInstance").invoke(null),
cast to IBinder -- or the route silently answers null (getAdapterBinder catches and logs) and the AOSP fetcher behind
it throws or returns null.  A route whose class lacks a public static no-arg getInstance() compiled and passed a
case-text audit before (R-ADP-073 #118 review: batterystats / batteryproperties).

1. Source: for each getAdapterBinder("...") in OHServiceManager.java, the class exists under src/framework/app-bridge
   (package + class name), declares `public static <T> getInstance()` (no parameters, not void), and is a binder
   (extends a *.Stub / Binder, directly or through another adapter class found here).  Declarations are read from the
   code only (comments removed, string / char literal and text block contents blanked), and getInstance() must be a
   member of the routed class itself (brace depth 1), not of a nested class.
2. --jar JAR [--dexdump DEXDUMP]: the same against the built oh-adapter-framework.jar -- each routed class is in the
   dex with a direct method getInstance, type ()L...;, access PUBLIC STATIC, and a superclass chain that reaches a
   *$Stub or android/os/Binder.  This is the artifact getAdapterBinder reflects on.  A dexdump that cannot run or
   exits non-zero on any dex is a FAIL.
3. Chain (always runs): every route is looked up the way an app's getSystemService reaches it, through code compiled
   as it is.  An app's fetcher calls AOSP's unpatched android.os.ServiceManager: getService / getServiceOrThrow ->
   sCache miss -> Binder.allowBlocking(rawGetService(name)) -> getIServiceManager().getService2(name)
   .getServiceWithMetadata().service, where sServiceManager is the adapter.core.OHServiceManager that
   OhZygoteConnection's child setup installs by reflection; OHServiceManager.getService2 -> wrapService(getService)
   -> lookupAdapter -> getAdapterBinder(fqcn) -> Class.forName(fqcn).getMethod("getInstance").invoke(null).
   What is real: the whole of AOSP 17 frameworks/base/core/java/android/os/ServiceManager.java, unchanged (its chain
   texts pinned, CHAIN_PINS); the whole of OHServiceManager.java, unchanged; the zygote child from the install to the end
   of its branch (OhZygoteChild, generated: the install's try statement, the remaining child-branch statements and the
   OhZygoteConnection members they use, transitively, all cut unchanged from OhZygoteConnection.java; fixtures only for
   external effects; members carry their static state: declaration initializers and every initializer block naming
   a copied field, in textual order, so the copy initializes as the original does (JLS 12.4.2), and a static writer of
   a copied field that cannot be carried makes the run an ERROR -- InputManagerGlobal, AndroidPackageResolver, CompatibilityRules, VMRuntime, Os, and ZygoteInit,
   whose caller runs ActivityThread.main as AOSP's zygoteInit -> applicationInit -> findStaticMain does, pinned).  The
   harness runs it, runs the entry it returns, and at ActivityThread.main -- where the app's lookups start -- requires
   ServiceManager.sServiceManager to still be the installed OHServiceManager (behavioural).  The install statement is
   kept only when the install is live code (not in a comment, string or text block) and its enclosing block path,
   read from the method signature down, is exactly INSTALL_PATH (processCommand -> `if (pid == 0)` -> its own try,
   first in it, nothing in the child branch before it returning / throwing / breaking out) -- otherwise the child is
   run without it, as production would; IServiceManager, generated from AOSP's AIDL
   (constants, method set and nested CallerContext; its Stub is abstract, so javac checks that OHServiceManager
   answers exactly AOSP's methods).  Fixtures (pinned where they stand in for AOSP code): the Service union and
   ServiceWithMetadata parcelable in the AIDL Java backend's shape (tag, value constructor, _assertTag getter),
   Binder.allowBlocking (returns its argument, as AOSP's does for a local binder), the stat-logging and annotation
   types ServiceManager.java compiles against, BinderInternal / ServiceManagerNative (which throw: reaching them means
   sServiceManager was not installed), AdapterLog and OHEnvironment (records a JVM error getAdapterBinder swallowed).
   Each route's adapter is a generated fixture class with the route's exact fqcn: a Binder with a public static
   getInstance() returning a singleton created on its first call, implementing the AIDL interface the real adapter
   implements in our source (a <I>.Stub superclass chain, or Binder + implements <I> + attachInterface(this,
   <I>.Stub.DESCRIPTOR)), whose constructor records whether the system context was already established (a
   permission-enforcing AIDL Stub reads ActivityThread.currentSystemContext() in its constructor;
   generate_java_binder.cpp pinned).  OHEnvironment's real sSystemContextBootstrap and ensureSystemContext are cut
   from OHEnvironment.java and run (set-finally-remove pinned); the ActivityThread fixture builds the system context
   once and, as building it does, looks "display" up meanwhile.  Each route is looked up as the process's first
   lookup: display must answer null while the system context is built, the flag must be cleared after, and the
   adapter must be constructed once, after that.  The real adapters are not needed here: checks 1 and 2 already prove each
   real class has a public static no-arg getInstance() and is a binder, in the source and in the dex.
   The names looked up are not taken from the switch: NAME_SOURCES pins, for every route, the AOSP 17 client call
   site that hands the name to ServiceManager (directly, or through a registrar pinned in REGISTRAR_PINS) and resolves
   its argument (a literal, a Context constant, a constant of that file).  The resolved names must be exactly the
   switch's routed labels.  Each site also gives the interface the AOSP client applies to the binder (the one
   X.Stub.asInterface in it, or, for ServiceRegisterer getters and TrustManager's IBinder constructor, in a second
   pinned site linked by the getter / constructor); the routed adapter must implement it (static check, and the
   harness checks the binder it gets).  No route's client takes a raw IBinder without an interface.  For each name,
   with the fqcn of its case's getAdapterBinder("<fqcn>"), the harness asserts ServiceManager.getService(name),
   getServiceOrThrow(name), checkService(name) and a second getService(name) are exactly that singleton (identity);
   a name without such a case must still give a binder (it gives null).  The labels of lookupAdapter's explicit stub-null group (STUB_NULL), an unknown
   name and "" must give null / ServiceNotFoundException("No service published for: <name>"), as AOSP does.  Any other
   case label must route: one that does not return getAdapterBinder(...) fails the parse and is expected to give a
   binder through the chain.  "display" is guarded (null while OHEnvironment builds the system context; the guard text
   is pinned and it is the only guard modelled): it is always probed once inside the bootstrap (null /
   ServiceNotFoundException), whatever the switch says, before its route is checked, so a null answer must not be
   remembered (AOSP's sCache is only seeded by ActivityThread.bindApplication's initServiceCache(services), and
   production passes services = null, pinned).  Out of scope: names served outside lookupAdapter (InputManagerGlobal's
   own install, OhNativeServiceManager for native lookups) -- on main every lookupAdapter case that returns a binder
   does so through getAdapterBinder.
   The install must also stay: besides the behavioural check, nothing after it in the child branch may set the Field
   again or reach the field by name (identifier or the "sServiceManager" literal).
   Known gap: the chain runs generated singletons, so a real adapter whose getInstance() returns null (or a constant)
   is not seen here; that is the per-route tests' job (they call the real XxxAdapter.getInstance()).  Routed adapters
   with no per-route test calling their real getInstance() (2026-11-23, tool/tests scan; host_battery_test pins the
   getInstance text only): AccountManager, ActivityManager, ActivityTaskManager, AlarmManager, AppOpsManager,
   AppWidgetService, AudioService, BatteryProperties, BatteryStats, CameraService, ClipboardManager,
   ConnectivityManager, ContentService, DeviceIdleController, DeviceIdentifiersPolicy, DisplayManager,
   InputMethodManager, JobScheduler, LocaleManager, LocationManager, MediaRouter, MediaSessionService,
   NotificationManager, PackageManager, PermissionManager, PhoneSubInfo, PowerManager, ShortcutService,
   StorageManager, StorageStats, TelephonyManager, TelephonyRegistry, TextServicesManager, ThermalManager,
   TrustManager, UiModeManager, UserManager, WebViewUpdateService, WifiManager, WindowManager (all *Adapter).  Those
   that do: CrossProfileApps, DevicePolicyManager, DomainVerificationManager, LauncherApps, NetworkStats,
   RestrictionsManager, RoleManager, SliceManager, UriGrantsManager, UsageStatsManager, VirtualDeviceManager,
   WallpaperManager.
   Harness verdicts (as host_wallpaper_test.py): "passed=N failed=0" (exit 0, and N must be the expected number of
   checks: FIXED_CHECKS + ROUTE_CHECKS per route + NO_ROUTE_CHECKS per no-route name, and the output must carry the
   evidence: exactly one "ROUTE name=... class=... got=... instance=... iface=..." line per expected route -- its name,
   the routed class, the same identity for the binder and the class's singleton, the AOSP interface -- and exactly the
   fixed PROBE lines); "passed=N failed=K CHECK|UNEXPECTED
   <first>" with K FAIL lines (exit 1): a check failed, or the code under test threw a RuntimeException; any other
   Throwable, also one getAdapterBinder swallowed and any Error other than AssertionError (LinkageError,
   VirtualMachineError, ExceptionInInitializerError, ...) found in a failure's cause chain or suppressed exceptions,
   or in any Throwable the code under test logged (the Log fixture keeps them: AOSP's catch-and-log paths, the zygote
   child's catch blocks), is
   "passed=N failed=0 ERROR <error>" (exit 2), a fault of the run.
--selftest-mutations: each MUTATIONS entry must make the source check fail; then each CHAIN_MUTATIONS entry (mutants of
OHServiceManager.java, of the AOSP ServiceManager.java and of the install statements; run in parallel) is classified
KILLED (compiled, JVM exit 1 with a consistent CHECK / UNEXPECTED summary), NOCOMPILE (javac refused it; not a kill),
SURVIVED (rc 0, failed=0) or ERROR (anything else: a JVM error, a missing launcher, an inconsistent summary; never a
kill), and every one must be KILLED; SOURCE_SELFTEST, valid sources (a text block with a quote), must pass the source
check; then RUNNER_SELFTEST, injected faults with a known verdict (JVM errors thrown,
swallowed, or carried as the cause / a suppressed exception of a RuntimeException, missing java / javac launchers, a
launchers printing a clean footer with zero checks, the exact expected footer alone, or it with a duplicated route
line, a LinkageError in a RemoteException AOSP catches and logs, a behaviour change, no change), must each get exactly its verdict.
--inject-tool-failure gives every chain mutant a Java launcher that does not exist (all ERROR, the gate fails).
AOSP: $AOSP_ROOT, else ~/aosp, ~/aosp, ~/aosp,
~/aosp.  JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21, else PATH.
Run: python3 tool/tests/host_service_routes_test.py [--jar out/app-bridge/oh-adapter-framework.jar --dexdump PATH]
     [--selftest-mutations [--inject-tool-failure]]
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SM = 'src/framework/app-bridge/core/java/OHServiceManager.java'
BRIDGE = 'src/framework/app-bridge'


def routes(root):
    return routes_in((root / SM).read_text())


def index_sources(root):
    """fqcn -> (path, text) for the top-level classes under app-bridge."""
    idx = {}
    for p in (root / BRIDGE).rglob('*.java'):
        t = p.read_text(errors='replace')
        m = re.search(r'^\s*package\s+([\w.]+)\s*;', t, re.M)
        if not m:
            continue
        idx[m.group(1) + '.' + p.stem] = (p, t)
    return idx


def strip(t):
    """Code only: comments removed and string / char literal contents blanked (a declaration inside a literal is not
    a declaration)."""
    return java_code(t, literals=False)


def class_decl(t, name):
    m = re.search(r'\bclass\s+%s\b([^{]*)\{' % re.escape(name), strip(t))
    return m.group(1) if m else None


def source_check(root):
    fails, n = [], 0
    rs = routes(root)
    if len(rs) < 10:
        return ['FAIL source: only %d getAdapterBinder routes parsed from %s' % (len(rs), SM)], 0
    idx = index_sources(root)
    for fqcn in rs:
        n += 1
        if fqcn not in idx:
            fails.append('FAIL source: %s routed but no such class under %s' % (fqcn, BRIDGE))
            continue
        path, t = idx[fqcn]
        name = fqcn.rsplit('.', 1)[1]
        body = strip(t)
        # A member of the top-level class itself (brace depth 1), not of a nested class: getAdapterBinder reflects on
        # the routed class.
        factories = [m for m in re.finditer(r'\bpublic\s+static\s+(?:synchronized\s+)?(?!void\b)[\w.<>\[\]]+\s+'
                                            r'getInstance\s*\(\s*\)', body)
                     if body.count('{', 0, m.start()) - body.count('}', 0, m.start()) == 1]
        if not factories:
            fails.append('FAIL source: %s has no public static getInstance() -- getAdapterBinder would answer null' % fqcn)
        # binder: extends X.Stub / Binder, or another adapter class that is one
        seen, cur, ok = set(), fqcn, False
        while cur in idx and cur not in seen:
            seen.add(cur)
            decl = class_decl(idx[cur][1], cur.rsplit('.', 1)[1]) or ''
            ext = re.search(r'\bextends\s+([\w.$]+)', decl)
            if not ext:
                break
            sup = ext.group(1)
            if sup.endswith('.Stub') or sup.endswith('Binder'):
                ok = True
                break
            pkg = cur.rsplit('.', 1)[0]
            cur = sup if '.' in sup and sup in idx else pkg + '.' + sup
        if not ok:
            fails.append('FAIL source: %s is not a binder (no *.Stub / Binder superclass found)' % fqcn)
    return fails, n


def dex_check(root, jar, dexdump):
    fails = []
    rs = routes(root)
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(jar) as z:
            dexes = [x for x in z.namelist() if re.match(r'classes\d*\.dex$', x)]
            z.extractall(td, dexes)
        out = ''
        for d in dexes:
            try:
                r = subprocess.run([dexdump, str(Path(td) / d)], capture_output=True, text=True)
            except OSError as e:
                return ['FAIL dex: dexdump %s: %s' % (dexdump, e)], 0
            if r.returncode:
                fails.append('FAIL dex: dexdump exited %d on %s: %s' % (r.returncode, d, r.stderr.strip()[-200:]))
            out += r.stdout
    classes = {}
    for block in re.split(r'\nClass #\d+\s*-', out)[1:]:
        m = re.search(r"Class descriptor\s*:\s*'L([^;]+);'", block)
        if not m:
            continue
        sup = re.search(r"Superclass\s*:\s*'L([^;]+);'", block)
        direct = block.split('Virtual methods')[0]
        gi = re.search(r"name\s*:\s*'getInstance'\s*\n\s*type\s*:\s*'\(\)L[^']+;'\s*\n\s*access\s*:\s*0x[0-9a-f]+ \(([^)]*)\)", direct)
        classes[m.group(1).replace('/', '.')] = (sup.group(1).replace('/', '.') if sup else '', gi.group(1) if gi else None)
    if not classes:
        return ['FAIL dex: no classes read from %s' % jar], 0
    for fqcn in rs:
        if fqcn not in classes:
            fails.append('FAIL dex: %s not in %s' % (fqcn, jar))
            continue
        sup, acc = classes[fqcn]
        if acc is None or 'PUBLIC' not in acc.split() or 'STATIC' not in acc.split():
            fails.append('FAIL dex: %s has no public static ()L...; getInstance (access %s)' % (fqcn, acc))
        cur, seen, ok = fqcn, set(), False
        while cur not in seen:
            seen.add(cur)
            s = classes.get(cur, (None,))[0] if cur in classes else None
            if s is None:
                break
            if s.endswith('$Stub') or s == 'android.os.Binder':
                ok = True
                break
            cur = s
        if not ok:
            fails.append('FAIL dex: %s superclass chain reaches no *$Stub / android.os.Binder' % fqcn)
    return fails, len(rs)


MUTATIONS = [
    ('battery stats without getInstance', 'src/framework/app-bridge/battery/java/BatteryStatsAdapter.java',
     '    public static BatteryStatsAdapter getInstance() {', '    static BatteryStatsAdapter getInstance() {'),
    ('battery properties getInstance with a parameter', 'src/framework/app-bridge/battery/java/BatteryPropertiesAdapter.java',
     '    public static BatteryPropertiesAdapter getInstance() {', '    public static BatteryPropertiesAdapter getInstance(int x) {'),
    ('trust getInstance not static', 'src/framework/app-bridge/trust/java/TrustManagerAdapter.java',
     '    public static TrustManagerAdapter getInstance() {', '    public TrustManagerAdapter getInstance() {'),
    ('route to a missing class', SM, 'getAdapterBinder("adapter.battery.BatteryStatsAdapter")', 'getAdapterBinder("adapter.battery.BatteryStatsAdaptr")'),
    ('battery stats not a binder', 'src/framework/app-bridge/battery/java/BatteryStatsAdapter.java',
     'public final class BatteryStatsAdapter extends IBatteryStats.Stub implements IBatteryStats {',
     'public final class BatteryStatsAdapter implements IBatteryStats {'),
    ('wallpaper factory moved into its nested holder class', 'src/framework/app-bridge/wallpaper/java/WallpaperManagerAdapter.java',
     '        static final WallpaperManagerAdapter SERVICE = new WallpaperManagerAdapter();\n    }\n\n'
     '    public static WallpaperManagerAdapter getInstance() {\n',
     '        static final WallpaperManagerAdapter SERVICE = new WallpaperManagerAdapter();\n'
     '        public static WallpaperManagerAdapter getInstance() { return SERVICE; }\n    }\n\n'
     '    static WallpaperManagerAdapter getInstance() {\n'),
]

# Valid sources the source check must still accept (each must PASS).
SOURCE_SELFTEST = [
    ('a Java text block with a double quote before getInstance()',
     'src/framework/app-bridge/wallpaper/java/WallpaperManagerAdapter.java',
     '    public static WallpaperManagerAdapter getInstance() {\n',
     '    private static final String TEXT_BLOCK = """\n        A double quote is ".\n        """;\n\n'
     '    public static WallpaperManagerAdapter getInstance() {\n'),
]


# ---- 3. The lookup chain an app goes through ----

FB = 'frameworks/base/'
SERVICE_MANAGER = FB + 'core/java/android/os/ServiceManager.java'
BINDER = FB + 'core/java/android/os/Binder.java'
USER_HANDLE = FB + 'core/java/android/os/UserHandle.java'
PROCESS = FB + 'core/java/android/os/Process.java'
ACTIVITY_THREAD = FB + 'core/java/android/app/ActivityThread.java'
LOGTAGS = FB + 'core/java/android/os/EventLogTags.logtags'
NATIVE_AIDL = 'frameworks/native/libs/binder/aidl/android/os/'
SM_AIDL = NATIVE_AIDL + 'IServiceManager.aidl'
SERVICE_AIDL = NATIVE_AIDL + 'Service.aidl'
SWM_AIDL = NATIVE_AIDL + 'ServiceWithMetadata.aidl'
AIDL_JAVA = 'system/tools/aidl/generate_java.cpp'
AIDL_BINDER = 'system/tools/aidl/generate_java_binder.cpp'
CONTEXT = FB + 'core/java/android/content/Context.java'
SSR = FB + 'core/java/android/app/SystemServiceRegistry.java'
TM = FB + 'telephony/java/android/telephony/TelephonyManager.java'
APP = FB + 'core/java/android/app/'
TSM = FB + 'core/java/android/os/TelephonyServiceManager.java'
BSM = FB + 'core/java/android/os/BluetoothServiceManager.java'
BT_ADAPTER = 'packages/modules/Bluetooth/framework/java/android/bluetooth/BluetoothAdapter.java'
MSM = FB + 'media/java/android/media/MediaServiceManager.java'
JOB_INIT = FB + 'apex/jobscheduler/framework/java/android/app/job/JobSchedulerFrameworkInitializer.java'
CONN_INIT = 'packages/modules/Connectivity/framework/src/android/net/ConnectivityFrameworkInitializer.java'
CONN_T_INIT = 'packages/modules/Connectivity/framework-t/src/android/net/ConnectivityFrameworkInitializerTiramisu.java'
ROLE_INIT = 'packages/modules/Permission/framework-s/java/android/app/role/RoleFrameworkInitializer.java'
SAFETY_CENTER_INIT = 'packages/modules/Permission/framework-s/java/android/safetycenter/SafetyCenterFrameworkInitializer.java'
WIFI_INIT = 'packages/modules/Wifi/framework/java/android/net/wifi/WifiFrameworkInitializer.java'
PSM = FB + 'core/java/android/os/ProfilingServiceManager.java'
ZYGOTE = 'src/framework/zygote-x/java/OhZygoteConnection.java'
SCHEDULER = 'src/framework/app-bridge/activity/java/AppSchedulerBridge.java'

# The source texts a chain run compiles (the keys mutants name).
OSM, ASM, ZYG, OHE_SRC = ('OHServiceManager.java', 'AOSP ServiceManager.java', 'OhZygoteConnection.java',
                          'OHEnvironment.java')

# lookupAdapter's explicit stub-null group (services with no OH analog).  Every other case label must route.
STUB_NULL = ('network_management', 'content_capture', 'game')
UNKNOWN_NAMES = ('no.such.service', '')

# Verbatim AOSP 17 texts of the chain the harness runs (ServiceManager.java is compiled whole; these say which of its
# paths the test is about and fail loudly if AOSP's shape changes) and of what the fixtures stand in for.
CHAIN_PINS = [
    (SERVICE_MANAGER, '    @UnsupportedAppUsage\n    private static IServiceManager sServiceManager;\n'),
    (SERVICE_MANAGER, '    private static Map<String, IBinder> sCache = new ArrayMap<String, IBinder>();\n'),
    (SERVICE_MANAGER, '    private static IServiceManager getIServiceManager() {\n'
                      '        if (sServiceManager != null) {\n            return sServiceManager;\n        }\n'),
    (SERVICE_MANAGER, '    public static IBinder getService(String name) {\n        try {\n'
                      '            IBinder service = sCache.get(name);\n            if (service != null) {\n'
                      '                return service;\n            } else {\n'
                      '                return Binder.allowBlocking(rawGetService(name));\n            }\n'
                      '        } catch (RemoteException e) {\n            Log.e(TAG, "error in getService", e);\n'
                      '        }\n        return null;\n    }\n'),
    (SERVICE_MANAGER, '    public static IBinder getServiceOrThrow(String name) throws ServiceNotFoundException {\n'
                      '        final IBinder binder = getService(name);\n        if (binder != null) {\n'
                      '            return binder;\n        } else {\n'
                      '            throw new ServiceNotFoundException(name);\n        }\n    }\n'),
    (SERVICE_MANAGER, '                return Binder.allowBlocking(\n'
                      '                        getIServiceManager().checkService2(name).getServiceWithMetadata().service);\n'),
    (SERVICE_MANAGER, '            super("No service published for: " + name);\n'),
    (SERVICE_MANAGER, '    private static IBinder rawGetService(String name) throws RemoteException {\n'),
    (SERVICE_MANAGER, '        final IBinder binder =\n'
                      '                getIServiceManager().getService2(name).getServiceWithMetadata().service;\n'),
    (SERVICE_MANAGER, '        return binder;\n    }\n}'),
    (SERVICE_MANAGER, '    public static void initServiceCache(Map<String, IBinder> cache) {\n'),
    # sCache is seeded only by bindApplication, and only when AMS passes services (production passes null).
    (ACTIVITY_THREAD, '            if (services != null) {\n'),
    (ACTIVITY_THREAD, '                ServiceManager.initServiceCache(services);\n'),
    # Binder fixture: allowBlocking returns its argument (for a local binder it may only log).
    (BINDER, '    public static IBinder allowBlocking(IBinder binder) {\n        try {\n'
             '            if (binder instanceof BinderProxy) {\n'
             '                ((BinderProxy) binder).mWarnOnBlocking = false;\n'
             '            } else if (binder != null && binder.getInterfaceDescriptor() != null\n'
             '                    && binder.queryLocalInterface(binder.getInterfaceDescriptor()) == null) {\n'
             '                Log.w(TAG, "Unable to allow blocking on interface " + binder);\n            }\n'
             '        } catch (RemoteException ignored) {\n        }\n        return binder;\n    }\n'),
    # UserHandle / Process fixtures (rawGetService's slow-call threshold choice).
    (USER_HANDLE, '            return appId < Process.FIRST_APPLICATION_UID;\n'),
    (PROCESS, '    public static final int FIRST_APPLICATION_UID = 10000;\n'),
    # EventLogTags fixture: the generated writers' arities.
    (LOGTAGS, '230000 service_manager_stats (call_count|1),(total_time|1|3),(duration|1|3)\n'),
    (LOGTAGS, '230001 service_manager_slow (time|1|3),(service|3)\n'),
    # The AIDL types: IServiceManager is generated from its AIDL; Service / ServiceWithMetadata are fixtures in the
    # Java backend's shape (value constructor, getter asserting the tag).
    (SM_AIDL, '    Service getService2(@utf8InCpp String name);\n'),
    (SM_AIDL, '    Service checkService2(@utf8InCpp String name);\n'),
    (SERVICE_AIDL, 'union Service {\n    ServiceWithMetadata serviceWithMetadata;\n    @nullable IBinder accessor;\n}'),
    (SWM_AIDL, '    @nullable IBinder service;\n'),
    (SWM_AIDL, '    boolean isLazyService;\n'),
    (AIDL_JAVA, '    out << "public static " + clazz + " " + var_name + "(" + var_type + " _value) {\\n";\n'),
    (AIDL_JAVA, '    out << "_assertTag(" + var_name + ");\\n";\n    out << "return (" + var_type + ") _value;\\n";\n'),
    (AIDL_JAVA, '  out << "    throw new IllegalStateException(\\"bad access: \\" + _tagString(tag) + \\", \\" + "\n'
                '         "_tagString(getTag()) + \\" is available.\\");\\n";\n'),
    # The child's entry: zygoteInit -> RuntimeInit.applicationInit -> findStaticMain -> MethodAndArgsCaller running
    # ActivityThread.main (the ZygoteInit fixture returns that caller).
    (FB + 'core/java/com/android/internal/os/ZygoteInit.java',
     '        return RuntimeInit.applicationInit(targetSdkVersion, disabledCompatChanges,'),
    (FB + 'core/java/com/android/internal/os/RuntimeInit.java',
     '        return findStaticMain(args.startClass, args.startArgs, classLoader);'),
    (FB + 'core/java/com/android/internal/os/RuntimeInit.java', '        return new MethodAndArgsCaller(m, argv);'),
    # A permission-enforcing AIDL Stub reads the system context in its constructor, so an adapter must be constructed
    # after OHEnvironment.ensureSystemContext (the route fixtures record that).
    (AIDL_BINDER, '    code << "this(android.os.PermissionEnforcer.fromContext(\\n";\n'
                  '    code << "   android.app.ActivityThread.currentSystemContext()));\\n";\n'),
]

# The service names apps request and the interface they apply to the binder, anchored in AOSP 17 rather than in the
# switch under test.  Each entry is a verbatim AOSP client site that hands the name to ServiceManager -- directly, or
# through a registrar whose own ServiceManager call is pinned in REGISTRAR_PINS -- and applies X.Stub.asInterface to
# that binder: (file, site) when both are in one contiguous text, or (file, site, file2, site2, link) when the
# interface is applied elsewhere (a ServiceRegisterer getter, a manager constructor), link being the getter /
# constructor text both sites contain.  The name is the call's argument as AOSP resolves it (a literal, a Context
# constant in Context.java, or a constant of the pinned file); the interface is the X of the one X.Stub.asInterface.
# Nothing is typed by hand: the resolved names must equal the routed case labels, the harness looks up these names,
# and each routed adapter must be that interface's local implementation (raw-IBinder clients: none in AOSP 17 for
# these routes; TrustManager takes the IBinder and applies ITrustManager.Stub.asInterface in its constructor).
NAME_SOURCES = [
    ('frameworks/base/core/java/android/permission/PermissionCheckerManager.java',
     'mService = IPermissionChecker.Stub.asInterface(ServiceManager.getServiceOrThrow(\n'
     '                Context.PERMISSION_CHECKER_SERVICE));'),
    (SSR,
     'IBinder iBinder = ServiceManager.getServiceOrThrow(\n'
     '                                Context.SUPERVISION_SERVICE);\n'
     '                        ISupervisionManager service = ISupervisionManager.Stub.asInterface(iBinder);'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.ACCOUNT_SERVICE);\n'
     '                IAccountManager service = IAccountManager.Stub.asInterface(b)'),
    (APP + 'ActivityManager.java',
     'final IBinder b = ServiceManager.getService(Context.ACTIVITY_SERVICE);\n'
     '                    final IActivityManager am = IActivityManager.Stub.asInterface(b)'),
    (APP + 'ActivityTaskManager.java',
     'final IBinder b = ServiceManager.getService(Context.ACTIVITY_TASK_SERVICE);\n'
     '                    return IActivityTaskManager.Stub.asInterface(b)'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.ALARM_SERVICE);\n'
     '                IAlarmManager service = IAlarmManager.Stub.asInterface(b)'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.APP_OPS_SERVICE);\n'
     '                IAppOpsService service = IAppOpsService.Stub.asInterface(b)'),
    (SSR,
     'IBinder b = ServiceManager.getService(Context.APPWIDGET_SERVICE);\n'
     '                return b == null ? null : new AppWidgetManager(ctx,\n'
     '                        IAppWidgetService.Stub.asInterface(b)'),
    (FB + 'media/java/android/media/AudioManager.java',
     'IBinder b = ServiceManager.getService(Context.AUDIO_SERVICE);\n'
     '        sService = IAudioService.Stub.asInterface(b)'),
    (SSR,
     'IBatteryPropertiesRegistrar.Stub\n'
     '                        .asInterface(ServiceManager.getServiceOrThrow("batteryproperties"))'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(\n'
     '                                Context.BATTERY_STATS_SERVICE);\n'
     '                        return new BatteryStatsManager(\n'
     '                                IBatteryStats.Stub.asInterface(b)'),
    (FB + 'core/java/android/content/ClipboardManager.java',
     'IClipboard.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.CLIPBOARD_SERVICE))'),
    (CONN_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.CONNECTIVITY_SERVICE,\n'
     '                ConnectivityManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    IConnectivityManager icm = IConnectivityManager.Stub.asInterface(serviceBinder)'),
    (FB + 'core/java/android/content/ContentResolver.java',
     'IBinder b = ServiceManager.getService(CONTENT_SERVICE_NAME);\n'
     '        sContentService = IContentService.Stub.asInterface(b)'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(\n'
     '                                Context.CROSS_PROFILE_APPS_SERVICE);\n'
     '                        return new CrossProfileApps(ctx.getOuterContext(),\n'
     '                                ICrossProfileApps.Stub.asInterface(b)'),
    (FB + 'core/java/android/os/Build.java',
     'IDeviceIdentifiersPolicyService.Stub\n'
     '                .asInterface(ServiceManager.getService(Context.DEVICE_IDENTIFIERS_SERVICE))'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.DEVICE_POLICY_SERVICE);\n'
     '                return new DevicePolicyManager(ctx, IDevicePolicyManager.Stub.asInterface(b)'),
    (JOB_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.DEVICE_IDLE_CONTROLLER, DeviceIdleManager.class,\n'
     '                (context, b) -> new DeviceIdleManager(\n'
     '                        context, IDeviceIdleController.Stub.asInterface(b)'),
    (FB + 'core/java/android/hardware/display/DisplayManagerGlobal.java',
     'IBinder b = ServiceManager.getService(Context.DISPLAY_SERVICE);\n'
     '                if (b != null) {\n'
     '                    sInstance = new DisplayManagerGlobal(IDisplayManager.Stub.asInterface(b)'),
    (SSR,
     'IBinder binder = ServiceManager.getServiceOrThrow(\n'
     '                                Context.DOMAIN_VERIFICATION_SERVICE);\n'
     '                        IDomainVerificationManager service =\n'
     '                                IDomainVerificationManager.Stub.asInterface(binder)'),
    (SSR,
     'IGrammaticalInflectionManager.Stub.asInterface(\n'
     '                                        ServiceManager.getServiceOrThrow(\n'
     '                                                Context.GRAMMATICAL_INFLECTION_SERVICE))'),
    (FB + 'core/java/android/view/inputmethod/IInputMethodManagerGlobalInvoker.java',
     'IInputMethodManager.Stub.asInterface(\n'
     '                    ServiceManager.getService(Context.INPUT_METHOD_SERVICE))'),
    (TSM, 'public ServiceRegisterer getPhoneSubServiceRegisterer() {\n        return new ServiceRegisterer("iphonesubinfo");',
     TM, 'return IPhoneSubInfo.Stub.asInterface(\n                TelephonyFrameworkInitializer\n                        .getTelephonyServiceManager()\n                        .getPhoneSubServiceRegisterer()\n                        .get());',
     'getPhoneSubServiceRegisterer()'),
    (TSM, 'public ServiceRegisterer getSubscriptionServiceRegisterer() {\n        return new ServiceRegisterer("isub");',
     TM, 'ISub.Stub.asInterface(\n                    TelephonyFrameworkInitializer\n                            .getTelephonyServiceManager()\n                            .getSubscriptionServiceRegisterer()\n                            .get());',
     'getSubscriptionServiceRegisterer()'),
    (JOB_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.JOB_SCHEDULER_SERVICE, JobScheduler.class,\n'
     '                (context, b) -> new JobSchedulerImpl(context, IJobScheduler.Stub.asInterface(b)'),
    (SSR,
     'ILocaleManager.Stub.asInterface(\n'
     '                                ServiceManager.getServiceOrThrow(Context.LOCALE_SERVICE))'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.LOCATION_SERVICE);\n'
     '                return new LocationManager(ctx, ILocationManager.Stub.asInterface(b)'),
    (FB + 'core/java/android/content/pm/LauncherApps.java',
     'this(context, ILauncherApps.Stub.asInterface(\n'
     '                ServiceManager.getService(Context.LAUNCHER_APPS_SERVICE)))'),
    (FB + 'core/java/android/hardware/camera2/CameraManager.java',
     'IBinder cameraServiceBinder = ServiceManager.getService(CAMERA_SERVICE_BINDER_NAME);\n'
     '            if (cameraServiceBinder == null) {\n'
     '                // Camera service is now down, leave mCameraService as null\n'
     '                return;\n'
     '            }\n'
     '            try {\n'
     '                cameraServiceBinder.linkToDeath(this, /*flags*/ 0);\n'
     '            } catch (RemoteException e) {\n'
     '                // Camera service is now down, leave mCameraService as null\n'
     '                return;\n'
     '            }\n'
     '\n'
     '            ICameraService cameraService = ICameraService.Stub.asInterface(cameraServiceBinder)'),
    (FB + 'media/java/android/media/MediaRouter.java',
     'IMediaRouterService.Stub.asInterface(\n'
     '                    ServiceManager.getService(Context.MEDIA_ROUTER_SERVICE))'),
    (MSM, 'public ServiceRegisterer getMediaSessionServiceRegisterer() {\n        return new ServiceRegisterer(MEDIA_SESSION_SERVICE);',
     FB + 'media/java/android/media/session/MediaSessionManager.java',
     'mService = ISessionManager.Stub.asInterface(MediaFrameworkPlatformInitializer\n                .getMediaServiceManager()\n                .getMediaSessionServiceRegisterer()\n                .get());',
     'getMediaSessionServiceRegisterer()'),
    (FB + 'core/java/android/os/storage/StorageManager.java',
     'IStorageManager.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow("mount"))'),
    (CONN_T_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.NETWORK_STATS_SERVICE,\n'
     '                NetworkStatsManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    INetworkStatsService service =\n'
     '                            INetworkStatsService.Stub.asInterface(serviceBinder)'),
    (APP + 'NotificationManager.java',
     'IBinder b = ServiceManager.getService("notification");\n'
     '        sService = INotificationManager.Stub.asInterface(b)'),
    (ACTIVITY_THREAD,
     'final IBinder b = ServiceManager.getService("package");\n'
     '        sPackageManager = IPackageManager.Stub.asInterface(b)'),
    (ACTIVITY_THREAD,
     'final IBinder b = ServiceManager.getService("permissionmgr");\n'
     '        sPermissionManager = IPermissionManager.Stub.asInterface(b)'),
    (TSM, 'public ServiceRegisterer getTelephonyServiceRegisterer() {\n        return new ServiceRegisterer(Context.TELEPHONY_SERVICE);',
     TM, 'return ITelephony.Stub.asInterface(\n                    TelephonyFrameworkInitializer\n                            .getTelephonyServiceManager()\n                            .getTelephonyServiceRegisterer()\n                            .get());',
     'getTelephonyServiceRegisterer()'),
    (SSR,
     'IBinder powerBinder = ServiceManager.getServiceOrThrow(Context.POWER_SERVICE);\n'
     '                IPowerManager powerService = IPowerManager.Stub.asInterface(powerBinder)'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.RESTRICTIONS_SERVICE);\n'
     '                IRestrictionsManager service = IRestrictionsManager.Stub.asInterface(b)'),
    (ROLE_INIT,
     'SystemServiceRegistry.registerContextAwareService(Context.ROLE_SERVICE, RoleManager.class,\n'
     '                (context, serviceBinder) -> new RoleManager(context,\n'
     '                        IRoleManager.Stub.asInterface(serviceBinder)'),
    (SAFETY_CENTER_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.SAFETY_CENTER_SERVICE,\n'
     '                SafetyCenterManager.class,\n'
     '                (context, serviceBinder) ->\n'
     '                        new SafetyCenterManager(\n'
     '                                context, ISafetyCenterManager.Stub.asInterface(serviceBinder))'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.SHORTCUT_SERVICE);\n'
     '                return new ShortcutManager(ctx, IShortcutService.Stub.asInterface(b)'),
    (APP + 'slice/SliceManager.java',
     'mService = ISliceManager.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.SLICE_SERVICE))'),
    (SSR,
     'IStorageStatsManager.Stub.asInterface(\n'
     '                        ServiceManager.getServiceOrThrow(Context.STORAGE_STATS_SERVICE))'),
    (FB + 'core/java/android/telephony/TelephonyRegistryManager.java',
     'ITelephonyRegistry.Stub.asInterface(\n'
     '                ServiceManager.getService("telephony.registry"))'),
    (FB + 'core/java/android/view/textservice/TextServicesManager.java',
     'ITextServicesManager.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.TEXT_SERVICES_MANAGER_SERVICE))'),
    (SSR,
     'IBinder thermalBinder = ServiceManager.getServiceOrThrow(Context.THERMAL_SERVICE);\n'
     '                IThermalService thermalService = IThermalService.Stub.asInterface(thermalBinder)'),
    (SSR, 'IBinder b = ServiceManager.getServiceOrThrow(Context.TRUST_SERVICE);\n                return new TrustManager(b);',
     APP + 'trust/TrustManager.java', 'public TrustManager(IBinder b) {\n        mService = ITrustManager.Stub.asInterface(b);',
     'TrustManager('),
    (APP + 'UiModeManager.java',
     'IUiModeManager.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.UI_MODE_SERVICE))'),
    (APP + 'UriGrantsManager.java',
     'final IBinder b = ServiceManager.getService(Context.URI_GRANTS_SERVICE);\n'
     '                    return IUriGrantsManager.Stub.asInterface(b)'),
    (SSR,
     'IBinder iBinder = ServiceManager.getServiceOrThrow(Context.USAGE_STATS_SERVICE);\n'
     '                IUsageStatsManager service = IUsageStatsManager.Stub.asInterface(iBinder)'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.USER_SERVICE);\n'
     '                IUserManager service = IUserManager.Stub.asInterface(b)'),
    (SSR,
     'IVirtualDeviceManager.Stub.asInterface(\n'
     '                        ServiceManager.getServiceOrThrow(Context.VIRTUAL_DEVICE_SERVICE))'),
    (SSR,
     'final IBinder b = ServiceManager.getService(Context.WALLPAPER_SERVICE);\n'
     '                if (b == null) {\n'
     '                    ApplicationInfo appInfo = ctx.getApplicationInfo();\n'
     '                    if (appInfo.targetSdkVersion >= Build.VERSION_CODES.P\n'
     '                            && appInfo.isInstantApp()) {\n'
     '                        // Instant app\n'
     '                        throw new ServiceNotFoundException(Context.WALLPAPER_SERVICE);\n'
     '                    }\n'
     '                    final boolean enabled = Resources.getSystem()\n'
     '                            .getBoolean(com.android.internal.R.bool.config_enableWallpaperService);\n'
     '                    if (!enabled) {\n'
     "                        // Device doesn't support wallpaper, return a limited manager\n"
     '                        return DisabledWallpaperManager.getInstance();\n'
     '                    }\n'
     '                    // Bad state - WallpaperManager methods will throw exception\n'
     '                    Log.e(TAG, "No wallpaper service");\n'
     '                }\n'
     '                IWallpaperManager service = IWallpaperManager.Stub.asInterface(b)'),
    (FB + 'core/java/android/webkit/WebViewFactory.java',
     'IWebViewUpdateService.Stub.asInterface(\n'
     '                ServiceManager.getService(WEBVIEW_UPDATE_SERVICE_NAME))'),
    (WIFI_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.WIFI_SERVICE,\n'
     '                WifiManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    if (!context.getPackageManager().hasSystemFeature(\n'
     '                            PackageManager.FEATURE_WIFI)) {\n'
     '                        return null;\n'
     '                    }\n'
     '                    IWifiManager service = IWifiManager.Stub.asInterface(serviceBinder)'),
    (FB + 'core/java/android/view/WindowManagerGlobal.java',
     'IWindowManager.Stub.asInterface(\n'
     '                        ServiceManager.getService("window"))'),
    (SSR,
     'final IBinder binder =\n'
     '                                ServiceManager.getServiceOrThrow(Context.AUTH_SERVICE);\n'
     '                        final IAuthService service =\n'
     '                                IAuthService.Stub.asInterface(binder);'),
    (FB + 'services/core/java/com/android/server/biometrics/AuthService.java',
     'return IBiometricService.Stub.asInterface(\n'
     '                    ServiceManager.getService(Context.BIOMETRIC_SERVICE));'),
    (SSR,
     'IBinder iBinder =\n'
     '                                ServiceManager.getServiceOrThrow(Context.MEDIA_METRICS_SERVICE);\n'
     '                        IMediaMetricsManager service =\n'
     '                                IMediaMetricsManager.Stub.asInterface(iBinder);'),
    (SSR,
     'IBinder b = ServiceManager.getService(Context.VPN_MANAGEMENT_SERVICE);\n'
     '                IVpnManager service = IVpnManager.Stub.asInterface(b);'),
    (BSM,
     'public ServiceRegisterer getBluetoothManagerServiceRegisterer() {\n'
     '        return new ServiceRegisterer(BLUETOOTH_MANAGER_SERVICE);',
     BT_ADAPTER,
     'IBluetoothManager.Stub.asInterface(\n'
     '                        manager.getBluetoothManagerServiceRegisterer().get());',
     'getBluetoothManagerServiceRegisterer()'),
    (SSR,
     'IBinder b = ServiceManager.getServiceOrThrow(Context.USB_SERVICE);\n'
     '                return new UsbManager(ctx, IUsbManager.Stub.asInterface(b));'),
    (APP + 'SearchManager.java',
     'mService = ISearchManager.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.SEARCH_SERVICE));'),
    (APP + 'StatusBarManager.java',
     'mService = IStatusBarService.Stub.asInterface(\n'
     '                    ServiceManager.getService(Context.STATUS_BAR_SERVICE));'),
    (CONN_T_INIT,
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.NSD_SERVICE,\n'
     '                NsdManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    INsdManager service = INsdManager.Stub.asInterface(serviceBinder);'),
    (FB + 'core/java/android/content/rollback/RollbackManagerFrameworkInitializer.java',
     'SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.ROLLBACK_SERVICE, RollbackManager.class,\n'
     '                (context, b) -> new RollbackManager(context, IRollbackManager.Stub.asInterface(b)));'),
    (FB + 'core/java/android/view/accessibility/AccessibilityManager.java',
     '            IBinder iBinder = ServiceManager.getService(Context.ACCESSIBILITY_SERVICE);\n'
     '            if (iBinder == null) {\n'
     '                return;\n'
     '            }\n'
     '            service = IAccessibilityManager.Stub.asInterface(iBinder)'),
    (FB + 'core/java/android/view/ViewRootImpl.java',
     '                    ISensitiveContentProtectionManager.Stub.asInterface(\n'
     '                        ServiceManager.getService(Context.SENSITIVE_CONTENT_PROTECTION_SERVICE)'),
    (FB + 'core/java/android/hardware/devicestate/DeviceStateManagerGlobal.java',
     '                final IBinder b = ServiceManager.getService(Context.DEVICE_STATE_SERVICE);\n'
     '                if (b != null) {\n'
     '                    sInstance = new DeviceStateManagerGlobal(IDeviceStateManager\n'
     '                            .Stub.asInterface(b));\n'
     '                }'),
    (FB + 'core/java/android/app/compat/ChangeIdStateCache.java',
     '                if (platformCompat == null) {\n                    platformCompat = IPlatformCompat.Stub.asInterface(\n                        ServiceManager.getService(Context.PLATFORM_COMPAT_SERVICE));'),
    (SSR,
     '                IBinder b = ServiceManager.getService(Context.AUTOFILL_SERVICE);\n                IAutoFillManager service = IAutoFillManager.Stub.asInterface(b);'),
    (FB + 'core/java/com/android/internal/app/AssistUtils.java',
     '        mContext = context;\n        mVoiceInteractionManagerService = IVoiceInteractionManagerService.Stub.asInterface(\n                ServiceManager.getService(Context.VOICE_INTERACTION_MANAGER_SERVICE));'),
    (FB + 'core/java/android/permission/LegacyPermissionManager.java',
     '    public LegacyPermissionManager() throws ServiceManager.ServiceNotFoundException {\n        this(ILegacyPermissionManager.Stub.asInterface(ServiceManager.getServiceOrThrow(\n                "legacy_permission")));'),
    (FB + 'core/java/android/os/SystemVibratorManager.java',
     '        mService = IVibratorManagerService.Stub.asInterface(\n'
     '                ServiceManager.getService(Context.VIBRATOR_MANAGER_SERVICE));'),
    (SSR,
     '                            service = IAppFunctionManager.Stub.asInterface(\n'
     '                                    ServiceManager.getServiceOrThrow(Context.APP_FUNCTION_SERVICE));'),
    (FB + 'graphics/java/android/graphics/HardwareRenderer.java',
     '                IBinder binder = ServiceManager.getService("graphicsstats");\n'
     '                if (binder == null) return;\n'
     '                mGraphicsStatsService = IGraphicsStats.Stub.asInterface(binder);'),
    (PSM, '    public ServiceRegisterer getProfilingServiceRegisterer() {\n'
          '        return new ServiceRegisterer("profiling_service");',
     'packages/modules/Profiling/framework/java/android/os/ProfilingManager.java',
     '        mProfilingService =\n'
     '                IProfilingService.Stub.asInterface(\n'
     '                        ProfilingFrameworkInitializer.getProfilingServiceManager()\n'
     '                                .getProfilingServiceRegisterer()\n'
     '                                .get());',
     'getProfilingServiceRegisterer()'),
    (FB + 'core/java/com/android/internal/protolog/ProtoLogConfigurationClient.java',
     '        var service = ServiceManager.getService(PROTOLOG_CONFIGURATION_SERVICE);\n'
     '        if (service != null) {\n'
     '            return IProtoLogConfigurationService.Stub.asInterface(service);'),
    (SSR,
     '                    binder = ServiceManager.getService(Context.FINGERPRINT_SERVICE);\n'
     '                }\n'
     '                IFingerprintService service = IFingerprintService.Stub.asInterface(binder);'),
    (FB + 'core/java/android/app/backup/BackupManager.java',
     '            sService = IBackupManager.Stub.asInterface(\n'
     '                    ServiceManager.getService(Context.BACKUP_SERVICE));'),
    (FB + 'core/java/android/os/health/SystemHealthManager.java',
     '                IHintManager.Stub.asInterface(\n'
     '                        ServiceManager.getService(Context.PERFORMANCE_HINT_SERVICE))'),
    (FB + 'core/java/android/os/health/SystemHealthManager.java',
     '                IPowerStatsService.Stub.asInterface(\n'
     '                        ServiceManager.getService(Context.POWER_STATS_SERVICE))'),
    (SSR,
     '                        IBinder iBinder = ServiceManager.getService(\n'
     '                                Context.ADVANCED_PROTECTION_SERVICE);\n'
     '                        IAdvancedProtectionService service =\n'
     '                                IAdvancedProtectionService.Stub.asInterface(iBinder);'),
    (FB + 'apex/blobstore/framework/java/android/app/blob/BlobStoreManagerFrameworkInitializer.java',
     '        SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.BLOB_STORE_SERVICE, BlobStoreManager.class,\n'
     '                (context, service) ->\n'
     '                        new BlobStoreManager(context, IBlobStoreManager.Stub.asInterface(service)));'),
    (FB + 'core/java/android/hardware/ConsumerIrManager.java',
     '        mService = IConsumerIrService.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.CONSUMER_IR_SERVICE));'),
    (WIFI_INIT,
     '        SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.WIFI_P2P_SERVICE,\n'
     '                WifiP2pManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    if (!context.getPackageManager().hasSystemFeature(\n'
     '                            PackageManager.FEATURE_WIFI_DIRECT)) {\n'
     '                        return null;\n'
     '                    }\n'
     '                    IWifiP2pManager service = IWifiP2pManager.Stub.asInterface(serviceBinder);'),
    (WIFI_INIT,
     '        SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.WIFI_AWARE_SERVICE,\n'
     '                WifiAwareManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    if (!context.getPackageManager().hasSystemFeature(\n'
     '                            PackageManager.FEATURE_WIFI_AWARE)) {\n'
     '                        return null;\n'
     '                    }\n'
     '                    IWifiAwareManager service = IWifiAwareManager.Stub.asInterface(serviceBinder);'),
    (WIFI_INIT,
     '        SystemServiceRegistry.registerContextAwareService(\n'
     '                Context.WIFI_RTT_RANGING_SERVICE,\n'
     '                WifiRttManager.class,\n'
     '                (context, serviceBinder) -> {\n'
     '                    if (!context.getPackageManager().hasSystemFeature(\n'
     '                            PackageManager.FEATURE_WIFI_RTT)) {\n'
     '                        return null;\n'
     '                    }\n'
     '                    IWifiRttManager service = IWifiRttManager.Stub.asInterface(serviceBinder);'),
    (SSR,
     '                            binder = ServiceManager.getService(Context.FACE_SERVICE);\n'
     '                        }\n'
     '                        IFaceService service = IFaceService.Stub.asInterface(binder);'),
    (SSR,
     '                        final IBinder binder =\n'
     '                                ServiceManager.getServiceOrThrow(Context.IRIS_SERVICE);\n'
     '                        IIrisService service = IIrisService.Stub.asInterface(binder);'),
    (SSR,
     '                        IBinder b = ServiceManager.getService(Context.CREDENTIAL_SERVICE);\n'
     '                        ICredentialManager service = ICredentialManager.Stub.asInterface(b);'),
    (SSR,
     '                    service = ICompanionDeviceManager.Stub.asInterface(\n'
     '                            ServiceManager.getServiceOrThrow(Context.COMPANION_DEVICE_SERVICE));'),
    (FB + 'core/java/android/app/people/PeopleManager.java',
     '        mService = IPeopleManager.Stub.asInterface(ServiceManager.getServiceOrThrow(\n'
     '                Context.PEOPLE_SERVICE));'),
    (FB + 'core/java/android/view/textclassifier/SystemTextClassifier.java',
     '        mManagerService = ITextClassifierService.Stub.asInterface(\n'
     '                ServiceManager.getServiceOrThrow(Context.TEXT_CLASSIFICATION_SERVICE));'),
    (SSR,
     '                                : ServiceManager.getService(Context.SELECTION_TOOLBAR_SERVICE);\n'
     '                        if (b == null) {\n'
     '                            return null;\n'
     '                        }\n'
     '                        return new SelectionToolbarManager(\n'
     '                                ISelectionToolbarManager.Stub.asInterface(b));'),
    (SSR,
     '                IBinder b = ServiceManager.getServiceOrThrow(Context.FONT_SERVICE);\n'
     '                return FontManager.create(IFontManager.Stub.asInterface(b));'),
    (SSR,
     '                IBinder b = ServiceManager.getServiceOrThrow(Context.MIDI_SERVICE);\n'
     '                return new MidiManager(IMidiManager.Stub.asInterface(b));'),
    (SSR,
     '                        IBinder b = ServiceManager.getService(Context.TRANSLATION_MANAGER_SERVICE);\n'
     '                        ITranslationManager service = ITranslationManager.Stub.asInterface(b);'),
    (SSR,
     'return new TetheringManager(\n'
     '                        ctx, () -> ServiceManager.getService(Context.TETHERING_SERVICE));',
     'packages/modules/Connectivity/Tethering/common/TetheringLib/src/android/net/TetheringManager.java',
     'public TetheringManager(@NonNull final Context context,\n'
     '            @NonNull Supplier<IBinder> connectorSupplier) {\n'
     '        mContext = context;\n'
     '        mCallback = new TetheringCallbackInternal(this);\n'
     '        mConnectorSupplier = connectorSupplier;\n'
     '\n'
     '        final String pkgName = mContext.getOpPackageName();\n'
     '\n'
     '        final IBinder connector = mConnectorSupplier.get();\n'
     '        // If the connector is available on start, do not start a polling thread. This introduces\n'
     '        // differences in the thread that sends the oneway binder calls to the service between the\n'
     '        // first few seconds after boot and later, but it avoids always having differences between\n'
     '        // the first usage of TetheringManager from a process and subsequent usages (so the\n'
     '        // difference is only on boot). On boot binder calls may be queued until the service comes\n'
     '        // up and be sent from a worker thread; later, they are always sent from the caller thread.\n'
     '        // Considering that it\'s just oneway binder calls, and ordering is preserved, this seems\n'
     '        // better than inconsistent behavior persisting after boot.\n'
     '        // If system server restarted, mConnectorSupplier might temporarily return a stale (i.e.\n'
     '        // dead) version of TetheringService.\n'
     '        if (connector != null && connector.isBinderAlive()) {\n'
     '            mConnector = ITetheringConnector.Stub.asInterface(connector);',
     'TetheringManager('),
]
AS_INTERFACE = re.compile(r'\b(\w+)\s*\.Stub\s*\.asInterface\(')
NAME_CALL = re.compile(r'\b(?:getService|getServiceOrThrow|checkService|ServiceRegisterer|registerContextAwareService)\(\s*'
                       r'([\w."]+)')
# The registrars above hand their name to ServiceManager.
REGISTRAR_PINS = [
    (SSR, '    public static <TServiceClass> void registerContextAwareService(\n'),
    (SSR, 'ServiceManager.getServiceOrThrow(serviceName)'),
    (TSM, '            return ServiceManager.getService(mServiceName);\n'),
    (BSM, '            return ServiceManager.getService(mServiceName);\n'),
    (MSM, '            return ServiceManager.getService(mServiceName);\n'),
    (PSM, '            return ServiceManager.getService(mServiceName);\n'),
]

# Production texts the wiring follows: the install statements (cut and run) and bindApplication's services = null.
INSTALL_FROM = '                Object ohSm = Class.forName("adapter.core.OHServiceManager")\n'
INSTALL_TO = '                f.set(null, ohSm);\n'
# The install must sit in exactly this block path (outermost first, after the class): the child branch of the fork,
# inside its own try, first in that try, with no return / throw / break / continue in the branch before it.
INSTALL_PATH = ['@Override Runnable processCommand(ZygoteServer zygoteServer, boolean multipleOK)', 'if (pid == 0)', 'try']
# OHEnvironment.ensureSystemContext and its bootstrap flag, cut from OHEnvironment.java and run in the harness.
OHE = 'src/framework/app-bridge/core/java/OHEnvironment.java'
OHE_FIELD = '    static final ThreadLocal<Boolean> sSystemContextBootstrap = new ThreadLocal<>();\n'
OHE_METHOD = '    static void ensureSystemContext() {\n'
# The set / finally-remove pair: the flag is set only around building the system context and always cleared.
OHE_PAIR = ('        sSystemContextBootstrap.set(Boolean.TRUE);\n        try {\n            at.getSystemContext();\n'
            '        } finally {\n            sSystemContextBootstrap.remove();\n        }\n')
# lookupAdapter's display guard (the harness probes display inside the bootstrap whatever the switch says).
DISPLAY_GUARD = ('                if (Boolean.TRUE.equals(OHEnvironment.sSystemContextBootstrap.get())) {\n'
                 '                    AdapterLog.i(TAG, "getService(\\"display\\") -> null during system context bootstrap");\n'
                 '                    return null;\n                }\n'
                 '                return getAdapterBinder("adapter.window.DisplayManagerAdapter");\n')
SRC_PINS = [
    (SM, DISPLAY_GUARD),
    (OHE, OHE_PAIR),
    (SCHEDULER, '                    // services: null = no ServiceManager cache seeded; adapter\n'
                '                    // services resolve through OHServiceManager, as before.\n'
                '                    null,\n'),
]


def java_code(text, literals=True):
    """Java source with comments removed; string and char literals kept whole, or with their contents blanked when
    literals=False (a lexer, not a regex)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            out.append(' ')
        elif text.startswith('"""', i):
            # A text block (JLS 3.10.6): to the closing """, escapes inside.
            j = i + 3
            while j < n and not text.startswith('"""', j):
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 3] if literals else '""')
            i = j + 3
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1] if literals else c + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def lookup_switch(text):
    """lookupAdapter's switch in the code of OHServiceManager.java (comments removed).  Returns (fails, groups), each
    group (labels, kind, fqcn, guarded): kind 'route' (the case ends `return getAdapterBinder("<fqcn>");`; guarded when
    other code precedes it), 'null' (the case is `return null;`), 'default' or 'other'."""
    code = java_code(text)
    head = 'private static IBinder lookupAdapter(String name) {'
    if code.count(head) != 1:
        return ['FAIL chain parse: %r found %d times in %s' % (head, code.count(head), SM)], []
    i = code.index(head)
    method = code[i:code.index('\n    }\n', i)]
    if method.count('switch (name) {') != 1:
        return ['FAIL chain parse: lookupAdapter has no single `switch (name) {`'], []
    body = method[method.index('switch (name) {') + len('switch (name) {'):]
    body = body[:body.rindex('}')]
    labels = list(re.finditer(r'\bcase\s+"((?:[^"\\]|\\.)*)"\s*:|\bdefault\s*:', body))
    fails = []
    if len(re.findall(r'\bcase\b', re.sub(r'"(?:[^"\\]|\\.)*"', '""', body))) != sum(1 for m in labels if m.group(1) is not None):
        fails.append('FAIL chain parse: a case label of lookupAdapter is not a string literal')
    groups, pending = [], []
    for k, m in enumerate(labels):
        pending.append('default' if m.group(1) is None else m.group(1))
        seg = body[m.end():labels[k + 1].start() if k + 1 < len(labels) else len(body)]
        flat = ' '.join(seg.split())
        if not flat:
            continue
        fq = re.findall(r'getAdapterBinder\("([\w.$]+)"\)', seg)
        if 'default' in pending:
            kind, fqcn, guarded = 'default', None, False
        elif len(fq) == 1 and flat.endswith('return getAdapterBinder("%s");' % fq[0]):
            kind, fqcn, guarded = 'route', fq[0], flat != 'return getAdapterBinder("%s");' % fq[0]
        elif flat == 'return null;':
            kind, fqcn, guarded = 'null', None, False
        else:
            kind, fqcn, guarded = 'other', None, False
        groups.append((pending, kind, fqcn, guarded))
        pending = []
    if pending:
        fails.append('FAIL chain parse: labels without a body at the end of the switch: %s' % pending)
    return fails, groups


def chain_spec(text, names, adapter_iface):
    """What the chain must answer.  The names come from AOSP (`names`, from NAME_SOURCES), the expected binder from
    lookupAdapter's switch.  Returns (fails, routes [(name, fqcn or None)], no_route names, guarded names).  An AOSP
    name without a getAdapterBinder case, or a label outside STUB_NULL that does not return getAdapterBinder(...), is a
    FAIL here and stays in routes with fqcn None: the harness then expects a binder for it through the chain.  A routed
    label that is no AOSP name is a FAIL and is looked up as well.  `names` is [(name, AOSP interface)]; each routed
    adapter must implement that interface (adapter_iface(fqcn) -> (interface, how)); routes carry (name, fqcn,
    interface)."""
    fails, groups = lookup_switch(text)
    want_iface = dict(names)
    names = [n for n, _ in names]
    routes, no_route, guarded, seen = [], [], [], set()
    for labels, kind, fqcn, guard in groups:
        if kind == 'default':
            labels = [n for n in labels if n != 'default']
            kind = 'null'  # a label falling through to default answers null
        for name in labels:
            seen.add(name)
            if name in STUB_NULL:
                if kind != 'null':
                    fails.append('FAIL chain parse: case "%s" is in STUB_NULL but its case is %s %s: update STUB_NULL'
                                 % (name, kind, fqcn or ''))
                no_route.append(name)
            elif kind == 'route':
                routes.append((name, fqcn))
                if guard:
                    guarded.append(name)
            else:
                fails.append('FAIL chain parse: case "%s" does not return getAdapterBinder(...) (%s); only %s may '
                             'answer null' % (name, kind, ', '.join(STUB_NULL)))
                routes.append((name, None))
    for name in STUB_NULL:
        if name not in seen:
            fails.append('FAIL chain parse: STUB_NULL name "%s" is no longer a case of lookupAdapter' % name)
    by_label = dict(routes)
    for name in names:
        if by_label.get(name) is None:
            fails.append('FAIL chain names: AOSP requests "%s" (NAME_SOURCES) but lookupAdapter has no getAdapterBinder '
                         'case for it' % name)
    for name, fqcn in routes:
        if name not in names:
            fails.append('FAIL chain names: case "%s" is no service name an AOSP client requests (NAME_SOURCES)' % name)
    if guarded != ['display', 'permission_checker']:
        fails.append('FAIL chain parse: guarded routes %s; expected display and permission_checker' % guarded)
    want = sorted({f for _, f in routes if f})
    if want != routes_in(text):
        fails.append('FAIL chain parse: the switch parse %s and the getAdapterBinder scan %s disagree'
                     % (want, routes_in(text)))
    if not any(kind == 'default' for _, kind, _, _ in groups):
        fails.append('FAIL chain parse: lookupAdapter has no default')
    routes = [(n, by_label.get(n)) for n in names] + [(n, f) for n, f in routes if n not in names]
    for name, fqcn in routes:
        if fqcn and name in want_iface:
            got, how = adapter_iface(fqcn)
            if got != want_iface[name]:
                fails.append('FAIL chain interface: "%s" -> %s implements %s (%s); the AOSP client applies %s.Stub'
                             '.asInterface' % (name, fqcn, got, how, want_iface[name]))
    routes = [(n, f, want_iface.get(n)) for n, f in routes]
    return fails, routes, no_route + list(UNKNOWN_NAMES), guarded


def aosp_names(aosp):
    """NAME_SOURCES resolved against the AOSP tree.  Returns (fails, [(name, interface)])."""
    fails, names, ifaces = [], [], []
    context = (aosp / CONTEXT).read_text(errors='replace')

    def read(path):
        p = aosp / path
        return p.read_text(errors='replace') if p.is_file() else ''
    for entry in NAME_SOURCES:
        path, pin = entry[:2]
        text = read(path)
        if pin not in text:
            fails.append('FAIL name pin %s: %r not found' % (path, pin))
            continue
        iface_site = pin
        if len(entry) == 5:
            _, _, path2, pin2, link = entry
            if pin2 not in read(path2):
                fails.append('FAIL interface pin %s: %r not found' % (path2, pin2))
                continue
            if link not in pin or link not in pin2:
                fails.append('FAIL interface pin %s: link %r not in both sites' % (path2, link))
                continue
            iface_site = pin2
        found = AS_INTERFACE.findall(iface_site)
        if len(found) != 1:
            fails.append('FAIL interface pin %s: %d X.Stub.asInterface in %r' % (path, len(found), iface_site[:80]))
            continue
        args = NAME_CALL.findall(pin)
        if len(args) != 1:
            fails.append('FAIL name pin %s: %r has %d name arguments' % (path, pin, len(args)))
            continue
        arg = args[0]
        if arg.startswith('"') and arg.endswith('"'):
            names.append(arg[1:-1])
            ifaces.append(found[0])
            continue
        if arg.startswith('Context.'):
            src, const = context, arg[len('Context.'):]
        elif re.fullmatch(r'\w+', arg) and ('import static android.content.Context.%s;' % arg) in text:
            src, const = context, arg
        else:
            src, const = text, arg
        values = re.findall(r'\bString\s+%s\s*=\s*"([^"]*)";' % re.escape(const), src) if re.fullmatch(r'\w+', const) else []
        if len(values) != 1:
            fails.append('FAIL name pin %s: %s resolves to %s' % (path, arg, values))
            continue
        names.append(values[0])
        ifaces.append(found[0])
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        fails.append('FAIL name pins: %s requested by more than one NAME_SOURCES entry' % dups)
    return fails, list(zip(names, ifaces))


def adapter_interface(idx, fqcn):
    """The AIDL interface a routed adapter is the local implementation of, from our source: (simple name or None,
    how).  'stub': it extends <I>.Stub through its superclass chain (the source check's chain); 'attach': it extends
    Binder, implements <I> and calls attachInterface(this, <I>.Stub.DESCRIPTOR), so <I>.Stub.asInterface resolves it
    through queryLocalInterface."""
    seen, cur = set(), fqcn
    while cur in idx and cur not in seen:
        seen.add(cur)
        name = cur.rsplit('.', 1)[1]
        decl = class_decl(idx[cur][1], name) or ''
        ext = re.search(r'\bextends\s+([\w.$]+)', decl)
        if not ext:
            return None, 'no superclass'
        sup = ext.group(1)
        if sup.endswith('.Stub'):
            return sup[:-len('.Stub')].rsplit('.', 1)[-1], 'stub'
        if sup.rsplit('.', 1)[-1] == 'Binder':
            code = strip(idx[cur][1])
            impl = re.search(r'\bimplements\s+([\w.$,\s]+)', decl)
            for iface in (impl.group(1).replace(' ', '').split(',') if impl else []):
                simple = iface.rsplit('.', 1)[-1]
                if re.search(r'\battachInterface\s*\(\s*this\s*,\s*(?:[\w.]+\.)?%s\.Stub\.DESCRIPTOR\s*\)' % simple, code):
                    return simple, 'attach'
            return None, 'Binder without attachInterface'
        pkg = cur.rsplit('.', 1)[0]
        cur = sup if '.' in sup and sup in idx else pkg + '.' + sup
    return None, 'not found under %s' % BRIDGE


def java_mask(text, literals=False):
    """Same length as text: comments, and unless literals=True the contents of string / char literals and text
    blocks, become spaces (newlines kept)."""
    out, i, n = list(text), 0, len(text)

    def blank(a, b, literal=True):
        if literal and literals:
            return
        for k in range(a, b):
            if out[k] != '\n':
                out[k] = ' '
    while i < n:
        if text.startswith('//', i):
            j = text.find('\n', i)
            j = n if j < 0 else j
            blank(i, j, literal=False)
            i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            blank(i, j, literal=False)
            i = j
        elif text.startswith('"""', i):
            j = i + 3
            while j < n and not text.startswith('"""', j):
                j += 2 if text[j] == '\\' else 1
            blank(i + 3, min(j, n))
            i = j + 3
        elif text[i] in '"\'':
            j = i + 1
            while j < n and text[j] != text[i]:
                j += 2 if text[j] == '\\' else 1
            blank(i + 1, min(j, n))
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def install_cut(text):
    """The install statements of OhZygoteConnection.java and whether they run on the child path.  Returns (statements
    or None, reason): the statements are None when they are not found once; reason is '' when they are live code (not
    inside a comment, string or text block, and with no comment inside them), their enclosing block path is exactly
    INSTALL_PATH (after the class declarations), they open their try block, nothing in the child branch before them
    leaves it (return / throw / break / continue), and nothing after them in the child branch (the rest of their try,
    its catch, the remaining statements) writes the field again (a set*( on the install's Field variable, the
    identifier sServiceManager, or the field-name literal "sServiceManager"; comments masked, and log texts that
    merely mention it are not writes); otherwise reason says why the child would not (keep it) installed.  The
    behavioural check is the harness's: it runs the rest of the child branch (child_flow)."""
    if text.count(INSTALL_FROM) != 1 or text.count(INSTALL_TO) != 1:
        return None, 'install statements not found once in %s' % ZYGOTE
    i = text.index(INSTALL_FROM)
    cut = text[i:text.index(INSTALL_TO, i) + len(INSTALL_TO)].rstrip('\n')
    after = i + len(cut)
    code = java_mask(text)
    if code[i:after] != java_mask(cut) or java_mask(cut, literals=True) != cut:
        return cut, 'the install statements are not live code (inside or containing a comment, string or text block)'
    stack, why = block_stack(code, i), ''
    headers = [h for h, _, _ in stack]
    path = [h for h in headers if not re.search(r'\b(class|interface|enum)\s+\w+', h)]
    outer = headers[:len(headers) - len(path)]
    if path != INSTALL_PATH or len(outer) < 1:
        return cut, 'install block path %s, expected %s' % (path, INSTALL_PATH)
    if code[stack[-1][1] + 1:i].strip():
        return cut, 'the install is not the first statement of its try: %r' % code[stack[-1][1] + 1:i].strip()[:80]
    branch = code[stack[-2][1] + 1:stack[-1][1]]
    leaves = re.findall(r'\b(return|throw|break|continue)\b', branch)
    if leaves:
        return cut, 'the child branch can leave before the install (%s)' % ', '.join(leaves)
    k = match_brace(code, stack[-2][1])
    field = re.search(r'\bjava\.lang\.reflect\.Field\s+(\w+)\s*=', cut)
    if not field:
        return cut, 'the install has no Field variable'
    rest, rest_literals = code[after:k], java_mask(text, literals=True)[after:k]
    writes = re.findall(r'\b%s\s*\.\s*set(?!Accessible\b)\w*\s*\(' % field.group(1), rest)
    writes += re.findall(r'\bsServiceManager\b', rest) + re.findall(r'"sServiceManager"', rest_literals)
    if writes:
        return cut, 'the child branch writes ServiceManager.sServiceManager again after the install (%s)' % (
            ', '.join(writes))
    return cut, why


def block_stack(code, pos):
    """The blocks open at pos in masked code: [(header, index of its '{', index where its statement starts)]."""
    stack, boundary = [], -1
    for k in range(pos):
        c = code[k]
        if c == '{':
            head = code[boundary + 1:k]
            stack.append((' '.join(head.split()), k, boundary + 1 + len(head) - len(head.lstrip())))
        elif c == '}':
            if stack:
                stack.pop()
        if c in '{};':
            boundary = k
    return stack


def match_brace(code, k):
    depth = 0
    while k < len(code):
        depth += {'{': 1, '}': -1}.get(code[k], 0)
        if depth == 0:
            return k
        k += 1
    return len(code)


def statement_end(code, brace):
    """The end of the statement whose block opens at brace, with its catch / finally / else blocks."""
    k = match_brace(code, brace) + 1
    while True:
        m = re.match(r'\s*(catch\b[^{]*|finally\s*|else\s*(?:if\b[^{]*)?)\{', code[k:])
        if not m:
            return k
        k = match_brace(code, k + m.end() - 1) + 1


def class_members(text, code):
    """The top-level class's members: [(kind 'field' | 'block', name or None, start, end)] (start after the previous
    member, so a member's comments come with it)."""
    m = re.search(r'\bclass\s+\w+[^{]*\{', code)
    out, depth, k, start, first = [], 1, m.end(), m.end(), None
    while k < len(code):
        c = code[k]
        if c == '{':
            if depth == 1 and first is None:
                first = k
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                break
            if depth == 1 and '=' not in code[start:first]:
                head = ' '.join(code[start:first].split())
                name = re.search(r'(\w+)\s*\([^()]*\)\s*(?:throws\s+[\w.,\s]+)?$', head)
                out.append(('block', name.group(1) if name else None, start, k + 1))
                start, first = k + 1, None
        elif c == ';' and depth == 1:
            head = ' '.join(code[start:k].split())
            name = re.search(r'(\w+)\s*=', head) or re.search(r'(\w+)\s*$', head)
            out.append(('field', name.group(1) if name else None, start, k + 1))
            start, first = k + 1, None
        k += 1
    return out


CHILD_CLASS = '''%(package)s
%(imports)s
/** OhZygoteConnection's child branch from the ServiceManager install to its end, and the members of
 *  OhZygoteConnection it uses, cut from OhZygoteConnection.java unchanged (generated by host_service_routes_test). */
public final class OhZygoteChild {
%(members)s

    public Runnable child(String niceName) {
%(install)s
%(rest)s
    }
}
'''


def child_flow(text):
    """OhZygoteChild: the install statement (only when install_cut accepts it; else a comment saying why), the rest of
    the child branch after it, and the OhZygoteConnection members they use, transitively, all cut unchanged: methods,
    fields with their declaration initializers, and every initializer block (`static { ... }` / `{ ... }`) of the
    class that names a copied field, with what those reference in turn.  Members keep their textual order, so the
    copy's static initialization runs field initializers and static blocks in the original's order (JLS 12.4.2).
    niceName is the method's parameter.  Returns (source or None, reason): None also when a copied static field is
    written by a static initializer the cut cannot carry (one inside a nested type) -- the run is then an ERROR,
    never judged without that state."""
    cut, why = install_cut(text)
    if cut is None:
        return None, why
    code = java_mask(text)
    i = text.index(INSTALL_FROM)
    after = i + len(cut)
    stack = block_stack(code, i)
    heads = [h for h, _, _ in stack]
    if 'if (pid == 0)' not in heads:
        return None, 'the install is not inside the child branch `if (pid == 0)`'
    b = heads.index('if (pid == 0)')
    branch_end = match_brace(code, stack[b][1])
    if b + 1 < len(stack):
        # The branch's statement holding the install: the install's own try when the path is right.
        stmt_start, stmt_end = stack[b + 1][2], statement_end(code, stack[b + 1][1])
    else:
        stmt_start = stmt_end = after + len(code[after:]) - len(code[after:].lstrip())
    install = text[stmt_start:stmt_end] if not why else (
        '        // The child does not install OHServiceManager: %s' % why.replace('\n', ' '))
    rest = text[stmt_end:branch_end]
    members = class_members(text, code)
    methods, fields = {}, {}
    for kind, name, a, z in members:
        if name and name != 'processCommand':
            (methods if kind == 'block' else fields).setdefault(name, []).append((a, z))
    inits = []
    for kind, name, a, z in members:
        if kind == 'block' and name is None and ' '.join(code[a:code.index('{', a)].split()) in ('static', ''):
            inits.append((a, z, set(re.findall(r'\b(\w+)\b', code[a:z]))))
    used, todo, copied = set(), [code[stmt_start:branch_end]], set()

    def add(a, z):
        if (a, z) not in used:
            used.add((a, z))
            todo.append(code[a:z])
    while todo:
        c = todo.pop()
        for n in set(re.findall(r'\b(\w+)\s*\(', c)) & set(methods):
            for a, z in methods[n]:
                add(a, z)
        for n in set(re.findall(r'\b(\w+)\b', c)) & set(fields):
            copied.add(n)
            for a, z in fields[n]:
                add(a, z)
            for a, z, words in inits:
                if n in words:
                    add(a, z)
    # Backstop: a static initializer anywhere in the file (nested types included) that writes a copied static field
    # must be in the cut.
    static_fields = {n for n in copied for a, z in fields[n] if re.search(r'\bstatic\b', code[a:z].split('=')[0])}
    for m in re.finditer(r'\bstatic\s*\{', code):
        a, z = m.start(), match_brace(code, m.end() - 1) + 1
        if any(u <= a and z <= v for u, v in used):
            continue
        for n in static_fields:
            if re.search(r'(?<![\w.])%s\s*(?:[-+*/%%&|^]|<<|>>>?)?=(?!=)|(?:\+\+|--)\s*%s\b|\b%s\s*(?:\+\+|--)'
                         % (n, n, n), code[a:z]):
                return None, ('the static initializer at line %d writes the copied static field %s but is not in the '
                              'cut' % (text.count('\n', 0, a) + 1, n))
    package = re.search(r'^\s*package\s+[\w.]+\s*;', text, re.M).group(0).strip()
    imports = '\n'.join(re.findall(r'^\s*import\s+[\w.*]+\s*;', text, re.M))
    return CHILD_CLASS % {'package': package, 'imports': imports,
                          'members': ''.join(text[a:z] for a, z in sorted(used)),
                          'install': install, 'rest': rest}, why


def ohe_cut(text):
    """The bootstrap flag and ensureSystemContext, cut from OHEnvironment.java.  Returns (source or None, reason)."""
    if text.count(OHE_FIELD) != 1 or text.count(OHE_METHOD) != 1:
        return None, 'sSystemContextBootstrap / ensureSystemContext not found once in %s' % OHE
    i = text.index(OHE_METHOD)
    method = text[i:text.index('\n    }\n', i) + 7]
    code = java_mask(method)
    sets, removes = code.count('sSystemContextBootstrap.set('), code.count('sSystemContextBootstrap.remove()')
    if sets != 1 or OHE_PAIR not in method:
        return OHE_FIELD + method, 'ensureSystemContext sets the flag %d times / not inside the pinned set-finally-remove' % sets
    return OHE_FIELD + method, '' if removes == 1 else 'ensureSystemContext removes the flag %d times' % removes


def routes_in(text):
    t = re.sub(r'/\*.*?\*/', '', text, flags=re.S)
    t = re.sub(r'//[^\n]*', '', t)
    return sorted(set(re.findall(r'getAdapterBinder\("([\w.$]+)"\)', t)))


def aidl_interface(text):
    """An AOSP AIDL interface as the Java backend declares it, without marshalling (the chain is in-process): its
    constants, every method (throws RemoteException), nested parcelables as public static classes with their fields,
    and an abstract Stub extending android.os.Binder, so javac checks that an implementation answers exactly the AIDL's
    method set.  Returns (java, [method names])."""
    src = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    src = re.sub(r'@\w+(\s*\([^()]*\))?', '', src)
    pkg = re.search(r'^\s*package ([\w.]+);', src, re.M).group(1)
    name = re.search(r'\binterface (\w+)', src).group(1)
    body = src[src.index('{', src.index('interface ' + name)) + 1:src.rindex('}')]
    nested = re.findall(r'parcelable (\w+)\s*\{([^}]*)\}', body)
    body = re.sub(r'parcelable \w+\s*\{[^}]*\}', '', body)
    consts, methods, names = [], [], []
    for decl in body.split(';'):
        decl = ' '.join(decl.split())
        if not decl:
            continue
        if decl.startswith('const '):
            ctype, cname, value = re.fullmatch(r'const (\w+) (\w+) = (.+)', decl).groups()
            consts.append('    %s %s = %s;' % (ctype, cname, value))
            continue
        ret, mname, params = re.fullmatch(r'(?:oneway )?([\w.\[\]]+) (\w+) ?\((.*)\)', decl).groups()
        ps = [re.sub(r'^(in|out|inout) ', '', p.strip()) for p in params.split(',') if p.strip()]
        methods.append('    %s %s(%s) throws android.os.RemoteException;' % (ret, mname, ', '.join(ps)))
        names.append(mname)
    classes = ['    public static class %s {\n%s    }' % (pn, ''.join('        public %s;\n' % ' '.join(f.split())
                                                                  for f in fields.split(';') if f.strip()))
               for pn, fields in nested]
    java = ('package %s;\n\npublic interface %s {\n%s\n\n%s\n\n%s\n\n'
            '    public static abstract class Stub extends android.os.Binder implements %s {\n    }\n}\n'
            % (pkg, name, '\n'.join(consts), '\n'.join(methods), '\n'.join(classes), name))
    return java, names


# The platform types AOSP ServiceManager.java and OHServiceManager.java compile against.  Reaching the native binder
# context (BinderInternal / ServiceManagerNative) throws: it means sServiceManager was not installed.
CHAIN_FIXTURES = {
    'android/annotation/NonNull.java': 'package android.annotation;\npublic @interface NonNull {}\n',
    'android/annotation/Nullable.java': 'package android.annotation;\npublic @interface Nullable {}\n',
    'android/annotation/SystemApi.java': '''package android.annotation;
public @interface SystemApi {
    enum Client { PRIVILEGED_APPS, MODULE_LIBRARIES, SYSTEM_SERVER }
    Client client() default Client.PRIVILEGED_APPS;
}
''',
    'android/compat/annotation/UnsupportedAppUsage.java': '''package android.compat.annotation;
public @interface UnsupportedAppUsage {
    int maxTargetSdk() default Integer.MAX_VALUE;
    long trackingBug() default 0;
    String implicitMember() default "";
    String publicAlternatives() default "";
}
''',
    'android/ravenwood/annotation/RavenwoodKeep.java': 'package android.ravenwood.annotation;\npublic @interface RavenwoodKeep {}\n',
    'android/ravenwood/annotation/RavenwoodKeepPartialClass.java':
        'package android.ravenwood.annotation;\npublic @interface RavenwoodKeepPartialClass {}\n',
    'android/ravenwood/annotation/RavenwoodKeepWholeClass.java':
        'package android.ravenwood.annotation;\npublic @interface RavenwoodKeepWholeClass {}\n',
    'android/ravenwood/annotation/RavenwoodRedirect.java':
        'package android.ravenwood.annotation;\npublic @interface RavenwoodRedirect {}\n',
    'android/ravenwood/annotation/RavenwoodRedirectionClass.java':
        'package android.ravenwood.annotation;\npublic @interface RavenwoodRedirectionClass { String value(); }\n',
    'com/android/internal/annotations/GuardedBy.java':
        'package com.android.internal.annotations;\npublic @interface GuardedBy { String[] value(); }\n',
    'android/util/ArrayMap.java': '''package android.util;
/** ArrayMap's Map behaviour (null keys and values allowed). */
public final class ArrayMap<K, V> extends java.util.HashMap<K, V> {
}
''',
    'android/util/Log.java': '''package android.util;
/** Log, keeping every Throwable logged (AOSP code that catches and logs, e.g. ServiceManager.getService's
 *  RemoteException, and the zygote child's catch blocks): the harness scores a JVM error in any of them as ERROR. */
public final class Log {
    public static final java.util.List<Throwable> thrown =
            java.util.Collections.synchronizedList(new java.util.ArrayList<>());
    public static int e(String tag, String msg, Throwable tr) { thrown.add(tr); return 0; }
    public static int e(String tag, String msg) { return 0; }
    public static int w(String tag, String msg) { return 0; }
    public static int w(String tag, String msg, Throwable tr) { thrown.add(tr); return 0; }
    public static int i(String tag, String msg) { return 0; }
    public static int wtf(String tag, String msg, Throwable tr) { thrown.add(tr); return 0; }
}
''',
    # The zygote child after the install (OhZygoteChild): the classes OhZygoteConnection imports, and the external
    # effects of its remaining statements and helpers.
    'android/net/Credentials.java': 'package android.net;\npublic class Credentials {\n}\n',
    'android/net/LocalSocket.java': 'package android.net;\npublic class LocalSocket {\n}\n',
    'android/system/ErrnoException.java': 'package android.system;\npublic class ErrnoException extends Exception {\n}\n',
    'android/system/Os.java': 'package android.system;\npublic final class Os {\n    public static int getpid() { return 4321; }\n}\n',
    'dalvik/system/VMRuntime.java': '''package dalvik.system;
public final class VMRuntime {
    private static final VMRuntime RUNTIME = new VMRuntime();
    public static VMRuntime getRuntime() { return RUNTIME; }
    public int getTargetSdkVersion() { return com.android.internal.os.ZygoteInit.targetSdk; }
}
''',
    'android/content/pm/ApplicationInfo.java': 'package android.content.pm;\npublic class ApplicationInfo {\n    public int targetSdkVersion;\n}\n',
    'adapter/packagemanager/AndroidPackageResolver.java': '''package adapter.packagemanager;
public final class AndroidPackageResolver {
    public static android.content.pm.ApplicationInfo getApplicationInfo(String packageName, int flags) {
        android.content.pm.ApplicationInfo ai = new android.content.pm.ApplicationInfo();
        ai.targetSdkVersion = 34;
        return ai;
    }
}
''',
    'android/util/LongSparseArray.java': '''package android.util;
public class LongSparseArray<E> {
    private final long[] keys;
    public LongSparseArray(long... keys) { this.keys = keys; }
    public int size() { return keys.length; }
    public long keyAt(int i) { return keys[i]; }
}
''',
    'com/android/internal/compat/CompatibilityRules.java': '''package com.android.internal.compat;
public final class CompatibilityRules {
    public static android.util.LongSparseArray<?> getRules() { return new android.util.LongSparseArray<Object>(30L, 10L, 20L); }
    public static boolean isChangeEnabled(long id, int targetSdk) { return id != 20L && id != 10L; }
}
''',
    'android/hardware/input/IInputManager.java': 'package android.hardware.input;\npublic interface IInputManager {\n}\n',
    'android/hardware/input/InputManagerGlobal.java': '''package android.hardware.input;
public final class InputManagerGlobal {
    private static InputManagerGlobal sInstance;
    private final IInputManager mIm;
    private InputManagerGlobal(IInputManager im) { mIm = im; }
}
''',
    'adapter/window/InputManagerAdapter.java': '''package adapter.window;
public final class InputManagerAdapter implements android.hardware.input.IInputManager {
    private static final InputManagerAdapter INSTANCE = new InputManagerAdapter();
    public static InputManagerAdapter getInstance() { return INSTANCE; }
}
''',
    'com/android/internal/os/ZygoteInit.java': '''package com.android.internal.os;
/** AOSP: zygoteInit -> RuntimeInit.applicationInit -> findStaticMain(startClass) -> a MethodAndArgsCaller running
 *  <startClass>.main(argv) (pinned).  The fixture records its arguments and returns that caller. */
public class ZygoteInit {
    public static int targetSdk;
    public static long[] disabled;
    public static Runnable zygoteInit(int targetSdkVersion, long[] disabledCompatChanges, long[] enabledCompatChanges,
            String[] argv, ClassLoader classLoader) {
        targetSdk = targetSdkVersion;
        disabled = disabledCompatChanges;
        return () -> {
            try {
                Class.forName(argv[0]).getMethod("main", String[].class).invoke(null, (Object) new String[0]);
            } catch (ReflectiveOperationException e) {
                throw new RuntimeException(e);
            }
        };
    }
}
''',
    'com/android/internal/os/BinderInternal.java': '''package com.android.internal.os;
public class BinderInternal {
    public static android.os.IBinder getContextObject() {
        throw new AssertionError("ServiceManager reached the native binder context: sServiceManager is not installed");
    }
}
''',
    'com/android/internal/util/StatLogger.java': '''package com.android.internal.util;
public class StatLogger {
    public StatLogger(String[] labels) { }
    public long getTime() { return System.nanoTime() / 1000; }
    public long logDurationStat(int event, long start) { return getTime() - start; }
}
''',
    'android/os/IBinder.java': 'package android.os;\npublic interface IBinder {\n}\n',
    'android/os/Binder.java': '''package android.os;
public class Binder implements IBinder {
    /** AOSP 17 Binder.allowBlocking returns its argument (pinned); for a local binder it may only log. */
    public static IBinder allowBlocking(IBinder binder) { return binder; }
}
''',
    'android/os/RemoteException.java': '''package android.os;
public class RemoteException extends Exception {
    public RemoteException() { }
    public RemoteException(String message) { super(message); }
    public RuntimeException rethrowFromSystemServer() { return new RuntimeException(this); }
}
''',
    'android/os/ServiceManagerNative.java': '''package android.os;
public final class ServiceManagerNative {
    public static IServiceManager asInterface(IBinder obj) {
        throw new AssertionError("ServiceManagerNative.asInterface reached: sServiceManager is not installed");
    }
}
''',
    'android/os/SystemProperties.java': '''package android.os;
public final class SystemProperties {
    public static boolean gmsContent;
    public static int getInt(String key, int def) { return def; }
    public static boolean getBoolean(String key, boolean def) {
        return "persist.nanhaiplus.gms.content".equals(key) ? gmsContent : def;
    }
}
''',
    # The chain uses production GmsM403Flags and supplies both values of its D2 prerequisite.
    'adapter/core/GmsD2Feature.java': '''package adapter.core;
public final class GmsD2Feature {
    public static boolean active;
    public static boolean enabled() { return active; }
}
''',
    'android/os/Process.java': '''package android.os;
public final class Process {
    public static final int FIRST_APPLICATION_UID = 10000;
    public static int myUid() { return 10123; }
}
''',
    'android/os/UserHandle.java': '''package android.os;
public final class UserHandle {
    public static boolean isCore(int uid) { return uid >= 0 && uid % 100000 < Process.FIRST_APPLICATION_UID; }
}
''',
    'android/os/SystemClock.java': '''package android.os;
public final class SystemClock {
    public static long uptimeMillis() { return System.nanoTime() / 1000000; }
}
''',
    'android/os/EventLogTags.java': '''package android.os;
public class EventLogTags {
    public static void writeServiceManagerStats(int callCount, int totalTime, int duration) { }
    public static void writeServiceManagerSlow(int time, String service) { }
}
''',
    'android/os/Build.java': '''package android.os;
public class Build {
    public static class VERSION_CODES { public static final int R = 30; }
}
''',
    'android/os/IServiceCallback.java': 'package android.os;\npublic interface IServiceCallback {\n}\n',
    'android/os/IClientCallback.java': 'package android.os;\npublic interface IClientCallback {\n}\n',
    'android/os/ConnectionInfo.java': 'package android.os;\npublic class ConnectionInfo {\n}\n',
    'android/os/ServiceDebugInfo.java': 'package android.os;\npublic class ServiceDebugInfo {\n}\n',
    'android/os/ServiceWithMetadata.java': '''package android.os;
/** parcelable ServiceWithMetadata { @nullable IBinder service; boolean isLazyService; } (pinned). */
public class ServiceWithMetadata {
    public IBinder service;
    public boolean isLazyService = false;
}
''',
    'android/os/Service.java': '''package android.os;
/** union Service { ServiceWithMetadata serviceWithMetadata; @nullable IBinder accessor; } in the AIDL Java backend's
 *  shape (pinned): tag constants, value constructors, getters that assert the tag. */
public final class Service {
    public static final int serviceWithMetadata = 0;
    public static final int accessor = 1;
    private final int _tag;
    private final Object _value;
    private Service(int _tag, Object _value) { this._tag = _tag; this._value = _value; }
    public int getTag() { return _tag; }
    public static Service serviceWithMetadata(ServiceWithMetadata _value) { return new Service(serviceWithMetadata, _value); }
    public ServiceWithMetadata getServiceWithMetadata() { _assertTag(serviceWithMetadata); return (ServiceWithMetadata) _value; }
    public static Service accessor(IBinder _value) { return new Service(accessor, _value); }
    public IBinder getAccessor() { _assertTag(accessor); return (IBinder) _value; }
    private void _assertTag(int tag) {
        if (getTag() != tag) {
            throw new IllegalStateException("bad access: " + _tagString(tag) + ", " + _tagString(getTag()) + " is available.");
        }
    }
    private String _tagString(int _tag) {
        switch (_tag) {
            case serviceWithMetadata: return "serviceWithMetadata";
            case accessor: return "accessor";
        }
        throw new IllegalStateException("unknown field: " + _tag);
    }
}
''',
    'adapter/core/AdapterLog.java': '''package adapter.core;
public final class AdapterLog {
    public static final java.util.List<String> lines = new java.util.ArrayList<>();
    public static void i(String tag, String msg) { }
    public static void w(String tag, String msg) { lines.add("W " + msg); }
    public static void e(String tag, String msg) { lines.add("E " + msg); }
    public static void partial(String tag, String msg) { }
}
''',
    'android/app/ActivityThread.java': '''package android.app;
/** The app's ActivityThread as OHEnvironment.ensureSystemContext uses it.  getSystemContext builds the system context
 *  once; building it reads the display service (ResourcesManager's display metrics), which is why lookupAdapter
 *  answers "display" with null while OHEnvironment's bootstrap flag is set.  The fixture records that answer. */
public final class ActivityThread {
    private static final ActivityThread CURRENT = new ActivityThread();
    private static Object sSystemContext;
    public static boolean displayProbed;
    public static Object displayAnswer;
    /** ActivityThread.main, where the app's own lookups start: records ServiceManager.sServiceManager on entry. */
    public static boolean mainRan;
    public static Object serviceManagerAtMain;
    public static void main(String[] args) {
        mainRan = true;
        try {
            java.lang.reflect.Field f = android.os.ServiceManager.class.getDeclaredField("sServiceManager");
            f.setAccessible(true);
            serviceManagerAtMain = f.get(null);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError("harness: ServiceManager.sServiceManager not readable: " + e);
        }
    }
    public static ActivityThread currentActivityThread() { return CURRENT; }
    public Object getSystemContext() {
        synchronized (ActivityThread.class) {
            if (sSystemContext == null) {
                displayProbed = true;
                displayAnswer = android.os.ServiceManager.getService("display");
                sSystemContext = new Object();
            }
            return sSystemContext;
        }
    }
    /** What a permission-enforcing Stub constructor reads. */
    public static Object currentSystemContext() { return sSystemContext; }
    /** Harness only: the next lookup is the process's first (no system context yet). */
    public static void freshProcess() { sSystemContext = null; displayProbed = false; displayAnswer = null; }
}
''',
}

OHE_FIXTURE = '''package adapter.core;
public final class OHEnvironment {
    // ---- cut from OHEnvironment.java ----
@OHE@
    // ---- fixture ----
    /** The production flag (package-private), for the harness's own display probe. */
    public static ThreadLocal<Boolean> bootstrapFlag() { return sSystemContextBootstrap; }
    /** A JVM error getAdapterBinder swallowed (it catches Throwable): a fault of the run, never a kill. */
    public static Throwable swallowedError;
    public static int permissionCheckerConstructions;
    static void logCauseChain(String tag, String what, Throwable t) {
        Throwable f = jvmError(t, java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>()));
        if (f != null && swallowedError == null) swallowedError = f;
    }
    /** An Error other than AssertionError (LinkageError, VirtualMachineError, ExceptionInInitializerError, ...) in t,
     *  its cause chain or its suppressed exceptions. */
    public static Throwable jvmError(Throwable t, java.util.Set<Throwable> seen) {
        if (t == null || !seen.add(t)) return null;
        if (t instanceof Error && !(t instanceof AssertionError)) return t;
        Throwable f = jvmError(t.getCause(), seen);
        for (Throwable s : t.getSuppressed()) {
            if (f == null) f = jvmError(s, seen);
        }
        return f;
    }
}
'''

AIDL_FIXTURE = '''package fixture.aidl;
/** The AIDL interface %(iface)s (simple name as AOSP declares it) and its Stub, for the route fixtures. */
public interface %(iface)s {
    abstract class Stub extends android.os.Binder implements %(iface)s {
    }
}
'''

ROUTE_FIXTURE = '''package %(pkg)s;
/** Route fixture: a Binder with the public static getInstance() getAdapterBinder reflects on, answering one singleton
 *  with the interface the real adapter implements (%(how)s).  Like a permission-enforcing
 *  AIDL Stub, its constructor reads the system context: it records whether it had been established. */
public final class %(cls)s extends %(base)s {
    private static %(cls)s sInstance%(initializer)s;
    public static int constructed;
    public static boolean contextAtConstruction;
    private %(cls)s() {
        constructed++;
%(construction_probe)s        contextAtConstruction = android.app.ActivityThread.currentSystemContext() != null;
    }
    public static synchronized %(cls)s getInstance() {
        if (sInstance == null) sInstance = new %(cls)s();
        return sInstance;
    }
    @Override public String toString() { return "%(fqcn)s@singleton"; }
}
'''

CHAIN_HARNESS = r'''
import adapter.core.OHEnvironment;
import android.os.IBinder;
import android.os.ServiceManager;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class Main {
    /** {name, fqcn, interface}: the AOSP names, the getAdapterBinder class their case routes to (null: none), the
     *  AIDL interface the AOSP client applies to the binder (null: a routed label no AOSP client requests). */
    static final String[][] ROUTES = @ROUTES@;
    /** STUB_NULL, the unknown names: null / ServiceNotFoundException, as AOSP answers an unpublished name. */
    static final String[] NO_ROUTE = @NO_ROUTE@;

    static int passed;
    static final List<String> failures = new ArrayList<>();
    /** A JVM error inside a failure (cause chain, suppressed): the run is a fault, never a kill. */
    static Throwable fault;

    static void noteFault(Throwable t) {
        Throwable f = OHEnvironment.jvmError(t, java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>()));
        if (f != null && fault == null) fault = f;
    }

    static void check(boolean good, String what) {
        if (good) passed++; else failures.add("CHECK " + what);
    }

    interface Probe { void run() throws Exception; }

    /** One name's checks: an AssertionError (a fixture's) is a failed check, an exception of the code under test is
     *  UNEXPECTED, unless a JVM error is in its cause chain or suppressed list (then the run is a fault); any other
     *  Throwable propagates (a fault of the run). */
    static void probe(String what, Probe p) {
        try {
            p.run();
        } catch (AssertionError e) {
            noteFault(e);
            failures.add("CHECK " + what + ": " + e.getMessage());
        } catch (Exception e) {
            noteFault(e);
            failures.add("UNEXPECTED " + what + ": " + e);
        }
    }

    static Object installed;

    /** The zygote child as OhZygoteConnection runs it, from the ServiceManager install to the end of the child branch
     *  (OhZygoteChild: those statements and the members they use, cut unchanged; the install only when its block
     *  path is the child's), then the entry it returns, up to ActivityThread.main where the app's lookups start. */
    static void install() throws Exception {
        Runnable entry = new com.android.internal.os.OhZygoteChild().child("com.example.app");
        installed = field("sServiceManager");
        check(entry != null, "child: the branch returns the ActivityThread entry");
        if (entry != null) entry.run();
        check(android.app.ActivityThread.mainRan, "child: the entry ran ActivityThread.main");
        Object atMain = android.app.ActivityThread.serviceManagerAtMain;
        check(installed != null && installed.getClass().getName().equals("adapter.core.OHServiceManager")
                && atMain == installed, "child: at ActivityThread.main ServiceManager.sServiceManager is still the "
                + "installed OHServiceManager, got " + atMain + " (after the branch: " + installed + ")");
        System.out.println("PROBE install");
    }

    /** The class implements an interface with this simple name (through superclasses and superinterfaces). */
    static boolean implementsInterface(Class<?> c, String iface) {
        if (c == null || iface == null) return false;
        for (Class<?> i : c.getInterfaces()) {
            if (i.getSimpleName().equals(iface) || implementsInterface(i, iface)) return true;
        }
        return implementsInterface(c.getSuperclass(), iface);
    }

    static Object field(String name) throws ReflectiveOperationException {
        java.lang.reflect.Field f = ServiceManager.class.getDeclaredField(name);
        f.setAccessible(true);
        return f.get(null);
    }

    static void notFound(String name, String where) throws Exception {
        check(ServiceManager.getService(name) == null, where + ": ServiceManager.getService(\"" + name + "\") is null");
        String msg = null;
        try {
            IBinder b = ServiceManager.getServiceOrThrow(name);
            msg = "returned " + b;
        } catch (ServiceManager.ServiceNotFoundException e) {
            msg = e.getMessage();
        }
        check(("No service published for: " + name).equals(msg),
                where + ": getServiceOrThrow(\"" + name + "\") throws ServiceNotFoundException, got " + msg);
        check(ServiceManager.checkService(name) == null, where + ": ServiceManager.checkService(\"" + name + "\") is null");
    }

    static void checks() throws Exception {
        install();
        Object sm = field("sServiceManager");
        check(sm != null && sm.getClass().getName().equals("adapter.core.OHServiceManager"),
                "install: ServiceManager.sServiceManager is the OHServiceManager, got " + sm);
        check(((Map<?, ?>) field("sCache")).isEmpty(), "sCache starts unseeded (bindApplication gets services = null)");
        // While OHEnvironment builds the system context, "display" answers null (always probed, before any lookup
        // that could construct its adapter).
        probe("display during the system-context bootstrap", () -> {
            OHEnvironment.bootstrapFlag().set(Boolean.TRUE);
            try {
                notFound("display", "bootstrap");
            } finally {
                OHEnvironment.bootstrapFlag().remove();
            }
            System.out.println("PROBE bootstrap display");
        });
        final String checker = "permission_checker";
        final android.os.IServiceManager manager = (android.os.IServiceManager) sm;
        for (boolean legacyContent : new boolean[] {false, true}) {
            adapter.core.GmsD2Feature.active = false;
            android.os.SystemProperties.gmsContent = legacyContent;
            String where = legacyContent ? "D2 OFF with legacy content property ON" : "D2 OFF";
            probe("permission checker before opt-in: " + where, () -> {
                notFound(checker, where);
                check(!manager.checkServiceAccess(null, checker, "find"), where + " denies find");
                check(!android.app.ActivityThread.displayProbed, where + " never bootstraps the adapter");
                check(OHEnvironment.permissionCheckerConstructions == 0,
                        where + " never constructs PermissionCheckerAdapter");
                System.out.println("PROBE permission checker " + where);
            });
        }
        adapter.core.GmsD2Feature.active = true;
        android.os.SystemProperties.gmsContent = true;
        for (String[] r : ROUTES) {
            final String name = r[0], fqcn = r[1], iface = r[2];
            probe("route \"" + name + "\"", () -> {
                String what = "route \"" + name + "\" -> " + fqcn + ": ";
                // Each route as the process's first lookup: getAdapterBinder runs the real
                // OHEnvironment.ensureSystemContext, which builds the system context under the bootstrap flag (display
                // answers null meanwhile), clears the flag, and only then is the adapter constructed.
                android.app.ActivityThread.freshProcess();
                IBinder got = ServiceManager.getService(name);
                check(android.app.ActivityThread.displayProbed && android.app.ActivityThread.displayAnswer == null,
                        what + "while the system context was built, display answered null, got "
                        + android.app.ActivityThread.displayAnswer + " (probed " + android.app.ActivityThread.displayProbed + ")");
                check(OHEnvironment.bootstrapFlag().get() == null,
                        what + "the bootstrap flag is cleared once the system context is built");
                Class<?> cls = fqcn == null ? null : Class.forName(fqcn);
                check(cls != null && cls.getField("constructed").getInt(null) == 1,
                        what + "the lookup constructed the adapter once");
                check(cls != null && cls.getField("contextAtConstruction").getBoolean(null),
                        what + "the adapter was constructed after the system context was established");
                Object want = cls == null ? null : cls.getMethod("getInstance").invoke(null);
                if (want == null) {
                    check(got != null, what + "ServiceManager.getService gives a binder (no getAdapterBinder case parsed), got null");
                } else {
                    check(got == want, what + "ServiceManager.getService is the adapter's getInstance() singleton, got " + got);
                }
                check(got != null && implementsInterface(got.getClass(), iface),
                        what + "the binder is the local " + iface + " the AOSP client's " + iface + ".Stub.asInterface "
                        + "needs, got " + (got == null ? null : got.getClass().getName()));
                Object thrown;
                try {
                    thrown = ServiceManager.getServiceOrThrow(name);
                } catch (ServiceManager.ServiceNotFoundException e) {
                    thrown = e;
                }
                check(want == null ? thrown instanceof IBinder : thrown == want,
                        what + "getServiceOrThrow is the singleton, got " + thrown);
                IBinder checked = ServiceManager.checkService(name);
                check(want == null ? checked != null : checked == want, what + "checkService is the singleton, got " + checked);
                IBinder again = ServiceManager.getService(name);
                check(again == got && again != null, what + "a second getService gives the same binder, got " + again);
                // Evidence of this route's run: the name, the binder's class and identity (and the singleton's), the
                // interface it satisfied.
                System.out.println("ROUTE name=" + name + " class=" + (got == null ? null : got.getClass().getName())
                        + " got=" + System.identityHashCode(got) + " instance=" + System.identityHashCode(want)
                        + " iface=" + (implementsInterface(got == null ? null : got.getClass(), iface) ? iface : null));
            });
        }
        probe("permission checker after opt-out", () -> {
            check(manager.checkServiceAccess(null, checker, "find"), "D2 ON allows find");
            adapter.core.GmsD2Feature.active = false;
            android.os.SystemProperties.gmsContent = true;
            notFound(checker, "D2 OFF after ON");
            check(!manager.checkServiceAccess(null, checker, "find"), "D2 OFF after ON denies find");
            check(OHEnvironment.permissionCheckerConstructions == 1,
                    "D2 OFF after ON does not construct another adapter");
            System.out.println("PROBE permission checker ON to OFF");
        });
        for (String name : NO_ROUTE) {
            probe("no route \"" + name + "\"", () -> {
                notFound(name, "no route");
                System.out.println("PROBE no-route \"" + name + "\"");
            });
        }
        check(((Map<?, ?>) field("sCache")).isEmpty(), "ServiceManager remembered nothing (sCache still empty)");
    }

    /** "passed=N failed=0" (exit 0); "passed=N failed=K CHECK|UNEXPECTED <first>" after K FAIL lines (exit 1); any
     *  other Throwable, also one getAdapterBinder swallowed, "passed=N failed=0 ERROR <error>" (exit 2). */
    public static void main(String[] ignored) {
        Throwable failure = null;
        try {
            checks();
        } catch (Throwable t) {
            failure = t;
        }
        noteFault(failure);
        synchronized (android.util.Log.thrown) {
            for (Throwable t : android.util.Log.thrown) noteFault(t);
        }
        if (OHEnvironment.swallowedError != null) fault = OHEnvironment.swallowedError;
        if (fault != null) {
            System.out.println("passed=" + passed + " failed=0 ERROR " + fault);
            System.exit(2);
        }
        if (failure instanceof AssertionError) failures.add("CHECK " + failure.getMessage());
        else if (failure != null) failures.add("UNEXPECTED " + failure);
        for (String f : failures) System.out.println("FAIL " + f);
        if (!failures.isEmpty()) {
            System.out.println("passed=" + passed + " failed=" + failures.size() + " " + failures.get(0));
            System.exit(1);
        }
        System.out.println("passed=" + passed + " failed=0");
    }
}
'''


def chain_aosp(aosp):
    """Pins and the AOSP-derived sources.  Returns (fails, generated, sources, counts)."""
    fails = []
    for path, text in CHAIN_PINS:
        p = aosp / path
        n = p.read_text(errors='replace').count(text) if p.is_file() else -1
        if n < 1:
            fails.append('FAIL pin %s: %r %s' % (path, text.strip()[:80], 'file missing' if n < 0 else 'not found'))
    for path, text in REGISTRAR_PINS:
        p = aosp / path
        if not p.is_file() or text not in p.read_text(errors='replace'):
            fails.append('FAIL registrar pin %s: %r' % (path, text.strip()[:80]))
    for path, text in SRC_PINS:
        if (ROOT / path).read_text().count(text) != 1:
            fails.append('FAIL pin %s: %r' % (path, text.strip()[:80]))
    name_fails, names = aosp_names(aosp)
    fails += name_fails
    iservicemanager, methods = aidl_interface((aosp / SM_AIDL).read_text())
    for m in ('getService', 'getService2', 'checkService', 'checkService2'):
        if m not in methods:
            fails.append('FAIL IServiceManager.aidl: no %s in %s' % (m, methods))
    if 'DUMP_FLAG_PRIORITY_ALL' not in iservicemanager or 'class CallerContext' not in iservicemanager:
        fails.append('FAIL IServiceManager.aidl: constants / CallerContext not generated')
    sources = {OSM: (ROOT / SM).read_text(), ASM: (aosp / SERVICE_MANAGER).read_text(), ZYG: (ROOT / ZYGOTE).read_text(),
               OHE_SRC: (ROOT / OHE).read_text()}
    idx = index_sources(ROOT)
    ifaces = {}

    def adapter_iface(fqcn):
        if fqcn not in ifaces:
            ifaces[fqcn] = adapter_interface(idx, fqcn)
        return ifaces[fqcn]
    counts = {'aosp_pins': len(CHAIN_PINS), 'registrar_pins': len(REGISTRAR_PINS), 'name_pins': len(NAME_SOURCES),
              'cross_file': sum(1 for e in NAME_SOURCES if len(e) == 5), 'src_pins': len(SRC_PINS) + 1,
              'methods': len(methods)}
    return fails, {'IServiceManager': iservicemanager, 'names': names, 'adapter_iface': adapter_iface}, sources, counts


def java_str(s):
    return 'null' if s is None else json.dumps(s)


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([str(candidate / tool), '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'), str(Path.home() / 'aosp'),
              '~/aosp', '~/aosp'):
        if p and (Path(p) / SERVICE_MANAGER).is_file():
            return Path(p)
    return None


CHAIN_SUMMARY = re.compile(r'^passed=(\d+) failed=(\d+)( .*)?$', re.M)


# The harness's checks: the child flow (3) + install + sCache unseeded + the display bootstrap probe (3) + sCache still empty; ROUTE_CHECKS
# per route; 3 per no-route name. The permission checker probes add twelve checks before opt-in and six after it.
FIXED_CHECKS, ROUTE_CHECKS, NO_ROUTE_CHECKS = 27, 9, 3


def expected_checks(routes, no_route):
    return FIXED_CHECKS + ROUTE_CHECKS * len(routes) + NO_ROUTE_CHECKS * len(no_route)


ROUTE_LINE = re.compile(r'^ROUTE name=(\S*) class=(\S+) got=(\d+) instance=(\d+) iface=(\S+)$')


def evidence(stdout, routes, no_route):
    """'' when the run printed exactly one ROUTE line per expected route -- its name, the routed class, the same
    identity for the binder and the class's singleton, the AOSP interface -- and exactly the fixed PROBE lines;
    otherwise what is wrong."""
    lines = stdout.splitlines()
    got = []
    for l in lines:
        if l.startswith('ROUTE '):
            m = ROUTE_LINE.match(l)
            if not m or m.group(3) != m.group(4):
                return 'malformed route line %r' % l[:120]
            got.append((m.group(1), m.group(2), m.group(5)))
    want = [(n, str(f), str(i)) for n, f, i in routes]
    if sorted(got) != sorted(want) or len(set(got)) != len(got):
        return 'route lines %d (distinct %d), expected the %d routes' % (len(got), len(set(got)), len(want))
    probes = sorted(l for l in lines if l.startswith('PROBE '))
    want_probes = sorted(['PROBE install', 'PROBE bootstrap display', 'PROBE permission checker D2 OFF with legacy content property ON',
                          'PROBE permission checker D2 OFF',
                          'PROBE permission checker ON to OFF'] + ['PROBE no-route "%s"' % n for n in no_route])
    if probes != want_probes:
        return 'probe lines %s, expected %s' % (probes[:4], want_probes[:4])
    return ''


def chain_verdict(rc, stdout, expected, routes=(), no_route=()):
    """'pass' (rc 0, one summary, failed=0, no reason, no FAIL line, passed == the expected number of checks, and the
    per-route evidence lines exactly as expected); 'fail' (rc 1, one summary, failed=K>0 with K FAIL lines, reason CHECK
    or UNEXPECTED); 'error' otherwise (the harness's ERROR summary included, and a clean summary with any other passed
    count or without the evidence)."""
    sums = CHAIN_SUMMARY.findall(stdout)
    fails = [l for l in stdout.splitlines() if l.startswith('FAIL ')]
    if len(sums) == 1:
        passed, failed, reason = sums[0]
        reason = reason.strip()
        if (rc == 0 and failed == '0' and not reason and not fails and int(passed) == expected
                and not evidence(stdout, routes, no_route)):
            return 'pass'
        if rc == 1 and int(failed) > 0 and int(failed) == len(fails) and reason.startswith(('CHECK ', 'UNEXPECTED ')):
            return 'fail'
    return 'error'


def chain_run(jdk, generated, sources, java=None, javac=None):
    """Compiles the chain from `sources` and runs the harness.  Returns (status, output, parse fails, spec): status
    'pass' / 'fail' (chain_verdict), 'compile' (javac refused the sources) or 'error' (a tool or JVM fault, an
    unusable parse, the harness's ERROR summary)."""
    adapter_iface = generated['adapter_iface']
    fails, routes, no_route, guarded = chain_spec(sources[OSM], generated['names'], adapter_iface)
    spec = (routes, no_route, guarded)
    child, why = child_flow(sources[ZYG])
    if child is None:
        return 'error', 'FAIL chain: ' + why, fails, spec
    if why:
        fails.append('FAIL chain install: %s' % why)
    ohe, ohe_why = ohe_cut(sources[OHE_SRC])
    if ohe is None:
        return 'error', 'FAIL chain: ' + ohe_why, fails, spec
    if ohe_why:
        fails.append('FAIL chain bootstrap: %s' % ohe_why)
    if len(routes) < 10:
        return 'error', 'FAIL chain: only %d routes parsed from lookupAdapter' % len(routes), fails, spec
    harness = (CHAIN_HARNESS
               .replace('@ROUTES@', '{\n' + ''.join('        {%s, %s, %s},\n' % (java_str(n), java_str(f), java_str(i))
                                                    for n, f, i in routes) + '    }')
               .replace('@NO_ROUTE@', '{' + ', '.join(java_str(n) for n in no_route) + '}')
               )
    files = dict(CHAIN_FIXTURES)
    files['adapter/core/OHEnvironment.java'] = OHE_FIXTURE.replace('@OHE@', ohe)
    files['com/android/internal/os/OhZygoteChild.java'] = child
    ifaces = {i for _, _, i in routes if i}
    for fqcn in sorted({f for _, f, _ in routes if f}):
        pkg, cls = fqcn.rsplit('.', 1)
        rel = fqcn.replace('.', '/') + '.java'
        if rel in files or '$' in fqcn:
            return 'error', 'FAIL chain: route class %s collides with a fixture or is nested' % fqcn, fails, spec
        # The fixture implements what the real adapter implements (our source), so a route to the wrong adapter
        # hands the AOSP client a binder of the wrong interface.
        iface, how = adapter_iface(fqcn)
        if iface:
            ifaces.add(iface)
        base = {'stub': 'fixture.aidl.%s.Stub' % iface, 'attach': 'android.os.Binder implements fixture.aidl.%s' % iface
                }.get(how, 'android.os.Binder')
        # Its production INSTANCE is eager. Observe construction without loading the class from the probe.
        checker = fqcn == 'adapter.packagemanager.PermissionCheckerAdapter'
        files[rel] = ROUTE_FIXTURE % {
            'pkg': pkg, 'cls': cls, 'fqcn': fqcn, 'base': base, 'how': '%s %s' % (how, iface or ''),
            'initializer': ' = new PermissionCheckerAdapter()' if checker else '',
            'construction_probe': '        adapter.core.OHEnvironment.permissionCheckerConstructions++;\n'
                                  if checker else '',
        }
    for iface in sorted(ifaces):
        files['fixture/aidl/%s.java' % iface] = AIDL_FIXTURE % {'iface': iface}
    files.update({'android/os/IServiceManager.java': generated['IServiceManager'],
                  'android/os/ServiceManager.java': sources[ASM],
                  'adapter/core/GmsM403Flags.java':
                      (ROOT / 'src/framework/app-bridge/core/java/GmsM403Flags.java').read_text(),
                  'adapter/core/OHServiceManager.java': sources[OSM],
                  'Main.java': harness})
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        out = root / 'classes'
        try:
            r = subprocess.run([str(javac or jdk / 'javac'), '-J-XX:TieredStopAtLevel=1', '-nowarn', '-d', str(out)]
                               + [str(root / rel) for rel in sorted(files)], capture_output=True, text=True)
        except OSError as e:
            return 'error', 'javac launcher: %s' % e, fails, spec
        if r.returncode or not (out / 'Main.class').is_file():
            return 'compile', r.stdout + r.stderr, fails, spec
        try:
            r = subprocess.run([str(java or jdk / 'java'), '-XX:TieredStopAtLevel=1', '-XX:+UseSerialGC', '-cp', str(out),
                                'Main'], capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            return 'error', 'java launcher: %s' % e, fails, spec
    expected = expected_checks(routes, no_route)
    bad = evidence(r.stdout, routes, no_route)
    return (chain_verdict(r.returncode, r.stdout, expected, routes, no_route),
            r.stdout + r.stderr + ('rc=%d expected passed=%d evidence: %s\n' % (r.returncode, expected, bad or 'ok')),
            fails, spec)


def install_wrap_mutation(text):
    """The install statements wrapped, unchanged, in an extra condition inside the child branch."""
    cut, _ = install_cut(text)
    return ('install wrapped in `if (pid != 0)` inside the child branch', ZYG, cut + '\n',
            '                if (pid != 0) {\n' + cut + '\n                }\n')


RESET_GATE = ('        if (RESET_AFTER_INSTALL) {\n            try {\n'
              '                java.lang.reflect.Field sm = android.os.ServiceManager.class'
              '.getDeclaredField("sServiceManager");\n'
              '                sm.setAccessible(true);\n                sm.set(null, null);\n'
              '            } catch (ReflectiveOperationException e) {\n                Log.e(TAG, "mutant", e);\n'
              '            }\n        }\n')
DIAG_FIELD = '    static boolean DIAG_TARGET_SDK = true;\n'
RESOLVE_HEAD = '    private static int resolveTargetSdk(String bundleName) {\n'


def static_gate_mutations(text):
    """A static flag gating a reset of sServiceManager in resolveTargetSdk (a helper the child calls after the
    install), the flag set true by a static block, or by its declaration initializer."""
    a = text.index(DIAG_FIELD)
    z = text.index(RESOLVE_HEAD, a) + len(RESOLVE_HEAD)
    between = text[a + len(DIAG_FIELD):z - len(RESOLVE_HEAD)]
    old = text[a:z]
    block = DIAG_FIELD + ('    static boolean RESET_AFTER_INSTALL;\n\n    static {\n        RESET_AFTER_INSTALL = true;\n    }\n'
                          + between + RESOLVE_HEAD + RESET_GATE)
    decl = DIAG_FIELD + '    static boolean RESET_AFTER_INSTALL = true;\n' + between + RESOLVE_HEAD + RESET_GATE
    return [('a static block sets a flag that makes a helper reset sServiceManager after the install', ZYG, old, block),
            ('a static field initializer sets that flag', ZYG, old, decl)]


def install_comment_mutations(text):
    """The install statements, unchanged, inside a block comment, and behind line comments."""
    cut, _ = install_cut(text)
    return [('install inside a block comment', ZYG, cut + '\n', '                /*\n' + cut + '\n                */\n'),
            ('install behind line comments', ZYG, cut + '\n', ''.join('//' + l + '\n' for l in cut.split('\n')))]


def last_route_mutation(text):
    """The switch's last getAdapterBinder case changed to `return null;` (computed: a later route moves it)."""
    _, groups = lookup_switch(text)
    last = [g for g in groups if g[1] == 'route'][-1]
    stmt = 'return getAdapterBinder("%s");' % last[2]
    return ('last route case "%s" returns null' % last[0][-1], OSM, '                ' + stmt + '\n',
            '                return null;\n')


GET_SERVICE_CACHE = ('            if (service != null) {\n                return service;\n            } else {\n'
                     '                return Binder.allowBlocking(rawGetService(name));\n            }\n')
INSTANCE = '            Object inst = cls.getMethod("getInstance").invoke(null);\n'

# Mutants of the chain: each must be KILLED by the harness (a CHECK or UNEXPECTED verdict of a completed JVM run).
CHAIN_MUTATIONS = [
    ('permission_checker discovered with content OFF', OSM,
     '            case "permission_checker":\n                if (!GmsM403Flags.content()) return null;\n',
     '            case "permission_checker":\n'),
    ('getService2 returns null', OSM, '        return wrapService(getService(name));\n', '        return null;\n'),
    ('wrapService drops the binder', OSM, '        swm.service = binder;\n', '        swm.service = null;\n'),
    ('getService skips lookupAdapter', OSM, '        IBinder b = lookupAdapter(name);\n', '        IBinder b = null;\n'),
    ('case "wallpaper" returns null (mid-switch)', OSM,
     '            case "wallpaper":\n                return getAdapterBinder("adapter.wallpaper.WallpaperManagerAdapter");\n',
     '            case "wallpaper":\n                return null;\n'),
    # last_route_mutation(...) and install_wrap_mutation(...) are appended at run time.
    ('getAdapterBinder swallows to null', OSM, INSTANCE,
     INSTANCE + '            if (inst != null) throw new IllegalStateException("mutant");\n'),
    ('AOSP rawGetService returns null', ASM, '        return binder;\n    }\n}', '        return null;\n    }\n}'),
    ('AOSP getService caches a stale null', ASM, GET_SERVICE_CACHE,
     '            if (service != null || sCache.containsKey(name)) {\n                return service;\n            } else {\n'
     '                IBinder fetched = Binder.allowBlocking(rawGetService(name));\n'
     '                sCache.put(name, fetched);\n                return fetched;\n            }\n'),
    ('AOSP getService answers a cache miss with the cache\'s null', ASM,
     '                return Binder.allowBlocking(rawGetService(name));\n',
     '                rawGetService(name);\n                return service;\n'),
    ('AOSP getServiceOrThrow never throws', ASM, '            throw new ServiceNotFoundException(name);\n',
     '            return binder;\n'),
    ('case "virtualdevice" renamed "virtual_device"', OSM, '            case "virtualdevice":\n',
     '            case "virtual_device":\n'),
    ('display bootstrap guard deleted', OSM, DISPLAY_GUARD,
     '                return getAdapterBinder("adapter.window.DisplayManagerAdapter");\n'),
    ('getAdapterBinder ensures the system context after getInstance', OSM,
     '        OHEnvironment.ensureSystemContext();\n        try {\n            Class<?> cls = Class.forName(fqcn);\n' + INSTANCE,
     '        try {\n            Class<?> cls = Class.forName(fqcn);\n' + INSTANCE
     + '            OHEnvironment.ensureSystemContext();\n'),
    ('activity and activity_task adapters swapped', OSM,
     '            case "activity":\n                return getAdapterBinder("adapter.activity.ActivityManagerAdapter");\n'
     '            case "activity_task":\n                return getAdapterBinder("adapter.activity.ActivityTaskManagerAdapter");\n',
     '            case "activity":\n                return getAdapterBinder("adapter.activity.ActivityTaskManagerAdapter");\n'
     '            case "activity_task":\n                return getAdapterBinder("adapter.activity.ActivityManagerAdapter");\n'),
    ('the child clears sServiceManager after the install', ZYG, INSTALL_TO,
     INSTALL_TO + '                f.set(null, null);\n'),
    ('ensureSystemContext never clears the bootstrap flag', OHE_SRC, '            sSystemContextBootstrap.remove();\n', ''),
    ('a helper called after the install (resolveTargetSdk) sets sServiceManager to null', ZYG,
     '    private static int resolveTargetSdk(String bundleName) {\n',
     '    private static int resolveTargetSdk(String bundleName) {\n'
     '        try {\n'
     '            java.lang.reflect.Field sm = android.os.ServiceManager.class.getDeclaredField("sServiceManager");\n'
     '            sm.setAccessible(true);\n            sm.set(null, null);\n'
     '        } catch (ReflectiveOperationException e) {\n            Log.e(TAG, "mutant", e);\n        }\n'),
    ('install leaves sServiceManager unset', ZYG, '                        .getConstructor().newInstance();\n',
     '                        .getConstructor().newInstance() == null ? null : null;\n'),
]

# Injected faults with a known verdict: JVM errors (thrown, or swallowed by getAdapterBinder) and missing launchers are
# ERROR, never a kill; a behaviour change is KILLED; no change SURVIVED.  (name, target, old, new, launchers, verdict)
RUNNER_SELFTEST = [
    ('NoClassDefFoundError thrown by OHServiceManager.getService', OSM, '        IBinder b = lookupAdapter(name);\n',
     '        if (name.isEmpty()) throw new NoClassDefFoundError("injected");\n        IBinder b = lookupAdapter(name);\n',
     {}, 'ERROR'),
    ('VerifyError thrown by AOSP getServiceOrThrow', ASM, '        final IBinder binder = getService(name);\n',
     '        if (name.isEmpty()) throw new VerifyError("injected");\n        final IBinder binder = getService(name);\n',
     {}, 'ERROR'),
    ('ExceptionInInitializerError swallowed by getAdapterBinder', OSM, INSTANCE,
     '            if (fqcn.endsWith(".WallpaperManagerAdapter")) throw new ExceptionInInitializerError("injected");\n'
     + INSTANCE, {}, 'ERROR'),
    ('LinkageError in a swallowed cause chain', OSM, INSTANCE,
     '            if (fqcn.endsWith(".WallpaperManagerAdapter")) throw new RuntimeException(new LinkageError("injected"));\n'
     + INSTANCE, {}, 'ERROR'),
    ('RuntimeException caused by a LinkageError thrown by OHServiceManager.getService', OSM,
     '        IBinder b = lookupAdapter(name);\n',
     '        if (name.isEmpty()) throw new RuntimeException(new LinkageError("injected"));\n'
     '        IBinder b = lookupAdapter(name);\n', {}, 'ERROR'),
    ('LinkageError suppressed in an exception thrown by OHServiceManager.getService', OSM,
     '        IBinder b = lookupAdapter(name);\n',
     '        if (name.isEmpty()) { RuntimeException e = new IllegalStateException("injected");'
     ' e.addSuppressed(new LinkageError("injected")); throw e; }\n        IBinder b = lookupAdapter(name);\n', {}, 'ERROR'),
    ('LinkageError in a RemoteException that AOSP getService catches and logs', OSM,
     '        IBinder b = lookupAdapter(name);\n',
     '        if (name.isEmpty()) throw (RemoteException) new RemoteException("injected")'
     '.initCause(new LinkageError("injected"));\n        IBinder b = lookupAdapter(name);\n', {}, 'ERROR'),
    ('a static initializer the cut cannot carry (in a nested class) writes a copied static field', ZYG, DIAG_FIELD,
     DIAG_FIELD + '\n    private static final class DiagDefaults {\n        static {\n            DIAG_TARGET_SDK = false;\n'
     '        }\n    }\n', {}, 'ERROR'),
    ('missing Java launcher', OSM, INSTANCE, INSTANCE, {'java': Path('/nonexistent/java')}, 'ERROR'),
    ('a launcher printing only the expected clean summary', OSM, INSTANCE, INSTANCE, {'java': 'SUMMARY'}, 'ERROR'),
    ('a launcher printing the expected summary with one route line twice', OSM, INSTANCE, INSTANCE, {'java': 'DUP'},
     'ERROR'),
    ('a launcher that exits 0 printing only "passed=0 failed=0"', OSM, INSTANCE, INSTANCE, {'java': 'ZERO'}, 'ERROR'),
    ('missing javac launcher', OSM, INSTANCE, INSTANCE, {'javac': Path('/nonexistent/javac')}, 'ERROR'),
    ('a behaviour change', ASM, '            super("No service published for: " + name);\n',
     '            super("No service published for " + name);\n', {}, 'KILLED'),
    ('no change', OSM, INSTANCE, INSTANCE, {}, 'SURVIVED'),
]
VERDICT = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}


def chain_mutants(jdk, generated, sources, java, spec):
    """Runs CHAIN_MUTATIONS and RUNNER_SELFTEST.  Returns the number of problems (non-KILLED mutants, wrong verdicts)."""
    mutations = (CHAIN_MUTATIONS + [last_route_mutation(sources[OSM]), install_wrap_mutation(sources[ZYG])]
                 + install_comment_mutations(sources[ZYG]) + static_gate_mutations(sources[ZYG]))

    def apply(target, old, new):
        n = sources[target].count(old)
        if n != 1:
            return None, 'anchor found %d times' % n
        mutated = dict(sources)
        mutated[target] = sources[target].replace(old, new)
        return mutated, ''

    def reason_of(output):
        return next((l for l in output.splitlines() if l.startswith(('passed=', 'FAIL chain', 'javac launcher',
                                                                       'java launcher')) or 'error:' in l), '')

    def one(m):
        name, target, old, new = m
        mutated, why = apply(target, old, new)
        if mutated is None:
            return name, 'ERROR', why
        status, output, _, _ = chain_run(jdk, generated, mutated, java=java)
        return name, VERDICT.get(status, 'ERROR'), reason_of(output)

    counts = {'KILLED': 0, 'NOCOMPILE': 0, 'SURVIVED': 0, 'ERROR': 0}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, verdict, reason in pool.map(one, mutations):
            counts[verdict] += 1
            print('CHAIN MUTATION %s %s%s' % (verdict, name, ('  [%s]' % reason[:160]) if reason else ''))
    print('chain mutations: ' + ', '.join('%s=%d' % kv for kv in counts.items()) + ' of %d' % len(mutations))

    with tempfile.TemporaryDirectory() as tools_dir:
        # A launcher that "succeeds" without running anything: exit 0 and a clean footer with zero checks.
        routes, no_route, _ = spec
        n, f, i = routes[0]
        fakes = {'ZERO': 'echo "passed=0 failed=0"\n',
                 'SUMMARY': 'echo "passed=%d failed=0"\n' % expected_checks(routes, no_route),
                 'DUP': 'echo "ROUTE name=%s class=%s got=1 instance=1 iface=%s"\n' % (n, f, i) * 2
                        + 'echo "passed=%d failed=0"\n' % expected_checks(routes, no_route)}
        launchers = {}
        for key, body in fakes.items():
            launchers[key] = Path(tools_dir) / key / 'java'
            launchers[key].parent.mkdir()
            launchers[key].write_text('#!/bin/sh\n' + body + 'exit 0\n')
            launchers[key].chmod(0o755)

        def injected(case):
            name, target, old, new, tools, expected = case
            mutated, why = apply(target, old, new)
            if mutated is None:
                return name, expected, 'BADPAT', why
            launcher = launchers.get(tools.get('java'), tools.get('java'))
            status, output, _, _ = chain_run(jdk, generated, mutated, java=launcher, javac=tools.get('javac'))
            return name, expected, VERDICT.get(status, 'ERROR'), reason_of(output)

        with ThreadPoolExecutor(max_workers=4) as pool:
            selftest = list(pool.map(injected, RUNNER_SELFTEST))
    good = 0
    for name, expected, verdict, reason in selftest:
        good += verdict == expected
        print('RUNNER %s %s: %s (expected %s)  [%s]' % ('OK' if verdict == expected else 'WRONG', name, verdict,
                                                         expected, reason[:140]))
    print('runner self-check: %d/%d as expected' % (good, len(RUNNER_SELFTEST)))
    return (len(mutations) - counts['KILLED']) + (len(RUNNER_SELFTEST) - good)


def chain_check(selftest, inject_tool_failure):
    """The chain mode.  Returns the list of failures."""
    aosp = aosp_root()
    if aosp is None:
        return ['FAIL chain: set AOSP_ROOT to the AOSP 17 tree containing %s' % SERVICE_MANAGER]
    fails, generated, sources, counts = chain_aosp(aosp)
    if fails:
        return fails
    jdk = find_jdk(aosp)
    if jdk is None:
        return ['FAIL chain: no working JDK (java and javac); set JAVA_HOME']
    status, output, parse_fails, (routes, no_route, guarded) = chain_run(jdk, generated, sources)
    print('chain: %d routes through ServiceManager.getService / getServiceOrThrow / checkService -> OHServiceManager'
          '.getService2 / checkService2 -> lookupAdapter -> getAdapterBinder; %d no-route names (%s); guarded: %s; '
          'names / interfaces: %d AOSP client sites (%d with the interface applied in another file; %d registrar '
          'pins); pins: %d AOSP + %d production; IServiceManager methods: %d; expected checks: %d'
          % (len(routes), len(no_route), ', '.join(repr(n) for n in no_route), ', '.join(guarded) or 'none',
             counts['name_pins'], counts['cross_file'], counts['registrar_pins'], counts['aosp_pins'],
             counts['src_pins'], counts['methods'], expected_checks(routes, no_route)))
    print(output, end='')
    fails = list(parse_fails)
    if status != 'pass':
        fails.append('FAIL chain run: %s' % status)
    if selftest and not fails:
        problems = chain_mutants(jdk, generated, sources, Path('/nonexistent/java') if inject_tool_failure else None,
                                 (routes, no_route, guarded))
        if problems:
            fails.append('FAIL chain self-test: %d mutants not KILLED / runner verdicts wrong' % problems)
    return fails


def main():
    a = sys.argv[1:]
    fails, n = source_check(ROOT)
    passed = n - len(fails)
    if '--jar' in a:
        jar = a[a.index('--jar') + 1]
        dexdump = a[a.index('--dexdump') + 1] if '--dexdump' in a else (shutil.which('dexdump') or 'dexdump')
        f2, n2 = dex_check(ROOT, jar, dexdump)
        fails += f2
        passed += n2 - len(f2)
    for f in fails:
        print(f)
    print('routes: %d; passed=%d failed=%d' % (len(routes(ROOT)), passed, len(fails)))
    if '--selftest-mutations' in a:
        survived = 0
        for name, f, old, new in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                shutil.copytree(ROOT / BRIDGE, td / BRIDGE)
                s = (td / f).read_text()
                if s.count(old) != 1:
                    print('MUTATION BADPAT %s (%d)' % (name, s.count(old)))
                    survived += 1
                    continue
                (td / f).write_text(s.replace(old, new))
                f2, _ = source_check(td)
                survived += 0 if f2 else 1
                print('MUTATION %s %s%s' % ('KILLED  ' if f2 else 'SURVIVED', name, ('  <- ' + f2[0][:100]) if f2 else ''))
        print('mutations: %d/%d killed' % (len(MUTATIONS) - survived, len(MUTATIONS)))
        fails += ['survivor'] * survived
        wrong = 0
        for name, f, old, new in SOURCE_SELFTEST:
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                shutil.copytree(ROOT / BRIDGE, td / BRIDGE)
                s = (td / f).read_text()
                if s.count(old) != 1:
                    print('SOURCE SELFTEST BADPAT %s (%d)' % (name, s.count(old)))
                    wrong += 1
                    continue
                (td / f).write_text(s.replace(old, new))
                f2, _ = source_check(td)
                wrong += 1 if f2 else 0
                print('SOURCE SELFTEST %s %s%s' % ('WRONG' if f2 else 'OK', name, ('  <- ' + f2[0][:100]) if f2 else ''))
        print('source self-check: %d/%d accepted' % (len(SOURCE_SELFTEST) - wrong, len(SOURCE_SELFTEST)))
        fails += ['source self-check'] * wrong
    chain_fails = chain_check('--selftest-mutations' in a, '--inject-tool-failure' in a)
    for f in chain_fails:
        print(f)
    fails += chain_fails
    print('host_service_routes_test:', 'PASS' if not fails else 'FAIL')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
