#!/usr/bin/env python3
"""Compile the DNS filter and production injector against a recording host resolver.

Use --require-cxx to fail with rc 3 if there is no host compiler, and
--selftest-mutations to exercise each filter regression independently.
Scope acceptance is measured with the host libc. macOS can accept interface
names that bionic rejects, and those rejection cases are reported as skipped.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

TEST = Path(__file__).resolve()
JNI = TEST.parents[2] / "src/framework/app-bridge/connectivity/jni"
HEADER = JNI / "dns_server_filter.h"


def compile_fixture(cxx, work):
    binary = work / "test"
    subprocess.run([cxx, "-std=c++17", "-I", str(work), str(TEST.with_suffix(".cpp")),
                    "-o", str(binary)], check=True)
    return binary


def check_mutations(cxx, work, header, injector):
    fixture = "inject_dns.inc"
    sources = {HEADER.name: header, fixture: injector}
    # The consumer oracle can reject a bad retained literal before the case's
    # list comparison. Darwin accepts the empty zone that glibc may reject.
    mutations = [
        ("nonempty-only", HEADER.name, "!candidate.usableScope || !IsNumericDnsServer(candidate.address)",
         "candidate.address.empty()", ("retained '*' getaddrinfo", "placeholder beside valid IPv4")),
        ("no MAXNS cap", HEADER.name, "result.kept.size() >= kBionicMaxNs", "false",
         ("resolver accepts at most four servers",)),
        ("allow unspecified IPv4", HEADER.name, "v4.s_addr != INADDR_ANY", "true", ("unspecified IPv4",)),
        ("allow unspecified IPv6", HEADER.name, "!IN6_IS_ADDR_UNSPECIFIED(&v6)", "true", ("unspecified IPv6",)),
        ("scope always usable", fixture, "if (zone == std::string::npos)", "if (true)",
         ("empty scope rejected", "retained 'fe80::1%' getaddrinfo")),
        ("skip scope getaddrinfo", fixture, "addrinfo hints{};", "return true;\n    addrinfo hints{};",
         ("retained 'fe80::1%1%2' getaddrinfo", "retained 'fe80::1%nosuchif0' getaddrinfo",
          "retained '2001:db8::1%lo' getaddrinfo", "locally rejected scope dropped")),
        ("pass whole scope to inet_pton", HEADER.name, "address.substr(0, zone).c_str()", "address.c_str()",
         ("IPv6 zone preserved", "inet_pton parses only the IPv6 component")),
        ("netid 0 failure reported as written", fixture, "    return seeded;", "    return true;",
         ("returns whether netid 0 was written",)),
        ("log truncation at W", fixture, 'LOGI("[DNS] truncated server', 'LOGW("[DNS] truncated server',
         ("overflow logged separately at I",)),
    ]
    for name, filename, before, after, failures in mutations:
        original = sources[filename]
        if original.count(before) != 1:
            raise ValueError(f"{name}: expected one mutation site in {filename}")
        path = work / filename
        path.write_text(original.replace(before, after))
        result = subprocess.run([compile_fixture(cxx, work)], capture_output=True, text=True)
        path.write_text(original)
        failure = result.stderr.strip()
        if result.returncode != 1 or not failure.startswith(tuple(f"FAIL {label}" for label in failures)):
            raise RuntimeError(f"{name}: expected fixture assertion {failures}, got {result}")
        print(f"REJECTED {name} ({failure})")
    print(f"REJECTED {len(mutations)}/{len(mutations)} mutations")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-cxx", action="store_true")
    parser.add_argument("--selftest-mutations", action="store_true")
    args = parser.parse_args()
    cxx = shutil.which("clang++") or shutil.which("g++")
    if not cxx:
        print(("FAIL" if args.require_cxx else "SKIP") + " host_dns_inject_test (no C++ compiler)")
        return 3 if args.require_cxx else 0

    source = (JNI / "oh_net_conn_client.cpp").read_text()
    start = source.index("\nbool HasUsableDnsScope(") + 1
    injector = source.index("\nbool InjectDnsToBionic(", start)
    end = source.index("\n}", injector) + 2
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        injector = source[start:end] + "\n"
        header = HEADER.read_text()
        (work / "inject_dns.inc").write_text(injector)
        (work / HEADER.name).write_text(header)
        subprocess.run([compile_fixture(cxx, work)], check=True)
        if args.selftest_mutations:
            check_mutations(cxx, work, header, injector)
    print("PASS host_dns_inject_test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
