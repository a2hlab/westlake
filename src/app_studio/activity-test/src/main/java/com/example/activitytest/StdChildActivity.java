package com.example.activitytest;

import android.content.Intent;

import com.example.testlib.BaseTestActivity;

/** Standard child (moved from HelloWorld): CLEAR TOP / REORDER / nesting / singleTask relaunch. */
public class StdChildActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        // Back to the existing hub, finishing everything above it.
        addAction("CLEAR TOP TO TASKTEST", new Runnable() {
            @Override
            public void run() {
                Intent i = caseIntent(TaskTestActivity.class, "CLEAR_TOP");
                i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                launch(i, "CLEAR TOP TO TASKTEST");
            }
        });
        // Bring the existing hub to the front without finishing this child.
        addAction("BACK TO PARENT VIA REORDER", new Runnable() {
            @Override
            public void run() {
                Intent i = caseIntent(TaskTestActivity.class, "REORDER_TO_FRONT");
                i.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
                launch(i, "BACK TO PARENT VIA REORDER");
            }
        });
        addAction("OPEN STD CHILD", new Runnable() {
            @Override
            public void run() {
                launch(caseIntent(StdChildActivity.class, "NESTED_CHILD"), "OPEN STD CHILD");
            }
        });
        addAction("FINISH", new Runnable() {
            @Override
            public void run() {
                log("click FINISH -> finish()");
                finish();
            }
        });
        // Relaunch the existing singleTask instance: this child is destroyed and
        // SingleTaskActivity gets onNewIntent.
        addAction("START SINGLE TASK AGAIN", new Runnable() {
            @Override
            public void run() {
                launch(caseIntent(SingleTaskActivity.class, "SINGLE_TASK_AGAIN"),
                        "START SINGLE TASK AGAIN");
            }
        });
    }
}
