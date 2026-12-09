package com.example.activitytest;

import android.view.WindowManager;

import com.example.testlib.BaseTestActivity;

/**
 * Theme.Material.Light.Dialog Activity: a floating window with FLAG_DIM_BEHIND
 * (backgroundDimEnabled), started in-process over the hub.  The adapter places
 * its dim layer in the session's root node, right below this window
 * (OhSceneSessionClient::setDim, DimPlace ROOT) -- the path B-4 Part 1 moved
 * onto the root-child order model.  "dimState" reports what the window asked for:
 * FLAG_DIM_BEHIND comes from the theme's floating-window default
 * (backgroundDimEnabled), dimAmount from its backgroundDimAmount, 0.6 in the
 * Material themes.
 */
public class DimDialogActivity extends BaseTestActivity {
    @Override
    protected void onResume() {
        super.onResume();
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        boolean dimBehind = (lp.flags & WindowManager.LayoutParams.FLAG_DIM_BEHIND) != 0;
        ev("dimState", "dimBehind=" + (dimBehind ? 1 : 0) + " dimAmount=" + lp.dimAmount);
    }

    @Override
    protected void addButtons() {
        addAction("FINISH", new Runnable() {
            @Override
            public void run() {
                log("click FINISH -> finish()");
                finish();
            }
        });
    }
}
