/*
 * AdapterFontManager.java — the minimal stand-in for AOSP's FontManagerService.
 *
 * Why this exists
 * ---------------
 * On AOSP the system font map is produced once by FontManagerService inside
 * system_server (FontManagerService.java:377-384), serialized into a
 * SharedMemory, and handed to every app through
 * IApplicationThread.bindApplication's serializedSystemFontMap parameter.  The
 * app side then runs Typeface.setSystemFontMap(sharedMemory)
 * (ActivityThread.java:6801-6807), which deserializes the map AND registers the
 * font collections with the native font stack via nativeAddFontCollections
 * (Typeface.java:1387-1389 -> hwui/jni/Typeface.cpp:379 ->
 * minikin::SystemFonts::addFontMap).
 *
 * This adapter has no system_server, so mSerializedSystemFontMap was always
 * null and every process fell through to Typeface.loadPreinstalledSystemFontMap()
 * (Typeface.java:1542-1548).  That path builds only the Java-side sSystemFontMap;
 * it never calls nativeAddFontCollections.  Consequence, measured on device:
 * Typeface.create("sans-serif") works, but minikin::SystemFonts stays empty, so
 * SystemFonts.getAvailableFonts() returns 0 and the NDK font APIs
 * (ASystemFontIterator / AFontMatcher, whose native side reads the same table)
 * are unusable for every app.
 *
 * What this class does
 * --------------------
 * It plays the producer half of the native design, in the only process that can
 * reach every app: the zygote, before it forks.  The three build steps are
 * FontManagerService's own (SystemFonts.getSystemPreinstalledFontConfig ->
 * buildSystemFallback -> buildSystemTypefaces -> Typeface.serializeFontMap), and
 * the consumption step is AOSP's own Typeface.setSystemFontMap.  Nothing is
 * reimplemented; only the producer's location differs, because the transport is
 * fork inheritance rather than binder.
 *
 * Because setSystemFontMap runs here, in the parent, both the Java map and the
 * native minikin collections exist before the first fork and are inherited by
 * every child.  A child that later calls setSystemFontMap again hits AOSP's own
 * re-entrancy guard (Typeface.java:1363-1368) and returns immediately.
 */

package com.android.internal.os;

import android.graphics.Typeface;
import android.graphics.fonts.FontFamily;
import android.graphics.fonts.SystemFonts;
import android.os.SharedMemory;
import android.text.FontConfig;
import android.util.Log;

import java.util.Map;

/** @hide */
public final class AdapterFontManager {

    private static final String TAG = "OH_FontManager";

    private static boolean sBuilt;
    private static SharedMemory sSharedMemory;

    private AdapterFontManager() {}

    /**
     * Build the system font map and install it in this (zygote) process.
     *
     * Idempotent and cheap after the first call.  Must run before the first
     * fork so children inherit both the Java map and the native collections.
     * Never throws: a font failure must not stop process spawning.
     */
    public static synchronized void ensureBuilt() {
        if (sBuilt) return;
        sBuilt = true;

        final long t0 = android.os.SystemClock.uptimeMillis();
        SharedMemory shm = null;
        boolean ok = false;
        int families = -1;
        try {
            // FontManagerService.java:377-384, step for step.  AOSP 17 reads the
            // preinstalled config from /system/etc/font_fallback.xml only
            // (SystemFonts.FONTS_XML; fonts.xml became LEGACY_FONTS_XML).  A missing
            // file is not an error there: getSystemFontConfigInternal returns an
            // EMPTY FontConfig, the map below then has no "sans-serif", and
            // setSystemFontMap takes its Robolectric branch and NPEs on the null
            // default typeface (2026-11-10).  Say so explicitly instead.
            final FontConfig fontConfig = SystemFonts.getSystemPreinstalledFontConfig();
            final Map<String, FontFamily[]> fallback = SystemFonts.buildSystemFallback(fontConfig);
            final Map<String, Typeface> typefaceMap =
                    SystemFonts.buildSystemTypefaces(fontConfig, fallback);
            families = typefaceMap.size();
            if (!typefaceMap.containsKey(Typeface.DEFAULT_FAMILY)) {
                throw new IllegalStateException("system font config has no \""
                        + Typeface.DEFAULT_FAMILY + "\" family (families=" + families
                        + "); is /system/etc/font_fallback.xml deployed?");
            }
            shm = Typeface.serializeFontMap(typefaceMap);

            // ActivityThread.java:6803 does exactly this on the app side; running
            // it here is what registers the collections with minikin::SystemFonts
            // (Typeface.java:1387-1389) for this process and every fork of it.
            Typeface.setSystemFontMap(shm);
            final int shmSize = shm.getSize();
            sSharedMemory = shm;
            ok = true;

            Log.i(TAG, "system font map built in zygote: families=" + families
                    + " shm=" + shmSize + "B (fd closed pre-fork)"
                    + " in " + (android.os.SystemClock.uptimeMillis() - t0) + "ms");
        } catch (Throwable t) {
            // Leave sSharedMemory null: children then fall back to
            // loadPreinstalledSystemFontMap exactly as before this change.
            sSharedMemory = null;
            Log.e(TAG, "failed to build system font map in zygote (families=" + families
                    + "); children will fall back to loadPreinstalledSystemFontMap", t);
        } finally {
            // The descriptor must not still be open when the zygote forks -- on
            // EVERY path, not only on success.  ForkCommon audits the entire
            // descriptor table (fd_utils.cpp) and answers anything it does not
            // recognise with ZygoteFailure -> env->FatalError -> abort.  On AOSP 17
            // the region is a memfd ("/memfd:fontMap"); on the AOSP 14 tree it was a
            // /dev/ashmem device -- neither is allowlisted, because on AOSP the map
            // is serialized inside system_server and reaches apps over binder, so
            // its zygote holds no such descriptor.  Measured 2026-08-24: an open
            // region killed four zygote generations (success path, fixed then);
            // measured 2026-11-10: the failure path still leaked it ("Unable to
            // stat 43 ... /memfd:fontMap") and every spawn aborted.
            //
            // Closing costs nothing on success: Typeface.setSystemFontMap has
            // already mmap'd the region into sSystemFontMapBuffer, and a mapping
            // outlives the descriptor that created it, so the Java map and the
            // native collections both stay intact and are inherited by every fork.
            if (shm != null) {
                shm.close();
            }
            if (!ok) {
                sSharedMemory = null;
            }
        }
    }

    /**
     * The serialized map, inherited by children through fork.
     *
     * <p>The returned object's descriptor is already closed (see
     * {@link #ensureBuilt()}); it is handed to children purely so that
     * ActivityThread.java:6803 -> Typeface.setSystemFontMap(SharedMemory) hits
     * the identity guard at Typeface.java:1363-1367 -- the child inherits both
     * the same static reference and a non-null sSystemFontMapBuffer, so the call
     * returns immediately and never touches the descriptor.
     *
     * @return the SharedMemory to put in AppBindData.mSerializedSystemFontMap,
     *         or null when the build failed (the AOSP null path then applies).
     */
    public static synchronized SharedMemory getSharedMemory() {
        return sSharedMemory;
    }
}
