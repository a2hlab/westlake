/*
 * Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0
 * Component visibility matching follows AOSP 17 AppsFilterUtils (Apache-2.0).
 * Uses the real modern AOSP parser; the legacy PackageParser drops <queries>.
 */
package adapter.packagemanager;

import android.app.ActivityThread;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.parsing.result.ParseResult;
import android.content.pm.parsing.result.ParseTypeImpl;
import android.content.res.TypedArray;
import android.permission.PermissionManager;
import com.android.internal.pm.parsing.pkg.PackageImpl;
import com.android.internal.pm.parsing.pkg.ParsedPackage;
import com.android.internal.pm.pkg.parsing.ParsingPackage;
import com.android.internal.pm.pkg.parsing.ParsingPackageUtils;
import com.android.internal.pm.pkg.component.ParsedMainComponent;
import com.android.internal.pm.pkg.component.ParsedIntentInfo;
import com.android.internal.pm.pkg.component.ParsedProvider;
import com.android.server.pm.pkg.AndroidPackage;
import java.io.File;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Set;
import java.util.StringTokenizer;

/** APK parsing is cached only across an identical actual BMS installation and configuration. */
final class GmsModernMetadata {
    private record CachedForeignPackage(AndroidPackage pkg, List<String> apkStamp) {}
    private static final LinkedHashMap<String,AndroidPackage> CACHE = new LinkedHashMap<>();
    private static final LinkedHashMap<String,CachedForeignPackage> FOREIGN_CACHE = new LinkedHashMap<>();
    private GmsModernMetadata() {}
    static AndroidPackage read(BmsInstallationIdentity identity) {
        return read(identity,()->identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName)));
    }
    static void verifySigningMatchesIdentity(android.content.pm.SigningDetails signing, BmsInstallationIdentity identity) {
        if (signing == null || !signing.hasSignatures()) {
            throw new SecurityException("APK signature verification failed");
        }
        android.content.pm.Signature[] sigs = signing.getSignatures();
        if (sigs == null || sigs.length != 1) {
            throw new SecurityException("APK signature count invalid");
        }
        try {
            byte[] digest = java.security.MessageDigest.getInstance("SHA-256").digest(sigs[0].toByteArray());
            StringBuilder hex = new StringBuilder(digest.length * 2);
            for (byte b : digest) hex.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
            if (!hex.toString().equals(identity.signerFingerprint)) {
                throw new SecurityException("APK signer does not match BMS identity");
            }
        } catch (java.security.NoSuchAlgorithmException impossible) {
            throw new IllegalStateException("SHA-256 unavailable", impossible);
        }
    }
    static List<String> apkClusterStamp(File target) {
        try {
            File canonicalTarget = target.getCanonicalFile();
            if (canonicalTarget.isFile()) {
                java.nio.file.Path p = canonicalTarget.toPath();
                java.nio.file.attribute.BasicFileAttributes attrs = java.nio.file.Files.readAttributes(
                        p, java.nio.file.attribute.BasicFileAttributes.class);
                if (!attrs.isRegularFile() || !java.nio.file.Files.isReadable(p)) {
                    throw new IllegalStateException("Committed APK member unreadable");
                }
                Object ctime = java.nio.file.Files.getAttribute(p, "unix:ctime");
                return Collections.singletonList(canonicalTarget.getName() + ":" + attrs.fileKey() + ":" + attrs.size()
                        + ":" + attrs.lastModifiedTime().toInstant() + ":" + ctime);
            }
            if (!canonicalTarget.isDirectory()) {
                throw new IllegalStateException("Committed APK target unavailable");
            }
            File[] siblings = canonicalTarget.listFiles((dir, name) -> name.endsWith(".apk"));
            if (siblings == null || siblings.length == 0) {
                throw new IllegalStateException("Cannot enumerate installed APK members");
            }
            java.util.Arrays.sort(siblings, java.util.Comparator.comparing(File::getName));
            List<String> stamps = new java.util.ArrayList<>(siblings.length);
            for (File apk : siblings) {
                File canonicalApk = apk.getCanonicalFile();
                if (!canonicalTarget.equals(canonicalApk.getParentFile()) || !canonicalApk.isFile()) {
                    throw new SecurityException("APK member escaped committed root");
                }
                java.nio.file.Path p = canonicalApk.toPath();
                java.nio.file.attribute.BasicFileAttributes attrs = java.nio.file.Files.readAttributes(
                        p, java.nio.file.attribute.BasicFileAttributes.class);
                if (!attrs.isRegularFile() || !java.nio.file.Files.isReadable(p)) {
                    throw new IllegalStateException("Committed APK member unreadable");
                }
                Object ctime = java.nio.file.Files.getAttribute(p, "unix:ctime");
                stamps.add(canonicalApk.getName() + ":" + attrs.fileKey() + ":" + attrs.size()
                        + ":" + attrs.lastModifiedTime().toInstant() + ":" + ctime);
            }
            return stamps;
        } catch (java.io.IOException failure) {
            throw new IllegalStateException("Committed APK cluster unreadable", failure);
        }
    }
    static AndroidPackage readPinnedForeign(BmsInstallationIdentity identity, long expectedVersionCode, Runnable requireCurrent) {
        final Context context = parsingContext();
        String pin = GmsPackageTrust.corePin(identity.packageName);
        if (pin == null || !pin.equals(identity.signerFingerprint)) {
            throw new SecurityException("Foreign core identity is not pinned");
        }
        File committed;
        try {
            committed = new File(identity.codePath).getCanonicalFile();
        } catch (java.io.IOException unknown) {
            throw new IllegalStateException("Committed APK path unverified", unknown);
        }
        File base = committedBase(identity);
        File parseTarget = committed.isDirectory() ? committed : base;
        String path = parseTarget.getAbsolutePath();
        requireCurrent.run();
        List<String> beforeStamp = apkClusterStamp(parseTarget);
        String cfgKey = String.valueOf(context.getResources().getConfiguration());
        int winIdx = cfgKey.indexOf(" winConfig={");
        if (winIdx >= 0) {
            int brace = cfgKey.indexOf('{', winIdx);
            int depth = 0, end = brace;
            for (; end < cfgKey.length(); end++) {
                char ch = cfgKey.charAt(end);
                if (ch == '{') depth++;
                else if (ch == '}' && --depth == 0) { end++; break; }
            }
            if (depth == 0) cfgKey = cfgKey.substring(0, winIdx) + cfgKey.substring(end);
        }
        cfgKey = cfgKey.replaceAll(" s\\.\\d+", "");
        String prefix = identity.leaseIdentity() + ":" + expectedVersionCode + ":" + path + ":";
        String key = prefix + cfgKey;
        android.content.pm.SigningDetails cachedSigning = null;
        synchronized (FOREIGN_CACHE) {
            CachedForeignPackage cached = FOREIGN_CACHE.get(key);
            if (cached != null) {
                if (beforeStamp.equals(cached.apkStamp())) return cached.pkg();
                FOREIGN_CACHE.remove(key);
            }
            for (java.util.Map.Entry<String, CachedForeignPackage> ent : FOREIGN_CACHE.entrySet()) {
                if (ent.getKey().startsWith(prefix) && beforeStamp.equals(ent.getValue().apkStamp())) {
                    android.content.pm.SigningDetails sd = ent.getValue().pkg().getSigningDetails();
                    if (sd != null && sd.hasSignatures()) {
                        cachedSigning = sd;
                        break;
                    }
                }
            }
        }
        PermissionManager permissions = context.getSystemService(PermissionManager.class);
        if (permissions == null) throw new IllegalStateException("Split permission service unavailable");
        ParsingPackageUtils.Callback callback = new ParsingPackageUtils.Callback() {
            public boolean hasFeature(String feature) { return context.getPackageManager().hasSystemFeature(feature); }
            public ParsingPackage startParsingPackage(String name, String basePath, String code, TypedArray attributes, boolean core) {
                return PackageImpl.forParsing(name, basePath, code, attributes, core, this);
            }
            public Set<String> getHiddenApiWhitelistedApps() { return Collections.emptySet(); }
            public Set<String> getInstallConstraintsAllowlist() { return Collections.emptySet(); }
        };
        ParsingPackageUtils parser = new ParsingPackageUtils(null, context.getResources().getDisplayMetrics(),
                permissions.getSplitPermissions(true), callback);
        ParseResult<ParsingPackage> parsed = parser.parsePackage(ParseTypeImpl.forParsingWithoutPlatformCompat(),
                parseTarget, 0);
        if (!parsed.isSuccess()) throw new IllegalStateException("Modern APK parse failed: " + parsed.getErrorMessage());
        ParsingPackage parsing = parsed.getResult();
        // Official Play Store (com.android.vending) omits android:forceQueryable in its manifest;
        // on Android GMS devices AOSP AppsFilterImpl makes it queryable via platform
        // config_forceQueryablePackages so GooglePlayServicesUtilLight.isGooglePlayServicesAvailable
        // succeeds for third-party GMS SDK apps without <queries><package android:name="com.android.vending"/>.
        // Only the cryptographically pinned Play Store (verified below by verifySigningMatchesIdentity
        // and apkClusterStamp) receives this flag; spoofed installs and unpinned GMS/GSF remain denied.
        try {
            if ("com.android.vending".equals(identity.packageName)
                    && pin != null && pin.equals(identity.signerFingerprint)) {
                parsing.getClass().getMethod("setForceQueryable", boolean.class)
                        .invoke(parsing, Boolean.TRUE);
            }
        } catch (Throwable ignored) {}
        // Official GMS APKs (e.g. 264032035) declare android:forceQueryable="true" (0x01010608) on
        // the root <manifest> tag, whereas AOSP 17 ParsingPackageUtils only parses
        // AndroidManifestApplication_forceQueryable on <application>. Honor an explicit
        // <manifest android:forceQueryable="true"> on the committed base APK before
        // verifySigningMatchesIdentity() and the post-parse apkClusterStamp() TOCTOU check.
        // Public-interface reflection keeps minimal host-test stubs independent of ApkAssets.
        try {
            Object fq = parsing.getClass().getMethod("isForceQueryable").invoke(parsing);
            if (!Boolean.TRUE.equals(fq)) {
                Class<?> apkAssetsCls = Class.forName("android.content.res.ApkAssets");
                Class<?> xmlCls = Class.forName("android.content.res.XmlResourceParser");
                Object assets = apkAssetsCls.getMethod("loadFromPath", String.class).invoke(null, base.getAbsolutePath());
                try {
                    Object xml = apkAssetsCls.getMethod("openXml", String.class).invoke(assets, "AndroidManifest.xml");
                    try {
                        java.lang.reflect.Method nextM = xmlCls.getMethod("next");
                        java.lang.reflect.Method depthM = xmlCls.getMethod("getDepth");
                        java.lang.reflect.Method nameM = xmlCls.getMethod("getName");
                        java.lang.reflect.Method countM = xmlCls.getMethod("getAttributeCount");
                        java.lang.reflect.Method resM = xmlCls.getMethod("getAttributeNameResource", int.class);
                        java.lang.reflect.Method boolM = xmlCls.getMethod("getAttributeBooleanValue", int.class, boolean.class);
                        int ev;
                        while ((ev = (Integer) nextM.invoke(xml)) != 1 /* END_DOCUMENT */) {
                            if (ev == 2 /* START_TAG */ && (Integer) depthM.invoke(xml) == 1
                                    && "manifest".equals(nameM.invoke(xml))) {
                                int n = (Integer) countM.invoke(xml);
                                for (int i = 0; i < n; i++) {
                                    if ((Integer) resM.invoke(xml, i) == 0x01010608 /* android:forceQueryable */) {
                                        if ((Boolean) boolM.invoke(xml, i, false)) {
                                            parsing.getClass().getMethod("setForceQueryable", boolean.class)
                                                    .invoke(parsing, Boolean.TRUE);
                                        }
                                        break;
                                    }
                                }
                                break;
                            }
                        }
                    } finally {
                        xmlCls.getMethod("close").invoke(xml);
                    }
                } finally {
                    apkAssetsCls.getMethod("close").invoke(assets);
                }
            }
        } catch (Throwable ignored) {}
        ParsedPackage result = parsing.hideAsParsed();
        if (!identity.packageName.equals(result.getPackageName())) throw new SecurityException("Parsed another package");
        if (Integer.toUnsignedLong((int) result.getLongVersionCode()) != expectedVersionCode) {
            throw new SecurityException("APK version does not match BMS identity");
        }
        android.content.pm.SigningDetails verifiedSigning;
        if (cachedSigning != null) {
            verifiedSigning = cachedSigning;
        } else {
            ParseResult<android.content.pm.SigningDetails> signing = ParsingPackageUtils.getSigningDetails(
                    ParseTypeImpl.forParsingWithoutPlatformCompat(), result, false);
            if (!signing.isSuccess() || !signing.getResult().hasSignatures()) throw new SecurityException("APK signature verification failed");
            verifiedSigning = signing.getResult();
        }
        verifySigningMatchesIdentity(verifiedSigning, identity);
        if (!beforeStamp.equals(apkClusterStamp(parseTarget))) throw new SecurityException("APK cluster changed during parse");
        result.setSigningDetails(verifiedSigning);
        result.hideAsFinal();
        requireCurrent.run();
        synchronized (FOREIGN_CACHE) {
            if (FOREIGN_CACHE.size() >= 128) FOREIGN_CACHE.clear();
            FOREIGN_CACHE.put(key, new CachedForeignPackage(result, beforeStamp));
        }
        return result;
    }

    /**
     * Mirrors AOSP's platform config_forceQueryablePackages entry for official Google Play Store
     * (com.android.vending), whose manifest omits android:forceQueryable while GMS SDK clients
     * (GooglePlayServicesUtilLight) require getPackageInfo("com.android.vending", GET_SIGNATURES)
     * without declaring a &lt;queries&gt; entry. Strictly gated on the pinned Play Store signer.
     */
    static boolean isPlatformForceQueryableCore(BmsInstallationIdentity identity) {
        if (identity == null || !"com.android.vending".equals(identity.packageName)) return false;
        String pin = GmsPackageTrust.corePin(identity.packageName);
        return pin != null && pin.equals(identity.signerFingerprint);
    }

    /**
     * Returns the single verified signing-certificate bytes for an already-verified foreign core
     * cluster in FOREIGN_CACHE when the live APK cluster stamp still matches byte-for-byte.
     * Avoids a redundant second 200+ MB SHA-256 pass in AndroidPackageResolver.parseAdmittedForeignCandidate
     * within the same process after readPinnedForeign(..., skipVerify=false) has just verified it.
     */
    static byte[] cachedVerifiedForeignSignerBytes(BmsInstallationIdentity identity, long expectedVersionCode) {
        if (identity == null || identity.codePath == null) return null;
        String pin = GmsPackageTrust.corePin(identity.packageName);
        if (pin == null || !pin.equals(identity.signerFingerprint)) return null;
        File committed;
        try {
            committed = new File(identity.codePath).getCanonicalFile();
        } catch (java.io.IOException unknown) {
            return null;
        }
        File base = committedBase(identity);
        File target = committed.isDirectory() ? committed : base;
        String path = target.getAbsolutePath();
        List<String> currentStamp;
        try {
            currentStamp = apkClusterStamp(target);
        } catch (RuntimeException unreadable) {
            return null;
        }
        String prefix = identity.leaseIdentity() + ":" + expectedVersionCode + ":" + path + ":";
        synchronized (FOREIGN_CACHE) {
            for (java.util.Map.Entry<String, CachedForeignPackage> ent : FOREIGN_CACHE.entrySet()) {
                if (ent.getKey().startsWith(prefix)) {
                    CachedForeignPackage cached = ent.getValue();
                    if (currentStamp.equals(cached.apkStamp())) {
                        android.content.pm.SigningDetails sd = cached.pkg().getSigningDetails();
                        if (sd != null && sd.hasSignatures()) {
                            android.content.pm.Signature[] sigs = sd.getSignatures();
                            if (sigs != null && sigs.length == 1) {
                                return sigs[0].toByteArray();
                            }
                        }
                    }
                }
            }
        }
        return null;
    }
    static AndroidPackage read(BmsInstallationIdentity identity,Runnable requireCurrent) {
        final Context context=parsingContext();
        requireCurrent.run();
        String cfgKey = String.valueOf(context.getResources().getConfiguration());
        int winIdx = cfgKey.indexOf(" winConfig={");
        if (winIdx >= 0) {
            int brace = cfgKey.indexOf('{', winIdx);
            int depth = 0, end = brace;
            for (; end < cfgKey.length(); end++) {
                char ch = cfgKey.charAt(end);
                if (ch == '{') depth++;
                else if (ch == '}' && --depth == 0) { end++; break; }
            }
            if (depth == 0) cfgKey = cfgKey.substring(0, winIdx) + cfgKey.substring(end);
        }
        int seqIdx = cfgKey.indexOf(" s.");
        while (seqIdx >= 0) {
            int seqEnd = seqIdx + 3;
            while (seqEnd < cfgKey.length() && cfgKey.charAt(seqEnd) >= '0' && cfgKey.charAt(seqEnd) <= '9') seqEnd++;
            if (seqEnd > seqIdx + 3) {
                cfgKey = cfgKey.substring(0, seqIdx) + cfgKey.substring(seqEnd);
                seqIdx = cfgKey.indexOf(" s.", seqIdx);
            } else {
                seqIdx = cfgKey.indexOf(" s.", seqEnd);
            }
        }
        String fastKey = identity.leaseIdentity() + "::" + cfgKey;
        synchronized (CACHE) {
            AndroidPackage cached = CACHE.get(fastKey);
            if (cached != null) return cached;
        }
        File base=committedBase(identity);
        String path=base.getAbsolutePath();
        String key=identity.leaseIdentity()+":"+path+":"+cfgKey;
        synchronized (CACHE) {
            AndroidPackage cached=CACHE.get(key);
            if(cached!=null){CACHE.put(fastKey,cached);return cached;}
        }
        String pkgPrefix = identity.packageName + ":";
        String leasePathPrefix = identity.leaseIdentity() + ":" + path + ":";
        String fastLeasePrefix = identity.leaseIdentity() + "::";
        boolean priorLeaseChanged = false;
        synchronized (CACHE) {
            for (String existingKey : CACHE.keySet()) {
                if (existingKey.startsWith(pkgPrefix)
                        && !existingKey.startsWith(leasePathPrefix)
                        && !existingKey.startsWith(fastLeasePrefix)) {
                    priorLeaseChanged = true;
                    break;
                }
            }
            if (priorLeaseChanged) {
                CACHE.keySet().removeIf(k -> k.startsWith(pkgPrefix) && !k.startsWith(leasePathPrefix));
            }
        }
        if (priorLeaseChanged) {
            AndroidPackageResolver.invalidate(identity.packageName);
        }
        PermissionManager permissions=context.getSystemService(PermissionManager.class);
        if(permissions==null)throw new IllegalStateException("Split permission service unavailable");
        ParsingPackageUtils.Callback callback=new ParsingPackageUtils.Callback() {
            public boolean hasFeature(String feature) {return context.getPackageManager().hasSystemFeature(feature);}
            public ParsingPackage startParsingPackage(String name,String basePath,String code,TypedArray attributes,boolean core) {
                return PackageImpl.forParsing(name,basePath,code,attributes,core,this);
            }
            // Archive parsing does not grant installer-only hidden API / install-constraint privileges.
            public Set<String> getHiddenApiWhitelistedApps(){return Collections.emptySet();}
            public Set<String> getInstallConstraintsAllowlist(){return Collections.emptySet();}
        };
        ParsingPackageUtils parser=new ParsingPackageUtils(null,context.getResources().getDisplayMetrics(),
                permissions.getSplitPermissions(true),callback);
        // AOSP's cluster parser validates the actual installed splits, dependencies and shared version.
        File parent=base.getParentFile();
        File[] siblings=parent==null?null:parent.listFiles((dir,name)->name.endsWith(".apk"));
        if(siblings==null)throw new IllegalStateException("Cannot enumerate installed APK members");
        File parseTarget=siblings.length>1?parent:base;
        java.util.function.Supplier<String> stampFn=()->{
            File[] list=siblings.length>1?parent.listFiles((dir,name)->name.endsWith(".apk")):new File[]{base};
            if(list==null||list.length==0)throw new IllegalStateException("Committed APK member unreadable");
            java.util.Arrays.sort(list,java.util.Comparator.comparing(File::getName));
            StringBuilder sb=new StringBuilder();
            for(File f:list)sb.append(f.getName()).append(':').append(f.length()).append(':').append(f.lastModified()).append(';');
            return sb.toString();
        };
        String beforeStamp=stampFn.get();
        ParseResult<ParsingPackage> parsed=parser.parsePackage(ParseTypeImpl.forParsingWithoutPlatformCompat(),
                parseTarget,0);
        if(!parsed.isSuccess())throw new IllegalStateException("Modern APK parse failed: "+parsed.getErrorMessage());
        ParsedPackage result=parsed.getResult().hideAsParsed();
        if(!identity.packageName.equals(result.getPackageName()))throw new SecurityException("Parsed another package");
        // Committed bundles in BMS storage already passed install-time signature verification and
        // signerFingerprint persistence; avoid re-hashing gigabytes of third-party APK payloads on
        // the UI thread during core catalogue scans while still extracting and requiring certificates.
        // readPinnedForeign() retains full skipVerify=false verification against core pins.
        ParseResult<android.content.pm.SigningDetails> signing=ParsingPackageUtils.getSigningDetails(
                ParseTypeImpl.forParsingWithoutPlatformCompat(),result,true);
        if(!signing.isSuccess() || !signing.getResult().hasSignatures())throw new SecurityException("APK signature verification failed");
        if(!beforeStamp.equals(stampFn.get()))throw new SecurityException("APK cluster changed during parse");
        result.setSigningDetails(signing.getResult());
        result.hideAsFinal();
        requireCurrent.run();
        synchronized(CACHE){if(CACHE.size()>=1024)CACHE.clear();CACHE.put(key,result);CACHE.put(fastKey,result);}
        return result;
    }
    static Context parsingContext() {
        Context available=ActivityThread.currentApplication();
        if(available==null){ActivityThread thread=ActivityThread.currentActivityThread();if(thread!=null)available=thread.getSystemContext();}
        if(available==null)throw new IllegalStateException("Metadata parsing context unavailable");
        return available;
    }
    static File committedBase(BmsInstallationIdentity identity) {
        try {
            File committed=new File(identity.codePath).getCanonicalFile();
            if(committed.isFile()&&committed.getName().endsWith(".apk"))return committed;
            File[] apks=committed.listFiles((dir,name)->name.endsWith(".apk"));
            if(apks==null||apks.length==0)throw new IllegalStateException("Committed APK members unavailable");
            File base=null;
            for(File apk:apks){
                File actual=apk.getCanonicalFile();
                if(!committed.equals(actual.getParentFile())||!actual.isFile())throw new SecurityException("APK member escaped committed root");
                if("base.apk".equals(actual.getName()))base=actual;
            }
            if(base!=null)return base;
            if(apks.length==1)return apks[0].getCanonicalFile();
            throw new IllegalStateException("No unambiguous committed base APK");
        }catch(java.io.IOException unknown){throw new IllegalStateException("Committed APK path unverified",unknown);}
    }
    static void invalidate(){synchronized(CACHE){CACHE.clear();}synchronized(FOREIGN_CACHE){FOREIGN_CACHE.clear();}}

    static boolean componentsMatch(AndroidPackage querying,AndroidPackage target,Set<String> protectedBroadcasts) {
        for(Intent intent:querying.getQueriesIntents()){
            if(matches(intent,target.getServices(),null)||matches(intent,target.getActivities(),null)
                    ||matches(intent,target.getProviders(),null)
                    ||matches(intent,target.getReceivers(),protectedBroadcasts))return true;
        }
        for(ParsedProvider provider:target.getProviders()){
            if(!provider.isExported()||provider.getAuthority()==null)continue;
            StringTokenizer tokens=new StringTokenizer(provider.getAuthority(),";");
            while(tokens.hasMoreTokens())if(querying.getQueriesProviders().contains(tokens.nextToken()))return true;
        }
        return false;
    }
    private static boolean matches(Intent intent,List<? extends ParsedMainComponent> components,
            Set<String> protectedBroadcasts) {
        for(ParsedMainComponent component:components){
            if(!component.isExported())continue;
            for(ParsedIntentInfo info:component.getIntents()){
                IntentFilter filter=info.getIntentFilter();
                if(filter.match(intent.getAction(),intent.getType(),intent.getScheme(),intent.getData(),
                        intent.getCategories(),"GmsVisibility",true,protectedBroadcasts)>0)return true;
            }
        }
        return false;
    }
}
