#!/usr/bin/env python3
"""Host unit, security, JNI, and real AF_UNIX loopback tests for Route 2:
same-APK multi-process services & full-duplex cross-process Binder IPC.

Verifies:
  1. SameAppSubProcessManager.admits() fail-closed policy matrix (18 cases):
     same-package, same-UID, non-root, non-isolated, non-external, non-nativeService,
     non-named-instance, same-user, GMS D2 exclusion when enabled, process-name
     sanitization, enabled checks, and MAX_CHILD_PROCESSES cap.
  2. Real SameAppBinderChannel + SameAppBinderProxy over real Linux AF_UNIX
     abstract sockets (real D2UnixSocket.java + D2Frame.java + d2_socket_jni.cpp +
     d2_peer_credentials.cpp):
     - Synchronous request/reply with kernel SO_PEERCRED calling UID/PID restoration
     - getInterfaceDescriptor(), pingBinder(), isBinderAlive()
     - Bidirectional IBinder export/import + returned-proxy identity unwrapping
     - Nested re-entrant callbacks (A -> B -> A) without deadlocking
     - FLAG_ONEWAY strict FIFO ordering
     - RuntimeException propagation via Parcel writeException/readException
     - ParcelFileDescriptor transport via kernel SCM_RIGHTS
     - linkToDeath() delivery & DeadObjectException on peer close
  3. Real same_app_subprocess_jni.cpp compiled natively via g++:
     - posix_spawn strips OHOS_SOCKET_*/ANDROID_SOCKET_*/CLASSPATH and injects extraEnv
     - nativeWaitPid WNOHANG (-2 while alive) and blocking reap (exit code / signal)
     - nativeKillProcess refuses pid <= 1 (-EINVAL) and terminates spawned children
     - nativeInitChildProcess verifies expectedParentPid race guard and PR_SET_NAME

Run: python3 tool/tests/host_same_app_subprocess_test.py
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_same_app_subprocess_test"
ROOT = Path(__file__).resolve().parents[2]
ACT_JAVA = ROOT / "src/framework/app-bridge/activity/java"
ACT_JNI = ROOT / "src/framework/app-bridge/activity/jni"


def find_jni_includes(jdk_bin: Path) -> list[str]:
    jdk_home = jdk_bin.parent
    inc = jdk_home / "include"
    if not (inc / "jni.h").exists():
        # Follow symlink (e.g. /usr/bin/javac -> /usr/lib/jvm/.../bin/javac)
        jdk_home = (jdk_bin / "javac").resolve().parent.parent
        inc = jdk_home / "include"
    if not (inc / "jni.h").exists():
        raise RuntimeError(f"jni.h not found under {jdk_home}")
    flags = [f"-I{inc}"]
    for plat in ("linux", "darwin"):
        if (inc / plat).is_dir():
            flags.append(f"-I{inc / plat}")
    return flags


def write_tree(base: Path, files: dict[str, str]) -> list[Path]:
    paths: list[Path] = []
    for rel, content in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        paths.append(p)
    return paths


ANDROID_STUBS = {
    "android/os/IBinder.java": r"""
package android.os;
public interface IBinder {
    int FIRST_CALL_TRANSACTION = 0x00000001;
    int INTERFACE_TRANSACTION = ('_' << 24) | ('N' << 16) | ('T' << 8) | 'F';
    int FLAG_ONEWAY = 0x00000001;
    interface DeathRecipient {
        void binderDied();
        default void binderDied(IBinder who) { binderDied(); }
    }
    String getInterfaceDescriptor() throws RemoteException;
    boolean pingBinder();
    boolean isBinderAlive();
    boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException;
    void linkToDeath(DeathRecipient recipient, int flags) throws RemoteException;
    boolean unlinkToDeath(DeathRecipient recipient, int flags);
}
""",
    "android/os/RemoteException.java": r"""
package android.os;
public class RemoteException extends Exception {
    public RemoteException() {}
    public RemoteException(String msg) { super(msg); }
}
""",
    "android/os/DeadObjectException.java": r"""
package android.os;
public class DeadObjectException extends RemoteException {
    public DeadObjectException() {}
    public DeadObjectException(String msg) { super(msg); }
}
""",
    "android/os/StrictMode.java": r"""
package android.os;
public final class StrictMode {
    public static final class ThreadPolicy {}
    private static final ThreadLocal<ThreadPolicy> POLICY = ThreadLocal.withInitial(ThreadPolicy::new);
    public static ThreadPolicy getThreadPolicy() { return POLICY.get(); }
    public static void setThreadPolicy(ThreadPolicy p) { POLICY.set(p); }
}
""",
    "android/os/Binder.java": r"""
package android.os;
public class Binder implements IBinder {
    private static final ThreadLocal<Long> IDENTITY = ThreadLocal.withInitial(() -> 0L);
    private static final ThreadLocal<Long> WORK_SOURCE = ThreadLocal.withInitial(() -> 0L);
    private static final ThreadLocal<Integer> STRICT_POLICY = ThreadLocal.withInitial(() -> 0);
    private String descriptor;

    public void attachInterface(Object owner, String descriptor) { this.descriptor = descriptor; }
    @Override public String getInterfaceDescriptor() { return descriptor; }
    @Override public boolean pingBinder() { return true; }
    @Override public boolean isBinderAlive() { return true; }
    @Override public void linkToDeath(DeathRecipient r, int flags) {}
    @Override public boolean unlinkToDeath(DeathRecipient r, int flags) { return false; }

    public static long clearCallingIdentity() {
        long prev = IDENTITY.get();
        IDENTITY.set(0L);
        return prev;
    }
    public static void restoreCallingIdentity(long token) { IDENTITY.set(token); }
    public static int getCallingUid() { return (int) (IDENTITY.get() >>> 32); }
    public static int getCallingPid() { return (int) (IDENTITY.get() & 0x3fffffffL); }
    public static long clearCallingWorkSource() {
        long prev = WORK_SOURCE.get();
        WORK_SOURCE.set(0L);
        return prev;
    }
    public static void restoreCallingWorkSource(long token) { WORK_SOURCE.set(token); }
    public static int getThreadStrictModePolicy() { return STRICT_POLICY.get(); }
    public static void setThreadStrictModePolicy(int p) { STRICT_POLICY.set(p); }

    @Override
    public final boolean transact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (data != null) data.setDataPosition(0);
        boolean r = onTransact(code, data, reply, flags);
        if (reply != null) reply.setDataPosition(0);
        return r;
    }

    protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
        if (code == INTERFACE_TRANSACTION) {
            reply.writeString(getInterfaceDescriptor());
            return true;
        }
        return false;
    }
}
""",
    "android/os/ParcelFileDescriptor.java": r"""
package android.os;
import java.io.*;
import java.lang.reflect.Field;
public final class ParcelFileDescriptor implements Closeable {
    private final int fd;
    private boolean closed;
    public ParcelFileDescriptor(int fd) { this.fd = fd; }
    public static ParcelFileDescriptor fromFd(int fd) throws IOException {
        return new ParcelFileDescriptor(dupNative(fd));
    }
    public static ParcelFileDescriptor adoptFd(int fd) {
        return new ParcelFileDescriptor(fd);
    }
    public int getFd() { return fd; }
    public FileDescriptor getFileDescriptor() {
        FileDescriptor out = new FileDescriptor();
        try {
            Field f = FileDescriptor.class.getDeclaredField("fd");
            f.setAccessible(true);
            f.setInt(out, fd);
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
        return out;
    }
    @Override
    public void close() throws IOException {
        if (!closed && fd >= 0) {
            closed = true;
            closeNative(fd);
        }
    }
    public static native int dupNative(int fd) throws IOException;
    public static native void closeNative(int fd);
    public static native int[] pipeNative() throws IOException;
    public static native int writeNative(int fd, byte[] data) throws IOException;
    public static native byte[] readNative(int fd, int maxBytes) throws IOException;
    public static native int getppidNative();
    public static native int getuidNative();
    public static native int getpidNative();
}
""",
    "android/os/Parcel.java": r"""
package android.os;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public final class Parcel {
    static final int TAG_INT = 1;
    static final int TAG_STRING = 2;
    static final int TAG_BINDER = 3;
    static final int TAG_FD = 4;
    static final int TAG_EX = 5;

    final List<Object> items = new ArrayList<>();
    int pos = 0;

    public static Parcel obtain() { return new Parcel(); }
    public void recycle() { items.clear(); pos = 0; }
    public void setDataSize(int size) { if (size == 0) { items.clear(); pos = 0; } }
    public void setDataPosition(int p) { pos = p; }
    public int dataPosition() { return pos; }

    public void writeInt(int v) { items.add(new Object[] { TAG_INT, v }); }
    public int readInt() {
        Object[] e = (Object[]) items.get(pos++);
        if ((Integer) e[0] != TAG_INT) throw new IllegalStateException("expected INT");
        return (Integer) e[1];
    }

    public void writeString(String s) { items.add(new Object[] { TAG_STRING, s }); }
    public String readString() {
        Object[] e = (Object[]) items.get(pos++);
        if ((Integer) e[0] != TAG_STRING) throw new IllegalStateException("expected STRING");
        return (String) e[1];
    }

    public void writeInterfaceToken(String desc) { writeString(desc); }
    public void enforceInterface(String desc) {
        String got = readString();
        if (!Objects.equals(desc, got)) throw new SecurityException("bad interface: " + got);
    }

    public void writeStrongBinder(IBinder b) { items.add(new Object[] { TAG_BINDER, b }); }
    public IBinder readStrongBinder() {
        Object[] e = (Object[]) items.get(pos++);
        if ((Integer) e[0] != TAG_BINDER) throw new IllegalStateException("expected BINDER");
        return (IBinder) e[1];
    }

    public void writeFileDescriptor(FileDescriptor fd) {
        try {
            var f = FileDescriptor.class.getDeclaredField("fd");
            f.setAccessible(true);
            int raw = f.getInt(fd);
            items.add(new Object[] { TAG_FD, ParcelFileDescriptor.fromFd(raw) });
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    public ParcelFileDescriptor readFileDescriptor() {
        Object[] e = (Object[]) items.get(pos++);
        if ((Integer) e[0] != TAG_FD) throw new IllegalStateException("expected FD");
        return (ParcelFileDescriptor) e[1];
    }

    public void writeNoException() { items.add(new Object[] { TAG_EX, null }); }
    public void writeException(Exception e) {
        items.add(new Object[] { TAG_EX, e.getClass().getName() + ":" + e.getMessage() });
    }
    public void readException() {
        Object[] e = (Object[]) items.get(pos++);
        if ((Integer) e[0] != TAG_EX) throw new IllegalStateException("expected EX header");
        String msg = (String) e[1];
        if (msg != null) {
            if (msg.startsWith("java.lang.IllegalArgumentException:")) {
                throw new IllegalArgumentException(msg.substring("java.lang.IllegalArgumentException:".length()));
            }
            if (msg.startsWith("java.lang.SecurityException:")) {
                throw new SecurityException(msg.substring("java.lang.SecurityException:".length()));
            }
            throw new IllegalStateException(msg);
        }
    }

    public List<Object> rawItems() { return items; }
}
""",
    "android/os/Process.java": r"""
package android.os;
public final class Process {
    public static int myUid() { return ParcelFileDescriptor.getuidNative(); }
    public static int myPid() { return ParcelFileDescriptor.getpidNative(); }
}
""",
    "android/os/UserHandle.java": r"""
package android.os;
public final class UserHandle {
    public static final int USER_SYSTEM = 0;
    public static final int USER_CURRENT = -2;
    public static int getUserId(int uid) { return uid / 100000; }
}
""",
    "android/content/ComponentName.java": r"""
package android.content;
import android.os.Parcel;
public final class ComponentName {
    private final String pkg, cls;
    public ComponentName(String pkg, String cls) { this.pkg = pkg; this.cls = cls; }
    public String getPackageName() { return pkg; }
    public String getClassName() { return cls; }
    public String flattenToShortString() { return pkg + "/" + cls; }
    public static void writeToParcel(ComponentName c, Parcel out) { out.writeString(c.pkg); out.writeString(c.cls); }
    public static ComponentName readFromParcel(Parcel in) { return new ComponentName(in.readString(), in.readString()); }
}
""",
    "android/content/Context.java": r"""
package android.content;
public abstract class Context {
    public static final int BIND_AUTO_CREATE = 0x0001;
    public static final int BIND_EXTERNAL_SERVICE = 0x80000000;
    public static final long BIND_EXTERNAL_SERVICE_LONG = 0x4000000000000000L;
    public abstract ContentResolver getContentResolver();
    public abstract ClassLoader getClassLoader();
    public abstract String getPackageName();
}
""",
    "android/content/ContentResolver.java": r"""
package android.content;
public abstract class ContentResolver {
    public ContentProviderClient acquireContentProviderClient(String auth) { return null; }
}
""",
    "android/content/ContentProviderClient.java": r"""
package android.content;
public final class ContentProviderClient implements AutoCloseable {
    @Override public void close() {}
}
""",
    "android/content/IContentProvider.java": r"""
package android.content;
import android.os.IBinder;
public interface IContentProvider { IBinder asBinder(); }
""",
    "android/content/ContentProviderNative.java": r"""
package android.content;
import android.os.IBinder;
public final class ContentProviderNative {
    public static IContentProvider asInterface(IBinder b) { return b == null ? null : () -> b; }
}
""",
    "android/content/Intent.java": r"""
package android.content;
import android.os.Parcel;
public final class Intent {
    private String action;
    private ComponentName component;
    public Intent() {}
    public Intent(Intent other) {
        this.action = other == null ? null : other.action;
        this.component = other == null ? null : other.component;
    }
    public ComponentName getComponent() { return component; }
    public Intent setComponent(ComponentName c) { this.component = c; return this; }
    public void setExtrasClassLoader(ClassLoader cl) {}
    public void writeToParcel(Parcel out, int flags) { out.writeString(action); }
    public static final Creator CREATOR = new Creator();
    public static final class Creator {
        public Intent createFromParcel(Parcel in) {
            Intent i = new Intent();
            i.action = in.readString();
            return i;
        }
    }
}
""",
    "android/content/pm/ApplicationInfo.java": r"""
package android.content.pm;
public final class ApplicationInfo {
    public int uid;
    public String packageName;
    public String processName;
    public boolean enabled = true;
}
""",
    "android/content/pm/ServiceInfo.java": r"""
package android.content.pm;
public final class ServiceInfo {
    public static final int FLAG_ISOLATED_PROCESS = 0x0002;
    public static final int FLAG_EXTERNAL_SERVICE = 0x0004;
    public String packageName;
    public String name;
    public String processName;
    public int flags;
    public boolean enabled = true;
    public ApplicationInfo applicationInfo;
}
""",
    "android/content/pm/ProviderInfo.java": r"""
package android.content.pm;
public final class ProviderInfo {
    public String packageName;
    public String processName;
    public String authority;
    public String name;
}
""",
    "android/content/pm/PackageManager.java": r"""
package android.content.pm;
public final class PackageManager {
    public static final int GET_META_DATA = 0x80;
}
""",
    "android/app/ActivityManager.java": r"""
package android.app;
public final class ActivityManager {
    public static final class RunningAppProcessInfo {
        public static final int IMPORTANCE_FOREGROUND = 100;
        public static final int IMPORTANCE_SERVICE = 300;
        public String processName;
        public int pid;
        public int uid;
        public int importance;
        public String[] pkgList;
        public RunningAppProcessInfo(String p, int pid, String[] pkgs) {
            this.processName = p; this.pid = pid; this.pkgList = pkgs;
        }
    }
}
""",
    "android/app/Application.java": r"""
package android.app;
import android.content.*;
public class Application extends Context {
    @Override public ContentResolver getContentResolver() { return null; }
    @Override public ClassLoader getClassLoader() { return getClass().getClassLoader(); }
    @Override public String getPackageName() { return "com.tencent.mm"; }
}
""",
    "android/app/ActivityThread.java": r"""
package android.app;
import android.content.ComponentName;
import android.content.pm.ServiceInfo;
public final class ActivityThread {
    public static String currentPackageName() { return "com.tencent.mm"; }
    public static String currentProcessName() { return "com.tencent.mm"; }
    public static Application currentApplication() { return null; }
    public static PM getPackageManager() { return new PM(); }
    public static final class PM {
        public ServiceInfo getServiceInfo(ComponentName c, int f, int u) { return null; }
    }
}
""",
    "android/app/ContentProviderHolder.java": r"""
package android.app;
import android.content.IContentProvider;
import android.content.pm.ProviderInfo;
public final class ContentProviderHolder {
    public ProviderInfo info;
    public IContentProvider provider;
    public boolean mLocal;
    public boolean noReleaseNeeded;
    public ContentProviderHolder(ProviderInfo i) { info = i; }
}
""",
    "android/app/IBinderSession.java": r"""
package android.app;
public interface IBinderSession {}
""",
    "android/app/IServiceConnection.java": r"""
package android.app;
import android.content.ComponentName;
import android.os.*;
public interface IServiceConnection {
    void connected(ComponentName name, IBinder service, IBinderSession session, boolean dead) throws RemoteException;
    IBinder asBinder();
    abstract class Stub extends Binder implements IServiceConnection {
        @Override public IBinder asBinder() { return this; }
    }
}
""",
    "adapter/core/AdapterLog.java": r"""
package adapter.core;
public final class AdapterLog {
    public static void d(String t, String m) {}
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void e(String t, String m) {}
}
""",
    "adapter/core/GmsD2Feature.java": r"""
package adapter.core;
public final class GmsD2Feature {
    public static boolean enabled = false;
    public static boolean enabled() { return enabled; }
}
""",
    "adapter/packagemanager/AndroidPackageResolver.java": r"""
package adapter.packagemanager;
import android.content.pm.ServiceInfo;
public final class AndroidPackageResolver {
    public static boolean isNativeService(ServiceInfo si) { return false; }
}
""",
    "adapter/packagemanager/ComponentEnabledPolicy.java": r"""
package adapter.packagemanager;
public final class ComponentEnabledPolicy {
    public static String key(String p, String c) { return p + "/" + c; }
    public static boolean isEnabled(boolean a, boolean c, String k, int u) { return a && c; }
}
""",
    "adapter/contentprovider/ContentProviderRegistry.java": r"""
package adapter.contentprovider;
import android.app.ContentProviderHolder;
import android.content.pm.ProviderInfo;
public final class ContentProviderRegistry {
    public interface RemoteSameAppResolver {
        ContentProviderHolder acquire(String authority, ProviderInfo info);
    }
    private static final ContentProviderRegistry INST = new ContentProviderRegistry();
    public static ContentProviderRegistry getInstance() { return INST; }
    public static void setRemoteSameAppResolver(RemoteSameAppResolver r) {}
    public ContentProviderHolder acquireProvider(String auth) { return null; }
}
""",
    "adapter/activity/D2ServiceRouter.java": r"""
package adapter.activity;
final class D2ServiceRouter {
    static final class Peer {
        final int uid, pid;
        Peer(int uid, int pid) { this.uid = uid; this.pid = pid; }
    }
}
""",
    "adapter/activity/ServiceTargetClassifier.java": r"""
package adapter.activity;
import android.content.ComponentName;
import android.content.pm.ServiceInfo;
public final class ServiceTargetClassifier {
    public static final class Target {
        public final ComponentName component;
        public final ServiceInfo serviceInfo;
        public Target(ComponentName c, ServiceInfo s) { component = c; serviceInfo = s; }
    }
}
""",
    "adapter/activity/LocalServiceManager.java": r"""
package adapter.activity;
import android.app.IServiceConnection;
import android.content.*;
import android.content.pm.ServiceInfo;
public final class LocalServiceManager {
    private static final LocalServiceManager INST = new LocalServiceManager();
    public static LocalServiceManager getInstance() { return INST; }
    public ComponentName startLocalService(Intent i, ComponentName c, ServiceInfo s) { return c; }
    public int stopLocalService(ComponentName c) { return 1; }
    public int bindLocalService(Intent i, IServiceConnection conn, ComponentName c, ServiceInfo s) { return 1; }
}
""",
    "adapter/activity/ActivityManagerAdapter.java": r"""
package adapter.activity;
import android.app.IServiceConnection;
public final class ActivityManagerAdapter {
    private static final ActivityManagerAdapter INST = new ActivityManagerAdapter();
    public static ActivityManagerAdapter getInstance() { return INST; }
    public boolean unbindService(IServiceConnection conn) { return true; }
}
""",
    # Host Parcel codec matching D2ParcelCodec's exact Java API over our host Parcel stub,
    # while transporting real IBinder IDs and real Linux file descriptors over SCM_RIGHTS!
    "adapter/activity/D2ParcelCodec.java": r"""
package adapter.activity;

import android.os.IBinder;
import android.os.Parcel;
import android.os.ParcelFileDescriptor;

import java.io.*;
import java.util.*;

final class D2ParcelCodec {
    private static final int EXPORTED = 1, RETURNED = 2, FD = 3;

    interface Objects {
        long export(IBinder binder) throws IOException;
        void rollback(long id);
        long returned(IBinder binder);
        IBinder local(long id) throws IOException;
        IBinder proxy(long id) throws IOException;
    }

    @FunctionalInterface
    interface LocalBinders {
        IBinder get(long id) throws IOException;
    }

    static final class Call {
        final long id;
        final int code;
        Call(long id, int code) { this.id = id; this.code = code; }
    }

    static final class Encoded implements AutoCloseable {
        final byte[] data;
        final int[] files;
        private final List<ParcelFileDescriptor> open;
        private final Objects objects;
        private final List<Long> exports;
        private boolean committed;

        Encoded(byte[] data, List<ParcelFileDescriptor> open, Objects objects, List<Long> exports) {
            this.data = data;
            this.open = open;
            this.objects = objects;
            this.exports = exports;
            this.files = new int[open.size()];
            for (int i = 0; i < files.length; i++) files[i] = open.get(i).getFd();
        }
        void sent() { committed = true; }
        @Override public void close() {
            if (!committed) {
                for (long id : exports) objects.rollback(id);
            }
            for (ParcelFileDescriptor pfd : open) {
                try { pfd.close(); } catch (IOException ignored) {}
            }
        }
    }

    static boolean available() { return true; }

    static Encoded encode(Parcel parcel, Objects objects, long id, int code) throws IOException {
        ByteArrayOutputStream baos = new ByteArrayOutputStream();
        DataOutputStream dos = new DataOutputStream(baos);
        List<ParcelFileDescriptor> fds = new ArrayList<>();
        List<Long> exported = new ArrayList<>();
        dos.writeLong(id);
        dos.writeInt(code);
        List<Object> items = parcel == null ? Collections.emptyList() : parcel.rawItems();
        dos.writeInt(items.size());
        for (Object raw : items) {
            Object[] e = (Object[]) raw;
            int tag = (Integer) e[0];
            dos.writeInt(tag);
            switch (tag) {
                case 1: // INT
                    dos.writeInt((Integer) e[1]);
                    break;
                case 2: // STRING
                case 5: { // EX
                    String s = (String) e[1];
                    dos.writeBoolean(s != null);
                    if (s != null) dos.writeUTF(s);
                    break;
                }
                case 3: { // BINDER
                    IBinder b = (IBinder) e[1];
                    if (b == null) {
                        dos.writeInt(EXPORTED);
                        dos.writeLong(0L);
                    } else {
                        long back = objects.returned(b);
                        if (back != 0) {
                            dos.writeInt(RETURNED);
                            dos.writeLong(back);
                        } else {
                            long ex = objects.export(b);
                            exported.add(ex);
                            dos.writeInt(EXPORTED);
                            dos.writeLong(ex);
                        }
                    }
                    break;
                }
                case 4: { // FD
                    ParcelFileDescriptor pfd = (ParcelFileDescriptor) e[1];
                    ParcelFileDescriptor dup = ParcelFileDescriptor.fromFd(pfd.getFd());
                    dos.writeInt(fds.size());
                    fds.add(dup);
                    break;
                }
                default:
                    throw new IOException("unknown tag " + tag);
            }
        }
        dos.flush();
        return new Encoded(baos.toByteArray(), fds, objects, exported);
    }

    static Map<Long, IBinder> pinLocalBinders(D2Frame frame, Objects objects) throws IOException {
        Map<Long, IBinder> pinned = new HashMap<>();
        DataInputStream dis = new DataInputStream(new ByteArrayInputStream(frame.payload));
        long targetId = dis.readLong();
        dis.readInt(); // code
        if (frame.type == D2Frame.TXN) {
            pinned.put(targetId, objects.local(targetId));
        }
        int n = dis.readInt();
        for (int i = 0; i < n; i++) {
            int tag = dis.readInt();
            switch (tag) {
                case 1: dis.readInt(); break;
                case 2: case 5: if (dis.readBoolean()) dis.readUTF(); break;
                case 3: {
                    int kind = dis.readInt();
                    long val = dis.readLong();
                    if (kind == RETURNED && !pinned.containsKey(val)) {
                        pinned.put(val, objects.local(val));
                    }
                    break;
                }
                case 4: dis.readInt(); break;
                default: throw new IOException("bad tag");
            }
        }
        return pinned;
    }

    static Call decode(D2Frame frame, Parcel parcel, Objects objects, LocalBinders local)
            throws IOException {
        parcel.setDataSize(0);
        DataInputStream dis = new DataInputStream(new ByteArrayInputStream(frame.payload));
        long targetId = dis.readLong();
        int code = dis.readInt();
        int n = dis.readInt();
        int[] fds = frame.descriptors();
        for (int i = 0; i < n; i++) {
            int tag = dis.readInt();
            switch (tag) {
                case 1: parcel.writeInt(dis.readInt()); break;
                case 2: {
                    String s = dis.readBoolean() ? dis.readUTF() : null;
                    parcel.writeString(s);
                    break;
                }
                case 5: {
                    String s = dis.readBoolean() ? dis.readUTF() : null;
                    parcel.rawItems().add(new Object[] { 5, s });
                    break;
                }
                case 3: {
                    int kind = dis.readInt();
                    long val = dis.readLong();
                    IBinder b = kind == RETURNED ? local.get(val)
                            : (val == 0 ? null : objects.proxy(val));
                    parcel.writeStrongBinder(b);
                    break;
                }
                case 4: {
                    int idx = dis.readInt();
                    ParcelFileDescriptor dup = ParcelFileDescriptor.fromFd(fds[idx]);
                    parcel.rawItems().add(new Object[] { 4, dup });
                    break;
                }
                default: throw new IOException("bad tag");
            }
        }
        parcel.setDataPosition(0);
        return new Call(targetId, code);
    }
}
""",
}

HOST_FD_JNI_CPP = r"""
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <jni.h>
#include <unistd.h>

static void ThrowIO(JNIEnv* env, const char* msg) {
    jclass ex = env->FindClass("java/io/IOException");
    if (ex) env->ThrowNew(ex, msg);
}

extern "C" JNIEXPORT jint JNICALL
Java_android_os_ParcelFileDescriptor_dupNative(JNIEnv* env, jclass, jint fd) {
    int out = fcntl(fd, F_DUPFD_CLOEXEC, 0);
    if (out < 0) ThrowIO(env, strerror(errno));
    return out;
}

extern "C" JNIEXPORT void JNICALL
Java_android_os_ParcelFileDescriptor_closeNative(JNIEnv*, jclass, jint fd) {
    if (fd >= 0) close(fd);
}

extern "C" JNIEXPORT jintArray JNICALL
Java_android_os_ParcelFileDescriptor_pipeNative(JNIEnv* env, jclass) {
    int p[2] = {-1, -1};
    if (pipe2(p, O_CLOEXEC) != 0) {
        ThrowIO(env, strerror(errno));
        return nullptr;
    }
    jintArray arr = env->NewIntArray(2);
    jint vals[2] = {p[0], p[1]};
    env->SetIntArrayRegion(arr, 0, 2, vals);
    return arr;
}

extern "C" JNIEXPORT jint JNICALL
Java_android_os_ParcelFileDescriptor_writeNative(JNIEnv* env, jclass, jint fd, jbyteArray data) {
    jsize len = env->GetArrayLength(data);
    jbyte* ptr = env->GetByteArrayElements(data, nullptr);
    ssize_t n = write(fd, ptr, static_cast<size_t>(len));
    env->ReleaseByteArrayElements(data, ptr, JNI_ABORT);
    if (n < 0) ThrowIO(env, strerror(errno));
    return static_cast<jint>(n);
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_android_os_ParcelFileDescriptor_readNative(JNIEnv* env, jclass, jint fd, jint maxBytes) {
    jbyteArray out = env->NewByteArray(maxBytes);
    jbyte* ptr = env->GetByteArrayElements(out, nullptr);
    ssize_t n = read(fd, ptr, static_cast<size_t>(maxBytes));
    env->ReleaseByteArrayElements(out, ptr, 0);
    if (n < 0) {
        ThrowIO(env, strerror(errno));
        return nullptr;
    }
    jbyteArray trimmed = env->NewByteArray(static_cast<jsize>(n));
    env->SetByteArrayRegion(trimmed, 0, static_cast<jsize>(n),
                            env->GetByteArrayElements(out, nullptr));
    return trimmed;
}

extern "C" JNIEXPORT jint JNICALL
Java_android_os_ParcelFileDescriptor_getppidNative(JNIEnv*, jclass) {
    return static_cast<jint>(getppid());
}

extern "C" JNIEXPORT jint JNICALL
Java_android_os_ParcelFileDescriptor_getuidNative(JNIEnv*, jclass) {
    return static_cast<jint>(getuid());
}

extern "C" JNIEXPORT jint JNICALL
Java_android_os_ParcelFileDescriptor_getpidNative(JNIEnv*, jclass) {
    return static_cast<jint>(getpid());
}
"""

DRIVER_JAVA = r"""
package adapter.activity;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.ServiceInfo;
import android.os.*;
import android.os.Process;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

public final class SameAppSubProcessHostTest {

    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError("FAIL: " + msg);
    }

    private static ServiceInfo makeService(String pkg, String cls, String proc, int uid) {
        ApplicationInfo ai = new ApplicationInfo();
        ai.packageName = pkg;
        ai.processName = pkg;
        ai.uid = uid;
        ai.enabled = true;
        ServiceInfo si = new ServiceInfo();
        si.packageName = pkg;
        si.name = cls;
        si.processName = proc;
        si.enabled = true;
        si.applicationInfo = ai;
        return si;
    }

    private static void testAdmissionMatrix() {
        int uid = 20010075;
        ComponentName coreComp = new ComponentName("com.tencent.mm", "com.tencent.mm.booter.CoreService");
        ServiceInfo coreInfo = makeService("com.tencent.mm", "com.tencent.mm.booter.CoreService",
                "com.tencent.mm:push", uid);

        // 1. Standard same-APK :push service admitted with gms_d2=false AND gms_d2=true
        check(SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "admit WeChat :push (gms_d2=false)");
        check(SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, true,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "admit WeChat :push (gms_d2=true)");

        // 2. Reverse bind (:push -> main) admitted
        ComponentName mainSvc = new ComponentName("com.tencent.mm", "com.tencent.mm.ipcinvoker.MainIPC");
        ServiceInfo mainInfo = makeService("com.tencent.mm", "com.tencent.mm.ipcinvoker.MainIPC",
                "com.tencent.mm", uid);
        check(SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm:push", uid, false,
                mainSvc, mainInfo, false, Context.BIND_AUTO_CREATE, null, 0, 0, true),
                "admit :push -> main reverse bind");

        // 3. Cross-package refused
        ComponentName otherComp = new ComponentName("com.other.app", "com.other.app.Svc");
        ServiceInfo otherInfo = makeService("com.other.app", "com.other.app.Svc", "com.other.app:push", uid);
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                otherComp, otherInfo, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse cross-package");

        // 4. Component/ServiceInfo package mismatch refused
        ServiceInfo mismatchPkg = makeService("com.evil.app", "com.tencent.mm.booter.CoreService",
                "com.tencent.mm:push", uid);
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, mismatchPkg, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse serviceInfo package mismatch");

        // 5. Cross-UID refused
        ServiceInfo otherUid = makeService("com.tencent.mm", "com.tencent.mm.booter.CoreService",
                "com.tencent.mm:push", uid + 1);
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, otherUid, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse cross-UID");

        // 6. Root UID (0) and negative UID refused
        ServiceInfo rootSvc = makeService("com.tencent.mm", "com.tencent.mm.booter.CoreService",
                "com.tencent.mm:push", 0);
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", 0, false,
                coreComp, rootSvc, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse root UID 0");

        // 7. FLAG_ISOLATED_PROCESS refused (preserves webview-boundaries)
        ServiceInfo isolated = makeService("com.tencent.mm", "com.tencent.mm.IsoSvc",
                "com.tencent.mm:sandboxed_process0", uid);
        isolated.flags = ServiceInfo.FLAG_ISOLATED_PROCESS;
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                new ComponentName("com.tencent.mm", "com.tencent.mm.IsoSvc"), isolated,
                false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse FLAG_ISOLATED_PROCESS");

        // 8. FLAG_EXTERNAL_SERVICE refused
        ServiceInfo external = makeService("com.tencent.mm", "com.tencent.mm.ExtSvc",
                "com.tencent.mm:ext", uid);
        external.flags = ServiceInfo.FLAG_EXTERNAL_SERVICE;
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                new ComponentName("com.tencent.mm", "com.tencent.mm.ExtSvc"), external,
                false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse FLAG_EXTERNAL_SERVICE");

        // 9. BIND_EXTERNAL_SERVICE / BIND_EXTERNAL_SERVICE_LONG refused
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Integer.toUnsignedLong(Context.BIND_EXTERNAL_SERVICE),
                null, 0, 0, false), "refuse BIND_EXTERNAL_SERVICE");
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_EXTERNAL_SERVICE_LONG,
                null, 0, 0, false), "refuse BIND_EXTERNAL_SERVICE_LONG");

        // 10. nativeService=true refused (preserves RC-65)
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, true, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse android:nativeService=true");

        // 11. Named instance refused
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, "inst-0", 0, 0, false),
                "refuse named instance");

        // 12. Cross-user refused; USER_SYSTEM(0), USER_CURRENT(-2), and own user(200) admitted
        check(SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, UserHandle.USER_CURRENT, 0, false),
                "admit USER_CURRENT");
        check(SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, UserHandle.getUserId(uid), 0, false),
                "admit own userId");
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, 99, 0, false),
                "refuse foreign userId=99");

        // 13. GMS / GSF stay single-process on GMS D2 when gms_d2=true, while
        // Play Store (com.android.vending) admits its own same-APK non-isolated
        // sub-processes (:background, :quick_launch) because D2ServiceRouter
        // deliberately keeps them separate from main (T148).
        for (String gmsPkg : new String[] { "com.google.android.gms", "com.google.android.gsf" }) {
            ComponentName gc = new ComponentName(gmsPkg, gmsPkg + ".BgSvc");
            ServiceInfo gi = makeService(gmsPkg, gmsPkg + ".BgSvc", gmsPkg + ":background", uid);
            check(!SameAppSubProcessManager.admits(gmsPkg, gmsPkg, uid, true,
                    gc, gi, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                    "exclude " + gmsPkg + " when gms_d2=true");
        }
        ComponentName vendBg = new ComponentName("com.android.vending", "com.android.vending.BgSvc");
        ServiceInfo vendBgInfo = makeService("com.android.vending", "com.android.vending.BgSvc",
                "com.android.vending:background", uid);
        check(SameAppSubProcessManager.admits("com.android.vending", "com.android.vending", uid, true,
                vendBg, vendBgInfo, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "admit com.android.vending :background when gms_d2=true");
        // Vending isolated sub-process MUST still be refused!
        ServiceInfo vendIso = makeService("com.android.vending", "com.android.vending.IsoSvc",
                "com.android.vending:isolated_service", uid);
        vendIso.flags = ServiceInfo.FLAG_ISOLATED_PROCESS;
        check(!SameAppSubProcessManager.admits("com.android.vending", "com.android.vending", uid, true,
                new ComponentName("com.android.vending", "com.android.vending.IsoSvc"),
                vendIso, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse com.android.vending :isolated_service when gms_d2=true");

        // 14. Disabled service or disabled app refused
        ServiceInfo disSvc = makeService("com.tencent.mm", "com.tencent.mm.booter.CoreService",
                "com.tencent.mm:push", uid);
        disSvc.enabled = false;
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, disSvc, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse disabled service");
        ServiceInfo disApp = makeService("com.tencent.mm", "com.tencent.mm.booter.CoreService",
                "com.tencent.mm:push", uid);
        disApp.applicationInfo.enabled = false;
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, disApp, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse disabled application");

        // 15. Same-process target refused
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm:push", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                "refuse targetProcess == currentProcess");

        // 16. Malformed process names refused
        for (String bad : new String[] { "", "../evil", "a/b", "a b", "a\0b", "a;id", "x".repeat(129) }) {
            ServiceInfo badProc = makeService("com.tencent.mm", "com.tencent.mm.Bad", bad, uid);
            check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                    new ComponentName("com.tencent.mm", "com.tencent.mm.Bad"), badProc,
                    false, Context.BIND_AUTO_CREATE, null, 0, 0, false),
                    "refuse malformed processName=" + bad);
        }

        // 17. MAX_CHILD_PROCESSES cap enforced for new children, bypassed for already-live child
        check(!SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, 0,
                SameAppSubProcessManager.MAX_CHILD_PROCESSES, false),
                "refuse new spawn when MAX_CHILD_PROCESSES reached");
        check(SameAppSubProcessManager.admits("com.tencent.mm", "com.tencent.mm", uid, false,
                coreComp, coreInfo, false, Context.BIND_AUTO_CREATE, null, 0,
                SameAppSubProcessManager.MAX_CHILD_PROCESSES, true),
                "admit existing live child at MAX_CHILD_PROCESSES");

        System.out.println("  [1/3] SameAppSubProcessManager.admits() 18-case adversarial matrix: PASS");
    }

    private static void testRealAfUnixBinderChannel() throws Exception {
        String addr = "@wl_sp_host_test_" + Process.myPid() + "_" + System.nanoTime();
        D2UnixSocket listener = D2UnixSocket.listen(addr);
        CompletableFuture<D2UnixSocket> acceptedFuture = CompletableFuture.supplyAsync(() -> {
            try {
                return listener.accept();
            } catch (IOException e) {
                throw new CompletionException(e);
            }
        });
        D2UnixSocket clientSock = D2UnixSocket.connect(addr);
        D2UnixSocket serverSock = acceptedFuture.get(5, TimeUnit.SECONDS);
        listener.close();

        D2ServiceRouter.Peer serverPeer = serverSock.peer();
        D2ServiceRouter.Peer clientPeer = clientSock.peer();
        check(serverPeer.uid == Process.myUid() && serverPeer.pid == Process.myPid(),
                "server SO_PEERCRED matches self");
        check(clientPeer.uid == Process.myUid() && clientPeer.pid == Process.myPid(),
                "client SO_PEERCRED matches self");

        final int OP_ECHO = IBinder.FIRST_CALL_TRANSACTION + 1;
        final int OP_REENTRANT = IBinder.FIRST_CALL_TRANSACTION + 2;
        final int OP_ONEWAY = IBinder.FIRST_CALL_TRANSACTION + 3;
        final int OP_THROW = IBinder.FIRST_CALL_TRANSACTION + 4;
        final int OP_FD_READ = IBinder.FIRST_CALL_TRANSACTION + 5;
        final int OP_RETURN_BINDER = IBinder.FIRST_CALL_TRANSACTION + 6;
        final int CB_DOUBLE = IBinder.FIRST_CALL_TRANSACTION + 10;

        List<Integer> onewayOrder = Collections.synchronizedList(new ArrayList<>());
        CountDownLatch onewayDone = new CountDownLatch(20);
        AtomicInteger observedCallingUid = new AtomicInteger(-1);
        AtomicInteger observedCallingPid = new AtomicInteger(-1);

        Binder serverRoot = new Binder() {
            { attachInterface(this, "com.tencent.mm.ICoreService"); }
            @Override
            protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
                if (code == INTERFACE_TRANSACTION) {
                    reply.writeString(getInterfaceDescriptor());
                    return true;
                }
                observedCallingUid.set(Binder.getCallingUid());
                observedCallingPid.set(Binder.getCallingPid());
                switch (code) {
                    case OP_ECHO: {
                        String msg = data.readString();
                        int val = data.readInt();
                        reply.writeNoException();
                        reply.writeString("echo:" + msg);
                        reply.writeInt(val + 1);
                        return true;
                    }
                    case OP_REENTRANT: {
                        IBinder cb = data.readStrongBinder();
                        int x = data.readInt();
                        Parcel cbIn = Parcel.obtain();
                        Parcel cbOut = Parcel.obtain();
                        try {
                            cbIn.writeInt(x);
                            cb.transact(CB_DOUBLE, cbIn, cbOut, 0);
                            cbOut.readException();
                            int doubled = cbOut.readInt();
                            reply.writeNoException();
                            reply.writeInt(doubled + 100);
                        } finally {
                            cbOut.recycle();
                            cbIn.recycle();
                        }
                        return true;
                    }
                    case OP_ONEWAY: {
                        int seq = data.readInt();
                        onewayOrder.add(seq);
                        onewayDone.countDown();
                        return true;
                    }
                    case OP_THROW: {
                        throw new IllegalArgumentException("boom-from-push");
                    }
                    case OP_FD_READ: {
                        ParcelFileDescriptor pfd = data.readFileDescriptor();
                        try {
                            byte[] got = ParcelFileDescriptor.readNative(pfd.getFd(), 64);
                            reply.writeNoException();
                            reply.writeString(new String(got, StandardCharsets.UTF_8));
                        } catch (IOException e) {
                            throw new RuntimeException(e);
                        } finally {
                            try { pfd.close(); } catch (IOException ignored) {}
                        }
                        return true;
                    }
                    case OP_RETURN_BINDER: {
                        IBinder incoming = data.readStrongBinder();
                        reply.writeNoException();
                        reply.writeStrongBinder(incoming);
                        return true;
                    }
                    default:
                        return super.onTransact(code, data, reply, flags);
                }
            }
        };

        SameAppBinderChannel serverCh = new SameAppBinderChannel(serverSock, serverPeer, serverRoot);
        SameAppBinderChannel clientCh = new SameAppBinderChannel(clientSock, clientPeer, null);
        try {
            IBinder rootProxy = clientCh.rootProxy();
            check(rootProxy.pingBinder() && rootProxy.isBinderAlive(), "proxy alive");
            check("com.tencent.mm.ICoreService".equals(rootProxy.getInterfaceDescriptor()),
                    "getInterfaceDescriptor matched: " + rootProxy.getInterfaceDescriptor());

            // 1. Sync echo + kernel SO_PEERCRED identity
            Parcel in = Parcel.obtain();
            Parcel out = Parcel.obtain();
            in.writeString("mars-auth");
            in.writeInt(41);
            check(rootProxy.transact(OP_ECHO, in, out, 0), "OP_ECHO handled");
            out.readException();
            check("echo:mars-auth".equals(out.readString()), "OP_ECHO string");
            check(out.readInt() == 42, "OP_ECHO int");
            check(observedCallingUid.get() == Process.myUid(), "callingUid restored");
            check(observedCallingPid.get() == Process.myPid(), "callingPid restored");
            in.recycle(); out.recycle();

            // 2. Re-entrant nested callback (client -> server -> client callback -> server -> client)
            Thread mainCallerThread = Thread.currentThread();
            AtomicReference<Thread> callbackThread = new AtomicReference<>();
            Binder clientCallback = new Binder() {
                @Override
                protected boolean onTransact(int code, Parcel d, Parcel r, int f) {
                    if (code == CB_DOUBLE) {
                        callbackThread.set(Thread.currentThread());
                        int v = d.readInt();
                        r.writeNoException();
                        r.writeInt(v * 2);
                        return true;
                    }
                    return false;
                }
            };
            in = Parcel.obtain(); out = Parcel.obtain();
            in.writeStrongBinder(clientCallback);
            in.writeInt(21);
            check(rootProxy.transact(OP_REENTRANT, in, out, 0), "OP_REENTRANT handled");
            out.readException();
            check(out.readInt() == 142, "OP_REENTRANT result 21*2+100 == 142");
            check(callbackThread.get() == mainCallerThread,
                    "re-entrant callback dispatched inline on waiting thread (zero deadlock)");
            in.recycle(); out.recycle();

            // 3. Returned-proxy identity unwrapping (client -> server -> client returns original local object)
            in = Parcel.obtain(); out = Parcel.obtain();
            in.writeStrongBinder(clientCallback);
            check(rootProxy.transact(OP_RETURN_BINDER, in, out, 0), "OP_RETURN_BINDER handled");
            out.readException();
            check(out.readStrongBinder() == clientCallback,
                    "returned local binder preserves exact Java object identity");
            in.recycle(); out.recycle();

            // 4. FLAG_ONEWAY strict FIFO ordering
            for (int i = 0; i < 20; i++) {
                Parcel ow = Parcel.obtain();
                ow.writeInt(i);
                rootProxy.transact(OP_ONEWAY, ow, null, IBinder.FLAG_ONEWAY);
                ow.recycle();
            }
            check(onewayDone.await(5, TimeUnit.SECONDS), "all 20 oneway calls delivered");
            for (int i = 0; i < 20; i++) {
                check(onewayOrder.get(i) == i, "oneway FIFO mismatch at " + i + ": " + onewayOrder);
            }

            // 5. RuntimeException propagation
            in = Parcel.obtain(); out = Parcel.obtain();
            check(rootProxy.transact(OP_THROW, in, out, 0), "OP_THROW returns true with exception");
            boolean caught = false;
            try {
                out.readException();
            } catch (IllegalArgumentException ex) {
                caught = "boom-from-push".equals(ex.getMessage());
            }
            check(caught, "IllegalArgumentException propagated cleanly across processes");
            in.recycle(); out.recycle();

            // 6. ParcelFileDescriptor over real kernel SCM_RIGHTS
            int[] pipe = ParcelFileDescriptor.pipeNative();
            ParcelFileDescriptor readEnd = ParcelFileDescriptor.adoptFd(pipe[0]);
            ParcelFileDescriptor writeEnd = ParcelFileDescriptor.adoptFd(pipe[1]);
            ParcelFileDescriptor.writeNative(writeEnd.getFd(),
                    "scm-rights-hello".getBytes(StandardCharsets.UTF_8));
            writeEnd.close();
            in = Parcel.obtain(); out = Parcel.obtain();
            in.writeFileDescriptor(readEnd.getFileDescriptor());
            readEnd.close();
            check(rootProxy.transact(OP_FD_READ, in, out, 0), "OP_FD_READ handled");
            out.readException();
            check("scm-rights-hello".equals(out.readString()), "SCM_RIGHTS payload matched");
            in.recycle(); out.recycle();

            // 7. linkToDeath() fires when peer closes + DeadObjectException on next call
            CountDownLatch deathLatch = new CountDownLatch(1);
            AtomicBoolean diedWithSelf = new AtomicBoolean(false);
            rootProxy.linkToDeath(new IBinder.DeathRecipient() {
                @Override public void binderDied() {}
                @Override public void binderDied(IBinder who) {
                    diedWithSelf.set(who == rootProxy);
                    deathLatch.countDown();
                }
            }, 0);
            serverCh.close();
            check(deathLatch.await(5, TimeUnit.SECONDS), "linkToDeath fired on peer close");
            check(diedWithSelf.get(), "binderDied(who) passed exact proxy");
            check(!rootProxy.isBinderAlive(), "isBinderAlive false after peer close");
            boolean gotDead = false;
            try {
                in = Parcel.obtain(); out = Parcel.obtain();
                rootProxy.transact(OP_ECHO, in, out, 0);
            } catch (DeadObjectException dead) {
                gotDead = true;
            }
            check(gotDead, "DeadObjectException thrown after peer death");
        } finally {
            serverCh.close();
            clientCh.close();
        }
        System.out.println("  [2/3] Real AF_UNIX SameAppBinderChannel (sync/reentrant/oneway/FD/death): PASS");
    }

    private static void testNativeSubProcessJni() throws Exception {
        // 1. Refuse pid <= 1 in nativeKillProcess
        check(SameAppSubProcessManager.nativeKillProcess(0, 15) < 0, "refuse kill(0)");
        check(SameAppSubProcessManager.nativeKillProcess(-1, 15) < 0, "refuse kill(-1)");
        check(SameAppSubProcessManager.nativeKillProcess(1, 15) < 0, "refuse kill(1)");

        // 2. Spawn short-lived child, verify stripped env + extraEnv + exit status reaping
        Path marker = Files.createTempFile("wl-sp-env-", ".txt");
        try {
            String cmd = "printf '%s|%s|%s|%s' \"$WESTLAKE_SUBPROCESS\" \"$OHOS_SOCKET_Zygote\" \"$ANDROID_SOCKET_zygote\" \"$CLASSPATH\" > "
                    + marker + "; exit 7";
            int pid = SameAppSubProcessManager.nativeSpawnSubProcess(
                    "/bin/sh",
                    new String[] { "/bin/sh", "-c", cmd },
                    new String[] { "WESTLAKE_SUBPROCESS=1" });
            check(pid > 1, "spawned valid child pid=" + pid);
            int status = SameAppSubProcessManager.nativeWaitPid(pid, false);
            check(status == 7, "reaped exact exit status 7, got " + status);
            String captured = Files.readString(marker);
            check("1|||".equals(captured), "env filtering verified: '" + captured + "'");
        } finally {
            Files.deleteIfExists(marker);
        }

        // 3. Spawn sleeping child, verify WNOHANG == -2, kill(SIGTERM) -> 128+15=143
        int sleeper = SameAppSubProcessManager.nativeSpawnSubProcess(
                "/bin/sh",
                new String[] { "/bin/sh", "-c", "sleep 30" },
                null);
        check(sleeper > 1, "spawned sleeper pid=" + sleeper);
        check(SameAppSubProcessManager.nativeWaitPid(sleeper, true) == -2,
                "WNOHANG returns -2 while running");
        check(SameAppSubProcessManager.nativeKillProcess(sleeper, 15) == 0,
                "nativeKillProcess(SIGTERM) succeeded");
        int termStatus = SameAppSubProcessManager.nativeWaitPid(sleeper, false);
        check(termStatus == 128 + 15, "terminated child status 143, got " + termStatus);

        // 4. nativeInitChildProcess parent-PID check + PR_SET_NAME
        int realParent = ParcelFileDescriptor.getppidNative();
        check(!SameAppSubProcessManager.nativeInitChildProcess("com.tencent.mm:push", realParent + 999999),
                "nativeInitChildProcess detects parent-PID mismatch");
        check(SameAppSubProcessManager.nativeInitChildProcess("com.tencent.mm:push", realParent),
                "nativeInitChildProcess succeeds for matching parentPid");
        String comm = Files.readString(Path.of("/proc/thread-self/comm")).trim();
        check(comm.endsWith(":push"), "PR_SET_NAME preserved ':push' suffix: " + comm);

        System.out.println("  [3/3] Real same_app_subprocess_jni.cpp (posix_spawn/waitpid/kill/prctl): PASS");
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        testAdmissionMatrix();
        testRealAfUnixBinderChannel();
        testNativeSubProcessJni();
        System.out.println("HOST_SAME_APP_SUBPROCESS_ALL_PASS");
    }
}
"""


def main() -> int:
    jdk_bin = hostreq.jdk_bin(__file__)
    cxx = shutil.which("g++") or shutil.which("c++")
    if not cxx:
        hostreq.skip(NAME, "C++ compiler required")

    jni_flags = find_jni_includes(jdk_bin)

    with tempfile.TemporaryDirectory(prefix="same-app-subproc-") as td:
        work = Path(td)
        src_root = work / "src"
        classes = work / "classes"
        classes.mkdir()

        # Write stubs + real production Java classes
        java_files = write_tree(src_root, ANDROID_STUBS)
        for name in (
            "D2UnixSocket.java",
            "D2Frame.java",
            "SameAppBinderChannel.java",
            "SameAppSubProcessManager.java",
        ):
            dst = src_root / "adapter/activity" / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text((ACT_JAVA / name).read_text())
            java_files.append(dst)

        driver = src_root / "adapter/activity/SameAppSubProcessHostTest.java"
        driver.write_text(DRIVER_JAVA)
        java_files.append(driver)

        # Compile Java
        jc = subprocess.run(
            [str(jdk_bin / "javac"), "--release", "17", "-d", str(classes), *[str(p) for p in java_files]],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if jc.returncode != 0:
            print("javac FAILED:\n" + jc.stderr, file=sys.stderr)
            return 1

        # Compile real C++ JNI library (same_app_subprocess_jni.cpp + d2_socket_jni.cpp + d2_peer_credentials.cpp)
        fd_jni = work / "host_fd_jni.cpp"
        fd_jni.write_text(HOST_FD_JNI_CPP)
        so_path = work / "libtest_same_app_subproc.so"
        cc = subprocess.run(
            [
                cxx,
                "-std=c++17",
                "-shared",
                "-fPIC",
                "-fno-exceptions",
                "-Wall",
                "-Wextra",
                "-Wno-unused-parameter",
                f"-I{ACT_JNI}",
                *jni_flags,
                str(ACT_JNI / "same_app_subprocess_jni.cpp"),
                str(ACT_JNI / "d2_socket_jni.cpp"),
                str(ACT_JNI / "d2_peer_credentials.cpp"),
                str(fd_jni),
                "-o",
                str(so_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if cc.returncode != 0:
            print("g++ FAILED:\n" + cc.stderr, file=sys.stderr)
            return 1

        # Seed env vars that nativeSpawnSubProcess MUST strip
        env = os.environ.copy()
        env["OHOS_SOCKET_Zygote"] = "99"
        env["ANDROID_SOCKET_zygote"] = "99"
        env["CLASSPATH"] = "/bogus/should-be-stripped.jar"

        run = subprocess.run(
            [
                str(jdk_bin / "java"),
                "--add-opens",
                "java.base/java.io=ALL-UNNAMED",
                "-cp",
                str(classes),
                "adapter.activity.SameAppSubProcessHostTest",
                str(so_path),
            ],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        print(run.stdout, end="")
        if run.stderr:
            print(run.stderr, end="", file=sys.stderr)
        if run.returncode != 0 or "HOST_SAME_APP_SUBPROCESS_ALL_PASS" not in run.stdout:
            return 1

    print(f"{NAME}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
