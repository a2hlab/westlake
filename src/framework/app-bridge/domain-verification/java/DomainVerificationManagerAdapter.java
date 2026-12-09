package adapter.domainverification;

import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.Manifest;
import android.app.ActivityThread;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageParser;
import android.content.pm.PermissionInfo;
import android.content.pm.verify.domain.DomainOwner;
import android.content.pm.verify.domain.DomainSet;
import android.content.pm.verify.domain.DomainVerificationInfo;
import android.content.pm.verify.domain.DomainVerificationManager;
import android.content.pm.verify.domain.DomainVerificationState;
import android.content.pm.verify.domain.DomainVerificationUserState;
import android.content.pm.verify.domain.DomainVerificationUtils;
import android.content.pm.verify.domain.IDomainVerificationManager;
import android.os.Binder;
import android.os.Bundle;
import android.os.Process;
import android.os.ServiceSpecificException;
import android.os.UserHandle;
import android.text.TextUtils;
import android.util.ArrayMap;
import android.util.ArraySet;
import android.util.Patterns;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.core.BootFlags;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * AOSP DomainVerificationManagerStub / DomainVerificationService answers for an ordinary app on a
 * product with no domain verification agent and no user link selections.
 *
 * The app's own state is real: its web hosts come from its parsed manifest exactly as
 * DomainVerificationCollector.collectAllWebDomains collects them, and each host is
 * DOMAIN_STATE_NONE because nothing on this product verifies or selects hosts.  The other methods
 * are AOSP's ordinary-caller answers (permission denials with AOSP's texts, or AOSP's empty result).
 */
public final class DomainVerificationManagerAdapter extends IDomainVerificationManager.Stub
        implements IDomainVerificationManager {
    private static final String TAG = "OH_DomainVerification";

    // DomainVerificationCollector.DOMAIN_NAME_WITH_WILDCARD and MAX_DOMAINS_BYTE_SIZE.
    private static final Pattern DOMAIN_NAME_WITH_WILDCARD =
            Pattern.compile("(\\*\\.)?" + Patterns.DOMAIN_NAME.pattern());
    private static final int MAX_DOMAINS_BYTE_SIZE = 1024 * 1024;

    private static final AdapterLog.RoutedKey ROUTED_USER_STATE =
            AdapterLog.routedKey("domain_verification", "getDomainVerificationUserState", "DEFAULT");

    private static final class Instance {
        static final DomainVerificationManagerAdapter SERVICE = new DomainVerificationManagerAdapter();
    }

    public static DomainVerificationManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private DomainVerificationManagerAdapter() {
        AdapterLog.partial(TAG, "No domain verification agent or user link selection store;"
                + " own-package hosts are DOMAIN_STATE_NONE");
    }

    // ------------------------------------------------------------------ caller facts

    private static int callingUid() {
        return Binder.getCallingUid();
    }

    /**
     * Context.checkPermission for the in-process caller.  A requested normal permission is granted
     * at install (the PM adapter's NormalPermissionPolicy); any other permission needs every OH
     * permission it maps to, verified for this process.  Unmapped and pseudo mappings are denied,
     * so the signature permissions this service asks for are never granted to an ordinary app.
     * ActivityManager.checkComponentPermission grants root and system every permission; shell holds
     * what com.android.shell is granted (only the permissions this service checks are modelled).
     */
    private static boolean hasPermission(String permission) {
        int uid = callingUid();
        if (uid == Process.ROOT_UID || uid == Process.SYSTEM_UID) {
            return true;
        }
        if (uid == Process.SHELL_UID) {
            return SHELL_PERMISSIONS.contains(permission);
        }
        if (uid != Process.myUid()) {
            return false;
        }
        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);
        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {
            String own = ActivityThread.currentPackageName();
            return own != null && PackageManagerAdapter.getInstance().checkPermission(permission, own,
                    UserHandle.myUserId()) == PERMISSION_GRANTED;
        }
        String[] mapped = PermissionMapper.mapToOHAll(permission);
        if (mapped.length == 0) {
            return false;
        }
        for (String oh : mapped) {
            if (PermissionMapper.isPseudo(oh)
                    || AppOpsManagerAdapter.verifyOhPermission(uid, null, oh) != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    /**
     * [PARTIAL] The permissions this service checks that com.android.shell holds: QUERY_ALL_PACKAGES and
     * INTERACT_ACROSS_USERS from its manifest, and DOMAIN_VERIFICATION_AGENT (internal|privileged), which it
     * requests and which privapp-permissions-platform.xml allowlists for it.  Shell does not hold
     * UPDATE_DOMAIN_VERIFICATION_USER_SELECTION, QUERY_DOMAIN_VERIFICATION or INTENT_FILTER_VERIFICATION_AGENT.
     * DUMP is left out: its only check here (assertApprovedQuerent) lets shell through by uid first.
     */
    private static final Set<String> SHELL_PERMISSIONS = Set.of(
            Manifest.permission.DOMAIN_VERIFICATION_AGENT, Manifest.permission.QUERY_ALL_PACKAGES,
            Manifest.permission.INTERACT_ACROSS_USERS);

    /**
     * The uids that assertApprovedVerifier and assertApprovedQuerent let through by uid (ROOT, SHELL,
     * SYSTEM).  Past those gates they need state this product does not keep, so every path where AOSP
     * would go on to serve them ends in {@link #deferred}.  The other checks are permission checks, which
     * {@link #hasPermission} answers per uid.
     */
    private static boolean isPrivileged(int uid) {
        return uid == Process.ROOT_UID || uid == Process.SHELL_UID || uid == Process.SYSTEM_UID;
    }

    /** ContextImpl.enforce with selfToo = false (Context.enforcePermission(permission, pid, uid, message)). */
    private static void enforcePermission(String permission, String message) {
        if (!hasPermission(permission)) {
            throw new SecurityException(message + ": uid " + callingUid() + " does not have " + permission + ".");
        }
    }

    /**
     * A caller AOSP would serve past its checks (root, shell, system, or a granted privileged permission)
     * needs state this product does not keep: [DEFERRED] with a WARN, never a fake answer.
     */
    private static SecurityException deferred(String operation) {
        String message = operation + " requires an Android domain verification state store";
        AdapterLog.deferred(TAG, message);
        return new SecurityException(message);
    }

    /** UserManagerService.exists: the product has one Android user. */
    private static boolean doesUserExist(int userId) {
        return userId == UserHandle.myUserId();
    }

    /** DomainVerificationManagerStub.rethrow of DomainVerificationUtils.throwPackageUnavailable. */
    private static ServiceSpecificException packageUnavailable() {
        return new ServiceSpecificException(DomainVerificationManager.INTERNAL_ERROR_NAME_NOT_FOUND);
    }

    /**
     * DomainVerificationEnforcer.assertApprovedVerifier.  ROOT, SHELL and SYSTEM are allowed by uid; any other
     * caller needs the agent permissions and must be the verifier, which this product does not have.
     */
    private static void assertApprovedVerifier() {
        int uid = callingUid();
        if (isPrivileged(uid)) {
            return;
        }
        boolean legacyAgent = false;
        if (!hasPermission(Manifest.permission.DOMAIN_VERIFICATION_AGENT)) {
            legacyAgent = hasPermission(Manifest.permission.INTENT_FILTER_VERIFICATION_AGENT);
            if (!legacyAgent) {
                throw new SecurityException("Caller " + uid + " does not hold "
                        + Manifest.permission.DOMAIN_VERIFICATION_AGENT);
            }
        }
        if (!legacyAgent) {
            enforcePermission(Manifest.permission.QUERY_ALL_PACKAGES,
                    "Caller " + uid + " does not hold " + Manifest.permission.QUERY_ALL_PACKAGES);
        }
        // DomainVerificationProxy.isCallerVerifier: this product has no verifier package.
        throw new SecurityException("Caller " + uid + " is not the approved domain verification agent");
    }

    /** DomainVerificationEnforcer.assertApprovedUserSelector, up to its package visibility answer. */
    private static void assertApprovedUserSelector(int targetUserId) {
        int callingUserId = UserHandle.myUserId();
        if (callingUserId != targetUserId) {
            enforcePermission(Manifest.permission.INTERACT_ACROSS_USERS,
                    "Caller is not allowed to edit other users");
        }
        enforcePermission(Manifest.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION,
                "Caller is not allowed to edit user selections");
        assertUsersExist(callingUserId, targetUserId);
    }

    /** The doesUserExist pair every DomainVerificationEnforcer check ends with. */
    private static void assertUsersExist(int callingUserId, int targetUserId) {
        if (!doesUserExist(callingUserId)) {
            throw new SecurityException("User " + callingUserId + " does not exist");
        } else if (!doesUserExist(targetUserId)) {
            throw new SecurityException("User " + targetUserId + " does not exist");
        }
    }

    // ------------------------------------------------------------------ IDomainVerificationManager

    @Override
    public List<String> queryValidVerificationPackageNames() {
        assertApprovedVerifier();
        throw deferred("queryValidVerificationPackageNames");
    }

    @Override
    public DomainVerificationInfo getDomainVerificationInfo(String packageName) {
        // DomainVerificationEnforcer.assertApprovedQuerent for a caller that is not the verifier.
        int uid = callingUid();
        if (!isPrivileged(uid)) {
            if (BootFlags.redactWebOtpSmsApi()) {
                if (!hasPermission(Manifest.permission.QUERY_DOMAIN_VERIFICATION)
                        && !hasPermission(Manifest.permission.DUMP)) {
                    throw new SecurityException("Caller " + uid
                            + " does not have any of the following permission:"
                            + " QUERY_DOMAIN_VERIFICATION, DUMP");
                }
            } else {
                enforcePermission(Manifest.permission.DUMP,
                        "Caller " + uid + " is not allowed to query domain verification state");
            }
        }
        throw deferred("getDomainVerificationInfo");
    }

    @Override
    public DomainVerificationUserState getDomainVerificationUserState(String packageName, int userId) {
        // DomainVerificationEnforcer.assertApprovedUserStateQuerent.
        int callingUserId = UserHandle.myUserId();
        if (callingUserId != userId) {
            enforcePermission(Manifest.permission.INTERACT_ACROSS_USERS,
                    "Caller is not allowed to edit other users");
        }
        assertUsersExist(callingUserId, userId);
        String own = ActivityThread.currentPackageName();
        if (packageName == null || !packageName.equals(own)) {
            // filterAppAccess for another package needs the AOSP visibility rules, which the
            // adapter's canPackageQuery does not model: answer as for a filtered package.
            AdapterLog.partial(TAG, "getDomainVerificationUserState: package visibility not modeled;"
                    + " another package is answered as filtered");
            throw packageUnavailable();
        }
        // [PARTIAL] The resolver parses the base APK only, so hosts declared only in split APKs are not
        // collected (AOSP's AndroidPackage merges the splits' activities).
        PackageParser.Package pkg = AndroidPackageResolver.parseApk(AndroidPackageResolver.locateApk(own));
        String branch = "PARSED_MANIFEST";
        ArraySet<String> webDomains;
        if (pkg == null) {
            branch = "NO_PARSED_PACKAGE";
            AdapterLog.partial(TAG, "getDomainVerificationUserState: own manifest not parsed; no hosts");
            webDomains = new ArraySet<>();
        } else {
            webDomains = collectAllWebDomains(pkg);
        }
        // No verifier sets VERIFIED and no user selection sets SELECTED on this product.
        Map<String, Integer> domains = new ArrayMap<>(webDomains.size());
        for (int i = 0; i < webDomains.size(); i++) {
            domains.put(webDomains.valueAt(i), DomainVerificationUserState.DOMAIN_STATE_NONE);
        }
        DomainVerificationUserState state = new DomainVerificationUserState(domainSetId(own, userId),
                own, UserHandle.of(userId), true /* no user state: link handling allowed */, domains);
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_USER_STATE);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "map", domains.size())
                    .token(AdapterLog.RoutedField.BRANCH, branch)
                    .token(AdapterLog.RoutedField.OWNER, "BOUND_PACKAGE").emit();
        }
        return state;
    }

    @Override
    public List<DomainOwner> getOwnersForDomain(String domain, int userId, boolean includeUnverifiedOwners) {
        Objects.requireNonNull(domain);
        // DomainVerificationEnforcer.assertOwnerQuerent.
        int uid = callingUid();
        if (UserHandle.myUserId() != userId) {
            enforcePermission(Manifest.permission.INTERACT_ACROSS_USERS,
                    "Caller is not allowed to query other users");
        }
        enforcePermission(Manifest.permission.QUERY_ALL_PACKAGES,
                "Caller " + uid + " does not hold " + Manifest.permission.QUERY_ALL_PACKAGES);
        if (BootFlags.redactWebOtpSmsApi()) {
            if (!hasPermission(Manifest.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION)
                    && !hasPermission(Manifest.permission.QUERY_DOMAIN_VERIFICATION)) {
                throw new SecurityException("Caller " + uid + " does not have any of the following permission: "
                        + "UPDATE_DOMAIN_VERIFICATION_USER_SELECTION, QUERY_DOMAIN_VERIFICATION.");
            }
        } else {
            enforcePermission(Manifest.permission.UPDATE_DOMAIN_VERIFICATION_USER_SELECTION,
                    "Caller is not allowed to query user selections");
        }
        assertUsersExist(UserHandle.myUserId(), userId);
        throw deferred("getOwnersForDomain");
    }

    @Override
    public int setDomainVerificationStatus(String domainSetId, DomainSet domains, int state) {
        // DomainVerificationManagerStub: UUID.fromString(domainSetId), then domainSet.getDomains().
        UUID.fromString(domainSetId);
        domains.getDomains();
        // DomainVerificationService.setDomainVerificationStatus checks the state before the caller.
        if (state < DomainVerificationState.STATE_FIRST_VERIFIER_DEFINED
                && state != DomainVerificationState.STATE_SUCCESS) {
            throw new IllegalArgumentException("Caller is not allowed to set state code " + state);
        }
        assertApprovedVerifier();
        throw deferred("setDomainVerificationStatus");
    }

    @Override
    public void setDomainVerificationLinkHandlingAllowed(String packageName, boolean allowed, int userId) {
        assertApprovedUserSelector(userId);
        throw deferred("setDomainVerificationLinkHandlingAllowed");
    }

    @Override
    public int setDomainVerificationUserSelection(String domainSetId, DomainSet domains, boolean enabled,
            int userId) {
        UUID.fromString(domainSetId);
        domains.getDomains();
        assertApprovedUserSelector(userId);
        throw deferred("setDomainVerificationUserSelection");
    }

    @Override
    public void setUriRelativeFilterGroups(String packageName, Bundle domainToGroupsBundle) {
        // Context.enforceCallingOrSelfPermission: ContextImpl.enforce with selfToo = true.
        if (!hasPermission(Manifest.permission.DOMAIN_VERIFICATION_AGENT)) {
            throw new SecurityException("Caller " + callingUid() + " does not hold "
                    + Manifest.permission.DOMAIN_VERIFICATION_AGENT + ": Neither user " + callingUid()
                    + " nor current process has " + Manifest.permission.DOMAIN_VERIFICATION_AGENT + ".");
        }
        // DomainVerificationService.setUriRelativeFilterGroups: an empty bundle returns before any state.
        if (domainToGroupsBundle.isEmpty()) {
            return;
        }
        throw deferred("setUriRelativeFilterGroups");
    }

    @Override
    public Bundle getUriRelativeFilterGroups(String packageName, List<String> domains) {
        // No enforcement in AOSP; groups exist only after a verifier sets them, and none exists here.
        return new Bundle();
    }

    // ------------------------------------------------------------------ helpers

    /**
     * The domain set id.  [PARTIAL] AOSP assigns a random UUID per install (DomainVerificationPkgState),
     * keeps it across reboots and gives a reinstall a new one; this product has no such store, so the id
     * is a name-based UUID of the package name and user only.  The same package and user therefore get the
     * SAME id on every device and across reinstalls, where AOSP's would differ.
     */
    static UUID domainSetId(String packageName, int userId) {
        return UUID.nameUUIDFromBytes(("domain_verification:" + packageName + ":" + userId)
                .getBytes(StandardCharsets.UTF_8));
    }

    /** DomainVerificationCollector.collectAllWebDomains: collectDomainsInternal(checkAutoVerify=false, valid=true). */
    static ArraySet<String> collectAllWebDomains(PackageParser.Package pkg) {
        ArraySet<String> domains = new ArraySet<>();
        int totalSize = 0;
        boolean underMaxSize = true;
        List<PackageParser.Activity> activities = pkg.activities;
        int activitiesSize = activities.size();
        for (int activityIndex = 0; activityIndex < activitiesSize && underMaxSize; activityIndex++) {
            List<PackageParser.ActivityIntentInfo> intents = activities.get(activityIndex).intents;
            int intentsSize = intents.size();
            for (int intentIndex = 0; intentIndex < intentsSize && underMaxSize; intentIndex++) {
                IntentFilter intentFilter = intents.get(intentIndex);
                if (!intentFilter.hasCategory(Intent.CATEGORY_DEFAULT)
                        || !intentFilter.handlesWebUris(false)) {
                    continue;
                }
                int authorityCount = intentFilter.countDataAuthorities();
                for (int index = 0; index < authorityCount && underMaxSize; index++) {
                    String host = intentFilter.getDataAuthority(index).getHost();
                    if (isValidHost(host)) {
                        totalSize += DomainVerificationUtils.estimatedByteSizeOf(host);
                        underMaxSize = totalSize < MAX_DOMAINS_BYTE_SIZE;
                        domains.add(host);
                    }
                }
            }
        }
        return domains;
    }

    private static boolean isValidHost(String host) {
        return !TextUtils.isEmpty(host) && DOMAIN_NAME_WITH_WILDCARD.matcher(host).matches();
    }
}
