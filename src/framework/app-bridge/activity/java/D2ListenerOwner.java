package adapter.activity;

import adapter.packagemanager.PackageManagerAdapter;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import java.io.IOException;
import java.util.HashSet;

/** Strict collision admission, separate from the legacy handshake's UID fallback. */
final class D2ListenerOwner {
    static void require(D2UnixSocket socket, String bundle, String process, int uid, int pid)
            throws IOException {
        D2ServiceRouter.Peer peer = socket.peer();
        if (peer.uid != uid || peer.pid <= 0 || peer.pid == pid) {
            throw new IOException("D2 listener collision has an untrusted kernel peer");
        }
        D2Installation installed = PackageManagerAdapter.d2Installation(uid, bundle);
        if (installed == null || installed.uid() != uid || !bundle.equals(installed.bundle())
                || installed.token() == 0 || installed.uidMembers() == null
                || installed.uidMembers().isEmpty() || !installed.uidMembers().contains(bundle)
                || new HashSet<>(installed.uidMembers()).size() != installed.uidMembers().size()) {
            throw new IOException("D2 listener collision owner unavailable");
        }
        // GetBundlesForUid is an index lookup, not a complete UID-member catalogue.
        // Even one indexed bundle cannot justify bypassing process ownership proof.
        if (!D2PeerIdentity.matchesProcess(peer, installed, process)) {
            throw new IOException("D2 collision process unverified");
        }
        if (!installed.equals(PackageManagerAdapter.d2Installation(uid, bundle))) {
            throw new IOException("D2 listener collision installation changed");
        }
    }

    private D2ListenerOwner() {}
}
