package com.example.wifiprobe;

import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.widget.ScrollView;
import android.widget.TextView;

/**
 * Wi-Fi probe (R-ADP-074 A-1, r9 node6 gate step 7; #137 spot check, gate step 8; #146 ACCESS_NETWORK_STATE granted
 * path, gate step 8a).  Reads the public API once per
 * start and records each result; changes nothing (no setter is called), no network access, no user data.
 *
 * Every line goes to hilog / logcat (tag WifiProbe, Log.i) and to the screen, as "name = value" or
 * "name -> ExceptionClass: message"; the run ends with "DONE".  DONE only means the collection finished: it is never
 * a PASS.  The gate compares each required field with the expected value below; a field that is missing, skipped
 * (e.g. no connectionInfo lines because the service was null) or answered with an exception it does not expect
 * fails the gate.  The app holds ACCESS_WIFI_STATE and ACCESS_NETWORK_STATE, as an ordinary app that uses these
 * APIs would.  Expected on a board with Wi-Fi present but off
 * (the A-1 model, AOSP's own answers with the radio off):
 *   feature.wifi = true; service = android.net.wifi.WifiManager (non-null); isWifiEnabled = false;
 *   wifiState = 1 (WIFI_STATE_DISABLED); connectionInfo.networkId = -1; ssid = <unknown ssid>; bssid = null;
 *   macAddress = 02:00:00:00:00:00; rssi = -127; scanResults = size 0 (AOSP 17 getScanResults swallows the
 *   location SecurityException and returns null; WifiManager answers an empty list -- no exception);
 *   networkInfo(TYPE_WIFI) = state DISCONNECTED available true; networkInfo(TYPE_MOBILE) = null on a Wi-Fi-only
 *   board; activeNetwork = null or "netId <n>" -- either way no exception (R-ADP-080: the app declares
 *   ACCESS_NETWORK_STATE, so ConnectivityService's enforceAccessPermission passes; an exception on networkInfo or
 *   activeNetwork here means the in-process permission answer is wrong); Build.getSerial -> SecurityException.
 * The no-permission variant (com.example.wifiprobe.noperm) records the SecurityException side.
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
        Log.i(TAG, "start sdk=" + Build.VERSION.SDK_INT + " package=" + getPackageName());

        record("feature.wifi", () -> getPackageManager().hasSystemFeature(PackageManager.FEATURE_WIFI));
        final Object svc = getSystemService(Context.WIFI_SERVICE);
        record("service", () -> svc == null ? "null" : svc.getClass().getName());
        if (svc instanceof WifiManager) {
            final WifiManager wm = (WifiManager) svc;
            record("isWifiEnabled", wm::isWifiEnabled);
            record("wifiState", wm::getWifiState);
            final WifiInfo[] info = new WifiInfo[1];
            record("connectionInfo", () -> {
                info[0] = wm.getConnectionInfo();
                return info[0] == null ? "null" : "non-null";
            });
            if (info[0] != null) {
                record("connectionInfo.networkId", info[0]::getNetworkId);
                record("connectionInfo.ssid", info[0]::getSSID);
                record("connectionInfo.bssid", info[0]::getBSSID);
                record("connectionInfo.macAddress", info[0]::getMacAddress);
                record("connectionInfo.rssi", info[0]::getRssi);
                record("connectionInfo.supplicantState", info[0]::getSupplicantState);
            }
            record("scanResults", () -> {
                java.util.List<?> l = wm.getScanResults();
                return l == null ? "null" : "size " + l.size();
            });
        }
        final ConnectivityManager cm = getSystemService(ConnectivityManager.class);
        record("networkInfo(TYPE_WIFI)", () -> describe(cm.getNetworkInfo(ConnectivityManager.TYPE_WIFI)));
        record("networkInfo(TYPE_MOBILE)", () -> describe(cm.getNetworkInfo(ConnectivityManager.TYPE_MOBILE)));
        record("activeNetwork", () -> {
            android.net.Network n = cm.getActiveNetwork();
            return n == null ? "null" : "netId " + n;
        });
        record("Build.getSerial", Build::getSerial);
        Log.i(TAG, "DONE");
        mText.append("DONE\n");

        TextView tv = new TextView(this);
        tv.setText(mText);
        tv.setTextIsSelectable(true);
        ScrollView sv = new ScrollView(this);
        sv.addView(tv);
        setContentView(sv);
    }

    @SuppressWarnings("deprecation")
    private static String describe(NetworkInfo ni) {
        return ni == null ? "null"
                : "type " + ni.getTypeName() + " state " + ni.getDetailedState() + " available " + ni.isAvailable()
                        + " connected " + ni.isConnected();
    }
}
