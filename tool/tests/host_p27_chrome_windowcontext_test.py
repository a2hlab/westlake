#!/usr/bin/env python3
"""Execute the WindowManagerAdapter context methods against a host client contract."""

import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hostreq
try:
    import mutanchors
except ImportError:
    mutanchors = None

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/framework/app-bridge/window/java/WindowManagerAdapter.java"
BUILDER = SOURCE.with_name("DisplayConfigurationBuilder.java")
DISPLAY = SOURCE.with_name("DisplayManagerAdapter.java")
NATIVE = SOURCE.parent.parent / "jni" / "display_manager_adapter_jni.cpp"
FIXTURE = Path(__file__).with_name("fixtures") / "windowcontext" / "WindowContextHost.java"
SPLIT_SNAPSHOT = "    const jint values[] = {s.width, s.height, s.dpi, static_cast<jint>(s.rotation)};"
SPLIT_REPLACEMENT = (
    "    DisplaySnapshot after;\n"
    '    if (!Require(env, after, "nativeWindowContextGeometry")) return nullptr;\n'
    "    const jint values[] = {s.width, after.height, after.dpi, static_cast<jint>(after.rotation)};"
)
METHODS = (
    "attachWindowContextToDisplayArea", "attachWindowContextToWindowToken",
    "attachWindowContextToDisplayContent", "detachWindowContext",
    "reparentWindowContextToDisplayArea",
)


def extract(source, name, prefix="public "):
    pattern = rf"^    {prefix}[^\n]+ {name}\([\s\S]*?^    \}}"
    matches = re.findall(pattern, source, re.MULTILINE)
    if len(matches) != 1:
        raise ValueError(f"expected one adapter method {name}, found {len(matches)}")
    return matches[0]


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"expected exactly one mutation anchor: {before}")
    return source.replace(before, after, 1)


def generated(source):
    fields = re.findall(r"^    private static final ConcurrentHashMap<IBinder, Integer>"
                        r" sAttachedWindowContexts =\s*new ConcurrentHashMap<>\(\);", source, re.M)
    if len(fields) > 1:
        raise ValueError("ambiguous attachment field")
    methods = [extract(source, name) for name in METHODS]
    builder = BUILDER.read_text().split("public final class DisplayConfigurationBuilder", 1)[1]
    fixture = FIXTURE.read_text().replace("/* DISPLAY CONFIGURATION BUILDER */",
                                         "static final class DisplayConfigurationBuilder" + builder)
    return fixture.replace("/* PRODUCTION */", "\n".join([*fields, *methods]))


def trial(jdk, source, name, expected):
    with tempfile.TemporaryDirectory(prefix="windowcontext-") as work:
        java = Path(work) / FIXTURE.name
        java.write_text(generated(source))
        subprocess.run([str(jdk / "javac"), "--release", "17", str(java)], cwd=work, check=True, timeout=45)
        result = subprocess.run([str(jdk / "java"), "-cp", work, java.stem], cwd=work,
                                capture_output=True, text=True, timeout=30)
    print(name, "rc", result.returncode, flush=True)
    print(result.stdout, end="")
    print(result.stderr, end="")
    if expected is None:
        if result.returncode != 0 or "WINDOWCONTEXT_CONTRACT_PASS" not in result.stdout:
            raise RuntimeError("baseline contract failed")
    elif result.returncode != 1 or f"AssertionError: {expected}" not in result.stderr:
        raise RuntimeError(f"{name} failed to demonstrate {expected}")


def native_java(source, *, legacy=False):
    java = generated(source)
    a = java.index("    /* STUB DISPLAY START */")
    marker = "    /* STUB DISPLAY END */"
    a_end = java.index(marker, a) + len(marker)
    java = java[:a] + java[a_end:]
    main = extract(java, "main")
    java = replace_once(java, main, FIXTURE.with_name("DisplaySnapshotJava.inc").read_text().rstrip())
    production = DISPLAY.read_text()
    natives = re.findall(r"^    private static native [^;]+;", production, re.M)
    if legacy:
        natives = [entry for entry in natives if "nativeWindowContextGeometry" not in entry]
    # Extract the old geometry reads in source order; model only other DisplayInfo fields.
    build = extract(production, "buildDefaultDisplayInfo", "private ")
    fields = re.findall(r"^            int (width|height|dpi|rot)\s*= native\w+\(\);", build, re.M)
    if fields != ["width", "height", "dpi", "rot"]:
        raise ValueError("legacy scalar path changed")
    reads = "\n".join(line.strip() for line in build.splitlines()
                      if re.match(r"^            int (width|height|dpi|rot)\s*= native\w+\(\);", line))
    getter = "" if legacy else extract(production, "getWindowContextDisplayInfo", "")
    display_java = f"""
package adapter.window;
import adapter.window.WindowContextHost.Display;
import adapter.window.WindowContextHost.DisplayInfo;
import java.util.function.Supplier;

final class DisplayManagerAdapter {{
    static final int DEFAULT_DISPLAY_ID = Display.DEFAULT_DISPLAY;
    static final DisplayManagerAdapter INSTANCE = new DisplayManagerAdapter();
    static DisplayManagerAdapter getInstance() {{ return INSTANCE; }}
    static void onOhDisplayEvent(long id, int event) {{}}
    static <T> T withDmsRetry(String operation, Supplier<T> query) {{ return query.get(); }}
    {" ".join(natives)}
    {getter}
    DisplayInfo getDisplayInfo(int id) {{
        if (id != DEFAULT_DISPLAY_ID) return null;
        {reads}
        DisplayInfo info = new DisplayInfo();
        info.logicalWidth = width;
        info.logicalHeight = height;
        info.logicalDensityDpi = dpi;
        info.rotation = rot;
        return info;
    }}
}}
"""
    return "package adapter.window;\n" + java, display_java


def native_library(jdk, output, fixture, source, name):
    headers = output / "headers"
    headers.mkdir(exist_ok=True)
    (headers / "android").mkdir(exist_ok=True)
    for header in ("android/log.h", "display_manager.h", "display.h", "display_info.h", "dm_common.h",
                   "cutout_info.h", "adapter_bridge.h", "package_cache_invalidator.h", "oh_adapter_log.h"):
        (headers / header).write_text('#include "DisplaySnapshotHost.h"\n')
    native = output / (name + ".cpp")
    native.write_text(source)
    dylib = output / (name + ".so")
    platform = "darwin" if sys.platform == "darwin" else "linux"
    include = jdk.parent / "include"
    subprocess.run(["c++", "-std=c++17", "-pthread", "-fPIC",
                    "-dynamiclib" if platform == "darwin" else "-shared",
                    "-Wno-write-strings", "-I", str(include), "-I", str(include / platform),
                    "-I", str(headers), "-I", str(fixture),
                    str(native), str(fixture / "DisplaySnapshotHost.cpp"), "-o", str(dylib)],
                   check=True, timeout=60)
    return dylib


def native_trial(jdk, output, library, source, name, *, legacy=False, expected=None):
    arm = output / name
    arm.mkdir()
    host, display = native_java(source, legacy=legacy)
    java = arm / FIXTURE.name
    java.write_text(host)
    adapter = arm / DISPLAY.name
    adapter.write_text(display)
    subprocess.run([str(jdk / "javac"), "--release", "17", "-d", str(arm), str(java), str(adapter)],
                   check=True, timeout=45)
    command = [str(jdk / "java"), "-cp", str(arm), "adapter.window.WindowContextHost", str(library)]
    if legacy:
        command.append("legacy")
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    print(name, "rc", result.returncode, flush=True)
    print(result.stdout, end="")
    print(result.stderr, end="")
    if expected is not None:
        if result.returncode != 1 or f"AssertionError: {expected}" not in result.stderr:
            raise RuntimeError(f"{name} failed to demonstrate {expected}")
    else:
        marker = "LEGACY_JNI_REGISTRATION_PASS" if legacy else "JNI_WINDOWCONTEXT_SNAPSHOT_PASS"
        if result.returncode != 0 or marker not in result.stdout:
            raise RuntimeError(f"{name} native contract failed")


def native_controls(jdk, source, *, previous=None, mutations=False):
    native = NATIVE.read_text()
    with tempfile.TemporaryDirectory(prefix="windowcontext-jni-") as work:
        output = Path(work)
        fixture = FIXTURE.parent
        library = native_library(jdk, output, fixture, native, "snapshot")
        native_trial(jdk, output, library, source, "JNI_HEAD")
        if previous:
            native_trial(jdk, output, library, previous, "JNI_PARENT",
                         expected="mixed display snapshot: 1080x1080 @400 rotation=1")
            native_trial(jdk, output, library, previous, "JNI_LEGACY_REGISTRATION", legacy=True)
        if mutations:
            mutated = replace_once(native, SPLIT_SNAPSHOT, SPLIT_REPLACEMENT)
            bad = native_library(jdk, output, fixture, mutated, "split-snapshot")
            name = "M8_JNI_SPLIT_SNAPSHOT"
            native_trial(jdk, output, bad, source, name,
                         expected="mixed display snapshot: 1080x1080 @400 rotation=1")
            print(name, "KILLED")
            short = replace_once(native, "    jintArray result = env->NewIntArray(4);",
                                 "    jintArray result = env->NewIntArray(3);")
            short = replace_once(short, "    if (result) env->SetIntArrayRegion(result, 0, 4, values);",
                                 "    if (result) env->SetIntArrayRegion(result, 0, 3, values);")
            short_library = native_library(jdk, output, fixture, short, "short-snapshot")
            native_trial(jdk, output, short_library, source, "JNI_SHORT_TUPLE",
                         expected="initial native attach refused")


def java_cases(source, old_source):
    old_stub = extract(old_source, METHODS[0]) if old_source else None
    attach = extract(source, METHODS[0])
    if old_stub is None:
        old_stub = attach[:attach.index(" {")] + " {\n        return null;\n    }"
    return (
        ("M1_RETURN_NULL_ALWAYS", attach, old_stub, "application attach refused"),
        ("M2_ACCEPT_SYSTEM_WINDOW_TYPE", "type > WindowManager.LayoutParams.LAST_APPLICATION_WINDOW",
         "type > 2038", "invalid type accepted: 2003"),
        ("M3_ACCEPT_INVALID_DISPLAY", " || displayId != Display.DEFAULT_DISPLAY", "",
         "non-default display was queried"),
        ("M4_NO_DETACH", "if (clientToken != null) sAttachedWindowContexts.remove(clientToken);",
         "", "detached token remains registered"),
        ("M5_WRONG_DISPLAY_DENSITY", "info.logicalDensityDpi, info.rotation", "160, info.rotation",
         "display area geometry invalid"),
        ("M6_REGISTER_BEFORE_DP_GUARD",
         "        if (config.screenWidthDp <= 0 || config.screenHeightDp <= 0\n"
         "                || config.windowConfiguration.getBounds().isEmpty()) return null;\n\n",
         "        sAttachedWindowContexts.put(clientToken, displayId);\n"
         "        if (config.screenWidthDp <= 0 || config.screenHeightDp <= 0\n"
         "                || config.windowConfiguration.getBounds().isEmpty()) return null;\n\n",
         "zero dp geometry registered"),
        ("M7_DROP_ROTATION", "info.logicalDensityDpi, info.rotation", "info.logicalDensityDpi, 0",
         "rotation or landscape bounds lost"),
        ("M9_ACCEPT_ZERO_DPI", "\n                || info.logicalDensityDpi <= 0", "",
         "zero DPI accepted"),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-source", type=Path)
    parser.add_argument("--previous-source", type=Path)
    parser.add_argument("--mutations", "--selftest-mutations", action="store_true")
    args = parser.parse_args()
    source = SOURCE.read_text()
    old_source = args.old_source.read_text() if args.old_source else None
    cases = java_cases(source, old_source)
    if mutanchors.only():
        for name, before, _, _ in cases:
            mutanchors.check(name, source, before)
        mutanchors.check("M8_JNI_SPLIT_SNAPSHOT", NATIVE.read_text(), SPLIT_SNAPSHOT)
        mutanchors.done(len(cases) + 1)
    jdk = hostreq.jdk_bin(Path(__file__).name)
    trial(jdk, source, "HEAD", None)
    native_controls(jdk, source, previous=args.previous_source.read_text() if args.previous_source else None,
                    mutations=args.mutations)
    if args.old_source:
        trial(jdk, args.old_source.read_text(), "BASE", "application attach refused")
    if args.mutations:
        for name, before, after, expected in cases:
            trial(jdk, replace_once(source, before, after), name, expected)
            print(name, "KILLED")


if __name__ == "__main__":
    main()
