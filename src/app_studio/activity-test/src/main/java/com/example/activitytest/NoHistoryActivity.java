package com.example.activitytest;

import com.example.testlib.BaseTestActivity;

/** Started with FLAG_ACTIVITY_NO_HISTORY (moved from HelloWorld). */
public class NoHistoryActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        addAction("OPEN STD CHILD", new Runnable() {
            @Override
            public void run() {
                launch(caseIntent(StdChildActivity.class, "FROM_NO_HISTORY"), "OPEN STD CHILD");
            }
        });
    }
}
