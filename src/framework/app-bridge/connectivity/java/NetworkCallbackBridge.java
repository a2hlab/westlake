/*
 * NetworkCallbackBridge — maps an Android NetworkRequest to the App's
 * Messenger and to the native OH INetConnCallback instance behind it.
 *
 * Three things must stay tied together for the lifetime of one registration:
 *   requestId  (int)      -- allocated here, carried inside NetworkRequest
 *   Messenger             -- where CALLBACK_* messages are delivered
 *   nativeHandle (long)   -- the OH-side AdapterNetConnCallback sptr
 * plus the App's IBinder, on which we linkToDeath so a crashed App does not
 * leak the native callback (OH would keep dispatching into a dead Messenger).
 *
 * Callback delivery detail that is easy to get wrong (design doc §7.3, risk R2):
 * ConnectivityManager.CallbackHandler reads the payload with
 *     msg.getData().getParcelable(c.getSimpleName())
 * (ConnectivityManager.java:4302-4304), so the Bundle keys MUST be the classes'
 * simple names.  We derive them with getSimpleName() rather than hard-coding
 * strings, so a rename cannot silently break delivery -- a wrong key is not an
 * exception, it is a dropped callback with only a Log.w on the App side.
 *
 * See doc/design/sub-service/ConnectivityManager_Adapter_design.html §7.4.
 */
package adapter.connectivity;

import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Message;
import android.os.Messenger;
import android.os.RemoteException;
import adapter.core.AdapterLog;

import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

final class NetworkCallbackBridge {

    private static final String TAG = "OH_ConnAdapter";

    // ConnectivityManager.CALLBACK_* (ConnectivityManager.java:4173-4193).
    // Duplicated as constants here because the fields are @hide-adjacent and
    // referencing them across the BCP boundary at compile time is fragile;
    // the values are pinned by the AIDL protocol, not by our choice.
    static final int CALLBACK_PRECHECK    = 1;
    static final int CALLBACK_AVAILABLE   = 2;
    static final int CALLBACK_LOSING      = 3;
    static final int CALLBACK_LOST        = 4;
    static final int CALLBACK_UNAVAIL     = 5;
    static final int CALLBACK_CAP_CHANGED = 6;
    static final int CALLBACK_IP_CHANGED  = 7;
    static final int CALLBACK_SUSPENDED   = 9;
    static final int CALLBACK_RESUMED     = 10;
    static final int CALLBACK_BLK_CHANGED = 11;

    /** One live registration. */
    static final class Entry {
        final int requestId;
        final NetworkRequest request;
        final Messenger messenger;
        final IBinder binder;
        final IBinder.DeathRecipient death;
        long nativeHandle;          // 0 until the native side reports back
        /** Last network we told this callback about, for LOST bookkeeping. */
        int lastNetId = -1;
        final Map<Integer, LinkProperties> linkProperties = new HashMap<>();

        Entry(int requestId, NetworkRequest request, Messenger messenger,
              IBinder binder, IBinder.DeathRecipient death) {
            this.requestId = requestId;
            this.request = request;
            this.messenger = messenger;
            this.binder = binder;
            this.death = death;
        }
    }

    private final Object mLock = new Object();
    private final Map<Integer, Entry> mEntries = new HashMap<>();
    private final AtomicInteger mNextRequestId = new AtomicInteger(1);

    /**
     * Dedicated thread for everything that happens in response to an OH
     * callback.  OH invokes INetConnCallback on an OH IPC thread; issuing a
     * synchronous OH IPC (to fetch capabilities / link properties for the
     * payload) from that same thread risks re-entrant deadlock.  Hopping here
     * first makes every outbound call originate from a plain worker thread.
     * (design doc §7.3, risk R3)
     */
    private final HandlerThread mThread;
    private final Handler mHandler;

    NetworkCallbackBridge() {
        mThread = new HandlerThread("oh-conn-cb");
        mThread.start();
        mHandler = new Handler(mThread.getLooper());
    }

    Handler handler() {
        return mHandler;
    }

    int allocRequestId() {
        return mNextRequestId.getAndIncrement();
    }

    /**
     * Register one App callback.  linkToDeath is attached here so the OH-side
     * callback is torn down automatically if the App dies without calling
     * releaseNetworkRequest.
     */
    Entry add(int requestId, NetworkRequest request, Messenger messenger, IBinder binder) {
        IBinder.DeathRecipient dr = null;
        if (binder != null) {
            final int rid = requestId;
            dr = new IBinder.DeathRecipient() {
                @Override
                public void binderDied() {
                    AdapterLog.i(TAG, "App died, auto-releasing network request " + rid);
                    ConnectivityManagerAdapter.getInstance().releaseByRequestId(rid);
                }
            };
        }
        Entry e = new Entry(requestId, request, messenger, binder, dr);
        synchronized (mLock) {
            mEntries.put(requestId, e);
        }
        if (binder != null) {
            try {
                binder.linkToDeath(dr, 0);
            } catch (RemoteException ex) {
                // Already dead: undo the registration immediately rather than
                // leaving a native callback bound to a corpse.
                AdapterLog.w(TAG, "linkToDeath failed for request " + requestId + ": " + ex);
                synchronized (mLock) {
                    mEntries.remove(requestId);
                }
                return null;
            }
        }
        return e;
    }

    void bindNative(int requestId, long nativeHandle) {
        synchronized (mLock) {
            Entry e = mEntries.get(requestId);
            if (e != null) {
                e.nativeHandle = nativeHandle;
            }
        }
    }

    Entry get(int requestId) {
        synchronized (mLock) {
            return mEntries.get(requestId);
        }
    }

    /** Remove and return the entry, unlinking the death recipient. */
    Entry remove(int requestId) {
        Entry e;
        synchronized (mLock) {
            e = mEntries.remove(requestId);
        }
        if (e != null && e.binder != null && e.death != null) {
            try {
                e.binder.unlinkToDeath(e.death, 0);
            } catch (Throwable ignored) {
                // Binder already died -- the recipient is gone anyway.
            }
        }
        return e;
    }

    /** Find a registration by the requestId embedded in a NetworkRequest. */
    int requestIdOf(NetworkRequest request) {
        if (request == null) {
            return -1;
        }
        synchronized (mLock) {
            for (Entry e : mEntries.values()) {
                if (e.request != null && e.request.equals(request)) {
                    return e.requestId;
                }
            }
        }
        return -1;
    }

    int[] allRequestIds() {
        synchronized (mLock) {
            int[] out = new int[mEntries.size()];
            int i = 0;
            for (Integer k : mEntries.keySet()) {
                out[i++] = k;
            }
            return out;
        }
    }

    // ------------------------------------------------------------------
    // Message delivery
    // ------------------------------------------------------------------

    /**
     * Deliver one CALLBACK_* message.  Bundle keys are derived from the
     * classes' simple names -- see the file header for why that is mandatory.
     *
     * @return false if the Messenger is gone (caller should tear the entry down)
     */
    boolean deliver(Entry e, int what, int arg1, Network network,
                    NetworkCapabilities caps, LinkProperties lp) {
        if (e == null || e.messenger == null) {
            return false;
        }
        Message msg = Message.obtain();
        msg.what = what;
        msg.arg1 = arg1;
        Bundle b = new Bundle();
        // NetworkRequest is required for EVERY callback: the App looks the
        // NetworkCallback up by it (sCallbacks.get(request)); without it the
        // message is dropped with only a Log.w on the App side.
        if (e.request != null) {
            b.putParcelable(NetworkRequest.class.getSimpleName(), e.request);
        }
        if (network != null) {
            b.putParcelable(Network.class.getSimpleName(), network);
        }
        if (caps != null) {
            b.putParcelable(NetworkCapabilities.class.getSimpleName(), caps);
        }
        if (lp != null) {
            b.putParcelable(LinkProperties.class.getSimpleName(), lp);
        }
        msg.setData(b);
        try {
            e.messenger.send(msg);
            return true;
        } catch (RemoteException ex) {
            AdapterLog.w(TAG, "deliver(what=" + what + ") to request " + e.requestId
                    + " failed, App gone: " + ex);
            return false;
        }
    }
}
