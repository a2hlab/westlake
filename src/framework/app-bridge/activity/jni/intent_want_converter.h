/*
 * intent_want_converter.h
 *
 * C++ layer Want parameter structure definition.
 * Fields extracted by Java-layer IntentWantConverter are passed here via JNI.
 */
#ifndef INTENT_WANT_CONVERTER_H
#define INTENT_WANT_CONVERTER_H

#include <string>
#include <vector>

namespace oh_adapter {

/**
 * Want parameters (converted from Android Intent).
 * Maps to core fields of OH OHOS::AAFwk::Want.
 */
struct WantParams {
    std::string bundleName;      // OH Want.element.bundleName
    std::string abilityName;     // OH Want.element.abilityName
    std::string action;          // OH Want.action
    std::string uri;             // OH Want.uri
    std::string type;            // OH Want.type (Intent MIME type; BMS skills uri.type match)
    std::vector<std::string> entities;  // OH Want.entities (from Intent categories)
    std::string parametersJson;  // OH Want.parameters (serialized as JSON)
    int androidLaunchFlags = 0;  // 2026-05-25 1D: Android Intent launch flags,
                                 // threaded to OH for server-side task grouping
    std::vector<std::string> ohParams;  // OH-facing top-level Want parameters,
                                        // alternating key, value (string values)
};

}  // namespace oh_adapter

#endif  // INTENT_WANT_CONVERTER_H
