package adapter.packagemanager;
public final class ComponentEnabledPolicy {
    public static String key(String name, String component) { return name + "/" + component; }
    public static boolean isEnabled(boolean app, boolean component, String key, int flags) {
        return app && component;
    }
}
