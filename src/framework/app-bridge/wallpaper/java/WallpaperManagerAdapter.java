package adapter.wallpaper;

import static android.app.WallpaperManager.FLAG_LOCK;
import static android.app.WallpaperManager.FLAG_SYSTEM;
import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.Manifest;
import android.app.ActivityThread;
import android.app.ILocalWallpaperColorConsumer;
import android.app.IWallpaperManager;
import android.app.IWallpaperManagerCallback;
import android.app.WallpaperColors;
import android.app.WallpaperInfo;
import android.app.wallpaper.WallpaperDescription;
import android.app.wallpaper.WallpaperInstance;
import android.content.ComponentName;
import android.content.pm.ApplicationInfo;
import android.content.pm.PermissionInfo;
import android.graphics.Point;
import android.graphics.Rect;
import android.graphics.RectF;
import android.hardware.display.DisplayManagerGlobal;
import android.os.Build;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.os.RemoteCallbackList;
import android.os.UserHandle;
import android.view.Display;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.core.IncomingUser;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * AOSP 17 WallpaperManagerService answers for an ordinary app on a device that shows the factory static
 * wallpaper (ImageWallpaper with framework-res default_wallpaper) and on which nobody has set a wallpaper.
 *
 * config_enableWallpaperService is true on this product, so AOSP's SystemServiceRegistry fetcher builds a real
 * WallpaperManager over this Binder; without the route sGlobals stayed null and the first
 * addOnColorsChangedListener / getWallpaperColors NPE'd.
 *
 * What the service holds for this state: one system WallpaperData per user (no lock-screen WallpaperData, no
 * wallpaper file, the ImageWallpaper component, colors not yet reported), display data per display, and the
 * callback lists.  Callers are this app process (AOSP's service sees the app's uid and pid for every call).
 *
 * [PARTIAL]
 * - getWallpaperColors is null: AOSP reports the ImageWallpaper engine's colors shortly after boot; no Android
 *   wallpaper engine runs here, so the colors stay unknown and the color callbacks are never fired.
 * - isSetWallpaperAllowed is false (the AOSP answer under DISALLOW_SET_WALLPAPER): the OH desktop wallpaper is
 *   not written from Android, so setWallpaper / clearWallpaper / setWallpaperComponentChecked take AOSP's
 *   not-allowed return after their AOSP checks.
 * - The factory wallpaper id is a fixed positive number; AOSP assigns it at first boot.
 * - Display hints are process-local and not clamped to the GL maximum texture size; AOSP keeps one persisted
 *   value per display for all apps.  Display padding is validated but not stored.  Wallpaper change callbacks
 *   (IWallpaperManagerCallback.onWallpaperChanged) never fire, including after a dimension-hint or padding
 *   change, where AOSP notifies them once the factory engine has the new values.
 * - No region colors (addOnLocalColorsChangedListener behaves as AOSP with no engine), no wallpaper settings
 *   file (getWallpaperInfoFile), no crop preview (getFutureBitmapCrops / getBitmapCrop).
 * - The storage app ops of the read gate follow their permissions (see enforceReadWallpaper).
 *
 * Locking: mLock guards only the maps below.  Nothing that can call out (a callback's asBinder() inside
 * RemoteCallbackList.register / unregister, the display lookup, the caller's Bundle) runs while it is held;
 * RemoteCallbackList is thread-safe on its own.
 */
public final class WallpaperManagerAdapter extends IWallpaperManager.Stub implements IWallpaperManager {
    private static final String TAG = "OH_Wallpaper";

    /** WallpaperData.name of a wallpaper nobody has set. */
    private static final String FACTORY_WALLPAPER_NAME = "";
    /** [PARTIAL] wallpaperId of the factory system wallpaper (AOSP: makeWallpaperIdLocked at first boot). */
    static final int FACTORY_WALLPAPER_ID = 1;

    private static final AdapterLog.RoutedKey ROUTED_REGISTER_COLORS =
            AdapterLog.routedKey("wallpaper", "registerWallpaperColorsCallback", "DEFAULT");
    private static final AdapterLog.RoutedKey ROUTED_COLORS =
            AdapterLog.routedKey("wallpaper", "getWallpaperColors", "DEFAULT");

    private static final class Instance {
        static final WallpaperManagerAdapter SERVICE = new WallpaperManagerAdapter();
    }

    public static WallpaperManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private final Object mLock = new Object();
    /**
     * mColorsChangedListeners: user -> display -> callbacks (the maps guarded by mLock, the lists thread-safe).
     * Nothing changes the colors, so no callback is ever called.
     */
    private final Map<Integer, Map<Integer, RemoteCallbackList<IWallpaperManagerCallback>>> mColorsChangedListeners =
            new HashMap<>();
    /** WallpaperData.callbacks of the system wallpaper; the wallpaper never changes here, so none is called. */
    private final RemoteCallbackList<IWallpaperManagerCallback> mWallpaperCallbacks = new RemoteCallbackList<>();
    /** WallpaperDisplayHelper.DisplayData width and height, per display (guarded by mLock). */
    private final Map<Integer, int[]> mDisplayDatas = new HashMap<>();

    private WallpaperManagerAdapter() {
        AdapterLog.partial(TAG, "Factory static wallpaper without an Android wallpaper engine: colors unknown,"
                + " setting the wallpaper not allowed, fixed wallpaper id");
    }

    // ------------------------------------------------------------------ caller facts

    /** The calling uid AOSP's service sees: this app process (never the identity of a call it is serving). */
    private static int callingUid() {
        return Process.myUid();
    }

    private static int callingPid() {
        return Process.myPid();
    }

    private static int callingUserId() {
        return UserHandle.getUserId(callingUid());
    }

    /**
     * Context.checkCallingOrSelfPermission for this app process.
     *
     * AOSP keeps permission state only for the permissions an app requests (AppIdPermissionPolicy
     * .trimPermissionStates clears the rest), so an unrequested permission is never granted, whatever its
     * protection.  The requested list is this package's parsed <uses-permission> list, which already holds the
     * implicit split permissions (PackageParser adds them for an older targetSdkVersion); an unparsed manifest
     * grants nothing.  [PARTIAL] Only the process's own package is read; the requests of other packages sharing
     * its uid are not added.
     *
     * A requested framework permission whose base protection is normal is granted at install.
     * PackageManagerAdapter.checkPermission is not used: its OH fallback (OHBundleMgrClient::checkPermission)
     * answers granted for any installed bundle.
     *
     * Any other requested permission needs every OH permission it maps to, verified for this process.  Unmapped
     * and pseudo mappings are denied, so the signature permissions this service asks for are never granted to an
     * ordinary app.
     */
    private static boolean hasPermission(String permission) {
        String own = ActivityThread.currentPackageName();
        List<String> requested = own == null ? null : AndroidPackageResolver.requestedPermissions(own);
        if (requested == null || !requested.contains(permission)) {
            return false;
        }
        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);
        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {
            return true;
        }
        String[] mapped = PermissionMapper.mapToOHAll(permission);
        if (mapped.length == 0) {
            return false;
        }
        for (String oh : mapped) {
            if (PermissionMapper.isPseudo(oh)
                    || AppOpsManagerAdapter.verifyOhPermission(callingUid(), null, oh) != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    /** This package's targetSdkVersion; an unparsed package counts as the newest (CUR_DEVELOPMENT). */
    private static int targetSdkVersion() {
        String own = ActivityThread.currentPackageName();
        ApplicationInfo info = own == null ? null : AndroidPackageResolver.getApplicationInfo(own, 0);
        return info == null ? Build.VERSION_CODES.CUR_DEVELOPMENT : info.targetSdkVersion;
    }

    /** WallpaperManagerService.checkPermission. */
    private static void checkPermission(String permission) {
        if (!hasPermission(permission)) {
            throw new SecurityException("Access denied to process: " + callingPid()
                    + ", must have permission " + permission);
        }
    }

    /** ActivityManager.handleIncomingUser(pid, uid, userId, allowAll = false, requireFull = true, name, null). */
    private static int handleIncomingUser(int userId, String name) {
        return IncomingUser.handleFull(callingUid(), callingUserId(), userId,
                WallpaperManagerAdapter::hasPermission, name);
    }

    /**
     * The allowAll = true form (the color callbacks): a caller allowed across users may name USER_ALL, which
     * UserController then returns as is instead of refusing it as a special user.
     */
    private static int handleIncomingUserAllowAll(int userId, String name) {
        if (userId == IncomingUser.USER_ALL && userId != callingUserId()
                && hasPermission(IncomingUser.INTERACT_ACROSS_USERS_FULL)) {
            return userId;
        }
        return handleIncomingUser(userId, name);
    }

    /** WallpaperManagerService.packageBelongsToUid for the calling uid. */
    private static boolean packageBelongsToCaller(String packageName) {
        if (packageName == null) {
            return false;
        }
        if (packageName.equals(ActivityThread.currentPackageName())) {
            return true;
        }
        return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, callingUserId()) == callingUid();
    }

    /**
     * The mode AppOpsService.noteOperation gives an op noted with a package that is not the caller's, as
     * AppOpsManager.modeToName.  check_op_validate_package is enabled in AOSP 17's release configuration, so
     * noteOperationImpl takes validateOpRequest: a missing package (or a null one, which resolvePackageName
     * leaves unresolved) is MODE_IGNORED; an installed package of another uid passes it and then fails
     * verifyAndGetBypass's ownership check, which is MODE_ERRORED.  [PARTIAL] AOSP also answers MODE_IGNORED for
     * an installed package hidden from the caller (filterAppAccess); package visibility is not modelled here, so
     * every installed package counts as visible.
     */
    private static String foreignPackageOpMode(String packageName) {
        if (packageName == null) {
            return "ignore";
        }
        return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, callingUserId()) >= 0
                ? "deny" : "ignore";
    }

    /**
     * A caller AOSP would serve past its permission checks (a granted signature or privileged permission) needs
     * wallpaper service state this product does not have: deferred with a WARN, never a fake answer.
     */
    private static SecurityException deferred(String operation) {
        String message = operation + " requires the Android wallpaper service";
        AdapterLog.deferred(TAG, message);
        return new SecurityException(message);
    }

    /**
     * getWallpaperWithFeature's read gate.  READ_WALLPAPER_INTERNAL, or all-files access, lets the caller read;
     * otherwise StorageManager.checkPermissionReadImages(enforce = true) decides and throws AOSP's text.
     *
     * [PARTIAL] AOSP's check notes three app ops besides the permissions: OP_MANAGE_EXTERNAL_STORAGE,
     * OP_READ_EXTERNAL_STORAGE (checkPermissionAndAppOp: any mode but MODE_ALLOWED throws
     * "Op READ_EXTERNAL_STORAGE <mode> for package <pkg>") and OP_READ_MEDIA_IMAGES.  The adapter layer keeps no
     * per-op mode: AppOpsManagerAdapter derives every op's mode from the OH grant of the op's permission, and
     * its setMode / setUidMode are no-ops.  So here each op follows its permission, as PermissionPolicyService
     * sets it (MODE_ALLOWED when granted, MODE_IGNORED when not): OP_READ_EXTERNAL_STORAGE is allowed once
     * READ_EXTERNAL_STORAGE is held, and the OP_READ_MEDIA_IMAGES denial carries "ignore".  An op set apart from
     * its permission (the appops shell command, a settings toggle) is not modelled.  MANAGE_EXTERNAL_STORAGE's
     * OH grant (ohos.permission.FILE_ACCESS_MANAGER) stands for both that permission and its op.
     */
    private static void enforceReadWallpaper(String callingPkg) {
        // READ_WALLPAPER_INTERNAL: a permission check without the package.
        if (hasPermission(Manifest.permission.READ_WALLPAPER_INTERNAL)) {
            return;
        }
        // MANAGE_EXTERNAL_STORAGE is signature|appop|preinstalled: an ordinary app is not granted the permission
        // (AppIdPermissionPolicy grants signature protection only), so its access is the op, noted with the
        // caller's package (hasAppOpPermission, again in checkExternalStoragePermissionAndAppOp).  For a package
        // that is not the caller's the op is never MODE_ALLOWED (ERRORED or IGNORED, see foreignPackageOpMode),
        // and AOSP falls through to the READ_EXTERNAL_STORAGE steps without an exception.  The OH grant stands
        // for the op, so it counts only with the caller's own package.
        if (hasPermission(Manifest.permission.MANAGE_EXTERNAL_STORAGE) && packageBelongsToCaller(callingPkg)) {
            return;
        }
        // checkExternalStoragePermissionAndAppOp -> checkPermissionAndAppOp(READ_EXTERNAL_STORAGE,
        // OP_READ_EXTERNAL_STORAGE); the op follows the permission (see above).
        // READ_EXTERNAL_STORAGE at targetSdkVersion T or later: the system server would still grant it
        // (SoftRestrictedPermissionPolicy.mayGrantPermission is true from Q), but PermissionController's
        // StorageGrantBehavior answers a request for the STORAGE group with NO_UI_REJECT_THIS_GROUP, so the
        // runtime request never grants it.  The OH grants behind it (READ_IMAGEVIDEO + READ_AUDIO) come from the
        // app's READ_MEDIA_* requests, so they do not count for it.  [PARTIAL] AOSP can still hold it through
        // `pm grant`, or keep a grant across an update to target T (AppIdPermissionPolicy revokes storage
        // permissions only on a target-SDK downgrade or a new legacy-storage request); here it is never held at
        // target T or later.
        if (targetSdkVersion() >= Build.VERSION_CODES.TIRAMISU
                || !hasPermission(Manifest.permission.READ_EXTERNAL_STORAGE)) {
            throw new SecurityException("Permission " + Manifest.permission.READ_EXTERNAL_STORAGE
                    + " denied for package " + callingPkg);
        }
        // The op is noted with the caller's package (StorageManager.checkPermissionAndAppOp, note = true), and
        // AppOpsService.noteOperation verifies that the package belongs to the uid; a package that is not the
        // caller's never gets MODE_ALLOWED there, so the read is refused with that op's text.
        if (!packageBelongsToCaller(callingPkg)) {
            throw new SecurityException("Op READ_EXTERNAL_STORAGE " + foreignPackageOpMode(callingPkg)
                    + " for package " + callingPkg);
        }
        // noteAppOpAllowingLegacy(OP_READ_MEDIA_IMAGES).  [PARTIAL] OP_LEGACY_STORAGE is not modelled (read as not
        // allowed); on this product READ_EXTERNAL_STORAGE includes ohos.permission.READ_IMAGEVIDEO, which is
        // READ_MEDIA_IMAGES, so an app that passed the check above never gets here.
        if (!hasPermission(Manifest.permission.READ_MEDIA_IMAGES)) {
            throw new SecurityException("Op READ_MEDIA_IMAGES ignore for package " + callingPkg);
        }
    }

    // ------------------------------------------------------------------ displays

    private static Display display(int displayId) {
        return DisplayManagerGlobal.getInstance().getRealDisplay(displayId);
    }

    /** WallpaperDisplayHelper.isValidDisplay. */
    private static boolean isValidDisplay(int displayId) {
        return display(displayId) != null;
    }

    /** WallpaperDisplayHelper.getMaximumSizeDimension: an unknown display falls back to the default one. */
    private static int maximumSizeDimension(int displayId) {
        Display display = display(displayId);
        if (display == null) {
            display = display(Display.DEFAULT_DISPLAY);
        }
        return display.getMaximumSizeDimension();
    }

    /**
     * WallpaperDisplayHelper.getDisplayDataOrCreate with ensureSaneWallpaperDisplaySize.  baseSize is the
     * display's maximumSizeDimension, looked up by the caller before it took mLock.
     */
    private int[] displayDataLocked(int displayId, int baseSize) {
        int[] data = mDisplayDatas.get(displayId);
        if (data == null) {
            data = new int[] {-1, -1};
            if (data[0] < baseSize) {
                data[0] = baseSize;
            }
            if (data[1] < baseSize) {
                data[1] = baseSize;
            }
            mDisplayDatas.put(displayId, data);
        }
        return data;
    }

    // ------------------------------------------------------------------ setting the wallpaper

    @Override
    public ParcelFileDescriptor setWallpaper(String name, String callingPackage, WallpaperDescription description,
            boolean allowBackup, Bundle extras, int which, IWallpaperManagerCallback completion, int userId) {
        handleIncomingUser(userId, "changing wallpaper");
        checkPermission(Manifest.permission.SET_WALLPAPER);
        if ((which & (FLAG_LOCK | FLAG_SYSTEM)) == 0) {
            throw new IllegalArgumentException("Must specify a valid wallpaper category to set");
        }
        if (!isWallpaperSupported(callingPackage) || !isSetWallpaperAllowed(callingPackage)) {
            return null;
        }
        throw deferred("setWallpaper");
    }

    @Override
    public void setWallpaperComponentChecked(WallpaperDescription description, String callingPackage, int which,
            int userId) {
        // AOSP: isWallpaperSupported (the package check), isSetWallpaperAllowed, then
        // setWallpaperDescriptionInternal: the user check ("changing live wallpaper") and SET_WALLPAPER_COMPONENT
        // (signature|privileged).  isSetWallpaperAllowed = false is this adapter's stand-in for "the OH wallpaper
        // is not written from Android", not a user restriction; answering the restricted user's silent return
        // would make WallpaperManager.setWallpaperComponentWithDescription report success.  So the component path
        // answers as AOSP on a device without DISALLOW_SET_WALLPAPER: an ordinary caller gets the SecurityException.
        if (!isWallpaperSupported(callingPackage)) {
            return;
        }
        handleIncomingUser(userId, "changing live wallpaper");
        checkPermission(Manifest.permission.SET_WALLPAPER_COMPONENT);
        throw deferred("setWallpaperComponentChecked");
    }

    @Override
    public void setWallpaperComponent(ComponentName name) {
        // setWallpaperDescriptionInternal for UserHandle.getCallingUserId(): the user check passes for the
        // caller's own user, then SET_WALLPAPER_COMPONENT (signature|privileged) is required.
        checkPermission(Manifest.permission.SET_WALLPAPER_COMPONENT);
        throw deferred("setWallpaperComponent");
    }

    @Override
    public void setWallpaperDescriptionId(String newId, int which, int userId) {
        // AOSP checks nothing and renames the description of that user's wallpaper data, which only
        // getWallpaperInstance with READ_WALLPAPER_INTERNAL reads back: nothing an ordinary app can observe.
    }

    @Override
    public void clearWallpaper(String callingPackage, int which, int userId) {
        checkPermission(Manifest.permission.SET_WALLPAPER);
        if (!isWallpaperSupported(callingPackage) || !isSetWallpaperAllowed(callingPackage)) {
            return;
        }
        throw deferred("clearWallpaper");
    }

    // ------------------------------------------------------------------ reading the wallpaper

    @Override
    public ParcelFileDescriptor getWallpaper(String callingPkg, IWallpaperManagerCallback cb, int which,
            Bundle outParams, int userId) {
        return getWallpaperWithFeature(callingPkg, null, cb, which, outParams, userId, /* getCropped= */ true);
    }

    @Override
    public ParcelFileDescriptor getWallpaperWithFeature(String callingPkg, String callingFeatureId,
            IWallpaperManagerCallback cb, int which, Bundle outParams, int wallpaperUserId, boolean getCropped) {
        enforceReadWallpaper(callingPkg);
        wallpaperUserId = handleIncomingUser(wallpaperUserId, "getWallpaper");
        if (which != FLAG_SYSTEM && which != FLAG_LOCK) {
            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper to read");
        }
        if (which == FLAG_LOCK || wallpaperUserId != callingUserId()) {
            // No lock-screen wallpaper data, and no other user's wallpaper data.
            return null;
        }
        int baseSize = maximumSizeDimension(Display.DEFAULT_DISPLAY);
        int width;
        int height;
        synchronized (mLock) {
            int[] data = displayDataLocked(Display.DEFAULT_DISPLAY, baseSize);
            width = data[0];
            height = data[1];
        }
        if (outParams != null) {
            outParams.putInt("width", width);
            outParams.putInt("height", height);
        }
        if (cb != null) {
            // Outside mLock; RemoteCallbackList's own monitor as in registerWallpaperColorsCallback.
            mWallpaperCallbacks.register(cb);
        }
        // Nobody set a wallpaper, so there is no wallpaper file: the client falls back to default_wallpaper.
        return null;
    }

    @Override
    public ParcelFileDescriptor getCroppedDefaultWallpaper(String callingPackage, int which, int displayId) {
        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);
        if (callingPackage == null) {
            return null;
        }
        throw deferred("getCroppedDefaultWallpaper");
    }

    @Override
    public List getBitmapCrops(List<Point> displaySizes, int which, boolean originalBitmap, int userId) {
        userId = handleIncomingUser(userId, "getBitmapCrop");
        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);
        // An ImageWallpaper without crop hints and of unknown size (the default wallpaper) answers null, as does a
        // missing lock-screen wallpaper.
        return null;
    }

    @Override
    public Bundle getCurrentBitmapCrops(int which, int userId) {
        userId = handleIncomingUser(userId, "getBitmapCrop");
        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);
        if (which == FLAG_LOCK || userId != callingUserId()) {
            return null;
        }
        // The default wallpaper has no crop hints.
        return new Bundle();
    }

    @Override
    public List getFutureBitmapCrops(Point bitmapSize, List<Point> displaySizes, int[] screenOrientations,
            List<Rect> crops) {
        // [PARTIAL] AOSP computes the preview with WallpaperCropper over the default display's sizes (no
        // permission needed; a @TestApi of WallpaperManager); that cropper is not part of this product.
        AdapterLog.partial(TAG, "getFutureBitmapCrops: wallpaper crop preview not modelled");
        throw new UnsupportedOperationException("getFutureBitmapCrops: wallpaper crop preview not modelled");
    }

    @Override
    public Rect getBitmapCrop(Point bitmapSize, int[] screenOrientations, List<Rect> crops) {
        // [PARTIAL] as getFutureBitmapCrops.
        AdapterLog.partial(TAG, "getBitmapCrop: wallpaper crop preview not modelled");
        throw new UnsupportedOperationException("getBitmapCrop: wallpaper crop preview not modelled");
    }

    @Override
    public int getWallpaperIdForUser(int which, int userId) {
        userId = handleIncomingUser(userId, "getWallpaperIdForUser");
        if (which != FLAG_SYSTEM && which != FLAG_LOCK) {
            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper");
        }
        if (which == FLAG_LOCK || userId != callingUserId()) {
            return -1;
        }
        return FACTORY_WALLPAPER_ID;
    }

    @Override
    public WallpaperInfo getWallpaperInfo(int userId) {
        return getWallpaperInfoWithFlags(FLAG_SYSTEM, userId);
    }

    @Override
    public WallpaperInfo getWallpaperInfoWithFlags(int which, int userId) {
        handleIncomingUser(userId, "getWallpaperInfo");
        // A static wallpaper has no WallpaperInfo (a missing lock-screen wallpaper has no instance at all).
        return null;
    }

    @Override
    public WallpaperInstance getWallpaperInstance(int which, int userId) {
        userId = handleIncomingUser(userId, "getWallpaperInfo");
        if (which == FLAG_LOCK || userId != callingUserId()) {
            return null;
        }
        // requireReadWallpaper: without READ_WALLPAPER_INTERNAL the answer is null, not an exception.
        if (!hasPermission(Manifest.permission.READ_WALLPAPER_INTERNAL)) {
            return null;
        }
        throw deferred("getWallpaperInstance");
    }

    @Override
    public ParcelFileDescriptor getWallpaperInfoFile(int userId) {
        // [PARTIAL] AOSP opens the user's wallpaper_info.xml (no permission check); this product keeps no Android
        // wallpaper settings file.
        return null;
    }

    @Override
    public boolean hasNamedWallpaper(String name) {
        // The caller's own user only (no cross-user permission here); the factory wallpaper's name is "".
        return name.equals(FACTORY_WALLPAPER_NAME);
    }

    @Override
    public boolean isStaticWallpaper(int which) {
        // FLAG_LOCK: no lock-screen wallpaper data, so false; otherwise the system wallpaper is ImageWallpaper.
        return which != FLAG_LOCK;
    }

    @Override
    public boolean lockScreenWallpaperExists() {
        return false;
    }

    @Override
    public boolean hasSetWallpaper() {
        // postpone_wallpaper_change_notification_on_unlock_user is enabled in AOSP 17's release configuration:
        // switchUser wraps the boot bind's reply (wrapReplyToNotifyWallpaperChanged), and when the factory engine
        // reports, notifyWallpaperChanged sets mHasSetWallpaper.  The factory wallpaper is up for every app here.
        return true;
    }

    @Override
    public boolean isWallpaperBackupEligible(int which, int userId) {
        // No user check.  WallpaperDataParser.loadSettingsLocked sets allowBackup = true on a user's new system
        // WallpaperData and saves it ("backup"), and nothing has cleared it; there is no lock-screen data and no
        // other user's data.
        return which != FLAG_LOCK && userId == callingUserId();
    }

    // ------------------------------------------------------------------ dimensions

    @Override
    public void setDimensionHints(int width, int height, String callingPackage, int displayId) {
        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);
        if (!isWallpaperSupported(callingPackage)) {
            return;
        }
        // [PARTIAL] AOSP first clamps both to GLHelper.getMaxTextureSize(); not known here.
        if (width <= 0 || height <= 0) {
            throw new IllegalArgumentException("width and height must be > 0");
        }
        if (!isValidDisplay(displayId)) {
            throw new IllegalArgumentException("Cannot find display with id=" + displayId);
        }
        int baseSize = maximumSizeDimension(displayId);
        synchronized (mLock) {
            int[] data = displayDataLocked(displayId, baseSize);
            data[0] = width;
            data[1] = height;
        }
        // [PARTIAL] AOSP then hands the size to the factory engine and calls the wallpaper change callbacks; no
        // engine runs here and no callback fires (see the class comment).
    }

    @Override
    public int getWidthHint(int displayId) {
        if (!isValidDisplay(displayId)) {
            throw new IllegalArgumentException("Cannot find display with id=" + displayId);
        }
        int baseSize = maximumSizeDimension(displayId);
        synchronized (mLock) {
            return displayDataLocked(displayId, baseSize)[0];
        }
    }

    @Override
    public int getHeightHint(int displayId) {
        if (!isValidDisplay(displayId)) {
            throw new IllegalArgumentException("Cannot find display with id=" + displayId);
        }
        int baseSize = maximumSizeDimension(displayId);
        synchronized (mLock) {
            return displayDataLocked(displayId, baseSize)[1];
        }
    }

    @Override
    public void setDisplayPadding(Rect padding, String callingPackage, int displayId) {
        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);
        if (!isWallpaperSupported(callingPackage)) {
            return;
        }
        if (!isValidDisplay(displayId)) {
            throw new IllegalArgumentException("Cannot find display with id=" + displayId);
        }
        if (padding.left < 0 || padding.top < 0 || padding.right < 0 || padding.bottom < 0) {
            throw new IllegalArgumentException("padding must be positive: " + padding);
        }
        int maxSize = maximumSizeDimension(displayId);
        int paddingWidth = padding.left + padding.right;
        int paddingHeight = padding.top + padding.bottom;
        if (paddingWidth > maxSize) {
            throw new IllegalArgumentException("padding width " + paddingWidth + " exceeds max width " + maxSize);
        }
        if (paddingHeight > maxSize) {
            throw new IllegalArgumentException("padding height " + paddingHeight + " exceeds max height " + maxSize);
        }
        // [PARTIAL] AOSP stores the padding for the engine and, once the factory engine has it, calls the
        // wallpaper change callbacks; here it is validated only and no callback fires (see the class comment).
        synchronized (mLock) {
            displayDataLocked(displayId, maxSize);
        }
    }

    // ------------------------------------------------------------------ support and permission queries

    @Override
    public boolean isWallpaperSupported(String callingPackage) {
        if (!packageBelongsToCaller(callingPackage)) {
            throw new IllegalArgumentException("Invalid package or package does not belong to uid:" + callingUid());
        }
        // OP_WRITE_WALLPAPER keeps its default MODE_ALLOWED: no DISALLOW_WALLPAPER restriction exists here.
        return true;
    }

    @Override
    public boolean isSetWallpaperAllowed(String callingPackage) {
        // [PARTIAL] AOSP's answer for a user under DISALLOW_SET_WALLPAPER (and for a package of another uid):
        // the OH desktop wallpaper is not written from Android.
        return false;
    }

    // ------------------------------------------------------------------ colors

    @Override
    public WallpaperColors getWallpaperColors(int which, int userId, int displayId) {
        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {
            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");
        }
        userId = handleIncomingUser(userId, "getWallpaperColors");
        // FLAG_LOCK falls back to the system wallpaper (no lock-screen data); another user has no data (null).
        // [PARTIAL] The system wallpaper's primaryColors stay null ("colors unknown") until a wallpaper engine
        // reports them; none runs here.
        WallpaperColors colors = null;
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_COLORS);
        if (ev != null) {
            ev.isNull(AdapterLog.RoutedField.RESULT)
                    .token(AdapterLog.RoutedField.BRANCH, which == FLAG_LOCK ? "LOCK" : "SYSTEM").emit();
        }
        return colors;
    }

    @Override
    public void registerWallpaperColorsCallback(IWallpaperManagerCallback cb, int userId, int displayId) {
        userId = handleIncomingUserAllowAll(userId, "registerWallpaperColorsCallback");
        RemoteCallbackList<IWallpaperManagerCallback> listeners;
        synchronized (mLock) {
            listeners = mColorsChangedListeners
                    .computeIfAbsent(userId, u -> new HashMap<>())
                    .computeIfAbsent(displayId, d -> new RemoteCallbackList<>());
        }
        // Outside mLock: register calls cb.asBinder().  RemoteCallbackList calls it under its own monitor, as in
        // AOSP's service (for an in-process Stub asBinder() is `this`); that lock order is RemoteCallbackList's,
        // identical to AOSP's, and the adapter holds none of its own locks here.
        listeners.register(cb);
        int count = listeners.getRegisteredCallbackCount();
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_REGISTER_COLORS);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "list", count)
                    .token(AdapterLog.RoutedField.BRANCH, "PROCESS_LOCAL").emit();
        }
    }

    @Override
    public void unregisterWallpaperColorsCallback(IWallpaperManagerCallback cb, int userId, int displayId) {
        userId = handleIncomingUserAllowAll(userId, "unregisterWallpaperColorsCallback");
        RemoteCallbackList<IWallpaperManagerCallback> listeners = null;
        synchronized (mLock) {
            Map<Integer, RemoteCallbackList<IWallpaperManagerCallback>> displays = mColorsChangedListeners.get(userId);
            if (displays != null) {
                listeners = displays.get(displayId);
            }
        }
        if (listeners != null) {
            // Outside mLock: unregister calls cb.asBinder(), under RemoteCallbackList's own monitor (see register).
            listeners.unregister(cb);
        }
    }

    @Override
    public void addOnLocalColorsChangedListener(ILocalWallpaperColorConsumer callback, List<RectF> regions,
            int which, int userId, int displayId) {
        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {
            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");
        }
        // [PARTIAL] AOSP hands the regions to the wallpaper engine, which reports their colors; with no engine
        // AOSP returns here without registering, which is this product's state.
    }

    @Override
    public void removeOnLocalColorsChangedListener(ILocalWallpaperColorConsumer callback, List<RectF> area,
            int which, int userId, int displayId) {
        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {
            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");
        }
        if (callingUserId() != userId) {
            throw new SecurityException("calling user id does not match");
        }
        // Nothing was registered (see addOnLocalColorsChangedListener).
    }

    // ------------------------------------------------------------------ system-only methods

    @Override
    public String getName() {
        // AOSP throws a plain RuntimeException ("getName() can only be called from the system process").  A plain
        // RuntimeException has no Parcel exception code, so Binder.execTransactInternal's writeException rethrows
        // it, JavaBBinder logs it and answers UNKNOWN_TRANSACTION, and the app's proxy reads an empty reply:
        // the caller sees null.
        return null;
    }

    @Override
    public void settingsRestored() {
        // As getName: AOSP's RuntimeException for a caller other than the system never reaches the app, which
        // sees a normal return.
    }

    @Override
    public void setInAmbientMode(boolean inAmbientMode, long animationDuration) {
        // oneway; AOSP checks nothing and forwards the mode to the wallpaper engines, of which there are none.
    }

    @Override
    public void notifyWakingUp(int x, int y, Bundle extras) {
        // oneway: AOSP's checkCallerIsSystemOrSystemUi SecurityException is not returned to the caller.
    }

    @Override
    public void notifyGoingToSleep(int x, int y, Bundle extras) {
        // checkCallerIsSystemOrSystemUi: the caller is not system_server, so STATUS_BAR_SERVICE is required.
        if (!hasPermission(Manifest.permission.STATUS_BAR_SERVICE)) {
            throw new SecurityException("Access denied: only system processes can call this");
        }
        // AOSP then dispatches COMMAND_GOING_TO_SLEEP to the wallpaper engines, of which there are none.
    }

    @Override
    public void setWallpaperDimAmount(float dimAmount, int displayId, boolean temporary) {
        // oneway: AOSP's SET_WALLPAPER_DIM_AMOUNT (signature|privileged) SecurityException is not returned to the
        // caller.
    }

    @Override
    public float getWallpaperDimAmount() {
        checkPermission(Manifest.permission.SET_WALLPAPER_DIM_AMOUNT);
        // Nobody dimmed the wallpaper.
        return 0.0f;
    }
}
