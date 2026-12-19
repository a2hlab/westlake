package adapter.slice;

import static android.content.pm.PackageManager.PERMISSION_DENIED;
import static android.content.pm.PackageManager.PERMISSION_GRANTED;

import android.app.ActivityThread;
import android.app.slice.ISliceManager;
import android.app.slice.SliceSpec;
import android.content.ContentProvider;
import android.content.ContentResolver;
import android.content.pm.PermissionInfo;
import android.content.pm.ProviderInfo;
import android.content.pm.parsing.FrameworkParsingPackageUtils;
import android.net.Uri;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteException;
import android.os.UserHandle;
import android.text.TextUtils;
import android.util.ArrayMap;

import adapter.appops.AppOpsManagerAdapter;
import adapter.core.AdapterLog;
import adapter.packagemanager.AndroidPackageResolver;
import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PermissionMapper;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * AOSP 17 SliceManagerService answers for an ordinary third-party app.
 *
 * FEATURE_SLICES_DISABLED is not declared on this product, so AOSP's SystemServer would start the service and
 * SliceManager's constructor (ServiceManager.getServiceOrThrow("slice")) would find it.  Without the route the
 * fetcher returned null and the androidx SliceProvider.onCreate NPE'd on getPinnedSlices() during provider install.
 *
 * The service state is the one SliceManagerService keeps: the pinned slices (PinnedSliceState: the slice's provider
 * package, the pinning listeners, the merged specs) and the slice grants (SlicePermissionManager's client table:
 * (package, user) -> (authority, provider user) -> granted path prefixes).  The caller is this app process: its uid,
 * pid and user (AOSP's service sees them for every call), never the identity of a Binder call it is serving.
 *
 * [PARTIAL]
 * - Pins and grants are process-local.  AOSP keeps one table for the device (grants also persisted under
 *   /data/system/slice), so pins and grants made by another process (another app pinning this app's slice, a grant
 *   this app made in another of its processes) are invisible here, and nothing survives the process.
 * - The provider is never told about pins: AOSP posts SliceProvider.METHOD_PIN / METHOD_UNPIN to it from the system
 *   uid (SliceProvider.call refuses any other caller), which this process cannot do, so onSlicePinned /
 *   onSliceUnpinned are not called.  The usage event AOSP reports for pinning another package's slice is not sent.
 * - No package has full slice access: AOSP grants it to the default launcher and the assistant; on this product both
 *   are OH components and no Android package holds the home or assistant role (no Android role state, as
 *   RoleManagerAdapter answers).  The full-access grants of grantPermissionFromUser and applyRestore need
 *   MANAGE_SLICE_PERMISSIONS (signature) or the system uid.
 * - Provider lookups (resolveContentProviderAsUser as the system) know this package's providers from its parsed
 *   manifest and other packages' only when the adapter has parsed them; an unknown authority resolves to no
 *   provider, which every check here treats as "not the owner", so it fails closed.
 * - checkSlicePermission for another uid: its packages come from PackageManagerAdapter.getPackagesForUid (null when
 *   the adapter cannot resolve the uid: answered PERMISSION_DENIED, where AOSP would check that uid's packages or,
 *   for a uid without packages, throw a NullPointerException), and its permissions are not known (an auto-grant
 *   permission counts as not held).
 * - Package lifecycle: grants are kept across a grantee's uninstall or data clear while this provider process lives.
 *   AOSP's receiver removes them on ACTION_PACKAGE_REMOVED (not replacing) and ACTION_PACKAGE_DATA_CLEARED
 *   (SlicePermissionManager.removePkg); no authenticated package-event signal reaches the app process here (the only
 *   candidate is an OH common event any app could publish), so nothing removes them.  Follow-up: an authenticated
 *   package-removal / data-clear signal in the app process.
 *
 * Locking: mLock guards only the tables below.  Package and provider lookups and permission checks run outside it.
 * The token's linkToDeath / unlinkToDeath run under it, in AOSP's order (PinnedSliceState.pin / unpin hold the
 * service lock around them): the tokens are SliceManager's in-process Binders, for which both are local no-ops
 * (Binder.linkToDeath / unlinkToDeath).  isBinderAlive, on a death, runs outside it.  Listener tokens are keyed by identity, as a
 * Binder's or BinderProxy's equals is, so no caller object's method runs under the lock either.
 */
public final class SliceManagerAdapter extends ISliceManager.Stub implements ISliceManager {
    private static final String TAG = "OH_SliceManager";

    private static final String MANAGE_SLICE_PERMISSIONS = "android.permission.MANAGE_SLICE_PERMISSIONS";
    private static final String INTERACT_ACROSS_USERS_FULL = "android.permission.INTERACT_ACROSS_USERS_FULL";

    private static final AdapterLog.RoutedKey ROUTED_PINNED_SLICES =
            AdapterLog.routedKey("slice", "getPinnedSlices", "DEFAULT");

    private static final class Instance {
        static final SliceManagerAdapter SERVICE = new SliceManagerAdapter();
    }

    public static SliceManagerAdapter getInstance() {
        return Instance.SERVICE;
    }

    private final Object mLock = new Object();
    /** SliceManagerService.mPinnedSlicesByUri: the slice Uri with its user id -> its pinned state (mLock). */
    private final ArrayMap<Uri, PinnedSlice> mPinnedSlicesByUri = new ArrayMap<>();
    /**
     * SlicePermissionManager's clients: (package, user) -> (authority, provider user) -> the granted path prefixes
     * (SliceClientPermissions.SliceAuthority.mPaths), guarded by mLock.  The provider-side table only serves
     * getAllPackagesGranted and package removal, which no ISliceManager method reaches.
     */
    private final ArrayMap<PkgUser, ArrayMap<PkgUser, List<String[]>>> mClientGrants = new ArrayMap<>();

    private SliceManagerAdapter() {
        AdapterLog.partial(TAG, "Slice pins and grants are process-local; providers are not told about pins;"
                + " no package has full slice access");
    }

    // ------------------------------------------------------------------ caller facts

    /** The calling uid AOSP's service sees: this app process (never the identity of a call it is serving). */
    private static int callingUid() {
        return Process.myUid();
    }

    private static int callingPid() {
        return Process.myPid();
    }

    /** Binder.getCallingUserHandle().getIdentifier(). */
    private static int callingUserId() {
        return UserHandle.getUserId(callingUid());
    }

    /**
     * Context.checkCallingOrSelfPermission for this app process.
     *
     * AOSP keeps permission state only for the permissions an app requests (AppIdPermissionPolicy
     * .trimPermissionStates clears the rest), so an unrequested permission is never granted, whatever its
     * protection.  The requested list is this package's parsed <uses-permission> list (implicit split permissions
     * included); an unparsed manifest grants nothing.  [PARTIAL] Only the process's own package is read.
     *
     * A requested framework permission whose base protection is normal is granted at install.
     * PackageManagerAdapter.checkPermission is not used: its OH fallback answers granted for any installed bundle.
     * Any other requested permission needs every OH permission it maps to, verified for this process; unmapped and
     * pseudo mappings are denied, so the signature permissions this service asks for (MANAGE_SLICE_PERMISSIONS,
     * INTERACT_ACROSS_USERS_FULL) are never granted to an ordinary app.
     */
    private static boolean hasPermission(String permission) {
        String own = ActivityThread.currentPackageName();
        List<String> requested = own == null ? null : AndroidPackageResolver.requestedPermissions(own);
        if (requested == null || !requested.contains(permission)) {
            return false;
        }
        Integer level = AndroidPackageResolver.frameworkPermissionLevels().get(permission);
        if (level != null && (level & PermissionInfo.PROTECTION_MASK_BASE) == PermissionInfo.PROTECTION_NORMAL) {
            return true;
        }
        String[] mapped = PermissionMapper.mapToOHAll(permission);
        if (mapped.length == 0) {
            return false;
        }
        for (String oh : mapped) {
            if (PermissionMapper.isPseudo(oh)
                    || AppOpsManagerAdapter.verifyOhPermission(callingUid(), null, oh) != PERMISSION_GRANTED) {
                return false;
            }
        }
        return true;
    }

    /**
     * Context.enforceCallingOrSelfPermission(permission, message) for this process: ContextImpl.enforce's text with
     * selfToo and the calling uid.
     */
    private static void enforceCallingOrSelfPermission(String permission, String message) {
        if (!hasPermission(permission)) {
            throw new SecurityException(message + ": Neither user " + callingUid() + " nor current process has "
                    + permission + ".");
        }
    }

    /**
     * Context.checkPermission(permission, pid, uid) of the system server for the uid a caller names.
     * [PARTIAL] Only this process's own permissions are known; another uid's permission counts as not held.
     */
    private static boolean checkPermission(String permission, int pid, int uid) {
        if (permission == null) {
            throw new IllegalArgumentException("permission is null");
        }
        return uid == callingUid() && hasPermission(permission);
    }

    /**
     * verifyCaller: AppOpsManager.checkPackage(callingUid, pkg).  AppOpsService.checkPackage requires a non-null
     * name, then answers MODE_ALLOWED only for a package of the calling uid (verifyAndGetBypass); anything else is
     * the client's SecurityException.
     */
    private static void verifyCaller(String pkg) {
        Objects.requireNonNull(pkg);
        if (!packageBelongsToCaller(pkg)) {
            throw new SecurityException("Package " + pkg + " does not belong to " + callingUid());
        }
    }

    private static boolean packageBelongsToCaller(String packageName) {
        if (packageName.equals(ActivityThread.currentPackageName())) {
            return true;
        }
        return PackageManagerAdapter.getInstance().getPackageUid(packageName, 0, callingUserId()) == callingUid();
    }

    /**
     * hasFullSliceAccess: the default home app, the assistant, or a full-access grant.  [PARTIAL] None applies on
     * this product: the home screen and the assistant are OH components (no Android package holds either role), and
     * full access is granted only by grantPermissionFromUser (MANAGE_SLICE_PERMISSIONS, signature) or a restore
     * (system uid), neither of which an ordinary app can reach.
     */
    private static boolean hasFullSliceAccess(String pkg, int userId) {
        return false;
    }

    // ------------------------------------------------------------------ providers

    /**
     * SliceManagerService.getProviderPkg: resolveContentProviderAsUser(authority, 0, user of the uri) as the system,
     * so no package visibility applies.  null when no enabled provider has the authority.
     */
    private static String getProviderPkg(Uri uri, int user) {
        String providerName = ContentProvider.getUriWithoutUserId(uri).getAuthority();
        return resolveProviderPackage(providerName, ContentProvider.getUserIdFromUri(uri, user));
    }

    /**
     * ComputerEngine.resolveContentProvider: no provider for a user that does not exist (this product runs only
     * the caller's user); flags 0 leaves out a disabled provider.  This package's own providers come from its
     * parsed manifest; another authority from the packages the adapter has parsed ([PARTIAL]: unknown otherwise,
     * answered as no provider).
     */
    private static String resolveProviderPackage(String authority, int userId) {
        if (authority == null || userId != callingUserId()) {
            return null;
        }
        String own = ActivityThread.currentPackageName();
        try {
            ProviderInfo mine = own == null ? null : AndroidPackageResolver.findDeclaredProvider(own, authority);
            if (mine != null) {
                // Authorities are unique on a device, so a disabled own provider means no provider at all.
                return AndroidPackageResolver.isEnabledNow(mine) ? mine.packageName : null;
            }
        } catch (AndroidPackageResolver.StaleProviderDeclaration e) {
            return null;
        }
        ProviderInfo other = AndroidPackageResolver.resolveContentProvider(authority, 0);
        return other == null ? null : other.packageName;
    }

    /** SliceManagerService.enforceOwner. */
    private static void enforceOwner(String pkg, Uri uri, int user) {
        if (!Objects.equals(getProviderPkg(uri, user), pkg) || pkg == null) {
            throw new SecurityException("Caller must own " + uri);
        }
    }

    /** SliceManagerService.enforceAccess: a grant, else the slice's own provider package; then the user. */
    private void enforceAccess(String pkg, Uri uri) {
        if (checkAccess(pkg, uri, callingUid(), callingPid()) != PERMISSION_GRANTED) {
            int userId = ContentProvider.getUserIdFromUri(uri, callingUserId());
            if (!Objects.equals(pkg, getProviderPkg(uri, userId))) {
                throw new SecurityException("Access to slice " + uri + " is required");
            }
        }
        enforceCrossUser(pkg, uri);
    }

    /**
     * SliceManagerService.enforceCrossUser.  On this one-user product another user's slice never gets here: no
     * provider resolves for it and no grant can name it, so the access check above refuses it first.
     */
    private static void enforceCrossUser(String pkg, Uri uri) {
        int user = callingUserId();
        if (ContentProvider.getUserIdFromUri(uri, user) != user) {
            enforceCallingOrSelfPermission(INTERACT_ACROSS_USERS_FULL,
                    "Slice interaction across users requires INTERACT_ACROSS_USERS_FULL");
        }
    }

    private int checkAccess(String pkg, Uri uri, int uid, int pid) {
        return checkSlicePermissionInternal(uri, null, pkg, pid, uid, null);
    }

    // ------------------------------------------------------------------ pins

    /**
     * PinnedSliceState for one slice Uri (with its user id); every field but the final ones is guarded by mLock.  It
     * is also the death recipient of its listeners' tokens (PinnedSliceState.mDeathRecipient), so the recipient goes
     * away with the state when the last listener leaves.
     */
    private final class PinnedSlice implements IBinder.DeathRecipient {
        final Uri mUri;
        /** The slice's provider package when it was first pinned (PinnedSliceState.mPkg); may be null. */
        final String mPkg;
        /**
         * PinnedSliceState.mListeners: token -> pinning package, by identity (a Binder's equals).  AOSP's
         * mPinnedPkgs is never filled, so hasPinOrListener is "a listener remains".
         */
        final Map<IBinder, String> mListeners = new IdentityHashMap<>();
        /** PinnedSliceState.mSupportedSpecs. */
        SliceSpec[] mSupportedSpecs;

        PinnedSlice(Uri uri, String pkg) {
            mUri = uri;
            mPkg = pkg;
        }

        /**
         * PinnedSliceState.pin (caller holds mLock): record the listener, link the token, merge the specs, in AOSP's
         * order and in one critical section.  A null token: the listener is recorded, then linkToDeath throws the
         * NullPointerException before the specs are merged, as in AOSP.  A token already dead stays recorded.
         */
        void pinLocked(String pkg, SliceSpec[] specs, IBinder token) {
            mListeners.put(token, pkg);
            try {
                token.linkToDeath(this, 0);
            } catch (RemoteException e) {
                // AOSP ignores it.
            }
            mergeSpecsLocked(specs);
        }

        /** PinnedSliceState.unpin (caller holds mLock): unlink, drop the listener; true when none remains. */
        boolean unpinLocked(IBinder token) {
            token.unlinkToDeath(this, 0);
            mListeners.remove(token);
            return mListeners.isEmpty();
        }

        /** PinnedSliceState.mergeSpecs (caller holds mLock). */
        void mergeSpecsLocked(SliceSpec[] supportedSpecs) {
            if (mSupportedSpecs == null) {
                mSupportedSpecs = supportedSpecs;
            } else {
                List<SliceSpec> specs = Arrays.asList(mSupportedSpecs);
                mSupportedSpecs = specs.stream().map(s -> {
                    SliceSpec other = findSpec(supportedSpecs, s.getType());
                    if (other == null) return null;
                    if (other.getRevision() < s.getRevision()) {
                        return other;
                    }
                    return s;
                }).filter(s -> s != null).toArray(SliceSpec[]::new);
            }
        }

        /**
         * PinnedSliceState.handleRecheckListeners: drop the dead tokens and, with the last listener, the pinned state
         * (checkSelfRemove).  isBinderAlive runs outside mLock.
         */
        @Override
        public void binderDied() {
            List<IBinder> tokens;
            synchronized (mLock) {
                tokens = new ArrayList<>(mListeners.keySet());
            }
            List<IBinder> dead = new ArrayList<>();
            for (IBinder token : tokens) {
                if (!token.isBinderAlive()) {
                    dead.add(token);
                }
            }
            synchronized (mLock) {
                for (IBinder token : dead) {
                    mListeners.remove(token);
                }
                if (mListeners.isEmpty() && mPinnedSlicesByUri.get(mUri) == this) {
                    mPinnedSlicesByUri.remove(mUri);
                }
            }
        }
    }

    private static SliceSpec findSpec(SliceSpec[] specs, String type) {
        for (SliceSpec spec : specs) {
            if (Objects.equals(spec.getType(), type)) {
                return spec;
            }
        }
        return null;
    }

    @Override
    public Uri[] getPinnedSlices(String pkg) {
        verifyCaller(pkg);
        int callingUser = callingUserId();
        ArrayList<Uri> ret = new ArrayList<>();
        synchronized (mLock) {
            for (PinnedSlice state : mPinnedSlicesByUri.values()) {
                if (Objects.equals(pkg, state.mPkg)) {
                    Uri uri = state.mUri;
                    int userId = ContentProvider.getUserIdFromUri(uri, callingUser);
                    if (userId == callingUser) {
                        ret.add(ContentProvider.getUriWithoutUserId(uri));
                    }
                }
            }
        }
        AdapterLog.Routed ev = AdapterLog.routedFirst(ROUTED_PINNED_SLICES);
        if (ev != null) {
            ev.size(AdapterLog.RoutedField.RESULT, "array", ret.size())
                    .token(AdapterLog.RoutedField.BRANCH, "PROCESS_LOCAL").emit();
        }
        return ret.toArray(new Uri[ret.size()]);
    }

    @Override
    public void pinSlice(String pkg, Uri uri, SliceSpec[] specs, IBinder token) {
        verifyCaller(pkg);
        enforceAccess(pkg, uri);
        int user = callingUserId();
        uri = ContentProvider.maybeAddUserId(uri, user);
        String slicePkg = getProviderPkg(uri, user);
        // Binder hands the service its own copy of the array.
        SliceSpec[] supported = specs == null ? null : specs.clone();
        synchronized (mLock) {
            PinnedSlice slice = mPinnedSlicesByUri.get(uri);
            if (slice == null) {
                slice = new PinnedSlice(uri, slicePkg);
                mPinnedSlicesByUri.put(uri, slice);
            }
            slice.pinLocked(pkg, supported, token);
        }
        // [PARTIAL] AOSP then posts METHOD_PIN to the provider from the system uid and, for another package's slice,
        // a usage event; neither is possible here.
    }

    @Override
    public void unpinSlice(String pkg, Uri uri, IBinder token) {
        verifyCaller(pkg);
        enforceAccess(pkg, uri);
        uri = ContentProvider.maybeAddUserId(uri, callingUserId());
        boolean notPinned = false;
        synchronized (mLock) {
            PinnedSlice slice = mPinnedSlicesByUri.get(uri);
            if (slice == null) {
                // getPinnedSlice's IllegalStateException, which unpinSlice catches and logs (after this section).
                notPinned = true;
            } else if (slice.unpinLocked(token)) {
                // removePinnedSlice: the state, and with it its death recipient, goes.
                mPinnedSlicesByUri.remove(uri);
            }
        }
        if (notPinned) {
            AdapterLog.w(TAG, String.format("Slice %s not pinned", uri.toString()));
            return;
        }
        // [PARTIAL] AOSP then posts METHOD_UNPIN to the provider from the system uid.
    }

    @Override
    public SliceSpec[] getPinnedSpecs(Uri uri, String pkg) {
        verifyCaller(pkg);
        enforceAccess(pkg, uri);
        uri = ContentProvider.maybeAddUserId(uri, callingUserId());
        PinnedSlice slice;
        SliceSpec[] specs = null;
        synchronized (mLock) {
            slice = mPinnedSlicesByUri.get(uri);
            if (slice != null) {
                specs = slice.mSupportedSpecs;
            }
        }
        if (slice == null) {
            throw new IllegalStateException(String.format("Slice %s not pinned", uri.toString()));
        }
        // Binder hands the caller its own copy.
        return specs == null ? null : specs.clone();
    }

    @Override
    public boolean hasSliceAccess(String pkg) {
        verifyCaller(pkg);
        return hasFullSliceAccess(pkg, callingUserId());
    }

    // ------------------------------------------------------------------ grants

    /** SlicePermissionManager.PkgUser: a package or authority name with a user, validated as AOSP does. */
    private static final class PkgUser {
        final String mPkg;
        final int mUserId;

        PkgUser(String pkg, int userId) {
            mPkg = pkg;
            mUserId = userId;
            String error = FrameworkParsingPackageUtils.validateName(mPkg, false, true);
            if (!TextUtils.isEmpty(error)) {
                throw new IllegalArgumentException(error);
            }
        }

        @Override
        public int hashCode() {
            return mPkg.hashCode() + mUserId;
        }

        @Override
        public boolean equals(Object obj) {
            if (!getClass().equals(obj != null ? obj.getClass() : null)) return false;
            PkgUser other = (PkgUser) obj;
            return Objects.equals(other.mPkg, mPkg) && other.mUserId == mUserId;
        }
    }

    /** SliceClientPermissions.SliceAuthority.isPathPrefixMatch. */
    private static boolean isPathPrefixMatch(String[] prefix, String[] path) {
        final int prefixSize = prefix.length;
        if (path.length < prefixSize) return false;
        for (int i = 0; i < prefixSize; i++) {
            if (!Objects.equals(path[i], prefix[i])) {
                return false;
            }
        }
        return true;
    }

    /** The grant paths of one client authority, created empty when missing (getOrCreateAuthority; mLock). */
    private List<String[]> pathsLocked(PkgUser client, PkgUser authority) {
        return mClientGrants.computeIfAbsent(client, c -> new ArrayMap<>())
                .computeIfAbsent(authority, a -> new ArrayList<>());
    }

    /** SlicePermissionManager.grantSliceAccess (client side; SliceAuthority.addPath). */
    private void grantSliceAccess(String pkg, int userId, String providerPkg, int providerUser, Uri uri) {
        PkgUser pkgUser = new PkgUser(pkg, userId);
        PkgUser providerPkgUser = new PkgUser(providerPkg, providerUser);
        PkgUser authority = new PkgUser(uri.getAuthority(), providerPkgUser.mUserId);
        List<String> path = uri.getPathSegments();
        String[] pathSegs = path.toArray(new String[path.size()]);
        synchronized (mLock) {
            List<String[]> paths = pathsLocked(pkgUser, authority);
            for (int i = paths.size() - 1; i >= 0; i--) {
                String[] existing = paths.get(i);
                if (isPathPrefixMatch(existing, pathSegs)) {
                    // Nothing to add here.
                    return;
                }
                if (isPathPrefixMatch(pathSegs, existing)) {
                    paths.remove(i);
                }
            }
            paths.add(pathSegs);
        }
    }

    /** SlicePermissionManager.revokeSliceAccess (SliceAuthority.removePath). */
    private void revokeSliceAccess(String pkg, int userId, String providerPkg, int providerUser, Uri uri) {
        PkgUser pkgUser = new PkgUser(pkg, userId);
        PkgUser providerPkgUser = new PkgUser(providerPkg, providerUser);
        PkgUser authority = new PkgUser(uri.getAuthority(), providerPkgUser.mUserId);
        List<String> path = uri.getPathSegments();
        String[] pathSegs = path.toArray(new String[path.size()]);
        synchronized (mLock) {
            List<String[]> paths = pathsLocked(pkgUser, authority);
            for (int i = paths.size() - 1; i >= 0; i--) {
                if (isPathPrefixMatch(pathSegs, paths.get(i))) {
                    paths.remove(i);
                }
            }
        }
    }

    /**
     * SlicePermissionManager.hasPermission: full access (never set here), else SliceClientPermissions.hasPermission
     * for the Uri without its user id under the provider user: a content Uri whose path starts with a granted path.
     */
    private boolean hasSliceGrant(String pkg, int userId, Uri uri) {
        PkgUser pkgUser = new PkgUser(pkg, userId);
        int providerUserId = ContentProvider.getUserIdFromUri(uri, userId);
        Uri bare = ContentProvider.getUriWithoutUserId(uri);
        if (!Objects.equals(ContentResolver.SCHEME_CONTENT, bare.getScheme())) return false;
        PkgUser authority = new PkgUser(bare.getAuthority(), providerUserId);
        List<String> path = bare.getPathSegments();
        String[] pathSegs = path.toArray(new String[path.size()]);
        synchronized (mLock) {
            ArrayMap<PkgUser, List<String[]>> auths = mClientGrants.get(pkgUser);
            List<String[]> paths = auths == null ? null : auths.get(authority);
            if (paths == null) {
                return false;
            }
            for (String[] p : paths) {
                if (isPathPrefixMatch(p, pathSegs)) {
                    return true;
                }
            }
            return false;
        }
    }

    @Override
    public void grantSlicePermission(String pkg, String toPkg, Uri uri) {
        verifyCaller(pkg);
        int user = callingUserId();
        enforceOwner(pkg, uri, user);
        grantSliceAccess(toPkg, user, pkg, user, uri);
    }

    @Override
    public void revokeSlicePermission(String pkg, String toPkg, Uri uri) {
        verifyCaller(pkg);
        int user = callingUserId();
        enforceOwner(pkg, uri, user);
        revokeSliceAccess(toPkg, user, pkg, user, uri);
    }

    @Override
    public int checkSlicePermission(Uri uri, String callingPkg, int pid, int uid, String[] autoGrantPermissions)
            throws RemoteException {
        return checkSlicePermissionInternal(uri, callingPkg, null, pid, uid, autoGrantPermissions);
    }

    private int checkSlicePermissionInternal(Uri uri, String callingPkg, String pkg, int pid, int uid,
            String[] autoGrantPermissions) {
        int userId = UserHandle.getUserId(uid);
        if (pkg == null) {
            String[] packages = packagesForUid(uid);
            if (packages == null) {
                // [PARTIAL] See the class comment: an unresolvable uid is denied.
                AdapterLog.partial(TAG, "checkSlicePermission: packages of uid " + uid + " unknown -> denied");
                return PERMISSION_DENIED;
            }
            for (String p : packages) {
                if (checkSlicePermissionInternal(uri, callingPkg, p, pid, uid, autoGrantPermissions)
                        == PERMISSION_GRANTED) {
                    return PERMISSION_GRANTED;
                }
            }
            return PERMISSION_DENIED;
        }
        if (hasFullSliceAccess(pkg, userId)) {
            return PERMISSION_GRANTED;
        }
        if (hasSliceGrant(pkg, userId, uri)) {
            return PERMISSION_GRANTED;
        }
        if (autoGrantPermissions != null && callingPkg != null) {
            // Need to own the Uri to call in with permissions to grant.
            enforceOwner(callingPkg, uri, userId);
            verifyCaller(callingPkg);
            for (String perm : autoGrantPermissions) {
                if (checkPermission(perm, pid, uid)) {
                    int providerUser = ContentProvider.getUserIdFromUri(uri, userId);
                    String providerPkg = getProviderPkg(uri, providerUser);
                    grantSliceAccess(pkg, userId, providerPkg, providerUser, uri);
                    return PERMISSION_GRANTED;
                }
            }
        }
        return PERMISSION_DENIED;
    }

    /** PackageManager.getPackagesForUid as the system (the adapter's facts; null when the uid is unknown here). */
    private static String[] packagesForUid(int uid) {
        try {
            return PackageManagerAdapter.getInstance().getPackagesForUid(uid);
        } catch (RemoteException e) {
            throw e.rethrowFromSystemServer();
        }
    }

    @Override
    public void grantPermissionFromUser(Uri uri, String pkg, String callingPkg, boolean allSlices) {
        verifyCaller(callingPkg);
        enforceCallingOrSelfPermission(MANAGE_SLICE_PERMISSIONS, "Slice granting requires MANAGE_SLICE_PERMISSIONS");
        // A holder (SystemUI's slice permission dialog) is not an ordinary app.
        throw deferred("grantPermissionFromUser");
    }

    // ------------------------------------------------------------------ backup

    @Override
    public byte[] getBackupPayload(int user) {
        if (callingUid() != Process.SYSTEM_UID) {
            throw new SecurityException("Caller must be system");
        }
        throw deferred("getBackupPayload");
    }

    @Override
    public void applyRestore(byte[] payload, int user) {
        if (callingUid() != Process.SYSTEM_UID) {
            throw new SecurityException("Caller must be system");
        }
        throw deferred("applyRestore");
    }

    /**
     * A caller AOSP would serve past its checks (a MANAGE_SLICE_PERMISSIONS holder, the system uid) needs slice
     * service state this product does not have: deferred with a WARN, never a fake answer.
     */
    private static SecurityException deferred(String operation) {
        String message = operation + " requires the Android slice service";
        AdapterLog.deferred(TAG, message);
        return new SecurityException(message);
    }
}
