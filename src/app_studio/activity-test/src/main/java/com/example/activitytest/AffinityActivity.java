package com.example.activitytest;

import com.example.testlib.BaseTestActivity;

/** Different taskAffinity (moved from HelloWorld). */
public class AffinityActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        addAction("OPEN STD CHILD", new Runnable() {
            @Override
            public void run() {
                launch(caseIntent(StdChildActivity.class, "FROM_AFFINITY"), "OPEN STD CHILD");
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
