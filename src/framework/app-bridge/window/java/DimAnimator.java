/*
 * DimAnimator.java
 *
 * The dim / blur-behind layer animation of the adapter's WMS stand-in
 * (sceneboard_window_bridge_design 7.4, P2.2).  It reproduces AOSP 17
 * com.android.server.wm.DimmerAnimationHelper on the native dim layer of each
 * Android task (OhSceneSessionClient::setDim):
 *
 *   - one appearance per task {alpha, blurRadius, color};
 *   - a change animates from the CURRENT appearance (an animation in flight is
 *     taken over from its present value: inheritPropertiesFromAnimation);
 *   - duration = getDimDuration * |to.alpha - from.alpha|, getDimDuration =
 *     the dimming window's own animation duration hint while it animates,
 *     otherwise DEFAULT_DIM_ANIM_DURATION_MS * transition animation scale
 *     (the adapter runs no window animations, so the hint does not exist and
 *     the default branch applies);
 *   - alpha and blur radius interpolate linearly, color through ArgbEvaluator
 *     (AnimationSpec.apply); the first frame applies nothing (mStarted);
 *   - duration 0 applies the target at once.
 *
 * Frames come from a Choreographer on a dedicated thread, as AOSP drives the
 * dim from WindowManager's SurfaceAnimationRunner, not from the app's UI
 * thread.  nativeSetDim may run on that thread: RSTransactionProxy::AddCommand
 * and FlushImplicitTransaction lock internally.
 */
package adapter.window;

import android.animation.ArgbEvaluator;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Choreographer;

import adapter.core.AdapterLog;

import java.util.HashMap;
import java.util.Map;

final class DimAnimator {
    private static final String TAG = "OH_DimAnimator";

    /** AOSP DimmerAnimationHelper.DEFAULT_DIM_ANIM_DURATION_MS. */
    static final long DEFAULT_DIM_ANIM_DURATION_MS = 200;

    /** One dim appearance (DimmerAnimationHelper.Change). */
    static final class Look {
        final float alpha;
        final int blurRadius;
        /** Opaque RGB (Dimmer.toOpaque). */
        final int color;

        Look(float alpha, int blurRadius, int color) {
            this.alpha = alpha;
            this.blurRadius = blurRadius;
            this.color = 0xFF000000 | color;
        }

        boolean sameAs(Look o) {
            return o != null && alpha == o.alpha && blurRadius == o.blurRadius && color == o.color;
        }

        boolean isEmpty() {
            return !(alpha > 0f) && blurRadius <= 0;
        }
    }

    /** Per-task animation state. */
    private static final class TaskDim {
        int windowId;                 // any window of the task (native resolves the task)
        Look current = new Look(0f, 0, 0xFF000000);
        Look from;
        Look to;
        long durationMs;
        long startNanos = -1;         // -1: first frame not seen yet
        boolean frameScheduled;
    }

    private static DimAnimator sInstance;

    private final Handler mHandler;
    private final Map<Integer, TaskDim> mTasks = new HashMap<>();
    private final ArgbEvaluator mArgb = new ArgbEvaluator();
    private Choreographer mChoreographer;     // owned by the animation thread

    static synchronized DimAnimator getInstance() {
        if (sInstance == null) {
            sInstance = new DimAnimator();
        }
        return sInstance;
    }

    private DimAnimator() {
        HandlerThread t = new HandlerThread("oh-dim-anim");
        t.start();
        mHandler = new Handler(t.getLooper());
        mHandler.post(() -> mChoreographer = Choreographer.getInstance());
    }

    /**
     * Request {@code target} for the task {@code taskKey}; {@code windowId} is
     * the window the native layer resolves the task from.  Any thread.
     */
    void animateTo(int taskKey, int windowId, Look target) {
        final float scale = WindowManagerAdapter.transitionAnimationScale();
        mHandler.post(() -> startOnThread(taskKey, windowId, target, scale));
    }

    private void startOnThread(int taskKey, int windowId, Look target, float transitionScale) {
        TaskDim d = mTasks.get(taskKey);
        if (d == null) {
            if (target.isEmpty()) {
                return;
            }
            d = new TaskDim();
            mTasks.put(taskKey, d);
        }
        d.windowId = windowId;
        if (d.to != null ? d.to.sameAs(target) : d.current.sameAs(target)) {
            return;
        }
        // stopCurrentAnimation: the new animation starts from where we are.
        d.from = d.current;
        d.to = target;
        d.durationMs = (long) (DEFAULT_DIM_ANIM_DURATION_MS * transitionScale
                * Math.abs(target.alpha - Math.max(d.from.alpha, 0f)));
        d.startNanos = -1;
        if (d.durationMs <= 0) {
            apply(taskKey, d, target);
            finish(taskKey, d);
            return;
        }
        scheduleFrame(taskKey, d);
    }

    private void scheduleFrame(int taskKey, TaskDim d) {
        if (d.frameScheduled || mChoreographer == null) {
            return;
        }
        d.frameScheduled = true;
        mChoreographer.postFrameCallback(frameTimeNanos -> onFrame(taskKey, frameTimeNanos));
    }

    private void onFrame(int taskKey, long frameTimeNanos) {
        TaskDim d = mTasks.get(taskKey);
        if (d == null) {
            return;
        }
        d.frameScheduled = false;
        if (d.to == null) {
            return;
        }
        if (d.startNanos < 0) {
            // AnimationSpec.apply: the first frame applies nothing visible.
            d.startNanos = frameTimeNanos;
            scheduleFrame(taskKey, d);
            return;
        }
        final long playMs = (frameTimeNanos - d.startNanos) / 1_000_000L;
        final float fraction = Math.min(1f, Math.max(0f, playMs / (float) d.durationMs));
        final Look from = d.from;
        final Look to = d.to;
        final Look now = new Look(
                fraction * (to.alpha - from.alpha) + from.alpha,
                (int) (fraction * (to.blurRadius - from.blurRadius) + from.blurRadius),
                (Integer) mArgb.evaluate(fraction, from.color, to.color));
        apply(taskKey, d, now);
        if (fraction >= 1f) {
            finish(taskKey, d);
        } else {
            scheduleFrame(taskKey, d);
        }
    }

    private void apply(int taskKey, TaskDim d, Look look) {
        d.current = look;
        int rc = WindowSessionAdapter.setDimLayer(taskKey, d.windowId, look.color & 0x00FFFFFF, look.alpha,
                look.blurRadius);
        if (rc != 0) {
            AdapterLog.w(TAG, "setDim task=" + taskKey + " window=" + d.windowId + " rc=" + rc);
        }
    }

    private void finish(int taskKey, TaskDim d) {
        d.current = d.to != null ? d.to : d.current;
        d.from = null;
        d.to = null;
        if (d.current.isEmpty()) {
            mTasks.remove(taskKey);      // native removed the layer at alpha 0 / blur 0
        }
    }

    /** Drop a task's state without animating (its main session is gone). */
    void forget(int taskKey) {
        mHandler.post(() -> mTasks.remove(taskKey));
    }
}
