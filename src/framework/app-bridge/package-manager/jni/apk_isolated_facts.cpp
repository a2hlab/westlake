/*
 * apk_isolated_facts.cpp -- see apk_isolated_facts.h (GMS part A).  A bounded reader of the binary
 * AndroidManifest.xml for the few facts an isolatedSplits set needs; independent of AxmlParser so the ordinary
 * install path is untouched.
 */
#include "apk_isolated_facts.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include <hilog/log.h>
#include <nlohmann/json.hpp>
#include "apk_read_view.h"  // minizip (statically compiled into libapk_installer.so)

#undef LOG_TAG
#undef LOG_DOMAIN
#define LOG_TAG "ApkIsolatedFacts"
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)

namespace oh_adapter {
namespace {

constexpr uint32_t kNone = 0xFFFFFFFFu;
constexpr const char *kAndroidNs = "http://schemas.android.com/apk/res/android";

// ResValue data types (frameworks/base/libs/androidfw ResourceTypes.h)
constexpr uint8_t T_NULL = 0x00, T_REFERENCE = 0x01, T_ATTRIBUTE = 0x02, T_FIRST_INT = 0x10, T_INT_HEX = 0x11,
                  T_INT_BOOLEAN = 0x12, T_FIRST_COLOR = 0x1c, T_LAST_COLOR = 0x1f, T_LAST_INT = 0x1f;

uint16_t Rd16(const uint8_t *p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }
uint32_t Rd32(const uint8_t *p)
{
    return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) | (static_cast<uint32_t>(p[2]) << 16) |
        (static_cast<uint32_t>(p[3]) << 24);
}

// A string of the pool, decoded to UTF-8; ok = false when it is out of bounds or not valid text.
struct Text {
    bool ok = false;
    std::string s;
};

class Pool {
public:
    bool Load(const uint8_t *chunk, size_t chunkSize)
    {
        if (chunkSize < 28) return false;
        const uint16_t headerSize = Rd16(chunk + 2);
        count_ = Rd32(chunk + 8);
        const uint32_t flags = Rd32(chunk + 16);
        const uint32_t stringsStart = Rd32(chunk + 20);
        const uint32_t stylesStart = Rd32(chunk + 24);
        utf8_ = (flags & 0x100) != 0;
        if (headerSize < 28 || headerSize > chunkSize) return false;
        if (count_ > (chunkSize - headerSize) / 4) return false;
        offsets_ = chunk + headerSize;
        if (stringsStart > chunkSize) return false;
        data_ = chunk + stringsStart;
        dataEnd_ = chunk + ((stylesStart != 0 && stylesStart > stringsStart && stylesStart <= chunkSize) ? stylesStart
                                                                                                          : chunkSize);
        return count_ == 0 || stringsStart >= headerSize + count_ * 4u;
    }

    Text Get(uint32_t idx) const
    {
        Text t;
        if (idx == kNone || idx >= count_) return t;
        const uint32_t off = Rd32(offsets_ + idx * 4u);
        if (off >= static_cast<size_t>(dataEnd_ - data_)) return t;
        const uint8_t *p = data_ + off;
        return utf8_ ? Utf8At(p) : Utf16At(p);
    }

private:
    size_t Left(const uint8_t *p) const { return static_cast<size_t>(dataEnd_ - p); }

    Text Utf16At(const uint8_t *p) const
    {
        Text t;
        if (Left(p) < 2) return t;
        size_t len = Rd16(p);
        p += 2;
        if (len & 0x8000) {
            if (Left(p) < 2) return t;
            len = ((len & 0x7fff) << 16) | Rd16(p);
            p += 2;
        }
        if (len > Left(p) / 2) return t;
        for (size_t i = 0; i < len; i++) {
            uint32_t c = Rd16(p + 2 * i);
            if (c >= 0xD800 && c <= 0xDBFF) {
                if (i + 1 >= len) return t;   // lone high surrogate
                const uint32_t lo = Rd16(p + 2 * (i + 1));
                if (lo < 0xDC00 || lo > 0xDFFF) return t;
                c = 0x10000 + ((c - 0xD800) << 10) + (lo - 0xDC00);
                i++;
            } else if (c >= 0xDC00 && c <= 0xDFFF) {
                return t;                     // lone low surrogate
            }
            if (c < 0x80) {
                t.s += static_cast<char>(c);
            } else if (c < 0x800) {
                t.s += static_cast<char>(0xC0 | (c >> 6));
                t.s += static_cast<char>(0x80 | (c & 0x3F));
            } else if (c < 0x10000) {
                t.s += static_cast<char>(0xE0 | (c >> 12));
                t.s += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
                t.s += static_cast<char>(0x80 | (c & 0x3F));
            } else {
                t.s += static_cast<char>(0xF0 | (c >> 18));
                t.s += static_cast<char>(0x80 | ((c >> 12) & 0x3F));
                t.s += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
                t.s += static_cast<char>(0x80 | (c & 0x3F));
            }
        }
        t.ok = true;
        return t;
    }

    // UTF-8 pool entry: utf16 length, utf8 length (each 1 or 2 bytes), the bytes; the bytes must be valid UTF-8
    Text Utf8At(const uint8_t *p) const
    {
        Text t;
        for (int k = 0; k < 2; k++) {   // skip the utf16 length, then read the utf8 length
            if (Left(p) < 1) return t;
            size_t n = p[0];
            if (n & 0x80) {
                if (Left(p) < 2) return t;
                n = ((n & 0x7f) << 8) | p[1];
                p += 2;
            } else {
                p += 1;
            }
            if (k == 1) {
                if (n > Left(p)) return t;
                t.s.assign(reinterpret_cast<const char *>(p), n);
            }
        }
        // strict UTF-8 (no overlong forms, no surrogates, max U+10FFFF)
        const auto *u = reinterpret_cast<const unsigned char *>(t.s.data());
        for (size_t i = 0, n = t.s.size(); i < n;) {
            const unsigned char b = u[i];
            size_t extra = 0;
            uint32_t c = 0;
            if (b < 0x80) { i++; continue; }
            if (b >= 0xC2 && b <= 0xDF) { extra = 1; c = b & 0x1F; }
            else if (b >= 0xE0 && b <= 0xEF) { extra = 2; c = b & 0x0F; }
            else if (b >= 0xF0 && b <= 0xF4) { extra = 3; c = b & 0x07; }
            else return Text();
            if (i + extra >= n) return Text();
            for (size_t k = 1; k <= extra; k++) {
                if ((u[i + k] & 0xC0) != 0x80) return Text();
                c = (c << 6) | (u[i + k] & 0x3F);
            }
            if ((extra == 2 && (c < 0x800 || (c >= 0xD800 && c <= 0xDFFF))) || (extra == 3 && (c < 0x10000 || c > 0x10FFFF))) {
                return Text();
            }
            i += extra + 1;
        }
        t.ok = true;
        return t;
    }

    const uint8_t *offsets_ = nullptr;
    const uint8_t *data_ = nullptr;
    const uint8_t *dataEnd_ = nullptr;
    uint32_t count_ = 0;
    bool utf8_ = false;
};

struct Attr {
    uint32_t ns, name, raw;
    uint8_t type;
    uint32_t data;
};

// TypedValue.coerceToString for the types an attribute of these facts can carry; "@null" for TYPE_NULL (AOSP's
// getAttributeValue cannot make a string of it; "@null" is no valid split name or type either).
std::string Coerce(uint8_t type, uint32_t data)
{
    char buf[32];
    const int32_t d = static_cast<int32_t>(data);
    if (type == T_NULL) return "@null";
    if (type == T_REFERENCE) return "@" + std::to_string(d);
    if (type == T_ATTRIBUTE) return "?" + std::to_string(d);
    if (type == T_INT_HEX) { snprintf(buf, sizeof(buf), "0x%x", data); return buf; }
    if (type == T_INT_BOOLEAN) return data != 0 ? "true" : "false";
    if (type >= T_FIRST_COLOR && type <= T_LAST_COLOR) { snprintf(buf, sizeof(buf), "#%x", data); return buf; }
    if (type >= T_FIRST_INT && type <= T_LAST_INT) return std::to_string(d);
    snprintf(buf, sizeof(buf), "%d.0", d);   // float / dimension / fraction: a number, never a valid name
    return buf;
}

class Facts {
public:
    Facts(const uint8_t *data, size_t size) : data_(data), size_(size) {}

    ApkFactsError Run(std::string &outJson)
    {
        if (size_ < 8 || Rd16(data_) != 0x0003) return ApkFactsError::MALFORMED_AXML;
        // the document's own size must fit the buffer: a truncated manifest is malformed (as the AXML parser's
        // "top size exceeds buffer"), not read up to where it happens to stop
        if (Rd32(data_ + 4) < 8 || Rd32(data_ + 4) > size_) return ApkFactsError::MALFORMED_AXML;
        const size_t end = Rd32(data_ + 4);
        size_t pos = Rd16(data_ + 2);
        if (pos < 8 || pos > end) return ApkFactsError::MALFORMED_AXML;
        bool havePool = false;
        int depth = 0;
        bool rootDone = false;
        while (pos + 8 <= end) {
            const uint8_t *c = data_ + pos;
            const uint16_t type = Rd16(c);
            const uint16_t headerSize = Rd16(c + 2);
            const uint32_t chunkSize = Rd32(c + 4);
            if (headerSize < 8 || chunkSize < headerSize || chunkSize > end - pos) return ApkFactsError::MALFORMED_AXML;
            if (type == 0x0001 && !havePool) {
                if (!pool_.Load(c, chunkSize)) return ApkFactsError::MALFORMED_AXML;
                havePool = true;
            } else if (type == 0x0102) {   // START_ELEMENT
                if (!havePool || headerSize < 16 || chunkSize < headerSize + 20u) return ApkFactsError::MALFORMED_AXML;
                const uint8_t *ext = c + headerSize;
                const uint32_t elemName = Rd32(ext + 4);
                const uint16_t attrStart = Rd16(ext + 8), attrSize = Rd16(ext + 10), attrCount = Rd16(ext + 12);
                if (attrSize < 20 || static_cast<size_t>(headerSize) + attrStart + static_cast<size_t>(attrCount) * attrSize >
                    chunkSize) {
                    return ApkFactsError::MALFORMED_AXML;
                }
                std::vector<Attr> attrs;
                for (uint16_t i = 0; i < attrCount; i++) {
                    const uint8_t *a = ext + attrStart + static_cast<size_t>(i) * attrSize;
                    attrs.push_back({Rd32(a), Rd32(a + 4), Rd32(a + 8), a[15], Rd32(a + 16)});
                }
                depth++;
                const Text name = pool_.Get(elemName);
                if (depth == 1 && rootDone) return ApkFactsError::MALFORMED_AXML;   // a second top-level element
                if (depth == 1 && !rootDone) {
                    if (!name.ok || name.s != "manifest") return ApkFactsError::MALFORMED_AXML;
                    ApkFactsError e = Root(attrs);
                    if (e != ApkFactsError::OK) return e;
                    rootDone = true;
                } else if (depth == 2 && name.ok && name.s == "uses-split" && !haveUsesSplit_) {
                    ApkFactsError e = UsesSplit(attrs);
                    if (e != ApkFactsError::OK) return e;
                }
            } else if (type == 0x0103) {   // END_ELEMENT
                if (depth == 0) return ApkFactsError::MALFORMED_AXML;   // an end without its start
                depth--;
            }
            pos += chunkSize;
        }
        if (!rootDone || depth != 0) return ApkFactsError::MALFORMED_AXML;   // no root, or the root never closed
        j_["apkSetFacts"] = 1;
        outJson = j_.dump();   // every string in j_ was checked to be valid UTF-8
        return ApkFactsError::OK;
    }

private:
    // the first attribute whose namespace and name match (ns == nullptr: no namespace), as AOSP indexOfAttribute
    const Attr *Find(const std::vector<Attr> &attrs, const char *ns, const char *name) const
    {
        for (const auto &a : attrs) {
            if (ns == nullptr ? a.ns != kNone : a.ns == kNone) continue;
            const Text n = pool_.Get(a.name);
            if (!n.ok || n.s != name) continue;
            if (ns != nullptr) {
                const Text u = pool_.Get(a.ns);
                if (!u.ok || u.s != ns) continue;
            }
            return &a;
        }
        return nullptr;
    }

    bool Bool(const std::vector<Attr> &attrs, const char *name) const
    {
        const Attr *a = Find(attrs, kAndroidNs, name);
        return a != nullptr && a->type >= T_FIRST_INT && a->type <= T_LAST_INT && a->data != 0;
    }

    // XmlBlock.getAttributeValue: the raw string when there is one, else the typed value coerced
    ApkFactsError Value(const Attr &a, std::string &out) const
    {
        if (a.raw != kNone) {
            const Text t = pool_.Get(a.raw);
            if (!t.ok) return ApkFactsError::BAD_TEXT;
            out = t.s;
            return ApkFactsError::OK;
        }
        if (a.type == 0x03) {   // TYPE_STRING without a raw value: the string is the data index
            const Text t = pool_.Get(a.data);
            if (!t.ok) return ApkFactsError::BAD_TEXT;
            out = t.s;
            return ApkFactsError::OK;
        }
        out = Coerce(a.type, a.data);
        return ApkFactsError::OK;
    }

    ApkFactsError Root(const std::vector<Attr> &attrs)
    {
        j_["isolatedSplits"] = Bool(attrs, "isolatedSplits");
        j_["isFeatureSplit"] = Bool(attrs, "isFeatureSplit");
        j_["isSplitRequired"] = Bool(attrs, "isSplitRequired");
        struct { const char *ns; const char *name; bool keepEmpty; } keys[] = {
            {nullptr, "split", true}, {nullptr, "configForSplit", true},
            {kAndroidNs, "requiredSplitTypes", false}, {kAndroidNs, "splitTypes", false}};
        for (const auto &k : keys) {
            const Attr *a = Find(attrs, k.ns, k.name);
            if (a == nullptr) continue;
            std::string v;
            ApkFactsError e = Value(*a, v);
            if (e != ApkFactsError::OK) return e;
            if (!v.empty() || k.keepEmpty) j_[k.name] = v;
        }
        return ApkFactsError::OK;
    }

    ApkFactsError UsesSplit(const std::vector<Attr> &attrs)
    {
        haveUsesSplit_ = true;   // AOSP: only the first <uses-split> counts
        const Attr *a = Find(attrs, kAndroidNs, "name");
        if (a == nullptr) {
            j_["usesSplit"] = "";
            j_["usesSplitNoName"] = true;
            return ApkFactsError::OK;
        }
        std::string v;
        ApkFactsError e = Value(*a, v);
        if (e != ApkFactsError::OK) return e;
        j_["usesSplit"] = v;
        return ApkFactsError::OK;
    }

    const uint8_t *data_;
    size_t size_;
    Pool pool_;
    nlohmann::json j_ = nlohmann::json::object();
    bool haveUsesSplit_ = false;
};

bool ReadManifest(const char *zipPath, std::vector<uint8_t> &out)
{
    unzFile zip = oh_adapter::OpenApkInput(zipPath);
    if (zip == nullptr) return false;
    bool ok = false;
    unz_file_info info;
    if (unzLocateFile(zip, "AndroidManifest.xml", 0) == UNZ_OK &&
        unzGetCurrentFileInfo(zip, &info, nullptr, 0, nullptr, 0, nullptr, 0) == UNZ_OK &&
        info.uncompressed_size <= (64u << 20) && unzOpenCurrentFile(zip) == UNZ_OK) {
        out.resize(info.uncompressed_size);
        const int n = unzReadCurrentFile(zip, out.data(), static_cast<unsigned>(out.size()));
        unzCloseCurrentFile(zip);
        ok = n >= 0 && static_cast<size_t>(n) == out.size();
    }
    unzClose(zip);
    return ok;
}

}  // namespace

ApkFactsError ApkIsolatedFactsFromAxml(const uint8_t *data, size_t size, std::string &outJson)
{
    if (data == nullptr) return ApkFactsError::MALFORMED_AXML;
    return Facts(data, size).Run(outJson);
}

}  // namespace oh_adapter

extern "C" int oh_adapter_apk_isolated_facts(const char *apkPath, char *outJsonBuf, int outJsonBufSize)
{
    if (apkPath == nullptr || outJsonBuf == nullptr || outJsonBufSize <= 0) return -1;
    std::vector<uint8_t> axml;
    if (!oh_adapter::ReadManifest(apkPath, axml)) {
        LOGE("isolated facts: no AndroidManifest.xml in %{public}s", apkPath);
        return -2;
    }
    std::string json;
    const oh_adapter::ApkFactsError e = oh_adapter::ApkIsolatedFactsFromAxml(axml.data(), axml.size(), json);
    if (e != oh_adapter::ApkFactsError::OK) {
        LOGE("isolated facts: %{public}s in %{public}s",
             e == oh_adapter::ApkFactsError::BAD_TEXT ? "invalid UTF-16/UTF-8 text" : "malformed binary manifest", apkPath);
        return e == oh_adapter::ApkFactsError::BAD_TEXT ? -4 : -3;
    }
    if (static_cast<int>(json.size()) + 1 > outJsonBufSize) return static_cast<int>(json.size()) + 1;
    std::memcpy(outJsonBuf, json.c_str(), json.size() + 1);
    return 0;
}
