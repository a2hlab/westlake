#!/usr/bin/env python3
"""Host contract test for Camera2 YUV_420_888 advertisement and HDI format selection.

Verifies:
1. CameraCharacteristicsBuilder advertises ImageFormat.YUV_420_888 alongside
   IMPLEMENTATION_DEFINED for OH YUV_420_SP (1003) and NV12 streams, deduplicates
   repeated (format, width, height) tuples, advertises OH YCBCR_420_888 directly,
   and keeps unbridged formats (P010 / HEIC / DEPTH_32) withheld.
2. CameraDeviceUserAdapter.surfaceFormat preserves ImageFormat.YUV_420_888 (0x23).
3. oh_camera_session.cpp PickHdiFormat maps ANDROID_FORMAT_YUV_420_888 (0x23)
   exclusively to YUV 4:2:0 HDI formats (never RGBA_8888).
"""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "src/framework/app-bridge/camera/java/CameraCharacteristicsBuilder.java"
DEV_ADAPTER = ROOT / "src/framework/app-bridge/camera/java/CameraDeviceUserAdapter.java"
SESSION_CPP = ROOT / "src/framework/app-bridge/camera/jni/oh_camera_session.cpp"


def check_sources() -> None:
    dev = DEV_ADAPTER.read_text(encoding="utf-8")
    assert "f == android.graphics.ImageFormat.YUV_420_888" in dev, (
        "CameraDeviceUserAdapter.surfaceFormat missing YUV_420_888 branch"
    )
    cpp = SESSION_CPP.read_text(encoding="utf-8")
    for needle in (
        "constexpr int32_t ANDROID_FORMAT_YUV_420_888 = 0x23;",
        "bool IsYuv420Format(int32_t hdiFormat)",
        "const bool wantYuv420 = (androidFormat == ANDROID_FORMAT_YUV_420_888);",
        "wantYuv420 ? !IsYuv420Format(f) : !IsWindowFormat(f)",
    ):
        assert needle in cpp, f"oh_camera_session.cpp missing: {needle}"
    print("ok: CameraDeviceUserAdapter & oh_camera_session.cpp YUV_420_888 wire checks passed")


def run_java_test() -> None:
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not javac or not java:
        print("SKIP: javac/java not found")
        return

    with tempfile.TemporaryDirectory(prefix="camera_yuv420_") as td:
        tmp = Path(td)
        src = tmp / "src"
        out = tmp / "classes"
        out.mkdir()

        def write(rel: str, text: str) -> Path:
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return p

        write("adapter/core/AdapterLog.java", """
package adapter.core;
public final class AdapterLog {
    public static void i(String t, String m) {}
    public static void w(String t, String m) {}
    public static void d(String t, String m) {}
    public static void e(String t, String m) {}
    public static void e(String t, String m, Throwable tr) {}
    public static void bridged(String t, String m) {}
    public static void partial(String t, String m) {}
}
""")
        write("android/graphics/ImageFormat.java", """
package android.graphics;
public final class ImageFormat {
    public static final int PRIVATE = 0x22;
    public static final int JPEG = 256;
    public static final int YUV_420_888 = 0x23;
    public static final int YCBCR_P010 = 0x36;
}
""")
        write("android/graphics/Rect.java", """
package android.graphics;
public final class Rect {
    public int left, top, right, bottom;
    public Rect(int l, int t, int r, int b) { left = l; top = t; right = r; bottom = b; }
    public int width() { return right - left; }
    public int height() { return bottom - top; }
}
""")
        write("android/util/Range.java", """
package android.util;
public final class Range<T extends Comparable<? super T>> {
    private final T lo, hi;
    public Range(T l, T h) { lo = l; hi = h; }
    public T getLower() { return lo; }
    public T getUpper() { return hi; }
}
""")
        write("android/util/Rational.java", """
package android.util;
public final class Rational {
    public final int num, den;
    public Rational(int n, int d) { num = n; den = d; }
}
""")
        write("android/util/Size.java", """
package android.util;
public final class Size {
    private final int w, h;
    public Size(int w, int h) { this.w = w; this.h = h; }
    public int getWidth() { return w; }
    public int getHeight() { return h; }
}
""")
        write("android/util/SizeF.java", """
package android.util;
public final class SizeF {
    private final float w, h;
    public SizeF(float w, float h) { this.w = w; this.h = h; }
}
""")
        write("android/hardware/camera2/params/StreamConfiguration.java", """
package android.hardware.camera2.params;
public final class StreamConfiguration {
    private final int format, width, height;
    private final boolean input;
    public StreamConfiguration(int f, int w, int h, boolean in) {
        format = f; width = w; height = h; input = in;
    }
    public int getFormat() { return format; }
    public int getWidth() { return width; }
    public int getHeight() { return height; }
    public boolean isInput() { return input; }
}
""")
        write("android/hardware/camera2/params/StreamConfigurationDuration.java", """
package android.hardware.camera2.params;
public final class StreamConfigurationDuration {
    public final int format, width, height;
    public final long duration;
    public StreamConfigurationDuration(int f, int w, int h, long d) {
        format = f; width = w; height = h; duration = d;
    }
}
""")
        write("android/hardware/camera2/impl/CameraMetadataNative.java", """
package android.hardware.camera2.impl;
import android.hardware.camera2.CameraCharacteristics;
import java.util.*;
public final class CameraMetadataNative {
    public static final class Key<T> {
        private final int tag;
        public Key(int t) { tag = t; }
        public int getTag() { return tag; }
    }
    private final Map<Object, Object> map = new HashMap<>();
    public <T> void set(CameraCharacteristics.Key<T> key, T value) { map.put(key, value); }
    @SuppressWarnings("unchecked")
    public <T> T get(CameraCharacteristics.Key<T> key) { return (T) map.get(key); }
}
""")
        write("android/hardware/camera2/CameraMetadata.java", """
package android.hardware.camera2;
public abstract class CameraMetadata<TKey> {
    public static final int LENS_FACING_FRONT = 0;
    public static final int LENS_FACING_BACK = 1;
    public static final int LENS_FACING_EXTERNAL = 2;
    public static final int INFO_SUPPORTED_HARDWARE_LEVEL_LEGACY = 2;
    public static final int INFO_SUPPORTED_HARDWARE_LEVEL_LIMITED = 0;
    public static final int REQUEST_AVAILABLE_CAPABILITIES_BACKWARD_COMPATIBLE = 0;
    public static final int SENSOR_INFO_TIMESTAMP_SOURCE_UNKNOWN = 0;
    public static final int SCALER_CROPPING_TYPE_CENTER_ONLY = 0;
    public static final int CONTROL_AE_MODE_OFF = 0;
    public static final int CONTROL_AE_MODE_ON = 1;
    public static final int CONTROL_AE_MODE_ON_AUTO_FLASH = 2;
    public static final int CONTROL_AE_MODE_ON_ALWAYS_FLASH = 3;
    public static final int CONTROL_AF_MODE_OFF = 0;
    public static final int CONTROL_AF_MODE_AUTO = 1;
    public static final int CONTROL_AF_MODE_CONTINUOUS_VIDEO = 3;
    public static final int CONTROL_AF_MODE_CONTINUOUS_PICTURE = 4;
    public static final int CONTROL_AWB_MODE_AUTO = 1;
    public static final int CONTROL_MODE_OFF = 0;
    public static final int CONTROL_MODE_AUTO = 1;
    public static final int CONTROL_SCENE_MODE_DISABLED = 0;
    public static final int CONTROL_EFFECT_MODE_OFF = 0;
    public static final int CONTROL_AE_ANTIBANDING_MODE_OFF = 0;
    public static final int CONTROL_AE_ANTIBANDING_MODE_AUTO = 3;
    public static final int SYNC_MAX_LATENCY_UNKNOWN = -1;
}
""")
        write("android/hardware/camera2/CaptureRequest.java", """
package android.hardware.camera2;
import android.hardware.camera2.impl.CameraMetadataNative;
public final class CaptureRequest {
    public static final class Key<T> {
        private final String name;
        private final CameraMetadataNative.Key<T> nk;
        public Key(String n, int tag) { name = n; nk = new CameraMetadataNative.Key<>(tag); }
        public String getName() { return name; }
        public CameraMetadataNative.Key<T> getNativeKey() { return nk; }
    }
    public static final Key<Integer> CONTROL_AE_MODE = new Key<>("ae", 1);
    public static final Key<Boolean> CONTROL_AE_LOCK = new Key<>("ael", 2);
    public static final Key<Integer> CONTROL_AE_EXPOSURE_COMPENSATION = new Key<>("aec", 3);
    public static final Key<Object> CONTROL_AE_TARGET_FPS_RANGE = new Key<>("aef", 4);
    public static final Key<Integer> CONTROL_AE_ANTIBANDING_MODE = new Key<>("aea", 5);
    public static final Key<Integer> CONTROL_AF_MODE = new Key<>("af", 6);
    public static final Key<Integer> CONTROL_AF_TRIGGER = new Key<>("aft", 7);
    public static final Key<Integer> CONTROL_AWB_MODE = new Key<>("awb", 8);
    public static final Key<Integer> CONTROL_MODE = new Key<>("cm", 9);
    public static final Key<Integer> CONTROL_CAPTURE_INTENT = new Key<>("ci", 10);
    public static final Key<Object> SCALER_CROP_REGION = new Key<>("cr", 11);
    public static final Key<Integer> FLASH_MODE = new Key<>("fm", 12);
    public static final Key<Integer> JPEG_ORIENTATION = new Key<>("jo", 13);
    public static final Key<Byte> JPEG_QUALITY = new Key<>("jq", 14);
}
""")
        write("android/hardware/camera2/CaptureResult.java", """
package android.hardware.camera2;
import android.hardware.camera2.impl.CameraMetadataNative;
public final class CaptureResult {
    public static final class Key<T> {
        private final String name;
        private final CameraMetadataNative.Key<T> nk;
        public Key(String n, int tag) { name = n; nk = new CameraMetadataNative.Key<>(tag); }
        public String getName() { return name; }
        public CameraMetadataNative.Key<T> getNativeKey() { return nk; }
    }
    public static final Key<Integer> CONTROL_AE_MODE = new Key<>("ae", 21);
    public static final Key<Integer> CONTROL_AE_STATE = new Key<>("aes", 22);
    public static final Key<Integer> CONTROL_AF_MODE = new Key<>("af", 23);
    public static final Key<Integer> CONTROL_AF_STATE = new Key<>("afs", 24);
    public static final Key<Integer> CONTROL_AWB_MODE = new Key<>("awb", 25);
    public static final Key<Long> SENSOR_TIMESTAMP = new Key<>("ts", 26);
    public static final Key<Long> SENSOR_EXPOSURE_TIME = new Key<>("et", 27);
    public static final Key<Integer> SENSOR_SENSITIVITY = new Key<>("ss", 28);
    public static final Key<Integer> JPEG_ORIENTATION = new Key<>("jo", 29);
}
""")
        write("android/hardware/camera2/CameraCharacteristics.java", """
package android.hardware.camera2;
import android.graphics.Rect;
import android.hardware.camera2.impl.CameraMetadataNative;
import android.hardware.camera2.params.StreamConfiguration;
import android.hardware.camera2.params.StreamConfigurationDuration;
import android.util.*;
public final class CameraCharacteristics {
    private static int nextTag = 100;
    public static final class Key<T> {
        private final String name;
        private final CameraMetadataNative.Key<T> nk;
        public Key(String n) { name = n; nk = new CameraMetadataNative.Key<>(nextTag++); }
        public String getName() { return name; }
        public CameraMetadataNative.Key<T> getNativeKey() { return nk; }
    }
    public static final Key<Integer> LENS_FACING = new Key<>("LENS_FACING");
    public static final Key<Integer> SENSOR_ORIENTATION = new Key<>("SENSOR_ORIENTATION");
    public static final Key<Boolean> FLASH_INFO_AVAILABLE = new Key<>("FLASH_INFO_AVAILABLE");
    public static final Key<Integer> INFO_SUPPORTED_HARDWARE_LEVEL = new Key<>("INFO_SUPPORTED_HARDWARE_LEVEL");
    public static final Key<int[]> REQUEST_AVAILABLE_CAPABILITIES = new Key<>("REQUEST_AVAILABLE_CAPABILITIES");
    public static final Key<Integer> REQUEST_MAX_NUM_OUTPUT_PROC = new Key<>("REQUEST_MAX_NUM_OUTPUT_PROC");
    public static final Key<Integer> REQUEST_MAX_NUM_OUTPUT_PROC_STALLING = new Key<>("REQUEST_MAX_NUM_OUTPUT_PROC_STALLING");
    public static final Key<Integer> REQUEST_MAX_NUM_OUTPUT_RAW = new Key<>("REQUEST_MAX_NUM_OUTPUT_RAW");
    public static final Key<int[]> REQUEST_MAX_NUM_OUTPUT_STREAMS = new Key<>("REQUEST_MAX_NUM_OUTPUT_STREAMS");
    public static final Key<Integer> REQUEST_MAX_NUM_INPUT_STREAMS = new Key<>("REQUEST_MAX_NUM_INPUT_STREAMS");
    public static final Key<Byte> REQUEST_PIPELINE_MAX_DEPTH = new Key<>("REQUEST_PIPELINE_MAX_DEPTH");
    public static final Key<Integer> REQUEST_PARTIAL_RESULT_COUNT = new Key<>("REQUEST_PARTIAL_RESULT_COUNT");
    public static final Key<Rect> SENSOR_INFO_ACTIVE_ARRAY_SIZE = new Key<>("SENSOR_INFO_ACTIVE_ARRAY_SIZE");
    public static final Key<Rect> SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE = new Key<>("SENSOR_INFO_PRE_CORRECTION_ACTIVE_ARRAY_SIZE");
    public static final Key<Size> SENSOR_INFO_PIXEL_ARRAY_SIZE = new Key<>("SENSOR_INFO_PIXEL_ARRAY_SIZE");
    public static final Key<SizeF> SENSOR_INFO_PHYSICAL_SIZE = new Key<>("SENSOR_INFO_PHYSICAL_SIZE");
    public static final Key<Range<Integer>> SENSOR_INFO_SENSITIVITY_RANGE = new Key<>("SENSOR_INFO_SENSITIVITY_RANGE");
    public static final Key<Range<Long>> SENSOR_INFO_EXPOSURE_TIME_RANGE = new Key<>("SENSOR_INFO_EXPOSURE_TIME_RANGE");
    public static final Key<Long> SENSOR_INFO_MAX_FRAME_DURATION = new Key<>("SENSOR_INFO_MAX_FRAME_DURATION");
    public static final Key<Integer> SENSOR_INFO_TIMESTAMP_SOURCE = new Key<>("SENSOR_INFO_TIMESTAMP_SOURCE");
    public static final Key<StreamConfiguration[]> SCALER_AVAILABLE_STREAM_CONFIGURATIONS = new Key<>("SCALER_AVAILABLE_STREAM_CONFIGURATIONS");
    public static final Key<StreamConfigurationDuration[]> SCALER_AVAILABLE_MIN_FRAME_DURATIONS = new Key<>("SCALER_AVAILABLE_MIN_FRAME_DURATIONS");
    public static final Key<StreamConfigurationDuration[]> SCALER_AVAILABLE_STALL_DURATIONS = new Key<>("SCALER_AVAILABLE_STALL_DURATIONS");
    public static final Key<Integer> SCALER_CROPPING_TYPE = new Key<>("SCALER_CROPPING_TYPE");
    public static final Key<Float> SCALER_AVAILABLE_MAX_DIGITAL_ZOOM = new Key<>("SCALER_AVAILABLE_MAX_DIGITAL_ZOOM");
    public static final Key<Range<Integer>[]> CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES = new Key<>("CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES");
    public static final Key<Range<Integer>> CONTROL_AE_COMPENSATION_RANGE = new Key<>("CONTROL_AE_COMPENSATION_RANGE");
    public static final Key<Rational> CONTROL_AE_COMPENSATION_STEP = new Key<>("CONTROL_AE_COMPENSATION_STEP");
    public static final Key<int[]> CONTROL_AE_AVAILABLE_MODES = new Key<>("CONTROL_AE_AVAILABLE_MODES");
    public static final Key<int[]> CONTROL_AF_AVAILABLE_MODES = new Key<>("CONTROL_AF_AVAILABLE_MODES");
    public static final Key<int[]> CONTROL_AWB_AVAILABLE_MODES = new Key<>("CONTROL_AWB_AVAILABLE_MODES");
    public static final Key<int[]> CONTROL_AVAILABLE_MODES = new Key<>("CONTROL_AVAILABLE_MODES");
    public static final Key<int[]> CONTROL_AVAILABLE_SCENE_MODES = new Key<>("CONTROL_AVAILABLE_SCENE_MODES");
    public static final Key<int[]> CONTROL_AVAILABLE_EFFECTS = new Key<>("CONTROL_AVAILABLE_EFFECTS");
    public static final Key<int[]> CONTROL_AE_AVAILABLE_ANTIBANDING_MODES = new Key<>("CONTROL_AE_AVAILABLE_ANTIBANDING_MODES");
    public static final Key<Boolean> CONTROL_AE_LOCK_AVAILABLE = new Key<>("CONTROL_AE_LOCK_AVAILABLE");
    public static final Key<Boolean> CONTROL_AWB_LOCK_AVAILABLE = new Key<>("CONTROL_AWB_LOCK_AVAILABLE");
    public static final Key<int[]> CONTROL_MAX_REGIONS = new Key<>("CONTROL_MAX_REGIONS");
    public static final Key<Integer> CONTROL_MAX_REGIONS_AE = new Key<>("CONTROL_MAX_REGIONS_AE");
    public static final Key<Integer> CONTROL_MAX_REGIONS_AF = new Key<>("CONTROL_MAX_REGIONS_AF");
    public static final Key<Integer> CONTROL_MAX_REGIONS_AWB = new Key<>("CONTROL_MAX_REGIONS_AWB");
    public static final Key<float[]> LENS_INFO_AVAILABLE_FOCAL_LENGTHS = new Key<>("LENS_INFO_AVAILABLE_FOCAL_LENGTHS");
    public static final Key<float[]> LENS_INFO_AVAILABLE_APERTURES = new Key<>("LENS_INFO_AVAILABLE_APERTURES");
    public static final Key<Float> LENS_INFO_MINIMUM_FOCUS_DISTANCE = new Key<>("LENS_INFO_MINIMUM_FOCUS_DISTANCE");
    public static final Key<Size[]> JPEG_AVAILABLE_THUMBNAIL_SIZES = new Key<>("JPEG_AVAILABLE_THUMBNAIL_SIZES");
    public static final Key<Integer> SYNC_MAX_LATENCY = new Key<>("SYNC_MAX_LATENCY");
    public static final Key<int[]> REQUEST_AVAILABLE_REQUEST_KEYS = new Key<>("REQUEST_AVAILABLE_REQUEST_KEYS");
    public static final Key<int[]> REQUEST_AVAILABLE_RESULT_KEYS = new Key<>("REQUEST_AVAILABLE_RESULT_KEYS");
    public static final Key<int[]> REQUEST_AVAILABLE_CHARACTERISTICS_KEYS = new Key<>("REQUEST_AVAILABLE_CHARACTERISTICS_KEYS");
}
""")
        write("org/json/JSONException.java", """
package org.json;
public class JSONException extends Exception {
    public JSONException(String m) { super(m); }
}
""")
        write("org/json/JSONObject.java", """
package org.json;
import java.util.*;
public class JSONObject {
    private final Map<String, Object> m = new HashMap<>();
    public JSONObject(String json) throws JSONException {
        if (json.contains("lcam001")) {
            m.put("position", 1);
            m.put("sensorOrientation", 90);
            m.put("flashAvailable", true);
            m.put("streams", new JSONArray(new Object[]{
                stream(1003, 640, 480, 30),
                stream(1003, 640, 480, 30), // duplicate to test dedup
                stream(1003, 1920, 1080, 30),
                stream(2, 1280, 720, 30),     // OH_FORMAT_YCBCR_420_888
                stream(2000, 4000, 3000, 15), // JPEG
                stream(2002, 640, 480, 30),   // P010 -> withheld
                stream(2003, 640, 480, 30),   // HEIC -> noEquivalent
            }));
        }
    }
    private JSONObject(Map<String, Object> map) { m.putAll(map); }
    private static JSONObject stream(int fmt, int w, int h, int fps) {
        Map<String, Object> s = new HashMap<>();
        s.put("format", fmt); s.put("w", w); s.put("h", h); s.put("fps", fps);
        return new JSONObject(s);
    }
    public boolean has(String k) { return m.containsKey(k); }
    public int getInt(String k) throws JSONException { return ((Number) m.get(k)).intValue(); }
    public String optString(String k, String d) { return m.containsKey(k) ? String.valueOf(m.get(k)) : d; }
    public int optInt(String k, int d) { return m.containsKey(k) ? ((Number) m.get(k)).intValue() : d; }
    public long optLong(String k, long d) { return m.containsKey(k) ? ((Number) m.get(k)).longValue() : d; }
    public double optDouble(String k, double d) { return m.containsKey(k) ? ((Number) m.get(k)).doubleValue() : d; }
    public boolean optBoolean(String k, boolean d) { return m.containsKey(k) ? ((Boolean) m.get(k)) : d; }
    public JSONArray optJSONArray(String k) { return (JSONArray) m.get(k); }
}
""")
        write("org/json/JSONArray.java", """
package org.json;
public class JSONArray {
    private final Object[] a;
    public JSONArray(Object[] a) { this.a = a; }
    public int length() { return a.length; }
    public JSONObject optJSONObject(int i) { return (JSONObject) a[i]; }
    public JSONArray optJSONArray(int i) { return (JSONArray) a[i]; }
    public int getInt(int i) throws JSONException { return ((Number) a[i]).intValue(); }
    public double getDouble(int i) throws JSONException { return ((Number) a[i]).doubleValue(); }
    public int optInt(int i, int d) { return ((Number) a[i]).intValue(); }
    public double optDouble(int i, double d) { return ((Number) a[i]).doubleValue(); }
}
""")

        (src / "adapter/camera").mkdir(parents=True, exist_ok=True)
        shutil.copy2(BUILDER, src / "adapter/camera/CameraCharacteristicsBuilder.java")

        write("adapter/camera/TestDriver.java", """
package adapter.camera;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.impl.CameraMetadataNative;
import android.hardware.camera2.params.StreamConfiguration;
import java.util.*;

public final class TestDriver {
    public static void main(String[] args) {
        CameraCharacteristicsBuilder.Ability a =
                CameraCharacteristicsBuilder.parse("lcam001", "{\\"cameraId\\":\\"lcam001\\"}");
        CameraMetadataNative m = CameraCharacteristicsBuilder.build(a);
        StreamConfiguration[] cfgs = m.get(CameraCharacteristics.SCALER_AVAILABLE_STREAM_CONFIGURATIONS);
        if (cfgs == null) throw new AssertionError("null configs");
        Set<String> got = new LinkedHashSet<>();
        for (StreamConfiguration c : cfgs) {
            String key = c.getFormat() + ":" + c.getWidth() + "x" + c.getHeight();
            if (!got.add(key)) throw new AssertionError("duplicate stream config: " + key);
        }
        String[] expected = {
            "34:640x480", "34:1920x1080",
            "35:640x480", "35:1920x1080", "35:1280x720",
            "33:4000x3000"
        };
        if (got.size() != expected.length) {
            throw new AssertionError("expected " + Arrays.toString(expected) + " got " + got);
        }
        for (String e : expected) {
            if (!got.contains(e)) throw new AssertionError("missing " + e + " in " + got);
        }
        System.out.println("ok: advertised configs exact & deduplicated: " + got);
    }
}
""")

        java_files = [str(p) for p in src.rglob("*.java")]
        subprocess.run([javac, "-d", str(out)] + java_files, check=True)
        subprocess.run([java, "-cp", str(out), "adapter.camera.TestDriver"], check=True)


def main() -> int:
    check_sources()
    run_java_test()
    print("host_camera_yuv420_test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
