package android.content;
public record ComponentName(String packageName, String className) {
    public String getPackageName() { return packageName; }
    public String getClassName() { return className; }
    public String flattenToShortString() { return packageName + "/" + className; }
    public static ComponentName unflattenFromString(String value) {
        String[] parts = value.split("/", 2);
        return parts.length == 2 ? new ComponentName(parts[0], parts[1]) : null;
    }
}
