/*
 * Copyright (C) 2026 Nanhai+ contributors
 * SPDX-License-Identifier: Apache-2.0
 *
 * Settings semantics compared with AOSP 17 SyncStorageEngine. Also informed by
 * westlake 70c881ecc9064068ba0c60a3bfaf164681974a5d (Apache-2.0), rewritten for
 * checked caller/account authority and concurrent processes;
 * Google-account default inheritance follows westlake 13b664f1e08808ea33c0a26652288d2bf488dae2; no private GMS DB access.
 */
package adapter.contentprovider;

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
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.OpenOption;
import java.util.HashSet;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;

/** The directory must be supplied by the trusted content host, never by an IPC request. */
public final class SyncSettingsStore {
    private static final int MAGIC = 0x4e485332;
    private static final int MAX_BYTES = 4 * 1024 * 1024;
    private static final int MAX_ROWS = 4096;

    /** Binds each operation to the live authenticated caller, account access and permissions. */
    public interface Access {
        void check(Key key, boolean write);
        void checkMaster(int user, boolean write);
    }

    public static final class Key {
        public final int user;
        public final int ownerUid;
        public final long generation;
        public final String ownerPackage;
        public final String accountName;
        public final String accountType;
        public final String authority;
        public Key(int user, int ownerUid, long generation, String ownerPackage,
                String accountName, String accountType, String authority) {
            if (user < 0 || ownerUid < 0 || generation <= 0) {
                throw new IllegalArgumentException("Incomplete sync identity");
            }
            this.user = user;
            this.ownerUid = ownerUid;
            this.generation = generation;
            this.ownerPackage = text(ownerPackage);
            this.accountName = text(accountName);
            this.accountType = text(accountType);
            this.authority = text(authority);
        }
        @Override public boolean equals(Object other) {
            if (!(other instanceof Key)) return false;
            Key k = (Key) other;
            return user == k.user && ownerUid == k.ownerUid && generation == k.generation
                    && ownerPackage.equals(k.ownerPackage) && accountName.equals(k.accountName)
                    && accountType.equals(k.accountType) && authority.equals(k.authority);
        }
        @Override public int hashCode() {
            return Objects.hash(user, ownerUid, generation, ownerPackage, accountName, accountType, authority);
        }
    }

    public static final class Settings {
        public final int syncable;
        public final boolean automatic;
        public final boolean automaticExplicit;
        private final Boolean automaticChoice;
        private Settings(int syncable, Boolean automaticChoice, Key key) {
            this.syncable = syncable;
            this.automaticChoice = automaticChoice;
            this.automaticExplicit = automaticChoice != null;
            this.automatic = automaticChoice != null ? automaticChoice : "com.google".equals(key.accountType);
        }
    }

    private static final class State {
        final Map<Key, Settings> settings = new HashMap<>();
        final Map<Integer, Boolean> masters = new HashMap<>();
    }
    @FunctionalInterface private interface Operation<T> { T run(State state) throws IOException; }
    private final Path directory;
    private final Path data;
    private final Path lock;
    private final Access access;
    private final boolean defaultMaster;

    public SyncSettingsStore(Path approvedDirectory, Access access, boolean defaultMaster) throws IOException {
        this.access = Objects.requireNonNull(access, "Sync authorization unavailable");
        if (Files.isSymbolicLink(approvedDirectory)
                || !Files.isDirectory(approvedDirectory, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Approved sync directory unavailable");
        }
        directory = approvedDirectory.toRealPath();
        data = directory.resolve("sync-settings.bin");
        lock = directory.resolve("sync-settings.lock");
        this.defaultMaster = defaultMaster;
    }

    public Settings get(Key key) throws IOException {
        access.check(key, false);
        return locked(false, state -> {
            access.check(key, false);
            return state.settings.getOrDefault(key, new Settings(-1, null, key));
        });
    }

    public void setAutomatic(Key key, boolean automatic) throws IOException {
        access.check(key, true);
        locked(true, () -> access.check(key, true), state -> {
            access.check(key, true);
            Settings old = state.settings.getOrDefault(key, new Settings(-1, null, key));
            state.settings.put(key, new Settings(old.syncable, automatic, key));
            return null;
        });
    }

    public void setSyncable(Key key, int syncable) throws IOException {
        access.check(key, true);
        locked(true, () -> access.check(key, true), state -> {
            access.check(key, true);
            Settings old = state.settings.getOrDefault(key, new Settings(-1, null, key));
            state.settings.put(key, new Settings(Math.max(-1, syncable), old.automaticChoice, key));
            return null;
        });
    }

    public boolean master(int user) throws IOException {
        if (user < 0) throw new IllegalArgumentException("Invalid sync user");
        access.checkMaster(user, false);
        return locked(false, state -> {
            access.checkMaster(user, false);
            return state.masters.getOrDefault(user, defaultMaster);
        });
    }

    public void setMaster(int user, boolean enabled) throws IOException {
        if (user < 0) throw new IllegalArgumentException("Invalid sync user");
        access.checkMaster(user, true);
        locked(true, () -> access.checkMaster(user, true), state -> {
            access.checkMaster(user, true);
            if (user < 0) throw new IllegalArgumentException("Invalid sync user");
            state.masters.put(user, enabled);
            return null;
        });
    }

    public void remove(Key key) throws IOException {
        access.check(key, true);
        locked(true, () -> access.check(key, true), state -> {
            access.check(key, true);
            state.settings.remove(key);
            return null;
        });
    }

    private <T> T locked(boolean write, Operation<T> operation) throws IOException {
        if (write) throw new IllegalArgumentException("Write requires a final authorization guard");
        return locked(false, null, operation);
    }
    private <T> T locked(boolean write, Runnable commitGuard, Operation<T> operation) throws IOException {
        if (write) Objects.requireNonNull(commitGuard, "Commit authorization unavailable");
        if (Files.isSymbolicLink(data) || Files.isSymbolicLink(lock)) {
            throw new IOException("Sync state cannot be a symlink");
        }
        java.util.Set<OpenOption> options = new HashSet<>(Arrays.asList(
                StandardOpenOption.CREATE, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS));
        try (FileChannel channel = FileChannel.open(lock, options,
                PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")))) {
            long deadline = System.nanoTime() + 10_000_000_000L;
            FileLock acquired = null;
            while (acquired == null && System.nanoTime() < deadline) {
                try { acquired = channel.tryLock(); }
                catch (OverlappingFileLockException busy) { /* Another instance in this process. */ }
                if (acquired == null) {
                    try { Thread.sleep(5); }
                    catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                        throw new IOException("Interrupted waiting for sync state", interrupted);
                    }
                }
            }
            if (acquired == null) throw new IOException("Sync settings lock timed out");
            try {
                State state = read();
                T result = operation.run(state);
                if (write) persist(state, commitGuard);
                return result;
            } finally { acquired.release(); }
        }
    }

    private State read() throws IOException {
        State state = new State();
        BasicFileAttributes attributes;
        try { attributes = Files.readAttributes(data, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS); }
        catch (NoSuchFileException absent) { return state; }
        if (!attributes.isRegularFile()) throw new IOException("Invalid sync settings file");
        byte[] bytes;
        try (FileChannel channel = FileChannel.open(data, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS)) {
            long size = channel.size();
            if (size < 44 || size > MAX_BYTES) throw new IOException("Invalid sync state size");
            ByteBuffer buffer = ByteBuffer.allocate((int) size);
            while (buffer.hasRemaining()) {
                if (channel.read(buffer) < 0) throw new IOException("Truncated sync state read");
            }
            if (channel.read(ByteBuffer.allocate(1)) != -1) throw new IOException("Sync state changed during read");
            bytes = buffer.array();
        }
        if (bytes.length < 44 || bytes.length > MAX_BYTES) throw new IOException("Truncated sync state");
        byte[] body = Arrays.copyOf(bytes, bytes.length - 32);
        if (!MessageDigest.isEqual(digest(body), Arrays.copyOfRange(bytes, body.length, bytes.length))) {
            throw new IOException("Sync settings checksum mismatch");
        }
        try (DataInputStream in = new DataInputStream(new ByteArrayInputStream(body))) {
            if (in.readInt() != MAGIC) throw new IOException("Sync settings version mismatch");
            int masters = count(in.readInt());
            for (int i = 0; i < masters; i++) {
                int user = in.readInt();
                if (user < 0 || state.masters.put(user, readBoolean(in)) != null) {
                    throw new IOException("Invalid sync master row");
                }
            }
            int rows = count(in.readInt());
            for (int i = 0; i < rows; i++) {
                Key key = new Key(in.readInt(), in.readInt(), in.readLong(),
                        in.readUTF(), in.readUTF(), in.readUTF(), in.readUTF());
                int syncable = in.readInt();
                int choice = in.readUnsignedByte();
                if (choice > 2) throw new IOException("Invalid automatic sync choice");
                Settings value = new Settings(syncable, choice == 2 ? null : choice == 1, key);
                if (syncable < -1 || state.settings.put(key, value) != null) {
                    throw new IOException("Invalid sync authority row");
                }
            }
            if (in.read() != -1) throw new IOException("Trailing sync settings bytes");
        } catch (IllegalArgumentException error) {
            throw new IOException("Invalid sync settings identity", error);
        }
        return state;
    }

    public static final class CommitUncertainException extends IOException {
        private static final long serialVersionUID = 1L;
        private CommitUncertainException(IOException cause) { super("Sync replacement attempted; durability unverified", cause); }
    }
    private void persist(State state, Runnable commitGuard) throws IOException {
        count(state.settings.size());
        count(state.masters.size());
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        try (DataOutputStream out = new DataOutputStream(body)) {
            out.writeInt(MAGIC);
            out.writeInt(state.masters.size());
            for (Map.Entry<Integer, Boolean> e : state.masters.entrySet()) {
                out.writeInt(e.getKey());
                out.writeBoolean(e.getValue());
            }
            out.writeInt(state.settings.size());
            for (Map.Entry<Key, Settings> e : state.settings.entrySet()) {
                Key key = e.getKey();
                out.writeInt(key.user); out.writeInt(key.ownerUid); out.writeLong(key.generation);
                out.writeUTF(key.ownerPackage); out.writeUTF(key.accountName);
                out.writeUTF(key.accountType); out.writeUTF(key.authority);
                out.writeInt(e.getValue().syncable);
                Boolean choice = e.getValue().automaticChoice;
                out.writeByte(choice == null ? 2 : choice ? 1 : 0);
            }
        }
        byte[] bytes = body.toByteArray();
        if (bytes.length + 32 > MAX_BYTES) throw new IOException("Sync settings capacity reached");
        Path temporary = Files.createTempFile(directory, ".sync-settings-", ".tmp",
                PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
        boolean replacementAttempted = false;
        try {
            try (FileChannel channel = FileChannel.open(temporary, StandardOpenOption.WRITE,
                    LinkOption.NOFOLLOW_LINKS)) {
                ByteBuffer buffer = ByteBuffer.wrap(bytes);
                while (buffer.hasRemaining()) channel.write(buffer);
                buffer = ByteBuffer.wrap(digest(bytes));
                while (buffer.hasRemaining()) channel.write(buffer);
                channel.force(true);
            }
            commitGuard.run(); // Last blocking preparation is over; authorization must still hold here.
            replacementAttempted = true;
            Files.move(temporary, data, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            try (FileChannel parent = FileChannel.open(directory, StandardOpenOption.READ)) {
                parent.force(true);
            }
        } catch (IOException failure) {
            if (replacementAttempted) throw new CommitUncertainException(failure);
            throw failure;
        } finally { Files.deleteIfExists(temporary); }
    }

    private static boolean readBoolean(DataInputStream in) throws IOException {
        int value = in.readUnsignedByte();
        if (value > 1) throw new IOException("Invalid sync boolean");
        return value == 1;
    }
    private static int count(int count) throws IOException {
        if (count < 0 || count > MAX_ROWS) throw new IOException("Sync row count exceeds bound");
        return count;
    }
    private static byte[] digest(byte[] body) {
        try { return MessageDigest.getInstance("SHA-256").digest(body); }
        catch (NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
    }
    private static String text(String value) {
        if (value == null || value.isEmpty() || value.length() > 4096) {
            throw new IllegalArgumentException("Incomplete sync key");
        }
        return value;
    }
}
