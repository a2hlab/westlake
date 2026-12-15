package adapter.activity;

import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import java.io.IOException;

interface GmsHeadlessLauncher {
    enum LaunchResult { STARTED, ALREADY_RUNNING, UNAVAILABLE, REJECTED }

    LaunchResult launch(D2Installation expected, String process, long deadline) throws IOException;

    // Phase A has no registered headless launcher. There is no interactive launch fallback.
    GmsHeadlessLauncher UNAVAILABLE = (expected, process, deadline) -> LaunchResult.UNAVAILABLE;
}
