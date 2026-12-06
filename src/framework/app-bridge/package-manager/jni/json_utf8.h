/*
 * json_utf8.h -- the UTF-8 check run on a manifest-derived JSON tree before nlohmann::json::dump() (T65).
 *
 * dump() refuses a string that is not valid UTF-8 with type_error.316.  Nothing in the install path catches it, so
 * the process ends (libapk_installer runs inside foundation, called by libbms), and the bridge's -fno-exceptions
 * build aborts outright.  A manifest string can be invalid: axml_parser.cpp passes a lone UTF-16 surrogate through
 * as three bytes and copies a UTF-8 string pool's bytes unchecked.  A caller that serializes manifest strings checks
 * its tree with JsonFindInvalidUtf8() first and fails with its own named error instead of calling dump().  The
 * check accepts exactly what dump() accepts (RFC 3629: no surrogates, no overlong forms, nothing above U+10FFFF, no
 * truncated sequence), so a tree that passed before still passes.  Header-only: tool/tests/host_apk_json_utf8_test.py
 * compares it with dump() byte for byte.
 */
#ifndef OH_ADAPTER_JSON_UTF8_H
#define OH_ADAPTER_JSON_UTF8_H

#include <nlohmann/json.hpp>

#include <string>

namespace oh_adapter {

/** True when s is well-formed UTF-8 (RFC 3629 / Unicode table 3-7). */
inline bool Utf8WellFormed(const std::string& s) {
    const auto* p = reinterpret_cast<const unsigned char*>(s.data());
    const auto* const e = p + s.size();
    while (p < e) {
        const unsigned c = *p++;
        if (c < 0x80) continue;
        int n;                          // continuation bytes
        unsigned lo = 0x80, hi = 0xBF;  // range of the first continuation byte
        if (c >= 0xC2 && c <= 0xDF) {
            n = 1;
        } else if (c == 0xE0) {
            n = 2; lo = 0xA0;           // no overlong 3-byte form
        } else if (c == 0xED) {
            n = 2; hi = 0x9F;           // U+D800..U+DFFF (surrogates) are not characters
        } else if (c >= 0xE1 && c <= 0xEF) {
            n = 2;
        } else if (c == 0xF0) {
            n = 3; lo = 0x90;           // no overlong 4-byte form
        } else if (c >= 0xF1 && c <= 0xF3) {
            n = 3;
        } else if (c == 0xF4) {
            n = 3; hi = 0x8F;           // nothing above U+10FFFF
        } else {
            return false;               // 0x80..0xC1 (stray continuation, overlong 2-byte), 0xF5..0xFF
        }
        if (e - p < n || p[0] < lo || p[0] > hi) return false;
        for (int k = 1; k < n; k++) {
            if ((p[k] & 0xC0) != 0x80) return false;
        }
        p += n;
    }
    return true;
}

/**
 * One JSON Pointer reference token (RFC 6901) for a well-formed key: "~" -> "~0", "/" -> "~1"; a control byte (NUL
 * included) as \u00XX, so the pointer is one printable C string -- a key with an embedded NUL would otherwise cut a
 * %s log line short, and %.*s does not help (printf stops at a NUL whatever the precision).
 */
inline std::string JsonPointerToken(const std::string& key) {
    std::string t;
    for (const unsigned char c : key) {
        if (c == '~') {
            t += "~0";
        } else if (c == '/') {
            t += "~1";
        } else if (c < 0x20 || c == 0x7F) {
            static const char hex[] = "0123456789abcdef";
            t += "\\u00";
            t += hex[c >> 4];
            t += hex[c & 0xF];
        } else {
            t += static_cast<char>(c);
        }
    }
    return t;
}

/**
 * True when some string value or object key in j is not well-formed UTF-8; path then names the first one as a JSON
 * pointer ("/abilities/2/name"; a bad key ends in "/<key>"), its keys escaped by JsonPointerToken so it can be
 * logged with %s.
 */
inline bool JsonFindInvalidUtf8(const nlohmann::json& j, std::string& path) {
    if (j.is_string()) return !Utf8WellFormed(j.get_ref<const std::string&>());
    if (j.is_array()) {
        for (size_t i = 0; i < j.size(); i++) {
            if (JsonFindInvalidUtf8(j[i], path)) {
                path.insert(0, "/" + std::to_string(i));
                return true;
            }
        }
    } else if (j.is_object()) {
        for (auto it = j.begin(); it != j.end(); ++it) {
            if (!Utf8WellFormed(it.key())) {
                path = "/<key>";
                return true;
            }
            if (JsonFindInvalidUtf8(it.value(), path)) {
                path.insert(0, "/" + JsonPointerToken(it.key()));
                return true;
            }
        }
    }
    return false;
}

}  // namespace oh_adapter

#endif  // OH_ADAPTER_JSON_UTF8_H
