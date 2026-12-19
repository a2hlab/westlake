/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;

import java.util.Set;
import org.json.JSONObject;
import org.json.JSONTokener;

/** Fresh authenticated BMS result; failure is never evidence of absence. */
public record BmsMinimalPackageRecord(Status status, BmsInstallationIdentity identity,
        boolean enabled, long versionCode) {
    public enum Status { PRESENT, ABSENT, DENIED, READ_FAILED, DISABLED }
    private static final Set<String> PRESENT_KEYS = Set.of("status", "name", "uid", "user", "appIndex",
            "bundleType", "codePath", "fingerprint", "enabled", "installTime", "updateTime", "versionCode");
    static BmsMinimalPackageRecord failed(Status status) {
        return new BmsMinimalPackageRecord(status, null, false, 0);
    }
    static BmsMinimalPackageRecord parse(String raw, String requested, int user) {
        try {
            if (raw == null || raw.length() > 65536) return failed(Status.READ_FAILED);
            JSONTokener input = new JSONTokener(raw);
            Object parsed = input.nextValue();
            if (!(parsed instanceof JSONObject j) || input.more()) return failed(Status.READ_FAILED);
            Status status = Status.valueOf(text(j, "status"));
            if (status != Status.PRESENT) {
                String canonical = "{\"status\":\"" + status.name() + "\"}";
                return failed(raw.equals(canonical) ? status : Status.READ_FAILED);
            }
            Set<String> keys = new java.util.HashSet<>();
            j.keys().forEachRemaining(keys::add);
            if (!keys.equals(PRESENT_KEYS))
                return failed(Status.READ_FAILED);
            long uid = number(j, "uid");
            if (uid < 0 || uid > Integer.MAX_VALUE || uid / 200000 != user || number(j, "user") != user
                    || number(j, "appIndex") != 0 || number(j, "bundleType") != 10
                    || !requested.equals(text(j, "name")) || !(j.get("enabled") instanceof Boolean))
                return failed(Status.READ_FAILED);
            String path = text(j, "codePath");
            if (!path.startsWith("/") || path.indexOf('\0') >= 0 ||
                    !java.nio.file.Path.of(path).normalize().toString().equals(path)) return failed(Status.READ_FAILED);
            BmsInstallationIdentity identity = new BmsInstallationIdentity(requested, (int)uid,
                    number(j, "installTime"), number(j, "updateTime"), path, text(j, "fingerprint"));
            long version = number(j, "versionCode");
            if (version < 0 || version > 0xffffffffL) return failed(Status.READ_FAILED);
            return new BmsMinimalPackageRecord(status, identity, (Boolean)j.get("enabled"), version);
        } catch (org.json.JSONException | IllegalArgumentException invalid) {
            return failed(Status.READ_FAILED);
        }
    }
    private static String text(JSONObject j, String key) throws org.json.JSONException {
        Object value = j.get(key);
        if (!(value instanceof String)) throw new IllegalArgumentException("Invalid BMS text");
        return (String)value;
    }
    private static long number(JSONObject j, String key) throws org.json.JSONException {
        Object value = j.get(key);
        if (!(value instanceof Integer || value instanceof Long)) throw new IllegalArgumentException("Invalid BMS number");
        return ((Number)value).longValue();
    }
    public void requireSame(BmsMinimalPackageRecord current) {
        if (status != Status.PRESENT || current.status != Status.PRESENT || enabled != current.enabled
                || versionCode != current.versionCode) throw new SecurityException("BMS record changed");
        identity.requireSame(current.identity);
    }
    String applicationInfoJson() {
        if (status != Status.PRESENT) return null;
        try {
            return new JSONObject().put("name", identity.packageName).put("uid", identity.uid)
                    .put("applicationInfo", new JSONObject().put("bundleType", 10).put("uid", identity.uid)
                    .put("codePath", identity.codePath).put("enabled", enabled)).toString();
        } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
    }
}
