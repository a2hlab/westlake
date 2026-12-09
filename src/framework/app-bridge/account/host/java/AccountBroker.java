package adapter.account.host;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;
import java.util.function.Function;
import java.util.function.LongSupplier;
import java.util.function.Predicate;

/** Single-writer broker model. Only trusted ingress adapters may construct peer identities. */
public final class AccountBroker {
    public static final long REQUEST_TIMEOUT_MS = 60_000;
    public static final long UI_TIMEOUT_MS = 30_000;
    private static final String GOOGLE_PLAY_SERVICES = "com.google.android.gms";
    private static final String GOOGLE_ACCOUNT_TYPE = "com.google";
    // PINNED-APK-SET.tsv, SHA-256 222f54eaa98ecda623562cf04fae8c0f30dac0dfd37d8996334da001bbd2b01f.
    private static final long GMS_VERSION = 264032035;
    private static final String GMS_SIGNER =
            "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402";
    // Selected member_file and sha256, separated by TAB, sorted by member_file, one LF per member.
    private static final String GMS_APK_SET =
            "e83e3456cd27e127c88421cfe84e75155439d4468afbe34272b0f417ce76ac74";
    private static final int MAX_ATTEMPTS = 3;
    private static final int MAX_SESSIONS = 128;
    private static final int MAX_TOKENS = 256;

    public record Peer(int user, int uid, String packageName, String signingDigest,
                       String installation) {
        public Peer {
            if (user < 0 || uid < 0) throw new IllegalArgumentException("negative identity");
            requireText(packageName);
            requireText(signingDigest);
            requireText(installation);
        }
    }

    public record Account(Peer owner, String type, String name) {
        public Account {
            Objects.requireNonNull(owner);
            requireText(type);
            requireText(name);
        }
    }

    public record Scope(Account account, Peer client, String tokenType) {
        public Scope {
            Objects.requireNonNull(account);
            Objects.requireNonNull(client);
            if (account.owner.user != client.user) throw new IllegalArgumentException("cross-user");
            requireText(tokenType);
        }
    }

    public record Registration(Peer owner, String activity) {
        public Registration {
            Objects.requireNonNull(owner);
            requireText(activity);
        }
    }

    /** Read-only platform lookups must be bounded and must not call back into the broker. */
    public interface Directory {
        boolean installed(Peer peer);
        Registration authenticator(int user, String type);
        boolean allowed(Peer client, String accountType);
        boolean mayLaunch(UUID request, Peer client);

        /** Full, unfiltered current package identities for the kernel UID. */
        default List<Peer> packagesForUid(int user, int uid) { return List.of(); }

        /** Installer attestation for a specific installation, from a trusted local lookup. */
        default GmsInstallation approvedGmsInstallation(int user) { return null; }

        /** Opaque foreground task incarnation captured by the trusted Activity bridge. */
        default UUID originalTask(UUID request, Peer client) { return null; }

        /** Resolve an active, approved activity sender from the trusted creator's D2 record. */
        default ReturnSender returnSender(UUID request, long attempt, Peer creator, UUID handle) {
            return null;
        }
    }

    public enum Mode { LOGIN, TOKEN }
    public enum Status { OK, DENIED, CANCELED, TIMEOUT, DISCONNECTED, INVALID, BUSY, STORAGE }

    public record ReturnSender(Peer creator, UUID handle, boolean immutable) {
        public ReturnSender {
            Objects.requireNonNull(creator);
            Objects.requireNonNull(handle);
        }

        @Override public String toString() { return "ReturnSender[redacted]"; }
    }

    /** Trusted dispatch to the Activity bridge. Only that bridge receives the execution proof. */
    public record ExecuteReturn(UUID request, long attempt, UUID execution, UUID task,
                                ReturnSender sender, boolean allowFillIn, long deadline) implements Step {
        @Override public String toString() { return "ExecuteReturn[request=" + request + "]"; }
    }

    public sealed interface Step permits Bind, Launch, ExecuteReturn, Finish, Ignore {}
    public record Bind(UUID request, long attempt, Peer client, Peer owner,
                       String accountType, String accountName, String tokenType,
                       Mode mode, long deadline) implements Step {}
    public record Launch(UUID request, long attempt, Peer client, Peer owner, String component,
                         UUID ticket, long deadline) implements Step {
        @Override public String toString() { return "Launch[request=" + request + "]"; }
    }
    /** Package-targeted, user-scoped LOGIN_ACCOUNTS_CHANGED without account or token extras. */
    public record AccountsChanged(Peer recipient) {}
    public record AccountChange(Status status, List<Finish> canceled, List<AccountsChanged> notifications) {}

    /** The adapter takes response routing from its own request table. */
    public record Finish(UUID request, Status status, String token, Account account,
                         List<AccountsChanged> notifications) implements Step {
        public Finish(UUID request, Status status, String token) {
            this(request, status, token, null, List.of());
        }
        @Override public String toString() {
            return "Finish[request=" + request + ", status=" + status + "]";
        }
    }
    public enum Ignore implements Step { EVENT }

    private static final class Session {
        final Peer client;
        final String type;
        final String tokenType;
        final Scope tokenScope;
        final Mode mode;
        final Registration registration;
        final long deadline;
        long attempt = 1;
        UUID ticket;
        long uiDeadline;
        ReturnSender returnSender;
        UUID originalTask;
        UUID execution;
        Account returnedAccount;
        boolean uiAccepted;

        Session(Peer client, String type, String tokenType, Scope tokenScope, Mode mode,
                Registration registration, long deadline) {
            this.client = client;
            this.type = type;
            this.tokenType = tokenType;
            this.tokenScope = tokenScope;
            this.mode = mode;
            this.registration = registration;
            this.deadline = deadline;
        }
    }

    private record CachedToken(String value, long expiresAt) {}
    private final Map<UUID, Session> sessions = new HashMap<>();
    private final Map<Scope, CachedToken> tokens = new LinkedHashMap<>();
    private final Directory directory;
    private final AccountLedger ledger;
    private final LongSupplier elapsed;
    private boolean storageFailed;

    public AccountBroker(Directory directory, AccountLedger ledger, LongSupplier elapsed) {
        this.directory = Objects.requireNonNull(directory);
        this.ledger = Objects.requireNonNull(ledger);
        this.elapsed = Objects.requireNonNull(elapsed);
    }

    /** Request IDs are allocated by the trusted adapter, which registers its response first. */
    public synchronized Step beginLogin(UUID request, Peer client, String type, String tokenType) {
        return begin(request, client, type, null, tokenType, Mode.LOGIN);
    }

    public synchronized Step beginToken(UUID request, Peer client, String type, String name,
                                        String tokenType) {
        requireText(name);
        return begin(request, client, type, name, tokenType, Mode.TOKEN);
    }

    private Step begin(UUID request, Peer client, String type, String name, String tokenType,
                       Mode mode) {
        Objects.requireNonNull(request);
        requireText(type);
        if (mode == Mode.TOKEN || tokenType != null) requireText(tokenType);
        if (sessions.containsKey(request)) return Ignore.EVENT;
        if (storageFailed) return new Finish(request, Status.STORAGE, null);
        Registration registration = directory.authenticator(client.user, type);
        if (registration == null || registration.owner.user != client.user
                || !directory.installed(client) || !directory.installed(registration.owner)
                || !directory.allowed(client, type)) {
            return new Finish(request, Status.DENIED, null);
        }
        long now = elapsed.getAsLong();
        Scope scope = null;
        if (mode == Mode.TOKEN) {
            Account account = new Account(registration.owner, type, name);
            scope = new Scope(account, client, tokenType);
            if (!ledger.hasGrant(scope)) return new Finish(request, Status.DENIED, null);
            CachedToken token = tokens.get(scope);
            if (token != null && now < token.expiresAt) {
                return new Finish(request, Status.OK, token.value, account, List.of());
            }
            tokens.remove(scope);
        }
        if (sessions.size() >= MAX_SESSIONS) return new Finish(request, Status.BUSY, null);
        Session session = new Session(client, type, tokenType, scope, mode, registration,
                now + REQUEST_TIMEOUT_MS);
        sessions.put(request, session);
        return bind(request, session);
    }

    public synchronized Step authenticatorUi(UUID request, long attempt, Peer sender,
                                             String component) {
        return authenticatorUi(request, attempt, sender, component, null);
    }

    public synchronized Step authenticatorUi(UUID request, long attempt, Peer sender,
                                             String component, UUID returnedSenderHandle) {
        Session session = fromAuthenticator(request, attempt, sender);
        if (session == null || session.ticket != null) return Ignore.EVENT;
        long now = elapsed.getAsLong();
        Status invalid = invalid(session, now);
        if (invalid != null) return finish(request, invalid, null);
        if (session.mode != Mode.LOGIN || !session.registration.activity.equals(component)
                || !directory.mayLaunch(request, session.client)) {
            return finish(request, Status.DENIED, null);
        }
        if (returnedSenderHandle != null) {
            ReturnSender senderRecord = directory.returnSender(request, attempt, sender, returnedSenderHandle);
            UUID task = directory.originalTask(request, session.client);
            if (task == null || senderRecord == null || !sender.equals(senderRecord.creator)
                    || !returnedSenderHandle.equals(senderRecord.handle)) {
                return finish(request, Status.DENIED, null);
            }
            session.returnSender = senderRecord;
            session.originalTask = task;
        }
        session.ticket = UUID.randomUUID();
        session.uiDeadline = Math.min(session.deadline, now + UI_TIMEOUT_MS);
        return new Launch(request, attempt, session.client, sender, component,
                session.ticket, session.uiDeadline);
    }

    /** Reclaim a creator-owned sender that passed through the client. D2 supplies actor identity. */
    public synchronized Step redeemReturnSender(UUID request, long attempt, UUID ticket,
                                                Peer actor, UUID handle) {
        Session session = fromAuthenticator(request, attempt, actor);
        if (session == null || session.returnSender == null || session.execution != null
                || !session.ticket.equals(ticket) || !session.returnSender.handle.equals(handle)) {
            return Ignore.EVENT;
        }
        Status invalid = invalid(session, elapsed.getAsLong());
        if (invalid != null) return finish(request, invalid, null);
        if (!session.returnSender.equals(directory.returnSender(request, attempt, actor, handle))
                || !session.originalTask.equals(directory.originalTask(request, session.client))) {
            return finish(request, Status.DENIED, null);
        }
        session.execution = UUID.randomUUID();
        return new ExecuteReturn(request, attempt, session.execution, session.originalTask,
                session.returnSender, !session.returnSender.immutable, session.uiDeadline);
    }

    /** Trusted Activity result. Account identity arrives independently from the authenticator. */
    public synchronized Step uiReturn(UUID request, long attempt, UUID ticket, Peer origin,
                                      Peer activityOwner, boolean accepted) {
        Session session = matchingReturn(request, attempt, ticket, origin, activityOwner);
        if (session == null || session.returnSender != null) return Ignore.EVENT;
        return confirmUi(request, session, accepted);
    }

    /** The trusted bridge supplies the actual task and proof from a dispatched ExecuteReturn. */
    public synchronized Step pendingIntentResult(UUID request, long attempt, UUID ticket, Peer origin,
                                                 Peer activityOwner, UUID task, UUID execution,
                                                 boolean accepted) {
        Session session = matchingReturn(request, attempt, ticket, origin, activityOwner);
        if (session == null || session.execution == null || !session.execution.equals(execution)
                || !session.originalTask.equals(task)) return Ignore.EVENT;
        if (!task.equals(directory.originalTask(request, origin))) {
            return finish(request, Status.DENIED, null);
        }
        return confirmUi(request, session, accepted);
    }

    private Session matchingReturn(UUID request, long attempt, UUID ticket, Peer origin, Peer owner) {
        Session session = fromAuthenticator(request, attempt, owner);
        if (session == null || session.ticket == null || !session.ticket.equals(ticket)
                || !session.client.equals(origin)) return null;
        return session;
    }

    /** Name and type come from the verified authenticator's result for this specific attempt. */
    public synchronized Step authenticatorAccount(UUID request, long attempt, Peer sender,
                                                  String name, String type) {
        Session session = fromAuthenticator(request, attempt, sender);
        if (session == null || session.mode != Mode.LOGIN || session.ticket == null) return Ignore.EVENT;
        Status invalid = invalid(session, elapsed.getAsLong());
        if (invalid != null) return finish(request, invalid, null);
        if (!session.type.equals(type) || !validText(name)) {
            return finish(request, Status.INVALID, null);
        }
        Account account = new Account(sender, type, name);
        if (session.returnedAccount != null && !session.returnedAccount.equals(account)) {
            return finish(request, Status.INVALID, null);
        }
        session.returnedAccount = account;
        return completeLogin(request, session);
    }

    private Step confirmUi(UUID request, Session session, boolean accepted) {
        Status invalid = invalid(session, elapsed.getAsLong());
        if (invalid != null) return finish(request, invalid, null);
        if (session.uiAccepted) return Ignore.EVENT;
        if (!accepted) return finish(request, Status.CANCELED, null);
        session.uiAccepted = true;
        return completeLogin(request, session);
    }

    private Step completeLogin(UUID request, Session session) {
        Account account = session.returnedAccount;
        if (!session.uiAccepted || account == null) return Ignore.EVENT;
        try {
            Set<Peer> before = audience(account);
            if (session.returnSender != null
                    && !session.originalTask.equals(directory.originalTask(request, session.client))) {
                return finish(request, Status.DENIED, null);
            }
            if (!ledger.recordLogin(account, session.client, session.tokenType)) {
                return finish(request, Status.BUSY, null);
            }
            return finish(request, Status.OK, null, account, notifications(account, before));
        } catch (IOException e) {
            storageFailed = true;
            return finish(request, Status.STORAGE, null);
        }
    }

    public synchronized Step authenticatorToken(UUID request, long attempt, Peer sender,
                                               String name, String type, String token, long expiresAt) {
        Session session = fromAuthenticator(request, attempt, sender);
        if (session == null) return Ignore.EVENT;
        long now = elapsed.getAsLong();
        Status invalid = invalid(session, now);
        if (invalid != null) return finish(request, invalid, null);
        if (session.mode != Mode.TOKEN || token == null || token.isEmpty() || expiresAt <= now) {
            return finish(request, Status.INVALID, null);
        }
        Account requested = session.tokenScope.account;
        if (!requested.name.equals(name) || !requested.type.equals(type)) {
            return finish(request, Status.INVALID, null);
        }
        if (tokens.size() >= MAX_TOKENS) tokens.remove(tokens.keySet().iterator().next());
        tokens.put(session.tokenScope, new CachedToken(token, expiresAt));
        return finish(request, Status.OK, token, requested, List.of());
    }

    public synchronized Step authenticatorDied(UUID request, long attempt, Peer sender) {
        Session session = fromAuthenticator(request, attempt, sender);
        if (session == null) return Ignore.EVENT;
        Status invalid = invalid(session, elapsed.getAsLong());
        if (invalid != null) return finish(request, invalid, null);
        if (session.attempt >= MAX_ATTEMPTS) return finish(request, Status.DISCONNECTED, null);
        session.attempt++;
        session.ticket = null;
        session.returnSender = null;
        session.originalTask = null;
        session.execution = null;
        session.returnedAccount = null;
        session.uiAccepted = false;
        return bind(request, session);
    }

    public synchronized Step cancel(UUID request, Peer client) {
        Session session = sessions.get(request);
        if (session == null || !session.client.equals(client)) return Ignore.EVENT;
        return finish(request, Status.CANCELED, null);
    }

    public synchronized List<Finish> sweep() {
        long now = elapsed.getAsLong();
        tokens.entrySet().removeIf(entry -> now >= entry.getValue().expiresAt);
        List<Finish> expired = new ArrayList<>();
        for (UUID request : List.copyOf(sessions.keySet())) {
            Status invalid = invalid(sessions.get(request), now);
            if (invalid != null) expired.add(finish(request, invalid, null));
        }
        return expired;
    }

    /** The authenticator sees its own accounts. Clients see accounts with a current grant. */
    public synchronized List<Account> visibleAccounts(Peer client, String type) {
        if (storageFailed) throw new IllegalStateException("account ledger requires recovery");
        Registration registration = directory.authenticator(client.user, type);
        if (registration == null || registration.owner.user != client.user
                || !directory.installed(client) || !directory.installed(registration.owner)
                || !directory.allowed(client, type)) return List.of();
        return ledger.visibleAccounts(registration.owner, type, client);
    }

    /** The adapter obtains uid from Binder/D2 and packageProof from an attested package channel. */
    public record Endpoint(int user, int uid, Peer packageProof) {}

    /** Installer measurements and the complete installation identity that they certify. */
    public record GmsInstallation(Peer peer, long version, String apkSetSha256) {}

    /** Scoped to the dispatch of the original inbound Binder/D2 call. Never exported to apps. */
    public final class DelegatedAccountCall implements AutoCloseable {
        private final Peer provider;
        private final Peer origin;
        private final Endpoint inboundCaller;
        private final String type;
        private final Thread dispatchThread = Thread.currentThread();
        private boolean closed;

        private DelegatedAccountCall(Peer provider, Peer origin, Endpoint inboundCaller, String type) {
            this.provider = provider;
            this.origin = origin;
            this.inboundCaller = inboundCaller;
            this.type = type;
        }

        public List<Account> visibleAccountsForPackage(Endpoint activeProvider, String packageName) {
            synchronized (AccountBroker.this) {
                if (closed || Thread.currentThread() != dispatchThread
                        || !provider.equals(resolveEndpoint(activeProvider))
                        || !origin.equals(resolveEndpoint(inboundCaller))
                        || !pinnedProvider(provider, type) || !origin.packageName.equals(packageName)) {
                    return List.of();
                }
                return visibleAccounts(origin, type);
            }
        }

        @Override public void close() {
            synchronized (AccountBroker.this) {
                closed = true;
            }
        }
    }

    /** Trusted D2/Binder dispatch supplies endpoint facts before any identity change. */
    public <T> T dispatchDelegatedAccountCall(Endpoint providerEndpoint, Endpoint inboundCaller,
                                               String type, Function<DelegatedAccountCall, T> handler) {
        Objects.requireNonNull(handler);
        try (DelegatedAccountCall call = openDelegatedAccountCall(providerEndpoint, inboundCaller, type)) {
            return handler.apply(call);
        }
    }

    private synchronized DelegatedAccountCall openDelegatedAccountCall(
            Endpoint providerEndpoint, Endpoint inboundCaller, String type) {
        Peer provider = resolveEndpoint(providerEndpoint);
        Peer origin = resolveEndpoint(inboundCaller);
        if (provider == null || origin == null || provider.user != origin.user
                || !pinnedProvider(provider, type)) {
            throw new SecurityException("unverified account provider delegation");
        }
        return new DelegatedAccountCall(provider, origin, inboundCaller, type);
    }

    private Peer resolveEndpoint(Endpoint endpoint) {
        if (endpoint == null) return null;
        List<Peer> packages = directory.packagesForUid(endpoint.user, endpoint.uid);
        Peer peer = endpoint.packageProof;
        if (peer == null) {
            if (packages.size() != 1) return null;
            peer = packages.get(0);
        }
        if (peer.user != endpoint.user || peer.uid != endpoint.uid
                || !packages.contains(peer) || !directory.installed(peer)) return null;
        return peer;
    }

    private boolean pinnedProvider(Peer provider, String type) {
        if (!GOOGLE_PLAY_SERVICES.equals(provider.packageName) || !GOOGLE_ACCOUNT_TYPE.equals(type)
                || !GMS_SIGNER.equals(provider.signingDigest)) return false;
        GmsInstallation approved = directory.approvedGmsInstallation(provider.user);
        Registration registration = directory.authenticator(provider.user, type);
        return approved != null && provider.equals(approved.peer)
                && approved.version == GMS_VERSION && GMS_APK_SET.equals(approved.apkSetSha256)
                && registration != null && provider.equals(registration.owner);
    }

    /** From trusted management ingress. Listing access alone never grants a token. */
    public synchronized AccountChange setListingAccess(Peer caller, Account account, Peer client,
                                                       boolean allowed) {
        checkStore();
        if (!account.owner.equals(caller) || !currentOwner(account)
                || client.user != caller.user || !directory.installed(client)
                || (allowed && !directory.allowed(client, account.type))) {
            return new AccountChange(Status.DENIED, List.of(), List.of());
        }
        Set<Peer> before = audience(account);
        try {
            if (!ledger.setListingAccess(account, client, allowed)) {
                return new AccountChange(Status.DENIED, List.of(), List.of());
            }
        } catch (IOException e) {
            throw storageError(e);
        }
        return new AccountChange(Status.OK, List.of(), notifications(account, before));
    }

    /** These two operations are for the trusted account/user management surface. */
    public synchronized AccountChange revoke(Scope scope) {
        return changeGrants(scope.account,
                session -> matchesAccount(session, scope.account) && session.client.equals(scope.client)
                        && Objects.equals(session.tokenType, scope.tokenType),
                candidate -> candidate.equals(scope), () -> ledger.revoke(scope));
    }

    public synchronized AccountChange remove(Account account) {
        return changeGrants(account, session -> matchesAccount(session, account),
                scope -> scope.account.equals(account), () -> ledger.remove(account));
    }

    @FunctionalInterface
    private interface LedgerChange { void apply() throws IOException; }

    private static boolean matchesAccount(Session session, Account account) {
        Account bound = session.mode == Mode.TOKEN ? session.tokenScope.account : session.returnedAccount;
        if (bound != null) return bound.equals(account);
        // A nameless login may still yield the account being revoked.
        return session.registration.owner.equals(account.owner) && session.type.equals(account.type);
    }

    private AccountChange changeGrants(Account account, Predicate<Session> affectedSession,
                                       Predicate<Scope> affectedToken, LedgerChange change) {
        checkStore();
        Set<Peer> before = audience(account);
        try {
            change.apply();
        } catch (IOException e) {
            throw storageError(e);
        }
        tokens.keySet().removeIf(affectedToken);
        List<Finish> canceled = new ArrayList<>();
        for (UUID request : List.copyOf(sessions.keySet())) {
            if (affectedSession.test(sessions.get(request))) {
                canceled.add(finish(request, Status.DENIED, null));
            }
        }
        return new AccountChange(Status.OK, List.copyOf(canceled), notifications(account, before));
    }

    private void checkStore() {
        if (storageFailed) throw new IllegalStateException("account ledger requires recovery");
    }

    private IllegalStateException storageError(IOException e) {
        storageFailed = true;
        return new IllegalStateException("account ledger requires recovery", e);
    }

    private boolean currentOwner(Account account) {
        Registration registration = directory.authenticator(account.owner.user, account.type);
        return registration != null && account.owner.equals(registration.owner)
                && directory.installed(account.owner);
    }

    private Set<Peer> audience(Account account) {
        if (!currentOwner(account)) return Set.of();
        Set<Peer> peers = ledger.viewers(account);
        peers.removeIf(peer -> !directory.installed(peer) || !directory.allowed(peer, account.type));
        return peers;
    }

    private List<AccountsChanged> notifications(Account account, Set<Peer> before) {
        Set<Peer> after = audience(account);
        // A lost viewer still needs to invalidate its prior list. Installation is rechecked at dispatch.
        Set<Peer> changed = new HashSet<>(before);
        changed.addAll(after);
        changed.removeIf(peer -> before.contains(peer) && after.contains(peer));
        return changed.stream().map(AccountsChanged::new).toList();
    }

    private Status invalid(Session session, long now) {
        if (storageFailed) return Status.STORAGE;
        if (now >= session.deadline || (session.ticket != null && now >= session.uiDeadline)) {
            return Status.TIMEOUT;
        }
        if (!directory.installed(session.client) || !directory.installed(session.registration.owner)
                || !session.registration.equals(directory.authenticator(session.client.user, session.type))
                || !directory.allowed(session.client, session.type)
                || (session.mode == Mode.TOKEN && !ledger.hasGrant(session.tokenScope))) {
            return Status.DENIED;
        }
        return null;
    }

    private Session fromAuthenticator(UUID request, long attempt, Peer sender) {
        Session session = sessions.get(request);
        if (session == null || session.attempt != attempt
                || !session.registration.owner.equals(sender)) return null;
        return session;
    }

    private static Bind bind(UUID request, Session session) {
        String accountName = session.tokenScope == null ? null : session.tokenScope.account.name;
        return new Bind(request, session.attempt, session.client, session.registration.owner,
                session.type, accountName, session.tokenType, session.mode, session.deadline);
    }

    private Finish finish(UUID request, Status status, String token) {
        return finish(request, status, token, null, List.of());
    }

    private Finish finish(UUID request, Status status, String token, Account account,
                          List<AccountsChanged> notifications) {
        sessions.remove(request);
        return new Finish(request, status, token, account, notifications);
    }

    private static void requireText(String value) {
        if (!validText(value)) {
            throw new IllegalArgumentException("invalid account field");
        }
    }
    private static boolean validText(String value) {
        return value != null && !value.isBlank() && value.length() <= 512;
    }
}
