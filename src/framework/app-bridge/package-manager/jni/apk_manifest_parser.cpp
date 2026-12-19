/*
 * apk_manifest_parser.cpp
 *
 * Parser for AndroidManifest.xml in AXML binary format inside APK files.
 *
 * Uses adapter-internal AxmlParser (no libandroidfw dependency). See
 * axml_parser.h for scope limits. The APK is opened as a ZIP archive using
 * minizip/unzip.h (statically baked into libapk_installer.so).
 */
#include "apk_manifest_parser.h"
#include <algorithm>
#include <string_view>
#include "axml_parser.h"

#include <cstring>
#include <memory>
#include "apk_read_view.h"  // minizip (statically compiled into libapk_installer.so)

#include "hilog/log.h"

#define LOG_TAG "ApkManifestParser"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

namespace {



// Android resource IDs for manifest attributes (from frameworks/base/core/res/res/values/public-final.xml)
constexpr uint32_t ATTR_NAME              = 0x01010003;
constexpr uint32_t ATTR_VALUE             = 0x01010024;  // android:value (<meta-data>)
constexpr uint32_t ATTR_LABEL             = 0x01010001;
constexpr uint32_t ATTR_ICON              = 0x01010002;
constexpr uint32_t ATTR_VERSION_CODE      = 0x0101021b;
constexpr uint32_t ATTR_VERSION_NAME      = 0x0101021c;
constexpr uint32_t ATTR_MIN_SDK_VERSION   = 0x0101020c;
constexpr uint32_t ATTR_TARGET_SDK_VERSION = 0x01010270;
constexpr uint32_t ATTR_SHARED_USER_ID    = 0x0101000b;  // android:sharedUserId (0x01010005 is allowClearUserData)
constexpr uint32_t ATTR_DEBUGGABLE        = 0x0101000f;
constexpr uint32_t ATTR_SPLIT_REQUIRED    = 0x01010591;
constexpr uint32_t ATTR_REQUIRED_SPLIT_TYPES = 0x0101064e;
constexpr uint32_t ATTR_EXPORTED          = 0x01010010;
constexpr uint32_t ATTR_ENABLED           = 0x0101000e;
constexpr uint32_t ATTR_LAUNCH_MODE       = 0x0101001d;
constexpr uint32_t ATTR_DOCUMENT_LAUNCH_MODE = 0x01010445;  // android:documentLaunchMode
constexpr uint32_t ATTR_SCREEN_ORIENTATION = 0x0101001e;
constexpr uint32_t ATTR_PERMISSION        = 0x01010006;
constexpr uint32_t ATTR_FEATURE_FLAG      = 0x0101068c;
constexpr uint32_t ATTR_TASK_AFFINITY     = 0x01010012;
constexpr uint32_t ATTR_THEME             = 0x01010000;
constexpr uint32_t ATTR_TARGET_ACTIVITY   = 0x01010202;  // android:targetActivity (activity-alias)
constexpr uint32_t ATTR_AUTHORITIES       = 0x01010018;
constexpr uint32_t ATTR_READ_PERMISSION   = 0x01010007;
constexpr uint32_t ATTR_WRITE_PERMISSION  = 0x01010008;
constexpr uint32_t ATTR_SCHEME            = 0x01010027;  // <data android:scheme> (0x010100c7 is topDark)
constexpr uint32_t ATTR_HOST              = 0x01010028;  // <data android:host> (0x010100c8 is centerDark)
constexpr uint32_t ATTR_PATH              = 0x0101002a;  // <data android:path> (0x010100c9 is bottomDark)
constexpr uint32_t ATTR_MIME_TYPE         = 0x01010026;
constexpr uint32_t ATTR_EXTRACT_NATIVE_LIBS = 0x010104ea;
constexpr uint32_t ATTR_USE_EMBEDDED_DEX   = 0x0101059e;  // android:useEmbeddedDex (public-final.xml)
constexpr uint32_t ATTR_PROTECTION_LEVEL  = 0x01010009;
// P2 (2026-04-30) — Application + Provider extras for AppBindData per
// ability_manager_ipc_adapter_design §1.1.4
constexpr uint32_t ATTR_PROCESS                  = 0x01010011;  // android:process
constexpr uint32_t ATTR_LARGE_HEAP               = 0x0101035a;  // android:largeHeap (0x0101023a is verticalCorrection)
constexpr uint32_t ATTR_ALLOW_BACKUP             = 0x01010280;  // android:allowBackup
constexpr uint32_t ATTR_PERSISTENT               = 0x0101000d;  // android:persistent
constexpr uint32_t ATTR_HW_ACCELERATED           = 0x010102d3;  // android:hardwareAccelerated
constexpr uint32_t ATTR_APP_COMPONENT_FACTORY    = 0x0101057a;  // android:appComponentFactory
constexpr uint32_t ATTR_CLASS_LOADER             = 0x0101056b;  // android:classLoader (0x01010512 is endX)
constexpr uint32_t ATTR_NETWORK_SECURITY_CONFIG  = 0x01010527;  // android:networkSecurityConfig
constexpr uint32_t ATTR_GRANT_URI_PERMISSIONS    = 0x0101001b;  // android:grantUriPermissions
constexpr uint32_t ATTR_MULTIPROCESS             = 0x01010013;  // android:multiprocess
constexpr uint32_t ATTR_INIT_ORDER               = 0x0101001a;  // android:initOrder
constexpr uint32_t ATTR_USES_LIBRARY_NAME        = 0x01010003;  // <uses-library android:name> (same as ATTR_NAME)
constexpr uint32_t ATTR_REQUIRED                 = 0x0101028e;  // <uses-library android:required> (public-final.xml)

// Helper to get string attribute (UTF-8 already from AxmlParser).
std::string GetStringAttr(const AxmlParser& parser, size_t attrIndex) {
    size_t len = 0;
    const char* s = parser.getAttributeStringValue(attrIndex, &len);
    if (s != nullptr && len > 0) return std::string(s, len);
    return "";
}

// Helper to get int attribute.
int32_t GetIntAttr(const AxmlParser& parser, size_t attrIndex, int32_t defValue) {
    ResValue value;
    if (parser.getAttributeValue(attrIndex, &value) >= 0) {
        if (value.dataType == ResValue::TYPE_INT_DEC ||
            value.dataType == ResValue::TYPE_INT_HEX) {
            return static_cast<int32_t>(value.data);
        }
    }
    return defValue;
}

// Helper to get a resource-reference attribute (e.g. android:icon, android:theme).
// References carry the resource ID in `data` with dataType TYPE_REFERENCE; some
// toolchains may also inline it as an int, so accept those too.
uint32_t GetRefAttr(const AxmlParser& parser, size_t attrIndex, uint32_t defValue) {
    ResValue value;
    if (parser.getAttributeValue(attrIndex, &value) >= 0) {
        if (value.dataType == ResValue::TYPE_REFERENCE ||
            value.dataType == ResValue::TYPE_INT_HEX ||
            value.dataType == ResValue::TYPE_INT_DEC) {
            return value.data;
        }
    }
    return defValue;
}

// Helper to capture a meta-data android:value with its ResValue type, so the
// Java side can rebuild the Bundle entry with the AOSP-correct put* call.
// Returns the string rendering in outStr (decimal for ints, "true"/"false" for
// booleans, the resolved string for TYPE_STRING) and the raw dataType in
// outType.  Mirrors AOSP PackageParser.parseMetaData typing.
void GetMetaValue(const AxmlParser& parser, size_t attrIndex,
                  std::string& outStr, int32_t& outType) {
    ResValue value;
    if (parser.getAttributeValue(attrIndex, &value) < 0) {
        outType = 0;
        outStr.clear();
        return;
    }
    outType = value.dataType;
    switch (value.dataType) {
        case ResValue::TYPE_STRING:
            outStr = GetStringAttr(parser, attrIndex);
            break;
        case ResValue::TYPE_INT_BOOLEAN:
            outStr = (value.data != 0) ? "true" : "false";
            break;
        default:
            // INT_DEC / INT_HEX / REFERENCE / FLOAT (float carries raw bits; the
            // Java side reinterprets via Float.intBitsToFloat when type==FLOAT).
            outStr = std::to_string(static_cast<int32_t>(value.data));
            break;
    }
}

// Helper to get bool attribute.
bool GetBoolAttr(const AxmlParser& parser, size_t attrIndex, bool defValue) {
    ResValue value;
    if (parser.getAttributeValue(attrIndex, &value) >= 0) {
        if (value.dataType == ResValue::TYPE_INT_BOOLEAN) {
            return value.data != 0;
        }
    }
    return defValue;
}

// The binary XML attribute reader accepts integer as well as boolean
// encodings for manifest booleans (XmlBlock.Parser#getAttributeBooleanValue).
bool GetManifestBool(const AxmlParser& parser, size_t attrIndex, bool defValue) {
    ResValue value;
    if (parser.getAttributeValue(attrIndex, &value) >= 0
        && value.dataType >= ResValue::TYPE_INT_DEC && value.dataType <= ResValue::TYPE_INT_COLOR_RGB4) {
        return value.data != 0;
    }
    return defValue;
}

bool HasManifestValue(const ResValue& value) {
    return value.dataType != ResValue::TYPE_NULL &&
        !(value.dataType == ResValue::TYPE_REFERENCE && value.data == 0);
}

std::optional<bool> RequiresCallerPermission(const AxmlParser& parser, size_t index) {
    ResValue value;
    if (parser.getAttributeValue(index, &value) < 0) return true;
    if (!HasManifestValue(value)) return std::nullopt;
    return value.dataType != ResValue::TYPE_STRING || !GetStringAttr(parser, index).empty();
}

// Find attribute index by resource ID.
ssize_t FindAttrByResId(const AxmlParser& parser, uint32_t resId) {
    size_t attrCount = parser.getAttributeCount();
    for (size_t i = 0; i < attrCount; i++) {
        if (parser.getAttributeNameResID(i) == resId) {
            return static_cast<ssize_t>(i);
        }
    }
    return -1;
}

// Extract a ZIP entry to memory
bool ExtractZipEntry(const std::string& zipPath, const std::string& entryName,
                     std::vector<uint8_t>& outData) {
    unzFile zip = oh_adapter::OpenApkInput(zipPath.c_str());
    if (zip == nullptr) {
        LOGE("Failed to open ZIP: %{public}s", zipPath.c_str());
        return false;
    }

    if (unzLocateFile(zip, entryName.c_str(), 0) != UNZ_OK) {
        LOGE("Entry not found in ZIP: %{public}s", entryName.c_str());
        unzClose(zip);
        return false;
    }

    unz_file_info fileInfo;
    if (unzGetCurrentFileInfo(zip, &fileInfo, nullptr, 0, nullptr, 0, nullptr, 0) != UNZ_OK) {
        unzClose(zip);
        return false;
    }

    if (unzOpenCurrentFile(zip) != UNZ_OK) {
        unzClose(zip);
        return false;
    }

    outData.resize(fileInfo.uncompressed_size);
    int bytesRead = unzReadCurrentFile(zip, outData.data(), outData.size());
    unzCloseCurrentFile(zip);
    unzClose(zip);

    if (bytesRead < 0 || static_cast<size_t>(bytesRead) != outData.size()) {
        LOGE("Failed to read ZIP entry: expected %{public}zu, got %{public}d",
             outData.size(), bytesRead);
        return false;
    }

    return true;
}

}  // namespace

std::string ApkManifestParser::ResolveClassName(const std::string& name,
                                                 const std::string& packageName) {
    if (name.empty()) return name;
    if (name[0] == '.') {
        // Relative: ".MainActivity" -> "com.example.MainActivity"
        return packageName + name;
    }
    if (name.find('.') == std::string::npos) {
        // Simple name: "MainActivity" -> "com.example.MainActivity"
        return packageName + "." + name;
    }
    // Already fully qualified
    return name;
}

bool ApkManifestParser::Parse(const std::string& apkPath, ManifestData& outData) {
    LOGI("Parsing APK manifest: %{public}s", apkPath.c_str());

    // 1. Extract AndroidManifest.xml from APK
    std::vector<uint8_t> manifestData;
    if (!ExtractZipEntry(apkPath, "AndroidManifest.xml", manifestData)) {
        LOGE("Failed to extract AndroidManifest.xml from APK");
        return false;
    }

    // 2. Parse AXML binary format
    if (!ParseAXML(manifestData.data(), manifestData.size(), outData)) {
        LOGE("Failed to parse AXML data");
        return false;
    }

    LOGI("Parsed APK: package=%{public}s, versionCode=%{public}d, "
         "activities=%{public}zu, services=%{public}zu, receivers=%{public}zu, providers=%{public}zu",
         outData.packageName.c_str(), outData.versionCode,
         outData.activities.size(), outData.services.size(),
         outData.receivers.size(), outData.providers.size());

    return true;
}

bool ApkManifestParser::ParseAXML(const uint8_t* data, size_t size, ManifestData& outData) {
    AxmlParser tree;
    if (tree.setTo(data, size) != 0) {
        LOGE("AxmlParser::setTo failed");
        return false;
    }

    // Parsing state machine
    enum class State {
        NONE,
        IN_MANIFEST,
        IN_APPLICATION,
        IN_ACTIVITY,
        IN_SERVICE,
        IN_RECEIVER,
        IN_PROVIDER,
        IN_INTENT_FILTER,
        IN_USES_SDK,
        IN_USES_PERMISSION,
        IN_PERMISSION,
    };

    State state = State::NONE;
    // Stack to track nested elements
    std::vector<State> stateStack;

    // Current component being parsed
    ActivityData currentActivity;
    bool activityExportedDeclared = false;
    bool otherExportedDeclared = false;
    size_t ignoredFeatureElementDepth = 0;
    bool applicationSeen = false;
    ServiceData currentService;
    ReceiverData currentReceiver;
    ProviderData currentProvider;
    IntentFilterData currentFilter;
    IntentFilterData* activeFilter = nullptr;  // Points to the filter being populated

    AxmlParser::EventCode event;
    while ((event = tree.next()) != AxmlParser::EC_END_DOCUMENT) {
        if (event == AxmlParser::EC_BAD_DOCUMENT) {
            LOGE("Bad AXML document");
            return false;
        }

        if (event == AxmlParser::EC_START_TAG) {
            size_t nameLen = 0;
            const char* name = tree.getElementName(&nameLen);
            // push before the name check: END_TAG always pops, so an element whose name cannot be read must still
            // push, or its END pops the parent's state (a <provider> would then end as IN_APPLICATION and be lost)
            stateStack.push_back(state);
            if (name == nullptr) continue;
            std::string elemName(name, nameLen);
            if (ignoredFeatureElementDepth != 0) continue;
            if (outData.isFeatureSplit && outData.configForSplit.empty()) {
                const auto flag = FindAttrByResId(tree, ATTR_FEATURE_FLAG);
                ResValue value;
                if (flag >= 0 && tree.getAttributeValue(flag, &value) >= 0 && HasManifestValue(value)) {
                    LOGE("Feature split manifest uses an unsupported feature flag");
                    return false;
                }
            }
            if (outData.isFeatureSplit &&
                ((elemName == "application" && (stateStack.size() != 2 || applicationSeen)) ||
                 ((elemName == "activity" || elemName == "activity-alias" ||
                   elemName == "service" || elemName == "receiver") &&
                  (state != State::IN_APPLICATION || stateStack.size() != 3)) ||
                 (elemName == "intent-filter" &&
                  (state == State::IN_ACTIVITY || state == State::IN_SERVICE || state == State::IN_RECEIVER) &&
                  stateStack.size() != 4) ||
                 ((elemName == "action" || elemName == "category" || elemName == "data") &&
                  state == State::IN_INTENT_FILTER && stateStack.size() != 5))) {
                ignoredFeatureElementDepth = stateStack.size();
                continue;
            }

            if (elemName == "manifest") {
                state = State::IN_MANIFEST;
                // Parse manifest attributes
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    // package is stored as "name" in some cases, but typically
                    // it's a separate attribute. Try the dedicated package attr.
                }
                // The "package" attribute doesn't have a resource ID;
                // search by name string
                size_t attrCount = tree.getAttributeCount();
                for (size_t i = 0; i < attrCount; i++) {
                    size_t attrNameLen = 0;
                    const char* attrName = tree.getAttributeName(i, &attrNameLen);
                    if (attrName == nullptr) continue;
                    const std::string an(attrName, attrNameLen);
                    if (an == "package") {
                        outData.packageName = GetStringAttr(tree, i);
                    } else if (an == "split") {
                        outData.splitName = GetStringAttr(tree, i);
                    } else if (an == "configForSplit") {
                        outData.configForSplit = GetStringAttr(tree, i);
                    } else if (an == "isFeatureSplit") {
                        size_t nsLength = 0;
                        const char* ns = tree.getAttributeNamespace(i, &nsLength);
                        if (ns != nullptr && std::string_view(ns, nsLength) ==
                            "http://schemas.android.com/apk/res/android") {
                            outData.isFeatureSplit = GetManifestBool(tree, i, false);
                        }
                    } else if (an == "isolatedSplits") {
                        outData.isolatedSplits = GetManifestBool(tree, i, false);
                    } else if (an == "versionCodeMajor") {
                        outData.versionCodeMajor = GetIntAttr(tree, i, 0);
                    }
                }
                if ((idx = FindAttrByResId(tree, ATTR_SPLIT_REQUIRED)) >= 0) {
                    ResValue value;
                    outData.splitRequired = tree.getAttributeValue(idx, &value) >= 0 &&
                        HasManifestValue(value) && GetManifestBool(tree, idx, true);
                }
                if ((idx = FindAttrByResId(tree, ATTR_REQUIRED_SPLIT_TYPES)) >= 0) {
                    outData.splitRequired = outData.splitRequired || !GetStringAttr(tree, idx).empty();
                }
                if ((idx = FindAttrByResId(tree, ATTR_VERSION_CODE)) >= 0) {
                    outData.versionCode = GetIntAttr(tree, idx, 0);
                }
                if ((idx = FindAttrByResId(tree, ATTR_VERSION_NAME)) >= 0) {
                    outData.versionName = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_SHARED_USER_ID)) >= 0) {
                    outData.sharedUserId = GetStringAttr(tree, idx);
                }
            } else if (elemName == "uses-sdk") {
                state = State::IN_USES_SDK;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_MIN_SDK_VERSION)) >= 0) {
                    outData.minSdkVersion = GetIntAttr(tree, idx, 0);
                }
                if ((idx = FindAttrByResId(tree, ATTR_TARGET_SDK_VERSION)) >= 0) {
                    outData.targetSdkVersion = GetIntAttr(tree, idx, 0);
                }
            } else if (elemName == "application") {
                if (stateStack.size() == 2) applicationSeen = true;
                state = State::IN_APPLICATION;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    outData.appClassName = ResolveClassName(
                        GetStringAttr(tree, idx), outData.packageName);
                }
                if ((idx = FindAttrByResId(tree, ATTR_LABEL)) >= 0) {
                    // android:label is usually a @string reference (then GetStringAttr
                    // returns empty); capture the resource ID so the installer can
                    // resolve the real name via resources.arsc (see arsc_resolver.cpp).
                    outData.appLabel = GetStringAttr(tree, idx);
                    outData.appLabelResId = static_cast<int32_t>(GetRefAttr(tree, idx, 0));
                }
                // android:icon — stored as a TYPE_REFERENCE; capture the raw
                // resource ID so the installer can resolve the real icon file
                // (see arsc_resolver.cpp) instead of grepping for ic_launcher.
                if ((idx = FindAttrByResId(tree, ATTR_ICON)) >= 0) {
                    outData.appIcon = static_cast<int32_t>(GetRefAttr(tree, idx, 0));
                }
                if (stateStack.size() == 2 && (idx = FindAttrByResId(tree, ATTR_PERMISSION)) >= 0) {
                    outData.appCallerPermissionRequired = RequiresCallerPermission(tree, idx).value_or(false);
                }
                if (stateStack.size() == 2 && (idx = FindAttrByResId(tree, ATTR_ENABLED)) >= 0) {
                    ResValue value;
                    outData.appEnabled = (tree.getAttributeValue(idx, &value) >= 0 && !HasManifestValue(value)) ||
                        GetManifestBool(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_DEBUGGABLE)) >= 0) {
                    outData.debuggable = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_EXTRACT_NATIVE_LIBS)) >= 0) {
                    outData.extractNativeLibs = GetBoolAttr(tree, idx, true);
                }
                // dexopt gate (apk_dexopt_profile_aot_design 6.3.3): an app that
                // declares useEmbeddedDex runs its dex from the APK only, so the
                // compiler filter is pinned to verify (AOSP Dexopter semantics).
                if ((idx = FindAttrByResId(tree, ATTR_USE_EMBEDDED_DEX)) >= 0) {
                    outData.useEmbeddedDex = GetBoolAttr(tree, idx, false);
                }
                // P2 fields per ability_manager_ipc_adapter_design §1.1.4
                // android:theme is a TYPE_REFERENCE (@0x7f..); GetIntAttr only
                // reads TYPE_INT_* and returned 0 for it (device log: theme=0x0
                // for @0x7f090002).  GetRefAttr reads references correctly.
                if ((idx = FindAttrByResId(tree, ATTR_THEME)) >= 0) {
                    outData.appTheme = static_cast<int32_t>(GetRefAttr(tree, idx, 0));
                }
                if ((idx = FindAttrByResId(tree, ATTR_PROCESS)) >= 0) {
                    outData.appProcessName = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_APP_COMPONENT_FACTORY)) >= 0) {
                    outData.appComponentFactory = ResolveClassName(
                        GetStringAttr(tree, idx), outData.packageName);
                }
                if ((idx = FindAttrByResId(tree, ATTR_CLASS_LOADER)) >= 0) {
                    outData.classLoaderName = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_NETWORK_SECURITY_CONFIG)) >= 0) {
                    outData.networkSecurityConfigRes = GetIntAttr(tree, idx, 0);
                }
                if ((idx = FindAttrByResId(tree, ATTR_LARGE_HEAP)) >= 0) {
                    outData.largeHeap = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_ALLOW_BACKUP)) >= 0) {
                    outData.allowBackup = GetBoolAttr(tree, idx, true);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PERSISTENT)) >= 0) {
                    outData.persistent = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_HW_ACCELERATED)) >= 0) {
                    outData.hardwareAccelerated = GetBoolAttr(tree, idx, true);
                }
            } else if (elemName == "uses-library" && state == State::IN_APPLICATION) {
                ssize_t idx = FindAttrByResId(tree, ATTR_NAME);
                if (idx >= 0) {
                    std::string libName = GetStringAttr(tree, idx);
                    if (!libName.empty()) {
                        outData.sharedLibraryFiles.push_back(libName);
                        // PackageParser.parseUsesLibrary: android:required, default true (false -> optional)
                        ssize_t req = FindAttrByResId(tree, ATTR_REQUIRED);
                        outData.sharedLibraryRequired.push_back(req >= 0 ? GetBoolAttr(tree, req, true) : true);
                    }
                }
            } else if (elemName == "activity" || elemName == "activity-alias") {
                state = State::IN_ACTIVITY;
                currentActivity = ActivityData();
                currentActivity.isAlias = elemName == "activity-alias";
                activityExportedDeclared = false;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    currentActivity.name = ResolveClassName(
                        GetStringAttr(tree, idx), outData.packageName);
                }
                // activity-alias: android:targetActivity — the real class to launch.
                // ResolveClassName handles both relative (".Foo") and FQN forms.
                if ((!outData.isFeatureSplit || elemName == "activity-alias") &&
                    (idx = FindAttrByResId(tree, ATTR_TARGET_ACTIVITY)) >= 0) {
                    ResValue target;
                    if (outData.isFeatureSplit && elemName == "activity-alias" &&
                        tree.getAttributeValue(idx, &target) >= 0 &&
                        HasManifestValue(target) && target.dataType != ResValue::TYPE_STRING) {
                        // This member alone cannot resolve references using the installed split resources.
                        currentActivity.targetUnresolved = true;
                    } else {
                        currentActivity.targetActivity = ResolveClassName(
                            GetStringAttr(tree, idx), outData.packageName);
                    }
                }
                if ((idx = FindAttrByResId(tree, ATTR_PROCESS)) >= 0) {
                    currentActivity.hasProcessName = true;
                    currentActivity.processName = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_LABEL)) >= 0) {
                    currentActivity.label = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_LAUNCH_MODE)) >= 0) {
                    currentActivity.launchMode = GetIntAttr(tree, idx, 0);
                }
                if ((idx = FindAttrByResId(tree, ATTR_DOCUMENT_LAUNCH_MODE)) >= 0) {
                    currentActivity.documentLaunchMode = GetIntAttr(tree, idx, 0);
                }
                if ((idx = FindAttrByResId(tree, ATTR_SCREEN_ORIENTATION)) >= 0) {
                    currentActivity.screenOrientation = GetIntAttr(tree, idx, -1);
                }
                if ((idx = FindAttrByResId(tree, ATTR_EXPORTED)) >= 0) {
                    ResValue declared;
                    activityExportedDeclared = tree.getAttributeValue(idx, &declared) >= 0 && HasManifestValue(declared);
                    currentActivity.exported = outData.isFeatureSplit ? GetManifestBool(tree, idx, false)
                                                                      : GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_ENABLED)) >= 0) {
                    ResValue declared;
                    const bool nullValue = tree.getAttributeValue(idx, &declared) >= 0 && !HasManifestValue(declared);
                    currentActivity.enabled = nullValue || GetManifestBool(tree, idx, !outData.isFeatureSplit);
                }
                if ((idx = FindAttrByResId(tree, ATTR_TASK_AFFINITY)) >= 0) {
                    currentActivity.taskAffinity = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PERMISSION)) >= 0) {
                    currentActivity.permission = GetStringAttr(tree, idx);
                    currentActivity.callerPermissionRequired = RequiresCallerPermission(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_THEME)) >= 0) {
                    // android:theme is TYPE_REFERENCE (@0x7f..): GetIntAttr only
                    // reads TYPE_INT_* and returned 0 for every activity — same
                    // trap the app-level theme hit (fixed at :360 with GetRefAttr),
                    // missed here.  Toutiao's theme manager reads
                    // PM.getActivityInfo().theme, got 0, asserted "themeId:0xnull"
                    // in ArticleInflowActivity.onCreate.
                    currentActivity.theme =
                        static_cast<int32_t>(GetRefAttr(tree, idx, 0));
                }
            } else if (elemName == "meta-data" && state == State::IN_APPLICATION) {
                // <application><meta-data android:name=".." android:value=".."/>.
                // Self-closing leaf: keep state=IN_APPLICATION.  AOSP surfaces
                // these via ApplicationInfo.metaData; OH BMS drops them, so this
                // is the only path (e.g. bytedance reads "APP_NAME_ENGLISH").
                ssize_t nameIdx = FindAttrByResId(tree, ATTR_NAME);
                if (nameIdx >= 0) {
                    ManifestData::AppMetaData md;
                    md.name = GetStringAttr(tree, nameIdx);
                    ssize_t valIdx = FindAttrByResId(tree, ATTR_VALUE);
                    if (valIdx >= 0) {
                        GetMetaValue(tree, valIdx, md.value, md.type);
                    }
                    if (!md.name.empty()) {
                        outData.appMetaData.push_back(md);
                    }
                }
            } else if (elemName == "meta-data" && state == State::IN_ACTIVITY) {
                // <activity><meta-data android:name=".." android:value=".."/>.
                // Self-closing leaf: do NOT change `state` (stays IN_ACTIVITY) so the
                // entry is committed with the activity at its </activity> end tag.
                // OH BMS drops activity meta-data; this is the only path that carries
                // android.app.lib_name (NativeActivity boot) to getActivityInfo.
                ssize_t nameIdx = FindAttrByResId(tree, ATTR_NAME);
                if (nameIdx >= 0) {
                    ActivityData::MetaData md;
                    md.name = GetStringAttr(tree, nameIdx);
                    ssize_t valIdx = FindAttrByResId(tree, ATTR_VALUE);
                    if (valIdx >= 0) {
                        md.value = GetStringAttr(tree, valIdx);
                    }
                    if (!md.name.empty()) {
                        currentActivity.metaData.push_back(md);
                    }
                }
            } else if (elemName == "service") {
                state = State::IN_SERVICE;
                currentService = ServiceData();
                otherExportedDeclared = false;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    currentService.name = ResolveClassName(
                        GetStringAttr(tree, idx), outData.packageName);
                }
                if (outData.isFeatureSplit && outData.configForSplit.empty() && currentService.name.empty()) {
                    return false;
                }
                if ((idx = FindAttrByResId(tree, ATTR_EXPORTED)) >= 0) {
                    ResValue declared;
                    otherExportedDeclared = tree.getAttributeValue(idx, &declared) >= 0 && HasManifestValue(declared);
                    currentService.exported = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PERMISSION)) >= 0) {
                    currentService.permission = GetStringAttr(tree, idx);
                }
            } else if (elemName == "receiver") {
                state = State::IN_RECEIVER;
                currentReceiver = ReceiverData();
                otherExportedDeclared = false;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    currentReceiver.name = ResolveClassName(
                        GetStringAttr(tree, idx), outData.packageName);
                }
                if (outData.isFeatureSplit && outData.configForSplit.empty() && currentReceiver.name.empty()) {
                    return false;
                }
                if ((idx = FindAttrByResId(tree, ATTR_EXPORTED)) >= 0) {
                    ResValue declared;
                    otherExportedDeclared = tree.getAttributeValue(idx, &declared) >= 0 && HasManifestValue(declared);
                    currentReceiver.exported = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PERMISSION)) >= 0) {
                    currentReceiver.permission = GetStringAttr(tree, idx);
                }
            } else if (elemName == "provider" && state == State::IN_APPLICATION) {
                // Only <application>'s <provider> is a component (AOSP
                // ParsingPackageUtils.parseBaseApplication); <queries><provider
                // android:authorities> is a package-visibility declaration and
                // falls through as an unknown element.
                state = State::IN_PROVIDER;
                currentProvider = ProviderData();
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    currentProvider.name = ResolveClassName(
                        GetStringAttr(tree, idx), outData.packageName);
                }
                if (outData.isFeatureSplit && outData.configForSplit.empty() && currentProvider.name.empty()) {
                    return false;
                }
                if ((idx = FindAttrByResId(tree, ATTR_AUTHORITIES)) >= 0) {
                    currentProvider.authorities = GetStringAttr(tree, idx);
                }
                if (outData.isFeatureSplit && outData.configForSplit.empty()) {
                    ResValue value;
                    if (idx < 0 || tree.getAttributeValue(idx, &value) < 0 || !HasManifestValue(value) ||
                        (value.dataType == ResValue::TYPE_STRING && currentProvider.authorities.empty())) {
                        return false;
                    }
                }
                if ((idx = FindAttrByResId(tree, ATTR_EXPORTED)) >= 0) {
                    currentProvider.exported = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_READ_PERMISSION)) >= 0) {
                    currentProvider.readPermission = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_WRITE_PERMISSION)) >= 0) {
                    currentProvider.writePermission = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_GRANT_URI_PERMISSIONS)) >= 0) {
                    currentProvider.grantUriPermissions = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_MULTIPROCESS)) >= 0) {
                    currentProvider.multiprocess = GetBoolAttr(tree, idx, false);
                }
                if ((idx = FindAttrByResId(tree, ATTR_INIT_ORDER)) >= 0) {
                    currentProvider.initOrder = GetIntAttr(tree, idx, 0);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PROCESS)) >= 0) {
                    currentProvider.processName = GetStringAttr(tree, idx);
                }
            } else if (elemName == "intent-filter") {
                state = State::IN_INTENT_FILTER;
                currentFilter = IntentFilterData();
            } else if (elemName == "action" && state == State::IN_INTENT_FILTER) {
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    const std::string action = GetStringAttr(tree, idx);
                    if (!outData.isFeatureSplit || !action.empty()) currentFilter.actions.push_back(action);
                }
            } else if (elemName == "category" && state == State::IN_INTENT_FILTER) {
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    currentFilter.categories.push_back(GetStringAttr(tree, idx));
                }
            } else if (elemName == "data" && state == State::IN_INTENT_FILTER) {
                IntentFilterData::UriData uri;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_SCHEME)) >= 0) {
                    ResValue value;
                    currentFilter.hasUriOrMimeConstraint |=
                        tree.getAttributeValue(idx, &value) >= 0 && HasManifestValue(value);
                    uri.scheme = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_HOST)) >= 0) {
                    uri.host = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PATH)) >= 0) {
                    uri.path = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_MIME_TYPE)) >= 0) {
                    ResValue value;
                    currentFilter.hasUriOrMimeConstraint |=
                        tree.getAttributeValue(idx, &value) >= 0 && HasManifestValue(value);
                    uri.type = GetStringAttr(tree, idx);
                }
                if (!uri.scheme.empty() || !uri.host.empty() ||
                    !uri.path.empty() || !uri.type.empty()) {
                    currentFilter.dataSpecs.push_back(uri);
                }
            } else if (stateStack.size() == 2 && state == State::IN_MANIFEST &&
                       (elemName == "uses-permission" || elemName == "uses-permission-sdk-23" ||
                        elemName == "uses-permission-sdk-m")) {
                state = State::IN_USES_PERMISSION;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    outData.usesPermissions.push_back(GetStringAttr(tree, idx));
                }
            } else if (elemName == "permission") {
                state = State::IN_PERMISSION;
                PermissionData perm;
                ssize_t idx;
                if ((idx = FindAttrByResId(tree, ATTR_NAME)) >= 0) {
                    perm.name = GetStringAttr(tree, idx);
                }
                if ((idx = FindAttrByResId(tree, ATTR_PROTECTION_LEVEL)) >= 0) {
                    perm.protectionLevel = GetIntAttr(tree, idx, 0);
                }
                if (!perm.name.empty()) {
                    outData.permissionDeclarations.push_back(perm);
                }
            }

        } else if (event == AxmlParser::EC_END_TAG) {
            if (ignoredFeatureElementDepth != 0) {
                if (stateStack.size() == ignoredFeatureElementDepth) ignoredFeatureElementDepth = 0;
                stateStack.pop_back();
                continue;
            }
            size_t nameLen = 0;
            const char* name = tree.getElementName(&nameLen);
            std::string elemName;
            if (name != nullptr) elemName.assign(name, nameLen);

            if (elemName == "intent-filter") {
                // Attach completed filter to current component
                State parentState = stateStack.empty() ? State::NONE : stateStack.back();
                if (parentState == State::IN_ACTIVITY) {
                    currentActivity.intentFilters.push_back(currentFilter);
                } else if (parentState == State::IN_SERVICE) {
                    currentService.intentFilters.push_back(currentFilter);
                } else if (parentState == State::IN_RECEIVER) {
                    currentReceiver.intentFilters.push_back(currentFilter);
                }
            } else if (elemName == "activity" || elemName == "activity-alias") {
                // Auto-detect exported if has intent-filters
                const bool hasActions = std::any_of(currentActivity.intentFilters.begin(),
                    currentActivity.intentFilters.end(), [](const auto &filter) {
                        return !filter.actions.empty();
                    });
                if (!currentActivity.exported &&
                    (outData.isFeatureSplit ? (!activityExportedDeclared && hasActions)
                                            : !currentActivity.intentFilters.empty())) {
                    // Android default: exported=true if has intent-filter (targetSdk < 31)
                    currentActivity.exported = true;
                }
                if (outData.isFeatureSplit && outData.configForSplit.empty() && currentActivity.name.empty()) {
                    return false;
                }
                if (outData.isFeatureSplit && outData.configForSplit.empty() && elemName == "activity-alias"
                    && currentActivity.targetActivity.empty() && !currentActivity.targetUnresolved) {
                    return false;
                }
                outData.filteredComponentMissingExported |= !activityExportedDeclared && hasActions;
                currentActivity.exportedDeclared = activityExportedDeclared;
                outData.activities.push_back(currentActivity);
            } else if (elemName == "service") {
                if (!currentService.intentFilters.empty() && !currentService.exported) {
                    currentService.exported = true;
                }
                outData.filteredComponentMissingExported |=
                    !otherExportedDeclared && !currentService.intentFilters.empty();
                outData.services.push_back(currentService);
            } else if (elemName == "receiver") {
                if (!currentReceiver.intentFilters.empty() && !currentReceiver.exported) {
                    currentReceiver.exported = true;
                }
                outData.filteredComponentMissingExported |=
                    !otherExportedDeclared && std::any_of(currentReceiver.intentFilters.begin(),
                        currentReceiver.intentFilters.end(), [](const auto &filter) { return !filter.actions.empty(); });
                outData.receivers.push_back(currentReceiver);
            } else if (elemName == "provider" && state == State::IN_PROVIDER) {
                outData.providers.push_back(currentProvider);
            }

            // Pop state
            if (!stateStack.empty()) {
                state = stateStack.back();
                stateStack.pop_back();
            } else {
                state = State::NONE;
            }
        }
    }

    // Validate required fields
    if (outData.packageName.empty()) {
        LOGE("Missing package name in AndroidManifest.xml");
        return false;
    }

    return true;
}

}  // namespace oh_adapter
