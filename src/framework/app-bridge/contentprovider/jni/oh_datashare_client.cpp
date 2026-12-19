/*
 * oh_datashare_client.cpp
 *
 * OpenHarmony DataShareHelper IPC client implementation (Stage model).
 *
 * Connects to OH DataShareExtensionAbility via DataShareHelper API and
 * provides CRUD, file, and type operations. Converts between Android-style
 * SQL selection strings and OH DataSharePredicates.
 *
 * This file also contains JNI native method implementations called by
 * ContentProviderBridge.java.
 *
 * Reference paths:
 *   OH: distributeddatamgr/data_share/interfaces/inner_api/common/include/datashare_helper.h
 *   OH: ability_rt/interfaces/inner_api/ability_manager/include/ability_manager_client.h
 */
#include "oh_datashare_client.h"
#include <android/log.h>
#include <map>
#include <sstream>
#include <regex>

// OH SDK headers (provided at build time)
#include "datashare_helper.h"
#include "datashare_predicates.h"
#include "datashare_values_bucket.h"
#include "datashare_result_set.h"
#include "ipc_skeleton.h"
#include "uri.h"
#include "data_ability_observer_stub.h"
#include "adapter_bridge.h"   // AdapterBridge::getEnv for the observer upcall
#include "oh_common_event_client.h"        // publish adapter.event.SETTING_CHANGED (writer announce)
#include "package_cache_invalidator.h"     // PackageCacheInvalidatorReady: the CES relay is up

#define LOG_TAG "OH_DataShareClient"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {

// ==================== JNI Cache ====================

// Cached JNI class/method IDs for MatrixCursor construction
static jclass g_matrixCursorClass = nullptr;
static jmethodID g_matrixCursorInit = nullptr;    // (String[])V
static jmethodID g_matrixCursorNewRow = nullptr;   // ()MatrixCursor.RowBuilder
static jclass g_rowBuilderClass = nullptr;
// ContentProviderBridge.onOhKeyChanged(String) -- bound in register_ContentProviderBridge
static jclass g_bridgeClass = nullptr;
static jmethodID g_onOhKeyChanged = nullptr;

// Settings change relay (content_provider_datashare_design_v2 ch.10, D).
// Normal HAPs may not observe settingsdata (DataObsMgrService refuses with
// DATAOBS_NOT_SYSTEM_APP unless the provider is in publicProvider), so the
// writers announce instead: every Android process that writes a setting
// through ContentProviderBridge publishes adapter.event.SETTING_CHANGED with
// the key name as data, and every Android process' change hub
// (package_cache_invalidator.cpp) delivers it here.  A per-key OH observer
// is still attempted first and used when the platform allows it.
constexpr const char* kSettingChangedEvent = "adapter.event.SETTING_CHANGED";
// Observer handle meaning "no OH observer, covered by the CES relay".
constexpr long kObserverViaRelay = -1;

// Deliver "settingsdata key `name` changed" to ContentProviderBridge.onOhKeyChanged.
void DataShareNotifySettingChanged(const std::string& name) {
    if (!g_bridgeClass || !g_onOhKeyChanged) {
        LOGW("setting %{public}s changed: Java upcall not bound", name.c_str());
        return;
    }
    JNIEnv* env = AdapterBridge::getInstance().getEnv();
    if (!env) {
        LOGE("setting %{public}s changed: no JNIEnv", name.c_str());
        return;
    }
    jstring jName = env->NewStringUTF(name.c_str());
    env->CallStaticVoidMethod(g_bridgeClass, g_onOhKeyChanged, jName);
    if (env->ExceptionCheck()) {
        LOGE("setting %{public}s changed: Java exception", name.c_str());
        env->ExceptionClear();
    }
    if (jName) env->DeleteLocalRef(jName);
}

// One per observed settingsdata key.  OnChange arrives on an OH IPC thread
// and carries no payload (IDataAbilityObserver::OnChange()), so the key is
// remembered here and handed back to Java as the tag it was registered with.
class KeyObserver : public OHOS::AAFwk::DataAbilityObserverStub {
public:
    explicit KeyObserver(std::string tag) : tag_(std::move(tag)) {}
    void OnChange() override { DataShareNotifySettingChanged(tag_); }
private:
    std::string tag_;
};
static jmethodID g_rowBuilderAdd = nullptr;        // (Object)MatrixCursor.RowBuilder

/**
 * Initialize JNI class/method ID cache. Called once from JNI_OnLoad context.
 */
bool initDataShareJniCache(JNIEnv* env) {
    jclass cls = env->FindClass("android/database/MatrixCursor");
    if (!cls) {
        LOGE("Failed to find MatrixCursor class");
        return false;
    }
    g_matrixCursorClass = (jclass)env->NewGlobalRef(cls);

    g_matrixCursorInit = env->GetMethodID(cls, "<init>", "([Ljava/lang/String;)V");
    g_matrixCursorNewRow = env->GetMethodID(cls, "newRow",
        "()Landroid/database/MatrixCursor$RowBuilder;");
    if (!g_matrixCursorInit || !g_matrixCursorNewRow) {
        LOGE("Failed to find MatrixCursor methods");
        return false;
    }

    jclass rbCls = env->FindClass("android/database/MatrixCursor$RowBuilder");
    if (!rbCls) {
        LOGE("Failed to find MatrixCursor.RowBuilder class");
        return false;
    }
    g_rowBuilderClass = (jclass)env->NewGlobalRef(rbCls);
    g_rowBuilderAdd = env->GetMethodID(rbCls, "add",
        "(Ljava/lang/Object;)Landroid/database/MatrixCursor$RowBuilder;");
    if (!g_rowBuilderAdd) {
        LOGE("Failed to find RowBuilder.add method");
        return false;
    }

    LOGI("DataShare JNI cache initialized");
    return true;
}

// ==================== OHDataShareClient ====================

OHDataShareClient::OHDataShareClient(const std::string& bundleName)
    : bundleName_(bundleName) {
}

OHDataShareClient::~OHDataShareClient() {
    disconnect();
}

std::shared_ptr<OHDataShareClient> OHDataShareClient::create(
        const std::string& bundleName) {
    auto client = std::shared_ptr<OHDataShareClient>(
        new OHDataShareClient(bundleName));
    if (!client->connect()) {
        LOGE("Failed to connect DataShareHelper for bundle=%{public}s", bundleName.c_str());
        return nullptr;
    }
    return client;
}

std::shared_ptr<OHDataShareClient> OHDataShareClient::createExt(
        const std::string& bundleName, const std::string& extUri, long ohTokenAddr) {
    if (ohTokenAddr == 0 || extUri.empty()) {
        LOGE("createExt: bundle=%{public}s needs a caller token and an ext uri "
             "(token=0x%{public}lx)", bundleName.c_str(), ohTokenAddr);
        return nullptr;
    }
    auto client = std::shared_ptr<OHDataShareClient>(new OHDataShareClient(bundleName));
    client->extUri_ = extUri;
    // Same raw-address convention as oh_ability_manager_client.cpp: the address
    // is a live OH ability token of this process; the sptr keeps it referenced.
    client->token_ = OHOS::sptr<OHOS::IRemoteObject>(
        reinterpret_cast<OHOS::IRemoteObject*>(ohTokenAddr));
    if (!client->connect()) {
        LOGE("Failed to connect DataShareHelper (extension) for bundle=%{public}s",
             bundleName.c_str());
        return nullptr;
    }
    return client;
}

bool OHDataShareClient::connect() {
    LOGI("Connecting DataShareHelper: bundle=%{public}s", bundleName_.c_str());

    if (!extUri_.empty()) {
        // Extension mode (mediastore_bridge_design 6.2): AMS ConnectAbility to the
        // provider's DataShareExtAbility, authorised as the calling HAP.  The
        // silent-access proxy below cannot reach a provider that publishes no
        // proxyData for the URI (datamgr DataProviderConfig -> E_URI_NOT_EXIST).
        helper_ = OHOS::DataShare::DataShareHelper::Creator(token_, extUri_);
        if (helper_ == nullptr) {
            LOGE("DataShareHelper::Creator(token, %{public}s) returned null for %{public}s",
                 extUri_.c_str(), bundleName_.c_str());
            return false;
        }
        connected_ = true;
        LOGI("Connected DataShareHelper (extension): bundle=%{public}s uri=%{public}s",
             bundleName_.c_str(), extUri_.c_str());
        return true;
    }

    // Use OH silent-access (proxy) path.  CreateOptions.isProxy_ defaults to true;
    // the proxy path connects through the datashare_service SA and needs NO caller
    // token — exactly what the adapter (which has no system SA remoteObject) needs.
    // The non-proxy path requires a token, and Creator returns null early without
    // one (datashare_helper.cpp: !isProxy_ && token==nullptr -> nullptr), which was
    // the root cause of settings acquireProvider failing.
    OHOS::DataShare::CreateOptions options;
    options.isProxy_ = true;

    // settingsdata is a silent-access proxy source keyed by a single KEYWORD/VALUE
    // table; it must be addressed by its full proxy URI (module/store/table +
    // ?Proxy=true), not a bare bundle URI.  Ref OH SettingProvider
    // (setting_provider.cpp): datashare:///com.ohos.settingsdata/entry/settingsdata/
    // SETTINGSDATA?Proxy=true.
    std::string baseUri;
    if (bundleName_ == "com.ohos.settingsdata") {
        baseUri = "datashare:///com.ohos.settingsdata/entry/settingsdata/SETTINGSDATA?Proxy=true";
    } else {
        baseUri = "datashare:///" + bundleName_ + "?Proxy=true";
    }
    helper_ = OHOS::DataShare::DataShareHelper::Creator(baseUri, options, bundleName_);

    if (helper_ == nullptr) {
        LOGE("DataShareHelper::Creator returned null for %{public}s", baseUri.c_str());
        return false;
    }

    connected_ = true;
    LOGI("Connected DataShareHelper: bundle=%{public}s", bundleName_.c_str());
    return true;
}

void OHDataShareClient::disconnect() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (helper_) {
        observers_.clear();   // helper_->Release() drops the registrations server-side
        helper_->Release();
        helper_ = nullptr;
    }
    connected_ = false;
    LOGI("Disconnected DataShareHelper: bundle=%{public}s", bundleName_.c_str());
}

// ==================== CRUD Operations ====================

jobject OHDataShareClient::query(const std::string& uri,
        const std::vector<std::string>& columns,
        const std::string& selection,
        const std::vector<std::string>& selArgs,
        const std::string& sortOrder,
        JNIEnv* env) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) {
        LOGE("query: helper is null");
        return nullptr;
    }

    OHOS::Uri ohUri(uri);
    auto predicates = buildPredicates(selection, selArgs);

    // Add sort order if provided
    if (!sortOrder.empty()) {
        // Parse "column ASC" or "column DESC"
        std::string col = sortOrder;
        bool asc = true;
        size_t space = sortOrder.rfind(' ');
        if (space != std::string::npos) {
            std::string dir = sortOrder.substr(space + 1);
            col = sortOrder.substr(0, space);
            if (dir == "DESC" || dir == "desc") {
                asc = false;
            }
        }
        if (asc) {
            predicates->OrderByAsc(col);
        } else {
            predicates->OrderByDesc(col);
        }
    }

    // Execute query — V7 inner_api takes columns as non-const reference, so
    // copy from our const& parameter into a mutable local.
    std::vector<std::string> columnsCopy = columns;
    auto resultSet = helper_->Query(ohUri, *predicates, columnsCopy);
    if (resultSet == nullptr) {
        LOGW("query returned null ResultSet for %{public}s", uri.c_str());
        return nullptr;
    }

    LOGI("query: uri=%{public}s, resultSet obtained", uri.c_str());
    return resultSetToCursor(resultSet, env);
}

// Shape of a PRESENT settings read, for `detail` (uimode probe: once the
// settings.uiappearance.darkmode_mode row existed, it read back as a NULL VALUE although OH's writers store
// "0"/"1"; evidence/fix-uimode/probe-b/RUN-20261118.md).  Row count, the result's column names and the VALUE
// cell type of each row (at most 8), so one board read shows whether several rows match the KEYWORD or the
// only row really carries NULL.  Diagnostics only: the caller's status and value are already decided.
static std::string describeSettingRows(OHOS::DataShare::DataShareResultSet& rs, int count) {
    std::string d = "rows=" + std::to_string(count) + " cols=";
    std::vector<std::string> names;
    int rc = rs.GetAllColumnNames(names);
    if (rc != 0) {
        d += "rc" + std::to_string(rc);
    } else {
        for (size_t i = 0; i < names.size(); ++i) d += (i ? "," : "") + names[i];
    }
    d += " types=";
    const int n = count < 8 ? count : 8;
    for (int i = 0; i < n; ++i) {
        OHOS::DataShare::DataType t = OHOS::DataShare::DataType::TYPE_NULL;
        rc = rs.GoToRow(i);
        if (rc == 0) rc = rs.GetDataType(0, t);
        if (i) d += ",";
        if (rc != 0) {
            d += "rc" + std::to_string(rc);
            continue;
        }
        switch (t) {
            case OHOS::DataShare::DataType::TYPE_NULL: d += "NULL"; break;
            case OHOS::DataShare::DataType::TYPE_INTEGER: d += "INTEGER"; break;
            case OHOS::DataShare::DataType::TYPE_FLOAT: d += "FLOAT"; break;
            case OHOS::DataShare::DataType::TYPE_STRING: d += "STRING"; break;
            case OHOS::DataShare::DataType::TYPE_BLOB: d += "BLOB"; break;
            default: d += "type" + std::to_string(static_cast<int>(t)); break;
        }
    }
    if (count > n) d += ",...";
    return d;
}

int OHDataShareClient::querySetting(const std::string& uri, const std::string& key,
        std::string& value, std::string& detail) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) {
        detail = "helper is null";
        return SETTING_FAILED;
    }
    OHOS::Uri ohUri(uri);
    OHOS::DataShare::DataSharePredicates predicates;
    predicates.EqualTo("KEYWORD", key);
    std::vector<std::string> columns = {"VALUE"};
    OHOS::DataShare::DatashareBusinessError error;
    auto resultSet = helper_->Query(ohUri, predicates, columns, &error);
    if (error.GetCode() != 0) {
        detail = "business error " + std::to_string(error.GetCode()) + " " + error.GetMessage();
        if (resultSet) resultSet->Close();
        return SETTING_FAILED;
    }
    if (resultSet == nullptr) {
        detail = "no ResultSet";
        return SETTING_FAILED;
    }
    int status = SETTING_FAILED;
    int count = -1;
    OHOS::DataShare::DataType cellType = OHOS::DataShare::DataType::TYPE_NULL;
    int rc = resultSet->GetRowCount(count);
    if (rc != 0) {                                   // E_OK
        detail = "GetRowCount rc=" + std::to_string(rc);
    } else if (count == 0) {
        status = SETTING_ABSENT;
    } else if (count < 0) {
        detail = "row count " + std::to_string(count);
    } else if ((rc = resultSet->GoToFirstRow()) != 0) {
        detail = "GoToFirstRow rc=" + std::to_string(rc) + " (count " + std::to_string(count) + ")";
    } else if ((rc = resultSet->GetDataType(0, cellType)) != 0) {
        detail = "GetDataType rc=" + std::to_string(rc);
    } else if (cellType == OHOS::DataShare::DataType::TYPE_NULL) {
        // GetString returns E_OK for a NULL cell without touching the value
        // (datashare_result_set.cpp), which would read back as "".  A stored
        // NULL is reported as such; the JNI result then carries a null value.
        // GetDataType reads the cell through the same block lookup as
        // GetString; IsColumnNull is not used, its CheckState also needs the
        // column names, which GetString does not.
        status = SETTING_PRESENT_NULL;
        detail = describeSettingRows(*resultSet, count);
    } else if ((rc = resultSet->GetString(0, value)) != 0) {
        detail = "GetString rc=" + std::to_string(rc);
    } else {
        status = SETTING_PRESENT;
        detail = describeSettingRows(*resultSet, count);
    }
    resultSet->Close();
    return status;
}

// The row nativeQuerySetting hands to Java (OhSettingRead.fromNative) for one querySetting outcome:
// the status as a decimal string, the value only for SETTING_PRESENT (Java null for every other
// status, SETTING_PRESENT_NULL included), the detail as is.  has[i] false = a null element.  No JNI
// here, so tool/tests/host_uimode_native_test.py compiles it with querySetting.
static void settingResultRow(int status, const std::string& value, const std::string& detail,
                             std::string out[3], bool has[3]) {
    out[0] = std::to_string(status);
    out[1] = value;
    out[2] = detail;
    has[0] = true;
    has[1] = status == OHDataShareClient::SETTING_PRESENT;
    has[2] = true;
}

int OHDataShareClient::insert(const std::string& uri,
        const std::vector<ContentValueEntry>& entries) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) {
        LOGE("insert: helper is null");
        return -1;
    }

    OHOS::Uri ohUri(uri);
    auto bucket = buildValuesBucket(entries);

    int result = helper_->Insert(ohUri, *bucket);
    LOGI("insert: uri=%{public}s, result=%{public}d", uri.c_str(), result);
    return result;
}

int OHDataShareClient::update(const std::string& uri,
        const std::vector<ContentValueEntry>& entries,
        const std::string& selection,
        const std::vector<std::string>& selArgs) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) {
        LOGE("update: helper is null");
        return -1;
    }

    OHOS::Uri ohUri(uri);
    auto predicates = buildPredicates(selection, selArgs);
    auto bucket = buildValuesBucket(entries);

    int result = helper_->Update(ohUri, *predicates, *bucket);
    LOGI("update: uri=%{public}s, result=%{public}d", uri.c_str(), result);
    return result;
}

int OHDataShareClient::deleteRecords(const std::string& uri,
        const std::string& selection,
        const std::vector<std::string>& selArgs) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) {
        LOGE("deleteRecords: helper is null");
        return -1;
    }

    OHOS::Uri ohUri(uri);
    auto predicates = buildPredicates(selection, selArgs);

    int result = helper_->Delete(ohUri, *predicates);
    LOGI("deleteRecords: uri=%{public}s, result=%{public}d", uri.c_str(), result);
    return result;
}

std::string OHDataShareClient::getType(const std::string& uri) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) return "";

    OHOS::Uri ohUri(uri);
    std::string type = helper_->GetType(ohUri);
    LOGI("getType: uri=%{public}s, type=%{public}s", uri.c_str(), type.c_str());
    return type;
}

int OHDataShareClient::openFile(const std::string& uri, const std::string& mode) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) {
        LOGE("openFile: helper is null");
        return -1;
    }

    OHOS::Uri ohUri(uri);
    int fd = helper_->OpenFile(ohUri, mode);
    LOGI("openFile: uri=%{public}s, mode=%{public}s, fd=%{public}d", uri.c_str(), mode.c_str(), fd);
    return fd;
}

// ==================== Data Conversion Helpers ====================

std::shared_ptr<OHOS::DataShare::DataSharePredicates>
OHDataShareClient::buildPredicates(const std::string& selection,
                                    const std::vector<std::string>& selArgs) {
    auto predicates = std::make_shared<OHOS::DataShare::DataSharePredicates>();

    if (selection.empty()) {
        return predicates;
    }

    // Parse SQL-style selection into OH DataSharePredicates.
    //
    // Supports basic patterns:
    //   "column = ?"          -> EqualTo(column, value)
    //   "column != ?"         -> NotEqualTo(column, value)
    //   "column > ?"          -> GreaterThan(column, value)
    //   "column < ?"          -> LessThan(column, value)
    //   "column >= ?"         -> GreaterThanOrEqualTo(column, value)
    //   "column <= ?"         -> LessThanOrEqualTo(column, value)
    //   "column LIKE ?"       -> Like(column, value)
    //   "column IS NULL"      -> IsNull(column)
    //   "column IS NOT NULL"  -> IsNotNull(column)
    //   Connected by AND / OR

    // Tokenize by AND / OR
    std::regex splitPattern(R"(\s+(AND|OR)\s+)", std::regex::icase);
    std::sregex_token_iterator iter(selection.begin(), selection.end(), splitPattern, {-1, 1});
    std::sregex_token_iterator end;

    int argIdx = 0;
    bool firstClause = true;

    while (iter != end) {
        std::string token = iter->str();
        ++iter;

        // Trim whitespace
        size_t start = token.find_first_not_of(" \t");
        size_t stop = token.find_last_not_of(" \t");
        if (start == std::string::npos) continue;
        token = token.substr(start, stop - start + 1);

        // Check if this token is a connector (AND/OR)
        if (token == "AND" || token == "and" || token == "And") {
            predicates->And();
            continue;
        }
        if (token == "OR" || token == "or" || token == "Or") {
            predicates->Or();
            continue;
        }

        // Parse condition: "column operator value_or_?"
        // Handle IS NULL / IS NOT NULL
        std::regex isNullPattern(R"((\w+)\s+IS\s+NULL)", std::regex::icase);
        std::regex isNotNullPattern(R"((\w+)\s+IS\s+NOT\s+NULL)", std::regex::icase);
        std::smatch match;

        if (std::regex_match(token, match, isNullPattern)) {
            if (!firstClause) predicates->And();
            predicates->IsNull(match[1].str());
            firstClause = false;
            continue;
        }

        if (std::regex_match(token, match, isNotNullPattern)) {
            if (!firstClause) predicates->And();
            predicates->IsNotNull(match[1].str());
            firstClause = false;
            continue;
        }

        // Parse comparison: column op ?
        std::regex compPattern(R"((\w+)\s*(>=|<=|!=|<>|=|>|<|LIKE|like)\s*\?)");
        if (std::regex_match(token, match, compPattern)) {
            std::string column = match[1].str();
            std::string op = match[2].str();
            std::string value;
            if (argIdx < (int)selArgs.size()) {
                value = selArgs[argIdx++];
            }

            if (!firstClause) {
                // Default AND if no explicit connector was parsed
            }

            if (op == "=" || op == "==") {
                predicates->EqualTo(column, value);
            } else if (op == "!=" || op == "<>") {
                predicates->NotEqualTo(column, value);
            } else if (op == ">") {
                predicates->GreaterThan(column, value);
            } else if (op == "<") {
                predicates->LessThan(column, value);
            } else if (op == ">=") {
                predicates->GreaterThanOrEqualTo(column, value);
            } else if (op == "<=") {
                predicates->LessThanOrEqualTo(column, value);
            } else if (op == "LIKE" || op == "like") {
                predicates->Like(column, value);
            }

            firstClause = false;
            continue;
        }

        // Fallback: if unparseable, use SetWhereClause for raw SQL support
        LOGW("buildPredicates: unparsed clause '%{public}s', using raw where", token.c_str());
        predicates->SetWhereClause(selection);
        predicates->SetWhereArgs(selArgs);
        return predicates;
    }

    return predicates;
}

std::shared_ptr<OHOS::DataShare::DataShareValuesBucket>
OHDataShareClient::buildValuesBucket(const std::vector<ContentValueEntry>& entries) {
    auto bucket = std::make_shared<OHOS::DataShare::DataShareValuesBucket>();

    // V7 unified API: DataShareValuesBucket::Put(name, DataShareValueObject).
    // Type-tagged via DataShareValueObject's std::variant<int64_t,double,string,bool,blob> ctors.
    using DSV = OHOS::DataShare::DataShareValueObject;
    for (const auto& entry : entries) {
        switch (entry.type) {
            case TYPE_NULL:
                bucket->Put(entry.key, DSV());
                break;
            case TYPE_STRING:
                bucket->Put(entry.key, DSV(entry.value));
                break;
            case TYPE_INT:
                bucket->Put(entry.key, DSV(static_cast<int64_t>(std::stoi(entry.value))));
                break;
            case TYPE_LONG:
                bucket->Put(entry.key, DSV(static_cast<int64_t>(std::stoll(entry.value))));
                break;
            case TYPE_FLOAT:
            case TYPE_DOUBLE:
                bucket->Put(entry.key, DSV(std::stod(entry.value)));
                break;
            case TYPE_BLOB:
                bucket->Put(entry.key, DSV(entry.value));
                LOGW("buildValuesBucket: blob key=%{public}s stored as string (TODO: binary)",
                     entry.key.c_str());
                break;
            default:
                bucket->Put(entry.key, DSV(entry.value));
                break;
        }
    }
    return bucket;
}

jobject OHDataShareClient::resultSetToCursor(
        const std::shared_ptr<OHOS::DataShare::DataShareResultSet>& resultSet,
        JNIEnv* env) {
    if (!env || !resultSet) return nullptr;
    if (!g_matrixCursorClass || !g_matrixCursorInit) {
        LOGE("resultSetToCursor: JNI cache not initialized");
        return nullptr;
    }

    // 1. Get column names
    std::vector<std::string> columnNames;
    resultSet->GetAllColumnNames(columnNames);
    int colCount = columnNames.size();

    // Create Java String[] for column names
    jclass stringClass = env->FindClass("java/lang/String");
    jobjectArray jColumns = env->NewObjectArray(colCount, stringClass, nullptr);
    for (int i = 0; i < colCount; i++) {
        jstring jCol = env->NewStringUTF(columnNames[i].c_str());
        env->SetObjectArrayElement(jColumns, i, jCol);
        env->DeleteLocalRef(jCol);
    }

    // 2. Create MatrixCursor
    jobject cursor = env->NewObject(g_matrixCursorClass, g_matrixCursorInit, jColumns);
    env->DeleteLocalRef(jColumns);

    if (cursor == nullptr) {
        LOGE("resultSetToCursor: failed to create MatrixCursor");
        return nullptr;
    }

    // 3. Populate rows
    int rowCount = 0;
    while (resultSet->GoToNextRow() == 0) {
        jobject rowBuilder = env->CallObjectMethod(cursor, g_matrixCursorNewRow);

        for (int col = 0; col < colCount; col++) {
            OHOS::DataShare::DataType dataType;
            resultSet->GetDataType(col, dataType);

            switch (dataType) {
                case OHOS::DataShare::DataType::TYPE_STRING: {
                    std::string val;
                    resultSet->GetString(col, val);
                    jstring jVal = env->NewStringUTF(val.c_str());
                    env->CallObjectMethod(rowBuilder, g_rowBuilderAdd, jVal);
                    env->DeleteLocalRef(jVal);
                    break;
                }
                case OHOS::DataShare::DataType::TYPE_INTEGER: {
                    int64_t val;
                    resultSet->GetLong(col, val);
                    jclass longClass = env->FindClass("java/lang/Long");
                    jmethodID longValueOf = env->GetStaticMethodID(longClass,
                        "valueOf", "(J)Ljava/lang/Long;");
                    jobject jVal = env->CallStaticObjectMethod(longClass, longValueOf, (jlong)val);
                    env->CallObjectMethod(rowBuilder, g_rowBuilderAdd, jVal);
                    env->DeleteLocalRef(jVal);
                    env->DeleteLocalRef(longClass);
                    break;
                }
                case OHOS::DataShare::DataType::TYPE_FLOAT: {
                    double val;
                    resultSet->GetDouble(col, val);
                    jclass doubleClass = env->FindClass("java/lang/Double");
                    jmethodID doubleValueOf = env->GetStaticMethodID(doubleClass,
                        "valueOf", "(D)Ljava/lang/Double;");
                    jobject jVal = env->CallStaticObjectMethod(doubleClass,
                        doubleValueOf, (jdouble)val);
                    env->CallObjectMethod(rowBuilder, g_rowBuilderAdd, jVal);
                    env->DeleteLocalRef(jVal);
                    env->DeleteLocalRef(doubleClass);
                    break;
                }
                case OHOS::DataShare::DataType::TYPE_NULL:
                default: {
                    env->CallObjectMethod(rowBuilder, g_rowBuilderAdd, nullptr);
                    break;
                }
                // Note: BLOB type not handled via MatrixCursor (limitation).
                // For blob columns, store null. Full blob support requires
                // custom Cursor implementation.
            }
        }
        env->DeleteLocalRef(rowBuilder);
        rowCount++;
    }

    LOGI("resultSetToCursor: %{public}d columns, %{public}d rows", colCount, rowCount);
    return cursor;
}

long OHDataShareClient::registerObserver(const std::string& uri, const std::string& tag) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!helper_) return 0;
    OHOS::sptr<OHOS::AAFwk::IDataAbilityObserver> obs = new KeyObserver(tag);
    OHOS::Uri ohUri(uri);
    int rc = helper_->RegisterObserver(ohUri, obs);
    if (rc != 0) {
        // 2228241 = DATAOBS_NOT_SYSTEM_APP: the platform gate for a normal
        // HAP.  The relay covers every write that goes through the adapter;
        // the change source is then the CES subscription of the hub.
        if (PackageCacheInvalidatorReady()) {
            LOGI("RegisterObserver(%{public}s) rc=%{public}d -> covered by %{public}s relay",
                 tag.c_str(), rc, kSettingChangedEvent);
            return kObserverViaRelay;
        }
        LOGW("RegisterObserver(%{public}s) rc=%{public}d and relay not subscribed", uri.c_str(), rc);
        return 0;
    }
    long handle = reinterpret_cast<long>(obs.GetRefPtr());
    observers_[handle] = obs;
    LOGI("observer registered: %{public}s", tag.c_str());
    return handle;
}

void OHDataShareClient::unregisterObserver(const std::string& uri, long observer) {
    if (observer == kObserverViaRelay) return;
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = observers_.find(observer);
    if (it == observers_.end()) return;
    if (helper_) {
        OHOS::Uri ohUri(uri);
        helper_->UnregisterObserver(ohUri, it->second);
    }
    observers_.erase(it);
}

// ==================== OHDataShareClientManager ====================

OHDataShareClientManager& OHDataShareClientManager::getInstance() {
    // Immortal singleton (RC-30): avoids __cxa_finalize reverse-DSO destruction
    // calling ~DataShareHelperImpl() after liboh_kit_datashare's static
    // SubscriberManager recursive_mutex has already been destroyed.
    static OHDataShareClientManager* instance = new OHDataShareClientManager();
    return *instance;
}

long OHDataShareClientManager::createClient(const std::string& bundleName) {
    auto client = OHDataShareClient::create(bundleName);
    if (!client) return 0;

    long handle = reinterpret_cast<long>(client.get());
    {
        std::lock_guard<std::mutex> lock(mutex_);
        clients_[handle] = client;
    }
    LOGI("createClient: bundle=%{public}s, handle=%{public}ld", bundleName.c_str(), handle);
    return handle;
}

long OHDataShareClientManager::createExtClient(const std::string& bundleName,
                                               const std::string& extUri, long ohTokenAddr) {
    auto client = OHDataShareClient::createExt(bundleName, extUri, ohTokenAddr);
    if (!client) return 0;

    long handle = reinterpret_cast<long>(client.get());
    {
        std::lock_guard<std::mutex> lock(mutex_);
        clients_[handle] = client;
    }
    LOGI("createExtClient: bundle=%{public}s uri=%{public}s handle=%{public}ld",
         bundleName.c_str(), extUri.c_str(), handle);
    return handle;
}

std::shared_ptr<OHDataShareClient> OHDataShareClientManager::getClient(long handle) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = clients_.find(handle);
    if (it != clients_.end()) {
        return it->second;
    }
    return nullptr;
}

void OHDataShareClientManager::destroyClient(long handle) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = clients_.find(handle);
    if (it != clients_.end()) {
        LOGI("destroyClient: handle=%{public}ld, bundle=%{public}s",
             handle, it->second->getBundleName().c_str());
        clients_.erase(it);
    }
}

}  // namespace oh_adapter

// ==================== JNI Helper Functions ====================

static std::string jstringToStdString(JNIEnv* env, jstring jstr) {
    if (!jstr) return "";
    const char* raw = env->GetStringUTFChars(jstr, nullptr);
    std::string result(raw);
    env->ReleaseStringUTFChars(jstr, raw);
    return result;
}

static std::vector<std::string> jstringArrayToVector(JNIEnv* env, jobjectArray arr) {
    std::vector<std::string> result;
    if (!arr) return result;
    int len = env->GetArrayLength(arr);
    result.reserve(len);
    for (int i = 0; i < len; i++) {
        jstring js = (jstring)env->GetObjectArrayElement(arr, i);
        result.push_back(jstringToStdString(env, js));
        if (js) env->DeleteLocalRef(js);
    }
    return result;
}

static std::vector<oh_adapter::ContentValueEntry> buildEntries(
        JNIEnv* env, jobjectArray keys, jobjectArray values, jintArray types) {
    std::vector<oh_adapter::ContentValueEntry> entries;
    if (!keys) return entries;

    int len = env->GetArrayLength(keys);
    jint* typeArr = types ? env->GetIntArrayElements(types, nullptr) : nullptr;

    for (int i = 0; i < len; i++) {
        oh_adapter::ContentValueEntry entry;
        jstring jKey = (jstring)env->GetObjectArrayElement(keys, i);
        jstring jVal = (jstring)env->GetObjectArrayElement(values, i);
        entry.key = jstringToStdString(env, jKey);
        entry.value = jstringToStdString(env, jVal);
        entry.type = typeArr ? typeArr[i] : oh_adapter::TYPE_STRING;

        // Handle null marker
        if (entry.value == std::string("\0NULL\0", 6)) {
            entry.type = oh_adapter::TYPE_NULL;
            entry.value = "";
        }

        entries.push_back(std::move(entry));
        if (jKey) env->DeleteLocalRef(jKey);
        if (jVal) env->DeleteLocalRef(jVal);
    }

    if (typeArr) env->ReleaseIntArrayElements(types, typeArr, 0);
    return entries;
}

// ==================== JNI Native Method Implementations ====================
// Called by ContentProviderBridge.java

extern "C" {

using namespace oh_adapter;

// ContentProviderBridge.nativeConnectExt(bundle, extUri, ohTokenAddr)
jlong ds_connectExt(JNIEnv* env, jclass, jstring bundleName, jstring extUri, jlong ohTokenAddr) {
    std::string bundle = jstringToStdString(env, bundleName);
    std::string uri = jstringToStdString(env, extUri);
    return OHDataShareClientManager::getInstance().createExtClient(
        bundle, uri, static_cast<long>(ohTokenAddr));
}

JNIEXPORT jlong JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeConnect(
        JNIEnv* env, jclass clazz, jstring bundleName) {
    std::string bundle = jstringToStdString(env, bundleName);
    return OHDataShareClientManager::getInstance().createClient(bundle);
}

JNIEXPORT void JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeDisconnect(
        JNIEnv* env, jclass clazz, jlong handle) {
    OHDataShareClientManager::getInstance().destroyClient(handle);
}

JNIEXPORT jobject JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeQuery(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri,
        jobjectArray projection, jstring selection, jobjectArray selectionArgs,
        jstring sortOrder) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) {
        LOGE("nativeQuery: invalid handle %{public}ld", (long)handle);
        return nullptr;
    }

    return client->query(
        jstringToStdString(env, ohUri),
        jstringArrayToVector(env, projection),
        jstringToStdString(env, selection),
        jstringArrayToVector(env, selectionArgs),
        jstringToStdString(env, sortOrder),
        env);
}

// ContentProviderBridge.nativeQuerySetting(handle, ohUri, key) -> {status, value, detail}
// (status: OHDataShareClient::SETTING_PRESENT / _ABSENT / _FAILED / _PRESENT_NULL, as a decimal
// string; value is null unless SETTING_PRESENT)
JNIEXPORT jobjectArray JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeQuerySetting(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri, jstring key) {
    std::string value;
    std::string detail;
    int status;
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) {
        status = OHDataShareClient::SETTING_FAILED;
        detail = "invalid handle";
    } else {
        status = client->querySetting(jstringToStdString(env, ohUri), jstringToStdString(env, key),
                                      value, detail);
    }
    jclass stringClass = env->FindClass("java/lang/String");
    jobjectArray out = env->NewObjectArray(3, stringClass, nullptr);
    if (out == nullptr) return nullptr;
    std::string fields[3];
    bool has[3];
    settingResultRow(status, value, detail, fields, has);
    for (int i = 0; i < 3; i++) {
        if (!has[i]) continue;   // null element
        jstring s = env->NewStringUTF(fields[i].c_str());
        env->SetObjectArrayElement(out, i, s);
        env->DeleteLocalRef(s);
    }
    return out;
}

JNIEXPORT jint JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeInsert(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri,
        jobjectArray keys, jobjectArray values, jintArray types) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) {
        LOGE("nativeInsert: invalid handle %{public}ld", (long)handle);
        return -1;
    }

    return client->insert(
        jstringToStdString(env, ohUri),
        buildEntries(env, keys, values, types));
}

JNIEXPORT jint JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeUpdate(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri,
        jobjectArray keys, jobjectArray values, jintArray types,
        jstring selection, jobjectArray selectionArgs) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) {
        LOGE("nativeUpdate: invalid handle %{public}ld", (long)handle);
        return -1;
    }

    return client->update(
        jstringToStdString(env, ohUri),
        buildEntries(env, keys, values, types),
        jstringToStdString(env, selection),
        jstringArrayToVector(env, selectionArgs));
}

JNIEXPORT jint JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeDelete(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri,
        jstring selection, jobjectArray selectionArgs) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) {
        LOGE("nativeDelete: invalid handle %{public}ld", (long)handle);
        return -1;
    }

    return client->deleteRecords(
        jstringToStdString(env, ohUri),
        jstringToStdString(env, selection),
        jstringArrayToVector(env, selectionArgs));
}

JNIEXPORT jstring JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeGetType(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) return nullptr;

    std::string type = client->getType(jstringToStdString(env, ohUri));
    if (type.empty()) return nullptr;
    return env->NewStringUTF(type.c_str());
}

JNIEXPORT jint JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeOpenFile(
        JNIEnv* env, jclass clazz, jlong handle, jstring ohUri, jstring mode) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) {
        LOGE("nativeOpenFile: invalid handle %{public}ld", (long)handle);
        return -1;
    }

    return client->openFile(
        jstringToStdString(env, ohUri),
        jstringToStdString(env, mode));
}

JNIEXPORT jobject JNICALL
Java_adapter_contentprovider_ContentProviderBridge_nativeCall(
        JNIEnv* env, jclass clazz, jlong handle, jstring authority,
        jstring method, jstring arg, jobject extras) {
    // call() is not directly supported by DataShareHelper in Stage model.
    // Return null for now.
    LOGW("nativeCall: not supported in Stage model DataShare");
    return nullptr;
}

}  // extern "C"

namespace {
jlong ds_registerObserver(JNIEnv* env, jclass, jlong handle, jstring uri, jstring tag) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) return 0;
    return static_cast<jlong>(client->registerObserver(
        jstringToStdString(env, uri), jstringToStdString(env, tag)));
}

void ds_unregisterObserver(JNIEnv* env, jclass, jlong handle, jstring uri, jlong observer) {
    auto client = OHDataShareClientManager::getInstance().getClient(handle);
    if (!client) return;
    client->unregisterObserver(jstringToStdString(env, uri), static_cast<long>(observer));
}

// The writer's announcement (SettingsProvider's incrementGeneration seen from
// every other process): plain, non-sticky, no subscriber restriction.
void ds_publishSettingChanged(JNIEnv* env, jclass, jstring name) {
    const std::string key = jstringToStdString(env, name);
    if (key.empty()) return;
    int rc = OHCommonEventClient::getInstance().publish(kSettingChangedEvent, "", "", 0, key,
                                                        false, false, {});
    if (rc != 0) LOGW("publish %{public}s(%{public}s) rc=%{public}d", kSettingChangedEvent, key.c_str(), rc);
}
}  // namespace

// ==================== Explicit registration (project convention) ====================
// Direction 2 (2026-08-07): the Java_* long-name exports above are kept as the
// implementations, but resolution goes through RegisterNatives — the same
// startReg model every other adapter class uses (adapter_bridge.cpp header
// note: "All Java_* dlsym long-name exports retired").  Called from
// JNI_OnLoad under the OH_BRIDGE_MOD_DATASHARE gate.
namespace oh_adapter { int register_ContentProviderParamWatch(JNIEnv* env, jclass cls); }

int register_ContentProviderBridge(JNIEnv* env) {
    jclass cls = env->FindClass("adapter/contentprovider/ContentProviderBridge");
    if (env->ExceptionCheck()) env->ExceptionClear();
    if (cls == nullptr) {
        LOGE("register_ContentProviderBridge: FindClass failed");
        return JNI_ERR;
    }
    static const JNINativeMethod kMethods[] = {
        { const_cast<char*>("nativeConnect"),
          const_cast<char*>("(Ljava/lang/String;)J"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeConnect) },
        { const_cast<char*>("nativeConnectExt"),
          const_cast<char*>("(Ljava/lang/String;Ljava/lang/String;J)J"),
          reinterpret_cast<void*>(ds_connectExt) },
        { const_cast<char*>("nativeDisconnect"),
          const_cast<char*>("(J)V"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeDisconnect) },
        { const_cast<char*>("nativeQuery"),
          const_cast<char*>("(JLjava/lang/String;[Ljava/lang/String;Ljava/lang/String;"
                            "[Ljava/lang/String;Ljava/lang/String;)Landroid/database/Cursor;"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeQuery) },
        { const_cast<char*>("nativeQuerySetting"),
          const_cast<char*>("(JLjava/lang/String;Ljava/lang/String;)[Ljava/lang/String;"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeQuerySetting) },
        { const_cast<char*>("nativeInsert"),
          const_cast<char*>("(JLjava/lang/String;[Ljava/lang/String;[Ljava/lang/String;[I)I"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeInsert) },
        { const_cast<char*>("nativeUpdate"),
          const_cast<char*>("(JLjava/lang/String;[Ljava/lang/String;[Ljava/lang/String;[I"
                            "Ljava/lang/String;[Ljava/lang/String;)I"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeUpdate) },
        { const_cast<char*>("nativeDelete"),
          const_cast<char*>("(JLjava/lang/String;Ljava/lang/String;[Ljava/lang/String;)I"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeDelete) },
        { const_cast<char*>("nativeGetType"),
          const_cast<char*>("(JLjava/lang/String;)Ljava/lang/String;"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeGetType) },
        { const_cast<char*>("nativeOpenFile"),
          const_cast<char*>("(JLjava/lang/String;Ljava/lang/String;)I"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeOpenFile) },
        { const_cast<char*>("nativeCall"),
          const_cast<char*>("(JLjava/lang/String;Ljava/lang/String;Ljava/lang/String;"
                            "Landroid/os/Bundle;)Landroid/os/Bundle;"),
          reinterpret_cast<void*>(
              Java_adapter_contentprovider_ContentProviderBridge_nativeCall) },
        { const_cast<char*>("nativeRegisterObserver"),
          const_cast<char*>("(JLjava/lang/String;Ljava/lang/String;)J"),
          reinterpret_cast<void*>(ds_registerObserver) },
        { const_cast<char*>("nativeUnregisterObserver"),
          const_cast<char*>("(JLjava/lang/String;J)V"),
          reinterpret_cast<void*>(ds_unregisterObserver) },
        { const_cast<char*>("nativePublishSettingChanged"),
          const_cast<char*>("(Ljava/lang/String;)V"),
          reinterpret_cast<void*>(ds_publishSettingChanged) },
    };
    jint rc = env->RegisterNatives(cls, kMethods,
                                   sizeof(kMethods) / sizeof(kMethods[0]));
    if (rc == JNI_OK) {
        // The observer upcall target; a BCP class, but bound here so no binder
        // thread ever has to FindClass it.
        jmethodID m = env->GetStaticMethodID(cls, "onOhKeyChanged", "(Ljava/lang/String;)V");
        if (m == nullptr) {
            if (env->ExceptionCheck()) env->ExceptionClear();
            LOGW("register_ContentProviderBridge: onOhKeyChanged not found -- settings "
                 "observers will not be delivered");
        } else {
            g_bridgeClass = static_cast<jclass>(env->NewGlobalRef(cls));
            g_onOhKeyChanged = m;
        }
        // OH-parameter change source for parameter-backed keys
        // (oh_param_watcher.cpp); its failure only loses those notifications.
        register_ContentProviderParamWatch(env, cls);
    }
    env->DeleteLocalRef(cls);
    if (rc != JNI_OK) {
        if (env->ExceptionCheck()) { env->ExceptionDescribe(); env->ExceptionClear(); }
        LOGE("register_ContentProviderBridge: RegisterNatives failed rc=%{public}d", rc);
        return rc;
    }
    LOGI("register_ContentProviderBridge: OK 13 methods");
    return JNI_OK;
}
