// android.health.connect.HealthConnectManager -- mainline stub (B.16/B.18 scan_bcp_class_gap.py) with the AOSP 17
// health permission helpers that the framework itself calls (R-ADP-072).
//
// AppOpsManager.permissionToOp / permissionToOpCode (frameworks/base android-17.0.0_r1
// core/java/android/app/AppOpsManager.java :9195 / :3879, in framework.jar) call
// HealthConnectManager.isHealthPermission for every permission without a fixed app op.  The empty stub had no such
// method: NoSuchMethodError in any app that maps a permission to its op (Alipay, GAPS-INDEX r4b).
//
// Source: packages/modules/HealthFitness android-17.0.0_r1
//   framework/java/android/health/connect/HealthConnectManager.java
//     HEALTH_PERMISSION_PREFIX :678, isHealthPermission :2763, getHealthPermissions :2782,
//     resetHealthPermissionsCache :2822
//   framework/java/android/health/connect/HealthPermissions.java
//     HEALTH_PERMISSION_GROUP :123, isValidHealthPermission :2103, isPermissionEnabled :2110
// The code is PR #16's (task/37, d4c0ac72..72c517df) without its HealthFitness Flags binding: the permission group
// android.permission-group.HEALTH is declared only by the Health Connect module's permission APK
// (apk/ManageHealthPermissionsManifest.xml), which this device does not have.  getPermissionGroupInfo then throws
// NameNotFoundException (IPermissionManager answers null, ApplicationPackageManager throws), and AOSP's own
// fallback answers: no health permissions, isHealthPermission false.
//
// [PARTIAL] HealthPermissions.isPermissionEnabled reads HealthFitness aconfig flags, which live in the absent
// module: a permission gated by one of them counts as disabled (logged once).  Reached only when some package
// declares the HEALTH group; the Flags input of PR #16 / task #39 replaces moduleFlag.
package android.health.connect;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.PermissionGroupInfo;
import android.content.pm.PermissionInfo;
import android.util.Log;

import java.util.Collections;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

public class HealthConnectManager {
    private static final String TAG = "HealthConnectManager";
    private static final String HEALTH_PERMISSION_PREFIX = "android.permission.health.";
    private static final String HEALTH_PERMISSION_GROUP = "android.permission-group.HEALTH";

    private static volatile Set<String> sHealthPermissions;
    private static final AtomicBoolean sFlagPartialLogged = new AtomicBoolean();

    public HealthConnectManager() {}

    /** Returns {@code true} if the given permission protects access to health connect data. */
    public static boolean isHealthPermission(Context context, final String permission) {
        if (!permission.startsWith(HEALTH_PERMISSION_PREFIX)) {
            return false;
        }
        return getHealthPermissions(context).contains(permission);
    }

    /**
     * The immutable set of health permissions defined within the module and belonging to the HEALTH group; empty
     * when the group or its package is not found.
     */
    public static Set<String> getHealthPermissions(Context context) {
        if (sHealthPermissions != null) {
            return sHealthPermissions;
        }

        PackageInfo packageInfo;
        try {
            final PackageManager pm = context.getApplicationContext().getPackageManager();
            final PermissionGroupInfo permGroupInfo =
                    pm.getPermissionGroupInfo(HEALTH_PERMISSION_GROUP, /* flags= */ 0);
            packageInfo =
                    pm.getPackageInfo(
                            permGroupInfo.packageName,
                            PackageManager.PackageInfoFlags.of(PackageManager.GET_PERMISSIONS));
        } catch (PackageManager.NameNotFoundException ex) {
            Log.e(TAG, "Health permission group or HC package not found", ex);
            Set<String> result = Collections.emptySet();
            sHealthPermissions = result;
            return result;
        }

        Set<String> permissions = new HashSet<>();
        for (PermissionInfo perm : packageInfo.permissions) {
            if (isValidHealthPermission(perm)) {
                permissions.add(perm.name);
            }
        }
        Set<String> result = Collections.unmodifiableSet(permissions);
        sHealthPermissions = result;
        return result;
    }

    /** Allow tests to reset the cached Set of Health Connect permissions. */
    public static void resetHealthPermissionsCache() {
        sHealthPermissions = null;
    }

    /** HealthPermissions.isValidHealthPermission. */
    static boolean isValidHealthPermission(PermissionInfo permissionInfo) {
        return HEALTH_PERMISSION_GROUP.equals(permissionInfo.group)
                && isPermissionEnabled(permissionInfo.name);
    }

    /** HealthPermissions.isPermissionEnabled: the flag-gated permissions, every other one enabled. */
    static boolean isPermissionEnabled(String permission) {
        return switch (permission) {
            case "android.permission.health.READ_ALCOHOL_CONSUMPTION",
                    "android.permission.health.WRITE_ALCOHOL_CONSUMPTION"
                    -> moduleFlag("alcohol_consumption", permission);
            case "android.permission.health.READ_NICOTINE_INTAKE",
                    "android.permission.health.WRITE_NICOTINE_INTAKE"
                    -> moduleFlag("smoking", permission);
            case "android.permission.health.READ_SYMPTOM_ABDOMINAL_PAIN",
                    "android.permission.health.READ_SYMPTOM_ACNE",
                    "android.permission.health.READ_SYMPTOM_BACK_PAIN",
                    "android.permission.health.READ_SYMPTOM_BLOATING",
                    "android.permission.health.READ_SYMPTOM_BRAIN_FOG",
                    "android.permission.health.READ_SYMPTOM_BREAST_TENDERNESS",
                    "android.permission.health.READ_SYMPTOM_BRITTLE_NAILS",
                    "android.permission.health.READ_SYMPTOM_BURNING_MOUTH",
                    "android.permission.health.READ_SYMPTOM_CHEST_PAIN",
                    "android.permission.health.READ_SYMPTOM_CHEST_TIGHTNESS",
                    "android.permission.health.READ_SYMPTOM_CHILLS",
                    "android.permission.health.READ_SYMPTOM_CONSTIPATION",
                    "android.permission.health.READ_SYMPTOM_COUGH",
                    "android.permission.health.READ_SYMPTOM_CRAMPS",
                    "android.permission.health.READ_SYMPTOM_CRAVINGS",
                    "android.permission.health.READ_SYMPTOM_DEHYDRATION",
                    "android.permission.health.READ_SYMPTOM_DIARRHEA",
                    "android.permission.health.READ_SYMPTOM_DIFFICULTY_SWALLOWING",
                    "android.permission.health.READ_SYMPTOM_DIZZINESS",
                    "android.permission.health.READ_SYMPTOM_DRY_SKIN",
                    "android.permission.health.READ_SYMPTOM_EARACHES",
                    "android.permission.health.READ_SYMPTOM_FATIGUE",
                    "android.permission.health.READ_SYMPTOM_FEVER",
                    "android.permission.health.READ_SYMPTOM_GENERALIZED_BODY_ACHE",
                    "android.permission.health.READ_SYMPTOM_HAIR_LOSS",
                    "android.permission.health.READ_SYMPTOM_HEADACHE",
                    "android.permission.health.READ_SYMPTOM_HEARTBURN",
                    "android.permission.health.READ_SYMPTOM_HEART_PALPITATIONS",
                    "android.permission.health.READ_SYMPTOM_HOT_FLASHES",
                    "android.permission.health.READ_SYMPTOM_INSOMNIA",
                    "android.permission.health.READ_SYMPTOM_JOINT_PAIN",
                    "android.permission.health.READ_SYMPTOM_JOINT_STIFFNESS",
                    "android.permission.health.READ_SYMPTOM_LOSS_OF_APPETITE",
                    "android.permission.health.READ_SYMPTOM_LOSS_OF_CONSCIOUSNESS",
                    "android.permission.health.READ_SYMPTOM_LOWER_BACK_PAIN",
                    "android.permission.health.READ_SYMPTOM_MEMORY_LAPSE",
                    "android.permission.health.READ_SYMPTOM_MOOD_CHANGE",
                    "android.permission.health.READ_SYMPTOM_MUSCLE_PAIN",
                    "android.permission.health.READ_SYMPTOM_NAUSEA",
                    "android.permission.health.READ_SYMPTOM_NIGHT_SWEATS",
                    "android.permission.health.READ_SYMPTOM_PELVIC_PAIN",
                    "android.permission.health.READ_SYMPTOM_RAPID_POUNDING_OR_FLUTTERING_HEARTBEAT",
                    "android.permission.health.READ_SYMPTOM_REDUCED_CAPACITY_FOR_EXERCISE",
                    "android.permission.health.READ_SYMPTOM_RUNNY_NOSE",
                    "android.permission.health.READ_SYMPTOM_SHORTNESS_OF_BREATH",
                    "android.permission.health.READ_SYMPTOM_SKIPPED_HEARTBEAT",
                    "android.permission.health.READ_SYMPTOM_SLEEPINESS",
                    "android.permission.health.READ_SYMPTOM_SLEEP_CHANGES",
                    "android.permission.health.READ_SYMPTOM_SNEEZING",
                    "android.permission.health.READ_SYMPTOM_SNORE",
                    "android.permission.health.READ_SYMPTOM_SORE_THROAT",
                    "android.permission.health.READ_SYMPTOM_STOMACH_ACHE",
                    "android.permission.health.READ_SYMPTOM_STUFFY_NOSE",
                    "android.permission.health.READ_SYMPTOM_UNEXPLAINED_WEIGHT_CHANGES",
                    "android.permission.health.READ_SYMPTOM_VAGINAL_DRYNESS",
                    "android.permission.health.READ_SYMPTOM_VAGINAL_ITCHINESS",
                    "android.permission.health.READ_SYMPTOM_VOMITING",
                    "android.permission.health.READ_SYMPTOM_WATER_RETENTION",
                    "android.permission.health.READ_SYMPTOM_WHEEZING",
                    "android.permission.health.WRITE_SYMPTOM_ABDOMINAL_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_ACNE",
                    "android.permission.health.WRITE_SYMPTOM_BACK_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_BLOATING",
                    "android.permission.health.WRITE_SYMPTOM_BRAIN_FOG",
                    "android.permission.health.WRITE_SYMPTOM_BREAST_TENDERNESS",
                    "android.permission.health.WRITE_SYMPTOM_BRITTLE_NAILS",
                    "android.permission.health.WRITE_SYMPTOM_BURNING_MOUTH",
                    "android.permission.health.WRITE_SYMPTOM_CHEST_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_CHEST_TIGHTNESS",
                    "android.permission.health.WRITE_SYMPTOM_CHILLS",
                    "android.permission.health.WRITE_SYMPTOM_CONSTIPATION",
                    "android.permission.health.WRITE_SYMPTOM_COUGH",
                    "android.permission.health.WRITE_SYMPTOM_CRAMPS",
                    "android.permission.health.WRITE_SYMPTOM_CRAVINGS",
                    "android.permission.health.WRITE_SYMPTOM_DEHYDRATION",
                    "android.permission.health.WRITE_SYMPTOM_DIARRHEA",
                    "android.permission.health.WRITE_SYMPTOM_DIFFICULTY_SWALLOWING",
                    "android.permission.health.WRITE_SYMPTOM_DIZZINESS",
                    "android.permission.health.WRITE_SYMPTOM_DRY_SKIN",
                    "android.permission.health.WRITE_SYMPTOM_EARACHES",
                    "android.permission.health.WRITE_SYMPTOM_FATIGUE",
                    "android.permission.health.WRITE_SYMPTOM_FEVER",
                    "android.permission.health.WRITE_SYMPTOM_GENERALIZED_BODY_ACHE",
                    "android.permission.health.WRITE_SYMPTOM_HAIR_LOSS",
                    "android.permission.health.WRITE_SYMPTOM_HEADACHE",
                    "android.permission.health.WRITE_SYMPTOM_HEARTBURN",
                    "android.permission.health.WRITE_SYMPTOM_HEART_PALPITATIONS",
                    "android.permission.health.WRITE_SYMPTOM_HOT_FLASHES",
                    "android.permission.health.WRITE_SYMPTOM_INSOMNIA",
                    "android.permission.health.WRITE_SYMPTOM_JOINT_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_JOINT_STIFFNESS",
                    "android.permission.health.WRITE_SYMPTOM_LOSS_OF_APPETITE",
                    "android.permission.health.WRITE_SYMPTOM_LOSS_OF_CONSCIOUSNESS",
                    "android.permission.health.WRITE_SYMPTOM_LOWER_BACK_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_MEMORY_LAPSE",
                    "android.permission.health.WRITE_SYMPTOM_MOOD_CHANGE",
                    "android.permission.health.WRITE_SYMPTOM_MUSCLE_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_NAUSEA",
                    "android.permission.health.WRITE_SYMPTOM_NIGHT_SWEATS",
                    "android.permission.health.WRITE_SYMPTOM_PELVIC_PAIN",
                    "android.permission.health.WRITE_SYMPTOM_RAPID_POUNDING_OR_FLUTTERING_HEARTBEAT",
                    "android.permission.health.WRITE_SYMPTOM_REDUCED_CAPACITY_FOR_EXERCISE",
                    "android.permission.health.WRITE_SYMPTOM_RUNNY_NOSE",
                    "android.permission.health.WRITE_SYMPTOM_SHORTNESS_OF_BREATH",
                    "android.permission.health.WRITE_SYMPTOM_SKIPPED_HEARTBEAT",
                    "android.permission.health.WRITE_SYMPTOM_SLEEPINESS",
                    "android.permission.health.WRITE_SYMPTOM_SLEEP_CHANGES",
                    "android.permission.health.WRITE_SYMPTOM_SNEEZING",
                    "android.permission.health.WRITE_SYMPTOM_SNORE",
                    "android.permission.health.WRITE_SYMPTOM_SORE_THROAT",
                    "android.permission.health.WRITE_SYMPTOM_STOMACH_ACHE",
                    "android.permission.health.WRITE_SYMPTOM_STUFFY_NOSE",
                    "android.permission.health.WRITE_SYMPTOM_UNEXPLAINED_WEIGHT_CHANGES",
                    "android.permission.health.WRITE_SYMPTOM_VAGINAL_DRYNESS",
                    "android.permission.health.WRITE_SYMPTOM_VAGINAL_ITCHINESS",
                    "android.permission.health.WRITE_SYMPTOM_VOMITING",
                    "android.permission.health.WRITE_SYMPTOM_WATER_RETENTION",
                    "android.permission.health.WRITE_SYMPTOM_WHEEZING"
                    -> moduleFlag("symptoms", permission);
            case "android.permission.health.READ_MEDICAL_DATA_DEVICES" -> moduleFlag("device_resource", permission);
            case "android.permission.health.READ_MENSTRUAL_CYCLE_PHASE",
                    "android.permission.health.WRITE_MENSTRUAL_CYCLE_PHASE"
                    -> moduleFlag("cycle_phases_flag", permission);
            case "android.permission.health.WRITE_DEVICE_UDI" -> moduleFlag("device_udi", permission);
            default -> true;
        };
    }

    /** A HealthFitness aconfig flag: not readable without the module, so off ([PARTIAL], logged once). */
    private static boolean moduleFlag(String flag, String permission) {
        if (sFlagPartialLogged.compareAndSet(false, true)) {
            Log.w(TAG, "[PARTIAL] R-ADP-072 HealthFitness flag " + flag + " absent (no Health Connect module): "
                    + permission + " and the other flag-gated health permissions disabled");
        }
        return false;
    }
}
