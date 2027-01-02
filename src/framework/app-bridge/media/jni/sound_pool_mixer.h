/*
 * sound_pool_mixer.h
 *
 * Pure C++17 software mixer and stream state machine for Westlake's
 * android.media.SoundPool bridge (liboh_media_bridge.so).
 *
 * Zero JNI/FFmpeg/OH dependencies so host C++ ASan/UBSan + mutation tests
 * verify voice stealing, looping, rate interpolation, autoPause/autoResume
 * semantics, muting, volume scaling, and int16 saturation directly against
 * the production header.
 */
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <vector>

namespace oh_media {

struct SoundBuffer {
    static constexpr int kSampleRate = 48000;
    static constexpr int kChannels = 2;

    // Interleaved stereo 48 kHz signed 16-bit PCM samples (length = frames * 2).
    std::vector<int16_t> samples;

    size_t frameCount() const {
        return samples.size() / static_cast<size_t>(kChannels);
    }
};

class SoundPoolEngine {
public:
    static constexpr int kMinStreams = 1;
    static constexpr int kMaxStreamsCap = 32;
    static constexpr float kMinRate = 0.125f;
    static constexpr float kMaxRate = 8.0f;

    explicit SoundPoolEngine(int maxStreams)
        : maxStreams_(std::clamp(maxStreams, kMinStreams, kMaxStreamsCap)) {}

    int maxStreams() const { return maxStreams_; }

    int allocateSoundId() {
        std::lock_guard<std::mutex> lk(mu_);
        return nextSoundId_++;
    }

    void registerSound(int soundId, std::shared_ptr<SoundBuffer> buf) {
        if (soundId <= 0 || !buf || buf->frameCount() == 0) return;
        std::lock_guard<std::mutex> lk(mu_);
        sounds_[soundId] = std::move(buf);
    }

    bool unloadSound(int soundId) {
        std::lock_guard<std::mutex> lk(mu_);
        // Stop any active streams referencing this sound.
        streams_.erase(
            std::remove_if(streams_.begin(), streams_.end(),
                           [soundId](const ActiveStream& s) { return s.soundId == soundId; }),
            streams_.end());
        return sounds_.erase(soundId) > 0;
    }

    bool isSoundLoaded(int soundId) const {
        std::lock_guard<std::mutex> lk(mu_);
        auto it = sounds_.find(soundId);
        return it != sounds_.end() && it->second && it->second->frameCount() > 0;
    }

    int play(int soundId, float leftVol, float rightVol, int priority, int loop, float rate) {
        std::lock_guard<std::mutex> lk(mu_);
        auto it = sounds_.find(soundId);
        if (it == sounds_.end() || !it->second || it->second->frameCount() == 0) {
            return 0;
        }

        // Enforce maxStreams capacity using AOSP voice-stealing:
        // evict lowest-priority (oldest on tie) stream only if <= new priority.
        if (static_cast<int>(streams_.size()) >= maxStreams_) {
            auto victim = streams_.end();
            for (auto sit = streams_.begin(); sit != streams_.end(); ++sit) {
                if (victim == streams_.end() ||
                    sit->priority < victim->priority ||
                    (sit->priority == victim->priority && sit->startOrder < victim->startOrder)) {
                    victim = sit;
                }
            }
            if (victim == streams_.end() || victim->priority > priority) {
                return 0;
            }
            streams_.erase(victim);
        }

        ActiveStream st;
        st.streamId = nextStreamId_++;
        st.soundId = soundId;
        st.buffer = it->second;
        st.leftVol = clampVolume(leftVol);
        st.rightVol = clampVolume(rightVol);
        st.priority = priority;
        st.loop = loop < -1 ? -1 : loop;
        st.rate = clampRate(rate);
        st.pos = 0.0;
        st.paused = false;
        st.autoPaused = false;
        st.startOrder = nextOrder_++;
        int id = st.streamId;
        streams_.push_back(std::move(st));
        return id;
    }

    void pause(int streamId) {
        std::lock_guard<std::mutex> lk(mu_);
        if (auto* s = findStreamLocked(streamId)) {
            s->paused = true;
            s->autoPaused = false;
        }
    }

    void resume(int streamId) {
        std::lock_guard<std::mutex> lk(mu_);
        if (auto* s = findStreamLocked(streamId)) {
            s->paused = false;
            s->autoPaused = false;
        }
    }

    void autoPause() {
        std::lock_guard<std::mutex> lk(mu_);
        for (auto& s : streams_) {
            if (!s.paused) {
                s.paused = true;
                s.autoPaused = true;
            }
        }
    }

    void autoResume() {
        std::lock_guard<std::mutex> lk(mu_);
        for (auto& s : streams_) {
            if (s.autoPaused) {
                s.paused = false;
                s.autoPaused = false;
            }
        }
    }

    void stop(int streamId) {
        std::lock_guard<std::mutex> lk(mu_);
        streams_.erase(
            std::remove_if(streams_.begin(), streams_.end(),
                           [streamId](const ActiveStream& s) { return s.streamId == streamId; }),
            streams_.end());
    }

    void setVolume(int streamId, float leftVol, float rightVol) {
        std::lock_guard<std::mutex> lk(mu_);
        if (auto* s = findStreamLocked(streamId)) {
            s->leftVol = clampVolume(leftVol);
            s->rightVol = clampVolume(rightVol);
        }
    }

    void setMute(bool muted) {
        std::lock_guard<std::mutex> lk(mu_);
        muted_ = muted;
    }

    bool isMuted() const {
        std::lock_guard<std::mutex> lk(mu_);
        return muted_;
    }

    void setPriority(int streamId, int priority) {
        std::lock_guard<std::mutex> lk(mu_);
        if (auto* s = findStreamLocked(streamId)) {
            s->priority = priority;
        }
    }

    void setLoop(int streamId, int loop) {
        std::lock_guard<std::mutex> lk(mu_);
        if (auto* s = findStreamLocked(streamId)) {
            s->loop = loop < -1 ? -1 : loop;
        }
    }

    void setRate(int streamId, float rate) {
        std::lock_guard<std::mutex> lk(mu_);
        if (auto* s = findStreamLocked(streamId)) {
            s->rate = clampRate(rate);
        }
    }

    bool hasActiveStreams() const {
        std::lock_guard<std::mutex> lk(mu_);
        for (const auto& s : streams_) {
            if (!s.paused) return true;
        }
        return false;
    }

    size_t streamCount() const {
        std::lock_guard<std::mutex> lk(mu_);
        return streams_.size();
    }

    // Mixes `frameCount` interleaved stereo frames into `outStereo` (size >= frameCount * 2).
    // Returns the number of unpaused streams that contributed to this block.
    size_t mixFrames(int16_t* outStereo, size_t frameCount) {
        if (!outStereo || frameCount == 0) return 0;

        std::lock_guard<std::mutex> lk(mu_);
        std::fill_n(outStereo, frameCount * 2, static_cast<int16_t>(0));

        size_t activeMixed = 0;
        const bool globalMute = muted_;
        std::vector<int32_t> acc(frameCount * 2, 0);

        for (auto& s : streams_) {
            if (s.paused || !s.buffer || s.buffer->frameCount() == 0) continue;
            ++activeMixed;

            const auto& pcm = s.buffer->samples;
            const size_t totalFrames = s.buffer->frameCount();
            const double totalD = static_cast<double>(totalFrames);
            const float gainL = globalMute ? 0.0f : s.leftVol;
            const float gainR = globalMute ? 0.0f : s.rightVol;
            const double step = static_cast<double>(s.rate);

            for (size_t i = 0; i < frameCount; ++i) {
                if (s.pos >= totalD) {
                    if (s.loop == -1) {
                        s.pos = std::fmod(s.pos, totalD);
                    } else if (s.loop > 0) {
                        --s.loop;
                        s.pos -= totalD;
                        if (s.pos >= totalD) s.pos = std::fmod(s.pos, totalD);
                    } else {
                        s.finished = true;
                        break;
                    }
                }

                const size_t idx0 = static_cast<size_t>(s.pos);
                const double frac = s.pos - static_cast<double>(idx0);
                size_t idx1 = idx0 + 1;
                if (idx1 >= totalFrames) {
                    idx1 = (s.loop != 0) ? 0 : (totalFrames - 1);
                }

                const double l0 = static_cast<double>(pcm[idx0 * 2]);
                const double r0 = static_cast<double>(pcm[idx0 * 2 + 1]);
                const double l1 = static_cast<double>(pcm[idx1 * 2]);
                const double r1 = static_cast<double>(pcm[idx1 * 2 + 1]);

                const double sampleL = (l0 + (l1 - l0) * frac) * static_cast<double>(gainL);
                const double sampleR = (r0 + (r1 - r0) * frac) * static_cast<double>(gainR);

                acc[i * 2]     += static_cast<int32_t>(std::llround(sampleL));
                acc[i * 2 + 1] += static_cast<int32_t>(std::llround(sampleR));

                s.pos += step;
            }
        }

        if (activeMixed > 0) {
            for (size_t i = 0; i < frameCount * 2; ++i) {
                int32_t v = acc[i];
                if (v > 32767) v = 32767;
                else if (v < -32768) v = -32768;
                outStereo[i] = static_cast<int16_t>(v);
            }
        }

        streams_.erase(
            std::remove_if(streams_.begin(), streams_.end(),
                           [](const ActiveStream& s) { return s.finished; }),
            streams_.end());

        return activeMixed;
    }

    void clearAll() {
        std::lock_guard<std::mutex> lk(mu_);
        streams_.clear();
        sounds_.clear();
    }

private:
    struct ActiveStream {
        int streamId = 0;
        int soundId = 0;
        std::shared_ptr<SoundBuffer> buffer;
        float leftVol = 1.0f;
        float rightVol = 1.0f;
        int priority = 0;
        int loop = 0;
        float rate = 1.0f;
        double pos = 0.0;
        bool paused = false;
        bool autoPaused = false;
        bool finished = false;
        uint64_t startOrder = 0;
    };

    static float clampVolume(float v) {
        if (std::isnan(v) || v < 0.0f) return 0.0f;
        if (v > 1.0f) return 1.0f;
        return v;
    }

    static float clampRate(float r) {
        if (std::isnan(r) || r < kMinRate) return kMinRate;
        if (r > kMaxRate) return kMaxRate;
        return r;
    }

    ActiveStream* findStreamLocked(int streamId) {
        for (auto& s : streams_) {
            if (s.streamId == streamId) return &s;
        }
        return nullptr;
    }

    mutable std::mutex mu_;
    int maxStreams_ = 1;
    int nextSoundId_ = 1;
    int nextStreamId_ = 1;
    uint64_t nextOrder_ = 1;
    bool muted_ = false;
    std::unordered_map<int, std::shared_ptr<SoundBuffer>> sounds_;
    std::vector<ActiveStream> streams_;
};

}  // namespace oh_media
