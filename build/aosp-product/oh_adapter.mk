#
# Minimal AOSP product for Android-OH Adapter Project
# Only includes App runtime components (no system_server, no system apps)
#

# Westlake v2 userspace is 64-bit arm64 only: no 32-bit secondary arch.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)

PRODUCT_NAME := oh_adapter
# Must match the device/adapter/oh_adapter/ directory name, otherwise
# board_config.mk picks another device's BoardConfig.mk (U-001).
PRODUCT_DEVICE := oh_adapter
PRODUCT_BRAND := Android
PRODUCT_MODEL := OH Adapter Runtime
PRODUCT_MANUFACTURER := Adapter

# Minimal product settings
PRODUCT_PROPERTY_OVERRIDES += \
    ro.build.display.id=oh_adapter-eng

# Only the App runtime packages we need
PRODUCT_PACKAGES += \
    framework-minus-apex \
    framework-res \
    libandroid_runtime

# Exclude the debug ART APEX: its gtests collide with the platform variants
# on data/nativetest install paths.
PRODUCT_ART_TARGET_INCLUDE_DEBUG_BUILD := false

# dex2oat is a HOST tool here (boot image generation runs on the build server).
PRODUCT_HOST_PACKAGES += dex2oat

# Product aconfig overrides on top of cp2a (release/): use_client_surface and
# always_seq_id_layout DISABLED, so ViewRootImpl keeps IWindowSession.relayout
# with the adapter-owned window surface.  Legacy item: revisit -> ENABLED
# (R-023, Window_Lifecycle design AOSP 17 section).
PRODUCT_RELEASE_CONFIG_MAPS += device/adapter/oh_adapter/release/release_config_map.textproto

# WebView provider APK (external/chromium-webview, module "webview").  Its
# webview_app_import picks <version>/<arch>/webview.apk from the Soong config
# variable webview/release_package_webview_version.  AOSP sets that variable in
# build/make/target/product/build_variables.mk, which only base_system.mk /
# module_common.mk / sdk.mk include -- this minimal product inherits none of
# them, so the module had no apk and no build rules.  Same line as
# build_variables.mk, without pulling in the whole base system.
$(call soong_config_set, webview, release_package_webview_version, $(RELEASE_PACKAGE_WEBVIEW_VERSION))
PRODUCT_PACKAGES += webview

# OTA certificate store /system/etc/security/otacerts.zip (module "otacerts").
# Stock AOSP lists it in base_system.mk, which this minimal product does not
# inherit; apps test for the file (cyberkatze iroot "OverTheAirCertificates"
# reports root when it is missing: Manulife REF10007).  Content: the stock
# default dev certificate (no PRODUCT_DEFAULT_DEV_CERTIFICATE here, so the AOSP
# test key).  Built by build_aosp_fwk.sh --group=otacerts (R-AOSP-011).
PRODUCT_PACKAGES += otacerts
