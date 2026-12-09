/*
 * ActivityCases.java
 *
 * The task / Activity semantics cases (doc/verify/test_apk_design_v3.html
 * chapter 5).  Every case is one of HelloWorld's former TASK TESTS buttons,
 * driven by steps instead of taps; the verifier encodes the AOSP 17
 * behaviour the button comment used to describe.  Spec strings name events
 * as "Class:callback" or "Class/caseExtra:callback" (testlib Events).
 */
package com.example.activitytest;

import android.app.ActivityManager;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.provider.Settings;

import com.example.testlib.BaseTestActivity;
import com.example.testlib.CaseRunner;
import com.example.testlib.Events;

import java.util.ArrayList;
import java.util.List;

final class ActivityCases {

    private static final Class<?> HUB = TaskTestActivity.class;
    private static final String H = "TaskTestActivity";
    private static final int NEW_TASK = Intent.FLAG_ACTIVITY_NEW_TASK;
    private static final List<String[]> sIds = new ArrayList<String[]>();

    private ActivityCases() {
    }

    /** {id, title} of every registered case, in registration order. */
    static List<String[]> ids() {
        return sIds;
    }

    private static CaseRunner.Case add(CaseRunner r, String id, String title, boolean inAll) {
        sIds.add(new String[] {id, title});
        return r.add(id, title, inAll);
    }

    private static BaseTestActivity hub(CaseRunner r) {
        return r.bt(HUB, null);
    }

    /** Starts {@code cls} from the hub with extras case=tag and the given flags. */
    private static CaseRunner.Act launch(final Class<?> cls, final String tag, final int flags) {
        return new CaseRunner.Act() {
            @Override
            public void run(CaseRunner r) {
                BaseTestActivity h = hub(r);
                Intent i = h.caseIntent(cls, tag);
                i.addFlags(flags);
                h.launch(i, tag);
            }
        };
    }

    private static String all(String... reasons) {
        for (String s : reasons) {
            if (s != null) {
                return s;
            }
        }
        return null;
    }

    private static String sameTask(Events ev, String a, String b) {
        Events.Event ea = ev.first(a);
        Events.Event eb = ev.first(b);
        if (ea == null || eb == null) {
            return "missing " + (ea == null ? a : b);
        }
        return ea.taskId == eb.taskId ? null
                : "taskId differs: " + a + "=" + ea.taskId + " " + b + "=" + eb.taskId;
    }

    private static String otherTask(Events ev, String newSpec) {
        Events.Event n = ev.first(newSpec);
        Events.Event h = ev.first(H + ":onPause");
        if (n == null || h == null) {
            return "missing " + (n == null ? newSpec : H + ":onPause");
        }
        if (n.taskId == h.taskId) {
            return newSpec + " landed in the hub task " + h.taskId;
        }
        if (!n.root) {
            return newSpec + " is not the task root";
        }
        if ((n.flags & NEW_TASK) == 0) {
            return newSpec + " Intent flags 0x" + Integer.toHexString(n.flags) + " lack NEW_TASK";
        }
        return null;
    }

    private static String detail(Events.Event e, String spec, String expect) {
        if (e == null) {
            return "missing " + spec;
        }
        return e.detail.contains(expect) ? null : spec + " detail '" + e.detail + "' lacks '" + expect + "'";
    }

    static void register(CaseRunner r) {
        sIds.clear();

        add(r, "A-T1-01", "STD CHILD + back", true)
                .act("hub starts StdChild", launch(StdChildActivity.class, "STD_CHILD", 0))
                .back(StdChildActivity.class, "STD_CHILD")
                .waitResumed(HUB, null)
                .waitGone(StdChildActivity.class, "STD_CHILD")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(ev.order(H + ":onPause", "StdChildActivity/STD_CHILD:onCreate",
                                        "StdChildActivity/STD_CHILD:onResume", H + ":onStop",
                                        "StdChildActivity/STD_CHILD:onPause", H + ":onRestart",
                                        H + ":onResume", "StdChildActivity/STD_CHILD:onDestroy"),
                                sameTask(ev, H + ":onPause", "StdChildActivity/STD_CHILD:onCreate"));
                    }
                });

        for (final boolean ok : new boolean[] {true, false}) {
            add(r, ok ? "A-T2-01" : "A-T2-02", "FOR RESULT " + (ok ? "RETURN OK" : "RETURN CANCELED"), true)
                    .act("hub startActivityForResult(ResultChild, 42)", new CaseRunner.Act() {
                        @Override
                        public void run(CaseRunner r) {
                            BaseTestActivity h = hub(r);
                            Intent i = h.caseIntent(ResultChildActivity.class, "FOR_RESULT");
                            h.log("startActivityForResult(ResultChildActivity, 42) " + BaseTestActivity.describe(i));
                            h.startActivityForResult(i, 42);
                        }
                    })
                    .on(ResultChildActivity.class, "FOR_RESULT", ok ? "RETURN OK" : "RETURN CANCELED")
                    .waitResumed(HUB, null)
                    .waitGone(ResultChildActivity.class, "FOR_RESULT")
                    .verify(new CaseRunner.Verify() {
                        @Override
                        public String check(CaseRunner r, Events ev) {
                            String spec = H + ":onActivityResult";
                            // targetSdk 31: ActivityResultItem is delivered before onResume
                            return all(detail(ev.last(spec), spec,
                                            ok ? "req=42 res=-1 answer=ok" : "req=42 res=0 answer=(no-data)"),
                                    ev.order(spec, H + ":onResume"));
                        }
                    });
        }

        add(r, "A-T2-03", "SINGLE TOP SELF", true)
                .act("hub starts itself with SINGLE_TOP",
                        launch(HUB, "SINGLE_TOP_SELF", Intent.FLAG_ACTIVITY_SINGLE_TOP))
                .waitResumed(HUB, "SINGLE_TOP_SELF")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(ev.order(H + ":onPause", H + "/SINGLE_TOP_SELF:onNewIntent",
                                        H + "/SINGLE_TOP_SELF:onResume"),
                                ev.none(H + ":onCreate"));
                    }
                });

        add(r, "A-T2-04", "CLEAR TOP", true)
                .act("hub starts StdChild", launch(StdChildActivity.class, "STD_CHILD", 0))
                .on(StdChildActivity.class, "STD_CHILD", "OPEN STD CHILD")
                .on(StdChildActivity.class, "NESTED_CHILD", "CLEAR TOP TO TASKTEST")
                .waitResumed(HUB, "CLEAR_TOP")
                .waitGone(StdChildActivity.class, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(ev.has("StdChildActivity/STD_CHILD:onDestroy") ? null : "STD_CHILD not destroyed",
                                ev.has("StdChildActivity/NESTED_CHILD:onDestroy") ? null : "NESTED_CHILD not destroyed",
                                ev.has(H + "/CLEAR_TOP:onNewIntent") ? null : "hub got no onNewIntent",
                                ev.none(H + ":onCreate"));
                    }
                });

        add(r, "A-T2-05", "REORDER TO FRONT", true)
                .act("hub starts StdChild", launch(StdChildActivity.class, "REORDER", 0))
                .on(StdChildActivity.class, "REORDER", "BACK TO PARENT VIA REORDER")
                .waitResumed(HUB, "REORDER_TO_FRONT")
                .back(HUB, "REORDER_TO_FRONT")
                .waitResumed(StdChildActivity.class, "REORDER")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        // the child stays below the reordered hub; back finishes the hub
                        // and shows the child again
                        return all(ev.order(H + "/REORDER_TO_FRONT:onNewIntent", H + "/REORDER_TO_FRONT:onResume",
                                        "StdChildActivity/REORDER:onResume"),
                                ev.none("StdChildActivity/REORDER:onDestroy"),
                                ev.none(H + ":onCreate"));
                    }
                });

        add(r, "A-T2-06", "NO HISTORY", true)
                .act("hub starts NoHistory with NO_HISTORY",
                        launch(NoHistoryActivity.class, "NO_HISTORY", Intent.FLAG_ACTIVITY_NO_HISTORY))
                .on(NoHistoryActivity.class, "NO_HISTORY", "OPEN STD CHILD")
                .back(StdChildActivity.class, "FROM_NO_HISTORY")
                .waitResumed(HUB, null)
                .waitGone(NoHistoryActivity.class, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(ev.has("NoHistoryActivity:onDestroy") ? null : "NoHistory not destroyed",
                                ev.count("NoHistoryActivity:onResume") == 1 ? null : "NoHistory resumed again",
                                ev.order("StdChildActivity/FROM_NO_HISTORY:onPause", H + ":onResume"));
                    }
                });

        add(r, "A-T2-07", "START ACTIVITIES [A,B,C]", true)
                .act("hub startActivities [A,B,C]", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        Intent[] intents = new Intent[] {
                                h.caseIntent(StdChildActivity.class, "A"),
                                h.caseIntent(StdChildActivity.class, "B"),
                                h.caseIntent(StdChildActivity.class, "C"),
                        };
                        h.log("startActivities [A,B,C]");
                        h.startActivities(intents);
                    }
                })
                .waitResumed(StdChildActivity.class, "C")
                .act("note lower layers not created yet", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        Events ev = r.caseEvents();
                        r.put("early", ev.has("StdChildActivity/A:onCreate") || ev.has("StdChildActivity/B:onCreate"));
                    }
                })
                .back(StdChildActivity.class, "C")
                .back(StdChildActivity.class, "B")
                .back(StdChildActivity.class, "A")
                .waitResumed(HUB, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(Boolean.TRUE.equals(r.var("early")) ? "A or B created before C was left" : null,
                                ev.order("StdChildActivity/C:onCreate", "StdChildActivity/B:onCreate",
                                        "StdChildActivity/A:onCreate", H + ":onResume"),
                                sameTask(ev, H + ":onPause", "StdChildActivity/C:onCreate"),
                                sameTask(ev, H + ":onPause", "StdChildActivity/A:onCreate"));
                    }
                });

        add(r, "A-T3-01", "FROM SERVICE", true)
                .act("hub startService(TaskTestService)", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        h.log("startService(TaskTestService) returned "
                                + h.startService(new Intent(h, TaskTestService.class)));
                    }
                })
                .waitResumed(StdChildActivity.class, "FROM_SERVICE")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return sameTask(ev, H + ":onPause", "StdChildActivity/FROM_SERVICE:onCreate");
                    }
                });

        add(r, "A-T3-02", "FROM APP CTX", true)
                .act("Application context startActivity NEW_TASK", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        Intent i = h.caseIntent(StdChildActivity.class, "FROM_APP_CTX");
                        i.addFlags(NEW_TASK);
                        Context app = h.getApplicationContext();
                        h.log("getApplicationContext().startActivity " + BaseTestActivity.describe(i));
                        app.startActivity(i);
                    }
                })
                .waitResumed(StdChildActivity.class, "FROM_APP_CTX")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return sameTask(ev, H + ":onPause", "StdChildActivity/FROM_APP_CTX:onCreate");
                    }
                });

        add(r, "A-T3-03", "OTHER AFFINITY + NEW_TASK", true)
                .act("hub starts Affinity with NEW_TASK", launch(AffinityActivity.class, "OTHER_AFFINITY", NEW_TASK))
                .waitResumed(AffinityActivity.class, "OTHER_AFFINITY")
                .waitCaseEvent(H + ":onStop", CaseRunner.DEFAULT_TIMEOUT_MS)
                .on(AffinityActivity.class, "OTHER_AFFINITY", "FINISH")
                .waitResumed(HUB, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(otherTask(ev, "AffinityActivity:onCreate"),
                                ev.order(H + ":onPause", "AffinityActivity:onCreate", "AffinityActivity:onResume",
                                        H + ":onStop"));
                    }
                });

        add(r, "A-T3-04", "SINGLE TASK + again from child", true)
                .act("hub starts SingleTask", launch(SingleTaskActivity.class, "SINGLE_TASK", 0))
                .on(SingleTaskActivity.class, "SINGLE_TASK", "OPEN STD CHILD")
                .on(StdChildActivity.class, "FROM_SINGLE_TASK", "START SINGLE TASK AGAIN")
                .waitResumed(SingleTaskActivity.class, "SINGLE_TASK_AGAIN")
                .waitGone(StdChildActivity.class, "FROM_SINGLE_TASK")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        Events.Event st = ev.first("SingleTaskActivity:onCreate");
                        return all(sameTask(ev, H + ":onPause", "SingleTaskActivity:onCreate"),
                                st != null && (st.flags & NEW_TASK) != 0 ? null : "SingleTask Intent lacks NEW_TASK",
                                ev.count("SingleTaskActivity:onCreate") == 1 ? null : "SingleTask created twice",
                                ev.has("StdChildActivity/FROM_SINGLE_TASK:onDestroy") ? null : "child not destroyed",
                                ev.order("SingleTaskActivity:onRestart", "SingleTaskActivity:onStart",
                                        "SingleTaskActivity/SINGLE_TASK_AGAIN:onNewIntent",
                                        "SingleTaskActivity/SINGLE_TASK_AGAIN:onResume"));
                    }
                });

        add(r, "A-T3-05", "SINGLE INSTANCE + child", true)
                .act("hub starts SingleInstance", launch(SingleInstanceActivity.class, "SINGLE_INSTANCE", 0))
                .waitResumed(SingleInstanceActivity.class, "SINGLE_INSTANCE")
                .waitCaseEvent(H + ":onStop", CaseRunner.DEFAULT_TIMEOUT_MS)
                .on(SingleInstanceActivity.class, "SINGLE_INSTANCE", "OPEN STD CHILD")
                .waitResumed(StdChildActivity.class, "FROM_SINGLE_INSTANCE")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(otherTask(ev, "SingleInstanceActivity:onCreate"),
                                ev.order(H + ":onPause", "SingleInstanceActivity:onCreate",
                                        "SingleInstanceActivity:onResume", H + ":onStop"),
                                sameTask(ev, H + ":onPause", "StdChildActivity/FROM_SINGLE_INSTANCE:onCreate"));
                    }
                });

        add(r, "A-T3-07", "FOR RESULT + NEW_TASK", true)
                .act("hub startActivityForResult(ResultChild NEW_TASK, 43)", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        Intent i = h.caseIntent(ResultChildActivity.class, "RESULT_NEW_TASK");
                        i.addFlags(NEW_TASK);
                        h.log("startActivityForResult(ResultChildActivity, 43) " + BaseTestActivity.describe(i));
                        h.startActivityForResult(i, 43);
                    }
                })
                .waitCaseEvent(H + ":onActivityResult", CaseRunner.DEFAULT_TIMEOUT_MS)
                .waitResumed(ResultChildActivity.class, "RESULT_NEW_TASK")
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        String spec = H + ":onActivityResult";
                        return detail(ev.first(spec), spec, "req=43 res=0");
                    }
                });

        add(r, "A-T3-08", "getAppTasks", true)
                .act("hub getAppTasks", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        ActivityManager am = (ActivityManager) h.getSystemService(Context.ACTIVITY_SERVICE);
                        List<ActivityManager.AppTask> tasks = am.getAppTasks();
                        r.put("size", tasks.size());
                        for (int n = 0; n < tasks.size(); n++) {
                            ActivityManager.RecentTaskInfo ti = tasks.get(n).getTaskInfo();
                            h.ev("appTask", "n=" + n + " task=" + ti.taskId + " num=" + ti.numActivities
                                    + " base=" + flat(ti.baseActivity) + " top=" + flat(ti.topActivity));
                        }
                    }
                })
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        Object size = r.var("size");
                        if (!(size instanceof Integer) || (Integer) size < 1) {
                            return "getAppTasks size=" + size;
                        }
                        int hubTask = r.bt(HUB, null).getTaskId();
                        for (Events.Event e : ev.list()) {
                            if ("appTask".equals(e.cb) && String.valueOf(hubTask).equals(e.kv("task"))) {
                                String top = e.kv("top");
                                return top != null && top.endsWith(".TaskTestActivity") ? null
                                        : "hub task topActivity=" + top;
                            }
                        }
                        return "no AppTask with the hub taskId " + hubTask;
                    }
                });

        add(r, "A-T4-01", "TRANSLUCENT", true)
                .act("hub starts Translucent", launch(TranslucentActivity.class, "TRANSLUCENT", 0))
                .waitResumed(TranslucentActivity.class, "TRANSLUCENT")
                .sleep(1500)
                .act("note hub not stopped", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        r.put("stoppedUnderTranslucent", r.caseEvents().has(H + ":onStop"));
                    }
                })
                .on(TranslucentActivity.class, "TRANSLUCENT", "SET OPAQUE")
                .waitEvent(H + ":onStop", 3000)
                .on(TranslucentActivity.class, "TRANSLUCENT", "SET TRANSLUCENT")
                .waitEvent(H + ":onStart", 3000)
                .on(TranslucentActivity.class, "TRANSLUCENT", "FINISH")
                .waitResumed(HUB, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        return all(Boolean.TRUE.equals(r.var("stoppedUnderTranslucent"))
                                        ? "hub stopped under a translucent Activity" : null,
                                ev.order(H + ":onPause", "TranslucentActivity:onResume",
                                        "TranslucentActivity:setTranslucent", H + ":onStop",
                                        "TranslucentActivity:setTranslucent", H + ":onRestart", H + ":onStart",
                                        H + ":onResume"));
                    }
                });

        // A dialog-themed Activity dims what is behind it.  The hub stays visible
        // (started, not stopped) under the floating window -- AOSP semantics; on this
        // adapter expected to FAIL until T4a (a non-opaque top window still occludes
        // the one below), like A-T4-01.  The 5 s hold leaves time for a board-side
        // read of the dim layer (RS allInfo) after "dimState".
        add(r, "A-T4-02", "DIALOG ACTIVITY (dim behind)", true)
                .act("hub starts DimDialog", launch(DimDialogActivity.class, "DIM", 0))
                .waitResumed(DimDialogActivity.class, "DIM")
                .waitEvent("DimDialogActivity:dimState", 3000)
                .sleep(5000)
                .on(DimDialogActivity.class, "DIM", "FINISH")
                .waitResumed(HUB, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        Events.Event d = ev.last("DimDialogActivity:dimState");
                        float amount = -1f;
                        try {
                            amount = d == null ? -1f : Float.parseFloat(d.kv("dimAmount"));
                        } catch (RuntimeException e) {
                            amount = -1f;
                        }
                        return all(d != null && "1".equals(d.kv("dimBehind")) ? null
                                        : "the dialog window does not ask for dim behind",
                                amount > 0f ? null : "dimAmount " + (d == null ? null : d.kv("dimAmount")) + " is not > 0",
                                ev.none(H + ":onStop"),
                                ev.order(H + ":onPause", "DimDialogActivity:onResume", "DimDialogActivity:dimState",
                                        "DimDialogActivity:onPause", H + ":onResume"),
                                sameTask(ev, H + ":onPause", "DimDialogActivity:onCreate"));
                    }
                });

        add(r, "A-T3-06", "NEW_TASK | CLEAR_TASK", true)
                .act("hub starts StdChild with NEW_TASK|CLEAR_TASK",
                        launch(StdChildActivity.class, "CLEAR_TASK", NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK))
                .waitResumed(StdChildActivity.class, "CLEAR_TASK")
                .waitGone(HUB, null)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        Events.Event c = ev.last("StdChildActivity/CLEAR_TASK:onResume");
                        return all(ev.has(H + ":onDestroy") ? null : "hub not destroyed",
                                c != null && c.root ? null : "CLEAR_TASK child is not the task root",
                                sameTask(ev, H + ":onPause", "StdChildActivity/CLEAR_TASK:onCreate"));
                    }
                });

        // Unresolvable implicit Intent: AOSP throws ActivityNotFoundException
        // synchronously from startActivity and never pauses the caller.
        add(r, "A-S-03", "UNRESOLVABLE IMPLICIT INTENT", true)
                .act("hub startActivity(unknown action)", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        Intent i = new Intent("com.example.activitytest.action.NO_SUCH_ACTIVITY");
                        try {
                            h.startActivity(i);
                            h.ev("noTargetStart", "thrown=none");
                        } catch (ActivityNotFoundException e) {
                            h.ev("noTargetStart", "thrown=ActivityNotFoundException");
                        } catch (RuntimeException e) {
                            h.ev("noTargetStart", "thrown=" + e.getClass().getSimpleName());
                        }
                    }
                })
                .sleep(1000)
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        String spec = H + ":noTargetStart";
                        return all(detail(ev.first(spec), spec, "thrown=ActivityNotFoundException"),
                                ev.none(H + ":onPause"));
                    }
                });

        // Last of "all": the task goes to the background; the runner cannot bring it back.
        add(r, "A-T3-09", "moveTaskToBack", true)
                .act("hub moveTaskToBack(true)", new CaseRunner.Act() {
                    @Override
                    public void run(CaseRunner r) {
                        BaseTestActivity h = hub(r);
                        boolean moved = h.moveTaskToBack(true);
                        h.ev("moveTaskToBack", "returned=" + moved);
                    }
                })
                .waitCaseEvent(H + ":onStop", CaseRunner.DEFAULT_TIMEOUT_MS)
                .noCleanup()
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        String spec = H + ":moveTaskToBack";
                        return all(detail(ev.first(spec), spec, "returned=true"), ev.none(H + ":onDestroy"));
                    }
                });

        // Single runs only: Settings is another app, the runner cannot press back there.
        for (final boolean extras : new boolean[] {false, true}) {
            add(r, extras ? "A-S-02" : "A-S-01", "APP DETAILS SETTINGS" + (extras ? " + EXTRA" : ""), false)
                    .act("hub startActivity(ACTION_APPLICATION_DETAILS_SETTINGS)", new CaseRunner.Act() {
                        @Override
                        public void run(CaseRunner r) {
                            BaseTestActivity h = hub(r);
                            Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                    Uri.fromParts("package", h.getPackageName(), null));
                            if (extras) {
                                i.putExtra("test_extra", "s2");
                            }
                            try {
                                h.startActivity(i);
                                h.ev("settingsStart", "ok=true");
                            } catch (RuntimeException e) {
                                h.ev("settingsStart", "ok=false error=" + e.getClass().getSimpleName());
                            }
                        }
                    })
                    .waitCaseEvent(H + ":onStop", CaseRunner.DEFAULT_TIMEOUT_MS)
                    .noCleanup()
                    .verify(new CaseRunner.Verify() {
                        @Override
                        public String check(CaseRunner r, Events ev) {
                            String spec = H + ":settingsStart";
                            return detail(ev.first(spec), spec, "ok=true");
                        }
                    });
        }
    }

    private static String flat(ComponentName cn) {
        return cn == null ? "null" : cn.flattenToShortString();
    }
}
