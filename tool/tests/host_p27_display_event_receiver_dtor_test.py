#!/usr/bin/env python3
"""Compile the production DER, NAR and JNI registration loop with host boundary stubs."""
import argparse
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "src/framework/app-bridge/surface/jni/display_event_receiver_bridge.cpp"
NAR_SOURCE = "src/framework/app-bridge/surface/jni/nar_free_guard.cpp"
ADAPTER_SOURCE = "src/framework/app-bridge/core/jni/adapter_bridge.cpp"
FIXTURE = ROOT / "tool/tests/fixtures/der_dtor/der.cpp"
OH_HEADERS = {"event_handler.h", "event_runner.h", "oh_vsync_connection.h",
              "vsync_receiver.h", "hilog/log.h", "oh_adapter_log.h"}
WAIT = "der->stateCv.wait(lock, [&] {"
SETTER_REACHED = b"DER_OLD_ART17_STATIC_FINAL_SETTER_REACHED"
REGISTRATION_REJECTED = b"DER_OLD_REGISTRATION_REJECTED"
MUTANTS = (
    ("DER1_NAR_GUARD", 1, NAR_SOURCE, " || oh_der_free_if_ours(raw)", ""),
    ("DER2_FAIL_CLOSED", 2, SOURCE, "if (!oh_nar_free_guard_installed()) {", "if (false) {"),
    ("DER3_EXACTLY_ONCE", 3, SOURCE, "g_byPtr.erase(it);", "(void)it;"),
    ("DER4_DISPOSE_EARLY", 4, SOURCE,
     "return std::all_of(der->activeThreads.begin(), der->activeThreads.end(),\n"
     "                               [&](std::thread::id tid) { return tid == self; });", "return true;"),
    ("DER5A_NAR_NOT_RUN", 7, ADAPTER_SOURCE, "    registerNatives(env);", "    (void)env;"),
    ("DER4_DISPOSED_BEFORE_LOCK", 4, SOURCE, "if (der->disposed) return;", "if (false) return;"),
    ("DER5_ATTACH_DELETE_DETACH", 5, SOURCE,
     "const bool attachedHere = status == JNI_EDETACHED;", "const bool attachedHere = false;"),
    ("DER6_NO_ZOMBIE", 6, SOURCE, "if (der->receiverWeak == nullptr) {", "if (false) {"),
    ("DER6_NO_CONNECTION", 6, SOURCE,
     'if (conn == nullptr) {\n'
     '        DER_LOGE("nativeInit: no vsync connection — frames will not tick");\n'
     '        return failInit("Failed to initialize display event receiver");',
     'if (conn == nullptr) {\n'
     '        DER_LOGE("nativeInit: no vsync connection — frames will not tick");\n'
     '        return publishHandle();'),
    ("DER6_INIT_FAILED", 6, SOURCE,
     'DER_LOGE("nativeInit: VSyncReceiver::Init failed");\n'
     '        return failInit("Failed to initialize display event receiver");',
     'DER_LOGE("nativeInit: VSyncReceiver::Init failed");\n'
     '        return publishHandle();'),
)
REGISTRATION_MUTANT = "DER5A_REGISTRATION_ORDER"
NAR_ENTRY = '{ "register_NarFreeGuard",               oh_adapter::register_NarFreeGuard },'
DER_ENTRY = '{ "register_DisplayEventReceiverBridge", oh_adapter::register_DisplayEventReceiverBridge },'


def swap_registration(adapter):
    first = mutanchors.once(adapter, NAR_ENTRY, "NAR registration")
    second = mutanchors.once(adapter, DER_ENTRY, "DER registration")
    if first >= second:
        raise ValueError("NAR must precede DER in the baseline table")
    return (adapter[:first] + DER_ENTRY + adapter[first + len(NAR_ENTRY):second]
            + NAR_ENTRY + adapter[second + len(DER_ENTRY):])


def registration_source(adapter):
    start, onload = mutanchors.span(adapter, "struct RegJNIRec {", "// ==================== JNI_OnLoad")
    entry = mutanchors.once(adapter, 'extern "C" JNIEXPORT jint JNI_OnLoad(', "JNI load entry")
    end = adapter.index("\n}", entry) + 2
    registry = adapter[start:onload]
    entries = re.findall(r'^\s*\{\s*"[^"]+",\s*((?:oh_adapter::)?\w+)\s*\},', registry, re.M)
    if len(entries) != registry.count('{ "register_') + registry.count('{ "Register'):
        raise ValueError("unrecognized production registration entry")
    stubs = []
    for name in entries:
        if name in ("oh_adapter::register_NarFreeGuard", "oh_adapter::register_DisplayEventReceiverBridge"):
            continue
        namespace, _, method = name.rpartition("::")
        stub = f"static int {method}(JNIEnv*) {{ return JNI_OK; }}"
        stubs.append(f"namespace {namespace} {{ {stub} }}" if namespace else stub)
    platform = [
        "#define ZYG_LOG_INFO(...) ((void)0)",
        "#define ZYG_LOG_ERR(...) noteRegistrationError(__VA_ARGS__)",
        "struct AdapterBridge {",
        "    static AdapterBridge& getInstance() { static AdapterBridge bridge; return bridge; }",
        "    void setJavaVM(JavaVM*) {}",
        "};",
        "namespace adapter { static void RegisterAllSkiaCodecs() {} }",
    ]
    # Compile the actual table, iteration and load entry. Stub unrelated registrars and platform effects.
    return "\n".join([*platform, *stubs, registry, adapter[entry:end]])


def run(argv, directory, name, timeout):
    (directory / (name + ".argv")).write_text(json.dumps(argv) + "\n")
    try:
        process = subprocess.run(argv, cwd=directory, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        (directory / (name + ".stdout")).write_bytes(error.stdout or b"")
        (directory / (name + ".stderr")).write_bytes(error.stderr or b"")
        (directory / (name + ".rc")).write_text("TIMEOUT\n")
        raise
    (directory / (name + ".stdout")).write_bytes(process.stdout)
    (directory / (name + ".stderr")).write_bytes(process.stderr)
    (directory / (name + ".rc")).write_text(str(process.returncode) + "\n")
    return process


def strip_oh_headers(source):
    return re.sub(r'^#include "([^"]+)"[^\n]*$',
                  lambda match: "" if match[1] in OH_HEADERS else match[0], source, flags=re.M)


def build(texts, work, cxx, jni, *, tsan=False, old_source=None):
    work.mkdir()
    source = strip_oh_headers(old_source if old_source is not None else texts[SOURCE])
    if old_source is None:
        mutanchors.once(source, "const auto der = FindReceiver(handle);", "FindReceiver dispatch hook")
        source = source.replace(
            "const auto der = FindReceiver(handle);",
            "const auto der = FindReceiver(handle);\n    if (der_test_observe_find_pause) pauseCallback(Pause::AfterFindReceiver);",
            1)
        registration = "der->activeThreads.push_back(self);"
        mutanchors.once(source, registration, "active callback registration hook")
        source = source.replace(registration, registration + "\n        observeActiveCallbackRegistration();", 1)
    argv = [cxx, "-std=c++17", "-pthread", "-g", "-O1", "-I", str(jni), "-I", str(work)]
    units = [str(FIXTURE)]
    if old_source is None:
        mutanchors.once(source, WAIT, "dispose condition-variable wait")
        source = source.replace(WAIT, "observeDisposeWait(der->stateCv, lock, [&] {", 1)
        (work / "registration_under_test.cpp").write_text(registration_source(texts[ADAPTER_SOURCE]))
        nar = "#define LOGI(...) ((void)0)\n#define LOGE(...) ((void)0)\n" + strip_oh_headers(texts[NAR_SOURCE])
        nar_path = work / "nar_under_test.cpp"
        nar_path.write_text(nar)
        units.append(str(nar_path))
    else:
        argv.append("-DDER_OLD_STATIC_REGISTRY")
    (work / "der_under_test.cpp").write_text(source)
    if tsan:
        argv.extend(["-fsanitize=thread", "-fno-pie", "-no-pie"])
    executable = work / "der"
    result = run(argv + units + ["-o", str(executable)], work, "compile", 90)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace"))
    return executable


def old_control(texts, source, work, cxx, jni):
    exe = build(texts, work / "old", cxx, jni, old_source=source)
    for argument, rc, marker, forbidden in (
        ("setter", 22, SETTER_REACHED, REGISTRATION_REJECTED),
        ("reject", 23, REGISTRATION_REJECTED, SETTER_REACHED),
    ):
        proc = run([str(exe), argument], exe.parent, argument, 20)
        if proc.returncode != rc or marker not in proc.stderr.splitlines() or forbidden in proc.stderr:
            raise RuntimeError(f"old DER {argument} rc={proc.returncode}: {proc.stderr!r}")
    print("DER old source reached ART17 setter; early registration rejection distinguished", flush=True)


def kill_mutant(tag, case, texts, work, cxx, jni):
    exe = build(texts, work / tag, cxx, jni)
    wait_mutant = tag == "DER4_DISPOSE_EARLY"
    attempts = 20 if wait_mutant else 1
    branch_kills = [0, 0]
    for attempt in range(1, attempts + 1):
        branch = (attempt - 1) % 2
        argv = [str(exe), str(case)]
        if wait_mutant:
            argv.append(str(branch))
        proc = run(argv, exe.parent, f"DER{case}-{attempt}", 20)
        if tag == "DER1_NAR_GUARD":
            # The production NAR guard intentionally falls through to the AOSP sentinel.
            killed = proc.returncode == -signal.SIGSEGV and b"DER_OLD_AOSP_FINALIZER" in proc.stderr
        elif tag == "DER4_DISPOSED_BEFORE_LOCK":
            killed = (proc.returncode == 21
                      and b"DER_ASSERT DER4_DISPOSED_BEFORE_LOCK" in proc.stderr
                      and re.search(rb"^DER4_AFTER_DISPOSE vedWrites=[1-9]\d* javaCalls=1 javaReturns=1$", proc.stderr, re.M))
        else:
            killed = proc.returncode == 21 and f"DER_ASSERT {tag}".encode() in proc.stderr.splitlines()
        if wait_mutant:
            expected = (rb"DER4_AFTER_DISPOSE vedWrites=[1-9]\d* javaCalls=1 javaReturns=1",
                        rb"DER4_AFTER_DISPOSE vedWrites=0 javaCalls=0 javaReturns=1")[branch]
            killed = killed and any(re.fullmatch(expected, line) for line in proc.stderr.splitlines())
        if not killed:
            raise RuntimeError(f"{tag} mutation attempt {attempt} rc={proc.returncode}: {proc.stderr!r}")
        if wait_mutant:
            branch_kills[branch] += 1
    counts = f" field={branch_kills[0]} java={branch_kills[1]}" if wait_mutant else ""
    print(f"{tag} KILLED {attempts}/{attempts}{counts}", flush=True)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--selftest-mutations", action="store_true")
    cli.add_argument("--tsan", action="store_true")
    cli.add_argument("--old-source", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    texts = {path: (ROOT / path).read_text() for path in (SOURCE, NAR_SOURCE, ADAPTER_SOURCE)}
    checks = [mutanchors.check(tag, texts[path], old) for tag, _, path, old, _ in MUTANTS]
    reversed_adapter = mutanchors.call(REGISTRATION_MUTANT, swap_registration, texts[ADAPTER_SOURCE])
    mutanchors.done(len(MUTANTS) + 1)
    if not all(checks) or reversed_adapter is None:
        return 1
    aosp = Path(os.environ.get("AOSP_ROOT", Path.home() / "aosp"))
    jni = aosp / "libnativehelper/include_jni"
    cxx = shutil.which(os.environ.get("CXX", "c++"))
    if not cxx or not (jni / "jni.h").is_file():
        print(f"SKIP {Path(__file__).name}: AOSP JNI headers and C++ compiler required")
        return 77
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="der-dtor-") as scratch:
        work = args.out.resolve() if args.out else Path(scratch)
        work.mkdir(parents=True, exist_ok=True)
        exe = build(texts, work / "candidate", cxx, jni, tsan=args.tsan)
        for case in ([4] if args.tsan else range(1, 8)):
            proc = run([str(exe), str(case)], exe.parent, f"DER{case}", 20)
            if proc.returncode or (args.tsan and proc.stderr):
                raise RuntimeError(f"DER{case} rc={proc.returncode}: {proc.stderr.decode(errors='replace')}")
            print("DER5A PASS" if case == 7 else f"DER{case} PASS", flush=True)
        if args.old_source:
            old_control(texts, args.old_source.read_text(), work, cxx, jni)
        if args.selftest_mutations:
            for tag, case, path, old, new in MUTANTS:
                changed = {**texts, path: texts[path].replace(old, new, 1)}
                kill_mutant(tag, case, changed, work, cxx, jni)
            kill_mutant(REGISTRATION_MUTANT, 7, {**texts, ADAPTER_SOURCE: reversed_adapter}, work, cxx, jni)
    return 0


if __name__ == "__main__":
    sys.exit(main())
