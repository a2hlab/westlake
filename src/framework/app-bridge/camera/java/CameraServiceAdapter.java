/*
 * CameraServiceAdapter.java
 *
 * Android ICameraService ("media.camera") -> OpenHarmony camera_service (SA 3008).
 *
 * camera2 reaches the camera service through a JAVA binder: CameraManager's
 * internal CameraManagerGlobal looks up "media.camera" via ServiceManager and
 * casts it with ICameraService.Stub.asInterface.  Because this object is a
 * LOCAL Binder, asInterface returns it directly (queryLocalInterface) and no
 * Parcel is involved: CameraMetadataNative, CaptureRequest and
 * OutputConfiguration cross as plain Java objects.
 *
 * Stage C-1 scope (design core-service/camera_adapter_design.html ch9):
 * enumeration + characteristics only.  Everything a camera2 App needs to
 * answer "which cameras exist and what can they do".  Device open / session /
 * streams (C-2, C-3) are NOT implemented here yet and report the Android-side
 * error contract instead of pretending to work.
 *
 * Error contract (design I-7): every failure leaves this class as a
 * ServiceSpecificException carrying an ICameraService.ERROR_* code.  A plain
 * RuntimeException would be turned into IllegalStateException by
 * CameraManager and would take the App down.  For the same reason the
 * system-only methods added in AOSP 17 answer ERROR_PERMISSION_DENIED (what
 * CameraService returns) rather than throwing SecurityException.
 *
 * AOSP 17 (R-035): most entry points now take AttributionSourceState +
 * devicePolicy, and CameraCompatibilityInfo replaces overrideToPortrait.  The
 * compat info is not applied (this adapter never did rotate/crop overrides --
 * PARTIAL, registered in the design doc); devicePolicy is ignored (one device).
 */
package adapter.camera;

import android.content.AttributionSourceState;
import android.content.res.CameraCompatibilityInfo;
import android.hardware.CameraInfo;
import android.hardware.CameraStatus;
import android.hardware.ICameraService;
import android.hardware.ICameraServiceListener;
import android.hardware.camera2.impl.CameraMetadataNative;
import android.os.IBinder;
import android.os.RemoteException;
import android.os.ServiceSpecificException;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

import adapter.core.AdapterLog;

public class CameraServiceAdapter extends ICameraService.Stub {

    private static final String TAG = "OH_CameraAdapter";


    private static CameraServiceAdapter sInstance;

    /** Registered camera2 listeners (CameraManagerGlobal is one of them). */
    private final CopyOnWriteArrayList<ICameraServiceListener> mListeners =
            new CopyOnWriteArrayList<>();

    /** Cached camera id list, filled on first query from OH GetCameras. */
    private String[] mCameraIds;

    private CameraServiceAdapter() {
        AdapterLog.i(TAG, "CameraServiceAdapter created (stage C-1: enumeration + characteristics)");
    }

    /** Entry point used by OHServiceManager's reflective route for "media.camera". */
    public static synchronized CameraServiceAdapter getInstance() {
        if (sInstance == null) {
            sInstance = new CameraServiceAdapter();
        }
        return sInstance;
    }

    // ========================================================================
    // Camera enumeration
    // ========================================================================

    /**
     * Ids as OH reports them.  OH camera ids are opaque strings; Android's
     * camera2 API is equally string-based, so they pass through unchanged.
     * The legacy API's integer index is the position in this array.
     */
    private synchronized String[] cameraIds() {
        if (mCameraIds == null) {
            String[] ids = nativeCamList();
            mCameraIds = (ids == null) ? new String[0] : ids;
            AdapterLog.bridged(TAG, "cameraIds -> " + mCameraIds.length + " camera(s)");
        }
        return mCameraIds;
    }

    @Override
    public int getNumberOfCameras(int type, AttributionSourceState clientAttribution,
            int devicePolicy) throws RemoteException {
        int n = cameraIds().length;
        AdapterLog.bridged(TAG, "getNumberOfCameras type=" + type + " -> " + n);
        return n;
    }

    @Override
    public CameraInfo getCameraInfo(int cameraId, CameraCompatibilityInfo compatInfo,
            AttributionSourceState clientAttribution, int devicePolicy)
            throws RemoteException {
        String[] ids = cameraIds();
        if (cameraId < 0 || cameraId >= ids.length) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "no camera at index " + cameraId);
        }
        CameraCharacteristicsBuilder.Ability ability = ability(ids[cameraId]);
        CameraInfo info = new CameraInfo();
        // Legacy CameraInfo.facing numbering is the inverse of camera2's
        // LENS_FACING, so it comes from legacyFacing(), not facing().
        info.info.facing = ability.legacyFacing();
        info.info.orientation = ability.sensorOrientation;
        AdapterLog.bridged(TAG, "getCameraInfo " + cameraId + " -> legacyFacing="
                + ability.legacyFacing() + " orientation=" + ability.sensorOrientation);
        return info;
    }

    @Override
    public CameraStatus[] addListener(ICameraServiceListener listener) throws RemoteException {
        if (listener != null && !mListeners.contains(listener)) {
            mListeners.add(listener);
        }
        String[] ids = cameraIds();
        List<CameraStatus> out = new ArrayList<>(ids.length);
        for (String id : ids) {
            CameraStatus s = new CameraStatus();
            s.cameraId = id;
            s.status = ICameraServiceListener.STATUS_PRESENT;
            s.unavailablePhysicalCameras = new String[0];
            s.clientPackage = "";
            out.add(s);
        }
        AdapterLog.bridged(TAG, "addListener -> " + out.size() + " status entr(ies)");
        return out.toArray(new CameraStatus[0]);
    }

    @Override
    public void removeListener(ICameraServiceListener listener) throws RemoteException {
        mListeners.remove(listener);
        AdapterLog.bridged(TAG, "removeListener");
    }

    @Override
    public CameraMetadataNative getCameraCharacteristics(String cameraId, int targetSdkVersion,
            CameraCompatibilityInfo compatInfo, AttributionSourceState clientAttribution,
            int devicePolicy) throws RemoteException {
        CameraCharacteristicsBuilder.Ability ability = ability(cameraId);
        CameraMetadataNative meta = CameraCharacteristicsBuilder.build(ability);
        AdapterLog.bridged(TAG, "getCameraCharacteristics " + cameraId
                + " -> entries=" + meta.getEntryCount());
        return meta;
    }

    // supportsCameraApi was removed in AOSP 17.

    // ========================================================================
    // Not in stage C-1: honest errors, never a faked success
    // ========================================================================

    @Override
    public android.hardware.camera2.ICameraDeviceUser connectDevice(
            android.hardware.camera2.ICameraDeviceCallbacks callbacks, String cameraId,
            int oomScoreOffset, int targetSdkVersion, CameraCompatibilityInfo compatInfo,
            AttributionSourceState clientAttribution, int devicePolicy, boolean sharedMode)
            throws RemoteException {
        // Stage C-2a: OH CreateCameraDevice + SetCallback + Open, then a capture
        // session on demand.  The characteristics are handed to the device object
        // because CameraDeviceImpl asks it (getCameraInfo) rather than asking the
        // service again.
        if (callbacks == null) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "null callbacks");
        }
        if (sharedMode) {
            // Only the @SystemApi CameraManager.openSharedCamera asks for this.
            // OH has no multi-client shared camera mode.
            AdapterLog.noEquiv(TAG, "connectDevice sharedMode -> ERROR_ILLEGAL_ARGUMENT");
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "shared camera mode not supported");
        }
        String opPackageName = clientAttribution != null ? clientAttribution.packageName : null;
        CameraMetadataNative characteristics =
                CameraCharacteristicsBuilder.build(ability(cameraId));
        CameraDeviceUserAdapter device =
                CameraDeviceUserAdapter.open(cameraId, callbacks, characteristics);
        AdapterLog.bridged(TAG, "connectDevice " + cameraId + " for "
                + opPackageName + " -> opened");
        return device;
    }

    @Override
    public android.hardware.ICamera connect(android.hardware.ICameraClient client, int cameraId,
            int targetSdkVersion, CameraCompatibilityInfo compatInfo, boolean forceSlowJpegMode,
            AttributionSourceState clientAttribution, int devicePolicy) throws RemoteException {
        // Legacy API1 over the Java face; the real legacy path is native and is
        // stage C-4.  ERROR_DEPRECATED_HAL is what AOSP returns for a camera
        // that cannot serve API1.
        AdapterLog.partial(TAG, "connect (legacy API1) -> ERROR_DEPRECATED_HAL (stage C-4)");
        throw new ServiceSpecificException(ICameraService.ERROR_DEPRECATED_HAL,
                "legacy camera API not implemented yet (stage C-4)");
    }

    @Override
    public android.hardware.camera2.params.VendorTagDescriptor getCameraVendorTagDescriptor()
            throws RemoteException {
        // AOSP treats ERROR_DISCONNECTED here as "this build has no vendor tags"
        // and clears the global descriptor without failing the connection
        // (CameraMetadataNative.setupGlobalVendorTagDescriptor).  That is the
        // truthful answer: OH vendor tags are not reachable from this process.
        throw new ServiceSpecificException(ICameraService.ERROR_DISCONNECTED,
                "no vendor tag descriptor");
    }

    @Override
    public android.hardware.camera2.params.VendorTagDescriptorCache getCameraVendorTagCache()
            throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_DISCONNECTED,
                "no vendor tag cache");
    }

    @Override
    public android.hardware.camera2.utils.ConcurrentCameraIdCombination[] getConcurrentCameraIds()
            throws RemoteException {
        // OH has its own concurrent-camera model; nothing is claimed here, and
        // an empty array is a valid Android answer (no concurrent combinations).
        return new android.hardware.camera2.utils.ConcurrentCameraIdCombination[0];
    }

    @Override
    public boolean isConcurrentSessionConfigurationSupported(
            android.hardware.camera2.utils.CameraIdAndSessionConfiguration[] sessions,
            int targetSdkVersion, AttributionSourceState clientAttribution, int devicePolicy)
            throws RemoteException {
        return false;
    }

    @Override
    public String getLegacyParameters(int cameraId) throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_DEPRECATED_HAL,
                "no legacy parameters");
    }

    @Override
    public boolean isHiddenPhysicalCamera(String cameraId) throws RemoteException {
        return false;
    }

    @Override
    public android.hardware.camera2.ICameraInjectionSession injectCamera(String packageName,
            String internalCamId, String externalCamId,
            android.hardware.camera2.ICameraInjectionCallback cameraInjectionCallback)
            throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "camera injection not supported");
    }

    @Override
    public void setTorchMode(String cameraId, boolean enabled, IBinder clientBinder,
            AttributionSourceState clientAttribution, int devicePolicy) throws RemoteException {
        // OH SetTorchLevel / GetTorchStatus is stage C-5; FLASH_INFO_AVAILABLE
        // is false until then, so a conforming App does not reach this.
        AdapterLog.partial(TAG, "setTorchMode -> ERROR_ILLEGAL_ARGUMENT (stage C-5)");
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "torch not implemented yet (stage C-5)");
    }

    @Override
    public void turnOnTorchWithStrengthLevel(String cameraId, int strengthLevel,
            IBinder clientBinder, AttributionSourceState clientAttribution, int devicePolicy)
            throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "torch strength not implemented yet (stage C-5)");
    }

    @Override
    public int getTorchStrengthLevel(String cameraId, AttributionSourceState clientAttribution,
            int devicePolicy) throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "torch strength not implemented yet (stage C-5)");
    }

    @Override
    public void notifySystemEvent(int eventId, int[] args) throws RemoteException {
        // System-server-only call (device state / user switch).  Nothing on the
        // OH side consumes it; recorded so the call is countable.
        AdapterLog.partial(TAG, "notifySystemEvent " + eventId + " (no OH consumer)");
    }

    @Override
    public void notifyDisplayConfigurationChange() throws RemoteException {
        AdapterLog.partial(TAG, "notifyDisplayConfigurationChange (no OH consumer)");
    }

    @Override
    public void notifyDeviceStateChange(long newState) throws RemoteException {
        AdapterLog.partial(TAG, "notifyDeviceStateChange " + newState + " (no OH consumer)");
    }

    @Override
    public String reportExtensionSessionStats(
            android.hardware.CameraExtensionSessionStats stats) throws RemoteException {
        // Extension sessions are not offered (characteristics do not advertise
        // them), so there is no key to report against.
        return "";
    }

    // ========================================================================
    // AOSP 17 additions (R-035)
    // ========================================================================

    /** [SYSTEM] warmUp - @hide, caller needs WARM_UP_CAMERA. */
    @Override
    public void warmUp(String cameraId, AttributionSourceState clientAttribution,
            int devicePolicy) throws RemoteException {
        AdapterLog.w(TAG, "[SYSTEM] warmUp -- rejecting unprivileged caller");
        throw new ServiceSpecificException(ICameraService.ERROR_PERMISSION_DENIED,
                "warmUp requires WARM_UP_CAMERA");
    }

    /** [SYSTEM] injectSessionParams - @hide, caller needs CAMERA_INJECT_EXTERNAL_CAMERA. */
    @Override
    public void injectSessionParams(String cameraId, CameraMetadataNative sessionParams)
            throws RemoteException {
        AdapterLog.w(TAG, "[SYSTEM] injectSessionParams -- rejecting unprivileged caller");
        throw new ServiceSpecificException(ICameraService.ERROR_PERMISSION_DENIED,
                "injectSessionParams requires CAMERA_INJECT_EXTERNAL_CAMERA");
    }

    // The three CameraDeviceSetup back ends.  CameraManager only hands out a
    // CameraDeviceSetup when the characteristics advertise
    // INFO_SESSION_CONFIGURATION_QUERY_VERSION, which CameraCharacteristicsBuilder
    // does not, so a conforming App never gets here.  OH has the camera; this
    // query surface is simply not built yet (DEFERRED).

    @Override
    public CameraMetadataNative createDefaultRequest(String cameraId, int templateId,
            AttributionSourceState clientAttribution, int devicePolicy) throws RemoteException {
        throw deviceSetupNotBuilt("createDefaultRequest");
    }

    @Override
    public boolean isSessionConfigurationWithParametersSupported(String cameraId,
            int targetSdkVersion, android.hardware.camera2.params.SessionConfiguration config,
            AttributionSourceState clientAttribution, int devicePolicy) throws RemoteException {
        throw deviceSetupNotBuilt("isSessionConfigurationWithParametersSupported");
    }

    @Override
    public CameraMetadataNative getSessionCharacteristics(String cameraId, int targetSdkVersion,
            CameraCompatibilityInfo compatInfo,
            android.hardware.camera2.params.SessionConfiguration sessionConfig,
            AttributionSourceState clientAttribution, int devicePolicy) throws RemoteException {
        throw deviceSetupNotBuilt("getSessionCharacteristics");
    }

    private static ServiceSpecificException deviceSetupNotBuilt(String method) {
        AdapterLog.deferred(TAG, method + " -> ERROR_INVALID_OPERATION "
                + "(CameraDeviceSetup query surface not built; not advertised)");
        return new ServiceSpecificException(ICameraService.ERROR_INVALID_OPERATION,
                method + ": session configuration query not supported");
    }

    // ========================================================================
    // OH ability fetch
    // ========================================================================

    private CameraCharacteristicsBuilder.Ability ability(String cameraId) {
        if (cameraId == null) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "null cameraId");
        }
        String json = nativeCamAbility(cameraId);
        if (json == null || json.isEmpty()) {
            throw new ServiceSpecificException(ICameraService.ERROR_DISCONNECTED,
                    "no ability for camera " + cameraId);
        }
        return CameraCharacteristicsBuilder.parse(cameraId, json);
    }

    // ========================================================================
    // Natives (short names per project convention; C++ side: cam_list / cam_ability)
    // ========================================================================

    /** OH ICameraService.GetCameraIds — camera ids in OH order. */
    static native String[] nativeCamList();

    /**
     * OH ICameraService.GetCameraAbility — the camera's OHOS_* metadata,
     * flattened to the JSON shape CameraCharacteristicsBuilder consumes
     * (tag translation happens in camera/jni/oh_camera_metadata.cpp).
     */
    static native String nativeCamAbility(String cameraId);
}
