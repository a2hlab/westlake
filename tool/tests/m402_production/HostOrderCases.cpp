static bool SwitchOrder(const std::string &scenario)
{
    const std::string vending = "com.android.vending";
    const std::vector<std::string> packages = {gsf, gms, vending};
    const bool initiallyOn = scenario == "uid-on" || scenario == "off-between";
    sharedUidEnabled = initiallyOn;
    BundleDataMgr manager;
    assert(!manager.LoadDataFromPersistentStorage());
    std::map<std::string, int32_t> initial;
    for (const auto &package : packages) {
        Apk(package);
        const auto result = Install(manager);
        std::printf("first-install package=%s rc=%d\n", package.c_str(), result);
        if (result != ERR_OK) return Check(false, "first install succeeds");
        initial[package] = manager.bundleInfos_.at(package).GetUid(100);
        if (scenario == "off-between") sharedUidEnabled = false;
    }
    const auto shared = [&] { return manager.GetGmsSharedUid(100); };
    const auto noGroup = [&] { return shared() < 0 && !manager.IsGmsUidMember(gsf) && !manager.IsGmsUidMember(gms); };
    std::printf("first-commit GSF=%d GMS=%d Vending=%d group=%d\n",
        initial[gsf], initial[gms], initial[vending], shared());
    if (!Check(initial[vending] != initial[gsf] && initial[vending] != initial[gms] &&
            !manager.IsGmsUidMember(vending), "Vending independent")) {
        return false;
    }
    if (scenario == "off-between") {
        return Check(initial[gsf] != initial[gms] && shared() == initial[gsf] &&
                  manager.IsGmsUidMember(gsf) && !manager.IsGmsUidMember(gms),
            "switch is sampled on each first install");
    }
    if (initiallyOn) {
        if (!Check(initial[gsf] == initial[gms] && shared() == initial[gms] &&
                manager.IsGmsUidMember(gsf) && manager.IsGmsUidMember(gms), "both GSF and GMS commit to shared UID")) {
            return false;
        }
        sharedUidEnabled = false;
        Apk(gms, 2);
        const auto result = Install(manager);
        std::printf("member-update-while-off rc=%d\n", result);
        return Check(result == ERR_OK && shared() == initial[gms] &&
                  manager.bundleInfos_.at(gms).GetVersionCode() == 2,
            "existing member updates while OFF and retains UID");
    }
    if (!Check(initial[gsf] != initial[gms] && noGroup(), "OFF assigns three separate UIDs")) {
        return false;
    }

    sharedUidEnabled = true;
    if (!Check(noGroup(), "enabling the parameter alone leaves no shared group")) return false;
    bool ok = true;
    for (const auto &package : {gsf, gms}) {
        Apk(package, 2);
        const auto result = Install(manager);
        const auto &record = manager.bundleInfos_.at(package);
        std::printf("ordinary-update-while-on package=%s rc=%d uid=%d version=%d\n",
            package.c_str(), result, record.GetUid(100), record.GetVersionCode());
        ok &= Check(result == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE &&
                record.GetUid(100) == initial[package] && record.GetVersionCode() == 1 && noGroup(),
            "ordinary update cannot enroll or replace prior commit");
        InnerBundleUserInfo user;
        user.bundleName = package;
        user.bundleUserInfo.userId = 100;
        ok &= Check(manager.ReserveGmsUid(user, true) == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE,
            "allocator independently refuses update of nonmember");
        ok &= Check(manager.ReserveGmsUid(user, false) == ERR_APPEXECFWK_INSTALL_FAILED_INCONSISTENT_SIGNATURE,
            "allocator refuses first install while stock UID is still reserved");
    }
    if (!ok) return false;
    // The selected harness substitutes the ordinary uninstall tail. Keep this
    // boundary explicit when interpreting the following clean-reinstall result.
    for (const auto &package : {gsf, gms}) {
        const auto removed = Uninstall(manager, package);
        std::printf("ordinary-uninstall package=%s rc=%d\n", package.c_str(), removed);
        if (!Check(removed == ERR_OK && !manager.IsBundleExist(package), "ordinary fixture clears installed record"))
            return false;
    }
    for (const auto &package : {gsf, gms}) {
        Apk(package, 2);
        const auto result = Install(manager);
        std::printf("fresh-reinstall package=%s rc=%d\n", package.c_str(), result);
        if (!Check(result == ERR_OK, "fresh protected installation succeeds")) return false;
    }
    return Check(shared() >= 0 && manager.bundleInfos_.at(gsf).GetUid(100) == shared() &&
              manager.bundleInfos_.at(gms).GetUid(100) == shared() &&
              manager.bundleInfos_.at(vending).GetUid(100) != shared(),
        "clean reinstall enrolls both and leaves Vending independent");
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    const std::string scenario = argv[1];
    if (scenario == "group-identity") return m402LifecycleMain(argc, argv);
    fs::create_directories("input");
    fs::create_directories("journal/stream");
    return SwitchOrder(scenario) ? 0 : 1;
}
