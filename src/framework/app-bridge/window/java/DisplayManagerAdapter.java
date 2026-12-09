/*
 * DisplayManagerAdapter.java
 *
 * Real-routed adapter for Android IDisplayManager interface, bridging to
 * OpenHarmony Rosen DisplayManager via JNI (liboh_adapter_bridge.so).
 *
 * Authoritative spec: doc/window_manager_ipc_adapter_design.html §1.1
 *
 * Mapping:
 *   IDisplayManager -> OH OHOS::Rosen::DisplayManager (interfaces/innerkits/dm)
 *
 * §1.1 getDisplayInfo populates the full Android DisplayInfo struct including:
 *   - supportedModes (≥1 entry; modeId/defaultModeId guaranteed in array)
 *   - supportedColorModes (≥1 entry, defaults to {COLOR_MODE_DEFAULT})
 *   - flags = 0 (NOT FLAG_PRESENTATION — that flag is for private-display)
 *   - address (DisplayAddress.fromPhysicalDisplayId)
 *   - state derived from OH DisplayState
 *   - appWidth/Height from OH GetAvailableArea (falls back to logical size)
 *
 * Method tags:
 *   [BRIDGED]  - Mapped to OH Rosen DisplayManager via JNI
 *   [STUB]     - Returns safe default (not exercised on the HelloWorld path)
 */
package adapter.window;

import adapter.core.AdapterLog;
import android.content.pm.ParceledListSlice;
import android.graphics.Point;
import android.hardware.OverlayProperties;
import android.hardware.display.BrightnessConfiguration;
import android.hardware.display.BrightnessInfo;
import android.hardware.display.Curve;
import android.hardware.display.HdrConversionMode;
import android.hardware.display.IDisplayManager;
import android.hardware.display.IDisplayManagerCallback;
import android.hardware.display.IVirtualDisplayCallback;
import android.hardware.display.VirtualDisplayConfig;
import android.hardware.graphics.common.DisplayDecorationSupport;
import android.media.projection.IMediaProjection;
import android.os.IBinder;
import android.os.RemoteException;
import android.view.Display;
import android.view.DisplayAddress;
import android.view.DisplayCutout;
import android.view.DisplayInfo;
import android.view.FrameRateCategoryRate;
import android.view.FrameRateVelocityPoint;
import android.view.Surface;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

// Direct 'implements' kept deliberately: app hook frameworks proxy via
// getClass().getInterfaces(), which omits interfaces inherited from Stub.
public final class DisplayManagerAdapter extends IDisplayManager.Stub implements IDisplayManager {

    private static final String TAG = "OH_DisplayMgrAdapter";
    private static final int DEFAULT_DISPLAY_ID = 0;

    // Holds the (no-op) registered callbacks so they aren't GC'd while
    // framework code holds a reference. We never invoke them since OH's
    // DisplayManager event push isn't bridged yet.
    private final List<IDisplayManagerCallback> mCallbacks = new ArrayList<>();

    private static volatile DisplayManagerAdapter sInstance;

    public static DisplayManagerAdapter getInstance() {
        if (sInstance == null) {
            synchronized (DisplayManagerAdapter.class) {
                if (sInstance == null) {
                    sInstance = new DisplayManagerAdapter();
                }
            }
        }
        return sInstance;
    }

    public DisplayManagerAdapter() {
        AdapterLog.d(TAG, "[" + TAG + "] instantiated (real-routed via OH Rosen DisplayManager)");
    }

    // --- Native bridge to OH Rosen DisplayManager ---
    // Implemented in framework/app-bridge/window/jni/display_manager_adapter_jni.cpp
    // (registered by register_DisplayManagerAdapter; every accessor answers
    // from one in-process display snapshot, invalidated by OH display events).
    // (compiled into liboh_adapter_bridge.so; loaded by OHEnvironment).
    private static native int[] nativeWindowContextGeometry();
    private static native int   nativeWidth();
    private static native int   nativeHeight();
    private static native int   nativeRefreshRate();
    private static native int   nativeDpi();
    private static native int   nativeRotation();
    private static native float nativeXDpi();
    private static native float nativeYDpi();
    private static native float nativeDensity();
    // G2.0 (window_manager_ipc_adapter_design §1.1.5.2) — extra fields needed
    // so DisplayInfo can be populated completely enough for setContentView /
    // findMode / Choreographer to not throw.
    private static native int[] nativeRefreshRates();
    private static native int[] nativeAvailableArea();          // {x, y, w, h}
    private static native int   nativeState();           // Android STATE_*
    private static native long  nativeId();
    private static native int[] nativeColorSpaces();
    private static native int[] nativeHdrFormats();
    private static native int[] nativeRoundedCorners();         // {tl, tr, bl, br}
    private static native int[] nativeCutouts();    // (x,y,w,h)*N

    /**
     * OH display cutout (DisplayManager::GetCutoutInfo bounding rects) as an
     * Android DisplayCutout with safe insets computed for the given display
     * size -- the same object WMS keeps in DisplayFrames / InsetsState and
     * hands to WindowLayout.computeFrames.  NO_CUTOUT when OH reports none.
     */
    static DisplayCutout ohDisplayCutout(int displayWidth, int displayHeight) {
        try {
            int[] flat = nativeCutouts();
            if (flat == null || flat.length < 4) return DisplayCutout.NO_CUTOUT;
            int count = flat.length / 4;
            android.graphics.Rect[] bounds = new android.graphics.Rect[count];
            for (int i = 0; i < count; i++) {
                bounds[i] = new android.graphics.Rect(flat[i * 4], flat[i * 4 + 1],
                        flat[i * 4] + flat[i * 4 + 2], flat[i * 4 + 1] + flat[i * 4 + 3]);
            }
            DisplayCutout cutout = DisplayCutout.fromBounds(bounds);
            android.graphics.Rect safe = DisplayCutout.computeSafeInsets(displayWidth, displayHeight, cutout);
            return cutout.replaceSafeInsets(safe);
        } catch (Throwable t) {
            return DisplayCutout.NO_CUTOUT;
        }
    }

    // ============================================================================
    // BRIDGED methods (HelloWorld setContentView critical path)
    // ============================================================================

    /**
     * [BRIDGED] Returns DisplayInfo populated from OH Rosen GetDefaultDisplay().
     *
     * Spec: doc/window_manager_ipc_adapter_design.html §1.1.4 (P1 fields).
     */
    @Override
    public DisplayInfo getDisplayInfo(int displayId) throws RemoteException {
        // Only the default display is meaningful; non-default ids return null
        // matching AOSP DisplayManagerService behaviour for unknown displays.
        if (displayId != DEFAULT_DISPLAY_ID) {
            AdapterLog.d(TAG, "[" + TAG + "] getDisplayInfo(" + displayId + ") → null (only id 0 supported)");
            return null;
        }
        return withDmsRetry("getDisplayInfo", this::buildDefaultDisplayInfo);
    }

    /** The initial WindowContext geometry must come from one native snapshot. */
    DisplayInfo getWindowContextDisplayInfo(int displayId) {
        if (displayId != DEFAULT_DISPLAY_ID) return null;
        int[] geometry = withDmsRetry("getWindowContextDisplayInfo",
                DisplayManagerAdapter::nativeWindowContextGeometry);
        if (geometry == null || geometry.length != 4) return null;
        DisplayInfo info = new DisplayInfo();
        info.logicalWidth = geometry[0];
        info.logicalHeight = geometry[1];
        info.logicalDensityDpi = geometry[2];
        info.rotation = geometry[3];
        return info;
    }

    /**
     * DisplayInfo of the default display from the real OH display.  The
     * natives throw IllegalStateException when OH has no display to answer
     * with (P1.3: no invented defaults); withDmsRetry handles that.
     */
    private DisplayInfo buildDefaultDisplayInfo() {
        DisplayInfo info = new DisplayInfo();
        {
            int width   = nativeWidth();
            int height  = nativeHeight();
            int refresh = nativeRefreshRate();
            int dpi     = nativeDpi();
            int rot     = nativeRotation();
            float xDpi  = nativeXDpi();
            float yDpi  = nativeYDpi();

            // §1.1.4.1 geometry — appWidth/Height from OH GetAvailableArea,
            // fall back to logical w/h when OH returns no reliable area.
            int[] avail = safeIntArray(nativeAvailableArea(), 4);
            int appW = (avail.length >= 4 && avail[2] > 0) ? avail[2] : width;
            int appH = (avail.length >= 4 && avail[3] > 0) ? avail[3] : height;

            info.displayId               = DEFAULT_DISPLAY_ID;
            info.displayGroupId          = 0;
            info.layerStack              = 0;
            // §1.1.4.5: main display has NO special flags — must NOT set
            // FLAG_PRESENTATION (=4), which marks it as a private display
            // and breaks Surface allocation paths.
            info.flags                   = 0;
            info.type                    = Display.TYPE_INTERNAL;
            info.name                    = "Built-in Screen";
            // §1.1.4.6 uniqueId/address derived from OH display id.
            long ohDisplayId             = nativeId();
            info.uniqueId                = "local:" + ohDisplayId;
            info.address                 = DisplayAddress.fromPhysicalDisplayId(ohDisplayId);
            info.removeMode              = Display.REMOVE_MODE_MOVE_CONTENT_TO_PRIMARY;

            info.appWidth                = appW;
            info.appHeight               = appH;
            info.smallestNominalAppWidth = Math.min(appW, appH);
            info.smallestNominalAppHeight= Math.min(appW, appH);
            info.largestNominalAppWidth  = Math.max(appW, appH);
            info.largestNominalAppHeight = Math.max(appW, appH);
            info.logicalWidth            = width;
            info.logicalHeight           = height;
            info.rotation                = rot;
            info.installOrientation      = Surface.ROTATION_0;

            // §1.1.4.3 Mode synthesis — supportedModes MUST be ≥ 1 entry
            // and MUST contain modeId; otherwise DisplayInfo.findMode(modeId)
            // throws IllegalStateException (HelloWorld SIGABRT root cause
            // pre-G2.0 — see §1.1.5.5).
            int[] rates = safeIntArray(nativeRefreshRates(), 0);
            if (rates.length == 0) {
                rates = new int[] { Math.max(refresh, 60) };
            }
            Display.Mode[] modes = new Display.Mode[rates.length];
            int currentModeIndex = 0;
            for (int i = 0; i < rates.length; i++) {
                modes[i] = new Display.Mode(i + 1, width, height, rates[i]);
                if (rates[i] == refresh) currentModeIndex = i;
            }
            info.supportedModes  = modes;
            info.modeId          = modes[currentModeIndex].getModeId();
            info.defaultModeId   = info.modeId;
            info.renderFrameRate = refresh;

            // AOSP 16/17 frame-rate fields.  AOSP LogicalDisplay /
            // LocalDisplayAdapter always fill these; Display.getFrameRateVelocityMapping
            // and getSuggestedFrameRate dereference them without null checks
            // (View.votePreferredFrameRate calls the former on every scroll).
            float[] refreshRates = new float[rates.length];
            for (int i = 0; i < rates.length; i++) refreshRates[i] = rates[i];
            info.supportedRefreshRates    = refreshRates;
            // OH exposes no adaptive refresh rate (ARR) capability.
            info.hasArrSupport            = false;
            // SurfaceFlinger RefreshRateSelector::kFrameRateCategoryRates.
            info.frameRateCategoryRate    = new FrameRateCategoryRate(
                    FRAME_RATE_CATEGORY_RATE_NORMAL, FRAME_RATE_CATEGORY_RATE_HIGH);
            info.frameRateVelocityMapping = loadFrameRateVelocityMapping();

            // §1.1.4.4 ColorMode — supportedColorModes MUST be ≥ 1 entry.
            int[] colorSpaces = safeIntArray(nativeColorSpaces(), 0);
            if (colorSpaces.length == 0) {
                colorSpaces = new int[] { Display.COLOR_MODE_DEFAULT };
            }
            info.supportedColorModes = colorSpaces;
            info.colorMode           = Display.COLOR_MODE_DEFAULT;
            // RC-51: AOSP Display.getHdrCapabilities() returns non-null HdrCapabilities
            // (empty supportedHdrTypes on SDR displays); leaving hdrCapabilities null
            // causes NPE in Display.getHdrCapabilities().getSupportedHdrTypes() (Amazon Prime Video).
            info.hdrCapabilities      = new Display.HdrCapabilities();
            info.hdrSdrRatio          = 1.0f;
            info.userDisabledHdrTypes = new int[0];

            info.logicalDensityDpi   = dpi;
            info.physicalXDpi        = (xDpi > 0f) ? xDpi : (float) dpi;
            info.physicalYDpi        = (yDpi > 0f) ? yDpi : (float) dpi;

            // §1.1.4.7 vsync — appVsyncOffsetNanos = 0 (no offset);
            // presentationDeadlineNanos derived from refresh rate.
            info.appVsyncOffsetNanos       = 0L;
            long frameNanos                = (refresh > 0) ? (1_000_000_000L / refresh) : 16_666_666L;
            info.presentationDeadlineNanos = Math.max(frameNanos - 5_000_000L, 1_000_000L);

            // §1.1.4.5 state derived from OH DisplayState.
            int state            = nativeState();
            info.state           = (state == 0) ? Display.STATE_ON : state;  // STATE_UNKNOWN→ON for default display
            info.committedState  = info.state;

            info.ownerUid                = 1000;       // system uid
            info.ownerPackageName        = "android";

            AdapterLog.d(TAG, "[" + TAG + "] getDisplayInfo(0) -> "
                    + width + "x" + height + "@" + refresh + "Hz dpi=" + dpi
                    + " supportedModes=" + modes.length
                    + " currentMode=" + info.modeId
                    + " colorModes=" + colorSpaces.length
                    + " flags=0x" + Integer.toHexString(info.flags)
                    + " state=" + info.state
                    + " appArea=" + appW + "x" + appH
                    + " refreshRates=" + java.util.Arrays.toString(info.supportedRefreshRates)
                    + " categoryRate=" + info.frameRateCategoryRate
                    + " velocityMapping=" + info.frameRateVelocityMapping);
        }
        return info;
    }

    // SurfaceFlinger RefreshRateSelector kFrameRateCategoryRateNormal / High.
    private static final float FRAME_RATE_CATEGORY_RATE_NORMAL = 60f;
    private static final float FRAME_RATE_CATEGORY_RATE_HIGH   = 90f;
    // android.sysprop.ViewProperties.vrr_velocity_threshold.
    private static final String PROP_VRR_VELOCITY_THRESHOLD = "ro.view.vrr.velocity_threshold";

    /**
     * Port of AOSP 17 FrameRateVelocityData.load (services/.../display/config).
     * Source order: display configuration XML (none on OH), then the
     * ro.view.vrr.velocity_threshold property, then the AOSP default table.
     * Returns a non-empty list sorted by frame rate.
     */
    static List<FrameRateVelocityPoint> loadFrameRateVelocityMapping() {
        List<FrameRateVelocityPoint> pointList = Collections.emptyList();
        String sysProp = android.os.SystemProperties.get(PROP_VRR_VELOCITY_THRESHOLD, "");
        if (!sysProp.isEmpty()) {
            pointList = parseFrameRateVelocityMapping(sysProp);
        }
        if (pointList.isEmpty()) {
            pointList = getDefaultFrameRateVelocityMapping();
        }
        pointList = new ArrayList<>(pointList);
        Collections.sort(pointList, Comparator.comparingDouble(
                point -> point.getFramePerSecond()));
        if (!isValidFrameRateVelocityData(pointList)) {
            // AOSP throws IllegalStateException in system_server here (a
            // device misconfiguration that blocks boot).  In-process the same
            // fault must not kill the app: report it and use the AOSP default.
            AdapterLog.e(TAG, "[" + TAG + "] invalid " + PROP_VRR_VELOCITY_THRESHOLD
                    + "='" + sysProp + "' -> " + pointList + ", using AOSP default");
            pointList = new ArrayList<>(getDefaultFrameRateVelocityMapping());
        }
        return pointList;
    }

    /** Verbatim port of FrameRateVelocityData.parseFrameRateVelocityMapping. */
    static List<FrameRateVelocityPoint> parseFrameRateVelocityMapping(String mappings) {
        if (mappings.isEmpty()) {
            return Collections.emptyList();
        }

        int columnCount = 0;
        int atCount = 0;
        int pairCount = 0;
        int startIndex = 0;
        int endIndex = mappings.length() - 1;

        while (startIndex <= endIndex && mappings.charAt(startIndex) == ':') {
            startIndex++;
        }
        while (startIndex <= endIndex && mappings.charAt(endIndex) == ':') {
            endIndex--;
        }
        if (startIndex >= endIndex) {
            return Collections.emptyList();
        }

        for (int i = startIndex; i <= endIndex; i++) {
            if (mappings.charAt(i) == ':') {
                if (((i > 0) && mappings.charAt(i - 1) == ':')) {
                    continue;
                }
                pairCount++;
            }
        }
        pairCount++;

        int[][] mappingArray = new int[pairCount][2];
        int currentIndex = startIndex;
        try {
            for (int i = startIndex; i <= endIndex; i++) {
                if (mappings.charAt(i) == ':') {
                    if (((i > 0) && mappings.charAt(i - 1) == ':')) {
                        currentIndex = i + 1;
                        continue;
                    }
                    mappingArray[columnCount][1] =
                            Integer.parseInt(mappings.substring(currentIndex, i).trim());
                    columnCount++;
                    if (columnCount != atCount) {
                        throw new IllegalArgumentException();
                    }
                    currentIndex = i + 1;
                } else if (mappings.charAt(i) == '@') {
                    if ((i > 0) && mappings.charAt(i - 1) == '@') {
                        currentIndex = i + 1;
                        continue;
                    }
                    mappingArray[columnCount][0] =
                            Integer.parseInt(mappings.substring(currentIndex, i).trim());
                    atCount++;
                    if (atCount != columnCount + 1) {
                        throw new IllegalArgumentException();
                    }
                    currentIndex = i + 1;
                }
            }

            if (atCount != columnCount + 1 || atCount != pairCount) {
                throw new IllegalArgumentException();
            }
            mappingArray[columnCount][1] =
                    Integer.parseInt(mappings.substring(currentIndex, endIndex + 1).trim());
        } catch (IllegalArgumentException | IndexOutOfBoundsException e) {
            return Collections.emptyList();
        }
        List<FrameRateVelocityPoint> points = new ArrayList<>(pairCount);
        for (int i = 0; i < pairCount; i++) {
            points.add(new FrameRateVelocityPoint(mappingArray[i][0], mappingArray[i][1]));
        }
        points.sort(Comparator.comparingDouble(FrameRateVelocityPoint::getDpPerSecond));
        return points;
    }

    /** FrameRateVelocityData.getDefaultFrameRateVelocityMapping. */
    private static List<FrameRateVelocityPoint> getDefaultFrameRateVelocityMapping() {
        return java.util.Arrays.asList(
                new FrameRateVelocityPoint(60f, 0f),
                new FrameRateVelocityPoint(80f, 125f),
                new FrameRateVelocityPoint(120f, 300f));
    }

    /** FrameRateVelocityData.verifyFrameRateVelocityData, as a predicate. */
    private static boolean isValidFrameRateVelocityData(List<FrameRateVelocityPoint> sorted) {
        if (sorted == null || sorted.isEmpty()) return false;
        for (int i = 1; i < sorted.size(); i++) {
            FrameRateVelocityPoint prev = sorted.get(i - 1);
            FrameRateVelocityPoint curr = sorted.get(i);
            if (prev.getFramePerSecond() == curr.getFramePerSecond()
                    || prev.getDpPerSecond() == curr.getDpPerSecond()) {
                return false;
            } else if (prev.getFramePerSecond() > curr.getFramePerSecond()
                    || prev.getDpPerSecond() >= curr.getDpPerSecond()) {
                return false;
            }
        }
        return true;
    }

    // Wraps native int[] callers that may return null on JNI failure or
    // adjusts length when expected size is known.  Returns a non-null array
    // of length 0 when the input is null.
    private static int[] safeIntArray(int[] in, int expectedLen) {
        if (in == null) return (expectedLen > 0) ? new int[expectedLen] : new int[0];
        return in;
    }

    // OH display not ready yet (DMS still starting early in boot): the natives
    // throw IllegalStateException.  AOSP's DisplayManagerService is always up
    // before an app process starts, so this is a transient OH-side state: wait
    // for the real answer within a bound instead of inventing one, and fail
    // loudly if it never comes (SceneBoard_Window_Bridge_design.html 13 V7).
    // The former UnsatisfiedLinkError branches (hard-coded 720x1280 DisplayInfo)
    // are gone: a missing native means the bridge is not loaded, a configuration
    // error that must surface.
    private static final long DMS_READY_TIMEOUT_MS = 2000L;
    private static final long DMS_RETRY_INTERVAL_MS = 50L;

    private interface DmsQuery<T> {
        T run();
    }

    private static <T> T withDmsRetry(String what, DmsQuery<T> query) {
        final long deadline = android.os.SystemClock.uptimeMillis() + DMS_READY_TIMEOUT_MS;
        int attempts = 0;
        while (true) {
            try {
                T result = query.run();
                if (attempts > 0) {
                    AdapterLog.i(TAG, what + ": OH display answered after " + attempts + " retr"
                            + (attempts == 1 ? "y" : "ies"));
                }
                return result;
            } catch (IllegalStateException e) {
                attempts++;
                if (android.os.SystemClock.uptimeMillis() >= deadline) {
                    AdapterLog.e(TAG, what + ": OH display still unavailable after "
                            + DMS_READY_TIMEOUT_MS + " ms (" + attempts + " attempts)", e);
                    throw e;
                }
            }
            android.os.SystemClock.sleep(DMS_RETRY_INTERVAL_MS);
        }
    }

    /** [BRIDGED] HelloWorld only sees one display; return [0]. */
    @Override
    public int[] getDisplayIds(boolean includeDisabled) throws RemoteException {
        return new int[] { DEFAULT_DISPLAY_ID };
    }

    /** [BRIDGED] Stable display size (un-rotated physical size). */
    @Override
    public Point getStableDisplaySize() throws RemoteException {
        return withDmsRetry("getStableDisplaySize", () -> new Point(nativeWidth(), nativeHeight()));
    }

    /**
     * [BRIDGED] Display-change callbacks.  On Android, DMS in system_server
     * calls IDisplayManagerCallback.onDisplayEvent on every logical display
     * change; DisplayManagerGlobal turns that into DisplayListener callbacks
     * and (together with the cache_key.display_info nonce DMS bumps) refreshes
     * its cached DisplayInfo.  The OH source of the same fact is the Rosen
     * IDisplayListener the native side registers (display_manager_adapter_jni
     * .cpp): its OnCreate / OnChange / OnDestroy bump the nonce and then reach
     * onOhDisplayEvent below, which fans out to every callback registered here.
     */
    @Override
    public void registerCallback(IDisplayManagerCallback callback) throws RemoteException {
        if (callback == null) return;
        synchronized (mCallbacks) { mCallbacks.add(callback); }
    }

    @Override
    public void registerCallbackWithEventMask(IDisplayManagerCallback callback, long eventsMask)
            throws RemoteException {
        // The mask narrows which events the caller wants; DisplayManagerGlobal
        // itself filters by mask on receipt, so delivering the full set is
        // what DMS effectively does for an in-process callback.
        registerCallback(callback);
    }

    /**
     * Upcall from native on an OH IPC thread: the default display was
     * created / changed / destroyed.  {@code event} is already an Android
     * DisplayManagerGlobal.EVENT_DISPLAY_* value.  Only the default display
     * is modelled (getDisplayInfo answers id 0 only), so every OH display id
     * is reported as DEFAULT_DISPLAY_ID.  Dead callbacks are dropped.
     */
    static void onOhDisplayEvent(long ohDisplayId, int event) {
        DisplayManagerAdapter self = sInstance;
        if (self == null) return;
        IDisplayManagerCallback[] targets;
        synchronized (self.mCallbacks) {
            targets = self.mCallbacks.toArray(new IDisplayManagerCallback[0]);
        }
        AdapterLog.i(TAG, "onOhDisplayEvent ohDisplay=" + ohDisplayId + " event=" + event
                + " -> " + targets.length + " callback(s)");
        for (IDisplayManagerCallback cb : targets) {
            try {
                cb.onDisplayEvent(DEFAULT_DISPLAY_ID, event);
            } catch (RemoteException e) {
                synchronized (self.mCallbacks) { self.mCallbacks.remove(cb); }
                AdapterLog.w(TAG, "onDisplayEvent: callback dead, removed: " + e);
            }
        }
    }

    // ============================================================================
    // STUB methods — none of these are on HelloWorld TextView path.
    // Each returns a safe default; non-void methods return null/0/false.
    // ============================================================================

    @Override public boolean isUidPresentOnDisplay(int uid, int displayId) { return false; }
    @Override public void startWifiDisplayScan() {}
    @Override public void stopWifiDisplayScan() {}
    @Override public void connectWifiDisplay(String address) {}
    @Override public void disconnectWifiDisplay() {}
    @Override public void renameWifiDisplay(String address, String alias) {}
    @Override public void forgetWifiDisplay(String address) {}
    @Override public void pauseWifiDisplay() {}
    @Override public void resumeWifiDisplay() {}
    /**
     * AOSP 17 DisplayManagerService.getWifiDisplayStatusInternal (:1832-1838): without a
     * WifiDisplayAdapter (config_enableWifiDisplay false; this device has no Wi-Fi Display)
     * the answer is new WifiDisplayStatus() -- FEATURE_STATE_UNAVAILABLE, not scanning, not
     * connected, no displays (WifiDisplayStatus.java:101-104).  Never null: MediaRouter's
     * constructor calls getFeatureState() on it (MediaRouter.java:1487; Play Movies died on
     * the null).  R-ADP-058.
     */
    @Override public android.hardware.display.WifiDisplayStatus getWifiDisplayStatus() {
        return new android.hardware.display.WifiDisplayStatus();
    }
    @Override public void setUserDisabledHdrTypes(int[] userDisabledTypes) {}
    @Override public void setAreUserDisabledHdrTypesAllowed(boolean v) {}
    @Override public boolean areUserDisabledHdrTypesAllowed() { return false; }
    @Override public int[] getUserDisabledHdrTypes() { return new int[0]; }
    @Override public void overrideHdrTypes(int displayId, int[] modes) {}
    @Override public void requestColorMode(int displayId, int colorMode) {}
    @Override public int createVirtualDisplay(VirtualDisplayConfig c, IVirtualDisplayCallback cb,
            IMediaProjection projectionToken, String packageName) { return -1; }
    @Override public void resizeVirtualDisplay(IVirtualDisplayCallback token, int w, int h, int d) {}
    @Override public void setVirtualDisplaySurface(IVirtualDisplayCallback token, Surface s) {}
    @Override public void releaseVirtualDisplay(IVirtualDisplayCallback token) {}
    // setVirtualDisplayState was removed in AOSP 17.
    @Override public void setBrightnessConfigurationForUser(BrightnessConfiguration c, int u, String p) {}
    @Override public void setBrightnessConfigurationForDisplay(BrightnessConfiguration c, String id, int u, String p) {}
    @Override public BrightnessConfiguration getBrightnessConfigurationForDisplay(String id, int u) { return null; }
    @Override public BrightnessConfiguration getBrightnessConfigurationForUser(int u) { return null; }
    @Override public BrightnessConfiguration getDefaultBrightnessConfiguration() { return null; }
    @Override public boolean isMinimalPostProcessingRequested(int displayId) { return false; }
    @Override public void setTemporaryBrightness(int displayId, float brightness) {}
    @Override public void setBrightness(int displayId, float brightness) {}
    @Override public float getBrightness(int displayId) { return 0.5f; }
    @Override public void setTemporaryAutoBrightnessAdjustment(float a) {}
    @Override public Curve getMinimumBrightnessCurve() { return null; }
    @Override public BrightnessInfo getBrightnessInfo(int displayId) { return null; }
    @Override public ParceledListSlice getBrightnessEvents(String callingPackage) { return ParceledListSlice.emptyList(); }
    @Override public ParceledListSlice getAmbientBrightnessStats() { return ParceledListSlice.emptyList(); }
    @Override public int getPreferredWideGamutColorSpaceId() { return 0; }
    // AOSP 17 adds storeMode; behaviour unchanged.
    @Override public void setUserPreferredDisplayMode(int displayId, Display.Mode m, boolean storeMode) {}
    @Override public Display.Mode getUserPreferredDisplayMode(int displayId) { return null; }
    @Override public Display.Mode getSystemPreferredDisplayMode(int displayId) { return null; }
    @Override public void setHdrConversionMode(HdrConversionMode m) {}
    @Override public HdrConversionMode getHdrConversionModeSetting() { return null; }
    @Override public HdrConversionMode getHdrConversionMode() { return null; }
    @Override public int[] getSupportedHdrOutputTypes() { return new int[0]; }
    @Override public void setShouldAlwaysRespectAppRequestedMode(boolean enabled) {}
    @Override public boolean shouldAlwaysRespectAppRequestedMode() { return false; }
    @Override public void setRefreshRateSwitchingType(int newValue) {}
    @Override public int getRefreshRateSwitchingType() { return 0; }
    @Override public DisplayDecorationSupport getDisplayDecorationSupport(int displayId) { return null; }
    @Override public void setDisplayIdToMirror(IBinder token, int displayId) {}
    @Override public OverlayProperties getOverlaySupport() { return null; }

    // =====================================================================
    // AOSP 17 additions, one explicit method each (R-031; Window_Lifecycle
    // design 4.5).  AdapterLog vocabulary per R-029.
    // =====================================================================

    /** getHighestHdrSdrRatio (public Display API) - the panel has no HDR: 1.0. */
    @Override public float getHighestHdrSdrRatio(int displayId) { return 1.0f; }

    /** getDisplayTopology (public API) - a single display; AOSP answers null when
     *  display topology is not in use. */
    @Override public android.hardware.display.DisplayTopology getDisplayTopology() { return null; }

    /**
     * [PARTIAL] getBrightnessByUnit - derived from getBrightness(), which is a
     * legacy constant (0.5) without an OH brightness source; percentage is that
     * value x 100, nits are not known.
     */
    @Override public float getBrightnessByUnit(int displayId, int unit) {
        float b = getBrightness(displayId);
        AdapterLog.partial(TAG, "getBrightnessByUnit unit=" + unit + " <- getBrightness()=" + b
                + " (legacy constant, no OH brightness source)");
        return unit == android.hardware.display.DisplayManager.BRIGHTNESS_UNIT_PERCENTAGE ? b * 100f : b;
    }

    /** [NO-EQUIV] getConnectionPreference - no external displays: ASK (default). */
    @Override public int getConnectionPreference(String uniqueId) {
        AdapterLog.noEquiv(TAG, "getConnectionPreference - no external displays -> ASK");
        return android.hardware.display.DisplayManager.EXTERNAL_DISPLAY_CONNECTION_PREFERENCE_ASK;
    }

    /** [NO-EQUIV] setVirtualDisplayRotation - virtual displays are not bridged. */
    @Override public void setVirtualDisplayRotation(IVirtualDisplayCallback token, int rotation) {
        AdapterLog.noEquiv(TAG, "setVirtualDisplayRotation - virtual displays not bridged");
    }

    /** [NO-EQUIV] setBrightnessByUnit - WRITE_SETTINGS can be user-granted, but
     *  there is no OH brightness-write bridge. */
    @Override public void setBrightnessByUnit(int displayId, float value, int unit) {
        AdapterLog.noEquiv(TAG, "setBrightnessByUnit - no OH brightness-write bridge");
    }

    // ---- [SYSTEM]: signature / privileged permission in DisplayManagerService ----
    @Override public boolean setTemporaryBrightnessMode(int displayId, int brightnessMode) {
        throw AdapterLog.systemOnly(TAG, "setTemporaryBrightnessMode");  // AOSP requires CONFIGURE_DISPLAY_BRIGHTNESS
    }
    @Override public void resetUserPreferredDisplayMode(int displayId) {
        throw AdapterLog.systemOnly(TAG, "resetUserPreferredDisplayMode");  // AOSP requires MODIFY_USER_PREFERRED_DISPLAY_MODE
    }
    @Override public void enableConnectedDisplay(int displayId) {
        throw AdapterLog.systemOnly(TAG, "enableConnectedDisplay");  // AOSP requires MANAGE_DISPLAYS
    }
    @Override public void disableConnectedDisplay(int displayId) {
        throw AdapterLog.systemOnly(TAG, "disableConnectedDisplay");  // AOSP requires MANAGE_DISPLAYS
    }
    @Override public boolean requestDisplayPower(int displayId, int state) {
        throw AdapterLog.systemOnly(TAG, "requestDisplayPower");  // AOSP requires MANAGE_DISPLAYS
    }
    @Override public void setConnectionPreference(String uniqueId, int preference) {
        throw AdapterLog.systemOnly(TAG, "setConnectionPreference");  // AOSP requires MANAGE_DISPLAYS
    }
    @Override public void setUserPreferredHdrMode(int displayId, int preference) {
        throw AdapterLog.systemOnly(TAG, "setUserPreferredHdrMode");  // AOSP requires MANAGE_DISPLAYS
    }
    @Override public int getUserPreferredHdrMode(int displayId) {
        throw AdapterLog.systemOnly(TAG, "getUserPreferredHdrMode");  // AOSP requires MANAGE_DISPLAYS
    }
    @Override public void requestDisplayModes(IBinder token, int displayId, int[] modeIds) {
        throw AdapterLog.systemOnly(TAG, "requestDisplayModes");  // AOSP requires RESTRICT_DISPLAY_MODES
    }
    @Override public float[] getDozeBrightnessSensorValueToBrightness(int displayId) {
        throw AdapterLog.systemOnly(TAG, "getDozeBrightnessSensorValueToBrightness");  // AOSP requires CONTROL_DISPLAY_BRIGHTNESS
    }
    @Override public float getDefaultDozeBrightness(int displayId) {
        throw AdapterLog.systemOnly(TAG, "getDefaultDozeBrightness");  // AOSP requires CONTROL_DISPLAY_BRIGHTNESS
    }
    @Override public void setDisplayTopology(android.hardware.display.DisplayTopology topology) {
        throw AdapterLog.systemOnly(TAG, "setDisplayTopology");  // AOSP requires MANAGE_DISPLAYS
    }
}
