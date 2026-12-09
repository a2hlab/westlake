#!/usr/bin/env python3
"""Verify the offline RenderScript build seal and planned installation paths."""

import argparse
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys


GROUP = "aosp_lib_rs"
SOURCE = "out/aosp_lib/rs/"
DESTINATION = "/system/android/lib64/"
LIBRARIES = frozenset("""
    android.hardware.renderscript@1.0.so libbcinfo.so libblas.so libcompiler_rt.so
    libLLVM_android.so libRS_internal.so librs_jni.so libRS.so libRSCacheDir.so
    libRSCpuRef.so libRSDriver.so libutilscallstack.so
""".split())

# AOSP 17 frameworks/rs/cpp/rsDispatch.cpp, rsDriverLoader.cpp and
# frameworks/base/rs/jni/android_renderscript_RenderScript.cpp.
# The reference CPU driver omits the legacy A3D and Mesh lookups.
CPU_DISPATCH = frozenset("""
    rsAllocation1DData rsAllocation1DElementData rsAllocation1DRead
    rsAllocation2DData rsAllocation2DRead rsAllocation3DData
    rsAllocation3DRead rsAllocationAdapterCreate rsAllocationAdapterOffset
    rsAllocationCopy2DRange rsAllocationCopy3DRange rsAllocationCopyToBitmap
    rsAllocationCreateFromBitmap rsAllocationCreateTyped
    rsAllocationCubeCreateFromBitmap rsAllocationElementData
    rsAllocationElementRead rsAllocationGenerateMipmaps
    rsAllocationGetPointer rsAllocationGetSurface rsAllocationIoReceive
    rsAllocationIoSend rsAllocationRead rsAllocationResize1D
    rsAllocationSetSurface rsAllocationSetupBufferQueue
    rsAllocationShareBufferQueue rsAllocationSyncAll rsAssignName
    rsClosureCreate rsClosureSetArg rsClosureSetGlobal rsContextBindFont
    rsContextBindProgramFragment rsContextBindProgramRaster
    rsContextBindProgramStore rsContextBindProgramVertex
    rsContextBindRootScript rsContextCreate rsContextCreateGL
    rsContextDeinitToClient rsContextDestroy rsContextDump rsContextFinish
    rsContextGetMessage rsContextInitToClient rsContextPause
    rsContextPeekMessage rsContextResume rsContextSendMessage
    rsContextSetCacheDir rsContextSetPriority rsContextSetSurface
    rsDeviceCreate rsDeviceDestroy rsDeviceSetConfig rsElementCreate
    rsElementCreate2 rsFontCreateFromFile rsFontCreateFromMemory
    rsInvokeClosureCreate rsMeshCreate rsObjDestroy rsProgramBindConstants
    rsProgramBindSampler rsProgramBindTexture rsProgramFragmentCreate
    rsProgramRasterCreate rsProgramStoreCreate rsProgramVertexCreate
    rsSamplerCreate rsScriptBindAllocation rsScriptCCreate
    rsScriptFieldIDCreate rsScriptForEach rsScriptForEachMulti
    rsScriptGetVarV rsScriptGroup2Create rsScriptGroupCreate
    rsScriptGroupExecute rsScriptGroupSetInput rsScriptGroupSetOutput
    rsScriptIntrinsicCreate rsScriptInvoke rsScriptInvokeIDCreate
    rsScriptInvokeV rsScriptKernelIDCreate rsScriptReduce
    rsScriptSetTimeZone rsScriptSetVarD rsScriptSetVarF rsScriptSetVarI
    rsScriptSetVarJ rsScriptSetVarObj rsScriptSetVarV rsScriptSetVarVE
    rsTypeCreate rsaAllocationGetType rsaContextSetNativeLibDir
    rsaElementGetNativeData rsaElementGetSubElements rsaGetName
    rsaTypeGetNativeData
""".split())

CPU_EXPORTS = {
    "libRS.so": {"rsContextCreate", "rsAllocationCreateTyped"},
    "libRS_internal.so": CPU_DISPATCH,
    "libRSCacheDir.so": {"rsQueryCacheDir"},
    "libRSDriver.so": {"rsdHalQueryVersion", "rsdHalQueryHal", "rsdHalInit", "rsdHalAbort"},
    "librs_jni.so": {"JNI_OnLoad"},
}


def check_targets(contents):
    seen = set()
    for line in contents.splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        key = fields[0]
        if (key not in LIBRARIES or key in seen or fields != [
            key, SOURCE + key, DESTINATION + key, "0644", "system_lib_file", GROUP,
            "stop_zygote,pair_rs_cpu",
        ]):
            raise ValueError(f"invalid or duplicate RenderScript target: {line}")
        seen.add(key)
    if seen != LIBRARIES:
        raise ValueError("missing RenderScript targets: " + ", ".join(sorted(LIBRARIES - seen)))


def check_seal(contents, expected_digest=None):
    if expected_digest is not None and hashlib.sha256(contents).hexdigest() != expected_digest:
        raise ValueError("RenderScript seal differs from the build receipt")
    if not contents.endswith(b"\n"):
        raise ValueError("RenderScript seal is missing its final newline")
    hashes = {}
    for line in contents.decode("ascii").split("\n")[:-1]:
        entry = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.@+-]+\.so)", line)
        if entry is None or entry[2] in hashes:
            raise ValueError(f"invalid or duplicate RenderScript seal entry: {line}")
        hashes[entry[2]] = entry[1]
    if hashes.keys() != LIBRARIES:
        missing = ", ".join(sorted(LIBRARIES - hashes.keys()))
        extra = ", ".join(sorted(hashes.keys() - LIBRARIES))
        raise ValueError(f"RenderScript seal member mismatch: missing={missing}, extra={extra}")
    return hashes


def check_elf(stream, header, name):
    if (len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01"
            or struct.unpack_from("<HHI", header, 16) != (3, 183, 1)
            or struct.unpack_from("<H", header, 52) != (64,)):
        raise ValueError(f"expected an AArch64 ELF64 shared object: {name}")
    offset, = struct.unpack_from("<Q", header, 32)
    entry_size, count = struct.unpack_from("<HH", header, 54)
    size = os.fstat(stream.fileno()).st_size
    if (offset < 64 or offset % 8 or entry_size != 56 or not 1 <= count <= 65536 // 56
            or offset + entry_size * count > size):
        raise ValueError(f"invalid AArch64 ELF program headers: {name}")
    stream.seek(offset)
    table = stream.read(entry_size * count)
    if len(table) != entry_size * count:
        raise ValueError(f"incomplete ELF program header table: {name}")
    segments = list(struct.iter_unpack("<IIQQQQQQ", table))
    loads = [field for field in segments if field[0] == 1]
    dynamics = [field for field in segments if field[0] == 2]
    if len(dynamics) != 1 or any(field[2] + field[5] > size or field[5] > field[6]
                                 for field in loads + dynamics):
        raise ValueError(f"invalid ELF dynamic segment: {name}")
    _, _, start, address, _, length, _, _ = dynamics[0]
    if length < 16 or not any(off <= start and start + length <= off + span and address - va == start - off
                              for _, _, off, va, _, span, _, _ in loads):
        raise ValueError(f"unmapped ELF dynamic segment: {name}")
    section_offset, = struct.unpack_from("<Q", header, 40)
    section_size, section_count, names = struct.unpack_from("<HHH", header, 58)
    if (section_offset < 64 or section_offset % 8 or section_size != 64 or not 0 < names < section_count
            or section_offset + section_size * section_count > size):
        raise ValueError(f"invalid AArch64 ELF section headers: {name}")
    # Bionic requires a SHT_DYNAMIC section linked to an in-file string table.
    stream.seek(section_offset)
    table = stream.read(section_size * section_count)
    if len(table) != section_size * section_count:
        raise ValueError(f"incomplete ELF section header table: {name}")
    sections = list(struct.iter_unpack("<IIQQQQIIQQ", table))
    dynamic_sections = [section for section in sections if section[1] == 6]
    if len(dynamic_sections) != 1:
        raise ValueError(f"expected one SHT_DYNAMIC section: {name}")
    _, _, _, _, section_start, section_length, string_index, _, _, _ = dynamic_sections[0]
    if (section_start, section_length) != (start, length) or string_index >= section_count:
        raise ValueError(f"ELF dynamic section does not match its segment: {name}")
    _, kind, _, _, string_start, string_size, _, _, _, _ = sections[string_index]
    if kind != 3 or not string_size or string_start + string_size > size:
        raise ValueError(f"invalid ELF dynamic string table: {name}")


def check_cpu_exports(stream, name):
    required = CPU_EXPORTS.get(name)
    if not required:
        return
    fd = stream.fileno()
    symbols = subprocess.run(["readelf", "-W", "--dyn-syms", f"/proc/self/fd/{fd}"],
                             pass_fds=(fd,), capture_output=True, text=True, timeout=60)
    if symbols.returncode:
        raise ValueError(f"cannot read RenderScript dynamic symbols: {name}: {symbols.stderr.strip()}")
    defined = set()
    for line in symbols.stdout.splitlines():
        words = line.split()
        if (len(words) >= 8 and words[3] == "FUNC" and words[4] in {"GLOBAL", "WEAK"}
                and words[5] in {"DEFAULT", "PROTECTED"} and words[6].isdigit()):
            symbol = words[7]
            if "@" not in symbol or "@@" in symbol:
                defined.add(symbol.split("@@", 1)[0])
    missing = required - defined
    if missing:
        raise ValueError(f"missing RenderScript CPU exports in {name}: {', '.join(sorted(missing))}")


def verify(directory, targets, expected_digest=None, snapshot=None):
    check_targets(targets.read_text())
    seal = directory / "SHA256SUMS"
    if seal.is_symlink() or not seal.is_file():
        raise ValueError("RenderScript seal must be a regular file")
    seal_bytes = seal.read_bytes()
    hashes = check_seal(seal_bytes, expected_digest)
    for name, expected in sorted(hashes.items()):
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"RenderScript member must be a regular file: {name}")
        with ExitStack() as files:
            stream = files.enter_context(path.open("rb"))
            if snapshot is not None:
                copy = files.enter_context((snapshot / name).open("x+b"))
                shutil.copyfileobj(stream, copy)
                copy.seek(0)
                stream = copy
            header = stream.read(64)
            check_elf(stream, header, name)
            stream.seek(0)
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
            if digest.hexdigest() != expected:
                raise ValueError(f"RenderScript SHA-256 mismatch: {name}")
            check_cpu_exports(stream, name)
    if snapshot is not None:
        with (snapshot / "SHA256SUMS").open("xb") as copy:
            copy.write(seal_bytes)
    return len(hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", type=Path, help="adapter checkout containing out/aosp_lib/rs")
    source.add_argument("--artifact-dir", type=Path, help="unpublished build or receipt directory")
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("rs_artifact_manifest.tsv"))
    parser.add_argument("--seal-sha256", help="expected seal SHA-256 from the build receipt")
    parser.add_argument("--snapshot", type=Path, help="copy the verified generation into an empty private directory")
    args = parser.parse_args()
    try:
        count = verify(args.artifact_dir or args.root / SOURCE, args.manifest, args.seal_sha256, args.snapshot)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"RenderScript bundle refused: {error}", file=sys.stderr)
        return 1
    print(f"RenderScript target rows and SHA-256: {count} verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
