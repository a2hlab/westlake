// Host driver for the bootstrap's property loader and seed functions. Each
// process starts with an empty, write-once area and one fixture build.prop file.
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <map>
#include <string>
#include <sys/stat.h>
#ifdef __linux__
#include <sys/syscall.h>
#endif
#include <unistd.h>

// Type-check the args (so nothing becomes "set but unused" under -Werror) but print nothing.
#define ALOGI(...) ((void)(0 && std::printf(__VA_ARGS__)))
#define ALOGE(...) ((void)(0 && std::printf(__VA_ARGS__)))
using SysPropAddFn = int (*)(const char*, unsigned, const char*, unsigned);
using prop_info = std::string;
static std::map<std::string, prop_info> area;
constexpr char kDerivedDir[] = "oh";
const char* const kBuildPropFiles[] = {"build.prop"};

static int add(const char* key, unsigned n, const char* value, unsigned len) {
    constexpr unsigned kPropValueMax = 92;  // bionic/libc/include/sys/system_properties.h
    if (len >= kPropValueMax && std::strncmp(key, "ro.", 3) != 0) return -1;
    return area.emplace(std::string(key, n), std::string(value, len)).second ? 0 : -1;
}

static const prop_info* __system_property_find(const char* key) {
    auto it = area.find(key);
    return it == area.end() ? nullptr : &it->second;
}

static bool property_get_bool(const char* key, bool fallback) {
    const prop_info* value = key ? __system_property_find(key) : nullptr;
    if (!value) return fallback;
    if (*value == "1" || *value == "y" || *value == "yes" || *value == "on" || *value == "true") return true;
    if (*value == "0" || *value == "n" || *value == "no" || *value == "off" || *value == "false") return false;
    return fallback;
}

static int pageSize;
#define getpagesize() pageSize
#include "bootstrap_seed.inc"

int main(int argc, char** argv) {
    if (argc != 2 && argc != 3) return 2;
    pageSize = std::atoi(argv[1]);
    SysPropAddFn propAdd = add;
#include "bootstrap_publish.inc"
    if (!allSeeded) return 1;
    if (argc == 3) {
        // The fingerprint uses a false default. Also expose a read with a true
        // default so tests can distinguish recognized false tokens from fallback.
        std::puts(property_get_bool(argv[2], true) ? "true" : "false");
        return 0;
    }
    for (const auto& [key, value] : area) std::printf("%s=%s\n", key.c_str(), value.c_str());
    return 0;
}
