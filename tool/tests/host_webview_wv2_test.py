#!/usr/bin/env python3
"""Host test of WV-2: the WebView renderer-process switch (WebViewDelegate.java.patch + adapter policy).

1. WebViewMultiProcessPolicy (pure Java) is compiled as it is in the tree and driven: in-process is the default
   (DECISIONS row 98, WV-2 option A): only an explicit "true" turns multi-process on (the escape hatch); null,
   empty, blanks, "default" (the explicit way back, a persist parameter cannot be deleted), "false" and anything
   else ("1", "yes", "TRUE", "DEFAULT", ...) mean in-process (false), and classify() tells unset / true / false /
   default / unrecognised apart.
2. Static checks of the wiring, which no host build compiles:
   - the WebViewDelegate.java patch has exactly one hunk, inside isMultiProcessEnabled(), keeps the stock
     `return true;` as the fallback, catches Throwable, and names classes / methods that exist in the tree:
     adapter.core.OHEnvironment.isOHEnvironment() and a public static boolean
     adapter.webview.WebViewUpdateServiceAdapter.isMultiProcessEnabled();
   - that adapter method reads WebViewMultiProcessPolicy.PARAM through PackageManagerAdapter.getOhSystemProperty
     and returns WebViewMultiProcessPolicy.multiProcess(raw);
   - build/inner/apply_aosp_fwk_patches.sh lists the patch.
3. Behaviour of the wiring (on OH the policy's answer, so false unless the parameter is "true", and false too when
   the adapter cannot be reached -- a stale or missing adapter class, its static init failing; off OH, or when OH
   cannot be detected, the stock true):
   the patched isMultiProcessEnabled() is rebuilt from the patch hunk, the real adapter method is taken from
   WebViewUpdateServiceAdapter.java, and both run with the real WebViewMultiProcessPolicy and stubs for
   OHEnvironment / PackageManagerAdapter / AdapterLog / Log: off OH (adapter not consulted), OH with the
   parameter unset / "false" / "true" / garbage, OHEnvironment throwing, the parameter read throwing, the adapter
   class missing, the adapter class present without isMultiProcessEnabled and without WebViewMultiProcessPolicy (a
   pre-WV-2 adapter jar: the realistic partial deployment, DeepSeek #126; NoSuchMethodException) and OHEnvironment
   missing (adapted from the #76 reviewer's stub harness).
--selftest-mutations applies mutations to the policy and to the wiring; each must fail (a wiring mutation counts
as detected when the static checks or the behaviour scenarios fail).
JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21 under ~/aosp or ~/aosp, else javac on PATH.
Run: python3 tool/tests/host_webview_wv2_test.py [--selftest-mutations]
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / 'src/framework/app-bridge/webview/java/WebViewMultiProcessPolicy.java'
ADAPTER = ROOT / 'src/framework/app-bridge/webview/java/WebViewUpdateServiceAdapter.java'
ENV = ROOT / 'src/framework/app-bridge/core/java/OHEnvironment.java'
PATCH = ROOT / 'src/aosp_patches/frameworks/base/core/java/android/webkit/WebViewDelegate.java.patch'
APPLY = ROOT / 'build/inner/apply_aosp_fwk_patches.sh'


def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    plat = 'darwin-arm64' if sys.platform == 'darwin' else 'linux-x86'
    for root in (Path.home() / 'aosp', Path.home() / 'aosp'):
        for p in sorted((root / 'prebuilts/jdk/jdk21' / plat).glob('bin')):
            if (p / 'javac').exists():
                return p
    j = shutil.which('javac')
    return Path(j).parent if j else None


TEST_MAIN = r'''
package adapter.webview;
public final class PolicyTest {
    static int fails = 0;
    static void eq(String raw, boolean wantMp, int wantClass) {
        boolean mp = WebViewMultiProcessPolicy.multiProcess(raw);
        int c = WebViewMultiProcessPolicy.classify(raw);
        String shown = raw == null ? "null" : "'" + raw + "'";
        if (mp != wantMp || c != wantClass) {
            fails++;
            System.out.println("FAIL " + shown + " -> mp=" + mp + " class=" + c + " (want " + wantMp + " / " + wantClass + ")");
        } else {
            System.out.println("ok   " + shown + " -> mp=" + mp + " class=" + c);
        }
    }
    public static void main(String[] a) {
        final int U = WebViewMultiProcessPolicy.RAW_UNSET, T = WebViewMultiProcessPolicy.RAW_TRUE;
        final int F = WebViewMultiProcessPolicy.RAW_FALSE, X = WebViewMultiProcessPolicy.RAW_UNRECOGNISED;
        final int D = WebViewMultiProcessPolicy.RAW_DEFAULT;
        eq("default", false, D); eq(" default\n", false, D);
        eq(null, false, U); eq("", false, U); eq("   ", false, U);
        eq("true", true, T); eq(" true\n", true, T);
        eq("false", false, F); eq(" false ", false, F); eq("false\n", false, F);
        for (String s : new String[] {"0", "1", "yes", "on", "no", "off", "FALSE", "False", "TRUE", "True", "truey", "t", "null", "-1", "true true", "DEFAULT", "Default", "defaults"}) {
            eq(s, false, X);
        }
        if (!"persist.oh_adapter.webview.multiprocess".equals(WebViewMultiProcessPolicy.PARAM)) {
            fails++; System.out.println("FAIL PARAM = " + WebViewMultiProcessPolicy.PARAM);
        }
        System.out.println(fails == 0 ? "policy: all cases pass" : "policy: " + fails + " failure(s)");
        System.exit(fails == 0 ? 0 : 1);
    }
}
'''


def run_policy(work, policy_src, jdk):
    src = work / 'src/adapter/webview'
    src.mkdir(parents=True, exist_ok=True)
    (src / 'WebViewMultiProcessPolicy.java').write_text(policy_src)
    (src / 'PolicyTest.java').write_text(TEST_MAIN)
    out = work / 'classes'
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    c = subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(out),
                        str(src / 'WebViewMultiProcessPolicy.java'), str(src / 'PolicyTest.java')],
                       capture_output=True, text=True)
    if c.returncode != 0:
        return 'compile', c.stdout + c.stderr
    r = subprocess.run([str(jdk / 'java'), '-cp', str(out), 'adapter.webview.PolicyTest'], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def static_checks(patch, adapter, apply_sh, env):
    bad = []
    hunks = re.findall(r'^@@ .*$', patch, re.M)
    if len(hunks) != 1:
        bad.append('patch has %d hunks (want 1)' % len(hunks))
    m = re.search(r'^@@ .*\n((?:[ +\-].*\n?)*)', patch, re.M)
    body = m.group(1) if m else ''
    if '     public boolean isMultiProcessEnabled() {' not in body:
        bad.append('hunk is not inside isMultiProcessEnabled()')
    if re.search(r'^-', body, re.M):
        bad.append('hunk removes upstream lines')
    if not re.search(r'^ +return true;\n +}', body, re.M):
        bad.append('stock "return true;" fallback missing after the hunk')
    if 'catch (Throwable t)' not in body:
        bad.append('patch does not catch Throwable')
    for need in ('Class.forName("adapter.core.OHEnvironment")', 'getMethod("isOHEnvironment")',
                 'Class.forName("adapter.webview.WebViewUpdateServiceAdapter")', 'getMethod("isMultiProcessEnabled")'):
        if need not in body:
            bad.append('patch lacks ' + need)
    if not re.search(r'public static boolean isOHEnvironment\(\)', env):
        bad.append('OHEnvironment.isOHEnvironment() not found as public static boolean')
    am = re.search(r'public static boolean isMultiProcessEnabled\(\) \{(.*?)\n    \}\n', adapter, re.S)
    if not am:
        bad.append('WebViewUpdateServiceAdapter has no public static boolean isMultiProcessEnabled()')
    else:
        a = am.group(1)
        if not re.search(r'PackageManagerAdapter\.getOhSystemProperty\(\s*WebViewMultiProcessPolicy\.PARAM,\s*""\)', a):
            bad.append('adapter does not read WebViewMultiProcessPolicy.PARAM via getOhSystemProperty(…, "")')
        if 'boolean multiProcess = WebViewMultiProcessPolicy.multiProcess(raw);' not in a or 'return multiProcess;' not in a:
            bad.append('adapter does not return WebViewMultiProcessPolicy.multiProcess(raw)')
    if not re.search(r'^[ \t]+"frameworks/base/core/java/android/webkit/WebViewDelegate\.java\.patch"[ \t]*$', apply_sh, re.M):
        bad.append('apply_aosp_fwk_patches.sh does not list WebViewDelegate.java.patch (uncommented, own line)')
    return bad


STUBS = {
    'android/util/Log.java': 'package android.util;\npublic final class Log {\n'
        '    public static int w(String t, String m) { System.out.println("LOG.w " + m); return 0; }\n}\n',
    'adapter/core/OHEnvironment.java': 'package adapter.core;\npublic final class OHEnvironment {\n'
        '    public static boolean isOHEnvironment() {\n'
        '        String m = System.getProperty("t.oh", "true");\n'
        '        if (m.equals("throw")) throw new IllegalStateException("oh check failed");\n'
        '        return m.equals("true");\n    }\n}\n',
    'adapter/core/AdapterLog.java': 'package adapter.core;\npublic final class AdapterLog {\n'
        '    public static void i(String t, String m) { System.out.println("ADAPTER.i " + m); }\n'
        '    public static void w(String t, String m) { System.out.println("ADAPTER.w " + m); }\n}\n',
    'adapter/packagemanager/PackageManagerAdapter.java': 'package adapter.packagemanager;\n'
        'public final class PackageManagerAdapter {\n'
        '    public static String getOhSystemProperty(String key, String def) {\n'
        '        System.out.println("PARAM-READ " + key);\n'
        '        String m = System.getProperty("t.param", "<unset>");\n'
        '        try {\n'   # as production (PackageManagerAdapter.getOhSystemProperty): a failed read is the default
        '            if (m.equals("<throw>")) throw new IllegalStateException("param read failed");\n'
        '            return m.equals("<unset>") ? def : m;\n'
        '        } catch (Throwable t) {\n            return def;\n        }\n    }\n}\n',
    'Main.java': 'public class Main {\n    public static void main(String[] a) {\n'
        '        System.out.println("RESULT=" + new android.webkit.WebViewDelegate().isMultiProcessEnabled());\n    }\n}\n',
}


def patched_method(patch):
    """The patched isMultiProcessEnabled(): the new side (context + added lines) of the hunk."""
    m = re.search(r'^@@ .*\n((?:[ +\-].*\n?)*)', patch, re.M)
    new = [l[1:] for l in (m.group(1) if m else '').splitlines() if l[:1] in (' ', '+')]
    try:
        i = new.index('    public boolean isMultiProcessEnabled() {')
        j = new.index('    }', i)
    except ValueError:
        return None
    return '\n'.join(new[i:j + 1]) + '\n'


def adapter_method(adapter):
    m = re.search(r'    public static boolean isMultiProcessEnabled\(\) \{.*?\n    \}\n', adapter, re.S)
    return m.group(0) if m else None


SCENARIOS = [
    # name, -D props, classes removed from the classpath ("stale:" = replaced by the pre-WV-2 class, STALE), wanted
    # RESULT, whether the parameter may be read
    ('off OH, param "false": stock true, adapter not asked', {'t.oh': 'false', 't.param': 'false'}, [], 'true', False),
    ('OH, param unset: false (in-process default)', {'t.oh': 'true', 't.param': '<unset>'}, [], 'false', True),
    ('OH, param "false": false', {'t.oh': 'true', 't.param': 'false'}, [], 'false', True),
    ('OH, param "true": true', {'t.oh': 'true', 't.param': 'true'}, [], 'true', True),
    ('OH, param garbage: false', {'t.oh': 'true', 't.param': 'TRUE'}, [], 'false', True),
    ('OH, param "default": false', {'t.oh': 'true', 't.param': 'default'}, [], 'false', True),
    ('OH check throws, param "false": true', {'t.oh': 'throw', 't.param': 'false'}, [], 'true', False),
    ('OH, param read fails (caught as production does -> ""): false', {'t.oh': 'true', 't.param': '<throw>'}, [], 'false', True),
    ('OH, adapter class missing (stale adapter jar), param "true": false', {'t.oh': 'true', 't.param': 'true'},
     ['adapter/webview/WebViewUpdateServiceAdapter'], 'false', False),
    ('OH, pre-WV-2 adapter jar (class present, method missing), param "true": false', {'t.oh': 'true', 't.param': 'true'},
     ['stale:adapter/webview/WebViewUpdateServiceAdapter', 'adapter/webview/WebViewMultiProcessPolicy'], 'false', False),
    ('OH, adapter class init fails, param "true": false', {'t.oh': 'true', 't.param': 'true', 't.clinit': 'throw'}, [], 'false', False),
    ('OHEnvironment missing, param "false": true', {'t.oh': 'true', 't.param': 'false'},
     ['adapter/core/OHEnvironment'], 'true', False),
]


# The adapter class of a pre-WV-2 oh-adapter-framework.jar: present (WebViewFactory loads it first), but without
# isMultiProcessEnabled.
STALE = {'adapter/webview/WebViewUpdateServiceAdapter.java': 'package adapter.webview;\n'
         'public final class WebViewUpdateServiceAdapter {\n    public static String getCurrentWebViewPackageName() { return ""; }\n}\n'}


def run_behaviour(work, patch, adapter, policy, jdk):
    """Returns a list of failure strings (empty = all scenarios pass)."""
    pm, am = patched_method(patch), adapter_method(adapter)
    if pm is None or am is None:
        return ['behaviour: cannot extract %s' % ('the patched method' if pm is None else 'the adapter method')]
    src = work / 'beh-src'
    if src.exists():
        shutil.rmtree(src)
    files = dict(STUBS)
    files['android/webkit/WebViewDelegate.java'] = 'package android.webkit;\npublic final class WebViewDelegate {\n' + pm + '}\n'
    files['adapter/webview/WebViewUpdateServiceAdapter.java'] = ('package adapter.webview;\nimport adapter.core.AdapterLog;\n'
        'public final class WebViewUpdateServiceAdapter {\n    private static final String TAG = "OH_WVUAdapter";\n'
        '    static { if (System.getProperty("t.clinit", "").equals("throw")) throw new RuntimeException("clinit"); }\n'
        + am + '}\n')
    files['adapter/webview/WebViewMultiProcessPolicy.java'] = policy
    for rel, text in files.items():
        f = src / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    full = work / 'beh-classes'
    if full.exists():
        shutil.rmtree(full)
    full.mkdir()
    c = subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(full)] + [str(src / r) for r in files],
                       capture_output=True, text=True)
    if c.returncode != 0:
        return ['behaviour: compile failed: ' + (c.stdout + c.stderr).strip().splitlines()[0][:120]]
    stale = work / 'beh-stale'
    if stale.exists():
        shutil.rmtree(stale)
    for rel, text in STALE.items():
        (stale / 'src' / rel).parent.mkdir(parents=True, exist_ok=True)
        (stale / 'src' / rel).write_text(text)
    c = subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(stale / 'classes')] + [str(stale / 'src' / r) for r in STALE],
                       capture_output=True, text=True)
    if c.returncode != 0:
        return ['behaviour: stale class compile failed: ' + (c.stdout + c.stderr).strip().splitlines()[0][:120]]
    fails = []
    for name, props, removed, want, may_read in SCENARIOS:
        cp = full
        if removed:
            cp = work / 'beh-cp'
            if cp.exists():
                shutil.rmtree(cp)
            shutil.copytree(full, cp)
            for r in removed:
                stale_r = r.startswith('stale:')
                r = r[len('stale:'):] if stale_r else r
                for f in (cp / r).parent.glob(Path(r).name + '*.class'):
                    f.unlink()
                if stale_r:
                    shutil.copy(stale / 'classes' / (r + '.class'), cp / (r + '.class'))
        r = subprocess.run([str(jdk / 'java')] + ['-D%s=%s' % kv for kv in props.items()] + ['-cp', str(cp), 'Main'],
                           capture_output=True, text=True)
        out = r.stdout + r.stderr
        got = next((l[7:] for l in out.splitlines() if l.startswith('RESULT=')), 'none (rc %d)' % r.returncode)
        read = 'PARAM-READ' in out
        ok = got == want and (may_read or not read)
        print('%s  %-52s RESULT=%s%s' % ('ok  ' if ok else 'FAIL', name, got, '' if may_read or not read else ' (parameter read)'))
        if not ok:
            fails.append('behaviour: %s -> %s%s' % (name, got, ' (parameter read)' if read and not may_read else ''))
    return fails


POLICY_MUTS = [
    ('true check case-insensitive', 'if (v.equals("true")) return RAW_TRUE;', 'if (v.equalsIgnoreCase("true")) return RAW_TRUE;'),
    ('unset means on', 'if (v.isEmpty()) return RAW_UNSET;', 'if (v.isEmpty()) return RAW_TRUE;'),
    ('null means on', 'if (raw == null) return RAW_UNSET;', 'if (raw == null) return RAW_TRUE;'),
    ('no trim', 'String v = raw.trim();', 'String v = raw;'),
    ('unrecognised means on', 'return RAW_UNRECOGNISED;', 'return RAW_TRUE;'),
    ('"1" means on', 'if (v.equals("true")) return RAW_TRUE;', 'if (v.equals("true") || v.equals("1")) return RAW_TRUE;'),
    ('old default (on unless "false")', 'return classify(raw) == RAW_TRUE;', 'return classify(raw) != RAW_FALSE;'),
    ('false unclassified', 'if (v.equals("false")) return RAW_FALSE;', ''),
    ('default unclassified', 'if (v.equals("default")) return RAW_DEFAULT;', ''),
    ('default means on', 'if (v.equals("default")) return RAW_DEFAULT;', 'if (v.equals("default")) return RAW_TRUE;'),
    ('default case-insensitive', 'if (v.equals("default")) return RAW_DEFAULT;', 'if (v.equalsIgnoreCase("default")) return RAW_DEFAULT;'),
    ('param renamed', '"persist.oh_adapter.webview.multiprocess"', '"persist.oh_adapter.webview.multi_process"'),
]

WIRING_MUTS = [
    ('patch: fallback false', 'patch', '         return true;\n     }', '-        return true;\n+        return false;\n     }'),
    ('patch: adapter catch narrowed', 'patch', 'invoke(null);\n+            } catch (Throwable t) {',
     'invoke(null);\n+            } catch (ReflectiveOperationException t) {'),
    ('patch: wrong adapter class', 'patch', 'Class.forName("adapter.webview.WebViewUpdateServiceAdapter")',
     'Class.forName("adapter.webview.WebViewMultiProcessPolicy")'),
    ('adapter: param not used', 'adapter', 'getOhSystemProperty(\n                WebViewMultiProcessPolicy.PARAM, "")',
     'getOhSystemProperty(\n                "persist.webview.multiprocess", "")'),
    ('adapter: constant answer', 'adapter', '        return multiProcess;\n', '        return true;\n'),
    ('apply list drops the patch', 'apply', '"frameworks/base/core/java/android/webkit/WebViewDelegate.java.patch"', ''),
    # the #76 reviewer's mutants (scratchpad rev-pr76/mymut.py)
    ('patch: skip OH guard', 'patch', 'if (Boolean.TRUE.equals(isOH)) {', 'if (true) {'),
    ('patch: adapter failure answers true again', 'patch', '+                return false;\n', '+                return true;\n'),
    ('patch: OH-check failure treated as OH', 'patch', '"OH environment check unavailable, keeping multiprocess: " + t);',
     '"OH environment check unavailable, keeping multiprocess: " + t);\n+            isOH = Boolean.TRUE;'),
    ('patch: inverted adapter answer', 'patch', 'return (Boolean) cls.getMethod', 'return !(Boolean) cls.getMethod'),
    ('apply list: entry commented out', 'apply', '        "frameworks/base/core/java/android/webkit/WebViewDelegate.java.patch"',
     '        # "frameworks/base/core/java/android/webkit/WebViewDelegate.java.patch"'),
    ('adapter: empty raw -> true early', 'adapter', '        boolean multiProcess = WebViewMultiProcessPolicy',
     '        if (raw.isEmpty()) return true;\n        boolean multiProcess = WebViewMultiProcessPolicy'),
    ('adapter: default "true"', 'adapter', 'WebViewMultiProcessPolicy.PARAM, "")', 'WebViewMultiProcessPolicy.PARAM, "true")'),
    # killed only by the pre-WV-2 scenario: a stale adapter jar (method missing) answering the stock true again
    ('patch: method-missing answers true', 'patch', '+            } catch (Throwable t) {\n+                android.util.Log.w("WebViewDelegate",\n',
     '+            } catch (NoSuchMethodException t) {\n+                return true;\n+            } catch (Throwable t) {\n+                android.util.Log.w("WebViewDelegate",\n'),
    ('patch: OH check result ignored', 'patch', 'getMethod("isOHEnvironment").invoke(null)',
     'getMethod("isOHEnvironment").invoke(null) == null ? Boolean.TRUE : Boolean.TRUE'),
]


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():   # T194: each anchor in the text its loop edits
        policy = POLICY.read_text()
        texts = {'patch': PATCH.read_text(), 'adapter': ADAPTER.read_text(), 'apply': APPLY.read_text()}
        for name, old, new in POLICY_MUTS:
            mutanchors.check(name, policy, old)
        for name, which, old, new in WIRING_MUTS:
            mutanchors.check(name, texts[which], old)
        mutanchors.done(len(POLICY_MUTS) + len(WIRING_MUTS))
    jdk = jdk_bin()
    if jdk is None:
        print('SKIP: no javac')
        return 0
    patch, adapter, apply_sh, env = PATCH.read_text(), ADAPTER.read_text(), APPLY.read_text(), ENV.read_text()
    policy = POLICY.read_text()
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        rc, out = run_policy(work, policy, jdk)
        print(out)
        bad = static_checks(patch, adapter, apply_sh, env)
        for b in bad:
            print('FAIL static: ' + b)
        beh = run_behaviour(work, patch, adapter, policy, jdk)
        for b in beh:
            print('FAIL ' + b)
        bad += beh
        if rc != 0 or bad:
            print('BASE FAILED (%s)' % rc)
            return 1
        print('static checks and behaviour: ok (patch hunk, reflective names, adapter wiring, apply list; %d scenarios)' % len(SCENARIOS))
        if '--selftest-mutations' not in sys.argv:
            return 0
        missed = 0
        for name, old, new in POLICY_MUTS:
            if policy.count(old) != 1:
                print('MUTATION SETUP ERROR %s (anchor found %d times)' % (name, policy.count(old)))
                missed += 1
                continue
            rc, out = run_policy(work, policy.replace(old, new), jdk)
            first = next((l for l in out.splitlines() if l.startswith('FAIL')), out.strip().splitlines()[-1] if out.strip() else '')
            if rc == 0:
                print('MUTATION SURVIVED %-34s' % name)
                missed += 1
            else:
                print('mutation detected %-34s %s' % (name, first[:90]))
        texts = {'patch': patch, 'adapter': adapter, 'apply': apply_sh}
        for name, which, old, new in WIRING_MUTS:
            t = texts[which]
            if t.count(old) != 1:
                print('MUTATION SETUP ERROR %s (anchor found %d times)' % (name, t.count(old)))
                missed += 1
                continue
            m = dict(texts)
            m[which] = t.replace(old, new)
            bad = static_checks(m['patch'], m['adapter'], m['apply'], env)
            if not bad:
                with contextlib.redirect_stdout(io.StringIO()):
                    bad = run_behaviour(work, m['patch'], m['adapter'], policy, jdk)
            if not bad:
                print('MUTATION SURVIVED %-34s' % name)
                missed += 1
            else:
                print('mutation detected %-34s %s' % (name, bad[0][:90]))
        total = len(POLICY_MUTS) + len(WIRING_MUTS)
        print('mutations: %d/%d detected' % (total - missed, total))
        return 0 if missed == 0 else 2


if __name__ == '__main__':
    sys.exit(main())
