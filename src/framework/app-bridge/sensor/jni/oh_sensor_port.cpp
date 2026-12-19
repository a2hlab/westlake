/*
 * oh_sensor_port.cpp — OpenHarmony SA 3601 (SensorService) IPC client.
 *
 * Uses liboh_kit_samgr + liboh_kit_ipc directly (already linked into
 * liboh_adapter_bridge.so) with the exact OH 7.0 OHOS.Sensors.ISensorService
 * wire protocol (base/sensors/sensor/frameworks/native/ISensorService.idl).
 */
#include "oh_sensor_port.h"

#undef LOG_TAG
#define LOG_TAG "OH_SensorPort"
#include "oh_adapter_log.h"

#include <errno.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <unistd.h>

#include <mutex>

#include "ipc_object_stub.h"
#include "iremote_object.h"
#include "iservice_registry.h"
#include "message_option.h"
#include "message_parcel.h"

namespace adapter {
namespace sensor {

namespace {

constexpr int32_t kSensorServiceAbilityId = 3601;
constexpr const char16_t* kSensorServiceDescriptor = u"OHOS.Sensors.ISensorService";
constexpr const char16_t* kSensorClientDescriptor = u"ISensorClient";

// OH 7.0 ISensorServiceIpcCode (MIN_TRANSACTION_ID = 1).
constexpr uint32_t kCmdEnableSensor = 1;
constexpr uint32_t kCmdDisableSensor = 2;
constexpr uint32_t kCmdGetSensorList = 3;
constexpr uint32_t kCmdTransferDataChannel = 5;
constexpr uint32_t kCmdDestroySensorChannel = 6;

constexpr int32_t kMaxSensorListSize = 256;
constexpr int32_t kSensorChannelBufBytes = static_cast<int32_t>(sizeof(OhSensorData) * 100);
constexpr int32_t kDefaultSmallBufBytes = 2048;

std::mutex gServiceMu;
OHOS::sptr<OHOS::IRemoteObject> gSensorService;

OHOS::sptr<OHOS::IRemoteObject> GetSensorService() {
    std::lock_guard<std::mutex> lk(gServiceMu);
    if (gSensorService != nullptr && !gSensorService->IsObjectDead()) {
        return gSensorService;
    }
    gSensorService = nullptr;
    auto sam = OHOS::SystemAbilityManagerClient::GetInstance().GetSystemAbilityManager();
    if (sam == nullptr) {
        LOGW("GetSensorService: SystemAbilityManager unavailable");
        return nullptr;
    }
    OHOS::sptr<OHOS::IRemoteObject> remote = sam->CheckSystemAbility(kSensorServiceAbilityId);
    if (remote == nullptr) {
        remote = sam->GetSystemAbility(kSensorServiceAbilityId);
    }
    if (remote == nullptr) {
        LOGW("GetSensorService: SA %{public}d unavailable", kSensorServiceAbilityId);
        return nullptr;
    }
    gSensorService = remote;
    return gSensorService;
}

bool WriteSensorDescParcelable(OHOS::MessageParcel& parcel, int32_t deviceId,
                               int32_t sensorTypeId, int32_t sensorId, int32_t location) {
    // OHOS::Parcel::WriteParcelable writes int32(1) followed by Marshalling().
    return parcel.WriteInt32(1) &&
           parcel.WriteInt32(deviceId) &&
           parcel.WriteInt32(sensorTypeId) &&
           parcel.WriteInt32(sensorId) &&
           parcel.WriteInt32(location);
}

bool ReadSensorParcelable(OHOS::MessageParcel& parcel, OhSensorInfo* out) {
    int32_t nonNull = 0;
    if (!parcel.ReadInt32(nonNull) || nonNull == 0) {
        return false;
    }
    // Exact field order of OHOS::Sensors::Sensor::Marshalling() (OH 7.0).
    if (!parcel.ReadInt32(out->sensorId) ||
        !parcel.ReadInt32(out->sensorTypeId) ||
        !parcel.ReadString(out->name) ||
        !parcel.ReadString(out->vendor) ||
        !parcel.ReadString(out->firmwareVersion) ||
        !parcel.ReadString(out->hardwareVersion) ||
        !parcel.ReadFloat(out->maxRange) ||
        !parcel.ReadFloat(out->resolution) ||
        !parcel.ReadFloat(out->power) ||
        !parcel.ReadUint32(out->flags) ||
        !parcel.ReadInt32(out->fifoMaxEventCount) ||
        !parcel.ReadInt64(out->minSamplePeriodNs) ||
        !parcel.ReadInt64(out->maxSamplePeriodNs) ||
        !parcel.ReadInt32(out->deviceId) ||
        !parcel.ReadInt32(out->location) ||
        !parcel.ReadBool(out->isMockSensor)) {
        return false;
    }
    return true;
}

class OhSensorClientStub final : public OHOS::IPCObjectStub {
public:
    OhSensorClientStub() : OHOS::IPCObjectStub(kSensorClientDescriptor) {}
    int OnRemoteRequest(uint32_t code, OHOS::MessageParcel& data,
                        OHOS::MessageParcel& reply, OHOS::MessageOption& option) override {
        (void)code;
        (void)data;
        (void)reply;
        (void)option;
        return 0;
    }
};

class OhSensorChannelImpl final : public OhSensorChannel {
public:
    OhSensorChannelImpl(int sendFd, int recvFd, OHOS::sptr<OHOS::IRemoteObject> clientStub)
        : sendFd_(sendFd), recvFd_(recvFd), clientStub_(std::move(clientStub)) {}

    ~OhSensorChannelImpl() override {
        Destroy();
    }

    int GetReceiveFd() const override {
        return recvFd_;
    }

    ssize_t ReceiveData(OhSensorData* out, size_t maxCount) override {
        if (recvFd_ < 0 || out == nullptr || maxCount == 0) return -1;
        ssize_t bytes = -1;
        do {
            bytes = ::recv(recvFd_, out, maxCount * sizeof(OhSensorData), MSG_DONTWAIT);
        } while (bytes < 0 && errno == EINTR);
        if (bytes < 0) {
            if (errno == EAGAIN || errno == EWOULDBLOCK) return 0;
            return -1;
        }
        return bytes / static_cast<ssize_t>(sizeof(OhSensorData));
    }

    bool EnableSensor(int32_t deviceId, int32_t sensorTypeId, int32_t sensorId,
                      int32_t location, int64_t samplingPeriodNs,
                      int64_t maxReportDelayNs) override {
        auto remote = GetSensorService();
        if (remote == nullptr) return false;

        OHOS::MessageParcel data;
        OHOS::MessageParcel reply;
        OHOS::MessageOption opt(OHOS::MessageOption::TF_SYNC);
        if (!data.WriteInterfaceToken(kSensorServiceDescriptor) ||
            !WriteSensorDescParcelable(data, deviceId, sensorTypeId, sensorId, location) ||
            !data.WriteInt64(samplingPeriodNs) ||
            !data.WriteInt64(maxReportDelayNs)) {
            return false;
        }
        int32_t rc = remote->SendRequest(kCmdEnableSensor, data, reply, opt);
        if (rc != 0) {
            LOGW("EnableSensor(type=%{public}d,id=%{public}d) IPC failed: rc=%{public}d",
                 sensorTypeId, sensorId, rc);
            return false;
        }
        int32_t errCode = reply.ReadInt32();
        if (errCode != 0) {
            LOGW("EnableSensor(type=%{public}d,id=%{public}d) service err=%{public}d",
                 sensorTypeId, sensorId, errCode);
            return false;
        }
        return true;
    }

    bool DisableSensor(int32_t deviceId, int32_t sensorTypeId, int32_t sensorId,
                       int32_t location) override {
        auto remote = GetSensorService();
        if (remote == nullptr) return false;

        OHOS::MessageParcel data;
        OHOS::MessageParcel reply;
        OHOS::MessageOption opt(OHOS::MessageOption::TF_SYNC);
        if (!data.WriteInterfaceToken(kSensorServiceDescriptor) ||
            !WriteSensorDescParcelable(data, deviceId, sensorTypeId, sensorId, location)) {
            return false;
        }
        int32_t rc = remote->SendRequest(kCmdDisableSensor, data, reply, opt);
        if (rc != 0) {
            LOGW("DisableSensor(type=%{public}d,id=%{public}d) IPC failed: rc=%{public}d",
                 sensorTypeId, sensorId, rc);
            return false;
        }
        int32_t errCode = reply.ReadInt32();
        return errCode == 0;
    }

    void Destroy() override {
        std::lock_guard<std::mutex> lk(mu_);
        if (destroyed_) return;
        destroyed_ = true;

        if (clientStub_ != nullptr) {
            auto remote = GetSensorService();
            if (remote != nullptr) {
                OHOS::MessageParcel data;
                OHOS::MessageParcel reply;
                OHOS::MessageOption opt(OHOS::MessageOption::TF_SYNC);
                if (data.WriteInterfaceToken(kSensorServiceDescriptor) &&
                    data.WriteRemoteObject(clientStub_)) {
                    remote->SendRequest(kCmdDestroySensorChannel, data, reply, opt);
                }
            }
            clientStub_ = nullptr;
        }
        if (sendFd_ >= 0) {
            ::close(sendFd_);
            sendFd_ = -1;
        }
        if (recvFd_ >= 0) {
            ::close(recvFd_);
            recvFd_ = -1;
        }
    }

private:
    std::mutex mu_;
    bool destroyed_ = false;
    int sendFd_ = -1;
    int recvFd_ = -1;
    OHOS::sptr<OHOS::IRemoteObject> clientStub_;
};

}  // namespace

std::vector<OhSensorInfo> QueryOhSensorList() {
    std::vector<OhSensorInfo> list;
    auto remote = GetSensorService();
    if (remote == nullptr) {
        return list;
    }

    OHOS::MessageParcel data;
    OHOS::MessageParcel reply;
    OHOS::MessageOption opt(OHOS::MessageOption::TF_SYNC);
    if (!data.WriteInterfaceToken(kSensorServiceDescriptor)) {
        return list;
    }
    int32_t rc = remote->SendRequest(kCmdGetSensorList, data, reply, opt);
    if (rc != 0) {
        LOGW("GetSensorList IPC failed: rc=%{public}d", rc);
        return list;
    }
    int32_t errCode = reply.ReadInt32();
    if (errCode != 0) {
        LOGW("GetSensorList service err=%{public}d", errCode);
        return list;
    }
    int32_t count = reply.ReadInt32();
    if (count <= 0 || count > kMaxSensorListSize) {
        LOGI("GetSensorList: count=%{public}d", count);
        return list;
    }
    list.reserve(static_cast<size_t>(count));
    for (int32_t i = 0; i < count; ++i) {
        OhSensorInfo info;
        if (!ReadSensorParcelable(reply, &info)) {
            LOGW("GetSensorList: failed to unmarshal sensor %{public}d/%{public}d", i, count);
            break;
        }
        list.push_back(std::move(info));
    }
    LOGI("GetSensorList: retrieved %{public}zu sensors from OH SA 3601", list.size());
    return list;
}

std::unique_ptr<OhSensorChannel> OhSensorChannel::Create() {
    auto remote = GetSensorService();
    if (remote == nullptr) {
        return nullptr;
    }

    int sv[2] = {-1, -1};
    if (::socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, sv) != 0) {
        LOGE("socketpair(SOCK_SEQPACKET) failed: errno=%{public}d", errno);
        return nullptr;
    }

    int sndBuf = kSensorChannelBufBytes;
    int rcvBuf = kSensorChannelBufBytes;
    int smallBuf = kDefaultSmallBufBytes;
    (void)::setsockopt(sv[0], SOL_SOCKET, SO_SNDBUF, &sndBuf, sizeof(sndBuf));
    (void)::setsockopt(sv[1], SOL_SOCKET, SO_RCVBUF, &rcvBuf, sizeof(rcvBuf));
    (void)::setsockopt(sv[0], SOL_SOCKET, SO_RCVBUF, &smallBuf, sizeof(smallBuf));
    (void)::setsockopt(sv[1], SOL_SOCKET, SO_SNDBUF, &smallBuf, sizeof(smallBuf));
    (void)::fcntl(sv[0], F_SETFL, O_NONBLOCK);
    (void)::fcntl(sv[1], F_SETFL, O_NONBLOCK);

    OHOS::sptr<OHOS::IRemoteObject> stub = new (std::nothrow) OhSensorClientStub();
    if (stub == nullptr) {
        ::close(sv[0]);
        ::close(sv[1]);
        return nullptr;
    }

    OHOS::MessageParcel data;
    OHOS::MessageParcel reply;
    OHOS::MessageOption opt(OHOS::MessageOption::TF_SYNC);
    if (!data.WriteInterfaceToken(kSensorServiceDescriptor) ||
        !data.WriteFileDescriptor(sv[0]) ||
        !data.WriteRemoteObject(stub)) {
        ::close(sv[0]);
        ::close(sv[1]);
        return nullptr;
    }
    int32_t rc = remote->SendRequest(kCmdTransferDataChannel, data, reply, opt);
    if (rc != 0) {
        LOGE("TransferDataChannel IPC failed: rc=%{public}d", rc);
        ::close(sv[0]);
        ::close(sv[1]);
        return nullptr;
    }
    int32_t errCode = reply.ReadInt32();
    if (errCode != 0) {
        LOGE("TransferDataChannel service err=%{public}d", errCode);
        ::close(sv[0]);
        ::close(sv[1]);
        return nullptr;
    }

    LOGI("TransferDataChannel succeeded: sendFd=%{public}d recvFd=%{public}d", sv[0], sv[1]);
    return std::make_unique<OhSensorChannelImpl>(sv[0], sv[1], std::move(stub));
}

}  // namespace sensor
}  // namespace adapter
