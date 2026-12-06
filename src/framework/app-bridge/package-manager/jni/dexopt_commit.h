/*
 * dexopt_commit.h -- publishing a dexopt result (base.odex / base.vdex / base.art) next to the deployed APK
 * (R-ADP-075).  Header-only: tool/tests/host_dexopt_commit_test.py drives it against a fake file system that fails,
 * or stops, at every step.
 *
 * The rule: an odex on disk is always the one written together with the vdex (and app image) beside it.  ART never
 * checks that pairing: an accepted odex finds its type lookup table at an offset it recorded into its own vdex
 * (art oat_writer.cc :3779-3781, oat_file.cc :1059-1077, bounds-checked only), so an old odex beside a newer vdex of
 * the same APK resolves classes through garbage and throws ClassNotFoundException for classes that exist.  Without an
 * odex, ART runs from the vdex alone or from the APK, which is always self-consistent.
 *
 * So the old odex goes first, the new one comes last, and every failure after the first step removes what is there:
 *   1. unlink the old base.odex (absent is fine); failing that, nothing has changed -> the old set stays;
 *   2. unlink the old base.art (an app image belongs to its odex; absent is fine);
 *   3. rename the new base.vdex, 4. the new base.art (when dex2oat wrote one), 5. the new base.odex.
 * A process that dies between steps leaves no odex (vdex-only / APK).  AOSP artd commits the set all-or-nothing.
 */
#ifndef OH_ADAPTER_DEXOPT_COMMIT_H
#define OH_ADAPTER_DEXOPT_COMMIT_H

#include <cerrno>
#include <cstdio>
#include <string>
#include <unistd.h>

namespace oh_adapter {

/** The file operations the commit uses: 0 on success, else -1 with errno set (::unlink / ::rename). */
struct DexoptFsOps {
    virtual ~DexoptFsOps() = default;
    virtual int Unlink(const std::string& path) = 0;
    virtual int Rename(const std::string& from, const std::string& to) = 0;
};

struct PosixDexoptFsOps : DexoptFsOps {
    int Unlink(const std::string& path) override { return ::unlink(path.c_str()); }
    int Rename(const std::string& from, const std::string& to) override { return ::rename(from.c_str(), to.c_str()); }
};

/** ok, or the step that failed and its errno. */
struct DexoptCommitResult {
    bool ok;
    const char* failed_step;
    int error;
};

/** Removes whatever of the set is in oatDir (after a failure past step 1): no odex, so nothing can be mispaired. */
inline void AbandonDexoptArtifacts(DexoptFsOps& fs, const std::string& oatDir) {
    fs.Unlink(oatDir + "/base.odex");
    fs.Unlink(oatDir + "/base.vdex");
    fs.Unlink(oatDir + "/base.art");
}

/** Publishes tmpDir/base.{vdex,art,odex} into oatDir (see the header comment for the order). */
inline DexoptCommitResult CommitDexoptArtifacts(DexoptFsOps& fs, const std::string& oatDir,
                                                const std::string& tmpDir, bool haveArt) {
    const std::string odex = oatDir + "/base.odex";
    const std::string vdex = oatDir + "/base.vdex";
    const std::string art = oatDir + "/base.art";
    if (fs.Unlink(odex) != 0 && errno != ENOENT) {
        return {false, "unlink old odex", errno};   // nothing changed: the old set is still a set
    }
    if (fs.Unlink(art) != 0 && errno != ENOENT) {
        const int e = errno;
        AbandonDexoptArtifacts(fs, oatDir);
        return {false, "unlink old app image", e};
    }
    if (fs.Rename(tmpDir + "/base.vdex", vdex) != 0) {
        const int e = errno;
        AbandonDexoptArtifacts(fs, oatDir);
        return {false, "rename vdex", e};
    }
    if (haveArt && fs.Rename(tmpDir + "/base.art", art) != 0) {
        const int e = errno;
        AbandonDexoptArtifacts(fs, oatDir);
        return {false, "rename app image", e};
    }
    if (fs.Rename(tmpDir + "/base.odex", odex) != 0) {
        const int e = errno;
        AbandonDexoptArtifacts(fs, oatDir);
        return {false, "rename odex", e};
    }
    return {true, nullptr, 0};
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_DEXOPT_COMMIT_H
