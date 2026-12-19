#!/usr/bin/env python3
"""Run the applied AOSP configure case through the OH message and decoder paths."""
from hashlib import sha256
from pathlib import Path
import os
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
CODEC = ROOT / "src/framework/app-bridge/media/jni/oh_codec.cpp"
PATCH = ROOT / "src/aosp_patches/frameworks/av/media/libstagefright/MediaCodec.cpp.patch"
FIXTURE = ROOT / "tool/tests/fixtures/ohcodec/crypto_async_configure.cpp"
DONOR_CASE = FIXTURE.with_name("aosp17-configure-case.txt")
SOURCE = Path("frameworks/av/media/libstagefright/MediaCodec.cpp")
DONOR_SHA = "eb66c01e382c6b8b964bc00e65443a7ec382337e446f75933a330788ffa30ec8"
BLOCK = "    if (flags & MediaCodec::CONFIGURE_FLAG_USE_BLOCK_MODEL) return OhConfigureDecision::REJECT_BLOCK_MODEL;"
CRYPTO = " && hasCrypto) return OhConfigureDecision::REJECT_CRYPTO_ASYNC;"
RESET = " mHasCrypto.store(crypto != nullptr); "
WORKER = "mFlags &= ~kFlagUseCryptoAsync;"
OWNER = ' ||\n                strcmp(owner, "oh.av_codec") == 0'
FORWARD = '            format->setInt32("flags", flags);\n'
BIND_ROLLBACK = "            resetOhLocked();\n            mCallback->onError(err, ACTION_CODE_FATAL);"
CONFIG_ROLLBACK = "        if (mCodec != nullptr) resetOhLocked();"
MUTATIONS = [
    ("OC1", "evaluateConfigureFlags", CRYPTO, " && (hasCrypto || true)) return OhConfigureDecision::REJECT_CRYPTO_ASYNC;", 11),
    ("OC2", "evaluateConfigureFlags", CRYPTO, " && hasCrypto && false) return OhConfigureDecision::REJECT_CRYPTO_ASYNC;", 12),
    ("OC3", "evaluateConfigureFlags", BLOCK, "", 13),
    ("OC4", "evaluateConfigureFlags", BLOCK, BLOCK.replace("flags & MediaCodec::CONFIGURE_FLAG_USE_BLOCK_MODEL",
                                      "(flags & MediaCodec::CONFIGURE_FLAG_USE_BLOCK_MODEL) && "
                                      "(hasCrypto || !(flags & MediaCodec::CONFIGURE_FLAG_USE_CRYPTO_ASYNC))"), 14),
    ("OC5", "setCrypto", RESET, " if (crypto != nullptr) mHasCrypto.store(true); ", 15),
    ("OC6a", "linear", OWNER, "", 16),
    ("OC6b", "graphic", OWNER, "", 17),
    ("OC7", "onConfigure", "if (decision == OhConfigureDecision::REJECT_CRYPTO_ASYNC)",
     "if (decision == OhConfigureDecision::REJECT_CRYPTO_ASYNC && false)", 12),
    ("OC8", "initiateConfigureComponent", "(mChannel->hasDescrambler() ? 2 : 0)", "0", 24),
    ("OC9", "aosp", WORKER, "(void)mFlags;", 11),
    ("OC10", "onConfigure", "evaluateConfigureFlags(flags, protection != 0)",
     "evaluateConfigureFlags(flags, mChannel->hasCrypto() || mChannel->hasDescrambler())", 27),
    ("OC11", "aosp", FORWARD,
     FORWARD.replace('"flags", flags', '"flags", flags & ~CONFIGURE_FLAG_USE_CRYPTO_ASYNC'), 12),
    ("OC12", "onConfigure", BIND_ROLLBACK, "            mCallback->onError(err, ACTION_CODE_FATAL);", 28),
    ("OC13", "resetOhLocked", "const auto destroy = oh.OH_VideoDecoder_Destroy(mCodec);",
     "const auto destroy = AV_ERR_OK;", 33),
    ("OC14", "onConfigure", CONFIG_ROLLBACK, "", 32),
    ("OC15", "onConfigure", "if (reset != AV_ERR_OK) {", "if (reset != AV_ERR_OK && false) {", 33),
    ("OC16", "onConfigure", "if (decision == OhConfigureDecision::REJECT_CRYPTO_ASYNC) {",
     "if (decision == OhConfigureDecision::REJECT_CRYPTO_ASYNC) { resetOhLocked();", 12),
    ("OC17", "onConfigure", "if (decision == OhConfigureDecision::REJECT_BLOCK_MODEL) {",
     "if (decision == OhConfigureDecision::REJECT_BLOCK_MODEL) { resetOhLocked();", 13),
]


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def applied_source(directory, configured, patch=PATCH):
    aosp = Path(configured if configured is not None else "~/aosp")
    if configured is not None:
        require(aosp.is_absolute() and aosp.is_dir(),
                f"AOSP_ROOT must be an existing absolute directory: {configured!r}")
    stock = aosp / SOURCE
    if not stock.is_file():
        if configured is not None:
            raise RuntimeError(f"AOSP_ROOT does not contain {SOURCE}: {aosp}")
        hostreq.skip(Path(__file__).name, f"pinned AOSP17 donor unavailable: {stock}")
    av = aosp / "frameworks/av"
    if (av / ".git").exists():
        donor = subprocess.check_output(
            ["git", "-C", av, "show", "HEAD:media/libstagefright/MediaCodec.cpp"])
    else:
        donor = stock.read_bytes()
    actual = sha256(donor).hexdigest()
    require(actual == DONOR_SHA, f"unexpected AOSP17 donor {actual}: {stock}")
    target = directory / SOURCE
    target.parent.mkdir(parents=True)
    target.write_bytes(donor)
    subprocess.run(["git", "init", "-q", directory], check=True)
    for option in (["--check"], [], ["--reverse", "--check"]):
        subprocess.run(["git", "-C", directory, "apply", *option, patch], check=True)
    return target.read_text()


def patch_hunks(patch):
    chunks = re.split(r"(?m)^@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@[^\n]*\n", patch)
    for line, old_count, new_count, body in zip(chunks[1::4], chunks[2::4], chunks[3::4], chunks[4::4]):
        lines = body.splitlines(keepends=True)
        old = [row if row == "\n" else row[1:] for row in lines
               if row == "\n" or row.startswith((" ", "-"))]
        new = [row if row == "\n" else row[1:] for row in lines
               if row == "\n" or row.startswith((" ", "+"))]
        require(len(old) == int(old_count or 1) and len(new) == int(new_count or 1),
                f"malformed patch hunk at donor line {line}")
        # An empty old range inserts after the numbered line.
        yield int(line) + (not old), old, new


def configure_case(source):
    start = source.index("        case kWhatConfigure:\n")
    end = source.index("        case kWhatDetachSurface:\n", start)
    return source[start:end]


def patched_configure(hunks):
    # Verbatim excerpt of the pinned AOSP17 donor. Reconstruct every line of
    # the case using all intersecting hunks, including separate zero-context
    # insertions. Reject ambiguous placement instead of searching for offsets.
    start = 5614
    stock = configure_case(DONOR_CASE.read_text())
    require(sha256(stock.encode()).hexdigest() ==
            "5bbdd01c037848cb210f040ec9b2ffcbf814eaa5016a7a220c2c97f6be6d5313",
            "unexpected AOSP17 configure fixture")
    lines = stock.splitlines(keepends=True)
    end = start + len(lines)
    patched = []
    cursor = 0
    for line, old, new in hunks:
        if line + len(old) <= start or line > end or (line == end and old):
            require(not old or "".join(old) not in stock, f"ambiguous configure hunk at line {line}")
            continue
        first = line - start
        last = first + len(old)
        require(cursor <= first <= last <= len(lines), f"overlapping configure hunk at line {line}")
        require(lines[first:last] == old, f"wrong configure hunk preimage at line {line}")
        patched.extend(lines[cursor:first])
        patched.extend(new)
        cursor = last
    return "".join(patched + lines[cursor:])


def aosp_targets(patch):
    hunks = list(patch_hunks(patch))
    targets = {"aosp": patched_configure(hunks)}
    for scope, donor_line, donor_hash in (
        ("linear", 8180, "9c3698cf525e14fcb849af95bdca966a96516e8ea2177320408f306a917f4b5a"),
        ("graphic", 8211, "56c7ee234ebb99049ea0acdaf04b1d5f5147e5afd27b50cbb709d6204836998d"),
    ):
        matches = [(old, new) for line, old, new in hunks if line == donor_line]
        require(len(matches) == 1, f"{scope}: expected one hunk at donor line {donor_line}")
        old, new = matches[0]
        require(sha256("".join(old).encode()).hexdigest() == donor_hash, f"{scope}: donor hunk moved")
        targets[scope] = "".join(new)
    return targets


def mutation_target(oh, targets, scope):
    if scope in targets:
        return scope, targets[scope]
    if scope == "setCrypto":
        matches = re.findall(r"(?m)^    void setCrypto\([^\n]+override \{[^\n]+$", oh)
        require(len(matches) == 1, "expected one inline OhBufferChannel::setCrypto")
        return "oh", matches[0]
    name = scope if scope == "evaluateConfigureFlags" else f"OhCodec::{scope}"
    return "oh", function(oh, name)


def check_anchors(oh, patch=PATCH):
    targets = aosp_targets(patch.read_text())
    for name, scope, old, _, _ in MUTATIONS:
        _, target = mutation_target(oh, targets, scope)
        mutanchors.check(name, anchor_source(name, target), old)
    return mutanchors.done(len(MUTATIONS))


def anchor_source(name, target):
    # OC11 edits a whole statement line. Counting full lines includes adjacent
    # duplicates and excludes a matching suffix in a single-line comment.
    if name == "OC11":
        return "".join(line for line in target.splitlines(keepends=True) if line == FORWARD)
    return target


def extract_sources(oh, aosp):
    configure = configure_case(aosp)
    crypto = configure.index("mBufferChannel->setCrypto(mCrypto);")
    descrambler = configure.index("mBufferChannel->setDescrambler(mDescrambler);", crypto)
    worker = configure.index(WORKER, descrambler)
    start_worker = configure.index("if ((mFlags & kFlagUseCryptoAsync) && mCrypto)", worker)
    dispatch = configure.index("mCodec->initiateConfigureComponent(format);", start_worker)
    require(crypto < descrambler < worker < start_worker < dispatch, "invalid AOSP configure order")
    owners = {}
    for scope, function_name in (("linear", "CanFetchLinearBlock"), ("graphic", "CanFetchGraphicBlock")):
        owners[scope] = function(aosp, f"MediaCodec::{function_name}")
    return {"oh": oh, "aosp": configure, **owners}


def function(source, name):
    matches = re.findall(r"^\w[\w*<> ]+ " + re.escape(name) + r"\([^;{}]*\) \{.*?^\}",
                         source, re.M | re.S)
    require(len(matches) == 1, f"expected one definition of {name}")
    return matches[0]


def owner_branch(source):
    matches = re.findall(
        r'^        if \(owner == nullptr[^\n]*\n(?:^                .*\n)?'
        r'^            \*isCompatible = false;\n^            return OK;\n'
        r'^        } else if \(strncmp\(owner, .*\{\n', source, re.M)
    require(len(matches) == 1, "expected one owner branch")
    return matches[0]


def codec_unit(oh, owners):
    policy = oh[oh.index("enum class OhConfigureDecision"):oh.index("constexpr const char* kOhKitAvcodec")]
    state = oh[oh.index("    void setCrypto("):oh.index("    status_t queueInputBuffer", oh.index("    void setCrypto("))]
    fields = "\n".join(re.findall(r"    std::atomic<bool> mHas(?:Crypto|Descrambler).*", oh))
    dispatch = re.search(r"^        case kWhatConfigure:.*break;$", oh, re.M)[0]
    bodies = [function(oh, f"OhCodec::{name}") for name in (
        "initiateConfigureComponent", "onConfigure", "resetOhLocked", "bindWindowLocked",
        "releaseWindowLocked", "dropBuffersLocked",
    )]
    declarations = "\n".join(body.split(" {", 1)[0].replace("OhCodec::", "", 1) + ";" for body in bodies)
    predicates = "".join(
        f"int owner{i}(const char* owner, bool* isCompatible) {{\n" + branch +
        "return NAME_NOT_FOUND;\n}\nreturn 1;\n}\n"
        for i, branch in enumerate(owners))
    return function(oh, "translateOh") + policy + "\nstruct Channel : BufferChannelBase {\n" + state + fields + "\n};\n" + predicates + r'''
struct OhCodec {
''' + declarations + r'''
    static constexpr int kWhatConfigure=2;
    enum State { kUninitialized, kAllocated, kConfigured };
    void handlePosted(const sp<AMessage>& msg) {
        switch (msg->what()) {
''' + dispatch + r'''
        }
    }
    Channel channel;
    Channel* mChannel=&channel;
    Callback callback;
    Callback* mCallback=&callback;
    void* mCodec=this;
    std::mutex mLock;
    std::string mName="decoder", mMime;
    std::vector<uint8_t> mPendingCsd;
    std::vector<int> mInAv, mOutAv, mInBufs, mOutBufs;
    bool mSurfaceRgba=false, mConfiguredSinceReset=false, mHadSurfaceRgba=false;
    bool mPendingEosAfterPayload=false, mInputEnded=false;
    int mWidth=0, mHeight=0;
    State mState=kAllocated;
    unsigned mGeneration=0;
    OHNativeWindow* mOhWindow=nullptr;
    ANativeWindow* mWindow=nullptr;
    sp<AMessage> mInputFormat, mOutputFormat;
    OH_AVFormat* formatToOh(AMessage*,bool*) { static OH_AVFormat format; return &format; }
    sp<AMessage> outputFormatFromOh(void*) { return nullptr; }
};
''' + "\n".join(bodies)


def run(parts, directory):
    (directory / "aosp-configure.inc").write_text(parts["aosp"])
    (directory / "codec-under-test.inc").write_text(
        codec_unit(parts["oh"], [owner_branch(parts[scope]) for scope in ("linear", "graphic")]))
    binary = directory / "test-configure"
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I", directory,
                    FIXTURE, "-o", binary], check=True)
    return subprocess.run([binary], check=False).returncode


def relocated_forward(patch):
    # Keep both hunk lengths unchanged, with the sole forwarding line now in
    # a comment outside kWhatConfigure. This patch must still apply strictly.
    outside = (
        '+        // oh-adapter: every codec the OH MediaCodecList builder publishes\n'
        '+        // carries owner "oh.av_codec" (oh_mediacodec_list_builder.cpp).  Its\n'
        '+        // names ("OMX.rk.*", "OH.Media.*") would otherwise fall through to\n'
    )
    context = "\n " + FORWARD
    require(patch.count(outside) == patch.count(context) == 1, "OC11 regression fixture drifted")
    patch = patch.replace(outside, "+        /* OC11 moved outside configure\n"
                          "+" + FORWARD + "+        */\n", 1)
    return patch.replace(context, "\n-" + FORWARD +
                         "+            // No flag forwarding in this negative control.\n", 1)



def duplicate_forward(patch):
    # Add a separate hunk at the actual dispatch. Keep later target ranges
    # synchronized so Git accepts the same patch in the full donor checkout.
    following = "@@ -5843,"
    require(patch.count(following) == 1, "OC11 dispatch fixture drifted")
    before, after = patch.split(following)
    hunk = (
        "@@ -5811,5 +5869,6 @@\n"
        "             }\n"
        " \n"
        "+" + FORWARD +
        "             mCodec->initiateConfigureComponent(format);\n"
        "             break;\n"
        "         }\n"
    )
    shifted = re.sub(r"(?m)^(@@ -\d+(?:,\d+)? \+)(\d+)",
                     lambda m: m[1] + str(int(m[2]) + 1), following + after)
    return before + hunk + shifted


def check_forward_scope(directory, configured, make_patch, expected):
    patch = make_patch(PATCH.read_text())
    path = directory / (make_patch.__name__ + ".patch")
    path.write_text(patch)
    full = applied_source(directory / make_patch.__name__, configured, path)
    configure = configure_case(full)
    require(aosp_targets(patch)["aosp"] == configure, "offline case differs from applied source")
    require(anchor_source("OC11", configure).count(FORWARD) == expected,
            f"unexpected OC11 count in applied case for {make_patch.__name__}")
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c",
         "import runpy, sys; from pathlib import Path; "
         "t = runpy.run_path(sys.argv[1]); t['check_anchors'](t['CODEC'].read_text(), Path(sys.argv[2]))",
         __file__, str(path)],
        env={**os.environ, mutanchors.ENV: "1"}, capture_output=True, text=True, check=False)
    print(result.stdout, end="")
    require(result.returncode == 1 and f"MUTANT-ANCHOR BAD {expected}/1 OC11" in result.stdout.splitlines()
            and "MUTANT-ANCHORS-END rows=18 bad=1 declared=18" in result.stdout.splitlines(),
            f"{make_patch.__name__} was not rejected by anchors-only: rc={result.returncode} {result.stderr}")
    print(f"PASS {make_patch.__name__}: OC11 matches {expected} times in the applied case")


def main():
    mutate = "--selftest-mutations" in sys.argv
    oh = CODEC.read_text()
    if mutate:
        require(mutanchors is not None, "mutation checks require mutanchors.py")
        if mutanchors.only():
            return check_anchors(oh)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        configured = os.environ.get("AOSP_ROOT")
        parts = extract_sources(oh, applied_source(directory, configured))
        if mutate:
            try:
                applied_source(directory, "")
            except RuntimeError as err:
                require(str(err).startswith("AOSP_ROOT must be an existing absolute directory:"),
                        f"empty AOSP_ROOT rejected for the wrong reason: {err}")
            else:
                raise RuntimeError("empty AOSP_ROOT accepted")
            print("PASS explicit empty AOSP_ROOT is rejected")
            check_forward_scope(directory, configured, relocated_forward, 0)
            check_forward_scope(directory, configured, duplicate_forward, 2)
        rc = run(parts, directory)
        require(rc == 0, f"unmodified configure failed: rc={rc}")
        print("PASS AOSP configure dispatch, OH rollback, retry, and protection controls")
        if mutate:
            targets = aosp_targets(PATCH.read_text())
            require(targets["aosp"] == parts["aosp"], "offline case differs from applied source")
            for name, scope, old, new, expected in MUTATIONS:
                part, target = mutation_target(oh, targets, scope)
                require(parts[part].count(target) == 1, f"{name}: target outside its production scope")
                require(anchor_source(name, target).count(old) == 1, f"{name}: anchor changed")
                edited = (re.sub("^" + re.escape(old), lambda _: new, target, count=1, flags=re.M)
                          if name == "OC11" else target.replace(old, new, 1))
                variant = dict(parts)
                variant[part] = parts[part].replace(target, edited, 1)
                rc = run(variant, directory)
                require(rc == expected, f"{name}: unexpected behavior rc={rc}; expected {expected}")
                print(f"{name} KILLED (behavior rc={rc})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
