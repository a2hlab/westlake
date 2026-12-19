/*
 * Install-time APK Signature Scheme v2/v3/v3.1 verification.
 * The caller binds private, read-only views of the bytes it will deploy.
 */
#include "apk_read_view.h"

#include <array>
#include <climits>
#include <map>
#include <memory>
#include <set>
#include <utility>

#include <openssl/evp.h>
#include <openssl/rsa.h>
#include <openssl/x509.h>

namespace oh_adapter {
namespace {

constexpr uint32_t V2 = 0x7109871a;
constexpr uint32_t V3 = 0xf05368c0;
constexpr uint32_t V31 = 0x1b93ad61;
constexpr uint32_t V32 = 0x70e1c89f;
constexpr uint32_t ROTATION = 0x3ba06f8c;
constexpr uint32_t ROTATION_MIN_SDK = 0x559f8b02;
constexpr uint32_t DEV_RELEASE = 0xc2a6b3ba;
constexpr uint32_t STRIPPING = 0xbeeff00d;
constexpr uint32_t HYBRID_MIN_SDK = 0xbf940529;
constexpr uint32_t HYBRID_MAX_SDK = 0x9f06b79c;
constexpr size_t CHUNK = 1024 * 1024;
constexpr size_t PAGE = 4096;
constexpr size_t SHA256_SIZE = 32;
// Bound allocations from length-delimited, untrusted signing metadata.
constexpr size_t MAX_SIGNERS = 32;
constexpr size_t MAX_CERTS = 64;
constexpr size_t MAX_RECORDS = 128;

struct Bytes {
    const uint8_t *data = nullptr;
    size_t size = 0;

    bool Take(size_t count, Bytes &out)
    {
        if (size < count) {
            return false;
        }
        out = {data, count};
        data += count;
        size -= count;
        return true;
    }

    bool Read32(uint32_t &value)
    {
        Bytes word;
        if (!Take(4, word)) {
            return false;
        }
        value = word.data[0] | uint32_t(word.data[1]) << 8 |
            uint32_t(word.data[2]) << 16 | uint32_t(word.data[3]) << 24;
        return true;
    }

    bool Read64(uint64_t &value)
    {
        uint32_t low, high;
        if (!Read32(low) || !Read32(high)) {
            return false;
        }
        value = low | (uint64_t(high) << 32);
        return true;
    }

    bool Prefixed(Bytes &out)
    {
        uint32_t count;
        return Read32(count) && Take(count, out);
    }

    bool Empty() const { return size == 0; }
};

bool Equal(Bytes a, Bytes b)
{
    return a.size == b.size && (a.Empty() || std::memcmp(a.data, b.data, a.size) == 0);
}

Bytes View(const std::vector<uint8_t> &bytes)
{
    return {bytes.data(), bytes.size()};
}

void Store32(uint8_t *out, uint32_t word)
{
    for (size_t i = 0; i < 4; ++i) {
        out[i] = static_cast<uint8_t>(word >> (i * 8));
    }
}

enum class DigestKind { SHA256, SHA512, VERITY };
using Hashes = std::map<DigestKind, std::vector<uint8_t>>;
using Key = std::unique_ptr<EVP_PKEY, decltype(&EVP_PKEY_free)>;
using Cert = std::unique_ptr<X509, decltype(&X509_free)>;
using DigestContext = std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)>;

bool Digest(const EVP_MD *md, Bytes bytes, uint8_t *out, size_t resultSize)
{
    unsigned int size = 0;
    return EVP_Digest(bytes.data, bytes.size, out, &size, md, nullptr) == 1 && size == resultSize;
}

const EVP_MD *DigestMethod(DigestKind kind)
{
    return kind == DigestKind::SHA512 ? EVP_sha512() : EVP_sha256();
}

struct Algorithm {
    DigestKind digest;
    int keyType;
    int rsaPadding;
};

const Algorithm *FindAlgorithm(uint32_t id)
{
    using D = DigestKind;
    static const std::map<uint32_t, Algorithm> algorithms {
        {0x0101, {D::SHA256, EVP_PKEY_RSA, RSA_PKCS1_PSS_PADDING}},
        {0x0102, {D::SHA512, EVP_PKEY_RSA, RSA_PKCS1_PSS_PADDING}},
        {0x0103, {D::SHA256, EVP_PKEY_RSA, RSA_PKCS1_PADDING}},
        {0x0104, {D::SHA512, EVP_PKEY_RSA, RSA_PKCS1_PADDING}},
        {0x0201, {D::SHA256, EVP_PKEY_EC, 0}},
        {0x0202, {D::SHA512, EVP_PKEY_EC, 0}},
        {0x0301, {D::SHA256, EVP_PKEY_DSA, 0}},
        {0x0421, {D::VERITY, EVP_PKEY_RSA, RSA_PKCS1_PADDING}},
        {0x0423, {D::VERITY, EVP_PKEY_EC, 0}},
        {0x0425, {D::VERITY, EVP_PKEY_DSA, 0}},
    };
    const auto it = algorithms.find(id);
    return it == algorithms.end() ? nullptr : &it->second;
}

bool VerifySignature(EVP_PKEY *key, const Algorithm *algorithm, Bytes data, Bytes signature)
{
    if (key == nullptr || algorithm == nullptr || signature.Empty() ||
        EVP_PKEY_base_id(key) != algorithm->keyType) {
        return false;
    }
    DigestContext ctx(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    EVP_PKEY_CTX *keyCtx = nullptr;
    const EVP_MD *md = DigestMethod(algorithm->digest);
    if (!ctx || EVP_DigestVerifyInit(ctx.get(), &keyCtx, md, nullptr, key) != 1) {
        return false;
    }
    if (algorithm->rsaPadding != 0 &&
        EVP_PKEY_CTX_set_rsa_padding(keyCtx, algorithm->rsaPadding) != 1) {
        return false;
    }
    if (algorithm->rsaPadding == RSA_PKCS1_PSS_PADDING &&
        (EVP_PKEY_CTX_set_rsa_mgf1_md(keyCtx, md) != 1 ||
         EVP_PKEY_CTX_set_rsa_pss_saltlen(keyCtx, EVP_MD_size(md)) != 1)) {
        return false;
    }
    return EVP_DigestVerifyUpdate(ctx.get(), data.data, data.size) == 1 &&
        EVP_DigestVerifyFinal(ctx.get(), signature.data, signature.size) == 1;
}

Cert ParseCert(Bytes bytes)
{
    const auto *ptr = bytes.data;
    Cert cert(bytes.Empty() || bytes.size > LONG_MAX ? nullptr :
        d2i_X509(nullptr, &ptr, static_cast<long>(bytes.size)), X509_free);
    if (cert && ptr != bytes.data + bytes.size) {
        cert.reset();
    }
    return cert;
}

bool MatchKey(EVP_PKEY *key, Bytes encoded)
{
    if (key == nullptr) {
        return false;
    }
    const int size = i2d_PUBKEY(key, nullptr);
    if (size <= 0 || static_cast<size_t>(size) != encoded.size) {
        return false;
    }
    std::vector<uint8_t> canonical(size);
    auto *out = canonical.data();
    return i2d_PUBKEY(key, &out) == size && Equal(View(canonical), encoded);
}

struct Sections {
    Bytes prefix;
    Bytes directory;
    std::vector<uint8_t> end;
    size_t signingBlockSize = 0;
    std::map<uint32_t, Bytes> schemes;
};

bool FindSections(Bytes apk, Sections &sections)
{
    // ZIP32 EOCD: signature, disk fields, counts, size, offset and comment.
    constexpr size_t eocdSize = 22;
    constexpr size_t maxComment = 65535;
    constexpr size_t signingFooterSize = 24;
    constexpr char magic[] = "APK Sig Block 42";
    constexpr size_t maxSigningBlock = 16 * CHUNK;
    if (apk.size < eocdSize || apk.size > UINT32_MAX) {
        return false;
    }
    size_t endOffset = apk.size - eocdSize;
    const size_t earliest = endOffset - std::min(endOffset, maxComment);
    for (;;) {
        const auto *pos = apk.data + endOffset;
        const size_t comment = pos[20] | (size_t(pos[21]) << 8);
        if (std::memcmp(pos, "PK\x05\x06", 4) == 0 && comment == apk.size - endOffset - eocdSize) {
            break;
        }
        if (endOffset == earliest) {
            return false;
        }
        --endOffset;
    }
    Bytes eocd {apk.data + endOffset, apk.size - endOffset};
    Bytes tail {eocd.data + 4, eocd.size - 4};
    uint32_t disks, entries, directorySize, directoryOffset;
    if (!tail.Read32(disks) || !tail.Read32(entries) || !tail.Read32(directorySize) ||
        !tail.Read32(directoryOffset) || disks != 0 || (entries & 0xffff) != (entries >> 16) ||
        entries == UINT32_MAX || directoryOffset < signingFooterSize + 8 ||
        directoryOffset > endOffset || directorySize != endOffset - directoryOffset ||
        (endOffset >= 20 && std::memcmp(apk.data + endOffset - 20, "PK\x06\x07", 4) == 0)) {
        return false;
    }

    Bytes footer {apk.data + directoryOffset - signingFooterSize, signingFooterSize};
    uint64_t encodedSize;
    if (!footer.Read64(encodedSize) || !Equal(footer, {reinterpret_cast<const uint8_t *>(magic), 16}) ||
        encodedSize < signingFooterSize || encodedSize > directoryOffset - 8 || encodedSize > maxSigningBlock) {
        return false;
    }
    const size_t blockOffset = directoryOffset - static_cast<size_t>(encodedSize) - 8;
    Bytes block {apk.data + blockOffset, static_cast<size_t>(encodedSize) + 8 - signingFooterSize};
    uint64_t headerSize;
    if (!block.Read64(headerSize) || headerSize != encodedSize) {
        return false;
    }
    while (!block.Empty()) {
        uint64_t pairSize;
        Bytes pair;
        uint32_t id;
        if (!block.Read64(pairSize) || pairSize > block.size || !block.Take(static_cast<size_t>(pairSize), pair) ||
            !pair.Read32(id)) {
            return false;
        }
        if (id == V32) {
            return false; // A newer signing scheme must not be mistaken for an older identity.
        }
        if ((id == V2 || id == V3 || id == V31) && !sections.schemes.emplace(id, pair).second) {
            return false;
        }
    }
    sections.prefix = {apk.data, blockOffset};
    sections.directory = {apk.data + directoryOffset, directorySize};
    sections.end.assign(eocd.data, eocd.data + eocd.size);
    Store32(sections.end.data() + 16, static_cast<uint32_t>(blockOffset));
    sections.signingBlockSize = directoryOffset - blockOffset;
    return !sections.schemes.empty();
}

bool ChunkDigest(const Sections &sections, const EVP_MD *md, std::vector<uint8_t> &out)
{
    const std::array<Bytes, 3> parts {sections.prefix, sections.directory, View(sections.end)};
    uint32_t chunks = 0;
    for (Bytes part : parts) {
        chunks += (part.size + CHUNK - 1) / CHUNK;
    }
    const size_t hashSize = EVP_MD_size(md);
    DigestContext overall(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    DigestContext chunk(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    uint8_t prefix[5] {0x5a};
    Store32(prefix + 1, chunks);
    if (!overall || !chunk || EVP_DigestInit_ex(overall.get(), md, nullptr) != 1 ||
        EVP_DigestUpdate(overall.get(), prefix, sizeof(prefix)) != 1) {
        return false;
    }
    prefix[0] = 0xa5;
    for (Bytes part : parts) {
        while (!part.Empty()) {
            const size_t size = std::min(CHUNK, part.size);
            Store32(prefix + 1, size);
            uint8_t hash[EVP_MAX_MD_SIZE];
            unsigned int length;
            if (EVP_DigestInit_ex(chunk.get(), md, nullptr) != 1 ||
                EVP_DigestUpdate(chunk.get(), prefix, sizeof(prefix)) != 1 ||
                EVP_DigestUpdate(chunk.get(), part.data, size) != 1 ||
                EVP_DigestFinal_ex(chunk.get(), hash, &length) != 1 || length != hashSize ||
                EVP_DigestUpdate(overall.get(), hash, length) != 1) {
                return false;
            }
            part.data += size;
            part.size -= size;
        }
    }
    unsigned int length;
    out.resize(hashSize);
    return EVP_DigestFinal_ex(overall.get(), out.data(), &length) == 1 && length == hashSize;
}

bool VerityDigest(const Sections &sections, std::vector<uint8_t> &out)
{
    if (sections.prefix.size % PAGE != 0 || sections.signingBlockSize % PAGE != 0) {
        return false;
    }
    const uint64_t total = sections.prefix.size + sections.directory.size + sections.end.size();
    std::vector<uint8_t> hashes;
    hashes.reserve((total + PAGE - 1) / PAGE * SHA256_SIZE);
    // APK verity hashes an 8-byte zero salt followed by each zero-padded page.
    std::array<uint8_t, 8 + PAGE> buf {};
    auto addPage = [&buf](std::vector<uint8_t> &dst) {
        const size_t offset = dst.size();
        dst.resize(offset + SHA256_SIZE);
        return Digest(EVP_sha256(), {buf.data(), buf.size()}, dst.data() + offset, SHA256_SIZE);
    };
    size_t used = 0;
    const std::array<Bytes, 3> parts {sections.prefix, sections.directory, View(sections.end)};
    for (Bytes part : parts) {
        while (!part.Empty()) {
            const size_t count = std::min(PAGE - used, part.size);
            std::memcpy(buf.data() + 8 + used, part.data, count);
            used += count;
            part.data += count;
            part.size -= count;
            if (used == PAGE) {
                if (!addPage(hashes)) {
                    return false;
                }
                used = 0;
            }
        }
    }
    if (used != 0) {
        std::fill(buf.begin() + 8 + used, buf.end(), 0);
        if (!addPage(hashes)) {
            return false;
        }
    }
    do {
        hashes.resize((hashes.size() + PAGE - 1) / PAGE * PAGE);
        std::vector<uint8_t> level;
        for (size_t offset = 0; offset < hashes.size(); offset += PAGE) {
            std::memcpy(buf.data() + 8, hashes.data() + offset, PAGE);
            if (!addPage(level)) {
                return false;
            }
        }
        hashes = std::move(level);
    } while (hashes.size() > SHA256_SIZE);
    out = std::move(hashes);
    out.resize(SHA256_SIZE + 8);
    Store32(out.data() + SHA256_SIZE, static_cast<uint32_t>(total));
    Store32(out.data() + SHA256_SIZE + 4, static_cast<uint32_t>(total >> 32));
    return true;
}

using Fingerprint = std::array<uint8_t, SHA256_SIZE>;
using Lineage = std::vector<std::pair<Fingerprint, uint32_t>>;

bool ReadRotation(Bytes proof, Bytes leaf, Lineage &lineage)
{
    uint32_t version, previousAlgorithm = 0;
    if (!proof.Read32(version) || version != 1 || proof.Empty()) {
        return false;
    }
    Key previous(nullptr, EVP_PKEY_free);
    std::set<Fingerprint> seen;
    Bytes der;
    while (!proof.Empty()) {
        if (lineage.size() == MAX_CERTS) {
            return false;
        }
        Bytes level, signedData, signature;
        uint32_t flags, nextAlgorithm, signedAlgorithm;
        if (!proof.Prefixed(level) || !level.Prefixed(signedData) ||
            !level.Read32(flags) || !level.Read32(nextAlgorithm) ||
            !level.Prefixed(signature) || !level.Empty()) {
            return false;
        }
        Bytes fields = signedData;
        if (!fields.Prefixed(der) || !fields.Read32(signedAlgorithm) || !fields.Empty()) {
            return false;
        }
        if (previous && (previousAlgorithm != signedAlgorithm ||
            !VerifySignature(previous.get(), FindAlgorithm(previousAlgorithm), signedData, signature))) {
            return false;
        }
        Cert cert = ParseCert(der);
        Fingerprint fingerprint;
        if (!cert || !Digest(EVP_sha256(), der, fingerprint.data(), fingerprint.size()) ||
            !seen.insert(fingerprint).second) {
            return false;
        }
        previous.reset(X509_get_pubkey(cert.get()));
        if (!previous) {
            return false;
        }
        previousAlgorithm = nextAlgorithm;
        lineage.emplace_back(fingerprint, flags);
    }
    return Equal(der, leaf);
}

struct Signer {
    Fingerprint leaf {};
    Lineage lineage;
    uint32_t minSdk = 0;
    uint32_t maxSdk = INT_MAX;
    uint32_t rotationMinSdk = 0;
    bool devRelease = false;
};

bool ReadAttributes(Bytes attributes, uint32_t scheme, bool hasV3, Bytes leaf, Signer &signer)
{
    std::set<uint32_t> ids;
    while (!attributes.Empty()) {
        Bytes attr;
        uint32_t id;
        if (ids.size() == MAX_RECORDS || !attributes.Prefixed(attr) || !attr.Read32(id) || !ids.insert(id).second) {
            return false;
        }
        if (scheme != V2 && (id == HYBRID_MIN_SDK || id == HYBRID_MAX_SDK)) {
            return false; // Signed evidence of an unsupported V3.2 scheme cannot be downgraded.
        }
        if (scheme == V2 && id == STRIPPING) {
            uint32_t expected;
            if (!attr.Read32(expected) || !attr.Empty() || (expected == 3 && !hasV3)) {
                return false;
            }
        } else if (scheme != V2 && id == ROTATION) {
            if (!ReadRotation(attr, leaf, signer.lineage)) {
                return false;
            }
        } else if (scheme == V3 && id == ROTATION_MIN_SDK) {
            if (!attr.Read32(signer.rotationMinSdk) || !attr.Empty() ||
                signer.rotationMinSdk < 32 || signer.rotationMinSdk > INT_MAX) {
                return false;
            }
        } else if (scheme == V31 && id == DEV_RELEASE) {
            if (!attr.Empty()) {
                return false;
            }
            signer.devRelease = true;
        }
    }
    return true;
}

bool VerifyRecords(Bytes signatures, Bytes digests, Bytes signedData, EVP_PKEY *key, Hashes &expected)
{
    bool verified = false;
    std::set<uint32_t> seen;
    while (!signatures.Empty()) {
        Bytes signatureRecord, digestRecord, signature, digest;
        uint32_t sigAlgorithm, digestAlgorithm;
        if (seen.size() == MAX_RECORDS || !signatures.Prefixed(signatureRecord) || !digests.Prefixed(digestRecord) ||
            !signatureRecord.Read32(sigAlgorithm) || !digestRecord.Read32(digestAlgorithm) ||
            sigAlgorithm != digestAlgorithm || !seen.insert(sigAlgorithm).second ||
            !signatureRecord.Prefixed(signature) || !signatureRecord.Empty() ||
            !digestRecord.Prefixed(digest) || !digestRecord.Empty()) {
            return false;
        }
        const auto *algorithm = FindAlgorithm(sigAlgorithm);
        if (algorithm == nullptr) {
            continue;
        }
        if (digest.Empty() || !VerifySignature(key, algorithm, signedData, signature)) {
            return false;
        }
        const auto [it, inserted] = expected.emplace(algorithm->digest,
            std::vector<uint8_t>(digest.data, digest.data + digest.size));
        if (!inserted && !Equal(digest, View(it->second))) {
            return false;
        }
        verified = true;
    }
    return verified && digests.Empty();
}

bool VerifySigner(Bytes bytes, uint32_t scheme, bool hasV3, Hashes &expected, Signer &signer)
{
    Bytes signedData, signatures, publicKey, digests, certs, attributes, leaf;
    if (!bytes.Prefixed(signedData) || (scheme != V2 &&
        (!bytes.Read32(signer.minSdk) || !bytes.Read32(signer.maxSdk) ||
         signer.minSdk < (scheme == V31 ? 32U : 1U) || signer.maxSdk > INT_MAX ||
         signer.minSdk > signer.maxSdk)) ||
        !bytes.Prefixed(signatures) || !bytes.Prefixed(publicKey) || !bytes.Empty()) {
        return false;
    }
    Bytes fields = signedData;
    uint32_t minSdk, maxSdk;
    if (!fields.Prefixed(digests) || !fields.Prefixed(certs) ||
        (scheme != V2 && (!fields.Read32(minSdk) || !fields.Read32(maxSdk) ||
         minSdk != signer.minSdk || maxSdk != signer.maxSdk)) || !fields.Prefixed(attributes)) {
        return false;
    }
    // Some apksig V2 writers append an empty length-delimited field.
    Bytes padding;
    if (!fields.Empty() && (scheme != V2 || !fields.Prefixed(padding) || !padding.Empty() || !fields.Empty())) {
        return false;
    }
    if (!certs.Prefixed(leaf)) {
        return false;
    }
    Cert cert = ParseCert(leaf);
    Key key(cert ? X509_get_pubkey(cert.get()) : nullptr, EVP_PKEY_free);
    if (!MatchKey(key.get(), publicKey) || !VerifyRecords(signatures, digests, signedData, key.get(), expected) ||
        !Digest(EVP_sha256(), leaf, signer.leaf.data(), signer.leaf.size())) {
        return false;
    }
    size_t certCount = 1;
    while (!certs.Empty()) {
        Bytes intermediate;
        if (certCount++ == MAX_CERTS || !certs.Prefixed(intermediate) || !ParseCert(intermediate)) {
            return false;
        }
    }
    return ReadAttributes(attributes, scheme, hasV3, leaf, signer) &&
        (scheme != V31 || signer.minSdk >= 33 || signer.devRelease);
}

bool ReadScheme(Bytes bytes, uint32_t scheme, bool hasV3, Hashes &expected, std::vector<Signer> &signers)
{
    Bytes sequence;
    if (!bytes.Prefixed(sequence) || !bytes.Empty() || sequence.Empty()) {
        return false;
    }
    while (!sequence.Empty()) {
        Bytes entry;
        Signer signer;
        if (signers.size() == MAX_SIGNERS || !sequence.Prefixed(entry) || !VerifySigner(entry, scheme, hasV3, expected, signer)) {
            return false;
        }
        signers.push_back(std::move(signer));
    }
    return true;
}

bool TargetsSdk(const Signer &signer, uint32_t sdk)
{
    return signer.minSdk <= sdk && sdk <= signer.maxSdk && !(signer.devRelease && sdk == signer.minSdk);
}

const Signer *SelectSigner(const std::vector<Signer> &signers, uint32_t sdk)
{
    const Signer *active = nullptr;
    for (const auto &signer : signers) {
        if (TargetsSdk(signer, sdk)) {
            if (active != nullptr) {
                return nullptr;
            }
            active = &signer;
        }
    }
    return active;
}

bool IsAncestor(const Signer &older, const Signer &later)
{
    if (older.leaf == later.leaf) {
        return older.lineage == later.lineage;
    }
    const auto at = std::find_if(later.lineage.begin(), later.lineage.end(),
        [&older](const auto &node) { return node.first == older.leaf; });
    if (at == later.lineage.end()) {
        return false;
    }
    if (older.lineage.empty()) {
        return true;
    }
    const auto count = static_cast<size_t>(at - later.lineage.begin()) + 1;
    // The old leaf's flags can change when it becomes an ancestor.
    return older.lineage.size() == count &&
        std::equal(older.lineage.begin(), older.lineage.end() - 1, later.lineage.begin());
}

struct Identity {
    Fingerprint leaf;
    Lineage lineage;
    uint32_t scheme;
};

bool VerifyApk(Bytes apk, uint32_t sdk, bool requireRotation, Identity &result)
{
    Sections sections;
    if (!FindSections(apk, sections)) {
        return false;
    }
    Hashes expected;
    std::vector<Signer> v2, v3, v31;
    const bool hasV3 = sections.schemes.count(V3) != 0;
    for (const auto &[scheme, bytes] : sections.schemes) {
        auto &signers = scheme == V2 ? v2 : (scheme == V3 ? v3 : v31);
        if (!ReadScheme(bytes, scheme, hasV3, expected, signers)) {
            return false;
        }
    }
    // The install record represents one verified identity, including on V2.
    if (v2.size() > 1 || (!v31.empty() && v3.empty())) {
        return false;
    }
    for (auto *intervals : {&v3, &v31}) {
        std::sort(intervals->begin(), intervals->end(), [](const auto &a, const auto &b) {
            if (a.minSdk != b.minSdk) {
                return a.minSdk < b.minSdk;
            }
            // AOSP selects the production signer when a production and a
            // development signer share a lower bound. Keep that effective
            // order for the lineage walk as well.
            return !a.devRelease && b.devRelease;
        });
        if (std::adjacent_find(intervals->begin(), intervals->end(), [](const auto &older, const auto &later) {
            return older.leaf != later.leaf && !IsAncestor(older, later);
        }) != intervals->end()) {
            return false;
        }
    }
    if (!v2.empty() && !v3.empty() && v2.front().leaf != v3.front().leaf && !IsAncestor(v2.front(), v3.front())) {
        return false;
    }
    if (!v31.empty()) {
        const auto *first = &v31.front();
        bool linked = false;
        for (const auto &fallback : v3) {
            if (fallback.rotationMinSdk != 0 && fallback.rotationMinSdk != first->minSdk) {
                return false;
            }
            if (fallback.rotationMinSdk == first->minSdk && IsAncestor(fallback, *first)) {
                linked = true;
            }
        }
        if (!linked) {
            return false;
        }
    } else if (std::any_of(v3.begin(), v3.end(), [](const auto &s) { return s.rotationMinSdk != 0; })) {
        return false;
    }

    uint32_t scheme = !v31.empty() && std::any_of(v31.begin(), v31.end(),
        [sdk](const auto &s) { return TargetsSdk(s, sdk); }) ? V31 :
        (hasV3 ? V3 : V2);
    const auto &signers = scheme == V31 ? v31 : (scheme == V3 ? v3 : v2);
    const auto *active = SelectSigner(signers, sdk);
    if (active == nullptr || (requireRotation && (scheme == V2 || active->lineage.size() < 2))) {
        return false;
    }
    for (const auto &[kind, want] : expected) {
        std::vector<uint8_t> actual;
        const bool ok = kind == DigestKind::VERITY ? VerityDigest(sections, actual) :
            ChunkDigest(sections, DigestMethod(kind), actual);
        if (!ok || actual != want) {
            return false;
        }
    }
    result = {active->leaf, active->lineage, scheme};
    return true;
}

} // namespace
} // namespace oh_adapter

extern "C" int oh_adapter_verify_apk_install_set(const char *const *paths, size_t count, uint32_t sdk,
    bool requireRotation, char *fingerprint, size_t fingerprintSize)
{
    if (fingerprint == nullptr || fingerprintSize < 65) {
        return -1;
    }
    fingerprint[0] = '\0';
    if (paths == nullptr || count == 0) {
        return -1;
    }
    using namespace oh_adapter;
    Identity base {};
    for (size_t i = 0; i < count; ++i) {
        const auto *view = paths[i] != nullptr ? FindApkReadView(paths[i]) : nullptr;
        Identity member {};
        if (view == nullptr || view->bytes == nullptr || view->size == 0 ||
            !VerifyApk({view->bytes, view->size}, sdk, requireRotation, member)) {
            return -1;
        }
        if (i == 0) {
            base = std::move(member);
        } else if (base.leaf != member.leaf || base.lineage != member.lineage || base.scheme != member.scheme) {
            return -1;
        }
    }
    constexpr char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < base.leaf.size(); ++i) {
        fingerprint[2 * i] = digits[base.leaf[i] >> 4];
        fingerprint[2 * i + 1] = digits[base.leaf[i] & 0xf];
    }
    fingerprint[64] = '\0';
    return 0;
}
