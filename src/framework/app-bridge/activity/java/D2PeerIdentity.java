package adapter.activity;

import android.content.ComponentName;
import android.content.pm.PackageParser;
import android.content.pm.ServiceInfo;
import android.content.pm.PermissionInfo;
import android.content.pm.Signature;
import android.content.pm.SigningDetails;

import adapter.activity.D2OperationPermission.Decision;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import adapter.packagemanager.PackageManagerAdapter.D2PermissionPackage;
import adapter.packagemanager.PermissionMapper;

import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/** Remote package and process authority for D2 handshakes. */
final class D2PeerIdentity {
    private static final String GMS = "com.google.android.gms";
    private static final String GMS_SIGNER =
            "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    private static final int OH_UID_USER_RANGE = 200000;
    static final String VENDING = "com.android.vending";
    private static final String CHECK_LICENSE = "com.android.vending.CHECK_LICENSE";
    private static final String VENDING_SIGNER =
            "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";

    private D2PeerIdentity() {}

    private static native boolean nativeMatchesProcess(int pid, int uid, int token,
            String bundle, String process);
    // AccessToken server reply: 0 granted, -1 denied, -2 authority unavailable.
    private static native int nativePermissionState(int token, String ohPermission);

    record Proof(D2Installation installation, String signerDigest) {}

    /** Transport closes without a denial frame when permission authority is unavailable. */
    static final class PermissionUnavailable extends RuntimeException {
        PermissionUnavailable(IOException cause) {
            super(cause);
        }
    }

    static Proof authenticate(D2UnixSocket socket, Peer peer, String bundle,
            String process) throws IOException {
        D2Installation installed = PackageManagerAdapter.d2Installation(peer.uid, bundle);
        if (installed == null || installed.token() == 0 || installed.uid() != peer.uid
                || !bundle.equals(installed.bundle())) return null;
        if (!socket.peerProcessAlive()) return null;
        if (!matchesProcess(peer, installed, process)) return null;
        String fingerprint = fingerprint(installed.fingerprint());
        if (GMS.equals(bundle)) {
            if (installed.user() != peer.uid / OH_UID_USER_RANGE
                    || installed.user() != android.os.Process.myUid() / OH_UID_USER_RANGE) {
                return null;
            }
            PackageParser.Package apk = AndroidPackageResolver.d2ReadInstalledManifest(installed);
            if (apk == null || !GMS_SIGNER.equals(signer(installed.fingerprint(), apk))) return null;
            fingerprint = GMS_SIGNER;
        } else if (fingerprint.isEmpty()) {
            // Older Android installs can lack the HAP signature field. Verify
            // their committed APK instead of borrowing any caller-supplied digest.
            PackageParser.Package apk = AndroidPackageResolver.d2ReadInstalledManifest(installed);
            if (apk == null) return null;
            fingerprint = signer(installed.fingerprint(), apk);
        }
        return fingerprint != null && fingerprint.matches("[0-9a-f]{64}")
                && stillCurrent(socket, peer, installed, process) ? new Proof(installed, fingerprint) : null;
    }

    static boolean matchesProcess(Peer peer, D2Installation expected, String process) {
        try {
            return nativeMatchesProcess(peer.pid, peer.uid, expected.token(), expected.bundle(), process);
        } catch (LinkageError unavailable) {
            return false;
        }
    }

    static boolean stillCurrent(D2UnixSocket socket, Peer peer, D2Installation expected,
            String process) throws IOException {
        return socket.peerProcessAlive()
                && expected.equals(PackageManagerAdapter.d2Installation(expected.uid(), expected.bundle()))
                && matchesProcess(peer, expected, process) && socket.peerProcessAlive();
    }

    private static boolean cataloguePackage(String name) {
        return "com.google.android.gms".equals(name) || "com.google.android.gsf".equals(name)
                || VENDING.equals(name);
    }

    static boolean isOfficialVending(D2Installation installed) {
        return installed != null && VENDING.equals(installed.bundle()) && installed.token() != 0
                && VENDING_SIGNER.equals(fingerprint(installed.fingerprint()));
    }

    static boolean isRunningVending(D2Installation installed, Peer self, String process) {
        return isOfficialVending(installed) && installed.uid() == self.uid
                && matchesProcess(self, installed, process);
    }

    static boolean appliesToServiceBind(String callerPackage, ComponentName component,
            ServiceInfo service, int callingUid) {
        if (service == null || component == null || service.applicationInfo == null
                || callingUid < 0 || service.applicationInfo.uid < 0) {
            return true; // Unknown classification must use the authenticated D2 path.
        }
        String permission = service.permission;
        if (permission == null || permission.isEmpty() || callingUid == service.applicationInfo.uid) {
            return true;
        }
        if (CHECK_LICENSE.equals(permission) && VENDING.equals(component.getPackageName())) {
            return true;
        }
        for (String mapped : PermissionMapper.mapToOHAll(permission)) {
            if (!PermissionMapper.isPseudo(mapped)) return true;
        }
        Map<String, Integer> platform = AndroidPackageResolver.frameworkPermissionLevels();
        if (platform.isEmpty() || platform.containsKey(permission)) return true;
        // The package names restrict applicability; the remote endpoint still
        // requires BMS to verify the actual installed owner and caller.
        return callerPackage == null || callerPackage.isEmpty()
                || (cataloguePackage(callerPackage) && cataloguePackage(component.getPackageName()));
    }

    static boolean isLicensingTarget(Target target) {
        return CHECK_LICENSE.equals(target.permission) && VENDING.equals(target.owner.packageName);
    }

    static boolean granted(Proof proof, Target target, String permission) {
        return granted(proof, target, permission, unused -> {});
    }

    static boolean granted(Proof proof, Target target, String permission,
            Consumer<List<D2PermissionPackage>> captureCatalogue) {
        Target licensing = CHECK_LICENSE.equals(permission) && isLicensingTarget(target) ? target : null;
        Decision decision = decide(proof, permission, licensing, captureCatalogue);
        if (decision == Decision.UNKNOWN) {
            // PermissionCheck has a frozen boolean signature. An unavailable
            // authority closes the handshake without the denial frame.
            throw new PermissionUnavailable(new IOException("D2 permission authority unavailable"));
        }
        return decision == Decision.GRANTED;
    }

    static D2OperationPermission.Caller operationCaller(D2UnixSocket socket, Peer peer, Proof proof) {
        return operationCaller(peer, proof, () -> stillCurrent(socket, peer, proof.installation(), null));
    }

    private interface Authority {
        boolean live() throws IOException;
    }

    private static D2OperationPermission.Caller operationCaller(Peer peer, Proof proof,
            Authority authority) {
        return new D2OperationPermission.Caller() {
            public int uid(){return peer.uid;}
            public int pid(){return peer.pid;}
            public D2Installation installation() { return proof.installation(); }
            public String packageName(){
                try{return authority.live()?proof.installation().bundle():null;}
                catch(IOException unavailable){return null;}
            }
            public Decision check(int uid,int pid,String permission) {
            if (uid != peer.uid || pid != peer.pid) return Decision.DENIED;
            try {
                if (!authority.live()) return Decision.UNKNOWN;
                Decision decision = decide(proof, permission, null, null);
                return decision != Decision.GRANTED || authority.live()
                        ? decision : Decision.UNKNOWN;
            } catch (IOException unavailable) {
                return Decision.UNKNOWN;
            }
            }
        };
    }

    static void requireLocalRelay() throws IOException {
        var self = new Peer(android.os.Process.myUid(), android.os.Process.myPid());
        D2Installation first = PackageManagerAdapter.d2Installation(self.uid, GMS);
        if (first == null || first.uid() != self.uid || !GMS.equals(first.bundle())
                || first.user() != self.uid / OH_UID_USER_RANGE
                || !matchesProcess(self, first, GMS)) {
            throw new IOException("D2 relay process unverified");
        }
        PackageParser.Package apk = AndroidPackageResolver.d2ReadInstalledManifest(first);
        if (apk == null || !GMS_SIGNER.equals(signer(first.fingerprint(), apk))
                || !first.equals(PackageManagerAdapter.d2Installation(self.uid, GMS))
                || !matchesProcess(self, first, GMS)) {
            throw new IOException("D2 relay installation unverified");
        }
    }

    private static volatile D2Installation verifiedLocalGms;

    /**
     * Verifies that this running process is the cryptographically pinned official GMS package.
     * Memoizes the verified APK certificate per live BMS installation identity while re-checking
     * live BMS installation and AppMgr process ownership on every call.
     */
    static boolean isVerifiedLocalGmsHost() {
        var self = new Peer(android.os.Process.myUid(), android.os.Process.myPid());
        D2Installation current = PackageManagerAdapter.d2Installation(self.uid, GMS);
        if (current == null || current.uid() != self.uid || !GMS.equals(current.bundle())
                || current.user() != self.uid / OH_UID_USER_RANGE
                || !matchesProcess(self, current, GMS)) {
            verifiedLocalGms = null;
            return false;
        }
        D2Installation cached = verifiedLocalGms;
        if (cached != null && cached.equals(current)) {
            return true;
        }
        PackageParser.Package apk = AndroidPackageResolver.d2ReadInstalledManifest(current);
        if (apk == null || !GMS_SIGNER.equals(signer(current.fingerprint(), apk))
                || !current.equals(PackageManagerAdapter.d2Installation(self.uid, GMS))
                || !matchesProcess(self, current, GMS)) {
            verifiedLocalGms = null;
            return false;
        }
        verifiedLocalGms = current;
        return true;
    }

    static D2Frame.Origin describeOrigin(D2OperationPermission.Caller caller, int pidFd)
            throws IOException {
        if (caller == null) throw new IOException("D2 original caller unavailable");
        int uid = caller.uid(), pid = caller.pid();
        String name = caller.packageName();
        if (name == null || uid < 0 || !D2UnixSocket.pidFdMatchesLiveProcess(pidFd, pid)) {
            throw new IOException("D2 original caller unverified");
        }
        D2Installation installed = PackageManagerAdapter.d2Installation(uid, name);
        if (installed == null || !installed.equals(caller.installation())
                || installed.uid() != uid || !name.equals(installed.bundle())
                || !matchesProcess(new Peer(uid, pid), installed, null)
                || !D2UnixSocket.pidFdMatchesLiveProcess(pidFd, pid)) {
            throw new IOException("D2 original caller no longer verified");
        }
        return new D2Frame.Origin(name, uid, pid, installed.token(), installed.installTime(),
                installed.updateTime(), installed.version());
    }

    static void requireOriginCurrent(D2Frame.Origin origin, int pidFd) throws IOException {
        D2Installation installed = PackageManagerAdapter.d2Installation(origin.uid(), origin.name());
        if (installed == null || installed.uid() != origin.uid()
                || !origin.name().equals(installed.bundle())
                || installed.token() != origin.token() || installed.installTime() != origin.installed()
                || installed.updateTime() != origin.updated() || installed.version() != origin.version()
                || !D2UnixSocket.pidFdMatchesLiveProcess(pidFd, origin.pid())) {
            throw new IOException("D2 original caller no longer verified");
        }
    }

    static D2OperationPermission.Caller forwardedCaller(D2UnixSocket socket, Peer relay, D2Frame frame)
            throws IOException {
        Proof relayProof = authenticate(socket, relay, GMS, GMS);
        if (relayProof == null) throw new IOException("D2 relay identity unverified");
        D2Frame.Origin origin = frame.origin;
        int pidFd = frame.originPidFd();
        Peer peer = new Peer(origin.uid(), origin.pid());
        D2Installation installed = PackageManagerAdapter.d2Installation(origin.uid(), origin.name());
        if (installed == null || installed.uid() != origin.uid() || !origin.name().equals(installed.bundle())
                || installed.user() != relayProof.installation().user()
                || installed.user() != origin.uid() / OH_UID_USER_RANGE
                || installed.token() != origin.token() || installed.installTime() != origin.installed()
                || installed.updateTime() != origin.updated() || installed.version() != origin.version()) {
            throw new IOException("D2 forwarded origin installation unverified");
        }
        Authority current = () -> stillCurrent(socket, relay, relayProof.installation(), GMS)
                && D2UnixSocket.pidFdMatchesLiveProcess(pidFd, peer.pid)
                && installed.equals(PackageManagerAdapter.d2Installation(peer.uid, installed.bundle()))
                && matchesProcess(peer, installed, null)
                && D2UnixSocket.pidFdMatchesLiveProcess(pidFd, peer.pid);
        if (!current.live()) throw new IOException("D2 forwarded origin process unverified");
        // A delegated assertion does not carry its own signing evidence.
        PackageParser.Package apk = AndroidPackageResolver.d2ReadInstalledManifest(installed);
        String digest = apk == null ? null : signer(installed.fingerprint(), apk);
        if (digest == null || !current.live()) throw new IOException("D2 forwarded origin signer unverified");
        return operationCaller(peer, new Proof(installed, digest), current);
    }

    private static Decision decide(Proof proof, String permission, Target licensing,
            Consumer<List<D2PermissionPackage>> captureCatalogue) {
        D2Installation caller = proof.installation();
        if (caller.token() == 0 || permission == null || permission.isEmpty()) return Decision.DENIED;
        boolean hasOhMapping = false;
        try {
            if (licensing != null) {
                return androidPermission(proof, permission, licensing, captureCatalogue)
                        ? Decision.GRANTED : Decision.DENIED;
            }
            for (String ohPermission : PermissionMapper.mapToOHAll(permission)) {
                if (PermissionMapper.isPseudo(ohPermission)) continue;
                int state = nativePermissionState(caller.token(), ohPermission);
                if (state == -1) return Decision.DENIED;
                if (state != 0) return Decision.UNKNOWN;
                hasOhMapping = true;
            }
            return (hasOhMapping ? verifiedRequester(proof, permission) != null
                    : androidPermission(proof, permission, null, null))
                    ? Decision.GRANTED : Decision.DENIED;
        } catch (IOException | LinkageError unavailable) {
            return Decision.UNKNOWN;
        }
    }

    private static PackageParser.Package verifiedRequester(Proof proof, String permission) throws IOException {
        D2Installation caller = proof.installation();
        PackageParser.Package requestingApk = AndroidPackageResolver.d2ReadInstalledManifest(caller);
        if (requestingApk == null) throw new IOException("D2 permission requester unavailable");
        if (!requestingApk.requestedPermissions.contains(permission)
                || !proof.signerDigest().equals(signer(caller.fingerprint(), requestingApk))) {
            return null;
        }
        return requestingApk;
    }

    private static boolean androidPermission(Proof proof, String permission, Target licensing,
            Consumer<List<D2PermissionPackage>> captureCatalogue) throws IOException {
        D2Installation caller = proof.installation();
        PackageParser.Package requestingApk = verifiedRequester(proof, permission);
        if (requestingApk == null) return false;

        Map<String, Integer> framework = AndroidPackageResolver.frameworkPermissionLevels();
        if (framework.isEmpty()) throw new IOException("D2 platform permission definitions unavailable");
        Integer platformLevel = framework.get(permission);
        if (platformLevel != null) {
            if (licensing != null) return false;
            // The adapter has no authoritative AOSP factory/update or
            // partition signature allowlist state for an installed Android APK.
            if (platformLevel != PermissionInfo.PROTECTION_NORMAL) return false;
            requireCurrentInstallation(caller);
            return true;
        }

        final String gmsPin = "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
        final String gsfPin = "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053";
        final boolean triadGservicesRead = licensing == null
                && "com.google.android.providers.gsf.permission.READ_GSERVICES".equals(permission)
                && VENDING.equals(caller.bundle())
                && gsfPin.equals(proof.signerDigest())
                && gsfPin.equals(fingerprint(caller.fingerprint()));
        final boolean triadGservicesWrite = licensing == null
                && "com.google.android.providers.gsf.permission.WRITE_GSERVICES".equals(permission)
                && VENDING.equals(caller.bundle())
                && gsfPin.equals(proof.signerDigest())
                && gsfPin.equals(fingerprint(caller.fingerprint()));
        final boolean triadGservices = triadGservicesRead || triadGservicesWrite;

        List<D2PermissionPackage> packages = PackageManagerAdapter.d2PermissionPackages();
        if (packages == null) return false;
        if (packages.size() >= 8) {
            int workers = Math.min(Math.max(4, Runtime.getRuntime().availableProcessors()), packages.size());
            java.util.concurrent.atomic.AtomicInteger next = new java.util.concurrent.atomic.AtomicInteger(0);
            Thread[] threads = new Thread[workers];
            for (int i = 0; i < workers; i++) {
                threads[i] = new Thread(() -> {
                    for (;;) {
                        int idx = next.getAndIncrement();
                        if (idx >= packages.size()) return;
                        D2PermissionPackage pkg = packages.get(idx);
                        if (!pkg.matches(caller)) {
                            try {
                                AndroidPackageResolver.d2ReadPermissionManifest(pkg, false);
                            } catch (RuntimeException ignored) {
                                // Authoritative serial loop below surfaces any error deterministically.
                            }
                        }
                    }
                }, "D2PermWarm-" + i);
                threads[i].setDaemon(true);
                threads[i].start();
            }
            for (Thread t : threads) {
                try {
                    t.join();
                } catch (InterruptedException ie) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        }
        D2PermissionPackage definingPackage = null;
        D2PermissionPackage secondaryGservicesDefiner = null;
        int protection = -1;
        boolean callerInSnapshot = false;
        String previous = null;
        for (D2PermissionPackage installed : packages) {
            if (installed.bundle().equals(previous)) {
                throw new IOException("D2 permission catalogue contains duplicate installations");
            }
            previous = installed.bundle();
            boolean callerPackage = installed.matches(caller);
            callerInSnapshot |= callerPackage;
            PackageParser.Package apk = callerPackage ? requestingApk
                    : AndroidPackageResolver.d2ReadPermissionManifest(installed, false);
            if (apk == null) throw new IOException("D2 permission catalogue manifest unavailable");
            for (PackageParser.Permission entry : apk.permissions) {
                if (!permission.equals(entry.info.name)) continue;
                if (triadGservices && !entry.tree && definingPackage != null
                        && secondaryGservicesDefiner == null
                        && entry.info.protectionLevel == protection
                        && definingPackage.uid() == installed.uid()
                        && (("com.google.android.gms".equals(definingPackage.bundle())
                                && gmsPin.equals(fingerprint(definingPackage.fingerprint()))
                                && "com.google.android.gsf".equals(installed.bundle())
                                && gsfPin.equals(fingerprint(installed.fingerprint())))
                            || ("com.google.android.gsf".equals(definingPackage.bundle())
                                && gsfPin.equals(fingerprint(definingPackage.fingerprint()))
                                && "com.google.android.gms".equals(installed.bundle())
                                && gmsPin.equals(fingerprint(installed.fingerprint()))))) {
                    if ("com.google.android.gms".equals(installed.bundle())) {
                        secondaryGservicesDefiner = definingPackage;
                        definingPackage = installed;
                    } else {
                        secondaryGservicesDefiner = installed;
                    }
                    continue;
                }
                if (definingPackage != null || entry.tree) return false;
                definingPackage = installed;
                protection = entry.info.protectionLevel;
            }
        }
        if (!callerInSnapshot) throw new IOException("D2 requester is missing from permission catalogue");
        if (definingPackage == null) return false;
        boolean verifiedTriadGservicesRead = false;
        if (licensing != null) {
            if (!VENDING.equals(definingPackage.bundle()) || definingPackage.uid() != licensing.owner.uid
                    || (protection & PermissionInfo.PROTECTION_MASK_BASE) != PermissionInfo.PROTECTION_NORMAL
                    || (protection & ~(PermissionInfo.PROTECTION_MASK_BASE
                            | PermissionInfo.PROTECTION_FLAG_INSTANT)) != 0) return false;
        } else if (triadGservicesRead && protection == PermissionInfo.PROTECTION_NORMAL
                && (("com.google.android.gms".equals(definingPackage.bundle())
                        && gmsPin.equals(fingerprint(definingPackage.fingerprint())))
                    || ("com.google.android.gsf".equals(definingPackage.bundle())
                        && gsfPin.equals(fingerprint(definingPackage.fingerprint()))))) {
            verifiedTriadGservicesRead = true;
        } else if (protection == PermissionInfo.PROTECTION_NORMAL) {
            // OH does not keep install-grant state for an unmapped Android normal
            // permission. A current declaration cannot prove INSTALL_GRANTED.
            List<D2PermissionPackage> latest = PackageManagerAdapter.d2PermissionPackages();
            if (latest == null || !packages.equals(latest)) throw new IOException("Normal permission catalogue changed");
            requireCurrentInstallation(caller);
            throw new IOException("UNVERIFIED_CUSTOM_NORMAL_INSTALL_GRANT");
        } else if (protection != PermissionInfo.PROTECTION_SIGNATURE) {
            return false;
        }

        PackageParser.Package definingApk = definingPackage.matches(caller) ? requestingApk
                : AndroidPackageResolver.d2ReadPermissionManifest(definingPackage, true);
        if (definingApk == null) throw new IOException("D2 permission definer unavailable");
        String definingSigner = signer(definingPackage.fingerprint(), definingApk);
        if (definingSigner == null || !defines(definingApk, permission, protection)) return false;
        if (licensing != null) {
            D2Installation owner = PackageManagerAdapter.d2Installation(licensing.owner.uid, VENDING);
            if (!VENDING_SIGNER.equals(definingSigner) || !isOfficialVending(owner)
                    || !definingPackage.matches(owner)) return false;
        } else {
            if (verifiedTriadGservicesRead) {
                String expectedDefinerPin = "com.google.android.gms".equals(definingPackage.bundle())
                        ? gmsPin : gsfPin;
                if (!expectedDefinerPin.equals(definingSigner)) return false;
            }
            if (!signatureGrant(AndroidPackageResolver.d2VerifiedSigningDetails(definingApk),
                    AndroidPackageResolver.d2VerifiedSigningDetails(requestingApk))) {
                return false;
            }
            if (secondaryGservicesDefiner != null) {
                PackageParser.Package secondaryApk = secondaryGservicesDefiner.matches(caller) ? requestingApk
                        : AndroidPackageResolver.d2ReadPermissionManifest(secondaryGservicesDefiner, true);
                if (secondaryApk == null) throw new IOException("D2 permission definer unavailable");
                String secondarySigner = signer(secondaryGservicesDefiner.fingerprint(), secondaryApk);
                String expectedSecondaryPin = "com.google.android.gms".equals(secondaryGservicesDefiner.bundle())
                        ? gmsPin : gsfPin;
                if (secondarySigner == null || !expectedSecondaryPin.equals(secondarySigner)
                        || !defines(secondaryApk, permission, protection)
                        || !signatureGrant(AndroidPackageResolver.d2VerifiedSigningDetails(secondaryApk),
                                AndroidPackageResolver.d2VerifiedSigningDetails(requestingApk))) {
                    return false;
                }
            }
        }
        // Recheck the whole snapshot: a concurrent installation can add a new
        // declarer even when neither APK examined for signing changed.
        List<D2PermissionPackage> latest = PackageManagerAdapter.d2PermissionPackages();
        if (latest == null) return false;
        if (!packages.equals(latest)) throw new IOException("D2 permission catalogue changed during check");
        requireCurrentInstallation(caller);
        if (licensing != null) captureCatalogue.accept(packages);
        return true;
    }

    private static boolean defines(PackageParser.Package apk, String permission, int protection) {
        int matches = 0;
        for (PackageParser.Permission entry : apk.permissions) {
            if (!permission.equals(entry.info.name)) continue;
            if (entry.tree || protection != entry.info.protectionLevel) return false;
            matches++;
        }
        return matches == 1;
    }

    private static void requireCurrentInstallation(D2Installation caller) throws IOException {
        if (!caller.equals(PackageManagerAdapter.d2Installation(caller.uid(), caller.bundle()))) {
            throw new IOException("D2 requester installation no longer verified");
        }
    }

    private static boolean signatureGrant(SigningDetails definer, SigningDetails requester) {
        return definer != null && requester != null && definer.hasCommonSignerWithCapability(
                requester, SigningDetails.CertCapabilities.PERMISSION);
    }

    private static String fingerprint(String stored) {
        return stored == null ? "" : stored.replace(":", "").toLowerCase(java.util.Locale.ROOT);
    }

    private static String signer(String storedFingerprint, PackageParser.Package apk) {
        Signature[] signatures = apk.mSigningDetails.signatures;
        // A single certificate digest does not describe a multi-signer package.
        if (signatures == null || signatures.length != 1) return null;
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray());
            String actual = java.util.HexFormat.of().formatHex(digest);
            String stored = fingerprint(storedFingerprint);
            return stored.isEmpty() || actual.equals(stored) ? actual : null;
        } catch (NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    }
}
