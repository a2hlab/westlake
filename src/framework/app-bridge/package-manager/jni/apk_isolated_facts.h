/*
 * apk_isolated_facts.h -- the split facts of one APK that an android:isolatedSplits set needs (GMS part A,
 * apk_installation_design_v3 5.10).  libbms (AdapterCheckApkSet, base_bundle_installer.cpp.patch) asks for them
 * through oh_adapter_apk_isolated_facts only when isolated-split support is switched on; the ordinary install
 * path (ApkManifestParser, oh_adapter_install_apk_with_manifest) does not read them, so every other set is
 * parsed and reported exactly as before.
 *
 * The reader is separate from AxmlParser and checks every offset against the chunk that holds it.  It reads the
 * root <manifest> only, and the attributes the way AOSP ApkLiteParseUtils does: by namespace URI and name
 * (android:isolatedSplits / isFeatureSplit / isSplitRequired / requiredSplitTypes / splitTypes; unqualified split /
 * configForSplit), the first match, booleans as XmlBlock.getAttributeBooleanValue (any non-zero integer-typed
 * value), other values as XmlBlock.getAttributeValue (the raw string, else TypedValue.coerceToString), and the
 * first <uses-split> directly under the root.  A string it needs that is not valid UTF-16 / UTF-8 fails the read
 * with a named error instead of reaching the JSON writer.
 */
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace oh_adapter {

enum class ApkFactsError {
    OK = 0,
    MALFORMED_AXML,   // a chunk, string or attribute outside its bounds, no root <manifest>, an unclosed root, an
                      // end without its start, or a second top-level element
    BAD_TEXT,         // a needed string is not valid UTF-16 (lone surrogate) or UTF-8
};

// The facts of one AndroidManifest.xml (binary) as a JSON object:
//   {"apkSetFacts":1, "isolatedSplits":b, "isFeatureSplit":b, "isSplitRequired":b,
//    "split":s?, "configForSplit":s?, "requiredSplitTypes":s?, "splitTypes":s?,
//    "usesSplit":s?, "usesSplitNoName":true?}
// A string key is present only when the attribute is (requiredSplitTypes / splitTypes only when not empty, as AOSP
// TextUtils.isEmpty); usesSplitNoName marks a <uses-split> without android:name.
ApkFactsError ApkIsolatedFactsFromAxml(const uint8_t *data, size_t size, std::string &outJson);

}  // namespace oh_adapter

// libbms entry: the facts of the APK at apkPath into outJsonBuf.  0 on success; a positive return is the buffer
// size needed; negative: -1 bad arguments, -2 no AndroidManifest.xml in the zip, -3 malformed AXML, -4 invalid
// UTF-16 / UTF-8 in a needed string.
extern "C" int oh_adapter_apk_isolated_facts(const char *apkPath, char *outJsonBuf, int outJsonBufSize);
