/*
 * oh_vsync_connection.cpp
 *
 * RenderService vsync connection for the adapter frame clocks (see the header).
 * Moved out of display_event_receiver_bridge.cpp unchanged, so the Java frame
 * clock and the NDK one (oh_ndk_vsync_source.cpp) open their connections the
 * same way.
 */

#include "oh_vsync_connection.h"

#include <mutex>

#include <iremote_stub.h>
#include "vsync_iconnection_token.h"

#include "hilog/log.h"

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_TAG "OH_VsyncConnection"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

// Provided by liboh_kit_rs.so (patch 0021): raw CREATE_VSYNC_CONNECTION wire
// call on the stashed service-connection remote.  Returns an IRemoteObject*
// with one strong ref handed to us, or nullptr (loudly) on any failure.
extern "C" void* oh_rs_create_vsync_connection(const char* name,
                                               void* tokenRemote,
                                               uint64_t id,
                                               uint64_t windowNodeId);

namespace oh_adapter {
namespace {

// The RS token argument is MANDATORY: the service-connection proxy rejects a
// null token before touching the wire
// (rs_client_to_service_connection_proxy.cpp:73-77 -> ERR_INVALID_VALUE), and
// the device confirmed it — "RS returned no IVSyncConnection" on the first
// attempt, which passed nullptr.  VSyncIConnectionToken declares NO methods
// (vsync_iconnection_token.h:24-30): it is purely an identity / death-notice
// handle RS keeps on the client.  A local IRemoteStub of that interface is
// exactly what the real client passes.
class AdapterVSyncToken : public OHOS::IRemoteStub<OHOS::Rosen::VSyncIConnectionToken> {
public:
    AdapterVSyncToken() = default;
    ~AdapterVSyncToken() noexcept override = default;
};

// Kept alive for the lifetime of the process: if the token died, RS would drop
// every vsync connection opened with it.
OHOS::sptr<AdapterVSyncToken> g_vsyncToken;
std::mutex g_vsyncTokenMutex;

}  // namespace

OHOS::sptr<OHOS::Rosen::IVSyncConnection> OhCreateVsyncConnection(const char* name)
{
    OHOS::sptr<AdapterVSyncToken> token;
    {
        std::lock_guard<std::mutex> lk(g_vsyncTokenMutex);
        if (g_vsyncToken == nullptr) {
            g_vsyncToken = new AdapterVSyncToken();
        }
        token = g_vsyncToken;
    }
    void* connRaw = oh_rs_create_vsync_connection(
        name, static_cast<void*>(token->AsObject().GetRefPtr()),
        /*id=*/0, /*windowNodeId=*/0);
    if (connRaw == nullptr) {
        LOGE("%{public}s: RS returned no IVSyncConnection", name);
        return nullptr;
    }
    auto* connObj = static_cast<OHOS::IRemoteObject*>(connRaw);
    OHOS::sptr<OHOS::IRemoteObject> connRemote(connObj);
    connObj->DecStrongRef(nullptr);  // sptr took its own ref
    OHOS::sptr<OHOS::Rosen::IVSyncConnection> conn =
        OHOS::iface_cast<OHOS::Rosen::IVSyncConnection>(connRemote);
    if (conn == nullptr) {
        LOGE("%{public}s: iface_cast<IVSyncConnection> failed "
             "(is VSyncConnectionProxy's delegator linked?)", name);
    }
    return conn;
}

}  // namespace oh_adapter
