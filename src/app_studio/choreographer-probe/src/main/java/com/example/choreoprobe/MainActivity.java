package com.example.choreoprobe;

import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.widget.TextView;

/**
 * Runs the native AChoreographer probe once per start, off the UI thread, and shows its RESULT line.
 *
 * The probe (cpp/choreo_probe.c) creates its own pthread with an ALooper -- the shape of Flutter's 1.ui thread --
 * and on it calls AChoreographer_getInstance, then postFrameCallback64 repeatedly, postVsyncCallback with the
 * frame-data getters, and postFrameCallbackDelayed64.  Everything it measures goes to logcat (tag OhChoreoProbe).
 * Before the C2 fix the first call aborts the process ("dead surfaceflinger").
 */
public class MainActivity extends Activity {
    private static final String TAG = "OhChoreoProbe";

    static {
        System.loadLibrary("choreoprobe");
    }

    private static native String nativeRun(int frames);

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        final TextView view = new TextView(this);
        view.setText("ChoreoProbe running ...");
        setContentView(view);
        new Thread(() -> {
            String result = nativeRun(120);
            Log.i(TAG, "java: " + result);
            runOnUiThread(() -> view.setText(result));
        }, "choreoprobe-java").start();
    }
}
