#!/usr/bin/env python3
"""Run the ENOSPC production slices with the sealed M4-02 r6 host witness."""
import argparse
import hashlib
import os
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

PATCH = ROOT / ("src/ohos_patches/foundation/bundlemanager/bundle_framework/"
                "services/bundlemgr/src/rdb/rdb_data_manager.cpp.patch")
RDB_SOURCE = PATCH.relative_to(ROOT / "src/ohos_patches").with_suffix("")
RDB_HEADER_PATCH = PATCH.parents[2] / "include/rdb/rdb_data_manager.h.patch"
SQLITE_CONNECTION = ("foundation/distributeddatamgr/relational_store/"
                     "frameworks/native/rdb/src/sqlite_connection.cpp")
R6_OH_MANIFEST = "d8f3cd0a72624253fbe20a791381a7bffe3e915863e9f3985dea887df93ccf80"
R6_FILES = {
    "fixture.cpp": "650491c84189f095fcd1d2deee679d349cb9a3bdcc4255b6aed3d5ce319c4701",
    "build.py": "61eed8dd3d475d61b3a8590de0c3c0ac4f77edc7e391e9dd6e1e146ee4f11000",
}
# Each mutant is compiled independently and must trigger a named behavior failure.
MUTANTS = {
    "BR1": ("invalid-proof", "pending && !IsRestoreDigest(proof)", "false"),
    "BR2": ("write-enospc", "if (!valid) {\n        (void)unlinkat(dir, temporary, 0);",
            "if (!valid) {"),
    "BR3": ("sync-enospc", "&& fsync(marker) == 0;\n    struct stat markerEntry",
            "&& (fsync(marker), true);\n    struct stat markerEntry"),
    "BR4": ("short-size", "markerEntry.st_size == static_cast<off_t>(proof.size())", "true"),
    "BR5": ("incomplete-bound", "!binding.complete || !binding.IsBound()", "!binding.IsBound()"),
    "BR6": ("changed-rows", "GetBundleRestoreProof(evidence, &primaryEntry, legacy) != expected",
            "false"),
    "BR7": ("restoring", "if (!BundleRestoreSettled(dir)) {\n            return restoreError;",
            "if (false) {\n            return restoreError;"),
    "BR8": ("valid-bound", "unlinkat(dir, BUNDLE_RESTORE_PENDING, 0) != 0 ||\n            fsync(dir)",
            "false ||\n            fsync(dir)"),
}
EXTRA_MUTANTS = {
    "C4": ("linked-pending", "trustedPending && pendingEntry.st_size == 0",
           "hasPending && S_ISREG(pendingEntry.st_mode) && pendingEntry.st_size == 0"),
    "C5-LINK": ("linked-bound", "entry.st_nlink != 1 || (entry.st_mode & (S_IWGRP | S_IWOTH)) != 0",
                "(entry.st_mode & (S_IWGRP | S_IWOTH)) != 0"),
    "C5-MODE": ("group-bound", "entry.st_nlink != 1 || (entry.st_mode & (S_IWGRP | S_IWOTH)) != 0",
                "entry.st_nlink != 1"),
    "C5-FD": ("swap-bound", "const auto readback = ReadRestoreBindingFd(boundRecord);",
              "const auto readback = ReadRestoreBinding(dir);"),
    "BR3-ORDER": ("sync-enospc", "TransferRestoreProof(marker, proof, true) && fsync(marker) == 0",
                  "fsync(marker) == 0 && TransferRestoreProof(marker, proof, true)"),
    "HEALTHY-EMPTY": ("healthy-replica-enospc", "if (emptyReplica) {\n                // An empty replica", "if (restoreProof.empty()) {\n                // An empty replica"),
    "OPEN-IDENTITY": ("both-empty", "return BundlePrimaryIdentity(originalPrimary);", 'return std::string("0:0");'),
    "EMPTY-NO-CREATE": ("primary-gone-before-open",
                        "if (emptyReplica) {\n        rdbStoreConfig.SetCreateNecessary(false);",
                        "if (emptyReplica) {"),
    "EMPTY-MODE": ("both-empty-mode",
                   "!CheckRecoveredBundleIntegrity(primaryEvidence, originalPrimary) ||\n                    "
                   "!SameRestoreObject(bundleDir, BUNDLE_PRIMARY, originalPrimary)",
                   "!CheckRecoveredBundleIntegrity(primaryEvidence, originalPrimary) ||\n                    "
                   "!SameRestoreFile(bundleDir, BUNDLE_PRIMARY, originalPrimary)"),
    "EMPTY-INTEGRITY": ("empty-integrity-eio", "!CheckRecoveredBundleIntegrity(primaryEvidence, originalPrimary)",
                        "(CheckRecoveredBundleIntegrity(primaryEvidence, originalPrimary), false)"),
    "OPEN-GATE": ("retirement-gate-busy", "if (bundleDir >= 0 && !openGate.Acquire(bundleDir, openMode)) {",
                  "if (false) {"),
    "OPEN-SHARED": ("cold-open-shared-gate", "const int openMode = hasReplica ? LOCK_EX : LOCK_SH;",
                    "const int openMode = LOCK_EX;"),
    "EMPTY-REPLICA-EIO": ("replica-open-eio-failure-marker-enospc",
                         "if (emptyPending && !replicaConfirmed->load()) {",
                         "if (false) {"),
    "EMPTY-REPLICA-STALE-ROWS": ("empty-pending-stale-replica-rows",
                                 "args.front() == expectedReplica && args.back() == expectedDigest",
                                 "args.front() == expectedReplica"),
    "EMPTY-REPLICA-POSIX-LOCK": ("empty-pending-live-replica-lock",
                                 "openat(dir, BUNDLE_REPLICA, O_PATH | O_NOFOLLOW | O_CLOEXEC)",
                                 "openat(dir, BUNDLE_REPLICA, O_RDONLY | O_NOFOLLOW | O_CLOEXEC)"),
    "SHARED-REPLICA-WINDOW": ("shared-replica-window", "if (openMode != LOCK_EX) {", "if (false) {"),
    "PUBLISH-SYNC": ("publish-dir-sync-eio", "if (published && !replace && std::string(name) == BUNDLE_RESTORE_PENDING &&",
                     "if (false && published && !replace && std::string(name) == BUNDLE_RESTORE_PENDING &&"),
    "WORKER-OPEN": ("worker-open-eio", "hasNativeMarker || workerError != ENOENT", "hasNativeMarker"),
    "RESET-GATE": ("security-reset-gate", "resetBmsSecurity = true;",
                   "InstalldClient::GetInstance()->ResetBmsDBSecurity();"),
    "CACHED-SYNC": ("cached-retirement-eio", "&& (FileIsAbsent(dir, BUNDLE_RESTORE_BOUND) || fsync(dir) == 0)",
                    ""),
    "EMPTY-REPLICA-CONSTANT-RECEIPT": ("empty-pending-reopen-with-live-consumer",
                                       "std::to_string(++receiptSequence)", 'std::string("1")'),
}
HA_MUTANTS = {
    "EMPTY-REPLICA-UNSYNCED-WAL": ("empty-pending-replica-wal",
                                  "const bool durable = checkpointed &&", "const bool durable ="),
    "EMPTY-REPLICA-IGNORE-SYNC": ("empty-pending-replica-sync-eio",
                                  'sqlite3_file_control(db, "main", BMS_RESTORE_FILE_SYNC, nullptr) == SQLITE_OK;',
                                  '(sqlite3_file_control(db, "main", BMS_RESTORE_FILE_SYNC, nullptr), true);'),
    "EMPTY-REPLICA-RECEIPT-NAMESPACE": ("empty-pending-private-receipt-namespace",
                                      'if (it.first.rfind("bms_restore_replica_opened.", 0) == 0) {',
                                      'if (false) {'),
    "EMPTY-REPLICA-NO-RECEIPT": ("valid-bound", "receipt->second.function_({identity, proof});",
                                 "(void)identity;"),
    "EMPTY-REPLICA-SCHEMA": ("empty-pending-wrong-replica-schema",
                             "schema == replicaSchemaValue", "true"),
    "EMPTY-REPLICA-SCHEMA-DEPENDENCY": ("empty-pending-replica-schema-dependency",
                             "(SELECT count(*) FROM main.sqlite_master) = 2",
                             "(SELECT count(*) FROM main.sqlite_master WHERE type <> 'trigger') = 2"),
    "EMPTY-REPLICA-INTEGRITY": ("empty-pending-replica-integrity-denied",
                                'status == E_OK && static_cast<std::string>(integrity) == "ok" && ',
                                ""),
    "EMPTY-REPLICA-EXTRA-SCHEMA": ("empty-pending-replica-extra-table",
        '''"SELECT sql FROM main.sqlite_master"
                " WHERE type='table' AND name='installed_bundle' AND tbl_name='installed_bundle'"
                " AND (SELECT count(*) FROM main.sqlite_master) = 2"
                " AND EXISTS (SELECT 1 FROM main.sqlite_master WHERE type='index'"
                " AND name='sqlite_autoindex_installed_bundle_1' AND tbl_name='installed_bundle' AND sql IS NULL)"''',
        '''"SELECT sql FROM main.sqlite_master WHERE type='table' AND name='installed_bundle'"
                " AND NOT EXISTS (SELECT 1 FROM main.sqlite_master"
                " WHERE tbl_name='installed_bundle' AND type IN ('trigger','index') AND sql IS NOT NULL)"'''),
    "EMPTY-PRIMARY-EXTRA-SCHEMA": ("empty-pending-primary-extra-view",
        "conn->ExecuteForValue(schemaQuery)",
        '''conn->ExecuteForValue("SELECT sql FROM main.sqlite_master WHERE type='table' AND name='installed_bundle'")'''),
}
HA_OPEN_MUTANTS = {
    "OPEN-DATABASE-REGISTER-RECEIPT": ("production-open-private-receipt-namespace",
        'const auto expected = functions.find("bms_restore_expected_primary");',
        '''const auto receipt = functions.lower_bound("bms_restore_replica_opened.");
        if (receipt != functions.end() && receipt->first.rfind("bms_restore_replica_opened.", 0) == 0) {
            const auto registered = sqlite3_create_function_v2(dbHandle_, receipt->first.c_str(),
                receipt->second.argc_, SQLITE_UTF8, nullptr,
                [](sqlite3_context *ctx, int, sqlite3_value **) { sqlite3_result_int(ctx, 1); },
                nullptr, nullptr, nullptr);
            assert(registered == SQLITE_OK);
        }
        const auto expected = functions.find("bms_restore_expected_primary");'''),
}
CASES = (
    "empty-proof", "replica-enospc", "sync-eio", "missing-bound", "changed-inode", "failed-marker",
    "linked-pending", "group-pending", "world-pending", "linked-bound", "group-bound", "world-bound",
    "linked-proof", "swap-bound", "healthy-empty-replica", "failed-empty-replica", "both-empty",
    "empty-retirement-eio", "legacy-retirement-eio", "legacy-native-sync-eio", "healthy-bound",
    "healthy-bound-wal", "untrusted-journal", "worker-dir-eio", "empty-pending-missing-replica",
    "empty-pending-zero-replica",
    "empty-pending-reopen-with-live-consumer", "empty-pending-integer-replica-rows",
    "empty-pending-replica-extra-view", "empty-pending-shadowed-replica-integrity",
)


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"expected one production/fixture anchor: {before!r}")
    return source.replace(before, after, 1)


def section(source, start, end):
    offset = source.index(start)
    return source[offset:source.index(end, offset)]


def run(command, cwd, label, output, expected=0):
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, timeout=300)
    for suffix, contents in (
        ("cmd", shlex.join(command) + "\n"), ("stdout", result.stdout),
        ("stderr", result.stderr), ("rc", f"{result.returncode}\n"),
    ):
        (output / f"{label}.{suffix}").write_text(contents)
    if result.returncode != expected:
        raise RuntimeError(f"{label}: rc={result.returncode}, expected={expected}\n"
                           f"{result.stdout}{result.stderr}")
    return result.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    mutants = {**MUTANTS, **EXTRA_MUTANTS}
    if args.selftest_mutations and mutanchors is not None and mutanchors.only():
        # These sites are in inserted code. Separate hunks so an anchor
        # cannot be made up of lines that are disjoint after patching.
        native_patch = ROOT / "src/ohos_patches" / (SQLITE_CONNECTION + ".patch")
        for patch, variants in ((PATCH, mutants), (native_patch, HA_MUTANTS | HA_OPEN_MUTANTS)):
            inserted = "\n".join(line[1:] if line.startswith(("+", " ")) and not line.startswith("+++")
                                 else "\0" for line in patch.read_text().splitlines())
            for name, (_, before, _) in variants.items():
                mutanchors.check(name, inserted, before)
        mutanchors.done(len(mutants) + len(HA_MUTANTS) + len(HA_OPEN_MUTANTS))
    if hostreq.host_os() != "Linux":
        hostreq.skip(Path(__file__).name, "requires Linux C++ witness")
    witness_dir = os.environ.get("BMS_R6_WITNESS")
    if not witness_dir:
        hostreq.skip(Path(__file__).name, "set BMS_R6_WITNESS to the sealed r6 witness directory")
    witness = Path(witness_dir).resolve()
    for name, expected in R6_FILES.items():
        actual = hashlib.sha256((witness / name).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"r6 witness digest mismatch: {name}: {actual}")
    oh = Path(os.environ.get("BMS_ENOSPC_OH_ROOT", str(witness.parent / "stock"))).resolve()
    manifest = (witness.parent / "OH-SOURCES.sha256").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != R6_OH_MANIFEST:
        raise RuntimeError("r6 OH source manifest digest mismatch")
    for line in manifest.decode("ascii").splitlines():
        expected, name = line.split(maxsplit=1)
        if hashlib.sha256((oh / name).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"r6 OH source digest mismatch: {name}")
    with tempfile.TemporaryDirectory(prefix="bms-enospc-") as private:
        work = Path(private)
        output = Path(os.environ.get("BMS_ENOSPC_OUT", private)).resolve()
        if output != work:
            output.mkdir(parents=True)
        run([sys.executable, "-B", str(witness / "build.py"), str(ROOT / "src/ohos_patches"),
             str(oh), str(work)], work, "materialize", output)
        native = (work / SQLITE_CONNECTION).read_text()
        open_database = section(native, "int32_t SqliteConnection::OpenDatabase(",
                                "int SqliteConnection::SetCustomFunctions(")
        (work / "ha-open-production.inc").write_text(open_database)
        (output / "open-database.production.cpp").write_text(open_database)
        connection = "std::pair<int32_t, std::shared_ptr<SqliteConnection>> SqliteConnection::"
        ha = section(native, connection + "CreateSlaveConnection(",
                     "RdbStoreConfig SqliteConnection::GetSlaveRdbStoreConfig(")
        ha += section(native, "int SqliteConnection::SetCustomFunctions(", "int SqliteConnection::Configure(")
        ha += section(native, "static std::string BmsNormalizeSchema(", "\n#endif") + "\n"
        ha += section(native, connection + "InnerCreate(", "int SqliteConnection::VerifySlaveIntegrity(")
        (work / "ha-production.inc").write_text(ha.replace(
            'config.GetPath() == "/data/service/el1/public/bms/bundle_manager_service/bmsdb.db"',
            "config.GetPath() == witnessPrimaryPath"))
        fixture = (witness / "fixture.cpp").read_text()
        fixture = ("#include <atomic>\n#include <cctype>\n#include <dlfcn.h>\n#include <optional>\n"
                   "#include <string_view>\n#include <utility>\n") + fixture
        rdb = (work / RDB_SOURCE).read_text()
        guard_header = "\n".join(line[1:] for line in RDB_HEADER_PATCH.read_text().splitlines()
                                 if line.startswith("+") and not line.startswith("+++"))
        guard_declaration = section(guard_header, "class BundleInstallRestoreGuard {", "\n#endif")
        guard_declaration = guard_declaration.replace("ServiceConstants::BUNDLE_MANAGER_SERVICE_PATH", '"."')
        guard_constant = section(rdb, "constexpr char BUNDLE_RESTORE_GATE", "\n")
        fixture = replace_once(fixture, "class BundleRestoreGate;",
                               "class BundleRestoreGate;\n" + guard_constant + "\n" + guard_declaration)
        guard_definition = section(rdb, "namespace {\nthread_local const BundleInstallRestoreGuard", "\n#endif")
        production = work / "production.inc"
        marker = "ErrCode RdbDataManager::GetRdbStoreFromNative()"
        production.write_text(replace_once(production.read_text(), marker, guard_definition + "\n\n" + marker))
        fixture = replace_once(fixture, "struct InstalldClient {", "static void ObserveSecurityReset();\nstruct InstalldClient {")
        fixture = replace_once(fixture, "void ResetBmsDBSecurity() {}", "void ResetBmsDBSecurity() { ObserveSecurityReset(); }")
        fixture = replace_once(fixture, "struct RdbStore : RdbStoreImpl {", """static bool failRestoreIntegrity;
static unsigned failedRestoreIntegrityReads;
struct RdbStore : RdbStoreImpl {""")
        fixture = replace_once(fixture, "        const int status = sqlite3_prepare_v2(db, sql.c_str(), -1, &stmt, nullptr);",
                               """        if (failRestoreIntegrity && sql.find("SELECT integrity_check FROM pragma_integrity_check") == 0) {
            ++failedRestoreIntegrityReads;
            return nullptr;
        }
        const int status = sqlite3_prepare_v2(db, sql.c_str(), -1, &stmt, nullptr);""")
        fixture = replace_once(fixture, "void SetCreateNecessary(bool) {}",
                               "bool createNecessary = true;\n    void SetCreateNecessary(bool b) { createNecessary = b; }")
        fixture = replace_once(fixture, "struct ScalarInfo { Scalar function_; };",
                               "struct ScalarInfo { Scalar function_; int argc_; };")
        fixture = replace_once(fixture, "const std::string &name, int, Scalar fn",
                               "const std::string &name, int argc, Scalar fn")
        fixture = replace_once(fixture, "functions[name] = {std::move(fn)};",
                               "functions[name] = {std::move(fn), argc};")
        fixture = replace_once(fixture, "Open(cfg.path, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE);",
                               "Open(cfg.path, SQLITE_OPEN_READWRITE | (cfg.createNecessary ? SQLITE_OPEN_CREATE : 0));")
        fixture = replace_once(fixture, "    int GetDBType() const { return 0; }",
                               '    int GetDBType() const { return 0; }\n'
                               '    std::string GetBundleName() const { return {}; }')
        fixture = replace_once(fixture, "enum class HAMode { SINGLE, MAIN_REPLICA };",
                               "enum class HAMode { SINGLE, MAIN_REPLICA, MANUAL_TRIGGER };")
        fixture = replace_once(fixture, "    static bool IsSlaveInvalid(const std::string &);",
                               """    static bool IsSlaveInvalid(const std::string &);
    static bool IsSlaveInterrupted(const std::string &path) {
        return fs::exists(path + "-slaveInterrupt");
    }
    static size_t DeleteFolder(const std::string &path) { return fs::remove_all(path); }
    static std::string GetParentModes(const std::string &) { return {}; }
    static std::string GetFileStatInfo(const DistributedRdb::RdbDebugInfo &) { return {}; }
    static std::string Anonymous(const std::string &s) { return s; }""")
        fixture = replace_once(fixture, "struct Reportor {",
                               "struct Reportor { static void ReportFault(...) {}")
        fixture = replace_once(fixture, "struct Connection {", """struct DebugInfo;
struct Connection {
    static std::map<std::string, DebugInfo> Collect(const RdbStoreConfig &);""")
        fixture = replace_once(fixture, "struct RdbStore : RdbStoreImpl {",
                               '#include "bms_restore_enospc_ha.cpp"\nstruct RdbStore : RdbStoreImpl {')
        fixture = replace_once(fixture, "struct RdbHelper {", """static unsigned replicaOpenFailures;
static std::map<std::string, std::pair<std::vector<std::string>, std::weak_ptr<RdbStore>>> haStoreCache;
static bool failReplica;
static bool normalizePrimaryModeOnRead;
static bool removePrimaryBeforeWritableOpen;
struct RdbHelper {""")
        fixture = replace_once(fixture, """            store->db = Open(cfg.path, SQLITE_OPEN_READWRITE);
            assert(store->db != nullptr);
        }
        err = E_OK;""", """            store->db = Open(cfg.path, SQLITE_OPEN_READWRITE);
            assert(store->db != nullptr);
#ifdef HAS_R5
            if (cfg.expectedPrimary &&
                BmsNativePrimaryIdentity(store->db) != cfg.expectedPrimary({})) {
                err = E_DATABASE_BUSY;
                sqlite3_close(store->db);
                store->db = nullptr;
                return nullptr;
            }
#endif
        }
        err = E_OK;""")
        fixture = replace_once(fixture, "    sqlite3 *db = nullptr;\n};\nstatic unsigned replicaOpenFailures;",
                               """    sqlite3 *db = nullptr;
    std::shared_ptr<SqliteConnection> nativeHa;
};
static unsigned replicaOpenFailures;""")
        fixture = replace_once(fixture, "        if (cfg.readOnly) {",
                               """        if (cfg.readOnly) {
            // OH's one-entry-per-path weak cache is replaced by this evidence open.
            haStoreCache.erase(cfg.path);""")
        fixture = replace_once(fixture, "            store->connectionPool_ = ConnectionPool::Create(store->configHolder_, cfg, err);\n            if (store->connectionPool_ == nullptr) {",
                               """            if (version == -1 && cfg.expectedPrimary && cfg.ha == HAMode::MAIN_REPLICA &&
                (failReplicaOpen || HasReplicaReceipt(cfg))) {
                for (const auto &[name, _] : cfg.functions) {
                    if (name.rfind("bms_restore_replica_opened.", 0) == 0) haReceiptNames.push_back(name);
                }
                std::vector<std::string> names;
                for (const auto &function : cfg.functions) {
                    names.push_back(function.first);
                }
                auto &entry = haStoreCache[cfg.path];
                if (auto cached = entry.second.lock(); cached != nullptr && entry.first == names) {
                    ++haCacheHits;
                    err = E_OK;
                    return cached;
                }
                auto [status, connection] = OpenRestoreHa(cfg);
                err = status;
                if (err != E_OK || connection == nullptr) {
                    return nullptr;
                }
                store->nativeHa = connection;
                store->db = std::exchange(connection->dbHandle_, nullptr);
                entry = {std::move(names), store};
                return store;
            }
            store->connectionPool_ = ConnectionPool::Create(store->configHolder_, cfg, err);
            if (store->connectionPool_ == nullptr) {""")
        fixture = replace_once(fixture, "const std::map<int, int> RDB_ERR_MAP",
                               '#include "bms_restore_enospc_fopen.cpp"\nconst std::map<int, int> RDB_ERR_MAP')
        fixture = replace_once(fixture, "        if (cfg.readOnly) {", """        if (cfg.readOnly) {
            if (failReplica && fs::path(cfg.path).filename() == "bmsdb_slave.db") {
                ++replicaOpenFailures;
                err = E_SQLITE_IOERR;
                errno = ENOSPC;
                return nullptr;
            }""")
        fixture = replace_once(fixture, "            ++writableOpens;",
                               """            ++writableOpens;
            if (removePrimaryBeforeWritableOpen) {
                assert(!cfg.readOnly && fs::remove(cfg.path));
                removePrimaryBeforeWritableOpen = false;
            }""")
        fixture = replace_once(fixture, "        if (cfg.readOnly) {\n",
                               """        if (cfg.readOnly) {
            if (normalizePrimaryModeOnRead && cfg.path == witnessPrimaryPath) {
                assert(chmod(cfg.path.c_str(), 0640) == 0);
            }
""")
        fixture = replace_once(fixture, '#define fsync TestFsync\n',
                               '#include "bms_restore_enospc.cpp"\n')
        fixture = replace_once(fixture, "struct Allocation {",
                               '#include "bms_restore_enospc_cases.cpp"\nstruct Allocation {')
        fixture = replace_once(fixture, "    witnessPrimaryPath = primary;",
                               '''    witnessPrimaryPath = primary;
    if (phase == "enospc") return RunEnospc(scenario, dir);''')
        (work / "fixture.cpp").write_text(fixture)
        run(["cc", "-O1", "-pthread", "-c", "third_party/sqlite/src/sqlite3.c", "-o", "sqlite.o"],
            work, "compile-sqlite", output)

        def compile_fixture(label):
            run(["c++", "-std=c++17", "-DOH_ADAPTER_ANDROID", "-I", str(oh / "third_party/sqlite/include"),
                 "-I", str(work), "-I", str(HERE / "fixtures"), "fixture.cpp", "sqlite.o", "-lcrypto", "-ldl", "-pthread",
                 "-o", "witness"], work, label, output)

        def check(label, scenario, expected):
            sandbox = work / label
            sandbox.mkdir()
            result = run([str(work / "witness"), "enospc", scenario, str(sandbox)],
                         work, label, output, expected)
            print(f"{label} {scenario} rc={expected} {result}", flush=True)

        compile_fixture("compile-base")
        for case in dict.fromkeys([case for case, _, _ in (mutants | HA_MUTANTS | HA_OPEN_MUTANTS).values()]
                                  + list(CASES)):
            check(case, case, 0)

        if args.selftest_mutations:
            for source, variants in (("production.inc", mutants), ("ha-production.inc", HA_MUTANTS),
                                     ("ha-open-production.inc", HA_OPEN_MUTANTS)):
                production = work / source
                original = production.read_text()
                for name, (scenario, before, after) in variants.items():
                    production.write_text(replace_once(original, before, after))
                    compile_fixture(f"compile-{name}")
                    check(name, scenario, 10)
                    if name == "EMPTY-REPLICA-EXTRA-SCHEMA":
                        check(f"{name}-VIEW", "empty-pending-replica-extra-view", 10)
                    print(f"{name} KILLED {scenario}", flush=True)
                production.write_text(original)
            print(f"BR-MUTANTS {len(MUTANTS)}/{len(MUTANTS)} KILLED", flush=True)
            print(f"EXTRA-MUTANTS {len(EXTRA_MUTANTS)}/{len(EXTRA_MUTANTS)} KILLED", flush=True)
            ha_total = len(HA_MUTANTS) + len(HA_OPEN_MUTANTS)
            print(f"HA-MUTANTS {ha_total}/{ha_total} KILLED", flush=True)


if __name__ == "__main__":
    main()
