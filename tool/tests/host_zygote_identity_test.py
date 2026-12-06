#!/usr/bin/env python3
"""Exercise the bootstrap against host property files. Set AOSP_ROOT for source cross-checks."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_PATH = ROOT / "src/framework/zygote-x/src/oh_zygote_bootstrap.cpp"
BOOTSTRAP = BOOTSTRAP_PATH.read_text()
# Git blob at main 31f064c1. Keep this exact source until the separate D2 opt-in.
MAIN_BOOTSTRAP_BLOB = "dc0c9329b7a6a2be7c7d7660c67cf5d2862885d7"
CONFIG = (ROOT / "src/framework/assets/etc/build.prop").read_text()
FIXTURE = Path(__file__).with_name("host_zygote_identity_fixture.cpp")
PATCHES = ROOT / "src/aosp_patches"
APP_PATH = Path("frameworks/base/core/java/android/app")
OH_PATCHES = ROOT / "src/ohos_patches/foundation"
OH_D2_SERVICES = (
    OH_PATCHES / "ability/ability_runtime/services/appmgr/src/app_mgr_service_inner.cpp.patch",
    OH_PATCHES / "bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_host_impl.gms-d2.cpp.patch",
)
BOOT_DEFAULTS = dict(zip(("ro.bootloader", "ro.baseband", "ro.bootmode", "ro.revision"),
                         ("unknown", "unknown", "unknown", "0")))
CONSTANTS = {"ro.actionable_compatible_property.enabled": "true",
             "ro.postinstall.fstab.prefix": "/system", "ro.force.debuggable": "0"}


def prop_text(values):
    return "".join(f"{k}={v}\n" for k, v in values.items())


def props(output):
    return dict(line.split("=", 1) for line in output.splitlines() if line and not line.startswith("#"))


def apply_preferences_patches(work):
    aosp_base = Path(os.environ["AOSP_ROOT"]) / "frameworks/base"
    (work / APP_PATH).mkdir(parents=True)
    for filename in ("ContextImpl.java", "SharedPreferencesImpl.java"):
        source = "core/java/android/app/" + filename
        # Use pristine bytes even when the host AOSP worktree has local patches.
        (work / APP_PATH / filename).write_bytes(subprocess.check_output(
            ["git", "-C", str(aosp_base), "show", "HEAD:" + source],
        ))
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    for patch in ("ContextImpl.java.patch", "ContextImpl.gms-d2-preferences.java.patch",
                  "SharedPreferencesImpl.java.patch"):
        subprocess.run(["git", "apply", str(PATCHES / APP_PATH / patch)], cwd=work, check=True)


class D2DefaultOffTest(unittest.TestCase):
    def test_no_derived_d2_property_bridge_in_tree(self):
        matches = subprocess.run(
            ["git", "grep", "--no-textconv", "-I", "-n", "-F", "-e", "gms_d2", "--", "src/"],
            cwd=ROOT, capture_output=True, text=True,
        )
        self.assertEqual(matches.returncode, 1, matches.stdout + matches.stderr)
        blob = subprocess.check_output(
            ["git", "hash-object", "--no-filters", str(BOOTSTRAP_PATH)], cwd=ROOT, text=True,
        ).strip()
        self.assertEqual(blob, MAIN_BOOTSTRAP_BLOB)

    def test_oh_helpers_are_dormant(self):
        for patch in OH_D2_SERVICES:
            with self.subTest(service=patch.name):
                helpers = re.findall(r"^\+static inline bool IsGmsD2Enabled\(\) \{ (.*?) \}$",
                                     patch.read_text(), re.M)
                self.assertEqual(helpers, ["return false;"])

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to check patched Ravenwood annotations")
    def test_dormant_preferences_lookup_keeps_ravenwood_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            apply_preferences_patches(work)
            context = (work / APP_PATH / "ContextImpl.java").read_text()
        # The new calls reachable with D2 off are the gate (both lookup overloads)
        # the warm-cache helper, and the named path storage guard.
        for declaration in (
            "static boolean d2StorageEnabled()",
            "private void checkD2StoragePath(File path)",
            "private SharedPreferences finishSharedPreferencesLookup(SharedPreferencesImpl sp, int mode)",
        ):
            with self.subTest(method=declaration):
                self.assertRegex(context, r"(?m)^    @RavenwoodKeep\n    " + re.escape(declaration) + r" \{")

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to test the patched preferences")
    def test_preferences_cache_miss_does_not_retain_context(self):
        java_home = os.environ.get("JAVA_HOME")
        javac = str(Path(java_home) / "bin/javac") if java_home else shutil.which("javac")
        self.assertIsNotNone(javac, "JDK required for the preferences test")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            apply_preferences_patches(work)
            context = (work / APP_PATH / "ContextImpl.java").read_text()
            preferences = (work / APP_PATH / "SharedPreferencesImpl.java").read_text()
            gate = re.search(r"^    static boolean d2StorageEnabled\(\) \{\n.*?^    \}", context, re.M | re.S)
            self.assertIsNotNone(gate)
            self.assertRegex(gate[0], r"\{\s*return false;\s*\}$")
            lookup = re.search(r"^    public SharedPreferences getSharedPreferences\(File file, int mode\) \{"
                               r".*?^    \}", context, re.S | re.M)
            self.assertIsNotNone(lookup)
            constructors = re.findall(r"^    SharedPreferencesImpl\(File file, int mode.*?^    \}",
                                      preferences, re.S | re.M)
            self.assertEqual(len(constructors), 2)
            template = FIXTURE.with_name("gms_d2") / "D2PreferencesHostFixture.java.in"
            driver = work / "D2PreferencesHostFixture.java"
            driver.write_text(template.read_text().replace("@CONSTRUCTORS@", "\n".join(constructors))
                              .replace("@CONTEXT_GATE@", gate[0]).replace("@LOOKUP@", lookup[0]))
            subprocess.run([javac, "-d", str(work), str(driver)], check=True)
            java = str(Path(javac).with_name("java"))
            result = subprocess.run([java, "-cp", str(work), "D2PreferencesHostFixture"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("D2 OFF CACHE MISS PASS", result.stdout)


class IdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        build = Path(temp.name)
        # Compile the production functions and their call order with host I/O and Bionic fixtures.
        section = BOOTSTRAP.split("bool readTrimmed(", 1)[1].split("}  // namespace", 1)[0]
        (build / "bootstrap_seed.inc").write_text("bool readTrimmed(" + section)
        startup = BOOTSTRAP.split("bool bootstrapProperties() {", 1)[1]
        publish = startup.split("bool allSeeded = true;", 1)[1].split("/*", 1)[0]
        (build / "bootstrap_publish.inc").write_text("bool allSeeded = true;" + publish)
        cls.binary = build / "seed"
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Werror", "-I", str(build),
                        str(FIXTURE), "-o", str(cls.binary)], check=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        (self.work / "oh").mkdir()

    def seed(self, config="", oh=None, page=4096):
        (self.work / "build.prop").write_text(config)
        for key, value in (oh or {}).items():
            (self.work / "oh" / key).write_text(value)
        run = subprocess.run([str(self.binary), str(page)], cwd=self.work, capture_output=True,
                             text=True, check=True)
        return props(run.stdout)

    def test_published_properties(self):
        oh = {"ro.product." + key: "oh-" + key for key in ("brand", "name", "device", "model", "manufacturer")}
        oh["ro.build.type"] = "userdebug"
        actual = self.seed(CONFIG, oh=oh)
        vendor = {k.replace("ro.product.", "ro.product.vendor."): v for k, v in oh.items()
                  if k.startswith("ro.product.")}
        expected = {**props(CONFIG), **oh, **vendor,
                    "ro.surface_flinger.supports_background_blur": "1",
                    "ro.product.build.16k_page.enabled": "false",
                    "ro.build.fingerprint": "oh-brand/oh-name/oh-device:"
                    + props(CONFIG)["ro.build.version.release_or_codename"] + "/" + props(CONFIG)["ro.build.id"] + "/"
                    + props(CONFIG)["ro.build.version.incremental"] + ":userdebug/unknown"}
        self.assertEqual(actual, expected)
        excluded = {"ro.build." + field for field in ("date", "date.utc", "user", "host", "flavor", "description")}
        excluded.update(("ro.treble.enabled", "ro.build.tags", "ro.debuggable", "ro.secure",
                         "ro.system.build.fingerprint", "ro.boot.verifiedbootstate", "ro.boot.flash.locked"))
        self.assertTrue(excluded.isdisjoint(actual), excluded.intersection(actual))
        self.assertFalse(any("attestation" in k or k.startswith(("ro.boot.vbmeta.", "ro.product.system.")) for k in actual))
        for key, value in {**BOOT_DEFAULTS, **CONSTANTS}.items():
            self.assertEqual(actual[key], value)

    def test_stale_d2_property_is_not_seeded_on_restart(self):
        key = "persist.oh.adapter.gms_d2"
        for stale in ("true\n", "1\n"):
            with self.subTest(stale=stale):
                derived = self.work / "oh" / key
                derived.write_text(stale)
                actual = self.seed(CONFIG, oh={"ro.product.model": "fixture-model"})
                self.assertEqual(actual["ro.product.model"], "fixture-model")
                self.assertNotIn(key, actual, "stale derived D2 flag was published at boot")
                self.assertEqual(derived.read_text(), stale)

    def test_build_id_in_fingerprint(self):
        actual = self.seed(CONFIG)
        self.assertEqual(actual["ro.build.id"], "CP2A.260605.016")
        _, version_fields, _ = actual["ro.build.fingerprint"].split(":")
        _, build_id, _ = version_fields.split("/")
        self.assertEqual(build_id, "CP2A.260605.016")

    def test_missing_and_empty(self):
        actual = self.seed("ro.build.id=\nro.build.fingerprint=\n", oh={"ro.product.brand": "\n"})
        self.assertEqual(actual["ro.build.fingerprint"], "unknown/unknown/unknown:unknown/unknown/unknown:unknown/unknown")
        self.assertFalse(any(k.startswith("ro.product.vendor.") for k in actual))

    def test_oh_type_fallback(self):
        actual = self.seed(oh={"ro.build.type": "OpenHarmony", "oh.vendor.build.type": "eng"})
        self.assertEqual(actual["ro.build.type"], "eng")
        self.assertTrue(actual["ro.build.fingerprint"].endswith(":eng/unknown"))

    def test_existing_fingerprint_matching_components_kept(self):  # #190 r6: agrees with components
        # a supplied fingerprint whose fields equal the published components is published verbatim
        # (the component-derived value is byte-identical, so nothing changes)
        value = "Brand/name/dev:17/ID/inc:user/release-keys"  # < 92, already valid
        cfg = prop_text({"ro.build.version.release_or_codename": "17", "ro.build.id": "ID",
                         "ro.build.version.incremental": "inc", "ro.build.type": "user",
                         "ro.build.tags": "release-keys", "ro.build.fingerprint": value})
        oh = {"ro.product.brand": "Brand", "ro.product.name": "name", "ro.product.device": "dev"}
        self.assertEqual(self.seed(cfg, oh=oh)["ro.build.fingerprint"], value)

    def test_existing_fingerprint_mismatch_derived(self):  # #190 r6: CTS fingerprint/Build.* consistency
        # a supplied fingerprint that disagrees with the components is NOT published; the honest
        # component-derived fingerprint wins, so it stays consistent with Build.BRAND/PRODUCT/DEVICE/ID
        cfg = prop_text({"ro.build.id": "NEW", "ro.build.version.release_or_codename": "17",
                         "ro.build.version.incremental": "inc", "ro.build.type": "user",
                         "ro.build.tags": "release-keys",
                         "ro.build.fingerprint": "old/old/old:17/OLD/inc:user/release-keys"})
        oh = {"ro.product.brand": "new", "ro.product.name": "new", "ro.product.device": "new"}
        actual = self.seed(cfg, oh=oh)
        self.assertEqual(actual["ro.build.fingerprint"], "new/new/new:17/NEW/inc:user/release-keys")
        self.assertEqual(actual["ro.product.brand"], "new")   # the components are the published identity
        self.assertEqual(actual["ro.build.id"], "NEW")

    def test_build_tags_comma_list(self):  # #190 r6: ro.build.tags is a comma-separated CTS list
        oh = {"ro.product.brand": "b", "ro.product.name": "n", "ro.product.device": "d"}
        cfg = prop_text({"ro.build.version.release_or_codename": "17", "ro.build.id": "ID",
                         "ro.build.version.incremental": "inc", "ro.build.type": "user",
                         "ro.build.tags": "release-keys,debug"})
        actual = self.seed(cfg, oh=oh)
        self.assertEqual(actual.get("ro.build.tags"), "release-keys,debug")    # kept, not dropped to unknown
        self.assertTrue(actual["ro.build.fingerprint"].endswith(":user/release-keys,debug"),
                        actual["ro.build.fingerprint"])                        # and valid in the fingerprint
        # a reserved char (other than comma) or an empty token is still refused
        self.assertNotIn("ro.build.tags", self.seed(prop_text({"ro.build.tags": "a/b"})))
        self.assertNotIn("ro.build.tags", self.seed(prop_text({"ro.build.tags": "a,,b"})))
        self.assertNotIn("ro.build.tags", self.seed(prop_text({"ro.build.tags": "a,"})))

    def test_long_values_refused(self):  # #190 r1 C1: nothing published would truncate under classic get
        actual = self.seed("ro.build.fingerprint=" + "a" * 150 + "\nro.product.model=" + "b" * 150 + "\n")
        self.assertTrue(all(len(v) < 92 for v in actual.values()),
                        [k for k, v in actual.items() if len(v) >= 92])
        self.assertNotEqual(actual.get("ro.build.fingerprint"), "a" * 150)  # not preserved long
        self.assertNotIn("ro.product.model", actual)                        # refused at load

    def test_reserved_char_component_not_published(self):  # #190 r1 C2 / r2 C1
        actual = self.seed(oh={"ro.product.brand": "foo/bar", "ro.product.name": "n", "ro.product.device": "d"})
        self.assertNotIn("ro.product.brand", actual)              # a reserved-char identity is not published raw
        self.assertNotIn("ro.product.vendor.brand", actual)       # nor its vendor mirror
        # the fingerprint is derived with brand=unknown (honest), never from the malformed raw value
        self.assertTrue(actual["ro.build.fingerprint"].startswith("unknown/n/d:"), actual["ro.build.fingerprint"])
        # a model with a space is identity but not a fingerprint field -> kept
        self.assertEqual(self.seed(oh={"ro.product.model": "Pixel 8 Pro"})["ro.product.model"], "Pixel 8 Pro")

    def test_long_nonidentity_value_kept(self):  # #190 r2 C2: non-identity ro.* keeps long-property behavior
        actual = self.seed(oh={"ro.build.display.id": "d" * 100})
        self.assertEqual(actual.get("ro.build.display.id"), "d" * 100)

    CTS_FP = re.compile(r"^[0-9A-Za-z._-]+/[0-9A-Za-z._-]+/[0-9A-Za-z._-]+:[0-9A-Za-z._-]+/"
                        r"[0-9A-Za-z._-]+/[0-9A-Za-z._-]+:[0-9A-Za-z._-]+/[0-9A-Za-z._-]+$")

    def test_fingerprint_input_charset_whole_class(self):  # #190 r3: every deriveFingerprint input
        # one bad value per key; the bad prop must be absent, and the published fingerprint (if any)
        # must match the CTS regex -- i.e. the raw bad value never reaches a prop or the fingerprint.
        oh_keys = ["ro.product.brand", "ro.product.name", "ro.product.device"]
        build_keys = ["ro.build.version.release_or_codename", "ro.build.id",
                      "ro.build.version.incremental", "ro.build.type", "ro.build.tags"]
        for key in oh_keys + build_keys:
            actual = self.seed(("%s=a/b\n" % key) if key in build_keys else "",
                               oh={key: "a/b"} if key in oh_keys else None)
            self.assertNotIn(key, actual, "%s=a/b was published raw" % key)
            self.assertNotIn(key.replace("ro.product.", "ro.product.vendor."), actual)
            fp = actual.get("ro.build.fingerprint")
            self.assertTrue(fp is None or self.CTS_FP.match(fp), "fingerprint not CTS for bad %s: %r" % (key, fp))

    def test_malformed_existing_fingerprint_rederived(self):  # #190 r3: preserve only a CTS-valid fingerprint
        actual = self.seed("ro.build.fingerprint=a/b\n")
        self.assertNotEqual(actual.get("ro.build.fingerprint"), "a/b")   # the malformed one is refused
        fp = actual.get("ro.build.fingerprint")
        self.assertTrue(fp is None or self.CTS_FP.match(fp), fp)         # a derived one is CTS-valid

    def test_partition_fingerprints_gated(self):  # #190 r5: ro.<partition>.build.fingerprint
        # Build.getFingerprintedPartitions reads each of these; all get the full-fingerprint gate.
        valid = "Brand/name/dev:17/ID/inc:user/release-keys"           # CTS-well-formed, < 92
        overlong = "b" * 80 + "/n/d:r/i/c:user/t"                      # CTS shape but >= 92 chars
        for part in ("vendor", "odm", "product", "system", "system_ext", "bootimage"):
            key = "ro.%s.build.fingerprint" % part
            with self.subTest(part=part):
                self.assertEqual(self.seed(prop_text({key: valid}))[key], valid)   # kept as is
                self.assertNotIn(key, self.seed(prop_text({key: "a/b"})))           # malformed refused
                self.assertNotIn(key, self.seed(prop_text({key: overlong})))        # overlong refused

    def test_version_release_codename_gated(self):  # #190 r5: deriveFingerprint reads release/codename
        for key in ("ro.build.version.release", "ro.build.version.codename"):
            with self.subTest(key=key):
                # a CTS-charset value is kept; a reserved-char one is refused (never published raw)
                self.assertEqual(self.seed(prop_text({key: "15"}))[key], "15")
                self.assertNotIn(key, self.seed(prop_text({key: "a/b"})))

    def test_fingerprint_aggregate_bound(self):  # #190 r5: composed fingerprint must fit PROP_VALUE_MAX
        build = {"ro.build.version.release_or_codename": "r", "ro.build.id": "i",
                 "ro.build.version.incremental": "c", "ro.build.type": "eng", "ro.build.tags": "t"}
        oh = {"ro.product.name": "n", "ro.product.device": "d"}
        # brand=75 -> composed fingerprint is exactly 91 chars -> published normally
        fit = self.seed(prop_text(build), oh={**oh, "ro.product.brand": "b" * 75})
        self.assertEqual(len(fit["ro.build.fingerprint"]), 91)
        self.assertEqual(fit["ro.product.brand"], "b" * 75)
        # brand=76 -> composed would be 92 -> all derive components withheld, no fingerprint, so
        # Java's deriveFingerprint can only rebuild a short all-"unknown" value, never an overlong one.
        over = self.seed(prop_text(build), oh={**oh, "ro.product.brand": "b" * 76})
        self.assertNotIn("ro.build.fingerprint", over)
        for key in list(build) + list(oh) + ["ro.product.brand"]:
            self.assertNotIn(key, over, "%s published despite fingerprint overflow" % key)

    def test_oversized_oh_file_not_published(self):  # #190 r1 C3
        actual = self.seed(oh={"ro.product.model": "m" * 5000})
        self.assertNotIn("ro.product.model", actual)
        self.assertNotIn("ro.product.vendor.model", actual)
        # a non-identity oversized OH value is guarded only by readTrimmed's size cap
        nonid = self.seed(oh={"ro.product.cpu.abilist": "x" * 5000})
        self.assertNotIn("ro.product.cpu.abilist", nonid)

    def test_page_size_seeds_16k_flag(self):  # #190 r1 C4: deployed path seeds the flag from the real page size
        self.assertEqual(self.seed(page=4096).get("ro.product.build.16k_page.enabled"), "false")
        self.assertEqual(self.seed(page=16384).get("ro.product.build.16k_page.enabled"), "true")

    def test_full_components_and_page_size(self):
        brand = "brand"
        config = prop_text({"ro.product.brand": brand, "ro.product.name": "p", "ro.product.device": "d",
                            "ro.build.version.release_or_codename": "r", "ro.build.id": "i",
                            "ro.build.version.incremental": "n", "ro.build.type": "eng", "ro.build.tags": "t"})
        for enabled, page, name in (("true", 4096, "p"), ("false", 16384, "p"), ("true", 16384, "p_16kb")):
            with self.subTest(enabled=enabled, page=page):
                actual = self.seed(config + f"ro.product.build.16k_page.enabled={enabled}\n", page=page)
                self.assertEqual(actual["ro.build.fingerprint"], f"{brand}/{name}/d:r/i/n:eng/t")

    def test_cutils_bool_tokens(self):
        key = "ro.product.build.16k_page.enabled"
        for token in ("1", "y", "yes", "on", "true", "0", "n", "no", "off", "false", "YES", ""):
            with self.subTest(token=token):
                actual = self.seed(prop_text({key: token}), page=16384)
                self.assertEqual("_16kb/" in actual["ro.build.fingerprint"],
                                 token in ("1", "y", "yes", "on", "true"))
                with_true_default = subprocess.check_output([self.binary, "16384", key],
                                                            cwd=self.work, text=True).strip()
                self.assertEqual(with_true_default,
                                 "false" if token in ("0", "n", "no", "off", "false") else "true")

    def test_property_value_max(self):
        key = "persist.test.value"
        self.assertEqual(self.seed(prop_text({key: "a" * 91}))[key], "a" * 91)
        with self.assertRaises(subprocess.CalledProcessError) as rejected:
            self.seed(prop_text({key: "a" * 92}))
        self.assertEqual(rejected.exception.returncode, 1)
        self.assertEqual(self.seed(prop_text({"ro.test.value": "a" * 92}))["ro.test.value"], "a" * 92)

    @unittest.skipUnless(os.environ.get("AOSP_ROOT"), "set AOSP_ROOT to verify upstream sources")
    def test_upstream_contract(self):
        aosp = Path(os.environ["AOSP_ROOT"])
        init = (aosp / "system/core/init/property_service.cpp").read_text()
        gen = (aosp / "build/soong/scripts/gen_build_prop.py").read_text()
        for key, value in BOOT_DEFAULTS.items():
            self.assertRegex(init, r'\{\s*"ro\.boot\.\w+",\s*"' + re.escape(key) + r'",\s*"' + re.escape(value) + '"')
        for key, value in CONSTANTS.items():
            self.assertIn(f'props.append("{key}={value}")', gen)
        java = (aosp / "frameworks/base/core/java/android/os/Build.java").read_text()
        derive = java.split("private static String deriveFingerprint() {", 1)[1].split("return finger;", 1)[0]
        self.assertIn('String finger = SystemProperties.get("ro.build.fingerprint");', derive)
        self.assertIn("if (TextUtils.isEmpty(finger))", derive)


if __name__ == "__main__":
    unittest.main()
