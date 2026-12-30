package adapter.packagemanager;

/** Current BMS/verified-installer signer and installation evidence; never a name-only grant. */
public final class GmsPackageTrust {
    private GmsPackageTrust() {}
    public static BmsInstallationIdentity currentIdentity(String name) {
        return currentIdentity(name, adapter.core.GmsM403Flags.anyEnabled());
    }
    public static BmsInstallationIdentity currentIdentity(String name, boolean m403Enabled) {
        GmsBmsCatalogue.Entry entry=GmsBmsCatalogue.current(m403Enabled).get(name);
        if(entry==null)throw new IllegalStateException("Installation absent from complete catalogue");
        return entry.identity;
    }
    static String corePin(String name) {
        return "com.google.android.gms".equals(name)?"5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402":
                ("com.google.android.gsf".equals(name)||"com.android.vending".equals(name))?"7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053":null;
    }
    private static final ThreadLocal<GmsBmsCatalogue[]> PROVIDER_BRACKET = new ThreadLocal<>();
    public static boolean signedCore(String name,int uid,boolean m403Enabled) {
        String pin=corePin(name);
        if(pin==null)return false;
        GmsBmsCatalogue[] bracket=PROVIDER_BRACKET.get();
        GmsBmsCatalogue.Entry first=(bracket!=null?bracket[0]:GmsBmsCatalogue.current(m403Enabled)).get(name);
        if(first==null||!first.enabled||first.identity.uid!=uid||!pin.equals(first.fingerprint))return false;
        if(bracket==null)first.identity.requireSame(currentIdentity(name,m403Enabled));
        GmsBmsCatalogue.Entry last=(bracket!=null?bracket[1]:GmsBmsCatalogue.current(m403Enabled)).get(name);
        return last!=null&&last.enabled&&first.identity.equals(last.identity)&&pin.equals(last.fingerprint);
    }
    public static boolean signedCore(String name,int uid) {
        return signedCore(name, uid, adapter.core.GmsM403Flags.anyEnabled());
    }
    public static boolean provider(BmsInstallationIdentity caller,BmsInstallationIdentity owner,boolean exported) {
        boolean m403=adapter.core.GmsM403Flags.anyEnabled();
        GmsBmsCatalogue before=GmsBmsCatalogue.current(m403);
        GmsBmsCatalogue.Entry cBefore=before.get(caller.packageName);
        if(cBefore==null)throw new IllegalStateException("Installation absent from complete catalogue");
        caller.requireSame(cBefore.identity);
        GmsBmsCatalogue.Entry oBefore=before.get(owner.packageName);
        if(oBefore==null)throw new IllegalStateException("Installation absent from complete catalogue");
        owner.requireSame(oBefore.identity);
        GmsBmsCatalogue after=GmsBmsCatalogue.current(m403);
        GmsBmsCatalogue[] prev=PROVIDER_BRACKET.get();
        PROVIDER_BRACKET.set(new GmsBmsCatalogue[]{before,after});
        try {
            boolean allowed=exported&&caller.uid/200000==owner.uid/200000&&signedCore(caller.packageName,caller.uid,m403)&&signedCore(owner.packageName,owner.uid,m403);
            GmsBmsCatalogue.Entry cAfter=after.get(caller.packageName);
            if(cAfter==null)throw new IllegalStateException("Installation absent from complete catalogue");
            caller.requireSame(cAfter.identity);
            GmsBmsCatalogue.Entry oAfter=after.get(owner.packageName);
            if(oAfter==null)throw new IllegalStateException("Installation absent from complete catalogue");
            owner.requireSame(oAfter.identity);
            return allowed;
        } finally {
            if(prev==null)PROVIDER_BRACKET.remove(); else PROVIDER_BRACKET.set(prev);
        }
    }
    /**
     * Narrow, fail-closed public admission for official GMS's manifest-public, zero-permission,
     * {@code visibleToInstantApps=true} providers hosted in the pinned GMS process:
     * <ul>
     *   <li>{@code com.google.android.gms.chimera} / {@code com.google.android.chimera}
     *       ({@code GmsModuleProvider}, Dynamite/Cronet module loading);</li>
     *   <li>{@code com.google.android.gms.fonts}
     *       ({@code FontsProvider}, AndroidX downloadable fonts);</li>
     *   <li>{@code com.google.android.gms.auth.accounts}
     *       ({@code AccountContentProvider}, caller-UID-authenticated account/Spatula facade).</li>
     * </ul>
     * Triad package names are explicitly excluded here so spoofed Triad packages can never bypass
     * {@link #provider(BmsInstallationIdentity, BmsInstallationIdentity, boolean)}.
     */
    public static boolean isPublicGmsChimeraAuthority(String authority) {
        return "com.google.android.gms.chimera".equals(authority)
                || "com.google.android.chimera".equals(authority)
                || "com.google.android.gms.fonts".equals(authority)
                || "com.google.android.gms.auth.accounts".equals(authority);
    }
    public static boolean publicGmsChimeraProvider(String authority, BmsInstallationIdentity caller,
            BmsInstallationIdentity owner, String providerPackage, boolean exported,
            boolean unprotected, boolean completeCatalogue) {
        if (caller == null || owner == null || providerPackage == null
                || !isPublicGmsChimeraAuthority(authority)
                || !"com.google.android.gms".equals(owner.packageName)
                || !"com.google.android.gms".equals(providerPackage)
                || !exported || !unprotected
                || caller.uid / 200000 != owner.uid / 200000
                || corePin(caller.packageName) != null) {
            return false;
        }
        String gmsPin = corePin("com.google.android.gms");
        if (completeCatalogue) {
            boolean m403 = adapter.core.GmsM403Flags.anyEnabled();
            GmsBmsCatalogue before = GmsBmsCatalogue.current(m403);
            GmsBmsCatalogue.Entry callerBefore = before.get(caller.packageName);
            if (callerBefore == null) throw new IllegalStateException("Installation absent from complete catalogue");
            caller.requireSame(callerBefore.identity);
            GmsBmsCatalogue.Entry ownerBefore = before.get(owner.packageName);
            if (ownerBefore == null) throw new IllegalStateException("Installation absent from complete catalogue");
            owner.requireSame(ownerBefore.identity);
            GmsBmsCatalogue after = GmsBmsCatalogue.current(m403);
            GmsBmsCatalogue.Entry callerEntry = after.get(caller.packageName);
            GmsBmsCatalogue[] prev = PROVIDER_BRACKET.get();
            PROVIDER_BRACKET.set(new GmsBmsCatalogue[]{before, after});
            try {
            boolean allowed = callerEntry != null && callerEntry.enabled
                    && callerBefore.enabled == callerEntry.enabled
                    && callerEntry.identity.uid == caller.uid
                    && callerEntry.fingerprint != null && !callerEntry.fingerprint.isEmpty()
                    && signedCore("com.google.android.gms", owner.uid, m403);
                if (callerEntry == null) throw new IllegalStateException("Installation absent from complete catalogue");
                caller.requireSame(callerEntry.identity);
                GmsBmsCatalogue.Entry ownerAfter = after.get(owner.packageName);
                if (ownerAfter == null) throw new IllegalStateException("Installation absent from complete catalogue");
                owner.requireSame(ownerAfter.identity);
                return allowed;
            } finally {
                if (prev == null) PROVIDER_BRACKET.remove(); else PROVIDER_BRACKET.set(prev);
            }
        }
        return caller.signerFingerprint != null && !caller.signerFingerprint.isEmpty()
                && gmsPin != null && gmsPin.equals(owner.signerFingerprint);
    }
    public static boolean ownerQueryCaller() {
        if(!adapter.core.GmsM403Flags.visibility())return false;
        try {
            int uid=android.os.Binder.getCallingUid();
            String name=adapter.activity.D2OperationPermission.hasOperationScope()?adapter.activity.D2OperationPermission.authenticatedPackage():
                    uid==android.os.Process.myUid()&&android.os.Binder.getCallingPid()==android.os.Process.myPid()?adapter.core.GmsM403Runtime.principal().packageName:null;
            return ("com.google.android.gms".equals(name)||"com.android.vending".equals(name))&&signedCore(name,uid);
        }catch(RuntimeException unknown){return false;}
    }
}
