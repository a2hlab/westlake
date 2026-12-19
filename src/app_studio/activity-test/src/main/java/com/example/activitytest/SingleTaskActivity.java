package com.example.activitytest;

import com.example.testlib.BaseTestActivity;

/** launchMode singleTask (moved from HelloWorld). */
public class SingleTaskActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        addAction("OPEN STD CHILD", new Runnable() {
            @Override
            public void run() {
                launch(caseIntent(StdChildActivity.class, "FROM_SINGLE_TASK"), "OPEN STD CHILD");
            }
        });
        addAction("FINISH", new Runnable() {
            @Override
            public void run() {
                log("click FINISH -> finish()");
                finish();
            }
        });
    }
}
