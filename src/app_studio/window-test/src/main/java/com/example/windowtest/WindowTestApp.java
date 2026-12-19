package com.example.windowtest;

import android.app.Application;

import com.example.testlib.CaseRunner;
import com.example.testlib.TestLog;

public class WindowTestApp extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        TestLog.info("WindowTestApp onCreate");
        CaseRunner.get().attach(this, RunnerActivity.class);
        WindowCases.register(CaseRunner.get());
    }
}
