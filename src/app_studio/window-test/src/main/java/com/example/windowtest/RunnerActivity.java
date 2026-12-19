/*
 * RunnerActivity.java
 *
 * Window test screen (moved from HelloWorld's MainActivity):
 *   TOGGLE LANDSCAPE - setRequestedOrientation LANDSCAPE + hide the system
 *                      bars, then PORTRAIT + show them (the [ROT] probe);
 *                      onConfigurationChanged, insets, focus and a 10 s
 *                      orientation poll are recorded as events.
 *   RESIZE DIALOG    - a plain Dialog resized after its first frame with
 *                      Window.setLayout: 300x200 <-> 500x400, three rounds.
 * Also the auto-run entry: aa start ... --ps run <id>|all|list.
 */
package com.example.windowtest;

import android.app.Dialog;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.FrameLayout;
import android.widget.TextView;

import com.example.testlib.BaseTestActivity;
import com.example.testlib.CaseRunner;

public class RunnerActivity extends BaseTestActivity {

    private boolean mLandscapeRequested = false;
    private Dialog mResizeDialog;

    @Override
    protected void addButtons() {
        for (final String[] c : WindowCases.ids()) {
            addAction(c[0] + " " + c[1], new Runnable() {
                @Override
                public void run() {
                    CaseRunner.get().request(c[0]);
                }
            });
        }
        addAction("TOGGLE LANDSCAPE", new Runnable() {
            @Override
            public void run() {
                toggleLandscape();
            }
        });
        addAction("RESIZE DIALOG", new Runnable() {
            @Override
            public void run() {
                showResizeDialog();
            }
        });
        addAction("DISMISS DIALOG", new Runnable() {
            @Override
            public void run() {
                if (mResizeDialog != null) {
                    mResizeDialog.dismiss();
                    ev("dialog", "dismissed");
                    mResizeDialog = null;
                }
            }
        });
        addAction("SNAPSHOT", new Runnable() {
            @Override
            public void run() {
                ev("state", orientationState());
            }
        });
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // Insets receipt, as HelloWorld logged it; v.onApplyWindowInsets keeps
        // DecorView's own handling intact.
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().getDecorView().setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
                @Override
                public WindowInsets onApplyWindowInsets(View v, WindowInsets insets) {
                    ev("onApplyWindowInsets", "statusVisible=" + insets.isVisible(WindowInsets.Type.statusBars())
                            + " navVisible=" + insets.isVisible(WindowInsets.Type.navigationBars())
                            + " status=" + compact(insets.getInsets(WindowInsets.Type.statusBars()))
                            + " nav=" + compact(insets.getInsets(WindowInsets.Type.navigationBars()))
                            + " " + orientationState());
                    return v.onApplyWindowInsets(insets);
                }
            });
        }
        handle(getIntent() == null ? null : getIntent().getStringExtra(CaseRunner.EXTRA_RUN));
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handle(intent.getStringExtra(CaseRunner.EXTRA_RUN));
    }

    private void handle(String run) {
        if (run != null) {
            log("run request '" + run + "'");
            CaseRunner.get().request(run);
        }
    }

    private static String compact(Object insets) {
        return String.valueOf(insets).replace(" ", "");
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        ev("onConfigurationChanged", "orientation=" + newConfig.orientation
                + " dp=" + newConfig.screenWidthDp + "x" + newConfig.screenHeightDp + " " + orientationState());
    }

    /** Display rotation / resources orientation / decor size, as the app sees them now. */
    String orientationState() {
        try {
            View decor = getWindow().getDecorView();
            int rotation = Build.VERSION.SDK_INT >= 30 ? getDisplay().getRotation()
                    : getWindowManager().getDefaultDisplay().getRotation();
            return "rotation=" + rotation
                    + " resOrientation=" + getResources().getConfiguration().orientation
                    + " sysOrientation=" + Resources.getSystem().getConfiguration().orientation
                    + " decorW=" + decor.getWidth() + " decorH=" + decor.getHeight();
        } catch (Throwable t) {
            return "state-unavailable=" + t.getClass().getSimpleName();
        }
    }

    private void toggleLandscape() {
        boolean toLandscape = !mLandscapeRequested;
        mLandscapeRequested = toLandscape;
        int target = toLandscape ? ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
                                 : ActivityInfo.SCREEN_ORIENTATION_PORTRAIT;
        ev("setRequestedOrientation", "target=" + target + " " + orientationState());
        setRequestedOrientation(target);
        boolean controller = false;
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController ic = getWindow().getInsetsController();
            if (ic != null) {
                controller = true;
                int bars = WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars();
                if (toLandscape) {
                    ic.hide(bars);
                } else {
                    ic.show(bars);
                }
            }
        }
        log("requested " + (toLandscape ? "LANDSCAPE" : "PORTRAIT") + " getRequestedOrientation="
                + getRequestedOrientation() + " insetsController=" + controller);
        // 10 s poll: did Resources pick up the new configuration even without a callback?
        final Handler poll = new Handler(Looper.getMainLooper());
        for (int i = 1; i <= 10; i++) {
            final int t = i;
            poll.postDelayed(new Runnable() {
                @Override
                public void run() {
                    if (!isDestroyed()) {
                        ev("rotPoll", "t=" + t + " " + orientationState());
                    }
                }
            }, 1000L * i);
        }
    }

    /** Dialog content that reports every size it is laid out at. */
    private final class SizeFrame extends FrameLayout {
        SizeFrame(Context c) {
            super(c);
        }

        @Override
        protected void onSizeChanged(int w, int h, int oldw, int oldh) {
            super.onSizeChanged(w, h, oldw, oldh);
            ev("dialogSize", "w=" + w + " h=" + h);
        }
    }

    private void showResizeDialog() {
        final Dialog dialog = new Dialog(this);
        mResizeDialog = dialog;
        final SizeFrame box = new SizeFrame(this);
        box.setBackgroundColor(Color.rgb(30, 120, 200));
        box.setPadding(8, 8, 8, 8);
        final TextView label = new TextView(this);
        label.setTextColor(Color.WHITE);
        label.setTextSize(18f);
        label.setGravity(Gravity.CENTER);
        // A second, contrasting inner frame: if the window is clipped or scaled
        // by the compositor, its right / bottom edge is what goes.
        final FrameLayout inner = new FrameLayout(this);
        inner.setBackgroundColor(Color.rgb(220, 60, 60));
        inner.addView(label, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        box.addView(inner, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        dialog.setContentView(box);
        dialog.setCancelable(true);
        final int[][] sizes = { {300, 200}, {500, 400}, {300, 200}, {500, 400}, {300, 200}, {500, 400} };
        label.setText("300x200");
        dialog.show();
        dialog.getWindow().setLayout(sizes[0][0], sizes[0][1]);
        ev("dialog", "shown setLayout=300x200");
        final Handler h = new Handler(Looper.getMainLooper());
        for (int i = 1; i < sizes.length; i++) {
            final int w = sizes[i][0];
            final int hh = sizes[i][1];
            h.postDelayed(new Runnable() {
                @Override
                public void run() {
                    if (!dialog.isShowing()) {
                        return;
                    }
                    label.setText(w + "x" + hh);
                    dialog.getWindow().setLayout(w, hh);
                    ev("dialog", "setLayout=" + w + "x" + hh);
                }
            }, 2000L * i);
        }
    }
}
