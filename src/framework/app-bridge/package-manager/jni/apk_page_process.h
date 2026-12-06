#pragma once

namespace oh_adapter {
inline constexpr int kPageApkNotAdmitted = -8;
inline constexpr int kPageApkUnproven = -9;
int BuildApkManifestJson(const char* apkPath, const char* readPath, int userId,
    char* outJsonBuf, int outJsonBufSize, bool pageEnabled, const char* pageGeneration = nullptr);
}
