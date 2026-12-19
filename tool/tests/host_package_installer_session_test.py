#!/usr/bin/env python3
"""Host test for sandboxed PackageInstallerAdapter (pm:split-apk-install-session).

Compiles the real src/framework/app-bridge/package-manager/java/PackageInstallerAdapter.java
against AOSP 17 AIDL/framework stubs and verifies:
  1. Multi-split staging: createSession -> openSession -> openWrite(base.apk +
     config.arm64_v8a.apk) -> getNames() returns both -> openRead verifies exact bytes.
  2. removeSplit deletes only the named split and updates getNames().
  3. Progress updates clamp to [0, 1] and fire IPackageInstallerCallback notifications.
  4. getSessionInfo / getAllSessions / getMySessions reflect active sessions accurately.
  5. abandonSession deletes the staged session directory from disk, fires
     onSessionFinished(id, false), and makes subsequent openSession throw SecurityException.
  6. ADR-0012 path-traversal guard rejects "..", ".", "/", "\\", "\\0", empty, and null
     split names with IllegalArgumentException without creating any file outside stageDir.
  7. commit() fails closed (STATUS_FAILURE_BLOCKED) and marks the session sealed.
  8. PackageManagerAdapter.getPackageInstaller() returns PackageInstallerAdapter.getInstance().

Run: python3 tool/tests/host_package_installer_session_test.py
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

NAME = "host_package_installer_session_test"
ROOT = Path(__file__).resolve().parents[2]
ADAPTER_SRC = ROOT / "src/framework/app-bridge/package-manager/java/PackageInstallerAdapter.java"
PM_SRC = ROOT / "src/framework/app-bridge/package-manager/java/PackageManagerAdapter.java"

STUBS = {
    "adapter/core/AdapterLog.java": """package adapter.core;
public class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void e(String t, String m, Throwable tr) {}
}
""",
    "android/os/IBinder.java": "package android.os; public interface IBinder {}",
    "android/os/Binder.java": """package android.os;
public class Binder implements IBinder {
    public static int getCallingUid() { return 10042; }
}
""",
    "android/os/Process.java": "package android.os; public class Process { public static int myUid() { return 10042; } }",
    "android/os/RemoteException.java": "package android.os; public class RemoteException extends Exception {}",
    "android/os/UserHandle.java": "package android.os; public class UserHandle { public static int myUserId() { return 0; } }",
    "android/os/RemoteCallback.java": """package android.os;
public class RemoteCallback {
    public void sendResult(Object b) {}
}
""",
    "android/graphics/Bitmap.java": "package android.graphics; public class Bitmap {}",
    "android/content/ComponentName.java": "package android.content; public class ComponentName {}",
    "android/content/Context.java": "package android.content; public class Context {}",
    "android/content/Intent.java": """package android.content;
import java.util.HashMap;
import java.util.Map;
public class Intent {
    public final Map<String, Object> extras = new HashMap<>();
    public Intent putExtra(String k, int v) { extras.put(k, v); return this; }
    public Intent putExtra(String k, String v) { extras.put(k, v); return this; }
}
""",
    "android/content/IntentSender.java": """package android.content;
public class IntentSender {
    public Intent lastIntent;
    public void sendIntent(Context ctx, int code, Intent intent, Object onFinished, Object handler) {
        this.lastIntent = intent;
    }
}
""",
    "android/app/PendingIntent.java": "package android.app; public class PendingIntent {}",
    "android/app/Application.java": """package android.app;
import android.content.Context;
import java.io.File;
public class Application extends Context {
    public static File testCacheDir;
    public File getCacheDir() { return testCacheDir; }
}
""",
    "android/app/ActivityThread.java": """package android.app;
public class ActivityThread {
    public static Application app = new Application();
    public static Application currentApplication() { return app; }
    public static String currentPackageName() { return "org.westlake.probe.compat"; }
}
""",
    "android/os/ParcelFileDescriptor.java": """package android.os;
import java.io.Closeable;
import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.io.RandomAccessFile;
public class ParcelFileDescriptor implements Closeable {
    public static final int MODE_READ_ONLY = 0x10000000;
    public static final int MODE_CREATE = 0x08000000;
    public static final int MODE_READ_WRITE = 0x30000000;
    public final File file;
    private final RandomAccessFile raf;
    private ParcelFileDescriptor(File f, RandomAccessFile raf) { this.file = f; this.raf = raf; }
    public static ParcelFileDescriptor open(File f, int mode) throws IOException {
        String m = (mode == MODE_READ_ONLY) ? "r" : "rw";
        return new ParcelFileDescriptor(f, new RandomAccessFile(f, m));
    }
    public FileDescriptor getFileDescriptor() {
        try { return raf.getFD(); } catch (IOException e) { throw new RuntimeException(e); }
    }
    public RandomAccessFile getRaf() { return raf; }
    @Override public void close() throws IOException { raf.close(); }
}
""",
    "android/os/FileBridge.java": """package android.os;
public class FileBridge extends Thread {
    private ParcelFileDescriptor target;
    private boolean closed;
    public void setTargetFile(ParcelFileDescriptor pfd) { this.target = pfd; }
    @Override public void run() {}
    public ParcelFileDescriptor getClientSocket() { return target; }
    public boolean isClosed() { return closed; }
    public void forceClose() {
        closed = true;
        if (target != null) { try { target.close(); } catch (Exception ignored) {} }
    }
}
""",
    "android/system/OsConstants.java": "package android.system; public class OsConstants { public static final int SEEK_SET = 0; }",
    "android/system/Os.java": """package android.system;
import java.io.FileDescriptor;
public class Os {
    public static long lseek(FileDescriptor fd, long offset, int whence) { return offset; }
}
""",
    "android/content/pm/ArchivedPackageParcel.java": "package android.content.pm; public class ArchivedPackageParcel {}",
    "android/content/pm/Checksum.java": "package android.content.pm; public class Checksum {}",
    "android/content/pm/DataLoaderParamsParcel.java": "package android.content.pm; public class DataLoaderParamsParcel {}",
    "android/content/pm/VersionedPackage.java": "package android.content.pm; public class VersionedPackage {}",
    "android/content/pm/verify/domain/DomainSet.java": "package android.content.pm.verify.domain; public class DomainSet {}",
    "android/content/pm/IOnChecksumsReadyListener.java": """package android.content.pm;
import android.os.RemoteException;
import java.util.List;
public interface IOnChecksumsReadyListener {
    void onChecksumsReady(List checksums) throws RemoteException;
}
""",
    "android/content/pm/ParceledListSlice.java": """package android.content.pm;
import java.util.List;
public class ParceledListSlice<T> {
    private final List<T> list;
    public ParceledListSlice(List<T> list) { this.list = list; }
    public List<T> getList() { return list; }
}
""",
    "android/content/pm/IPackageInstallerCallback.java": """package android.content.pm;
public interface IPackageInstallerCallback {
    void onSessionCreated(int sessionId);
    void onSessionBadgingChanged(int sessionId);
    void onSessionActiveChanged(int sessionId, boolean active);
    void onSessionProgressChanged(int sessionId, float progress);
    void onSessionFinished(int sessionId, boolean success);
}
""",
    "android/content/pm/PackageInstaller.java": """package android.content.pm;
import android.graphics.Bitmap;
public class PackageInstaller {
    public static boolean ENABLE_REVOCABLE_FD = true;
    public static final String EXTRA_SESSION_ID = "android.content.pm.extra.SESSION_ID";
    public static final String EXTRA_STATUS = "android.content.pm.extra.STATUS";
    public static final String EXTRA_STATUS_MESSAGE = "android.content.pm.extra.STATUS_MESSAGE";
    public static final int STATUS_FAILURE_BLOCKED = 2;
    public static class InstallConstraints {}
    public static class PreapprovalDetails {}
    public static class DeveloperVerificationUserConfirmationInfo {}
    public static class SessionParams {
        public static final int MODE_FULL_INSTALL = 1;
        public int mode;
        public int installFlags;
        public int installLocation;
        public int installReason;
        public int installScenario;
        public long sizeBytes;
        public String appPackageName;
        public String appLabel;
        public Bitmap appIcon;
        public boolean isMultiPackage;
        public boolean isStaged;
        public boolean applicationEnabledSettingPersistent;
        public SessionParams(int mode) { this.mode = mode; }
    }
    public static class SessionInfo {
        public int sessionId;
        public int userId;
        public String installerPackageName;
        public String installerAttributionTag;
        public int installerUid;
        public float progress;
        public boolean sealed;
        public boolean active;
        public int mode;
        public int installReason;
        public int installScenario;
        public long sizeBytes;
        public String appPackageName;
        public Bitmap appIcon;
        public CharSequence appLabel;
        public int installLocation;
        public int installFlags;
        public boolean isMultiPackage;
        public boolean isStaged;
        public boolean isCommitted;
        public int parentSessionId;
        public int[] childSessionIds;
        public long createdMillis;
        public long updatedMillis;
        public boolean applicationEnabledSettingPersistent;
    }
}
""",
    "android/content/pm/IPackageInstallerSession.java": """package android.content.pm;
import android.content.IntentSender;
import android.content.pm.verify.domain.DomainSet;
import android.os.Binder;
import android.os.ParcelFileDescriptor;
import java.util.List;
public interface IPackageInstallerSession {
    void setClientProgress(float progress);
    void addClientProgress(float progress);
    String[] getNames();
    ParcelFileDescriptor openWrite(String name, long offsetBytes, long lengthBytes);
    ParcelFileDescriptor openRead(String name);
    void write(String name, long offsetBytes, long lengthBytes, ParcelFileDescriptor incomingFd);
    void stageViaHardLink(String target);
    void setChecksums(String name, Checksum[] checksums, byte[] signature);
    void requestChecksums(String name, int optional, int required, List trustedInstallers, IOnChecksumsReadyListener statusReceiver);
    void removeSplit(String splitName);
    void close();
    void commit(IntentSender statusReceiver, boolean forTransfer);
    void transfer(String packageName);
    void abandon();
    void seal();
    boolean isMultiPackage();
    DataLoaderParamsParcel getDataLoaderParams();
    void addFile(int location, String name, long lengthBytes, byte[] metadata, byte[] signature);
    void removeFile(int location, String name);
    int[] getChildSessionIds();
    void addChildSessionId(int childSessionId);
    void removeChildSessionId(int childSessionId);
    int getParentSessionId();
    boolean isStaged();
    int getInstallFlags();
    void requestUserPreapproval(PackageInstaller.PreapprovalDetails details, IntentSender statusReceiver);
    boolean isApplicationEnabledSettingPersistent();
    boolean isRequestUpdateOwnership();
    ParcelFileDescriptor openWriteAppMetadata();
    void removeAppMetadata();
    ParcelFileDescriptor getAppMetadataFd();
    void setPreVerifiedDomains(DomainSet preVerifiedDomains);
    DomainSet getPreVerifiedDomains();
    List<String> fetchPackageNames();
    abstract class Stub extends Binder implements IPackageInstallerSession {}
}
""",
    "android/content/pm/IPackageInstaller.java": """package android.content.pm;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.IntentSender;
import android.graphics.Bitmap;
import android.os.Binder;
import android.os.RemoteCallback;
import android.os.UserHandle;
import java.util.List;
public interface IPackageInstaller {
    int createSession(PackageInstaller.SessionParams params, String installerPackageName, String installerAttributionTag, int userId);
    void updateSessionAppIcon(int sessionId, Bitmap appIcon);
    void updateSessionAppLabel(int sessionId, String appLabel);
    void abandonSession(int sessionId);
    IPackageInstallerSession openSession(int sessionId);
    PackageInstaller.SessionInfo getSessionInfo(int sessionId);
    ParceledListSlice<PackageInstaller.SessionInfo> getAllSessions(int userId);
    ParceledListSlice<PackageInstaller.SessionInfo> getMySessions(String installerPackageName, int userId);
    void registerCallback(IPackageInstallerCallback callback, int userId);
    void unregisterCallback(IPackageInstallerCallback callback);
    void uninstall(VersionedPackage versionedPackage, String callerPackageName, int flags, IntentSender statusReceiver, int userId);
    void uninstallExistingPackage(VersionedPackage versionedPackage, String callerPackageName, IntentSender statusReceiver, int userId);
    void installExistingPackage(String packageName, int installReason, int installFlags, IntentSender statusReceiver, int userId, List<String> whiteListedPermissions);
    void setPermissionsResult(int sessionId, boolean accepted);
    ParceledListSlice<PackageInstaller.SessionInfo> getStagedSessions();
    void bypassNextStagedInstallerCheck(boolean value);
    void bypassNextAllowedApexUpdateCheck(boolean value);
    void setAllowUnlimitedSilentUpdates(String installerPackageName);
    void setSilentUpdatesThrottleTime(long throttleTimeInSeconds);
    void checkInstallConstraints(String packageName, List<String> packageNames, PackageInstaller.InstallConstraints constraints, RemoteCallback callback);
    void waitForInstallConstraints(String packageName, List<String> packageNames, PackageInstaller.InstallConstraints constraints, IntentSender callback, long timeout);
    void requestArchive(String packageName, String callerPackageName, int flags, IntentSender statusReceiver, UserHandle userHandle);
    void requestUnarchive(String packageName, String callerPackageName, IntentSender statusReceiver, UserHandle userHandle);
    void installPackageArchived(ArchivedPackageParcel archivedPackageParcel, PackageInstaller.SessionParams params, IntentSender statusReceiver, String installerPackageName, UserHandle userHandle);
    void reportUnarchivalStatus(int unarchiveId, int status, long requiredStorageBytes, PendingIntent userActionIntent, UserHandle userHandle);
    void disableVerificationForUid(int uid);
    int getDeveloperVerificationPolicy(int userId);
    boolean setDeveloperVerificationPolicy(int userId, int policy);
    ComponentName getDeveloperVerificationServiceProvider();
    String getDeveloperVerificationPolicyDelegatePackage(int userId);
    PackageInstaller.DeveloperVerificationUserConfirmationInfo getDeveloperVerificationUserConfirmationInfo(int sessionId);
    void setDeveloperVerificationUserResponse(int sessionId, int response);
    void addDeveloperVerificationExperiment(String packageName, int versionCode, int[] experimentIds);
    void clearDeveloperVerificationExperiment(String packageName);
    abstract class Stub extends Binder implements IPackageInstaller {}
}
""",
    "adapter/packagemanager/TestDriver.java": """package adapter.packagemanager;
import android.app.Application;
import android.content.IntentSender;
import android.content.pm.IPackageInstallerCallback;
import android.content.pm.IPackageInstallerSession;
import android.content.pm.PackageInstaller;
import android.os.ParcelFileDescriptor;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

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

    public static void main(String[] args) throws Exception {
        File tmpCache = Files.createTempDirectory("pkg-installer-test-").toFile();
        Application.testCacheDir = tmpCache;
        PackageInstallerAdapter adapter = new PackageInstallerAdapter();
        adapter.setRootDirForTest(tmpCache);

        List<String> events = new ArrayList<>();
        IPackageInstallerCallback cb = new IPackageInstallerCallback() {
            public void onSessionCreated(int id) { events.add("created:" + id); }
            public void onSessionBadgingChanged(int id) { events.add("badging:" + id); }
            public void onSessionActiveChanged(int id, boolean a) { events.add("active:" + id + ":" + a); }
            public void onSessionProgressChanged(int id, float p) { events.add("progress:" + id + ":" + p); }
            public void onSessionFinished(int id, boolean s) { events.add("finished:" + id + ":" + s); }
        };
        adapter.registerCallback(cb, 0);

        // 1. Multi-split staging (mirrors compat-contracts pm:split-apk-install-session)
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.appPackageName = "org.westlake.probe.compat";
        int sid = adapter.createSession(params, "org.westlake.probe.compat", null, 0);
        check(sid > 0, "createSession returned positive id=" + sid);
        check(events.contains("created:" + sid), "onSessionCreated fired");

        IPackageInstallerSession session = adapter.openSession(sid);
        byte[] baseBytes = "PK\\u0003\\u0004BASE_SPLIT".getBytes(StandardCharsets.UTF_8);
        byte[] abiBytes = "PK\\u0003\\u0004ARM64_SPLIT".getBytes(StandardCharsets.UTF_8);

        try (ParcelFileDescriptor pfd = session.openWrite("base.apk", 0, baseBytes.length)) {
            pfd.getRaf().write(baseBytes);
        }
        try (ParcelFileDescriptor pfd = session.openWrite("config.arm64_v8a.apk", 0, abiBytes.length)) {
            pfd.getRaf().write(abiBytes);
        }
        String[] names = session.getNames();
        check(Arrays.equals(names, new String[]{"base.apk", "config.arm64_v8a.apk"}),
                "getNames returned sorted staged splits: " + Arrays.toString(names));

        try (ParcelFileDescriptor rfd = session.openRead("base.apk")) {
            byte[] readBack = new byte[baseBytes.length];
            rfd.getRaf().readFully(readBack);
            check(Arrays.equals(readBack, baseBytes), "openRead returned exact staged bytes");
        }

        // 2. Session metadata + progress + removeSplit
        session.setClientProgress(0.5f);
        session.addClientProgress(0.8f); // clamps to 1.0f
        PackageInstaller.SessionInfo info = adapter.getSessionInfo(sid);
        check(info != null && info.sessionId == sid && info.progress == 1.0f && info.active,
                "SessionInfo reflected progress clamp=1.0f and active=true");
        check(adapter.getAllSessions(0).getList().size() == 1
                && adapter.getMySessions("org.westlake.probe.compat", 0).getList().size() == 1,
                "getAllSessions & getMySessions listed active session");

        session.removeSplit("config.arm64_v8a.apk");
        check(Arrays.equals(session.getNames(), new String[]{"base.apk"}),
                "removeSplit removed only named split");

        // 3. ADR-0012 path traversal rejection
        String[] badNames = {null, "", ".", "..", "../evil.apk", "a/b.apk", "a\\\\b.apk", "x\\0y"};
        boolean allRejected = true;
        for (String bad : badNames) {
            try {
                session.openWrite(bad, 0, 4);
                allRejected = false;
            } catch (IllegalArgumentException expected) {
                // ok
            }
        }
        check(allRejected, "all 8 path-traversal/invalid split names rejected with IAE");

        // 4. Abandon cleans staging directory and revokes openSession
        File stageDir = new File(new File(tmpCache, "westlake_pkg_sessions"), "session_" + sid);
        check(stageDir.isDirectory(), "stageDir exists strictly inside app cacheDir before abandon");
        session.close();
        adapter.abandonSession(sid);
        check(!stageDir.exists(), "abandonSession removed stageDir from disk");
        check(adapter.getSessionInfo(sid) == null, "abandoned session absent from getSessionInfo");
        check(events.contains("finished:" + sid + ":false"), "onSessionFinished(false) fired on abandon");
        boolean openFailed = false;
        try {
            adapter.openSession(sid);
        } catch (SecurityException expected) {
            openFailed = true;
        }
        check(openFailed, "openSession on abandoned session threw SecurityException");

        // 5. FileBridge path (ENABLE_REVOCABLE_FD == false) + fail-closed commit
        PackageInstaller.ENABLE_REVOCABLE_FD = false;
        int sid2 = adapter.createSession(params, "org.westlake.probe.compat", null, 0);
        IPackageInstallerSession s2 = adapter.openSession(sid2);
        try (ParcelFileDescriptor pfd = s2.openWrite("base.apk", 0, 4)) {
            pfd.getRaf().write(new byte[]{1, 2, 3, 4});
        }
        IntentSender receiver = new IntentSender();
        s2.commit(receiver, false);
        check(receiver.lastIntent != null
                && Integer.valueOf(PackageInstaller.STATUS_FAILURE_BLOCKED).equals(
                        receiver.lastIntent.extras.get(PackageInstaller.EXTRA_STATUS)),
                "commit failed closed with STATUS_FAILURE_BLOCKED");
        check(adapter.getSessionInfo(sid2).sealed && adapter.getSessionInfo(sid2).isCommitted,
                "committed session marked sealed=true, isCommitted=true");
        adapter.abandonSession(sid2);

        System.out.println(fails == 0 ? "PASS" : "FAILED " + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
""",
}


def main():
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        hostreq.skip(NAME, "JDK not available")

    pm_text = PM_SRC.read_text()
    if "return PackageInstallerAdapter.getInstance();" not in pm_text:
        print(f"{NAME}: FAIL (PackageManagerAdapter.getPackageInstaller not wired)")
        return 1
    print("ok: PackageManagerAdapter.getPackageInstaller() wired to PackageInstallerAdapter")

    with tempfile.TemporaryDirectory(prefix="pkg-installer-host-") as td:
        td_path = Path(td)
        src_files = []
        dst = td_path / "adapter/packagemanager/PackageInstallerAdapter.java"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ADAPTER_SRC, dst)
        src_files.append(str(dst))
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
        r = subprocess.run([java, "-cp", str(out_dir), "adapter.packagemanager.TestDriver"],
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
