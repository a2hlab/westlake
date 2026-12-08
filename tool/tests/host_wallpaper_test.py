#!/usr/bin/env python3
# host-suite: darwin-safe
"""Compile the production WallpaperManager adapter (R-ADP-111) against AOSP 17's IWallpaperManager AIDL together with
AOSP's own WallpaperManager client code, and drive both apps' calls through them.

What is real:
- adapter.wallpaper.WallpaperManagerAdapter, adapter.core.IncomingUser and adapter.packagemanager.PermissionMapper (the
  production Android -> OH permission table, e.g. READ_EXTERNAL_STORAGE = READ_IMAGEVIDEO + READ_AUDIO), compiled as
  they are; signature permissions that production leaves unmapped get a test row by reflection where a scenario needs
  a holder;
- OHServiceManager.lookupAdapter and getAdapterBinder, cut from OHServiceManager.java as they are: the harness gets
  the "wallpaper" Binder through them (reflection on the real adapter class) before building WallpaperManager;
- IWallpaperManager / IWallpaperManagerCallback / ILocalWallpaperColorConsumer, generated from the AOSP 17 AIDL (the
  abstract method set is AOSP's, so javac checks that the adapter answers every method);
- a slice of AOSP 17 android.app.WallpaperManager cut from the AOSP source as it is: the Globals and CachedWallpaper
  classes, initGlobals, the constructor, the colors / drawable / info / id / support / hint methods the apps reach,
  openDefaultWallpaper, checkExactlyOneWallpaperFlagSet and the listener interfaces.  Only openRawDefaultWallpaper
  (framework-res default_wallpaper; pinned) and the platform types under them are fixtures.
The platform boundary is a fixture: Process / UserHandle identity, the permission answers (the package's parsed
<uses-permission> list and targetSdkVersion; PackageManagerAdapter.checkPermission answers granted for everything, as
its OH fallback does, and must not decide; AppOpsManagerAdapter.verifyOhPermission's OH grants, given directly by
each scenario), DisplayManagerGlobal's displays, RemoteCallbackList (records registrations and
broadcasts), Handler, CompatChanges and the bitmap decoders.  Binder.getCallingUid() is another app's uid throughout
(the app thread serving an incoming call): the service must still answer for this process.

Every AOSP answer the adapter reproduces is pinned (file, text) against the AOSP tree; constants are read from it.
A run passes only with rc 0 and exactly one "passed=N failed=0" line.  The harness reports a failed check (an
AssertionError: a check or a fixture's assertion) as "passed=N failed=1 CHECK <error>" and an exception of the code
under test (a RuntimeException the scenario did not expect) as "passed=N failed=1 UNEXPECTED <exception>", both with
exit 1.  Any other Throwable (LinkageError, NoClassDefFoundError, VerifyError, ExceptionInInitializerError, ...),
also one the routing code swallowed (getAdapterBinder catches Throwable; the OHEnvironment fixture records it), is a
fault of the run: "passed=N failed=0 ERROR <error>" with exit 2.
--selftest-mutations applies MUTATIONS one at a time (in parallel) and classifies each: KILLED (it compiled and the
JVM exited 1 with exactly one CHECK or UNEXPECTED summary), NOCOMPILE (javac refused it; not a kill), SURVIVED (rc 0
with failed=0), ERROR (anything else: a JVM error, a crash, a missing or inconsistent summary, a tool fault; never a
kill).  Every mutant must be KILLED.  It then runs RUNNER_SELFTEST, injected faults with a known verdict (JVM errors
thrown and swallowed, a missing Java launcher, a real behaviour change, no change); each must get exactly its
verdict.  --inject-tool-failure gives every mutant run a Java launcher that does not exist (every mutant must then be
ERROR and the gate must fail).
AOSP: $AOSP_ROOT, else ~/aosp, ~/aosp, ~/aosp,
~/aosp.  JDK: $JAVA_HOME/bin, else the AOSP prebuilt jdk21, else PATH.
Run: python3 tool/tests/host_wallpaper_test.py [--selftest-mutations [--inject-tool-failure]]
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routed_fixture import with_routed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / 'src/framework/app-bridge'
ADAPTER = BRIDGE / 'wallpaper/java/WallpaperManagerAdapter.java'
INCOMING_USER = BRIDGE / 'core/java/IncomingUser.java'
ROUTE = BRIDGE / 'core/java/OHServiceManager.java'
PERMISSION_MAPPER = BRIDGE / 'package-manager/java/PermissionMapper.java'

FB = 'frameworks/base/'
APP = FB + 'core/java/android/app/'
AIDL = APP + 'IWallpaperManager.aidl'
CALLBACK_AIDL = APP + 'IWallpaperManagerCallback.aidl'
LOCAL_AIDL = APP + 'ILocalWallpaperColorConsumer.aidl'
CLIENT = APP + 'WallpaperManager.java'
SVC = FB + 'services/core/java/com/android/server/wallpaper/WallpaperManagerService.java'
DISPLAY_HELPER = FB + 'services/core/java/com/android/server/wallpaper/WallpaperDisplayHelper.java'
DATA = FB + 'services/core/java/com/android/server/wallpaper/WallpaperData.java'
STORAGE = FB + 'core/java/android/os/storage/StorageManager.java'
APPOPS = APP + 'AppOpsManager.java'
REGISTRY = APP + 'SystemServiceRegistry.java'
CONFIG = FB + 'core/res/res/values/config.xml'
MANIFEST = FB + 'core/res/AndroidManifest.xml'
APPOPS_SVC = FB + 'services/core/java/com/android/server/appop/AppOpsService.java'
PERM_POLICY = FB + 'services/permission/java/com/android/server/permission/access/permission/AppIdPermissionPolicy.kt'
STORAGE_GRANT = ('packages/modules/Permission/PermissionController/src/com/android/permissioncontroller/permission/ui/'
                 'model/grantPermissions/StorageGrantBehavior.kt')

# (AOSP file, text that must still be there): the behaviour the adapter and the harness reproduce.
AOSP_PINS = [
    # The fetcher: a real WallpaperManager over the Binder when the service is enabled.
    (REGISTRY, 'final IBinder b = ServiceManager.getService(Context.WALLPAPER_SERVICE);'),
    (REGISTRY, '// Bad state - WallpaperManager methods will throw exception'),
    (REGISTRY, 'return new WallpaperManager(service, ctx.getOuterContext(),'),
    (CONFIG, '<bool name="config_enableWallpaperService">true</bool>'),
    (CONFIG, '<bool name="config_optimizeDefaultWallpaper">false</bool>'),
    (CONFIG, '<bool name="config_useDefaultWallpaperUntilUnlocked">false</bool>'),
    # The client's default image (openRawDefaultWallpaper, a fixture here).
    (CLIENT, 'defaultResId = R.drawable.default_wallpaper;'),
    (CLIENT, 'return openRawDefaultWallpaper(context, which);'),
    # checkPermission, the caller checks and user handling.
    (SVC, 'throw new SecurityException("Access denied to process: " + Binder.getCallingPid()'),
    (SVC, '+ ", must have permission " + permission);'),
    (SVC, 'return mContext.checkCallingOrSelfPermission(permission) == PERMISSION_GRANTED;'),
    (SVC, '"Invalid package or package does not belong to uid:"'),
    (SVC, 'return mAppOpsManager.checkOpNoThrow(AppOpsManager.OP_WRITE_WALLPAPER, callingUid,'),
    (APPOPS, '.setRestriction(UserManager.DISALLOW_WALLPAPER)'),
    (SVC, 'return !umi.hasUserRestriction(UserManager.DISALLOW_SET_WALLPAPER, callingUserId);'),
    (FB + 'services/core/java/com/android/server/am/UserController.java', 'if (!allowAll) {'),
    (FB + 'services/core/java/com/android/server/am/UserController.java', 'ensureNotSpecialUser(targetUserId);'),
    # Reading the wallpaper.
    (SVC, 'final boolean hasPrivilege = hasPermission(READ_WALLPAPER_INTERNAL);'),
    (SVC, 'boolean hasManageExternalStorage = hasPermission(MANAGE_EXTERNAL_STORAGE)'),
    (SVC, '|| hasAppOpPermission(MANAGE_EXTERNAL_STORAGE, callingUid, callingPkg,'),
    (SVC, 'final int opMode = mAppOpsManager.noteOpNoThrow(op, callingUid, callingPackage,'),
    (SVC, '            case AppOpsManager.MODE_DEFAULT:\n                return hasPermission(permission);\n            default:\n                return false;'),
    (STORAGE, 'final int mode = mAppOps.noteOpNoThrow(OP_MANAGE_EXTERNAL_STORAGE, uid, packageName,'),
    (STORAGE, 'if (mode == AppOpsManager.MODE_DEFAULT && mContext.checkPermission('),
    # MANAGE_EXTERNAL_STORAGE (signature|appop|preinstalled): signature protection grants it; appop keeps only flags.
    (PERM_POLICY, 'val shouldGrantBySignature ='),
    (PERM_POLICY, 'newFlags or (oldFlags and (PermissionFlags.ROLE or PermissionFlags.USER_SET))'),
    (SVC, 'mContext.getSystemService(StorageManager.class).checkPermissionReadImages(true,'),
    (SVC, 'wallpaperUserId, false, true, "getWallpaper", null);'),
    (SVC, '"Must specify exactly one kind of wallpaper to read");'),
    (SVC, 'outParams.putInt("width", wpdData.mWidth);'),
    (SVC, 'outParams.putInt("height", wpdData.mHeight);'),
    (SVC, 'wallpaper.callbacks.register(cb);'),
    (SVC, 'File result = getCropped ? wallpaper.getCropFile() : wallpaper.getWallpaperFile();'),
    (STORAGE, 'READ_EXTERNAL_STORAGE, OP_READ_EXTERNAL_STORAGE)) {'),
    (STORAGE, 'return noteAppOpAllowingLegacy(enforce, pid, uid, packageName, featureId,'),
    (STORAGE, '"Permission " + permission + " denied for package " + packageName);'),
    (STORAGE, 'throw new SecurityException("Op " + AppOpsManager.opToName(op) + " "'),
    (STORAGE, '+ AppOpsManager.modeToName(mode) + " for package " + packageName);'),
    (APPOPS, 'new AppOpInfo.Builder(OP_READ_MEDIA_IMAGES, OPSTR_READ_MEDIA_IMAGES, "READ_MEDIA_IMAGES")'),
    (APPOPS, '"ignore",       // MODE_IGNORED'),
    (FB + 'services/core/java/com/android/server/policy/PermissionPolicyService.java', 'appOpMode = MODE_IGNORED;'),
    # Grants: only requested permissions keep state; split permissions are implicit requests; storage at target T.
    (PERM_POLICY, 'if (permissionName !in requestedPermissions) {'),
    (PERM_POLICY, 'setPermissionFlags(appId, userId, permissionName, 0)'),
    (PERM_POLICY, 'isNewlyRequestingLegacyExternalStorage || isTargetSdkVersionDowngraded'),
    (PERM_POLICY, 'permissionName in STORAGE_AND_MEDIA_PERMISSIONS &&'),
    (FB + 'core/java/android/content/pm/PackageParser.java', 'if (pkg.applicationInfo.targetSdkVersion >= spi.getTargetSdk()'),
    (FB + 'core/java/android/content/pm/PackageParser.java', 'pkg.implicitPermissions.add(perm);'),
    (FB + 'data/etc/platform.xml', '<split-permission name="android.permission.READ_EXTERNAL_STORAGE"\n'
     '                      targetSdk="33">\n        <new-permission name="android.permission.READ_MEDIA_IMAGES" />'),
    (FB + 'services/core/java/com/android/server/policy/SoftRestrictedPermissionPolicy.java',
     'return isWhiteListed || targetSDK >= Build.VERSION_CODES.Q;'),
    (STORAGE_GRANT, '} else if (appSupportsSplitStoragePermissions && group.permGroupName == STORAGE) {'),
    (STORAGE_GRANT, 'return Prompt.NO_UI_REJECT_THIS_GROUP'),
    (STORAGE_GRANT, 'SdkLevel.isAtLeastT() && group.packageInfo.targetSdkVersion >= Build.VERSION_CODES.TIRAMISU'),
    (FB + 'core/java/android/os/RemoteCallbackList.java', 'synchronized (mInterfaces) {'),
    # The storage op is noted with the caller's package; ownership is verified there (check_op_validate_package).
    (STORAGE, 'mode = appOps.noteOpNoThrow(op, uid, packageName, featureId, null);'),
    (APPOPS_SVC, 'resolvedPackageName = validateOpRequest(code, uid, packageName,'),
    (APPOPS_SVC, 'if (!isPackageExisted(packageName)) {'),
    (APPOPS_SVC, 'if (getPackageManagerInternal().filterAppAccess(packageName, callingUid, userId)) {'),
    (APPOPS_SVC, 'logVerifyAndGetBypassFailure(uid, e, "noteOperation");'),
    (APPOPS_SVC, '+ "Package \\"" + packageName + "\\" does not belong to uid " + uid'),
    (APPOPS_SVC, 'return checkOpValidatePackage();'),
    (APPOPS, '"deny",         // MODE_ERRORED'),
    ('build/release/aconfig/bp2a/android.permission.flags/check_op_validate_package_flag_values.textproto',
     'name: "check_op_validate_package"\n  state: ENABLED'),
    ('build/release/release_configs/cp2a.textproto', 'inherits: "cp1a"'),
    ('build/release/release_configs/cp1a.textproto', 'inherits: "bp4a"'),
    ('build/release/release_configs/bp4a.textproto', 'inherits: "bp3a"'),
    ('build/release/release_configs/bp3a.textproto', 'inherits: "bp2a"'),
    # Component set: every client path ends in setWallpaperComponentChecked; the server's order.
    (CLIENT, 'sGlobals.mService.setWallpaperComponentChecked(description, mContext.getOpPackageName(),'),
    (SVC, 'false /* all */, true /* full */, "changing live wallpaper",'),
    # hasSetWallpaper: the boot bind's reply notifies the change once the factory engine reports.
    ('build/release/aconfig/cp2a/android.app/postpone_wallpaper_change_notification_on_unlock_user_flag_values.textproto',
     'name: "postpone_wallpaper_change_notification_on_unlock_user"\n  state: ENABLED'),
    (SVC, '? wrapReplyToNotifyWallpaperChanged(systemWallpaper, reply)'),
    (SVC, '                        if (reply != null) reply.sendResult(data);\n'
     '                        notifyCallbacksLocked(wallpaper);\n                        notifyWallpaperChanged(wallpaper);'),
    # Hints: AOSP notifies the wallpaper change callbacks after a size or padding change (not modelled).
    (SVC, 'engine.setDesiredSize(width, height);'),
    (SVC, 'engine.setDisplayPadding(padding);'),
    (FB + 'core/java/android/os/RemoteCallbackList.java', 'IBinder binder = callbackInterface.asBinder();'),
    (FB + 'core/java/android/os/RemoteCallbackList.java', 'Interface i = mInterfaces.remove(callbackInterface.asBinder());'),
    (CLIENT, 'if (CompatChanges.isChangeEnabled(RETURN_DEFAULT_ON_SECURITY_EXCEPTION)'),
    (SVC, '// unknown (e.g. the default wallpaper). Return a special "null" value that will be'),
    (SVC, 'Binder.getCallingUid(), userId, false, true, "getBitmapCrop", null);'),
    (SVC, 'checkPermission(READ_WALLPAPER_INTERNAL);'),
    (SVC, 'checkPermission(android.Manifest.permission.READ_WALLPAPER_INTERNAL);'),
    (SVC, 'mWallpaperCropper.generateDefaultWallpaperCrop(context, cropFile, which,'),
    (SVC, 'SparseArray<Rect> defaultCrops = mWallpaperCropper.getDefaultCrops(cropMap, bitmapSize);'),
    # Ids, info, static.
    (SVC, 'throw new IllegalArgumentException("Must specify exactly one kind of wallpaper");'),
    (SVC, 'Binder.getCallingUid(), userId, false, true, "getWallpaperIdForUser", null);'),
    (SVC, 'return wallpaper.wallpaperId;'),
    (SVC, 'Binder.getCallingUid(), userId, false, true, "getWallpaperInfo", null);'),
    (SVC, 'return getWallpaperInstance(which, userId, true);'),
    (SVC, '|| (canQueryPackage && !requireReadWallpaper)) {'),
    (SVC, '// By convention we return null component for static wallpapers'),
    (SVC, 'File file = new File(getWallpaperDir(userId), WALLPAPER_INFO);'),
    (SVC, 'if (wd != null && name.equals(wd.name)) {'),
    (DATA, 'String name = "";'),
    (DATA, 'boolean allowBackup;'),
    (SVC, 'return (wallpaper != null) ? wallpaper.allowBackup : false;'),
    (SVC, 'return mImageWallpaper.equals(wallpaperData.getComponent());'),
    (SVC, 'WallpaperData wallpaperData = (which == FLAG_LOCK ? mLockWallpaperMap : mWallpaperMap)'),
    (SVC, 'return mLockWallpaperMap.get(mCurrentUserId) != null;'),
    (SVC, 'return mHasSetWallpaper.get();'),
    (SVC, 'mHasSetWallpaper.set(true);'),
    # Setting the wallpaper.
    (SVC, 'false /* all */, true /* full */, "changing wallpaper", null /* pkg */);'),
    (SVC, 'checkPermission(android.Manifest.permission.SET_WALLPAPER);'),
    (SVC, 'final String msg = "Must specify a valid wallpaper category to set";'),
    (SVC, 'if (!isWallpaperSupported(callingPackage) || !isSetWallpaperAllowed(callingPackage)) {'),
    (SVC, 'if (isWallpaperSupported(callingPackage) && isSetWallpaperAllowed(callingPackage)) {'),
    (SVC, 'checkPermission(android.Manifest.permission.SET_WALLPAPER_COMPONENT);'),
    (SVC, 'wallpaper.getDescription().toBuilder().setId(newId).build());'),
    # Dimensions.
    (SVC, 'checkPermission(android.Manifest.permission.SET_WALLPAPER_HINTS);'),
    (SVC, 'width = Math.min(width, GLHelper.getMaxTextureSize());'),
    (SVC, 'throw new IllegalArgumentException("width and height must be > 0");'),
    (SVC, 'throw new IllegalArgumentException("Cannot find display with id=" + displayId);'),
    (SVC, 'return wpdData.mWidth;'),
    (SVC, 'return wpdData.mHeight;'),
    (SVC, 'throw new IllegalArgumentException("padding must be positive: " + padding);'),
    (SVC, 'throw new IllegalArgumentException("padding width " + paddingWidth'),
    (SVC, '+ " exceeds max width " + maxSize);'),
    (SVC, 'throw new IllegalArgumentException("padding height " + paddingHeight'),
    (SVC, '+ " exceeds max height " + maxSize);'),
    (DISPLAY_HELPER, 'int mWidth = -1;'),
    (DISPLAY_HELPER, 'if (wpdData.mWidth < baseSize) {'),
    (DISPLAY_HELPER, 'display = mDisplayManager.getDisplay(DEFAULT_DISPLAY);'),
    (DISPLAY_HELPER, 'return mDisplayManager.getDisplay(displayId) != null;'),
    (FB + 'core/java/android/view/Display.java', 'return Math.max(mDisplayInfo.logicalWidth, mDisplayInfo.logicalHeight);'),
    (FB + 'graphics/java/android/graphics/Rect.java', 'sb.append("Rect("); sb.append(left); sb.append(", ");'),
    (FB + 'graphics/java/android/graphics/Rect.java', 'sb.append(top); sb.append(" - "); sb.append(right);'),
    (FB + 'graphics/java/android/graphics/Rect.java', 'sb.append(", "); sb.append(bottom); sb.append(")");'),
    # Colors.
    (SVC, 'throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");'),
    (SVC, 'userId, false, true, "getWallpaperColors", null);'),
    (SVC, 'WallpaperColors wallpaperColors = wallpaperData.primaryColors;'),
    (DATA, 'WallpaperColors primaryColors;'),
    (SVC, 'userId, true, true, "registerWallpaperColorsCallback", null);'),
    (SVC, 'userId, true, true, "unregisterWallpaperColorsCallback", null);'),
    (SVC, 'displayChangedListeners.register(cb);'),
    (SVC, 'displayChangedListeners.unregister(cb);'),
    (SVC, 'if (engine == null) return;'),
    (SVC, 'throw new SecurityException("calling user id does not match");'),
    # System-only methods.
    (SVC, 'throw new RuntimeException("getName() can only be called from the system process");'),
    (SVC, '"settingsRestored() can only be called from the system process");'),
    (FB + 'core/java/android/os/Binder.java', 'if (Parcel.getExceptionCode(e) == 0) {'),
    (FB + 'core/java/android/os/Binder.java', 'if ((flags & FLAG_ONEWAY) != 0) {'),
    (FB + 'core/java/android/os/Parcel.java', 'throw (RuntimeException) e;'),
    (FB + 'core/jni/android_util_Binder.cpp', 'return res != JNI_FALSE ? NO_ERROR : UNKNOWN_TRANSACTION;'),
    (FB + 'core/jni/android_util_Binder.cpp', 'if (err == UNKNOWN_TRANSACTION) {'),
    (AIDL, 'oneway void setInAmbientMode(boolean inAmbientMode, long animationDuration);'),
    (AIDL, 'oneway void notifyWakingUp(int x, int y, in Bundle extras);'),
    (AIDL, 'oneway void setWallpaperDimAmount(float dimAmount, int displayId, boolean temporary);'),
    (AIDL, '    void notifyGoingToSleep(int x, int y, in Bundle extras);'),
    (SVC, 'throw new SecurityException("Access denied: only system processes can call this");'),
    (SVC, 'android.Manifest.permission.STATUS_BAR_SERVICE) != PERMISSION_GRANTED) {'),
    (SVC, 'checkPermission(android.Manifest.permission.SET_WALLPAPER_DIM_AMOUNT);'),
    (SVC, 'return data.mWallpaperDimAmount;'),
]

# Protection levels (core AndroidManifest.xml) the permission answers rely on.
PROTECTION = {
    'SET_WALLPAPER': 'normal', 'SET_WALLPAPER_HINTS': 'normal',
    'READ_WALLPAPER_INTERNAL': 'signature|privileged', 'SET_WALLPAPER_COMPONENT': 'signature|privileged',
    'SET_WALLPAPER_DIM_AMOUNT': 'signature|privileged', 'STATUS_BAR_SERVICE': 'signature|recents',
    'MANAGE_EXTERNAL_STORAGE': 'signature|appop|preinstalled',
}

# name -> (AOSP file, regex) for the constants the fixtures and the harness use.
CONSTANTS = {
    'FLAG_SYSTEM': (CLIENT, r'public static final int FLAG_SYSTEM = ([0-9 <]+);'),
    'FLAG_LOCK': (CLIENT, r'public static final int FLAG_LOCK = ([0-9 <]+);'),
    'RETURN_DEFAULT': (CLIENT, r'static final long RETURN_DEFAULT_ON_SECURITY_EXCEPTION = (\d+)L;'),
    'THROW_ON_SE': (CLIENT, r'static final long THROW_ON_SECURITY_EXCEPTION = (\d+)L;'),
    'DEFAULT_DISPLAY': (FB + 'core/java/android/view/Display.java', r'public static final int DEFAULT_DISPLAY = (\d+);'),
    'O_MR1': (FB + 'core/java/android/os/Build.java', r'public static final int O_MR1 = (\d+);'),
    'TIRAMISU': (FB + 'core/java/android/os/Build.java', r'public static final int TIRAMISU = (\d+);'),
    'CUR_DEVELOPMENT': (FB + 'core/java/android/os/Build.java', r'public static final int CUR_DEVELOPMENT = (\d+);'),
}

# The parts of AOSP's WallpaperManager compiled as they are (start line; each runs to its closing brace).
CLIENT_PARTS = [
    '    private static class CachedWallpaper {\n',
    '    private static class Globals extends IWallpaperManagerCallback.Stub {\n',
    '    static void initGlobals(IWallpaperManager service, Looper looper) {\n',
    '    /*package*/ WallpaperManager(IWallpaperManager service, @UiContext Context context,\n',
    '    public Drawable getDrawable(@SetWallpaperFlags int which) {\n',
    '    public void addOnColorsChangedListener(@NonNull OnColorsChangedListener listener,\n'
    '            @NonNull Handler handler) {\n',
    '    public void addOnColorsChangedListener(@NonNull OnColorsChangedListener listener,\n'
    '            @NonNull Handler handler, int userId) {\n',
    '    public void removeOnColorsChangedListener(@NonNull OnColorsChangedListener callback) {\n',
    '    public void removeOnColorsChangedListener(@NonNull OnColorsChangedListener callback,\n'
    '            int userId) {\n',
    '    public @Nullable WallpaperColors getWallpaperColors(int which) {\n',
    '    public @Nullable WallpaperColors getWallpaperColors(int which, int userId) {\n',
    '    public WallpaperInfo getWallpaperInfo(@SetWallpaperFlags int which, int userId) {\n',
    '    public int getWallpaperIdForUser(@SetWallpaperFlags int which, int userId) {\n',
    '    public int getDesiredMinimumWidth() {\n',
    '    public int getDesiredMinimumHeight() {\n',
    '    public boolean isWallpaperSupported() {\n',
    '    public boolean isSetWallpaperAllowed() {\n',
    '    public boolean setWallpaperComponent(ComponentName name) {\n',
    '    public boolean setWallpaperComponent(ComponentName name, int userId) {\n',
    '    public boolean setWallpaperComponentWithFlags(@NonNull ComponentName name,\n'
    '            @SetWallpaperFlags int which) {\n',
    '    public boolean setWallpaperComponentWithFlags(@NonNull ComponentName name,\n'
    '            @SetWallpaperFlags int which, int userId) {\n',
    '    public boolean setWallpaperComponentWithDescription(@NonNull WallpaperDescription description,\n'
    '            @SetWallpaperFlags int which) {\n',
    '    public boolean setWallpaperComponentWithDescription(@NonNull WallpaperDescription description,\n'
    '            @SetWallpaperFlags int which, int userId) {\n',
    '    public static InputStream openDefaultWallpaper(Context context, @SetWallpaperFlags int which) {\n',
    '    public ColorManagementProxy getColorManagementProxy() {\n',
    '    private static void checkExactlyOneWallpaperFlagSet(@SetWallpaperFlags int which) {\n',
    '    public interface OnColorsChangedListener {\n',
    '    public interface LocalWallpaperColorConsumer {\n',
]

SLICE_HEAD = r'''package android.app;

import static android.Manifest.permission.READ_WALLPAPER_INTERNAL;
import static android.app.Flags.optimizeDefaultWallpaper;
import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.app.compat.CompatChanges;
import android.app.wallpaper.WallpaperDescription;
import android.content.ComponentName;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageDecoder;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.os.Build;
import android.os.Bundle;
import android.os.DeadSystemException;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.RemoteException;
import android.os.StrictMode;
import android.os.Trace;
import android.util.ArrayMap;
import android.util.ArraySet;
import android.util.Log;
import android.util.Pair;
import com.android.internal.R;
import libcore.io.IoUtils;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;

/** A slice of AOSP 17 WallpaperManager: the members below the fixture block are cut from the AOSP source. */
public class WallpaperManager {
    private static String TAG = "WallpaperManager";
    static final long RETURN_DEFAULT_ON_SECURITY_EXCEPTION = %(RETURN_DEFAULT)sL;
    static final long THROW_ON_SECURITY_EXCEPTION = %(THROW_ON_SE)sL;
    public static final int FLAG_SYSTEM = %(FLAG_SYSTEM)s;
    public static final int FLAG_LOCK = %(FLAG_LOCK)s;
    private static final Object sSync = new Object[0];
    private static Globals sGlobals;
    private final Context mContext;
    private final boolean mWcgEnabled;
    private final ColorManagementProxy mCmProxy;

    // ---- fixture block
    /** WallpaperManager.ColorManagementProxy (no wide-gamut handling here). */
    public static class ColorManagementProxy {
        public ColorManagementProxy(Context context) {}
        void doColorManagement(ImageDecoder decoder, ImageDecoder.ImageInfo info) {}
    }
    /** openRawDefaultWallpaper: framework-res default_wallpaper (pinned: defaultResId = R.drawable.default_wallpaper). */
    public static int rawDefaultOpens;
    public static InputStream openRawDefaultWallpaper(Context context, int which) {
        rawDefaultOpens++;
        return new ByteArrayInputStream("default_wallpaper".getBytes());
    }
    /** SystemServiceRegistry's fetcher: new WallpaperManager(service, ctx.getOuterContext(), handler). */
    public static WallpaperManager create(IWallpaperManager service, Context context) {
        return new WallpaperManager(service, context, null);
    }
    public static boolean hasGlobals() { return sGlobals != null; }
    // ---- end of fixture block

'''


def fixtures(c):
    return {
        'android.Manifest': '''class Manifest { public static final class permission {
            public static final String READ_WALLPAPER_INTERNAL = "android.permission.READ_WALLPAPER_INTERNAL",
                MANAGE_EXTERNAL_STORAGE = "android.permission.MANAGE_EXTERNAL_STORAGE",
                READ_EXTERNAL_STORAGE = "android.permission.READ_EXTERNAL_STORAGE",
                READ_MEDIA_IMAGES = "android.permission.READ_MEDIA_IMAGES",
                SET_WALLPAPER = "android.permission.SET_WALLPAPER",
                SET_WALLPAPER_HINTS = "android.permission.SET_WALLPAPER_HINTS",
                SET_WALLPAPER_COMPONENT = "android.permission.SET_WALLPAPER_COMPONENT",
                SET_WALLPAPER_DIM_AMOUNT = "android.permission.SET_WALLPAPER_DIM_AMOUNT",
                STATUS_BAR_SERVICE = "android.permission.STATUS_BAR_SERVICE";
        } }''',
        'android.app.ActivityThread': 'class ActivityThread { public static String packageName; '
                                     'public static String currentPackageName() { return packageName; } }',
        'android.app.Flags': 'class Flags { public static boolean optimize = true; '
                             'public static boolean optimizeDefaultWallpaper() { return optimize; } }',
        'android.app.WallpaperColors': 'class WallpaperColors { public WallpaperColors(Object p, Object s, Object t) {} }',
        'android.app.WallpaperInfo': 'class WallpaperInfo { public WallpaperInfo() {} }',
        'android.app.wallpaper.WallpaperDescription': '''class WallpaperDescription {
            public static class Builder {
                public Builder setComponent(android.content.ComponentName name) { return this; }
                public WallpaperDescription build() { return new WallpaperDescription(); } } }''',
        'android.app.wallpaper.WallpaperInstance': 'class WallpaperInstance {}',
        'android.app.compat.CompatChanges': '''class CompatChanges { public static java.util.Set<Long> enabled = new java.util.HashSet<>();
            public static boolean isChangeEnabled(long id) { return enabled.contains(id); } }''',
        'android.content.ComponentName': 'class ComponentName {}',
        'android.content.Context': '''class Context {
            public String opPackageName; public int userId, displayId; public java.util.Set<String> selfGranted = new java.util.HashSet<>();
            public android.content.pm.ApplicationInfo applicationInfo = new android.content.pm.ApplicationInfo();
            public android.content.res.Resources resources = new android.content.res.Resources();
            public String getOpPackageName() { return opPackageName; }
            public String getAttributionTag() { return null; }
            public int getUserId() { return userId; }
            public int getDisplayId() { return displayId; }
            public int checkSelfPermission(String p) { return selfGranted.contains(p) ? 0 : -1; }
            public android.content.pm.ApplicationInfo getApplicationInfo() { return applicationInfo; }
            public android.content.res.Resources getResources() { return resources; }
            public android.os.Looper getMainLooper() { return android.os.Looper.MAIN; } }''',
        'android.content.pm.ApplicationInfo': 'class ApplicationInfo { public int targetSdkVersion; }',
        'android.content.pm.PackageManager': 'class PackageManager { public static final int PERMISSION_GRANTED = 0, PERMISSION_DENIED = -1; }',
        'android.content.pm.PermissionInfo': '''class PermissionInfo { public static final int PROTECTION_NORMAL = 0,
            PROTECTION_DANGEROUS = 1, PROTECTION_SIGNATURE = 2, PROTECTION_MASK_BASE = 0xf; }''',
        'android.content.res.Configuration': 'class Configuration { public boolean isScreenWideColorGamut() { return false; } }',
        'android.content.res.Resources': '''class Resources { public java.util.Map<Integer, Boolean> bools = new java.util.HashMap<>();
            public Configuration getConfiguration() { return new Configuration(); }
            public boolean getBoolean(int id) { Boolean b = bools.get(id); if (b == null) throw new AssertionError("resource " + id); return b; } }''',
        'com.android.internal.R': '''final class R { public static final class bool {
            public static final int config_enableWcgMode = 0x01110001, config_optimizeDefaultWallpaper = 0x01110002; } }''',
        'android.graphics.Point': 'class Point {}',
        'android.graphics.Rect': '''class Rect { public int left, top, right, bottom;
            public Rect() {}
            public Rect(int l, int t, int r, int b) { left = l; top = t; right = r; bottom = b; }
            public int width() { return right - left; } public int height() { return bottom - top; }
            // AOSP Rect.toString (pinned)
            public String toString() { StringBuilder sb = new StringBuilder(32);
                sb.append("Rect("); sb.append(left); sb.append(", ");
                sb.append(top); sb.append(" - "); sb.append(right);
                sb.append(", "); sb.append(bottom); sb.append(")");
                return sb.toString(); } }''',
        'android.graphics.RectF': 'class RectF {}',
        'android.graphics.Bitmap': '''class Bitmap { public final String source; public Bitmap(String s) { source = s; }
            public boolean isRecycled() { return false; } }''',
        'android.graphics.BitmapFactory': '''class BitmapFactory {
            public static class Options { public boolean inJustDecodeBounds; public int outWidth, outHeight; }
            public static Bitmap decodeStream(java.io.InputStream is, Rect pad, Options o) {
                try { return new Bitmap(new String(is.readAllBytes())); } catch (java.io.IOException e) { return null; } }
            public static Bitmap decodeFileDescriptor(java.io.FileDescriptor fd, Rect pad, Options o) {
                throw new AssertionError("no wallpaper file exists"); } }''',
        'android.graphics.ImageDecoder': '''class ImageDecoder {
            public static class Source {} public static class ImageInfo {}
            public interface OnHeaderDecodedListener { void onHeaderDecoded(ImageDecoder d, ImageInfo i, Source s); }
            public static Source createSource(android.content.res.Resources r, java.io.InputStream is, int density) { return new Source(); }
            public static Bitmap decodeBitmap(Source s, OnHeaderDecodedListener l) throws java.io.IOException {
                throw new AssertionError("no wallpaper file exists"); }
            public void setMutableRequired(boolean b) {} }''',
        'android.graphics.drawable.Drawable': 'class Drawable { public boolean dither = true; public void setDither(boolean d) { dither = d; } }',
        'android.graphics.drawable.BitmapDrawable': '''class BitmapDrawable extends Drawable { public final android.graphics.Bitmap bitmap;
            public BitmapDrawable(android.content.res.Resources r, android.graphics.Bitmap b) { bitmap = b; } }''',
        'android.hardware.display.DisplayManagerGlobal': '''class DisplayManagerGlobal {
            public static java.util.Map<Integer, android.view.Display> displays = new java.util.HashMap<>();
            private static final DisplayManagerGlobal INSTANCE = new DisplayManagerGlobal();
            public static DisplayManagerGlobal getInstance() { return INSTANCE; }
            public android.view.Display getRealDisplay(int id) { return displays.get(id); } }''',
        'android.view.Display': '''class Display { public static final int DEFAULT_DISPLAY = %(DEFAULT_DISPLAY)s;
            final int w, h; public Display(int w, int h) { this.w = w; this.h = h; }
            // AOSP Display.getMaximumSizeDimension (pinned)
            public int getMaximumSizeDimension() { return Math.max(w, h); } }''' % c,
        'android.os.IBinder': 'interface IBinder {}',
        'android.os.IInterface': 'interface IInterface { IBinder asBinder(); }',
        'android.os.Binder': '''class Binder implements IBinder {
            // The app thread may be serving another app's incoming call: Binder's calling uid is not the caller here.
            public static int callingUid = 20010099;
            public static int getCallingUid() { return callingUid; } }''',
        'android.os.Build': '''class Build { public static class VERSION_CODES { public static final int O_MR1 = %(O_MR1)s,
            TIRAMISU = %(TIRAMISU)s, CUR_DEVELOPMENT = %(CUR_DEVELOPMENT)s; } }''' % c,
        'android.os.Bundle': '''class Bundle { public final java.util.Map<String, Object> map = new java.util.HashMap<>();
            public void putInt(String k, int v) { map.put(k, v); } }''',
        'android.os.DeadSystemException': 'class DeadSystemException extends Exception {}',
        'android.os.Handler': '''class Handler { public static int posts;
            public Handler(Looper l) {}
            public boolean post(Runnable r) { posts++; r.run(); return true; } }''',
        'android.os.Looper': 'class Looper { public static final Looper MAIN = new Looper(); }',
        'android.os.ParcelFileDescriptor': '''class ParcelFileDescriptor implements java.io.Closeable {
            public ParcelFileDescriptor(ParcelFileDescriptor wrapped) {}
            public java.io.FileDescriptor getFileDescriptor() { return null; }
            public void close() throws java.io.IOException {}
            public static class AutoCloseInputStream extends java.io.InputStream {
                public AutoCloseInputStream(ParcelFileDescriptor p) {}
                public int read() { return -1; } } }''',
        'android.os.Process': '''class Process { public static final int ROOT_UID = 0, SYSTEM_UID = 1000;
            public static int myUid() { return 20010000; } public static int myPid() { return 4321; } }''',
        'android.os.RemoteCallbackList': '''class RemoteCallbackList<E extends IInterface> {
            public static final java.util.List<RemoteCallbackList<?>> all = new java.util.ArrayList<>();
            public static int broadcasts;
            private final java.util.Map<IBinder, E> callbacks = new java.util.LinkedHashMap<>();
            public RemoteCallbackList() { all.add(this); }
            public boolean register(E cb) { callbacks.put(cb.asBinder(), cb); return true; }
            public boolean unregister(E cb) { return callbacks.remove(cb.asBinder()) != null; }
            public int getRegisteredCallbackCount() { return callbacks.size(); }
            public int beginBroadcast() { broadcasts++; return callbacks.size(); }
            public boolean has(Object cb) { return callbacks.containsValue(cb); }
            public static int total() { int n = 0; for (RemoteCallbackList<?> l : all) n += l.callbacks.size(); return n; } }''',
        'android.os.RemoteException': '''class RemoteException extends Exception {
            public RuntimeException rethrowFromSystemServer() { return new RuntimeException(this); } }''',
        'android.os.StrictMode': 'class StrictMode { public static void assertUiContext(android.content.Context c, String op) {} }',
        'android.os.Trace': 'class Trace { public static void beginSection(String s) {} public static void endSection() {} }',
        'android.os.UserHandle': '''class UserHandle { public static int myUserId() { return 200; }
            public static int getUserId(int uid) { return uid / 100000; } }''',
        'android.util.ArrayMap': 'class ArrayMap<K, V> extends java.util.LinkedHashMap<K, V> {}',
        'android.util.ArraySet': 'class ArraySet<E> extends java.util.LinkedHashSet<E> {}',
        'android.util.Log': '''class Log { public static int w(String t, String m) { return 0; }
            public static int w(String t, String m, Throwable e) { return 0; }
            public static int e(String t, String m, Throwable e) { return 0; } }''',
        'android.util.Pair': '''class Pair<F, S> { public final F first; public final S second;
            public Pair(F f, S s) { first = f; second = s; } }''',
        'libcore.io.IoUtils': 'class IoUtils { public static void closeQuietly(AutoCloseable c) { try { c.close(); } catch (Exception e) {} } }',
        'adapter.appops.AppOpsManagerAdapter': '''class AppOpsManagerAdapter { public static java.util.Set<String> granted = new java.util.HashSet<>();
            public static int verifyOhPermission(int uid, String pkg, String permission) {
                if (uid != 20010000) throw new AssertionError("verified for uid " + uid);
                return granted.contains(permission) ? 0 : -1; } }''',
        'adapter.packagemanager.AndroidPackageResolver': '''class AndroidPackageResolver { public static java.util.Map<String, Integer> levels = new java.util.HashMap<>();
            public static java.util.Map<String, java.util.List<String>> requested = new java.util.HashMap<>();
            public static int targetSdk = 37;
            public static java.util.Map<String, Integer> frameworkPermissionLevels() { return levels; }
            // The package's parsed <uses-permission> names (implicit split permissions included), null when unparsed.
            public static java.util.List<String> requestedPermissions(String pkg) { return requested.get(pkg); }
            public static android.content.pm.ApplicationInfo getApplicationInfo(String pkg, int flags) {
                if (!requested.containsKey(pkg)) return null;
                android.content.pm.ApplicationInfo info = new android.content.pm.ApplicationInfo();
                info.targetSdkVersion = targetSdk;
                return info; } }''',
        'adapter.packagemanager.PackageManagerAdapter': '''class PackageManagerAdapter { public static java.util.Set<String> requested = new java.util.HashSet<>();
            public static java.util.Map<String, Integer> uids = new java.util.HashMap<>();
            public static PackageManagerAdapter getInstance() { return new PackageManagerAdapter(); }
            // OHBundleMgrClient::checkPermission answers granted for any installed bundle: never a source of truth.
            public int checkPermission(String perm, String pkg, int user) { return 0; }
            public int getPackageUid(String pkg, long flags, int user) {
                if (user != 200) throw new AssertionError("uid query for user " + user);
                Integer u = uids.get(pkg); return u == null ? -1 : u; } }''',
        'adapter.core.AdapterLog': with_routed('''class AdapterLog { public static String last;
            public static final java.util.List<String> lines = new java.util.ArrayList<>();
            public static void partial(String tag, String msg) { last = "PARTIAL " + msg; lines.add(last); }
            public static void deferred(String tag, String msg) { last = "DEFERRED " + msg; lines.add(last); }
            public static void i(String tag, String msg) {}
            public static void e(String tag, String msg) { lines.add("E " + msg); } }'''),
        'adapter.core.OHEnvironment': '''class OHEnvironment { static final ThreadLocal<Boolean> sSystemContextBootstrap = new ThreadLocal<>();
            public static int ensured;
            /** A JVM error getAdapterBinder swallowed (it catches Throwable): a fault of the run, never a kill. */
            public static Throwable swallowedError;
            static void ensureSystemContext() { ensured++; }
            static void logCauseChain(String tag, String what, Throwable t) {
                for (Throwable c = t; c != null; c = c.getCause()) {
                    if (c instanceof Error && !(c instanceof AssertionError) && swallowedError == null) swallowedError = c;
                } } }''',
    }


HARNESS = r'''
import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.core.OHEnvironment;
import adapter.core.OHServiceManagerSlice;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;
import adapter.wallpaper.WallpaperManagerAdapter;
import android.app.ActivityThread;
import android.app.IWallpaperManager;
import android.app.IWallpaperManagerCallback;
import android.app.WallpaperColors;
import android.app.WallpaperManager;
import android.app.compat.CompatChanges;
import android.content.Context;
import android.graphics.Rect;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.hardware.display.DisplayManagerGlobal;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.RemoteCallbackList;
import android.view.Display;

public class Main {
    static int passed;
    static final String OWN = "com.ticktick.task";
    static final int USER = 200, PID = 4321, FLAG_SYSTEM = WallpaperManager.FLAG_SYSTEM, FLAG_LOCK = WallpaperManager.FLAG_LOCK;
    static final String RES = "android.permission.READ_EXTERNAL_STORAGE", RMI = "android.permission.READ_MEDIA_IMAGES",
            MES = "android.permission.MANAGE_EXTERNAL_STORAGE", RWI = "android.permission.READ_WALLPAPER_INTERNAL",
            SW = "android.permission.SET_WALLPAPER", SWH = "android.permission.SET_WALLPAPER_HINTS",
            IAUF = "android.permission.INTERACT_ACROSS_USERS_FULL", RMA = "android.permission.READ_MEDIA_AUDIO";
    static int colorEvents;

    static void check(boolean good, String name) {
        if (!good) throw new AssertionError(name);
        passed++;
    }

    static RuntimeException thrown(Runnable call) {
        try {
            call.run();
        } catch (RuntimeException e) {
            return e;
        }
        return null;
    }

    static void rejects(Class<? extends RuntimeException> type, String message, Runnable call) {
        RuntimeException e = thrown(call);
        check(e != null && e.getClass() == type && (message == null || message.equals(e.getMessage())),
                "expected " + type.getSimpleName() + " <" + message + ">, got " + e);
    }

    static void ok(String name, Runnable call) {
        RuntimeException e = thrown(call);
        check(e == null, name + ": unexpected " + e);
    }

    static String denied(String permission) {
        return "Access denied to process: " + PID + ", must have permission " + permission;
    }

    static String crossUser(String name, int user) {
        return "Permission Denial: " + name + " asks to run as user " + user
                + " but is calling from uid u200a0; this requires " + IAUF;
    }

    /**
     * Signature permissions production PermissionMapper leaves unmapped (so never granted): a scenario that needs a
     * holder gives them a test row in the real mapper's table.
     */
    static final java.util.Map<String, String> TEST_ROWS = java.util.Map.of(
            RWI, "ohos.permission.TEST_READ_WALLPAPER_INTERNAL", IAUF, "ohos.permission.TEST_INTERACT_ACROSS_USERS_FULL");

    @SuppressWarnings("unchecked")
    static void testRow(String permission, String oh) {
        try {
            java.lang.reflect.Field f = PermissionMapper.class.getDeclaredField("sAndroidToOH");
            f.setAccessible(true);
            java.util.Map<String, String> rows = (java.util.Map<String, String>) f.get(null);
            if (oh == null) rows.remove(permission); else rows.put(permission, oh);
        } catch (ReflectiveOperationException e) {
            throw new Error("harness: PermissionMapper test row", e);
        }
    }

    /** The app's manifest requests the permission (or not). */
    static void request(String permission, boolean requested) {
        java.util.List<String> list = AndroidPackageResolver.requested.computeIfAbsent(OWN, k -> new java.util.ArrayList<>());
        list.remove(permission);
        if (requested) list.add(permission);
    }

    /** The OH grants behind the permission (every one the real PermissionMapper maps it to). */
    static void ohGrant(String permission, boolean granted) {
        if (TEST_ROWS.containsKey(permission)) testRow(permission, TEST_ROWS.get(permission));
        for (String oh : PermissionMapper.mapToOHAll(permission)) {
            if (granted) AppOpsManagerAdapter.granted.add(oh); else AppOpsManagerAdapter.granted.remove(oh);
        }
    }

    /** Held (requested and OH-granted) or not held (neither). */
    static void grant(String permission, boolean held) {
        request(permission, held);
        ohGrant(permission, held);
    }

    /** A framework normal permission, requested or not in the app's parsed manifest. */
    static void normal(String permission, boolean requested) {
        AndroidPackageResolver.levels.put(permission, 0);
        request(permission, requested);
    }

    static void noReadPermissions() {
        grant(RWI, false); grant(MES, false); grant(RES, false); grant(RMI, false); grant(RMA, false);
    }

    /**
     * The harness's summary.  "passed=N failed=0" (exit 0); "passed=N failed=1 CHECK <error>" for a failed check and
     * "passed=N failed=1 UNEXPECTED <exception>" for an exception of the code under test (exit 1); any other
     * Throwable, also a JVM error the routing code swallowed, is "passed=N failed=0 ERROR <error>" (exit 2).
     */
    public static void main(String[] ignored) {
        Throwable failure = null;
        try {
            checks();
        } catch (Throwable t) {
            failure = t;
        }
        Throwable fault = OHEnvironment.swallowedError;
        if (fault == null && failure instanceof Error && !(failure instanceof AssertionError)) fault = failure;
        if (fault != null) {
            System.out.println("passed=" + passed + " failed=0 ERROR " + fault);
            System.exit(2);
        }
        if (failure instanceof AssertionError) {
            System.out.println("passed=" + passed + " failed=1 CHECK " + failure);
            System.exit(1);
        }
        if (failure != null) {
            System.out.println("passed=" + passed + " failed=1 UNEXPECTED " + failure);
            System.exit(1);
        }
        System.out.println("passed=" + passed + " failed=0");
    }

    static void checks() {
        ActivityThread.packageName = OWN;
        DisplayManagerGlobal.displays.put(Display.DEFAULT_DISPLAY, new Display(1080, 2400));
        DisplayManagerGlobal.displays.put(1, new Display(1920, 1080));
        Context ctx = new Context();
        ctx.opPackageName = OWN;
        ctx.userId = USER;
        ctx.displayId = Display.DEFAULT_DISPLAY;
        ctx.applicationInfo.targetSdkVersion = 37;
        ctx.resources.bools.put(com.android.internal.R.bool.config_enableWcgMode, false);
        // AOSP config.xml (pinned): config_optimizeDefaultWallpaper is false.
        ctx.resources.bools.put(com.android.internal.R.bool.config_optimizeDefaultWallpaper, false);
        // Targets U and later: both compat changes enabled (the apps target 36 and 37).
        CompatChanges.enabled.add(239784307L);
        CompatChanges.enabled.add(237508058L);
        PackageManagerAdapter.uids.put("com.other", 20010042);
        PackageManagerAdapter.uids.put("com.shared", 20010000);
        noReadPermissions();
        normal(SW, false);
        normal(SWH, false);
        grant(IAUF, false);

        // Before the route: the fetcher handed WallpaperManager a null service and sGlobals stayed null.
        WallpaperManager unrouted = WallpaperManager.create(null, ctx);
        check(!WallpaperManager.hasGlobals(), "null service: no Globals");
        WallpaperManager.OnColorsChangedListener counting = (colors, which) -> colorEvents++;
        rejects(NullPointerException.class, null, () -> unrouted.addOnColorsChangedListener(counting, new Handler(Looper.MAIN)));

        // The route: ServiceManager.getService("wallpaper") reaches OHServiceManager.lookupAdapter, and the fetcher
        // wraps the Binder with IWallpaperManager.Stub.asInterface (local: the adapter itself).
        check(OHServiceManagerSlice.lookup("wallpaper_none") == null, "an unrouted name answers null");
        android.os.IBinder binder = OHServiceManagerSlice.lookup("wallpaper");
        IWallpaperManager service = IWallpaperManager.Stub.asInterface(binder);
        check(service != null && service == WallpaperManagerAdapter.getInstance(), "routed to WallpaperManagerAdapter: " + binder);
        check(IWallpaperManager.Stub.asInterface(OHServiceManagerSlice.lookup("wallpaper")) == service, "Binder singleton");
        check(OHEnvironment.ensured == 2, "getAdapterBinder ensured the system context");
        check("PARTIAL Factory static wallpaper without an Android wallpaper engine: colors unknown, setting the wallpaper not allowed, fixed wallpaper id".equals(AdapterLog.lines.get(0)),
                "PARTIAL logged once at creation: " + AdapterLog.lines);
        WallpaperManager wm = WallpaperManager.create(service, ctx);
        check(WallpaperManager.hasGlobals(), "Globals created over the adapter");

        // Niagara (theming singleton) and TickTick (CommonActivity.onCreate): addOnColorsChangedListener(l, handler).
        WallpaperManager.OnColorsChangedListener second = (colors, which) -> colorEvents++;
        ok("addOnColorsChangedListener", () -> wm.addOnColorsChangedListener(counting, new Handler(Looper.MAIN)));
        ok("second listener", () -> wm.addOnColorsChangedListener(second, new Handler(Looper.MAIN)));
        check(RemoteCallbackList.total() == 1, "Globals registers itself once: " + RemoteCallbackList.total());
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "wallpaper.registerWallpaperColorsCallback[DEFAULT] result=list(1) branch=PROCESS_LOCAL")),
                "register line: " + AdapterLog.routedLines);

        // TickTick: getWallpaperColors(FLAG_SYSTEM) in Application.onCreate; colors are unknown (null).
        check(wm.getWallpaperColors(FLAG_SYSTEM) == null, "system colors unknown");
        check(wm.getWallpaperColors(FLAG_LOCK) == null, "lock colors: the system wallpaper's, unknown");
        rejects(IllegalArgumentException.class, "Must specify exactly one kind of wallpaper", () -> wm.getWallpaperColors(3));
        rejects(IllegalArgumentException.class, "which should be either FLAG_LOCK or FLAG_SYSTEM",
                () -> { try { service.getWallpaperColors(0, USER, 0); } catch (android.os.RemoteException e) { throw new AssertionError(e); } });
        check(AdapterLog.routedLines.equals(java.util.List.of(
                "wallpaper.registerWallpaperColorsCallback[DEFAULT] result=list(1) branch=PROCESS_LOCAL",
                "wallpaper.getWallpaperColors[DEFAULT] result=null branch=SYSTEM")), "colors line: " + AdapterLog.routedLines);
        call(() -> rejectsSecurity(crossUser("getWallpaperColors", 100), () -> c(() -> service.getWallpaperColors(FLAG_SYSTEM, 100, 0))));
        // Nothing fires the callbacks.
        check(colorEvents == 0 && Handler.posts == 0 && RemoteCallbackList.broadcasts == 0, "color callbacks never fired");

        // allowAll: USER_ALL needs INTERACT_ACROSS_USERS_FULL, and then is accepted as is (not a special-user error).
        IWallpaperManagerCallback cb = new IWallpaperManagerCallback.Stub() {
            public void onWallpaperChanged() { colorEvents++; }
            public void onWallpaperColorsChanged(WallpaperColors colors, int which, int userId) { colorEvents++; }
        };
        rejectsSecurity(crossUser("registerWallpaperColorsCallback", -1), () -> v(() -> service.registerWallpaperColorsCallback(cb, -1, 0)));
        rejectsSecurity(crossUser("registerWallpaperColorsCallback", 100), () -> v(() -> service.registerWallpaperColorsCallback(cb, 100, 0)));
        check(RemoteCallbackList.total() == 1, "refused registrations are not kept");
        grant(IAUF, true);
        ok("USER_ALL with the permission", () -> v(() -> service.registerWallpaperColorsCallback(cb, -1, 0)));
        check(RemoteCallbackList.total() == 2, "USER_ALL registration kept");
        ok("USER_ALL unregister", () -> v(() -> service.unregisterWallpaperColorsCallback(cb, -1, 0)));
        rejects(IllegalArgumentException.class, "Call does not support special user #-1",
                () -> c(() -> service.getWallpaperColors(FLAG_SYSTEM, -1, 0)));
        check(c(() -> service.getWallpaperColors(FLAG_SYSTEM, 100, 0)) == null, "another user: no wallpaper data");
        check(c(() -> service.getWallpaperIdForUser(FLAG_SYSTEM, 100)) == -1, "another user: no wallpaper id");
        grant(IAUF, false);
        check(RemoteCallbackList.total() == 1, "unregistered");

        // removeOnColorsChangedListener: the last listener unregisters Globals.
        wm.removeOnColorsChangedListener(counting);
        check(RemoteCallbackList.total() == 1, "a listener remains: still registered");
        wm.removeOnColorsChangedListener(second);
        check(RemoteCallbackList.total() == 0, "last listener: Globals unregistered");
        rejectsSecurity(crossUser("unregisterWallpaperColorsCallback", 100), () -> v(() -> service.unregisterWallpaperColorsCallback(cb, 100, 0)));
        check(colorEvents == 0 && RemoteCallbackList.broadcasts == 0, "still never fired");

        // Reading the wallpaper: the permission gate, then null (no wallpaper file) and the client's default image.
        String resDenied = "Permission " + RES + " denied for package " + OWN;
        check(PermissionMapper.mapToOHAll(RES).length == 2, "the real mapper needs two OH grants for READ_EXTERNAL_STORAGE");
        rejectsSecurity(resDenied, () -> wm.getDrawable(FLAG_SYSTEM));
        rejectsSecurity("Permission " + RES + " denied for package com.other",
                () -> c(() -> service.getWallpaperWithFeature("com.other", null, null, FLAG_SYSTEM, null, USER, true)));
        // Target 37: READ_EXTERNAL_STORAGE is never granted at target T or later, even requested with its OH grants.
        grant(RES, true);
        grant(RMI, true);
        rejectsSecurity(resDenied, () -> wm.getDrawable(FLAG_SYSTEM));
        noReadPermissions();
        // Only READ_MEDIA_IMAGES and READ_MEDIA_AUDIO requested, both OH grants held: still no READ_EXTERNAL_STORAGE.
        grant(RMI, true);
        grant(RMA, true);
        rejectsSecurity(resDenied, () -> wm.getDrawable(FLAG_SYSTEM));
        noReadPermissions();
        // Target 32 (a legacy storage reader).
        AndroidPackageResolver.targetSdk = 32;
        // OH-granted but not requested: denied with AOSP's text.
        ohGrant(RES, true);
        request(RMI, true);
        rejectsSecurity(resDenied, () -> wm.getDrawable(FLAG_SYSTEM));
        // Requested, but only the first of its two OH grants: denied.
        noReadPermissions();
        request(RES, true);
        request(RMI, true);
        AppOpsManagerAdapter.granted.add(PermissionMapper.mapToOHAll(RES)[0]);
        rejectsSecurity(resDenied, () -> wm.getDrawable(FLAG_SYSTEM));
        // Held, with a manifest list lacking READ_MEDIA_IMAGES (the parser would add it as a split permission): the
        // media op step.
        grant(RES, true);
        request(RMI, false);
        rejectsSecurity("Op READ_MEDIA_IMAGES ignore for package " + OWN, () -> wm.getDrawable(FLAG_SYSTEM));
        request(RMI, true);
        checkDefault(wm.getDrawable(FLAG_SYSTEM), "target 32: READ_EXTERNAL_STORAGE + READ_MEDIA_IMAGES");
        // With every storage grant held, a package that is not the caller's fails the noted op: an installed one is
        // MODE_ERRORED ("deny"), a missing or null one MODE_IGNORED ("ignore"); nothing is filled or registered.
        IWallpaperManagerCallback foreignCb = new IWallpaperManagerCallback.Stub() {
            public void onWallpaperChanged() { colorEvents++; }
            public void onWallpaperColorsChanged(WallpaperColors colors, int which, int userId) { colorEvents++; }
        };
        int registeredBefore = RemoteCallbackList.total();
        Bundle foreignParams = new Bundle();
        rejectsSecurity("Op READ_EXTERNAL_STORAGE deny for package com.other",
                () -> c(() -> service.getWallpaperWithFeature("com.other", null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        rejectsSecurity("Op READ_EXTERNAL_STORAGE ignore for package com.missing",
                () -> c(() -> service.getWallpaperWithFeature("com.missing", null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        rejectsSecurity("Op READ_EXTERNAL_STORAGE ignore for package null",
                () -> c(() -> service.getWallpaperWithFeature(null, null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        check(foreignParams.map.isEmpty() && RemoteCallbackList.total() == registeredBefore,
                "a refused read fills no outParams and registers no callback: " + foreignParams.map);
        check(c(() -> service.getWallpaperWithFeature("com.shared", null, null, FLAG_SYSTEM, null, USER, true)) == null,
                "a package of the caller's uid reads");
        // All-files access is MANAGE_EXTERNAL_STORAGE's op, noted with the package: only the caller's own package
        // carries it.  A foreign package falls through to the READ_EXTERNAL_STORAGE steps and gets their texts.
        grant(MES, true);
        rejectsSecurity("Op READ_EXTERNAL_STORAGE deny for package com.other",
                () -> c(() -> service.getWallpaperWithFeature("com.other", null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        rejectsSecurity("Op READ_EXTERNAL_STORAGE ignore for package com.missing",
                () -> c(() -> service.getWallpaperWithFeature("com.missing", null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        grant(RES, false);
        rejectsSecurity("Permission " + RES + " denied for package com.other",
                () -> c(() -> service.getWallpaperWithFeature("com.other", null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        rejectsSecurity("Permission " + RES + " denied for package com.missing",
                () -> c(() -> service.getWallpaperWithFeature("com.missing", null, foreignCb, FLAG_SYSTEM, foreignParams, USER, true)));
        check(foreignParams.map.isEmpty() && RemoteCallbackList.total() == registeredBefore,
                "MANAGE_EXTERNAL_STORAGE with a foreign package: no outParams, no callback");
        check(c(() -> service.getWallpaperWithFeature(OWN, null, null, FLAG_SYSTEM, null, USER, true)) == null,
                "MANAGE_EXTERNAL_STORAGE with the caller's package reads");
        check(c(() -> service.getWallpaperWithFeature("com.shared", null, null, FLAG_SYSTEM, null, USER, true)) == null,
                "MANAGE_EXTERNAL_STORAGE with a package of the caller's uid reads");
        grant(MES, false);
        // READ_WALLPAPER_INTERNAL is a permission check without the package: a foreign package reads.
        grant(RWI, true);
        check(c(() -> service.getWallpaperWithFeature("com.other", null, null, FLAG_SYSTEM, null, USER, true)) == null,
                "READ_WALLPAPER_INTERNAL: no package check");
        grant(RWI, false);
        AndroidPackageResolver.targetSdk = 37;
        rejectsSecurity(resDenied, () -> wm.getDrawable(FLAG_SYSTEM));
        noReadPermissions();
        grant(MES, true);
        checkDefault(wm.getDrawable(FLAG_SYSTEM), "MANAGE_EXTERNAL_STORAGE");
        noReadPermissions();
        grant(RWI, true);
        checkDefault(wm.getDrawable(FLAG_SYSTEM), "READ_WALLPAPER_INTERNAL");
        check(wm.getDrawable(FLAG_LOCK) == null, "lock: no lock wallpaper, not static on lock, no default");
        check(WallpaperManager.rawDefaultOpens == 1, "default_wallpaper opened once (Globals keeps it): " + WallpaperManager.rawDefaultOpens);
        Bundle params = new Bundle();
        check(c(() -> service.getWallpaperWithFeature(OWN, null, cb, FLAG_SYSTEM, params, USER, true)) == null, "no wallpaper file");
        check(params.map.equals(java.util.Map.of("width", 2400, "height", 2400)), "outParams: the default display data " + params.map);
        Bundle lockParams = new Bundle();
        check(c(() -> service.getWallpaperWithFeature(OWN, null, cb, FLAG_LOCK, lockParams, USER, true)) == null, "no lock wallpaper");
        check(lockParams.map.isEmpty(), "no lock wallpaper data: outParams untouched " + lockParams.map);
        check(c(() -> service.getWallpaper(OWN, null, FLAG_SYSTEM, null, USER)) == null, "getWallpaper: no file");
        rejects(IllegalArgumentException.class, "Must specify exactly one kind of wallpaper to read",
                () -> c(() -> service.getWallpaperWithFeature(OWN, null, null, 3, null, USER, true)));
        rejectsSecurity(crossUser("getWallpaper", 100),
                () -> c(() -> service.getWallpaperWithFeature(OWN, null, null, FLAG_SYSTEM, null, 100, true)));
        // Globals (from getDrawable) and cb are the wallpaper-change callbacks; nothing calls them.
        check(RemoteCallbackList.total() == 2, "wallpaper-change callbacks kept: " + RemoteCallbackList.total());
        check(colorEvents == 0 && RemoteCallbackList.broadcasts == 0, "wallpaper-change callbacks never fired");

        // READ_WALLPAPER_INTERNAL holders: crops of the default wallpaper and AOSP's deferred paths.
        check(c(() -> service.getBitmapCrops(java.util.List.of(), FLAG_SYSTEM, false, USER)) == null, "default wallpaper: null crops");
        Bundle crops = c(() -> service.getCurrentBitmapCrops(FLAG_SYSTEM, USER));
        check(crops != null && crops.map.isEmpty(), "default wallpaper: no crop hints");
        check(c(() -> service.getCurrentBitmapCrops(FLAG_LOCK, USER)) == null, "no lock wallpaper: null");
        check(c(() -> service.getCroppedDefaultWallpaper(null, FLAG_SYSTEM, 0)) == null, "null package: null");
        AdapterLog.last = null;
        rejectsSecurity("getCroppedDefaultWallpaper requires the Android wallpaper service",
                () -> c(() -> service.getCroppedDefaultWallpaper(OWN, FLAG_SYSTEM, 0)));
        check("DEFERRED getCroppedDefaultWallpaper requires the Android wallpaper service".equals(AdapterLog.last), "deferred WARN");
        rejectsSecurity("getWallpaperInstance requires the Android wallpaper service",
                () -> c(() -> service.getWallpaperInstance(FLAG_SYSTEM, USER)));
        check(c(() -> service.getWallpaperInstance(FLAG_LOCK, USER)) == null, "no lock wallpaper instance");
        noReadPermissions();
        // Pseudo (unmapped) OH names are never granted, even requested and with the verifier answering granted.
        testRow(RWI, null);
        request(RWI, true);
        check(PermissionMapper.isPseudo(PermissionMapper.mapToOHAll(RWI)[0]), "production leaves READ_WALLPAPER_INTERNAL unmapped");
        AppOpsManagerAdapter.granted.add("ohos.permission.android.READ_WALLPAPER_INTERNAL");
        rejectsSecurity("Permission " + RES + " denied for package " + OWN, () -> wm.getDrawable(FLAG_SYSTEM));

        // Ordinary-app denials with AOSP's texts.
        rejectsSecurity(denied(RWI), () -> c(() -> service.getCroppedDefaultWallpaper(OWN, FLAG_SYSTEM, 0)));
        rejectsSecurity(denied(RWI), () -> c(() -> service.getBitmapCrops(java.util.List.of(), FLAG_SYSTEM, false, USER)));
        rejectsSecurity(denied(RWI), () -> c(() -> service.getCurrentBitmapCrops(FLAG_SYSTEM, USER)));
        rejectsSecurity(crossUser("getBitmapCrop", 100), () -> c(() -> service.getCurrentBitmapCrops(FLAG_SYSTEM, 100)));
        check(c(() -> service.getWallpaperInstance(FLAG_SYSTEM, USER)) == null, "getWallpaperInstance without the permission: null");
        rejectsSecurity(denied("android.permission.SET_WALLPAPER_COMPONENT"), () -> c(() -> { service.setWallpaperComponent(null); return null; }));
        rejectsSecurity(denied("android.permission.SET_WALLPAPER_DIM_AMOUNT"), () -> c(() -> service.getWallpaperDimAmount()));
        rejectsSecurity("Access denied: only system processes can call this", () -> c(() -> { service.notifyGoingToSleep(0, 0, new Bundle()); return null; }));
        // oneway methods: the service's exceptions never reach the caller.
        ok("notifyWakingUp", () -> c(() -> { service.notifyWakingUp(0, 0, new Bundle()); return null; }));
        ok("setWallpaperDimAmount", () -> c(() -> { service.setWallpaperDimAmount(0.5f, 0, false); return null; }));
        ok("setInAmbientMode", () -> c(() -> { service.setInAmbientMode(true, 0L); return null; }));
        // A plain RuntimeException is not parceled: the app reads an empty reply.
        check(c(() -> service.getName()) == null, "getName: empty reply");
        ok("settingsRestored", () -> c(() -> { service.settingsRestored(); return null; }));
        AdapterLog.last = null;
        rejects(UnsupportedOperationException.class, "getFutureBitmapCrops: wallpaper crop preview not modelled",
                () -> c(() -> service.getFutureBitmapCrops(null, java.util.List.of(), new int[0], java.util.List.of())));
        rejects(UnsupportedOperationException.class, "getBitmapCrop: wallpaper crop preview not modelled",
                () -> c(() -> service.getBitmapCrop(null, new int[0], java.util.List.of())));
        check("PARTIAL getBitmapCrop: wallpaper crop preview not modelled".equals(AdapterLog.last), "[PARTIAL] logged");

        // Setting the wallpaper: AOSP's checks, then the not-allowed return.
        rejectsSecurity(denied(SW), () -> c(() -> service.setWallpaper("res:x", OWN, null, false, new Bundle(), FLAG_SYSTEM, null, USER)));
        rejectsSecurity(denied(SW), () -> c(() -> { service.clearWallpaper(OWN, FLAG_SYSTEM, USER); return null; }));
        normal(SW, true);
        rejectsSecurity(crossUser("changing wallpaper", 100),
                () -> c(() -> service.setWallpaper("res:x", OWN, null, false, new Bundle(), FLAG_SYSTEM, null, 100)));
        rejects(IllegalArgumentException.class, "Must specify a valid wallpaper category to set",
                () -> c(() -> service.setWallpaper("res:x", OWN, null, false, new Bundle(), 0, null, USER)));
        Bundle extras = new Bundle();
        check(c(() -> service.setWallpaper("res:x", OWN, null, false, extras, FLAG_SYSTEM | FLAG_LOCK, null, USER)) == null,
                "setWallpaper: not allowed, no file to write");
        check(extras.map.isEmpty(), "no new wallpaper id");
        String foreign = "Invalid package or package does not belong to uid:20010000";
        rejects(IllegalArgumentException.class, foreign,
                () -> c(() -> service.setWallpaper("res:x", "com.other", null, false, new Bundle(), FLAG_SYSTEM, null, USER)));
        ok("clearWallpaper", () -> c(() -> { service.clearWallpaper(OWN, FLAG_SYSTEM, USER); return null; }));
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> { service.clearWallpaper("com.other", FLAG_SYSTEM, USER); return null; }));
        // Component set: every client path ends in setWallpaperComponentChecked, which answers an ordinary caller
        // with SET_WALLPAPER_COMPONENT's denial (never a silent return the client would report as success).
        android.content.ComponentName live = new android.content.ComponentName();
        String swc = denied("android.permission.SET_WALLPAPER_COMPONENT");
        rejectsSecurity(swc, () -> wm.setWallpaperComponent(live));
        rejectsSecurity(swc, () -> wm.setWallpaperComponentWithFlags(live, FLAG_SYSTEM));
        rejectsSecurity(swc, () -> wm.setWallpaperComponentWithDescription(
                new android.app.wallpaper.WallpaperDescription.Builder().setComponent(live).build(), FLAG_LOCK));
        rejectsSecurity(crossUser("changing live wallpaper", 100), () -> wm.setWallpaperComponentWithDescription(
                new android.app.wallpaper.WallpaperDescription.Builder().build(), FLAG_SYSTEM, 100));
        rejectsSecurity(swc, () -> c(() -> { service.setWallpaperComponentChecked(null, OWN, FLAG_SYSTEM, USER); return null; }));
        rejects(IllegalArgumentException.class, foreign,
                () -> c(() -> { service.setWallpaperComponentChecked(null, "com.other", FLAG_SYSTEM, USER); return null; }));
        ok("setWallpaperDescriptionId", () -> c(() -> { service.setWallpaperDescriptionId("id", FLAG_SYSTEM, USER); return null; }));
        check(c(() -> service.getWallpaperIdForUser(FLAG_SYSTEM, USER)) == 1, "the factory wallpaper id is unchanged");

        // Support and permission queries through AOSP's client.
        check(wm.isWallpaperSupported(), "wallpaper supported");
        check(!wm.isSetWallpaperAllowed(), "[PARTIAL] setting not allowed");
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> service.isWallpaperSupported("com.other")));
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> service.isWallpaperSupported(null)));
        PackageManagerAdapter.uids.put("com.shared", 20010000);
        check(c(() -> service.isWallpaperSupported("com.shared")), "a package of the caller's uid");
        check(c(() -> service.isStaticWallpaper(FLAG_SYSTEM)), "system wallpaper: ImageWallpaper");
        check(!c(() -> service.isStaticWallpaper(FLAG_LOCK)), "no lock-screen wallpaper engine");
        check(wm.getWallpaperInfo(FLAG_SYSTEM, USER) == null, "static wallpaper: no WallpaperInfo");
        check(c(() -> service.getWallpaperInfo(USER)) == null, "getWallpaperInfo(user)");
        check(c(() -> service.getWallpaperInfoWithFlags(FLAG_LOCK, USER)) == null, "lock: no WallpaperInfo");
        rejectsSecurity(crossUser("getWallpaperInfo", 100), () -> c(() -> service.getWallpaperInfo(100)));
        rejects(IllegalArgumentException.class, "Must specify exactly one kind of wallpaper", () -> wm.getWallpaperInfo(0, USER));
        int id = wm.getWallpaperIdForUser(FLAG_SYSTEM, USER);
        check(id > 0 && id == wm.getWallpaperIdForUser(FLAG_SYSTEM, USER), "a positive, stable wallpaper id: " + id);
        check(wm.getWallpaperIdForUser(FLAG_LOCK, USER) == -1, "no lock wallpaper: -1");
        rejects(IllegalArgumentException.class, "Must specify exactly one kind of wallpaper", () -> wm.getWallpaperIdForUser(3, USER));
        rejectsSecurity(crossUser("getWallpaperIdForUser", 100), () -> wm.getWallpaperIdForUser(FLAG_SYSTEM, 100));
        check(!c(() -> service.lockScreenWallpaperExists()), "no lock-screen wallpaper");
        check(c(() -> service.hasSetWallpaper()), "the factory engine's first bind notified the change");
        check(c(() -> service.isWallpaperBackupEligible(FLAG_SYSTEM, USER)), "a new user's system wallpaper: allowBackup");
        check(!c(() -> service.isWallpaperBackupEligible(FLAG_LOCK, USER)), "no lock-screen wallpaper data");
        check(!c(() -> service.isWallpaperBackupEligible(FLAG_SYSTEM, 100)), "no other user's wallpaper data");
        check(c(() -> service.getWallpaperInfoFile(USER)) == null, "[PARTIAL] no settings file");
        check(c(() -> service.hasNamedWallpaper("")), "the factory wallpaper's name is empty");
        check(!c(() -> service.hasNamedWallpaper("res:x")), "no named wallpaper");
        rejects(NullPointerException.class, null, () -> c(() -> service.hasNamedWallpaper(null)));

        // Region colors: AOSP's argument and user checks; no engine reports regions.
        rejects(IllegalArgumentException.class, "which should be either FLAG_LOCK or FLAG_SYSTEM",
                () -> c(() -> { service.addOnLocalColorsChangedListener(null, java.util.List.of(), 0, USER, 0); return null; }));
        ok("addOnLocalColorsChangedListener", () -> c(() -> { service.addOnLocalColorsChangedListener(null, java.util.List.of(), FLAG_SYSTEM, USER, 0); return null; }));
        rejects(IllegalArgumentException.class, "which should be either FLAG_LOCK or FLAG_SYSTEM",
                () -> c(() -> { service.removeOnLocalColorsChangedListener(null, java.util.List.of(), 0, USER, 0); return null; }));
        rejectsSecurity("calling user id does not match",
                () -> c(() -> { service.removeOnLocalColorsChangedListener(null, java.util.List.of(), FLAG_SYSTEM, 100, 0); return null; }));
        ok("removeOnLocalColorsChangedListener", () -> c(() -> { service.removeOnLocalColorsChangedListener(null, java.util.List.of(), FLAG_LOCK, USER, 0); return null; }));

        // Dimension hints: the display's maximum dimension until an app suggests others.
        check(wm.getDesiredMinimumWidth() == 2400 && wm.getDesiredMinimumHeight() == 2400, "ensureSaneWallpaperDisplaySize");
        check(c(() -> service.getWidthHint(1)) == 1920 && c(() -> service.getHeightHint(1)) == 1920, "second display");
        rejects(IllegalArgumentException.class, "Cannot find display with id=7", () -> c(() -> service.getWidthHint(7)));
        rejects(IllegalArgumentException.class, "Cannot find display with id=7", () -> c(() -> service.getHeightHint(7)));
        // SET_WALLPAPER_HINTS not requested: AOSP's denial, and the hints are unchanged (PM would answer granted).
        rejectsSecurity(denied(SWH), () -> c(() -> { service.setDimensionHints(1000, 500, OWN, 0); return null; }));
        check(wm.getDesiredMinimumWidth() == 2400 && wm.getDesiredMinimumHeight() == 2400, "a denied hint changes nothing");
        rejectsSecurity(denied(SWH), () -> c(() -> { service.setDisplayPadding(new Rect(), OWN, 0); return null; }));
        normal(SWH, true);
        // An unparsed manifest grants no normal permission.
        java.util.List<String> parsed = AndroidPackageResolver.requested.remove(OWN);
        rejectsSecurity(denied(SWH), () -> c(() -> { service.setDimensionHints(1000, 500, OWN, 0); return null; }));
        check(wm.getDesiredMinimumWidth() == 2400, "still unchanged");
        AndroidPackageResolver.requested.put(OWN, parsed);
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> { service.setDimensionHints(1000, 500, "com.other", 0); return null; }));
        rejects(IllegalArgumentException.class, "width and height must be > 0", () -> c(() -> { service.setDimensionHints(0, 500, OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, "width and height must be > 0", () -> c(() -> { service.setDimensionHints(1000, -1, OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, "Cannot find display with id=7", () -> c(() -> { service.setDimensionHints(1000, 500, OWN, 7); return null; }));
        ok("setDimensionHints", () -> c(() -> { service.setDimensionHints(1000, 500, OWN, 0); return null; }));
        check(wm.getDesiredMinimumWidth() == 1000 && wm.getDesiredMinimumHeight() == 500, "hints kept");
        check(c(() -> service.getWidthHint(1)) == 1920, "per display");
        rejects(IllegalArgumentException.class, "Cannot find display with id=7", () -> c(() -> { service.setDisplayPadding(new Rect(), OWN, 7); return null; }));
        rejects(IllegalArgumentException.class, "padding must be positive: Rect(-1, 0 - 0, 0)",
                () -> c(() -> { service.setDisplayPadding(new Rect(-1, 0, 0, 0), OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, "padding must be positive: Rect(0, 0 - 0, -2)",
                () -> c(() -> { service.setDisplayPadding(new Rect(0, 0, 0, -2), OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, "padding width 2401 exceeds max width 2400",
                () -> c(() -> { service.setDisplayPadding(new Rect(1200, 0, 1201, 0), OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, "padding height 1921 exceeds max height 1920",
                () -> c(() -> { service.setDisplayPadding(new Rect(0, 1000, 0, 921), OWN, 1); return null; }));
        ok("setDisplayPadding", () -> c(() -> { service.setDisplayPadding(new Rect(0, 1200, 0, 1200), OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> { service.setDisplayPadding(new Rect(), "com.other", 0); return null; }));
        check(colorEvents == 0 && RemoteCallbackList.broadcasts == 0 && Handler.posts == 0, "no callback ever fired");

        order(service);
        deadlock(service);
    }

    /** Where AOSP orders two checks, a caller failing both gets AOSP's first exception. */
    static void order(IWallpaperManager service) {
        normal(SW, false);
        normal(SWH, false);
        noReadPermissions();
        grant(IAUF, false);
        String foreign = "Invalid package or package does not belong to uid:20010000";
        // setWallpaper: user, then SET_WALLPAPER, then the category, then the package.
        rejectsSecurity(crossUser("changing wallpaper", 100),
                () -> c(() -> service.setWallpaper("res:x", OWN, null, false, new Bundle(), FLAG_SYSTEM, null, 100)));
        rejectsSecurity(denied(SW), () -> c(() -> service.setWallpaper("res:x", "com.other", null, false, new Bundle(), 0, null, USER)));
        // clearWallpaper: SET_WALLPAPER, then the package; the user check comes after the not-allowed return.
        rejectsSecurity(denied(SW), () -> c(() -> { service.clearWallpaper("com.other", FLAG_SYSTEM, 100); return null; }));
        normal(SW, true);
        rejects(IllegalArgumentException.class, "Must specify a valid wallpaper category to set",
                () -> c(() -> service.setWallpaper("res:x", "com.other", null, false, new Bundle(), 0, null, USER)));
        ok("clearWallpaper for another user returns before the user check",
                () -> c(() -> { service.clearWallpaper(OWN, FLAG_SYSTEM, 100); return null; }));
        // getWallpaperWithFeature: the read gate, then the user, then which.
        rejectsSecurity("Permission " + RES + " denied for package " + OWN,
                () -> c(() -> service.getWallpaperWithFeature(OWN, null, null, 3, null, 100, true)));
        grant(RWI, true);
        rejectsSecurity(crossUser("getWallpaper", 100), () -> c(() -> service.getWallpaperWithFeature(OWN, null, null, 3, null, 100, true)));
        grant(RWI, false);
        // getWallpaperColors: which, then the user.  getWallpaperIdForUser: the user, then which.
        rejects(IllegalArgumentException.class, "which should be either FLAG_LOCK or FLAG_SYSTEM",
                () -> c(() -> service.getWallpaperColors(0, 100, 0)));
        rejectsSecurity(crossUser("getWallpaperIdForUser", 100), () -> c(() -> service.getWallpaperIdForUser(3, 100)));
        // Crops: the user, then READ_WALLPAPER_INTERNAL.  getWallpaperInstance: the user before the lock answer.
        rejectsSecurity(crossUser("getBitmapCrop", 100), () -> c(() -> service.getBitmapCrops(java.util.List.of(), FLAG_SYSTEM, false, 100)));
        rejectsSecurity(crossUser("getBitmapCrop", 100), () -> c(() -> service.getCurrentBitmapCrops(FLAG_SYSTEM, 100)));
        rejectsSecurity(crossUser("getWallpaperInfo", 100), () -> c(() -> service.getWallpaperInstance(FLAG_LOCK, 100)));
        // getCroppedDefaultWallpaper: READ_WALLPAPER_INTERNAL before the null-package answer.
        rejectsSecurity(denied(RWI), () -> c(() -> service.getCroppedDefaultWallpaper(null, FLAG_SYSTEM, 0)));
        // Region colors: which, then the user.
        rejects(IllegalArgumentException.class, "which should be either FLAG_LOCK or FLAG_SYSTEM",
                () -> c(() -> { service.removeOnLocalColorsChangedListener(null, java.util.List.of(), 0, 100, 0); return null; }));
        // setDimensionHints: SET_WALLPAPER_HINTS, the package, the size, the display.
        rejectsSecurity(denied(SWH), () -> c(() -> { service.setDimensionHints(0, 0, "com.other", 7); return null; }));
        // setDisplayPadding: SET_WALLPAPER_HINTS, the package, the display, the signs, the width, the height.
        rejectsSecurity(denied(SWH), () -> c(() -> { service.setDisplayPadding(new Rect(-1, 0, 0, 0), "com.other", 7); return null; }));
        normal(SWH, true);
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> { service.setDimensionHints(0, 0, "com.other", 7); return null; }));
        rejects(IllegalArgumentException.class, "width and height must be > 0", () -> c(() -> { service.setDimensionHints(0, 500, OWN, 7); return null; }));
        rejects(IllegalArgumentException.class, foreign, () -> c(() -> { service.setDisplayPadding(new Rect(-1, 0, 0, 0), "com.other", 7); return null; }));
        rejects(IllegalArgumentException.class, "Cannot find display with id=7",
                () -> c(() -> { service.setDisplayPadding(new Rect(-1, 0, 0, 0), OWN, 7); return null; }));
        rejects(IllegalArgumentException.class, "padding must be positive: Rect(-1, 0 - 2500, 0)",
                () -> c(() -> { service.setDisplayPadding(new Rect(-1, 0, 2500, 0), OWN, 0); return null; }));
        rejects(IllegalArgumentException.class, "padding width 2401 exceeds max width 2400",
                () -> c(() -> { service.setDisplayPadding(new Rect(1200, 1200, 1201, 1201), OWN, 0); return null; }));
        check(c(() -> service.getWidthHint(0)) == 1000 && c(() -> service.getHeightHint(0)) == 500, "refused calls changed nothing");
    }

    /** A callback whose asBinder() needs another thread to get through the adapter: never called under its lock. */
    static final class Probe extends IWallpaperManagerCallback.Stub {
        int calls, stuck;
        public void onWallpaperChanged() { colorEvents++; }
        public void onWallpaperColorsChanged(WallpaperColors colors, int which, int userId) { colorEvents++; }
        @Override
        public android.os.IBinder asBinder() {
            calls++;
            Thread worker = new Thread(() -> WallpaperManagerAdapter.getInstance().getWidthHint(0));
            worker.setDaemon(true);
            worker.start();
            try {
                worker.join(2000);
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
            if (worker.isAlive()) stuck++;
            return this;
        }
    }

    static void deadlock(IWallpaperManager service) {
        Probe probe = new Probe();
        v(() -> service.registerWallpaperColorsCallback(probe, USER, 0));
        v(() -> service.unregisterWallpaperColorsCallback(probe, USER, 0));
        grant(RWI, true);
        check(c(() -> service.getWallpaperWithFeature(OWN, null, probe, FLAG_SYSTEM, null, USER, true)) == null, "read with a callback");
        check(probe.calls == 3, "asBinder reached by register, unregister and the read registration: " + probe.calls);
        check(probe.stuck == 0, "a callback was called under the adapter's lock (" + probe.stuck + " of " + probe.calls + " stuck)");
        check(colorEvents == 0, "the probe was never called back");
    }

    static void checkDefault(Drawable d, String how) {
        check(d instanceof BitmapDrawable && "default_wallpaper".equals(((BitmapDrawable) d).bitmap.source) && !d.dither,
                how + ": no wallpaper file, so AOSP's client shows default_wallpaper");
    }

    static void rejectsSecurity(String message, Runnable call) {
        rejects(SecurityException.class, message, call);
    }

    static void call(Runnable r) { r.run(); }

    interface Call<T> { T run() throws android.os.RemoteException; }
    interface VoidCall { void run() throws android.os.RemoteException; }

    static void v(VoidCall call) {
        try {
            call.run();
        } catch (android.os.RemoteException e) {
            throw new AssertionError("RemoteException from an in-process call", e);
        }
    }

    static <T> T c(Call<T> call) {
        try {
            return call.run();
        } catch (android.os.RemoteException e) {
            throw new AssertionError("RemoteException from an in-process call", e);
        }
    }
}
'''

A = ADAPTER
R = ROUTE
MUTATIONS = [
    # The design's mutants.
    ('colors non-null', A, 'WallpaperColors colors = null;', 'WallpaperColors colors = new WallpaperColors(null, null, null);'),
    ('isWallpaperSupported false', A, 'restriction exists here.\n        return true;', 'restriction exists here.\n        return false;'),
    ('read permission gate dropped', A, '        enforceReadWallpaper(callingPkg);\n', ''),
    ('setWallpaper returns an fd', A, '!isSetWallpaperAllowed(callingPackage)) {\n            return null;\n        }\n        throw deferred("setWallpaper");',
     '!isSetWallpaperAllowed(callingPackage)) {\n            return new ParcelFileDescriptor((ParcelFileDescriptor) null);\n        }\n        throw deferred("setWallpaper");'),
    # The read gate.
    ('READ_WALLPAPER_INTERNAL ignored', A, '        if (hasPermission(Manifest.permission.READ_WALLPAPER_INTERNAL)) {\n            return;\n        }\n', ''),
    ('MANAGE_EXTERNAL_STORAGE ignored', A,
     'if (hasPermission(Manifest.permission.MANAGE_EXTERNAL_STORAGE) && packageBelongsToCaller(callingPkg)) {', 'if (false) {'),
    ('MANAGE shortcut without the ownership check', A,
     'if (hasPermission(Manifest.permission.MANAGE_EXTERNAL_STORAGE) && packageBelongsToCaller(callingPkg)) {',
     'if (hasPermission(Manifest.permission.MANAGE_EXTERNAL_STORAGE)) {'),
    ('READ_MEDIA_IMAGES op skipped', A, 'if (!hasPermission(Manifest.permission.READ_MEDIA_IMAGES)) {', 'if (false) {'),
    ('READ_EXTERNAL_STORAGE skipped', A, '        if (targetSdkVersion() >= Build.VERSION_CODES.TIRAMISU\n                || !hasPermission(Manifest.permission.READ_EXTERNAL_STORAGE)) {',
     '        if (false) {'),
    ('target T ignored', A, 'if (targetSdkVersion() >= Build.VERSION_CODES.TIRAMISU\n                || ', 'if ('),
    ('targetSdkVersion read as 32', A, 'return info == null ? Build.VERSION_CODES.CUR_DEVELOPMENT : info.targetSdkVersion;',
     'return info == null ? 0 : 32;'),
    ('unrequested permission granted', A, '        if (requested == null || !requested.contains(permission)) {\n            return false;\n        }\n',
     '        if (requested == null) {\n            return false;\n        }\n'),
    ('only the first mapped permission verified', A, 'for (String oh : mapped) {', 'for (String oh : new String[] {mapped[0]}) {'),
    ('wallpaper-change callback not kept', A, '            mWallpaperCallbacks.register(cb);\n', ''),
    ('outParams width wrong', A, 'outParams.putInt("width", width);', 'outParams.putInt("width", 0);'),
    ('lock read fills outParams', A, 'if (which == FLAG_LOCK || wallpaperUserId != callingUserId()) {', 'if (wallpaperUserId != callingUserId()) {'),
    ('read which check dropped', A, 'if (which != FLAG_SYSTEM && which != FLAG_LOCK) {\n            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper to read");',
     'if (false) {\n            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper to read");'),
    ('read cross-user check dropped', A, 'wallpaperUserId = handleIncomingUser(wallpaperUserId, "getWallpaper");', ''),
    # Colors.
    ('colors which check dropped', A, 'if (which != FLAG_LOCK && which != FLAG_SYSTEM) {\n            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");\n        }\n        userId = handleIncomingUser(userId, "getWallpaperColors");',
     'userId = handleIncomingUser(userId, "getWallpaperColors");'),
    ('colors cross-user check dropped', A, 'userId = handleIncomingUser(userId, "getWallpaperColors");', ''),
    ('USER_ALL without the permission', A, '&& hasPermission(IncomingUser.INTERACT_ACROSS_USERS_FULL)) {\n            return userId;', ') {\n            return userId;'),
    ('callback fired on register', A, '        listeners.register(cb);\n',
     '        listeners.register(cb);\n        try { cb.onWallpaperColorsChanged(null, FLAG_SYSTEM, userId); } catch (Exception e) { }\n'),
    ('unregister dropped', A, '            listeners.unregister(cb);\n', ''),
    ('register line counts 0', A, '"list", count)', '"list", 0)'),
    # Setting the wallpaper.
    ('setting allowed', A, 'the OH desktop wallpaper is not written from Android.\n        return false;', 'the OH desktop wallpaper is not written from Android.\n        return true;'),
    ('setWallpaper without SET_WALLPAPER', A, '        checkPermission(Manifest.permission.SET_WALLPAPER);\n        if ((which', '        if ((which'),
    ('clearWallpaper without SET_WALLPAPER', A, '        checkPermission(Manifest.permission.SET_WALLPAPER);\n        if (!isWallpaperSupported', '        if (!isWallpaperSupported'),
    ('category check dropped', A, 'if ((which & (FLAG_LOCK | FLAG_SYSTEM)) == 0) {', 'if (false) {'),
    ('setWallpaper cross-user check dropped', A, '        handleIncomingUser(userId, "changing wallpaper");\n', ''),
    ('package ownership not enforced', A, 'if (!packageBelongsToCaller(callingPackage)) {', 'if (false) {'),
    ('foreign package accepted', A, 'return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, callingUserId()) == callingUid();', 'return true;'),
    ('null package accepted', A, '        if (packageName == null) {\n            return false;', '        if (packageName == null) {\n            return true;'),
    # Queries.
    ('lock wallpaper static', A, 'return which != FLAG_LOCK;', 'return true;'),
    ('no wallpaper id', A, 'return FACTORY_WALLPAPER_ID;', 'return -1;'),
    ('lock wallpaper has the id', A, 'if (which == FLAG_LOCK || userId != callingUserId()) {\n            return -1;', 'if (userId != callingUserId()) {\n            return -1;'),
    ('id which check dropped', A, 'throw new IllegalArgumentException("Must specify exactly one kind of wallpaper");', 'return -1;'),
    ('static wallpaper gets a WallpaperInfo', A, 'has no instance at all).\n        return null;', 'has no instance at all).\n        return new WallpaperInfo();'),
    ('info cross-user check dropped', A, '        handleIncomingUser(userId, "getWallpaperInfo");\n', ''),
    ('getWallpaperInstance throws for an ordinary app', A, 'if (!hasPermission(Manifest.permission.READ_WALLPAPER_INTERNAL)) {\n            return null;\n        }\n        throw deferred("getWallpaperInstance");',
     'checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        throw deferred("getWallpaperInstance");'),
    ('named wallpaper never', A, 'return name.equals(FACTORY_WALLPAPER_NAME);', 'return name != null && false;'),
    ('hasSetWallpaper false', A, 'The factory wallpaper is up for every app here.\n        return true;',
     'The factory wallpaper is up for every app here.\n        return false;'),
    # The read gate's package ownership (fix 1).
    ('foreign package passes the storage op', A,
     '        if (!packageBelongsToCaller(callingPkg)) {\n            throw new SecurityException("Op READ_EXTERNAL_STORAGE "', '        if (false) {\n            throw new SecurityException("Op READ_EXTERNAL_STORAGE "'),
    ('missing package denied, not ignored', A, '? "deny" : "ignore";', '? "deny" : "deny";'),
    ('null package denied, not ignored', A, '        if (packageName == null) {\n            return "ignore";', '        if (packageName == null) {\n            return "deny";'),
    ('ownership before READ_WALLPAPER_INTERNAL', A,
     '        if (hasPermission(Manifest.permission.READ_WALLPAPER_INTERNAL)) {\n            return;\n        }\n',
     '        if (!packageBelongsToCaller(callingPkg)) {\n            throw new SecurityException("Op READ_EXTERNAL_STORAGE deny for package " + callingPkg);\n        }\n'
     '        if (hasPermission(Manifest.permission.READ_WALLPAPER_INTERNAL)) {\n            return;\n        }\n'),
    # Component set (fix 2).
    ('component set answers the restricted-user void', A,
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        handleIncomingUser(userId, "changing live wallpaper");\n'
     '        checkPermission(Manifest.permission.SET_WALLPAPER_COMPONENT);\n        throw deferred("setWallpaperComponentChecked");',
     '        if (isWallpaperSupported(callingPackage) && isSetWallpaperAllowed(callingPackage)) {\n'
     '            throw deferred("setWallpaperComponentChecked");\n        }'),
    ('component: permission before user', A,
     '        handleIncomingUser(userId, "changing live wallpaper");\n        checkPermission(Manifest.permission.SET_WALLPAPER_COMPONENT);\n',
     '        checkPermission(Manifest.permission.SET_WALLPAPER_COMPONENT);\n        handleIncomingUser(userId, "changing live wallpaper");\n'),
    ('lock-screen wallpaper exists', A, 'public boolean lockScreenWallpaperExists() {\n        return false;', 'public boolean lockScreenWallpaperExists() {\n        return true;'),
    ('backup not eligible', A, 'return which != FLAG_LOCK && userId == callingUserId();', 'return false;'),
    ('lock wallpaper backup eligible', A, 'return which != FLAG_LOCK && userId == callingUserId();', 'return userId == callingUserId();'),
    ("other user's wallpaper backup eligible", A, 'return which != FLAG_LOCK && userId == callingUserId();', 'return which != FLAG_LOCK;'),
    # Crops and privileged reads.
    ('crops without READ_WALLPAPER_INTERNAL', A, '        userId = handleIncomingUser(userId, "getBitmapCrop");\n        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        // An ImageWallpaper',
     '        userId = handleIncomingUser(userId, "getBitmapCrop");\n        // An ImageWallpaper'),
    ('lock crops as a Bundle', A, 'if (which == FLAG_LOCK || userId != callingUserId()) {\n            return null;\n        }\n        // The default wallpaper has no crop hints.',
     'if (userId != callingUserId()) {\n            return null;\n        }\n        // The default wallpaper has no crop hints.'),
    ('current crops cross-user check dropped', A, '        userId = handleIncomingUser(userId, "getBitmapCrop");\n        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        if (which == FLAG_LOCK',
     '        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        if (which == FLAG_LOCK'),
    ('cropped default without the check', A, '        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        if (callingPackage == null) {', '        if (callingPackage == null) {'),
    ('crop preview invented', A, 'throw new UnsupportedOperationException("getBitmapCrop: wallpaper crop preview not modelled");', 'return new Rect();'),
    # System-only methods.
    ('getName throws', A, '        // the caller sees null.\n        return null;', '        // the caller sees null.\n        throw new RuntimeException("getName() can only be called from the system process");'),
    ('oneway notifyWakingUp throws', A, 'checkCallerIsSystemOrSystemUi SecurityException is not returned to the caller.\n',
     'checkCallerIsSystemOrSystemUi SecurityException is not returned to the caller.\n        throw new SecurityException("Access denied: only system processes can call this");\n'),
    ('notifyGoingToSleep allowed', A, 'if (!hasPermission(Manifest.permission.STATUS_BAR_SERVICE)) {', 'if (false) {'),
    ('dim amount without the check', A, '        checkPermission(Manifest.permission.SET_WALLPAPER_DIM_AMOUNT);\n', ''),
    ('component without the check', A, '        checkPermission(Manifest.permission.SET_WALLPAPER_COMPONENT);\n        throw deferred("setWallpaperComponent");', '        return;'),
    # Dimensions.
    ('hints without SET_WALLPAPER_HINTS', A, '        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);\n        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        // [PARTIAL] AOSP first clamps',
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        // [PARTIAL] AOSP first clamps'),
    ('hint size check dropped', A, 'if (width <= 0 || height <= 0) {', 'if (false) {'),
    ('hint display check dropped', A, '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n        int baseSize = maximumSizeDimension(displayId);\n        synchronized (mLock) {\n            int[] data',
     '        int baseSize = maximumSizeDimension(displayId);\n        synchronized (mLock) {\n            int[] data'),
    ('hints not kept', A, '            data[0] = width;\n            data[1] = height;\n', ''),
    ('no sane default size', A, 'if (data[0] < baseSize) {', 'if (false) {'),
    ('height hint answers the width', A, 'return displayDataLocked(displayId, baseSize)[1];', 'return displayDataLocked(displayId, baseSize)[0];'),
    ('width hint display check dropped', A, '    public int getWidthHint(int displayId) {\n        if (!isValidDisplay(displayId)) {',
     '    public int getWidthHint(int displayId) {\n        if (false) {'),
    ('padding sign check dropped', A, 'if (padding.left < 0 || padding.top < 0 || padding.right < 0 || padding.bottom < 0) {', 'if (padding.left < 0) {'),
    ('padding width check dropped', A, 'if (paddingWidth > maxSize) {', 'if (false) {'),
    ('padding height check dropped', A, 'if (paddingHeight > maxSize) {', 'if (false) {'),
    ('padding display check dropped', A, '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n        if (padding.left',
     '        if (padding.left'),
    # Region colors.
    ('region which check dropped', A, '            int which, int userId, int displayId) {\n        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {\n            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");\n        }\n        // [PARTIAL] AOSP hands',
     '            int which, int userId, int displayId) {\n        // [PARTIAL] AOSP hands'),
    ('region user check dropped', A, 'if (callingUserId() != userId) {', 'if (false) {'),
    # Caller identity and the permission answers.
    ('pid in the denial is the uid', A, '"Access denied to process: " + callingPid()', '"Access denied to process: " + callingUid()'),
    ('caller is the binder calling uid', A, '        return Process.myUid();', '        return android.os.Binder.getCallingUid();'),
    ('normal level ignored', A, '== PermissionInfo.PROTECTION_NORMAL) {', '== -1) {'),
    ('pseudo mapping granted', A, 'if (PermissionMapper.isPseudo(oh)\n                    || ', 'if ('),
    # The route (OHServiceManager.lookupAdapter).
    ('route returns null', R, '                return getAdapterBinder("adapter.wallpaper.WallpaperManagerAdapter");',
     '                return null; // return getAdapterBinder("adapter.wallpaper.WallpaperManagerAdapter");'),
    ('route commented out', R, '            case "wallpaper":\n                return getAdapterBinder("adapter.wallpaper.WallpaperManagerAdapter");',
     '            // case "wallpaper":\n            //     return getAdapterBinder("adapter.wallpaper.WallpaperManagerAdapter");'),
    # Normal permissions: the manifest decides, not PM.
    ('normal permission from PM', A,
     '        if (requested == null || !requested.contains(permission)) {\n            return false;\n        }\n'
     '        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);\n'
     '        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {\n'
     '            return true;\n',
     '        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);\n'
     '        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {\n'
     '            return own != null && PackageManagerAdapter.getInstance().checkPermission(permission, own,\n'
     '                    UserHandle.myUserId()) == PERMISSION_GRANTED;\n'),
    ('unparsed manifest grants', A, '        if (requested == null || !requested.contains(permission)) {',
     '        if (requested != null && !requested.contains(permission)) {'),
    # Never call into a callback under mLock.
    ('register under the lock', A, '        listeners.register(cb);\n',
     '        synchronized (mLock) {\n            listeners.register(cb);\n        }\n'),
    ('unregister under the lock', A, '            listeners.unregister(cb);\n',
     '            synchronized (mLock) {\n                listeners.unregister(cb);\n            }\n'),
    ('read callback under the lock', A, '            mWallpaperCallbacks.register(cb);\n',
     '            synchronized (mLock) {\n                mWallpaperCallbacks.register(cb);\n            }\n'),
    # Check order: each pair AOSP orders, swapped.
    ('setWallpaper: permission before user', A,
     '        handleIncomingUser(userId, "changing wallpaper");\n        checkPermission(Manifest.permission.SET_WALLPAPER);\n',
     '        checkPermission(Manifest.permission.SET_WALLPAPER);\n        handleIncomingUser(userId, "changing wallpaper");\n'),
    ('setWallpaper: category before permission', A,
     '        checkPermission(Manifest.permission.SET_WALLPAPER);\n        if ((which & (FLAG_LOCK | FLAG_SYSTEM)) == 0) {\n'
     '            throw new IllegalArgumentException("Must specify a valid wallpaper category to set");\n        }\n',
     '        if ((which & (FLAG_LOCK | FLAG_SYSTEM)) == 0) {\n'
     '            throw new IllegalArgumentException("Must specify a valid wallpaper category to set");\n        }\n'
     '        checkPermission(Manifest.permission.SET_WALLPAPER);\n'),
    ('setWallpaper: package before category', A, 'if ((which & (FLAG_LOCK | FLAG_SYSTEM)) == 0) {',
     'if (isWallpaperSupported(callingPackage) && (which & (FLAG_LOCK | FLAG_SYSTEM)) == 0) {'),
    ('clearWallpaper: package before permission', A,
     '        checkPermission(Manifest.permission.SET_WALLPAPER);\n        if (!isWallpaperSupported(callingPackage) || !isSetWallpaperAllowed(callingPackage)) {\n            return;\n',
     '        boolean supported = isWallpaperSupported(callingPackage);\n        checkPermission(Manifest.permission.SET_WALLPAPER);\n'
     '        if (!supported || !isSetWallpaperAllowed(callingPackage)) {\n            return;\n'),
    ('clearWallpaper: user check first', A,
     '    public void clearWallpaper(String callingPackage, int which, int userId) {\n',
     '    public void clearWallpaper(String callingPackage, int which, int userId) {\n        handleIncomingUser(userId, "clearWallpaper");\n'),
    ('read: user before the gate', A,
     '        enforceReadWallpaper(callingPkg);\n        wallpaperUserId = handleIncomingUser(wallpaperUserId, "getWallpaper");\n',
     '        wallpaperUserId = handleIncomingUser(wallpaperUserId, "getWallpaper");\n        enforceReadWallpaper(callingPkg);\n'),
    ('read: which before user', A,
     '        wallpaperUserId = handleIncomingUser(wallpaperUserId, "getWallpaper");\n        if (which != FLAG_SYSTEM && which != FLAG_LOCK) {\n'
     '            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper to read");\n        }\n',
     '        if (which != FLAG_SYSTEM && which != FLAG_LOCK) {\n'
     '            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper to read");\n        }\n'
     '        wallpaperUserId = handleIncomingUser(wallpaperUserId, "getWallpaper");\n'),
    ('colors: user before which', A,
     '        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {\n            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");\n'
     '        }\n        userId = handleIncomingUser(userId, "getWallpaperColors");\n',
     '        userId = handleIncomingUser(userId, "getWallpaperColors");\n'
     '        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {\n            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");\n        }\n'),
    ('id: which before user', A,
     '        userId = handleIncomingUser(userId, "getWallpaperIdForUser");\n        if (which != FLAG_SYSTEM && which != FLAG_LOCK) {\n'
     '            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper");\n        }\n',
     '        if (which != FLAG_SYSTEM && which != FLAG_LOCK) {\n'
     '            throw new IllegalArgumentException("Must specify exactly one kind of wallpaper");\n        }\n'
     '        userId = handleIncomingUser(userId, "getWallpaperIdForUser");\n'),
    ('crops: permission before user', A,
     '        userId = handleIncomingUser(userId, "getBitmapCrop");\n        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        // An ImageWallpaper',
     '        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        userId = handleIncomingUser(userId, "getBitmapCrop");\n        // An ImageWallpaper'),
    ('current crops: permission before user', A,
     '        userId = handleIncomingUser(userId, "getBitmapCrop");\n        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        if (which == FLAG_LOCK',
     '        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        userId = handleIncomingUser(userId, "getBitmapCrop");\n        if (which == FLAG_LOCK'),
    ('instance: lock answer before user', A,
     '        userId = handleIncomingUser(userId, "getWallpaperInfo");\n        if (which == FLAG_LOCK || userId != callingUserId()) {\n            return null;\n        }\n        // requireReadWallpaper',
     '        if (which == FLAG_LOCK) {\n            return null;\n        }\n        userId = handleIncomingUser(userId, "getWallpaperInfo");\n'
     '        if (userId != callingUserId()) {\n            return null;\n        }\n        // requireReadWallpaper'),
    ('cropped default: null package before permission', A,
     '        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n        if (callingPackage == null) {\n            return null;\n        }\n',
     '        if (callingPackage == null) {\n            return null;\n        }\n        checkPermission(Manifest.permission.READ_WALLPAPER_INTERNAL);\n'),
    ('region: user before which', A,
     '            int which, int userId, int displayId) {\n        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {\n'
     '            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");\n        }\n        if (callingUserId() != userId) {\n'
     '            throw new SecurityException("calling user id does not match");\n        }\n',
     '            int which, int userId, int displayId) {\n        if (callingUserId() != userId) {\n'
     '            throw new SecurityException("calling user id does not match");\n        }\n        if (which != FLAG_LOCK && which != FLAG_SYSTEM) {\n'
     '            throw new IllegalArgumentException("which should be either FLAG_LOCK or FLAG_SYSTEM");\n        }\n'),
    ('hints: package before permission', A,
     '        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);\n        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        // [PARTIAL] AOSP first clamps',
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);\n        // [PARTIAL] AOSP first clamps'),
    ('hints: size before package', A,
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        // [PARTIAL] AOSP first clamps both to GLHelper.getMaxTextureSize(); not known here.\n'
     '        if (width <= 0 || height <= 0) {\n            throw new IllegalArgumentException("width and height must be > 0");\n        }\n',
     '        if (width <= 0 || height <= 0) {\n            throw new IllegalArgumentException("width and height must be > 0");\n        }\n'
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n'),
    ('hints: display before size', A,
     '        if (width <= 0 || height <= 0) {\n            throw new IllegalArgumentException("width and height must be > 0");\n        }\n'
     '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n',
     '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n'
     '        if (width <= 0 || height <= 0) {\n            throw new IllegalArgumentException("width and height must be > 0");\n        }\n'),
    ('padding: package before permission', A,
     '        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);\n        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        if (!isValidDisplay(displayId)) {',
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        checkPermission(Manifest.permission.SET_WALLPAPER_HINTS);\n        if (!isValidDisplay(displayId)) {'),
    ('padding: display before package', A,
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        if (!isValidDisplay(displayId)) {\n'
     '            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n        if (padding.left',
     '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n'
     '        if (!isWallpaperSupported(callingPackage)) {\n            return;\n        }\n        if (padding.left'),
    ('padding: signs before display', A,
     '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n'
     '        if (padding.left < 0 || padding.top < 0 || padding.right < 0 || padding.bottom < 0) {\n'
     '            throw new IllegalArgumentException("padding must be positive: " + padding);\n        }\n',
     '        if (padding.left < 0 || padding.top < 0 || padding.right < 0 || padding.bottom < 0) {\n'
     '            throw new IllegalArgumentException("padding must be positive: " + padding);\n        }\n'
     '        if (!isValidDisplay(displayId)) {\n            throw new IllegalArgumentException("Cannot find display with id=" + displayId);\n        }\n'),
    ('padding: width before signs', A,
     '        if (padding.left < 0 || padding.top < 0 || padding.right < 0 || padding.bottom < 0) {\n'
     '            throw new IllegalArgumentException("padding must be positive: " + padding);\n        }\n'
     '        int maxSize = maximumSizeDimension(displayId);\n        int paddingWidth = padding.left + padding.right;\n'
     '        int paddingHeight = padding.top + padding.bottom;\n        if (paddingWidth > maxSize) {\n'
     '            throw new IllegalArgumentException("padding width " + paddingWidth + " exceeds max width " + maxSize);\n        }\n',
     '        int maxSize = maximumSizeDimension(displayId);\n        int paddingWidth = padding.left + padding.right;\n'
     '        int paddingHeight = padding.top + padding.bottom;\n        if (paddingWidth > maxSize) {\n'
     '            throw new IllegalArgumentException("padding width " + paddingWidth + " exceeds max width " + maxSize);\n        }\n'
     '        if (padding.left < 0 || padding.top < 0 || padding.right < 0 || padding.bottom < 0) {\n'
     '            throw new IllegalArgumentException("padding must be positive: " + padding);\n        }\n'),
    ('padding: height before width', A,
     '        if (paddingWidth > maxSize) {\n'
     '            throw new IllegalArgumentException("padding width " + paddingWidth + " exceeds max width " + maxSize);\n        }\n'
     '        if (paddingHeight > maxSize) {\n'
     '            throw new IllegalArgumentException("padding height " + paddingHeight + " exceeds max height " + maxSize);\n        }\n',
     '        if (paddingHeight > maxSize) {\n'
     '            throw new IllegalArgumentException("padding height " + paddingHeight + " exceeds max height " + maxSize);\n        }\n'
     '        if (paddingWidth > maxSize) {\n'
     '            throw new IllegalArgumentException("padding width " + paddingWidth + " exceeds max width " + maxSize);\n        }\n'),
]


# Injected faults with a known verdict: the runner must score JVM errors (thrown, or swallowed by getAdapterBinder) and
# a missing launcher as ERROR, never as a kill; a behaviour change as KILLED; no change as SURVIVED.
RUNNER_SELFTEST = [
    ('NoClassDefFoundError thrown by a call', A, 'WallpaperColors colors = null;',
     'if (which == FLAG_SYSTEM) throw new NoClassDefFoundError("injected");\n        WallpaperColors colors = null;', None, 'ERROR'),
    ('ExceptionInInitializerError swallowed while routing', A, '    private WallpaperManagerAdapter() {\n',
     '    private WallpaperManagerAdapter() {\n        if (true) throw new ExceptionInInitializerError("injected");\n', None, 'ERROR'),
    ('VerifyError thrown by a registration', A, '        listeners.register(cb);\n',
     '        if (cb != null) throw new VerifyError("injected");\n        listeners.register(cb);\n', None, 'ERROR'),
    ('LinkageError swallowed by getAdapterBinder', A, '    public static WallpaperManagerAdapter getInstance() {\n',
     '    public static WallpaperManagerAdapter getInstance() {\n        if (Instance.SERVICE != null) throw new LinkageError("injected");\n',
     None, 'ERROR'),
    ('missing Java launcher', A, 'WallpaperColors colors = null;', 'WallpaperColors colors = null;', Path('/nonexistent/java'), 'ERROR'),
    ('a behaviour change', A, 'WallpaperColors colors = null;', 'WallpaperColors colors = new WallpaperColors(null, null, null);',
     None, 'KILLED'),
    ('no change', A, 'WallpaperColors colors = null;', 'WallpaperColors colors = null;', None, 'SURVIVED'),
]


def write(root, qualified_name, declaration):
    path = root / (qualified_name.replace('.', '/') + '.java')
    path.parent.mkdir(parents=True, exist_ok=True)
    package, _, _ = qualified_name.rpartition('.')
    path.write_text((f'package {package};\n' if package else '') + 'public ' + declaration)


def aosp_root():
    for p in (os.environ.get('AOSP_ROOT'), str(Path.home() / 'aosp'),
              str(Path.home() / 'aosp'), '~/aosp',
              '~/aosp'):
        if p and (Path(p) / AIDL).is_file():
            return Path(p)
    return None


def find_jdk(aosp):
    java_home = os.environ.get('JAVA_HOME')
    archs = ('darwin-arm64', 'darwin-x86') if platform.system() == 'Darwin' else ('linux-x86',)
    candidates = [Path(java_home) / 'bin'] if java_home else []
    candidates += [aosp / 'prebuilts/jdk/jdk21' / arch / 'bin' for arch in archs]
    javac = shutil.which('javac')
    if javac:
        candidates.append(Path(javac).parent)
    for candidate in candidates:
        try:
            if all(subprocess.run([candidate / tool, '-version'], capture_output=True).returncode == 0
                   for tool in ('javac', 'java')):
                return candidate
        except OSError:
            continue
    return None


def aidl_to_java(text, name):
    """The Java interface AOSP's aidl tool generates, reduced to its method set (each throws RemoteException)."""
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    imports = re.findall(r'^import [^;]+;', text, re.M)
    body = text[text.index('{', text.index('interface ' + name)) + 1:text.rindex('}')]
    body = re.sub(r'@\w+(?:\((?:"[^"]*"|[^()"])*\))?\s*', '', body)
    body = re.sub(r'\boneway\s+', '', body)
    body = re.sub(r'\b(?:in|out|inout)\s+', '', body)
    methods = [' '.join(m.split()) for m in body.split(';') if m.strip()]
    decls = ''.join(f'    {m} throws android.os.RemoteException;\n' for m in methods)
    java = ('package android.app;\n' + '\n'.join(imports) + f'\npublic interface {name} extends android.os.IInterface {{\n'
            f'    public static abstract class Stub extends android.os.Binder implements {name} {{\n'
            '        public android.os.IBinder asBinder() { return this; }\n'
            # Stub.asInterface: null for null, the local object itself (queryLocalInterface) in process.
            f'        public static {name} asInterface(android.os.IBinder obj) {{\n'
            '            if (obj == null) return null;\n'
            f'            if (obj instanceof {name}) return ({name}) obj;\n'
            '            throw new AssertionError("a remote binder: " + obj);\n        }\n    }\n' + decls + '}\n')
    return java, [re.search(r'(\w+)\s*\(', m).group(1) for m in methods]


ROUTE_PARTS = ['    private static IBinder lookupAdapter(String name) {\n',
               '    private static IBinder getAdapterBinder(String fqcn) {\n']
ROUTE_SLICE_HEAD = '''package adapter.core;

import android.os.IBinder;

/** OHServiceManager's route methods: lookupAdapter and getAdapterBinder below are cut from OHServiceManager.java. */
public final class OHServiceManagerSlice {
    private static final String TAG = "OHServiceManager";

    /** OHServiceManager.getService / checkService answer lookupAdapter(name). */
    public static IBinder lookup(String name) {
        return lookupAdapter(name);
    }

'''


def cut(text, starts, where):
    """Each start line to its closing brace at class indentation; returns (failures, parts)."""
    fails, parts = [], []
    for start in starts:
        n = text.count(start)
        if n != 1:
            fails.append(f'FAIL {where}: {start.strip()[:70]!r} found {n} times')
            continue
        i = text.index(start)
        parts.append(text[i:text.index('\n    }\n', i) + 7])
    return fails, parts


def route_slice(route):
    fails, parts = cut(route, ROUTE_PARTS, 'OHServiceManager.java')
    return fails, ROUTE_SLICE_HEAD + '\n'.join(parts) + '}\n'


def java_code(text):
    """Java source with comments removed; string and char literals kept whole (a lexer, not a regex)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            i = n if j < 0 else j + 2
            out.append(' ')
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == '\\' else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def client_slice(client, constants):
    """Cut CLIENT_PARTS from AOSP's WallpaperManager.java; returns (failures, slice source)."""
    fails, parts = cut(client, CLIENT_PARTS, 'WallpaperManager.java')
    text = '\n'.join(parts)
    text = re.sub(r'@(?:NonNull|Nullable|SetWallpaperFlags|UiContext)\s+', '', text)
    return fails, SLICE_HEAD % constants + text + '}\n'


def check_aosp(aosp):
    """Pins, constants, protection levels and the route; returns (failures, constants)."""
    fails = []
    for path, text in AOSP_PINS:
        if text not in (aosp / path).read_text(errors='replace'):
            fails.append(f'FAIL pin {path}: {text.strip()[:70]!r}')
    constants = {}
    for name, (path, pattern) in CONSTANTS.items():
        m = re.search(pattern, (aosp / path).read_text())
        if not m:
            fails.append(f'FAIL constant {name} in {path}')
            continue
        value = m.group(1)
        if '<<' in value:
            a, b = (int(x) for x in value.split('<<'))
            value = str(a << b)
        constants[name] = value
    manifest = (aosp / MANIFEST).read_text()
    for perm, level in PROTECTION.items():
        m = re.search(r'android:name="android\.permission\.%s"[^>]*?android:protectionLevel="([^"]*)"' % perm, manifest, re.S)
        if not m or m.group(1) != level:
            fails.append(f'FAIL protection level of {perm}: {m.group(1) if m else None} (expected {level})')
    # The live code (comments removed): case "wallpaper" returns the adapter.  The harness also runs the route.
    if len(re.findall(r'case "wallpaper":\s*return getAdapterBinder\("adapter\.wallpaper\.WallpaperManagerAdapter"\);',
                      java_code(ROUTE.read_text()))) != 1:
        fails.append('FAIL wallpaper Binder route missing in the code of OHServiceManager.lookupAdapter')
    return fails, constants


SUMMARY = re.compile(r'^passed=(\d+) failed=(\d+)( .*)?$', re.M)


def run(jdk, generated, sources, java=None):
    """Compile and run.  Returns (status, output): 'pass' (rc 0, one summary, failed=0, nothing after it), 'fail' (rc 1,
    one summary, failed>0, reason CHECK or UNEXPECTED: a check failed), 'compile' (javac did not build it), 'error'
    (anything else, including the harness's own ERROR summary for a JVM error)."""
    route_fails, route_src = route_slice(sources[ROUTE])
    if route_fails:
        return 'error', '\n'.join(route_fails)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, declaration in generated['fixtures'].items():
            write(root, name, declaration)
        files = {'android/app/IWallpaperManager.java': generated['aidl'],
                 'android/app/IWallpaperManagerCallback.java': generated['callback'],
                 'android/app/ILocalWallpaperColorConsumer.java': generated['local'],
                 'android/app/WallpaperManager.java': generated['slice'],
                 'adapter/wallpaper/WallpaperManagerAdapter.java': sources[ADAPTER],
                 'adapter/core/IncomingUser.java': sources[INCOMING_USER],
                 'adapter/core/OHServiceManagerSlice.java': route_src,
                 # This binary exercises its own service with the unrelated GMS route closed.
                 'adapter/core/GmsM403Flags.java': 'package adapter.core; '
                                                  'final class GmsM403Flags { static boolean content() { return false; } }',
                 'adapter/packagemanager/PermissionMapper.java': sources[PERMISSION_MAPPER],
                 'Main.java': HARNESS}
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        out = root / 'classes'
        try:
            compiled = subprocess.run([str(jdk / 'javac'), '-nowarn', '-d', str(out)]
                                      + [str(p) for p in root.rglob('*.java')], capture_output=True, text=True)
        except OSError as e:
            return 'compile', str(e)
        if compiled.returncode or not (out / 'Main.class').exists():
            return 'compile', compiled.stdout + compiled.stderr
        try:
            result = subprocess.run([str(java or jdk / 'java'), '-cp', str(out), 'Main'], capture_output=True, text=True,
                                    timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            return 'error', str(e)
        text = result.stdout + result.stderr
        summary = SUMMARY.findall(result.stdout)
        if len(summary) == 1:
            _, failed, reason = summary[0]
            reason = reason.strip()
            if result.returncode == 0 and failed == '0' and not reason:
                return 'pass', text
            if result.returncode == 1 and int(failed) > 0 and reason.startswith(('CHECK ', 'UNEXPECTED ')):
                return 'fail', text
        return 'error', f'rc={result.returncode} ' + text


def main():
    aosp = aosp_root()
    if aosp is None:
        print(f'FAIL set AOSP_ROOT to the AOSP 17 tree containing {AIDL}')
        return 1
    fails, constants = check_aosp(aosp)
    aidl, methods = aidl_to_java((aosp / AIDL).read_text(), 'IWallpaperManager')
    callback, _ = aidl_to_java((aosp / CALLBACK_AIDL).read_text(), 'IWallpaperManagerCallback')
    local, _ = aidl_to_java((aosp / LOCAL_AIDL).read_text(), 'ILocalWallpaperColorConsumer')
    slice_fails, slice_src = client_slice((aosp / CLIENT).read_text(), constants)
    fails += slice_fails
    if len(methods) != len(set(methods)) or len(methods) < 30:
        fails.append(f'FAIL AIDL method set not parsed: {methods}')
    if fails:
        print('\n'.join(fails))
        return 1
    print(f'pins: {len(AOSP_PINS)} AOSP texts, {len(constants)} constants, {len(PROTECTION)} protection levels, '
          f'route, IWallpaperManager methods: {len(methods)}, client parts: {len(CLIENT_PARTS)}, '
          f'route parts: {len(ROUTE_PARTS)}')
    jdk = find_jdk(aosp)
    if jdk is None:
        print('FAIL no working JDK (java and javac); set JAVA_HOME to a JDK directory')
        return 1
    generated = {'fixtures': fixtures(constants), 'aidl': aidl, 'callback': callback, 'local': local, 'slice': slice_src}
    sources = {ADAPTER: ADAPTER.read_text(), INCOMING_USER: INCOMING_USER.read_text(), ROUTE: ROUTE.read_text(),
               PERMISSION_MAPPER: PERMISSION_MAPPER.read_text()}
    status, output = run(jdk, generated, sources)
    print(output, end='')
    if status != 'pass':
        print(f'FAIL run: {status}')
        return 1
    if '--selftest-mutations' in sys.argv:
        java = Path('/nonexistent/java') if '--inject-tool-failure' in sys.argv else None
        counts = {'KILLED': 0, 'NOCOMPILE': 0, 'SURVIVED': 0, 'ERROR': 0}

        def one(mutation):
            name, target, old, new = mutation
            n = sources[target].count(old)
            if n != 1:
                return name, 'ERROR', f'anchor found {n} times'
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, generated, mutated, java)
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'rc=')) or 'error:' in l), '')
            return name, verdict, reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            for name, verdict, reason in pool.map(one, MUTATIONS):
                counts[verdict] += 1
                print(f'MUTATION {verdict} {name}' + (f'  [{reason[:140]}]' if verdict != 'SURVIVED' else ''))
        print('mutations: ' + ', '.join(f'{k}={n}' for k, n in counts.items()) + f' of {len(MUTATIONS)}')

        def injected(case):
            name, target, old, new, launcher, expected = case
            if sources[target].count(old) != 1:
                return name, expected, 'BADPAT', ''
            mutated = dict(sources)
            mutated[target] = sources[target].replace(old, new)
            status, output = run(jdk, generated, mutated, launcher)
            verdict = {'fail': 'KILLED', 'compile': 'NOCOMPILE', 'pass': 'SURVIVED'}.get(status, 'ERROR')
            reason = next((l for l in output.splitlines() if l.startswith(('passed=', 'rc='))), '')
            return name, expected, verdict, reason

        with ThreadPoolExecutor(max_workers=4) as pool:
            selftest = list(pool.map(injected, RUNNER_SELFTEST))
        good = 0
        for name, expected, verdict, reason in selftest:
            good += verdict == expected
            print(f'RUNNER {"OK" if verdict == expected else "WRONG"} {name}: {verdict} (expected {expected})  [{reason[:120]}]')
        print(f'runner self-check: {good}/{len(RUNNER_SELFTEST)} as expected')
        if counts['KILLED'] != len(MUTATIONS) or good != len(RUNNER_SELFTEST):
            return 1
    print('host_wallpaper_test: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
