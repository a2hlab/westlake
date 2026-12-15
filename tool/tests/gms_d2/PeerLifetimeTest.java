package adapter.activity;

import java.io.IOException;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;

/** The PID proof refers to the original kernel peer even after its process exits. */
final class PeerLifetimeTest {
    public static void main(String[] args) throws Exception {
        HostNative.uid();
        if (args.length == 2) {
            try (D2UnixSocket peer = D2UnixSocket.connect(args[0])) {
                System.in.read();
            }
            return;
        }
        try (D2UnixSocket listener = D2UnixSocket.listen(args[0])) {
            Process child = new ProcessBuilder(Path.of(System.getProperty("java.home"), "bin", "java")
                    .toString(), "-cp", System.getProperty("java.class.path"),
                    "-Dd2.toy.native=" + System.getProperty("d2.toy.native"),
                    PeerLifetimeTest.class.getName(), args[0], "child").inheritIO()
                    .redirectInput(ProcessBuilder.Redirect.PIPE).start();
            try (D2UnixSocket accepted = listener.accept()) {
                if (accepted.peer().pid != child.pid() || !accepted.peerProcessAlive()) {
                    throw new AssertionError("socket peer was not the live child");
                }
                int pidFd = accepted.openPeerPidFd();
                try {
                    if (!D2UnixSocket.pidFdMatchesLiveProcess(pidFd, (int) child.pid())) {
                        throw new AssertionError("delegated pidfd did not match its live peer");
                    }
                    child.getOutputStream().close();
                    if (!child.waitFor(5, TimeUnit.SECONDS) || child.exitValue() != 0) {
                        throw new IOException("peer child did not exit normally");
                    }
                    if (accepted.peerProcessAlive()
                            || D2UnixSocket.pidFdMatchesLiveProcess(pidFd, (int) child.pid())) {
                        throw new AssertionError("socket or delegated pidfd authenticated its exited peer");
                    }
                } finally {
                    D2UnixSocket.closeDescriptor(pidFd);
                }
            } finally {
                if (child.isAlive()) child.destroyForcibly().waitFor();
            }
        }
        System.out.println("PEER-PIDFD PASS");
    }
}
