package com.example.uimodeprobe;

import android.app.Activity;
import android.app.UiModeManager;
import android.content.Context;
import android.content.res.Configuration;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.widget.ScrollView;
import android.widget.TextView;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.time.LocalTime;

/**
 * Calls the public UiModeManager API once per start and records each result.
 *
 * Every line goes to logcat (tag UiModeProbe, Log.i) and to the screen, as
 * "name = value" or "name -> ExceptionClass: message".  The probe reads only
 * and triggers two permission-gated setters that an ordinary app is refused:
 *  - setNightMode(MODE_NIGHT_YES): with night mode locked and no
 *    MODIFY_DAY_NIGHT_MODE the service returns without a change, so
 *    getNightMode is read again afterwards to show nothing changed;
 *  - enableCarMode(priority 1, flags 0): a non-default priority needs
 *    ENTER_CAR_MODE_PRIORITIZED, so the service throws SecurityException.
 *    The (priority, flags) overload is hidden, so it is called by reflection;
 *    the public enableCarMode(flags) uses the default priority, skips that
 *    check and on stock Android really enters car mode, so it is not called.
 * Both go through the service's permission check.  Nothing else is changed;
 * there is no network access and no user data.
 */
public class MainActivity extends Activity {
    private static final String TAG = "UiModeProbe";

    private final StringBuilder mText = new StringBuilder();

    private interface Probe {
        Object run() throws Exception;
    }

    private void record(String name, Probe p) {
        String line;
        try {
            line = name + " = " + p.run();
        } catch (Throwable t) {
            line = name + " -> " + t.getClass().getName() + ": " + t.getMessage();
        }
        Log.i(TAG, line);
        mText.append(line).append('\n');
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Log.i(TAG, "start sdk=" + Build.VERSION.SDK_INT);

        final Configuration cfg = getResources().getConfiguration();
        record("configuration.uiMode", () -> "0x" + Integer.toHexString(cfg.uiMode)
                + " night=0x" + Integer.toHexString(cfg.uiMode & Configuration.UI_MODE_NIGHT_MASK)
                + " type=0x" + Integer.toHexString(cfg.uiMode & Configuration.UI_MODE_TYPE_MASK));

        final UiModeManager um = (UiModeManager) getSystemService(Context.UI_MODE_SERVICE);
        record("getSystemService(UI_MODE_SERVICE)", () -> um == null ? "null" : "present");
        if (um != null) {
            record("getCurrentModeType", um::getCurrentModeType);
            record("getNightMode", um::getNightMode);
            record("getCustomNightModeStart", () -> fmt(um.getCustomNightModeStart()));
            record("getCustomNightModeEnd", () -> fmt(um.getCustomNightModeEnd()));
            if (Build.VERSION.SDK_INT >= 34) {
                record("getContrast", um::getContrast);
            }
            record("setNightMode(MODE_NIGHT_YES)", () -> {
                um.setNightMode(UiModeManager.MODE_NIGHT_YES);
                return "returned";
            });
            record("getNightMode (after setNightMode)", um::getNightMode);
            record("enableCarMode(priority=1, flags=0)", () -> {
                Method m = UiModeManager.class.getMethod("enableCarMode", int.class, int.class);
                try {
                    m.invoke(um, 1, 0);
                } catch (InvocationTargetException e) {
                    Throwable cause = e.getCause();
                    if (cause instanceof Exception) throw (Exception) cause;
                    throw e;
                }
                return "returned";
            });
            record("getCurrentModeType (after enableCarMode)", um::getCurrentModeType);
        }
        Log.i(TAG, "done");

        TextView tv = new TextView(this);
        tv.setTextIsSelectable(true);
        tv.setPadding(24, 24, 24, 24);
        tv.setText(mText);
        ScrollView sv = new ScrollView(this);
        sv.addView(tv);
        setContentView(sv);
    }

    private static String fmt(LocalTime t) {
        return t == null ? "null" : t.toString();
    }
}
