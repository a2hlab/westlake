"""Recording stand-in for AdapterLog's [ROUTED] API, for host tests that compile an adapter
against a small AdapterLog fixture.  Same signatures as the production AdapterLog (tested by
host_adapterlog_routed_test.py); records "svc.method[CASE] field=value ..." per first sample so
a test can assert that a call site wrote exactly the expected line once.
"""

ROUTED_MEMBERS = r'''
    public enum RoutedField { RESULT, BRANCH, FLAG, SOURCE, OWNER, USER_ID }
    public static final java.util.List<String> routedLines = new java.util.ArrayList<>();
    private static final java.util.Set<String> routedSeen = new java.util.HashSet<>();
    public static final class RoutedKey {
        final String id;
        RoutedKey(String s, String m, String k) { id = s + "." + m + "[" + k + "]"; }
    }
    public static RoutedKey routedKey(String s, String m, String k) { return new RoutedKey(s, m, k); }
    public static Routed routedFirst(RoutedKey k) { return routedSeen.add(k.id) ? new Routed(k.id) : null; }
    public static void routedReset() { routedSeen.clear(); routedLines.clear(); }
    public static String routedLast() { return routedLines.isEmpty() ? null : routedLines.get(routedLines.size() - 1); }
    public static final class Routed {
        private final StringBuilder b;
        Routed(String id) { b = new StringBuilder(id); }
        private Routed put(RoutedField f, String v) {
            b.append(' ').append(f.name().toLowerCase(java.util.Locale.ROOT)).append('=').append(v);
            return this;
        }
        // Same value rules as AdapterLog.Routed.formatToken and its size kinds: anything else is INVALID.
        private static String token(String t, boolean className) {
            if (t == null || t.length() > 40) return "INVALID";
            return t.matches(className ? "[A-Za-z][A-Za-z0-9_]*" : "[A-Z][A-Z0-9_]{0,39}") ? t : "INVALID";
        }
        public Routed bool(RoutedField f, boolean v) { return put(f, String.valueOf(v)); }
        public Routed num(RoutedField f, long v) { return put(f, Long.toString(v)); }
        public Routed isNull(RoutedField f) { return put(f, "null"); }
        public Routed size(RoutedField f, String kind, int n) {
            boolean known = java.util.List.of("list", "map", "bundle", "array", "str").contains(kind);
            return put(f, !known || n < 0 ? "INVALID" : kind + "(" + n + ")");
        }
        public Routed thrown(RoutedField f, Class<? extends Throwable> c) {
            return put(f, c == null ? "INVALID" : "throw:" + token(c.getSimpleName(), true));
        }
        public Routed token(RoutedField f, String t) { return put(f, token(t, false)); }
        public void emit() { routedLines.add(b.toString()); }
    }
'''


def with_routed(fixture):
    """Insert the recording [ROUTED] API before the last closing brace of an AdapterLog fixture."""
    end = fixture.rstrip().rindex('}')
    return fixture[:end] + ROUTED_MEMBERS + fixture[end:]
