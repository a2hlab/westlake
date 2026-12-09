package adapter.account.host;

import adapter.account.ManagedProviderBoundaryFixture;
import adapter.account.host.AccountBroker.Account;
import adapter.account.host.AccountBroker.AccountChange;
import adapter.account.host.AccountBroker.AccountsChanged;
import adapter.account.host.AccountBroker.Bind;
import adapter.account.host.AccountBroker.Directory;
import adapter.account.host.AccountBroker.DelegatedAccountCall;
import adapter.account.host.AccountBroker.Endpoint;
import adapter.account.host.AccountBroker.GmsInstallation;
import adapter.account.host.AccountBroker.ExecuteReturn;
import adapter.account.host.AccountBroker.Finish;
import adapter.account.host.AccountBroker.Ignore;
import adapter.account.host.AccountBroker.Launch;
import adapter.account.host.AccountBroker.Mode;
import adapter.account.host.AccountBroker.Peer;
import adapter.account.host.AccountBroker.Registration;
import adapter.account.host.AccountBroker.ReturnSender;
import adapter.account.host.AccountBroker.Scope;
import adapter.account.host.AccountBroker.Status;
import adapter.account.host.AccountBroker.Step;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

public final class AccountBrokerTest {
    private static final String TYPE = "org.nanhaiplus.fixture.account";
    private static final String NAME = "synthetic";
    private static final String TOKEN = "synthetic-token-A";
    private static final String ACTIVITY = "fixture.auth/.LoginActivity";
    private static final Peer A = new Peer(0, 2001, "fixture.a", "signer-a", "install-a");
    private static final Peer B = new Peer(0, 2002, "fixture.b", "signer-b", "install-b");
    private static final Peer AUTH = new Peer(0, 2003, "fixture.auth", "signer-auth", "install-auth");
    private static final Account ACCOUNT = new Account(AUTH, TYPE, NAME);
    private static final Scope SCOPE = new Scope(ACCOUNT, A, "default");

    private static final class Platform implements Directory {
        final Set<Peer> installed = new HashSet<>(Set.of(A, B, AUTH));
        boolean foreground = true;
        boolean visible = true;
        long now = 100;
        Registration registration = new Registration(AUTH, ACTIVITY);
        UUID task = UUID.randomUUID();
        ReturnSender sender;
        GmsInstallation approval;
        Peer staleInstalledAnswer;
        String accountType = TYPE;

        @Override public List<Peer> packagesForUid(int user, int uid) {
            return installed.stream().filter(peer -> peer.user() == user && peer.uid() == uid)
                    .sorted(java.util.Comparator.comparing(Peer::packageName)).toList();
        }

        @Override public GmsInstallation approvedGmsInstallation(int user) { return approval; }

        @Override public UUID originalTask(UUID request, Peer client) { return task; }
        @Override public ReturnSender returnSender(UUID request, long attempt, Peer creator,
                                                  UUID handle) { return sender; }

        @Override public boolean installed(Peer peer) {
            return installed.contains(peer) || (staleInstalledAnswer != null && staleInstalledAnswer.equals(peer));
        }
        @Override public Registration authenticator(int user, String type) {
            return user == 0 && accountType.equals(type) ? registration : null;
        }
        @Override public boolean allowed(Peer peer, String type) { return visible; }
        @Override public boolean mayLaunch(UUID request, Peer client) { return foreground; }
    }

    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        if (args.length == 2 && args[1].equals("lock-probe")) {
            try (var descriptor = java.nio.channels.FileChannel.open(root.resolve("accounts.lock"),
                    java.nio.file.StandardOpenOption.WRITE);
                    var lock = descriptor.tryLock()) {
                System.out.println(lock == null ? "BUSY" : "ACQUIRED");
            }
            return;
        }
        Files.createDirectories(root);
        try {
            isolation(root);
            foreground(root);
            reconnect(root);
            restart(root);
            revoke(root);
            storageFailure(root);
            concurrentReturn(root);
            audiences(root);
            returnedSender(root);
            legacyLedger(root);
            failedSyncAfterReplace(root);
            writerLock(root);
            verifiedAccount(root);
            taskLostAfterReturn(root);
            delegatedVisibility(root, Long.parseLong(args[1]), args[2], args[3]);
            System.out.println("PASS 15 host scenarios: isolation foreground reconnect restart revoke "
                    + "storage-failure concurrent-return audiences returned-sender task-lost-after-return "
                    + "legacy-ledger "
                    + "failed-post-replace-sync cross-process-lock verified-account "
                    + "delegated-visibility");
        } catch (AssertionError failure) {
            System.err.println("ASSERTION: " + failure.getMessage());
            System.exit(42);
        }
    }

    private static void isolation(Path root) throws Exception {
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(Files.createDirectory(root.resolve("isolation")))) {
            AccountBroker broker = broker(ledger, platform);
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "pre-consent");
            login(broker);
            Bind bind = bind(begin(broker, A, Mode.TOKEN), "authorized cache miss");
            expect(broker.authenticatorToken(bind.request(), bind.attempt(), B, NAME, TYPE, TOKEN, 999)
                    == Ignore.EVENT, "wrong auth peer must be ignored");
            status(broker.authenticatorToken(bind.request(), bind.attempt(), AUTH, NAME, TYPE, TOKEN, 999),
                    Status.OK, "auth token completion");
            expect(TOKEN.equals(status(begin(broker, A, Mode.TOKEN), Status.OK, "cache hit").token()),
                    "A reads its exact token");
            List<Peer> others = List.of(B, new Peer(0, A.uid(), "fixture.shared", A.signingDigest(),
                    A.installation()), new Peer(0, A.uid(), A.packageName(), "new-signer",
                    A.installation()), new Peer(0, A.uid(), A.packageName(), A.signingDigest(),
                    "new-install"), new Peer(0, 2004, A.packageName(), A.signingDigest(),
                    A.installation()), new Peer(1, A.uid(), A.packageName(), A.signingDigest(),
                    A.installation()));
            for (Peer peer : others) {
                platform.installed.add(peer);
                status(begin(broker, peer, Mode.TOKEN), Status.DENIED, "foreign principal " + peer);
            }
            status(broker.beginToken(UUID.randomUUID(), A, TYPE, NAME, "different"),
                    Status.DENIED, "scope token type");
            status(broker.beginToken(UUID.randomUUID(), A, TYPE, "different", "default"),
                    Status.DENIED, "scope account name");
            Launch bLogin = launch(broker, bind(begin(broker, B, Mode.LOGIN), "B scoped consent"));
            recordAccount(broker, bLogin);
            status(broker.uiReturn(bLogin.request(), bLogin.attempt(), bLogin.ticket(), B, AUTH, true),
                    Status.OK, "B may acquire independent grant");
            Bind bToken = bind(begin(broker, B, Mode.TOKEN), "B grant cannot reuse A cache");
            status(broker.authenticatorToken(bToken.request(), bToken.attempt(), AUTH, NAME, TYPE,
                    "synthetic-token-B", 999), Status.OK, "independent B token");
            expect(TOKEN.equals(status(begin(broker, A, Mode.TOKEN), Status.OK, "A cache").token()),
                    "B must not replace A token");
            platform.now = 999;
            bind(begin(broker, A, Mode.TOKEN), "expiry requires a fresh token");
            platform.visible = false;
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "visibility required");
        }
    }

    private static void foreground(Path root) throws Exception {
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(Files.createDirectory(root.resolve("ui")))) {
            AccountBroker broker = broker(ledger, platform);
            Bind blocked = bind(begin(broker, A, Mode.LOGIN), "background login");
            platform.foreground = false;
            status(broker.authenticatorUi(blocked.request(), blocked.attempt(), AUTH, ACTIVITY),
                    Status.DENIED, "background cannot launch");
            platform.foreground = true;
            Bind arbitrary = bind(begin(broker, A, Mode.LOGIN), "arbitrary target login");
            status(broker.authenticatorUi(arbitrary.request(), arbitrary.attempt(), AUTH, "other/.Page"),
                    Status.DENIED, "only registered activity");
            Launch ui = launch(broker, bind(begin(broker, A, Mode.LOGIN), "open login"));
            expect(ui.client().equals(A), "return target is A");
            recordAccount(broker, ui);
            expect(broker.uiReturn(ui.request(), ui.attempt(), ui.ticket(), B, AUTH, true)
                    == Ignore.EVENT, "B cannot complete A's return");
            expect(broker.uiReturn(ui.request(), ui.attempt(), UUID.randomUUID(), A, AUTH, true)
                    == Ignore.EVENT, "wrong ticket");
            expect(broker.cancel(ui.request(), B) == Ignore.EVENT, "B cannot cancel A");
            status(broker.uiReturn(ui.request(), ui.attempt(), ui.ticket(), A, AUTH, false),
                    Status.CANCELED, "explicit cancel");
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "cancel leaves no grant");

            Launch timeout = launch(broker, bind(begin(broker, A, Mode.LOGIN), "UI timeout"));
            platform.now = timeout.deadline();
            status(returnToA(broker, timeout), Status.TIMEOUT, "UI expires at boundary");
            expect(returnToA(broker, timeout) == Ignore.EVENT, "timed out result is terminal");
            Bind total = bind(begin(broker, A, Mode.LOGIN), "total timeout");
            platform.now += AccountBroker.REQUEST_TIMEOUT_MS;
            expect(broker.sweep().equals(List.of(new Finish(total.request(), Status.TIMEOUT, null))),
                    "binding timeout sweep");
            Bind uninstall = bind(begin(broker, A, Mode.LOGIN), "uninstall test");
            Launch beforeUninstall = launch(broker, uninstall);
            platform.installed.remove(A);
            status(returnToA(broker, beforeUninstall), Status.DENIED, "origin removed during UI");
        }
    }

    private static void reconnect(Path root) throws Exception {
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(Files.createDirectory(root.resolve("reconnect")))) {
            AccountBroker broker = broker(ledger, platform);
            Bind first = bind(begin(broker, A, Mode.LOGIN), "first bind");
            Launch old = launch(broker, first);
            Bind second = bind(broker.authenticatorDied(first.request(), first.attempt(), AUTH),
                    "second bind");
            expect(second.attempt() > first.attempt(), "retry increments epoch");
            expect(returnToA(broker, old) == Ignore.EVENT, "old activity callback after death");
            expect(broker.authenticatorUi(first.request(), first.attempt(), AUTH, ACTIVITY)
                    == Ignore.EVENT, "old service callback ignored");
            Launch current = launch(broker, second);
            expect(!old.ticket().equals(current.ticket()), "replacement has fresh ticket");
            recordAccount(broker, current);
            status(returnToA(broker, current), Status.OK, "current return");
            expect(returnToA(broker, current) == Ignore.EVENT, "single use return");

            Bind firstFailure = bind(begin(broker, A, Mode.TOKEN), "start retry limit");
            Bind retry = bind(broker.authenticatorDied(firstFailure.request(),
                    firstFailure.attempt(), AUTH), "first retry");
            Bind last = bind(broker.authenticatorDied(retry.request(), retry.attempt(), AUTH),
                    "second retry");
            status(broker.authenticatorDied(last.request(), last.attempt(), AUTH),
                    Status.DISCONNECTED, "retry cap");
        }
    }

    private static void restart(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("restart"));
        Platform platform = new Platform();
        Launch old;
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            login(broker);
            boolean lockRejected = false;
            try (AccountLedger unexpected = AccountLedger.open(directory)) {
                expect(!unexpected.hasGrant(SCOPE), "second writer read active grant");
            } catch (IOException expected) {
                lockRejected = true;
            }
            expect(lockRejected, "single writer");
            Bind bind = bind(begin(broker, A, Mode.TOKEN), "issue token");
            status(broker.authenticatorToken(bind.request(), bind.attempt(), AUTH, NAME, TYPE, TOKEN, 999),
                    Status.OK, "issue initial token");
            old = launch(broker, bind(begin(broker, A, Mode.LOGIN), "pending at restart"));
        }
        try (AccountLedger reopened = AccountLedger.open(directory)) {
            AccountBroker restarted = broker(reopened, platform);
            bind(begin(restarted, A, Mode.TOKEN), "persist grant and require token reissue");
            expect(restarted.visibleAccounts(A, TYPE).equals(List.of(ACCOUNT)), "persistent account for A");
            expect(restarted.visibleAccounts(B, TYPE).isEmpty(), "B cannot see A account");
            status(begin(restarted, B, Mode.TOKEN), Status.DENIED, "B denied after restart");
            expect(returnToA(restarted, old) == Ignore.EVENT, "restart invalidates pending UI");
        }
        Path snapshot = directory.resolve("accounts.bin");
        byte[] bytes = Files.readAllBytes(snapshot);
        expect(!new String(bytes, java.nio.charset.StandardCharsets.ISO_8859_1).contains(TOKEN),
                "no persisted token");
        bytes[bytes.length - 1] ^= 1;
        Files.write(snapshot, bytes);
        boolean corruptRejected = false;
        try (AccountLedger unexpected = AccountLedger.open(directory)) {
            expect(unexpected.hasGrant(SCOPE), "negative control expects valid fields");
        } catch (IOException expected) {
            corruptRejected = true;
        }
        expect(corruptRejected, "corrupt snapshot rejected");
    }

    private static void revoke(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("revoke"));
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            login(broker);
            Bind issue = bind(begin(broker, A, Mode.TOKEN), "issue for cache");
            Bind pending = bind(begin(broker, A, Mode.TOKEN), "second in-flight token");
            broker.authenticatorToken(issue.request(), issue.attempt(), AUTH, NAME, TYPE, TOKEN, 999);
            expect(broker.revoke(SCOPE).canceled().equals(List.of(new Finish(pending.request(), Status.DENIED, null))),
                    "revoke cancels pending");
            expect(broker.authenticatorToken(pending.request(), pending.attempt(), AUTH, NAME, TYPE, TOKEN, 999)
                    == Ignore.EVENT, "revoked in-flight result ignored");
            expect(broker.visibleAccounts(A, TYPE).isEmpty(), "revoked account hidden from A");
            expect(broker.visibleAccounts(AUTH, TYPE).equals(List.of(ACCOUNT)), "owner retains account");
            login(broker);
            bind(begin(broker, A, Mode.TOKEN), "regrant must not reuse revoked cache");
            broker.remove(ACCOUNT);
        }
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker restarted = broker(ledger, platform);
            expect(restarted.visibleAccounts(AUTH, TYPE).isEmpty(), "owner account deletion durable");
            status(begin(restarted, A, Mode.TOKEN), Status.DENIED, "deletion durable");
        }
    }

    private static void storageFailure(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("failure"));
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            Launch ui = launch(broker, bind(begin(broker, A, Mode.LOGIN), "storage fault login"));
            Files.createDirectory(directory.resolve("accounts.bin"));
            recordAccount(broker, ui);
            status(returnToA(broker, ui), Status.STORAGE, "failed commit cannot report consent");
            status(begin(broker, A, Mode.TOKEN), Status.STORAGE, "I/O uncertainty fails closed");
        }
    }

    private static void concurrentReturn(Path root) throws Exception {
        try (AccountLedger ledger = AccountLedger.open(Files.createDirectory(root.resolve("race")))) {
            AccountBroker broker = broker(ledger, new Platform());
            Launch ui = launch(broker, bind(begin(broker, A, Mode.LOGIN), "racing UI"));
            recordAccount(broker, ui);
            CountDownLatch start = new CountDownLatch(1);
            try (var pool = Executors.newFixedThreadPool(2)) {
                var futures = new ArrayList<java.util.concurrent.Future<Step>>();
                for (int i = 0; i < 2; i++) {
                    futures.add(pool.submit(() -> {
                        start.await();
                        return returnToA(broker, ui);
                    }));
                }
                start.countDown();
                List<Step> results = List.of(futures.get(0).get(5, TimeUnit.SECONDS),
                        futures.get(1).get(5, TimeUnit.SECONDS));
                expect(results.contains(Ignore.EVENT)
                        && results.stream().anyMatch(step -> step instanceof Finish result
                                && result.request().equals(ui.request()) && result.status() == Status.OK),
                        "exactly one concurrent return commits");
            }
        }
    }

    private static void audiences(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("audiences"));
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            Launch initial = launch(broker, bind(begin(broker, A, Mode.LOGIN), "audience login"));
            recordAccount(broker, initial);
            Finish created = status(returnToA(broker, initial), Status.OK, "audience login completed");
            expect(Set.copyOf(created.notifications()).equals(
                    Set.of(new AccountsChanged(A), new AccountsChanged(AUTH))),
                    "initial change only reaches owner and A");
            Launch repeat = launch(broker, bind(begin(broker, A, Mode.LOGIN), "repeat login"));
            recordAccount(broker, repeat);
            expect(status(returnToA(broker, repeat), Status.OK, "repeat OK").notifications().isEmpty(),
                    "no notification on an unchanged grant");
            expect(broker.setListingAccess(B, ACCOUNT, B, true).status() == Status.DENIED,
                    "B cannot grant itself listing access");
            Peer otherUser = new Peer(1, B.uid(), B.packageName(), B.signingDigest(), B.installation());
            platform.installed.add(otherUser);
            expect(broker.setListingAccess(AUTH, ACCOUNT, otherUser, true).status() == Status.DENIED,
                    "cross-user listing grant denied");
            AccountChange add = broker.setListingAccess(AUTH, ACCOUNT, B, true);
            expect(add.status() == Status.OK && add.notifications().equals(List.of(new AccountsChanged(B))),
                    "only newly visible B is notified");
            expect(broker.visibleAccounts(B, TYPE).equals(List.of(ACCOUNT)), "B can list the account");
            status(begin(broker, B, Mode.TOKEN), Status.DENIED, "listing cannot confer token access");
            broker.setListingAccess(AUTH, ACCOUNT, A, true);
            expect(broker.revoke(SCOPE).notifications().isEmpty(),
                    "revocation while still visible stays silent");
        }
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            expect(broker.visibleAccounts(B, TYPE).equals(List.of(ACCOUNT)), "restart preserves listing");
            AccountChange lost = broker.setListingAccess(AUTH, ACCOUNT, B, false);
            expect(lost.notifications().equals(List.of(new AccountsChanged(B))),
                    "lost viewer receives a change");
            expect(broker.visibleAccounts(B, TYPE).isEmpty(), "B can no longer list");
            broker.setListingAccess(AUTH, ACCOUNT, B, true);
            platform.installed.remove(B);
            Set<AccountsChanged> removed = Set.copyOf(broker.remove(ACCOUNT).notifications());
            expect(removed.equals(Set.of(new AccountsChanged(A), new AccountsChanged(AUTH))),
                    "deletion reaches prior eligible viewers only");
        }
    }

    private static void returnedSender(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("sender"));
        Platform platform = new Platform();
        UUID handle = UUID.randomUUID();
        platform.sender = new ReturnSender(AUTH, handle, true);
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            Bind first = bind(begin(broker, A, Mode.LOGIN), "sender path");
            Launch ui = pendingLaunch(broker, first, handle);
            recordAccount(broker, ui);
            expect(returnToA(broker, ui) == Ignore.EVENT, "sender route cannot use direct callback");
            expect(broker.redeemReturnSender(ui.request(), ui.attempt(), ui.ticket(), A, handle)
                    == Ignore.EVENT, "relay cannot redeem the creator's sender");
            expect(broker.redeemReturnSender(ui.request(), ui.attempt(), ui.ticket(), AUTH, UUID.randomUUID())
                    == Ignore.EVENT, "different handle cannot redeem");
            ExecuteReturn execute = redeem(broker, ui, handle);
            expect(!execute.allowFillIn() && execute.task().equals(platform.task),
                    "immutable execution preserves original task and forbids fill-in");
            expect(broker.redeemReturnSender(ui.request(), ui.attempt(), ui.ticket(), AUTH, handle)
                    == Ignore.EVENT, "redemption is single use");
            expect(senderResult(broker, ui, execute, UUID.randomUUID(), execute.execution())
                    == Ignore.EVENT, "wrong task proof");
            expect(senderResult(broker, ui, execute, execute.task(), UUID.randomUUID())
                    == Ignore.EVENT, "wrong execution proof");
            status(senderResult(broker, ui, execute, execute.task(), execute.execution()),
                    Status.OK, "verified sender result returns to A");
            expect(senderResult(broker, ui, execute, execute.task(), execute.execution())
                    == Ignore.EVENT, "sender completion is single use");

            platform.sender = new ReturnSender(AUTH, handle, false);
            Bind canceled = bind(begin(broker, A, Mode.LOGIN), "cancel sender");
            Launch pending = pendingLaunch(broker, canceled, handle);
            platform.sender = null;
            status(broker.redeemReturnSender(pending.request(), pending.attempt(), pending.ticket(), AUTH, handle),
                    Status.DENIED, "creator canceled the sender");

            platform.sender = new ReturnSender(AUTH, handle, false);
            Bind old = bind(begin(broker, A, Mode.LOGIN), "rebind sender");
            Launch oldUi = pendingLaunch(broker, old, handle);
            ExecuteReturn oldExecution = redeem(broker, oldUi, handle);
            expect(oldExecution.allowFillIn(), "mutable fill-in delegated to creator policy");
            Bind retry = bind(broker.authenticatorDied(old.request(), old.attempt(), AUTH), "sender rebind");
            expect(senderResult(broker, oldUi, oldExecution, oldExecution.task(), oldExecution.execution())
                    == Ignore.EVENT, "previous execution rejected after rebind");
            Launch replacement = pendingLaunch(broker, retry, handle);
            platform.now = replacement.deadline();
            status(broker.redeemReturnSender(replacement.request(), replacement.attempt(),
                    replacement.ticket(), AUTH, handle), Status.TIMEOUT, "expired sender rejected");

            Bind changingTask = bind(begin(broker, A, Mode.LOGIN), "task changes");
            Launch taskUi = pendingLaunch(broker, changingTask, handle);
            ExecuteReturn sent = redeem(broker, taskUi, handle);
            platform.task = UUID.randomUUID();
            status(senderResult(broker, taskUi, sent, sent.task(), sent.execution()),
                    Status.DENIED, "destroyed task cannot receive result");
        }
    }

    private static void taskLostAfterReturn(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("task-lost-after-return"));
        Platform platform = new Platform();
        UUID handle = UUID.randomUUID();
        platform.sender = new ReturnSender(AUTH, handle, true);
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            Bind bind = bind(begin(broker, A, Mode.LOGIN), "login awaiting authenticator");
            Launch ui = pendingLaunch(broker, bind, handle);
            ExecuteReturn execution = redeem(broker, ui, handle);
            expect(senderResult(broker, ui, execution, execution.task(), execution.execution())
                    == Ignore.EVENT, "UI returned before the authenticator result");
            platform.task = null;
            expect(platform.installed.contains(A), "client identity remains installed");
            Finish denied = status(broker.authenticatorAccount(ui.request(), ui.attempt(),
                    AUTH, NAME, TYPE), Status.DENIED, "task lost after UI return blocks commit");
            expect(denied.notifications().isEmpty(), "denied login sends no account changes");
            expect(broker.authenticatorAccount(ui.request(), ui.attempt(), AUTH, NAME, TYPE)
                    == Ignore.EVENT, "denial finishes the session");
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "no token grant after task loss");
        }
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            status(begin(broker(ledger, platform), A, Mode.TOKEN), Status.DENIED,
                    "no token grant after reopening");
        }
    }

    private static Launch pendingLaunch(AccountBroker broker, Bind bind, UUID handle) {
        Step step = broker.authenticatorUi(bind.request(), bind.attempt(), AUTH, ACTIVITY, handle);
        expect(step instanceof Launch, "expected pending launch: " + step);
        return (Launch) step;
    }

    private static ExecuteReturn redeem(AccountBroker broker, Launch ui, UUID handle) {
        Step result = broker.redeemReturnSender(ui.request(), ui.attempt(), ui.ticket(), AUTH, handle);
        expect(result instanceof ExecuteReturn, "expected execution: " + result);
        return (ExecuteReturn) result;
    }

    private static Step senderResult(AccountBroker broker, Launch ui, ExecuteReturn permit,
                                     UUID task, UUID execution) {
        return broker.pendingIntentResult(permit.request(), permit.attempt(), ui.ticket(),
                A, AUTH, task, execution, true);
    }

    private static void legacyLedger(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("legacy"));
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            login(broker(ledger, platform));
        }
        Path file = directory.resolve("accounts.bin");
        // The only extra v2 field for this snapshot is its trailing zero listing count.
        byte[] v2 = Files.readAllBytes(file);
        byte[] v1 = java.util.Arrays.copyOf(v2, v2.length - 32 - Integer.BYTES);
        java.nio.ByteBuffer.wrap(v1).putInt(Integer.BYTES, 1);
        byte[] digest = java.security.MessageDigest.getInstance("SHA-256").digest(v1);
        byte[] stored = java.util.Arrays.copyOf(v1, v1.length + digest.length);
        System.arraycopy(digest, 0, stored, v1.length, digest.length);
        Files.write(file, stored);
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            bind(begin(broker, A, Mode.TOKEN), "v1 token grant retained");
            expect(broker.setListingAccess(AUTH, ACCOUNT, B, true).status() == Status.OK,
                    "v1 snapshot supports migration on write");
        }
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            expect(broker(ledger, platform).visibleAccounts(B, TYPE).equals(List.of(ACCOUNT)),
                    "migrated snapshot reopens");
        }
    }

    private static void failedSyncAfterReplace(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("post-replace"));
        Path snapshot = directory.resolve("accounts.bin");
        Platform platform = new Platform();
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            login(broker(ledger, platform));
        }
        byte[] original = Files.readAllBytes(snapshot);
        java.util.concurrent.atomic.AtomicInteger calls = new java.util.concurrent.atomic.AtomicInteger();
        try (AccountLedger ledger = AccountLedger.open(directory, path -> {
            if (calls.incrementAndGet() == 2) {
                expect(!java.util.Arrays.equals(original, Files.readAllBytes(snapshot)),
                        "fault must happen after snapshot replacement");
                throw new IOException("injected directory sync failure after replacement");
            }
            try (var channel = java.nio.channels.FileChannel.open(path,
                    java.nio.file.StandardOpenOption.READ)) {
                channel.force(true);
            }
        })) {
            AccountBroker broker = broker(ledger, platform);
            Launch ui = launch(broker, bind(begin(broker, B, Mode.LOGIN), "second grant"));
            recordAccount(broker, ui);
            Finish failed = status(broker.uiReturn(ui.request(), ui.attempt(), ui.ticket(), B, AUTH, true),
                    Status.STORAGE, "post-replace sync failure");
            expect(failed.notifications().isEmpty(), "failed commit emits no notifications");
            status(begin(broker, A, Mode.TOKEN), Status.STORAGE, "failed writer unavailable");
        }
        boolean reopened = false;
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            reopened = true;
            expect(!ledger.hasGrant(new Scope(ACCOUNT, B, "default")),
                    "reopen exposes failed grant");
        } catch (IOException expected) {
            expect(expected.getMessage().equals("unconfirmed account ledger write"),
                    "reopen must reject the unconfirmed snapshot");
        }
        expect(!reopened, "unconfirmed snapshot must fail closed");
    }

    private static void writerLock(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("writer-lock"));
        Path alias = Files.createSymbolicLink(root.resolve("writer-alias"), directory.toAbsolutePath());
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            expect(!ledger.hasGrant(SCOPE), "new writer snapshot empty");
            expect(probeLock(directory).equals("BUSY"), "kernel lock before overlap");
            boolean rejected = false;
            try (AccountLedger second = AccountLedger.open(alias)) {
                expect(!second.hasGrant(SCOPE), "duplicate writer snapshot");
            } catch (IOException expected) {
                rejected = true;
            }
            expect(rejected, "same-directory alias rejected before opening a channel");
            expect(probeLock(directory).equals("BUSY"), "kernel lock after rejected second writer");
        }
        expect(probeLock(directory).equals("ACQUIRED"), "kernel lock released by owner close");
    }

    private static String probeLock(Path directory) throws Exception {
        String executable = Path.of(System.getProperty("java.home"), "bin", "java").toString();
        Process child = new ProcessBuilder(executable, "-cp", System.getProperty("java.class.path"),
                AccountBrokerTest.class.getName(), directory.toString(), "lock-probe")
                .redirectErrorStream(true).start();
        if (!child.waitFor(5, TimeUnit.SECONDS)) {
            child.destroyForcibly();
            throw new IOException("lock probe JVM timed out");
        }
        String output = new String(child.getInputStream().readAllBytes(),
                java.nio.charset.StandardCharsets.UTF_8).strip();
        if (child.exitValue() != 0) throw new IOException("lock probe JVM failed: " + output);
        return output;
    }

    private static void verifiedAccount(Path root) throws Exception {
        Path directory = Files.createDirectory(root.resolve("verified-account"));
        Platform platform = new Platform();
        String otherName = "other-synthetic";
        try (AccountLedger ledger = AccountLedger.open(directory)) {
            AccountBroker broker = broker(ledger, platform);
            Bind bind = bind(begin(broker, A, Mode.LOGIN), "nameless login");
            expect(bind.accountName() == null, "addAccount bind must not select a name");
            Launch ui = launch(broker, bind);
            expect(returnToA(broker, ui) == Ignore.EVENT, "UI success alone cannot commit");
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "no grant before verified result");
            expect(broker.authenticatorAccount(ui.request(), ui.attempt(), B, NAME, TYPE)
                    == Ignore.EVENT, "foreign account callback ignored");
            Finish issued = status(broker.authenticatorAccount(ui.request(), ui.attempt(), AUTH, otherName, TYPE),
                    Status.OK, "authenticated result completes pending UI");
            expect(issued.account().equals(new Account(AUTH, TYPE, otherName)), "finish names verified account");
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "default name has no grant");
            Bind token = bind(broker.beginToken(UUID.randomUUID(), A, TYPE, otherName, "default"),
                    "returned account has grant");
            status(broker.authenticatorToken(token.request(), token.attempt(), AUTH, NAME, TYPE, TOKEN, 999),
                    Status.INVALID, "token for a different account rejected");
            Bind wrongType = bind(broker.beginToken(UUID.randomUUID(), A, TYPE, otherName, "default"),
                    "wrong-account token was not cached");
            status(broker.authenticatorToken(wrongType.request(), wrongType.attempt(), AUTH,
                    otherName, "wrong-type", TOKEN, 999), Status.INVALID, "token for different type rejected");

            Bind retryStart = bind(begin(broker, A, Mode.LOGIN), "retry result account");
            Launch old = launch(broker, retryStart);
            recordAccount(broker, old);
            Bind retry = bind(broker.authenticatorDied(old.request(), old.attempt(), AUTH), "retry account");
            Launch current = launch(broker, retry);
            expect(broker.authenticatorAccount(current.request(), old.attempt(), AUTH, NAME, TYPE)
                    == Ignore.EVENT, "previous attempt cannot supply account");
            expect(returnToA(broker, current) == Ignore.EVENT, "rebind drops earlier verified account");
            status(broker.authenticatorAccount(current.request(), current.attempt(), AUTH, NAME, "wrong-type"),
                    Status.INVALID, "login result with wrong type rejected");
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "invalid login result made no grant");

            Bind untyped = bind(broker.beginLogin(UUID.randomUUID(), A, TYPE, null), "untyped addAccount");
            Launch untypedUi = launch(broker, untyped);
            recordAccount(broker, untypedUi);
            status(returnToA(broker, untypedUi), Status.OK, "untyped login completes with listing only");
            expect(broker.visibleAccounts(A, TYPE).contains(ACCOUNT), "untyped login is visible");
            status(begin(broker, A, Mode.TOKEN), Status.DENIED, "untyped login grants no token");
        }
    }

    private static final String GOOGLE = "com.google";

    private static void delegatedVisibility(Path root, long version, String signer, String members) throws Exception {
        Platform platform = new Platform();
        Peer gms = new Peer(0, 2009, "com.google.android.gms", signer, "gms-install");
        Peer impostor = new Peer(0, gms.uid(), gms.packageName(), "different-signer", gms.installation());
        Peer newGms = new Peer(0, gms.uid(), gms.packageName(), signer, "gms-reinstall");
        Peer alias = new Peer(0, A.uid(), "fixture.shared", "different-signer", "shared-install");
        Endpoint gmsChannel = endpoint(gms);
        Endpoint caller = new Endpoint(A.user(), A.uid(), null);
        platform.installed.add(gms);
        platform.accountType = GOOGLE;
        platform.registration = new Registration(gms, ACTIVITY);
        platform.approval = new GmsInstallation(gms, version, members);
        try (AccountLedger ledger = AccountLedger.open(Files.createDirectory(root.resolve("delegated-visibility")))) {
            AccountBroker broker = broker(ledger, platform);
            expect(broker.dispatchDelegatedAccountCall(gmsChannel, caller, GOOGLE,
                    call -> call.visibleAccountsForPackage(gmsChannel, A.packageName())).isEmpty(),
                    "GMS query without target consent returns empty");
            Bind bind = bind(broker.beginLogin(UUID.randomUUID(), A, GOOGLE, "default"), "Google account login");
            Step launched = broker.authenticatorUi(bind.request(), bind.attempt(), gms, ACTIVITY);
            expect(launched instanceof Launch, "GMS opens authentication window");
            Launch ui = (Launch) launched;
            expect(broker.authenticatorAccount(ui.request(), ui.attempt(), gms, NAME, GOOGLE) == Ignore.EVENT,
                    "GMS result waits for UI");
            status(broker.uiReturn(ui.request(), ui.attempt(), ui.ticket(), A, gms, true),
                    Status.OK, "Google account login completes");

            Account googleAccount = new Account(gms, GOOGLE, NAME);
            ManagedProviderBoundaryFixture.verify(broker, gmsChannel, caller, googleAccount);
            ManagedProviderBoundaryFixture.dispatch(broker, gmsChannel, caller, GOOGLE, () -> {
                expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName())
                        .equals(List.of(googleAccount)), "frozen installer proof allows the active provider query");
                GmsInstallation prior = platform.approval;
                platform.approval = new GmsInstallation(newGms, version, members);
                try {
                    expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName()).isEmpty(),
                            "changed installer proof alone denies the active provider query");
                } finally {
                    platform.approval = prior;
                }
                expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName())
                        .equals(List.of(googleAccount)), "restored installer proof allows the active provider query");
                return null;
            });
            expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName()) == null,
                    "provider ingress cannot query after dispatch ends");

            DelegatedAccountCall finishedCall = broker.dispatchDelegatedAccountCall(gmsChannel, caller, GOOGLE, call -> {
                expect(call.visibleAccountsForPackage(gmsChannel, A.packageName())
                        .equals(List.of(new Account(gms, GOOGLE, NAME))), "GMS sees A's actual account projection");
                expect(call.visibleAccountsForPackage(gmsChannel, B.packageName()).isEmpty(),
                        "caller must match target package");
                expect(call.visibleAccountsForPackage(endpoint(B), A.packageName()).isEmpty(),
                        "active call cannot be presented by another provider");
                try (var worker = Executors.newSingleThreadExecutor()) {
                    try {
                        expect(worker.submit(() -> call.visibleAccountsForPackage(gmsChannel, A.packageName()))
                                        .get(5, TimeUnit.SECONDS).isEmpty(),
                                "another thread cannot reuse an active provider call");
                    } catch (Exception error) {
                        throw new AssertionError("cross-thread query did not complete", error);
                    }
                }
                platform.installed.add(alias);
                expect(call.visibleAccountsForPackage(gmsChannel, A.packageName()).isEmpty(),
                        "active origin with newly ambiguous UID is denied");
                platform.installed.remove(alias);
                platform.installed.add(newGms);
                platform.approval = new GmsInstallation(newGms, version, members);
                platform.registration = new Registration(newGms, ACTIVITY);
                expect(call.visibleAccountsForPackage(endpoint(newGms), A.packageName()).isEmpty(),
                        "active call is bound to provider generation");
                expect(call.visibleAccountsForPackage(gmsChannel, A.packageName()).isEmpty(),
                        "provider pin rechecked on lookup");
                return call;
            });
            platform.installed.remove(newGms);
            platform.approval = new GmsInstallation(gms, version, members);
            platform.registration = new Registration(gms, ACTIVITY);
            expect(finishedCall.visibleAccountsForPackage(gmsChannel, A.packageName()).isEmpty(),
                    "completed provider call cannot be reused");

            platform.approval = new GmsInstallation(gms, version + 1, members);
            expectDelegationDenied(broker, gmsChannel, caller, "unfrozen GMS version");
            platform.approval = new GmsInstallation(gms, version, "wrong-member-set");
            expectDelegationDenied(broker, gmsChannel, caller, "unfrozen GMS member set");
            platform.approval = new GmsInstallation(newGms, version, members);
            expectDelegationDenied(broker, gmsChannel, caller, "unapproved GMS install generation");

            platform.installed.add(impostor);
            platform.approval = new GmsInstallation(impostor, version, members);
            platform.registration = new Registration(impostor, ACTIVITY);
            expectDelegationDenied(broker, endpoint(impostor), caller, "unfrozen GMS signer");
            platform.installed.remove(impostor);
            platform.approval = new GmsInstallation(gms, version, members);
            platform.registration = new Registration(gms, ACTIVITY);

            Peer otherUser = new Peer(1, A.uid(), A.packageName(), A.signingDigest(), A.installation());
            platform.installed.add(otherUser);
            expectProviderDispatchDenied(broker, gmsChannel, endpoint(otherUser), "cross-user origin");

            platform.installed.add(alias);
            expectProviderDispatchDenied(broker, gmsChannel, caller, "shared UID with no origin proof");
            expectProviderDispatchDenied(broker, gmsChannel, endpoint(A), "unverified shared UID origin proof");
            expectDelegationDenied(broker, gmsChannel, caller, "ambiguous shared UID origin");
            expectDelegationDenied(broker, gmsChannel, new Endpoint(A.user(), A.uid(), B),
                    "package proof belongs to another kernel UID");
            Peer reinstalledA = new Peer(A.user(), A.uid(), A.packageName(), A.signingDigest(), "new-install");
            broker.dispatchDelegatedAccountCall(gmsChannel, endpoint(A), GOOGLE, attested -> {
                expect(!attested.visibleAccountsForPackage(gmsChannel, A.packageName()).isEmpty(),
                        "attested package resolves shared UID");
                platform.installed.remove(A);
                platform.installed.add(reinstalledA);
                expect(attested.visibleAccountsForPackage(gmsChannel, A.packageName()).isEmpty(),
                        "origin install is checked again on use");
                expect(broker.dispatchDelegatedAccountCall(gmsChannel, endpoint(reinstalledA), GOOGLE,
                        newCall -> newCall.visibleAccountsForPackage(gmsChannel, A.packageName())).isEmpty(),
                        "reinstall cannot inherit the previous listing grant");
                return null;
            });
            platform.installed.remove(alias);
            platform.installed.remove(reinstalledA);
            platform.installed.add(A);
            ManagedProviderBoundaryFixture.dispatch(broker, gmsChannel, caller, GOOGLE, () -> {
                expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName())
                        .equals(List.of(googleAccount)), "original install can query before reinstall");
                platform.installed.remove(A);
                platform.installed.add(reinstalledA);
                expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName()).isEmpty(),
                        "origin reinstall invalidates the active provider query");
                // A per-package answer can lag the current UID binding.
                platform.staleInstalledAnswer = A;
                try {
                    expect(ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName()).isEmpty(),
                            "fresh UID binding rejects reinstall even with a stale installed answer");
                } finally {
                    platform.staleInstalledAnswer = null;
                }
                return null;
            });
            expect(ManagedProviderBoundaryFixture.dispatch(broker, gmsChannel, caller, GOOGLE,
                    () -> ManagedProviderBoundaryFixture.query(gmsChannel, GOOGLE, A.packageName())).isEmpty(),
                    "reinstalled origin through provider dispatch cannot inherit the previous listing grant");
        }
    }

    private static Endpoint endpoint(Peer peer) {
        return new Endpoint(peer.user(), peer.uid(), peer);
    }

    private static void expectDelegationDenied(AccountBroker broker, Endpoint provider, Endpoint origin,
                                               String reason) {
        try {
            broker.dispatchDelegatedAccountCall(provider, origin, GOOGLE, unexpected -> {
                throw new AssertionError(reason + " must reject delegation");
            });
        } catch (SecurityException expected) {
            // Denied before obtaining an active call.
        }
    }

    private static void expectProviderDispatchDenied(AccountBroker broker, Endpoint provider, Endpoint origin,
                                                     String reason) {
        try {
            ManagedProviderBoundaryFixture.dispatch(broker, provider, origin, GOOGLE, () -> {
                throw new AssertionError(reason + " must reject delegation");
            });
        } catch (SecurityException expected) {
            // Denied before entering the provider handler.
        }
    }

    private static void recordAccount(AccountBroker broker, Launch ui) {
        expect(broker.authenticatorAccount(ui.request(), ui.attempt(), AUTH, NAME, TYPE)
                == Ignore.EVENT, "authenticator result waits for UI");
    }

    private static AccountBroker broker(AccountLedger ledger, Platform platform) {
        return new AccountBroker(platform, ledger, () -> platform.now);
    }

    private static Step begin(AccountBroker broker, Peer peer, Mode mode) {
        UUID request = UUID.randomUUID();
        return mode == Mode.LOGIN ? broker.beginLogin(request, peer, TYPE, "default")
                : broker.beginToken(request, peer, TYPE, NAME, "default");
    }

    private static Bind bind(Step step, String message) {
        expect(step instanceof Bind, message + ": " + step);
        return (Bind) step;
    }

    private static Launch launch(AccountBroker broker, Bind bind) {
        Step step = broker.authenticatorUi(bind.request(), bind.attempt(), AUTH, ACTIVITY);
        expect(step instanceof Launch, "expected launch: " + step);
        return (Launch) step;
    }

    private static Step returnToA(AccountBroker broker, Launch ui) {
        return broker.uiReturn(ui.request(), ui.attempt(), ui.ticket(), A, AUTH, true);
    }

    private static void login(AccountBroker broker) {
        Launch ui = launch(broker, bind(begin(broker, A, Mode.LOGIN), "login"));
        recordAccount(broker, ui);
        status(returnToA(broker, ui), Status.OK, "login completes");
    }

    private static Finish status(Step step, Status expected, String message) {
        expect(step instanceof Finish finish && finish.status() == expected, message + ": " + step);
        return (Finish) step;
    }

    private static void expect(boolean satisfied, String message) {
        if (!satisfied) throw new AssertionError(message);
    }
}
