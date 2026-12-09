/*
 * TestLog.java
 *
 * One log tag for every test APK ("ATEST"; the package tells the APKs apart)
 * and fixed line prefixes, so results are judged from hilog with one grep:
 *   CASE <id> BEGIN | PASS|FAIL|SKIP <reason>
 *   EVT  <id> <Activity>@<hash> <callback> t=.. case=.. seq=.. flags=0x.. taskId=.. root=.. extras=[..] <detail>
 *   STEP <id> <n> <description>
 *   RUN  SUMMARY pass=.. fail=.. skip=..
 * Every line is also kept in a process-wide ring buffer shown on screen.
 */
package com.example.testlib;

import android.util.Log;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

public final class TestLog {

    public static final String TAG = "ATEST";
    private static final int MAX_LINES = 120;

    private static final ArrayDeque<String> sLines = new ArrayDeque<String>();
    private static final List<Runnable> sListeners = new ArrayList<Runnable>();
    private static int sLineNo = 0;
    private static String sCase = "-";

    private TestLog() {
    }

    /** Id of the case being run ("-" when none). */
    public static String currentCase() {
        return sCase;
    }

    static void setCurrentCase(String id) {
        sCase = id == null ? "-" : id;
    }

    public static void line(String text) {
        Log.i(TAG, text);
        sLineNo++;
        sLines.addFirst(sLineNo + ": " + text);
        while (sLines.size() > MAX_LINES) {
            sLines.removeLast();
        }
        for (Runnable r : new ArrayList<Runnable>(sListeners)) {
            r.run();
        }
    }

    /** Free-form line attributed to the current case. */
    public static void info(String text) {
        line("INFO " + sCase + " " + text);
    }

    static void caseBegin(String id, String title) {
        line("CASE " + id + " BEGIN " + title);
    }

    static void caseEnd(String id, String status, String reason) {
        line("CASE " + id + " " + status + (reason == null ? "" : " " + reason));
    }

    static void step(String id, int n, String desc) {
        line("STEP " + id + " " + n + " " + desc);
    }

    static void summary(int pass, int fail, int skip) {
        line("RUN SUMMARY pass=" + pass + " fail=" + fail + " skip=" + skip);
    }

    /** Newest-first text of the ring buffer. */
    public static String text() {
        StringBuilder sb = new StringBuilder();
        Iterator<String> it = sLines.iterator();
        while (it.hasNext()) {
            sb.append(it.next());
            if (it.hasNext()) {
                sb.append('\n');
            }
        }
        return sb.toString();
    }

    public static void addListener(Runnable r) {
        sListeners.add(r);
    }

    public static void removeListener(Runnable r) {
        sListeners.remove(r);
    }
}
