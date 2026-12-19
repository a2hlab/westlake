#!/usr/bin/env python3
"""Exercise the native install mapper's cross-account authorization boundary."""
import argparse
import json
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
JNI = ROOT / "src/framework/app-bridge/package-manager/jni"
JSON_INCLUDE = ROOT / "src/framework/oh-kit/mmi/pristine/third_party/json/single_include"
DEVICE_DEFS = '"/system/etc/access_token/permission_definitions.json"'
GUARD = "if (ohPerm == kCrossLocalAccounts) {"
NORMAL_FALLBACK = "return kNotNormal.find(ohPermission) == kNotNormal.end();"
REVERSE_MAP = 'const auto& map = GetOHToAndroidMap();'
MUTATIONS = (
    ("XUSER-GENERIC-GRANT", GUARD, "if (false) {", "generic-install",
     "FAIL generic-install: cross-account permission entered ordinary install"),
    ("XUSER-DISABLE-NORMAL-FALLBACK", NORMAL_FALLBACK, "return false;", "offline-fallback",
     "FAIL offline-fallback: ordinary INTERNET or INSTALL_BUNDLE handling changed"),
    ("XUSER-FULL-ALIAS", GUARD,
     'if (ohPerm == kCrossLocalAccounts && androidPerm == "android.permission.INTERACT_ACROSS_USERS") {',
     "generic-full-only", "FAIL generic-full-only: cross-account permission entered ordinary install"),
    ("XUSER-OVERBROAD-FALLBACK", NORMAL_FALLBACK, "return ohPermission != kCrossLocalAccounts;",
     "offline-fallback", "FAIL offline-fallback: ordinary INTERNET or INSTALL_BUNDLE handling changed"),
    ("XUSER-REVERSE-ALIAS", REVERSE_MAP, 'return "android.permission.INTERACT_ACROSS_USERS";\n    ' + REVERSE_MAP,
     "mapping", "FAIL mapping: incorrect cross-account aliases or fallback"),
)
DRIVER = r"""
#include "permission_mapper.h"
#include <iostream>
#include <vector>

int main(int, char** argv) {
    using oh_adapter::PermissionMapper;
    const std::string appPermission = "android.permission.INTERACT_ACROSS_USERS";
    const std::string fullPermission = appPermission + "_FULL";
    const std::string localAccounts = "ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS";
    const std::string scenario = argv[1];
    if (scenario == "mapping") {
        if (PermissionMapper::MapToOH(appPermission) != localAccounts
            || PermissionMapper::MapToOH(fullPermission) != localAccounts
            || PermissionMapper::MapToAndroid(localAccounts) != appPermission
            || PermissionMapper::MapToAndroid("ohos.permission.INTERNET") != "android.permission.INTERNET"
            || PermissionMapper::IsNormalLevelFallback(localAccounts)
            || PermissionMapper::IsAclAllowed(localAccounts)) {
            std::cerr << "FAIL mapping: incorrect cross-account aliases or fallback\n";
            return 10;
        }
        return 0;
    }
    oh_adapter::MapDeclaredStats stats;
    if (scenario == "offline-fallback" || scenario == "offline-full-only") {
        const auto& permission = scenario == "offline-fallback" ? appPermission : fullPermission;
        const auto perms = PermissionMapper::MapDeclared(
            {permission, "android.permission.INTERNET", "android.permission.REQUEST_INSTALL_PACKAGES"}, &stats);
        if (stats.usedDeviceDefs || stats.aboveNormal != 2 || perms.size() != 1
            || perms[0].name != "ohos.permission.INTERNET" || !perms[0].systemGrant || perms[0].acl) {
            std::cerr << "FAIL " << scenario << ": ordinary INTERNET or INSTALL_BUNDLE handling changed\n";
            return 10;
        }
        return 0;
    }
    std::vector<std::string> declarations = {"android.permission.INTERNET", "android.permission.READ_MEDIA_AUDIO"};
    const bool both = scenario != "generic-full-only";
    const bool basicFirst = scenario == "generic-install";
    declarations.push_back(basicFirst ? appPermission : fullPermission);
    if (both) declarations.push_back(basicFirst ? fullPermission : appPermission);
    const auto perms = PermissionMapper::MapDeclared(declarations, &stats);
    for (const auto& permission : perms) {
        if (permission.name == localAccounts) {
            std::cerr << "FAIL " << scenario << ": cross-account permission entered ordinary install\n";
            return 10;
        }
    }
    if (!stats.usedDeviceDefs || stats.aboveNormal != 1 || stats.duplicates != (both ? 1 : 0) || perms.size() != 2
        || perms[0].name != "ohos.permission.INTERNET" || !perms[0].systemGrant || perms[0].acl
        || perms[1].name != "ohos.permission.READ_AUDIO" || perms[1].systemGrant || !perms[1].acl) {
        std::cerr << "FAIL " << scenario << ": ordinary grants or accounting changed\n";
        return 10;
    }
}
"""


def compile_fixture(directory, compiler, source, with_definitions):
    fixture = directory / "permission_definitions.json"
    if with_definitions:
        fixture.write_text("""{"definePermissions":[
        {"name":"ohos.permission.INTERACT_ACROSS_LOCAL_ACCOUNTS","availableLevel":"normal","grantMode":"system_grant"},
        {"name":"ohos.permission.INTERNET","availableLevel":"normal","grantMode":"system_grant"},
        {"name":"ohos.permission.READ_AUDIO","availableLevel":"system_basic","grantMode":"user_grant"}]}""")
    elif fixture.exists():
        fixture.unlink()
    if source.count(DEVICE_DEFS) != 1:
        raise ValueError("device definitions fixture anchor is not unique")
    mapper = directory / "permission_mapper.cpp"
    mapper.write_text(source.replace(DEVICE_DEFS, json.dumps(str(fixture)), 1))
    driver = directory / "probe.cpp"
    driver.write_text(DRIVER)
    probe = directory / "probe"
    subprocess.run([*compiler, "-std=c++17", "-I", str(JNI), "-I", str(JSON_INCLUDE),
                    str(mapper), str(driver), "-o", str(probe)], check=True)
    return probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    text = (JNI / "permission_mapper.cpp").read_text()
    if args.selftest_mutations and mutanchors is not None and mutanchors.only():
        for label, anchor, _, _, _ in MUTATIONS:
            mutanchors.check(label, text, anchor)
        mutanchors.done(len(MUTATIONS))
    compiler = shlex.split(os.environ.get("CXX", "c++"))
    if not compiler or not shutil.which(compiler[0]):
        hostreq.skip(Path(__file__).name, "C++ compiler required")
    with tempfile.TemporaryDirectory(prefix="xuser-mapper-") as temp:
        directory = Path(temp)
        probe = compile_fixture(directory, compiler, text, with_definitions=True)
        for case in ("mapping", "generic-install", "generic-full-first", "generic-full-only"):
            subprocess.run([str(probe), case], check=True)
            print(f"PASS {case}", flush=True)
        (directory / "permission_definitions.json").unlink()
        for case in ("offline-fallback", "offline-full-only"):
            subprocess.run([str(probe), case], check=True)
            print(f"PASS {case}", flush=True)
        if args.selftest_mutations:
            for label, anchor, replacement, case, expected in MUTATIONS:
                if text.count(anchor) != 1:
                    raise ValueError(f"{label} mutation anchor is not unique")
                mutant = compile_fixture(directory, compiler, text.replace(anchor, replacement, 1),
                                         with_definitions=case != "offline-fallback")
                result = subprocess.run([str(mutant), case], text=True, capture_output=True)
                if (result.returncode, result.stderr.strip()) != (10, expected):
                    raise RuntimeError(f"{label} rc={result.returncode}: {result.stderr}")
                print(f"{label} KILLED {case} rc={result.returncode}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
