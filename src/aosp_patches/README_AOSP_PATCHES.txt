src/aosp_patches/ -- AOSP source patches of the Android-OH adapter
====================================================================
Baseline: AOSP 17 (android-17.0.0_r1, release cp2a), arm64, DAYU600.
Inventory as of 2026-11-13: 64 .patch files.  Every path below mirrors the
AOSP source tree ($AOSP_ROOT = ~/aosp on ECS).  This directory holds only
changes to files that exist upstream; whole files written by the adapter live
under src/framework/ and are copied in by the same scripts (*_COPIES lists).

HOW THEY ARE APPLIED
--------------------
Four lists, three scripts (all sourceable, two-level idempotent: a content
signature + marker under $AOSP_ROOT/.adapter_applied, then per-patch
forward / reverse dry-run):
  FWK  build/inner/apply_aosp_fwk_patches.sh      apply_aosp_fwk_patches       FWK_PATCHES (10)
  A2C  build/inner/apply_aosp_native_patches.sh   apply_aosp_singlefile_patches A2C_PATCHES (40)
  BR   build/inner/apply_aosp_native_patches.sh   apply_bionic_runtime_patches BR_PATCHES  (8)
  ART  build/inner/apply_aosp_native_patches.sh   apply_aosp_art_patches       every art/**/*.patch (3)
  ZX   build/inner/apply_zygote_x_patches.sh      apply_zygote_x_patches       ZX_PATCHES  (3)
Callers: build/restore_after_sync.sh (P1 steps), build/build_aosp_fwk.sh and
build/build_aosp_lib.sh (Phase 0, so every build restores its own inputs).
Adding a patch = add the file here AND an entry in the owning list (ART: just
the file).  Retiring one = remove both and move the file to bkup/.

Legend for FILE NOTES: [hunk count; owning list FWK / A2C / BR / ART / ZX].

TREE
----
aosp_patches/
├── art/runtime/
│   ├── class_linker.cc.patch
│   ├── jit/
│   │   └── jit_memory_region.cc.patch
│   └── runtime_android.cc.patch
├── bionic/
│   ├── libc/
│   │   ├── bionic/
│   │   │   └── system_property_api.cpp.patch
│   │   └── system_properties/
│   │       └── system_properties.cpp.patch
│   └── linker/
│       └── linker.cpp.patch
├── external/
│   ├── apache-xml/
│   │   └── Android.bp.patch
│   ├── bouncycastle/
│   │   └── Android.bp.patch
│   ├── okhttp/
│   │   └── Android.bp.patch
│   ├── selinux/libselinux/
│   │   └── exported.map.txt.patch
│   └── sqlite/dist/sqlite-autoconf-3500600/
│       └── sqlite3.c.patch
├── frameworks/
│   ├── av/media/
│   │   ├── libmedia/
│   │   │   └── IMediaDeathNotifier.cpp.patch
│   │   ├── libstagefright/
│   │   │   ├── Android.bp.patch
│   │   │   ├── MediaCodec.cpp.patch
│   │   │   ├── MediaCodecList.cpp.patch
│   │   │   └── include/media/stagefright/
│   │   │       ├── CodecBase.h.patch
│   │   │       └── MediaCodec.h.patch
│   │   └── ndk/
│   │       └── NdkMediaCodec.cpp.patch
│   ├── base/
│   │   ├── cmds/app_process/
│   │   │   ├── Android.bp.patch
│   │   │   └── app_main.cpp.patch
│   │   ├── core/
│   │   │   ├── java/
│   │   │   │   ├── android/
│   │   │   │   │   ├── app/
│   │   │   │   │   │   ├── ActivityManager.java.patch
│   │   │   │   │   │   ├── ActivityTaskManager.java.patch
│   │   │   │   │   │   └── ActivityThread.java.patch
│   │   │   │   │   ├── view/
│   │   │   │   │   │   ├── ViewRootImpl.java.patch
│   │   │   │   │   │   ├── WindowManager.java.patch
│   │   │   │   │   │   └── WindowManagerGlobal.java.patch
│   │   │   │   │   └── webkit/
│   │   │   │   │       ├── WebViewDelegate.java.patch
│   │   │   │   │       └── WebViewFactory.java.patch
│   │   │   │   └── com/android/internal/os/
│   │   │   │       ├── ZygoteConnection.java.patch
│   │   │   │       └── ZygoteServer.java.patch
│   │   │   ├── jni/
│   │   │   │   ├── Android.bp.patch
│   │   │   │   ├── android_content_res_ApkAssets.cpp.patch
│   │   │   │   ├── android_graphics_SurfaceTexture.cpp.patch
│   │   │   │   ├── android_opengl_EGL14.cpp.patch
│   │   │   │   ├── android_view_Surface.cpp.patch
│   │   │   │   ├── android_view_SurfaceControl.cpp.patch
│   │   │   │   ├── android_view_TextureView.cpp.patch
│   │   │   │   ├── com_android_internal_os_Zygote.cpp.patch
│   │   │   │   ├── com_google_android_gles_jni_EGLImpl.cpp.patch
│   │   │   │   ├── fd_utils.cpp.patch
│   │   │   │   └── include/android_runtime/
│   │   │   │       └── android_graphics_SurfaceTexture.h.patch
│   │   │   └── res/res/values/
│   │   │       └── dimens.xml.patch
│   │   ├── libs/hwui/
│   │   │   ├── Android.bp.patch
│   │   │   ├── DeferredLayerUpdater.cpp.patch
│   │   │   ├── DeferredLayerUpdater.h.patch
│   │   │   ├── jni/
│   │   │   │   ├── android_graphics_HardwareRenderer.cpp.patch
│   │   │   │   └── android_graphics_TextureLayer.cpp.patch
│   │   │   └── renderthread/
│   │   │       ├── ReliableSurface.cpp.patch
│   │   │       └── RenderThread.cpp.patch
│   │   ├── media/jni/
│   │   │   ├── android_media_MediaCodec.cpp.patch
│   │   │   └── android_media_MediaCodec.h.patch
│   │   └── native/android/
│   │       └── looper.cpp.patch
│   └── native/opengl/libs/
│       ├── Android.bp.patch
│       └── EGL/
│           └── Loader.cpp.patch
├── libcore/
│   └── JavaLibrary.bp.patch
├── libnativehelper/
│   └── libnativehelper.map.txt.patch
└── system/
    ├── core/
    │   ├── debuggerd/
    │   │   ├── Android.bp.patch
    │   │   ├── handler/
    │   │   │   └── debuggerd_handler.cpp.patch
    │   │   └── tombstoned/
    │   │       └── tombstoned_client.cpp.patch
    │   └── libcutils/
    │       ├── Android.bp.patch
    │       ├── ashmem-dev.cpp.patch
    │       └── trace-dev.inc.patch
    └── logging/liblog/
        ├── Android.bp.patch
        ├── liblog.map.txt.patch
        └── logger_write.cpp.patch

FILE NOTES (same order as the tree)
----------------------------------
art/runtime/class_linker.cc.patch
    [2 hunks; ART] Diagnostic (OH_PROBE switch): name the class when a static initializer dies on a missing boot class.
art/runtime/jit/jit_memory_region.cc.patch
    [3 hunks; ART] Probe whether a file-backed executable mapping is allowed before the dual-view JIT code cache relies on it.
art/runtime/runtime_android.cc.patch
    [1 hunk; ART] Path adaptation: the Bionic-world system root is /system/android (ANDROID_ROOT).
bionic/libc/bionic/system_property_api.cpp.patch
    [2 hunks; BR] Restore __system_property_set_filename() so the property area can live where the OH appspawn domain may write.
bionic/libc/system_properties/system_properties.cpp.patch
    [1 hunk; BR] InitContexts() probes that same area instead of /dev/__properties__.
bionic/linker/linker.cpp.patch
    [4 hunks; BR] Namespace config under /system/android/etc (/system/etc belongs to the OH rootfs);
    absolute-path dlopen of /system/lib64/{libc,libm,libdl,libOpenSLES}.so (and the runtime-APEX bionic
    paths) opens the /system/android/lib64 copy instead of OH's musl library (R-AOSP-009).
external/apache-xml/Android.bp.patch
    [1 hunk; A2C] //apex_available:platform.
external/bouncycastle/Android.bp.patch
    [1 hunk; A2C] //apex_available:platform.
external/okhttp/Android.bp.patch
    [1 hunk; A2C] //apex_available:platform.
external/selinux/libselinux/exported.map.txt.patch
    [1 hunk; A2C] Export the symbols the OH hap-domain restorecon port (oh-shim/appsec) links against.
external/sqlite/dist/sqlite-autoconf-3500600/sqlite3.c.patch
    [1 hunk; A2C] Disable the ancestor symlink walk in unixFullPathname (lstat /data/app hits an SELinux getattr gap -> SQLITE_CANTOPEN). Re-target if RELEASE_PACKAGE_LIBSQLITE3 changes.
frameworks/av/media/libmedia/IMediaDeathNotifier.cpp.patch
    [2 hunks; A2C] Bounded wait instead of waitForService() (no media.player service on OH).
frameworks/av/media/libstagefright/Android.bp.patch
    [2 hunks; A2C] Add oh_codec.cpp + oh_mediacodec_list_builder.cpp (video decode design).
frameworks/av/media/libstagefright/MediaCodec.cpp.patch
    [7 hunks; A2C] GetCodecBase -> OhCodec for owner "oh.av_codec"; adapter-owned output window.
frameworks/av/media/libstagefright/MediaCodecList.cpp.patch
    [2 hunks; A2C] GetBuilders() returns the OH builder alone when the adapter bridge is loaded.
frameworks/av/media/libstagefright/include/media/stagefright/CodecBase.h.patch
    [2 hunks; A2C] Companion of MediaCodec.cpp.patch.
frameworks/av/media/libstagefright/include/media/stagefright/MediaCodec.h.patch
    [2 hunks; A2C] setOhWindow / "oh-native-window" entry.
frameworks/av/media/ndk/NdkMediaCodec.cpp.patch
    [3 hunks; A2C] Route adapter windows in the two (Surface*)window casts.
frameworks/base/cmds/app_process/Android.bp.patch
    [1 hunk; ZX] zygote-x: property_info trie generator for its own property area.
frameworks/base/cmds/app_process/app_main.cpp.patch
    [2 hunks; ZX] zygote-x bootstrap: seed the environment, bridge the init-provided sockets.
frameworks/base/core/java/android/app/ActivityManager.java.patch
    [1 hunk; FWK] IActivityManager singleton -> adapter via OHEnvironment (system class loader).
frameworks/base/core/java/android/app/ActivityTaskManager.java.patch
    [1 hunk; FWK] Same for IActivityTaskManager.
frameworks/base/core/java/android/app/ActivityThread.java.patch
    [1 hunk; FWK] Same OHEnvironment factory path inside ActivityThread.
frameworks/base/core/java/android/view/ViewRootImpl.java.patch
    [2 hunks; FWK] surfaceInsets -> OH window shadow parameters (with WindowManager.java.patch).
frameworks/base/core/java/android/view/WindowManager.java.patch
    [1 hunk; FWK] LayoutParams.ohSurfaceInsets side field.
frameworks/base/core/java/android/view/WindowManagerGlobal.java.patch
    [2 hunks; FWK] IWindowManager / IWindowSession -> adapters.
frameworks/base/core/java/android/webkit/WebViewDelegate.java.patch
    [1 hunk; FWK] isMultiProcessEnabled() -> WebViewUpdateServiceAdapter (WV-2 experiment switch; unset = AOSP true).
frameworks/base/core/java/android/webkit/WebViewFactory.java.patch
    [1 hunk; FWK] getUpdateServiceUnchecked() -> WebViewUpdateServiceAdapter (in-process).
frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java.patch
    [1 hunk; FWK] SYSTEM_UID caller check -> overridable isTrustedPeer() (AOSP 17; the caller is OH AMS).
frameworks/base/core/java/com/android/internal/os/ZygoteServer.java.patch
    [2 hunks; FWK] zygote-x: OH spawn requests; close a refused connection instead of dying.
frameworks/base/core/jni/Android.bp.patch
    [4 hunks; ZX] oh_os_Zygote.cpp into libandroid_runtime; liboh_kit_appsec prebuilt.
frameworks/base/core/jni/android_content_res_ApkAssets.cpp.patch
    [3 hunks; A2C] framework-res.apk path -> /system/android/framework.
frameworks/base/core/jni/android_graphics_SurfaceTexture.cpp.patch
    [10 hunks; A2C] SurfaceTexture backed by OH_NativeImage.
frameworks/base/core/jni/android_opengl_EGL14.cpp.patch
    [4 hunks; A2C] OH-backed SurfaceTexture producer window for EGL14 window surfaces.
frameworks/base/core/jni/android_view_Surface.cpp.patch
    [7 hunks; A2C] Adapter Surface handles via bridge hooks (dlsym); others fall back to AOSP.
frameworks/base/core/jni/android_view_SurfaceControl.cpp.patch
    [89 hunks; A2C] Safety net: 73 generated guards reject adapter handles by name; other handles unchanged.
frameworks/base/core/jni/android_view_TextureView.cpp.patch
    [1 hunk; A2C] OH-backed SurfaceTexture producer window.
frameworks/base/core/jni/com_android_internal_os_Zygote.cpp.patch
    [10 hunks; A2C] OhGetControlSocket fallback (/dev/unix/socket/...) + child specialization hooks.
frameworks/base/core/jni/com_google_android_gles_jni_EGLImpl.cpp.patch
    [1 hunk; A2C] OH-backed SurfaceTexture producer window for the legacy EGL binding.
frameworks/base/core/jni/fd_utils.cpp.patch
    [3 hunks; A2C] Diagnostic: errno + readlink target when the fork aborts on a descriptor.
frameworks/base/core/jni/include/android_runtime/android_graphics_SurfaceTexture.h.patch
    [2 hunks; A2C] Producer window of an adapter-backed SurfaceTexture.
frameworks/base/core/res/res/values/dimens.xml.patch
    [2 hunks; FWK] status_bar_height 24dp -> 48dp (= the real 72 px OH status bar at 240 dpi).
frameworks/base/libs/hwui/Android.bp.patch
    [1 hunk; A2C] Add oh_hwui_adisplay.cpp.
frameworks/base/libs/hwui/DeferredLayerUpdater.cpp.patch
    [6 hunks; A2C] OH_NativeImage path for TextureView layers.
frameworks/base/libs/hwui/DeferredLayerUpdater.h.patch
    [2 hunks; A2C] Same.
frameworks/base/libs/hwui/jni/android_graphics_HardwareRenderer.cpp.patch
    [5 hunks; A2C] Adapter SurfaceControl / BLASTBufferQueue / Transaction handles (BBQ B-1).
frameworks/base/libs/hwui/jni/android_graphics_TextureLayer.cpp.patch
    [2 hunks; A2C] OhSurfaceTexture* in mSurfaceTexture.
frameworks/base/libs/hwui/renderthread/ReliableSurface.cpp.patch
    [1 hunk; A2C] Do not install the AOSP-private ANativeWindow interceptors.
frameworks/base/libs/hwui/renderthread/RenderThread.cpp.patch
    [2 hunks; A2C] DummyVsyncSource with a real frame deadline.
frameworks/base/media/jni/android_media_MediaCodec.cpp.patch
    [5 hunks; A2C] Java Surface -> adapter window at configure / setOutputSurface.
frameworks/base/media/jni/android_media_MediaCodec.h.patch
    [2 hunks; A2C] Same.
frameworks/base/native/android/looper.cpp.patch
    [3 hunks; A2C] Drop IPCThreadState::flushCommands.
frameworks/native/opengl/libs/Android.bp.patch
    [1 hunk; A2C] EGL wrapper directory under /system/android.
frameworks/native/opengl/libs/EGL/Loader.cpp.patch
    [2 hunks; A2C] GLES driver from the Bionic-world EGL directory, not /vendor (checked by restore_after_sync.sh P4.2).
libcore/JavaLibrary.bp.patch
    [2 hunks; A2C] //apex_available:platform.
libnativehelper/libnativehelper.map.txt.patch
    [1 hunk; A2C] Tag the AFileDescriptor_* (LIBNATIVEHELPER_S) symbols for libicu_jni linking.
system/core/debuggerd/Android.bp.patch
    [2 hunks; A2C] Add tombstoned/oh_faultlog_sink.cpp.
system/core/debuggerd/handler/debuggerd_handler.cpp.patch
    [1 hunk; A2C] crash_dump path in the Bionic-world bin directory.
system/core/debuggerd/tombstoned/tombstoned_client.cpp.patch
    [3 hunks; A2C] Output bridge to OH faultloggerd (there is no tombstoned).
system/core/libcutils/Android.bp.patch
    [1 hunk; BR] Add the OH parameter gate to libcutils.
system/core/libcutils/ashmem-dev.cpp.patch
    [2 hunks; A2C] Bare /dev/ashmem (boot_id is not readable from the appspawn domain; OH opens the same node).
system/core/libcutils/trace-dev.inc.patch
    [3 hunks; BR] atrace tags / serial from the OH parameter gate (hitrace switches AOSP ATRACE_*).
system/logging/liblog/Android.bp.patch
    [2 hunks; BR] Impersonating liblog: hilog transport.
system/logging/liblog/liblog.map.txt.patch
    [1 hunk; BR] Export oh_adapter_probe_on (LIBLOG_OH).
system/logging/liblog/logger_write.cpp.patch
    [4 hunks; BR] __android_log_logd_logger -> the hilog write end (ART LOG/CHECK reach hilog).

RETIRED
-------
Retired patches are no longer kept in this directory.  The six that were under
src/aosp_patches/retired/ moved on 2026-11-13 to bkup/ab_20261113_aospatch_retired/
(ECS: ~/bkup/ab_20261113_aospatch_retired/):
  bionic/libc/bionic/pthread_create.cpp.patch          retired 2026-11-09 (R-AOSP-002)
  build_patches/external_conscrypt.patch               retired 2026-11-09 (R-068)
  build_patches/modules_Bluetooth.patch                retired 2026-11-09 (R-068)
  build_patches/modules_Connectivity.patch             retired 2026-11-09 (R-068)
  build_patches/modules_SdkExtensions.patch            retired 2026-11-09 (R-068)
  packages/providers/MediaProvider/apex/framework/Android.bp.patch  retired 2026-11-09 (R-068)
The empty build_patches/ directory was removed the same day; setup_aosp_build_tree.sh
no longer has a build-patch step.

Earlier retirements recorded in the owning scripts' comments (files deleted):
  2026-08-06  external/lzma/Android.bp.patch (target block absent; never applied)
  2026-08-18  frameworks/base/core/jni/AndroidRuntime.cpp.patch (diagnostic probe)
  2026-11-02  frameworks/base/Android.bp, api/Android.bp, api/StubLibraries.bp
              (AOSP 14 build-tree workarounds, R-008)
  2026-11-02  frameworks/base/core/jni/android_util_Process.cpp (R-010),
              MotionEvent <sstream> include (R-010), NativeAllocationRegistry null
              guard (R-007), hwui DeviceInfo.cpp diagnostic (R-011),
              View.java touch probe (R-009), bionic contexts_serialized.cpp (R-004)
  2026-06-30  frameworks/base/native/android/input.cpp.patch (AInputQueue restored)
