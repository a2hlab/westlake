/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
import adapter.activity.D2HandleTransport;
import adapter.activity.D2ServiceRouter;
import adapter.activity.D2ServiceRouter.App;
import adapter.activity.D2ServiceRouter.Peer;
import adapter.activity.D2ServiceRouter.Target;
import adapter.contentprovider.D2ProviderClient;
import java.io.IOException;

public final class GmsProviderLeaseTest {
    private static int checks;
    private static void check(boolean value, String message) {
        checks++;
        if (!value) throw new AssertionError(message);
    }
    private interface Operation { void run() throws Exception; }
    private static void fails(Operation operation, Class<? extends Exception> kind) throws Exception {
        try { operation.run(); throw new AssertionError("Expected " + kind.getName()); }
        catch (Exception failure) { check(kind.isInstance(failure), "wrong failure " + failure); }
    }
    private static final App caller = new App("client", 101);
    private static final App owner = new App("owner", 101);
    private static final Target target = new Target(owner, "authority", "owner:provider", true, null);
    private static final class Transport implements D2HandleTransport<String> {
        int opens, closes; boolean alive=true, handle=true, wrongPeer, invalidateOnOpen, throwAlive, throwClose;
        Catalogue catalogue;
        @Override public Binding<String> open(App resolvedCaller, Kind kind, Target resolved, String action) {
            check(resolvedCaller == caller && resolved == target && kind == Kind.PROVIDER
                    && action.equals("authority"), "exact caller, target and provider contract");
            opens++;
            if (invalidateOnOpen) catalogue.current=false;
            return new Binding<String>() {
                public String handle() { return handle ? "real fake-session handle" : null; }
                public Peer peer() { return new Peer(wrongPeer ? 303 : owner.uid, 909); }
                public boolean isAlive() { if (throwAlive) throw new IllegalStateException("transport error"); return alive; }
                public void close() { closes++; if (throwClose) throw new IllegalStateException("close unknown"); }
            };
        }
        @Override public Registration register(Kind kind, Target target, EndpointFactory<String> factory) {
            throw new AssertionError("client must not register a second transport");
        }
    }
    private static final class Catalogue implements D2ProviderClient.Catalogue {
        boolean current=true, absent, denied, noCaller;
        D2ProviderClient.Resolved resolved = new D2ProviderClient.Resolved(target,"authority","actual-install-identity",true);
        public App caller() { if (noCaller) throw new SecurityException("caller generation changed"); return caller; }
        public D2ProviderClient.Resolved resolve(String authority) {
            if (denied) throw new SecurityException("provider read permission denied");
            return absent ? null : resolved;
        }
        public boolean isCurrent(D2ProviderClient.Resolved value) { return current && value == resolved; }
    }
    private static final class Fixture {
        final Transport transport = new Transport();
        final Catalogue catalogue = new Catalogue();
        final D2ProviderClient<String> client = new D2ProviderClient<>(transport,catalogue);
        Fixture() { transport.catalogue=catalogue; }
    }
    public static void main(String[] ignored) throws Exception {
        Fixture a=new Fixture(); D2ProviderClient<String>.Lease lease=a.client.acquire("authority");
        check(lease.handle().equals("real fake-session handle"),"admitted session used");
        check(lease.provider()==a.catalogue.resolved,"installation retained");
        lease.close(); lease.close(); check(a.transport.closes==1,"close exactly once");
        fails(lease::handle,IOException.class); check(a.transport.closes==1,"closed lease not revived");
        a=new Fixture(); final Fixture foreign=a;
        Target otherUid=new Target(new App("foreign",202),"authority","foreign:provider",true,null);
        a.catalogue.resolved=new D2ProviderClient.Resolved(otherUid,"authority","foreign-install",true);
        fails(()->foreign.client.acquire("authority"),SecurityException.class);
        check(a.transport.opens==0,"cross-UID denied before transport open without B3");
        a=new Fixture(); a.catalogue.absent=true; final Fixture absent=a;
        fails(()->absent.client.acquire("authority"),IOException.class); check(a.transport.opens==0,"unresolved never sent");
        a=new Fixture(); a.catalogue.resolved=new D2ProviderClient.Resolved(target,"authority","actual-install-identity",false); final Fixture disabled=a;
        fails(()->disabled.client.acquire("authority"),SecurityException.class); check(a.transport.opens==0,"disabled target never bound");
        a=new Fixture(); a.catalogue.denied=true; final Fixture denied=a;
        fails(()->denied.client.acquire("authority"),SecurityException.class); check(a.transport.opens==0,"denied never sent");
        a=new Fixture(); a.catalogue.noCaller=true; final Fixture callerChanged=a;
        fails(()->callerChanged.client.acquire("authority"),SecurityException.class); check(a.transport.opens==0,"stale caller never sent");
        a=new Fixture(); a.catalogue.current=false; final Fixture stale=a;
        fails(()->stale.client.acquire("authority"),SecurityException.class); check(a.transport.opens==0,"stale provider never sent");
        a=new Fixture(); a.transport.invalidateOnOpen=true; final Fixture racing=a;
        fails(()->racing.client.acquire("authority"),IOException.class); check(a.transport.closes==1,"changed installation closes opened binding");
        a=new Fixture(); a.transport.wrongPeer=true; final Fixture impostor=a;
        fails(()->impostor.client.acquire("authority"),SecurityException.class); check(a.transport.closes==1,"wrong peer closes binding");
        a=new Fixture(); a.transport.alive=false; final Fixture dead=a;
        fails(()->dead.client.acquire("authority"),IOException.class); check(a.transport.closes==1,"dead binding closes");
        a=new Fixture(); a.transport.handle=false; final Fixture empty=a;
        fails(()->empty.client.acquire("authority"),IOException.class); check(a.transport.closes==1,"missing handle closes");
        a=new Fixture(); lease=a.client.acquire("authority"); a.catalogue.current=false;
        fails(lease::handle,IOException.class); check(a.transport.closes==1,"use rechecks generation");
        a=new Fixture(); lease=a.client.acquire("authority"); a.transport.wrongPeer=true;
        fails(lease::handle,SecurityException.class); check(a.transport.closes==1,"use rechecks real peer");
        a=new Fixture(); lease=a.client.acquire("authority"); a.transport.throwAlive=true;
        fails(lease::handle,IllegalStateException.class); check(a.transport.closes==1,"observation failure closes binding");
        a=new Fixture(); lease=a.client.acquire("authority"); a.transport.throwClose=true;
        fails(lease::close,IllegalStateException.class); fails(lease::handle,IOException.class);
        a.transport.throwClose=false; lease.close(); check(a.transport.closes==2,"failed close retains cleanup ownership, handle remains denied");
        System.out.println("GMS_PROVIDER_LEASE_PASS assertions="+checks);
    }
}
