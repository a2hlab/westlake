/*
 * permission_mapper.h
 *
 * Bidirectional permission name mapping between Android and OpenHarmony.
 *
 * Android permissions use "android.permission.*" naming convention.
 * OH permissions use "ohos.permission.*" naming convention.
 * This mapper provides conversion in both directions, used by:
 *   - ApkBundleParser (install-time: android → ohos)
 *   - PackageInfoBuilder (query-time: ohos → android)
 *
 * One Android permission may need SEVERAL OH permissions (e.g. the legacy
 * READ_EXTERNAL_STORAGE covers images/videos AND audio).  The rule, shared with
 * the Java PermissionMapper and every runtime check: the Android permission is
 * granted only when ALL of its OH permissions are granted, and a request asks
 * for all of them (mediastore_bridge_design 5.7).
 */
#ifndef PERMISSION_MAPPER_H
#define PERMISSION_MAPPER_H

#include <string>
#include <vector>

namespace oh_adapter {

inline constexpr char kCrossLocalAccounts[] = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS";

// One OH permission an APK may actually receive.
struct MappedPermission {
    std::string name;    // ohos.permission.*
    bool systemGrant;    // true: granted at install; false: user_grant, needs a runtime grant
    bool acl = false;    // also enters HapPolicyParams.aclRequestedList. Ordinary
                         // ACLs are declarations; systemGrant controls the grant.
};

// Why the declared list shrank, for logging.
struct MapDeclaredStats {
    size_t declared = 0;
    size_t unmapped = 0;      // no entry in the android->oh table
    size_t aboveNormal = 0;   // system_basic / system_core outside the ACL allow-list
    size_t acl = 0;           // above normal, admitted through the ACL allow-list
    size_t duplicates = 0;    // several android names collapsing onto one OH name
    bool usedDeviceDefs = false;  // false => compiled-in fallback was used
    size_t disagreements = 0;     // device definition contradicted the compiled-in fallback
};

class PermissionMapper {
public:
    /**
     * Map an APK's <uses-permission> list to the OH permissions it can actually
     * hold: known-mapping only (all OH counterparts of each name), deduped, and
     * filtered to availableLevel "normal" plus the ACL allow-list.
     *
     * This is the single implementation shared by the install-time JSON handed to
     * BMS and by the synthesized module.json — two callers that must not disagree.
     *
     * Levels come from /system/etc/access_token/permission_definitions.json (the
     * authority, cached after first read); IsNormalLevelFallback() covers the case
     * where that file cannot be read, and any disagreement is counted and logged
     * by the caller rather than silently resolved.
     */
    static std::vector<MappedPermission> MapDeclared(
        const std::vector<std::string>& androidPermissions, MapDeclaredStats* stats);

    /**
     * Map Android permission name to its primary OH permission name.
     * e.g. "android.permission.CAMERA" -> "ohos.permission.CAMERA"
     * Unknown permissions are mapped with "ohos.permission.android." prefix.
     */
    static std::string MapToOH(const std::string& androidPermission);

    /**
     * All OH permissions an Android permission needs (primary first).  Unknown
     * permissions yield the single synthesized "ohos.permission.android.<X>" name.
     */
    static std::vector<std::string> MapToOHAll(const std::string& androidPermission);

    /**
     * Whether `androidPermission` has a REAL entry in the mapping table.
     *
     * MapToOH() never fails: an unknown permission comes back as a synthesized
     * "ohos.permission.android.<X>" name. That is fine for logging/diagnostics
     * but must NOT be written into a module.json — OH has no such permission
     * defined, and requesting undefined permissions is at best ignored and at
     * worst rejected by BMS. Install-time callers filter with this first.
     */
    static bool IsKnown(const std::string& androidPermission);

    /**
     * FALLBACK-ONLY guess at whether an OH permission is availableLevel "normal".
     *
     * The authority is /system/etc/access_token/permission_definitions.json on the
     * device (816 entries); install-time callers must read that and use this only
     * when the file is unreadable. An app whose APL is "normal" — which is what a
     * synthesized APK bundle gets — can only ever obtain "normal" permissions
     * unless the permission is ACL-listed (IsAclAllowed); declaring any other
     * system_basic/system_core one is at best ignored and at worst grounds for
     * BMS to reject the module, so the filter is not optional.
     *
     * Note "normal + user_grant" (CAMERA, MICROPHONE, READ_MEDIA, ...) SHOULD
     * still be declared — declaration is the prerequisite for a later runtime
     * grant — they simply are not granted at install time.
     */
    static bool IsNormalLevelFallback(const std::string& ohPermission);

    /**
     * Above-normal OH permissions the adapter lets an APK declare through the
     * token's aclRequestedList, because their Android counterparts are
     * "dangerous" (declarable by any app).  Declaring is not granting.
     */
    static bool IsAclAllowed(const std::string& ohPermission);

    /**
     * Map OH permission name to Android permission name.
     * e.g. "ohos.permission.CAMERA" -> "android.permission.CAMERA"
     * Unknown permissions are returned as-is.
     */
    static std::string MapToAndroid(const std::string& ohPermission);
};

}  // namespace oh_adapter

#endif  // PERMISSION_MAPPER_H
