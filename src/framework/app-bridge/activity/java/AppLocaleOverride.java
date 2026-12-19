/*
 * AppLocaleOverride.java
 *
 * The per-package locale state of this process, which AOSP keeps outside the
 * app (R-ADP-052):
 *  - the application locales: LocaleManager.setApplicationLocales ->
 *    ActivityTaskManagerInternal.PackageConfigurationUpdater.setLocales, which
 *    ATMS persists (PackageConfigPersister) and applies on top of the global
 *    configuration for every process of the package.  Here the package is this
 *    process, so the list is kept here and applied by
 *    AppSchedulerBridge.buildConfiguration, the single OH -> Android converter,
 *    in place of the OH system locale -- exactly as ATMS replaces the locales of
 *    the package configuration.  An empty list is "no override" (follow the
 *    system), LocaleManagerService.getApplicationLocalesUnchecked's
 *    LocaleList.getEmptyLocaleList().
 *  - the override LocaleConfig (LocaleManager.setOverrideLocaleConfig), which
 *    LocaleManagerService keeps as one XML file per package; null = none.
 *
 * Both are BCP 47 language-tag lists, comma-separated (LocaleList.toLanguageTags
 * / forLanguageTags).  Persistence: one file each in the app's data directory,
 * written to a temporary file, renamed and read back, so a failed write leaves
 * the previous value.  The file is the commit point: store first, then the
 * configuration is re-dispatched.  Each process of the package loads the files at
 * its own bind, so a change made in one process reaches the others when they
 * restart ([PARTIAL], logged by LocaleLogic).
 * No Android types (tool/tests/host_locale_test.py runs it).
 */
package adapter.activity;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

public final class AppLocaleOverride {

    static final String LOCALES_FILE = ".oh_adapter_app_locales";
    static final String CONFIG_FILE = ".oh_adapter_app_locale_config";

    private static volatile String sLocales = "";      // "" = no application locales
    private static volatile String sConfig = null;     // null = no override LocaleConfig
    private static volatile File sDir;

    private AppLocaleOverride() {
    }

    /** The application locales of this process as language tags; "" when none is set. */
    public static String currentLocales() {
        return sLocales;
    }

    /** The override LocaleConfig's supported locales as language tags; null when none is set. */
    public static String currentConfig() {
        return sConfig;
    }

    /**
     * Bind: the package's data directory, and what an earlier run persisted there
     * (AOSP keeps both across restarts).  Missing files are "none"; an unreadable
     * one is reported and treated the same, because the app must still start --
     * the returned note is logged by the caller.
     */
    public static synchronized String loadAtBind(String dataDir) {
        sLocales = "";
        sConfig = null;
        if (dataDir == null || dataDir.isEmpty()) {
            sDir = null;
            return "no dataDir: application locales not persisted for this process";
        }
        sDir = new File(dataDir);
        StringBuilder note = new StringBuilder();
        try {
            String v = read(new File(sDir, LOCALES_FILE));
            sLocales = v == null ? "" : normalize(v);
        } catch (IOException | IllegalArgumentException e) {
            note.append("persisted application locales unreadable (").append(e).append("), following the system; ");
        }
        try {
            String v = read(new File(sDir, CONFIG_FILE));
            sConfig = v == null ? null : normalize(v);
        } catch (IOException | IllegalArgumentException e) {
            note.append("persisted override LocaleConfig unreadable (").append(e).append("), none in force");
        }
        return note.length() == 0 ? null : note.toString();
    }

    /** Persist the application locales ("" clears them), then make them current. */
    public static synchronized void storeLocales(String tags) {
        String v = normalize(tags);
        write(LOCALES_FILE, v);
        sLocales = v;
    }

    /** Persist the override LocaleConfig (null removes it), then make it current. */
    public static synchronized void storeConfig(String tags) {
        if (tags == null) {
            File f = file(CONFIG_FILE);
            if (f.exists() && !f.delete()) {
                throw new IllegalStateException("override LocaleConfig not removed: delete " + f + " failed");
            }
            sConfig = null;
            return;
        }
        String v = normalize(tags);
        write(CONFIG_FILE, v);
        sConfig = v;
    }

    /** Language tags, comma-separated, without blanks; rejects characters a language tag cannot hold. */
    public static String normalize(String tags) {
        String t = tags.trim();
        if (!t.matches("[A-Za-z0-9,_-]*")) {
            throw new IllegalArgumentException("not a language-tag list: " + tags);
        }
        return t;
    }

    private static String read(File f) throws IOException {
        if (!f.exists()) return null;
        return new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
    }

    private static File file(String name) {
        File d = sDir;
        if (d == null) {
            throw new IllegalStateException("app locale state: no data directory to persist in");
        }
        return new File(d, name);
    }

    private static void write(String name, String value) {
        File f = file(name);
        // unique per writer: another process of the same package may be writing the same file
        File tmp = new File(f.getParentFile(), name + ".tmp." + Long.toHexString(System.nanoTime())
                + "." + Integer.toHexString(new java.util.Random().nextInt()));
        try {
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(value.getBytes(StandardCharsets.UTF_8));
                out.getFD().sync();
            }
            if (!tmp.renameTo(f)) {
                throw new IOException("rename " + tmp + " -> " + f + " failed");
            }
            if (!value.equals(read(f))) {
                throw new IOException("read-back of " + f + " differs");
            }
        } catch (IOException e) {
            tmp.delete();
            throw new IllegalStateException("app locale state not persisted: " + e, e);
        }
    }

    // Scripts written right to left, and languages whose default script is one of them (CLDR likely subtags).
    // Used only to decide whether the RTL limit applies to an application locale -- the layout direction itself
    // still needs ICU (B42).
    private static final java.util.Set<String> RTL_SCRIPTS = new java.util.HashSet<>(java.util.Arrays.asList(
            "arab", "hebr", "syrc", "thaa", "nkoo", "adlm", "rohg", "mand", "samr", "mend", "yezi"));
    private static final java.util.Set<String> RTL_LANGUAGES = new java.util.HashSet<>(java.util.Arrays.asList(
            "ar", "fa", "he", "iw", "ur", "yi", "ji", "ps", "sd", "ug", "dv", "ckb", "syr", "ks", "arc", "lrc", "mzn", "glk"));

    /** Whether a language-tag list has a right-to-left locale (explicit RTL script, or a language whose default is one). */
    public static boolean hasRtlTag(String tags) {
        for (String t : tags.split(",")) {
            String[] sub = t.trim().toLowerCase(java.util.Locale.ROOT).split("[-_]");
            if (sub.length == 0 || sub[0].isEmpty()) continue;
            String script = sub.length > 1 && sub[1].length() == 4 ? sub[1] : null;
            if (script != null ? RTL_SCRIPTS.contains(script) : RTL_LANGUAGES.contains(sub[0])) return true;
        }
        return false;
    }

    /** Host test hook: point at a directory without a bind. */
    static synchronized void resetForTest(String dataDir) {
        sDir = dataDir == null ? null : new File(dataDir);
        sLocales = "";
        sConfig = null;
    }
}
