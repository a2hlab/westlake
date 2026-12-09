#!/usr/bin/env python3
"""Host test of the media_session core (adapter.media: MediaSessionCore, SessionRecordCore,
SessionPriorityStack, PlayerStateMonitor, MediaSessionPorts).

The core has no Android types: the platform is MediaSessionCore.Host and the AIDL callbacks
are MediaSessionPorts interfaces, replaced here by fakes (a package table, a permission set,
a manual scheduler with a clock, recording callbacks that can die or fail).  This covers the
AOSP 17 MediaSessionService / MediaSessionRecord / MediaSessionStack / AudioPlayerStateMonitor
semantics the adapter ports: identity and permission checks, active-session listing and
listeners, state and its asynchronous pushes (null included), controller callbacks, transport
commands, death cleanup, the media button session, media/volume key dispatch, volume, and the
system-only gates.  Compiling MediaSessionServiceAdapter / MediaSessionBinders /
MediaSessionAidlPorts against the real framework is the jar build's job.

The binder layer is not executed here, so its calling-identity rule (PR #41 review F1) is
checked on the source instead (group bindingIdentity, PR #45 review F1): every ISessionManager
and ISession method body is exactly `final long ident = Binder.clearCallingIdentity(); try
{ ... } finally { Binder.restoreCallingIdentity(ident); }`, the method sets match the AOSP
AIDL when an AOSP checkout is found, and ISessionController keeps the binder identity.

Every check belongs to a group; the run prints the number of checks EXECUTED per group and
fails if any check failed or any expected group executed zero checks (a silently skipped
group cannot pass).

JDK: hostreq.jdk_bin -- JAVA_HOME, else the first JDK that runs here (T121); none: SKIP rc 77.
Run: JAVA_HOME=<jdk21> python3 tool/tests/host_media_session_test.py
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / 'src/framework/app-bridge/media/java'
SRCS = [SRC_DIR / n for n in (
    'MediaSessionPorts.java', 'PlayerStateMonitor.java', 'SessionPriorityStack.java',
    'SessionRecordCore.java', 'MediaSessionCore.java')]

GROUPS = [
    'identity', 'getSessions', 'listeners', 'state', 'controllerCallbacks', 'transport',
    'death', 'mediaButtonSession', 'mediaKeys', 'volume', 'systemGates', 'misc', 'position',
]


# The binder methods whose body must run under a cleared calling identity (AOSP 17
# ISessionManager.aidl and ISession.aidl, in AIDL order).
SESSION_MANAGER_METHODS = (
    'createSession', 'getSessions', 'getMediaKeyEventSession', 'getMediaKeyEventSessionPackageName',
    'dispatchMediaKeyEvent', 'dispatchMediaKeyEventToSessionAsSystemService', 'dispatchVolumeKeyEvent',
    'dispatchVolumeKeyEventToSessionAsSystemService', 'dispatchAdjustVolume', 'addSessionsListener',
    'removeSessionsListener', 'removeSessionsListenerForPackage', 'addSession2TokensListener',
    'removeSession2TokensListener', 'registerRemoteSessionCallback', 'unregisterRemoteSessionCallback',
    'isGlobalPriorityActive', 'addOnMediaKeyEventDispatchedListener',
    'removeOnMediaKeyEventDispatchedListener', 'addOnMediaKeyEventSessionChangedListener',
    'removeOnMediaKeyEventSessionChangedListener', 'setOnVolumeKeyLongPressListener',
    'setOnMediaKeyListener', 'isTrusted', 'setCustomMediaKeyDispatcher',
    'setCustomMediaSessionPolicyProvider', 'hasCustomMediaKeyDispatcher',
    'hasCustomMediaSessionPolicyProvider', 'getSessionPolicies', 'setSessionPolicies',
    'expireTempEngagedSessions')
SESSION_METHODS = (
    'sendEvent', 'getController', 'setFlags', 'setActive', 'setMediaButtonReceiver',
    'setMediaButtonBroadcastReceiver', 'setLaunchPendingIntent', 'destroySession', 'setMetadata',
    'setPlaybackState', 'resetQueue', 'getBinderForSetQueue', 'setQueueTitle', 'setExtras',
    'setRatingType', 'setPlaybackToLocal', 'setPlaybackToRemote', 'setCurrentVolume')
IDENTITY_BODY = re.compile(
    r'final long ident = Binder\.clearCallingIdentity\(\); try \{ (.*) \} '
    r'finally \{ Binder\.restoreCallingIdentity\(ident\); \}', re.S)


def blank_literals(text):
    """Same-length copy with comments and string/char literal contents blanked, so braces
    and keywords inside them do not count."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text.startswith('//', i):
            a, b = i, text.find('\n', i)
            b = n if b < 0 else b
            i = b
        elif text.startswith('/*', i):
            a, b = i, text.find('*/', i + 2)
            b = n if b < 0 else b + 2
            i = b
        elif text[i] in '"\'':
            q, a, b = text[i], i + 1, i + 1
            while b < n and text[b] != q:
                b += 2 if text[b] == '\\' else 1
            i = b + 1                       # past the closing quote; the quotes stay
        else:
            i += 1
            continue
        for k in range(a, min(b, n)):
            if out[k] != '\n':
                out[k] = ' '
    return ''.join(out)


def class_methods(text, class_name):
    """{name: [body, ...]} of the methods declared directly in class_name (not in nested
    classes); body is the text between the method's braces, whitespace collapsed."""
    t = blank_literals(text)
    m = re.search(r'\bclass ' + class_name + r'\b[^{]*\{', t)
    if not m:
        return None
    i, depth, start, methods = m.end(), 1, None, {}
    head = m.end()
    while depth:
        c = t[i]
        if c == '{':
            if depth == 1:
                start, sig = i, t[head:i]
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 1 and start is not None:
                mm = re.search(r'(\w+)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)\s*(?:throws [\w., ]+)?\s*$', sig)
                if mm and not re.search(r'\b(class|interface|enum|new)\b', sig):
                    methods.setdefault(mm.group(1), []).append(' '.join(text[start + 1:i].split()))
                start, head = None, i + 1
        elif c == ';' and depth == 1:
            head = i + 1
        i += 1
    return methods


def aidl_methods(name):
    for base in [os.environ.get('AOSP_ROOT')] + [str(Path.home() / b) for b in ('aosp', 'aosp')]:
        f = base and Path(base) / 'frameworks/base/media/java/android/media/session' / (name + '.aidl')
        if f and f.exists():
            body = re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', f.read_text(), flags=re.S))
            return re.findall(r'^\s*(?:oneway\s+)?[\w<>\[\]., ]+?\s(\w+)\(', body, re.M), f
    return None, None


def binding_identity_checks():
    """Group bindingIdentity: (ok, label) pairs from the binder sources."""
    res = []
    for fname, cls, expect, aidl in (
            ('MediaSessionServiceAdapter.java', 'MediaSessionServiceAdapter', SESSION_MANAGER_METHODS, 'ISessionManager'),
            ('MediaSessionBinders.java', 'SessionStub', SESSION_METHODS, 'ISession')):
        text = (SRC_DIR / fname).read_text()
        methods = class_methods(text, cls)
        if methods is None:
            res.append((False, '%s: class %s not found' % (fname, cls)))
            continue
        names, f = aidl_methods(aidl)
        if names is not None:
            res.append((tuple(names) == expect, '%s method list = %s (%d)' % (aidl, f, len(names))))
        bad = []
        for name in expect:
            bodies = methods.get(name, [])
            if len(bodies) != 1:
                bad.append('%s: %d definitions' % (name, len(bodies)))
            elif not IDENTITY_BODY.fullmatch(bodies[0]) or 'restoreCallingIdentity' in IDENTITY_BODY.fullmatch(bodies[0]).group(1):
                bad.append(name)
        res.append((not bad, '%s: all %d %s methods clear the calling identity and restore it in finally%s'
                    % (cls, len(expect), aidl, '' if not bad else ' -- not: ' + ', '.join(bad))))
        n = len(re.findall(r'Binder\.clearCallingIdentity\(\)', blank_literals(text)))
        want = len(expect)
        res.append((n == want, '%s: %d clearCallingIdentity calls in the file, want %d (no other caller)' % (fname, n, want)))
    ctl = class_methods((SRC_DIR / 'MediaSessionBinders.java').read_text(), 'ControllerStub')
    res.append((ctl is not None and not any('clearCallingIdentity' in b for v in ctl.values() for b in v),
                'ControllerStub keeps the binder identity (no clearCallingIdentity), as AOSP'))
    return res


sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402


def jdk_bin():
    return hostreq.jdk_bin('host_media_session_test.py')   # a JDK that runs here, else SKIP (T121)


TEST = r'''
package adapter.media;

import adapter.media.MediaSessionPorts.*;
import java.util.*;
import java.util.function.IntConsumer;

public class MediaSessionHostTest {
    // ------------------------------------------------------------------ harness
    static final Map<String, int[]> COUNTS = new LinkedHashMap<>();   // group -> {run, failed}
    static String group = "?";
    static void check(boolean ok, String what) {
        int[] c = COUNTS.computeIfAbsent(group, k -> new int[2]);
        c[0]++;
        if (!ok) c[1]++;
        System.out.println((ok ? "PASS  " : "FAIL  ") + "[" + group + "] " + what);
    }
    static void eq(Object got, Object want, String what) {
        boolean ok = Objects.equals(got, want);
        check(ok, what + (ok ? "" : "  got=" + got + " want=" + want));
    }
    interface Body { void run() throws Exception; }
    static <T extends Throwable> void throwsType(Class<T> t, String msgPart, Body b, String what) {
        try {
            b.run();
            check(false, what + "  (no exception)");
        } catch (Throwable e) {
            boolean ok = t.isInstance(e) && (msgPart == null || String.valueOf(e.getMessage()).contains(msgPart));
            check(ok, what + (ok ? "" : "  got=" + e));
        }
    }

    // ------------------------------------------------------------------ fakes
    static final String PKG = "com.example.player";
    static final String OTHER = "com.other.app";
    static final int UID = 10100, PID = 4321, OTHER_UID = 10200;

    static final class FakeState {
        final int state; final long position; final float speed; final long updateTime;
        FakeState(int state) { this(state, 0, 1f, 0); }
        FakeState(int state, long position, float speed, long updateTime) {
            this.state = state; this.position = position; this.speed = speed; this.updateTime = updateTime;
        }
        boolean isActive() {
            switch (state) {
                case 4: case 5: case 9: case 10: case 11: case 6: case 8: case 3: return true;
                default: return false;
            }
        }
        public String toString() { return "State(" + state + "@" + position + ")"; }
    }
    static final class FakeAttrs { final int stream; FakeAttrs(int s) { stream = s; } }
    static final class FakeToken {
        final int uid; final Object controller;
        FakeToken(int uid, Object controller) { this.uid = uid; this.controller = controller; }
        public boolean equals(Object o) {
            return o instanceof FakeToken && ((FakeToken) o).uid == uid && ((FakeToken) o).controller == controller;
        }
        public int hashCode() { return uid * 31 + System.identityHashCode(controller); }
        public String toString() { return "Token(" + uid + ")"; }
    }
    static final class FakePI {
        final int type; boolean canceled; FakePI(int type) { this.type = type; }
    }
    static final class FakeComponent {
        final String pkg, cls; FakeComponent(String p, String c) { pkg = p; cls = c; }
        public String toString() { return pkg + "/" + cls; }
    }

    static class FakeRemote implements Remote {
        Object binder = new Object();
        final List<Runnable> links = new ArrayList<>();
        boolean deadOnLink, failCalls;
        public Object binder() { return binder; }
        public void linkToDeath(Runnable r) throws RemoteFailure {
            if (deadOnLink) throw new RemoteFailure("dead", null);
            links.add(r);
        }
        public boolean unlinkToDeath(Runnable r) { return links.remove(r); }
        void die() { for (Runnable r : new ArrayList<>(links)) r.run(); }
        void maybeFail() throws RemoteFailure { if (failCalls) throw new RemoteFailure("DeadObject", null); }
    }

    static final class FakeKey implements Key {
        final int code, action, repeat, flags; final long down; final boolean canceled;
        FakeKey(int code, int action, int repeat, int flags, long down) { this(code, action, repeat, flags, down, false); }
        FakeKey(int code, int action, int repeat, int flags, long down, boolean canceled) {
            this.code = code; this.action = action; this.repeat = repeat; this.flags = flags; this.down = down; this.canceled = canceled;
        }
        public int keyCode() { return code; }
        public int action() { return action; }
        public int repeatCount() { return repeat; }
        public int flags() { return flags; }
        public long downTime() { return down; }
        public boolean isCanceled() { return canceled; }
        public Key withAction(int a) { return new FakeKey(code, a, repeat, flags, down, canceled); }
        public String describe() { return "Key(" + code + "," + (action == 0 ? "DOWN" : "UP") + ",r" + repeat + ")"; }
    }
    static FakeKey down(int code) { return new FakeKey(code, 0, 0, 0, 100); }
    static FakeKey up(int code) { return new FakeKey(code, 1, 0, 0, 100); }

    static final class FakeSessionCb extends FakeRemote implements SessionCallback {
        final List<String> calls = new ArrayList<>();
        final List<Object> lastArgs = new ArrayList<>();
        void rec(String s, Object... args) throws RemoteFailure { maybeFail(); calls.add(s); lastArgs.clear(); lastArgs.addAll(Arrays.asList(args)); }
        String last() { return calls.isEmpty() ? null : calls.get(calls.size() - 1); }
        public void onCommand(String p, int pid, int uid, String c, Object a, Object cb) throws RemoteFailure { rec("onCommand " + p + " " + pid + " " + uid + " " + c, a, cb); }
        public void onMediaButton(String p, int pid, int uid, Key k, int seq, Object cb) throws RemoteFailure { rec("onMediaButton " + p + " " + pid + " " + uid + " " + k.describe() + " seq=" + seq, cb); }
        public void onMediaButtonFromController(String p, int pid, int uid, Key k) throws RemoteFailure { rec("onMediaButtonFromController " + p + " " + pid + " " + uid + " " + k.describe()); }
        public void onPrepare(String p, int pid, int uid) throws RemoteFailure { rec("onPrepare " + p + " " + pid + " " + uid); }
        public void onPrepareFromMediaId(String p, int pid, int uid, String m, Object e) throws RemoteFailure { rec("onPrepareFromMediaId " + p + " " + m, e); }
        public void onPrepareFromSearch(String p, int pid, int uid, String q, Object e) throws RemoteFailure { rec("onPrepareFromSearch " + p + " " + q, e); }
        public void onPrepareFromUri(String p, int pid, int uid, Object u, Object e) throws RemoteFailure { rec("onPrepareFromUri " + p + " " + u, e); }
        public void onPlay(String p, int pid, int uid) throws RemoteFailure { rec("onPlay " + p + " " + pid + " " + uid); }
        public void onPlayFromMediaId(String p, int pid, int uid, String m, Object e) throws RemoteFailure { rec("onPlayFromMediaId " + p + " " + m, e); }
        public void onPlayFromSearch(String p, int pid, int uid, String q, Object e) throws RemoteFailure { rec("onPlayFromSearch " + p + " " + q, e); }
        public void onPlayFromUri(String p, int pid, int uid, Object u, Object e) throws RemoteFailure { rec("onPlayFromUri " + p + " " + u, e); }
        public void onSkipToTrack(String p, int pid, int uid, long id) throws RemoteFailure { rec("onSkipToTrack " + p + " " + id); }
        public void onPause(String p, int pid, int uid) throws RemoteFailure { rec("onPause " + p); }
        public void onStop(String p, int pid, int uid) throws RemoteFailure { rec("onStop " + p); }
        public void onNext(String p, int pid, int uid) throws RemoteFailure { rec("onNext " + p); }
        public void onPrevious(String p, int pid, int uid) throws RemoteFailure { rec("onPrevious " + p); }
        public void onFastForward(String p, int pid, int uid) throws RemoteFailure { rec("onFastForward " + p); }
        public void onRewind(String p, int pid, int uid) throws RemoteFailure { rec("onRewind " + p); }
        public void onSeekTo(String p, int pid, int uid, long pos) throws RemoteFailure { rec("onSeekTo " + p + " " + pos); }
        public void onRate(String p, int pid, int uid, Object r) throws RemoteFailure { rec("onRate " + p + " " + r); }
        public void onSetPlaybackSpeed(String p, int pid, int uid, float s) throws RemoteFailure { rec("onSetPlaybackSpeed " + p + " " + s); }
        public void onCustomAction(String p, int pid, int uid, String a, Object args) throws RemoteFailure { rec("onCustomAction " + p + " " + a, args); }
        public void onAdjustVolume(String p, int pid, int uid, int d) throws RemoteFailure { rec("onAdjustVolume " + p + " " + pid + " " + uid + " " + d); }
        public void onSetVolumeTo(String p, int pid, int uid, int v) throws RemoteFailure { rec("onSetVolumeTo " + p + " " + v); }
    }

    static final class FakeControllerCb extends FakeRemote implements ControllerCallback {
        final List<String> events = new ArrayList<>();
        Object lastMetadata = "unset", lastState = "unset", lastExtras = "unset";
        List<?> lastQueue = Collections.singletonList("unset");
        VolumeInfo lastVolume;
        public void onEvent(String e, Object x) throws RemoteFailure { maybeFail(); events.add("event:" + e + ":" + x); }
        public void onSessionDestroyed() throws RemoteFailure { maybeFail(); events.add("destroyed"); }
        public void onPlaybackStateChanged(Object s) throws RemoteFailure { maybeFail(); lastState = s; events.add("state:" + s); }
        public void onMetadataChanged(Object m) throws RemoteFailure { maybeFail(); lastMetadata = m; events.add("metadata:" + m); }
        public void onQueueChanged(List<?> q) throws RemoteFailure { maybeFail(); lastQueue = q; events.add("queue:" + q); }
        public void onQueueTitleChanged(CharSequence t) throws RemoteFailure { maybeFail(); events.add("queueTitle:" + t); }
        public void onExtrasChanged(Object x) throws RemoteFailure { maybeFail(); lastExtras = x; events.add("extras:" + x); }
        public void onVolumeInfoChanged(VolumeInfo i) throws RemoteFailure { maybeFail(); lastVolume = i; events.add("volume:" + i.currentVolume); }
    }

    static final class FakeActiveListener extends FakeRemote implements ActiveSessionsListener {
        final List<List<Object>> calls = new ArrayList<>();
        public void onActiveSessionsChanged(List<Object> t) throws RemoteFailure { maybeFail(); calls.add(new ArrayList<>(t)); }
        List<Object> last() { return calls.isEmpty() ? null : calls.get(calls.size() - 1); }
    }
    static final class FakeSession2Listener extends FakeRemote implements Session2TokensListener {}
    static final class FakeRemoteVolume extends FakeRemote implements RemoteSessionCallback {
        final List<String> calls = new ArrayList<>();
        public void onVolumeChanged(Object t, int f) throws RemoteFailure { maybeFail(); calls.add("volumeChanged:" + t + ":" + f); }
        public void onSessionChanged(Object t) throws RemoteFailure { maybeFail(); calls.add("sessionChanged:" + t); }
    }
    static final class FakeDispatched extends FakeRemote implements MediaKeyEventDispatchedListener {
        final List<String> calls = new ArrayList<>();
        public void onMediaKeyEventDispatched(Key k, String p, Object t) throws RemoteFailure { maybeFail(); calls.add(k.describe() + ":" + p + ":" + t); }
    }
    static final class FakeSessionChanged extends FakeRemote implements MediaKeyEventSessionChangedListener {
        final List<String> calls = new ArrayList<>();
        public void onMediaKeyEventSessionChanged(String p, Object t) throws RemoteFailure { maybeFail(); calls.add(p + ":" + t); }
    }
    static final class FakeMediaKeyListener extends FakeRemote implements MediaKeyListener {
        final List<Object> receivers = new ArrayList<>();
        public void onMediaKey(Key k, Object rr) throws RemoteFailure { maybeFail(); receivers.add(rr); }
    }
    static final class FakeLongPress extends FakeRemote implements VolumeKeyLongPressListener {
        final List<String> calls = new ArrayList<>();
        public void onVolumeKeyLongPress(Key k) throws RemoteFailure { maybeFail(); calls.add(k.describe()); }
    }
    static final class FakeResultReceiver {
        final IntConsumer target; FakeResultReceiver(IntConsumer t) { target = t; }
        void send(int code) { target.accept(code); }
    }

    static final class FakeHost implements MediaSessionCore.Host {
        int callingUid = UID, callingPid = PID;
        final Map<String, Integer> packages = new HashMap<>();
        final Set<String> granted = new HashSet<>();
        final Set<String> listenerEnabled = new HashSet<>();
        final Set<String> receivers = new HashSet<>();
        boolean setupComplete = true, leanback, desktop;
        int targetSdk = 35;
        final Set<Integer> activeStreams = new HashSet<>();
        final Map<Integer, Integer> streamVolume = new HashMap<>();
        final List<String> audio = new ArrayList<>();
        final List<String> sent = new ArrayList<>();
        final List<String> systemOnly = new ArrayList<>();
        final Set<String> noEquiv = new HashSet<>();
        final List<String> logs = new ArrayList<>();
        int wakeLockHeld, voiceInputs;
        // scheduler
        long now = 1_000_000;
        long seq;
        final List<Object[]> tasks = new ArrayList<>();   // {when, seq, runnable}

        FakeHost() {
            packages.put(PKG, UID);
            packages.put(OTHER, OTHER_UID);
            streamVolume.put(3, 7);
        }
        public int callingUid() { return callingUid; }
        public int callingPid() { return callingPid; }
        public int myPid() { return PID; }
        public int currentUserId() { return 0; }
        public Map<Integer, Integer> userToFullUser() { return Collections.singletonMap(0, 0); }
        public int packageUid(String p, int userId) { Integer u = p == null ? null : packages.get(p); return u == null ? -1 : u; }
        public String[] packagesForUid(int uid) {
            for (Map.Entry<String, Integer> e : packages.entrySet()) if (e.getValue() == uid) return new String[] {e.getKey()};
            return null;
        }
        public boolean packageVisibleToCaller(String p) { return packageUid(p, 0) >= 0; }
        public boolean checkPermission(String perm, int pid, int uid) { return granted.contains(perm); }
        public boolean hasEnabledNotificationListener(String p, int userId) { return listenerEnabled.contains(p); }
        public boolean isUserSetupComplete() { return setupComplete; }
        public boolean hasFeatureLeanback() { return leanback; }
        public boolean hasFeatureDesktop() { return desktop; }
        public int targetSdkVersion() { return targetSdk; }
        public SecurityException systemOnly(String method, String msg) { systemOnly.add(method); return new SecurityException(msg); }
        public void post(Runnable r) { tasks.add(new Object[] {now, seq++, r}); }
        public void postDelayed(Runnable r, long d) { tasks.add(new Object[] {now + d, seq++, r}); }
        public void removeCallbacks(Runnable r) { tasks.removeIf(t -> t[2] == r); }
        public long elapsedRealtime() { return now; }
        public SessionBinders createBinders(SessionRecordCore.RecordRef ref, String controllerPkg, int ownerUid) {
            Object controller = new Object() { public String toString() { return "Controller(" + controllerPkg + ")"; } };
            Object session = new Object() { public String toString() { return "Session"; } };
            return new SessionBinders(session, controller, new FakeToken(ownerUid, controller));
        }
        public Object newResultReceiver(IntConsumer onResult) { return new FakeResultReceiver(onResult); }
        @SuppressWarnings("unchecked")
        public Object copyBundle(Object b) { return b == null ? null : new HashMap<>((Map<String, Object>) b); }
        public int playbackStateCode(Object s) { return ((FakeState) s).state; }
        public boolean playbackStateIsActive(Object s) { return ((FakeState) s).isActive(); }
        public long playbackStatePosition(Object s) { return ((FakeState) s).position; }
        public float playbackStateSpeed(Object s) { return ((FakeState) s).speed; }
        public long playbackStateLastPositionUpdateTime(Object s) { return ((FakeState) s).updateTime; }
        public Object playbackStateWithPosition(Object s, long pos, long t) { FakeState f = (FakeState) s; return new FakeState(f.state, pos, f.speed, t); }
        final FakeAttrs DEFAULT = new FakeAttrs(3);
        public Object defaultAudioAttributes() { return DEFAULT; }
        public int volumeControlStream(Object a) { return ((FakeAttrs) a).stream; }
        public boolean isStreamActive(int s) { return activeStreams.contains(s); }
        public int streamMaxVolume(int s) { return 15; }
        public int streamVolume(int s) { return streamVolume.getOrDefault(s, 0); }
        public void adjustSuggestedStreamVolume(int s, int d, int f) { audio.add("suggested " + s + " " + d + " " + f); }
        public void adjustStreamVolume(int s, int d, int f) { audio.add("stream " + s + " " + d + " " + f); }
        public void setStreamVolume(int s, int i, int f) { audio.add("set " + s + " " + i + " " + f); }
        public int pendingIntentComponentType(Object pi) { return ((FakePI) pi).type; }
        public Object resolvePendingIntentComponent(Object pi, int type) { return null; }
        public String componentPackage(Object cn) { return ((FakeComponent) cn).pkg; }
        public int componentNameLength(Object cn) { FakeComponent c = (FakeComponent) cn; return c.pkg.length() + c.cls.length() + 1; }
        public boolean isBroadcastReceiverComponent(Object cn, int userId) { return receivers.contains(cn.toString()); }
        public boolean sendMediaButtonToPendingIntent(Object pi, Key k, String reported, int rc, IntConsumer fin) {
            if (((FakePI) pi).canceled) return false;
            sent.add("PI " + k.describe() + " reported=" + reported + " rc=" + rc);
            if (fin != null) fin.accept(rc);
            return true;
        }
        public boolean sendMediaButtonToComponent(Object cn, int type, int userId, Key k, String reported) {
            sent.add("COMPONENT " + cn + " type=" + type + " " + k.describe() + " reported=" + reported);
            return true;
        }
        public void acquireWakeLock() { wakeLockHeld++; }
        public void releaseWakeLock() { wakeLockHeld--; }
        public void startVoiceInput(boolean w) { voiceInputs++; }
        public void log(int level, String tag, String msg) { logs.add(level + " " + tag + ": " + msg); }
        public void logError(String tag, String msg, Throwable t) { logs.add("E " + tag + ": " + msg + " " + t); }
        public void noEquivOnce(String key, String msg) { noEquiv.add(key); }

        void drain() {
            while (true) {
                Object[] next = null;
                for (Object[] t : tasks) {
                    if ((long) t[0] <= now && (next == null || (long) t[0] < (long) next[0]
                            || ((long) t[0] == (long) next[0] && (long) t[1] < (long) next[1]))) next = t;
                }
                if (next == null) return;
                tasks.remove(next);
                ((Runnable) next[2]).run();
            }
        }
        void advance(long ms) { now += ms; drain(); }
    }

    static final class Env {
        final FakeHost h = new FakeHost();
        final MediaSessionCore core = new MediaSessionCore(h, new HashSet<>(Arrays.asList(4, 5, 6, 10)));
    }
    static final class Sess {
        final SessionRecordCore r; final FakeSessionCb cb;
        Sess(SessionRecordCore r, FakeSessionCb cb) { this.r = r; this.cb = cb; }
    }
    static Map<String, Object> bundle(String k, Object v) { Map<String, Object> m = new HashMap<>(); m.put(k, v); return m; }
    static Sess create(Env e, String tag) {
        FakeSessionCb cb = new FakeSessionCb();
        return new Sess(e.core.createSession(PKG, null, cb, tag, bundle("info", tag), 0), cb);
    }
    static PlayerConfig player(int piid, int uid, boolean active, int usage) { return new PlayerConfig(piid, uid, active, usage, 2); }

    // ================================================================== groups

    static void identity() {
        group = "identity";
        Env e = new Env();
        FakeSessionCb cb = new FakeSessionCb();
        SessionRecordCore r = e.core.createSession(PKG, null, cb, "myTag", bundle("info", 1), 0);
        eq(r.getTag(), "myTag", "tag is the tag argument (R2-C: not overridePackageName)");
        eq(r.getPackageName(), PKG, "package is the validated caller package");
        eq(r.getUid(), UID, "owner uid is the calling uid");
        check(r.getController() != null && r.getController() != r.getSessionBinder(),
                "getController() is a separate binder from the ISession (R2-A)");
        FakeToken t = (FakeToken) r.getSessionToken();
        check(t.uid == UID && t.controller == r.getController(), "token = Token(ownerUid, controller)");
        eq(cb.links.size(), 1, "owner ISessionCallback linked to death");
        eq(r.getSessionInfo(), bundle("info", 1), "sessionInfo kept");
        check(r.getSessionInfo() != r.getSessionInfo(), "sessionInfo handed out as a copy");
        throwsType(IllegalArgumentException.class, "does not belong", () -> e.core.createSession(OTHER, null, new FakeSessionCb(), "t", null, 0),
                "foreign package -> IllegalArgumentException (enforcePackageName)");
        throwsType(IllegalArgumentException.class, "may not be empty", () -> e.core.createSession("", null, new FakeSessionCb(), "t", null, 0),
                "empty package -> IllegalArgumentException");
        throwsType(IllegalArgumentException.class, "does not belong", () -> e.core.createSession("com.absent", null, new FakeSessionCb(), "t", null, 0),
                "uninstalled package -> IllegalArgumentException");
        throwsType(IllegalArgumentException.class, "Controller callback cannot be null", () -> e.core.createSession(PKG, null, null, "t", null, 0),
                "cb null -> IllegalArgumentException");
        throwsType(SecurityException.class, "INTERACT_ACROSS_USERS_FULL", () -> e.core.createSession(PKG, null, new FakeSessionCb(), "t", null, 10),
                "other user without INTERACT_ACROSS_USERS_FULL -> SecurityException");
        check(e.h.systemOnly.size() >= 1, "cross-user refusal logged as [SYSTEM]");
        throwsType(SecurityException.class, "OVERRIDE_MEDIA_SESSION_OWNER", () -> e.core.createSession(PKG, OTHER, new FakeSessionCb(), "t", null, 0),
                "overridePackageName != package without OVERRIDE_MEDIA_SESSION_OWNER -> SecurityException");
        SessionRecordCore same = e.core.createSession(PKG, PKG, new FakeSessionCb(), "t", null, 0);
        eq(same.getOwnerPackageName(), PKG, "overridePackageName == package needs no permission");
        e.h.granted.add(C.OVERRIDE_MEDIA_SESSION_OWNER);
        SessionRecordCore ov = e.core.createSession(PKG, OTHER, new FakeSessionCb(), "t", null, 0);
        eq(ov.getOwnerPackageName(), OTHER, "with OVERRIDE_MEDIA_SESSION_OWNER the owner package is the override");
        eq(ov.getPackageName(), PKG, "... and getPackageName stays the caller's");
        e.h.granted.add(C.INTERACT_ACROSS_USERS_FULL);
        eq(e.core.handleIncomingUser(PID, UID, C.USER_CURRENT, PKG), 0, "USER_CURRENT with INTERACT_ACROSS_USERS_FULL -> current user");
        throwsType(RuntimeException.class, "invalid user", () -> e.core.createSession(PKG, null, new FakeSessionCb(), "t", null, 10),
                "permitted cross-user call to a user that does not exist -> RuntimeException");
        FakeSessionCb dead = new FakeSessionCb();
        dead.deadOnLink = true;
        throwsType(RuntimeException.class, "died prematurely", () -> e.core.createSession(PKG, null, dead, "t", null, 0),
                "owner callback already dead -> RuntimeException(owner died prematurely)");
        Env lim = new Env();
        for (int i = 0; i < 100; i++) create(lim, "s" + i);
        throwsType(RuntimeException.class, "too many", () -> create(lim, "s100"), "101st session of a uid -> RuntimeException");
        lim.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        check(create(lim, "s101").r != null, "MEDIA_CONTENT_CONTROL lifts the per-uid limit");
        e.h.callingUid = C.SHELL_UID;
        e.h.callingPid = 1;
        e.h.granted.remove(C.OVERRIDE_MEDIA_SESSION_OWNER);
        check(e.core.createSession(OTHER, null, new FakeSessionCb(), "t", null, 0) != null, "shell uid is trusted by enforcePackageName (AOSP)");
    }

    static void getSessions() {
        group = "getSessions";
        Env e = new Env();
        Sess a = create(e, "a"), b = create(e, "b"), c = create(e, "c");
        eq(e.core.getSessions(null, 0, PKG), Collections.emptyList(), "same-app filter: inactive sessions are not listed");
        a.r.setActive(true);
        b.r.setActive(true);
        b.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        eq(e.core.getSessions(null, 0, PKG), Arrays.asList(b.r.getSessionToken(), a.r.getSessionToken()),
                "ACTIVE sessions only, playing first (AOSP priority order)");
        a.r.setPlaybackState(new FakeState(C.STATE_PAUSED));
        b.r.setPlaybackState(new FakeState(C.STATE_PAUSED));
        a.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        eq(e.core.getSessions(null, 0, PKG), Arrays.asList(a.r.getSessionToken(), b.r.getSessionToken()),
                "priority follows the session that started playing last");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.getSessions(null, 0, null),
                "no filter, no MEDIA_CONTENT_CONTROL / listener -> SecurityException");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.getSessions(null, 0, OTHER),
                "another app's package filter without permission -> SecurityException");
        throwsType(IllegalArgumentException.class, "does not belong", () -> e.core.getSessions(OTHER, 0, null),
                "componentName of another package -> IllegalArgumentException");
        throwsType(SecurityException.class, "INTERACT_ACROSS_USERS_FULL", () -> e.core.getSessions(null, 10, PKG),
                "same-app filter, other user -> SecurityException");
        e.h.listenerEnabled.add(PKG);
        eq(e.core.getSessions(PKG, 0, null).size(), 2, "own enabled notification listener component -> all active sessions");
        e.h.listenerEnabled.clear();
        e.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        eq(e.core.getSessions(null, 0, null).size(), 2, "MEDIA_CONTENT_CONTROL -> all active sessions of the user");
        e.h.granted.add(C.INTERACT_ACROSS_USERS_FULL);
        eq(e.core.getSessions(null, C.USER_ALL, null).size(), 2, "USER_ALL with permissions -> every user's active sessions");
        eq(e.core.getSessions(null, 0, "com.nothing").size(), 0, "filter of a package without sessions -> empty");
        c.r.setActive(true);
        c.r.setActive(false);
        eq(e.core.getSessions(null, 0, null).size(), 2, "deactivated session drops out");
    }

    static void listeners() {
        group = "listeners";
        Env e = new Env();
        FakeActiveListener pkgL = new FakeActiveListener();
        e.core.addSessionsListener(pkgL, null, 0, PKG);
        eq(e.core.packageListenerCountForTest(), 1, "same-app filter listener added without permission");
        eq(pkgL.links.size(), 1, "listener linked to death");
        Sess a = create(e, "a");
        eq(pkgL.calls.size(), 0, "notification is asynchronous (posted, as AOSP's MessageHandler)");
        e.h.drain();
        eq(pkgL.last(), Collections.emptyList(), "created (inactive) session -> empty active list");
        a.r.setActive(true);
        e.h.drain();
        eq(pkgL.last(), Collections.singletonList(a.r.getSessionToken()), "activation -> listener gets the active token");
        int before = pkgL.calls.size();
        a.r.setActive(false);
        a.r.setActive(true);
        a.r.setActive(false);
        e.h.drain();
        eq(pkgL.calls.size(), before + 1, "pending pushes for the same key are replaced (one delivery)");
        eq(pkgL.last(), Collections.emptyList(), "... carrying the final state");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.addSessionsListener(new FakeActiveListener(), null, 0, null),
                "global listener without permission -> SecurityException");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.addSessionsListener(new FakeActiveListener(), null, 0, OTHER),
                "another package's filter without permission -> SecurityException");
        e.core.addSessionsListener(null, null, 0, PKG);
        check(true, "null listener ignored (AOSP logs and returns)");
        e.core.addSessionsListener(pkgL, null, 0, PKG);
        eq(e.core.packageListenerCountForTest(), 1, "same listener added twice -> once");
        FakeActiveListener other = new FakeActiveListener();
        other.binder = pkgL.binder;
        e.core.removeSessionsListenerForPackage(other);
        eq(e.core.packageListenerCountForTest(), 0, "removed by binder identity (a new wrapper of the same binder)");
        eq(pkgL.links.size(), 0, "... and its death link removed through the stored wrapper");
        e.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        FakeActiveListener g = new FakeActiveListener();
        e.core.addSessionsListener(g, null, 0, null);
        eq(e.core.sessionsListenerCountForTest(), 1, "global listener with MEDIA_CONTENT_CONTROL");
        a.r.setActive(true);
        e.h.drain();
        eq(g.last(), Collections.singletonList(a.r.getSessionToken()), "global listener notified");
        g.die();
        eq(e.core.sessionsListenerCountForTest(), 0, "listener death -> removed (AOSP binderDied)");
        FakeActiveListener failing = new FakeActiveListener();
        e.core.addSessionsListener(failing, null, 0, null);
        failing.failCalls = true;
        a.r.setActive(false);
        e.h.drain();
        eq(e.core.sessionsListenerCountForTest(), 0, "listener whose call fails with RemoteException -> removed");
        FakeActiveListener deadL = new FakeActiveListener();
        deadL.deadOnLink = true;
        e.core.addSessionsListener(deadL, null, 0, null);
        eq(e.core.sessionsListenerCountForTest(), 0, "already-dead listener not added");
        FakeActiveListener revoke = new FakeActiveListener();
        e.core.addSessionsListener(revoke, null, 0, null);
        e.h.granted.remove(C.MEDIA_CONTENT_CONTROL);
        e.core.updateActiveSessionListeners();
        eq(e.core.sessionsListenerCountForTest(), 0, "permission gone -> listener disconnected (updateActiveSessionListeners)");
        eq(revoke.last(), Collections.emptyList(), "... after an empty list");
        FakeActiveListener ownComp = new FakeActiveListener();
        e.h.listenerEnabled.add(PKG);
        e.core.addSessionsListener(ownComp, PKG, 0, null);
        eq(e.core.sessionsListenerCountForTest(), 1, "enabled notification listener component -> global listener allowed");
        e.core.removeSessionsListener(ownComp);
        eq(e.core.sessionsListenerCountForTest(), 0, "removeSessionsListener");
        eq(ownComp.links.size(), 0, "... and its death link removed");
        FakeSession2Listener s2 = new FakeSession2Listener();
        e.core.addSession2TokensListener(s2, 0);
        e.core.addSession2TokensListener(s2, 0);
        eq(e.core.session2ListenerCountForTest(), 1, "Session2 tokens listener registered once");
        e.core.removeSession2TokensListener(s2);
        eq(e.core.session2ListenerCountForTest(), 0, "Session2 tokens listener removed");
        throwsType(SecurityException.class, null, () -> e.core.addSession2TokensListener(new FakeSession2Listener(), 10),
                "Session2 listener for another user -> SecurityException");
    }

    static void state() {
        group = "state";
        Env e = new Env();
        Sess s = create(e, "s");
        FakeControllerCb c = new FakeControllerCb();
        s.r.registerCallback(PKG, c);
        s.r.setMetadata("META1", 1000, "desc");
        eq(c.events.size(), 0, "metadata push is asynchronous");
        e.h.drain();
        eq(c.lastMetadata, "META1", "controller gets onMetadataChanged");
        eq(s.r.getMetadata(), "META1", "getMetadata returns the stored metadata");
        s.r.setMetadata(null, -1, null);
        e.h.drain();
        eq(c.lastMetadata, null, "setMetadata(null) is stored and PUSHED as null (R2-C)");
        eq(s.r.getMetadata(), null, "... and getMetadata is null");
        s.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        e.h.drain();
        check(c.lastState instanceof FakeState && ((FakeState) c.lastState).state == C.STATE_PLAYING, "playback state pushed");
        s.r.setPlaybackState(null);
        e.h.drain();
        eq(c.lastState, null, "setPlaybackState(null) clears and pushes null");
        eq(s.r.getPlaybackState(), null, "... getPlaybackState null");
        check(!s.r.checkPlaybackActiveState(true) && !s.r.checkPlaybackActiveState(false), "null state is 'unknown' for both expectations");
        Map<String, Object> ex = bundle("k", "v");
        s.r.setExtras(ex);
        ex.put("k", "mutated");
        e.h.drain();
        eq(c.lastExtras, bundle("k", "v"), "extras copied on set (AOSP new Bundle(extras))");
        check(s.r.getExtras() != s.r.getExtras(), "getExtras hands out copies");
        s.r.setExtras(null);
        e.h.drain();
        eq(c.lastExtras, null, "setExtras(null) pushed as null");
        s.r.setQueueFromBinder(Arrays.asList("q1", "q2"));
        e.h.drain();
        eq(c.lastQueue, Arrays.asList("q1", "q2"), "queue from the ParcelableListBinder pushed");
        eq(s.r.getQueue(), Arrays.asList("q1", "q2"), "getQueue");
        s.r.resetQueue();
        e.h.drain();
        eq(c.lastQueue, null, "resetQueue pushes null");
        eq(s.r.getQueue(), null, "... getQueue null");
        s.r.setQueueTitle("Title");
        e.h.drain();
        check(c.events.contains("queueTitle:Title"), "queue title pushed");
        eq(s.r.getQueueTitle(), "Title", "getQueueTitle");
        s.r.sendEvent("ev", bundle("x", 1));
        e.h.drain();
        check(c.events.contains("event:ev:{x=1}"), "sendEvent delivered to the controller");
        s.r.setRatingType(3);
        eq(s.r.getRatingType(), 3, "rating type");
        s.r.setLaunchPendingIntent("PI");
        eq(s.r.getLaunchPendingIntent(), "PI", "launch pending intent");
        s.r.setFlags(1);
        eq(s.r.getFlags(), 1L, "flags");
        c.events.clear();
        s.r.setMetadata("M", 10, "d");
        s.r.setPlaybackState(new FakeState(C.STATE_PAUSED));
        s.r.setQueueTitle("T2");
        e.h.drain();
        eq(c.events, Arrays.asList("metadata:M", "state:State(2@0)", "queueTitle:T2"), "pushes keep call order");
        s.r.setCurrentVolume(5);
        e.h.drain();
        check(c.events.get(c.events.size() - 1).startsWith("volume:"), "setCurrentVolume pushes volume info");
    }

    static void controllerCallbacks() {
        group = "controllerCallbacks";
        Env e = new Env();
        Sess s = create(e, "s");
        FakeControllerCb c1 = new FakeControllerCb(), c2 = new FakeControllerCb();
        s.r.registerCallback(PKG, c1);
        s.r.registerCallback(PKG, c1);
        eq(s.r.controllerCallbackCountForTest(), 1, "same callback registered once");
        eq(c1.links.size(), 1, "controller callback linked to death");
        s.r.registerCallback(PKG, c2);
        eq(s.r.controllerCallbackCountForTest(), 2, "two controllers");
        c2.die();
        eq(s.r.controllerCallbackCountForTest(), 1, "controller callback death -> unregistered");
        FakeControllerCb alias = new FakeControllerCb();
        alias.binder = c1.binder;
        s.r.unregisterCallback(alias);
        eq(s.r.controllerCallbackCountForTest(), 0, "unregister by binder identity");
        eq(c1.links.size(), 0, "... death link removed");
        FakeControllerCb failing = new FakeControllerCb();
        s.r.registerCallback(PKG, failing);
        failing.failCalls = true;
        s.r.setMetadata("x", 1, "d");
        e.h.drain();
        eq(s.r.controllerCallbackCountForTest(), 0, "callback failing with RemoteException dropped on push");
        FakeControllerCb deadC = new FakeControllerCb();
        deadC.deadOnLink = true;
        s.r.registerCallback(PKG, deadC);
        eq(s.r.controllerCallbackCountForTest(), 0, "already-dead callback not kept");
        FakeControllerCb c3 = new FakeControllerCb();
        s.r.registerCallback(PKG, c3);
        s.r.destroySession();
        check(!c3.events.contains("destroyed"), "onSessionDestroyed is posted, not synchronous");
        e.h.drain();
        check(c3.events.contains("destroyed"), "destroy -> onSessionDestroyed to every controller");
        eq(c3.links.size(), 0, "... after unlinking its death recipient");
        eq(s.r.controllerCallbackCountForTest(), 0, "... and the callback list is cleared");
        eq(s.r.getRef().get(), null, "stubs' record reference released (calls now hit 'destroyed session')");
        s.r.setMetadata("late", 1, "d");
        e.h.drain();
        check(!c3.events.contains("metadata:late"), "no pushes after destroy");
    }

    static void transport() {
        group = "transport";
        Env e = new Env();
        Sess s = create(e, "s");
        s.r.play(PKG);
        eq(s.cb.last(), "onPlay " + PKG + " " + PID + " " + UID, "play -> onPlay(pkg, callingPid, callingUid)");
        s.r.pause(PKG); eq(s.cb.last(), "onPause " + PKG, "pause");
        s.r.stop(PKG); eq(s.cb.last(), "onStop " + PKG, "stop");
        s.r.next(PKG); eq(s.cb.last(), "onNext " + PKG, "next");
        s.r.previous(PKG); eq(s.cb.last(), "onPrevious " + PKG, "previous");
        s.r.fastForward(PKG); eq(s.cb.last(), "onFastForward " + PKG, "fastForward");
        s.r.rewind(PKG); eq(s.cb.last(), "onRewind " + PKG, "rewind");
        s.r.seekTo(PKG, 4200); eq(s.cb.last(), "onSeekTo " + PKG + " 4200", "seekTo");
        s.r.skipToQueueItem(PKG, 7); eq(s.cb.last(), "onSkipToTrack " + PKG + " 7", "skipToQueueItem -> onSkipToTrack");
        s.r.rate(PKG, "R5"); eq(s.cb.last(), "onRate " + PKG + " R5", "rate");
        s.r.setPlaybackSpeed(PKG, 1.5f); eq(s.cb.last(), "onSetPlaybackSpeed " + PKG + " 1.5", "setPlaybackSpeed");
        s.r.prepare(PKG); eq(s.cb.last(), "onPrepare " + PKG + " " + PID + " " + UID, "prepare");
        s.r.prepareFromMediaId(PKG, "m1", null); eq(s.cb.last(), "onPrepareFromMediaId " + PKG + " m1", "prepareFromMediaId");
        s.r.prepareFromSearch(PKG, "q", null); eq(s.cb.last(), "onPrepareFromSearch " + PKG + " q", "prepareFromSearch");
        s.r.prepareFromUri(PKG, "u://x", null); eq(s.cb.last(), "onPrepareFromUri " + PKG + " u://x", "prepareFromUri");
        s.r.playFromMediaId(PKG, "m2", bundle("a", 1)); eq(s.cb.last(), "onPlayFromMediaId " + PKG + " m2", "playFromMediaId");
        eq(s.cb.lastArgs.get(0), bundle("a", 1), "... extras forwarded");
        s.r.playFromSearch(PKG, "q2", null); eq(s.cb.last(), "onPlayFromSearch " + PKG + " q2", "playFromSearch");
        s.r.playFromUri(PKG, "u://y", null); eq(s.cb.last(), "onPlayFromUri " + PKG + " u://y", "playFromUri");
        s.r.sendCustomAction(PKG, "act", null); eq(s.cb.last(), "onCustomAction " + PKG + " act", "sendCustomAction");
        s.r.sendCommand(PKG, "cmd", null, "RR"); eq(s.cb.last(), "onCommand " + PKG + " " + PID + " " + UID + " cmd", "sendCommand");
        eq(s.cb.lastArgs.get(1), "RR", "... result receiver forwarded");
        check(s.r.sendMediaButtonFromController(PKG, down(C.KEYCODE_MEDIA_PLAY)), "controller sendMediaButton -> true");
        check(s.cb.last().startsWith("onMediaButtonFromController " + PKG), "... via onMediaButtonFromController");
        throwsType(IllegalArgumentException.class, "does not belong", () -> s.r.play(OTHER),
                "controller package not of the calling uid -> IllegalArgumentException (tempAllowlist's enforcePackageName)");
        s.cb.failCalls = true;
        check(!s.r.sendMediaButtonFromController(PKG, down(C.KEYCODE_MEDIA_PLAY)), "RemoteException from the session -> sendMediaButton false");
        s.r.play(PKG);
        check(e.h.logs.stream().anyMatch(l -> l.contains("Remote failure in play")), "RemoteException in play is logged (AOSP Slog.e), not thrown");
        s.cb.failCalls = false;
        e.h.callingUid = OTHER_UID;
        e.h.callingPid = 999;
        s.r.play(OTHER);
        eq(s.cb.last(), "onPlay " + OTHER + " 999 " + OTHER_UID, "a remote controller's identity is reported as is");
        check(e.h.noEquiv.contains("tempAllowlist"), "cross-uid FGS allowlist recorded as [NO-EQUIV], none granted");
    }

    static void death() {
        group = "death";
        Env e = new Env();
        FakeActiveListener l = new FakeActiveListener();
        e.core.addSessionsListener(l, null, 0, PKG);
        Sess s = create(e, "s");
        s.r.setActive(true);
        FakeControllerCb c = new FakeControllerCb();
        s.r.registerCallback(PKG, c);
        e.h.drain();
        eq(l.last(), Collections.singletonList(s.r.getSessionToken()), "active before the owner dies");
        s.cb.die();
        check(s.r.isClosed(), "owner ISessionCallback death -> session destroyed (onSessionDied)");
        eq(s.cb.links.size(), 0, "owner death link removed on close");
        e.h.drain();
        eq(l.last(), Collections.emptyList(), "listeners told the session is gone");
        check(c.events.contains("destroyed"), "controllers told onSessionDestroyed");
        eq(e.core.getSessions(null, 0, PKG), Collections.emptyList(), "getSessions no longer lists it");
        s.r.destroySession();
        check(e.h.logs.stream().anyMatch(x -> x.contains("already destroyed")), "second destroy ignored (AOSP warning)");
        Env lim = new Env();
        List<Sess> all = new ArrayList<>();
        for (int i = 0; i < 100; i++) all.add(create(lim, "s" + i));
        all.get(0).r.destroySession();
        check(create(lim, "again").r != null, "destroy decrements the per-uid count");
        Sess d = create(e, "d");
        d.r.setActive(true);
        d.r.close();
        check(!d.r.isActive(), "a destroyed session is never active");
    }

    static void mediaButtonSession() {
        group = "mediaButtonSession";
        Env e = new Env();
        PlayerStateMonitor m = e.core.playerStateMonitor();
        Sess a = create(e, "a"), b = create(e, "b");
        eq(e.core.mediaButtonSessionForTest(), null, "no playback -> no media button session");
        m.onPlaybackConfigChanged(Arrays.asList(player(1, UID, true, 1)));
        e.h.drain();
        eq(e.core.mediaButtonSessionForTest(), a.r, "playback of this uid -> its top-priority session (no state matches)");
        b.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        e.h.drain();
        eq(e.core.mediaButtonSessionForTest(), b.r, "session whose PlaybackState matches the playback wins (AOSP findMediaButtonSession)");
        m.onPlaybackConfigChanged(Arrays.asList(player(1, UID, false, 1)));
        e.h.drain();
        a.r.setPlaybackState(new FakeState(C.STATE_PAUSED));
        b.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        eq(e.core.mediaButtonSessionForTest(), a.r, "playback stopped -> the session whose state says 'not playing' matches");
        b.r.destroySession();
        a.r.destroySession();
        eq(e.core.mediaButtonSessionForTest(), null, "media button session removed -> none (no fallback within the app)");
        check(e.core.lastMediaButtonReceiverForTest() == null, "no receiver remembered (sessions had none)");
        Env e2 = new Env();
        Sess x = create(e2, "x");
        e2.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(player(7, UID, true, 4)));
        e2.h.drain();
        eq(e2.core.mediaButtonSessionForTest(), null, "USAGE_ALARM playback ignored (filter_session_audio_playback_by_usage)");
        e2.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(new PlayerConfig(8, UID, true, 1, C.PLAYER_TYPE_JAM_SOUNDPOOL)));
        e2.h.drain();
        eq(e2.core.mediaButtonSessionForTest(), null, "SoundPool player does not trigger an update (AOSP listener)");
        Sess y = create(e2, "y");
        eq(e2.core.mediaButtonSessionForTest(), x.r, "... but a later addSession re-evaluates: the uid played last");
        check(y.r != null, "second session created");
        PlayerStateMonitor pm = new PlayerStateMonitor(new HashSet<>());
        pm.onPlaybackConfigChanged(Arrays.asList(player(1, 10001, true, 1)));
        pm.onPlaybackConfigChanged(Arrays.asList(player(1, 10001, true, 1), player(2, 10002, true, 1)));
        eq(pm.getSortedAudioPlaybackClientUids(), Arrays.asList(10002, 10001), "lastly started uid first");
        pm.onPlaybackConfigChanged(Arrays.asList(player(1, 10001, true, 1), player(2, 10002, false, 1)));
        eq(pm.getSortedAudioPlaybackClientUids(), Arrays.asList(10001, 10002), "an inactive first uid yields to the first active one");
        check(pm.isPlaybackActive(10001) && !pm.isPlaybackActive(10002), "isPlaybackActive per uid");
        check(pm.hasUidPlayedAudioLast(10001), "hasUidPlayedAudioLast");
        pm.cleanUpAudioPlaybackUids(10001);
        eq(pm.getSortedAudioPlaybackClientUids(), Arrays.asList(10001), "cleanUp drops inactive uids behind the media button uid");
        Env e3 = new Env();
        Sess p = create(e3, "p");
        p.r.setMediaButtonReceiver(new FakePI(1), false);
        e3.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(player(1, UID, true, 1)));
        e3.h.drain();
        check(e3.core.lastMediaButtonReceiverForTest() != null, "media button session's receiver remembered");
        FakeSessionChanged sc = new FakeSessionChanged();
        e3.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        e3.core.addOnMediaKeyEventSessionChangedListener(sc, PKG);
        eq(e3.core.mediaKeyEventSessionChangedListenerCountForTest(), 1, "media key session listener added with MEDIA_CONTENT_CONTROL");
        e3.core.setSessionPolicies(p.r.getSessionToken(), UID, SessionPriorityStack.SESSION_POLICY_IGNORE_BUTTON_SESSION);
        eq(e3.core.mediaButtonSessionForTest(), null, "IGNORE_BUTTON_SESSION policy removes it as media button session");
        eq(sc.calls.get(sc.calls.size() - 1), PKG + ":null", "listener told: no session, last receiver's package");
        eq(e3.core.getSessionPolicies(p.r.getSessionToken(), UID), SessionPriorityStack.SESSION_POLICY_IGNORE_BUTTON_SESSION, "getSessionPolicies");
        sc.die();
        eq(e3.core.mediaKeyEventSessionChangedListenerCountForTest(), 0, "media key session listener death -> removed");
    }

    static void mediaKeys() {
        group = "mediaKeys";
        Env e = new Env();
        Sess s = create(e, "s");
        e.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(player(1, UID, true, 1)));
        e.h.drain();
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        check(s.cb.last() != null && s.cb.last().startsWith("onMediaButton " + PKG + " " + PID + " " + UID), "app media key -> media button session's onMediaButton with the caller's identity");
        e.core.dispatchMediaKeyEvent(PKG, true, down(C.KEYCODE_MEDIA_NEXT), false);
        check(s.cb.last().startsWith("onMediaButton android " + PID + " " + C.SYSTEM_UID), "asSystemService -> reported as the system (\"android\", SYSTEM_UID)");
        int n = s.cb.calls.size();
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_VOLUME_UP), false);
        e.core.dispatchMediaKeyEvent(PKG, false, null, false);
        eq(s.cb.calls.size(), n, "non-media / null key ignored");
        e.h.setupComplete = false;
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        eq(s.cb.calls.size(), n, "user setup not complete -> not dispatched (AOSP)");
        e.h.setupComplete = true;
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_PLAY_PAUSE), false);
        eq(s.cb.calls.size(), n, "PLAY_PAUSE DOWN is held (voice key tracking)");
        e.core.dispatchMediaKeyEvent(PKG, false, up(C.KEYCODE_MEDIA_PLAY_PAUSE), false);
        eq(s.cb.calls.size(), n + 2, "... UP dispatches DOWN then UP");
        check(s.cb.calls.get(n).contains("DOWN") && s.cb.calls.get(n + 1).contains("UP"), "... in that order");
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_HEADSETHOOK), false);
        e.core.dispatchMediaKeyEvent(PKG, false, new FakeKey(C.KEYCODE_HEADSETHOOK, 0, 1, C.FLAG_LONG_PRESS, 100), false);
        eq(e.h.voiceInputs, 1, "HEADSETHOOK long press -> voice input (AOSP default)");
        eq(s.cb.calls.size(), n + 2, "... and no media button sent");
        e.core.dispatchMediaKeyEvent(PKG, false, new FakeKey(C.KEYCODE_MEDIA_NEXT, 0, 0, 0, 100, true), false);
        eq(s.cb.calls.size(), n + 2, "canceled key ignored");
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), true);
        eq(e.h.wakeLockHeld, 1, "needWakeLock -> wake lock acquired");
        check(s.cb.last().endsWith("seq=0"), "... sequence id = last timeout id");
        FakeResultReceiver rr = (FakeResultReceiver) s.cb.lastArgs.get(0);
        rr.send(0);
        eq(e.h.wakeLockHeld, 0, "session result -> wake lock released");
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), true);
        e.h.advance(MediaSessionCore.WAKELOCK_TIMEOUT);
        eq(e.h.wakeLockHeld, 0, "no result -> released after WAKELOCK_TIMEOUT");
        ((FakeResultReceiver) s.cb.lastArgs.get(0)).send(0);
        eq(e.h.wakeLockHeld, 0, "late result after the timeout ignored");
        Object tok = s.r.getSessionToken();
        check(e.core.dispatchMediaKeyEventToSessionAsSystemService(PKG, down(C.KEYCODE_MEDIA_PAUSE), tok, UID), "to-session dispatch by token -> true");
        check(s.cb.last().startsWith("onMediaButton android"), "... as system");
        check(!e.core.dispatchMediaKeyEventToSessionAsSystemService(PKG, down(C.KEYCODE_MEDIA_PAUSE), new FakeToken(UID, new Object()), UID), "unknown token -> false");
        Env e2 = new Env();
        Sess r = create(e2, "r");
        r.r.setMediaButtonReceiver(new FakePI(1), false);
        e2.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(player(1, UID, true, 1)));
        e2.h.drain();
        r.r.destroySession();
        e2.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_PLAY), false);
        check(e2.h.sent.size() == 1 && e2.h.sent.get(0).startsWith("PI ") && e2.h.sent.get(0).contains("reported=" + PKG),
                "no session -> last media button receiver's PendingIntent gets the key");
        Env e3 = new Env();
        e3.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_PLAY), false);
        eq(e3.h.sent.size(), 0, "no session, no receiver -> nothing (AOSP)");
        FakeDispatched fd = new FakeDispatched();
        throwsType(SecurityException.class, "MEDIA_CONTENT_CONTROL", () -> e.core.addOnMediaKeyEventDispatchedListener(fd), "dispatched-listener without MEDIA_CONTENT_CONTROL -> SecurityException");
        e.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        e.core.addOnMediaKeyEventDispatchedListener(fd);
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_STOP), false);
        check(fd.calls.size() == 1 && fd.calls.get(0).contains(PKG), "dispatched listener told which session got the key");
        e.core.removeOnMediaKeyEventDispatchedListener(fd);
        eq(fd.links.size(), 0, "dispatched listener removed and unlinked");
        FakeDispatched fdDead = new FakeDispatched();
        e.core.addOnMediaKeyEventDispatchedListener(fdDead);
        eq(fdDead.links.size(), 1, "dispatched listener linked to death");
        fdDead.die();
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_STOP), false);
        eq(fdDead.calls.size(), 0, "dead dispatched listener dropped (binderDied)");
    }

    static void volume() {
        group = "volume";
        Env e = new Env();
        Sess s = create(e, "s");
        s.r.setActive(true);
        s.r.adjustVolumeFromController(PKG, PKG, C.ADJUST_RAISE, C.FLAG_SHOW_UI | C.FLAG_PLAY_SOUND);
        eq(e.h.audio.size(), 0, "local adjust is posted");
        e.h.drain();
        eq(e.h.audio, Arrays.asList("stream 3 1 5"), "local session -> adjustStreamVolume(stream of its attributes, dir, flags)");
        s.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        e.h.audio.clear();
        s.r.adjustVolumeFromController(PKG, PKG, C.ADJUST_RAISE, C.FLAG_SHOW_UI | C.FLAG_PLAY_SOUND);
        e.h.drain();
        eq(e.h.audio, Arrays.asList("stream 3 1 1"), "FLAG_PLAY_SOUND dropped while playing");
        e.h.audio.clear();
        s.r.setVolumeToFromController(PKG, PKG, 9, 0);
        e.h.drain();
        eq(e.h.audio, Arrays.asList("set 3 9 0"), "local setVolumeTo -> setStreamVolume");
        VolumeInfo v = s.r.getVolumeAttributes();
        check(v.playbackType == C.PLAYBACK_TYPE_LOCAL && v.maxVolume == 15 && v.currentVolume == 7, "local PlaybackInfo from stream volumes");
        FakeRemoteVolume rv = new FakeRemoteVolume();
        throwsType(SecurityException.class, "Only System UI", () -> e.core.registerRemoteSessionCallback(rv), "remote volume callback without STATUS_BAR_SERVICE -> SecurityException");
        e.h.granted.add(C.STATUS_BAR_SERVICE);
        e.core.registerRemoteSessionCallback(rv);
        eq(e.core.remoteVolumeControllerCountForTest(), 1, "registered with STATUS_BAR_SERVICE");
        FakeControllerCb c = new FakeControllerCb();
        s.r.registerCallback(PKG, c);
        s.r.setPlaybackToRemote(C.VOLUME_CONTROL_ABSOLUTE, 20, "cid");
        e.h.drain();
        check(c.lastVolume != null && c.lastVolume.playbackType == C.PLAYBACK_TYPE_REMOTE && c.lastVolume.maxVolume == 20, "switch to remote pushes volume info");
        check(rv.calls.contains("sessionChanged:Token(" + UID + ")"), "remote volume controller told the default remote session");
        s.r.setCurrentVolume(10);
        e.h.drain();
        e.h.audio.clear();
        s.r.adjustVolumeFromController(PKG, PKG, C.ADJUST_RAISE, 0);
        check(s.cb.last().startsWith("onAdjustVolume " + PKG + " " + PID + " " + UID + " 1"), "remote adjust -> session onAdjustVolume");
        eq(s.r.getVolumeAttributes().currentVolume, 11, "optimistic volume reported");
        check(rv.calls.stream().anyMatch(x -> x.startsWith("volumeChanged:")), "remote volume controllers notified");
        e.h.drain();
        eq(c.lastVolume.currentVolume, 11, "optimistic volume pushed");
        e.h.advance(SessionRecordCore.OPTIMISTIC_VOLUME_TIMEOUT);
        eq(s.r.getVolumeAttributes().currentVolume, 10, "optimistic volume cleared after the timeout");
        eq(c.lastVolume.currentVolume, 10, "... and the real volume pushed");
        s.r.setVolumeToFromController(PKG, PKG, 99, 0);
        eq(s.cb.last(), "onSetVolumeTo " + PKG + " 20", "remote setVolumeTo clamped to max");
        int calls = s.cb.calls.size();
        s.r.adjustVolumeFromController(PKG, PKG, C.ADJUST_TOGGLE_MUTE, 0);
        eq(s.cb.calls.size(), calls, "mute on remote playback not supported");
        s.r.setPlaybackToRemote(C.VOLUME_CONTROL_FIXED, 20, null);
        s.r.adjustVolumeFromController(PKG, PKG, C.ADJUST_RAISE, 0);
        eq(s.cb.calls.size(), calls, "FIXED volume -> no adjustment");
        check(!s.r.canHandleVolumeKey(), "FIXED remote cannot handle volume keys");
        e.h.audio.clear();
        e.core.dispatchVolumeKeyEventToSessionAsSystemService(PKG, PKG, down(C.KEYCODE_VOLUME_UP), s.r.getSessionToken(), UID);
        e.h.drain();
        eq(e.h.audio, Arrays.asList("suggested " + C.USE_DEFAULT_STREAM_TYPE + " 1 " + (C.FLAG_FROM_KEY | C.FLAG_SHOW_UI | C.FLAG_VIBRATE)),
                "to-session volume key, session cannot handle it -> default handling");
        s.r.setPlaybackToLocal(new FakeAttrs(3));
        e.h.drain();
        e.h.audio.clear();
        e.core.dispatchVolumeKeyEventToSessionAsSystemService(PKG, PKG, down(C.KEYCODE_VOLUME_DOWN), s.r.getSessionToken(), UID);
        e.h.drain();
        eq(e.h.audio, Arrays.asList("stream 3 -1 " + C.FLAG_SHOW_UI), "to-session volume key -> session adjust (FLAG_SHOW_UI)");
        Env e2 = new Env();
        e2.core.dispatchVolumeKeyEvent(PKG, PKG, true, down(C.KEYCODE_VOLUME_UP), C.USE_DEFAULT_STREAM_TYPE, false);
        eq(e2.h.audio.size(), 0, "no-session volume key adjust is posted");
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested " + C.USE_DEFAULT_STREAM_TYPE + " 1 " + (C.FLAG_FROM_KEY | C.FLAG_SHOW_UI | C.FLAG_VIBRATE)),
                "volume key, no session -> adjustSuggestedStreamVolume(FROM_KEY|SHOW_UI|VIBRATE)");
        e2.h.audio.clear();
        e2.core.dispatchVolumeKeyEvent(PKG, PKG, true, up(C.KEYCODE_VOLUME_UP), 3, false);
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested 3 0 " + (C.FLAG_FROM_KEY | C.FLAG_PLAY_SOUND | C.FLAG_VIBRATE)), "key UP -> direction 0 with PLAY_SOUND|VIBRATE");
        e2.h.audio.clear();
        e2.core.dispatchVolumeKeyEvent(PKG, PKG, true, down(C.KEYCODE_VOLUME_MUTE), 3, false);
        e2.core.dispatchVolumeKeyEvent(PKG, PKG, true, new FakeKey(C.KEYCODE_VOLUME_MUTE, 0, 1, 0, 100), 3, false);
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested 3 " + C.ADJUST_TOGGLE_MUTE + " " + (C.FLAG_FROM_KEY | C.FLAG_SHOW_UI | C.FLAG_VIBRATE)), "mute key: one TOGGLE_MUTE on the first DOWN");
        e2.h.audio.clear();
        e2.core.dispatchVolumeKeyEvent(PKG, PKG, false, down(C.KEYCODE_VOLUME_UP), 3, true);
        e2.h.drain();
        eq(e2.h.audio.size(), 0, "musicOnly and music not active -> skipped");
        Sess p = create(e2, "p");
        p.r.setActive(true);
        p.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        e2.core.dispatchAdjustVolume(PKG, PKG, C.USE_DEFAULT_STREAM_TYPE, C.ADJUST_LOWER, 0);
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested " + C.USE_DEFAULT_STREAM_TYPE + " -1 0"), "playing local session (stream inactive) -> its useSuggested adjust on the default stream");
        e2.h.audio.clear();
        e2.h.activeStreams.add(3);
        e2.core.dispatchAdjustVolume(PKG, PKG, 2, C.ADJUST_LOWER, 0);
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested 3 -1 0"), "session stream active -> adjustSuggested on it");
        e2.h.audio.clear();
        e2.core.dispatchAdjustVolume(PKG, PKG, 3, C.ADJUST_LOWER, 0);
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested 3 -1 0"), "suggested stream active -> preferred over the session");
        e2.h.audio.clear();
        e2.h.activeStreams.clear();
        e2.h.callingUid = OTHER_UID;
        e2.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(player(3, OTHER_UID, true, 1)));
        e2.h.drain();
        e2.core.dispatchAdjustVolume(OTHER, OTHER, 3, C.ADJUST_RAISE, 0);
        e2.h.drain();
        eq(e2.h.audio, Arrays.asList("suggested 3 1 0"), "caller uid playing and session of another uid -> session ignored (sessionless_vol_key_zero_cooldown)");
        Env e4 = new Env();
        e4.h.granted.add(C.STATUS_BAR_SERVICE);
        FakeRemoteVolume rv2 = new FakeRemoteVolume();
        e4.core.registerRemoteSessionCallback(rv2);
        eq(rv2.links.size(), 1, "remote volume callback linked to death");
        e4.core.unregisterRemoteSessionCallback(rv2);
        eq(e4.core.remoteVolumeControllerCountForTest(), 0, "unregisterRemoteSessionCallback removes it");
        eq(rv2.links.size(), 0, "... and its death link removed");
    }

    static void systemGates() {
        group = "systemGates";
        Env e = new Env();
        Sess s = create(e, "s");
        throwsType(SecurityException.class, "MODIFY_PHONE_STATE", () -> s.r.setFlags(C.FLAG_EXCLUSIVE_GLOBAL_PRIORITY), "global priority flag without MODIFY_PHONE_STATE -> SecurityException");
        eq(s.r.getFlags(), 0L, "... flags unchanged");
        throwsType(SecurityException.class, "SET_MEDIA_KEY_LISTENER", () -> e.core.setOnMediaKeyListener(new FakeMediaKeyListener()), "setOnMediaKeyListener without permission");
        throwsType(SecurityException.class, "SET_VOLUME_KEY_LONG_PRESS_LISTENER", () -> e.core.setOnVolumeKeyLongPressListener(new FakeLongPress()), "setOnVolumeKeyLongPressListener without permission");
        throwsType(SecurityException.class, "Only System UI", () -> e.core.unregisterRemoteSessionCallback(new FakeRemoteVolume()), "unregisterRemoteSessionCallback without STATUS_BAR_SERVICE");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.getMediaKeyEventSession(PKG), "getMediaKeyEventSession without permission");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.getMediaKeyEventSessionPackageName(PKG), "getMediaKeyEventSessionPackageName without permission");
        throwsType(SecurityException.class, "Missing permission", () -> e.core.addOnMediaKeyEventSessionChangedListener(new FakeSessionChanged(), PKG), "addOnMediaKeyEventSessionChangedListener without permission");
        throwsType(SecurityException.class, "MEDIA_CONTENT_CONTROL", () -> e.core.removeOnMediaKeyEventDispatchedListener(new FakeDispatched()), "removeOnMediaKeyEventDispatchedListener without permission");
        throwsType(IllegalArgumentException.class, "does not belong", () -> e.core.getMediaKeyEventSession(OTHER), "getMediaKeyEventSession for another package -> IllegalArgumentException first");
        check(e.h.systemOnly.size() >= 8, "each refusal logged as [SYSTEM] (" + e.h.systemOnly.size() + ")");
        e.h.granted.add(C.MODIFY_PHONE_STATE);
        s.r.setFlags(C.FLAG_EXCLUSIVE_GLOBAL_PRIORITY);
        check(s.r.isSystemPriority(), "with MODIFY_PHONE_STATE -> global priority session");
        check(!e.core.isGlobalPriorityActive(), "inactive global priority session is not 'active'");
        Sess other = create(e, "o");
        other.r.setActive(true);
        s.r.setActive(true);
        check(e.core.isGlobalPriorityActive(), "isGlobalPriorityActive after setActive");
        e.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        eq(e.core.getSessions(null, 0, null).get(0), s.r.getSessionToken(), "global priority session listed first");
        eq(e.core.getMediaKeyEventSession(PKG), s.r.getSessionToken(), "global priority session is the media key session");
        eq(e.core.getMediaKeyEventSessionPackageName(PKG), PKG, "... package");
        int n = s.cb.calls.size();
        e.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        eq(s.cb.calls.size(), n, "app may not dispatch to the global priority session (uid != SYSTEM_UID)");
        s.r.destroySession();
        check(!e.core.isGlobalPriorityActive(), "destroying it clears the global priority session");
        Env k = new Env();
        Sess ks = create(k, "k");
        k.core.playerStateMonitor().onPlaybackConfigChanged(Arrays.asList(player(1, UID, true, 1)));
        k.h.drain();
        k.h.granted.add(C.SET_MEDIA_KEY_LISTENER);
        FakeMediaKeyListener mkl = new FakeMediaKeyListener();
        k.core.setOnMediaKeyListener(mkl);
        eq(mkl.links.size(), 1, "media key listener linked to death");
        int before = ks.cb.calls.size();
        k.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        eq(ks.cb.calls.size(), before, "media key listener gets the key first");
        ((FakeResultReceiver) mkl.receivers.get(0)).send(C.RESULT_MEDIA_KEY_HANDLED);
        k.h.advance(MediaSessionCore.MEDIA_KEY_LISTENER_TIMEOUT);
        eq(ks.cb.calls.size(), before, "HANDLED -> not dispatched further, timeout cancelled");
        k.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        ((FakeResultReceiver) mkl.receivers.get(1)).send(0);
        eq(ks.cb.calls.size(), before + 1, "NOT_HANDLED -> normal dispatch");
        k.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        k.h.advance(MediaSessionCore.MEDIA_KEY_LISTENER_TIMEOUT);
        eq(ks.cb.calls.size(), before + 2, "no answer -> normal dispatch after MEDIA_KEY_LISTENER_TIMEOUT");
        mkl.die();
        k.core.dispatchMediaKeyEvent(PKG, false, down(C.KEYCODE_MEDIA_NEXT), false);
        eq(ks.cb.calls.size(), before + 3, "media key listener death -> cleared, keys go to the session");
        k.h.granted.add(C.SET_VOLUME_KEY_LONG_PRESS_LISTENER);
        FakeLongPress lp = new FakeLongPress();
        k.core.setOnVolumeKeyLongPressListener(lp);
        k.core.dispatchVolumeKeyEvent(PKG, PKG, true, down(C.KEYCODE_VOLUME_UP), 3, false);
        k.core.dispatchVolumeKeyEvent(PKG, PKG, true, new FakeKey(C.KEYCODE_VOLUME_UP, 0, 1, C.FLAG_LONG_PRESS, 100), 3, false);
        eq(lp.calls.size(), 2, "volume long press -> listener gets first DOWN and the long press");
        k.h.drain();
        check(k.h.audio.isEmpty(), "... and the volume is not adjusted");
    }

    static void misc() {
        group = "misc";
        Env e = new Env();
        check(!e.core.isTrusted(PKG, PID, UID), "isTrusted: no MEDIA_CONTENT_CONTROL, no listener -> false");
        check(!e.core.isTrusted("com.absent", PID, UID), "isTrusted: invisible package -> false");
        e.h.listenerEnabled.add(PKG);
        check(e.core.isTrusted(PKG, PID, UID), "isTrusted: enabled listener with matching uid -> true");
        check(!e.core.isTrusted(PKG, PID, OTHER_UID), "isTrusted: package/uid mismatch -> false");
        e.h.listenerEnabled.clear();
        e.h.granted.add(C.MEDIA_CONTENT_CONTROL);
        check(e.core.isTrusted(OTHER, 1, OTHER_UID), "isTrusted: MEDIA_CONTENT_CONTROL -> true");
        e.h.granted.clear();
        e.core.setCustomMediaKeyDispatcher("com.x.Dispatcher");
        e.core.setCustomMediaSessionPolicyProvider("com.x.Provider");
        check(!e.core.hasCustomMediaKeyDispatcher("com.x.Dispatcher") && !e.core.hasCustomMediaSessionPolicyProvider("com.x.Provider"),
                "custom dispatcher / provider stay null (services.jar types; [NO-EQUIV])");
        check(e.h.noEquiv.contains("customDispatcher") && e.h.noEquiv.contains("customPolicy"), "... recorded");
        throwsType(NullPointerException.class, null, () -> e.core.setSessionPolicies(new FakeToken(UID, new Object()), UID, 1), "setSessionPolicies unknown token -> NullPointerException (AOSP 17)");
        eq(e.core.getSessionPolicies(new FakeToken(UID, new Object()), UID), 0, "getSessionPolicies unknown token -> 0");
        Sess s = create(e, "s");
        throwsType(IllegalArgumentException.class, "activity", () -> s.r.setMediaButtonReceiver(new FakePI(2), true), "activity media button receiver, target >= V -> IllegalArgumentException");
        e.h.targetSdk = 34;
        s.r.setMediaButtonReceiver(new FakePI(2), true);
        eq(s.r.getMediaButtonReceiver(), null, "... target < V -> ignored");
        s.r.setMediaButtonReceiver(new FakePI(1), false);
        eq(s.r.getMediaButtonReceiver().getPackageName(), PKG, "broadcast PendingIntent receiver keeps the session package");
        s.r.setMediaButtonReceiver(null, false);
        eq(s.r.getMediaButtonReceiver(), null, "null PendingIntent clears the receiver");
        throwsType(IllegalArgumentException.class, "does not belong", () -> s.r.setMediaButtonBroadcastReceiver(new FakeComponent(OTHER, "R"), OTHER), "broadcast receiver of another package -> IllegalArgumentException");
        throwsType(IllegalArgumentException.class, "Invalid component", () -> s.r.setMediaButtonBroadcastReceiver(new FakeComponent(PKG, "Nope"), PKG), "unresolvable receiver, target >= U -> IllegalArgumentException");
        e.h.targetSdk = 33;
        s.r.setMediaButtonBroadcastReceiver(new FakeComponent(PKG, "Nope"), PKG);
        eq(s.r.getMediaButtonReceiver(), null, "... target < U -> ignored");
        e.h.receivers.add(PKG + "/Rcv");
        s.r.setMediaButtonBroadcastReceiver(new FakeComponent(PKG, "Rcv"), PKG);
        eq(s.r.getMediaButtonReceiver().getPackageName(), PKG, "valid broadcast receiver component set");
        char[] longName = new char[1100];
        Arrays.fill(longName, 'a');
        e.h.receivers.add(PKG + "/" + new String(longName));
        throwsType(IllegalArgumentException.class, "too long", () -> s.r.setMediaButtonBroadcastReceiver(new FakeComponent(PKG, new String(longName)), PKG), "receiver name too long -> IllegalArgumentException");
        s.r.setMediaButtonBroadcastReceiver(null, null);
        eq(s.r.getMediaButtonReceiver(), null, "null component clears the receiver");
        s.r.setSessionPolicies(SessionPriorityStack.SESSION_POLICY_IGNORE_BUTTON_RECEIVER);
        s.r.setMediaButtonReceiver(new FakePI(1), false);
        eq(s.r.getMediaButtonReceiver(), null, "IGNORE_BUTTON_RECEIVER policy -> receiver ignored");
        Sess u = create(e, "u");
        eq(u.r.getUserEngagementStateForTest(), SessionRecordCore.USER_ENGAGEMENT_UNSET, "engagement unset at start");
        u.r.setPlaybackState(new FakeState(C.STATE_PLAYING));
        e.h.drain();
        eq(u.r.getUserEngagementStateForTest(), SessionRecordCore.USER_PERMANENTLY_ENGAGED, "playing -> permanently engaged");
        eq(e.core.userEngagedFgsCountForTest(UID), 1, "... tracked as user engaged");
        u.r.setPlaybackState(new FakeState(C.STATE_PAUSED));
        e.h.drain();
        eq(u.r.getUserEngagementStateForTest(), SessionRecordCore.USER_TEMPORARILY_ENGAGED, "paused -> temporarily engaged");
        e.core.expireTempEngagedSessions();
        e.h.drain();
        eq(u.r.getUserEngagementStateForTest(), SessionRecordCore.USER_DISENGAGED, "expireTempEngagedSessions -> disengaged");
        eq(e.core.userEngagedFgsCountForTest(UID), 0, "... no longer tracked");
        Sess w = create(e, "w");
        w.r.setPlaybackState(new FakeState(C.STATE_PAUSED));
        e.h.advance(SessionRecordCore.TEMP_USER_ENGAGED_DURATION_MS);
        eq(w.r.getUserEngagementStateForTest(), SessionRecordCore.USER_DISENGAGED, "temporary engagement expires after the AOSP default duration");
        check(!e.h.noEquiv.contains("logFgsApi"), "no FGS API log before setActive / close");
        w.r.setActive(true);
        w.r.destroySession();
        check(e.h.noEquiv.contains("fgsMedia") && e.h.noEquiv.contains("usageStats") && e.h.noEquiv.contains("logFgsApi"),
                "ActivityManagerInternal / UsageStats side effects recorded as [NO-EQUIV]");
    }

    static void position() {
        group = "position";
        eq(SessionRecordCore.updatedPosition(1000, 1f, 5000, 7000, -1), 3000L, "position advances by speed * elapsed");
        eq(SessionRecordCore.updatedPosition(1000, 2f, 5000, 7000, -1), 5000L, "... at speed 2");
        eq(SessionRecordCore.updatedPosition(1000, 1f, 5000, 7000, 2500), 2500L, "... clamped to the duration");
        eq(SessionRecordCore.updatedPosition(1000, -1f, 5000, 7000, -1), 0L, "... and at 0 when rewinding past the start");
        Env e = new Env();
        Sess s = create(e, "s");
        s.r.setMetadata("m", 60_000, "d");
        s.r.setPlaybackState(new FakeState(C.STATE_PLAYING, 1000, 1.5f, e.h.now));
        e.h.now += 2000;
        FakeState st = (FakeState) s.r.getPlaybackState();
        check(st.position == 4000 && st.updateTime == e.h.now, "getPlaybackState: position updated to now while PLAYING (" + st + ")");
        s.r.setPlaybackState(new FakeState(C.STATE_PAUSED, 1000, 1f, e.h.now - 5000));
        eq(((FakeState) s.r.getPlaybackState()).position, 1000L, "PAUSED: position not advanced");
        s.r.setPlaybackState(new FakeState(C.STATE_PLAYING, 1000, 1f, 0));
        eq(((FakeState) s.r.getPlaybackState()).position, 1000L, "unknown update time (0): not advanced");
    }

    public static void main(String[] a) {
        String[] expected = a;
        identity(); getSessions(); listeners(); state(); controllerCallbacks(); transport();
        death(); mediaButtonSession(); mediaKeys(); volume(); systemGates(); misc(); position();
        int total = 0, failed = 0;
        boolean zero = false;
        System.out.println();
        System.out.println("Checks executed per group:");
        for (String g : expected) {
            int[] c = COUNTS.getOrDefault(g, new int[2]);
            System.out.printf("  %-20s %3d executed, %d failed%s%n", g, c[0], c[1], c[0] == 0 ? "   <-- ZERO EXECUTED" : "");
            total += c[0];
            failed += c[1];
            if (c[0] == 0) zero = true;
        }
        for (String g : COUNTS.keySet()) {
            if (!Arrays.asList(expected).contains(g)) { System.out.println("  unexpected group " + g); zero = true; }
        }
        System.out.println("RESULT " + (total - failed) + "/" + total + " PASS, " + failed + " failed, groups=" + expected.length
                + (zero ? " (a group executed zero checks)" : ""));
        System.exit(failed == 0 && !zero && total > 0 ? 0 : 1);
    }
}
'''


def main():
    static = binding_identity_checks()
    for ok, label in static:
        print('%s  [bindingIdentity] %s' % ('PASS' if ok else 'FAIL', label))
    jdk = jdk_bin()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        pkg = d / 'src/adapter/media'
        pkg.mkdir(parents=True)
        for src in SRCS:
            shutil.copy(src, pkg / src.name)
        (pkg / 'MediaSessionHostTest.java').write_text(TEST)
        out = d / 'classes'
        subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(out)]
                       + [str(pkg / s.name) for s in SRCS] + [str(pkg / 'MediaSessionHostTest.java')],
                       check=True)
        r = subprocess.run([str(jdk / 'java'), '-ea', '-cp', str(out), 'adapter.media.MediaSessionHostTest']
                           + GROUPS, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        # Independent of the Java side: count PASS/FAIL lines per group from the output.
        per = {g: 0 for g in GROUPS}
        for line in r.stdout.splitlines():
            m = re.match(r'(PASS|FAIL)  \[(\w+)\]', line)
            if m and m.group(2) in per:
                per[m.group(2)] += 1
        empty = [g for g, n in per.items() if n == 0]
        if empty:
            print('host_media_session_test: groups with zero executed checks: ' + ', '.join(empty))
            raise SystemExit(1)
        sfail = sum(1 for ok, _ in static if not ok)
        print('  bindingIdentity      %2d executed, %d failed (source checks, Python side)' % (len(static), sfail))
        raise SystemExit(r.returncode or (1 if sfail or len(static) < 7 else 0))


if __name__ == '__main__':
    main()
