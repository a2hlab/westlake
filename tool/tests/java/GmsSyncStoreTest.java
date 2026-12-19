import adapter.contentprovider.SyncSettingsStore;
import adapter.contentprovider.SyncSettingsStore.Key;
import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/** Real host files/locks/processes, synthetic accounts, no Android or Google execution. */
public final class GmsSyncStoreTest {
    private static int checks;
    private static void check(boolean condition, String message) {
        checks++;
        if (!condition) throw new AssertionError(message);
    }
    @FunctionalInterface private interface Checked { void run() throws Exception; }
    private static void throwsType(Class<? extends Throwable> type, Checked action, String message) throws Exception {
        checks++;
        try { action.run(); }
        catch (Throwable error) {
            if (type.isInstance(error)) return;
            throw new AssertionError(message + ": wrong exception", error);
        }
        throw new AssertionError(message + ": accepted");
    }
    private static Key key(String account, String authority, int uid, long generation) {
        return new Key(0, uid, generation, "synthetic.app", account, "synthetic.type", authority);
    }
    private static final class Guard implements SyncSettingsStore.Access {
        final AtomicBoolean allowed = new AtomicBoolean(true);
        final AtomicInteger calls = new AtomicInteger();
        @Override public void check(Key key, boolean write) {
            calls.incrementAndGet();
            if (!allowed.get() || key.ownerUid != 12345 || key.user != 0 || key.generation != 1) {
                throw new SecurityException("Synthetic caller denied");
            }
        }
        @Override public void checkMaster(int user, boolean write) {
            if (!allowed.get() || (user != 0 && user != 10)) {
                throw new SecurityException("Synthetic user denied");
            }
        }
    }
    private static SyncSettingsStore store(Path dir, Guard guard) throws IOException {
        return new SyncSettingsStore(dir, guard, true);
    }
    private static void child(String[] args) throws Exception {
        Path directory = Paths.get(args[1]);
        Guard guard = new Guard();
        SyncSettingsStore s = store(directory, guard);
        if (args[0].equals("read-child")) {
            check(s.get(key("first", "mail", 12345, 1)).automatic, "persistent process read");
            check(s.get(key("first", "mail", 12345, 1)).syncable == 2, "persistent syncable read");
        } else {
            for (int i = 0; i < 8; i++) {
                Key k = key("process-" + args[2] + "-" + i, "mail", 12345, 1);
                s.setSyncable(k, 1);
                s.setAutomatic(k, true);
            }
        }
    }
    private static Process spawn(Path out, String mode, Path directory, String id) throws Exception {
        List<String> command = Arrays.asList(System.getProperty("java.home") + "/bin/java", "-cp",
                System.getProperty("java.class.path"), "GmsSyncStoreTest", mode, directory.toString(), id);
        Files.write(out.resolve(mode + "-" + id + ".argv.txt"), command);
        return new ProcessBuilder(command).redirectOutput(out.resolve(mode + "-" + id + ".stdout").toFile())
                .redirectError(out.resolve(mode + "-" + id + ".stderr").toFile()).start();
    }
    private static boolean staged(Path directory) {
        try(java.util.stream.Stream<Path> paths=Files.list(directory)) {
            return paths.anyMatch(p->p.getFileName().toString().endsWith(".tmp"));
        } catch(IOException failure) {throw new java.io.UncheckedIOException(failure);}
    }
    private static void commitBoundaries(Path root) throws Exception {
        Guard base=new Guard();Key k=key("commit-test","mail",12345,1);
        Path dir=Files.createDirectory(root.resolve("final-guard"));
        SyncSettingsStore initial=store(dir,base);initial.setAutomatic(k,false);
        SyncSettingsStore denied=new SyncSettingsStore(dir,new SyncSettingsStore.Access(){
            public void check(Key key,boolean write){base.check(key,write);if(write&&staged(dir))throw new SecurityException("revoked after staging");}
            public void checkMaster(int user,boolean write){base.checkMaster(user,write);if(write&&staged(dir))throw new SecurityException("revoked after staging");}
        },true);
        throwsType(SecurityException.class,()->denied.setAutomatic(k,true),"authority lost after staging must prevent replacement");
        check(!initial.get(k).automatic,"late-revoked authority left prior bytes");
        throwsType(SecurityException.class,()->denied.setMaster(0,false),"master authority lost after staging");
        check(initial.master(0),"late-revoked master left prior bytes");
        check(!staged(dir),"rejected staged file actually removed");
        Path durable=Files.createDirectory(root.resolve("durability-unknown"));
        SyncSettingsStore before=store(durable,base);before.setAutomatic(k,false);
        AtomicBoolean armed=new AtomicBoolean(true);
        SyncSettingsStore fault=new SyncSettingsStore(durable,new SyncSettingsStore.Access(){
            public void check(Key key,boolean write){
                base.check(key,write);
                if(write&&staged(durable)&&armed.compareAndSet(true,false)) {
                    try {Files.setPosixFilePermissions(durable,java.nio.file.attribute.PosixFilePermissions.fromString("-wx------"));}
                    catch(IOException failure){throw new java.io.UncheckedIOException(failure);}
                }
            }
            public void checkMaster(int user,boolean write){base.checkMaster(user,write);}
        },true);
        try {
            // Unprivileged host: rename needs WX, but opening the parent for directory fsync needs R.
            throwsType(SyncSettingsStore.CommitUncertainException.class,()->fault.setAutomatic(k,true),
                    "replacement followed by directory-open failure is UNKNOWN");
        } finally {Files.setPosixFilePermissions(durable,java.nio.file.attribute.PosixFilePermissions.fromString("rwx------"));}
        check(before.get(k).automatic,"UNKNOWN does not falsely promise original bytes survived replacement");
        check(!staged(durable),"uncertain replacement has no invented leftover temporary file");
    }
    public static void main(String[] args) throws Exception {
        if (args.length > 1 && args[0].endsWith("-child")) { child(args); return; }
        Path root = Paths.get(args[0]);
        Files.createDirectory(root);
        commitBoundaries(root);
        Path dir = Files.createDirectory(root.resolve("approved"));
        Guard guard = new Guard();
        SyncSettingsStore s = store(dir, guard);
        Key first = key("first", "mail", 12345, 1);
        check(s.get(first).syncable == -1, "unknown syncable default");
        check(!s.get(first).automatic, "automatic off default");
        check(s.master(0), "resource-provided default master");
        check(!new SyncSettingsStore(dir, guard, false).master(0), "default is supplied by configuration");
        Key google = new Key(0, 12345, 1, "synthetic.app", "synthetic-google", "com.google", "mail");
        check(s.get(google).automatic && !s.get(google).automaticExplicit, "Google inherits automatic on");
        s.setSyncable(google, -1);
        check(s.get(google).automatic && !s.get(google).automaticExplicit, "syncable write keeps inherited choice");
        s.setAutomatic(google, false);
        s.setSyncable(google, 1);
        check(!store(dir, guard).get(google).automatic && store(dir, guard).get(google).automaticExplicit,
                "explicit Google off persists through reopen and syncable update");
        s.remove(google);
        check(s.get(google).automatic && !s.get(google).automaticExplicit, "removed account endpoint drops explicit choice");
        s.setSyncable(first, 1);
        s.setAutomatic(first, true);
        check(s.get(first).automatic && s.get(first).syncable == 1, "both fields survive separate writes");
        s.setSyncable(first, 2);
        check(s.get(first).automatic && s.get(first).syncable == 2, "auto preserved by syncable write");
        check(store(dir, guard).get(first).automatic, "instance reopen persisted");
        Process reader = spawn(root, "read-child", dir, "read");
        check(reader.waitFor(5, TimeUnit.SECONDS) && reader.exitValue() == 0, "actual process reopen");
        s.setMaster(10, false);
        check(!s.master(10) && s.master(0), "master is per user");
        s.setMaster(0, false);
        check(!store(dir, guard).master(0), "master persisted");
        Key unknown = key("unknown", "mail", 12345, 1);
        s.setSyncable(unknown, -99);
        check(s.get(unknown).syncable == -1, "negative syncable normalization");
        s.setAutomatic(key("first", "other", 12345, 1), false);
        check(s.get(first).automatic, "authority isolation");
        check(!s.get(key("other-account", "mail", 12345, 1)).automatic, "account isolation");
        throwsType(SecurityException.class, () -> s.get(key("first", "mail", 99999, 1)), "foreign UID");
        throwsType(SecurityException.class, () -> s.setAutomatic(key("first", "mail", 12345, 2), true),
                "stale installation generation");
        throwsType(IllegalArgumentException.class, () -> s.master(-1), "negative user");
        guard.allowed.set(false);
        throwsType(SecurityException.class, () -> s.get(first), "read denied");
        throwsType(SecurityException.class, () -> s.setMaster(0, true), "master write denied");
        guard.allowed.set(true);
        ExecutorService workers = Executors.newFixedThreadPool(8);
        try {
            List<Future<?>> jobs = new ArrayList<>();
            for (int i = 0; i < 8; i++) {
                final int id = i;
                jobs.add(workers.submit(() -> {
                    try {
                        SyncSettingsStore other = store(dir, new Guard());
                        for (int n = 0; n < 4; n++) {
                            Key k = key("thread-" + id + "-" + n, "mail", 12345, 1);
                            other.setSyncable(k, 1);
                            other.setAutomatic(k, true);
                        }
                    } catch (IOException error) { throw new AssertionError("concurrent persistence", error); }
                }));
            }
            for (Future<?> job : jobs) job.get(10, TimeUnit.SECONDS);
            for (int i = 0; i < 8; i++) {
                for (int n = 0; n < 4; n++) {
                    Key k = key("thread-" + i + "-" + n, "mail", 12345, 1);
                    check(s.get(k).automatic && s.get(k).syncable == 1, "thread update retained");
                }
            }
            List<Process> processes = new ArrayList<>();
            for (int i = 0; i < 3; i++) processes.add(spawn(root, "write-child", dir, String.valueOf(i)));
            for (Process process : processes) {
                check(process.waitFor(10, TimeUnit.SECONDS) && process.exitValue() == 0, "writer process exit");
            }
            for (int i = 0; i < 3; i++) {
                for (int n = 0; n < 8; n++) {
                    Key k = key("process-" + i + "-" + n, "mail", 12345, 1);
                    check(s.get(k).automatic && s.get(k).syncable == 1, "process update retained");
                }
            }
            // Another process/instance's lock must be obeyed; authorization can expire while queued.
            guard.calls.set(0);
            try (FileChannel channel = FileChannel.open(dir.resolve("sync-settings.lock"), StandardOpenOption.WRITE);
                    FileLock held = channel.lock()) {
                Future<?> pending = workers.submit(() -> {
                    try { s.setAutomatic(first, false); }
                    catch (IOException error) { throw new AssertionError(error); }
                });
                long until = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
                while (guard.calls.get() == 0 && System.nanoTime() < until) Thread.sleep(2);
                check(guard.calls.get() > 0, "setter entered before revocation");
                throwsType(TimeoutException.class, () -> pending.get(150, TimeUnit.MILLISECONDS), "held lock blocks writer");
                guard.allowed.set(false);
                held.release();
                try { pending.get(3, TimeUnit.SECONDS); throw new AssertionError("revoked queued setter succeeded"); }
                catch (ExecutionException error) {
                    check(error.getCause() instanceof SecurityException, "revocation after lock acquisition");
                }
                guard.allowed.set(true);
            }
            check(s.get(first).automatic, "revoked setter did not commit");
        } finally { workers.shutdownNow(); check(workers.awaitTermination(5, TimeUnit.SECONDS), "workers stopped"); }
        s.remove(first);
        check(!s.get(first).automatic && s.get(first).syncable == -1, "remove account endpoint");
        Path data = dir.resolve("sync-settings.bin");
        byte[] saved = Files.readAllBytes(data);
        byte[] corrupted = saved.clone();
        corrupted[corrupted.length - 1] ^= 1;
        Files.write(data, corrupted);
        throwsType(IOException.class, () -> store(dir, guard).get(unknown), "corrupt snapshot rejected");
        check(Arrays.equals(Files.readAllBytes(data), corrupted), "failed read did not repair unknown state");
        Files.write(data, saved);
        Path outside = root.resolve("untouched");
        Files.write(outside, new byte[] {1,2,3});
        Files.delete(data);
        Files.createSymbolicLink(data, outside);
        throwsType(IOException.class, () -> s.setAutomatic(unknown, true), "symlink state rejected");
        check(Arrays.equals(Files.readAllBytes(outside), new byte[] {1,2,3}), "outside file untouched");
        Path alias = root.resolve("directory-alias");
        Files.createSymbolicLink(alias, dir);
        throwsType(IOException.class, () -> store(alias, guard), "symlink approved directory rejected");
        System.out.println("GMS_SYNC_STORE_PASS checks=" + checks);
    }
}
