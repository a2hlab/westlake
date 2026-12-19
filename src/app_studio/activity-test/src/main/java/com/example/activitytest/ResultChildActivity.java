package com.example.activitytest;

import android.content.Intent;

import com.example.testlib.BaseTestActivity;

/** startActivityForResult target (moved from HelloWorld). */
public class ResultChildActivity extends BaseTestActivity {
    @Override
    protected void addButtons() {
        addAction("RETURN OK", new Runnable() {
            @Override
            public void run() {
                Intent data = new Intent();
                data.putExtra("answer", "ok");
                log("click RETURN OK -> setResult(RESULT_OK, answer=ok) + finish()");
                setResult(RESULT_OK, data);
                finish();
            }
        });
        addAction("RETURN CANCELED", new Runnable() {
            @Override
            public void run() {
                log("click RETURN CANCELED -> setResult(RESULT_CANCELED) + finish()");
                setResult(RESULT_CANCELED);
                finish();
            }
        });
    }
}
