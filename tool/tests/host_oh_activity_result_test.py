#!/usr/bin/env python3
"""Host test for RC-52: OH-native cross-process Activity result delivery (zero broker).

Compiles the real src/framework/app-bridge/activity/java/CrossProcessResultBridge.java
against minimal Android + org.json stubs and verifies:
  1. Caller attachStartRequest -> consumeStartRequest -> registerPendingResult ->
     onSendResult -> PermissionRequestBridge.deliver preserves (targetToken, resultWho,
     requestCode, RESULT_OK=-1, action, data Uri + MIME type, and extras bundle).
  2. Callee stashFinishResult -> takeFinishResult -> packResultIntent -> simulated
     OH wantToJson -> decodeResultWantJson round-trips rc52_echo payload losslessly.
  3. Null result Intent with RESULT_OK preserves resultCode=-1 and data==null.
  4. Non-null empty result Intent preserves resultCode=-1 and data!=null.
  5. OH crash / swipe-away (ohResultCode=-1 without __android_result_code) maps to
     Activity.RESULT_CANCELED (0) instead of falsely reporting RESULT_OK (-1).
  6. OhTokenRegistry.findByOhToken fallback works when no pending start was registered.
  7. cancelPendingResult removes pending entry when StartAbility fails.
  8. Static JNI wire-signature audit across ability_scheduler_adapter.cpp,
     oh_ability_manager_client.cpp, oh_scene_session_client.cpp, window_session_adapter.cpp,
     and the Java bridges.

Run: python3 tool/tests/host_oh_activity_result_test.py
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_oh_activity_result_test"
ROOT = Path(__file__).resolve().parents[2]
BRIDGE_SRC = ROOT / "src/framework/app-bridge/activity/java/CrossProcessResultBridge.java"

STUBS = {
    "android/app/Activity.java": """package android.app;
public class Activity {
    public static final int RESULT_CANCELED = 0;
    public static final int RESULT_OK = -1;
    public static final int RESULT_FIRST_USER = 1;
}
""",
    "android/os/IBinder.java": """package android.os;
public interface IBinder {}
""",
    "android/os/Looper.java": """package android.os;
public class Looper {
    private static final Looper MAIN = new Looper();
    public static Looper getMainLooper() { return MAIN; }
}
""",
    "android/os/Handler.java": """package android.os;
public class Handler {
    public Handler(Looper l) {}
    public boolean post(Runnable r) { r.run(); return true; }
}
""",
    "android/net/Uri.java": """package android.net;
public class Uri {
    private final String raw;
    private Uri(String raw) { this.raw = raw; }
    public static Uri parse(String s) { return new Uri(s); }
    @Override public String toString() { return raw; }
}
""",
    "android/os/Bundle.java": """package android.os;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
public class Bundle {
    private final Map<String, Object> map = new LinkedHashMap<>();
    public Bundle() {}
    public Bundle(Bundle o) { if (o != null) map.putAll(o.map); }
    public boolean isEmpty() { return map.isEmpty(); }
    public int size() { return map.size(); }
    public Set<String> keySet() { return map.keySet(); }
    public Object get(String k) { return map.get(k); }
    public void putString(String k, String v) { map.put(k, v); }
    public void putInt(String k, int v) { map.put(k, v); }
    public void putLong(String k, long v) { map.put(k, v); }
    public void putBoolean(String k, boolean v) { map.put(k, v); }
    public void putDouble(String k, double v) { map.put(k, v); }
    public String getString(String k) { Object v = map.get(k); return v instanceof String ? (String) v : null; }
    public int getInt(String k, int def) { Object v = map.get(k); return v instanceof Integer ? (Integer) v : def; }
    public void putAll(Bundle other) { if (other != null) map.putAll(other.map); }
}
""",
    "android/content/Intent.java": """package android.content;
import android.net.Uri;
import android.os.Bundle;
public class Intent {
    private String action;
    private Uri data;
    private String type;
    private Bundle extras;
    public Intent() {}
    public Intent(Intent o) {
        if (o != null) {
            this.action = o.action;
            this.data = o.data;
            this.type = o.type;
            if (o.extras != null) this.extras = new Bundle(o.extras);
        }
    }
    public Intent setAction(String a) { this.action = a; return this; }
    public String getAction() { return action; }
    public Intent setData(Uri u) { this.data = u; this.type = null; return this; }
    public Intent setType(String t) { this.type = t; this.data = null; return this; }
    public Intent setDataAndType(Uri u, String t) { this.data = u; this.type = t; return this; }
    public Uri getData() { return data; }
    public String getType() { return type; }
    public Bundle getExtras() { return extras; }
    public Intent putExtra(String k, String v) { ensureExtras().putString(k, v); return this; }
    public Intent putExtra(String k, int v) { ensureExtras().putInt(k, v); return this; }
    public String getStringExtra(String k) { return extras == null ? null : extras.getString(k); }
    public int getIntExtra(String k, int def) { return extras == null ? def : extras.getInt(k, def); }
    public Intent putExtras(Bundle b) { ensureExtras().putAll(b); return this; }
    private Bundle ensureExtras() { if (extras == null) extras = new Bundle(); return extras; }
}
""",
    "android/app/ResultInfo.java": """package android.app;
import android.content.Intent;
public class ResultInfo {
    public final String mResultWho;
    public final int mRequestCode;
    public final int mResultCode;
    public final Intent mData;
    public ResultInfo(String resultWho, int requestCode, int resultCode, Intent data) {
        this.mResultWho = resultWho;
        this.mRequestCode = requestCode;
        this.mResultCode = resultCode;
        this.mData = data;
    }
}
""",
    "org/json/JSONObject.java": r"""package org.json;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;
public class JSONObject {
    private final Map<String, Object> map = new LinkedHashMap<>();
    public JSONObject() {}
    public JSONObject(String src) {
        String s = src == null ? "" : src.trim();
        if (!s.startsWith("{") || !s.endsWith("}")) {
            throw new RuntimeException("bad json: " + src);
        }
        int[] idx = {1};
        parseObject(s, idx, this.map);
    }
    private static void skipWs(String s, int[] idx) {
        while (idx[0] < s.length() && Character.isWhitespace(s.charAt(idx[0]))) idx[0]++;
    }
    private static String parseString(String s, int[] idx) {
        skipWs(s, idx);
        if (s.charAt(idx[0]) != '"') throw new RuntimeException("expected quote at " + idx[0]);
        idx[0]++;
        StringBuilder sb = new StringBuilder();
        while (idx[0] < s.length()) {
            char c = s.charAt(idx[0]++);
            if (c == '"') return sb.toString();
            if (c == '\\') {
                char e = s.charAt(idx[0]++);
                if (e == '"' || e == '\\' || e == '/') sb.append(e);
                else if (e == 'n') sb.append('\n');
                else if (e == 't') sb.append('\t');
                else sb.append(e);
            } else {
                sb.append(c);
            }
        }
        throw new RuntimeException("unterminated string");
    }
    private static Object parseValue(String s, int[] idx) {
        skipWs(s, idx);
        char c = s.charAt(idx[0]);
        if (c == '"') return parseString(s, idx);
        if (c == '{') {
            idx[0]++;
            JSONObject obj = new JSONObject();
            parseObject(s, idx, obj.map);
            return obj;
        }
        if (s.startsWith("true", idx[0])) { idx[0] += 4; return Boolean.TRUE; }
        if (s.startsWith("false", idx[0])) { idx[0] += 5; return Boolean.FALSE; }
        if (s.startsWith("null", idx[0])) { idx[0] += 4; return null; }
        int start = idx[0];
        if (c == '-') idx[0]++;
        while (idx[0] < s.length() && (Character.isDigit(s.charAt(idx[0])) || s.charAt(idx[0]) == '.')) idx[0]++;
        String num = s.substring(start, idx[0]);
        if (num.contains(".")) return Double.valueOf(num);
        long lv = Long.parseLong(num);
        if (lv >= Integer.MIN_VALUE && lv <= Integer.MAX_VALUE) return Integer.valueOf((int) lv);
        return Long.valueOf(lv);
    }
    private static void parseObject(String s, int[] idx, Map<String, Object> out) {
        skipWs(s, idx);
        if (idx[0] < s.length() && s.charAt(idx[0]) == '}') { idx[0]++; return; }
        while (idx[0] < s.length()) {
            String key = parseString(s, idx);
            skipWs(s, idx);
            if (s.charAt(idx[0]++) != ':') throw new RuntimeException("expected ':'");
            Object val = parseValue(s, idx);
            out.put(key, val);
            skipWs(s, idx);
            char sep = s.charAt(idx[0]++);
            if (sep == '}') return;
            if (sep != ',') throw new RuntimeException("expected ',' or '}'");
        }
    }
    public JSONObject put(String k, Object v) { map.put(k, v); return this; }
    public boolean has(String k) { return map.containsKey(k); }
    public Object opt(String k) { return map.get(k); }
    public String optString(String k, String def) {
        Object v = map.get(k);
        return v instanceof String ? (String) v : def;
    }
    public int optInt(String k, int def) {
        Object v = map.get(k);
        if (v instanceof Number) return ((Number) v).intValue();
        return def;
    }
    public boolean optBoolean(String k, boolean def) {
        Object v = map.get(k);
        if (v instanceof Boolean) return (Boolean) v;
        return def;
    }
    public Iterator<String> keys() { return map.keySet().iterator(); }
    public static String escape(String s) {
        return s.replace("\\", "\\\\").replace("\"", "\\\"");
    }
    @Override public String toString() {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Object> e : map.entrySet()) {
            if (!first) sb.append(",");
            first = false;
            sb.append('"').append(escape(e.getKey())).append("\":");
            Object v = e.getValue();
            if (v instanceof String) sb.append('"').append(escape((String) v)).append('"');
            else sb.append(String.valueOf(v));
        }
        sb.append("}");
        return sb.toString();
    }
}
""",
    "adapter/core/AdapterLog.java": """package adapter.core;
public class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void e(String t, String m, Throwable tr) {}
}
""",
    "adapter/core/OhTokenRegistry.java": """package adapter.core;
import android.os.IBinder;
import java.util.HashMap;
import java.util.Map;
public class OhTokenRegistry {
    public static final Map<Long, IBinder> map = new HashMap<>();
    public static IBinder findByOhToken(long addr) { return map.get(addr); }
}
""",
    "adapter/activity/IntentWantConverter.java": """package adapter.activity;
import android.os.Bundle;
import org.json.JSONObject;
import java.util.Iterator;
public class IntentWantConverter {
    public static String encodeExtrasJson(Bundle b) {
        JSONObject j = new JSONObject();
        for (String k : b.keySet()) j.put(k, b.get(k));
        return j.toString();
    }
    public static Bundle decodeExtrasJson(String s) {
        Bundle b = new Bundle();
        JSONObject j = new JSONObject(s);
        Iterator<String> it = j.keys();
        while (it.hasNext()) {
            String k = it.next();
            Object v = j.opt(k);
            if (v instanceof String) b.putString(k, (String) v);
            else if (v instanceof Integer) b.putInt(k, (Integer) v);
            else if (v instanceof Long) b.putLong(k, (Long) v);
            else if (v instanceof Boolean) b.putBoolean(k, (Boolean) v);
            else if (v instanceof Double) b.putDouble(k, (Double) v);
        }
        return b;
    }
}
""",
    "adapter/activity/PermissionRequestBridge.java": """package adapter.activity;
import android.app.ResultInfo;
import android.os.IBinder;
import java.util.ArrayList;
import java.util.List;
public class PermissionRequestBridge {
    public static final List<IBinder> deliveredTokens = new ArrayList<>();
    public static final List<ResultInfo> deliveredInfos = new ArrayList<>();
    static void deliver(IBinder token, ResultInfo info) {
        deliveredTokens.add(token);
        deliveredInfos.add(info);
    }
    static void reset() {
        deliveredTokens.clear();
        deliveredInfos.clear();
    }
}
""",
    "adapter/activity/TestDriver.java": """package adapter.activity;
import android.app.Activity;
import android.app.ResultInfo;
import android.content.Intent;
import android.net.Uri;
import android.os.IBinder;
import adapter.core.OhTokenRegistry;
import org.json.JSONObject;

public class TestDriver {
    private static int fails = 0;
    private static void check(boolean cond, String msg) {
        if (!cond) {
            fails++;
            System.err.println("FAIL: " + msg);
        } else {
            System.out.println("ok: " + msg);
        }
    }

    private static String simulateOhWantJson(int resultCode, CrossProcessResultBridge.PackedResult p) {
        JSONObject params = new JSONObject();
        params.put("__android_adapter_app", true);
        params.put("__android_result_code", resultCode);
        params.put("__android_result_has_data", p.hasData);
        if (p.action != null) params.put("__android_action", p.action);
        if (p.extrasJson != null) params.put("android_extras_json", p.extrasJson);
        JSONObject w = new JSONObject();
        w.put("action", p.action != null ? p.action : "");
        w.put("uri", p.uri != null ? p.uri : "");
        w.put("type", p.type != null ? p.type : "");
        w.put("parameters", params);
        return w.toString();
    }

    public static void main(String[] args) {
        IBinder callerToken = new IBinder() {};
        IBinder calleeToken = new IBinder() {};
        long ohCallerAddr = 0x7a001234L;

        // 1. Full RC-52 round-trip: startActivityForResult -> callee stash/pack -> OH SendResult -> deliver
        CrossProcessResultBridge.clearForTest();
        PermissionRequestBridge.reset();
        Intent startIntent = new Intent().setAction("org.westlake.TEST");
        CrossProcessResultBridge.attachStartRequest(startIntent, callerToken, "frag:1", 52);
        CrossProcessResultBridge.PendingStart ps = CrossProcessResultBridge.consumeStartRequest(startIntent);
        check(ps != null && ps.resultTo == callerToken && "frag:1".equals(ps.resultWho) && ps.requestCode == 52,
                "attach/consumeStartRequest preserved resultTo, resultWho, requestCode=52");
        check(CrossProcessResultBridge.consumeStartRequest(startIntent) == null,
                "consumeStartRequest is one-shot");

        CrossProcessResultBridge.registerPendingResult(ohCallerAddr, ps.requestCode, ps.resultTo, ps.resultWho);

        Intent calleeOut = new Intent()
                .setAction("org.westlake.RESULT")
                .setDataAndType(Uri.parse("content://probe/item/7"), "text/plain")
                .putExtra("rc52_echo", "ping52:pid=4321")
                .putExtra("count", 99);
        CrossProcessResultBridge.stashFinishResult(calleeToken, calleeOut);
        Intent taken = CrossProcessResultBridge.takeFinishResult(calleeToken);
        check(taken != null && "ping52:pid=4321".equals(taken.getStringExtra("rc52_echo")),
                "stash/takeFinishResult preserved rc52_echo payload");
        CrossProcessResultBridge.PackedResult packed = CrossProcessResultBridge.packResultIntent(taken);
        String ohWantJson = simulateOhWantJson(Activity.RESULT_OK, packed);

        CrossProcessResultBridge.onSendResult(ohCallerAddr, 52, Activity.RESULT_OK, ohWantJson);
        check(PermissionRequestBridge.deliveredTokens.size() == 1
                && PermissionRequestBridge.deliveredTokens.get(0) == callerToken,
                "onSendResult delivered to exact registered callerToken");
        ResultInfo info = PermissionRequestBridge.deliveredInfos.get(0);
        check(info.mRequestCode == 52 && "frag:1".equals(info.mResultWho)
                && info.mResultCode == Activity.RESULT_OK,
                "ResultInfo preserved requestCode=52, resultWho, RESULT_OK (-1)");
        check(info.mData != null
                && "org.westlake.RESULT".equals(info.mData.getAction())
                && "content://probe/item/7".equals(String.valueOf(info.mData.getData()))
                && "text/plain".equals(info.mData.getType())
                && "ping52:pid=4321".equals(info.mData.getStringExtra("rc52_echo"))
                && info.mData.getIntExtra("count", -1) == 99,
                "ResultInfo Intent preserved action, data+type, and extras");

        // 2. Null result Intent with RESULT_OK (-1)
        CrossProcessResultBridge.PackedResult nullPacked = CrossProcessResultBridge.packResultIntent(null);
        CrossProcessResultBridge.DecodedResult decNull = CrossProcessResultBridge.decodeResultWantJson(
                Activity.RESULT_OK, simulateOhWantJson(Activity.RESULT_OK, nullPacked));
        check(decNull.resultCode == Activity.RESULT_OK && decNull.data == null,
                "null result Intent preserves RESULT_OK (-1) and data==null");

        // 3. Non-null empty result Intent with RESULT_OK (-1)
        CrossProcessResultBridge.PackedResult emptyPacked = CrossProcessResultBridge.packResultIntent(new Intent());
        CrossProcessResultBridge.DecodedResult decEmpty = CrossProcessResultBridge.decodeResultWantJson(
                Activity.RESULT_OK, simulateOhWantJson(Activity.RESULT_OK, emptyPacked));
        check(decEmpty.resultCode == Activity.RESULT_OK && decEmpty.data != null,
                "empty non-null result Intent preserves RESULT_OK (-1) and data!=null");

        // 4. OH crash / swipe-away (resultCode=-1 without __android_result_code) -> RESULT_CANCELED (0)
        CrossProcessResultBridge.DecodedResult decCrash = CrossProcessResultBridge.decodeResultWantJson(
                -1, "{\\"action\\":\\"\\",\\"uri\\":\\"\\",\\"type\\":\\"\\",\\"parameters\\":{}}");
        check(decCrash.resultCode == Activity.RESULT_CANCELED && decCrash.data == null,
                "OH crash/cancel resultCode=-1 without adapter marker maps to RESULT_CANCELED (0)");

        // 5. Fallback to OhTokenRegistry.findByOhToken when no pending registration exists
        PermissionRequestBridge.reset();
        OhTokenRegistry.map.put(ohCallerAddr, callerToken);
        CrossProcessResultBridge.onSendResult(ohCallerAddr, 77, Activity.RESULT_FIRST_USER,
                simulateOhWantJson(Activity.RESULT_FIRST_USER, nullPacked));
        check(PermissionRequestBridge.deliveredTokens.size() == 1
                && PermissionRequestBridge.deliveredInfos.get(0).mRequestCode == 77
                && PermissionRequestBridge.deliveredInfos.get(0).mResultCode == Activity.RESULT_FIRST_USER,
                "OhTokenRegistry fallback delivers to root activity token");

        // 6. cancelPendingResult removes registration when StartAbility fails
        CrossProcessResultBridge.clearForTest();
        PermissionRequestBridge.reset();
        OhTokenRegistry.map.clear();
        CrossProcessResultBridge.registerPendingResult(ohCallerAddr, 88, callerToken, null);
        CrossProcessResultBridge.cancelPendingResult(ohCallerAddr, 88);
        CrossProcessResultBridge.onSendResult(ohCallerAddr, 88, Activity.RESULT_OK, ohWantJson);
        check(PermissionRequestBridge.deliveredTokens.isEmpty(),
                "cancelPendingResult prevents delivery after failed StartAbility");

        System.out.println(fails == 0 ? "PASS" : "FAILED " + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
""",
}


def check_jni_wire_contracts():
    checks = [
        ("src/framework/app-bridge/activity/jni/ability_scheduler_adapter.cpp",
         'callJavaVoidMethod("onSendResult", "(JIILjava/lang/String;)V"'),
        ("src/framework/app-bridge/activity/jni/oh_ability_manager_client.cpp",
         'want.ohParams[i] == "__android_oh_request_code"'),
        ("src/framework/app-bridge/activity/jni/oh_ability_manager_client.cpp",
         "proxy_->StartAbility(ohWant, callerToken,"),
        ("src/framework/app-bridge/activity/jni/oh_ability_manager_client.cpp",
         "Java_adapter_activity_ActivityClientControllerAdapter_nativeTerminateAbilityWithResult("),
        ("src/framework/app-bridge/window/jni/oh_scene_session_client.cpp",
         'resultWant.SetParam("__android_result_code", resultCode);'),
        ("src/framework/app-bridge/window/jni/oh_scene_session_client.cpp",
         'info->resultCode = (resultCode == -1) ? 0 : resultCode;'),
        ("src/framework/app-bridge/window/jni/window_session_adapter.cpp",
         '"nativeTerminateSessionWithResult"'),
        ("src/framework/app-bridge/window/jni/window_session_adapter.cpp",
         '"(IILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Z)I"'),
        ("src/framework/app-bridge/window/java/WindowSessionAdapter.java",
         "public static void flushPendingHeadlessTerminate(long ohTokenAddr, boolean isInitial)"),
        ("src/framework/app-bridge/activity/java/AbilitySchedulerBridge.java",
         "adapter.window.WindowSessionAdapter.flushPendingHeadlessTerminate("),
    ]
    for rel, needle in checks:
        text = (ROOT / rel).read_text()
        if needle not in text:
            raise AssertionError(f"missing wire contract {needle!r} in {rel}")
    print(f"ok: all {len(checks)} JNI wire-contract checks matched")


def main():
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        hostreq.skip(NAME, "JDK not available")

    check_jni_wire_contracts()

    with tempfile.TemporaryDirectory(prefix="oh-act-result-") as td:
        td_path = Path(td)
        src_files = []
        dst_bridge = td_path / "adapter/activity/CrossProcessResultBridge.java"
        dst_bridge.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(BRIDGE_SRC, dst_bridge)
        src_files.append(str(dst_bridge))
        for rel, body in STUBS.items():
            p = td_path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
            src_files.append(str(p))

        out_dir = td_path / "classes"
        out_dir.mkdir()
        r = subprocess.run([javac, "--release", "17", "-d", str(out_dir)] + src_files,
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            print(f"{NAME}: FAIL compile:\n{r.stderr}")
            return 1
        r = subprocess.run([java, "-cp", str(out_dir), "adapter.activity.TestDriver"],
                           capture_output=True, text=True, timeout=30)
        print(r.stdout, end="")
        if r.stderr:
            print(r.stderr, end="")
        if r.returncode != 0:
            print(f"{NAME}: FAIL (rc={r.returncode})")
            return 1

    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
