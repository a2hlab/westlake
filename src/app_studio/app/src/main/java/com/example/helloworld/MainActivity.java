/*
 * MainActivity.java
 *
 * Hello World main screen — pure vanilla Android code.
 *
 * No imports of any adapter.* class, no calls to OHEnvironment / *Adapter.
 * The same APK runs unchanged on a stock Android device and on an OH device
 * with the adapter installed. Verification that the adapter is active is done
 * externally via `hdc shell logcat | grep OH_AMAdapter` etc., NOT inside the
 * app code.
 *
 * This file demonstrates 4 standard Android subsystems whose calls will be
 * transparently routed to OH services by the adaptation layer:
 *   1. View / Button rendering         — libhwui + Skia
 *   2. Touch input event delivery       — InputChannel bridging
 *   3. startActivity() / Intent         — ActivityManager → OH AbilityManager
 *   4. bindService() / ServiceConnection — ActivityManager → OH AbilityManager
 *   5. Activity lifecycle (onCreate/onResume/onPause/onStop/onDestroy)
 */
package com.example.helloworld;

import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.ActivityInfo;
import android.content.res.Configuration;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.provider.MediaStore;
import android.content.ServiceConnection;
import android.graphics.Color;
import android.graphics.ImageFormat;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.TotalCaptureResult;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.graphics.SurfaceTexture;
import android.view.Surface;
import android.view.TextureView;
import java.util.Collections;
import android.util.Size;
import android.app.Dialog;
import android.os.Handler;
import android.os.Looper;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTimestamp;
import android.media.AudioTrack;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.os.Bundle;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

public class MainActivity extends Activity {

    private static final String TAG = "HelloWorld_Main";

    private TextView mStatusText;
    private TextView mHelloText;
    private int mColorIndex = 0;
    private boolean mServiceBound = false;
    private PowerManager.WakeLock mWakeLock;
    private AudioFocusRequest mFocusRequest;
    private TextureView mPreviewView;
    private CameraDevice mPreviewDevice;
    private CameraCaptureSession mPreviewSession;
    private boolean mPreviewOpen;
    private Surface mPreviewSurface;
    private volatile boolean mTonePlaying;

    private static final int[] COLORS = {
        Color.BLACK,
        Color.RED,
        Color.BLUE,
        Color.GREEN,
        Color.MAGENTA,
        Color.rgb(255, 128, 0),  // Orange
        Color.CYAN,
        Color.rgb(128, 0, 255),  // Purple
    };

    private final ServiceConnection mServiceConnection = new ServiceConnection() {
        @Override
        public void onServiceConnected(ComponentName name, IBinder service) {
            Log.i(TAG, "ServiceConnection.onServiceConnected: " + name);
            mServiceBound = true;
            appendStatus("[BIND] Service connected: " + name.getShortClassName());
        }
        @Override
        public void onServiceDisconnected(ComponentName name) {
            Log.i(TAG, "ServiceConnection.onServiceDisconnected: " + name);
            mServiceBound = false;
            appendStatus("[BIND] Service disconnected: " + name.getShortClassName());
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Log.i(TAG, "=== MainActivity.onCreate() ===");

        // Build simple UI
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(48, 48, 48, 48);

        // Title
        TextView title = new TextView(this);
        title.setText("Hello World");
        title.setTextSize(24);
        title.setPadding(0, 0, 0, 24);
        layout.addView(title);

        // Hello World text — large, centered, color-changeable
        mHelloText = new TextView(this);
        mHelloText.setText("Hello World!");
        mHelloText.setTextSize(36);
        mHelloText.setTextColor(Color.BLACK);
        mHelloText.setGravity(Gravity.CENTER);
        mHelloText.setPadding(0, 32, 0, 32);
        layout.addView(mHelloText);

        // Button: Change color (verifies input event delivery + view re-draw)
        Button btnChangeColor = new Button(this);
        btnChangeColor.setText("Change Color");
        btnChangeColor.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                mColorIndex = (mColorIndex + 1) % COLORS.length;
                int newColor = COLORS[mColorIndex];
                mHelloText.setTextColor(newColor);
                String colorName = colorToName(newColor);
                Log.i(TAG, "Color changed to: " + colorName);
                appendStatus("[CLICK] Color -> " + colorName);
            }
        });
        layout.addView(btnChangeColor);

        // Task-semantics tests moved to the activity-test APK and the
        // orientation / resize-dialog probes to the window-test APK
        // (doc/verify/test_apk_design_v3.html).

        // Status display
        mStatusText = new TextView(this);
        mStatusText.setText("Lifecycle log:");
        mStatusText.setTextSize(14);
        mStatusText.setPadding(0, 32, 0, 32);
        layout.addView(mStatusText);

        // Button 1: startActivity (verifies Activity lifecycle / Intent routing)
        Button btnStartActivity = new Button(this);
        btnStartActivity.setText("Start SecondActivity");
        btnStartActivity.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Log.i(TAG, "Button clicked: startActivity(SecondActivity)");
                Intent intent = new Intent(MainActivity.this, SecondActivity.class);
                intent.putExtra("greeting", "Hello from MainActivity");
                intent.putExtra("timestamp", System.currentTimeMillis());
                startActivity(intent);
                appendStatus("[INTENT] startActivity(SecondActivity)");
            }
        });
        layout.addView(btnStartActivity);

        // Button 2: bindService (verifies Service / IBinder routing)
        Button btnBindService = new Button(this);
        btnBindService.setText("Bind HelloService");
        btnBindService.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                Log.i(TAG, "Button clicked: bindService(HelloService)");
                Intent serviceIntent = new Intent(MainActivity.this, HelloService.class);
                boolean ok = bindService(serviceIntent, mServiceConnection, Context.BIND_AUTO_CREATE);
                appendStatus("[BIND] bindService -> " + (ok ? "ok" : "failed"));
            }
        });
        layout.addView(btnBindService);

        // Button 3: unbindService
        Button btnUnbind = new Button(this);
        btnUnbind.setText("Unbind HelloService");
        btnUnbind.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (mServiceBound) {
                    Log.i(TAG, "Button clicked: unbindService");
                    unbindService(mServiceConnection);
                    mServiceBound = false;
                    appendStatus("[BIND] unbindService");
                } else {
                    appendStatus("[BIND] no active connection");
                }
            }
        });
        layout.addView(btnUnbind);

        // Button 4: bluetooth class check.  Plain android.bluetooth.* usage --
        // the point is to make the framework load BluetoothAdapter and run its
        // code, which is what a device without the bluetooth framework classes
        // cannot do.  checkBluetoothAddress is static and needs no permission,
        // so a failure here means "class missing", never "permission denied".
        Button btnBt = new Button(this);
        btnBt.setText("Bluetooth check");
        btnBt.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    BluetoothManager bm =
                            (BluetoothManager) getSystemService(Context.BLUETOOTH_SERVICE);
                    BluetoothAdapter ba = (bm != null)
                            ? bm.getAdapter() : BluetoothAdapter.getDefaultAdapter();
                    boolean addrOk =
                            BluetoothAdapter.checkBluetoothAddress("00:11:22:33:44:55");
                    Log.i(TAG, "[BT] manager=" + bm + " adapter=" + ba
                            + " checkAddr=" + addrOk);
                    appendStatus("[BT] adapter="
                            + (ba == null ? "null" : ba.getClass().getName())
                            + " checkAddr=" + addrOk);
                } catch (Throwable t) {
                    // A missing class shows up here; print the type so the log
                    // says what actually failed instead of just "error".
                    Log.e(TAG, "[BT] failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                    appendStatus("[BT] failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnBt);

        // Button 5 / 6: wake lock probe.  Plain android.os.PowerManager usage --
        // the adapter route ("power" -> adapter.power.PowerManagerAdapter) is
        // verified from the OUTSIDE: OH's running lock list must show this lock
        // between Acquire and Release.  No timeout is passed on purpose: an
        // auto-expiring lock would be gone before the OH side can be inspected.
        Button btnAcquire = new Button(this);
        btnAcquire.setText("Acquire WakeLock");
        btnAcquire.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
                    if (pm == null) {
                        Log.e(TAG, "[PWR] getSystemService(POWER_SERVICE) returned null");
                        appendStatus("[PWR] PowerManager null");
                        return;
                    }
                    if (mWakeLock == null) {
                        mWakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
                                                   "HelloWorld:PowerProbe");
                    }
                    if (!mWakeLock.isHeld()) {
                        mWakeLock.acquire();
                    }
                    Log.i(TAG, "[PWR] acquire held=" + mWakeLock.isHeld()
                            + " isInteractive=" + pm.isInteractive()
                            + " isPowerSaveMode=" + pm.isPowerSaveMode()
                            + " isDeviceIdleMode=" + pm.isDeviceIdleMode()
                            + " partialSupported="
                            + pm.isWakeLockLevelSupported(PowerManager.PARTIAL_WAKE_LOCK));
                    appendStatus("[PWR] acquired held=" + mWakeLock.isHeld()
                            + " interactive=" + pm.isInteractive());
                } catch (Throwable t) {
                    Log.e(TAG, "[PWR] acquire failed: " + t.getClass().getName()
                            + ": " + t.getMessage(), t);
                    appendStatus("[PWR] acquire failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnAcquire);

        Button btnRelease = new Button(this);
        btnRelease.setText("Release WakeLock");
        btnRelease.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    if (mWakeLock == null || !mWakeLock.isHeld()) {
                        Log.i(TAG, "[PWR] release skipped (not held)");
                        appendStatus("[PWR] release skipped (not held)");
                        return;
                    }
                    mWakeLock.release();
                    Log.i(TAG, "[PWR] release ok held=" + mWakeLock.isHeld());
                    appendStatus("[PWR] released held=" + mWakeLock.isHeld());
                } catch (Throwable t) {
                    Log.e(TAG, "[PWR] release failed: " + t.getClass().getName()
                            + ": " + t.getMessage(), t);
                    appendStatus("[PWR] release failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnRelease);

        // Implicit Intent buttons: plain startActivity with a MediaStore action
        // (should open the platform camera) and with an action nothing on the
        // device declares (Android contract: ActivityNotFoundException, which
        // apps turn into their "no app found" toast).  Whether the camera is
        // reported at all comes from PackageManager.hasSystemFeature.
        Button btnCamera = new Button(this);
        btnCamera.setText("Open Camera (STILL_IMAGE_CAMERA)");
        btnCamera.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                PackageManager pm = getPackageManager();
                boolean any = pm.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY);
                boolean back = pm.hasSystemFeature(PackageManager.FEATURE_CAMERA);
                Log.i(TAG, "[FEAT] camera.any=" + any + " camera=" + back);
                appendStatus("[FEAT] camera.any=" + any + " camera=" + back);
                try {
                    startActivity(new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA));
                    Log.i(TAG, "[IMPLICIT] STILL_IMAGE_CAMERA started");
                    appendStatus("[IMPLICIT] STILL_IMAGE_CAMERA started");
                } catch (ActivityNotFoundException e) {
                    Log.w(TAG, "[IMPLICIT] STILL_IMAGE_CAMERA -> ActivityNotFoundException: " + e.getMessage());
                    appendStatus("[IMPLICIT] camera: ActivityNotFoundException");
                } catch (Throwable t) {
                    Log.e(TAG, "[IMPLICIT] STILL_IMAGE_CAMERA failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                    appendStatus("[IMPLICIT] camera failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnCamera);

        // camera2 enumeration + characteristics (camera_adapter_design C-1).
        // Pure android.hardware.camera2 use: the adapter is exercised through
        // CameraManager, never referenced here.  Prints what a real camera app
        // reads before it opens anything: the id list, facing, sensor
        // orientation, hardware level and the output sizes of the stream map.
        Button btnCamInfo = new Button(this);
        btnCamInfo.setText("Camera info (camera2 enumerate)");
        btnCamInfo.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                // Feature answers first: a real camera app decides what to
                // offer from these before it touches CameraManager.
                PackageManager pmf = getPackageManager();
                String[] feats = {
                        PackageManager.FEATURE_CAMERA_ANY,
                        PackageManager.FEATURE_CAMERA,
                        PackageManager.FEATURE_CAMERA_FRONT,
                        PackageManager.FEATURE_CAMERA_EXTERNAL,
                        PackageManager.FEATURE_CAMERA_AUTOFOCUS,
                        PackageManager.FEATURE_CAMERA_FLASH,
                };
                StringBuilder fb = new StringBuilder("[CAM2] features:");
                for (String f : feats) {
                    fb.append(' ').append(f.substring("android.hardware.".length()))
                      .append('=').append(pmf.hasSystemFeature(f));
                }
                Log.i(TAG, fb.toString());
                appendStatus(fb.toString());

                CameraManager cm = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
                if (cm == null) {
                    Log.w(TAG, "[CAM2] getSystemService(CAMERA_SERVICE) == null");
                    appendStatus("[CAM2] CameraManager null");
                    return;
                }
                try {
                    String[] ids = cm.getCameraIdList();
                    Log.i(TAG, "[CAM2] getCameraIdList -> " + ids.length);
                    appendStatus("[CAM2] cameras=" + ids.length);
                    for (String id : ids) {
                        CameraCharacteristics cc = cm.getCameraCharacteristics(id);
                        Integer facing = cc.get(CameraCharacteristics.LENS_FACING);
                        Integer orient = cc.get(CameraCharacteristics.SENSOR_ORIENTATION);
                        Integer level = cc.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL);
                        StreamConfigurationMap map =
                                cc.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                        StringBuilder sb = new StringBuilder();
                        sb.append("[CAM2] id=").append(id)
                          .append(" facing=").append(facing)
                          .append(" orientation=").append(orient)
                          .append(" level=").append(level);
                        if (map != null) {
                            Size[] jpeg = map.getOutputSizes(ImageFormat.JPEG);
                            Size[] surf = map.getOutputSizes(SurfaceTexture.class);
                            sb.append(" jpegSizes=").append(jpeg == null ? -1 : jpeg.length)
                              .append(" previewSizes=").append(surf == null ? -1 : surf.length);
                            if (surf != null && surf.length > 0) {
                                sb.append(" preview[0]=").append(surf[0]);
                            }
                            if (jpeg != null && jpeg.length > 0) {
                                sb.append(" jpeg[0]=").append(jpeg[0]);
                            }
                        } else {
                            sb.append(" streamMap=null");
                        }
                        Log.i(TAG, sb.toString());
                        appendStatus(sb.toString());
                    }
                } catch (CameraAccessException e) {
                    Log.w(TAG, "[CAM2] CameraAccessException reason=" + e.getReason(), e);
                    appendStatus("[CAM2] CameraAccessException reason=" + e.getReason());
                } catch (Throwable t) {
                    Log.e(TAG, "[CAM2] failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                    appendStatus("[CAM2] failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnCamInfo);

        // Runtime CAMERA permission: OH will not let the device open without
        // ohos.permission.CAMERA, which the permission bridge grants from this
        // plain Activity.requestPermissions call.
        Button btnCamPerm = new Button(this);
        btnCamPerm.setText("Request CAMERA permission");
        btnCamPerm.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                int state = checkSelfPermission(android.Manifest.permission.CAMERA);
                Log.i(TAG, "[CAMPERM] checkSelfPermission -> " + state);
                appendStatus("[CAMPERM] state=" + state);
                if (state != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[] { android.Manifest.permission.CAMERA }, 42);
                }
            }
        });
        layout.addView(btnCamPerm);

        // Preview: TextureView + openCamera + repeating request.  Pure camera2;
        // the adapter shows up only in the log.
        //
        // TextureView, not SurfaceView, and the reason is architectural rather
        // than cosmetic: a SurfaceView builds its own child SurfaceControl plus
        // a BLASTBufferQueue, and BBQ is unbridged on this system (surface
        // domain gap G2) -- it faults in the BBQ constructor on the first
        // traversal, before any camera code runs (measured 2026-09-23).  A
        // TextureView is backed by a SurfaceTexture, which this system serves
        // with OH_NativeImage, and that carries a real OH producer -- exactly
        // what the camera service needs.
        Button btnPreview = new Button(this);
        btnPreview.setText("Start/Stop Preview (TextureView)");
        btnPreview.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (mPreviewOpen) {
                    stopPreview();
                } else {
                    startPreview();
                }
            }
        });
        layout.addView(btnPreview);

        mPreviewView = new TextureView(this);
        mPreviewView.setLayoutParams(new LinearLayout.LayoutParams(640, 480));
        mPreviewView.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
            @Override
            public void onSurfaceTextureAvailable(SurfaceTexture st, int width, int height) {
                Log.i(TAG, "[PREVIEW] SurfaceTexture available " + width + "x" + height);
                appendStatus("[PREVIEW] texture ready " + width + "x" + height);
            }
            @Override
            public void onSurfaceTextureSizeChanged(SurfaceTexture st, int width, int height) { }
            @Override
            public boolean onSurfaceTextureDestroyed(SurfaceTexture st) {
                stopPreview();
                return true;
            }
            @Override
            public void onSurfaceTextureUpdated(SurfaceTexture st) { }
        });
        layout.addView(mPreviewView);

        Button btnUnmapped = new Button(this);
        btnUnmapped.setText("Start unmapped action");
        btnUnmapped.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    startActivity(new Intent("com.example.helloworld.NO_SUCH_ACTION"));
                    Log.w(TAG, "[IMPLICIT] unmapped action started (unexpected)");
                    appendStatus("[IMPLICIT] unmapped: started (unexpected)");
                } catch (ActivityNotFoundException e) {
                    Log.i(TAG, "[IMPLICIT] unmapped action -> ActivityNotFoundException (expected)");
                    appendStatus("[IMPLICIT] unmapped: ActivityNotFoundException (expected)");
                } catch (Throwable t) {
                    Log.e(TAG, "[IMPLICIT] unmapped action failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                    appendStatus("[IMPLICIT] unmapped failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnUnmapped);

        // Button 7: AudioTrack tone.  Plain android.media.AudioTrack usage --
        // getMinBufferSize -> constructor -> play -> write (blocking, 3 s of a
        // 440 Hz sine) -> timestamp / head position -> stop / release.  The
        // adapter's in-process media.audio_policy / media.audio_flinger and
        // the OH renderer behind the track are verified from the OUTSIDE (hilog
        // OH_AudioTrack / OH_AudioPort lines, OH audio_server stream logs, and
        // the ear when a speaker is wired).
        Button btnTone = new Button(this);
        btnTone.setText("Play 440Hz (AudioTrack, 3s)");
        btnTone.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (mTonePlaying) {
                    appendStatus("[AUD] already playing");
                    return;
                }
                mTonePlaying = true;
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        playTone();
                        mTonePlaying = false;
                    }
                }, "HelloWorld-tone").start();
            }
        });
        layout.addView(btnTone);

        // Button 8 / 9: audio focus.  AudioManager.requestAudioFocus /
        // abandonAudioFocusRequest through the "audio" binder route; the
        // result code and the listener callbacks are what the log records.
        Button btnFocus = new Button(this);
        btnFocus.setText("Request audio focus");
        btnFocus.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
                    if (mFocusRequest == null) {
                        mFocusRequest = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                                .setAudioAttributes(new AudioAttributes.Builder()
                                        .setUsage(AudioAttributes.USAGE_MEDIA)
                                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                                        .build())
                                .setOnAudioFocusChangeListener(new AudioManager.OnAudioFocusChangeListener() {
                                    @Override
                                    public void onAudioFocusChange(int focusChange) {
                                        Log.i(TAG, "[AUD] onAudioFocusChange " + focusChange);
                                        appendStatusOnUi("[AUD] focus change " + focusChange);
                                    }
                                })
                                .build();
                    }
                    int rc = am.requestAudioFocus(mFocusRequest);
                    int vol = am.getStreamVolume(AudioManager.STREAM_MUSIC);
                    int max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
                    Log.i(TAG, "[AUD] requestAudioFocus rc=" + rc + " music vol=" + vol + "/" + max
                            + " mode=" + am.getMode() + " ringer=" + am.getRingerMode()
                            + " musicActive=" + am.isMusicActive());
                    appendStatus("[AUD] focus rc=" + rc + " vol=" + vol + "/" + max
                            + " mode=" + am.getMode() + " ringer=" + am.getRingerMode());
                } catch (Throwable t) {
                    Log.e(TAG, "[AUD] focus failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                    appendStatus("[AUD] focus failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnFocus);

        Button btnAbandon = new Button(this);
        btnAbandon.setText("Abandon audio focus");
        btnAbandon.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                try {
                    AudioManager am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
                    int rc = (mFocusRequest != null) ? am.abandonAudioFocusRequest(mFocusRequest) : -1;
                    Log.i(TAG, "[AUD] abandonAudioFocusRequest rc=" + rc);
                    appendStatus("[AUD] abandon rc=" + rc);
                } catch (Throwable t) {
                    Log.e(TAG, "[AUD] abandon failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                    appendStatus("[AUD] abandon failed: " + t.getClass().getSimpleName());
                }
            }
        });
        layout.addView(btnAbandon);

        // Button 10: MediaCodecList / MediaCodec probe.  Plain android.media.*
        // usage -- enumerate every codec the platform lists (with per-type
        // capabilities), replay a typical player's "best hardware decoder"
        // filter for video/avc and video/hevc, then try the Java MediaCodec
        // factory by name and by type.  Everything is logged; the adapter's
        // codec list builder and decoder backend are verified from the OUTSIDE.
        Button btnCodec = new Button(this);
        btnCodec.setText("Probe MediaCodecList + createByCodecName");
        btnCodec.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        probeCodecs();
                    }
                }, "HelloWorld-codec").start();
            }
        });
        layout.addView(btnCodec);

        // Button 11: MediaCodec decode page (VideoDecodeActivity) -- plain
        // android.media.MediaCodec decoding the bundled AVC clip into a
        // TextureView, sync / async / flush drivers.
        Button btnVdec = new Button(this);
        btnVdec.setText("Video decode page (MediaCodec -> TextureView)");
        btnVdec.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                startActivity(new Intent(MainActivity.this, VideoDecodeActivity.class));
            }
        });
        layout.addView(btnVdec);

        // Nine buttons overflow the 720x1280 panel; scroll so the lower ones stay reachable.
        ScrollView scroller = new ScrollView(this);
        scroller.addView(layout);
        setContentView(scroller);
        appendStatus("[LIFECYCLE] CREATED");
    }

    @Override
    protected void onResume() {
        super.onResume();
        Log.i(TAG, "=== MainActivity.onResume() ===");
        appendStatus("[LIFECYCLE] RESUMED");
    }

    @Override
    protected void onPause() {
        super.onPause();
        Log.i(TAG, "=== MainActivity.onPause() ===");
        appendStatus("[LIFECYCLE] PAUSED");
    }

    @Override
    protected void onStop() {
        super.onStop();
        Log.i(TAG, "=== MainActivity.onStop() ===");
        appendStatus("[LIFECYCLE] STOPPED");
    }

    @Override
    protected void onDestroy() {
        if (mWakeLock != null && mWakeLock.isHeld()) {
            mWakeLock.release();
        }
        if (mServiceBound) {
            unbindService(mServiceConnection);
            mServiceBound = false;
        }
        super.onDestroy();
        Log.i(TAG, "=== MainActivity.onDestroy() ===");
    }

    /** Runs the whole AudioTrack lifecycle on the calling (worker) thread. */
    private static boolean nameLooksSoftware(String name) {
        return name.startsWith("OMX.google") || name.startsWith("c2.android");
    }

    // Same shape as a typical player's hardware-decoder pick: name must start
    // with "OMX." or "c2.", a few known-software prefixes / substrings are
    // rejected, and the codec must list the mime among its supported types.
    private static String wouldPick(MediaCodecInfo[] infos, String mime) {
        for (MediaCodecInfo info : infos) {
            String name = info.getName();
            if (info.isEncoder() || nameLooksSoftware(name)) continue;
            if (!(name.startsWith("OMX.") || name.startsWith("c2."))) continue;
            if (name.startsWith("OMX.pv") || name.startsWith("OMX.ittiam")
                    || name.contains("ffmpeg") || name.contains("avcodec") || name.contains("secure")) continue;
            boolean typeOk = false;
            for (String t : info.getSupportedTypes()) {
                if (t.equalsIgnoreCase(mime)) typeOk = true;
            }
            if (!typeOk) continue;
            if (info.getCapabilitiesForType(mime) == null) continue;
            return name;
        }
        return null;
    }

    private void probeCodecs() {
        MediaCodecInfo[] infos;
        try {
            infos = new MediaCodecList(MediaCodecList.ALL_CODECS).getCodecInfos();
        } catch (Throwable t) {
            Log.e(TAG, "[CODEC] MediaCodecList failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
            appendStatusOnUi("[CODEC] list failed: " + t.getClass().getSimpleName());
            return;
        }
        Log.i(TAG, "[CODEC] MediaCodecList: " + infos.length + " entries");
        appendStatusOnUi("[CODEC] list: " + infos.length + " entries");
        for (int i = 0; i < infos.length; i++) {
            MediaCodecInfo info = infos[i];
            String[] types = info.getSupportedTypes();
            Log.i(TAG, "[CODEC] #" + i + " name=" + info.getName() + " canonical=" + info.getCanonicalName()
                    + " encoder=" + info.isEncoder() + " hw=" + info.isHardwareAccelerated()
                    + " vendor=" + info.isVendor() + " swOnly=" + info.isSoftwareOnly()
                    + " types=" + java.util.Arrays.toString(types));
            for (String type : types) {
                try {
                    MediaCodecInfo.CodecCapabilities caps = info.getCapabilitiesForType(type);
                    if (caps == null) {
                        Log.w(TAG, "[CODEC]   " + type + ": caps=null");
                        continue;
                    }
                    StringBuilder pl = new StringBuilder();
                    for (MediaCodecInfo.CodecProfileLevel p : caps.profileLevels) {
                        pl.append(String.format("0x%x/0x%x ", p.profile, p.level));
                    }
                    StringBuilder cf = new StringBuilder();
                    for (int c : caps.colorFormats) cf.append(c).append(' ');
                    MediaCodecInfo.VideoCapabilities vc = caps.getVideoCapabilities();
                    String video = (vc == null) ? "video=null"
                            : ("w=" + vc.getSupportedWidths() + " h=" + vc.getSupportedHeights()
                               + " fps=" + vc.getSupportedFrameRates()
                               + " align=" + vc.getWidthAlignment() + "x" + vc.getHeightAlignment());
                    Log.i(TAG, "[CODEC]   " + type + ": inst=" + caps.getMaxSupportedInstances()
                            + " profileLevels=[" + pl.toString().trim() + "] colorFormats=[" + cf.toString().trim()
                            + "] " + video
                            + " adaptive=" + caps.isFeatureSupported(MediaCodecInfo.CodecCapabilities.FEATURE_AdaptivePlayback)
                            + " lowLatency=" + caps.isFeatureSupported(MediaCodecInfo.CodecCapabilities.FEATURE_LowLatency));
                } catch (Throwable t) {
                    Log.e(TAG, "[CODEC]   " + type + ": caps failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
                }
            }
        }
        for (String mime : new String[] {"video/avc", "video/hevc"}) {
            String pick = wouldPick(infos, mime);
            Log.i(TAG, "[CODEC] would pick for " + mime + " = " + pick);
            appendStatusOnUi("[CODEC] " + mime + " -> " + pick);
        }
        tryCreate("byName", "OMX.rk.video_decoder.avc");
        tryCreate("byType", "video/avc");
    }

    private void tryCreate(String how, String arg) {
        MediaCodec codec = null;
        try {
            codec = how.equals("byName") ? MediaCodec.createByCodecName(arg) : MediaCodec.createDecoderByType(arg);
            MediaFormat fmt = MediaFormat.createVideoFormat("video/avc", 320, 240);
            Log.i(TAG, "[CODEC] create " + how + "(" + arg + ") ok: name=" + codec.getName()
                    + " (configure/start intentionally not attempted; format would be " + fmt + ")");
            appendStatusOnUi("[CODEC] " + how + "(" + arg + ") ok: " + codec.getName());
        } catch (Throwable t) {
            Log.e(TAG, "[CODEC] create " + how + "(" + arg + ") failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
            appendStatusOnUi("[CODEC] " + how + "(" + arg + ") failed: " + t.getClass().getSimpleName());
        } finally {
            if (codec != null) {
                try { codec.release(); } catch (Throwable ignored) { }
            }
        }
    }

    private void playTone() {
        final int rate = 48000;
        final int channelMask = AudioFormat.CHANNEL_OUT_STEREO;
        final int encoding = AudioFormat.ENCODING_PCM_16BIT;
        AudioTrack track = null;
        try {
            int minBuf = AudioTrack.getMinBufferSize(rate, channelMask, encoding);
            Log.i(TAG, "[AUD] getMinBufferSize=" + minBuf);
            appendStatusOnUi("[AUD] minBuf=" + minBuf);
            if (minBuf <= 0) {
                appendStatusOnUi("[AUD] getMinBufferSize failed: " + minBuf);
                return;
            }
            track = new AudioTrack(
                    new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                            .build(),
                    new AudioFormat.Builder()
                            .setSampleRate(rate)
                            .setChannelMask(channelMask)
                            .setEncoding(encoding)
                            .build(),
                    minBuf * 4, AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
            Log.i(TAG, "[AUD] AudioTrack state=" + track.getState()
                    + " bufferSizeInFrames=" + track.getBufferSizeInFrames()
                    + " sampleRate=" + track.getSampleRate()
                    + " session=" + track.getAudioSessionId());
            if (track.getState() != AudioTrack.STATE_INITIALIZED) {
                appendStatusOnUi("[AUD] AudioTrack not initialized: " + track.getState());
                return;
            }
            track.setVolume(1.0f);
            track.play();
            Log.i(TAG, "[AUD] play() playState=" + track.getPlayState());
            final int frames = rate / 10;               // 100 ms per write
            short[] pcm = new short[frames * 2];
            double phase = 0, step = 2 * Math.PI * 440.0 / rate;
            long framesWritten = 0;
            int writes = 0, shortWrites = 0;
            long t0 = System.nanoTime();
            while (framesWritten < rate * 3L) {
                for (int i = 0; i < frames; i++) {
                    short v = (short) (Math.sin(phase) * 8000);
                    phase += step;
                    pcm[2 * i] = v;
                    pcm[2 * i + 1] = v;
                }
                int n = track.write(pcm, 0, pcm.length);   // blocking
                if (n < 0) {
                    Log.e(TAG, "[AUD] write returned " + n);
                    appendStatusOnUi("[AUD] write error " + n);
                    break;
                }
                if (n != pcm.length) shortWrites++;
                framesWritten += n / 2;
                writes++;
                if (writes == 10 || writes == 25) {
                    AudioTimestamp ts = new AudioTimestamp();
                    boolean got = track.getTimestamp(ts);
                    Log.i(TAG, "[AUD] after " + writes + " writes: head=" + track.getPlaybackHeadPosition()
                            + " ts.ok=" + got + " ts.frame=" + ts.framePosition + " ts.ns=" + ts.nanoTime
                            + " underruns=" + track.getUnderrunCount()
                            + " latencyMs~" + (System.nanoTime() - t0) / 1000000);
                }
            }
            long elapsedMs = (System.nanoTime() - t0) / 1000000;
            Log.i(TAG, "[AUD] wrote " + framesWritten + " frames in " + writes + " writes (short=" + shortWrites
                    + ") elapsed=" + elapsedMs + " ms head=" + track.getPlaybackHeadPosition()
                    + " underruns=" + track.getUnderrunCount());
            appendStatusOnUi("[AUD] wrote " + framesWritten + " frames in " + elapsedMs + " ms, head="
                    + track.getPlaybackHeadPosition() + " underruns=" + track.getUnderrunCount());
            track.stop();
            Log.i(TAG, "[AUD] stop() playState=" + track.getPlayState());
        } catch (Throwable t) {
            Log.e(TAG, "[AUD] tone failed: " + t.getClass().getName() + ": " + t.getMessage(), t);
            appendStatusOnUi("[AUD] failed: " + t.getClass().getSimpleName() + ": " + t.getMessage());
        } finally {
            if (track != null) {
                try { track.release(); } catch (Throwable ignored) { }
                Log.i(TAG, "[AUD] release()");
            }
        }
    }

    private void appendStatusOnUi(final String line) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                appendStatus(line);
            }
        });
    }

    private void appendStatus(String line) {
        if (mStatusText != null) {
            mStatusText.append("\n" + line);
        }
    }

    private static String colorToName(int color) {
        if (color == Color.BLACK) return "BLACK";
        if (color == Color.RED) return "RED";
        if (color == Color.BLUE) return "BLUE";
        if (color == Color.GREEN) return "GREEN";
        if (color == Color.MAGENTA) return "MAGENTA";
        if (color == Color.CYAN) return "CYAN";
        if (color == Color.rgb(255, 128, 0)) return "ORANGE";
        if (color == Color.rgb(128, 0, 255)) return "PURPLE";
        return String.format("#%06X", 0xFFFFFF & color);
    }

    // ---- camera2 preview (C-2a verification surface) -----------------------

    private void startPreview() {
        if (checkSelfPermission(android.Manifest.permission.CAMERA)
                != PackageManager.PERMISSION_GRANTED) {
            appendStatus("[PREVIEW] CAMERA permission not granted yet");
            requestPermissions(new String[] { android.Manifest.permission.CAMERA }, 42);
            return;
        }
        SurfaceTexture texture = mPreviewView.getSurfaceTexture();
        if (texture == null) {
            appendStatus("[PREVIEW] TextureView not ready yet");
            return;
        }
        // Size the texture to what the camera advertises, so the buffers the
        // camera produces and the ones the texture consumes agree.
        texture.setDefaultBufferSize(640, 480);
        final Surface surface = new Surface(texture);
        if (!surface.isValid()) {
            appendStatus("[PREVIEW] Surface from SurfaceTexture invalid");
            return;
        }
        mPreviewSurface = surface;
        CameraManager cm = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
        if (cm == null) {
            appendStatus("[PREVIEW] no CameraManager");
            return;
        }
        try {
            String[] ids = cm.getCameraIdList();
            if (ids.length == 0) {
                appendStatus("[PREVIEW] no cameras");
                return;
            }
            mPreviewOpen = true;
            Log.i(TAG, "[PREVIEW] openCamera " + ids[0]);
            appendStatus("[PREVIEW] openCamera " + ids[0]);
            cm.openCamera(ids[0], new CameraDevice.StateCallback() {
                @Override
                public void onOpened(final CameraDevice device) {
                    Log.i(TAG, "[PREVIEW] onOpened");
                    appendStatus("[PREVIEW] onOpened");
                    mPreviewDevice = device;
                    try {
                        device.createCaptureSession(Collections.singletonList(surface),
                                new CameraCaptureSession.StateCallback() {
                                    @Override
                                    public void onConfigured(CameraCaptureSession session) {
                                        Log.i(TAG, "[PREVIEW] onConfigured");
                                        appendStatus("[PREVIEW] onConfigured");
                                        mPreviewSession = session;
                                        startRepeating(device, session, surface);
                                    }
                                    @Override
                                    public void onConfigureFailed(CameraCaptureSession session) {
                                        Log.e(TAG, "[PREVIEW] onConfigureFailed");
                                        appendStatus("[PREVIEW] onConfigureFailed");
                                    }
                                }, null);
                    } catch (Throwable t) {
                        Log.e(TAG, "[PREVIEW] createCaptureSession failed: " + t, t);
                        appendStatus("[PREVIEW] session failed: " + t.getClass().getSimpleName());
                    }
                }
                @Override
                public void onDisconnected(CameraDevice device) {
                    Log.w(TAG, "[PREVIEW] onDisconnected");
                    appendStatus("[PREVIEW] onDisconnected");
                    stopPreview();
                }
                @Override
                public void onError(CameraDevice device, int error) {
                    Log.e(TAG, "[PREVIEW] onError " + error);
                    appendStatus("[PREVIEW] onError " + error);
                    stopPreview();
                }
            }, null);
        } catch (Throwable t) {
            mPreviewOpen = false;
            Log.e(TAG, "[PREVIEW] openCamera failed: " + t, t);
            appendStatus("[PREVIEW] open failed: " + t.getClass().getSimpleName());
        }
    }

    private void startRepeating(CameraDevice device, CameraCaptureSession session,
            Surface surface) {
        try {
            CaptureRequest.Builder b =
                    device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            b.addTarget(surface);
            session.setRepeatingRequest(b.build(),
                    new CameraCaptureSession.CaptureCallback() {
                        private boolean mFirst = true;
                        @Override
                        public void onCaptureCompleted(CameraCaptureSession s,
                                CaptureRequest r, TotalCaptureResult result) {
                            if (mFirst) {
                                mFirst = false;
                                Log.i(TAG, "[PREVIEW] first onCaptureCompleted");
                                appendStatus("[PREVIEW] frames flowing");
                            }
                        }
                    }, null);
            Log.i(TAG, "[PREVIEW] setRepeatingRequest issued");
            appendStatus("[PREVIEW] repeating request issued");
        } catch (Throwable t) {
            Log.e(TAG, "[PREVIEW] repeating request failed: " + t, t);
            appendStatus("[PREVIEW] repeat failed: " + t.getClass().getSimpleName());
        }
    }

    private void stopPreview() {
        mPreviewOpen = false;
        try {
            if (mPreviewSession != null) {
                mPreviewSession.close();
                mPreviewSession = null;
            }
            if (mPreviewDevice != null) {
                mPreviewDevice.close();
                mPreviewDevice = null;
            }
            if (mPreviewSurface != null) {
                mPreviewSurface.release();
                mPreviewSurface = null;
            }
            Log.i(TAG, "[PREVIEW] stopped");
            appendStatus("[PREVIEW] stopped");
        } catch (Throwable t) {
            Log.w(TAG, "[PREVIEW] stop failed: " + t);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions,
            int[] grantResults) {
        StringBuilder sb = new StringBuilder("[CAMPERM] onRequestPermissionsResult code=")
                .append(requestCode);
        for (int i = 0; i < permissions.length; i++) {
            sb.append(' ').append(permissions[i]).append('=')
              .append(i < grantResults.length ? grantResults[i] : -99);
        }
        Log.i(TAG, sb.toString());
        appendStatus(sb.toString());
    }
}
