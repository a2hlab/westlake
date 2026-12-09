#!/usr/bin/env python3
"""Verify the frozen APK sets and APK signing controls using the install C ABI."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys

import hostreq


PIN = "222f54eaa98ecda623562cf04fae8c0f30dac0dfd37d8996334da001bbd2b01f"
GMS = "com.google.android.gms"
GSF = "com.google.android.gsf"
VENDING = "com.android.vending"
MAP = {
    GSF: (1, "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053"),
    GMS: (85, "5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402"),
    VENDING: (80, "7ce83c1b71f3d572fed04c8d40c5cb10ff75e6d87d9df6fbd53f0468c2905053"),
}
OLDER = "fb5dbd3c669af9fc236c6991e6387b7f11ff0590997f22d0f5c74ff40e04fca8"
ROTATED = "681b0e56a796350c08647352a4db800cc44b2adc8f4c72fa350bd05d4d50264d"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def build(repo, src, work, name, minizip):
    out = work / name
    native = repo / "src/framework/app-bridge/package-manager/jni"
    test = repo / "tool/tests/data/apk_install_signatures/verify.cpp"
    compiler = os.environ.get("CXX", "g++")
    subprocess.run([compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-DOH_ADAPTER_APK_READ_VIEWS", "-I", str(native), "-I", str(minizip),
                    str(src), str(native / "apk_sha256.cpp"), str(test), "-lcrypto", "-o", str(out)],
                   check=True)
    return out


def run(label, binary, sdk, require_rotation, paths, fingerprint):
    result = subprocess.run([str(binary), str(sdk), str(int(require_rotation)), *map(str, paths)],
                            capture_output=True, text=True, check=False)
    expected = (0, fingerprint + "\n", "") if fingerprint is not None else (1, "", "")
    actual = (result.returncode, result.stdout, result.stderr)
    if actual != expected:
        raise AssertionError(f"{label}: got {actual!r}, expected {expected!r}")
    print(f"{label}: rc={actual[0]} members={len(paths)} fingerprint={fingerprint or '-'}", flush=True)


def mutate_apks(source, work):
    original = source.read_bytes()
    output = {}
    content = bytearray(original)
    content[40] ^= 1
    output["content"] = content

    end = original.rfind(b"PK\x05\x06")
    cd = struct.unpack_from("<I", original, end + 16)[0]
    block_size = struct.unpack_from("<Q", original, cd - 24)[0]
    offset = cd - block_size
    while offset < cd - 24:
        pair_size, pair_id = struct.unpack_from("<QI", original, offset)
        if pair_id == 0xF05368C0:
            value = offset + 12
            signed_data_len = struct.unpack_from("<I", original, value + 8)[0]
            # Signers slice, first signer slice, signed data slice, SDK bounds,
            # signatures slice, first record slice, alg ID, signature slice.
            signature_start = value + 36 + signed_data_len
            signature = bytearray(original)
            signature[signature_start] ^= 1
            output["signature"] = signature
            _, after_signatures = length_delimited(original, value + 20 + signed_data_len)
            key_start, key_end = length_delimited(original, after_signatures)
            assert key_start < key_end
            wrong_key = bytearray(original)
            wrong_key[key_end - 1] ^= 1
            output["certificate-key-binding"] = wrong_key
            stripped = bytearray(original)
            struct.pack_into("<I", stripped, offset + 8, 0)
            output["v3-stripped"] = stripped
            break
        offset += 8 + pair_size
    if len(output) != 4:
        raise AssertionError("frozen APK lacks V3 block to exercise")
    paths = {}
    for name, data in output.items():
        path = work / f"tampered-{name}.apk"
        path.write_bytes(data)
        paths[name] = path
    return paths


def length_delimited(data, offset):
    size, = struct.unpack_from("<I", data, offset)
    return offset + 4, offset + 4 + size


def fixture_signer(apk, block_id):
    end = apk.rfind(b"PK\x05\x06")
    cd, = struct.unpack_from("<I", apk, end + 16)
    block_size, = struct.unpack_from("<Q", apk, cd - 24)
    offset = cd - block_size
    while offset < cd - 24:
        pair_size, pair_id = struct.unpack_from("<QI", apk, offset)
        if pair_id == block_id:
            break
        offset += 8 + pair_size
    else:
        raise AssertionError(f"fixture is missing block {block_id:#x}")
    signers, _ = length_delimited(apk, offset + 12)
    signer, _ = length_delimited(apk, signers)
    return signer


def resign_fixture(apk, signed_start, signed_end, key):
    signatures, _ = length_delimited(apk, signed_end + 8)
    record, _ = length_delimited(apk, signatures)
    assert struct.unpack_from("<I", apk, record)[0] == 0x0103
    sig_start, sig_end = length_delimited(apk, record + 4)
    signed = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key), "-keyform", "DER"],
                            input=apk[signed_start:signed_end], capture_output=True, check=True).stdout
    assert len(signed) == sig_end - sig_start
    apk[sig_start:sig_end] = signed


def rotation_control(v31, key, work, break_link):
    """Build an outer-valid test APK using the public AOSP fixture's test key."""
    apk = bytearray(v31.read_bytes())
    signer = fixture_signer(apk, 0x1B93AD61)
    signed_start, signed_end = length_delimited(apk, signer)
    _, after_digests = length_delimited(apk, signed_start)
    _, after_certs = length_delimited(apk, after_digests)
    attrs, attrs_end = length_delimited(apk, after_certs + 8)
    while attrs < attrs_end:
        attr, attrs = length_delimited(apk, attrs)
        if struct.unpack_from("<I", apk, attr)[0] == 0x3BA06F8C:
            break
    else:
        raise AssertionError("V3.1 fixture is missing proof-of-rotation")
    old, next_node = length_delimited(apk, attr + 8)
    _, old_flags = length_delimited(apk, old)
    if break_link:
        new, _ = length_delimited(apk, next_node)
        _, new_flags = length_delimited(apk, new)
        proof_signature, proof_end = length_delimited(apk, new_flags + 8)
        assert proof_end > proof_signature
        apk[proof_signature] ^= 1
    else:
        apk[old_flags] ^= 1
    resign_fixture(apk, signed_start, signed_end, key)
    path = work / ("bad-rotation-link.apk" if break_link else "changed-rotation-flags.apk")
    path.write_bytes(apk)
    return path


def sdk_range_control(v31, keys, work):
    apk = bytearray(v31.read_bytes())
    # Both bounds are signed. Preserve rotation and the APK content while
    # limiting the v3.1 test signer to an earlier release.
    for scheme, max_sdk, key in ((0x1B93AD61, 36, "rsa-2048_2.pk8"), (0xF05368C0, 37, "rsa-2048.pk8")):
        signer = fixture_signer(apk, scheme)
        start, end = length_delimited(apk, signer)
        _, after_digests = length_delimited(apk, start)
        _, after_certs = length_delimited(apk, after_digests)
        struct.pack_into("<I", apk, after_certs + 4, max_sdk)
        struct.pack_into("<I", apk, end + 4, max_sdk)
        resign_fixture(apk, start, end, keys / key)
    fixture = work / "v31-ends-before-sdk37.apk"
    fixture.write_bytes(apk)
    return fixture


def sdk_interval_controls(source, keys, out):
    """Reuse signed payload digests and the public AOSP fixture lineage."""
    apk = source.read_bytes()
    end = apk.rfind(b"PK\x05\x06")
    cd, = struct.unpack_from("<I", apk, end + 16)
    size, = struct.unpack_from("<Q", apk, cd - 24)
    start = cd - size - 8
    v3, v31 = 0xF05368C0, 0x1B93AD61

    def prefixed(data):
        return struct.pack("<I", len(data)) + data

    def interval(scheme, low, high, drop=0, add_dev=False, rotation_min=None):
        signer = fixture_signer(apk, scheme)
        signed, signed_end = length_delimited(apk, signer)
        _, certs = length_delimited(apk, signed)
        _, after_certs = length_delimited(apk, certs)
        attr, attrs_end = length_delimited(apk, after_certs + 8)
        assert attrs_end == signed_end
        attrs = bytearray()
        while attr < attrs_end:
            item, next_attr = length_delimited(apk, attr)
            attr_id, = struct.unpack_from("<I", apk, item)
            if attr_id == 0x559F8B02 and rotation_min is not None:
                attrs.extend(prefixed(struct.pack("<II", attr_id, rotation_min)))
            elif attr_id != drop:
                attrs.extend(apk[attr:next_attr])
            attr = next_attr
        if add_dev:
            attrs.extend(prefixed(struct.pack("<I", 0xC2A6B3BA)))
        bounds = struct.pack("<II", low, high)
        signed_data = apk[signed:after_certs] + bounds + prefixed(attrs)
        sig_start, after_sigs = length_delimited(apk, signed_end + 8)
        alg, _ = length_delimited(apk, sig_start)
        assert struct.unpack_from("<I", apk, alg)[0] == 0x0103
        _, key_end = length_delimited(apk, after_sigs)
        key = keys / ("rsa-2048.pk8" if scheme == v3 else "rsa-2048_2.pk8")
        signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key), "-keyform", "DER"],
                                   input=signed_data, capture_output=True, check=True).stdout
        return prefixed(prefixed(signed_data) + bounds +
                        prefixed(prefixed(struct.pack("<I", 0x0103) + prefixed(signature))) +
                        apk[after_sigs:key_end])

    def write(name, entries):
        pairs = bytearray()
        for scheme, signers in entries:
            block = struct.pack("<I", scheme) + prefixed(signers)
            pairs.extend(struct.pack("<Q", len(block)) + block)
        size = struct.pack("<Q", len(pairs) + 24)
        signing_block = size + pairs + size + b"APK Sig Block 42"
        eocd = bytearray(apk[end:])
        struct.pack_into("<I", eocd, 16, start + len(signing_block))
        path = out / f"{name}.apk"
        path.write_bytes(apk[:start] + signing_block + apk[cd:end] + eocd)
        return path

    # Store the later signer first in both APKs. Its valid outer signature
    # differs only by whether it carries the independently signed lineage.
    early = interval(v3, 28, 32, drop=0x559F8B02)
    good = write("v3-intervals-lineage", [(v3, interval(v31, 33, 0x7FFFFFFF) + early)])
    bad = write("v3-intervals-unrelated", [(v3, interval(v31, 33, 0x7FFFFFFF, drop=0x3BA06F8C) + early)])

    # The V3.1 block has the same interval contract; keep its V3 fallback.
    fallback = interval(v3, 28, 32)
    first = interval(v31, 32, 36)
    same = write("v31-intervals-same-leaf", [(v3, fallback), (v31, interval(v31, 37, 0x7FFFFFFF, drop=0xC2A6B3BA) + first)])
    backwards = write("v31-intervals-reversed-lineage",
                      [(v3, fallback), (v31, interval(v3, 37, 0x7FFFFFFF, drop=0x559F8B02) + first)])
    # Put the development signer first in the APK. On SDK 33 only the
    # production signer applies, then SDK 34 and later use the dev signer.
    fallback_33 = interval(v3, 28, 32, rotation_min=33)
    formal_new = interval(v31, 33, 33, drop=0xC2A6B3BA)
    formal_old = interval(v3, 33, 33, drop=0x559F8B02)
    dev_old = interval(v3, 33, 0x7FFFFFFF, drop=0x559F8B02, add_dev=True)
    dev_new = interval(v31, 33, 0x7FFFFFFF, drop=0xC2A6B3BA, add_dev=True)
    reverse = write("v31-same-min-formal-new-dev-old", [(v3, fallback_33), (v31, dev_old + formal_new)])
    forward = write("v31-same-min-formal-old-dev-new", [(v3, fallback_33), (v31, dev_new + formal_old)])
    return good, bad, same, backwards, reverse, forward


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pinned", type=Path)
    parser.add_argument("--apk-root", type=Path, help="directory with frozen member_file names")
    parser.add_argument("--aosp-fixtures", type=Path)
    parser.add_argument("--minizip", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--baseline", type=Path, help="optional tree for the SDK interval old-failure comparison")
    parser.add_argument("--tie-order-baseline", type=Path, help="optional tree for the equal-minSdk comparison")
    args = parser.parse_args()
    if len(sys.argv) == 1:
        hostreq.skip(Path(__file__).name, "run explicitly with the frozen APK set and AOSP signature fixtures")
    if not all((args.pinned, args.apk_root, args.aosp_fixtures, args.minizip, args.out)):
        parser.error("--pinned, --apk-root, --aosp-fixtures, --minizip and --out are required together")
    out = args.out.resolve()
    out.mkdir()
    repo = Path(__file__).resolve().parents[2]
    src = repo / "src/framework/app-bridge/package-manager/jni/apk_install_signature.cpp"
    if digest(args.pinned) != PIN:
        raise ValueError("frozen APK manifest seal mismatch")
    buckets = {pkg: [] for pkg in MAP}
    with args.pinned.open(newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            path = args.apk_root / row["member_file"]
            _, fingerprint = MAP[row["package"]]
            if path.stat().st_size != int(row["bytes"]) or digest(path) != row["sha256"]:
                raise ValueError(f"frozen member mismatch: {path.name}")
            if row["signer_sha256"] != fingerprint:
                raise ValueError(f"unexpected signer pin: {path.name}")
            buckets[row["package"]].append(path)
            print(f"frozen-input: {row['package']} {path.name} {row['sha256']}")
    binary = build(repo, src, out, "verify", args.minizip)
    for pkg, (members, fingerprint) in MAP.items():
        assert len(buckets[pkg]) == members and len(set(buckets[pkg])) == members
        run(pkg, binary, 37, True, buckets[pkg], fingerprint)
    gsf, gms = buckets[GSF][0], buckets[GMS][0]
    mutations = mutate_apks(gsf, out)
    for name, member in mutations.items():
        run(name, binary, 37, True, [member], None)
    run("split-leaf-mismatch", binary, 37, True, [gsf, gms], None)
    v2 = args.aosp_fixtures / "v2-only-with-rsa-pss-sha256-4096.apk"
    run("v2-full-verification", binary, 37, False, [v2],
        "6a46158f87753395a807edcc7640ac99c9125f6b6e025bdbf461ff281e64e685")
    run("v2-only-strict-policy", binary, 37, True, [v2], None)
    unrotated = args.aosp_fixtures / "v3-only-with-rsa-pkcs1-sha256-2048.apk"
    run("v3-without-rotation-strict-policy", binary, 37, True, [unrotated], None)
    run("v3-without-rotation-compatibility-policy", binary, 37, False, [unrotated], OLDER)
    verity = args.aosp_fixtures / "golden-rsa-verity-out.apk"
    run("verity-digest", binary, 37, False, [verity], OLDER)
    v31 = args.aosp_fixtures / "v31-rsa-2048_2-tgt-33-1-tgt-28.apk"
    run("v31-current-on-release", binary, 37, True, [v31], ROTATED)
    linked, unrelated, same_leaf, backwards, same_min_reverse, same_min_forward = sdk_interval_controls(v31, args.aosp_fixtures, out)
    for name, apk, sdk, expected in (
        ("v3-intervals-old-sdk", linked, 32, OLDER),
        ("v3-intervals-linked", linked, 37, ROTATED),
        ("v3-intervals-unrelated", unrelated, 37, None),
        ("v31-intervals-same-leaf", same_leaf, 37, ROTATED),
        ("v31-intervals-reversed-lineage", backwards, 37, None),
        ("v31-same-min-reverse-formal", same_min_reverse, 33, None),
        ("v31-same-min-reverse-later", same_min_reverse, 37, None),
        ("v31-same-min-forward-formal", same_min_forward, 33, OLDER),
        ("v31-same-min-forward-later", same_min_forward, 37, ROTATED),
    ):
        run(name, binary, sdk, False, [apk], expected)
    if args.baseline:
        old = build(repo, args.baseline / src.relative_to(repo), out, "verify-baseline", args.minizip)
        run("baseline-accepts-unrelated-v3", old, 37, False, [unrelated], ROTATED)
        run("baseline-accepts-reversed-v31", old, 37, False, [backwards], OLDER)
    if args.tie_order_baseline:
        old = build(repo, args.tie_order_baseline / src.relative_to(repo), out, "verify-tie-order-baseline", args.minizip)
        run("baseline-accepts-same-min-reverse-formal", old, 33, False, [same_min_reverse], ROTATED)
        run("baseline-accepts-same-min-reverse-later", old, 37, False, [same_min_reverse], OLDER)
        run("baseline-rejects-same-min-forward", old, 37, False, [same_min_forward], None)
    run("v31-fallback-on-sdk32-release", binary, 32, False, [v31], OLDER)
    limited = sdk_range_control(v31, args.aosp_fixtures, out)
    run("v31-in-bounded-range", binary, 36, True, [limited], ROTATED)
    run("v31-fallback-above-maximum-sdk", binary, 37, False, [limited], OLDER)
    fixture_key = args.aosp_fixtures / "rsa-2048_2.pk8"
    broken = rotation_control(v31, fixture_key, out, True)
    run("broken-lineage-with-valid-outer-signature", binary, 37, True, [broken], None)
    changed_flags = rotation_control(v31, fixture_key, out, False)
    run("changed-lineage-valid-alone", binary, 37, True, [changed_flags], ROTATED)
    run("split-lineage-mismatch", binary, 37, True, [v31, changed_flags], None)
    run("official-broken-lineage", binary, 37, False, [args.aosp_fixtures / "v31-2elem-incorrect-lineage.apk"], None)
    bad_digest = args.aosp_fixtures / "v31-2elem-lineage-incorrect-digest.apk"
    run("bad-v31-content-digest", binary, 37, False, [bad_digest], None)
    stripped = args.aosp_fixtures / "v31-block-stripped-v3-attr-value-33.apk"
    run("stripped-v31", binary, 37, False, [stripped], None)
    stripped_v32 = args.aosp_fixtures / "v32-sig-stripped-v31-rsa-2048_2-v3-rsa-2048.apk"
    run("stripped-v32-with-v31", binary, 37, True, [stripped_v32], None)

    text = src.read_text()
    tests = [
        ("skip-content-comparison", "if (!ok || actual != want)", "if (!ok)", [mutations["content"]],
         True, MAP[GSF][1]),
        ("skip-block-signature", "!VerifySignature(key, algorithm, signedData, signature)",
         "(false && !VerifySignature(key, algorithm, signedData, signature))", [mutations["signature"]], True, MAP[GSF][1]),
        ("skip-certificate-key-binding", "!MatchKey(key.get(), publicKey)", "(false && !MatchKey(key.get(), publicKey))",
         [mutations["certificate-key-binding"]], True, MAP[GSF][1]),
        ("skip-lineage-signature", "!VerifySignature(previous.get(), FindAlgorithm(previousAlgorithm), signedData, signature)",
         "(false && !VerifySignature(previous.get(), FindAlgorithm(previousAlgorithm), signedData, signature))", [broken], False, ROTATED),
        ("skip-split-agreement", "base.leaf != member.leaf || base.lineage != member.lineage || base.scheme != member.scheme",
         "false", [gsf, gms], True, MAP[GSF][1]),
        ("skip-lineage-agreement", "base.lineage != member.lineage", "false",
         [v31, changed_flags], True, ROTATED),
        ("skip-v3-required", "requireRotation && (scheme == V2 || active->lineage.size() < 2)",
         "requireRotation && false", [v2], True, "6a46158f87753395a807edcc7640ac99c9125f6b6e025bdbf461ff281e64e685"),
        ("skip-rotation-required", "requireRotation && (scheme == V2 || active->lineage.size() < 2)",
         "requireRotation && scheme == V2", [unrotated], True, OLDER),
        ("ignore-v31-upper-sdk", "[sdk](const auto &s) { return TargetsSdk(s, sdk); }",
         "[sdk](const auto &s) { return s.minSdk <= sdk && !(s.devRelease && sdk == s.minSdk); }",
         [limited], False, None),
        ("ignore-v32-stripping", "scheme != V2 && (id == HYBRID_MIN_SDK || id == HYBRID_MAX_SDK)",
         "false && scheme != V2 && (id == HYBRID_MIN_SDK || id == HYBRID_MAX_SDK)", [stripped_v32], True, ROTATED),
    ]
    tests += [
        ("skip-sdk-interval-lineage", "older.leaf != later.leaf && !IsAncestor(older, later)",
         "false && older.leaf != later.leaf && !IsAncestor(older, later)", [unrelated], False, ROTATED),
        ("ignore-dev-release-order", "return !a.devRelease && b.devRelease;",
         "return false;", [same_min_reverse], False, OLDER),
    ]
    for name, before, after, paths, require_rotation, expected in tests:
        assert text.count(before) == 1, name
        mutated = out / f"{name}.cpp"
        mutated.write_text(text.replace(before, after))
        variant = build(repo, mutated, out, name, args.minizip)
        run("KILLED " + name, variant, 37, require_rotation, paths, expected)


if __name__ == "__main__":
    main()
