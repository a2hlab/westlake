import adapter.contentprovider.GservicesProviderPolicy;
import adapter.contentprovider.GservicesProviderPolicy.Provider;
import adapter.contentprovider.GservicesProviderPolicy.Status;
import adapter.packagemanager.BmsInstallationIdentity;
import adapter.packagemanager.GmsPackageVisibility;
import adapter.packagemanager.GmsPackageVisibility.Caller;
import adapter.packagemanager.GmsPackageVisibility.PackageFacts;
import adapter.packagemanager.GmsPackageVisibility.Reason;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Synthetic installed metadata only. This test neither opens a GMS database nor runs an APK. */
public final class GmsM403PolicyTest {
    private static int checks;
    private static Set<String> set(String... values) {
        return new HashSet<>(Arrays.asList(values));
    }
    private static void check(boolean condition, String message) {
        checks++;
        if (!condition) throw new AssertionError(message);
    }
    private static void throwsType(Class<? extends Throwable> type, Runnable action, String message) {
        checks++;
        try { action.run(); }
        catch (Throwable error) {
            if (type.isInstance(error)) return;
            throw new AssertionError(message + ": wrong error", error);
        }
        throw new AssertionError(message + ": accepted");
    }
    private static PackageFacts facts(String name, int uid, int user, long generation,
            boolean force, boolean filtering, Set<String> permissions, Set<String> packages,
            Set<String> components, Set<String> installers, Set<String> libraries,
            Set<String> interactions) {
        return new PackageFacts(uid, user, name, generation, force, filtering, permissions,
                packages, components, installers, libraries, interactions);
    }
    private static PackageFacts ordinary(String name, int uid) {
        return facts(name, uid, 0, 1, false, true, set(), set(), set(), set(), set(), set());
    }
    private static GmsPackageVisibility policy(PackageFacts caller, PackageFacts... others) {
        List<PackageFacts> rows = new ArrayList<>();
        rows.add(caller);
        rows.addAll(Arrays.asList(others));
        return new GmsPackageVisibility(rows);
    }
    private static PackageFacts with(int kind) {
        return facts("a", 100, 0, 1, false, true,
                kind == 0 ? set(GmsPackageVisibility.QUERY_ALL) : set(),
                kind == 1 ? set("b") : set(), kind == 2 ? set("b") : set(),
                kind == 3 ? set("b") : set(), kind == 4 ? set("b") : set(),
                kind == 5 ? set("b") : set());
    }
    private static void visibility() {
        Caller caller = new Caller(100, 0, "a", 1);
        PackageFacts a = ordinary("a", 100), b = ordinary("b", 200);
        GmsPackageVisibility p = policy(a, b, ordinary("sibling", 100));
        check(p.reason(caller, 0, "a") == Reason.SELF_UID, "self");
        check(p.canQuery(caller, 0, "sibling"), "same UID");
        check(!p.canQuery(caller, 0, "b"), "ordinary package hidden");
        check(!p.canQuery(caller, 0, "absent"), "unknown package not installed");
        check(!p.canQuery(caller, 10, "b"), "other user");
        PackageFacts cross = facts("cross", 12345, 10, 1, true, true,
                set(), set(), set(), set(), set(), set());
        check(!policy(a, b, cross).canQuery(caller, 10, "cross"),
                "force-queryable does not bypass user boundary");
        throwsType(SecurityException.class,
                () -> p.canQuery(new Caller(200, 0, "a", 1), 0, "b"), "forged caller UID");
        throwsType(SecurityException.class,
                () -> p.canQuery(new Caller(100, 0, "a", 2), 0, "b"), "stale generation");
        throwsType(SecurityException.class,
                () -> p.canQuery(new Caller(100, 0, "missing", 1), 0, "b"), "uninstalled caller");
        Reason[] reasons = {Reason.QUERY_ALL_PACKAGES, Reason.QUERIES_PACKAGE,
                Reason.QUERIES_COMPONENT, Reason.INSTALL_RELATION, Reason.USES_LIBRARY,
                Reason.INTERACTION};
        for (int i = 0; i < reasons.length; i++) {
            GmsPackageVisibility scoped = policy(with(i), b, ordinary("hidden", 300));
            check(scoped.reason(caller, 0, "b") == reasons[i], "visibility evidence " + i);
            if (i != 0) check(!scoped.canQuery(caller, 0, "hidden"), "scope of evidence " + i);
            check(!scoped.canQuery(caller, 0, "absent"), "query-all cannot install a package");
        }
        PackageFacts force = facts("b", 200, 0, 1, true, true,
                set(), set(), set(), set(), set(), set());
        check(policy(a, force).reason(caller, 0, "b") == Reason.FORCE_QUERYABLE, "force-queryable");
        PackageFacts legacy = facts("a", 100, 0, 1, false, false,
                set(), set(), set(), set(), set(), set());
        check(policy(legacy, b).reason(caller, 0, "b") == Reason.FILTERING_DISABLED,
                "legacy compatibility");
        PackageFacts sibling = facts("shared", 100, 0, 1, false, true,
                set(GmsPackageVisibility.QUERY_ALL), set(), set(), set(), set(), set());
        check(policy(a, b, sibling).canQuery(caller, 0, "b"), "shared-UID declarations union");
        PackageFacts foreign = facts("other", 999, 0, 1, false, true,
                set(GmsPackageVisibility.QUERY_ALL), set(), set(), set(), set(), set());
        check(!policy(a, b, foreign).canQuery(caller, 0, "b"), "foreign query-all not inherited");
        PackageFacts otherUser = facts("other", 100, 10, 1, false, true,
                set(GmsPackageVisibility.QUERY_ALL), set(), set(), set(), set(), set());
        check(!policy(a, b, otherUser).canQuery(caller, 0, "b"), "other-user evidence not inherited");
        Set<String> queries = set();
        PackageFacts immutable = facts("a", 100, 0, 1, false, true,
                set(), queries, set(), set(), set(), set());
        GmsPackageVisibility frozen = policy(immutable, b);
        queries.add("b");
        check(!frozen.canQuery(caller, 0, "b"), "immutable metadata snapshot");
        throwsType(NullPointerException.class, () -> new GmsPackageVisibility(null), "unknown catalogue");
        throwsType(IllegalArgumentException.class, () -> policy(a, a), "duplicate catalogue");
        throwsType(IllegalArgumentException.class,
                () -> new Caller(100, 0, "a", 0), "missing install generation");
    }
    private static Provider provider(String pkg, int user, boolean enabled, boolean verified) {
        return new Provider(GservicesProviderPolicy.GSERVICES, pkg, pkg + ".Provider", pkg,
                pkg.equals(GservicesProviderPolicy.GMS) ? 100 : 200, user, 1, enabled, verified);
    }
    private static void owner() {
        Provider gms = provider(GservicesProviderPolicy.GMS, 0, true, true);
        Provider gsf = provider(GservicesProviderPolicy.GSF, 0, true, true);
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(gms)).provider == gms, "resolved resource selects GMS owner");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, null,
                Arrays.asList(gms)).status == Status.UNKNOWN_CONFIGURATION, "unknown resource is not an SDK guess");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, false,
                Arrays.asList(gsf)).provider == gsf, "API34 owner");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(gms, gsf)).status == Status.COLLISION, "conflicting authorities");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(gsf, gms)).status == Status.COLLISION, "order does not resolve collision");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(gms, provider(GservicesProviderPolicy.GSF, 0, false, true))).provider == gms,
                "disabled legacy owner excluded");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(gsf)).status == Status.WRONG_OWNER, "wrong SDK owner");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(provider(GservicesProviderPolicy.GMS, 0, true, false))).status
                == Status.UNVERIFIED_IDENTITY, "unverified installation");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(provider(GservicesProviderPolicy.GMS, 10, true, true))).status
                == Status.ABSENT, "provider of another user");
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true,
                Arrays.asList(provider(GservicesProviderPolicy.GMS, 0, false, true))).status
                == Status.ABSENT, "disabled only provider");
        Provider settings = new Provider(GservicesProviderPolicy.SETTINGS, GservicesProviderPolicy.GSF,
                "SettingsProvider", "com.google.process.gservices", 200, 0, 1, true, true);
        check(GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.SETTINGS, true,
                Arrays.asList(gms, settings)).provider == settings, "settings keeps GSF owner");
        check(GservicesProviderPolicy.resolve(0, "com.google.android.gsf.gservices.evil", true,
                Arrays.asList(gms)).status == Status.OUT_OF_SCOPE, "authority exact match");
        throwsType(NullPointerException.class,
                () -> GservicesProviderPolicy.resolve(0, GservicesProviderPolicy.GSERVICES, true, null),
                "unknown provider catalogue");
        throwsType(IllegalArgumentException.class,
                () -> GservicesProviderPolicy.resolve(-1, GservicesProviderPolicy.GSERVICES, true,
                        Arrays.asList(gms)), "unknown user");
    }
    private static void installation() {
        BmsInstallationIdentity original=new BmsInstallationIdentity("owner",100,1000,2000,"/committed/owner");
        check(original.equals(new BmsInstallationIdentity("owner",100,1000,2000,"/committed/owner")),"same exact BMS identity");
        throwsType(SecurityException.class,()->original.requireSame(new BmsInstallationIdentity("owner",100,1000,2000,"/replaced/path")),"codePath changed");
        check(original.settingsGeneration()==1000,"settings bind install timestamp, not package version");
        check(new BmsInstallationIdentity("owner",100,1000,3000,"/committed/owner").settingsGeneration()==1000,"settings survive update");
        throwsType(SecurityException.class,()->original.requireSame(new BmsInstallationIdentity("owner",101,1000,2000,"/committed/owner")),"owner UID changed");
        throwsType(SecurityException.class,()->original.requireSame(new BmsInstallationIdentity("owner",100,1001,2000,"/committed/owner")),"install changed");
        throwsType(SecurityException.class,()->original.requireSame(new BmsInstallationIdentity("owner",100,1000,2001,"/committed/owner")),"update invalidates endpoint");
        throwsType(SecurityException.class,()->original.requireSame(new BmsInstallationIdentity("another",100,1000,2000,"/committed/owner")),"package mismatch");
        throwsType(IllegalArgumentException.class,()->new BmsInstallationIdentity("owner",100,0,2000,"/committed/owner"),"missing install time is unknown");
        throwsType(IllegalArgumentException.class,()->new BmsInstallationIdentity("owner",100,2000,1000,"/committed/owner"),"timestamps inconsistent");
    }
    public static void main(String[] args) {
        visibility();
        owner();
        installation();
        System.out.println("GMS_M403_POLICY_PASS checks=" + checks);
    }
}
