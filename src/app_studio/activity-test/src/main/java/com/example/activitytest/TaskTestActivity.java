/*
 * TaskTestActivity.java
 *
 * Task-semantics test hub (moved from HelloWorld).  Every case of
 * ActivityCases starts and ends here; the buttons run one case each through
 * the CaseRunner (manual and automatic runs share the steps).  The hub also
 * offers the raw actions the cases use on it.
 */
package com.example.activitytest;

import com.example.testlib.BaseTestActivity;
import com.example.testlib.CaseRunner;

public class TaskTestActivity extends BaseTestActivity {

    @Override
    protected void addButtons() {
        for (final String[] c : ActivityCases.ids()) {
            addAction(c[0] + " " + c[1], new Runnable() {
                @Override
                public void run() {
                    CaseRunner.get().request(c[0]);
                }
            });
        }
        addAction("FINISH", new Runnable() {
            @Override
            public void run() {
                log("click FINISH -> finish()");
                finish();
            }
        });
    }
}
