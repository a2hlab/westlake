/*
 * audio_output_registry.h — the single id allocator behind the in-process
 * media.audio_policy / media.audio_flinger pair (design 5.3 "度量与一致性约束").
 *
 * One primary output.  Android's model is "an output handle per hardware path
 * the policy picked"; on this device OpenHarmony picks the path per stream
 * (usage-routed by audio policy SA 3009), so every Android stream lives on
 * one synthetic output and the OH renderer behind each track does the real
 * routing.  Port ids and session ids are allocated here so that
 * getOutputForAttr / createTrack / startOutput / releaseOutput see one table.
 */
#ifndef ADAPTER_AUDIO_OUTPUT_REGISTRY_H
#define ADAPTER_AUDIO_OUTPUT_REGISTRY_H

#include <cstdint>
#include <map>
#include <mutex>

namespace adapter {
namespace audio {

class AudioOutputRegistry {
public:
    static constexpr int32_t kPrimaryOutput = 1;   // audio_io_handle_t of the one output
    static constexpr int32_t kPrimaryInput  = 2;   // audio_io_handle_t of the primary capture input
    // Measured on rk3568 (design 7.4): primary sink 48000 Hz, 20 ms span, 105 ms
    // OH_AudioRenderer_GetLatency(ALL).
    static constexpr int32_t kAfSampleRate = 48000;
    static constexpr int64_t kAfFrameCount = 960;
    static constexpr int32_t kAfLatencyMs = 105;

    struct Port {
        int32_t portId = 0;
        int32_t session = 0;
        int32_t usage = 0;        // AIDL AudioUsage
        int32_t contentType = 0;  // AIDL AudioContentType
        int32_t uid = 0;
        bool active = false;      // startOutput .. stopOutput
        bool hasTrack = false;    // createTrack bound an OhAudioTrack to it
    };

    static AudioOutputRegistry& Get() {
        static AudioOutputRegistry r;
        return r;
    }

    int32_t allocatePort(int32_t session, int32_t usage, int32_t contentType, int32_t uid) {
        std::lock_guard<std::mutex> l(mLock);
        Port p;
        p.portId = mNextPortId++;
        p.session = session;
        p.usage = usage;
        p.contentType = contentType;
        p.uid = uid;
        mPorts[p.portId] = p;
        return p.portId;
    }
    bool lookup(int32_t portId, Port* out) {
        std::lock_guard<std::mutex> l(mLock);
        auto it = mPorts.find(portId);
        if (it == mPorts.end()) return false;
        if (out) *out = it->second;
        return true;
    }
    bool setActive(int32_t portId, bool active) {
        std::lock_guard<std::mutex> l(mLock);
        auto it = mPorts.find(portId);
        if (it == mPorts.end()) return false;
        it->second.active = active;
        return true;
    }
    bool setHasTrack(int32_t portId, bool has) {
        std::lock_guard<std::mutex> l(mLock);
        auto it = mPorts.find(portId);
        if (it == mPorts.end()) return false;
        it->second.hasTrack = has;
        return true;
    }
    bool release(int32_t portId) {
        std::lock_guard<std::mutex> l(mLock);
        return mPorts.erase(portId) > 0;
    }
    int32_t newSessionId() {
        std::lock_guard<std::mutex> l(mLock);
        return mNextSession++;
    }
    size_t activeCount() {
        std::lock_guard<std::mutex> l(mLock);
        size_t n = 0;
        for (auto& kv : mPorts) if (kv.second.active) n++;
        return n;
    }

private:
    std::mutex mLock;
    std::map<int32_t, Port> mPorts;
    int32_t mNextPortId = 1000;   // AUDIO_PORT_HANDLE_NONE is 0; keep clear of device port ids
    int32_t mNextSession = 100;   // AUDIO_SESSION_ALLOCATE(0)/OUTPUT_STAGE/OUTPUT_MIX are small
};

}  // namespace audio
}  // namespace adapter

#endif  // ADAPTER_AUDIO_OUTPUT_REGISTRY_H
