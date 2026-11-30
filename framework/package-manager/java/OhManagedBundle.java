package adapter.packagemanager;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipOutputStream;

/**
 * Makes an installed Android app's own OH bundle (ADR-0008 managed launch) from the source Westlake host HAP, on the
 * device: what manifest's make_managed_bundle.py does on a PC, plus the app's name and launcher icon.
 *
 * The bundle keeps the host's program; module.json changes (as make_managed_bundle.py changes it):
 * - the bundle name is the Android package, so OH installs the app under its own uid, data and token;
 * - the module's and the ability's srcEntry are dotted class names (package.MainAbilityStage, package.MainAbility):
 *   OH's application manager then asks the CJAppSpawn spawner for the process, which the spawn router serves;
 * - the one ability is named after the app's launcher activity (resolved against the package as Android does);
 * - the ability drops enable.remove.starting.window, and takes the launcher activity's orientation in OH's terms;
 * - only the network permissions stay requested.
 * Its resources are the app's own: resources.index (OhResourcesIndex) with app_name, app_icon and the host's
 * profiles, which the app and its ability name for their label and icon. The host's own media are dropped.
 * The unsigned HAP this writes is signed by the installer service before OH installs it.
 */
public final class OhManagedBundle {
    static final String MANAGED_DESCRIPTION = "Westlake managed launch (ADR-0008)";
    static final String[] NETWORK_PERMISSIONS = {"ohos.permission.INTERNET", "ohos.permission.GET_NETWORK_INFO"};
    static final String MODULE = "entry";
    static final String ICON_PATH = "resources/base/media/app_icon.png";
    private static final Pattern BUNDLE_NAME = Pattern.compile("[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z0-9_]+)+");
    private static final Pattern CLASS_NAME = Pattern.compile("[a-zA-Z_][a-zA-Z0-9_$]*(\\.[a-zA-Z_][a-zA-Z0-9_$]*)+");
    /** Android ActivityInfo.screenOrientation -> OH ability orientation; -1 (unspecified) and 5 (nosensor): none. */
    private static final Map<Integer, String> ORIENTATIONS = new HashMap<>();
    static {
        ORIENTATIONS.put(0, "landscape");
        ORIENTATIONS.put(1, "portrait");
        ORIENTATIONS.put(2, "auto_rotation_restricted");
        ORIENTATIONS.put(3, "follow_recent");
        ORIENTATIONS.put(4, "auto_rotation");
        ORIENTATIONS.put(6, "auto_rotation_landscape");
        ORIENTATIONS.put(7, "auto_rotation_portrait");
        ORIENTATIONS.put(8, "landscape_inverted");
        ORIENTATIONS.put(9, "portrait_inverted");
        ORIENTATIONS.put(10, "auto_rotation");
        ORIENTATIONS.put(11, "auto_rotation_landscape_restricted");
        ORIENTATIONS.put(12, "auto_rotation_portrait_restricted");
        ORIENTATIONS.put(13, "auto_rotation_restricted");
        ORIENTATIONS.put(14, "locked");
    }

    private OhManagedBundle() {}

    /** An activity name as Android resolves it (PackageParser.buildClassName). */
    static String className(String packageName, String name) {
        if (name.startsWith(".")) return packageName + name;
        if (name.indexOf('.') < 0) return packageName + "." + name;
        return name;
    }

    /**
     * The host's module.json changed into the app's bundle. labelId and iconId are the app's resources in the new
     * index; profiles maps a profile name ($profile:<name>) to its id there.
     */
    static JSONObject managedModule(JSONObject host, String packageName, String activity, int orientation,
            int labelId, int iconId, Map<String, Integer> profiles) throws JSONException {
        if (!BUNDLE_NAME.matcher(packageName).matches() || packageName.length() < 7 || packageName.length() > 128) {
            throw new IllegalArgumentException("not an OH bundle name: " + packageName);
        }
        activity = className(packageName, activity);
        if (!CLASS_NAME.matcher(activity).matches() || activity.length() > 127) {
            throw new IllegalArgumentException("not an activity class name usable as an OH ability name: " + activity);
        }
        JSONObject result = new JSONObject(host.toString());
        JSONObject app = result.getJSONObject("app");
        if (!app.getString("bundleName").startsWith("org.westlake.")) {
            throw new IllegalArgumentException("only a source Westlake host HAP can become a managed bundle");
        }
        app.put("bundleName", packageName);
        label(app, labelId, iconId);
        JSONObject entry = result.getJSONObject("module");
        JSONArray abilities = entry.optJSONArray("abilities");
        if (abilities == null || abilities.length() != 1) {
            throw new IllegalArgumentException("the host HAP must declare exactly one ability");
        }
        JSONObject ability = abilities.getJSONObject(0);
        entry.put("srcEntry", packageName + ".MainAbilityStage");
        entry.put("description", MANAGED_DESCRIPTION);
        ability.put("srcEntry", packageName + ".MainAbility");
        JSONArray metadata = ability.optJSONArray("metadata");
        if (metadata != null) {
            JSONArray kept = new JSONArray();
            for (int i = 0; i < metadata.length(); i++) {
                JSONObject m = metadata.getJSONObject(i);
                if (!"enable.remove.starting.window".equals(m.optString("name"))) kept.put(m);
            }
            if (kept.length() > 0) ability.put("metadata", kept); else ability.remove("metadata");
        }
        String oldName = ability.getString("name");
        ability.put("name", activity);
        String oh = ORIENTATIONS.get(orientation);
        if (oh != null) ability.put("orientation", oh);
        label(ability, labelId, iconId);
        entry.put("mainElement", activity);
        JSONArray permissions = entry.optJSONArray("requestPermissions");
        JSONArray kept = new JSONArray();
        if (permissions != null) {
            for (int i = 0; i < permissions.length(); i++) {
                JSONObject permission = permissions.getJSONObject(i);
                boolean network = false;
                for (String name : NETWORK_PERMISSIONS) network |= name.equals(permission.optString("name"));
                if (!network) continue;
                JSONObject scene = permission.optJSONObject("usedScene");
                JSONArray used = scene == null ? null : scene.optJSONArray("abilities");
                if (used != null) {
                    JSONArray renamed = new JSONArray();
                    for (int j = 0; j < used.length(); j++) {
                        String name = used.getString(j);
                        renamed.put(name.equals(oldName) ? activity : name);
                    }
                    scene.put("abilities", renamed);
                }
                kept.put(permission);
            }
        }
        entry.put("requestPermissions", kept);
        // A module field naming a profile ($profile:main_pages) takes that profile's id in the new index.
        for (String key : names(entry)) {
            Object value = entry.opt(key);
            if (value instanceof String && ((String) value).startsWith("$profile:")) {
                Integer id = profiles.get(((String) value).substring("$profile:".length()));
                if (id != null) entry.put(key + "Id", (int) id);
            }
        }
        return result;
    }

    private static void label(JSONObject o, int labelId, int iconId) throws JSONException {
        o.put("label", "$string:app_name");
        o.put("labelId", labelId);
        o.put("icon", "$media:app_icon");
        o.put("iconId", iconId);
    }

    private static List<String> names(JSONObject o) {
        List<String> names = new ArrayList<>();
        for (java.util.Iterator<String> it = o.keys(); it.hasNext(); ) names.add(it.next());
        return names;
    }

    /**
     * Writes the app's unsigned bundle to out from the host HAP: module.json and resources changed, everything else
     * (the host's program) as it is.
     */
    public static void make(File hostHap, File out, String packageName, String activity, int orientation,
            String label, byte[] iconPng) throws IOException {
        try (ZipFile host = new ZipFile(hostHap)) {
            JSONObject module = new JSONObject(new String(read(host, "module.json"), StandardCharsets.UTF_8));
            OhResourcesIndex index = new OhResourcesIndex();
            int labelId = index.add(OhResourcesIndex.TYPE_STRING, "app_name", label);
            int iconId = index.add(OhResourcesIndex.TYPE_MEDIA, "app_icon", MODULE + "/" + ICON_PATH);
            Map<String, Integer> profiles = new HashMap<>();
            List<String> profileFiles = new ArrayList<>();
            for (Enumeration<? extends ZipEntry> e = host.entries(); e.hasMoreElements(); ) {
                String name = e.nextElement().getName();
                if (name.startsWith("resources/base/profile/") && name.endsWith(".json")) profileFiles.add(name);
            }
            java.util.Collections.sort(profileFiles);
            for (String file : profileFiles) {
                String name = file.substring(file.lastIndexOf('/') + 1, file.length() - ".json".length());
                profiles.put(name, index.add(OhResourcesIndex.TYPE_PROFILE, name, MODULE + "/" + file));
            }
            JSONObject managed = managedModule(module, packageName, activity, orientation, labelId, iconId, profiles);
            // ResourceTable.txt as restool writes it: "<type> <name> 0x%08x" lines, no newline at the end.
            List<String> lines = new ArrayList<>();
            lines.add(String.format("string app_name 0x%08x", labelId));
            lines.add(String.format("media app_icon 0x%08x", iconId));
            for (String file : profileFiles) {
                String name = file.substring(file.lastIndexOf('/') + 1, file.length() - ".json".length());
                lines.add(String.format("profile %s 0x%08x", name, profiles.get(name)));
            }
            String table = String.join("\n", lines);
            try (ZipOutputStream zip = new ZipOutputStream(new FileOutputStream(out))) {
                for (Enumeration<? extends ZipEntry> e = host.entries(); e.hasMoreElements(); ) {
                    ZipEntry entry = e.nextElement();
                    String name = entry.getName();
                    if (name.equals("module.json") || name.equals("resources.index")
                            || name.equals("ResourceTable.txt") || name.startsWith("resources/base/media/")) {
                        continue;
                    }
                    put(zip, name, read(host, name), entry.getMethod() == ZipEntry.STORED);
                }
                // Stored as the host HAP stores its own resources.
                put(zip, "module.json", managed.toString().getBytes(StandardCharsets.UTF_8), true);
                put(zip, "resources.index", index.toBytes(), true);
                put(zip, "ResourceTable.txt", table.getBytes(StandardCharsets.UTF_8), true);
                put(zip, ICON_PATH, iconPng, true);
            }
        } catch (JSONException e) {
            throw new IOException("module.json: " + e.getMessage(), e);
        }
    }

    private static byte[] read(ZipFile zip, String name) throws IOException {
        ZipEntry entry = zip.getEntry(name);
        if (entry == null) throw new IOException("no " + name + " in " + zip.getName());
        try (InputStream in = zip.getInputStream(entry)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[65536];
            for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            return out.toByteArray();
        }
    }

    // Native libraries and the resource index stay uncompressed, as OH loads them from the HAP in place.
    private static void put(ZipOutputStream zip, String name, byte[] data, boolean stored) throws IOException {
        ZipEntry entry = new ZipEntry(name);
        if (stored) {
            CRC32 crc = new CRC32();
            crc.update(data);
            entry.setMethod(ZipEntry.STORED);
            entry.setSize(data.length);
            entry.setCompressedSize(data.length);
            entry.setCrc(crc.getValue());
        }
        entry.setTime(315532800000L);   // 1980-01-01, as the host HAP's entries
        zip.putNextEntry(entry);
        zip.write(data);
        zip.closeEntry();
    }

    // A check against the PC tools' bundle: java ... OhManagedBundle <host hap> <out hap> <package> <activity> <label> <icon png>
    public static void main(String[] args) throws Exception {
        byte[] icon = java.nio.file.Files.readAllBytes(java.nio.file.Paths.get(args[5]));
        make(new File(args[0]), new File(args[1]), args[2], args[3], -1, args[4], icon);
        System.out.println("MANAGED_BUNDLE " + args[2] + " -> " + args[1]);
    }
}
