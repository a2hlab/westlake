package adapter.account.host;

import adapter.account.host.AccountBroker.Account;
import adapter.account.host.AccountBroker.Peer;
import adapter.account.host.AccountBroker.Scope;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import static java.nio.file.StandardCopyOption.ATOMIC_MOVE;
import static java.nio.file.StandardCopyOption.REPLACE_EXISTING;
import static java.nio.file.StandardOpenOption.CREATE;
import static java.nio.file.StandardOpenOption.READ;
import static java.nio.file.StandardOpenOption.WRITE;

/** Host reference store. The adapter must supply a service-private, user-unlocked directory. */
public final class AccountLedger implements AutoCloseable {
    private static final int MAGIC = 0x4e484143;
    private static final int VERSION = 2;
    private static final int DIGEST_LENGTH = 32;
    private static final int MAX_BYTES = 64 * 1024 * 1024;
    private static final int MAX_ACCOUNTS = 512;
    private static final int MAX_GRANTS = 2048;

    private record Listing(Account account, Peer client) {
        Listing {
            if (account.owner().user() != client.user()) throw new IllegalArgumentException("cross-user");
        }
    }
    private record Snapshot(Set<Account> accounts, Set<Scope> grants, Set<Listing> listings) {}
    private static final Set<Object> ACTIVE_WRITERS = new HashSet<>();

    @FunctionalInterface
    interface DirectorySync {
        void force(Path directory) throws IOException;
    }

    private final FileChannel writer;
    private final Object writerKey;
    private final DirectorySync directorySync;
    private final Path directory;
    private final Path file;
    private final Path pending;
    private Snapshot snapshot;
    private boolean closed;

    public static AccountLedger open(Path directory) throws IOException {
        return open(directory, AccountLedger::forceDirectory);
    }

    static AccountLedger open(Path directory, DirectorySync directorySync) throws IOException {
        Path realDirectory = directory.toRealPath();
        Object fileKey = Files.readAttributes(realDirectory, BasicFileAttributes.class).fileKey();
        Object writerKey = fileKey == null ? realDirectory : fileKey;
        // Do this before opening accounts.lock. On POSIX, closing a second descriptor can
        // drop the process's lock even while the first channel still reports a valid lock.
        synchronized (ACTIVE_WRITERS) {
            if (!ACTIVE_WRITERS.add(writerKey)) throw new IOException("account ledger already has a writer");
        }
        FileChannel writer = null;
        try {
            writer = FileChannel.open(realDirectory.resolve("accounts.lock"), CREATE, WRITE);
            FileLock lock = writer.tryLock();
            if (lock == null) throw new IOException("account ledger already has a writer");
            return new AccountLedger(realDirectory, writer, writerKey, directorySync);
        } catch (IOException | RuntimeException e) {
            try {
                releaseWriter(writer, writerKey);
            } catch (IOException closeFailure) {
                e.addSuppressed(closeFailure);
            }
            if (e instanceof OverlappingFileLockException) {
                throw new IOException("account ledger already has a writer", e);
            }
            throw e;
        }
    }

    private AccountLedger(Path directory, FileChannel writer, Object writerKey,
                          DirectorySync directorySync) throws IOException {
        this.directory = directory;
        this.writer = writer;
        this.writerKey = writerKey;
        this.directorySync = java.util.Objects.requireNonNull(directorySync);
        file = directory.resolve("accounts.bin");
        pending = directory.resolve("accounts.pending");
        try {
            Files.readAttributes(pending, BasicFileAttributes.class, java.nio.file.LinkOption.NOFOLLOW_LINKS);
            throw new IOException("unconfirmed account ledger write");
        } catch (java.nio.file.NoSuchFileException absent) {
            snapshot = read(file);
        }
    }

    private static void releaseWriter(FileChannel writer, Object writerKey) throws IOException {
        synchronized (ACTIVE_WRITERS) {
            try {
                if (writer != null) writer.close();
            } finally {
                ACTIVE_WRITERS.remove(writerKey);
            }
        }
    }

    boolean hasGrant(Scope scope) {
        return snapshot.grants.contains(scope);
    }

    List<Account> visibleAccounts(Peer owner, String type, Peer client) {
        Set<Account> candidates = new HashSet<>();
        if (owner.equals(client)) {
            candidates.addAll(snapshot.accounts);
        } else {
            for (Scope scope : snapshot.grants) {
                if (scope.client().equals(client)) candidates.add(scope.account());
            }
            for (Listing listing : snapshot.listings) {
                if (listing.client.equals(client)) candidates.add(listing.account);
            }
        }
        return candidates.stream()
                .filter(account -> account.owner().equals(owner) && account.type().equals(type))
                .sorted(java.util.Comparator.comparing(Account::name))
                .toList();
    }

    Set<Peer> viewers(Account account) {
        Set<Peer> peers = new HashSet<>();
        if (!snapshot.accounts.contains(account)) return peers;
        peers.add(account.owner());
        for (Scope scope : snapshot.grants) {
            if (scope.account().equals(account)) peers.add(scope.client());
        }
        for (Listing listing : snapshot.listings) {
            if (listing.account.equals(account)) peers.add(listing.client);
        }
        return peers;
    }

    boolean setListingAccess(Account account, Peer client, boolean allowed) throws IOException {
        if (!snapshot.accounts.contains(account)) return false;
        Listing listing = new Listing(account, client);
        if (snapshot.listings.contains(listing) == allowed) return true;
        if (allowed && snapshot.listings.size() >= MAX_GRANTS) return false;
        Set<Listing> listings = new HashSet<>(snapshot.listings);
        if (allowed) listings.add(listing);
        else listings.remove(listing);
        publish(new Snapshot(snapshot.accounts, snapshot.grants, listings));
        return true;
    }

    boolean recordLogin(Account account, Peer client, String tokenType) throws IOException {
        if (tokenType != null) return grant(new Scope(account, client, tokenType));
        Listing listing = new Listing(account, client);
        if (snapshot.listings.contains(listing)) return true;
        if (snapshot.listings.size() >= MAX_GRANTS
                || (snapshot.accounts.size() >= MAX_ACCOUNTS && !snapshot.accounts.contains(account))) {
            return false;
        }
        Set<Account> accounts = new HashSet<>(snapshot.accounts);
        Set<Listing> listings = new HashSet<>(snapshot.listings);
        accounts.add(account);
        listings.add(listing);
        publish(new Snapshot(accounts, snapshot.grants, listings));
        return true;
    }

    private boolean grant(Scope scope) throws IOException {
        if (hasGrant(scope)) return true;
        if (snapshot.grants.size() >= MAX_GRANTS
                || (snapshot.accounts.size() >= MAX_ACCOUNTS
                && !snapshot.accounts.contains(scope.account()))) return false;
        Set<Account> accounts = new HashSet<>(snapshot.accounts);
        Set<Scope> grants = new HashSet<>(snapshot.grants);
        accounts.add(scope.account());
        grants.add(scope);
        publish(new Snapshot(accounts, grants, snapshot.listings));
        return true;
    }

    void revoke(Scope scope) throws IOException {
        if (!hasGrant(scope)) return;
        Set<Scope> grants = new HashSet<>(snapshot.grants);
        grants.remove(scope);
        publish(new Snapshot(snapshot.accounts, grants, snapshot.listings));
    }

    void remove(Account account) throws IOException {
        if (!snapshot.accounts.contains(account)) return;
        Set<Account> accounts = new HashSet<>(snapshot.accounts);
        Set<Scope> grants = new HashSet<>(snapshot.grants);
        accounts.remove(account);
        grants.removeIf(scope -> scope.account().equals(account));
        Set<Listing> listings = new HashSet<>(snapshot.listings);
        listings.removeIf(listing -> listing.account.equals(account));
        publish(new Snapshot(accounts, grants, listings));
    }

    private void publish(Snapshot next) throws IOException {
        if (!writer.isOpen()) throw new IOException("account ledger is closed");

        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (DataOutputStream out = new DataOutputStream(bytes)) {
            out.writeInt(MAGIC);
            out.writeInt(VERSION);
            out.writeInt(next.accounts.size());
            for (Account account : next.accounts) writeAccount(out, account);
            out.writeInt(next.grants.size());
            for (Scope scope : next.grants) {
                writeAccount(out, scope.account());
                writePeer(out, scope.client());
                out.writeUTF(scope.tokenType());
            }
            out.writeInt(next.listings.size());
            for (Listing listing : next.listings) {
                writeAccount(out, listing.account);
                writePeer(out, listing.client);
            }
        }
        byte[] payload = bytes.toByteArray();
        if (payload.length + DIGEST_LENGTH > MAX_BYTES) {
            throw new IOException("account snapshot exceeds size limit");
        }
        Path temporary = Files.createTempFile(directory, ".accounts-", ".txn");
        try {
            try (FileChannel stream = FileChannel.open(temporary, WRITE)) {
                writeAll(stream, payload);
                writeAll(stream, digest(payload));
                stream.force(true);
            }
            // Publish a durable fail-closed marker before replacing the only readable snapshot.
            Files.createFile(pending);
            directorySync.force(directory);
            Files.move(temporary, file, ATOMIC_MOVE, REPLACE_EXISTING);
            directorySync.force(directory);
            Files.delete(pending);
        } catch (IOException failure) {
            try {
                Files.deleteIfExists(temporary);
            } catch (IOException cleanupFailure) {
                failure.addSuppressed(cleanupFailure);
            }
            throw failure;
        }
        snapshot = next;
        // The snapshot was synced with the marker still present. If removal is not durable
        // and the marker reappears after a crash, reopening fails closed.
        try {
            directorySync.force(directory);
        } catch (IOException markerCleanupFailure) {
            // The already-durable snapshot is the committed result.
        }
    }

    private static void forceDirectory(Path directory) throws IOException {
        try (FileChannel dir = FileChannel.open(directory, READ)) {
            dir.force(true);
        }
    }

    private static Snapshot read(Path file) throws IOException {
        byte[] bytes;
        try (var stream = Files.newInputStream(file)) {
            bytes = stream.readNBytes(MAX_BYTES + 1);
        } catch (java.nio.file.NoSuchFileException e) {
            return new Snapshot(Set.of(), Set.of(), Set.of());
        }
        if (bytes.length <= DIGEST_LENGTH || bytes.length > MAX_BYTES) {
            throw new IOException("invalid account snapshot size");
        }
        byte[] payload = Arrays.copyOf(bytes, bytes.length - DIGEST_LENGTH);
        byte[] expected = Arrays.copyOfRange(bytes, payload.length, bytes.length);
        if (!MessageDigest.isEqual(digest(payload), expected)) {
            throw new IOException("invalid account snapshot digest");
        }
        try (DataInputStream in = new DataInputStream(new ByteArrayInputStream(payload))) {
            if (in.readInt() != MAGIC) throw new IOException("unsupported account snapshot");
            int version = in.readInt();
            if (version != 1 && version != VERSION) throw new IOException("unsupported account snapshot");
            Set<Account> accounts = new HashSet<>();
            Set<Scope> grants = new HashSet<>();
            int accountCount = count(in, MAX_ACCOUNTS);
            for (int i = 0; i < accountCount; i++) {
                if (!accounts.add(readAccount(in))) throw new IOException("duplicate account");
            }
            int grantCount = count(in, MAX_GRANTS);
            for (int i = 0; i < grantCount; i++) {
                Scope scope = new Scope(readAccount(in), readPeer(in), in.readUTF());
                if (!accounts.contains(scope.account()) || !grants.add(scope)) {
                    throw new IOException("invalid account grant");
                }
            }
            Set<Listing> listings = new HashSet<>();
            if (version >= 2) {
                int listingCount = count(in, MAX_GRANTS);
                for (int i = 0; i < listingCount; i++) {
                    Listing listing = new Listing(readAccount(in), readPeer(in));
                    if (!accounts.contains(listing.account) || !listings.add(listing)) {
                        throw new IOException("invalid account listing");
                    }
                }
            }
            if (in.read() != -1) throw new IOException("trailing account snapshot data");
            return new Snapshot(accounts, grants, listings);
        } catch (IllegalArgumentException e) {
            throw new IOException("invalid account snapshot fields", e);
        }
    }

    private static byte[] digest(byte[] bytes) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(bytes);
        } catch (NoSuchAlgorithmException e) {
            throw new AssertionError(e);
        }
    }

    private static void writeAll(FileChannel stream, byte[] bytes) throws IOException {
        ByteBuffer buffer = ByteBuffer.wrap(bytes);
        while (buffer.hasRemaining()) stream.write(buffer);
    }

    private static int count(DataInputStream in, int max) throws IOException {
        int count = in.readInt();
        if (count < 0 || count > max) throw new IOException("invalid account snapshot count");
        return count;
    }

    private static void writeAccount(DataOutputStream out, Account account) throws IOException {
        writePeer(out, account.owner());
        out.writeUTF(account.type());
        out.writeUTF(account.name());
    }

    private static Account readAccount(DataInputStream in) throws IOException {
        return new Account(readPeer(in), in.readUTF(), in.readUTF());
    }

    private static void writePeer(DataOutputStream out, Peer peer) throws IOException {
        out.writeInt(peer.user());
        out.writeInt(peer.uid());
        out.writeUTF(peer.packageName());
        out.writeUTF(peer.signingDigest());
        out.writeUTF(peer.installation());
    }

    private static Peer readPeer(DataInputStream in) throws IOException {
        return new Peer(in.readInt(), in.readInt(), in.readUTF(), in.readUTF(), in.readUTF());
    }

    @Override public synchronized void close() throws IOException {
        if (closed) return;
        closed = true;
        releaseWriter(writer, writerKey);
    }
}
