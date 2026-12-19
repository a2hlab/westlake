/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;

import java.util.Objects;

/** Exact BMS record timestamps, checked against the current kernel/package owner by each user. */
public final class BmsInstallationIdentity {
    public final String packageName;
    public final int uid;
    public final String codePath;
    public final String signerFingerprint;
    public final long installTime;
    public final long updateTime;
    public BmsInstallationIdentity(String packageName, int uid, long installTime, long updateTime, String codePath, String signerFingerprint) {
        if (packageName == null || packageName.isEmpty() || uid < 0 || installTime <= 0 || updateTime < installTime
                || codePath == null || codePath.isEmpty() || signerFingerprint == null || signerFingerprint.isEmpty()) {
            throw new IllegalArgumentException("Unproven BMS installation identity");
        }
        this.packageName=packageName; this.uid=uid; this.codePath=codePath;
        this.signerFingerprint=signerFingerprint;
        this.installTime=installTime; this.updateTime=updateTime;
    }
    /** Stable settings generation across an in-place update, changed after a real reinstall. */
    public long settingsGeneration() { return installTime; }
    /** A running endpoint also binds updateTime so an update invalidates existing work/leases. */
    @Override public boolean equals(Object other) {
        if (!(other instanceof BmsInstallationIdentity)) return false;
        BmsInstallationIdentity i=(BmsInstallationIdentity)other;
        return uid==i.uid && installTime==i.installTime && updateTime==i.updateTime && packageName.equals(i.packageName) && codePath.equals(i.codePath) && signerFingerprint.equals(i.signerFingerprint);
    }
    @Override public int hashCode() { return Objects.hash(packageName,uid,installTime,updateTime,codePath,signerFingerprint); }
    public void requireSame(BmsInstallationIdentity current) {
        if (!equals(current)) throw new SecurityException("Package installation changed");
    }
    public String leaseIdentity() { return packageName + ":" + uid + ":" + installTime + ":" + updateTime + ":" + codePath + ":" + signerFingerprint; }
}
