#!/usr/bin/env python3
"""Exercise the OH installer entry with real V2, V3 and V3.1 signed APK bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from host_apk_install_signature_test import fixture_signer, length_delimited
from host_apk_set_test import APP, LOG_STUB, axml
from host_gms_shared_uid_test import PATCHES, fixture_source, method, production
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = HERE.parents[1]
NATIVE = ROOT / "src/framework/app-bridge/package-manager/jni"
INSTALLER = PATCHES / "src/base_bundle_installer.cpp.patch"
MUTATIONS = (
    ("M1-missing-fingerprint", "if (pinnedIdentity || verifyOrdinary) {",
     "if (pinnedIdentity) {", "v2", "FAIL ASP_T1_install"),
    ("M2-ordinary-rotation", "verify(paths.data(), paths.size(), 37, false,",
     "verify(paths.data(), paths.size(), 37, true,", "v2", "FAIL ASP_T1_install"),
    ("M3-ignore-installed-fingerprint", "(!oldFingerprint.empty() && oldFingerprint != verifiedFingerprint.data())",
     "false", "upgrade", "FAIL ASP_T3_reject"),
    ("M4-ignore-verifier-rejection",
     '(!oldFingerprint.empty() && oldFingerprint != verifiedFingerprint.data())) {\n'
     '                            return ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE;',
     '(!oldFingerprint.empty() && oldFingerprint != verifiedFingerprint.data())) {\n'
     '                            verifiedFingerprint[0] = 0;',
     "downgrade", "FAIL ASP_T4_reject"),
    ("M5-protected-rotation", "verify(paths.data(), paths.size(), androidPlatformSdk, pinnedIdentity,",
     "verify(paths.data(), paths.size(), androidPlatformSdk, pinnedIdentity && !protectedRequest,", "protected", "FAIL verified install"),
    ("M6-verify-only-base", "verify(paths.data(), paths.size(), 37, false,",
     "verify(paths.data(), 1, 37, false,", "mismatch", "FAIL ASP_T2_reject"),
)
DATA_MANAGER = PATCHES / "src/bundle_data_mgr.cpp.patch"
DELETE_GATE = (
    '    if (android && !dataStorage_->DeleteStorageBundleInfo(innerBundleInfo)) {\n'
    '        APP_LOGW("delete storage error name:%{public}s", bundleName.c_str());\n'
    '        return false;'
)
DELETE_FAILURE = "FAIL ASP_A2_failed_removal_retains_record_without_success"
PAGE_STATE = "if (!kPageInstallReleaseEnabled) return AdapterPageState::OFF;"
PAGE_GATE = "if (pagePilot && pageRequested) {"
PAGE_MUTANT = "M8-page-bypass-integration-gate"
PAGE_OFF_MUTANT = "M9-page-off-requires-signer-generation"
PAGE_OFF_EXEMPTION = "&& !legacyPageReplacement"
PAGE_DURABLE_MUTANT = "M10-page-only-revokes-in-memory"
PAGE_DURABLE_REVOKE = "!AdapterDisablePageUsers(previous) || !dataMgr_->UpdateInnerBundleInfo(previous, true)"
CASES = ("v2", "v3", "v31", "feature", "unsigned", "tampered", "mismatch",
         "feature-mismatch", "missing-symbol",
         "upgrade", "downgrade", "protected", "storage-failure", "update-storage-failure",
         "startup-fallback", "legacy", "uninstall", "uninstall-delete-failure", "page-pilot", "page-pilot-on-to-off")


def invoke(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def corpus(apksig, work):
    classes = work / "classes"
    classes.mkdir()
    sources = sorted(path for path in (apksig / "src/main/java").rglob("*.java")
                     if not {"aws", "gcp"}.intersection(path.parts))
    driver = work / "SignFixture.java"
    driver.write_text("""import com.android.apksig.ApkSigner;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.List;

class SignFixture {
    public static void main(String[] args) throws Exception {
        var key = KeyFactory.getInstance("RSA").generatePrivate(
            new PKCS8EncodedKeySpec(Files.readAllBytes(Path.of(args[0]))));
        try (var input = Files.newInputStream(Path.of(args[1]))) {
            var cert = (X509Certificate) CertificateFactory.getInstance("X.509").generateCertificate(input);
            var signer = new ApkSigner.SignerConfig.Builder("fixture", key, List.of(cert)).build();
            boolean v3 = args[2].equals("3");
            new ApkSigner.Builder(List.of(signer)).setInputApk(new File(args[3])).setOutputApk(new File(args[4]))
                .setMinSdkVersion(28).setV1SigningEnabled(false).setV2SigningEnabled(!v3)
                .setV3SigningEnabled(v3).setV4SigningEnabled(false).build().sign();
        }
    }
}
""")
    args = work / "javac.args"
    args.write_text("\n".join(str(path) for path in [*sources, driver]) + "\n")
    invoke(["javac", "-d", classes, "@" + str(args)], stdout=subprocess.DEVNULL)
    signer = ["java", "-cp", classes, "SignFixture"]
    for name in ("first", "second"):
        cert = work / f"{name}.pem"
        key = work / f"{name}.key"
        invoke(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                "-subj", f"/CN=APK signer fixture {name}", "-keyout", key, "-out", cert],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        invoke(["openssl", "pkcs8", "-topk8", "-nocrypt", "-in", key, "-outform", "DER",
                "-out", work / f"{name}.pk8"])
        key.unlink()

    def fp(name):
        der = invoke(["openssl", "x509", "-in", work / f"{name}.pem", "-outform", "DER"],
                     stdout=subprocess.PIPE).stdout
        return hashlib.sha256(der).hexdigest()

    def make_unsigned(name, split, version, package="org.example.stock", feature=False):
        apk = work / name
        manifest = work / f"{name}.axml"
        attrs = [("isFeatureSplit", "bool", "true")] if feature else []
        axml(manifest, package, split, APP, mattrs_extra=attrs, version_code=version)
        with zipfile.ZipFile(apk, "w") as archive:
            archive.write(manifest, "AndroidManifest.xml")
            archive.writestr("assets/signer-control", b"ordinary signer fixture data")
        return apk

    def sign(name, kind, leaf, split=None, version=1, package="org.example.stock", feature=False):
        unsigned = make_unsigned(f"{name}.unsigned", split, version, package, feature)
        invoke(signer + [work / f"{leaf}.pk8", work / f"{leaf}.pem", str(kind), unsigned, work / name])
        return name

    base = sign("v2.apk", 2, "first")
    same = sign("v2-update.apk", 2, "first", version=2)
    other = sign("other.apk", 2, "second", version=2)
    split_base = sign("v3-base.apk", 3, "first")
    split = sign("v3-split.apk", 3, "first", "config.test")
    split_bad = sign("v3-split-other.apk", 3, "second", "config.test")
    feature = sign("v3-feature.apk", 3, "first", "testfeature", feature=True)
    feature_bad = sign("v3-feature-other.apk", 3, "second", "testfeature", feature=True)
    pilot = "com.google.android.googlequicksearchbox"
    page = sign("page-pilot.apk", 2, "first", package=pilot)
    update_page = sign("page-pilot-update.apk", 2, "first", version=2, package=pilot)
    wrong_page = sign("page-pilot-wrong.apk", 2, "second", version=2, package=pilot)
    rotating = "v31.apk"
    supplied = (apksig / "src/test/resources/com/android/apksig/v31-rsa-2048_2-tgt-33-1-tgt-28.apk")
    shutil.copyfile(supplied, work / rotating)
    bytes_v31 = supplied.read_bytes()
    signed, _ = length_delimited(bytes_v31, fixture_signer(bytes_v31, 0x1B93AD61))
    _, after_digests = length_delimited(bytes_v31, signed)
    certificates, _ = length_delimited(bytes_v31, after_digests)
    cert, cert_end = length_delimited(bytes_v31, certificates)
    rotated = hashlib.sha256(bytes_v31[cert:cert_end]).hexdigest()

    original = (work / base).read_bytes()
    needle = b"ordinary signer fixture data"
    if original.count(needle) != 1:
        raise ValueError("expected a unique signed fixture payload")
    (work / "tampered.apk").write_bytes(original.replace(needle, b"Ordinary signer fixture data"))
    unsigned = make_unsigned("unsigned.apk", None, 2)
    cases = {
        "v2": {"members": [base], "fingerprint": fp("first")},
        "v3": {"members": [split_base, split], "fingerprint": fp("first")},
        "v31": {"members": [rotating], "fingerprint": rotated},
        "tampered": ["tampered.apk"],
        "mismatch": [split_base, split_bad],
        "feature": {"members": [split_base, feature], "fingerprint": fp("first")},
        "feature-mismatch": [split_base, feature_bad],
        "missing-symbol": [base],
        "different": [other],
        "same": [same],
        "unsigned": [unsigned.name],
        "page-pilot": {"members": [page], "fingerprint": fp("first")},
        "page-pilot-update": [update_page],
        "page-pilot-wrong": [wrong_page],
    }
    (work / "fixtures.json").write_text(json.dumps(cases, indent=2) + "\n")
    for key in work.glob("*.pk8"):
        key.unlink()


def compile_harness(oh_root, work, binary, program, native=NATIVE, *, require_page_source=False):
    fixture = ROOT / "tool/tests/data/gms_uid"
    header = (fixture / "installer_host.h").read_text() + (fixture / "token_service_host.h").read_text()
    lifecycle = (fixture / "lifecycle_cases.cpp").read_text().split("int main(int argc, char **argv)", 1)[0]
    tests = (fixture / "ordinary_signer_cases.cpp").read_text()
    src = binary.with_suffix(".cpp")
    lease_dir = native.parents[2] / "zygote-x/native"
    lease_file = native / "apk_page_process.cpp"
    if not lease_file.is_file() and not require_page_source:
        # Historical SIGNER controls may predate PAGE.
        lease_dir = ROOT / "src/framework/zygote-x/native"
        lease_file = NATIVE / "apk_page_process.cpp"
    lease_source = method(lease_file.read_text(),
                          'extern "C" int oh_adapter_lock_page_generation_for_replacement(')
    src.write_text('#include "oh_page_apk_generation.h"\n' + fixture_source(
        header, program, lease_source + lifecycle + tests))
    minizip = oh_root / "third_party/zlib/contrib/minizip"
    include = work / "include"
    (include / "hilog").mkdir(parents=True, exist_ok=True)
    (include / "hilog/log.h").touch()
    (include / "oh_adapter_log.h").write_text(LOG_STUB)
    zlib_objects = []
    for name in ("unzip", "ioapi"):
        obj = work / f"{name}.o"
        if not obj.exists():
            invoke([os.getenv("CC", "cc"), "-c", minizip / f"{name}.c", "-o", obj])
        zlib_objects.append(obj)
    sources = [native / name for name in (
        "apk_sha256.cpp", "apk_install_signature.cpp", "apk_manifest_parser.cpp", "axml_parser.cpp")]
    invoke([os.getenv("CXX", "c++"), "-std=c++17", "-pthread", "-DASP_REAL_VERIFY",
            "-DOH_ADAPTER_ANDROID", "-DOH_ADAPTER_APK_READ_VIEWS",
            "-I", oh_root / "third_party/json/single_include", "-I", oh_root / "third_party/sqlite/include",
            "-I", NATIVE, "-I", lease_dir, "-I", include, "-I", minizip, src, *sources, *zlib_objects,
            "-l:libsqlite3.so.0", "-lcrypto", "-lz", "-o", binary])


def run_case(binary, fixtures, work, case, label, failed=None):
    with tempfile.TemporaryDirectory(prefix=case + "-", dir=work) as directory:
        result = subprocess.run([binary, case, fixtures], cwd=directory, capture_output=True, text=True, timeout=120)
    (work / f"{label}.stdout").write_text(result.stdout)
    (work / f"{label}.stderr").write_text(result.stderr)
    (work / f"{label}.rc").write_text(f"{result.returncode}\n")
    print(f"{label} rc={result.returncode}\n{result.stdout}{result.stderr}", end="", flush=True)
    if failed is None:
        if result.returncode != 0 or "PASS " not in result.stdout:
            raise RuntimeError(f"{label}: expected a passing behavior check")
    elif result.returncode != 1 or failed not in result.stderr:
        raise RuntimeError(f"{label}: expected precisely {failed!r} with rc 1")
    return result.stdout


def page_off_row(output):
    payload, = (line[len("PAGE_OFF "):] for line in output.splitlines() if line.startswith("PAGE_OFF "))
    return json.loads(payload)["final_row"]


def compare_page_off(main_output, candidate_output):
    rows = {"main": page_off_row(main_output), "candidate": page_off_row(candidate_output)}
    if rows["main"] != rows["candidate"]:
        raise RuntimeError("PAGE ON-to-OFF final SQLite records differ")
    if main_output != candidate_output:
        raise RuntimeError("PAGE ON-to-OFF observations differ from main")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--oh-root", type=Path, default=os.environ.get("OH_ROOT"))
    p.add_argument("--apksig", type=Path, default=os.environ.get("ASP_APKSIG_ROOT"))
    p.add_argument("--baseline", type=Path)
    p.add_argument("--uninstall-baseline", type=Path)
    p.add_argument("--page-off-main", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--selftest-mutations", action="store_true")
    a = p.parse_args()
    if a.selftest_mutations and mutanchors is None:
        raise RuntimeError("missing mutation anchor helper")
    if a.selftest_mutations and mutanchors.only():
        blob = "\n".join(line[1:] for line in (ROOT / INSTALLER).read_text().splitlines()
                         if line.startswith((" ", "+")))
        for name, before, *_ in MUTATIONS:
            mutanchors.check(name, blob, before)
        data_mgr = "\n".join(line[1:] for line in (ROOT / DATA_MANAGER).read_text().splitlines()
                             if line.startswith((" ", "+")))
        mutanchors.check("M7-ignore-delete-storage-error", data_mgr, DELETE_GATE)
        mutanchors.check(PAGE_MUTANT, blob, PAGE_GATE)
        mutanchors.check(PAGE_OFF_MUTANT, blob, PAGE_OFF_EXEMPTION)
        mutanchors.check(PAGE_DURABLE_MUTANT, blob, PAGE_DURABLE_REVOKE)
        mutanchors.done(len(MUTATIONS) + 4)
    hostreq.require_linux(Path(__file__).name, "OH installer and SQLite fixture")
    if a.oh_root is None or a.apksig is None:
        hostreq.skip(Path(__file__).name, "set OH_ROOT and ASP_APKSIG_ROOT for the signed OH installer fixture")
    with tempfile.TemporaryDirectory(prefix="ordinary-apk-signers-") as temporary:
        work = a.out.resolve() if a.out else Path(temporary)
        work.mkdir(parents=True, exist_ok=True)
        fixtures = work / "corpus"
        fixtures.mkdir()
        corpus(a.apksig.resolve(), fixtures)
        oh_root = a.oh_root.resolve()
        code = production(ROOT, oh_root, work / "production", ordinary_uninstall=True)
        binary = work / "candidate"
        compile_harness(oh_root, work, binary, code)
        outcomes = {case: run_case(binary, fixtures, work, case, case) for case in CASES}
        if a.page_off_main:
            main = a.page_off_main.resolve()
            old = work / "page-off-main"
            compile_harness(oh_root, work, old, production(main, oh_root, work / "page-main-source",
                                                           ordinary_uninstall=True),
                            native=main / NATIVE.relative_to(ROOT), require_page_source=True)
            case = "page-pilot-on-to-off"
            main_out = run_case(old, fixtures, work, case, "main-page-pilot-on-to-off")
            rows = compare_page_off(main_out, outcomes[case])
            (work / "page-off-final-records.json").write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n")
            print("PASS PAGE ON-to-OFF observations equal main", flush=True)
            if a.selftest_mutations:
                original_label = 'appInfo.label = j.value("appLabel", pkg);'
                changed_label = 'appInfo.label = "PAGE row mismatch";'
                if code.count(original_label) != 1:
                    raise RuntimeError("PAGE final-row label control target is not unique")
                different = work / "page-off-different-label"
                compile_harness(oh_root, work, different, code.replace(original_label, changed_label, 1))
                changed = run_case(different, fixtures, work, case, "page-off-different-label")
                if page_off_row(changed)["baseApplicationInfo"]["label"] != "PAGE row mismatch":
                    raise RuntimeError("PAGE label control was not persisted")
                try:
                    compare_page_off(main_out, changed)
                except RuntimeError as error:
                    if str(error) != "PAGE ON-to-OFF final SQLite records differ":
                        raise
                else:
                    raise RuntimeError("PAGE final-row comparison accepted a changed application label")
                print("PASS PAGE final-row comparison detects a changed application label", flush=True)
        if code.count(PAGE_STATE) != 1:
            raise RuntimeError("PAGE state fixture target is not unique")
        enabled = code.replace(PAGE_STATE, "return AdapterPageState::ON;", 1)
        page = work / "page-enabled-control"
        compile_harness(oh_root, work, page, enabled)
        run_case(page, fixtures, work, "page-pilot-on", "page-pilot-on")
        if a.baseline:
            old = work / "baseline"
            baseline = a.baseline.resolve()
            compile_harness(oh_root, work, old, production(baseline, oh_root, work / "old-source", ordinary_uninstall=True),
                            native=baseline / NATIVE.relative_to(ROOT))
            for case, failure in (("v2", "ASP_T1_fingerprint"), ("tampered", "ASP_T2_reject"),
                                  ("mismatch", "ASP_T2_reject"), ("upgrade", "ASP_T3_reject"),
                                  ("downgrade", "ASP_T4_reject"), ("startup-fallback", "ASP_startup_no_legacy_recovery")):
                run_case(old, fixtures, work, case, f"baseline-{case}", f"FAIL {failure}")
        if a.uninstall_baseline:
            old = work / "uninstall-baseline"
            baseline = a.uninstall_baseline.resolve()
            compile_harness(oh_root, work, old, production(baseline, oh_root, work / "old-uninstall-source",
                                                           ordinary_uninstall=True),
                            native=baseline / NATIVE.relative_to(ROOT))
            run_case(old, fixtures, work, "uninstall-delete-failure", "baseline-uninstall-delete-failure", DELETE_FAILURE)
        if a.selftest_mutations:
            for name, before, after, case, failure in MUTATIONS:
                if not mutanchors.check(name, code, before):
                    raise RuntimeError(f"{name}: production mutation target is not unique")
                mutant = work / name
                compile_harness(oh_root, work, mutant, code.replace(before, after, 1))
                run_case(mutant, fixtures, work, case, name, failure)
                print(f"KILLED {name}", flush=True)
            name = "M7-ignore-delete-storage-error"
            if not mutanchors.check(name, code, DELETE_GATE):
                raise RuntimeError(f"{name}: production mutation target is not unique")
            mutant = work / name
            compile_harness(oh_root, work, mutant, code.replace(DELETE_GATE, DELETE_GATE.rsplit("\n", 1)[0], 1))
            run_case(mutant, fixtures, work, "uninstall-delete-failure", name, DELETE_FAILURE)
            print(f"KILLED {name}", flush=True)
            if not mutanchors.check(PAGE_MUTANT, enabled, PAGE_GATE):
                raise RuntimeError(f"{PAGE_MUTANT}: production mutation target is not unique")
            mutant = work / PAGE_MUTANT
            compile_harness(oh_root, work, mutant, enabled.replace(PAGE_GATE, "if (false) {", 1))
            run_case(mutant, fixtures, work, "page-pilot-on", PAGE_MUTANT,
                     "FAIL ASP_PAGE_ON_refused_before_probe_or_write")
            print(f"KILLED {PAGE_MUTANT}", flush=True)
            if not mutanchors.check(PAGE_OFF_MUTANT, code, PAGE_OFF_EXEMPTION):
                raise RuntimeError(f"{PAGE_OFF_MUTANT}: production mutation target is not unique")
            mutant = work / PAGE_OFF_MUTANT
            compile_harness(oh_root, work, mutant, code.replace(PAGE_OFF_EXEMPTION, "", 1))
            run_case(mutant, fixtures, work, "page-pilot-on-to-off", PAGE_OFF_MUTANT,
                     "FAIL ASP_PAGE_OFF_retires_legacy_record")
            print(f"KILLED {PAGE_OFF_MUTANT}", flush=True)
            if not mutanchors.check(PAGE_DURABLE_MUTANT, code, PAGE_DURABLE_REVOKE):
                raise RuntimeError(f"{PAGE_DURABLE_MUTANT}: production mutation target is not unique")
            mutant = work / PAGE_DURABLE_MUTANT
            compile_harness(oh_root, work, mutant, code.replace(
                PAGE_DURABLE_REVOKE, PAGE_DURABLE_REVOKE.replace("true)", "false)"), 1))
            run_case(mutant, fixtures, work, "page-pilot-on-to-off", PAGE_DURABLE_MUTANT,
                     "FAIL ASP_PAGE_OFF_retires_legacy_record")
            print(f"KILLED {PAGE_DURABLE_MUTANT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
