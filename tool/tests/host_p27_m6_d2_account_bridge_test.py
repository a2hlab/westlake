#!/usr/bin/env python3
# host-suite: darwin-safe
"""Table-driven host test & mutation suite for PR-M6 (D2 Account Bridge B1 / M4-04 + 0600 store perms).

Compiles and executes the REAL production classes:
  - src/framework/app-bridge/account/java/AccountManagerAdapter.java
  - src/framework/app-bridge/account/java/AccountLogic.java
  - src/framework/app-bridge/account/java/AccountStoreFile.java
  - src/framework/app-bridge/core/java/AccountServiceCall.java
  - src/framework/app-bridge/activity/java/D2HandleTransport.java
  - src/framework/app-bridge/activity/java/D2ServiceRouter.java
  - src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java

Covers every approved row of the PR-M6 Decision Table (M1-M8, P1-P4, Decisions 1a/2a/3a/4a),
including deterministic CountDownLatch concurrency tests and --selftest-mutations.

Run: python3 tool/tests/host_p27_m6_d2_account_bridge_test.py [--selftest-mutations]
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import hostreq  # noqa: E402
try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ADAPTER = "src/framework/app-bridge/account/java/AccountManagerAdapter.java"
LOGIC = "src/framework/app-bridge/account/java/AccountLogic.java"
STORE = "src/framework/app-bridge/account/java/AccountStoreFile.java"
ASC = "src/framework/app-bridge/core/java/AccountServiceCall.java"
TRANSPORT = "src/framework/app-bridge/activity/java/D2HandleTransport.java"
ROUTER = "src/framework/app-bridge/activity/java/D2ServiceRouter.java"
BMS_ID = "src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java"
SCHED = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"

PROD_FILES = {
    ADAPTER: "adapter/account/AccountManagerAdapter.java",
    LOGIC: "adapter/account/AccountLogic.java",
    STORE: "adapter/account/AccountStoreFile.java",
    ASC: "adapter/core/AccountServiceCall.java",
    TRANSPORT: "adapter/activity/D2HandleTransport.java",
    ROUTER: "adapter/activity/D2ServiceRouter.java",
    BMS_ID: "adapter/packagemanager/BmsInstallationIdentity.java",
}

STUBS = {
    "adapter/core/GmsD2Feature.java": r"""
package adapter.core;
public final class GmsD2Feature {
    public static volatile boolean ENABLED = false;
    public static volatile java.util.function.BooleanSupplier OVERRIDE = null;
    public static boolean enabled() {
        java.util.function.BooleanSupplier o = OVERRIDE;
        return o != null ? o.getAsBoolean() : ENABLED;
    }
}
""",
    "adapter/core/AdapterLog.java": r"""
package adapter.core;
public final class AdapterLog {
    public static void i(String tag, String msg) {}
    public static void w(String tag, String msg) {}
    public static void e(String tag, String msg) {}
}
""",
    "adapter/activity/ActivityManagerAdapter.java": r"""
package adapter.activity;
import android.content.Intent;
public final class ActivityManagerAdapter {
    private static final ActivityManagerAdapter INSTANCE = new ActivityManagerAdapter();
    public static ActivityManagerAdapter getInstance() { return INSTANCE; }
    public int deliverToOwnReceivers(Intent intent) { return 0; }
}
""",
    "adapter/activity/D2RemoteServiceBindings.java": r"""
package adapter.activity;
import android.app.Application;
public final class D2RemoteServiceBindings {
    public static volatile Object CURRENT_LISTENER = new Object();
    public static Object startAndGetListenerIdentity(Application app, String process) { return CURRENT_LISTENER; }
    public static boolean isCurrentListener(Object id) { return id != null && id == CURRENT_LISTENER; }
}
""",
    "adapter/activity/D2AndroidHandleTransport.java": r"""
package adapter.activity;
import android.os.IBinder;
import java.io.IOException;
public final class D2AndroidHandleTransport {
    public static volatile D2HandleTransport<IBinder> IMPL;
    public static D2HandleTransport<IBinder> get() { return IMPL; }
    public static D2HandleTransport.Registration register(D2HandleTransport<IBinder> transport,
            D2HandleTransport.Kind kind, D2ServiceRouter.Target target,
            D2HandleTransport.EndpointFactory<IBinder> factory, Object listenerIdentity) throws IOException {
        return transport.register(kind, target, factory);
    }
}
""",
    "adapter/packagemanager/GmsPackageTrust.java": r"""
package adapter.packagemanager;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
public final class GmsPackageTrust {
    public static final Map<String, BmsInstallationIdentity> IDENTITIES = new ConcurrentHashMap<>();
    public static volatile boolean THROW_ON_LOOKUP = false;
    public static volatile java.util.function.Consumer<String> BEFORE_LOOKUP_HOOK = null;
    public static volatile java.util.function.Consumer<String> AFTER_LOOKUP_HOOK = null;
    // Deliberately fail closed if anything in AccountManagerAdapter still calls GmsPackageTrust.currentIdentity
    // (which in production requires M4-03 sub-flags/principal); D2 account bridge MUST use PackageManagerAdapter.d2Installation!
    public static BmsInstallationIdentity currentIdentity(String pkg, boolean m403) {
        throw new IllegalStateException("M4-03 principal not initialized (must use PackageManagerAdapter.d2Installation)");
    }
    public static BmsInstallationIdentity currentIdentity(String pkg) {
        return currentIdentity(pkg, false);
    }
}
""",
    "adapter/packagemanager/PackageManagerAdapter.java": r"""
package adapter.packagemanager;
import java.util.Collections;
import java.util.List;
public final class PackageManagerAdapter {
    public record D2Installation(String bundle, int uid, int user, int token, String codePath,
            String fingerprint, long installTime, long updateTime, long version,
            List<String> uidMembers) {}
    public static D2Installation d2Installation(int expectedUid, String pkg) {
        if (GmsPackageTrust.THROW_ON_LOOKUP) throw new IllegalStateException("BMS unavailable");
        if (pkg == null || pkg.isEmpty() || expectedUid < -1) return null;
        java.util.function.Consumer<String> bh = GmsPackageTrust.BEFORE_LOOKUP_HOOK;
        if (bh != null && expectedUid >= 0) bh.accept(pkg);
        BmsInstallationIdentity id = GmsPackageTrust.IDENTITIES.get(pkg);
        java.util.function.Consumer<String> h = GmsPackageTrust.AFTER_LOOKUP_HOOK;
        if (h != null && expectedUid >= 0) h.accept(pkg);
        if (id == null) return null;
        if (expectedUid >= 0 && id.uid != expectedUid) return null;
        int user = id.uid / 200000;
        return new D2Installation(id.packageName, id.uid, user, 1, id.codePath,
                id.signerFingerprint, id.installTime, id.updateTime, 1L, Collections.singletonList(id.packageName));
    }
}
""",
    "adapter/account/SessionBundleCrypto.java": r"""
package adapter.account;
import android.app.ActivityThread;
import android.os.Bundle;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.concurrent.atomic.AtomicLong;
public final class SessionBundleCrypto {
    private static final SessionBundleCrypto INSTANCE = new SessionBundleCrypto();
    private static final AtomicLong SEQ = new AtomicLong(1);
    public static SessionBundleCrypto getInstance() { return INSTANCE; }
    private static String key() {
        String p = ActivityThread.currentProcessName();
        if (p != null && !p.isEmpty()) return p;
        android.app.Application a = ActivityThread.currentApplication();
        return a != null ? a.getPackageName() : "default";
    }
    public Bundle encryptBundle(Bundle bundle) throws GeneralSecurityException {
        Bundle out = new Bundle();
        String k = key();
        long id = SEQ.getAndIncrement();
        out.putString("__enc_key", k);
        out.putByteArray("cipher", (k + ":" + id).getBytes(StandardCharsets.UTF_8));
        out.putByteArray("mac", ("mac:" + id).getBytes(StandardCharsets.UTF_8));
        out.putByteArray("iv", ("iv:" + id).getBytes(StandardCharsets.UTF_8));
        out.putBundle("__payload", new Bundle(bundle));
        return out;
    }
    public Bundle decryptBundle(Bundle bundle) throws GeneralSecurityException {
        if (bundle == null) return null;
        String k = bundle.getString("__enc_key");
        if (!key().equals(k)) return null;
        Bundle p = bundle.getBundle("__payload");
        return p == null ? null : new Bundle(p);
    }
}
""",
    "org/xmlpull/v1/XmlPullParserException.java": r"""
package org.xmlpull.v1;
public class XmlPullParserException extends Exception {
    public XmlPullParserException(String msg) { super(msg); }
}
""",
    "org/xmlpull/v1/XmlPullParser.java": r"""
package org.xmlpull.v1;
import java.io.IOException;
public interface XmlPullParser {
    int START_DOCUMENT = 0;
    int END_DOCUMENT = 1;
    int START_TAG = 2;
    int next() throws IOException, XmlPullParserException;
    String getName();
}
""",
    "android/util/AttributeSet.java": r"""
package android.util;
public interface AttributeSet {}
""",
    "android/util/Xml.java": r"""
package android.util;
import org.xmlpull.v1.XmlPullParser;
public final class Xml {
    public static AttributeSet asAttributeSet(XmlPullParser p) {
        return (p instanceof AttributeSet) ? (AttributeSet) p : new AttributeSet() {};
    }
}
""",
    "com/android/internal/R.java": r"""
package com.android.internal;
public final class R {
    public static final class styleable {
        public static final int[] AccountAuthenticator = new int[5];
        public static final int AccountAuthenticator_accountType = 0;
        public static final int AccountAuthenticator_label = 1;
        public static final int AccountAuthenticator_icon = 2;
        public static final int AccountAuthenticator_smallIcon = 3;
        public static final int AccountAuthenticator_accountPreferences = 4;
        public static final int AccountAuthenticator_customTokens = 5;
    }
}
""",
    "android/os/RemoteException.java": r"""
package android.os;
public class RemoteException extends Exception {
    public RemoteException() { super(); }
    public RemoteException(String msg) { super(msg); }
}
""",
    "android/os/IBinder.java": r"""
package android.os;
public interface IBinder {}
""",
    "android/os/Process.java": r"""
package android.os;
public final class Process {
    public static final ThreadLocal<Integer> THREAD_UID = new ThreadLocal<>();
    public static volatile int MY_UID = 10100;
    public static volatile int MY_PID = 5000;
    public static int myUid() { Integer u = THREAD_UID.get(); return u != null ? u : MY_UID; }
    public static int myPid() { return MY_PID; }
}
""",
    "android/os/Binder.java": r"""
package android.os;
public class Binder implements IBinder {
    public static final ThreadLocal<Integer> THREAD_CALLING_UID = new ThreadLocal<>();
    public static final ThreadLocal<Integer> THREAD_CALLING_PID = new ThreadLocal<>();
    public static volatile int CALLING_UID = 10100;
    public static volatile int CALLING_PID = 5000;
    private static final java.util.concurrent.atomic.AtomicLong NEXT_TOK = new java.util.concurrent.atomic.AtomicLong(1L);
    private static final java.util.concurrent.ConcurrentHashMap<Long, Integer[]> SAVED = new java.util.concurrent.ConcurrentHashMap<>();
    public static int getCallingUid() { Integer u = THREAD_CALLING_UID.get(); return u != null ? u : CALLING_UID; }
    public static int getCallingPid() { Integer p = THREAD_CALLING_PID.get(); return p != null ? p : CALLING_PID; }
    public static long clearCallingIdentity() {
        long tok = NEXT_TOK.getAndIncrement();
        SAVED.put(tok, new Integer[] { THREAD_CALLING_UID.get(), THREAD_CALLING_PID.get() });
        THREAD_CALLING_UID.set(Process.myUid());
        THREAD_CALLING_PID.set(Process.myPid());
        return tok;
    }
    public static void restoreCallingIdentity(long token) {
        Integer[] prev = SAVED.remove(token);
        if (prev == null) return;
        if (prev[0] == null) THREAD_CALLING_UID.remove(); else THREAD_CALLING_UID.set(prev[0]);
        if (prev[1] == null) THREAD_CALLING_PID.remove(); else THREAD_CALLING_PID.set(prev[1]);
    }
}
""",
    "android/os/UserHandle.java": r"""
package android.os;
public final class UserHandle {
    public static volatile int MY_USER_ID = 0;
    public final int id;
    public UserHandle(int id) { this.id = id; }
    public static int myUserId() { return MY_USER_ID; }
    public static int getUserId(int uid) { return uid / 100000; }
}
""",
    "android/os/Parcelable.java": r"""
package android.os;
public interface Parcelable {}
""",
    "android/os/Parcel.java": r"""
package android.os;
public final class Parcel {
    public static Parcel obtain() { return new Parcel(); }
    public void writeBundle(Bundle b) {}
    public void setDataPosition(int pos) {}
    public Bundle readBundle() { return new Bundle(); }
    public void recycle() {}
}
""",
    "android/os/Bundle.java": r"""
package android.os;
import java.util.*;
public final class Bundle implements Parcelable {
    private final Map<String, Object> m = new LinkedHashMap<>();
    public Bundle() {}
    public Bundle(Bundle other) { if (other != null) m.putAll(other.m); }
    public static Bundle setDefusable(Bundle b, boolean d) { return b; }
    public Set<String> keySet() { return new LinkedHashSet<>(m.keySet()); }
    public int size() { return m.size(); }
    public boolean isEmpty() { return m.isEmpty(); }
    public boolean containsKey(String k) { return m.containsKey(k); }
    public Object get(String k) { return m.get(k); }
    public String getString(String k) { Object v = m.get(k); return v instanceof String ? (String) v : null; }
    public int getInt(String k, int def) { Object v = m.get(k); return v instanceof Integer ? (Integer) v : def; }
    public long getLong(String k, long def) { Object v = m.get(k); return v instanceof Long ? (Long) v : def; }
    public boolean getBoolean(String k, boolean def) { Object v = m.get(k); return v instanceof Boolean ? (Boolean) v : def; }
    public Bundle getBundle(String k) { Object v = m.get(k); return v instanceof Bundle ? (Bundle) v : null; }
    public Parcelable getParcelable(String k) { Object v = m.get(k); return v instanceof Parcelable ? (Parcelable) v : null; }
    @SuppressWarnings("unchecked")
    public <T> T getParcelable(String k, Class<T> cls) { Object v = m.get(k); return cls.isInstance(v) ? (T) v : null; }
    public void putString(String k, String v) { m.put(k, v); }
    public void putInt(String k, int v) { m.put(k, v); }
    public void putLong(String k, long v) { m.put(k, v); }
    public void putBoolean(String k, boolean v) { m.put(k, v); }
    public void putBundle(String k, Bundle v) { m.put(k, v); }
    public void putParcelable(String k, Parcelable v) { m.put(k, v); }
    public void putParcelableArray(String k, Parcelable[] v) { m.put(k, v); }
    public Parcelable[] getParcelableArray(String k) { Object v = m.get(k); return v instanceof Parcelable[] ? (Parcelable[]) v : null; }
    public void putByteArray(String k, byte[] v) { m.put(k, v); }
    public byte[] getByteArray(String k) { Object v = m.get(k); return v instanceof byte[] ? (byte[]) v : null; }
    public void putAll(Bundle other) { if (other != null) m.putAll(other.m); }
    public void remove(String k) { m.remove(k); }
}
""",
    "android/content/ComponentName.java": r"""
package android.content;
import java.util.Objects;
public final class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
    public String flattenToShortString() { return pkg + "/" + cls; }
    @Override public boolean equals(Object o) {
        if (!(o instanceof ComponentName)) return false;
        ComponentName c = (ComponentName) o;
        return Objects.equals(pkg, c.pkg) && Objects.equals(cls, c.cls);
    }
    @Override public int hashCode() { return Objects.hash(pkg, cls); }
}
""",
    "android/content/ClipData.java": r"""
package android.content;
public final class ClipData {
    public static ClipData newPlainText(CharSequence label, CharSequence text) { return new ClipData(); }
    public int getItemCount() { return 0; }
    public Item getItemAt(int i) { return new Item(); }
    public static final class Item {
        public Intent getIntent() { return null; }
    }
}
""",
    "android/content/Intent.java": r"""
package android.content;
import android.os.Parcelable;
public class Intent implements Parcelable {
    public static final int FLAG_RECEIVER_REGISTERED_ONLY = 1;
    public static final int FLAG_RECEIVER_REGISTERED_ONLY_BEFORE_BOOT = 2;
    public static final int FLAG_RECEIVER_INCLUDE_BACKGROUND = 4;
    public static final int FLAG_GRANT_READ_URI_PERMISSION = 1 << 4;
    public static final int FLAG_GRANT_WRITE_URI_PERMISSION = 1 << 5;
    public static final int FLAG_GRANT_PERSISTABLE_URI_PERMISSION = 1 << 6;
    public static final int FLAG_GRANT_PREFIX_URI_PERMISSION = 1 << 7;
    private String action, pkg;
    private ComponentName cn;
    private int flags;
    public Intent() {}
    public Intent(String action) { this.action = action; }
    public Intent(Intent o) { this.action = o.action; this.pkg = o.pkg; this.cn = o.cn; this.flags = o.flags; }
    public String getAction() { return action; }
    public String getPackage() { return pkg; }
    public Intent setPackage(String p) { this.pkg = p; return this; }
    public Intent setComponent(ComponentName c) { this.cn = c; return this; }
    public ComponentName getComponent() { return cn; }
    public Intent setFlags(int f) { this.flags = f; return this; }
    public int getFlags() { return flags; }
    public Intent putExtra(String k, String v) { return this; }
    public String getScheme() { return null; }
    public ClipData getClipData() { return null; }
    public void setClipData(ClipData c) {}
    public Intent getSelector() { return null; }
    public Intent setSelector(Intent s) { return this; }
    public boolean filterEquals(Intent other) { return other != null; }
    public void migrateExtraStreamToClipData(Context c) {}
    public Intent setClass(Context c, Class<?> cls) { return this; }
    public Intent setClassName(String p, String c) { return this; }
}
""",
    "android/content/IntentSender.java": r"""
package android.content;
public final class IntentSender {}
""",
    "android/content/ServiceConnection.java": r"""
package android.content;
import android.os.IBinder;
public interface ServiceConnection {
    void onServiceConnected(ComponentName name, IBinder service);
    void onServiceDisconnected(ComponentName name);
    default void onNullBinding(ComponentName name) {}
}
""",
    "android/content/pm/ApplicationInfo.java": r"""
package android.content.pm;
public class ApplicationInfo {
    public String packageName;
    public String processName;
    public int uid;
    public int targetSdkVersion = 34;
}
""",
    "android/content/pm/ActivityInfo.java": r"""
package android.content.pm;
import android.content.ComponentName;
public class ActivityInfo {
    public String packageName;
    public String name;
    public boolean exported;
    public ApplicationInfo applicationInfo = new ApplicationInfo();
    public int getUid() { return applicationInfo != null ? applicationInfo.uid : -1; }
    public ComponentName getComponentName() { return new ComponentName(packageName, name); }
}
""",
    "android/content/pm/ServiceInfo.java": r"""
package android.content.pm;
import android.content.res.XmlResourceParser;
import android.os.Bundle;
public class ServiceInfo {
    public String packageName;
    public String name;
    public String processName;
    public Bundle metaData;
    public ApplicationInfo applicationInfo;
    public XmlResourceParser xmlParser;
    public XmlResourceParser loadXmlMetaData(PackageManager pm, String name) { return xmlParser; }
}
""",
    "android/content/pm/ResolveInfo.java": r"""
package android.content.pm;
public class ResolveInfo {
    public ServiceInfo serviceInfo;
    public ActivityInfo activityInfo;
}
""",
    "android/content/res/XmlResourceParser.java": r"""
package android.content.res;
import org.xmlpull.v1.XmlPullParser;
import android.util.AttributeSet;
public interface XmlResourceParser extends XmlPullParser, AttributeSet, AutoCloseable {
    @Override void close();
}
""",
    "android/content/res/TypedArray.java": r"""
package android.content.res;
public class TypedArray {
    public final String accountType;
    public final boolean customTokens;
    public TypedArray(String accountType, boolean customTokens) {
        this.accountType = accountType;
        this.customTokens = customTokens;
    }
    public String getString(int idx) { return accountType; }
    public int getResourceId(int idx, int def) { return 0; }
    public boolean getBoolean(int idx, boolean def) { return customTokens; }
    public void recycle() {}
}
""",
    "android/content/res/Resources.java": r"""
package android.content.res;
import android.util.AttributeSet;
public class Resources {
    public interface AttrLookup { TypedArray lookup(AttributeSet attrs); }
    private final AttrLookup lookup;
    public Resources(AttrLookup lookup) { this.lookup = lookup; }
    public TypedArray obtainAttributes(AttributeSet attrs, int[] styleable) { return lookup.lookup(attrs); }
}
""",
    "android/content/pm/PackageManager.java": r"""
package android.content.pm;
import android.content.ComponentName;
import android.content.Intent;
import android.content.res.Resources;
import java.util.Collections;
import java.util.List;
public class PackageManager {
    public static final int PERMISSION_GRANTED = 0;
    public static final int PERMISSION_DENIED = -1;
    public static final int SIGNATURE_MATCH = 0;
    public static final int SIGNATURE_NO_MATCH = -3;
    public static final int GET_META_DATA = 128;
    public static final int MATCH_DIRECT_BOOT_AWARE = 0x00080000;
    public static final int MATCH_DIRECT_BOOT_UNAWARE = 0x00040000;
    public static class NameNotFoundException extends Exception {}
    public int getPackageUidAsUser(String pkg, int userId) throws NameNotFoundException { throw new NameNotFoundException(); }
    public int checkPermission(String perm, String pkg) { return PERMISSION_DENIED; }
    public ApplicationInfo getApplicationInfo(String pkg, int flags) throws NameNotFoundException { throw new NameNotFoundException(); }
    public int checkSignatures(int uidA, int uidB) { return SIGNATURE_NO_MATCH; }
    public int checkSignatures(String pkgA, String pkgB) { return SIGNATURE_NO_MATCH; }
    public List<ResolveInfo> queryIntentServices(Intent intent, int flags) { return Collections.emptyList(); }
    public ServiceInfo getServiceInfo(ComponentName cn, int flags) throws NameNotFoundException { throw new NameNotFoundException(); }
    public Resources getResourcesForApplication(ApplicationInfo ai) throws NameNotFoundException { throw new NameNotFoundException(); }
    public List<ResolveInfo> queryBroadcastReceivers(Intent intent, int flags) { return Collections.emptyList(); }
    public ResolveInfo resolveActivityAsUser(Intent intent, int flags, int userId) { return null; }
}
""",
    "android/content/Context.java": r"""
package android.content;
import android.content.pm.PackageManager;
import java.io.File;
public abstract class Context {
    public static final int BIND_AUTO_CREATE = 1;
    public abstract String getPackageName();
    public abstract PackageManager getPackageManager();
    public abstract File getNoBackupFilesDir();
    public int checkCallingOrSelfPermission(String perm) { return PackageManager.PERMISSION_DENIED; }
    public Context createPackageContext(String pkg, int flags) throws PackageManager.NameNotFoundException { return this; }
    public boolean bindService(Intent intent, ServiceConnection conn, int flags) { return false; }
    public void unbindService(ServiceConnection conn) {}
}
""",
    "android/app/Application.java": r"""
package android.app;
import android.content.Context;
public abstract class Application extends Context {}
""",
    "android/app/ActivityThread.java": r"""
package android.app;
import android.content.Context;
public final class ActivityThread {
    public static final ThreadLocal<Application> THREAD_APP = new ThreadLocal<>();
    public static final ThreadLocal<String> THREAD_PROC = new ThreadLocal<>();
    public static final ThreadLocal<String> THREAD_PKG = new ThreadLocal<>();
    public static volatile Application CURRENT_APP;
    public static volatile String CURRENT_PROC = "com.example.client";
    public static volatile String CURRENT_PKG = "com.example.client";
    public static Application currentApplication() {
        Application a = THREAD_APP.get();
        return a != null ? a : CURRENT_APP;
    }
    public static ActivityThread currentActivityThread() { return null; }
    public Context getSystemContext() { return null; }
    public static String currentProcessName() { String p = THREAD_PROC.get(); return p != null ? p : CURRENT_PROC; }
    public static String currentPackageName() { String p = THREAD_PKG.get(); return p != null ? p : CURRENT_PKG; }
}
""",
    "android/accounts/CantAddAccountActivity.java": r"""
package android.accounts;
public final class CantAddAccountActivity {}
""",
    "android/accounts/Account.java": r"""
package android.accounts;
import android.os.Parcelable;
import java.util.Objects;
public final class Account implements Parcelable {
    public final String name;
    public final String type;
    private final String accessId;
    public Account(String name, String type) { this(name, type, null); }
    public Account(Account a, String accessId) { this(a.name, a.type, accessId); }
    public Account(String name, String type, String accessId) { this.name = name; this.type = type; this.accessId = accessId; }
    public String getAccessId() { return accessId; }
    @Override public boolean equals(Object o) {
        if (!(o instanceof Account)) return false;
        Account a = (Account) o;
        return Objects.equals(name, a.name) && Objects.equals(type, a.type);
    }
    @Override public int hashCode() { return Objects.hash(name, type); }
    @Override public String toString() { return "Account{" + name + "," + type + "}"; }
}
""",
    "android/accounts/AuthenticatorDescription.java": r"""
package android.accounts;
public final class AuthenticatorDescription {
    public final String type;
    public final String packageName;
    public final int labelId, iconId, smallIconId, accountPreferencesId;
    public final boolean customTokens;
    public AuthenticatorDescription(String type, String packageName, int labelId, int iconId,
            int smallIconId, int accountPreferencesId, boolean customTokens) {
        this.type = type; this.packageName = packageName;
        this.labelId = labelId; this.iconId = iconId;
        this.smallIconId = smallIconId; this.accountPreferencesId = accountPreferencesId;
        this.customTokens = customTokens;
    }
}
""",
    "android/accounts/AccountManager.java": r"""
package android.accounts;
public final class AccountManager {
    public static final String ACTION_AUTHENTICATOR_INTENT = "android.accounts.AccountAuthenticator";
    public static final String AUTHENTICATOR_META_DATA_NAME = "android.accounts.AccountAuthenticator";
    public static final String AUTHENTICATOR_ATTRIBUTES_NAME = "account-authenticator";
    public static final String ACTION_VISIBLE_ACCOUNTS_CHANGED = "android.accounts.action.VISIBLE_ACCOUNTS_CHANGED";
    public static final String LOGIN_ACCOUNTS_CHANGED_ACTION = "android.accounts.LOGIN_ACCOUNTS_CHANGED";
    public static final String ACTION_ACCOUNT_REMOVED = "android.accounts.action.ACCOUNT_REMOVED";
    public static final String KEY_ACCOUNT_NAME = "authAccount";
    public static final String KEY_ACCOUNT_TYPE = "accountType";
    public static final String KEY_ACCOUNT_ACCESS_ID = "accountAccessId";
    public static final String KEY_ANDROID_PACKAGE_NAME = "androidPackageName";
    public static final String KEY_CALLER_UID = "callerUid";
    public static final String KEY_CALLER_PID = "callerPid";
    public static final String KEY_NOTIFY_ON_FAILURE = "notifyOnAuthFailure";
    public static final String KEY_INTENT = "intent";
    public static final String KEY_AUTHTOKEN = "authtoken";
    public static final String KEY_BOOLEAN_RESULT = "booleanResult";
    public static final String KEY_ACCOUNTS = "accounts";
    public static final String KEY_ACCOUNT_SESSION_BUNDLE = "accountSessionBundle";
    public static final int ERROR_CODE_REMOTE_EXCEPTION = 1;
    public static final int ERROR_CODE_CANCELED = 4;
}
""",
    "android/accounts/IAccountManagerResponse.java": r"""
package android.accounts;
import android.os.Binder;
import android.os.Bundle;
import android.os.RemoteException;
public interface IAccountManagerResponse {
    void onResult(Bundle value) throws RemoteException;
    void onError(int errorCode, String errorMessage) throws RemoteException;
    abstract class Stub extends Binder implements IAccountManagerResponse {}
}
""",
    "android/accounts/IAccountAuthenticatorResponse.java": r"""
package android.accounts;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
public interface IAccountAuthenticatorResponse {
    void onResult(Bundle value) throws RemoteException;
    void onRequestContinued() throws RemoteException;
    void onError(int errorCode, String errorMessage) throws RemoteException;
    abstract class Stub extends Binder implements IAccountAuthenticatorResponse {}
}
""",
    "android/accounts/IAccountAuthenticator.java": r"""
package android.accounts;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
public interface IAccountAuthenticator {
    void addAccount(IAccountAuthenticatorResponse r, String accountType, String authTokenType, String[] requiredFeatures, Bundle options) throws RemoteException;
    void confirmCredentials(IAccountAuthenticatorResponse r, Account account, Bundle options) throws RemoteException;
    void getAuthToken(IAccountAuthenticatorResponse r, Account account, String authTokenType, Bundle options) throws RemoteException;
    void getAuthTokenLabel(IAccountAuthenticatorResponse r, String authTokenType) throws RemoteException;
    void updateCredentials(IAccountAuthenticatorResponse r, Account account, String authTokenType, Bundle options) throws RemoteException;
    void editProperties(IAccountAuthenticatorResponse r, String accountType) throws RemoteException;
    void hasFeatures(IAccountAuthenticatorResponse r, Account account, String[] features) throws RemoteException;
    void getAccountRemovalAllowed(IAccountAuthenticatorResponse r, Account account) throws RemoteException;
    void startAddAccountSession(IAccountAuthenticatorResponse r, String accountType, String authTokenType, String[] requiredFeatures, Bundle options) throws RemoteException;
    void startUpdateCredentialsSession(IAccountAuthenticatorResponse r, Account account, String authTokenType, Bundle options) throws RemoteException;
    void finishSession(IAccountAuthenticatorResponse r, String accountType, Bundle sessionBundle) throws RemoteException;
    void isCredentialsUpdateSuggested(IAccountAuthenticatorResponse r, Account account, String statusToken) throws RemoteException;
    abstract class Stub extends Binder implements IAccountAuthenticator {
        public static IAccountAuthenticator asInterface(IBinder b) {
            return (b instanceof IAccountAuthenticator) ? (IAccountAuthenticator) b : null;
        }
    }
}
""",
    "android/accounts/IAccountManager.java": r"""
package android.accounts;
import android.content.IntentSender;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.UserHandle;
import java.util.Map;
public interface IAccountManager {
    String getPassword(Account account) throws RemoteException;
    String getUserData(Account account, String key) throws RemoteException;
    AuthenticatorDescription[] getAuthenticatorTypes(int userId) throws RemoteException;
    Account[] getAccountsForPackage(String packageName, int uid, String opPackageName) throws RemoteException;
    Account[] getAccountsByTypeForPackage(String type, String packageName, String opPackageName) throws RemoteException;
    Account[] getAccountsAsUser(String accountType, int userId, String opPackageName) throws RemoteException;
    void hasFeatures(IAccountManagerResponse response, Account account, String[] features, int userId, String opPackageName) throws RemoteException;
    void getAccountByTypeAndFeatures(IAccountManagerResponse response, String accountType, String[] features, String opPackageName) throws RemoteException;
    void getAccountsByFeatures(IAccountManagerResponse response, String accountType, String[] features, String opPackageName) throws RemoteException;
    boolean addAccountExplicitly(Account account, String password, Bundle extras, String opPackageName) throws RemoteException;
    void removeAccountAsUser(IAccountManagerResponse response, Account account, boolean expectActivityLaunch, int userId) throws RemoteException;
    boolean removeAccountExplicitly(Account account) throws RemoteException;
    void copyAccountToUser(IAccountManagerResponse response, Account account, int userFrom, int userTo) throws RemoteException;
    void invalidateAuthToken(String accountType, String authToken) throws RemoteException;
    String peekAuthToken(Account account, String authTokenType) throws RemoteException;
    void setAuthToken(Account account, String authTokenType, String authToken) throws RemoteException;
    void setPassword(Account account, String password) throws RemoteException;
    void clearPassword(Account account) throws RemoteException;
    void setUserData(Account account, String key, String value) throws RemoteException;
    void updateAppPermission(Account account, String authTokenType, int uid, boolean value) throws RemoteException;
    void getAuthToken(IAccountManagerResponse response, Account account, String authTokenType, boolean notifyOnAuthFailure, boolean expectActivityLaunch, Bundle options) throws RemoteException;
    void addAccount(IAccountManagerResponse response, String accountType, String authTokenType, String[] requiredFeatures, boolean expectActivityLaunch, Bundle options) throws RemoteException;
    void addAccountAsUser(IAccountManagerResponse response, String accountType, String authTokenType, String[] requiredFeatures, boolean expectActivityLaunch, Bundle options, int userId) throws RemoteException;
    void updateCredentials(IAccountManagerResponse response, Account account, String authTokenType, boolean expectActivityLaunch, Bundle options) throws RemoteException;
    void editProperties(IAccountManagerResponse response, String accountType, boolean expectActivityLaunch) throws RemoteException;
    void confirmCredentialsAsUser(IAccountManagerResponse response, Account account, Bundle options, boolean expectActivityLaunch, int userId) throws RemoteException;
    boolean accountAuthenticated(Account account) throws RemoteException;
    void getAuthTokenLabel(IAccountManagerResponse response, String accountType, String authTokenType) throws RemoteException;
    void addSharedAccountsFromParentUser(int parentUserId, int userId, String opPackageName) throws RemoteException;
    void renameAccount(IAccountManagerResponse response, Account accountToRename, String newName) throws RemoteException;
    String getPreviousName(Account account) throws RemoteException;
    void startAddAccountSession(IAccountManagerResponse response, String accountType, String authTokenType, String[] requiredFeatures, boolean expectActivityLaunch, Bundle options) throws RemoteException;
    void startUpdateCredentialsSession(IAccountManagerResponse response, Account account, String authTokenType, boolean expectActivityLaunch, Bundle loginOptions) throws RemoteException;
    void finishSessionAsUser(IAccountManagerResponse response, Bundle sessionBundle, boolean expectActivityLaunch, Bundle appInfo, int userId) throws RemoteException;
    boolean someUserHasAccount(Account account) throws RemoteException;
    void isCredentialsUpdateSuggested(IAccountManagerResponse response, Account account, String statusToken) throws RemoteException;
    @SuppressWarnings("rawtypes") Map getPackagesAndVisibilityForAccount(Account account) throws RemoteException;
    @SuppressWarnings("rawtypes") boolean addAccountExplicitlyWithVisibility(Account account, String password, Bundle extras, Map visibility, String opPackageName) throws RemoteException;
    boolean setAccountVisibility(Account a, String packageName, int newVisibility) throws RemoteException;
    int getAccountVisibility(Account a, String packageName) throws RemoteException;
    @SuppressWarnings("rawtypes") Map getAccountsAndVisibilityForPackage(String packageName, String accountType) throws RemoteException;
    void registerAccountListener(String[] accountTypes, String opPackageName) throws RemoteException;
    void unregisterAccountListener(String[] accountTypes, String opPackageName) throws RemoteException;
    boolean hasAccountAccess(Account account, String packageName, UserHandle userHandle) throws RemoteException;
    IntentSender createRequestAccountAccessIntentSenderAsUser(Account account, String packageName, UserHandle userHandle) throws RemoteException;
    void onAccountAccessed(String token) throws RemoteException;
    abstract class Stub extends Binder implements IAccountManager {
        public static IAccountManager asInterface(IBinder b) {
            return (b instanceof IAccountManager) ? (IAccountManager) b : null;
        }
    }
}
""",
    "android/system/ErrnoException.java": r"""
package android.system;
import java.io.IOException;
public final class ErrnoException extends Exception {
    public final int errno;
    public ErrnoException(String fn, int errno) { super(fn + " errno=" + errno); this.errno = errno; }
    public IOException rethrowAsIOException() throws IOException { throw new IOException(getMessage(), this); }
}
""",
    "android/system/OsConstants.java": r"""
package android.system;
public final class OsConstants {
    public static final int O_RDONLY = 0;
    public static final int O_WRONLY = 1;
    public static final int O_RDWR = 2;
    public static final int O_CREAT = 0100;
    public static final int O_EXCL = 0200;
    public static final int O_NONBLOCK = 04000;
    public static final int O_NOFOLLOW = 0400000;
    public static final int EEXIST = 17;
    public static boolean S_ISREG(int mode) { return (mode & 0170000) == 0100000; }
}
""",
    "android/system/StructStat.java": r"""
package android.system;
public final class StructStat {
    public final long st_dev;
    public final long st_ino;
    public final int st_mode;
    public final long st_nlink;
    public final long st_size;
    public StructStat(long st_dev, long st_ino, int st_mode, long st_nlink, long st_size) {
        this.st_dev = st_dev;
        this.st_ino = st_ino;
        this.st_mode = st_mode;
        this.st_nlink = st_nlink;
        this.st_size = st_size;
    }
    public StructStat(long st_dev, long st_ino, int st_mode, long st_nlink) { this(st_dev, st_ino, st_mode, st_nlink, 0L); }
    public StructStat(int st_mode, long st_nlink) { this(0L, -1L, st_mode, st_nlink, 0L); }
    public StructStat(int st_mode) { this(0L, -1L, st_mode, 1L, 0L); }
}
""",
    "android/system/Os.java": r"""
package android.system;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.file.*;
import java.nio.file.attribute.*;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
public final class Os {
    private static final Map<FileDescriptor, Path> FD_PATHS = new ConcurrentHashMap<>();
    private static final Map<FileDescriptor, Closeable> FD_STREAMS = new ConcurrentHashMap<>();
    private static final Map<FileDescriptor, RandomAccessFile> FD_RAFS = new ConcurrentHashMap<>();
    public static final Set<FileDescriptor> OPEN_FDS = Collections.newSetFromMap(new ConcurrentHashMap<>());
    public static final List<String> OPEN_LOG = Collections.synchronizedList(new ArrayList<>());
    public static final List<Integer> OPEN_FLAGS = Collections.synchronizedList(new ArrayList<>());
    public static volatile java.util.function.BiConsumer<String, String> BEFORE_RENAME_HOOK = null;
    public static volatile java.util.function.BiConsumer<String, String> AFTER_RENAME_HOOK = null;
    public static volatile java.util.function.Consumer<String> BEFORE_OPEN_HOOK = null;
    public static void moveKeepFdPath(Path from, Path to) throws IOException {
        Files.move(from, to, StandardCopyOption.REPLACE_EXISTING);
        for (Map.Entry<FileDescriptor, Path> e : FD_PATHS.entrySet()) {
            if (from.equals(e.getValue())) e.setValue(to);
        }
    }
    public static void rename(String from, String to) throws ErrnoException {
        java.util.function.BiConsumer<String, String> h = BEFORE_RENAME_HOOK;
        if (h != null) h.accept(from, to);
        Path fp = Path.of(from), tp = Path.of(to);
        try { Files.move(fp, tp, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE); }
        catch (Exception e) { throw new ErrnoException("rename", 1); }
        for (Map.Entry<FileDescriptor, Path> e : FD_PATHS.entrySet()) {
            if (fp.equals(e.getValue())) e.setValue(tp);
        }
        java.util.function.BiConsumer<String, String> ah = AFTER_RENAME_HOOK;
        if (ah != null) ah.accept(from, to);
    }
    public static FileDescriptor open(String path, int flags, int mode) throws ErrnoException {
        java.util.function.Consumer<String> boh = BEFORE_OPEN_HOOK;
        if (boh != null) boh.accept(path);
        OPEN_LOG.add(path);
        OPEN_FLAGS.add(flags);
        try {
            Path p = Path.of(path);
            if ((flags & OsConstants.O_NOFOLLOW) != 0 && Files.isSymbolicLink(p)) {
                throw new ErrnoException("open", 40);
            }
            if ((flags & (OsConstants.O_WRONLY | OsConstants.O_RDWR)) != 0) {
                if ((flags & OsConstants.O_EXCL) != 0 && Files.exists(p, LinkOption.NOFOLLOW_LINKS)) {
                    throw new ErrnoException("open", OsConstants.EEXIST);
                }
                if ((flags & OsConstants.O_CREAT) != 0) {
                    Files.createFile(p, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
                }
                if ((flags & OsConstants.O_RDWR) != 0) {
                    RandomAccessFile raf = new RandomAccessFile(p.toFile(), "rw");
                    FileDescriptor fd = raf.getFD();
                    FD_PATHS.put(fd, p);
                    FD_STREAMS.put(fd, raf);
                    FD_RAFS.put(fd, raf);
                    OPEN_FDS.add(fd);
                    return fd;
                }
                FileOutputStream fos = new FileOutputStream(p.toFile());
                FileDescriptor fd = fos.getFD();
                FD_PATHS.put(fd, p);
                FD_STREAMS.put(fd, fos);
                OPEN_FDS.add(fd);
                return fd;
            }
            if (Files.isDirectory(p)) {
                FileDescriptor fd = new FileDescriptor();
                FD_PATHS.put(fd, p);
                OPEN_FDS.add(fd);
                return fd;
            }
            if (!Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS) && (flags & OsConstants.O_NONBLOCK) != 0) {
                FileDescriptor fd = new FileDescriptor();
                FD_PATHS.put(fd, p);
                OPEN_FDS.add(fd);
                return fd;
            }
            RandomAccessFile rraf = new RandomAccessFile(p.toFile(), "r");
            FileDescriptor fd = rraf.getFD();
            FD_PATHS.put(fd, p);
            FD_STREAMS.put(fd, rraf);
            FD_RAFS.put(fd, rraf);
            OPEN_FDS.add(fd);
            return fd;
        } catch (ErrnoException e) {
            throw e;
        } catch (Exception e) {
            throw new ErrnoException("open", 1);
        }
    }
    public static int pread(FileDescriptor fd, byte[] bytes, int byteOffset, int byteCount, long offset) throws ErrnoException, InterruptedIOException {
        RandomAccessFile raf = FD_RAFS.get(fd);
        if (raf == null) throw new ErrnoException("pread", 9);
        try {
            int n = raf.getChannel().read(ByteBuffer.wrap(bytes, byteOffset, byteCount), offset);
            return n < 0 ? 0 : n;
        } catch (IOException e) {
            throw new ErrnoException("pread", 5);
        }
    }
    public static void fsync(FileDescriptor fd) throws ErrnoException {}
    public static void fchmod(FileDescriptor fd, int mode) throws ErrnoException {
        Path p = FD_PATHS.get(fd);
        if (p == null) return;
        try {
            if (mode == 0600) Files.setPosixFilePermissions(p, PosixFilePermissions.fromString("rw-------"));
        } catch (Exception e) { throw new ErrnoException("fchmod", 1); }
    }
    public static void close(FileDescriptor fd) throws ErrnoException {
        OPEN_FDS.remove(fd);
        FD_PATHS.remove(fd);
        FD_RAFS.remove(fd);
        Closeable c = FD_STREAMS.remove(fd);
        if (c != null) { try { c.close(); } catch (Exception ignored) {} }
    }
    public static void unlink(String path) throws ErrnoException {
        try { Files.deleteIfExists(Path.of(path)); } catch (Exception e) { throw new ErrnoException("unlink", 1); }
    }
    private static long attrLong(Path p, String name, long def) {
        try {
            Object v = Files.getAttribute(p, name, LinkOption.NOFOLLOW_LINKS);
            return (v instanceof Number) ? ((Number) v).longValue() : def;
        } catch (Exception ignored) { return def; }
    }
    public static StructStat lstat(String path) throws ErrnoException {
        try {
            Path p = Path.of(path);
            if (!Files.exists(p, LinkOption.NOFOLLOW_LINKS)) throw new ErrnoException("lstat", 2);
            long dev = attrLong(p, "unix:dev", 0L);
            long ino = attrLong(p, "unix:ino", -1L);
            long nlink = attrLong(p, "unix:nlink", 1L);
            if (Files.isSymbolicLink(p)) return new StructStat(dev, ino, 0120777, nlink, 0L);
            if (!Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS)) return new StructStat(dev, ino, 0040755, nlink, 0L);
            long size = Files.size(p);
            Set<PosixFilePermission> perms = Files.getPosixFilePermissions(p, LinkOption.NOFOLLOW_LINKS);
            int m = 0100000;
            if (perms.contains(PosixFilePermission.OWNER_READ)) m |= 0400;
            if (perms.contains(PosixFilePermission.OWNER_WRITE)) m |= 0200;
            if (perms.contains(PosixFilePermission.OWNER_EXECUTE)) m |= 0100;
            if (perms.contains(PosixFilePermission.GROUP_READ)) m |= 0040;
            if (perms.contains(PosixFilePermission.GROUP_WRITE)) m |= 0020;
            if (perms.contains(PosixFilePermission.GROUP_EXECUTE)) m |= 0010;
            if (perms.contains(PosixFilePermission.OTHERS_READ)) m |= 0004;
            if (perms.contains(PosixFilePermission.OTHERS_WRITE)) m |= 0002;
            if (perms.contains(PosixFilePermission.OTHERS_EXECUTE)) m |= 0001;
            return new StructStat(dev, ino, m, nlink, size);
        } catch (ErrnoException e) { throw e; }
        catch (Exception e) { throw new ErrnoException("lstat", 1); }
    }
    public static StructStat fstat(FileDescriptor fd) throws ErrnoException {
        Path p = FD_PATHS.get(fd);
        return p == null ? new StructStat(0L, -1L, 0100600, 1L, 0L) : lstat(p.toString());
    }
}
""",
}

HARNESS = r"""
package adapter.account;

import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsPackageTrust;
import android.accounts.*;
import android.app.ActivityThread;
import android.app.Application;
import android.content.*;
import android.content.pm.*;
import android.content.res.*;
import android.os.*;
import org.xmlpull.v1.XmlPullParser;

import java.io.File;
import java.io.IOException;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

public final class M6BridgeTest {
    private static int passed = 0;
    private static int failed = 0;

    private static void check(String name, boolean cond, String detail) {
        if (cond) {
            passed++;
        } else {
            failed++;
            System.out.println("FAIL " + name + ": " + detail);
        }
    }

    private static void checkThrows(String name, Class<? extends Throwable> expected, Runnable r) {
        try {
            r.run();
            failed++;
            System.out.println("FAIL " + name + ": expected " + expected.getSimpleName() + " but returned normally");
        } catch (Throwable t) {
            if (expected.isInstance(t)) {
                passed++;
            } else {
                failed++;
                System.out.println("FAIL " + name + ": expected " + expected.getSimpleName() + " got " + t);
            }
        }
    }

    static final class StubXmlParser implements XmlResourceParser {
        private int step = 0;
        final String rootTag;
        final String accountType;
        final boolean customTokens;
        final AtomicBoolean throwIoOnce = new AtomicBoolean(false);
        final AtomicBoolean throwXmlPullOnce = new AtomicBoolean(false);
        StubXmlParser(String accountType, boolean customTokens) {
            this(AccountManager.AUTHENTICATOR_ATTRIBUTES_NAME, accountType, customTokens);
        }
        StubXmlParser(String rootTag, String accountType, boolean customTokens) {
            this.rootTag = rootTag;
            this.accountType = accountType;
            this.customTokens = customTokens;
        }
        @Override public int next() throws IOException, org.xmlpull.v1.XmlPullParserException {
            if (throwXmlPullOnce.compareAndSet(true, false)) {
                throw new org.xmlpull.v1.XmlPullParserException("transient xml pull error");
            }
            if (throwIoOnce.compareAndSet(true, false)) {
                throw new IOException("transient parser IOException");
            }
            if (step == 0) { step = 1; return XmlPullParser.START_TAG; }
            return XmlPullParser.END_DOCUMENT;
        }
        @Override public String getName() { return rootTag; }
        @Override public void close() { step = 0; }
    }

    static ResolveInfo makeAuthResolve(String pkg, int uid, String cls, String type, boolean customTokens) {
        return makeAuthResolve(pkg, uid, cls, type, customTokens, pkg);
    }

    static ResolveInfo makeAuthResolve(String pkg, int uid, String cls, String type, boolean customTokens, String procName) {
        ServiceInfo si = new ServiceInfo();
        si.packageName = pkg;
        si.name = cls;
        si.processName = procName;
        si.metaData = new Bundle();
        si.applicationInfo = new ApplicationInfo();
        si.applicationInfo.uid = uid;
        si.applicationInfo.processName = pkg;
        si.xmlParser = new StubXmlParser(type, customTokens);
        ResolveInfo ri = new ResolveInfo();
        ri.serviceInfo = si;
        return ri;
    }

    static class FakePm extends PackageManager {
        final Map<String, Integer> uids = new HashMap<>();
        final Map<String, Set<String>> perms = new HashMap<>();
        final Map<String, Integer> targetSdks = new HashMap<>();
        final Set<String> sigPairs = new HashSet<>();
        final Set<String> uidSigPairs = new HashSet<>();
        final Map<String, List<ResolveInfo>> services = new HashMap<>();
        final AtomicBoolean throwOnGmsQuery = new AtomicBoolean(false);
        final AtomicBoolean throwOnOwnQuery = new AtomicBoolean(false);
        final AtomicBoolean throwOnResources = new AtomicBoolean(false);
        volatile java.util.function.Function<String, List<ResolveInfo>> ownQueryOverride = null;
        final AtomicInteger gmsQueryCount = new AtomicInteger(0);
        final AtomicInteger ownQueryCount = new AtomicInteger(0);

        void addPkg(String pkg, int uid, int sdk) {
            uids.put(pkg, uid);
            targetSdks.put(pkg, sdk);
        }
        void grantPerm(String pkg, String perm) {
            perms.computeIfAbsent(pkg, k -> new HashSet<>()).add(perm);
        }
        void linkPkgSig(String a, String b) { sigPairs.add(a + "|" + b); sigPairs.add(b + "|" + a); }
        void linkUidSig(int a, int b) { uidSigPairs.add(a + "|" + b); uidSigPairs.add(b + "|" + a); }

        @Override public int getPackageUidAsUser(String pkg, int userId) throws NameNotFoundException {
            Integer u = uids.get(pkg);
            if (u == null) throw new NameNotFoundException();
            return u;
        }
        @Override public int checkPermission(String perm, String pkg) {
            Set<String> s = perms.get(pkg);
            return (s != null && s.contains(perm)) ? PERMISSION_GRANTED : PERMISSION_DENIED;
        }
        @Override public ApplicationInfo getApplicationInfo(String pkg, int flags) throws NameNotFoundException {
            Integer u = uids.get(pkg);
            if (u == null) throw new NameNotFoundException();
            ApplicationInfo ai = new ApplicationInfo();
            ai.uid = u;
            ai.targetSdkVersion = targetSdks.getOrDefault(pkg, 34);
            return ai;
        }
        @Override public int checkSignatures(int uidA, int uidB) {
            return (uidA == uidB || uidSigPairs.contains(uidA + "|" + uidB)) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
        }
        @Override public int checkSignatures(String pkgA, String pkgB) {
            return (Objects.equals(pkgA, pkgB) || sigPairs.contains(pkgA + "|" + pkgB)) ? SIGNATURE_MATCH : SIGNATURE_NO_MATCH;
        }
        @Override public List<ResolveInfo> queryIntentServices(Intent intent, int flags) {
            String pkg = intent.getPackage();
            if ("com.google.android.gms".equals(pkg)) {
                gmsQueryCount.incrementAndGet();
                if (throwOnGmsQuery.get()) throw new RuntimeException("transient PM error");
            } else {
                ownQueryCount.incrementAndGet();
                if (throwOnOwnQuery.get()) throw new RuntimeException("transient own PM error");
                java.util.function.Function<String, List<ResolveInfo>> ov = ownQueryOverride;
                if (ov != null) return ov.apply(pkg);
            }
            return new ArrayList<>(services.getOrDefault(pkg, Collections.emptyList()));
        }
        @Override public Resources getResourcesForApplication(ApplicationInfo ai) {
            if (throwOnResources.get()) throw new RuntimeException("transient resources error");
            return new Resources(attrs -> {
                StubXmlParser p = (StubXmlParser) attrs;
                return new TypedArray(p.accountType, p.customTokens);
            });
        }
        @Override public ResolveInfo resolveActivityAsUser(Intent intent, int flags, int userId) {
            ResolveInfo ri = new ResolveInfo();
            ri.activityInfo = new ActivityInfo();
            ri.activityInfo.packageName = "com.google.android.gms";
            ri.activityInfo.name = "com.google.android.gms.LoginActivity";
            ri.activityInfo.exported = true;
            ri.activityInfo.applicationInfo.uid = 10050;
            return ri;
        }
    }

    static final class FakeApp extends Application {
        final String pkg;
        final FakePm pm;
        final File noBackupDir;
        final Map<ComponentName, IBinder> binders = new HashMap<>();
        final AtomicInteger localBinds = new AtomicInteger(0);
        volatile boolean deferNextBind = false;
        volatile boolean requireLocalBinderOnBind = false;
        final AtomicBoolean sawForeignBinderOnBind = new AtomicBoolean(false);
        volatile Runnable deferredBindConnect = null;
        volatile Runnable deferredBindDisconnect = null;
        FakeApp(String pkg, FakePm pm, File dir) { this.pkg = pkg; this.pm = pm; this.noBackupDir = dir; }
        @Override public String getPackageName() { return pkg; }
        @Override public PackageManager getPackageManager() { return pm; }
        @Override public File getNoBackupFilesDir() { return noBackupDir; }
        @Override public int checkCallingOrSelfPermission(String perm) { return pm.checkPermission(perm, pkg); }
        @Override public boolean bindService(Intent intent, ServiceConnection conn, int flags) {
            localBinds.incrementAndGet();
            if (requireLocalBinderOnBind
                    && (Binder.getCallingUid() != android.os.Process.myUid()
                            || Binder.getCallingPid() != android.os.Process.myPid())) {
                sawForeignBinderOnBind.set(true);
                return false;
            }
            IBinder b = binders.get(intent.getComponent());
            if (b == null) return false;
            if (deferNextBind) {
                deferNextBind = false;
                deferredBindConnect = () -> conn.onServiceConnected(intent.getComponent(), b);
                deferredBindDisconnect = () -> conn.onServiceDisconnected(intent.getComponent());
                return true;
            }
            conn.onServiceConnected(intent.getComponent(), b);
            return true;
        }
        @Override public void unbindService(ServiceConnection conn) {
            if (requireLocalBinderOnBind
                    && (Binder.getCallingUid() != android.os.Process.myUid()
                            || Binder.getCallingPid() != android.os.Process.myPid())) {
                sawForeignBinderOnBind.set(true);
            }
        }
    }

    static final class RecordingAuthenticator extends IAccountAuthenticator.Stub {
        final AtomicInteger getAuthTokenCalls = new AtomicInteger(0);
        final AtomicReference<Bundle> lastOptions = new AtomicReference<>();
        final AtomicReference<String> lastOp = new AtomicReference<>();
        volatile Runnable onGetAuthTokenHook = null;
        volatile Runnable onAddAccountHook = null;
        volatile IAccountAuthenticatorResponse lastAuthResponse = null;
        volatile String tokenToReturn = "tok-1";
        volatile long expiryToReturn = System.currentTimeMillis() + 600_000L;
        volatile Application gmsAppRef = null;
        volatile String gmsProcRef = null;

        private void deliverAsGms(IAccountAuthenticatorResponse r, Bundle b) throws RemoteException {
            Application prev = ActivityThread.THREAD_APP.get();
            String prevP = ActivityThread.THREAD_PROC.get();
            ActivityThread.THREAD_APP.set(gmsAppRef);
            if (gmsProcRef != null) ActivityThread.THREAD_PROC.set(gmsProcRef);
            try { r.onResult(b); }
            finally {
                if (prev == null) ActivityThread.THREAD_APP.remove(); else ActivityThread.THREAD_APP.set(prev);
                if (prevP == null) ActivityThread.THREAD_PROC.remove(); else ActivityThread.THREAD_PROC.set(prevP);
            }
        }

        @Override public void addAccount(IAccountAuthenticatorResponse r, String type, String tokType, String[] req, Bundle opt) throws RemoteException {
            lastOp.set("addAccount"); lastOptions.set(opt);
            lastAuthResponse = r;
            Runnable h = onAddAccountHook;
            if (h != null) h.run();
            Bundle b = new Bundle(); b.putString(AccountManager.KEY_ACCOUNT_NAME, "u@g.com"); b.putString(AccountManager.KEY_ACCOUNT_TYPE, type);
            deliverAsGms(r, b);
        }
        @Override public void confirmCredentials(IAccountAuthenticatorResponse r, Account a, Bundle opt) throws RemoteException {
            lastOp.set("confirmCredentials"); lastOptions.set(opt);
            Bundle b = new Bundle(); b.putBoolean(AccountManager.KEY_BOOLEAN_RESULT, true);
            deliverAsGms(r, b);
        }
        @Override public void getAuthToken(IAccountAuthenticatorResponse r, Account a, String tokType, Bundle opt) throws RemoteException {
            getAuthTokenCalls.incrementAndGet();
            lastOp.set("getAuthToken"); lastOptions.set(opt);
            Runnable h = onGetAuthTokenHook;
            if (h != null) h.run();
            Bundle b = new Bundle();
            b.putString(AccountManager.KEY_ACCOUNT_NAME, a.name);
            b.putString(AccountManager.KEY_ACCOUNT_TYPE, a.type);
            b.putString(AccountManager.KEY_AUTHTOKEN, tokenToReturn);
            b.putLong(AccountLogic.KEY_CUSTOM_TOKEN_EXPIRY, expiryToReturn);
            deliverAsGms(r, b);
        }
        @Override public void getAuthTokenLabel(IAccountAuthenticatorResponse r, String tokType) {}
        @Override public void updateCredentials(IAccountAuthenticatorResponse r, Account a, String tokType, Bundle opt) throws RemoteException {
            lastOp.set("updateCredentials"); lastOptions.set(opt);
            Bundle b = new Bundle(); b.putString(AccountManager.KEY_ACCOUNT_NAME, a.name); b.putString(AccountManager.KEY_ACCOUNT_TYPE, a.type);
            deliverAsGms(r, b);
        }
        @Override public void editProperties(IAccountAuthenticatorResponse r, String type) {}
        @Override public void hasFeatures(IAccountAuthenticatorResponse r, Account a, String[] f) throws RemoteException {
            lastOp.set("hasFeatures");
            Bundle b = new Bundle(); b.putBoolean(AccountManager.KEY_BOOLEAN_RESULT, true);
            deliverAsGms(r, b);
        }
        @Override public void getAccountRemovalAllowed(IAccountAuthenticatorResponse r, Account a) {}
        @Override public void startAddAccountSession(IAccountAuthenticatorResponse r, String type, String tokType, String[] req, Bundle opt) throws RemoteException {
            lastOp.set("startAddAccountSession"); lastOptions.set(opt);
            Bundle sb = new Bundle(); sb.putString("k", "v");
            Bundle b = new Bundle(); b.putBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE, sb);
            deliverAsGms(r, b);
        }
        @Override public void startUpdateCredentialsSession(IAccountAuthenticatorResponse r, Account a, String tokType, Bundle opt) throws RemoteException {
            lastOp.set("startUpdateCredentialsSession"); lastOptions.set(opt);
            Bundle sb = new Bundle(); sb.putString("k", "v");
            Bundle b = new Bundle(); b.putBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE, sb);
            deliverAsGms(r, b);
        }
        @Override public void finishSession(IAccountAuthenticatorResponse r, String type, Bundle sb) throws RemoteException {
            lastOp.set("finishSession"); lastOptions.set(sb);
            Bundle b = new Bundle(); b.putString(AccountManager.KEY_ACCOUNT_NAME, "fin@g.com"); b.putString(AccountManager.KEY_ACCOUNT_TYPE, type);
            deliverAsGms(r, b);
        }
        @Override public void isCredentialsUpdateSuggested(IAccountAuthenticatorResponse r, Account a, String s) {}
    }

    static final class CapturingResponse implements IAccountManagerResponse {
        final CountDownLatch latch = new CountDownLatch(1);
        volatile Bundle result;
        volatile int errorCode = -1;
        volatile String errorMessage;
        @Override public void onResult(Bundle value) { this.result = value; latch.countDown(); }
        @Override public void onError(int code, String msg) { this.errorCode = code; this.errorMessage = msg; }
        boolean await() throws InterruptedException { return latch.await(5, TimeUnit.SECONDS); }
    }

    static final class CapturingResponseWithLatch implements IAccountManagerResponse {
        final CountDownLatch latch = new CountDownLatch(1);
        volatile Bundle result;
        volatile int errorCode = -1;
        volatile String errorMessage;
        @Override public void onResult(Bundle value) { this.result = value; latch.countDown(); }
        @Override public void onError(int code, String msg) { this.errorCode = code; this.errorMessage = msg; latch.countDown(); }
        boolean await() throws InterruptedException { return latch.await(5, TimeUnit.SECONDS); }
    }

    static final class FakeBinding implements D2HandleTransport.Binding<IBinder> {
        final IBinder binder;
        final D2ServiceRouter.Peer peer;
        volatile boolean alive = true;
        final AtomicInteger closeCalls = new AtomicInteger(0);
        final AtomicInteger failCloseRemaining = new AtomicInteger(0);
        final AtomicBoolean failCloseWithErrorOnce = new AtomicBoolean(false);
        volatile Error failCloseWithSharedErrorOnce = null;
        final AtomicInteger failIsAliveErrorAfter = new AtomicInteger(-1);
        volatile Runnable onIsAliveHook = null;
        volatile Runnable onCloseHook = null;

        FakeBinding(IBinder binder, D2ServiceRouter.Peer peer) {
            this.binder = binder;
            this.peer = peer;
        }
        @Override public IBinder handle() { return binder; }
        @Override public D2ServiceRouter.Peer peer() { return peer; }
        @Override public boolean isAlive() {
            Runnable h = onIsAliveHook;
            if (h != null) h.run();
            int rem = failIsAliveErrorAfter.getAndUpdate(v -> v >= 0 ? v - 1 : -1);
            if (rem == 0) {
                throw new AssertionError("injected isAlive AssertionError");
            }
            return alive;
        }
        @Override public void close() {
            closeCalls.incrementAndGet();
            Runnable ch = onCloseHook;
            if (ch != null) ch.run();
            Error sharedErr = failCloseWithSharedErrorOnce;
            if (sharedErr != null) {
                failCloseWithSharedErrorOnce = null;
                throw sharedErr;
            }
            if (failCloseWithErrorOnce.compareAndSet(true, false)) {
                throw new AssertionError("injected close AssertionError");
            }
            if (failCloseRemaining.getAndUpdate(v -> v > 0 ? v - 1 : 0) > 0) {
                throw new IllegalStateException("injected close failure");
            }
            alive = false;
        }
    }

    static class FakeTransport implements D2HandleTransport<IBinder> {
        final Map<String, EndpointFactory<IBinder>> endpoints = new ConcurrentHashMap<>();
        final AtomicInteger registerCalls = new AtomicInteger(0);
        final AtomicInteger openCalls = new AtomicInteger(0);
        final AtomicInteger regClosed = new AtomicInteger(0);
        volatile boolean failNextRegister = false;
        volatile boolean failNextRegCloseOnce = false;
        volatile boolean failOpen = false;
        volatile Runnable onRegisterHook = null;
        volatile Runnable onOpenHook = null;
        volatile int peerPid = 6001;
        final List<FakeBinding> allBindings = Collections.synchronizedList(new ArrayList<>());
        volatile int failNextLoserCloseOnce = 0;

        private static String epAddr(D2ServiceRouter.Target target) {
            return target.owner.uid + "|" + target.process + "|" + target.component;
        }

        @Override public Registration register(Kind kind, D2ServiceRouter.Target target, EndpointFactory<IBinder> factory) throws IOException {
            registerCalls.incrementAndGet();
            if (kind != Kind.ACCOUNT) throw new IOException("Expected Kind.ACCOUNT got " + kind);
            if (failNextRegister) { failNextRegister = false; throw new IOException("transient register fail"); }
            Runnable h = onRegisterHook;
            if (h != null) h.run();
            String addr = epAddr(target);
            endpoints.put(addr, factory);
            final AtomicBoolean failOnce = new AtomicBoolean(failNextRegCloseOnce);
            failNextRegCloseOnce = false;
            return () -> {
                if (failOnce.compareAndSet(true, false)) {
                    throw new IllegalStateException("injected reg close fail");
                }
                regClosed.incrementAndGet();
                endpoints.remove(addr);
            };
        }

        @Override public Binding<IBinder> open(D2ServiceRouter.App caller, Kind kind, D2ServiceRouter.Target target, String action) throws IOException {
            int n = openCalls.incrementAndGet();
            if (kind != Kind.ACCOUNT) throw new IOException("Expected Kind.ACCOUNT");
            Runnable h = onOpenHook;
            if (h != null) h.run();
            if (failOpen) throw new IOException("remote offline");
            String addr = epAddr(target);
            EndpointFactory<IBinder> f = endpoints.get(addr);
            if (f == null) throw new IOException("no endpoint for " + addr);
            D2ServiceRouter.Peer peer = new D2ServiceRouter.Peer(caller.uid, peerPid);
            Endpoint<IBinder> ep = f.open(caller, peer, action);
            FakeBinding b = new FakeBinding(ep.handle(), new D2ServiceRouter.Peer(target.owner.uid, 7001));
            if (failNextLoserCloseOnce > 0) {
                b.failCloseRemaining.set(failNextLoserCloseOnce);
            }
            allBindings.add(b);
            return b;
        }
    }

    /** Wraps an IAccountManager so client calls execute inside server's simulated process identity, or fail with RemoteException. */
    static final class ContextSwitchingStub extends IAccountManager.Stub {
        final IAccountManager delegate;
        final Application serverApp;
        final int serverUid;
        final String serverPkg;
        final String serverProc;
        volatile boolean throwRemote = false;
        static volatile Account[] OVERRIDE_ACCOUNTS = null;
        volatile boolean swallowAddAccount = false;
        volatile Runnable onAddAccountHook = null;
        volatile boolean twoStepIntentAddAccount = false;
        volatile boolean intentOnlyAddAccount = false;
        volatile java.util.function.Consumer<IAccountManagerResponse> onFinishSessionHook = null;
        volatile boolean swallowFinishSession = false;
        volatile boolean decryptThenThrowOnFinishSession = false;
        final AtomicInteger finishSessionCalls = new AtomicInteger(0);

        ContextSwitchingStub(IAccountManager d, Application app, int uid, String pkg, String proc) {
            this.delegate = d; this.serverApp = app; this.serverUid = uid; this.serverPkg = pkg; this.serverProc = proc;
        }

        private <T> T inServer(Callable<T> c) throws RemoteException {
            if (throwRemote) throw new RemoteException("injected RemoteException");
            Application prevApp = ActivityThread.THREAD_APP.get();
            String prevPkg = ActivityThread.THREAD_PKG.get();
            String prevProc = ActivityThread.THREAD_PROC.get();
            Integer prevUid = android.os.Process.THREAD_UID.get();
            Integer prevBUid = Binder.THREAD_CALLING_UID.get();
            ActivityThread.THREAD_APP.set(serverApp);
            ActivityThread.THREAD_PKG.set(serverPkg);
            ActivityThread.THREAD_PROC.set(serverProc);
            android.os.Process.THREAD_UID.set(serverUid);
            Binder.THREAD_CALLING_UID.set(serverUid); // intentionally serverUid to prove PEER_CALL overrides it!
            try { return c.call(); }
            catch (RemoteException e) { throw e; }
            catch (RuntimeException e) { throw e; }
            catch (Exception e) { throw new RuntimeException(e); }
            finally {
                if (prevApp == null) ActivityThread.THREAD_APP.remove(); else ActivityThread.THREAD_APP.set(prevApp);
                if (prevPkg == null) ActivityThread.THREAD_PKG.remove(); else ActivityThread.THREAD_PKG.set(prevPkg);
                if (prevProc == null) ActivityThread.THREAD_PROC.remove(); else ActivityThread.THREAD_PROC.set(prevProc);
                if (prevUid == null) android.os.Process.THREAD_UID.remove(); else android.os.Process.THREAD_UID.set(prevUid);
                if (prevBUid == null) Binder.THREAD_CALLING_UID.remove(); else Binder.THREAD_CALLING_UID.set(prevBUid);
            }
        }

        @Override public AuthenticatorDescription[] getAuthenticatorTypes(int u) throws RemoteException { return inServer(() -> delegate.getAuthenticatorTypes(u)); }
        @Override public Account[] getAccountsAsUser(String t, int u, String op) throws RemoteException {
            if (OVERRIDE_ACCOUNTS != null) return OVERRIDE_ACCOUNTS;
            return inServer(() -> delegate.getAccountsAsUser(t, u, op));
        }
        @Override public Account[] getAccountsByTypeForPackage(String t, String p, String op) throws RemoteException {
            if (OVERRIDE_ACCOUNTS != null) return OVERRIDE_ACCOUNTS;
            return inServer(() -> delegate.getAccountsByTypeForPackage(t, p, op));
        }
        @Override public void hasFeatures(IAccountManagerResponse r, Account a, String[] f, int u, String op) throws RemoteException { inServer(() -> { delegate.hasFeatures(r, a, f, u, op); return null; }); }
        @Override public void getAccountByTypeAndFeatures(IAccountManagerResponse r, String t, String[] f, String op) throws RemoteException { inServer(() -> { delegate.getAccountByTypeAndFeatures(r, t, f, op); return null; }); }
        @Override public void getAccountsByFeatures(IAccountManagerResponse r, String t, String[] f, String op) throws RemoteException { inServer(() -> { delegate.getAccountsByFeatures(r, t, f, op); return null; }); }
        @Override public void getAuthToken(IAccountManagerResponse r, Account a, String tt, boolean n, boolean e, Bundle o) throws RemoteException { inServer(() -> { delegate.getAuthToken(r, a, tt, n, e, o); return null; }); }
        @Override public void invalidateAuthToken(String t, String tok) throws RemoteException { inServer(() -> { delegate.invalidateAuthToken(t, tok); return null; }); }
        @Override public void addAccount(IAccountManagerResponse r, String t, String tt, String[] f, boolean e, Bundle o) throws RemoteException {
            Runnable h = onAddAccountHook;
            if (h != null) h.run();
            if (swallowAddAccount) return;
            if (intentOnlyAddAccount) {
                Bundle step1 = new Bundle();
                step1.putParcelable(AccountManager.KEY_INTENT, new Intent("com.google.LOGIN"));
                r.onResult(step1);
                return;
            }
            if (twoStepIntentAddAccount) {
                Bundle step1 = new Bundle();
                step1.putParcelable(AccountManager.KEY_INTENT, new Intent("com.google.LOGIN"));
                r.onResult(step1);
                Bundle step2 = new Bundle();
                step2.putString(AccountManager.KEY_ACCOUNT_NAME, "final@gmail.com");
                step2.putString(AccountManager.KEY_ACCOUNT_TYPE, t);
                r.onResult(step2);
                return;
            }
            inServer(() -> { delegate.addAccount(r, t, tt, f, e, o); return null; });
        }
        @Override public void addAccountAsUser(IAccountManagerResponse r, String t, String tt, String[] f, boolean e, Bundle o, int u) throws RemoteException { inServer(() -> { delegate.addAccountAsUser(r, t, tt, f, e, o, u); return null; }); }
        @Override public void updateCredentials(IAccountManagerResponse r, Account a, String tt, boolean e, Bundle o) throws RemoteException { inServer(() -> { delegate.updateCredentials(r, a, tt, e, o); return null; }); }
        @Override public void confirmCredentialsAsUser(IAccountManagerResponse r, Account a, Bundle o, boolean e, int u) throws RemoteException { inServer(() -> { delegate.confirmCredentialsAsUser(r, a, o, e, u); return null; }); }
        @Override public void startAddAccountSession(IAccountManagerResponse r, String t, String tt, String[] f, boolean e, Bundle o) throws RemoteException { inServer(() -> { delegate.startAddAccountSession(r, t, tt, f, e, o); return null; }); }
        @Override public void finishSessionAsUser(IAccountManagerResponse r, Bundle sb, boolean e, Bundle ai, int u) throws RemoteException {
            finishSessionCalls.incrementAndGet();
            java.util.function.Consumer<IAccountManagerResponse> h = onFinishSessionHook;
            if (h != null) h.accept(r);
            if (decryptThenThrowOnFinishSession) {
                r.onError(AccountLogic.ERROR_CODE_BAD_REQUEST, "failed to decrypt session bundle");
                throw new RemoteException("injected RemoteException after decrypt callback");
            }
            if (swallowFinishSession) return;
            inServer(() -> { delegate.finishSessionAsUser(r, sb, e, ai, u); return null; });
        }
        // Denied methods pass through for completeness:
        @Override public String getPassword(Account a) throws RemoteException { return inServer(() -> delegate.getPassword(a)); }
        @Override public String getUserData(Account a, String k) throws RemoteException { return inServer(() -> delegate.getUserData(a, k)); }
        @Override public Account[] getAccountsForPackage(String p, int u, String op) throws RemoteException { return inServer(() -> delegate.getAccountsForPackage(p, u, op)); }
        @Override public boolean addAccountExplicitly(Account a, String pw, Bundle ex, String op) throws RemoteException { return inServer(() -> delegate.addAccountExplicitly(a, pw, ex, op)); }
        @Override public void removeAccountAsUser(IAccountManagerResponse r, Account a, boolean e, int u) throws RemoteException { inServer(() -> { delegate.removeAccountAsUser(r, a, e, u); return null; }); }
        @Override public boolean removeAccountExplicitly(Account a) throws RemoteException { return inServer(() -> delegate.removeAccountExplicitly(a)); }
        @Override public void copyAccountToUser(IAccountManagerResponse r, Account a, int uf, int ut) throws RemoteException { inServer(() -> { delegate.copyAccountToUser(r, a, uf, ut); return null; }); }
        @Override public String peekAuthToken(Account a, String tt) throws RemoteException { return inServer(() -> delegate.peekAuthToken(a, tt)); }
        @Override public void setAuthToken(Account a, String tt, String tok) throws RemoteException { inServer(() -> { delegate.setAuthToken(a, tt, tok); return null; }); }
        @Override public void setPassword(Account a, String pw) throws RemoteException { inServer(() -> { delegate.setPassword(a, pw); return null; }); }
        @Override public void clearPassword(Account a) throws RemoteException { inServer(() -> { delegate.clearPassword(a); return null; }); }
        @Override public void setUserData(Account a, String k, String v) throws RemoteException { inServer(() -> { delegate.setUserData(a, k, v); return null; }); }
        @Override public void updateAppPermission(Account a, String tt, int u, boolean v) throws RemoteException { inServer(() -> { delegate.updateAppPermission(a, tt, u, v); return null; }); }
        @Override public void editProperties(IAccountManagerResponse r, String t, boolean e) throws RemoteException { inServer(() -> { delegate.editProperties(r, t, e); return null; }); }
        @Override public boolean accountAuthenticated(Account a) throws RemoteException { return inServer(() -> delegate.accountAuthenticated(a)); }
        @Override public void getAuthTokenLabel(IAccountManagerResponse r, String t, String tt) throws RemoteException { inServer(() -> { delegate.getAuthTokenLabel(r, t, tt); return null; }); }
        @Override public void addSharedAccountsFromParentUser(int p, int u, String op) throws RemoteException { inServer(() -> { delegate.addSharedAccountsFromParentUser(p, u, op); return null; }); }
        @Override public void renameAccount(IAccountManagerResponse r, Account a, String n) throws RemoteException { inServer(() -> { delegate.renameAccount(r, a, n); return null; }); }
        @Override public String getPreviousName(Account a) throws RemoteException { return inServer(() -> delegate.getPreviousName(a)); }
        @Override public void startUpdateCredentialsSession(IAccountManagerResponse r, Account a, String tt, boolean e, Bundle o) throws RemoteException { inServer(() -> { delegate.startUpdateCredentialsSession(r, a, tt, e, o); return null; }); }
        @Override public boolean someUserHasAccount(Account a) throws RemoteException { return inServer(() -> delegate.someUserHasAccount(a)); }
        @Override public void isCredentialsUpdateSuggested(IAccountManagerResponse r, Account a, String s) throws RemoteException { inServer(() -> { delegate.isCredentialsUpdateSuggested(r, a, s); return null; }); }
        @Override @SuppressWarnings("rawtypes") public Map getPackagesAndVisibilityForAccount(Account a) throws RemoteException { return inServer(() -> delegate.getPackagesAndVisibilityForAccount(a)); }
        @Override @SuppressWarnings("rawtypes") public boolean addAccountExplicitlyWithVisibility(Account a, String pw, Bundle ex, Map v, String op) throws RemoteException { return inServer(() -> delegate.addAccountExplicitlyWithVisibility(a, pw, ex, v, op)); }
        @Override public boolean setAccountVisibility(Account a, String p, int v) throws RemoteException { return inServer(() -> delegate.setAccountVisibility(a, p, v)); }
        @Override public int getAccountVisibility(Account a, String p) throws RemoteException { return inServer(() -> delegate.getAccountVisibility(a, p)); }
        @Override @SuppressWarnings("rawtypes") public Map getAccountsAndVisibilityForPackage(String p, String t) throws RemoteException { return inServer(() -> delegate.getAccountsAndVisibilityForPackage(p, t)); }
        @Override public void registerAccountListener(String[] t, String op) throws RemoteException { inServer(() -> { delegate.registerAccountListener(t, op); return null; }); }
        @Override public void unregisterAccountListener(String[] t, String op) throws RemoteException { inServer(() -> { delegate.unregisterAccountListener(t, op); return null; }); }
        @Override public boolean hasAccountAccess(Account a, String p, UserHandle u) throws RemoteException { return inServer(() -> delegate.hasAccountAccess(a, p, u)); }
        @Override public IntentSender createRequestAccountAccessIntentSenderAsUser(Account a, String p, UserHandle u) throws RemoteException { return inServer(() -> delegate.createRequestAccountAccessIntentSenderAsUser(a, p, u)); }
        @Override public void onAccountAccessed(String tok) throws RemoteException { inServer(() -> { delegate.onAccountAccessed(tok); return null; }); }
    }

    private interface ThrowingSection { void run() throws Exception; }

    private static void runSection(String name, ThrowingSection s) {
        try {
            s.run();
        } catch (Exception e) {
            failed++;
            System.out.println("FAIL uncaught-" + name + ": " + e);
        } finally {
            Binder.THREAD_CALLING_UID.remove();
            Binder.THREAD_CALLING_PID.remove();
        }
    }

    public static void main(String[] args) throws Exception {
        AccountManagerAdapter.sRemoteWatchdogIntervalMs = 20L;
        Path tmpRoot = Files.createTempDirectory("m6-test-");
        runSection("M1", () -> testM1_DiscoveryAndCaching(tmpRoot));
        runSection("M2_M3_M4", () -> testM2_M3_M4_PublishAdmissionWhitelist(tmpRoot));
        runSection("M5_M6_M7", () -> testM5_M6_M7_ClientBindingsForwardingAndCallerKeys(tmpRoot));
        runSection("M8", () -> testM8_TokenCache6TupleAndVisibility(tmpRoot));
        runSection("P1_P4", () -> testP1_P4_Store0600AndSymlinkAndD2Off(tmpRoot));
        System.out.println("M6_TEST_COMPLETED passed=" + passed + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }

    private static void setupIdentities(long gmsUpdate, long ytUpdate) {
        GmsPackageTrust.THROW_ON_LOOKUP = false;
        GmsPackageTrust.IDENTITIES.clear();
        GmsPackageTrust.IDENTITIES.put("com.google.android.gms",
                new BmsInstallationIdentity("com.google.android.gms", 10050, 1000L, gmsUpdate, "/data/app/gms.apk", "SIG-GOOGLE"));
        GmsPackageTrust.IDENTITIES.put("com.google.android.gms.authpkg",
                new BmsInstallationIdentity("com.google.android.gms.authpkg", 10052, 1000L, gmsUpdate, "/data/app/gms-auth.apk", "SIG-GOOGLE"));
        GmsPackageTrust.IDENTITIES.put("com.google.android.gms.thirdpkg",
                new BmsInstallationIdentity("com.google.android.gms.thirdpkg", 10053, 1000L, gmsUpdate, "/data/app/gms-third.apk", "SIG-GOOGLE"));
        GmsPackageTrust.IDENTITIES.put("com.google.android.gms.deadpkg",
                new BmsInstallationIdentity("com.google.android.gms.deadpkg", 10054, 1000L, gmsUpdate, "/data/app/gms-dead.apk", "SIG-GOOGLE"));
        GmsPackageTrust.IDENTITIES.put("com.google.android.youtube",
                new BmsInstallationIdentity("com.google.android.youtube", 10100, 1000L, ytUpdate, "/data/app/yt.apk", "SIG-GOOGLE"));
        GmsPackageTrust.IDENTITIES.put("com.thirdparty.app",
                new BmsInstallationIdentity("com.thirdparty.app", 10200, 1000L, 1000L, "/data/app/tp.apk", "SIG-TP"));
    }

    private static void testM1_DiscoveryAndCaching(Path tmpRoot) throws Exception {
        setupIdentities(1500L, 1500L);
        FakePm pm = new FakePm();
        pm.addPkg("com.google.android.youtube", 10100, 34);
        pm.addPkg("com.google.android.gms", 10050, 34);
        ResolveInfo nullRi = new ResolveInfo(); // null serviceInfo
        ResolveInfo ownRi = makeAuthResolve("com.google.android.youtube", 10100, "com.yt.LocalAuth", "com.yt.local", false);
        ResolveInfo gmsRi = makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true);
        pm.services.put("com.google.android.youtube", Collections.singletonList(ownRi));
        pm.services.put("com.google.android.gms", Collections.singletonList(gmsRi));

        File dir = Files.createDirectory(tmpRoot.resolve("m1-yt")).toFile();
        FakeApp ytApp = new FakeApp("com.google.android.youtube", pm, dir);
        ActivityThread.CURRENT_APP = ytApp;
        ActivityThread.CURRENT_PKG = "com.google.android.youtube";
        ActivityThread.CURRENT_PROC = "com.google.android.youtube";
        android.os.Process.MY_UID = 10100;
        Binder.CALLING_UID = 10100;

        AccountManagerAdapter client = new AccountManagerAdapter(new FakeTransport());

        // D2 OFF: only own package queried; GMS never queried.
        GmsD2Feature.ENABLED = false;
        AuthenticatorDescription[] offTypes = client.getAuthenticatorTypes(0);
        check("M1-off-only-own", offTypes.length == 1 && "com.yt.local".equals(offTypes[0].type), Arrays.toString(offTypes));
        check("M1-off-no-gms-query", pm.gmsQueryCount.get() == 0, "gmsQueryCount=" + pm.gmsQueryCount.get());

        // D2 ON with transient null XML parser load (AOSP ApplicationPackageManager.getXml swallows exceptions to null):
        // MUST NOT permanently negative-cache!
        GmsD2Feature.ENABLED = true;
        XmlResourceParser savedGmsParser = gmsRi.serviceInfo.xmlParser;
        gmsRi.serviceInfo.xmlParser = null;
        AuthenticatorDescription[] nullXmlFail = client.getAuthenticatorTypes(0);
        check("M1-null-xml-returns-own", nullXmlFail.length == 1 && "com.yt.local".equals(nullXmlFail[0].type), "len=" + nullXmlFail.length);
        gmsRi.serviceInfo.xmlParser = savedGmsParser;
        AuthenticatorDescription[] afterNullXml = client.getAuthenticatorTypes(0);
        check("M1-null-xml-recovers-gms", afterNullXml.length == 2 && "com.google".equals(afterNullXml[1].type), "len=" + afterNullXml.length);

        // Fresh adapter: D2 ON with transient parser IOException: NOT permanently negative-cached!
        AccountManagerAdapter clientIo = new AccountManagerAdapter(new FakeTransport());
        ((StubXmlParser) gmsRi.serviceInfo.xmlParser).throwIoOnce.set(true);
        AuthenticatorDescription[] ioFail = clientIo.getAuthenticatorTypes(0);
        check("M1-transient-io-returns-own", ioFail.length == 1 && "com.yt.local".equals(ioFail[0].type), "len=" + ioFail.length);
        // Next call recovers GMS (proves transient IOException was NOT negative-cached!)
        AuthenticatorDescription[] afterIo = clientIo.getAuthenticatorTypes(0);
        check("M1-transient-io-recovers-gms", afterIo.length == 2 && "com.google".equals(afterIo[1].type), "len=" + afterIo.length);

        // Fresh adapter: transient parse/resources RuntimeException: NOT permanently negative-cached!
        AccountManagerAdapter client2 = new AccountManagerAdapter(new FakeTransport());
        pm.throwOnResources.set(true);
        AuthenticatorDescription[] resFail = client2.getAuthenticatorTypes(0);
        check("M1-transient-parse-empty", resFail.length == 0, "len=" + resFail.length);
        pm.throwOnResources.set(false);
        pm.throwOnGmsQuery.set(true);
        AuthenticatorDescription[] transientTypes = client2.getAuthenticatorTypes(0);
        check("M1-transient-returns-own", transientTypes.length == 1 && "com.yt.local".equals(transientTypes[0].type), "len=" + transientTypes.length);
        pm.throwOnGmsQuery.set(false);
        AuthenticatorDescription[] onTypes = client2.getAuthenticatorTypes(0);
        check("M1-recovered-discovers-gms", onTypes.length == 2 && "com.google".equals(onTypes[1].type), "len=" + onTypes.length);

        // R12 M1 (Codex #3): Under D2 ON, transient own-package queryIntentServices RuntimeException MUST NOT
        // suppress healthy GMS authenticator discovery!
        pm.throwOnOwnQuery.set(true);
        AuthenticatorDescription[] ownThrowGmsOk = client2.getAuthenticatorTypes(0);
        pm.throwOnOwnQuery.set(false);
        check("M1-own-query-throw-still-discovers-gms",
                ownThrowGmsOk.length == 1 && "com.google".equals(ownThrowGmsOk[0].type),
                Arrays.toString(ownThrowGmsOk));

        // Toggle back OFF: cache refreshes to own-only.
        GmsD2Feature.ENABLED = false;
        AuthenticatorDescription[] offAgain = client2.getAuthenticatorTypes(0);
        check("M1-toggle-off-refreshes", offAgain.length == 1 && "com.yt.local".equals(offAgain[0].type), "len=" + offAgain.length);

        // R16 M1 (Codex #1): Concurrent D2-OFF discovery MUST serialize via mOffAuthLock so a second thread
        // cannot race with an empty query and overwrite a valid cached authenticator list!
        GmsD2Feature.ENABLED = false;
        AccountManagerAdapter clientConcOff = new AccountManagerAdapter(new FakeTransport());
        CountDownLatch t1InOwnQuery = new CountDownLatch(1);
        CountDownLatch releaseT1Own = new CountDownLatch(1);
        AtomicInteger concOwnCalls = new AtomicInteger(0);
        AtomicBoolean t2RanOwnQuery = new AtomicBoolean(false);
        pm.ownQueryOverride = pkg -> {
            int n = concOwnCalls.incrementAndGet();
            if (n == 1) {
                t1InOwnQuery.countDown();
                try { releaseT1Own.await(3, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                return Collections.singletonList(ownRi);
            }
            t2RanOwnQuery.set(true);
            return Collections.emptyList();
        };
        AtomicReference<AuthenticatorDescription[]> concOff1 = new AtomicReference<>();
        AtomicReference<AuthenticatorDescription[]> concOff2 = new AtomicReference<>();
        Thread concT1 = new Thread(() -> concOff1.set(clientConcOff.getAuthenticatorTypes(0)));
        concT1.start();
        check("M1-conc-off-t1-entered", t1InOwnQuery.await(3, TimeUnit.SECONDS), "t1 did not enter query");
        Thread concT2 = new Thread(() -> concOff2.set(clientConcOff.getAuthenticatorTypes(0)));
        concT2.start();
        long concDl = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (System.nanoTime() < concDl) {
            if (t2RanOwnQuery.get() || concT2.getState() == Thread.State.BLOCKED) break;
            Thread.yield();
        }
        releaseT1Own.countDown();
        concT1.join(3000);
        concT2.join(3000);
        pm.ownQueryOverride = null;
        AuthenticatorDescription[] concAfter = clientConcOff.getAuthenticatorTypes(0);
        check("M1-conc-d2-off-serialized-preserves-valid-cache",
                !t2RanOwnQuery.get() && concOwnCalls.get() == 1
                        && concOff1.get() != null && concOff1.get().length == 1
                        && concOff2.get() != null && concOff2.get().length == 1
                        && concAfter.length == 1,
                "t2Ran=" + t2RanOwnQuery.get() + " calls=" + concOwnCalls.get() + " after=" + concAfter.length);

        // R5 M1: Transient null applicationInfo & null serviceInfo MUST NOT permanently negative-cache incomplete discovery!
        pm.services.put("com.google.android.youtube", Arrays.asList(nullRi, ownRi));
        AccountManagerAdapter clientNullRi = new AccountManagerAdapter(new FakeTransport());
        GmsD2Feature.ENABLED = true;
        AuthenticatorDescription[] withNullRi = clientNullRi.getAuthenticatorTypes(0);
        check("M1-null-serviceinfo-guarded", withNullRi.length == 2, "len=" + withNullRi.length);
        pm.services.put("com.google.android.youtube", Collections.singletonList(ownRi));
        AccountManagerAdapter clientNullAi = new AccountManagerAdapter(new FakeTransport());
        ApplicationInfo savedAi = gmsRi.serviceInfo.applicationInfo;
        gmsRi.serviceInfo.applicationInfo = null;
        AuthenticatorDescription[] nullAiFail = clientNullAi.getAuthenticatorTypes(0);
        check("M1-null-appinfo-returns-own", nullAiFail.length == 1 && "com.yt.local".equals(nullAiFail[0].type), "len=" + nullAiFail.length);
        gmsRi.serviceInfo.applicationInfo = savedAi;
        AuthenticatorDescription[] afterNullAi = clientNullAi.getAuthenticatorTypes(0);
        check("M1-null-appinfo-not-negative-cached", afterNullAi.length == 2 && "com.google".equals(afterNullAi[1].type), "len=" + afterNullAi.length);

        // R6 M1: Transient empty GMS query list (e.g. AndroidPackageResolver IOException returning empty) MUST NOT negative-cache!
        AccountManagerAdapter clientEmptyGms = new AccountManagerAdapter(new FakeTransport());
        pm.services.put("com.google.android.gms", Collections.emptyList());
        AuthenticatorDescription[] emptyGms = clientEmptyGms.getAuthenticatorTypes(0);
        check("M1-empty-gms-returns-own", emptyGms.length == 1 && "com.yt.local".equals(emptyGms[0].type), "len=" + emptyGms.length);
        pm.services.put("com.google.android.gms", Collections.singletonList(gmsRi));
        AuthenticatorDescription[] afterEmptyGms = clientEmptyGms.getAuthenticatorTypes(0);
        check("M1-empty-gms-query-not-negative-cached", afterEmptyGms.length == 2 && "com.google".equals(afterEmptyGms[1].type), "len=" + afterEmptyGms.length);

        // R5 M1: GMS update moving authenticator from :auth to :auth2 invalidates discovery cache via BMS identity!
        ResolveInfo gmsAuth1 = makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true, "com.google.android.gms.auth1");
        pm.services.put("com.google.android.gms", Collections.singletonList(gmsAuth1));
        AccountManagerAdapter clientUpd = new AccountManagerAdapter(new FakeTransport());
        setupIdentities(1500L, 1500L);
        clientUpd.getAuthenticatorTypes(0);
        String procBefore = ((AccountManagerAdapter.Info) clientUpd.logicForTest().authenticatorFor("com.google").info).processName;
        // Now update GMS BMS identity to 2500L AND move authenticator to .auth2:
        ResolveInfo gmsAuth2 = makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true, "com.google.android.gms.auth2");
        pm.services.put("com.google.android.gms", Collections.singletonList(gmsAuth2));
        setupIdentities(2500L, 1500L);
        String procAfter = ((AccountManagerAdapter.Info) clientUpd.logicForTest().authenticatorFor("com.google").info).processName;
        check("M1-gms-update-moves-process",
                "com.google.android.gms.auth1".equals(procBefore) && "com.google.android.gms.auth2".equals(procAfter),
                "before=" + procBefore + " after=" + procAfter);

        // R10 M1 (Codex A5): BMS advances to gen B while PM resolver STILL serves gen A (:auth1), client queries
        // during the lag interval, then PM refreshes to :auth2 -> next call MUST return :auth2 (never pinned to :auth1)!
        AccountManagerAdapter clientLag = new AccountManagerAdapter(new FakeTransport());
        pm.services.put("com.google.android.gms", Collections.singletonList(gmsAuth1));
        setupIdentities(1500L, 1500L);
        AccountLogic.Authenticator lagAuth1 = clientLag.logicForTest().authenticatorFor("com.google");
        String lagBefore = lagAuth1 == null ? null : ((AccountManagerAdapter.Info) lagAuth1.info).processName;
        // Advance BMS to 2500L while PM STILL serves gmsAuth1 (:auth1), and query during lag window!
        setupIdentities(2500L, 1500L);
        AccountLogic.Authenticator lagAuth2 = clientLag.logicForTest().authenticatorFor("com.google");
        String lagMid = lagAuth2 == null ? null : ((AccountManagerAdapter.Info) lagAuth2.info).processName;
        // Now PM refreshes to gmsAuth2 (:auth2) while BMS stays at 2500L!
        pm.services.put("com.google.android.gms", Collections.singletonList(gmsAuth2));
        AccountLogic.Authenticator lagAuth3 = clientLag.logicForTest().authenticatorFor("com.google");
        String lagAfter = lagAuth3 == null ? null : ((AccountManagerAdapter.Info) lagAuth3.info).processName;
        check("M1-bms-advances-before-pm-refresh-no-stale-cache",
                "com.google.android.gms.auth1".equals(lagBefore)
                        && "com.google.android.gms.auth1".equals(lagMid)
                        && "com.google.android.gms.auth2".equals(lagAfter),
                "before=" + lagBefore + " mid=" + lagMid + " after=" + lagAfter);

        // R25 M1 (Codex-A1a): D2 OFF preserves exact main caching (first XML/parse failure caches empty list);
        // D2 ON NEVER caches discovery so transient XML/parse errors recover immediately on next call!
        GmsD2Feature.ENABLED = false;
        AccountManagerAdapter offTransient = new AccountManagerAdapter(new FakeTransport());
        XmlResourceParser savedOwnParser = ownRi.serviceInfo.xmlParser;
        ownRi.serviceInfo.xmlParser = null;
        AuthenticatorDescription[] offNullXml = offTransient.getAuthenticatorTypes(0);
        ownRi.serviceInfo.xmlParser = savedOwnParser;
        AuthenticatorDescription[] offStillCachedEmpty = offTransient.getAuthenticatorTypes(0);
        check("M1-d2-off-caches-first-discovery-like-main",
                offNullXml.length == 0 && offStillCachedEmpty.length == 0,
                "first=" + offNullXml.length + " second=" + offStillCachedEmpty.length);
        GmsD2Feature.ENABLED = true;
        AccountManagerAdapter onTransient = new AccountManagerAdapter(new FakeTransport());
        ownRi.serviceInfo.xmlParser = null;
        AuthenticatorDescription[] onNullXml = onTransient.getAuthenticatorTypes(0);
        ownRi.serviceInfo.xmlParser = savedOwnParser;
        ((StubXmlParser) ownRi.serviceInfo.xmlParser).throwIoOnce.set(true);
        AuthenticatorDescription[] onIoErr = onTransient.getAuthenticatorTypes(0);
        ownRi.serviceInfo.xmlParser = new StubXmlParser("wrong-root", "com.yt.local", false);
        AuthenticatorDescription[] onBadTag = onTransient.getAuthenticatorTypes(0);
        ownRi.serviceInfo.xmlParser = savedOwnParser;
        ((StubXmlParser) ownRi.serviceInfo.xmlParser).throwXmlPullOnce.set(true);
        AuthenticatorDescription[] onXmlPull = onTransient.getAuthenticatorTypes(0);
        ApplicationInfo savedOwnAi = ownRi.serviceInfo.applicationInfo;
        ownRi.serviceInfo.applicationInfo = null;
        AuthenticatorDescription[] onNullAi = onTransient.getAuthenticatorTypes(0);
        ownRi.serviceInfo.applicationInfo = savedOwnAi;
        AuthenticatorDescription[] onRecovered = onTransient.getAuthenticatorTypes(0);
        boolean onSawLocal = false;
        for (AuthenticatorDescription d : onRecovered) {
            if ("com.yt.local".equals(d.type)) onSawLocal = true;
        }
        check("M1-d2-on-transient-errors-not-negative-cached",
                onNullXml.length == 1 && onIoErr.length == 1 && onBadTag.length == 1
                        && onXmlPull.length == 1 && onNullAi.length == 1
                        && onRecovered.length == 2 && onSawLocal,
                "nullXml=" + onNullXml.length + " io=" + onIoErr.length + " badTag=" + onBadTag.length
                        + " xmlPull=" + onXmlPull.length + " nullAi=" + onNullAi.length + " rec=" + onRecovered.length);

        // R7 M1/M2: In GMS's own process with D2 ON, transient empty own queryIntentServices MUST NOT permanently
        // negative-cache empty authenticators and block subsequent publishD2AccountEndpointIfOwner()!
        File gmsM1Dir = Files.createDirectory(tmpRoot.resolve("m1-gms-own")).toFile();
        FakeApp gmsM1App = new FakeApp("com.google.android.gms", pm, gmsM1Dir);
        ActivityThread.CURRENT_APP = gmsM1App;
        ActivityThread.CURRENT_PKG = "com.google.android.gms";
        ActivityThread.CURRENT_PROC = "com.google.android.gms";
        android.os.Process.MY_UID = 10050;
        Binder.CALLING_UID = 10050;
        FakeTransport trGmsM1 = new FakeTransport();
        AccountManagerAdapter gmsOwnEmpty = new AccountManagerAdapter(trGmsM1);
        pm.services.put("com.google.android.gms", Collections.emptyList());
        gmsOwnEmpty.publishD2AccountEndpointIfOwner();
        int regAfterEmpty = trGmsM1.registerCalls.get();
        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true, "com.google.android.gms")));
        gmsOwnEmpty.publishD2AccountEndpointIfOwner();
        check("M1-gms-own-empty-query-not-negative-cached",
                regAfterEmpty == 0 && trGmsM1.registerCalls.get() == 1,
                "before=" + regAfterEmpty + " after=" + trGmsM1.registerCalls.get());

        // R8 M1: GMS own-process discovery cache invalidates when GMS's own BMS identity changes!
        String gmsOwnProcBefore = ((AccountManagerAdapter.Info) gmsOwnEmpty.logicForTest().authenticatorFor("com.google").info).processName;
        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true, "com.google.android.gms.persistent2")));
        setupIdentities(3500L, 1500L);
        String gmsOwnProcAfter = ((AccountManagerAdapter.Info) gmsOwnEmpty.logicForTest().authenticatorFor("com.google").info).processName;
        check("M1-gms-own-identity-change-invalidates-cache",
                "com.google.android.gms".equals(gmsOwnProcBefore) && "com.google.android.gms.persistent2".equals(gmsOwnProcAfter),
                "before=" + gmsOwnProcBefore + " after=" + gmsOwnProcAfter);

        // R8 M1: getServiceInfo fallback returning null service name MUST NOT cache wrong processName!
        ActivityThread.CURRENT_APP = ytApp;
        ActivityThread.CURRENT_PKG = "com.google.android.youtube";
        ActivityThread.CURRENT_PROC = "com.google.android.youtube";
        android.os.Process.MY_UID = 10100;
        Binder.CALLING_UID = 10100;
        setupIdentities(1500L, 1500L);
        ResolveInfo gmsNoMeta = makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true, "com.google.android.gms.realproc");
        gmsNoMeta.serviceInfo.metaData = null;
        ServiceInfo badFallbackSi = new ServiceInfo();
        badFallbackSi.packageName = "com.google.android.gms";
        badFallbackSi.name = null; // null name from getServiceInfo fallback!
        badFallbackSi.processName = null;
        badFallbackSi.applicationInfo = gmsNoMeta.serviceInfo.applicationInfo;
        badFallbackSi.xmlParser = gmsNoMeta.serviceInfo.xmlParser;
        FakePm fallbackPm = new FakePm() {
            boolean returnBad = true;
            @Override public ServiceInfo getServiceInfo(ComponentName cn, int flags) {
                return returnBad ? badFallbackSi : makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true, "com.google.android.gms.realproc").serviceInfo;
            }
        };
        fallbackPm.addPkg("com.google.android.youtube", 10100, 34);
        fallbackPm.addPkg("com.google.android.gms", 10050, 34);
        fallbackPm.services.put("com.google.android.youtube", Collections.singletonList(ownRi));
        fallbackPm.services.put("com.google.android.gms", Collections.singletonList(gmsNoMeta));
        FakeApp ytFbApp = new FakeApp("com.google.android.youtube", fallbackPm, dir);
        ActivityThread.CURRENT_APP = ytFbApp;
        AccountManagerAdapter ytFb = new AccountManagerAdapter(new FakeTransport());
        AuthenticatorDescription[] fb1 = ytFb.getAuthenticatorTypes(0);
        check("M1-getServiceInfo-null-name-skipped", fb1.length == 1 && "com.yt.local".equals(fb1[0].type), "len=" + fb1.length);
        // Now restore valid getServiceInfo -> MUST NOT be stuck on negative cache!
        gmsNoMeta.serviceInfo.metaData = new Bundle();
        AuthenticatorDescription[] fb2 = ytFb.getAuthenticatorTypes(0);
        String fbProc = ytFb.logicForTest().authenticatorFor("com.google") == null ? null
                : ((AccountManagerAdapter.Info) ytFb.logicForTest().authenticatorFor("com.google").info).processName;
        check("M1-getServiceInfo-null-name-not-cached",
                fb2.length == 2 && "com.google.android.gms.realproc".equals(fbProc),
                "len=" + fb2.length + " proc=" + fbProc);
        ActivityThread.CURRENT_APP = ytApp;
    }

    private static void testM2_M3_M4_PublishAdmissionWhitelist(Path tmpRoot) throws Exception {
        setupIdentities(2000L, 2000L);
        FakePm pm = new FakePm();
        pm.addPkg("com.google.android.gms", 10050, 34);
        pm.addPkg("com.google.android.youtube", 10100, 34);
        pm.addPkg("com.thirdparty.app", 10200, 34);
        pm.linkPkgSig("com.google.android.gms", "com.google.android.youtube");
        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true)));

        File gmsDir = Files.createDirectory(tmpRoot.resolve("m2-gms")).toFile();
        FakeApp gmsApp = new FakeApp("com.google.android.gms", pm, gmsDir);
        ActivityThread.CURRENT_APP = gmsApp;
        ActivityThread.CURRENT_PKG = "com.google.android.gms";
        ActivityThread.CURRENT_PROC = "com.google.android.gms";
        android.os.Process.MY_UID = 10050;
        Binder.CALLING_UID = 10050;

        FakeTransport tr = new FakeTransport();
        AccountManagerAdapter gms = new AccountManagerAdapter(tr);

        // M2: D2 OFF -> no publish
        GmsD2Feature.ENABLED = false;
        gms.publishD2AccountEndpointIfOwner();
        check("M2-off-no-publish", tr.registerCalls.get() == 0, "calls=" + tr.registerCalls.get());

        // M2: non-owner -> no publish
        GmsD2Feature.ENABLED = true;
        File noOwnerDir = Files.createDirectory(tmpRoot.resolve("m2-tp")).toFile();
        ActivityThread.CURRENT_APP = new FakeApp("com.thirdparty.app", pm, noOwnerDir);
        ActivityThread.CURRENT_PKG = "com.thirdparty.app";
        ActivityThread.CURRENT_PROC = "com.thirdparty.app";
        android.os.Process.MY_UID = 10200;
        new AccountManagerAdapter(tr).publishD2AccountEndpointIfOwner();
        check("M2-non-owner-no-publish", tr.registerCalls.get() == 0, "calls=" + tr.registerCalls.get());

        // M2: restore GMS; D2 flips OFF during register AND reg.close() throws once -> queued in pendingRegCloses & drained next call!
        ActivityThread.CURRENT_APP = gmsApp;
        ActivityThread.CURRENT_PKG = "com.google.android.gms";
        ActivityThread.CURRENT_PROC = "com.google.android.gms";
        android.os.Process.MY_UID = 10050;
        tr.failNextRegCloseOnce = true;
        tr.onRegisterHook = () -> GmsD2Feature.ENABLED = false;
        gms.publishD2AccountEndpointIfOwner();
        tr.onRegisterHook = null;
        check("M2-reg-close-error-queued", gms.pendingRegCloseCountForTest() == 1, "pendingReg=" + gms.pendingRegCloseCountForTest());
        final String gmsAddr = "10050|com.google.android.gms|account:com.google.android.gms";
        // Next call drains pendingRegCloses and closes the leaked registration!
        gms.publishD2AccountEndpointIfOwner();
        check("M2-d2-off-mid-register-closed", gms.pendingRegCloseCountForTest() == 0
                && tr.regClosed.get() == 1 && !tr.endpoints.containsKey(gmsAddr),
                "pendingReg=" + gms.pendingRegCloseCountForTest() + " regClosed=" + tr.regClosed.get());

        // M2: transient register failure is NOT negative-cached -> second call succeeds
        GmsD2Feature.ENABLED = true;
        tr.failNextRegister = true;
        gms.publishD2AccountEndpointIfOwner();
        check("M2-transient-fail-retryable", !tr.endpoints.containsKey(gmsAddr), "should be absent");
        gms.publishD2AccountEndpointIfOwner();
        check("M2-retry-succeeds", tr.endpoints.containsKey(gmsAddr), "should be registered");

        // R13 M2 (Codex #1): If the underlying D2 listener exits after initial register() (e.g. transient BMS lookup
        // returning null on listener startup), isAccountPublicationLive() sees false and ensurePublishedIfOwner()
        // retires the dead registration and republishes!
        AtomicBoolean listenerAlive = new AtomicBoolean(true);
        gms.mListenerLiveProbeForTest = listenerAlive::get;
        int regBeforeDeath = tr.registerCalls.get();
        int closedBeforeDeath = tr.regClosed.get();
        gms.publishD2AccountEndpointIfOwner();
        check("M2-live-listener-no-republish", tr.registerCalls.get() == regBeforeDeath, "calls=" + tr.registerCalls.get());
        listenerAlive.set(false);
        gms.publishD2AccountEndpointIfOwner();
        listenerAlive.set(true);
        gms.mListenerLiveProbeForTest = null;
        check("M2-dead-listener-republished",
                tr.registerCalls.get() == regBeforeDeath + 1 && tr.regClosed.get() == closedBeforeDeath + 1,
                "regs=" + (tr.registerCalls.get() - regBeforeDeath) + " closed=" + (tr.regClosed.get() - closedBeforeDeath));

        D2HandleTransport.EndpointFactory<IBinder> factory = tr.endpoints.get(gmsAddr);

        // M3: open() admission failures
        GmsD2Feature.ENABLED = false;
        checkThrows("M3-open-d2-off", SecurityException.class, () -> {
            try { factory.open(new D2ServiceRouter.App("com.google.android.youtube", 10100), new D2ServiceRouter.Peer(10100, 6001), "account:com.google.android.gms"); }
            catch (IOException e) { throw new RuntimeException(e); }
        });
        GmsD2Feature.ENABLED = true;
        checkThrows("M3-open-uid-mismatch", SecurityException.class, () -> {
            try { factory.open(new D2ServiceRouter.App("com.google.android.youtube", 10100), new D2ServiceRouter.Peer(10200, 6001), "account:com.google.android.gms"); }
            catch (IOException e) { throw new RuntimeException(e); }
        });
        checkThrows("M3-open-cross-user", SecurityException.class, () -> {
            try { factory.open(new D2ServiceRouter.App("com.google.android.youtube", 110100), new D2ServiceRouter.Peer(110100, 6001), "account:com.google.android.gms"); }
            catch (IOException e) { throw new RuntimeException(e); }
        });
        GmsPackageTrust.IDENTITIES.remove("com.google.android.youtube");
        checkThrows("M3-open-bms-missing", SecurityException.class, () -> {
            try { factory.open(new D2ServiceRouter.App("com.google.android.youtube", 10100), new D2ServiceRouter.Peer(10100, 6001), "account:com.google.android.gms"); }
            catch (IOException e) { throw new RuntimeException(e); }
        });
        setupIdentities(2000L, 2000L);

        // Admit valid YouTube peer
        IAccountManager ytEndpoint = IAccountManager.Stub.asInterface(
                factory.open(new D2ServiceRouter.App("com.google.android.youtube", 10100),
                        new D2ServiceRouter.Peer(10100, 6001), "account:com.google.android.gms").handle());
        check("M3-admitted-stub", ytEndpoint != null, "null stub");

        // M3: per-RPC D2 OFF rejection & BMS install-gen change rejection
        GmsD2Feature.ENABLED = false;
        checkThrows("M3-rpc-d2-off", SecurityException.class, () -> {
            try { ytEndpoint.getAuthenticatorTypes(0); } catch (RemoteException e) { throw new RuntimeException(e); }
        });
        GmsD2Feature.ENABLED = true;
        setupIdentities(2000L, 9999L); // YouTube upgraded!
        checkThrows("M3-rpc-install-gen-changed", SecurityException.class, () -> {
            try { ytEndpoint.getAuthenticatorTypes(0); } catch (RemoteException e) { throw new RuntimeException(e); }
        });
        setupIdentities(2000L, 2000L);

        // R8 M3: D2 flips OFF DURING peer BMS lookup (while returning unchanged peer identity) -> MUST reject RPC!
        GmsPackageTrust.AFTER_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.youtube".equals(pkg)) {
                GmsD2Feature.ENABLED = false;
            }
        };
        checkThrows("M3-rpc-d2-off-during-bms-lookup-rejected", SecurityException.class, () -> {
            try { ytEndpoint.getAuthenticatorTypes(0); } catch (RemoteException e) { throw new RuntimeException(e); }
        });
        GmsPackageTrust.AFTER_LOOKUP_HOOK = null;
        GmsD2Feature.ENABLED = true;

        // R8 M8: Differently signed third-party remote peer with legacy PM.checkPermission returning GRANTED for
        // GET_ACCOUNTS_PRIVILEGED (simulating OHBundleMgrClient::checkPermission returning 0) STILL gets Account[0]
        // and is blocked by the custom-token visibility gate!
        gms.addAccountExplicitly(new Account("secret@gmail.com", "com.google"), null, null, "com.google.android.gms");
        pm.grantPerm("com.thirdparty.app", "android.permission.GET_ACCOUNTS_PRIVILEGED");
        pm.grantPerm("com.thirdparty.app", "android.permission.GET_ACCOUNTS");
        IAccountManager tpEndpoint = IAccountManager.Stub.asInterface(
                factory.open(new D2ServiceRouter.App("com.thirdparty.app", 10200),
                        new D2ServiceRouter.Peer(10200, 6002), "account:com.google.android.gms").handle());
        Account[] tpAccts = tpEndpoint.getAccountsAsUser("com.google", 0, "com.thirdparty.app");
        CapturingResponseWithLatch tpTokResp = new CapturingResponseWithLatch();
        Bundle tpOpt = new Bundle();
        tpOpt.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.thirdparty.app");
        tpEndpoint.getAuthToken(tpTokResp, new Account("secret@gmail.com", "com.google"), "oauth2", false, false, tpOpt);
        // R9 M3/M6: Nonempty feature query (runs on CALLS worker thread!) MUST ALSO hide secret@gmail.com
        // from ungranted differently-signed peer even when legacy PM returns GET_ACCOUNTS_PRIVILEGED!
        RecordingAuthenticator m2GmsAuth = new RecordingAuthenticator();
        m2GmsAuth.gmsAppRef = gmsApp;
        m2GmsAuth.gmsProcRef = "com.google.android.gms";
        gmsApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.GoogleAuth"), m2GmsAuth);
        CapturingResponseWithLatch tpFeatResp = new CapturingResponseWithLatch();
        tpEndpoint.getAccountsByFeatures(tpFeatResp, "com.google", new String[] {"service_hosted"}, "com.thirdparty.app");
        boolean gotTpFeat = tpFeatResp.await();
        Parcelable[] tpFeatAccts = tpFeatResp.result == null ? null : tpFeatResp.result.getParcelableArray(AccountManager.KEY_ACCOUNTS);
        // R11 M3/M6: Even with PEER_CALL == null under D2 ON (e.g. local visibility resolution for a foreign
        // package), packageHasPermission MUST fail closed and ignore legacy PM auto-grant!
        int localVisForTp = gms.logicForTest().resolveAccountVisibility(
                new AccountLogic.Acct("secret@gmail.com", "com.google", null), "com.thirdparty.app");
        pm.perms.remove("com.thirdparty.app");
        check("M8-remote-peer-ignores-legacy-pm-autogrant",
                tpAccts.length == 0 && tpTokResp.await() && tpTokResp.errorCode == AccountManager.ERROR_CODE_CANCELED,
                "accts=" + tpAccts.length + " err=" + tpTokResp.errorCode);
        check("M3-M6-getAccountsByFeatures-hides-ungranted-peer-with-pm-autogrant",
                gotTpFeat && tpFeatAccts != null && tpFeatAccts.length == 0
                        && localVisForTp == AccountLogic.VISIBILITY_USER_MANAGED_NOT_VISIBLE,
                "got=" + gotTpFeat + " len=" + (tpFeatAccts == null ? -1 : tpFeatAccts.length) + " localVisForTp=" + localVisForTp);

        // R10 M3 (Codex A2): BMS-verified peer WITH explicit account visibility whose ordinary PM UID lookup throws
        // NameNotFoundException MUST STILL see the account in FeaturesSession.run() on the CALLS worker thread!
        gms.setAccountVisibility(new Account("secret@gmail.com", "com.google"), "com.thirdparty.app", AccountLogic.VISIBILITY_VISIBLE);
        Integer savedTpUid = pm.uids.remove("com.thirdparty.app");
        CapturingResponseWithLatch tpVisFeatResp = new CapturingResponseWithLatch();
        tpEndpoint.getAccountsByFeatures(tpVisFeatResp, "com.google", new String[] {"service_hosted"}, "com.thirdparty.app");
        boolean gotTpVisFeat = tpVisFeatResp.await();
        Parcelable[] tpVisFeatAccts = tpVisFeatResp.result == null ? null
                : tpVisFeatResp.result.getParcelableArray(AccountManager.KEY_ACCOUNTS);
        if (savedTpUid != null) pm.uids.put("com.thirdparty.app", savedTpUid);
        gms.setAccountVisibility(new Account("secret@gmail.com", "com.google"), "com.thirdparty.app", AccountLogic.VISIBILITY_NOT_VISIBLE);
        check("M3-FeaturesSession-run-restores-peer-when-pm-missing",
                gotTpVisFeat && tpVisFeatAccts != null && tpVisFeatAccts.length == 1
                        && "secret@gmail.com".equals(((Account) tpVisFeatAccts[0]).name),
                "got=" + gotTpVisFeat + " len=" + (tpVisFeatAccts == null ? -1 : tpVisFeatAccts.length));

        // M4: cross-user & opPackageName mismatch & getAccountsByTypeForPackage other pkg
        checkThrows("M4-cross-user-getAccounts", SecurityException.class, () -> {
            try { ytEndpoint.getAccountsAsUser("com.google", 10, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); }
        });
        checkThrows("M4-opPkg-mismatch", SecurityException.class, () -> {
            try { ytEndpoint.getAccountsAsUser("com.google", 0, "com.google.android.gms"); } catch (RemoteException e) { throw new RuntimeException(e); }
        });
        checkThrows("M4-opPkg-null-rejected", SecurityException.class, () -> {
            try { ytEndpoint.getAccountsAsUser("com.google", 0, null); } catch (RemoteException e) { throw new RuntimeException(e); }
        });
        checkThrows("M4-forPackage-other-pkg", SecurityException.class, () -> {
            try { ytEndpoint.getAccountsByTypeForPackage("com.google", "com.thirdparty.app", "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); }
        });

        // M4: ALL 32 denied methods throw SecurityException unconditionally!
        Account acct = new Account("alice@gmail.com", "com.google");
        CapturingResponseWithLatch dummyResp = new CapturingResponseWithLatch();
        Runnable[] deniedCalls = new Runnable[] {
            () -> { try { ytEndpoint.getPassword(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getUserData(acct, "k"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getAccountsForPackage("com.google.android.youtube", 10100, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.addAccountExplicitly(acct, "pw", null, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.removeAccountAsUser(dummyResp, acct, false, 0); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.removeAccountExplicitly(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.copyAccountToUser(dummyResp, acct, 0, 10); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.peekAuthToken(acct, "oauth2"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.setAuthToken(acct, "oauth2", "t"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.setPassword(acct, "pw"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.clearPassword(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.setUserData(acct, "k", "v"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.updateAppPermission(acct, "oauth2", 10100, true); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.editProperties(dummyResp, "com.google", false); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.accountAuthenticated(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getAuthTokenLabel(dummyResp, "com.google", "oauth2"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.addSharedAccountsFromParentUser(0, 10, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.renameAccount(dummyResp, acct, "bob@gmail.com"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getPreviousName(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.startUpdateCredentialsSession(dummyResp, acct, "oauth2", false, new Bundle()); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.someUserHasAccount(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.isCredentialsUpdateSuggested(dummyResp, acct, "st"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getPackagesAndVisibilityForAccount(acct); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.addAccountExplicitlyWithVisibility(acct, "pw", null, null, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.setAccountVisibility(acct, "com.google.android.youtube", 1); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getAccountVisibility(acct, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.getAccountsAndVisibilityForPackage("com.google.android.youtube", "com.google"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.registerAccountListener(new String[]{"com.google"}, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.unregisterAccountListener(new String[]{"com.google"}, "com.google.android.youtube"); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.hasAccountAccess(acct, "com.google.android.youtube", new UserHandle(0)); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.createRequestAccountAccessIntentSenderAsUser(acct, "com.google.android.youtube", new UserHandle(0)); } catch (RemoteException e) { throw new RuntimeException(e); } },
            () -> { try { ytEndpoint.onAccountAccessed("tok"); } catch (RemoteException e) { throw new RuntimeException(e); } },
        };
        check("M4-denied-count-32", deniedCalls.length == 32, "len=" + deniedCalls.length);
        for (int i = 0; i < deniedCalls.length; i++) {
            checkThrows("M4-denied-" + i, SecurityException.class, deniedCalls[i]);
        }

        // R20 M1/M3/M6 (Codex #1): Real D2BinderSession installs peer's Binder UID/PID (e.g. YouTube 10100/9100)
        // when calling GMS's ACCOUNT endpoint; PackageManagerAdapter.readAdmittedPackageMinimalRecord rejects
        // foreign Binder UID/PID. discover(true) MUST clear Binder calling identity for own-package discovery,
        // restore it in finally, and NEVER query foreign GMS when a non-GMS server serves a D2 peer!
        {
            File bidDir = Files.createDirectory(tmpRoot.resolve("m1-peer-binder-id")).toFile();
            final AtomicBoolean sawForeignBinderInPm = new AtomicBoolean(false);
            final AtomicBoolean sawForeignGmsQueryInPeer = new AtomicBoolean(false);
            final AtomicInteger strictGmsQuerySeq = new AtomicInteger(0);
            final AtomicInteger strictGmsEmptyBefore = new AtomicInteger(0);
            final AtomicInteger strictGmsEmptyAfter = new AtomicInteger(Integer.MAX_VALUE);
            FakePm strictPm = new FakePm() {
                @Override
                public List<ResolveInfo> queryIntentServices(Intent intent, int flags) {
                    if (Binder.getCallingUid() != android.os.Process.myUid()
                            || Binder.getCallingPid() != android.os.Process.myPid()) {
                        sawForeignBinderInPm.set(true);
                        return Collections.emptyList();
                    }
                    if ("com.google.android.gms".equals(intent.getPackage())
                            && !"com.google.android.gms".equals(ActivityThread.currentPackageName())) {
                        sawForeignGmsQueryInPeer.set(true);
                    }
                    if ("com.google.android.gms".equals(intent.getPackage())) {
                        int seq = strictGmsQuerySeq.incrementAndGet();
                        if (seq <= strictGmsEmptyBefore.get() || seq > strictGmsEmptyAfter.get()) {
                            return Collections.emptyList();
                        }
                    }
                    return super.queryIntentServices(intent, flags);
                }
                @Override
                public int checkSignatures(int uidA, int uidB) {
                    if (Binder.getCallingUid() != android.os.Process.myUid()
                            || Binder.getCallingPid() != android.os.Process.myPid()) {
                        sawForeignBinderInPm.set(true);
                        return SIGNATURE_NO_MATCH;
                    }
                    return super.checkSignatures(uidA, uidB);
                }
                @Override
                public int checkSignatures(String pkgA, String pkgB) {
                    if (Binder.getCallingUid() != android.os.Process.myUid()
                            || Binder.getCallingPid() != android.os.Process.myPid()) {
                        sawForeignBinderInPm.set(true);
                        return SIGNATURE_NO_MATCH;
                    }
                    return super.checkSignatures(pkgA, pkgB);
                }
            };
            strictPm.addPkg("com.google.android.gms", 10050, 34);
            strictPm.addPkg("com.google.android.youtube", 10100, 34);
            strictPm.services.put("com.google.android.gms", Collections.singletonList(
                    makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                            "com.google.android.gms")));
            FakeApp bidGmsApp = new FakeApp("com.google.android.gms", strictPm, bidDir);
            bidGmsApp.requireLocalBinderOnBind = true;
            RecordingAuthenticator bidAuth = new RecordingAuthenticator();
            final AtomicInteger bidAddCalls = new AtomicInteger(0);
            bidAuth.onAddAccountHook = bidAddCalls::incrementAndGet;
            bidAuth.gmsAppRef = bidGmsApp;
            bidAuth.gmsProcRef = "com.google.android.gms";
            bidGmsApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.GoogleAuth"), bidAuth);

            FakeTransport bidTr = new FakeTransport();
            AccountManagerAdapter bidGmsAdapter = new AccountManagerAdapter(bidTr);
            Application prevApp = ActivityThread.THREAD_APP.get();
            String prevPkg = ActivityThread.THREAD_PKG.get();
            String prevProc = ActivityThread.THREAD_PROC.get();
            Integer prevUid = android.os.Process.THREAD_UID.get();
            Integer prevBUid = Binder.THREAD_CALLING_UID.get();
            Integer prevBPid = Binder.THREAD_CALLING_PID.get();
            try {
                ActivityThread.THREAD_APP.set(bidGmsApp);
                ActivityThread.THREAD_PKG.set("com.google.android.gms");
                ActivityThread.THREAD_PROC.set("com.google.android.gms");
                android.os.Process.THREAD_UID.set(10050);
                Binder.THREAD_CALLING_UID.set(10050);
                Binder.THREAD_CALLING_PID.set(android.os.Process.myPid());
                bidGmsAdapter.publishD2AccountEndpointIfOwner();
                Account bidAcct = new Account("sigpeer@gmail.com", "com.google");
                bidGmsAdapter.addAccountExplicitly(bidAcct, "pw", null, "com.google.android.gms");
                D2HandleTransport.EndpointFactory<IBinder> gmsFac = bidTr.endpoints.values().iterator().next();
                D2HandleTransport.Endpoint<IBinder> ep = gmsFac.open(
                        new D2ServiceRouter.App("com.google.android.youtube", 10100),
                        new D2ServiceRouter.Peer(10100, 9100),
                        "account:com.google.android.gms");
                IAccountManager peerStub = (IAccountManager) ep.handle();
                // Simulate D2BinderSession.java:311 installing peer's Binder UID (10100) and PID (9100)!
                Binder.THREAD_CALLING_UID.set(10100);
                Binder.THREAD_CALLING_PID.set(9100);
                CapturingResponseWithLatch bidResp = new CapturingResponseWithLatch();
                peerStub.addAccount(bidResp, "com.google", "oauth2", null, false, null);
                int uidAfter = Binder.getCallingUid();
                int pidAfter = Binder.getCallingPid();
                boolean bidGot = bidResp.await();
                check("M1-discover-clears-binder-identity-during-d2-peer-call",
                        !sawForeignBinderInPm.get() && !bidGmsApp.sawForeignBinderOnBind.get()
                                && bidGot && bidResp.errorCode == -1
                                && bidAddCalls.get() == 1,
                        "foreignPm=" + sawForeignBinderInPm.get()
                                + " foreignBind=" + bidGmsApp.sawForeignBinderOnBind.get()
                                + " got=" + bidGot
                                + " err=" + bidResp.errorCode + "/" + bidResp.errorMessage
                                + " authCalls=" + bidAddCalls.get());
                check("M1-discover-restores-binder-identity-after-peer-call",
                        uidAfter == 10100 && pidAfter == 9100,
                        "uidAfter=" + uidAfter + " pidAfter=" + pidAfter);
                Binder.THREAD_CALLING_UID.set(10100);
                Binder.THREAD_CALLING_PID.set(9100);

                // R21+R25 M8 (Codex-A2): Under D2 ON, UID-level signatureMatch(uid,uid) clears/restores Binder ID
                // (exercised by getAccountsAsUser -> typesManagedByCaller), while getAuthToken requires package-exact
                // packageSignatureMatch(pkg,pkg) so a UID-only match without package match is DENIED!
                strictPm.uidSigPairs.clear();
                strictPm.sigPairs.clear();
                strictPm.linkUidSig(10050, 10100);
                // Exercises signatureMatch(10050, 10100) under peer Binder ID (10100/9100):
                peerStub.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
                CapturingResponseWithLatch uidSigTokResp = new CapturingResponseWithLatch();
                Bundle tokOpts1 = new Bundle();
                tokOpts1.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
                peerStub.getAuthToken(uidSigTokResp, bidAcct, "oauth2:uid-sig", false, false, tokOpts1);
                boolean uidSigGot = uidSigTokResp.await();
                check("M8-peer-signatureMatch-clears-binder-identity",
                        !sawForeignBinderInPm.get()
                                && uidSigGot && uidSigTokResp.errorCode == AccountLogic.ERROR_CODE_CANCELED
                                && Binder.getCallingUid() == 10100 && Binder.getCallingPid() == 9100,
                        "foreignPm=" + sawForeignBinderInPm.get()
                                + " got=" + uidSigGot + " err=" + uidSigTokResp.errorCode
                                + " uid=" + Binder.getCallingUid() + " pid=" + Binder.getCallingPid());

                strictPm.uidSigPairs.clear();
                strictPm.sigPairs.clear();
                strictPm.linkPkgSig("com.google.android.gms", "com.google.android.youtube");
                CapturingResponseWithLatch pkgSigTokResp = new CapturingResponseWithLatch();
                Bundle tokOpts2 = new Bundle();
                tokOpts2.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
                peerStub.getAuthToken(pkgSigTokResp, bidAcct, "oauth2:pkg-sig", false, false, tokOpts2);
                boolean pkgSigGot = pkgSigTokResp.await();
                check("M8-peer-packageSignatureMatch-clears-binder-identity",
                        pkgSigGot && pkgSigTokResp.errorCode == -1
                                && pkgSigTokResp.result != null
                                && "tok-1".equals(pkgSigTokResp.result.getString(AccountManager.KEY_AUTHTOKEN))
                                && Binder.getCallingUid() == 10100 && Binder.getCallingPid() == 9100,
                        "got=" + pkgSigGot + " err=" + pkgSigTokResp.errorCode
                                + " uid=" + Binder.getCallingUid() + " pid=" + Binder.getCallingPid());

                // R22 M8 (Codex #1): Transient empty 1st live authenticator discovery MUST NOT let a foreign
                // unauthorized peer bypass the D2 custom-token visibility gate when the 2nd discovery succeeds!
                strictPm.addPkg("com.thirdparty.app", 10200, 34);
                D2HandleTransport.Endpoint<IBinder> untrustedEp = gmsFac.open(
                        new D2ServiceRouter.App("com.thirdparty.app", 10200),
                        new D2ServiceRouter.Peer(10200, 9200),
                        "account:com.google.android.gms");
                IAccountManager untrustedStub = (IAccountManager) untrustedEp.handle();
                Binder.THREAD_CALLING_UID.set(10200);
                Binder.THREAD_CALLING_PID.set(9200);
                int beforeToctouAuthCalls = bidAuth.getAuthTokenCalls.get();
                strictGmsQuerySeq.set(0);
                strictGmsEmptyBefore.set(1); // 1st discovery returns empty; 2nd+ returns GMS customTokens=true!
                strictGmsEmptyAfter.set(Integer.MAX_VALUE);
                CapturingResponseWithLatch toctouResp = new CapturingResponseWithLatch();
                Bundle toctouOpts = new Bundle();
                toctouOpts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.thirdparty.app");
                untrustedStub.getAuthToken(toctouResp, bidAcct, "oauth2:toctou-bypass", false, false, toctouOpts);
                boolean toctouGot = toctouResp.await();
                strictGmsEmptyBefore.set(0);
                check("M8-transient-empty-discovery-cannot-bypass-custom-token-visibility",
                        toctouGot && toctouResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                                && "bind failure".equals(toctouResp.errorMessage)
                                && bidAuth.getAuthTokenCalls.get() == beforeToctouAuthCalls,
                        "got=" + toctouGot + " err=" + toctouResp.errorCode + "/" + toctouResp.errorMessage
                                + " calls=" + (bidAuth.getAuthTokenCalls.get() - beforeToctouAuthCalls));

                // R22 M8: getAuthToken under D2 ON binds using the exact Authenticator snapshot from the initial check
                // (never rediscovering a different or transiently empty authenticator in Session.bind()).
                Binder.THREAD_CALLING_UID.set(10100);
                Binder.THREAD_CALLING_PID.set(9100);
                strictPm.linkUidSig(10050, 10100);
                strictGmsQuerySeq.set(0);
                strictGmsEmptyBefore.set(0);
                strictGmsEmptyAfter.set(2); // query 1 (auth) + query 2 (ownerIdentityKey) succeed; 3+ empty!
                CapturingResponseWithLatch snapResp = new CapturingResponseWithLatch();
                Bundle snapOpts = new Bundle();
                snapOpts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
                peerStub.getAuthToken(snapResp, bidAcct, "oauth2:consistent-snap", false, false, snapOpts);
                boolean snapGot = snapResp.await();
                strictGmsEmptyAfter.set(Integer.MAX_VALUE);
                check("M8-getAuthToken-d2-binds-consistent-auth-snapshot",
                        snapGot && snapResp.errorCode == -1
                                && snapResp.result != null
                                && "tok-1".equals(snapResp.result.getString(AccountManager.KEY_AUTHTOKEN)),
                        "got=" + snapGot + " err=" + snapResp.errorCode + "/" + snapResp.errorMessage);

                // R23 M8 (Codex #1): A same-signer different-UID peer with EXPLICIT VISIBILITY_NOT_VISIBLE
                // MUST be denied custom tokens (both cached and fresh) by the D2 visibility gate!
                Binder.THREAD_CALLING_UID.set(10050);
                Binder.THREAD_CALLING_PID.set(android.os.Process.myPid());
                boolean hidYt = bidGmsAdapter.setAccountVisibility(
                        bidAcct, "com.google.android.youtube", AccountLogic.VISIBILITY_NOT_VISIBLE);
                Binder.THREAD_CALLING_UID.set(10100);
                Binder.THREAD_CALLING_PID.set(9100);
                int beforeHidCalls = bidAuth.getAuthTokenCalls.get();
                CapturingResponseWithLatch hidTokResp = new CapturingResponseWithLatch();
                Bundle hidTokOpts = new Bundle();
                hidTokOpts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
                // Request the ALREADY-CACHED token type "oauth2:pkg-sig" AND verify it is denied before cache!
                peerStub.getAuthToken(hidTokResp, bidAcct, "oauth2:pkg-sig", false, false, hidTokOpts);
                boolean hidGot = hidTokResp.await();
                check("M8-same-signer-peer-explicit-not-visible-denied-custom-token",
                        hidYt && hidGot && hidTokResp.errorCode == AccountLogic.ERROR_CODE_CANCELED
                                && bidAuth.getAuthTokenCalls.get() == beforeHidCalls,
                        "hid=" + hidYt + " got=" + hidGot + " err=" + hidTokResp.errorCode
                                + "/" + hidTokResp.errorMessage
                                + " calls=" + (bidAuth.getAuthTokenCalls.get() - beforeHidCalls));

                // R24 M8 (Codex #2): Shared-UID foreign package (GSF sharing GMS UID 10050 and Google signer) with EXPLICIT
                // VISIBILITY_NOT_VISIBLE MUST be denied custom tokens (both cache miss and cache hit)!
                strictPm.addPkg("com.google.android.gsf", 10050, 34);
                strictPm.linkPkgSig("com.google.android.gms", "com.google.android.gsf");
                GmsPackageTrust.IDENTITIES.put("com.google.android.gsf",
                        new BmsInstallationIdentity("com.google.android.gsf", 10050, 1000L, 1500L,
                                "/data/app/gsf.apk", "SIG-GOOGLE"));
                D2HandleTransport.Endpoint<IBinder> gsfEp = gmsFac.open(
                        new D2ServiceRouter.App("com.google.android.gsf", 10050),
                        new D2ServiceRouter.Peer(10050, 9300),
                        "account:com.google.android.gms");
                IAccountManager gsfStub = (IAccountManager) gsfEp.handle();
                Binder.THREAD_CALLING_UID.set(10050);
                Binder.THREAD_CALLING_PID.set(9300);
                CapturingResponseWithLatch gsfAllowResp = new CapturingResponseWithLatch();
                Bundle gsfOpts = new Bundle();
                gsfOpts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.gsf");
                // Before explicit restriction: GSF shares UID -> allowed and caches token!
                gsfStub.getAuthToken(gsfAllowResp, bidAcct, "oauth2:gsf-vis", false, false, gsfOpts);
                boolean gsfAllowGot = gsfAllowResp.await();
                // Now explicitly hide bidAcct from GSF!
                Binder.THREAD_CALLING_UID.set(10050);
                Binder.THREAD_CALLING_PID.set(android.os.Process.myPid());
                boolean hidGsf = bidGmsAdapter.setAccountVisibility(
                        bidAcct, "com.google.android.gsf", AccountLogic.VISIBILITY_NOT_VISIBLE);
                Binder.THREAD_CALLING_UID.set(10050);
                Binder.THREAD_CALLING_PID.set(9300);
                int beforeGsfHidCalls = bidAuth.getAuthTokenCalls.get();
                CapturingResponseWithLatch gsfHidResp = new CapturingResponseWithLatch();
                gsfStub.getAuthToken(gsfHidResp, bidAcct, "oauth2:gsf-vis", false, false, gsfOpts);
                boolean gsfHidGot = gsfHidResp.await();
                check("M8-shared-uid-foreign-pkg-explicit-not-visible-denied-custom-token",
                        gsfAllowGot && gsfAllowResp.errorCode == -1
                                && hidGsf && gsfHidGot
                                && gsfHidResp.errorCode == AccountLogic.ERROR_CODE_CANCELED
                                && bidAuth.getAuthTokenCalls.get() == beforeGsfHidCalls,
                        "allow=" + gsfAllowGot + "/" + gsfAllowResp.errorCode
                                + " hid=" + hidGsf + " got=" + gsfHidGot
                                + " err=" + gsfHidResp.errorCode + "/" + gsfHidResp.errorMessage
                                + " calls=" + (bidAuth.getAuthTokenCalls.get() - beforeGsfHidCalls));

                // R24 M6 (Codex #1): With D2 OFF, bindAuthenticator MUST preserve main behavior (bind own
                // authenticator even when PM metadata UID differs from Process.myUid())!
                GmsD2Feature.ENABLED = false;
                File offUidDir = Files.createDirectory(tmpRoot.resolve("m6-d2-off-bind-uid")).toFile();
                FakePm offUidPm = new FakePm();
                offUidPm.addPkg("com.google.android.gms", 10050, 34);
                offUidPm.services.put("com.google.android.gms", Collections.singletonList(
                        makeAuthResolve("com.google.android.gms", 10051, "com.gms.OffAuth", "com.google", false,
                                "com.google.android.gms")));
                FakeApp offUidApp = new FakeApp("com.google.android.gms", offUidPm, offUidDir);
                RecordingAuthenticator offUidAuth = new RecordingAuthenticator();
                final AtomicInteger offUidAddCalls = new AtomicInteger(0);
                offUidAuth.onAddAccountHook = offUidAddCalls::incrementAndGet;
                offUidAuth.gmsAppRef = offUidApp;
                offUidAuth.gmsProcRef = "com.google.android.gms";
                offUidApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.OffAuth"), offUidAuth);
                ActivityThread.THREAD_APP.set(offUidApp);
                ActivityThread.THREAD_PKG.set("com.google.android.gms");
                ActivityThread.THREAD_PROC.set("com.google.android.gms");
                android.os.Process.THREAD_UID.set(10050);
                Binder.THREAD_CALLING_UID.set(10050);
                Binder.THREAD_CALLING_PID.set(android.os.Process.myPid());
                AccountManagerAdapter offUidAdapter = new AccountManagerAdapter(new FakeTransport());
                CapturingResponseWithLatch offUidResp = new CapturingResponseWithLatch();
                offUidAdapter.addAccount(offUidResp, "com.google", "oauth2", null, false, null);
                boolean offUidGot = offUidResp.await();
                GmsD2Feature.ENABLED = true;
                check("M6-d2-off-bindAuthenticator-matches-main-uid-mismatch",
                        offUidGot && offUidResp.errorCode == -1 && offUidAddCalls.get() == 1,
                        "got=" + offUidGot + " err=" + offUidResp.errorCode + "/" + offUidResp.errorMessage
                                + " calls=" + offUidAddCalls.get());

                // Also verify a non-GMS server serving a D2 peer call NEVER queries foreign GMS under cleared identity!
                File nonGmsDir = Files.createDirectory(tmpRoot.resolve("m1-peer-non-gms")).toFile();
                strictPm.addPkg("com.example.otherauth", 10250, 34);
                strictPm.services.put("com.example.otherauth", Collections.singletonList(
                        makeAuthResolve("com.example.otherauth", 10250, "com.example.OtherAuth", "com.other", false,
                                "com.example.otherauth")));
                FakeApp nonGmsApp = new FakeApp("com.example.otherauth", strictPm, nonGmsDir);
                ActivityThread.THREAD_APP.set(nonGmsApp);
                ActivityThread.THREAD_PKG.set("com.example.otherauth");
                ActivityThread.THREAD_PROC.set("com.example.otherauth");
                android.os.Process.THREAD_UID.set(10250);
                Binder.THREAD_CALLING_UID.set(10250);
                Binder.THREAD_CALLING_PID.set(android.os.Process.myPid());
                FakeTransport nonGmsTr = new FakeTransport();
                AccountManagerAdapter nonGmsAdapter = new AccountManagerAdapter(nonGmsTr);
                nonGmsAdapter.publishD2AccountEndpointIfOwner();
                D2HandleTransport.EndpointFactory<IBinder> nonGmsFac = nonGmsTr.endpoints.values().iterator().next();
                D2HandleTransport.Endpoint<IBinder> nonGmsEp = nonGmsFac.open(
                        new D2ServiceRouter.App("com.google.android.youtube", 10100),
                        new D2ServiceRouter.Peer(10100, 9100),
                        "account:com.example.otherauth");
                Binder.THREAD_CALLING_UID.set(10100);
                Binder.THREAD_CALLING_PID.set(9100);
                sawForeignGmsQueryInPeer.set(false);
                ((IAccountManager) nonGmsEp.handle()).getAccountsAsUser("com.other", 0, "com.google.android.youtube");
                check("M1-discover-serving-peer-never-queries-foreign-gms",
                        !sawForeignGmsQueryInPeer.get(),
                        "sawForeignGmsQueryInPeer=" + sawForeignGmsQueryInPeer.get());
            } finally {
                if (prevApp == null) ActivityThread.THREAD_APP.remove(); else ActivityThread.THREAD_APP.set(prevApp);
                if (prevPkg == null) ActivityThread.THREAD_PKG.remove(); else ActivityThread.THREAD_PKG.set(prevPkg);
                if (prevProc == null) ActivityThread.THREAD_PROC.remove(); else ActivityThread.THREAD_PROC.set(prevProc);
                if (prevUid == null) android.os.Process.THREAD_UID.remove(); else android.os.Process.THREAD_UID.set(prevUid);
                if (prevBUid == null) Binder.THREAD_CALLING_UID.remove(); else Binder.THREAD_CALLING_UID.set(prevBUid);
                if (prevBPid == null) Binder.THREAD_CALLING_PID.remove(); else Binder.THREAD_CALLING_PID.set(prevBPid);
            }
        }
    }

    private static void testM5_M6_M7_ClientBindingsForwardingAndCallerKeys(Path tmpRoot) throws Exception {
        setupIdentities(3000L, 3000L);
        FakePm pm = new FakePm();
        pm.addPkg("com.google.android.gms", 10050, 34);
        pm.addPkg("com.google.android.gms.authpkg", 10052, 34);
        pm.addPkg("com.google.android.gms.thirdpkg", 10053, 34);
        pm.addPkg("com.google.android.gms.deadpkg", 10054, 34);
        pm.addPkg("com.google.android.youtube", 10100, 34);
        pm.linkPkgSig("com.google.android.gms", "com.google.android.youtube");
        pm.linkUidSig(10050, 10100);
        pm.linkPkgSig("com.google.android.gms.authpkg", "com.google.android.youtube");
        pm.linkUidSig(10052, 10100);
        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent")));
        pm.services.put("com.google.android.youtube", Collections.singletonList(
                makeAuthResolve("com.google.android.youtube", 10100, "com.yt.LocalAuth", "com.yt.local", false)));

        File gmsDir = Files.createDirectory(tmpRoot.resolve("m5-gms")).toFile();
        File ytDir = Files.createDirectory(tmpRoot.resolve("m5-yt")).toFile();
        FakeApp gmsApp = new FakeApp("com.google.android.gms", pm, gmsDir);
        FakeApp ytApp = new FakeApp("com.google.android.youtube", pm, ytDir);
        RecordingAuthenticator gmsAuth = new RecordingAuthenticator();
        gmsAuth.gmsAppRef = gmsApp;
        gmsAuth.gmsProcRef = "com.google.android.gms";
        gmsApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.GoogleAuth"), gmsAuth);

        // R17 M2/M5 (Codex #1): Real GMS manifest declares ServiceInfo.processName="com.google.android.gms.persistent",
        // while AppSchedulerBridge / D2RemoteServiceBindings.processNameForBind hosts GMS in "com.google.android.gms"!
        // D2ServiceRouter.hostProcess collapses GMS suffixed services to "com.google.android.gms":
        //   - a wrong GMS process ("com.google.android.gms.persistent") MUST NOT publish under D2 ON;
        //   - the real GMS host process ("com.google.android.gms") MUST publish and serve clients over D2!
        GmsD2Feature.ENABLED = true;
        ActivityThread.CURRENT_APP = gmsApp;
        ActivityThread.CURRENT_PKG = "com.google.android.gms";
        ActivityThread.CURRENT_PROC = "com.google.android.gms.persistent";
        android.os.Process.MY_UID = 10050;
        Binder.CALLING_UID = 10050;

        FakeTransport tr = new FakeTransport();
        new AccountManagerAdapter(tr).publishD2AccountEndpointIfOwner();
        check("M2-wrong-gms-process-no-publish", tr.registerCalls.get() == 0, "calls=" + tr.registerCalls.get());

        ActivityThread.CURRENT_PROC = "com.google.android.gms";
        AccountManagerAdapter gms = new AccountManagerAdapter(tr);
        gms.publishD2AccountEndpointIfOwner();
        final String gmsPersistAddr = "10050|com.google.android.gms|account:com.google.android.gms";
        check("M2-suffixed-gms-process-published", tr.endpoints.containsKey(gmsPersistAddr), "keys=" + tr.endpoints.keySet());
        Account gAcct = new Account("alice@gmail.com", "com.google");
        check("M6-gms-add-account", gms.addAccountExplicitly(gAcct, "secret", null, "com.google.android.gms"), "add failed");

        // Wrap endpoint factory so every client call switches simulated process context to GMS main host!
        D2HandleTransport.EndpointFactory<IBinder> rawFactory = tr.endpoints.get(gmsPersistAddr);
        AtomicReference<ContextSwitchingStub> lastServerStub = new AtomicReference<>();
        tr.endpoints.put(gmsPersistAddr, (caller, peer, action) -> {
            // Switch to GMS context on this thread only for admission
            Application prevA = ActivityThread.THREAD_APP.get();
            Integer prevU = android.os.Process.THREAD_UID.get();
            ActivityThread.THREAD_APP.set(gmsApp);
            android.os.Process.THREAD_UID.set(10050);
            try {
                D2HandleTransport.Endpoint<IBinder> ep = rawFactory.open(caller, peer, action);
                ContextSwitchingStub sw = new ContextSwitchingStub(IAccountManager.Stub.asInterface(ep.handle()),
                        gmsApp, 10050, "com.google.android.gms", "com.google.android.gms");
                lastServerStub.set(sw);
                return new D2HandleTransport.Endpoint<IBinder>() {
                    @Override public IBinder handle() { return sw; }
                    @Override public void close() { ep.close(); }
                };
            } finally {
                if (prevA == null) ActivityThread.THREAD_APP.remove(); else ActivityThread.THREAD_APP.set(prevA);
                if (prevU == null) android.os.Process.THREAD_UID.remove(); else android.os.Process.THREAD_UID.set(prevU);
            }
        });

        // Switch to YouTube client process
        ActivityThread.CURRENT_APP = ytApp;
        ActivityThread.CURRENT_PKG = "com.google.android.youtube";
        ActivityThread.CURRENT_PROC = "com.google.android.youtube";
        android.os.Process.MY_UID = 10100;
        Binder.CALLING_UID = 10100;

        AccountManagerAdapter yt = new AccountManagerAdapter(tr);
        Account ytLocalAcct = new Account("local@yt", "com.yt.local");
        check("M6-yt-add-local", yt.addAccountExplicitly(ytLocalAcct, null, null, "com.google.android.youtube"), "yt local add failed");

        // M5: Concurrent openRemoteAccountManager (2 threads enter transport.open simultaneously via latches)
        // + loser close() throws IllegalStateException once -> pendingCloses = 1 -> next call retries & drains to 0!
        CountDownLatch entered = new CountDownLatch(2);
        CountDownLatch release = new CountDownLatch(1);
        tr.failNextLoserCloseOnce = 1;
        tr.onOpenHook = () -> {
            entered.countDown();
            try { release.await(5, TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
        };
        ExecutorService pool = Executors.newFixedThreadPool(2);
        Future<Account[]> f1 = pool.submit(() -> yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube"));
        Future<Account[]> f2 = pool.submit(() -> yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube"));
        boolean bothInOpen = entered.await(5, TimeUnit.SECONDS);
        release.countDown();
        Account[] r1 = f1.get(5, TimeUnit.SECONDS);
        Account[] r2 = f2.get(5, TimeUnit.SECONDS);
        pool.shutdownNow();
        tr.onOpenHook = null;
        tr.failNextLoserCloseOnce = 0;

        check("M5-lock-free-concurrent-open", bothInOpen, "second thread blocked on lock during open()");
        check("M5-both-succeeded", r1.length == 1 && r2.length == 1, "r1=" + r1.length + " r2=" + r2.length);
        check("M5-single-winner-cached", yt.cachedBindingCountForTest() == 1, "cached=" + yt.cachedBindingCountForTest());
        check("M5-loser-close-throw-pending", yt.pendingCloseCountForTest() == 1, "pending=" + yt.pendingCloseCountForTest());

        // Next call drains pendingCloses and retries close() -> succeeds!
        Account[] r3 = yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-pending-close-retried-and-drained", r3.length == 1 && yt.pendingCloseCountForTest() == 0,
                "pending=" + yt.pendingCloseCountForTest());

        // M6: getAccountsAsUser(null) merges local + remote AND filters out spoofed foreign type from remote!
        ContextSwitchingStub.OVERRIDE_ACCOUNTS = new Account[] { gAcct, new Account("evil@yt", "com.yt.local") };
        Account[] merged = yt.getAccountsAsUser(null, 0, "com.google.android.youtube");
        ContextSwitchingStub.OVERRIDE_ACCOUNTS = null;
        boolean hasLocal = false, hasGoogle = false, hasEvil = false;
        for (Account a : merged) {
            if ("local@yt".equals(a.name)) hasLocal = true;
            if ("alice@gmail.com".equals(a.name)) hasGoogle = true;
            if ("evil@yt".equals(a.name)) hasEvil = true;
        }
        check("M6-merged-anti-spoof", hasLocal && hasGoogle && !hasEvil, Arrays.toString(merged));

        // M6: getAccountsByTypeForPackage (specific type, null, AND mismatched packageName returns Account[0] without throwing!)
        Account[] byType = yt.getAccountsByTypeForPackage("com.google", "com.google.android.youtube", "com.google.android.youtube");
        check("M6-byTypeForPkg-google", byType.length == 1 && "alice@gmail.com".equals(byType[0].name), Arrays.toString(byType));
        Account[] byNull = yt.getAccountsByTypeForPackage(null, "com.google.android.youtube", "com.google.android.youtube");
        check("M6-byTypeForPkg-null-merged", byNull.length == 2, Arrays.toString(byNull));
        Account[] byOtherPkg = yt.getAccountsByTypeForPackage("com.google", "com.thirdparty.app", "com.google.android.youtube");
        check("M6-byTypeForPkg-other-pkg-empty-no-throw", byOtherPkg.length == 0, "len=" + byOtherPkg.length);

        // M6: opPackageName mismatch rejected locally BEFORE remote call!
        int opensBeforeBadOp = tr.openCalls.get();
        checkThrows("M6-opPkg-mismatch-rejected-locally", SecurityException.class,
                () -> yt.getAccountsAsUser("com.google", 0, "com.thirdparty.app"));
        check("M6-opPkg-mismatch-no-remote-open", tr.openCalls.get() == opensBeforeBadOp, "opens=" + tr.openCalls.get());

        // M6: getAuthenticatorTypes(0) merges local + remote via D2
        AuthenticatorDescription[] authTypes = yt.getAuthenticatorTypes(0);
        boolean sawLocalType = false, sawGoogleType = false;
        for (AuthenticatorDescription d : authTypes) {
            if ("com.yt.local".equals(d.type)) sawLocalType = true;
            if ("com.google".equals(d.type)) sawGoogleType = true;
        }
        check("M6-getAuthenticatorTypes-merged", sawLocalType && sawGoogleType, "len=" + authTypes.length);

        // M6: Non-forwarded method on foreign authenticator type NEVER calls local bindService for foreign UID!
        int ytBindsBeforeForeign = ytApp.localBinds.get();
        CapturingResponseWithLatch remResp = new CapturingResponseWithLatch();
        yt.removeAccountAsUser(remResp, gAcct, false, 0);
        check("M6-bindAuthenticator-refuses-foreign-uid", remResp.await()
                && remResp.errorCode != -1
                && ytApp.localBinds.get() == ytBindsBeforeForeign,
                "binds=" + ytApp.localBinds.get() + " err=" + remResp.errorCode);

        // M6: hasFeatures / getAccountByTypeAndFeatures / getAccountsByFeatures
        CapturingResponseWithLatch hf = new CapturingResponseWithLatch();
        yt.hasFeatures(hf, gAcct, new String[]{"f1"}, 0, "com.google.android.youtube");
        check("M6-hasFeatures", hf.await() && hf.result != null && hf.result.getBoolean(AccountManager.KEY_BOOLEAN_RESULT, false), "err=" + hf.errorCode);

        CapturingResponseWithLatch gbf = new CapturingResponseWithLatch();
        yt.getAccountsByFeatures(gbf, "com.google", new String[]{"f1"}, "com.google.android.youtube");
        check("M6-getAccountsByFeatures", gbf.await() && gbf.result != null, "err=" + gbf.errorCode);

        CapturingResponseWithLatch gabf = new CapturingResponseWithLatch();
        yt.getAccountByTypeAndFeatures(gabf, "com.google", new String[]{"f1"}, "com.google.android.youtube");
        check("M6-getAccountByTypeAndFeatures", gabf.await() && gabf.result != null, "err=" + gabf.errorCode);

        // M6 + M7: Spoofed KEY_CALLER_UID/PID/PACKAGE overwritten on ALL 7 session methods + caller Bundle not mutated!
        Bundle spoof = new Bundle();
        spoof.putInt(AccountManager.KEY_CALLER_UID, 0);
        spoof.putInt(AccountManager.KEY_CALLER_PID, 1);
        spoof.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.gms");

        CapturingResponseWithLatch tokResp = new CapturingResponseWithLatch();
        yt.getAuthToken(tokResp, gAcct, "oauth2", false, false, spoof);
        check("M6-M7-getAuthToken",
                tokResp.await() && tokResp.result != null && "tok-1".equals(tokResp.result.getString(AccountManager.KEY_AUTHTOKEN)),
                "res=" + tokResp.result);
        Bundle lastOptTok = gmsAuth.lastOptions.get();
        check("M7-getAuthToken-overwrite", lastOptTok != null
                && lastOptTok.getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                && lastOptTok.getInt(AccountManager.KEY_CALLER_PID, -1) == 6001
                && "com.google.android.youtube".equals(lastOptTok.getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)),
                "optUid=" + (lastOptTok == null ? -1 : lastOptTok.getInt(AccountManager.KEY_CALLER_UID, -1)));
        check("M7-caller-bundle-unmutated", spoof.getInt(AccountManager.KEY_CALLER_UID, -1) == 0, "mutated!");

        // M6: invalidateAuthToken forwarded -> evicts YouTube's cached token -> next getAuthToken hits authenticator again
        int beforeCalls = gmsAuth.getAuthTokenCalls.get();
        CapturingResponseWithLatch cachedResp = new CapturingResponseWithLatch();
        yt.getAuthToken(cachedResp, gAcct, "oauth2", false, false, spoof);
        check("M6-token-cache-hit", cachedResp.await() && gmsAuth.getAuthTokenCalls.get() == beforeCalls, "calls=" + gmsAuth.getAuthTokenCalls.get());
        yt.invalidateAuthToken("com.google", "tok-1");
        CapturingResponseWithLatch afterInv = new CapturingResponseWithLatch();
        yt.getAuthToken(afterInv, gAcct, "oauth2", false, false, spoof);
        check("M6-invalidate-evicted", afterInv.await() && gmsAuth.getAuthTokenCalls.get() == beforeCalls + 1, "calls=" + gmsAuth.getAuthTokenCalls.get());

        // M6 + M7: addAccount, addAccountAsUser, updateCredentials, confirmCredentialsAsUser, startAddAccountSession, finishSessionAsUser
        CapturingResponseWithLatch add1 = new CapturingResponseWithLatch();
        yt.addAccount(add1, "com.google", "oauth2", null, false, spoof);
        check("M6-M7-addAccount", add1.await() && add1.result != null
                && gmsAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                && "com.google.android.youtube".equals(gmsAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)), "err=" + add1.errorCode);

        CapturingResponseWithLatch add2 = new CapturingResponseWithLatch();
        yt.addAccountAsUser(add2, "com.google", "oauth2", null, false, spoof, 0);
        check("M6-M7-addAccountAsUser", add2.await() && add2.result != null
                && gmsAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100, "err=" + add2.errorCode);

        CapturingResponseWithLatch upd = new CapturingResponseWithLatch();
        yt.updateCredentials(upd, gAcct, "oauth2", false, spoof);
        check("M6-M7-updateCredentials", upd.await() && upd.result != null
                && "updateCredentials".equals(gmsAuth.lastOp.get())
                && gmsAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                && "com.google.android.youtube".equals(gmsAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)),
                "op=" + gmsAuth.lastOp.get() + " err=" + upd.errorCode);

        CapturingResponseWithLatch conf = new CapturingResponseWithLatch();
        yt.confirmCredentialsAsUser(conf, gAcct, spoof, false, 0);
        check("M6-M7-confirmCredentialsAsUser", conf.await() && conf.result != null
                && "confirmCredentials".equals(gmsAuth.lastOp.get())
                && gmsAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                && "com.google.android.youtube".equals(gmsAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)),
                "op=" + gmsAuth.lastOp.get() + " err=" + conf.errorCode);

        CapturingResponseWithLatch sess = new CapturingResponseWithLatch();
        yt.startAddAccountSession(sess, "com.google", "oauth2", null, false, spoof);
        check("M6-M7-startAddAccountSession", sess.await() && sess.result != null
                && sess.result.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE) != null
                && gmsAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100, "err=" + sess.errorCode);

        // finishSessionAsUser: sessionBundle was sealed by GMS's key -> yt cannot decrypt -> forwards to GMS -> GMS decrypts & overwrites caller keys & type!
        Bundle sealed = sess.result != null ? sess.result.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE) : null;
        if (sealed == null || sealed.size() == 0) {
            sealed = new Bundle();
            sealed.putByteArray("cipher", new byte[] { 1 });
        }
        Bundle spoofAppInfo = new Bundle();
        spoofAppInfo.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.evil");
        spoofAppInfo.putInt(AccountManager.KEY_CALLER_UID, 0);
        spoofAppInfo.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.gms");
        CapturingResponseWithLatch fin = new CapturingResponseWithLatch();
        yt.finishSessionAsUser(fin, sealed, false, spoofAppInfo, 0);
        check("M6-M7-finishSessionAsUser", fin.await() && fin.result != null
                && "finishSession".equals(gmsAuth.lastOp.get())
                && "com.google".equals(gmsAuth.lastOptions.get().getString(AccountManager.KEY_ACCOUNT_TYPE))
                && gmsAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                && "com.google.android.youtube".equals(gmsAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)),
                "op=" + gmsAuth.lastOp.get() + " err=" + fin.errorCode);

        // M5: owner upgrade evicts old binding and opens a new one
        int opensBeforeUpgrade = tr.openCalls.get();
        setupIdentities(4000L, 3000L);
        Account[] afterUpg = yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-owner-upgrade-reopens-and-evicts", afterUpg.length == 1
                && tr.openCalls.get() == opensBeforeUpgrade + 1
                && yt.cachedBindingCountForTest() == 1, "opens=" + tr.openCalls.get());
        final ContextSwitchingStub ytActiveStub = lastServerStub.get();

        // M5: deterministic race where older-gen open finishes line-698 check just as distinct SAME-TIMESTAMP
        // installation B (different apkPath, identical updateTime=4000L!) publishes: A MUST NOT evict B!
        AccountManagerAdapter ytRace = new AccountManagerAdapter(tr);
        final AtomicInteger gmsLookups = new AtomicInteger(0);
        final AtomicReference<FakeBinding> newerBindingRef = new AtomicReference<>();
        GmsPackageTrust.AFTER_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms".equals(pkg) && gmsLookups.incrementAndGet() == 2) {
                // Exact window between pre-lock identity recheck and synchronized (mD2BindingsLock)!
                GmsPackageTrust.AFTER_LOOKUP_HOOK = null;
                GmsPackageTrust.IDENTITIES.put("com.google.android.gms",
                        new BmsInstallationIdentity("com.google.android.gms", 10050, 1000L, 4000L,
                                "/data/app/gms-v2.apk", "SIG-GOOGLE"));
                Account[] newerRes = ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
                if (newerRes.length == 1 && !tr.allBindings.isEmpty()) {
                    newerBindingRef.set(tr.allBindings.get(tr.allBindings.size() - 1));
                }
            }
        };
        Account[] staleRaceRes = ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        GmsPackageTrust.AFTER_LOOKUP_HOOK = null;
        FakeBinding newerB = newerBindingRef.get();
        check("M5-stale-gen-does-not-evict-newer",
                staleRaceRes.length == 0
                        && newerB != null && newerB.isAlive() && newerB.closeCalls.get() == 0
                        && ytRace.cachedBindingCountForTest() == 1,
                "staleLen=" + staleRaceRes.length + " newerAlive=" + (newerB != null && newerB.isAlive())
                        + " newerCloses=" + (newerB != null ? newerB.closeCalls.get() : -1));

        // M5: D2 flips OFF during open of a second owner while an existing binding is cached -> flushes old entry too!
        pm.services.put("com.google.android.gms", Arrays.asList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent"),
                makeAuthResolve("com.google.android.gms.authpkg", 10052, "com.gms.SecondAuth", "com.google.second", true,
                        "com.google.android.gms.auth")));
        GmsD2Feature.ENABLED = false; // refresh authenticator cache on ytRace
        ytRace.getAuthenticatorTypes(0);
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-d2-off-setup-cached-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        final String gmsAuthAddr = "10052|com.google.android.gms.auth|account:com.google.android.gms.authpkg";
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        tr.onOpenHook = () -> GmsD2Feature.ENABLED = false;
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        tr.onOpenHook = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-d2-off-during-open-flushes-old", ytRace.cachedBindingCountForTest() == 0,
                "cached=" + ytRace.cachedBindingCountForTest());

        // M5: Failed mid-open OFF transition (transport.open throws IOException after D2 flips OFF) STILL flushes old cached bindings!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-d2-off-ioerr-setup-cached-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        tr.onOpenHook = () -> { GmsD2Feature.ENABLED = false; tr.failOpen = true; };
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        tr.onOpenHook = null;
        tr.failOpen = false;
        check("M5-d2-off-open-ioerr-flushes-old", ytRace.cachedBindingCountForTest() == 0,
                "cached=" + ytRace.cachedBindingCountForTest());

        // R5 M5: OFF transition + changed identity DURING post-open BMS lookup flushes ALL cached bindings (including process A)!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-d2-off-postopen-setup-cached-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        final AtomicBoolean armPostOpenFlip = new AtomicBoolean(false);
        tr.onOpenHook = () -> armPostOpenFlip.set(true);
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && armPostOpenFlip.compareAndSet(true, false)) {
                GmsD2Feature.ENABLED = false;
                GmsPackageTrust.IDENTITIES.put("com.google.android.gms.authpkg",
                        new BmsInstallationIdentity("com.google.android.gms.authpkg", 10052, 1000L, 9999L, "/data/app/gms-auth.apk", "SIG-GOOGLE"));
            }
        };
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        tr.onOpenHook = null;
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-d2-off-postopen-recheck-flushes-old", ytRace.cachedBindingCountForTest() == 0,
                "cached=" + ytRace.cachedBindingCountForTest());

        // R6 M5: D2 flips OFF during FINAL BMS recheck (after lock publish) while BMS still returns SAME identity -> flushes ALL bindings!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-d2-off-final-setup-cached-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        final AtomicInteger postOpenLookups = new AtomicInteger(0);
        final AtomicBoolean armFinalFlip = new AtomicBoolean(false);
        tr.onOpenHook = () -> { postOpenLookups.set(0); armFinalFlip.set(true); };
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            // 1st post-open lookup is line 810 (keep ON); 2nd post-open lookup is line 865 after lock publish (flip OFF, SAME identity!)
            if ("com.google.android.gms.authpkg".equals(pkg) && armFinalFlip.get() && postOpenLookups.incrementAndGet() == 2) {
                armFinalFlip.set(false);
                GmsD2Feature.ENABLED = false;
            }
        };
        Account[] finalFlipRes = ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        tr.onOpenHook = null;
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-final-recheck-off-same-id-flushes-all",
                finalFlipRes.length == 0 && ytRace.cachedBindingCountForTest() == 0,
                "len=" + finalFlipRes.length + " cached=" + ytRace.cachedBindingCountForTest());

        // R10 M5 (Codex A3): Warm binding A + open cold binding B whose final BMS lookup returns changed identity
        // AND flips D2 OFF AND B's close() throws AssertionError -> A MUST STILL be flushed and closed!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-final-close-err-setup-cached-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        final AtomicInteger finalErrLookups = new AtomicInteger(0);
        final AtomicBoolean armFinalErr = new AtomicBoolean(false);
        tr.onOpenHook = () -> { finalErrLookups.set(0); armFinalErr.set(true); };
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && armFinalErr.get() && finalErrLookups.incrementAndGet() == 2) {
                armFinalErr.set(false);
                // Make newly opened binding B throw AssertionError on close(), change BMS identity, AND flip D2 OFF!
                tr.allBindings.get(tr.allBindings.size() - 1).failCloseWithErrorOnce.set(true);
                GmsPackageTrust.IDENTITIES.put("com.google.android.gms.authpkg",
                        new BmsInstallationIdentity("com.google.android.gms.authpkg", 10052, 1000L, 99999L, "/data/app/gms-auth.apk", "SIG-GOOGLE"));
                GmsD2Feature.ENABLED = false;
            }
        };
        boolean sawFinalCloseErr = false;
        try {
            ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        } catch (AssertionError expected) {
            sawFinalCloseErr = true;
        }
        tr.onOpenHook = null;
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-final-bms-close-error-off-flushes-other-bindings",
                sawFinalCloseErr && ytRace.cachedBindingCountForTest() == 0,
                "errThrown=" + sawFinalCloseErr + " cached=" + ytRace.cachedBindingCountForTest());

        // R12 M5 (Codex #1a): Warm binding A + cold open for B flips D2 OFF and throws AssertionError in transport.open ->
        // A MUST STILL be flushed and closed!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-open-err-setup-cached-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        tr.onOpenHook = () -> {
            GmsD2Feature.ENABLED = false;
            throw new AssertionError("injected open AssertionError");
        };
        boolean sawOpenErr = false;
        try {
            ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        } catch (AssertionError expected) {
            sawOpenErr = true;
        }
        tr.onOpenHook = null;
        check("M5-open-error-d2-off-flushes-other-bindings",
                sawOpenErr && ytRace.cachedBindingCountForTest() == 0,
                "errThrown=" + sawOpenErr + " cached=" + ytRace.cachedBindingCountForTest());

        // R12 M5 (Codex #1b): Warm binding A + cold open for B where B's final isAlive() probe flips D2 OFF and returns true ->
        // openRemoteEntry MUST return null and flush BOTH A and B!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        final AtomicInteger bAliveCalls = new AtomicInteger(0);
        tr.onOpenHook = () -> {
            // Newly opened B will be at tail of tr.allBindings AFTER transport.open returns; hook via AFTER_LOOKUP_HOOK on 2nd BMS lookup.
        };
        final AtomicInteger isAliveArmLookups = new AtomicInteger(0);
        final AtomicBoolean armIsAliveFlip = new AtomicBoolean(false);
        tr.onOpenHook = () -> { isAliveArmLookups.set(0); armIsAliveFlip.set(true); };
        GmsPackageTrust.AFTER_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && armIsAliveFlip.get() && isAliveArmLookups.incrementAndGet() == 2) {
                armIsAliveFlip.set(false);
                FakeBinding b = tr.allBindings.get(tr.allBindings.size() - 1);
                b.onIsAliveHook = () -> {
                    bAliveCalls.incrementAndGet();
                    GmsD2Feature.ENABLED = false;
                };
            }
        };
        Account[] finalAliveFlipRes = ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        tr.onOpenHook = null;
        GmsPackageTrust.AFTER_LOOKUP_HOOK = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-final-isAlive-d2-off-flushes-all",
                bAliveCalls.get() > 0 && finalAliveFlipRes.length == 0 && ytRace.cachedBindingCountForTest() == 0,
                "aliveCalls=" + bAliveCalls.get() + " len=" + finalAliveFlipRes.length + " cached=" + ytRace.cachedBindingCountForTest());

        // R7+R8 M5: Warm binding path with TWO cached bindings (process A + process B): turning D2 OFF during B's 2nd
        // warm BMS lookup while returning SAME identity flushes BOTH A and B (even if B's close() throws AssertionError)!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        check("M5-warm-off-setup-cached-2", ytRace.cachedBindingCountForTest() == 2, "cached=" + ytRace.cachedBindingCountForTest());
        final AtomicInteger warmLookups = new AtomicInteger(0);
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && warmLookups.incrementAndGet() == 2) {
                GmsD2Feature.ENABLED = false;
            }
        };
        Account[] warmFlipRes = ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        check("M5-warm-recheck-off-same-id-flushes-all",
                warmFlipRes.length == 0 && ytRace.cachedBindingCountForTest() == 0,
                "len=" + warmFlipRes.length + " cached=" + ytRace.cachedBindingCountForTest());

        // R8 M5+M6: Warm 2 bindings, make B's close() throw AssertionError when D2 flips OFF during B's 2nd BMS lookup
        // inside an async addAccount() call -> BOTH bindings flushed (cached==0) AND async caller STILL receives ERROR_CODE_REMOTE_EXCEPTION!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        FakeBinding warmErrB = tr.allBindings.get(tr.allBindings.size() - 1);
        warmErrB.failCloseWithErrorOnce.set(true);
        final AtomicInteger warmErrLookups = new AtomicInteger(0);
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && warmErrLookups.incrementAndGet() == 2) {
                GmsD2Feature.ENABLED = false;
            }
        };
        CapturingResponseWithLatch warmErrAsyncResp = new CapturingResponseWithLatch();
        boolean sawWarmCloseErr = false;
        try {
            ytRace.addAccount(warmErrAsyncResp, "com.google.second", "oauth2", null, false, spoof);
        } catch (AssertionError expected) {
            sawWarmCloseErr = true;
        }
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-warm-close-error-off-flushes-other-bindings",
                sawWarmCloseErr && ytRace.cachedBindingCountForTest() == 0,
                "errThrown=" + sawWarmCloseErr + " cached=" + ytRace.cachedBindingCountForTest());

        // R13 M5 (Codex #2): Warm 2 bindings, on B's 2nd warm BMS lookup flip D2 OFF AND throw AssertionError ->
        // BOTH bindings MUST be flushed before AssertionError escapes!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        check("M5-warm-bms-err-setup-2", ytRace.cachedBindingCountForTest() == 2, "cached=" + ytRace.cachedBindingCountForTest());
        final AtomicInteger warmBmsErrLookups = new AtomicInteger(0);
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && warmBmsErrLookups.incrementAndGet() == 2) {
                GmsD2Feature.ENABLED = false;
                throw new AssertionError("injected warm BMS AssertionError");
            }
        };
        boolean sawWarmBmsErr = false;
        try {
            ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        } catch (AssertionError expected) {
            sawWarmBmsErr = true;
        }
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-warm-bms-error-off-flushes-all",
                sawWarmBmsErr && ytRace.cachedBindingCountForTest() == 0,
                "errThrown=" + sawWarmBmsErr + " cached=" + ytRace.cachedBindingCountForTest());

        // R14 M5 (Codex #2a): Warm binding A, open B where B's FIRST BMS lookup flips D2 OFF & throws AssertionError ->
        // A MUST be flushed!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-first-bms-err-setup-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg)) {
                GmsD2Feature.ENABLED = false;
                throw new AssertionError("injected first BMS AssertionError");
            }
        };
        boolean sawFirstBmsErr = false;
        try {
            ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        } catch (AssertionError expected) {
            sawFirstBmsErr = true;
        }
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        check("M5-first-bms-error-off-flushes-all",
                sawFirstBmsErr && ytRace.cachedBindingCountForTest() == 0,
                "errThrown=" + sawFirstBmsErr + " cached=" + ytRace.cachedBindingCountForTest());

        // R14 M5 (Codex #2b): Warm binding A, open B where B fails its liveness probe (dead on arrival) AND B's
        // close() in finally flips D2 OFF -> A MUST STILL be flushed!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-finally-close-off-setup-1", ytRace.cachedBindingCountForTest() == 1, "cached=" + ytRace.cachedBindingCountForTest());
        tr.onOpenHook = null;
        final FakeTransport trFinClose = new FakeTransport();
        trFinClose.endpoints.putAll(tr.endpoints);
        final AccountManagerAdapter ytFinClose = new AccountManagerAdapter(trFinClose);
        ytFinClose.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        final AtomicBoolean killNextOpened = new AtomicBoolean(true);
        final FakeTransport trFinWrap = new FakeTransport() {
            @Override public Binding<IBinder> open(D2ServiceRouter.App c, Kind k, D2ServiceRouter.Target t, String a) throws IOException {
                FakeBinding b = (FakeBinding) trFinClose.open(c, k, t, a);
                if (killNextOpened.compareAndSet(true, false)) {
                    b.alive = false;
                    b.onCloseHook = () -> GmsD2Feature.ENABLED = false;
                }
                return b;
            }
        };
        // Warm A in ytFinWrap first (with killNextOpened=false), then enable killNextOpened for B!
        killNextOpened.set(false);
        AccountManagerAdapter ytFin2 = new AccountManagerAdapter(trFinWrap);
        ytFin2.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        killNextOpened.set(true);
        ytFin2.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        check("M5-finally-close-d2-off-flushes-all",
                !GmsD2Feature.ENABLED && ytFin2.cachedBindingCountForTest() == 0,
                "d2=" + GmsD2Feature.ENABLED + " cached=" + ytFin2.cachedBindingCountForTest());

        // R15 M5 (Codex #4): Pending-close retry flips D2 OFF and throws AssertionError -> remaining cached
        // binding B MUST still be flushed (cached==0)!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        FakeTransport trDrainErr = new FakeTransport();
        trDrainErr.endpoints.putAll(tr.endpoints);
        AccountManagerAdapter ytDrainErr = new AccountManagerAdapter(trDrainErr);
        ytDrainErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding drainA = trDrainErr.allBindings.get(trDrainErr.allBindings.size() - 1);
        ytDrainErr.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        check("M5-drain-err-setup-2", ytDrainErr.cachedBindingCountForTest() == 2,
                "cached=" + ytDrainErr.cachedBindingCountForTest());
        // Evict A with RuntimeException on first close() so A is queued in mD2PendingCloses while B stays cached.
        drainA.alive = false;
        drainA.failCloseRemaining.set(1);
        ytDrainErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        // Now A is in mD2PendingCloses and B (+ fresh A2) are cached. Arm A's retry close to flip D2 OFF + throw AssertionError!
        drainA.onCloseHook = () -> {
            GmsD2Feature.ENABLED = false;
            throw new AssertionError("injected drainPendingCloses AssertionError");
        };
        boolean sawDrainErr = false;
        try {
            ytDrainErr.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        } catch (AssertionError expected) {
            sawDrainErr = true;
        }
        drainA.onCloseHook = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-drain-pending-error-off-flushes-remaining",
                sawDrainErr && ytDrainErr.cachedBindingCountForTest() == 0,
                "sawErr=" + sawDrainErr + " cached=" + ytDrainErr.cachedBindingCountForTest());

        // R16 M5 (Codex #2): D2 flipping OFF strictly AFTER dropRemoteBinding's finally check observes ON
        // and BEFORE the next check MUST STILL flush remaining cached binding B (both stale & warm-dead branches)!
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        // (2a) Warm-dead eviction branch: A dies, dropRemoteBinding(A) runs, finally sees ON, next check sees OFF!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        FakeTransport trWarmGap = new FakeTransport();
        trWarmGap.endpoints.putAll(tr.endpoints);
        AccountManagerAdapter ytWarmGap = new AccountManagerAdapter(trWarmGap);
        ytWarmGap.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding warmGapA = trWarmGap.allBindings.get(trWarmGap.allBindings.size() - 1);
        ytWarmGap.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        check("M5-warm-gap-setup-2", ytWarmGap.cachedBindingCountForTest() == 2,
                "cached=" + ytWarmGap.cachedBindingCountForTest());
        warmGapA.alive = false;
        AtomicInteger warmGapCalls = new AtomicInteger(0);
        warmGapA.onCloseHook = () -> {
            GmsD2Feature.OVERRIDE = () -> {
                if (warmGapCalls.incrementAndGet() == 1) return true; // finally sees ON
                GmsD2Feature.ENABLED = false;
                GmsD2Feature.OVERRIDE = null;
                return false; // post-finally check sees OFF!
            };
        };
        ytWarmGap.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        GmsD2Feature.OVERRIDE = null;
        check("M5-warm-evict-post-finally-d2-off-flushes-remaining",
                !GmsD2Feature.ENABLED && ytWarmGap.cachedBindingCountForTest() == 0,
                "d2=" + GmsD2Feature.ENABLED + " cached=" + ytWarmGap.cachedBindingCountForTest());

        // (2b) Stale-identity eviction branch: A is stale (both BMS reads agree on 5000L), finally sees ON, next check sees OFF!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        FakeTransport trStaleGap = new FakeTransport();
        trStaleGap.endpoints.putAll(tr.endpoints);
        AccountManagerAdapter ytStaleGap = new AccountManagerAdapter(trStaleGap);
        ytStaleGap.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding staleGapA = trStaleGap.allBindings.get(trStaleGap.allBindings.size() - 1);
        ytStaleGap.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        check("M5-stale-gap-setup-2", ytStaleGap.cachedBindingCountForTest() == 2,
                "cached=" + ytStaleGap.cachedBindingCountForTest());
        setupIdentities(5000L, 3000L);
        AtomicInteger staleGapCalls = new AtomicInteger(0);
        staleGapA.onCloseHook = () -> {
            GmsD2Feature.OVERRIDE = () -> {
                if (staleGapCalls.incrementAndGet() == 1) return true; // finally sees ON
                GmsD2Feature.ENABLED = false;
                GmsD2Feature.OVERRIDE = null;
                return false; // post-finally check sees OFF!
            };
        };
        ytStaleGap.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        GmsD2Feature.OVERRIDE = null;
        tr.endpoints.remove(gmsAuthAddr);
        check("M5-stale-evict-post-finally-d2-off-flushes-remaining",
                !GmsD2Feature.ENABLED && ytStaleGap.cachedBindingCountForTest() == 0,
                "d2=" + GmsD2Feature.ENABLED + " cached=" + ytStaleGap.cachedBindingCountForTest());
        setupIdentities(4000L, 3000L);

        // R14 M5 (Codex #3): Two concurrent cold opens for gen A; winner caches gen A; loser selects cached winner
        // and closes its losing binding; during loser's close() BMS advances to gen B -> loser's final BMS check
        // MUST drop winner and NOT return stale gen A binding!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        CountDownLatch loserPassedPostOpenBms = new CountDownLatch(1);
        CountDownLatch winnerCachedGenA = new CountDownLatch(1);
        AtomicInteger openGenACount = new AtomicInteger(0);
        AtomicBoolean upgradedDuringLoserClose = new AtomicBoolean(false);
        FakeTransport trConcLoser = new FakeTransport() {
            @Override public Binding<IBinder> open(D2ServiceRouter.App c, Kind k, D2ServiceRouter.Target t, String a) throws IOException {
                int n = openGenACount.incrementAndGet();
                FakeBinding b = (FakeBinding) tr.open(c, k, t, a);
                if (n == 1) {
                    // Thread 1 (loser): wait until winner caches gen A before entering lock, and on close() upgrade BMS to gen B!
                    b.onCloseHook = () -> {
                        upgradedDuringLoserClose.set(true);
                        setupIdentities(5555L, 3000L);
                    };
                    b.onIsAliveHook = () -> {
                        // Signal after initial opened.isAlive() so thread 2 can run and win the lock first!
                        if (loserPassedPostOpenBms.getCount() > 0) {
                            loserPassedPostOpenBms.countDown();
                            try { winnerCachedGenA.await(3, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                        }
                    };
                }
                return b;
            }
        };
        AccountManagerAdapter ytConcLoser = new AccountManagerAdapter(trConcLoser);
        AtomicReference<Account[]> loserRes = new AtomicReference<>();
        Thread loserT = new Thread(() -> loserRes.set(ytConcLoser.getAccountsAsUser("com.google", 0, "com.google.android.youtube")));
        loserT.start();
        check("M5-conc-loser-entered", loserPassedPostOpenBms.await(3, TimeUnit.SECONDS), "loser did not enter open");
        // Winner opens and caches gen A!
        Account[] winRes = ytConcLoser.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        winnerCachedGenA.countDown();
        loserT.join(3000);
        check("M5-concurrent-loser-observes-bms-upgrade-drops-winner",
                winRes.length == 1 && upgradedDuringLoserClose.get()
                        && loserRes.get() != null && loserRes.get().length == 0
                        && ytConcLoser.cachedBindingCountForTest() == 0,
                "win=" + winRes.length + " upg=" + upgradedDuringLoserClose.get()
                        + " loser=" + (loserRes.get() == null ? -1 : loserRes.get().length)
                        + " cached=" + ytConcLoser.cachedBindingCountForTest());
        setupIdentities(4000L, 3000L);
        check("M6-openRemoteEntry-close-error-still-fails-async-caller",
                warmErrAsyncResp.await() && warmErrAsyncResp.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION,
                "code=" + warmErrAsyncResp.errorCode);

        // R9 M5: Stale-entry branch with 2 cached bindings (A and B): both BMS reads for B return new identity,
        // D2 turns OFF during 2nd read, and B's close() throws AssertionError -> A is STILL flushed (cached==0)!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        tr.endpoints.put(gmsAuthAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        FakeBinding staleErrB = tr.allBindings.get(tr.allBindings.size() - 1);
        staleErrB.failCloseWithErrorOnce.set(true);
        setupIdentities(5000L, 3000L); // newer BMS identity for both reads!
        final AtomicInteger staleOffLookups = new AtomicInteger(0);
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = pkg -> {
            if ("com.google.android.gms.authpkg".equals(pkg) && staleOffLookups.incrementAndGet() == 2) {
                GmsD2Feature.ENABLED = false;
            }
        };
        boolean sawStaleCloseErr = false;
        try {
            ytRace.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        } catch (AssertionError expected) {
            sawStaleCloseErr = true;
        }
        GmsPackageTrust.BEFORE_LOOKUP_HOOK = null;
        check("M5-stale-branch-close-error-off-flushes-other-bindings",
                sawStaleCloseErr && ytRace.cachedBindingCountForTest() == 0,
                "errThrown=" + sawStaleCloseErr + " cached=" + ytRace.cachedBindingCountForTest());

        // R9 M5: Bulk flush with 3 bindings where first two throw the EXACT SAME Error instance ->
        // addSuppressed MUST NOT self-suppress (no IllegalArgumentException) and 3rd binding MUST be closed!
        final String gmsThirdAddr = "10053|com.google.android.gms.third|account:com.google.android.gms.thirdpkg";
        pm.services.put("com.google.android.gms", Arrays.asList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent"),
                makeAuthResolve("com.google.android.gms.authpkg", 10052, "com.gms.SecondAuth", "com.google.second", true,
                        "com.google.android.gms.auth"),
                makeAuthResolve("com.google.android.gms.thirdpkg", 10053, "com.gms.ThirdAuth", "com.google.third", true,
                        "com.google.android.gms.third")));
        tr.endpoints.put(gmsThirdAddr, (c, p, a) -> new D2HandleTransport.Endpoint<IBinder>() {
            @Override public IBinder handle() { return ytActiveStub; }
            @Override public void close() {}
        });
        GmsD2Feature.ENABLED = true;
        setupIdentities(6000L, 3000L);
        AccountManagerAdapter ytBulk = new AccountManagerAdapter(tr);
        ytBulk.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding bulkB1 = tr.allBindings.get(tr.allBindings.size() - 1);
        ytBulk.getAccountsAsUser("com.google.second", 0, "com.google.android.youtube");
        FakeBinding bulkB2 = tr.allBindings.get(tr.allBindings.size() - 1);
        ytBulk.getAccountsAsUser("com.google.third", 0, "com.google.android.youtube");
        FakeBinding bulkB3 = tr.allBindings.get(tr.allBindings.size() - 1);
        AssertionError sharedErr = new AssertionError("shared singleton error");
        bulkB1.failCloseWithSharedErrorOnce = sharedErr;
        bulkB2.failCloseWithSharedErrorOnce = sharedErr;
        GmsD2Feature.ENABLED = false;
        boolean sawSharedErr = false;
        boolean sawSelfSuppressIae = false;
        try {
            ytBulk.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        } catch (AssertionError e) {
            sawSharedErr = (e == sharedErr);
        } catch (IllegalArgumentException iae) {
            sawSelfSuppressIae = true;
        }
        tr.endpoints.remove(gmsAuthAddr);
        tr.endpoints.remove(gmsThirdAddr);
        pm.services.put("com.google.android.gms", Arrays.asList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent"),
                makeAuthResolve("com.google.android.gms.authpkg", 10052, "com.gms.SecondAuth", "com.google.second", true,
                        "com.google.android.gms.auth")));
        check("M5-closeAllSafely-same-error-instance-flushes-third-binding",
                sawSharedErr && !sawSelfSuppressIae && !bulkB3.isAlive() && bulkB3.closeCalls.get() == 1
                        && ytBulk.cachedBindingCountForTest() == 0,
                "shared=" + sawSharedErr + " iae=" + sawSelfSuppressIae + " b3Alive=" + bulkB3.isAlive()
                        + " b3Closes=" + bulkB3.closeCalls.get() + " cached=" + ytBulk.cachedBindingCountForTest());

        // M5: Clock-rollback replacement (BMS confirms earlier updateTime=1000L vs cached 4000L) evicts stale entry & opens new!
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);
        ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        int opensBeforeRollback = tr.openCalls.get();
        setupIdentities(1000L, 3000L);
        Account[] afterRollback = ytRace.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-clock-rollback-replaces-stale", afterRollback.length == 1 && tr.openCalls.get() == opensBeforeRollback + 1,
                "len=" + afterRollback.length + " opens=" + tr.openCalls.get());

        // M6: Multi-process remote session routing: startAddAccountSession on 2nd remote owner (.auth) ->
        // finishSessionAsUser routes to 2nd owner (.auth, NOT remotes.get(0)) and decrypts with .auth's key!
        setupIdentities(4000L, 3000L);
        File gmsAuthDir = Files.createDirectory(tmpRoot.resolve("m5-gms-auth")).toFile();
        FakeApp gmsAuthApp = new FakeApp("com.google.android.gms.authpkg", pm, gmsAuthDir);
        RecordingAuthenticator gmsSecondAuth = new RecordingAuthenticator();
        gmsSecondAuth.gmsAppRef = gmsAuthApp;
        gmsSecondAuth.gmsProcRef = "com.google.android.gms.auth";
        gmsAuthApp.binders.put(new ComponentName("com.google.android.gms.authpkg", "com.gms.SecondAuth"), gmsSecondAuth);
        pm.services.put("com.google.android.gms.authpkg", Collections.singletonList(
                makeAuthResolve("com.google.android.gms.authpkg", 10052, "com.gms.SecondAuth", "com.google.second", true,
                        "com.google.android.gms.auth")));
        Application prevAppForP2 = ActivityThread.CURRENT_APP;
        String prevPkgForP2 = ActivityThread.CURRENT_PKG;
        String prevProcForP2 = ActivityThread.CURRENT_PROC;
        int prevUidForP2 = android.os.Process.MY_UID;
        ActivityThread.CURRENT_APP = gmsAuthApp;
        ActivityThread.CURRENT_PKG = "com.google.android.gms.authpkg";
        ActivityThread.CURRENT_PROC = "com.google.android.gms.authpkg";
        android.os.Process.MY_UID = 10052;
        Binder.CALLING_UID = 10052;
        int regBeforeWrongNonGms = tr.registerCalls.get();
        new AccountManagerAdapter(tr).publishD2AccountEndpointIfOwner();
        check("M2-non-gms-wrong-process-no-publish",
                tr.registerCalls.get() == regBeforeWrongNonGms, "calls=" + tr.registerCalls.get());
        ActivityThread.CURRENT_PROC = "com.google.android.gms.auth";
        AccountManagerAdapter gmsAuthProc = new AccountManagerAdapter(tr);
        gmsAuthProc.publishD2AccountEndpointIfOwner();
        D2HandleTransport.EndpointFactory<IBinder> rawAuthFactory = tr.endpoints.get(gmsAuthAddr);
        tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
            Application prevA = ActivityThread.THREAD_APP.get();
            String prevP = ActivityThread.THREAD_PROC.get();
            Integer prevU = android.os.Process.THREAD_UID.get();
            ActivityThread.THREAD_APP.set(gmsAuthApp);
            ActivityThread.THREAD_PROC.set("com.google.android.gms.auth");
            android.os.Process.THREAD_UID.set(10052);
            try {
                D2HandleTransport.Endpoint<IBinder> ep = rawAuthFactory.open(caller, peer, action);
                ContextSwitchingStub sw2 = new ContextSwitchingStub(IAccountManager.Stub.asInterface(ep.handle()),
                        gmsAuthApp, 10052, "com.google.android.gms.authpkg", "com.google.android.gms.auth");
                return new D2HandleTransport.Endpoint<IBinder>() {
                    @Override public IBinder handle() { return sw2; }
                    @Override public void close() { ep.close(); }
                };
            } finally {
                if (prevA == null) ActivityThread.THREAD_APP.remove(); else ActivityThread.THREAD_APP.set(prevA);
                if (prevP == null) ActivityThread.THREAD_PROC.remove(); else ActivityThread.THREAD_PROC.set(prevP);
                if (prevU == null) android.os.Process.THREAD_UID.remove(); else android.os.Process.THREAD_UID.set(prevU);
            }
        });
        ActivityThread.CURRENT_APP = prevAppForP2;
        ActivityThread.CURRENT_PKG = prevPkgForP2;
        ActivityThread.CURRENT_PROC = prevProcForP2;
        android.os.Process.MY_UID = prevUidForP2;
        Binder.CALLING_UID = prevUidForP2;
        AccountManagerAdapter ytMultiProc = new AccountManagerAdapter(tr);
        CapturingResponseWithLatch startP2 = new CapturingResponseWithLatch();
        ytMultiProc.startAddAccountSession(startP2, "com.google.second", "oauth2", null, false, spoof);
        check("M6-second-process-startSession", startP2.await() && startP2.result != null
                && startP2.result.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE) != null, "err=" + startP2.errorCode);
        Bundle sealedP2 = startP2.result != null ? startP2.result.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE) : null;
        if (sealedP2 == null || sealedP2.size() == 0) {
            sealedP2 = new Bundle();
            sealedP2.putByteArray("cipher", new byte[] { 2 });
        }
        CapturingResponseWithLatch finP2 = new CapturingResponseWithLatch();
        ytMultiProc.finishSessionAsUser(finP2, sealedP2, false, null, 0);
        check("M6-second-process-finishSession-routed-correctly",
                finP2.await() && finP2.result != null && "finishSession".equals(gmsSecondAuth.lastOp.get()),
                "err=" + finP2.errorCode + " op=" + gmsSecondAuth.lastOp.get());

        // R17 M6 (Codex #2): Transient empty discovery during finishSessionAsUser MUST still contact the
        // recorded session owner (while BMS & channel remain healthy) instead of failing with decrypt error!
        List<ResolveInfo> savedGmsSvcForEmpty = pm.services.get("com.google.android.gms");
        pm.services.put("com.google.android.gms", Collections.emptyList());
        gmsSecondAuth.lastOp.set(null);
        CapturingResponseWithLatch finEmptyDisc = new CapturingResponseWithLatch();
        ytMultiProc.finishSessionAsUser(finEmptyDisc, sealedP2, false, null, 0);
        boolean gotEmptyDisc = finEmptyDisc.await();
        pm.services.put("com.google.android.gms", savedGmsSvcForEmpty);
        check("M6-finishSession-transient-empty-discovery-uses-recorded-owner",
                gotEmptyDisc && finEmptyDisc.result != null && "finishSession".equals(gmsSecondAuth.lastOp.get()),
                "got=" + gotEmptyDisc + " err=" + finEmptyDisc.errorCode + " msg=" + finEmptyDisc.errorMessage
                        + " op=" + gmsSecondAuth.lastOp.get());

        // R18 M6 (Codex #1): Session owner MUST be recorded BEFORE delegate.onResult() is enqueued, so an app
        // callback that immediately invokes finishSessionAsUser() while PM discovery is empty STILL finds it!
        AccountManagerAdapter ytImmFin = new AccountManagerAdapter(tr);
        gmsSecondAuth.lastOp.set(null);
        final CapturingResponseWithLatch finFromCb = new CapturingResponseWithLatch();
        final AtomicBoolean cbRan = new AtomicBoolean(false);
        IAccountManagerResponse startImmResp = new IAccountManagerResponse.Stub() {
            @Override public void onResult(Bundle value) {
                cbRan.set(true);
                List<ResolveInfo> prev = pm.services.get("com.google.android.gms");
                pm.services.put("com.google.android.gms", Collections.emptyList());
                try {
                    ytImmFin.finishSessionAsUser(finFromCb, value.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE),
                            false, null, 0);
                } finally {
                    pm.services.put("com.google.android.gms", prev);
                }
            }
            @Override public void onError(int code, String msg) { finFromCb.onError(code, msg); }
        };
        ytImmFin.startAddAccountSession(startImmResp, "com.google.second", "oauth2", null, false, spoof);
        boolean gotImmFin = finFromCb.await();
        check("M6-startSession-records-owner-before-delivering-to-caller",
                cbRan.get() && gotImmFin && finFromCb.result != null && "finishSession".equals(gmsSecondAuth.lastOp.get()),
                "cb=" + cbRan.get() + " got=" + gotImmFin + " err=" + finFromCb.errorCode + " op=" + gmsSecondAuth.lastOp.get());

        // R18 M3 (Codex #2) + r4z:
        // 1) Inside IAccountAuthenticator (invoke()), the authenticator executes under its OWN process identity
        //    (GMS 10050, matching AOSP binder IPC into the authenticator), so GMS calling AccountManager
        //    getAccountsAsUser("com.google", 0, "com.google.android.gms") inside getAuthToken/addAccount SUCCEEDS.
        // 2) Queued CALLS / AuthResponse work AFTER unbindAuthenticator() MUST STILL retain the session's captured
        //    PEER_CALL (10100 YouTube) in SESSION_PEERS, so runWithSessionPeer(session, ...) STILL sees callingUid
        //    == 10100 (and checkPackage("com.google.android.gms") throws SecurityException instead of falling back
        //    to GMS's Binder.getCallingUid() == 10050)!
        CountDownLatch lateConnectedDone = new CountDownLatch(1);
        AtomicBoolean authOwnIdentityOk = new AtomicBoolean(false);
        AtomicBoolean gmsPkgDeniedInSessionCtxAfterUnbind = new AtomicBoolean(false);
        gmsApp.deferNextBind = true;
        gmsAuth.onAddAccountHook = () -> {
            Application prevA = ActivityThread.THREAD_APP.get();
            String prevP = ActivityThread.THREAD_PKG.get();
            Integer prevU = android.os.Process.THREAD_UID.get();
            Integer prevBUid = Binder.THREAD_CALLING_UID.get();
            ActivityThread.THREAD_APP.set(gmsApp);
            ActivityThread.THREAD_PKG.set("com.google.android.gms");
            android.os.Process.THREAD_UID.set(10050);
            Binder.THREAD_CALLING_UID.set(10050); // GMS own UID on worker thread
            try {
                // 1) Authenticator itself runs under GMS's own identity (10050), never client's PEER_CALL (10100).
                gms.getAccountsAsUser("com.google", 0, "com.google.android.gms");
                authOwnIdentityOk.set(true);
                // 2) Session context (used by AuthResponse.onResult/onError & Session post-invoke) MUST still
                //    retain YouTube's PEER_CALL (10100) in SESSION_PEERS even after unbindAuthenticator(s) ran.
                try {
                    java.lang.reflect.Field fSession = gmsAuth.lastAuthResponse.getClass().getDeclaredField("mSession");
                    fSession.setAccessible(true);
                    AccountLogic.Session lateSession = (AccountLogic.Session) fSession.get(gmsAuth.lastAuthResponse);
                    java.lang.reflect.Method mRun = AccountManagerAdapter.class.getDeclaredMethod(
                            "runWithSessionPeer", AccountLogic.Session.class, Runnable.class);
                    mRun.setAccessible(true);
                    mRun.invoke(null, lateSession, (Runnable) () -> {
                        try {
                            gms.getAccountsAsUser("com.google", 0, "com.google.android.gms");
                            gmsPkgDeniedInSessionCtxAfterUnbind.set(false);
                        } catch (SecurityException expected) {
                            gmsPkgDeniedInSessionCtxAfterUnbind.set(true);
                        }
                    });
                } catch (ReflectiveOperationException e) {
                    throw new RuntimeException(e);
                }
            } catch (SecurityException unexpected) {
                authOwnIdentityOk.set(false);
            } finally {
                if (prevA == null) ActivityThread.THREAD_APP.remove(); else ActivityThread.THREAD_APP.set(prevA);
                if (prevP == null) ActivityThread.THREAD_PKG.remove(); else ActivityThread.THREAD_PKG.set(prevP);
                if (prevU == null) android.os.Process.THREAD_UID.remove(); else android.os.Process.THREAD_UID.set(prevU);
                if (prevBUid == null) Binder.THREAD_CALLING_UID.remove(); else Binder.THREAD_CALLING_UID.set(prevBUid);
                lateConnectedDone.countDown();
            }
        };
        CapturingResponseWithLatch lateUnbindResp = new CapturingResponseWithLatch();
        yt.addAccount(lateUnbindResp, "com.google", "oauth2", null, false, spoof);
        // Trigger disconnect -> Session.close() -> host.unbindAuthenticator(s) -> SESSION_PEERS.remove(s) BEFORE connect!
        if (gmsApp.deferredBindDisconnect != null) gmsApp.deferredBindDisconnect.run();
        check("M3-late-unbind-disconnected-first", lateUnbindResp.await(), "disconnect did not terminate session");
        // Now deliver delayed onServiceConnected -> CALLS worker runs AFTER SESSION_PEERS.remove(s)!
        if (gmsApp.deferredBindConnect != null) gmsApp.deferredBindConnect.run();
        boolean lateConnectedRan = lateConnectedDone.await(3, TimeUnit.SECONDS);
        gmsAuth.onAddAccountHook = null;
        check("M3-queued-calls-retains-peer-identity-after-unbind",
                lateConnectedRan && authOwnIdentityOk.get() && gmsPkgDeniedInSessionCtxAfterUnbind.get(),
                "ran=" + lateConnectedRan + " ownOk=" + authOwnIdentityOk.get()
                        + " deniedInSession=" + gmsPkgDeniedInSessionCtxAfterUnbind.get());

        // R5 M6: Even when mRemoteSessionOwners does NOT have the entry (e.g., evicted after >256 sessions),
        // finishSessionAsUser on a fresh adapter chains past process 1's decrypt error and finishes cleanly on process 2!
        gmsSecondAuth.lastOp.set(null);
        AccountManagerAdapter ytEvicted = new AccountManagerAdapter(tr);
        CapturingResponseWithLatch finEvicted = new CapturingResponseWithLatch();
        ytEvicted.finishSessionAsUser(finEvicted, sealedP2, false, null, 0);
        check("M6-finishSession-evicted-chains-to-second-process",
                finEvicted.await() && finEvicted.result != null && "finishSession".equals(gmsSecondAuth.lastOp.get()),
                "err=" + finEvicted.errorCode + " op=" + gmsSecondAuth.lastOp.get());

        // R13 M6 (Codex #3): 3 remote candidates where candidate 1 fails decrypt, candidate 2 fails open (unavailable),
        // and candidate 3 owns the session bundle -> MUST chain past unavailable candidate 2 and succeed on candidate 3!
        pm.services.put("com.google.android.gms", Arrays.asList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent"),
                makeAuthResolve("com.google.android.gms.deadpkg", 10054, "com.gms.DeadAuth", "com.google.dead", true,
                        "com.google.android.gms.deadproc"),
                makeAuthResolve("com.google.android.gms.authpkg", 10052, "com.gms.SecondAuth", "com.google.second", true,
                        "com.google.android.gms.auth")));
        gmsSecondAuth.lastOp.set(null);
        AccountManagerAdapter ytChain3 = new AccountManagerAdapter(tr);
        CapturingResponseWithLatch finChain3 = new CapturingResponseWithLatch();
        ytChain3.finishSessionAsUser(finChain3, sealedP2, false, null, 0);
        check("M6-finishSession-unavailable-candidate-chains-to-third",
                finChain3.await() && finChain3.result != null && "finishSession".equals(gmsSecondAuth.lastOp.get()),
                "err=" + finChain3.errorCode + " op=" + gmsSecondAuth.lastOp.get());

        // R14 M6 (Codex #4): Candidate A returns from finishSessionAsUser without callback AND its binding is dead
        // on immediate watchRemoteResponse probe -> MUST chain to candidate B (not abort with ERROR_CODE_REMOTE_EXCEPTION)!
        pm.services.put("com.google.android.gms", Arrays.asList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent"),
                makeAuthResolve("com.google.android.gms.authpkg", 10052, "com.gms.SecondAuth", "com.google.second", true,
                        "com.google.android.gms.auth")));
        gmsSecondAuth.lastOp.set(null);
        AccountManagerAdapter ytDeadBeforeCb = new AccountManagerAdapter(tr);
        // Warm candidate A so we can kill its binding right inside finishSessionAsUser!
        ytDeadBeforeCb.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding deadBeforeCbBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        ContextSwitchingStub deadBeforeCbStub = lastServerStub.get();
        if (deadBeforeCbStub == null) {
            check("M6-finishSession-dead-before-callback-chains", false, "lastServerStub was null");
            return;
        }
        deadBeforeCbStub.swallowFinishSession = true;
        deadBeforeCbStub.onFinishSessionHook = r -> deadBeforeCbBinding.alive = false;
        CapturingResponseWithLatch finDeadCb = new CapturingResponseWithLatch();
        ytDeadBeforeCb.finishSessionAsUser(finDeadCb, sealedP2, false, null, 0);
        boolean gotDeadCb = finDeadCb.await();
        deadBeforeCbStub.onFinishSessionHook = null;
        deadBeforeCbStub.swallowFinishSession = false;
        check("M6-finishSession-dead-before-callback-chains",
                gotDeadCb && finDeadCb.result != null && "finishSession".equals(gmsSecondAuth.lastOp.get()),
                "got=" + gotDeadCb + " err=" + finDeadCb.errorCode + " op=" + gmsSecondAuth.lastOp.get());

        // R14 M6 (Codex #5): Candidate A delivers "failed to decrypt session bundle" AND THEN throws RemoteException ->
        // Candidate B MUST execute finishSessionAsUser EXACTLY ONCE (no duplicate retry / duplicate terminal callback)!
        gmsSecondAuth.lastOp.set(null);
        final AtomicInteger secondProcFinishCount = new AtomicInteger(0);
        D2HandleTransport.EndpointFactory<IBinder> prevAuthFac = tr.endpoints.get(gmsAuthAddr);
        tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
            D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
            ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
            inner.onFinishSessionHook = r -> secondProcFinishCount.incrementAndGet();
            return ep;
        });
        AccountManagerAdapter ytDupRetry = new AccountManagerAdapter(tr);
        ytDupRetry.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ContextSwitchingStub dupStub = lastServerStub.get();
        dupStub.decryptThenThrowOnFinishSession = true;
        AtomicInteger dupTerminalCount = new AtomicInteger(0);
        CountDownLatch dupDone = new CountDownLatch(1);
        IAccountManagerResponse dupResp = new IAccountManagerResponse.Stub() {
            @Override public void onResult(Bundle value) { dupTerminalCount.incrementAndGet(); dupDone.countDown(); }
            @Override public void onError(int code, String msg) { dupTerminalCount.incrementAndGet(); dupDone.countDown(); }
        };
        ytDupRetry.finishSessionAsUser(dupResp, sealedP2, false, null, 0);
        boolean gotDup = dupDone.await(3, TimeUnit.SECONDS);
        dupStub.decryptThenThrowOnFinishSession = false;
        tr.endpoints.put(gmsAuthAddr, prevAuthFac);
        check("M6-finishSession-decrypt-then-remote-exception-single-retry",
                gotDup && secondProcFinishCount.get() == 1 && dupTerminalCount.get() == 1,
                "got=" + gotDup + " bCalls=" + secondProcFinishCount.get() + " terminals=" + dupTerminalCount.get());

        // R16 M6 (Codex #3): Candidate A decrypts its own session bundle on a live channel and then reports
        // terminal ERROR_CODE_REMOTE_EXCEPTION ("bind failure") -> MUST NOT retry Candidate B (which would
        // replace "bind failure" with "failed to decrypt session bundle")!
        final AtomicInteger bindFailSecondProcCalls = new AtomicInteger(0);
        tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
            D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
            ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
            inner.onFinishSessionHook = r -> bindFailSecondProcCalls.incrementAndGet();
            return ep;
        });
        AccountManagerAdapter ytBindFail = new AccountManagerAdapter(tr);
        ytBindFail.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ContextSwitchingStub bindFailStub = lastServerStub.get();
        bindFailStub.swallowFinishSession = true;
        bindFailStub.onFinishSessionHook = r -> {
            try { r.onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "bind failure"); } catch (RemoteException ignored) {}
        };
        CapturingResponseWithLatch bindFailResp = new CapturingResponseWithLatch();
        ytBindFail.finishSessionAsUser(bindFailResp, sealedP2, false, null, 0);
        boolean gotBindFail = bindFailResp.await();
        bindFailStub.swallowFinishSession = false;
        bindFailStub.onFinishSessionHook = null;
        tr.endpoints.put(gmsAuthAddr, prevAuthFac);
        check("M6-finishSession-live-owner-bind-failure-not-retried",
                gotBindFail
                        && bindFailResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                        && "bind failure".equals(bindFailResp.errorMessage)
                        && bindFailSecondProcCalls.get() == 0,
                "got=" + gotBindFail + " code=" + bindFailResp.errorCode
                        + " msg=" + bindFailResp.errorMessage + " bCalls=" + bindFailSecondProcCalls.get());

        // R19 M6 (Codex #3): Candidate A's live-server RPC throws SecurityException (e.g. per-RPC peer identity
        // rejection) -> MUST fail caller terminally WITHOUT advancing to Candidate B!
        final AtomicInteger secExSecondProcCalls = new AtomicInteger(0);
        tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
            D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
            ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
            inner.onFinishSessionHook = r -> secExSecondProcCalls.incrementAndGet();
            return ep;
        });
        AccountManagerAdapter ytSecEx = new AccountManagerAdapter(tr);
        ytSecEx.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        ContextSwitchingStub secExStub = lastServerStub.get();
        secExStub.onFinishSessionHook = r -> { throw new SecurityException("D2 peer identity rejected"); };
        CapturingResponseWithLatch secExResp = new CapturingResponseWithLatch();
        ytSecEx.finishSessionAsUser(secExResp, sealedP2, false, null, 0);
        boolean gotSecEx = secExResp.await();
        secExStub.onFinishSessionHook = null;
        tr.endpoints.put(gmsAuthAddr, prevAuthFac);
        check("M6-finishSession-live-server-security-exception-not-retried",
                gotSecEx && secExResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                        && secExSecondProcCalls.get() == 0,
                "got=" + gotSecEx + " code=" + secExResp.errorCode + " bCalls=" + secExSecondProcCalls.get());

        // R20 M6 (Codex #2): Error (e.g. AssertionError) thrown from Candidate A's transport.open() in
        // finishSessionAsUser MUST deliver ERROR_CODE_REMOTE_EXCEPTION terminally WITHOUT advancing to Candidate B!
        final AtomicInteger errSecondProcCalls = new AtomicInteger(0);
        tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
            D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
            ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
            inner.swallowFinishSession = true;
            inner.onFinishSessionHook = r -> {
                errSecondProcCalls.incrementAndGet();
                try { r.onError(AccountLogic.ERROR_CODE_BAD_REQUEST, "failed to decrypt session bundle"); } catch (RemoteException ignored) {}
            };
            return ep;
        });
        AccountManagerAdapter ytOpenErr = new AccountManagerAdapter(new FakeTransport() {
            @Override
            public Binding<IBinder> open(D2ServiceRouter.App caller, Kind kind, D2ServiceRouter.Target target, String action)
                    throws IOException {
                if ("com.google.android.gms".equals(target.process)) {
                    throw new AssertionError("injected open AssertionError");
                }
                return tr.open(caller, kind, target, action);
            }
        });
        CapturingResponseWithLatch openErrResp = new CapturingResponseWithLatch();
        Throwable openErrThrown = null;
        try {
            ytOpenErr.finishSessionAsUser(openErrResp, sealedP2, false, null, 0);
        } catch (Throwable t) {
            openErrThrown = t;
        }
        boolean gotOpenErr = openErrResp.await();
        tr.endpoints.put(gmsAuthAddr, prevAuthFac);
        check("M6-finishSession-open-error-terminal-no-chain",
                (openErrThrown instanceof AssertionError)
                        && gotOpenErr
                        && openErrResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                        && errSecondProcCalls.get() == 0,
                "thrown=" + openErrThrown + " got=" + gotOpenErr
                        + " code=" + openErrResp.errorCode + " bCalls=" + errSecondProcCalls.get());

        // R21 M6 (Codex #3): finishSession watchdog live-channel timeout, isAlive() Error, and isAlive()
        // RuntimeException MUST NOT advance to Candidate B (A is live / unknown and may have already acted)!
        {
            final AtomicInteger wdTimeoutBCalls = new AtomicInteger(0);
            tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
                D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
                ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
                inner.swallowFinishSession = true;
                inner.onFinishSessionHook = r -> {
                    wdTimeoutBCalls.incrementAndGet();
                    try { r.onError(AccountLogic.ERROR_CODE_BAD_REQUEST, "failed to decrypt session bundle"); } catch (RemoteException ignored) {}
                };
                return ep;
            });
            AccountManagerAdapter ytWdLiveTo = new AccountManagerAdapter(tr);
            ytWdLiveTo.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            ContextSwitchingStub wdLiveToStub = lastServerStub.get();
            wdLiveToStub.swallowFinishSession = true;
            long prevTimeoutNs = AccountManagerAdapter.sRemoteResponseTimeoutNs;
            AccountManagerAdapter.sRemoteResponseTimeoutNs = 1L;
            CapturingResponseWithLatch wdLiveToResp = new CapturingResponseWithLatch();
            boolean gotWdLiveTo;
            try {
                ytWdLiveTo.finishSessionAsUser(wdLiveToResp, sealedP2, false, null, 0);
                gotWdLiveTo = wdLiveToResp.await();
            } finally {
                AccountManagerAdapter.sRemoteResponseTimeoutNs = prevTimeoutNs;
                wdLiveToStub.swallowFinishSession = false;
            }
            check("M6-finishSession-watchdog-live-timeout-no-retry",
                    gotWdLiveTo && wdLiveToResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && wdTimeoutBCalls.get() == 0,
                    "got=" + gotWdLiveTo + " code=" + wdLiveToResp.errorCode + " bCalls=" + wdTimeoutBCalls.get());

            // isAlive() throwing AssertionError on watchdog tick -> terminal, NO Candidate B retry!
            wdTimeoutBCalls.set(0);
            AccountManagerAdapter ytWdErrChain = new AccountManagerAdapter(tr);
            ytWdErrChain.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding wdErrChainBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub wdErrChainStub = lastServerStub.get();
            wdErrChainStub.swallowFinishSession = true;
            wdErrChainStub.onFinishSessionHook = r -> wdErrChainBinding.failIsAliveErrorAfter.set(1);
            CapturingResponseWithLatch wdErrChainResp = new CapturingResponseWithLatch();
            ytWdErrChain.finishSessionAsUser(wdErrChainResp, sealedP2, false, null, 0);
            boolean gotWdErrChain = wdErrChainResp.await();
            wdErrChainStub.swallowFinishSession = false;
            wdErrChainStub.onFinishSessionHook = null;
            check("M6-finishSession-watchdog-isAlive-error-no-retry",
                    gotWdErrChain && wdErrChainResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && wdTimeoutBCalls.get() == 0,
                    "got=" + gotWdErrChain + " code=" + wdErrChainResp.errorCode + " bCalls=" + wdTimeoutBCalls.get());

            // isAlive() throwing RuntimeException on watchdog tick -> terminal, NO Candidate B retry!
            wdTimeoutBCalls.set(0);
            AccountManagerAdapter ytWdRtChain = new AccountManagerAdapter(tr);
            ytWdRtChain.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding wdRtChainBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub wdRtChainStub = lastServerStub.get();
            wdRtChainStub.swallowFinishSession = true;
            AtomicInteger wdRtProbeCount = new AtomicInteger(0);
            wdRtChainStub.onFinishSessionHook = r -> wdRtChainBinding.onIsAliveHook = () -> {
                if (wdRtProbeCount.incrementAndGet() >= 2) {
                    throw new IllegalStateException("injected isAlive runtime failure");
                }
            };
            CapturingResponseWithLatch wdRtChainResp = new CapturingResponseWithLatch();
            ytWdRtChain.finishSessionAsUser(wdRtChainResp, sealedP2, false, null, 0);
            boolean gotWdRtChain = wdRtChainResp.await();
            wdRtChainStub.swallowFinishSession = false;
            wdRtChainStub.onFinishSessionHook = null;
            wdRtChainBinding.onIsAliveHook = null;
            tr.endpoints.put(gmsAuthAddr, prevAuthFac);
            check("M6-finishSession-watchdog-isAlive-runtime-no-retry",
                    gotWdRtChain && wdRtChainResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && wdTimeoutBCalls.get() == 0,
                    "got=" + gotWdRtChain + " code=" + wdRtChainResp.errorCode + " bCalls=" + wdTimeoutBCalls.get());

            // R25 M6 (Codex formal A4 / R24 #2): Candidate A's RPC throws RemoteException AND dropping A's binding
            // throws AssertionError in close() -> fail closed via failRemoteTerminalNoIntercept() (onError, ZERO
            // Candidate B dispatch), rethrow AssertionError, and retain binding in mD2PendingCloses!
            final AtomicInteger closeErrBCalls = new AtomicInteger(0);
            tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
                D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
                ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
                inner.swallowFinishSession = true;
                inner.onFinishSessionHook = r -> {
                    closeErrBCalls.incrementAndGet();
                    Bundle ok = new Bundle();
                    ok.putString(AccountManager.KEY_ACCOUNT_NAME, "from-b@gmail.com");
                    ok.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.google");
                    try { r.onResult(ok); } catch (RemoteException ignored) {}
                };
                return ep;
            });
            AccountManagerAdapter ytCloseErrChain = new AccountManagerAdapter(tr);
            ytCloseErrChain.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding closeErrBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub closeErrStub = lastServerStub.get();
            closeErrStub.throwRemote = true;
            closeErrBinding.failCloseWithErrorOnce.set(true);
            CapturingResponseWithLatch closeErrChainResp = new CapturingResponseWithLatch();
            Throwable closeErrThrown = null;
            try {
                ytCloseErrChain.finishSessionAsUser(closeErrChainResp, sealedP2, false, null, 0);
            } catch (Throwable t) {
                closeErrThrown = t;
            }
            boolean gotCloseErrChain = closeErrChainResp.await();
            closeErrStub.throwRemote = false;
            tr.endpoints.put(gmsAuthAddr, prevAuthFac);
            check("M6-finishSession-remoteEx-with-close-error-fails-closed-no-B",
                    (closeErrThrown instanceof AssertionError)
                            && gotCloseErrChain
                            && closeErrChainResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && closeErrChainResp.result == null
                            && closeErrBCalls.get() == 0
                            && ytCloseErrChain.pendingCloseCountForTest() >= 1,
                    "thrown=" + closeErrThrown + " got=" + gotCloseErrChain
                            + " code=" + closeErrChainResp.errorCode + " bCalls=" + closeErrBCalls.get()
                            + " pending=" + ytCloseErrChain.pendingCloseCountForTest());

            // R26 Codex-A3: Candidate A invokes decrypt-error callback inline AND throws RemoteException AND
            // close() throws AssertionError -> MUST NOT advance to Candidate B and MUST deliver terminal onError!
            final AtomicInteger decCloseErrBCalls = new AtomicInteger(0);
            tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
                D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
                ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
                inner.swallowFinishSession = true;
                inner.onFinishSessionHook = r -> {
                    decCloseErrBCalls.incrementAndGet();
                    Bundle ok = new Bundle();
                    ok.putString(AccountManager.KEY_ACCOUNT_NAME, "from-b-decrypt@gmail.com");
                    ok.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.google");
                    try { r.onResult(ok); } catch (RemoteException ignored) {}
                };
                return ep;
            });
            AccountManagerAdapter ytDecCloseErr = new AccountManagerAdapter(tr);
            ytDecCloseErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding decCloseErrBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub decCloseErrStub = lastServerStub.get();
            decCloseErrStub.decryptThenThrowOnFinishSession = true;
            decCloseErrBinding.failCloseWithErrorOnce.set(true);
            CapturingResponseWithLatch decCloseErrResp = new CapturingResponseWithLatch();
            Throwable decCloseErrThrown = null;
            try {
                ytDecCloseErr.finishSessionAsUser(decCloseErrResp, sealedP2, false, null, 0);
            } catch (Throwable t) {
                decCloseErrThrown = t;
            }
            boolean gotDecCloseErr = decCloseErrResp.await();
            decCloseErrStub.decryptThenThrowOnFinishSession = false;
            tr.endpoints.put(gmsAuthAddr, prevAuthFac);
            check("M6-finishSession-decrypt-then-remoteEx-close-error-fails-closed-no-B",
                    (decCloseErrThrown instanceof AssertionError)
                            && gotDecCloseErr
                            && decCloseErrResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && decCloseErrResp.result == null
                            && decCloseErrBCalls.get() == 0,
                    "thrown=" + decCloseErrThrown + " got=" + gotDecCloseErr
                            + " code=" + decCloseErrResp.errorCode + " bCalls=" + decCloseErrBCalls.get());

            // R27 Codex-A1 + B-item: Watchdog detects dead Candidate A AND close() throws AssertionError ->
            // MUST route through dropRemoteBindingAndFail, deliver terminal ERROR_CODE_REMOTE_EXCEPTION,
            // retain failed binding in mD2PendingCloses, and NEVER advance to Candidate B!
            final AtomicInteger wdCloseErrBCalls = new AtomicInteger(0);
            tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
                D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
                ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
                inner.swallowFinishSession = true;
                inner.onFinishSessionHook = r -> {
                    wdCloseErrBCalls.incrementAndGet();
                    Bundle ok = new Bundle();
                    ok.putString(AccountManager.KEY_ACCOUNT_NAME, "from-b-wd-close@gmail.com");
                    ok.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.google");
                    try { r.onResult(ok); } catch (RemoteException ignored) {}
                };
                return ep;
            });
            AccountManagerAdapter ytWdCloseErr = new AccountManagerAdapter(tr);
            ytWdCloseErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding wdCloseErrBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub wdCloseErrStub = lastServerStub.get();
            wdCloseErrStub.swallowFinishSession = true;
            final AtomicInteger wdCloseAliveCalls = new AtomicInteger(0);
            wdCloseErrStub.onFinishSessionHook = r -> {
                wdCloseErrBinding.failCloseWithErrorOnce.set(true);
                wdCloseErrBinding.onIsAliveHook = () -> {
                    if (wdCloseAliveCalls.incrementAndGet() >= 2) {
                        wdCloseErrBinding.alive = false;
                    }
                };
            };
            CapturingResponseWithLatch wdCloseErrResp = new CapturingResponseWithLatch();
            ytWdCloseErr.finishSessionAsUser(wdCloseErrResp, sealedP2, false, null, 0);
            boolean gotWdCloseErr = wdCloseErrResp.await();
            wdCloseErrBinding.onIsAliveHook = null;
            wdCloseErrStub.onFinishSessionHook = null;
            wdCloseErrStub.swallowFinishSession = false;
            tr.endpoints.put(gmsAuthAddr, prevAuthFac);
            check("M6-finishSession-watchdog-dead-close-error-fails-closed-no-B",
                    gotWdCloseErr
                            && wdCloseErrResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && wdCloseErrResp.result == null
                            && wdCloseErrBCalls.get() == 0
                            && ytWdCloseErr.pendingCloseCountForTest() >= 1,
                    "got=" + gotWdCloseErr + " code=" + wdCloseErrResp.errorCode
                            + " bCalls=" + wdCloseErrBCalls.get()
                            + " pending=" + ytWdCloseErr.pendingCloseCountForTest());

            // R28 Codex-A2: Watchdog starts closing dead Candidate A; WHILE close() is in flight,
            // a concurrent decrypt-error callback invokes fwd.onError(BAD_REQUEST, "failed to decrypt session bundle"),
            // then close() throws AssertionError -> MUST NOT advance to Candidate B and MUST deliver terminal REMOTE_EXCEPTION!
            final AtomicInteger wdConcBCalls = new AtomicInteger(0);
            tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
                D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
                ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
                inner.swallowFinishSession = true;
                inner.onFinishSessionHook = r -> {
                    wdConcBCalls.incrementAndGet();
                    Bundle ok = new Bundle();
                    ok.putString(AccountManager.KEY_ACCOUNT_NAME, "from-b-wd-conc@gmail.com");
                    ok.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.google");
                    try { r.onResult(ok); } catch (RemoteException ignored) {}
                };
                return ep;
            });
            AccountManagerAdapter ytWdConc = new AccountManagerAdapter(tr);
            ytWdConc.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding wdConcBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub wdConcStub = lastServerStub.get();
            wdConcStub.swallowFinishSession = true;
            final AtomicInteger wdConcAliveCalls = new AtomicInteger(0);
            wdConcStub.onFinishSessionHook = r -> {
                wdConcBinding.failCloseWithErrorOnce.set(true);
                wdConcBinding.onCloseHook = () -> {
                    try {
                        r.onError(AccountLogic.ERROR_CODE_BAD_REQUEST, "failed to decrypt session bundle");
                    } catch (RemoteException ignored) {}
                };
                wdConcBinding.onIsAliveHook = () -> {
                    if (wdConcAliveCalls.incrementAndGet() >= 2) {
                        wdConcBinding.alive = false;
                    }
                };
            };
            CapturingResponseWithLatch wdConcResp = new CapturingResponseWithLatch();
            ytWdConc.finishSessionAsUser(wdConcResp, sealedP2, false, null, 0);
            boolean gotWdConc = wdConcResp.await();
            wdConcBinding.onCloseHook = null;
            wdConcBinding.onIsAliveHook = null;
            wdConcStub.onFinishSessionHook = null;
            wdConcStub.swallowFinishSession = false;
            tr.endpoints.put(gmsAuthAddr, prevAuthFac);
            check("M6-watchdog-close-in-progress-defers-decrypt-onError-no-B",
                    gotWdConc
                            && wdConcResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && wdConcResp.result == null
                            && wdConcBCalls.get() == 0
                            && ytWdConc.pendingCloseCountForTest() >= 1,
                    "got=" + gotWdConc + " code=" + wdConcResp.errorCode
                            + " bCalls=" + wdConcBCalls.get()
                            + " pending=" + ytWdConc.pendingCloseCountForTest());

            // R3 Item 5a: Shared binding ALREADY removed & closing on another thread -> watchdog MUST NOT advance to B!
            final AtomicInteger sharedCloseBCalls = new AtomicInteger(0);
            tr.endpoints.put(gmsAuthAddr, (caller, peer, action) -> {
                D2HandleTransport.Endpoint<IBinder> ep = prevAuthFac.open(caller, peer, action);
                ContextSwitchingStub inner = (ContextSwitchingStub) ep.handle();
                inner.swallowFinishSession = true;
                inner.onFinishSessionHook = r -> {
                    sharedCloseBCalls.incrementAndGet();
                    Bundle ok = new Bundle();
                    ok.putString(AccountManager.KEY_ACCOUNT_NAME, "from-b-shared-close@gmail.com");
                    ok.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.google");
                    try { r.onResult(ok); } catch (RemoteException ignored) {}
                };
                return ep;
            });
            AccountManagerAdapter ytSharedClose = new AccountManagerAdapter(tr);
            ytSharedClose.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding sharedCloseBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub sharedCloseStub = lastServerStub.get();
            sharedCloseStub.swallowFinishSession = true;
            final CountDownLatch enteredSharedClose = new CountDownLatch(1);
            final CountDownLatch releaseSharedClose = new CountDownLatch(1);
            sharedCloseBinding.onCloseHook = () -> {
                enteredSharedClose.countDown();
                try { releaseSharedClose.await(5, TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
            };
            sharedCloseBinding.failCloseWithErrorOnce.set(true);
            CapturingResponseWithLatch sharedFinResp = new CapturingResponseWithLatch();
            ytSharedClose.finishSessionAsUser(sharedFinResp, sealedP2, false, null, 0);
            // Concurrent request triggers eviction/close of the SAME shared binding (e.g., via RemoteException on getAccountsAsUser)!
            sharedCloseStub.throwRemote = true;
            Thread evictorThread = new Thread(() -> {
                try {
                    ytSharedClose.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
                } catch (Throwable ignored) {}
            });
            evictorThread.start();
            boolean enteredClose = enteredSharedClose.await(5, TimeUnit.SECONDS);
            sharedCloseBinding.alive = false; // Watchdog sees shared binding closing/dead while evictorThread owns close()!
            boolean gotSharedFin = sharedFinResp.await();
            releaseSharedClose.countDown();
            evictorThread.join(5000);
            sharedCloseBinding.onCloseHook = null;
            sharedCloseStub.throwRemote = false;
            sharedCloseStub.swallowFinishSession = false;
            tr.endpoints.put(gmsAuthAddr, prevAuthFac);
            check("M6-shared-binding-closing-watchdog-never-advances-B",
                    enteredClose && gotSharedFin
                            && sharedFinResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && sharedFinResp.result == null
                            && sharedCloseBCalls.get() == 0,
                    "entered=" + enteredClose + " got=" + gotSharedFin
                            + " code=" + sharedFinResp.errorCode + " bCalls=" + sharedCloseBCalls.get());

            // R3 Item 5b: Terminal onResult arriving WHILE watchdog close is in progress MUST be discarded (close outcome wins)!
            AccountManagerAdapter ytCloseOnRes = new AccountManagerAdapter(tr);
            ytCloseOnRes.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding closeOnResBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub closeOnResStub = lastServerStub.get();
            closeOnResStub.swallowFinishSession = true;
            final AtomicInteger closeOnResAliveCalls = new AtomicInteger(0);
            closeOnResStub.onFinishSessionHook = r -> {
                closeOnResBinding.failCloseWithErrorOnce.set(true);
                closeOnResBinding.onCloseHook = () -> {
                    Bundle lateOk = new Bundle();
                    lateOk.putString(AccountManager.KEY_ACCOUNT_NAME, "late-onresult@gmail.com");
                    try { r.onResult(lateOk); } catch (RemoteException ignored) {}
                };
                closeOnResBinding.onIsAliveHook = () -> {
                    if (closeOnResAliveCalls.incrementAndGet() >= 2) {
                        closeOnResBinding.alive = false;
                    }
                };
            };
            CapturingResponseWithLatch closeOnResResp = new CapturingResponseWithLatch();
            ytCloseOnRes.finishSessionAsUser(closeOnResResp, sealedP2, false, null, 0);
            boolean gotCloseOnRes = closeOnResResp.await();
            closeOnResBinding.onCloseHook = null;
            closeOnResBinding.onIsAliveHook = null;
            closeOnResStub.onFinishSessionHook = null;
            closeOnResStub.swallowFinishSession = false;
            check("M6-close-in-progress-discards-onResult",
                    gotCloseOnRes
                            && closeOnResResp.errorCode == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION
                            && closeOnResResp.result == null,
                    "got=" + gotCloseOnRes + " code=" + closeOnResResp.errorCode + " res=" + closeOnResResp.result);

            // R3 Item 5c: Post-KEY_INTENT onError arriving WHILE watchdog close is in progress MUST be discarded (close outcome wins)!
            AccountManagerAdapter ytClosePostInt = new AccountManagerAdapter(tr);
            ytClosePostInt.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
            FakeBinding closePostIntBinding = tr.allBindings.get(tr.allBindings.size() - 1);
            ContextSwitchingStub closePostIntStub = lastServerStub.get();
            closePostIntStub.swallowFinishSession = true;
            final CountDownLatch gotPostIntStep = new CountDownLatch(1);
            final CountDownLatch gotPostIntTerm = new CountDownLatch(1);
            final AtomicInteger postIntErrCode = new AtomicInteger(-1);
            IAccountManagerResponse postIntResp = new IAccountManagerResponse.Stub() {
                @Override public void onResult(Bundle value) {
                    if (value != null && value.containsKey(AccountManager.KEY_INTENT)) gotPostIntStep.countDown();
                }
                @Override public void onError(int code, String msg) {
                    postIntErrCode.set(code);
                    gotPostIntTerm.countDown();
                }
            };
            closePostIntStub.onFinishSessionHook = r -> {
                Bundle intentB = new Bundle();
                intentB.putParcelable(AccountManager.KEY_INTENT, new Intent("android.accounts.CONFIRM"));
                try { r.onResult(intentB); } catch (RemoteException ignored) {}
                closePostIntBinding.failCloseWithErrorOnce.set(true);
                closePostIntBinding.onCloseHook = () -> {
                    try { r.onError(AccountLogic.ERROR_CODE_BAD_REQUEST, "late-after-intent"); } catch (RemoteException ignored) {}
                };
            };
            ytClosePostInt.finishSessionAsUser(postIntResp, sealedP2, true, null, 0);
            boolean sawPostInt = gotPostIntStep.await(5, TimeUnit.SECONDS);
            closePostIntBinding.alive = false;
            boolean sawPostIntTerm = gotPostIntTerm.await(5, TimeUnit.SECONDS);
            closePostIntBinding.onCloseHook = null;
            closePostIntStub.onFinishSessionHook = null;
            closePostIntStub.swallowFinishSession = false;
            check("M6-close-in-progress-discards-post-intent-onError",
                    sawPostInt && sawPostIntTerm && postIntErrCode.get() == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION,
                    "sawInt=" + sawPostInt + " gotTerm=" + sawPostIntTerm + " code=" + postIntErrCode.get());
        }

        // R14 M7 (Codex #6): D2 OFF optionsWithCaller preserves main's in-place caller Bundle mutation;
        // D2 ON uses a defensive copy so caller's Bundle is untouched!
        AccountManagerAdapter ytOptsTest = new AccountManagerAdapter(tr);
        GmsD2Feature.ENABLED = false;
        Bundle offCallerOpts = new Bundle();
        offCallerOpts.putInt(AccountManager.KEY_CALLER_UID, 99999);
        offCallerOpts.putInt(AccountManager.KEY_CALLER_PID, 88888);
        CapturingResponseWithLatch offAddResp = new CapturingResponseWithLatch();
        ytOptsTest.addAccount(offAddResp, "com.yt.local", "oauth2", null, false, offCallerOpts);
        offAddResp.await();
        check("M7-d2-off-optionsWithCaller-mutates-in-place",
                offCallerOpts.getInt(AccountManager.KEY_CALLER_UID, -1) == 10100,
                "uid=" + offCallerOpts.getInt(AccountManager.KEY_CALLER_UID, -1));
        GmsD2Feature.ENABLED = true;
        Bundle onCallerOpts = new Bundle();
        onCallerOpts.putInt(AccountManager.KEY_CALLER_UID, 99999);
        CapturingResponseWithLatch onAddResp = new CapturingResponseWithLatch();
        ytOptsTest.addAccount(onAddResp, "com.yt.local", "oauth2", null, false, onCallerOpts);
        onAddResp.await();
        check("M7-d2-on-optionsWithCaller-defensive-copy",
                onCallerOpts.getInt(AccountManager.KEY_CALLER_UID, -1) == 99999,
                "uid=" + onCallerOpts.getInt(AccountManager.KEY_CALLER_UID, -1));

        // R13 M8 (Codex #4): Custom-token cache ownerIdentityKey MUST check authenticator's expected UID against BMS!
        // Keep PM discovery/bound authenticator at UID 10050 while BMS reports GMS at UID 10051, and call via
        // valid peer YouTube (UID 10100 matching BMS so callerIdentityKey is NON-NULL) -> ONLY ownerIdentityKey
        // rejects the UID mismatch and returns null, so two identical getAuthToken calls invoke authenticator twice!
        File mmDir = Files.createDirectory(tmpRoot.resolve("m8-uidmm")).toFile();
        FakeApp mmGmsApp = new FakeApp("com.google.android.gms", pm, mmDir);
        RecordingAuthenticator uidMismatchAuth = new RecordingAuthenticator();
        uidMismatchAuth.gmsAppRef = mmGmsApp;
        uidMismatchAuth.gmsProcRef = "com.google.android.gms";
        mmGmsApp.binders.put(new ComponentName("com.google.android.gms", "com.gms.GoogleAuth"), uidMismatchAuth);
        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent")));
        ActivityThread.CURRENT_APP = mmGmsApp;
        ActivityThread.CURRENT_PKG = "com.google.android.gms";
        ActivityThread.CURRENT_PROC = "com.google.android.gms";
        android.os.Process.MY_UID = 10050;
        Binder.CALLING_UID = 10050;
        setupIdentities(4000L, 3000L);
        FakeTransport trMm = new FakeTransport();
        AccountManagerAdapter gmsUidMismatch = new AccountManagerAdapter(trMm);
        gmsUidMismatch.publishD2AccountEndpointIfOwner();
        gmsUidMismatch.addAccountExplicitly(new Account("uidmm@gmail.com", "com.google"), null, null, "com.google.android.gms");
        IAccountManager ytMmEp = IAccountManager.Stub.asInterface(
                trMm.endpoints.get(gmsPersistAddr).open(
                        new D2ServiceRouter.App("com.google.android.youtube", 10100),
                        new D2ServiceRouter.Peer(10100, 6111), "account:com.google.android.gms").handle());
        // Now BMS reports GMS at UID 10051 while YouTube stays valid at UID 10100 and PM/authenticator stays 10050!
        GmsPackageTrust.IDENTITIES.put("com.google.android.gms",
                new BmsInstallationIdentity("com.google.android.gms", 10051, 1000L, 4000L, "/data/app/gms.apk", "SIG-GOOGLE"));
        Bundle mmOpt = new Bundle();
        mmOpt.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
        int bindsBeforeMm = uidMismatchAuth.getAuthTokenCalls.get();
        CapturingResponseWithLatch mm1 = new CapturingResponseWithLatch();
        ytMmEp.getAuthToken(mm1, new Account("uidmm@gmail.com", "com.google"), "oauth2-mm", false, false, mmOpt);
        boolean gotMm1 = mm1.await();
        CapturingResponseWithLatch mm2 = new CapturingResponseWithLatch();
        ytMmEp.getAuthToken(mm2, new Account("uidmm@gmail.com", "com.google"), "oauth2-mm", false, false, mmOpt);
        boolean gotMm2 = mm2.await();
        check("M8-owner-uid-mismatch-skips-token-cache",
                gotMm1 && gotMm2 && uidMismatchAuth.getAuthTokenCalls.get() == bindsBeforeMm + 2,
                "got1=" + gotMm1 + " got2=" + gotMm2 + " calls=" + (uidMismatchAuth.getAuthTokenCalls.get() - bindsBeforeMm));
        // Restore YouTube client & GMS identity
        setupIdentities(4000L, 3000L);
        ActivityThread.CURRENT_APP = ytApp;
        ActivityThread.CURRENT_PKG = "com.google.android.youtube";
        ActivityThread.CURRENT_PROC = "com.google.android.youtube";
        android.os.Process.MY_UID = 10100;
        Binder.CALLING_UID = 10100;
        Binder.THREAD_CALLING_UID.remove();
        Binder.THREAD_CALLING_PID.remove();

        tr.endpoints.remove(gmsAuthAddr);

        pm.services.put("com.google.android.gms", Collections.singletonList(
                makeAuthResolve("com.google.android.gms", 10050, "com.gms.GoogleAuth", "com.google", true,
                        "com.google.android.gms.persistent")));
        GmsD2Feature.ENABLED = true;
        setupIdentities(4000L, 3000L);

        // M6: Pre-forward validation on fresh adapter (0 cached bindings):
        // null authTokenType -> ERROR_CODE_BAD_ARGUMENTS without remote open;
        // null authToken in invalidateAuthToken -> no-op without remote open;
        // cross-user even WITH INTERACT_ACROSS_USERS_FULL -> SecurityException locally (not Account[0])!
        AccountManagerAdapter ytFresh = new AccountManagerAdapter(tr);
        int opensBeforeNullTok = tr.openCalls.get();
        CapturingResponseWithLatch nullTokResp = new CapturingResponseWithLatch();
        ytFresh.getAuthToken(nullTokResp, gAcct, null, false, false, spoof);
        check("M6-getAuthToken-null-type-rejected-locally",
                nullTokResp.await() && nullTokResp.errorCode == AccountLogic.ERROR_CODE_BAD_ARGUMENTS
                        && tr.openCalls.get() == opensBeforeNullTok,
                "code=" + nullTokResp.errorCode + " opens=" + tr.openCalls.get());
        ytFresh.invalidateAuthToken("com.google", null);
        check("M6-invalidate-null-token-noop-locally", tr.openCalls.get() == opensBeforeNullTok, "opens=" + tr.openCalls.get());
        pm.grantPerm("com.google.android.youtube", "android.permission.INTERACT_ACROSS_USERS_FULL");
        checkThrows("M6-cross-user-with-perm-still-denied-for-remote", SecurityException.class,
                () -> ytFresh.getAccountsAsUser("com.google", 10, "com.google.android.youtube"));
        pm.perms.remove("com.google.android.youtube");

        // M6: KEY_INTENT continuation with expectActivityLaunch=true delivers BOTH step1 (KEY_INTENT) and step2 (account)!
        ytActiveStub.twoStepIntentAddAccount = true;
        final List<Bundle> multiResults = Collections.synchronizedList(new ArrayList<>());
        final CountDownLatch twoStepLatch = new CountDownLatch(2);
        IAccountManagerResponse multiResp = new IAccountManagerResponse.Stub() {
            @Override public void onResult(Bundle value) { multiResults.add(value); twoStepLatch.countDown(); }
            @Override public void onError(int code, String msg) { twoStepLatch.countDown(); }
        };
        yt.addAccount(multiResp, "com.google", "oauth2", null, true, spoof);
        boolean gotTwoSteps = twoStepLatch.await(5, TimeUnit.SECONDS);
        ytActiveStub.twoStepIntentAddAccount = false;
        check("M6-key-intent-continuation-delivers-both",
                gotTwoSteps && multiResults.size() == 2
                        && multiResults.get(0).containsKey(AccountManager.KEY_INTENT)
                        && "final@gmail.com".equals(multiResults.get(1).getString(AccountManager.KEY_ACCOUNT_NAME)),
                "steps=" + multiResults.size());

        // M6: Channel dies AFTER immediate isAlive() check and before any callback -> watchdog delivers ERROR_CODE_REMOTE_EXCEPTION!
        AccountManagerAdapter ytWatch = new AccountManagerAdapter(tr);
        ytWatch.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding watchBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        ContextSwitchingStub watchStub = lastServerStub.get();
        watchStub.swallowAddAccount = true;
        CapturingResponseWithLatch deadResp = new CapturingResponseWithLatch();
        ytWatch.addAccount(deadResp, "com.google", "oauth2", null, false, spoof);
        watchBinding.alive = false;
        check("M6-post-send-channel-death-fails-closed",
                deadResp.await() && deadResp.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION
                        && ytWatch.cachedBindingCountForTest() == 0,
                "code=" + deadResp.errorCode + " cached=" + ytWatch.cachedBindingCountForTest());
        watchStub.swallowAddAccount = false;

        // M6: Channel dies AFTER KEY_INTENT (expectActivityLaunch=true) and before terminal callback -> watchdog STILL fails closed!
        AccountManagerAdapter ytWatchIntent = new AccountManagerAdapter(tr);
        ytWatchIntent.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding watchIntentBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        ContextSwitchingStub watchIntentStub = lastServerStub.get();
        watchIntentStub.intentOnlyAddAccount = true;
        final CountDownLatch gotIntentStep = new CountDownLatch(1);
        final CountDownLatch gotErrAfterIntent = new CountDownLatch(1);
        final AtomicInteger errCodeAfterIntent = new AtomicInteger(-1);
        IAccountManagerResponse intentThenDieResp = new IAccountManagerResponse.Stub() {
            @Override public void onResult(Bundle value) { if (value != null && value.containsKey(AccountManager.KEY_INTENT)) gotIntentStep.countDown(); }
            @Override public void onError(int code, String msg) { errCodeAfterIntent.set(code); gotErrAfterIntent.countDown(); }
        };
        ytWatchIntent.addAccount(intentThenDieResp, "com.google", "oauth2", null, true, spoof);
        boolean sawIntent = gotIntentStep.await(5, TimeUnit.SECONDS);
        watchIntentBinding.alive = false;
        boolean sawErrAfterIntent = gotErrAfterIntent.await(5, TimeUnit.SECONDS);
        watchIntentStub.intentOnlyAddAccount = false;
        check("M6-post-intent-channel-death-fails-closed",
                sawIntent && sawErrAfterIntent && errCodeAfterIntent.get() == AccountManager.ERROR_CODE_REMOTE_EXCEPTION,
                "sawIntent=" + sawIntent + " err=" + errCodeAfterIntent.get());

        // R5 M6: Channel dies AFTER KEY_INTENT AND Binding.close() throws AssertionError -> watchdog STILL delivers ERROR_CODE_REMOTE_EXCEPTION!
        AccountManagerAdapter ytWatchErr = new AccountManagerAdapter(tr);
        ytWatchErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding watchErrBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        watchErrBinding.failCloseWithErrorOnce.set(true);
        ContextSwitchingStub watchErrStub = lastServerStub.get();
        watchErrStub.intentOnlyAddAccount = true;
        final CountDownLatch gotIntent2 = new CountDownLatch(1);
        final CountDownLatch gotErr2 = new CountDownLatch(1);
        final AtomicInteger errCode2 = new AtomicInteger(-1);
        IAccountManagerResponse intentErrCloseResp = new IAccountManagerResponse.Stub() {
            @Override public void onResult(Bundle value) { if (value != null && value.containsKey(AccountManager.KEY_INTENT)) gotIntent2.countDown(); }
            @Override public void onError(int code, String msg) { errCode2.set(code); gotErr2.countDown(); }
        };
        ytWatchErr.addAccount(intentErrCloseResp, "com.google", "oauth2", null, true, spoof);
        boolean sawIntent2 = gotIntent2.await(5, TimeUnit.SECONDS);
        watchErrBinding.alive = false;
        boolean sawErr2 = gotErr2.await(5, TimeUnit.SECONDS);
        watchErrStub.intentOnlyAddAccount = false;
        check("M6-watchdog-close-error-still-fails-caller",
                sawIntent2 && sawErr2 && errCode2.get() == AccountManager.ERROR_CODE_REMOTE_EXCEPTION,
                "sawIntent2=" + sawIntent2 + " err=" + errCode2.get());

        // R6 M6: Immediate liveness check in watchRemoteResponse sees dead binding whose close() throws AssertionError ->
        // STILL delivers ERROR_CODE_REMOTE_EXCEPTION to caller before propagating Error!
        AccountManagerAdapter ytImmErr = new AccountManagerAdapter(tr);
        ytImmErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding immErrBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        immErrBinding.failCloseWithErrorOnce.set(true);
        ContextSwitchingStub immErrStub = lastServerStub.get();
        immErrStub.swallowAddAccount = true;
        // Mark binding dead DURING the RPC (after openRemoteEntry returns it alive) so watchRemoteResponse's immediate !alive branch runs!
        immErrStub.onAddAccountHook = () -> immErrBinding.alive = false;
        CapturingResponseWithLatch immErrResp = new CapturingResponseWithLatch();
        boolean sawImmAssertionErr = false;
        try {
            ytImmErr.addAccount(immErrResp, "com.google", "oauth2", null, false, spoof);
        } catch (AssertionError expected) {
            sawImmAssertionErr = true;
        }
        immErrStub.onAddAccountHook = null;
        immErrStub.swallowAddAccount = false;
        check("M6-watchRemoteResponse-close-error-still-fails-caller",
                sawImmAssertionErr && immErrResp.await()
                        && immErrResp.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION,
                "errThrown=" + sawImmAssertionErr + " code=" + immErrResp.errorCode);

        // R7 M6: RPC throws RuntimeException AND catch's dropRemoteBinding throws AssertionError ->
        // caller STILL receives ERROR_CODE_REMOTE_EXCEPTION via dropRemoteBindingAndFail finally!
        AccountManagerAdapter ytRpcErr = new AccountManagerAdapter(tr);
        ytRpcErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding rpcErrBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        rpcErrBinding.failCloseWithErrorOnce.set(true);
        ContextSwitchingStub rpcErrStub = lastServerStub.get();
        rpcErrStub.onAddAccountHook = () -> { throw new IllegalStateException("injected RPC throw"); };
        CapturingResponseWithLatch rpcErrResp = new CapturingResponseWithLatch();
        boolean sawRpcCloseErr = false;
        try {
            ytRpcErr.addAccount(rpcErrResp, "com.google", "oauth2", null, false, spoof);
        } catch (AssertionError expected) {
            sawRpcCloseErr = true;
        }
        rpcErrStub.onAddAccountHook = null;
        check("M6-rpc-throw-close-error-still-fails-caller",
                sawRpcCloseErr && rpcErrResp.await()
                        && rpcErrResp.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION,
                "errThrown=" + sawRpcCloseErr + " code=" + rpcErrResp.errorCode);

        // R10 M6 (Codex A4): Watchdog scheduled isAlive() throws AssertionError after KEY_INTENT continuation ->
        // caller MUST STILL receive terminal ERROR_CODE_REMOTE_EXCEPTION and binding is dropped!
        AccountManagerAdapter ytWdProbeErr = new AccountManagerAdapter(tr);
        ytWdProbeErr.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding wdProbeBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        ContextSwitchingStub wdProbeStub = lastServerStub.get();
        CountDownLatch wdProbeIntentDelivered = new CountDownLatch(1);
        CountDownLatch wdProbeTerminal = new CountDownLatch(1);
        AtomicInteger wdProbeErrCode = new AtomicInteger(-1);
        wdProbeStub.intentOnlyAddAccount = true;
        wdProbeStub.onAddAccountHook = () -> {
            // Immediate watchRemoteResponse isAlive() passes (call 0), next scheduled watchdog isAlive() throws AssertionError (call 1)!
            wdProbeBinding.failIsAliveErrorAfter.set(1);
        };
        IAccountManagerResponse wdProbeResp = new IAccountManagerResponse.Stub() {
            @Override public void onResult(Bundle value) { wdProbeIntentDelivered.countDown(); }
            @Override public void onError(int code, String msg) { wdProbeErrCode.set(code); wdProbeTerminal.countDown(); }
        };
        ytWdProbeErr.addAccount(wdProbeResp, "com.google", "oauth2", null, true, spoof);
        boolean gotWdProbeIntent = wdProbeIntentDelivered.await(3, TimeUnit.SECONDS);
        boolean gotWdProbeTerminal = wdProbeTerminal.await(3, TimeUnit.SECONDS);
        wdProbeStub.onAddAccountHook = null;
        wdProbeStub.intentOnlyAddAccount = false;
        check("M6-watchdog-isAlive-error-fails-caller",
                gotWdProbeIntent && gotWdProbeTerminal
                        && wdProbeErrCode.get() == AccountManager.ERROR_CODE_REMOTE_EXCEPTION
                        && ytWdProbeErr.cachedBindingCountForTest() == 0,
                "intent=" + gotWdProbeIntent + " term=" + gotWdProbeTerminal
                        + " code=" + wdProbeErrCode.get() + " cached=" + ytWdProbeErr.cachedBindingCountForTest());

        // R10 M6 (Codex A1): Shared-UID client (GSF sharing UID 10050 with GMS) MUST forward "com.google" and null-type
        // aggregate queries to GMS over D2 instead of reading GSF's own empty store!
        pm.addPkg("com.google.android.gsf", 10050, 34);
        pm.linkPkgSig("com.google.android.gms", "com.google.android.gsf");
        GmsPackageTrust.IDENTITIES.put("com.google.android.gsf",
                new BmsInstallationIdentity("com.google.android.gsf", 10050, 1000L, 3000L, "/data/app/gsf.apk", "SIG-GOOGLE"));
        File gsfDir = Files.createDirectory(tmpRoot.resolve("m6-gsf-shared-uid")).toFile();
        FakeApp gsfApp = new FakeApp("com.google.android.gsf", pm, gsfDir);
        ActivityThread.CURRENT_APP = gsfApp;
        ActivityThread.CURRENT_PKG = "com.google.android.gsf";
        ActivityThread.CURRENT_PROC = "com.google.android.gsf";
        android.os.Process.MY_UID = 10050;
        Binder.CALLING_UID = 10050;
        AccountManagerAdapter gsfClient = new AccountManagerAdapter(tr);
        Account[] gsfExplicit = gsfClient.getAccountsAsUser("com.google", 0, "com.google.android.gsf");
        Account[] gsfAll = gsfClient.getAccountsAsUser(null, 0, "com.google.android.gsf");
        boolean gsfSawGms = false;
        for (Account a : gsfAll) {
            if ("alice@gmail.com".equals(a.name) && "com.google".equals(a.type)) gsfSawGms = true;
        }
        check("M6-shared-uid-gsf-forwards-to-gms",
                gsfExplicit.length == 1 && "alice@gmail.com".equals(gsfExplicit[0].name) && gsfSawGms,
                "explicit=" + Arrays.toString(gsfExplicit) + " all=" + Arrays.toString(gsfAll));
        // Restore YouTube client process context!
        ActivityThread.CURRENT_APP = ytApp;
        ActivityThread.CURRENT_PKG = "com.google.android.youtube";
        ActivityThread.CURRENT_PROC = "com.google.android.youtube";
        android.os.Process.MY_UID = 10100;
        Binder.CALLING_UID = 10100;

        // R6 M6: Same-UID sibling package passed as opPackageName to getAccountsByFeatures is rejected locally with
        // SecurityException and NEVER tears down the healthy cached binding!
        pm.addPkg("com.google.android.youtube.sib2", 10100, 34);
        AccountManagerAdapter ytSib = new AccountManagerAdapter(tr);
        ytSib.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        FakeBinding healthyBinding = tr.allBindings.get(tr.allBindings.size() - 1);
        checkThrows("M6-sibling-opPackage-rejected-locally", SecurityException.class,
                () -> ytSib.getAccountsByFeatures(new CapturingResponseWithLatch(), "com.google", null, "com.google.android.youtube.sib2"));
        check("M6-sibling-opPackage-keeps-healthy-binding",
                healthyBinding.isAlive() && healthyBinding.closeCalls.get() == 0 && ytSib.cachedBindingCountForTest() == 1,
                "alive=" + healthyBinding.isAlive() + " closes=" + healthyBinding.closeCalls.get() + " cached=" + ytSib.cachedBindingCountForTest());

        // M7: Local D2 ON startUpdateCredentialsSession overwrites spoofed KEY_CALLER_UID/PID/PACKAGE!
        RecordingAuthenticator ytLocalAuth = new RecordingAuthenticator();
        ytLocalAuth.gmsAppRef = ytApp;
        ytLocalAuth.gmsProcRef = "com.google.android.youtube";
        ytApp.binders.put(new ComponentName("com.google.android.youtube", "com.yt.LocalAuth"), ytLocalAuth);
        CapturingResponseWithLatch localUpdSess = new CapturingResponseWithLatch();
        yt.startUpdateCredentialsSession(localUpdSess, ytLocalAcct, "oauth2", false, spoof);
        check("M7-local-d2-on-startUpdateCredentialsSession-stamped",
                localUpdSess.await() && localUpdSess.result != null
                        && ytLocalAuth.lastOptions.get().getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                        && "com.google.android.youtube".equals(ytLocalAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)),
                "opt=" + ytLocalAuth.lastOptions.get());

        // R15 M7 (Codex #5): D2 OFF getAuthToken() preserves main's in-place caller Bundle mutation;
        // D2 ON uses a defensive copy so caller's Bundle is untouched!
        AccountManagerAdapter ytTokOptsTest = new AccountManagerAdapter(tr);
        GmsD2Feature.ENABLED = false;
        Bundle offTokOpts = new Bundle();
        offTokOpts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
        offTokOpts.putInt(AccountManager.KEY_CALLER_UID, 99999);
        offTokOpts.putInt(AccountManager.KEY_CALLER_PID, 88888);
        CapturingResponseWithLatch offTokResp = new CapturingResponseWithLatch();
        ytTokOptsTest.getAuthToken(offTokResp, ytLocalAcct, "oauth2-off-mut", false, false, offTokOpts);
        offTokResp.await();
        check("M7-d2-off-getAuthToken-mutates-in-place",
                offTokOpts.getInt(AccountManager.KEY_CALLER_UID, -1) == 10100
                        && offTokOpts.getInt(AccountManager.KEY_CALLER_PID, -1) == android.os.Process.myPid(),
                "uid=" + offTokOpts.getInt(AccountManager.KEY_CALLER_UID, -1)
                        + " pid=" + offTokOpts.getInt(AccountManager.KEY_CALLER_PID, -1));
        GmsD2Feature.ENABLED = true;
        Bundle onTokOpts = new Bundle();
        onTokOpts.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube");
        onTokOpts.putInt(AccountManager.KEY_CALLER_UID, 99999);
        onTokOpts.putInt(AccountManager.KEY_CALLER_PID, 88888);
        CapturingResponseWithLatch onTokResp = new CapturingResponseWithLatch();
        ytTokOptsTest.getAuthToken(onTokResp, ytLocalAcct, "oauth2-on-copy", false, false, onTokOpts);
        onTokResp.await();
        check("M7-d2-on-getAuthToken-defensive-copy",
                onTokOpts.getInt(AccountManager.KEY_CALLER_UID, -1) == 99999
                        && onTokOpts.getInt(AccountManager.KEY_CALLER_PID, -1) == 88888,
                "uid=" + onTokOpts.getInt(AccountManager.KEY_CALLER_UID, -1)
                        + " pid=" + onTokOpts.getInt(AccountManager.KEY_CALLER_PID, -1));

        // R5 M7: Local D2 ON finishSessionAsUser overwrites spoofed KEY_ANDROID_PACKAGE_NAME & KEY_ACCOUNT_TYPE in appInfo;
        // whereas D2 OFF preserves main's merged appInfo KEY_ACCOUNT_TYPE!
        CapturingResponseWithLatch localStartSess = new CapturingResponseWithLatch();
        yt.startAddAccountSession(localStartSess, "com.yt.local", "oauth2", null, false, spoof);
        Bundle localSealed = localStartSess.await() && localStartSess.result != null
                ? localStartSess.result.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE) : null;
        Bundle spoofAppInfoLocal = new Bundle();
        spoofAppInfoLocal.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.evil.spoof");
        spoofAppInfoLocal.putString(AccountManager.KEY_ACCOUNT_TYPE, "com.evil.type");
        CapturingResponseWithLatch localFinOn = new CapturingResponseWithLatch();
        yt.finishSessionAsUser(localFinOn, localSealed, false, spoofAppInfoLocal, 0);
        check("M7-local-d2-on-finishSession-overwrites-pkg-and-type",
                localFinOn.await() && localFinOn.result != null
                        && "com.google.android.youtube".equals(ytLocalAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME))
                        && "com.yt.local".equals(ytLocalAuth.lastOptions.get().getString(AccountManager.KEY_ACCOUNT_TYPE)),
                "opt=" + ytLocalAuth.lastOptions.get());

        GmsD2Feature.ENABLED = false;
        CapturingResponseWithLatch localFinOff = new CapturingResponseWithLatch();
        yt.finishSessionAsUser(localFinOff, localSealed, false, spoofAppInfoLocal, 0);
        check("M7-local-d2-off-finishSession-preserves-main-appinfo",
                localFinOff.await() && localFinOff.result != null
                        && "com.evil.type".equals(ytLocalAuth.lastOptions.get().getString(AccountManager.KEY_ACCOUNT_TYPE)),
                "opt=" + ytLocalAuth.lastOptions.get());
        GmsD2Feature.ENABLED = true;

        // R5 M7: Local D2 ON getAuthToken with same-UID sibling package overwrites KEY_ANDROID_PACKAGE_NAME to own pkg!
        pm.addPkg("com.google.android.youtube.sibling", 10100, 34);
        Bundle siblingOpt = new Bundle();
        siblingOpt.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, "com.google.android.youtube.sibling");
        CapturingResponseWithLatch localSibTok = new CapturingResponseWithLatch();
        yt.getAuthToken(localSibTok, ytLocalAcct, "oauth2-sib", false, false, siblingOpt);
        check("M7-local-d2-on-getAuthToken-overwrites-sibling-pkg",
                localSibTok.await() && localSibTok.result != null
                        && "com.google.android.youtube".equals(ytLocalAuth.lastOptions.get().getString(AccountManager.KEY_ANDROID_PACKAGE_NAME)),
                "opt=" + ytLocalAuth.lastOptions.get());

        // D2 OFF contract: invalidateAuthToken(null, "tok") throws NullPointerException (matching main & AOSP 17)!
        GmsD2Feature.ENABLED = false;
        checkThrows("D2-OFF-invalidateAuthToken-null-type-npe", NullPointerException.class,
                () -> yt.invalidateAuthToken(null, "tok"));
        GmsD2Feature.ENABLED = true;

        // M6: Remote unavailable -> fail-closed ERROR_CODE_REMOTE_EXCEPTION on ALL async methods (zero local binds!)
        tr.failOpen = true;
        ytActiveStub.throwRemote = true;
        int ytLocalBindsBefore = ytApp.localBinds.get();

        CapturingResponseWithLatch fAdd = new CapturingResponseWithLatch();
        yt.addAccount(fAdd, "com.google", "oauth2", null, false, spoof);
        check("M6-failclosed-addAccount", fAdd.await()
                && fAdd.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION
                && "remote account owner unavailable".equals(fAdd.errorMessage),
                "code=" + fAdd.errorCode + " msg=" + fAdd.errorMessage);

        CapturingResponseWithLatch fAddU = new CapturingResponseWithLatch();
        yt.addAccountAsUser(fAddU, "com.google", "oauth2", null, false, spoof, 0);
        check("M6-failclosed-addAccountAsUser", fAddU.await() && fAddU.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "code=" + fAddU.errorCode);

        CapturingResponseWithLatch fStart = new CapturingResponseWithLatch();
        yt.startAddAccountSession(fStart, "com.google", "oauth2", null, false, spoof);
        check("M6-failclosed-startAddAccountSession", fStart.await() && fStart.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "code=" + fStart.errorCode);

        CapturingResponseWithLatch fUpd = new CapturingResponseWithLatch();
        yt.updateCredentials(fUpd, gAcct, "oauth2", false, spoof);
        check("M6-failclosed-updateCredentials", fUpd.await() && fUpd.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "code=" + fUpd.errorCode);

        CapturingResponseWithLatch fConf = new CapturingResponseWithLatch();
        yt.confirmCredentialsAsUser(fConf, gAcct, spoof, false, 0);
        check("M6-failclosed-confirmCredentials", fConf.await() && fConf.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "code=" + fConf.errorCode);

        CapturingResponseWithLatch fFin = new CapturingResponseWithLatch();
        yt.finishSessionAsUser(fFin, sealed, false, null, 0);
        check("M6-failclosed-finishSession", fFin.await() && fFin.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "code=" + fFin.errorCode);

        CapturingResponseWithLatch fTok = new CapturingResponseWithLatch();
        yt.getAuthToken(fTok, gAcct, "oauth2", false, false, spoof);
        check("M6-failclosed-getAuthToken", fTok.await() && fTok.errorCode == AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "code=" + fTok.errorCode);

        check("M6-zero-local-fallthrough", ytApp.localBinds.get() == ytLocalBindsBefore, "localBinds=" + ytApp.localBinds.get());

        Account[] emptyOnFail = yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M6-list-empty-on-unavailable", emptyOnFail.length == 0, "len=" + emptyOnFail.length);

        // M5: D2 OFF closes all cached bindings
        tr.failOpen = false;
        yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-cached-before-off", yt.cachedBindingCountForTest() == 1, "cached=" + yt.cachedBindingCountForTest());
        GmsD2Feature.ENABLED = false;
        yt.getAccountsAsUser("com.google", 0, "com.google.android.youtube");
        check("M5-d2-off-flushes-bindings", yt.cachedBindingCountForTest() == 0, "cached=" + yt.cachedBindingCountForTest());
    }

    private static void testM8_TokenCache6TupleAndVisibility(Path tmpRoot) throws Exception {
        // Test AccountLogic directly for M8 (6-tuple isolation, null/unproven BMS fail-closed, mid-flight stamp recheck,
        // custom-token visibility gate, packageSignatureMatch uid guard, sessionAuthUid on checkKeyIntent).
        final AtomicInteger curUid = new AtomicInteger(10050);
        final AtomicReference<String> ownerId = new AtomicReference<>("gms:10050:1:1:/a:SIG");
        final Map<String, String> callerIds = new HashMap<>();
        callerIds.put("com.caller.a", "a:10100:1:1:/a:SIG");
        callerIds.put("com.caller.b", "b:10101:1:1:/b:SIG");
        final Map<String, Integer> pkgUids = new HashMap<>();
        pkgUids.put("com.google.android.gms", 10050);
        pkgUids.put("com.caller.a", 10100);
        pkgUids.put("com.caller.b", 10101);
        pkgUids.put("com.invisible", 10200);
        final Set<String> pkgSigMatches = new HashSet<>();
        pkgSigMatches.add("com.google.android.gms|com.caller.a");
        pkgSigMatches.add("com.google.android.gms|com.caller.b");
        final AtomicInteger authBinds = new AtomicInteger(0);
        final AtomicInteger lastCheckKeyIntentUid = new AtomicInteger(-1);
        final AtomicReference<Runnable> beforeResultHook = new AtomicReference<>();
        final AtomicBoolean d2BridgeEnabled = new AtomicBoolean(true);
        final AtomicBoolean localAuthOwner = new AtomicBoolean(true);

        AccountLogic.Authenticator gmsAuth = new AccountLogic.Authenticator("com.google", "com.google.android.gms", 10050, true, null);
        AccountLogic.Host host = new AccountLogic.Host() {
            @Override public int callingUid() { return curUid.get(); }
            @Override public int callingPid() { return 1; }
            @Override public int userId() { return 0; }
            @Override public boolean callerHasPermission(String p) { return false; }
            @Override public int packageUid(String pkg) { return pkgUids.getOrDefault(pkg, -1); }
            @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
            @Override public int packageTargetSdk(String pkg) { return 34; }
            @Override public boolean signatureMatch(int a, int b) { return false; } // force packageSignatureMatch path!
            @Override public boolean d2AccountBridgeEnabled() { return d2BridgeEnabled.get(); }
            @Override public boolean isLocalAuthenticatorOwner(AccountLogic.Authenticator a) { return localAuthOwner.get(); }
            @Override public boolean packageSignatureMatch(String a, String b) { return pkgSigMatches.contains(a + "|" + b); }
            @Override public String callerIdentityKey(String pkg) { return callerIds.get(pkg); }
            @Override public String ownerIdentityKey(String type) { return ownerId.get(); }
            @Override public String ownPackageName() { return "com.google.android.gms"; }
            @Override public List<AccountLogic.Authenticator> authenticators() { return Collections.singletonList(gmsAuth); }
            @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
            @Override public byte[] load() { return null; }
            @Override public boolean save(byte[] d) { return true; }
            @Override public long storeGeneration() { return -1; }
            @Override public Object lockStore() { return new Object(); }
            @Override public void unlockStore(Object t) {}
            @Override public void notifyPackage(String p) {}
            @Override public void sendAccountsChanged() {}
            @Override public void sendAccountRemoved(String p, String n, String t) {}
            @Override public void invalidateAccountsCache() {}
            @Override public void invalidateUserDataCache() {}
            @Override public long currentTimeMillis() { return 1000L; }
            @Override public String newAccessId() { return "id-1"; }
            @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) {
                authBinds.incrementAndGet();
                s.connected("auth", "resp");
                return true;
            }
            @Override public void unbindAuthenticator(AccountLogic.Session s) {}
            @Override public void scheduleTimeout(AccountLogic.Session s) {}
            @Override public void cancelTimeout(AccountLogic.Session s) {}
            @Override public void logPartial(String m) {}
        };

        AccountLogic logic = new AccountLogic(host);
        AccountLogic.Acct acct = new AccountLogic.Acct("alice@gmail.com", "com.google", null);
        curUid.set(10050);
        check("M8-add-acct", logic.addAccountExplicitly(acct, null, null, null, "com.google.android.gms"), "add failed");

        class SimpleResult implements AccountLogic.Result {
            final Map<String, Object> m = new HashMap<>();
            @Override public boolean containsKey(String k) { return m.containsKey(k); }
            @Override public String getString(String k) { return (String) m.get(k); }
            @Override public boolean getBoolean(String k, boolean d) { return m.containsKey(k) ? (Boolean) m.get(k) : d; }
            @Override public int getInt(String k, int d) { return m.containsKey(k) ? (Integer) m.get(k) : d; }
            @Override public long getLong(String k, long d) { return m.containsKey(k) ? (Long) m.get(k) : d; }
            @Override public void putString(String k, String v) { m.put(k, v); }
            @Override public void putBoolean(String k, boolean v) { m.put(k, v); }
            @Override public void putLong(String k, long v) { m.put(k, v); }
            @Override public void putAccounts(String k, List<AccountLogic.Acct> a) { m.put(k, a); }
            @Override public void remove(String k) { m.remove(k); }
            @Override public boolean checkKeyIntent(int authUid) { lastCheckKeyIntentUid.set(authUid); return true; }
            @Override public boolean sealSessionBundle(String t) { return true; }
            @Override public AccountLogic.Result newResult() { return new SimpleResult(); }
        }
        class SimpleResp implements AccountLogic.Response, AccountLogic.ResultFactory {
            AccountLogic.Result res;
            int err = -1;
            String msg;
            @Override public void onResult(AccountLogic.Result r) { res = r; }
            @Override public void onError(int c, String m) { err = c; msg = m; }
            @Override public AccountLogic.Result newResult() { return new SimpleResult(); }
        }

        // M8: D2 OFF parity -> packageSignatureMatch fallback and custom-token visibility gate are BOTH disabled (exact main behavior)!
        d2BridgeEnabled.set(false);
        check("M8-d2-off-no-pkg-sig-match",
                logic.resolveAccountVisibility(acct, "com.caller.a") == AccountLogic.VISIBILITY_USER_MANAGED_NOT_VISIBLE,
                "vis=" + logic.resolveAccountVisibility(acct, "com.caller.a"));
        curUid.set(10200);
        callerIds.put("com.invisible", "inv:10200:1:1:/i:SIGI");
        int bindsBeforeOffInv = authBinds.get();
        SimpleResp offInvResp = new SimpleResp();
        logic.getAuthToken(offInvResp, acct, "oauth2", false, false, "com.invisible", false, (a, r) -> {});
        check("M8-d2-off-no-visibility-gate", offInvResp.err == -1 && authBinds.get() == bindsBeforeOffInv + 1,
                "err=" + offInvResp.err + " binds=" + authBinds.get());

        // M8: D2 ON -> packageSignatureMatch makes caller.a visible even when signatureMatch(uid, uid) is false
        d2BridgeEnabled.set(true);
        check("M8-pkg-sig-match-visible", logic.resolveAccountVisibility(acct, "com.caller.a") == AccountLogic.VISIBILITY_USER_MANAGED_VISIBLE,
                "vis=" + logic.resolveAccountVisibility(acct, "com.caller.a"));
        // M8: invisible non-owner caller rejected by getAuthToken visibility gate before bind!
        curUid.set(10200);
        int bindsBeforeInv = authBinds.get();
        SimpleResp invResp = new SimpleResp();
        logic.getAuthToken(invResp, acct, "oauth2", false, false, "com.invisible", false, (a, r) -> {});
        check("M8-invisible-caller-rejected", invResp.err == AccountLogic.ERROR_CODE_CANCELED && authBinds.get() == bindsBeforeInv,
                "err=" + invResp.err + " binds=" + authBinds.get());

        // M7: checkKeyIntent receives authenticator's auth.uid (10050) even when callingUid() is peer 10100!
        curUid.set(10100);
        SimpleResp rA1 = new SimpleResp();
        AccountLogic.Run returnTokenA = (a, r) -> {
            Runnable h = beforeResultHook.get();
            if (h != null) h.run();
            SimpleResult sr = new SimpleResult();
            sr.putString(AccountLogic.KEY_ACCOUNT_NAME, "alice@gmail.com");
            sr.putString(AccountLogic.KEY_ACCOUNT_TYPE, "com.google");
            sr.putString(AccountLogic.KEY_AUTHTOKEN, "shared-tok");
            sr.putLong(AccountLogic.KEY_CUSTOM_TOKEN_EXPIRY, 99999L);
            // Call Session.onResult directly through reflection/session? We capture session via bindAuthenticator!
        };
        // Better: use a custom Host that passes session to callback!
        final AtomicReference<AccountLogic.Session> lastSession = new AtomicReference<>();
        AccountLogic logic2 = new AccountLogic(new AccountLogic.Host() {
            @Override public int callingUid() { return curUid.get(); }
            @Override public int callingPid() { return 1; }
            @Override public int userId() { return 0; }
            @Override public boolean callerHasPermission(String p) { return false; }
            @Override public int packageUid(String pkg) { return pkgUids.getOrDefault(pkg, -1); }
            @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
            @Override public int packageTargetSdk(String pkg) { return 34; }
            @Override public boolean signatureMatch(int a, int b) { return false; }
            @Override public boolean d2AccountBridgeEnabled() { return d2BridgeEnabled.get(); }
            @Override public boolean isLocalAuthenticatorOwner(AccountLogic.Authenticator a) { return localAuthOwner.get(); }
            @Override public boolean packageSignatureMatch(String a, String b) { return pkgSigMatches.contains(a + "|" + b); }
            @Override public String callerIdentityKey(String pkg) { return callerIds.get(pkg); }
            @Override public String ownerIdentityKey(String type) { return ownerId.get(); }
            @Override public String ownPackageName() { return "com.google.android.gms"; }
            @Override public List<AccountLogic.Authenticator> authenticators() { return Collections.singletonList(gmsAuth); }
            @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
            @Override public byte[] load() { return null; }
            @Override public boolean save(byte[] d) { return true; }
            @Override public long storeGeneration() { return -1; }
            @Override public Object lockStore() { return new Object(); }
            @Override public void unlockStore(Object t) {}
            @Override public void notifyPackage(String p) {}
            @Override public void sendAccountsChanged() {}
            @Override public void sendAccountRemoved(String p, String n, String t) {}
            @Override public void invalidateAccountsCache() {}
            @Override public void invalidateUserDataCache() {}
            @Override public long currentTimeMillis() { return 1000L; }
            @Override public String newAccessId() { return "id-2"; }
            @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) {
                authBinds.incrementAndGet();
                lastSession.set(s);
                s.connected("auth", s);
                return true;
            }
            @Override public void unbindAuthenticator(AccountLogic.Session s) {}
            @Override public void scheduleTimeout(AccountLogic.Session s) {}
            @Override public void cancelTimeout(AccountLogic.Session s) {}
            @Override public void logPartial(String m) {}
        });
        curUid.set(10050);
        logic2.addAccountExplicitly(acct, null, null, null, "com.google.android.gms");

        AccountLogic.Run deliverToken = (a, respObj) -> {
            Runnable h = beforeResultHook.get();
            if (h != null) h.run();
            SimpleResult sr = new SimpleResult();
            sr.putString(AccountLogic.KEY_ACCOUNT_NAME, "alice@gmail.com");
            sr.putString(AccountLogic.KEY_ACCOUNT_TYPE, "com.google");
            sr.putString(AccountLogic.KEY_AUTHTOKEN, "tok-same");
            sr.putLong(AccountLogic.KEY_CUSTOM_TOKEN_EXPIRY, 99999L);
            ((AccountLogic.Session) respObj).onResult(sr);
        };

        // Caller A gets token -> cached under A's 6-tuple; checkKeyIntent gets auth.uid 10050 (not 10100)!
        curUid.set(10100);
        SimpleResp rA = new SimpleResp();
        logic2.getAuthToken(rA, acct, "oauth2", false, false, "com.caller.a", false, deliverToken);
        check("M7-session-checkKeyIntent-authUid", lastCheckKeyIntentUid.get() == 10050, "got=" + lastCheckKeyIntentUid.get());

        // Caller B gets token -> cached under B's 6-tuple
        curUid.set(10101);
        SimpleResp rB = new SimpleResp();
        logic2.getAuthToken(rB, acct, "oauth2", false, false, "com.caller.b", false, deliverToken);

        // Invalidate ONLY caller A -> caller A misses cache, caller B STILL hits cache!
        logic2.invalidateAuthTokenForCaller("com.google", "tok-same", "com.caller.a");
        int bindsBeforeB = authBinds.get();
        SimpleResp rB2 = new SimpleResp();
        logic2.getAuthToken(rB2, acct, "oauth2", false, false, "com.caller.b", false, deliverToken);
        check("M8-invalidate-A-keeps-B", authBinds.get() == bindsBeforeB && "tok-same".equals(rB2.res.getString(AccountLogic.KEY_AUTHTOKEN)),
                "binds=" + authBinds.get());

        curUid.set(10100);
        int bindsBeforeA2 = authBinds.get();
        SimpleResp rA2 = new SimpleResp();
        logic2.getAuthToken(rA2, acct, "oauth2", false, false, "com.caller.a", false, deliverToken);
        check("M8-invalidate-A-evicted-A", authBinds.get() == bindsBeforeA2 + 1, "binds=" + authBinds.get());

        // R6 M8: Owner app local invalidateAuthToken under D2 ON clears owner's own custom token while PRESERVING peer B's token!
        callerIds.put("com.google.android.gms", "gms:10050:1:1:/a:SIG");
        curUid.set(10050);
        SimpleResp rOwn = new SimpleResp();
        logic2.getAuthToken(rOwn, acct, "oauth2", false, false, "com.google.android.gms", false, deliverToken);
        logic2.invalidateAuthToken("com.google", "tok-same");
        int bindsBeforePeerB = authBinds.get();
        curUid.set(10101);
        SimpleResp rPeerBAfterLocalInv = new SimpleResp();
        logic2.getAuthToken(rPeerBAfterLocalInv, acct, "oauth2", false, false, "com.caller.b", false, deliverToken);
        check("M8-local-invalidate-preserves-peer-token",
                authBinds.get() == bindsBeforePeerB && "tok-same".equals(rPeerBAfterLocalInv.res.getString(AccountLogic.KEY_AUTHTOKEN)),
                "binds=" + authBinds.get() + " before=" + bindsBeforePeerB);
        curUid.set(10100);

        // M8: Mid-flight install-gen change during getAuthToken -> skips cache write!
        callerIds.put("com.caller.a", "a:10100:1:2:/a:SIG");
        beforeResultHook.set(() -> callerIds.put("com.caller.a", "a:10100:1:3:/a:SIG"));
        SimpleResp rRace = new SimpleResp();
        logic2.getAuthToken(rRace, acct, "oauth2", false, false, "com.caller.a", false, deliverToken);
        beforeResultHook.set(null);
        // If mid-flight write was skipped, calling with gen 2 OR gen 3 must both miss cache!
        callerIds.put("com.caller.a", "a:10100:1:2:/a:SIG");
        int bindsBeforeGen2 = authBinds.get();
        logic2.getAuthToken(new SimpleResp(), acct, "oauth2", false, false, "com.caller.a", false, deliverToken);
        check("M8-midflight-stamp-mismatch-not-cached", authBinds.get() == bindsBeforeGen2 + 1, "poisoned gen2 cache!");

        // M8: Unproven identity (null) -> fail-closed: skips cache read & write!
        callerIds.put("com.caller.a", null);
        int bindsUnproven = authBinds.get();
        Throwable unprovenErr = null;
        try {
            logic2.getAuthToken(new SimpleResp(), acct, "oauth2", false, false, "com.caller.a", false, deliverToken);
            logic2.getAuthToken(new SimpleResp(), acct, "oauth2", false, false, "com.caller.a", false, deliverToken);
        } catch (RuntimeException e) {
            unprovenErr = e;
        }
        check("M8-null-identity-failclosed-no-cache",
                unprovenErr == null && authBinds.get() == bindsUnproven + 2,
                "err=" + unprovenErr + " binds=" + (authBinds.get() - bindsUnproven));
        callerIds.put("com.caller.a", "a:10100:1:2:/a:SIG");

        // M8: invalidateAuthTokenForCaller refuses non-local authenticator
        callerIds.put("com.caller.b", "b:10101:1:1:/b:SIG");
        localAuthOwner.set(false);
        logic2.invalidateAuthTokenForCaller("com.google", "tok-same", "com.caller.b");
        localAuthOwner.set(true);
        curUid.set(10101);
        int bindsAfterNonLocalInv = authBinds.get();
        SimpleResp rBStillCached = new SimpleResp();
        logic2.getAuthToken(rBStillCached, acct, "oauth2", false, false, "com.caller.b", false, deliverToken);
        check("M8-invalidate-non-local-owner-noop", authBinds.get() == bindsAfterNonLocalInv,
                "binds=" + authBinds.get());

        // M7: D2 OFF parity -> sessionAuthUid() returns callback-time uid() (matching main), NOT auth.uid!
        d2BridgeEnabled.set(false);
        curUid.set(10100);
        lastCheckKeyIntentUid.set(-1);
        SimpleResp rOffKey = new SimpleResp();
        logic2.getAuthToken(rOffKey, acct, "oauth2-off", false, false, "com.caller.a", false, deliverToken);
        check("M7-d2-off-session-checkKeyIntent-callback-uid", lastCheckKeyIntentUid.get() == 10100,
                "got=" + lastCheckKeyIntentUid.get());

        // R25 Codex-A1b: D2 OFF custom token cache uses exact main NUL-delimited String key (even with embedded NUL);
        // D2 ON uses structured 6-tuple TokenKey (no NUL collision)!
        {
            d2BridgeEnabled.set(false);
            curUid.set(10100);
            AccountLogic.Acct nulAcct1 = new AccountLogic.Acct("alice", "com.google", null);
            AccountLogic.Acct nulAcct2 = new AccountLogic.Acct("alice\u0000tok", "com.google", null);
            int bindsBeforeNulOff = authBinds.get();
            final AtomicReference<AccountLogic.Acct> curNulAcct = new AtomicReference<>();
            AccountLogic.Run deliverNul = (a, r) -> {
                AccountLogic.Acct cur = curNulAcct.get();
                SimpleResult sr = new SimpleResult();
                sr.putString(AccountLogic.KEY_ACCOUNT_NAME, cur.name);
                sr.putString(AccountLogic.KEY_ACCOUNT_TYPE, cur.type);
                sr.putString(AccountLogic.KEY_AUTHTOKEN, "nul-off-tok");
                sr.putLong(AccountLogic.KEY_CUSTOM_TOKEN_EXPIRY, 99999L);
                lastSession.get().onResult(sr);
            };
            SimpleResp rNul1 = new SimpleResp();
            curNulAcct.set(nulAcct1);
            logic2.getAuthToken(rNul1, nulAcct1, "tok\u0000sub", false, false, "com.caller.a", false, deliverNul);
            SimpleResp rNul2 = new SimpleResp();
            curNulAcct.set(nulAcct2);
            logic2.getAuthToken(rNul2, nulAcct2, "sub", false, false, "com.caller.a", false, deliverNul);
            check("M8-d2-off-legacy-nul-token-key-parity",
                    authBinds.get() == bindsBeforeNulOff + 1
                            && rNul2.res != null
                            && "nul-off-tok".equals(rNul2.res.getString(AccountLogic.KEY_AUTHTOKEN)),
                    "binds=" + (authBinds.get() - bindsBeforeNulOff) + " res2=" + rNul2.res);
            // R3 B-item: Verify invalidateAuthToken evicts the D2 OFF NUL-delimited cache entry!
            logic2.invalidateAuthToken("com.google", "nul-off-tok");
            SimpleResp rNulAfterInv = new SimpleResp();
            curNulAcct.set(nulAcct2);
            logic2.getAuthToken(rNulAfterInv, nulAcct2, "sub", false, false, "com.caller.a", false, deliverNul);
            check("M8-d2-off-legacy-nul-token-invalidate-evicts",
                    authBinds.get() == bindsBeforeNulOff + 2,
                    "binds=" + (authBinds.get() - bindsBeforeNulOff));
            // Under D2 ON, structured 6-tuple TokenKey separates (name="alice", type="tok\0sub") from (name="alice\0tok", type="sub")!
            d2BridgeEnabled.set(true);
            curUid.set(10050);
            logic2.addAccountExplicitly(nulAcct1, "p", null, null, "com.google.android.gms");
            logic2.addAccountExplicitly(nulAcct2, "p", null, null, "com.google.android.gms");
            curUid.set(10100);
            int bindsBeforeNulOn = authBinds.get();
            SimpleResp rNulOn1 = new SimpleResp();
            curNulAcct.set(nulAcct1);
            logic2.getAuthToken(rNulOn1, nulAcct1, "tok\u0000sub", false, false, "com.caller.a", false, deliverNul);
            SimpleResp rNulOn2 = new SimpleResp();
            curNulAcct.set(nulAcct2);
            logic2.getAuthToken(rNulOn2, nulAcct2, "sub", false, false, "com.caller.a", false, deliverNul);
            check("M8-d2-on-structured-token-key-no-nul-collision",
                    authBinds.get() == bindsBeforeNulOn + 2,
                    "binds=" + (authBinds.get() - bindsBeforeNulOn));
        }

        // R25 Codex-A2: Under D2 ON, a shared-UID foreign package (e.g. GSF sharing GMS UID 10050) explicitly set
        // to VISIBILITY_NOT_VISIBLE MUST NOT see the account in getAccountsAsUser / getAccountsByTypeForPackage,
        // AND MUST NOT obtain persisted non-custom tokens OR custom tokens in getAuthToken!
        // Also a different-UID package sharing UID with a GMS-signed pkg cannot leverage UID-level signatureMatch!
        {
            d2BridgeEnabled.set(true);
            AccountLogic.Authenticator nonCustomGmsAuth = new AccountLogic.Authenticator(
                    "com.google.noncustom", "com.google.android.gms", 10050, false, "info-nc");
            Map<String, Integer> r25Uids = new HashMap<>(pkgUids);
            r25Uids.put("com.google.android.gms", 10050);
            r25Uids.put("com.google.android.gsf", 10050); // shared UID with GMS!
            r25Uids.put("com.bad.piggyback", 10300);      // shares UID 10300 with a GMS-signed pkg, itself NOT signed by GMS!
            AtomicInteger r25CurUid = new AtomicInteger(10050);
            final byte[][] r25Store = new byte[1][];
            final long[] r25Gen = new long[]{-1L};
            AccountLogic r25Logic = new AccountLogic(new AccountLogic.Host() {
                @Override public int callingUid() { return r25CurUid.get(); }
                @Override public int callingPid() { return 1; }
                @Override public int userId() { return 0; }
                @Override public boolean callerHasPermission(String p) { return false; }
                @Override public int packageUid(String pkg) { return r25Uids.getOrDefault(pkg, -1); }
                @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
                @Override public int packageTargetSdk(String pkg) { return 34; }
                // Simulate SigningLogic.checkUidSignatures returning true for UID 10300 (due to another pkg in UID 10300)
                @Override public boolean signatureMatch(int a, int b) { return a == 10050 && (b == 10050 || b == 10300); }
                @Override public boolean d2AccountBridgeEnabled() { return d2BridgeEnabled.get(); }
                @Override public boolean packageSignatureMatch(String a, String b) {
                    return "com.google.android.gms".equals(a) && "com.google.android.gsf".equals(b);
                }
                @Override public List<AccountLogic.Authenticator> authenticators() { return Collections.singletonList(nonCustomGmsAuth); }
                @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
                @Override public byte[] load() { return r25Store[0]; }
                @Override public boolean save(byte[] d) { r25Store[0] = d; r25Gen[0]++; return true; }
                @Override public long storeGeneration() { return r25Gen[0]; }
                @Override public Object lockStore() { return new Object(); }
                @Override public void unlockStore(Object t) {}
                @Override public void notifyPackage(String p) {}
                @Override public void sendAccountsChanged() {}
                @Override public void sendAccountRemoved(String p, String n, String t) {}
                @Override public void invalidateAccountsCache() {}
                @Override public void invalidateUserDataCache() {}
                @Override public long currentTimeMillis() { return 1000L; }
                @Override public String newAccessId() { return "id-r25"; }
                @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
                @Override public void unbindAuthenticator(AccountLogic.Session s) {}
                @Override public void scheduleTimeout(AccountLogic.Session s) {}
                @Override public void cancelTimeout(AccountLogic.Session s) {}
                @Override public void logPartial(String m) {}
            });
            AccountLogic.Acct ncAcct = new AccountLogic.Acct("secret@gmail.com", "com.google.noncustom", null);
            r25CurUid.set(10050);
            r25Logic.addAccountExplicitly(ncAcct, "pw", null, null, "com.google.android.gms");
            r25Logic.setAuthToken(ncAcct, "persisted-scope", "SECRET-PERSISTED-TOKEN");
            // Explicitly hide from shared-UID GSF!
            r25Logic.setAccountVisibility(ncAcct, "com.google.android.gsf", AccountLogic.VISIBILITY_NOT_VISIBLE);
            // 1) Shared-UID GSF MUST NOT see the hidden account in getAccountsAsUser or getAccountsByTypeForPackage!
            List<AccountLogic.Acct> gsfList = r25Logic.getAccountsAsUser("com.google.noncustom", 0, "com.google.android.gsf");
            List<AccountLogic.Acct> gsfByPkg = r25Logic.getAccountsByTypeForPackage("com.google.noncustom", "com.google.android.gsf", "com.google.android.gsf");
            check("M8-shared-uid-hidden-account-excluded-from-list",
                    gsfList.isEmpty() && gsfByPkg.isEmpty(),
                    "list=" + gsfList.size() + " byPkg=" + gsfByPkg.size());
            // 2) Shared-UID GSF MUST NOT obtain the persisted non-custom token!
            SimpleResp gsfNcResp = new SimpleResp();
            r25Logic.getAuthToken(gsfNcResp, ncAcct, "persisted-scope", false, false, "com.google.android.gsf", false, (a, r) -> {});
            check("M8-shared-uid-hidden-noncustom-token-denied",
                    gsfNcResp.err == AccountLogic.ERROR_CODE_CANCELED && gsfNcResp.res == null,
                    "err=" + gsfNcResp.err + " res=" + gsfNcResp.res);
            // 3) Owner GMS itself STILL sees the account and gets the persisted token!
            List<AccountLogic.Acct> gmsOwnList = r25Logic.getAccountsAsUser("com.google.noncustom", 0, "com.google.android.gms");
            SimpleResp gmsOwnResp = new SimpleResp();
            r25Logic.getAuthToken(gmsOwnResp, ncAcct, "persisted-scope", false, false, "com.google.android.gms", false, (a, r) -> {});
            check("M8-own-gms-still-gets-list-and-noncustom-token",
                    gmsOwnList.size() == 1 && gmsOwnResp.err == -1 && gmsOwnResp.res != null
                            && "SECRET-PERSISTED-TOKEN".equals(gmsOwnResp.res.getString(AccountLogic.KEY_AUTHTOKEN)),
                    "list=" + gmsOwnList.size() + " err=" + gmsOwnResp.err);
            // 4) Foreign UID 10300 whose UID matches signatureMatch(10050,10300) via another pkg, but com.bad.piggyback
            //    itself does NOT pass packageSignatureMatch -> MUST NOT see account or obtain persisted token!
            r25CurUid.set(10300);
            List<AccountLogic.Acct> piggyList = r25Logic.getAccountsAsUser("com.google.noncustom", 0, "com.bad.piggyback");
            SimpleResp piggyResp = new SimpleResp();
            r25Logic.getAuthToken(piggyResp, ncAcct, "persisted-scope", false, false, "com.bad.piggyback", false, (a, r) -> {});
            check("M8-uid-sig-piggyback-pkg-denied-list-and-noncustom-token",
                    piggyList.isEmpty() && piggyResp.err == AccountLogic.ERROR_CODE_CANCELED
                            && "account not visible to caller".equals(piggyResp.msg)
                            && piggyResp.res == null,
                    "list=" + piggyList.size() + " err=" + piggyResp.err + " msg=" + piggyResp.msg + " res=" + piggyResp.res);
            // 5) R3 Item 6 (GLM): Even when explicitly granted VISIBILITY_VISIBLE (verified visible in list!),
            //    a non-GMS-signed pkg sharing UID 10300 with a GMS-signed pkg MUST pass visibility gate,
            //    skip persisted token because !permissionGranted (package-exact packageSignatureMatch==false),
            //    and fail at GrantCredentialsPermissionActivity ("canceled"), NEVER receiving SECRET-PERSISTED-TOKEN!
            r25CurUid.set(10050);
            r25Logic.setAccountVisibility(ncAcct, "com.bad.piggyback", AccountLogic.VISIBILITY_VISIBLE);
            r25CurUid.set(10300);
            List<AccountLogic.Acct> piggyVisList = r25Logic.getAccountsAsUser("com.google.noncustom", 0, "com.bad.piggyback");
            SimpleResp piggyVisResp = new SimpleResp();
            r25Logic.getAuthToken(piggyVisResp, ncAcct, "persisted-scope", false, false, "com.bad.piggyback", false, (a, r) -> {});
            check("M8-uid-sig-piggyback-even-visible-denied-noncustom-token",
                    piggyVisList.size() == 1
                            && piggyVisResp.err == AccountLogic.ERROR_CODE_CANCELED
                            && "canceled".equals(piggyVisResp.msg)
                            && piggyVisResp.res == null,
                    "visList=" + piggyVisList.size() + " err=" + piggyVisResp.err
                            + " msg=" + piggyVisResp.msg + " res=" + piggyVisResp.res);

            // 5b) R3 Item 1 (Codex A2): Visibility check and persisted non-custom token read MUST use a SINGLE
            //     synchronized(lock) + SINGLE ensureLoaded() snapshot! If the owner hides the account and writes
            //     a new persisted token after the first load, the peer MUST NOT see the hidden new token!
            final byte[][] snapV1 = new byte[1][];
            final byte[][] snapV2 = new byte[1][];
            final byte[][] activeSnap = new byte[1][];
            final long[] activeGen = new long[] { 0L };
            final AtomicInteger snapGenCalls = new AtomicInteger(0);
            final AtomicBoolean flipOnSecondLoad = new AtomicBoolean(false);
            AccountLogic snapLogic = new AccountLogic(new AccountLogic.Host() {
                @Override public int callingUid() { return r25CurUid.get(); }
                @Override public int callingPid() { return 1; }
                @Override public int userId() { return 0; }
                @Override public boolean callerHasPermission(String p) { return false; }
                @Override public int packageUid(String pkg) { return r25Uids.getOrDefault(pkg, -1); }
                @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
                @Override public int packageTargetSdk(String pkg) { return 34; }
                @Override public boolean signatureMatch(int a, int b) { return a == b; }
                @Override public boolean d2AccountBridgeEnabled() { return true; }
                @Override public boolean packageSignatureMatch(String a, String b) {
                    return "com.google.android.gms".equals(a) && "com.google.android.gsf".equals(b);
                }
                @Override public List<AccountLogic.Authenticator> authenticators() { return Collections.singletonList(nonCustomGmsAuth); }
                @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
                @Override public byte[] load() { return activeSnap[0]; }
                @Override public boolean save(byte[] d) { activeSnap[0] = d; activeGen[0]++; return true; }
                @Override public long storeGeneration() {
                    int n = snapGenCalls.incrementAndGet();
                    if (flipOnSecondLoad.get() && n >= 2) {
                        activeSnap[0] = snapV2[0];
                        activeGen[0] = 99L;
                    }
                    return activeGen[0];
                }
                @Override public Object lockStore() { return new Object(); }
                @Override public void unlockStore(Object t) {}
                @Override public void notifyPackage(String p) {}
                @Override public void sendAccountsChanged() {}
                @Override public void sendAccountRemoved(String p, String n, String t) {}
                @Override public void invalidateAccountsCache() {}
                @Override public void invalidateUserDataCache() {}
                @Override public long currentTimeMillis() { return 1000L; }
                @Override public String newAccessId() { return "id-snap"; }
                @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
                @Override public void unbindAuthenticator(AccountLogic.Session s) {}
                @Override public void scheduleTimeout(AccountLogic.Session s) {}
                @Override public void cancelTimeout(AccountLogic.Session s) {}
                @Override public void logPartial(String m) {}
            });
            r25CurUid.set(10050);
            AccountLogic.Acct snapAcct = new AccountLogic.Acct("snap@gmail.com", "com.google.noncustom", null);
            snapLogic.addAccountExplicitly(snapAcct, "pw", null, null, "com.google.android.gms");
            snapLogic.setAccountVisibility(snapAcct, "com.google.android.gsf", AccountLogic.VISIBILITY_VISIBLE);
            snapV1[0] = activeSnap[0];
            // Build v2 store: owner hides snapAcct from GSF AND writes a brand-new persisted token!
            snapLogic.setAccountVisibility(snapAcct, "com.google.android.gsf", AccountLogic.VISIBILITY_NOT_VISIBLE);
            snapLogic.setAuthToken(snapAcct, "scope-r3-snap", "SECRET-HIDDEN-V2-TOKEN");
            snapV2[0] = activeSnap[0];
            // Reset live store to v1 (visible, NO token yet) and force reload on getAuthToken:
            activeSnap[0] = snapV1[0];
            activeGen[0] = 50L;
            snapGenCalls.set(0);
            flipOnSecondLoad.set(true);
            SimpleResp snapPeerResp = new SimpleResp();
            snapLogic.getAuthToken(snapPeerResp, snapAcct, "scope-r3-snap", false, false, "com.google.android.gsf", false, (a, r) -> {});
            flipOnSecondLoad.set(false);
            check("M8-getAuthToken-single-snapshot-visibility-and-persisted-token",
                    snapGenCalls.get() == 1 && snapPeerResp.res == null,
                    "genCalls=" + snapGenCalls.get() + " res=" + snapPeerResp.res);
            // 6) R26 Codex-A4: getAccountsByTypeForPackage(type, targetPkg, callerOpPkg) under D2 ON where
            //    callerOpPkg has packageSignatureMatch==true (and UID signatureMatch==false) MUST switch filtering
            //    to targetPkg (NOT keep callerOpPkg!) so targetPkg with VISIBILITY_NOT_VISIBLE returns empty!
            r25Uids.put("com.caller.pkgmatch", 10400);
            r25Uids.put("com.target.hidden", 10500);
            AccountLogic r26Logic = new AccountLogic(new AccountLogic.Host() {
                @Override public int callingUid() { return r25CurUid.get(); }
                @Override public int callingPid() { return 1; }
                @Override public int userId() { return 0; }
                @Override public boolean callerHasPermission(String p) { return false; }
                @Override public int packageUid(String pkg) { return r25Uids.getOrDefault(pkg, -1); }
                @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
                @Override public int packageTargetSdk(String pkg) { return 34; }
                @Override public boolean signatureMatch(int a, int b) { return false; } // UID-first lookup FAILS!
                @Override public boolean d2AccountBridgeEnabled() { return true; }
                @Override public boolean packageSignatureMatch(String a, String b) {
                    return "com.google.android.gms".equals(a) && "com.caller.pkgmatch".equals(b);
                }
                @Override public List<AccountLogic.Authenticator> authenticators() { return Collections.singletonList(nonCustomGmsAuth); }
                @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
                @Override public byte[] load() { return r25Store[0]; }
                @Override public boolean save(byte[] d) { r25Store[0] = d; r25Gen[0]++; return true; }
                @Override public long storeGeneration() { return r25Gen[0]; }
                @Override public Object lockStore() { return new Object(); }
                @Override public void unlockStore(Object t) {}
                @Override public void notifyPackage(String p) {}
                @Override public void sendAccountsChanged() {}
                @Override public void sendAccountRemoved(String p, String n, String t) {}
                @Override public void invalidateAccountsCache() {}
                @Override public void invalidateUserDataCache() {}
                @Override public long currentTimeMillis() { return 1000L; }
                @Override public String newAccessId() { return "id-r26"; }
                @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
                @Override public void unbindAuthenticator(AccountLogic.Session s) {}
                @Override public void scheduleTimeout(AccountLogic.Session s) {}
                @Override public void cancelTimeout(AccountLogic.Session s) {}
                @Override public void logPartial(String m) {}
            });
            r25CurUid.set(10050);
            r26Logic.setAccountVisibility(ncAcct, "com.target.hidden", AccountLogic.VISIBILITY_NOT_VISIBLE);
            r25CurUid.set(10400);
            List<AccountLogic.Acct> targetHiddenList = r26Logic.getAccountsByTypeForPackage(
                    "com.google.noncustom", "com.target.hidden", "com.caller.pkgmatch");
            check("M8-getAccountsByTypeForPackage-d2-on-filters-by-target-pkg",
                    targetHiddenList.isEmpty(), "got=" + targetHiddenList.size());

            // 7) R27 Codex-A5: Transient discovery miss on the 2nd authenticators() call inside
            //    getAccountsByTypeForPackage -> accountsAsUserForPackage MUST NOT fall back to caller's
            //    opPackageName and expose an account explicitly hidden from targetPkg!
            final AtomicInteger flakyAuthCalls = new AtomicInteger(0);
            AccountLogic r27FlakyLogic = new AccountLogic(new AccountLogic.Host() {
                @Override public int callingUid() { return r25CurUid.get(); }
                @Override public int callingPid() { return 1; }
                @Override public int userId() { return 0; }
                @Override public boolean callerHasPermission(String p) { return false; }
                @Override public int packageUid(String pkg) { return r25Uids.getOrDefault(pkg, -1); }
                @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
                @Override public int packageTargetSdk(String pkg) { return 34; }
                @Override public boolean signatureMatch(int a, int b) { return false; }
                @Override public boolean d2AccountBridgeEnabled() { return true; }
                @Override public boolean packageSignatureMatch(String a, String b) {
                    return "com.google.android.gms".equals(a) && "com.caller.pkgmatch".equals(b);
                }
                @Override public List<AccountLogic.Authenticator> authenticators() {
                    int n = flakyAuthCalls.incrementAndGet();
                    // Call 1 (outer managed check): present; Call 2 (if inner re-queries): transient miss; Call 3+: present.
                    return (n == 2) ? Collections.emptyList() : Collections.singletonList(nonCustomGmsAuth);
                }
                @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
                @Override public byte[] load() { return r25Store[0]; }
                @Override public boolean save(byte[] d) { r25Store[0] = d; r25Gen[0]++; return true; }
                @Override public long storeGeneration() { return r25Gen[0]; }
                @Override public Object lockStore() { return new Object(); }
                @Override public void unlockStore(Object t) {}
                @Override public void notifyPackage(String p) {}
                @Override public void sendAccountsChanged() {}
                @Override public void sendAccountRemoved(String p, String n, String t) {}
                @Override public void invalidateAccountsCache() {}
                @Override public void invalidateUserDataCache() {}
                @Override public long currentTimeMillis() { return 1000L; }
                @Override public String newAccessId() { return "id-r27"; }
                @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
                @Override public void unbindAuthenticator(AccountLogic.Session s) {}
                @Override public void scheduleTimeout(AccountLogic.Session s) {}
                @Override public void cancelTimeout(AccountLogic.Session s) {}
                @Override public void logPartial(String m) {}
            });
            r25CurUid.set(10400);
            List<AccountLogic.Acct> flakyHiddenList = r27FlakyLogic.getAccountsByTypeForPackage(
                    "com.google.noncustom", "com.target.hidden", "com.caller.pkgmatch");
            check("M8-getAccountsByTypeForPackage-transient-miss-still-filters-by-target-pkg",
                    flakyHiddenList.isEmpty(), "got=" + flakyHiddenList.size() + " authCalls=" + flakyAuthCalls.get());
        }

        // M6: getAccountByTypeAndFeatures with nonempty features when bindAuthenticator fails:
        // D2 OFF = main (no onError); D2 ON = propagates ERROR_CODE_REMOTE_EXCEPTION so remote caller never hangs!
        AccountLogic bindFailLogic = new AccountLogic(new AccountLogic.Host() {
            @Override public int callingUid() { return 10100; }
            @Override public int callingPid() { return 1; }
            @Override public int userId() { return 0; }
            @Override public boolean callerHasPermission(String p) { return false; }
            @Override public int packageUid(String pkg) { return pkgUids.getOrDefault(pkg, -1); }
            @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
            @Override public int packageTargetSdk(String pkg) { return 34; }
            @Override public boolean signatureMatch(int a, int b) { return true; }
            @Override public boolean d2AccountBridgeEnabled() { return d2BridgeEnabled.get(); }
            @Override public List<AccountLogic.Authenticator> authenticators() { return Collections.singletonList(gmsAuth); }
            @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
            @Override public byte[] load() { return null; }
            @Override public boolean save(byte[] d) { return true; }
            @Override public long storeGeneration() { return -1; }
            @Override public Object lockStore() { return new Object(); }
            @Override public void unlockStore(Object t) {}
            @Override public void notifyPackage(String p) {}
            @Override public void sendAccountsChanged() {}
            @Override public void sendAccountRemoved(String p, String n, String t) {}
            @Override public void invalidateAccountsCache() {}
            @Override public void invalidateUserDataCache() {}
            @Override public long currentTimeMillis() { return 1000L; }
            @Override public String newAccessId() { return "id-3"; }
            @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return false; }
            @Override public void unbindAuthenticator(AccountLogic.Session s) {}
            @Override public void scheduleTimeout(AccountLogic.Session s) {}
            @Override public void cancelTimeout(AccountLogic.Session s) {}
            @Override public void logPartial(String m) {}
        });
        d2BridgeEnabled.set(false);
        SimpleResp bfOff = new SimpleResp();
        bindFailLogic.getAccountByTypeAndFeatures(bfOff, "com.google", new String[]{"f1"}, "com.caller.a", (a, r, ac) -> {});
        check("M6-getAccountByTypeAndFeatures-bindfail-d2-off-main", bfOff.err == -1, "err=" + bfOff.err);
        d2BridgeEnabled.set(true);
        SimpleResp bfOn = new SimpleResp();
        bindFailLogic.getAccountByTypeAndFeatures(bfOn, "com.google", new String[]{"f1"}, "com.caller.a", (a, r, ac) -> {});
        check("M6-getAccountByTypeAndFeatures-bindfail-d2-on-propagates",
                bfOn.err == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "err=" + bfOn.err);
    }

    private static void testP1_P4_Store0600AndSymlinkAndD2Off(Path tmpRoot) throws Exception {
        Set<PosixFilePermission> mode0600 = PosixFilePermissions.fromString("rw-------");
        Set<PosixFilePermission> mode0644 = PosixFilePermissions.fromString("rw-r--r--");
        List<String> warns = new ArrayList<>();
        AtomicBoolean failTighten = new AtomicBoolean(false);
        AtomicBoolean failOpenTemp = new AtomicBoolean(false);

        AccountStoreFile.Ops ops = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException {
                Files.move(Path.of(from), Path.of(to), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            }
            @Override public void fsyncDir(File dir) {}
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException {
                if (failOpenTemp.get()) throw new IOException("injected openTemp0600 fail");
                return AccountStoreFile.openTemp0600Default(tmp);
            }
            @Override public void tightenExisting0600(File file) throws IOException {
                if (failTighten.get()) throw new IOException("injected tighten fail");
                AccountStoreFile.tightenExisting0600Default(file);
            }
            @Override public void warn(String m) { warns.add(m); }
            @Override public void error(String m) { warns.add("ERR:" + m); }
        };

        // P1/P2 under D2 OFF: save creates oh_accounts.db with exact 0600
        GmsD2Feature.ENABLED = false;
        Path dir = Files.createDirectory(tmpRoot.resolve("p1-store"));
        AccountStoreFile sf = new AccountStoreFile(dir.toFile(), 4242, ops);
        byte[] payload = "secret-account-bytes".getBytes();
        check("P1-P2-save-d2-off-ok", sf.save(payload), "save failed");
        Path db = dir.resolve("oh_accounts.db");
        check("P1-P2-db-mode-0600", mode0600.equals(Files.getPosixFilePermissions(db, LinkOption.NOFOLLOW_LINKS)),
                "mode=" + Files.getPosixFilePermissions(db, LinkOption.NOFOLLOW_LINKS));
        check("P1-P2-no-leftover-tmp", !Files.exists(dir.resolve("oh_accounts.db.new-4242")), "tmp left");

        // P1: Pre-existing symlink at oh_accounts.db.new-4242 -> save() refuses fail-closed, target untouched, db untouched!
        Path victim = Files.writeString(tmpRoot.resolve("victim.txt"), "ORIGINAL");
        Path symTmp = dir.resolve("oh_accounts.db.new-4242");
        Files.createSymbolicLink(symTmp, victim);
        check("P1-symlink-tmp-rejected", !sf.save("OVERWRITE".getBytes()), "save followed symlink!");
        check("P1-symlink-victim-untouched", "ORIGINAL".equals(Files.readString(victim)), "victim modified!");
        check("P1-symlink-db-untouched", Arrays.equals(payload, Files.readAllBytes(db)), "db modified!");
        check("P1-symlink-not-unlinked-by-finally", Files.isSymbolicLink(symTmp), "symlink deleted!");
        Files.deleteIfExists(symTmp);

        // P1: openTemp0600 failure leaves no half-file and keeps db unchanged
        failOpenTemp.set(true);
        check("P1-open-fail-returns-false", !sf.save("NEW".getBytes()), "expected false");
        check("P1-open-fail-no-tmp", !Files.exists(symTmp), "tmp exists");
        check("P1-open-fail-db-unchanged", Arrays.equals(payload, Files.readAllBytes(db)), "db changed");
        failOpenTemp.set(false);

        // P3: load() tightens pre-existing 0644 oh_accounts.db to 0600
        Files.setPosixFilePermissions(db, mode0644);
        byte[] loaded = sf.load();
        check("P3-load-bytes-exact", Arrays.equals(payload, loaded), "bytes mismatch");
        check("P3-load-tightened-to-0600", mode0600.equals(Files.getPosixFilePermissions(db, LinkOption.NOFOLLOW_LINKS)),
                "mode=" + Files.getPosixFilePermissions(db, LinkOption.NOFOLLOW_LINKS));

        // P3: tighten failure in load() only warns, never breaks load()
        Files.setPosixFilePermissions(db, mode0644);
        failTighten.set(true);
        warns.clear();
        byte[] loadedWithWarn = null;
        Throwable tightenLoadErr = null;
        try {
            loadedWithWarn = sf.load();
        } catch (Throwable t) {
            tightenLoadErr = t;
        }
        check("P3-load-tighten-fail-nonfatal",
                tightenLoadErr == null && Arrays.equals(payload, loadedWithWarn) && !warns.isEmpty(),
                "err=" + tightenLoadErr + " warns=" + warns);
        failTighten.set(false);

        // P3: symlink oh_accounts.db -> load() does NOT chmod symlink target!
        Path symDir = Files.createDirectory(tmpRoot.resolve("p3-sym-load"));
        Path realTarget = Files.write(tmpRoot.resolve("real-db.bin"), payload);
        Files.setPosixFilePermissions(realTarget, mode0644);
        Files.createSymbolicLink(symDir.resolve("oh_accounts.db"), realTarget);
        AccountStoreFile symSf = new AccountStoreFile(symDir.toFile(), 4243, ops);
        byte[] symRead = symSf.load();
        check("P3-symlink-load-reads-without-chmod-target",
                Arrays.equals(payload, symRead) && mode0644.equals(Files.getPosixFilePermissions(realTarget, LinkOption.NOFOLLOW_LINKS)),
                "target mode=" + Files.getPosixFilePermissions(realTarget, LinkOption.NOFOLLOW_LINKS));

        // P4: lockStore() tightens oh_accounts.lock to 0600 and tolerates tighten failure
        Object tok = sf.lockStore();
        check("P4-lock-acquired", tok != null, "lock null");
        Path lockFile = dir.resolve("oh_accounts.lock");
        check("P4-lock-mode-0600", mode0600.equals(Files.getPosixFilePermissions(lockFile, LinkOption.NOFOLLOW_LINKS)),
                "lock mode=" + Files.getPosixFilePermissions(lockFile, LinkOption.NOFOLLOW_LINKS));
        AccountStoreFile.unlockStore(tok, ops);

        Files.setPosixFilePermissions(lockFile, mode0644);
        failTighten.set(true);
        Object tok2 = sf.lockStore();
        check("P4-lock-tighten-fail-nonfatal", tok2 != null, "lock failed on tighten error");
        AccountStoreFile.unlockStore(tok2, ops);
        failTighten.set(false);

        // P1-P4 against REAL production AccountManagerAdapter.storeOpsForTest() (STORE_OPS):
        AccountStoreFile.Ops prodOps = AccountManagerAdapter.storeOpsForTest();
        Path prodDir = Files.createDirectory(tmpRoot.resolve("p-prod-ops"));
        AccountStoreFile prodSf = new AccountStoreFile(prodDir.toFile(), 4244, prodOps);

        // 1) save() with real STORE_OPS closes ownedFd explicitly (zero AOSP 17 FD leak!)
        android.system.Os.OPEN_FDS.clear();
        check("P1-prod-store-ops-save-ok", prodSf.save(payload), "prod save failed");
        check("P1-prod-store-ops-zero-fd-leak", android.system.Os.OPEN_FDS.isEmpty(),
                "leaked fds=" + android.system.Os.OPEN_FDS.size());
        Path prodDb = prodDir.resolve("oh_accounts.db");
        check("P1-prod-store-ops-db-0600", mode0600.equals(Files.getPosixFilePermissions(prodDb, LinkOption.NOFOLLOW_LINKS)),
                "mode=" + Files.getPosixFilePermissions(prodDb, LinkOption.NOFOLLOW_LINKS));

        // 1b) R25 GLM-A1 + Codex-A3: If staging file is swapped with a 0644 file right before rename,
        // verifyCommitted0600 catches mode/inode mismatch, returns false, AND rolls back so NEITHER
        // a 0644 file NOR the unverified new-generation data remains on disk!
        byte[] newGenPayload = "account-store-new-gen-2".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        android.system.Os.BEFORE_RENAME_HOOK = (from, to) -> {
            if (from.endsWith(".rb")) return;
            try {
                Path p = Path.of(from);
                Files.deleteIfExists(p);
                Files.write(p, newGenPayload);
                Files.setPosixFilePermissions(p, mode0644);
            } catch (Exception ignored) {}
        };
        boolean swappedSave = prodSf.save(newGenPayload);
        android.system.Os.BEFORE_RENAME_HOOK = null;
        Set<PosixFilePermission> modeAfterSwap = Files.exists(prodDb, LinkOption.NOFOLLOW_LINKS)
                ? Files.getPosixFilePermissions(prodDb, LinkOption.NOFOLLOW_LINKS) : null;
        byte[] loadedAfterSwap = prodSf.load();
        check("P1-prod-save-catches-0644-inode-swap",
                !swappedSave
                        && mode0600.equals(modeAfterSwap)
                        && Arrays.equals(payload, loadedAfterSwap),
                "saved=" + swappedSave + " mode=" + modeAfterSwap
                        + " bytesMatchPrior=" + Arrays.equals(payload, loadedAfterSwap));
        // 1b-fresh) On a brand-new directory (no prior db), 0644 staging swap MUST delete oh_accounts.db (no 0644 left, load()==null)!
        Path freshSwapDir = Files.createDirectory(tmpRoot.resolve("p-fresh-0644-swap"));
        AccountStoreFile freshSwapSf = new AccountStoreFile(freshSwapDir.toFile(), 4245, prodOps);
        android.system.Os.BEFORE_RENAME_HOOK = (from, to) -> {
            try {
                Path p = Path.of(from);
                Files.deleteIfExists(p);
                Files.write(p, newGenPayload);
                Files.setPosixFilePermissions(p, mode0644);
            } catch (Exception ignored) {}
        };
        boolean freshSwapped = freshSwapSf.save(newGenPayload);
        android.system.Os.BEFORE_RENAME_HOOK = null;
        Path freshSwapDb = freshSwapDir.resolve("oh_accounts.db");
        check("P1-prod-fresh-save-0644-swap-deletes-unverified-file",
                !freshSwapped && !Files.exists(freshSwapDb, LinkOption.NOFOLLOW_LINKS) && freshSwapSf.load() == null,
                "saved=" + freshSwapped + " exists=" + Files.exists(freshSwapDb, LinkOption.NOFOLLOW_LINKS));
        // 1b-verify-throws) R26 Codex-A1: If verifyCommitted0600() THROWS IOException after rename,
        // save() MUST STILL roll back (restore prior bytes at 0600) rather than leave rejected new generation on disk!
        AccountStoreFile.Ops verifyThrowOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException {
                AccountStoreFile.TempWriter inner = prodOps.openTemp0600(tmp);
                boolean isRollback = tmp.getName().endsWith(".rb");
                return new AccountStoreFile.TempWriter() {
                    @Override public void writeAndSync(byte[] d) throws IOException { inner.writeAndSync(d); }
                    @Override public long dev() { return inner.dev(); }
                    @Override public long ino() { return inner.ino(); }
                    @Override public boolean verifyCommitted0600(File t, byte[] exp) throws IOException {
                        if (!isRollback) throw new IOException("injected post-rename verify IOException");
                        return inner.verifyCommitted0600(t, exp);
                    }
                    @Override public void close() throws IOException { inner.close(); }
                };
            }
            @Override public void tightenExisting0600(File file) throws IOException { prodOps.tightenExisting0600(file); }
            @Override public void prepareLock0600(File lockFile) throws IOException { prodOps.prepareLock0600(lockFile); }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile verifyThrowSf = new AccountStoreFile(prodDir.toFile(), 4246, verifyThrowOps);
        boolean throwSaved = verifyThrowSf.save(newGenPayload);
        byte[] afterThrowBytes = prodSf.load();
        check("P1-save-verify-throws-rolls-back-prior",
                !throwSaved && Arrays.equals(payload, afterThrowBytes),
                "saved=" + throwSaved + " matchesPrior=" + Arrays.equals(payload, afterThrowBytes));
        // 1b-pre-hardlink) R26 Codex-A2: If oh_accounts.db is a pre-existing hardlink to oh_accounts.lock,
        // save() MUST NOT open oh_accounts.db (which would release the process's POSIX fcntl lock on oh_accounts.lock)!
        Path preHlDir = Files.createDirectory(tmpRoot.resolve("p-pre-rename-hardlink-lock"));
        AccountStoreFile preHlSf = new AccountStoreFile(preHlDir.toFile(), 4247, prodOps);
        Object preHlTok = preHlSf.lockStore();
        Path preHlLock = preHlDir.resolve("oh_accounts.lock");
        Path preHlDb = preHlDir.resolve("oh_accounts.db");
        Files.createLink(preHlDb, preHlLock);
        AccountStoreFile preHlThrowSf = new AccountStoreFile(preHlDir.toFile(), 4247, verifyThrowOps);
        byte[] lockSentinel = "LOCK-SENTINEL-DO-NOT-SNAPSHOT".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        Files.write(preHlLock, lockSentinel);
        boolean preHlSave = preHlThrowSf.save(newGenPayload);
        AccountStoreFile.unlockStore(preHlTok, prodOps);
        check("P1-save-pre-rename-hardlink-skips-snapshot",
                !preHlSave && !Files.exists(preHlDb, LinkOption.NOFOLLOW_LINKS),
                "saved=" + preHlSave + " dbExists=" + Files.exists(preHlDb, LinkOption.NOFOLLOW_LINKS));

        // 1b-r27-symlink-rollback) R27 Codex-A3: Post-rename destination symlink rejected by verifyCommitted0600:
        //  (a) WITH prior valid store -> rollback atomically replaces the symlink itself with restored prior 0600 store;
        //  (b) WITHOUT prior store -> rollback unlinks the symlink itself (victim untouched);
        //  (c) fsyncDir throws during restore -> rollback does NOT accept un-fsynced restore and falls through to unlink!
        Path rbSymDir = Files.createDirectory(tmpRoot.resolve("p-rb-post-rename-symlink"));
        Path rbSymVictim = Files.writeString(tmpRoot.resolve("rb-sym-victim.txt"), "VICTIM-INTACT");
        AccountStoreFile rbSymSf = new AccountStoreFile(rbSymDir.toFile(), 4255, prodOps);
        check("P1-rb-sym-seed-ok", rbSymSf.save(payload), "seed failed");
        final AtomicBoolean rbSymSwapped = new AtomicBoolean(false);
        android.system.Os.AFTER_RENAME_HOOK = (from, to) -> {
            if (rbSymSwapped.compareAndSet(false, true)) {
                try {
                    Files.deleteIfExists(Path.of(to));
                    Files.createSymbolicLink(Path.of(to), rbSymVictim);
                } catch (Exception ignored) {}
            }
        };
        boolean rbSymSaved = rbSymSf.save(newGenPayload);
        android.system.Os.AFTER_RENAME_HOOK = null;
        Path rbSymDb = rbSymDir.resolve("oh_accounts.db");
        check("P1-rollback-replaces-post-rename-symlink-with-prior",
                !rbSymSaved
                        && !Files.isSymbolicLink(rbSymDb)
                        && Files.isRegularFile(rbSymDb, LinkOption.NOFOLLOW_LINKS)
                        && Arrays.equals(payload, rbSymSf.load())
                        && "VICTIM-INTACT".equals(Files.readString(rbSymVictim)),
                "saved=" + rbSymSaved + " isSym=" + Files.isSymbolicLink(rbSymDb)
                        + " victim=" + Files.readString(rbSymVictim));

        Path rbSymNoPriorDir = Files.createDirectory(tmpRoot.resolve("p-rb-post-rename-symlink-noprior"));
        AccountStoreFile rbSymNoPriorSf = new AccountStoreFile(rbSymNoPriorDir.toFile(), 4256, prodOps);
        android.system.Os.AFTER_RENAME_HOOK = (from, to) -> {
            try {
                Files.deleteIfExists(Path.of(to));
                Files.createSymbolicLink(Path.of(to), rbSymVictim);
            } catch (Exception ignored) {}
        };
        boolean rbSymNoPriorSaved = rbSymNoPriorSf.save(payload);
        android.system.Os.AFTER_RENAME_HOOK = null;
        Path rbSymNoPriorDb = rbSymNoPriorDir.resolve("oh_accounts.db");
        check("P1-rollback-unlinks-post-rename-symlink-no-prior",
                !rbSymNoPriorSaved
                        && !Files.exists(rbSymNoPriorDb, LinkOption.NOFOLLOW_LINKS)
                        && !Files.isSymbolicLink(rbSymNoPriorDb)
                        && "VICTIM-INTACT".equals(Files.readString(rbSymVictim)),
                "saved=" + rbSymNoPriorSaved + " exists=" + Files.exists(rbSymNoPriorDb, LinkOption.NOFOLLOW_LINKS));

        Path rbFsyncDir = Files.createDirectory(tmpRoot.resolve("p-rb-fsync-fail"));
        AccountStoreFile rbFsyncSeedSf = new AccountStoreFile(rbFsyncDir.toFile(), 4257, prodOps);
        check("P1-rb-fsync-seed-ok", rbFsyncSeedSf.save(payload), "seed failed");
        final AtomicInteger rbFsyncCalls = new AtomicInteger(0);
        AccountStoreFile.Ops rbFsyncFailOps = new AccountStoreFile.Ops() {
            @Override public void rename(String f, String t) throws IOException { prodOps.rename(f, t); }
            @Override public void fsyncDir(File d) throws IOException {
                // Call 1: primary save fsyncDir; Call 2: rollback restore fsyncDir -> throw!
                if (rbFsyncCalls.incrementAndGet() == 2) {
                    throw new IOException("injected rollback fsyncDir failure");
                }
                prodOps.fsyncDir(d);
            }
            @Override public void warn(String m) { prodOps.warn(m); }
            @Override public void error(String m) { prodOps.error(m); }
            @Override public AccountStoreFile.TempWriter openTemp0600(File f) throws IOException {
                final AccountStoreFile.TempWriter inner = prodOps.openTemp0600(f);
                final boolean isPrimary = !f.getName().endsWith(".rb");
                return new AccountStoreFile.TempWriter() {
                    @Override public void writeAndSync(byte[] d) throws IOException { inner.writeAndSync(d); }
                    @Override public boolean verifyCommitted0600(File target, byte[] expected) throws IOException {
                        if (isPrimary) return false;
                        return inner.verifyCommitted0600(target, expected);
                    }
                    @Override public void close() throws IOException { inner.close(); }
                };
            }
            @Override public void tightenExisting0600(File f) throws IOException { prodOps.tightenExisting0600(f); }
            @Override public void prepareLock0600(File lf) throws IOException { prodOps.prepareLock0600(lf); }
        };
        AccountStoreFile rbFsyncSf = new AccountStoreFile(rbFsyncDir.toFile(), 4257, rbFsyncFailOps);
        boolean rbFsyncSaved = rbFsyncSf.save(newGenPayload);
        Path rbFsyncDb = rbFsyncDir.resolve("oh_accounts.db");
        check("P1-rollback-does-not-accept-unfsynced-restore",
                !rbFsyncSaved && !Files.exists(rbFsyncDb, LinkOption.NOFOLLOW_LINKS),
                "saved=" + rbFsyncSaved + " dbExists=" + Files.exists(rbFsyncDb, LinkOption.NOFOLLOW_LINKS));

        // 1b-r27-normal-write-hardlink-lock) R27/R28 Codex-A4: Normal AccountLogic.addAccountExplicitly() write path
        // where oh_accounts.db becomes a hardlink to oh_accounts.lock after lockStore() acquires the POSIX lock:
        // storeGeneration() and load() MUST NOT open/close oh_accounts.db, so the process RETAINS its real OS POSIX lock!
        Path normHlDir = Files.createDirectory(tmpRoot.resolve("p-normal-write-hardlink-lock"));
        AccountStoreFile normHlSf = new AccountStoreFile(normHlDir.toFile(), 4258, prodOps);
        final Path normHlLock = normHlDir.resolve("oh_accounts.lock");
        final Path normHlDb = normHlDir.resolve("oh_accounts.db");
        final AtomicBoolean childBlockedByHeldPosixLock = new AtomicBoolean(false);
        final AtomicBoolean probeRan = new AtomicBoolean(false);
        final String pyBin = System.getProperty("m6.python", "python3");
        AccountLogic normHlLogic = new AccountLogic(new AccountLogic.Host() {
            @Override public int callingUid() { return 10050; }
            @Override public int callingPid() { return 4258; }
            @Override public int userId() { return 0; }
            @Override public boolean callerHasPermission(String p) { return false; }
            @Override public int packageUid(String pkg) { return "com.google.android.gms".equals(pkg) ? 10050 : -1; }
            @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
            @Override public int packageTargetSdk(String pkg) { return 34; }
            @Override public boolean signatureMatch(int a, int b) { return a == b; }
            @Override public List<AccountLogic.Authenticator> authenticators() {
                return Collections.singletonList(new AccountLogic.Authenticator("com.google", "com.google.android.gms", 10050, false, null));
            }
            @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
            @Override public byte[] load() { return normHlSf.load(); }
            @Override public boolean save(byte[] d) { return normHlSf.save(d); }
            @Override public long storeGeneration() { return normHlSf.storeGeneration(); }
            @Override public Object lockStore() {
                Object tok = normHlSf.lockStore();
                if (tok != null && !Files.exists(normHlDb, LinkOption.NOFOLLOW_LINKS)) {
                    try { Files.createLink(normHlDb, normHlLock); } catch (IOException ignored) {}
                }
                return tok;
            }
            @Override public void unlockStore(Object t) { AccountStoreFile.unlockStore(t, prodOps); }
            @Override public void notifyPackage(String p) {}
            @Override public void sendAccountsChanged() {}
            @Override public void sendAccountRemoved(String p, String n, String t) {}
            @Override public void invalidateAccountsCache() {}
            @Override public void invalidateUserDataCache() {}
            @Override public long currentTimeMillis() { return 1000L; }
            @Override public String newAccessId() { return "id-norm-hl"; }
            @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
            @Override public void unbindAuthenticator(AccountLogic.Session s) {}
            @Override public void scheduleTimeout(AccountLogic.Session s) {}
            @Override public void cancelTimeout(AccountLogic.Session s) {}
            @Override public void logPartial(String m) {
                // Runs INSIDE beginWrite() -> ensureLoaded() AFTER storeGeneration() and load() while lock MUST stay held!
                probeRan.set(true);
                try {
                    java.lang.Process p = new ProcessBuilder(
                            pyBin, "-c",
                            "import fcntl, os, sys\n"
                            + "fd = os.open(sys.argv[1], os.O_RDWR)\n"
                            + "try:\n"
                            + "    fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                            + "    sys.exit(0)\n"
                            + "except BlockingIOError:\n"
                            + "    sys.exit(42)\n",
                            normHlLock.toString()).start();
                    int rc = p.waitFor();
                    childBlockedByHeldPosixLock.set(rc == 42);
                } catch (Exception ignored) {
                }
            }
        });
        boolean normHlAdded = normHlLogic.addAccountExplicitly(
                new AccountLogic.Acct("u@gmail.com", "com.google", null), "pw", null, null, "com.google.android.gms");
        check("P4-normal-write-hardlink-to-lock-retains-posix-lock",
                !normHlAdded && probeRan.get() && childBlockedByHeldPosixLock.get(),
                "added=" + normHlAdded + " probeRan=" + probeRan.get()
                        + " lockHeld=" + childBlockedByHeldPosixLock.get());

        // 1b-r28-verifier-error) R28 Codex-A1: verifyCommitted0600() throwing Error in save() or
        // rollbackUnverifiedCommit() MUST NOT leave the unverified store file installed on disk!
        Path vErrDir = Files.createDirectory(tmpRoot.resolve("p-save-verify-error"));
        AccountStoreFile vErrSeed = new AccountStoreFile(vErrDir.toFile(), 4260, prodOps);
        check("P1-verr-seed-ok", vErrSeed.save(payload), "seed failed");
        AccountStoreFile.Ops vErrSaveOps = new AccountStoreFile.Ops() {
            @Override public void rename(String f, String t) throws IOException { prodOps.rename(f, t); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public void warn(String m) { prodOps.warn(m); }
            @Override public void error(String m) { prodOps.error(m); }
            @Override public AccountStoreFile.TempWriter openTemp0600(File f) throws IOException {
                final AccountStoreFile.TempWriter inner = prodOps.openTemp0600(f);
                final boolean isPrimary = !f.getName().endsWith(".rb");
                return new AccountStoreFile.TempWriter() {
                    @Override public void writeAndSync(byte[] d) throws IOException { inner.writeAndSync(d); }
                    @Override public boolean verifyCommitted0600(File target, byte[] expected) throws IOException {
                        if (isPrimary) throw new AssertionError("injected primary verify Error");
                        return inner.verifyCommitted0600(target, expected);
                    }
                    @Override public void close() throws IOException { inner.close(); }
                };
            }
            @Override public void tightenExisting0600(File f) throws IOException { prodOps.tightenExisting0600(f); }
            @Override public void prepareLock0600(File lf) throws IOException { prodOps.prepareLock0600(lf); }
        };
        Throwable saveVErr = null;
        try {
            new AccountStoreFile(vErrDir.toFile(), 4260, vErrSaveOps).save(newGenPayload);
        } catch (AssertionError e) {
            saveVErr = e;
        }
        check("P1-save-verify-error-rolls-back-prior",
                saveVErr != null && Arrays.equals(payload, vErrSeed.load()),
                "err=" + saveVErr + " matchesPrior=" + Arrays.equals(payload, vErrSeed.load()));

        Path vErrRbDir = Files.createDirectory(tmpRoot.resolve("p-rb-verify-error"));
        AccountStoreFile vErrRbSeed = new AccountStoreFile(vErrRbDir.toFile(), 4261, prodOps);
        check("P1-verr-rb-seed-ok", vErrRbSeed.save(payload), "seed failed");
        AccountStoreFile.Ops vErrRbOps = new AccountStoreFile.Ops() {
            @Override public void rename(String f, String t) throws IOException { prodOps.rename(f, t); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public void warn(String m) { prodOps.warn(m); }
            @Override public void error(String m) { prodOps.error(m); }
            @Override public AccountStoreFile.TempWriter openTemp0600(File f) throws IOException {
                final AccountStoreFile.TempWriter inner = prodOps.openTemp0600(f);
                final boolean isPrimary = !f.getName().endsWith(".rb");
                return new AccountStoreFile.TempWriter() {
                    @Override public void writeAndSync(byte[] d) throws IOException { inner.writeAndSync(d); }
                    @Override public boolean verifyCommitted0600(File target, byte[] expected) throws IOException {
                        if (isPrimary) return false;
                        throw new AssertionError("injected rollback verify Error");
                    }
                    @Override public void close() throws IOException { inner.close(); }
                };
            }
            @Override public void tightenExisting0600(File f) throws IOException { prodOps.tightenExisting0600(f); }
            @Override public void prepareLock0600(File lf) throws IOException { prodOps.prepareLock0600(lf); }
        };
        Throwable rbVErr = null;
        try {
            new AccountStoreFile(vErrRbDir.toFile(), 4261, vErrRbOps).save(newGenPayload);
        } catch (AssertionError e) {
            rbVErr = e;
        }
        Path vErrRbDb = vErrRbDir.resolve("oh_accounts.db");
        check("P1-rollback-verify-error-unlinks-target",
                rbVErr != null && !Files.exists(vErrRbDb, LinkOption.NOFOLLOW_LINKS),
                "err=" + rbVErr + " dbExists=" + Files.exists(vErrRbDb, LinkOption.NOFOLLOW_LINKS));

        // 1b-r28-unsafe-lock-path) R28 Codex-A4: lockStore() MUST refuse symlink or multi-hardlink oh_accounts.lock
        // BEFORE io.open(lockFile), and clean up HELD_IN_PROCESS/LOCK_ACTIVE so a clean replacement succeeds!
        Path symLockDir = Files.createDirectory(tmpRoot.resolve("p-lock-symlink"));
        Path symLockVictim = Files.writeString(tmpRoot.resolve("lock-sym-victim.txt"), "LOCK-VICTIM");
        Files.createSymbolicLink(symLockDir.resolve("oh_accounts.lock"), symLockVictim);
        AccountStoreFile symLockSf = new AccountStoreFile(symLockDir.toFile(), 4262, prodOps);
        Object symLockTok = symLockSf.lockStore();
        Files.delete(symLockDir.resolve("oh_accounts.lock"));
        Object symLockRecovery = symLockSf.lockStore();
        AccountStoreFile.unlockStore(symLockRecovery, prodOps);
        check("P4-lockStore-refuses-symlink-and-recovers",
                symLockTok == null && symLockRecovery != null,
                "symTok=" + symLockTok + " recovery=" + symLockRecovery);

        Path hlLockOnlyDir = Files.createDirectory(tmpRoot.resolve("p-lock-hardlink"));
        Path hlLockTarget = Files.writeString(tmpRoot.resolve("lock-hl-target.txt"), "HL-TARGET");
        Files.createLink(hlLockOnlyDir.resolve("oh_accounts.lock"), hlLockTarget);
        AccountStoreFile hlLockOnlySf = new AccountStoreFile(hlLockOnlyDir.toFile(), 4263, prodOps);
        Object hlLockTok = hlLockOnlySf.lockStore();
        Files.delete(hlLockOnlyDir.resolve("oh_accounts.lock"));
        Object hlLockRecovery = hlLockOnlySf.lockStore();
        AccountStoreFile.unlockStore(hlLockRecovery, prodOps);
        check("P4-lockStore-refuses-hardlink-and-recovers",
                hlLockTok == null && hlLockRecovery != null,
                "hlTok=" + hlLockTok + " recovery=" + hlLockRecovery);

        // 1b-r3-item2-unverified-marker) R3 Item 2 (Codex A3): When save() verification fails AND rollback has no
        // prior snapshot AND deleteUnverifiedStore() fails, AccountStoreFile MUST write 0600 oh_accounts.db.unverified,
        // subsequent load()/storeGeneration()/AccountLogic MUST fail-closed (never accept unverified new-gen accounts),
        // and a subsequent successful verified save() MUST clear the marker and restore reads!
        Path poisonDir = Files.createDirectory(tmpRoot.resolve("p-r3-unverified-marker"));
        AccountStoreFile.Ops poisonFailOps = new AccountStoreFile.Ops() {
            @Override public void rename(String f, String t) throws IOException { prodOps.rename(f, t); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public void warn(String m) { prodOps.warn(m); }
            @Override public void error(String m) { prodOps.error(m); }
            @Override public AccountStoreFile.TempWriter openTemp0600(File f) throws IOException {
                final AccountStoreFile.TempWriter inner = prodOps.openTemp0600(f);
                final boolean isStoreTemp = f.getName().contains(".new-");
                return new AccountStoreFile.TempWriter() {
                    @Override public void writeAndSync(byte[] d) throws IOException { inner.writeAndSync(d); }
                    @Override public boolean verifyCommitted0600(File target, byte[] expected) throws IOException {
                        if (isStoreTemp) return false;
                        return inner.verifyCommitted0600(target, expected);
                    }
                    @Override public void close() throws IOException { inner.close(); }
                };
            }
            @Override public void tightenExisting0600(File f) throws IOException { prodOps.tightenExisting0600(f); }
            @Override public void prepareLock0600(File lf) throws IOException { prodOps.prepareLock0600(lf); }
            @Override public boolean deleteUnverifiedStore(File f) throws IOException {
                throw new IOException("injected rollback unlink failure");
            }
        };
        AccountStoreFile poisonSf = new AccountStoreFile(poisonDir.toFile(), 4270, poisonFailOps);
        boolean poisonSaved = poisonSf.save(newGenPayload);
        Path poisonMarker = poisonDir.resolve("oh_accounts.db.unverified");
        AccountStoreFile poisonReader = new AccountStoreFile(poisonDir.toFile(), 4270, prodOps);
        byte[] poisonedLoad = poisonReader.load();
        long poisonedGen = poisonReader.storeGeneration();
        boolean markerMode0600 = Files.exists(poisonMarker, LinkOption.NOFOLLOW_LINKS)
                && mode0600.equals(Files.getPosixFilePermissions(poisonMarker, LinkOption.NOFOLLOW_LINKS));
        boolean cleanSaveOk = poisonReader.save(payload);
        byte[] afterCleanLoad = poisonReader.load();
        check("P1-rollback-delete-fail-writes-unverified-marker-and-load-fails-closed",
                !poisonSaved
                        && markerMode0600
                        && poisonedLoad != null && poisonedLoad.length == 0
                        && poisonedGen == AccountLogic.STAMP_UNREADABLE
                        && cleanSaveOk
                        && !Files.exists(poisonMarker, LinkOption.NOFOLLOW_LINKS)
                        && Arrays.equals(payload, afterCleanLoad),
                "poisonSaved=" + poisonSaved + " marker0600=" + markerMode0600
                        + " loadLen=" + (poisonedLoad == null ? -1 : poisonedLoad.length)
                        + " gen=" + poisonedGen + " cleanSave=" + cleanSaveOk
                        + " markerLeft=" + Files.exists(poisonMarker, LinkOption.NOFOLLOW_LINKS));

        // 1b-r3-item3-independent-hardlink-d2-off) R3 Item 3: Independent-inode multi-hardlink oh_accounts.db
        // (hardlinked to an unrelated backup file, NOT oh_accounts.lock) MUST read and write normally under D2 OFF!
        Path indHlDir = Files.createDirectory(tmpRoot.resolve("p-r3-independent-hardlink-off"));
        AccountStoreFile indHlSf = new AccountStoreFile(indHlDir.toFile(), 4271, prodOps);
        GmsD2Feature.ENABLED = false;
        AccountLogic indHlLogic = new AccountLogic(new AccountLogic.Host() {
            @Override public int callingUid() { return 10050; }
            @Override public int callingPid() { return 4271; }
            @Override public int userId() { return 0; }
            @Override public boolean callerHasPermission(String p) { return false; }
            @Override public int packageUid(String pkg) { return "com.google.android.gms".equals(pkg) ? 10050 : -1; }
            @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
            @Override public int packageTargetSdk(String pkg) { return 34; }
            @Override public boolean signatureMatch(int a, int b) { return a == b; }
            @Override public List<AccountLogic.Authenticator> authenticators() {
                return Collections.singletonList(new AccountLogic.Authenticator("com.google", "com.google.android.gms", 10050, false, null));
            }
            @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
            @Override public byte[] load() { return indHlSf.load(); }
            @Override public boolean save(byte[] d) { return indHlSf.save(d); }
            @Override public long storeGeneration() { return indHlSf.storeGeneration(); }
            @Override public Object lockStore() { return indHlSf.lockStore(); }
            @Override public void unlockStore(Object t) { AccountStoreFile.unlockStore(t, prodOps); }
            @Override public void notifyPackage(String p) {}
            @Override public void sendAccountsChanged() {}
            @Override public void sendAccountRemoved(String p, String n, String t) {}
            @Override public void invalidateAccountsCache() {}
            @Override public void invalidateUserDataCache() {}
            @Override public long currentTimeMillis() { return 1000L; }
            @Override public String newAccessId() { return "id-ind-hl"; }
            @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
            @Override public void unbindAuthenticator(AccountLogic.Session s) {}
            @Override public void scheduleTimeout(AccountLogic.Session s) {}
            @Override public void cancelTimeout(AccountLogic.Session s) {}
            @Override public void logPartial(String m) {}
        });
        boolean indAdd1 = indHlLogic.addAccountExplicitly(
                new AccountLogic.Acct("a1@gmail.com", "com.google", null), "pw1", null, null, "com.google.android.gms");
        // Create an independent hardlink to oh_accounts.db (nlink==2, completely different inode from oh_accounts.lock!)
        Files.createLink(tmpRoot.resolve("unrelated-db-hardlink.bin"), indHlDir.resolve("oh_accounts.db"));
        // Fresh AccountLogic reads and writes this multi-hardlink DB while holding the lock under D2 OFF!
        AccountLogic indHlLogic2 = new AccountLogic(new AccountLogic.Host() {
            @Override public int callingUid() { return 10050; }
            @Override public int callingPid() { return 4271; }
            @Override public int userId() { return 0; }
            @Override public boolean callerHasPermission(String p) { return false; }
            @Override public int packageUid(String pkg) { return "com.google.android.gms".equals(pkg) ? 10050 : -1; }
            @Override public boolean packageHasPermission(String pkg, String... ps) { return false; }
            @Override public int packageTargetSdk(String pkg) { return 34; }
            @Override public boolean signatureMatch(int a, int b) { return a == b; }
            @Override public List<AccountLogic.Authenticator> authenticators() {
                return Collections.singletonList(new AccountLogic.Authenticator("com.google", "com.google.android.gms", 10050, false, null));
            }
            @Override public List<String> accountRemovedReceivers(String p) { return Collections.emptyList(); }
            @Override public byte[] load() { return indHlSf.load(); }
            @Override public boolean save(byte[] d) { return indHlSf.save(d); }
            @Override public long storeGeneration() { return indHlSf.storeGeneration(); }
            @Override public Object lockStore() { return indHlSf.lockStore(); }
            @Override public void unlockStore(Object t) { AccountStoreFile.unlockStore(t, prodOps); }
            @Override public void notifyPackage(String p) {}
            @Override public void sendAccountsChanged() {}
            @Override public void sendAccountRemoved(String p, String n, String t) {}
            @Override public void invalidateAccountsCache() {}
            @Override public void invalidateUserDataCache() {}
            @Override public long currentTimeMillis() { return 1000L; }
            @Override public String newAccessId() { return "id-ind-hl-2"; }
            @Override public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) { return true; }
            @Override public void unbindAuthenticator(AccountLogic.Session s) {}
            @Override public void scheduleTimeout(AccountLogic.Session s) {}
            @Override public void cancelTimeout(AccountLogic.Session s) {}
            @Override public void logPartial(String m) {}
        });
        boolean indAdd2 = indHlLogic2.addAccountExplicitly(
                new AccountLogic.Acct("a2@gmail.com", "com.google", null), "pw2", null, null, "com.google.android.gms");
        List<AccountLogic.Acct> indList = indHlLogic2.getAccountsAsUser("com.google", 0, "com.google.android.gms");
        GmsD2Feature.ENABLED = true;
        check("P4-d2-off-independent-hardlink-db-writes-normally",
                indAdd1 && indAdd2 && indList.size() == 2,
                "add1=" + indAdd1 + " add2=" + indAdd2 + " count=" + indList.size());

        // 1b-r3-item4-snapshot-toctou-lock-alias) R3 Item 4: Replace oh_accounts.db with a hardlink to oh_accounts.lock
        // RIGHT BETWEEN aliasesLockFile() check and Os.open(O_RDONLY|O_NOFOLLOW|O_NONBLOCK) inside save()!
        // STORE_OPS.readPriorSnapshotIfSafe() MUST detect the lock inode via fstat(fd), reject the snapshot,
        // and defer Os.close(fd) until unlockStore() so the process RETAINS its real OS POSIX fcntl lock!
        Path toctouSnapDir = Files.createDirectory(tmpRoot.resolve("p-r3-snapshot-toctou-lock-alias"));
        AccountStoreFile toctouSeedSf = new AccountStoreFile(toctouSnapDir.toFile(), 4272, prodOps);
        check("P4-toctou-snap-seed-ok", toctouSeedSf.save(payload), "seed failed");
        Object toctouLockTok = toctouSeedSf.lockStore();
        final Path toctouLockPath = toctouSnapDir.resolve("oh_accounts.lock");
        final Path toctouDbPath = toctouSnapDir.resolve("oh_accounts.db");
        final AtomicBoolean swappedToLockBeforeOpen = new AtomicBoolean(false);
        android.system.Os.BEFORE_OPEN_HOOK = pathStr -> {
            if (pathStr.equals(toctouDbPath.toString()) && swappedToLockBeforeOpen.compareAndSet(false, true)) {
                try {
                    Files.deleteIfExists(toctouDbPath);
                    Files.createLink(toctouDbPath, toctouLockPath);
                } catch (Exception ignored) {}
            }
        };
        AccountStoreFile toctouFailVerifySf = new AccountStoreFile(toctouSnapDir.toFile(), 4272, verifyThrowOps);
        boolean toctouSaveOk = toctouFailVerifySf.save(newGenPayload);
        android.system.Os.BEFORE_OPEN_HOOK = null;
        // Probe OS POSIX fcntl lock BEFORE unlockStore(): MUST STILL BE HELD (child rc==42)!
        boolean lockStillHeldAfterToctouSnap = false;
        try {
            java.lang.Process p = new ProcessBuilder(
                    pyBin, "-c",
                    "import fcntl, os, sys\n"
                    + "fd = os.open(sys.argv[1], os.O_RDWR)\n"
                    + "try:\n"
                    + "    fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                    + "    sys.exit(0)\n"
                    + "except BlockingIOError:\n"
                    + "    sys.exit(42)\n",
                    toctouLockPath.toString()).start();
            lockStillHeldAfterToctouSnap = (p.waitFor() == 42);
        } catch (Exception ignored) {}
        AccountStoreFile.unlockStore(toctouLockTok, prodOps);
        // After unlockStore(), deferred alias fd is closed and POSIX lock is cleanly released (child rc==0)!
        boolean lockReleasedAfterUnlock = false;
        try {
            java.lang.Process p = new ProcessBuilder(
                    pyBin, "-c",
                    "import fcntl, os, sys\n"
                    + "fd = os.open(sys.argv[1], os.O_RDWR)\n"
                    + "try:\n"
                    + "    fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                    + "    sys.exit(0)\n"
                    + "except BlockingIOError:\n"
                    + "    sys.exit(42)\n",
                    toctouLockPath.toString()).start();
            lockReleasedAfterUnlock = (p.waitFor() == 0);
        } catch (Exception ignored) {}
        check("P4-save-snapshot-toctou-swap-to-lock-retains-posix-lock",
                swappedToLockBeforeOpen.get()
                        && !toctouSaveOk
                        && !Files.exists(toctouDbPath, LinkOption.NOFOLLOW_LINKS)
                        && lockStillHeldAfterToctouSnap
                        && lockReleasedAfterUnlock,
                "swapped=" + swappedToLockBeforeOpen.get()
                        + " saved=" + toctouSaveOk
                        + " dbExists=" + Files.exists(toctouDbPath, LinkOption.NOFOLLOW_LINKS)
                        + " held=" + lockStillHeldAfterToctouSnap
                        + " released=" + lockReleasedAfterUnlock);

        // 1b2) R5 P1/P2: Replace committed oh_accounts.db with a real POSIX FIFO right AFTER rename:
        // save() MUST return false immediately without blocking (no blocking Files.readAllBytes on pathname)!
        Path fifoDir = Files.createDirectory(tmpRoot.resolve("p-post-rename-fifo"));
        AccountStoreFile fifoSf = new AccountStoreFile(fifoDir.toFile(), 4248, prodOps);
        android.system.Os.AFTER_RENAME_HOOK = (from, to) -> {
            try {
                Files.deleteIfExists(Path.of(to));
                new ProcessBuilder("mkfifo", to).start().waitFor();
            } catch (Exception ignored) {}
        };
        boolean fifoSave = fifoSf.save(payload);
        android.system.Os.AFTER_RENAME_HOOK = null;
        check("P1-prod-save-post-rename-fifo-nonblocking", !fifoSave, "save accepted or blocked on post-rename FIFO!");

        // 1b3) R5 P4: While holding lockStore(), replace oh_accounts.db with a hardlink to oh_accounts.lock AFTER rename:
        // verifyCommitted0600 MUST reject via lstat() BEFORE Os.open() so oh_accounts.lock inode is NEVER opened/closed!
        Path hlLockDir = Files.createDirectory(tmpRoot.resolve("p-hardlink-lock"));
        AccountStoreFile hlLockSf = new AccountStoreFile(hlLockDir.toFile(), 4249, prodOps);
        Object heldTok = hlLockSf.lockStore();
        final Path hlLockPath = hlLockDir.resolve("oh_accounts.lock");
        final Path hlDbPath = hlLockDir.resolve("oh_accounts.db");
        android.system.Os.OPEN_LOG.clear();
        android.system.Os.AFTER_RENAME_HOOK = (from, to) -> {
            try {
                Files.deleteIfExists(Path.of(to));
                Files.createLink(Path.of(to), hlLockPath);
            } catch (Exception ignored) {}
        };
        boolean hlLockSave = hlLockSf.save(payload);
        android.system.Os.AFTER_RENAME_HOOK = null;
        boolean openedDbPath = android.system.Os.OPEN_LOG.contains(hlDbPath.toString());
        AccountStoreFile.unlockStore(heldTok, prodOps);
        check("P4-prod-save-hardlink-to-lock-no-open",
                !hlLockSave && !openedDbPath,
                "save=" + hlLockSave + " opens=" + android.system.Os.OPEN_LOG);

        // 1b3b) R10 P4: Rename committed oh_accounts.db away (so ownedFd keeps st_nlink==1, mode 0600, exact bytes!)
        // and place a different 0644 file at oh_accounts.db -> ONLY Os.lstat(target) catches the swap!
        Path moveSwapDir = Files.createDirectory(tmpRoot.resolve("p-rename-away-swap"));
        AccountStoreFile moveSwapSf = new AccountStoreFile(moveSwapDir.toFile(), 4251, prodOps);
        final Path movedAside = moveSwapDir.resolve("moved-aside.db");
        android.system.Os.AFTER_RENAME_HOOK = (from, to) -> {
            try {
                android.system.Os.moveKeepFdPath(Path.of(to), movedAside);
                Files.write(Path.of(to), payload);
                Files.setPosixFilePermissions(Path.of(to), mode0644);
            } catch (Exception ignored) {}
        };
        boolean moveSwapSave = moveSwapSf.save(payload);
        android.system.Os.AFTER_RENAME_HOOK = null;
        check("P4-prod-save-rename-away-and-swap-0644", !moveSwapSave,
                "save accepted renamed-away 0644 swap!");

        // 1b3c) R10 P3/P4 (Codex A6): Concurrent load() tightenExisting0600 paused BEFORE closing fd MUST block
        // lockStore() from opening oh_accounts.lock until tightenExisting0600 exits and closes its fd!
        Path raceDir = Files.createDirectory(tmpRoot.resolve("p-load-lock-race"));
        Path raceDb = Files.write(raceDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(raceDb, mode0644);
        CountDownLatch inTighten = new CountDownLatch(1);
        CountDownLatch releaseTighten = new CountDownLatch(1);
        AtomicBoolean tightenClosedBeforeLockOpen = new AtomicBoolean(false);
        AtomicBoolean tightenDone = new AtomicBoolean(false);
        AccountStoreFile.Ops raceOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) throws IOException {
                inTighten.countDown();
                try {
                    releaseTighten.await(5, TimeUnit.SECONDS);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
                prodOps.tightenExisting0600(file);
                tightenDone.set(true);
            }
            @Override public void prepareLock0600(File lockFile) throws IOException { prodOps.prepareLock0600(lockFile); }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile.LockIo raceLockIo = new AccountStoreFile.LockIo() {
            @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                tightenClosedBeforeLockOpen.set(tightenDone.get());
                final java.io.RandomAccessFile raf = new java.io.RandomAccessFile(f, "rw");
                return new AccountStoreFile.LockHandle() {
                    java.nio.channels.FileLock fl;
                    @Override public boolean tryLock() throws IOException { fl = raf.getChannel().tryLock(); return fl != null; }
                    @Override public void release() throws IOException { if (fl != null) { fl.release(); fl = null; } }
                    @Override public void close() throws IOException { try { release(); } finally { raf.close(); } }
                };
            }
            @Override public long nanoTime() { return System.nanoTime(); }
            @Override public void sleep(long ms) throws InterruptedException { Thread.sleep(ms); }
        };
        AccountStoreFile raceLoadSf = new AccountStoreFile(raceDir.toFile(), 4252, raceOps, raceLockIo);
        AccountStoreFile raceLockSf = new AccountStoreFile(raceDir.toFile(), 4252, raceOps, raceLockIo);
        Thread loadThread = new Thread(raceLoadSf::load);
        loadThread.start();
        check("P3-load-tighten-entered", inTighten.await(3, TimeUnit.SECONDS), "load did not enter tighten");
        // Deterministic rendezvous (zero timing assertions): wait until lockThread has added key to HELD_IN_PROCESS
        // (proven when a concurrent lockStore() immediately returns null) and either entered TIMED_WAITING/WAITING
        // (real code waiting for TIGHTENING_IN_PROCESS) or already opened lockFile (mutant skipping the wait).
        CountDownLatch lockOpened = new CountDownLatch(1);
        AtomicReference<AccountStoreFile.LockIo> raceLockIoRef = new AtomicReference<>();
        raceLockIoRef.set(new AccountStoreFile.LockIo() {
            @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                tightenClosedBeforeLockOpen.set(tightenDone.get());
                lockOpened.countDown();
                final java.io.RandomAccessFile raf = new java.io.RandomAccessFile(f, "rw");
                return new AccountStoreFile.LockHandle() {
                    java.nio.channels.FileLock fl;
                    @Override public boolean tryLock() throws IOException { fl = raf.getChannel().tryLock(); return fl != null; }
                    @Override public void release() throws IOException { if (fl != null) { fl.release(); fl = null; } }
                    @Override public void close() throws IOException { try { release(); } finally { raf.close(); } }
                };
            }
            @Override public long nanoTime() { return System.nanoTime(); }
            @Override public void sleep(long ms) throws InterruptedException { Thread.sleep(ms); }
        });
        AccountStoreFile raceLockSf2 = new AccountStoreFile(raceDir.toFile(), 4252, raceOps, raceLockIoRef.get());
        AtomicReference<Object> raceTokRef = new AtomicReference<>();
        CountDownLatch lockDone = new CountDownLatch(1);
        Thread lockThread = new Thread(() -> {
            raceTokRef.set(raceLockSf2.lockStore());
            lockDone.countDown();
        });
        lockThread.start();
        long waitDeadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (System.nanoTime() < waitDeadline) {
            Thread.State st = lockThread.getState();
            if (lockOpened.getCount() == 0 || st == Thread.State.TIMED_WAITING || st == Thread.State.WAITING) {
                break;
            }
            Thread.yield();
        }
        boolean openedWhileTightenActive = (lockOpened.getCount() == 0);
        releaseTighten.countDown();
        loadThread.join(3000);
        boolean gotLockAfterTighten = lockDone.await(3, TimeUnit.SECONDS);
        Object raceTok = raceTokRef.get();
        if (raceTok != null) AccountStoreFile.unlockStore(raceTok, raceOps);
        check("P3-load-tighten-waits-before-lockStore-opens",
                !openedWhileTightenActive && gotLockAfterTighten && raceTok != null && tightenClosedBeforeLockOpen.get(),
                "openedEarly=" + openedWhileTightenActive + " got=" + gotLockAfterTighten
                        + " tok=" + (raceTok != null) + " closedBeforeOpen=" + tightenClosedBeforeLockOpen.get());

        // 1b3d) R12 P3/P4 (Codex #4): If clock expires past LOCK_WAIT_MS while lockStore() is waiting for in-flight
        // load() tightening and tighten then finishes, lockStore() MUST return null and NEVER call io.open()!
        Path expDir = Files.createDirectory(tmpRoot.resolve("p-load-lock-expired"));
        Path expDb = Files.write(expDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(expDb, mode0644);
        CountDownLatch expInTighten = new CountDownLatch(1);
        CountDownLatch expReleaseTighten = new CountDownLatch(1);
        AtomicBoolean expPrepared = new AtomicBoolean(false);
        AtomicBoolean expOpened = new AtomicBoolean(false);
        java.util.concurrent.atomic.AtomicLong fakeClockNs = new java.util.concurrent.atomic.AtomicLong(1_000_000_000L);
        AccountStoreFile.Ops expOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) throws IOException {
                expInTighten.countDown();
                try { expReleaseTighten.await(5, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                prodOps.tightenExisting0600(file);
            }
            @Override public void prepareLock0600(File lockFile) throws IOException {
                expPrepared.set(true);
                prodOps.prepareLock0600(lockFile);
            }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile.LockIo expLockIo = new AccountStoreFile.LockIo() {
            @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                expOpened.set(true);
                throw new IOException("must not open after expired deadline");
            }
            @Override public long nanoTime() { return fakeClockNs.get(); }
            @Override public void sleep(long ms) {}
        };
        AccountStoreFile expLoadSf = new AccountStoreFile(expDir.toFile(), 4253, expOps, expLockIo);
        AccountStoreFile expLockSf = new AccountStoreFile(expDir.toFile(), 4253, expOps, expLockIo);
        Thread expLoadT = new Thread(expLoadSf::load);
        expLoadT.start();
        check("P3-exp-tighten-entered", expInTighten.await(3, TimeUnit.SECONDS), "exp load did not enter tighten");
        AtomicReference<Object> expTokRef = new AtomicReference<>(new Object());
        CountDownLatch expLockDone = new CountDownLatch(1);
        Thread expLockT = new Thread(() -> {
            expTokRef.set(expLockSf.lockStore());
            expLockDone.countDown();
        });
        expLockT.start();
        long expWaitDl = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (System.nanoTime() < expWaitDl) {
            Thread.State st = expLockT.getState();
            if (st == Thread.State.TIMED_WAITING || st == Thread.State.WAITING) break;
            Thread.yield();
        }
        // Advance fake clock past LOCK_WAIT_MS BEFORE releasing tighten -> waiter wakes with count==0 but expired deadline!
        fakeClockNs.addAndGet((AccountStoreFile.LOCK_WAIT_MS + 500L) * 1_000_000L);
        expReleaseTighten.countDown();
        expLoadT.join(3000);
        boolean expFinished = expLockDone.await(3, TimeUnit.SECONDS);
        check("P3-load-tighten-wait-expired-deadline-refuses-lock",
                expFinished && expTokRef.get() == null && !expPrepared.get() && !expOpened.get(),
                "finished=" + expFinished + " tok=" + expTokRef.get() + " prepared=" + expPrepared.get() + " opened=" + expOpened.get());
        // R25 GLM-A2: After tighten-wait timeout returns null, HELD_IN_PROCESS and LOCK_ACTIVE MUST be cleaned up
        // so both a follow-up lockStore() succeeds AND a follow-up load() tightens a 0644 DB immediately!
        Files.setPosixFilePermissions(expDb, mode0644);
        AccountStoreFile expFollowSf = new AccountStoreFile(expDir.toFile(), 4253, prodOps);
        expFollowSf.load();
        Set<PosixFilePermission> expFollowMode = Files.getPosixFilePermissions(expDb, LinkOption.NOFOLLOW_LINKS);
        Object expFollowTok = expFollowSf.lockStore();
        if (expFollowTok != null) AccountStoreFile.unlockStore(expFollowTok, prodOps);
        check("P3-load-tighten-timeout-cleans-lock-state-for-followup",
                expFollowTok != null && mode0600.equals(expFollowMode),
                "tok=" + expFollowTok + " mode=" + expFollowMode);

        // 1b4) R6 P3/P4: load() while this process holds oh_accounts.lock skips tightenExisting0600 (ZERO Os.open on oh_accounts.db)!
        Path lockedLoadDir = Files.createDirectory(tmpRoot.resolve("p-locked-load"));
        Path lockedLoadDb = Files.write(lockedLoadDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(lockedLoadDb, mode0644);
        AccountStoreFile lockedLoadSf = new AccountStoreFile(lockedLoadDir.toFile(), 4250, prodOps);
        Object heldTokLoad = lockedLoadSf.lockStore();
        android.system.Os.OPEN_LOG.clear();
        byte[] lockedRead = lockedLoadSf.load();
        boolean openedDuringLockedLoad = android.system.Os.OPEN_LOG.contains(lockedLoadDb.toString());
        AccountStoreFile.unlockStore(heldTokLoad, prodOps);
        check("P3-load-while-lock-held-skips-tighten",
                Arrays.equals(payload, lockedRead) && !openedDuringLockedLoad,
                "opens=" + android.system.Os.OPEN_LOG);
        // R14 P3-P4 (Codex #1): After unlockStore() WITHOUT a save(), the deferred tighten MUST have tightened
        // the legacy 0644 oh_accounts.db to 0600!
        check("P3-locked-load-then-unlock-without-save-tightens-0644",
                mode0600.equals(Files.getPosixFilePermissions(lockedLoadDb, LinkOption.NOFOLLOW_LINKS)),
                "modeAfterUnlock=" + Files.getPosixFilePermissions(lockedLoadDb, LinkOption.NOFOLLOW_LINKS));

        // 1b5) R15 P3 (Codex #1): Unlock race cannot lose deferred chmod!
        // Pause unlockStore() inside its deferred tighten (AFTER LOCK_ACTIVE is cleared, BEFORE HELD_IN_PROCESS.remove),
        // reset db to 0644, and run a second load() on another thread -> second load() sees !LOCK_ACTIVE and tightens
        // the db itself (rather than deferring into PENDING_TIGHTEN_AFTER_UNLOCK which unlock already drained)!
        Path ulRaceDir = Files.createDirectory(tmpRoot.resolve("p-unlock-race"));
        Path ulRaceDb = Files.write(ulRaceDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(ulRaceDb, mode0644);
        CountDownLatch inUnlockTighten = new CountDownLatch(1);
        CountDownLatch releaseUnlockTighten = new CountDownLatch(1);
        AtomicInteger ulTightenCalls = new AtomicInteger(0);
        AccountStoreFile.Ops ulRaceOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) throws IOException {
                int n = ulTightenCalls.incrementAndGet();
                prodOps.tightenExisting0600(file);
                if (n == 1) {
                    // Simulate another 0644 file present right as unlock paused before HELD_IN_PROCESS.remove!
                    Files.setPosixFilePermissions(file.toPath(), mode0644);
                    inUnlockTighten.countDown();
                    try { releaseUnlockTighten.await(5, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                }
            }
            @Override public void prepareLock0600(File lockFile) throws IOException { prodOps.prepareLock0600(lockFile); }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile ulRaceSf = new AccountStoreFile(ulRaceDir.toFile(), 4254, ulRaceOps);
        Object ulTok = ulRaceSf.lockStore();
        ulRaceSf.load(); // defers while LOCK_ACTIVE is held
        Thread ulThread = new Thread(() -> AccountStoreFile.unlockStore(ulTok, ulRaceOps));
        ulThread.start();
        check("P3-unlock-race-entered", inUnlockTighten.await(3, TimeUnit.SECONDS), "unlock did not enter tighten");
        // Second load() runs while HELD_IN_PROCESS still holds key but LOCK_ACTIVE is already cleared!
        ulRaceSf.load();
        releaseUnlockTighten.countDown();
        ulThread.join(3000);
        check("P3-unlock-race-never-loses-deferred-chmod",
                ulTightenCalls.get() == 2
                        && mode0600.equals(Files.getPosixFilePermissions(ulRaceDb, LinkOption.NOFOLLOW_LINKS)),
                "calls=" + ulTightenCalls.get()
                        + " mode=" + Files.getPosixFilePermissions(ulRaceDb, LinkOption.NOFOLLOW_LINKS));

        // 1b6) R15 P3 (Codex #2): lockStore() timeout MUST NOT synchronously block on a deferred tighten!
        // First load() blocks inside tighten; lockStore() waits on TIGHTENING_IN_PROCESS; second load() defers;
        // fake clock expires -> lockStore() MUST return null promptly EVEN WHILE the deferred tighten is blocked!
        Path toDir = Files.createDirectory(tmpRoot.resolve("p-lock-timeout-async-tighten"));
        Path toDb = Files.write(toDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(toDb, mode0644);
        CountDownLatch toFirstEntered = new CountDownLatch(1);
        CountDownLatch toFirstRelease = new CountDownLatch(1);
        CountDownLatch toSecondEntered = new CountDownLatch(1);
        CountDownLatch toSecondRelease = new CountDownLatch(1);
        CountDownLatch toSecondFinished = new CountDownLatch(1);
        AtomicInteger toTightenSeq = new AtomicInteger(0);
        java.util.concurrent.atomic.AtomicLong toClockNs = new java.util.concurrent.atomic.AtomicLong(1_000_000_000L);
        AccountStoreFile.Ops toOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) throws IOException {
                int n = toTightenSeq.incrementAndGet();
                if (n == 1) {
                    toFirstEntered.countDown();
                    try { toFirstRelease.await(5, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                } else {
                    toSecondEntered.countDown();
                    try { toSecondRelease.await(5, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                    prodOps.tightenExisting0600(file);
                    toSecondFinished.countDown();
                }
            }
            @Override public void prepareLock0600(File lockFile) throws IOException { prodOps.prepareLock0600(lockFile); }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile.LockIo toLockIo = new AccountStoreFile.LockIo() {
            @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                throw new IOException("must not open after expired deadline");
            }
            @Override public long nanoTime() { return toClockNs.get(); }
            @Override public void sleep(long ms) {}
        };
        AccountStoreFile toLoadSf = new AccountStoreFile(toDir.toFile(), 4255, toOps, toLockIo);
        AccountStoreFile toLockSf = new AccountStoreFile(toDir.toFile(), 4255, toOps, toLockIo);
        Thread toFirstLoadT = new Thread(toLoadSf::load);
        toFirstLoadT.start();
        check("P3-timeout-first-tighten-entered", toFirstEntered.await(3, TimeUnit.SECONDS), "first load did not enter");
        AtomicReference<Object> toTokRef = new AtomicReference<>(new Object());
        CountDownLatch toLockDone = new CountDownLatch(1);
        Thread toLockT = new Thread(() -> {
            toTokRef.set(toLockSf.lockStore());
            toLockDone.countDown();
        });
        toLockT.start();
        long toWaitDl = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (System.nanoTime() < toWaitDl) {
            Thread.State st = toLockT.getState();
            if (st == Thread.State.TIMED_WAITING || st == Thread.State.WAITING) break;
            Thread.yield();
        }
        // Second load() sees LOCK_ACTIVE and defers into PENDING_TIGHTEN_AFTER_UNLOCK!
        toLoadSf.load();
        // Expire fake clock -> lockStore() times out and MUST return null immediately even though second tighten blocks!
        toClockNs.addAndGet((AccountStoreFile.LOCK_WAIT_MS + 500L) * 1_000_000L);
        boolean toLockReturnedPromptly = toLockDone.await(1, TimeUnit.SECONDS);
        boolean toSecondStartedWhileBlocked = toSecondEntered.await(2, TimeUnit.SECONDS);
        toSecondRelease.countDown();
        toFirstRelease.countDown();
        toFirstLoadT.join(3000);
        boolean toSecondDone = toSecondFinished.await(3, TimeUnit.SECONDS);
        check("P3-lockStore-timeout-does-not-block-on-deferred-tighten",
                toLockReturnedPromptly && toTokRef.get() == null
                        && toSecondStartedWhileBlocked && toSecondDone
                        && mode0600.equals(Files.getPosixFilePermissions(toDb, LinkOption.NOFOLLOW_LINKS)),
                "prompt=" + toLockReturnedPromptly + " tok=" + toTokRef.get()
                        + " asyncStart=" + toSecondStartedWhileBlocked + " asyncDone=" + toSecondDone
                        + " mode=" + Files.getPosixFilePermissions(toDb, LinkOption.NOFOLLOW_LINKS));

        // 1b7) R16 P3 (Codex #4): If prepareLock0600() consumes >= LOCK_WAIT_MS on the monotonic clock,
        // lockStore() MUST refuse with null BEFORE calling io.open()/tryLock()!
        Path prepExpDir = Files.createDirectory(tmpRoot.resolve("p-prepare-expired"));
        AtomicBoolean prepExpOpened = new AtomicBoolean(false);
        java.util.concurrent.atomic.AtomicLong prepExpClockNs = new java.util.concurrent.atomic.AtomicLong(2_000_000_000L);
        AccountStoreFile.Ops prepExpOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) throws IOException { prodOps.tightenExisting0600(file); }
            @Override public void prepareLock0600(File lockFile) throws IOException {
                prodOps.prepareLock0600(lockFile);
                prepExpClockNs.addAndGet((AccountStoreFile.LOCK_WAIT_MS + 1L) * 1_000_000L);
            }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile.LockIo prepExpIo = new AccountStoreFile.LockIo() {
            @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                prepExpOpened.set(true);
                return new AccountStoreFile.LockHandle() {
                    @Override public boolean tryLock() { return true; }
                    @Override public void release() {}
                    @Override public void close() {}
                };
            }
            @Override public long nanoTime() { return prepExpClockNs.get(); }
            @Override public void sleep(long ms) {}
        };
        AccountStoreFile prepExpSf = new AccountStoreFile(prepExpDir.toFile(), 4256, prepExpOps, prepExpIo);
        Object prepExpTok = prepExpSf.lockStore();
        if (prepExpTok != null) AccountStoreFile.unlockStore(prepExpTok, prepExpOps);
        check("P3-prepareLock0600-expired-deadline-refuses-lock",
                prepExpTok == null && !prepExpOpened.get(),
                "tok=" + prepExpTok + " opened=" + prepExpOpened.get());
        // R25 GLM-A2: After prepareLock0600 timeout returns null, HELD_IN_PROCESS and LOCK_ACTIVE MUST be cleaned up
        // so both a follow-up lockStore() succeeds AND a follow-up load() tightens a 0644 DB immediately!
        Path prepExpDb = Files.write(prepExpDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(prepExpDb, mode0644);
        AccountStoreFile prepExpFollowSf = new AccountStoreFile(prepExpDir.toFile(), 4256, prodOps);
        prepExpFollowSf.load();
        Set<PosixFilePermission> prepFollowMode = Files.getPosixFilePermissions(prepExpDb, LinkOption.NOFOLLOW_LINKS);
        Object prepFollowTok = prepExpFollowSf.lockStore();
        if (prepFollowTok != null) AccountStoreFile.unlockStore(prepFollowTok, prodOps);
        check("P3-prepareLock0600-timeout-cleans-lock-state-for-followup",
                prepFollowTok != null && mode0600.equals(prepFollowMode),
                "tok=" + prepFollowTok + " mode=" + prepFollowMode);

        // 1b8) R19 P3 (Codex #1): AssertionError from tightenExisting0600() in load() MUST NOT escape or lose read bytes!
        Path errLoadDir = Files.createDirectory(tmpRoot.resolve("p-load-tighten-error"));
        Path errLoadDb = Files.write(errLoadDir.resolve("oh_accounts.db"), payload);
        Files.setPosixFilePermissions(errLoadDb, mode0644);
        AccountStoreFile.Ops errLoadOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) { throw new AssertionError("injected tighten Error"); }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile errLoadSf = new AccountStoreFile(errLoadDir.toFile(), 4257, errLoadOps);
        byte[] errLoadBytes = null;
        Throwable errLoadThrown = null;
        try {
            errLoadBytes = errLoadSf.load();
        } catch (Throwable t) {
            errLoadThrown = t;
        }
        check("P3-load-tighten-error-never-escapes-or-loses-read",
                errLoadThrown == null && Arrays.equals(payload, errLoadBytes),
                "thrown=" + errLoadThrown + " bytesOk=" + Arrays.equals(payload, errLoadBytes));

        // 1b8b) R23 P1 (Codex #3): TempWriter.close() throwing IOException AFTER rename + fsyncDir +
        // verifyCommitted0600 succeeded MUST STILL return true from save() so caller/memory never split from disk!
        Path postCloseDir = Files.createDirectory(tmpRoot.resolve("p-save-post-commit-close-ioex"));
        AccountStoreFile.Ops postCloseOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException {
                final AccountStoreFile.TempWriter inner = prodOps.openTemp0600(tmp);
                return new AccountStoreFile.TempWriter() {
                    @Override public void writeAndSync(byte[] d) throws IOException { inner.writeAndSync(d); }
                    @Override public boolean verifyCommitted0600(File tgt, byte[] exp) throws IOException {
                        return inner.verifyCommitted0600(tgt, exp);
                    }
                    @Override public void close() throws IOException {
                        inner.close();
                        throw new IOException("injected post-commit staging close IOException");
                    }
                };
            }
            @Override public void tightenExisting0600(File file) throws IOException { prodOps.tightenExisting0600(file); }
            @Override public void prepareLock0600(File lockFile) throws IOException { prodOps.prepareLock0600(lockFile); }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        AccountStoreFile postCloseSf = new AccountStoreFile(postCloseDir.toFile(), 4258, postCloseOps);
        boolean postCloseSaved = postCloseSf.save(payload);
        byte[] postCloseRead = postCloseSf.load();
        check("P1-save-staging-close-ioex-after-verified-commit-returns-true",
                postCloseSaved && Arrays.equals(payload, postCloseRead)
                        && mode0600.equals(Files.getPosixFilePermissions(
                                postCloseDir.resolve("oh_accounts.db"), LinkOption.NOFOLLOW_LINKS)),
                "saved=" + postCloseSaved + " readOk=" + Arrays.equals(payload, postCloseRead));

        // 1b9) R19 P3 (Codex #2): 4 blocked workers + 33 queued distinct stores (37 total > 4+32) -> 37th store MUST NOT
        // be rejected/dropped and MUST tighten to 0600 once the 4 blocked workers drain!
        CountDownLatch satAll4Entered = new CountDownLatch(4);
        CountDownLatch satRelease4 = new CountDownLatch(1);
        CountDownLatch sat37Done = new CountDownLatch(37);
        AtomicInteger satStarted = new AtomicInteger(0);
        Path[] satDbs = new Path[37];
        AccountStoreFile.Ops satOps = new AccountStoreFile.Ops() {
            @Override public void rename(String from, String to) throws IOException { prodOps.rename(from, to); }
            @Override public void fsyncDir(File d) throws IOException { prodOps.fsyncDir(d); }
            @Override public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                    java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
                return prodOps.readPriorSnapshotIfSafe(file, lockDev, lockIno, deferredLockAliasCloses);
            }
            @Override public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException { return prodOps.openTemp0600(tmp); }
            @Override public void tightenExisting0600(File file) throws IOException {
                int idx = satStarted.incrementAndGet();
                if (idx <= 4) {
                    satAll4Entered.countDown();
                    try { satRelease4.await(5, TimeUnit.SECONDS); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
                }
                prodOps.tightenExisting0600(file);
                sat37Done.countDown();
            }
            @Override public void warn(String m) {}
            @Override public void error(String m) {}
        };
        for (int sIdx = 0; sIdx < 37; sIdx++) {
            Path sd = Files.createDirectory(tmpRoot.resolve("p-sat-" + sIdx));
            satDbs[sIdx] = Files.write(sd.resolve("oh_accounts.db"), payload);
            Files.setPosixFilePermissions(satDbs[sIdx], mode0644);
            AccountStoreFile sfForLoad = new AccountStoreFile(sd.toFile(), 4300 + sIdx, satOps);
            AccountStoreFile.LockIo failOpenIo = new AccountStoreFile.LockIo() {
                @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                    // While LOCK_ACTIVE is set on this store, trigger a deferred load(), then fail open -> async tighten!
                    sfForLoad.load();
                    throw new IOException("injected lock open failure");
                }
                @Override public long nanoTime() { return System.nanoTime(); }
                @Override public void sleep(long ms) {}
            };
            AccountStoreFile sfForLock = new AccountStoreFile(sd.toFile(), 4300 + sIdx, satOps, failOpenIo);
            sfForLock.lockStore();
            if (sIdx == 3) {
                satAll4Entered.await(3, TimeUnit.SECONDS);
            }
        }
        satRelease4.countDown();
        boolean all37Tightened = sat37Done.await(5, TimeUnit.SECONDS);
        boolean db37Mode0600 = mode0600.equals(Files.getPosixFilePermissions(satDbs[36], LinkOption.NOFOLLOW_LINKS));
        check("P3-deferred-tighten-37th-store-never-dropped-under-saturation",
                all37Tightened && db37Mode0600,
                "all37=" + all37Tightened + " rem=" + sat37Done.getCount()
                        + " mode37=" + Files.getPosixFilePermissions(satDbs[36], LinkOption.NOFOLLOW_LINKS));

        // 1c) STORE_OPS.tightenExisting0600 opens with O_NONBLOCK so FIFO swap between lstat and open never blocks!
        Files.setPosixFilePermissions(prodDb, mode0644);
        android.system.Os.OPEN_FLAGS.clear();
        prodSf.load();
        boolean sawNonblock = false;
        for (int fl : android.system.Os.OPEN_FLAGS) {
            if ((fl & android.system.OsConstants.O_NONBLOCK) != 0) sawNonblock = true;
        }
        check("P3-prod-tighten-uses-o-nonblock",
                sawNonblock && mode0600.equals(Files.getPosixFilePermissions(prodDb, LinkOption.NOFOLLOW_LINKS)),
                "flags=" + android.system.Os.OPEN_FLAGS);

        // 2) save() refuses pre-existing symlink at oh_accounts.db BEFORE opening any temp file!
        Path symDbDir = Files.createDirectory(tmpRoot.resolve("p-sym-db"));
        Path dbVictim = Files.writeString(tmpRoot.resolve("db-victim.txt"), "DB-ORIG");
        Files.createSymbolicLink(symDbDir.resolve("oh_accounts.db"), dbVictim);
        AccountStoreFile symDbSf = new AccountStoreFile(symDbDir.toFile(), 4245, prodOps);
        android.system.Os.OPEN_LOG.clear();
        check("P1-save-refuses-symlink-db", !symDbSf.save("HACKED".getBytes()) && android.system.Os.OPEN_LOG.isEmpty(),
                "save overwrote symlink db or opened temp! opens=" + android.system.Os.OPEN_LOG);
        check("P1-save-symlink-db-victim-untouched", "DB-ORIG".equals(Files.readString(dbVictim)), "victim changed!");

        // 3) Hard-linked oh_accounts.db (st_nlink > 1) -> prod STORE_OPS.tightenExisting0600 skips chmod!
        Path hlDir = Files.createDirectory(tmpRoot.resolve("p-hardlink"));
        Path hlTarget = Files.write(tmpRoot.resolve("hl-target.bin"), payload);
        Files.setPosixFilePermissions(hlTarget, mode0644);
        Files.createLink(hlDir.resolve("oh_accounts.db"), hlTarget);
        AccountStoreFile hlSf = new AccountStoreFile(hlDir.toFile(), 4246, prodOps);
        byte[] hlRead = hlSf.load();
        check("P3-prod-hardlink-skipped",
                Arrays.equals(payload, hlRead) && mode0644.equals(Files.getPosixFilePermissions(hlTarget, LinkOption.NOFOLLOW_LINKS)),
                "hl mode=" + Files.getPosixFilePermissions(hlTarget, LinkOption.NOFOLLOW_LINKS));

        // 4) lockStore() with real STORE_OPS runs prepareLock0600 BEFORE io.open and ZERO Os.open while lock held!
        Path lockProdDir = Files.createDirectory(tmpRoot.resolve("p-prod-lock"));
        android.system.Os.OPEN_LOG.clear();
        android.system.Os.OPEN_FDS.clear();
        final AtomicInteger opensAtChannelOpen = new AtomicInteger(-1);
        AccountStoreFile.LockIo spyIo = new AccountStoreFile.LockIo() {
            @Override public AccountStoreFile.LockHandle open(File f) throws IOException {
                opensAtChannelOpen.set(android.system.Os.OPEN_LOG.size());
                final java.io.RandomAccessFile raf = new java.io.RandomAccessFile(f, "rw");
                return new AccountStoreFile.LockHandle() {
                    java.nio.channels.FileLock fl;
                    @Override public boolean tryLock() throws IOException {
                        fl = raf.getChannel().tryLock();
                        return fl != null;
                    }
                    @Override public void release() throws IOException {
                        if (fl != null) { fl.release(); fl = null; }
                    }
                    @Override public void close() throws IOException {
                        try { release(); } finally { raf.close(); }
                    }
                };
            }
            @Override public long nanoTime() { return System.nanoTime(); }
            @Override public void sleep(long ms) throws InterruptedException { Thread.sleep(ms); }
        };
        AccountStoreFile lockProdSf = new AccountStoreFile(lockProdDir.toFile(), 4247, prodOps, spyIo);
        Object prodTok = lockProdSf.lockStore();
        int opensAfterLock = android.system.Os.OPEN_LOG.size();
        Path prodLockFile = lockProdDir.resolve("oh_accounts.lock");
        check("P4-prod-lock-acquired-0600",
                prodTok != null && mode0600.equals(Files.getPosixFilePermissions(prodLockFile, LinkOption.NOFOLLOW_LINKS)),
                "tok=" + prodTok);
        check("P4-prod-lock-prepare-before-open-zero-after",
                opensAtChannelOpen.get() > 0 && opensAfterLock == opensAtChannelOpen.get()
                        && android.system.Os.OPEN_FDS.isEmpty(),
                "atOpen=" + opensAtChannelOpen.get() + " after=" + opensAfterLock
                        + " openFds=" + android.system.Os.OPEN_FDS.size());
        AccountStoreFile.unlockStore(prodTok, prodOps);
    }
}
"""

SOURCE_AUDITS = [
    ("AppSchedulerBridge gates publishD2AccountEndpointIfOwner by GmsD2Feature.enabled()",
     SCHED,
     r"if \(adapter\.core\.GmsD2Feature\.enabled\(\)\) \{\s*new android\.os\.Handler\(android\.os\.Looper\.getMainLooper\(\)\)\.post\(\s*\(\) -> adapter\.account\.AccountManagerAdapter\.getInstance\(\)\.publishD2AccountEndpointIfOwner\(\)\);\s*\}"),
    ("STORE_OPS.openTemp0600 uses O_RDWR|O_CREAT|O_EXCL|O_NOFOLLOW 0600 + fchmod + pread verify + explicit Os.close(ownedFd) + unlink cleanup",
     ADAPTER,
     r"android\.system\.Os\.open\(tmp\.getPath\(\),\s*android\.system\.OsConstants\.O_RDWR\s*\| android\.system\.OsConstants\.O_CREAT\s*\| android\.system\.OsConstants\.O_EXCL\s*\| android\.system\.OsConstants\.O_NOFOLLOW,\s*0600\);.*android\.system\.Os\.fchmod\(fd, 0600\);.*android\.system\.Os\.pread\(ownedFd,.*android\.system\.Os\.close\(ownedFd\);.*android\.system\.Os\.unlink\(tmp\.getPath\(\)\);"),
    ("STORE_OPS.tightenExisting0600 checks lstat S_ISREG + O_RDONLY|O_NOFOLLOW + fstat + fchmod 0600",
     ADAPTER,
     r"android\.system\.Os\.lstat\(file\.getPath\(\)\);.*S_ISREG\(st\.st_mode\).*O_RDONLY\s*\| android\.system\.OsConstants\.O_NOFOLLOW.*android\.system\.Os\.fstat\(fd\);.*android\.system\.Os\.fchmod\(fd, 0600\);"),
    ("AndroidHost.installedIdentity uses PackageManagerAdapter.d2Installation without M4-03 flag dependency",
     ADAPTER,
     r"adapter\.packagemanager\.PackageManagerAdapter\.d2Installation\(expectedUid, pkg\);"),
    ("AccountStoreFile.save() resolves lockKey outside synchronized (HELD_IN_PROCESS)",
     STORE,
     r"final String lk = lockKey\(new File\(dir, LOCK\)\);\s*synchronized \(HELD_IN_PROCESS\) \{\s*PENDING_TIGHTEN_AFTER_UNLOCK\.remove\(lk\);\s*\}"),
    ("ForwardingResponse.onResult() runs onResultObserver BEFORE enqueuing delegate.onResult()",
     ADAPTER,
     r"sawResult\.set\(true\);\s*if \(onResultObserver != null && value != null\) \{\s*try \{\s*onResultObserver\.accept\(value\);\s*\} catch \(RuntimeException ignored\) \{\s*\}\s*\}\s*if \(delegate != null\) \{\s*response\(delegate\)\.onResult\("),
    ("finishSessionOnRemoteChain ABORTED intercept delivers terminal REMOTE_EXCEPTION instead of forwarding BAD_REQUEST",
     ADAPTER,
     r"if \(advanceState\.get\(\) == 3\) \{\s*if \(responseDelivered\.compareAndSet\(false, true\) && response != null\) \{\s*response\(response\)\.onError\(AccountLogic\.ERROR_CODE_REMOTE_EXCEPTION, \"remote account service unavailable\"\);\s*\}\s*return true;\s*\}"),
    ("AccountStoreFile.save() uses single-open readPriorSnapshotIfSafe without Files.readAllBytes",
     STORE,
     r"ops\.readPriorSnapshotIfSafe\(f, lockDev, lockIno, deferredAliases\)"),
]

# Targeted mutations covering EVERY row M1-M8, P1-P4, and every R2+R3 regression fix.
MUTATIONS = [
    ("M1-off-queries-gms", ADAPTER,
     '            boolean queryGms = d2Enabled && !servingPeer && !"com.google.android.gms".equals(ctx.getPackageName());',
     '            boolean queryGms = !servingPeer && !"com.google.android.gms".equals(ctx.getPackageName());'),
    ("M1-d2-on-caches-stale-pm-under-bms-id", ADAPTER,
     '            if (!adapter.core.GmsD2Feature.enabled()) {\n                List<AccountLogic.Authenticator> cached = mOffAuthenticators;\n                if (cached != null) return cached;\n                synchronized (mOffAuthLock) {\n                    cached = mOffAuthenticators;\n                    if (cached != null) return cached;\n                    if (adapter.core.GmsD2Feature.enabled()) {\n                        return discover(true);\n                    }\n                    List<AccountLogic.Authenticator> list = discover(false);\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        mOffAuthenticators = list;\n                    }\n                    return list;\n                }\n            }\n            // Under D2 ON, never pin GMS discovery metadata across BMS vs AndroidPackageResolver refresh\n            // windows (or transient PM/XML errors): always query live PM metadata (backed by PM\'s own\n            // in-memory parsed-APK cache and invalidated on BMS package events).\n            return discover(true);',
     '            if (!adapter.core.GmsD2Feature.enabled()) {\n                List<AccountLogic.Authenticator> cached = mOffAuthenticators;\n                if (cached != null && cached.size() == 1) return cached;\n                synchronized (mOffAuthLock) {\n                    cached = mOffAuthenticators;\n                    if (cached != null && cached.size() == 1) return cached;\n                    List<AccountLogic.Authenticator> list = discover(false);\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        mOffAuthenticators = list;\n                    }\n                    return list;\n                }\n            }\n            List<AccountLogic.Authenticator> cached = mOffAuthenticators;\n            if (cached != null && cached.size() >= 2) return cached;\n            List<AccountLogic.Authenticator> fresh = discover(true);\n            if (fresh.size() >= 2) mOffAuthenticators = fresh;\n            return fresh;'),
    ("M1-conc-d2-off-overwrites-cache", ADAPTER,
     '                synchronized (mOffAuthLock) {\n                    cached = mOffAuthenticators;\n                    if (cached != null) return cached;\n                    if (adapter.core.GmsD2Feature.enabled()) {\n                        return discover(true);\n                    }\n                    List<AccountLogic.Authenticator> list = discover(false);\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        mOffAuthenticators = list;\n                    }\n                    return list;\n                }',
     '                List<AccountLogic.Authenticator> list = discover(false);\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    mOffAuthenticators = list;\n                }\n                return list;'),
    ("M1-d2-off-skips-caching-empty-list", ADAPTER,
     '                    List<AccountLogic.Authenticator> list = discover(false);\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        mOffAuthenticators = list;\n                    }',
     '                    List<AccountLogic.Authenticator> list = discover(false);\n                    if (!list.isEmpty() && !adapter.core.GmsD2Feature.enabled()) {\n                        mOffAuthenticators = list;\n                    }'),
    ("M2-publish-ignores-d2-flag", ADAPTER,
     '    public void publishD2AccountEndpointIfOwner() {\n        drainPendingRegCloses();\n        if (!adapter.core.GmsD2Feature.enabled()) return;',
     '    public void publishD2AccountEndpointIfOwner() {\n        drainPendingRegCloses();\n        if (false) return;'),
    ("M2-publish-ignores-process-name", ADAPTER,
     '            if (a.uid == ownUid && ownPkg.equals(a.packageName) && proc.equals(processNameOf(a))) {',
     '            if (a.uid == ownUid && ownPkg.equals(a.packageName)) {'),
    ("M2-mid-register-d2-off-not-closed", ADAPTER,
     '            if (!adapter.core.GmsD2Feature.enabled()\n                    || (mTransportOverride == null\n                            && !adapter.activity.D2RemoteServiceBindings.isCurrentListener(listenerId))) {\n                closeRegSafely(reg);\n                return;\n            }',
     '            if (false) {\n                closeRegSafely(reg);\n                return;\n            }'),
    ("M2-dead-listener-not-republished", ADAPTER,
     '    private boolean isAccountPublicationLive() {\n        if (mD2AccountReg == null) return false;\n        if (mTransportOverride == null) {\n            return adapter.activity.D2RemoteServiceBindings.isCurrentListener(mD2AccountListenerIdentity);\n        }\n        java.util.function.BooleanSupplier probe = mListenerLiveProbeForTest;\n        return probe == null || probe.getAsBoolean();\n    }',
     '    private boolean isAccountPublicationLive() {\n        return mD2AccountReg != null;\n    }'),
    ("M2-reg-close-error-dropped", ADAPTER,
     '        } catch (RuntimeException e) {\n            enqueuePendingRegClose(reg);',
     '        } catch (RuntimeException e) {\n            // dropped'),
    ("M3-open-skips-bms-identity", ADAPTER,
     '                        if (bmsId == null || bmsId.uid != peer.uid || !vPkg.equals(bmsId.packageName)) {\n                            throw new SecurityException("D2 account caller BMS identity unverified");',
     '                        if (false) {\n                            throw new SecurityException("D2 account caller BMS identity unverified");'),
    ("M3-rpc-skips-requireSame", ADAPTER,
     '            mPeer.identity.requireSame(current);',
     '            if (current == null) mPeer.identity.requireSame(current);'),
    ("M4-allow-getPassword", ADAPTER,
     '        @Override public String getPassword(Account account) { throw deny("getPassword"); }',
     '        @Override public String getPassword(Account account) { return null; }'),
    ("M4-skip-opPkg-check", ADAPTER,
     '            if (opPackageName == null || !opPackageName.equals(mPeer.verifiedPkg)) {',
     '            if (false && (opPackageName == null || !opPackageName.equals(mPeer.verifiedPkg))) {'),
    ("M5-loser-close-error-dropped", ADAPTER,
     '        } catch (RuntimeException e) {\n            enqueuePendingClose(binding);',
     '        } catch (RuntimeException e) {\n            // dropped'),
    ("M5-stale-gen-evicts-newer", ADAPTER,
     '                } else if (isNewerIdentity(ownerId, current.identity)) {',
     '                } else if (true) {'),
    ("M5-finally-close-d2-off-not-flushed", ADAPTER,
     '            if (closedInFinally && !adapter.core.GmsD2Feature.enabled()) {\n                try {\n                    closeAllClientBindings();\n                } catch (Error e2) {\n                    if (firstFinallyErr == null) {\n                        firstFinallyErr = e2;\n                    } else if (firstFinallyErr != e2) {\n                        firstFinallyErr.addSuppressed(e2);\n                    }\n                }\n            }',
     '            if (false && closedInFinally) { closeAllClientBindings(); }'),
    ("M5-first-bms-error-off-leaves-bindings", ADAPTER,
     '        try {\n            ownerId = mHost.installedIdentity(owner.uid, owner.packageName);\n        } catch (Error e) {\n            try {\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    closeAllClientBindings();\n                }\n            } catch (Error e2) {\n                if (e != e2) e.addSuppressed(e2);\n            }\n            throw e;\n        }',
     '        ownerId = mHost.installedIdentity(owner.uid, owner.packageName);'),
    ("M5-loser-skips-final-bms-check", ADAPTER,
     '            if (winner != null && !ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {',
     '            if (winner == candidate && !ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {'),
    ("M7-d2-off-optionsWithCaller-copies-bundle", ADAPTER,
     '        final boolean isolate = peer != null || adapter.core.GmsD2Feature.enabled();\n        final Bundle options = optionsIn == null ? new Bundle()\n                : (isolate ? new Bundle(optionsIn) : optionsIn);',
     '        final Bundle options = optionsIn == null ? new Bundle() : new Bundle(optionsIn);'),
    ("P3-unlock-skips-deferred-tighten", STORE,
     '        try {\n            finishUnlockAndTightenIfDeferred(t.dir, t.key, ops);\n        } catch (Error e) {',
     '        try {\n            if (false) finishUnlockAndTightenIfDeferred(t.dir, t.key, ops);\n        } catch (Error e) {'),
    ("P3-unlock-race-uses-held-instead-of-lock-active", STORE,
     '        synchronized (HELD_IN_PROCESS) {\n            if (!LOCK_ACTIVE.contains(key)) {\n                TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);\n                enteredTighten = true;\n            } else {\n                PENDING_TIGHTEN_AFTER_UNLOCK.add(key);\n            }\n        }',
     '        synchronized (HELD_IN_PROCESS) {\n            if (!HELD_IN_PROCESS.contains(key)) {\n                TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);\n                enteredTighten = true;\n            } else {\n                PENDING_TIGHTEN_AFTER_UNLOCK.add(key);\n            }\n        }'),
    ("P3-lockStore-failure-tightens-synchronously", STORE,
     '                try {\n                    scheduleDeferredTightenOnLockFailure(dir, key, ops);\n                } catch (Error e) {',
     '                try {\n                    finishUnlockAndTightenIfDeferred(dir, key, ops);\n                } catch (Error e) {'),
    ("P3-save-lockKey-inside-monitor", STORE,
     '            final String lk = lockKey(new File(dir, LOCK));\n            synchronized (HELD_IN_PROCESS) {\n                PENDING_TIGHTEN_AFTER_UNLOCK.remove(lk);\n            }',
     '            synchronized (HELD_IN_PROCESS) {\n                PENDING_TIGHTEN_AFTER_UNLOCK.remove(lockKey(new File(dir, LOCK)));\n            }'),
    ("M5-drainPendingCloses-error-off-leaves-bindings", ADAPTER,
     '    private ClientBindingEntry openRemoteEntry(AccountLogic.Authenticator owner) {\n        try {\n            drainPendingCloses();\n        } catch (Error e) {\n            try {\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    closeAllClientBindings();\n                }\n            } catch (Error e2) {\n                if (e != e2) e.addSuppressed(e2);\n            }\n            throw e;\n        }',
     '    private ClientBindingEntry openRemoteEntry(AccountLogic.Authenticator owner) {\n        drainPendingCloses();'),
    ("M7-getAuthToken-d2-off-copies-options", ADAPTER,
     '        final boolean isolate = peer != null || d2Enabled;\n        final Bundle effectiveOptions = options == null ? null : (isolate ? new Bundle(options) : options);',
     '        final boolean isolate = peer != null || d2Enabled;\n        final Bundle effectiveOptions = options == null ? null : new Bundle(options);'),
    ("M5-d2-off-does-not-flush", ADAPTER,
     '        if (!adapter.core.GmsD2Feature.enabled()) {\n            closeAllClientBindings();\n            return null;\n        }\n        ensurePublishedIfOwner();\n        if (PEER_CALL.get() != null || accountType == null) return null;',
     '        if (!adapter.core.GmsD2Feature.enabled()) {\n            return null;\n        }\n        ensurePublishedIfOwner();\n        if (PEER_CALL.get() != null || accountType == null) return null;'),
    ("M6-anti-spoof-type-filter-dropped", ADAPTER,
     '                Account[] rem = mgr.getAccountsAsUser(null, userId, opPackageName);\n                if (rem != null) {\n                    for (Account a : rem) {\n                        if (a != null && ownerTypes.contains(a.type)) {',
     '                Account[] rem = mgr.getAccountsAsUser(null, userId, opPackageName);\n                if (rem != null) {\n                    for (Account a : rem) {\n                        if (a != null) {'),
    ("M6-forPackage-other-pkg-forwards", ADAPTER,
     '                if (packageName == null || !opPackageName.equals(packageName)) {\n                    return new Account[0];\n                }',
     '                if (false && (packageName == null || !opPackageName.equals(packageName))) {\n                    return new Account[0];\n                }'),
    ("M6-bindAuthenticator-allows-foreign-uid", ADAPTER,
     '            if (a == null || (adapter.core.GmsD2Feature.enabled() && !isLocalAuthenticatorOwner(a))) return false;',
     '            if (a == null) return false;'),
    ("M6-d2-off-bindAuthenticator-rejects-uid-mismatch", ADAPTER,
     '            if (a == null || (adapter.core.GmsD2Feature.enabled() && !isLocalAuthenticatorOwner(a))) return false;',
     '            if (a == null || !isLocalAuthenticatorOwner(a)) return false;'),
    ("M6-shared-uid-treats-gms-as-local", ADAPTER,
     '        @Override\n        public boolean isLocalAuthenticatorOwner(AccountLogic.Authenticator auth) {\n            if (auth == null || auth.uid != android.os.Process.myUid()) return false;\n            Context ctx = context();\n            String ownPkg = ctx == null ? null : ctx.getPackageName();\n            return ownPkg != null && ownPkg.equals(auth.packageName);\n        }',
     '        @Override\n        public boolean isLocalAuthenticatorOwner(AccountLogic.Authenticator auth) {\n            return auth != null && auth.uid == android.os.Process.myUid();\n        }'),
    ("M3-Session-connected-drops-peer-context", LOGIC,
     '        public void connected(Object authenticatorBinder, Object authResponse) {\n            host.runInSessionContext(this, () -> connectedBody(authenticatorBinder, authResponse));\n        }',
     '        public void connected(Object authenticatorBinder, Object authResponse) {\n            connectedBody(authenticatorBinder, authResponse);\n        }'),
    ("M6-addAccount-falls-through-locally", ADAPTER,
     '            forwardAsyncRemote(remote, response, expectActivityLaunch, true,\n                    (mgr, fwd) -> mgr.addAccount(fwd, accountType, authTokenType, requiredFeatures,\n                            expectActivityLaunch, options));\n            return;',
     '            if (openRemoteEntry(remote) != null) {\n                forwardAsyncRemote(remote, response, expectActivityLaunch, true,\n                        (mgr, fwd) -> mgr.addAccount(fwd, accountType, authTokenType, requiredFeatures,\n                                expectActivityLaunch, options));\n                return;\n            }'),
    ("M6-updateCredentials-not-forwarded", ADAPTER,
     '        AccountLogic.Authenticator remote = account == null ? null : remoteOwnerForType(account.type);\n        if (remote != null) {\n            if (response == null) throw new IllegalArgumentException("response is null");\n            forwardAsyncRemote(remote, response, expectActivityLaunch, true,\n                    (mgr, fwd) -> mgr.updateCredentials(fwd, account, authTokenType, expectActivityLaunch, options));\n            return;\n        }',
     '        AccountLogic.Authenticator remote = null;\n        if (remote != null) {\n            if (response == null) throw new IllegalArgumentException("response is null");\n            return;\n        }'),
    ("M6-client-ignores-service-process-name", ADAPTER,
     '        adapter.activity.D2ServiceRouter.Target target = new adapter.activity.D2ServiceRouter.Target(\n                new adapter.activity.D2ServiceRouter.App(owner.packageName, owner.uid),\n                epKey, targetProc, true, null);',
     '        adapter.activity.D2ServiceRouter.Target target = new adapter.activity.D2ServiceRouter.Target(\n                new adapter.activity.D2ServiceRouter.App(owner.packageName, owner.uid),\n                epKey, owner.packageName, true, null);'),
    ("M6-key-intent-drops-second-callback", ADAPTER,
     '            boolean isIntentContinuation = allowIntentContinuation\n                    && value != null && value.containsKey(AccountManager.KEY_INTENT);',
     '            boolean isIntentContinuation = false;'),
    ("M6-watchdog-disabled-strands-on-death", ADAPTER,
     '        fwd.startWatchdog(this, entry);',
     '        if (false) fwd.startWatchdog(this, entry);'),
    ("M6-cross-user-perm-forwards-remote", ADAPTER,
     '    private void checkRemoteCrossUser(int userId, String action) {\n        if (userId != mHost.userId()) {',
     '    private void checkRemoteCrossUser(int userId, String action) {\n        if (mLogic.isCrossUser(userId)) {'),
    ("M6-getAuthToken-forwards-null-type", ADAPTER,
     '            if (authTokenType == null) {\n                response(response).onError(AccountLogic.ERROR_CODE_BAD_ARGUMENTS, "authTokenType is null");\n                return;\n            }',
     '            if (false && authTokenType == null) {\n                response(response).onError(AccountLogic.ERROR_CODE_BAD_ARGUMENTS, "authTokenType is null");\n                return;\n            }'),
    ("M6-getAccountByTypeAndFeatures-d2-on-strands", LOGIC,
     '                if (host.d2AccountBridgeEnabled()) {\n                    outer.onError(errorCode, errorMessage);\n                }',
     '                if (false) {\n                    outer.onError(errorCode, errorMessage);\n                }'),
    ("M7-options-not-overwritten", ADAPTER,
     '        if (peer != null) {\n            options.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, peer.verifiedPkg);\n        }',
     '        if (false && peer != null) {\n            options.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, peer.verifiedPkg);\n        }'),
    ("M7-session-checkKeyIntent-uses-peer-uid", LOGIC,
     '        int sessionAuthUid() {\n            Authenticator a = authenticator;\n            return (host.d2AccountBridgeEnabled() && a != null) ? a.uid : uid();\n        }',
     '        int sessionAuthUid() {\n            return uid();\n        }'),
    ("M7-d2-off-session-checkKeyIntent-deviates", LOGIC,
     '        int sessionAuthUid() {\n            Authenticator a = authenticator;\n            return (host.d2AccountBridgeEnabled() && a != null) ? a.uid : uid();\n        }',
     '        int sessionAuthUid() {\n            Authenticator a = authenticator;\n            return a != null ? a.uid : uid();\n        }'),
    ("M8-d2-off-runs-pkg-sig-match", LOGIC,
     '                if (d2Bridge && callingPkg != null) {',
     '                if (callingPkg != null) {'),
    ("M8-d2-off-runs-visibility-gate", LOGIC,
     '        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && !isOwnAuthPkg;',
     '        final boolean needVisibilityGate = !isSystemUid(callerUid) && !isOwnAuthPkg;'),
    ("M8-visibility-gate-dropped", LOGIC,
     '        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && !isOwnAuthPkg;',
     '        final boolean needVisibilityGate = false && d2Bridge && !isSystemUid(callerUid) && !isOwnAuthPkg;'),
    ("M8-same-signer-peer-skips-explicit-not-visible", LOGIC,
     '        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && !isOwnAuthPkg;',
     '        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && !managedByCaller;'),
    ("M8-shared-uid-foreign-pkg-skips-explicit-not-visible", LOGIC,
     '        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && !isOwnAuthPkg;',
     '        final boolean needVisibilityGate = d2Bridge && !isSystemUid(callerUid) && auth.uid != callerUid;'),
    ("M8-getAuthToken-split-visibility-and-token-loads", LOGIC,
     '        if (needVisibilityGate || needPersistedToken) {\n            boolean visible = true;\n            String token = null;\n            synchronized (lock) {\n                ensureLoaded();\n                if (needVisibilityGate) {\n                    visible = isVisible(resolveAccountVisibility(account, pkg));\n                }\n                if (visible && needPersistedToken) {\n                    Data d = find(account);\n                    token = d == null ? null : d.authTokens.get(authTokenType);\n                }\n            }',
     '        if (needVisibilityGate || needPersistedToken) {\n            boolean visible = true;\n            String token = null;\n            if (needVisibilityGate) {\n                synchronized (lock) {\n                    ensureLoaded();\n                    visible = isVisible(resolveAccountVisibility(account, pkg));\n                }\n            }\n            if (visible && needPersistedToken) {\n                synchronized (lock) {\n                    ensureLoaded();\n                    Data d = find(account);\n                    token = d == null ? null : d.authTokens.get(authTokenType);\n                }\n            }'),
    ("M8-shared-uid-foreign-pkg-visible-in-list", LOGIC,
     '                    if (a.uid == callingUid && a.packageName.equals(callingPkg)) {\n                        return SIGNATURE_CHECK_UID_MATCH;\n                    }',
     '                    if (a.uid == callingUid) {\n                        return SIGNATURE_CHECK_UID_MATCH;\n                    }'),
    ("M8-d2-on-noncustom-token-uses-uid-sigmatch", LOGIC,
     '        final boolean managedByCaller = d2Bridge\n                ? (auth != null && (isOwnAuthPkg || host.packageSignatureMatch(auth.packageName, pkg)))\n                : isAccountManagedByCaller(account.type, callerUid);',
     '        final boolean managedByCaller = d2Bridge\n                ? (auth != null && hasSignatureCapability(auth.uid, callerUid))\n                : isAccountManagedByCaller(account.type, callerUid);'),
    ("M8-d2-off-uses-structured-token-key", LOGIC,
     '        final String legacyKey = (!d2Bridge && customTokens) ? legacyTokenKey(account, authTokenType, pkg) : null;\n        final String expectedOwnerId = (d2Bridge && customTokens) ? host.ownerIdentityKey(account.type) : null;\n        final String expectedCallerId = (d2Bridge && customTokens) ? host.callerIdentityKey(pkg) : null;\n        final TokenKey expectedKey = (d2Bridge && customTokens)\n                ? buildTokenKey(account, authTokenType, expectedOwnerId, expectedCallerId) : null;',
     '        final String legacyKey = null;\n        final String expectedOwnerId = customTokens ? host.ownerIdentityKey(account.type) : null;\n        final String expectedCallerId = customTokens ? host.callerIdentityKey(pkg) : null;\n        final TokenKey expectedKey = customTokens\n                ? buildTokenKey(account, authTokenType, expectedOwnerId, expectedCallerId) : null;'),
    ("M6-dropRemoteBindingAndFail-skips-fail-on-close-error", ADAPTER,
     '    private void dropRemoteBindingAndFail(ClientBindingEntry entry, ForwardingResponse fwd) {\n        boolean failedWithError = false;\n        boolean alreadyClosing = false;\n        fwd.beginDropClose();\n        try {\n            alreadyClosing = dropRemoteBinding(entry);\n        } catch (Error e) {\n            failedWithError = true;\n            fwd.endDropCloseAbort();\n            throw e;\n        } finally {\n            if (!failedWithError) {\n                if (alreadyClosing) {\n                    fwd.endDropCloseAbort();\n                } else {\n                    fwd.endDropCloseNormal();\n                }\n            }\n        }\n    }',
     '    private void dropRemoteBindingAndFail(ClientBindingEntry entry, ForwardingResponse fwd) {\n        dropRemoteBinding(entry);\n        fwd.failRemoteIfPending();\n    }'),
    ("M6-shared-binding-closing-advances-B", ADAPTER,
     '                if (alreadyClosing) {\n                    fwd.endDropCloseAbort();\n                } else {\n                    fwd.endDropCloseNormal();\n                }',
     '                fwd.endDropCloseNormal();'),
    ("M6-onResult-preempts-close-in-progress", ADAPTER,
     '                if (terminal.get() || closeInProgress) return;',
     '                if (terminal.get()) return;'),
    ("M6-post-intent-onError-preempts-close-in-progress", ADAPTER,
     '                    // Once close has started, discard non-interceptable or post-KEY_INTENT onError so close outcome wins.\n                    return;',
     '                    if (sawResult.get() && delegate != null && terminal.compareAndSet(false, true)) {\n                        response(delegate).onError(errorCode, errorMessage);\n                    }\n                    return;'),
    ("M6-watchdog-close-does-not-defer-decrypt-onError", ADAPTER,
     '                    if (onErrorIntercept != null && !sawResult.get()) {\n                        if (terminal.compareAndSet(false, true)) {\n                            cancelWatchdog();\n                            deferredCloseError = true;\n                            deferredErrorCode = errorCode;\n                            deferredErrorMsg = errorMessage;\n                        }\n                    }',
     '                    if (onErrorIntercept != null && !sawResult.get()) {\n                        if (terminal.compareAndSet(false, true)) {\n                            cancelWatchdog();\n                            onErrorIntercept.intercept(errorCode, errorMessage, false);\n                        }\n                    }'),
    ("M6-finishSession-close-error-advances-B", ADAPTER,
     '                    } catch (Error closeErr) {\n                        int prev = advanceState.getAndSet(3);\n                        fwd.failRemoteTerminalNoIntercept();\n                        if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {\n                            response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");\n                        }\n                        throw closeErr;\n                    }',
     '                    } catch (Error closeErr) {\n                        if (advanceState.getAndSet(2) == 1) submitNext.run();\n                        else fwd.failRemoteIfPending();\n                        throw closeErr;\n                    }'),
    ("P1-save-staging-close-error-returns-false", STORE,
     '            if (committed) {\n                ops.warn("[account] store staging close after verified commit: " + e);\n                return true;\n            }',
     '            if (false && committed) {\n                ops.warn("[account] store staging close after verified commit: " + e);\n                return true;\n            }'),
    ("M8-getAuthToken-d2-auth-null-rebinds", LOGIC,
     '        if (d2Bridge && auth == null) {\n            response.onError(ERROR_CODE_REMOTE_EXCEPTION, "bind failure");\n            return;\n        }',
     '        if (false && d2Bridge && auth == null) {\n            response.onError(ERROR_CODE_REMOTE_EXCEPTION, "bind failure");\n            return;\n        }'),
    ("M8-getAuthToken-d2-bind-rediscovers", LOGIC,
     '        if (d2Bridge) {\n            s.bind(auth);\n        } else {\n            s.bind();\n        }',
     '        s.bind();'),
    ("M8-midflight-stamp-recheck-dropped", LOGIC,
     '                            if (expectedOwnerId.equals(curOwnerId) && expectedCallerId.equals(curCallerId)) {',
     '                            if (true) {'),
    ("M8-invalidate-for-caller-wipes-other-callers", LOGIC,
     '                        && callerId.equals(k.callerIdentity)',
     '                        && true'),
    ("M8-invalidate-non-local-owner-allowed", LOGIC,
     '        if (auth == null || !host.isLocalAuthenticatorOwner(auth)) return;',
     '        if (auth == null) return;'),
    ("M8-unproven-identity-caches-anyway", LOGIC,
     '    private TokenKey buildTokenKey(Acct a, String tokenType, String ownerId, String callerId) {\n        if (ownerId == null || callerId == null) return null;',
     '    private TokenKey buildTokenKey(Acct a, String tokenType, String ownerId, String callerId) {\n        if (ownerId == null) ownerId = "UNPROVEN";\n        if (callerId == null) callerId = "UNPROVEN";'),
    ("P1-store-ops-fd-leak", ADAPTER,
     '                        try {\n                            android.system.Os.close(ownedFd);\n                        } catch (android.system.ErrnoException e) {',
     '                        try {\n                            if (false) android.system.Os.close(ownedFd);\n                        } catch (android.system.ErrnoException e) {'),
    ("M5-open-ioerr-d2-off-not-flushed", ADAPTER,
     '        } catch (IOException | RuntimeException e) {\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                closeAllClientBindings();\n            }',
     '        } catch (IOException | RuntimeException e) {\n            if (false) {\n                closeAllClientBindings();\n            }'),
    ("M6-post-intent-death-suppressed", ADAPTER,
     '                if (!isIntentContinuation) {\n                    if (!terminal.compareAndSet(false, true)) return;\n                    cancelWatchdog();\n                }',
     '                if (!terminal.compareAndSet(false, true)) return;\n                if (!isIntentContinuation) {\n                    cancelWatchdog();\n                }'),
    ("M6-finishSession-ignores-owner-map", ADAPTER,
     '            List<AccountLogic.Authenticator> remotes = remoteOwners();\n            List<AccountLogic.Authenticator> candidates = orderedRemoteSessionOwners(sessionBundle, remotes);',
     '            List<AccountLogic.Authenticator> remotes = remoteOwners();\n            List<AccountLogic.Authenticator> candidates = remotes.isEmpty() ? Collections.emptyList() : Collections.singletonList(remotes.get(0));'),
    ("M6-finishSession-drops-recorded-owner-on-empty-discovery", ADAPTER,
     '            if (!matchedLive && !mHost.isLocalAuthenticatorOwner(recorded)) {\n                ordered.add(recorded);\n            }',
     '            if (false) {\n                ordered.add(recorded);\n            }'),
    ("M2-M5-gms-suffixed-process-unreachable", ADAPTER,
     '        return adapter.activity.D2ServiceRouter.hostProcess(\n                adapter.core.GmsD2Feature.enabled(), auth.packageName, declared);',
     '        return declared;'),
    ("M6-onResult-records-owner-after-delegate", ADAPTER,
     '                sawResult.set(true);\n                if (onResultObserver != null && value != null) {\n                    try {\n                        onResultObserver.accept(value);\n                    } catch (RuntimeException ignored) {\n                    }\n                }\n                if (delegate != null) {\n                    response(delegate).onResult(new BundleResult(value == null ? new Bundle() : value));\n                }\n            }\n        }',
     '                sawResult.set(true);\n                if (delegate != null) {\n                    response(delegate).onResult(new BundleResult(value == null ? new Bundle() : value));\n                }\n            }\n            if (onResultObserver != null && value != null) {\n                try {\n                    onResultObserver.accept(value);\n                } catch (RuntimeException ignored) {\n                }\n            }\n        }'),
    ("M3-queued-calls-drops-peer-after-unbind", ADAPTER,
     '        @Override\n        public void unbindAuthenticator(AccountLogic.Session s) {\n            // Keep s -> peer in WeakHashMap SESSION_PEERS so any queued CALLS task or late AuthResponse callback\n            // arriving after unbind/timeout still retains verified PEER_CALL; entry is GC-collected once s is dead.\n            ServiceConnection conn = mBindings.remove(s);',
     '        @Override\n        public void unbindAuthenticator(AccountLogic.Session s) {\n            SESSION_PEERS.remove(s);\n            ServiceConnection conn = mBindings.remove(s);'),
    ("M6-finishSession-no-chain-after-eviction", ADAPTER,
     '        final boolean hasNext = idx + 1 < candidates.size();',
     '        final boolean hasNext = false;'),
    ("M1-getServiceInfo-null-name-cached", ADAPTER,
     '                if (si == null || si.applicationInfo == null || si.packageName == null || si.name == null) {',
     '                if (si == null || si.applicationInfo == null) {'),
    ("M3-rpc-d2-off-during-bms-lookup-admitted", ADAPTER,
     '            mPeer.identity.requireSame(current);\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                throw new SecurityException("D2 account bridge disabled");\n            }\n        }',
     '            mPeer.identity.requireSame(current);\n        }'),
    ("M5-warm-bms-error-off-leaves-bindings", ADAPTER,
     '            } catch (Error e) {\n                try {\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        closeAllClientBindings();\n                    }\n                } catch (Error e2) {\n                    if (e != e2) e.addSuppressed(e2);\n                }\n                throw e;\n            }\n        }',
     '            } catch (Error e) {\n                throw e;\n            }\n        }'),
    ("M6-finishSession-unavailable-aborts-chain", ADAPTER,
     '            boolean retryable = transportFailure\n                    || (code == AccountLogic.ERROR_CODE_BAD_REQUEST\n                            && "failed to decrypt session bundle".equals(msg));',
     '            boolean retryable = (code == AccountLogic.ERROR_CODE_BAD_REQUEST\n                    && "failed to decrypt session bundle".equals(msg));'),
    ("M6-finishSession-retries-live-owner-bind-failure", ADAPTER,
     '            boolean retryable = transportFailure\n                    || (code == AccountLogic.ERROR_CODE_BAD_REQUEST\n                            && "failed to decrypt session bundle".equals(msg));',
     '            boolean retryable = transportFailure\n                    || (code == AccountLogic.ERROR_CODE_BAD_REQUEST\n                            && "failed to decrypt session bundle".equals(msg))\n                    || code == AccountLogic.ERROR_CODE_REMOTE_EXCEPTION;'),
    ("M5-warm-evict-post-finally-d2-off-skips-flush", ADAPTER,
     '                    try {\n                        dropRemoteBinding(existing);\n                    } finally {\n                        if (!adapter.core.GmsD2Feature.enabled()) {\n                            closeAllClientBindings();\n                        }\n                    }\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        closeAllClientBindings();\n                        return null;\n                    }\n                } else {',
     '                    try {\n                        dropRemoteBinding(existing);\n                    } finally {\n                        if (!adapter.core.GmsD2Feature.enabled()) {\n                            closeAllClientBindings();\n                        }\n                    }\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        return null;\n                    }\n                } else {'),
    ("M5-stale-evict-post-finally-d2-off-skips-flush", ADAPTER,
     '                    try {\n                        dropRemoteBinding(existing);\n                    } finally {\n                        if (!adapter.core.GmsD2Feature.enabled()) {\n                            closeAllClientBindings();\n                        }\n                    }\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        closeAllClientBindings();\n                        return null;\n                    }\n                }\n            } catch (Error e) {',
     '                    try {\n                        dropRemoteBinding(existing);\n                    } finally {\n                        if (!adapter.core.GmsD2Feature.enabled()) {\n                            closeAllClientBindings();\n                        }\n                    }\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        return null;\n                    }\n                }\n            } catch (Error e) {'),
    ("P3-prepareLock0600-ignores-expired-deadline", STORE,
     '            if (deadline - io.nanoTime() <= 0) {\n                ops.warn("[account] store lock wait timed out during lock prepare");\n                return null;\n            }',
     '            if (false && deadline - io.nanoTime() <= 0) {\n                ops.warn("[account] store lock wait timed out during lock prepare");\n                return null;\n            }'),
    ("M6-failRemoteIfPending-skips-intercept", ADAPTER,
     '        void failRemoteIfPending() {\n            boolean tryIntercept;\n            synchronized (deliveryLock) {\n                cancelWatchdog();\n                if (!terminal.compareAndSet(false, true)) return;\n                tryIntercept = onErrorIntercept != null && !sawResult.get();',
     '        void failRemoteIfPending() {\n            boolean tryIntercept;\n            synchronized (deliveryLock) {\n                cancelWatchdog();\n                if (!terminal.compareAndSet(false, true)) return;\n                tryIntercept = false;'),
    ("M8-ownerIdentityKey-ignores-auth-uid", ADAPTER,
     '            AccountLogic.Authenticator auth = mLogic.authenticatorFor(accountType);\n            if (auth == null || auth.uid < 0 || auth.packageName == null) return null;\n            adapter.packagemanager.BmsInstallationIdentity id = installedIdentity(auth.uid, auth.packageName);\n            return id == null ? null : id.leaseIdentity();',
     '            AccountLogic.Authenticator auth = mLogic.authenticatorFor(accountType);\n            if (auth == null || auth.packageName == null) return null;\n            adapter.packagemanager.BmsInstallationIdentity id = installedIdentity(-1, auth.packageName);\n            return id == null ? null : id.leaseIdentity();'),
    ("M6-openRemoteEntry-close-error-strands-async-caller", ADAPTER,
     '        } catch (Error e) {\n            fwd.failRemoteIfPending();\n            throw e;\n        }\n    }\n\n    private void finishSessionOnRemoteChain(',
     '        } catch (Error e) {\n            throw e;\n        }\n    }\n\n    private void finishSessionOnRemoteChain('),
    ("M8-remote-peer-legacy-pm-autogrant-bypass", ADAPTER,
     '        @Override\n        public boolean packageHasPermission(String packageName, String... permissions) {\n            if (PEER_CALL.get() != null\n                    || (adapter.core.GmsD2Feature.enabled() && !own(packageName))) {',
     '        @Override\n        public boolean packageHasPermission(String packageName, String... permissions) {\n            if (false) {'),
    ("M3-M6-calls-thread-foreign-pkg-autogrant-bypass", ADAPTER,
     '            if (PEER_CALL.get() != null\n                    || (adapter.core.GmsD2Feature.enabled() && !own(packageName))) {',
     '            if (PEER_CALL.get() != null) {'),
    ("M5-closeAllSafely-self-suppress-aborts-flush", ADAPTER,
     '                } else if (firstError != e) {\n                    firstError.addSuppressed(e);\n                }',
     '                } else {\n                    firstError.addSuppressed(e);\n                }'),
    ("M6-watchdog-close-error-strands-caller", ADAPTER,
     '                if (entry.closing.get() || !alive) {\n                    adapter.dropRemoteBindingAndFail(entry, ForwardingResponse.this);',
     '                if (entry.closing.get() || !alive) {\n                    adapter.dropRemoteBinding(entry);\n                    failRemoteIfPending();'),
    ("M6-watchdog-dead-close-error-advances-B", ADAPTER,
     '                if (entry.closing.get() || !alive) {\n                    adapter.dropRemoteBindingAndFail(entry, ForwardingResponse.this);',
     '                if (entry.closing.get() || !alive) {\n                    try {\n                        adapter.dropRemoteBinding(entry);\n                    } finally {\n                        failRemoteIfPending();\n                    }'),
    ("M6-watchdog-isAlive-error-strands-caller", ADAPTER,
     '                } catch (Error e) {\n                    cancelWatchdog();\n                    try {\n                        adapter.dropRemoteBinding(entry);\n                    } finally {\n                        failRemoteTerminalNoIntercept();\n                    }\n                    throw e;\n                }',
     '                } catch (Error e) {\n                    throw e;\n                }'),
    ("M6-watchdog-isAlive-error-retries-chain", ADAPTER,
     '                } catch (Error e) {\n                    cancelWatchdog();\n                    try {\n                        adapter.dropRemoteBinding(entry);\n                    } finally {\n                        failRemoteTerminalNoIntercept();\n                    }\n                    throw e;\n                }',
     '                } catch (Error e) {\n                    cancelWatchdog();\n                    try {\n                        adapter.dropRemoteBinding(entry);\n                    } finally {\n                        failRemoteIfPending();\n                    }\n                    throw e;\n                }'),
    ("M6-watchdog-isAlive-runtime-retries-chain", ADAPTER,
     '                } catch (RuntimeException ignored) {\n                    cancelWatchdog();\n                    try {\n                        adapter.dropRemoteBinding(entry);\n                    } finally {\n                        failRemoteTerminalNoIntercept();\n                    }\n                    return;\n                }',
     '                } catch (RuntimeException ignored) {\n                    alive = false;\n                }'),
    ("M6-watchdog-live-timeout-retries-chain", ADAPTER,
     '                } else if (System.nanoTime() - startNs >= sRemoteResponseTimeoutNs) {\n                    failRemoteTerminalNoIntercept();\n                }',
     '                } else if (System.nanoTime() - startNs >= sRemoteResponseTimeoutNs) {\n                    failRemoteIfPending();\n                }'),
    ("M3-bindAuthenticator-no-clear-binder-identity", ADAPTER,
     '            mBindings.put(s, conn);\n            boolean clearIdentity = adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() != null;\n            final long bid = clearIdentity ? Binder.clearCallingIdentity() : 0L;',
     '            mBindings.put(s, conn);\n            boolean clearIdentity = false;\n            final long bid = 0L;'),
    ("M8-packageSignatureMatch-no-clear-binder-identity", ADAPTER,
     '        public boolean packageSignatureMatch(String pkgA, String pkgB) {\n            Context ctx = context();\n            if (ctx == null || pkgA == null || pkgB == null || pkgA.isEmpty() || pkgB.isEmpty()) return false;\n            boolean clearIdentity = adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() != null;\n            final long bid = clearIdentity ? Binder.clearCallingIdentity() : 0L;',
     '        public boolean packageSignatureMatch(String pkgA, String pkgB) {\n            Context ctx = context();\n            if (ctx == null || pkgA == null || pkgB == null || pkgA.isEmpty() || pkgB.isEmpty()) return false;\n            boolean clearIdentity = false;\n            final long bid = 0L;'),
    ("M7-local-d2-on-finishSession-skips-pkg-stamp", ADAPTER,
     '            } else if (d2Stamp) {\n                Context ctx = context();\n                if (ctx != null && ctx.getPackageName() != null) {\n                    bundle.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, ctx.getPackageName());\n                }\n            }',
     '            }'),
    ("M7-local-d2-off-finishSession-overwrites-type", ADAPTER,
     '            if (d2Stamp) {\n                bundle.putString(AccountManager.KEY_ACCOUNT_TYPE, type);\n            }',
     '            bundle.putString(AccountManager.KEY_ACCOUNT_TYPE, type);'),
    ("M7-local-d2-on-getAuthToken-keeps-sibling-pkg", ADAPTER,
     '                callerPkg = localVerifiedPkg;\n                if (effectiveOptions != null) {\n                    effectiveOptions.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, localVerifiedPkg);\n                }',
     '                if (false) callerPkg = localVerifiedPkg;'),
    ("P1-save-skips-verify-committed-0600", STORE,
     '            if (tmp.exists() || !out.verifyCommitted0600(f, data)) {',
     '            if (tmp.exists()) {'),
    ("P4-verifyCommitted-skips-lstat-on-target", ADAPTER,
     '                            android.system.StructStat lst = android.system.Os.lstat(target.getPath());\n                            if (!android.system.OsConstants.S_ISREG(lst.st_mode) || lst.st_nlink != 1L) return false;\n                            if ((lst.st_mode & 0777) != 0600) return false;\n                            if (ino >= 0 && (lst.st_dev != dev || lst.st_ino != ino)) return false;',
     '                            android.system.StructStat lst = android.system.Os.lstat(target.getPath());\n                            if (lst == null) return false;'),
    ("M5-final-bms-close-error-off-leaves-other-bindings", ADAPTER,
     '            if (winner != null && !ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {\n                try {\n                    dropRemoteBinding(winner);\n                } finally {\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        closeAllClientBindings();\n                    }\n                }\n                return null;\n            }\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                closeAllClientBindings();\n                return null;\n            }\n            if (winner == null) return null;\n            IBinder winnerHandle = null;\n            try {\n                if (winner.binding.isAlive()) winnerHandle = winner.binding.handle();\n            } catch (RuntimeException ignored) {\n            }\n            if (winnerHandle == null) {\n                try {\n                    dropRemoteBinding(winner);\n                } finally {\n                    if (!adapter.core.GmsD2Feature.enabled()) {\n                        closeAllClientBindings();\n                    }\n                }\n                return null;\n            }\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                closeAllClientBindings();\n                return null;\n            }\n            return winner;\n        } catch (Error e) {\n            try {\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    closeAllClientBindings();\n                }\n            } catch (Error e2) {\n                if (e != e2) e.addSuppressed(e2);\n            }\n            throw e;',
     '            if (winner != null && !ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {\n                dropRemoteBinding(winner);\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    closeAllClientBindings();\n                }\n                return null;\n            }\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                closeAllClientBindings();\n                return null;\n            }\n            if (winner == null) return null;\n            IBinder winnerHandle = null;\n            try {\n                if (winner.binding.isAlive()) winnerHandle = winner.binding.handle();\n            } catch (RuntimeException ignored) {\n            }\n            if (winnerHandle == null) {\n                dropRemoteBinding(winner);\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    closeAllClientBindings();\n                }\n                return null;\n            }\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                closeAllClientBindings();\n                return null;\n            }\n            return winner;\n        } catch (Error e) {\n            throw e;'),
    ("M5-open-error-d2-off-not-flushed", ADAPTER,
     '        } catch (Error e) {\n            try {\n                if (!adapter.core.GmsD2Feature.enabled()) {\n                    closeAllClientBindings();\n                }\n            } catch (Error e2) {\n                if (e != e2) e.addSuppressed(e2);\n            }\n            throw e;\n        }\n        if (opened == null) {',
     '        } catch (Error e) {\n            throw e;\n        }\n        if (opened == null) {'),
    ("M5-final-isAlive-d2-off-returns-binding", ADAPTER,
     '                return null;\n            }\n            if (!adapter.core.GmsD2Feature.enabled()) {\n                closeAllClientBindings();\n                return null;\n            }\n            return winner;',
     '                return null;\n            }\n            return winner;'),
    ("M1-own-query-throw-aborts-gms", ADAPTER,
     '            } catch (RuntimeException e) {\n                AdapterLog.w(TAG, "[account] authenticator query failed: " + e);\n            }',
     '            } catch (RuntimeException e) {\n                AdapterLog.w(TAG, "[account] authenticator query failed: " + e);\n                return Collections.emptyList();\n            }'),
    ("P1-save-verify-fail-skips-rollback", STORE,
     '            if (tmp.exists() || !out.verifyCommitted0600(f, data)) {\n                ops.error("[account] store write not verified (temp left " + tmp.exists() + ")");\n                rollbackUnverifiedCommit(f, hadPrior, priorBytes);\n                return false;\n            }',
     '            if (tmp.exists() || !out.verifyCommitted0600(f, data)) {\n                ops.error("[account] store write not verified (temp left " + tmp.exists() + ")");\n                return false;\n            }'),
    ("P3-lock-timeout-leaks-lock-active", STORE,
     '    private static void scheduleDeferredTightenOnLockFailure(File dir, String key, Ops ops) {\n        final boolean submit;\n        final java.util.List<AutoCloseable> aliasCloses;\n        synchronized (HELD_IN_PROCESS) {\n            LOCK_ACTIVE.remove(key);',
     '    private static void scheduleDeferredTightenOnLockFailure(File dir, String key, Ops ops) {\n        final boolean submit;\n        final java.util.List<AutoCloseable> aliasCloses;\n        synchronized (HELD_IN_PROCESS) {\n            if (false) LOCK_ACTIVE.remove(key);'),
    ("P3-load-tighten-wait-ignores-expired-deadline", STORE,
     '            if (tightenTimedOut || (waitedTighten && deadline - io.nanoTime() <= 0)) {\n                ops.warn("[account] store lock wait timed out waiting for load tighten");\n                return null;\n            }',
     '            if (tightenTimedOut) {\n                ops.warn("[account] store lock wait timed out waiting for load tighten");\n                return null;\n            }'),
    ("M5-warm-recheck-off-same-id-not-flushed", ADAPTER,
     '                            && ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))\n                            && adapter.core.GmsD2Feature.enabled()) {',
     '                            && ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {'),
    ("M6-sibling-opPackage-forwards-and-tears-binding", ADAPTER,
     '        if (ownPkg == null || !ownPkg.equals(opPackageName)) {\n            throw new SecurityException("Remote opPackageName mismatch: " + opPackageName);\n        }',
     '        if (ownPkg == null) {\n            throw new SecurityException("Remote opPackageName mismatch: " + opPackageName);\n        }'),
    ("M8-local-invalidate-wipes-peer-tokens", LOGIC,
     '                if (host.d2AccountBridgeEnabled()) {\n                    String ownPkg = host.ownPackageName();\n                    if (ownPkg != null) {\n                        invalidateAuthTokenForCaller(accountType, authToken, ownPkg);\n                    }\n                } else {\n                    removeCachedTokens(accountType, authToken);\n                }',
     '                removeCachedTokens(accountType, authToken);'),
    ("P3-load-tightens-while-lock-held", STORE,
     '        synchronized (HELD_IN_PROCESS) {\n            if (!LOCK_ACTIVE.contains(key)) {\n                TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);\n                enteredTighten = true;\n            } else {\n                PENDING_TIGHTEN_AFTER_UNLOCK.add(key);\n            }\n        }',
     '        synchronized (HELD_IN_PROCESS) {\n            TIGHTENING_IN_PROCESS.put(key, TIGHTENING_IN_PROCESS.getOrDefault(key, 0) + 1);\n            enteredTighten = true;\n        }'),
    ("P3-lockStore-does-not-wait-for-load-tighten", STORE,
     '            synchronized (HELD_IN_PROCESS) {\n                while (TIGHTENING_IN_PROCESS.getOrDefault(key, 0) > 0) {',
     '            synchronized (HELD_IN_PROCESS) {\n                while (false && TIGHTENING_IN_PROCESS.getOrDefault(key, 0) > 0) {'),
    ("P1-save-overwrites-symlink-db", STORE,
     '        if (Files.isSymbolicLink(f.toPath())) {\n            ops.warn("[account] refusing symlink store: " + f);\n            return false;\n        }',
     '        if (false) {\n            ops.warn("[account] refusing symlink store: " + f);\n            return false;\n        }'),
    ("P1-removeStaleTemps-deletes-symlink", STORE,
     '            if (t.getName().startsWith(prefix) && !Files.isSymbolicLink(t.toPath()) && !t.delete()) {',
     '            if (t.getName().startsWith(prefix) && !t.delete()) {'),
    ("P1-mode-0644-instead-of-0600", STORE,
     '    private static final Set<PosixFilePermission> MODE_0600 =\n            PosixFilePermissions.fromString("rw-------");',
     '    private static final Set<PosixFilePermission> MODE_0600 =\n            PosixFilePermissions.fromString("rw-r--r--");'),
    ("P3-load-tighten-throws-breaks-load", STORE,
     '            try {\n                ops.tightenExisting0600(f);\n            } catch (Throwable t) {\n                ops.warn("[account] store chmod 0600 skipped: " + t);\n            }',
     '            try {\n                ops.tightenExisting0600(f);\n            } catch (Throwable t) {\n                throw new RuntimeException(t);\n            }'),
    ("P3-load-tighten-error-escapes", STORE,
     '            try {\n                ops.tightenExisting0600(f);\n            } catch (Throwable t) {\n                ops.warn("[account] store chmod 0600 skipped: " + t);\n            }',
     '            try {\n                ops.tightenExisting0600(f);\n            } catch (IOException | RuntimeException t) {\n                ops.warn("[account] store chmod 0600 skipped: " + t);\n            }'),
    ("P3-deferred-tighten-bounded-queue-drops-37th", STORE,
     '                new java.util.concurrent.LinkedBlockingQueue<>(),',
     '                new java.util.concurrent.LinkedBlockingQueue<>(32),'),
    ("M6-finishSession-runtime-exception-advances-chain", ADAPTER,
     '                } catch (RuntimeException e) {\n                    // Live server rejected the RPC (e.g. SecurityException from per-RPC peer identity check):\n                    // fail terminally without advancing to another candidate!\n                    int prev = advanceState.getAndSet(3);\n                    try {\n                        dropRemoteBinding(entry);\n                    } finally {\n                        fwd.failRemoteTerminalNoIntercept();\n                        if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {\n                            response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");\n                        }\n                    }\n                    return;\n                }',
     '                } catch (RuntimeException e) {\n                    dropRemoteBindingAndFail(entry, fwd);\n                    return;\n                }'),
    ("M6-finishSession-error-uses-intercept", ADAPTER,
     '        } catch (Error e) {\n            int prev = advanceState.getAndSet(3);\n            fwd.failRemoteTerminalNoIntercept();\n            if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {\n                response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");\n            }\n            throw e;\n        }\n    }\n\n    private void dropRemoteBindingAndFail',
     '        } catch (Error e) {\n            fwd.failRemoteIfPending();\n            throw e;\n        }\n    }\n\n    private void dropRemoteBindingAndFail'),
    ("M6-finishSession-decrypt-close-error-advances-B", ADAPTER,
     '                if (advanceState.compareAndSet(0, 1)) {\n                    return true;\n                }',
     '                if (false && advanceState.compareAndSet(0, 1)) {\n                    return true;\n                }'),
    ("P1-save-verify-throws-skips-rollback", STORE,
     '            if (renamed) {\n                rollbackUnverifiedCommit(f, hadPrior, priorBytes);\n            }',
     '            if (false && renamed) {\n                rollbackUnverifiedCommit(f, hadPrior, priorBytes);\n            }'),
    ("P1-save-snapshot-opens-hardlink", STORE,
     '            if (Files.exists(f.toPath(), LinkOption.NOFOLLOW_LINKS) && !aliasesLockFile(f)) {\n                priorBytes = ops.readPriorSnapshotIfSafe(f, lockDev, lockIno, deferredAliases);\n                hadPrior = priorBytes != null;\n            }',
     '            priorBytes = Files.readAllBytes(f.toPath());\n            hadPrior = priorBytes != null;'),
    ("P4-prod-snapshot-closes-lock-alias-fd-early", ADAPTER,
     '                if (lockIno >= 0 && st.st_ino >= 0 && st.st_dev == lockDev && st.st_ino == lockIno) {\n                    if (deferredLockAliasCloses != null) {\n                        final java.io.FileDescriptor aliasFd = fd;\n                        deferredLockAliasCloses.add(() -> {\n                            try {\n                                android.system.Os.close(aliasFd);\n                            } catch (android.system.ErrnoException ignored) {\n                            }\n                        });\n                        deferred = true;\n                    }\n                    return null;\n                }',
     '                if (lockIno >= 0 && st.st_ino >= 0 && st.st_dev == lockDev && st.st_ino == lockIno) {\n                    return null;\n                }'),
    ("P1-load-ignores-unverified-marker", STORE,
     '    private boolean hasUnverifiedMarker() {\n        return Files.exists(unverifiedMarkerFile().toPath(), LinkOption.NOFOLLOW_LINKS);\n    }',
     '    private boolean hasUnverifiedMarker() {\n        return false;\n    }'),
    ("P4-aliasesLockFile-rejects-unrelated-hardlink", STORE,
     '            long fLDev = readUnixLongAttr(p, "unix:dev");\n            long fLIno = readUnixLongAttr(p, "unix:ino");',
     '            try {\n                if (!Files.isSymbolicLink(p) && Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS) && !isSingleHardLink(p)) return true;\n            } catch (IOException ignored) {}\n            long fLDev = readUnixLongAttr(p, "unix:dev");\n            long fLIno = readUnixLongAttr(p, "unix:ino");'),
    ("M8-accountsAsUserForPackage-uses-uid-managed", LOGIC,
     '        boolean callerManagesType = callerAlreadyVerifiedManaged || (type != null && (host.d2AccountBridgeEnabled()\n                ? isAccountManagedByPackage(type, callingUid, opPackageName)\n                : typesManagedByCaller(callingUid).contains(type)));',
     '        boolean callerManagesType = type != null && typesManagedByCaller(callingUid).contains(type);'),
    ("M8-getAccountsByTypeForPackage-rechecks-managed-on-miss", LOGIC,
     '        boolean callerManagesType = callerAlreadyVerifiedManaged || (type != null && (host.d2AccountBridgeEnabled()\n                ? isAccountManagedByPackage(type, callingUid, opPackageName)\n                : typesManagedByCaller(callingUid).contains(type)));',
     '        boolean callerManagesType = type != null && (host.d2AccountBridgeEnabled()\n                ? isAccountManagedByPackage(type, callingUid, opPackageName)\n                : typesManagedByCaller(callingUid).contains(type));'),
    ("P1-rollback-skips-symlink-restore", STORE,
     '                if (!Files.isSymbolicLink(rbTmp.toPath())) {\n                    // POSIX rename(2) atomically replaces a destination symlink itself without following it.\n                    ops.rename(rbTmp.getPath(), f.getPath());',
     '                if (!Files.isSymbolicLink(rbTmp.toPath()) && !Files.isSymbolicLink(f.toPath())) {\n                    ops.rename(rbTmp.getPath(), f.getPath());'),
    ("P1-rollback-skips-symlink-unlink", STORE,
     '        // ops.deleteUnverifiedStore unlinks f itself (including a post-rename symlink) without following it.\n        try {\n            ops.deleteUnverifiedStore(f);',
     '        if (!Files.isSymbolicLink(f.toPath())) try {\n            ops.deleteUnverifiedStore(f);'),
    ("P1-rollback-swallows-fsyncDir-failure", STORE,
     '                    ops.rename(rbTmp.getPath(), f.getPath());\n                    ops.fsyncDir(dir);',
     '                    ops.rename(rbTmp.getPath(), f.getPath());\n                    try { ops.fsyncDir(dir); } catch (IOException ignored) {}'),
    ("P4-storeGeneration-opens-lock-hardlink", STORE,
     '        if (!f.exists()) return -1;\n        if (hasUnverifiedMarker()) return AccountLogic.STAMP_UNREADABLE;\n        if (aliasesLockFile(f)) return AccountLogic.STAMP_UNREADABLE;',
     '        if (!f.exists()) return -1;\n        if (hasUnverifiedMarker()) return AccountLogic.STAMP_UNREADABLE;'),
    ("P4-load-opens-lock-hardlink", STORE,
     '    private Path checkedReadableStorePath(File f) throws IOException {\n        if (hasUnverifiedMarker()) {\n            throw new IOException("store poisoned by unverified write marker");\n        }\n        if (aliasesLockFile(f)) {\n            throw new IOException("store aliases lock file");\n        }\n        return f.toPath();\n    }',
     '    private Path checkedReadableStorePath(File f) throws IOException {\n        if (hasUnverifiedMarker()) {\n            throw new IOException("store poisoned by unverified write marker");\n        }\n        return f.toPath();\n    }'),
    ("P1-save-verify-error-skips-rollback", STORE,
     '        } catch (Error e) {\n            if (!committed && renamed) {\n                try {\n                    rollbackUnverifiedCommit(f, hadPrior, priorBytes);\n                } catch (Throwable t) {\n                    if (t != e) e.addSuppressed(t);\n                }\n            }\n            throw e;',
     '        } catch (Error e) {\n            throw e;'),
    ("P1-rollback-verify-error-skips-unlink", STORE,
     '            } catch (Error e) {\n                if (!restored) {\n                    try {\n                        ops.tightenExisting0600(f);\n                    } catch (Throwable ignored) {\n                    }\n                    try {\n                        ops.deleteUnverifiedStore(f);\n                        ops.fsyncDir(dir);\n                    } catch (Throwable t) {\n                        if (t != e) e.addSuppressed(t);\n                    }\n                    if (Files.exists(f.toPath(), LinkOption.NOFOLLOW_LINKS)) {\n                        writeUnverifiedMarker();\n                    }\n                }\n                throw e;',
     '            } catch (Error e) {\n                throw e;'),
    ("P4-lockStore-accepts-symlink-hardlink", STORE,
     '            Path lp = lockFile.toPath();\n            if (Files.isSymbolicLink(lp)\n                    || (Files.exists(lp, LinkOption.NOFOLLOW_LINKS)\n                            && (!Files.isRegularFile(lp, LinkOption.NOFOLLOW_LINKS) || !isSingleHardLink(lp)))) {\n                ops.warn("[account] store lock unavailable: unsafe lock path " + lockFile);\n                return null;\n            }',
     '            Path lp = lockFile.toPath();\n            if (false && Files.isSymbolicLink(lp)) {\n                return null;\n            }'),
    ("M1-discover-no-clear-calling-identity", ADAPTER,
     '            final long bid = servingPeer ? Binder.clearCallingIdentity() : 0L;',
     '            final long bid = 0L;'),
    ("M1-discover-no-restore-calling-identity", ADAPTER,
     '                if (servingPeer) Binder.restoreCallingIdentity(bid);',
     '                if (false && servingPeer) Binder.restoreCallingIdentity(bid);'),
    ("M1-discover-serving-peer-queries-gms", ADAPTER,
     '            boolean queryGms = d2Enabled && !servingPeer && !"com.google.android.gms".equals(ctx.getPackageName());',
     '            boolean queryGms = d2Enabled && !"com.google.android.gms".equals(ctx.getPackageName());'),
    ("P3-symlink-load-chmods-target", STORE,
     '    static void tightenExisting0600Default(File file) throws IOException {\n        Path p = file.toPath();\n        if (Files.isSymbolicLink(p)\n                || !Files.isRegularFile(p, LinkOption.NOFOLLOW_LINKS)\n                || !isSingleHardLink(p)) {',
     '    static void tightenExisting0600Default(File file) throws IOException {\n        Path p = file.toPath();\n        if (!Files.exists(p)) {'),
    ("P3-prod-tighten-chmods-hardlink", ADAPTER,
     '                if (!android.system.OsConstants.S_ISREG(st.st_mode) || st.st_nlink != 1L) return;\n                if ((st.st_mode & 0777) == 0600) return;\n                fd = android.system.Os.open(file.getPath(),\n                        android.system.OsConstants.O_RDONLY\n                                | android.system.OsConstants.O_NOFOLLOW\n                                | android.system.OsConstants.O_NONBLOCK,\n                        0);\n                android.system.StructStat fst = android.system.Os.fstat(fd);\n                if (android.system.OsConstants.S_ISREG(fst.st_mode)\n                        && fst.st_nlink == 1L',
     '                if (!android.system.OsConstants.S_ISREG(st.st_mode)) return;\n                if ((st.st_mode & 0777) == 0600) return;\n                fd = android.system.Os.open(file.getPath(),\n                        android.system.OsConstants.O_RDONLY\n                                | android.system.OsConstants.O_NOFOLLOW\n                                | android.system.OsConstants.O_NONBLOCK,\n                        0);\n                android.system.StructStat fst = android.system.Os.fstat(fd);\n                if (android.system.OsConstants.S_ISREG(fst.st_mode)'),
    ("P3-prod-tighten-missing-nonblock", ADAPTER,
     '                if ((st.st_mode & 0777) == 0600) return;\n                fd = android.system.Os.open(file.getPath(),\n                        android.system.OsConstants.O_RDONLY\n                                | android.system.OsConstants.O_NOFOLLOW\n                                | android.system.OsConstants.O_NONBLOCK,',
     '                if ((st.st_mode & 0777) == 0600) return;\n                fd = android.system.Os.open(file.getPath(),\n                        android.system.OsConstants.O_RDONLY\n                                | android.system.OsConstants.O_NOFOLLOW,'),
    ("P4-lock-prepare-skipped", STORE,
     '            try {\n                ops.prepareLock0600(lockFile);\n            } catch (IOException | RuntimeException e) {',
     '            try {\n                if (false) ops.prepareLock0600(lockFile);\n            } catch (IOException | RuntimeException e) {'),
    ("AppSched-ungated-publish", SCHED,
     '            if (adapter.core.GmsD2Feature.enabled()) {\n                new android.os.Handler(android.os.Looper.getMainLooper()).post(\n                        () -> adapter.account.AccountManagerAdapter.getInstance().publishD2AccountEndpointIfOwner());\n            }',
     '            new android.os.Handler(android.os.Looper.getMainLooper()).post(\n                    () -> adapter.account.AccountManagerAdapter.getInstance().publishD2AccountEndpointIfOwner());'),
]


def audit_sources(root: Path):
    fails = []
    for name, rel, pat in SOURCE_AUDITS:
        text = (root / rel).read_text(encoding="utf-8")
        if not re.search(pat, text, re.S):
            fails.append(f"FAIL audit: {name}")
    return fails


def run_once(root: Path, jb: Path):
    audit_fails = audit_sources(root)
    with tempfile.TemporaryDirectory(prefix="m6-java-") as td_s:
        td = Path(td_s)
        src_root = td / "src"
        cls_root = td / "cls"
        cls_root.mkdir()
        java_files = []
        for rel, dst in PROD_FILES.items():
            target = src_root / dst
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(root / rel, target)
            java_files.append(str(target))
        for dst, code in STUBS.items():
            target = src_root / dst
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(code, encoding="utf-8")
            java_files.append(str(target))
        harness = src_root / "adapter/account/M6BridgeTest.java"
        harness.write_text(HARNESS, encoding="utf-8")
        java_files.append(str(harness))

        c = subprocess.run([str(jb / "javac"), "-Xlint:none", "-d", str(cls_root)] + java_files,
                           capture_output=True, text=True, timeout=120)
        if c.returncode != 0:
            return audit_fails + ["FAIL javac:\n" + c.stderr[-3000:]], 0, "javac"
        try:
            r = subprocess.run([str(jb / "java"), f"-Dm6.python={sys.executable}", "-cp", str(cls_root), "adapter.account.M6BridgeTest"],
                               capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as e:
            return audit_fails + [f"FAIL java timeout stdout={e.stdout} stderr={e.stderr}"], 0, "timeout"
        if r.returncode < 0:
            return audit_fails + [f"FAIL java signal rc={r.returncode} {r.stderr[-300:]}"], 0, "signal"
        if r.returncode not in (0, 1):
            return audit_fails + [f"FAIL java unexpected rc={r.returncode} {r.stderr[-300:]}"], 0, "crash"
        if r.returncode == 0 and re.search(r"Exception in thread|AssertionError|Throwable|^\s*at\s+\S+\(", r.stderr, re.M):
            return audit_fails + [f"FAIL java worker stderr exception with rc=0: {r.stderr[-300:]}"], 0, "crash"
        test_fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL ")]
        if any(l.startswith("FAIL uncaught-") for l in test_fails):
            return audit_fails + test_fails, 0, "crash"
        m = re.search(r"M6_TEST_COMPLETED passed=(\d+) failed=(\d+)", r.stdout)
        if m is None:
            return (audit_fails + test_fails
                    + [f"FAIL java incomplete (rc={r.returncode}) {r.stdout[-300:]} {r.stderr[-300:]}"],
                    0, "crash")
        passed = int(m.group(1))
        reported_failed = int(m.group(2))
        if passed <= 0:
            return audit_fails + [f"FAIL java 0 checks passed (rc={r.returncode})"], 0, "crash"
        if reported_failed == 0 and r.returncode != 0:
            return (audit_fails
                    + [f"FAIL java rc={r.returncode} with failed=0 {r.stderr[-300:]}"],
                    passed, "crash")
        if reported_failed != len(test_fails):
            return (audit_fails + test_fails
                    + [f"FAIL java summary mismatch reported={reported_failed} lines={len(test_fails)}"],
                    passed, "crash")
        all_fails = audit_fails + test_fails
        return all_fails, passed, ("test" if all_fails else "ok")


def main():
    selftest = "--selftest-mutations" in sys.argv
    if selftest and mutanchors is not None and mutanchors.only():
        for name, rel, old, _new in MUTATIONS:
            mutanchors.check(name, (ROOT / rel).read_text(encoding="utf-8"), old)
        mutanchors.done(len(MUTATIONS))
        return 0
    jb = hostreq.jdk_bin("host_p27_m6_d2_account_bridge_test.py")
    if subprocess.run([str(jb / "javac"), "-version"], capture_output=True).returncode != 0:
        print(f"host_p27_m6_d2_account_bridge_test: no JDK at {jb}")
        return 3
    fails, passed, kind = run_once(ROOT, jb)
    for f in fails:
        print(f)
    print(f"M6 baseline passed={passed} failed={len(fails)} kind={kind}")
    if selftest:
        if fails or passed <= 0 or kind != "ok":
            print("MUTANTS baseline not clean")
            return 1
        survived = 0
        for name, rel, old, new in MUTATIONS:
            with tempfile.TemporaryDirectory(prefix="m6-mut-") as td_s:
                td = Path(td_s)
                for p in list(PROD_FILES.keys()) + [SCHED]:
                    dst = td / p
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(ROOT / p, dst)
                text = (td / rel).read_text(encoding="utf-8")
                if text.count(old) != 1:
                    print(f"MUTATION BADPAT {name} ({text.count(old)})")
                    survived += 1
                    continue
                (td / rel).write_text(text.replace(old, new, 1), encoding="utf-8")
                mfails, _mpassed, mkind = run_once(td, jb)
                if mkind in ("javac", "timeout", "signal", "crash"):
                    print(f"MUTATION ERROR    {name} ({mkind}) <- {mfails[0].splitlines()[0][:100]}")
                    survived += 1
                elif mkind == "test" and mfails:
                    print(f"MUTATION KILLED   {name} <- {mfails[0].splitlines()[0][:100]}")
                else:
                    print(f"MUTATION SURVIVED {name}")
                    survived += 1
        if mutanchors is not None:
            mutanchors.done(len(MUTATIONS))
        print(f"M6 mutations total={len(MUTATIONS)} killed={len(MUTATIONS) - survived} survived={survived}")
        if survived:
            fails.append(f"survived={survived}")
    print("host_p27_m6_d2_account_bridge_test:", "PASS" if not fails else "FAIL")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
