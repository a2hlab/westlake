/*
 * Events.java
 *
 * Process-wide record of everything the test activities report (lifecycle
 * callbacks, results, window callbacks), plus the queries a case verifier
 * uses.  A spec names an event as "Class:callback" or "Class/case:callback",
 * where Class is the simple class name and case the "case" extra of the
 * Activity's current Intent.
 */
package com.example.testlib;

import android.os.SystemClock;

import java.util.ArrayList;
import java.util.List;

public final class Events {

    public static final class Event {
        public final long t;
        public final String cls;
        public final int hash;
        public final String cb;
        public final String caseTag;
        public final int flags;
        public final int taskId;
        public final boolean root;
        public final String detail;

        Event(String cls, int hash, String cb, String caseTag, int flags, int taskId,
                boolean root, String detail) {
            this.t = SystemClock.uptimeMillis();
            this.cls = cls;
            this.hash = hash;
            this.cb = cb;
            this.caseTag = caseTag;
            this.flags = flags;
            this.taskId = taskId;
            this.root = root;
            this.detail = detail == null ? "" : detail;
        }

        boolean matches(String spec) {
            String s = spec;
            int colon = s.lastIndexOf(':');
            String want = colon >= 0 ? s.substring(colon + 1) : null;
            String who = colon >= 0 ? s.substring(0, colon) : s;
            String c = who;
            String tag = null;
            int slash = who.indexOf('/');
            if (slash >= 0) {
                c = who.substring(0, slash);
                tag = who.substring(slash + 1);
            }
            if (!c.equals(cls)) {
                return false;
            }
            if (tag != null && !tag.equals(caseTag)) {
                return false;
            }
            return want == null || want.equals(cb);
        }

        /** Value of "key=" in the detail text, or null. */
        public String kv(String key) {
            String[] parts = detail.split(" ");
            for (String p : parts) {
                if (p.startsWith(key + "=")) {
                    return p.substring(key.length() + 1);
                }
            }
            return null;
        }

        @Override
        public String toString() {
            return cls + "/" + caseTag + ":" + cb + " " + detail;
        }
    }

    private static final List<Event> sAll = new ArrayList<Event>();
    private static final List<Runnable> sListeners = new ArrayList<Runnable>();

    private final int mFrom;

    private Events(int from) {
        mFrom = from;
    }

    static int mark() {
        return sAll.size();
    }

    static Events since(int from) {
        return new Events(from);
    }

    static void addListener(Runnable r) {
        sListeners.add(r);
    }

    /** Records one event (main thread). */
    public static void add(String cls, int hash, String cb, String caseTag, int flags, int taskId,
            boolean root, String detail) {
        sAll.add(new Event(cls, hash, cb, caseTag, flags, taskId, root, detail));
        for (Runnable r : new ArrayList<Runnable>(sListeners)) {
            r.run();
        }
    }

    public List<Event> list() {
        return new ArrayList<Event>(sAll.subList(Math.min(mFrom, sAll.size()), sAll.size()));
    }

    /** Index (within this view) of the first match at or after {@code from}, or -1. */
    public int find(int from, String spec) {
        List<Event> l = list();
        for (int i = Math.max(0, from); i < l.size(); i++) {
            if (l.get(i).matches(spec)) {
                return i;
            }
        }
        return -1;
    }

    public Event first(String spec) {
        int i = find(0, spec);
        return i < 0 ? null : list().get(i);
    }

    public Event last(String spec) {
        List<Event> l = list();
        for (int i = l.size() - 1; i >= 0; i--) {
            if (l.get(i).matches(spec)) {
                return l.get(i);
            }
        }
        return null;
    }

    public int count(String spec) {
        int n = 0;
        for (Event e : list()) {
            if (e.matches(spec)) {
                n++;
            }
        }
        return n;
    }

    public boolean has(String spec) {
        return find(0, spec) >= 0;
    }

    /** null when the specs occur in this order (as a subsequence), else the reason. */
    public String order(String... specs) {
        int at = 0;
        String prev = "start";
        for (String s : specs) {
            int i = find(at, s);
            if (i < 0) {
                return "missing " + s + " after " + prev;
            }
            at = i + 1;
            prev = s;
        }
        return null;
    }

    /** null when {@code spec} does not occur, else the reason. */
    public String none(String spec) {
        Event e = first(spec);
        return e == null ? null : "unexpected " + spec + " (" + e + ")";
    }
}
