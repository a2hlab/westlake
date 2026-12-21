/*
 * oh_access_token_client.h
 *
 * Internal C++ bridge to OpenHarmony access_token (AccessTokenKit + PrivacyKit)
 * shared by both the Java JNI AppOpsManagerAdapter and the native Tier-A
 * "appops" service (AppOpsServiceAdapter) inside liboh_adapter_bridge.so.
 */
#ifndef ADAPTER_APPOPS_OH_ACCESS_TOKEN_CLIENT_H
#define ADAPTER_APPOPS_OH_ACCESS_TOKEN_CLIENT_H

#include <string>

namespace adapter {
namespace appops {

// Mirror OH Security::AccessToken::PermissionState + unresolved-token sentinel.
constexpr int kOhPermissionGranted = 0;
constexpr int kOhPermissionDenied = -1;
constexpr int kOhTokenUnknown = -2;

// Verify an OH permission for (uid, packageName) against AccessTokenKit.
// Returns kOhPermissionGranted (0), kOhPermissionDenied (-1), or kOhTokenUnknown (-2).
int VerifyOhAccessToken(int uid, const std::string& packageName, const std::string& ohPermission);

// Record permission usage / active-use start & stop with OH PrivacyKit for the
// calling process's self token.
void AddOhPermissionUsedRecord(const std::string& ohPermission, bool success);
void StartOhUsingPermission(const std::string& ohPermission);
void StopOhUsingPermission(const std::string& ohPermission);

}  // namespace appops
}  // namespace adapter

#endif  // ADAPTER_APPOPS_OH_ACCESS_TOKEN_CLIENT_H
