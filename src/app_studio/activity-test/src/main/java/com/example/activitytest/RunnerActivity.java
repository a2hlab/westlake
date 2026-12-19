/*
 * RunnerActivity.java
 *
 * Launcher of the activity test APK (HelloWorld's MainActivity role: the
 * screen below the test hub).  Reads the "run" extra (aa start --ps run
 * <id>|all|list) and hands the request to the CaseRunner, whose prepare
 * phase starts the hub.  The activity is singleTask: a later aa start clears
 * the hub and any test screen above it and reaches this instance through
 * onNewIntent (AOSP recycleTask).  The forward-and-finish branch for a second
 * instance on top of the hub is kept as a guard; with singleTask it does not run.
 */
package com.example.activitytest;

import android.content.Intent;
import android.os.Bundle;

import com.example.testlib.BaseTestActivity;
import com.example.testlib.CaseRunner;

public class RunnerActivity extends BaseTestActivity {

    @Override
    protected void addButtons() {
        addAction("OPEN TASK TESTS", new Runnable() {
            @Override
            public void run() {
                launch(caseIntent(TaskTestActivity.class, "HUB"), "OPEN TASK TESTS");
            }
        });
        addAction("RUN ALL", new Runnable() {
            @Override
            public void run() {
                handle("all");
            }
        });
        addAction("LIST CASES", new Runnable() {
            @Override
            public void run() {
                CaseRunner.get().request("list");
            }
        });
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        handle(getIntent() == null ? null : getIntent().getStringExtra(CaseRunner.EXTRA_RUN));
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handle(intent.getStringExtra(CaseRunner.EXTRA_RUN));
    }

    private void handle(String run) {
        if (run == null) {
            return;
        }
        log("run request '" + run + "'");
        // Each case's prepare phase starts the hub when it is not alive.
        CaseRunner.get().request(run);
        if (!isTaskRoot()) {
            finish();
        }
    }
}
