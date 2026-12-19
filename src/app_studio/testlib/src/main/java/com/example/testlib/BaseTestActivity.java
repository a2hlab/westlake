/*
 * BaseTestActivity.java
 *
 * Base of every test screen (grew out of HelloWorld's TaskBaseActivity).
 * Pure vanilla Android.  Every framework callback is recorded in Events and
 * logged as one EVT line carrying the Intent's case / seq extras, its flags,
 * the task id, isTaskRoot and the extra keys.  Screens add their buttons with
 * addAction(label, action); the same label lets CaseRunner press the button
 * from a test step, so manual and automatic runs share one code path.
 */
package com.example.testlib;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeSet;

public abstract class BaseTestActivity extends Activity {

    public static final String EXTRA_CASE = "case";
    public static final String EXTRA_SEQ = "seq";

    private static final int BUTTON_HEIGHT_PX = 160;
    private static final int LOG_HEIGHT_PX = 260;
    private static int sSeq = 0;

    private final Map<String, Runnable> mActions = new LinkedHashMap<String, Runnable>();
    private TextView mHeader;
    private TextView mLogView;
    private LinearLayout mButtons;
    private final Runnable mLogListener = new Runnable() {
        @Override
        public void run() {
            if (mLogView != null) {
                mLogView.setText(TestLog.text());
                mLogView.scrollTo(0, 0);
            }
        }
    };

    /** Adds this screen's buttons with addAction. */
    protected abstract void addButtons();

    public static int nextSeq() {
        return ++sSeq;
    }

    /** Explicit intent to {@code cls} carrying the case / seq extras. */
    public Intent caseIntent(Class<?> cls, String caseName) {
        Intent i = new Intent(this, cls);
        i.putExtra(EXTRA_CASE, caseName);
        i.putExtra(EXTRA_SEQ, nextSeq());
        return i;
    }

    public static String describe(Intent intent) {
        if (intent == null) {
            return "case=null seq=-1 flags=0x0 extras=[]";
        }
        return "case=" + intent.getStringExtra(EXTRA_CASE)
                + " seq=" + intent.getIntExtra(EXTRA_SEQ, -1)
                + " flags=0x" + Integer.toHexString(intent.getFlags())
                + " extras=" + extraKeys(intent);
    }

    static String extraKeys(Intent intent) {
        Bundle b = intent == null ? null : intent.getExtras();
        if (b == null) {
            return "[]";
        }
        return new TreeSet<String>(b.keySet()).toString().replace(" ", "");
    }

    public String caseTag() {
        Intent i = getIntent();
        return i == null ? null : i.getStringExtra(EXTRA_CASE);
    }

    public String who() {
        return getClass().getSimpleName() + "@" + Integer.toHexString(System.identityHashCode(this));
    }

    /** Records one event of this Activity and logs its EVT line. */
    public void ev(String callback, String detail) {
        Intent i = getIntent();
        int taskId = getTaskId();
        boolean root = isTaskRoot();
        Events.add(getClass().getSimpleName(), System.identityHashCode(this), callback, caseTag(),
                i == null ? 0 : i.getFlags(), taskId, root, detail);
        TestLog.line("EVT " + TestLog.currentCase() + " " + who() + " " + callback
                + " t=" + SystemClock.uptimeMillis() + " " + describe(i)
                + " taskId=" + taskId + " root=" + root
                + (detail == null || detail.isEmpty() ? "" : " " + detail));
    }

    /** Free-form line from this screen (button clicks and their outcome). */
    public void log(String msg) {
        TestLog.info(who() + " " + msg);
    }

    protected Button addAction(String label, Runnable action) {
        mActions.put(label, action);
        Button b = new Button(this);
        b.setText(label);
        b.setTextSize(18);
        b.setAllCaps(false);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, BUTTON_HEIGHT_PX);
        lp.setMargins(0, 6, 0, 6);
        b.setLayoutParams(lp);
        final Runnable a = action;
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                a.run();
            }
        });
        mButtons.addView(b);
        return b;
    }

    /** Presses the button {@code label} (used by test steps); false if absent. */
    public boolean runAction(String label) {
        Runnable a = mActions.get(label);
        if (a == null) {
            return false;
        }
        a.run();
        return true;
    }

    /** Starts an activity and records what was asked for. */
    public void launch(Intent intent, String what) {
        log("click " + what + " -> startActivity " + intent.getComponent().getShortClassName()
                + " " + describe(intent));
        startActivity(intent);
    }

    private void refreshHeader() {
        if (mHeader != null) {
            mHeader.setText(getClass().getSimpleName() + "  case=" + caseTag()
                    + "  taskId=" + getTaskId() + " root=" + isTaskRoot());
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(24, 16, 24, 16);

        mHeader = new TextView(this);
        mHeader.setTextSize(14);
        mHeader.setSingleLine(true);
        mHeader.setTextColor(Color.BLACK);
        root.addView(mHeader);

        mLogView = new TextView(this);
        mLogView.setTextSize(10);
        mLogView.setTextColor(Color.DKGRAY);
        mLogView.setBackgroundColor(Color.rgb(235, 235, 235));
        mLogView.setPadding(8, 4, 8, 4);
        mLogView.setLayoutParams(new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LOG_HEIGHT_PX));
        root.addView(mLogView);

        mButtons = new LinearLayout(this);
        mButtons.setOrientation(LinearLayout.VERTICAL);
        ScrollView scroller = new ScrollView(this);
        scroller.addView(mButtons);
        root.addView(scroller, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        addButtons();
        setContentView(root);
        TestLog.addListener(mLogListener);
        refreshHeader();
        ev("onCreate", "saved=" + (savedInstanceState != null) + " " + titleState());
        mLogListener.run();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String previous = describe(getIntent());
        setIntent(intent);
        refreshHeader();
        ev("onNewIntent", "previous=(" + previous.replace(' ', ',') + ")");
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        ev("onActivityResult", "req=" + requestCode + " res=" + resultCode
                + " answer=" + (data == null ? "(no-data)" : data.getStringExtra("answer")));
    }

    @Override
    protected void onRestart() {
        super.onRestart();
        ev("onRestart", null);
    }

    @Override
    protected void onStart() {
        super.onStart();
        ev("onStart", null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshHeader();
        ev("onResume", titleState());
    }

    /** Window title and action bar presence (V13: empty title bar on the OH new-task path). */
    private String titleState() {
        CharSequence t = getTitle();
        return "title=" + (t == null ? "null" : "\"" + t + "\"") + " actionBar=" + (getActionBar() != null);
    }

    @Override
    protected void onPause() {
        super.onPause();
        ev("onPause", "finishing=" + isFinishing());
    }

    @Override
    protected void onStop() {
        super.onStop();
        ev("onStop", "finishing=" + isFinishing());
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        ev("onWindowFocusChanged", "hasFocus=" + hasFocus);
        if (hasFocus && !mActionBarLogged) {
            mActionBarLogged = true;
            getWindow().getDecorView().post(new Runnable() {
                @Override
                public void run() {
                    logActionBar();
                }
            });
        }
    }

    private boolean mActionBarLogged;

    /**
     * One "ABAR" line after the first frame: ActionBar title / options and
     * the framework's action bar views as laid out (V13: the ActionBar strip
     * is drawn but its title text is not).
     */
    private void logActionBar() {
        StringBuilder sb = new StringBuilder("ABAR " + TestLog.currentCase() + " " + who());
        try {
            android.app.ActionBar ab = getActionBar();
            sb.append(" actionBar=").append(ab != null);
            if (ab != null) {
                sb.append(" abTitle=\"").append(ab.getTitle()).append('"')
                        .append(" displayOptions=0x").append(Integer.toHexString(ab.getDisplayOptions()));
            }
            View decor = getWindow().getDecorView();
            View t = decor.findViewById(sysId("action_bar_title"));
            sb.append(" | titleView=").append(t == null ? "null" : t.getClass().getName());
            if (t != null) {
                sb.append(viewState(t));
                if (t instanceof TextView) {
                    TextView tv = (TextView) t;
                    android.graphics.Typeface tf = tv.getTypeface();
                    sb.append(" text=\"").append(tv.getText()).append('"')
                            .append(" color=0x").append(Integer.toHexString(tv.getCurrentTextColor()))
                            .append(" textSize=").append(tv.getTextSize())
                            .append(" typeface=").append(tf)
                            .append(tf == null ? "" : " bold=" + tf.isBold() + " style=" + tf.getStyle())
                            .append(" layoutNull=").append(tv.getLayout() == null);
                }
                Object p = t.getParent();
                sb.append(" parent=").append(p == null ? "null" : p.getClass().getName());
                if (p instanceof View) {
                    sb.append(viewState((View) p));
                }
            }
            for (String name : new String[] {"action_bar", "action_bar_container"}) {
                View v = decor.findViewById(sysId(name));
                sb.append(" | ").append(name).append('=').append(v == null ? "null" : v.getClass().getName());
                if (v != null) {
                    sb.append(viewState(v));
                }
            }
        } catch (Throwable e) {
            sb.append(" error=").append(e);
        }
        TestLog.line(sb.toString());
    }

    private static int sysId(String name) {
        return android.content.res.Resources.getSystem().getIdentifier(name, "id", "android");
    }

    private static String viewState(View v) {
        return " vis=" + v.getVisibility() + " size=" + v.getWidth() + "x" + v.getHeight()
                + " pos=" + v.getLeft() + "," + v.getTop() + " alpha=" + v.getAlpha();
    }

    @Override
    protected void onDestroy() {
        ev("onDestroy", "finishing=" + isFinishing());
        TestLog.removeListener(mLogListener);
        mLogView = null;
        super.onDestroy();
    }
}
