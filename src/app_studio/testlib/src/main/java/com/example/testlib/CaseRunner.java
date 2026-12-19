/*
 * CaseRunner.java
 *
 * Runs test cases without coordinate taps.  A case is a list of steps; a step
 * optionally does something (start an Activity, press a screen's button,
 * finish, back) and optionally waits for a condition (an Activity resumed or
 * gone, an event recorded) with a timeout.  Steps run on the main thread and
 * advance when a recorded event, an Activity lifecycle change or a 100 ms
 * tick shows their condition met.  After the steps the case's verifier
 * judges the events recorded since the case began (AOSP 17 semantics) and
 * the runner logs CASE <id> PASS|FAIL, then cleans up: it brings the home
 * screen back and finishes every other test Activity before the next case.
 *
 * Triggered from the launcher Activity by the "run" Intent extra
 * (aa start ... --ps run <id>|all|list).
 */
package com.example.testlib;

import android.app.Activity;
import android.app.Application;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class CaseRunner {

    public static final String EXTRA_RUN = "run";
    public static final long DEFAULT_TIMEOUT_MS = 5000;

    public interface Act {
        void run(CaseRunner r) throws Exception;
    }

    public interface Cond {
        boolean met(CaseRunner r);
    }

    public interface Verify {
        /** null = pass, otherwise the failure reason. */
        String check(CaseRunner r, Events ev);
    }

    static final class Step {
        final String desc;
        final Act act;
        final Cond until;
        final long timeoutMs;

        Step(String desc, Act act, Cond until, long timeoutMs) {
            this.desc = desc;
            this.act = act;
            this.until = until;
            this.timeoutMs = timeoutMs;
        }
    }

    /** One test case, built fluently. */
    public static final class Case {
        final String id;
        final String title;
        final boolean inAll;
        final List<Step> steps = new ArrayList<Step>();
        Verify verify;
        boolean cleanup = true;

        Case(String id, String title, boolean inAll) {
            this.id = id;
            this.title = title;
            this.inAll = inAll;
        }

        public Case act(String desc, Act a) {
            steps.add(new Step(desc, a, null, 0));
            return this;
        }

        public Case waitFor(String desc, long timeoutMs, Cond c) {
            steps.add(new Step(desc, null, c, timeoutMs));
            return this;
        }

        public Case waitResumed(final Class<?> cls, final String tag) {
            return waitFor("wait resumed " + name(cls, tag), DEFAULT_TIMEOUT_MS, new Cond() {
                @Override
                public boolean met(CaseRunner r) {
                    return r.isResumed(cls, tag);
                }
            });
        }

        public Case waitGone(final Class<?> cls, final String tag) {
            return waitFor("wait gone " + name(cls, tag), DEFAULT_TIMEOUT_MS, new Cond() {
                @Override
                public boolean met(CaseRunner r) {
                    return r.find(cls, tag) == null;
                }
            });
        }

        /** Waits for an event matching {@code spec} recorded since the most recent action step began. */
        public Case waitEvent(final String spec, long timeoutMs) {
            return waitFor("wait event " + spec, timeoutMs, new Cond() {
                @Override
                public boolean met(CaseRunner r) {
                    return r.sinceStep().has(spec);
                }
            });
        }

        /** Waits for an event matching {@code spec} recorded at any time since the case began. */
        public Case waitCaseEvent(final String spec, long timeoutMs) {
            return waitFor("wait case event " + spec, timeoutMs, new Cond() {
                @Override
                public boolean met(CaseRunner r) {
                    return r.caseEvents().has(spec);
                }
            });
        }

        public Case sleep(final long ms) {
            final long[] start = new long[1];
            steps.add(new Step("sleep " + ms + " ms", new Act() {
                @Override
                public void run(CaseRunner r) {
                    start[0] = SystemClock.uptimeMillis();
                }
            }, new Cond() {
                @Override
                public boolean met(CaseRunner r) {
                    return SystemClock.uptimeMillis() - start[0] >= ms;
                }
            }, ms + DEFAULT_TIMEOUT_MS));
            return this;
        }

        /** Waits until {@code cls}/{@code tag} is resumed, then presses its button {@code label}. */
        public Case on(final Class<?> cls, final String tag, final String label) {
            waitResumed(cls, tag);
            return act("press " + label + " on " + name(cls, tag), new Act() {
                @Override
                public void run(CaseRunner r) {
                    Activity a = r.find(cls, tag);
                    if (!(a instanceof BaseTestActivity) || !((BaseTestActivity) a).runAction(label)) {
                        throw new IllegalStateException("no button '" + label + "' on " + name(cls, tag));
                    }
                }
            });
        }

        /** Waits until {@code cls}/{@code tag} is resumed, then calls its onBackPressed(). */
        public Case back(final Class<?> cls, final String tag) {
            waitResumed(cls, tag);
            return act("onBackPressed on " + name(cls, tag), new Act() {
                @Override
                public void run(CaseRunner r) {
                    r.find(cls, tag).onBackPressed();
                }
            });
        }

        public Case verify(Verify v) {
            this.verify = v;
            return this;
        }

        /** The case leaves the app in a state the runner cannot repair (e.g. moveTaskToBack). */
        public Case noCleanup() {
            this.cleanup = false;
            return this;
        }
    }

    private static final CaseRunner sInstance = new CaseRunner();

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private final Map<String, Case> mCases = new LinkedHashMap<String, Case>();
    private final List<Activity> mLive = new ArrayList<Activity>();
    private final Map<String, Object> mVars = new HashMap<String, Object>();
    private final ArrayDeque<Case> mQueue = new ArrayDeque<Case>();
    // Every Activity currently between onResume and onPause, oldest resume
    // first.  A single "resumed" slot is not enough: an Activity below a
    // translucent one may pass through onResume -> onPause (AOSP lifecycle
    // path STOP -> PAUSE) while the top Activity stays resumed.
    private final List<Activity> mResumed = new ArrayList<Activity>();
    private Class<?> mHome;
    private Application mApp;
    private List<Class<?>> mKeep = new ArrayList<Class<?>>();
    private boolean mAttached;

    private Case mCase;
    private List<Step> mSteps;
    private int mCaseStepCount;
    private int mStepIndex;
    private long mDeadline;
    private int mCaseMark;
    private int mStepMark;
    private boolean mStepWaiting;
    private boolean mCleanupFailed;
    private int mPass;
    private int mFail;
    private int mSkip;

    private final Runnable mTick = new Runnable() {
        @Override
        public void run() {
            tick();
        }
    };

    private CaseRunner() {
    }

    public static CaseRunner get() {
        return sInstance;
    }

    static String name(Class<?> cls, String tag) {
        return cls.getSimpleName() + (tag == null ? "" : "/" + tag);
    }

    /**
     * Attaches to the application once.  {@code home} is the screen every case
     * starts from and returns to; {@code keep} lists screens cleanup leaves
     * alone (the launcher).
     */
    public void attach(Application app, Class<?> home, Class<?>... keep) {
        mHome = home;
        mKeep = new ArrayList<Class<?>>(Arrays.asList(keep));
        mApp = app;
        if (mAttached) {
            return;
        }
        mAttached = true;
        Events.addListener(new Runnable() {
            @Override
            public void run() {
                postTick();
            }
        });
        app.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
            @Override
            public void onActivityCreated(Activity a, Bundle b) {
                mLive.add(a);
                postTick();
            }

            @Override
            public void onActivityStarted(Activity a) {
            }

            @Override
            public void onActivityResumed(Activity a) {
                mResumed.remove(a);
                mResumed.add(a);
                postTick();
            }

            @Override
            public void onActivityPaused(Activity a) {
                mResumed.remove(a);
                postTick();
            }

            @Override
            public void onActivityStopped(Activity a) {
            }

            @Override
            public void onActivitySaveInstanceState(Activity a, Bundle b) {
            }

            @Override
            public void onActivityDestroyed(Activity a) {
                mLive.remove(a);
                mResumed.remove(a);
                postTick();
            }
        });
    }

    public Case add(String id, String title, boolean inAll) {
        Case c = new Case(id, title, inAll);
        mCases.put(id, c);
        return c;
    }

    // ------------------------------------------------------------ queries --

    static String tagOf(Activity a) {
        Intent i = a.getIntent();
        return i == null ? null : i.getStringExtra(BaseTestActivity.EXTRA_CASE);
    }

    /** Latest live (not destroyed) instance of {@code cls} whose case extra is {@code tag} (null = any). */
    public Activity find(Class<?> cls, String tag) {
        for (int i = mLive.size() - 1; i >= 0; i--) {
            Activity a = mLive.get(i);
            if (a.getClass() == cls && (tag == null || tag.equals(tagOf(a)))) {
                return a;
            }
        }
        return null;
    }

    public boolean isResumed(Class<?> cls, String tag) {
        for (Activity a : mResumed) {
            if (a.getClass() == cls && (tag == null || tag.equals(tagOf(a)))) {
                return true;
            }
        }
        return false;
    }

    /** The most recently resumed Activity still resumed, else the most recently created live one. */
    public Activity top() {
        if (!mResumed.isEmpty()) {
            return mResumed.get(mResumed.size() - 1);
        }
        return mLive.isEmpty() ? null : mLive.get(mLive.size() - 1);
    }

    public BaseTestActivity bt(Class<?> cls, String tag) {
        Activity a = find(cls, tag);
        if (!(a instanceof BaseTestActivity)) {
            throw new IllegalStateException(name(cls, tag) + " is not alive");
        }
        return (BaseTestActivity) a;
    }

    public Events sinceStep() {
        return Events.since(mStepMark);
    }

    public Events caseEvents() {
        return Events.since(mCaseMark);
    }

    public void put(String k, Object v) {
        mVars.put(k, v);
    }

    public Object var(String k) {
        return mVars.get(k);
    }

    // ------------------------------------------------------------ control --

    public boolean busy() {
        return mCase != null || !mQueue.isEmpty();
    }

    /** "list", "all" (cases marked inAll, in registration order) or one case id. */
    public void request(String what) {
        if (what == null || what.isEmpty()) {
            return;
        }
        if ("list".equals(what)) {
            for (Case c : mCases.values()) {
                TestLog.line("LIST " + c.id + (c.inAll ? " all " : " single ") + c.title);
            }
            return;
        }
        if (busy()) {
            TestLog.line("RUN busy, ignored request '" + what + "'");
            return;
        }
        mPass = 0;
        mFail = 0;
        mSkip = 0;
        mCleanupFailed = false;
        if ("all".equals(what)) {
            for (Case c : mCases.values()) {
                if (c.inAll) {
                    mQueue.add(c);
                }
            }
        } else {
            Case c = mCases.get(what);
            if (c == null) {
                TestLog.line("RUN unknown case '" + what + "' (run=list prints the ids)");
                return;
            }
            mQueue.add(c);
        }
        TestLog.line("RUN start '" + what + "' cases=" + mQueue.size());
        mHandler.postDelayed(new Runnable() {
            @Override
            public void run() {
                nextCase();
            }
        }, 300);
    }

    private void nextCase() {
        mCase = mQueue.poll();
        if (mCase == null) {
            TestLog.setCurrentCase(null);
            TestLog.summary(mPass, mFail, mSkip);
            return;
        }
        TestLog.setCurrentCase(mCase.id);
        if (mCleanupFailed) {
            mSkip++;
            TestLog.caseEnd(mCase.id, "SKIP", "previous cleanup failed");
            mCase = null;
            nextCase();
            return;
        }
        mVars.clear();
        TestLog.caseBegin(mCase.id, mCase.title);
        mCaseMark = Events.mark();
        // prepare = the cleanup steps: every case starts on the resumed home
        // screen with no other test Activity alive
        mSteps = new ArrayList<Step>();
        addCleanupSteps(mSteps);
        mCaseFrom = mSteps.size();
        mSteps.addAll(mCase.steps);
        mCaseStepCount = mSteps.size();
        if (mCase.cleanup) {
            addCleanupSteps(mSteps);
        }
        mStepIndex = -1;
        advance();
    }

    private int mCaseFrom;

    private void advance() {
        mStepIndex++;
        if (mStepIndex == mCaseFrom) {
            mCaseMark = Events.mark();
        }
        if (mStepIndex == mCaseStepCount) {
            judge(null);
        }
        if (mStepIndex >= mSteps.size()) {
            endCase();
            return;
        }
        Step s = mSteps.get(mStepIndex);
        String phase = mStepIndex < mCaseFrom ? "[prepare] "
                : mStepIndex >= mCaseStepCount ? "[cleanup] " : "";
        TestLog.step(mCase.id, mStepIndex + 1, phase + s.desc);
        // A wait step looks at events since the most recent step that did
        // something: the reaction to an action may arrive before the wait step
        // that follows it begins (e.g. onStop right after SET OPAQUE).
        if (s.act != null || mStepIndex == 0 || mStepIndex == mCaseFrom) {
            mStepMark = Events.mark();
        }
        if (s.act != null) {
            try {
                s.act.run(this);
            } catch (Throwable t) {
                stepFailed("step " + (mStepIndex + 1) + " (" + s.desc + ") threw " + t);
                return;
            }
        }
        if (s.until == null) {
            postAdvance();
            return;
        }
        mStepWaiting = true;
        mDeadline = SystemClock.uptimeMillis() + s.timeoutMs;
        postTick();
    }

    private void postAdvance() {
        mHandler.post(new Runnable() {
            @Override
            public void run() {
                advance();
            }
        });
    }

    private void postTick() {
        mHandler.removeCallbacks(mTick);
        mHandler.post(mTick);
    }

    private void tick() {
        if (mCase == null || !mStepWaiting) {
            return;
        }
        Step s = mSteps.get(mStepIndex);
        boolean met;
        try {
            met = s.until.met(this);
        } catch (Throwable t) {
            mStepWaiting = false;
            stepFailed("step " + (mStepIndex + 1) + " (" + s.desc + ") condition threw " + t);
            return;
        }
        if (met) {
            mStepWaiting = false;
            postAdvance();
            return;
        }
        if (SystemClock.uptimeMillis() > mDeadline) {
            mStepWaiting = false;
            stepFailed("timeout at step " + (mStepIndex + 1) + " (" + s.desc + ")");
            return;
        }
        mHandler.removeCallbacks(mTick);
        mHandler.postDelayed(mTick, 100);
    }

    private boolean mJudged;

    private void stepFailed(String reason) {
        if (mStepIndex >= mCaseStepCount) {
            // cleanup failure: the case result is already logged
            mCleanupFailed = true;
            TestLog.line("RUN cleanup failed after " + mCase.id + ": " + reason);
            endCase();
            return;
        }
        judge(reason);
        // continue with cleanup steps
        mStepIndex = mCaseStepCount - 1;
        mJudged = true;
        postAdvance();
    }

    private void judge(String failure) {
        if (mJudged) {
            mJudged = false;
            return;
        }
        String reason = failure;
        if (reason == null && mCase.verify != null) {
            try {
                reason = mCase.verify.check(this, Events.since(mCaseMark));
            } catch (Throwable t) {
                reason = "verifier threw " + t;
            }
        }
        if (reason == null) {
            mPass++;
            TestLog.caseEnd(mCase.id, "PASS", null);
        } else {
            mFail++;
            TestLog.caseEnd(mCase.id, "FAIL", reason);
        }
    }

    private void endCase() {
        mCase = null;
        mJudged = false;
        mHandler.postDelayed(new Runnable() {
            @Override
            public void run() {
                nextCase();
            }
        }, 300);
    }

    /** True when the home screen is resumed and no other non-keep test Activity is alive. */
    private boolean clean() {
        if (!isResumed(mHome, null)) {
            return false;
        }
        int homes = 0;
        for (Activity a : mLive) {
            if (a.getClass() == mHome) {
                homes++;
            } else if (!mKeep.contains(a.getClass())) {
                return false;
            }
        }
        return homes == 1;
    }

    /**
     * Prepare / cleanup: unless the state is already clean, finish every
     * non-keep Activity (home included: an old home may sit in another task
     * behind the launcher) and start one fresh home on top of whatever is
     * left (the launcher), so every case starts on a resumed home in the
     * launcher's task.
     */
    private void addCleanupSteps(List<Step> out) {
        final boolean[] skip = new boolean[1];
        final boolean[] early = new boolean[1];
        final List<Activity> old = new ArrayList<Activity>();
        // No launcher left (for example after NEW_TASK | CLEAR_TASK): start the
        // fresh home from the top Activity while the app is still in the
        // foreground.  Finishing everything first would leave the app in the
        // background, and a background start is not guaranteed on AOSP either
        // (background activity start rules), so cleanup must not rely on it.
        out.add(new Step("start a fresh " + mHome.getSimpleName() + " first when no launcher is left", new Act() {
            @Override
            public void run(CaseRunner r) {
                skip[0] = clean();
                early[0] = false;
                old.clear();
                // Only for apps with a launcher kept apart from home: when home is
                // the launcher itself (window-test) there is nothing to replace.
                if (skip[0] || mKeep.isEmpty() || keepAlive() || top() == null) {
                    return;
                }
                early[0] = true;
                old.addAll(mLive);
                startHome(top());
            }
        }, new Cond() {
            @Override
            public boolean met(CaseRunner r) {
                if (!early[0]) {
                    return true;
                }
                for (Activity a : mResumed) {
                    if (a.getClass() == mHome && !old.contains(a)) {
                        return true;
                    }
                }
                return false;
            }
        }, DEFAULT_TIMEOUT_MS));
        out.add(new Step("finish every test Activity but the launcher", new Act() {
            @Override
            public void run(CaseRunner r) {
                if (skip[0]) {
                    return;
                }
                for (Activity a : new ArrayList<Activity>(mLive)) {
                    if (!mKeep.contains(a.getClass()) && !a.isFinishing()
                            && (!early[0] || old.contains(a))) {
                        a.finish();
                    }
                }
            }
        }, new Cond() {
            @Override
            public boolean met(CaseRunner r) {
                if (skip[0]) {
                    return true;
                }
                for (Activity a : mLive) {
                    if (!mKeep.contains(a.getClass()) && (!early[0] || old.contains(a))) {
                        return false;
                    }
                }
                return true;
            }
        }, DEFAULT_TIMEOUT_MS));
        out.add(new Step("start a fresh " + mHome.getSimpleName(), new Act() {
            @Override
            public void run(CaseRunner r) {
                if (skip[0] || early[0]) {
                    return;
                }
                Activity t = top();
                Intent i;
                if (t != null) {
                    i = new Intent(t, mHome);
                } else {
                    i = new Intent(mApp, mHome);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                }
                i.putExtra(BaseTestActivity.EXTRA_CASE, "HOME");
                i.putExtra(BaseTestActivity.EXTRA_SEQ, BaseTestActivity.nextSeq());
                if (t != null) {
                    t.startActivity(i);
                } else {
                    mApp.startActivity(i);
                }
            }
        }, new Cond() {
            @Override
            public boolean met(CaseRunner r) {
                return clean();
            }
        }, DEFAULT_TIMEOUT_MS));
    }

    /** True when a keep Activity (the launcher) is alive and not finishing. */
    private boolean keepAlive() {
        for (Activity a : mLive) {
            if (mKeep.contains(a.getClass()) && !a.isFinishing()) {
                return true;
            }
        }
        return false;
    }

    /** Starts a fresh home from {@code from}, in the same task. */
    private void startHome(Activity from) {
        Intent i = new Intent(from, mHome);
        i.putExtra(BaseTestActivity.EXTRA_CASE, "HOME");
        i.putExtra(BaseTestActivity.EXTRA_SEQ, BaseTestActivity.nextSeq());
        from.startActivity(i);
    }
}
