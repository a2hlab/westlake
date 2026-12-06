package com.example.activitytest;

import com.example.testlib.BaseTestActivity;

/** launchMode singleInstance (moved from HelloWorld). */
public class SingleInstanceActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        addAction("OPEN STD CHILD", new Runnable() {
            @Override
            public void run() {
                log("single-instance taskId=" + getTaskId() + " opening child");
                launch(caseIntent(StdChildActivity.class, "FROM_SINGLE_INSTANCE"), "OPEN STD CHILD");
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
