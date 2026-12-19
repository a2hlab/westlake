/*
 * AppNightOverride.java
 *
 * The per-package night mode override of this process: AOSP
 * UiModeManager.setApplicationNightMode ->
 * ActivityTaskManagerInternal.PackageConfigurationUpdater.setNightMode, which
 * ATMS persists (PackageConfigPersister) and applies on top of the global
 * configuration for every process of the package.  Here the package is this
 * process, so the override is kept here and applied by
 * AppSchedulerBridge.buildConfiguration, the single OH -> Android converter
 * (launch and runtime), after the night bits from OH's colorMode.
 *
 * Values are Configuration night bits: UI_MODE_NIGHT_YES / _NO, or
 * UI_MODE_NIGHT_UNDEFINED = no override (follow the system), which leaves the
 * converted configuration exactly as without this class.
 *
 * Persistence: one line in the app's data directory, written to a temporary
 * file and renamed, so a failed write leaves the previous value.  The file is
 * the commit point: store() first, then the configuration is re-dispatched.
 * No Android types (tool/tests/host_uimode_test.py runs it).
 */
package adapter.activity;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

public final class AppNightOverride {

    public static final int UI_MODE_NIGHT_MASK = 0x30;
    public static final int UI_MODE_NIGHT_UNDEFINED = 0x00;
    public static final int UI_MODE_NIGHT_NO = 0x10;
    public static final int UI_MODE_NIGHT_YES = 0x20;

    static final String FILE_NAME = ".oh_adapter_app_night_mode";

    private static volatile int sBits = UI_MODE_NIGHT_UNDEFINED;
    private static volatile File sFile;

    private AppNightOverride() {
    }

    /** uiMode with the override applied; UNDEFINED returns uiMode unchanged. */
    public static int apply(int uiMode, int overrideBits) {
        if (overrideBits == UI_MODE_NIGHT_UNDEFINED) return uiMode;
        return (uiMode & ~UI_MODE_NIGHT_MASK) | (overrideBits & UI_MODE_NIGHT_MASK);
    }

    /** Current override of this process. */
    public static int current() {
        return sBits;
    }

    /**
     * Bind: the package's data directory, and the override persisted there by an
     * earlier run (AOSP keeps it across restarts).  A missing file is "no
     * override"; an unreadable or malformed one is reported and treated the same,
     * because the app must still start -- the value is logged by the caller.
     */
    public static synchronized String loadAtBind(String dataDir) {
        if (dataDir == null || dataDir.isEmpty()) {
            sFile = null;
            sBits = UI_MODE_NIGHT_UNDEFINED;
            return "no dataDir: override not persisted for this process";
        }
        sFile = new File(dataDir, FILE_NAME);
        if (!sFile.exists()) {
            sBits = UI_MODE_NIGHT_UNDEFINED;
            return null;
        }
        try {
            int v = parse(new String(Files.readAllBytes(sFile.toPath()), StandardCharsets.UTF_8));
            sBits = v;
            return null;
        } catch (IOException | IllegalArgumentException e) {
            sBits = UI_MODE_NIGHT_UNDEFINED;
            return "persisted override unreadable (" + e + "), following the system";
        }
    }

    static int parse(String s) {
        int v = Integer.parseInt(s.trim());
        if (v != UI_MODE_NIGHT_UNDEFINED && v != UI_MODE_NIGHT_NO && v != UI_MODE_NIGHT_YES) {
            throw new IllegalArgumentException("not a night value: " + v);
        }
        return v;
    }

    /**
     * Persist the new override, then make it current.  Throws IllegalStateException
     * when it cannot be persisted; nothing changes in that case.
     */
    public static synchronized void store(int bits) {
        parse(Integer.toString(bits));   // validates
        File f = sFile;
        if (f == null) {
            throw new IllegalStateException("app night override: no data directory to persist in");
        }
        File tmp = new File(f.getParentFile(), FILE_NAME + ".tmp");
        try {
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(Integer.toString(bits).getBytes(StandardCharsets.UTF_8));
                out.getFD().sync();
            }
            if (!tmp.renameTo(f)) {
                throw new IOException("rename " + tmp + " -> " + f + " failed");
            }
            if (parse(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8)) != bits) {
                throw new IOException("read-back of " + f + " differs");
            }
        } catch (IOException | IllegalArgumentException e) {
            tmp.delete();
            throw new IllegalStateException("app night override not persisted: " + e, e);
        }
        sBits = bits;
    }

    /** Host test hook: point at a directory without a bind. */
    static synchronized void resetForTest(String dataDir) {
        sFile = dataDir == null ? null : new File(dataDir, FILE_NAME);
        sBits = UI_MODE_NIGHT_UNDEFINED;
    }
}
