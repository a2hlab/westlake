package com.example.wifiprobe.noperm;

import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * Wi-Fi probe, no-permission variant (R-ADP-074 A-1, r9 node6 gate step 7; #146 ACCESS_NETWORK_STATE denied path,
 * gate step 8a): the same WifiManager reads as com.example.wifiprobe, and two ConnectivityManager reads, from an app
 * that holds no permission.  Lines go to hilog / logcat (tag WifiProbe, Log.i, prefixed "noperm.") and to the screen;
 * the run ends with "noperm.DONE" (collection finished, never a PASS; a missing line fails the gate).  Expected:
 *   service non-null; isWifiEnabled / wifiState / connectionInfo -> java.lang.SecurityException naming
 *   ACCESS_WIFI_STATE (AOSP WifiServiceImpl.enforceAccessPermission);
 *   networkInfo(TYPE_WIFI) / activeNetwork -> java.lang.SecurityException whose message starts with
 *   "ConnectivityService" and names android.permission.ACCESS_NETWORK_STATE (AOSP 17
 *   ConnectivityService.enforceAccessPermission :4245-4248, R-ADP-080); a value or another exception fails.
 * Changes nothing.
 */
public class MainActivity extends Activity {
    private static final String TAG = "WifiProbe";

    private final StringBuilder mText = new StringBuilder();

    private interface Probe {
        Object run() throws Exception;
    }

    private void record(String name, Probe p) {
        String line;
        try {
            line = "noperm." + name + " = " + p.run();
        } catch (Throwable t) {
            line = "noperm." + name + " -> " + t.getClass().getName() + ": " + t.getMessage();
        }
        Log.i(TAG, line);
        mText.append(line).append('\n');
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Log.i(TAG, "noperm.start sdk=" + Build.VERSION.SDK_INT + " package=" + getPackageName());

        record("feature.wifi", () -> getPackageManager().hasSystemFeature(PackageManager.FEATURE_WIFI));
        final Object svc = getSystemService(Context.WIFI_SERVICE);
        record("service", () -> svc == null ? "null" : svc.getClass().getName());
        if (svc instanceof WifiManager) {
            final WifiManager wm = (WifiManager) svc;
            record("isWifiEnabled", wm::isWifiEnabled);
            record("wifiState", wm::getWifiState);
            record("connectionInfo", () -> wm.getConnectionInfo() == null ? "null" : "non-null");
        }
        final ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        record("networkInfo(TYPE_WIFI)", () -> cm.getNetworkInfo(ConnectivityManager.TYPE_WIFI) == null ? "null" : "non-null");
        record("activeNetwork", () -> cm.getActiveNetwork() == null ? "null" : "non-null");
        Log.i(TAG, "noperm.DONE");
        mText.append("noperm.DONE\n");

        TextView tv = new TextView(this);
        tv.setText(mText);
        ScrollView sv = new ScrollView(this);
        sv.addView(tv);
        setContentView(sv);
    }
}
