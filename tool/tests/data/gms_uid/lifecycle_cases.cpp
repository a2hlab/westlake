using TokenKit = Security::AccessToken::AccessTokenKit;
using nlohmann::json;

const std::string gms = "com.google.android.gms";
const std::string gsf = "com.google.android.gsf";
const std::string stock = "org.example.stock";
const std::string apk = "input/base.apk";

static bool Check(bool pass, const char *description)
{
    std::fprintf(pass ? stdout : stderr, "%s %s\n", pass ? "PASS" : "FAIL", description);
    return pass;
}

static void Apk(const std::string &name = gms, int version = 1, int major = 0, bool pinned = true)
{
    const auto prefix = "packages/" + name;
    const json manifest = {{"bundleName", name}, {"bundleRoot", prefix}, {"deployedDir", prefix + "/android"},
        {"deployedApkPath", prefix + "/android/base.apk"}, {"entryHapPath", prefix + "/entry.hap"},
        {"dexIsa", "arm64"}, {"versionCode", version}, {"versionCodeMajor", major}, {"abilities", json::array()}};
    std::ofstream(apk) << manifest.dump();
    char hash[65]{};
    assert(oh_adapter_apk_sha256(apk.c_str(), hash, sizeof(hash)) == 0);
    const json pins = {{name, json::array({json::array({pinned ? std::string(hash) : std::string(64, '0')})})}};
    std::ofstream("seal.json") << pins.dump();
}

static ErrCode Install(BundleDataMgr &mgr, const std::string &path = apk, InstallParam params = {})
{
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &mgr;
    BaseBundleInstaller installer;
    return installer.InstallBundle(path, params, Constants::AppType::THIRD_PARTY);
}

static ErrCode Uninstall(BundleDataMgr &mgr, const std::string &name = gms, InstallParam params = {})
{
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &mgr;
    BaseBundleInstaller installer;
    return installer.UninstallBundle(name, params);
}

static void PutInstalled(BundleDataMgr &mgr)
{
    assert(!mgr.LoadDataFromPersistentStorage());
    Apk();
    assert(Install(mgr) == ERR_OK);
    assert(mgr.IsBundleExist(gms));
    assert(fs::exists("tokens/" + gms));
}

static bool NoInstallFiles()
{
    return !fs::exists(GmsRoot(gms)) && !fs::exists("data/" + gms) && !fs::exists("tokens/" + gms);
}

static bool D2InstallMatrix(const std::string &scenario)
{
    const bool enabled = scenario.rfind("d2-install:true:", 0) == 0;
    const bool pinned = scenario.find(":match") != std::string::npos;
    d2ParameterPresent = scenario.rfind("d2-install:absent:", 0) != 0;
    d2ParameterDenied = scenario.rfind("d2-install:denied:", 0) == 0;
    d2ParameterMalformed = scenario.rfind("d2-install:malformed:", 0) == 0;
    sharedUidEnabled = enabled;
    legacySharedUidEnabled = !enabled;
    BundleDataMgr manager;
    assert(!manager.LoadDataFromPersistentStorage());
    Apk(gsf);
    if (d2ParameterDenied || d2ParameterMalformed) {
        const std::string ordinary = "org.example.d2-denied";
        Apk(ordinary);
        const auto ordinaryResult = Install(manager);
        Apk(gms, 1, 0, false);
        return Check(ordinaryResult == ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR &&
            !manager.IsBundleExist(ordinary) &&
            Install(manager) == ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR && !manager.IsBundleExist(gms) &&
            NoInstallFiles(), "unreadable D2 rejects ordinary and unpinned GMS installs");
    }
    if (!Check(Install(manager) == ERR_OK, "GSF installs with its correct pin")) return false;
    Apk(gms, 1, 0, pinned);
    const auto result = Install(manager);
    if (enabled && !pinned) {
        return Check(result == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
            !manager.IsBundleExist(gms) && NoInstallFiles(),
            "D2 true rejects a mismatched GMS pin without installing GMS");
    }
    if (!Check(result == ERR_OK, "GMS follows the selected install policy")) return false;
    const auto gsfUid = manager.bundleInfos_.at(gsf).GetUid(100);
    const auto gmsUid = manager.bundleInfos_.at(gms).GetUid(100);
    return Check(gsfUid >= 0 && gmsUid >= 0 && (gsfUid == gmsUid) == enabled &&
        manager.IsGmsUidMember(gms) == enabled && manager.IsGmsUidMember(gsf) == enabled,
        enabled ? "D2 true gives pinned GSF and GMS a common UID" :
            "D2 false or absent keeps the existing ordinary UIDs and ignores stale shared-UID settings");
}

static bool EmptyDbRestart(const std::string &phase, bool dbFailure = false)
{
    Apk();
    pid_t child = fork();
    assert(child >= 0);
    if (child == 0) {
        BundleDataMgr first;
        assert(!first.LoadDataFromPersistentStorage());
        stopAt = phase;
        const ErrCode result = Install(first);
        _exit(result == ERR_OK ? 89 : 90);
    }
    int status = 0;
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 88);
    assert(fs::exists(GmsJournalPath(gms)) && fs::exists("tokens/" + gms));
    BundleDataMgr restarted;
    restarted.store.rdbDataManager_->readFail = dbFailure;
    assert(!restarted.LoadDataFromPersistentStorage());
    if (dbFailure) {
        return Check(!NoInstallFiles() && fs::exists(GmsJournalPath(gms)) && restarted.IsGmsUidMember(gms),
            "read failure defers cleanup and keeps the reservation");
    }
    int id = -1;
    const bool released = restarted.GenerateBundleId(stock, id) == ERR_OK && id == restarted.baseAppUid_;
    return Check(NoInstallFiles() && !fs::exists(GmsJournalPath(gms)) && released &&
                     fs::is_empty("journal/stream"),
        "startup recovers uncommitted first install and releases the UID");
}

static bool TokenIpc()
{
    BundleDataMgr mgr;
    PutInstalled(mgr);
    const auto uid = mgr.GetGmsSharedUid(100);
    TokenKit::versionCalls = 0;
    TokenKit::failedQueries = 1;
    const ErrCode result = Uninstall(mgr);
    std::printf("uninstall rc=%d; token query failures remaining=%d; successful GetVersion calls=%d\n",
        result, TokenKit::failedQueries, TokenKit::versionCalls);
    const bool rejected = Check(result != ERR_OK && fs::exists(GmsJournalPath(gms)) &&
        fs::exists("tokens/" + gms) && mgr.bundleIdMap_.count(uid % Constants::BASE_USER_RANGE) &&
        TokenKit::failedQueries == 0, "one token IPC failure keeps journal and UID reserved");
    if (!rejected) return false;
    return Check(Uninstall(mgr) == ERR_OK && NoInstallFiles() && mgr.bundleIdMap_.empty(),
        "uninstall retry completes after token IPC returns");
}

static bool Profiles(bool enabled)
{
    sharedUidEnabled = enabled;
    BundleDataMgr mgr;
    PutInstalled(mgr);
    int uid = mgr.bundleInfos_.at(gms).GetUid(100);
    const auto root = std::string("data/misc/profiles/");
    const auto current = root + "cur/" + std::to_string(uid / 100000) + "/" + gms;
    assert(fs::is_regular_file(current + "/primary.prof"));
    assert(fs::is_regular_file(root + "cur/0/" + gms + "/primary.prof"));
    assert(fs::is_directory(root + "ref/" + gms));
    assert(Uninstall(mgr) == ERR_OK);
    return Check(!fs::exists(current) && !fs::exists(root + "cur/0/" + gms) &&
        !fs::exists(root + "ref/" + gms), "uninstall removes Android ART profile directories");
}

static bool PinReject(int condition, bool rename = false)
{
    BundleDataMgr mgr;
    Apk(gms, 1, condition == 1 ? 1 : 0, condition != 0);
    InstallParam params;
    params.dataClone = condition == 2;
    if (condition == 3) params.userId = 101;
    params.rename = rename;
    const ErrCode result = Install(mgr, rename ? fs::absolute(apk).string() : apk, params);
    return Check(result == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        anonymousFiles == 0 && frozenViews == 0 && sourceChanges == 0 && namedCopies == 0 && fs::is_empty("journal/stream") && mgr.bundleIdMap_.empty() && NoInstallFiles(),
        "rejected install creates zero snapshots, changes no source attributes and reserves no UID");
}

static bool TempDirectoryFault(int fault)
{
    BundleDataMgr mgr;
    Apk();
    directoryFault = fault;
    const ErrCode result = Install(mgr);
    return Check(result == ERR_APPEXECFWK_INSTALL_COPY_HAP_FAILED && namedCopies == 0 &&
        fs::is_empty("journal/stream") && NoInstallFiles() && !fs::exists(GmsJournalPath(gms)),
        "temp directory attribute failure leaves no staging directory or registration");
}

static bool DirectoryHap()
{
    BundleDataMgr mgr;
    Apk();
    std::ofstream("input/invalid.hap") << "test";
    assert(truncate("input/invalid.hap", MAX_HAP_SIZE + 1) == 0);
    const ErrCode result = Install(mgr, "input");
    return Check(result == ERR_APPEXECFWK_INSTALL_INVALID_HAP_SIZE && namedCopies == 0 &&
        !mgr.IsBundleExist(gms) && !mgr.store.saved.count(gms) && NoInstallFiles(),
        "real directory expansion rejects a member that fails HAP validation");
}

static bool EnabledState()
{
    BundleDataMgr mgr;
    PutInstalled(mgr);
    BundleUserInfo disabled;
    disabled.enabled = false;
    disabled.disabledAbilities = {"EntryActivity"};
    assert(mgr.bundleStateStorage_->SaveBundleStateStorage(gms, 100, disabled));
    assert(Uninstall(mgr) == ERR_OK);
    PutInstalled(mgr);
    BundleDataMgr restart;
    assert(restart.LoadDataFromPersistentStorage());
    const auto &user = restart.bundleInfos_.at(gms).users.at(100).bundleUserInfo;
    return Check(user.enabled && user.disabledAbilities.empty(),
        "uninstall/reinstall/restart does not resurrect disabled application or component state");
}

static bool StateWriteRetry()
{
    BundleDataMgr mgr;
    PutInstalled(mgr);
    BundleUserInfo disabled;
    disabled.enabled = false;
    assert(mgr.bundleStateStorage_->SaveBundleStateStorage(gms, 100, disabled));
    fs::create_directory("journal/bundle_user_info.json.new");
    const auto result = Uninstall(mgr);
    if (!Check(result != ERR_OK && mgr.IsBundleExist(gms) && mgr.IsGmsUidMember(gms) &&
            fs::exists(GmsJournalPath(gms)), "state replacement failure keeps UID and uninstall intent")) {
        return false;
    }
    fs::remove("journal/bundle_user_info.json.new");
    BundleDataMgr restarted;
    (void)restarted.LoadDataFromPersistentStorage();
    return Check(!restarted.IsGmsUidMember(gms) && !restarted.IsBundleExist(gms) &&
        !fs::exists(GmsJournalPath(gms)), "restart retries state removal before releasing UID");
}

static bool Collision()
{
    BundleDataMgr mgr;
    PutInstalled(mgr);
    auto conflict = mgr.bundleInfos_.at(gms);
    conflict.name = stock;
    conflict.app.metadata.clear();
    conflict.users.at(100).bundleName = stock;
    const int uid = conflict.GetUid(100);
    assert(mgr.store.SaveStorageBundleInfo(conflict));
    BundleDataMgr restarted;
    assert(restarted.LoadDataFromPersistentStorage());
    assert(!restarted.gmsUidRecordsValid_);
    assert(Uninstall(restarted, stock) == ERR_OK);
    int nextId = -1;
    const auto rc = restarted.GenerateBundleId("org.example.fresh", nextId);
    const auto sharedId = uid % Constants::BASE_USER_RANGE;
    const std::string fresh = "org.example.newapk";
    Apk(fresh);
    const int beforeCopies = namedCopies;
    const auto installResult = Install(restarted);
    return Check(restarted.bundleIdMap_.count(sharedId) && rc != ERR_OK &&
        restarted.bundleInfos_.count(gms) && installResult != ERR_OK && namedCopies == beforeCopies &&
        !restarted.IsBundleExist(fresh) && !fs::exists("packages/" + fresh) && !fs::exists("tokens/" + fresh),
        "collision survives stock uninstall and rejects fresh APK before registration or named writes");
}

static bool InstallFailure(const std::string &phase)
{
    Apk();
    BundleDataMgr mgr;
    failAt = phase;
    const auto rc = Install(mgr);
    return Check(rc != ERR_OK && NoInstallFiles() && mgr.bundleIdMap_.empty() &&
        !mgr.IsBundleExist(gms) && fs::is_empty("journal/stream") && !fs::exists(GmsJournalPath(gms)),
        "installer entry recovers from an injected failure");
}

static bool Update()
{
    BundleDataMgr mgr;
    PutInstalled(mgr);
    Apk(gms, 2);
    const auto oldRecord = mgr.bundleInfos_.at(gms);
    failAt = "commit";
    if (!Check(Install(mgr) != ERR_OK && AbilityManagerHelper::calls == 0 &&
            fs::exists(oldRecord.app.codePath) && mgr.bundleInfos_.at(gms).revision == 1,
        "failed update commit preserves old generation and never stops the process")) return false;
    failAt.clear();
    const auto rc = Install(mgr);
    const auto &newRecord = mgr.bundleInfos_.at(gms);
    return Check(rc == ERR_OK && AbilityManagerHelper::calls == 1 && newRecord.revision == 2 &&
        !fs::exists(oldRecord.app.codePath) &&
        newRecord.GetAccessTokenIdEx(100) == oldRecord.GetAccessTokenIdEx(100) &&
        newRecord.GetUid(100) == oldRecord.GetUid(100), "committed update preserves identity then retires old code");
}

static bool RecoverCommittedInstall()
{
    Apk();
    pid_t child = fork();
    assert(child >= 0);
    if (child == 0) {
        BundleDataMgr first;
        assert(!first.LoadDataFromPersistentStorage());
        stopAt = "commit-after";
        (void)Install(first);
        _exit(89);
    }
    int status = 0;
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 88);
    BundleDataMgr restarted;
    assert(restarted.LoadDataFromPersistentStorage());
    return Check(restarted.GetGmsSharedUid(100) > 0 && fs::exists("tokens/" + gms) &&
        fs::exists(restarted.bundleInfos_.at(gms).app.codePath) && !fs::exists(GmsJournalPath(gms)),
        "restart preserves committed first install when interrupted after durable commit");
}

static bool GroupIdentity()
{
    const std::string vending = "com.android.vending";
    const std::string group = "@android:com.google.uid.shared";
    BundleDataMgr mgr;
    PutInstalled(mgr);
    Apk(gsf);
    assert(Install(mgr) == ERR_OK);
    Apk(vending);
    assert(Install(mgr) == ERR_OK);
    const int uid = mgr.bundleInfos_.at(gms).GetUid(100);
    assert(mgr.bundleInfos_.at(gsf).GetUid(100) == uid);
    assert(mgr.bundleInfos_.at(vending).GetUid(100) != uid);
    sharedUidEnabled = false;
    BundleDataMgr restarted;
    assert(restarted.LoadDataFromPersistentStorage());
    BundleMgrHostImpl host(restarted);
    std::vector<std::string> names;
    if (!Check(host.GetUidByBundleName(group, 100) == uid && host.GetBundlesForUid(uid, names) &&
                   names == std::vector<std::string>{gms, gsf},
            "ON to OFF and restart retain authoritative same-user membership, with Vending independent")) {
        return false;
    }
    names.clear();
    IPCSkeleton::callingUid += Constants::BASE_USER_RANGE;
    if (!Check(host.GetUidByBundleName(group, 100) == -1 && !host.GetBundlesForUid(uid, names),
            "stock caller cannot query another account's shared group")) {
        return false;
    }
    IPCSkeleton::callingUid -= Constants::BASE_USER_RANGE;
    assert(Uninstall(restarted, gsf) == ERR_OK);
    assert(host.GetUidByBundleName(group, 100) == uid);
    assert(Uninstall(restarted) == ERR_OK);
    return Check(host.GetUidByBundleName(group, 100) == -1 && !host.GetBundlesForUid(uid, names) &&
        restarted.IsBundleExist(vending), "last uninstall retires group while Vending stays installed");
}

static bool MutableInput()
{
    Apk();
    BundleDataMgr mgr;
    const auto source = fs::absolute(apk).string();
    std::ifstream original(apk);
    const std::string expected((std::istreambuf_iterator<char>(original)), {});
    // The stream client changes the original after the parser has read its input.
    // Regardless of the source mutation, deployed bytes must match the sealed set.
    switchedInputs[source] = source;
    if (!Check(Install(mgr) == ERR_OK, "sealed snapshot installs despite concurrent source modification")) return false;
    std::ifstream deployed(mgr.bundleInfos_.at(gms).app.codePath + "/base.apk");
    const std::string bytes((std::istreambuf_iterator<char>(deployed)), {});
    return Check(bytes == expected && fs::file_size(apk) > expected.size(),
        "manifest, pin verification and deployment all use the same sealed bytes");
}

static std::string Read(const std::string &path)
{
    std::ifstream file(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(file), {}};
}

static bool D2InstallSnapshot(bool startsEnabled, bool ordinary = false)
{
    sharedUidEnabled = startsEnabled;
    flipD2AfterRead = true;
    const std::string split = "input/config.apk";
    Apk(ordinary ? stock : gms, 1, 0, false);
    auto manifest = json::parse(Read(apk));
    manifest["isolatedSplits"] = true;
    std::ofstream(apk) << manifest.dump();
    manifest["isolatedSplits"] = false;
    manifest["splitName"] = "config.arm64";
    std::ofstream(split) << manifest.dump();
    if (startsEnabled && !ordinary) {
        char baseHash[65]{}, splitHash[65]{};
        assert(oh_adapter_apk_sha256(apk.c_str(), baseHash, sizeof(baseHash)) == 0);
        assert(oh_adapter_apk_sha256(split.c_str(), splitHash, sizeof(splitHash)) == 0);
        std::ofstream("seal.json") << json{{gms, json::array({json::array({baseHash, splitHash})})}}.dump();
    }
    BundleDataMgr manager;
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &manager;
    BaseBundleInstaller installer;
    const auto rc = installer.InstallBundle(std::vector<std::string>{split, apk}, {}, Constants::AppType::THIRD_PARTY);
    if (ordinary) {
        std::printf("staged snapshot: live=%d reads=%u install_rc=%d signatures=%zu copies=%d installed=%d\n",
            sharedUidEnabled, d2Reads, rc, signatureChecks, namedCopies, manager.IsBundleExist(stock));
        return Check(!sharedUidEnabled && d2Reads == 1 && rc == ERR_OK &&
            signatureChecks == 1 && namedCopies >= 2 && manager.IsBundleExist(stock),
            "staged ordinary split recheck keeps the same ON snapshot");
    }
    if (startsEnabled) {
        return Check(!sharedUidEnabled && d2Reads == 1 && rc == ERR_OK && manager.IsGmsUidMember(gms),
            "signed split recheck and UID commit keep the same ON snapshot");
    }
    return Check(sharedUidEnabled && d2Reads == 1 && rc == ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR &&
        !manager.IsBundleExist(gms) && NoInstallFiles(),
        "split admission uses the same OFF snapshot as UID pin policy");
}

static bool SplitSet(bool large)
{
    const std::string split = "input/config.apk";
    const std::string package = large ? stock : gms;
    Apk(package);
    const auto base = Read(apk);
    auto manifest = json::parse(base);
    manifest["splitName"] = "config.arm64";
    const auto splitBytes = manifest.dump();
    std::ofstream(split) << splitBytes;
    if (large) {
        sharedUidEnabled = false;
        sparseCopy = true;
        constexpr off_t size = 270 * 1024 * 1024;
        for (const auto &path : {apk, split}) {
            std::ofstream(path, std::ios::app) << '\n';
            assert(truncate(path.c_str(), size) == 0);
        }
    } else {
        char baseHash[65]{}, splitHash[65]{};
        assert(oh_adapter_apk_sha256(apk.c_str(), baseHash, sizeof(baseHash)) == 0);
        assert(oh_adapter_apk_sha256(split.c_str(), splitHash, sizeof(splitHash)) == 0);
        std::ofstream("seal.json") << json{{gms, json::array({json::array({baseHash, splitHash})})}}.dump();
        switchedInputs[fs::absolute(split).string()] = split;
        switchedInputs[fs::absolute(apk).string()] = apk;
    }
    BundleDataMgr manager;
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &manager;
    BaseBundleInstaller installer;
    const auto rc = installer.InstallBundle(std::vector<std::string>{split, apk}, {}, Constants::AppType::THIRD_PARTY);
    if (!Check(rc == ERR_OK, "public install accepts the explicit base and split vector")) return false;
    const auto path = manager.bundleInfos_.at(package).app.codePath;
    if (large) {
        return Check(anonymousFiles == 0 && frozenViews == 0 && !manager.IsGmsUidMember(package) &&
            fs::file_size(path + "/base.apk") + fs::file_size(path + "/split_config.arm64.apk") ==
                540ULL * 1024 * 1024,
            "default OFF ordinary set above 512 MiB uses no anonymous snapshot");
    }
    return Check(Read(path + "/base.apk") == base && Read(path + "/split_config.arm64.apk") == splitBytes &&
        Read(apk) != base && Read(split) != splitBytes,
        "deployed base and split equal the pinned bytes after both original sources change");
}

static bool D2NativeExtractionFailure(bool enabled)
{
    sharedUidEnabled = enabled;
    Apk(stock);
    auto manifest = json::parse(Read(apk));
    manifest["primaryAbi"] = "arm64-v8a";
    std::ofstream(apk) << manifest.dump();
    failAt = "native-extract";
    BundleDataMgr manager;
    const auto rc = Install(manager);
    const bool expectedResult = enabled ? rc == ERR_APPEXECFWK_INSTALL_INTERNAL_ERROR && !manager.IsBundleExist(stock) :
        rc == ERR_OK && manager.IsBundleExist(stock);
    return Check(expectedResult && failedNativeAbi == (enabled ? "strict:arm64-v8a" : "arm64-v8a"),
        enabled ? "D2 ON rejects failed native extraction" : "D2 OFF preserves legacy native extraction handling");
}

static bool FailedDbWithoutJournal(bool corruptRow)
{
    {
        BundleDataMgr installed;
        PutInstalled(installed);
        assert(!fs::exists(GmsJournalPath(gms)));
    }
    BundleDataMgr manager;
    if (corruptRow) {
        // A valid row alongside a torn row proves that partial reads cannot enable allocation.
        const char *rows = R"SQL(
            INSERT INTO installed_bundle VALUES ('bad', '{');
        )SQL";
        assert(sqlite3_exec(manager.store.rdbDataManager_->database->db, rows, nullptr, nullptr, nullptr) == SQLITE_OK);
    } else {
        manager.store.rdbDataManager_->readFail = true;
    }
    (void)manager.LoadDataFromPersistentStorage();
    int id = -1;
    Apk(stock);
    return Check(manager.GenerateBundleId(stock, id) != ERR_OK && Install(manager) != ERR_OK &&
        !manager.IsBundleExist(stock) && manager.IsBundleExist(gms) == corruptRow &&
        fs::is_empty("journal/stream") && fs::is_directory(GmsRoot(gms)) && fs::exists("tokens/" + gms),
        "unreadable BMS storage blocks both direct allocation and public install without a journal");
}

static bool FallbackGeneration()
{
    fs::create_directories(GmsRoot(gms) + "/gms-17");
    std::ofstream(GmsRoot(gms) + "/gms-17/entry.hap") << "synthesized";
    std::ofstream(GmsRoot(gms) + "/entry.hap") << "legacy";
    fs::create_directories(GmsRoot(stock));
    std::ofstream(GmsRoot(stock) + "/entry.hap") << "ordinary";
    std::map<std::string, std::vector<std::string>> paths;
    BMSEventHandler().ScanInstallDir(paths);
    return Check(paths.count(gms) == 0 && paths.count(stock) == 1 &&
        fs::exists(GmsRoot(gms) + "/gms-17/entry.hap"),
        "fallback scanner sees nested GMS generation and omits it from destructive legacy repair");
}

static bool ShortCopy()
{
    sharedUidEnabled = false;
    BundleDataMgr manager;
    Apk(stock);
    failAt = "short-copy";
    return Check(Install(manager) == ERR_APPEXECFWK_INSTALL_COPY_HAP_FAILED &&
        !manager.IsBundleExist(stock) && !fs::exists(GmsRoot(stock)) && fs::is_empty("journal/stream"),
        "short sendfile transfer fails and removes the staged file");
}

static bool TokenDeleteReadback()
{
    BundleDataMgr manager;
    PutInstalled(manager);
    TokenKit::failReadback = true;
    if (!Check(Uninstall(manager) != ERR_OK && fs::exists(GmsJournalPath(gms)) &&
            !fs::exists("tokens/" + gms) && !manager.bundleIdMap_.empty(),
            "unreadable post-delete token state preserves uninstall journal and UID")) {
        return false;
    }
    TokenKit::failReadback = false;
    return Check(Uninstall(manager) == ERR_OK && manager.bundleIdMap_.empty(),
        "authoritative absence on retry allows UID release");
}

static bool TokenService(const std::string &scenario)
{
    using namespace Security::AccessToken;
    const bool ordinaryGms = scenario == "token-service-off-gsf" || scenario == "token-service-off-gms";
    const std::string name = scenario == "token-service-stock-revocation" ? stock :
        (scenario == "token-service-off-gsf" ? gsf : gms);
    auto &manager = AccessTokenInfoManager::GetInstance();
    AccessTokenManagerService service;
    uint64_t token = 0;
    if (scenario == "token-service-permission") {
        return Check(service.GetHapTokenID(100, name, 0, token) != 0 && token == 0,
            "permission denial returns a failed query instead of an absent token");
    }
    service.authorized = true;
    if (scenario == "token-service-cursor-error") {
        std::vector<GenericValues> rows;
        const int32_t read = AccessTokenDb().QueryByPredicates("tokens", {}, rows);
        AccessTokenDbOperator::cursorError = true;
        return Check(read != RET_SUCCESS && rows.size() == 1 &&
            service.GetHapTokenID(100, name, 0, token) != RET_SUCCESS && token == 0,
            "ATM reports a cursor error even when a partial token row has already been read");
    }
    if (scenario == "token-service-cache-miss") {
        const bool dbOnly = service.GetHapTokenID(100, name, 0, token) != 0 && token == 0;
        AccessTokenDbOperator::row = false;
        AccessTokenDbOperator::failRead = true;
        const bool readFailed = service.GetHapTokenID(100, name, 0, token) != 0 && token == 0;
        AccessTokenDbOperator::failRead = false;
        return Check(dbOnly && readFailed && service.GetHapTokenID(100, name, 0, token) == 0 && token == 0,
            "only a successful empty durable lookup confirms an empty token cache");
    }
    constexpr AccessTokenID fixtureId = 17;
    AccessTokenID id = fixtureId;
    BundleDataMgr bundleManager;
    if (ordinaryGms) {
        sharedUidEnabled = false;
        Apk(name);
        if (!Check(Install(bundleManager) == ERR_OK && !bundleManager.IsGmsUidMember(name),
            "OFF ordinary APK install is outside the shared UID")) {
            return false;
        }
        id = TokenKit::GetHapTokenID(100, name, 0);
        if (!Check(id != 0, "ordinary APK has an allocated token")) return false;
    }
    auto info = std::make_shared<HapTokenInfoInner>();
    info->name = name;
    manager.hapTokenInfoMap_[id] = info;
    manager.hapTokenIdMap_[name] = id;
    AccessTokenDbOperator::failDelete = true;
    if (scenario == "token-service-stock-revocation" || ordinaryGms) {
        int rc = -1;
        if (ordinaryGms) {
            TokenKit::deleteOrdinaryForTest = [&](int tokenId) {
                return rc = service.DeleteToken(tokenId, false);
            };
            const auto uninstallRc = Uninstall(bundleManager, name);
            TokenKit::deleteOrdinaryForTest = nullptr;
            if (!Check(uninstallRc == ERR_OK, "public uninstall entry reaches the ordinary path")) return false;
        } else {
            rc = service.DeleteToken(id, false);
        }
        std::printf("token package=%s rc=%d order", name.c_str(), rc);
        for (const auto &step : tokenDeleteOrder) std::printf(" %s", step.c_str());
        std::printf("\n");
        const std::vector<std::string> stockOrder = {"kernel", "token", "db-after-cache", "db-failure-log"};
        return Check(rc == 0 && AccessTokenDbOperator::row && tokenDeleteOrder == stockOrder &&
            PermissionKernelUtils::removals == 1 && AccessTokenIDManager::GetInstance().releases == 1 &&
            manager.hapTokenInfoMap_.empty(),
            "stock token deletion still revokes kernel and cache state on persistent write failure");
    }
    sharedUidEnabled = false;
    const auto deleteShared = [&] {
#ifdef HAS_TRANSACTIONAL_TOKEN_DELETE
        return service.DeleteGmsTokenTransactional(id);
#else
        return service.DeleteToken(id, false);
#endif
    };
    if (!Check(deleteShared() != 0 && AccessTokenDbOperator::row &&
        tokenDeleteOrder == std::vector<std::string>{"db-with-cache"} &&
        PermissionKernelUtils::removals == 0 && AccessTokenIDManager::GetInstance().releases == 0 &&
        service.GetHapTokenID(100, name, 0, token) == 0 && token == id,
        "persistent removal error retains cached identity and kernel permission for retry")) {
        return false;
    }
    AccessTokenDbOperator::failDelete = false;
    tokenDeleteOrder.clear();
    const std::vector<std::string> sharedOrder = {"db-with-cache", "kernel", "token"};
    return Check(deleteShared() == 0 && !AccessTokenDbOperator::row && tokenDeleteOrder == sharedOrder &&
        PermissionKernelUtils::removals == 1 && AccessTokenIDManager::GetInstance().releases == 1 &&
        service.GetHapTokenID(100, name, 0, token) == 0 && token == 0,
        "successful retry removes durable and cached token before reporting absence");
}

static bool RealReadView()
{
    const auto bytes = Read(std::getenv("APK_VIEW_FIXTURE"));
    const std::string mutablePath = "input/live.apk";
    fs::copy_file(std::getenv("APK_VIEW_REPLACEMENT"), mutablePath);
    assert(!bytes.empty());
    oh_adapter_bind_apk_read_views(mutablePath.c_str(), reinterpret_cast<const uint8_t *>(bytes.data()),
        bytes.size(), -1);
    oh_adapter::ApkManifestParser::ManifestData pinned;
    const bool fromView = oh_adapter::ApkManifestParser::Parse(mutablePath, pinned);
    char actual[65]{}, expected[65]{};
    assert(oh_adapter_apk_sha256(mutablePath.c_str(), actual, sizeof(actual)) == 0);
    oh_adapter_bind_apk_read_views(nullptr, nullptr, 0, -1);
    oh_adapter::ApkManifestParser::ManifestData replaced;
    const bool fromPath = oh_adapter::ApkManifestParser::Parse(mutablePath, replaced);
    assert(oh_adapter_apk_sha256(std::getenv("APK_VIEW_FIXTURE"), expected, sizeof(expected)) == 0);
    return Check(fromView && pinned.packageName == "org.example.pinned" &&
        fromPath && replaced.packageName == "org.example.replacement" && std::string(actual) == expected,
        "the production manifest parser and SHA-256 ignore a mutable path while its admitted view is bound");
}

static bool DexoptStats()
{
    BundleDataMgr manager;
    for (const auto *name : {"test.first", "test.second"}) {
        InnerBundleUserInfo user;
        user.bundleName = name;
        user.uid = 100 * Constants::BASE_USER_RANGE + 10000;
        auto &info = manager.bundleInfos_[name];
        info.name = name;
        info.app.codePath = "packages/" + std::string(name);
        info.AddInnerBundleUserInfo(user);
    }
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &manager;
    auto &stats = DeviceUsageStats::BundleActiveClient::GetInstance();
    AndroidDexoptScheduler scheduler;
    std::vector<AndroidDexoptScheduler::Candidate> candidates;
    stats.failed = true;
    assert(scheduler.CollectCandidates("", candidates) && candidates.size() == 2);
    scheduler.SortByLastUse(candidates);
    if (!Check(candidates[0].bundleName == "test.first" && candidates[1].lastTimeUsed == 0,
        "failed usage stats cannot change the BMS dexopt order")) return false;
    candidates.clear();
    stats.failed = false;
    assert(scheduler.CollectCandidates("", candidates) && candidates.size() == 2);
    scheduler.SortByLastUse(candidates);
    return Check(candidates[0].bundleName == "test.second", "successful usage stats still prioritize recent APKs");
}

static bool RegularInputRequired()
{
    Apk(stock);
    assert(mkfifo("input/config.apk", 0600) == 0);
    BundleDataMgr manager;
    DelayedSingleton<BundleMgrService>::GetInstance()->manager = &manager;
    BaseBundleInstaller installer;
    alarm(4);
    const auto rc = installer.InstallBundle(std::vector<std::string>{apk, "input/config.apk"},
        {}, Constants::AppType::THIRD_PARTY);
    alarm(0);
    return Check(rc != ERR_OK && manager.bundleIdMap_.empty() && fs::is_empty("journal/stream"),
        "writerless FIFO is rejected before a parser or staged file can open it");
}

static bool OrdinaryStagedManifest()
{
    sharedUidEnabled = false;
    Apk(stock);
    auto changed = json::parse(Read(apk));
    changed["versionCode"] = 2;
    changeAfterPreflight = changed.dump();
    BundleDataMgr manager;
    const auto rc = Install(manager);
    if (rc != ERR_OK) return Check(false, "ordinary install completed");
    const auto &info = manager.bundleInfos_.at(stock);
    const auto installed = json::parse(Read(info.app.codePath + "/base.apk"));
    return Check(installed.at("versionCode") == 2 && info.GetVersionCode() == 2 &&
        anonymousFiles == 0 && frozenViews == 0, "ordinary registration uses the staged APK manifest");
}

static bool GalleryReadOnly()
{
    sharedUidEnabled = false;
    Apk(stock);
    const auto parent = fs::absolute("journal/gallery/0");
    const auto file = parent / "base.apk";
    fs::create_directories(parent);
    fs::copy_file(apk, file);
    assert(chmod(file.c_str(), 0600) == 0);
    fs::create_directory_symlink(fs::absolute("input"), parent / "escape");
    int32_t fd = -1;
    InstalldHostImpl server;
    if (!Check(server.OpenGalleryInstallFile((parent / "escape/base.apk").string(), 0, fd) != ERR_OK && fd < 0 &&
        server.OpenGalleryInstallFile(file.string(), 1, fd) != ERR_OK && fd < 0,
        "read-only gallery IPC rejects symlink traversal and another user's path")) return false;
    InstalldPermissionMgr::authorized = false;
    const auto denied = server.OpenGalleryInstallFile(file.string(), 0, fd);
    InstalldPermissionMgr::authorized = true;
    if (!Check(denied == ERR_APPEXECFWK_INSTALLD_PERMISSION_DENIED && fd < 0,
        "the gallery read descriptor requires the foundation caller")) return false;

    InstallParam params;
    params.rename = true;
    denyLocalOpen = true;
    BundleDataMgr manager;
    return Check(Install(manager, file.string(), params) == ERR_OK && galleryReadOpens == 1 &&
        sourceChanges == 1 && anonymousFiles == 0 && frozenViews == 0,
        "a read-only descriptor admits a private gallery file before ordinary rename attribute changes");
}

static bool RdbDeleteReadback(bool retryInstall = false)
{
    BundleDataMgr manager;
    PutInstalled(manager);
    auto *db = manager.store.rdbDataManager_->database->db;
    assert(sqlite3_exec(db, "INSERT INTO installed_bundle VALUES ('unreadable', NULL)", nullptr, nullptr, nullptr)
        == SQLITE_CONSTRAINT);
    assert(sqlite3_exec(db, "INSERT INTO installed_bundle VALUES ('unreadable', '{')", nullptr, nullptr, nullptr)
        == SQLITE_OK);
    if (!Check(Uninstall(manager) != ERR_OK && !manager.store.saved.count(gms) &&
            manager.bundleInfos_.count(gms) && fs::exists(GmsJournalPath(gms)) && !manager.bundleIdMap_.empty(),
            "RDB delete followed by incomplete readback preserves the journal and UID")) return false;

    assert(sqlite3_exec(db, "DELETE FROM installed_bundle WHERE KEY='unreadable'", nullptr, nullptr, nullptr)
        == SQLITE_OK);
    if (retryInstall) {
        sharedUidEnabled = false;
        Apk(gms, 2);
        const auto rc = Install(manager);
        std::printf("install retry rc=%d journal=%d shared_member=%d\n", rc,
            fs::exists(GmsJournalPath(gms)), manager.IsGmsUidMember(gms));
        return Check(rc == ERR_OK && !fs::exists(GmsJournalPath(gms)) && !manager.IsGmsUidMember(gms) &&
                manager.bundleInfos_.at(gms).GetVersionCode() == 2 && manager.store.saved.at(gms) == 2,
            "install retry settles the prior uninstall then follows ordinary OFF first install");
    }
    return Check(Uninstall(manager) == ERR_OK && manager.bundleIdMap_.empty() && !fs::exists(GmsJournalPath(gms)),
        "completed empty RDB readback lets the idempotent uninstall retry release its UID");
}

static bool InvalidCallerUid()
{
    BundleDataMgr manager;
    const int32_t uid = manager.baseAppUid_;
    manager.gmsUidMembers_[gms] = {uid, true};
    BundleMgrHostImpl host(manager);
    const std::string group = "@android:com.google.uid.shared";
    std::vector<std::string> names;
    IPCSkeleton::callingUid = uid;
    assert(host.GetUidByBundleName(group, 0) == uid && host.GetBundlesForUid(uid, names));
    names.clear();
    IPCSkeleton::callingUid = -1;
    return Check(host.GetUidByBundleName(group, 0) == -1 && !host.GetBundlesForUid(uid, names) && names.empty(),
        "the IPC failure sentinel provides no authority for user-zero member or UID queries");
}

static bool OrdinaryStreamProtection()
{
    assert(sharedUidEnabled);
    Apk(stock);
    const auto original = Read(apk);
    const std::string stream = "journal/stream/client/base.apk";
    fs::create_directories(fs::path(stream).parent_path());
    fs::copy_file(apk, stream);
    auto replacement = json::parse(original);
    replacement["versionCode"] = 2;
    mutableDeployPath = stream;
    mutableDeployBytes = replacement.dump();
    BundleDataMgr manager;
    if (!Check(Install(manager, stream) == ERR_OK, "ordinary stream install succeeds while GMS protection is active")) {
        return false;
    }
    const auto &info = manager.bundleInfos_.at(stock);
    return Check(info.GetVersionCode() == 1 && Read(info.app.codePath + "/base.apk") == original &&
        Read(stream) == mutableDeployBytes && anonymousFiles == 0 && frozenViews == 0,
        "ordinary stream manifest and deployment share a private named copy with the switch on");
}

static bool SignatureAdmission(const std::string &scenario)
{
    const std::string vending = "com.android.vending";
    const auto name = scenario == "signature-gms" ? gms :
        (scenario.find("signature-off-ordinary") == 0 ? stock : vending);
    const bool wrongSignerUpdate = scenario == "signature-wrong-vending-update";
    sharedUidEnabled = scenario != "signature-off" && scenario.find("signature-off-ordinary") != 0;
    rejectApkSignature = scenario == "signature-reject";
    useWrongApkSigner = scenario == "signature-wrong-vending-signer";
    omitApkVerifier = scenario == "signature-missing-library";
    checkSignatureWriteBoundary = sharedUidEnabled;
    BundleDataMgr manager;
    Apk(name);
    const auto result = Install(manager);
    if (rejectApkSignature || omitApkVerifier || useWrongApkSigner) {
        return Check(result == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
            signatureChecks == (omitApkVerifier ? 0U : 1U) &&
            namedCopies == 0 && sourceChanges == 0 && !manager.IsBundleExist(name) &&
            !fs::exists("packages") && !fs::exists("tokens") && !fs::exists("data"),
            "signature failure leaves no staging, deployment, token or bundle record");
    }
    if (!Check(result == ERR_OK && manager.IsBundleExist(name), "verified install reaches the commit")) {
        return false;
    }
    if (wrongSignerUpdate) {
        useWrongApkSigner = true;
        checkSignatureWriteBoundary = false;
        Apk(name, 2);
        const auto before = manager.bundleInfos_.at(name);
        const auto copied = namedCopies;
        const auto changed = sourceChanges;
        const auto deployed = Read(before.app.codePath + "/base.apk");
        const auto update = Install(manager);
        const auto &after = manager.bundleInfos_.at(name);
        return Check(update == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
            signatureChecks == 2 && namedCopies == copied && sourceChanges == changed &&
            after.GetVersionCode() == before.GetVersionCode() && after.app.fingerprint == fixtureFingerprint &&
            Read(after.app.codePath + "/base.apk") == deployed,
            "a cryptographically verified but untrusted Vending leaf cannot replace the installed app");
    }
    const bool signedRecord = sharedUidEnabled || scenario == "signature-off-ordinary";
    if (!Check(signatureChecks == (signedRecord ? 1U : 0U) &&
        manager.bundleInfos_.at(name).app.fingerprint == (signedRecord ? fixtureFingerprint : "") &&
        manager.IsGmsUidMember(name) == (name == gms),
        "committed fingerprint comes from the verifier and Vending stays outside the shared UID")) {
        return false;
    }
    if (scenario != "signature-off-update") {
        return true;
    }
    sharedUidEnabled = false;
    Apk(name, 2);
    const auto before = manager.bundleInfos_.at(name);
    const auto copies = namedCopies;
    const auto deployed = Read(before.app.codePath + "/base.apk");
    checkSignatureWriteBoundary = false;
    useWrongApkSigner = true;
    const auto update = Install(manager);
    if (!Check(update == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        signatureChecks == 2 && namedCopies == copies &&
        manager.bundleInfos_.at(name).app.fingerprint == fixtureFingerprint &&
        Read(before.app.codePath + "/base.apk") == deployed,
        "switch OFF cannot overwrite verified Vending with untrusted bytes before a later update failure")) {
        return false;
    }
    useWrongApkSigner = false;
    return Check(Install(manager) == ERR_OK && manager.bundleInfos_.at(name).GetVersionCode() == 2 &&
        signatureChecks == 3 && manager.bundleInfos_.at(name).app.fingerprint == fixtureFingerprint,
        "switch OFF allows a verified Vending update with the same pinned signer");
}

static bool SignatureIdentityUnavailable(const std::string &scenario)
{
    const std::string vending = "com.android.vending";
    const bool unreadableMember = scenario == "signature-unreadable-member";
    const std::string name = unreadableMember ? gms : vending;
    sharedUidEnabled = unreadableMember;
    BundleDataMgr manager;
    auto &storage = *manager.store.rdbDataManager_;
    if (unreadableMember) {
        assert(sqlite3_exec(storage.database->db,
            "INSERT INTO installed_bundle VALUES ('com.google.android.gms', 'invalid-json')",
            nullptr, nullptr, nullptr) == SQLITE_OK);
    } else {
        InnerBundleInfo recorded;
        recorded.name = name;
        recorded.SetCertificateFingerprint(fixtureFingerprint);
        InnerBundleUserInfo user;
        user.bundleName = name;
        user.uid = 100 * Constants::BASE_USER_RANGE + 10000;
        user.bundleUserInfo.userId = 100;
        recorded.AddInnerBundleUserInfo(user);
        assert(manager.store.SaveStorageBundleInfo(recorded));
        storage.readFail = scenario == "signature-rdb-error";
    }
    Apk(name);
    const auto rc = Install(manager);
    std::printf("package=%s rc=%d checks=%zu named_copies=%d\n",
        name.c_str(), rc, signatureChecks, namedCopies);
    return Check(rc == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        signatureChecks == 0 && namedCopies == 0 && !manager.IsBundleExist(name) &&
        !fs::exists("packages") && !fs::exists("tokens") && !fs::exists("data"),
        "unproven install identity rejects before verifier, staging, identity allocation or writes");
}

static bool SignatureIdentityField(const std::string &scenario)
{
    const bool vending = scenario.find("vending") != std::string::npos;
    const bool defaultValue = scenario.find("default") != std::string::npos;
    const std::string name = vending ? "com.android.vending" : gms;
    BundleDataMgr original;
    Apk(name);
    assert(Install(original) == ERR_OK && signatureChecks == 1);
    const auto installed = original.bundleInfos_.at(name);
    const auto deployed = Read(installed.app.codePath + "/base.apk");
    auto *db = original.store.rdbDataManager_->database->db;
    sqlite3_stmt *query = nullptr;
    assert(sqlite3_prepare_v2(db, "SELECT VALUE FROM installed_bundle WHERE KEY = ?", -1, &query, nullptr) ==
        SQLITE_OK);
    assert(sqlite3_bind_text(query, 1, name.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_step(query) == SQLITE_ROW);
    auto row = json::parse(reinterpret_cast<const char*>(sqlite3_column_text(query, 0)));
    sqlite3_finalize(query);
    auto &application = row.at("baseApplicationInfo");
    const std::string field = vending ? "fingerprint" : "metadata";
    if (defaultValue) {
        application[field] = vending ? json("") : json::object();
    } else {
        assert(application.erase(field) == 1);
    }
    const auto damaged = row.dump();
    assert(sqlite3_prepare_v2(db, "UPDATE installed_bundle SET VALUE = ? WHERE KEY = ?", -1, &query, nullptr) ==
        SQLITE_OK);
    assert(sqlite3_bind_text(query, 1, damaged.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_bind_text(query, 2, name.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_step(query) == SQLITE_DONE && sqlite3_changes(db) == 1);
    sqlite3_finalize(query);

    BundleDataMgr restarted;
    assert(restarted.LoadDataFromPersistentStorage() && restarted.IsBundleExist(name));
    sharedUidEnabled = scenario.find("-on") != std::string::npos;
    Apk(name, 2);
    InnerBundleInfo info;
    const auto identity = restarted.ReadInstallIdentity(name, info);
    const auto copies = namedCopies;
    const auto checks = signatureChecks;
    const auto rc = Install(restarted);
    std::printf("package=%s field=%s default=%d on=%d identity=%d rc=%d extra_checks=%zu named_copies=%d\n",
        name.c_str(), field.c_str(), defaultValue, sharedUidEnabled, static_cast<int>(identity),
        rc, signatureChecks - checks, namedCopies - copies);
    return Check(identity == InstallIdentityStatus::UNKNOWN &&
        rc == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE && signatureChecks == checks &&
        namedCopies == copies && restarted.bundleInfos_.at(name).GetVersionCode() == installed.GetVersionCode() &&
        Read(installed.app.codePath + "/base.apk") == deployed,
        "decodable row with missing or default identity rejects before verification or staging");
}

static bool SignatureIdentityAllDefaults(const std::string &scenario)
{
    const std::string name = gms;
    BundleDataMgr original;
    Apk(name);
    assert(Install(original) == ERR_OK && signatureChecks == 1);
    const auto installed = original.bundleInfos_.at(name);
    const auto deployed = Read(installed.app.codePath + "/base.apk");
    auto *db = original.store.rdbDataManager_->database->db;
    sqlite3_stmt *query = nullptr;
    assert(sqlite3_prepare_v2(db, "SELECT VALUE FROM installed_bundle WHERE KEY = ?", -1, &query, nullptr) == SQLITE_OK);
    assert(sqlite3_bind_text(query, 1, name.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_step(query) == SQLITE_ROW);
    auto row = json::parse(reinterpret_cast<const char*>(sqlite3_column_text(query, 0)));
    sqlite3_finalize(query);
    auto &app = row.at("baseApplicationInfo");
    app["fingerprint"] = "";
    app["metadata"] = json::object();
    app["codePath"] = "";
    const auto damaged = row.dump();
    assert(sqlite3_prepare_v2(db, "UPDATE installed_bundle SET VALUE = ? WHERE KEY = ?", -1, &query, nullptr) == SQLITE_OK);
    assert(sqlite3_bind_text(query, 1, damaged.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_bind_text(query, 2, name.c_str(), -1, SQLITE_TRANSIENT) == SQLITE_OK);
    assert(sqlite3_step(query) == SQLITE_DONE && sqlite3_changes(db) == 1);
    sqlite3_finalize(query);
    BundleDataMgr restarted;
    assert(restarted.LoadDataFromPersistentStorage() && restarted.IsBundleExist(name));
    assert(!restarted.IsGmsUidMember(name));
    const auto reloaded = restarted.bundleInfos_.at(name);
    assert(reloaded.GetCertificateFingerprint().empty() && reloaded.GetAppCodePath().empty() && reloaded.app.metadata.empty());
    sharedUidEnabled = scenario.find("-on") != std::string::npos;
    Apk(name, 2);
    InnerBundleInfo info;
    const auto identity = restarted.ReadInstallIdentity(name, info);
    const auto copies = namedCopies;
    const auto checks = signatureChecks;
    const auto rc = Install(restarted);
    std::printf("all-defaults package=%s on=%d identity=%d rc=%d extra_checks=%zu named_copies=%d member=%d\n",
        name.c_str(), sharedUidEnabled, static_cast<int>(identity), rc, signatureChecks-checks, namedCopies-copies,
        restarted.IsGmsUidMember(name));
    return Check(identity == InstallIdentityStatus::UNKNOWN &&
        rc == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE && signatureChecks == checks &&
        namedCopies == copies && restarted.bundleInfos_.at(name).GetVersionCode() == reloaded.GetVersionCode() &&
        Read(installed.app.codePath + "/base.apk") == deployed,
        "all-default protected identity after restart rejects ON/OFF before verification or staging");
}

static bool SignatureIdentityPresent(const std::string &scenario)
{
    const std::string name = scenario.find("vending") != std::string::npos ? "com.android.vending" : gms;
    BundleDataMgr original;
    Apk(name);
    assert(Install(original) == ERR_OK && signatureChecks == 1);
    BundleDataMgr restarted;
    assert(restarted.LoadDataFromPersistentStorage());
    for (const bool enabled : {false, true}) {
        sharedUidEnabled = enabled;
        InnerBundleInfo info;
        const auto status = restarted.ReadInstallIdentity(name, info);
        std::printf("present package=%s on=%d identity=%d fingerprint=%zu member=%d\n", name.c_str(), enabled,
            static_cast<int>(status), info.GetCertificateFingerprint().size(), restarted.IsGmsUidMember(name));
        if (!Check(status == InstallIdentityStatus::PRESENT && info.GetCertificateFingerprint() == fixtureFingerprint,
            "verified GMS and Vending retain positive PRESENT proof after reload")) return false;
    }
    return true;
}

static bool SignatureVendingUntrustedUpdate(bool wrongCachedLeaf = false)
{
    const std::string name = "com.android.vending";
    sharedUidEnabled = false;
    BundleDataMgr manager;
    Apk(name);
    assert(Install(manager) == ERR_OK);
    auto &record = manager.bundleInfos_.at(name);
    assert(record.app.fingerprint.empty());
    if (wrongCachedLeaf) {
        record.SetCertificateFingerprint(std::string(64, 'a'));
        assert(manager.store.SaveStorageBundleInfo(record));
    }
    const auto before = record;
    const auto copies = namedCopies;
    const auto deployed = Read(before.app.codePath + "/base.apk");
    sharedUidEnabled = true;
    Apk(name, 2);
    InstallParam params;
    params.killProcess = false;
    const auto result = Install(manager, apk, params);
    return Check(result == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        signatureChecks == 0 && namedCopies == copies &&
        manager.bundleInfos_.at(name).app.fingerprint == before.app.fingerprint &&
        Read(before.app.codePath + "/base.apk") == deployed,
        "existing unverified Vending cannot gain a trusted fingerprint through in-place upgrade");
}

static bool SignatureProtectedOffUpdate()
{
    BundleDataMgr manager;
    PutInstalled(manager);
    const auto original = manager.bundleInfos_.at(gms);
    const auto verified = signatureChecks;
    const auto copied = namedCopies;
    sharedUidEnabled = false;
    rejectApkSignature = true;
    Apk(gms, 2);
    const auto refused = Install(manager);
    const auto &kept = manager.bundleInfos_.at(gms);
    if (!Check(refused == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
        signatureChecks == verified + 1 && namedCopies == copied &&
        kept.GetVersionCode() == original.GetVersionCode() && kept.app.fingerprint == fixtureFingerprint,
        "switch OFF still rejects a bad signature on an existing GMS group member before staging")) {
        return false;
    }
    rejectApkSignature = false;
    const auto result = Install(manager);
    const auto &installed = manager.bundleInfos_.at(gms);
    return Check(result == ERR_OK && signatureChecks == verified + 2 && installed.GetVersionCode() == 2 &&
        installed.app.fingerprint == fixtureFingerprint && installed.GetUid(100) == original.GetUid(100),
        "switch OFF accepts the verified update and preserves its shared UID");
}

static bool SignatureRestoreCommit(const std::string &scenario)
{
    const std::string vending = "com.android.vending";
    const char *frozen = std::getenv("RESTORE_COMMIT_APK");
    assert(frozen != nullptr && fs::is_regular_file(frozen));
    char sha[65]{};
    assert(oh_adapter_apk_sha256(frozen, sha, sizeof(sha)) == 0);
    assert(std::string(sha) == "99e272eb43df794fb96c5c60ca5dfc0b7b96b16465e120b00eda374c559ea272");
    const bool isUpdate = scenario == "signature-restore-update";
    const bool positive = scenario == "signature-restore-positive";
    const bool signatureNegative = scenario == "signature-restore-signature-negative";
    BundleDataMgr manager;
    auto stage = [&](int revision) {
        Apk(vending, revision);
        std::ifstream manifest(apk);
        frozenApkManifest.assign(std::istreambuf_iterator<char>(manifest), {});
        fs::copy_file(frozen, apk, fs::copy_options::overwrite_existing);
    };
    if (isUpdate) {
        stage(1);
        assert(Install(manager) == ERR_OK && realSignatureSuccesses == 1);
        assert(manager.bundleInfos_.at(vending).GetCertificateFingerprint() == fixtureFingerprint);
        assert(manager.store.saved.at(vending) == 1);
        sharedUidEnabled = false;
    }
    const bool hspRemoval = scenario == "signature-restore-hsp-uninstall";
    if (scenario == "signature-restore-uninstall" || hspRemoval) {
        stage(1);
        assert(Install(manager) == ERR_OK && realSignatureSuccesses == 1);
        assert(manager.UpdateBundleInstallState(vending, InstallState::UNINSTALL_START));
        const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        assert(dir >= 0 && MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF));
        close(dir);
        InnerBundleInfo record = manager.bundleInfos_.at(vending);
        const bool disposed = hspRemoval ? manager.RemoveHspModuleByVersionCode(1, record)
            : manager.UpdateBundleInstallState(vending, InstallState::UNINSTALL_SUCCESS);
        const bool retained = manager.IsBundleExist(vending);
        std::printf("uninstall disposed=%d runtime=%d disk=%d state=%zu\n",
            disposed, retained, manager.store.saved.at(vending), manager.installStates_.count(vending));
        return Check(!disposed && retained && manager.store.saved.at(vending) == 1 &&
            manager.installStates_.at(vending) == InstallState::UNINSTALL_START,
            "bundle deletion refused during recovery preserves runtime record and state");
    }
    stage(isUpdate ? 2 : 1);
    if (signatureNegative) {
        std::fstream tamper(apk, std::ios::binary | std::ios::in | std::ios::out);
        tamper.seekg(40);
        char byte = 0;
        tamper.get(byte);
        tamper.seekp(40);
        tamper.put(byte ^ 1);
    }
    const auto beforeOh = ohSuccessEvents;
    const auto beforeAndroid = androidSuccessEvents;
    const auto beforeSignature = realSignatureSuccesses;
    armRestoreOnWrite = !positive;
    InstallParam params;
    params.needSendEvent = true;
    const auto result = Install(manager, apk, params);
    const bool exists = manager.IsBundleExist(vending);
    const auto version = exists ? manager.bundleInfos_.at(vending).GetVersionCode() : 0;
    const auto persisted = manager.store.saved.count(vending) ? manager.store.saved.at(vending) : 0;
    const auto fingerprint = exists ? manager.bundleInfos_.at(vending).GetCertificateFingerprint() : "-";
    const auto stateCount = manager.installStates_.count(vending);
    const bool marker = fs::exists("bmsdb.db.adapter-restore-pending");
    std::printf("commit rc=%d verified=%zu injected=%zu blocked=%zu marker=%d oh=%zu android=%zu "
        "runtime=%u disk=%d state=%zu fingerprint=%s\n", result, realSignatureSuccesses - beforeSignature,
        restoreInjections, blockedRestoreWrites, marker, ohSuccessEvents - beforeOh, androidSuccessEvents - beforeAndroid,
        version, persisted, stateCount, fingerprint.c_str());
    if (signatureNegative) {
        return Check(result == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
            signatureChecks == 1 && realSignatureSuccesses == 0 && !marker && !exists && persisted == 0 &&
            ohSuccessEvents == beforeOh && androidSuccessEvents == beforeAndroid,
            "modified frozen APK is rejected before the armed RDB write");
    }
    if (positive) {
        return Check(result == ERR_OK && realSignatureSuccesses == 1 && !marker && version == 1 &&
            persisted == 1 && fingerprint == fixtureFingerprint && stateCount == 1 &&
            ohSuccessEvents == beforeOh + 1 && androidSuccessEvents == beforeAndroid + 1,
            "verified Vending publishes both success events only after the durable write");
    }
    if (!restoreStarted && restoreInjections == 1) {
        const int dir = open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        assert(dir >= 0);
        const bool after = MarkBundleRestorePending(dir, FIXTURE_RESTORE_PROOF);
        close(dir);
        return Check(result == ERR_OK && realSignatureSuccesses == beforeSignature + 1 &&
            blockedRestoreWrites == 0 && !marker && after && version == (isUpdate ? 2U : 1U) &&
            persisted == static_cast<int>(version) && fingerprint == fixtureFingerprint &&
            ohSuccessEvents == beforeOh + 1 && androidSuccessEvents == beforeAndroid + 1,
            "recovery cannot acquire the exclusive gate during the admitted installer write; it can start after return");
    }
    bool passed = Check(result != ERR_OK && realSignatureSuccesses == beforeSignature + 1 &&
        restoreInjections == 1 && blockedRestoreWrites == 1 && marker &&
        ohSuccessEvents == beforeOh && androidSuccessEvents == beforeAndroid &&
        exists == isUpdate && version == (isUpdate ? 1U : 0U) && persisted == (isUpdate ? 1 : 0) &&
        stateCount == (isUpdate ? 1U : 0U) && (!isUpdate || fingerprint == fixtureFingerprint),
        "recovery entered after successful verification blocks commit and preserves pre-install BMS state");
    if (!passed) {
        return false;
    }
    // Resume on the same service state after the fixture clears its marker.
    assert(fs::remove("bmsdb.db.adapter-restore-pending"));
    return Check(Install(manager) == ERR_OK && manager.bundleInfos_.at(vending).GetVersionCode() == (isUpdate ? 2U : 1U)
        && ohSuccessEvents == beforeOh + 1 && androidSuccessEvents == beforeAndroid + 1,
        "the first install or update can retry after recovery");
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const std::string scenario = argv[1];
    fs::create_directories("input");
    fs::create_directories("journal/stream");
    sharedUidEnabled = true;
    bool passed = false;
    if (scenario.rfind("entry:", 0) == 0) {
        auto separator = scenario.find(':', 6);
        assert(separator != std::string::npos);
        passed = RecoveryEntry(scenario.substr(6, separator - 6), scenario.substr(separator + 1));
    } else if (scenario == "account-removal-frozen" || scenario == "account-removal-admitted" ||
               scenario == "account-creation-frozen" || scenario == "account-creation-admitted") {
        passed = AccountLifecycle(scenario.rfind("account-creation-", 0) == 0, scenario.find("-frozen") != std::string::npos);
    } else if (scenario == "d2-install-snapshot") passed = D2InstallSnapshot(false);
    else if (scenario == "d2-install-snapshot-on") passed = D2InstallSnapshot(true);
    else if (scenario == "d2-install-snapshot-staged") passed = D2InstallSnapshot(true, true);
    else if (scenario == "d2-native-extract-on") passed = D2NativeExtractionFailure(true);
    else if (scenario == "d2-native-extract-off") passed = D2NativeExtractionFailure(false);
    else if (scenario.rfind("d2-install:", 0) == 0) passed = D2InstallMatrix(scenario);
    else if (scenario == "install-admission-frozen") passed = InstallerAdmissionFrozen();
    else if (scenario == "empty-rdb-token") passed = EmptyDbRestart("token-after");
    else if (scenario == "empty-rdb-data") passed = EmptyDbRestart("data-after");
    else if (scenario == "empty-rdb-commit") passed = EmptyDbRestart("commit-before");
    else if (scenario == "failed-rdb") passed = EmptyDbRestart("token-after", true);
    else if (scenario == "token-ipc") passed = TokenIpc();
    else if (scenario == "profiles-on") passed = Profiles(true);
    else if (scenario == "profiles-off") passed = Profiles(false);
    else if (scenario == "pin") passed = PinReject(0);
    else if (scenario == "major") passed = PinReject(1);
    else if (scenario == "clone") passed = PinReject(2);
    else if (scenario == "cross-user") passed = PinReject(3);
    else if (scenario == "chown") passed = TempDirectoryFault(1);
    else if (scenario == "chmod") passed = TempDirectoryFault(2);
    else if (scenario == "directory") passed = DirectoryHap();
    else if (scenario == "enabled-state") passed = EnabledState();
    else if (scenario == "state-write-retry") passed = StateWriteRetry();
    else if (scenario == "uid-collision") passed = Collision();
    else if (scenario == "commit-failure") passed = InstallFailure("commit");
    else if (scenario == "token-failure") passed = InstallFailure("token-before");
    else if (scenario == "data-failure") passed = InstallFailure("data-before");
    else if (scenario == "update") passed = Update();
    else if (scenario == "committed-restart") passed = RecoverCommittedInstall();
    else if (scenario == "group-identity") passed = GroupIdentity();
    else if (scenario == "sealed-bytes") passed = MutableInput();
    else if (scenario == "rename-pin") passed = PinReject(0, true);
    else if (scenario == "sealed-splits") passed = SplitSet(false);
    else if (scenario == "ordinary-large-set") passed = SplitSet(true);
    else if (scenario == "failed-rdb-no-journal") passed = FailedDbWithoutJournal(false);
    else if (scenario == "corrupt-rdb-row") passed = FailedDbWithoutJournal(true);
    else if (scenario == "fallback-generation") passed = FallbackGeneration();
    else if (scenario == "copy-short") passed = ShortCopy();
    else if (scenario == "token-delete-readback") passed = TokenDeleteReadback();
    else if (scenario.rfind("token-service-", 0) == 0) passed = TokenService(scenario);
    else if (scenario == "read-view-minizip") passed = RealReadView();
    else if (scenario == "dexopt-partial-stats") passed = DexoptStats();
    else if (scenario == "regular-input-required") passed = RegularInputRequired();
    else if (scenario == "ordinary-staged-manifest") passed = OrdinaryStagedManifest();
    else if (scenario == "gallery-readonly") passed = GalleryReadOnly();
    else if (scenario == "rdb-delete-readback") passed = RdbDeleteReadback();
    else if (scenario == "rdb-delete-retry-install") passed = RdbDeleteReadback(true);
    else if (scenario == "invalid-caller-uid") passed = InvalidCallerUid();
    else if (scenario == "ordinary-stream-protection") passed = OrdinaryStreamProtection();
    else if (scenario == "signature-group-off-update") passed = SignatureProtectedOffUpdate();
    else if (scenario == "signature-vending-untrusted-update") passed = SignatureVendingUntrustedUpdate();
    else if (scenario == "signature-vending-wrong-cached-leaf") passed = SignatureVendingUntrustedUpdate(true);
    else if (scenario == "signature-rdb-error" || scenario == "signature-unreadable-member" ||
             scenario == "signature-unloaded-vending") passed = SignatureIdentityUnavailable(scenario);
    else if (scenario.rfind("signature-gms-all-defaults-", 0) == 0) passed = SignatureIdentityAllDefaults(scenario);
    else if (scenario.rfind("signature-identity-present-", 0) == 0) passed = SignatureIdentityPresent(scenario);
    else if (scenario.find("-field-") != std::string::npos || scenario.find("-default-") != std::string::npos)
        passed = SignatureIdentityField(scenario);
    else if (scenario.rfind("signature-restore-", 0) == 0) passed = SignatureRestoreCommit(scenario);
    else if (scenario.rfind("signature-", 0) == 0) passed = SignatureAdmission(scenario);
    else return 2;
    return passed ? 0 : 1;
}
