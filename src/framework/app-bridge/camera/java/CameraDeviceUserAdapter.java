/*
 * CameraDeviceUserAdapter.java
 *
 * Android ICameraDeviceUser (one opened camera) -> OH camera device + capture
 * session + preview stream.  Stage C-2a: preview.
 *
 * Why the Android session state machine lives here rather than in native: what
 * CameraDeviceImpl expects back (onConfigured via a successful endConfigure,
 * onCaptureStarted / onCaptureCompleted from the callbacks, onReady from
 * onDeviceIdle, a SubmitInfo whose requestId it then cancels) is an Android
 * contract, and it is cheaper to honour it where those types exist.  The native
 * side (camera/jni/oh_camera_session.cpp) owns the OH objects and their
 * lifetime.
 *
 * Local Binder, so CaptureRequest / OutputConfiguration / CameraMetadataNative
 * arrive as Java objects with no Parcel in between.
 *
 * Design: doc/design/core-service/camera_adapter_design.html §5.3 / §6.4.
 */
package adapter.camera;

import android.hardware.ICameraService;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.CaptureResult;
import android.hardware.camera2.ICameraDeviceCallbacks;
import android.hardware.camera2.ICameraDeviceUser;
import android.hardware.camera2.impl.CameraMetadataNative;
import android.hardware.camera2.impl.CaptureResultExtras;
import android.hardware.camera2.params.OutputConfiguration;
import android.hardware.camera2.params.SessionConfiguration;
import android.hardware.camera2.utils.SubmitInfo;
import android.hardware.camera2.utils.SurfaceUtils;
import android.os.RemoteException;
import android.os.ServiceSpecificException;
import android.util.Size;
import android.view.Surface;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import adapter.core.AdapterLog;

class CameraDeviceUserAdapter extends ICameraDeviceUser.Stub {

    private static final String TAG = "OH_CameraDevAdapter";

    /** OH SceneMode.CAPTURE — the normal photo/preview mode (camera_types.h). */
    private static final int OH_SCENE_MODE_CAPTURE = 1;

    /** Android HAL formats as they appear in the stream configuration arrays. */
    private static final int HAL_FORMAT_BLOB = 0x21;
    private static final int HAL_FORMAT_IMPLEMENTATION_DEFINED = 0x22;

    /** CameraCaptureSession.CaptureCallback.NO_FRAMES_CAPTURED. */
    private static final long NO_FRAMES_CAPTURED = -1L;

    /** Live devices by native handle, so the static callbacks can find one. */
    private static final Map<Long, CameraDeviceUserAdapter> sByHandle = new HashMap<>();

    private final String mCameraId;
    private final ICameraDeviceCallbacks mCallbacks;
    private final CameraMetadataNative mCharacteristics;

    private long mHandle;                       // native CamDevice*
    private final Map<Integer, Surface> mStreams = new HashMap<>();
    private boolean mConfiguring;
    private int mNextRequestId = 0;
    private int mRepeatingRequestId = -1;
    private long mFrameNumber = 0;
    private boolean mIdle = true;
    private boolean mIgnoredKeysReported;

    private CameraDeviceUserAdapter(String cameraId, ICameraDeviceCallbacks callbacks,
            CameraMetadataNative characteristics, long handle) {
        mCameraId = cameraId;
        mCallbacks = callbacks;
        mCharacteristics = characteristics;
        mHandle = handle;
    }

    /**
     * Open the camera and build the adapter, or throw the Android-side error the
     * App expects.  Called by CameraServiceAdapter.connectDevice.
     */
    static CameraDeviceUserAdapter open(String cameraId, ICameraDeviceCallbacks callbacks,
            CameraMetadataNative characteristics) {
        long handle;
        try {
            handle = nativeOpen(cameraId);
        } catch (UnsatisfiedLinkError e) {
            AdapterLog.e(TAG, "camera natives unavailable: " + e);
            throw new ServiceSpecificException(ICameraService.ERROR_DISCONNECTED,
                    "camera natives unavailable");
        }
        if (handle == 0) {
            // OH refused the open: either another client holds the device or the
            // caller lacks ohos.permission.CAMERA.  ERROR_CAMERA_IN_USE is the
            // closest Android code and is one CameraDevice.StateCallback maps to
            // ERROR_CAMERA_IN_USE rather than a crash.
            AdapterLog.w(TAG, "open(" + cameraId + ") refused by OH");
            throw new ServiceSpecificException(ICameraService.ERROR_CAMERA_IN_USE,
                    "OH camera_service refused to open " + cameraId);
        }
        CameraDeviceUserAdapter dev =
                new CameraDeviceUserAdapter(cameraId, callbacks, characteristics, handle);
        synchronized (sByHandle) {
            sByHandle.put(handle, dev);
        }
        AdapterLog.bridged(TAG, "open " + cameraId + " -> handle=0x" + Long.toHexString(handle));
        return dev;
    }

    // ========================================================================
    // Configuration
    // ========================================================================

    @Override
    public void beginConfigure() throws RemoteException {
        requireOpen();
        int rc = nativeSessNew(mHandle, OH_SCENE_MODE_CAPTURE);
        if (rc != 0) {
            throw ohError(rc, "CreateCaptureSession");
        }
        rc = nativeSessCfg(mHandle);
        if (rc != 0) {
            throw ohError(rc, "BeginConfig");
        }
        mConfiguring = true;
        AdapterLog.bridged(TAG, "beginConfigure");
    }

    @Override
    public int createStream(OutputConfiguration outputConfiguration) throws RemoteException {
        requireOpen();
        if (outputConfiguration == null) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "null OutputConfiguration");
        }
        Surface surface = outputConfiguration.getSurface();
        if (surface == null) {
            // A deferred OutputConfiguration (surface set later via
            // finalizeOutputConfigurations).  OH has AddDeferredSurface for
            // this; it is not part of C-2a, so say so instead of half-doing it.
            AdapterLog.partial(TAG, "createStream: deferred surface not supported in this stage");
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "deferred surfaces not supported yet");
        }
        long nativeSurface = nativeObjectOf(surface);
        if (nativeSurface == 0) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "Surface has no native object");
        }
        Size size = surfaceSize(surface);
        int format = surfaceFormat(surface);
        int streamId = nativeStreamNew(mHandle, nativeSurface, format,
                size.getWidth(), size.getHeight());
        if (streamId < 0) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "OH refused a " + size + " stream in format 0x" + Integer.toHexString(format));
        }
        mStreams.put(streamId, surface);
        AdapterLog.bridged(TAG, "createStream -> id=" + streamId + " " + size
                + " format=0x" + Integer.toHexString(format));
        return streamId;
    }

    @Override
    public int[] endConfigure(int operatingMode, CameraMetadataNative sessionParams,
            long startTimeMs) throws RemoteException {
        requireOpen();
        if (operatingMode != 0) {
            // 0 == NORMAL_MODE.  CONSTRAINED_HIGH_SPEED and vendor modes have no
            // mapping (design §9.3); refusing is what lets the App fall back.
            AdapterLog.partial(TAG, "endConfigure: operatingMode " + operatingMode
                    + " has no OH mapping, only NORMAL is served");
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "operatingMode " + operatingMode + " not supported");
        }
        if (sessionParams != null && !sessionParams.isEmpty()) {
            AdapterLog.partial(TAG, "endConfigure: session parameters ignored in this stage");
        }
        int rc = nativeSessCommit(mHandle);
        if (rc != 0) {
            throw ohError(rc, "CommitConfig");
        }
        mConfiguring = false;
        AdapterLog.bridged(TAG, "endConfigure: " + mStreams.size() + " stream(s) committed");
        return new int[0];   // no offline streams
    }

    @Override
    public void deleteStream(int streamId) throws RemoteException {
        requireOpen();
        int rc = nativeStreamFree(mHandle, streamId);
        mStreams.remove(streamId);
        if (rc != 0) {
            AdapterLog.w(TAG, "deleteStream(" + streamId + ") rc=" + rc);
        }
    }

    // ========================================================================
    // Requests
    // ========================================================================

    @Override
    public SubmitInfo submitRequest(CaptureRequest request, boolean streaming)
            throws RemoteException {
        return submitRequestList(new CaptureRequest[] { request }, streaming);
    }

    @Override
    public SubmitInfo submitRequestList(CaptureRequest[] requestList, boolean streaming)
            throws RemoteException {
        requireOpen();
        if (requestList == null || requestList.length == 0) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "empty request list");
        }
        if (!streaming) {
            // Single capture belongs to the JPEG stream and lands with C-3.
            AdapterLog.partial(TAG, "submitRequest(single) not served in this stage"
                    + " (still capture is stage C-3)");
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "single capture not supported yet");
        }
        if (requestList.length > 1) {
            AdapterLog.partial(TAG, "submitRequestList: burst of " + requestList.length
                    + " reduced to the first request (OH repeats one setting)");
        }
        reportIgnoredRequestKeysOnce(requestList[0]);

        // Only the session is started.  OH's HCaptureSession::Start already
        // starts the repeat streams (it calls HStreamOperator::StartPreviewStream),
        // so starting each stream again is a no-op the service rejects:
        // HStreamRepeat::Start returns CAMERA_INVALID_STATE (10, "Already
        // started with captureID") -- measured 2026-09-23, preview ran fine and
        // the only symptom was a permanent fake failure in the log.  The
        // per-stream natives stay for the "session already running, stream added
        // later" case; the repeating path does not use them.
        int rc = nativeSessStart(mHandle);
        if (rc != 0) {
            throw ohError(rc, "session Start");
        }
        mRepeatingRequestId = mNextRequestId++;
        mIdle = false;
        AdapterLog.bridged(TAG, "submitRequestList(repeating) -> requestId="
                + mRepeatingRequestId);
        return new SubmitInfo(mRepeatingRequestId, NO_FRAMES_CAPTURED);
    }

    @Override
    public long cancelRequest(int requestId) throws RemoteException {
        requireOpen();
        if (requestId != mRepeatingRequestId) {
            AdapterLog.w(TAG, "cancelRequest(" + requestId + ") but repeating is "
                    + mRepeatingRequestId);
        }
        stopRepeatingInternal();
        return mFrameNumber;
    }

    @Override
    public void waitUntilIdle() throws RemoteException {
        requireOpen();
        if (mRepeatingRequestId >= 0) {
            // Same contract as cameraserver: the caller must stop the repeating
            // request first.  Silently stopping it here would hide an App bug.
            throw new ServiceSpecificException(ICameraService.ERROR_INVALID_OPERATION,
                    "active repeating request " + mRepeatingRequestId);
        }
        AdapterLog.bridged(TAG, "waitUntilIdle (no in-flight request)");
    }

    @Override
    public long flush() throws RemoteException {
        requireOpen();
        stopRepeatingInternal();
        AdapterLog.bridged(TAG, "flush -> lastFrameNumber=" + mFrameNumber);
        return mFrameNumber;
    }

    @Override
    public CameraMetadataNative createDefaultRequest(int templateId) throws RemoteException {
        // The template describes intent; OH carries no per-request metadata in
        // this stage, so what matters is that the App gets a request object with
        // the intent and the target FPS range it can read back.
        CameraMetadataNative m = new CameraMetadataNative();
        m.set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_AUTO);
        m.set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_ON);
        m.set(CaptureRequest.CONTROL_AF_MODE, afModeForTemplate(templateId));
        m.set(CaptureRequest.CONTROL_AWB_MODE, CameraMetadata.CONTROL_AWB_MODE_AUTO);
        m.set(CaptureRequest.CONTROL_CAPTURE_INTENT, intentForTemplate(templateId));
        AdapterLog.bridged(TAG, "createDefaultRequest(template=" + templateId + ")");
        return m;
    }

    @Override
    public CameraMetadataNative getCameraInfo() throws RemoteException {
        return mCharacteristics;
    }

    @Override
    public void disconnect() throws RemoteException {
        if (mHandle == 0) {
            return;
        }
        long handle = mHandle;
        mHandle = 0;
        synchronized (sByHandle) {
            sByHandle.remove(handle);
        }
        mStreams.clear();
        mRepeatingRequestId = -1;
        nativeClose(handle);
        AdapterLog.bridged(TAG, "disconnect " + mCameraId);
    }

    // ========================================================================
    // Not served in this stage — honest errors, never a faked success
    // ========================================================================

    @Override
    public boolean isSessionConfigurationSupported(SessionConfiguration sessionConfiguration)
            throws RemoteException {
        // Answered from what this bridge advertises rather than from OH: every
        // configuration we accept is one built out of the streams in
        // SCALER_AVAILABLE_STREAM_CONFIGURATIONS, and that is what the App has.
        return sessionConfiguration != null
                && sessionConfiguration.getSessionType() == SessionConfiguration.SESSION_REGULAR;
    }

    @Override
    public int createInputStream(int width, int height, int format, boolean isMultiResolution)
            throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "reprocessing has no OH counterpart");
    }

    @Override
    public Surface getInputSurface() throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "reprocessing has no OH counterpart");
    }

    @Override
    public void prepare(int streamId) throws RemoteException {
        // OH allocates stream buffers at CommitConfig, so the stream is already
        // as prepared as it gets.  Android allows answering immediately.
        notifyPrepared(streamId);
    }

    @Override
    public void prepare2(int maxCount, int streamId) throws RemoteException {
        notifyPrepared(streamId);
    }

    @Override
    public void tearDown(int streamId) throws RemoteException {
        AdapterLog.partial(TAG, "tearDown(" + streamId + "): OH has no buffer-release hint");
    }

    @Override
    public void updateOutputConfiguration(int streamId, OutputConfiguration outputConfiguration)
            throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "output reconfiguration not supported yet");
    }

    // ========================================================================
    // AOSP 17 additions (R-035)
    // ========================================================================

    /**
     * [DEFERRED] updateOutputConfigurations - AOSP 17's CameraDeviceImpl calls
     * this batch form from CameraCaptureSession.updateOutputConfiguration.
     * Same answer as the single form above: reconfiguration is not built yet.
     */
    @Override
    public void updateOutputConfigurations(int[] streamIds, OutputConfiguration[] configs)
            throws RemoteException {
        AdapterLog.deferred(TAG, "updateOutputConfigurations -> ERROR_ILLEGAL_ARGUMENT "
                + "(output reconfiguration not built)");
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "output reconfiguration not supported yet");
    }

    /**
     * [BRIDGED] getCaptureResultMetadataQueue - CameraDeviceImpl.setRemoteDevice
     * calls this on EVERY open and writes the descriptor to a Parcel, so null
     * would crash the open.  This adapter has no result FMQ: every result goes
     * inline (CameraMetadataInfo.metadata), and CameraDeviceImpl reads the FMQ
     * only for a result whose fmqSize > 0, which never happens; nativeClose(0)
     * is a no-op.  The descriptor carries no handle and no grantors.  Which way
     * the native reader rejects it (readFromParcel failure -> reader 0, or a
     * zero-size queue that libfmq logs and leaves unused) is not yet verified on
     * a device (U6 criterion: camera opens, no FMQ crash).
     */
    @Override
    public android.hardware.common.fmq.MQDescriptor<Byte, Byte> getCaptureResultMetadataQueue()
            throws RemoteException {
        android.hardware.common.fmq.MQDescriptor<Byte, Byte> desc =
                new android.hardware.common.fmq.MQDescriptor<>();
        desc.grantors = new android.hardware.common.fmq.GrantorDescriptor[0];
        desc.handle = null;
        desc.quantum = 1;
        desc.flags = 0;
        AdapterLog.bridged(TAG, "getCaptureResultMetadataQueue -> no FMQ (results inline)");
        return desc;
    }

    /**
     * isPrimaryClient - asked only in shared mode, which connectDevice refuses;
     * a non-shared opener is the only client, hence primary.
     */
    @Override
    public boolean isPrimaryClient() throws RemoteException {
        return true;
    }

    /**
     * [BRIDGED] configureStreams - AOSP 17 CameraDeviceImpl.configureStreamsChecked()
     * uses this single atomic RPC for normal sessions as well as shared-mode sessions.
     * Shared mode is refused; regular sessions delegate to beginConfigure / deleteStream /
     * createStream / endConfigure on this adapter.
     */
    @Override
    public android.hardware.camera2.utils.OutputAndInputStreamIds configureStreams(
            android.hardware.camera2.utils.SessionConfigurationAndStreamIds config)
            throws RemoteException {
        requireOpen();
        if (config == null || config.sessionConfigurationDelta == null) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "null SessionConfigurationAndStreamIds");
        }
        SessionConfiguration delta = config.sessionConfigurationDelta;
        int sessionType = delta.getSessionType();
        if (sessionType == SessionConfiguration.SESSION_SHARED) {
            AdapterLog.noEquiv(TAG, "configureStreams(SHARED) -> ERROR_INVALID_OPERATION");
            throw new ServiceSpecificException(ICameraService.ERROR_INVALID_OPERATION,
                    "shared camera mode not supported");
        }
        if (delta.getInputConfiguration() != null) {
            throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                    "reprocessing has no OH counterpart");
        }
        beginConfigure();
        if (config.deletedStreamIds != null) {
            for (int deletedId : config.deletedStreamIds) {
                deleteStream(deletedId);
            }
        }
        List<OutputConfiguration> outputs = delta.getOutputConfigurations();
        int nOut = outputs != null ? outputs.size() : 0;
        int[] outputIds = new int[nOut];
        for (int i = 0; i < nOut; i++) {
            outputIds[i] = createStream(outputs.get(i));
        }
        CaptureRequest sessionParamsReq = delta.getSessionParameters();
        CameraMetadataNative sessionParams =
                sessionParamsReq != null ? sessionParamsReq.getNativeCopy() : null;
        int[] offlineIds = endConfigure(sessionType, sessionParams, config.createSessionTime);
        android.hardware.camera2.utils.OutputAndInputStreamIds res =
                new android.hardware.camera2.utils.OutputAndInputStreamIds();
        res.outputStreamIds = outputIds;
        res.inputStreamId = -1;
        res.offlineStreamIds = offlineIds != null ? offlineIds : new int[0];
        AdapterLog.bridged(TAG, "configureStreams -> " + nOut + " stream(s)");
        return res;
    }

    /** [NO-EQUIV] startStreaming - shared-mode session path only (refused at connect). */
    @Override
    public SubmitInfo startStreaming(int[] streamIdxArray, int[] surfaceIdxArray)
            throws RemoteException {
        AdapterLog.noEquiv(TAG, "startStreaming -> ERROR_INVALID_OPERATION (no shared mode)");
        throw new ServiceSpecificException(ICameraService.ERROR_INVALID_OPERATION,
                "shared camera mode not supported");
    }

    @Override
    public void finalizeOutputConfigurations(int streamId,
            OutputConfiguration outputConfiguration) throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "deferred surfaces not supported yet");
    }

    @Override
    public void setCameraAudioRestriction(int mode) throws RemoteException {
        AdapterLog.partial(TAG, "setCameraAudioRestriction(" + mode + "): no OH counterpart");
    }

    @Override
    public int getGlobalAudioRestriction() throws RemoteException {
        return 0;
    }

    @Override
    public android.hardware.camera2.ICameraOfflineSession switchToOffline(
            ICameraDeviceCallbacks callbacks, int[] offlineOutputIds) throws RemoteException {
        throw new ServiceSpecificException(ICameraService.ERROR_ILLEGAL_ARGUMENT,
                "offline sessions have no OH counterpart");
    }

    // ========================================================================
    // Reverse path: OH callbacks (binder threads) -> ICameraDeviceCallbacks
    // ========================================================================

    static void onDeviceError(long handle, int errorType, int errorMsg) {
        CameraDeviceUserAdapter dev = byHandle(handle);
        if (dev == null) {
            return;
        }
        dev.deliverError(ICameraDeviceCallbacks.ERROR_CAMERA_DEVICE, errorType, errorMsg);
    }

    static void onSessionError(long handle, int errorCode, int unused) {
        CameraDeviceUserAdapter dev = byHandle(handle);
        if (dev == null) {
            return;
        }
        dev.deliverError(ICameraDeviceCallbacks.ERROR_CAMERA_DEVICE, errorCode, 0);
    }

    static void onFrameError(long handle, int streamId, int errorCode) {
        CameraDeviceUserAdapter dev = byHandle(handle);
        if (dev == null) {
            return;
        }
        dev.deliverError(ICameraDeviceCallbacks.ERROR_CAMERA_REQUEST, errorCode, streamId);
    }

    /** OH IStreamRepeatCallback.OnFrameStarted -> Android onCaptureStarted. */
    static void onFrameStarted(long handle, int streamId, int unused) {
        CameraDeviceUserAdapter dev = byHandle(handle);
        if (dev == null) {
            return;
        }
        dev.deliverCaptureStarted();
    }

    /** OH OnFrameEnded: the repeat stream stopped producing -> device is idle. */
    static void onFrameEnded(long handle, int streamId, int frameCount) {
        CameraDeviceUserAdapter dev = byHandle(handle);
        if (dev == null) {
            return;
        }
        dev.deliverIdle();
    }

    /** OH ICameraDeviceServiceCallback.OnResult -> Android onResultReceived. */
    static void onDeviceResult(long handle, long timestampNs) {
        CameraDeviceUserAdapter dev = byHandle(handle);
        if (dev == null) {
            return;
        }
        dev.deliverResult(timestampNs);
    }

    private static CameraDeviceUserAdapter byHandle(long handle) {
        synchronized (sByHandle) {
            CameraDeviceUserAdapter dev = sByHandle.get(handle);
            if (dev == null) {
                // A callback for a device already disconnected: normal during
                // teardown, so INFO rather than a warning.
                AdapterLog.d(TAG, "callback for unknown handle 0x" + Long.toHexString(handle));
            }
            return dev;
        }
    }

    private void deliverCaptureStarted() {
        long frame;
        synchronized (this) {
            frame = mFrameNumber++;
            mIdle = false;
        }
        try {
            mCallbacks.onCaptureStarted(extras(frame), System.nanoTime());
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onCaptureStarted delivery failed: " + t);
        }
    }

    private void deliverResult(long timestampNs) {
        long frame;
        synchronized (this) {
            frame = mFrameNumber > 0 ? mFrameNumber - 1 : 0;
        }
        CameraMetadataNative result = new CameraMetadataNative();
        result.set(CaptureResult.SENSOR_TIMESTAMP, timestampNs);
        try {
            // AOSP 17: the result travels as a CameraMetadataInfo union.  It is
            // always the inline 'metadata' arm, never 'fmqSize', so the
            // client never reads the (absent) result FMQ -- see
            // getCaptureResultMetadataQueue.
            mCallbacks.onResultReceived(
                    android.hardware.camera2.CameraMetadataInfo.metadata(result), extras(frame),
                    new android.hardware.camera2.impl.PhysicalCaptureResultInfo[0]);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onResultReceived delivery failed: " + t);
        }
    }

    private void deliverIdle() {
        synchronized (this) {
            if (mIdle) {
                return;
            }
            mIdle = true;
        }
        try {
            mCallbacks.onDeviceIdle();
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onDeviceIdle delivery failed: " + t);
        }
    }

    /**
     * @param androidError one of ICameraDeviceCallbacks.ERROR_* — the code
     *        onDeviceError carries, which is NOT the ICameraService.ERROR_*
     *        space used for throws (device=1 there, 4 here).
     */
    private void deliverError(int androidError, int ohType, int detail) {
        AdapterLog.w(TAG, "OH error type=" + ohType + " detail=" + detail
                + " -> Android " + androidError);
        try {
            mCallbacks.onDeviceError(androidError, extras(mFrameNumber));
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onDeviceError delivery failed: " + t);
        }
    }

    private void notifyPrepared(int streamId) {
        try {
            mCallbacks.onPrepared(streamId);
        } catch (Throwable t) {
            AdapterLog.w(TAG, "onPrepared delivery failed: " + t);
        }
    }

    private static final Field sMultiResStartInfoField;
    private static final Object sEmptyMultiResStartInfo;
    static {
        Field f = null;
        Object empty = null;
        try {
            f = CaptureResultExtras.class.getDeclaredField("multiResConcurrentReadersStartInfo");
            f.setAccessible(true);
            Class<?> comp = f.getType().getComponentType();
            if (comp != null) {
                empty = java.lang.reflect.Array.newInstance(comp, 0);
            }
        } catch (Throwable ignored) {
            f = null;
            empty = null;
        }
        sMultiResStartInfoField = f;
        sEmptyMultiResStartInfo = empty;
    }

    private CaptureResultExtras extras(long frameNumber) {
        // partialResultCount = 1: REQUEST_PARTIAL_RESULT_COUNT says so, and OH
        // only ever hands over a whole result.
        CaptureResultExtras ex = new CaptureResultExtras(mRepeatingRequestId, /*subsequenceId=*/0,
                /*afTriggerId=*/0, /*precaptureTriggerId=*/0, frameNumber,
                /*partialResultCount=*/1, /*errorStreamId=*/-1,
                /*errorPhysicalCameraId=*/null, frameNumber, /*reprocess=*/-1L,
                /*zsl=*/-1L, /*hasReadoutTimestamp=*/false, /*readoutTimestamp=*/0L);
        if (sMultiResStartInfoField != null && sEmptyMultiResStartInfo != null) {
            try {
                sMultiResStartInfoField.set(ex, sEmptyMultiResStartInfo);
            } catch (Throwable ignored) {
                // Best effort for AOSP 17 sendOnMultiResolutionOutputStarted null-array guard.
            }
        }
        return ex;
    }

    // ========================================================================
    // Helpers
    // ========================================================================

    private void stopRepeatingInternal() {
        // Symmetric with submitRequestList: the session owns the repeat streams,
        // so stopping it stops them.
        nativeSessStop(mHandle);
        mRepeatingRequestId = -1;
        deliverIdle();
    }

    private void requireOpen() {
        if (mHandle == 0) {
            throw new ServiceSpecificException(ICameraService.ERROR_DISCONNECTED,
                    "camera " + mCameraId + " already disconnected");
        }
    }

    private ServiceSpecificException ohError(int rc, String what) {
        AdapterLog.w(TAG, what + " rc=" + rc);
        return new ServiceSpecificException(ICameraService.ERROR_INVALID_OPERATION,
                what + " failed, OH rc=" + rc);
    }

    /**
     * Surface.mNativeObject holds the ANativeWindow* this system's
     * android_view_Surface.cpp patch put there.  The field is package-private,
     * hence reflection; cached, since createStream is on the App's path.
     */
    private static Field sNativeObjectField;

    private static long nativeObjectOf(Surface surface) {
        try {
            if (sNativeObjectField == null) {
                Field f = Surface.class.getDeclaredField("mNativeObject");
                f.setAccessible(true);
                sNativeObjectField = f;
            }
            return sNativeObjectField.getLong(surface);
        } catch (Throwable t) {
            AdapterLog.e(TAG, "cannot read Surface.mNativeObject: " + t);
            return 0;
        }
    }

    private Size surfaceSize(Surface surface) {
        try {
            return SurfaceUtils.getSurfaceSize(surface);
        } catch (Throwable t) {
            // Fall back to the largest size this bridge advertises for a window
            // surface, and say so: a wrong size would show up as a black
            // preview with no explanation.
            Size fallback = largestAdvertisedSize();
            AdapterLog.partial(TAG, "surface size unavailable (" + t + ") -> " + fallback);
            return fallback;
        }
    }

    private int surfaceFormat(Surface surface) {
        try {
            int f = SurfaceUtils.getSurfaceFormat(surface);
            if (f == android.graphics.ImageFormat.JPEG) {
                return HAL_FORMAT_BLOB;
            }
            if (f == android.graphics.ImageFormat.YUV_420_888) {
                return android.graphics.ImageFormat.YUV_420_888;
            }
        } catch (Throwable t) {
            AdapterLog.d(TAG, "surface format unavailable (" + t + "), assuming window surface");
        }
        // Any window-system surface is IMPLEMENTATION_DEFINED on Android; the
        // native side resolves it to whichever HDI format this camera lists.
        return HAL_FORMAT_IMPLEMENTATION_DEFINED;
    }

    private Size largestAdvertisedSize() {
        Size best = new Size(640, 480);
        try {
            android.hardware.camera2.params.StreamConfiguration[] configs =
                    mCharacteristics.get(
                            CameraCharacteristics.SCALER_AVAILABLE_STREAM_CONFIGURATIONS);
            long bestArea = -1;
            if (configs != null) {
                for (android.hardware.camera2.params.StreamConfiguration c : configs) {
                    if (c.getFormat() != HAL_FORMAT_IMPLEMENTATION_DEFINED) {
                        continue;
                    }
                    long area = (long) c.getWidth() * c.getHeight();
                    if (area > bestArea) {
                        bestArea = area;
                        best = new Size(c.getWidth(), c.getHeight());
                    }
                }
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "largestAdvertisedSize failed: " + t);
        }
        return best;
    }

    private static int afModeForTemplate(int templateId) {
        // TEMPLATE_STILL_CAPTURE / PREVIEW both want continuous AF where the
        // camera has it; the characteristics list decides what the App may ask
        // for, this only picks the default.
        return CameraMetadata.CONTROL_AF_MODE_CONTINUOUS_PICTURE;
    }

    private static int intentForTemplate(int templateId) {
        switch (templateId) {
            case 2:  // TEMPLATE_STILL_CAPTURE
                return CameraMetadata.CONTROL_CAPTURE_INTENT_STILL_CAPTURE;
            case 3:  // TEMPLATE_RECORD
                return CameraMetadata.CONTROL_CAPTURE_INTENT_VIDEO_RECORD;
            default:
                return CameraMetadata.CONTROL_CAPTURE_INTENT_PREVIEW;
        }
    }

    /**
     * Name, once per device, the request keys the App set that this stage does
     * not send to OH.  Per-request control is stage C-2b (§5.6); listing them is
     * what keeps "ignored" from looking like "honoured".
     */
    private void reportIgnoredRequestKeysOnce(CaptureRequest request) {
        if (mIgnoredKeysReported || request == null) {
            return;
        }
        mIgnoredKeysReported = true;
        List<String> names = new ArrayList<>();
        try {
            for (CaptureRequest.Key<?> k : request.getKeys()) {
                names.add(k.getName());
            }
        } catch (Throwable t) {
            AdapterLog.w(TAG, "cannot enumerate request keys: " + t);
            return;
        }
        AdapterLog.partial(TAG, "request keys not sent to OH in this stage (" + names.size()
                + "): " + names);
    }

    // ========================================================================
    // Natives (short names; C++ side: cam_open / sess_* / stream_*)
    // ========================================================================

    static native long nativeOpen(String cameraId);
    static native void nativeClose(long handle);
    static native int nativeSessNew(long handle, int operationMode);
    static native int nativeSessCfg(long handle);
    static native int nativeStreamNew(long handle, long nativeSurface, int format,
            int width, int height);
    static native int nativeSessCommit(long handle);
    static native int nativeSessStart(long handle);
    static native int nativeSessStop(long handle);
    static native int nativeStreamStart(long handle, int streamId);
    static native int nativeStreamStop(long handle, int streamId);
    static native int nativeStreamFree(long handle, int streamId);
}
