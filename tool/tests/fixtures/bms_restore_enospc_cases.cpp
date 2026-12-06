#undef fstat
#undef write
#undef openat

static int Behavior(bool ok)
{
    return ok ? 0 : 10;
}

static void WriteRecord(const fs::path &path, const std::string &bytes)
{
    std::ofstream file(path, std::ios::binary);
    file.write(bytes.data(), bytes.size());
    file.close();
    assert(!file.fail() && chmod(path.c_str(), 0600) == 0);
}

static int RunEnospc(const std::string &scenario, const std::string &dir)
{
    using namespace NativeRdb;
    const auto pending = fs::path(dir) / pendingName;
    const auto temporary = fs::path(dir) / tempName;
    const auto bound = fs::path(dir) / boundName;
    const auto primary = fs::path(dir) / "bmsdb.db";
    const int dfd = open(dir.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    assert(dfd >= 0);
    ScopeGuard closeDir([dfd] { assert(close(dfd) == 0); });
    BmsRdbConfig cfg{dir};
    RdbDataManager manager(cfg);
    if (scenario == "production-open-private-receipt-namespace") {
        privatePrimaryOpen = primary.string();
        privateReplicaOpen = SqliteUtils::GetSlavePath(privatePrimaryOpen);
        Seed(privatePrimaryOpen, false);
        Seed(privateReplicaOpen, false);
        struct stat entry {};
        assert(stat(primary.c_str(), &entry) == 0);
        const auto identity = std::to_string(entry.st_dev) + ":" + std::to_string(entry.st_ino);
        RdbStoreConfig options(BMS_PRIMARY_OPEN);
        options.SetScalarFunction("bms_restore_expected_primary", 0, [&](const auto &) { return identity; });
        options.SetScalarFunction("bms_restore_replica_opened.1", 2, [](const auto &) { return "unexpected"; });
        SqliteConnection mainConnection(options, true);
        SqliteConnection replicaConnection(options, true, true);
        assert(mainConnection.OpenDatabase(BMS_PRIMARY_OPEN, SQLITE_OPEN_READWRITE) == E_OK);
        assert(replicaConnection.OpenDatabase(BMS_REPLICA_OPEN, SQLITE_OPEN_READWRITE) == E_OK);
        assert(fs::equivalent(privatePrimaryOpen, sqlite3_db_filename(mainConnection.dbHandle_, "main")));
        assert(fs::equivalent(privateReplicaOpen, sqlite3_db_filename(replicaConnection.dbHandle_, "main")));
        const auto [identityRc, identityValue] =
            mainConnection.ExecuteForValue("SELECT bms_restore_same_object('" + identity + "')");
        const auto countReceipts =
            "SELECT count(*) FROM pragma_function_list WHERE name GLOB 'bms_restore_replica_opened.*'";
        const auto [mainRc, mainCount] = mainConnection.ExecuteForValue(countReceipts);
        const auto [replicaRc, replicaCount] = replicaConnection.ExecuteForValue(countReceipts);
        std::cout << "production_open_identity=" << identityValue << " identity_rc=" << identityRc
                  << " main_receipts=" << mainCount << " replica_receipts=" << replicaCount << '\n';
        return Behavior(identityRc == SQLITE_OK && identityValue == "1" &&
            mainRc == SQLITE_OK && mainCount == "0" && replicaRc == SQLITE_OK && replicaCount == "0");
    }
    if (scenario == "empty-pending-private-receipt-namespace") {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        Seed(replica, false);
        RdbStoreConfig options(replica);
        options.SetScalarFunction("ordinary_probe", 2, [](const auto &) { return "ok"; });
        options.SetScalarFunction("bms_restore_replica_opened.1", 2, [](const auto &) { return "unexpected"; });
        SqliteConnection connection(options, true, true);
        assert(connection.InnerOpen(options) == E_OK && connection.SetCustomFunctions(options) == E_OK);
        const auto [publicRc, publicValue] = connection.ExecuteForValue("SELECT ordinary_probe(1, 2)");
        const auto privateRc = connection.ExecuteForValue("SELECT \"bms_restore_replica_opened.1\"(1, 2)").first;
        std::cout << "ordinary_scalar_rc=" << publicRc << " replica_receipt_sql_rc=" << privateRc << '\n';
        return Behavior(publicRc == SQLITE_OK && publicValue == "ok" && privateRc != SQLITE_OK);
    }
    if (scenario == "primary-gone-before-open") {
        Seed(primary.string(), false, true);
        Seed(SqliteUtils::GetSlavePath(primary.string()), false, true);
        removePrimaryBeforeWritableOpen = true;
        const auto rc = manager.GetRdbStoreFromNative();
        std::cout << "rc=" << rc << " primary_recreated=" << fs::exists(primary)
                  << " pending=" << fs::exists(pending) << " restore_calls=" << explicitRestores << '\n';
        return Behavior(rc != E_OK && !removePrimaryBeforeWritableOpen && !fs::exists(primary) &&
            !fs::exists(pending) && explicitRestores == 0);
    }
    if (scenario == "cold-open-shared-gate") {
        Seed(primary.string(), false);
        const int fd = openat(dfd, "bmsdb.db.adapter-restore-gate", O_RDWR | O_CREAT | O_CLOEXEC, 0600);
        assert(fd >= 0 && flock(fd, LOCK_SH | LOCK_NB) == 0);
        ScopeGuard closeGate([fd] { assert(close(fd) == 0); });
        std::map<std::string, std::string> loaded;
        const bool readable = manager.QueryAllData(loaded, true);
        std::cout << "cold_read_under_shared_gate=" << readable << " rows=" << loaded.size()
                  << " restore_calls=" << explicitRestores << '\n';
        return Behavior(readable && loaded.size() == 3 && explicitRestores == 0 && !fs::exists(pending));
    }
    if (scenario == "security-reset-gate") {
        observeSecurityReset = true;
        const auto rc = manager.GetRdbStoreFromNative();
        std::cout << "rc=" << rc << " security_resets=" << securityResets
                  << " gate_free_at_security_reset=" << gateFreeAtSecurityReset << '\n';
        return Behavior(rc == E_OK && securityResets == 1 && gateFreeAtSecurityReset);
    }
    if (scenario == "publish-dir-sync-eio") {
        Seed(primary.string(), false);
        Seed(SqliteUtils::GetSlavePath(primary.string()), false, true);
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        auto *db = Open(replica, SQLITE_OPEN_READWRITE);
        assert(db != nullptr);
        Exec(db, "INSERT INTO installed_bundle (KEY, VALUE) VALUES ('com.android.vending', '10001')");
        assert(sqlite3_close(db) == SQLITE_OK);
        failPendingPublishSync = true;
        const auto first = manager.GetRdbStoreFromNative();
        const bool stranded = fs::exists(pending);
        const auto writesBeforeRetry = writableOpens;
        RdbDataManager retry(cfg);
        const auto second = retry.GetRdbStoreFromNative();
        std::map<std::string, std::string> loaded;
        const bool retained = second == E_OK && retry.QueryAllData(loaded, true) && loaded.size() == 3;
        std::cout << "first_rc=" << first << " pending_after_publish_error=" << stranded
                  << " writes_before_retry=" << writesBeforeRetry << " retry_rc=" << second
                  << " primary_rows_retained=" << retained << '\n';
        return Behavior(first == E_SQLITE_IOERR && injected == 1 && !stranded && writesBeforeRetry == 0 &&
            retained && !fs::exists(pending) && !fs::exists(temporary) && explicitRestores == 0);
    }
    if (scenario == "replica-enospc" || scenario == "healthy-replica-enospc") {
        const bool healthy = scenario == "healthy-replica-enospc";
        if (healthy) Seed(primary.string(), false);
        else WriteRecord(primary, "corrupt primary");
        const auto size = fs::file_size(primary);
        Seed(SqliteUtils::GetSlavePath(primary.string()), false);
        failReplica = true;
        const auto rc = manager.GetRdbStoreFromNative();
        std::cout << "rc=" << rc << " replica_read_failures=" << replicaOpenFailures
                  << " temp_open=" << tempOpens << " writable_open=" << writableOpens << '\n';
        return Behavior(rc == E_SQLITE_IOERR && replicaOpenFailures == 1 && tempOpens == 0 && writableOpens == 0 &&
            explicitRestores == 0 && replicaChecks == 0 && !fs::exists(pending) && !fs::exists(temporary) &&
            fs::file_size(primary) == size);
    }
    if (scenario == "write-enospc" || scenario == "sync-enospc" || scenario == "sync-eio" ||
        scenario == "short-size" || scenario == "invalid-proof" || scenario == "empty-proof") {
        if (scenario == "write-enospc") fault = Fault::WRITE;
        if (scenario == "sync-enospc") fault = Fault::SYNC_SPACE;
        if (scenario == "sync-eio") fault = Fault::SYNC_IO;
        if (scenario == "short-size") fault = Fault::SIZE;
        std::string proof = "sha256:" + std::string(32, 'a');
        if (scenario == "invalid-proof") proof = "wrong";
        if (scenario == "empty-proof") proof.clear();
        const bool published = PublishRestoreRecord(dfd, tempName, pendingName, proof, false);
        std::cout << "published=" << published << " injected=" << injected << " temp_open=" << tempOpens
                  << " pending=" << fs::exists(pending) << " temporary=" << fs::exists(temporary)
                  << " size_at_sync=" << sizeAtMarkerSync << '\n';
        const unsigned expected = fault == Fault::NONE ? 0 : 1;
        const off_t expectedSyncSize = (fault == Fault::SYNC_SPACE || fault == Fault::SYNC_IO ||
            fault == Fault::SIZE) ? static_cast<off_t>(proof.size()) : -1;
        return Behavior(!published && injected == expected && tempOpens == expected &&
            sizeAtMarkerSync == expectedSyncSize && !fs::exists(pending) && !fs::exists(temporary));
    }
    if (scenario == "healthy-empty-replica" || scenario == "failed-empty-replica" ||
        scenario == "empty-integrity-eio" || scenario == "both-empty" || scenario == "both-empty-mode") {
        normalizePrimaryModeOnRead = scenario == "both-empty-mode";
        const bool emptyPrimary = scenario == "both-empty" || normalizePrimaryModeOnRead;
        const bool healthy = scenario == "healthy-empty-replica" || emptyPrimary;
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        Seed(replica, false, true);
        if (scenario == "failed-empty-replica") WriteRecord(primary, "corrupt primary");
        else Seed(primary.string(), false, emptyPrimary);
        if (normalizePrimaryModeOnRead) assert(chmod(primary.c_str(), 0644) == 0);
        failRestoreIntegrity = scenario == "empty-integrity-eio";
        const auto primarySize = fs::file_size(primary);
        const auto rc = manager.GetRdbStoreFromNative();
        std::cout << "rc=" << rc << " pending=" << fs::exists(pending) << " native_writable=" << writableOpens
                  << " native_repair=" << replicaChecks << " explicit_restore=" << explicitRestores << '\n';
        const bool openedAsExpected = rc == (healthy ? E_OK : E_SQLITE_IOERR) && writableOpens == healthy &&
            !fs::exists(pending) && replicaChecks == 0 && explicitRestores == 0 &&
            fs::file_size(primary) == primarySize;
        std::cout << "proof_integrity_reads_failed=" << failedRestoreIntegrityReads << '\n';
        if (!emptyPrimary || !openedAsExpected) {
            return Behavior(openedAsExpected && failedRestoreIntegrityReads == failRestoreIntegrity);
        }
        std::map<std::string, std::string> loaded;
        const bool initialized = manager.QueryAllData(loaded, true) && loaded.empty() &&
            manager.InsertDataWithCode("first.package", "10002") == E_OK &&
            manager.QueryAllData(loaded, true) &&
            loaded == std::map<std::string, std::string>{{"first.package", "10002"}};
        std::cout << "empty_reopen_then_first_insert=" << initialized << '\n';
        return Behavior(initialized && !fs::exists(pending) && replicaChecks == 0 && explicitRestores == 0);
    }
    Seed(primary.string(), false);
    struct stat entry {};
    assert(stat(primary.c_str(), &entry) == 0);
    // Compute the fixture digest independently of the production proof reader.
    const std::string rows = "19:com.android.vending5:10001"
        "22:com.google.android.gms5:10000"
        "22:com.google.android.gsf5:10000";
    unsigned char hash[EVP_MAX_MD_SIZE];
    unsigned int size = 0;
    assert(EVP_Digest(rows.data(), rows.size(), hash, &size, EVP_sha256(), nullptr) == 1 && size == 32);
    const std::string digest = "sha256:" + std::string(reinterpret_cast<const char *>(hash), size);
    const auto identity = std::to_string(entry.st_dev) + ":" + std::to_string(entry.st_ino);
    const bool healthyBound = scenario == "healthy-bound" || scenario == "healthy-bound-wal";
    auto record = (healthyBound ? "bound:healthy:" : "bound:") + identity + "\n" + digest;
    if (scenario != "incomplete-bound") record += "\ncomplete";
    const bool nativeSyncFault = scenario == "legacy-native-sync-eio";
    const bool legacy = nativeSyncFault || scenario == "legacy-retirement-eio";
    if (scenario != "missing-bound" && !legacy) WriteRecord(bound, record);
    if (scenario == "shared-replica-window") {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        assert(!fs::exists(replica));
        stagedReplica = fs::path(dir) / "replica-staged.db";
        Seed(stagedReplica.string(), false);
        const auto rc = manager.GetRdbStoreFromNative();
        std::cout << "native_rc=" << rc << " replica_arrivals=" << replicaArrivals
                  << " temp_opens=" << tempOpens << " writable_opens=" << writableOpens
                  << " pending=" << fs::exists(pending) << " explicit_restores=" << explicitRestores << '\n';
        return Behavior(rc == E_DATABASE_BUSY && replicaArrivals == 1 && fs::exists(replica) &&
            tempOpens == 0 && writableOpens == 0 && !fs::exists(pending) && !fs::exists(temporary) &&
            explicitRestores == 0);
    }
    const bool ioFailure = scenario == "replica-open-eio-failure-marker-enospc";
    const bool noReplica = scenario == "empty-pending-missing-replica";
    const bool zeroReplica = scenario == "empty-pending-zero-replica";
    const bool wrongSchema = scenario == "empty-pending-wrong-replica-schema";
    const bool missingDependency = scenario == "empty-pending-replica-schema-dependency";
    const bool shadowedIntegrity = scenario == "empty-pending-shadowed-replica-integrity";
    const bool deniedIntegrity = scenario == "empty-pending-replica-integrity-denied";
    const bool extraTable = scenario == "empty-pending-replica-extra-table";
    const bool extraView = scenario == "empty-pending-replica-extra-view";
    const bool extraPrimaryView = scenario == "empty-pending-primary-extra-view";
    const bool staleRows = scenario == "empty-pending-stale-replica-rows";
    if (ioFailure || noReplica || zeroReplica || wrongSchema || missingDependency || shadowedIntegrity ||
        deniedIntegrity || extraTable || extraView || extraPrimaryView || staleRows) {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        if (!noReplica && !zeroReplica) {
            Seed(replica, false);
            auto *db = Open(replica, SQLITE_OPEN_READWRITE);
            assert(db != nullptr);
            if (staleRows) {
                Exec(db, "UPDATE installed_bundle SET VALUE='20000' WHERE KEY='com.google.android.gms'");
                assert(sqlite3_changes(db) == 1);
            } else if (wrongSchema) {
                Exec(db, "ALTER TABLE installed_bundle RENAME TO old_bundle;"
                    "CREATE TABLE installed_bundle (KEY TEXT NOT NULL PRIMARY KEY, VALUE TEXT NOT NULL,"
                    "extra TEXT NOT NULL);"
                    "INSERT INTO installed_bundle SELECT KEY, VALUE, 'required' FROM old_bundle;"
                    "DROP TABLE old_bundle");
            } else if (extraTable) {
                Exec(db, "CREATE TABLE unrelated (key TEXT PRIMARY KEY)");
            } else if (extraView) {
                Exec(db, "CREATE VIEW unrelated AS SELECT KEY FROM installed_bundle");
            } else if (extraPrimaryView) {
                auto *master = Open(primary.string(), SQLITE_OPEN_READWRITE);
                assert(master != nullptr);
                Exec(master, "CREATE VIEW unrelated AS SELECT KEY FROM installed_bundle");
                assert(Integrity(master) && sqlite3_close(master) == SQLITE_OK);
            } else if (missingDependency) {
                Exec(db, "CREATE TRIGGER bundle_audit AFTER INSERT ON installed_bundle "
                    "BEGIN INSERT INTO audit VALUES (new.KEY); END");
            } else if (shadowedIntegrity) {
                auto *master = Open(primary.string(), SQLITE_OPEN_READWRITE);
                assert(master != nullptr);
                const char *schema = "CREATE TABLE pragma_integrity_check(integrity_check TEXT);"
                    "INSERT INTO pragma_integrity_check VALUES('ok');"
                    "CREATE TABLE bad_check(value INT CHECK(value=1));";
                Exec(master, schema);
                Exec(db, schema);
                Exec(db, "PRAGMA ignore_check_constraints=ON; INSERT INTO bad_check VALUES(2);"
                    "PRAGMA ignore_check_constraints=OFF");
                assert(Integrity(master) && sqlite3_close(master) == SQLITE_OK);
            }
            assert(Integrity(db) != shadowedIntegrity);
            assert(sqlite3_close(db) == SQLITE_OK);
        } else if (zeroReplica) {
            WriteRecord(replica, "");
        }
        WriteRecord(pending, "");
        WriteRecord(fs::path(dir) / "bmsdb.db.adapter-restore-gate", "");
        struct stat before {}, after {};
        assert(stat(pending.c_str(), &before) == 0);
        failReplicaOpen = ioFailure;
        failFailureMarker = ioFailure;
        denyReplicaIntegrity = deniedIntegrity;
        const auto rc = manager.GetRdbStoreFromNative();
        ErrCode status = E_OK;
        const auto store = manager.GetRdbStore(status);
        const bool pendingRetained = stat(pending.c_str(), &after) == 0 && after.st_size == 0 &&
            before.st_dev == after.st_dev && before.st_ino == after.st_ino;
        const bool markerExists = fs::exists(primary.string() + "-slaveFailure");
        std::cout << "native_rc=" << rc << " consumer=" << (store != nullptr)
                  << " consumer_rc=" << status << " replica_eio=" << haReplicaEio
                  << " marker_enospc=" << haMarkerEnospc << " primary_only_ok=" << haPrimaryOnlySuccesses
                  << " failure_marker=" << markerExists << " original_empty_pending=" << pendingRetained
                  << " replica_integrity_denials=" << haReplicaIntegrityDenials
                  << " recovered=" << recoveredReports << '\n';
        const unsigned attempts = noReplica ? 0 : 2;
        const unsigned faults = ioFailure ? attempts : 0;
        return Behavior(rc == E_DATABASE_BUSY && store == nullptr && status != E_OK && pendingRetained &&
            !markerExists && recoveredReports == 0 && writableOpens == attempts &&
            haReplicaEio == faults && haMarkerEnospc == faults && haPrimaryOnlySuccesses == faults &&
            haReplicaOpens == (ioFailure ? 0 : attempts) &&
            haReplicaIntegrityDenials == (deniedIntegrity ? attempts : 0));
    }
    if (scenario == "empty-pending-integer-replica-rows") {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        Seed(replica, false);
        for (const auto &path : {primary.string(), replica}) {
            auto *db = Open(path, SQLITE_OPEN_READWRITE);
            assert(db != nullptr);
            Exec(db, "ALTER TABLE installed_bundle RENAME TO old_bundle");
            Exec(db, path == replica ?
                "create table \"installed_bundle\"( KEY TEXT NOT NULL PRIMARY KEY , VALUE INTEGER NOT NULL )" :
                "CREATE TABLE installed_bundle (KEY TEXT NOT NULL PRIMARY KEY, VALUE INTEGER NOT NULL)");
            Exec(db, "INSERT INTO installed_bundle SELECT KEY, VALUE FROM old_bundle; DROP TABLE old_bundle");
            assert(sqlite3_close(db) == SQLITE_OK);
        }
        WriteRecord(pending, "");
        const auto rc = manager.GetRdbStoreFromNative();
        std::cout << "native_rc=" << rc << " replica_opens=" << haReplicaOpens
                  << " pending=" << fs::exists(pending) << '\n';
        return Behavior(rc == E_OK && haReplicaOpens == 1 && !fs::exists(pending));
    }
    if (scenario == "empty-pending-live-replica-lock") {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        Seed(replica, false);
        WriteRecord(pending, "");
        holdReplicaRead = true;
        ErrCode status = E_OK;
        const auto store = manager.GetRdbStore(status);
        assert(store != nullptr && status == E_OK);
        const pid_t parent = getpid();
        const pid_t pid = fork();
        assert(pid >= 0);
        if (pid == 0) {
            const int fd = open(replica.c_str(), O_RDWR | O_CLOEXEC);
            assert(fd >= 0);
            // SQLite's Unix VFS SHARED_FIRST byte in rollback journal mode.
            struct flock lock {};
            lock.l_type = F_WRLCK;
            lock.l_whence = SEEK_SET;
            lock.l_start = 0x40000002;
            lock.l_len = 1;
            assert(fcntl(fd, F_GETLK, &lock) == 0);
            _exit(lock.l_type == F_RDLCK && lock.l_pid == parent ? 0 : 10);
        }
        int child = 0;
        assert(waitpid(pid, &child, 0) == pid && WIFEXITED(child));
        const bool readerLockHeld = WEXITSTATUS(child) == 0;
        std::cout << "native_rc=" << status << " replica_read_lock_held=" << readerLockHeld
                  << " pending=" << fs::exists(pending) << '\n';
        return Behavior(readerLockHeld && haReplicaOpens == 1 && !fs::exists(pending));
    }
    if (scenario == "empty-pending-reopen-with-live-consumer") {
        Seed(SqliteUtils::GetSlavePath(primary.string()), false);
        WriteRecord(pending, "");
        ErrCode status = E_OK;
        const auto first = manager.GetRdbStore(status);
        assert(first != nullptr && status == E_OK && !fs::exists(pending));
        WriteRecord(pending, "");
        RdbDataManager retry(cfg);
        const auto rc = retry.GetRdbStoreFromNative();
        const bool distinct = haReceiptNames.size() == 2 && haReceiptNames[0] != haReceiptNames[1];
        std::cout << "second_rc=" << rc << " cache_hits=" << haCacheHits
                  << " replica_opens=" << haReplicaOpens << " pending=" << fs::exists(pending)
                  << " distinct_receipt_names=" << distinct << '\n';
        return Behavior(rc == E_OK && haCacheHits == 0 && haReplicaOpens == 2 && !fs::exists(pending) && distinct);
    }
    if (scenario == "empty-pending-replica-wal") {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        Seed(replica, false, true);
        auto *writer = Open(replica, SQLITE_OPEN_READWRITE);
        assert(writer != nullptr);
        ScopeGuard closeWriter([writer] { assert(sqlite3_close(writer) == SQLITE_OK); });
        Exec(writer, "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA wal_autocheckpoint=0;");
        Exec(writer, INSERT_GMS);
        const auto walSize = fs::file_size(replica + "-wal");
        assert(walSize > 0);
        WriteRecord(pending, "");
        struct stat before {}, after {};
        assert(stat(pending.c_str(), &before) == 0);
        ErrCode status = E_OK;
        const auto exposed = manager.GetRdbStore(status);
        const bool original = stat(pending.c_str(), &after) == 0 && before.st_ino == after.st_ino &&
            before.st_dev == after.st_dev && after.st_size == 0;
        std::cout << "replica_wal_bytes=" << walSize << " exposed=" << (exposed != nullptr)
                  << " caller_rc=" << status << " original_pending=" << original << '\n';
        if (exposed != nullptr || status == E_OK || !original) return 10;

        assert(sqlite3_wal_checkpoint_v2(writer, "main", SQLITE_CHECKPOINT_TRUNCATE, nullptr, nullptr) == SQLITE_OK);
        RdbDataManager retry(cfg);
        const auto recovered = retry.GetRdbStore(status);
        std::cout << "checkpointed_retry=" << (recovered != nullptr) << " caller_rc=" << status
                  << " pending=" << fs::exists(pending) << '\n';
        return Behavior(recovered != nullptr && status == E_OK && !fs::exists(pending));
    }
    if (scenario == "empty-pending-replica-sync-eio") {
        const auto replica = SqliteUtils::GetSlavePath(primary.string());
        Seed(replica, false);
        WriteRecord(pending, "");
        struct stat before {}, after {};
        assert(stat(pending.c_str(), &before) == 0);
        struct stat replicaEntry {};
        assert(stat(replica.c_str(), &replicaEntry) == 0);
        replicaSyncDevice = replicaEntry.st_dev;
        replicaSyncInode = replicaEntry.st_ino;
        failReplicaSync = true;
        ErrCode status = E_OK;
        const auto exposed = manager.GetRdbStore(status);
        failReplicaSync = false;
        const bool original = stat(pending.c_str(), &after) == 0 && before.st_ino == after.st_ino &&
            before.st_dev == after.st_dev && after.st_size == 0;
        std::cout << "replica_sync_eio=" << replicaSyncFailures << " exposed=" << (exposed != nullptr)
                  << " original_pending=" << original << '\n';
        return Behavior(replicaSyncFailures > 0 && exposed == nullptr && status != E_OK && original);
    }
    if (scenario == "cached-retirement-eio") {
        ErrCode status = E_OK;
        const auto cached = manager.GetRdbStore(status);
        assert(cached != nullptr && status == E_OK);
        Seed(SqliteUtils::GetSlavePath(primary.string()), false);
        WriteRecord(pending, "");
        absentBeforeSync = pendingName;
        repeatDirectorySyncFailure = true;
        RdbDataManager retiring(cfg);
        const auto retirement = retiring.GetRdbStoreFromNative();
        const auto writesBeforeRetry = writableOpens;
        const auto failuresBeforeRetry = injected;
        const bool exposed = manager.GetRdbStore(status) != nullptr;
        const auto syncFailures = injected - failuresBeforeRetry;
        const bool blocked = !exposed && status != E_OK && syncFailures > 0 && writableOpens == writesBeforeRetry;
        repeatDirectorySyncFailure = false;
        absentBeforeSync = nullptr;
        std::map<std::string, std::string> loaded;
        const bool retry = manager.QueryAllData(loaded, true) && loaded.size() == 3;
        std::cout << "retirement=" << retirement << " exposed_during_eio=" << exposed
                  << " retry_sync_failures=" << syncFailures << " retry_after_sync=" << retry << '\n';
        return Behavior(retirement == E_SQLITE_IOERR && failuresBeforeRetry == 1 && !fs::exists(pending) &&
            blocked && retry && recoveredReports == 0);
    }
    if (scenario == "retirement-gate-busy") {
        ErrCode status = E_OK;
        assert(manager.GetRdbStore(status) != nullptr && status == E_OK);
        Seed(SqliteUtils::GetSlavePath(primary.string()), false);
        WriteRecord(pending, "");
        int ready[2], resume[2];
        assert(pipe(ready) == 0 && pipe(resume) == 0);
        const auto child = fork();
        assert(child >= 0);
        if (child == 0) {
            close(ready[0]);
            close(resume[1]);
            retirementReady = ready[1];
            retirementResume = resume[0];
            RdbDataManager retiring(cfg);
            _exit(retiring.GetRdbStoreFromNative() == E_OK ? 0 : 1);
        }
        close(ready[1]);
        close(resume[0]);
        char signal = 0;
        assert(read(ready[0], &signal, 1) == 1 && signal == 'R');
        close(ready[0]);
        assert(!fs::exists(pending));
        const auto opens = writableOpens;
        const bool cachedExposed = manager.GetRdbStore(status) != nullptr;
        RdbDataManager newcomer(cfg);
        const auto firstOpen = newcomer.GetRdbStoreFromNative();
        const auto prematureOpens = writableOpens - opens;
        signal = 'C';
        assert(write(resume[1], &signal, 1) == 1);
        close(resume[1]);
        int childStatus = 0;
        assert(waitpid(child, &childStatus, 0) == child && WIFEXITED(childStatus) && WEXITSTATUS(childStatus) == 0);
        std::map<std::string, std::string> loaded;
        const bool retry = manager.QueryAllData(loaded, true) && loaded.size() == 3;
        std::cout << "cached_exposed_under_gate=" << cachedExposed
                  << " first_open_under_gate=" << firstOpen << " premature_opens=" << prematureOpens
                  << " retry_after_release=" << retry << '\n';
        return Behavior(!cachedExposed && status != E_OK && firstOpen == E_DATABASE_BUSY && prematureOpens == 0 && retry);
    }
    WriteRecord(pending, legacy ? rows : "");
    if (legacy) {
        fs::create_directory(fs::path(dir) / "lock");
        WriteRecord(fs::path(dir) / "lock" / "bmsdb.db-async.restore.key_lock", "");
        const auto marker = primary.string() + "-restoring";
        WriteRecord(marker, "");
        struct stat pendingEntry {};
        assert(stat(pending.c_str(), &pendingEntry) == 0);
        const timespec times[] = {pendingEntry.st_ctim, pendingEntry.st_ctim};
        assert(utimensat(AT_FDCWD, marker.c_str(), times, 0) == 0);
        assert(utimensat(AT_FDCWD, primary.c_str(), times, 0) == 0);
    }
    if (nativeSyncFault) absentBeforeSync = "bmsdb.db-restoring";
    else if (legacy || scenario == "empty-retirement-eio") absentBeforeSync = pendingName;
    if (scenario == "healthy-bound-wal") WriteRecord(primary.string() + "-wal", "uncheckpointed WAL");
    if (scenario == "valid-bound" || scenario == "healthy-bound" || scenario == "healthy-bound-wal" ||
        scenario == "swap-bound" || scenario == "empty-retirement-eio") {
        Seed(SqliteUtils::GetSlavePath(primary.string()), false);
    }
    if (scenario == "untrusted-journal") {
        WriteRecord(bound, "pending-healthy:" + identity + "\n" + digest);
        WriteRecord(pending, digest);
        fs::create_hard_link(bound, bound.string() + ".alias");
    }
    const bool lockFault = scenario == "worker-open-eio" || scenario == "worker-dir-eio";
    if (lockFault) {
        fs::create_directory(fs::path(dir) / "lock");
        WriteRecord(fs::path(dir) / "lock" / "bmsdb.db-async.restore.key_lock", "");
        failLockOpen = scenario == "worker-dir-eio" ? "lock" : "bmsdb.db-async.restore.key_lock";
    }
    if (scenario == "valid-bound") fault = Fault::WRITE;
    if (scenario == "changed-rows") {
        auto *db = Open(primary.string(), SQLITE_OPEN_READWRITE);
        assert(db != nullptr);
        Exec(db, "UPDATE installed_bundle SET VALUE='10072' WHERE KEY='com.google.android.gms'");
        assert(sqlite3_close(db) == SQLITE_OK);
    }
    if (scenario == "changed-inode") {
        fs::rename(primary, primary.string() + ".original");
        fs::copy_file(primary.string() + ".original", primary);
    }
    if (scenario == "restoring") {
        fs::create_directory(fs::path(dir) / "lock");
        WriteRecord(fs::path(dir) / "lock" / "bmsdb.db-async.restore.key_lock", "");
        WriteRecord(primary.string() + "-restoring", "");
    }
    if (scenario == "failed-marker") WriteRecord(primary.string() + "-slaveFailure", "");
    if (scenario == "linked-pending") fs::create_hard_link(pending, pending.string() + ".alias");
    if (scenario == "group-pending") assert(chmod(pending.c_str(), 0660) == 0);
    if (scenario == "world-pending") assert(chmod(pending.c_str(), 0602) == 0);
    if (scenario == "linked-bound" || scenario == "linked-proof") {
        fs::create_hard_link(bound, bound.string() + ".alias");
    }
    if (scenario == "group-bound") assert(chmod(bound.c_str(), 0660) == 0);
    if (scenario == "world-bound") assert(chmod(bound.c_str(), 0602) == 0);
    if (scenario == "linked-proof") {
        const int fd = open(bound.c_str(), O_RDONLY | O_CLOEXEC);
        assert(fd >= 0);
        const bool rejected = ReadBundleRestoreProofFd(fd).empty();
        assert(close(fd) == 0);
        std::cout << "linked_proof_rejected=" << rejected << '\n';
        return Behavior(rejected);
    }
    if (scenario == "swap-bound") {
        // Byte-identical replacement. Reading by path would change inode.
        WriteRecord(bound.string() + ".replacement", record);
        swapBound = true;
    }
    const auto rc = manager.GetRdbStoreFromNative();
    std::cout << "rc=" << rc << " pending=" << fs::exists(pending) << " writable_open=" << writableOpens
              << " native_marker_open=" << nativeOpens << " bound_open=" << boundOpens
              << " empty=" << emptyReports << " recovered=" << recoveredReports << '\n';
    if (lockFault) {
        std::cout << "worker_lock_open_eio=" << lockOpenFailures << '\n';
        return Behavior(rc == E_SQLITE_IOERR && fs::exists(pending) && lockOpenFailures == 1 &&
            writableOpens == 0 && recoveredReports == 0);
    }
    if (scenario == "empty-retirement-eio") {
        const bool blocked = rc == E_SQLITE_IOERR && injected == 1 && !fs::exists(pending) &&
            recoveredReports == 0;
        absentBeforeSync = pendingName;
        RdbDataManager retry(cfg);
        const auto failedRetry = retry.GetRdbStoreFromNative();
        const bool retryBlocked = failedRetry == E_SQLITE_IOERR && injected == 2 && writableOpens == 1;
        const auto success = retry.GetRdbStoreFromNative();
        std::cout << "retry_with_eio=" << failedRetry << " retry_after_sync=" << success << '\n';
        return Behavior(blocked && retryBlocked && success == E_OK);
    }
    if (legacy) {
        std::ifstream restored(pending, std::ios::binary);
        const std::string bytes((std::istreambuf_iterator<char>(restored)), {});
        std::cout << "retirement_eio=" << injected << " digest_restored=" << (bytes == digest) << '\n';
        const bool blocked = rc == E_SQLITE_IOERR && injected == 1 &&
            bytes == (nativeSyncFault ? rows : digest) && recoveredReports == 0;
        RdbDataManager reopened(cfg);
        const auto retry = reopened.GetRdbStoreFromNative();
        std::cout << "retry=" << retry << " pending=" << fs::exists(pending) << '\n';
        return Behavior(blocked && retry == E_OK && !fs::exists(pending));
    }
    if (scenario == "valid-bound" || scenario == "healthy-bound") {
        std::ifstream settled(bound, std::ios::binary);
        const std::string retained((std::istreambuf_iterator<char>(settled)), {});
        std::map<std::string, std::string> expected{
            {"com.android.vending", "10001"}, {"com.google.android.gms", "10000"}, {"com.google.android.gsf", "10000"}};
        std::map<std::string, std::string> actual;
        return Behavior(rc == E_OK && boundOpens == 1 && manager.QueryAllData(actual, true) && actual == expected &&
            !fs::exists(pending) && emptyReports == 1 && recoveredReports == 1 && haReplicaOpens == 1 &&
            explicitRestores == 0 && retained == record && injected == 0 && tempOpens == 0);
    }
    const bool untrustedPending = scenario == "linked-pending" || scenario == "group-pending" ||
        scenario == "world-pending";
    const unsigned allowedWrites = scenario == "swap-bound" ? 1 : 0;
    return Behavior(rc == ((untrustedPending || scenario == "untrusted-journal") ? E_SQLITE_CORRUPT : E_SQLITE_IOERR) &&
        fs::exists(pending) && emptyReports == !(untrustedPending || scenario == "untrusted-journal") && recoveredReports == 0 &&
        writableOpens == allowedWrites && nativeOpens == 0 && explicitRestores == 0 &&
        (scenario != "swap-bound" || (!swapBound && boundOpens == 1)));
}
