#!/usr/bin/env python3
"""Host test of the cold-start FOREGROUND answer (adapter.activity.ColdStartAck).

ColdStartAck has no Android types: it decides who answers OH's cold-start FOREGROUND of a task once
TaskLifecycleDriver.adoptTask took the task over (the first-frame gate of ActivityClientControllerAdapter or the
driver), that the driver's 800 ms fallback only goes out for a resumed effective top, and that exactly one answer
is sent.  The wiring (adoptTask, onActivityResumed, sendForegroundAck, firstFrameMaySend, the first-frame reporter,
AdapterTaskManager.onWindowDrawn) is compiled by the jar build; here a Java model of it (Driver.Task) runs the
device timelines, and source checks (WIRING) pin the calls the model stands for.  The device run covers Patreon /
Outlook / VLC / Applock (evidence/fix-foreground-timeout/).

Cases follow the review requirements: takeover before the root's onResume (Patreon), takeover after it (Zello),
clear-task (the root finishes, its successor becomes the effective top), duplicate answers (both paths, both
orders, and a thread race), and from the PR #39 review: the root's gate firing after the root was destroyed
(XiaomiMiFitness, F1), the gate claiming before / after adoptTask reads isFgReported (F2 M11 and its mirror), a
root that drew before the takeover (F3), the superseded driver ack (F4), and every sequence of up to 7 operations.

JDK: $JAVA_HOME/bin, else an AOSP prebuilt jdk21 (~/aosp or the aosp.17.0.0.r1 checkout), else PATH.
Run: python3 tool/tests/host_foreground_ack_test.py
"""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / 'src/framework/app-bridge/activity/java'
SRC = JAVA / 'ColdStartAck.java'

# Source checks of the wiring the Java model (Driver.Task) stands for (PR #39 review F1-F4; R2 review N1: they pin
# control flow, not only that a call appears).  Per method: ('seq', fragments that must appear in this order),
# ('block', header ending in '{', fragments that must be inside that block, whether the block must end in return;),
# ('never', fragments that must not appear), ('once', fragment that must appear exactly once).
WIRING = [
    ('TaskLifecycleDriver.java', 'static boolean firstFrameMaySend(IBinder token)', [
        ('seq', ['final TaskRecord task = mgr().taskOf(token);',
                 'if (task == null) return !OhTokenRegistry.isDestroying(token);',
                 'if (!task.coldStartAck.firstFrameMaySend(token, task.originalRootToken)) return false;',
                 'getInstance().runOnMain(() -> {', 'return true;']),
        ('block', 'if (task.pendingOhAck == TaskRecord.OhAck.FOREGROUND && task.coldStartAck.takeSuperseded()) {',
         ['getInstance().cancelOhAckTimer(task);', 'task.pendingOhAck = TaskRecord.OhAck.NONE;'], False),
        ('once', 'task.pendingOhAck = TaskRecord.OhAck.NONE;'),
        ('never', ['inProcess', 'ownsOhToken', 'snapshot()'])]),
    ('TaskLifecycleDriver.java', 'void adoptTask(TaskRecord task)', [
        ('seq', ['boolean owed = task.coldStartAck.onAdopt(task.ohForeground,',
                 'OhTokenRegistry.isFgReported(task.originalRootToken));',
                 'top.windowDrawn = ColdStartAck.markRootDrawn(true, owed, top.windowDrawn);']),
        ('block', 'if (owed) {', ['task.pendingOhAck = TaskRecord.OhAck.FOREGROUND;'], False),
        ('never', ['ownsOhToken'])]),
    ('TaskLifecycleDriver.java', 'private void onOhForeground(TaskRecord task)', [
        ('seq', ['task.coldStartAck.onForegroundTransaction();', 'TaskActivityRecord top = task.effectiveTop();',
                 'sendForegroundAck(task, "empty stack");'])]),
    ('TaskLifecycleDriver.java', 'private void sendForegroundAck(TaskRecord task, String why)', [
        ('seq', ['cancelOhAckTimer(task);', 'task.pendingOhAck = TaskRecord.OhAck.NONE;', 'if (task.ohDead) return;',
                 'if (!task.coldStartAck.driverMaySend()) {', 'ohTransitionDoneForTask(']),
        ('block', 'if (!task.coldStartAck.driverMaySend()) {', [], True)]),
    ('TaskLifecycleDriver.java', 'private void armOwedForegroundFallback(', [
        ('block', 'if (ColdStartAck.fallbackMaySend(task.pendingOhAck == TaskRecord.OhAck.FOREGROUND,',
         ['sendForegroundAck(task,'], False),
        ('seq', ['top == rec && top.state == TaskActivityRecord.State.RESUMED'])]),
    ('TaskLifecycleDriver.java', 'void onActivityResumed(IBinder token)', [
        ('seq', ['coldStartAck.armFallbackOnResume(task.pendingOhAck == TaskRecord.OhAck.FOREGROUND,',
                 'rec == task.effectiveTop()', 'armOwedForegroundFallback(task, rec);', 'checkForegroundAck(task);'])]),
    ('TaskLifecycleDriver.java', 'private void onOhBackgroundNow(TaskRecord task)', [
        ('seq', ['task.coldStartAck.cancel();'])]),
    ('TaskLifecycleDriver.java', 'private void onOhInitial(final TaskRecord task)', [
        ('seq', ['task.coldStartAck.cancel();'])]),
    ('ActivityClientControllerAdapter.java', 'public void activityResumed(IBinder token', [
        ('seq', ['adapter.core.OhTokenRegistry.setFgReported(fToken);',
                 'if (!TaskLifecycleDriver.firstFrameMaySend(fToken)) {',
                 'reportOhLifecycle(fToken, OH_STATE_FOREGROUND, "activityResumed (first-frame)");']),
        ('block', 'if (!TaskLifecycleDriver.firstFrameMaySend(fToken)) {', [], True)]),
    ('AdapterTaskManager.java', 'public void onWindowDrawn(IBinder token)', [
        ('block', 'if (t == null) {', ['TaskActivityRecord r = recordOf(token);', 'if (r != null) r.windowDrawn = true;'],
         True)]),
    # F1 rests on these two: a destroyed root keeps its task mapping; a dropped in-process task marks its root destroying
    ('AdapterTaskManager.java', 'void forgetRecord(TaskRecord task, TaskActivityRecord rec)', [
        ('block', 'if (rec.token != task.originalRootToken) {', ['mTaskByToken.remove(rec.token, task);'], False),
        ('once', 'mTaskByToken.remove(')]),
    ('AdapterTaskManager.java', 'void dropTask(TaskRecord t)', [
        ('block', 'if (t.inProcess) {', ['OhTokenRegistry.markDestroying(t.originalRootToken);'], False)]),
]


def balanced(text, open_at):
    """Index of the brace closing the one at open_at."""
    depth = 0
    for k in range(open_at, len(text)):
        depth += {'{': 1, '}': -1}.get(text[k], 0)
        if depth == 0:
            return k
    raise ValueError('unbalanced')


def method_body(text, sig):
    i = text.index(sig)
    j = text.index('{', i)
    return text[j:balanced(text, j) + 1]


def wiring_failures():
    bad = []
    for f, sig, rules in WIRING:
        where = '%s %s' % (f, sig)
        try:
            body = method_body((JAVA / f).read_text(), sig)
        except ValueError as e:
            bad.append('%s: not found (%s)' % (where, e))
            continue
        for rule in rules:
            if rule[0] == 'seq':
                pos = 0
                for frag in rule[1]:
                    k = body.find(frag, pos)
                    if k < 0:
                        bad.append('%s: missing (in order) %r' % (where, frag))
                        break
                    pos = k + len(frag)
            elif rule[0] == 'never':
                bad += ['%s: must not use %r' % (where, x) for x in rule[1] if x in body]
            elif rule[0] == 'once':
                if body.count(rule[1]) != 1:
                    bad.append('%s: %r appears %d times, want 1' % (where, rule[1], body.count(rule[1])))
            else:
                _, head, inside, ends_return = rule
                k = body.find(head)
                if k < 0:
                    bad.append('%s: missing block %r' % (where, head))
                    continue
                o = k + len(head) - 1 if head.endswith('{') else body.index('{', k + len(head))
                block = body[o + 1:balanced(body, o)]
                bad += ['%s: block %r lacks %r' % (where, head, x) for x in inside if x not in block]
                if ends_return and not block.rstrip().endswith('return;'):
                    bad.append('%s: block %r does not end in return;' % (where, head))
    return bad



def jdk_bin():
    if os.environ.get('JAVA_HOME'):
        return Path(os.environ['JAVA_HOME']) / 'bin'
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    for base in (Path.home() / 'aosp', Path.home() / 'aosp'):
        for arch in archs:
            p = base / 'prebuilts/jdk/jdk21' / arch / 'bin'
            if (p / 'javac').exists():
                return p
    return Path(shutil.which('javac')).parent


DRIVER = r'''
package adapter.activity;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Driver {
    static int failed = 0, passed = 0;
    static void check(String name, boolean got, boolean want) {
        if (got == want) { passed++; } else { failed++; System.out.println("FAIL " + name + " got=" + got + " want=" + want); }
    }
    /** The task's original OH root token (TaskRecord.originalRootToken) and another record's token. */
    static final Object R = new Object(), W = new Object();

    /**
     * The driver's ack wiring around ColdStartAck, line for line with TaskLifecycleDriver (adoptTask, onActivityResumed
     * + armOwedForegroundFallback, onWindowDrawnOnMain + checkForegroundAck, sendForegroundAck, onActivityDestroyed /
     * forgetRecord, firstFrameMaySend) and the first-frame reporter of ActivityClientControllerAdapter.  The source
     * checks in main() pin the calls this model stands for.
     */
    static final class Task {
        final ColdStartAck ack = new ColdStartAck();
        final java.util.ArrayList<Object> stack = new java.util.ArrayList<>(java.util.List.of(R));
        final java.util.HashSet<Object> resumed = new java.util.HashSet<>(), drawn = new java.util.HashSet<>();
        boolean inProcess, pendingFg, gateFired, dropped, rootDestroying;
        int answers;
        Object top() { return stack.get(stack.size() - 1); }
        void legacyResumeRoot() { resumed.add(R); }                       // gate armed (decor listener + 800 ms)
        void adopt() {                                                     // adoptTask (ohForeground)
            boolean owed = ack.onAdopt(true, gateFired);
            if (ColdStartAck.markRootDrawn(true, owed, drawn.contains(R))) drawn.add(R); else drawn.remove(R);
            inProcess = true;
            if (owed) pendingFg = true;
        }
        void start(Object t) { stack.add(t); }
        void resumed(Object t) { resumed.add(t); check(); }                // onActivityResumed
        boolean fallbackArmed(Object t) { return ack.armFallbackOnResume(pendingFg, t == top()); }
        void drew(Object t) { drawn.add(t); if (inProcess) check(); }      // onWindowDrawnOnMain
        void destroy(Object t) { stack.remove(t); resumed.remove(t); }     // onActivityDestroyed; R keeps its task mapping
        void check() { if (pendingFg && resumed.contains(top()) && drawn.contains(top())) send(); }
        void send() { pendingFg = false; if (ack.driverMaySend()) answers++; }   // sendForegroundAck
        void fallback(Object t) {                                          // armOwedForegroundFallback's timer
            if (ColdStartAck.fallbackMaySend(pendingFg, t == top() && resumed.contains(t))) send();
        }
        void drop() { dropped = true; rootDestroying = inProcess; }       // dropTask: marks the root only if in-process
        void gate(Object token) {                                          // reporter: setFgReported, then claim
            gateFired = true;
            if (dropped) { if (!rootDestroying) answers++; return; }       // firstFrameMaySend: task == null
            if (ack.firstFrameMaySend(token, R)) {
                answers++;
                if (pendingFg && ack.takeSuperseded()) pendingFg = false;
            }
        }
    }

    public static void main(String[] a) throws Exception {
        // 1. Takeover before the root's onResume (Patreon: LauncherActivity starts UnifiedLoginActivity in onCreate).
        {
            ColdStartAck c = new ColdStartAck();
            boolean owed = c.onAdopt(true, false);
            check("patreon: driver owes the cold-start answer", owed, true);
            check("patreon: the INITIALIZING root is not marked drawn", ColdStartAck.markRootDrawn(true, owed, false), false);
            check("patreon: the finishing root's resume (not the effective top) arms nothing",
                  c.armFallbackOnResume(true, false), false);
            check("patreon: the successor's resume (effective top) arms the fallback", c.armFallbackOnResume(true, true), true);
            check("patreon: fallback sends while that top is RESUMED", ColdStartAck.fallbackMaySend(true, true), true);
            check("patreon: driver sends the owed answer", c.driverMaySend(), true);
            check("patreon: a late first-frame of the root sends nothing", c.firstFrameMaySend(R, R), false);
            check("patreon: no longer owed after the answer", c.owed(), false);
        }
        // 2. Takeover after the root's onResume (Zello): the first-frame gate is armed and may fire after the takeover.
        {
            ColdStartAck c = new ColdStartAck();
            check("zello: owed (gate armed, not yet fired)", c.onAdopt(true, false), true);
            check("zello: first-frame gate fires first and sends", c.firstFrameMaySend(R, R), true);
            check("zello: the driver's answer is then skipped", c.driverMaySend(), false);
            check("zello: nothing owed afterwards", c.owed(), false);
            c.onForegroundTransaction();
            check("zello: a later OH FOREGROUND transaction (not owed) is answered", c.driverMaySend(), true);
        }
        {
            ColdStartAck c = new ColdStartAck();
            c.onAdopt(true, false);
            check("zello, other order: driver sends first", c.driverMaySend(), true);
            check("zello, other order: the gate's answer is skipped", c.firstFrameMaySend(R, R), false);
        }
        // 2b. The gate already answered before the takeover: nothing owed, old behaviour (root marked drawn).
        {
            ColdStartAck c = new ColdStartAck();
            boolean owed = c.onAdopt(true, true);
            check("answered before takeover: not owed", owed, false);
            check("answered before takeover: root marked drawn as before", ColdStartAck.markRootDrawn(true, owed, false), true);
            check("answered before takeover: resumes arm no owed fallback", c.armFallbackOnResume(true, true), false);
            check("answered before takeover: later driver answers go out", c.driverMaySend(), true);
        }
        // 3. Clear-task: the root is finished at once, the new root is the effective top; only its resume counts.
        {
            ColdStartAck c = new ColdStartAck();
            c.onAdopt(true, false);
            check("clear-task: root resume while FINISHING arms nothing", c.armFallbackOnResume(true, false), false);
            check("clear-task: new root resume arms the fallback", c.armFallbackOnResume(true, true), true);
            check("clear-task: fallback does not send if the top is no longer RESUMED",
                  ColdStartAck.fallbackMaySend(true, false), false);
            check("clear-task: fallback does not send once the answer is no longer pending",
                  ColdStartAck.fallbackMaySend(false, true), false);
        }
        // 4. Duplicate answers under a race between the two paths: exactly one wins every time.
        {
            int bothOrNeither = 0;
            for (int i = 0; i < 20000; i++) {
                final ColdStartAck c = new ColdStartAck();
                c.onAdopt(true, false);
                final AtomicBoolean d = new AtomicBoolean(), f = new AtomicBoolean();
                final CountDownLatch go = new CountDownLatch(1);
                Thread t1 = new Thread(() -> { try { go.await(); } catch (InterruptedException e) { } d.set(c.driverMaySend()); });
                Thread t2 = new Thread(() -> { try { go.await(); } catch (InterruptedException e) { } f.set(c.firstFrameMaySend(R, R)); });
                t1.start(); t2.start(); go.countDown(); t1.join(); t2.join();
                if (d.get() == f.get()) bothOrNeither++;
            }
            check("race: exactly one of driver / first-frame sends (20000 runs)", bothOrNeither == 0, true);
        }
        // 4b. A stale "superseded" (first-frame won, driver never tried) must not swallow a later answer.
        {
            ColdStartAck c = new ColdStartAck();
            c.onAdopt(true, false);
            check("stale: first-frame wins while owed", c.firstFrameMaySend(R, R), true);
            c.cancel();   // OH BACKGROUND before the driver tried
            check("stale after BACKGROUND: next driver answer goes out", c.driverMaySend(), true);
            ColdStartAck c2 = new ColdStartAck();
            c2.onAdopt(true, false);
            c2.firstFrameMaySend(R, R);
            c2.onForegroundTransaction();   // a new OH FOREGROUND before the driver tried
            check("stale before a new FOREGROUND transaction: its answer goes out", c2.driverMaySend(), true);
        }
        // 5. OH BACKGROUND / INITIAL before the answer cancels the debt.
        {
            ColdStartAck c = new ColdStartAck();
            c.onAdopt(true, false);
            c.cancel();
            check("cancel: no fallback armed afterwards", c.armFallbackOnResume(true, true), false);
            check("cancel: a later OH FOREGROUND transaction is answered normally", c.driverMaySend(), true);
        }
        // 7. PR #39 review F1, XiaomiMiFitness regress16 (14:09:25.907 FOREGROUND .. 27.481 second state:5): the splash
        //    root resumes on the legacy path (gate armed), the task is taken over, the successor resumes and draws
        //    (driver answers), the root is destroyed, and the root's gate fires at its 800 ms fallback.  One answer.
        {
            Task t = new Task();
            t.legacyResumeRoot();
            t.adopt();
            check("xiaomi: driver owes the answer (gate armed, not fired)", t.pendingFg, true);
            t.start(W);
            t.resumed(W);
            check("xiaomi: owed fallback armed by the successor's resume", t.fallbackArmed(W), true);
            t.drew(W);
            check("xiaomi: driver answered on the successor's first frame", t.answers == 1, true);
            t.destroy(R);
            check("xiaomi: root left the stack", t.stack.contains(R), false);
            t.gate(R);
            check("xiaomi: the destroyed root's gate (800 ms fallback) sends nothing: one answer", t.answers == 1, true);
        }
        {
            Task t = new Task();
            t.legacyResumeRoot();
            t.adopt();
            t.start(W);
            t.resumed(W);
            t.destroy(R);
            t.gate(R);
            check("xiaomi, gate first after the root's destroy: the gate answers", t.answers == 1, true);
            check("xiaomi, gate first: the driver's pending ack is dropped", t.pendingFg, false);
            t.drew(W);
            check("xiaomi, gate first: the successor's first frame sends nothing more", t.answers == 1, true);
            t.fallback(W);   // the owed fallback timer, if it was already queued, finds nothing pending
            check("xiaomi, gate first: the owed fallback sends nothing", t.answers == 1, true);
        }
        // 7a. PR #39 R2 review N2: the whole task is dropped (OH INITIAL) after the driver answered and before the
        //     root's gate fires at its 800 ms fallback: the gate finds no task and must not answer again.
        {
            Task t = new Task();
            t.legacyResumeRoot();
            t.adopt();
            t.start(W);
            t.resumed(W);
            t.drew(W);
            t.destroy(R);
            t.drop();
            t.gate(R);
            check("dropped in-process task: the late gate sends nothing (one answer)", t.answers == 1, true);
        }
        {
            Task t = new Task();
            t.legacyResumeRoot();
            t.drop();   // a legacy task (never taken over) removed before its gate fired: unchanged, the gate answers
            t.gate(R);
            check("dropped legacy task: its gate still answers as before", t.answers == 1, true);
        }
        // 7b. Patreon through the model: no gate, the driver answers once on the successor's first frame.
        {
            Task t = new Task();
            t.adopt();
            check("patreon model: root not drawn", t.drawn.contains(R), false);
            t.start(W);
            t.resumed(W);
            check("patreon model: no answer before the successor's frame", t.answers == 0, true);
            t.drew(W);
            t.destroy(R);
            check("patreon model: one answer", t.answers == 1, true);
        }
        // 8. A gate of a token that is not the task's original root is not the cold start: let through, claims nothing.
        {
            ColdStartAck c = new ColdStartAck();
            c.onAdopt(true, false);
            check("other token: its gate is let through", c.firstFrameMaySend(W, R), true);
            check("other token: the driver still owes the cold start", c.owed(), true);
            check("other token: the driver's owed answer goes out", c.driverMaySend(), true);
        }
        // 9. Review F2 / M11: the gate claimed before onAdopt, and adoptTask read isFgReported before the gate set it.
        {
            ColdStartAck c = new ColdStartAck();
            check("gate before adopt: gate sends", c.firstFrameMaySend(R, R), true);
            check("gate before adopt, stale isFgReported=false: driver owes nothing", c.onAdopt(true, false), false);
            check("gate before adopt: no owed fallback", c.armFallbackOnResume(true, true), false);
        }
        // 9b. The other side of that race: the gate set isFgReported but has not claimed yet when adoptTask reads it.
        //     The gate must still send (onAdopt does not take a fired gate as sent).
        {
            ColdStartAck c = new ColdStartAck();
            check("gate fired, not claimed: driver owes nothing", c.onAdopt(true, true), false);
            check("gate fired, not claimed: the gate's claim then sends", c.firstFrameMaySend(R, R), true);
        }
        // 10. Review F3: a root that drew before the takeover stays drawn even while owed (Zello); one that drew
        //     nothing does not (Patreon); a background takeover never.
        check("zello root drew: marked drawn although owed", ColdStartAck.markRootDrawn(true, true, true), true);
        check("patreon root drew nothing: not marked drawn", ColdStartAck.markRootDrawn(true, true, false), false);
        check("background root: not drawn", ColdStartAck.markRootDrawn(false, false, true), false);
        // 11. Review F4: the superseded attempt is dropped once; a FOREGROUND transaction in between keeps its own ack.
        {
            ColdStartAck c = new ColdStartAck();
            c.onAdopt(true, false);
            c.firstFrameMaySend(R, R);
            check("superseded: taken once", c.takeSuperseded(), true);
            check("superseded: not twice", c.takeSuperseded(), false);
            check("superseded taken: a later driver answer goes out", c.driverMaySend(), true);
            ColdStartAck c2 = new ColdStartAck();
            c2.onAdopt(true, false);
            c2.firstFrameMaySend(R, R);
            c2.onForegroundTransaction();
            check("new FOREGROUND transaction before the drop: nothing to drop", c2.takeSuperseded(), false);
        }
        // 12. Every sequence of up to 7 operations (one adoption): at most one cold-start answer, i.e. one root-gate
        //     send or one driver send while owed; and exactly one when the task is adopted in the foreground first,
        //     nothing cancels, and both the driver and the root gate get to try.
        {
            String[] ops = { "adopt", "adoptFired", "adoptBg", "driver", "gateRoot", "gateOther", "fgTxn", "cancel", "take" };
            int n = ops.length, bad = 0, seqs = 0;
            int[] idx = new int[7];
            for (int len = 1; len <= 7; len++) {
                java.util.Arrays.fill(idx, 0);
                while (true) {
                    int adopts = 0;
                    for (int i = 0; i < len; i++) if (ops[idx[i]].startsWith("adopt")) adopts++;
                    if (adopts <= 1) {
                        seqs++;
                        ColdStartAck c = new ColdStartAck();
                        int answers = 0;
                        boolean drv = false, gate = false, cancelled = false;
                        for (int i = 0; i < len; i++) {
                            switch (ops[idx[i]]) {
                                case "adopt": c.onAdopt(true, false); break;
                                case "adoptFired": c.onAdopt(true, true); break;
                                case "adoptBg": c.onAdopt(false, false); break;
                                case "driver": { boolean owed = c.owed(); if (c.driverMaySend() && owed) answers++; drv = true; break; }
                                case "gateRoot": if (c.firstFrameMaySend(R, R)) answers++; gate = true; break;
                                case "gateOther": c.firstFrameMaySend(W, R); break;
                                case "fgTxn": c.onForegroundTransaction(); break;
                                case "cancel": c.cancel(); cancelled = true; break;
                                case "take": c.takeSuperseded(); break;
                            }
                        }
                        boolean live = len > 0 && ops[idx[0]].equals("adopt") && !cancelled && drv && gate;
                        if (answers > 1 || (live && answers != 1)) {
                            if (bad++ < 5) {
                                StringBuilder b = new StringBuilder();
                                for (int i = 0; i < len; i++) b.append(ops[idx[i]]).append(' ');
                                System.out.println("  sequence " + b + "-> " + answers + " answers");
                            }
                        }
                    }
                    int k = len - 1;
                    while (k >= 0 && ++idx[k] == n) { idx[k] = 0; k--; }
                    if (k < 0) break;
                }
            }
            check("sequences: at most one cold-start answer, exactly one when owed and both try (" + seqs + ")", bad == 0, true);
        }
        // 6. OH has the task in the background at the takeover: nothing owed.
        {
            ColdStartAck c = new ColdStartAck();
            check("background takeover: not owed", c.onAdopt(false, false), false);
            check("background takeover: root not marked drawn", ColdStartAck.markRootDrawn(false, false, false), false);
        }
        System.out.println("passed=" + passed + " failed=" + failed);
        System.exit(failed == 0 ? 0 : 1);
    }
}
'''


def main():
    bad = wiring_failures()
    for b in bad:
        print('FAIL wiring', b)
    print('wiring checks: methods=%d failed=%d' % (len(WIRING), len(bad)), flush=True)
    jdk = jdk_bin()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src = d / 'src/adapter/activity'
        src.mkdir(parents=True)
        drv = src / 'Driver.java'
        drv.write_text(DRIVER)
        out = d / 'classes'
        out.mkdir()
        subprocess.run([str(jdk / 'javac'), '--release', '17', '-d', str(out), str(SRC), str(drv)], check=True)
        r = subprocess.run([str(jdk / 'java'), '-cp', str(out), 'adapter.activity.Driver'])
        ok = r.returncode == 0 and not bad
        print('host_foreground_ack_test:', 'PASS' if ok else 'FAIL')
        raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
