# Synthetic Android account fixtures

Use AOSP17 SDK prebuilts and JDK21 on Linux x86-64 and Gradle 8.14.3. From this directory run:

```sh
export AOSP_ROOT=/path/to/aosp.17.0.0.r1
export JAVA_HOME="$AOSP_ROOT/prebuilts/jdk/jdk21/linux-x86"
gradle --offline --no-daemon fixtureApks
```

The three APKs appear under `build/apk`. Each package has a separate signer and uses its normal app UID. The task-local keystores are under `build/keys` for repeat builds of the same fixture installation. The command validates alignment, signatures and the absence of INTERNET permission.

For a separately authorized device test, use all three fixtures on one Android user. Open Client A and select **Open synthetic login**. After accepting in the authenticator window, verify the original Client A Activity is in the foreground and reports `LOGIN_RETURNED_TO_A`. Request A's synthetic token and verify `A_TOKEN_OK`. Then open Client B and request the same account/type pair. With A previously confirmed working, treat `B_TOKEN_DENIED`, `B_TOKEN_EMPTY` or `B_TOKEN_AUTH_ERROR` as a denial only when the corresponding broker trace confirms the request reached the intended denial path. `B_UNEXPECTED_TOKEN` is a failure. Transport errors are inconclusive. The fixtures log status only under `NHAccountFixture`.

Client B intentionally receives no grant, and the synthetic authenticator has its own caller check. The Android fixture therefore needs D2-side evidence for attributing denial specifically to the broker. The JVM tests exercise broker grant and cache isolation directly. For reconnect, close the authenticator process during an in-flight request and observe a new binding attempt before allowing the request to complete. After restarting the system, request a token in A again without creating the account again, then repeat the negative request in B.
