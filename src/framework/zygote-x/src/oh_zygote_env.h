/*
 * Copyright (c) 2026 adapter project
 *
 * The environment AOSP's init hands its zygote, with this layout's values: one source of truth for
 * oh_zygote_bootstrap.cpp (seedEnvironment, in-process) and oh_zygote_launcher.cpp (the envp on
 * zygote-x's initial exec stack, B′).  Design: anti-virt-scan/phase2/k3k5 zygote-env-phase2-design.md.
 */
#ifndef OH_ZYGOTE_ENV_H
#define OH_ZYGOTE_ENV_H

namespace oh_zygote_env {

/*
 * BOOTCLASSPATH: the boot class path, in boot image order (see oh_zygote_bootstrap.cpp, before
 * seedEnvironment, for the ordering rules that are not free to change).
 */
inline constexpr char kBootClasspath[] =
    "/system/android/framework/core-oj.jar:"
    "/system/android/framework/core-libart.jar:"
    "/system/android/framework/core-icu4j.jar:"
    "/system/android/framework/okhttp.jar:"
    "/system/android/framework/bouncycastle.jar:"
    "/system/android/framework/apache-xml.jar:"
    "/system/android/framework/conscrypt.jar:"
    "/system/android/framework/adapter-mainline-stubs.jar:"
    "/system/android/framework/framework-connectivity.jar:"
    "/system/android/framework/framework-connectivity-t.jar:"
    "/system/android/framework/framework-mediaprovider.jar:"
    "/system/android/framework/framework-graphics.jar:"
    "/system/android/framework/framework-sdkextensions.jar:"
    "/system/android/framework/framework.jar:"
    "/system/android/framework/framework-bluetooth.jar:"
    "/system/android/framework/framework-location.jar:"
    "/system/android/framework/framework-ondeviceintelligence-platform.jar:"
    "/system/android/framework/framework-configinfrastructure.jar:"
    "/system/android/framework/framework-conscrypt-nsc.jar:"
    "/system/android/framework/framework-nfc.jar:"
    "/system/android/framework/framework-profiling.jar:"
    "/system/android/framework/framework-telecom.jar:"
    "/system/android/framework/framework-telephony.jar:"
    "/system/android/framework/framework-connectivity-b.jar:"
    "/system/android/framework/framework-tethering.jar:"
    "/system/android/framework/framework-webapp.jar:"
    "/system/android/framework/framework-permission-s.jar:"
    "/system/android/framework/framework-sdksandbox.jar:"
    "/system/android/framework/framework-wifi.jar:"
    "/system/android/framework/ext.jar:"
    "/system/android/framework/oh-adapter-framework.jar";

/* DEX2OATBOOTCLASSPATH: the prefix of kBootClasspath compiled into the boot image (ART's contract). */
inline constexpr char kDex2oatBootClasspath[] =
    "/system/android/framework/core-oj.jar:"
    "/system/android/framework/core-libart.jar:"
    "/system/android/framework/core-icu4j.jar:"
    "/system/android/framework/okhttp.jar:"
    "/system/android/framework/bouncycastle.jar:"
    "/system/android/framework/apache-xml.jar:"
    "/system/android/framework/conscrypt.jar:"
    "/system/android/framework/adapter-mainline-stubs.jar:"
    "/system/android/framework/framework-connectivity.jar:"
    "/system/android/framework/framework-connectivity-t.jar:"
    "/system/android/framework/framework-mediaprovider.jar:"
    "/system/android/framework/framework-graphics.jar:"
    "/system/android/framework/framework-sdkextensions.jar:"
    "/system/android/framework/framework.jar";

/* Android world root on an OH filesystem. */
inline constexpr char kAndroidRoot[] = "/system/android";
inline constexpr char kBootImage[] = "/system/android/framework/boot.art";
inline constexpr char kIcuData[] = "/system/android/etc/icu";

struct Var {
    const char* name;
    const char* value;
};

/*
 * PATH: AOSP init sets it first (first_stage_init.cpp:348-349); this layout's binaries, OH's
 * /system/bin first (R-ADP-105).
 */
inline constexpr Var kPath = {"PATH", "/system/bin:/system/android/bin"};

/* AOSP system/core/rootdir/init.environ.rc.in:3-12, in its order, with this layout's values. */
inline constexpr Var kInitEnvironExports[] = {
    {"ANDROID_BOOTLOGO", "1"},
    {"ANDROID_ROOT", kAndroidRoot},
    {"ANDROID_ASSETS", "/system/android/app"},
    {"ANDROID_DATA", "/data"},
    {"ANDROID_STORAGE", "/storage"},
    {"ANDROID_ART_ROOT", kAndroidRoot},
    {"ANDROID_I18N_ROOT", kAndroidRoot},
    {"ANDROID_TZDATA_ROOT", kAndroidRoot},
    {"EXTERNAL_STORAGE", "/sdcard"},
    {"ASEC_MOUNTPOINT", "/mnt/asec"},
};

/*
 * DOWNLOAD_CACHE (AOSP init.rc:431) is OH init's own export with AOSP's value (board read C641):
 * passed through, never set by zygote-x.
 */
inline constexpr char kDownloadCache[] = "DOWNLOAD_CACHE";

/*
 * derive_classpath.cpp:221-224 exports, in its order.  [PARTIAL] the two system-server classpaths are
 * "" here: no system_server, OH provides the system services.
 */
inline constexpr Var kClasspathExports[] = {
    {"BOOTCLASSPATH", kBootClasspath},
    {"DEX2OATBOOTCLASSPATH", kDex2oatBootClasspath},
    {"SYSTEMSERVERCLASSPATH", ""},
    {"STANDALONE_SYSTEMSERVER_JARS", ""},
};

/* This service's own vars, in the slot of AOSP's service setenv (init/service.cpp:552-559). */
inline constexpr Var kServiceVars[] = {
    {"ANDROID_BOOT_IMAGE", kBootImage},
    {"ICU_DATA", kIcuData},
};

/*
 * OH init publishes each cfg socket as OHOS_SOCKET_<name>=<fd>; AOSP's zygote looks for
 * ANDROID_SOCKET_<name> (Zygote.java:263, android_get_control_socket).  In zygote.cfg's socket order,
 * which is AOSP init.zygote64.rc's.
 */
struct SocketBridge {
    const char* ohEnv;
    const char* androidEnv;
};
inline constexpr SocketBridge kSocketBridges[] = {
    {"OHOS_SOCKET_Zygote", "ANDROID_SOCKET_zygote"},
    {"OHOS_SOCKET_UsapPoolPrimary", "ANDROID_SOCKET_usap_pool_primary"},
};

}  // namespace oh_zygote_env

#endif  // OH_ZYGOTE_ENV_H
