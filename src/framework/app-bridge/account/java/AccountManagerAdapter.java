/*
 * AccountManagerAdapter.java
 *
 * IAccountManager adapter for the "account" service (Context.ACCOUNT_SERVICE).
 * AOSP serves it from AccountManagerService in system_server; here it is served
 * in the app process.
 *
 * Installed via OHServiceManager.lookupAdapter("account").  AOSP 17 creates
 * AccountManager from ServiceManager.getService (SystemServiceRegistry.java:406-413)
 * and the client has no null guard; while unrouted getSystemService returned null
 * and GitHub (Application.onCreate), Google Authenticator, YouTube Studio and
 * Truecaller died on it (getClass NPE).  R-ADP-054.
 *
 * Behaviour is AccountLogic's (AOSP 17 AccountManagerService for this app: its own
 * account store, its own authenticators); this class is the binder surface and the
 * Android side:
 *  - authenticators: AOSP's route -- queryIntentServices(ACTION_AUTHENTICATOR_INTENT,
 *    GET_META_DATA) in this package, ServiceInfo.loadXmlMetaData, the
 *    "account-authenticator" root and AccountAuthenticatorCache.parseServiceAttributes
 *    (RegisteredServicesCache.java:489-500, 709-746; AccountAuthenticatorCache.java:58-79);
 *  - sessions: the authenticator service bound in-process (Context.bindService), each
 *    Transport call made as the account service (AccountServiceCall: AOSP's caller is
 *    system_server, holding ACCOUNT_MANAGER), results through AccountLogic.Session;
 *  - threads: IAccountAuthenticator and IAccountManagerResponse are oneway, so a remote
 *    caller gets them on a binder thread after the call returns.  Authenticator calls
 *    run on CALLS (a pool, the binder pool's role: an authenticator may block on the
 *    network), responses to the app on RESPONSES (one ordered thread), never inside
 *    the app's binder call; an exception thrown by the callee is logged and dropped,
 *    as a oneway transaction drops it;
 *  - broadcasts: delivered to this process's registered receivers
 *    (ActivityManagerAdapter.deliverToOwnReceivers).
 * Evidence and scope: system-services bridge specification 2.1,
 * s1-account/ACCOUNT-AOSP17.md (per-method table).
 */
package adapter.account;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.accounts.AuthenticatorDescription;
import android.accounts.IAccountAuthenticator;
import android.accounts.IAccountAuthenticatorResponse;
import android.accounts.IAccountManager;
import android.accounts.IAccountManagerResponse;
import android.app.ActivityThread;
import android.content.ClipData;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentSender;
import android.content.ServiceConnection;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.pm.ServiceInfo;
import android.content.res.Resources;
import android.content.res.TypedArray;
import android.content.res.XmlResourceParser;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Parcelable;
import android.os.RemoteException;
import android.os.UserHandle;
import android.util.AttributeSet;
import android.util.Xml;

import adapter.activity.ActivityManagerAdapter;
import adapter.core.AccountServiceCall;
import adapter.core.AdapterLog;

import org.xmlpull.v1.XmlPullParser;

import java.io.File;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public final class AccountManagerAdapter extends IAccountManager.Stub {

    private static final String TAG = "OH_AccountAdapter";
    /** AMS TIMEOUT_DELAY_MS (AccountManagerService.java:207): 15 minutes. */
    private static final long TIMEOUT_DELAY_MS = 1000 * 60 * 15;

    private static volatile AccountManagerAdapter sInstance;

    /** OHServiceManager.getAdapterBinder() entry contract. */
    public static AccountManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (AccountManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new AccountManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    private static final AtomicInteger sThreadId = new AtomicInteger();
    /** The binder pool's role for oneway calls into the authenticator. */
    private static final ExecutorService CALLS = Executors.newCachedThreadPool(r -> {
        Thread t = new Thread(r, "OH_AccountCalls-" + sThreadId.incrementAndGet());
        t.setDaemon(true);
        return t;
    });
    /** AccountStoreFile's platform calls: rename(2) and the directory fsync through android.system.Os. */
    private static final AccountStoreFile.Ops STORE_OPS = new AccountStoreFile.Ops() {
        @Override
        public void rename(String from, String to) throws IOException {
            try {
                android.system.Os.rename(from, to);
            } catch (android.system.ErrnoException e) {
                throw e.rethrowAsIOException();
            }
        }

        @Override
        public void fsyncDir(File dir) throws IOException {
            java.io.FileDescriptor fd = null;
            try {
                fd = android.system.Os.open(dir.getPath(), android.system.OsConstants.O_RDONLY, 0);
                android.system.Os.fsync(fd);
            } catch (android.system.ErrnoException e) {
                throw e.rethrowAsIOException();
            } finally {
                if (fd != null) {
                    try {
                        android.system.Os.close(fd);
                    } catch (android.system.ErrnoException ignored) {
                        // closing a read-only dir fd
                    }
                }
            }
        }

        @Override
        public AccountStoreFile.TempWriter openTemp0600(File tmp) throws IOException {
            java.io.FileDescriptor fd = null;
            boolean created = false;
            boolean handedOff = false;
            try {
                // O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW 0600: brand-new exclusive staging inode that
                // stays open through atomic rename so post-rename verification reads back via pread(ownedFd)
                // + lstat(target) + fstat(ownedFd) without EVER calling open(target) on oh_accounts.db
                // (cannot block on a FIFO and cannot open/close a hardlink to oh_accounts.lock).
                fd = android.system.Os.open(tmp.getPath(),
                        android.system.OsConstants.O_RDWR
                                | android.system.OsConstants.O_CREAT
                                | android.system.OsConstants.O_EXCL
                                | android.system.OsConstants.O_NOFOLLOW,
                        0600);
                created = true;
                android.system.Os.fchmod(fd, 0600);
                android.system.StructStat fst = android.system.Os.fstat(fd);
                final long dev = fst.st_dev;
                final long ino = fst.st_ino;
                final java.io.FileDescriptor ownedFd = fd;
                final java.io.FileOutputStream fos = new java.io.FileOutputStream(ownedFd);
                // On AOSP 17, FileOutputStream(FileDescriptor) is non-owning (fos.close() does NOT
                // close the OS fd), so TempWriter.close() must explicitly close ownedFd too.
                AccountStoreFile.TempWriter writer = new AccountStoreFile.TempWriter() {
                    private boolean closed;

                    @Override
                    public void writeAndSync(byte[] data) throws IOException {
                        fos.write(data);
                        fos.getFD().sync();
                    }

                    @Override
                    public long dev() {
                        return dev;
                    }

                    @Override
                    public long ino() {
                        return ino;
                    }

                    @Override
                    public boolean verifyCommitted0600(File target, byte[] expectedData) throws IOException {
                        try {
                            android.system.StructStat lst = android.system.Os.lstat(target.getPath());
                            if (!android.system.OsConstants.S_ISREG(lst.st_mode) || lst.st_nlink != 1L) return false;
                            if ((lst.st_mode & 0777) != 0600) return false;
                            if (ino >= 0 && (lst.st_dev != dev || lst.st_ino != ino)) return false;
                            android.system.StructStat st = android.system.Os.fstat(ownedFd);
                            if (!android.system.OsConstants.S_ISREG(st.st_mode) || st.st_nlink != 1L) return false;
                            if ((st.st_mode & 0777) != 0600) return false;
                            if (ino >= 0 && (st.st_dev != dev || st.st_ino != ino)) return false;
                            if (expectedData != null) {
                                if (st.st_size != expectedData.length) return false;
                                byte[] actual = new byte[expectedData.length];
                                int off = 0;
                                while (off < actual.length) {
                                    int n = android.system.Os.pread(ownedFd, actual, off, actual.length - off, off);
                                    if (n <= 0) return false;
                                    off += n;
                                }
                                if (!java.util.Arrays.equals(actual, expectedData)) return false;
                            }
                            return true;
                        } catch (android.system.ErrnoException e) {
                            throw e.rethrowAsIOException();
                        }
                    }

                    @Override
                    public void close() throws IOException {
                        if (closed) return;
                        closed = true;
                        IOException first = null;
                        try {
                            fos.close();
                        } catch (IOException e) {
                            first = e;
                        }
                        try {
                            android.system.Os.close(ownedFd);
                        } catch (android.system.ErrnoException e) {
                            if (first == null) first = new IOException(e.getMessage(), e);
                        }
                        if (first != null) throw first;
                    }
                };
                handedOff = true;
                return writer;
            } catch (android.system.ErrnoException e) {
                throw e.rethrowAsIOException();
            } finally {
                if (!handedOff) {
                    if (fd != null) {
                        try {
                            android.system.Os.close(fd);
                        } catch (android.system.ErrnoException ignored) {
                            // closing a temp fd that failed before hand-off
                        }
                    }
                    if (created) {
                        try {
                            android.system.Os.unlink(tmp.getPath());
                        } catch (android.system.ErrnoException ignored) {
                            // best-effort cleanup of half-created temp
                        }
                    }
                }
            }
        }

        @Override
        public void tightenExisting0600(File file) throws IOException {
            java.io.FileDescriptor fd = null;
            try {
                android.system.StructStat st = android.system.Os.lstat(file.getPath());
                if (!android.system.OsConstants.S_ISREG(st.st_mode) || st.st_nlink != 1L) return;
                if ((st.st_mode & 0777) == 0600) return;
                fd = android.system.Os.open(file.getPath(),
                        android.system.OsConstants.O_RDONLY
                                | android.system.OsConstants.O_NOFOLLOW
                                | android.system.OsConstants.O_NONBLOCK,
                        0);
                android.system.StructStat fst = android.system.Os.fstat(fd);
                if (android.system.OsConstants.S_ISREG(fst.st_mode)
                        && fst.st_nlink == 1L
                        && (fst.st_mode & 0777) != 0600) {
                    android.system.Os.fchmod(fd, 0600);
                }
            } catch (android.system.ErrnoException e) {
                throw e.rethrowAsIOException();
            } finally {
                if (fd != null) {
                    try {
                        android.system.Os.close(fd);
                    } catch (android.system.ErrnoException ignored) {
                        // closing a read-only fd after fchmod
                    }
                }
            }
        }

        @Override
        public void prepareLock0600(File lockFile) throws IOException {
            java.io.FileDescriptor fd = null;
            try {
                fd = android.system.Os.open(lockFile.getPath(),
                        android.system.OsConstants.O_WRONLY
                                | android.system.OsConstants.O_CREAT
                                | android.system.OsConstants.O_EXCL
                                | android.system.OsConstants.O_NOFOLLOW,
                        0600);
                android.system.Os.fchmod(fd, 0600);
                return;
            } catch (android.system.ErrnoException e) {
                if (e.errno != android.system.OsConstants.EEXIST) {
                    throw e.rethrowAsIOException();
                }
            } finally {
                if (fd != null) {
                    try {
                        android.system.Os.close(fd);
                    } catch (android.system.ErrnoException ignored) {
                        // closing lock creation fd before lockStore opens its own channel
                    }
                }
            }
            tightenExisting0600(lockFile);
        }

        @Override
        public byte[] readPriorSnapshotIfSafe(File file, long lockDev, long lockIno,
                java.util.List<AutoCloseable> deferredLockAliasCloses) throws IOException {
            java.io.FileDescriptor fd = null;
            boolean deferred = false;
            try {
                fd = android.system.Os.open(file.getPath(),
                        android.system.OsConstants.O_RDONLY
                                | android.system.OsConstants.O_NOFOLLOW
                                | android.system.OsConstants.O_NONBLOCK,
                        0);
                android.system.StructStat st = android.system.Os.fstat(fd);
                if (lockIno >= 0 && st.st_ino >= 0 && st.st_dev == lockDev && st.st_ino == lockIno) {
                    if (deferredLockAliasCloses != null) {
                        final java.io.FileDescriptor aliasFd = fd;
                        deferredLockAliasCloses.add(() -> {
                            try {
                                android.system.Os.close(aliasFd);
                            } catch (android.system.ErrnoException ignored) {
                            }
                        });
                        deferred = true;
                    }
                    return null;
                }
                if (!android.system.OsConstants.S_ISREG(st.st_mode) || st.st_nlink != 1L) {
                    return null;
                }
                if (st.st_size < 0 || st.st_size > 16 * 1024 * 1024) {
                    return null;
                }
                byte[] buf = new byte[(int) st.st_size];
                int off = 0;
                while (off < buf.length) {
                    int n = android.system.Os.pread(fd, buf, off, buf.length - off, off);
                    if (n <= 0) break;
                    off += n;
                }
                return off == buf.length ? buf : java.util.Arrays.copyOf(buf, off);
            } catch (android.system.ErrnoException e) {
                return null;
            } finally {
                if (fd != null && !deferred) {
                    try {
                        android.system.Os.close(fd);
                    } catch (android.system.ErrnoException ignored) {
                    }
                }
            }
        }

        @Override
        public void warn(String message) {
            AdapterLog.w(TAG, message);
        }

        @Override
        public void error(String message) {
            AdapterLog.e(TAG, message);
        }
    };

    /** Oneway IAccountManagerResponse deliveries to the app, in order. */
    private static final ExecutorService RESPONSES = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "OH_AccountResponses");
        t.setDaemon(true);
        return t;
    });
    private static final ScheduledExecutorService TIMEOUTS = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "OH_AccountTimeouts");
        t.setDaemon(true);
        return t;
    });

    private final AndroidHost mHost = new AndroidHost();
    private final AccountLogic mLogic = new AccountLogic(mHost);
    private final adapter.activity.D2HandleTransport<IBinder> mTransportOverride;

    /**
     * M4-04 B1 per-request authenticated D2 peer identity bound on the D2 socket worker thread.
     * AndroidHost.callingUid()/callingPid()/callerHasPermission() consult this first and NEVER
     * fall back to Binder.getCallingUid() (which returns the owner's own UID on socket threads).
     */
    static final class PeerCallContext {
        final int uid;
        final int pid;
        final int userId;
        final String verifiedPkg;
        final adapter.packagemanager.BmsInstallationIdentity identity;

        PeerCallContext(int uid, int pid, int userId, String verifiedPkg,
                adapter.packagemanager.BmsInstallationIdentity identity) {
            this.uid = uid;
            this.pid = pid;
            this.userId = userId;
            this.verifiedPkg = verifiedPkg;
            this.identity = identity;
        }
    }

    private static final ThreadLocal<PeerCallContext> PEER_CALL = new ThreadLocal<>();
    private static final Map<AccountLogic.Session, PeerCallContext> SESSION_PEERS =
            Collections.synchronizedMap(new java.util.WeakHashMap<>());

    static final class ClientBindingEntry {
        final String bindingKey;
        final String packageName;
        final String processName;
        final adapter.packagemanager.BmsInstallationIdentity identity;
        final adapter.activity.D2HandleTransport.Binding<IBinder> binding;
        /** Set true as soon as this binding is removed for close (guarded on transition by mD2BindingsLock). */
        final AtomicBoolean closing = new AtomicBoolean(false);

        ClientBindingEntry(String bindingKey,
                String packageName,
                String processName,
                adapter.packagemanager.BmsInstallationIdentity identity,
                adapter.activity.D2HandleTransport.Binding<IBinder> binding) {
            this.bindingKey = bindingKey;
            this.packageName = packageName;
            this.processName = processName;
            this.identity = identity;
            this.binding = binding;
        }
    }

    static volatile long sRemoteWatchdogIntervalMs = 250L;
    static volatile long sRemoteResponseTimeoutNs = TimeUnit.MINUTES.toNanos(15);

    private final AtomicBoolean mD2Publishing = new AtomicBoolean();
    private volatile adapter.activity.D2HandleTransport.Registration mD2AccountReg;
    private volatile Object mD2AccountListenerIdentity;
    volatile java.util.function.BooleanSupplier mListenerLiveProbeForTest;
    private final Object mD2BindingsLock = new Object();
    private final Map<String, ClientBindingEntry> mD2ClientBindings = new HashMap<>();
    private final List<adapter.activity.D2HandleTransport.Binding<IBinder>> mD2PendingCloses =
            new ArrayList<>();
    private final List<adapter.activity.D2HandleTransport.Registration> mD2PendingRegCloses =
            new ArrayList<>();
    private final java.util.LinkedHashMap<String, AccountLogic.Authenticator> mRemoteSessionOwners =
            new java.util.LinkedHashMap<String, AccountLogic.Authenticator>(256, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<String, AccountLogic.Authenticator> eldest) {
                    return size() > 256;
                }
            };

    private AccountManagerAdapter() {
        this(null);
    }

    AccountManagerAdapter(adapter.activity.D2HandleTransport<IBinder> transportOverride) {
        this.mTransportOverride = transportOverride;
    }

    AccountLogic logicForTest() {
        return mLogic;
    }

    static AccountStoreFile.Ops storeOpsForTest() {
        return STORE_OPS;
    }

    int pendingCloseCountForTest() {
        synchronized (mD2BindingsLock) {
            return mD2PendingCloses.size();
        }
    }

    int pendingRegCloseCountForTest() {
        synchronized (mD2BindingsLock) {
            return mD2PendingRegCloses.size();
        }
    }

    int cachedBindingCountForTest() {
        synchronized (mD2BindingsLock) {
            return mD2ClientBindings.size();
        }
    }

    private adapter.activity.D2HandleTransport<IBinder> transport() {
        return mTransportOverride != null ? mTransportOverride : adapter.activity.D2AndroidHandleTransport.get();
    }

    private void enqueuePendingRegClose(adapter.activity.D2HandleTransport.Registration reg) {
        if (reg == null) return;
        synchronized (mD2BindingsLock) {
            mD2PendingRegCloses.add(reg);
        }
    }

    private void closeRegSafely(adapter.activity.D2HandleTransport.Registration reg) {
        if (reg == null) return;
        try {
            reg.close();
        } catch (RuntimeException e) {
            enqueuePendingRegClose(reg);
        } catch (Error e) {
            enqueuePendingRegClose(reg);
            throw e;
        }
    }

    private void drainPendingRegCloses() {
        List<adapter.activity.D2HandleTransport.Registration> pending;
        synchronized (mD2BindingsLock) {
            if (mD2PendingRegCloses.isEmpty()) return;
            pending = new ArrayList<>(mD2PendingRegCloses);
            mD2PendingRegCloses.clear();
        }
        int i = 0;
        try {
            for (; i < pending.size(); i++) {
                closeRegSafely(pending.get(i));
            }
        } finally {
            if (i + 1 < pending.size()) {
                synchronized (mD2BindingsLock) {
                    for (int j = i + 1; j < pending.size(); j++) {
                        adapter.activity.D2HandleTransport.Registration rem = pending.get(j);
                        if (rem != null) mD2PendingRegCloses.add(rem);
                    }
                }
            }
        }
    }

    private static String processNameOf(AccountLogic.Authenticator auth) {
        if (auth == null) return null;
        String declared = null;
        if (auth.info instanceof Info) {
            declared = ((Info) auth.info).processName;
        }
        if (declared == null || declared.isEmpty()) {
            declared = auth.packageName;
        }
        return adapter.activity.D2ServiceRouter.hostProcess(
                adapter.core.GmsD2Feature.enabled(), auth.packageName, declared);
    }

    private static String bindingKeyOf(String packageName, String processName) {
        return packageName + "\u0000" + (processName == null || processName.isEmpty() ? packageName : processName);
    }

    private boolean isAccountPublicationLive() {
        if (mD2AccountReg == null) return false;
        if (mTransportOverride == null) {
            return adapter.activity.D2RemoteServiceBindings.isCurrentListener(mD2AccountListenerIdentity);
        }
        java.util.function.BooleanSupplier probe = mListenerLiveProbeForTest;
        return probe == null || probe.getAsBoolean();
    }

    /** Publish D2 Kind.ACCOUNT endpoint if this process owns any local authenticator (e.g. GMS). */
    public void publishD2AccountEndpointIfOwner() {
        drainPendingRegCloses();
        if (!adapter.core.GmsD2Feature.enabled()) return;
        if (isAccountPublicationLive()) return;
        Context ctx = context();
        if (ctx == null) return;
        String ownPkg = ctx.getPackageName();
        String proc = ActivityThread.currentProcessName();
        if (ownPkg == null || ownPkg.isEmpty() || proc == null || proc.isEmpty()) return;
        int ownUid = android.os.Process.myUid();
        boolean ownsAny = false;
        for (AccountLogic.Authenticator a : ownAuthenticatorsForPublish()) {
            if (a.uid == ownUid && ownPkg.equals(a.packageName) && proc.equals(processNameOf(a))) {
                ownsAny = true;
                break;
            }
        }
        if (!ownsAny) return;
        if (!mD2Publishing.compareAndSet(false, true)) return;
        try {
            if (isAccountPublicationLive()) return;
            adapter.activity.D2HandleTransport.Registration stale = mD2AccountReg;
            if (stale != null) {
                mD2AccountReg = null;
                mD2AccountListenerIdentity = null;
                closeRegSafely(stale);
            }
            String key = "account:" + ownPkg;
            adapter.activity.D2ServiceRouter.Target target = new adapter.activity.D2ServiceRouter.Target(
                    new adapter.activity.D2ServiceRouter.App(ownPkg, ownUid), key, proc, true, null);
            adapter.activity.D2HandleTransport.EndpointFactory<IBinder> factory =
                    (resolvedCaller, peer, action) -> {
                        if (!adapter.core.GmsD2Feature.enabled()) {
                            throw new SecurityException("D2 account bridge disabled");
                        }
                        if (resolvedCaller == null || peer == null || resolvedCaller.uid != peer.uid) {
                            throw new SecurityException("D2 account caller UID mismatch");
                        }
                        int peerUser = UserHandle.getUserId(peer.uid);
                        if (peerUser != UserHandle.myUserId()) {
                            throw new SecurityException("Cross-user D2 account access denied");
                        }
                        String vPkg = resolvedCaller.packageName;
                        if (vPkg == null || vPkg.isEmpty()) {
                            throw new SecurityException("D2 account caller package unverified");
                        }
                        adapter.packagemanager.BmsInstallationIdentity bmsId = mHost.installedIdentity(peer.uid, vPkg);
                        if (bmsId == null || bmsId.uid != peer.uid || !vPkg.equals(bmsId.packageName)) {
                            throw new SecurityException("D2 account caller BMS identity unverified");
                        }
                        if (!adapter.core.GmsD2Feature.enabled()) {
                            throw new SecurityException("D2 account bridge disabled");
                        }
                        PeerCallContext pCtx = new PeerCallContext(peer.uid, peer.pid, peerUser, vPkg, bmsId);
                        final D2AccountEndpoint stub = new D2AccountEndpoint(pCtx);
                        return new adapter.activity.D2HandleTransport.Endpoint<IBinder>() {
                            @Override public IBinder handle() { return stub; }
                            @Override public void close() {}
                        };
                    };
            Object listenerId = null;
            adapter.activity.D2HandleTransport.Registration reg;
            if (mTransportOverride == null) {
                listenerId = adapter.activity.D2RemoteServiceBindings.startAndGetListenerIdentity(
                        ActivityThread.currentApplication(), proc);
                if (listenerId == null) {
                    AdapterLog.w(TAG, "[account] D2 listener unavailable for " + proc);
                    return;
                }
                reg = adapter.activity.D2AndroidHandleTransport.register(
                        transport(), adapter.activity.D2HandleTransport.Kind.ACCOUNT, target, factory, listenerId);
            } else {
                reg = transport().register(
                        adapter.activity.D2HandleTransport.Kind.ACCOUNT, target, factory);
            }
            if (!adapter.core.GmsD2Feature.enabled()
                    || (mTransportOverride == null
                            && !adapter.activity.D2RemoteServiceBindings.isCurrentListener(listenerId))) {
                closeRegSafely(reg);
                return;
            }
            mD2AccountListenerIdentity = listenerId;
            mD2AccountReg = reg;
            AdapterLog.i(TAG, "[account] D2 ACCOUNT endpoint published key=" + key + " uid=" + ownUid);
        } catch (IOException | RuntimeException e) {
            AdapterLog.w(TAG, "[account] failed to publish D2 ACCOUNT endpoint: " + e);
        } finally {
            mD2Publishing.set(false);
        }
    }

    private List<AccountLogic.Authenticator> ownAuthenticatorsForPublish() {
        return mHost.ownAuthenticators();
    }

    private void ensurePublishedIfOwner() {
        if (!isAccountPublicationLive() && adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() == null) {
            publishD2AccountEndpointIfOwner();
        }
    }

    private AccountLogic.Authenticator remoteOwnerForType(String accountType) {
        if (!adapter.core.GmsD2Feature.enabled()) {
            closeAllClientBindings();
            return null;
        }
        ensurePublishedIfOwner();
        if (PEER_CALL.get() != null || accountType == null) return null;
        AccountLogic.Authenticator auth = mLogic.authenticatorFor(accountType);
        if (auth == null || mHost.isLocalAuthenticatorOwner(auth)) return null;
        return auth;
    }

    private List<AccountLogic.Authenticator> discoverAuthenticatorsForRemoteRouting() {
        return discoverAuthenticatorsForRemoteRouting(null);
    }

    private List<AccountLogic.Authenticator> discoverAuthenticatorsForRemoteRouting(
            List<AccountLogic.Authenticator> preDiscovered) {
        if (!adapter.core.GmsD2Feature.enabled()) {
            closeAllClientBindings();
            return Collections.emptyList();
        }
        ensurePublishedIfOwner();
        if (PEER_CALL.get() != null) return Collections.emptyList();
        return preDiscovered != null ? preDiscovered : mHost.authenticators();
    }

    private List<AccountLogic.Authenticator> remoteOwnersFrom(List<AccountLogic.Authenticator> all) {
        List<AccountLogic.Authenticator> out = new ArrayList<>();
        java.util.Set<String> seenKeys = new java.util.HashSet<>();
        for (AccountLogic.Authenticator a : all) {
            if (!mHost.isLocalAuthenticatorOwner(a) && a.packageName != null
                    && seenKeys.add(bindingKeyOf(a.packageName, processNameOf(a)))) {
                out.add(a);
            }
        }
        return out;
    }

    private List<AccountLogic.Authenticator> remoteOwners() {
        return remoteOwnersFrom(discoverAuthenticatorsForRemoteRouting());
    }

    private java.util.Set<String> remoteManagedTypesFrom(List<AccountLogic.Authenticator> all) {
        if (!adapter.core.GmsD2Feature.enabled() || PEER_CALL.get() != null) return Collections.emptySet();
        java.util.Set<String> types = new java.util.HashSet<>();
        for (AccountLogic.Authenticator a : all) {
            if (!mHost.isLocalAuthenticatorOwner(a) && a.type != null) types.add(a.type);
        }
        return types;
    }

    private java.util.Set<String> typesOwnedByFrom(AccountLogic.Authenticator owner,
            List<AccountLogic.Authenticator> all) {
        java.util.Set<String> types = new java.util.HashSet<>();
        if (owner == null || owner.packageName == null) return types;
        String ownerProc = processNameOf(owner);
        for (AccountLogic.Authenticator a : all) {
            if (a.uid == owner.uid
                    && owner.packageName.equals(a.packageName)
                    && java.util.Objects.equals(ownerProc, processNameOf(a))
                    && a.type != null) {
                types.add(a.type);
            }
        }
        return types;
    }

    private void enqueuePendingClose(adapter.activity.D2HandleTransport.Binding<IBinder> binding) {
        if (binding == null) return;
        synchronized (mD2BindingsLock) {
            mD2PendingCloses.add(binding);
        }
    }

    private void closeBindingSafely(adapter.activity.D2HandleTransport.Binding<IBinder> binding) {
        if (binding == null) return;
        try {
            binding.close();
        } catch (RuntimeException e) {
            enqueuePendingClose(binding);
        } catch (Error e) {
            enqueuePendingClose(binding);
            throw e;
        }
    }

    private void drainPendingCloses() {
        List<adapter.activity.D2HandleTransport.Binding<IBinder>> pending;
        synchronized (mD2BindingsLock) {
            if (mD2PendingCloses.isEmpty()) return;
            pending = new ArrayList<>(mD2PendingCloses);
            mD2PendingCloses.clear();
        }
        closeAllSafely(pending);
    }

    private void closeAllClientBindings() {
        List<adapter.activity.D2HandleTransport.Binding<IBinder>> toClose;
        synchronized (mD2BindingsLock) {
            if (mD2ClientBindings.isEmpty() && mD2PendingCloses.isEmpty()) return;
            toClose = new ArrayList<>(mD2ClientBindings.size() + mD2PendingCloses.size());
            for (ClientBindingEntry entry : mD2ClientBindings.values()) {
                entry.closing.set(true);
                toClose.add(entry.binding);
            }
            mD2ClientBindings.clear();
            toClose.addAll(mD2PendingCloses);
            mD2PendingCloses.clear();
        }
        closeAllSafely(toClose);
    }

    private void closeAllSafely(List<adapter.activity.D2HandleTransport.Binding<IBinder>> bindings) {
        Error firstError = null;
        for (int i = 0; i < bindings.size(); i++) {
            try {
                closeBindingSafely(bindings.get(i));
            } catch (Error e) {
                if (firstError == null) {
                    firstError = e;
                } else if (firstError != e) {
                    firstError.addSuppressed(e);
                }
            }
        }
        if (firstError != null) {
            throw firstError;
        }
    }

    private static boolean isNewerIdentity(adapter.packagemanager.BmsInstallationIdentity candidate,
            adapter.packagemanager.BmsInstallationIdentity existing) {
        if (candidate.updateTime != existing.updateTime) {
            return candidate.updateTime > existing.updateTime;
        }
        return candidate.installTime > existing.installTime;
    }

    private ClientBindingEntry openRemoteEntry(AccountLogic.Authenticator owner) {
        try {
            drainPendingCloses();
        } catch (Error e) {
            try {
                if (!adapter.core.GmsD2Feature.enabled()) {
                    closeAllClientBindings();
                }
            } catch (Error e2) {
                if (e != e2) e.addSuppressed(e2);
            }
            throw e;
        }
        if (!adapter.core.GmsD2Feature.enabled()) {
            closeAllClientBindings();
            return null;
        }
        if (owner == null || owner.packageName == null) return null;
        Context ctx = context();
        if (ctx == null) return null;
        String ownPkg = ctx.getPackageName();
        if (ownPkg == null || ownPkg.isEmpty()) return null;
        String targetProc = processNameOf(owner);
        if (targetProc == null || targetProc.isEmpty()) targetProc = owner.packageName;
        String bindingKey = bindingKeyOf(owner.packageName, targetProc);
        adapter.packagemanager.BmsInstallationIdentity ownerId;
        try {
            ownerId = mHost.installedIdentity(owner.uid, owner.packageName);
        } catch (Error e) {
            try {
                if (!adapter.core.GmsD2Feature.enabled()) {
                    closeAllClientBindings();
                }
            } catch (Error e2) {
                if (e != e2) e.addSuppressed(e2);
            }
            throw e;
        }
        if (ownerId == null || ownerId.uid != owner.uid) {
            if (!adapter.core.GmsD2Feature.enabled()) closeAllClientBindings();
            return null;
        }

        // Fast path: inspect map under lock, probe isAlive/handle outside lock.
        ClientBindingEntry existing;
        synchronized (mD2BindingsLock) {
            existing = mD2ClientBindings.get(bindingKey);
        }
        if (existing != null) {
            try {
                if (ownerId.equals(existing.identity)) {
                    IBinder handle = null;
                    boolean alive = false;
                    try {
                        alive = existing.binding.isAlive();
                        if (alive) handle = existing.binding.handle();
                    } catch (RuntimeException ignored) {
                        alive = false;
                    }
                    if (alive && handle != null
                            && adapter.core.GmsD2Feature.enabled()
                            && ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))
                            && adapter.core.GmsD2Feature.enabled()) {
                        return existing;
                    }
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                        return null;
                    }
                    try {
                        dropRemoteBinding(existing);
                    } finally {
                        if (!adapter.core.GmsD2Feature.enabled()) {
                            closeAllClientBindings();
                        }
                    }
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                        return null;
                    }
                } else {
                    adapter.packagemanager.BmsInstallationIdentity latest =
                            mHost.installedIdentity(owner.uid, owner.packageName);
                    if (latest == null || existing.identity.equals(latest) || !ownerId.equals(latest)) {
                        // Existing cached entry is still current (or ownerId already stale vs latest): refuse stale open.
                        if (!adapter.core.GmsD2Feature.enabled()) closeAllClientBindings();
                        return null;
                    }
                    // Both BMS reads agree on ownerId and disagree with existing: evict stale entry before opening.
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                        return null;
                    }
                    try {
                        dropRemoteBinding(existing);
                    } finally {
                        if (!adapter.core.GmsD2Feature.enabled()) {
                            closeAllClientBindings();
                        }
                    }
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                        return null;
                    }
                }
            } catch (Error e) {
                try {
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                    }
                } catch (Error e2) {
                    if (e != e2) e.addSuppressed(e2);
                }
                throw e;
            }
        }

        // Cold open strictly outside mD2BindingsLock.
        String epKey = "account:" + owner.packageName;
        adapter.activity.D2ServiceRouter.App caller =
                new adapter.activity.D2ServiceRouter.App(ownPkg, android.os.Process.myUid());
        adapter.activity.D2ServiceRouter.Target target = new adapter.activity.D2ServiceRouter.Target(
                new adapter.activity.D2ServiceRouter.App(owner.packageName, owner.uid),
                epKey, targetProc, true, null);
        adapter.activity.D2HandleTransport.Binding<IBinder> opened;
        try {
            opened = transport().open(caller, adapter.activity.D2HandleTransport.Kind.ACCOUNT, target, epKey);
        } catch (IOException | RuntimeException e) {
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
            }
            AdapterLog.w(TAG, "[account] D2 ACCOUNT open(" + owner.packageName + ") unavailable: " + e);
            return null;
        } catch (Error e) {
            try {
                if (!adapter.core.GmsD2Feature.enabled()) {
                    closeAllClientBindings();
                }
            } catch (Error e2) {
                if (e != e2) e.addSuppressed(e2);
            }
            throw e;
        }
        if (opened == null) {
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
            }
            return null;
        }

        // Ensure opened is NEVER orphaned even if probing, identity recheck, or allocation throws Error.
        boolean transferred = false;
        ClientBindingEntry winner = null;
        adapter.activity.D2HandleTransport.Binding<IBinder> toClose = null;
        try {
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
                return null;
            }
            IBinder openedHandle = null;
            boolean openedAlive = false;
            try {
                openedAlive = opened.isAlive();
                if (openedAlive) openedHandle = opened.handle();
            } catch (RuntimeException ignored) {
                openedAlive = false;
            }
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
                return null;
            }
            if (!openedAlive || openedHandle == null
                    || !ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {
                if (!adapter.core.GmsD2Feature.enabled()) {
                    closeAllClientBindings();
                }
                return null;
            }

            ClientBindingEntry candidate =
                    new ClientBindingEntry(bindingKey, owner.packageName, targetProc, ownerId, opened);
            synchronized (mD2BindingsLock) {
                ClientBindingEntry current = mD2ClientBindings.get(bindingKey);
                if (current == null) {
                    mD2ClientBindings.put(bindingKey, candidate);
                    winner = candidate;
                    transferred = true;
                } else if (ownerId.equals(current.identity)) {
                    winner = current;
                    toClose = opened;
                    transferred = true;
                } else if (isNewerIdentity(ownerId, current.identity)) {
                    mD2ClientBindings.put(bindingKey, candidate);
                    current.closing.set(true);
                    winner = candidate;
                    toClose = current.binding;
                    transferred = true;
                } else {
                    // Racing open with equal or older timestamps MUST NOT evict an already-published binding.
                    toClose = opened;
                    transferred = true;
                    winner = null;
                }
            }
            if (toClose != null) {
                adapter.activity.D2HandleTransport.Binding<IBinder> c = toClose;
                toClose = null;
                try {
                    closeBindingSafely(c);
                } finally {
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                    }
                }
            }
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
                return null;
            }
            if (winner != null && !ownerId.equals(mHost.installedIdentity(owner.uid, owner.packageName))) {
                try {
                    dropRemoteBinding(winner);
                } finally {
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                    }
                }
                return null;
            }
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
                return null;
            }
            if (winner == null) return null;
            IBinder winnerHandle = null;
            try {
                if (winner.binding.isAlive()) winnerHandle = winner.binding.handle();
            } catch (RuntimeException ignored) {
            }
            if (winnerHandle == null) {
                try {
                    dropRemoteBinding(winner);
                } finally {
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        closeAllClientBindings();
                    }
                }
                return null;
            }
            if (!adapter.core.GmsD2Feature.enabled()) {
                closeAllClientBindings();
                return null;
            }
            return winner;
        } catch (Error e) {
            try {
                if (!adapter.core.GmsD2Feature.enabled()) {
                    closeAllClientBindings();
                }
            } catch (Error e2) {
                if (e != e2) e.addSuppressed(e2);
            }
            throw e;
        } finally {
            boolean closedInFinally = false;
            Error firstFinallyErr = null;
            try {
                if (!transferred) {
                    closedInFinally = true;
                    closeBindingSafely(opened);
                } else if (toClose != null) {
                    closedInFinally = true;
                    closeBindingSafely(toClose);
                }
            } catch (Error e) {
                firstFinallyErr = e;
            }
            if (closedInFinally && !adapter.core.GmsD2Feature.enabled()) {
                try {
                    closeAllClientBindings();
                } catch (Error e2) {
                    if (firstFinallyErr == null) {
                        firstFinallyErr = e2;
                    } else if (firstFinallyErr != e2) {
                        firstFinallyErr.addSuppressed(e2);
                    }
                }
            }
            if (firstFinallyErr != null) {
                throw firstFinallyErr;
            }
        }
    }

    /**
     * Remove entry from the client cache and close it if still published.
     * @return true if another thread had ALREADY marked this shared entry as closing before this call.
     */
    private boolean dropRemoteBinding(ClientBindingEntry entry) {
        if (entry == null) return false;
        boolean removed = false;
        boolean alreadyClosing;
        synchronized (mD2BindingsLock) {
            if (mD2ClientBindings.get(entry.bindingKey) == entry) {
                mD2ClientBindings.remove(entry.bindingKey);
                removed = true;
            }
            alreadyClosing = !entry.closing.compareAndSet(false, true);
        }
        if (removed) {
            closeBindingSafely(entry.binding);
        }
        return alreadyClosing;
    }

    private static IAccountManager remoteManagerOf(ClientBindingEntry entry) {
        if (entry == null) return null;
        try {
            IBinder h = entry.binding.handle();
            return h == null ? null : IAccountManager.Stub.asInterface(h);
        } catch (RuntimeException e) {
            return null;
        }
    }

    @FunctionalInterface
    private interface ErrorIntercept {
        boolean intercept(int errorCode, String errorMessage, boolean transportFailure);
    }

    private static final class ForwardingResponse extends IAccountManagerResponse.Stub {
        private final IAccountManagerResponse delegate;
        private final boolean allowIntentContinuation;
        private final java.util.function.Consumer<Bundle> onResultObserver;
        private final ErrorIntercept onErrorIntercept;
        // Single atomic terminal gate shared across non-intent onResult, onError, and failRemoteIfPending
        // so at most ONE terminal callback is ever delivered to delegate.
        private final AtomicBoolean terminal = new AtomicBoolean();
        private final AtomicBoolean sawResult = new AtomicBoolean();
        private final Object deliveryLock = new Object();
        private boolean closeInProgress = false;
        private boolean deferredCloseError = false;
        private int deferredErrorCode = 0;
        private String deferredErrorMsg = null;
        private final java.util.concurrent.atomic.AtomicReference<ScheduledFuture<?>> watchdog =
                new java.util.concurrent.atomic.AtomicReference<>();

        ForwardingResponse(IAccountManagerResponse delegate, boolean allowIntentContinuation) {
            this(delegate, allowIntentContinuation, null, null);
        }

        ForwardingResponse(IAccountManagerResponse delegate, boolean allowIntentContinuation,
                java.util.function.Consumer<Bundle> onResultObserver) {
            this(delegate, allowIntentContinuation, onResultObserver, null);
        }

        ForwardingResponse(IAccountManagerResponse delegate, boolean allowIntentContinuation,
                java.util.function.Consumer<Bundle> onResultObserver,
                ErrorIntercept onErrorIntercept) {
            this.delegate = delegate;
            this.allowIntentContinuation = allowIntentContinuation;
            this.onResultObserver = onResultObserver;
            this.onErrorIntercept = onErrorIntercept;
        }

        private void cancelWatchdog() {
            ScheduledFuture<?> f = watchdog.getAndSet(null);
            if (f != null) f.cancel(false);
        }

        void startWatchdog(AccountManagerAdapter adapter, ClientBindingEntry entry) {
            if (entry == null || terminal.get()) return;
            final long startNs = System.nanoTime();
            long periodMs = Math.max(10L, sRemoteWatchdogIntervalMs);
            ScheduledFuture<?> f = TIMEOUTS.scheduleWithFixedDelay(() -> {
                if (terminal.get()) {
                    cancelWatchdog();
                    return;
                }
                boolean alive;
                try {
                    alive = entry.binding.isAlive();
                } catch (RuntimeException ignored) {
                    cancelWatchdog();
                    try {
                        adapter.dropRemoteBinding(entry);
                    } finally {
                        failRemoteTerminalNoIntercept();
                    }
                    return;
                } catch (Error e) {
                    cancelWatchdog();
                    try {
                        adapter.dropRemoteBinding(entry);
                    } finally {
                        failRemoteTerminalNoIntercept();
                    }
                    throw e;
                }
                if (entry.closing.get() || !alive) {
                    adapter.dropRemoteBindingAndFail(entry, ForwardingResponse.this);
                } else if (System.nanoTime() - startNs >= sRemoteResponseTimeoutNs) {
                    failRemoteTerminalNoIntercept();
                }
            }, periodMs, periodMs, TimeUnit.MILLISECONDS);
            ScheduledFuture<?> prev = watchdog.getAndSet(f);
            if (prev != null) prev.cancel(false);
            if (terminal.get()) {
                cancelWatchdog();
            }
        }

        @Override
        public void onResult(Bundle value) throws RemoteException {
            boolean isIntentContinuation = allowIntentContinuation
                    && value != null && value.containsKey(AccountManager.KEY_INTENT);
            synchronized (deliveryLock) {
                if (terminal.get() || closeInProgress) return;
                if (!isIntentContinuation) {
                    if (!terminal.compareAndSet(false, true)) return;
                    cancelWatchdog();
                }
                sawResult.set(true);
                if (onResultObserver != null && value != null) {
                    try {
                        onResultObserver.accept(value);
                    } catch (RuntimeException ignored) {
                    }
                }
                if (delegate != null) {
                    response(delegate).onResult(new BundleResult(value == null ? new Bundle() : value));
                }
            }
        }

        @Override
        public void onError(int errorCode, String errorMessage) throws RemoteException {
            boolean tryIntercept;
            synchronized (deliveryLock) {
                if (closeInProgress) {
                    if (terminal.get()) return;
                    if (onErrorIntercept != null && !sawResult.get()) {
                        if (terminal.compareAndSet(false, true)) {
                            cancelWatchdog();
                            deferredCloseError = true;
                            deferredErrorCode = errorCode;
                            deferredErrorMsg = errorMessage;
                        }
                    }
                    // Once close has started, discard non-interceptable or post-KEY_INTENT onError so close outcome wins.
                    return;
                }
                if (!terminal.compareAndSet(false, true)) return;
                cancelWatchdog();
                tryIntercept = onErrorIntercept != null && !sawResult.get();
                if (!tryIntercept && delegate != null) {
                    response(delegate).onError(errorCode, errorMessage);
                }
            }
            if (tryIntercept) {
                boolean intercepted = false;
                try {
                    intercepted = onErrorIntercept.intercept(errorCode, errorMessage, false);
                } catch (RuntimeException ignored) {
                } finally {
                    if (!intercepted && delegate != null) {
                        response(delegate).onError(errorCode, errorMessage);
                    }
                }
            }
        }

        void failRemoteIfPending() {
            boolean tryIntercept;
            synchronized (deliveryLock) {
                cancelWatchdog();
                if (!terminal.compareAndSet(false, true)) return;
                tryIntercept = onErrorIntercept != null && !sawResult.get();
                if (!tryIntercept && delegate != null) {
                    failRemote(delegate);
                }
            }
            if (tryIntercept) {
                boolean intercepted = false;
                try {
                    intercepted = onErrorIntercept.intercept(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION,
                            "remote account owner unavailable", true);
                } catch (RuntimeException ignored) {
                } finally {
                    if (!intercepted && delegate != null) {
                        failRemote(delegate);
                    }
                }
            }
        }

        void failRemoteTerminalNoIntercept() {
            synchronized (deliveryLock) {
                cancelWatchdog();
                if (!terminal.compareAndSet(false, true)) return;
                if (delegate != null) {
                    failRemote(delegate);
                }
            }
        }

        void beginDropClose() {
            synchronized (deliveryLock) {
                cancelWatchdog();
                closeInProgress = true;
            }
        }

        void endDropCloseAbort() {
            synchronized (deliveryLock) {
                closeInProgress = false;
                boolean deliverTerminal;
                if (deferredCloseError) {
                    deferredCloseError = false;
                    deliverTerminal = delegate != null;
                } else {
                    deliverTerminal = terminal.compareAndSet(false, true) && delegate != null;
                }
                if (deliverTerminal) {
                    failRemote(delegate);
                }
            }
        }

        void endDropCloseNormal() {
            boolean replayDeferred;
            int code = 0;
            String msg = null;
            synchronized (deliveryLock) {
                closeInProgress = false;
                replayDeferred = deferredCloseError;
                if (replayDeferred) {
                    deferredCloseError = false;
                    code = deferredErrorCode;
                    msg = deferredErrorMsg;
                }
            }
            if (replayDeferred) {
                boolean intercepted = false;
                try {
                    intercepted = onErrorIntercept.intercept(code, msg, false);
                } catch (RuntimeException ignored) {
                } finally {
                    if (!intercepted && delegate != null) {
                        response(delegate).onError(code, msg);
                    }
                }
                return;
            }
            failRemoteIfPending();
        }
    }

    private static String sessionBundleFingerprint(Bundle sb) {
        if (sb == null || sb.size() == 0) return null;
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] cipher = sb.getByteArray("cipher");
            byte[] mac = sb.getByteArray("mac");
            byte[] iv = sb.getByteArray("iv");
            boolean hashedAny = false;
            if (cipher != null) { md.update((byte) 'C'); md.update(cipher); hashedAny = true; }
            if (mac != null) { md.update((byte) 'M'); md.update(mac); hashedAny = true; }
            if (iv != null) { md.update((byte) 'I'); md.update(iv); hashedAny = true; }
            if (!hashedAny) {
                java.util.List<String> keys = new ArrayList<>(sb.keySet());
                Collections.sort(keys);
                for (String k : keys) {
                    md.update(k.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                    Object v = sb.get(k);
                    if (v instanceof byte[]) {
                        md.update((byte[]) v);
                    } else if (v != null) {
                        md.update(String.valueOf(v).getBytes(java.nio.charset.StandardCharsets.UTF_8));
                    }
                    hashedAny = true;
                }
            }
            if (!hashedAny) return null;
            byte[] d = md.digest();
            StringBuilder hex = new StringBuilder(d.length * 2);
            for (byte b : d) hex.append(String.format("%02x", b));
            return hex.toString();
        } catch (java.security.NoSuchAlgorithmException | RuntimeException e) {
            return null;
        }
    }

    private void recordRemoteSessionOwner(Bundle result, AccountLogic.Authenticator owner) {
        if (result == null || owner == null || owner.packageName == null) return;
        Bundle sb = result.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE);
        String fp = sessionBundleFingerprint(sb);
        if (fp == null) return;
        synchronized (mD2BindingsLock) {
            mRemoteSessionOwners.put(fp, owner);
        }
    }

    private List<AccountLogic.Authenticator> orderedRemoteSessionOwners(Bundle sessionBundle,
            List<AccountLogic.Authenticator> remotes) {
        List<AccountLogic.Authenticator> ordered = new ArrayList<>(remotes.size() + 1);
        String fp = sessionBundleFingerprint(sessionBundle);
        AccountLogic.Authenticator recorded = null;
        if (fp != null && PEER_CALL.get() == null && adapter.core.GmsD2Feature.enabled()) {
            synchronized (mD2BindingsLock) {
                recorded = mRemoteSessionOwners.get(fp);
            }
        }
        if (recorded != null) {
            String preferredKey = bindingKeyOf(recorded.packageName, processNameOf(recorded));
            boolean matchedLive = false;
            for (AccountLogic.Authenticator a : remotes) {
                if (preferredKey.equals(bindingKeyOf(a.packageName, processNameOf(a)))) {
                    ordered.add(a);
                    matchedLive = true;
                    break;
                }
            }
            if (!matchedLive && !mHost.isLocalAuthenticatorOwner(recorded)) {
                ordered.add(recorded);
            }
        }
        for (AccountLogic.Authenticator a : remotes) {
            if (!ordered.contains(a)) {
                ordered.add(a);
            }
        }
        return ordered;
    }

    @FunctionalInterface
    private interface RemoteAsyncCall {
        void call(IAccountManager mgr, ForwardingResponse fwd) throws RemoteException;
    }

    private void forwardAsyncRemote(AccountLogic.Authenticator remote, IAccountManagerResponse response,
            boolean expectActivityLaunch, boolean recordSessionOwner, RemoteAsyncCall call) {
        ForwardingResponse fwd = new ForwardingResponse(response, expectActivityLaunch,
                recordSessionOwner ? res -> recordRemoteSessionOwner(res, remote) : null);
        try {
            ClientBindingEntry entry = openRemoteEntry(remote);
            IAccountManager mgr = remoteManagerOf(entry);
            if (mgr != null) {
                try {
                    call.call(mgr, fwd);
                    watchRemoteResponse(entry, fwd);
                    return;
                } catch (RemoteException | RuntimeException e) {
                    dropRemoteBindingAndFail(entry, fwd);
                    return;
                }
            }
            fwd.failRemoteIfPending();
        } catch (Error e) {
            fwd.failRemoteIfPending();
            throw e;
        }
    }

    private void finishSessionOnRemoteChain(IAccountManagerResponse response, Bundle sessionBundle,
            boolean expectActivityLaunch, Bundle appInfo, int userId,
            List<AccountLogic.Authenticator> candidates, int idx) {
        AccountLogic.Authenticator remote = candidates.get(idx);
        final boolean hasNext = idx + 1 < candidates.size();
        final AtomicBoolean advanced = new AtomicBoolean();
        // 0=DEFERRED (in-call), 1=PENDING (deferred advance requested), 2=LIVE, 3=ABORTED
        final java.util.concurrent.atomic.AtomicInteger advanceState = new java.util.concurrent.atomic.AtomicInteger(0);
        final AtomicBoolean responseDelivered = new AtomicBoolean(false);
        final Runnable submitNext = () -> {
            try {
                CALLS.execute(() -> finishSessionOnRemoteChain(
                        response, sessionBundle, expectActivityLaunch, appInfo, userId, candidates, idx + 1));
            } catch (RuntimeException ignored) {
                if (responseDelivered.compareAndSet(false, true) && response != null) {
                    response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");
                }
            }
        };
        ErrorIntercept intercept = !hasNext ? null : (code, msg, transportFailure) -> {
            boolean retryable = transportFailure
                    || (code == AccountLogic.ERROR_CODE_BAD_REQUEST
                            && "failed to decrypt session bundle".equals(msg));
            if (retryable && advanced.compareAndSet(false, true)) {
                if (advanceState.compareAndSet(0, 1)) {
                    return true;
                }
                if (advanceState.get() == 3) {
                    if (responseDelivered.compareAndSet(false, true) && response != null) {
                        response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");
                    }
                    return true;
                }
                try {
                    CALLS.execute(() -> finishSessionOnRemoteChain(
                            response, sessionBundle, expectActivityLaunch, appInfo, userId, candidates, idx + 1));
                    return true;
                } catch (RuntimeException ignored) {
                    return false;
                }
            }
            return false;
        };
        ForwardingResponse fwd = new ForwardingResponse(response, expectActivityLaunch, null, intercept);
        try {
            ClientBindingEntry entry = openRemoteEntry(remote);
            IAccountManager mgr = remoteManagerOf(entry);
            if (mgr != null) {
                try {
                    mgr.finishSessionAsUser(fwd, sessionBundle, expectActivityLaunch, appInfo, userId);
                    if (advanceState.getAndSet(2) == 1) {
                        submitNext.run();
                        return;
                    }
                    watchRemoteResponse(entry, fwd);
                    return;
                } catch (RemoteException e) {
                    boolean alreadyClosing;
                    try {
                        alreadyClosing = dropRemoteBinding(entry);
                    } catch (Error closeErr) {
                        int prev = advanceState.getAndSet(3);
                        fwd.failRemoteTerminalNoIntercept();
                        if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {
                            response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");
                        }
                        throw closeErr;
                    }
                    if (alreadyClosing) {
                        int prev = advanceState.getAndSet(3);
                        fwd.failRemoteTerminalNoIntercept();
                        if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {
                            response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");
                        }
                        return;
                    }
                    if (advanceState.getAndSet(2) == 1) {
                        submitNext.run();
                        return;
                    }
                    fwd.failRemoteIfPending();
                    return;
                } catch (RuntimeException e) {
                    // Live server rejected the RPC (e.g. SecurityException from per-RPC peer identity check):
                    // fail terminally without advancing to another candidate!
                    int prev = advanceState.getAndSet(3);
                    try {
                        dropRemoteBinding(entry);
                    } finally {
                        fwd.failRemoteTerminalNoIntercept();
                        if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {
                            response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");
                        }
                    }
                    return;
                }
            }
            advanceState.set(2);
            fwd.failRemoteIfPending();
        } catch (Error e) {
            int prev = advanceState.getAndSet(3);
            fwd.failRemoteTerminalNoIntercept();
            if (prev == 1 && responseDelivered.compareAndSet(false, true) && response != null) {
                response(response).onError(AccountLogic.ERROR_CODE_REMOTE_EXCEPTION, "remote account service unavailable");
            }
            throw e;
        }
    }

    private void dropRemoteBindingAndFail(ClientBindingEntry entry, ForwardingResponse fwd) {
        boolean failedWithError = false;
        boolean alreadyClosing = false;
        fwd.beginDropClose();
        try {
            alreadyClosing = dropRemoteBinding(entry);
        } catch (Error e) {
            failedWithError = true;
            fwd.endDropCloseAbort();
            throw e;
        } finally {
            if (!failedWithError) {
                if (alreadyClosing) {
                    fwd.endDropCloseAbort();
                } else {
                    fwd.endDropCloseNormal();
                }
            }
        }
    }

    private void watchRemoteResponse(ClientBindingEntry entry, ForwardingResponse fwd) {
        if (entry == null || fwd == null) return;
        boolean alive;
        try {
            alive = entry.binding.isAlive();
        } catch (RuntimeException ignored) {
            try {
                dropRemoteBinding(entry);
            } finally {
                fwd.failRemoteTerminalNoIntercept();
            }
            return;
        } catch (Error e) {
            try {
                dropRemoteBinding(entry);
            } finally {
                fwd.failRemoteTerminalNoIntercept();
            }
            throw e;
        }
        if (entry.closing.get() || !alive) {
            dropRemoteBindingAndFail(entry, fwd);
            return;
        }
        fwd.startWatchdog(this, entry);
    }

    private void checkRemoteOpPackage(String opPackageName) {
        mLogic.checkPackage(opPackageName);
        Context ctx = context();
        String ownPkg = ctx == null ? null : ctx.getPackageName();
        if (ownPkg == null || !ownPkg.equals(opPackageName)) {
            throw new SecurityException("Remote opPackageName mismatch: " + opPackageName);
        }
    }

    private boolean isOwnOpPackage(String opPackageName) {
        Context ctx = context();
        String ownPkg = ctx == null ? null : ctx.getPackageName();
        return ownPkg != null && ownPkg.equals(opPackageName);
    }

    private void checkRemoteCrossUser(int userId, String action) {
        if (userId != mHost.userId()) {
            throw new SecurityException("User " + mHost.userId() + " trying to " + action + " for " + userId);
        }
    }

    private static void failRemote(IAccountManagerResponse response) {
        if (response != null) {
            response(response).onError(AccountManager.ERROR_CODE_REMOTE_EXCEPTION, "remote account owner unavailable");
        }
    }

    private Bundle optionsWithCaller(Bundle optionsIn) {
        Bundle.setDefusable(optionsIn, true);
        final PeerCallContext peer = PEER_CALL.get();
        final boolean isolate = peer != null || adapter.core.GmsD2Feature.enabled();
        final Bundle options = optionsIn == null ? new Bundle()
                : (isolate ? new Bundle(optionsIn) : optionsIn);
        options.putInt(AccountManager.KEY_CALLER_UID, mHost.callingUid());
        options.putInt(AccountManager.KEY_CALLER_PID, mHost.callingPid());
        if (peer != null) {
            options.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, peer.verifiedPkg);
        } else if (adapter.core.GmsD2Feature.enabled()) {
            Context ctx = context();
            if (ctx != null && ctx.getPackageName() != null) {
                options.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, ctx.getPackageName());
            }
        }
        return options;
    }

    // ------------------------------------------------------------------
    // conversions

    private static AccountLogic.Acct acct(Account a) {
        return a == null ? null : new AccountLogic.Acct(a.name, a.type, a.getAccessId());
    }

    static Account account(AccountLogic.Acct a) {
        return new Account(new Account(a.name, a.type), a.accessId);
    }

    private static Account[] accounts(List<AccountLogic.Acct> list) {
        Account[] out = new Account[list.size()];
        for (int i = 0; i < out.length; i++) out[i] = account(list.get(i));
        return out;
    }

    /** addAccountInternal stores extras.getString(key) (AMS:2033-2044): non-String values are dropped. */
    private static Map<String, String> extras(Bundle extras) {
        if (extras == null) return null;
        Bundle.setDefusable(extras, true);
        Map<String, String> out = new HashMap<>();
        for (String key : extras.keySet()) out.put(key, extras.getString(key));
        return out;
    }

    private static AccountLogic.Response response(IAccountManagerResponse r) {
        return r == null ? null : new AmsResponse(r);
    }

    // ------------------------------------------------------------------
    // IAccountManager (order of IAccountManager.aidl)

    @Override
    public String getPassword(Account account) {
        return mLogic.getPassword(acct(account));
    }

    @Override
    public String getUserData(Account account, String key) {
        return mLogic.getUserData(acct(account), key);
    }

    @Override
    public AuthenticatorDescription[] getAuthenticatorTypes(int userId) {
        final java.util.concurrent.atomic.AtomicReference<List<AccountLogic.Authenticator>> captured =
                new java.util.concurrent.atomic.AtomicReference<>();
        boolean capture = userId == mHost.userId()
                && adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() == null;
        List<AccountLogic.Authenticator> list = capture
                ? mHost.captureAuthenticators(captured, () -> mLogic.getAuthenticatorTypes(userId))
                : mLogic.getAuthenticatorTypes(userId);
        List<AccountLogic.Authenticator> discovered = userId == mHost.userId()
                ? discoverAuthenticatorsForRemoteRouting(captured.get()) : Collections.emptyList();
        List<AccountLogic.Authenticator> remotes = remoteOwnersFrom(discovered);
        if (remotes.isEmpty()) {
            AuthenticatorDescription[] out = new AuthenticatorDescription[list.size()];
            for (int i = 0; i < out.length; i++) out[i] = ((Info) list.get(i).info).description;
            return out;
        }
        java.util.LinkedHashMap<String, AuthenticatorDescription> merged = new java.util.LinkedHashMap<>();
        for (AccountLogic.Authenticator a : list) {
            AuthenticatorDescription d = ((Info) a.info).description;
            if (d != null && d.type != null) merged.putIfAbsent(d.type, d);
        }
        for (AccountLogic.Authenticator owner : remotes) {
            java.util.Set<String> ownerTypes = typesOwnedByFrom(owner, discovered);
            ClientBindingEntry entry = openRemoteEntry(owner);
            IAccountManager mgr = remoteManagerOf(entry);
            if (mgr == null) continue;
            try {
                AuthenticatorDescription[] rem = mgr.getAuthenticatorTypes(userId);
                if (rem != null) {
                    for (AuthenticatorDescription d : rem) {
                        if (d != null && d.type != null && ownerTypes.contains(d.type)) {
                            merged.put(d.type, d);
                        }
                    }
                }
            } catch (RemoteException | RuntimeException e) {
                dropRemoteBinding(entry);
            }
        }
        return merged.values().toArray(new AuthenticatorDescription[0]);
    }

    @Override
    public Account[] getAccountsForPackage(String packageName, int uid, String opPackageName) {
        return accounts(mLogic.getAccountsForPackage(packageName, uid, opPackageName));
    }

    @Override
    public Account[] getAccountsByTypeForPackage(String type, String packageName, String opPackageName) {
        if (type != null) {
            AccountLogic.Authenticator remote = remoteOwnerForType(type);
            if (remote != null) {
                checkRemoteOpPackage(opPackageName);
                if (packageName == null || !opPackageName.equals(packageName)) {
                    return new Account[0];
                }
                ClientBindingEntry entry = openRemoteEntry(remote);
                IAccountManager mgr = remoteManagerOf(entry);
                if (mgr == null) return new Account[0];
                try {
                    Account[] rem = mgr.getAccountsByTypeForPackage(type, opPackageName, opPackageName);
                    return rem == null ? new Account[0] : rem;
                } catch (RemoteException | RuntimeException e) {
                    dropRemoteBinding(entry);
                    return new Account[0];
                }
            }
            return accounts(mLogic.getAccountsByTypeForPackage(type, packageName, opPackageName));
        }
        List<AccountLogic.Authenticator> discovered = discoverAuthenticatorsForRemoteRouting();
        List<AccountLogic.Authenticator> remotes = remoteOwnersFrom(discovered);
        if (remotes.isEmpty()) {
            return accounts(mLogic.getAccountsByTypeForPackage(type, packageName, opPackageName));
        }
        mLogic.checkPackage(opPackageName);
        java.util.Set<String> managedRemote = remoteManagedTypesFrom(discovered);
        java.util.LinkedHashMap<String, Account> merged = new java.util.LinkedHashMap<>();
        List<AccountLogic.Acct> localAccts = mHost.runWithCallScopedAuthenticators(
                discovered, () -> mLogic.getAccountsByTypeForPackage(null, packageName, opPackageName));
        for (AccountLogic.Acct a : localAccts) {
            if (!managedRemote.contains(a.type)) {
                merged.put(a.type + "\u0000" + a.name, account(a));
            }
        }
        if (packageName == null || !opPackageName.equals(packageName) || !isOwnOpPackage(opPackageName)) {
            return merged.values().toArray(new Account[0]);
        }
        for (AccountLogic.Authenticator owner : remotes) {
            java.util.Set<String> ownerTypes = typesOwnedByFrom(owner, discovered);
            ClientBindingEntry entry = openRemoteEntry(owner);
            IAccountManager mgr = remoteManagerOf(entry);
            if (mgr == null) continue;
            try {
                Account[] rem = mgr.getAccountsByTypeForPackage(null, opPackageName, opPackageName);
                if (rem != null) {
                    for (Account a : rem) {
                        if (a != null && ownerTypes.contains(a.type)) {
                            merged.put(a.type + "\u0000" + a.name, a);
                        }
                    }
                }
            } catch (RemoteException | RuntimeException e) {
                dropRemoteBinding(entry);
            }
        }
        return merged.values().toArray(new Account[0]);
    }

    @Override
    public Account[] getAccountsAsUser(String accountType, int userId, String opPackageName) {
        if (accountType != null) {
            AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
            if (remote != null) {
                checkRemoteOpPackage(opPackageName);
                checkRemoteCrossUser(userId, "get account");
                ClientBindingEntry entry = openRemoteEntry(remote);
                IAccountManager mgr = remoteManagerOf(entry);
                if (mgr == null) return new Account[0];
                try {
                    Account[] rem = mgr.getAccountsAsUser(accountType, userId, opPackageName);
                    return rem == null ? new Account[0] : rem;
                } catch (RemoteException | RuntimeException e) {
                    dropRemoteBinding(entry);
                    return new Account[0];
                }
            }
            return accounts(mLogic.getAccountsAsUser(accountType, userId, opPackageName));
        }
        List<AccountLogic.Authenticator> discovered = discoverAuthenticatorsForRemoteRouting();
        List<AccountLogic.Authenticator> remotes = remoteOwnersFrom(discovered);
        if (remotes.isEmpty() || userId != mHost.userId()) {
            return accounts(mLogic.getAccountsAsUser(accountType, userId, opPackageName));
        }
        mLogic.checkPackage(opPackageName);
        checkRemoteCrossUser(userId, "get account");
        java.util.Set<String> managedRemote = remoteManagedTypesFrom(discovered);
        java.util.LinkedHashMap<String, Account> merged = new java.util.LinkedHashMap<>();
        List<AccountLogic.Acct> localAccts = mHost.runWithCallScopedAuthenticators(
                discovered, () -> mLogic.getAccountsAsUser(null, userId, opPackageName));
        for (AccountLogic.Acct a : localAccts) {
            if (!managedRemote.contains(a.type)) {
                merged.put(a.type + "\u0000" + a.name, account(a));
            }
        }
        if (!isOwnOpPackage(opPackageName)) {
            return merged.values().toArray(new Account[0]);
        }
        for (AccountLogic.Authenticator owner : remotes) {
            java.util.Set<String> ownerTypes = typesOwnedByFrom(owner, discovered);
            ClientBindingEntry entry = openRemoteEntry(owner);
            IAccountManager mgr = remoteManagerOf(entry);
            if (mgr == null) continue;
            try {
                Account[] rem = mgr.getAccountsAsUser(null, userId, opPackageName);
                if (rem != null) {
                    for (Account a : rem) {
                        if (a != null && ownerTypes.contains(a.type)) {
                            merged.put(a.type + "\u0000" + a.name, a);
                        }
                    }
                }
            } catch (RemoteException | RuntimeException e) {
                dropRemoteBinding(entry);
            }
        }
        return merged.values().toArray(new Account[0]);
    }

    @Override
    public void hasFeatures(IAccountManagerResponse response, Account account, String[] features, int userId,
            String opPackageName) {
        AccountLogic.Authenticator remote = account == null ? null : remoteOwnerForType(account.type);
        if (remote != null) {
            checkRemoteOpPackage(opPackageName);
            if (response == null) throw new IllegalArgumentException("response cannot be null");
            if (features == null) throw new IllegalArgumentException("features cannot be null");
            checkRemoteCrossUser(userId, "check account features");
            forwardAsyncRemote(remote, response, false, false,
                    (mgr, fwd) -> mgr.hasFeatures(fwd, account, features, userId, opPackageName));
            return;
        }
        mLogic.hasFeatures(response(response), acct(account), features, userId, opPackageName,
                run((a, r) -> a.hasFeatures(r, account, features)));
    }

    @Override
    public void getAccountByTypeAndFeatures(IAccountManagerResponse response, String accountType, String[] features,
            String opPackageName) {
        AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
        if (remote != null) {
            checkRemoteOpPackage(opPackageName);
            if (response == null) throw new IllegalArgumentException("response is null");
            forwardAsyncRemote(remote, response, false, false,
                    (mgr, fwd) -> mgr.getAccountByTypeAndFeatures(fwd, accountType, features, opPackageName));
            return;
        }
        mLogic.getAccountByTypeAndFeatures(response(response), accountType, features, opPackageName,
                featureRun(features));
    }

    @Override
    public void getAccountsByFeatures(IAccountManagerResponse response, String accountType, String[] features,
            String opPackageName) {
        AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
        if (remote != null) {
            checkRemoteOpPackage(opPackageName);
            if (response == null) throw new IllegalArgumentException("response is null");
            forwardAsyncRemote(remote, response, false, false,
                    (mgr, fwd) -> mgr.getAccountsByFeatures(fwd, accountType, features, opPackageName));
            return;
        }
        mLogic.getAccountsByFeatures(response(response), accountType, features, opPackageName, featureRun(features));
    }

    @Override
    public boolean addAccountExplicitly(Account account, String password, Bundle extras, String opPackageName) {
        return mLogic.addAccountExplicitly(acct(account), password, extras(extras), null, opPackageName);
    }

    @Override
    public void removeAccountAsUser(IAccountManagerResponse response, Account account, boolean expectActivityLaunch,
            int userId) {
        mLogic.removeAccountAsUser(response(response), acct(account), expectActivityLaunch, userId,
                run((a, r) -> a.getAccountRemovalAllowed(r, account)));
    }

    @Override
    public boolean removeAccountExplicitly(Account account) {
        return mLogic.removeAccountExplicitly(acct(account));
    }

    @Override
    public void copyAccountToUser(IAccountManagerResponse response, Account account, int userFrom, int userTo) {
        mLogic.copyAccountToUser();
    }

    @Override
    public void invalidateAuthToken(String accountType, String authToken) {
        AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
        if (remote != null) {
            if (authToken == null) return;
            ClientBindingEntry entry = openRemoteEntry(remote);
            IAccountManager mgr = remoteManagerOf(entry);
            if (mgr != null) {
                try {
                    mgr.invalidateAuthToken(accountType, authToken);
                } catch (RemoteException | RuntimeException e) {
                    dropRemoteBinding(entry);
                }
            }
            return;
        }
        mLogic.invalidateAuthToken(accountType, authToken);
    }

    @Override
    public String peekAuthToken(Account account, String authTokenType) {
        return mLogic.peekAuthToken(acct(account), authTokenType);
    }

    @Override
    public void setAuthToken(Account account, String authTokenType, String authToken) {
        mLogic.setAuthToken(acct(account), authTokenType, authToken);
    }

    @Override
    public void setPassword(Account account, String password) {
        mLogic.setPassword(acct(account), password, false);
    }

    @Override
    public void clearPassword(Account account) {
        mLogic.setPassword(acct(account), null, true);
    }

    @Override
    public void setUserData(Account account, String key, String value) {
        mLogic.setUserData(acct(account), key, value);
    }

    @Override
    public void updateAppPermission(Account account, String authTokenType, int uid, boolean value) {
        mLogic.updateAppPermission();
    }

    @Override
    public void getAuthToken(IAccountManagerResponse response, Account account, String authTokenType,
            boolean notifyOnAuthFailure, boolean expectActivityLaunch, Bundle options) {
        Bundle.setDefusable(options, true);
        AccountLogic.Authenticator remote = account == null ? null : remoteOwnerForType(account.type);
        if (remote != null) {
            if (response == null) throw new IllegalArgumentException("response cannot be null");
            if (authTokenType == null) {
                response(response).onError(AccountLogic.ERROR_CODE_BAD_ARGUMENTS, "authTokenType is null");
                return;
            }
            if (options == null) throw new NullPointerException();
            forwardAsyncRemote(remote, response, expectActivityLaunch, true,
                    (mgr, fwd) -> mgr.getAuthToken(fwd, account, authTokenType, notifyOnAuthFailure,
                            expectActivityLaunch, options));
            return;
        }
        final PeerCallContext peer = PEER_CALL.get();
        final boolean d2Enabled = adapter.core.GmsD2Feature.enabled();
        final int uid = mHost.callingUid(), pid = mHost.callingPid();
        final boolean isolate = peer != null || d2Enabled;
        final Bundle effectiveOptions = options == null ? null : (isolate ? new Bundle(options) : options);
        final String localVerifiedPkg;
        if (peer == null && d2Enabled) {
            Context ctx = context();
            localVerifiedPkg = ctx == null ? null : ctx.getPackageName();
        } else {
            localVerifiedPkg = null;
        }
        String callerPkg;
        if (peer != null) {
            callerPkg = peer.verifiedPkg;
            if (effectiveOptions != null) {
                effectiveOptions.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, peer.verifiedPkg);
            }
        } else {
            callerPkg = effectiveOptions == null ? null : effectiveOptions.getString(AccountManager.KEY_ANDROID_PACKAGE_NAME);
            if (localVerifiedPkg != null) {
                if (callerPkg != null && !callerPkg.isEmpty()) {
                    mLogic.checkPackage(callerPkg);
                }
                callerPkg = localVerifiedPkg;
                if (effectiveOptions != null) {
                    effectiveOptions.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, localVerifiedPkg);
                }
            }
        }
        mLogic.getAuthToken(response(response), acct(account), authTokenType, notifyOnAuthFailure,
                expectActivityLaunch, callerPkg, effectiveOptions == null, run((a, r) -> {
                    // AMS:3176-3180: force-overwrite caller uid / pid / verifiedPkg
                    effectiveOptions.putInt(AccountManager.KEY_CALLER_UID, uid);
                    effectiveOptions.putInt(AccountManager.KEY_CALLER_PID, pid);
                    if (peer != null) {
                        effectiveOptions.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, peer.verifiedPkg);
                    }
                    if (notifyOnAuthFailure) effectiveOptions.putBoolean(AccountManager.KEY_NOTIFY_ON_FAILURE, true);
                    a.getAuthToken(r, account, authTokenType, effectiveOptions);
                }));
    }

    @Override
    public void addAccount(IAccountManagerResponse response, String accountType, String authTokenType,
            String[] requiredFeatures, boolean expectActivityLaunch, Bundle options) {
        AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
        if (remote != null) {
            if (response == null) throw new IllegalArgumentException("response is null");
            forwardAsyncRemote(remote, response, expectActivityLaunch, true,
                    (mgr, fwd) -> mgr.addAccount(fwd, accountType, authTokenType, requiredFeatures,
                            expectActivityLaunch, options));
            return;
        }
        mLogic.addAccount(response(response), accountType, expectActivityLaunch, null,
                addAccountRun(accountType, authTokenType, requiredFeatures, options));
    }

    @Override
    public void addAccountAsUser(IAccountManagerResponse response, String accountType, String authTokenType,
            String[] requiredFeatures, boolean expectActivityLaunch, Bundle options, int userId) {
        AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
        if (remote != null) {
            if (response == null) throw new IllegalArgumentException("response cannot be null");
            checkRemoteCrossUser(userId, "add account");
            forwardAsyncRemote(remote, response, expectActivityLaunch, true,
                    (mgr, fwd) -> mgr.addAccountAsUser(fwd, accountType, authTokenType, requiredFeatures,
                            expectActivityLaunch, options, userId));
            return;
        }
        mLogic.addAccount(response(response), accountType, expectActivityLaunch, userId,
                addAccountRun(accountType, authTokenType, requiredFeatures, options));
    }

    /** addAccountAndLogMetrics (AMS:3574-3600): options + caller uid / pid / verifiedPkg. */
    private AccountLogic.Run addAccountRun(String accountType, String authTokenType, String[] requiredFeatures,
            Bundle optionsIn) {
        final Bundle options = optionsWithCaller(optionsIn);
        return run((a, r) -> a.addAccount(r, accountType, authTokenType, requiredFeatures, options));
    }

    @Override
    public void updateCredentials(IAccountManagerResponse response, Account account, String authTokenType,
            boolean expectActivityLaunch, Bundle options) {
        Bundle.setDefusable(options, true);
        AccountLogic.Authenticator remote = account == null ? null : remoteOwnerForType(account.type);
        if (remote != null) {
            if (response == null) throw new IllegalArgumentException("response is null");
            forwardAsyncRemote(remote, response, expectActivityLaunch, true,
                    (mgr, fwd) -> mgr.updateCredentials(fwd, account, authTokenType, expectActivityLaunch, options));
            return;
        }
        final Bundle effectiveOptions =
                (PEER_CALL.get() != null || adapter.core.GmsD2Feature.enabled()) ? optionsWithCaller(options) : options;
        mLogic.updateCredentials(response(response), acct(account), expectActivityLaunch,
                run((a, r) -> a.updateCredentials(r, account, authTokenType, effectiveOptions)));
    }

    @Override
    public void editProperties(IAccountManagerResponse response, String accountType, boolean expectActivityLaunch) {
        mLogic.editProperties(response(response), accountType, expectActivityLaunch,
                run((a, r) -> a.editProperties(r, accountType)));
    }

    @Override
    public void confirmCredentialsAsUser(IAccountManagerResponse response, Account account, Bundle options,
            boolean expectActivityLaunch, int userId) {
        Bundle.setDefusable(options, true);
        AccountLogic.Authenticator remote = account == null ? null : remoteOwnerForType(account.type);
        if (remote != null) {
            checkRemoteCrossUser(userId, "confirm account credentials");
            if (response == null) throw new IllegalArgumentException("response is null");
            forwardAsyncRemote(remote, response, expectActivityLaunch, true,
                    (mgr, fwd) -> mgr.confirmCredentialsAsUser(fwd, account, options, expectActivityLaunch, userId));
            return;
        }
        final Bundle effectiveOptions =
                (PEER_CALL.get() != null || adapter.core.GmsD2Feature.enabled()) ? optionsWithCaller(options) : options;
        mLogic.confirmCredentialsAsUser(response(response), acct(account), expectActivityLaunch, userId,
                run((a, r) -> a.confirmCredentials(r, account, effectiveOptions)));
    }

    @Override
    public boolean accountAuthenticated(Account account) {
        return mLogic.accountAuthenticated(acct(account));
    }

    @Override
    public void getAuthTokenLabel(IAccountManagerResponse response, String accountType, String authTokenType) {
        mLogic.getAuthTokenLabel(accountType, authTokenType);
    }

    @Override
    public void addSharedAccountsFromParentUser(int parentUserId, int userId, String opPackageName) {
        mLogic.addSharedAccountsFromParentUser();
    }

    @Override
    public void renameAccount(IAccountManagerResponse response, Account accountToRename, String newName) {
        AccountLogic.Acct result = mLogic.renameAccount(acct(accountToRename), newName);
        Bundle b = new Bundle();
        b.putString(AccountManager.KEY_ACCOUNT_NAME, result.name);
        b.putString(AccountManager.KEY_ACCOUNT_TYPE, result.type);
        b.putString(AccountManager.KEY_ACCOUNT_ACCESS_ID, result.accessId);
        response(response).onResult(new BundleResult(b));
    }

    @Override
    public String getPreviousName(Account account) {
        return mLogic.getPreviousName(acct(account));
    }

    @Override
    public void startAddAccountSession(IAccountManagerResponse response, String accountType, String authTokenType,
            String[] requiredFeatures, boolean expectActivityLaunch, Bundle optionsIn) {
        Bundle.setDefusable(optionsIn, true);
        AccountLogic.Authenticator remote = remoteOwnerForType(accountType);
        if (remote != null) {
            if (response == null) throw new IllegalArgumentException("response cannot be null");
            forwardAsyncRemote(remote, response, expectActivityLaunch, true,
                    (mgr, fwd) -> mgr.startAddAccountSession(fwd, accountType, authTokenType, requiredFeatures,
                            expectActivityLaunch, optionsIn));
            return;
        }
        final Bundle options = optionsWithCaller(optionsIn);   // AMS:3678-3681
        mLogic.startAddAccountSession(response(response), accountType, expectActivityLaunch,
                run((a, r) -> a.startAddAccountSession(r, accountType, authTokenType, requiredFeatures, options)));
    }

    @Override
    public void startUpdateCredentialsSession(IAccountManagerResponse response, Account account,
            String authTokenType, boolean expectActivityLaunch, Bundle loginOptions) {
        Bundle.setDefusable(loginOptions, true);
        final Bundle effectiveOptions = (loginOptions != null && adapter.core.GmsD2Feature.enabled())
                ? optionsWithCaller(loginOptions) : loginOptions;
        mLogic.startUpdateCredentialsSession(response(response), acct(account), expectActivityLaunch,
                loginOptions == null, run((a, r) -> a.startUpdateCredentialsSession(r, account, authTokenType,
                        effectiveOptions)));
    }

    @Override
    public void finishSessionAsUser(IAccountManagerResponse response, Bundle sessionBundle,
            boolean expectActivityLaunch, Bundle appInfo, int userId) {
        Bundle.setDefusable(sessionBundle, true);
        boolean empty = sessionBundle == null || sessionBundle.size() == 0;
        Bundle decrypted = null;
        if (!empty) {
            try {
                decrypted = SessionBundleCrypto.getInstance().decryptBundle(sessionBundle);
            } catch (GeneralSecurityException | RuntimeException e) {
                decrypted = null;
            }
        }
        if (!empty && decrypted == null) {
            List<AccountLogic.Authenticator> remotes = remoteOwners();
            List<AccountLogic.Authenticator> candidates = orderedRemoteSessionOwners(sessionBundle, remotes);
            if (!candidates.isEmpty()) {
                if (response == null) throw new IllegalArgumentException("response cannot be null");
                checkRemoteCrossUser(userId, "finish session");
                finishSessionOnRemoteChain(response, sessionBundle, expectActivityLaunch, appInfo, userId, candidates, 0);
                return;
            }
        }
        String type = decrypted == null ? null : decrypted.getString(AccountManager.KEY_ACCOUNT_TYPE);
        final Bundle bundle = decrypted;
        if (bundle != null && !AccountLogic.isEmpty(type)) {
            if (appInfo != null) bundle.putAll(appInfo);
            final PeerCallContext peer = PEER_CALL.get();
            final boolean d2Stamp = peer != null || adapter.core.GmsD2Feature.enabled();
            if (d2Stamp) {
                bundle.putString(AccountManager.KEY_ACCOUNT_TYPE, type);
            }
            bundle.putInt(AccountManager.KEY_CALLER_UID, mHost.callingUid());
            bundle.putInt(AccountManager.KEY_CALLER_PID, mHost.callingPid());
            if (peer != null) {
                bundle.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, peer.verifiedPkg);
            } else if (d2Stamp) {
                Context ctx = context();
                if (ctx != null && ctx.getPackageName() != null) {
                    bundle.putString(AccountManager.KEY_ANDROID_PACKAGE_NAME, ctx.getPackageName());
                }
            }
        }
        final String accountType = type;
        mLogic.finishSessionAsUser(response(response), empty, expectActivityLaunch, userId, decrypted != null, type,
                run((a, r) -> a.finishSession(r, accountType, bundle)));
    }

    @Override
    public boolean someUserHasAccount(Account account) {
        mLogic.someUserHasAccount();
        return false;   // not reached: only the system uid passes (the caller here is the app)
    }

    @Override
    public void isCredentialsUpdateSuggested(IAccountManagerResponse response, Account account, String statusToken) {
        mLogic.isCredentialsUpdateSuggested(response(response), acct(account), statusToken,
                run((a, r) -> a.isCredentialsUpdateSuggested(r, account, statusToken)));
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public Map getPackagesAndVisibilityForAccount(Account account) {
        return mLogic.getPackagesAndVisibilityForAccount(acct(account));
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public boolean addAccountExplicitlyWithVisibility(Account account, String password, Bundle extras, Map visibility,
            String opPackageName) {
        return mLogic.addAccountExplicitly(acct(account), password, extras(extras), (Map<String, Integer>) visibility,
                opPackageName);
    }

    @Override
    public boolean setAccountVisibility(Account a, String packageName, int newVisibility) {
        return mLogic.setAccountVisibility(acct(a), packageName, newVisibility);
    }

    @Override
    public int getAccountVisibility(Account a, String packageName) {
        return mLogic.getAccountVisibility(acct(a), packageName);
    }

    @Override
    @SuppressWarnings({"rawtypes", "unchecked"})
    public Map getAccountsAndVisibilityForPackage(String packageName, String accountType) {
        Map<Account, Integer> out = new java.util.LinkedHashMap<>();
        for (Map.Entry<AccountLogic.Acct, Integer> e
                : mLogic.getAccountsAndVisibilityForPackage(packageName, accountType).entrySet()) {
            out.put(account(e.getKey()), e.getValue());
        }
        return out;
    }

    @Override
    public void registerAccountListener(String[] accountTypes, String opPackageName) {
        mLogic.registerAccountListener(accountTypes, opPackageName);
    }

    @Override
    public void unregisterAccountListener(String[] accountTypes, String opPackageName) {
        mLogic.unregisterAccountListener(accountTypes, opPackageName);
    }

    @Override
    public boolean hasAccountAccess(Account account, String packageName, UserHandle userHandle) {
        mLogic.systemOnly();
        return false;   // not reached (system uid only)
    }

    @Override
    public IntentSender createRequestAccountAccessIntentSenderAsUser(Account account, String packageName,
            UserHandle userHandle) {
        mLogic.systemOnly();
        return null;    // not reached (system uid only)
    }

    @Override
    public void onAccountAccessed(String token) {
        mLogic.onAccountAccessed(token);
    }

    // ------------------------------------------------------------------
    // authenticator calls

    private interface AuthCall {
        void call(IAccountAuthenticator authenticator, IAccountAuthenticatorResponse response) throws RemoteException;
    }

    private interface FeatureCall {
        void call(IAccountAuthenticator authenticator, IAccountAuthenticatorResponse response, Account account)
                throws RemoteException;
    }

    private static AccountLogic.Run run(AuthCall c) {
        return (auth, resp) -> invoke(() -> c.call((IAccountAuthenticator) auth, (IAccountAuthenticatorResponse) resp));
    }

    private static AccountLogic.FeatureRun featureRun(String[] features) {
        FeatureCall c = (a, r, account) -> a.hasFeatures(r, account, features);
        return (auth, resp, acct) -> invoke(
                () -> c.call((IAccountAuthenticator) auth, (IAccountAuthenticatorResponse) resp, account(acct)));
    }

    /**
     * One oneway call into this app's authenticator, as the account service (AccountServiceCall: the Transport's
     * @EnforcePermission(ACCOUNT_MANAGER) helper sees AOSP's system_server caller).  RemoteException -- and any
     * exception our in-process Transport invocation throws, e.g. that helper's SecurityException if the grant ever
     * failed -- is the Session's immediate onError(ERROR_CODE_REMOTE_EXCEPTION, "remote exception") (AMS:5306-5317)
     * rather than a 15-minute wait.  The app's own authenticator code cannot throw out of the Transport: the
     * Transport turns its exceptions into response.onError (AbstractAccountAuthenticator handleException).
     */
    private static void invoke(AccountServiceCall.Body<RemoteException> body) throws AccountLogic.RemoteFailure {
        // Outgoing oneway call into this process's own IAccountAuthenticator: in AOSP,
        // AccountManagerService calls across Binder into the authenticator's process, so
        // the authenticator executes under its OWN process identity (never inheriting the
        // remote client's PEER_CALL). AuthResponse.onResult/onError re-establishes the
        // client's SESSION_PEERS context via runWithSessionPeer(mSession, ...) when the
        // authenticator replies (even synchronously), and finally restores prev so any
        // RemoteFailure -> Session.onError still runs under the client peer context.
        PeerCallContext prev = PEER_CALL.get();
        if (prev != null) PEER_CALL.remove();
        final long bid = prev != null ? Binder.clearCallingIdentity() : 0L;
        try {
            AccountServiceCall.run(body);
        } catch (RemoteException e) {
            throw new AccountLogic.RemoteFailure(String.valueOf(e));
        } catch (RuntimeException e) {
            AdapterLog.e(TAG, "[account] authenticator call threw: " + e + " -> onError(1, remote exception)");
            throw new AccountLogic.RemoteFailure(String.valueOf(e));
        } finally {
            if (prev != null) {
                Binder.restoreCallingIdentity(bid);
                PEER_CALL.set(prev);
            }
        }
    }

    /** Run body with the given captured peer context (no-op wrapper when null). */
    private static void runWithPeer(PeerCallContext peer, Runnable body) {
        if (peer == null) {
            body.run();
            return;
        }
        PeerCallContext prev = PEER_CALL.get();
        PEER_CALL.set(peer);
        try {
            body.run();
        } finally {
            if (prev == null) PEER_CALL.remove(); else PEER_CALL.set(prev);
        }
    }

    /** IAccountAuthenticatorResponse handed to the authenticator: Session.onResult / onError. */
    private static void runWithSessionPeer(AccountLogic.Session session, Runnable body) {
        PeerCallContext peer = session == null ? null : SESSION_PEERS.get(session);
        runWithPeer(peer, body);
    }

    private static final class AuthResponse extends IAccountAuthenticatorResponse.Stub {
        private final AccountLogic.Session mSession;

        AuthResponse(AccountLogic.Session session) {
            mSession = session;
        }

        @Override
        public void onResult(Bundle value) {
            Bundle.setDefusable(value, true);
            runWithSessionPeer(mSession, () -> mSession.onResult(value == null ? null : new BundleResult(value)));
        }

        @Override
        public void onRequestContinued() {
            runWithSessionPeer(mSession, mSession::onRequestContinued);
        }

        @Override
        public void onError(int errorCode, String errorMessage) {
            runWithSessionPeer(mSession, () -> mSession.onError(errorCode, errorMessage));
        }
    }

    // ------------------------------------------------------------------
    // the app's response and the result bundle

    /** IAccountManagerResponse (oneway): delivered on RESPONSES; RemoteException / anything thrown is dropped. */
    private static final class AmsResponse implements AccountLogic.Response, AccountLogic.ResultFactory {
        private final IAccountManagerResponse mResponse;

        AmsResponse(IAccountManagerResponse response) {
            mResponse = response;
        }

        @Override
        public AccountLogic.Result newResult() {
            return new BundleResult(new Bundle());
        }

        @Override
        public void onResult(AccountLogic.Result result) {
            final Bundle b = ((BundleResult) result).mBundle;
            RESPONSES.execute(() -> {
                try {
                    mResponse.onResult(b);
                } catch (RemoteException | RuntimeException e) {
                    AdapterLog.w(TAG, "[account] response onResult dropped: " + e);
                }
            });
        }

        @Override
        public void onError(int errorCode, String errorMessage) {
            RESPONSES.execute(() -> {
                try {
                    mResponse.onError(errorCode, errorMessage);
                } catch (RemoteException | RuntimeException e) {
                    AdapterLog.w(TAG, "[account] response onError dropped: " + e);
                }
            });
        }
    }

    static final class BundleResult implements AccountLogic.Result {
        final Bundle mBundle;

        BundleResult(Bundle bundle) {
            mBundle = bundle;
        }

        @Override public boolean containsKey(String key) { return mBundle.containsKey(key); }
        @Override public String getString(String key) { return mBundle.getString(key); }
        @Override public boolean getBoolean(String key, boolean def) { return mBundle.getBoolean(key, def); }
        @Override public int getInt(String key, int def) { return mBundle.getInt(key, def); }
        @Override public long getLong(String key, long def) { return mBundle.getLong(key, def); }
        @Override public void putString(String key, String value) { mBundle.putString(key, value); }
        @Override public void putBoolean(String key, boolean value) { mBundle.putBoolean(key, value); }
        @Override public void putLong(String key, long value) { mBundle.putLong(key, value); }
        @Override public void remove(String key) { mBundle.remove(key); }
        @Override public AccountLogic.Result newResult() { return new BundleResult(new Bundle()); }

        @Override
        public void putAccounts(String key, List<AccountLogic.Acct> list) {
            mBundle.putParcelableArray(key, accounts(list));
        }

        /**
         * Session.checkKeyIntent + checkKeyIntentParceledCorrectly (AMS:5146-5233).  The signature step for a target in
         * another uid goes through PackageManager.checkSignatures(uid, uid), whose adapter (checkUidSignatures) compares
         * the two uids' real signing certificates as AOSP does (SigningLogic, R-ADP-071; it answered SIGNATURE_MATCH
         * for every pair before); a target in this app's own uid needs no signature check.
         */
        @Override
        public boolean checkKeyIntent(int authUid) {
            if (!parceledCorrectly(mBundle)) return false;
            Intent intent = mBundle.getParcelable(AccountManager.KEY_INTENT, Intent.class);
            if (intent == null) return true;
            if (intent.getClipData() == null) intent.setClipData(ClipData.newPlainText(null, null));
            Context ctx = context();
            if (ctx == null) return false;
            final long bid = Binder.clearCallingIdentity();
            try {
                PackageManager pm = ctx.getPackageManager();
                ResolveInfo resolveInfo = pm.resolveActivityAsUser(intent, 0, UserHandle.myUserId());
                if (resolveInfo == null) return false;
                if ("content".equals(intent.getScheme())) return false;
                ActivityInfo target = resolveInfo.activityInfo;
                int targetUid = target.getUid();
                boolean exportedSystem = "android".equals(target.packageName)
                        && "android.accounts.CantAddAccountActivity".equals(target.name);
                if (!exportedSystem && targetUid != authUid
                        && pm.checkSignatures(targetUid, authUid) != PackageManager.SIGNATURE_MATCH) {
                    AdapterLog.w(TAG, String.format("KEY_INTENT resolved to an Activity (%s) in a package (%s) that "
                            + "does not share a signature with the supplying authenticator.", target.name,
                            target.packageName));
                    return false;
                }
                intent.setComponent(target.getComponentName());
                mBundle.putParcelable(AccountManager.KEY_INTENT, intent);
                return true;
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[account] checkKeyIntent failed: " + e);
                return false;
            } finally {
                Binder.restoreCallingIdentity(bid);
            }
        }

        private static boolean parceledCorrectly(Bundle bundle) {
            Parcel p = Parcel.obtain();
            p.writeBundle(bundle);
            p.setDataPosition(0);
            Bundle simulateBundle = p.readBundle();
            p.recycle();
            Intent intent = bundle.getParcelable(AccountManager.KEY_INTENT, Intent.class);
            Intent simulateIntent = simulateBundle.getParcelable(AccountManager.KEY_INTENT, Intent.class);
            if (intent == null) return simulateIntent == null;
            if (simulateIntent == null) return false;
            if (intent.getClass() != Intent.class || simulateIntent.getClass() != Intent.class) return false;
            if (!intent.filterEquals(simulateIntent)) return false;
            if (intent.getSelector() != simulateIntent.getSelector()) return false;
            int prohibitedFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                    | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION;
            return (simulateIntent.getFlags() & prohibitedFlags) == 0;
        }

        /** StartAccountSession (AMS:3800-3826). */
        @Override
        public boolean sealSessionBundle(String accountType) {
            Bundle sessionBundle = mBundle.getBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE);
            if (sessionBundle == null) return true;
            sessionBundle.putString(AccountManager.KEY_ACCOUNT_TYPE, accountType);
            try {
                mBundle.putBundle(AccountManager.KEY_ACCOUNT_SESSION_BUNDLE,
                        SessionBundleCrypto.getInstance().encryptBundle(sessionBundle));
                return true;
            } catch (GeneralSecurityException e) {
                return false;
            }
        }
    }

    // ------------------------------------------------------------------

    private static volatile Context sBoundPackageContext;

    /** The app's context; before the Application exists, a package context for the bound package (as locale). */
    static Context context() {
        Context app = ActivityThread.currentApplication();
        if (app != null) return app;
        ActivityThread at = ActivityThread.currentActivityThread();
        if (at == null) return null;
        Context sys = at.getSystemContext();
        String pkg = ActivityThread.currentPackageName();
        if (pkg == null || pkg.equals(sys.getPackageName())) return sys;
        Context c = sBoundPackageContext;
        if (c == null || !pkg.equals(c.getPackageName())) {
            try {
                c = sys.createPackageContext(pkg, 0);
                sBoundPackageContext = c;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return sys;
            }
        }
        return c;
    }

    /** What the adapter keeps per authenticator. */
    static final class Info {
        final AuthenticatorDescription description;
        final ComponentName component;
        final String processName;

        Info(AuthenticatorDescription description, ComponentName component, String processName) {
            this.description = description;
            this.component = component;
            this.processName = processName;
        }
    }

    private final class AndroidHost implements AccountLogic.Host {
        private volatile List<AccountLogic.Authenticator> mOffAuthenticators;
        private final Object mOffAuthLock = new Object();
        private final Map<AccountLogic.Session, ServiceConnection> mBindings = new ConcurrentHashMap<>();
        private final Map<AccountLogic.Session, ScheduledFuture<?>> mTimeouts = new ConcurrentHashMap<>();
        private volatile boolean mMetaDataFallbackNoted;

        private boolean inForeignD2ServiceCall() {
            return adapter.core.GmsD2Feature.enabled()
                    && PEER_CALL.get() == null
                    && Binder.getCallingUid() != android.os.Process.myUid();
        }

        @Override public int callingUid() {
            PeerCallContext p = PEER_CALL.get();
            if (p != null) return p.uid;
            if (inForeignD2ServiceCall()) return android.os.Process.myUid();
            return Binder.getCallingUid();
        }
        @Override public int callingPid() {
            PeerCallContext p = PEER_CALL.get();
            if (p != null) return p.pid;
            if (inForeignD2ServiceCall()) return android.os.Process.myPid();
            return Binder.getCallingPid();
        }
        @Override public int userId() { return UserHandle.myUserId(); }
        @Override public long currentTimeMillis() { return System.currentTimeMillis(); }
        @Override public String newAccessId() { return UUID.randomUUID().toString(); }

        @Override
        public boolean callerHasPermission(String permission) {
            if (PEER_CALL.get() != null) {
                // Fail closed for remote D2 peers: legacy PM.checkPermission delegates to OHBundleMgrClient::checkPermission
                // which returns GRANTED (0) for any installed package.
                return false;
            }
            Context ctx = context();
            if (ctx == null) return false;
            if (inForeignD2ServiceCall()) {
                final long foreignBid = Binder.clearCallingIdentity();
                try {
                    return ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
                } finally {
                    Binder.restoreCallingIdentity(foreignBid);
                }
            }
            return ctx.checkCallingOrSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        }

        @Override
        public int packageUid(String packageName) {
            PeerCallContext p = PEER_CALL.get();
            if (p != null && p.verifiedPkg.equals(packageName)) {
                return p.uid;
            }
            Context ctx = context();
            if (packageName == null || ctx == null) return -1;
            final boolean clearForeign = inForeignD2ServiceCall();
            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
            try {
                return ctx.getPackageManager().getPackageUidAsUser(packageName, UserHandle.myUserId());
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            } finally {
                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
            }
        }

        @Override
        public boolean packageHasPermission(String packageName, String... permissions) {
            if (PEER_CALL.get() != null
                    || (adapter.core.GmsD2Feature.enabled() && !own(packageName))) {
                // Fail closed for remote D2 peers and any foreign package under D2 ON (including async CALLS worker
                // threads where PEER_CALL is not bound): OHBundleMgrClient::checkPermission unconditionally returns 0
                // for any installed package, which would auto-grant GET_ACCOUNTS_PRIVILEGED and bypass visibility gates.
                return false;
            }
            Context ctx = context();
            if (ctx == null) return false;
            final boolean clearForeign = inForeignD2ServiceCall();
            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
            try {
                for (String p : permissions) {
                    try {
                        if (ctx.getPackageManager().checkPermission(p, packageName) == PackageManager.PERMISSION_GRANTED) {
                            return true;
                        }
                    } catch (RuntimeException e) {
                        // not known: not permitted
                    }
                }
                return false;
            } finally {
                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
            }
        }

        @Override
        public int packageTargetSdk(String packageName) {
            Context ctx = context();
            if (ctx == null) return -1;
            final boolean clearForeign = inForeignD2ServiceCall();
            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
            try {
                return ctx.getPackageManager().getApplicationInfo(packageName, 0).targetSdkVersion;
            } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                return -1;
            } finally {
                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
            }
        }

        /** checkSignatures(uid, uid): see checkKeyIntent -- the uids' real certificates (SigningLogic, R-ADP-071). */
        @Override
        public boolean signatureMatch(int uidA, int uidB) {
            Context ctx = context();
            if (ctx == null) return false;
            boolean clearIdentity = adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() != null;
            final long bid = clearIdentity ? Binder.clearCallingIdentity() : 0L;
            final boolean clearForeign = !clearIdentity && inForeignD2ServiceCall();
            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
            try {
                return ctx.getPackageManager().checkSignatures(uidA, uidB) == PackageManager.SIGNATURE_MATCH;
            } catch (RuntimeException e) {
                return false;
            } finally {
                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
                if (clearIdentity) Binder.restoreCallingIdentity(bid);
            }
        }

        @Override
        public boolean d2AccountBridgeEnabled() {
            return adapter.core.GmsD2Feature.enabled();
        }

        @Override
        public boolean isLocalAuthenticatorOwner(AccountLogic.Authenticator auth) {
            if (auth == null || auth.uid != android.os.Process.myUid()) return false;
            Context ctx = context();
            String ownPkg = ctx == null ? null : ctx.getPackageName();
            return ownPkg != null && ownPkg.equals(auth.packageName);
        }

        @Override
        public boolean packageSignatureMatch(String pkgA, String pkgB) {
            Context ctx = context();
            if (ctx == null || pkgA == null || pkgB == null || pkgA.isEmpty() || pkgB.isEmpty()) return false;
            boolean clearIdentity = adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() != null;
            final long bid = clearIdentity ? Binder.clearCallingIdentity() : 0L;
            final boolean clearForeign = !clearIdentity && inForeignD2ServiceCall();
            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
            try {
                return ctx.getPackageManager().checkSignatures(pkgA, pkgB) == PackageManager.SIGNATURE_MATCH;
            } catch (RuntimeException e) {
                return false;
            } finally {
                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
                if (clearIdentity) Binder.restoreCallingIdentity(bid);
            }
        }

        adapter.packagemanager.BmsInstallationIdentity installedIdentity(String pkg) {
            return installedIdentity(-1, pkg);
        }

        adapter.packagemanager.BmsInstallationIdentity installedIdentity(int expectedUid, String pkg) {
            if (pkg == null || pkg.isEmpty() || expectedUid < -1) return null;
            try {
                // Query BMS directly via PackageManagerAdapter.d2Installation (same path used by
                // D2PeerIdentity / D2RemoteServiceBindings) with zero dependency on M4-03 sub-flags.
                adapter.packagemanager.PackageManagerAdapter.D2Installation inst =
                        adapter.packagemanager.PackageManagerAdapter.d2Installation(expectedUid, pkg);
                int myUser = android.os.Process.myUid() / 200000;
                if (inst == null || !pkg.equals(inst.bundle()) || inst.uid() < 0
                        || (expectedUid >= 0 && inst.uid() != expectedUid)
                        || inst.user() != myUser || inst.uid() / 200000 != myUser) {
                    return null;
                }
                return new adapter.packagemanager.BmsInstallationIdentity(
                        inst.bundle(), inst.uid(), inst.installTime(), inst.updateTime(),
                        inst.codePath(), inst.fingerprint());
            } catch (RuntimeException e) {
                return null;
            }
        }

        @Override
        public String callerIdentityKey(String pkg) {
            if (!adapter.core.GmsD2Feature.enabled()) {
                return pkg == null ? "" : pkg;
            }
            PeerCallContext peer = PEER_CALL.get();
            if (peer != null && peer.verifiedPkg.equals(pkg)) {
                adapter.packagemanager.BmsInstallationIdentity current = installedIdentity(peer.uid, pkg);
                if (current == null || !peer.identity.equals(current)) return null;
                return peer.identity.leaseIdentity();
            }
            int expectedUid = packageUid(pkg);
            if (expectedUid < 0) return null;
            adapter.packagemanager.BmsInstallationIdentity id = installedIdentity(expectedUid, pkg);
            return id == null ? null : id.leaseIdentity();
        }

        @Override
        public String ownerIdentityKey(String accountType) {
            if (!adapter.core.GmsD2Feature.enabled()) {
                return accountType == null ? "" : accountType;
            }
            AccountLogic.Authenticator auth = mLogic.authenticatorFor(accountType);
            if (auth == null || auth.uid < 0 || auth.packageName == null) return null;
            adapter.packagemanager.BmsInstallationIdentity id = installedIdentity(auth.uid, auth.packageName);
            return id == null ? null : id.leaseIdentity();
        }

        @Override
        public String ownPackageName() {
            Context ctx = context();
            return ctx == null ? null : ctx.getPackageName();
        }

        @Override
        public void runInSessionContext(AccountLogic.Session s, Runnable action) {
            runWithSessionPeer(s, action);
        }

        private final ThreadLocal<List<AccountLogic.Authenticator>> mScopedAuthenticators = new ThreadLocal<>();
        private final ThreadLocal<java.util.concurrent.atomic.AtomicReference<List<AccountLogic.Authenticator>>> mCaptureAuthenticators = new ThreadLocal<>();

        <T> T runWithCallScopedAuthenticators(List<AccountLogic.Authenticator> snapshot,
                java.util.function.Supplier<T> action) {
            if (snapshot == null) return action.get();
            List<AccountLogic.Authenticator> prev = mScopedAuthenticators.get();
            mScopedAuthenticators.set(snapshot);
            try {
                return action.get();
            } finally {
                if (prev == null) mScopedAuthenticators.remove();
                else mScopedAuthenticators.set(prev);
            }
        }

        <T> T captureAuthenticators(java.util.concurrent.atomic.AtomicReference<List<AccountLogic.Authenticator>> slot,
                java.util.function.Supplier<T> action) {
            java.util.concurrent.atomic.AtomicReference<List<AccountLogic.Authenticator>> prev = mCaptureAuthenticators.get();
            mCaptureAuthenticators.set(slot);
            try {
                return action.get();
            } finally {
                if (prev == null) mCaptureAuthenticators.remove();
                else mCaptureAuthenticators.set(prev);
            }
        }

        List<AccountLogic.Authenticator> ownAuthenticators() {
            return discover(false);
        }

        @Override
        public List<AccountLogic.Authenticator> authenticators() {
            List<AccountLogic.Authenticator> scoped = mScopedAuthenticators.get();
            if (scoped != null) return scoped;
            List<AccountLogic.Authenticator> result = authenticatorsUncached();
            java.util.concurrent.atomic.AtomicReference<List<AccountLogic.Authenticator>> slot = mCaptureAuthenticators.get();
            if (slot != null && adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() == null) {
                slot.set(result);
            }
            return result;
        }

        private List<AccountLogic.Authenticator> authenticatorsUncached() {
            if (!adapter.core.GmsD2Feature.enabled()) {
                List<AccountLogic.Authenticator> cached = mOffAuthenticators;
                if (cached != null) return cached;
                synchronized (mOffAuthLock) {
                    cached = mOffAuthenticators;
                    if (cached != null) return cached;
                    if (adapter.core.GmsD2Feature.enabled()) {
                        return discover(true);
                    }
                    List<AccountLogic.Authenticator> list = discover(false);
                    if (!adapter.core.GmsD2Feature.enabled()) {
                        mOffAuthenticators = list;
                    }
                    return list;
                }
            }
            // Under D2 ON, never pin GMS discovery metadata across BMS vs AndroidPackageResolver refresh
            // windows (or transient PM/XML errors): always query live PM metadata (backed by PM's own
            // in-memory parsed-APK cache and invalidated on BMS package events).
            return discover(true);
        }

        /**
         * AccountAuthenticatorCache over this package (RegisteredServicesCache.java:489-500, 709-746): the services
         * matching ACTION_AUTHENTICATOR_INTENT with meta-data AUTHENTICATOR_META_DATA_NAME whose XML starts with
         * "account-authenticator"; one authenticator per type, the first.  When D2 is enabled, also queries
         * com.google.android.gms (subject to PM visibility) without permanently negative-caching transient errors.
         */
        private List<AccountLogic.Authenticator> discover(boolean d2Enabled) {
            Context ctx = context();
            if (ctx == null) return Collections.emptyList();
            boolean servingPeer = d2Enabled && PEER_CALL.get() != null;
            final long bid = servingPeer ? Binder.clearCallingIdentity() : 0L;
            try {
                if (d2Enabled && !servingPeer && Binder.getCallingUid() != android.os.Process.myUid()) {
                    // Own authenticator discovery inside a non-AccountManager D2 handler (e.g. GMS broker
                    // calling AccountManager during an inbound D2 service transaction) must run under
                    // this process's own identity rather than the remote D2 caller's Binder UID.
                    final long foreignBid = Binder.clearCallingIdentity();
                    try {
                        return discoverWithOwnIdentity(ctx, d2Enabled, false);
                    } finally {
                        Binder.restoreCallingIdentity(foreignBid);
                    }
                }
                return discoverWithOwnIdentity(ctx, d2Enabled, servingPeer);
            } finally {
                if (servingPeer) Binder.restoreCallingIdentity(bid);
            }
        }

        private List<AccountLogic.Authenticator> discoverWithOwnIdentity(Context ctx, boolean d2Enabled, boolean servingPeer) {
            PackageManager pm = ctx.getPackageManager();
            int flags = PackageManager.GET_META_DATA | PackageManager.MATCH_DIRECT_BOOT_AWARE
                    | PackageManager.MATCH_DIRECT_BOOT_UNAWARE;
            List<ResolveInfo> found = new ArrayList<>();
            try {
                List<ResolveInfo> own = pm.queryIntentServices(
                        new Intent(AccountManager.ACTION_AUTHENTICATOR_INTENT).setPackage(ctx.getPackageName()), flags);
                if (own != null && !own.isEmpty()) {
                    found.addAll(own);
                }
            } catch (RuntimeException e) {
                AdapterLog.w(TAG, "[account] authenticator query failed: " + e);
            }
            boolean queryGms = d2Enabled && !servingPeer && !"com.google.android.gms".equals(ctx.getPackageName());
            if (queryGms) {
                try {
                    List<ResolveInfo> gms = pm.queryIntentServices(
                            new Intent(AccountManager.ACTION_AUTHENTICATOR_INTENT).setPackage("com.google.android.gms"),
                            flags);
                    if (gms != null && !gms.isEmpty()) {
                        found.addAll(gms);
                    }
                } catch (RuntimeException e) {
                    AdapterLog.w(TAG, "[account] GMS authenticator query failed: " + e);
                }
            }
            List<AccountLogic.Authenticator> out = new ArrayList<>();
            List<String> types = new ArrayList<>();
            for (ResolveInfo ri : found) {
                if (ri == null || ri.serviceInfo == null) {
                    continue;
                }
                ServiceInfo si = ri.serviceInfo;
                if (si.packageName == null || si.name == null) {
                    continue;
                }
                ComponentName cn = new ComponentName(si.packageName, si.name);
                if (si.metaData == null) {
                    // Defensive: query results used to lose the caller's flags (AndroidPackageResolver.buildResolveInfo,
                    // fixed by R-ADP-055); getServiceInfo honours GET_META_DATA either way.
                    if (!mMetaDataFallbackNoted) {
                        mMetaDataFallbackNoted = true;
                        AdapterLog.w(TAG, "[account] query result without meta-data: authenticator meta-data read "
                                + "through getServiceInfo(GET_META_DATA)");
                    }
                    try {
                        si = pm.getServiceInfo(cn, flags);
                    } catch (PackageManager.NameNotFoundException | RuntimeException e) {
                        continue;
                    }
                }
                if (si == null || si.applicationInfo == null || si.packageName == null || si.name == null) {
                    continue;
                }
                AuthenticatorDescription desc = parse(pm, si);
                if (desc == null || types.contains(desc.type)) continue;
                String procName = si.processName;
                if (procName == null || procName.isEmpty()) procName = si.applicationInfo.processName;
                if (procName == null || procName.isEmpty()) procName = si.packageName;
                types.add(desc.type);
                out.add(new AccountLogic.Authenticator(desc.type, si.packageName, si.applicationInfo.uid,
                        desc.customTokens, new Info(desc, cn, procName)));
                AdapterLog.i(TAG, "[account] authenticator " + desc.type + " -> " + cn.flattenToShortString());
            }
            return Collections.unmodifiableList(out);
        }

        /** RegisteredServicesCache.parseServiceInfo + AccountAuthenticatorCache.parseServiceAttributes. */
        private AuthenticatorDescription parse(PackageManager pm, ServiceInfo si) {
            XmlResourceParser parser = null;
            try {
                parser = si.loadXmlMetaData(pm, AccountManager.AUTHENTICATOR_META_DATA_NAME);
                if (parser == null) {
                    AdapterLog.w(TAG, "[account] No " + AccountManager.AUTHENTICATOR_META_DATA_NAME + " meta-data: "
                            + si.name);
                    return null;
                }
                AttributeSet attrs = Xml.asAttributeSet(parser);
                int type;
                while ((type = parser.next()) != XmlPullParser.END_DOCUMENT && type != XmlPullParser.START_TAG) {
                }
                if (!AccountManager.AUTHENTICATOR_ATTRIBUTES_NAME.equals(parser.getName())) {
                    AdapterLog.w(TAG, "[account] Meta-data does not start with "
                            + AccountManager.AUTHENTICATOR_ATTRIBUTES_NAME + " tag: " + si.name);
                    return null;
                }
                Resources res = pm.getResourcesForApplication(si.applicationInfo);
                TypedArray sa = res.obtainAttributes(attrs, com.android.internal.R.styleable.AccountAuthenticator);
                try {
                    String accountType = sa.getString(com.android.internal.R.styleable.AccountAuthenticator_accountType);
                    int labelId = sa.getResourceId(com.android.internal.R.styleable.AccountAuthenticator_label, 0);
                    int iconId = sa.getResourceId(com.android.internal.R.styleable.AccountAuthenticator_icon, 0);
                    int smallIconId = sa.getResourceId(com.android.internal.R.styleable.AccountAuthenticator_smallIcon, 0);
                    int prefId = sa.getResourceId(
                            com.android.internal.R.styleable.AccountAuthenticator_accountPreferences, 0);
                    boolean customTokens = sa.getBoolean(
                            com.android.internal.R.styleable.AccountAuthenticator_customTokens, false);
                    if (accountType == null || accountType.isEmpty()) return null;
                    return new AuthenticatorDescription(accountType, si.packageName, labelId, iconId, smallIconId,
                            prefId, customTokens);
                } finally {
                    sa.recycle();
                }
            } catch (org.xmlpull.v1.XmlPullParserException e) {
                AdapterLog.w(TAG, "[account] malformed authenticator xml " + si.name + ": " + e);
                return null;
            } catch (Exception e) {
                AdapterLog.w(TAG, "[account] recoverable error parsing authenticator " + si.name + ": " + e);
                return null;
            } finally {
                if (parser != null) parser.close();
            }
        }

        @Override
        public List<String> accountRemovedReceivers(String packageName) {
            Context ctx = context();
            if (ctx == null) return Collections.emptyList();
            Intent intent = new Intent(AccountManager.ACTION_ACCOUNT_REMOVED);
            intent.setFlags(Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
            if (packageName != null) intent.setPackage(packageName);
            List<String> out = new ArrayList<>();
            try {
                for (ResolveInfo ri : ctx.getPackageManager().queryBroadcastReceivers(intent, 0)) {
                    String p = ri.activityInfo.applicationInfo.packageName;
                    if (!out.contains(p)) out.add(p);
                }
            } catch (RuntimeException e) {
                // none known
            }
            return out;
        }

        /** The store's files in the app's no-backup directory; null before the app context exists. */
        private AccountStoreFile storeFile() {
            Context ctx = context();
            return ctx == null ? null : new AccountStoreFile(ctx.getNoBackupFilesDir(), android.os.Process.myPid(), STORE_OPS);
        }

        @Override
        public byte[] load() {
            AccountStoreFile f = storeFile();
            return f == null ? null : f.load();
        }

        @Override
        public boolean save(byte[] data) {
            AccountStoreFile f = storeFile();
            return f != null && f.save(data);
        }

        @Override
        public long storeGeneration() {
            AccountStoreFile f = storeFile();
            return f == null ? -1 : f.storeGeneration();
        }

        @Override
        public Object lockStore() {
            AccountStoreFile f = storeFile();
            return f == null ? null : f.lockStore();
        }

        @Override
        public void unlockStore(Object token) {
            AccountStoreFile.unlockStore(token, STORE_OPS);   // released whether or not the context is there
        }

        private void deliver(Intent intent, String what) {
            int n = ActivityManagerAdapter.getInstance().deliverToOwnReceivers(intent);
            AdapterLog.i(TAG, "[account] " + what + " delivered to " + n + " registered receiver(s) of this process");
        }

        private boolean own(String packageName) {
            Context ctx = context();
            return ctx != null && ctx.getPackageName().equals(packageName);
        }

        /** notifyPackage (AMS:1024-1031). */
        @Override
        public void notifyPackage(String packageName) {
            if (!own(packageName)) return;
            Intent intent = new Intent(AccountManager.ACTION_VISIBLE_ACCOUNTS_CHANGED);
            intent.setPackage(packageName);
            intent.setFlags(Intent.FLAG_RECEIVER_REGISTERED_ONLY);
            deliver(intent, AccountManager.ACTION_VISIBLE_ACCOUNTS_CHANGED);
        }

        /** sendAccountsChangedBroadcast (AMS:217-237, 1106-1114). */
        @Override
        public void sendAccountsChanged() {
            Intent intent = new Intent(AccountManager.LOGIN_ACCOUNTS_CHANGED_ACTION);
            intent.setFlags(Intent.FLAG_RECEIVER_REGISTERED_ONLY_BEFORE_BOOT | Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
            deliver(intent, AccountManager.LOGIN_ACCOUNTS_CHANGED_ACTION);
        }

        /** sendAccountRemovedBroadcast (AMS:1116-1134). */
        @Override
        public void sendAccountRemoved(String packageName, String name, String type) {
            if (!own(packageName)) return;
            Intent intent = new Intent(AccountManager.ACTION_ACCOUNT_REMOVED);
            intent.setFlags(Intent.FLAG_RECEIVER_INCLUDE_BACKGROUND);
            intent.setPackage(packageName);
            intent.putExtra(AccountManager.KEY_ACCOUNT_NAME, name);
            intent.putExtra(AccountManager.KEY_ACCOUNT_TYPE, type);
            deliver(intent, AccountManager.ACTION_ACCOUNT_REMOVED);
        }

        /**
         * AccountManager.invalidateLocalAccountsDataCaches / UserDataCaches: the client caches (PropertyInvalidated-
         * Cache on cache_key.system_server.accounts_data / account_user_data) are inactive here -- their nonce is
         * never set without system_server, so every query reaches this service (PropertyInvalidatedCache.java:
         * 1649-1662) -- and invalidating would write that system property from the app.  Nothing to do.
         */
        @Override public void invalidateAccountsCache() { }
        @Override public void invalidateUserDataCache() { }

        /** bindToAuthenticator (AMS:5504-5548): explicit component, BIND_AUTO_CREATE; own UID only. */
        @Override
        public boolean bindAuthenticator(AccountLogic.Authenticator a, AccountLogic.Session s) {
            if (a == null || (adapter.core.GmsD2Feature.enabled() && !isLocalAuthenticatorOwner(a))) return false;
            Context ctx = context();
            if (ctx == null) return false;
            ServiceConnection conn = new ServiceConnection() {
                @Override
                public void onServiceConnected(ComponentName name, IBinder service) {
                    IAccountAuthenticator authenticator = IAccountAuthenticator.Stub.asInterface(service);
                    CALLS.execute(() -> s.connected(authenticator, new AuthResponse(s)));
                }

                @Override
                public void onServiceDisconnected(ComponentName name) {
                    runWithSessionPeer(s, s::disconnected);
                }

                @Override
                public void onNullBinding(ComponentName name) {
                    runWithSessionPeer(s, s::disconnected);
                }
            };
            Intent intent = new Intent(AccountManager.ACTION_AUTHENTICATOR_INTENT);
            intent.setComponent(((Info) a.info).component);
            PeerCallContext peer = PEER_CALL.get();
            if (peer != null) {
                SESSION_PEERS.put(s, peer);
            }
            mBindings.put(s, conn);
            boolean clearIdentity = adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() != null;
            final long bid = clearIdentity ? Binder.clearCallingIdentity() : 0L;
            final boolean clearForeign = !clearIdentity && inForeignD2ServiceCall();
            final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
            boolean bound;
            try {
                try {
                    bound = ctx.bindService(intent, conn, Context.BIND_AUTO_CREATE);
                } catch (RuntimeException e) {
                    AdapterLog.w(TAG, "[account] bindService to " + intent.getComponent() + " failed: " + e);
                    bound = false;
                }
                if (!bound) {
                    mBindings.remove(s);
                    SESSION_PEERS.remove(s);
                    try {
                        ctx.unbindService(conn);
                    } catch (RuntimeException e) {
                        // never bound
                    }
                    return false;
                }
                return true;
            } finally {
                if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
                if (clearIdentity) Binder.restoreCallingIdentity(bid);
            }
        }

        @Override
        public void unbindAuthenticator(AccountLogic.Session s) {
            // Keep s -> peer in WeakHashMap SESSION_PEERS so any queued CALLS task or late AuthResponse callback
            // arriving after unbind/timeout still retains verified PEER_CALL; entry is GC-collected once s is dead.
            ServiceConnection conn = mBindings.remove(s);
            Context ctx = context();
            if (conn != null && ctx != null) {
                boolean clearIdentity = adapter.core.GmsD2Feature.enabled() && PEER_CALL.get() != null;
                final long bid = clearIdentity ? Binder.clearCallingIdentity() : 0L;
                final boolean clearForeign = !clearIdentity && inForeignD2ServiceCall();
                final long foreignBid = clearForeign ? Binder.clearCallingIdentity() : 0L;
                try {
                    ctx.unbindService(conn);
                } catch (RuntimeException e) {
                    AdapterLog.w(TAG, "[account] unbindService: " + e);
                } finally {
                    if (clearForeign) Binder.restoreCallingIdentity(foreignBid);
                    if (clearIdentity) Binder.restoreCallingIdentity(bid);
                }
            }
        }

        @Override
        public void scheduleTimeout(AccountLogic.Session s) {
            mTimeouts.put(s, TIMEOUTS.schedule(() -> {
                mTimeouts.remove(s);
                runWithSessionPeer(s, s::onTimedOut);
            }, TIMEOUT_DELAY_MS, TimeUnit.MILLISECONDS));
        }

        @Override
        public void cancelTimeout(AccountLogic.Session s) {
            ScheduledFuture<?> f = mTimeouts.remove(s);
            if (f != null) f.cancel(false);
        }

        private final java.util.Set<String> mSaid = java.util.Collections.synchronizedSet(new java.util.HashSet<>());

        @Override
        public void logPartial(String message) {
            if (mSaid.add(message)) AdapterLog.w(TAG, message);
        }
    }

    /**
     * M4-04 B1 server-side D2 Kind.ACCOUNT endpoint.
     * Enforces:
     *  1. Per-RPC re-verification of GmsD2Feature.enabled() and caller BmsInstallationIdentity.
     *  2. ThreadLocal<PeerCallContext> bound and restored/removed in finally.
     *  3. Strict 14-method whitelist; all 32 owner-only / write / secret / visibility / listener
     *     methods throw SecurityException unconditionally.
     *  4. Cross-user rejection and opPackageName == verifiedPkg validation.
     */
    private final class D2AccountEndpoint extends IAccountManager.Stub {
        private final PeerCallContext mPeer;

        D2AccountEndpoint(PeerCallContext peer) {
            mPeer = peer;
        }

        private void requireEnabledAndCurrentPeer() {
            if (!adapter.core.GmsD2Feature.enabled()) {
                throw new SecurityException("D2 account bridge disabled");
            }
            if (mPeer.userId != UserHandle.myUserId()) {
                throw new SecurityException("Cross-user D2 account request denied");
            }
            adapter.packagemanager.BmsInstallationIdentity current = mHost.installedIdentity(mPeer.uid, mPeer.verifiedPkg);
            if (current == null) {
                throw new SecurityException("D2 account caller BMS identity unavailable");
            }
            mPeer.identity.requireSame(current);
            if (!adapter.core.GmsD2Feature.enabled()) {
                throw new SecurityException("D2 account bridge disabled");
            }
        }

        private void requireSameUser(int userId) {
            if (userId != mPeer.userId || mPeer.userId != UserHandle.myUserId()) {
                throw new SecurityException("Cross-user D2 account request denied");
            }
        }

        private String verifyOpPackage(String opPackageName) {
            if (opPackageName == null || !opPackageName.equals(mPeer.verifiedPkg)) {
                throw new SecurityException("D2 opPackageName mismatch: " + opPackageName + " != " + mPeer.verifiedPkg);
            }
            return mPeer.verifiedPkg;
        }

        private SecurityException deny(String op) {
            AdapterLog.w(TAG, "[account-d2] DENIED owner-only op=" + op + " caller=" + mPeer.verifiedPkg
                    + " uid=" + mPeer.uid);
            return new SecurityException("Cross-process account operation denied: " + op);
        }

        private <T> T runAsPeer(java.util.function.Supplier<T> body) {
            requireEnabledAndCurrentPeer();
            PeerCallContext prev = PEER_CALL.get();
            PEER_CALL.set(mPeer);
            try {
                return body.get();
            } finally {
                if (prev == null) PEER_CALL.remove();
                else PEER_CALL.set(prev);
            }
        }

        private void runAsPeerVoid(Runnable body) {
            requireEnabledAndCurrentPeer();
            PeerCallContext prev = PEER_CALL.get();
            PEER_CALL.set(mPeer);
            try {
                body.run();
            } finally {
                if (prev == null) PEER_CALL.remove();
                else PEER_CALL.set(prev);
            }
        }

        // --- Whitelisted read-only list & features (6) ---

        @Override
        public AuthenticatorDescription[] getAuthenticatorTypes(int userId) {
            requireSameUser(userId);
            return runAsPeer(() -> AccountManagerAdapter.this.getAuthenticatorTypes(userId));
        }

        @Override
        public Account[] getAccountsAsUser(String accountType, int userId, String opPackageName) {
            requireSameUser(userId);
            String pkg = verifyOpPackage(opPackageName);
            return runAsPeer(() -> AccountManagerAdapter.this.getAccountsAsUser(accountType, userId, pkg));
        }

        @Override
        public Account[] getAccountsByTypeForPackage(String type, String packageName, String opPackageName) {
            String pkg = verifyOpPackage(opPackageName);
            if (!pkg.equals(packageName)) {
                throw new SecurityException("Cross-process getAccountsByTypeForPackage only allowed for own package");
            }
            return runAsPeer(() -> AccountManagerAdapter.this.getAccountsByTypeForPackage(type, pkg, pkg));
        }

        @Override
        public void hasFeatures(IAccountManagerResponse response, Account account, String[] features, int userId,
                String opPackageName) {
            requireSameUser(userId);
            String pkg = verifyOpPackage(opPackageName);
            runAsPeerVoid(() -> AccountManagerAdapter.this.hasFeatures(response, account, features, userId, pkg));
        }

        @Override
        public void getAccountByTypeAndFeatures(IAccountManagerResponse response, String accountType, String[] features,
                String opPackageName) {
            String pkg = verifyOpPackage(opPackageName);
            runAsPeerVoid(() -> AccountManagerAdapter.this.getAccountByTypeAndFeatures(response, accountType, features, pkg));
        }

        @Override
        public void getAccountsByFeatures(IAccountManagerResponse response, String accountType, String[] features,
                String opPackageName) {
            String pkg = verifyOpPackage(opPackageName);
            runAsPeerVoid(() -> AccountManagerAdapter.this.getAccountsByFeatures(response, accountType, features, pkg));
        }

        // --- Whitelisted token & auth session (8) ---

        @Override
        public void getAuthToken(IAccountManagerResponse response, Account account, String authTokenType,
                boolean notifyOnAuthFailure, boolean expectActivityLaunch, Bundle options) {
            runAsPeerVoid(() -> AccountManagerAdapter.this.getAuthToken(
                    response, account, authTokenType, notifyOnAuthFailure, expectActivityLaunch, options));
        }

        @Override
        public void invalidateAuthToken(String accountType, String authToken) {
            runAsPeerVoid(() -> mLogic.invalidateAuthTokenForCaller(accountType, authToken, mPeer.verifiedPkg));
        }

        @Override
        public void addAccount(IAccountManagerResponse response, String accountType, String authTokenType,
                String[] requiredFeatures, boolean expectActivityLaunch, Bundle options) {
            runAsPeerVoid(() -> AccountManagerAdapter.this.addAccount(
                    response, accountType, authTokenType, requiredFeatures, expectActivityLaunch, options));
        }

        @Override
        public void addAccountAsUser(IAccountManagerResponse response, String accountType, String authTokenType,
                String[] requiredFeatures, boolean expectActivityLaunch, Bundle options, int userId) {
            requireSameUser(userId);
            runAsPeerVoid(() -> AccountManagerAdapter.this.addAccountAsUser(
                    response, accountType, authTokenType, requiredFeatures, expectActivityLaunch, options, userId));
        }

        @Override
        public void updateCredentials(IAccountManagerResponse response, Account account, String authTokenType,
                boolean expectActivityLaunch, Bundle options) {
            runAsPeerVoid(() -> AccountManagerAdapter.this.updateCredentials(
                    response, account, authTokenType, expectActivityLaunch, options));
        }

        @Override
        public void confirmCredentialsAsUser(IAccountManagerResponse response, Account account, Bundle options,
                boolean expectActivityLaunch, int userId) {
            requireSameUser(userId);
            runAsPeerVoid(() -> AccountManagerAdapter.this.confirmCredentialsAsUser(
                    response, account, options, expectActivityLaunch, userId));
        }

        @Override
        public void startAddAccountSession(IAccountManagerResponse response, String accountType, String authTokenType,
                String[] requiredFeatures, boolean expectActivityLaunch, Bundle options) {
            runAsPeerVoid(() -> AccountManagerAdapter.this.startAddAccountSession(
                    response, accountType, authTokenType, requiredFeatures, expectActivityLaunch, options));
        }

        @Override
        public void finishSessionAsUser(IAccountManagerResponse response, Bundle sessionBundle,
                boolean expectActivityLaunch, Bundle appInfo, int userId) {
            requireSameUser(userId);
            runAsPeerVoid(() -> AccountManagerAdapter.this.finishSessionAsUser(
                    response, sessionBundle, expectActivityLaunch, appInfo, userId));
        }

        // --- Strictly DENIED owner-only / privileged methods (32) ---

        @Override public String getPassword(Account account) { throw deny("getPassword"); }
        @Override public String getUserData(Account account, String key) { throw deny("getUserData"); }
        @Override public Account[] getAccountsForPackage(String packageName, int uid, String opPackageName) { throw deny("getAccountsForPackage"); }
        @Override public boolean addAccountExplicitly(Account account, String password, Bundle extras, String opPackageName) { throw deny("addAccountExplicitly"); }
        @Override public void removeAccountAsUser(IAccountManagerResponse response, Account account, boolean expectActivityLaunch, int userId) { throw deny("removeAccountAsUser"); }
        @Override public boolean removeAccountExplicitly(Account account) { throw deny("removeAccountExplicitly"); }
        @Override public void copyAccountToUser(IAccountManagerResponse response, Account account, int userFrom, int userTo) { throw deny("copyAccountToUser"); }
        @Override public String peekAuthToken(Account account, String authTokenType) { throw deny("peekAuthToken"); }
        @Override public void setAuthToken(Account account, String authTokenType, String authToken) { throw deny("setAuthToken"); }
        @Override public void setPassword(Account account, String password) { throw deny("setPassword"); }
        @Override public void clearPassword(Account account) { throw deny("clearPassword"); }
        @Override public void setUserData(Account account, String key, String value) { throw deny("setUserData"); }
        @Override public void updateAppPermission(Account account, String authTokenType, int uid, boolean value) { throw deny("updateAppPermission"); }
        @Override public void editProperties(IAccountManagerResponse response, String accountType, boolean expectActivityLaunch) { throw deny("editProperties"); }
        @Override public boolean accountAuthenticated(Account account) { throw deny("accountAuthenticated"); }
        @Override public void getAuthTokenLabel(IAccountManagerResponse response, String accountType, String authTokenType) { throw deny("getAuthTokenLabel"); }
        @Override public void addSharedAccountsFromParentUser(int parentUserId, int userId, String opPackageName) { throw deny("addSharedAccountsFromParentUser"); }
        @Override public void renameAccount(IAccountManagerResponse response, Account accountToRename, String newName) { throw deny("renameAccount"); }
        @Override public String getPreviousName(Account account) { throw deny("getPreviousName"); }
        @Override public void startUpdateCredentialsSession(IAccountManagerResponse response, Account account, String authTokenType, boolean expectActivityLaunch, Bundle loginOptions) { throw deny("startUpdateCredentialsSession"); }
        @Override public boolean someUserHasAccount(Account account) { throw deny("someUserHasAccount"); }
        @Override public void isCredentialsUpdateSuggested(IAccountManagerResponse response, Account account, String statusToken) { throw deny("isCredentialsUpdateSuggested"); }
        @Override @SuppressWarnings("rawtypes") public Map getPackagesAndVisibilityForAccount(Account account) { throw deny("getPackagesAndVisibilityForAccount"); }
        @Override @SuppressWarnings("rawtypes") public boolean addAccountExplicitlyWithVisibility(Account account, String password, Bundle extras, Map visibility, String opPackageName) { throw deny("addAccountExplicitlyWithVisibility"); }
        @Override public boolean setAccountVisibility(Account a, String packageName, int newVisibility) { throw deny("setAccountVisibility"); }
        @Override public int getAccountVisibility(Account a, String packageName) { throw deny("getAccountVisibility"); }
        @Override @SuppressWarnings("rawtypes") public Map getAccountsAndVisibilityForPackage(String packageName, String accountType) { throw deny("getAccountsAndVisibilityForPackage"); }
        @Override public void registerAccountListener(String[] accountTypes, String opPackageName) { throw deny("registerAccountListener"); }
        @Override public void unregisterAccountListener(String[] accountTypes, String opPackageName) { throw deny("unregisterAccountListener"); }
        @Override public boolean hasAccountAccess(Account account, String packageName, UserHandle userHandle) { throw deny("hasAccountAccess"); }
        @Override public IntentSender createRequestAccountAccessIntentSenderAsUser(Account account, String packageName, UserHandle userHandle) { throw deny("createRequestAccountAccessIntentSenderAsUser"); }
        @Override public void onAccountAccessed(String token) { throw deny("onAccountAccessed"); }
    }
}
