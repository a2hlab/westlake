package com.example.surfaceviewprobe;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.hardware.HardwareBuffer;
import android.opengl.GLES20;
import android.opengl.GLSurfaceView;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.widget.FrameLayout;
import android.widget.TextView;

import javax.microedition.khronos.egl.EGL10;
import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.egl.EGLContext;
import javax.microedition.khronos.egl.EGLDisplay;
import javax.microedition.khronos.egl.EGLSurface;
import javax.microedition.khronos.opengles.GL10;

/**
 * B-4 probe (evidence/b4-surfaceview/SCOPE-B4.md section 7).  A full-screen GLSurfaceView clears to a colour that
 * cycles red / green / blue every 500 ms; two TextViews are drawn over it by hwui (an opaque magenta bar at the
 * top, a translucent black box in the centre).  Modes, by intent extra "mode":
 *  - below (default): the SurfaceView sits below the window (AOSP default, mSubLayer -2).  Q1: the colour must
 *    show through the hole hwui punches, with both TextViews visible over it.
 *  - ontop: setZOrderOnTop(true); the colour covers the TextViews (AOSP behaviour).
 *  - fixed: SurfaceHolder.setFixedSize(w/2, h/2); Q4: the buffer is scaled to the view, not drawn top-left.
 *  - rgb565: EGL config 5-6-5 and SurfaceHolder format RGB_565; Q2 through the window path.
 * In every mode, Q2 is also asked directly: HardwareBuffer.create 64x64 RGBA_8888 and RGB_565 with GPU usage
 * (our gralloc maps RGB_565 to OH GRAPHIC_PIXEL_FMT_RGB_565).  Everything is logged under tag SurfaceViewProbe:
 * buffer allocations, surface callbacks (format, size, validity), EGL window-surface creation, GL_RENDERER /
 * GL_VERSION, and once a second the frame count and current colour.  No network, no user data.
 */
public class MainActivity extends Activity {
    private static final String TAG = "SurfaceViewProbe";
    private static final int[] COLOURS = {Color.RED, Color.GREEN, Color.BLUE};
    private static final String[] NAMES = {"red", "green", "blue"};

    private GLSurfaceView mView;

    private static void log(String line) {
        Log.i(TAG, line);
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        String mode = getIntent().getStringExtra("mode");
        if (mode == null) mode = "below";
        log("start sdk=" + Build.VERSION.SDK_INT + " mode=" + mode);
        allocate("RGBA_8888", HardwareBuffer.RGBA_8888);
        allocate("RGB_565", HardwareBuffer.RGB_565);

        DisplayMetrics dm = getResources().getDisplayMetrics();
        FrameLayout root = new FrameLayout(this);
        mView = new GLSurfaceView(this);
        mView.setEGLContextClientVersion(2);
        if (mode.equals("rgb565")) {
            mView.setEGLConfigChooser(5, 6, 5, 0, 0, 0);
            mView.getHolder().setFormat(PixelFormat.RGB_565);
        }
        if (mode.equals("ontop")) {
            mView.setZOrderOnTop(true);
        }
        if (mode.equals("fixed")) {
            mView.getHolder().setFixedSize(dm.widthPixels / 2, dm.heightPixels / 2);
        }
        mView.setEGLWindowSurfaceFactory(new LoggingSurfaceFactory());
        mView.getHolder().addCallback(new SurfaceHolder.Callback() {
            @Override
            public void surfaceCreated(SurfaceHolder h) {
                log("surfaceCreated valid=" + h.getSurface().isValid());
            }

            @Override
            public void surfaceChanged(SurfaceHolder h, int format, int w, int hgt) {
                log("surfaceChanged format=" + format + " size=" + w + "x" + hgt);
            }

            @Override
            public void surfaceDestroyed(SurfaceHolder h) {
                log("surfaceDestroyed");
            }
        });
        mView.setRenderer(new ColourRenderer());
        root.addView(mView, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));

        TextView bar = new TextView(this);
        bar.setText("UI OVER SURFACEVIEW (" + mode + ")");
        bar.setTextColor(Color.WHITE);
        bar.setTextSize(22);
        bar.setBackgroundColor(Color.MAGENTA);
        bar.setGravity(Gravity.CENTER);
        root.addView(bar, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                dm.heightPixels / 10, Gravity.TOP));

        TextView box = new TextView(this);
        box.setText("translucent overlay");
        box.setTextColor(Color.WHITE);
        box.setTextSize(28);
        box.setBackgroundColor(0x80000000);
        box.setGravity(Gravity.CENTER);
        root.addView(box, new FrameLayout.LayoutParams(dm.widthPixels * 2 / 3, dm.heightPixels / 6,
                Gravity.CENTER));
        setContentView(root);
    }

    @Override
    protected void onResume() {
        super.onResume();
        mView.onResume();
    }

    @Override
    protected void onPause() {
        mView.onPause();
        super.onPause();
    }

    private static void allocate(String name, int format) {
        long usage = HardwareBuffer.USAGE_GPU_SAMPLED_IMAGE | HardwareBuffer.USAGE_GPU_COLOR_OUTPUT;
        try (HardwareBuffer b = HardwareBuffer.create(64, 64, format, 1, usage)) {
            log("HardwareBuffer " + name + " = ok " + b.getWidth() + "x" + b.getHeight() + " format=" + b.getFormat());
        } catch (Throwable t) {
            log("HardwareBuffer " + name + " -> " + t.getClass().getName() + ": " + t.getMessage());
        }
    }

    /** Logs the EGL window-surface outcome; a null surface makes GLSurfaceView stop instead of crashing. */
    private static final class LoggingSurfaceFactory implements GLSurfaceView.EGLWindowSurfaceFactory {
        @Override
        public EGLSurface createWindowSurface(EGL10 egl, EGLDisplay display, EGLConfig config, Object window) {
            int[] v = new int[1];
            StringBuilder cfg = new StringBuilder();
            for (int attr : new int[] {EGL10.EGL_RED_SIZE, EGL10.EGL_GREEN_SIZE, EGL10.EGL_BLUE_SIZE,
                    EGL10.EGL_ALPHA_SIZE}) {
                egl.eglGetConfigAttrib(display, config, attr, v);
                cfg.append(v[0]);
            }
            EGLSurface s = null;
            try {
                s = egl.eglCreateWindowSurface(display, config, window, null);
            } catch (Throwable t) {
                log("eglCreateWindowSurface -> " + t.getClass().getName() + ": " + t.getMessage());
            }
            log("eglCreateWindowSurface config=" + cfg + " -> "
                    + (s == null || s == EGL10.EGL_NO_SURFACE ? "FAILED egl=0x" + Integer.toHexString(egl.eglGetError()) : "ok"));
            return s == EGL10.EGL_NO_SURFACE ? null : s;
        }

        @Override
        public void destroySurface(EGL10 egl, EGLDisplay display, EGLSurface surface) {
            egl.eglDestroySurface(display, surface);
        }
    }

    private static final class ColourRenderer implements GLSurfaceView.Renderer {
        private int mFrames;
        private long mLastLog;

        @Override
        public void onSurfaceCreated(GL10 gl, EGLConfig config) {
            log("GL_RENDERER=" + GLES20.glGetString(GLES20.GL_RENDERER) + " GL_VERSION="
                    + GLES20.glGetString(GLES20.GL_VERSION));
        }

        @Override
        public void onSurfaceChanged(GL10 gl, int w, int h) {
            GLES20.glViewport(0, 0, w, h);
            log("onSurfaceChanged " + w + "x" + h);
        }

        @Override
        public void onDrawFrame(GL10 gl) {
            long now = SystemClock.elapsedRealtime();
            int i = (int) ((now / 500) % COLOURS.length);
            int c = COLOURS[i];
            GLES20.glClearColor(Color.red(c) / 255f, Color.green(c) / 255f, Color.blue(c) / 255f, 1f);
            GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
            mFrames++;
            if (now - mLastLog >= 1000) {
                log("frames=" + mFrames + " colour=" + NAMES[i]);
                mLastLog = now;
            }
        }
    }
}
