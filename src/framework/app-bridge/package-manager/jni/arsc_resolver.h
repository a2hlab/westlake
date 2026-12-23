/*
 * arsc_resolver.h
 *
 * Minimal Android resources.arsc (ResTable) resolver.
 *
 * Maps a resource ID (such as the value of android:icon) to the best raster
 * file path inside an APK, so the APK installer can extract the *correct*
 * launcher icon instead of blindly grepping for a file literally named
 * "ic_launcher". See doc/helloworld_icon_diff_analysis.html for the root cause
 * this addresses.
 */
#ifndef OH_ADAPTER_ARSC_RESOLVER_H
#define OH_ADAPTER_ARSC_RESOLVER_H

#include <cstdint>
#include <string>
#include <vector>

namespace oh_adapter {

// Resolve a resource ID to a file path inside the given APK's resources.arsc.
//
//   apkPath     APK whose resources.arsc holds the entry. For framework
//               references (package id 0x01) pass framework-res.apk; for app
//               resources (package id 0x7f) pass the app APK itself.
//   resId       e.g. 0x0108009b (@android:drawable/ic_dialog_info) or
//               0x7f020000 (@mipmap/ic_launcher).
//   outFilePath On success, the zip entry name, e.g.
//               "res/drawable-xhdpi-v4/ic_dialog_info.png".
//
// Picks the highest-density, non-XML (raster) candidate among all config
// variants. Handles sparse / offset16 / dense entry-offset encodings and
// multiple ResTable_package chunks sharing the same package id.
//
// Returns true on success. Returns false (and leaves outFilePath untouched)
// when the arsc cannot be read/parsed, the id is absent, or the entry only has
// XML/complex values.
bool ResolveResourceIdToFile(const std::string& apkPath, uint32_t resId,
                             std::string& outFilePath);

// Resolve a resource ID to its string VALUE inside the given APK's
// resources.arsc — e.g. android:label="@string/app_name" (0x7f0e0001) ->
// "Gallery". Same package routing as ResolveResourceIdToFile (pkg id 0x01 ->
// framework-res.apk, 0x7f -> the app APK).
//
// Picks the first matching string entry (the default config variant restool
// emits first; locale overrides are ignored — the base label is wanted).
//
// Returns true on success. Returns false (leaving outValue untouched) when the
// arsc cannot be read/parsed, the id is absent, or the entry is not a string.
bool ResolveResourceIdToString(const std::string& apkPath, uint32_t resId,
                               std::string& outValue);

enum class ArscStringScanStatus {
    kAbsent,              // valid APK/arsc (or no resources.arsc entry), resId not defined here
    kResolvedAllStrings,  // every config variant of resId resolved cleanly to a string
    kError,               // corrupt ZIP/arsc, complex/non-string value, or invalid reference
};

// Exhaustively resolve `resId` across EVERY ResTable_type config variant
// (all locales, densities, qualifiers) in `apkPath`'s resources.arsc.
// Follows RES_VALUE_TYPE_REFERENCE chains up to 8 hops within the same table.
// Fails closed (kError) on corrupt arsc, complex/non-string entries, or cycles.
ArscStringScanStatus ResolveAllResourceStringsForId(
    const std::string& apkPath, uint32_t resId, std::vector<std::string>& outValues);

// ---- Starting window (splash) theme resolution ------------------------------
//
// Android decides the starting window from the Activity theme at launch time
// (ActivityRecord.validateStartingWindowTheme + WM Shell
// SplashscreenContentDrawer).  OH bakes the starting page into the bundle
// record at install time, so the same rules are evaluated here, once per
// Activity, against the APK's resources.arsc and the device framework-res.apk.
// Design: doc/design/core-service/starting_window_adapter_design.html ch6.
//
// Location of the framework resources on the device (pkg id 0x01 references).
constexpr const char* kFrameworkResApkPath = "/system/android/framework/framework-res.apk";

struct SplashSpec {
    // validateStartingWindowTheme: false when the theme is translucent,
    // floating, shows wallpaper, disables the preview, or is 0.
    bool show = true;
    // peekWindowBGColor: windowSplashScreenBackground, else the colour of
    // windowBackground, else the system default (#FFFFFF).  Always opaque.
    uint32_t bgColor = 0xFFFFFFFFu;
    // windowSplashScreenBehavior == icon_preferred (forces the icon style even
    // when the launch comes from another Activity of the app).
    bool iconPreferred = false;
    // Zip entry of a raster windowSplashScreenAnimatedIcon ("res/.../x.png");
    // empty means "use the application icon", as Android does.
    std::string iconEntryPath;
    // True when the theme chain was actually resolved; false when every field
    // holds the Android default because the tables could not be read.
    bool resolved = false;
};

// Evaluate the starting-window rules for one Activity.
//
//   apkPath    the app APK (pkg 0x7f); framework references are followed into
//              kFrameworkResApkPath.
//   themeId    ActivityInfo.theme (activity theme, else application theme); 0
//              selects Android's default (Theme / Theme.Holo by targetSdk).
//   targetSdk  applicationInfo.targetSdkVersion, for the default theme choice.
//
// Never throws and never leaves `out` unset: on any failure `out` carries the
// same defaults Android falls back to and the function returns false.  Reads
// only; tables are cached per process by path.
bool ResolveSplashSpec(const std::string& apkPath, uint32_t themeId, int32_t targetSdk,
                       SplashSpec& out);

}  // namespace oh_adapter

#endif  // OH_ADAPTER_ARSC_RESOLVER_H
