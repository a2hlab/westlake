/*
 * axml_parser.cpp
 *
 * Standalone AXML parser (no libandroidfw dependency). See header for scope.
 */
#include "axml_parser.h"

#include <cstring>
#include <hilog/log.h>

#undef LOG_DOMAIN
#undef LOG_TAG
#define LOG_DOMAIN OH_ADAPTER_DOMAIN_NATIVE
#define LOG_TAG    "AxmlParser"

#include "oh_adapter_log.h"   // LOGD/LOGI/LOGW/LOGE, gated (debug_bridge_design_v2 3.6)
#define AXML_LOGI(...) LOGD(__VA_ARGS__)
#define AXML_LOGE(...) LOGE(__VA_ARGS__)

namespace oh_adapter {

namespace {

// ---------- AXML chunk type constants (mirror AOSP ResourceTypes.h) ----------
constexpr uint16_t RES_NULL_TYPE              = 0x0000;
constexpr uint16_t RES_STRING_POOL_TYPE       = 0x0001;
constexpr uint16_t RES_TABLE_TYPE             = 0x0002;
constexpr uint16_t RES_XML_TYPE               = 0x0003;
constexpr uint16_t RES_XML_FIRST_CHUNK_TYPE   = 0x0100;
constexpr uint16_t RES_XML_START_NAMESPACE_TYPE = 0x0100;
constexpr uint16_t RES_XML_END_NAMESPACE_TYPE   = 0x0101;
constexpr uint16_t RES_XML_START_ELEMENT_TYPE   = 0x0102;
constexpr uint16_t RES_XML_END_ELEMENT_TYPE     = 0x0103;
constexpr uint16_t RES_XML_CDATA_TYPE           = 0x0104;
constexpr uint16_t RES_XML_LAST_CHUNK_TYPE      = 0x017f;
constexpr uint16_t RES_XML_RESOURCE_MAP_TYPE    = 0x0180;

// String pool flags
constexpr uint32_t SORTED_FLAG = 1 << 0;
constexpr uint32_t UTF8_FLAG   = 1 << 8;

// ---------- Little-endian readers ----------
inline uint16_t read16(const uint8_t* p) { return p[0] | (uint16_t(p[1]) << 8); }
inline uint32_t read32(const uint8_t* p) {
    return p[0] | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}

// ---------- AOSP string pool length encoding ----------
// UTF-16: uint16_t length; if high bit set, the next uint16_t holds extra length.
// UTF-8: uint8_t length; if high bit set, next uint8_t holds extra length. Two
// length fields are emitted: the first is UTF-16 character count (we ignore),
// the second is the UTF-8 byte count. AOSP comment: see ResStringPool::stringAt.
// The decoded length is wider than its prefix (AOSP decodeLength): 15 / 31 bits.
// Each reads only inside [p, end): false when the prefix does not fit.
static bool parseUtf16Len(const uint8_t*& p, const uint8_t* end, size_t* outLen) {
    if (end - p < 2) return false;
    size_t v = read16(p);
    p += 2;
    if (v & 0x8000) {
        if (end - p < 2) return false;
        v = ((v & 0x7fff) << 16) | read16(p);
        p += 2;
    }
    *outLen = v;
    return true;
}
static bool parseUtf8Len(const uint8_t*& p, const uint8_t* end, size_t* outLen) {
    if (end - p < 1) return false;
    size_t v = *p++;
    if (v & 0x80) {
        if (end - p < 1) return false;
        v = ((v & 0x7f) << 8) | *p++;
    }
    *outLen = v;
    return true;
}

// UTF-16 → UTF-8, including surrogate pair handling for code points > U+FFFF.
// High surrogate 0xD800-0xDBFF combines with low surrogate 0xDC00-0xDFFF into
// a 21-bit code point that emits as 4-byte UTF-8 (covers emoji, 4-byte CJK,
// historic scripts).  src holds cnt little-endian units, read bytewise (a pool
// need not be 2-aligned).
static std::string utf16ToUtf8(const uint8_t* src, size_t cnt) {
    std::string out;
    out.reserve(cnt);
    for (size_t i = 0; i < cnt; ++i) {
        uint32_t c = read16(src + 2 * i);
        if (c >= 0xD800 && c <= 0xDBFF && i + 1 < cnt) {
            uint16_t low = read16(src + 2 * (i + 1));
            if (low >= 0xDC00 && low <= 0xDFFF) {
                c = 0x10000 + (((c - 0xD800) << 10) | (low - 0xDC00));
                ++i;
            }
            // Otherwise leave as lone high surrogate; emit as 3-byte UTF-8 below.
        }
        if (c < 0x80) {
            out.push_back(char(c));
        } else if (c < 0x800) {
            out.push_back(char(0xC0 | (c >> 6)));
            out.push_back(char(0x80 | (c & 0x3F)));
        } else if (c < 0x10000) {
            out.push_back(char(0xE0 | (c >> 12)));
            out.push_back(char(0x80 | ((c >> 6) & 0x3F)));
            out.push_back(char(0x80 | (c & 0x3F)));
        } else {
            out.push_back(char(0xF0 | (c >> 18)));
            out.push_back(char(0x80 | ((c >> 12) & 0x3F)));
            out.push_back(char(0x80 | ((c >> 6) & 0x3F)));
            out.push_back(char(0x80 | (c & 0x3F)));
        }
    }
    return out;
}

}  // namespace

int AxmlParser::setTo(const void* data, size_t size) {
    // A reused parser never points into a previous buffer: every piece of parse state is reset first.
    isUtf8_ = false;
    stringOffsets_.clear();
    strings_ = nullptr;
    stringsSize_ = 0;
    resourceMap_.clear();
    stringCache_.clear();
    stringCached_.clear();
    stringMissing_.clear();
    cur_ = nullptr;
    end_ = nullptr;
    event_ = EC_NOT_STARTED;
    curNameRef_ = -1;
    curAttrs_ = nullptr;
    curAttrSize_ = 0;
    curAttrCount_ = 0;

    const uint8_t* p = static_cast<const uint8_t*>(data);
    if (p == nullptr || size < 8) {   // AOSP ResXMLTree::setTo -> preInit: no data -> BAD_TYPE
        AXML_LOGE("AXML buffer: %{public}s, %{public}zu bytes", p == nullptr ? "null" : "too small", size);
        return -1;
    }
    uint16_t topType       = read16(p);
    uint16_t topHeaderSize = read16(p + 2);
    uint32_t topSize       = read32(p + 4);
    if (topType != RES_XML_TYPE) {
        AXML_LOGE("AXML top chunk type 0x%{public}x is not RES_XML_TYPE", topType);
        return -1;
    }
    // T80: every size and offset below is checked against what is left, in size arithmetic (AOSP validate_chunk /
    // ResStringPool::setTo); a malformed document is refused, never read past.
    if (topSize < 8 || topSize > size) {
        AXML_LOGE("AXML top size: %{public}u, buffer %{public}zu", topSize, size);
        return -1;
    }
    // AOSP ResXMLTree::init checks only headerSize <= size <= data size here (no validate_chunk on the top chunk, so no
    // minimum and no alignment).  A header under 8 bytes puts the first chunk inside the top header; that chunk is
    // read with the same bounds as any other, and such a document has no XML node (AOSP: "no root element").
    if (topHeaderSize > topSize) {
        AXML_LOGE("AXML top header size: %{public}u, top size %{public}u", topHeaderSize, topSize);
        return -1;
    }

    const uint8_t* docEnd = p + topSize;
    const uint8_t* q      = p + topHeaderSize;

    // Walk pre-XML chunks looking for STRING_POOL and RESOURCE_MAP. Stop at the
    // first XML node chunk, which becomes our cursor for next().
    while (docEnd - q >= 8) {
        uint16_t cType       = read16(q);
        uint16_t cHeaderSize = read16(q + 2);
        uint32_t cSize       = read32(q + 4);
        if (cSize < 8 || cSize > static_cast<size_t>(docEnd - q)) {
            AXML_LOGE("AXML chunk size: %{public}u at offset %{public}zd, %{public}zd left", cSize, q - p, docEnd - q);
            return -1;
        }
        if (cHeaderSize < 8 || cHeaderSize > cSize) {
            AXML_LOGE("AXML chunk header size: %{public}u at offset %{public}zd, chunk size %{public}u",
                cHeaderSize, q - p, cSize);
            return -1;
        }
        if (((cHeaderSize | cSize) & 0x3) != 0) {   // AOSP validate_chunk: "is not on an integer boundary"
            AXML_LOGE("AXML chunk alignment: header size %{public}u / size %{public}u at offset %{public}zd",
                cHeaderSize, cSize, q - p);
            return -1;
        }

        if (cType == RES_STRING_POOL_TYPE) {
            // Header (after generic ResChunk_header):
            //   uint32 stringCount, styleCount, flags, stringsStart, stylesStart
            if (cHeaderSize < 28) {
                AXML_LOGE("AXML string pool header size: %{public}u < 28", cHeaderSize);
                return -1;
            }
            uint32_t strCount    = read32(q + 8);
            // uint32_t styCount = read32(q + 12);
            uint32_t flags       = read32(q + 16);
            uint32_t strStart    = read32(q + 20);
            // uint32_t styStart  = read32(q + 24);
            if (strCount > (cSize - cHeaderSize) / 4) {
                AXML_LOGE("AXML string pool count: %{public}u offsets do not fit in %{public}u bytes",
                    strCount, cSize - cHeaderSize);
                return -1;
            }
            // AOSP ResStringPool::setTo: with strings, stringsStart < size - 2 ("string pool starts at %d, after total
            // size"), which also keeps the pool non-empty ("pool size is 0"); without strings the start is not read
            if (strCount > 0 ? strStart >= cSize - 2 : strStart > cSize) {
                AXML_LOGE("AXML string pool start: %{public}u, pool size %{public}u", strStart, cSize);
                return -1;
            }
            isUtf8_ = (flags & UTF8_FLAG) != 0;
            stringOffsets_.resize(strCount);
            const uint8_t* offs = q + cHeaderSize;
            for (uint32_t i = 0; i < strCount; ++i) {
                stringOffsets_[i] = read32(offs + i * 4);
            }
            strings_     = q + strStart;
            stringsSize_ = cSize - strStart;
            stringCache_.assign(strCount, std::string());
            stringCached_.assign(strCount, false);
            stringMissing_.assign(strCount, false);
        } else if (cType == RES_XML_RESOURCE_MAP_TYPE) {
            uint32_t entryCount = (cSize - cHeaderSize) / 4;
            resourceMap_.resize(entryCount);
            const uint8_t* m = q + cHeaderSize;
            for (uint32_t i = 0; i < entryCount; ++i) {
                resourceMap_[i] = read32(m + i * 4);
            }
        } else if (cType >= RES_XML_FIRST_CHUNK_TYPE && cType <= RES_XML_LAST_CHUNK_TYPE) {
            // Found first XML node chunk — stop pre-walk. cur_ points at it.
            cur_ = q;
            end_ = docEnd;
            event_ = EC_START_DOCUMENT;
            return 0;
        }

        q += cSize;
    }

    AXML_LOGE("AXML has no XML chunks after string pool / resource map");
    return -1;
}

const std::string& AxmlParser::getString(int32_t ref) const {
    static const std::string empty;
    if (ref < 0 || static_cast<size_t>(ref) >= stringOffsets_.size()) return empty;
    if (stringCached_[ref]) return stringCache_[ref];

    // A string that cannot be read is MISSING (AOSP stringAt returns NULL), not empty: stringMissing_ stays true
    // until the decode succeeds, and the public getters return nullptr for it (stringPtr).
    stringMissing_[ref] = true;
    uint32_t off = stringOffsets_[ref];
    if (off >= stringsSize_) {
        stringCached_[ref] = true;
        return stringCache_[ref];  // empty
    }
    // T80: the length prefixes and the payload must lie inside the pool; a string that runs past it reads as missing
    // (AOSP ResStringPool::stringAt returns NULL: "Bad string block: string #%d extends to ..., past end at ...")
    const uint8_t* p = strings_ + off;
    const uint8_t* end = strings_ + stringsSize_;
    stringCached_[ref] = true;
    if (isUtf8_) {
        size_t utf16Len = 0;
        size_t utf8Len  = 0;
        if (!parseUtf8Len(p, end, &utf16Len) || !parseUtf8Len(p, end, &utf8Len)) {  // utf16Len ignored
            AXML_LOGE("AXML string length: #%{public}d's UTF-8 length prefix runs past the pool", ref);
            return stringCache_[ref];
        }
        const size_t left = static_cast<size_t>(end - p);
        if (utf8Len >= left) {   // AOSP stringAt: str + u8len must lie inside the pool ("extends to ..., past end")
            AXML_LOGE("AXML string payload: #%{public}d's %{public}zu UTF-8 bytes run past the pool (%{public}zu left)",
                ref, utf8Len, left);
            return stringCache_[ref];
        }
        // AOSP ResStringPool::stringDecodeAt: AAPT wrote a truncated length for strings over 0x7FFF bytes, so the
        // actual length is the first of utf8Len, utf8Len | 1 << 15, utf8Len | 2 << 15, ... whose byte is the NUL
        size_t len = utf8Len;
        for (size_t i = 0; len < left; len = (++i << 15) | utf8Len) {
            if (p[len] == 0) {
                if (i != 0) {
                    AXML_LOGE("AXML string length: #%{public}d is truncated (actual length is %{public}zu)", ref, len);
                }
                stringCache_[ref].assign(reinterpret_cast<const char*>(p), len);
                stringMissing_[ref] = false;
                return stringCache_[ref];
            }
        }
        AXML_LOGE("AXML string terminator: #%{public}d's UTF-8 string is not NUL-terminated", ref);   // AOSP: rejected
    } else {
        size_t cnt = 0;
        if (!parseUtf16Len(p, end, &cnt)) {
            AXML_LOGE("AXML string length: #%{public}d's UTF-16 length prefix runs past the pool", ref);
            return stringCache_[ref];
        }
        if (cnt > static_cast<size_t>(end - p) / 2) {
            AXML_LOGE("AXML string payload: #%{public}d's %{public}zu UTF-16 units run past the pool (%{public}zd bytes left)",
                ref, cnt, end - p);
            return stringCache_[ref];
        }
        if (cnt == static_cast<size_t>(end - p) / 2 || read16(p + 2 * cnt) != 0) {   // AOSP: "is not null-terminated"
            AXML_LOGE("AXML string terminator: #%{public}d's UTF-16 string is not NUL-terminated", ref);
            return stringCache_[ref];
        }
        stringCache_[ref] = utf16ToUtf8(p, cnt);
        stringMissing_[ref] = false;
    }
    return stringCache_[ref];
}

const char* AxmlParser::stringPtr(int32_t ref, size_t* outLen) const {
    const std::string& s = getString(ref);
    if (ref < 0 || static_cast<size_t>(ref) >= stringMissing_.size() || stringMissing_[ref]) {
        return nullptr;   // absent (AOSP: NULL), never an empty name
    }
    if (outLen) *outLen = s.size();
    return s.c_str();
}

AxmlParser::EventCode AxmlParser::next() {
    if (event_ == EC_END_DOCUMENT || event_ == EC_BAD_DOCUMENT) return event_;
    if (cur_ == nullptr) {
        event_ = EC_BAD_DOCUMENT;
        return event_;
    }

    while (end_ - cur_ >= 8) {
        uint16_t cType       = read16(cur_);
        uint16_t cHeaderSize = read16(cur_ + 2);
        uint32_t cSize       = read32(cur_ + 4);
        if (cSize < 8 || cSize > static_cast<size_t>(end_ - cur_)) {
            AXML_LOGE("AXML node chunk size: %{public}u, %{public}zd left", cSize, end_ - cur_);
            event_ = EC_BAD_DOCUMENT;
            return event_;
        }
        // ResXMLTree_node: chunk header + lineNumber + comment (16 bytes).  AOSP nextNode validates every node it
        // reaches, known type or not (validateNode -> validate_chunk(minSize 16), 4-byte boundaries)
        if (cHeaderSize < 16 || cHeaderSize > cSize) {
            AXML_LOGE("AXML node header size: %{public}u, chunk size %{public}u", cHeaderSize, cSize);
            event_ = EC_BAD_DOCUMENT;
            return event_;
        }
        if (((cHeaderSize | cSize) & 0x3) != 0) {
            AXML_LOGE("AXML node alignment: header size %{public}u / size %{public}u", cHeaderSize, cSize);
            event_ = EC_BAD_DOCUMENT;
            return event_;
        }

        const uint8_t* nodeStart = cur_;
        cur_ += cSize;  // advance for next call regardless of type

        // Common XML node header: ResChunk_header + uint32 lineNumber + uint32 commentRef.
        // Element-specific extensions follow at nodeStart + cHeaderSize.
        if (cType == RES_XML_START_ELEMENT_TYPE) {
            const uint8_t* ext = nodeStart + cHeaderSize;
            // ResXMLTree_attrExt:
            //   ResStringPool_ref ns, name;          // 8 bytes
            //   uint16_t attributeStart;             // offset from this struct to first attribute (typically 0x14)
            //   uint16_t attributeSize;              // size of each attribute (typically 0x14)
            //   uint16_t attributeCount;
            //   uint16_t idIndex, classIndex, styleIndex;
            const size_t extAvail = cSize - cHeaderSize;
            if (extAvail < 20) {
                AXML_LOGE("AXML start element extension: %{public}zu bytes < 20", extAvail);
                event_ = EC_BAD_DOCUMENT;
                return event_;
            }
            int32_t  nameRef  = static_cast<int32_t>(read32(ext + 4));
            uint16_t attrStart = read16(ext + 8);
            uint16_t attrSize  = read16(ext + 10);
            uint16_t attrCount = read16(ext + 12);
            // ResXMLTree_attribute is 20 bytes; the attributes lie inside the chunk (AOSP's own rule:
            // attributeStart + attributeSize * attributeCount <= size - headerSize).  AOSP 17 validateNode
            // (ResourceTypes.cpp:2036-2039) refuses attributeSize < 20 whatever attributeCount is; the count-only
            // variant is its disabled "#if 0" block (:2071), so an element with no attributes is refused here too.
            if (attrSize < 20) {
                AXML_LOGE("AXML attribute size: %{public}u < 20", attrSize);
                event_ = EC_BAD_DOCUMENT;
                return event_;
            }
            if (static_cast<size_t>(attrStart) + static_cast<size_t>(attrSize) * attrCount > extAvail) {
                AXML_LOGE("AXML attributes: start %{public}u + %{public}u x %{public}u past the element's %{public}zu bytes",
                    attrStart, attrCount, attrSize, extAvail);
                event_ = EC_BAD_DOCUMENT;
                return event_;
            }
            curNameRef_   = nameRef;
            curAttrs_     = ext + attrStart;
            curAttrSize_  = attrSize;
            curAttrCount_ = attrCount;
            event_ = EC_START_TAG;
            return event_;
        }
        if (cType == RES_XML_END_ELEMENT_TYPE) {
            const uint8_t* ext = nodeStart + cHeaderSize;
            // ResXMLTree_endElementExt: ns, name (8 bytes)
            if (cSize - cHeaderSize < 8) {
                AXML_LOGE("AXML end element extension: %{public}u bytes < 8", cSize - cHeaderSize);
                event_ = EC_BAD_DOCUMENT;
                return event_;
            }
            curNameRef_   = static_cast<int32_t>(read32(ext + 4));
            curAttrs_     = nullptr;
            curAttrSize_  = 0;
            curAttrCount_ = 0;
            event_ = EC_END_TAG;
            return event_;
        }
        if (cType == RES_XML_END_NAMESPACE_TYPE || cType == RES_XML_START_NAMESPACE_TYPE ||
            cType == RES_XML_CDATA_TYPE) {
            // Skipped (the caller does not use namespaces or CDATA), but checked as AOSP nextNode does: the extension
            // must fit (ResXMLTree_namespaceExt: prefix, uri = 8 bytes; ResXMLTree_cdataExt: data + Res_value = 12)
            const size_t minExt = cType == RES_XML_CDATA_TYPE ? 12 : 8;
            if (cSize - cHeaderSize < minExt) {
                AXML_LOGE("AXML %{public}s extension: %{public}u bytes < %{public}zu",
                    cType == RES_XML_CDATA_TYPE ? "CDATA" : "namespace", cSize - cHeaderSize, minExt);
                event_ = EC_BAD_DOCUMENT;
                return event_;
            }
            continue;
        }
        // Unknown node type — skip.
    }

    // AOSP ResXMLParser::nextNode: a node that starts before the document's end must validate, so 1-7 bytes left
    // over (no room for a chunk header) make the document bad, not its end
    if (cur_ != end_) {
        AXML_LOGE("AXML trailing bytes: %{public}zd after the last node", end_ - cur_);
        event_ = EC_BAD_DOCUMENT;
        return event_;
    }
    event_ = EC_END_DOCUMENT;
    return event_;
}

const char* AxmlParser::getElementName(size_t* outLen) const {
    if (curNameRef_ < 0) return nullptr;
    return stringPtr(curNameRef_, outLen);
}

size_t AxmlParser::getAttributeCount() const {
    return curAttrCount_;
}

const char* AxmlParser::getAttributeName(size_t i, size_t* outLen) const {
    if (i >= curAttrCount_ || curAttrs_ == nullptr) return nullptr;
    const uint8_t* a = curAttrs_ + i * curAttrSize_;
    int32_t nameRef = static_cast<int32_t>(read32(a + 4));  // ns(0), name(4)
    return stringPtr(nameRef, outLen);
}

const char* AxmlParser::getAttributeNamespace(size_t i, size_t* outLen) const {
    if (i >= curAttrCount_ || curAttrs_ == nullptr) return nullptr;
    const uint8_t* a = curAttrs_ + i * curAttrSize_;
    return stringPtr(static_cast<int32_t>(read32(a)), outLen);
}

uint32_t AxmlParser::getAttributeNameResID(size_t i) const {
    if (i >= curAttrCount_ || curAttrs_ == nullptr) return 0;
    const uint8_t* a = curAttrs_ + i * curAttrSize_;
    int32_t nameRef = static_cast<int32_t>(read32(a + 4));
    if (nameRef >= 0 && static_cast<size_t>(nameRef) < resourceMap_.size()) {
        return resourceMap_[nameRef];
    }
    return 0;
}

const char* AxmlParser::getAttributeStringValue(size_t i, size_t* outLen) const {
    if (i >= curAttrCount_ || curAttrs_ == nullptr) return nullptr;
    const uint8_t* a = curAttrs_ + i * curAttrSize_;
    // Layout: ns(0), name(4), rawValue(8), typedValue(12: size 2, res0 1, type 1, data 4)
    int32_t  rawRef = static_cast<int32_t>(read32(a + 8));
    uint8_t  type   = a[12 + 3];
    uint32_t data   = read32(a + 12 + 4);

    int32_t stringRef = -1;
    if (rawRef >= 0) {
        stringRef = rawRef;
    } else if (type == ResValue::TYPE_STRING) {
        stringRef = static_cast<int32_t>(data);
    } else {
        return nullptr;
    }
    return stringPtr(stringRef, outLen);
}

int AxmlParser::getAttributeValue(size_t i, ResValue* outValue) const {
    if (i >= curAttrCount_ || curAttrs_ == nullptr || outValue == nullptr) return -1;
    const uint8_t* a = curAttrs_ + i * curAttrSize_;
    // typedValue at offset 12: size(2 bytes), res0(1), dataType(1), data(4)
    outValue->size     = uint8_t(read16(a + 12));  // typedValue.size — only low byte significant
    outValue->res0     = a[14];
    outValue->dataType = a[15];
    outValue->data     = read32(a + 16);
    return 0;
}

}  // namespace oh_adapter
