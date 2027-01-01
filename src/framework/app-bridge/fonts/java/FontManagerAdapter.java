/*
 * FontManagerAdapter.java
 *
 * Route B in-process adapter for Context.FONT_SERVICE ("font").
 * Returns the real preinstalled system FontConfig from SystemFonts for
 * getFontConfig(), while privileged updateFontFamily / updateFontFallbacks
 * fail closed via AdapterLog.systemOnly + SecurityException.
 */
package adapter.fonts;

import android.graphics.fonts.FontUpdateRequest;
import android.graphics.fonts.SystemFonts;
import android.os.RemoteException;
import android.text.FontConfig;

import com.android.internal.graphics.fonts.IFontManager;

import adapter.core.AdapterLog;

import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public final class FontManagerAdapter extends IFontManager.Stub {
    private static final String TAG = "OH_Font";
    private static final FontManagerAdapter INSTANCE = new FontManagerAdapter();
    private static final AtomicBoolean sLoggedOnce = new AtomicBoolean(false);

    private FontManagerAdapter() {}

    public static FontManagerAdapter getInstance() {
        return INSTANCE;
    }

    private static void logDeferredOnce() {
        if (sLoggedOnce.compareAndSet(false, true)) {
            AdapterLog.deferred(TAG,
                    "font: read-only preinstalled SystemFonts config (dynamic font updater disabled)");
        }
    }

    private static SecurityException denySystemOnly(String method) {
        AdapterLog.systemOnly(TAG, method);
        return new SecurityException("FontManager." + method + " requires UPDATE_FONTS permission");
    }

    @Override
    public FontConfig getFontConfig() throws RemoteException {
        logDeferredOnce();
        try {
            return SystemFonts.getSystemPreinstalledFontConfig();
        } catch (Throwable t) {
            AdapterLog.w(TAG, "getFontConfig failed: " + t);
            return null;
        }
    }

    @Override
    public int updateFontFamily(List<FontUpdateRequest> requests, int baseVersion)
            throws RemoteException {
        if (!FontLogic.canUpdateSystemFonts()) {
            throw denySystemOnly("updateFontFamily");
        }
        return FontLogic.updaterDisabledErrorCode();
    }

    @Override
    public int updateFontFallbacks(List<FontUpdateRequest> requests) throws RemoteException {
        if (!FontLogic.canUpdateSystemFonts()) {
            throw denySystemOnly("updateFontFallbacks");
        }
        return FontLogic.updaterDisabledErrorCode();
    }
}
