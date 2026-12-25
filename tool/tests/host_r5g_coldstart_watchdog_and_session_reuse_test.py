#!/usr/bin/env python3
"""Host behavioral + mutation test for Round r5g fixes:
  Part A: AppSchedulerBridge off-main-thread cold-start LOAD watchdog + heavy-bind
          ApplicationForegrounded flush (prevents OHOS 5s/10s LOAD_TIMEOUT APP_FREEZE
          kills on heavy cold-start Android apps).
  Part B: WindowSessionAdapter main SceneSession reuse across task root -> child
          Activity (preconnected & RC-56 preserved), live mBySession -> addTaskWindow
          sync, and main-window SessionInfo wait (prevents wsErr=14 -> ADD_INVALID_DISPLAY).

Compiles real extracted production methods from AppSchedulerBridge.java and
WindowSessionAdapter.java and verifies 10/10 targeted mutants are killed.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ASB_REL = "src/framework/app-bridge/activity/java/AppSchedulerBridge.java"
WSA_REL = "src/framework/app-bridge/window/java/WindowSessionAdapter.java"


def extract_method(text: str, signature: str) -> str:
    start = text.index(signature)
    tok = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    clean = tok.sub(lambda m: " " * len(m.group()), text)
    brace = clean.index("{", start)
    depth = 0
    for i in range(brace, len(clean)):
        if clean[i] == "{":
            depth += 1
        elif clean[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise ValueError(f"unclosed method: {signature}")


def extract_slice(text: str, start_marker: str, end_marker: str) -> str:
    s = text.index(start_marker)
    e = text.index(end_marker, s)
    return text[s:e]


ASB_STUBS = {
    "adapter/core/AdapterLog.java": """
package adapter.core;
public final class AdapterLog {
    public static boolean on(int level) { return false; }
    public static final int DEBUG = 3, INFO = 4;
    public static void d(String t, String m) {}
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void e(String t, String m) {}
    public static void e(String t, String m, Throwable tr) {}
}
""",
    "android/os/Looper.java": """
package android.os;
public final class Looper {
    private static final Looper MAIN = new Looper();
    public static Looper getMainLooper() { return MAIN; }
}
""",
    "android/os/Handler.java": """
package android.os;
import java.util.concurrent.CopyOnWriteArrayList;
public class Handler {
    public static final CopyOnWriteArrayList<Runnable> POSTED = new CopyOnWriteArrayList<>();
    public Handler(Looper l) {}
    public boolean post(Runnable r) { POSTED.add(r); return true; }
    public boolean postDelayed(Runnable r, long ms) { POSTED.add(r); return true; }
    public void removeCallbacks(Runnable r) { POSTED.remove(r); }
}
""",
}

ASB_DRIVER = r"""
package adapter.activity;

import android.os.Handler;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public final class R5gAsbDriver {
    static void check(boolean ok, String msg) {
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    public static void main(String[] args) throws Exception {
        // 1. Fast bind (< delay): arm -> main reaches launch immediately -> attached once, heavyBind stays 0
        AsbProd.reset();
        Handler.POSTED.clear();
        AsbProd.nativeOnScheduleLaunchAbilityEntry(0x1001L);
        check(Handler.POSTED.size() == 1, "launch-posted-to-main");
        // Simulate main looper finishing bind quickly and running doScheduleLaunchAbility
        Handler.POSTED.remove(0).run();
        check(AsbProd.attachCount(0x1001L) == 1, "fast-bind-attached-once");
        check(AsbProd.heavyBindCount() == 0, "fast-bind-heavy-zero");
        Thread.sleep(220L);
        check(AsbProd.attachCount(0x1001L) == 1, "fast-bind-no-second-attach-after-delay");
        check(AsbProd.heavyBindCount() == 0, "fast-bind-heavy-still-zero");

        // Normal notifyForegroundDeferred while heavyBind==0 && waiters==0 posts to main looper
        Handler.POSTED.clear();
        AsbProd.notifyForegroundDeferred(55);
        check(Handler.POSTED.size() == 1, "fast-fg-posted-to-main");
        check(AsbProd.fgFlushed.isEmpty(), "fast-fg-not-flushed-off-main");
        Handler.POSTED.remove(0).run();
        check(AsbProd.fgFlushed.size() == 1 && AsbProd.fgFlushed.get(0) == 55, "fast-fg-ran-on-main");

        // 2. Heavy slow bind (> delay): main thread stays blocked in handleBindApplication()
        AsbProd.reset();
        Handler.POSTED.clear();
        AsbProd.nativeOnScheduleLaunchAbilityEntry(0x2002L);
        check(Handler.POSTED.size() == 1, "heavy-launch-posted");
        // Do NOT drain Handler.POSTED yet: wait for LOAD watchdog to fire off-main-thread
        long deadline = System.currentTimeMillis() + 1500L;
        while (AsbProd.attachCount(0x2002L) == 0 && System.currentTimeMillis() < deadline) {
            Thread.sleep(15L);
        }
        check(AsbProd.attachCount(0x2002L) == 1, "heavy-bind-watchdog-attached-off-main");
        check(AsbProd.heavyBindCount() == 1, "heavy-bind-counter-incremented");

        // OH AppMS now delivers ScheduleForegroundApplication while main thread is STILL blocked
        AsbProd.notifyForegroundDeferred(77);
        deadline = System.currentTimeMillis() + 1500L;
        while (AsbProd.fgFlushed.isEmpty() && System.currentTimeMillis() < deadline) {
            Thread.sleep(15L);
        }
        check(AsbProd.fgFlushed.size() == 1 && AsbProd.fgFlushed.get(0) == 77,
                "heavy-bind-fg-flushed-off-main (got=" + AsbProd.fgFlushed + ")");

        // Main thread finally finishes handleBindApplication() and runs doScheduleLaunchAbility
        Handler.POSTED.remove(0).run();
        check(AsbProd.attachCount(0x2002L) == 1, "heavy-bind-no-duplicate-attach-on-main");
        check(AsbProd.heavyBindCount() == 0, "heavy-bind-counter-cleared-on-main");

        // Subsequent notifyForegroundDeferred goes back to normal main-looper path
        Handler.POSTED.clear();
        AsbProd.fgFlushed.clear();
        AsbProd.notifyForegroundDeferred(88);
        check(Handler.POSTED.size() == 1, "post-heavy-fg-back-to-main");

        // 3. Clean ability cancels pending watchdog & releases heavy-bind count cleanly
        AsbProd.reset();
        Handler.POSTED.clear();
        AsbProd.nativeOnScheduleLaunchAbilityEntry(0x3003L);
        AsbProd.nativeOnScheduleCleanAbilityEntry(0x3003L);
        Thread.sleep(220L);
        check(AsbProd.attachCount(0x3003L) == 0, "clean-cancels-pending-watchdog");
        check(AsbProd.heavyBindCount() == 0, "clean-keeps-heavy-zero");

        // Clean after watchdog already fired must decrement sHeavyBindActive
        AsbProd.reset();
        Handler.POSTED.clear();
        AsbProd.nativeOnScheduleLaunchAbilityEntry(0x4004L);
        deadline = System.currentTimeMillis() + 1500L;
        while (AsbProd.attachCount(0x4004L) == 0 && System.currentTimeMillis() < deadline) {
            Thread.sleep(15L);
        }
        check(AsbProd.heavyBindCount() == 1, "pre-clean-heavy-1");
        AsbProd.nativeOnScheduleCleanAbilityEntry(0x4004L);
        check(AsbProd.heavyBindCount() == 0, "clean-after-fire-decrements-heavy");

        System.out.println("PASS r5g-asb-load-watchdog");
    }
}
"""

WSA_STUBS = {
    "adapter/core/AdapterLog.java": ASB_STUBS["adapter/core/AdapterLog.java"],
    "android/os/IBinder.java": """
package android.os;
public interface IBinder {}
""",
    "android/os/SystemClock.java": """
package android.os;
public final class SystemClock {
    public static long uptimeMillis() { return System.currentTimeMillis(); }
}
""",
    "android/os/Looper.java": ASB_STUBS["android/os/Looper.java"],
    "android/os/Handler.java": ASB_STUBS["android/os/Handler.java"],
    "android/view/WindowManager.java": """
package android.view;
import android.os.IBinder;
public interface WindowManager {
    class LayoutParams {
        public static final int TYPE_BASE_APPLICATION = 1;
        public static final int TYPE_APPLICATION = 2;
        public static final int FIRST_APPLICATION_WINDOW = 1;
        public static final int LAST_APPLICATION_WINDOW = 99;
        public IBinder token;
        public int type = TYPE_BASE_APPLICATION;
    }
}
""",
    "android/view/IWindow.java": """
package android.view;
import android.os.IBinder;
public interface IWindow {
    IBinder asBinder();
}
""",
    "android/view/InputChannel.java": """
package android.view;
public class InputChannel { public void copyTo(InputChannel o) {} }
""",
    "android/view/InsetsState.java": """
package android.view;
public class InsetsState { public void set(InsetsState o) {} }
""",
    "android/graphics/Rect.java": """
package android.graphics;
public class Rect { public Rect(int l,int t,int r,int b){} }
""",
    "android/window/WindowRelayoutResult.java": """
package android.window;
import android.graphics.Rect;
public class WindowRelayoutResult {
    public static class Frames { public float compatScale; public Rect attachedFrame; }
    public Frames frames = new Frames();
}
""",
    "adapter/core/OhTokenRegistry.java": """
package adapter.core;
import android.os.IBinder;
import java.util.concurrent.ConcurrentHashMap;
public final class OhTokenRegistry {
    public static final ConcurrentHashMap<Long, IBinder> byOh = new ConcurrentHashMap<>();
    public static final ConcurrentHashMap<IBinder, Long> byAndroid = new ConcurrentHashMap<>();
    public static final ConcurrentHashMap<IBinder, Integer> mainSession = new ConcurrentHashMap<>();
    public static void reset() { byOh.clear(); byAndroid.clear(); mainSession.clear(); }
    public static void bind(long oh, IBinder tok) { byOh.put(oh, tok); byAndroid.put(tok, oh); }
    public static IBinder findByOhToken(long oh) { return byOh.get(oh); }
    public static Long findOhToken(IBinder tok) { return tok == null ? null : byAndroid.get(tok); }
    public static int getMainSessionId(IBinder tok) {
        if (tok == null) return -1;
        Integer v = mainSession.get(tok);
        return v == null ? -1 : v;
    }
    public static void setMainSessionId(IBinder tok, int id) {
        if (tok == null) return;
        if (id > 0) mainSession.put(tok, id); else mainSession.remove(tok);
    }
}
""",
    "adapter/activity/AdapterTaskManager.java": """
package adapter.activity;
import android.os.IBinder;
import java.util.concurrent.ConcurrentHashMap;
public final class AdapterTaskManager {
    private static final AdapterTaskManager INST = new AdapterTaskManager();
    public static AdapterTaskManager getInstance() { return INST; }
    public final ConcurrentHashMap<IBinder, Object> tasks = new ConcurrentHashMap<>();
    public final ConcurrentHashMap<IBinder, Integer> sessionIds = new ConcurrentHashMap<>();
    public final ConcurrentHashMap<IBinder, Long> rootOh = new ConcurrentHashMap<>();
    public final ConcurrentHashMap<IBinder, Boolean> rootWillNot = new ConcurrentHashMap<>();
    public int onRootConnectedCalls = 0;
    public IBinder lastConnectedTok;
    public int lastConnectedPid = -1;
    public void reset() {
        tasks.clear(); sessionIds.clear(); rootOh.clear(); rootWillNot.clear();
        onRootConnectedCalls = 0; lastConnectedTok = null; lastConnectedPid = -1;
    }
    public Object taskOf(IBinder tok) { return tok == null ? null : tasks.get(tok); }
    public boolean needsTaskWindow(IBinder tok) { return tok != null && tasks.containsKey(tok); }
    public int sessionIdOf(IBinder tok) { Integer v = sessionIds.get(tok); return v == null ? -1 : v; }
    public boolean rootWillNotConnect(IBinder tok) { return Boolean.TRUE.equals(rootWillNot.get(tok)); }
    public long rootOhTokenOf(IBinder tok) { Long v = rootOh.get(tok); return v == null ? 0L : v; }
    public void onRootWindowConnected(IBinder tok, int pid) {
        onRootConnectedCalls++;
        lastConnectedTok = tok;
        lastConnectedPid = pid;
        for (IBinder k : tasks.keySet()) sessionIds.put(k, pid);
    }
}
""",
    "adapter/activity/AppSchedulerBridge.java": """
package adapter.activity;
import java.util.concurrent.atomic.AtomicInteger;
public final class AppSchedulerBridge {
    public static final AtomicInteger beginWaitCalls = new AtomicInteger(0);
    public static final AtomicInteger endWaitCalls = new AtomicInteger(0);
    public static void reset() { beginWaitCalls.set(0); endWaitCalls.set(0); }
    public static void beginSessionInfoWait() { beginWaitCalls.incrementAndGet(); }
    public static void endSessionInfoWait() { endWaitCalls.incrementAndGet(); }
    public static void enterSessionInfoWait() { beginSessionInfoWait(); }
    public static void exitSessionInfoWait() { endSessionInfoWait(); }
}
""",
    "adapter/window/WindowCallbackBridge.java": """
package adapter.window;
import android.os.IBinder;
public final class WindowCallbackBridge {
    public static int lastRebindSession = -1;
    public static void reset() { lastRebindSession = -1; }
    public static void rebindSessionWindow(int sid, IBinder w) { lastRebindSession = sid; }
    public static void clearRebindForSession(int sid) {}
}
""",
    "adapter/window/InputEventBridge.java": """
package adapter.window;
import android.os.IBinder;
import android.view.InputChannel;
public final class InputEventBridge {
    private static final InputEventBridge INST = new InputEventBridge();
    public static InputEventBridge getInstance() { return INST; }
    public InputChannel createInputChannelPair(IBinder w, int s, String n) { return new InputChannel(); }
}
""",
}

WSA_DRIVER = r"""
package adapter.window;

import adapter.activity.AdapterTaskManager;
import adapter.activity.AppSchedulerBridge;
import adapter.core.OhTokenRegistry;
import android.os.IBinder;
import android.view.IWindow;
import android.view.WindowManager;

public final class R5gWsaDriver {
    static final class Tok implements IBinder { final String name; Tok(String n) { name = n; } }
    static final class Win implements IWindow { final Tok b = new Tok("win"); public IBinder asBinder() { return b; } }

    static void check(boolean ok, String msg) {
        if (!ok) throw new AssertionError("FAIL: " + msg);
    }

    public static void main(String[] args) throws Exception {
        WsaProd wsa = new WsaProd();
        AdapterTaskManager tasks = AdapterTaskManager.getInstance();

        // 1. #155 Whoscall: root preconnected persistentId=240 into sPreconnectedSessions +
        //    OhTokenRegistry.setMainSessionId(rootTok, 240); child inherits ohToken -> MUST reuse 240!
        wsa.reset();
        OhTokenRegistry.reset();
        tasks.reset();
        AppSchedulerBridge.reset();
        WindowCallbackBridge.reset();

        Tok root1 = new Tok("whoscall-launcher");
        Tok child1 = new Tok("whoscall-onboarding");
        long oh1 = 0x1111L;
        OhTokenRegistry.bind(oh1, root1);
        OhTokenRegistry.setMainSessionId(root1, 240);
        WsaProd.sPreconnectedSessions.put(oh1, 240);
        wsa.ohToPid.put(oh1, 240);
        tasks.tasks.put(root1, new Object());
        tasks.tasks.put(child1, new Object());
        tasks.rootOh.put(child1, oh1);
        tasks.rootWillNot.put(child1, Boolean.TRUE);

        WindowManager.LayoutParams lp1 = new WindowManager.LayoutParams();
        lp1.token = child1;
        int rc1 = wsa.addToDisplayProbe(new Win(), lp1);
        check(rc1 == 100, "preconnected-reuse-succeeded (rc=" + rc1 + ")");
        check(wsa.nativeCreateCalls == 0, "preconnected-reuse-zero-native-create (got=" + wsa.nativeCreateCalls + ")");
        check(WindowCallbackBridge.lastRebindSession == 240, "preconnected-rebound-240");
        check(!WsaProd.sPreconnectedSessions.containsKey(oh1), "preconnected-entry-consumed");
        check(OhTokenRegistry.getMainSessionId(root1) == -1, "root-main-session-cleared");
        check(tasks.lastConnectedPid == 240, "task-recorded-root-connected-240");

        // 1b. Preconnected session in sPreconnectedSessions ONLY (no OhTokenRegistry mainSessionId on root)
        wsa.reset();
        OhTokenRegistry.reset();
        tasks.reset();
        WindowCallbackBridge.reset();

        Tok root1b = new Tok("pre-only-root");
        Tok child1b = new Tok("pre-only-child");
        long oh1b = 0x1112L;
        OhTokenRegistry.bind(oh1b, root1b);
        WsaProd.sPreconnectedSessions.put(oh1b, 244);
        wsa.ohToPid.put(oh1b, 244);
        tasks.tasks.put(root1b, new Object());
        tasks.tasks.put(child1b, new Object());
        tasks.rootOh.put(child1b, oh1b);
        tasks.rootWillNot.put(child1b, Boolean.TRUE);

        WindowManager.LayoutParams lp1b = new WindowManager.LayoutParams();
        lp1b.token = child1b;
        int rc1b = wsa.addToDisplayProbe(new Win(), lp1b);
        check(rc1b == 100, "preconnected-only-reuse-succeeded");
        check(wsa.nativeCreateCalls == 0, "preconnected-only-zero-native-create");
        check(WindowCallbackBridge.lastRebindSession == 244, "preconnected-only-rebound-244");
        check(!WsaProd.sPreconnectedSessions.containsKey(oh1b), "preconnected-only-consumed");

        // 2. RC-56 preserved root mainSessionId (without sPreconnectedSessions) -> child MUST reuse 241!
        wsa.reset();
        OhTokenRegistry.reset();
        tasks.reset();
        WindowCallbackBridge.reset();

        Tok root2 = new Tok("rc56-root");
        Tok child2 = new Tok("rc56-child");
        long oh2 = 0x2222L;
        OhTokenRegistry.bind(oh2, root2);
        OhTokenRegistry.setMainSessionId(root2, 241);
        wsa.ohToPid.put(oh2, 241);
        tasks.tasks.put(root2, new Object());
        tasks.tasks.put(child2, new Object());
        tasks.rootOh.put(child2, oh2);
        tasks.rootWillNot.put(child2, Boolean.TRUE);

        WindowManager.LayoutParams lp2 = new WindowManager.LayoutParams();
        lp2.token = child2;
        int rc2 = wsa.addToDisplayProbe(new Win(), lp2);
        check(rc2 == 100, "rc56-root-reuse-succeeded");
        check(wsa.nativeCreateCalls == 0, "rc56-root-reuse-zero-native-create");
        check(WindowCallbackBridge.lastRebindSession == 241, "rc56-root-rebound-241");
        check(OhTokenRegistry.getMainSessionId(root2) == -1, "rc56-root-main-session-cleared");

        // 3. Live mBySession already holds persistentId=242 for ohToken -> sync task & route to addTaskWindow!
        wsa.reset();
        OhTokenRegistry.reset();
        tasks.reset();

        Tok root3 = new Tok("live-root");
        Tok child3 = new Tok("live-child");
        long oh3 = 0x3333L;
        OhTokenRegistry.bind(oh3, root3);
        wsa.ohToPid.put(oh3, 242);
        wsa.mBySession.put(242, new WsaProd.WindowSessionRecord(new Tok("rootWin"), new int[]{242, 1, 0, 1080, 2400, 0}));
        tasks.tasks.put(root3, new Object());
        tasks.tasks.put(child3, new Object());
        tasks.rootOh.put(child3, oh3);
        tasks.rootWillNot.put(child3, Boolean.TRUE);

        WindowManager.LayoutParams lp3 = new WindowManager.LayoutParams();
        lp3.token = child3;
        int rc3 = wsa.addToDisplayProbe(new Win(), lp3);
        check(rc3 == 200, "live-session-routed-to-addTaskWindow (rc=" + rc3 + ")");
        check(wsa.addTaskWindowCalls == 1, "live-session-addTaskWindow-called-once");
        check(wsa.nativeCreateCalls == 0, "live-session-zero-native-create");
        check(tasks.lastConnectedPid == 242, "live-session-synced-task-242");

        // 4. #192 Keeta: SessionInfo not yet arrived when child connects -> waits & succeeds once AMS delivers it!
        wsa.reset();
        OhTokenRegistry.reset();
        tasks.reset();
        AppSchedulerBridge.reset();

        Tok root4 = new Tok("keeta-splash");
        Tok child4 = new Tok("keeta-mp");
        long oh4 = 0x4444L;
        OhTokenRegistry.bind(oh4, root4);
        tasks.tasks.put(root4, new Object());
        tasks.tasks.put(child4, new Object());
        tasks.rootOh.put(child4, oh4);
        tasks.rootWillNot.put(child4, Boolean.TRUE);

        Thread amsDelivery = new Thread(() -> {
            try {
                Thread.sleep(60L);
                wsa.ohToPid.put(oh4, 243);
                WsaProd.notifySignal(oh4);
            } catch (InterruptedException ignored) {}
        });
        amsDelivery.start();

        WindowManager.LayoutParams lp4 = new WindowManager.LayoutParams();
        lp4.token = child4;
        int rc4 = wsa.addToDisplayProbe(new Win(), lp4);
        amsDelivery.join(2000L);
        check(rc4 == 300, "sessioninfo-wait-created-session (rc=" + rc4 + ")");
        check(wsa.nativeCreateCalls == 1, "sessioninfo-wait-called-nativeCreate-once");
        check(wsa.pidSeenAtNativeCreate == 243, "sessioninfo-present-at-nativeCreate (got=" + wsa.pidSeenAtNativeCreate + ")");
        check(AppSchedulerBridge.beginWaitCalls.get() == 1 && AppSchedulerBridge.endWaitCalls.get() == 1,
                "sessioninfo-wait-flushed-app-foregrounded");

        System.out.println("PASS r5g-wsa-session-reuse-and-wait");
    }
}
"""

MUTANTS = [
    (
        "R5G-M1_sla_skips_arm_load_watchdog",
        ASB_REL,
        "        armLoadWatchdog(ohTokenAddr);\n",
        "        // mutated: no armLoadWatchdog\n",
    ),
    (
        "R5G-M2_attach_allows_duplicate_attach",
        ASB_REL,
        "        if (sAttachedAbilityTokens.putIfAbsent(ohTokenAddr, Boolean.TRUE) != null) {\n"
        "            return false;\n"
        "        }",
        "        if (false && sAttachedAbilityTokens.putIfAbsent(ohTokenAddr, Boolean.TRUE) != null) {\n"
        "            return false;\n"
        "        }",
    ),
    (
        "R5G-M3_watchdog_skips_heavy_bind_increment",
        ASB_REL,
        "            sHeavyBindActive.incrementAndGet();",
        "            // mutated: skip increment",
    ),
    (
        "R5G-M4_main_reached_skips_heavy_bind_decrement",
        ASB_REL,
        "        if (ohTokenAddr != 0L && sLoadWatchdogFiredTokens.remove(ohTokenAddr) != null) {\n"
        "            sHeavyBindActive.decrementAndGet();\n"
        "        }",
        "        // mutated: skip decrement",
    ),
    (
        "R5G-M5_notify_fg_ignores_heavy_bind",
        ASB_REL,
        "        if (sSessionInfoWaiters.get() > 0 || sHeavyBindActive.get() > 0) {",
        "        if (sSessionInfoWaiters.get() > 0) {",
    ),
    (
        "R5G-M6_clean_ability_skips_clear_load_watchdog",
        ASB_REL,
        "        clearLoadWatchdogState(ohTokenAddr);",
        "        // mutated: skip clearLoadWatchdogState",
    ),
    (
        "R5G-M7_wsa_skips_live_session_task_window_route",
        WSA_REL,
        "            if (livePid > 0 && mBySession.containsKey(livePid)) {",
        "            if (false && livePid > 0 && mBySession.containsKey(livePid)) {",
    ),
    (
        "R5G-M8_wsa_skips_preconnected_session_reuse",
        WSA_REL,
        "                if (preId != null && preId > 0) {",
        "                if (false && preId != null && preId > 0) {",
    ),
    (
        "R5G-M9_wsa_skips_root_saved_session_reuse",
        WSA_REL,
        "                } else if (rootTok != null && rootTok != attrs.token) {",
        "                } else if (false && rootTok != null && rootTok != attrs.token) {",
    ),
    (
        "R5G-M10_wsa_skips_main_session_info_wait",
        WSA_REL,
        "        if (isMainAppWindow(windowType) && ohTokenAddr != 0L\n"
        "                && persistentIdForOhToken(ohTokenAddr) <= 0) {",
        "        if (false && isMainAppWindow(windowType) && ohTokenAddr != 0L\n"
        "                && persistentIdForOhToken(ohTokenAddr) <= 0) {",
    ),
]


def build_asb_prod(asb_src: str) -> str:
    # Verify production constant is 2500L before scaling down for fast unit execution
    if "static final long OH_LOAD_WATCHDOG_DELAY_MS = 2500L;" not in asb_src:
        raise AssertionError("Production OH_LOAD_WATCHDOG_DELAY_MS must be 2500L")
    block = extract_slice(
        asb_src,
        "    private static final java.util.concurrent.atomic.AtomicInteger sPendingForegroundRecordId =",
        "    public static void endSessionInfoWait()",
    )
    # Scale delays down for millisecond-fast deterministic unit test
    block = block.replace("OH_LOAD_WATCHDOG_DELAY_MS = 2500L;", "OH_LOAD_WATCHDOG_DELAY_MS = 100L;")
    block = block.replace("HEAVY_BIND_FG_FLUSH_DELAY_MS = 50L;", "HEAVY_BIND_FG_FLUSH_DELAY_MS = 10L;")

    sla_method = extract_method(asb_src, "    public static void nativeOnScheduleLaunchAbility(")
    do_sla_head = extract_slice(
        asb_src,
        "    private static void doScheduleLaunchAbility(",
        '        probeLog("[B47-SLA] ENTRY',
    ) + "\n    }\n"
    clean_head = extract_slice(
        asb_src,
        "    public static void nativeOnScheduleCleanAbility(",
        "        try {",
    ) + "\n    }\n"

    return (
        "package adapter.activity;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.os.Handler;\n"
        "import android.os.Looper;\n"
        "import java.util.*;\n"
        "import java.util.concurrent.*;\n"
        "import java.util.concurrent.atomic.*;\n"
        "public final class AsbProd {\n"
        '    static final String TAG = "AsbProd";\n'
        "    static final ConcurrentHashMap<Long, AtomicInteger> attaches = new ConcurrentHashMap<>();\n"
        "    static final CopyOnWriteArrayList<Integer> fgFlushed = new CopyOnWriteArrayList<>();\n"
        "    static void reset() {\n"
        "        attaches.clear(); fgFlushed.clear();\n"
        "        sLoadWatchdogs.values().forEach(f -> f.cancel(false));\n"
        "        sLoadWatchdogs.clear(); sAttachedAbilityTokens.clear(); sLoadWatchdogFiredTokens.clear();\n"
        "        sHeavyBindActive.set(0); sSessionInfoWaiters.set(0);\n"
        "        sPendingForegroundRecordId.set(Integer.MIN_VALUE);\n"
        "    }\n"
        "    static int attachCount(long tok) { AtomicInteger a = attaches.get(tok); return a == null ? 0 : a.get(); }\n"
        "    static int heavyBindCount() { return sHeavyBindActive.get(); }\n"
        "    static void probeLog(String s) {}\n"
        "    private static void nativeAttachAbilityThread(long tok) {\n"
        "        attaches.computeIfAbsent(tok, k -> new AtomicInteger(0)).incrementAndGet();\n"
        "    }\n"
        "    private static void nativeNotifyApplicationForegrounded(int recId) {\n"
        "        fgFlushed.add(recId);\n"
        "    }\n"
        "    public static void nativeOnScheduleLaunchAbilityEntry(long ohTok) {\n"
        '        nativeOnScheduleLaunchAbility(null, "pkg", "ab", 1, "{}", "{}", ohTok);\n'
        "    }\n"
        "    public static void nativeOnScheduleCleanAbilityEntry(long ohTok) {\n"
        "        nativeOnScheduleCleanAbility(null, ohTok, false);\n"
        "    }\n"
        + block
        + sla_method
        + do_sla_head
        + clean_head
        + "}\n"
    )


def build_wsa_prod(wsa_src: str) -> str:
    # Extract the exact production addToDisplayAsUser task/reuse/wait routing + waitForSessionInfo
    task_and_reuse = extract_slice(
        wsa_src,
        "        boolean connectsTaskSession = false;",
        "        // 2026-07-01 Phase 1a:",
    )
    wait_block = extract_slice(
        wsa_src,
        "        // r5g: An in-process trampoline child Activity",
        "        int[] sessionInfo;",
    )
    wait_fn = extract_method(wsa_src, "    static int waitForSessionInfo(")

    return (
        "package adapter.window;\n"
        "import adapter.core.AdapterLog;\n"
        "import android.graphics.Rect;\n"
        "import android.os.IBinder;\n"
        "import android.view.*;\n"
        "import android.window.WindowRelayoutResult;\n"
        "import java.util.concurrent.*;\n"
        "public final class WsaProd {\n"
        '    static final String TAG = "WsaProd";\n'
        "    static final long MAIN_SESSION_WAIT_MS = 1500L;\n"
        "    static final ConcurrentHashMap<Long, Integer> sPreconnectedSessions = new ConcurrentHashMap<>();\n"
        "    static final ConcurrentHashMap<Long, Object> sSessionInfoSignals = new ConcurrentHashMap<>();\n"
        "    static final ConcurrentHashMap<Long, Integer> ohToPid = new ConcurrentHashMap<>();\n"
        "    final ConcurrentHashMap<Integer, WindowSessionRecord> mBySession = new ConcurrentHashMap<>();\n"
        "    final ConcurrentHashMap<IBinder, Integer> mTaskRootWindows = new ConcurrentHashMap<>();\n"
        "    int nativeCreateCalls = 0;\n"
        "    int addTaskWindowCalls = 0;\n"
        "    int pidSeenAtNativeCreate = -1;\n"
        "    static final class WindowSessionRecord {\n"
        "        int sessionId, taskSessionId; boolean taskRootWindow; IBinder activityToken; int requestedVisibleTypes;\n"
        "        WindowSessionRecord(IBinder w, int[] info) { sessionId = info[0]; }\n"
        "    }\n"
        "    void reset() {\n"
        "        sPreconnectedSessions.clear(); sSessionInfoSignals.clear(); ohToPid.clear();\n"
        "        mBySession.clear(); mTaskRootWindows.clear();\n"
        "        nativeCreateCalls = 0; addTaskWindowCalls = 0; pidSeenAtNativeCreate = -1;\n"
        "    }\n"
        "    static void notifySignal(long oh) {\n"
        "        Object sig = sSessionInfoSignals.get(oh);\n"
        "        if (sig != null) synchronized (sig) { sig.notifyAll(); }\n"
        "    }\n"
        "    static int persistentIdForOhToken(long oh) { Integer p = ohToPid.get(oh); return p == null ? 0 : p; }\n"
        "    static boolean isMainAppWindow(int t) { return t == WindowManager.LayoutParams.TYPE_BASE_APPLICATION; }\n"
        "    void indexSession(WindowSessionRecord r) { mBySession.put(r.sessionId, r); }\n"
        "    void rememberAttrs(int s, WindowManager.LayoutParams a) {}\n"
        "    void applySystemBarRequest(int s, int t, int v, String tag) {}\n"
        "    void updateInputTruth(int s, int w, int h) {}\n"
        "    InsetsState buildBarInsetsState(int s, String tag) { return new InsetsState(); }\n"
        "    int buildAddDisplayFlags(WindowManager.LayoutParams a) { return 100; }\n"
        "    int addTaskWindow(IWindow w, WindowManager.LayoutParams a, String n, int v, InputChannel ic, WindowRelayoutResult r, InsetsState i) {\n"
        "        addTaskWindowCalls++; return 200;\n"
        "    }\n"
        + wait_fn
        + "\n"
        "    int addToDisplayProbe(IWindow window, WindowManager.LayoutParams attrs) {\n"
        "        int windowType = attrs.type;\n"
        "        int layerStackId = 0, width = 1080, height = 2400, requestedVisibleTypes = 0;\n"
        '        String windowName = "probe";\n'
        "        InputChannel outInputChannel = null;\n"
        "        WindowRelayoutResult outResult = new WindowRelayoutResult();\n"
        "        InsetsState insetsState = null;\n"
        "        long ohTokenAddr = 0L;\n"
        "        if (attrs.token != null) {\n"
        "            Long addr = adapter.core.OhTokenRegistry.findOhToken(attrs.token);\n"
        "            if (addr != null) ohTokenAddr = addr;\n"
        "        }\n"
        + task_and_reuse
        + "\n"
        + wait_block
        + "\n"
        "        nativeCreateCalls++;\n"
        "        pidSeenAtNativeCreate = persistentIdForOhToken(ohTokenAddr);\n"
        "        return pidSeenAtNativeCreate > 0 ? 300 : -9;\n"
        "    }\n"
        "}\n"
    )


def run_part(jdk: Path, stubs: dict[str, str], extra: dict[str, str], main_cls: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="r5g-test-") as tmp:
        root = Path(tmp)
        src = root / "src"
        cls = root / "classes"
        cls.mkdir()
        for rel, content in {**stubs, **extra}.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        files = sorted(str(p) for p in src.rglob("*.java"))
        c = subprocess.run([str(jdk / "javac"), "--release", "17", "-d", str(cls), *files],
                           capture_output=True, text=True)
        if c.returncode != 0:
            return False, "JAVAC_FAIL:\n" + c.stdout + c.stderr
        r = subprocess.run([str(jdk / "java"), "-cp", str(cls), main_cls],
                           capture_output=True, text=True, timeout=30)
        return r.returncode == 0, (r.stdout + r.stderr).strip()


def run_asb(jdk: Path, asb_src: str) -> tuple[bool, str]:
    prod = build_asb_prod(asb_src)
    return run_part(
        jdk,
        ASB_STUBS,
        {"adapter/activity/AsbProd.java": prod, "adapter/activity/R5gAsbDriver.java": ASB_DRIVER},
        "adapter.activity.R5gAsbDriver",
    )


def run_wsa(jdk: Path, wsa_src: str) -> tuple[bool, str]:
    prod = build_wsa_prod(wsa_src)
    # Remove WindowLayout reference from extracted reuse block for standalone stub compilation
    prod = prod.replace("android.view.WindowLayout.UNSPECIFIED_LENGTH", "-1")
    prod = prod.replace("android.view.WindowManagerGlobal.ADD_INVALID_DISPLAY", "-9")
    return run_part(
        jdk,
        WSA_STUBS,
        {"adapter/window/WsaProd.java": prod, "adapter/window/R5gWsaDriver.java": WSA_DRIVER},
        "adapter.window.R5gWsaDriver",
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-mutate", action="store_true")
    args = ap.parse_args()
    jdk = hostreq.jdk_bin("host_r5g_coldstart_watchdog_and_session_reuse_test")

    asb_src = (ROOT / ASB_REL).read_text()
    wsa_src = (ROOT / WSA_REL).read_text()

    ok_a, out_a = run_asb(jdk, asb_src)
    if not ok_a:
        print("BASELINE PART A FAILED:\n" + out_a, file=sys.stderr)
        return 1
    print(f"BASELINE PART A: {out_a}")

    ok_b, out_b = run_wsa(jdk, wsa_src)
    if not ok_b:
        print("BASELINE PART B FAILED:\n" + out_b, file=sys.stderr)
        return 1
    print(f"BASELINE PART B: {out_b}")

    if args.no_mutate:
        return 0

    killed = 0
    for name, rel, old, new in MUTANTS:
        base = asb_src if rel == ASB_REL else wsa_src
        cnt = base.count(old)
        if cnt != 1:
            print(f"BADPAT {name}: expected 1 match in {rel}, got {cnt}", file=sys.stderr)
            return 1
        mut = base.replace(old, new, 1)
        mok, mout = run_asb(jdk, mut) if rel == ASB_REL else run_wsa(jdk, mut)
        if mok:
            print(f"SURVIVED {name}: {mout}", file=sys.stderr)
            return 1
        killed += 1
        print(f"KILLED {name}")

    print(f"ALL PASS: baseline + {killed}/{len(MUTANTS)} mutants killed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
