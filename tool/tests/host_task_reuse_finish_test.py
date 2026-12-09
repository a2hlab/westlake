#!/usr/bin/env python3
"""Host test of T19-B4: a task whose last Activity finished takes no Activity before OH's INITIAL arrives.

The device sequence (c358-residual12, com.github.android; T19 REPORT §3): the task root (OH-launched MainActivity)
finishes in onCreate, then starts its sign-in.  TaskLifecycleDriver.doFinish takes the "finish last" branch (C:
liveCount() <= 1 -> markDestroying + terminateTask); OH's INITIAL, which sets ohTerminating, only comes later.  Until
then the task was isUsable(), so
  (1) a NEW_TASK start was reused into it (InProcessActivityStarter putIntoExisting -> AdapterTaskManager
      .findReusableTask -> startIntoTask), and
  (2) a plain start from the finishing root (the splash pattern finish(); startActivity(next)) went into it through
      computeTargetTask (sourceUsable checked ohTerminating only),
and in both cases the new Activity's window was a task window with no session to join: WindowSessionAdapter
.addToDisplay -> ADD_INVALID_DISPLAY -> InvalidDisplayException.  (1) is AOSP parity: RootWindowContainer.findTask
skips a task without a non-finishing Activity.  (2) is crash-avoidance, NOT parity: AOSP 17 keeps the start in the
source task (computeTargetTask), which survives; here the OH ability is already being terminated (T27 would defer it).

The fix under test: TaskRecord.finishRequested.
  - Set at the finish request when the record is the task's last live one (TaskLifecycleDriver.finish: an off-main
    finish() only posts doFinish, review Codex 2), and in doFinish's branch C before terminateTask -- both through
    TaskRecord.requestFinishIfLast, whose check and write share the monitor of TaskRecord.pushUnlessEnding /
    pushAllUnlessEnding, the push of every calling-thread start (startInProcess, startWhenForeground, startFolded):
    a start racing a finish either pushed first (the finish is then not the last) or is refused (review Codex on
    745b8af8, 1); a refused start goes to OH flagged NEW_TASK.  doClearTop honours the flag too (Codex on 745b8af8, 2).
  - isUsable() is false while it is set (findReusableTask / findTaskWithRoot skip the task).
  - tryStartInner turns a start from such a source into NEW_TASK and drops its result (AOSP drops a finishing
    source's result: ActivityStarter resultRecord = null); sourceUsable() also refuses it (startActivities).
  - startIntoTask, the one entry every start into a task passes (app starts, AppTask.startActivity, OH's isNewWant
    re-launch), pushes nothing into such a task (review ds-204-r1 B1); doClearTask / fallbackStart drop the start.
  - An OH FOREGROUND before INITIAL (moveTaskToFront, isNewWant re-launch) does not revive the finished Activity: it
    is acked like an empty stack, nothing is shown (review Codex 3).
  - Cleared only when the task is not ending after all: both terminate routes refused (review Codex 4), the finish
    was not the last (a start got in between the finish request and doFinish), or a finish set it early and was then
    ignored with nothing terminated (ds-204-r2 S6).
  - TaskRecord.terminateRequested remembers an accepted terminate: a second finish of the record is a no-op, so a
    refused second terminate cannot clear the flag (ds-204-r2 B2).
  - The no-revival answer is the ack alone (sendForegroundAck: timer, pending state, the real ColdStartAck claim; for a
    finishing task no focus request / task top) (ds-204-r2 N9, S7).
  - startActivities from a finishing source goes to OH with NEW_TASK on every intent (ds-204-r2 S4); AppTask
    .startActivity into a finishing task throws AOSP's "Unable to find task ID" (ds-204-r2 S5).

How: these REAL source pieces are cut out and compiled into a small Java model (stand-ins with the same field and method
names; ColdStartAck.java compiled as is): TaskRecord.isUsable(), requestFinishIfLast(), pushUnlessEnding(),
pushAllUnlessEnding(), sourceUsable(), TaskLifecycleDriver.finish()'s early
set, doFinish's head (the ignore path and the terminateRequested no-op), its branch-C block with its own condition and
the not-last clear after it (terminateTask is a stub that records whether the flag was
already set and returns a chosen result), clearFinishRequested(), onOhForeground's no-revival block with the real
sendForegroundAck(), the finishRequested guard at the top of startIntoTask, startInTask's AppTask guard,
tryStartActivitiesInner's finishing-source block, tryStartInner's sourceEnding / resultRecord statements, and
intoTaskOrOh (a refused start into a task goes to OH with NEW_TASK; handOffToOh is a recording stub).
findReusableTask / findTaskWithRoot are modelled.  TEXT pins (a refactor that renames them fails the pin without a
behaviour change; fix the pin with it): the isUsable() guards of findReusableTask / findTaskWithRoot (AdapterTaskManager,
a file this PR does not touch); the guard's position in startIntoTask; the finishRequested conditions of doClearTask,
doClearTop, doReorderToFront and fallbackStart; the push-time check of startInProcess / startFolded / startWhenForeground
(pushUnlessEnding / pushAllUnlessEnding / pushPending(..., true)) and their ending-task refusal before adoptTask; A_PUSH's NOT_HANDLED for a refused push, the two
NEW_TASK loops of tryStartActivitiesInner, fallbackStart's cancel of a refused push; the assignment counts (comments
stripped).  The host test is not a build: the jar build on the build host is (a method it does not cut out can break javac
unseen, as 8406f57d's pushPending did).
--selftest-mutations applies source mutations; each must fail a check.
JDK: $JAVA_HOME/bin, else an AOSP prebuilt jdk21 (~/aosp or the aosp.17.0.0.r1 checkout), else PATH.
Run: python3 tool/tests/host_task_reuse_finish_test.py [--selftest-mutations]
"""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / 'src/framework/app-bridge/activity/java'
FILES = {n: JAVA / n for n in ('TaskRecord.java', 'TaskLifecycleDriver.java', 'InProcessActivityStarter.java',
                               'AdapterTaskManager.java', 'ColdStartAck.java')}


def find_jdk(*, fail_on_broken=False):
    cands = []
    failures = []
    if os.environ.get('JAVA_HOME'):
        cands.append(Path(os.environ['JAVA_HOME']) / 'bin')
    hosts = (['darwin-arm64', 'darwin-x86'] if platform.machine() == 'arm64' else ['darwin-x86']) \
        if platform.system() == 'Darwin' else ['linux-x86']
    for base in (Path.home() / 'aosp', Path.home() / 'aosp', Path.home() / 'aosp.17.0.0.r1'):
        for host in hosts:
            cands.append(base / 'prebuilts/jdk/jdk21' / host / 'bin')
    for c in cands:
        if (c / 'javac').exists() and (c / 'java').exists():
            try:
                rc = subprocess.run([str(c / 'javac'), '-version'], capture_output=True).returncode
                if rc == 0:
                    return c
                failures.append(f'{c / "javac"} rc={rc}')
            except OSError as exc:   # allow a usable fallback, e.g. after a wrong-architecture candidate
                failures.append(f'{c / "javac"}: {exc}')
    j = shutil.which('javac')
    try:
        if j:
            rc = subprocess.run([j, '-version'], capture_output=True).returncode
            if rc == 0:
                return Path(j).parent
            failures.append(f'{j} rc={rc}')
    except OSError as exc:
        failures.append(f'{j}: {exc}')
    if fail_on_broken and failures:
        raise RuntimeError('no working JDK after compiler probe: ' + ', '.join(failures))
    return None


def method_body(src, header):
    """The text between the braces of the method whose declaration contains `header` (first match)."""
    i = src.find(header)
    if i < 0:
        raise SystemExit('source changed: %r not found' % header)
    j = src.index('{', i)
    depth, k = 0, j
    while True:
        c = src[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[j + 1:k]
        k += 1


def block_after(src, start, opener):
    """The body of the first block that opens with `opener` after offset `start`."""
    i = src.index(opener, start)
    return method_body(src[i:], opener)


def sources(over=None):
    s = {n: p.read_text() for n, p in FILES.items()}
    if over:
        s.update(over)
    return s


# ---- source pieces and pins ----
COND_C = 'if (task.requestFinishIfLast(rec)) {'
GUARD = 'if (task.finishRequested) {'
SE_FROM, SE_TO = 'boolean sourceEnding = ', '? source : null;'


def branch_c(drv):
    fin = method_body(drv, 'private void doFinish(TaskRecord task, TaskActivityRecord rec, int resultCode, Intent data)')
    if COND_C not in fin:
        raise SystemExit('source changed: doFinish has no %r' % COND_C)
    return fin, block_after(fin, 0, COND_C)


def into_task_body(st):
    return method_body(st, 'boolean inTaskMode, boolean addingToTask, IBinder caller, String how,\n            boolean frontByOh)')


def source_ending(st):
    i = st.find(SE_FROM)
    j = st.find(SE_TO, i)
    if i < 0 or j < 0:
        raise SystemExit('source changed: tryStartInner sourceEnding / resultRecord statements not found')
    return st[i:j + len(SE_TO)]


def first_if(body):
    m = re.search(r'if \(([^{]*)\) \{', body)
    return m.group(1) if m else ''


def code_only(src):
    """`src` without // comments (the counted statements must be code, ds-204-r2 N8)"""
    return '\n'.join(l.split('//')[0] for l in src.split('\n'))


def precheck_before_adopt(body):
    """the ending-task refusal precedes adoptTask (N3: an ending task is not adopted for a start it refuses)"""
    a, b = body.find('if (task.finishRequested || task.ohTerminating) {'), body.find('adoptTask(task)')
    return 0 <= a < b


def pins(s):
    """-> (number of pin checks, failures); each check fails at most once"""
    tr, drv, st, mgr = (code_only(s[n]) for n in ('TaskRecord.java', 'TaskLifecycleDriver.java', 'InProcessActivityStarter.java',
                                                   'AdapterTaskManager.java'))
    checks = [
        ('TaskRecord: no `volatile boolean finishRequested;`', bool(re.search(r'volatile boolean finishRequested;', tr))),
        ('finishRequested = true must appear once, in TaskRecord.requestFinishIfLast (found %d in TaskRecord, %d elsewhere)'
         % (tr.count('finishRequested = true'), (drv + st + mgr).count('finishRequested = true')),
         tr.count('finishRequested = true') == 1 and 'finishRequested = true' in method_body(tr, 'synchronized boolean requestFinishIfLast(')
         and 'finishRequested = true' not in drv + st + mgr),
        ('TaskLifecycleDriver must request the finish through requestFinishIfLast exactly twice (finish() and branch C), found %d'
         % drv.count('task.requestFinishIfLast(rec)'), drv.count('task.requestFinishIfLast(rec)') == 2),
        ('a calling-thread start pushes without the ending check (startInProcess / startFolded / startWhenForeground)',
         'task.pushUnlessEnding(rec)' in method_body(drv, 'boolean startInProcess(final TaskRecord task, final TaskActivityRecord rec)')
         and 'task.pushAllUnlessEnding(all)' in method_body(drv, 'boolean startFolded(final TaskRecord task, List<TaskActivityRecord> lowers,')
         and 'pushPending(task, rec, true' in method_body(drv, 'boolean startWhenForeground(final TaskRecord task, final TaskActivityRecord rec)')),
        ('a refused calling-thread push is not reported back (A_PUSH NOT_HANDLED, fold NEW_TASK, start into a task -> OH with NEW_TASK)',
         'return pushed ? ActivityManager.START_SUCCESS : NOT_HANDLED;' in st
         and 'handOffToOh(intent, flags | Intent.FLAG_ACTIVITY_NEW_TASK)' in method_body(st, 'private static int intoTaskOrOh(')
         and st.count('for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);') == 3),
        ('a calling-thread start adopts an ending task before refusing it (ds-204-r4 N3; pin per ds-204-r5 SF1)',
         all(precheck_before_adopt(method_body(drv, h)) for h in (
             'boolean startInProcess(final TaskRecord task, final TaskActivityRecord rec)',
             'boolean startFolded(final TaskRecord task, List<TaskActivityRecord> lowers,',
             'boolean startWhenForeground(final TaskRecord task, final TaskActivityRecord rec)'))),
        ('TaskLifecycleDriver.doReorderToFront does not honour finishRequested (ds-204-r4 N4)',
         'task.finishRequested' in first_if(method_body(drv, 'private void doReorderToFront('))),
        ('fallbackStart does not cancel the result of a refused push (ds-204-r4 N1)',
         'if (!pushed) cancelStartResult(task, req);' in method_body(drv, 'private void fallbackStart(')),
        ('startInTask maps a refusal for ohTerminating differently from finishRequested (ds-204-r4 N2)',
         'if (rc == NOT_HANDLED && (task.finishRequested || task.ohTerminating)) {' in st),
        ('TaskLifecycleDriver.doClearTop does not honour finishRequested (review Codex on 745b8af8, 2)',
         'task.finishRequested' in first_if(method_body(drv, 'private void doClearTop('))),
        ('finishRequested is cleared outside clearFinishRequested()',
         len(re.findall(r'finishRequested\s*=\s*false', drv)) == 1
         and 'finishRequested = false' in method_body(drv, 'private void clearFinishRequested(')),
        ('finishRequested is assigned outside TaskLifecycleDriver / TaskRecord.requestFinishIfLast',
         not re.search(r'finishRequested\s*=', st + mgr) and len(re.findall(r'finishRequested\s*=', tr)) == 1),
        ('terminateRequested is not assigned exactly once (true, after an accepted terminate) or is assigned elsewhere',
         drv.count('terminateRequested = true') == 1 and not re.search(r'terminateRequested\s*=\s*false', drv)
         and not re.search(r'terminateRequested\s*=', tr + st + mgr)),
    ]
    for hdr in ('TaskRecord findReusableTask(ActivityInfo target, Intent intent)', 'TaskRecord findTaskWithRoot(ActivityInfo target, Intent intent)'):
        checks.append(('AdapterTaskManager.%s does not skip !isUsable() tasks' % hdr.split('(')[0].split()[-1],
                       'if (!t.isUsable()) continue;' in method_body(mgr, hdr)))
    checks += [
        ('computeTargetTask no longer goes through sourceUsable', 'sourceUsable(sourceTask, source, resultTo)' in st),
        ('startIntoTask does not open with the finishRequested guard (every push must pass it first)',
         into_task_body(st).lstrip().startswith(GUARD)),
        ('TaskLifecycleDriver.doClearTask does not hand off a start for a finishRequested task',
         'task.finishRequested' in first_if(method_body(drv, 'private void doClearTask('))),
        ('TaskLifecycleDriver.fallbackStart does not hand off a start for a finishRequested task',
         'task.finishRequested' in first_if(method_body(drv, 'private void fallbackStart('))),
    ]
    return len(checks), [w for w, ok in checks if not ok]


MODEL = r'''
import java.util.*;
public class M {
  enum State { RESUMED, FINISHING, DESTROYED }
  static class Info { String name; Info(String n){name=n;} }
  static class Rec { String cls; Object token = new Object(); State state = State.RESUMED; Rec(String c){cls=c;}
    boolean isLive(){ return state != State.FINISHING && state != State.DESTROYED; }
    String shortName(){ return cls; } }
  static class TaskRecord {
    volatile boolean dropped, finishRequested, terminateRequested, ohTerminating, ohDead; String rootAffinity, realActivity; int id;
    boolean pendingOhStart, finishWasDeferred;
    Runnable finishAfterPause;
    final Object originalRootToken = new Object();
    enum OhAck { NONE, FOREGROUND }
    volatile OhAck pendingOhAck = OhAck.NONE; long rootOhToken = 0x77; final ColdStartAck coldStartAck = new ColdStartAck();
    final List<Rec> stack = new ArrayList<>();
    Rec effectiveTop(){ for (int i = stack.size()-1; i >= 0; i--) if (stack.get(i).isLive()) return stack.get(i); return null; }
    Rec liveBottom(){ for (Rec r : stack) if (r.isLive()) return r; return null; }
    int liveCount(){ int n = 0; for (Rec r : stack) if (r.isLive()) n++; return n; }
    boolean contains(Rec r){ return stack.contains(r); }
    /*TRGATE*/
    String resolveTaskId(){ return "" + id; }
    boolean isUsable() { /*ISUSABLE*/ }
  }
  static class Req { Info target; Intent launchIntent = new Intent(); Req(String n){ target = new Info(n); } String targetName() { return target.name; } }
  static class Intent { static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000; int flags; Intent() {} Intent(Intent o) { flags = o.flags; }
    void addFlags(int f){ flags |= f; } }
  static List<String> log = new ArrayList<>();
  static class AdapterLog { static void partial(String t, String m){ log.add("P " + m); } static void i(String t, String m){ log.add("I " + m); }
    static void w(String t, String m){ log.add("W " + m); }
    static void d(String t, String m){} }
  static class OhTokenRegistry { static void markDestroying(Object token){ calls.add("markDestroying"); } }
  static class PendingOhLaunchGate {
    static boolean isClosing(Object token) { return false; }
    static boolean isDestroyed(Object token) { return false; }
    static boolean defer(Object token, java.util.function.BooleanSupplier close, Runnable onDeferred) { return false; }
    static void finishAfterPause(Object token, long address, java.util.function.BooleanSupplier close) {
      close.getAsBoolean();
    }
  }
  static void flushPending(TaskRecord task) {}
  static class AdapterTaskManager { static final boolean DIAG = false; }
  static final String TAG = "T";
  static final int NOT_HANDLED = -100;
  static List<String> calls = new ArrayList<>();
  static boolean TERMINATE_OK = true;
  static boolean terminateTask(TaskRecord task, int resultCode, String why) { calls.add("terminateTask " + task.id + " flagSet=" + task.finishRequested); return TERMINATE_OK; }
  static void clearFinishRequested(TaskRecord task, String why) { /*CLEARFR*/ }
  // an off-main finish(): the REAL early set, then doFinish is posted to the main looper (run later by runMain())
  static final ArrayDeque<Runnable> mainQ = new ArrayDeque<>();
  static void finish(TaskRecord task, Rec rec, int resultCode) { /*EARLY*/ mainQ.add(() -> doFinish(task, rec, resultCode)); }
  static void runMain() { while (!mainQ.isEmpty()) mainQ.poll().run(); }
  static List<String> acks = new ArrayList<>(), shown = new ArrayList<>(), focus = new ArrayList<>();
  static final int OH_ACK_FOREGROUND = 2;
  static class ActivityClientControllerAdapter { static int ohTransitionDoneForTask(long root, int state) { acks.add("fg " + state); return 0; } }
  static void cancelOhAckTimer(TaskRecord task) { calls.add("cancelOhAckTimer"); }
  static void diag(String m) {}
  static class WindowSessionAdapter { static void requestFocusForOhToken(long root) { focus.add("focus " + root); } }
  static void applyTaskTop(TaskRecord task) { focus.add("top " + task.id); }
  static void sendForegroundAck(TaskRecord task, String why) { /*ACKFG*/ }
  // onOhForeground: (real) the FOREGROUND transaction reaches the cold-start state, the REAL no-revival block, then
  // (modelled) the top is shown
  static void onOhForeground(TaskRecord task) { task.coldStartAck.onForegroundTransaction(); /*REVIVE*/
    Rec top = task.effectiveTop(); if (top != null) shown.add(top.cls); }
  // startInTask's REAL AppTask guard; tryStartActivitiesInner's REAL finishing-source block
  static int startInTask(TaskRecord task, Object intent) throws Exception { if (intent == null) return NOT_HANDLED; /*APPTASK*/ return 0; }
  static int startActivities(TaskRecord task, Rec source, List<Intent> intents) { /*STARTACTS*/ return 0; }
  static int lastHandOff = -1;
  // queued starts on an ending task (Codex on bb4df90c, 2): the REAL handOffEndingStart and the REAL ending branches
  static List<Integer> ohStarts = new ArrayList<>(); static int cancelled = 0;
  static class ActivityTaskManagerAdapter { static int startViaOh(Intent i, Object caller) { ohStarts.add(i.flags); return 0; } }
  static void cancelStartResult(TaskRecord task, Req req) { cancelled++; }
  static void handOffEndingStart(TaskRecord task, Req req, String why) { /*HANDOFFEND*/ }
  static String fallbackStartHead(TaskRecord task, Req req, String why) { /*FALLBACKHEAD*/ return "in-process"; }
  static String clearTaskHead(TaskRecord task, Req req) { /*CLEARTASKHEAD*/ return "cleared"; }
  // the refusals, decided at the point of refusal (Codex on bb4df90c, 1)
  static int refusalHandOff(TaskRecord sourceTask, Rec source, int flags, Object intent, Object resultTo) { /*REFUSAL*/ return 0; }
  static int startActsRefusal(TaskRecord task, Rec source, List<Intent> intents, Object resultTo) { /*SAREFUSAL*/ return 0; }
  static int handOffToOh(Object intent, int flags) { lastHandOff = flags; return NOT_HANDLED; }
  static int startIntoTask(TaskRecord task, Req req, int flags, boolean reused, boolean inTaskMode, boolean addingToTask,
                           Object caller, String how) { return startIntoTask(task, req, how, false); }
  static int intoTaskOrOh(Object intent, TaskRecord task, Req req, int flags, boolean reused, boolean inTaskMode,
                          boolean addingToTask, Object caller, String how) { /*INTOOH*/ }
  static boolean sourceUsable(TaskRecord task, Rec source, Object resultTo) { /*SOURCEUSABLE*/ }
  // startIntoTask: the REAL finishRequested guard, then the push it protects
  static int startIntoTask(TaskRecord task, Req req, String how, boolean frontByOh) {
    /*GUARD*/
    Rec r = new Rec(req.target.name); return task.pushUnlessEnding(r) ? 0 : NOT_HANDLED; }
  // tryStartInner's REAL sourceEnding / resultRecord statements -> "flags|result"
  static String startFlags(TaskRecord sourceTask, Rec source, Info target, int flags, int requestCode) {
    /*SOURCEENDING*/
    return Integer.toHexString(flags) + "|" + (resultRecord == null ? "noresult" : resultRecord.cls); }
  static final List<TaskRecord> tasks = new ArrayList<>();
  // AdapterTaskManager.findReusableTask / findTaskWithRoot (their `if (!t.isUsable()) continue;` is pinned)
  static TaskRecord findReusableTask(String cls, String aff) {
    TaskRecord cand = null;
    for (TaskRecord t : tasks) { if (!t.isUsable()) continue;
      if (cls.equals(t.realActivity)) return t; if (cand == null && aff.equals(t.rootAffinity)) cand = t; }
    return cand; }
  static TaskRecord findTaskWithRoot(String cls) {
    for (TaskRecord t : tasks) { if (!t.isUsable()) continue; Rec root = t.liveBottom();
      if (cls.equals(t.realActivity) || (root != null && root.cls.equals(cls))) return t; }
    return null; }
  // TaskLifecycleDriver.doFinish: the REAL branch C (condition and block); branch A / B mark the record finishing
  static void doFinish(TaskRecord task, Rec rec, int resultCode) {
    /*FINHEAD*/
    /*BRANCHC*/
    /*NOTLAST*/
    rec.state = State.FINISHING; }
  static String startNewTask(String cls, String aff) { TaskRecord hit = findReusableTask(cls, aff); return hit == null ? "OH" : "reused " + hit.id; }
  static String startPlain(TaskRecord sourceTask, Rec source) { return sourceUsable(sourceTask, source, null) ? "into " + sourceTask.id : "OH"; }
  static int pass = 0, fail = 0;
  static void check(String what, boolean ok) { if (ok) pass++; else { fail++; System.out.println("FAIL " + what); } }
  static TaskRecord github() { tasks.clear(); calls.clear(); acks.clear(); shown.clear(); focus.clear(); mainQ.clear(); TERMINATE_OK = true; TaskRecord t = new TaskRecord(); t.id = 7; t.rootAffinity = "com.github.android";
    t.realActivity = "MainActivity"; t.stack.add(new Rec("MainActivity")); tasks.add(t); return t; }
  public static void main(String[] a) {
    // control: no finish -> the NEW_TASK start of the sign-in is reused (the test sees the reuse at all)
    TaskRecord t = github();
    check("control: a live task is reused by a same-affinity NEW_TASK start", startNewTask("SimplifiedLoginActivity", "com.github.android").equals("reused 7"));
    check("control: a plain start from a live root goes into its task", startPlain(t, t.stack.get(0)).equals("into 7"));
    check("control: startIntoTask pushes into a live task", startIntoTask(t, new Req("X"), "control", false) == 0 && t.stack.size() == 2);
    t = github();
    check("control: a for-result plain start from a live root keeps its flags and result", startFlags(t, t.stack.get(0), new Info("Next"), 0, 5).equals("0|MainActivity"));
    // c358: the root finishes (branch C), then starts its sign-in with NEW_TASK, before OH's INITIAL
    t = github(); Rec root = t.stack.get(0); doFinish(t, root, 0);
    check("c358: finishing the last Activity sends terminateTask", calls.stream().anyMatch(c -> c.startsWith("terminateTask 7")));
    check("c358: the flag is set BEFORE terminateTask (the task stops being reusable first)", calls.contains("terminateTask 7 flagSet=true"));
    check("c358: OH INITIAL has not arrived yet (ohTerminating false)", !t.ohTerminating);
    check("c358: the root record is still live at this point (branch C does not mark it)", root.isLive());
    check("c358: the task is not usable after the finish request", !t.isUsable());
    check("c358: branch C logs the flag (INFO)", log.stream().anyMatch(l -> l.startsWith("I ") && l.contains("finishRequested")));
    check("c358: the NEW_TASK sign-in start is NOT reused into the dying task -> OH path", startNewTask("SimplifiedLoginActivity", "com.github.android").equals("OH"));
    // splash: finish(); startActivity(next) without NEW_TASK -> NEW_TASK, no result; sourceUsable refuses too
    check("splash: a plain start from the finishing root gets FLAG_ACTIVITY_NEW_TASK", startFlags(t, root, new Info("Next"), 0, -1).equals("10000000|noresult"));
    check("splash: a for-result start from the finishing root drops the result (AOSP: finishing source)", startFlags(t, root, new Info("Next"), 0, 5).equals("10000000|noresult"));
    check("splash: sourceUsable sends a start from the finishing root to the OH path", startPlain(t, root).equals("OH"));
    // B1 (review ds-204-r1): every start into the task -- OH isNewWant re-launch, AppTask, a racing app start -- is refused
    int before = t.stack.size();
    check("B1: OH re-launch (isNewWant) into the finishing task is not pushed", startIntoTask(t, new Req("MainActivity"), "OH reuse", true) == NOT_HANDLED);
    check("B1: AppTask.startActivity into the finishing task is not pushed", startIntoTask(t, new Req("Other"), "AppTask", false) == NOT_HANDLED);
    check("B1: nothing entered the finishing task", t.stack.size() == before && t.liveCount() == 1);
    check("B1: the refusal is logged", log.stream().anyMatch(l -> l.startsWith("P ") && l.contains("finished its last Activity")));
    check("B1: the task stays unusable (no revive path)", !t.isUsable());
    // Codex 2: an off-main finish() only posts doFinish; the start right after it must already see the task ending
    t = github(); root = t.stack.get(0); finish(t, root, 0);
    check("post order: before doFinish ran, the task is already not usable", calls.isEmpty() && !t.isUsable());
    check("post order: the NEW_TASK start right after finish() is not reused", startNewTask("SimplifiedLoginActivity", "com.github.android").equals("OH"));
    runMain();
    check("post order: doFinish then terminates with the flag set", calls.contains("terminateTask 7 flagSet=true") && !t.isUsable());
    // ... and when a start got into the task in between, the finish is not the last: the flag is cleared
    tasks.clear(); TaskRecord w = new TaskRecord(); w.id = 11; w.rootAffinity = "app"; w.realActivity = "Root";
    Rec w0 = new Rec("Root"); w.stack.add(w0); tasks.add(w); calls.clear();
    finish(w, w0, 0); w.stack.add(new Rec("Next")); runMain();
    // Defence only: the starters cannot put a record into the task once the early flag is set (they refuse, and the
    // main-looper pushes finish the record first), so this state is reached by a direct stack add (ds-204-r4 S3).
    check("defence, not the last after all: no terminateTask", calls.isEmpty());
    check("defence, not the last after all: the flag is cleared, the task is usable", !w.finishRequested && w.isUsable());
    // Codex 3: OH brings the finished task to the front before INITIAL -> acked, not revived
    t = github(); root = t.stack.get(0); doFinish(t, root, 0); calls.clear(); onOhForeground(t);
    check("no revival: the FOREGROUND is acked once", acks.equals(Arrays.asList("fg 2")));
    check("no revival: the ack timer is cancelled and nothing is owed", calls.contains("cancelOhAckTimer") && t.pendingOhAck == TaskRecord.OhAck.NONE);
    check("no revival: no focus request / task top for the finished record (N9)", focus.isEmpty());
    check("no revival: the finished Activity is not shown again", shown.isEmpty());
    check("no revival: the task stays not usable", !t.isUsable());
    // S7: the cold start's own FOREGROUND, owed by the driver (adopted splash root that finished): answered exactly once
    t = github(); root = t.stack.get(0); t.coldStartAck.onAdopt(true, false); doFinish(t, root, 0); onOhForeground(t);
    check("cold start owed: the driver answers it", acks.equals(Arrays.asList("fg 2")));
    check("cold start owed: the root's first-frame gate may not answer it again", !t.coldStartAck.firstFrameMaySend(root.token, root.token));
    // S7: the first-frame gate already answered the cold start, then the FOREGROUND is the superseded one
    t = github(); root = t.stack.get(0); t.coldStartAck.onAdopt(true, false); t.coldStartAck.firstFrameMaySend(root.token, root.token);
    doFinish(t, root, 0); onOhForeground(t);
    check("cold start answered by the gate: a new FOREGROUND transaction still gets its own answer", acks.equals(Arrays.asList("fg 2")));
    t = github(); root = t.stack.get(0); doFinish(t, root, 0); t.ohDead = true; onOhForeground(t);
    check("ohDead: nothing is acked", acks.isEmpty() && shown.isEmpty());
    TaskRecord v = github(); onOhForeground(v);
    check("control: a live task's FOREGROUND shows its top", shown.equals(Arrays.asList("MainActivity")));
    v = github(); sendForegroundAck(v, "control");
    check("control: a live task's ack moves focus and the task top", focus.equals(Arrays.asList("focus 119", "top 7")));
    // Codex 4: both terminate routes refused -> the OH ability stays; the flag must not keep the task out for good
    t = github(); TERMINATE_OK = false; root = t.stack.get(0); doFinish(t, root, 0);
    check("terminate refused: terminateTask was tried", calls.stream().anyMatch(c -> c.startsWith("terminateTask 7")));
    check("terminate refused: the flag is cleared and the task is usable again", !t.finishRequested && t.isUsable());
    check("terminate refused: the clearing is logged", log.stream().anyMatch(l -> l.startsWith("P ") && l.contains("finishRequested cleared")));
    // no stale resurrection: an unrelated start that would match the task's root class
    // Codex on 745b8af8, 1: a start that passed startIntoTask's guard, then the finish (branch C, terminate accepted),
    // then the push: refused at the push
    t = github(); root = t.stack.get(0);
    boolean passedGuard = !t.finishRequested && !t.ohTerminating;
    doFinish(t, root, 0);
    check("race finish-before-push: the push is refused", passedGuard && !t.pushUnlessEnding(new Rec("Login")) && t.stack.size() == 1);
    check("race finish-before-push: a fold is refused all-or-nothing", !t.pushAllUnlessEnding(Arrays.asList(new Rec("A"), new Rec("B"))) && t.stack.size() == 1);
    check("race finish-before-push: startIntoTask answers NOT_HANDLED", startIntoTask(t, new Req("Login"), "race", false) == NOT_HANDLED);
    lastHandOff = -1;
    check("race finish-before-push: the refused start goes to OH with NEW_TASK (intoTaskOrOh)",
          intoTaskOrOh(new Object(), t, new Req("Login"), 0x4, false, false, false, null, "race") == NOT_HANDLED
          && lastHandOff == (0x4 | Intent.FLAG_ACTIVITY_NEW_TASK));
    TaskRecord ok2 = github(); lastHandOff = -1;
    check("control: intoTaskOrOh into a live task pushes, no hand-off",
          intoTaskOrOh(new Object(), ok2, new Req("Login"), 0x4, false, false, false, null, "control") == 0 && lastHandOff == -1);
    // ... and the other order: the push lands first, so the finish is not the last (no flag, no terminate)
    t = github(); root = t.stack.get(0);
    check("race push-before-finish: pushed", t.pushUnlessEnding(new Rec("Login")));
    finish(t, root, 0); runMain();
    check("race push-before-finish: no flag, no terminate, the task stays usable", !t.finishRequested && calls.isEmpty() && t.isUsable());
    // Codex on bb4df90c, 1: the finish lands after sourceEnding was read (flags without NEW_TASK) but before sourceUsable
    t = github(); root = t.stack.get(0);
    int earlyFlags = 0x4;                                    // sourceEnding was false when the flags were computed
    finish(t, root, 0); runMain();                           // ... then another thread's finish() lands
    lastHandOff = -1;
    check("race at the refusal: a plain start from the now-ending source goes to OH with NEW_TASK",
          refusalHandOff(t, root, earlyFlags, new Object(), null) == NOT_HANDLED && lastHandOff == (0x4 | Intent.FLAG_ACTIVITY_NEW_TASK));
    List<Intent> raceSet = Arrays.asList(new Intent(), new Intent());
    check("race at the refusal: startActivities from the now-ending source -> every intent NEW_TASK",
          startActsRefusal(t, root, raceSet, null) == NOT_HANDLED && raceSet.stream().allMatch(i -> i.flags == Intent.FLAG_ACTIVITY_NEW_TASK));
    TaskRecord nl = github(); Rec nlRoot = nl.stack.get(0); nlRoot.state = State.DESTROYED; lastHandOff = -1;
    check("control: a refusal for another reason (no live source) keeps the flags",
          refusalHandOff(nl, null, 0x4, new Object(), null) == NOT_HANDLED && lastHandOff == 0x4);
    // Codex on bb4df90c, 2: a queued clear-top / reorder / clear-task start whose task ended meanwhile goes to OH
    t = github(); doFinish(t, t.stack.get(0), 0); ohStarts.clear(); cancelled = 0;
    Req qr = new Req("Target"); qr.launchIntent.flags = 0x04000000;
    check("queued start on an ending task: fallback hands it to OH, not dropped", fallbackStartHead(t, qr, "clear-top target gone").equals("handed"));
    check("queued start on an ending task: one OH start with NEW_TASK added to its own flags",
          ohStarts.equals(Arrays.asList(0x04000000 | Intent.FLAG_ACTIVITY_NEW_TASK)));
    check("queued start on an ending task: the request's own Intent is not changed (a copy goes to OH)", qr.launchIntent.flags == 0x04000000);
    check("queued start on an ending task: its result cancelled", cancelled == 1);
    ohStarts.clear(); cancelled = 0;
    check("queued clear-task on an ending task: handed to OH", clearTaskHead(t, new Req("Root2")).equals("handed") && ohStarts.size() == 1 && cancelled == 1);
    TaskRecord lv2 = github(); ohStarts.clear();
    check("control: a queued start on a live task runs in-process, no OH start", fallbackStartHead(lv2, new Req("T"), "x").equals("in-process") && ohStarts.isEmpty());
    // ds-204-r2 B2: finish() twice; the second terminate would be refused (the session is already going)
    t = github(); root = t.stack.get(0); doFinish(t, root, 0); TERMINATE_OK = false; doFinish(t, root, 0);
    check("double finish: one terminate only", calls.stream().filter(c -> c.startsWith("terminateTask")).count() == 1);
    check("double finish: the flag stays set, the task stays unusable", t.finishRequested && t.terminateRequested && !t.isUsable());
    check("double finish: a NEW_TASK start does not reuse the dying task", startNewTask("SimplifiedLoginActivity", "com.github.android").equals("OH"));
    check("double finish: startIntoTask pushes nothing", startIntoTask(t, new Req("X"), "after double finish", false) == NOT_HANDLED);
    // a refused first terminate clears the flag and leaves terminateRequested unset: a later finish tries again
    t = github(); root = t.stack.get(0); TERMINATE_OK = false; doFinish(t, root, 0); TERMINATE_OK = true; doFinish(t, root, 0);
    check("refused, then finish again: terminated the second time", calls.stream().filter(c -> c.startsWith("terminateTask")).count() == 2
          && t.finishRequested && t.terminateRequested);
    // ds-204-r2 S6: an early set whose doFinish is then ignored (the record left meanwhile) terminates nothing
    tasks.clear(); TaskRecord q = new TaskRecord(); q.id = 12; q.rootAffinity = "app"; q.realActivity = "Root";
    Rec q0 = new Rec("Root"); q.stack.add(q0); tasks.add(q); calls.clear();
    finish(q, q0, 0); q.stack.remove(q0); q.stack.add(new Rec("Next")); runMain();
    check("ignored finish: nothing terminated, the flag is cleared, the task is usable", calls.isEmpty() && !q.finishRequested && q.isUsable());
    // ds-204-r2 S5: AppTask.startActivity into a finishing task -> AOSP's IllegalArgumentException
    t = github(); doFinish(t, t.stack.get(0), 0);
    String thrown = null;
    try { startInTask(t, new Object()); } catch (IllegalArgumentException e) { thrown = e.getMessage(); } catch (Exception e) { thrown = "other " + e; }
    check("AppTask into a finishing task: Unable to find task ID", "Unable to find task ID 7".equals(thrown));
    TaskRecord live = github(); thrown = null;
    try { check("control: AppTask into a live task is not refused", startInTask(live, new Object()) == 0); } catch (Exception e) { thrown = "" + e; }
    check("control: no exception for a live task", thrown == null);
    // ds-204-r2 S4: startActivities from the finishing root -> OH, every intent NEW_TASK
    t = github(); root = t.stack.get(0); doFinish(t, root, 0);
    List<Intent> set = Arrays.asList(new Intent(), new Intent());
    check("startActivities from a finishing source goes to OH", startActivities(t, root, set) == NOT_HANDLED);
    check("startActivities from a finishing source: every intent NEW_TASK", set.stream().allMatch(i -> i.flags == Intent.FLAG_ACTIVITY_NEW_TASK));
    TaskRecord lv = github(); List<Intent> set2 = Arrays.asList(new Intent(), new Intent());
    check("control: startActivities from a live source is not touched", startActivities(lv, lv.stack.get(0), set2) == 0 && set2.get(0).flags == 0);
    t = github(); doFinish(t, t.stack.get(0), 0);
    check("no resurrection: findTaskWithRoot does not return the finishing task", findTaskWithRoot("MainActivity") == null);
    check("no resurrection: a root-class NEW_TASK start does not reuse it either", startNewTask("MainActivity", "other.affinity").equals("OH"));
    // a non-last finish keeps the task usable (branch A / B never set the flag)
    tasks.clear(); calls.clear(); TaskRecord u = new TaskRecord(); u.id = 9; u.rootAffinity = "app"; u.realActivity = "Root";
    Rec r0 = new Rec("Root"), r1 = new Rec("Second"); u.stack.add(r0); u.stack.add(r1); tasks.add(u);
    doFinish(u, r1, 0);
    check("non-last finish: no terminateTask", calls.isEmpty());
    check("non-last finish: the task stays usable", u.isUsable());
    check("non-last finish: a same-affinity NEW_TASK start is reused", startNewTask("Third", "app").equals("reused 9"));
    check("non-last finish: a plain start from the remaining root goes into the task", startPlain(u, r0).equals("into 9"));
    // the existing exits of isUsable() stay
    TaskRecord e = github(); e.ohTerminating = true; check("existing: ohTerminating -> not usable", !e.isUsable());
    check("existing: ohTerminating source -> OH path", startPlain(e, e.stack.get(0)).equals("OH"));
    e = github(); e.ohDead = true; check("existing: ohDead -> not usable", !e.isUsable());
    e = github(); e.dropped = true; check("existing: dropped -> not usable", !e.isUsable());
    e = github(); e.stack.get(0).state = State.DESTROYED; check("existing: nothing live -> not usable", !e.isUsable());
    System.out.println("passed=" + pass + " failed=" + fail);
    System.exit(fail == 0 ? 0 : 1);
  }
}
'''


def ending_head(body, opener):
    """the REAL block that opens with `opener`; a `return;` in it answers "handed" in the model"""
    if opener not in body:
        raise SystemExit('source changed: %r not found' % opener)
    blk = opener + block_after(body, 0, opener) + '}'
    return blk.replace('return;', 'return "handed";')


REVIVE = 'if (task.finishRequested && !task.ohTerminating) {'
NOTLAST = 'if (task.finishRequested) {'


def model_src(s):
    tr, drv, st = s['TaskRecord.java'], s['TaskLifecycleDriver.java'], s['InProcessActivityStarter.java']
    trgate = ''.join('%s {%s}\n' % (h.replace('TaskActivityRecord', 'Rec'), method_body(tr, h).replace('TaskActivityRecord', 'Rec'))
                     for h in ('synchronized boolean requestFinishIfLast(TaskActivityRecord r)',
                               'synchronized boolean pushUnlessEnding(TaskActivityRecord r)',
                               'synchronized boolean pushAllUnlessEnding(java.util.List<TaskActivityRecord> rs)'))
    fin, c = branch_c(drv)
    after_c = fin.index(COND_C) + len(COND_C) + len(c) + 1
    rest = fin[after_c:]
    notlast = (NOTLAST + block_after(rest, 0, NOTLAST) + '}') if rest.lstrip().startswith(NOTLAST) else ''
    early = '\n'.join(l for l in method_body(drv, 'void finish(final TaskRecord task, final TaskActivityRecord rec,').split('\n')
                      if 'runOnMain' not in l)
    fg = method_body(drv, 'private void onOhForeground(TaskRecord task)')
    revive = (REVIVE + block_after(fg, 0, REVIVE) + '}') if REVIVE in fg else ''
    finhead = fin[:fin.index('sendFinishResult(task, rec, resultCode, data);')]
    sit = method_body(st, 'static int startInTask(TaskRecord task, String callingPackage, Intent intent,')
    apptask = (GUARD + block_after(sit, 0, GUARD) + '}') if GUARD in sit else ''
    sai = method_body(st, 'private static int tryStartActivitiesInner(IBinder resultTo, String callingPackage,')
    sa_open = 'if (task != null && source != null && task.finishRequested) {'
    startacts = (sa_open + block_after(sai, 0, sa_open) + '}') if sa_open in sai else ''
    body = into_task_body(st)
    guard = block_after(body, 0, GUARD) if body.lstrip().startswith(GUARD) else ''
    return (MODEL.replace('/*ISUSABLE*/', method_body(tr, 'boolean isUsable()'))
            .replace('/*SOURCEUSABLE*/', method_body(st, 'private static boolean sourceUsable(TaskRecord task, TaskActivityRecord source,'))
            .replace('/*BRANCHC*/', COND_C + c + '}')
            .replace('/*NOTLAST*/', notlast)
            .replace('/*EARLY*/', early)
            .replace('/*REVIVE*/', revive)
            .replace('/*FINHEAD*/', finhead)
            .replace('/*TRGATE*/', trgate)
            .replace('/*HANDOFFEND*/', method_body(drv, 'private void handOffEndingStart(TaskRecord task, InProcessActivityStarter.StartRequest req, String why)'))
            .replace('/*FALLBACKHEAD*/', ending_head(method_body(drv, 'private void fallbackStart('), 'if (task.ohTerminating || task.finishRequested) {'))
            .replace('/*CLEARTASKHEAD*/', ending_head(method_body(drv, 'private void doClearTask('), 'if (task.ohTerminating || task.finishRequested || task.dropped) {'))
            .replace('/*REFUSAL*/', ending_head(st, 'if (source == null || !sourceUsable(sourceTask, source, resultTo)) {'))
            .replace('/*SAREFUSAL*/', ending_head(st, 'if (!sourceUsable(task, source, resultTo)) {'))
            .replace('/*INTOOH*/', method_body(st, 'private static int intoTaskOrOh('))
            .replace('/*ACKFG*/', method_body(drv, 'private void sendForegroundAck(TaskRecord task, String why)')
                     .replace('adapter.window.WindowSessionAdapter.', 'WindowSessionAdapter.'))
            .replace('/*APPTASK*/', apptask)
            .replace('/*STARTACTS*/', startacts.replace('for (Intent in : intents)', 'for (Intent in : intents)'))
            .replace('/*CLEARFR*/', method_body(drv, 'private void clearFinishRequested(TaskRecord task, String why)'))
            .replace('/*GUARD*/', (GUARD + guard + '}') if guard else '')
            .replace('/*SOURCEENDING*/', source_ending(st).replace('TaskActivityRecord resultRecord', 'Rec resultRecord')))


def run(jdk, s):
    """-> (passed, failed, lines)"""
    lines, failed, passed = [], 0, 0
    n, pf = pins(s)
    for f in pf:
        lines.append('FAIL pin: ' + f); failed += 1
    passed += n - failed
    try:
        src = model_src(s)
    except SystemExit as e:     # a source piece the model cuts out is gone or changed shape
        lines.append('FAIL source shape: %s' % e)
        return passed, failed + 1, lines
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / 'M.java').write_text(src)
        (Path(td) / 'ColdStartAck.java').write_text(re.sub(r'^package [\w.]+;', '', s['ColdStartAck.java'], flags=re.M))
        r = subprocess.run([str(jdk / 'javac'), '-d', td, str(Path(td) / 'M.java'), str(Path(td) / 'ColdStartAck.java')],
                           capture_output=True, text=True)
        if r.returncode:
            lines.append('FAIL model compile: ' + r.stderr.strip()[:400]); return passed, failed + 1, lines
        r = subprocess.run([str(jdk / 'java'), '-cp', td, 'M'], capture_output=True, text=True, timeout=60)
        out = r.stdout.strip().splitlines()
        lines += [l for l in out if l.startswith('FAIL')]
        m = re.search(r'passed=(\d+) failed=(\d+)', r.stdout)
        if not m:
            lines.append('FAIL model output: ' + r.stdout[-300:] + r.stderr[-300:]); return passed, failed + 1, lines
        passed += int(m.group(1)); failed += int(m.group(2))
    return passed, failed, lines


def mutate(s, fname, old, new):
    """one replacement, or a list of (old, new) applied in order; each old must occur exactly once"""
    t = dict(s)
    for o, n in (old if isinstance(old, list) else [(old, new)]):
        if t[fname].count(o) != 1:
            raise SystemExit('mutation text not unique in %s: %r' % (fname, o))
        t[fname] = t[fname].replace(o, n)
    return t


MUTATIONS = [
    ('branch C without the atomic finish request (the old liveCount check, no flag)', 'TaskLifecycleDriver.java',
     '        if (task.requestFinishIfLast(rec)) {\n            // C:', '        if (task.liveCount() <= 1) {\n            // C:'),
    ('requestFinishIfLast does not set the flag', 'TaskRecord.java', '        finishRequested = true;\n        return true;', '        return true;'),
    ('requestFinishIfLast ignores the live count (every finish is "the last")', 'TaskRecord.java',
     '        if (!stack.contains(r) || !r.isLive() || liveCount() > 1) return false;', '        if (!stack.contains(r) || !r.isLive()) return false;'),
    ('pushUnlessEnding ignores the flag (Codex on 745b8af8, 1)', 'TaskRecord.java',
     '        if (finishRequested || ohTerminating) return false;\n        stack.add(r);', '        stack.add(r);'),
    ('pushAllUnlessEnding ignores the flag', 'TaskRecord.java',
     '        if (finishRequested || ohTerminating) return false;\n        stack.addAll(rs);', '        stack.addAll(rs);'),
    ('startInProcess pushes unconditionally', 'TaskLifecycleDriver.java',
     '        if (!task.pushUnlessEnding(rec)) {\n            refusedPush(task, rec);\n            return false;\n        }\n        mgr().registerRecord(task, rec);\n        task.touchActiveTime();',
     '        task.push(rec);\n        mgr().registerRecord(task, rec);\n        task.touchActiveTime();'),
    ('doClearTop ignores finishRequested (Codex on 745b8af8, 2)', 'TaskLifecycleDriver.java',
     'if (task.ohTerminating || task.finishRequested || !task.contains(target) || !target.isLive()) {\n            fallbackStart(task, req, "clear-top',
     'if (task.ohTerminating || !task.contains(target) || !target.isLive()) {\n            fallbackStart(task, req, "clear-top'),
    ('isUsable ignores finishRequested', 'TaskRecord.java', '!dropped && !finishRequested && !ohTerminating', '!dropped && !ohTerminating'),
    ('sourceUsable ignores finishRequested (startActivities)', 'InProcessActivityStarter.java',
     '        if (task.finishRequested) {\n            // The source finished', '        if (false) {\n            // The source finished'),
    ('the flag set after terminateTask', 'TaskLifecycleDriver.java',
     [('        if (task.requestFinishIfLast(rec)) {\n            // C:', '        if (task.liveCount() <= 1) {\n            // C:'),
      ('                task.terminateRequested = true;\n', '                task.terminateRequested = true;\n                task.finishRequested = true;\n')], None),
    ('the flag set on every finish (branch A / B too)', 'TaskLifecycleDriver.java',
     '        TaskActivityRecord top = task.effectiveTop();\n        if (rec == top) {',
     '        task.finishRequested = true;\n        TaskActivityRecord top = task.effectiveTop();\n        if (rec == top) {'),
    ('no early set in finish() (Codex 2: the posted doFinish races the start)', 'TaskLifecycleDriver.java',
     '        task.requestFinishIfLast(rec);\n        runOnMain(() -> doFinish(task, rec, resultCode, data));',
     '        runOnMain(() -> doFinish(task, rec, resultCode, data));'),
    ('the not-last clear removed', 'TaskLifecycleDriver.java',
     '            clearFinishRequested(task, "finish of " + rec.shortName() + " is not the task\'s last after all");', ''),
    ('no clear when both terminate routes refuse (Codex 4)', 'TaskLifecycleDriver.java',
     '                clearFinishRequested(task, "both terminate routes refused, the OH ability stays");', ''),
    ('clearFinishRequested does not clear', 'TaskLifecycleDriver.java', '        task.finishRequested = false;\n', ''),
    ('a FOREGROUND revives the finished task (Codex 3)', 'TaskLifecycleDriver.java',
     '        if (task.finishRequested && !task.ohTerminating) {', '        if (false) {'),
    ('startIntoTask without its finishRequested guard (ds-204-r1 B1)', 'InProcessActivityStarter.java',
     "        if (task.finishRequested) {\n            // The task's last Activity finished and its OH ability is being terminated: a record",
     "        if (false) {\n            // The task's last Activity finished and its OH ability is being terminated: a record"),
    ('a finishing source keeps its flags (Codex 1: no NEW_TASK)', 'InProcessActivityStarter.java',
     '            flags |= Intent.FLAG_ACTIVITY_NEW_TASK;\n        }\n        // The result goes to the source only', '        }\n        // The result goes to the source only'),
    ('a finishing source keeps its result (ds-204-r1 S3)', 'InProcessActivityStarter.java', '\n                && !sourceEnding) ? source : null;', ') ? source : null;'),
    ('doClearTask ignores finishRequested', 'TaskLifecycleDriver.java',
     'if (task.ohTerminating || task.finishRequested || task.dropped) {', 'if (task.ohTerminating || task.dropped) {'),
    ('fallbackStart ignores finishRequested', 'TaskLifecycleDriver.java',
     '        if (task.ohTerminating || task.finishRequested) {\n            handOffEndingStart(task, req, why);', '        if (task.ohTerminating) {\n            handOffEndingStart(task, req, why);'),
    ('a second finish terminates again (ds-204-r2 B2)', 'TaskLifecycleDriver.java',
     '        if (task.terminateRequested || task.finishAfterPause != null\n'
     '                || PendingOhLaunchGate.isClosing(task.originalRootToken)) {',
     '        if (false) {'),
    ('terminateRequested not recorded', 'TaskLifecycleDriver.java', '                task.terminateRequested = true;\n', ''),
    ('an ignored early-set finish keeps the flag (ds-204-r2 S6)', 'TaskLifecycleDriver.java',
     '                clearFinishRequested(task, "finish of " + rec.shortName() + " ignored, nothing to terminate");', ''),
    ('the ack of a finishing task moves focus / task top (ds-204-r2 N9)', 'TaskLifecycleDriver.java',
     '        if (task.finishRequested) return;\n        adapter.window.WindowSessionAdapter.requestFocusForOhToken', '        adapter.window.WindowSessionAdapter.requestFocusForOhToken'),
    ('sendForegroundAck does not cancel the ack timer', 'TaskLifecycleDriver.java',
     '    private void sendForegroundAck(TaskRecord task, String why) {\n        cancelOhAckTimer(task);', '    private void sendForegroundAck(TaskRecord task, String why) {'),
    ('sendForegroundAck ignores the cold-start claim', 'TaskLifecycleDriver.java',
     '        if (!task.coldStartAck.driverMaySend()) {\n            AdapterLog.i(TAG, "OH FOREGROUND ack (" + why + ") skipped',
     '        if (false) {\n            AdapterLog.i(TAG, "OH FOREGROUND ack (" + why + ") skipped'),
    ('startActivities from a finishing source without NEW_TASK (ds-204-r2 S4)', 'InProcessActivityStarter.java',
     '            for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);\n            AdapterLog.i(TAG, "startActivities from',
     '            AdapterLog.i(TAG, "startActivities from'),
    ('a refused fold goes to OH without NEW_TASK', 'InProcessActivityStarter.java',
     '            for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);\n            return NOT_HANDLED;\n        }\n        return ActivityManager.START_SUCCESS;',
     '            return NOT_HANDLED;\n        }\n        return ActivityManager.START_SUCCESS;'),
    ('startInProcess adopts before refusing (ds-204-r4 N3)', 'TaskLifecycleDriver.java',
     '        if (task.finishRequested || task.ohTerminating) {\n            refusedPush(task, rec);\n            return false;\n        }\n        // T4a: a legacy-path task becomes in-process here; its root record is\n        // seeded from the OH session first (adoptTask), else it stays INITIALIZING\n        // and undrawn although it is resumed and on screen.\n        if (!task.inProcess) adoptTask(task);\n        rec.visible = true;',
     '        // T4a: a legacy-path task becomes in-process here; its root record is\n        // seeded from the OH session first (adoptTask), else it stays INITIALIZING\n        // and undrawn although it is resumed and on screen.\n        if (!task.inProcess) adoptTask(task);\n        rec.visible = true;'),
    ('startFolded adopts before refusing (ds-204-r4 N3)', 'TaskLifecycleDriver.java',
     '        if (task.finishRequested || task.ohTerminating) {\n            refusedPush(task, top);\n            return false;\n        }\n', ''),
    ('startWhenForeground adopts before refusing (ds-204-r4 N3)', 'TaskLifecycleDriver.java',
     '        if (task.finishRequested || task.ohTerminating) {\n            refusedPush(task, rec);\n            return false;\n        }\n        // T4a: a legacy-path task becomes in-process here; its root record is\n        // seeded from the OH session first (adoptTask), else it stays INITIALIZING\n        // and undrawn although it is resumed and on screen.\n        if (!task.inProcess) adoptTask(task);\n        if (!pushPending(',
     '        // T4a: a legacy-path task becomes in-process here; its root record is\n        // seeded from the OH session first (adoptTask), else it stays INITIALIZING\n        // and undrawn although it is resumed and on screen.\n        if (!task.inProcess) adoptTask(task);\n        if (!pushPending('),
    ('the refusal keeps the early flags (Codex on bb4df90c, 1)', 'InProcessActivityStarter.java',
     '            if (sourceTask != null && (sourceTask.finishRequested || sourceTask.ohTerminating)) {\n                flags |= Intent.FLAG_ACTIVITY_NEW_TASK;\n            }\n', ''),
    ('the startActivities refusal keeps the flags (Codex on bb4df90c, 1)', 'InProcessActivityStarter.java',
     '            if (task != null && (task.finishRequested || task.ohTerminating)) {\n                for (Intent in : intents) in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);\n            }\n            return NOT_HANDLED;',
     '            return NOT_HANDLED;'),
    ('a queued start on an ending task is dropped (Codex on bb4df90c, 2)', 'TaskLifecycleDriver.java',
     '        int rc = ActivityTaskManagerAdapter.startViaOh(intent, null);', '        int rc = 0;'),
    ('the handed-off start keeps its flags', 'TaskLifecycleDriver.java', '        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);\n        int rc', '        int rc'),
    ('the hand-off mutates the request\'s own Intent', 'TaskLifecycleDriver.java', '        Intent intent = new Intent(req.launchIntent);', '        Intent intent = req.launchIntent;'),
    ('doReorderToFront ignores finishRequested (ds-204-r4 N4)', 'TaskLifecycleDriver.java',
     'if (task.ohTerminating || task.finishRequested || !task.contains(target) || !target.isLive()) {\n            fallbackStart(task, req, "reorder',
     'if (task.ohTerminating || !task.contains(target) || !target.isLive()) {\n            fallbackStart(task, req, "reorder'),
    ('fallbackStart swallows a refused push (ds-204-r4 N1)', 'TaskLifecycleDriver.java',
     '        if (!pushed) cancelStartResult(task, req);\n', ''),
    ('a refused start into a task goes to OH without NEW_TASK', 'InProcessActivityStarter.java',
     '        return handOffToOh(intent, flags | Intent.FLAG_ACTIVITY_NEW_TASK);', '        return handOffToOh(intent, flags);'),
    ('A_PUSH reports success for a refused push', 'InProcessActivityStarter.java',
     'return pushed ? ActivityManager.START_SUCCESS : NOT_HANDLED;', 'return ActivityManager.START_SUCCESS;'),
    ('AppTask into a finishing task not refused (ds-204-r2 S5)', 'InProcessActivityStarter.java',
     '        if (task.finishRequested) {\n            // The task\'s last Activity finished and its OH ability is being terminated (T19-B4, review ds-204-r2',
     '        if (false) {\n            // The task\'s last Activity finished and its OH ability is being terminated (T19-B4, review ds-204-r2'),
    ('findReusableTask without its isUsable guard', 'AdapterTaskManager.java',
     '        TaskRecord candidate = null;\n        for (TaskRecord t : allTasks()) {\n            if (!t.isUsable()) continue;',
     '        TaskRecord candidate = null;\n        for (TaskRecord t : allTasks()) {'),
    ('findTaskWithRoot without its isUsable guard', 'AdapterTaskManager.java',
     '        for (TaskRecord t : allTasks()) {\n            if (!t.isUsable()) continue;\n            TaskActivityRecord root = t.liveBottom();',
     '        for (TaskRecord t : allTasks()) {\n            TaskActivityRecord root = t.liveBottom();'),
]


def anchors_only(s):
    """T194: each anchor, in the order mutate() applies a mutant's steps (a later step on the earlier steps' result)."""
    for name, fn, old, new in MUTATIONS:
        t = dict(s)
        steps = list(old) if fn is None else [(fn, o, n) for o, n in (old if isinstance(old, list) else [(old, new)])]
        for i, (f, o, n) in enumerate(steps, 1):
            if mutanchors.check(name if len(steps) == 1 else '%s, step %d' % (name, i), t[f], o):
                t[f] = t[f].replace(o, n)
    mutanchors.done(sum(len(old) if fn is None or isinstance(old, list) else 1 for name, fn, old, new in MUTATIONS))


def main():
    if '--selftest-mutations' in sys.argv and mutanchors.only():
        anchors_only(sources())
    jdk = find_jdk()
    if jdk is None:
        print('SKIP: no working JDK (set JAVA_HOME or provide an AOSP prebuilt jdk21)')
        sys.exit(3 if '--require-jdk' in sys.argv else 0)
    s = sources()
    p, f, lines = run(jdk, s)
    for l in lines:
        print(l)
    print('passed=%d failed=%d' % (p, f))
    rc = 0 if f == 0 else 1
    if '--selftest-mutations' in sys.argv and rc == 0:
        survived = 0
        for name, fn, old, new in MUTATIONS:
            mp, mf, ml = run(jdk, mutate(s, fn, old, new))
            if mf:
                beh = [l for l in ml if not l.startswith('FAIL pin')]
                if ml and not ml[0].startswith('FAIL pin'):
                    how = '  [behaviour]'
                else:
                    how = ('  [pin; also by behaviour: %s]' % beh[0][5:]) if beh else '  [pin only]'
                print('MUTATION KILLED   %s  <- %s%s' % (name, ml[0] if ml else '?', how))
            else:
                survived += 1
                print('MUTATION SURVIVED %s' % name)
        print('mutations: %d of %d survived' % (survived, len(MUTATIONS)))
        rc = 1 if survived else rc
    print('host_task_reuse_finish_test: %s' % ('PASS' if rc == 0 else 'FAIL'))
    sys.exit(rc)


if __name__ == '__main__':
    main()
