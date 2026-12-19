/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.broadcast;

import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.broadcast.ManifestProcessLauncher.*;

/** Contract-only trusted issuer fixture. The production executor is qualified separately. */
final class T149ManifestBroadcastExecutor {
    private static final CapabilityToken TOKEN=CapabilityToken.issueForExecutor();
    static LaunchRequest request(String action,boolean d2,boolean manifest,long issued,long deadline) {
        return LaunchRequest.issue(TOKEN,0,new App("owner",101),2000,"owner:receiver","owner/.Receiver",
                action,d2,manifest,issued,deadline);
    }
}

public final class T149LaunchContractTest {
    private static int checks;
    private static void check(boolean good,String name){checks++;if(!good)throw new AssertionError(name);}
    private static void denied(Runnable action,Class<? extends Throwable> type){
        checks++;try{action.run();}catch(Throwable e){if(type.isInstance(e))return;throw new AssertionError("Wrong rejection",e);}
        throw new AssertionError("Expected "+type.getName());
    }
    private static void current(LaunchRequest request,int user,int uid,long generation,String process,String component,
            boolean enabled,boolean d2,boolean manifest,long now){
        request.requireCurrent(user,new App("owner",uid),generation,process,component,enabled,d2,manifest,now);
    }
    public static void main(String[] ignored){
        LaunchRequest r=T149ManifestBroadcastExecutor.request(LaunchRequest.CHECKIN_COMPLETE,true,true,100,200);
        current(r,0,101,2000,"owner:receiver","owner/.Receiver",true,true,true,100);
        check(LaunchRequest.allowlisted(LaunchRequest.GSERVICES_CHANGED),"second exact action");
        check(!LaunchRequest.allowlisted("com.google.android.checkin.CHECKIN_COMPLETE.evil"),"no prefix action");
        denied(()->T149ManifestBroadcastExecutor.request("other",true,true,100,200),SecurityException.class);
        denied(()->T149ManifestBroadcastExecutor.request(LaunchRequest.CHECKIN_COMPLETE,false,true,100,200),SecurityException.class);
        denied(()->T149ManifestBroadcastExecutor.request(LaunchRequest.CHECKIN_COMPLETE,true,false,100,200),SecurityException.class);
        denied(()->T149ManifestBroadcastExecutor.request(LaunchRequest.CHECKIN_COMPLETE,true,true,100,30101),IllegalArgumentException.class);
        denied(()->T149ManifestBroadcastExecutor.request(LaunchRequest.CHECKIN_COMPLETE,true,true,100,100),IllegalArgumentException.class);
        denied(()->CapabilityToken.issueForExecutor(),SecurityException.class);
        denied(()->LaunchRequest.issue(null,0,new App("owner",101),2000,"owner:receiver","owner/.Receiver",
                LaunchRequest.CHECKIN_COMPLETE,true,true,100,200),SecurityException.class);
        denied(()->current(r,0,102,2000,"owner:receiver","owner/.Receiver",true,true,true,101),SecurityException.class);
        denied(()->current(r,1,101,2000,"owner:receiver","owner/.Receiver",true,true,true,101),SecurityException.class);
        denied(()->current(r,0,101,2001,"owner:receiver","owner/.Receiver",true,true,true,101),SecurityException.class);
        denied(()->current(r,0,101,2000,"other","owner/.Receiver",true,true,true,101),SecurityException.class);
        denied(()->current(r,0,101,2000,"owner:receiver","owner/.Other",true,true,true,101),SecurityException.class);
        denied(()->current(r,0,101,2000,"owner:receiver","owner/.Receiver",false,true,true,101),SecurityException.class);
        denied(()->current(r,0,101,2000,"owner:receiver","owner/.Receiver",true,false,true,101),SecurityException.class);
        denied(()->current(r,0,101,2000,"owner:receiver","owner/.Receiver",true,true,false,101),SecurityException.class);
        denied(()->current(r,0,101,2000,"owner:receiver","owner/.Receiver",true,true,true,99),SecurityException.class);
        denied(()->current(r,0,101,2000,"owner:receiver","owner/.Receiver",true,true,true,200),SecurityException.class);
        LaunchOutcome ready=LaunchOutcome.ready(State.ALREADY_RUNNING,r,new Peer(101,900));
        check(ready.peer.uid==101 && ready.state==State.ALREADY_RUNNING,"only attested matching UID accepted");
        denied(()->LaunchOutcome.ready(State.COLD_STARTED_READY,r,new Peer(102,900)),SecurityException.class);
        denied(()->LaunchOutcome.ready(State.REJECTED,r,new Peer(101,900)),IllegalArgumentException.class);
        denied(()->LaunchOutcome.failed(State.ALREADY_RUNNING,"no peer"),IllegalArgumentException.class);
        check(LaunchOutcome.failed(State.TIMED_OUT,"deadline").peer==null,"no peer on timeout");
        System.out.println("T149_LAUNCH_CONTRACT_PASS assertions="+checks);
    }
}
