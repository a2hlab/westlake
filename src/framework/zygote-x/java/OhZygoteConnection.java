/*
 * Copyright (C) 2024 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

package com.android.internal.os;

import android.net.Credentials;
import android.net.LocalSocket;
import android.system.ErrnoException;
import android.system.Os;
import android.util.Log;

import java.io.FileDescriptor;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * A {@link ZygoteConnection} that speaks OpenHarmony's appspawn binary TLV protocol
 * instead of AOSP's text protocol.
 *
 * <p>On this platform the spawn requests come from OH's AMS through
 * {@code libappspawn_client}, which only knows the appspawn wire format.  The AOSP
 * text parser ({@link ZygoteArguments} / {@link ZygoteCommandBuffer}) is left in the
 * tree untouched and simply unused: keeping the diff to a subclass plus a one-line
 * factory override is what makes the rest of the zygote — the poll loop, the child
 * escape path, connection cleanup — pure upstream code.
 *
 * <p><b>Wire format</b> (all structures {@code #pragma pack(4)}, little endian on
 * this target).  Sizes were measured on 2026-08-06 by compiling OH's own struct
 * definitions ({@code appspawn_msg.h:139-152}, {@code appspawn.h:73-77}) and taking
 * {@code sizeof}; earlier prose describing a "280-byte header" and a "304-byte
 * response" was wrong, and parsing by those numbers lands 4 bytes inside OH's
 * alignment padding.
 * <ul>
 *   <li>Request: 276-byte header ({@code magic, msgType, msgLen, msgId, tlvCount},
 *       then {@code char processName[256]}) followed by {@code tlvCount} TLVs.</li>
 *   <li>Each TLV starts with a 4-byte header ({@code uint16 tlvLen, uint16 tlvType})
 *       and <b>{@code tlvLen} counts that header</b> — advance by {@code tlvLen},
 *       payload length is {@code tlvLen - 4}.  Treating it as payload-only is a
 *       known trap: it over-advances and the second TLV then reads zeros out of the
 *       padding ({@code framework/appspawn-x/src/spawn_server.cpp:491-501}).</li>
 *   <li>Response: 300 bytes — the same 276-byte header echoed back (notably
 *       {@code msgId}, which the client uses to correlate) plus
 *       {@code AppSpawnResult{int result; pid_t pid; uint64 checkPointId}} and a
 *       trailing {@code uint64 checkPointId}.  The client checks
 *       {@code rLen >= sizeof(AppSpawnResponseMsg)} ({@code appspawn_client.c:193}).</li>
 * </ul>
 *
 * <p><b>Why the plumbing looks the way it does.</b> Every instance field of
 * {@link ZygoteConnection} is {@code private}, so this subclass cannot touch the
 * socket, the output stream or the EOF flag directly.  Three package-private or
 * protected members carry all of it: {@link #getFileDescriptor()} to read (via
 * {@link Os#read}), {@link #getSocketOutputStream()} to reply, and an override of
 * {@link #isClosedByPeer()} backed by our own flag.  {@code handleChildProc} is
 * {@code private} as well, so the child path is re-created here against the same
 * public entry point it uses ({@link ZygoteInit#zygoteInit}).
 *
 * <p>Design: {@code doc/design/infra/zygote_x_design_v2.html} section 4 (G2).
 */
class OhZygoteConnection extends ZygoteConnection {
    private static final String TAG = "OhZygote";

    /** Diagnostics switch (engineering rule 2): log the target SDK handed to zygoteInit. */
    static boolean DIAG_TARGET_SDK = true;

    /**
     * The app's manifest targetSdkVersion, read the way bindApplication reads it:
     * adapter.packagemanager.AndroidPackageResolver (the real AOSP PackageParser
     * over the bundle's base.apk; the parse is cached for bindApplication).
     * Reflection keeps framework classes free of adapter compile-time deps.
     * 0 ("unset", the previous value) when it cannot be resolved -- logged as an
     * error, never guessed.
     */
    private static int resolveTargetSdk(String bundleName) {
        if (bundleName == null || bundleName.isEmpty()) {
            Log.e(TAG, "child: no bundle name -> targetSdk stays 0");
            return 0;
        }
        try {
            Object ai = Class.forName("adapter.packagemanager.AndroidPackageResolver")
                    .getMethod("getApplicationInfo", String.class, int.class)
                    .invoke(null, bundleName, 0);
            if (ai instanceof android.content.pm.ApplicationInfo) {
                int t = ((android.content.pm.ApplicationInfo) ai).targetSdkVersion;
                if (t > 0) return t;
                Log.e(TAG, "child: " + bundleName + " ApplicationInfo.targetSdkVersion=" + t
                        + " -> targetSdk stays 0");
                return 0;
            }
            Log.e(TAG, "child: " + bundleName + " has no parsable APK -> targetSdk stays 0");
        } catch (Throwable t) {
            Log.e(TAG, "child: resolving targetSdk of " + bundleName + " failed -> stays 0", t);
        }
        return 0;
    }

    /**
     * Compat changes disabled for this target SDK, as AMS computes them
     * (PlatformCompat.getDisabledChanges): every preloaded rule
     * (ZygoteInit.preloadCompatConfig -> CompatibilityRules.loadSystemRules) that
     * is not enabled at {@code targetSdk}.  Sorted, as RuntimeInit expects.  OH has
     * no per-app override store, so nothing is layered on top.  Empty for an
     * unknown target SDK (the previous behaviour).
     */
    private static long[] disabledCompatChangesFor(int targetSdk) {
        if (targetSdk <= 0) return new long[0];
        try {
            android.util.LongSparseArray<?> rules =
                    com.android.internal.compat.CompatibilityRules.getRules();
            if (rules == null) return new long[0];
            long[] out = new long[rules.size()];
            int n = 0;
            for (int i = 0; i < rules.size(); i++) {
                long id = rules.keyAt(i);
                if (!com.android.internal.compat.CompatibilityRules.isChangeEnabled(id, targetSdk)) {
                    out[n++] = id;
                }
            }
            long[] disabled = java.util.Arrays.copyOf(out, n);
            java.util.Arrays.sort(disabled);
            return disabled;
        } catch (Throwable t) {
            Log.e(TAG, "child: computing disabled compat changes failed -> none", t);
            return new long[0];
        }
    }

    /** {@code AppSpawnMsg.magic} — {@code appspawn_msg.h}. */
    private static final int OH_MSG_MAGIC = 0xEF201234;

    private static final int OH_HEADER_LEN = 276;
    private static final int OH_RESPONSE_LEN = 300;
    private static final int OH_TLV_HEADER_LEN = 4;
    private static final int OH_PROC_NAME_LEN = 256;
    private static final int OH_MAX_GIDS = 64;

    /** {@code AppSpawnMsgType}: only MSG_APP_SPAWN forks; the rest get a minimal reply. */
    private static final int MSG_APP_SPAWN = 0;

    /** TLV types, {@code appspawn_msg.h:61-70}. */
    private static final int TLV_BUNDLE_INFO = 0;
    private static final int TLV_MSG_FLAGS = 1;
    private static final int TLV_DAC_INFO = 2;
    private static final int TLV_DOMAIN_INFO = 3;
    private static final int TLV_ACCESS_TOKEN_INFO = 5;

    /**
     * {@code StartFlags} bit 3 = DEBUGGABLE ({@code appspawn_msg.h:167-173}); it is the
     * only flag on the hot path, matching what the direction-1 spawner consumed.
     */
    private static final int OH_START_FLAG_DEBUGGABLE = 1 << 3;

    /** Largest request we will buffer; OH messages are ~1 KB in practice. */
    private static final int OH_MAX_MSG_LEN = 64 * 1024;

    /**
     * OH's AMS client is one-connection-per-request: it closes right after reading the
     * response ({@code spawn_server.cpp:222-284}).  The base class tracks EOF in a
     * private field we cannot set, so we keep our own and override the accessor —
     * {@code runSelectLoop} then reaps the connection through its normal path
     * ({@code ZygoteServer.java:542-546}).
     */
    private boolean mOhClosedByPeer;

    OhZygoteConnection(LocalSocket socket, String abiList) throws IOException {
        super(socket, abiList);
    }

    @Override
    boolean isClosedByPeer() {
        return mOhClosedByPeer;
    }

    /**
     * Callers OH's own appspawn accepts on its spawn socket, copied from
     * {@code base/startup/appspawn/standard/appspawn_service.c} OnConnectionUserCheck:
     * root 0, app_fwk_update 3350, foundation 5523 (OH's AMS, the normal caller),
     * storage_manager 1090.  This zygote takes appspawn's place for Android apps, so it
     * trusts exactly the same callers instead of AOSP's system_server-only rule.
     * Not mirrored: appspawn also admits shell (2000) while developer mode is on; that
     * needs the OH developer-mode parameter read from inside zygote, which is not
     * established here, and no spawn path connects as shell (zygote_x_design_v2.html
     * section 4 records the gap).
     */
    private static final int[] OH_SPAWN_CALLER_UIDS = {0, 3350, 5523, 1090};

    /**
     * Replaces the upstream SYSTEM_UID-only check (ZygoteConnection.isTrustedPeer).
     * Runs inside the super constructor, before this class's instance fields exist, so it
     * touches only static state.
     */
    @Override
    boolean isTrustedPeer(Credentials peer) {
        final int uid = peer.getUid();
        for (int allowed : OH_SPAWN_CALLER_UIDS) {
            if (uid == allowed) {
                return true;
            }
        }
        Log.w(TAG, "refusing zygote connection from uid=" + uid + " pid=" + peer.getPid()
                + " (not an OH appspawn caller)");
        return false;
    }

    @Override
    Runnable processCommand(ZygoteServer zygoteServer, boolean multipleOK) {
        // One request per connection: whatever happens below, this connection is done.
        mOhClosedByPeer = true;

        final byte[] request;
        try {
            request = readRequest();
        } catch (IOException e) {
            Log.e(TAG, "failed to read spawn request", e);
            return null;
        }
        if (request == null) {
            // Peer closed without sending anything — normal shutdown of a probe connection.
            return null;
        }

        final ByteBuffer buf = ByteBuffer.wrap(request).order(ByteOrder.LITTLE_ENDIAN);
        final int msgType = buf.getInt(4);
        final int msgId = buf.getInt(12);

        if (msgType != MSG_APP_SPAWN) {
            // MSG_GET_RENDER_TERMINATION_STATUS / MSG_SPAWN_NATIVE_PROCESS / MSG_DUMP:
            // not implemented, but the client must not be left waiting for a reply.
            Log.w(TAG, "unsupported msgType=" + msgType + ", replying failure");
            writeResponse(request, msgId, -1, 0);
            return null;
        }

        final SpawnRequest req = new SpawnRequest();
        try {
            parseTlvs(buf, req);
        } catch (IllegalArgumentException e) {
            Log.e(TAG, "malformed spawn request", e);
            writeResponse(request, msgId, -1, 0);
            return null;
        }

        if (!req.hasDac) {
            // Without DAC_INFO the child would run as root.  The direction-1 spawner only
            // warned here; refusing outright is the stricter contract chosen in the design.
            Log.e(TAG, "spawn request without DAC_INFO for " + req.processName + " — refused");
            writeResponse(request, msgId, -1, 0);
            return null;
        }

        int runtimeFlags = 0;
        if ((req.startFlags & OH_START_FLAG_DEBUGGABLE) != 0) {
            runtimeFlags |= Zygote.DEBUG_ENABLE_JDWP;
        }

        // The name the child should carry.  bundleName is what OH's AMS identifies the
        // process by; processName from the header is the fallback for requests that
        // carry no BUNDLE_INFO.
        final String niceName = (req.bundleName != null && !req.bundleName.isEmpty())
                ? req.bundleName : req.processName;

        // Close both zygote sockets in the child, exactly as the upstream path does
        // (ZygoteConnection.java:236-248).
        final int[] fdsToClose = { -1, -1 };
        final FileDescriptor connFd = getFileDescriptor();
        if (connFd != null) {
            fdsToClose[0] = connFd.getInt$();
        }
        final FileDescriptor serverFd = zygoteServer.getZygoteSocketFileDescriptor();
        if (serverFd != null) {
            fdsToClose[1] = serverFd.getInt$();
        }

        // Hand the OH half of the request (SELinux apl/hapFlags, access token) to the
        // native specialization, which consumes it inside forkAndSpecialize where the
        // AOSP seapp_contexts/setcontext step is replaced by the OH hap-domain one.
        // Separate call rather than extra forkAndSpecialize parameters: that signature
        // is AOSP's and is shared with every other zygote path.  Safe because the
        // zygote is single-threaded here -- the same premise the fork itself rests on.
        // Produce the system font map before the first fork, so every child inherits
        // both the Java map and the native minikin collections.  On AOSP this is
        // FontManagerService's job inside system_server and the result travels to
        // each app through bindApplication's serializedSystemFontMap; with no
        // system_server the zygote is the only process that reaches every app, and
        // fork inheritance replaces the binder transport.  The build and install
        // steps are AOSP's own (see AdapterFontManager).  Idempotent; never throws.
        AdapterFontManager.ensureBuilt();

        nativeSetOhSpawnContext(req.apl, req.extensionType, req.hapFlags, req.accessTokenIdEx);

        int pid;
        try {
            pid = Zygote.forkAndSpecialize(req.uid, req.gid, req.gids, runtimeFlags,
                    null /* rlimits */, Zygote.MOUNT_EXTERNAL_NONE, null /* seInfo */,
                    niceName, fdsToClose, null /* fdsToIgnore */,
                    false /* startChildZygote */, null /* instructionSet */,
                    null /* appDataDir */, false /* isTopApp */,
                    null /* pkgDataInfoList */, null /* allowlistedDataInfoList */,
                    false /* bindMountAppDataDirs */, false /* bindMountAppStorageDirs */,
                    // OH spawn requests do not request Android sysprop override mounts.
                    false /* bindMountSyspropOverrides */);
        } catch (RuntimeException e) {
            Log.e(TAG, "forkAndSpecialize failed for " + niceName, e);
            writeResponse(request, msgId, -1, 0);
            return null;
        }

        if (pid == 0) {
            // In the child.  Mirrors ZygoteConnection.handleChildProc, which is private:
            // the server socket and this connection are already dead FDs by now, but the
            // Java objects still have to be released before handing control to the app.
            zygoteServer.setForkChild();
            zygoteServer.closeServerSocket();
            closeSocket();

            // App processes inherit the zygote's stdio, and OH init points that at
            // /dev/null, so everything written to System.out/err is discarded --
            // including the stack traces the platform prints on its own error paths
            // and the adapter bridge's fallback logging.  AOSP routes stdio into the
            // log for its tool path (RuntimeInit.main) but not for app processes,
            // because on a real device those streams are already wired to logd.
            RuntimeInit.redirectLogStreams();

            Log.i(TAG, "child " + Os.getpid() + ": specialization done, entering ActivityThread");

            // Bring the adapter up in this process.  Everything downstream keys off
            // OHEnvironment.isOHEnvironment(), which reports the NATIVE initialised
            // flag -- so without this call the framework's injection points decide
            // they are not on OH and fall back to the stock AOSP path, which then
            // dies on Android binder.  Direction 1 did this from AppSpawnXInit,
            // a class tied to appspawn-x's PathClassLoader that does not exist here.
            // Reflection, not a direct call: framework classes must not gain a
            // compile-time dependency on the adapter (same rule as the L5 hooks).
            try {
                Class.forName("adapter.core.OHEnvironment")
                        .getMethod("initialize").invoke(null);
                Log.i(TAG, "child: OHEnvironment.initialize() done");
            } catch (Throwable t) {
                // Deliberately not swallowed into a "not an OH environment" verdict:
                // a failure here must surface as itself, not as a silent fallback.
                Log.e(TAG, "child: OHEnvironment.initialize() failed", t);
            }

            // hwui frame-clock source (2026-08-07).  RenderThread::
            // initializeChoreographer has two branches: AChoreographer_create()
            // — which connects to SurfaceFlinger and, when it fails, trips
            // LOG_ALWAYS_FATAL_IF at RenderThread.cpp:248 — and the
            // DummyVsyncSource that AOSP itself uses for isolated processes
            // (RenderThread.cpp:257).  OH has no SurfaceFlinger, so we take the
            // second branch through AOSP's own public switch rather than
            // patching hwui.  It also short-circuits DeviceInfo::
            // updateDisplayInfo (DeviceInfo.cpp:42), whose
            // ADisplay_acquirePhysicalDisplays is a second SF-backed fatal.
            // Interim: once the OH vsync clock (liboh_kit_vsync) is proven on
            // the Java side, RenderThread should take its pulses too.
            try {
                android.graphics.HardwareRenderer.setIsolatedProcess(true);
                Log.i(TAG, "child: hwui isolatedProcess=true (DummyVsyncSource branch)");
            } catch (Throwable t) {
                Log.e(TAG, "child: HardwareRenderer.setIsolatedProcess failed", t);
            }

            // ServiceManager interception install point (impl plan 6.9, 2026-08-07).
            // Direction 1 installed OHServiceManager from AppSpawnXInit (retired);
            // without a replacement every ServiceManager.getService() for the
            // routed names (mount/user/appops/jobscheduler/connectivity/...) hits
            // Android binder and dies, and the NPEs those adapters were written to
            // stop (NativeActivity.onCreate getVolumeList, getSharedPreferences
            // isUserUnlockingOrUnlocked, ...) regress.  Mechanism replicates
            // direction 1 verbatim: reflectively set ServiceManager.sServiceManager
            // to an OHServiceManager instance — android.os.ServiceManager itself is
            // NEVER patched (recorded doctrine, OHServiceManager.java header).
            // Reflection keeps framework classes free of adapter compile-time deps.
            try {
                Object ohSm = Class.forName("adapter.core.OHServiceManager")
                        .getConstructor().newInstance();
                java.lang.reflect.Field f = android.os.ServiceManager.class
                        .getDeclaredField("sServiceManager");
                f.setAccessible(true);
                f.set(null, ohSm);
                Log.i(TAG, "child: OHServiceManager installed as sServiceManager");
            } catch (Throwable t) {
                // Loud, not fatal: unrouted getService() calls then return the
                // Android-binder path's failure, which is itself observable.
                Log.e(TAG, "child: OHServiceManager install failed", t);
            }

            // InputManagerGlobal install point (impl plan 6.6, Input Adapter v2
            // design 6.3).  InputManagerGlobal.getInstance() takes the "input"
            // binder from ServiceManager and returns NULL when it is absent
            // (InputManagerGlobal.java:126-136) — it does not lazily construct.
            // The OHServiceManager route above cannot serve it either: the
            // caller immediately does IInputManager.Stub.asInterface(b), while
            // InputManagerAdapter deliberately implements IInputManager rather
            // than extending its Stub (InputManagerAdapter.java:73-91 — Stub's
            // @EnforcePermission methods cannot be overridden), so it is not an
            // IBinder and cannot come back from getService().
            //
            // Without this, PhoneWindow.preparePanel -> KeyCharacterMap.load ->
            // InputManagerGlobal.getInstance().getInputDevice() NPEs the UI
            // thread for any Activity that inflates a default panel.
            //
            // Mechanism replicates direction 1 (AppSpawnXInit, retired):
            // construct InputManagerGlobal over the adapter and stamp sInstance.
            // Direction 1 also stamped sService; this AOSP tree has no such
            // field, so that step is dropped rather than carried as a branch
            // that always throws.  android.hardware.input.* is NEVER patched.
            try {
                Object adapter = Class.forName("adapter.window.InputManagerAdapter")
                        .getMethod("getInstance").invoke(null);
                Class<?> imgClass = Class.forName("android.hardware.input.InputManagerGlobal");
                Class<?> iimClass = Class.forName("android.hardware.input.IInputManager");
                java.lang.reflect.Constructor<?> ctor = imgClass.getDeclaredConstructor(iimClass);
                ctor.setAccessible(true);
                Object img = ctor.newInstance(adapter);
                java.lang.reflect.Field sInstance = imgClass.getDeclaredField("sInstance");
                sInstance.setAccessible(true);
                sInstance.set(null, img);
                Log.i(TAG, "child: InputManagerAdapter installed as InputManagerGlobal.sInstance");
            } catch (Throwable t) {
                // Loud, not fatal: the NPE that follows is itself observable and
                // points here.
                Log.e(TAG, "child: InputManagerAdapter install failed", t);
            }


            // AOSP passes the app's targetSdkVersion and its disabled compat changes
            // (ProcessList -> zygote args -> RuntimeInit.applicationInit ->
            // VMRuntime.setTargetSdkVersion / setDisabledCompatChanges).  They gate ART
            // and libcore behaviour before ActivityThread runs: AOSP 17 ART refuses to
            // set a static final field unless the target SDK is set and <= 36
            // (Field_set ThrowIAEIfFieldIsNotOverwritable), which crashed an app with
            // target 33 while this call still passed 0 ("unset").  Same source as
            // bindApplication: the APK manifest through AndroidPackageResolver.
            final int targetSdk = resolveTargetSdk(niceName);
            final long[] disabledChanges = disabledCompatChangesFor(targetSdk);
            // No Android enabled-compat override list is supplied by the OH spawn protocol.
            final Runnable caller = ZygoteInit.zygoteInit(targetSdk,
                    disabledChanges, null /* enabledCompatChanges */,
                    new String[] { "android.app.ActivityThread" }, null /* classLoader */);
            if (DIAG_TARGET_SDK) {
                Log.i(TAG, "child " + Os.getpid() + ": " + niceName + " targetSdk=" + targetSdk
                        + " disabledCompatChanges=" + disabledChanges.length
                        + " VMRuntime.targetSdk="
                        + dalvik.system.VMRuntime.getRuntime().getTargetSdkVersion());
            }
            if (caller == null) {
                Log.e(TAG, "child: zygoteInit returned no entry point — process would exit silently");
                return null;
            }
            // ActivityThread.main is not supposed to return: it ends in Looper.loop().
            // Wrapping it turns "the child vanished" into a logged fact.
            return new Runnable() {
                @Override
                public void run() {
                    try {
                        caller.run();
                        Log.e(TAG, "child: ActivityThread.main returned unexpectedly");
                    } catch (Throwable t) {
                        Log.e(TAG, "child: ActivityThread.main threw", t);
                        throw t;
                    }
                }
            };
        }

        // In the parent.  result is 0 on success, -1 otherwise (spawn_server.cpp:430).
        writeResponse(request, msgId, pid > 0 ? 0 : -1, pid);
        return null;
    }

    /**
     * Reads one complete request: the fixed header first, then the remainder announced by
     * {@code msgLen}.  Returns {@code null} if the peer closed before sending a header.
     */
    private byte[] readRequest() throws IOException {
        final FileDescriptor fd = getFileDescriptor();
        if (fd == null) {
            throw new IOException("connection has no file descriptor");
        }

        final byte[] header = new byte[OH_HEADER_LEN];
        final int headerRead = readFully(fd, header, 0, OH_HEADER_LEN);
        if (headerRead == 0) {
            return null;
        }
        if (headerRead != OH_HEADER_LEN) {
            throw new IOException("short header: " + headerRead + " of " + OH_HEADER_LEN);
        }

        final ByteBuffer head = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN);
        final int magic = head.getInt(0);
        if (magic != OH_MSG_MAGIC) {
            throw new IOException("bad magic 0x" + Integer.toHexString(magic));
        }
        final int msgLen = head.getInt(8);
        if (msgLen < OH_HEADER_LEN || msgLen > OH_MAX_MSG_LEN) {
            throw new IOException("implausible msgLen " + msgLen);
        }

        final byte[] msg = new byte[msgLen];
        System.arraycopy(header, 0, msg, 0, OH_HEADER_LEN);
        final int bodyLen = msgLen - OH_HEADER_LEN;
        if (bodyLen > 0) {
            final int bodyRead = readFully(fd, msg, OH_HEADER_LEN, bodyLen);
            if (bodyRead != bodyLen) {
                throw new IOException("short body: " + bodyRead + " of " + bodyLen);
            }
        }
        return msg;
    }

    /** Reads until {@code len} bytes arrive or the peer closes; returns bytes actually read. */
    private static int readFully(FileDescriptor fd, byte[] dst, int off, int len)
            throws IOException {
        int done = 0;
        while (done < len) {
            final int n;
            try {
                n = Os.read(fd, dst, off + done, len - done);
            } catch (ErrnoException e) {
                throw new IOException("read failed", e);
            }
            if (n <= 0) {
                break;
            }
            done += n;
        }
        return done;
    }

    /**
     * Walks the TLV sequence.  Unknown and not-on-the-hot-path TLVs (OWNER_INFO,
     * PERMISSION, INTERNET_INFO, RENDER_TERMINATION_INFO, CHECK_POINT_INFO) are skipped
     * by design, the same set the direction-1 spawner skipped; they remain registered as
     * debt in the design document rather than being silently forgotten.
     */
    private static void parseTlvs(ByteBuffer buf, SpawnRequest req) {
        final int msgLen = buf.getInt(8);
        final int tlvCount = buf.getInt(16);

        final byte[] nameBytes = new byte[OH_PROC_NAME_LEN];
        buf.position(20);
        buf.get(nameBytes);
        req.processName = cString(nameBytes, 0, OH_PROC_NAME_LEN);

        int off = OH_HEADER_LEN;
        int seen = 0;
        while (off + OH_TLV_HEADER_LEN <= msgLen && seen < tlvCount) {
            final int tlvLen = buf.getShort(off) & 0xFFFF;
            final int tlvType = buf.getShort(off + 2) & 0xFFFF;
            if (tlvLen < OH_TLV_HEADER_LEN || off + tlvLen > msgLen) {
                throw new IllegalArgumentException("TLV at " + off + " type " + tlvType
                        + " has length " + tlvLen);
            }
            final int payload = off + OH_TLV_HEADER_LEN;
            final int payloadLen = tlvLen - OH_TLV_HEADER_LEN;

            switch (tlvType) {
                case TLV_BUNDLE_INFO:
                    // uint32 bundleIndex, then a NUL-terminated bundleName.
                    if (payloadLen > 4) {
                        req.bundleName = cString(buf, payload + 4, payloadLen - 4);
                    }
                    break;
                case TLV_MSG_FLAGS:
                    // uint32 count, then count uint32 words; only word 0 is consumed.
                    if (payloadLen >= 8 && buf.getInt(payload) > 0) {
                        req.startFlags = buf.getInt(payload + 4);
                    }
                    break;
                case TLV_DAC_INFO:
                    // uint32 uid, gid, gidCount, then gidTable[64] and a user name.
                    if (payloadLen >= 12) {
                        req.uid = buf.getInt(payload);
                        req.gid = buf.getInt(payload + 4);
                        int gidCount = buf.getInt(payload + 8);
                        if (gidCount < 0) {
                            gidCount = 0;
                        } else if (gidCount > OH_MAX_GIDS) {
                            gidCount = OH_MAX_GIDS;
                        }
                        final int available = (payloadLen - 12) / 4;
                        if (gidCount > available) {
                            gidCount = available;
                        }
                        if (gidCount > 0) {
                            req.gids = new int[gidCount];
                            for (int i = 0; i < gidCount; i++) {
                                req.gids[i] = buf.getInt(payload + 12 + i * 4);
                            }
                            // OH->Android INTERNET-grant translation.  OH AppMgr marks
                            // "ohos.permission.INTERNET granted" by adding gid 1097
                            // (NETSYS_SOCKET_GROUPID, app_mgr_service_inner.cpp:4448);
                            // AOSP Zygote decides setAllowNetworkingForProcess() by
                            // looking for gid 3003 (Process.INET_GID, Zygote.java:372).
                            // Without 3003 libnetd_client vetoes every AF_INET(6)
                            // socket() with EPERM in userspace (NetdClient.cpp:187).
                            boolean ohInet = false;
                            boolean aospInet = false;
                            for (int g : req.gids) {
                                if (g == 1097) ohInet = true;
                                if (g == 3003) aospInet = true;
                            }
                            if (ohInet && !aospInet) {
                                int[] widened = new int[req.gids.length + 1];
                                System.arraycopy(req.gids, 0, widened, 0, req.gids.length);
                                widened[req.gids.length] = 3003; // Process.INET_GID
                                req.gids = widened;
                            }
                        }
                        req.hasDac = true;
                    }
                    break;
                case TLV_DOMAIN_INFO:
                    // uint32 hapFlags, then a NUL-terminated APL string.  Carried for G3
                    // (HapDomainSetcontext); unused until the native specialization lands.
                    if (payloadLen > 4) {
                        req.hapFlags = buf.getInt(payload);
                        req.apl = cString(buf, payload + 4, payloadLen - 4);
                    }
                    break;
                case TLV_ACCESS_TOKEN_INFO:
                    // uint64 accessTokenIdEx.  Also G3 material (SetSelfTokenID).
                    if (payloadLen >= 8) {
                        req.accessTokenIdEx = buf.getLong(payload);
                    }
                    break;
                default:
                    break;
            }

            off += tlvLen;  // tlvLen already includes the 4-byte TLV header
            seen++;
        }

        if (seen != tlvCount) {
            Log.w(TAG, "TLV count mismatch: parsed " + seen + " of " + tlvCount);
        }
    }

    /**
     * Builds the 300-byte response in place over a copy of the request header, which is
     * what makes {@code msgId} and {@code processName} echo back for free.
     */
    private void writeResponse(byte[] request, int msgId, int result, int pid) {
        final byte[] response = new byte[OH_RESPONSE_LEN];
        System.arraycopy(request, 0, response, 0, OH_HEADER_LEN);

        final ByteBuffer out = ByteBuffer.wrap(response).order(ByteOrder.LITTLE_ENDIAN);
        out.putInt(8, OH_RESPONSE_LEN);   // msgLen describes the response
        out.putInt(12, msgId);            // echoed for request correlation
        out.putInt(OH_HEADER_LEN, result);
        out.putInt(OH_HEADER_LEN + 4, pid);
        out.putLong(OH_HEADER_LEN + 8, 0L);   // AppSpawnResult.checkPointId
        out.putLong(OH_HEADER_LEN + 16, 0L);  // trailing checkPointId

        try {
            getSocketOutputStream().write(response);
            getSocketOutputStream().flush();
        } catch (IOException e) {
            Log.e(TAG, "failed to write spawn response", e);
        }
    }

    private static String cString(ByteBuffer buf, int off, int maxLen) {
        final byte[] bytes = new byte[maxLen];
        final int saved = buf.position();
        buf.position(off);
        buf.get(bytes);
        buf.position(saved);
        return cString(bytes, 0, maxLen);
    }

    private static String cString(byte[] bytes, int off, int maxLen) {
        int end = off;
        while (end < off + maxLen && bytes[end] != 0) {
            end++;
        }
        return new String(bytes, off, end - off);
    }

    /** Parsed request fields; only the five TLVs on the spawn hot path are represented. */
    private static final class SpawnRequest {
        String processName = "";
        String bundleName;
        int startFlags;
        int uid;
        int gid;
        int[] gids;
        boolean hasDac;
        // Consumed by G3 (oh_os_Zygote.cpp), which turns them into the OH access token
        // and hap SELinux domain; parsed here so the wire format is handled in exactly
        // one place.  extensionType stays empty until a request type that carries it
        // (service extensions) is wired up -- sehap_contexts keys on it.
        int hapFlags;
        String apl;
        String extensionType = "";
        long accessTokenIdEx;
    }

    /**
     * Publishes the OH-specific half of a spawn request to the native specialization.
     * Implemented in oh_os_Zygote.cpp and registered from
     * register_com_android_internal_os_Zygote.
     */
    private static native void nativeSetOhSpawnContext(String apl, String extensionType,
            long hapFlags, long accessTokenIdEx);


}
