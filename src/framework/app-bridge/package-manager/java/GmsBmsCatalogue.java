/* Copyright (C) 2026 Nanhai+ contributors. SPDX-License-Identifier: Apache-2.0 */
package adapter.packagemanager;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** An uncached complete result. Failed/partial responses never become an empty installed-package set. */
final class GmsBmsCatalogue {
    static final class Entry {
        final BmsInstallationIdentity identity;
        final boolean enabled;
        final long versionCode;
        final String fingerprint;
        Entry(BmsInstallationIdentity identity, boolean enabled, long versionCode, String fingerprint) {
            this.identity=identity;this.enabled=enabled;this.versionCode=versionCode;this.fingerprint=fingerprint;
        }
    }
    private final Map<String,Entry> entries;
    private final BmsInstallationIdentity self;
    private GmsBmsCatalogue(BmsInstallationIdentity self, Map<String,Entry> entries) {
        this.self=self;this.entries=Collections.unmodifiableMap(entries);
    }
    static GmsBmsCatalogue current() {
        return current(adapter.core.GmsM403Flags.anyEnabled());
    }
    static GmsBmsCatalogue current(boolean m403Enabled) {
        BmsInstallationIdentity self=adapter.core.GmsM403Runtime.principal(m403Enabled);
        GmsBmsCatalogue snapshot=parse(PackageManagerAdapter.gmsBundleCatalogue(self.packageName),self);
        self.requireSame(PackageManagerAdapter.d2InstalledIdentity(self.packageName));
        return snapshot;
    }
    private record ParsedMemo(String raw, BmsInstallationIdentity self, GmsBmsCatalogue snapshot) {}
    private static volatile ParsedMemo sLastParsed;
    static GmsBmsCatalogue parse(String raw,BmsInstallationIdentity self) {
        if(raw==null||raw.isEmpty()||raw.length()>16*1024*1024)throw new IllegalStateException("UNKNOWN_BMS_CATALOGUE");
        ParsedMemo memo=sLastParsed;
        if(memo!=null&&self!=null&&memo.raw().equals(raw)&&memo.self().equals(self))return memo.snapshot();
        try {
            JSONObject envelope=new JSONObject(raw);
            if(!"COMPLETE_CATALOGUE".equals(envelope.get("status")))throw new IllegalStateException("UNKNOWN_BMS_CATALOGUE");
            JSONArray array=envelope.getJSONArray("packages");
            if(array.length()==0||array.length()>8192)throw new IllegalStateException("UNKNOWN_BMS_CATALOGUE");
            Map<String,Entry> entries=new LinkedHashMap<>();
            for(int i=0;i<array.length();i++) {
                JSONObject row=array.getJSONObject(i);
                long rawUid=number(row,"uid");
                if(rawUid<0||rawUid>Integer.MAX_VALUE||rawUid/200000!=self.uid/200000)throw new IllegalStateException("Invalid catalogue user/UID");
                Object enabled=row.get("enabled");if(!(enabled instanceof Boolean))throw new IllegalStateException("Missing enabled state");
                BmsInstallationIdentity identity=new BmsInstallationIdentity(text(row,"name"),(int)rawUid,
                        number(row,"installTime"),number(row,"updateTime"),text(row,"codePath"),text(row,"fingerprint"));
                long version=number(row,"versionCode");if(version<0)throw new IllegalStateException("Invalid version");
                Entry entry=new Entry(identity,(Boolean)enabled,version,text(row,"fingerprint"));
                if(entries.put(identity.packageName,entry)!=null)throw new IllegalStateException("Duplicate catalogue package");
            }
            Entry own=entries.get(self.packageName);
            if(own==null)throw new IllegalStateException("Catalogue missing self");
            self.requireSame(own.identity);
            GmsBmsCatalogue snapshot=new GmsBmsCatalogue(self,entries);
            sLastParsed=new ParsedMemo(raw,self,snapshot);
            return snapshot;
        } catch(JSONException invalid) {throw new IllegalStateException("UNKNOWN_BMS_CATALOGUE",invalid);}
    }
    private static String text(JSONObject object,String key)throws JSONException {
        Object value=object.get(key);if(!(value instanceof String))throw new IllegalStateException("Invalid catalogue text");return (String)value;
    }
    private static long number(JSONObject object,String key)throws JSONException {
        Object value=object.get(key);
        if(!(value instanceof Integer)&&!(value instanceof Long))throw new IllegalStateException("Invalid catalogue integer");
        return ((Number)value).longValue();
    }
    Entry get(String name){return entries.get(name);}

    /** The complete snapshot and the live V9 record must prove the same enabled generation. */
    boolean verifiedEnabledInstallation(PackageManagerAdapter.D2Installation installed) {
        Entry entry = get(installed.bundle());
        return entry != null && entry.enabled && entry.identity.uid == installed.uid()
                && entry.identity.installTime == installed.installTime()
                && entry.identity.updateTime == installed.updateTime()
                && entry.identity.codePath.equals(installed.codePath())
                && entry.versionCode == installed.version()
                && entry.fingerprint.equals(installed.fingerprint());
    }

    List<Entry> all(){return Collections.unmodifiableList(new ArrayList<>(entries.values()));}
    void requireCurrent(){self.requireSame(PackageManagerAdapter.d2InstalledIdentity(self.packageName));}
}
