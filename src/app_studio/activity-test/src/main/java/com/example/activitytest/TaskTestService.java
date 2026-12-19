package com.example.activitytest;

import android.app.Service;
import android.content.Intent;
import android.os.IBinder;

import com.example.testlib.BaseTestActivity;
import com.example.testlib.TestLog;

/** A-T3-01: starts StdChildActivity from a Service context (moved from HelloWorld). */
public class TaskTestService extends Service {
    @Override
    public void onCreate() {
        super.onCreate();
        TestLog.info("TaskTestService onCreate");
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        Intent i = new Intent(this, StdChildActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        i.putExtra(BaseTestActivity.EXTRA_CASE, "FROM_SERVICE");
        i.putExtra(BaseTestActivity.EXTRA_SEQ, BaseTestActivity.nextSeq());
        TestLog.info("TaskTestService onStartCommand startId=" + startId
                + " -> startActivity StdChildActivity " + BaseTestActivity.describe(i));
        try {
            startActivity(i);
        } catch (RuntimeException e) {
            TestLog.info("TaskTestService startActivity threw " + e);
        }
        stopSelf();
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        TestLog.info("TaskTestService onDestroy");
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
