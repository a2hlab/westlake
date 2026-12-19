/*
 * WindowCases.java
 *
 * Window cases (doc/verify/test_apk_design_v3.html chapter 6): HelloWorld's
 * Toggle Landscape and Resize dialog buttons, driven by steps and judged
 * from the recorded events.
 */
package com.example.windowtest;

import com.example.testlib.CaseRunner;
import com.example.testlib.Events;

import java.util.ArrayList;
import java.util.List;

final class WindowCases {

    private static final Class<?> R = RunnerActivity.class;
    private static final String RA = "RunnerActivity";
    private static final List<String[]> sIds = new ArrayList<String[]>();

    private WindowCases() {
    }

    static List<String[]> ids() {
        return sIds;
    }

    private static CaseRunner.Act press(final String label) {
        return new CaseRunner.Act() {
            @Override
            public void run(CaseRunner r) {
                if (!r.bt(R, null).runAction(label)) {
                    throw new IllegalStateException("no button " + label);
                }
            }
        };
    }

    /** Waits for an event of callback {@code cb} whose detail has key=value, after the step began. */
    private static CaseRunner.Cond eventWith(final String cb, final String key, final String value) {
        return new CaseRunner.Cond() {
            @Override
            public boolean met(CaseRunner r) {
                for (Events.Event e : r.sinceStep().list()) {
                    if (cb.equals(e.cb) && value.equals(e.kv(key))) {
                        return true;
                    }
                }
                return false;
            }
        };
    }

    private static int num(Events.Event e, String key) {
        String v = e.kv(key);
        try {
            return v == null ? -1 : Integer.parseInt(v);
        } catch (NumberFormatException x) {
            return -1;
        }
    }

    /** Checks a "state" snapshot taken after a rotation request. */
    private static String checkState(Events.Event s, boolean landscape) {
        if (s == null) {
            return "missing state snapshot (" + (landscape ? "landscape" : "portrait") + ")";
        }
        int rot = num(s, "rotation");
        int res = num(s, "resOrientation");
        int w = num(s, "decorW");
        int h = num(s, "decorH");
        boolean rotOk = landscape ? (rot == 1 || rot == 3) : (rot == 0 || rot == 2);
        boolean resOk = res == (landscape ? 2 : 1);
        boolean sizeOk = landscape ? w > h : h > w;
        if (rotOk && resOk && sizeOk) {
            return null;
        }
        return (landscape ? "landscape" : "portrait") + " state wrong: " + s.detail;
    }

    /** Last insets event between two event indexes of the case. */
    private static Events.Event insetsBetween(List<Events.Event> l, int from, int to) {
        Events.Event found = null;
        for (int i = Math.max(0, from); i < Math.min(to, l.size()); i++) {
            if ("onApplyWindowInsets".equals(l.get(i).cb)) {
                found = l.get(i);
            }
        }
        return found;
    }

    private static CaseRunner.Case add(CaseRunner r, String id, String title, boolean inAll) {
        sIds.add(new String[] {id, title});
        return r.add(id, title, inAll);
    }

    static void register(CaseRunner r) {
        sIds.clear();

        add(r, "W-01", "TOGGLE LANDSCAPE / PORTRAIT", true)
                .act("press TOGGLE LANDSCAPE (to landscape, hide bars)", press("TOGGLE LANDSCAPE"))
                .waitFor("wait onConfigurationChanged orientation=2", CaseRunner.DEFAULT_TIMEOUT_MS,
                        eventWith("onConfigurationChanged", "orientation", "2"))
                .sleep(1500)
                .act("snapshot landscape", press("SNAPSHOT"))
                .act("press TOGGLE LANDSCAPE (to portrait, show bars)", press("TOGGLE LANDSCAPE"))
                .waitFor("wait onConfigurationChanged orientation=1", CaseRunner.DEFAULT_TIMEOUT_MS,
                        eventWith("onConfigurationChanged", "orientation", "1"))
                .sleep(1500)
                .act("snapshot portrait", press("SNAPSHOT"))
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        List<Events.Event> l = ev.list();
                        int s1 = -1;
                        int s2 = -1;
                        for (int i = 0; i < l.size(); i++) {
                            if ("state".equals(l.get(i).cb)) {
                                if (s1 < 0) {
                                    s1 = i;
                                } else {
                                    s2 = i;
                                }
                            }
                        }
                        if (ev.has(RA + ":onCreate")) {
                            return "Activity was recreated instead of reconfigured";
                        }
                        if (s1 < 0 || s2 < 0) {
                            return "missing state snapshots";
                        }
                        String a = checkState(l.get(s1), true);
                        String b = checkState(l.get(s2), false);
                        if (a != null) {
                            return a;
                        }
                        if (b != null) {
                            return b;
                        }
                        Events.Event i1 = insetsBetween(l, 0, s1 + 1);
                        Events.Event i2 = insetsBetween(l, s1 + 1, s2 + 1);
                        if (i1 == null || !"false".equals(i1.kv("statusVisible"))) {
                            return "landscape insets: " + (i1 == null ? "none" : i1.detail);
                        }
                        if (i2 == null || !"true".equals(i2.kv("statusVisible"))) {
                            return "portrait insets: " + (i2 == null ? "none" : i2.detail);
                        }
                        return null;
                    }
                });

        add(r, "W-02", "RESIZE DIALOG 300x200 <-> 500x400", true)
                .act("press RESIZE DIALOG", press("RESIZE DIALOG"))
                .waitFor("wait the sixth setLayout", 15000, new CaseRunner.Cond() {
                    @Override
                    public boolean met(CaseRunner r) {
                        return r.caseEvents().count(RA + ":dialog") >= 6;
                    }
                })
                .sleep(1500)
                .act("press DISMISS DIALOG", press("DISMISS DIALOG"))
                .waitFor("wait focus back on the Activity", CaseRunner.DEFAULT_TIMEOUT_MS,
                        eventWith("onWindowFocusChanged", "hasFocus", "true"))
                .verify(new CaseRunner.Verify() {
                    @Override
                    public String check(CaseRunner r, Events ev) {
                        // collapse repeated sizes; expect small, large, small, large, small, large
                        List<Integer> areas = new ArrayList<Integer>();
                        StringBuilder seen = new StringBuilder();
                        for (Events.Event e : ev.list()) {
                            if (!"dialogSize".equals(e.cb)) {
                                continue;
                            }
                            int a = num(e, "w") * num(e, "h");
                            seen.append(e.kv("w")).append('x').append(e.kv("h")).append(' ');
                            if (areas.isEmpty() || areas.get(areas.size() - 1) != a) {
                                areas.add(a);
                            }
                        }
                        if (areas.size() < 6) {
                            return "content sizes seen: " + seen.toString().trim();
                        }
                        for (int i = 1; i < areas.size(); i++) {
                            boolean shouldGrow = i % 2 == 1;
                            if ((areas.get(i) > areas.get(i - 1)) != shouldGrow) {
                                return "size order wrong: " + seen.toString().trim();
                            }
                        }
                        return null;
                    }
                });
    }
}
