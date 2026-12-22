/*
 * PendingIntentController.java
 *
 * In-process authority for Android PendingIntent / IntentSender
 * (doc/design/core-service/PendingIntent_WantAgent_design.html, ch5-ch7).
 *
 * AOSP keeps every PendingIntent in system_server (PendingIntentController +
 * PendingIntentRecord).  OpenHarmony's PendingWant cannot carry Android's
 * semantics (flags are not part of identity, a normal app cannot cancel,
 * send-time fill-in only adds missing parameters, implicit wants are dropped,
 * in-process components are unreachable; design ch4), so the authority lives
 * here, in the app process, ported rule by rule from AOSP 17:
 *   - Key: PendingIntentRecord.Key fields, Intent.filterEquals, flags part of
 *     identity, NO_CREATE / CANCEL_CURRENT / UPDATE_CURRENT stripped;
 *   - create: PendingIntentController.getIntentSender + the validation of
 *     ActivityManagerService.getIntentSenderWithFeatureAsApp;
 *   - send: PendingIntentRecord.sendInner (ONE_SHOT, Intent.fillIn with the
 *     creator's flags, IMMUTABLE_FLAGS mask, finishedReceiver rules), with
 *     the dispatch routed to the adapter's existing start / broadcast /
 *     service / activity-result paths (design ch6);
 *   - cancel + cancel listeners, weak-reference lifetime.
 * Phase 2 (OH mirror for notification / alarm / widget consumers, design
 * ch8) is not part of this class yet.
 */
package adapter.activity;

import android.app.ActivityManager;
import android.app.ActivityOptions;
import android.app.ActivityThread;
import android.app.Application;
import android.app.IApplicationThread;
import android.app.PendingIntent;
import android.app.ResultInfo;
import android.content.IIntentReceiver;
import android.content.IIntentSender;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Parcel;
import android.os.Process;
import android.os.RemoteCallbackList;
import android.os.RemoteException;
import android.os.SystemClock;
import android.os.UserHandle;
import android.util.Base64;
import adapter.core.AdapterLog;
import com.android.internal.os.IResultReceiver;

import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

public final class PendingIntentController {

    private static final String TAG = "OH_PendingIntent";

    // PendingIntentRecord.CANCEL_REASON_* (AOSP 17), kept for logs.
    static final int CANCEL_REASON_NULL = 0;
    static final int CANCEL_REASON_USER_STOPPED = 1;
    static final int CANCEL_REASON_OWNER_UNINSTALLED = 2;
    static final int CANCEL_REASON_OWNER_FORCE_STOPPED = 3;
    static final int CANCEL_REASON_OWNER_CANCELED = 4;
    static final int CANCEL_REASON_HOSTING_ACTIVITY_DESTROYED = 5;
    static final int CANCEL_REASON_SUPERSEDED = 6;
    static final int CANCEL_REASON_ONE_SHOT_SENT = 7;

    private static final PendingIntentController sInstance = new PendingIntentController();

    public static PendingIntentController getInstance() {
        return sInstance;
    }

    // r4y: Framework-private binder transaction on PendingIntentRecord (creator process)
    // to mint an unforgeable creator-return Want redemption token when a D2 peer
    // (e.g. Play Store) passes a PendingIntent back to its creator (e.g. GMS
    // UnpackingRedirectActivity) via an OpenHarmony Want.
    static final int TRANSACTION_MINT_WANT_TOKEN =
            ('_' << 24) | ('W' << 16) | ('P' << 8) | 'I';
    static final String WANT_TOKEN_DESCRIPTOR = "adapter.activity.IPendingIntentWantToken";
    static final int MAX_WANT_TOKENS = 256;
    static final long WANT_TOKEN_TTL_MS = 120_000L;

    private static final class WantTokenEntry {
        final PendingIntentRecord record;
        final String destPackage;
        final long expiresAtMs;

        WantTokenEntry(PendingIntentRecord record, String destPackage, long expiresAtMs) {
            this.record = record;
            this.destPackage = destPackage;
            this.expiresAtMs = expiresAtMs;
        }
    }

    private static final class LocalExtraEntry {
        final Object value;
        final String destPackage;
        final long expiresAtMs;

        LocalExtraEntry(Object value, String destPackage, long expiresAtMs) {
            this.value = value;
            this.destPackage = destPackage;
            this.expiresAtMs = expiresAtMs;
        }
    }

    private final Object mLock = new Object();
    private final HashMap<Key, WeakReference<PendingIntentRecord>> mRecords = new HashMap<>();
    private final ReferenceQueue<PendingIntentRecord> mQueue = new ReferenceQueue<>();
    // ACTIVITY_RESULT records hosted by an activity token (ActivityRecord.pendingResults).
    private final HashMap<IBinder, List<WeakReference<PendingIntentRecord>>> mActivityResults =
            new HashMap<>();
    private final LinkedHashMap<String, WantTokenEntry> mWantTokens = new LinkedHashMap<>();
    private final LinkedHashMap<String, LocalExtraEntry> mLocalExtras = new LinkedHashMap<>();
    private final SecureRandom mRandom = new SecureRandom();
    private Handler mHandler;

    private PendingIntentController() {
    }

    private synchronized Handler handler() {
        if (mHandler == null) mHandler = new Handler(Looper.getMainLooper());
        return mHandler;
    }

    // =====================================================================
    // Key (PendingIntentRecord.Key)
    // =====================================================================
    static final class Key {
        private static final int ODD_PRIME_NUMBER = 37;

        final int type;
        final String packageName;
        final String featureId;
        final IBinder activity;
        final String who;
        final int requestCode;
        final Intent requestIntent;
        final String requestResolvedType;
        final Bundle options;
        Intent[] allIntents;
        String[] allResolvedTypes;
        final int flags;
        final int userId;
        private final int hashCode;

        Key(int type, String packageName, String featureId, IBinder activity, String who,
                int requestCode, Intent[] intents, String[] resolvedTypes, int flags,
                Bundle options, int userId) {
            this.type = type;
            this.packageName = packageName;
            this.featureId = featureId;
            this.activity = activity;
            this.who = who;
            this.requestCode = requestCode;
            this.requestIntent = intents != null ? intents[intents.length - 1] : null;
            this.requestResolvedType = resolvedTypes != null
                    ? resolvedTypes[resolvedTypes.length - 1] : null;
            this.allIntents = intents;
            this.allResolvedTypes = resolvedTypes;
            this.flags = flags;
            this.options = options;
            this.userId = userId;

            int hash = 7;
            hash = (ODD_PRIME_NUMBER * hash) + flags;
            hash = (ODD_PRIME_NUMBER * hash) + requestCode;
            hash = (ODD_PRIME_NUMBER * hash) + userId;
            if (who != null) hash = (ODD_PRIME_NUMBER * hash) + who.hashCode();
            if (activity != null) hash = (ODD_PRIME_NUMBER * hash) + activity.hashCode();
            if (requestIntent != null) hash = (ODD_PRIME_NUMBER * hash) + requestIntent.filterHashCode();
            if (requestResolvedType != null) {
                hash = (ODD_PRIME_NUMBER * hash) + requestResolvedType.hashCode();
            }
            hash = (ODD_PRIME_NUMBER * hash) + (packageName != null ? packageName.hashCode() : 0);
            hash = (ODD_PRIME_NUMBER * hash) + type;
            hashCode = hash;
        }

        @Override
        public boolean equals(Object otherObj) {
            if (otherObj == this) return true;
            if (!(otherObj instanceof Key)) return false;
            Key other = (Key) otherObj;
            if (type != other.type) return false;
            if (userId != other.userId) return false;
            if (!Objects.equals(packageName, other.packageName)) return false;
            if (!Objects.equals(featureId, other.featureId)) return false;
            if (activity != other.activity) return false;
            if (!Objects.equals(who, other.who)) return false;
            if (requestCode != other.requestCode) return false;
            if (requestIntent != other.requestIntent) {
                if (requestIntent != null) {
                    if (!requestIntent.filterEquals(other.requestIntent)) return false;
                } else if (other.requestIntent != null) {
                    return false;
                }
            }
            if (!Objects.equals(requestResolvedType, other.requestResolvedType)) return false;
            return flags == other.flags;
        }

        @Override
        public int hashCode() {
            return hashCode;
        }

        String typeName() {
            switch (type) {
                case ActivityManager.INTENT_SENDER_ACTIVITY: return "startActivity";
                case ActivityManager.INTENT_SENDER_BROADCAST: return "broadcastIntent";
                case ActivityManager.INTENT_SENDER_SERVICE: return "startService";
                case ActivityManager.INTENT_SENDER_FOREGROUND_SERVICE: return "startForegroundService";
                case ActivityManager.INTENT_SENDER_ACTIVITY_RESULT: return "activityResult";
                default: return Integer.toString(type);
            }
        }

        @Override
        public String toString() {
            return "Key{" + typeName() + " pkg=" + packageName + " intent="
                    + (requestIntent != null ? requestIntent.toShortString(false, true, false, false)
                    : "<null>") + " flags=0x" + Integer.toHexString(flags)
                    + " requestCode=" + requestCode + " u=" + userId + "}";
        }
    }

    // =====================================================================
    // PendingIntentRecord (the IIntentSender binder)
    // =====================================================================
    static final class PendingIntentRecord extends IIntentSender.Stub {
        final Key key;
        final int uid;
        final WeakReference<PendingIntentRecord> ref;
        boolean sent;
        boolean canceled;
        int cancelReason = CANCEL_REASON_NULL;
        RemoteCallbackList<IResultReceiver> cancelListeners;
        String lastTagPrefix;
        String lastTag;

        PendingIntentRecord(Key key, int uid, ReferenceQueue<PendingIntentRecord> queue) {
            this.key = key;
            this.uid = uid;
            this.ref = new KeyedRef(this, key, queue);
        }

        // IIntentSender.send (oneway): PendingIntentRecord.send
        @Override
        public void send(int code, Intent intent, String resolvedType, IBinder allowlistToken,
                IIntentReceiver finishedReceiver, String requiredPermission, Bundle options) {
            sInstance.sendInner(this, null, code, intent, resolvedType, allowlistToken,
                    finishedReceiver, requiredPermission, null, null, 0, 0, 0, options);
        }

        @Override
        public boolean onTransact(int code, Parcel data, Parcel reply, int flags)
                throws RemoteException {
            if (code == TRANSACTION_MINT_WANT_TOKEN) {
                data.enforceInterface(WANT_TOKEN_DESCRIPTOR);
                String destPackage = data.readString();
                String token = sInstance.mintWantTokenForRecord(this, destPackage);
                reply.writeNoException();
                reply.writeString(token);
                return true;
            }
            return super.onTransact(code, data, reply, flags);
        }

        @Override
        public String toString() {
            return "PendingIntentRecord{" + Integer.toHexString(System.identityHashCode(this))
                    + " " + key + (canceled ? " CANCELED" : "") + "}";
        }
    }

    private static final class KeyedRef extends WeakReference<PendingIntentRecord> {
        final Key key;

        KeyedRef(PendingIntentRecord r, Key key, ReferenceQueue<PendingIntentRecord> q) {
            super(r, q);
            this.key = key;
        }
    }

    /** Drop map entries whose record was collected (AOSP completeFinalize). */
    private void reapLocked() {
        java.lang.ref.Reference<? extends PendingIntentRecord> r;
        while ((r = mQueue.poll()) != null) {
            KeyedRef kr = (KeyedRef) r;
            WeakReference<PendingIntentRecord> cur = mRecords.get(kr.key);
            if (cur == kr) mRecords.remove(kr.key);
        }
    }

    static PendingIntentRecord asRecord(IIntentSender sender) {
        return (sender instanceof PendingIntentRecord) ? (PendingIntentRecord) sender : null;
    }

    // =====================================================================
    // Want redemption tokens (r4y: creator-owned PendingIntent + same-process
    // binder-bearing extra preservation across OpenHarmony Want JSON)
    // =====================================================================
    private String generateOpaqueToken() {
        byte[] bytes = new byte[32];
        mRandom.nextBytes(bytes);
        return Base64.encodeToString(bytes, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    private void pruneWantTokensLocked(long nowMs) {
        Iterator<Map.Entry<String, WantTokenEntry>> it = mWantTokens.entrySet().iterator();
        while (it.hasNext()) {
            WantTokenEntry e = it.next().getValue();
            if (e.expiresAtMs < nowMs || e.record.canceled) {
                it.remove();
            }
        }
        while (mWantTokens.size() >= MAX_WANT_TOKENS) {
            Iterator<String> oldest = mWantTokens.keySet().iterator();
            if (!oldest.hasNext()) break;
            oldest.next();
            oldest.remove();
        }
    }

    private void pruneLocalExtrasLocked(long nowMs) {
        Iterator<Map.Entry<String, LocalExtraEntry>> it = mLocalExtras.entrySet().iterator();
        while (it.hasNext()) {
            if (it.next().getValue().expiresAtMs < nowMs) {
                it.remove();
            }
        }
        while (mLocalExtras.size() >= MAX_WANT_TOKENS) {
            Iterator<String> oldest = mLocalExtras.keySet().iterator();
            if (!oldest.hasNext()) break;
            oldest.next();
            oldest.remove();
        }
    }

    String mintWantTokenForRecord(PendingIntentRecord rec, String destPackage) {
        if (rec == null || destPackage == null || destPackage.isEmpty()) return null;
        String ownPkg = ActivityThread.currentPackageName();
        if (ownPkg == null || !ownPkg.equals(destPackage)) {
            return null;
        }
        long now = SystemClock.elapsedRealtime();
        synchronized (mLock) {
            if (rec.canceled) return null;
            pruneWantTokensLocked(now);
            String token = generateOpaqueToken();
            mWantTokens.put(token, new WantTokenEntry(rec, destPackage, now + WANT_TOKEN_TTL_MS));
            return token;
        }
    }

    /**
     * Mint a creator-owned opaque redemption token for {@code sender} targeted
     * at {@code destPackage}.  Local records require {@code destPackage} to match
     * this process; remote {@link D2BinderProxy} records query the creator process
     * over the authenticated D2 channel (which itself enforces destPackage == creator).
     */
    public String mintWantToken(IIntentSender sender, String destPackage) {
        if (sender == null || destPackage == null || destPackage.isEmpty()) return null;
        PendingIntentRecord local = asRecord(sender);
        if (local != null) {
            return mintWantTokenForRecord(local, destPackage);
        }
        IBinder binder = sender.asBinder();
        if (!(binder instanceof D2BinderProxy)) {
            return null;
        }
        Parcel data = Parcel.obtain();
        Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(WANT_TOKEN_DESCRIPTOR);
            data.writeString(destPackage);
            if (!binder.transact(TRANSACTION_MINT_WANT_TOKEN, data, reply, 0)) {
                return null;
            }
            reply.readException();
            String token = reply.readString();
            return (token != null && !token.isEmpty()) ? token : null;
        } catch (Throwable t) {
            AdapterLog.w(TAG, "mintWantToken(remote) failed for dest=" + destPackage + ": " + t);
            return null;
        } finally {
            reply.recycle();
            data.recycle();
        }
    }

    /** Redeem a creator-owned PendingIntent token previously minted for this package. */
    public PendingIntentRecord redeemWantToken(String token) {
        if (token == null || token.isEmpty()) return null;
        String ownPkg = ActivityThread.currentPackageName();
        if (ownPkg == null) return null;
        long now = SystemClock.elapsedRealtime();
        synchronized (mLock) {
            WantTokenEntry entry = mWantTokens.get(token);
            if (entry == null) return null;
            if (entry.expiresAtMs < now || entry.record.canceled
                    || !ownPkg.equals(entry.destPackage)) {
                mWantTokens.remove(token);
                return null;
            }
            return entry.record;
        }
    }

    int wantTokenCount() {
        synchronized (mLock) {
            return mWantTokens.size();
        }
    }

    /** Same-process stash for non-PendingIntent binder-bearing extras across OH Want. */
    public String mintLocalExtraToken(Object value, String destPackage) {
        if (value == null || destPackage == null || destPackage.isEmpty()) return null;
        String ownPkg = ActivityThread.currentPackageName();
        if (ownPkg == null || !ownPkg.equals(destPackage)) return null;
        long now = SystemClock.elapsedRealtime();
        synchronized (mLock) {
            pruneLocalExtrasLocked(now);
            String token = generateOpaqueToken();
            mLocalExtras.put(token, new LocalExtraEntry(value, destPackage, now + WANT_TOKEN_TTL_MS));
            return token;
        }
    }

    public Object redeemLocalExtraToken(String token) {
        if (token == null || token.isEmpty()) return null;
        String ownPkg = ActivityThread.currentPackageName();
        if (ownPkg == null) return null;
        long now = SystemClock.elapsedRealtime();
        synchronized (mLock) {
            LocalExtraEntry entry = mLocalExtras.get(token);
            if (entry == null) return null;
            if (entry.expiresAtMs < now || !ownPkg.equals(entry.destPackage)) {
                mLocalExtras.remove(token);
                return null;
            }
            return entry.value;
        }
    }

    // =====================================================================
    // Create (ActivityManagerService.getIntentSenderWithFeatureAsApp +
    //         PendingIntentController.getIntentSender)
    // =====================================================================
    public IIntentSender getIntentSender(int type, String packageName, String featureId,
            IBinder token, String resultWho, int requestCode, Intent[] intents,
            String[] resolvedTypes, int flags, Bundle bOptions, int userId) {
        // --- AMS argument validation ---
        if (intents != null) {
            if (intents.length < 1) {
                throw new IllegalArgumentException("Intents array length must be >= 1");
            }
            for (int i = 0; i < intents.length; i++) {
                Intent intent = intents[i];
                if (intent != null) {
                    if (intent.hasFileDescriptors()) {
                        throw new IllegalArgumentException("File descriptors passed in Intent");
                    }
                    if (type == ActivityManager.INTENT_SENDER_BROADCAST
                            && (intent.getFlags() & Intent.FLAG_RECEIVER_BOOT_UPGRADE) != 0) {
                        throw new IllegalArgumentException(
                                "Can't use FLAG_RECEIVER_BOOT_UPGRADE here");
                    }
                    if (PendingIntent.isNewMutableDisallowedImplicitPendingIntent(flags, intent,
                            type == ActivityManager.INTENT_SENDER_ACTIVITY_RESULT)
                            && blockMutableImplicitEnabled()) {
                        throw new IllegalArgumentException(packageName + ": Targeting U+ (version "
                                + Build.VERSION_CODES.UPSIDE_DOWN_CAKE + " and above) disallows"
                                + " creating or retrieving a PendingIntent with FLAG_MUTABLE,"
                                + " an implicit Intent within and without FLAG_NO_CREATE and"
                                + " FLAG_ALLOW_UNSAFE_IMPLICIT_INTENT for security reasons. To"
                                + " retrieve an already existing PendingIntent, use"
                                + " FLAG_NO_CREATE, however, to create a new PendingIntent with"
                                + " an implicit Intent use FLAG_IMMUTABLE.");
                    }
                    intents[i] = new Intent(intent);
                    intents[i].removeExtendedFlags(Intent.EXTENDED_FLAG_FILTER_MISMATCH);
                }
            }
            if (resolvedTypes != null && resolvedTypes.length != intents.length) {
                throw new IllegalArgumentException("Intent array length does not match"
                        + " resolvedTypes length");
            }
        }
        if (bOptions != null && bOptions.hasFileDescriptors()) {
            throw new IllegalArgumentException("File descriptors passed in options");
        }
        // isSameApp(packageName, callingUid): this process hosts exactly one package.
        final String self = ActivityThread.currentPackageName();
        if (packageName != null && self != null && !packageName.equals(self)) {
            String msg = "Permission Denial: getIntentSender() from pid=" + Process.myPid()
                    + ", uid=" + Process.myUid() + " (package " + self
                    + ") is not allowed to send as package " + packageName;
            AdapterLog.w(TAG, msg);
            throw new SecurityException(msg);
        }
        if (type == ActivityManager.INTENT_SENDER_ACTIVITY_RESULT && !isLiveActivity(token)) {
            AdapterLog.w(TAG, "getIntentSender: activityResult for a token that is not a live"
                    + " activity of this process -> null");
            return null;
        }

        // --- PendingIntentController.getIntentSender ---
        final boolean noCreate = (flags & PendingIntent.FLAG_NO_CREATE) != 0;
        final boolean cancelCurrent = (flags & PendingIntent.FLAG_CANCEL_CURRENT) != 0;
        final boolean updateCurrent = (flags & PendingIntent.FLAG_UPDATE_CURRENT) != 0;
        flags &= ~(PendingIntent.FLAG_NO_CREATE | PendingIntent.FLAG_CANCEL_CURRENT
                | PendingIntent.FLAG_UPDATE_CURRENT);

        Key key = new Key(type, packageName, featureId, token, resultWho, requestCode, intents,
                resolvedTypes, flags, bOptions, userId);
        PendingIntentRecord superseded = null;
        PendingIntentRecord result;
        synchronized (mLock) {
            reapLocked();
            WeakReference<PendingIntentRecord> ref = mRecords.get(key);
            PendingIntentRecord rec = ref != null ? ref.get() : null;
            if (rec != null) {
                if (!cancelCurrent) {
                    if (updateCurrent) {
                        if (rec.key.requestIntent != null) {
                            rec.key.requestIntent.replaceExtras(intents != null
                                    ? intents[intents.length - 1] : null);
                        }
                        if (intents != null) {
                            intents[intents.length - 1] = rec.key.requestIntent;
                            rec.key.allIntents = intents;
                            rec.key.allResolvedTypes = resolvedTypes;
                        } else {
                            rec.key.allIntents = null;
                            rec.key.allResolvedTypes = null;
                        }
                    }
                    AdapterLog.d(TAG, "getIntentSender: existing " + rec);
                    return rec;
                }
                superseded = rec;
                cancelLocked(rec, CANCEL_REASON_SUPERSEDED);
            }
            if (noCreate) {
                result = rec;
            } else {
                result = new PendingIntentRecord(key, Process.myUid(), mQueue);
                mRecords.put(key, result.ref);
                if (type == ActivityManager.INTENT_SENDER_ACTIVITY_RESULT) {
                    mActivityResults.computeIfAbsent(token, t -> new ArrayList<>()).add(result.ref);
                }
            }
        }
        if (superseded != null) notifyCancelled(superseded);
        AdapterLog.bridged(TAG, "getIntentSender: " + (result == null ? "null (NO_CREATE)" : result));
        return result;
    }

    // BLOCK_MUTABLE_IMPLICIT_PENDING_INTENT (236704164): enabled for targetSdk >= U.
    private static boolean blockMutableImplicitEnabled() {
        Application app = ActivityThread.currentApplication();
        int target = app != null ? app.getApplicationInfo().targetSdkVersion : 0;
        return target >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE;
    }

    // ATMS.getIntentSenderLocked: the token must be an activity in a task, not finishing.
    private static boolean isLiveActivity(IBinder token) {
        if (token == null) return false;
        ActivityThread at = ActivityThread.currentActivityThread();
        android.app.Activity a = at != null ? at.getActivity(token) : null;
        return a != null && !a.isFinishing();
    }

    // =====================================================================
    // Cancel (PendingIntentController.cancelIntentSender / makeIntentSenderCanceled)
    // =====================================================================
    public void cancelIntentSender(IIntentSender sender) {
        PendingIntentRecord rec = asRecord(sender);
        if (rec == null) return;   // AOSP ignores senders it did not create
        // Creator check (isSameApp): every record here was created by this package.
        boolean fire;
        synchronized (mLock) {
            fire = !rec.canceled;
            cancelLocked(rec, CANCEL_REASON_OWNER_CANCELED);
        }
        if (fire) notifyCancelled(rec);
        AdapterLog.bridged(TAG, "cancelIntentSender: " + rec);
    }

    /** Caller holds mLock; listeners are notified by notifyCancelled() outside it. */
    private void cancelLocked(PendingIntentRecord rec, int reason) {
        if (!rec.canceled) {
            rec.canceled = true;
            rec.cancelReason = reason;
        }
        Iterator<Map.Entry<String, WantTokenEntry>> wit = mWantTokens.entrySet().iterator();
        while (wit.hasNext()) {
            if (wit.next().getValue().record == rec) {
                wit.remove();
            }
        }
        WeakReference<PendingIntentRecord> cur = mRecords.get(rec.key);
        if (cur == rec.ref) mRecords.remove(rec.key);
        if (rec.key.activity != null) {
            List<WeakReference<PendingIntentRecord>> list = mActivityResults.get(rec.key.activity);
            if (list != null) {
                list.remove(rec.ref);
                if (list.isEmpty()) mActivityResults.remove(rec.key.activity);
            }
        }
    }

    /** handlePendingIntentCancelled: async, IResultReceiver.send(RESULT_CANCELED, null). */
    private void notifyCancelled(PendingIntentRecord rec) {
        final RemoteCallbackList<IResultReceiver> callbacks;
        synchronized (mLock) {
            callbacks = rec.cancelListeners;
            rec.cancelListeners = null;
        }
        if (callbacks == null) return;
        handler().post(() -> {
            int n = callbacks.beginBroadcast();
            try {
                for (int i = 0; i < n; i++) {
                    try {
                        callbacks.getBroadcastItem(i).send(android.app.Activity.RESULT_CANCELED, null);
                    } catch (RemoteException e) {
                        // Process gone (in-process receivers never are).
                    }
                }
            } finally {
                callbacks.finishBroadcast();
                callbacks.kill();
            }
        });
    }

    /** Activity destroyed: its ACTIVITY_RESULT senders die with it (clearPendingResultForActivity). */
    public void onActivityDestroyed(IBinder token) {
        List<PendingIntentRecord> dead = new ArrayList<>();
        synchronized (mLock) {
            List<WeakReference<PendingIntentRecord>> list = mActivityResults.remove(token);
            if (list == null) return;
            for (WeakReference<PendingIntentRecord> w : list) {
                PendingIntentRecord r = w.get();
                if (r != null && !r.canceled) {
                    cancelLocked(r, CANCEL_REASON_HOSTING_ACTIVITY_DESTROYED);
                    dead.add(r);
                }
            }
        }
        for (PendingIntentRecord r : dead) notifyCancelled(r);
    }

    // =====================================================================
    // Cancel listeners
    // =====================================================================
    public boolean registerCancelListener(IIntentSender sender, IResultReceiver receiver) {
        PendingIntentRecord rec = asRecord(sender);
        if (rec == null) return true;   // AOSP: not ours -> "unknown", report registered
        synchronized (mLock) {
            if (rec.canceled) return false;
            if (rec.cancelListeners == null) rec.cancelListeners = new RemoteCallbackList<>();
            rec.cancelListeners.register(receiver);
            return true;
        }
    }

    public void unregisterCancelListener(IIntentSender sender, IResultReceiver receiver) {
        PendingIntentRecord rec = asRecord(sender);
        if (rec == null) return;
        synchronized (mLock) {
            if (rec.cancelListeners != null) {
                rec.cancelListeners.unregister(receiver);
                if (rec.cancelListeners.getRegisteredCallbackCount() <= 0) {
                    rec.cancelListeners = null;
                }
            }
        }
    }

    // =====================================================================
    // Queries (AMS)
    // =====================================================================
    public ActivityManager.PendingIntentInfo getInfo(IIntentSender sender) {
        PendingIntentRecord rec = asRecord(sender);
        if (rec == null) {
            return new ActivityManager.PendingIntentInfo(null, Process.INVALID_UID, false,
                    ActivityManager.INTENT_SENDER_UNKNOWN);
        }
        return new ActivityManager.PendingIntentInfo(rec.key.packageName, rec.uid,
                (rec.key.flags & PendingIntent.FLAG_IMMUTABLE) != 0, rec.key.type);
    }

    public boolean isActivity(IIntentSender sender) {
        PendingIntentRecord rec = asRecord(sender);
        return rec != null && rec.key.type == ActivityManager.INTENT_SENDER_ACTIVITY;
    }

    // AOSP 17 ActivityManagerService.isIntentSenderTargetedToPackage, literally.
    public boolean isTargetedToPackage(IIntentSender sender) {
        PendingIntentRecord rec = asRecord(sender);
        if (rec == null) return false;
        Intent[] intents = rec.key.allIntents;
        if (intents == null) return false;
        for (Intent intent : intents) {
            if (intent.getPackage() != null && intent.getComponent() != null) return false;
        }
        return true;
    }

    public String getTag(IIntentSender sender, String prefix) {
        PendingIntentRecord rec = asRecord(sender);
        if (rec == null) return null;
        synchronized (mLock) {
            if (rec.lastTag != null && Objects.equals(rec.lastTagPrefix, prefix)) {
                return rec.lastTag;
            }
            Intent intent = rec.key.requestIntent;
            if (intent == null) return null;
            StringBuilder sb = new StringBuilder(128);
            if (prefix != null) sb.append(prefix);
            if (intent.getAction() != null) {
                sb.append(intent.getAction());
            } else if (intent.getComponent() != null) {
                intent.getComponent().appendShortString(sb);
            } else {
                sb.append("?");
            }
            rec.lastTagPrefix = prefix;
            rec.lastTag = sb.toString();
            return rec.lastTag;
        }
    }

    // =====================================================================
    // Send (PendingIntentRecord.sendInner)
    // =====================================================================
    public int send(IApplicationThread caller, IIntentSender target, IBinder allowlistToken,
            int code, Intent intent, String resolvedType, IIntentReceiver finishedReceiver,
            String requiredPermission, Bundle options) {
        PendingIntentRecord rec = asRecord(target);
        if (rec == null) {
            // AMS.sendIntentSender for a non-PendingIntentRecord sender.
            if (intent == null) intent = new Intent(Intent.ACTION_MAIN);
            try {
                if (allowlistToken != null) {
                    target.send(code, intent, resolvedType, allowlistToken, null,
                            requiredPermission, options);
                } else {
                    target.send(code, intent, resolvedType, null, null, requiredPermission, options);
                }
            } catch (RemoteException e) {
                // AOSP ignores the failure here as well.
            }
            if (finishedReceiver != null) {
                try {
                    finishedReceiver.performReceive(intent, 0, null, null, false, false,
                            UserHandle.myUserId());
                } catch (RemoteException e) {
                    // receiver gone
                }
            }
            return 0;
        }
        return sendInner(rec, caller, code, intent, resolvedType, allowlistToken,
                finishedReceiver, requiredPermission, null, null, 0, 0, 0, options);
    }

    /** IActivityTaskManager.startActivityIntentSender (ATMS, AOSP 17). */
    public int startActivityIntentSender(IApplicationThread caller, IIntentSender target,
            IBinder allowlistToken, Intent fillInIntent, String resolvedType, IBinder resultTo,
            String resultWho, int requestCode, int flagsMask, int flagsValues, Bundle bOptions) {
        if (fillInIntent != null) {
            if (fillInIntent.hasFileDescriptors()) {
                throw new IllegalArgumentException("File descriptors passed in Intent");
            }
            fillInIntent.removeExtendedFlags(Intent.EXTENDED_FLAG_FILTER_MISMATCH);
        }
        PendingIntentRecord rec = asRecord(target);
        if (rec == null) {
            throw new IllegalArgumentException("Bad PendingIntent object");
        }
        return sendInner(rec, caller, 0, fillInIntent, resolvedType, allowlistToken, null, null,
                resultTo, resultWho, requestCode, flagsMask, flagsValues, bOptions);
    }

    int sendInner(PendingIntentRecord rec, IApplicationThread caller, int code, Intent intent,
            String resolvedType, IBinder allowlistToken, IIntentReceiver finishedReceiver,
            String requiredPermission, IBinder resultTo, String resultWho, int requestCode,
            int flagsMask, int flagsValues, Bundle options) {
        if (intent != null) intent.setDefusable(true);
        if (options != null) options.setDefusable(true);

        final Key key = rec.key;
        boolean oneShotCancelled = false;
        synchronized (mLock) {
            if (rec.canceled) {
                AdapterLog.w(TAG, "send: canceled " + rec + " -> START_CANCELED");
                return ActivityManager.START_CANCELED;
            }
            rec.sent = true;
            if ((key.flags & PendingIntent.FLAG_ONE_SHOT) != 0) {
                cancelLocked(rec, CANCEL_REASON_ONE_SHOT_SENT);
                oneShotCancelled = true;
            }
        }
        if (oneShotCancelled) notifyCancelled(rec);

        // --- final intent (fillIn with the creator's flags) ---
        Intent finalIntent = key.requestIntent != null ? new Intent(key.requestIntent) : new Intent();
        final boolean immutable = (key.flags & PendingIntent.FLAG_IMMUTABLE) != 0;
        if (!immutable) {
            if (intent != null) {
                int changes = finalIntent.fillIn(intent, key.flags);
                if ((changes & Intent.FILL_IN_DATA) == 0) resolvedType = key.requestResolvedType;
            } else {
                resolvedType = key.requestResolvedType;
            }
            flagsMask &= ~Intent.IMMUTABLE_FLAGS;
            flagsValues &= flagsMask;
            finalIntent.setFlags((finalIntent.getFlags() & ~flagsMask) | flagsValues);
        } else {
            resolvedType = key.requestResolvedType;
        }

        // --- options: the creator's options, the sender's on top ---
        ActivityOptions opts = ActivityOptions.fromBundle(options);
        if (opts != null) finalIntent.addFlags(opts.getPendingIntentLaunchFlags());
        Bundle mergedOptions;
        if (key.options == null) {
            mergedOptions = options;
        } else if (options == null) {
            mergedOptions = key.options;
        } else {
            mergedOptions = new Bundle(key.options);
            mergedOptions.putAll(options);
        }

        final int userId = key.userId == UserHandle.USER_CURRENT ? UserHandle.myUserId() : key.userId;
        int res = ActivityManager.START_SUCCESS;
        boolean sendFinish = finishedReceiver != null;
        try {
            switch (key.type) {
                case ActivityManager.INTENT_SENDER_ACTIVITY: {
                    ActivityTaskManagerAdapter atm = ActivityTaskManagerAdapter.getInstance();
                    if (key.allIntents != null && key.allIntents.length > 1) {
                        Intent[] all = new Intent[key.allIntents.length];
                        String[] allTypes = new String[key.allIntents.length];
                        for (int i = 0; i < all.length; i++) {
                            all[i] = new Intent(key.allIntents[i]);
                            allTypes[i] = key.allResolvedTypes != null ? key.allResolvedTypes[i] : null;
                        }
                        all[all.length - 1] = finalIntent;
                        allTypes[allTypes.length - 1] = resolvedType;
                        res = atm.startActivities(caller, key.packageName, key.featureId, all,
                                allTypes, resultTo, mergedOptions, userId);
                    } else {
                        res = atm.startActivity(caller, key.packageName, key.featureId,
                                finalIntent, resolvedType, resultTo, resultWho, requestCode, 0,
                                null, mergedOptions);
                    }
                    break;
                }
                case ActivityManager.INTENT_SENDER_ACTIVITY_RESULT: {
                    final IBinder token = key.activity;
                    final ResultInfo info = new ResultInfo(key.who, key.requestCode, code,
                            finalIntent);
                    handler().post(() -> PermissionRequestBridge.deliver(token, info));
                    break;
                }
                case ActivityManager.INTENT_SENDER_BROADCAST: {
                    int br = ActivityManagerAdapter.getInstance().broadcastIntentWithFeature(
                            caller, key.featureId, finalIntent, resolvedType, finishedReceiver,
                            code, null, null,
                            requiredPermission != null ? new String[] {requiredPermission} : null,
                            null, null, android.app.AppOpsManager.OP_NONE, options,
                            finishedReceiver != null, false, userId);
                    if (br == ActivityManager.BROADCAST_SUCCESS) sendFinish = false;
                    break;
                }
                case ActivityManager.INTENT_SENDER_SERVICE:
                case ActivityManager.INTENT_SENDER_FOREGROUND_SERVICE:
                    ActivityManagerAdapter.getInstance().startService(caller, finalIntent,
                            resolvedType,
                            key.type == ActivityManager.INTENT_SENDER_FOREGROUND_SERVICE,
                            key.packageName, key.featureId, userId);
                    break;
                default:
                    break;
            }
        } catch (android.os.TransactionTooLargeException e) {
            res = ActivityManager.START_CANCELED;
        } catch (RuntimeException | RemoteException e) {
            AdapterLog.w(TAG, "send: unable to " + key.typeName() + " for " + rec, e);
        }

        if (sendFinish && res != ActivityManager.START_CANCELED) {
            try {
                finishedReceiver.performReceive(new Intent(finalIntent), 0, null, null, false,
                        false, key.userId);
            } catch (RemoteException e) {
                // receiver gone
            }
        }
        AdapterLog.bridged(TAG, "send: " + key.typeName() + " " + rec + " code=" + code
                + " -> res=" + res);
        return res;
    }
}
