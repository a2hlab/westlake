#!/usr/bin/env python3
"""Host test of T80: the AXML parser (jni/axml_parser.cpp) reads only inside its buffer, refuses a malformed document
with a named log line, and decodes every valid manifest as before -- except strings of 128+ UTF-8 bytes / 32768+
UTF-16 units, which it now decodes in full (the old code truncated their length to the prefix's own type).

The parser and ApkManifestParser::ParseAXML are compiled with the host C++ compiler (CXX, default c++) against small
log / minizip stubs: this head's with AddressSanitizer + UndefinedBehaviorSanitizer (-fno-sanitize-recover=all, so a
report ends the process), main's (MAIN, from git) without, for the comparison.  Design: the T80 DESIGN.md in the GMS
evidence (every read site and its bound).

Covers:
- one named fixture per check (C1..C21, T1 trailing bytes after the last node, N1..N3 namespace / CDATA extensions, R1
  null input, R2 a reused parser, S1/S2 a missing string read as absent), the length fix (L1 UTF-8, L2 UTF-16, L3
  AAPT's truncated UTF-8 length recovered as AOSP stringDecodeAt does) and the bytewise UTF-16 read (A1): the
  expected clean result (setTo -1 / EC_BAD_DOCUMENT / the string absent: the getter returns null) and the check's own
  log line, in a process of its own (a sanitizer report fails only that case);
- every prefix of a synthetic manifest (UTF-16 and UTF-8 pools) and of a real one: parsed fully (every event, every
  attribute getter, every pool string) without a sanitizer report;
- every header, pool, offset, length-prefix, element-extension and attribute field of the synthetic manifests set to
  boundary values (0, 1, 7, 8, 15, 16, 19, 20, 27, 28, 0x7F, 0x80, 0xFF, 0x7FFF, 0x8000, 0xFFFF, 0xFFFFFFFF, size +- 1):
  parsed fully without a sanitizer report;
- the corpus (APK_SET_CORPUS: the 788 member manifests of the 130 op6 trial packages, pinned by SHA256SUMS): every pool
  string as this head decodes it equals an independent decoder here (AOSP's length rules); every member's full dump
  (pool strings, events, names, attributes, resource ids, string and typed values, ParseAXML's result) is identical to
  main's, except members with a long string that main decoded short -- each listed;
  the pinned main reference recognizes all three permission tags directly under the manifest, so the dump still compares permission counts;
Without APK_SET_CORPUS the corpus part is a SKIP (tool/tests/hostreq.py: a skip, not a pass).
--selftest-mutations: the unmutated sources pass every case first; then each MUTATIONS entry (pattern exactly once) is
applied to a copy and is KILLED only when its named case fails while every program built and every fuzz run RAN: it
completed, or a sanitizer report stopped it (a detection, listed on the MUTATION line); a fuzz run that did neither (no
output, a wrong run count, a crash without a report, a timeout) is a harness failure and the mutant is not killed.  A
harness self-test checks that rule with a mutant whose fuzz driver is disabled.
Run: APK_SET_CORPUS=<dir> python3 tool/tests/host_axml_parser_bounds_test.py [--selftest-mutations]
"""
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = "e153c60e4dcd6969e70a14a9edb4ffd403ab3782"   # the base: main before T80
JNI = "src/framework/app-bridge/package-manager/jni"
PARSER = JNI + "/axml_parser.cpp"
CXX = os.environ.get("CXX", "c++")
SAN = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-g", "-O1"]
CORPUS = os.environ.get("APK_SET_CORPUS", "")
CORPUS_SUMS = "d5f8cf9d1b837090f72f668897f5afcd56e7e744a12909a0c6faf02fd5e5b7cc"

LOG_STUB = r'''#pragma once
#include <cstdarg>
#include <cstdio>
#include <string>
#define OH_ADAPTER_DOMAIN_NATIVE 0
inline void host_log(const char *lvl, const char *fmt, ...) {
    std::string f(fmt);
    for (size_t p; (p = f.find("{public}")) != std::string::npos;) f.erase(p, 8);
    for (size_t p; (p = f.find("{private}")) != std::string::npos;) f.erase(p, 9);
    va_list ap; va_start(ap, fmt); std::fprintf(stderr, "[%s] ", lvl); std::vfprintf(stderr, f.c_str(), ap);
    std::fprintf(stderr, "\n"); va_end(ap);
}
#define LOGD(...) host_log("D", __VA_ARGS__)
#define LOGI(...) host_log("I", __VA_ARGS__)
#define LOGW(...) host_log("W", __VA_ARGS__)
#define LOGE(...) host_log("E", __VA_ARGS__)
'''
UNZIP_STUB = r'''#pragma once
typedef void *unzFile;
#define UNZ_OK 0
typedef struct { unsigned long uncompressed_size; } unz_file_info;
inline unzFile unzOpen(const char *) { return nullptr; }
inline int unzLocateFile(unzFile, const char *, int) { return -1; }
inline int unzGetCurrentFileInfo(unzFile, unz_file_info *, char *, unsigned long, void *, unsigned long, char *, unsigned long) { return -1; }
inline int unzOpenCurrentFile(unzFile) { return -1; }
inline int unzReadCurrentFile(unzFile, void *, unsigned) { return -1; }
inline int unzCloseCurrentFile(unzFile) { return 0; }
inline int unzClose(unzFile) { return 0; }
'''

# driver:  dump FILE...         full dump per file (pool strings, events, attributes, ParseAXML) -> stdout
#          walk FILE            one full walk, its outcome -> stdout (named cases)
#          prefixes FILE        every prefix of FILE, each in a buffer of exactly that size, walked fully
#          corrupt FILE < lines "offset width value": each patch walked fully
# every buffer is a heap vector of exactly the document's size, so a read past it is an ASan report
DRIVER = r'''#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>
#include <string>
#include <vector>
#define private public
#include "axml_parser.h"
#include "apk_manifest_parser.h"
#undef private
using namespace oh_adapter;
static std::string hex(const std::string &s) {
    static const char *h = "0123456789abcdef"; std::string o;
    for (unsigned char c : s) { o += h[c >> 4]; o += h[c & 15]; }
    return o;
}
static std::vector<uint8_t> load(const char *f) {
    std::ifstream in(f, std::ios::binary);
    return std::vector<uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}
// every public read of the parser over the whole document; the outcome as text
static std::string walk_on(AxmlParser &p, const std::vector<uint8_t> &doc, bool strings) {
    std::ostringstream o;
    const int rc = p.setTo(doc.data(), doc.size());
    o << "SETTO " << rc << "\n";
    if (rc != 0) return o.str();
    if (strings) for (size_t i = 0; i < p.stringOffsets_.size(); i++) o << "STR " << i << " " << hex(p.getString((int32_t)i)) << "\n";
    for (int n = 0; n < 100000; n++) {
        const AxmlParser::EventCode ev = p.next();
        if (ev == AxmlParser::EC_END_DOCUMENT || ev == AxmlParser::EC_BAD_DOCUMENT) {
            o << (ev == AxmlParser::EC_END_DOCUMENT ? "END\n" : "BAD\n");
            break;
        }
        size_t len = 0;
        const char *name = p.getElementName(&len);
        o << (ev == AxmlParser::EC_START_TAG ? "START " : "END_TAG ") << (name ? hex(std::string(name, len)) : "-") << "\n";
        if (ev != AxmlParser::EC_START_TAG) continue;
        for (size_t i = 0; i < p.getAttributeCount(); i++) {
            size_t nl = 0, vl = 0;
            const char *an = p.getAttributeName(i, &nl);
            const char *sv = p.getAttributeStringValue(i, &vl);
            ResValue v{};
            const int vr = p.getAttributeValue(i, &v);
            o << "  ATTR " << (an ? hex(std::string(an, nl)) : "-") << " id=" << p.getAttributeNameResID(i)
              << " str=" << (sv ? hex(std::string(sv, vl)) : "-") << " val=" << vr << "/" << int(v.dataType) << "/" << v.data << "\n";
        }
    }
    return o.str();
}
static std::string walk(const std::vector<uint8_t> &doc, bool strings) {
    AxmlParser p;
    return walk_on(p, doc, strings);
}
int main(int argc, char **argv) {
    const std::string mode = argv[1];
    if (mode == "null") {   // setTo(nullptr, 64): refused before any read
        AxmlParser p;
        std::printf("SETTO %d\n%s\nDONE\n", p.setTo(nullptr, 64), p.next() == AxmlParser::EC_BAD_DOCUMENT ? "BAD" : "NOT-BAD");
        return 0;
    }
    if (mode == "reuse") {   // one parser: A (one event), a failed setTo, A freed, then B
        AxmlParser p;
        std::vector<uint8_t> *a = new std::vector<uint8_t>(load(argv[2]));
        std::printf("A SETTO %d first=%d\n", p.setTo(a->data(), a->size()), int(p.next()));
        const std::vector<uint8_t> tiny(4, 0);
        const int rc = p.setTo(tiny.data(), tiny.size());
        const int ev = int(p.next());
        std::printf("AFTER-FAIL setTo=%d next=%s strings=%zu\n", rc, ev == AxmlParser::EC_BAD_DOCUMENT ? "BAD" : "NOT-BAD",
                    p.stringOffsets_.size());
        delete a;
        std::printf("%sDONE\n", walk_on(p, load(argv[3]), true).c_str());
        return 0;
    }
    if (mode == "dump") {
        for (int i = 2; i < argc; i++) {
            const std::vector<uint8_t> d = load(argv[i]);
            std::vector<uint8_t> buf(d);   // ParseAXML on its own exact copy
            ApkManifestParser::ManifestData md;
            const bool ok = ApkManifestParser::ParseAXML(buf.data(), buf.size(), md);
            std::printf("FILE %s\n%sPARSE %d pkg=%s ver=%s acts=%zu perms=%zu\n", argv[i], walk(d, true).c_str(), ok ? 1 : 0,
                        hex(md.packageName).c_str(), hex(md.versionName).c_str(), md.activities.size(), md.usesPermissions.size());
            std::fflush(stdout);
        }
        std::printf("DONE\n");
        return 0;
    }
    const std::vector<uint8_t> d = load(argv[2]);
    if (mode == "walk") {
        std::printf("%sDONE\n", walk(d, true).c_str());
        return 0;
    }
    long ok = 0, bad = 0, n = 0;
    auto run = [&](const std::vector<uint8_t> &b) {
        const std::string r = walk(b, true);
        n++;
        if (r.find("SETTO -1") != std::string::npos || r.find("BAD\n") != std::string::npos) bad++; else ok++;
    };
    if (mode == "prefixes") {
        for (size_t k = 0; k <= d.size(); k++) run(std::vector<uint8_t>(d.begin(), d.begin() + k));
    } else if (mode == "corrupt") {
        unsigned long off, width; unsigned long long val;
        while (std::cin >> off >> width >> val) {
            std::vector<uint8_t> b(d);
            for (unsigned long w = 0; w < width && off + w < b.size(); w++) b[off + w] = uint8_t(val >> (8 * w));
            run(b);
        }
    }
    std::printf("RUNS %ld ok=%ld refused=%ld\nDONE\n", n, ok, bad);
    return 0;
}
'''

ANDROID = "http://schemas.android.com/apk/res/android"
RES = {"name": 0x01010003, "label": 0x01010001, "versionCode": 0x0101021B, "versionName": 0x0101021C}


def enc_len16(n):
    return struct.pack("<H", n) if n <= 0x7FFF else struct.pack("<HH", 0x8000 | (n >> 16), n & 0xFFFF)


def enc_len8(n):
    n &= 0x7FFF   # AAPT truncates a length over 0x7FFF to its low 15 bits (AOSP ResStringPool::stringDecodeAt)
    return bytes([n]) if n <= 0x7F else bytes([0x80 | (n >> 8), n & 0xFF])


def axml(package, children, mattrs_extra=(), utf8=False, pool_pad=0, rmap_first=False):
    """Binary AndroidManifest.xml (a synthetic TEST artifact): <manifest package versionCode ...extra> with children
    (element, [(attr, str|int, value)], [grandchildren]); a RES attribute is android-namespaced and resource-mapped,
    "plain:<name>" has no namespace.  Lengths use AOSP's long forms when needed.  pool_pad shifts the pool's string
    data by that many bytes (an odd value gives an unaligned UTF-16 pool); rmap_first puts the resource map before the
    pool, so the pool is followed by the first XML node (whose first byte is 0x00)."""
    strings, ids = [], {}

    def s(x, key=None):
        k = key or x
        if k not in ids:
            ids[k] = len(strings)
            strings.append(x)
        return ids[k]
    for n in RES:
        s(n)
    for x in ("android", ANDROID, "manifest", package):
        s(x)

    def walk(ch):
        for el, attrs, sub in ch:
            s(el)
            for a, kind, v in attrs:
                s(a[6:] if a.startswith("plain:") else a, a)
                if kind == "str":
                    s(v)
            walk(sub)
    mattrs = [("versionCode", "int", "7"), ("plain:package", "str", package)] + list(mattrs_extra)
    walk([("manifest", mattrs, [])])
    walk(children)
    if utf8:
        ent = []
        for x in strings:
            e = x.encode("utf-8", "surrogateescape")
            ent.append(enc_len8(len(x.encode("utf-16le", "surrogatepass")) // 2) + enc_len8(len(e)) + e + b"\0")
    else:
        ent = []
        for x in strings:
            e = x.encode("utf-16le", "surrogatepass")
            ent.append(enc_len16(len(e) // 2) + e + b"\0\0")
    data = b"\0" * pool_pad + b"".join(ent)
    offs, o = [], pool_pad
    for e in ent:
        offs.append(o)
        o += len(e)
    data += b"\0" * ((4 - len(data) % 4) % 4)
    start = 28 + 4 * len(strings)
    pool = struct.pack("<HHIIIIII", 0x0001, 28, start + len(data), len(strings), 0, 0x100 if utf8 else 0, start, 0) + \
        b"".join(struct.pack("<I", x) for x in offs) + data
    rmap = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(RES)) + b"".join(struct.pack("<I", RES[n]) for n in RES)

    def node(t, body):
        return struct.pack("<HHIII", t, 16, 16 + len(body), 1, 0xFFFFFFFF) + body

    def start_el(name, attrs):
        a = b""
        for an, kind, v in attrs:
            ns, nm = (ids[ANDROID] if an in RES else 0xFFFFFFFF), ids[an]
            if kind == "int":
                a += struct.pack("<IIIHBBI", ns, nm, 0xFFFFFFFF, 8, 0, 0x10, int(v))
            else:
                a += struct.pack("<IIIHBBI", ns, nm, ids[v], 8, 0, 0x03, ids[v])
        return node(0x0102, struct.pack("<IIHHHHHH", 0xFFFFFFFF, ids[name], 20, 20, len(attrs), 0, 0, 0) + a)

    def end_el(name):
        return node(0x0103, struct.pack("<II", 0xFFFFFFFF, ids[name]))

    def emit(ch):
        b = b""
        for el, attrs, sub in ch:
            b += start_el(el, attrs) + emit(sub) + end_el(el)
        return b
    ns = struct.pack("<II", ids["android"], ids[ANDROID])
    body = (rmap + pool if rmap_first else pool + rmap) + node(0x0100, ns) + start_el("manifest", mattrs) + emit(children) + end_el("manifest") + node(0x0101, ns)
    return bytearray(struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body)


APP = [("application", [("label", "str", "App")], [("activity", [("name", "str", ".Main")], [])])]


def chunks(b):
    """(offset, type, header size, size) of every chunk after the top header, walked as the parser does."""
    out, q = [], struct.unpack_from("<H", b, 2)[0]
    end = min(len(b), struct.unpack_from("<I", b, 4)[0])
    while q + 8 <= end:
        t, h, n = struct.unpack_from("<HHI", b, q)
        out.append((q, t, h, n))
        if n < 8:
            break
        q += n
    return out


def fields(b):
    """(offset, width) of every field the parser reads, in a well-formed synthetic document."""
    f = [(0, 2), (2, 2), (4, 4)]
    for q, t, h, n in chunks(b):
        f += [(q, 2), (q + 2, 2), (q + 4, 4)]
        if t == 0x0001:
            count, flags, start = struct.unpack_from("<I", b, q + 8)[0], struct.unpack_from("<I", b, q + 16)[0], struct.unpack_from("<I", b, q + 20)[0]
            f += [(q + 8, 4), (q + 16, 4), (q + 20, 4)]
            for i in range(count):
                f.append((q + h + 4 * i, 4))
                off = struct.unpack_from("<I", b, q + h + 4 * i)[0]
                f += [(q + start + off, 1), (q + start + off + 1, 1), (q + start + off, 2), (q + start + off + 2, 2)]
        elif t in (0x0102, 0x0103):
            f += [(q + 8, 4), (q + 12, 4), (q + h, 4), (q + h + 4, 4)]
            if t == 0x0102:
                astart, asize, acount = struct.unpack_from("<HHH", b, q + h + 8)
                f += [(q + h + 8, 2), (q + h + 10, 2), (q + h + 12, 2)]
                for i in range(acount):
                    a = q + h + astart + i * asize
                    f += [(a, 4), (a + 4, 4), (a + 8, 4), (a + 12, 2), (a + 15, 1), (a + 16, 4)]
    return sorted(set(x for x in f if x[0] + x[1] <= len(b)))


def boundary_values(size):
    return [0, 1, 7, 8, 15, 16, 19, 20, 27, 28, 0x7F, 0x80, 0xFF, 0x7FFF, 0x8000, 0xFFFF, 0xFFFFFFFF, size - 1, size, size + 1]


def ref_strings(b):
    """Every pool string decoded independently (AOSP ResStringPool rules; UTF-16 -> UTF-8 as the parser converts it,
    a lone surrogate as three bytes); None for a document this decoder cannot read."""
    try:
        for q, t, h, n in chunks(b):
            if t != 0x0001:
                continue
            count, _, flags, start = struct.unpack_from("<IIII", b, q + 8)
            out = []
            for i in range(count):
                p = q + start + struct.unpack_from("<I", b, q + h + 4 * i)[0]
                if flags & 0x100:
                    for _ in range(2):
                        v = b[p]
                        p += 1
                        if v & 0x80:
                            v = ((v & 0x7F) << 8) | b[p]
                            p += 1
                    # AOSP stringAt + stringDecodeAt: the payload must start inside the pool; the actual length is the
                    # first of v, v | 1 << 15, v | 2 << 15, ... whose byte is the NUL; none: the string is missing
                    pend, e, k = q + n, v, 0
                    while p + e < pend and b[p + e] != 0:
                        k += 1
                        e = (k << 15) | v
                    out.append(bytes(b[p:p + e]) if p + e < pend else b"")
                else:
                    v = struct.unpack_from("<H", b, p)[0]
                    p += 2
                    if v & 0x8000:
                        v = ((v & 0x7FFF) << 16) | struct.unpack_from("<H", b, p)[0]
                        p += 2
                    units = struct.unpack_from("<%dH" % v, b, p)
                    s, k = bytearray(), 0
                    while k < len(units):
                        c = units[k]
                        if 0xD800 <= c <= 0xDBFF and k + 1 < len(units) and 0xDC00 <= units[k + 1] <= 0xDFFF:
                            c = 0x10000 + ((c - 0xD800) << 10 | (units[k + 1] - 0xDC00))
                            k += 1
                        s += chr(c).encode("utf-8", "surrogatepass")
                        k += 1
                    out.append(bytes(s))
            return out
    except (struct.error, IndexError):
        return None
    return []


def setfield(b, off, width, val):
    b = bytearray(b)
    for w in range(width):
        b[off + w] = (val >> (8 * w)) & 0xFF
    return b


def pool_off(b):
    return next(q for q, t, h, n in chunks(b) if t == 0x0001)


def node_off(b, t, k=0):
    return [q for q, tt, h, n in chunks(b) if tt == t][k]


def cases():
    """(name, document bytes, expected: ("SETTO" | "BAD" | "OK"), log text that must appear, extra check on the walk)"""
    base = axml("p.a", APP, [("versionName", "str", "1.0")])
    b8 = axml("p.a", APP, [("versionName", "str", "1.0")], utf8=True)
    P = pool_off(base)
    S = node_off(base, 0x0102)
    E = node_off(base, 0x0103)
    size = len(base)
    out = []

    def c(name, doc, want, log, extra=None):
        out.append((name, doc if isinstance(doc, tuple) else bytes(doc), want, log, extra))
    c("C1 top header size past the top size", setfield(base, 2, 2, 0xFFFF), "SETTO", "AXML top header size")
    # AOSP ResXMLTree::init has no minimum top header size: 0 is not refused for its size; the first chunk is then the
    # top chunk itself, whose header size (0) the chunk check refuses
    c("C1b top header size 0 not refused for its size (AOSP init: headerSize <= size only)", setfield(base, 2, 2, 0), "SETTO",
      "AXML chunk header size: 0 at offset 0")
    c("C2 top size below 8", setfield(base, 4, 4, 4), "SETTO", "AXML top size")
    c("C3 chunk header size past the chunk (resource map)", setfield(base, node_off(base, 0x0180) + 2, 2, 0xFFFF), "SETTO",
      "AXML chunk header size")
    c("C4 chunk size past the document", setfield(base, P + 4, 4, size), "SETTO", "AXML chunk size")
    c("C5 string pool header below 28", setfield(base, P + 2, 2, 8), "SETTO", "AXML string pool header size")
    c("C6 string count past the pool", setfield(base, P + 8, 4, 0x40000000), "SETTO", "AXML string pool count")
    c("C7 strings start past the pool", setfield(base, P + 20, 4, 0x7FFFFFF0), "SETTO", "AXML string pool start")
    c("C8 node header size past the chunk", setfield(base, S + 2, 2, 0xFFFF), "BAD", "AXML node header size")
    # C9: the manifest start element shrunk to its 16-byte header + 8 bytes, the rest of the document dropped
    d9 = setfield(setfield(base, S + 4, 4, 24), 4, 4, S + 24)[:S + 24]
    c("C9 start element extension below 20 bytes", d9, "BAD", "AXML start element extension")
    c("C10 attribute size below 20", setfield(base, S + 16 + 10, 2, 4), "BAD", "AXML attribute size")
    # AOSP 17 validateNode refuses attributeSize < 20 with no attributes too (ResourceTypes.cpp:2036-2039)
    M = node_off(base, 0x0102, 1)   # <application>, whose one attribute is dropped: attributeCount 0
    d10b = setfield(setfield(setfield(setfield(base, M + 16 + 10, 2, 0), M + 16 + 12, 2, 0), M + 4, 4, 16 + 20), 4, 4, size - 20)
    d10b = d10b[:M + 36] + d10b[M + 56:]
    c("C10b attribute size 0 with no attributes refused, as AOSP 17 validateNode does", d10b, "BAD", "AXML attribute size: 0 < 20")
    c("C11 attributes past the element", setfield(base, S + 16 + 12, 2, 0xFFFF), "BAD", "AXML attributes")
    d12 = setfield(setfield(base, E + 4, 4, 20), 4, 4, E + 20)[:E + 20]
    c("C12 end element extension below 8 bytes", d12, "BAD", "AXML end element extension")
    # strings: the last pool string's offset moved into the pool's last bytes, those bytes set so that one length check
    # decides; the pool is followed by an XML node (rmap_first), so a read past it finds 0x00 0x01, not a large length
    def pool(d):
        q = pool_off(d)
        cnt = struct.unpack_from("<I", d, q + 8)[0]
        return q, cnt, struct.unpack_from("<I", d, q + 4)[0], struct.unpack_from("<I", d, q + 20)[0], q + 28 + 4 * (cnt - 1)

    def at_end(d, back, vals):
        """d with its last string at the pool's last `back` bytes, those bytes = vals"""
        q, cnt, plen, pstart, last = pool(d)
        d = setfield(d, last, 4, plen - pstart - back)
        for k, v in enumerate(vals):
            d = setfield(d, q + plen - back + k, 1, v)
        return d, cnt - 1
    u8 = axml("p.a", APP, [("versionName", "str", "1.0")], utf8=True, rmap_first=True)
    u16 = axml("p.a", APP, [("versionName", "str", "1.0")], rmap_first=True)
    d, i = at_end(u8, 1, [0x05])
    c("C13 UTF-8 second length prefix missing", d, "OK", "AXML string length: #%d's UTF-8" % i)
    d, i = at_end(u8, 2, [0x05, 0x80])
    c("C13b UTF-8 two-byte length prefix cut short", d, "OK", "AXML string length: #%d's UTF-8" % i)
    q8, cnt8, plen8, pstart8, last8 = pool(b8)
    c("C14 UTF-8 payload past the pool", setfield(b8, q8 + pstart8 + struct.unpack_from("<I", b8, last8)[0] + 1, 1, 0x7F),
      "OK", "AXML string payload: #%d's 127 UTF-8 bytes" % (cnt8 - 1))
    d, i = at_end(u16, 1, [0x05])
    c("C15 UTF-16 length prefix cut short", d, "OK", "AXML string length: #%d's UTF-16" % i)
    d, i = at_end(u16, 2, [0x00, 0x80])
    c("C15b UTF-16 four-byte length prefix cut short", d, "OK", "AXML string length: #%d's UTF-16" % i)
    # C17 / C18: the string's terminator overwritten (AOSP stringAt: "string #%d is not null-terminated")
    o8 = struct.unpack_from("<I", b8, last8)[0]
    l8 = b8[q8 + pstart8 + o8 + 1]
    c("C17 UTF-8 string without its NUL terminator", setfield(b8, q8 + pstart8 + o8 + 2 + l8, 1, 0x58), "OK",
      "AXML string terminator: #%d's UTF-8" % (cnt8 - 1))
    q, cnt, plen, pstart, last = pool(base)
    o16 = struct.unpack_from("<I", base, last)[0]
    n16 = struct.unpack_from("<H", base, q + pstart + o16)[0]
    c("C18 UTF-16 string without its NUL terminator", setfield(base, q + pstart + o16 + 2 + 2 * n16, 2, 0x58), "OK",
      "AXML string terminator: #%d's UTF-16" % (cnt - 1))
    c("C16 UTF-16 payload past the pool", setfield(base, q + pstart + struct.unpack_from("<I", base, last)[0], 2, 0x7FFF),
      "OK", "AXML string payload: #%d's 32767 UTF-16 units" % (cnt - 1))
    long8 = "x" * 300
    c("L1 a 300-byte UTF-8 string decoded in full", axml("p.a", APP, [("versionName", "str", long8)], utf8=True), "OK", None,
      ("str", long8.encode()))
    long16 = "y" * 70000   # main kept 70000 & 0xFFFF = 4464 units
    c("L2 a 70000-unit UTF-16 string decoded in full", axml("p.a", APP, [("versionName", "str", long16)]), "OK", None,
      ("str", long16.encode()))
    long8b = "z" * 40000   # AAPT writes 40000 & 0x7FFF = 7232; AOSP recovers 7232 | 1 << 15
    c("L3 a 40000-byte UTF-8 string with AAPT's truncated length decoded in full",
      axml("p.a", APP, [("versionName", "str", long8b)], utf8=True), "OK", "is truncated (actual length is 40000)",
      ("str", long8b.encode()))
    c("T1 a byte after the last node", setfield(base, 4, 4, size + 1) + b"\0", "BAD", "AXML trailing bytes")
    # round 1 of review (#256): AOSP ResourceTypes.cpp rules the parser did not apply yet
    def cut(d, off, n):   # n bytes removed at off, the top size follows
        d = bytearray(d[:off] + d[off + n:])
        return setfield(d, 4, 4, struct.unpack_from("<I", d, 4)[0] - n)

    def ins(d, off, x):   # x inserted at off, the top size follows
        d = bytearray(d[:off] + x + d[off:])
        return setfield(d, 4, 4, struct.unpack_from("<I", d, 4)[0] + len(x))
    NS = node_off(base, 0x0100)
    after_s = S + struct.unpack_from("<I", base, S + 4)[0]   # the first node after the manifest start element
    c("N1 namespace node extension below 8 bytes", cut(setfield(base, NS + 4, 4, 16), NS + 16, 8), "BAD",
      "AXML namespace extension: 0 bytes < 8")
    cdata = lambda ext: struct.pack("<HHIII", 0x0104, 16, 16 + len(ext), 1, 0xFFFFFFFF) + ext
    c("N2 CDATA node extension below 12 bytes", ins(base, after_s, cdata(b"\xff" * 4 + b"\0" * 4)), "BAD",
      "AXML CDATA extension: 8 bytes < 12")
    c("N3 a CDATA node with its 12-byte extension skipped", ins(base, after_s, cdata(b"\xff" * 4 + struct.pack("<HBBI", 8, 0, 3, 0))),
      "OK", None)
    c("C7b strings start in the pool's last 2 bytes", setfield(base, P + 20, 4, struct.unpack_from("<I", base, P + 4)[0] - 2),
      "SETTO", "AXML string pool start")
    R = node_off(base, 0x0180)
    c("C19 chunk header size not on a 4-byte boundary (resource map)", setfield(base, R + 2, 2, 10), "SETTO", "AXML chunk alignment")
    c("C20 node header size not on a 4-byte boundary", setfield(base, S + 2, 2, 18), "BAD", "AXML node alignment")
    c("C21 an unknown node type with a header below 16", ins(base, after_s, struct.pack("<HHI", 0x0777, 8, 16) + b"\0" * 8), "BAD",
      "AXML node header size: 8")
    c("R1 setTo(nullptr, 64) refused before any read", ("null",), "SETTO", "AXML buffer: null")
    nopool = cut(base, P, struct.unpack_from("<I", base, P + 4)[0])
    c("R2 a reused parser keeps nothing of the previous document", ("reuse", base, nopool), "OK", "AXML buffer: too small",
      ("has", "AFTER-FAIL setTo=-1 next=BAD strings=0\nSETTO 0\nSTART -\n"))
    c("S1 an element name outside the pool reads as absent (null)", setfield(base, S + 16 + 4, 4, 0x7FFFFFFF), "OK", None,
      ("has", "\nSTART -\n"))
    c("S2 an unterminated attribute string reads as absent (null)", setfield(b8, q8 + pstart8 + o8 + 2 + l8, 1, 0x58), "OK",
      "AXML string terminator: #%d's UTF-8" % (cnt8 - 1), ("has", "  ATTR %s id=%d str=- " % (b"name".hex(), RES["name"])))
    c("A1 an unaligned UTF-16 pool read without a misaligned access", axml("p.a", APP, [("versionName", "str", "ok-1.0")], pool_pad=1),
      "OK", None, ("str", b"ok-1.0"))
    return out


def corpus_files(corpus):
    if not corpus:
        return []
    c = Path(corpus)
    try:
        raw = (c / "SHA256SUMS").read_bytes()
        if hashlib.sha256(raw).hexdigest() != CORPUS_SUMS:
            print("CORPUS SHA256SUMS is not the pinned %s" % CORPUS_SUMS[:12])
            return []
        sums = {l[66:].lstrip("./"): l[:64] for l in raw.decode().splitlines() if len(l) > 66}
        rows = [l.split("\t") for l in (c / "index.tsv").read_text().splitlines()[1:]]
        files = [r[2] for r in rows]
        if len(set(files)) != len(files) or set(files) != {f for f in sums if f.endswith(".axml")}:
            return []
        for f in ["index.tsv"] + files:
            if sums.get(f) != hashlib.sha256((c / f).read_bytes()).hexdigest():
                return []
    except (OSError, IndexError):
        return []
    return [str(c / f) for f in files]


def compile_(res, label, cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        print(r.stderr[-3000:])
        res["compile %s" % label] = False
        return False
    return True


def build(res, td, label, jni, san):
    stubs = td / "stubs"
    inc = ["-I", str(stubs), "-I", str(jni)]
    base = [CXX, "-std=c++17", "-w"] + (SAN if san else ["-O1"])
    objs, jobs = [], []
    for src, extra in [(td / "driver.cpp", []), (jni / "axml_parser.cpp", []), (jni / "apk_manifest_parser.cpp", [])]:
        o = td / ("%s_%s.o" % (label, src.stem))
        jobs.append(("%s %s" % (label, src.name), base + ["-c"] + inc + extra + [str(src), "-o", str(o)]))
        objs.append(str(o))
    with ThreadPoolExecutor(max_workers=3) as ex:
        ok = all(list(ex.map(lambda j: compile_(res, j[0], j[1]), jobs)))
    exe = td / ("drv_" + label)
    if ok and compile_(res, label + " link", base + objs + ["-o", str(exe)]):
        return exe
    res["%s built" % label] = False
    return None


SAN_REPORT = re.compile(r"ERROR: AddressSanitizer|runtime error:|SUMMARY: \w+Sanitizer")


def fuzz_result(res, key, r, complete, good=True):
    """RAN: the fuzz run happened -- it completed (every run, DONE), or a sanitizer report stopped it (a detection);
    CLEAN: it completed without a report and its result is right (good).  A mutant's kill needs every RAN, never CLEAN
    (harness_ok)."""
    san = r is not None and r.returncode != 0 and bool(SAN_REPORT.search(r.stderr))
    res["RAN " + key] = bool(complete) or san
    res["CLEAN " + key] = bool(complete) and bool(good) and not san
    return "sanitizer report" if san else "complete" if complete else "harness failure"


def sub(cmd, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, **kw)
    except subprocess.TimeoutExpired:
        return None


def run(tree, corpus, main_drv, driver=DRIVER):
    res, fuzz = {}, []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "stubs/hilog").mkdir(parents=True)
        (td / "stubs/oh_adapter_log.h").write_text(LOG_STUB)
        (td / "stubs/hilog/log.h").write_text("#pragma once\n")
        (td / "stubs/unzip.h").write_text(UNZIP_STUB)
        (td / "driver.cpp").write_text(driver)
        drv = build(res, td, "head", tree / JNI, True)
        if drv is None:
            return res
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=0", UBSAN_OPTIONS="print_stacktrace=1")

        # -- named cases, one process each --
        for k, (name, doc, want, log, extra) in enumerate(cases()):
            mode, docs = (doc[0], doc[1:]) if isinstance(doc, tuple) else ("walk", (doc,))
            fs = []
            for j, d in enumerate(docs):
                fs.append(td / ("c%d_%d.axml" % (k, j)))
                fs[-1].write_bytes(bytes(d))
            r = subprocess.run([str(drv), mode] + [str(f) for f in fs], capture_output=True, text=True, timeout=120, env=env)
            out = r.stdout
            done = r.returncode == 0 and out.endswith("DONE\n")
            got = "SETTO" if "SETTO -1" in out else "BAD" if "\nBAD\n" in out else "OK" if "\nEND\n" in out else "?"
            ok = done and got == want and (log is None or log in r.stderr) and \
                (log is not None or "[E] AXML" not in r.stderr)
            if extra and ok and extra[0] == "str":
                ok = (" " + extra[1].hex() + "\n") in out   # a pool string line "STR <i> <hex>" with the whole string
            elif extra and ok:
                ok = extra[1] in out
            res["CASE " + name] = ok
            if not ok:
                print("CASE", name, "rc", r.returncode, "got", got, out[-300:], r.stderr[-800:])

        # -- every prefix and every field at boundary values, sanitized --
        syn = [("UTF-16", axml("p.a", APP, [("versionName", "str", "1.0")])),
               ("UTF-8", axml("p.a", APP, [("versionName", "str", "1.0")], utf8=True))]
        files = corpus_files(corpus)
        if corpus:   # given, it must be the pinned, verified corpus; not given, the part is skipped (main() says so)
            res["CORPUS present (APK_SET_CORPUS, >= 700 member manifests, SHA256SUMS verified)"] = len(files) >= 700
        real = [Path(x) for x in sorted(files)[:1]]
        for label, doc in syn + [("real " + x.name, x.read_bytes()) for x in real]:
            f = td / ("p_%s.axml" % re.sub(r"\W", "_", label))
            f.write_bytes(doc)
            r = sub([str(drv), "prefixes", str(f)], timeout=1800, env=env)
            m = r and re.search(r"^RUNS (\d+) ok=(\d+) refused=(\d+)$", r.stdout, re.M)
            ok = r and r.returncode == 0 and r.stdout.endswith("DONE\n") and m and int(m.group(1)) == len(doc) + 1
            how = fuzz_result(res, "PREFIX every prefix of the %s manifest parsed without a sanitizer report" % label, r, ok,
                              ok and int(m.group(2)) >= 1)   # the whole document itself parses
            ok = ok and int(m.group(2)) >= 1
            fuzz.append("PREFIX %s: %s" % (label, how))
            if not ok:
                print("PREFIX", label, how, r and r.returncode, r and r.stdout[-200:], r and r.stderr[-1500:])
        for label, doc in syn:
            f = td / ("f_%s.axml" % label)
            f.write_bytes(doc)
            lines = "".join("%d %d %d\n" % (o, w, v & ((1 << (8 * w)) - 1))
                            for o, w in fields(doc) for v in boundary_values(len(doc)))
            r = sub([str(drv), "corrupt", str(f)], input=lines, timeout=1800, env=env)
            m = r and re.search(r"^RUNS (\d+) ok=(\d+) refused=(\d+)$", r.stdout, re.M)
            n = lines.count("\n")
            ok = r and r.returncode == 0 and r.stdout.endswith("DONE\n") and m and int(m.group(1)) == n and n > 500
            how = fuzz_result(res, "FIELDS every field of the %s manifest at boundary values parsed without a sanitizer report" % label, r, ok)
            fuzz.append("FIELDS %s: %s" % (label, how))
            print("FIELDS %s: %s runs %s (%s)" % (label, n, m.group(0) if m else r and r.stderr[-1500:], how))

        # -- corpus: independent string decode; identity with main --
        if files:
            h = subprocess.run([str(drv), "dump"] + files, capture_output=True, timeout=1800, env=env)
            m = subprocess.run([str(main_drv), "dump"] + files, capture_output=True, timeout=1800) if main_drv else None
            hs = h.stdout.decode("utf-8", "replace").split("FILE ")[1:]
            ms = m.stdout.decode("utf-8", "replace").split("FILE ")[1:] if m else []
            complete = h.returncode == 0 and len(hs) == len(files) and m is not None and m.returncode == 0 and len(ms) == len(files)
            res["RAN CORPUS both parsers dumped every member"] = complete
            same, longfix, other, refok = 0, [], [], 0
            for f, hd, md in zip(files, hs, ms):
                ref = ref_strings(Path(f).read_bytes())
                hstr = [bytes.fromhex(x.split(" ", 2)[2]) if x.count(" ") >= 2 and x.split(" ", 2)[2] else b""
                        for x in hd.splitlines() if x.startswith("STR ")]
                if ref is not None and hstr == ref:
                    refok += 1
                if hd == md:
                    same += 1
                    continue
                mstr = [bytes.fromhex(x.split(" ", 2)[2]) if x.count(" ") >= 2 and x.split(" ", 2)[2] else b""
                        for x in md.splitlines() if x.startswith("STR ")]
                wrong = [i for i, (a, b) in enumerate(zip(mstr, ref or [])) if a != b]
                if wrong and ref is not None and hstr == ref:
                    longfix.append((Path(f).name, [(i, len(mstr[i]), len(ref[i])) for i in wrong]))
                else:
                    other.append(Path(f).name)
            print("CORPUS %d members: %d identical to main, %d differ only where main decoded a long string short, %d other; "
                  "%d match the independent string decode" % (len(files), same, len(longfix), len(other), refok))
            for n, w in longfix:
                print("CORPUS LONGFIX %s strings (index, main length, true length): %s" % (n, w[:5]))
            res["CORPUS every pool string decodes as the independent decoder does"] = complete and refok == len(files)
            res["CORPUS every member identical to main except long strings main decoded short"] = complete and not other
    res[FUZZ] = fuzz   # how each fuzz run ended (not a check)
    return res


MUTATIONS = [  # (name, pattern, replacement, the case that must fail) -- all in axml_parser.cpp
    ("C1 removed", "    if (topHeaderSize > topSize) {", "    if (false) {", "CASE C1 top header size past the top size"),
    ("C1b a minimum top header size added", "    if (topHeaderSize > topSize) {", "    if (topHeaderSize < 8 || topHeaderSize > topSize) {",
     "CASE C1b top header size 0 not refused for its size (AOSP init: headerSize <= size only)"),
    ("C2 removed", "    if (topSize < 8 || topSize > size) {", "    if (topSize > size) {", "CASE C2 top size below 8"),
    ("C3 removed", "        if (cHeaderSize < 8 || cHeaderSize > cSize) {", "        if (false) {",
     "CASE C3 chunk header size past the chunk (resource map)"),
    ("C4 removed", "        if (cSize < 8 || cSize > static_cast<size_t>(docEnd - q)) {", "        if (cSize < 8) {",
     "CASE C4 chunk size past the document"),
    ("C5 removed", "            if (cHeaderSize < 28) {", "            if (false) {", "CASE C5 string pool header below 28"),
    ("C6 removed", "            if (strCount > (cSize - cHeaderSize) / 4) {", "            if (false) {", "CASE C6 string count past the pool"),
    ("C7 removed", "            if (strCount > 0 ? strStart >= cSize - 2 : strStart > cSize) {", "            if (false) {",
     "CASE C7 strings start past the pool"),
    ("C7b the AOSP 2-byte reserve dropped", "            if (strCount > 0 ? strStart >= cSize - 2 : strStart > cSize) {",
     "            if (strStart > cSize) {", "CASE C7b strings start in the pool's last 2 bytes"),
    ("C8 removed", "        if (cHeaderSize < 16 || cHeaderSize > cSize) {", "        if (false) {", "CASE C8 node header size past the chunk"),
    ("C19 removed", "if (((cHeaderSize | cSize) & 0x3) != 0) {   // AOSP validate_chunk", "if (false) {   // AOSP validate_chunk",
     "CASE C19 chunk header size not on a 4-byte boundary (resource map)"),
    ("C20 removed", "        if (((cHeaderSize | cSize) & 0x3) != 0) {\n            AXML_LOGE(\"AXML node alignment",
     "        if (false) {\n            AXML_LOGE(\"AXML node alignment", "CASE C20 node header size not on a 4-byte boundary"),
    ("C21 only XML node types checked", "        if (cHeaderSize < 16 || cHeaderSize > cSize) {",
     "        if (cType >= RES_XML_FIRST_CHUNK_TYPE && cType <= RES_XML_LAST_CHUNK_TYPE && (cHeaderSize < 16 || cHeaderSize > cSize)) {",
     "CASE C21 an unknown node type with a header below 16"),
    ("N1 removed", "            if (cSize - cHeaderSize < minExt) {", "            if (false) {", "CASE N1 namespace node extension below 8 bytes"),
    ("N2 the CDATA minimum taken as 8", "cType == RES_XML_CDATA_TYPE ? 12 : 8;", "8;", "CASE N2 CDATA node extension below 12 bytes"),
    ("N3 a full extension refused", "            if (cSize - cHeaderSize < minExt) {", "            if (cSize - cHeaderSize <= minExt) {",
     "CASE N3 a CDATA node with its 12-byte extension skipped"),
    ("R1 null input read", "    if (p == nullptr || size < 8) {", "    if (size < 8) {", "CASE R1 setTo(nullptr, 64) refused before any read"),
    ("R2 pool state kept", "    stringOffsets_.clear();\n    strings_ = nullptr;\n    stringsSize_ = 0;\n", "",
     "CASE R2 a reused parser keeps nothing of the previous document"),
    ("R3 cursor kept", "    cur_ = nullptr;\n    end_ = nullptr;\n    event_ = EC_NOT_STARTED;\n", "",
     "CASE R2 a reused parser keeps nothing of the previous document"),
    ("S1 a string outside the pool read as empty",
     "    if (ref < 0 || static_cast<size_t>(ref) >= stringMissing_.size() || stringMissing_[ref]) {", "    if (false) {",
     "CASE S1 an element name outside the pool reads as absent (null)"),
    ("S2 an unreadable string read as empty", "stringMissing_.size() || stringMissing_[ref]) {", "stringMissing_.size()) {",
     "CASE S2 an unterminated attribute string reads as absent (null)"),
    ("C9 removed", "            if (extAvail < 20) {", "            if (false) {", "CASE C9 start element extension below 20 bytes"),
    ("C10 removed", "            if (attrSize < 20) {", "            if (false) {", "CASE C10 attribute size below 20"),
    ("C10b only attributes present checked", "            if (attrSize < 20) {", "            if (attrSize < 20 && attrCount > 0) {",
     "CASE C10b attribute size 0 with no attributes refused, as AOSP 17 validateNode does"),
    ("C11 removed", "            if (static_cast<size_t>(attrStart) + static_cast<size_t>(attrSize) * attrCount > extAvail) {",
     "            if (false) {", "CASE C11 attributes past the element"),
    ("C12 removed", "            if (cSize - cHeaderSize < 8) {", "            if (false) {", "CASE C12 end element extension below 8 bytes"),
    ("C13 removed", "    if (end - p < 1) return false;\n    size_t v = *p++;", "    size_t v = *p++;", "CASE C13 UTF-8 second length prefix missing"),
    ("C13b removed", "        if (end - p < 1) return false;\n        v = ((v & 0x7f) << 8) | *p++;", "        v = ((v & 0x7f) << 8) | *p++;",
     "CASE C13b UTF-8 two-byte length prefix cut short"),
    ("C14 removed", "        if (utf8Len >= left) {", "        if (false) {", "CASE C14 UTF-8 payload past the pool"),
    ("C15 removed", "    if (end - p < 2) return false;\n    size_t v = read16(p);", "    size_t v = read16(p);",
     "CASE C15 UTF-16 length prefix cut short"),
    ("C15b removed", "        if (end - p < 2) return false;\n        v = ((v & 0x7fff) << 16) | read16(p);", "        v = ((v & 0x7fff) << 16) | read16(p);",
     "CASE C15b UTF-16 four-byte length prefix cut short"),
    ("C16 removed", "        if (cnt > static_cast<size_t>(end - p) / 2) {", "        if (false) {", "CASE C16 UTF-16 payload past the pool"),
    ("C17 removed", "            if (p[len] == 0) {", "            if (true) {", "CASE C17 UTF-8 string without its NUL terminator"),
    ("L3 AAPT's truncated length not recovered", "len = (++i << 15) | utf8Len", "len = left",
     "CASE L3 a 40000-byte UTF-8 string with AAPT's truncated length decoded in full"),
    ("T1 trailing bytes accepted", "    if (cur_ != end_) {", "    if (false) {", "CASE T1 a byte after the last node"),
    ("C18 removed", "        if (cnt == static_cast<size_t>(end - p) / 2 || read16(p + 2 * cnt) != 0) {", "        if (false) {",
     "CASE C18 UTF-16 string without its NUL terminator"),
    ("L1 the UTF-8 length truncated to 8 bits", "        v = ((v & 0x7f) << 8) | *p++;", "        v = uint8_t(((v & 0x7f) << 8) | *p++);",
     "CASE L1 a 300-byte UTF-8 string decoded in full"),
    ("L2 the UTF-16 length truncated to 16 bits", "        v = ((v & 0x7fff) << 16) | read16(p);",
     "        v = uint16_t(((v & 0x7fff) << 16) | read16(p));", "CASE L2 a 70000-unit UTF-16 string decoded in full"),
    ("A1 the UTF-16 pool read through a uint16_t pointer", "        uint32_t c = read16(src + 2 * i);",
     "        uint32_t c = reinterpret_cast<const uint16_t*>(src)[i];", "CASE A1 an unaligned UTF-16 pool read without a misaligned access"),
]


FUZZ = "fuzz outcomes"
# harness self-test: the fuzz drivers disabled (they run nothing and still print DONE) under a real parser mutant
HARNESS_BREAK = [("for (size_t k = 0; k <= d.size(); k++) run(", "for (size_t k = 0; k < 0; k++) run("),
                 ("while (std::cin >> off >> width >> val) {", "while (false && std::cin >> off >> width >> val) {")]


def harness_ok(res):
    """every program built and every fuzz run RAN (completed or stopped by a sanitizer report); CLEAN is not needed"""
    return all(v for k, v in res.items() if k.startswith(("RAN ", "compile ")) or k.endswith(" built"))


def mutant_tree(td, a, b):
    t = td / "mt"
    shutil.copytree(ROOT / JNI, t / JNI)
    p = t / PARSER
    p.write_text(p.read_text().replace(a, b, 1))
    return t


def apply_manifest_permission_rule_to_reference(jni_dir):
    """Account for the AOSP declaration rule in the archived baseline without masking output fields."""
    parser = jni_dir / "apk_manifest_parser.cpp"
    source = parser.read_bytes()
    old = b'} else if (elemName == "uses-permission") {'
    if source.count(old) != 1:
        return False
    reference = (b'} else if (stateStack.size() == 2 && stateStack.back() == State::IN_MANIFEST && '
                 b'(elemName == "uses-permission" || elemName.compare("uses-permission-sdk-m") == 0 || '
                 b'elemName.compare("uses-permission-sdk-23") == 0)) {')
    parser.write_bytes(source.replace(old, reference, 1))
    return True


def build_main(td):
    res = {}
    (td / "main").mkdir()
    tar = td / "main.tar"
    a = subprocess.run(["git", "-C", str(ROOT), "archive", "-o", str(tar), MAIN, JNI], capture_output=True, timeout=120)
    x = subprocess.run(["tar", "-x", "-f", str(tar), "-C", str(td / "main")], capture_output=True, timeout=120) if a.returncode == 0 else a
    if x.returncode != 0:
        res["main's jni sources from git"] = False
        return res, None
    if not apply_manifest_permission_rule_to_reference(td / "main" / JNI):
        res["SOURCE main archive has one uses-permission branch"] = False
        return res, None
    print("REFERENCE: archived main plus the AOSP direct-child permission tag rule")
    (td / "stubs/hilog").mkdir(parents=True)
    (td / "stubs/oh_adapter_log.h").write_text(LOG_STUB)
    (td / "stubs/hilog/log.h").write_text("#pragma once\n")
    (td / "stubs/unzip.h").write_text(UNZIP_STUB)
    (td / "driver.cpp").write_text(DRIVER)
    return res, build(res, td, "main", td / "main" / JNI, False)


def main():
    mt = tempfile.TemporaryDirectory()
    # main's parser is only needed for the corpus comparison (it comes from git, which a test host need not have)
    mres, main_drv = build_main(Path(mt.name)) if CORPUS else ({}, None)
    res = dict(mres)
    res.update(run(ROOT, CORPUS, main_drv))
    res.pop(FUZZ, None)
    fails = [k for k, v in res.items() if not v]
    for k, v in res.items():
        print("%s  %s" % ("PASS" if v else "FAIL", k))
    print("passed=%d failed=%d" % (len(res) - len(fails), len(fails)))
    rc = 1 if fails or not res else 0
    if "--selftest-mutations" in sys.argv and rc == 0:
        text = (ROOT / PARSER).read_text()
        bad = [(n, text.count(a)) for n, a, b, c in MUTATIONS if text.count(a) != 1]
        for n, c in bad:
            print("MUTATION BADPAT %s (matches %d, must be exactly 1)" % (n, c))
        unknown = [c for n, a, b, c in MUTATIONS if c not in res]
        for c in unknown:
            print("MUTATION UNKNOWN CASE %s" % c)
        survived = 0
        for n, a, b, c in MUTATIONS:
            with tempfile.TemporaryDirectory() as td:
                r = run(mutant_tree(Path(td), a, b), "", None)
            killed = r.get(c) is False and harness_ok(r)
            print("MUTATION %s %s (case: %s; fuzz: %s)" % ("KILLED  " if killed else "SURVIVED", n, c, "; ".join(r.get(FUZZ, []))))
            survived += 0 if killed else 1
        print("MUTATIONS total=%d survived=%d" % (len(MUTATIONS), survived))
        # the rule itself: the C5 mutant with the fuzz drivers disabled fails its case but must not count as killed
        n, a, b, c = MUTATIONS[4]
        drv = DRIVER
        for x, y in HARNESS_BREAK:
            drv = drv.replace(x, y, 1) if drv.count(x) == 1 else ""
        with tempfile.TemporaryDirectory() as td:
            r = run(mutant_tree(Path(td), a, b), "", None, drv) if drv else {}
        selftest = bool(drv) and r.get(c) is False and not harness_ok(r) and not harness_ok({"CASE x": False, "RAN FIELDS x": False})
        print("HARNESS SELFTEST %s a mutant whose fuzz runs did not run is not killed (%s with the fuzz drivers disabled: case %s, "
              "harness_ok %s)" % ("PASS" if selftest else "FAIL", n, r.get(c), harness_ok(r) if r else None))
        rc = 1 if bad or unknown or survived or not selftest else 0
    mt.cleanup()
    if not CORPUS:
        print("SKIP corpus part: APK_SET_CORPUS not set (the GMS evidence apkset-corpus, SHA256SUMS %s)" % CORPUS_SUMS[:12])
    print("host_axml_parser_bounds_test: %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
