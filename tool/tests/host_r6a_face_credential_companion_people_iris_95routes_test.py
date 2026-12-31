#!/usr/bin/env python3
# host-suite: darwin-safe
"""Host unit + mutation test for Round r6a:
  5 new Route B AOSP 17 service adapters (90 -> 95 verified routes):
    - face (FaceLogic + FaceServiceAdapter)
    - iris (IrisLogic + IrisServiceAdapter)
    - credential (CredentialLogic + CredentialManagerAdapter)
    - companiondevice (CompanionDeviceLogic + CompanionDeviceManagerAdapter)
    - people (PeopleLogic + PeopleManagerAdapter)
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
AB = ROOT / "src" / "framework" / "app-bridge"

FILES = {
    "face_logic": AB / "biometrics" / "java" / "FaceLogic.java",
    "face_adp": AB / "biometrics" / "java" / "FaceServiceAdapter.java",
    "iris_logic": AB / "biometrics" / "java" / "IrisLogic.java",
    "iris_adp": AB / "biometrics" / "java" / "IrisServiceAdapter.java",
    "cred_logic": AB / "credentials" / "java" / "CredentialLogic.java",
    "cred_adp": AB / "credentials" / "java" / "CredentialManagerAdapter.java",
    "cdm_logic": AB / "companion" / "java" / "CompanionDeviceLogic.java",
    "cdm_adp": AB / "companion" / "java" / "CompanionDeviceManagerAdapter.java",
    "people_logic": AB / "people" / "java" / "PeopleLogic.java",
    "people_adp": AB / "people" / "java" / "PeopleManagerAdapter.java",
    "osm": AB / "core" / "java" / "OHServiceManager.java",
}

JAVA_DRIVER = r"""
import adapter.biometrics.FaceLogic;
import adapter.biometrics.IrisLogic;
import adapter.companion.CompanionDeviceLogic;
import adapter.credentials.CredentialLogic;
import adapter.people.PeopleLogic;

import java.util.List;

public class R6aHostDriver {
    private static int passed = 0;
    private static int failed = 0;

    private static void check(String name, boolean cond) {
        if (cond) passed++;
        else { failed++; System.out.println("FAIL: " + name); }
    }

    private static void checkThrows(String name, Class<? extends Throwable> cls, Runnable r) {
        try {
            r.run();
            failed++;
            System.out.println("FAIL (no throw): " + name);
        } catch (Throwable t) {
            if (cls.isInstance(t)) passed++;
            else { failed++; System.out.println("FAIL (wrong throw " + t + "): " + name); }
        }
    }

    public static void main(String[] args) {
        // 1. FaceLogic
        check("face_no_hw", !FaceLogic.isHardwareDetected());
        check("face_no_enrolled", !FaceLogic.hasEnrolledFaces());
        check("face_lockout_none", FaceLogic.lockoutModeForUser() == 0);
        check("face_auth_id_zero", FaceLogic.authenticatorId() == 0L);
        check("face_err_hw_unavail", FaceLogic.ERROR_HW_UNAVAILABLE == 1);
        check("face_invalid_op_id", FaceLogic.INVALID_OP_ID == -1L);
        FaceLogic.checkOwnUser(0, 0);
        FaceLogic.checkOwnPackage("com.app", "com.app");
        FaceLogic.checkOwnPackage(null, "com.app");
        passed += 3;
        checkThrows("face_cross_user", SecurityException.class,
                () -> FaceLogic.checkOwnUser(10, 0));
        checkThrows("face_cross_pkg", SecurityException.class,
                () -> FaceLogic.checkOwnPackage("com.evil", "com.app"));

        // 2. IrisLogic
        check("iris_no_hw", !IrisLogic.isHardwareDetected());
        check("iris_cannot_register", !IrisLogic.canRegisterAuthenticators());

        // 3. CredentialLogic
        check("cred_disabled", !CredentialLogic.isServiceEnabled());
        check("cred_no_provider", !CredentialLogic.isEnabledCredentialProviderService());
        check("cred_err_no_cred",
                "android.credentials.GetCredentialException.TYPE_NO_CREDENTIAL"
                        .equals(CredentialLogic.ERR_NO_CREDENTIAL));
        check("cred_err_no_create",
                "android.credentials.CreateCredentialException.TYPE_NO_CREATE_OPTIONS"
                        .equals(CredentialLogic.ERR_NO_CREATE_OPTIONS));
        CredentialLogic.checkOwnPackage("com.app", "com.app");
        CredentialLogic.checkOwnPackage("", "com.app");
        passed += 2;
        checkThrows("cred_cross_pkg", SecurityException.class,
                () -> CredentialLogic.checkOwnPackage("com.evil", "com.app"));

        // 4. CompanionDeviceLogic
        check("cdm_no_notif_access", !CompanionDeviceLogic.hasNotificationAccess());
        check("cdm_no_wifi_assoc", !CompanionDeviceLogic.isDeviceAssociatedForWifiConnection());
        check("cdm_no_pair_noprompt", !CompanionDeviceLogic.canPairWithoutPrompt());
        check("cdm_not_bound", !CompanionDeviceLogic.isCompanionApplicationBound());
        check("cdm_no_perm_consent", !CompanionDeviceLogic.isPermissionTransferUserConsented());
        check("cdm_no_transport", !CompanionDeviceLogic.isSystemDataTransportAttached());
        check("cdm_not_present", !CompanionDeviceLogic.isDevicePresent());
        check("cdm_err_code", CompanionDeviceLogic.RESULT_INTERNAL_ERROR == 3);
        CompanionDeviceLogic.checkOwnUser(0, 0);
        CompanionDeviceLogic.checkOwnPackage("com.app", "com.app");
        passed += 2;
        checkThrows("cdm_cross_user", SecurityException.class,
                () -> CompanionDeviceLogic.checkOwnUser(11, 0));
        checkThrows("cdm_cross_pkg", SecurityException.class,
                () -> CompanionDeviceLogic.checkOwnPackage("com.evil", "com.app"));

        // 5. PeopleLogic (bounded LRU own-user/own-pkg status store)
        PeopleLogic<String> pl = new PeopleLogic<>();
        PeopleLogic.checkOwnUser(0, 0);
        PeopleLogic.checkOwnPackage("com.app", "com.app");
        passed += 2;
        checkThrows("people_cross_user", SecurityException.class,
                () -> PeopleLogic.checkOwnUser(10, 0));
        checkThrows("people_cross_pkg", SecurityException.class,
                () -> PeopleLogic.checkOwnPackage("com.evil", "com.app"));

        check("people_initial_empty", pl.getStatuses("com.app", 0, "c1").isEmpty());
        pl.addOrUpdateStatus("com.app", 0, "c1", "s1", "avail");
        pl.addOrUpdateStatus("com.app", 0, "c1", "s2", "busy");
        List<String> got = pl.getStatuses("com.app", 0, "c1");
        check("people_roundtrip_size", got.size() == 2);
        check("people_isolated_pkg", pl.getStatuses("com.other", 0, "c1").isEmpty());
        check("people_isolated_user", pl.getStatuses("com.app", 1, "c1").isEmpty());
        pl.clearStatus("com.app", 0, "c1", "s1");
        check("people_clear_one", pl.getStatuses("com.app", 0, "c1").size() == 1);
        pl.clearStatuses("com.app", 0, "c1");
        check("people_clear_all", pl.getStatuses("com.app", 0, "c1").isEmpty() && pl.conversationCount() == 0);

        // Per-conversation status cap
        for (int i = 0; i < PeopleLogic.MAX_STATUSES_PER_CONV + 10; i++) {
            pl.addOrUpdateStatus("com.app", 0, "cap", "st_" + i, "val_" + i);
        }
        check("people_status_cap",
                pl.getStatuses("com.app", 0, "cap").size() == PeopleLogic.MAX_STATUSES_PER_CONV);

        // Global conversation LRU cap
        for (int i = 0; i < PeopleLogic.MAX_CONVERSATIONS + 20; i++) {
            pl.addOrUpdateStatus("com.app", 0, "conv_" + i, "s0", "v");
        }
        check("people_conv_cap", pl.conversationCount() == PeopleLogic.MAX_CONVERSATIONS);

        System.out.println("JAVA_SUMMARY passed=" + passed + " failed=" + failed);
        if (failed > 0) System.exit(1);
    }
}
"""


def find_tools():
    javac = shutil.which("javac")
    java = shutil.which("java")
    if not (javac and java):
        for cand in (
            Path("/build/aosp17/prebuilts/jdk/jdk21/linux-x86/bin"),
            Path("/usr/lib/jvm/java-21-openjdk-amd64/bin"),
            Path("/usr/lib/jvm/java-17-openjdk-amd64/bin"),
        ):
            if (cand / "javac").is_file() and (cand / "java").is_file():
                javac, java = str(cand / "javac"), str(cand / "java")
                break
    if not (javac and java):
        raise RuntimeError(f"missing host tool: javac={javac} java={java}")
    return javac, java


def run_suite(texts: dict[str, str], run_java: bool = True) -> tuple[int, int, list[str]]:
    passed = 0
    fails: list[str] = []

    def check(name: str, cond: bool):
        nonlocal passed
        if cond:
            passed += 1
        else:
            fails.append(name)

    osm = texts["osm"]
    fa = texts["face_adp"]
    ia = texts["iris_adp"]
    ca = texts["cred_adp"]
    da = texts["cdm_adp"]
    pa = texts["people_adp"]

    # A. OHServiceManager 90 -> 95 routes + STUB_NULL preserved
    check("osm_face", '\n            case "face":' in osm and 'getAdapterBinder("adapter.biometrics.FaceServiceAdapter")' in osm)
    check("osm_iris", '\n            case "iris":' in osm and 'getAdapterBinder("adapter.biometrics.IrisServiceAdapter")' in osm)
    check("osm_credential", '\n            case "credential":' in osm and 'getAdapterBinder("adapter.credentials.CredentialManagerAdapter")' in osm)
    check("osm_companiondevice", '\n            case "companiondevice":' in osm and 'getAdapterBinder("adapter.companion.CompanionDeviceManagerAdapter")' in osm)
    check("osm_people", '\n            case "people":' in osm and 'getAdapterBinder("adapter.people.PeopleManagerAdapter")' in osm)
    check("osm_stub_null_preserved",
          '\n            case "network_management":' in osm
          and '\n            case "content_capture":' in osm
          and '\n            case "game":' in osm)

    # B. Adapter contracts (non-blocking immediate callbacks, PFD cleanup, fail-closed privileged APIs)
    check("face_auth_replies_error",
          fa.count("receiver.onError(FaceLogic.ERROR_HW_UNAVAILABLE, 0);") == 2)
    check("face_create_test_denied", 'throw denySystemOnly("createTestSession");' in fa)
    check("face_enroll_denied", 'throw denySystemOnly("enroll");' in fa)
    check("iris_register_denied",
          'if (!IrisLogic.canRegisterAuthenticators()) {' in ia
          and 'throw new SecurityException("IrisService.registerAuthenticators requires system privilege");' in ia)
    check("cred_get_replies_error",
          "callback.onError(CredentialLogic.ERR_NO_CREDENTIAL, CredentialLogic.ERR_MSG_UNAVAILABLE);" in ca)
    check("cred_prepare_replies_error",
          "prepareGetCredentialCallback.onError(\n                    CredentialLogic.ERR_NO_CREDENTIAL, CredentialLogic.ERR_MSG_UNAVAILABLE);" in ca)
    check("cred_create_replies_error",
          "callback.onError(\n                    CredentialLogic.ERR_NO_CREATE_OPTIONS, CredentialLogic.ERR_MSG_UNAVAILABLE);" in ca)
    check("cred_clear_replies_success", "callback.onSuccess();" in ca)
    check("cred_set_providers_denied", 'throw denySystemOnly("setEnabledProviders");' in ca)
    check("cdm_associate_replies_fail",
          "callback.onFailure(\n                    CompanionDeviceLogic.RESULT_INTERNAL_ERROR,\n                    CompanionDeviceLogic.ERR_MSG_UNAVAILABLE);" in da)
    check("cdm_transfer_replies_error",
          "callback.onError(CompanionDeviceLogic.ERR_MSG_UNAVAILABLE);" in da)
    check("cdm_attach_closes_pfd",
          "closeQuietly(fd);\n        throw denySystemOnly(\"attachSystemDataTransport\");" in da)
    check("cdm_create_assoc_denied", 'throw denySystemOnly("createAssociation");' in da)
    check("people_get_conv_denied", 'throw denySystemOnly("getConversation");' in pa)
    check("people_recent_denied", 'throw denySystemOnly("getRecentConversations");' in pa)
    check("people_listener_denied", 'throw denySystemOnly("registerConversationListener");' in pa)

    if run_java:
        javac, java = find_tools()
        with tempfile.TemporaryDirectory(prefix="r6a_java_") as td:
            td_p = Path(td)
            src_files = []
            for key in ("face_logic", "iris_logic", "cred_logic", "cdm_logic", "people_logic"):
                txt = texts[key]
                m = re.search(r"^\s*package\s+([\w.]+)\s*;", txt, re.M)
                pkg_dir = td_p / Path(*m.group(1).split("."))
                pkg_dir.mkdir(parents=True, exist_ok=True)
                jf = pkg_dir / FILES[key].name
                jf.write_text(txt, encoding="utf-8")
                src_files.append(str(jf))
            drv = td_p / "R6aHostDriver.java"
            drv.write_text(JAVA_DRIVER, encoding="utf-8")
            src_files.append(str(drv))
            c = subprocess.run([javac, "-d", str(td_p)] + src_files, capture_output=True, text=True)
            if c.returncode != 0:
                fails.append("java_compile: " + (c.stderr or c.stdout).strip()[:240])
                return passed, len(fails), fails
            r = subprocess.run([java, "-cp", str(td_p), "R6aHostDriver"], capture_output=True, text=True)
            m = re.search(r"JAVA_SUMMARY passed=(\d+) failed=(\d+)", r.stdout)
            if not m or r.returncode != 0:
                fails.append("java_run: " + (r.stdout + r.stderr).strip()[:240])
                return passed, len(fails), fails
            passed += int(m.group(1))
            if int(m.group(2)) > 0:
                fails.append(f"java_failed={m.group(2)}")

    return passed, len(fails), fails


MUTATIONS = [
    # FaceLogic (JVM killed)
    ("M01_face_hw_true", "face_logic",
     "public static boolean isHardwareDetected() {\n        return false;",
     "public static boolean isHardwareDetected() {\n        return true;"),
    ("M02_face_enrolled_true", "face_logic",
     "public static boolean hasEnrolledFaces() {\n        return false;",
     "public static boolean hasEnrolledFaces() {\n        return true;"),
    ("M03_face_cross_user_allow", "face_logic",
     "if (requestedUserId != callingUserId) {",
     "if (false && requestedUserId != callingUserId) {"),
    ("M04_face_cross_pkg_allow", "face_logic",
     "if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {",
     "if (false && callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {"),
    # IrisLogic (JVM killed)
    ("M05_iris_hw_true", "iris_logic",
     "public static boolean isHardwareDetected() {\n        return false;",
     "public static boolean isHardwareDetected() {\n        return true;"),
    ("M06_iris_can_register_true", "iris_logic",
     "public static boolean canRegisterAuthenticators() {\n        return false;",
     "public static boolean canRegisterAuthenticators() {\n        return true;"),
    # CredentialLogic (JVM killed)
    ("M07_cred_enabled_true", "cred_logic",
     "public static boolean isServiceEnabled() {\n        return false;",
     "public static boolean isServiceEnabled() {\n        return true;"),
    ("M08_cred_provider_true", "cred_logic",
     "public static boolean isEnabledCredentialProviderService() {\n        return false;",
     "public static boolean isEnabledCredentialProviderService() {\n        return true;"),
    ("M09_cred_wrong_err_type", "cred_logic",
     '"android.credentials.GetCredentialException.TYPE_NO_CREDENTIAL"',
     '"android.credentials.GetCredentialException.TYPE_UNKNOWN"'),
    ("M10_cred_cross_pkg_allow", "cred_logic",
     "if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {",
     "if (false && callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {"),
    # CompanionDeviceLogic (JVM killed)
    ("M11_cdm_notif_true", "cdm_logic",
     "public static boolean hasNotificationAccess() {\n        return false;",
     "public static boolean hasNotificationAccess() {\n        return true;"),
    ("M12_cdm_pair_noprompt_true", "cdm_logic",
     "public static boolean canPairWithoutPrompt() {\n        return false;",
     "public static boolean canPairWithoutPrompt() {\n        return true;"),
    ("M13_cdm_present_true", "cdm_logic",
     "public static boolean isDevicePresent() {\n        return false;",
     "public static boolean isDevicePresent() {\n        return true;"),
    ("M14_cdm_cross_user_allow", "cdm_logic",
     "if (requestedUserId != callingUserId) {",
     "if (false && requestedUserId != callingUserId) {"),
    ("M15_cdm_cross_pkg_allow", "cdm_logic",
     "if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {",
     "if (false && callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {"),
    # PeopleLogic (JVM killed)
    ("M16_people_cross_user_allow", "people_logic",
     "if (requestedUserId != callingUserId) {",
     "if (false && requestedUserId != callingUserId) {"),
    ("M17_people_cross_pkg_allow", "people_logic",
     "if (callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {",
     "if (false && callingPkg != null && !callingPkg.isEmpty() && !callingPkg.equals(requestedPkg)) {"),
    ("M18_people_unbounded_convs", "people_logic",
     "return size() > MAX_CONVERSATIONS;",
     "return false;"),
    ("M19_people_unbounded_statuses", "people_logic",
     "return size() > MAX_STATUSES_PER_CONV;",
     "return false;"),
    ("M20_people_drop_pkg_key", "people_logic",
     'return userId + ":" + (pkg == null ? "" : pkg) + ":"',
     'return userId + "::"'),
    # Adapter & OHServiceManager contract mutations
    ("M21_face_auth_hangs", "face_adp",
     "receiver.onError(FaceLogic.ERROR_HW_UNAVAILABLE, 0);",
     "// dropped error callback"),
    ("M22_face_enroll_open", "face_adp",
     'throw denySystemOnly("enroll");', "return -1L;"),
    ("M23_iris_register_open", "iris_adp",
     'throw new SecurityException("IrisService.registerAuthenticators requires system privilege");',
     "return;"),
    ("M24_cred_get_hangs", "cred_adp",
     "callback.onError(CredentialLogic.ERR_NO_CREDENTIAL, CredentialLogic.ERR_MSG_UNAVAILABLE);",
     "// dropped get error"),
    ("M25_cred_clear_hangs", "cred_adp",
     "callback.onSuccess();", "// dropped clear success"),
    ("M26_cdm_associate_hangs", "cdm_adp",
     "callback.onFailure(\n                    CompanionDeviceLogic.RESULT_INTERNAL_ERROR,\n                    CompanionDeviceLogic.ERR_MSG_UNAVAILABLE);",
     "// dropped associate failure"),
    ("M27_cdm_attach_leaks_pfd", "cdm_adp",
     "closeQuietly(fd);\n        throw denySystemOnly(\"attachSystemDataTransport\");",
     "throw denySystemOnly(\"attachSystemDataTransport\");"),
    ("M28_people_recent_open", "people_adp",
     'throw denySystemOnly("getRecentConversations");', "return null;"),
    ("M29_osm_drop_face", "osm", '\n            case "face":', '\n            // case "face":'),
    ("M30_osm_drop_credential", "osm", '\n            case "credential":', '\n            // case "credential":'),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest-mutations", action="store_true")
    args = ap.parse_args()

    texts = {k: p.read_text(encoding="utf-8") for k, p in FILES.items()}
    passed, failed, fails = run_suite(texts, run_java=True)
    if failed:
        print(f"passed={passed} failed={failed} FAIL: {fails[:5]}")
        return 1
    print(f"passed={passed} failed=0")

    if args.selftest_mutations:
        def test_one(entry):
            name, key, old, new = entry
            if old not in texts[key]:
                return name, "BAD_TARGET"
            mutated = dict(texts)
            mutated[key] = texts[key].replace(old, new, 1)
            _, f, _ = run_suite(mutated, run_java=key.endswith("_logic"))
            return name, "KILLED" if f > 0 else "SURVIVED"

        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(test_one, MUTATIONS))
        killed = sum(1 for _, st in results if st == "KILLED")
        bad = [(n, st) for n, st in results if st != "KILLED"]
        print(f"mutants_killed={killed}/{len(MUTATIONS)}")
        if bad:
            print("MUTANT_FAILURES:", bad)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
