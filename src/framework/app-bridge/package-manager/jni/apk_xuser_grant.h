#ifndef APK_XUSER_GRANT_H
#define APK_XUSER_GRANT_H

#include <string>
#include <vector>

namespace oh_adapter {

struct ApkXuserDecision {
    bool grant = false;
    // Null for unlisted members without a cross-user declaration and for checked members.
    const char* deniedReason = nullptr;
};

// Check the APK staged by the ordinary bm install stream. BMS owns the final
// install list and copies the files later. The staging snapshot is not a proof
// of that list or a lock on the bytes after this call returns.
ApkXuserDecision CheckApkXuserGrant(const std::string& path, const std::string& package,
    const std::string& split, const std::vector<std::string>& declarations);

} // namespace oh_adapter

#endif
