#!/usr/bin/env python3
# host-suite: covers tool/tests/host_p27_mediacodec_audio_bridge_test.py
# host-suite: covers tool/tests/fixtures/mediacodec_audio/** src/framework/app-bridge/media/**
# host-suite: covers build/inner/apply_aosp_native_patches.sh
"""Compile the production decoder and codec channel on Linux with real AAC/Opus libraries."""
import argparse
import concurrent.futures
import os
import re
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tool/tests/fixtures/mediacodec_audio"
MEDIA = ROOT / "src/framework/app-bridge/media/jni"
HEADERS = (
    "utils/StrongPointer.h", "utils/Log.h", "utils/Vector.h", "media/MediaCodecBuffer.h",
    "media/stagefright/CodecBase.h", "media/stagefright/MediaCodec.h",
    "media/stagefright/MediaErrors.h", "media/stagefright/foundation/ABuffer.h",
    "media/stagefright/foundation/AMessage.h", "media/stagefright/foundation/AString.h",
)

PATCH_SCRIPT = ROOT / "build/inner/apply_aosp_native_patches.sh"
HWUI_PATCHES = tuple(
    f"frameworks/base/libs/hwui/{name}.patch"
    for name in ("Gainmap.cpp", "Gainmap.h", "HardwareBitmapUploader.cpp", "hwui/Bitmap.cpp",
                 "jni/Bitmap.cpp", "jni/BitmapFactory.cpp", "jni/ImageDecoder.cpp")
)

CAP_MUTATION = ('channelCount.c_str());', 'channels);')
HWUI_MUTATION = f'        "{HWUI_PATCHES[0]}"\n'
FLUSH_STATE = """    if (mState == State::Flushed) {
        mCallback->onFlushCompleted();
        return;
    }
"""
CODEC_MUTATIONS = (
    ("flush-csd", "decoder", "Format format = mState->format;",
     "Format format = mState->format; format.csd = {};", 21, "FLUSH_CSD_NOT_RETAINED"),
    ("double-flush", "codec", FLUSH_STATE, "", 22, "REPEATED_FLUSH_REJECTED"),
    ("small-input-slot", "codec",
     "std::clamp(static_cast<size_t>(inputCapacity), minCapacity, oh_audio::kMaxInputSize)",
     "std::min(static_cast<size_t>(inputCapacity), oh_audio::kMaxInputSize)", 25,
     "INPUT_SLOT_TOO_SMALL_FOR_CSD"),
    ("adts-stale-prefix", "decoder",
     "pendingAdts.size() < kAdtsHeaderSize && freshFrame != 0", "false", 26,
     "ADTS_BAD_PREFIX_SWALLOWED_FRAME"),
    ("adts-header-only-resync", "decoder",
     "if (pendingAdts.size() < kAdtsHeaderSize && freshFrame != 0) {",
     "if (pendingAdts.size() < kAdtsHeaderSize && freshFrame != 0 && freshFrame <= size) {",
     30, "ADTS_SPLIT_HEADER_SWALLOWED_FRAME"),
    ("adts-shortage-drops-tail", "decoder",
     "if (!format.adts) aacDecoder_SetParam(aac, AAC_TPDEC_CLEAR_BUFFER, 1);\n            continue;",
     "break;", 28, "ADTS_BATCH_LOST_FRAMES"),
    ("adts-batch-limit", "decoder", "        UCHAR* input = const_cast<UCHAR*>(data);",
     "        if (output.size() >= 32) return Result::BadPacket;\n"
     "        UCHAR* input = const_cast<UCHAR*>(data);", 28, "ADTS_BATCH_LOST_FRAMES"),
    ("opus-csd-replay", "codec", "if (mCollectingCsd) {",
     "if (mCollectingCsd || mKind == Kind::Opus) {", 27, "OPUS_CSD_REPLAY_CHANGED_STREAM"),
    ("flush-buffer-storage", "codec", "if (initialStart && !mChannel->allocateBuffers",
     "if (!mChannel->allocateBuffers", 29, "FLUSH_REPLACED_BUFFER_STORAGE"),
)
SOURCES = {name: MEDIA / f"oh_audio_{name}.cpp" for name in ("codec", "decoder")}


def capability_writer():
    source = (MEDIA / "oh_mediacodec_list_builder.cpp").read_text()
    return source[source.index("void addAudioDecoder("):
                  source.index("status_t OhInfoBuilder::buildMediaCodecList(")]


def check_mutation_anchors():
    checks = [
        mutanchors.check("patch-table-mutant", PATCH_SCRIPT.read_text(), HWUI_MUTATION),
        mutanchors.check("capabilities-mutant", capability_writer(), CAP_MUTATION[0]),
    ]
    for label, source, before, _, _, _ in CODEC_MUTATIONS:
        checks.append(mutanchors.check(label, SOURCES[source].read_text(), before))
    mutanchors.done(2 + len(CODEC_MUTATIONS))
    return all(checks)


def verify_patch_table(path):
    table = path.read_text().split("local A2C_PATCHES=(", 1)[1].split("\n    )", 1)[0]
    for patch in HWUI_PATCHES:
        if len(re.findall(r'^\s*"' + re.escape(patch) + r'"\s*$', table, re.M)) != 1:
            print(f"HWUI_PATCH_MISSING_OR_DUPLICATE {patch}", file=sys.stderr)
            return 24
    return 0


def run(label, command, out, expected=0):
    (out / f"{label}.argv").write_text(shlex.join(map(str, command)) + "\n")
    with (out / f"{label}.stdout").open("wb") as stdout, (out / f"{label}.stderr").open("wb") as stderr:
        result = subprocess.run(command, cwd=out, stdout=stdout, stderr=stderr)
    (out / f"{label}.rc").write_text(f"{result.returncode}\n")
    if result.returncode != expected:
        stderr_text = (out / f"{label}.stderr").read_text(errors="replace")
        print(f"--- {label}.stderr (rc={result.returncode}) ---")
        print(stderr_text, end="" if stderr_text.endswith("\n") else "\n")
        raise RuntimeError(f"{label} rc={result.returncode}; see {out / (label + '.stderr')}")


def verify(args, out):
    out.mkdir(parents=True, exist_ok=False)
    aac = args.aosp / "external/aac/cpp"
    opus = args.aosp / "external/libopus/include"
    for header in HEADERS:
        stub = out / "include" / header
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text('#include "host_media.h"\n')

    includes = [f"-I{p}" for p in sorted(aac.glob("lib*/include"))]
    sources = sorted(aac.glob("lib*/src/*.cpp"))
    objects = [out / (s.parent.parent.name + "-" + s.stem + ".o") for s in sources]
    flags = [args.cxx, "-std=c++17", "-O1", "-DSUPPRESS_BUILD_DATE_INFO", *includes]
    def compile_fdk(item):
        source, obj = item
        run(obj.stem, [*flags, "-c", source, "-o", obj], out)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(compile_fdk, zip(sources, objects)))
    run("archive", ["ar", "rcs", "libhost-fdk.a", *objects], out)

    decoder = MEDIA / "oh_audio_decoder.cpp"
    codec = MEDIA / "oh_audio_codec.cpp"
    compile_test = [*flags, f"-I{opus}", f"-I{MEDIA}", f"-I{FIXTURE}", f"-I{out / 'include'}"]
    libraries = ["libhost-fdk.a", args.opus_lib, "-pthread", "-Wl,--wrap=aacDecoder_DecodeFrame"]
    run("compile", [*compile_test, FIXTURE / "codec_test.cpp", codec, decoder,
                    *libraries, "-o", "codec-test"], out)
    run("candidate", [out / "codec-test"], out)
    print((out / "candidate.stdout").read_text(), end="")
    table_cmd = [sys.executable, "-I", Path(__file__).resolve(), "--check-patch-table"]
    run("patch-table", [*table_cmd, PATCH_SCRIPT], out)

    audio_writer = capability_writer()
    def check_capabilities(label, body, expected):
        (out / "audio_writer.inc").write_text(body)
        run(f"compile-{label}", [args.cxx, "-std=c++17", f"-I{MEDIA}", f"-I{out}",
                                FIXTURE / "capabilities_test.cpp", "-o", label], out)
        run(label, [out / label], out, expected=expected)
    check_capabilities("capabilities", audio_writer, 0)

    if not args.selftest_mutations:
        return

    def replace_once(text, before, after):
        if text.count(before) != 1:
            raise RuntimeError(f"mutation anchor must occur once: {before!r}")
        return text.replace(before, after, 1)

    broken_table = out / "patch-table-mutant.sh"
    broken_table.write_text(replace_once(PATCH_SCRIPT.read_text(), HWUI_MUTATION, ""))
    run("patch-table-mutant", [*table_cmd, broken_table], out, expected=24)
    check_capabilities("capabilities-mutant", replace_once(audio_writer, *CAP_MUTATION), 23)

    for label, source, before, after, code, marker in CODEC_MUTATIONS:
        changed = SOURCES[source]
        unchanged = decoder if source == "codec" else codec
        mutant = out / f"{label}.cpp"
        mutant.write_text(replace_once(changed.read_text(), before, after))
        run(f"compile-{label}", [*compile_test, FIXTURE / "codec_test.cpp", unchanged, mutant,
                                *libraries, "-o", label], out)
        run(label, [out / label], out, expected=code)
        if marker not in (out / f"{label}.stderr").read_text():
            raise RuntimeError(f"{label} exited without the expected assertion")
        print(f"{label} KILLED")
    print(f"{2 + len(CODEC_MUTATIONS)}/{2 + len(CODEC_MUTATIONS)} mutations killed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aosp", type=Path, default=Path(os.environ.get(
        "AOSP_ROOT", Path.home() / "aosp")))
    parser.add_argument("--cxx", default=os.environ.get("CXX"))
    parser.add_argument("--opus-lib", default="-l:libopus.so.0")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check-patch-table", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if mutanchors is None:
        parser.error("cannot import the required mutanchors module")
    if args.check_patch_table:
        sys.exit(verify_patch_table(args.check_patch_table))
    if args.selftest_mutations and not check_mutation_anchors():
        sys.exit(1)
    if sys.platform != "linux":
        print("SKIP host_p27_mediacodec_audio_bridge_test.py: Linux AAC/Opus build required")
        sys.exit(77)
    args.aosp = args.aosp.resolve()
    if not (args.aosp / "external/aac/cpp/libAACdec/include/aacdecoder_lib.h").is_file():
        parser.error("AOSP Fraunhofer AAC sources are required")
    if not (args.aosp / "external/libopus/include/opus.h").is_file():
        parser.error("AOSP Opus headers are required")
    if not args.cxx:
        clang = args.aosp / "prebuilts/clang/host/linux-x86/clang-r584948b/bin/clang++"
        args.cxx = str(clang) if clang.is_file() else shutil.which("clang++")
    if not args.cxx:
        parser.error("Clang is required to build the AOSP Fraunhofer AAC host sources")
    with tempfile.TemporaryDirectory(prefix="opus-aac-") as tmp:
        verify(args, args.out.resolve() if args.out else Path(tmp) / "results")
