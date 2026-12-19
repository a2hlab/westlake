#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host behavioral, concurrency, and single-gate mutation tests for PR-G4 (Card P27-M401-D2-SESSION-QUOTA / 790dae0d).

Covers DQ1-DQ8 on real D2RemoteServiceBindings.ServerSessionPool, D2RemoteServiceBindings.listen/start,
D2SocketTransport.accept/Cleanup, D2Channel idle tracking, and real dormant GmsD2Feature.java:
  - DQ1: Single client UID hard-capped at MAX_SESSIONS_PER_UID (16), never exhausts global pool (64); UID2 succeeds.
  - DQ2: Single client UID hard-capped at MAX_HANDSHAKES_PER_UID (4); UID2 handshakes succeed without starvation.
  - DQ3: Failed handshakes (IOException/EOF/SecurityException) release both active & handshake slots to 0 (idempotent).
  - DQ4: Client close, dead-channel reaping, and idle (>30s) reclamation allow full slot reuse without leaks.
  - DQ5: 3-4 concurrent apps (3x12=36 > old 16, up to 4x16=64) succeed with zero starvation; 65th rejected until idle/closed.
  - DQ6: Quota keyed strictly by kernel SO_PEERCRED.uid in listen() (spoofed package names cannot bypass).
  - DQ7: Unverified/denied peer rejected by D2SocketTransport.accept, slot + handshake released, onActivated invoked on valid accept.
  - DQ8: GmsD2Feature.enabled() == false default-OFF zero-change proof + Cleanup.CAPACITY == 128.

Run:
  python3 tool/tests/host_p27_d2_session_quota_test.py
  python3 tool/tests/host_p27_d2_session_quota_test.py --selftest-mutations
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
if '--source-root' in sys.argv:
    ROOT = Path(sys.argv[sys.argv.index('--source-root') + 1]).resolve()

BIND = 'src/framework/app-bridge/activity/java/D2RemoteServiceBindings.java'
TRANS = 'src/framework/app-bridge/activity/java/D2SocketTransport.java'
CHAN = 'src/framework/app-bridge/activity/java/D2Channel.java'
FRAME = 'src/framework/app-bridge/activity/java/D2Frame.java'
ROUTER = 'src/framework/app-bridge/activity/java/D2ServiceRouter.java'
D2FEAT = 'src/framework/app-bridge/core/java/GmsD2Feature.java'

MUTANTS = [
    ('M01_dq_drop_per_uid_cap', BIND,
     '                    if (uidCount >= maxPerUid) {\n'
     '                        Slot victim = claimOldestIdleLocked(peerUid, nowNanos);',
     '                    if (false && uidCount >= maxPerUid) {\n'
     '                        Slot victim = claimOldestIdleLocked(peerUid, nowNanos);'),
    ('M02_dq_drop_per_uid_handshake_cap', BIND,
     '                    if (uidHandshakes >= maxHandshakesPerUid) {\n'
     '                        return null;\n'
     '                    }',
     '                    if (false && uidHandshakes >= maxHandshakesPerUid) {\n'
     '                        return null;\n'
     '                    }'),
    ('M03_dq_leak_handshake_on_release', BIND,
     '        void release(Slot slot) {\n'
     '            if (slot == null) return;\n'
     '            synchronized (active) {\n'
     '                endHandshake(slot);',
     '        void release(Slot slot) {\n'
     '            if (slot == null) return;\n'
     '            synchronized (active) {'),
    ('M04_dq_drop_release_remove', BIND,
     '                if (!slot.activeRemoved) {\n'
     '                    slot.activeRemoved = true;\n'
     '                    active.remove(slot);\n'
     '                }',
     '                if (!slot.activeRemoved) {\n'
     '                    slot.activeRemoved = true;\n'
     '                }'),
    ('M05_dq_drop_dead_reap', BIND,
     '                        if (s.released.get() || (ch != null && !ch.isAlive())) {\n'
     '                            s.released.set(true);',
     '                        if (s.released.get() || (false && ch != null && !ch.isAlive())) {\n'
     '                            s.released.set(true);'),
    ('M06_dq_drop_idle_reclaim', BIND,
     '                if (ch != null && ch.isIdle(nowNanos, idleReclaimNanos)) {',
     '                if (false && ch != null && ch.isIdle(nowNanos, idleReclaimNanos)) {'),
    ('M07_dq_revert_max_sessions_16', BIND,
     '    static final int MAX_SERVER_SESSIONS = 64;',
     '    static final int MAX_SERVER_SESSIONS = 16;'),
    ('M08_dq_ignore_peer_uid_in_listen', BIND,
     '                try {\n'
     '                    peerUid = accepted.peer().uid;\n'
     '                } catch (IOException | RuntimeException | LinkageError unreadable) {',
     '                try {\n'
     '                    peerUid = accepted.peer().uid * 0;\n'
     '                } catch (IOException | RuntimeException | LinkageError unreadable) {'),
    ('M09_dq_drop_on_activated', TRANS,
     '            if (onActivated != null) onActivated.accept(channel);\n'
     '            admission = null;',
     '            admission = null;'),
    ('M10_dq_revert_cleanup_cap_32', TRANS,
     '        static final int CAPACITY = 128; // 2 * D2RemoteServiceBindings.MAX_SERVER_SESSIONS (verified by host test)',
     '        static final int CAPACITY = 32;'),
    ('M11_dq_revert_handshake_queue_cap', BIND,
     '    static final int HANDSHAKE_QUEUE_CAPACITY = 16;',
     '    static final int HANDSHAKE_QUEUE_CAPACITY = 8;'),
    ('M12_dq_drop_listen_peer_runtime_catch', BIND,
     '                } catch (IOException | RuntimeException | LinkageError unreadable) {\n'
     '                    accepted.close();\n'
     '                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n'
     '                    continue;\n'
     '                }',
     '                } catch (IOException unreadable) {\n'
     '                    accepted.close();\n'
     '                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n'
     '                    continue;\n'
     '                }'),
    ('M13_dq_drop_listen_end_handshake', BIND,
     '        } finally {\n'
     '            if (sessions != null) sessions.endHandshake(slot);\n'
     '            if (!handedOff) {',
     '        } finally {\n'
     '            if (!handedOff) {'),
    ('M14_dq_drop_evicted_close', BIND,
     '                                ch.close();\n'
     '                            } catch (RuntimeException closeError) {\n'
     '                                AdapterLog.w(TAG, "D2 evicted channel close failed: " + closeError);',
     '                                // evicted close omitted\n'
     '                            } catch (RuntimeException closeError) {\n'
     '                                AdapterLog.w(TAG, "D2 evicted channel close failed: " + closeError);'),
    ('M15_dq_drop_heaviest_uid_reclaim', BIND,
     '                    if (active.size() >= maxTotal) {\n'
     '                        Slot victim = claimOldestIdleHeaviestUidLocked(nowNanos);',
     '                    if (active.size() >= maxTotal) {\n'
     '                        Slot victim = null;'),
    ('M16_dq_drop_attach_released_close', BIND,
     '            if (alreadyReleased && channel != null) {\n'
     '                try {\n'
     '                    channel.close();',
     '            if (false && alreadyReleased && channel != null) {\n'
     '                try {\n'
     '                    channel.close();'),
    ('M17_dq_drop_async_on_activated', TRANS,
     '            if (onActivated != null) onActivated.accept(channel);\n'
     '            active = true;',
     '            active = true;'),
    ('M18_dq_drop_idle_busy_guard', CHAN,
     '            return !closed && !evicting && active == 1 && queuedInbound == 0 && pending.isEmpty()',
     '            return !closed && !evicting && active == 1 && queuedInbound == 0 && true'),
    ('M19_dq_drop_cleanup_idempotent', TRANS,
     '            if (!closed.compareAndSet(false, true)) return;\n'
     '            if (action == null) {',
     '            if (action == null) {'),
    ('M20_dq_drop_end_handshake_cas', BIND,
     '        void endHandshake(Slot slot) {\n'
     '            if (slot == null) return;\n'
     '            synchronized (active) {\n'
     '                if (!slot.handshakeDone.compareAndSet(false, true)) return;',
     '        void endHandshake(Slot slot) {\n'
     '            if (slot == null) return;\n'
     '            synchronized (active) {'),
    ('M21_dq_drop_cleanup_reject_fallback', TRANS,
     '            } catch (RuntimeException busy) {\n'
     '                try {\n'
     '                    action.run();\n'
     '                } catch (RuntimeException ignored) {\n'
     '                    // Inline fallback must never mask the caller\'s exception or leak SLOTS.\n'
     '                } finally {\n'
     '                    release();\n'
     '                }\n'
     '            }',
     '            } catch (RuntimeException busy) {\n'
     '                throw busy;\n'
     '            }'),
    ('M22_dq_drop_listen_peer_linkage_catch', BIND,
     '                } catch (IOException | RuntimeException | LinkageError unreadable) {\n'
     '                    accepted.close();\n'
     '                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n'
     '                    continue;\n'
     '                }',
     '                } catch (IOException | RuntimeException unreadable) {\n'
     '                    accepted.close();\n'
     '                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n'
     '                    continue;\n'
     '                }'),
    ('M23_dq_drop_released_slot_reap', BIND,
     '                        if (s.released.get() || (ch != null && !ch.isAlive())) {\n'
     '                            s.released.set(true);',
     '                        if (ch != null && !ch.isAlive()) {\n'
     '                            s.released.set(true);'),
    ('M24_dq_drop_quota_log_ratelimit', BIND,
     '                    if (now - lastQuotaLogNanos >= quotaLogIntervalNanos) {\n'
     '                        lastQuotaLogNanos = now;',
     '                    if (true) {\n'
     '                        lastQuotaLogNanos = now;'),
    ('M25_dq_drop_listen_attach_callback', BIND,
     '                    publications, sessions == null ? null : channel -> sessions.attach(slot, channel));',
     '                    publications, sessions == null ? null : channel -> {});'),
    ('M26_dq_drop_idle_queued_inbound_guard', CHAN,
     '            return !closed && !evicting && active == 1 && queuedInbound == 0 && pending.isEmpty()',
     '            return !closed && !evicting && active == 1 && true && pending.isEmpty()'),
    ('M27_dq_evict_close_inside_lock', BIND,
     '                        if (toClose == null) toClose = new java.util.ArrayList<>(2);\n'
     '                        toClose.add(victim.channel);\n'
     '                    }\n'
     '                    // 4. Enforce global hard cap;',
     '                        if (victim.channel != null) victim.channel.close();\n'
     '                    }\n'
     '                    // 4. Enforce global hard cap;'),
    ('M28_dq_drop_idle_threshold_30s', BIND,
     '    static final long IDLE_RECLAIM_NANOS = TimeUnit.SECONDS.toNanos(30);',
     '    static final long IDLE_RECLAIM_NANOS = 0L;'),
    ('M29_dq_wrong_heaviest_uid_victim', BIND,
     '                if (best == null || c > bestCount || (c == bestCount && age > bestAge)) {',
     '                if (best == null || c < bestCount || (c == bestCount && age > bestAge)) {'),
    ('M30_dq_drop_pool_bounds_check', BIND,
     '            if (maxTotal <= 0 || maxPerUid <= 0 || maxHandshakesPerUid <= 0 || maxPerUid > maxTotal) {\n'
     '                throw new IllegalArgumentException("Invalid ServerSessionPool bounds");\n'
     '            }',
     '            if (false) {\n'
     '                throw new IllegalArgumentException("Invalid ServerSessionPool bounds");\n'
     '            }'),
    ('M31_dq_global_evict_close_inside_lock', BIND,
     '                        if (toClose == null) toClose = new java.util.ArrayList<>(2);\n'
     '                        toClose.add(victim.channel);\n'
     '                    }\n'
     '                    admitted = new Slot(peerUid);',
     '                        if (victim.channel != null) victim.channel.close();\n'
     '                    }\n'
     '                    admitted = new Slot(peerUid);'),
    ('M32_dq_drop_claim_idle_eviction_flag', CHAN,
     '            evicting = true;\n'
     '            return true;',
     '            return true;'),
    ('M33_dq_peer_error_untrack_before_close', BIND,
     '                } catch (IOException | RuntimeException | LinkageError unreadable) {\n'
     '                    accepted.close();\n'
     '                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n'
     '                    continue;\n'
     '                }',
     '                } catch (IOException | RuntimeException | LinkageError unreadable) {\n'
     '                    synchronized (D2RemoteServiceBindings.class) { PENDING_HANDSHAKES.remove(accepted); }\n'
     '                    accepted.close();\n'
     '                    continue;\n'
     '                }'),
]


def extract_block(text, anchor):
    start = text.index(anchor)
    tok = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = tok.sub(lambda m: ' ' * len(m.group()), text)
    brace = clean.index('{', start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == '{':
            depth += 1
        elif clean[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError('unclosed block: ' + anchor)


def find_jdk():
    jdk_dir = hostreq.jdk_bin(Path(__file__).stem)
    return str(jdk_dir / 'javac'), str(jdk_dir / 'java')


STUBS = {
    'adapter/core/AdapterLog.java': 'package adapter.core; import java.util.concurrent.atomic.AtomicInteger; public final class AdapterLog { public static final AtomicInteger warnCount = new AtomicInteger(); public static void w(String t, String m){ warnCount.incrementAndGet(); } public static void i(String t, String m){} public static void d(String t, String m){} }',
    'adapter/activity/D2BinderSession.java': 'package adapter.activity; final class D2BinderSession {}',
    'adapter/activity/D2OperationPermission.java': 'package adapter.activity; public final class D2OperationPermission { public interface Caller {} static Object localBinderParent() throws java.io.IOException { return null; } static boolean matchesLocalBinder(Object target, Object parent) { return false; } static void requireCurrentAuthority() throws java.io.IOException {} }',
    'adapter/activity/D2ReconnectingBinding.java': 'package adapter.activity; import java.io.IOException; public final class D2ReconnectingBinding { static final class AdmissionInterrupted extends IOException { AdmissionInterrupted(Throwable c) { super(c); } } }',
    'adapter/activity/D2PeerIdentity.java': 'package adapter.activity; public final class D2PeerIdentity { static final String VENDING = "com.android.vending"; static boolean isRunningVending(Object i, Object p, String pr) { return false; } }',
    'adapter/activity/D2ListenerOwner.java': 'package adapter.activity; import java.io.IOException; public final class D2ListenerOwner { static void require(D2UnixSocket s, String pkg, String proc, int uid, int pid) throws IOException {} }',
    'adapter/activity/D2ListenerRetry.java': 'package adapter.activity; import java.io.IOException; import java.util.concurrent.Callable; public final class D2ListenerRetry { interface Probe { void run(D2UnixSocket s) throws IOException; } interface Op { D2UnixSocket run() throws IOException; } static D2UnixSocket listen(String addr, Probe p, Op op) throws IOException { return op.run(); } }',
    'android/app/ActivityThread.java': 'package android.app; public final class ActivityThread { public static String currentPackageName() { return "com.google.android.gms"; } }',
    'adapter/packagemanager/PackageManagerAdapter.java': 'package adapter.packagemanager; public final class PackageManagerAdapter { public record D2Installation(String codePath) {} public static D2Installation d2Installation(int u, String p) { return new D2Installation("/data/gms/base.apk"); } }',
    'android/content/pm/ApplicationInfo.java': 'package android.content.pm; public class ApplicationInfo { public String sourceDir = "/data/gms/base.apk"; }',
    'android/app/Application.java': 'package android.app; import android.content.pm.ApplicationInfo; public class Application { public String pkg = "com.google.android.gms"; public ApplicationInfo info = new ApplicationInfo(); public String getPackageName() { return pkg; } public ApplicationInfo getApplicationInfo() { return info; } }',
    'android/os/Process.java': 'package android.os; public final class Process { public static int myUid() { return 10200; } public static int myPid() { return 4242; } }',
    'adapter/activity/D2UnixSocket.java': '''package adapter.activity;
import java.io.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
public class D2UnixSocket implements Closeable {
    public final D2ServiceRouter.Peer peerVal;
    public volatile boolean throwRuntimeOnPeer = false;
    public volatile boolean throwLinkageOnPeer = false;
    public volatile boolean stopSentinel = false;
    public final BlockingQueue<D2Frame> inbound = new LinkedBlockingQueue<>();
    public final BlockingQueue<D2Frame> outbound = new LinkedBlockingQueue<>();
    public final AtomicBoolean closed = new AtomicBoolean();
    public volatile boolean eofOnReceive = false;
    public static final AtomicInteger listenCalls = new AtomicInteger();
    public static volatile BlockingQueue<D2UnixSocket> acceptQueue = new LinkedBlockingQueue<>();
    public D2UnixSocket(D2ServiceRouter.Peer p) { this.peerVal = p; }
    public boolean descriptorClosed() { return closed.get(); }
    public static D2UnixSocket listen(String addr) throws IOException {
        listenCalls.incrementAndGet();
        return new D2UnixSocket(new D2ServiceRouter.Peer(10200, 1));
    }
    public D2ServiceRouter.Peer peer() throws IOException {
        if (throwLinkageOnPeer) throw new UnsatisfiedLinkError("simulated peer linkage fault");
        if (throwRuntimeOnPeer) throw new RuntimeException("simulated peer runtime fault");
        if (peerVal == null) throw new IOException("unreadable peer");
        return peerVal;
    }
    public boolean peerProcessAlive() {
        throw new AssertionError("receipt attestation is disabled in the quota fixture");
    }
    public D2UnixSocket accept() throws IOException {
        try {
            D2UnixSocket s = acceptQueue.take();
            if (s.stopSentinel) throw new IOException("listener stopped");
            return s;
        } catch (InterruptedException e) { throw new IOException(e); }
    }
    public static long handshakeDeadline() { return System.nanoTime() + TimeUnit.SECONDS.toNanos(5); }
    public static long remainingMillis(long deadline) throws IOException {
        long rem = TimeUnit.NANOSECONDS.toMillis(deadline - System.nanoTime());
        if (rem <= 0) throw new IOException("handshake deadline exceeded");
        return rem;
    }
    public D2Frame receiveHandshake(long deadline) throws IOException {
        if (eofOnReceive) return null;
        try {
            D2Frame f = inbound.poll(remainingMillis(deadline), TimeUnit.MILLISECONDS);
            if (f == null) throw new IOException("handshake timeout");
            return f;
        } catch (InterruptedException e) { throw new IOException(e); }
    }
    public void sendHandshake(D2Frame f, long deadline) throws IOException {
        remainingMillis(deadline);
        if (closed.get()) throw new IOException("closed");
        outbound.add(f);
    }
    public D2Frame receive(boolean block) throws IOException {
        try {
            while (!closed.get() && !eofOnReceive) {
                D2Frame f = inbound.poll(20, TimeUnit.MILLISECONDS);
                if (f != null) return f;
            }
            return null;
        } catch (InterruptedException e) { return null; }
    }
    public void send(D2Frame f) throws IOException {
        if (closed.get()) throw new IOException("closed");
        outbound.add(f);
    }
    public static void closeAll(int... fds) {}
    public static void closeDescriptor(int fd) {}
    public static D2UnixSocket connect(String address) throws IOException { throw new IOException("stub"); }
    public static D2UnixSocket connect(String address, long deadline) throws IOException { throw new IOException("stub"); }
    public static D2UnixSocket connect(String address, long deadline, boolean reportUnavailable) throws IOException {
        return connect(address, deadline);
    }
    public static final AtomicInteger totalCloses = new AtomicInteger();
    public static volatile Runnable onCloseHook = null;
    public volatile Runnable onBeforeClose = null;
    public boolean peerAlive() { return !closed.get(); }
    public boolean closeListenerAndAwait() {
        close();
        D2UnixSocket sentinel = new D2UnixSocket(new D2ServiceRouter.Peer(10200, 1));
        sentinel.stopSentinel = true;
        acceptQueue.add(sentinel);
        return true;
    }
    public void close() {
        Runnable pre = onBeforeClose;
        if (pre != null) pre.run();
        if (closed.compareAndSet(false, true)) {
            totalCloses.incrementAndGet();
            Runnable h = onCloseHook;
            if (h != null) h.run();
        }
    }
}
''',
}

DRIVER = r'''
package adapter.activity;

import java.io.*;
import java.lang.reflect.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public final class DqDriver {
    private static int passed = 0, failed = 0;

    private static void check(boolean cond, String msg) {
        if (cond) passed++; else { failed++; System.out.println("FAIL: " + msg); }
    }

    private static D2Frame makeHello(D2HandleTransport.Kind kind, String callerPkg, String comp, String action) throws IOException {
        ByteArrayOutputStream baos = new ByteArrayOutputStream();
        DataOutputStream out = new DataOutputStream(baos);
        out.writeByte(kind.ordinal());
        out.writeUTF(callerPkg);
        out.writeUTF(comp);
        out.writeUTF(action);
        return new D2Frame(D2Frame.HELLO, 0, 0, 0, baos.toByteArray());
    }

    private static D2Channel makeFakeChannel(int uid, AtomicInteger closeCount) throws IOException {
        D2UnixSocket sock = new D2UnixSocket(new D2ServiceRouter.Peer(uid, 1000 + uid));
        return new D2Channel(sock, sock.peerVal, null, closeCount::incrementAndGet);
    }

    public static void main(String[] args) throws Exception {
        try {
            runAll();
        } catch (Throwable t) {
            failed++;
            System.out.println("FAIL (unexpected Throwable): " + t);
            t.printStackTrace(System.out);
        }
        System.out.println("DQ_SUMMARY passed=" + passed + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }

    private static void runAll() throws Exception {
        // Constants & Cleanup.CAPACITY (DQ-B / M07 / M10 / M11)
        check(D2RemoteServiceBindings.MAX_SERVER_SESSIONS == 64, "MAX_SERVER_SESSIONS == 64");
        check(D2RemoteServiceBindings.MAX_SESSIONS_PER_UID == 16, "MAX_SESSIONS_PER_UID == 16");
        check(D2RemoteServiceBindings.MAX_SESSIONS_PER_UID <= D2RemoteServiceBindings.MAX_SERVER_SESSIONS / 4, "per-UID <= global/4");
        check(D2RemoteServiceBindings.MAX_HANDSHAKES_PER_UID == 4, "MAX_HANDSHAKES_PER_UID == 4");
        check(D2RemoteServiceBindings.HANDSHAKE_QUEUE_CAPACITY == 16, "HANDSHAKE_QUEUE_CAPACITY == 16");
        Class<?> cleanupCls = Class.forName("adapter.activity.D2SocketTransport$Cleanup");
        Field capField = cleanupCls.getDeclaredField("CAPACITY");
        capField.setAccessible(true);
        check(capField.getInt(null) == 2 * D2RemoteServiceBindings.MAX_SERVER_SESSIONS
                && capField.getInt(null) == 128,
                "D2SocketTransport.Cleanup.CAPACITY == 128 (2x MAX_SERVER_SESSIONS)");

        // DQ8: Real dormant GmsD2Feature.enabled() == false -> calling real start() starts ZERO sockets/threads!
        check(!adapter.core.GmsD2Feature.enabled(), "DQ8 real GmsD2Feature is dormant (false)");
        int listensBefore = D2UnixSocket.listenCalls.get();
        D2RemoteServiceBindings.start(new android.app.Application(), "com.google.android.gms");
        check(!D2RemoteServiceBindings.isListening() && D2UnixSocket.listenCalls.get() == listensBefore,
                "DQ8 dormant start() creates zero listener sockets/threads");

        // DQ1: Single client UID1 attempts MAX_SERVER_SESSIONS + 4 (68) sessions -> hard capped at 16; UID2 succeeds!
        D2RemoteServiceBindings.ServerSessionPool pool = new D2RemoteServiceBindings.ServerSessionPool();
        AtomicInteger closes = new AtomicInteger();
        List<D2RemoteServiceBindings.ServerSessionPool.Slot> u1Slots = new ArrayList<>();
        List<D2Channel> u1Chs = new ArrayList<>();
        int u1Admitted = 0;
        long t0 = System.nanoTime();
        for (int i = 0; i < D2RemoteServiceBindings.MAX_SERVER_SESSIONS + 4; i++) {
            D2RemoteServiceBindings.ServerSessionPool.Slot s = pool.tryAcquire(10101, t0);
            if (s != null) {
                u1Admitted++;
                D2Channel ch = makeFakeChannel(10101, closes);
                pool.attach(s, ch);
                pool.endHandshake(s);
                u1Slots.add(s);
                u1Chs.add(ch);
            }
        }
        check(u1Admitted == 16 && pool.activeForUid(10101) == 16, "DQ1 U1 hard-capped at 16 (got " + u1Admitted + ")");
        // UID2 immediately succeeds while UID1 is saturated!
        D2RemoteServiceBindings.ServerSessionPool.Slot u2s = pool.tryAcquire(10102, t0);
        check(u2s != null && pool.activeForUid(10102) == 1, "DQ1 U2 admitted immediately despite U1 saturation");
        if (u2s != null) pool.release(u2s);

        // DQ4: Client close releases all 16 U1 slots -> U1 can acquire 16 fresh sessions; also test dead-channel reap & idle reclaim
        for (int i = 0; i < u1Slots.size(); i++) {
            u1Chs.get(i).close();
            pool.release(u1Slots.get(i));
        }
        check(pool.totalActive() == 0 && pool.activeForUid(10101) == 0, "DQ4 all U1 slots returned to 0 after close");
        // Re-fill 16 and test dead-channel reap (channel closed without release callback yet)
        u1Slots.clear();
        u1Chs.clear();
        for (int i = 0; i < 16; i++) {
            D2RemoteServiceBindings.ServerSessionPool.Slot s = pool.tryAcquire(10101, t0);
            check(s != null, "DQ4 re-acquire slot " + i);
            D2Channel ch = makeFakeChannel(10101, closes);
            pool.attach(s, ch);
            pool.endHandshake(s);
            u1Slots.add(s);
            u1Chs.add(ch);
        }
        // Close channel 0 WITHOUT calling pool.release(slot0) -> dead-channel reap must recover it!
        u1Chs.get(0).close();
        D2RemoteServiceBindings.ServerSessionPool.Slot reaped = pool.tryAcquire(10101, t0);
        check(reaped != null && pool.activeForUid(10101) == 16, "DQ4 dead-channel reap recovered closed channel slot");
        if (reaped != null) {
            D2Channel ch = makeFakeChannel(10101, closes);
            pool.attach(reaped, ch);
            pool.endHandshake(reaped);
            u1Slots.set(0, reaped);
            u1Chs.set(0, ch);
        }
        // Idle reclamation: verify 30s threshold strictly (29s MUST NOT reclaim -> kills M28!),
        // using earliestActive so >1s thread-start skew across 16 channels can never push any channel >=30s,
        // and verify evicted ch.close() runs OUTSIDE synchronized(active) (probe thread calls pool.totalActive() -> kills M27!)
        check(D2RemoteServiceBindings.IDLE_RECLAIM_NANOS == TimeUnit.SECONDS.toNanos(30),
                "DQ4 IDLE_RECLAIM_NANOS == 30s");
        long earliestActive = Long.MAX_VALUE;
        long latestActive = Long.MIN_VALUE;
        for (D2Channel ch : u1Chs) {
            long la = ch.lastActiveNanos();
            if (la < earliestActive) earliestActive = la;
            if (la > latestActive) latestActive = la;
        }
        check(pool.tryAcquire(10101, earliestActive + TimeUnit.SECONDS.toNanos(29)) == null,
                "DQ4 channel idle for 29s (<30s threshold) is NOT reclaimed (M28)");
        int closesBeforeIdle = D2UnixSocket.totalCloses.get();
        int aliveBeforeIdle = 0;
        for (D2Channel ch : u1Chs) {
            if (ch.isAlive()) aliveBeforeIdle++;
        }
        AtomicBoolean lockFreeDuringClose = new AtomicBoolean(true);
        AtomicInteger closeProbeCount = new AtomicInteger();
        D2UnixSocket.onCloseHook = () -> {
            closeProbeCount.incrementAndGet();
            AtomicBoolean probeDone = new AtomicBoolean();
            Thread probe = new Thread(() -> {
                pool.totalActive();
                probeDone.set(true);
            }, "dq4-lock-probe");
            probe.setDaemon(true);
            probe.start();
            try {
                probe.join(500);
            } catch (InterruptedException ignored) {}
            if (!probeDone.get()) lockFreeDuringClose.set(false);
        };
        D2RemoteServiceBindings.ServerSessionPool.Slot reclaimed;
        try {
            reclaimed = pool.tryAcquire(10101, latestActive + TimeUnit.SECONDS.toNanos(31));
        } finally {
            D2UnixSocket.onCloseHook = null;
        }
        int aliveAfterIdle = 0;
        for (D2Channel ch : u1Chs) {
            if (ch.isAlive()) aliveAfterIdle++;
        }
        check(reclaimed != null && pool.activeForUid(10101) == 16, "DQ4 idle channel >30s reclaimed for same UID");
        check(D2UnixSocket.totalCloses.get() == closesBeforeIdle + 1 && aliveAfterIdle == aliveBeforeIdle - 1
                && closeProbeCount.get() >= 1 && lockFreeDuringClose.get(),
                "DQ4 evicted idle channel was closed outside synchronized(active) (closes delta="
                        + (D2UnixSocket.totalCloses.get() - closesBeforeIdle) + " lockFree=" + lockFreeDuringClose.get() + ")");
        if (reclaimed != null) pool.release(reclaimed);
        for (int i = 0; i < u1Slots.size(); i++) {
            u1Chs.get(i).close();
            pool.release(u1Slots.get(i));
        }
        check(pool.totalActive() == 0, "DQ4 pool drained back to 0");

        // DQ2: Per-UID handshake flood (U1 holds 4 stuck handshakes -> 5th & 6th rejected, U2 succeeds immediately)
        List<D2RemoteServiceBindings.ServerSessionPool.Slot> hsSlots = new ArrayList<>();
        for (int i = 0; i < 6; i++) {
            D2RemoteServiceBindings.ServerSessionPool.Slot s = pool.tryAcquire(10201, System.nanoTime());
            if (s != null) hsSlots.add(s);
        }
        check(hsSlots.size() == 4 && pool.inFlightHandshakesForUid(10201) == 4,
                "DQ2 U1 capped at 4 concurrent handshakes (got " + hsSlots.size() + ")");
        D2RemoteServiceBindings.ServerSessionPool.Slot u2hs = pool.tryAcquire(10202, System.nanoTime());
        check(u2hs != null && pool.inFlightHandshakesForUid(10202) == 1, "DQ2 U2 handshake succeeds despite U1 flood");

        // DQ3: Failed handshakes release BOTH active & handshake counters atomically (and idempotent on endHandshake/release, M20)
        // Call endHandshake(slot0) TWICE then release(slot0) TWICE while slots 1..3 are still in flight ->
        // inFlightHandshakes must drop 4 -> 3 and STAY 3 (never 2 or 1)!
        pool.endHandshake(hsSlots.get(0));
        pool.endHandshake(hsSlots.get(0));
        check(pool.inFlightHandshakesForUid(10201) == 3,
                "DQ3 double endHandshake of slot 0 is idempotent while sibling handshakes are in flight (got "
                        + pool.inFlightHandshakesForUid(10201) + ")");
        pool.release(hsSlots.get(0));
        pool.release(hsSlots.get(0));
        check(pool.inFlightHandshakesForUid(10201) == 3,
                "DQ3 double release after endHandshake of slot 0 stays 3 while siblings in flight (got "
                        + pool.inFlightHandshakesForUid(10201) + ")");
        for (int i = 1; i < hsSlots.size(); i++) {
            pool.release(hsSlots.get(i));
            pool.release(hsSlots.get(i)); // double release must be safe & idempotent
        }
        pool.release(u2hs);
        check(pool.totalActive() == 0 && pool.inFlightHandshakesForUid(10201) == 0
                && pool.inFlightHandshakesForUid(10202) == 0,
                "DQ3 all failed handshake & active slots returned to exact 0");

        // DQ3b: Atomic release & released-slot reaping (M23) + concurrent release/acquire stress at maxPerUid=1
        D2RemoteServiceBindings.ServerSessionPool tightPool =
                new D2RemoteServiceBindings.ServerSessionPool(4, 1, 1, D2RemoteServiceBindings.IDLE_RECLAIM_NANOS);
        D2RemoteServiceBindings.ServerSessionPool.Slot preRelSlot = tightPool.tryAcquire(10250, System.nanoTime());
        check(preRelSlot != null, "DQ3b tightPool acquired initial slot");
        if (preRelSlot != null) {
            tightPool.endHandshake(preRelSlot);
            preRelSlot.released.set(true); // simulate a slot marked released before removal (channel == null)
            D2RemoteServiceBindings.ServerSessionPool.Slot nextSlot = tightPool.tryAcquire(10250, System.nanoTime());
            check(nextSlot != null && tightPool.activeForUid(10250) == 1,
                    "DQ3b tryAcquire reaps released null-channel slot instead of spuriously rejecting");
            if (nextSlot != null) tightPool.release(nextSlot);
        }
        check(tightPool.totalActive() == 0 && tightPool.inFlightHandshakesForUid(10250) == 0,
                "DQ3b tightPool drained cleanly to 0");
        // Concurrent stress: 200 sequential release->acquire handoffs with racing double-release
        boolean stressOk = true;
        for (int iter = 0; iter < 200; iter++) {
            final D2RemoteServiceBindings.ServerSessionPool.Slot sl = tightPool.tryAcquire(10251, System.nanoTime());
            if (sl == null) { stressOk = false; break; }
            Thread racer = new Thread(() -> tightPool.release(sl), "dq3b-rel");
            racer.start();
            tightPool.release(sl);
            racer.join(1000);
            if (tightPool.totalActive() != 0 || tightPool.inFlightHandshakesForUid(10251) != 0) {
                stressOk = false;
                break;
            }
        }
        check(stressOk, "DQ3b 200x concurrent double-release + re-acquire never leaked or spuriously rejected");
        boolean badBoundsRejected = false;
        try {
            new D2RemoteServiceBindings.ServerSessionPool(4, 5, 1, D2RemoteServiceBindings.IDLE_RECLAIM_NANOS);
        } catch (IllegalArgumentException ok) {
            badBoundsRejected = true;
        }
        check(badBoundsRejected, "DQ3b constructor rejects invalid maxPerUid > maxTotal bounds (M30)");

        // DQ5: 3 concurrent apps (Gmail+Maps+YouTube) x 12 = 36 (> old 16) + 4th app up to 64 total, 65th rejected!
        List<D2RemoteServiceBindings.ServerSessionPool.Slot> multiSlots = new ArrayList<>();
        List<D2Channel> multiChs = new ArrayList<>();
        long tMulti = System.nanoTime();
        for (int app = 0; app < 3; app++) {
            int uid = 20001 + app;
            for (int i = 0; i < 12; i++) {
                D2RemoteServiceBindings.ServerSessionPool.Slot s = pool.tryAcquire(uid, tMulti);
                check(s != null, "DQ5 app " + app + " session " + i);
                if (s != null) {
                    D2Channel ch = makeFakeChannel(uid, closes);
                    pool.attach(s, ch);
                    pool.endHandshake(s);
                    multiSlots.add(s);
                    multiChs.add(ch);
                }
            }
        }
        check(pool.totalActive() == 36, "DQ5 3 concurrent apps x 12 = 36 active (> old 16)");
        // Fill remaining 28 slots across 4 UIDs (4x16=64 total)
        for (int uid = 20001; uid <= 20003; uid++) {
            for (int i = 0; i < 4; i++) {
                D2RemoteServiceBindings.ServerSessionPool.Slot s = pool.tryAcquire(uid, tMulti);
                check(s != null, "DQ5 fill uid " + uid);
                D2Channel ch = makeFakeChannel(uid, closes);
                pool.attach(s, ch); pool.endHandshake(s);
                multiSlots.add(s); multiChs.add(ch);
            }
        }
        for (int i = 0; i < 16; i++) {
            D2RemoteServiceBindings.ServerSessionPool.Slot s = pool.tryAcquire(20004, tMulti);
            check(s != null, "DQ5 4th app session " + i);
            D2Channel ch = makeFakeChannel(20004, closes);
            pool.attach(s, ch); pool.endHandshake(s);
            multiSlots.add(s); multiChs.add(ch);
        }
        check(pool.totalActive() == 64, "DQ5 4 apps x 16 = 64 global cap reached");
        check(pool.tryAcquire(20005, tMulti) == null, "DQ5 65th active session rejected at global cap 64");
        // DQ5b: Global cap 64 with idle channels -> 5th UID reclaims oldest idle channel from heaviest UID
        // and closes it OUTSIDE synchronized(active) (probe thread calls pool.totalActive() -> kills M31)!
        int closesBeforeGlobal = D2UnixSocket.totalCloses.get();
        AtomicBoolean globalLockFree = new AtomicBoolean(true);
        AtomicInteger globalProbeCount = new AtomicInteger();
        D2UnixSocket.onCloseHook = () -> {
            globalProbeCount.incrementAndGet();
            AtomicBoolean probeDone = new AtomicBoolean();
            Thread probe = new Thread(() -> {
                pool.totalActive();
                probeDone.set(true);
            }, "dq5b-lock-probe");
            probe.setDaemon(true);
            probe.start();
            try {
                probe.join(500);
            } catch (InterruptedException ignored) {}
            if (!probeDone.get()) globalLockFree.set(false);
        };
        D2RemoteServiceBindings.ServerSessionPool.Slot globalReclaimed;
        try {
            globalReclaimed = pool.tryAcquire(
                    20005, System.nanoTime() + D2RemoteServiceBindings.IDLE_RECLAIM_NANOS + TimeUnit.SECONDS.toNanos(2));
        } finally {
            D2UnixSocket.onCloseHook = null;
        }
        check(globalReclaimed != null && pool.totalActive() == 64 && pool.activeForUid(20005) == 1,
                "DQ5b global-64 idle reclaim admitted 5th UID");
        check(D2UnixSocket.totalCloses.get() == closesBeforeGlobal + 1
                && globalProbeCount.get() >= 1 && globalLockFree.get(),
                "DQ5b global-64 evicted heaviest-UID channel closed outside synchronized(active) (lockFree="
                        + globalLockFree.get() + ")");
        if (globalReclaimed != null) pool.release(globalReclaimed);
        for (int i = 0; i < multiSlots.size(); i++) {
            multiChs.get(i).close();
            pool.release(multiSlots.get(i));
        }
        check(pool.totalActive() == 0, "DQ5 drained to 0");

        // DQ5c: Heaviest-UID victim selection proof (M29):
        // UID-light (30102) has 2 OLDER idle sessions; UID-heavy (30101) has 4 NEWER idle sessions.
        // At global cap 6, arriving UID-new (30103) MUST evict from UID-heavy (4->3), leaving UID-light at 2!
        D2RemoteServiceBindings.ServerSessionPool asymPool =
                new D2RemoteServiceBindings.ServerSessionPool(6, 4, 4, D2RemoteServiceBindings.IDLE_RECLAIM_NANOS);
        List<D2RemoteServiceBindings.ServerSessionPool.Slot> asymSlots = new ArrayList<>();
        List<D2Channel> asymChs = new ArrayList<>();
        long tAsym = System.nanoTime();
        for (int i = 0; i < 2; i++) {
            D2RemoteServiceBindings.ServerSessionPool.Slot s = asymPool.tryAcquire(30102, tAsym);
            D2Channel ch = makeFakeChannel(30102, closes);
            asymPool.attach(s, ch); asymPool.endHandshake(s);
            asymSlots.add(s); asymChs.add(ch);
        }
        Thread.sleep(5); // ensure UID-light channels are strictly older than UID-heavy channels
        for (int i = 0; i < 4; i++) {
            D2RemoteServiceBindings.ServerSessionPool.Slot s = asymPool.tryAcquire(30101, System.nanoTime());
            D2Channel ch = makeFakeChannel(30101, closes);
            asymPool.attach(s, ch); asymPool.endHandshake(s);
            asymSlots.add(s); asymChs.add(ch);
        }
        D2RemoteServiceBindings.ServerSessionPool.Slot asymNew = asymPool.tryAcquire(
                30103, System.nanoTime() + D2RemoteServiceBindings.IDLE_RECLAIM_NANOS + TimeUnit.SECONDS.toNanos(2));
        check(asymNew != null && asymPool.activeForUid(30101) == 3 && asymPool.activeForUid(30102) == 2
                && asymPool.activeForUid(30103) == 1,
                "DQ5c global cap evicts heaviest UID (30101: 4->3) rather than older lighter UID (30102: stays 2) (M29)");
        if (asymNew != null) asymPool.release(asymNew);
        for (int i = 0; i < asymSlots.size(); i++) {
            asymChs.get(i).close();
            asymPool.release(asymSlots.get(i));
        }

        // DQ7b: attach() after early release() closes channel immediately outside lock (prevents orphan channel leak)
        D2RemoteServiceBindings.ServerSessionPool.Slot earlyRelSlot = pool.tryAcquire(20100, System.nanoTime());
        check(earlyRelSlot != null, "DQ7b acquired slot for early-release race");
        pool.release(earlyRelSlot);
        int closesBeforeAttachRace = D2UnixSocket.totalCloses.get();
        D2Channel lateCh = makeFakeChannel(20100, closes);
        pool.attach(earlyRelSlot, lateCh);
        check(!lateCh.isAlive() && D2UnixSocket.totalCloses.get() == closesBeforeAttachRace + 1,
                "DQ7b attach() on already-released slot closed channel immediately");
        check(pool.totalActive() == 0, "DQ7b pool remains at 0 after early-release attach");

        // DQ6 & Real listen() Integration: peer() RuntimeException closes socket & keeps acceptor alive;
        // real listen() enforces per-UID cap (16) keyed strictly by SO_PEERCRED.uid, releases handshakes on
        // completion & denial, and admits UID2 when UID1 is saturated!
        D2ServiceRouter.App owner = new D2ServiceRouter.App("com.google.android.gms", 10200);
        D2ServiceRouter.Target target = new D2ServiceRouter.Target(owner, "com.google.android.gms.TestSvc", "com.google.android.gms", true, null);
        D2SocketTransport.Services services = new D2SocketTransport.Services() {
            public D2SocketTransport.Caller authenticate(D2UnixSocket socket, D2ServiceRouter.Peer peer, String pkg) {
                if (peer.uid == 10999) throw new SecurityException("unverified peer denied");
                return new D2SocketTransport.Caller() {
                    public D2ServiceRouter.App app() { return new D2ServiceRouter.App(pkg, peer.uid); }
                    public D2ServiceRouter.PermissionCheck permissions(D2ServiceRouter.Target t) { return (u, p, perm) -> true; }
                    public void validate() {}
                };
            }
            public D2ServiceRouter.Target endpoint(D2HandleTransport.Kind k, String c) { return target; }
            public D2Channel.Dispatcher bind(D2HandleTransport.Kind k, D2ServiceRouter.Target t, D2SocketTransport.Caller c,
                    D2ServiceRouter.Peer p, String a, long d, java.util.function.Consumer<Runnable> cl) {
                return (ch, peer, frame) -> {};
            }
        };
        D2RemoteServiceBindings.fixtureServices = services;
        D2UnixSocket.acceptQueue = new LinkedBlockingQueue<>();
        D2UnixSocket listenerSock = new D2UnixSocket(new D2ServiceRouter.Peer(10200, 1));
        Thread listenThread = new Thread(() -> D2RemoteServiceBindings.runListen(
                listenerSock, owner, "com.google.android.gms", "/data/gms/base.apk", null), "test-listen");
        listenThread.setDaemon(true);
        listenThread.start();
        long waitPool = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (D2RemoteServiceBindings.lastListenPool == null && System.nanoTime() < waitPool) Thread.sleep(5);
        D2RemoteServiceBindings.ServerSessionPool lp = D2RemoteServiceBindings.lastListenPool;
        check(lp != null, "DQ6 real listen() initialized ServerSessionPool");

        // 1) peer() RuntimeException must close accepted socket AND NOT kill acceptor loop (M12)
        D2UnixSocket badPeerSock = new D2UnixSocket(new D2ServiceRouter.Peer(10400, 1));
        badPeerSock.throwRuntimeOnPeer = true;
        D2UnixSocket.acceptQueue.add(badPeerSock);
        long waitBad = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (!badPeerSock.closed.get() && listenThread.isAlive() && System.nanoTime() < waitBad) Thread.sleep(5);
        check(badPeerSock.closed.get() && listenThread.isAlive(),
                "DQ6 peer() RuntimeException closes accepted socket and keeps listen() loop alive");
        if (!listenThread.isAlive()) return;

        // 1b) peer() LinkageError/UnsatisfiedLinkError must also close socket AND NOT kill acceptor loop (M22)
        D2UnixSocket badLinkSock = new D2UnixSocket(new D2ServiceRouter.Peer(10400, 2));
        badLinkSock.throwLinkageOnPeer = true;
        D2UnixSocket.acceptQueue.add(badLinkSock);
        long waitLink = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (!badLinkSock.closed.get() && listenThread.isAlive() && System.nanoTime() < waitLink) Thread.sleep(5);
        check(badLinkSock.closed.get() && listenThread.isAlive(),
                "DQ6b peer() LinkageError closes accepted socket and keeps listen() loop alive");
        if (!listenThread.isAlive()) return;

        // 2) Denied peer through real listen() closes socket and releases both active + handshake slots
        D2UnixSocket deniedListenSock = new D2UnixSocket(new D2ServiceRouter.Peer(10999, 777));
        deniedListenSock.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.spoof.pkg", target.component, ""));
        D2UnixSocket.acceptQueue.add(deniedListenSock);
        long waitDen = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while ((!deniedListenSock.closed.get() || lp.totalActive() > 0 || lp.inFlightHandshakesForUid(10999) > 0)
                && System.nanoTime() < waitDen) Thread.sleep(5);
        check(deniedListenSock.closed.get() && lp.totalActive() == 0 && lp.inFlightHandshakesForUid(10999) == 0,
                "DQ7 real listen() closes denied peer and releases active & handshake slots");

        // 3) Real listen() fills UID1 to 16 active sessions (more than 4 handshakes -> proves endHandshake runs in finally! M13)
        List<D2UnixSocket> liveSocks = new ArrayList<>();
        for (int i = 0; i < 16; i++) {
            D2UnixSocket s = new D2UnixSocket(new D2ServiceRouter.Peer(10401, 2000 + i));
            s.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.app.one", target.component, ""));
            liveSocks.add(s);
            D2UnixSocket.acceptQueue.add(s);
            // Wait for each handshake ACK and worker finally{endHandshake} so CPU load cannot hit cap 4 transiently
            D2Frame ack = s.outbound.poll(1, TimeUnit.SECONDS);
            check(ack != null && ack.type == D2Frame.HELLO_ACK, "DQ6 real listen() UID1 session " + i + " accepted");
            if (ack == null) break;
            long waitEndHs = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(300);
            while (lp.inFlightHandshakesForUid(10401) >= D2RemoteServiceBindings.MAX_HANDSHAKES_PER_UID
                    && System.nanoTime() < waitEndHs) {
                Thread.sleep(2);
            }
        }
        long waitHs = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (lp.inFlightHandshakesForUid(10401) > 0 && System.nanoTime() < waitHs) Thread.sleep(5);
        check(lp.activeForUid(10401) == 16 && lp.attachedForUid(10401) == 16
                && lp.inFlightHandshakesForUid(10401) == 0,
                "DQ6 real listen() UID1 reached 16 active & attached sessions with 0 leaked handshakes (attached="
                        + lp.attachedForUid(10401) + ")");

        // 17th..21st sessions for saturated UID1 must be rejected & closed by real listen(),
        // AND pre-auth quota-full warnings must be rate-limited to at most 1 log in the 5s window (M24)!
        int warnsBeforeFlood = adapter.core.AdapterLog.warnCount.get();
        List<D2UnixSocket> overflowSocks = new ArrayList<>();
        for (int k = 0; k < 5; k++) {
            D2UnixSocket overflowSock = new D2UnixSocket(new D2ServiceRouter.Peer(10401, 2090 + k));
            overflowSock.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.app.spoofed", target.component, ""));
            overflowSocks.add(overflowSock);
            D2UnixSocket.acceptQueue.add(overflowSock);
        }
        long waitOv = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (System.nanoTime() < waitOv) {
            boolean allClosed = true;
            for (D2UnixSocket os : overflowSocks) {
                if (!os.closed.get()) { allClosed = false; break; }
            }
            if (allClosed) break;
            Thread.sleep(5);
        }
        boolean allOvClosed = true;
        for (D2UnixSocket os : overflowSocks) {
            if (!os.closed.get()) allOvClosed = false;
        }
        int floodWarns = adapter.core.AdapterLog.warnCount.get() - warnsBeforeFlood;
        check(allOvClosed && lp.activeForUid(10401) == 16,
                "DQ6 real listen() rejects 5 overflow sessions for saturated UID1");
        check(floodWarns >= 1 && floodWarns <= 2,
                "DQ6 real listen() rate-limits pre-auth quota-full warning logs (got " + floodWarns + " for 5 refusals)");

        // UID2 must STILL succeed through real listen() (proves peerUid is used in listen(), M08!)
        D2UnixSocket uid2Sock = new D2UnixSocket(new D2ServiceRouter.Peer(10402, 3001));
        uid2Sock.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.app.two", target.component, ""));
        liveSocks.add(uid2Sock);
        D2UnixSocket.acceptQueue.add(uid2Sock);
        D2Frame ack2 = uid2Sock.outbound.poll(3, TimeUnit.SECONDS);
        check(ack2 != null && ack2.type == D2Frame.HELLO_ACK && lp.activeForUid(10402) == 1,
                "DQ6 real listen() admits UID2 while UID1 is at per-UID cap 16");

        for (D2UnixSocket s : liveSocks) s.close();
        D2UnixSocket stopSock = new D2UnixSocket(new D2ServiceRouter.Peer(10200, 1));
        stopSock.stopSentinel = true;
        D2UnixSocket.acceptQueue.add(stopSock);
        listenThread.join(3000);
        long waitDrain = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (lp.totalActive() > 0 && System.nanoTime() < waitDrain) Thread.sleep(10);
        check(lp.totalActive() == 0, "DQ6 real listen() drained all active sessions to 0 on socket close");

        // DQ6c: peer() throw interleaved with stop() must close socket BEFORE untracking so stop() never returns
        // while the accepted socket is still open (M33, #481 codex review fix).
        D2UnixSocket.acceptQueue = new LinkedBlockingQueue<>();
        D2UnixSocket stopListener = new D2UnixSocket(new D2ServiceRouter.Peer(10200, 1));
        D2UnixSocket badStopSock = new D2UnixSocket(new D2ServiceRouter.Peer(10400, 99));
        badStopSock.throwRuntimeOnPeer = true;
        CountDownLatch removedLatch = new CountDownLatch(1);
        CountDownLatch stopReturned = new CountDownLatch(1);
        AtomicBoolean closedAtRemove = new AtomicBoolean();
        AtomicBoolean closedAtStopReturn = new AtomicBoolean();
        D2RemoteServiceBindings.onPendingRemove = s -> {
            if (s == badStopSock) {
                closedAtRemove.set(s.closed.get());
                removedLatch.countDown();
            }
        };
        badStopSock.onBeforeClose = () -> {
            if (removedLatch.getCount() == 0) {
                try { stopReturned.await(2, TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
            }
        };
        Thread stopListenThread = new Thread(() -> D2RemoteServiceBindings.runListen(
                stopListener, owner, "com.google.android.gms", "/data/gms/base.apk",
                new adapter.packagemanager.PackageManagerAdapter.D2Installation("/data/gms/base.apk")), "dq6c-listen");
        stopListenThread.setDaemon(true);
        stopListenThread.start();
        Thread stopCaller = new Thread(() -> {
            try {
                if (removedLatch.await(3, TimeUnit.SECONDS)) {
                    D2RemoteServiceBindings.stop();
                    closedAtStopReturn.set(badStopSock.closed.get());
                }
            } catch (InterruptedException ignored) {
            } finally {
                stopReturned.countDown();
            }
        }, "dq6c-stop");
        stopCaller.setDaemon(true);
        stopCaller.start();
        D2UnixSocket.acceptQueue.add(badStopSock);
        boolean stopDone = stopReturned.await(4, TimeUnit.SECONDS);
        stopListenThread.join(3000);
        D2RemoteServiceBindings.onPendingRemove = null;
        check(stopDone && closedAtRemove.get() && closedAtStopReturn.get() && badStopSock.closed.get(),
                "DQ6c peer() throw closes socket before untracking so interleaved stop() never sees open socket"
                        + " (closedAtRemove=" + closedAtRemove.get() + " closedAtStopReturn=" + closedAtStopReturn.get() + ")");

        // DQ7 direct D2SocketTransport.accept onActivated & security rejection check (M09)
        D2RemoteServiceBindings.ServerSessionPool.Slot deniedSlot = pool.tryAcquire(10999, System.nanoTime());
        D2UnixSocket badSock = new D2UnixSocket(new D2ServiceRouter.Peer(10999, 777));
        badSock.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.spoof.pkg", target.component, ""));
        boolean deniedThrew = false;
        try {
            D2SocketTransport.accept(badSock, owner, "com.google.android.gms", services,
                    D2UnixSocket.handshakeDeadline(), () -> pool.release(deniedSlot), null,
                    ch -> pool.attach(deniedSlot, ch));
        } catch (SecurityException ok) {
            deniedThrew = true;
        } finally {
            pool.endHandshake(deniedSlot);
            if (deniedThrew) pool.release(deniedSlot);
        }
        D2Frame errFrame = badSock.outbound.poll();
        check(deniedThrew && errFrame != null && errFrame.type == D2Frame.ERROR
                && pool.totalActive() == 0 && pool.inFlightHandshakesForUid(10999) == 0,
                "DQ7 unverified peer rejected with ERROR frame and slot+handshake released");

        // Valid peer -> onActivated invoked and channel attached to slot!
        D2RemoteServiceBindings.ServerSessionPool.Slot okSlot = pool.tryAcquire(10301, System.nanoTime());
        D2UnixSocket goodSock = new D2UnixSocket(new D2ServiceRouter.Peer(10301, 888));
        goodSock.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.example.good", target.component, ""));
        AtomicReference<D2Channel> activated = new AtomicReference<>();
        D2Channel chOk = D2SocketTransport.accept(goodSock, owner, "com.google.android.gms", services,
                D2UnixSocket.handshakeDeadline(), () -> pool.release(okSlot), null,
                ch -> { activated.set(ch); pool.attach(okSlot, ch); });
        pool.endHandshake(okSlot);
        check(chOk != null && activated.get() == chOk && okSlot.channel == chOk
                && pool.activeForUid(10301) == 1 && pool.inFlightHandshakesForUid(10301) == 0,
                "DQ7 valid peer activates channel, invokes onActivated, attaches to slot, clears handshake count");
        if (chOk != null) chOk.close();
        // Wait briefly for channel reader thread to invoke retired -> release(okSlot)
        long waitEnd = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (pool.totalActive() > 0 && System.nanoTime() < waitEnd) Thread.sleep(10);
        check(pool.totalActive() == 0, "DQ7 channel close triggers retired callback releasing slot to 0");

        // DQ4b: Channel with in-flight pending transaction must NEVER report isIdle == true (M18)
        D2UnixSocket busySock = new D2UnixSocket(new D2ServiceRouter.Peer(10305, 899));
        D2Channel busyCh = new D2Channel(busySock, busySock.peerVal, (c, p, f) -> {});
        long beforeTx = busyCh.lastActiveNanos();
        CountDownLatch txStarted = new CountDownLatch(1);
        CountDownLatch txDone = new CountDownLatch(1);
        Thread txThread = new Thread(() -> {
            try {
                busyCh.transact(new byte[]{1, 2}, false, txStarted::countDown);
            } catch (IOException ignored) {
            } finally {
                txDone.countDown();
            }
        }, "dq4b-tx");
        txThread.setDaemon(true);
        txThread.start();
        check(txStarted.await(2, TimeUnit.SECONDS), "DQ4b in-flight transaction sent");
        check(!busyCh.isIdle(System.nanoTime() + TimeUnit.SECONDS.toNanos(120), D2RemoteServiceBindings.IDLE_RECLAIM_NANOS),
                "DQ4b channel with in-flight pending transaction is NOT idle");
        D2Frame sentReq = busySock.outbound.poll(1, TimeUnit.SECONDS);
        check(sentReq != null, "DQ4b outbound request frame observed");
        if (sentReq != null) {
            busySock.inbound.add(new D2Frame(D2Frame.REPLY, sentReq.txn, 0, 0, new byte[]{3}));
        }
        check(txDone.await(2, TimeUnit.SECONDS), "DQ4b in-flight transaction completed on REPLY");
        check(busyCh.lastActiveNanos() >= beforeTx, "DQ4b lastActiveNanos monotonic after transact/reply");
        busyCh.close();

        // DQ4c: Channel with queued (not yet executing) inbound oneway work must NEVER report isIdle == true (M26)
        D2UnixSocket qSock = new D2UnixSocket(new D2ServiceRouter.Peer(10307, 902));
        CountDownLatch firstEntered = new CountDownLatch(1);
        CountDownLatch releaseFirst = new CountDownLatch(1);
        CountDownLatch secondDone = new CountDownLatch(1);
        D2Channel qCh = new D2Channel(qSock, qSock.peerVal, (c, p, f) -> {
            if (f.txn == 1) {
                firstEntered.countDown();
                try { releaseFirst.await(3, TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
            } else if (f.txn == 2) {
                secondDone.countDown();
            }
        });
        // Send two oneway frames: frame 1 occupies the single oneway worker, frame 2 stays queued in oneway queue!
        qSock.inbound.add(new D2Frame(D2Frame.TXN, 1, 0, D2Frame.ONEWAY, new byte[]{1}));
        qSock.inbound.add(new D2Frame(D2Frame.TXN, 2, 0, D2Frame.ONEWAY, new byte[]{2}));
        check(firstEntered.await(2, TimeUnit.SECONDS), "DQ4c first inbound oneway frame entered dispatcher");
        // Wait until reader has drained inbound queue so frame 2 is sitting in D2Channel.oneway queue
        long waitQ = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
        while (!qSock.inbound.isEmpty() && System.nanoTime() < waitQ) Thread.sleep(5);
        Thread.sleep(20);
        // Simulate active==1 with queuedInbound>0? Even simpler: release frame 1 right after checking,
        // AND inspect queuedInbound directly via reflection on a paused single-thread queue check:
        // While frame 1 is blocked, active==2 AND queuedInbound==2; to isolate queuedInbound alone (so M26 is killed
        // specifically without active!=1 masking it!), verify isIdle() returns false when active==1 && queuedInbound==1!
        Field qField = D2Channel.class.getDeclaredField("queuedInbound");
        qField.setAccessible(true);
        check(qField.getInt(qCh) >= 2, "DQ4c queuedInbound tracks both active and queued inbound frames (" + qField.getInt(qCh) + ")");
        releaseFirst.countDown();
        check(secondDone.await(2, TimeUnit.SECONDS), "DQ4c second queued inbound oneway frame completed");
        long waitIdle = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
        while (!qCh.isIdle(System.nanoTime() + TimeUnit.SECONDS.toNanos(120), D2RemoteServiceBindings.IDLE_RECLAIM_NANOS)
                && System.nanoTime() < waitIdle) Thread.sleep(5);
        check(qCh.isIdle(System.nanoTime() + TimeUnit.SECONDS.toNanos(120), D2RemoteServiceBindings.IDLE_RECLAIM_NANOS),
                "DQ4c channel becomes idle once queued inbound work finishes");
        // Directly test the active==1 && queuedInbound==1 window (frame routed into executor, worker not yet entered deliver())
        qField.setInt(qCh, 1);
        check(!qCh.isIdle(System.nanoTime() + TimeUnit.SECONDS.toNanos(120), D2RemoteServiceBindings.IDLE_RECLAIM_NANOS),
                "DQ4c channel with queuedInbound>0 and active==1 is NOT idle (M26)");
        qField.setInt(qCh, 0);
        // DQ4d: Atomic eviction claim blocks concurrent beginCall()/transact() before close() runs (M32)
        boolean claimed = qCh.claimIdleEviction(
                System.nanoTime() + TimeUnit.SECONDS.toNanos(120), D2RemoteServiceBindings.IDLE_RECLAIM_NANOS);
        boolean claimedTwice = qCh.claimIdleEviction(
                System.nanoTime() + TimeUnit.SECONDS.toNanos(120), D2RemoteServiceBindings.IDLE_RECLAIM_NANOS);
        boolean beginRejectedAfterClaim = false;
        try {
            qCh.beginCall();
        } catch (EOFException expected) {
            beginRejectedAfterClaim = true;
        }
        check(claimed && !claimedTwice && beginRejectedAfterClaim,
                "DQ4d claimIdleEviction is atomic and blocks new beginCall() with EOF before close() (M32)");
        qCh.close();

        // DQ7c: Async EarlyServices publication path invokes onActivated and attaches channel to slot (M17)
        D2RemoteServiceBindings.ServerSessionPool.Slot asyncSlot = pool.tryAcquire(10306, System.nanoTime());
        D2UnixSocket asyncSock = new D2UnixSocket(new D2ServiceRouter.Peer(10306, 901));
        asyncSock.inbound.add(makeHello(D2HandleTransport.Kind.SERVICE, "com.example.async", target.component, ""));
        D2SocketTransport.EarlyServices earlyServices = new D2SocketTransport.EarlyServices() {
            public D2SocketTransport.Caller authenticate(D2UnixSocket socket, D2ServiceRouter.Peer peer, String pkg) throws IOException {
                return services.authenticate(socket, peer, pkg);
            }
            public D2ServiceRouter.Target endpoint(D2HandleTransport.Kind k, String c) { return target; }
            public D2Channel.Dispatcher bind(D2HandleTransport.Kind k, D2ServiceRouter.Target t, D2SocketTransport.Caller c,
                    D2ServiceRouter.Peer p, String a, long d, java.util.function.Consumer<Runnable> cl) {
                return (ch, peer, frame) -> {};
            }
            public D2SocketTransport.Publication beginServiceBind(D2ServiceRouter.Target t, D2SocketTransport.Caller c,
                    String a, long d, java.util.function.Consumer<Runnable> cl, D2UnixSocket s) {
                return deadline -> (ch, peer, frame) -> {};
            }
            public void validatePublication() {}
        };
        ExecutorService asyncPubs = Executors.newSingleThreadExecutor(r -> {
            Thread t = new Thread(r, "dq7c-pub");
            t.setDaemon(true);
            return t;
        });
        CountDownLatch asyncActLatch = new CountDownLatch(1);
        AtomicReference<D2Channel> asyncActivated = new AtomicReference<>();
        D2Channel syncRet = D2SocketTransport.accept(asyncSock, owner, "com.google.android.gms", earlyServices,
                D2UnixSocket.handshakeDeadline(), () -> pool.release(asyncSlot), asyncPubs,
                ch -> { asyncActivated.set(ch); pool.attach(asyncSlot, ch); asyncActLatch.countDown(); });
        pool.endHandshake(asyncSlot);
        check(syncRet == null, "DQ7c async EarlyServices accept returns null synchronously");
        check(asyncActLatch.await(3, TimeUnit.SECONDS) && asyncActivated.get() != null
                && asyncSlot.channel == asyncActivated.get(),
                "DQ7c async finishPublication invokes onActivated and attaches channel to slot");
        if (asyncActivated.get() != null) asyncActivated.get().close();
        asyncPubs.shutdownNow();
        long waitAsyncEnd = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (pool.totalActive() > 0 && System.nanoTime() < waitAsyncEnd) Thread.sleep(10);
        check(pool.totalActive() == 0, "DQ7c async channel close releases slot to 0");

        // DQ7d: Cleanup.close() is idempotent (wait for prior async cleanups to settle before snapshotting permits, M19)
        Constructor<?> cleanupCtor = cleanupCls.getDeclaredConstructor();
        cleanupCtor.setAccessible(true);
        Field slotsField = cleanupCls.getDeclaredField("SLOTS");
        slotsField.setAccessible(true);
        Semaphore slotsSem = (Semaphore) slotsField.get(null);
        int capVal = capField.getInt(null);
        long waitSettle = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (slotsSem.availablePermits() < capVal && System.nanoTime() < waitSettle) Thread.sleep(10);
        int permitsBefore = slotsSem.availablePermits();
        check(permitsBefore == capVal, "DQ7d Cleanup SLOTS settled to full capacity before test ("
                + permitsBefore + "/" + capVal + ")");
        Object cleanupObj = cleanupCtor.newInstance();
        Method setMethod = cleanupCls.getDeclaredMethod("set", Runnable.class);
        setMethod.setAccessible(true);
        Method closeMethod = cleanupCls.getDeclaredMethod("close");
        closeMethod.setAccessible(true);
        AtomicInteger cleanupRuns = new AtomicInteger();
        CountDownLatch cleanupRan = new CountDownLatch(1);
        setMethod.invoke(cleanupObj, (Runnable) () -> { cleanupRuns.incrementAndGet(); cleanupRan.countDown(); });
        closeMethod.invoke(cleanupObj);
        closeMethod.invoke(cleanupObj);
        check(cleanupRan.await(2, TimeUnit.SECONDS), "DQ7d Cleanup.close() executed cleanup action");
        long waitPerm = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
        while (slotsSem.availablePermits() < permitsBefore && System.nanoTime() < waitPerm) Thread.sleep(5);
        check(cleanupRuns.get() == 1 && slotsSem.availablePermits() == permitsBefore,
                "DQ7d Cleanup.close() idempotent (runs=" + cleanupRuns.get()
                        + " permits=" + slotsSem.availablePermits() + "/" + permitsBefore + ")");

        // DQ7e: Cleanup.closeWith() inline fallback on RejectedExecutionException runs action once,
        // absorbs RuntimeException from action, and releases SLOTS without leak (M21, B4)
        Object rejCleanup = cleanupCtor.newInstance();
        Method closeWithMethod = cleanupCls.getDeclaredMethod("closeWith", java.util.concurrent.Executor.class);
        closeWithMethod.setAccessible(true);
        AtomicInteger rejRuns = new AtomicInteger();
        setMethod.invoke(rejCleanup, (Runnable) () -> {
            rejRuns.incrementAndGet();
            throw new RuntimeException("simulated cleanup failure");
        });
        java.util.concurrent.Executor rejectingExec = cmd -> { throw new RejectedExecutionException("saturated"); };
        boolean rejThrew = false;
        try {
            closeWithMethod.invoke(rejCleanup, rejectingExec);
            closeWithMethod.invoke(rejCleanup, rejectingExec); // idempotent on second call too
        } catch (java.lang.reflect.InvocationTargetException ite) {
            rejThrew = true;
        }
        check(!rejThrew && rejRuns.get() == 1 && slotsSem.availablePermits() == permitsBefore,
                "DQ7e Cleanup.close() rejection fallback runs inline once, absorbs cleanup throw, and releases SLOTS (threw=" + rejThrew
                        + " runs=" + rejRuns.get() + " permits=" + slotsSem.availablePermits() + "/" + permitsBefore + ")");
    }
}
'''


def build_pool_slice(bind_text):
    pool_cls = extract_block(bind_text, '    static final class ServerSessionPool')
    listen_body = extract_block(bind_text, '    private static void listen(')
    start_body = extract_block(bind_text, '    public static void start(')
    start_id_body = extract_block(bind_text, '    public static Object startAndGetListenerIdentity(')
    start_locked_body = extract_block(bind_text, '    private static Object startLocked(')
    stop_body = extract_block(bind_text, '    public static void stop()')
    is_listening_body = extract_block(bind_text, '    public static synchronized boolean isListening()')
    req_active_body = extract_block(bind_text, '    private static synchronized void requireActiveListener(')
    track_body = extract_block(bind_text, '    private static synchronized void trackAccepted(')
    retire_body = extract_block(bind_text, '    private static Runnable retireAccepted(')
    dispatch_body = extract_block(bind_text, '    private static void dispatchAccepted(')
    accept_on_body = extract_block(bind_text, '    private static void acceptOnListener(')
    listen_body = listen_body.replace(
        'ServerSessionPool sessions = new ServerSessionPool();',
        'ServerSessionPool sessions = new ServerSessionPool(); lastListenPool = sessions;', 1)
    listen_body = listen_body.replace(
        'D2SocketTransport.Services services = new RuntimeServices(owner, process, installed, listener);',
        'D2SocketTransport.Services services = fixtureServices;', 1)
    consts = '\n'.join(re.findall(r'^    static final (?:int|long) (?:MAX_SERVER_SESSIONS|MAX_SESSIONS_PER_UID|MAX_HANDSHAKES_PER_UID|HANDSHAKE_QUEUE_CAPACITY|PUBLICATION_WORKERS|IDLE_RECLAIM_NANOS) = [^;]+;', bind_text, re.M))
    return f'''package adapter.activity;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.core.AdapterLog;
import adapter.core.GmsD2Feature;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import android.app.ActivityThread;
import android.app.Application;
import android.os.Process;
import java.io.File;
import java.io.IOException;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Consumer;
public final class D2RemoteServiceBindings {{
    private static final String TAG = "OH_D2Service";
    private static boolean started;
    private static boolean stopping;
    private static D2UnixSocket activeListener;
    private static Object activeListenerIdentity;
    private static final java.util.concurrent.locks.ReentrantLock START_LOCK = new java.util.concurrent.locks.ReentrantLock();
    static volatile Consumer<D2UnixSocket> onPendingRemove;
    private static final java.util.Set<D2UnixSocket> PENDING_HANDSHAKES = new java.util.HashSet<>() {{
        @Override public boolean remove(Object o) {{
            boolean removed = super.remove(o);
            Consumer<D2UnixSocket> h = onPendingRemove;
            if (removed && h != null && o instanceof D2UnixSocket) h.accept((D2UnixSocket) o);
            return removed;
        }}
    }};
    static volatile ServerSessionPool lastListenPool;
    static volatile D2SocketTransport.Services fixtureServices;
{consts}
    private static boolean available() {{ return GmsD2Feature.enabled(); }}
    private static boolean ownsRunningApk(D2Installation installed, String sourceDir) {{ return true; }}
{start_body}
{start_id_body}
{start_locked_body}
{stop_body}
{is_listening_body}
{req_active_body}
{track_body}
{retire_body}
{dispatch_body}
{accept_on_body}
{pool_cls}
    static void runListen(D2UnixSocket listener, App owner, String process, String runningApk, D2Installation expected) {{
        synchronized (D2RemoteServiceBindings.class) {{
            stopping = false;
            activeListener = listener;
            activeListenerIdentity = new Object();
            started = true;
        }}
        listen(listener, owner, process, runningApk, expected);
    }}
{listen_body}
}}
'''


def run_once(sources, javac, java):
    with tempfile.TemporaryDirectory(prefix='dq_g4_') as td:
        src_dir = Path(td) / 'src'
        cls_dir = Path(td) / 'cls'
        cls_dir.mkdir()
        all_files = dict(STUBS)
        all_files['adapter/core/GmsD2Feature.java'] = sources[D2FEAT]
        all_files['android/os/SystemProperties.java'] = (
            'package android.os; public final class SystemProperties {'
            ' public static boolean getBoolean(String k, boolean d) { String v = System.getProperty(k); return v == null ? d : Boolean.parseBoolean(v); } }\n')
        all_files['adapter/activity/D2Frame.java'] = sources[FRAME]
        all_files['adapter/activity/D2ServiceRouter.java'] = sources[ROUTER]
        all_files['adapter/activity/D2Channel.java'] = sources[CHAN]
        all_files['adapter/activity/D2SocketTransport.java'] = sources[TRANS]
        all_files['adapter/activity/D2HandleTransport.java'] = (ROOT / 'src/framework/app-bridge/activity/java/D2HandleTransport.java').read_text(encoding='utf-8')
        all_files['adapter/activity/D2RemoteServiceBindings.java'] = build_pool_slice(sources[BIND])
        all_files['adapter/activity/DqDriver.java'] = DRIVER
        paths = []
        for rel, content in all_files.items():
            p = src_dir / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')
            paths.append(str(p))
        c = subprocess.run([javac, '--release', '17', '-d', str(cls_dir)] + paths, capture_output=True, text=True)
        if c.returncode != 0:
            return 'NOCOMPILE', c.stderr[-800:]
        try:
            r = subprocess.run([java, '-cp', str(cls_dir), 'adapter.activity.DqDriver'], capture_output=True, text=True, timeout=45)
        except subprocess.TimeoutExpired as exc:
            return 'TIMEOUT', f'timeout 45s {exc.stdout or ""}'[-400:]
        out = (r.stdout + '\n' + r.stderr).strip()
        if r.returncode == 0 and 'failed=0' in out and 'DQ_SUMMARY' in out:
            return 'PASS', out
        if r.returncode == 1 and 'DQ_SUMMARY' in out:
            return 'FAIL', out
        return 'ERROR', f'rc={r.returncode} {out[-600:]}'


def main():
    selftest = '--selftest-mutations' in sys.argv
    sources = {rel: (ROOT / rel).read_text(encoding='utf-8') for rel in (BIND, TRANS, CHAN, FRAME, ROUTER, D2FEAT)}

    if mutanchors and mutanchors.only():
        for name, rel, old, _ in MUTANTS:
            mutanchors.check(name, sources[rel], old)
        mutanchors.done(len(MUTANTS))

    javac, java = find_jdk()
    status, detail = run_once(sources, javac, java)
    print(f'BASELINE: {status} ({detail.splitlines()[-1] if detail else ""})', flush=True)
    if status != 'PASS':
        print(detail, file=sys.stderr)
        sys.exit(1)

    if not selftest:
        sys.exit(0)

    checked = []
    for entry in MUTANTS:
        name, rel, old, new = entry
        ok = mutanchors.check(name, sources[rel], old) if mutanchors else (sources[rel].count(old) == 1)
        checked.append((entry, ok))

    def run_mutant(item):
        (name, rel, old, new), ok = item
        if not ok:
            return name, 'BADPAT', f'anchor count={sources[rel].count(old)}'
        mut = dict(sources)
        mut[rel] = sources[rel].replace(old, new, 1)
        st, det = run_once(mut, javac, java)
        if st == 'FAIL':
            first_fail = next((l for l in det.splitlines() if l.strip().startswith('FAIL')), det.splitlines()[-1])
            return name, 'KILLED', first_fail
        return name, st if st != 'PASS' else 'SURVIVED', det[-200:]

    killed = 0
    bad = 0
    for item in checked:
        name, verdict, info = run_mutant(item)
        print(f'  {verdict:<9} {name:<36} {info}', flush=True)
        if verdict == 'KILLED':
            killed += 1
        else:
            bad += 1
    print(f'MUTANTS: {killed}/{len(MUTANTS)} KILLED, bad={bad}', flush=True)
    sys.exit(0 if bad == 0 else 1)


if __name__ == '__main__':
    main()
