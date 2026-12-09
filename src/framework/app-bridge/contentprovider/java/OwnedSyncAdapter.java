/*
 * Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0
 * Local execution follows AOSP 17 AbstractThreadedSyncAdapter and the scoped
 * M4-03 UID ruling. Westlake 0a3380bafc13cd60c50594b1c57cd4e77c9a5568
 * (Apache-2.0) informed the local-object approach; cancellation/ownership are rewritten.
 */
package adapter.contentprovider;

import android.accounts.Account;
import android.app.ActivityThread;
import android.content.AbstractThreadedSyncAdapter;
import android.content.ComponentName;
import android.content.ContentProviderClient;
import android.content.ContentResolver;
import android.content.Context;
import android.content.ISyncContext;
import android.content.ServiceConnection;
import android.content.SyncResult;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.content.res.Resources;
import android.content.res.XmlResourceParser;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Process;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import org.xmlpull.v1.XmlPullParser;

/** Drives only an app's own real, local AbstractThreadedSyncAdapter. Never calls startSync as a fake system UID. */
public final class OwnedSyncAdapter implements AutoCloseable {
    public interface Access {
        void requireCurrent(ServiceInfo service);
        void requireAccount(Account account, String authority);
        int syncable(Account account, String authority);
        /** Must recheck this cancellation/absolute deadline inside the store's final commit guard. */
        void setSyncable(Account account, String authority, int value, OwnSyncThreads.Cancellation cancellation);
    }
    private static final String TARGET = "UNSUPPORTED_SYNC_ADAPTER_TARGET";
    private static final String CROSS_UID = "UNSUPPORTED_CROSS_UID_SYNC_SCHEDULER";
    private static final String ANDROID_NS = "http://schemas.android.com/apk/res/android";

    public static final class Bound implements AutoCloseable {
        private final Context context;
        private final ServiceConnection connection;
        private final AbstractThreadedSyncAdapter adapter;
        private final ServiceInfo service;
        private final Access access;
        private final String authority;
        private final String accountType;
        private final boolean autoInitialize;
        private final boolean parallel;
        private final AtomicBoolean closed = new AtomicBoolean();
        private volatile boolean disconnected;
        private Throwable cleanupFailure;
        private Bound(Context context, ServiceConnection connection, AbstractThreadedSyncAdapter adapter,
                ServiceInfo service, Access access, String authority, String accountType,
                boolean autoInitialize, boolean parallel) {
            this.context=context; this.connection=connection; this.adapter=adapter; this.service=service;
            this.access=access; this.authority=authority; this.accountType=accountType;
            this.autoInitialize=autoInitialize; this.parallel=parallel;
        }
        public void disconnected() { disconnected = true; }
        private void admit(Account account, String authority) {
            if (closed.get() || disconnected) throw new IllegalStateException("SYNC_SERVICE_DISCONNECTED");
            access.requireCurrent(service);
            if (!this.authority.equals(authority) || !accountType.equals(account.type)) {
                throw new SecurityException("Account/authority is not declared by this adapter");
            }
            access.requireAccount(account, authority);
        }
        @Override public synchronized void close() {
            if (closed.get()) {
                if (cleanupFailure != null) throw new IllegalStateException("SYNC_BINDING_CLEANUP_UNVERIFIED", cleanupFailure);
                return;
            }
            closed.set(true);
            try { context.unbindService(connection); }
            catch (RuntimeException | Error failure) { cleanupFailure = failure; throw failure; }
        }
    }

    /** Takes ownership of the already successful bind, including rejection cleanup. */
    public static Bound inspect(Context context, ComponentName component, IBinder binder,
            ServiceConnection connection, Access access) {
        Objects.requireNonNull(context); Objects.requireNonNull(connection);
        boolean accepted = false;
        try {
            Objects.requireNonNull(access);
            ServiceInfo info = context.getPackageManager().getServiceInfo(component, PackageManager.GET_META_DATA);
            if (info.applicationInfo == null || info.applicationInfo.uid != Process.myUid()) {
                throw new UnsupportedOperationException(CROSS_UID);
            }
            String process = info.processName == null || info.processName.isEmpty() ? info.packageName : info.processName;
            if (!context.getPackageName().equals(info.packageName)
                    || !info.packageName.equals(ActivityThread.currentPackageName())
                    || !process.equals(ActivityThread.currentProcessName()) || !info.enabled || !info.applicationInfo.enabled) {
                throw new UnsupportedOperationException(TARGET);
            }
            access.requireCurrent(info);
            Class<?> localBinder = Class.forName("android.content.AbstractThreadedSyncAdapter$ISyncAdapterImpl",
                    false, AbstractThreadedSyncAdapter.class.getClassLoader());
            if (binder == null || binder.getClass() != localBinder) throw new UnsupportedOperationException(TARGET);
            Field outer = localBinder.getDeclaredField("this$0"); outer.setAccessible(true);
            Object value = outer.get(binder);
            if (!(value instanceof AbstractThreadedSyncAdapter)) throw new UnsupportedOperationException(TARGET);
            AbstractThreadedSyncAdapter adapter = (AbstractThreadedSyncAdapter) value;
            if (!info.packageName.equals(adapter.getContext().getPackageName())
                    || adapter.getContext().getApplicationInfo().uid != Process.myUid()) {
                throw new UnsupportedOperationException(TARGET);
            }
            Field init = AbstractThreadedSyncAdapter.class.getDeclaredField("mAutoInitialize"); init.setAccessible(true);
            Field parallel = AbstractThreadedSyncAdapter.class.getDeclaredField("mAllowParallelSyncs"); parallel.setAccessible(true);
            String[] metadata = metadata(context, info);
            Bound result = new Bound(context, connection, adapter, info, access, metadata[0], metadata[1],
                    init.getBoolean(adapter), parallel.getBoolean(adapter));
            accepted = true;
            return result;
        } catch (ReflectiveOperationException | PackageManager.NameNotFoundException failure) {
            throw new UnsupportedOperationException(TARGET, failure);
        } finally { if (!accepted) context.unbindService(connection); }
    }

    private static String[] metadata(Context context, ServiceInfo info) {
        try (XmlResourceParser parser = info.loadXmlMetaData(context.getPackageManager(), "android.content.SyncAdapter")) {
            if (parser == null) throw new UnsupportedOperationException(TARGET);
            Resources resources = context.getPackageManager().getResourcesForApplication(info.applicationInfo);
            while (parser.next() != XmlPullParser.END_DOCUMENT) {
                if (parser.getEventType() != XmlPullParser.START_TAG) continue;
                if (!"sync-adapter".equals(parser.getName())) throw new UnsupportedOperationException(TARGET);
                String authority = attribute(parser, resources, "contentAuthority");
                String accountType = attribute(parser, resources, "accountType");
                if (authority == null || authority.isEmpty() || accountType == null || accountType.isEmpty()) {
                    throw new UnsupportedOperationException(TARGET);
                }
                return new String[] {authority, accountType};
            }
        } catch (Exception failure) { throw new UnsupportedOperationException(TARGET, failure); }
        throw new UnsupportedOperationException(TARGET);
    }
    private static String attribute(XmlResourceParser parser, Resources resources, String name) {
        int resource = parser.getAttributeResourceValue(ANDROID_NS, name, 0);
        return resource == 0 ? parser.getAttributeValue(ANDROID_NS, name) : resources.getString(resource);
    }

    public static final class Submission {
        public final OwnSyncThreads.Ticket<SyncResult> ticket;
        private final Bound bound;
        private final ISyncContext callback;
        public volatile boolean cancelled;
        public volatile boolean physicalExitVerified;
        public volatile boolean finishAttempted;
        public volatile boolean finishReturned;
        public volatile String failure;
        private OwnSyncThreads.Ticket<Boolean> completion;
        private boolean handled;
        private Submission(OwnSyncThreads.Ticket<SyncResult> ticket, Bound bound, ISyncContext callback) {
            this.ticket=ticket; this.bound=bound; this.callback=callback;
        }
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final OwnSyncThreads threads;
    private final OwnSyncThreads callbacks;
    private int reserved;
    private final ScheduledExecutorService monitor;
    private final List<Submission> submissions = new ArrayList<>();
    private volatile boolean closed;
    public OwnedSyncAdapter(long deadlineMillis, long graceMillis) {
        threads = new OwnSyncThreads(16, TimeUnit.MILLISECONDS.toNanos(deadlineMillis),
                TimeUnit.MILLISECONDS.toNanos(graceMillis), System::nanoTime);
        callbacks = new OwnSyncThreads(16, TimeUnit.MILLISECONDS.toNanos(deadlineMillis),
                TimeUnit.MILLISECONDS.toNanos(graceMillis), System::nanoTime);
        monitor = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread thread = new Thread(r, "nhp-local-sync-observer"); thread.setDaemon(true); return thread;
        });
        monitor.scheduleWithFixedDelay(this::poll, 0, 10, TimeUnit.MILLISECONDS);
    }

    public Submission submit(Bound bound, Account account, String authority, Bundle supplied, ISyncContext callback) {
        Objects.requireNonNull(bound); Objects.requireNonNull(account); Objects.requireNonNull(callback);
        boolean accepted = false;
        boolean reservedSlot = false;
        try {
            synchronized (submissions) {
                if (closed) throw new IllegalStateException("Local sync executor closed");
                if (reserved >= 32) throw new java.util.concurrent.RejectedExecutionException("Sync completion capacity reached");
                reserved++;
                reservedSlot = true;
            }
            Bundle extras = supplied == null ? new Bundle() : new Bundle(supplied);
            ContentResolver.validateSyncExtrasBundle(extras);
            bound.admit(account, authority);
            OwnSyncThreads.Ticket<SyncResult> ticket = threads.submit(bound.adapter, account, bound.parallel,
                    new OwnSyncThreads.Work<SyncResult>() {
                @Override public OwnSyncThreads.Outcome<SyncResult> run(OwnSyncThreads.Cancellation cancellation) throws Exception {
                    Process.setThreadPriority(Process.THREAD_PRIORITY_BACKGROUND);
                    ContentProviderClient provider = null;
                    SyncResult result = new SyncResult();
                    try {
                        bound.admit(account, authority);
                        cancellation.check();
                        if (bound.access.syncable(account, authority) < 0 && !unsyncable(bound.adapter, cancellation)) {
                            return OwnSyncThreads.Outcome.deferred();
                        }
                        cancellation.check();
                        if (bound.autoInitialize && extras.getBoolean(ContentResolver.SYNC_EXTRAS_INITIALIZE, false)) {
                            try {
                                if (bound.access.syncable(account, authority) < 0) {
                                    cancellation.check();
                                    bound.access.setSyncable(account, authority, 1, cancellation);
                                }
                            } catch (RuntimeException settingFailure) {
                                result.databaseError = true;
                                return OwnSyncThreads.Outcome.failed(result, settingFailure);
                            }
                        } else {
                            try {
                                provider = bound.adapter.getContext().getContentResolver().acquireContentProviderClient(authority);
                                if (provider == null) result.databaseError = true;
                                else { cancellation.check(); bound.adapter.onPerformSync(account, extras, authority, provider, result); }
                            } catch (SecurityException denied) {
                                result.databaseError = true;
                                bound.adapter.onSecurityException(account, extras, authority, result);
                            }
                        }
                        cancellation.check();
                        bound.admit(account, authority);
                        return result.hasError() ? OwnSyncThreads.Outcome.failed(result, null) : OwnSyncThreads.Outcome.completed(result);
                    } finally {
                        try { if (provider != null) provider.close(); }
                        finally { bound.close(); }
                    }
                }
                @Override public void afterExit() { bound.close(); }
                @Override public void cancel(Thread ownedThread) {
                    // The local path never populated AOSP's mSyncThreads. Always identify our actual thread.
                    try { bound.adapter.onSyncCanceled(ownedThread); }
                    finally { ownedThread.interrupt(); }
                }
            });
            Submission submission = new Submission(ticket, bound, callback);
            synchronized (submissions) { submissions.add(submission); }
            if (ticket.isDone()) bound.close(); // duplicate requests did not start a worker
            accepted = true;
            return submission;
        } finally {
            if (!accepted) {
                if (reservedSlot) synchronized (submissions) { reserved--; }
                bound.close();
            }
        }
    }

    private boolean unsyncable(AbstractThreadedSyncAdapter adapter, OwnSyncThreads.Cancellation cancellation)
            throws InterruptedException {
        CountDownLatch done = new CountDownLatch(1); AtomicBoolean answer = new AtomicBoolean();
        if (!main.post(() -> {
            try {
                if (!cancellation.isCancelled()) {
                    try { answer.set(adapter.onUnsyncableAccount()); }
                    catch (RuntimeException failure) { answer.set(true); } // AOSP17 handleOnUnsyncableAccount
                }
            } finally { done.countDown(); }
        })) throw new IllegalStateException("Main-thread sync admission unavailable");
        // If main is already executing application code, retain the actual worker/key until it returns.
        while (true) {
            try { done.await(); break; }
            catch (InterruptedException cancelled) { /* Tracker retains the cancellation flag and bounded UNKNOWN. */ }
        }
        cancellation.check();
        return answer.get();
    }

    public void cancel(Submission submission) {
        submission.cancelled = true;
        threads.cancel(submission.ticket);
        synchronized (submissions) {
            if (submission.completion != null) callbacks.cancel(submission.completion);
        }
    }
    private void poll() {
        // Never execute application callbacks on this single monitoring thread.
        threads.poll();
        callbacks.poll();
        synchronized (submissions) {
            java.util.Iterator<Submission> iterator = submissions.iterator();
            while (iterator.hasNext()) {
                Submission submission = iterator.next();
                if (submission.ticket.cleanupFailure() != null) submission.failure = "SYNC_BINDING_CLEANUP_UNVERIFIED";
                if (submission.bound.disconnected) {
                    submission.failure = "SYNC_SERVICE_DISCONNECTED";
                    threads.cancel(submission.ticket);
                }
                if (!submission.ticket.isDone()) continue;
                if (!submission.handled) {
                    submission.handled = true;
                    dispatchCompletion(submission);
                }
                if (submission.completion != null && submission.completion.isDone()) {
                    try {
                        OwnSyncThreads.Outcome<Boolean> outcome = submission.completion.await(0, TimeUnit.MILLISECONDS);
                        if (outcome.state != OwnSyncThreads.State.SUCCEEDED) {
                            submission.failure = "SYNC_COMPLETION_" + outcome.state;
                        }
                    } catch (Exception failure) { submission.failure = failure.getClass().getName(); }
                }
                if (!threads.isActive(submission.ticket)
                        && (submission.completion == null || !callbacks.isActive(submission.completion))) {
                    submission.physicalExitVerified = submission.ticket.cleanupFailure() == null;
                    iterator.remove();
                    reserved--;
                }
            }
            if (closed && reserved == 0 && unverifiedActiveTasks() == 0) monitor.shutdown();
        }
    }
    private void dispatchCompletion(Submission submission) {
        try {
            OwnSyncThreads.Outcome<SyncResult> outcome = submission.ticket.await(0, TimeUnit.MILLISECONDS);
            SyncResult result = outcome.state == OwnSyncThreads.State.ALREADY_IN_PROGRESS
                    ? SyncResult.ALREADY_IN_PROGRESS : outcome.result;
            if (closed || submission.cancelled || submission.failure != null || result == null
                    || (outcome.state != OwnSyncThreads.State.SUCCEEDED
                        && outcome.state != OwnSyncThreads.State.FAILED
                        && outcome.state != OwnSyncThreads.State.ALREADY_IN_PROGRESS)) return;
            submission.completion = callbacks.submit(submission, submission, false,
                    new OwnSyncCompletion<>(() -> closed || submission.cancelled || submission.bound.disconnected,
                            () -> submission.bound.access.requireCurrent(submission.bound.service), result, value -> {
                                submission.finishAttempted = true;
                                submission.callback.onFinished(value);
                                submission.finishReturned = true;
                            }));
        } catch (Throwable failure) { submission.failure = failure.getClass().getName(); }
    }
    public int unverifiedActiveTasks() { return threads.activeCount() + callbacks.activeCount(); }
    @Override public void close() {
        synchronized (submissions) { closed = true; }
        threads.close();
        callbacks.close();
        poll();
        // Keep observing grace-expired owned threads; their keys remain reserved until real exit.
        synchronized (submissions) {
            if (reserved == 0 && unverifiedActiveTasks() == 0) monitor.shutdown();
        }
    }
}
