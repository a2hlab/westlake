static const std::string recoveryPackage = "com.android.vending";

static void StageRecoveryApk(int revision)
{
    const char *frozen = std::getenv("RESTORE_COMMIT_APK");
    assert(frozen != nullptr && fs::is_regular_file(frozen));
    char digest[65]{};
    assert(oh_adapter_apk_sha256(frozen, digest, sizeof(digest)) == 0);
    assert(std::string(digest) == "99e272eb43df794fb96c5c60ca5dfc0b7b96b16465e120b00eda374c559ea272");
    Apk(recoveryPackage, revision);
    std::ifstream manifest(apk);
    frozenApkManifest.assign(std::istreambuf_iterator<char>(manifest), {});
    fs::copy_file(frozen, apk, fs::copy_options::overwrite_existing);
}

static json RecordRecoveryState(BundleDataMgr &manager)
{
    json snapshot;
    snapshot["uids"] = manager.bundleIdMap_;
    snapshot["runtime"] = json::array();
    for (const auto &[name, info] : manager.bundleInfos_) {
        json users = json::array();
        for (const auto &[id, user] : info.users) {
            users.push_back({id, user.uid, user.accessTokenIdEx});
        }
        snapshot["runtime"].push_back({name, info.ToString(), users,
            static_cast<int>(info.GetBundleStatus()), static_cast<int>(info.GetApplicationBundleType()),
            info.GetAllHspVersion()});
    }
    snapshot["states"] = manager.installStates_;
    snapshot["events"] = {operationEvents, ohSuccessEvents, androidSuccessEvents};
    snapshot["sensitive_calls"] = {signatureChecks, namedCopies, AbilityManagerHelper::calls};
    snapshot["files"] = json::array();
    for (const auto *root : {"packages", "data", "tokens", "hmdfs", "sharefs", "journal"}) {
        if (!fs::exists(root)) continue;
        std::map<std::string, std::string> contents;
        for (const auto &item : fs::recursive_directory_iterator(root)) {
            const auto name = item.path().string();
            char digest[65]{};
            if (item.is_regular_file()) {
                assert(oh_adapter_apk_sha256(name.c_str(), digest, sizeof(digest)) == 0);
            }
            contents.emplace(name, item.is_directory() ? "<directory>" : digest);
        }
        for (const auto &[name, digest] : contents) snapshot["files"].push_back({name, digest});
    }
    sqlite3 *reader = nullptr;
    assert(sqlite3_open_v2("installed.sqlite", &reader, SQLITE_OPEN_READONLY, nullptr) == SQLITE_OK);
    sqlite3_stmt *stmt = nullptr;
    assert(sqlite3_prepare_v2(reader, "SELECT KEY, hex(VALUE) FROM installed_bundle ORDER BY KEY",
        -1, &stmt, nullptr) == SQLITE_OK);
    snapshot["sqlite"] = json::array();
    int status;
    while ((status = sqlite3_step(stmt)) == SQLITE_ROW) {
        snapshot["sqlite"].push_back({reinterpret_cast<const char *>(sqlite3_column_text(stmt, 0)),
                                     reinterpret_cast<const char *>(sqlite3_column_text(stmt, 1))});
    }
    assert(status == SQLITE_DONE);
    sqlite3_finalize(stmt);
    sqlite3_close(reader);
    return snapshot;
}

static bool RecoveryEntry(const std::string &operation, const std::string &mode)
{
    auto root = "packages/" + recoveryPackage;
    bool installation = operation == "first" || operation == "update";
    bool hsp = operation == "hsp" || operation == "hsp-version";
    bool userRemoval = operation == "user";
    sharedUidEnabled = true;
    modelDestructiveBundleDir = true;
    BundleDataMgr manager;
    InstallParam params;
    params.needSendEvent = true;
    if (operation != "first") {
        StageRecoveryApk(1);
        assert(Install(manager, apk, params) == ERR_OK);
        assert(realSignatureSuccesses == 1);
        auto &info = manager.bundleInfos_.at(recoveryPackage);
        const auto code = info.GetAppCodePath() + "/base.apk";
        char digest[65]{};
        assert(oh_adapter_apk_sha256(code.c_str(), digest, sizeof(digest)) == 0);
        assert(std::string(digest) == "99e272eb43df794fb96c5c60ca5dfc0b7b96b16465e120b00eda374c559ea272");
        std::ofstream(root + "/verified-old-resource") << "verified original deployment";
        if (hsp) {
            info.SetApplicationBundleType(BundleType::SHARED);
            info.hspVersions = {1, 2};
            fs::create_directories(root + "/version_1");
            fs::create_directories(root + "/version_2");
            std::ofstream(root + "/version_1/original.hsp") << "original HSP bytes";
        }
        if (userRemoval) {
            auto second = info.users.at(100);
            second.bundleUserInfo.userId = 101;
            second.uid += Constants::BASE_USER_RANGE;
            second.accessTokenIdEx = 0;
            info.AddInnerBundleUserInfo(second);
            fs::create_directories("data/" + recoveryPackage + "/100");
            std::ofstream("data/" + recoveryPackage + "/100/original") << "original user bytes";
        }
        if (hsp || userRemoval) assert(manager.SaveInnerBundleInfo(info));
    }
    if ((mode == "ok" && operation != "first") || mode == "off") sharedUidEnabled = false;
    if (installation) StageRecoveryApk(operation == "first" ? 1 : 2);

    constexpr const char *pending = "bmsdb.db.adapter-restore-pending";
    int releaseRecovery = -1;
    pid_t recovery = -1;
    if (mode == "frozen" || mode == "callback-refused") {
        const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        assert(dir >= 0 && MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF));
        close(dir);
    } else if (mode == "exclusive") {
        int ready[2], release[2];
        assert(pipe(ready) == 0 && pipe(release) == 0);
        recovery = fork();
        assert(recovery >= 0);
        if (recovery == 0) {
            close(ready[0]);
            close(release[1]);
            const int exclusive = open("bmsdb.db.adapter-restore-gate", O_CREAT | O_RDWR | O_CLOEXEC, 0600);
            assert(exclusive >= 0 && flock(exclusive, LOCK_EX | LOCK_NB) == 0);
            assert(write(ready[1], "a", 1) == 1);
            char signal;
            assert(read(release[0], &signal, 1) == 1);
            close(exclusive);
            _exit(0);
        }
        close(ready[1]);
        close(release[0]);
        char signal;
        assert(read(ready[0], &signal, 1) == 1);
        close(ready[0]);
        releaseRecovery = release[1];
        assert(!fs::exists(pending));
    } else if (mode == "read-error") {
        // A symlinked binding is unreadable with the production O_NOFOLLOW protocol.
        fs::create_symlink("unavailable", "bmsdb.db.adapter-restore-bound");
    }
    auto &db = *manager.store.rdbDataManager_->database;
    armRestoreOnWrite = mode == "during";
    db.injectIoError = mode == "io";
    const auto before = RecordRecoveryState(manager);
    const size_t writesBefore = db.writeAttempts;
    const auto result = [&] {
        if (installation) return Install(manager, apk, params);
        DelayedSingleton<BundleMgrService>::GetInstance()->manager = &manager;
        if (mode == "callback" || mode == "callback-refused") {
            auto receiver = std::make_shared<StatusReceiver>();
            BundleInstaller installer(receiver);
            installer.Uninstall({recoveryPackage, Constants::ALL_VERSIONCODE});
            assert(receiver->calls == 1 && receiver->recoveryCanStart);
            return receiver->result;
        }
        BaseBundleInstaller installer;
        if (hsp) return installer.UninstallBundleByUninstallParam(
            {recoveryPackage, operation == "hsp-version" ? 1 : Constants::ALL_VERSIONCODE});
        if (operation == "module") return installer.UninstallBundle(recoveryPackage, "entry", params);
        return installer.UninstallBundle(recoveryPackage, params);
    }();
    const auto after = RecordRecoveryState(manager);
    const size_t writes = db.writeAttempts - writesBefore;
    if (releaseRecovery >= 0) {
        assert(write(releaseRecovery, "a", 1) == 1);
        close(releaseRecovery);
        int status = 0;
        assert(waitpid(recovery, &status, 0) == recovery && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    }
    const bool unchanged = before == after;
    std::printf("entry=%s mode=%s rc=%d unchanged=%d writes=%zu\nBEFORE %s\nAFTER %s\n", operation.c_str(), mode.c_str(),
        result, unchanged, writes, before.dump().c_str(), after.dump().c_str());
    if (mode == "during") {
        if (restoreStarted) {
            const bool residue = operation == "first" ? before["uids"] != after["uids"] :
                before["files"] != after["files"];
            assert(result != ERR_OK && residue && before["sqlite"] == after["sqlite"]);
            assert(before["events"][1] == after["events"][1] && before["events"][2] == after["events"][2]);
            return Check(false, "recovery overtook the installer after it had changed UID or deployment state");
        }
        const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        assert(dir >= 0);
        const bool resumed = MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF);
        close(dir);
        return Check(!restoreStarted && restoreInjections == 1 && result == ERR_OK && resumed &&
            writes == 1 && manager.store.saved.at(recoveryPackage) == (operation == "first" ? 1 : 2),
            "admitted installer retains shared custody to commit; exclusive recovery starts only after return");
    }
    if (mode == "io") {
        return Check(result != ERR_OK && writes > 0 && before["sqlite"] == after["sqlite"] &&
            before["events"][1] == after["events"][1] && before["events"][2] == after["events"][2],
            "same public call reports ordinary database write failure without publishing success or an uncommitted row");
    }
    if (mode != "ok" && mode != "off" && mode != "callback") {
        return Check(result != ERR_OK && unchanged && writes == 0,
            "recovery refusal leaves UID, verified files, runtime/users, events and SQLite unchanged");
    }
    assert(result == ERR_OK);
    if (installation) {
        return Check(manager.store.saved.at(recoveryPackage) == (operation == "first" ? 1 : 2) &&
            manager.gmsUidMembers_.empty() && ohSuccessEvents > before["events"][1].get<size_t>() &&
            androidSuccessEvents > before["events"][2].get<size_t>(),
            "standalone install or update commits and publishes without joining the shared UID");
    }
    if (userRemoval || operation == "hsp-version") {
        const auto &info = manager.bundleInfos_.at(recoveryPackage);
        return Check(userRemoval ? info.users.count(100) == 0 && info.users.count(101) == 1 :
            info.GetAllHspVersion() == std::vector<uint32_t>{2} && !fs::exists(root + "/version_1"),
            "only the requested user or HSP version is removed");
    }
    return Check(!manager.IsBundleExist(recoveryPackage) && !fs::exists(root) && after["sqlite"].empty(),
        "normal whole or single-module removal deletes the selected bundle");
}

static bool InstallerAdmissionFrozen()
{
    sharedUidEnabled = false;
    Apk(stock);
    BundleDataMgr manager;
    const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    assert(dir >= 0 && MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF));
    close(dir);
    InstallParam params;
    params.needSendEvent = true;
    const auto before = RecordRecoveryState(manager);
    const auto rc = Install(manager, apk, params);
    const auto after = RecordRecoveryState(manager);
    return Check(rc != ERR_OK && before == after, "ordinary install stops at the public entry while recovery is frozen");
}

#ifdef GMS_UID_GUARDED_ACCOUNT_REMOVE
class FixtureRecoveryAccountAuthority final : public AccountRemovalAuthority {
public:
    int approvals = 0;

    std::unique_ptr<const AccountRemovalApproval> VerifyAndHold(const AccountRemovalRequest &request) override
    {
        ++approvals;
        auto approval = std::make_unique<AccountRemovalApproval>();
        approval->request = request;
        approval->started = true;
        approval->preparationCommitted = true;
        approval->inventory.emplace();
        return approval;
    }
};
#endif

static bool AccountLifecycle(bool creation, bool frozen)
{
    if (frozen) {
        const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        assert(dir >= 0 && MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF));
        close(dir);
    }
    BundleUserMgrHostImpl manager;
#ifdef GMS_UID_GUARDED_ACCOUNT_REMOVE
    auto authority = std::make_shared<FixtureRecoveryAccountAuthority>();
    manager.accountRemovalAuthority_ = authority;
    const AccountRemovalRequest request {101, 1000, 1700000000, 5, std::string(32, 'a')};
    const auto rc = creation ? manager.CreateNewUser(101, {}, std::nullopt) :
        manager.InnerRemoveUser(101, true, &request);
    if (!creation && !Check(authority->approvals == (frozen ? 0 : 1),
        "account removal queries the authority only after recovery admission")) {
        return false;
    }
#else
    const auto rc = creation ? manager.CreateNewUser(101, {}, std::nullopt) : manager.InnerRemoveUser(101, true);
#endif
    const bool changed = manager.created || manager.removed;
    std::printf("account-lifecycle creation=%d frozen=%d rc=%d changed=%d events=%zu excludes_recovery=%d\n",
        creation, frozen, rc, changed, operationEvents, manager.exclusiveExcluded);
    return Check(frozen ? rc != ERR_OK && !changed && operationEvents == 0 :
        rc == ERR_OK && changed && operationEvents == (creation ? 3 : 2) && manager.exclusiveExcluded,
        "account lifecycle admits the aggregate request before events and excludes recovery across its workers");
}
