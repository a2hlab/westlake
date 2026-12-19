package com.example.activitytest;

import com.example.testlib.BaseTestActivity;

/** Theme.Translucent Activity: the one below stays visible (moved from HelloWorld). */
public class TranslucentActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        addAction("FINISH", new Runnable() {
            @Override
            public void run() {
                log("click FINISH -> finish()");
                finish();
            }
        });
        addAction("SET OPAQUE", new Runnable() {
            @Override
            public void run() {
                boolean changed = setTranslucent(false);
                ev("setTranslucent", "value=false returned=" + changed);
            }
        });
        addAction("SET TRANSLUCENT", new Runnable() {
            @Override
            public void run() {
                boolean changed = setTranslucent(true);
                ev("setTranslucent", "value=true returned=" + changed);
            }
        });
    }
}
