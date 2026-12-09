#!/usr/bin/env python3
"""Run the production account removal dispatch, worker and completion on a host."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import hostreq

BMS = Path("foundation/bundlemanager/bundle_framework/services/bundlemgr")
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tool/tests/data/m402_account/worker.cpp"

CASES = {
    "main-and-clones": (0, 0),
    "missing-package": (0, 0),
    "missing-user-installation": (0, 0),
    "remaining-registration": (0, 0),
    "clone-failure": (0, 0),
    "clone-replaced-before-removal": (0, 0),
    "new-request-finds-missing": (0, 0),
    "worker-failure": (0, 0),
    "disabled-app": (0, 0),
    "driver-removal-keeps-user": (0, 0),
    "inventory-read-failed": (0, 0),
    "inventory-cache-mismatch": (0, 0),
    "inventory-invalid-row": (0, 0),
    "inventory-duplicate-name": (0, 0),
    "proven-empty": (0, 0),
    "startup-unproved-account": (0, 0),
    "startup-restores-confirmed-user": (0, 0),
    "receiver-allocation-failed": (0, 0),
    "dispatch-rejected-no-callback": (0, 0),
    "dispatch-rejected-with-callback": (0, 0),
    "ordinary-retained-data": (0, 0),
    "clone-cleanup-failure": (0, 0),
    "clone-inventory-write-failure": (0, 0),
    "clone-inventory-same-count": (0, 0),
    "legacy-no-id": (1, 0),
    "no-id-no-lock": (1, 0),
    "no-id-direct": (1, 0),
    "wrong-id": (1, 0),
    "wrong-generation": (1, 0),
    "wrong-phase": (1, 0),
    "not-prepared": (1, 0),
    "inventory-unproved": (1, 0),
    "admitted-inventory-mismatch": (1, 0),
    "unconfigured-authority": (1, 0),
}


def section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def method(text, signature):
    return section(text, signature, "\n}\n") + "\n}\n"


def materialize(repo, oh_root, scratch, component):
    relative = BMS / component
    source = scratch / relative
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes((oh_root / relative).read_bytes())
    patch = repo / "src/ohos_patches" / (str(relative) + ".patch")
    if patch.exists():
        subprocess.run(["patch", "-F0", "--batch", "-p1", "-i", str(patch)], cwd=scratch, check=True,
                       stdout=subprocess.DEVNULL)
    return source.read_text()


def generate(repo, oh_root, scratch):
    users = materialize(repo, oh_root, scratch, "src/bundle_user_mgr_host_impl.cpp")
    worker = materialize(repo, oh_root, scratch, "src/bundle_installer.cpp")
    service = materialize(repo, oh_root, scratch, "src/bundle_mgr_service.cpp")
    account = materialize(repo, oh_root, scratch, "src/account_helper.cpp")
    account_header = materialize(repo, oh_root, scratch, "include/account_helper.h")
    user_header = materialize(repo, oh_root, scratch, "include/bundle_user_mgr_host_impl.h")
    guarded = "class AccountRemovalAuthority" in user_header
    account_decls = ""
    if guarded:
        account_decls = "#define GUARDED_ACCOUNT_REMOVE\n"
        account_decls += section(user_header, "struct AccountRemovalRequest {", "\n#endif") + "\n"
        account_decls += section(account_header, "enum class StartupAccountState", "\n#endif") + "\n"
    (scratch / "account-removal-decls.inc").write_text(account_decls)
    base = materialize(repo, oh_root, scratch, "src/base_bundle_installer.cpp")
    data = materialize(repo, oh_root, scratch, "src/bundle_data_mgr.cpp")
    inner = materialize(repo, oh_root, scratch, "src/inner_bundle_info.cpp")
    storage_interface = materialize(repo, oh_root, scratch, "include/bundle_data_storage_interface.h")
    storage = materialize(repo, oh_root, scratch, "src/bundle_data_storage_rdb.cpp")
    clones = materialize(repo, oh_root, scratch, "src/clone/bundle_clone_installer.cpp")
    promise = (oh_root / BMS / "include/bundle_promise.h").read_text()

    classes = [section(promise, "class BundlePromise {", "\n};") + "\n};\n"]
    classes.append(section(users, "class UserReceiverImpl", "\n};") + "\n};\n")
    for name in ("AccountUninstallResults", "AccountUninstallReceiver"):
        start = "class " + name
        if start in users:
            classes.append(section(users, start, "\n};") + "\n};\n")
    (scratch / "classes.inc").write_text("\n".join(classes))

    # Execute production clone removal, including its registration write and
    # synchronous directory cleanup. Stub the service and storage boundaries.
    verify = ""
    if "static ErrCode VerifyAccountBundleRemoval(" in base:
        verify = "#define VERIFY_ACCOUNT_REMOVAL\n" + method(base, "static ErrCode VerifyAccountBundleRemoval(")
    begin = "    std::shared_ptr<BundleCloneInstaller> cloneInstaller = std::make_shared<BundleCloneInstaller>();"
    end = "    // Uninstall all CLI sandbox apps"
    clone_call = section(method(base, "ErrCode BaseBundleInstaller::ProcessBundleUninstall("), begin, end)
    (scratch / "process-clones.inc").write_text(clone_call)
    (scratch / "verify.inc").write_text(verify)
    clone_methods = (
        section(clones, "ErrCode BundleCloneInstaller::UninstallCloneApp(",
                "ErrCode BundleCloneInstaller::ProcessCloneBundleInstall("),
        method(clones, "ErrCode BundleCloneInstaller::ProcessCloneBundleUninstall("),
        method(clones, "ErrCode BundleCloneInstaller::RemoveCloneDataDir("),
    )
    inventory_method = "bool BundleDataStorageRdb::ReadAccountBundleNames("
    inventory_helper = ""
    if "ReadAccountBundleInventory" in storage:
        inventory_method = "bool BundleDataStorageRdb::ReadAccountBundleInventory("
        inventory_helper = method(storage_interface, "inline bool GetAccountUninstallCloneIndexes(")
    return "\n".join((
        inventory_helper,
        method(storage, inventory_method),
        method(data, "ErrCode BundleDataMgr::GetAccountUninstallBundleInfos("),
        method(inner, "ErrCode InnerBundleInfo::RemoveCloneBundle("),
        method(data, "ErrCode BundleDataMgr::RemoveCloneBundle("),
        *clone_methods,
        method(account, "int32_t AccountHelper::IsOsAccountExists("),
        method(account, "void AccountHelper::QueryAllCreatedOsAccounts("),
        method(account, "StartupAccountState AccountHelper::ReadStartupAccountState(") if guarded else "",
        method(service, "void BundleMgrService::CheckAllUser("),
        section(users, "ErrCode BundleUserMgrHostImpl::RemoveUser(int32_t userId)",
                "void BundleUserMgrHostImpl::DeleteAllDisposedRulesForUser("),
        method(users, "ErrCode BundleUserMgrHostImpl::InnerUninstallBundle("),
        method(worker, "void BundleInstaller::Uninstall(const std::string &bundleName, const InstallParam &installParam)"),
        method(base, "ErrCode BaseBundleInstaller::UninstallBundle(const std::string &bundleName, "
                     "const InstallParam &installParam)"),
    ))


def compile_worker(scratch, source, label):
    (scratch / "methods.inc").write_text(source)
    binary = scratch / label
    compiler = os.environ.get("CXX", "c++")
    subprocess.run([compiler, "-std=c++20", "-O0", "-pthread", "-DOH_ADAPTER_ANDROID", "-DACCOUNT_ENABLE", "-I", str(scratch),
                    str(FIXTURE), "-o", str(binary)], check=True)
    return binary


def run(binary, label, head, cases):
    for case, expected in cases:
        try:
            with tempfile.TemporaryDirectory(prefix=f"{case}-", dir=binary.parent) as sandbox:
                result = subprocess.run([str(binary), case], check=False, timeout=10, text=True, capture_output=True,
                                        cwd=sandbox)
            code = result.returncode
            output = result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            code = 124
            output = "no terminal completion before host timeout\n"
        print(f"{head}\t{label}\t{case}\trc={code}\texpected={expected}", flush=True)
        print(output, end="", flush=True)
        if code != expected:
            raise RuntimeError(f"{label}: unexpected {case} result")


def main():
    if len(sys.argv) == 1:
        hostreq.skip(Path(__file__).name, "run explicitly with the pinned OH source and r5 comparison baseline")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oh-root", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--base-head", required=True)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="m402-account-") as temp:
        root = Path(temp)
        old = root / "old"
        old_source = generate(args.baseline.resolve(), args.oh_root.resolve(), old)
        old_worker = compile_worker(old, old_source, "worker")
        run(old_worker, "parent", args.base_head, ((name, codes[0]) for name, codes in CASES.items()))

        new = root / "new"
        candidate_source = generate(ROOT, args.oh_root.resolve(), new)
        candidate = compile_worker(new, candidate_source, "worker")
        run(candidate, "candidate", args.head, ((name, codes[1]) for name, codes in CASES.items()))

        mutations = (
            ("ignore-clone-directory-error", """            APP_LOGW("Account clone data cleanup failed for appIndex %{public}d", appIndex);
            return cleanup;""",
             '            APP_LOGW("Account clone data cleanup failed for appIndex %{public}d", appIndex);',
             "clone-cleanup-failure"),
            ("compare-clone-count-only", "stored->second != cloneIndexes",
             "stored->second.size() != cloneIndexes.size()", "clone-inventory-same-count"),
            ("discard-worker-failure", """    const auto uninstallStatus = InnerUninstallBundle(userId, bundleInfos);
    if (uninstallStatus != ERR_OK) {
        return uninstallStatus;
    }""", "    InnerUninstallBundle(userId, bundleInfos);", "worker-failure"),
            ("discard-inventory-failure", """    if (inventoryStatus != ERR_OK) {
        return inventoryStatus;
    }""", "    (void)inventoryStatus;", "inventory-read-failed"),
            ("skip-unallocated-receiver", """        if (receiver == nullptr) {
            return ERR_APPEXECFWK_UNINSTALL_BUNDLE_MGR_SERVICE_ERROR;
        }""", """        if (receiver == nullptr) {
            return ERR_OK;
        }""", "receiver-allocation-failed"),
            ("discard-rejected-dispatch", """            results->RecordFailure(notDispatched);
            receiver->OnFinished(notDispatched, "");""",
             '            receiver->OnFinished(ERR_OK, "");', "dispatch-rejected-no-callback"),
            ("ignore-missing-request", """    if (request == nullptr || accountRemovalAuthority_ == nullptr || request->userId != userId ||
        request->accountSerial <= 0""",
             """    AccountRemovalRequest synthetic {userId, 1000, 1700000000, 5, std::string(32, 'a')};
    if (request == nullptr) {
        request = &synthetic;
    }
    if (accountRemovalAuthority_ == nullptr || request->userId != userId ||
        request->accountSerial <= 0""", "legacy-no-id"),
            ("ignore-original-id", "        approval->request.transactionId != request->transactionId ||\n",
             "", "wrong-id"),
            ("ignore-generation", "        approval->request.accountSerial != request->accountSerial ||\n",
             "", "wrong-generation"),
            ("ignore-started", "!approval->started || !approval->preparationCommitted",
             "!approval->preparationCommitted", "wrong-phase"),
            ("ignore-durable-preparation", "!approval->started || !approval->preparationCommitted",
             "!approval->started", "not-prepared"),
            ("ignore-unproved-inventory",
             """!approval->started || !approval->preparationCommitted || !approval->inventory.has_value()) {""",
             """!approval->started || !approval->preparationCommitted) {""", "inventory-unproved"),
            ("ignore-admitted-inventory", "admitted != nullptr && installed != *admitted",
             "admitted != nullptr && false", "admitted-inventory-mismatch"),
        )
        for label, before, after, case in mutations:
            if candidate_source.count(before) != 1:
                raise RuntimeError(f"{label}: mutation anchor is missing or ambiguous")
            mutation = candidate_source.replace(before, after, 1)
            if label == "ignore-unproved-inventory":
                anchor = "&*approval->inventory"
                assert mutation.count(anchor) == 1
                mutation = mutation.replace(anchor, "approval->inventory ? &*approval->inventory : nullptr")
            mutant = compile_worker(new, mutation, label)
            run(mutant, label, args.head, ((case, 1),))


if __name__ == "__main__":
    main()
