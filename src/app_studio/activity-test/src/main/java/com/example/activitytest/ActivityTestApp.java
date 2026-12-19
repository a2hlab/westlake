package com.example.activitytest;

import android.app.Application;

import com.example.testlib.CaseRunner;
import com.example.testlib.TestLog;

public class ActivityTestApp extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        TestLog.info("ActivityTestApp onCreate");
        CaseRunner.get().attach(this, TaskTestActivity.class, RunnerActivity.class);
        ActivityCases.register(CaseRunner.get());
    }
}
