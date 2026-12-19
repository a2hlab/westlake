/*
 * CameraCharacteristicsBuilder.java
 *
 * OpenHarmony camera ability (OHOS_* camera_metadata) -> Android
 * CameraCharacteristics (CameraMetadataNative with ANDROID_* keys).
 *
 * The two metadata systems are the same design: OH's camera_metadata is a fork
 * of Android's, with the same entry shape and the tags renamed OHOS_*.  So this
 * class is a tag-by-tag translation, not an invention.  Where OH has no
 * counterpart the value is either DERIVED from what OH does report (and said so
 * in the log) or set to the most conservative truthful answer — never to a
 * stronger capability than this bridge can actually serve (design invariant
 * I-4: a camera that claims FULL gets requests we cannot honour).
 *
 * Design: doc/design/core-service/camera_adapter_design.html ch5.5.
 *
 * Wire format between native and here: one JSON object per camera, produced by
 * camera/jni/oh_camera_metadata.cpp.  Keys are documented in Ability below;
 * every one of them is optional and a missing key is reported as PARTIAL rather
 * than silently defaulted.
 */
package adapter.camera;

import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.impl.CameraMetadataNative;
import android.hardware.camera2.params.StreamConfiguration;
import android.hardware.camera2.params.StreamConfigurationDuration;
import android.util.Range;
import android.util.Rational;
import android.util.Size;
import android.util.SizeF;

import java.util.ArrayList;
import java.util.List;

import adapter.core.AdapterLog;

final class CameraCharacteristicsBuilder {

    private static final String TAG = "OH_CameraAdapter";

    // OH camera_device_ability_items.h, camera_position_enum.
    private static final int OH_POSITION_FRONT = 0;
    private static final int OH_POSITION_BACK = 1;
    private static final int OH_POSITION_OTHER = 2;

    // OH camera_output_capability.h, CameraFormat — the complete enum, so the
    // translation below is a property of the two format models and not of
    // whichever formats one board happens to report.
    private static final int OH_FORMAT_INVALID = -1;
    private static final int OH_FORMAT_YCBCR_420_888 = 2;
    private static final int OH_FORMAT_RGBA_8888 = 3;
    private static final int OH_FORMAT_DNG = 4;
    private static final int OH_FORMAT_DNG_XDRAW = 5;
    private static final int OH_FORMAT_YUV_420_SP = 1003;
    private static final int OH_FORMAT_NV12 = 1004;
    private static final int OH_FORMAT_YUV_422_YUYV = 1005;
    private static final int OH_FORMAT_YUV_422_UYVY = 1006;
    private static final int OH_FORMAT_JPEG = 2000;
    private static final int OH_FORMAT_YCBCR_P010 = 2001;
    private static final int OH_FORMAT_YCRCB_P010 = 2002;
    private static final int OH_FORMAT_HEIC = 2003;
    private static final int OH_FORMAT_DEPTH_16 = 3000;
    private static final int OH_FORMAT_DEPTH_32 = 3001;
    private static final int OH_FORMAT_MJPEG = 3002;

    // StreamConfigurationMap's internal (HAL) formats.  The raw characteristics
    // arrays carry HAL formats, not public ImageFormat values:
    // checkArgumentFormatInternal rejects ImageFormat.JPEG outright and expects
    // HAL_PIXEL_FORMAT_BLOB for it; surfaces owned by the window system are
    // IMPLEMENTATION_DEFINED; depth is Y16; opaque RAW is RAW_OPAQUE.
    private static final int HAL_FORMAT_BLOB = 0x21;
    private static final int HAL_FORMAT_IMPLEMENTATION_DEFINED = ImageFormat.PRIVATE; // 0x22
    private static final int HAL_FORMAT_RAW_OPAQUE = 0x24;
    private static final int HAL_FORMAT_Y16 = 0x20363159;

    /** Fallback preview frame rate when OH reports no per-stream frame rate. */
    private static final int ASSUMED_MAX_FPS = 30;

    /** Conservative JPEG stall: one full frame interval at the assumed rate. */
    private static final long JPEG_STALL_NS = 1_000_000_000L / ASSUMED_MAX_FPS;

    private CameraCharacteristicsBuilder() { }

    /** One output stream configuration as OH reports it. */
    static final class Stream {
        int ohFormat;
        int width;
        int height;
        int maxFps;          // 0 when OH does not report one
    }

    /**
     * The subset of an OH camera ability this bridge consumes.  Field names
     * match the JSON keys emitted by camera/jni/oh_camera_metadata.cpp.
     */
    static final class Ability {
        String cameraId;
        int ohPosition = OH_POSITION_OTHER;
        int sensorOrientation;
        boolean hasSensorOrientation;
        Rect activeArray;            // OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE
        Size pixelArray;             // OHOS_SENSOR_INFO_PIXEL_ARRAY_SIZE
        SizeF physicalSize;          // OHOS_SENSOR_INFO_PHYSICAL_SIZE (mm)
        Range<Integer> sensitivityRange;
        long maxFrameDurationNs;
        float maxZoom = 1.0f;
        Range<Integer> aeCompensationRange;
        Rational aeCompensationStep;
        final List<Range<Integer>> aeFpsRanges = new ArrayList<>();
        final List<Stream> streams = new ArrayList<>();
        boolean flashAvailable;
        // Read here so CameraFeatures (PackageManager camera.* features,
        // design 8.4) shares this one parse instead of adding a second.
        int connectionType;                 // camera_connection_type, BUILTIN = 0
        int[] focusModes = new int[0];      // camera_focus_mode_enum values
        int[] flashModes = new int[0];      // camera_flash_mode_enum values

        /** camera2 CameraCharacteristics.LENS_FACING value. */
        int facing() {
            switch (ohPosition) {
                case OH_POSITION_FRONT: return CameraMetadata.LENS_FACING_FRONT;
                case OH_POSITION_BACK:  return CameraMetadata.LENS_FACING_BACK;
                default:                return CameraMetadata.LENS_FACING_EXTERNAL;
            }
        }

        /**
         * android.hardware.Camera.CameraInfo.facing value.  Note this is the
         * INVERSE numbering of camera2's: legacy BACK = 0, FRONT = 1.
         */
        int legacyFacing() {
            return (ohPosition == OH_POSITION_FRONT) ? 1 : 0;
        }
    }

    /** Parse the native JSON into an Ability. */
    static Ability parse(String cameraId, String json) {
        Ability a = new Ability();
        a.cameraId = cameraId;
        try {
            org.json.JSONObject o = new org.json.JSONObject(json);
            if (o.has("position")) {
                a.ohPosition = o.getInt("position");
            }
            if (o.has("sensorOrientation")) {
                a.sensorOrientation = o.getInt("sensorOrientation");
                a.hasSensorOrientation = true;
            }
            a.activeArray = rect(o.optJSONArray("activeArray"));
            a.pixelArray = size(o.optJSONArray("pixelArray"));
            org.json.JSONArray ps = o.optJSONArray("physicalSize");
            if (ps != null && ps.length() >= 2) {
                a.physicalSize = new SizeF((float) ps.getDouble(0), (float) ps.getDouble(1));
            }
            org.json.JSONArray sr = o.optJSONArray("sensitivityRange");
            if (sr != null && sr.length() >= 2) {
                a.sensitivityRange = new Range<>(sr.getInt(0), sr.getInt(1));
            }
            a.maxFrameDurationNs = o.optLong("maxFrameDurationNs", 0L);
            org.json.JSONArray zr = o.optJSONArray("zoomRatioRange");
            if (zr != null && zr.length() >= 2) {
                a.maxZoom = (float) zr.getDouble(1);
            }
            org.json.JSONArray cr = o.optJSONArray("aeCompensationRange");
            if (cr != null && cr.length() >= 2) {
                a.aeCompensationRange = new Range<>(cr.getInt(0), cr.getInt(1));
            }
            org.json.JSONArray cs = o.optJSONArray("aeCompensationStep");
            if (cs != null && cs.length() >= 2 && cs.getInt(1) != 0) {
                a.aeCompensationStep = new Rational(cs.getInt(0), cs.getInt(1));
            }
            org.json.JSONArray fps = o.optJSONArray("aeTargetFpsRanges");
            if (fps != null) {
                for (int i = 0; i < fps.length(); i++) {
                    org.json.JSONArray r = fps.optJSONArray(i);
                    if (r != null && r.length() >= 2) {
                        a.aeFpsRanges.add(new Range<>(r.getInt(0), r.getInt(1)));
                    }
                }
            }
            org.json.JSONArray st = o.optJSONArray("streams");
            if (st != null) {
                for (int i = 0; i < st.length(); i++) {
                    org.json.JSONObject s = st.optJSONObject(i);
                    if (s == null) continue;
                    Stream stream = new Stream();
                    stream.ohFormat = s.optInt("format", -1);
                    stream.width = s.optInt("w", 0);
                    stream.height = s.optInt("h", 0);
                    stream.maxFps = s.optInt("fps", 0);
                    if (stream.width > 0 && stream.height > 0) {
                        a.streams.add(stream);
                    }
                }
            }
            a.flashAvailable = o.optBoolean("flashAvailable", false);
            a.connectionType = o.optInt("connectionType", 0);
            a.focusModes = intArray(o.optJSONArray("focusModes"));
            a.flashModes = intArray(o.optJSONArray("flashModes"));
        } catch (org.json.JSONException e) {
            // A malformed ability is a real failure, not something to paper
            // over: CameraServiceAdapter turns it into ERROR_DISCONNECTED.
            AdapterLog.e(TAG, "ability JSON parse failed for camera " + cameraId + ": " + e);
            throw new IllegalArgumentException("bad ability JSON for camera " + cameraId, e);
        }
        return a;
    }

    /** Build the Android characteristics blob for one camera. */
    static CameraMetadataNative build(Ability a) {
        CameraMetadataNative m = new CameraMetadataNative();

        // ---- identity / geometry ----
        m.set(CameraCharacteristics.LENS_FACING, a.facing());
        m.set(CameraCharacteristics.SENSOR_ORIENTATION,
                a.hasSensorOrientation ? a.sensorOrientation : 0);
        if (!a.hasSensorOrientation) {
            AdapterLog.partial(TAG, "camera " + a.cameraId
                    + ": OH reported no OHOS_SENSOR_ORIENTATION -> 0");
        }

        Size largest = largestStream(a);
        Rect active = a.activeArray;
        if (active == null && largest != null) {
            active = new Rect(0, 0, largest.getWidth(), largest.getHeight());
            AdapterLog.partial(TAG, "camera " + a.cameraId
                    + ": no OHOS_SENSOR_INFO_ACTIVE_ARRAY_SIZE -> derived from largest stream "
                    + largest);
        }
        if (active != null) {
            m.set(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE, active);
            m.set(CameraCharacteristics.SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE, active);
        }
        Size pixelArray = (a.pixelArray != null) ? a.pixelArray
                : (active != null ? new Size(active.width(), active.height()) : null);
        if (pixelArray != null) {
            m.set(CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE, pixelArray);
        }
        if (a.physicalSize != null) {
            m.set(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE, a.physicalSize);
        }
        if (a.sensitivityRange != null) {
            m.set(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE, a.sensitivityRange);
        }
        if (a.maxFrameDurationNs > 0) {
            m.set(CameraCharacteristics.SENSOR_INFO_MAX_FRAME_DURATION, a.maxFrameDurationNs);
        }
        m.set(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE,
                CameraMetadata.SENSOR_INFO_TIMESTAMP_SOURCE_UNKNOWN);

        // ---- stream configurations (the three arrays StreamConfigurationMap needs) ----
        List<StreamConfiguration> configs = new ArrayList<>();
        List<StreamConfigurationDuration> minDurations = new ArrayList<>();
        List<StreamConfigurationDuration> stallDurations = new ArrayList<>();
        java.util.HashSet<String> seenConfigs = new java.util.HashSet<>();
        int noEquivalent = 0;
        int withheld = 0;
        for (Stream s : a.streams) {
            int halFormat = halFormatOf(s.ohFormat);
            if (halFormat == 0) {
                // Android cannot express this OH format at all.
                noEquivalent++;
                AdapterLog.partial(TAG, "camera " + a.cameraId + ": OH format " + s.ohFormat
                        + " " + s.width + "x" + s.height + " has no Android equivalent");
                continue;
            }
            if (halFormat < 0) {
                // Equivalent exists, this stage cannot serve it (see advertised()).
                withheld++;
                AdapterLog.partial(TAG, "camera " + a.cameraId + ": OH format " + s.ohFormat
                        + " " + s.width + "x" + s.height
                        + " has an Android equivalent but needs an ImageReader producer"
                        + " -- not advertised in this stage");
                continue;
            }
            int fps = (s.maxFps > 0) ? s.maxFps : ASSUMED_MAX_FPS;
            long minDur = 1_000_000_000L / fps;
            if (seenConfigs.add(halFormat + ":" + s.width + "x" + s.height)) {
                configs.add(new StreamConfiguration(halFormat, s.width, s.height, false));
                minDurations.add(new StreamConfigurationDuration(halFormat, s.width, s.height, minDur));
                stallDurations.add(new StreamConfigurationDuration(halFormat, s.width, s.height,
                        (halFormat == HAL_FORMAT_BLOB) ? JPEG_STALL_NS : 0L));
            }
            // OH_ConsumerSurface-backed ImageReader (oh_image_reader.cpp) exposes
            // OH YUV_420_SP / NV12 buffers as ImageFormat.YUV_420_888 planes, so
            // advertise YUV_420_888 for every OH YUV 4:2:0 stream too.
            if ((s.ohFormat == OH_FORMAT_YUV_420_SP || s.ohFormat == OH_FORMAT_NV12)
                    && seenConfigs.add(ImageFormat.YUV_420_888 + ":" + s.width + "x" + s.height)) {
                configs.add(new StreamConfiguration(ImageFormat.YUV_420_888, s.width, s.height, false));
                minDurations.add(new StreamConfigurationDuration(
                        ImageFormat.YUV_420_888, s.width, s.height, minDur));
                stallDurations.add(new StreamConfigurationDuration(
                        ImageFormat.YUV_420_888, s.width, s.height, 0L));
            }
        }
        // The count is the audit signal: "how many of the camera's own
        // configurations did we drop, and for which of the two reasons".
        AdapterLog.bridged(TAG, "camera " + a.cameraId + ": stream configs advertised="
                + configs.size() + " noEquivalent=" + noEquivalent + " withheld=" + withheld);
        if (configs.isEmpty()) {
            // AOSP's StreamConfigurationMap asserts on an empty / IMPLEMENTATION_
            // DEFINED-less array, so an App would see AssertionError rather than
            // anything diagnosable.  Say it here, at WARN, before that happens.
            AdapterLog.w(TAG, "camera " + a.cameraId + ": NO advertisable stream configuration"
                    + " (OH reported " + a.streams.size() + ") -- getCameraCharacteristics"
                    + " will fail in StreamConfigurationMap");
        }
        m.set(CameraCharacteristics.SCALER_AVAILABLE_STREAM_CONFIGURATIONS,
                configs.toArray(new StreamConfiguration[0]));
        m.set(CameraCharacteristics.SCALER_AVAILABLE_MIN_FRAME_DURATIONS,
                minDurations.toArray(new StreamConfigurationDuration[0]));
        m.set(CameraCharacteristics.SCALER_AVAILABLE_STALL_DURATIONS,
                stallDurations.toArray(new StreamConfigurationDuration[0]));
        m.set(CameraCharacteristics.SCALER_CROPPING_TYPE,
                CameraMetadata.SCALER_CROPPING_TYPE_CENTER_ONLY);
        m.set(CameraCharacteristics.SCALER_AVAILABLE_MAX_DIGITAL_ZOOM, a.maxZoom);

        // ---- control ----
        if (!a.aeFpsRanges.isEmpty()) {
            @SuppressWarnings("unchecked")
            Range<Integer>[] ranges = a.aeFpsRanges.toArray(new Range[0]);
            m.set(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES, ranges);
        } else {
            @SuppressWarnings("unchecked")
            Range<Integer>[] ranges = new Range[] { new Range<>(ASSUMED_MAX_FPS, ASSUMED_MAX_FPS) };
            m.set(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES, ranges);
            AdapterLog.partial(TAG, "camera " + a.cameraId
                    + ": OH reported no AE target fps ranges -> [" + ASSUMED_MAX_FPS + ","
                    + ASSUMED_MAX_FPS + "]");
        }
        m.set(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE,
                a.aeCompensationRange != null ? a.aeCompensationRange : new Range<>(0, 0));
        m.set(CameraCharacteristics.CONTROL_AE_COMPENSATION_STEP,
                a.aeCompensationStep != null ? a.aeCompensationStep : new Rational(1, 3));
        m.set(CameraCharacteristics.CONTROL_AE_AVAILABLE_MODES,
                new int[] { CameraMetadata.CONTROL_AE_MODE_ON });
        m.set(CameraCharacteristics.CONTROL_AVAILABLE_MODES,
                new int[] { CameraMetadata.CONTROL_MODE_AUTO });
        m.set(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES,
                new int[] { CameraMetadata.CONTROL_AF_MODE_OFF,
                            CameraMetadata.CONTROL_AF_MODE_CONTINUOUS_PICTURE });
        m.set(CameraCharacteristics.CONTROL_AWB_AVAILABLE_MODES,
                new int[] { CameraMetadata.CONTROL_AWB_MODE_AUTO });
        m.set(CameraCharacteristics.CONTROL_MAX_REGIONS,
                new int[] { 0, 0, 0 });   // AE / AWB / AF regions: none until C-5
        m.set(CameraCharacteristics.CONTROL_AE_LOCK_AVAILABLE, false);
        m.set(CameraCharacteristics.CONTROL_AWB_LOCK_AVAILABLE, false);

        // ---- flash ----
        m.set(CameraCharacteristics.FLASH_INFO_AVAILABLE, a.flashAvailable);

        // ---- level / capabilities: deliberately conservative (I-4) ----
        // LIMITED, BACKWARD_COMPATIBLE only: this bridge maps Android requests
        // onto OH's device-level UpdateSetting plus stream operators, so it
        // offers neither per-frame manual control nor reprocessing.
        m.set(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL,
                CameraMetadata.INFO_SUPPORTED_HARDWARE_LEVEL_LIMITED);
        m.set(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES,
                new int[] { CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_BACKWARD_COMPATIBLE });
        m.set(CameraCharacteristics.REQUEST_PARTIAL_RESULT_COUNT, 1);
        m.set(CameraCharacteristics.REQUEST_MAX_NUM_OUTPUT_STREAMS,
                new int[] { 0, 2, 1 });   // raw / processed(non-stalling) / stalling
        m.set(CameraCharacteristics.REQUEST_MAX_NUM_INPUT_STREAMS, 0);
        m.set(CameraCharacteristics.REQUEST_PIPELINE_MAX_DEPTH, (byte) 4);
        m.set(CameraCharacteristics.SYNC_MAX_LATENCY,
                CameraMetadata.SYNC_MAX_LATENCY_UNKNOWN);

        // The key lists must describe what this bridge really honours, so that
        // CameraCharacteristics.getKeys() / getAvailableCaptureRequestKeys()
        // cannot promise more than ch5.6 implements.
        m.set(CameraCharacteristics.REQUEST_AVAILABLE_REQUEST_KEYS, REQUEST_KEYS);
        m.set(CameraCharacteristics.REQUEST_AVAILABLE_RESULT_KEYS, RESULT_KEYS);
        m.set(CameraCharacteristics.REQUEST_AVAILABLE_CHARACTERISTICS_KEYS, CHARACTERISTICS_KEYS);

        return m;
    }

    /**
     * OH CameraFormat -> the HAL format the characteristics arrays speak.
     * Returns 0 for formats this stage does not advertise.
     */
    private static int halFormatOf(int ohFormat) {
        int android = androidFormatOf(ohFormat);
        if (android == 0) {
            return 0;   // no Android equivalent; the caller logs it
        }
        if (!advertised(android)) {
            return -1;  // equivalent exists but this stage cannot serve it
        }
        return android;
    }

    /**
     * OH CameraFormat -> the Android format the raw characteristics arrays
     * speak.  Device-independent: the grouping follows what the format IS on
     * each side, not what any particular board reports.
     *
     * <ul>
     *   <li>Formats whose consumer is a <b>window surface</b> (preview, video)
     *       are IMPLEMENTATION_DEFINED on Android — that is precisely Android's
     *       way of saying "producer and consumer agree on the pixel layout".
     *       OH's YUV_420_SP / NV12 / RGBA_8888 / YUV_422_* all land here.</li>
     *   <li>Formats with a byte-exact public Android equivalent, consumed by
     *       ImageReader, map to that public format (YUV_420_888, YCBCR_P010).</li>
     *   <li>Compressed output is BLOB at the HAL level (JPEG).</li>
     *   <li>Depth is Y16, opaque RAW is RAW_OPAQUE.</li>
     * </ul>
     *
     * Returns 0 when Android has no way to express the format.
     */
    private static int androidFormatOf(int ohFormat) {
        switch (ohFormat) {
            // --- window-surface group -> IMPLEMENTATION_DEFINED ---
            case OH_FORMAT_YUV_420_SP:
            case OH_FORMAT_NV12:
            case OH_FORMAT_RGBA_8888:
            case OH_FORMAT_YUV_422_YUYV:
            case OH_FORMAT_YUV_422_UYVY:
                return HAL_FORMAT_IMPLEMENTATION_DEFINED;
            // --- compressed ---
            case OH_FORMAT_JPEG:
                return HAL_FORMAT_BLOB;
            // --- byte-exact, ImageReader-consumed ---
            case OH_FORMAT_YCBCR_420_888:
                return ImageFormat.YUV_420_888;
            case OH_FORMAT_YCBCR_P010:
            case OH_FORMAT_YCRCB_P010:
                return ImageFormat.YCBCR_P010;
            // --- depth / raw ---
            case OH_FORMAT_DEPTH_16:
                return HAL_FORMAT_Y16;
            case OH_FORMAT_DNG:
                return HAL_FORMAT_RAW_OPAQUE;
            // --- no Android expression ---
            // HEIC is also BLOB at the HAL level and is told apart from JPEG
            // only by its data space, which the characteristics arrays cannot
            // carry -- advertising it would make it indistinguishable from
            // JPEG.  MJPEG, DNG_XDRAW and DEPTH_32 have no Android counterpart
            // at all.
            case OH_FORMAT_HEIC:
            case OH_FORMAT_MJPEG:
            case OH_FORMAT_DNG_XDRAW:
            case OH_FORMAT_DEPTH_32:
            case OH_FORMAT_INVALID:
            default:
                return 0;
        }
    }

    /**
     * Stage gate, deliberately separate from the translation above: the table
     * says what the equivalent IS, this says whether this bridge can serve it
     * today.  Withheld formats are the ImageReader-consumed ones — an
     * ImageReader Surface is backed by AOSP's own BufferQueue, and there is no
     * OH IBufferProducer to hand the camera service for it (design ch3.5 /
     * ch9.3).  Advertising them would let an App configure a session we cannot
     * fulfil.  Nothing here is board-specific; when that gap closes, this
     * method is the single place that opens.
     */
    private static boolean advertised(int androidFormat) {
        return androidFormat == HAL_FORMAT_IMPLEMENTATION_DEFINED
                || androidFormat == HAL_FORMAT_BLOB
                || androidFormat == ImageFormat.YUV_420_888;
    }

    private static Size largestStream(Ability a) {
        Size best = null;
        long bestArea = -1;
        for (Stream s : a.streams) {
            long area = (long) s.width * s.height;
            if (area > bestArea) {
                bestArea = area;
                best = new Size(s.width, s.height);
            }
        }
        return best;
    }

    private static Rect rect(org.json.JSONArray arr) {
        if (arr == null) return null;
        try {
            if (arr.length() >= 4) {
                int x = arr.getInt(0);
                int y = arr.getInt(1);
                return new Rect(x, y, x + arr.getInt(2), y + arr.getInt(3));
            }
            if (arr.length() >= 2) {
                return new Rect(0, 0, arr.getInt(0), arr.getInt(1));
            }
        } catch (org.json.JSONException ignored) {
            // treated as absent by the caller
        }
        return null;
    }

    private static int[] intArray(org.json.JSONArray arr) {
        if (arr == null) return new int[0];
        int[] out = new int[arr.length()];
        for (int i = 0; i < out.length; i++) {
            out[i] = arr.optInt(i, -1);
        }
        return out;
    }

    private static Size size(org.json.JSONArray arr) {
        if (arr == null) return null;
        try {
            if (arr.length() >= 2) return new Size(arr.getInt(0), arr.getInt(1));
        } catch (org.json.JSONException ignored) {
            // treated as absent by the caller
        }
        return null;
    }

    // ------------------------------------------------------------------
    // Key lists — kept in step with ch5.5 (characteristics) and ch5.6
    // (request / result).  Stage C-1 fills characteristics; the request and
    // result lists describe what C-2/C-3 will honour and are already truthful
    // for a preview-plus-JPEG camera.
    // ------------------------------------------------------------------
    private static final int[] REQUEST_KEYS = nativeKeys(new CameraCharacteristics.Key<?>[] { },
            new android.hardware.camera2.CaptureRequest.Key<?>[] {
                    android.hardware.camera2.CaptureRequest.CONTROL_AE_MODE,
                    android.hardware.camera2.CaptureRequest.CONTROL_AE_LOCK,
                    android.hardware.camera2.CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION,
                    android.hardware.camera2.CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,
                    android.hardware.camera2.CaptureRequest.CONTROL_AE_ANTIBANDING_MODE,
                    android.hardware.camera2.CaptureRequest.CONTROL_AF_MODE,
                    android.hardware.camera2.CaptureRequest.CONTROL_AF_TRIGGER,
                    android.hardware.camera2.CaptureRequest.CONTROL_AWB_MODE,
                    android.hardware.camera2.CaptureRequest.CONTROL_MODE,
                    android.hardware.camera2.CaptureRequest.CONTROL_CAPTURE_INTENT,
                    android.hardware.camera2.CaptureRequest.SCALER_CROP_REGION,
                    android.hardware.camera2.CaptureRequest.FLASH_MODE,
                    android.hardware.camera2.CaptureRequest.JPEG_ORIENTATION,
                    android.hardware.camera2.CaptureRequest.JPEG_QUALITY,
            }, null);

    private static final int[] RESULT_KEYS = nativeKeys(null, null,
            new android.hardware.camera2.CaptureResult.Key<?>[] {
                    android.hardware.camera2.CaptureResult.CONTROL_AE_MODE,
                    android.hardware.camera2.CaptureResult.CONTROL_AE_STATE,
                    android.hardware.camera2.CaptureResult.CONTROL_AF_MODE,
                    android.hardware.camera2.CaptureResult.CONTROL_AF_STATE,
                    android.hardware.camera2.CaptureResult.CONTROL_AWB_MODE,
                    android.hardware.camera2.CaptureResult.SENSOR_TIMESTAMP,
                    android.hardware.camera2.CaptureResult.SENSOR_EXPOSURE_TIME,
                    android.hardware.camera2.CaptureResult.SENSOR_SENSITIVITY,
                    android.hardware.camera2.CaptureResult.JPEG_ORIENTATION,
            });

    private static final int[] CHARACTERISTICS_KEYS = nativeKeys(
            new CameraCharacteristics.Key<?>[] {
                    CameraCharacteristics.LENS_FACING,
                    CameraCharacteristics.SENSOR_ORIENTATION,
                    CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE,
                    CameraCharacteristics.SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE,
                    CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE,
                    CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE,
                    CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE,
                    CameraCharacteristics.SENSOR_INFO_MAX_FRAME_DURATION,
                    CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE,
                    CameraCharacteristics.SCALER_CROPPING_TYPE,
                    CameraCharacteristics.SCALER_AVAILABLE_MAX_DIGITAL_ZOOM,
                    CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES,
                    CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE,
                    CameraCharacteristics.CONTROL_AE_COMPENSATION_STEP,
                    CameraCharacteristics.CONTROL_AE_AVAILABLE_MODES,
                    CameraCharacteristics.CONTROL_AVAILABLE_MODES,
                    CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES,
                    CameraCharacteristics.CONTROL_AWB_AVAILABLE_MODES,
                    CameraCharacteristics.CONTROL_MAX_REGIONS,
                    CameraCharacteristics.CONTROL_AE_LOCK_AVAILABLE,
                    CameraCharacteristics.CONTROL_AWB_LOCK_AVAILABLE,
                    CameraCharacteristics.FLASH_INFO_AVAILABLE,
                    CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL,
                    CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES,
                    CameraCharacteristics.REQUEST_PARTIAL_RESULT_COUNT,
                    CameraCharacteristics.REQUEST_MAX_NUM_OUTPUT_STREAMS,
                    CameraCharacteristics.REQUEST_MAX_NUM_INPUT_STREAMS,
                    CameraCharacteristics.REQUEST_PIPELINE_MAX_DEPTH,
                    CameraCharacteristics.SYNC_MAX_LATENCY,
            }, null, null);

    /**
     * The three REQUEST_AVAILABLE_*_KEYS entries are int arrays of native tag
     * values; each public Key wraps the native key that carries the tag.
     */
    private static int[] nativeKeys(CameraCharacteristics.Key<?>[] chars,
            android.hardware.camera2.CaptureRequest.Key<?>[] requests,
            android.hardware.camera2.CaptureResult.Key<?>[] results) {
        List<Integer> tags = new ArrayList<>();
        if (chars != null) {
            for (CameraCharacteristics.Key<?> k : chars) addTag(tags, k.getNativeKey(), k.getName());
        }
        if (requests != null) {
            for (android.hardware.camera2.CaptureRequest.Key<?> k : requests) {
                addTag(tags, k.getNativeKey(), k.getName());
            }
        }
        if (results != null) {
            for (android.hardware.camera2.CaptureResult.Key<?> k : results) {
                addTag(tags, k.getNativeKey(), k.getName());
            }
        }
        int[] out = new int[tags.size()];
        for (int i = 0; i < out.length; i++) out[i] = tags.get(i);
        return out;
    }

    /**
     * Resolve one key to its native tag.  A synthetic key (one AOSP derives
     * rather than reads from metadata) has no tag in the native table and
     * throws here; such a key does not belong in these lists, so it is skipped
     * and named in the log instead of taking the characteristics down.
     */
    private static void addTag(List<Integer> tags, CameraMetadataNative.Key<?> nativeKey,
            String name) {
        if (nativeKey == null) {
            AdapterLog.partial(TAG, "key " + name + " has no native key -> not listed");
            return;
        }
        try {
            tags.add(nativeKey.getTag());
        } catch (IllegalArgumentException e) {
            AdapterLog.partial(TAG, "key " + name + " has no native tag -> not listed");
        }
    }
}
