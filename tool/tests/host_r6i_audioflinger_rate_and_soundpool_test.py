#!/usr/bin/env python3
"""Host C++ behavioral + ASan/UBSan + mutation test for r6i audio fixes:
  1. AudioFlingerAdapter::createTrack() resolving sampleRate == 0
     (AudioFormat.SAMPLE_RATE_UNSPECIFIED -> AudioOutputRegistry::kAfSampleRate 48000 Hz)
     and rejecting truly out-of-range rates (<4000 or >192000), invalid format, or 0 channels.
  2. SoundPoolEngine (src/framework/app-bridge/media/jni/sound_pool_mixer.h):
     load/unload, one-shot/finite/infinite looping, fractional rate interpolation &
     [0.125f, 8.0f] clamping, stereo L/R volume, mute/unmute, pause/resume vs
     autoPause/autoResume isolation, maxStreams priority voice stealing, and int16
     clipping saturation under ASan/UBSan.
  3. Static JNI/build wiring contracts across oh_sound_pool.cpp,
     oh_media_bridge_common.cpp, compile_oh_media_bridge.sh, and OHEnvironment.java.

Run: python3 tool/tests/host_r6i_audioflinger_rate_and_soundpool_test.py [--selftest-mutations]
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_audio_metronome_test as metro  # noqa: E402
import hostreq  # noqa: E402

try:
    import mutanchors  # noqa: E402
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
ADAPTER_CPP = "src/framework/app-bridge/audio/jni/audio_flinger_adapter.cpp"
MIXER_H = "src/framework/app-bridge/media/jni/sound_pool_mixer.h"
SOUNDPOOL_CPP = "src/framework/app-bridge/media/jni/oh_sound_pool.cpp"
COMMON_CPP = "src/framework/app-bridge/media/jni/oh_media_bridge_common.cpp"
COMPILE_SH = "build/inner/app-bridge/compile_oh_media_bridge.sh"
OHENV_JAVA = "src/framework/app-bridge/core/java/OHEnvironment.java"

EXPECTED_SOUNDPOOL_METHODS = [
    ("_load", "(Ljava/io/FileDescriptor;JJI)I"),
    ("unload", "(I)Z"),
    ("_play", "(IFFIIFI)I"),
    ("pause", "(I)V"),
    ("resume", "(I)V"),
    ("autoPause", "()V"),
    ("autoResume", "()V"),
    ("stop", "(I)V"),
    ("_setVolume", "(IFF)V"),
    ("_mute", "(Z)V"),
    ("setPriority", "(II)V"),
    ("setLoop", "(II)V"),
    ("setRate", "(IF)V"),
    ("native_setup", "(ILjava/lang/Object;Ljava/lang/String;)I"),
    ("native_release", "()V"),
]

ADAPTER_HARNESS_CPP = r"""
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include "audio_flinger_adapter.h"
#include "audio_output_registry.h"
#include "audio_renderer.h"

namespace OHOS::AudioStandard {
std::unique_ptr<AudioRenderer> AudioRenderer::Create(const AudioRendererOptions& opt) {
    auto& fn = ::host_audio_test::rendererFactory();
    return fn ? fn(opt) : nullptr;
}
}  // namespace OHOS::AudioStandard

using ::adapter::audio::AudioFlingerAdapter;
using ::adapter::audio::AudioOutputRegistry;
using ::android::media::CreateTrackRequest;
using ::android::media::CreateTrackResponse;
using ::android::media::audio::common::AudioChannelLayout;
using ::android::media::audio::common::AudioFormatType;
using ::android::media::audio::common::PcmType;

static CreateTrackRequest makeReq(int32_t rate, int32_t chMask, PcmType pcm = PcmType::INT_16_BIT,
                                  AudioFormatType fmtType = AudioFormatType::PCM) {
    CreateTrackRequest req;
    req.config.base.sampleRate = rate;
    req.config.base.format.type = fmtType;
    req.config.base.format.pcm = pcm;
    req.config.base.channelMask.tag = AudioChannelLayout::layoutMask;
    req.config.base.channelMask.mask = chMask;
    req.frameCount = 0;
    req.opPackageName = "com.kwasow.musekit";
    return req;
}

int main() {
    AudioFlingerAdapter af;

    // 1. sampleRate == 0 (AudioFormat.SAMPLE_RATE_UNSPECIFIED) MUST resolve to 48000 Hz!
    {
        CreateTrackRequest req = makeReq(0, 0x3);  // stereo, default rate
        CreateTrackResponse resp;
        auto st = af.createTrack(req, &resp);
        if (!st.isOk()) {
            std::fprintf(stderr, "FAIL: createTrack(rate=0) rejected (code=%d)\n", st.exceptionCode());
            return 1;
        }
        if (resp.sampleRate != AudioOutputRegistry::kAfSampleRate) {
            std::fprintf(stderr, "FAIL: expected resolved sampleRate=%d got %d\n",
                         AudioOutputRegistry::kAfSampleRate, resp.sampleRate);
            return 1;
        }
        if (resp.frameCount < 3840) {
            std::fprintf(stderr, "FAIL: expected >=3840 minFrames at 48kHz got %lld\n",
                         static_cast<long long>(resp.frameCount));
            return 1;
        }
        if (resp.audioTrack == nullptr) {
            std::fprintf(stderr, "FAIL: audioTrack null for rate=0\n");
            return 1;
        }
    }

    // 2. Explicit 44100 Hz still honored without clobbering to 48000 Hz.
    {
        CreateTrackRequest req = makeReq(44100, 0x3);
        CreateTrackResponse resp;
        auto st = af.createTrack(req, &resp);
        if (!st.isOk() || resp.sampleRate != 44100) {
            std::fprintf(stderr, "FAIL: explicit 44100 Hz broken (ok=%d rate=%d)\n",
                         st.isOk() ? 1 : 0, resp.sampleRate);
            return 1;
        }
    }

    // 3. Out-of-bounds low/high rates MUST still fail closed!
    for (int32_t badRate : {1, 3999, 192001, 500000}) {
        CreateTrackRequest req = makeReq(badRate, 0x3);
        CreateTrackResponse resp;
        auto st = af.createTrack(req, &resp);
        if (st.isOk()) {
            std::fprintf(stderr, "FAIL: out-of-range sampleRate=%d was accepted!\n", badRate);
            return 1;
        }
    }

    // 4. Zero channels & non-PCM invalid format MUST still fail closed!
    {
        CreateTrackRequest req = makeReq(0, 0x0);
        CreateTrackResponse resp;
        if (af.createTrack(req, &resp).isOk()) {
            std::fprintf(stderr, "FAIL: channels=0 was accepted!\n");
            return 1;
        }
    }
    {
        CreateTrackRequest req = makeReq(0, 0x3, PcmType::INT_16_BIT, static_cast<AudioFormatType>(99));
        CreateTrackResponse resp;
        if (af.createTrack(req, &resp).isOk()) {
            std::fprintf(stderr, "FAIL: NON_PCM invalid format was accepted!\n");
            return 1;
        }
    }

    std::printf("PASS: AudioFlingerAdapter createTrack(rate=0) behavioral checks\n");
    return 0;
}
"""

MIXER_HARNESS_CPP = r"""
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <vector>
#include "sound_pool_mixer.h"

using oh_media::SoundBuffer;
using oh_media::SoundPoolEngine;

static std::shared_ptr<SoundBuffer> makeConstBuf(size_t frames, int16_t leftVal, int16_t rightVal) {
    auto b = std::make_shared<SoundBuffer>();
    b->samples.resize(frames * 2);
    for (size_t i = 0; i < frames; ++i) {
        b->samples[i * 2] = leftVal;
        b->samples[i * 2 + 1] = rightVal;
    }
    return b;
}

static std::shared_ptr<SoundBuffer> makeRampBuf(size_t frames) {
    auto b = std::make_shared<SoundBuffer>();
    b->samples.resize(frames * 2);
    for (size_t i = 0; i < frames; ++i) {
        int16_t v = static_cast<int16_t>(i * 100);
        b->samples[i * 2] = v;
        b->samples[i * 2 + 1] = static_cast<int16_t>(-v);
    }
    return b;
}

#define REQUIRE(cond, msg) do { \
    if (!(cond)) { std::fprintf(stderr, "FAIL: %s\n", msg); return 1; } \
} while (0)

int main() {
    // 1. Unloaded sound cannot play; load & one-shot playback completes and prunes stream.
    {
        SoundPoolEngine eng(4);
        REQUIRE(eng.play(99, 1.0f, 1.0f, 1, 0, 1.0f) == 0, "unloaded sound played");
        int s1 = eng.allocateSoundId();
        eng.registerSound(s1, makeConstBuf(10, 1000, -2000));
        REQUIRE(eng.isSoundLoaded(s1), "sound not registered");

        int st1 = eng.play(s1, 0.5f, 0.25f, 1, 0, 1.0f);
        REQUIRE(st1 > 0 && eng.hasActiveStreams(), "play failed");

        std::vector<int16_t> out(32, 0);  // 16 stereo frames > 10 source frames
        size_t mixed = eng.mixFrames(out.data(), 16);
        REQUIRE(mixed == 1, "expected 1 active stream");
        REQUIRE(out[0] == 500 && out[1] == -500, "stereo volume scaling wrong");
        REQUIRE(out[18] == 500 && out[19] == -500, "last frame wrong");
        REQUIRE(out[20] == 0 && out[21] == 0, "post-EOF frame non-zero");
        REQUIRE(!eng.hasActiveStreams() && eng.streamCount() == 0, "finished one-shot not pruned");
    }

    // 2. Finite loop=2 plays exactly 3x (30 frames), infinite loop=-1 never finishes.
    {
        SoundPoolEngine eng(4);
        int s1 = eng.allocateSoundId();
        eng.registerSound(s1, makeConstBuf(10, 1000, 1000));
        int stFin = eng.play(s1, 1.0f, 1.0f, 1, 2, 1.0f);  // 3 total plays = 30 frames
        REQUIRE(stFin > 0, "finite loop play failed");

        std::vector<int16_t> out(80, 0);  // 40 frames
        eng.mixFrames(out.data(), 40);
        REQUIRE(out[58] == 1000 && out[60] == 0, "finite loop=2 did not stop at 30 frames");
        REQUIRE(!eng.hasActiveStreams(), "finite loop did not prune after 3 plays");

        int stInf = eng.play(s1, 1.0f, 1.0f, 1, -1, 1.0f);
        REQUIRE(stInf > 0, "infinite loop play failed");
        for (int blk = 0; blk < 6; ++blk) {
            std::vector<int16_t> buf(20, 0);
            size_t m = eng.mixFrames(buf.data(), 10);
            REQUIRE(m == 1 && buf[0] == 1000 && buf[18] == 1000, "infinite loop dropped audio");
        }
        REQUIRE(eng.hasActiveStreams(), "infinite loop stopped unexpectedly");
        REQUIRE(eng.unloadSound(s1), "unloadSound returned false");
        REQUIRE(!eng.hasActiveStreams() && eng.streamCount() == 0, "unloadSound left active stream");
    }

    // 3. Linear interpolation & rate clamping ([0.125f, 8.0f]).
    {
        SoundPoolEngine eng(4);
        int s1 = eng.allocateSoundId();
        eng.registerSound(s1, makeRampBuf(100));
        int st = eng.play(s1, 1.0f, 1.0f, 1, 0, 0.5f);
        std::vector<int16_t> out(12, 0);  // 6 frames at rate=0.5 -> pos = 0, 0.5, 1.0, 1.5, 2.0, 2.5
        eng.mixFrames(out.data(), 6);
        REQUIRE(out[0] == 0 && out[2] == 50 && out[4] == 100 && out[6] == 150,
                "linear interpolation at rate=0.5 wrong");

        // Rate below 0.125f must clamp to 0.125f (not freeze at 0!).
        eng.setRate(st, 0.0f);
        std::vector<int16_t> outClamp(16, 0);  // 8 frames * 0.125 = +1.0 frame
        eng.mixFrames(outClamp.data(), 8);
        REQUIRE(outClamp[14] > outClamp[0], "rate=0.0 did not clamp to >=0.125f");
    }

    // 4. Mute/unmute and int16 clipping saturation (two 25000 streams clamp to 32767, no wrap!).
    {
        SoundPoolEngine eng(4);
        int s1 = eng.allocateSoundId();
        eng.registerSound(s1, makeConstBuf(32, 25000, -25000));
        eng.play(s1, 1.0f, 1.0f, 1, -1, 1.0f);
        eng.play(s1, 1.0f, 1.0f, 1, -1, 1.0f);

        std::vector<int16_t> out(16, 0);
        eng.mixFrames(out.data(), 8);
        REQUIRE(out[0] == 32767 && out[1] == -32768, "int16 saturation clipping failed");

        eng.setMute(true);
        eng.mixFrames(out.data(), 8);
        REQUIRE(out[0] == 0 && out[1] == 0, "setMute(true) did not silence output");

        eng.setMute(false);
        eng.mixFrames(out.data(), 8);
        REQUIRE(out[0] == 32767 && out[1] == -32768, "setMute(false) did not restore output");
    }

    // 5. autoPause/autoResume MUST NOT unpause a stream manually paused by pause(streamId).
    {
        SoundPoolEngine eng(4);
        int s1 = eng.allocateSoundId();
        eng.registerSound(s1, makeConstBuf(32, 1000, 1000));
        int stA = eng.play(s1, 1.0f, 1.0f, 1, -1, 1.0f);
        int stB = eng.play(s1, 1.0f, 1.0f, 1, -1, 1.0f);
        REQUIRE(stA > 0 && stB > 0, "autoPause setup streams failed");
        eng.pause(stA);        // manually paused
        eng.autoPause();       // pauses stB only as autoPaused
        REQUIRE(!eng.hasActiveStreams(), "autoPause left active stream");

        eng.autoResume();      // MUST resume stB ONLY, keeping stA paused!
        std::vector<int16_t> out(8, 0);
        size_t m = eng.mixFrames(out.data(), 4);
        REQUIRE(m == 1 && out[0] == 1000, "autoResume wrongly resumed manually paused stream");
        eng.resume(stA);
        m = eng.mixFrames(out.data(), 4);
        REQUIRE(m == 2 && out[0] == 2000, "manual resume failed");
    }

    // 6. maxStreams priority voice stealing (evicts lowest priority; refuses if all higher).
    {
        SoundPoolEngine eng(2);
        int sHi = eng.allocateSoundId();
        int sLo = eng.allocateSoundId();
        eng.registerSound(sHi, makeConstBuf(32, 4000, 4000));
        eng.registerSound(sLo, makeConstBuf(32, 1000, 1000));
        int st1 = eng.play(sLo, 1.0f, 1.0f, /*prio=*/1, -1, 1.0f);
        int st2 = eng.play(sHi, 1.0f, 1.0f, /*prio=*/5, -1, 1.0f);
        REQUIRE(st1 > 0 && st2 > 0, "initial streams failed");

        // Priority 0 < min(1, 5) -> MUST be rejected (return 0)!
        REQUIRE(eng.play(sLo, 1.0f, 1.0f, /*prio=*/0, -1, 1.0f) == 0,
                "lower priority stole higher-priority voice");

        // Priority 3 >= 1 -> MUST steal st1 (prio 1), keeping st2 (prio 5) -> total 4000+4000=8000!
        int st3 = eng.play(sHi, 1.0f, 1.0f, /*prio=*/3, -1, 1.0f);
        REQUIRE(st3 > 0 && eng.streamCount() == 2, "priority voice stealing failed");
        std::vector<int16_t> out(8, 0);
        eng.mixFrames(out.data(), 4);
        REQUIRE(out[0] == 8000, "wrong victim evicted during priority voice stealing");
    }

    std::printf("PASS: SoundPoolEngine mixer behavioral checks\n");
    return 0;
}
"""

MUTANTS = [
    (
        "R6I-M01-af-reject-rate-zero",
        ADAPTER_CPP,
        "    // AOSP AudioTrack.Builder allows AudioFormat.SAMPLE_RATE_UNSPECIFIED (0),\n    // which AudioFlinger resolves to the output mixer's native sample rate.\n    if (sampleRate == 0) {\n        sampleRate = static_cast<uint32_t>(AudioOutputRegistry::kAfSampleRate);\n    }",
        "    // mutant: leave sampleRate==0 unresolved",
        "adapter",
    ),
    (
        "R6I-M02-af-accept-oob-rate",
        ADAPTER_CPP,
        "    if (format == AUDIO_FORMAT_INVALID || sampleRate < 4000 || sampleRate > 192000 || channels == 0) {",
        "    if (format == AUDIO_FORMAT_INVALID || sampleRate == 0 || channels == 0) {",
        "adapter",
    ),
    (
        "R6I-M03-sp-drop-infinite-loop",
        MIXER_H,
        "                    if (s.loop == -1) {\n                        s.pos = std::fmod(s.pos, totalD);",
        "                    if (false && s.loop == -1) {\n                        s.pos = std::fmod(s.pos, totalD);",
        "mixer",
    ),
    (
        "R6I-M04-sp-drop-finite-loop-decrement",
        MIXER_H,
        "                    } else if (s.loop > 0) {\n                        --s.loop;",
        "                    } else if (s.loop > 0) {\n                        /* mutant: never decrement loop */",
        "mixer",
    ),
    (
        "R6I-M05-sp-drop-saturation-clamp",
        MIXER_H,
        "                if (v > 32767) v = 32767;\n                else if (v < -32768) v = -32768;",
        "                /* mutant: wrap int16 on overflow */",
        "mixer",
    ),
    (
        "R6I-M06-sp-ignore-global-mute",
        MIXER_H,
        "            const float gainL = globalMute ? 0.0f : s.leftVol;\n            const float gainR = globalMute ? 0.0f : s.rightVol;",
        "            (void)globalMute;\n            const float gainL = s.leftVol;\n            const float gainR = s.rightVol;",
        "mixer",
    ),
    (
        "R6I-M07-sp-autoresume-unpauses-manual",
        MIXER_H,
        "        for (auto& s : streams_) {\n            if (s.autoPaused) {",
        "        for (auto& s : streams_) {\n            if (s.paused) {",
        "mixer",
    ),
    (
        "R6I-M08-sp-steal-higher-priority",
        MIXER_H,
        "            if (victim == streams_.end() || victim->priority > priority) {\n                return 0;\n            }",
        "            if (victim == streams_.end()) {\n                return 0;\n            }",
        "mixer",
    ),
    (
        "R6I-M09-sp-unload-leaks-active-stream",
        MIXER_H,
        "        streams_.erase(\n            std::remove_if(streams_.begin(), streams_.end(),\n                           [soundId](const ActiveStream& s) { return s.soundId == soundId; }),\n            streams_.end());",
        "        /* mutant: leave active streams referencing unloaded sound */",
        "mixer",
    ),
    (
        "R6I-M10-sp-rate-zero-not-clamped",
        MIXER_H,
        "        if (std::isnan(r) || r < kMinRate) return kMinRate;",
        "        if (std::isnan(r) || r < 0.0f) return 0.0f;",
        "mixer",
    ),
    (
        "R6I-M11-jni-static-postevent-bug",
        SOUNDPOOL_CPP,
        '    gMidPostEvent = env->GetMethodID(local, "postEventFromNative", "(IIILjava/lang/Object;)V");',
        '    gMidPostEvent = env->GetStaticMethodID(local, "postEventFromNative", "(IIILjava/lang/Object;)V");',
        "static",
    ),
    (
        "R6I-M12-ohenv-drop-soundpool-preload",
        OHENV_JAVA,
        '                System.loadLibrary("soundpool");',
        '                // mutant: omitted soundpool preload before oh_media_bridge',
        "static",
    ),
    (
        "R6I-M13-jni-onload-skip-register-soundpool",
        COMMON_CPP,
        "    bool ok9 = oh_media::registerSoundPool(env);",
        "    bool ok9 = false; // mutant: registerSoundPool omitted",
        "static",
    ),
]


def check_static_contracts(overrides: dict[str, str]) -> tuple[bool, str]:
    def read(rel: str) -> str:
        return overrides[rel] if rel in overrides else (ROOT / rel).read_text(encoding="utf-8")

    sp = read(SOUNDPOOL_CPP)
    common = read(COMMON_CPP)
    comp = read(COMPILE_SH)
    ohenv = read(OHENV_JAVA)

    # 1. Exact 15 AOSP 17 JNINativeMethod entries
    for name, sig in EXPECTED_SOUNDPOOL_METHODS:
        pat = re.compile(rf'\{{\s*"{re.escape(name)}"\s*,\s*"{re.escape(sig)}"\s*,')
        if not pat.search(sp):
            return False, f"missing exact AOSP 17 JNI method {name}{sig} in {SOUNDPOOL_CPP}"

    # 2. postEventFromNative MUST be resolved via GetMethodID (instance method in AOSP 17!)
    if 'GetMethodID(local, "postEventFromNative", "(IIILjava/lang/Object;)V")' not in sp:
        return False, "postEventFromNative must use GetMethodID (instance method), not GetStaticMethodID"
    if "GetStaticMethodID" in sp and "postEventFromNative" in sp.split("GetStaticMethodID", 1)[1].splitlines()[0]:
        return False, "postEventFromNative wrongly resolved via GetStaticMethodID"

    # 3. _load MUST dup(rawFd) synchronously before enqueueing async decode job
    if "int dupFd = dup(rawFd);" not in sp:
        return False, "_load must dup(rawFd) synchronously before returning"

    # 4. JNI_OnLoad registers SoundPool and build script compiles oh_sound_pool.cpp
    if "oh_media::registerSoundPool(env)" not in common:
        return False, "JNI_OnLoad missing oh_media::registerSoundPool(env)"
    if "oh_sound_pool.cpp" not in comp:
        return False, "compile_oh_media_bridge.sh missing oh_sound_pool.cpp"

    # 5. OHEnvironment loads soundpool BEFORE oh_media_bridge
    pos_sp = ohenv.find('System.loadLibrary("soundpool")')
    pos_mb = ohenv.find('System.loadLibrary("oh_media_bridge")')
    if pos_sp < 0 or pos_mb < 0 or pos_sp > pos_mb:
        return False, "OHEnvironment.java must load soundpool before oh_media_bridge"

    return True, "PASS: static JNI/build/preload contracts"


def run_adapter_case(cxx: str, overrides: dict[str, str]) -> tuple[int, str, str]:
    env = metro.BuildEnv(cxx)
    try:
        env.harness.write_text(ADAPTER_HARNESS_CPP, encoding="utf-8")
        cerr = env.compile_baseline()
        if cerr:
            return 2, "", cerr
        return env.run_variant("r6i_af", overrides)
    finally:
        env.close()


def run_mixer_case(cxx: str, overrides: dict[str, str]) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory(prefix="r6i-soundpool-") as td:
        tdir = Path(td)
        inc_dir = tdir / "inc"
        inc_dir.mkdir()
        mixer_src = overrides[MIXER_H] if MIXER_H in overrides else (ROOT / MIXER_H).read_text(encoding="utf-8")
        (inc_dir / "sound_pool_mixer.h").write_text(mixer_src, encoding="utf-8")
        harness = tdir / "mixer_test.cpp"
        harness.write_text(MIXER_HARNESS_CPP, encoding="utf-8")
        exe = tdir / "mixer_test"

        san = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
        cmd = [cxx, "-std=c++17", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-pthread",
               f"-I{inc_dir}", *san, str(harness), "-o", str(exe)]
        comp = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if comp.returncode != 0:
            # Retry without sanitizers only if ASan runtime absent on host
            if "libasan" in comp.stderr or "cannot find -lasan" in comp.stderr:
                cmd = [c for c in cmd if not c.startswith("-fsanitize")]
                comp = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if comp.returncode != 0:
                return 2, "", f"MIXER COMPILE FAILED:\n{comp.stderr[-2000:]}"
        run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
        return run.returncode, run.stdout, run.stderr


def main() -> int:
    mutate = "--selftest-mutations" in sys.argv
    if mutate and os.environ.get("NH_MUT_ANCHORS_ONLY") == "1":
        if mutanchors is None:
            raise RuntimeError("mutanchors.py required")
        cache: dict[str, str] = {}
        for name, rel, old, _, _ in MUTANTS:
            if rel not in cache:
                cache[rel] = (ROOT / rel).read_text(encoding="utf-8")
            mutanchors.check(name, cache[rel], old)
        mutanchors.done(len(MUTANTS))
        return 0

    hostreq.require_linux(Path(__file__).name, "futex/prctl in oh_audio_track.cpp")
    cxx = shutil.which("g++") or shutil.which("clang++") or shutil.which("c++")
    if cxx is None:
        hostreq.skip(Path(__file__).name, "no C++ compiler")

    # Baseline: all 3 suites
    ok_s, msg_s = check_static_contracts({})
    if not ok_s:
        print(f"FAIL static: {msg_s}", file=sys.stderr)
        return 1
    print(msg_s, flush=True)

    rc_m, out_m, err_m = run_mixer_case(cxx, {})
    if out_m:
        print(out_m, end="", flush=True)
    if rc_m != 0:
        print(f"FAIL mixer rc={rc_m}:\n{err_m}", file=sys.stderr)
        return 1

    rc_a, out_a, err_a = run_adapter_case(cxx, {})
    if out_a:
        print(out_a, end="", flush=True)
    if rc_a != 0:
        print(f"FAIL adapter rc={rc_a}:\n{err_a}", file=sys.stderr)
        return 1

    if not mutate:
        return 0

    killed = 0
    for name, rel, old, new, target in MUTANTS:
        orig = (ROOT / rel).read_text(encoding="utf-8")
        if orig.count(old) != 1:
            print(f"BADPAT {name}: anchor count={orig.count(old)} in {rel}", file=sys.stderr)
            return 1
        mutated = orig.replace(old, new, 1)
        if target == "static":
            ok, msg = check_static_contracts({rel: mutated})
            if ok:
                print(f"SURVIVED {name} (static)", file=sys.stderr)
                return 1
            print(f"KILLED {name} (static): {msg}", flush=True)
        elif target == "mixer":
            mrc, _, merr = run_mixer_case(cxx, {rel: mutated})
            if mrc == 0:
                print(f"SURVIVED {name} (mixer)", file=sys.stderr)
                return 1
            print(f"KILLED {name} (mixer, rc={mrc}): {(merr.strip().splitlines() or [''])[0][:120]}", flush=True)
        else:
            mrc, _, merr = run_adapter_case(cxx, {rel: mutated})
            if mrc == 0:
                print(f"SURVIVED {name} (adapter)", file=sys.stderr)
                return 1
            print(f"KILLED {name} (adapter, rc={mrc}): {(merr.strip().splitlines() or [''])[0][:120]}", flush=True)
        killed += 1

    print(f"MUTATIONS PASS: {killed}/{len(MUTANTS)} killed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
