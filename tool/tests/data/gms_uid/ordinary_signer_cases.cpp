// Included after the common installer lifecycle fixture, with the real verifier linked.
static ErrCode InstallSigned(BundleDataMgr &manager, const fs::path &corpus, const json &members,
    const fs::path &directory = "input")
{
    std::vector<std::string> paths;
    for (size_t i = 0; i < members.size(); ++i) {
        const auto path = directory / (i == 0 ? "base.apk" : "config.apk");
        fs::copy_file(corpus / members.at(i).get<std::string>(), path, fs::copy_options::overwrite_existing);
        paths.push_back(path.string());
    }
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &manager;
    BaseBundleInstaller installer;
    signerFixtureActive = true;
    const auto rc = installer.InstallBundle(paths, {}, Constants::AppType::THIRD_PARTY);
    signerFixtureActive = false;
    return rc;
}

static size_t DeployedApks()
{
    if (!fs::exists("packages")) return 0;
    size_t count = 0;
    for (const auto &entry : fs::recursive_directory_iterator("packages")) {
        if (entry.path().extension() == ".apk") ++count;
    }
    return count;
}

static bool DeleteReadback(const std::string &scenario, const json &fixtures)
{
    BundleDataMgr restarted;
    (void)restarted.LoadDataFromPersistentStorage();
    if (scenario == "readback-retained") {
        InnerBundleInfo record;
        return Check(restarted.FetchInnerBundleInfo(stock, record) &&
            record.GetCertificateFingerprint() == fixtures.at("v2").at("fingerprint"),
            "ASP_A2_restart_reads_retained_fingerprint");
    }
    return Check(restarted.store.VerifyStorageBundleAbsent(stock) && !restarted.IsBundleExist(stock),
        "ASP_A2_restart_proves_removed_fingerprint_absent");
}

static bool RestartForDeleteReadback(const char *scenario, const fs::path &corpus)
{
    const auto pid = fork();
    assert(pid >= 0);
    if (pid == 0) {
        execl("/proc/self/exe", "asp", scenario, corpus.c_str(), static_cast<char *>(nullptr));
        _exit(127);
    }
    int status = 0;
    return waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

static bool UninstallSigned(BundleDataMgr &mgr, const fs::path &corpus, const json &fixtures, bool rejectDelete)
{
    const auto &v2 = fixtures.at("v2");
    if (!Check(InstallSigned(mgr, corpus, v2.at("members")) == ERR_OK, "ASP_A2_signed_install")) return false;
    const auto idMap = mgr.bundleIdMap_;
    const auto apkPath = mgr.bundleInfos_.at(stock).GetAppCodePath() + "/base.apk";
    if (rejectDelete) {
        assert(sqlite3_exec(mgr.store.rdbDataManager_->database->db,
            "CREATE TRIGGER reject_delete BEFORE DELETE ON installed_bundle "
            "BEGIN SELECT RAISE(ABORT, 'reject uninstall delete'); END", nullptr, nullptr, nullptr) == SQLITE_OK);
    }
    packageEvents.clear();
    const auto rc = Uninstall(mgr, stock);
    const auto readback = RestartForDeleteReadback(rejectDelete ? "readback-retained" : "readback-removed", corpus);
    if (rejectDelete) {
        std::printf("RDB refused deletion: uninstall rc=%d, restart retained=%d, cached=%d, events=%zu\n", rc,
            readback, mgr.IsBundleExist(stock), packageEvents.size());
        return Check(rc == ERR_APPEXECFWK_UPDATE_BUNDLE_INSTALL_STATUS_ERROR && readback &&
            mgr.IsBundleExist(stock) && mgr.bundleIdMap_ == idMap && packageEvents.empty() &&
            Read(apkPath) == Read((corpus / v2.at("members").at(0).get<std::string>()).string()) &&
            mgr.bundleInfos_.at(stock).GetCertificateFingerprint() == v2.at("fingerprint"),
            "ASP_A2_failed_removal_retains_record_without_success");
    }
    return Check(rc == ERR_OK && readback && !mgr.IsBundleExist(stock) && DeployedApks() == 0 &&
        packageEvents == std::vector<std::string>{"REMOVED"}, "ASP_A2_successful_uninstall_is_durable");
}

static std::string ReadInstalledPageRow(const std::string &package)
{
    sqlite3 *db = nullptr;
    assert(sqlite3_open_v2("installed.sqlite", &db, SQLITE_OPEN_READONLY, nullptr) == SQLITE_OK);
    ScopeGuard closeDb([db] { sqlite3_close(db); });
    sqlite3_stmt *stmt = nullptr;
    assert(sqlite3_prepare_v2(db, "SELECT VALUE FROM installed_bundle WHERE KEY = ?", -1, &stmt, nullptr) == SQLITE_OK);
    ScopeGuard finalize([stmt] { sqlite3_finalize(stmt); });
    assert(sqlite3_bind_text(stmt, 1, package.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_step(stmt) == SQLITE_ROW);
    return reinterpret_cast<const char *>(sqlite3_column_text(stmt, 0));
}

static bool PagePilotOnToOff(const fs::path &corpus, const json &fixtures)
{
    const std::string pilot = "com.google.android.googlequicksearchbox";
    const std::string root = "packages/" + pilot;
    const auto fixedCode = root + "/android";
    const auto oldApk = fixedCode + "/base.apk";
    const auto marker = fixedCode + "/.nh_page_lease";
    recordPageState = true;
    BundleDataMgr manager;
    const auto &test = fixtures.at("page-pilot");
    assert(InstallSigned(manager, corpus, test.at("members")) == ERR_OK);
    auto old = manager.bundleInfos_.at(pilot);
    if (old.GetAppCodePath() != fixedCode) {
        const auto generated = fs::path(old.GetAppCodePath()).parent_path();
        fs::rename(old.GetAppCodePath(), fixedCode);
        fs::remove_all(generated);
        old.app.codePath = fixedCode;
    }
    old.SetCertificateFingerprint("");
    std::ofstream(marker).close();
    const int lease = open(marker.c_str(), O_RDONLY | O_CLOEXEC);
    assert(lease >= 0);
    ScopeGuard closeLease([lease] { close(lease); });
    struct stat leaseStat {}, apkStat {};
    assert(fstat(lease, &leaseStat) == 0 && lstat(oldApk.c_str(), &apkStat) == 0);
    const auto generation = oh_page::Generation(leaseStat) + "/" + oh_page::Generation(apkStat);
    InnerAbilityInfo routed;
    routed.process = pilot + ":googleapp";
    routed.metadata.emplace_back("ohAdapter.pageGeneration", generation);
    old.InsertAbilitiesInfo("legacy-first-page", routed);
    assert(manager.UpdateInnerBundleInfo(old, true));
    const auto before = signatureChecks;
    const auto copies = namedCopies;
    packageEvents.clear();
    modelDestructiveBundleDir = true;

    const auto leaseHeld = [lease] {
        if (flock(lease, LOCK_SH | LOCK_NB) != 0) return errno == EWOULDBLOCK;
        assert(flock(lease, LOCK_UN) == 0);
        return false;
    };
    const auto leaseLinks = [lease] {
        struct stat st {};
        assert(fstat(lease, &st) == 0);
        return st.st_nlink;
    };
    auto events = json::array();
    manager.observeBundleUpdate = [&](InnerBundleInfo &value) {
        const auto &ability = value.FetchAbilityInfos().at("legacy-first-page");
        events.push_back({"persist", value.GetBundleStatus() == InnerBundleInfo::BundleStatus::DISABLED,
                          !value.GetInnerBundleUserInfos().at(100).bundleUserInfo.enabled,
                          ability.process.empty(), ability.metadata.empty(), leaseHeld(), leaseLinks(),
                          ReadInstalledPageRow(pilot) == value.ToString()});
    };
    auto *installd = InstalldClient::GetInstance();
    installd->observeCodeDir = [&](const std::string &path) {
        events.push_back({"replace-dir", path, leaseHeld(), leaseLinks()});
    };
    ScopeGuard clearObserver([&] { installd->observeCodeDir = {}; });

    const auto &members = fixtures.at("page-pilot-update");
    const auto stream = fs::absolute("journal/stream/client");
    fs::create_directories(stream);
    const auto rc = InstallSigned(manager, corpus, members, stream);
    auto &after = manager.bundleInfos_.at(pilot);
    const bool bytesMatch = fs::is_regular_file(oldApk) &&
        Read(oldApk) == Read((corpus / members.at(0).get<std::string>()).string());
    const auto durable = ReadInstalledPageRow(pilot);
    const auto facts = json{{"rc", rc}, {"sequence", events}, {"lease_links", leaseLinks()}, {"lease_held", leaseHeld()},
        {"marker_absent", !fs::exists(marker)}, {"installed_bytes", bytesMatch}, {"code_path", after.GetAppCodePath()},
        {"stamp_cleared", !after.FetchAbilityInfos().count("legacy-first-page")}, {"signature_checks", signatureChecks - before},
        {"fingerprint", after.GetCertificateFingerprint()}, {"events", packageEvents}, {"version", after.GetVersionCode()},
        {"apk_count", DeployedApks()}, {"durable_version", manager.store.saved.at(pilot)},
        {"private_copies", namedCopies - copies}, {"uid_retained", after.GetUid(100) == old.GetUid(100)},
        {"token_retained", after.GetAccessTokenIdEx(100) == old.GetAccessTokenIdEx(100)},
        {"durable_record", durable == after.ToString()}, {"final_row", json::parse(durable)}};
    std::printf("PAGE_OFF %s\n", facts.dump().c_str());
    const auto expected = json::array({
        {"persist", true, true, true, false, true, 1, true},
        {"replace-dir", root, true, 1},
        {"persist", true, true, true, true, true, 0, true},
    });
    return Check(rc == ERR_OK && events == expected && leaseLinks() == 0 && !leaseHeld() &&
        !fs::exists(marker) && bytesMatch && after.GetAppCodePath() == fixedCode &&
        !after.FetchAbilityInfos().count("legacy-first-page") && signatureChecks == before &&
        after.GetCertificateFingerprint().empty() && packageEvents == std::vector<std::string>{"CHANGED"} &&
        after.GetVersionCode() == 2 && manager.store.saved.at(pilot) == 2 && DeployedApks() == 1 &&
        namedCopies == copies && after.GetUid(100) == old.GetUid(100) &&
        after.GetAccessTokenIdEx(100) == old.GetAccessTokenIdEx(100) &&
        durable == after.ToString(),
        "ASP_PAGE_OFF_retires_legacy_record");
}

static bool SignedPagePilot(const std::string &scenario, const fs::path &corpus, const json &fixtures)
{
    const std::string pilot = "com.google.android.googlequicksearchbox";
    BundleDataMgr manager;
    const auto &test = fixtures.at("page-pilot");
    const auto rc = InstallSigned(manager, corpus, test.at("members"));
    if (scenario == "page-pilot-on") {
        return Check(rc == ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR && pageProbeLookups == 0 &&
            signatureChecks == 0 && namedCopies == 0 && manager.bundleInfos_.empty() &&
            !fs::exists("packages") && !fs::exists("tokens") && packageEvents.empty(),
            "ASP_PAGE_ON_refused_before_probe_or_write");
    }
    if (!Check(rc == ERR_OK && pageProbeLookups == 0 && signatureChecks == 1 &&
        manager.bundleInfos_.at(pilot).GetCertificateFingerprint() == test.at("fingerprint"),
        "ASP_PAGE_OFF_uses_signed_install")) return false;
    const auto installed = manager.bundleInfos_.at(pilot).GetAppCodePath();
    return Check(installed.find("/apk-") != std::string::npos &&
        InstallSigned(manager, corpus, fixtures.at("page-pilot-wrong")) ==
            ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        manager.bundleInfos_.at(pilot).GetAppCodePath() == installed &&
        manager.bundleInfos_.at(pilot).GetCertificateFingerprint() == test.at("fingerprint") &&
        DeployedApks() == 1 && packageEvents == std::vector<std::string>{"ADDED"},
        "ASP_PAGE_OFF_wrong_signer_preserves_record");
}

static bool SignedInstall(const std::string &scenario, const fs::path &corpus, const json &fixtures)
{
    BundleDataMgr manager;
    sharedUidEnabled = scenario != "downgrade";
    if (scenario == "uninstall" || scenario == "uninstall-delete-failure") {
        return UninstallSigned(manager, corpus, fixtures, scenario == "uninstall-delete-failure");
    }
    if (scenario == "v2" || scenario == "v3" || scenario == "v31" || scenario == "feature") {
        const auto &test = fixtures.at(scenario);
        if (!Check(InstallSigned(manager, corpus, test.at("members")) == ERR_OK, "ASP_T1_install")) {
            return false;
        }
        BundleDataMgr restarted;
        if (!Check(manager.bundleInfos_.size() == 1, "ASP_T1_one_record")) return false;
        const auto &[package, info] = *manager.bundleInfos_.begin();
        const bool reopened = restarted.LoadDataFromPersistentStorage();
        return Check(info.GetCertificateFingerprint() == test.at("fingerprint") && reopened &&
            restarted.bundleInfos_.at(package).GetCertificateFingerprint() == test.at("fingerprint") &&
            DeployedApks() == test.at("members").size(), "ASP_T1_fingerprint");
    }
    if (scenario == "unsigned" || scenario == "tampered" || scenario == "mismatch" ||
        scenario == "feature-mismatch" || scenario == "missing-symbol") {
        omitApkVerifier = scenario == "missing-symbol";
        const auto rc = InstallSigned(manager, corpus, fixtures.at(scenario));
        return Check(rc == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
            !manager.IsBundleExist(stock) && DeployedApks() == 0 &&
            fs::is_empty("journal/stream") && !fs::exists("tokens/" + stock), "ASP_T2_reject");
    }
    if (scenario == "startup-fallback") {
        const auto result = InstallSigned(manager, corpus, fixtures.at("v2").at("members"));
        std::ofstream("packages/" + stock + "/entry.hap") << "legacy synthesized HAP";
        std::map<std::string, std::vector<std::string>> scanned;
        BMSEventHandler event;
        event.ScanInstallDir(scanned);
        return Check(result == ERR_OK && scanned.count(stock) == 0, "ASP_startup_no_legacy_recovery");
    }
    if (scenario == "storage-failure") {
        const auto data = "data/" + stock;
        fs::create_directories(data);
        std::ofstream(data + "/retained") << "existing data";
        manager.store.fail = true;
        return Check(InstallSigned(manager, corpus, fixtures.at("v2").at("members")) != ERR_OK &&
            !manager.IsBundleExist(stock) && DeployedApks() == 0 && !fs::exists("tokens/" + stock) &&
            Read(data + "/retained") == "existing data", "ASP_RDB_reject_retains_data");
    }
    const auto &v2 = fixtures.at("v2");
    if (!Check(InstallSigned(manager, corpus, v2.at("members")) == ERR_OK, "ASP_prior_install")) {
        return false;
    }
    if (scenario == "legacy") {
        auto legacy = manager.bundleInfos_.at(stock);
        const auto legacyPath = "packages/" + stock + "/android";
        fs::rename(legacy.app.codePath, legacyPath);
        legacy.app.codePath = legacyPath;
        legacy.SetCertificateFingerprint("");
        manager.UpdateInnerBundleInfo(legacy, true);
        if (!Check(InstallSigned(manager, corpus, fixtures.at("different")) ==
            ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
            manager.bundleInfos_.at(stock).GetCertificateFingerprint().empty(),
            "ASP_legacy_wrong_signer_rejected")) return false;
        return Check(InstallSigned(manager, corpus, fixtures.at("same")) == ERR_OK &&
            manager.bundleInfos_.at(stock).GetCertificateFingerprint() == v2.at("fingerprint"),
            "ASP_legacy_same_signer_migrates");
    }
    const auto prior = manager.bundleInfos_.at(stock);
    const auto priorApk = prior.app.codePath + "/base.apk";
    const auto fingerprint = prior.GetCertificateFingerprint();
    const auto count = DeployedApks();
    const auto negative = scenario == "downgrade" ? fixtures.at("unsigned") : fixtures.at("different");
    const auto tag = scenario == "downgrade" ? "ASP_T4_reject" : "ASP_T3_reject";
    const auto rejected = InstallSigned(manager, corpus, negative);
    const auto &after = manager.bundleInfos_.at(stock);
    if (!Check(rejected == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        after.GetCertificateFingerprint() == fingerprint && after.GetVersionCode() == 1 &&
        after.app.codePath == prior.app.codePath &&
        Read(priorApk) == Read((corpus / v2.at("members").at(0).get<std::string>()).string()) &&
        DeployedApks() == count && fs::is_empty("journal/stream"), tag)) {
        return false;
    }
    if (scenario == "downgrade") return true;
    if (scenario == "update-storage-failure") {
        manager.store.fail = true;
        return Check(InstallSigned(manager, corpus, fixtures.at("same")) != ERR_OK &&
            manager.bundleInfos_.at(stock).GetCertificateFingerprint() == fingerprint &&
            manager.bundleInfos_.at(stock).app.codePath == prior.app.codePath &&
            manager.bundleInfos_.at(stock).GetVersionCode() == 1 && DeployedApks() == count,
            "ASP_RDB_existing_record_preserved");
    }
    return Check(InstallSigned(manager, corpus, fixtures.at("same")) == ERR_OK &&
        manager.bundleInfos_.at(stock).GetVersionCode() == 2 &&
        manager.bundleInfos_.at(stock).GetCertificateFingerprint() == fingerprint,
        "ASP_T3_same_signer_update");
}

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    const std::string scenario = argv[1];
    fs::create_directories("input");
    fs::create_directories("journal/stream");
    if (scenario == "protected") {
        return SignatureAdmission("signature-gms") ? 0 : 1;
    }
    const fs::path corpus = argv[2];
    const auto fixtures = json::parse(Read((corpus / "fixtures.json").string()));
    if (scenario == "readback-retained" || scenario == "readback-removed") {
        return DeleteReadback(scenario, fixtures) ? 0 : 1;
    }
    if (scenario == "page-pilot-on-to-off") {
        return PagePilotOnToOff(corpus, fixtures) ? 0 : 1;
    }
    if (scenario == "page-pilot" || scenario == "page-pilot-on") {
        return SignedPagePilot(scenario, corpus, fixtures) ? 0 : 1;
    }
    return SignedInstall(scenario, corpus, fixtures) ? 0 : 1;
}
