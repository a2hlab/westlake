package adapter.packagemanager;

import android.content.pm.PackageParser;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * After Westlake's installer published a package the Play Store installed (InstallerSessions.publish), makes the app
 * an app OH starts from its home screen, on the device: its own managed OH bundle with its name and icon, and the
 * profile to sign it with; its native libraries as OH's loader needs them; and a request for the root helper
 * westlake_installd, which signs and installs the bundle, stages the app and registers it with the spawn router. What the PC did for every app the
 * Store installed (the phones' icon watcher: prep_apps.py, make_managed_bundle.py, sign_development_host.py and a
 * launch), with no PC.
 *
 * On with WESTLAKE_ONDEVICE_INSTALL=1 (a phone's Play Store host). Its inputs are in ASSETS, which the phone's
 * Westlake setup places: host.hap (the source Westlake host, unsigned), the OpenHarmony development signing files
 * under sign/ (the public sample credentials the PC signs with; westlake_installd signs with them and with
 * hap-sign-tool, OH's C++ signing tool built for the phone), and the board's global exports for the libraries'
 * rewrite.
 */
public final class OhAppInstaller {
    static final File ASSETS = new File("/data/service/el1/public/appspawnx/installer");
    static final File REQUESTS = new File("/data/service/el1/public/appspawnx/install-requests");
    private static final String TAG = "[WL-INSTALLER] ";

    private OhAppInstaller() {}

    static boolean enabled() {
        return "1".equals(System.getenv("WESTLAKE_ONDEVICE_INSTALL"));
    }

    /** Called once a package is published; works on a thread of its own. */
    static void published(String packageName) {
        if (!enabled()) return;
        Thread t = new Thread(() -> {
            try {
                prepare(packageName);
            } catch (Throwable e) {
                System.err.println(TAG + packageName + ": not made an OH app: " + e);
                // Exceptions that keep their reason in fields of their own, not in the message.
                for (Throwable c = e; c != null; c = c.getCause()) {
                    StringBuilder fields = new StringBuilder();
                    for (Class<?> k = c.getClass(); k != null && k != Throwable.class; k = k.getSuperclass()) {
                        for (java.lang.reflect.Field f : k.getDeclaredFields()) {
                            if (java.lang.reflect.Modifier.isStatic(f.getModifiers())) continue;
                            try { f.setAccessible(true); fields.append(' ').append(f.getName()).append('=').append(f.get(c)); }
                            catch (Throwable ignored) { }
                        }
                    }
                    System.err.println(TAG + "  cause " + c.getClass().getName() + ": " + c.getMessage() + fields);
                }
                e.printStackTrace();
            }
        }, "WestlakeOhAppInstaller");
        t.setDaemon(true);
        t.start();
    }

    /**
     * Called once a package is uninstalled: asks westlake_installd to remove the app's OH bundle (its home-screen icon
     * and data), its runtime and its registration with the spawn router. The request has only request.properties
     * (action=uninstall) and READY; it takes the package's name like an install request, so a pending install of the
     * same package is replaced by it.
     */
    static void removed(String packageName) {
        if (!enabled()) return;
        File work = new File(REQUESTS, "." + packageName + "-remove-" + Long.toHexString(System.currentTimeMillis()));
        try {
            deleteTree(work);
            if (!work.mkdirs()) throw new IOException("cannot create " + work);
            write(new File(work, "request.properties"), "action=uninstall\n".getBytes(StandardCharsets.UTF_8));
            write(new File(work, "READY"), new byte[0]);
            File request = new File(REQUESTS, packageName);
            deleteTree(request);
            if (!work.renameTo(request)) throw new IOException("cannot put the request in place");
            System.err.println(TAG + packageName + ": OH app removal requested");
        } catch (Throwable e) {
            deleteTree(work);
            System.err.println(TAG + packageName + ": OH app removal not requested: " + e);
        }
    }

    static void prepare(String packageName) throws Exception {
        long started = System.currentTimeMillis();
        File installed = new File(InstalledPackages.DIR, packageName);
        PackageParser.Package parsed = new PackageParser().parsePackage(installed, 0);
        PackageParser.Activity launcher = launcherActivity(parsed);
        if (launcher == null) throw new IOException("no launcher activity");
        File work = new File(REQUESTS, "." + packageName + "-" + Long.toHexString(started));
        deleteTree(work);
        if (!work.mkdirs()) throw new IOException("cannot create " + work);
        try {
            // 1. The app's managed bundle with its own name and icon, and its signing profile.
            OhAppIcon icon = OhAppIcon.read(installed, packageName);
            File unsigned = new File(work, "unsigned.hap");
            String activity = launchClass(launcher);
            OhManagedBundle.make(new File(ASSETS, "host.hap"), unsigned, packageName, activity,
                    launcher.info.screenOrientation, icon.label, icon.png);
            int compatible = profile(unsigned, packageName, work);
            // 2. Its native libraries, rewritten for OH's loader; the ones on libc++_shared go to Android's namespace.
            Map<String, byte[]> libs = nativeLibraries(installed);
            OhNativeLibraryCompat.BoardExports board = new OhNativeLibraryCompat.BoardExports(
                    words(new File(ASSETS, "board-global-exports.txt")), words(new File(ASSETS, "executable-exports.txt")));
            Set<String> local = OhNativeLibraryCompat.librariesBoundLocally(libs, board);
            File libDir = new File(work, "lib");
            libDir.mkdirs();
            for (Map.Entry<String, byte[]> e : libs.entrySet()) {
                byte[] fixed = OhNativeLibraryCompat.compat(e.getValue(), local.contains(e.getKey()), true, board);
                write(new File(libDir, e.getKey()), fixed != null ? fixed : e.getValue());
            }
            String targets = String.join(":", androidNamespaceTargets(libs));
            // 3. The request, READY last; then it takes the package's name for the helper.
            write(new File(work, "request.properties"), ("activity=" + activity + "\nnative_targets="
                    + targets + "\nnative_net_targets=\ncompatible_version=" + compatible + "\nlabel=" + icon.label.replace('\n', ' ') + "\n")
                    .getBytes(StandardCharsets.UTF_8));
            write(new File(work, "READY"), new byte[0]);
            File request = new File(REQUESTS, packageName);
            deleteTree(request);
            if (!work.renameTo(request)) throw new IOException("cannot put the request in place");
            System.err.println(TAG + packageName + ": OH app requested (" + icon.label + ", " + activity
                    + ", " + libs.size() + " libraries, " + (System.currentTimeMillis() - started) + " ms)");
        } catch (Throwable e) {
            deleteTree(work);
            throw e;
        }
    }

    /**
     * The app's launcher entry: the first enabled component with MAIN and LAUNCHER. It can be an
     * activity-alias (the parser lists aliases among the activities, with targetActivity set); apps switch
     * their launcher icon by enabling one alias and disabling the others, so a disabled one is passed over.
     */
    static PackageParser.Activity launcherActivity(PackageParser.Package parsed) {
        for (PackageParser.Activity a : parsed.activities) {
            if (!a.info.enabled) continue;
            for (PackageParser.ActivityIntentInfo filter : a.intents) {
                if (filter.hasAction("android.intent.action.MAIN") && filter.hasCategory("android.intent.category.LAUNCHER")) {
                    return a;
                }
            }
        }
        return null;
    }

    /**
     * The activity class a launch starts: an alias's target (Android resolves an alias to it; there is no class
     * of the alias's own name), else the activity itself. Pocket Casts' launcher entry is the alias
     * ui.MainActivity_18: launched by that name, its process found no such class and exited.
     */
    static String launchClass(PackageParser.Activity launcher) {
        String target = launcher.info.targetActivity;
        return target != null && !target.isEmpty() ? target : launcher.info.name;
    }

    /** The APKs' arm64 libraries by name (the base first, then the splits'). */
    /**
     * The package's arm64-v8a libraries (base.apk first, then its splits in name order; the first of a name wins), read
     * when asked: a map of where each one is. An app's libraries together can exceed the Store's Java heap (Zoom: an
     * OutOfMemoryError at 256 MB with all of them held), so only the one in use is in memory.
     */
    static Map<String, byte[]> nativeLibraries(File installed) throws IOException {
        LazyLibraries libs = new LazyLibraries();
        List<File> apks = new ArrayList<>();
        apks.add(new File(installed, "base.apk"));
        File[] files = installed.listFiles();
        if (files != null) {
            java.util.Arrays.sort(files);
            for (File f : files) if (f.getName().startsWith("split_") && f.getName().endsWith(".apk")) apks.add(f);
        }
        for (File apk : apks) {
            try (ZipFile zip = new ZipFile(apk)) {
                for (Enumeration<? extends ZipEntry> e = zip.entries(); e.hasMoreElements(); ) {
                    ZipEntry entry = e.nextElement();
                    String name = entry.getName();
                    if (!name.startsWith("lib/arm64-v8a/") || !name.endsWith(".so") || name.indexOf('/', 14) >= 0) continue;
                    libs.where.putIfAbsent(name.substring(14), new String[] {apk.getPath(), name});
                }
            }
        }
        return libs;
    }

    /** A library map whose values are read from their APK on each get: nothing is held between reads. */
    static final class LazyLibraries extends java.util.AbstractMap<String, byte[]> {
        final Map<String, String[]> where = new LinkedHashMap<>();

        static byte[] read(String[] at) {
            try (ZipFile zip = new ZipFile(at[0]); InputStream in = zip.getInputStream(zip.getEntry(at[1]))) {
                return readAll(in);
            } catch (IOException e) {
                throw new java.io.UncheckedIOException(at[0] + "!" + at[1], e);
            }
        }

        @Override public byte[] get(Object key) {
            String[] at = where.get(key);
            return at == null ? null : read(at);
        }

        @Override public boolean containsKey(Object key) { return where.containsKey(key); }

        @Override public Set<String> keySet() { return java.util.Collections.unmodifiableSet(where.keySet()); }

        @Override public int size() { return where.size(); }

        @Override public Set<Map.Entry<String, byte[]>> entrySet() {
            return new java.util.AbstractSet<Map.Entry<String, byte[]>>() {
                @Override public int size() { return where.size(); }
                @Override public java.util.Iterator<Map.Entry<String, byte[]>> iterator() {
                    java.util.Iterator<Map.Entry<String, String[]>> it = where.entrySet().iterator();
                    return new java.util.Iterator<Map.Entry<String, byte[]>>() {
                        @Override public boolean hasNext() { return it.hasNext(); }
                        @Override public Map.Entry<String, byte[]> next() {
                            Map.Entry<String, String[]> e = it.next();
                            return new java.util.AbstractMap.SimpleImmutableEntry<String, byte[]>(e.getKey(), null) {
                                @Override public byte[] getValue() { return read(e.getValue()); }
                            };
                        }
                    };
                }
            };
        }
    }

    /** libc++_shared.so and every library that needs it or imports its std::__ndk1 names (the PC's rule). */
    static List<String> androidNamespaceTargets(Map<String, byte[]> libs) {
        Set<String> out = new TreeSet<>();
        if (!libs.containsKey("libc++_shared.so")) return new ArrayList<>(out);
        out.add("libc++_shared.so");
        for (Map.Entry<String, byte[]> e : libs.entrySet()) {
            if (e.getKey().equals("libc++_shared.so")) continue;
            Object[] needed = OhNativeLibraryCompat.dynamicNeeded(e.getValue());
            @SuppressWarnings("unchecked")
            boolean needs = needed != null && ((Set<String>) needed[1]).contains("libc++_shared.so");
            boolean imports = false;
            for (String n : OhNativeLibraryCompat.dynamicSymbolNames(e.getValue())[1]) {
                if (n.startsWith("_ZNSt6__ndk1")) { imports = true; break; }
            }
            if (needs || imports) out.add(e.getKey());
        }
        return new ArrayList<>(out);
    }

    /**
     * The bundle's signing profile, as the PC's sign_development_host.py makes it: the template's, for the package
     * (no ACLs, validity 2026..2030); and the bundle's minAPIVersion, which its signature names. westlake_installd
     * signs the bundle with them, with OH's own C++ hap-sign-tool, outside this process.
     */
    static int profile(File unsigned, String packageName, File work) throws Exception {
        File dir = new File(ASSETS, "sign");
        JSONObject profile = new JSONObject(new String(readFile(new File(dir, "UnsgnedReleasedProfileTemplate.json")),
                StandardCharsets.UTF_8));
        profile.getJSONObject("bundle-info").put("bundle-name", packageName);
        JSONObject validity = new JSONObject();
        validity.put("not-before", 1767225600L);
        validity.put("not-after", 1924991999L);
        profile.put("validity", validity);
        profile.getJSONObject("acls").put("allowed-acls", new JSONArray());
        write(new File(work, "profile.json"), profile.toString(2).getBytes(StandardCharsets.UTF_8));
        try (ZipFile zip = new ZipFile(unsigned)) {
            JSONObject module = new JSONObject(new String(readAll(zip.getInputStream(zip.getEntry("module.json"))),
                    StandardCharsets.UTF_8));
            return module.getJSONObject("app").optInt("minAPIVersion", 20);
        }
    }

    private static List<String> words(File f) throws IOException {
        List<String> out = new ArrayList<>();
        if (!f.isFile()) return out;
        for (String w : new String(readFile(f), StandardCharsets.ISO_8859_1).split("\\s+")) if (!w.isEmpty()) out.add(w);
        return out;
    }

    static byte[] readFile(File f) throws IOException {
        try (InputStream in = new java.io.FileInputStream(f)) {
            return readAll(in);
        }
    }

    static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[65536];
        for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
        return out.toByteArray();
    }

    static void write(File f, byte[] data) throws IOException {
        try (FileOutputStream out = new FileOutputStream(f)) {
            out.write(data);
            out.getFD().sync();
        }
    }

    static void deleteTree(File file) {
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteTree(child);
        file.delete();
    }
}
