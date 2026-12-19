package adapter.activity;

import android.app.ActivityThread;
import android.content.ComponentName;
import android.content.Intent;
import android.content.IIntentReceiver;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageParser;
import android.content.pm.ServiceInfo;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Process;
import android.os.RemoteException;
import adapter.broadcast.ManifestProcessLauncher.LaunchRequest;
import adapter.activity.D2HandleTransport.Binding;
import adapter.activity.D2HandleTransport.EndpointFactory;
import adapter.activity.D2HandleTransport.Kind;
import adapter.activity.D2HandleTransport.Registration;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.packagemanager.PackageManagerAdapter.D2Installation;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

public final class DispatchProbe {
    public static Intent intent;
    private static D2UnixSocket activeService;
    static volatile IBinder serviceBinder;

    static ComponentName component() {
        String owner = ActivityThread.currentPackageName();
        return new ComponentName(owner, owner + ".HostService");
    }

    public static ServiceInfo serviceInfo(ComponentName requested) {
        if (!component().equals(requested)) return null;
        ServiceInfo info = new ServiceInfo();
        info.name = requested.getClassName();
        info.packageName = requested.getPackageName();
        info.processName = ActivityThread.currentProcessName();
        info.permission = "test.permission.BIND";
        info.applicationInfo = new ApplicationInfo();
        info.applicationInfo.uid = Process.myUid();
        return info;
    }

    public static PackageParser.Package manifest(D2Installation installation) {
        if (installation == null || !component().getPackageName().equals(installation.bundle())) {
            throw new AssertionError("fixture request is not for the installed service owner");
        }
        PackageParser.Package manifest = new PackageParser.Package();
        manifest.services.add(new PackageParser.Service(serviceInfo(component())));
        return manifest;
    }

    static D2UnixSocket hello(Kind kind, String component, String name, String kernelName, int uid, int pid,
            String action) throws IOException {
        var bytes = new ByteArrayOutputStream();
        try (var data = new DataOutputStream(bytes)) {
            data.writeByte(kind.ordinal());
            data.writeUTF(name);
            data.writeUTF(component);
            data.writeUTF(action);
        }
        return new D2UnixSocket(new Peer(uid, pid), kernelName,
                new D2Frame(D2Frame.HELLO, 0, 0, 0, bytes.toByteArray()));
    }

    static D2Channel openReceiver(String sender, int uid, int pid, String action) throws IOException {
        var owner = new App(ActivityThread.currentPackageName(), Process.myUid());
        String process = ActivityThread.currentProcessName();
        var endpoint = hello(Kind.RECEIVER, "dynamic", sender, sender, uid, pid, action);
        var runtime = D2RemoteServiceBindings.fixtureServices(owner, process);
        var channel = D2SocketTransport.accept(endpoint, owner, process, runtime);
        if (channel == null || !endpoint.ackPayloads.equals(List.of(""))) {
            throw new AssertionError("receiver endpoint did not publish");
        }
        return channel;
    }

    public static void service(String name, String kernelName, int uid, int pid, Runnable action) throws IOException {
        var owner = new App(ActivityThread.currentPackageName(), Process.myUid());
        String process = ActivityThread.currentProcessName();
        var socket = hello(Kind.SERVICE, component().flattenToShortString(), name, kernelName, uid, pid, "");
        var runtime = D2RemoteServiceBindings.fixtureServices(owner, process);
        serviceBinder = new Binder() {
            public boolean transact(int code, Parcel in, Parcel reply, int flags) {
                action.run();
                return true;
            }
        };
        try (var publisher = Executors.newSingleThreadExecutor()) {
            try {
                if (D2SocketTransport.accept(socket, owner, process, runtime, D2UnixSocket.handshakeDeadline(),
                        null, publisher) != null) {
                    throw new AssertionError("Service bypassed early publication");
                }
                try (var channel = socket.published.get(5, TimeUnit.SECONDS)) {
                    if (!socket.ackPayloads.equals(List.of("02", ""))) {
                        throw new AssertionError("incorrect Service acceptance or publication ACK: " + socket.ackPayloads);
                    }
                    activeService = socket;
                    channel.invoke();
                }
            } catch (TimeoutException | ExecutionException failure) {
                throw new IOException("Service publication did not complete", failure);
            } catch (InterruptedException failure) {
                Thread.currentThread().interrupt();
                throw new IOException("Service publication interrupted", failure);
            }
        } finally {
            socket.close();
            activeService = null;
            serviceBinder = null;
        }
    }

    public static void expirePeer() {
        if (activeService == null) throw new AssertionError("no active scoped peer");
        activeService.alive = false;
    }

    public static void deliver(String sender, int uid, int pid) throws IOException {
        try (var channel = openReceiver(sender, uid, pid, LaunchRequest.CHECKIN_COMPLETE)) {
            intent = new Intent(LaunchRequest.CHECKIN_COMPLETE, ActivityThread.currentPackageName());
            channel.invoke();
        } finally {
            intent = null;
        }
    }

    public static D2HandleTransport<IBinder> receiverLoopback() {
        return new D2HandleTransport<>() {
            public Registration register(Kind kind, Target target, EndpointFactory<IBinder> factory) throws IOException {
                return D2AndroidHandleTransport.runtime().register(kind, target, factory);
            }

            public Binding<IBinder> open(App caller, Kind kind, Target target, String action) throws IOException {
                if (kind != Kind.RECEIVER || !"dynamic".equals(target.component)) {
                    throw new AssertionError("not a live receiver dispatch");
                }
                D2Channel channel = openReceiver(caller.packageName, caller.uid, 10, action);
                IIntentReceiver.Stub proxy = new IIntentReceiver.Stub() {
                    @Override
                    public void performReceive(Intent frame, int code, String data, Bundle extras,
                            boolean ordered, boolean sticky, int user) throws RemoteException {
                        intent = frame;
                        try { channel.invoke(); }
                        catch (IOException failed) { throw new AssertionError("loopback dispatch failed", failed); }
                        finally { intent = null; }
                    }
                };
                return new Binding<>() {
                    public IBinder handle() { return proxy; }
                    public Peer peer() { return new Peer(target.owner.uid, 10); }
                    public boolean isAlive() { return channel.isAlive(); }
                    public void close() { channel.close(); }
                };
            }
        };
    }
}
