import java.util.concurrent.ConcurrentHashMap;

public class WindowContextHost {
    interface IBinder {}
    static class Bundle {
        final String key;
        Bundle(String key) { this.key = key; }
        boolean containsKey(String value) { return key.equals(value); }
    }
    static class RemoteException extends Exception {}
    static class Display {
        static final int DEFAULT_DISPLAY = 0;
    }
    static class DisplayInfo {
        int logicalWidth = 1080;
        int logicalHeight = 2400;
        int logicalDensityDpi = 480;
        int rotation = 0;
    }
    static class WindowManager {
        static class LayoutParams {
            static final int FIRST_APPLICATION_WINDOW = 1;
            static final int LAST_APPLICATION_WINDOW = 99;
        }
    }
    static class AdapterLog {
        static void noEquiv(String tag, String message) {}
        static void w(String tag, String message) {}
    }
    static class Rect {
        int width;
        int height;
        Rect(int left, int top, int right, int bottom) {
            width = right - left;
            height = bottom - top;
        }
        boolean isEmpty() { return width <= 0 || height <= 0; }
    }
    static class WindowConfiguration {
        static final int WINDOWING_MODE_FULLSCREEN = 1;
        static final int ACTIVITY_TYPE_STANDARD = 1;
        Rect bounds = new Rect(0, 0, 0, 0);
        Rect getBounds() { return bounds; }
        Rect appBounds;
        int rotation, displayRotation;
        Rect getAppBounds() { return appBounds; }
        Rect getMaxBounds() { return bounds; }
        int getWindowingMode() { return WINDOWING_MODE_FULLSCREEN; }
        void setBounds(Rect value) { bounds = value; }
        void setAppBounds(Rect value) { appBounds = value; }
        void setMaxBounds(Rect value) {}
        void setWindowingMode(int value) {}
        void setActivityType(int value) {}
        void setRotation(int value) { rotation = value; }
        void setDisplayRotation(int value) { displayRotation = value; }
    }
    static class Resources {
        static Resources getSystem() { return new Resources(); }
        int getIdentifier(String name, String kind, String source) { return 0; }
        void getValue(int id, TypedValue value, boolean resolve) {}
        float getDimension(int id) { return 0; }
        DisplayMetrics getDisplayMetrics() { return new DisplayMetrics(); }
    }
    static class DisplayMetrics {
        static final int DENSITY_DEFAULT = 160;
        float density = 1;
    }
    static class TypedValue {
        static final int TYPE_DIMENSION = 5;
        static final int COMPLEX_UNIT_SHIFT = 0;
        static final int COMPLEX_UNIT_MASK = 15;
        static final int COMPLEX_UNIT_DIP = 1;
        int type;
        int data;
        static float complexToFloat(int value) { return value; }
    }
    static class Configuration {
        static final int ORIENTATION_LANDSCAPE = 2;
        static final int ORIENTATION_PORTRAIT = 1;
        int densityDpi, smallestScreenWidthDp, orientation;
        String locale;
        int screenWidthDp;
        int screenHeightDp;
        final WindowConfiguration windowConfiguration = new WindowConfiguration();
        Configuration() {}
        Configuration(Configuration other) {
            locale = other.locale;
            screenWidthDp = other.screenWidthDp;
            screenHeightDp = other.screenHeightDp;
            windowConfiguration.bounds.width = other.windowConfiguration.bounds.width;
            windowConfiguration.bounds.height = other.windowConfiguration.bounds.height;
        }
    }
    static class ActivityThread {
        static ActivityThread current;
        final Configuration config;
        ActivityThread(Configuration config) { this.config = config; }
        static ActivityThread currentActivityThread() { return current; }
        Configuration getConfiguration() { return config; }
    }
    /* STUB DISPLAY START */
    static class DisplayManagerAdapter {
        static final DisplayManagerAdapter INSTANCE = new DisplayManagerAdapter();
        static DisplayInfo info = new DisplayInfo();
        static boolean unavailable;
        static int queries;
        static DisplayManagerAdapter getInstance() { return INSTANCE; }
        DisplayInfo getWindowContextDisplayInfo(int id) {
            return getDisplayInfo(id);
        }
        DisplayInfo getDisplayInfo(int id) {
            queries++;
            if (id != Display.DEFAULT_DISPLAY) return null;
            if (unavailable) throw new IllegalStateException();
            return info;
        }
    }
    /* STUB DISPLAY END */
    /* DISPLAY CONFIGURATION BUILDER */
    static class android {
        static class app {
            interface IApplicationThread {}
        }
        static class window {
            record WindowContextInfo(Configuration configuration, int displayId) {}
        }
    }
    private static final String TAG = "host";
    /* PRODUCTION */

    static class Client implements IBinder {
        android.window.WindowContextInfo configuration;
    }

    // Mirrors the AOSP controller's initial attach and configuration hand-off.
    boolean attach(Client client, int type, int displayId) throws RemoteException {
        var info = attachWindowContextToDisplayArea(null, client, type, displayId, null);
        if (info == null) return false;
        client.configuration = info;
        return true;
    }

    static void check(boolean condition, String reason) {
        if (!condition) throw new AssertionError(reason);
    }

    public static void main(String[] args) throws RemoteException {
        WindowContextHost adapter = new WindowContextHost();
        Configuration initial = new Configuration();
        DisplayConfigurationBuilder.apply(initial, 720, 1280, 160, 0);
        initial.locale = "fixture-locale";
        ActivityThread.current = new ActivityThread(initial);
        Client client = new Client();
        check(adapter.attach(client, 2, 0), "application attach refused");
        check(client.configuration.displayId() == 0, "configuration display differs");
        Configuration delivered = client.configuration.configuration();
        check(delivered != initial && delivered.screenWidthDp == 360 && delivered.screenHeightDp == 800
                && delivered.windowConfiguration.getBounds().width == 1080
                && delivered.windowConfiguration.getBounds().height == 2400
                && delivered.windowConfiguration.getAppBounds().height == 2400,
                "display area geometry invalid");
        check(delivered.locale == null, "process locale frozen");
        delivered.windowConfiguration.getBounds().width = 1;
        check(initial.windowConfiguration.getBounds().width == 720, "configuration aliased source");
        for (int type : new int[] {2003, 2038, 0, -1, 100, 1999}) {
            Client denied = new Client();
            check(!adapter.attach(denied, type, 0), "invalid type accepted: " + type);
            check(!adapter.reparentWindowContextToDisplayArea(null, denied, 0), "refused token registered");
        }
        int queriesBeforeDenials = DisplayManagerAdapter.queries;
        for (int display : new int[] {1, -1}) {
            check(!adapter.attach(new Client(), 2, display), "non-default display attached");
            check(DisplayManagerAdapter.queries == queriesBeforeDenials, "non-default display was queried");
            check(!adapter.reparentWindowContextToDisplayArea(null, client, display), "non-default reparent accepted");
        }
        check(adapter.attachWindowContextToDisplayArea(null, null, 2, 0, null) == null, "null token attached");
        for (String key : new String[] {"android.activity.launchTaskDisplayAreaToken",
                "android.activity.launchTaskDisplayAreaFeatureId"}) {
            Client denied = new Client();
            check(adapter.attachWindowContextToDisplayArea(null, denied, 2, 0, new Bundle(key)) == null,
                    "explicit task display area attached");
            check(!adapter.reparentWindowContextToDisplayArea(null, denied, 0),
                    "explicit task display area registered");
        }
        check(!adapter.reparentWindowContextToDisplayArea(null, null, 0), "null token reparented");
        adapter.detachWindowContext(null);
        check(!adapter.reparentWindowContextToDisplayArea(null, new Client(), 0), "unknown token reparented");
        check(adapter.reparentWindowContextToDisplayArea(null, client, 0), "attached token cannot reparent");
        for (int type : new int[] {1, 99}) {
            Client boundary = new Client();
            check(adapter.attach(boundary, type, 0), "application endpoint refused");
            adapter.detachWindowContext(boundary);
        }
        adapter.detachWindowContext(client);
        adapter.detachWindowContext(client);
        check(!adapter.reparentWindowContextToDisplayArea(null, client, 0), "detached token remains registered");
        check(adapter.attach(client, 2, 0), "detached token cannot attach again");
        check(adapter.attachWindowContextToWindowToken(null, client, new Client()) == null, "window token stub opened");
        check(adapter.attachWindowContextToDisplayContent(null, client, 0) == null, "display-content stub opened");

        ActivityThread.current = null;
        Client fallback = new Client();
        check(adapter.attach(fallback, 2, 0), "display configuration fallback refused");
        check(fallback.configuration.configuration().screenWidthDp == 360
                && fallback.configuration.configuration().windowConfiguration.bounds.width == 1080,
                "default display geometry not used");
        DisplayManagerAdapter.info.logicalWidth = 2400;
        DisplayManagerAdapter.info.logicalHeight = 1080;
        DisplayManagerAdapter.info.rotation = 1;
        Client rotated = new Client();
        check(adapter.attach(rotated, 2, 0), "rotated display refused");
        var landscape = rotated.configuration.configuration();
        check(landscape.windowConfiguration.rotation == 1 && landscape.windowConfiguration.displayRotation == 1
                && landscape.screenWidthDp == 800 && landscape.screenHeightDp == 360,
                "rotation or landscape bounds lost");
        DisplayManagerAdapter.info.logicalDensityDpi = 0;
        Client zeroDpi = new Client();
        check(!adapter.attach(zeroDpi, 2, 0), "zero DPI accepted");
        check(!adapter.reparentWindowContextToDisplayArea(null, zeroDpi, 0), "zero DPI token registered");
        DisplayManagerAdapter.info.logicalDensityDpi = 480;
        DisplayManagerAdapter.info.logicalWidth = 0;
        Client unproved = new Client();
        check(!adapter.attach(unproved, 2, 0), "invalid geometry accepted");
        check(!adapter.reparentWindowContextToDisplayArea(null, unproved, 0), "invalid geometry registered");
        DisplayManagerAdapter.info.logicalWidth = 1; // Positive pixels, but 0 dp at 480 dpi.
        check(!adapter.attach(unproved, 2, 0), "zero dp geometry accepted");
        check(!adapter.reparentWindowContextToDisplayArea(null, unproved, 0), "zero dp geometry registered");
        DisplayManagerAdapter.unavailable = true;
        check(!adapter.attach(unproved, 2, 0), "unavailable display accepted");
        System.out.println("WINDOWCONTEXT_CONTRACT_PASS");
    }
}
