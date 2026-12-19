/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;

import adapter.activity.D2ServiceRouter;
import java.io.IOException;
import java.util.Objects;

/** T149-only cold start. Does not extend or modify the frozen M4-01 transport. */
public interface ManifestProcessLauncher {
    LaunchOutcome ensureProcessStarted(LaunchRequest request) throws IOException;

    enum State { ALREADY_RUNNING, COLD_STARTED_READY, TIMED_OUT, LAUNCH_FAILED, REJECTED }

    /** Cannot be constructed, deserialized, or issued by a dynamic-router/IPC caller. */
    final class CapabilityToken {
        private static final Object SEAL = new Object();
        private final Object seal = SEAL;
        private CapabilityToken() {}
        static CapabilityToken issueForExecutor() {
            requireExecutor(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass());
            return new CapabilityToken();
        }
        private static void requireExecutor(Class<?> caller) {
            if (caller.getClassLoader() != ManifestProcessLauncher.class.getClassLoader()
                    || !caller.getName().equals("adapter.broadcast.T149ManifestBroadcastExecutor")) {
                throw new SecurityException("Only the framework T149 executor may issue cold-start authority");
            }
        }
    }

    /** Local trusted-catalogue snapshot; no request field is accepted from a received D2 frame. */
    final class LaunchRequest {
        public static final String CHECKIN_COMPLETE = "com.google.android.checkin.CHECKIN_COMPLETE";
        public static final String GSERVICES_CHANGED = "com.google.gservices.intent.action.GSERVICES_CHANGED";
        public static final long MAX_LAUNCH_MILLIS = 30_000;
        public final int userId;
        public final D2ServiceRouter.App targetApp;
        public final long installGeneration;
        public final String targetProcessName;
        public final String receiverComponent;
        public final String allowlistedAction;
        /** Absolute elapsed-realtime milliseconds, from the same monotonic clock as issuedAtMs. */
        public final long deadlineMs;
        public final long issuedAtMs;
        private final CapabilityToken capability;
        private LaunchRequest(CapabilityToken capability, int userId, D2ServiceRouter.App targetApp,
                long installGeneration, String process, String receiver, String action,
                boolean d2Enabled, boolean manifestEnabled, long issuedAtMs, long deadlineMs) {
            if (capability == null || capability.seal != CapabilityToken.SEAL) throw new SecurityException("Missing T149 capability");
            this.targetApp=Objects.requireNonNull(targetApp);
            if (!d2Enabled || !manifestEnabled || !allowlisted(action)) throw new SecurityException("T149 gate/action rejected");
            if (userId<0 || installGeneration<=0 || process==null || process.isEmpty()
                    || receiver==null || !receiver.startsWith(targetApp.packageName+"/")
                    || receiver.length()==targetApp.packageName.length()+1
                    || issuedAtMs<0 || deadlineMs<=issuedAtMs || deadlineMs-issuedAtMs>MAX_LAUNCH_MILLIS) {
                throw new IllegalArgumentException("Incomplete or unbounded T149 launch");
            }
            this.capability=capability;this.userId=userId;this.installGeneration=installGeneration;
            this.targetProcessName=process;this.receiverComponent=receiver;this.allowlistedAction=action;
            this.issuedAtMs=issuedAtMs;this.deadlineMs=deadlineMs;
        }
        /** Package-private AND exact framework caller check; dynamic router belongs in .dynamic. */
        static LaunchRequest issue(CapabilityToken capability, int userId, D2ServiceRouter.App app,
                long generation, String process, String receiver, String action,
                boolean d2Enabled, boolean manifestEnabled, long nowMs, long deadlineMs) {
            CapabilityToken.requireExecutor(StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).getCallerClass());
            return new LaunchRequest(capability,userId,app,generation,process,receiver,action,
                    d2Enabled,manifestEnabled,nowMs,deadlineMs);
        }
        public static boolean allowlisted(String action) {
            return CHECKIN_COMPLETE.equals(action)||GSERVICES_CHANGED.equals(action);
        }
        /** Invoke before triggering OH start and again after authenticated D2 readiness. */
        public void requireCurrent(int actualUser, D2ServiceRouter.App actualApp, long actualGeneration,
                String actualProcess, String actualReceiver, boolean enabledNow,
                boolean d2EnabledNow, boolean manifestEnabledNow, long nowMs) {
            if (capability==null || capability.seal!=CapabilityToken.SEAL || !d2EnabledNow || !manifestEnabledNow
                    || !enabledNow || !allowlisted(allowlistedAction) || actualUser!=userId || actualApp==null
                    || actualApp.uid!=targetApp.uid || !actualApp.packageName.equals(targetApp.packageName)
                    || actualGeneration!=installGeneration || !targetProcessName.equals(actualProcess)
                    || !receiverComponent.equals(actualReceiver) || nowMs<issuedAtMs || nowMs>=deadlineMs) {
                throw new SecurityException("T149 launch authorization expired or changed");
            }
        }
    }

    final class LaunchOutcome {
        public final State state;
        /** Present ONLY for readiness; must originate in the registered D2 binding's SO_PEERCRED. */
        public final D2ServiceRouter.Peer peer;
        public final String detail;
        private LaunchOutcome(State state,D2ServiceRouter.Peer peer,String detail) {
            this.state=Objects.requireNonNull(state);this.peer=peer;this.detail=detail;
        }
        public static LaunchOutcome ready(State state,LaunchRequest request,D2ServiceRouter.Peer peer) {
            if(state!=State.ALREADY_RUNNING && state!=State.COLD_STARTED_READY)throw new IllegalArgumentException("Not readiness");
            Objects.requireNonNull(request);Objects.requireNonNull(peer);
            if(peer.uid!=request.targetApp.uid)throw new SecurityException("D2 readiness owner mismatch");
            return new LaunchOutcome(state,peer,null);
        }
        public static LaunchOutcome failed(State state,String reason) {
            if(state==State.ALREADY_RUNNING || state==State.COLD_STARTED_READY)throw new IllegalArgumentException("Readiness requires peer");
            if(reason==null||reason.isEmpty())throw new IllegalArgumentException("Missing failure reason");
            return new LaunchOutcome(state,null,reason);
        }
    }
}
