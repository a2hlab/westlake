package m402;

import adapter.packagemanager.PackageManagerAdapter;
import android.os.Process;
import android.os.SystemProperties;
import org.json.JSONArray;
import org.json.JSONObject;

/** Runs inside the product ART runtime after production bridge initialization. */
public final class UidProbe {
    private static final String[] PACKAGES = {
        "com.google.android.gsf", "com.google.android.gms", "com.android.vending"
    };

    public static void main(String[] args) throws Exception {
        PackageManagerAdapter pm = PackageManagerAdapter.getInstance();
        JSONObject result = new JSONObject();
        JSONObject packageUids = new JSONObject();
        JSONObject packagesForUid = new JSONObject();
        result.put("callerUid", Process.myUid());
        SystemProperties.Handle d2 = SystemProperties.find("persist.oh.adapter.gms_d2");
        result.put("d2Property", d2 == null ? JSONObject.NULL : d2.get());
        for (String name : PACKAGES) {
            packageUids.put(name, pm.getPackageUid(name, 0L, Process.myUid() / 200000));
        }
        int sharedUid = pm.getUidForSharedUser("com.google.uid.shared");
        result.put("sharedUid", sharedUid);
        for (String name : PACKAGES) {
            int uid = packageUids.getInt(name);
            if (uid >= 0) putMembers(pm, packagesForUid, uid);
        }
        if (sharedUid >= 0) putMembers(pm, packagesForUid, sharedUid);
        for (String uid : args) putMembers(pm, packagesForUid, Integer.parseInt(uid));
        result.put("packageUids", packageUids);
        result.put("packagesForUid", packagesForUid);
        System.out.println("M402_UID " + result);
    }

    private static void putMembers(PackageManagerAdapter pm, JSONObject result, int uid)
            throws Exception {
        String[] members = pm.getPackagesForUid(uid);
        result.put(String.valueOf(uid), members == null ? JSONObject.NULL : new JSONArray(members));
    }

    private UidProbe() {}
}
