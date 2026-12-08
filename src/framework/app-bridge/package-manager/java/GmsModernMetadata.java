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
    private static final LinkedHashMap<String,AndroidPackage> CACHE = new LinkedHashMap<>();
    private GmsModernMetadata() {}
    static AndroidPackage read(BmsInstallationIdentity identity) {
        return read(identity,()->identity.requireSame(PackageManagerAdapter.d2InstalledIdentity(identity.packageName)));
    }
    static AndroidPackage read(BmsInstallationIdentity identity,Runnable requireCurrent) {
        final Context context=parsingContext();
        String path=committedBase(identity).getAbsolutePath();
        requireCurrent.run();
        String key=identity.leaseIdentity()+":"+path+":"+context.getResources().getConfiguration();
        synchronized (CACHE) {
            AndroidPackage cached=CACHE.get(key);
            if(cached!=null)return cached;
        }
        AndroidPackageResolver.invalidate(identity.packageName);
        PermissionManager permissions=context.getSystemService(PermissionManager.class);
        if(permissions==null)throw new IllegalStateException("Split permission service unavailable");
        ParsingPackageUtils.Callback callback=new ParsingPackageUtils.Callback() {
            public boolean hasFeature(String feature) {return context.getPackageManager().hasSystemFeature(feature);}
            public ParsingPackage startParsingPackage(String name,String base,String code,TypedArray attributes,boolean core) {
                return PackageImpl.forParsing(name,base,code,attributes,core,this);
            }
            // Archive parsing does not grant installer-only hidden API / install-constraint privileges.
            public Set<String> getHiddenApiWhitelistedApps(){return Collections.emptySet();}
            public Set<String> getInstallConstraintsAllowlist(){return Collections.emptySet();}
        };
        ParsingPackageUtils parser=new ParsingPackageUtils(null,context.getResources().getDisplayMetrics(),
                permissions.getSplitPermissions(true),callback);
        File base=new File(path);
        // AOSP's cluster parser validates the actual installed splits, dependencies and shared version.
        File parent=base.getParentFile();
        File[] siblings=parent==null?null:parent.listFiles((dir,name)->name.endsWith(".apk"));
        if(siblings==null)throw new IllegalStateException("Cannot enumerate installed APK members");
        ParseResult<ParsingPackage> parsed=parser.parsePackage(ParseTypeImpl.forParsingWithoutPlatformCompat(),
                siblings.length>1?parent:base,0);
        if(!parsed.isSuccess())throw new IllegalStateException("Modern APK parse failed: "+parsed.getErrorMessage());
        ParsedPackage result=parsed.getResult().hideAsParsed();
        if(!identity.packageName.equals(result.getPackageName()))throw new SecurityException("Parsed another package");
        ParseResult<android.content.pm.SigningDetails> signing=ParsingPackageUtils.getSigningDetails(
                ParseTypeImpl.forParsingWithoutPlatformCompat(),result,false);
        if(!signing.isSuccess() || !signing.getResult().hasSignatures())throw new SecurityException("APK signature verification failed");
        result.setSigningDetails(signing.getResult());
        result.hideAsFinal();
        requireCurrent.run();
        synchronized(CACHE){if(CACHE.size()>=128)CACHE.clear();CACHE.put(key,result);}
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
    static void invalidate(){synchronized(CACHE){CACHE.clear();}}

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
