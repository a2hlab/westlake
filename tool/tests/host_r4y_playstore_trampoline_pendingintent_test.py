#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host + behavioral mutation tests for r4y:
  1. Gap A — Pre-connect & foreground caller OH SceneSession before early
     onCreate() StartAbility (trampoline), reuse on subsequent addToDisplay,
     direct terminate on headless finish (no duplicate connect), cleanup on INITIAL.
  2. Gap B — Authenticated creator-owned PendingIntent / IntentSender and
     same-process binder-bearing extra preservation across OpenHarmony Want JSON
     (PendingIntentController.onTransact/mintWantToken/redeemWantToken +
     IntentWantConverter), with strict P27 fail-closed, TTL, cancel, and
     bounded-table enforcement.
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if "--source-root" in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index("--source-root") + 1]).resolve()

PIC_REL = "src/framework/app-bridge/activity/java/PendingIntentController.java"
IWC_REL = "src/framework/app-bridge/activity/java/IntentWantConverter.java"
WSA_REL = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"
WCB_REL = "src/framework/app-bridge/window/java/WindowCallbackBridge.java"
ATM_REL = "src/framework/app-bridge/activity/java/ActivityTaskManagerAdapter.java"
GMM_REL = "src/framework/app-bridge/package-manager/java/GmsModernMetadata.java"
GPQ_REL = "src/framework/app-bridge/package-manager/java/GmsPackageQueries.java"
GPD_REL = "src/framework/app-bridge/package-manager/java/GmsProviderDirectory.java"
APR_REL = "src/framework/app-bridge/package-manager/java/AndroidPackageResolver.java"

# Minimal self-contained org.json implementation supporting JSONObject & JSONArray
# (scalars, nested arrays/objects, string escaping) so this suite runs darwin-safe
# both locally and on EC2 without external AOSP org.json jars.
ORG_JSON_STUBS = {
    "org/json/JSONException.java": """package org.json;
public class JSONException extends Exception {
    public JSONException(String msg) { super(msg); }
}
""",
    "org/json/JSONArray.java": """package org.json;
import java.util.*;
public class JSONArray {
    final List<Object> items = new ArrayList<>();
    public JSONArray() {}
    public JSONArray(String s) throws JSONException {
        Object parsed = JSONObject.parseValue(s, new int[]{0});
        if (!(parsed instanceof JSONArray)) throw new JSONException("Not array");
        items.addAll(((JSONArray) parsed).items);
    }
    public JSONArray put(Object v) { items.add(v); return this; }
    public int length() { return items.size(); }
    public Object get(int i) throws JSONException {
        if (i < 0 || i >= items.size()) throw new JSONException("OOB");
        return items.get(i);
    }
    public JSONObject optJSONObject(int i) {
        if (i < 0 || i >= items.size()) return null;
        Object v = items.get(i);
        return v instanceof JSONObject ? (JSONObject) v : null;
    }
    public String optString(int i, String def) {
        if (i < 0 || i >= items.size()) return def;
        Object v = items.get(i);
        return v == null ? def : String.valueOf(v);
    }
    @Override public String toString() {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < items.size(); i++) {
            if (i > 0) sb.append(',');
            JSONObject.appendValue(sb, items.get(i));
        }
        return sb.append(']').toString();
    }
}
""",
    "org/json/JSONObject.java": """package org.json;
import java.util.*;
public class JSONObject {
    final LinkedHashMap<String, Object> map = new LinkedHashMap<>();
    public JSONObject() {}
    public JSONObject(String s) throws JSONException {
        if (s == null) throw new JSONException("null");
        int[] pos = new int[]{0};
        Object parsed = parseValue(s, pos);
        if (!(parsed instanceof JSONObject)) throw new JSONException("Not object: " + s);
        map.putAll(((JSONObject) parsed).map);
    }
    public JSONObject put(String k, Object v) throws JSONException { map.put(k, v); return this; }
    public JSONObject put(String k, int v) throws JSONException { map.put(k, v); return this; }
    public JSONObject put(String k, long v) throws JSONException { map.put(k, v); return this; }
    public JSONObject put(String k, boolean v) throws JSONException { map.put(k, v); return this; }
    public JSONObject put(String k, double v) throws JSONException { map.put(k, v); return this; }
    public Object get(String k) throws JSONException {
        if (!map.containsKey(k)) throw new JSONException("missing " + k);
        return map.get(k);
    }
    public Iterator<String> keys() { return map.keySet().iterator(); }
    public boolean has(String k) { return map.containsKey(k); }
    public String optString(String k, String def) {
        Object v = map.get(k);
        return v == null ? def : String.valueOf(v);
    }
    public JSONObject optJSONObject(String k) {
        Object v = map.get(k);
        return v instanceof JSONObject ? (JSONObject) v : null;
    }
    public JSONArray optJSONArray(String k) {
        Object v = map.get(k);
        return v instanceof JSONArray ? (JSONArray) v : null;
    }
    @Override public String toString() {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Object> e : map.entrySet()) {
            if (!first) sb.append(',');
            first = false;
            appendString(sb, e.getKey());
            sb.append(':');
            appendValue(sb, e.getValue());
        }
        return sb.append('}').toString();
    }
    static void appendString(StringBuilder sb, String s) {
        sb.append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"' || c == '\\\\') sb.append('\\\\').append(c);
            else if (c == '\\n') sb.append("\\\\n");
            else if (c == '\\r') sb.append("\\\\r");
            else if (c == '\\t') sb.append("\\\\t");
            else sb.append(c);
        }
        sb.append('"');
    }
    static void appendValue(StringBuilder sb, Object v) {
        if (v == null) sb.append("null");
        else if (v instanceof String) appendString(sb, (String) v);
        else if (v instanceof Number || v instanceof Boolean || v instanceof JSONObject || v instanceof JSONArray) sb.append(v.toString());
        else appendString(sb, v.toString());
    }
    static void skipWs(String s, int[] p) {
        while (p[0] < s.length() && Character.isWhitespace(s.charAt(p[0]))) p[0]++;
    }
    static Object parseValue(String s, int[] p) throws JSONException {
        skipWs(s, p);
        if (p[0] >= s.length()) throw new JSONException("EOF");
        char c = s.charAt(p[0]);
        if (c == '{') return parseObj(s, p);
        if (c == '[') return parseArr(s, p);
        if (c == '"') return parseStr(s, p);
        if (s.startsWith("true", p[0])) { p[0] += 4; return Boolean.TRUE; }
        if (s.startsWith("false", p[0])) { p[0] += 5; return Boolean.FALSE; }
        if (s.startsWith("null", p[0])) { p[0] += 4; return null; }
        int start = p[0];
        while (p[0] < s.length() && "0123456789.-+eE".indexOf(s.charAt(p[0])) >= 0) p[0]++;
        String num = s.substring(start, p[0]);
        if (num.isEmpty()) throw new JSONException("Bad token at " + start);
        if (num.indexOf('.') >= 0 || num.indexOf('e') >= 0 || num.indexOf('E') >= 0) return Double.parseDouble(num);
        long lv = Long.parseLong(num);
        if (lv >= Integer.MIN_VALUE && lv <= Integer.MAX_VALUE) return (int) lv;
        return lv;
    }
    static String parseStr(String s, int[] p) throws JSONException {
        if (s.charAt(p[0]++) != '"') throw new JSONException("Expected quote");
        StringBuilder sb = new StringBuilder();
        while (p[0] < s.length()) {
            char c = s.charAt(p[0]++);
            if (c == '"') return sb.toString();
            if (c == '\\\\') {
                char e = s.charAt(p[0]++);
                if (e == 'n') sb.append('\\n');
                else if (e == 'r') sb.append('\\r');
                else if (e == 't') sb.append('\\t');
                else sb.append(e);
            } else sb.append(c);
        }
        throw new JSONException("Unterminated string");
    }
    static JSONObject parseObj(String s, int[] p) throws JSONException {
        p[0]++;
        JSONObject o = new JSONObject();
        skipWs(s, p);
        if (p[0] < s.length() && s.charAt(p[0]) == '}') { p[0]++; return o; }
        while (true) {
            skipWs(s, p);
            String k = parseStr(s, p);
            skipWs(s, p);
            if (s.charAt(p[0]++) != ':') throw new JSONException("Expected :");
            Object v = parseValue(s, p);
            o.map.put(k, v);
            skipWs(s, p);
            char sep = s.charAt(p[0]++);
            if (sep == '}') return o;
            if (sep != ',') throw new JSONException("Expected , or }");
        }
    }
    static JSONArray parseArr(String s, int[] p) throws JSONException {
        p[0]++;
        JSONArray a = new JSONArray();
        skipWs(s, p);
        if (p[0] < s.length() && s.charAt(p[0]) == ']') { p[0]++; return a; }
        while (true) {
            a.items.add(parseValue(s, p));
            skipWs(s, p);
            char sep = s.charAt(p[0]++);
            if (sep == ']') return a;
            if (sep != ',') throw new JSONException("Expected , or ]");
        }
    }
}
""",
}

ANDROID_STUBS = {
    "android/util/Base64.java": """package android.util;
public class Base64 {
    public static final int NO_WRAP = 2;
    public static final int NO_PADDING = 1;
    public static final int URL_SAFE = 8;
    public static String encodeToString(byte[] data, int flags) {
        if ((flags & URL_SAFE) != 0) {
            return java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(data);
        }
        return java.util.Base64.getEncoder().encodeToString(data);
    }
    public static byte[] decode(String s, int flags) {
        if ((flags & URL_SAFE) != 0) return java.util.Base64.getUrlDecoder().decode(s);
        return java.util.Base64.getDecoder().decode(s);
    }
}
""",
    "android/os/IBinder.java": """package android.os;
public interface IBinder {
    boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException;
}
""",
    "android/os/IInterface.java": """package android.os;
public interface IInterface {
    IBinder asBinder();
}
""",
    "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception { public RemoteException() {} public RemoteException(String m) { super(m); } }",
    "android/os/TransactionTooLargeException.java": "package android.os; public class TransactionTooLargeException extends RemoteException {}",
    "android/os/Parcelable.java": "package android.os; public interface Parcelable {}",
    "android/os/Binder.java": """package android.os;
public class Binder implements IBinder {
    @Override
    public final boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (data != null) data.setDataPosition(0);
        boolean ok = onTransact(code, data, reply, flags);
        if (reply != null) reply.setDataPosition(0);
        return ok;
    }
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        return false;
    }
}
""",
    "android/os/Parcel.java": """package android.os;
import java.io.*;
import java.util.*;
public class Parcel {
    private final List<Object> items = new ArrayList<>();
    private int pos = 0;
    private boolean hasBinder = false;
    public static Parcel obtain() { return new Parcel(); }
    public void recycle() {}
    public void setDataPosition(int p) { pos = p; }
    public void writeInterfaceToken(String desc) { items.add("__IFACE__:" + desc); }
    public void enforceInterface(String desc) {
        Object v = items.get(pos++);
        if (!("__IFACE__:" + desc).equals(v)) throw new SecurityException("Bad interface: " + v);
    }
    public void writeString(String s) { items.add(s); }
    public String readString() { return (String) items.get(pos++); }
    public void writeNoException() { items.add("__NO_EX__"); }
    public void readException() {
        Object v = items.get(pos++);
        if (!"__NO_EX__".equals(v)) throw new RuntimeException("Parcel exception: " + v);
    }
    public void writeValue(Object v) {
        if (v instanceof IBinder || v instanceof android.app.PendingIntent
                || v instanceof android.content.IntentSender
                || v instanceof BinderBearingExtra) {
            hasBinder = true;
        } else if (v instanceof Bundle) {
            checkBundle((Bundle) v);
        }
        items.add(v);
    }
    private void checkBundle(Bundle b) {
        for (String k : b.keySet()) {
            Object v = b.get(k);
            if (v instanceof IBinder || v instanceof android.app.PendingIntent
                    || v instanceof android.content.IntentSender
                    || v instanceof BinderBearingExtra) {
                hasBinder = true;
            } else if (v instanceof Bundle) {
                checkBundle((Bundle) v);
            }
        }
    }
    public void writeBundle(Bundle b) {
        checkBundle(b);
        items.add(b == null ? null : new Bundle(b));
    }
    public Bundle readBundle(ClassLoader cl) {
        return (Bundle) items.get(pos++);
    }
    public byte[] marshall() {
        if (hasBinder) {
            throw new RuntimeException("Tried to marshall a Parcel that contains objects (binders or FDs).");
        }
        try {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            ObjectOutputStream oos = new ObjectOutputStream(bos);
            oos.writeObject(items);
            oos.flush();
            return bos.toByteArray();
        } catch (IOException e) {
            throw new RuntimeException("Marshall failed: " + e, e);
        }
    }
    @SuppressWarnings("unchecked")
    public void unmarshall(byte[] data, int off, int len) {
        try {
            ObjectInputStream ois = new ObjectInputStream(new ByteArrayInputStream(data, off, len));
            items.clear();
            items.addAll((List<Object>) ois.readObject());
            pos = 0;
        } catch (Exception e) {
            throw new RuntimeException("Unmarshall failed: " + e, e);
        }
    }
}
""",
    "android/os/BinderBearingExtra.java": """package android.os;
public class BinderBearingExtra implements Parcelable {
    public final String tag;
    public BinderBearingExtra(String tag) { this.tag = tag; }
}
""",
    "android/os/CustomParcelable.java": """package android.os;
public class CustomParcelable implements Parcelable, java.io.Serializable {
    public final String payload;
    public CustomParcelable(String payload) { this.payload = payload; }
}
""",
    "android/os/Bundle.java": """package android.os;
import java.util.*;
public class Bundle implements Parcelable, java.io.Serializable {
    private final LinkedHashMap<String, Object> map = new LinkedHashMap<>();
    public Bundle() {}
    public Bundle(Bundle other) {
        if (other != null) {
            for (Map.Entry<String, Object> e : other.map.entrySet()) {
                Object v = e.getValue();
                map.put(e.getKey(), v instanceof Bundle ? new Bundle((Bundle) v) : v);
            }
        }
    }
    public void setClassLoader(ClassLoader cl) {}
    public void setDefusable(boolean d) {}
    public boolean hasFileDescriptors() { return false; }
    public Set<String> keySet() { return map.keySet(); }
    public Object get(String k) { return map.get(k); }
    public void remove(String k) { map.remove(k); }
    public void putString(String k, String v) { map.put(k, v); }
    public void putInt(String k, int v) { map.put(k, v); }
    public void putLong(String k, long v) { map.put(k, v); }
    public void putBoolean(String k, boolean v) { map.put(k, v); }
    public void putDouble(String k, double v) { map.put(k, v); }
    public void putParcelable(String k, Parcelable v) { map.put(k, v); }
    public void putBinder(String k, IBinder v) { map.put(k, v); }
    public void putBundle(String k, Bundle v) { map.put(k, v); }
    public void putAll(Bundle o) { if (o != null) map.putAll(o.map); }
    public Bundle getBundle(String k) { Object v = map.get(k); return v instanceof Bundle ? (Bundle) v : null; }
    @SuppressWarnings("unchecked")
    public <T> T getParcelable(String k) {
        Object v = map.get(k);
        return (T) v;
    }
    public String getString(String k) { Object v = map.get(k); return v instanceof String ? (String) v : null; }
    public long getLong(String k, long d) { Object v = map.get(k); return v instanceof Long ? (Long) v : d; }
}
""",
    "android/os/SystemClock.java": """package android.os;
public class SystemClock {
    public static long elapsed = 10_000L;
    public static long elapsedRealtime() { return elapsed; }
    public static long uptimeMillis() { return elapsed; }
}
""",
    "android/os/Process.java": "package android.os; public class Process { public static final int INVALID_UID = -1; public static int myUid() { return 20010202; } public static int myPid() { return 5689; } }",
    "android/os/UserHandle.java": "package android.os; public class UserHandle { public static final int USER_CURRENT = -2; public static int myUserId() { return 0; } }",
    "android/os/Build.java": "package android.os; public class Build { public static class VERSION_CODES { public static final int UPSIDE_DOWN_CAKE = 34; } }",
    "android/os/Looper.java": "package android.os; public class Looper { private static final Looper M = new Looper(); public static Looper getMainLooper() { return M; } }",
    "android/os/Handler.java": "package android.os; public class Handler { public Handler(Looper l) {} public boolean post(Runnable r) { r.run(); return true; } }",
    "android/os/RemoteCallbackList.java": """package android.os;
import java.util.*;
public class RemoteCallbackList<E extends IInterface> {
    private final List<E> list = new ArrayList<>();
    public boolean register(E cb) { return list.add(cb); }
    public boolean unregister(E cb) { return list.remove(cb); }
    public int getRegisteredCallbackCount() { return list.size(); }
    public int beginBroadcast() { return list.size(); }
    public E getBroadcastItem(int i) { return list.get(i); }
    public void finishBroadcast() {}
    public void kill() { list.clear(); }
}
""",
    "android/net/Uri.java": """package android.net;
public class Uri {
    private final String raw;
    private Uri(String raw) { this.raw = raw; }
    public static Uri parse(String s) { return new Uri(s); }
    public String getScheme() { int i = raw.indexOf(':'); return i > 0 ? raw.substring(0, i) : null; }
    public String getSchemeSpecificPart() { int i = raw.indexOf(':'); return i > 0 ? raw.substring(i + 1) : raw; }
    @Override public String toString() { return raw; }
}
""",
    "android/content/ComponentName.java": """package android.content;
public class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
    public void appendShortString(StringBuilder sb) { sb.append(pkg).append('/').append(cls); }
}
""",
    "android/content/IIntentSender.java": """package android.content;
import android.os.*;
public interface IIntentSender extends IInterface {
    void send(int code, Intent intent, String resolvedType, IBinder allowlistToken,
            IIntentReceiver finishedReceiver, String requiredPermission, Bundle options) throws RemoteException;
    abstract class Stub extends Binder implements IIntentSender {
        @Override public IBinder asBinder() { return this; }
        public static IIntentSender asInterface(IBinder b) {
            if (b instanceof IIntentSender) return (IIntentSender) b;
            return new Proxy(b);
        }
        public static class Proxy implements IIntentSender {
            private final IBinder remote;
            public Proxy(IBinder r) { this.remote = r; }
            @Override public IBinder asBinder() { return remote; }
            @Override public void send(int code, Intent intent, String resolvedType, IBinder allowlistToken,
                    IIntentReceiver finishedReceiver, String requiredPermission, Bundle options) {}
        }
    }
}
""",
    "android/content/IIntentReceiver.java": """package android.content;
import android.os.*;
public interface IIntentReceiver extends IInterface {
    void performReceive(Intent intent, int resultCode, String data, Bundle extras,
            boolean ordered, boolean sticky, int sendingUser) throws RemoteException;
}
""",
    "android/content/IntentSender.java": """package android.content;
import android.os.Parcelable;
public class IntentSender implements Parcelable {
    private final IIntentSender target;
    public IntentSender(IIntentSender target) { this.target = target; }
    public IIntentSender getTarget() { return target; }
}
""",
    "android/app/PendingIntent.java": """package android.app;
import android.content.*;
import android.os.*;
public class PendingIntent implements Parcelable {
    public static final int FLAG_ONE_SHOT = 1 << 30;
    public static final int FLAG_NO_CREATE = 1 << 29;
    public static final int FLAG_CANCEL_CURRENT = 1 << 28;
    public static final int FLAG_UPDATE_CURRENT = 1 << 27;
    public static final int FLAG_IMMUTABLE = 1 << 26;
    private final IIntentSender target;
    public PendingIntent(IIntentSender target) { this.target = target; }
    public IIntentSender getTarget() { return target; }
    public IntentSender getIntentSender() { return new IntentSender(target); }
    public static boolean isNewMutableDisallowedImplicitPendingIntent(int flags, Intent intent, boolean isActivityResult) { return false; }
}
""",
    "android/content/Intent.java": """package android.content;
import android.net.Uri;
import android.os.*;
import java.util.*;
public class Intent {
    public static final String ACTION_MAIN = "android.intent.action.MAIN";
    public static final String ACTION_VIEW = "android.intent.action.VIEW";
    public static final String ACTION_SEND = "android.intent.action.SEND";
    public static final String ACTION_SEND_MULTIPLE = "android.intent.action.SEND_MULTIPLE";
    public static final String ACTION_EDIT = "android.intent.action.EDIT";
    public static final String ACTION_DIAL = "android.intent.action.DIAL";
    public static final String ACTION_CALL = "android.intent.action.CALL";
    public static final String ACTION_SENDTO = "android.intent.action.SENDTO";
    public static final String ACTION_SEARCH = "android.intent.action.SEARCH";
    public static final String ACTION_WEB_SEARCH = "android.intent.action.WEB_SEARCH";
    public static final String ACTION_CREATE_DOCUMENT = "android.intent.action.CREATE_DOCUMENT";
    public static final String ACTION_OPEN_DOCUMENT = "android.intent.action.OPEN_DOCUMENT";
    public static final String ACTION_PICK = "android.intent.action.PICK";
    public static final String ACTION_GET_CONTENT = "android.intent.action.GET_CONTENT";
    public static final String CATEGORY_DEFAULT = "android.intent.category.DEFAULT";
    public static final String CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER";
    public static final String CATEGORY_BROWSABLE = "android.intent.category.BROWSABLE";
    public static final String CATEGORY_HOME = "android.intent.category.HOME";
    public static final int FLAG_RECEIVER_BOOT_UPGRADE = 0x02000000;
    public static final int EXTENDED_FLAG_FILTER_MISMATCH = 1;
    public static final int IMMUTABLE_FLAGS = 0xC3;
    public static final int FILL_IN_DATA = 2;
    private ComponentName comp;
    private String action, type, pkg;
    private Uri data;
    private Bundle extras;
    private int flags;
    private Set<String> categories;
    public Intent() {}
    public Intent(String action) { this.action = action; }
    public Intent(Intent o) {
        if (o != null) {
            this.comp = o.comp; this.action = o.action; this.type = o.type;
            this.pkg = o.pkg; this.data = o.data; this.flags = o.flags;
            if (o.extras != null) this.extras = new Bundle(o.extras);
            if (o.categories != null) this.categories = new HashSet<>(o.categories);
        }
    }
    public ComponentName getComponent() { return comp; }
    public Intent setComponent(ComponentName c) { this.comp = c; return this; }
    public String getAction() { return action; }
    public Intent setAction(String a) { this.action = a; return this; }
    public String getType() { return type; }
    public String getPackage() { return pkg; }
    public Uri getData() { return data; }
    public Intent setData(Uri u) { this.data = u; return this; }
    public Set<String> getCategories() { return categories; }
    public Bundle getExtras() { return extras; }
    public Intent putExtras(Bundle b) {
        if (b != null) { if (extras == null) extras = new Bundle(); extras.putAll(b); }
        return this;
    }
    public void replaceExtras(Intent src) { extras = (src != null && src.extras != null) ? new Bundle(src.extras) : null; }
    public boolean hasFileDescriptors() { return false; }
    public int getFlags() { return flags; }
    public Intent setFlags(int f) { this.flags = f; return this; }
    public Intent addFlags(int f) { this.flags |= f; return this; }
    public void removeExtendedFlags(int f) {}
    public void setDefusable(boolean d) {}
    public int fillIn(Intent other, int f) { return 0; }
    public boolean filterEquals(Intent o) { return Objects.equals(action, o == null ? null : o.action); }
    public int filterHashCode() { return Objects.hashCode(action); }
    public String toShortString(boolean a, boolean b, boolean c, boolean d) { return String.valueOf(comp); }
}
""",
    "android/app/Activity.java": "package android.app; public class Activity { public static final int RESULT_CANCELED = 0; public boolean isFinishing() { return false; } }",
    "android/app/Application.java": """package android.app;
public class Application {
    public static class AppInfo { public int targetSdkVersion = 34; }
    public AppInfo getApplicationInfo() { return new AppInfo(); }
    public ClassLoader getClassLoader() { return Application.class.getClassLoader(); }
}
""",
    "android/app/ActivityThread.java": """package android.app;
import android.os.IBinder;
public class ActivityThread {
    public static String pkg = "com.google.android.gms";
    private static final Application APP = new Application();
    private static final ActivityThread AT = new ActivityThread();
    public static String currentPackageName() { return pkg; }
    public static Application currentApplication() { return APP; }
    public static ActivityThread currentActivityThread() { return AT; }
    public Activity getActivity(IBinder t) { return new Activity(); }
}
""",
    "android/app/IApplicationThread.java": "package android.app; public interface IApplicationThread {}",
    "android/app/ActivityOptions.java": "package android.app; import android.os.Bundle; public class ActivityOptions { public static ActivityOptions fromBundle(Bundle b) { return null; } public int getPendingIntentLaunchFlags() { return 0; } }",
    "android/app/AppOpsManager.java": "package android.app; public class AppOpsManager { public static final int OP_NONE = -1; }",
    "android/app/ResultInfo.java": "package android.app; import android.content.Intent; public class ResultInfo { public ResultInfo(String w, int r, int c, Intent d) {} }",
    "android/app/ActivityManager.java": """package android.app;
public class ActivityManager {
    public static final int INTENT_SENDER_UNKNOWN = 0;
    public static final int INTENT_SENDER_BROADCAST = 1;
    public static final int INTENT_SENDER_ACTIVITY = 2;
    public static final int INTENT_SENDER_ACTIVITY_RESULT = 3;
    public static final int INTENT_SENDER_SERVICE = 4;
    public static final int INTENT_SENDER_FOREGROUND_SERVICE = 5;
    public static final int START_SUCCESS = 0;
    public static final int START_CANCELED = -96;
    public static final int BROADCAST_SUCCESS = 0;
    public static class PendingIntentInfo {
        public PendingIntentInfo(String p, int u, boolean im, int t) {}
    }
}
""",
    "com/android/internal/os/IResultReceiver.java": """package com.android.internal.os;
import android.os.*;
public interface IResultReceiver extends IInterface {
    void send(int resultCode, Bundle resultData) throws RemoteException;
}
""",
    "adapter/core/AdapterLog.java": """package adapter.core;
public class AdapterLog {
    public static void d(String t, String m) {}
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void w(String t, String m, Throwable tr) {}
    public static void e(String t, String m, Throwable tr) {}
    public static void bridged(String t, String m) {}
    public static void noEquiv(String t, String m) {}
}
""",
    "adapter/activity/D2BinderProxy.java": """package adapter.activity;
import android.os.*;
/** Simulated authenticated D2 proxy forwarding onTransact to creator's local IBinder. */
final class D2BinderProxy extends Binder {
    final IBinder remoteTarget;
    final String creatorPkg;
    int transactCount = 0;
    D2BinderProxy(IBinder remoteTarget, String creatorPkg) {
        this.remoteTarget = remoteTarget;
        this.creatorPkg = creatorPkg;
    }
    @Override
    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        transactCount++;
        String saved = android.app.ActivityThread.pkg;
        android.app.ActivityThread.pkg = creatorPkg;
        try {
            return remoteTarget.transact(code, data, reply, flags);
        } finally {
            android.app.ActivityThread.pkg = saved;
        }
    }
}
""",
    "adapter/activity/ActivityTaskManagerAdapter.java": """package adapter.activity;
import android.app.*;
import android.content.Intent;
import android.os.*;
public class ActivityTaskManagerAdapter {
    private static final ActivityTaskManagerAdapter I = new ActivityTaskManagerAdapter();
    public static ActivityTaskManagerAdapter getInstance() { return I; }
    public int startActivity(IApplicationThread c, String p, String f, Intent i, String rt, IBinder r, String rw, int rc, int fl, Object pr, Bundle o) throws RemoteException { return 0; }
    public int startActivities(IApplicationThread c, String p, String f, Intent[] i, String[] rt, IBinder r, Bundle o, int u) throws RemoteException { return 0; }
}
""",
    "adapter/activity/ActivityManagerAdapter.java": """package adapter.activity;
import android.app.*;
import android.content.*;
import android.os.*;
public class ActivityManagerAdapter {
    private static final ActivityManagerAdapter I = new ActivityManagerAdapter();
    public static ActivityManagerAdapter getInstance() { return I; }
    public int broadcastIntentWithFeature(IApplicationThread c, String f, Intent i, String rt, IIntentReceiver fr, int rc, String rd, Bundle re, String[] rp, String[] ep, String[] pp, int op, Bundle bo, boolean s, boolean st, int u) throws RemoteException { return 0; }
    public ComponentName startService(IApplicationThread c, Intent i, String rt, boolean fg, String p, String f, int u) throws RemoteException { return null; }
}
""",
    "adapter/activity/PermissionRequestBridge.java": """package adapter.activity;
import android.app.ResultInfo;
import android.os.IBinder;
public class PermissionRequestBridge {
    public static void deliver(IBinder token, ResultInfo info) {}
}
""",
}

HARNESS = """package adapter.activity;

import android.app.ActivityManager;
import android.app.ActivityThread;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.IIntentSender;
import android.content.Intent;
import android.content.IntentSender;
import android.os.Binder;
import android.os.BinderBearingExtra;
import android.os.Bundle;
import android.os.CustomParcelable;
import android.os.IBinder;
import android.os.Parcel;
import android.os.RemoteException;
import android.os.SystemClock;

public class R4yPendingIntentHarness {
    static int checks = 0;
    static void check(boolean cond, String msg) {
        checks++;
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }

    public static void main(String[] args) throws Exception {
        PendingIntentController pic = PendingIntentController.getInstance();

        // 1. GMS creates a real PendingIntentRecord (UnpackingRedirectActivity flow)
        ActivityThread.pkg = "com.google.android.gms";
        Intent authInner = new Intent("com.google.android.gms.auth.LOGIN");
        authInner.setComponent(new ComponentName("com.google.android.gms", "com.google.android.gms.auth.MinuteMaidActivity"));
        IIntentSender gmsSender = pic.getIntentSender(
                ActivityManager.INTENT_SENDER_ACTIVITY, "com.google.android.gms", null,
                null, null, 77, new Intent[]{authInner}, new String[]{null},
                PendingIntent.FLAG_IMMUTABLE, null, 0);
        check(gmsSender instanceof PendingIntentController.PendingIntentRecord, "GMS created real PendingIntentRecord");

        // 2. Play Store receives KEY_INTENT containing PendingIntent wrapping D2BinderProxy -> gmsSender
        D2BinderProxy proxyToGms = new D2BinderProxy(gmsSender.asBinder(), "com.google.android.gms");
        PendingIntent piInVending = new PendingIntent(IIntentSender.Stub.asInterface(proxyToGms));

        ActivityThread.pkg = "com.android.vending";
        Intent keyIntent = new Intent();
        keyIntent.setComponent(new ComponentName("com.google.android.gms",
                "com.google.android.gms.auth.uiflows.common.UnpackingRedirectActivity"));
        Bundle keyExtras = new Bundle();
        keyExtras.putParcelable("target", piInVending);
        keyExtras.putParcelable("co_parcel", new CustomParcelable("preserve_me"));
        keyExtras.putLong("session_id", 9876543210123L);
        keyExtras.putString("caller_hint", "vending");
        Bundle nested = new Bundle();
        nested.putParcelable("nested_is", piInVending.getIntentSender());
        keyExtras.putBundle("nested", nested);
        keyIntent.putExtras(keyExtras);

        // 2a. intentToWantTargetOnly must NOT trigger D2 mint transaction
        int beforeProbe = proxyToGms.transactCount;
        IntentWantConverter.WantParams targetOnly = IntentWantConverter.intentToWantTargetOnly(keyIntent);
        check("com.google.android.gms".equals(targetOnly.bundleName), "targetOnly resolves bundle");
        check(targetOnly.extrasJson == null, "targetOnly skips extrasJson");
        check(proxyToGms.transactCount == beforeProbe, "targetOnly must not transact D2 proxy");

        // 2b. Full intentToWant from Play Store -> GMS triggers D2 token mint + lossless marshall
        IntentWantConverter.WantParams want = IntentWantConverter.intentToWant(keyIntent);
        check(proxyToGms.transactCount == beforeProbe + 2, "minted tokens for top PI + nested IS via D2");
        check(want.extrasJson != null && want.extrasJson.contains("__oh_pending_intents"), "Want JSON carries PI token metadata");
        check(want.extrasJson.contains("__oh_extras_parcel"), "Co-resident Parcelables marshalled losslessly after PI extraction");
        check(!want.extrasJson.contains("PendingIntent@"), "target key must not degrade to PendingIntent.toString()");

        // 3. GMS receives Want and decodes via wantJsonToIntent / decodeExtrasJson
        ActivityThread.pkg = "com.google.android.gms";
        Bundle decodedInGms = IntentWantConverter.decodeExtrasJson(want.extrasJson);
        check(decodedInGms != null, "GMS decoded bundle");
        PendingIntent restoredPi = decodedInGms.getParcelable("target");
        check(restoredPi != null, "GMS restored PendingIntent");
        check(restoredPi.getTarget() == gmsSender, "Restored PendingIntent wraps EXACT original GMS PendingIntentRecord");
        CustomParcelable coParcel = decodedInGms.getParcelable("co_parcel");
        check(coParcel != null && "preserve_me".equals(coParcel.payload), "Co-resident CustomParcelable survived losslessly");
        check(decodedInGms.getLong("session_id", 0L) == 9876543210123L, "64-bit long preserved");
        Bundle restoredNested = decodedInGms.getBundle("nested");
        check(restoredNested != null, "Nested bundle restored");
        IntentSender restoredIs = restoredNested.getParcelable("nested_is");
        check(restoredIs != null && restoredIs.getTarget() == gmsSender, "Nested IntentSender restored to exact GMS record");

        // 4. Fail-closed: Play Store cannot mint GMS's PendingIntent for a third-party destination (com.evil.app)
        ActivityThread.pkg = "com.android.vending";
        Intent evilIntent = new Intent();
        evilIntent.setComponent(new ComponentName("com.evil.app", "com.evil.app.StealActivity"));
        Bundle evilExtras = new Bundle();
        evilExtras.putParcelable("target", piInVending);
        evilIntent.putExtras(evilExtras);
        IntentWantConverter.WantParams evilWant = IntentWantConverter.intentToWant(evilIntent);
        check(evilWant.extrasJson == null || !evilWant.extrasJson.contains("__oh_pending_intents"),
                "Creator MUST refuse minting PendingIntent token for third-party destPackage");

        // 5. Fail-closed: wrong package cannot redeem a GMS-minted token even if it gets the Want JSON
        ActivityThread.pkg = "com.evil.app";
        Bundle decodedInEvil = IntentWantConverter.decodeExtrasJson(want.extrasJson);
        check(decodedInEvil.getParcelable("target") == null, "Foreign package MUST NOT redeem GMS token");

        // 6. Fail-closed: non-D2BinderProxy foreign IBinder MUST NOT be transacted
        final int[] rawTransacts = {0};
        IBinder rawForeign = new Binder() {
            @Override protected boolean onTransact(int c, Parcel d, Parcel r, int f) {
                rawTransacts[0]++;
                r.writeNoException();
                r.writeString("forged-token");
                return true;
            }
        };
        check(pic.mintWantToken(IIntentSender.Stub.asInterface(rawForeign), "com.google.android.gms") == null,
                "Non-D2BinderProxy IBinder must fail closed");
        check(rawTransacts[0] == 0, "Non-D2BinderProxy IBinder must never be transacted");

        // 7. Fail-closed: forged / empty token returns null
        ActivityThread.pkg = "com.google.android.gms";
        check(pic.redeemWantToken(null) == null, "null token fails closed");
        check(pic.redeemWantToken("") == null, "empty token fails closed");
        check(pic.redeemWantToken("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA") == null, "forged token fails closed");

        // 8. Fail-closed: TTL expiration
        long t0 = SystemClock.elapsed;
        String ttlTok = pic.mintWantToken(gmsSender, "com.google.android.gms");
        check(ttlTok != null && pic.redeemWantToken(ttlTok) == gmsSender, "Fresh token redeems");
        SystemClock.elapsed = t0 + PendingIntentController.WANT_TOKEN_TTL_MS + 1L;
        check(pic.redeemWantToken(ttlTok) == null, "Expired token MUST fail closed");
        SystemClock.elapsed = t0;

        // 9. Fail-closed: cancellation revokes previously minted tokens immediately AND blocks new mints
        IIntentSender cancelSender = pic.getIntentSender(
                ActivityManager.INTENT_SENDER_ACTIVITY, "com.google.android.gms", null,
                null, null, 88, new Intent[]{authInner}, new String[]{null},
                PendingIntent.FLAG_IMMUTABLE, null, 0);
        int countBeforeCancelMint = pic.wantTokenCount();
        String cancelTok = pic.mintWantToken(cancelSender, "com.google.android.gms");
        check(cancelTok != null, "Live record mints token");
        check(pic.wantTokenCount() == countBeforeCancelMint + 1, "Token table grew by 1");
        pic.cancelIntentSender(cancelSender);
        check(pic.wantTokenCount() == countBeforeCancelMint, "cancelIntentSender must immediately evict record's Want tokens");
        check(pic.redeemWantToken(cancelTok) == null, "Canceled record MUST invalidate previously minted tokens");
        check(pic.mintWantToken(cancelSender, "com.google.android.gms") == null, "Canceled record MUST refuse new mints");

        // 10. Bounded token table (MAX_WANT_TOKENS = 256): oldest evicted when cap exceeded
        String firstBounded = pic.mintWantToken(gmsSender, "com.google.android.gms");
        check(firstBounded != null, "First bounded token minted");
        String lastBounded = null;
        for (int i = 0; i < PendingIntentController.MAX_WANT_TOKENS + 5; i++) {
            lastBounded = pic.mintWantToken(gmsSender, "com.google.android.gms");
        }
        check(pic.redeemWantToken(firstBounded) == null, "Oldest token evicted beyond MAX_WANT_TOKENS");
        check(pic.redeemWantToken(lastBounded) == gmsSender, "Newest token still valid");

        // 11. Same-process binder-bearing extra (e.g. AccountAuthenticatorResponse) preserved;
        //     cross-process non-PendingIntent binder-bearing extra MUST NOT be stashed!
        ActivityThread.pkg = "com.google.android.gms";
        BinderBearingExtra authResp = new BinderBearingExtra("acct-resp-1");
        Intent sameProcIntent = new Intent();
        sameProcIntent.setComponent(new ComponentName("com.google.android.gms", "com.google.android.gms.auth.AddAccount"));
        Bundle sameExtras = new Bundle();
        sameExtras.putParcelable("accountAuthenticatorResponse", authResp);
        sameExtras.putString("flow", "add");
        sameProcIntent.putExtras(sameExtras);
        IntentWantConverter.WantParams sameWant = IntentWantConverter.intentToWant(sameProcIntent);
        Bundle sameDecoded = IntentWantConverter.decodeExtrasJson(sameWant.extrasJson);
        BinderBearingExtra restoredResp = sameDecoded.getParcelable("accountAuthenticatorResponse");
        check(restoredResp == authResp, "Same-process binder-bearing extra preserved intact");
        check("add".equals(sameDecoded.getString("flow")), "Same-process scalar preserved");

        // Cross-process non-PI binder extra must stay fail-closed at BOTH IntentWantConverter and PendingIntentController
        check(pic.mintLocalExtraToken(authResp, "com.other.app") == null,
                "PendingIntentController.mintLocalExtraToken MUST reject foreign destPackage");
        Intent crossProcIntent = new Intent();
        crossProcIntent.setComponent(new ComponentName("com.other.app", "com.other.app.Main"));
        Bundle crossExtras = new Bundle();
        crossExtras.putParcelable("accountAuthenticatorResponse", authResp);
        crossProcIntent.putExtras(crossExtras);
        IntentWantConverter.WantParams crossWant = IntentWantConverter.intentToWant(crossProcIntent);
        check(crossWant.extrasJson == null || !crossWant.extrasJson.contains("__oh_pending_intents"),
                "Cross-process non-PI binder extra MUST NOT be stashed");

        System.out.println("R4Y_GAP_B_PASS checks=" + checks);
    }
}
"""


def compile_and_run_gap_b(pic_src: str, iwc_src: str) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory(prefix="r4y_gapb_") as td:
        tmp = Path(td)
        src_dir = tmp / "src"
        out_dir = tmp / "out"
        out_dir.mkdir()
        all_files = []
        for rel, code in {**ORG_JSON_STUBS, **ANDROID_STUBS}.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(code)
            all_files.append(str(p))
        pic_p = src_dir / "adapter/activity/PendingIntentController.java"
        pic_p.parent.mkdir(parents=True, exist_ok=True)
        pic_p.write_text(pic_src)
        all_files.append(str(pic_p))

        iwc_p = src_dir / "adapter/activity/IntentWantConverter.java"
        iwc_p.write_text(iwc_src)
        all_files.append(str(iwc_p))

        h_p = src_dir / "adapter/activity/R4yPendingIntentHarness.java"
        h_p.write_text(HARNESS)
        all_files.append(str(h_p))

        cp = subprocess.run(["javac", "--release", "17", "-d", str(out_dir), *all_files],
                            capture_output=True, text=True)
        if cp.returncode != 0:
            return cp.returncode, cp.stdout, "JAVAC_FAIL:\n" + cp.stderr
        run = subprocess.run(["java", "-cp", str(out_dir), "adapter.activity.R4yPendingIntentHarness"],
                             capture_output=True, text=True, timeout=30)
        return run.returncode, run.stdout, run.stderr


def check_gap_a_contracts(wsa_src: str, wcb_src: str, atm_src: str) -> list[str]:
    errors = []
    # 1. ActivityTaskManagerAdapter.startFromWant calls ensureSessionForegroundForStart before PendingOhLaunchGate.begin
    m_sfw = re.search(r"static int startFromWant\([^{]+\{(.*?)\n    \}", atm_src, re.S)
    if not m_sfw:
        errors.append("startFromWant missing")
    else:
        body = m_sfw.group(1)
        i_ens = body.find("ensureSessionForegroundForStart(callerOhTokenAddr)")
        i_beg = body.find("PendingOhLaunchGate.begin(")
        if i_ens < 0 or i_beg < 0 or i_ens > i_beg:
            errors.append("startFromWant must invoke ensureSessionForegroundForStart before PendingOhLaunchGate.begin")
        if "if (callerOhTokenAddr != 0L)" not in body[:i_ens]:
            errors.append("startFromWant must guard ensureSessionForegroundForStart with callerOhTokenAddr != 0L")

    # 2. resolvesThroughOh uses intentToWantTargetOnly
    m_res = re.search(r"private static boolean resolvesThroughOh\([^{]+\{(.*?)\n    \}", atm_src, re.S)
    if not m_res or "intentToWantTargetOnly(intent)" not in m_res.group(1):
        errors.append("resolvesThroughOh must use IntentWantConverter.intentToWantTargetOnly")

    # 3. WindowSessionAdapter.ensureSessionForegroundForStart connects + shows + stores mainSessionId & rebind origin
    m_ens = re.search(r"public static int ensureSessionForegroundForStart\([^{]+\{(.*?)\n    \}", wsa_src, re.S)
    if not m_ens:
        errors.append("ensureSessionForegroundForStart missing")
    else:
        b = m_ens.group(1)
        for req in (
            "OhTokenRegistry.isDestroying(activityToken)",
            "mainWindowRecordOf(activityToken) != null",
            "tasks.sessionIdOf(activityToken) > 0",
            "sPreconnectedSessions.get(ohTokenAddr)",
            "nativeCreateSession(placeholder,",
            "nativeShowWindow(sessionId)",
            "sPreconnectedSessions.put(ohTokenAddr, sessionId)",
            "OhTokenRegistry.setMainSessionId(activityToken, sessionId)",
            "WindowCallbackBridge.rememberRebindOrigin(sessionId, placeholder)",
            "AppSchedulerBridge.beginSessionInfoWait()",
            "AppSchedulerBridge.endSessionInfoWait()",
        ):
            if req not in b:
                errors.append(f"ensureSessionForegroundForStart missing {req}")

    # 4. terminateUnconnectedSessionWithResult terminates pre-connected session directly (no duplicate connect)
    m_term = re.search(r"public static int terminateUnconnectedSessionWithResult\([^{]+\{(.*?)\n    \}", wsa_src, re.S)
    if not m_term:
        errors.append("terminateUnconnectedSessionWithResult missing")
    else:
        b = m_term.group(1)
        if "Integer preId = sPreconnectedSessions.remove(ohTokenAddr);" not in b:
            errors.append("terminateUnconnectedSessionWithResult must remove pre-connected session")
        if "nativeTerminateSession(preId, resultCode)" not in b:
            errors.append("terminateUnconnectedSessionWithResult must terminate pre-connected session directly")

    # 5. flushPendingHeadlessTerminate signals waiters & cleans up pre-connected session on isInitial
    m_fl = re.search(r"public static void flushPendingHeadlessTerminate\([^{]+\{(.*?)\n    \}", wsa_src, re.S)
    if not m_fl:
        errors.append("flushPendingHeadlessTerminate missing")
    else:
        b = m_fl.group(1)
        if "sSessionInfoSignals.get(ohTokenAddr)" not in b or "signal.notifyAll()" not in b:
            errors.append("flushPendingHeadlessTerminate must notify SessionInfo waiters")
        if "if (isInitial)" not in b or "sPreconnectedSessions.remove(ohTokenAddr)" not in b or "nativeDestroySession(preId)" not in b:
            errors.append("flushPendingHeadlessTerminate must destroy un-adopted pre-connected session on INITIAL")

    # 6. addToDisplayAsUser reuse path clears sPreconnectedSessions and calls onRootWindowConnected
    if "sPreconnectedSessions.remove(ohTokenAddr)" not in wsa_src or "onRootWindowConnected(attrs.token, existing)" not in wsa_src:
        errors.append("addToDisplayAsUser reuse path must clear sPreconnectedSessions and notify onRootWindowConnected")

    # 7. WindowCallbackBridge PreconnectPlaceholder silent guards
    for req in (
        "static final class PreconnectPlaceholder extends android.os.Binder",
        "wObj instanceof PreconnectPlaceholder",
        "b instanceof PreconnectPlaceholder",
        "androidWindow instanceof PreconnectPlaceholder",
    ):
        if req not in wcb_src:
            errors.append(f"WindowCallbackBridge missing {req}")
    return errors


def check_gap_c_contracts(gmm_src: str, gpq_src: str, gpd_src: str, apr_src: str):
    errors = []
    # 1. GmsModernMetadata.read enforces requireCurrent BEFORE fastKey cache hit and binds fastKey to leaseIdentity
    m_read = re.search(r"static AndroidPackage read\(BmsInstallationIdentity identity,Runnable requireCurrent\)\s*\{(.*?)\n    \}", gmm_src, re.S)
    if not m_read:
        errors.append("GmsModernMetadata.read missing")
    else:
        b = m_read.group(1)
        idx_req = b.find("requireCurrent.run();")
        idx_fk = b.find('String fastKey = identity.leaseIdentity() + "::" + cfgKey;')
        idx_get = b.find("CACHE.get(fastKey)")
        idx_cb = b.find("committedBase(identity)")
        if idx_req < 0 or idx_fk < 0 or idx_get < 0 or idx_cb < 0:
            errors.append("GmsModernMetadata.read missing fastKey/requireCurrent/committedBase")
        elif not (idx_req < idx_fk < idx_get < idx_cb):
            errors.append("GmsModernMetadata.read ordering violation: requireCurrent -> fastKey -> CACHE.get -> committedBase")

    # 2. GmsPackageQueries.View.visibleInSnapshot enforces caller identity/user/policy while batch callers verify requireSnapshotCurrent
    m_vis = re.search(r"boolean visibleInSnapshot\(String name\)\s*\{(.*?)\n        \}", gpq_src, re.S)
    if not m_vis:
        errors.append("GmsPackageQueries.View.visibleInSnapshot missing")
    else:
        b = m_vis.group(1)
        for req in (
            "if(targetUser!=user)return false;",
            "if(!complete)return visible(name);",
            "if(calling==null||calling.identity.uid!=self.uid||calling.identity.installTime!=self.installTime)",
            "return policy.canQuery(",
        ):
            if req not in b:
                errors.append(f"GmsPackageQueries.View.visibleInSnapshot missing {req}")
    if gpq_src.count("visibleInSnapshot(") < 4:
        errors.append("GmsPackageQueries must use visibleInSnapshot in visibleNames, visibleCoreCataloguePackages, visibleCoreCatalogueForUser")

    # 3. GmsProviderDirectory.prewarmCompleteView keys PREWARMED_LEASES by leaseIdentity (bounded) & populates view.metadata
    if "PREWARMED_LEASES.contains(e.identity.leaseIdentity())" not in gpd_src:
        errors.append("GmsProviderDirectory must key PREWARMED_LEASES by e.identity.leaseIdentity()")
    if "if (PREWARMED_LEASES.size() > 1024) PREWARMED_LEASES.clear();" not in gpd_src:
        errors.append("GmsProviderDirectory PREWARMED_LEASES must be bounded")
    if "view.metadata.putIfAbsent(entry.identity.packageName, parsed);" not in gpd_src:
        errors.append("GmsProviderDirectory.prewarmCompleteView must populate view.metadata")

    # 4. AndroidPackageResolver.implicitCandidates parallelizes cold core-catalogue APK pre-warming
    if '"AprPkgWarm-" + i' not in apr_src or "if (unparsedCore.size() >= 4)" not in apr_src:
        errors.append("AndroidPackageResolver.implicitCandidates missing parallel cold pre-warm")
    return errors


MUTANTS = [
    ("R4Y_M01_mint_allows_foreign_dest", "pic",
     "if (ownPkg == null || !ownPkg.equals(destPackage)) {\n            return null;\n        }",
     "if (ownPkg == null) {\n            return null;\n        }"),
    ("R4Y_M02_mint_allows_canceled_record", "pic",
     "if (rec.canceled) return null;\n            pruneWantTokensLocked(now);",
     "pruneWantTokensLocked(now);"),
    ("R4Y_M03_cancel_keeps_stale_want_token", "pic",
     """        Iterator<Map.Entry<String, WantTokenEntry>> wit = mWantTokens.entrySet().iterator();
        while (wit.hasNext()) {
            if (wit.next().getValue().record == rec) {
                wit.remove();
            }
        }""",
     ""),
    ("R4Y_M04_redeem_skips_ttl_check", "pic",
     "if (entry.expiresAtMs < now || entry.record.canceled\n                    || !ownPkg.equals(entry.destPackage)) {",
     "if (entry.record.canceled || !ownPkg.equals(entry.destPackage)) {"),
    ("R4Y_M05_redeem_skips_dest_pkg_check", "pic",
     "if (entry.expiresAtMs < now || entry.record.canceled\n                    || !ownPkg.equals(entry.destPackage)) {",
     "if (entry.expiresAtMs < now || entry.record.canceled) {"),
    ("R4Y_M06_mint_allows_non_d2_binder", "pic",
     "if (!(binder instanceof D2BinderProxy)) {\n            return null;\n        }",
     "if (binder == null) {\n            return null;\n        }"),
    ("R4Y_M07_unbounded_want_token_table", "pic",
     """        while (mWantTokens.size() >= MAX_WANT_TOKENS) {
            Iterator<String> oldest = mWantTokens.keySet().iterator();
            if (!oldest.hasNext()) break;
            oldest.next();
            oldest.remove();
        }""",
     ""),
    ("R4Y_M08_cross_proc_stashes_non_pi_binder", "pic",
     "if (ownPkg == null || !ownPkg.equals(destPackage)) return null;\n        long now = SystemClock.elapsedRealtime();\n        synchronized (mLock) {\n            pruneLocalExtrasLocked(now);",
     "if (ownPkg == null) return null;\n        long now = SystemClock.elapsedRealtime();\n        synchronized (mLock) {\n            pruneLocalExtrasLocked(now);"),
    ("R4Y_M09_skip_restore_after_parcel_unmarshal", "iwc",
     "restorePendingIntents(json, result);\n            return result;",
     "return result;"),
    ("R4Y_M10_drop_preconnect_before_start", "atm",
     "adapter.window.WindowSessionAdapter.ensureSessionForegroundForStart(callerOhTokenAddr);",
     ""),
    ("R4Y_M11_preconnect_skips_foreground_show", "wsa",
     "int showRc = nativeShowWindow(sessionId);",
     "int showRc = 0;"),
    ("R4Y_M12_headless_term_ignores_preconnected", "wsa",
     "if (ohTokenAddr == 0L) return Integer.MIN_VALUE;\n        Integer preId = sPreconnectedSessions.remove(ohTokenAddr);",
     "if (ohTokenAddr == 0L) return Integer.MIN_VALUE;\n        Integer preId = null;"),
    ("R4Y_M13_skip_flush_app_foregrounded", "wsa",
     "adapter.activity.AppSchedulerBridge.beginSessionInfoWait();",
     ""),
    ("R4Y_M14_gmm_fastkey_skips_require_current", "gmm",
     "        final Context context=parsingContext();\n        requireCurrent.run();",
     "        final Context context=parsingContext();"),
    ("R4Y_M15_gmm_fastkey_drops_lease_identity", "gmm",
     'String fastKey = identity.leaseIdentity() + "::" + cfgKey;',
     'String fastKey = identity.packageName + "::" + cfgKey;'),
    ("R4Y_M16_gpq_visible_in_snapshot_skips_incomplete_check", "gpq",
     "            if(!complete)return visible(name);",
     "            if(!complete)return true;"),
    ("R4Y_M17_gpd_prewarm_key_drops_lease", "gpd",
     "&& !PREWARMED_LEASES.contains(e.identity.leaseIdentity()))",
     "&& !PREWARMED_LEASES.contains(e.identity.packageName))"),
]


def main():
    pic_src = (ROOT / PIC_REL).read_text()
    iwc_src = (ROOT / IWC_REL).read_text()
    wsa_src = (ROOT / WSA_REL).read_text()
    wcb_src = (ROOT / WCB_REL).read_text()
    atm_src = (ROOT / ATM_REL).read_text()
    gmm_src = (ROOT / GMM_REL).read_text()
    gpq_src = (ROOT / GPQ_REL).read_text()
    gpd_src = (ROOT / GPD_REL).read_text()
    apr_src = (ROOT / APR_REL).read_text()

    rc, out, err = compile_and_run_gap_b(pic_src, iwc_src)
    if rc != 0 or "R4Y_GAP_B_PASS" not in out:
        print(out, err, file=sys.stderr)
        sys.exit(1)
    print(f"[PASS] baseline Gap B (PendingIntent + IntentWantConverter): {out.strip()}")

    errs = check_gap_a_contracts(wsa_src, wcb_src, atm_src)
    if errs:
        print("[FAIL] baseline Gap A contracts:", errs, file=sys.stderr)
        sys.exit(1)
    print("[PASS] baseline Gap A (trampoline SceneSession pre-connect/reuse/cleanup): 7 contract groups OK")

    cerrs = check_gap_c_contracts(gmm_src, gpq_src, gpd_src, apr_src)
    if cerrs:
        print("[FAIL] baseline Gap C contracts:", cerrs, file=sys.stderr)
        sys.exit(1)
    print("[PASS] baseline Gap C (core catalogue/provider directory scalability): 4 contract groups OK")

    killed = 0
    for name, target, old, new in MUTANTS:
        srcs = {
            "pic": pic_src, "iwc": iwc_src, "wsa": wsa_src, "wcb": wcb_src, "atm": atm_src,
            "gmm": gmm_src, "gpq": gpq_src, "gpd": gpd_src, "apr": apr_src,
        }
        if srcs[target].count(old) != 1:
            print(f"[BADPAT] {name}: expected 1 occurrence in {target}, found {srcs[target].count(old)}", file=sys.stderr)
            sys.exit(1)
        srcs[target] = srcs[target].replace(old, new, 1)
        if target in ("pic", "iwc"):
            mrc, mout, merr = compile_and_run_gap_b(srcs["pic"], srcs["iwc"])
            if mrc == 0 and "R4Y_GAP_B_PASS" in mout:
                print(f"[SURVIVED] {name}", file=sys.stderr)
                sys.exit(1)
        elif target in ("wsa", "wcb", "atm"):
            merrs = check_gap_a_contracts(srcs["wsa"], srcs["wcb"], srcs["atm"])
            if not merrs:
                print(f"[SURVIVED] {name}", file=sys.stderr)
                sys.exit(1)
        else:
            merrs = check_gap_c_contracts(srcs["gmm"], srcs["gpq"], srcs["gpd"], srcs["apr"])
            if not merrs:
                print(f"[SURVIVED] {name}", file=sys.stderr)
                sys.exit(1)
        killed += 1
        print(f"[KILLED] {name}")

    print(f"R4Y_HOST_TEST_PASS mutants_killed={killed}/{len(MUTANTS)}")


if __name__ == "__main__":
    main()
