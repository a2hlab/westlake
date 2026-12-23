/*
 * arsc_resolver.cpp
 *
 * Minimal Android resources.arsc (ResTable) resolver — see arsc_resolver.h.
 *
 * Format reference:
 *   AOSP frameworks/base/libs/androidfw/include/androidfw/ResourceTypes.h
 *
 * The algorithm (resId -> best raster file path) was validated against the
 * deployed framework-res.apk: 0x0108009b resolves to
 * res/drawable-xhdpi-v4/ic_dialog_info.png, matching what stock Android shows.
 *
 * We parse only what is needed to turn a resource ID into a file-path string:
 *   1. the global value string pool (holds "res/.../foo.png" path strings),
 *   2. every ResTable_package chunk whose id matches the target package,
 *   3. within those, every ResTable_type chunk whose type id matches, decoding
 *      the entry offset for the target index under whichever offset encoding
 *      (sparse / offset16 / dense) the chunk uses,
 *   4. the entry's Res_value; when it is a string, its data indexes the global
 *      string pool to give the file path.
 *
 * All reads are bounds-checked because this runs inside the BMS/installd
 * process during install; a malformed arsc must fail gracefully, never crash.
 */
#include "arsc_resolver.h"

#include <cctype>
#include <cstring>
#include <iterator>
#include <map>
#include <memory>
#include <mutex>
#include <utility>
#include <vector>

#include "axml_parser.h"  // drawable XML colour extraction (splash background)

#include <unzip.h>  // minizip
#include "hilog/log.h"
#include "parameters.h"  // OHOS::system::GetParameter (device locale)

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG "OH_ArscResolver"
#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define ARSC_LOGI(...) LOGI(__VA_ARGS__)
#define ARSC_LOGW(...) LOGW(__VA_ARGS__)
#define ARSC_LOGE(...) LOGE(__VA_ARGS__)

namespace oh_adapter {
namespace {

// ResChunk_header types.
constexpr uint16_t RES_STRING_POOL_TYPE   = 0x0001;
constexpr uint16_t RES_TABLE_TYPE         = 0x0002;
constexpr uint16_t RES_TABLE_PACKAGE_TYPE = 0x0200;
constexpr uint16_t RES_TABLE_TYPE_TYPE    = 0x0201;

constexpr uint32_t STRING_POOL_UTF8_FLAG  = 1u << 8;

// ResTable_type.flags
constexpr uint8_t  TYPE_FLAG_SPARSE       = 0x01;
constexpr uint8_t  TYPE_FLAG_OFFSET16     = 0x02;

// ResTable_entry.flags
constexpr uint16_t ENTRY_FLAG_COMPLEX     = 0x0001;

// Res_value.dataType
constexpr uint8_t  RES_VALUE_TYPE_STRING  = 0x03;

// ResTable_config lives at +20 inside its ResTable_type chunk; within it,
// char language[2] sits at +8 and char country[2] at +10.
constexpr size_t   CONFIG_LANGUAGE_OFF    = 20 + 8;
constexpr size_t   CONFIG_COUNTRY_OFF     = 20 + 10;

// Device locale, resolved once per process from the OH global settings.
struct DeviceLocale {
    std::string language;  // lowercase ISO-639-1, e.g. "zh"; empty when unset
    std::string region;    // uppercase ISO-3166-1, e.g. "CN"; empty when unset
};

// `const.global.language` carries a BCP47-ish tag ("zh-Hans") while an arsc
// config stores only the bare 2-letter code, so anything after the first '-'
// is dropped.  Case is normalised here because the arsc side is canonical
// (lowercase language, uppercase country) and a case mismatch would silently
// degrade to the default config.
const DeviceLocale& GetDeviceLocale() {
    static const DeviceLocale kLocale = [] {
        DeviceLocale d;
        std::string lang = OHOS::system::GetParameter("const.global.language", "");
        const size_t dash = lang.find('-');
        if (dash != std::string::npos) lang.resize(dash);
        for (char& c : lang) c = static_cast<char>(::tolower(static_cast<unsigned char>(c)));
        d.language = lang;
        std::string region = OHOS::system::GetParameter("const.global.region", "");
        for (char& c : region) c = static_cast<char>(::toupper(static_cast<unsigned char>(c)));
        d.region = region;
        ARSC_LOGI("device locale: language=\"%{public}s\" region=\"%{public}s\"",
                  d.language.c_str(), d.region.c_str());
        return d;
    }();
    return kLocale;
}

constexpr uint32_t NO_ENTRY_32 = 0xffffffffu;
constexpr uint16_t NO_ENTRY_16 = 0xffffu;

// Bounds-checked little-endian readers over a byte buffer.
class Reader {
public:
    Reader(const uint8_t* p, size_t n) : data_(p), size_(n) {}
    bool u8(size_t o, uint8_t& v) const {
        if (o + 1 > size_) return false;
        v = data_[o];
        return true;
    }
    bool u16(size_t o, uint16_t& v) const {
        if (o + 2 > size_) return false;
        std::memcpy(&v, data_ + o, 2);
        return true;
    }
    bool u32(size_t o, uint32_t& v) const {
        if (o + 4 > size_) return false;
        std::memcpy(&v, data_ + o, 4);
        return true;
    }
    const uint8_t* at(size_t o) const { return data_ + o; }
    size_t size() const { return size_; }
private:
    const uint8_t* data_;
    size_t size_;
};

// Rank one ResTable_type chunk's config against the device locale; higher wins.
//   3  language and region both match       (zh + CN)
//   2  language matches, config has no region (zh)
//   1  config is locale-agnostic             (the default / "any" config)
//   0  config targets some other locale      (en, zh-HK, ...) -- skip it
//
// A localised app ships one entry per locale and the default config normally
// comes first in the table, so taking the first match always yielded the
// default (English) string.  Scoring every candidate and keeping the best fixes
// that while still falling back to the default config when nothing matches.
//
// Only the plain 2-char encoding is decoded.  A config using the packed
// 3-letter ISO-639-2 form (high bit of the first byte set) scores 0, so it is
// ignored rather than mis-read.
int ScoreConfigLocale(const Reader& r, size_t typeChunkOff) {
    uint8_t l0 = 0, l1 = 0, c0 = 0, c1 = 0;
    if (!r.u8(typeChunkOff + CONFIG_LANGUAGE_OFF, l0) ||
        !r.u8(typeChunkOff + CONFIG_LANGUAGE_OFF + 1, l1) ||
        !r.u8(typeChunkOff + CONFIG_COUNTRY_OFF, c0) ||
        !r.u8(typeChunkOff + CONFIG_COUNTRY_OFF + 1, c1)) {
        return 0;
    }
    if (l0 == 0 && l1 == 0) return 1;  // no language -> default config
    if (l0 & 0x80) return 0;           // packed 3-letter code, not decoded
    const DeviceLocale& want = GetDeviceLocale();
    if (want.language.size() != 2 ||
        l0 != static_cast<uint8_t>(want.language[0]) ||
        l1 != static_cast<uint8_t>(want.language[1])) {
        return 0;
    }
    if (c0 == 0 && c1 == 0) return 2;  // language-only config
    if (want.region.size() == 2 &&
        c0 == static_cast<uint8_t>(want.region[0]) &&
        c1 == static_cast<uint8_t>(want.region[1])) {
        return 3;
    }
    return 0;  // same language, different region
}

// Read a single string at `index` from a ResStringPool chunk located at
// `poolOff`. Returns false if out of range. Decodes both UTF-8 and UTF-16.
bool ReadPoolString(const Reader& r, size_t poolOff, uint32_t index, std::string& out) {
    uint32_t count = 0, flags = 0, strStart = 0;
    if (!r.u32(poolOff + 8, count) || !r.u32(poolOff + 16, flags) ||
        !r.u32(poolOff + 20, strStart)) {
        return false;
    }
    if (index >= count) return false;
    uint32_t entryOff = 0;
    if (!r.u32(poolOff + 28 + 4 * index, entryOff)) return false;
    size_t p = poolOff + strStart + entryOff;
    const bool utf8 = (flags & STRING_POOL_UTF8_FLAG) != 0;
    if (utf8) {
        // UTF-8: u8/u16 char count, then u8/u16 byte length, then bytes.
        uint8_t b = 0;
        if (!r.u8(p, b)) return false;
        p += 1;
        if (b & 0x80) { p += 1; }  // 2-byte char count
        uint8_t bl0 = 0;
        if (!r.u8(p, bl0)) return false;
        p += 1;
        uint32_t byteLen = bl0;
        if (bl0 & 0x80) {
            uint8_t bl1 = 0;
            if (!r.u8(p, bl1)) return false;
            byteLen = ((static_cast<uint32_t>(bl0) & 0x7f) << 8) | bl1;
            p += 1;
        }
        if (p + byteLen > r.size()) return false;
        out.assign(reinterpret_cast<const char*>(r.at(p)), byteLen);
        return true;
    }
    // UTF-16: u16/u32 char count, then char count * 2 bytes.
    uint16_t l0 = 0;
    if (!r.u16(p, l0)) return false;
    p += 2;
    uint32_t charLen = l0;
    if (l0 & 0x8000) {
        uint16_t l1 = 0;
        if (!r.u16(p, l1)) return false;
        charLen = ((static_cast<uint32_t>(l0) & 0x7fff) << 16) | l1;
        p += 2;
    }
    if (p + static_cast<size_t>(charLen) * 2 > r.size()) return false;
    out.clear();
    out.reserve(charLen);
    for (uint32_t i = 0; i < charLen; ++i) {
        uint16_t c = 0;
        if (!r.u16(p + 2 * i, c)) return false;
        // Resource paths are ASCII; narrow the BMP code unit. Non-ASCII (rare
        // in res paths) degrades to a low byte, which is acceptable here.
        out.push_back(static_cast<char>(c & 0xff));
    }
    return true;
}

// Decode the entry byte-offset (relative to entriesStart) for `entryIdx` in a
// ResTable_type chunk at `typeOff`, honoring sparse / offset16 / dense layout.
// Returns false when the entry is absent in this config variant.
bool EntryOffsetFor(const Reader& r, size_t typeOff, uint32_t entryIdx, uint32_t& outOff) {
    uint16_t headerSize = 0;
    uint8_t flags = 0;
    uint32_t entryCount = 0;
    if (!r.u16(typeOff + 2, headerSize) || !r.u8(typeOff + 9, flags) ||
        !r.u32(typeOff + 12, entryCount)) {
        return false;
    }
    const size_t arr = typeOff + headerSize;  // offset array starts after header
    if (flags & TYPE_FLAG_SPARSE) {
        // entryCount pairs of { u16 idx, u16 offset/4 }, sorted by idx.
        for (uint32_t i = 0; i < entryCount; ++i) {
            uint16_t idx = 0, off = 0;
            if (!r.u16(arr + 4 * i, idx) || !r.u16(arr + 4 * i + 2, off)) return false;
            if (idx == entryIdx) {
                outOff = static_cast<uint32_t>(off) * 4u;
                return true;
            }
        }
        return false;
    }
    if (flags & TYPE_FLAG_OFFSET16) {
        if (entryIdx >= entryCount) return false;
        uint16_t v = 0;
        if (!r.u16(arr + 2 * entryIdx, v)) return false;
        if (v == NO_ENTRY_16) return false;
        outOff = static_cast<uint32_t>(v) * 4u;
        return true;
    }
    // Dense u32 offsets.
    if (entryIdx >= entryCount) return false;
    uint32_t v = 0;
    if (!r.u32(arr + 4 * entryIdx, v)) return false;
    if (v == NO_ENTRY_32) return false;
    outOff = v;
    return true;
}

// Higher score = preferred. Raster strongly preferred over XML (adaptive/vector);
// among rasters, higher density wins.
int CandidateScore(const std::string& path) {
    int score = 0;
    if (path.size() >= 4 && path.compare(path.size() - 4, 4, ".xml") == 0) {
        score -= 1000;
    }
    struct { const char* tag; int rank; } kDensities[] = {
        {"-xxxhdpi", 6}, {"-xxhdpi", 5}, {"-xhdpi", 4}, {"-hdpi", 3},
        {"-tvdpi", 2}, {"-mdpi", 1}, {"-ldpi", 0}, {"-nodpi", 1},
    };
    for (const auto& d : kDensities) {
        if (path.find(d.tag) != std::string::npos) {
            score += d.rank * 10;
            break;
        }
    }
    return score;
}

// Read a named zip entry from an APK into memory.
bool ReadZipEntry(const std::string& apkPath, const std::string& entryName,
                  std::vector<uint8_t>& out) {
    unzFile zf = unzOpen(apkPath.c_str());
    if (zf == nullptr) return false;
    bool ok = false;
    if (unzLocateFile(zf, entryName.c_str(), 0) == UNZ_OK) {
        unz_file_info info{};
        if (unzGetCurrentFileInfo(zf, &info, nullptr, 0, nullptr, 0, nullptr, 0) == UNZ_OK &&
            unzOpenCurrentFile(zf) == UNZ_OK) {
            out.resize(info.uncompressed_size);
            int n = out.empty() ? 0 : unzReadCurrentFile(zf, out.data(), info.uncompressed_size);
            unzCloseCurrentFile(zf);
            ok = (n == static_cast<int>(info.uncompressed_size));
        }
    }
    unzClose(zf);
    return ok;
}

}  // namespace

bool ResolveResourceIdToFile(const std::string& apkPath, uint32_t resId,
                             std::string& outFilePath) {
    std::vector<uint8_t> arsc;
    if (!ReadZipEntry(apkPath, "resources.arsc", arsc) || arsc.size() < 12) {
        ARSC_LOGW("ResolveResourceIdToFile: cannot read resources.arsc from %{public}s",
                  apkPath.c_str());
        return false;
    }
    const Reader r(arsc.data(), arsc.size());

    uint16_t tableType = 0, tableHeaderSize = 0;
    if (!r.u16(0, tableType) || !r.u16(2, tableHeaderSize) || tableType != RES_TABLE_TYPE) {
        ARSC_LOGW("ResolveResourceIdToFile: not a RES_TABLE (type=0x%{public}04x)", tableType);
        return false;
    }

    const uint32_t wantPkg = (resId >> 24) & 0xff;
    const uint32_t wantType = (resId >> 16) & 0xff;
    const uint32_t wantEntry = resId & 0xffff;

    size_t globalPoolOff = 0;
    bool haveGlobalPool = false;
    std::vector<std::string> candidates;

    // Walk top-level chunks: the first string pool is the global value pool;
    // each matching package chunk contributes type chunks for our type id.
    size_t o = tableHeaderSize;
    while (o + 8 <= arsc.size()) {
        uint16_t ctype = 0, chsize = 0;
        uint32_t csize = 0;
        if (!r.u16(o, ctype) || !r.u16(o + 2, chsize) || !r.u32(o + 4, csize)) break;
        if (csize < 8 || o + csize > arsc.size()) break;

        if (ctype == RES_STRING_POOL_TYPE && !haveGlobalPool) {
            globalPoolOff = o;
            haveGlobalPool = true;
        } else if (ctype == RES_TABLE_PACKAGE_TYPE) {
            uint32_t pkgId = 0;
            if (r.u32(o + 8, pkgId) && pkgId == wantPkg) {
                // Iterate nested chunks for matching ResTable_type chunks.
                size_t no = o + chsize;
                const size_t end = o + csize;
                while (no + 8 <= end) {
                    uint16_t nt = 0;
                    uint32_t nsz = 0;
                    if (!r.u16(no, nt) || !r.u32(no + 4, nsz) || nsz < 8) break;
                    if (nt == RES_TABLE_TYPE_TYPE) {
                        uint8_t typeId = 0;
                        if (r.u8(no + 8, typeId) && typeId == wantType) {
                            uint32_t eoff = 0;
                            if (EntryOffsetFor(r, no, wantEntry, eoff)) {
                                uint32_t entriesStart = 0;
                                if (r.u32(no + 16, entriesStart)) {
                                    size_t ent = no + entriesStart + eoff;
                                    uint16_t esize = 0, eflags = 0;
                                    if (r.u16(ent, esize) && r.u16(ent + 2, eflags) &&
                                        !(eflags & ENTRY_FLAG_COMPLEX)) {
                                        size_t val = ent + esize;  // Res_value
                                        uint8_t vtype = 0;
                                        uint32_t vdata = 0;
                                        if (r.u8(val + 3, vtype) && r.u32(val + 4, vdata) &&
                                            vtype == RES_VALUE_TYPE_STRING && haveGlobalPool) {
                                            std::string path;
                                            if (ReadPoolString(r, globalPoolOff, vdata, path) &&
                                                !path.empty()) {
                                                candidates.push_back(std::move(path));
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    no += nsz;
                }
            }
        }
        o += csize;
    }

    if (candidates.empty()) {
        ARSC_LOGW("ResolveResourceIdToFile: 0x%{public}08x not found as a file in %{public}s",
                  resId, apkPath.c_str());
        return false;
    }

    // Pick the best candidate (highest-density raster).
    const std::string* best = &candidates[0];
    int bestScore = CandidateScore(*best);
    for (size_t i = 1; i < candidates.size(); ++i) {
        int s = CandidateScore(candidates[i]);
        if (s > bestScore) {
            bestScore = s;
            best = &candidates[i];
        }
    }
    outFilePath = *best;
    ARSC_LOGI("ResolveResourceIdToFile: 0x%{public}08x -> %{public}s (%{public}zu candidates)",
              resId, outFilePath.c_str(), candidates.size());
    return true;
}

bool ResolveResourceIdToString(const std::string& apkPath, uint32_t resId,
                               std::string& outValue) {
    std::vector<uint8_t> arsc;
    if (!ReadZipEntry(apkPath, "resources.arsc", arsc) || arsc.size() < 12) {
        ARSC_LOGW("ResolveResourceIdToString: cannot read resources.arsc from %{public}s",
                  apkPath.c_str());
        return false;
    }
    const Reader r(arsc.data(), arsc.size());

    uint16_t tableType = 0, tableHeaderSize = 0;
    if (!r.u16(0, tableType) || !r.u16(2, tableHeaderSize) || tableType != RES_TABLE_TYPE) {
        ARSC_LOGW("ResolveResourceIdToString: not a RES_TABLE (type=0x%{public}04x)", tableType);
        return false;
    }

    const uint32_t wantPkg = (resId >> 24) & 0xff;
    const uint32_t wantType = (resId >> 16) & 0xff;
    const uint32_t wantEntry = resId & 0xffff;

    size_t globalPoolOff = 0;
    bool haveGlobalPool = false;

    // Same top-level walk as ResolveResourceIdToFile, but instead of returning
    // the first string found, score every candidate's config against the device
    // locale and keep the best (see ScoreConfigLocale).  A localised app stores
    // one entry per locale under the same resource id; the default config comes
    // first, so "first wins" always produced the untranslated string.
    std::string bestValue;
    int bestScore = 0;

    size_t o = tableHeaderSize;
    while (o + 8 <= arsc.size()) {
        uint16_t ctype = 0, chsize = 0;
        uint32_t csize = 0;
        if (!r.u16(o, ctype) || !r.u16(o + 2, chsize) || !r.u32(o + 4, csize)) break;
        if (csize < 8 || o + csize > arsc.size()) break;

        if (ctype == RES_STRING_POOL_TYPE && !haveGlobalPool) {
            globalPoolOff = o;
            haveGlobalPool = true;
        } else if (ctype == RES_TABLE_PACKAGE_TYPE) {
            uint32_t pkgId = 0;
            if (r.u32(o + 8, pkgId) && pkgId == wantPkg) {
                size_t no = o + chsize;
                const size_t end = o + csize;
                while (no + 8 <= end) {
                    uint16_t nt = 0;
                    uint32_t nsz = 0;
                    if (!r.u16(no, nt) || !r.u32(no + 4, nsz) || nsz < 8) break;
                    if (nt == RES_TABLE_TYPE_TYPE) {
                        uint8_t typeId = 0;
                        const int score = (r.u8(no + 8, typeId) && typeId == wantType)
                                              ? ScoreConfigLocale(r, no)
                                              : 0;
                        if (score > bestScore) {
                            uint32_t eoff = 0;
                            if (EntryOffsetFor(r, no, wantEntry, eoff)) {
                                uint32_t entriesStart = 0;
                                if (r.u32(no + 16, entriesStart)) {
                                    size_t ent = no + entriesStart + eoff;
                                    uint16_t esize = 0, eflags = 0;
                                    if (r.u16(ent, esize) && r.u16(ent + 2, eflags) &&
                                        !(eflags & ENTRY_FLAG_COMPLEX)) {
                                        size_t val = ent + esize;  // Res_value
                                        uint8_t vtype = 0;
                                        uint32_t vdata = 0;
                                        if (r.u8(val + 3, vtype) && r.u32(val + 4, vdata) &&
                                            vtype == RES_VALUE_TYPE_STRING && haveGlobalPool) {
                                            std::string s;
                                            if (ReadPoolString(r, globalPoolOff, vdata, s) &&
                                                !s.empty()) {
                                                bestValue = std::move(s);
                                                bestScore = score;
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    no += nsz;
                }
            }
        }
        o += csize;
    }

    if (bestScore > 0) {
        outValue = std::move(bestValue);
        ARSC_LOGI("ResolveResourceIdToString: 0x%{public}08x -> %{public}s (config score %{public}d)",
                  resId, outValue.c_str(), bestScore);
        return true;
    }

    ARSC_LOGW("ResolveResourceIdToString: 0x%{public}08x not found as a string in %{public}s",
              resId, apkPath.c_str());
    return false;
}

namespace {

bool ReadPoolStringUtf8Safe(const Reader& r, size_t poolOff, uint32_t index, std::string& out) {
    uint32_t count = 0, flags = 0, strStart = 0;
    if (!r.u32(poolOff + 8, count) || !r.u32(poolOff + 16, flags) ||
        !r.u32(poolOff + 20, strStart)) {
        return false;
    }
    if (index >= count) return false;
    uint32_t entryOff = 0;
    if (!r.u32(poolOff + 28 + 4 * index, entryOff)) return false;
    size_t p = poolOff + strStart + entryOff;
    if (flags & STRING_POOL_UTF8_FLAG) {
        uint8_t b = 0;
        if (!r.u8(p, b)) return false;
        p += 1;
        if (b & 0x80) { p += 1; }
        uint8_t bl0 = 0;
        if (!r.u8(p, bl0)) return false;
        p += 1;
        uint32_t byteLen = bl0;
        if (bl0 & 0x80) {
            uint8_t bl1 = 0;
            if (!r.u8(p, bl1)) return false;
            byteLen = ((static_cast<uint32_t>(bl0) & 0x7f) << 8) | bl1;
            p += 1;
        }
        if (p + byteLen > r.size()) return false;
        out.assign(reinterpret_cast<const char*>(r.at(p)), byteLen);
        return true;
    }
    uint16_t l0 = 0;
    if (!r.u16(p, l0)) return false;
    p += 2;
    uint32_t charLen = l0;
    if (l0 & 0x8000) {
        uint16_t l1 = 0;
        if (!r.u16(p, l1)) return false;
        charLen = ((static_cast<uint32_t>(l0) & 0x7fff) << 16) | l1;
        p += 2;
    }
    if (p + static_cast<size_t>(charLen) * 2 > r.size()) return false;
    out.clear();
    out.reserve(charLen);
    for (uint32_t i = 0; i < charLen; ++i) {
        uint16_t c = 0;
        if (!r.u16(p + 2 * i, c)) return false;
        if (c < 0x80) {
            out.push_back(static_cast<char>(c));
        } else if (c < 0x800) {
            out.push_back(static_cast<char>(0xC0 | (c >> 6)));
            out.push_back(static_cast<char>(0x80 | (c & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xE0 | (c >> 12)));
            out.push_back(static_cast<char>(0x80 | ((c >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (c & 0x3F)));
        }
    }
    return true;
}

ArscStringScanStatus ScanAllStringsInTable(
    const Reader& r, uint16_t tableHeaderSize, uint32_t resId, int depth,
    std::vector<std::string>& outValues) {
    if (depth > 8 || resId == 0) {
        return ArscStringScanStatus::kError;
    }
    const uint32_t wantPkg = (resId >> 24) & 0xff;
    const uint32_t wantType = (resId >> 16) & 0xff;
    const uint32_t wantEntry = resId & 0xffff;

    size_t globalPoolOff = 0;
    bool haveGlobalPool = false;
    bool foundAny = false;

    size_t o = tableHeaderSize;
    while (o + 8 <= r.size()) {
        uint16_t ctype = 0, chsize = 0;
        uint32_t csize = 0;
        if (!r.u16(o, ctype) || !r.u16(o + 2, chsize) || !r.u32(o + 4, csize)) {
            return ArscStringScanStatus::kError;
        }
        if (csize < 8 || chsize < 8 || chsize > csize || o + csize > r.size()) {
            return ArscStringScanStatus::kError;
        }
        if (ctype == RES_STRING_POOL_TYPE && !haveGlobalPool) {
            globalPoolOff = o;
            haveGlobalPool = true;
        } else if (ctype == RES_TABLE_PACKAGE_TYPE) {
            uint32_t pkgId = 0;
            if (!r.u32(o + 8, pkgId)) {
                return ArscStringScanStatus::kError;
            }
            if ((pkgId & 0xff) == wantPkg) {
                size_t no = o + chsize;
                const size_t end = o + csize;
                while (no + 8 <= end) {
                    uint16_t nt = 0, nh = 0;
                    uint32_t nsz = 0;
                    if (!r.u16(no, nt) || !r.u16(no + 2, nh) || !r.u32(no + 4, nsz) ||
                        nsz < 8 || nh < 8 || nh > nsz || no + nsz > end) {
                        return ArscStringScanStatus::kError;
                    }
                    if (nt == RES_TABLE_TYPE_TYPE) {
                        uint8_t typeId = 0;
                        if (!r.u8(no + 8, typeId)) {
                            return ArscStringScanStatus::kError;
                        }
                        if (typeId == wantType) {
                            uint32_t eoff = 0;
                            if (EntryOffsetFor(r, no, wantEntry, eoff)) {
                                uint32_t entriesStart = 0;
                                if (!r.u32(no + 16, entriesStart)) {
                                    return ArscStringScanStatus::kError;
                                }
                                const size_t ent = no + entriesStart + eoff;
                                uint16_t esize = 0, eflags = 0;
                                if (!r.u16(ent, esize) || !r.u16(ent + 2, eflags) ||
                                    esize < 8 || (eflags & ENTRY_FLAG_COMPLEX) != 0) {
                                    return ArscStringScanStatus::kError;
                                }
                                const size_t val = ent + esize;
                                uint8_t vtype = 0;
                                uint32_t vdata = 0;
                                if (!r.u8(val + 3, vtype) || !r.u32(val + 4, vdata)) {
                                    return ArscStringScanStatus::kError;
                                }
                                if (vtype == RES_VALUE_TYPE_STRING) {
                                    if (!haveGlobalPool) {
                                        return ArscStringScanStatus::kError;
                                    }
                                    std::string s;
                                    if (!ReadPoolStringUtf8Safe(r, globalPoolOff, vdata, s)) {
                                        return ArscStringScanStatus::kError;
                                    }
                                    outValues.push_back(std::move(s));
                                    foundAny = true;
                                } else if (vtype == 0x01 /* TYPE_REFERENCE */) {
                                    if (vdata == 0 || vdata == resId) {
                                        return ArscStringScanStatus::kError;
                                    }
                                    auto sub = ScanAllStringsInTable(
                                        r, tableHeaderSize, vdata, depth + 1, outValues);
                                    if (sub != ArscStringScanStatus::kResolvedAllStrings) {
                                        return ArscStringScanStatus::kError;
                                    }
                                    foundAny = true;
                                } else {
                                    return ArscStringScanStatus::kError;
                                }
                            }
                        }
                    }
                    no += nsz;
                }
            }
        }
        o += csize;
    }
    if (!haveGlobalPool) {
        return ArscStringScanStatus::kError;
    }
    return foundAny ? ArscStringScanStatus::kResolvedAllStrings : ArscStringScanStatus::kAbsent;
}

}  // namespace

ArscStringScanStatus ResolveAllResourceStringsForId(
    const std::string& apkPath, uint32_t resId, std::vector<std::string>& outValues) {
    if (resId == 0) {
        return ArscStringScanStatus::kError;
    }
    unzFile zf = unzOpen(apkPath.c_str());
    if (zf == nullptr) {
        return ArscStringScanStatus::kError;
    }
    const int loc = unzLocateFile(zf, "resources.arsc", 0);
    if (loc == UNZ_END_OF_LIST_OF_FILE) {
        unzClose(zf);
        return ArscStringScanStatus::kAbsent;
    }
    if (loc != UNZ_OK) {
        unzClose(zf);
        return ArscStringScanStatus::kError;
    }
    unz_file_info info{};
    if (unzGetCurrentFileInfo(zf, &info, nullptr, 0, nullptr, 0, nullptr, 0) != UNZ_OK ||
        info.uncompressed_size < 12 || info.uncompressed_size > (64u * 1024u * 1024u) ||
        unzOpenCurrentFile(zf) != UNZ_OK) {
        unzClose(zf);
        return ArscStringScanStatus::kError;
    }
    std::vector<uint8_t> arsc(info.uncompressed_size);
    const int n = unzReadCurrentFile(zf, arsc.data(), static_cast<unsigned int>(arsc.size()));
    unzCloseCurrentFile(zf);
    unzClose(zf);
    if (n < 0 || static_cast<size_t>(n) != arsc.size()) {
        return ArscStringScanStatus::kError;
    }
    const Reader r(arsc.data(), arsc.size());
    uint16_t tableType = 0, tableHeaderSize = 0;
    uint32_t tableSize = 0;
    if (!r.u16(0, tableType) || !r.u16(2, tableHeaderSize) || !r.u32(4, tableSize) ||
        tableType != RES_TABLE_TYPE || tableHeaderSize < 12 || tableHeaderSize > arsc.size() ||
        tableSize > arsc.size()) {
        return ArscStringScanStatus::kError;
    }
    return ScanAllStringsInTable(r, tableHeaderSize, resId, 0, outValues);
}

// ============================================================================
// Starting window (splash) theme resolution
// ============================================================================
//
// Mirrors, at install time, what Android evaluates at launch time:
//   ActivityRecord.validateStartingWindowTheme  -> SplashSpec.show
//   ActivityRecord.isIconStylePreferred          -> SplashSpec.iconPreferred
//   SplashscreenContentDrawer.getWindowAttrs /
//     peekWindowBGColor / estimateWindowBGColor  -> SplashSpec.bgColor
//   SplashViewBuilder.build (custom icon)        -> SplashSpec.iconEntryPath
//
// Theme attributes live in style entries (FLAG_COMPLEX: ResTable_map_entry
// with an explicit parent id followed by ResTable_map items keyed by attr id).
// The chain crosses from the app package (0x7f) into framework-res.apk (0x01),
// so two tables are involved; both are loaded once per process and cached.
// Attr and default-theme ids are looked up BY NAME in the framework table so
// nothing depends on the numeric public ids of a particular AOSP release.

namespace {

// Res_value.dataType codes used below (ResourceTypes.h).
constexpr uint8_t  RV_TYPE_NULL        = 0x00;
constexpr uint8_t  RV_TYPE_REFERENCE   = 0x01;
constexpr uint8_t  RV_TYPE_ATTRIBUTE   = 0x02;
constexpr uint8_t  RV_TYPE_INT_DEC     = 0x10;
constexpr uint8_t  RV_TYPE_INT_HEX     = 0x11;
constexpr uint8_t  RV_TYPE_INT_BOOLEAN = 0x12;
constexpr uint8_t  RV_TYPE_COLOR_ARGB8 = 0x1c;
constexpr uint8_t  RV_TYPE_COLOR_RGB8  = 0x1d;
constexpr uint8_t  RV_TYPE_COLOR_ARGB4 = 0x1e;
constexpr uint8_t  RV_TYPE_COLOR_RGB4  = 0x1f;

// ResTable_package header offsets (relative to the package chunk start).
constexpr size_t PKG_ID_OFF          = 8;
constexpr size_t PKG_TYPE_STRINGS_OFF = 268;
constexpr size_t PKG_KEY_STRINGS_OFF  = 276;

// ResTable_type: config at +20 (u32 size first), entriesStart at +16.
constexpr size_t TYPE_CONFIG_OFF      = 20;
constexpr size_t TYPE_ENTRIES_START_OFF = 16;

// ResTable_entry: size(2) flags(2) key(4); map entries add parent(4) count(4);
// each ResTable_map item is name(4) + Res_value(8).
constexpr size_t ENTRY_KEY_OFF   = 4;
constexpr size_t MAP_PARENT_OFF  = 8;
constexpr size_t MAP_COUNT_OFF   = 12;
constexpr size_t MAP_ITEMS_OFF   = 16;
constexpr size_t MAP_ITEM_SIZE   = 12;

constexpr int    kMaxThemeDepth  = 32;   // parent-chain / reference bound
constexpr uint32_t kSplashDefaultBg = 0xFFFFFFFFu;  // WM Shell splash_screen_bg_light

struct ResValue8 {
    uint8_t  type = RV_TYPE_NULL;
    uint32_t data = 0;
};

// One loaded resources.arsc with a per-package index of its type chunks.
class ArscTable {
public:
    bool Load(const std::string& apkPath) {
        path_ = apkPath;
        if (!ReadZipEntry(apkPath, "resources.arsc", buf_) || buf_.size() < 12) {
            ARSC_LOGW("ArscTable: cannot read resources.arsc from %{public}s", apkPath.c_str());
            return false;
        }
        const Reader r(buf_.data(), buf_.size());
        uint16_t tableType = 0, tableHeaderSize = 0;
        if (!r.u16(0, tableType) || !r.u16(2, tableHeaderSize) || tableType != RES_TABLE_TYPE) {
            ARSC_LOGW("ArscTable: not a RES_TABLE in %{public}s", apkPath.c_str());
            return false;
        }
        size_t o = tableHeaderSize;
        while (o + 8 <= buf_.size()) {
            uint16_t ctype = 0, chsize = 0;
            uint32_t csize = 0;
            if (!r.u16(o, ctype) || !r.u16(o + 2, chsize) || !r.u32(o + 4, csize)) break;
            if (csize < 8 || o + csize > buf_.size()) break;
            if (ctype == RES_STRING_POOL_TYPE && !haveGlobalPool_) {
                globalPoolOff_ = o;
                haveGlobalPool_ = true;
            } else if (ctype == RES_TABLE_PACKAGE_TYPE) {
                Package pkg;
                uint32_t id = 0, ts = 0, ks = 0;
                if (!r.u32(o + PKG_ID_OFF, id) || !r.u32(o + PKG_TYPE_STRINGS_OFF, ts) ||
                    !r.u32(o + PKG_KEY_STRINGS_OFF, ks)) {
                    o += csize;
                    continue;
                }
                pkg.id = id & 0xff;
                pkg.typeStringsOff = o + ts;
                pkg.keyStringsOff = o + ks;
                size_t no = o + chsize;
                const size_t end = o + csize;
                while (no + 8 <= end) {
                    uint16_t nt = 0;
                    uint32_t nsz = 0;
                    if (!r.u16(no, nt) || !r.u32(no + 4, nsz) || nsz < 8 || no + nsz > end) break;
                    if (nt == RES_TABLE_TYPE_TYPE) {
                        uint8_t typeId = 0;
                        if (r.u8(no + 8, typeId) && typeId != 0) {
                            pkg.types.push_back({typeId, no, IsDefaultConfig(r, no)});
                        }
                    }
                    no += nsz;
                }
                packages_.push_back(std::move(pkg));
            }
            o += csize;
        }
        return haveGlobalPool_ && !packages_.empty();
    }

    const std::string& path() const { return path_; }

    // Non-complex value of `resId`; the default-config variant wins, else the
    // first variant that has the entry.
    bool ReadValue(uint32_t resId, ResValue8& out) const {
        size_t ent = 0;
        uint16_t esize = 0, eflags = 0;
        if (!FindEntry(resId, ent, esize, eflags) || (eflags & ENTRY_FLAG_COMPLEX)) return false;
        const Reader r(buf_.data(), buf_.size());
        const size_t val = ent + esize;
        return r.u8(val + 3, out.type) && r.u32(val + 4, out.data);
    }

    // Complex (style / attr) entry: parent id and the (attr id -> value) items.
    bool ReadMap(uint32_t resId, uint32_t& parent,
                 std::vector<std::pair<uint32_t, ResValue8>>& items) const {
        size_t ent = 0;
        uint16_t esize = 0, eflags = 0;
        if (!FindEntry(resId, ent, esize, eflags) || !(eflags & ENTRY_FLAG_COMPLEX)) return false;
        const Reader r(buf_.data(), buf_.size());
        uint32_t count = 0;
        if (!r.u32(ent + MAP_PARENT_OFF, parent) || !r.u32(ent + MAP_COUNT_OFF, count)) return false;
        if (count > 4096) return false;  // sanity: no style has thousands of items
        items.clear();
        items.reserve(count);
        for (uint32_t i = 0; i < count; ++i) {
            const size_t item = ent + MAP_ITEMS_OFF + static_cast<size_t>(i) * MAP_ITEM_SIZE;
            uint32_t name = 0;
            ResValue8 v;
            if (!r.u32(item, name) || !r.u8(item + 4 + 3, v.type) || !r.u32(item + 8, v.data)) {
                return false;
            }
            items.emplace_back(name, v);
        }
        return true;
    }

    // String from the global value pool (file paths, string values).
    bool ReadGlobalString(uint32_t index, std::string& out) const {
        if (!haveGlobalPool_) return false;
        const Reader r(buf_.data(), buf_.size());
        return ReadPoolString(r, globalPoolOff_, index, out);
    }

    // Resource id of `typeName`/`keyName` in package `pkgId`, 0 when absent.
    // Walks every type chunk of that type and compares entry key names.
    uint32_t FindIdByName(uint8_t pkgId, const std::string& typeName,
                          const std::string& keyName) const {
        const Package* pkg = PackageFor(pkgId);
        if (!pkg) return 0;
        const Reader r(buf_.data(), buf_.size());
        // Type id = 1 + index of the name in the package's type string pool.
        uint32_t typeCount = 0;
        if (!r.u32(pkg->typeStringsOff + 8, typeCount) || typeCount > 255) return 0;
        uint8_t typeId = 0;
        for (uint32_t i = 0; i < typeCount; ++i) {
            std::string s;
            if (ReadPoolString(r, pkg->typeStringsOff, i, s) && s == typeName) {
                typeId = static_cast<uint8_t>(i + 1);
                break;
            }
        }
        if (typeId == 0) return 0;
        for (const TypeChunk& tc : pkg->types) {
            if (tc.typeId != typeId) continue;
            uint16_t headerSize = 0;
            uint8_t flags = 0;
            uint32_t entryCount = 0, entriesStart = 0;
            if (!r.u16(tc.off + 2, headerSize) || !r.u8(tc.off + 9, flags) ||
                !r.u32(tc.off + 12, entryCount) || !r.u32(tc.off + TYPE_ENTRIES_START_OFF, entriesStart)) {
                continue;
            }
            if (entryCount > 65535) continue;
            const size_t arr = tc.off + headerSize;
            for (uint32_t i = 0; i < entryCount; ++i) {
                uint32_t idx = i, eoff = 0;
                if (flags & TYPE_FLAG_SPARSE) {
                    uint16_t sidx = 0, soff = 0;
                    if (!r.u16(arr + 4 * i, sidx) || !r.u16(arr + 4 * i + 2, soff)) break;
                    idx = sidx;
                    eoff = static_cast<uint32_t>(soff) * 4u;
                } else if (!EntryOffsetFor(r, tc.off, i, eoff)) {
                    continue;
                }
                const size_t ent = tc.off + entriesStart + eoff;
                uint32_t key = 0;
                std::string name;
                if (r.u32(ent + ENTRY_KEY_OFF, key) &&
                    ReadPoolString(r, pkg->keyStringsOff, key, name) && name == keyName) {
                    return (static_cast<uint32_t>(pkgId) << 24) |
                           (static_cast<uint32_t>(typeId) << 16) | (idx & 0xffff);
                }
            }
        }
        return 0;
    }

private:
    struct TypeChunk {
        uint8_t typeId;
        size_t off;
        bool defaultConfig;
    };
    struct Package {
        uint8_t id = 0;
        size_t typeStringsOff = 0;
        size_t keyStringsOff = 0;
        std::vector<TypeChunk> types;
    };

    // A ResTable_config whose every byte after `size` is zero is the default
    // (unqualified) variant -- the one Android's AttributeCache would pick for a
    // style in the absence of a matching qualifier.
    static bool IsDefaultConfig(const Reader& r, size_t typeOff) {
        uint32_t cfgSize = 0;
        if (!r.u32(typeOff + TYPE_CONFIG_OFF, cfgSize) || cfgSize < 4 || cfgSize > 128) return false;
        if (typeOff + TYPE_CONFIG_OFF + cfgSize > r.size()) return false;
        for (size_t i = 4; i < cfgSize; ++i) {
            if (*r.at(typeOff + TYPE_CONFIG_OFF + i) != 0) return false;
        }
        return true;
    }

    const Package* PackageFor(uint8_t pkgId) const {
        for (const Package& p : packages_) {
            if (p.id == pkgId) return &p;
        }
        return nullptr;
    }

    bool FindEntry(uint32_t resId, size_t& entOff, uint16_t& esize, uint16_t& eflags) const {
        const Package* pkg = PackageFor(static_cast<uint8_t>((resId >> 24) & 0xff));
        if (!pkg) return false;
        const uint8_t wantType = static_cast<uint8_t>((resId >> 16) & 0xff);
        const uint32_t wantEntry = resId & 0xffff;
        const Reader r(buf_.data(), buf_.size());
        size_t fallback = 0;
        uint16_t fbSize = 0, fbFlags = 0;
        bool haveFallback = false;
        for (const TypeChunk& tc : pkg->types) {
            if (tc.typeId != wantType) continue;
            uint32_t eoff = 0, entriesStart = 0;
            if (!EntryOffsetFor(r, tc.off, wantEntry, eoff) ||
                !r.u32(tc.off + TYPE_ENTRIES_START_OFF, entriesStart)) {
                continue;
            }
            const size_t ent = tc.off + entriesStart + eoff;
            uint16_t sz = 0, fl = 0;
            if (!r.u16(ent, sz) || !r.u16(ent + 2, fl)) continue;
            if (tc.defaultConfig) {
                entOff = ent;
                esize = sz;
                eflags = fl;
                return true;
            }
            if (!haveFallback) {
                fallback = ent;
                fbSize = sz;
                fbFlags = fl;
                haveFallback = true;
            }
        }
        if (!haveFallback) return false;
        entOff = fallback;
        esize = fbSize;
        eflags = fbFlags;
        return true;
    }

    std::string path_;
    std::vector<uint8_t> buf_;
    size_t globalPoolOff_ = 0;
    bool haveGlobalPool_ = false;
    std::vector<Package> packages_;
};

// Process-wide table cache: the framework table is shared by every install,
// the app table is reused across the Activities of one APK.  Bounded so a
// long-lived foundation/installd process does not accumulate arsc buffers.
std::mutex gTableLock;
std::map<std::string, std::shared_ptr<ArscTable>> gTables;

std::shared_ptr<ArscTable> TableFor(const std::string& apkPath) {
    std::lock_guard<std::mutex> g(gTableLock);
    auto it = gTables.find(apkPath);
    if (it != gTables.end()) return it->second;
    if (gTables.size() >= 3) {
        for (auto e = gTables.begin(); e != gTables.end();) {
            e = (e->first == kFrameworkResApkPath) ? std::next(e) : gTables.erase(e);
        }
    }
    auto t = std::make_shared<ArscTable>();
    if (!t->Load(apkPath)) return nullptr;   // not cached: the next call retries
    gTables[apkPath] = t;
    return t;
}

// Framework attr ids and default themes, looked up by name once per process.
struct FrameworkIds {
    bool ok = false;
    uint32_t windowIsTranslucent = 0, windowIsFloating = 0, windowShowWallpaper = 0,
             windowDisablePreview = 0, windowSplashScreenBackground = 0, windowBackground = 0,
             windowSplashScreenAnimatedIcon = 0, windowSplashScreenBehavior = 0,
             attrColor = 0, attrDrawable = 0, themeDefault = 0, themeHolo = 0;
};

const FrameworkIds& GetFrameworkIds(const ArscTable& fw) {
    static const FrameworkIds kIds = [&fw] {
        FrameworkIds f;
        auto attr = [&fw](const char* n) { return fw.FindIdByName(0x01, "attr", n); };
        f.windowIsTranslucent = attr("windowIsTranslucent");
        f.windowIsFloating = attr("windowIsFloating");
        f.windowShowWallpaper = attr("windowShowWallpaper");
        f.windowDisablePreview = attr("windowDisablePreview");
        f.windowSplashScreenBackground = attr("windowSplashScreenBackground");
        f.windowBackground = attr("windowBackground");
        f.windowSplashScreenAnimatedIcon = attr("windowSplashScreenAnimatedIcon");
        f.windowSplashScreenBehavior = attr("windowSplashScreenBehavior");
        f.attrColor = attr("color");
        f.attrDrawable = attr("drawable");
        f.themeDefault = fw.FindIdByName(0x01, "style", "Theme");
        f.themeHolo = fw.FindIdByName(0x01, "style", "Theme.Holo");
        // The four validate* booleans and windowBackground exist in every AOSP
        // release; the splash attrs only from S -- their absence is tolerated.
        f.ok = f.windowIsTranslucent && f.windowIsFloating && f.windowShowWallpaper &&
               f.windowDisablePreview && f.windowBackground && f.attrColor && f.themeHolo;
        ARSC_LOGI("splash: framework ids translucent=0x%{public}08x bg=0x%{public}08x "
                  "splashBg=0x%{public}08x icon=0x%{public}08x behavior=0x%{public}08x "
                  "Theme=0x%{public}08x Theme.Holo=0x%{public}08x ok=%{public}d",
                  f.windowIsTranslucent, f.windowBackground, f.windowSplashScreenBackground,
                  f.windowSplashScreenAnimatedIcon, f.windowSplashScreenBehavior, f.themeDefault,
                  f.themeHolo, f.ok ? 1 : 0);
        return f;
    }();
    return kIds;
}

// Everything a theme attribute can resolve to once references are followed.
struct Resolved {
    enum Kind { NONE, COLOR, BOOL, INT, FILE } kind = NONE;
    uint32_t u = 0;        // ARGB8 colour / bool / int
    std::string path;      // FILE: zip entry inside `pkgApk`
    std::string pkgApk;    // FILE: which APK holds the entry
};

class ThemeResolver {
public:
    ThemeResolver(std::shared_ptr<ArscTable> app, std::shared_ptr<ArscTable> fw)
        : app_(std::move(app)), fw_(std::move(fw)) {}

    // Value of `attrId` searching `themeId` and its parents.
    bool LookupThemeAttr(uint32_t themeId, uint32_t attrId, ResValue8& out) const {
        uint32_t cur = themeId;
        for (int depth = 0; depth < kMaxThemeDepth && cur != 0; ++depth) {
            const ArscTable* t = TableOf(cur);
            if (!t) return false;
            uint32_t parent = 0;
            std::vector<std::pair<uint32_t, ResValue8>> items;
            if (!t->ReadMap(cur, parent, items)) return false;
            for (const auto& it : items) {
                if (it.first == attrId) {
                    out = it.second;
                    return true;
                }
            }
            cur = parent;
        }
        return false;
    }

    // Follow ?attr and @ref until a concrete value.
    bool Resolve(ResValue8 v, uint32_t themeId, Resolved& out, int depth = 0) const {
        if (depth > kMaxThemeDepth) return false;
        switch (v.type) {
            case RV_TYPE_ATTRIBUTE: {
                ResValue8 next;
                if (v.data == 0 || !LookupThemeAttr(themeId, v.data, next)) return false;
                return Resolve(next, themeId, out, depth + 1);
            }
            case RV_TYPE_REFERENCE: {
                if (v.data == 0) return false;
                const ArscTable* t = TableOf(v.data);
                if (!t) return false;
                ResValue8 next;
                if (!t->ReadValue(v.data, next)) return false;   // complex targets (attr/style) stop here
                if (next.type == RES_VALUE_TYPE_STRING) {
                    std::string s;
                    if (!t->ReadGlobalString(next.data, s) || s.empty()) return false;
                    out.kind = Resolved::FILE;
                    out.path = s;
                    out.pkgApk = t->path();
                    return true;
                }
                return Resolve(next, themeId, out, depth + 1);
            }
            case RV_TYPE_COLOR_ARGB8:
                out.kind = Resolved::COLOR; out.u = v.data; return true;
            case RV_TYPE_COLOR_RGB8:
                out.kind = Resolved::COLOR; out.u = 0xFF000000u | (v.data & 0x00FFFFFFu); return true;
            case RV_TYPE_COLOR_ARGB4: {
                const uint32_t a = (v.data >> 12) & 0xF, r = (v.data >> 8) & 0xF,
                               g = (v.data >> 4) & 0xF, b = v.data & 0xF;
                out.kind = Resolved::COLOR;
                out.u = (a * 0x11u << 24) | (r * 0x11u << 16) | (g * 0x11u << 8) | (b * 0x11u);
                return true;
            }
            case RV_TYPE_COLOR_RGB4: {
                const uint32_t r = (v.data >> 8) & 0xF, g = (v.data >> 4) & 0xF, b = v.data & 0xF;
                out.kind = Resolved::COLOR;
                out.u = 0xFF000000u | (r * 0x11u << 16) | (g * 0x11u << 8) | (b * 0x11u);
                return true;
            }
            case RV_TYPE_INT_BOOLEAN:
                out.kind = Resolved::BOOL; out.u = v.data != 0 ? 1 : 0; return true;
            case RV_TYPE_INT_DEC:
            case RV_TYPE_INT_HEX:
                out.kind = Resolved::INT; out.u = v.data; return true;
            default:
                return false;
        }
    }

    bool ThemeBool(uint32_t themeId, uint32_t attrId, bool def) const {
        ResValue8 v;
        Resolved r;
        if (attrId == 0 || !LookupThemeAttr(themeId, attrId, v) || !Resolve(v, themeId, r)) return def;
        return r.kind == Resolved::BOOL ? (r.u != 0) : def;
    }

    // Colour of a drawable XML: <color android:color>, <shape><solid android:color>,
    // or the first <item android:drawable="@..."> of a <layer-list>/<selector>
    // (that is what Android's DrawableColorTester sees for those drawables).
    // Bitmaps, vectors and anything else yield false, i.e. the system default.
    bool DrawableXmlColor(const Resolved& file, uint32_t themeId, uint32_t& outColor,
                          int depth) const {
        if (depth > 4) return false;
        const FrameworkIds& ids = GetFrameworkIds(*fw_);
        if (file.path.size() < 4 || file.path.compare(file.path.size() - 4, 4, ".xml") != 0) return false;
        std::vector<uint8_t> xml;
        if (!ReadZipEntry(file.pkgApk, file.path, xml) || xml.empty()) return false;
        AxmlParser p;
        if (p.setTo(xml.data(), xml.size()) != 0) return false;
        int tags = 0;
        for (AxmlParser::EventCode ev = p.next(); ev != AxmlParser::EC_END_DOCUMENT &&
             ev != AxmlParser::EC_BAD_DOCUMENT && tags < 64; ev = p.next()) {
            if (ev != AxmlParser::EC_START_TAG) continue;
            ++tags;
            const char* name = p.getElementName();
            if (!name) continue;
            const std::string tag(name);
            if (tag == "bitmap" || tag == "vector" || tag == "animated-vector" || tag == "nine-patch") {
                return false;
            }
            const bool colorTag = (tag == "color" || tag == "solid");
            const bool refTag = (tag == "item");
            if (!colorTag && !refTag) continue;
            const uint32_t want = colorTag ? ids.attrColor : ids.attrDrawable;
            for (size_t i = 0; i < p.getAttributeCount(); ++i) {
                if (p.getAttributeNameResID(i) != want) continue;
                ResValue rv{};
                if (p.getAttributeValue(i, &rv) != 0) continue;
                Resolved r;
                if (!Resolve(ResValue8{rv.dataType, rv.data}, themeId, r)) return false;
                if (r.kind == Resolved::COLOR) {
                    outColor = r.u;
                    return true;
                }
                if (r.kind == Resolved::FILE) return DrawableXmlColor(r, themeId, outColor, depth + 1);
                return false;
            }
        }
        return false;
    }

private:
    const ArscTable* TableOf(uint32_t resId) const {
        const uint8_t pkg = static_cast<uint8_t>((resId >> 24) & 0xff);
        if (pkg == 0x01) return fw_.get();
        if (pkg == 0x7f) return app_.get();
        return nullptr;   // shared / overlay packages: not supported
    }

    std::shared_ptr<ArscTable> app_;
    std::shared_ptr<ArscTable> fw_;
};

}  // namespace

namespace {
// Memo of resolved specs: the result depends only on (apk, theme, targetSdk),
// and an app declares far fewer themes than Activities (head-line: 144 themes
// for 1038 Activities; measured 19 s per pass without the memo).  Cleared
// alongside the table cache so a re-installed APK is never served stale.
std::map<std::string, SplashSpec> gSplashMemo;
std::string gSplashMemoApk;
bool ResolveSplashSpecUncached(const std::string& apkPath, uint32_t themeId, int32_t targetSdk,
                               SplashSpec& out);
}  // namespace

bool ResolveSplashSpec(const std::string& apkPath, uint32_t themeId, int32_t targetSdk,
                       SplashSpec& out) {
    out = SplashSpec();   // Android defaults: show, #FFFFFF, no icon preference, app icon
    const std::string memoKey = std::to_string(themeId) + "/" + std::to_string(targetSdk);
    {
        std::lock_guard<std::mutex> g(gTableLock);
        if (gSplashMemoApk == apkPath) {
            auto it = gSplashMemo.find(memoKey);
            if (it != gSplashMemo.end()) {
                out = it->second;
                return out.resolved;
            }
        } else {
            gSplashMemo.clear();
            gSplashMemoApk = apkPath;
        }
    }
    const bool ok = ResolveSplashSpecUncached(apkPath, themeId, targetSdk, out);
    std::lock_guard<std::mutex> g(gTableLock);
    if (gSplashMemoApk == apkPath && gSplashMemo.size() < 4096) gSplashMemo[memoKey] = out;
    return ok;
}

namespace {
bool ResolveSplashSpecUncached(const std::string& apkPath, uint32_t themeId, int32_t targetSdk,
                               SplashSpec& out) {
    std::shared_ptr<ArscTable> fw = TableFor(kFrameworkResApkPath);
    std::shared_ptr<ArscTable> app = TableFor(apkPath);
    if (!fw || !app) {
        ARSC_LOGW("splash: tables unavailable (fw=%{public}d app=%{public}d) -> defaults",
                  fw ? 1 : 0, app ? 1 : 0);
        return false;
    }
    const FrameworkIds& ids = GetFrameworkIds(*fw);
    if (!ids.ok) {
        ARSC_LOGW("splash: framework attr ids incomplete -> defaults");
        return false;
    }
    ThemeResolver tr(app, fw);

    // ActivityRecord: theme 0 -> Theme (pre-HONEYCOMB) or Theme.Holo.
    uint32_t theme = themeId;
    if (theme == 0) theme = (targetSdk < 11 && ids.themeDefault) ? ids.themeDefault : ids.themeHolo;

    // validateStartingWindowTheme.  windowShowWallpaper counts as "no starting
    // window" unconditionally: on this device the wallpaper target always exists.
    const bool translucent = tr.ThemeBool(theme, ids.windowIsTranslucent, false);
    const bool floating = tr.ThemeBool(theme, ids.windowIsFloating, false);
    const bool wallpaper = tr.ThemeBool(theme, ids.windowShowWallpaper, false);
    const bool disablePreview = tr.ThemeBool(theme, ids.windowDisablePreview, false);
    out.show = !(translucent || floating || wallpaper || disablePreview);

    // isIconStylePreferred: windowSplashScreenBehavior == icon_preferred (1).
    {
        ResValue8 v;
        Resolved r;
        if (ids.windowSplashScreenBehavior && tr.LookupThemeAttr(theme, ids.windowSplashScreenBehavior, v) &&
            tr.Resolve(v, theme, r) && r.kind == Resolved::INT) {
            out.iconPreferred = (r.u == 1);
        }
    }

    // peekWindowBGColor: windowSplashScreenBackground, else windowBackground.
    bool haveColor = false;
    uint32_t color = kSplashDefaultBg;
    {
        ResValue8 v;
        Resolved r;
        if (ids.windowSplashScreenBackground &&
            tr.LookupThemeAttr(theme, ids.windowSplashScreenBackground, v) &&
            tr.Resolve(v, theme, r) && r.kind == Resolved::COLOR && (r.u >> 24) != 0) {
            color = r.u;
            haveColor = true;
        }
    }
    if (!haveColor) {
        ResValue8 v;
        Resolved r;
        if (tr.LookupThemeAttr(theme, ids.windowBackground, v) && tr.Resolve(v, theme, r)) {
            if (r.kind == Resolved::COLOR) {
                color = r.u;
                haveColor = true;
            } else if (r.kind == Resolved::FILE) {
                haveColor = tr.DrawableXmlColor(r, theme, color, 0);
            }
        }
    }
    // estimateWindowBGColor: a translucent background cannot be drawn -> default.
    if (haveColor && (color >> 24) != 0xFF) {
        haveColor = false;
        color = kSplashDefaultBg;
    }
    out.bgColor = haveColor ? color : kSplashDefaultBg;

    // Custom splash icon: only a raster file can be handed to OH as-is.
    if (ids.windowSplashScreenAnimatedIcon) {
        ResValue8 v;
        Resolved r;
        if (tr.LookupThemeAttr(theme, ids.windowSplashScreenAnimatedIcon, v) && tr.Resolve(v, theme, r) &&
            r.kind == Resolved::FILE && r.pkgApk == apkPath && r.path.size() > 4 &&
            r.path.compare(r.path.size() - 4, 4, ".png") == 0) {
            out.iconEntryPath = r.path;
        }
    }
    out.resolved = true;
    return true;
}
}  // namespace

}  // namespace oh_adapter
