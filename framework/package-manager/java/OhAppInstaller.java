package adapter.packagemanager;

import android.content.pm.PackageParser;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Method;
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
 * an app OH starts from its home screen, on the device: its own managed OH bundle with its name and icon, signed;
 * its native libraries as OH's loader needs them; and a request for the root helper westlake_installd, which
 * installs the bundle, stages the app and registers it with the spawn router. What the PC did for every app the
 * Store installed (the phones' icon watcher: prep_apps.py, make_managed_bundle.py, sign_development_host.py and a
 * launch), with no PC.
 *
 * On with WESTLAKE_ONDEVICE_INSTALL=1 (a phone's Play Store host). Its inputs are in ASSETS, which the phone's
 * Westlake setup places: host.hap (the source Westlake host, unsigned), hap-sign-tool.dex.jar (OH's signing tool,
 * dexed), the OpenHarmony development signing files under sign/ (the public sample credentials the PC signs with),
 * and the board's global exports for the libraries' rewrite.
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
                // The signing tool's exceptions keep their reason in fields of their own, not in the message.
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
            // 1. The app's managed bundle with its own name and icon, then signed.
            OhAppIcon icon = OhAppIcon.read(installed, packageName);
            File unsigned = new File(work, "unsigned.hap");
            OhManagedBundle.make(new File(ASSETS, "host.hap"), unsigned, packageName, launcher.info.name,
                    launcher.info.screenOrientation, icon.label, icon.png);
            sign(unsigned, new File(work, "bundle.hap"), packageName, work);
            unsigned.delete();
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
            write(new File(work, "request.properties"), ("activity=" + launcher.info.name + "\nnative_targets="
                    + targets + "\nnative_net_targets=\nlabel=" + icon.label.replace('\n', ' ') + "\n")
                    .getBytes(StandardCharsets.UTF_8));
            write(new File(work, "READY"), new byte[0]);
            File request = new File(REQUESTS, packageName);
            deleteTree(request);
            if (!work.renameTo(request)) throw new IOException("cannot put the request in place");
            System.err.println(TAG + packageName + ": OH app requested (" + icon.label + ", " + launcher.info.name
                    + ", " + libs.size() + " libraries, " + (System.currentTimeMillis() - started) + " ms)");
        } catch (Throwable e) {
            deleteTree(work);
            throw e;
        }
    }

    static PackageParser.Activity launcherActivity(PackageParser.Package parsed) {
        for (PackageParser.Activity a : parsed.activities) {
            for (PackageParser.ActivityIntentInfo filter : a.intents) {
                if (filter.hasAction("android.intent.action.MAIN") && filter.hasCategory("android.intent.category.LAUNCHER")) {
                    return a;
                }
            }
        }
        return null;
    }

    /** The APKs' arm64 libraries by name (the base first, then the splits'). */
    static Map<String, byte[]> nativeLibraries(File installed) throws IOException {
        Map<String, byte[]> libs = new LinkedHashMap<>();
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
                    try (InputStream in = zip.getInputStream(entry)) {
                        libs.putIfAbsent(name.substring(14), readAll(in));
                    }
                }
            }
        }
        return libs;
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
     * Signs the bundle as the PC's sign_development_host.py does: a profile for the package from the template
     * (no ACLs, validity 2026..2030), signed, then the app with it. OH's hap-sign-tool runs here from its dex.
     */
    static void sign(File unsigned, File signed, String packageName, File work) throws Exception {
        File dir = new File(ASSETS, "sign");
        JSONObject profile = new JSONObject(new String(readFile(new File(dir, "UnsgnedReleasedProfileTemplate.json")),
                StandardCharsets.UTF_8));
        profile.getJSONObject("bundle-info").put("bundle-name", packageName);
        JSONObject validity = new JSONObject();
        validity.put("not-before", 1767225600L);
        validity.put("not-after", 1924991999L);
        profile.put("validity", validity);
        profile.getJSONObject("acls").put("allowed-acls", new JSONArray());
        File profileJson = new File(work, "profile.json");
        write(profileJson, profile.toString(2).getBytes(StandardCharsets.UTF_8));
        File profileP7b = new File(work, "profile.p7b");
        int minApi = 20;
        try (ZipFile zip = new ZipFile(unsigned)) {
            JSONObject module = new JSONObject(new String(readAll(zip.getInputStream(zip.getEntry("module.json"))),
                    StandardCharsets.UTF_8));
            minApi = module.getJSONObject("app").optInt("minAPIVersion", 20);
        }
        String[] common = {"-signAlg", "SHA256withECDSA", "-mode", "localSign",
                "-keystoreFile", new File(dir, "OpenHarmony.p12").getPath(),
                // The documented public password of OpenHarmony's sample development keystore.
                "-keyPwd", "123456", "-keystorePwd", "123456"};
        String[] profileCmd = concat(new String[] {"sign-profile", "-keyAlias", "openharmony application profile release",
                "-profileCertFile", new File(dir, "OpenHarmonyProfileRelease.pem").getPath(),
                "-inFile", profileJson.getPath(), "-outFile", profileP7b.getPath()}, common);
        String[] appCmd = concat(new String[] {"sign-app", "-keyAlias", "openharmony application release",
                "-appCertFile", new File(dir, "OpenHarmonyApplication.pem").getPath(),
                "-profileFile", profileP7b.getPath(), "-inFile", unsigned.getPath(), "-outFile", signed.getPath(),
                "-compatibleVersion", Integer.toString(minApi), "-signCode", "1"}, common);
        Method process = signTool().getMethod("processCmd", String[].class);
        // The tool asks for the "BC" provider by name; Android registers its own, trimmed BouncyCastle under that
        // name, so the tool's own copy (it ships the whole of BouncyCastle) was never added and the profile it had
        // just signed failed its own verification. Its copy takes the name while it signs, LAST in the list: first,
        // it also answered the Store's other code (an RSA key the Store then put in a broadcast was the tool's class,
        // which the receiving class loader could not load, and the Store's process died). Android's is put back after.
        synchronized (OhAppInstaller.class) {
            java.security.Provider android = java.security.Security.getProvider("BC");
            int position = 0;
            java.security.Provider[] all = java.security.Security.getProviders();
            for (int i = 0; i < all.length; i++) if (all[i] == android) position = i + 1;
            // The name is made at run time: the framework's jarjar rules rewrite org.bouncycastle names in its
            // constants (to Android's internal copy), and this class is the signing tool's own.
            String providerClass = "org_bouncycastle_jce_provider_BouncyCastleProvider".replace('_', '.');
            java.security.Provider own = (java.security.Provider) Class.forName(
                    providerClass, true, sSignTool.getClassLoader())
                    .getDeclaredConstructor().newInstance();
            java.security.Security.removeProvider("BC");
            java.security.Security.addProvider(own);
            try {
                if (!Boolean.TRUE.equals(process.invoke(null, (Object) profileCmd))) throw new IOException("sign-profile failed");
                if (!Boolean.TRUE.equals(process.invoke(null, (Object) appCmd))) throw new IOException("sign-app failed");
            } finally {
                java.security.Security.removeProvider("BC");
                if (android != null) java.security.Security.insertProviderAt(android, position > 0 ? position : 1);
            }
        }
        if (!signed.isFile()) throw new IOException("no signed bundle");
    }

    private static volatile Class<?> sSignTool;

    private static synchronized Class<?> signTool() throws Exception {
        if (sSignTool == null) {
            File dex = new File(ASSETS, "hap-sign-tool.dex.jar");
            ClassLoader loader = new dalvik.system.PathClassLoader(dex.getPath(), OhAppInstaller.class.getClassLoader());
            sSignTool = Class.forName("com.ohos.hapsigntool.HapSignTool", true, loader);
        }
        return sSignTool;
    }

    private static String[] concat(String[] a, String[] b) {
        String[] out = new String[a.length + b.length];
        System.arraycopy(a, 0, out, 0, a.length);
        System.arraycopy(b, 0, out, a.length, b.length);
        return out;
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
