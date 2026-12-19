// SensorServerAdapter — bridges Android SensorManager (ISensorServer /
// ISensorEventConnection / BitTube) to OpenHarmony SA 3601 (SensorService).

#include "sensor_server_adapter.h"

#include <android/sensor.h>
#include <errno.h>
#include <fcntl.h>
#include <hardware/sensors.h>
#include <poll.h>
#include <sensor/BitTube.h>
#include <sensor/ISensorEventConnection.h>
#include <sensor/Sensor.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <utils/Errors.h>
#include <utils/String16.h>
#include <utils/String8.h>

#include <algorithm>
#include <atomic>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#undef LOG_TAG
#define LOG_TAG "OH_SensorServer"
#include "oh_adapter_log.h"
#define ALOGI(...) LOGI(__VA_ARGS__)
#define ALOGW(...) LOGW(__VA_ARGS__)
#define ALOGE(...) LOGE(__VA_ARGS__)

namespace adapter {
namespace sensor {

using ::android::BitTube;
using ::android::BnSensorEventConnection;
using ::android::ISensorEventConnection;
using ::android::Sensor;
using ::android::sp;
using ::android::status_t;
using ::android::String16;
using ::android::String8;
using ::android::Vector;

namespace {

constexpr int64_t kDefaultSamplingPeriodNs = 20000000LL;  // 20 ms (50 Hz)
constexpr size_t kBitTubeBufferBytes = 16384;

int64_t NowBoottimeNs() {
    struct timespec ts{};
    clock_gettime(CLOCK_BOOTTIME, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

// Map OH SensorTypeId (base/sensors/sensor/interfaces/inner_api/sensor_agent_type.h)
// to Android SENSOR_TYPE_*.  Returns 0 for OH-only sensor types without a direct
// Android standard type.
int32_t OhTypeToAndroidType(int32_t ohType) {
    switch (ohType) {
        case 1:   return SENSOR_TYPE_ACCELEROMETER;
        case 2:   return SENSOR_TYPE_GYROSCOPE;
        case 5:   return SENSOR_TYPE_LIGHT;
        case 6:   return SENSOR_TYPE_MAGNETIC_FIELD;
        case 7:   return SENSOR_TYPE_PRESSURE;
        case 12:  return SENSOR_TYPE_PROXIMITY;
        case 13:  return SENSOR_TYPE_RELATIVE_HUMIDITY;
        case 14:  return SENSOR_TYPE_AMBIENT_TEMPERATURE;
        case 256: return SENSOR_TYPE_ORIENTATION;
        case 257: return SENSOR_TYPE_GRAVITY;
        case 258: return SENSOR_TYPE_LINEAR_ACCELERATION;
        case 259: return SENSOR_TYPE_ROTATION_VECTOR;
        case 261: return SENSOR_TYPE_MAGNETIC_FIELD_UNCALIBRATED;
        case 262: return SENSOR_TYPE_GAME_ROTATION_VECTOR;
        case 263: return SENSOR_TYPE_GYROSCOPE_UNCALIBRATED;
        case 264: return SENSOR_TYPE_SIGNIFICANT_MOTION;
        case 265: return SENSOR_TYPE_STEP_DETECTOR;
        case 266: return SENSOR_TYPE_STEP_COUNTER;
        case 277: return SENSOR_TYPE_GEOMAGNETIC_ROTATION_VECTOR;
        case 278: return SENSOR_TYPE_HEART_RATE;
        case 281: return SENSOR_TYPE_ACCELEROMETER_UNCALIBRATED;
        default:  return 0;
    }
}

int32_t ClampDelayUs(int64_t ns, int32_t fallbackUs) {
    if (ns <= 0) return fallbackUs;
    int64_t us = ns / 1000;
    if (us <= 0) us = 1;
    if (us > 10000000) us = 10000000;
    return static_cast<int32_t>(us);
}

int8_t MapAccuracy(int32_t ohOption) {
    if (ohOption >= 0 && ohOption <= 3) {
        return static_cast<int8_t>(ohOption);
    }
    return SENSOR_STATUS_ACCURACY_HIGH;
}

class OhSensorEventConnection final : public BnSensorEventConnection {
public:
    explicit OhSensorEventConnection(sp<SensorServerAdapter> server)
        : mServer(std::move(server)) {
        mChannel = new BitTube(kBitTubeBufferBytes);
        if (::pipe2(mWakePipe, O_NONBLOCK | O_CLOEXEC) != 0) {
            mWakePipe[0] = -1;
            mWakePipe[1] = -1;
        }
    }

    ~OhSensorEventConnection() override {
        destroy();
        if (mWakePipe[0] >= 0) ::close(mWakePipe[0]);
        if (mWakePipe[1] >= 0) ::close(mWakePipe[1]);
    }

    sp<BitTube> getSensorChannel() const override {
        return mChannel;
    }

    status_t enableDisable(int handle, bool enabled, nsecs_t samplingPeriodNs,
                           nsecs_t maxBatchReportLatencyNs, int /*reservedFlags*/) override {
        SensorServerAdapter::MappedSensor ms;
        if (mServer == nullptr || !mServer->lookupByHandle(handle, &ms)) {
            ALOGW("enableDisable: unknown sensor handle=%{public}d", handle);
            return ::android::BAD_VALUE;
        }

        std::lock_guard<std::mutex> lk(mLock);
        if (mDestroyed) return ::android::INVALID_OPERATION;

        if (enabled) {
            if (!ensureChannelLocked()) {
                ALOGW("enableDisable: OH sensor channel unavailable for handle=%{public}d", handle);
                return ::android::INVALID_OPERATION;
            }
            int64_t periodNs = samplingPeriodNs > 0 ? samplingPeriodNs : kDefaultSamplingPeriodNs;
            if (ms.oh.minSamplePeriodNs > 0 && periodNs < ms.oh.minSamplePeriodNs) {
                periodNs = ms.oh.minSamplePeriodNs;
            }
            if (ms.oh.maxSamplePeriodNs > 0 && periodNs > ms.oh.maxSamplePeriodNs) {
                periodNs = ms.oh.maxSamplePeriodNs;
            }
            int64_t delayNs = maxBatchReportLatencyNs > 0 ? maxBatchReportLatencyNs : 0;
            if (!mOhChannel->EnableSensor(ms.oh.deviceId, ms.oh.sensorTypeId,
                                          ms.oh.sensorId, ms.oh.location,
                                          periodNs, delayNs)) {
                return ::android::INVALID_OPERATION;
            }
            mActive[handle] = ms;
            ALOGI("enableDisable: enabled handle=%{public}d (ohType=%{public}d androidType=%{public}d periodNs=%{public}lld)",
                  handle, ms.oh.sensorTypeId, ms.androidType, static_cast<long long>(periodNs));
            return ::android::NO_ERROR;
        } else {
            auto it = mActive.find(handle);
            if (it != mActive.end()) {
                if (mOhChannel != nullptr) {
                    mOhChannel->DisableSensor(ms.oh.deviceId, ms.oh.sensorTypeId,
                                              ms.oh.sensorId, ms.oh.location);
                }
                mActive.erase(it);
            }
            return ::android::NO_ERROR;
        }
    }

    status_t setEventRate(int handle, nsecs_t ns) override {
        std::lock_guard<std::mutex> lk(mLock);
        if (mDestroyed) return ::android::INVALID_OPERATION;
        auto it = mActive.find(handle);
        if (it == mActive.end() || mOhChannel == nullptr) {
            return ::android::NO_ERROR;
        }
        const auto& ms = it->second;
        int64_t periodNs = ns > 0 ? ns : kDefaultSamplingPeriodNs;
        if (ms.oh.minSamplePeriodNs > 0 && periodNs < ms.oh.minSamplePeriodNs) {
            periodNs = ms.oh.minSamplePeriodNs;
        }
        mOhChannel->EnableSensor(ms.oh.deviceId, ms.oh.sensorTypeId,
                                 ms.oh.sensorId, ms.oh.location, periodNs, 0);
        return ::android::NO_ERROR;
    }

    status_t flush() override {
        std::vector<int32_t> handles;
        {
            std::lock_guard<std::mutex> lk(mLock);
            for (const auto& kv : mActive) {
                handles.push_back(kv.first);
            }
        }
        for (int32_t h : handles) {
            ASensorEvent ev{};
            ev.version = sizeof(ASensorEvent);
            ev.sensor = 0;
            ev.type = SENSOR_TYPE_META_DATA;
            ev.timestamp = 0;
            ev.meta_data.what = META_DATA_FLUSH_COMPLETE;
            ev.meta_data.sensor = h;
            BitTube::sendObjects(mChannel, &ev, 1);
        }
        return ::android::NO_ERROR;
    }

    int32_t configureChannel(int32_t /*handle*/, int32_t /*rateLevel*/) override {
        return ::android::INVALID_OPERATION;
    }

protected:
    void destroy() override {
        std::unique_ptr<OhSensorChannel> channelToClose;
        std::map<int32_t, SensorServerAdapter::MappedSensor> activeCopy;
        std::thread threadToJoin;
        {
            std::lock_guard<std::mutex> lk(mLock);
            if (mDestroyed) return;
            mDestroyed = true;
            mStopReader.store(true);
            activeCopy.swap(mActive);
            threadToJoin = std::move(mReaderThread);
            channelToClose = std::move(mOhChannel);
        }
        wakeReader();
        if (threadToJoin.joinable()) {
            threadToJoin.join();
        }
        if (channelToClose != nullptr) {
            for (const auto& kv : activeCopy) {
                const auto& ms = kv.second;
                channelToClose->DisableSensor(ms.oh.deviceId, ms.oh.sensorTypeId,
                                              ms.oh.sensorId, ms.oh.location);
            }
            channelToClose->Destroy();
        }
    }

private:
    bool ensureChannelLocked() {
        if (mOhChannel != nullptr) return true;
        auto ch = OhSensorChannel::Create();
        if (ch == nullptr) return false;
        mOhChannel = std::move(ch);
        mStopReader.store(false);
        mReaderThread = std::thread([this] { readerLoop(); });
        return true;
    }

    void wakeReader() {
        if (mWakePipe[1] >= 0) {
            uint8_t b = 1;
            (void)::write(mWakePipe[1], &b, 1);
        }
    }

    void readerLoop() {
        OhSensorData batch[16];
        while (!mStopReader.load()) {
            int rfd = -1;
            {
                std::lock_guard<std::mutex> lk(mLock);
                if (mOhChannel != nullptr) rfd = mOhChannel->GetReceiveFd();
            }
            if (rfd < 0) break;

            struct pollfd pfds[2];
            pfds[0].fd = rfd;
            pfds[0].events = POLLIN;
            pfds[0].revents = 0;
            pfds[1].fd = mWakePipe[0];
            pfds[1].events = POLLIN;
            pfds[1].revents = 0;

            int nfds = (mWakePipe[0] >= 0) ? 2 : 1;
            int pr = ::poll(pfds, static_cast<nfds_t>(nfds), 100);
            if (pr <= 0) continue;
            if (mStopReader.load()) break;
            if (nfds == 2 && (pfds[1].revents & POLLIN)) {
                uint8_t drain[16];
                while (::read(mWakePipe[0], drain, sizeof(drain)) > 0) {}
                if (mStopReader.load()) break;
            }
            if (!(pfds[0].revents & POLLIN)) continue;

            ssize_t n = 0;
            {
                std::lock_guard<std::mutex> lk(mLock);
                if (mOhChannel != nullptr) {
                    n = mOhChannel->ReceiveData(batch, 16);
                }
            }
            if (n <= 0) continue;

            for (ssize_t i = 0; i < n; ++i) {
                const OhSensorData& d = batch[i];
                SensorServerAdapter::MappedSensor ms;
                if (mServer == nullptr ||
                    !mServer->lookupByOhKey(d.deviceId, d.sensorTypeId, d.sensorId, &ms)) {
                    continue;
                }
                ASensorEvent ev{};
                ev.version = sizeof(ASensorEvent);
                ev.sensor = ms.handle;
                ev.type = ms.androidType;
                ev.timestamp = (d.timestamp > 0) ? d.timestamp : NowBoottimeNs();

                const size_t copyBytes = std::min<size_t>(
                    d.dataLen > 0 ? d.dataLen : kOhSensorMaxDataLen,
                    std::min<size_t>(kOhSensorMaxDataLen, sizeof(ev.data)));
                if (ms.androidType == SENSOR_TYPE_STEP_COUNTER) {
                    float stepsF = 0.0f;
                    if (copyBytes >= sizeof(float)) {
                        ::memcpy(&stepsF, d.data, sizeof(float));
                    }
                    ev.u64.step_counter = stepsF > 0.0f ? static_cast<uint64_t>(stepsF) : 0ULL;
                } else {
                    ::memcpy(ev.data, d.data, copyBytes);
                    ev.acceleration.status = MapAccuracy(d.option);
                }
                BitTube::sendObjects(mChannel, &ev, 1);
            }
        }
    }

    sp<SensorServerAdapter> mServer;
    sp<BitTube> mChannel;
    int mWakePipe[2] = {-1, -1};

    std::mutex mLock;
    bool mDestroyed = false;
    std::atomic<bool> mStopReader{false};
    std::unique_ptr<OhSensorChannel> mOhChannel;
    std::map<int32_t, SensorServerAdapter::MappedSensor> mActive;
    std::thread mReaderThread;
};

}  // namespace

SensorServerAdapter::SensorServerAdapter() {
    ALOGI("SensorServerAdapter constructed (OH SA 3601 bridge)");
}

void SensorServerAdapter::ensureSensorsLoadedLocked() const {
    if (mLoaded && !mMapped.empty()) return;
    auto ohList = QueryOhSensorList();
    mMapped.clear();
    int32_t nextHandle = 1;
    for (const auto& info : ohList) {
        int32_t androidType = OhTypeToAndroidType(info.sensorTypeId);
        if (androidType == 0) continue;
        MappedSensor ms;
        ms.handle = nextHandle++;
        ms.androidType = androidType;
        ms.oh = info;
        mMapped.push_back(std::move(ms));
    }
    mLoaded = true;
}

Vector<Sensor> SensorServerAdapter::getSensorList(const String16& /*opPackageName*/) {
    std::lock_guard<std::mutex> lk(mLock);
    ensureSensorsLoadedLocked();

    Vector<Sensor> out;
    for (const auto& ms : mMapped) {
        struct sensor_t hw{};
        hw.name = ms.oh.name.empty() ? "OH Sensor" : ms.oh.name.c_str();
        hw.vendor = ms.oh.vendor.empty() ? "OpenHarmony" : ms.oh.vendor.c_str();
        hw.version = 1;
        hw.handle = ms.handle;
        hw.type = ms.androidType;
        hw.maxRange = ms.oh.maxRange > 0.0f ? ms.oh.maxRange : 1.0f;
        hw.resolution = ms.oh.resolution > 0.0f ? ms.oh.resolution : 0.01f;
        hw.power = ms.oh.power >= 0.0f ? ms.oh.power : 0.1f;
        hw.minDelay = ClampDelayUs(ms.oh.minSamplePeriodNs, 10000);
        hw.fifoReservedEventCount = 0;
        hw.fifoMaxEventCount = ms.oh.fifoMaxEventCount > 0 ? static_cast<uint32_t>(ms.oh.fifoMaxEventCount) : 0u;
        hw.stringType = nullptr;
        hw.requiredPermission = nullptr;
        hw.maxDelay = ClampDelayUs(ms.oh.maxSamplePeriodNs, 1000000);
        hw.flags = 0;
        out.push_back(Sensor(&hw, SENSORS_DEVICE_API_VERSION_1_3));
    }
    ALOGI("getSensorList: returning %{public}zu Android sensors (OH SA 3601)", out.size());
    return out;
}

bool SensorServerAdapter::lookupByHandle(int32_t handle, MappedSensor* out) const {
    std::lock_guard<std::mutex> lk(mLock);
    ensureSensorsLoadedLocked();
    for (const auto& ms : mMapped) {
        if (ms.handle == handle) {
            if (out) *out = ms;
            return true;
        }
    }
    return false;
}

bool SensorServerAdapter::lookupByOhKey(int32_t deviceId, int32_t ohTypeId, int32_t ohSensorId,
                                        MappedSensor* out) const {
    std::lock_guard<std::mutex> lk(mLock);
    for (const auto& ms : mMapped) {
        if (ms.oh.sensorTypeId == ohTypeId &&
            ms.oh.sensorId == ohSensorId &&
            (ms.oh.deviceId == deviceId || deviceId == -1 || ms.oh.deviceId == -1)) {
            if (out) *out = ms;
            return true;
        }
    }
    // Fallback match by ohTypeId alone if hardware reports normalized sensorId.
    for (const auto& ms : mMapped) {
        if (ms.oh.sensorTypeId == ohTypeId) {
            if (out) *out = ms;
            return true;
        }
    }
    return false;
}

Vector<Sensor> SensorServerAdapter::getDynamicSensorList(const String16& /*opPackageName*/) {
    return Vector<Sensor>();
}

Vector<Sensor> SensorServerAdapter::getRuntimeSensorList(const String16& /*opPackageName*/,
                                                         int /*deviceId*/) {
    return Vector<Sensor>();
}

int32_t SensorServerAdapter::isDataInjectionEnabled() {
    return 0;
}

int32_t SensorServerAdapter::isReplayDataInjectionEnabled() {
    return 0;
}

int32_t SensorServerAdapter::isHalBypassReplayDataInjectionEnabled() {
    return 0;
}

status_t SensorServerAdapter::registerClientListener(
        const sp<::android::hardware::sensor::ISensorClientListener>& listener) {
    if (listener == nullptr) {
        return ::android::BAD_VALUE;
    }
    ALOGI("[NO-EQUIV] registerClientListener: no frozen-pid event suspension in the sensor adapter");
    return ::android::INVALID_OPERATION;
}

sp<ISensorEventConnection> SensorServerAdapter::createSensorEventConnection(
        const String8& packageName, int /*mode*/, const String16& /*opPackageName*/,
        const String16& /*attributionTag*/) {
    ALOGI("createSensorEventConnection: pkg=%{public}s", packageName.c_str());
    return new OhSensorEventConnection(sp<SensorServerAdapter>(this));
}

sp<ISensorEventConnection> SensorServerAdapter::createSensorDirectConnection(
        const String16& /*opPackageName*/, int /*deviceId*/, uint32_t /*size*/,
        int32_t /*type*/, int32_t /*format*/, const native_handle_t* /*resource*/) {
    ALOGE("createSensorDirectConnection: unsupported in sensor adapter (honest 规范报错)");
    return nullptr;
}

int SensorServerAdapter::setOperationParameter(int32_t /*handle*/, int32_t /*type*/,
                                               const Vector<float>& /*floats*/,
                                               const Vector<int32_t>& /*ints*/) {
    ALOGE("setOperationParameter: unsupported in sensor adapter (honest 规范报错)");
    return ::android::INVALID_OPERATION;
}

status_t SensorServerAdapter::shellCommand(int /*in*/, int /*out*/, int /*err*/,
                                           Vector<String16>& /*args*/) {
    ALOGE("shellCommand: unsupported in sensor adapter (honest 规范报错)");
    return ::android::INVALID_OPERATION;
}

}  // namespace sensor
}  // namespace adapter
