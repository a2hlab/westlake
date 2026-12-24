#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host + mutation tests for r5d:
1. InProcessActivityStarter.isBareOhLauncherResume(): preserves stacked activities above
   a singleTask/singleInstance root on bare OH isNewWant launcher-resume while preserving
   A_CLEAR_TOP_REUSE for in-app starts, CLEAR_TOP/CLEAR_TASK, deep-links, extras, and custom actions.
2. ActivityClientControllerAdapter.closeOhActivity(): marks non-inProcess root tasks
   finishRequested + terminateRequested upon accepted session/headless/AMS termination so an
   immediate finish()-before-startActivity(NEW_TASK) trampoline (e.g. Zoom) cannot reuse the
   doomed task as a no-op A_FRONT.
3. AppSchedulerBridge.resolveInitialBindProcessName() + AndroidPackageResolver.queryUniformLauncherSubProcess():
   adopts a uniform enabled MAIN+LAUNCHER same-package sub-process (e.g. Google ":googleapp")
   while never altering GMS/GSF/Vending triad, default-process apps, mixed launcher processes,
   or disabled launcher components.
4. Bionic dirent.cpp.patch & Conscrypt native_crypto.cc.patch + apply_aosp_native_patches.sh
   registration & C++ semantic checks (ICU dir remap & EVP_CIPHER_CTX poison reset).
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

STARTER_REL = "src/framework/app-bridge/activity/java/InProcessActivityStarter.java"
ACC_REL = "src/framework/app-bridge/activity/java/ActivityClientControllerAdapter.java"
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
APR_REL = "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"
DIRENT_PATCH_REL = "src/aosp_patches/bionic/libc/bionic/dirent.cpp.patch"
CONSCRYPT_PATCH_REL = "src/aosp_patches/external/conscrypt/common/src/jni/main/cpp/conscrypt/native_crypto.cc.patch"
APPLY_SH_REL = "build/inner/apply_aosp_native_patches.sh"


def extract_method(source: str, signature_prefix: str) -> str:
    idx = source.find(signature_prefix)
    if idx < 0:
        raise RuntimeError(f"method not found: {signature_prefix}")
    line_start = source.rfind("\n", 0, idx) + 1
    brace_start = source.find("{", idx)
    if brace_start < 0:
        raise RuntimeError(f"missing opening brace for: {signature_prefix}")
    depth = 0
    in_str = False
    in_chr = False
    in_line = False
    in_blk = False
    i = brace_start
    n = len(source)
    while i < n:
        c = source[i]
        nxt = source[i + 1] if i + 1 < n else ""
        if in_line:
            if c == "\n":
                in_line = False
        elif in_blk:
            if c == "*" and nxt == "/":
                in_blk = False
                i += 1
        elif in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif in_chr:
            if c == "\\":
                i += 1
            elif c == "'":
                in_chr = False
        else:
            if c == "/" and nxt == "/":
                in_line = True
                i += 1
            elif c == "/" and nxt == "*":
                in_blk = True
                i += 1
            elif c == '"':
                in_str = True
            elif c == "'":
                in_chr = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return source[line_start : i + 1]
        i += 1
    raise RuntimeError(f"unterminated method: {signature_prefix}")


def find_javac():
    for candidate in [shutil.which("javac"), "/usr/lib/jvm/java-17-openjdk-amd64/bin/javac",
                      "/usr/lib/jvm/java-21-openjdk-amd64/bin/javac"]:
        if candidate and Path(candidate).exists():
            return Path(candidate)
    raise RuntimeError("javac not found")


def build_and_run_java(sources: dict) -> None:
    javac = find_javac()
    java = javac.parent / "java"

    matches_fn = extract_method(sources[STARTER_REL], "private static boolean matchesTaskRoot(")
    bare_fn = extract_method(sources[STARTER_REL], "static boolean isBareOhLauncherResume(")
    same_fn = extract_method(sources[STARTER_REL], "private static boolean sameIntentFilter(")
    close_fn = extract_method(sources[ACC_REL], "private boolean closeOhActivity(IBinder token, int code)")
    resolve_proc_fn = extract_method(sources[ASB_REL], "static String resolveInitialBindProcessName(")
    uniform_fn = extract_method(sources[APR_REL], "public static String queryUniformLauncherSubProcess(")
    valid_sub_fn = extract_method(sources[APR_REL], "static boolean isValidSamePackageSubProcess(")

    # Ensure startIntoTask wires isBareOhLauncherResume before LAUNCH_SINGLE_TASK clear-top
    start_into = extract_method(sources[STARTER_REL], "private static int startIntoTask(TaskRecord task, StartRequest req, int flags, boolean reused,\n            boolean inTaskMode, boolean addingToTask, IBinder caller, String how,\n            boolean frontByOh)")
    idx_bare = start_into.find("isBareOhLauncherResume(frontByOh")
    idx_st = start_into.find("|| launchMode == ActivityInfo.LAUNCH_SINGLE_TASK")
    if idx_bare < 0 or idx_st < 0 or idx_bare > idx_st:
        raise AssertionError("BEHAVIOR_FAIL STARTER_WIRE: isBareOhLauncherResume must precede LAUNCH_SINGLE_TASK clear-top")

    # Ensure ensureBindApplicationLocked wires resolveInitialBindProcessName
    asb_src = sources[ASB_REL]
    if "resolveInitialBindProcessName(bundleName, processNameForBind)" not in asb_src:
        raise AssertionError("BEHAVIOR_FAIL ASB_WIRE: ensureBindApplicationLocked must call resolveInitialBindProcessName")

    # Verify native patches and registration
    dirent_patch = sources[DIRENT_PATCH_REL]
    for needle in (
        'strcmp(path, "/system/usr/icu") == 0',
        'strcmp(path, "/system/usr/icu/") == 0',
        'strcmp(path, "/apex/com.android.i18n/etc/icu") == 0',
        'strcmp(path, "/apex/com.android.i18n/etc/icu/") == 0',
        '"/system/android/etc/icu"',
        "access(kOhAndroidIcuDir, R_OK | X_OK) == 0",
        "path = __oh_remap_icu_dir(path);",
    ):
        if needle not in dirent_patch:
            raise AssertionError(f"BEHAVIOR_FAIL DIRENT_PATCH: missing {needle!r}")

    conscrypt_patch = sources[CONSCRYPT_PATCH_REL]
    for needle in (
        "EVP_CipherFinal_ex(ctx, out + outOffset, &outl)",
        "throwExceptionFromBoringSSLError",
        "if (!EVP_CipherInit_ex(ctx, nullptr, nullptr, nullptr, nullptr, -1))",
        "ERR_clear_error();",
    ):
        if needle not in conscrypt_patch:
            raise AssertionError(f"BEHAVIOR_FAIL CONSCRYPT_PATCH: missing {needle!r}")

    apply_sh = sources[APPLY_SH_REL]
    if '"bionic/libc/bionic/dirent.cpp.patch"' not in apply_sh:
        raise AssertionError("BEHAVIOR_FAIL APPLY_SH: dirent.cpp.patch not registered in apply_aosp_native_patches.sh")
    if '"external/conscrypt/common/src/jni/main/cpp/conscrypt/native_crypto.cc.patch"' not in apply_sh:
        raise AssertionError("BEHAVIOR_FAIL APPLY_SH: native_crypto.cc.patch not registered in apply_aosp_native_patches.sh")

    with tempfile.TemporaryDirectory(prefix="r5d-host-") as td:
        tmp = Path(td)
        stubs = {
            "android/os/IBinder.java": "package android.os; public class IBinder {}",
            "android/os/Bundle.java": """package android.os;
import java.util.*;
public class Bundle {
    private final Map<String, Object> m = new HashMap<>();
    public void putString(String k, String v) { m.put(k, v); }
    public boolean isEmpty() { return m.isEmpty(); }
}
""",
            "android/net/Uri.java": """package android.net;
public class Uri {
    public final String s;
    public Uri(String s) { this.s = s; }
    public static Uri parse(String s) { return new Uri(s); }
    public boolean equals(Object o) { return (o instanceof Uri) && java.util.Objects.equals(s, ((Uri) o).s); }
    public int hashCode() { return java.util.Objects.hashCode(s); }
}
""",
            "android/content/ComponentName.java": """package android.content;
import java.util.Objects;
public class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
    public boolean equals(Object o) {
        if (!(o instanceof ComponentName)) return false;
        ComponentName c = (ComponentName) o;
        return Objects.equals(pkg, c.pkg) && Objects.equals(cls, c.cls);
    }
    public int hashCode() { return Objects.hash(pkg, cls); }
}
""",
            "android/content/Intent.java": """package android.content;
import android.net.Uri;
import android.os.Bundle;
import java.util.*;
public class Intent {
    public static final String ACTION_MAIN = "android.intent.action.MAIN";
    public static final String CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER";
    public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;
    public static final int FLAG_ACTIVITY_CLEAR_TOP = 0x04000000;
    public static final int FLAG_ACTIVITY_CLEAR_TASK = 0x00008000;
    private String action, type, pkg;
    private Uri data;
    private ComponentName component;
    private Bundle extras;
    private final Set<String> categories = new HashSet<>();
    public Intent() {}
    public Intent(String action) { this.action = action; }
    public Intent(Intent o) {
        this.action = o.action; this.type = o.type; this.pkg = o.pkg;
        this.data = o.data; this.component = o.component;
        this.extras = o.extras; this.categories.addAll(o.categories);
    }
    public Intent setAction(String a) { this.action = a; return this; }
    public String getAction() { return action; }
    public Intent setData(Uri d) { this.data = d; return this; }
    public Uri getData() { return data; }
    public Intent setType(String t) { this.type = t; return this; }
    public String getType() { return type; }
    public Intent setComponent(ComponentName c) { this.component = c; return this; }
    public ComponentName getComponent() { return component; }
    public Intent setPackage(String p) { this.pkg = p; return this; }
    public String getPackage() { return pkg; }
    public Intent getSelector() { return null; }
    public Intent addCategory(String c) { categories.add(c); return this; }
    public Bundle getExtras() { return extras; }
    public Intent putExtras(Bundle b) { this.extras = b; return this; }
    public boolean filterEquals(Intent o) {
        if (o == null) return false;
        return Objects.equals(action, o.action) && Objects.equals(data, o.data)
            && Objects.equals(type, o.type) && Objects.equals(pkg, o.pkg)
            && Objects.equals(component, o.component) && Objects.equals(categories, o.categories);
    }
}
""",
            "android/content/pm/ApplicationInfo.java": """package android.content.pm;
public class ApplicationInfo {
    public String packageName;
    public String processName;
    public boolean enabled = true;
}
""",
            "android/content/pm/ActivityInfo.java": """package android.content.pm;
public class ActivityInfo {
    public String packageName;
    public String name;
    public String processName;
    public String targetActivity;
    public boolean enabled = true;
    public ApplicationInfo applicationInfo;
}
""",
            "android/content/pm/PackageParser.java": """package android.content.pm;
import java.util.*;
public class PackageParser {
    public static class ActivityIntentInfo {
        public final Set<String> actions = new HashSet<>();
        public final Set<String> categories = new HashSet<>();
        public boolean hasAction(String a) { return actions.contains(a); }
        public boolean hasCategory(String c) { return categories.contains(c); }
    }
    public static class Activity {
        public String className;
        public ActivityInfo info;
        public List<ActivityIntentInfo> intents = new ArrayList<>();
    }
    public static class Package {
        public String packageName;
        public ApplicationInfo applicationInfo;
        public List<Activity> activities = new ArrayList<>();
    }
}
""",
            "android/app/Activity.java": """package android.app;
import android.content.ComponentName;
public class Activity {
    public ComponentName cn;
    public ComponentName getComponentName() { return cn; }
}
""",
            "android/app/ActivityThread.java": """package android.app;
import android.os.IBinder;
public class ActivityThread {
    public static String pkg = "us.zoom.videomeetings";
    public static Activity act;
    public static String currentPackageName() { return pkg; }
    public static ActivityThread currentActivityThread() { return new ActivityThread(); }
    public Activity getActivity(IBinder t) { return act; }
}
""",
            "adapter/core/AdapterLog.java": """package adapter.core;
public class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m, Throwable... e) {}
    public static void e(String t, String m, Throwable... e) {}
    public static void partial(String t, String m) {}
}
""",
            "adapter/core/OhTokenRegistry.java": """package adapter.core;
import android.os.IBinder;
import java.util.*;
public class OhTokenRegistry {
    public static final Map<IBinder, Long> map = new HashMap<>();
    public static void markDestroying(IBinder t) {}
    public static Long findOhToken(IBinder t) { return map.get(t); }
}
""",
            "adapter/packagemanager/PackageManagerAdapter.java": """package adapter.packagemanager;
public class PackageManagerAdapter {
    public static Object packageReadRoute() { return null; }
}
""",
            "adapter/window/WindowSessionAdapter.java": """package adapter.window;
import android.content.Intent;
public class WindowSessionAdapter {
    public static int sessionRc = -1;
    public static int headlessRc = -1;
    public static int terminateSession(int sid, int code) { return sessionRc; }
    public static int terminateSessionWithResult(int sid, int code, Intent d) { return sessionRc; }
    public static int terminateUnconnectedSession(long oh, String pkg, String ab, int code) { return headlessRc; }
    public static int terminateUnconnectedSessionWithResult(long oh, String pkg, String ab, int code, Intent d) { return headlessRc; }
}
""",
            "adapter/activity/CrossProcessResultBridge.java": """package adapter.activity;
import android.content.Intent;
import android.os.IBinder;
public class CrossProcessResultBridge {
    public static Intent takeFinishResult(IBinder t) { return null; }
}
""",
            "adapter/activity/PendingOhLaunchGate.java": """package adapter.activity;
import android.os.IBinder;
public class PendingOhLaunchGate {
    public static boolean canSendAmsFallback(IBinder t, long oh) { return true; }
}
""",
            "adapter/activity/TaskActivityRecord.java": """package adapter.activity;
import android.os.IBinder;
public class TaskActivityRecord {
    public final IBinder token;
    public TaskActivityRecord(IBinder t) { this.token = t; }
}
""",
            "adapter/activity/TaskRecord.java": """package adapter.activity;
import android.content.ComponentName;
import android.content.Intent;
import android.os.IBinder;
public class TaskRecord {
    public int sessionId;
    public long rootOhToken;
    public IBinder originalRootToken;
    public boolean inProcess;
    public boolean finishRequested;
    public boolean terminateRequested;
    public boolean ohTerminating;
    public ComponentName realActivity;
    public ComponentName origActivity;
    public Intent baseIntent;
    public TaskActivityRecord rootRec;
    public boolean requestFinishIfLast(TaskActivityRecord r) {
        if (r != null && r == rootRec) { finishRequested = true; return true; }
        return false;
    }
    public boolean isUsable() { return !ohTerminating && !finishRequested; }
}
""",
            "adapter/activity/AdapterTaskManager.java": """package adapter.activity;
import android.os.IBinder;
import java.util.*;
public class AdapterTaskManager {
    private static final AdapterTaskManager INST = new AdapterTaskManager();
    public static AdapterTaskManager getInstance() { return INST; }
    public final Map<IBinder, TaskRecord> tasks = new HashMap<>();
    public TaskRecord taskOf(IBinder t) { return tasks.get(t); }
    public TaskActivityRecord recordOf(IBinder t) {
        TaskRecord tr = tasks.get(t);
        return tr != null ? tr.rootRec : null;
    }
}
""",
            "adapter/packagemanager/AndroidPackageResolver.java": f"""package adapter.packagemanager;
import android.content.Intent;
import android.content.pm.PackageParser;
import java.util.*;
public class AndroidPackageResolver {{
    public static final Map<String, PackageParser.Package> pkgs = new HashMap<>();
    static PackageParser.Package getParsedPackage(String pkg, Object route) {{ return pkgs.get(pkg); }}
    public static boolean isEnabledNow(android.content.pm.ActivityInfo info) {{ return info != null && info.enabled; }}
{uniform_fn}
{valid_sub_fn}
}}
""",
            "adapter/activity/R5dHarness.java": f"""package adapter.activity;
import adapter.core.AdapterLog;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.*;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import java.util.*;
public class R5dHarness {{
    private static final String TAG = "R5dHarness";
    public static int amsRc = -1;
    private static int nativeTerminateAbilityByTokenAddr(long oh, int code) {{ return amsRc; }}
    private static int terminateAbilityWithResult(long oh, int code, Intent d) {{ return amsRc; }}

{matches_fn}
{bare_fn}
{same_fn}
{close_fn}
{resolve_proc_fn}

    static void check(boolean cond, String msg) {{
        if (!cond) {{
            System.err.println("BEHAVIOR_FAIL " + msg);
            System.exit(10);
        }}
    }}

    static PackageParser.Activity makeAct(String pkg, String name, String proc, boolean enabled,
            boolean launcher, String targetActivity) {{
        PackageParser.Activity a = new PackageParser.Activity();
        a.className = name;
        a.info = new ActivityInfo();
        a.info.packageName = pkg;
        a.info.name = name;
        a.info.processName = proc;
        a.info.enabled = enabled;
        a.info.targetActivity = targetActivity;
        if (launcher) {{
            PackageParser.ActivityIntentInfo f = new PackageParser.ActivityIntentInfo();
            f.actions.add(Intent.ACTION_MAIN);
            f.categories.add(Intent.CATEGORY_LAUNCHER);
            a.intents.add(f);
        }}
        return a;
    }}

    public static void main(String[] args) {{
        // === 1. Bare OH launcher-resume (Proton VPN singleTask preservation) ===
        ComponentName protonMain = new ComponentName("ch.protonvpn.android", "com.protonvpn.android.redesign.app.ui.MainActivity");
        ComponentName protonOther = new ComponentName("ch.protonvpn.android", "me.proton.core.auth.presentation.ui.AddAccountActivity");
        TaskRecord pt = new TaskRecord();
        pt.realActivity = protonMain;
        pt.baseIntent = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(protonMain);

        Intent bareReuse = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(protonMain);
        check(isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, pt, protonMain, bareReuse),
                "PROTON_BARE_RESUME: expected bare OH reuse to preserve stack");
        // Activity-alias root (e.g. Proton VPN RoutingActivity -> targetActivity MainActivity):
        // TaskRecord stores realActivity=MainActivity and origActivity=RoutingActivity.
        ComponentName protonAlias = new ComponentName("ch.protonvpn.android", "ch.protonvpn.android.RoutingActivity");
        TaskRecord aliasTask = new TaskRecord();
        aliasTask.realActivity = protonMain;
        aliasTask.origActivity = protonAlias;
        aliasTask.baseIntent = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(protonAlias);
        Intent aliasReuse = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(protonAlias);
        check(isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, aliasTask, protonAlias, aliasReuse),
                "PROTON_ALIAS_RESUME: expected bare OH alias reuse (origActivity) to preserve stack");
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, aliasTask, protonOther, aliasReuse),
                "PROTON_ALIAS_NON_ROOT: non-root activity must NOT match alias task");
        // In-app startActivity (frontByOh=false) MUST NOT bypass singleTask clear-top!
        check(!isBareOhLauncherResume(false, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, pt, protonMain, bareReuse),
                "PROTON_IN_APP: frontByOh=false must NOT be treated as bare OH resume");
        // Explicit CLEAR_TOP or CLEAR_TASK must NOT bypass clear-top!
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP, pt, protonMain, bareReuse),
                "PROTON_CLEAR_TOP: CLEAR_TOP must NOT be treated as bare OH resume");
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK, pt, protonMain, bareReuse),
                "PROTON_CLEAR_TASK: CLEAR_TASK must NOT be treated as bare OH resume");
        // Deep-link URI must NOT bypass clear-top (even if task baseIntent had the same URI)!
        TaskRecord uriTask = new TaskRecord();
        uriTask.realActivity = protonMain;
        Intent withUri = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(protonMain).setData(Uri.parse("protonvpn://open"));
        uriTask.baseIntent = new Intent(withUri);
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, uriTask, protonMain, withUri),
                "PROTON_DEEP_LINK: URI intent must NOT be treated as bare OH resume");
        // Extras must NOT bypass clear-top!
        Bundle ex = new Bundle(); ex.putString("k", "v");
        Intent withExtras = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(protonMain).putExtras(ex);
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, pt, protonMain, withExtras),
                "PROTON_EXTRAS: intent with extras must NOT be treated as bare OH resume");
        // Non-MAIN action must NOT bypass clear-top (even if task baseIntent had the same action)!
        TaskRecord viewTask = new TaskRecord();
        viewTask.realActivity = protonMain;
        Intent viewAct = new Intent("android.intent.action.VIEW").setComponent(protonMain);
        viewTask.baseIntent = new Intent(viewAct);
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, viewTask, protonMain, viewAct),
                "PROTON_NON_MAIN: non-MAIN action must NOT be treated as bare OH resume");
        // Different activity than root must NOT bypass clear-top!
        check(!isBareOhLauncherResume(true, true, false, Intent.FLAG_ACTIVITY_NEW_TASK, pt, protonOther, bareReuse),
                "PROTON_NON_ROOT: non-root activity must NOT be treated as bare OH resume");
        // Document intoExisting must NOT bypass!
        check(!isBareOhLauncherResume(true, true, true, Intent.FLAG_ACTIVITY_NEW_TASK, pt, protonMain, bareReuse),
                "PROTON_INTO_EXISTING: document intoExisting must NOT be treated as bare OH resume");

        // === 2. closeOhActivity marks non-inProcess root task unusable on accepted terminate (Zoom) ===
        R5dHarness h = new R5dHarness();
        // 2a. Headless RC-47 path (sessionId=0, terminateUnconnectedSession returns 0)
        IBinder zTok = new IBinder();
        TaskRecord zTask = new TaskRecord();
        zTask.sessionId = 0; zTask.rootOhToken = 0x1001L; zTask.originalRootToken = zTok;
        zTask.inProcess = false; zTask.rootRec = new TaskActivityRecord(zTok);
        AdapterTaskManager.getInstance().tasks.put(zTok, zTask);
        adapter.core.OhTokenRegistry.map.put(zTok, 0x1001L);
        adapter.window.WindowSessionAdapter.sessionRc = -1;
        adapter.window.WindowSessionAdapter.headlessRc = 0;
        amsRc = -1;
        check(h.closeOhActivity(zTok, 0), "ZOOM_HEADLESS_RC: expected closeOhActivity true");
        check(zTask.finishRequested && zTask.terminateRequested && !zTask.isUsable(),
                "ZOOM_HEADLESS_MARK: expected headless close to mark task finishRequested+terminateRequested");

        // 2b. Connected session path (sessionId>0, terminateSession returns 0)
        IBinder sTok = new IBinder();
        TaskRecord sTask = new TaskRecord();
        sTask.sessionId = 42; sTask.rootOhToken = 0x2002L; sTask.originalRootToken = sTok;
        sTask.inProcess = false; sTask.rootRec = new TaskActivityRecord(sTok);
        AdapterTaskManager.getInstance().tasks.put(sTok, sTask);
        adapter.core.OhTokenRegistry.map.put(sTok, 0x2002L);
        adapter.window.WindowSessionAdapter.sessionRc = 0;
        adapter.window.WindowSessionAdapter.headlessRc = -1;
        check(h.closeOhActivity(sTok, 0), "ZOOM_SESSION_RC: expected closeOhActivity true");
        check(sTask.finishRequested && sTask.terminateRequested && !sTask.isUsable(),
                "ZOOM_SESSION_MARK: expected session close to mark task finishRequested+terminateRequested");

        // 2c. AMS fallback path (terminateAbility returns 0)
        IBinder aTok = new IBinder();
        TaskRecord aTask = new TaskRecord();
        aTask.sessionId = 0; aTask.rootOhToken = 0x3003L; aTask.originalRootToken = aTok;
        aTask.inProcess = false; aTask.rootRec = new TaskActivityRecord(aTok);
        AdapterTaskManager.getInstance().tasks.put(aTok, aTask);
        adapter.core.OhTokenRegistry.map.put(aTok, 0x3003L);
        adapter.window.WindowSessionAdapter.sessionRc = -1;
        adapter.window.WindowSessionAdapter.headlessRc = -1;
        amsRc = 0;
        check(h.closeOhActivity(aTok, 0), "ZOOM_AMS_RC: expected closeOhActivity true");
        check(aTask.finishRequested && aTask.terminateRequested && !aTask.isUsable(),
                "ZOOM_AMS_MARK: expected AMS close to mark task finishRequested+terminateRequested");

        // 2d. Refused terminate (all routes fail -> rc != 0) MUST NOT mark task unusable!
        IBinder fTok = new IBinder();
        TaskRecord fTask = new TaskRecord();
        fTask.sessionId = 0; fTask.rootOhToken = 0x4004L; fTask.originalRootToken = fTok;
        fTask.inProcess = false; fTask.rootRec = new TaskActivityRecord(fTok);
        AdapterTaskManager.getInstance().tasks.put(fTok, fTask);
        adapter.core.OhTokenRegistry.map.put(fTok, 0x4004L);
        adapter.window.WindowSessionAdapter.sessionRc = -1;
        adapter.window.WindowSessionAdapter.headlessRc = -1;
        amsRc = -1;
        check(!h.closeOhActivity(fTok, 0), "ZOOM_REFUSED_RC: expected closeOhActivity false");
        check(!fTask.finishRequested && !fTask.terminateRequested && fTask.isUsable(),
                "ZOOM_REFUSED_KEEP: refused close must NOT poison live task");

        // === 3. Uniform launcher sub-process resolution (Google :googleapp) ===
        String gsa = "com.google.android.googlequicksearchbox";
        PackageParser.Package gsaPkg = new PackageParser.Package();
        gsaPkg.packageName = gsa;
        gsaPkg.applicationInfo = new ApplicationInfo();
        gsaPkg.applicationInfo.packageName = gsa;
        gsaPkg.applicationInfo.processName = gsa;
        // Disabled RobinEntryPointActivity in :search MUST be ignored
        gsaPkg.activities.add(makeAct(gsa, "com.google.android.apps.search.RobinEntryPointActivity", gsa + ":search", false, true, null));
        // Real target GoogleAppActivity in :googleapp (non-launcher)
        gsaPkg.activities.add(makeAct(gsa, "com.google.android.apps.search.GoogleAppActivity", gsa + ":googleapp", true, false, null));
        // Enabled launcher alias SearchActivity -> GoogleAppActivity (process inherited/resolved)
        gsaPkg.activities.add(makeAct(gsa, gsa + ".SearchActivity", gsa, true, true, "com.google.android.apps.search.GoogleAppActivity"));
        adapter.packagemanager.AndroidPackageResolver.pkgs.put(gsa, gsaPkg);
        check((gsa + ":googleapp").equals(resolveInitialBindProcessName(gsa, gsa)),
                "GSA_GOOGLEAPP: expected Google Search to bind as :googleapp");

        // Non-default process already chosen must NOT be overridden
        check((gsa + ":search").equals(resolveInitialBindProcessName(gsa, gsa + ":search")),
                "GSA_KEEP_EXPLICIT: explicit non-default process must be preserved");

        // GMS / GSF / Vending triad MUST NEVER be redirected (P27 invariant)
        for (String triad : new String[]{{"com.google.android.gms", "com.google.android.gsf", "com.android.vending"}}) {{
            PackageParser.Package tp = new PackageParser.Package();
            tp.packageName = triad;
            tp.applicationInfo = new ApplicationInfo();
            tp.applicationInfo.packageName = triad;
            tp.applicationInfo.processName = triad;
            tp.activities.add(makeAct(triad, triad + ".Main", triad + ":ui", true, true, null));
            adapter.packagemanager.AndroidPackageResolver.pkgs.put(triad, tp);
            check(triad.equals(resolveInitialBindProcessName(triad, triad)),
                    "TRIAD_IMMUTABLE: " + triad + " must never adopt launcher sub-process");
        }}

        // Mixed launcher processes (e.g. one in :a and one in :b) -> stay on default!
        String mix = "com.example.mixed";
        PackageParser.Package mixPkg = new PackageParser.Package();
        mixPkg.packageName = mix;
        mixPkg.applicationInfo = new ApplicationInfo();
        mixPkg.applicationInfo.packageName = mix;
        mixPkg.applicationInfo.processName = mix;
        mixPkg.activities.add(makeAct(mix, mix + ".A", mix + ":a", true, true, null));
        mixPkg.activities.add(makeAct(mix, mix + ".B", mix + ":b", true, true, null));
        adapter.packagemanager.AndroidPackageResolver.pkgs.put(mix, mixPkg);
        check(mix.equals(resolveInitialBindProcessName(mix, mix)),
                "MIXED_PROC: conflicting launcher sub-processes must keep default process");

        // Ordinary default-process app -> stay on default!
        String norm = "com.example.normal";
        PackageParser.Package normPkg = new PackageParser.Package();
        normPkg.packageName = norm;
        normPkg.applicationInfo = new ApplicationInfo();
        normPkg.applicationInfo.packageName = norm;
        normPkg.applicationInfo.processName = norm;
        normPkg.activities.add(makeAct(norm, norm + ".Main", norm, true, true, null));
        adapter.packagemanager.AndroidPackageResolver.pkgs.put(norm, normPkg);
        check(norm.equals(resolveInitialBindProcessName(norm, norm)),
                "NORMAL_PROC: default-process app must stay on default process");

        // Cross-package process name -> rejected!
        String foreign = "com.example.foreign";
        PackageParser.Package fPkg = new PackageParser.Package();
        fPkg.packageName = foreign;
        fPkg.applicationInfo = new ApplicationInfo();
        fPkg.applicationInfo.packageName = foreign;
        fPkg.applicationInfo.processName = foreign;
        fPkg.activities.add(makeAct(foreign, foreign + ".Main", "com.other:sub", true, true, null));
        adapter.packagemanager.AndroidPackageResolver.pkgs.put(foreign, fPkg);
        check(foreign.equals(resolveInitialBindProcessName(foreign, foreign)),
                "FOREIGN_PROC: cross-package process must be rejected");

        System.out.println("PASS R5D_ALL");
    }}
}}
"""
        }

        java_files = []
        for rel, content in stubs.items():
            p = tmp / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
            java_files.append(str(p))

        comp = subprocess.run(
            [str(javac), "--release", "17", "-d", str(tmp), *java_files],
            capture_output=True, text=True, timeout=60,
        )
        if comp.returncode != 0:
            raise RuntimeError(f"javac failed:\n{comp.stdout}\n{comp.stderr}")

        run = subprocess.run(
            [str(java), "-cp", str(tmp), "adapter.activity.R5dHarness"],
            capture_output=True, text=True, timeout=30,
        )
        if run.returncode != 0 or "PASS R5D_ALL" not in run.stdout:
            raise AssertionError(f"R5dHarness failed (rc={run.returncode}): {run.stdout}{run.stderr}")


MUTANTS = (
    ("M1_ALLOW_IN_APP_SKIP_CLEAR_TOP", STARTER_REL,
     "if (!frontByOh || !reused || intoExisting || task == null || launchIntent == null)",
     "if (!reused || intoExisting || task == null || launchIntent == null)"),
    ("M2_IGNORE_CLEAR_TOP_FLAG", STARTER_REL,
     "if ((flags & (Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_CLEAR_TASK)) != 0)",
     "if ((flags & Intent.FLAG_ACTIVITY_CLEAR_TASK) != 0)"),
    ("M3_IGNORE_DEEP_LINK_URI", STARTER_REL,
     "if (launchIntent.getData() != null || launchIntent.getType() != null)",
     "if (launchIntent.getType() != null)"),
    ("M4_IGNORE_INTENT_EXTRAS", STARTER_REL,
     "if (extras != null && !extras.isEmpty())",
     "if (false && extras != null && !extras.isEmpty())"),
    ("M5_IGNORE_NON_MAIN_ACTION", STARTER_REL,
     "if (act != null && !act.isEmpty() && !Intent.ACTION_MAIN.equals(act))",
     "if (false && act != null && !act.isEmpty() && !Intent.ACTION_MAIN.equals(act))"),
    ("M6_ZOOM_SKIP_HEADLESS_MARK", ACC_REL,
     """                if (hrc == 0) {
                    if (ownTask != null && !ownTask.inProcess && ownTask.originalRootToken == token) {
                        synchronized (ownTask) {
                            ownTask.requestFinishIfLast(tasks.recordOf(token));
                            ownTask.terminateRequested = true;
                        }
                    }""",
     "                if (hrc == 0) {"),
    ("M7_ZOOM_SKIP_SESSION_MARK", ACC_REL,
     """                if (src == 0) {
                    if (!ownTask.inProcess && ownTask.originalRootToken == token) {
                        synchronized (ownTask) {
                            ownTask.requestFinishIfLast(tasks.recordOf(token));
                            ownTask.terminateRequested = true;
                        }
                    }""",
     "                if (src == 0) {"),
    ("M8_ZOOM_MARK_ON_REFUSED_AMS", ACC_REL,
     "if (rc == 0 && ownTask != null && !ownTask.inProcess && ownTask.originalRootToken == token)",
     "if (ownTask != null && !ownTask.inProcess && ownTask.originalRootToken == token)"),
    ("M9_TRIAD_NOT_PROTECTED", ASB_REL,
     'if ("com.google.android.gms".equals(bundleName)\n'
     '                || "com.google.android.gsf".equals(bundleName)\n'
     '                || "com.android.vending".equals(bundleName))',
     'if (false && "com.google.android.gms".equals(bundleName))'),
    ("M10_INCLUDE_DISABLED_LAUNCHER", APR_REL,
     "if (!isEnabledNow(a.info)) continue;",
     "if (false && !isEnabledNow(a.info)) continue;"),
    ("M11_ALLOW_MIXED_SUBPROCESSES", APR_REL,
     "else if (!commonSubProc.equals(proc)) {\n                return null;\n            }",
     "else if (!commonSubProc.equals(proc)) {}"),
    ("M12_DROP_DIRENT_ICU_REMAP", DIRENT_PATCH_REL,
     "+  path = __oh_remap_icu_dir(path);",
     "+  // disabled"),
    ("M13_DROP_CONSCRYPT_RESET", CONSCRYPT_PATCH_REL,
     "+        if (!EVP_CipherInit_ex(ctx, nullptr, nullptr, nullptr, nullptr, -1)) {",
     "+        if (false) {"),
    ("M14_DROP_ALIAS_ROOT_MATCH", STARTER_REL,
     "|| Objects.equals(task.origActivity, activityComponent));",
     "|| false);"),
)


def main():
    rels = [STARTER_REL, ACC_REL, ASB_REL, APR_REL, DIRENT_PATCH_REL, CONSCRYPT_PATCH_REL, APPLY_SH_REL]
    sources = {r: (ROOT / r).read_text() for r in rels}
    build_and_run_java(sources)
    print("PASS host_r5d_activity_process_icu_test (all 5 r5d fixes verified)", flush=True)

    if "--selftest-mutations" in sys.argv:
        for name, rel, old, new in MUTANTS:
            if sources[rel].count(old) != 1:
                raise RuntimeError(f"{name}: expected exactly 1 anchor in {rel}, found {sources[rel].count(old)}")
            mutated = {**sources, rel: sources[rel].replace(old, new, 1)}
            try:
                build_and_run_java(mutated)
            except AssertionError:
                print(f"{name} KILLED", flush=True)
            else:
                raise RuntimeError(f"MUTANT SURVIVED: {name}")
        print(f"MUTANTS {len(MUTANTS)}/{len(MUTANTS)} KILLED", flush=True)


if __name__ == "__main__":
    main()
