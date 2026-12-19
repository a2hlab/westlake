/*
 * WindowSessionRecord.java
 *
 * Single per-window-session entity for the adapter's window domain.
 *
 * Before this record existed, one window's adapter-side state was spread over
 * sixteen parallel containers keyed by sessionId, declared in two blocks far
 * apart from the one place that cleaned them up.  That shape guarantees two
 * defects: the cleanup list drifts behind the declaration list (nine containers
 * were never cleaned and grew for the life of the process), and no single place
 * can answer "what does the adapter currently believe about this window".
 * All per-session state now lives here; WindowSessionAdapter keeps only the two
 * indices that reach a record, and dropping those two entries drops all of it —
 * adding a field needs no cleanup change at all.
 *
 * Identity: a window session has two keys and needs both.
 *   windowBinder  IWindow.asBinder() — the key every App-side call arrives with
 *   sessionId     OH SceneSession persistentId — the key every OH-side call and
 *                 every outbound window IPC uses
 *
 * Threading: written from the App main thread (addToDisplay / relayout / remove)
 * and from OH binder threads (the window-rect rotation callback).  Fields that
 * either side may write are volatile; the one check-and-set that must stay
 * atomic (the insets push arming) is markInsetsPushScheduled().
 *
 * "Unset" values are chosen so the pre-record behavior is preserved exactly:
 * a field that used to be a missing map entry reads as null / false / 0, and
 * lastViewVis uses VIS_UNSET because 0 is View.VISIBLE.
 */
package adapter.window;

import android.graphics.Rect;
import android.os.IBinder;
import android.view.SurfaceControl;
import android.view.WindowManager;

public final class WindowSessionRecord {

    /** lastViewVis before any relayout: View.VISIBLE is 0, so 0 cannot mean "unset". */
    public static final int VIS_UNSET = -1;

    // ---------------- identity ----------------
    /** IWindow.asBinder() of the owning window. */
    public final IBinder windowBinder;
    /** OH SceneSession persistentId. */
    public final int sessionId;
    /** OH RS surface node id, -1 when the session was adopted rather than created. */
    public final int surfaceNodeId;
    public final int displayId;
    /** OH WSError of the creating call; 0 on success. */
    public final int wsErr;

    /** Current OH-side window size.  The rotation callback rewrites it. */
    public volatile int width;
    public volatile int height;

    // ---------------- geometry ----------------
    /** Copy of the LayoutParams of the last relayout; null until the first one. */
    public volatile WindowManager.LayoutParams lastAttrs;
    /** Outputs of the last computeWindowFrame(): AOSP's own frame computation. */
    public volatile Rect shadowFrame;
    public volatile Rect parentFrame;
    public volatile Rect displayFrame;
    /** Last rect pushed to OH; used to skip a redundant UpdateProperty. */
    public volatile int[] pushedRect;
    /** Window origin in display coordinates: frame.left/top of the last computeWindowFrames(). */
    public volatile int frameX;
    public volatile int frameY;
    /** Last frame reverse-pushed via IWindow.resized (frame change, not just size). */
    public volatile Rect lastPushedFrame;
    /** App-requested visible insets types (addToDisplay param / updateRequestedVisibleTypes). */
    public volatile int requestedVisibleTypes = android.view.WindowInsets.Type.defaultVisible();
    /**
     * ime() InsetsSource state (input_method_adapter_design_v2 5.7): the
     * keyboard/window overlap in DISPLAY coordinates {l,t,r,b} as last pushed
     * by legacy WMS UpdateOccupiedAreaChangeInfo, and whether the keyboard is
     * currently over this window.  imeKnown turns true on the first keyboard
     * event; before that no ime() source is put in the InsetsState (AOSP only
     * carries the source once an IME window exists).
     */
    public volatile int[] imeRect;
    public volatile boolean imeVisible;
    public volatile boolean imeKnown;

    // ---------------- surface ----------------
    /**
     * Persistent SurfaceControl handed back on every relayout.  Handing back the
     * SAME object keeps BLASTBufferQueue.isSameSurfaceControl() true, so the app
     * updates its BBQ instead of destroying and recreating it.  Never replaced
     * while the session lives.
     */
    public volatile SurfaceControl surfaceControl;
    /** Last size reverse-pushed to the app, packed (w<<32)|h; 0 = never pushed. */
    public volatile long lastPushedSize;

    // ---------------- visibility ----------------
    /** viewVisibility of the last relayout; the non-visible -> visible edge matters. */
    public volatile int lastViewVis = VIS_UNSET;
    /**
     * WMS WindowState.isDrawn() counterpart: true once the app reported a
     * finished draw (finishDrawing) for the current visible period; cleared when
     * the window relayouts non-visible.  relayout returns RELAYOUT_RES_FIRST_TIME
     * while it is false, which is what makes ViewRootImpl report its next draw.
     */
    public volatile boolean drawn;
    /** Activity token that owned this window when it last relayouted visible. */
    public volatile IBinder sessionOwner;
    /** Hide was withheld because a newer foreground sibling covers this window. */
    public volatile boolean deferredHide;
    /** OH window already switched to FLOATING mode. */
    public volatile boolean floatingMode;

    // ---------------- insets ----------------
    /** Last non-empty system-bar rects; served when OH answers an empty avoid area. */
    public volatile int[] lastGoodBars;
    /** Signature of the last InsetsState pushed by onOhAvoidAreaChanged (dedup). */
    public volatile String lastPushedInsets;
    /** Steady-state insets push already armed (see markInsetsPushScheduled). */
    public volatile boolean insetsPushScheduled;
    /** Steady-state insets push finished (or given up); relayout may deliver bars. */
    public volatile boolean insetsPushDone;

    // ---------------- input / decoration ----------------
    /** Last input-truth expression sent to OH ("touchable:[...]"); dedups the IPC. */
    public volatile String inputTruthExpressed;
    /** FLAG_DIM_BEHIND background colour currently set on the OH window. */
    public volatile boolean dimActive;

    // ---------------- Android task (Android_Task_InProcess_design 5.4) ----------------
    /**
     * Session persistentId of the Android task this main window belongs to;
     * -1 for windows outside the task model.  For the task's root window it
     * equals sessionId; for an extra (in-process Activity) window sessionId is
     * the alias window id and this is the session it is attached to.
     */
    public volatile int taskSessionId = -1;
    /** This window connected the task's OH session (its removal keeps the session while others live). */
    public volatile boolean taskRootWindow;
    /** Activity token owning this main window (attrs.token at add); null outside the task model. */
    public volatile IBinder activityToken;
    /** Last requested size from relayout (input truth re-expression on a top change). */
    public volatile int lastReqW = -1;
    public volatile int lastReqH = -1;

    // ---------------- sub session (P2.2, sceneboard_window_bridge_design 7.4) ----------------
    /**
     * SceneBoard parent window id of a Dialog / sub window: the Activity main
     * window (or the parent sub window) it was created under; -1 for a main
     * window.  A sub session shows / hides with its own view visibility.
     */
    public volatile int parentSessionId = -1;

    /** @param info the int[6] returned by nativeCreateSession: {id, node, display, w, h, err} */
    WindowSessionRecord(IBinder windowBinder, int[] info) {
        this.windowBinder = windowBinder;
        this.sessionId = info[0];
        this.surfaceNodeId = info[1];
        this.displayId = info[2];
        this.width = info[3];
        this.height = info[4];
        this.wsErr = info[5];
    }

    /**
     * Arm the steady-state insets push, once.  Returns true for the caller that
     * won the arming, false if it was already armed — the exact semantics of the
     * Set.add() this replaces, which the caller relies on to schedule one push.
     */
    public synchronized boolean markInsetsPushScheduled() {
        if (insetsPushScheduled) {
            return false;
        }
        insetsPushScheduled = true;
        return true;
    }

    @Override
    public String toString() {
        return "WindowSessionRecord{session=" + sessionId
                + " size=" + width + "x" + height
                + " vis=" + lastViewVis
                + " deferredHide=" + deferredHide
                + " dim=" + dimActive
                + " insetsDone=" + insetsPushDone
                + " sc=" + (surfaceControl != null)
                + " owner=" + sessionOwner
                + " task=" + taskSessionId + (taskRootWindow ? "(root)" : "")
                + " activity=" + activityToken + "}";
    }
}
