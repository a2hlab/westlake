/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;
import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.core.GmsM403Flags;
import adapter.core.GmsM403Runtime;
import adapter.packagemanager.GmsManifestDirectory;
import android.os.IBinder;
import android.os.SystemClock;
import java.io.IOException;
import adapter.broadcast.ManifestProcessLauncher.*;

/** Existing OH start route, then authenticated RECEIVER readiness; no new IPC transport. */
public final class AndroidManifestProcessLauncher implements ManifestProcessLauncher {
    public static String key(String component){return "manifest:"+component;}
    static D2ServiceRouter.Target target(GmsManifestDirectory.Record record){
        return new D2ServiceRouter.Target(record.receiver.owner,key(record.receiver.component),record.receiver.process,record.info.exported,record.info.permission);
    }
    public static void current(LaunchRequest request){
        GmsM403Runtime.Session sender=GmsM403Runtime.session();sender.requireCurrent();
        if(android.os.Binder.getCallingUid()!=android.os.Process.myUid()||request.targetApp.uid!=sender.identity.uid
                ||request.userId!=sender.user)throw new SecurityException("T149 initiating owner/user unverified");
        GmsManifestDirectory.Record record=GmsManifestDirectory.exact(request.receiverComponent,request.allowlistedAction);
        request.requireCurrent(record.receiver.user,record.receiver.owner,record.receiver.generation,record.receiver.process,record.receiver.component,
                record.receiver.enabled,GmsM403Flags.d2(),GmsM403Flags.manifestReceivers(),SystemClock.elapsedRealtime());
    }
    private static D2ServiceRouter.Peer ready(LaunchRequest request)throws IOException{
        current(request);GmsManifestDirectory.Record record=GmsManifestDirectory.exact(request.receiverComponent,request.allowlistedAction);
        D2ServiceRouter.App caller=new D2ServiceRouter.App(GmsM403Runtime.principal().packageName,GmsM403Runtime.principal().uid);
        try(D2HandleTransport.Binding<IBinder> binding=GmsM403Runtime.transport().open(caller,D2HandleTransport.Kind.RECEIVER,target(record),request.allowlistedAction)){
            current(request);if(binding==null||!binding.isAlive()||binding.handle()==null)throw new IOException("Receiver endpoint not ready");
            D2ServiceRouter.requireOwner(binding.peer(),target(record));return binding.peer();
        }
    }
    public LaunchOutcome ensureProcessStarted(LaunchRequest request)throws IOException{
        current(request);
        try{return LaunchOutcome.ready(State.ALREADY_RUNNING,request,ready(request));}
        catch(IOException notReady){current(request);}
        // Readiness failure is not evidence that a process is absent. No approved headless backend exists.
        return LaunchOutcome.failed(State.LAUNCH_FAILED,"OH headless process-start backend unavailable");
    }
}
