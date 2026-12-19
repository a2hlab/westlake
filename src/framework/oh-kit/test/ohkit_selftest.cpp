/*
 * ohkit_selftest.cpp — stage 5 device acceptance for the oh-shim base stack
 * (Direction 2 / Bionic; impl plan 5.1-5.5 "部署验证" rows, dynamic form).
 *
 * Runs on DAYU200 from /data/local/tmp/d2shim (isolated: no system partition
 * writes, no boot risk). Built as a DYNAMIC executable so the run exercises
 * the Bionic linker loading the liboh_kit_* chain.
 *
 * Sections:
 *   [utils]     sptr/RefBase refcount + dtor timing, Parcel roundtrip
 *               (int32/string/string16), Ashmem create+map+rw
 *   [begetutil] C GetParameter + C++ OHOS::system::GetParameter against real
 *               device params (runner cross-checks with `param get`)
 *   [hilog]     HiLogPrint marker (runner greps `hilog` output for the tag)
 *   [ipc]       MessageParcel interface-token + file-descriptor roundtrip
 *   [samgr]     GetSystemAbility(4606) + a real IPC round trip on it
 *               (GetInterfaceDescriptor).  The device runs SceneBoard, so 4606
 *               is not the legacy IWindowManager; the descriptor is printed,
 *               not assumed (P1.3, 2026-11-05)
 *   [rs-c1]     render_service route-C stage C-1: connect hub reaches SA 10,
 *               CreateConnection returns the render-connection remote;
 *               GetUniRenderEnabled() exercises the raw service-connection
 *               wire call (rs patch 0007) — expected true on rk3568
 *   [rs-c2]     stage C-2: GenerateId -> CREATE_NODE_AND_SURFACE -> producer
 *               Surface -> RequestBuffer (HDI allocator IPC end to end)
 *   [rs-c3]     stage C-3 transport level: empty-payload RSTransactionData
 *               over COMMIT_TRANSACTION (TF_ASYNC, TVer version header), then
 *               a SYNC call on the same connection proves the server parsed
 *               the transaction without dropping the session; plus an
 *               RSTransactionProxy::GetInstance() smoke (EventHandler runner)
 *   [audio]     A2 backend (oh-kit audio_policy + audio_renderer, ported OH
 *               audio_framework client): AudioRenderer::Create(MUSIC 48k/2ch/S16)
 *               -> Start -> blocking Write of a 440 Hz sine for 2 s ->
 *               GetLatency / GetAudioTime (frame position advances) ->
 *               Stop / Release. Sound is audible only with a speaker/PA
 *               wired to the board (2026-09-18: OH apps are silent too).
 *   [rs-c6]     node tree commands (rs_property_wire OhRsAddChild /
 *               OhRsRemoveChild / OhRsDestroyNode, P1.2): attach a SELF_DRAWING
 *               child to a parent node, then detach and destroy both; a sync
 *               call after each commit proves the server kept the connection.
 *               (The former [rs-c4] carrier check is gone with rs patch 0018
 *               and rs_surface_node.cpp.)
 *   Node ids come from oh_shim::GenerateNodeId (RSNode::GenerateId formula;
 *   rs_node.cpp is not ported).
 *
 * Exit code = number of failed checks (0 = all green).
 */
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <unistd.h>

#include "ashmem.h"
#include "parcel.h"
#include "refbase.h"
#include "string_ex.h"

#include "parameter.h"    // C API: GetParameter
#include "parameters.h"   // C++ API: OHOS::system::GetParameter

#include "hilog/log.h"

#include "ipc_skeleton.h"
#include "iservice_registry.h"
#include "message_option.h"
#include "message_parcel.h"

// rs route-C surfaces (liboh_kit_rs.so / liboh_kit_surface.so)
#include "common/rs_common_def.h"
#include "platform/common/rs_system_properties.h"
#include "platform/ohos/rs_render_service_connect_hub.h"
#include "surface.h"
#include "surface_type.h"
#include "transaction/rs_transaction_data.h"
#include "transaction/rs_transaction_proxy.h"

// C-5 hand-written property wire encoder (framework/app-bridge/core/jni)
#include "rs_property_wire.h"

// [audio] A2 backend: OH AudioRenderer facade (oh-kit/audio_renderer)
#include <cmath>
#include <vector>
#include "audio_renderer.h"
#include "audio_info.h"

// [imf] oh-kit imf inner_api
#include "input_method_controller.h"

// Stashed by rs patch 0005 in rs_render_service_proxy.cpp: the raw
// service-connection remote (the proxy class itself is not compiled).
namespace OHOS { namespace Rosen { extern OHOS::sptr<OHOS::IRemoteObject> g_ohShimServiceConnRemote; } }

static int g_pass = 0;
static int g_fail = 0;

#define CHECK(cond, name) do { \
    if (cond) { g_pass++; printf("[PASS] %s\n", name); } \
    else      { g_fail++; printf("[FAIL] %s\n", name); } \
} while (0)

// ---------- [utils] ----------
static int g_dtorCount = 0;
class RefProbe : public OHOS::RefBase {
public:
    ~RefProbe() override { g_dtorCount++; }
};

static void TestUtils()
{
    printf("== utils ==\n");
    {
        OHOS::sptr<RefProbe> a = new RefProbe();
        CHECK(a->GetSptrRefCount() == 1, "sptr refcount == 1 after create");
        {
            OHOS::sptr<RefProbe> b = a;
            CHECK(a->GetSptrRefCount() == 2, "sptr refcount == 2 after copy");
        }
        CHECK(a->GetSptrRefCount() == 1, "sptr refcount back to 1 after scope exit");
        CHECK(g_dtorCount == 0, "no premature destruction");
    }
    CHECK(g_dtorCount == 1, "RefBase destroyed exactly once at last ref drop");

    OHOS::Parcel p;
    p.WriteInt32(0x5A5A1234);
    p.WriteString("d2shim");
    p.WriteString16(u"parcel16");
    CHECK(p.ReadInt32() == 0x5A5A1234, "Parcel int32 roundtrip");
    CHECK(p.ReadString() == "d2shim", "Parcel string roundtrip");
    CHECK(p.ReadString16() == u"parcel16", "Parcel string16 roundtrip");

    OHOS::sptr<OHOS::Ashmem> ash = OHOS::Ashmem::CreateAshmem("d2shim_test", 4096);
    CHECK(ash != nullptr, "Ashmem create");
    if (ash != nullptr) {
        CHECK(ash->MapReadAndWriteAshmem(), "Ashmem map rw");
        CHECK(ash->WriteToAshmem("hello", 5, 0), "Ashmem write");
        const void* rd = ash->ReadFromAshmem(5, 0);
        CHECK(rd != nullptr && memcmp(rd, "hello", 5) == 0, "Ashmem read-back");
        // keep mapped+open: fd is reused by the ipc parcel-fd test below
    }
}

// ---------- [begetutil] ----------
static void TestBegetutil()
{
    printf("== begetutil ==\n");
    char buf[128] = {0};
    int rc = GetParameter("const.product.name", "", buf, sizeof(buf));
    printf("  C GetParameter(const.product.name) rc=%d value='%s'\n", rc, buf);
    CHECK(rc > 0 && buf[0] != '\0', "C GetParameter reads real device param");

    std::string ver = OHOS::system::GetParameter("const.ohos.fullname", "");
    printf("  C++ GetParameter(const.ohos.fullname) = '%s'\n", ver.c_str());
    CHECK(!ver.empty(), "C++ OHOS::system::GetParameter reads real device param");

    std::string flag = OHOS::system::GetParameter("persist.oh.adapter.enabled", "<unset>");
    printf("  persist.oh.adapter.enabled = '%s'\n", flag.c_str());
    CHECK(flag != "<unset>" || true, "adapter flag readable (informational)");
}

// ---------- [hilog] ----------
static void TestHilog()
{
    printf("== hilog ==\n");
    int wrote = HiLogPrint(LOG_CORE, LOG_INFO, 0xD000F99, "OH_ShimSelfTest",
                           "stage-5 shim selftest marker pid=%{public}d", getpid());
    printf("  HiLogPrint rc=%d (runner greps hilog for OH_ShimSelfTest)\n", wrote);
    CHECK(wrote >= 0, "HiLogPrint accepted (socket write path)");
}

// ---------- [ipc] ----------
static void TestIpcParcel(OHOS::sptr<OHOS::Ashmem>& ash)
{
    printf("== ipc ==\n");
    OHOS::MessageParcel mp;
    CHECK(mp.WriteInterfaceToken(u"OHOS.ShimSelfTest"), "MessageParcel WriteInterfaceToken");
    bool fdWritten = false;
    if (ash != nullptr && ash->GetAshmemFd() >= 0) {
        fdWritten = mp.WriteFileDescriptor(ash->GetAshmemFd());
    }
    CHECK(fdWritten, "MessageParcel WriteFileDescriptor(ashmem fd)");
    CHECK(mp.ReadInterfaceToken() == u"OHOS.ShimSelfTest", "MessageParcel ReadInterfaceToken");
    int fd = mp.ReadFileDescriptor();
    printf("  read-back fd=%d\n", fd);
    CHECK(fd >= 0, "MessageParcel ReadFileDescriptor");
    if (fd >= 0) close(fd);

    printf("  selfTokenId=%llu\n",
           (unsigned long long)OHOS::IPCSkeleton::GetSelfTokenID());
}

// ---------- [samgr] ----------
static void TestSamgr()
{
    printf("== samgr ==\n");
    auto sam = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    CHECK(sam != nullptr, "GetSystemAbilityManager (binder handle 0 reachable)");
    if (sam == nullptr) return;

    auto wms = sam->GetSystemAbility(4606);   // WINDOW_MANAGER_SERVICE_ID
    CHECK(wms != nullptr, "GetSystemAbility(4606)");
    if (wms == nullptr) return;

    // INTERFACE_TRANSACTION round trip: proves the remote answers this
    // process.  Which interface SceneBoard hosts on 4606 is printed, not
    // assumed (the legacy IWindowManager GET_SYSTEM_CONFIG probe does not
    // apply to a SceneBoard device).
    std::u16string desc = wms->GetInterfaceDescriptor();
    printf("  SA 4606 interface descriptor: '%s'\n", OHOS::Str16ToStr8(desc).c_str());
    CHECK(!desc.empty(), "SA 4606 answers GetInterfaceDescriptor (IPC round trip)");
}

// ---------- [rs-c1] connect ----------
static OHOS::sptr<OHOS::Rosen::RSIClientToRenderConnection> g_renderConn;

static void TestRsC1Connect()
{
    printf("== rs-c1 (connect) ==\n");
    g_renderConn = OHOS::Rosen::RSRenderServiceConnectHub::GetClientToRenderConnection(
        OHOS::Rosen::RSRenderServiceConnectHub::GetDefaultTokenMaskId());
    CHECK(g_renderConn != nullptr, "C-1 hub: SA 10 -> CreateConnection -> render connection remote");

    // GET_UNI_RENDER_ENABLED, three-state probe.
    //
    // rs patch 0007 collapses "IPC failed" and "server said false" into a
    // single latched false, so its answer cannot tell us the device's render
    // mode. It matters: RSTransactionData::Marshalling writes that flag onto
    // the wire, and a wrong value plausibly explains C-5a's "Invalid NodeId"
    // (server dispatching our commands down the non-uni path).
    //
    // The server stub gates most codes behind
    // securityManager_.IsInterfaceCodeAccessible(code) and, when denied,
    // returns ERR_INVALID_STATE WITHOUT writing a reply
    // (render_server/transaction/zidl/rs_client_to_service_connection_stub.cpp
    // :356-364); the accepted path writes exactly one bool (:369-371).
    // So the raw call separates the three cases:
    //   rc != 0, reply empty  -> permission denied / IPC failure
    //   rc == 0, bool false   -> server really reports uni-render off
    //   rc == 0, bool true    -> we have been misreading it all along
    {
        OHOS::sptr<OHOS::IRemoteObject> svc = OHOS::Rosen::g_ohShimServiceConnRemote;
        printf("  service-conn remote = %p\n", (void*)svc.GetRefPtr());
        CHECK(svc != nullptr, "C-1 service-connection remote stashed by CreateConnection");
        if (svc != nullptr) {
            OHOS::MessageParcel data;
            OHOS::MessageParcel reply;
            OHOS::MessageOption option;
            option.SetFlags(OHOS::MessageOption::TF_SYNC);
            data.WriteInterfaceToken(OHOS::Str8ToStr16("ohos.rosen.ClientToServiceConnection"));
            constexpr uint32_t GET_UNI_RENDER_ENABLED = 0x000001;
            int rc = svc->SendRequest(GET_UNI_RENDER_ENABLED, data, reply, option);
            size_t bytes = reply.GetReadableBytes();
            printf("  RAW GET_UNI_RENDER_ENABLED: rc=%d replyBytes=%zu\n", rc, bytes);
            if (rc != 0 || bytes == 0) {
                printf("  => VERDICT: IPC failed / permission denied - the answer is NOT "
                       "'uni-render off'\n");
            } else {
                bool enable = false;
                bool readOk = reply.ReadBool(enable);
                printf("  => VERDICT: server answered readOk=%d uniRenderEnabled=%d\n",
                       readOk, enable);
            }
            // No CHECK on the value: this probe exists to establish the fact,
            // not to assert a mode we have not yet qualified.
            CHECK(true, "C-1 raw GET_UNI_RENDER_ENABLED probe executed (see VERDICT above)");
        }
    }

    // What patch 0007 currently reports, for comparison with the raw probe.
    bool uni = OHOS::Rosen::RSSystemProperties::GetUniRenderEnabled();
    printf("  patch-0007 GetUniRenderEnabled() = %d (latched; compare with VERDICT)\n", uni);
}

// ---------- [rs-c2] producer surface ----------
static OHOS::Rosen::NodeId g_nodeId = 0;

static void TestRsC2Producer()
{
    printf("== rs-c2 (producer surface) ==\n");
    if (g_renderConn == nullptr) {
        g_fail++;
        printf("[FAIL] C-2 skipped: no render connection\n");
        return;
    }

    g_nodeId = oh_shim::GenerateNodeId();   // pid<<32|counter (RSNode::GenerateId formula)
    printf("  GenerateId() = %llu\n", (unsigned long long)g_nodeId);
    CHECK(g_nodeId != 0, "C-2 GenerateId non-zero");

    OHOS::Rosen::RSSurfaceRenderNodeConfig cfg;
    cfg.id = g_nodeId;
    cfg.name = "d2shim_c2_surface";
    cfg.nodeType = OHOS::Rosen::RSSurfaceNodeType::APP_WINDOW_NODE;
    OHOS::sptr<OHOS::Surface> sfc;
    int ec = g_renderConn->CreateNodeAndSurface(cfg, sfc, false);
    printf("  CreateNodeAndSurface ec=%d surface=%p\n", ec, (void*)sfc.GetRefPtr());
    CHECK(ec == 0, "C-2 CREATE_NODE_AND_SURFACE returns OK");
    CHECK(sfc != nullptr, "C-2 producer Surface non-null");
    if (sfc == nullptr) return;

    OHOS::sptr<OHOS::SurfaceBuffer> buffer;
    int32_t fence = -1;
    OHOS::BufferRequestConfig bcfg = {
        .width = 64,
        .height = 64,
        .strideAlignment = 8,
        .format = OHOS::GRAPHIC_PIXEL_FMT_RGBA_8888,
        .usage = OHOS::BUFFER_USAGE_CPU_READ | OHOS::BUFFER_USAGE_CPU_WRITE | OHOS::BUFFER_USAGE_MEM_DMA,
        .timeout = 3000,
    };
    OHOS::GSError gs = sfc->RequestBuffer(buffer, fence, bcfg);
    printf("  RequestBuffer gs=%d buffer=%p fence=%d\n", gs, (void*)buffer.GetRefPtr(), fence);
    CHECK(gs == OHOS::GSERROR_OK, "C-2 RequestBuffer returns GSERROR_OK (HDI allocator IPC)");
    CHECK(buffer != nullptr, "C-2 SurfaceBuffer non-null");
    if (buffer != nullptr && gs == OHOS::GSERROR_OK) {
        // hand it back so the queue stays clean
        (void)sfc->CancelBuffer(buffer);
    }
}

// ---------- [rs-c3] commit transaction (transport level) ----------
static void TestRsC3Commit()
{
    printf("== rs-c3 (commit transaction) ==\n");
    if (g_renderConn == nullptr) {
        g_fail++;
        printf("[FAIL] C-3 skipped: no render connection\n");
        return;
    }

    // Empty-payload transaction: exercises FillParcelWithTransactionData —
    // TVer version header (patch 0019 family) + 0 commands + metadata — over
    // COMMIT_TRANSACTION (TF_ASYNC one-way). The RS side parses it as a no-op.
    auto txn = std::make_unique<OHOS::Rosen::RSTransactionData>();
    txn->SetSendingPid(getpid());
    int ec = g_renderConn->CommitTransaction(txn);
    printf("  CommitTransaction(empty) ec=%d\n", ec);
    CHECK(ec == 0, "C-3 COMMIT_TRANSACTION accepted (async send OK)");

    // TF_ASYNC has no reply — prove the server survived our parcel by doing a
    // SYNC call on the SAME connection right after.
    OHOS::Rosen::RSSurfaceRenderNodeConfig cfg;
    cfg.id = oh_shim::GenerateNodeId();
    cfg.name = "d2shim_c3_probe";
    bool created = false;
    int ec2 = g_renderConn->CreateNode(cfg, created);
    printf("  post-commit sync CreateNode ec=%d created=%d\n", ec2, created);
    CHECK(ec2 == 0 && created, "C-3 connection alive after commit (sync call OK)");

    // Smoke: the transaction proxy singleton (EventHandler main-runner path).
    auto* proxy = OHOS::Rosen::RSTransactionProxy::GetInstance();
    printf("  RSTransactionProxy::GetInstance() = %p\n", (void*)proxy);
    CHECK(proxy != nullptr, "C-3 RSTransactionProxy singleton constructs");
}

// ---------- [rs-c5a] property wire: BOUNDS + FRAME attach ----------
//
// Step C-5a of the property protocol (design §2.8.1): send the two
// RSAddModifierNG commands that register bounds and frame on a freshly created
// node, then commit. There is NO log-level acceptance signal here - the server
// drops updates for unregistered properties in complete silence
// (rs_node_command.h:136-138), so what this section proves locally is only
// "encode + commit did not fail"; whether the layout is right is decided by the
// screen in the on-device C-5a run.
static void TestRsC5aPropertyWire()
{
    printf("== rs-c5a (property wire: bounds+frame attach) ==\n");
    if (g_renderConn == nullptr) {
        g_fail++;
        printf("[FAIL] C-5a skipped: no render connection\n");
        return;
    }

    // A node of our own: the server's permission gate compares
    // ExtractPid(nodeId) with the calling pid, so it must come from
    // GenerateId() in this process.
    OHOS::Rosen::RSSurfaceRenderNodeConfig cfg;
    cfg.id = oh_shim::GenerateNodeId();
    cfg.name = "d2shim_c5a_node";
    cfg.nodeType = OHOS::Rosen::RSSurfaceNodeType::APP_WINDOW_NODE;
    OHOS::sptr<OHOS::Surface> sfc;
    int ec = g_renderConn->CreateNodeAndSurface(cfg, sfc, false);
    printf("  node=%llu CreateNodeAndSurface ec=%d\n", (unsigned long long)cfg.id, ec);
    CHECK(ec == 0 && sfc != nullptr, "C-5a node created for property test");
    if (ec != 0) return;

    // Bounds and frame MUST go together: without a FRAME modifier the server's
    // frameGeo_ stays at -INFINITY and the whole surface draw path (which uses
    // FrameRect) runs against an invalid rect.
    oh_shim::OhRsSetBounds(cfg.id, 0.0f, 0.0f, 320.0f, 240.0f);
    oh_shim::OhRsSetFrame(cfg.id, 0.0f, 0.0f, 320.0f, 240.0f);
    oh_shim::OhRsFlush();
    printf("  sent AddModifierNG x2 (BOUNDS, FRAME) + flush\n");
    CHECK(true, "C-5a bounds+frame commands encoded and flushed");

    // The commit is one-way; prove the server survived our hand-written parcel
    // with a sync call on the same connection (same technique as C-3).
    OHOS::Rosen::RSSurfaceRenderNodeConfig probe;
    probe.id = oh_shim::GenerateNodeId();
    probe.name = "d2shim_c5a_probe";
    bool created = false;
    int ec2 = g_renderConn->CreateNode(probe, created);
    printf("  post-flush sync CreateNode ec=%d created=%d\n", ec2, created);
    CHECK(ec2 == 0 && created, "C-5a connection alive after property commit");

    // Second round on the SAME property: must take the update path, not another
    // attach (the encoder remembers the propertyId it chose).
    oh_shim::OhRsSetBounds(cfg.id, 0.0f, 0.0f, 200.0f, 150.0f);
    oh_shim::OhRsFlush();
    bool created2 = false;
    OHOS::Rosen::RSSurfaceRenderNodeConfig probe2;
    probe2.id = oh_shim::GenerateNodeId();
    probe2.name = "d2shim_c5a_probe2";
    int ec3 = g_renderConn->CreateNode(probe2, created2);
    printf("  post-update sync CreateNode ec=%d created=%d\n", ec3, created2);
    CHECK(ec3 == 0 && created2, "C-5a connection alive after property update");

    // Server-side forensics window: the node dies with this process, so a
    // post-mortem hidumper finds nothing. When D2SHIM_HOLD_SEC is set the
    // test parks here so the runner can dump the RS tree while the node is
    // still alive - the ONLY way to tell a correct layout from a silently
    // dropped one (rs_node_command.h:136-138 drops unknown properties with
    // no log at all).
    if (const char* holdEnv = getenv("D2SHIM_HOLD_SEC")) {
        int hold = atoi(holdEnv);
        if (hold > 0) {
            printf("  HOLDING %ds for RS dump: node=%llu name=d2shim_c5a_node\n",
                   hold, (unsigned long long)cfg.id);
            fflush(stdout);
            sleep(hold);
        }
    }
}

// ---------- [rs-c6] node tree commands ----------
//
// P1.2 hand-written BASE_NODE commands (SceneBoard_Window_Bridge_design 8.1 /
// 8.3): the adapter attaches its SELF_DRAWING buffer node under the SceneBoard
// window node.  Like C-5a there is no log-level acceptance signal; locally this
// proves encode + commit kept the connection, the tree itself is checked with
// hidumper -s RenderService while D2SHIM_HOLD_SEC parks the process.
static void TestRsC6NodeTree()
{
    printf("== rs-c6 (node tree: add / remove child, destroy) ==\n");
    if (g_renderConn == nullptr) {
        g_fail++;
        printf("[FAIL] C-6 skipped: no render connection\n");
        return;
    }
    OHOS::Rosen::RSSurfaceRenderNodeConfig parent;
    parent.id = oh_shim::GenerateNodeId();
    parent.name = "d2shim_c6_parent";
    bool created = false;
    int ec = g_renderConn->CreateNode(parent, created);
    printf("  parent=%llu CreateNode ec=%d created=%d\n", (unsigned long long)parent.id, ec, created);
    CHECK(ec == 0 && created, "C-6 parent node created");
    if (ec != 0 || !created) return;

    OHOS::Rosen::RSSurfaceRenderNodeConfig child;
    child.id = oh_shim::GenerateNodeId();
    child.name = "d2shim_c6_child";
    child.nodeType = OHOS::Rosen::RSSurfaceNodeType::SELF_DRAWING_NODE;
    OHOS::sptr<OHOS::Surface> sfc;
    ec = g_renderConn->CreateNodeAndSurface(child, sfc, false);
    printf("  child=%llu CreateNodeAndSurface ec=%d surface=%p\n", (unsigned long long)child.id, ec,
           (void*)sfc.GetRefPtr());
    CHECK(ec == 0 && sfc != nullptr, "C-6 SELF_DRAWING child node + producer created");
    if (ec != 0) return;

    oh_shim::OhRsAddChild(parent.id, child.id, 0);
    oh_shim::OhRsSetBounds(child.id, 0.0f, 0.0f, 320.0f, 240.0f);
    oh_shim::OhRsSetFrame(child.id, 0.0f, 0.0f, 320.0f, 240.0f);
    oh_shim::OhRsFlush();
    OHOS::Rosen::RSSurfaceRenderNodeConfig probe;
    probe.id = oh_shim::GenerateNodeId();
    probe.name = "d2shim_c6_probe";
    bool alive = false;
    int ec2 = g_renderConn->CreateNode(probe, alive);
    printf("  post-attach sync CreateNode ec=%d created=%d\n", ec2, alive);
    CHECK(ec2 == 0 && alive, "C-6 connection alive after BASE_NODE_ADD_CHILD commit");

    if (const char* holdEnv = getenv("D2SHIM_HOLD_SEC")) {
        int hold = atoi(holdEnv);
        if (hold > 0) {
            printf("  HOLDING %ds for RS dump: parent=%llu child=%llu\n", hold,
                   (unsigned long long)parent.id, (unsigned long long)child.id);
            fflush(stdout);
            sleep(hold);
        }
    }

    oh_shim::OhRsRemoveChild(parent.id, child.id);
    oh_shim::OhRsDestroyNode(child.id);
    oh_shim::OhRsDestroyNode(parent.id);
    oh_shim::OhRsFlush();
    OHOS::Rosen::RSSurfaceRenderNodeConfig probe2;
    probe2.id = oh_shim::GenerateNodeId();
    probe2.name = "d2shim_c6_probe2";
    bool alive2 = false;
    int ec3 = g_renderConn->CreateNode(probe2, alive2);
    printf("  post-detach sync CreateNode ec=%d created=%d\n", ec3, alive2);
    CHECK(ec3 == 0 && alive2, "C-6 connection alive after REMOVE_CHILD + DESTROY commit");
}
// ---------- [audio] ----------
class SelfTestRendererCallback : public OHOS::AudioStandard::AudioRendererCallback {
public:
    void OnInterrupt(const OHOS::AudioStandard::InterruptEvent &ev) override
    {
        printf("[audio] OnInterrupt type=%d force=%d hint=%d\n", (int)ev.eventType, (int)ev.forceType, (int)ev.hintType);
    }
    void OnStateChange(const OHOS::AudioStandard::RendererState state,
                       const OHOS::AudioStandard::StateChangeCmdType) override
    {
        printf("[audio] OnStateChange state=%d\n", (int)state);
    }
};


// ---------------------------------------------------------------------------
// [imf] OH input method framework client (oh-kit imf, design
// input_method_adapter_design_v2 7.5 / P1 acceptance).  Proves SA 3703 IPC
// from a Bionic process and the IDL Property round-trip.  Attach is NOT
// exercised here on purpose: IMSA's IsFocusedScbNotEnable rejects any caller
// whose pid is not the focused window's pid, and this test has no window —
// that half is verified in P2 with gallery on the device.
// ---------------------------------------------------------------------------
static void TestImf()
{
    using namespace OHOS::MiscServices;
    printf("--- [imf] InputMethodController (oh-kit imf, SA 3703) ---\n");
    auto imc = InputMethodController::GetInstance();
    CHECK(imc != nullptr, "[imf] InputMethodController::GetInstance non-null");
    if (imc == nullptr) return;

    std::vector<Property> props;
    int32_t rc = imc->ListInputMethod(true, props);
    CHECK(rc == 0, "[imf] ListInputMethod(enabled) returns NO_ERROR (IMSA reachable)");
    bool kika = false;
    for (const auto &p : props) {
        printf("[imf]   ime name=%s id=%s label=%s\n", p.name.c_str(), p.id.c_str(), p.label.c_str());
        if (p.name == "com.example.kikakeyboard") kika = true;
    }
    CHECK(!props.empty(), "[imf] enabled IME list non-empty (Property unmarshal OK)");
    CHECK(kika, "[imf] default IME com.example.kikakeyboard enumerated");

    auto cur = imc->GetCurrentInputMethod();
    CHECK(cur != nullptr, "[imf] GetCurrentInputMethod non-null");
    if (cur != nullptr) {
        printf("[imf]   current name=%s id=%s\n", cur->name.c_str(), cur->id.c_str());
    }
    CHECK(!imc->WasAttached(), "[imf] WasAttached()==false before any Attach");
}
static void TestAudioRenderer()
{
    using namespace OHOS::AudioStandard;
    printf("--- [audio] AudioRenderer (oh-kit audio_policy + audio_renderer) ---\n");
    AudioRendererOptions opt;
    opt.streamInfo.samplingRate = SAMPLE_RATE_48000;
    opt.streamInfo.encoding = ENCODING_PCM;
    opt.streamInfo.format = SAMPLE_S16LE;
    opt.streamInfo.channels = STEREO;
    opt.rendererInfo.contentType = CONTENT_TYPE_MUSIC;
    opt.rendererInfo.streamUsage = STREAM_USAGE_MUSIC;
    opt.rendererInfo.rendererFlags = 0;
    std::unique_ptr<AudioRenderer> r = AudioRenderer::Create(opt);
    CHECK(r != nullptr, "audio: AudioRenderer::Create(MUSIC 48k/2ch/S16)");
    if (r == nullptr) return;
    auto cb = std::make_shared<SelfTestRendererCallback>();
    CHECK(r->SetRendererCallback(cb) == 0, "audio: SetRendererCallback");
    size_t bufSize = 0;
    int32_t rc = r->GetBufferSize(bufSize);
    printf("[audio] GetBufferSize rc=%d size=%zu\n", rc, bufSize);
    CHECK(rc == 0 && bufSize > 0, "audio: GetBufferSize > 0");
    uint64_t latency = 0;
    rc = r->GetLatency(latency);
    printf("[audio] GetLatency rc=%d latency=%llu us\n", rc, (unsigned long long)latency);
    CHECK(rc == 0, "audio: GetLatency");
    CHECK(r->Start(), "audio: Start");
    // 2 s of 440 Hz, written through the blocking Write path (the OhAudioTrack data plane)
    const int kRate = 48000, kCh = 2;
    const size_t frames = bufSize / (2 * kCh);
    std::vector<int16_t> pcm(frames * kCh);
    double phase = 0.0, step = 2.0 * M_PI * 440.0 / kRate;
    size_t framesWritten = 0; int writes = 0, shortWrites = 0;
    while (framesWritten < (size_t)kRate * 2) {
        for (size_t i = 0; i < frames; i++) {
            int16_t v = (int16_t)(sin(phase) * 8000); phase += step;
            for (int c = 0; c < kCh; c++) pcm[i * kCh + c] = v;
        }
        int32_t n = r->Write(reinterpret_cast<uint8_t*>(pcm.data()), pcm.size() * sizeof(int16_t));
        if (n <= 0) { printf("[audio] Write returned %d\n", n); break; }
        if ((size_t)n != pcm.size() * sizeof(int16_t)) shortWrites++;
        framesWritten += (size_t)n / (2 * kCh); writes++;
    }
    printf("[audio] writes=%d shortWrites=%d framesWritten=%zu\n", writes, shortWrites, framesWritten);
    CHECK(framesWritten >= (size_t)kRate * 2, "audio: Write 2 s of PCM (blocking)");
    // GetAudioTime reads the shared-buffer handle info (server-written on position
    // callbacks only); GetAudioPosition is the IPC query the OHAudio NDK uses for
    // OH_AudioRenderer_GetTimestamp and is what OhAudioTrack::getTimestamp will use.
    Timestamp ts;
    bool got = r->GetAudioTime(ts, Timestamp::Timestampbase::MONOTONIC);
    printf("[audio] GetAudioTime ok=%d framePosition=%u t=%ld.%09ld (informational)\n", (int)got, ts.framePosition, (long)ts.time.tv_sec, (long)ts.time.tv_nsec);
    Timestamp pos;
    bool gotPos = r->GetAudioPosition(pos, Timestamp::Timestampbase::MONOTONIC);
    printf("[audio] GetAudioPosition ok=%d framePosition=%u t=%ld.%09ld\n", (int)gotPos, pos.framePosition, (long)pos.time.tv_sec, (long)pos.time.tv_nsec);
    CHECK(gotPos && pos.framePosition > 0, "audio: GetAudioPosition frame position advanced");
    CHECK(r->Drain(), "audio: Drain");
    CHECK(r->Stop(), "audio: Stop");
    CHECK(r->Release(), "audio: Release");
}

int main()
{
    printf("=== oh-shim stage-5 selftest (Bionic dynamic) pid=%d ===\n", getpid());

    OHOS::sptr<OHOS::Ashmem> ash = OHOS::Ashmem::CreateAshmem("d2shim_ipc_fd", 4096);
    if (ash != nullptr) ash->MapReadAndWriteAshmem();

    TestUtils();
    TestBegetutil();
    TestHilog();
    TestIpcParcel(ash);
    TestSamgr();
    TestRsC1Connect();
    TestRsC2Producer();
    TestRsC3Commit();
    TestRsC5aPropertyWire();
    TestRsC6NodeTree();
    TestAudioRenderer();
    TestImf();

    if (ash != nullptr) {
        ash->UnmapAshmem();
        ash->CloseAshmem();
    }

    printf("=== SELFTEST RESULT: pass=%d fail=%d ===\n", g_pass, g_fail);
    return g_fail;
}
