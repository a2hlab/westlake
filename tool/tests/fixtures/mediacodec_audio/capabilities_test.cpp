// Runs the production audio capability writer with AOSP's typed overloads.
#include "oh_audio_decoder.h"

#include <cstdlib>
#include <cstring>
#include <iostream>
#include <map>
#include <string>

namespace android {
struct MediaCodecInfo {
    enum { kFlagIsSoftwareOnly = 4 };
};
enum { AACObjectLC = 2, AACObjectHE = 5, AACObjectHE_PS = 29, AACObjectELD = 39 };

struct Capabilities {
    enum Type { kTypeString, kTypeInt32 };
    std::map<std::string, Type> types;
    std::map<std::string, std::string> strings;
    void addDetail(const char* key, const char* value) {
        types[key] = kTypeString;
        strings[key] = value;
    }
    void addDetail(const char* key, int32_t) { types[key] = kTypeInt32; }
    void addProfileLevel(uint32_t, uint32_t) {}
};
struct Info {
    void setName(const char*) {}
    void setOwner(const char*) {}
    void setAttributes(int) {}
    void setRank(int) {}
    Capabilities* addMediaType(const char*) { return &caps; }
    Capabilities caps;
};
struct MediaCodecListWriter {
    Info* addMediaCodecInfo() { return &info; }
    Info info;
};

#include "audio_writer.inc"

void verify(const char* name, const char* mime, int channels) {
    MediaCodecListWriter writer;
    addAudioDecoder(&writer, name, mime, "48000", channels, "6000-510000");
    auto& caps = writer.info.caps;
    if (caps.types.at("max-channel-count") != Capabilities::kTypeString ||
        caps.strings.at("max-channel-count") != std::to_string(channels) ||
        caps.types.at("max-concurrent-instances") != Capabilities::kTypeString ||
        caps.strings.at("max-concurrent-instances") != "16") {
        std::cerr << "AUDIO_CAPABILITY_TYPE_MISMATCH\n";
        std::exit(23);
    }
}
}  // namespace android

int main() {
    using namespace android::oh_audio;
    android::verify(kOpusName, kOpusMime, 2);
    android::verify(kAacName, kAacMime, 6);
}
