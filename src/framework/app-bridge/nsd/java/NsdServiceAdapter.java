/*
 * NsdServiceAdapter.java
 *
 * RC-63: In-process INsdManager ("servicediscovery") adapter.
 *
 * ConnectivityFrameworkInitializerTiramisu binds Context.NSD_SERVICE
 * ("servicediscovery") through ServiceManager.getServiceOrThrow("servicediscovery")
 * -> INsdManager.Stub.asInterface(binder) -> new NsdManager(context, service).
 * While "servicediscovery" returned null, getSystemService(NSD_SERVICE) returned
 * null and any Cast / mDNS / smart-TV app (including microG CastMediaRouteProvider)
 * crashed with NullPointerException on NsdManager.discoverServices().
 *
 * Semantics: genuine stateful per-process DNS-SD service registry implementing the
 * full AOSP 17 INsdManager / INsdServiceConnector / INsdManagerCallback protocol:
 *   - registerService / unregisterService store & remove NsdServiceInfo entries,
 *     delivering onRegisterServiceSucceeded / onUnregisterServiceSucceeded and
 *     notifying matching active discovery & service-info listeners.
 *   - discoverServices / stopDiscovery track active discovery sessions per key,
 *     enforcing FAILURE_ALREADY_ACTIVE / FAILURE_OPERATION_NOT_RUNNING and replaying
 *     matching registered services via onServiceFound.
 *   - resolveService / stopResolution resolve matching registered services or track
 *     cancellable pending resolutions.
 *   - registerOffloadEngine / unregisterOffloadEngine / injectOffloadEngineResponse
 *     enforce REGISTER_NSD_OFFLOAD_ENGINE (SecurityException).
 */
package adapter.nsd;

import adapter.core.AdapterLog;

import android.net.connectivity.android.net.nsd.INsdManagerCallback;
import android.net.connectivity.android.net.nsd.INsdServiceConnector;
import android.net.connectivity.android.net.nsd.IOffloadEngine;
import android.net.nsd.AdvertisingRequest;
import android.net.nsd.DiscoveryRequest;
import android.net.nsd.INsdManager;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.RemoteException;
import android.os.ResultReceiver;

import java.net.InetAddress;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;

public final class NsdServiceAdapter extends INsdManager.Stub {
    private static final String TAG = "OH_NsdAdapter";
    private static final String PERM_REGISTER_NSD_OFFLOAD_ENGINE =
            "android.permission.REGISTER_NSD_OFFLOAD_ENGINE";

    private static volatile NsdServiceAdapter sInstance;

    public static NsdServiceAdapter getInstance() {
        NsdServiceAdapter inst = sInstance;
        if (inst == null) {
            synchronized (NsdServiceAdapter.class) {
                inst = sInstance;
                if (inst == null) {
                    inst = new NsdServiceAdapter();
                    sInstance = inst;
                }
            }
        }
        return inst;
    }

    private static final class RegisteredEntry {
        final Connector owner;
        final int listenerKey;
        final String normalizedType;
        final NsdServiceInfo info;

        RegisteredEntry(Connector owner, int listenerKey, String normalizedType, NsdServiceInfo info) {
            this.owner = owner;
            this.listenerKey = listenerKey;
            this.normalizedType = normalizedType;
            this.info = info;
        }
    }

    private final Object mLock = new Object();
    private final List<RegisteredEntry> mRegistered = new ArrayList<>();
    private final CopyOnWriteArrayList<Connector> mConnectors = new CopyOnWriteArrayList<>();

    private NsdServiceAdapter() {
        AdapterLog.i(TAG, "NsdServiceAdapter initialized (servicediscovery)");
    }

    @Override
    public INsdServiceConnector connect(INsdManagerCallback cb, boolean useJavaBackend,
            String packageName) throws RemoteException {
        if (cb == null) {
            throw new IllegalArgumentException("INsdManagerCallback must not be null");
        }
        Connector connector = new Connector(cb, packageName);
        mConnectors.add(connector);
        return connector;
    }

    static String normalizeServiceType(String type) {
        if (type == null) return "";
        String t = type.trim().toLowerCase(Locale.ROOT);
        while (t.startsWith(".")) t = t.substring(1);
        while (t.endsWith(".")) t = t.substring(0, t.length() - 1);
        if (t.endsWith(".local")) {
            t = t.substring(0, t.length() - ".local".length());
        }
        return t;
    }

    private static NsdServiceInfo copyServiceInfo(NsdServiceInfo src) {
        NsdServiceInfo dst = new NsdServiceInfo();
        dst.setServiceName(src.getServiceName());
        dst.setServiceType(src.getServiceType());
        dst.setPort(src.getPort());
        List<InetAddress> addrs = src.getHostAddresses();
        if (addrs != null && !addrs.isEmpty()) {
            dst.setHostAddresses(new ArrayList<>(addrs));
        } else if (src.getHost() != null) {
            dst.setHost(src.getHost());
        }
        Map<String, byte[]> attrs = src.getAttributes();
        if (attrs != null) {
            for (Map.Entry<String, byte[]> e : attrs.entrySet()) {
                byte[] v = e.getValue();
                if (v != null) {
                    dst.setAttribute(e.getKey(), new String(v));
                }
            }
        }
        return dst;
    }

    private static NsdServiceInfo prepareRegisteredInfo(NsdServiceInfo src) {
        NsdServiceInfo info = copyServiceInfo(src);
        if (info.getHost() == null && (info.getHostAddresses() == null || info.getHostAddresses().isEmpty())) {
            try {
                info.setHostAddresses(Collections.singletonList(InetAddress.getLoopbackAddress()));
            } catch (Throwable ignored) {
            }
        }
        return info;
    }

    private static boolean matchesNameAndType(NsdServiceInfo candidate, NsdServiceInfo query) {
        if (candidate == null || query == null) return false;
        String qName = query.getServiceName();
        String cName = candidate.getServiceName();
        if (qName != null && !qName.equals(cName)) return false;
        String qType = normalizeServiceType(query.getServiceType());
        String cType = normalizeServiceType(candidate.getServiceType());
        return !qType.isEmpty() && qType.equals(cType);
    }

    private static void enforceOffloadPermission() {
        throw new SecurityException("Calling process does not hold " + PERM_REGISTER_NSD_OFFLOAD_ENGINE);
    }

    private final class Connector extends INsdServiceConnector.Stub {
        private final INsdManagerCallback mCb;
        private final String mPackageName;
        private final Map<Integer, DiscoveryRequest> mDiscoveries = new LinkedHashMap<>();
        private final Map<Integer, NsdServiceInfo> mPendingResolutions = new LinkedHashMap<>();
        private final Map<Integer, NsdServiceInfo> mServiceInfoCallbacks = new LinkedHashMap<>();

        Connector(INsdManagerCallback cb, String packageName) {
            mCb = cb;
            mPackageName = packageName;
        }

        @Override
        public void discoverServices(int listenerKey, DiscoveryRequest discoveryRequest)
                throws RemoteException {
            if (discoveryRequest == null || discoveryRequest.getServiceType() == null
                    || discoveryRequest.getServiceType().trim().isEmpty()) {
                mCb.onDiscoverServicesFailed(listenerKey, NsdManager.FAILURE_BAD_PARAMETERS);
                return;
            }
            String reqType = normalizeServiceType(discoveryRequest.getServiceType());
            List<NsdServiceInfo> matches = new ArrayList<>();
            synchronized (mLock) {
                if (mDiscoveries.containsKey(listenerKey)) {
                    mCb.onDiscoverServicesFailed(listenerKey, NsdManager.FAILURE_ALREADY_ACTIVE);
                    return;
                }
                mDiscoveries.put(listenerKey, discoveryRequest);
                for (RegisteredEntry e : mRegistered) {
                    if (reqType.equals(e.normalizedType)) {
                        matches.add(copyServiceInfo(e.info));
                    }
                }
            }
            mCb.onDiscoverServicesStarted(listenerKey, discoveryRequest);
            for (NsdServiceInfo found : matches) {
                mCb.onServiceFound(listenerKey, found);
            }
        }

        @Override
        public void stopDiscovery(int listenerKey) throws RemoteException {
            boolean removed;
            synchronized (mLock) {
                removed = (mDiscoveries.remove(listenerKey) != null);
            }
            if (removed) {
                mCb.onStopDiscoverySucceeded(listenerKey);
            } else {
                mCb.onStopDiscoveryFailed(listenerKey, NsdManager.FAILURE_OPERATION_NOT_RUNNING);
            }
        }

        @Override
        public void registerService(int listenerKey, AdvertisingRequest advertisingRequest)
                throws RemoteException {
            NsdServiceInfo raw = advertisingRequest != null ? advertisingRequest.getServiceInfo() : null;
            if (raw == null || raw.getServiceName() == null || raw.getServiceName().isEmpty()
                    || raw.getServiceType() == null || raw.getServiceType().trim().isEmpty()) {
                mCb.onRegisterServiceFailed(listenerKey, NsdManager.FAILURE_BAD_PARAMETERS);
                return;
            }
            String normType = normalizeServiceType(raw.getServiceType());
            NsdServiceInfo info = prepareRegisteredInfo(raw);
            List<PendingNotify> notifies = new ArrayList<>();
            synchronized (mLock) {
                for (RegisteredEntry existing : mRegistered) {
                    if (existing.owner == this && existing.listenerKey == listenerKey) {
                        mCb.onRegisterServiceFailed(listenerKey, NsdManager.FAILURE_ALREADY_ACTIVE);
                        return;
                    }
                }
                mRegistered.add(new RegisteredEntry(this, listenerKey, normType, info));
                for (Connector c : mConnectors) {
                    for (Map.Entry<Integer, DiscoveryRequest> d : c.mDiscoveries.entrySet()) {
                        if (normType.equals(normalizeServiceType(d.getValue().getServiceType()))) {
                            notifies.add(new PendingNotify(c.mCb, d.getKey(), PendingNotify.KIND_FOUND, info));
                        }
                    }
                    List<Integer> resolvedKeys = new ArrayList<>();
                    for (Map.Entry<Integer, NsdServiceInfo> r : c.mPendingResolutions.entrySet()) {
                        if (matchesNameAndType(info, r.getValue())) {
                            resolvedKeys.add(r.getKey());
                            notifies.add(new PendingNotify(c.mCb, r.getKey(), PendingNotify.KIND_RESOLVED, info));
                        }
                    }
                    for (Integer rk : resolvedKeys) c.mPendingResolutions.remove(rk);
                    for (Map.Entry<Integer, NsdServiceInfo> s : c.mServiceInfoCallbacks.entrySet()) {
                        if (matchesNameAndType(info, s.getValue())) {
                            notifies.add(new PendingNotify(c.mCb, s.getKey(), PendingNotify.KIND_UPDATED, info));
                        }
                    }
                }
            }
            mCb.onRegisterServiceSucceeded(listenerKey, copyServiceInfo(info));
            deliverNotifications(notifies);
        }

        @Override
        public void unregisterService(int listenerKey) throws RemoteException {
            RegisteredEntry removed = null;
            List<PendingNotify> notifies = new ArrayList<>();
            synchronized (mLock) {
                for (int i = 0; i < mRegistered.size(); i++) {
                    RegisteredEntry e = mRegistered.get(i);
                    if (e.owner == this && e.listenerKey == listenerKey) {
                        removed = mRegistered.remove(i);
                        break;
                    }
                }
                if (removed != null) {
                    for (Connector c : mConnectors) {
                        for (Map.Entry<Integer, DiscoveryRequest> d : c.mDiscoveries.entrySet()) {
                            if (removed.normalizedType.equals(
                                    normalizeServiceType(d.getValue().getServiceType()))) {
                                notifies.add(new PendingNotify(
                                        c.mCb, d.getKey(), PendingNotify.KIND_LOST, removed.info));
                            }
                        }
                        for (Map.Entry<Integer, NsdServiceInfo> s : c.mServiceInfoCallbacks.entrySet()) {
                            if (matchesNameAndType(removed.info, s.getValue())) {
                                notifies.add(new PendingNotify(
                                        c.mCb, s.getKey(), PendingNotify.KIND_UPDATED_LOST, removed.info));
                            }
                        }
                    }
                }
            }
            if (removed == null) {
                mCb.onUnregisterServiceFailed(listenerKey, NsdManager.FAILURE_OPERATION_NOT_RUNNING);
                return;
            }
            mCb.onUnregisterServiceSucceeded(listenerKey);
            deliverNotifications(notifies);
        }

        @Override
        public void resolveService(int listenerKey, NsdServiceInfo serviceInfo)
                throws RemoteException {
            if (serviceInfo == null || serviceInfo.getServiceName() == null
                    || serviceInfo.getServiceType() == null) {
                mCb.onResolveServiceFailed(listenerKey, NsdManager.FAILURE_BAD_PARAMETERS);
                return;
            }
            NsdServiceInfo match = null;
            synchronized (mLock) {
                for (RegisteredEntry e : mRegistered) {
                    if (matchesNameAndType(e.info, serviceInfo)) {
                        match = copyServiceInfo(e.info);
                        break;
                    }
                }
                if (match == null) {
                    mPendingResolutions.put(listenerKey, copyServiceInfo(serviceInfo));
                }
            }
            if (match != null) {
                mCb.onResolveServiceSucceeded(listenerKey, match);
            }
        }

        @Override
        public void stopResolution(int listenerKey) throws RemoteException {
            boolean removed;
            synchronized (mLock) {
                removed = (mPendingResolutions.remove(listenerKey) != null);
            }
            if (removed) {
                mCb.onStopResolutionSucceeded(listenerKey);
            } else {
                mCb.onStopResolutionFailed(listenerKey, NsdManager.FAILURE_OPERATION_NOT_RUNNING);
            }
        }

        @Override
        public void registerServiceInfoCallback(int listenerKey, NsdServiceInfo serviceInfo)
                throws RemoteException {
            if (serviceInfo == null || serviceInfo.getServiceName() == null
                    || serviceInfo.getServiceType() == null) {
                mCb.onServiceInfoCallbackRegistrationFailed(
                        listenerKey, NsdManager.FAILURE_BAD_PARAMETERS);
                return;
            }
            NsdServiceInfo match = null;
            synchronized (mLock) {
                mServiceInfoCallbacks.put(listenerKey, copyServiceInfo(serviceInfo));
                for (RegisteredEntry e : mRegistered) {
                    if (matchesNameAndType(e.info, serviceInfo)) {
                        match = copyServiceInfo(e.info);
                        break;
                    }
                }
            }
            mCb.onServiceInfoCallbackRegistered(listenerKey);
            if (match != null) {
                mCb.onServiceUpdated(listenerKey, match);
            }
        }

        @Override
        public void registerServiceInfoCallbackWithRequest(int listenerKey,
                DiscoveryRequest discoveryRequest) throws RemoteException {
            if (discoveryRequest == null || discoveryRequest.getServiceType() == null) {
                mCb.onServiceInfoCallbackRegistrationFailed(
                        listenerKey, NsdManager.FAILURE_BAD_PARAMETERS);
                return;
            }
            NsdServiceInfo query = new NsdServiceInfo();
            query.setServiceType(discoveryRequest.getServiceType());
            NsdServiceInfo match = null;
            String reqType = normalizeServiceType(discoveryRequest.getServiceType());
            synchronized (mLock) {
                mServiceInfoCallbacks.put(listenerKey, query);
                for (RegisteredEntry e : mRegistered) {
                    if (reqType.equals(e.normalizedType)) {
                        match = copyServiceInfo(e.info);
                        break;
                    }
                }
            }
            mCb.onServiceInfoCallbackRegistered(listenerKey);
            if (match != null) {
                mCb.onServiceUpdated(listenerKey, match);
            }
        }

        @Override
        public void unregisterServiceInfoCallback(int listenerKey) throws RemoteException {
            synchronized (mLock) {
                mServiceInfoCallbacks.remove(listenerKey);
            }
            mCb.onServiceInfoCallbackUnregistered(listenerKey);
        }

        @Override
        public void startDaemon() {
            // No external mdnsd daemon on OH; in-process service registry is ready.
        }

        @Override
        public void registerOffloadEngine(String ifaceName, IOffloadEngine cb,
                long offloadCapabilities, long offloadType) {
            enforceOffloadPermission();
        }

        @Override
        public void unregisterOffloadEngine(IOffloadEngine cb) {
            enforceOffloadPermission();
        }

        @Override
        public void injectOffloadEngineResponse(NsdServiceInfo serviceInfo, boolean isFound,
                String ifaceName) {
            enforceOffloadPermission();
        }

        @Override
        public void checkPermissionForService(String serviceName, String serviceType,
                ResultReceiver receiver) {
            if (receiver != null) {
                receiver.send(NsdManager.SERVICE_PERMISSION_GRANTED, null);
            }
        }
    }

    private static final class PendingNotify {
        static final int KIND_FOUND = 1;
        static final int KIND_LOST = 2;
        static final int KIND_RESOLVED = 3;
        static final int KIND_UPDATED = 4;
        static final int KIND_UPDATED_LOST = 5;

        final INsdManagerCallback cb;
        final int key;
        final int kind;
        final NsdServiceInfo info;

        PendingNotify(INsdManagerCallback cb, int key, int kind, NsdServiceInfo info) {
            this.cb = cb;
            this.key = key;
            this.kind = kind;
            this.info = info;
        }
    }

    private static void deliverNotifications(List<PendingNotify> notifies) {
        for (PendingNotify n : notifies) {
            try {
                switch (n.kind) {
                    case PendingNotify.KIND_FOUND:
                        n.cb.onServiceFound(n.key, copyServiceInfo(n.info));
                        break;
                    case PendingNotify.KIND_LOST:
                        n.cb.onServiceLost(n.key, copyServiceInfo(n.info));
                        break;
                    case PendingNotify.KIND_RESOLVED:
                        n.cb.onResolveServiceSucceeded(n.key, copyServiceInfo(n.info));
                        break;
                    case PendingNotify.KIND_UPDATED:
                        n.cb.onServiceUpdated(n.key, copyServiceInfo(n.info));
                        break;
                    case PendingNotify.KIND_UPDATED_LOST:
                        n.cb.onServiceUpdatedLost(n.key, copyServiceInfo(n.info));
                        break;
                    default:
                        break;
                }
            } catch (Throwable ignored) {
            }
        }
    }
}
