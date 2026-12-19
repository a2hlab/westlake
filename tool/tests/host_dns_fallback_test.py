#!/usr/bin/env python3
"""Compile OH_SyncBionicDnsFromOH's source choice against a fake NetConnService and a fake netsys dnsproxyd.

The production slice (ReadFallbackDnsServers .. OH_SyncBionicDnsFromOH) and
netsys_dns_source.h are compiled as they are; the fake dnsproxyd is a real
AF_UNIX socket speaking netsys's GET_CONFIG exchange.
Use --require-cxx to fail with rc 3 if there is no host compiler, and
--selftest-mutations to check that each regression below fails the fixture.
"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import os  # noqa: E402  (T194)
try:
    import mutanchors  # noqa: E402  (T194)
except ImportError:   # a copy of this file run outside tool/tests (its own mutant / self-check copies): such a run
    mutanchors = None  # never takes the anchors pass; a real run without the module fails where it would use it

TEST = Path(__file__).resolve()
JNI = TEST.parents[2] / "src/framework/app-bridge/connectivity/jni"
HEADER = JNI / "netsys_dns_source.h"
FILTER = JNI / "dns_server_filter.h"
SLICE = "sync_dns.inc"
START = "\nnamespace {\n\n// Where the server list comes from when NetConnService does not give it"
END = '\nextern "C" void OH_SyncBionicDnsFromOH()\n'

REFRESH_SCENARIOS = ["refresh-change", "refresh-backoff", "refresh-permitted", "refresh-late", "refresh-callback",
                     "refresh-retry-initial", "refresh-retry-later", "refresh-enoent", "refresh-late-empty",
                     "refresh-race", "refresh-star", "refresh-stale", "refresh-takeover", "refresh-exiting",
                     "refresh-exiting-mid", "refresh-atexit"]

# Dropped as equivalent (Copilot #255 r1-6): "netsys list seeded under an OH netid" changed
# InjectDnsToBionic(info) to InjectDnsToBionic(info, 0); both write netid 0 only (ohNetId > 0 adds a
# second write), so no resolver-level fixture can tell them apart.
MUTATIONS = [
    # #255 r3-1: the generation is read with the retry decision, before any NetConnService call
    ("generation read late, inside the retry", SLICE,
     "    NetLinkInfo info;\n    if (client.GetConnectionProperties(handle, info) != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {\n        return;",
     "    generation = [] { std::lock_guard<std::mutex> l(g_seedMutex); return g_netConnGeneration; }();\n"
     "    NetLinkInfo info;\n    if (client.GetConnectionProperties(handle, info) != OHOS::NetManagerStandard::NETMANAGER_SUCCESS) {\n        return;",
     ("refresh: a takeover after the retry's decision wins over the retry",)),
    # #255 r3-2: no NetConnClient call once the process is exiting
    ("refresher ignores the exit flag", SLICE,
     "        if (g_processExiting.load()) {\n            return nullptr;\n        }\n", "",
     ("refresh: no NetConnService call or netsys read once the process is exiting",)),
    ("retry ignores the exit flag", SLICE,
     "    if (g_processExiting.load()) {\n        return;\n    }\n", "",
     ("refresh: a retry that sees the exit flag writes nothing",)),
    ("exit flag never set", SLICE,
     "        atexit([] { g_processExiting.store(true); });  // runs before the NetConnClient singleton is destroyed\n", "",
     ("exit flag registered",)),
    # #255 r2-1: a stale retry never overwrites a newer NetConnService write; success logged only for its own write
    ("stale retry snapshot written", SLICE,
     "    if (expectGeneration != kAnyGeneration && expectGeneration != g_netConnGeneration) {",
     "    if (false) {", ("refresh: a stale retry never overwrites a newer NetConnService write",)),
    ("retry logs success it did not write", SLICE,
     "    if (SeedFromNetConnServiceList(info, handle.GetNetId(), generation)) {",
     "    SeedFromNetConnServiceList(info, handle.GetNetId(), generation);\n    {",
     ('refresh: success logged only for its own write', 'refresh: a NetConnService answer that writes nothing does not stop the refresh',)),
    # #255 r2-2: no exit-time destructor under the detached refresher
    ("installed list as a global object", SLICE,
     "std::vector<std::string>& g_netsysInstalled = *new std::vector<std::string>();",
     "std::vector<std::string> g_netsysInstalled;", ("no namespace-scope object with a destructor",)),
    # #255 r2-3: filter once; write exactly the judged list
    ("raw netsys list written", SLICE, "    if (!WriteDnsToBionic(usable, \"\", -1)) {",
     "    if (!WriteDnsToBionic(raw, \"\", -1)) {", ("the filtered netsys list is what gets written",)),
    # #255 r1-1: the fallback never overwrites a NetConnService seed
    ("fallback writes over a NetConnService seed", SLICE,
     "    if (g_netConnSeeded) {\n        return false;  // NetConnService owns netid 0\n    }\n", "",
     ("refresh: the fallback never overwrites a NetConnService seed",)),
    # #255 r1-2: a loopback-only list is no servers
    ("loopback-only list installed", SLICE, "return remote ? filtered.kept : std::vector<std::string>{};",
     "return filtered.kept;", ("loopback-only netsys list not written",)),
    ("loopback test inverted", FILTER.name, "return (ntohl(v4.s_addr) >> 24) == 127;", "return false;",
     ("loopback classification",)),
    # #255 r1-3: hand-over to NetConnService flushes netid 0's answers first
    ("no flush on hand-over", SLICE,
     "        FlushNetid0Answers();  // only for a list that will replace the netsys seed\n", "",
     ("refresh: a late default network is seeded through NetConnService, answers flushed first",
      "refresh: a callback hands over from netsys, answers flushed first")),
    ("flush on hand-over even for an unusable list", SLICE,
     "if (!g_netsysInstalled.empty() && !oh_adapter::FilterDnsForBionic(candidates).kept.empty()) {",
     "if (!g_netsysInstalled.empty()) {", ("refresh: an unusable NetConnService list flushes nothing",)),
    # #255 r1-4 / r1-5: compare the filtered list; flush before the write, only on a real change
    ("unusable reply flushes and writes", SLICE,
     "    if (usable.empty()) {\n        LOGW(", "    if (false) {\n        LOGW(",
     ('refresh: an unusable reply neither flushes nor writes', 'loopback-only netsys list not written',)),
    ("flush after the write", SLICE,
     "    if (!g_netsysInstalled.empty()) {\n        FlushNetid0Answers();\n", "    if (false) {\n        FlushNetid0Answers();\n",
     ('refresh: answers flushed before another list replaces a seeded one', 'refresh: change logged',)),
    ("re-seed an unchanged list", SLICE, "    if (usable == g_netsysInstalled) {\n        return true;\n    }\n", "",
     ('refresh: answers flushed before another list replaces a seeded one', 'refresh: seeds when the list appears, again when it changes, not when unchanged',)),
    ("failed write recorded as installed", SLICE,
     "    if (!WriteDnsToBionic(usable, \"\", -1)) {\n        return false;  // a failed write is retried by the next refresh round\n    }\n", "",
     ('refresh: a failed first write is retried', '201: netsys servers injected for netid 0 only, empty slot skipped',)),
    # refresher bounds
    ("refresher started on the permitted path", SLICE,
     '    LOGI("[DNS] source=NetConnService netid %{public}d", handle.GetNetId());',
     '    LOGI("[DNS] source=NetConnService netid %{public}d", handle.GetNetId());\n    StartFallbackRefresh(true);',
     ("refresh: the permitted path never starts the refresher",)),
    ("no backoff", SLICE, "            delayMs = std::min(delayMs * 2, kFallbackRefreshMaxMs);\n", "",
     ("refresh: failed reads back off",)),
    ("NetConnService retried after a permission refusal", SLICE,
     "const bool retryNetConn = netConnRet != OHOS::NetManagerStandard::NETMANAGER_ERR_PERMISSION_DENIED;",
     "const bool retryNetConn = true;", ("refresh: no NetConnService retry after a permission refusal",)),
    ("NetConnService never retried", SLICE,
     "const bool retryNetConn = netConnRet != OHOS::NetManagerStandard::NETMANAGER_ERR_PERMISSION_DENIED;",
     "const bool retryNetConn = false;", ("refresh: a late default network is seeded through NetConnService",)),
    ("refresher keeps going after NetConnService wrote", SLICE,
     "        if (NetConnServiceSeeded()) {\n            return nullptr;\n        }\n", "",
     ('refresh: stops once NetConnService seeded Bionic', 'refresh: stops after NetConnService answered',)),
    ("stop flag set without a write", SLICE,
     "    if (!InjectDnsToBionic(info, ohNetId)) {\n        return false;\n    }\n",
     "    InjectDnsToBionic(info, ohNetId);\n",
     ("refresh: a NetConnService answer that writes nothing does not stop the refresh",)),
    ("-ENOENT keeps the departed list", SLICE, "            if (read.error == -ENOENT) {", "            if (false) {",
     ("refresh: -ENOENT drops netid 0's servers",)),
    ("pthread_create failure ignored", SLICE,
     "        if (rc != 0) {\n            LOGE(\"[DNS] fallback refresh not started", "        if (false) {\n            LOGE(\"[DNS] fallback refresh not started",
     ("refresh: no thread keeps the first seed and says so",)),
    ("success path returns before installing", SLICE,
     "    } else {\n        LOGW(\"[DNS] source=netsys dnsproxyd", "    } else {\n        return;\n        LOGW(\"[DNS] source=netsys dnsproxyd",
     ('201: both lines logged', '201: netsys servers injected for netid 0 only, empty slot skipped',)),
    # source choice
    ("properties on a handle GetDefaultNet did not fill", SLICE,
     "ret = client.GetConnectionProperties(handle, info);",
     "ret = client.GetConnectionProperties(OHOS::NetManagerStandard::NetHandle(), info);",
     ("permission present: netsys not contacted",)),
    ("no fallback on GetDefaultNet failure", SLICE,
     '"or default network is not ready)", ret);\n        InjectFallbackDns(ret);',
     '"or default network is not ready)", ret);',
     ("201: netsys contacted once",)),
    ("no fallback on GetConnectionProperties failure", SLICE,
     'GetConnectionProperties failed ret=%{public}d", ret);\n        InjectFallbackDns(ret);',
     'GetConnectionProperties failed ret=%{public}d", ret);',
     ("properties failure: netsys servers injected",)),
    ("fallback also on success", SLICE,
     "    InjectDnsToBionic(info, handle.GetNetId());\n}",
     "    InjectDnsToBionic(info, handle.GetNetId());\n    InjectFallbackDns(ret);\n}",
     ("permission present: netsys not contacted",)),
    # the netsys client
    ("timeout per wait, not one deadline", HEADER.name,
     "deadline - std::chrono::steady_clock::now()", "std::chrono::milliseconds(1000)",
     ("both fail (trickled reply): returns within the netsys timeout",)),
    ("deadline 1.5 s", HEADER.name, "constexpr int kNetsysTimeoutMs = 1000;", "constexpr int kNetsysTimeoutMs = 1500;",
     ("both fail (no reply): returns within the netsys timeout",)),
    ("wrong command", HEADER.name, "constexpr uint32_t kNetsysGetConfig = 1;",
     "constexpr uint32_t kNetsysGetConfig = 2;", ("201: request is GET_CONFIG",)),
    ("netId not passed", HEADER.name,
     "kNetsysGetConfig, netId};", "kNetsysGetConfig, 100u};", ("201: request is GET_CONFIG",)),
    ("config.error ignored", HEADER.name, "if (config.error < 0) {", "if (false) {",
     ("both fail (config error)",)),
    ("partial reply accepted", HEADER.name, "        return fail(\"recv\", n < 0 ? errno : ECONNRESET);",
     "        break;", ("both fail (short reply)",)),
    ("empty slots kept", HEADER.name, "        if (length > 0) {", "        if (true) {",
     ('unterminated slot bounded', '201: both lines logged',)),
    ("slot read unbounded", HEADER.name, "strnlen(slot, sizeof(slot))", "std::strlen(slot)",
     ("unterminated slot bounded",)),
    ("no receive wait", HEADER.name,
     "            if (const int error = wait(POLLIN)) {\n                return fail(\"recv\", error);\n            }\n", "",
     ("both fail (no reply): returns within the netsys timeout",)),
]


def compile_fixture(cxx, work, socket_dir):
    """Two builds: the main cases (refresher interval far beyond the run) and the refresh scenario (200 ms)."""
    runs = []
    sock = str(Path(socket_dir) / "dnsproxyd")
    builds = (("main", ["-DOH_DNS_FALLBACK_REFRESH_MS=600000"], ["main"]),
              ("refresh", ["-DOH_DNS_FALLBACK_REFRESH_MS=200"], REFRESH_SCENARIOS),
              ("nothread", ["-DOH_DNS_FALLBACK_REFRESH_MS=200", "-DOH_DNS_PTHREAD_CREATE=FailingPthreadCreate"],
               ["refresh-nothread"]))
    for build, flags, modes in builds:
        binary = work / ("test-" + build)
        subprocess.run([cxx, "-std=c++17", "-pthread"] + flags + ["-I", str(work), str(TEST.with_suffix(".cpp")),
                        "-o", str(binary)], check=True)
        runs += [[str(binary), sock, mode] for mode in modes]
    return runs


NO_DTOR = re.compile(r"^(?:static\s+)?(?:const\s+)?std::(?:vector|string|mutex|map|set|list|unordered_map)\b[^;&*()]*?\s+g_\w+\s*[;={]",
                     re.M)


def lint_slice(work):
    """The fallback runs a detached thread for the process's life: no namespace-scope object in its slice may have
    a destructor that runs at exit while the thread still uses it (Copilot #255 r2-2).  Heap objects never freed
    (`T& g_x = *new T()`) are fine.  Not a behaviour test (an exit-time race is not reproducible on demand)."""
    hits = NO_DTOR.findall((work / SLICE).read_text())
    if hits:
        return subprocess.CompletedProcess([], 1, "", "FAIL no namespace-scope object with a destructor in the fallback "
                                                     "slice: %s\n" % hits)
    return None


def run_fixture(runs, timeout=120, work=None):
    """Runs the slice lint, then the builds in order; returns the first failing result, else the last one."""
    if work is not None:
        bad = lint_slice(work)
        if bad is not None:
            return bad
    for argv in runs:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        print(result.stdout, end="")
        if result.returncode != 0:
            return result
    return result


def check_mutations(cxx, work, socket_dir, sources):
    for name, filename, before, after, failures in MUTATIONS:
        original = sources[filename]
        if original.count(before) != 1:
            raise ValueError(f"{name}: expected one mutation site in {filename}")
        path = work / filename
        path.write_text(original.replace(before, after))
        try:
            result = run_fixture(compile_fixture(cxx, work, socket_dir), work=work)
        finally:
            path.write_text(original)
        failure = result.stderr.strip()
        # Killed = one of the mutant's named checks fails (rc 1, "FAIL <check>").  A named check is the one aimed at
        # the mutant, or one that fails earlier in run order on the same defect; a crash, a compile error, a pass or
        # any other check is not a kill.
        if result.returncode != 1 or not failure.startswith(tuple(f"FAIL {label}" for label in failures)):
            raise RuntimeError(f"{name}: expected fixture assertion {failures}, got {result}")
        print(f"REJECTED {name} ({failure})")
    print(f"REJECTED {len(MUTATIONS)}/{len(MUTATIONS)} mutations")


def fixture_sources():
    """the fixture's sources: the fallback slice of oh_net_conn_client.cpp, the DNS-source header and the filter"""
    source = (JNI / "oh_net_conn_client.cpp").read_text()
    start = source.index(START) + 1
    sync = source.index(END, start)
    end = source.index("\n}\n", sync) + 3
    return {SLICE: source[start:end], HEADER.name: HEADER.read_text(), FILTER.name: FILTER.read_text()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-cxx", action="store_true")
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    if args.selftest_mutations and mutanchors.only():   # T194: each anchor in sources[filename], as check_mutations
        sources = fixture_sources()
        for name, filename, before, after, failures in MUTATIONS:
            mutanchors.check(name, sources[filename], before)
        mutanchors.done(len(MUTATIONS))
    cxx = shutil.which("clang++") or shutil.which("g++")
    if not cxx:
        print(("FAIL" if args.require_cxx else "SKIP") + " host_dns_fallback_test (no C++ compiler)")
        return 3 if args.require_cxx else 0

    sources = fixture_sources()
    # sun_path is 104 bytes on Darwin, so the socket lives in a short /tmp dir, not the build dir.
    with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory(prefix="ohdns", dir="/tmp") as sock:
        work = Path(temp)
        for name, text in sources.items():
            (work / name).write_text(text)
        result = run_fixture(compile_fixture(cxx, work, sock), work=work)
        if result.returncode != 0:
            print(result.stderr, end="")
            print("FAIL host_dns_fallback_test")
            return 1
        if args.selftest_mutations:
            check_mutations(cxx, work, sock, sources)
    print("PASS host_dns_fallback_test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
