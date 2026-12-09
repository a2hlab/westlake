/*
 * oh_datashare_client.h
 *
 * OpenHarmony DataShareHelper IPC client (Stage model).
 *
 * Provides CRUD, file, and observer operations against OH DataShareExtensionAbility.
 * Each instance holds a connection to one DataShareHelper (one URI/bundleName).
 *
 * Used by ContentProviderBridge (Java) via JNI to bridge Android ContentProvider
 * operations to OH DataShare.
 *
 * Reference paths:
 *   OH: distributeddatamgr/data_share/interfaces/inner_api/common/include/datashare_helper.h
 *   OH: distributeddatamgr/data_share/interfaces/inner_api/common/include/datashare_predicates.h
 *   OH: distributeddatamgr/data_share/interfaces/inner_api/common/include/datashare_values_bucket.h
 *   OH: distributeddatamgr/data_share/interfaces/inner_api/common/include/datashare_result_set.h
 */
#ifndef OH_DATASHARE_CLIENT_H
#define OH_DATASHARE_CLIENT_H
#include <map>
#include "data_ability_observer_interface.h"   // IDataAbilityObserver (observer handles)

#include <jni.h>
#include <string>
#include <vector>
#include <memory>
#include <mutex>

// OH DataShare types (provided by OH SDK at build time)
namespace OHOS {
    class IRemoteObject;
    namespace DataShare {
        class DataShareHelper;
        class DataSharePredicates;
        class DataShareValuesBucket;
        class DataShareResultSet;
    }
}

namespace oh_adapter {

/**
 * Settings change relay target: called by the change hub
 * (package_cache_invalidator.cpp) when adapter.event.SETTING_CHANGED arrives,
 * and by a per-key OH observer when the platform allowed one.  Delivers
 * ContentProviderBridge.onOhKeyChanged(name) on the calling (IPC) thread.
 */
void DataShareNotifySettingChanged(const std::string& name);

/**
 * Value type codes, matching Java-side ContentProviderBridge type codes.
 */
enum ContentValueType {
    TYPE_NULL   = 0,
    TYPE_STRING = 1,
    TYPE_INT    = 2,
    TYPE_LONG   = 3,
    TYPE_FLOAT  = 4,
    TYPE_DOUBLE = 5,
    TYPE_BLOB   = 6,
};

/**
 * Represents one ContentValues entry for JNI transfer.
 */
struct ContentValueEntry {
    std::string key;
    std::string value;  // string representation
    int type;           // ContentValueType
};

/**
 * OH DataShareHelper wrapper for a single DataShare provider.
 */
class OHDataShareClient {
public:
    /**
     * Create and connect to OH DataShareHelper for the given bundleName.
     * @param bundleName OH application bundleName (used in datashare:// URI)
     * @return client instance (connected), or nullptr on failure
     */
    static std::shared_ptr<OHDataShareClient> create(const std::string& bundleName);

    /**
     * Create and connect in extension mode: DataShareHelper::Creator(token, extUri)
     * connects to the provider's DataShareExtAbility through AMS instead of the
     * datamgr silent-access proxy.  Needed for providers that publish no
     * proxyData for the addressed URIs (medialibrary, mediastore_bridge_design 6.2).
     * @param extUri       e.g. "datashare:///media"
     * @param ohTokenAddr  raw OH ability token (IRemoteObject*) of a live ability
     *                     of this process; held for the connection's lifetime
     */
    static std::shared_ptr<OHDataShareClient> createExt(const std::string& bundleName,
                                                        const std::string& extUri,
                                                        long ohTokenAddr);

    ~OHDataShareClient();

    /**
     * Query data from OH DataShareExtensionAbility.
     * @param uri        datashare:// URI
     * @param columns    Column names to return (empty = all)
     * @param selection  SQL-style WHERE clause (e.g., "age > ?")
     * @param selArgs    Arguments for ? placeholders in selection
     * @param sortOrder  SQL-style ORDER BY clause
     * @param env        JNI environment (for building MatrixCursor)
     * @return Java MatrixCursor object (local ref), or nullptr on error
     */
    jobject query(const std::string& uri,
                  const std::vector<std::string>& columns,
                  const std::string& selection,
                  const std::vector<std::string>& selArgs,
                  const std::string& sortOrder,
                  JNIEnv* env);

    /**
     * Read one VALUE of a settingsdata KEYWORD/VALUE table, keeping a failed read
     * apart from a missing row (uimode, ContentProviderBridge.readOhUserSetting).
     * Returns SETTING_PRESENT (value set), SETTING_PRESENT_NULL (the first row's
     * VALUE is a stored NULL; value untouched), SETTING_ABSENT, or SETTING_FAILED
     * (detail says why): an OH business error, no ResultSet, an unreadable row
     * count, or a row that cannot be read.  query() above cannot tell these apart
     * (resultSetToCursor stops at the first GoToNextRow error).  On SETTING_PRESENT
     * and SETTING_PRESENT_NULL detail describes the result (row count, column
     * names, each row's VALUE type); the value is always the first row's.
     */
    static constexpr int SETTING_PRESENT = 0;
    static constexpr int SETTING_ABSENT = 1;
    static constexpr int SETTING_FAILED = 2;
    static constexpr int SETTING_PRESENT_NULL = 3;
    int querySetting(const std::string& uri, const std::string& key,
                     std::string& value, std::string& detail);

    /**
     * Insert a record.
     * @param uri     datashare:// URI
     * @param entries Key-value-type entries
     * @return row index (>= 0 on success, -1 on error)
     */
    int insert(const std::string& uri,
               const std::vector<ContentValueEntry>& entries);

    /**
     * Update records matching selection.
     * @return number of rows updated, or -1 on error
     */
    int update(const std::string& uri,
               const std::vector<ContentValueEntry>& entries,
               const std::string& selection,
               const std::vector<std::string>& selArgs);

    /**
     * Delete records matching selection.
     * @return number of rows deleted, or -1 on error
     */
    int deleteRecords(const std::string& uri,
                      const std::string& selection,
                      const std::vector<std::string>& selArgs);

    /**
     * Get MIME type for URI.
     */
    std::string getType(const std::string& uri);

    /**
     * Open file and return file descriptor.
     * @return fd >= 0 on success, -1 on error
     */
    int openFile(const std::string& uri, const std::string& mode);

    /**
     * Register an OH DataAbilityObserver on uri.  On every change the
     * observer reports `tag` to ContentProviderBridge.onOhKeyChanged (the
     * Settings generation contract, content_provider_datashare_design_v2
     * ch.10).  Returns an observer handle, 0 on failure.
     */
    long registerObserver(const std::string& uri, const std::string& tag);

    void unregisterObserver(const std::string& uri, long observer);

    bool isConnected() const { return connected_; }
    const std::string& getBundleName() const { return bundleName_; }

private:
    OHDataShareClient(const std::string& bundleName);
    bool connect();
    void disconnect();

    /**
     * Build OH DataSharePredicates from SQL selection string.
     */
    std::shared_ptr<OHOS::DataShare::DataSharePredicates> buildPredicates(
        const std::string& selection,
        const std::vector<std::string>& selArgs);

    /**
     * Build OH DataShareValuesBucket from ContentValueEntry list.
     */
    std::shared_ptr<OHOS::DataShare::DataShareValuesBucket> buildValuesBucket(
        const std::vector<ContentValueEntry>& entries);

    /**
     * Convert OH DataShareResultSet to Java MatrixCursor.
     */
    jobject resultSetToCursor(
        const std::shared_ptr<OHOS::DataShare::DataShareResultSet>& resultSet,
        JNIEnv* env);

    std::string bundleName_;
    std::string extUri_;                        // non-empty: extension mode
    OHOS::sptr<OHOS::IRemoteObject> token_;     // extension mode caller token
    bool connected_ = false;
    std::shared_ptr<OHOS::DataShare::DataShareHelper> helper_;
    std::mutex mutex_;
    // observer handle -> stub, kept alive until unregistered / client destroyed
    std::map<long, OHOS::sptr<OHOS::AAFwk::IDataAbilityObserver>> observers_;
};

/**
 * Global manager for OHDataShareClient instances.
 * Maps handle (intptr_t) to client instance.
 */
class OHDataShareClientManager {
public:
    static OHDataShareClientManager& getInstance();

    /**
     * Create a new client and return its handle.
     * @return handle (cast from pointer), 0 on failure
     */
    long createClient(const std::string& bundleName);

    /** Extension-mode client (see OHDataShareClient::createExt); 0 on failure. */
    long createExtClient(const std::string& bundleName, const std::string& extUri,
                         long ohTokenAddr);

    /**
     * Get client by handle.
     */
    std::shared_ptr<OHDataShareClient> getClient(long handle);

    /**
     * Destroy client and release its handle.
     */
    void destroyClient(long handle);

private:
    OHDataShareClientManager() = default;
    std::mutex mutex_;
    std::map<long, std::shared_ptr<OHDataShareClient>> clients_;
};

}  // namespace oh_adapter

#endif  // OH_DATASHARE_CLIENT_H
