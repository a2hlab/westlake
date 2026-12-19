package com.example.helloworld;

import android.app.Activity;
import android.graphics.SurfaceTexture;
import android.media.MediaCodec;
import android.media.MediaFormat;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Plain android.media.MediaCodec video decode page.
 *
 * Decodes the bundled 320x240 AVC Annex-B clip (assets/out_320_240_10s.h264)
 * into a TextureView through the platform MediaCodec — the same API a video
 * player uses.  Three drivers: the synchronous dequeue/queue loop, the
 * asynchronous MediaCodec.Callback, and the synchronous loop with a flush()
 * after 100 frames.  Everything observable is logged under [VDEC]: input NAL
 * count, output frames, first-frame latency, FORMAT_CHANGED events, frames the
 * TextureView actually received (onSurfaceTextureUpdated), and any exception
 * with its stack.  Which decoder the platform provides, and how it renders, is
 * verified from the OUTSIDE (hilog); this class only speaks android.media.
 */
public class VideoDecodeActivity extends Activity {
    private static final String TAG = "HelloWorld_VDec";
    private static final String CLIP = "out_320_240_10s.h264";
    private static final String MIME = "video/avc";
    private static final int WIDTH = 320;
    private static final int HEIGHT = 240;
    private static final long FRAME_US = 33333;
    private static final long TIMEOUT_US = 100000;

    private TextureView mTexture;
    private TextView mStatus;
    private final AtomicInteger mTextureUpdates = new AtomicInteger();
    private volatile boolean mBusy;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(24, 24, 24, 24);

        TextView title = new TextView(this);
        title.setText("MediaCodec decode -> TextureView");
        title.setTextSize(20);
        title.setGravity(Gravity.CENTER);
        layout.addView(title);

        mTexture = new TextureView(this);
        int w = getResources().getDisplayMetrics().widthPixels - 48;
        layout.addView(mTexture, new LinearLayout.LayoutParams(w, w * HEIGHT / WIDTH));
        mTexture.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
            @Override
            public void onSurfaceTextureAvailable(SurfaceTexture st, int width, int height) {
                Log.i(TAG, "[VDEC] surfaceTexture available " + width + "x" + height);
            }
            @Override
            public void onSurfaceTextureSizeChanged(SurfaceTexture st, int width, int height) { }
            @Override
            public boolean onSurfaceTextureDestroyed(SurfaceTexture st) { return true; }
            @Override
            public void onSurfaceTextureUpdated(SurfaceTexture st) {
                mTextureUpdates.incrementAndGet();
            }
        });

        addButton(layout, "Decode sync", () -> decode(false, -1));
        addButton(layout, "Decode async", () -> decode(true, -1));
        addButton(layout, "Decode sync + flush@100", () -> decode(false, 100));

        mStatus = new TextView(this);
        mStatus.setTextSize(12);
        mStatus.setText("[VDEC] ready");
        layout.addView(mStatus);

        ScrollView scroller = new ScrollView(this);
        scroller.addView(layout);
        setContentView(scroller);
    }

    private void addButton(ViewGroup parent, String text, final Runnable r) {
        Button b = new Button(this);
        b.setText(text);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (mBusy) {
                    status("[VDEC] busy");
                    return;
                }
                if (mTexture.getSurfaceTexture() == null) {
                    status("[VDEC] no SurfaceTexture yet");
                    return;
                }
                mBusy = true;
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        try {
                            r.run();
                        } finally {
                            mBusy = false;
                        }
                    }
                }, "HelloWorld-vdec").start();
            }
        });
        parent.addView(b);
    }

    private void status(final String line) {
        Log.i(TAG, line);
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                mStatus.append("\n" + line);
            }
        });
    }

    // ---- clip loading: split the Annex-B stream into NAL units ----------------
    private List<byte[]> loadNals() throws Exception {
        byte[] all;
        try (InputStream in = getAssets().open(CLIP)) {
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            all = bos.toByteArray();
        }
        List<byte[]> nals = new ArrayList<>();
        int start = -1;
        for (int i = 0; i + 3 <= all.length; i++) {
            if (all[i] == 0 && all[i + 1] == 0 && all[i + 2] == 1) {
                int scStart = (i > 0 && all[i - 1] == 0) ? i - 1 : i;
                if (start >= 0) nals.add(slice(all, start, scStart));
                start = scStart;
                i += 2;
            }
        }
        if (start >= 0) nals.add(slice(all, start, all.length));
        return nals;
    }

    private static byte[] slice(byte[] a, int from, int to) {
        byte[] out = new byte[to - from];
        System.arraycopy(a, from, out, 0, out.length);
        return out;
    }

    private static boolean isVcl(byte[] nal) {
        int off = (nal.length > 3 && nal[2] == 1) ? 3 : 4;
        int type = nal[off] & 0x1f;
        return type >= 1 && type <= 5;
    }

    private static boolean isIdr(byte[] nal) {
        int off = (nal.length > 3 && nal[2] == 1) ? 3 : 4;
        return (nal[off] & 0x1f) == 5;
    }

    // ---- drivers ----------------------------------------------------------------
    private void decode(boolean async, int flushAt) {
        mTextureUpdates.set(0);
        MediaCodec codec = null;
        final long t0 = System.currentTimeMillis();
        try {
            List<byte[]> nals = loadNals();
            int vcl = 0;
            for (byte[] n : nals) if (isVcl(n)) vcl++;
            status("[VDEC] clip: " + nals.size() + " NAL units, " + vcl + " VCL, mode=" + (async ? "async" : "sync")
                    + (flushAt > 0 ? " flush@" + flushAt : ""));

            Surface surface = new Surface(mTexture.getSurfaceTexture());
            MediaFormat fmt = MediaFormat.createVideoFormat(MIME, WIDTH, HEIGHT);
            codec = MediaCodec.createDecoderByType(MIME);
            status("[VDEC] codec: " + codec.getName());
            if (async) {
                runAsync(codec, fmt, surface, nals, t0);
            } else {
                codec.configure(fmt, surface, null, 0);
                status("[VDEC] configured; input format " + codec.getInputFormat());
                codec.start();
                runSync(codec, nals, flushAt, t0);
            }
            status("[VDEC] textureUpdated=" + mTextureUpdates.get() + " total " + (System.currentTimeMillis() - t0) + " ms");
        } catch (Throwable t) {
            Log.e(TAG, "[VDEC] failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
            status("[VDEC] FAILED: " + t.getClass().getSimpleName() + ": " + t.getMessage());
        } finally {
            if (codec != null) {
                try { codec.stop(); } catch (Throwable ignored) { }
                try { codec.release(); } catch (Throwable ignored) { }
                status("[VDEC] released");
            }
        }
    }

    private void runSync(MediaCodec codec, List<byte[]> nals, int flushAt, long t0) {
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        int in = 0, frames = 0, outFrames = 0, formatChanges = 0, tryAgain = 0;
        boolean inputDone = false, outputDone = false, flushed = false;
        long firstFrameMs = -1;
        int skipUntilIdr = 0;   // after flush: resume input at the next IDR
        while (!outputDone) {
            if (!inputDone) {
                int idx = codec.dequeueInputBuffer(TIMEOUT_US);
                if (idx >= 0) {
                    if (in >= nals.size()) {
                        codec.queueInputBuffer(idx, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                        inputDone = true;
                        status("[VDEC] input EOS after " + in + " NALs / " + frames + " frames");
                    } else {
                        byte[] nal = nals.get(in++);
                        if (skipUntilIdr > 0 && isVcl(nal) && !isIdr(nal)) {
                            codec.queueInputBuffer(idx, 0, 0, 0, 0);   // empty; keep the slot cycling
                            continue;
                        }
                        skipUntilIdr = 0;
                        ByteBuffer ib = codec.getInputBuffer(idx);
                        ib.clear();
                        ib.put(nal);
                        long pts = frames * FRAME_US;
                        codec.queueInputBuffer(idx, 0, nal.length, pts, 0);
                        if (isVcl(nal)) frames++;
                        if (flushAt > 0 && !flushed && frames == flushAt) {
                            codec.flush();
                            flushed = true;
                            skipUntilIdr = 1;
                            status("[VDEC] flush() at frame " + frames + " (outFrames so far " + outFrames + ")");
                        }
                    }
                }
            }
            int oidx = codec.dequeueOutputBuffer(info, TIMEOUT_US);
            if (oidx >= 0) {
                boolean eos = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                if (info.size > 0 || !eos) {
                    if (firstFrameMs < 0) {
                        firstFrameMs = System.currentTimeMillis() - t0;
                        status("[VDEC] first output after " + firstFrameMs + " ms, pts=" + info.presentationTimeUs
                                + " size=" + info.size + " flags=" + info.flags);
                    }
                    outFrames++;
                    if (outFrames % 50 == 0) {
                        status("[VDEC] out " + outFrames + " pts=" + info.presentationTimeUs
                                + " textureUpdated=" + mTextureUpdates.get());
                    }
                }
                codec.releaseOutputBuffer(oidx, true);
                if (eos) outputDone = true;
            } else if (oidx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                formatChanges++;
                status("[VDEC] output format changed: " + codec.getOutputFormat());
            } else if (oidx == MediaCodec.INFO_TRY_AGAIN_LATER) {
                tryAgain++;
                if (tryAgain > 100) {
                    status("[VDEC] no output for 10 s; giving up (outFrames=" + outFrames + ")");
                    break;
                }
            }
        }
        status("[VDEC] sync done: in=" + in + " frames=" + frames + " outFrames=" + outFrames
                + " formatChanges=" + formatChanges + " tryAgain=" + tryAgain);
    }

    private void runAsync(MediaCodec codec, MediaFormat fmt, Surface surface, final List<byte[]> nals, final long t0)
            throws Exception {
        final AtomicInteger in = new AtomicInteger();
        final AtomicInteger frames = new AtomicInteger();
        final AtomicInteger outFrames = new AtomicInteger();
        final AtomicInteger formatChanges = new AtomicInteger();
        final Object done = new Object();
        final boolean[] finished = {false};
        final long[] firstFrame = {-1};
        codec.setCallback(new MediaCodec.Callback() {
            @Override
            public void onInputBufferAvailable(MediaCodec c, int idx) {
                try {
                    int i = in.getAndIncrement();
                    if (i >= nals.size()) {
                        if (i == nals.size()) {
                            c.queueInputBuffer(idx, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            status("[VDEC] async input EOS after " + i + " NALs / " + frames.get() + " frames");
                        }
                        return;
                    }
                    byte[] nal = nals.get(i);
                    ByteBuffer ib = c.getInputBuffer(idx);
                    ib.clear();
                    ib.put(nal);
                    long pts = frames.get() * FRAME_US;
                    c.queueInputBuffer(idx, 0, nal.length, pts, 0);
                    if (isVcl(nal)) frames.incrementAndGet();
                } catch (Throwable t) {
                    Log.e(TAG, "[VDEC] async input failed", t);
                }
            }
            @Override
            public void onOutputBufferAvailable(MediaCodec c, int idx, MediaCodec.BufferInfo info) {
                try {
                    boolean eos = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                    if (info.size > 0 || !eos) {
                        if (firstFrame[0] < 0) {
                            firstFrame[0] = System.currentTimeMillis() - t0;
                            status("[VDEC] async first output after " + firstFrame[0] + " ms, pts=" + info.presentationTimeUs);
                        }
                        int n = outFrames.incrementAndGet();
                        if (n % 50 == 0) {
                            status("[VDEC] async out " + n + " pts=" + info.presentationTimeUs
                                    + " textureUpdated=" + mTextureUpdates.get());
                        }
                    }
                    c.releaseOutputBuffer(idx, true);
                    if (eos) {
                        synchronized (done) {
                            finished[0] = true;
                            done.notifyAll();
                        }
                    }
                } catch (Throwable t) {
                    Log.e(TAG, "[VDEC] async output failed", t);
                }
            }
            @Override
            public void onError(MediaCodec c, MediaCodec.CodecException e) {
                Log.e(TAG, "[VDEC] async onError: " + e.getDiagnosticInfo(), e);
                status("[VDEC] async onError " + e.getErrorCode());
                synchronized (done) {
                    finished[0] = true;
                    done.notifyAll();
                }
            }
            @Override
            public void onOutputFormatChanged(MediaCodec c, MediaFormat format) {
                formatChanges.incrementAndGet();
                status("[VDEC] async output format changed: " + format);
            }
        });
        codec.configure(fmt, surface, null, 0);
        status("[VDEC] configured (async)");
        codec.start();
        synchronized (done) {
            long deadline = System.currentTimeMillis() + 30000;
            while (!finished[0] && System.currentTimeMillis() < deadline) {
                done.wait(500);
            }
            if (!finished[0]) status("[VDEC] async timed out after 30 s");
        }
        status("[VDEC] async done: in=" + in.get() + " frames=" + frames.get() + " outFrames=" + outFrames.get()
                + " formatChanges=" + formatChanges.get());
    }
}
