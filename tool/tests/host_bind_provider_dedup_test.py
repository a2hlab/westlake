#!/usr/bin/env python3
"""Host behavioral and mutation test for RC-44 bind-time ContentProvider authority deduplication.

Extracts the real AppSchedulerBridge.deduplicateBindProviders() method from
src/framework/app-bridge/activity/java/AppSchedulerBridge.java, verifies its
call-site wiring inside ensureBindApplication() (before registerOwnAppProviders),
compiles and executes the real method against minimal ProviderInfo/AdapterLog
stubs, and kills surgical mutations in --selftest-mutations mode.

Run: python3 tool/tests/host_bind_provider_dedup_test.py [--selftest-mutations]
"""

from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None
from host_task_reuse_finish_test import find_jdk  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
METHOD_SIG = (
    "static java.util.List<android.content.pm.ProviderInfo> deduplicateBindProviders("
)
CALL_SITE = (
    "java.util.List<android.content.pm.ProviderInfo> realProviders =\n"
    "                    deduplicateBindProviders(\n"
    "                            adapter.packagemanager.PackageManagerAdapter.getProvidersForBind(\n"
    "                                    bundleName, processNameForBind));"
)

MUTATIONS = (
    (
        "RC44_1_BYPASS_BIND_DEDUP",
        CALL_SITE,
        "java.util.List<android.content.pm.ProviderInfo> realProviders =\n"
        "                    adapter.packagemanager.PackageManagerAdapter.getProvidersForBind(\n"
        "                            bundleName, processNameForBind);",
        "FAIL wiring: missing deduplicateBindProviders call",
    ),
    (
        "RC44_2_KEEP_DUPLICATE_PROVIDER",
        "if (hadNonEmpty && kept.length() == 0) {",
        "if (false) {",
        "FAIL exact_dup_skipped",
    ),
    (
        "RC44_3_MUTATE_CACHED_PROVIDER_IN_PLACE",
        "effective = new android.content.pm.ProviderInfo(p);",
        "effective = p;",
        "FAIL no_inplace_mutation",
    ),
    (
        "RC44_4_SKIP_NORMALIZED_AUTHORITY_UPDATE",
        "if (!normalized.equals(p.authority)) {",
        "if (false) {",
        "FAIL partial_overlap_trimmed",
    ),
)

STUBS = {
    "android.content.pm.ProviderInfo": """public class ProviderInfo {
        public String name;
        public String authority;
        public int initOrder;
        public ProviderInfo() {}
        public ProviderInfo(String name, String authority, int initOrder) {
            this.name = name;
            this.authority = authority;
            this.initOrder = initOrder;
        }
        public ProviderInfo(ProviderInfo orig) {
            this.name = orig.name;
            this.authority = orig.authority;
            this.initOrder = orig.initOrder;
        }
    }""",
    "adapter.core.AdapterLog": """public class AdapterLog {
        public static int warnCount = 0;
        public static void w(String tag, String msg) { warnCount++; }
    }""",
}

DRIVER = """
package adapter.activity;

import adapter.core.AdapterLog;
import android.content.pm.ProviderInfo;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

public final class Cases {
    private static void check(String label, boolean ok) {
        if (!ok) {
            System.err.println("FAIL " + label);
            System.exit(10);
        }
    }

    public static void main(String[] args) {
        // 1. Null and empty inputs return non-null empty list.
        List<ProviderInfo> emptyNull = AppSchedulerBridge.deduplicateBindProviders(null);
        check("null_input", emptyNull != null && emptyNull.isEmpty());
        List<ProviderInfo> emptyList = AppSchedulerBridge.deduplicateBindProviders(Collections.emptyList());
        check("empty_input", emptyList != null && emptyList.isEmpty());

        // 2. Exact duplicate authority: first provider wins, duplicate is skipped with warning.
        AdapterLog.warnCount = 0;
        ProviderInfo first = new ProviderInfo("com.app.PrimaryFileProvider", "com.app.fileprovider", 10);
        ProviderInfo dup = new ProviderInfo("com.sdk.StrippedFileProvider", "com.app.fileprovider", 0);
        List<ProviderInfo> exactOut = AppSchedulerBridge.deduplicateBindProviders(
                Arrays.asList(first, null, dup));
        check("exact_dup_skipped",
                exactOut.size() == 1
                && exactOut.get(0) == first
                && "com.app.fileprovider".equals(exactOut.get(0).authority)
                && AdapterLog.warnCount == 1);

        // 3. Partial overlap across multi-authority providers: overlapping segment stripped
        //    on a cloned ProviderInfo so cached original is never mutated in place.
        ProviderInfo pA = new ProviderInfo("com.app.A", "auth.one;auth.two", 5);
        ProviderInfo pB = new ProviderInfo("com.app.B", "auth.two;auth.three", 1);
        ProviderInfo pC = new ProviderInfo("com.app.C", "auth.one;auth.three", 0);
        List<ProviderInfo> overlapOut = AppSchedulerBridge.deduplicateBindProviders(
                Arrays.asList(pA, pB, pC));
        check("partial_overlap_trimmed",
                overlapOut.size() == 2
                && overlapOut.get(0) == pA
                && "auth.one;auth.two".equals(overlapOut.get(0).authority)
                && "com.app.B".equals(overlapOut.get(1).name)
                && "auth.three".equals(overlapOut.get(1).authority));
        check("no_inplace_mutation",
                overlapOut.get(1) != pB
                && "auth.two;auth.three".equals(pB.authority));

        // 4. Self-duplicate segments and whitespace trimming normalize on a clone.
        ProviderInfo selfDup = new ProviderInfo("com.app.Self", " auth.x ; auth.x ; ; auth.y ", 0);
        List<ProviderInfo> selfOut = AppSchedulerBridge.deduplicateBindProviders(
                Collections.singletonList(selfDup));
        check("self_dup_normalized",
                selfOut.size() == 1
                && selfOut.get(0) != selfDup
                && "auth.x;auth.y".equals(selfOut.get(0).authority)
                && " auth.x ; auth.x ; ; auth.y ".equals(selfDup.authority));

        // 5. Null / empty authority entries pass through without crashing.
        ProviderInfo noAuth = new ProviderInfo("com.app.Synthetic", null, 0);
        ProviderInfo emptyAuth = new ProviderInfo("com.app.Empty", "", 0);
        List<ProviderInfo> passthrough = AppSchedulerBridge.deduplicateBindProviders(
                new ArrayList<>(Arrays.asList(noAuth, emptyAuth)));
        check("null_empty_passthrough",
                passthrough.size() == 2
                && passthrough.get(0) == noAuth
                && passthrough.get(1) == emptyAuth);

        System.out.println("BIND_PROVIDER_DEDUP PASS");
    }
}
"""


def extract_method(source, sig):
    start = source.index(sig)
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        ch = source[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
    raise ValueError("unbalanced braces for " + sig)


def check_wiring(source):
    pos_call = source.find(CALL_SITE)
    if pos_call < 0:
        return "FAIL wiring: missing deduplicateBindProviders call"
    pos_reg = source.find(".registerOwnAppProviders(realProviders);", pos_call)
    if pos_reg < 0:
        return "FAIL wiring: registerOwnAppProviders(realProviders) not after deduplicateBindProviders"
    return None


def run_case(jdk, source):
    wiring_err = check_wiring(source)
    if wiring_err:
        return 10, wiring_err + "\n"
    method_src = extract_method(source, METHOD_SIG)
    bridge_src = (
        "package adapter.activity;\n"
        "import adapter.core.AdapterLog;\n"
        "public final class AppSchedulerBridge {\n"
        '    private static final String TAG = "OH_AppScheduler";\n'
        "    " + method_src + "\n"
        "}\n"
    )
    with tempfile.TemporaryDirectory(prefix="bind-provider-dedup-") as td:
        root = Path(td)
        for name, stub in STUBS.items():
            pkg, cls = name.rsplit(".", 1)
            f = root / Path(*pkg.split(".")) / (cls + ".java")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"package {pkg};\n{stub}\n")
        act = root / "adapter/activity"
        act.mkdir(parents=True, exist_ok=True)
        (act / "AppSchedulerBridge.java").write_text(bridge_src)
        (act / "Cases.java").write_text(DRIVER)
        classes = root / "classes"
        classes.mkdir()
        subprocess.run(
            [str(jdk / "javac"), "--release", "17", "-d", str(classes), *sorted(root.rglob("*.java"))],
            check=True,
            timeout=60,
        )
        res = subprocess.run(
            [str(jdk / "java"), "-cp", str(classes), "adapter.activity.Cases"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return res.returncode, res.stdout + res.stderr


def main():
    source = SOURCE.read_text()
    mutate = "--selftest-mutations" in sys.argv
    if mutate and mutanchors and mutanchors.only():
        for name, old, _, _ in MUTATIONS:
            mutanchors.check(name, source, old)
        mutanchors.done(len(MUTATIONS))

    jdk = find_jdk(fail_on_broken=True)
    if not jdk:
        hostreq.skip(Path(__file__).name, "JDK unavailable")

    rc, out = run_case(jdk, source)
    print(out, end="")
    if rc != 0:
        return rc

    if mutate:
        for name, old, new, witness in MUTATIONS:
            if source.count(old) != 1:
                raise RuntimeError(f"{name}: anchor count {source.count(old)} != 1")
            mrc, mout = run_case(jdk, source.replace(old, new, 1))
            if mrc == 0 or witness not in mout:
                raise RuntimeError(f"{name} SURVIVED or wrong witness: rc={mrc} out={mout!r}")
            print(f"{name} KILLED")

    print("host_bind_provider_dedup_test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
