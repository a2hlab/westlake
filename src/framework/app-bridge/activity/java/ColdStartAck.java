/*
 * Copyright (c) 2026 OH-Adapter Project
 * Licensed under the Apache License, Version 2.0
 */

package adapter.activity;

/**
 * Who answers OH's cold-start FOREGROUND of a task, and that it is answered exactly once.  No Android types, so the
 * rules are host-testable (tool/tests/host_foreground_ack_test.py).
 *
 * The cold-start FOREGROUND reaches a task that is not in-process yet; the legacy path answers it from the root
 * Activity's first frame (ActivityClientControllerAdapter.activityResumed, the Bug B first-frame gate).  When the
 * root starts another Activity before its own onResume (splash / trampoline entries: Patreon LauncherActivity,
 * Outlook MiitLauncherActivity, VLC StartActivity, Applock SplashActivity), TaskLifecycleDriver.adoptTask takes the
 * task over first; from then on activityResumed goes to the driver and the first-frame gate is never armed, while
 * the driver only answers FOREGROUND transactions it received itself.  Nobody answered, and OH AMS reported
 * LIFECYCLE_HALF_TIMEOUT 25 s later (evidence/fix-foreground-timeout/: Patreon pid 5161, "taken over by the driver"
 * at 13:21:03.014, ack=NONE throughout, HALF_TIMEOUT at 13:21:27.852).
 *
 * Rules:
 *   - onAdopt: the driver owes the answer when OH has the task in the foreground and the root's first-frame gate has
 *     neither claimed (mSent) nor fired (OhTokenRegistry.isFgReported) yet;
 *   - an owed answer goes out when the effective top is RESUMED and drawn (the driver's "first frame of the top",
 *     design 5.5); the 800 ms fallback is armed only by a resume of the effective top and sends only while that top
 *     is still RESUMED -- never unconditionally;
 *   - the first-frame gate may still have been armed before the takeover (Zello: MainActivity resumed before
 *     adoption, its gate fired after it); both paths claim the same flag, so exactly one answer is sent.  The gate
 *     is the task's OH root token's (the original root, TaskRecord.originalRootToken), whether or not that record is
 *     still in the stack: a splash root is destroyed after its successor's first frame, and its gate's 800 ms
 *     fallback may fire after that (XiaomiMiFitness, PR #39 review F1);
 *   - OH BACKGROUND / INITIAL before the answer cancels the debt.
 * Invariant: the driver never owes an answer that was sent (mOwedByDriver implies !mSent).
 */
final class ColdStartAck {
    // All methods synchronized: the driver (main looper) and the first-frame reporter claim the same answer.
    private boolean mSent;
    private boolean mOwedByDriver;
    /** The first-frame path answered while the driver owed it: the driver's pending attempt must send nothing. */
    private boolean mDriverSuperseded;

    /**
     * adoptTask.  {@code rootGateFired}: the root's first-frame gate has fired (OhTokenRegistry.isFgReported, set by
     * the gate just before it claims here); it answers itself, so the driver owes nothing.  It is not taken as sent:
     * the gate's own claim may still be on its way, and must then go out.  A gate that claimed already is seen in
     * mSent even when adoptTask read rootGateFired before the gate set it.  Returns whether the driver now owes it.
     */
    synchronized boolean onAdopt(boolean ohForeground, boolean rootGateFired) {
        mOwedByDriver = ohForeground && !mSent && !rootGateFired;
        return mOwedByDriver;
    }

    synchronized boolean owed() {
        return mOwedByDriver;
    }

    /**
     * adoptTask marks an INITIALIZING root that OH shows in the foreground as RESUMED; it marks it drawn when the
     * root's foreground was already answered (the old behaviour) or when the root's window did draw before the
     * takeover ({@code rootDrew}, AdapterTaskManager.onWindowDrawn; Zello).  An owed root that has drawn nothing
     * (Patreon) is not marked drawn: that would make the driver answer at once, before any frame.
     */
    static boolean markRootDrawn(boolean ohForeground, boolean owed, boolean rootDrew) {
        return ohForeground && (!owed || rootDrew);
    }

    /** A resume arms the owed fallback only when it is the effective top's. */
    synchronized boolean armFallbackOnResume(boolean pendingForeground, boolean resumedIsEffectiveTop) {
        return mOwedByDriver && pendingForeground && resumedIsEffectiveTop;
    }

    /** The fallback timer sends only while the answer is pending and the same top is still RESUMED. */
    static boolean fallbackMaySend(boolean pendingForeground, boolean topStillResumed) {
        return pendingForeground && topStillResumed;
    }

    /**
     * The driver is about to send FOREGROUND.  Returns false when it owed the cold-start answer and the first-frame
     * path sent it.  A driver answer that was never owed (a later OH FOREGROUND transaction) always goes out.
     */
    synchronized boolean driverMaySend() {
        if (mDriverSuperseded) {
            mDriverSuperseded = false;
            return false;
        }
        if (!mOwedByDriver) return true;
        mOwedByDriver = false;
        mSent = true;   // owed implies not sent (invariant above)
        return true;
    }

    /**
     * The first-frame gate of {@code token} is about to send FOREGROUND.  Only the gate of the task's original root
     * token answers the cold start, and claims it whether or not the root record is still in the stack; any other
     * token's gate is not the cold start and is let through.  Returns false when the cold start was already
     * answered (by the driver).
     */
    synchronized boolean firstFrameMaySend(Object token, Object originalRootToken) {
        if (token != originalRootToken) return true;
        if (mSent) return false;
        mSent = true;
        if (mOwedByDriver) {
            mOwedByDriver = false;
            mDriverSuperseded = true;
        }
        return true;
    }

    /**
     * After the gate won while the driver owed the answer: whether the driver's pending FOREGROUND is that superseded
     * one, now dropped (TaskLifecycleDriver clears pendingOhAck on the main looper).  False once a new OH FOREGROUND
     * transaction or BACKGROUND / INITIAL came in between, or the driver's attempt already skipped it.
     */
    synchronized boolean takeSuperseded() {
        boolean s = mDriverSuperseded;
        mDriverSuperseded = false;
        return s;
    }

    /** OH sent a new FOREGROUND transaction: its answer is the driver's own, nothing left over may swallow it. */
    synchronized void onForegroundTransaction() {
        mDriverSuperseded = false;
    }

    /** OH BACKGROUND / INITIAL arrived before the answer. */
    synchronized void cancel() {
        mOwedByDriver = false;
        mDriverSuperseded = false;
    }
}
