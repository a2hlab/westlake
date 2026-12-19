/*
 * apk_manifest_parser.h
 *
 * Parser for AndroidManifest.xml in AXML binary format inside APK files.
 *
 * APK uses Android's binary XML (AXML) format for the manifest, which consists of:
 *   - File header (magic 0x00080003)
 *   - String pool (chunk 0x001C0001): UTF-8/UTF-16 string table
 *   - Resource ID table (chunk 0x00080180): attribute name -> resource ID mapping
 *   - XML elements (chunks 0x00100102/0x00100103): start/end element tags with attributes
 *
 * Phase 1 implementation leverages AOSP's androidfw/ResourceTypes.h (ResXMLParser)
 * which is available on OH as part of the cross-compiled ART runtime.
 */
#ifndef APK_MANIFEST_PARSER_H
#define APK_MANIFEST_PARSER_H

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace oh_adapter {

class ApkManifestParser {
public:
    // ===== Parsed data structures =====

    struct IntentFilterData {
        bool hasUriOrMimeConstraint = false;
        std::vector<std::string> actions;      // <action android:name="...">
        std::vector<std::string> categories;   // <category android:name="...">
        struct UriData {
            std::string scheme;
            std::string host;
            std::string path;
            std::string type;  // mimeType
        };
        std::vector<UriData> dataSpecs;        // <data android:scheme/host/path/mimeType>
    };

    struct ActivityData {
        std::string name;              // Fully-qualified class name (android:name)
        // <activity-alias android:targetActivity="..">. Empty for a real <activity>.
        // When set, this entry is an alias: the launcher/AMS uses `name` as the
        // component, but the actual class to instantiate (and the runtime-behavior
        // fields launchMode/screenOrientation/taskAffinity/theme) come from the
        // target <activity> named here. Mirrors AOSP ActivityInfo.targetActivity.
        std::string targetActivity;    // android:targetActivity (activity-alias only)
        bool isAlias = false;
        std::string processName;       // Raw android:process, before inheritance or expansion.
        bool hasProcessName = false;
        bool targetUnresolved = false;
        std::optional<bool> callerPermissionRequired;
        std::string label;             // android:label
        int32_t launchMode = 0;        // 0=standard, 1=singleTop, 2=singleTask, 3=singleInstance,
                                       // 4=singleInstancePerTask
        int32_t documentLaunchMode = 0;// android:documentLaunchMode: 0=none, 1=intoExisting,
                                       // 2=always, 3=never
        int32_t screenOrientation = -1;// android:screenOrientation
        bool exported = false;         // android:exported
        bool exportedDeclared = false; // explicit android:exported on activity or alias
        // android:enabled.  Defaults to true when the attribute is absent, per
        // Android semantics.  Launcher-entry selection must exclude disabled
        // entries: apps that ship runtime-switchable icons declare several
        // <activity-alias enabled="false"> variants, each carrying a full
        // MAIN+LAUNCHER intent-filter, and only the enabled one is a real entry.
        bool enabled = true;           // android:enabled
        std::string taskAffinity;      // android:taskAffinity
        std::string permission;        // android:permission
        int32_t theme = 0;             // android:theme (resource ID)
        std::vector<IntentFilterData> intentFilters;
        // <activity><meta-data android:name=".." android:value="..">.  OH BMS does
        // not persist activity meta-data; captured here so getActivityInfo can
        // surface android.app.lib_name (NativeActivity boot) / android.app.func_name.
        struct MetaData {
            std::string name;
            std::string value;
        };
        std::vector<MetaData> metaData;
    };

    struct ServiceData {
        std::string name;
        bool exported = false;
        std::string permission;
        std::vector<IntentFilterData> intentFilters;
    };

    struct ReceiverData {
        std::string name;
        bool exported = false;
        std::string permission;
        std::vector<IntentFilterData> intentFilters;
    };

    struct ProviderData {
        std::string name;
        std::string authorities;       // android:authorities (semicolon-separated)
        bool exported = false;
        std::string readPermission;
        std::string writePermission;
        bool grantUriPermissions = false;
        bool multiprocess = false;
        int32_t initOrder = 0;
        std::string processName;       // android:process
    };

    struct PermissionData {
        std::string name;
        int32_t protectionLevel = 0;   // 0=normal, 1=dangerous, 2=signature
    };

    struct ManifestData {
        // <manifest> attributes
        std::string packageName;
        int32_t versionCode = 0;
        std::string versionName;
        int32_t minSdkVersion = 0;
        int32_t targetSdkVersion = 0;
        std::string sharedUserId;
        // Split APK identity (AOSP ApkLiteParseUtils reads these by name on <manifest>):
        // `split` names a split member (empty for the base APK); `configForSplit` names the
        // split a configuration split belongs to (empty = the base); android:isFeatureSplit.
        std::string splitName;
        std::string configForSplit;
        bool isFeatureSplit = false;
        // android:isolatedSplits (base only): splits need their own ClassLoaders/Resources
        // (ApplicationInfo.splitDependencies); android:versionCodeMajor: high 32 bits of the
        // long version code, compared across the members of a set.
        bool isolatedSplits = false;
        int32_t versionCodeMajor = 0;

        // <application> attributes
        std::string appClassName;      // android:name
        std::string appLabel;          // android:label literal (empty when it is a @string ref)
        int32_t appLabelResId = 0;     // android:label as a @string reference (resource ID; 0 if literal/absent)
        int32_t appIcon = 0;           // android:icon (resource ID; 0x01.. = framework, 0x7f.. = app)
        bool appCallerPermissionRequired = false;
        bool splitRequired = false;
        bool filteredComponentMissingExported = false;
        bool appEnabled = true;               // android:enabled on the base <application>
        bool debuggable = false;
        bool extractNativeLibs = true;
        bool useEmbeddedDex = false;   // android:useEmbeddedDex (dexopt filter pinned to verify)
        // P2 (2026-04-30) — fields for AppBindData per ability_manager_ipc_adapter_design §1.1.4
        int32_t appTheme = 0;                  // android:theme on <application>
        std::string appProcessName;            // android:process on <application>
        std::string appComponentFactory;       // android:appComponentFactory
        std::string classLoaderName;           // android:classLoader
        int32_t networkSecurityConfigRes = 0;  // android:networkSecurityConfig
        bool largeHeap = false;                // android:largeHeap
        bool allowBackup = true;               // android:allowBackup
        bool persistent = false;               // android:persistent
        bool hardwareAccelerated = true;       // android:hardwareAccelerated
        std::vector<std::string> sharedLibraryFiles; // <uses-library android:name>
        std::vector<bool> sharedLibraryRequired;     // its android:required (default true), parallel to the above

        // <application><meta-data android:name=".." android:value=".."/> — the
        // application-level meta-data AOSP surfaces via ApplicationInfo.metaData
        // (Bundle).  OH BMS drops these; captured here so getApplicationInfo /
        // the bind-time ApplicationInfo can rebuild the Bundle.  Apps read them
        // through context.getApplicationInfo().metaData.getString/getInt(...)
        // (e.g. bytedance reads "APP_NAME_ENGLISH" for its internal app name).
        // `type` is the raw ResValue.dataType so the Java side can putString /
        // putInt / putBoolean / putFloat exactly like AOSP PackageParser.
        struct AppMetaData {
            std::string name;
            std::string value;   // always the string rendering; Java re-types via `type`
            int32_t     type = 0;  // ResValue::TYPE_* (STRING/INT_DEC/INT_HEX/INT_BOOLEAN/REFERENCE/FLOAT)
        };
        std::vector<AppMetaData> appMetaData;

        // Four component types
        std::vector<ActivityData> activities;
        std::vector<ServiceData> services;
        std::vector<ReceiverData> receivers;
        std::vector<ProviderData> providers;

        // Permissions
        std::vector<std::string> usesPermissions;
        std::vector<PermissionData> permissionDeclarations;
    };

    /**
     * Parse AndroidManifest.xml from an APK file.
     * Extracts the manifest from the APK ZIP, parses the AXML binary format,
     * and populates the ManifestData structure.
     *
     * @param apkPath Path to the APK file
     * @param outData Output parsed manifest data
     * @return true on success, false on parse error
     */
    static bool Parse(const std::string& apkPath, ManifestData& outData);

private:
    /**
     * Parse AXML binary data into ManifestData.
     * Uses AOSP ResXMLParser for chunk-level parsing.
     */
    static bool ParseAXML(const uint8_t* data, size_t size, ManifestData& outData);

    /**
     * Resolve a potentially relative class name to fully-qualified form.
     * e.g. ".MainActivity" with package "com.example" -> "com.example.MainActivity"
     */
    static std::string ResolveClassName(const std::string& name,
                                         const std::string& packageName);
};

}  // namespace oh_adapter

#endif  // APK_MANIFEST_PARSER_H
