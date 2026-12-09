/*
 * Copyright (c) 2026 adapter project
 */
#include "oh_zygote_launcher_env.h"

#include <string.h>

#include "oh_zygote_env.h"

namespace oh_zygote_launcher {
namespace {

using oh_zygote_env::Var;

/* The value of `name` in `env` (the first entry), or nullptr. */
const char* Lookup(const char* const* env, const char* name) {
    if (env == nullptr) {
        return nullptr;
    }
    size_t n = strlen(name);
    for (const char* const* p = env; *p != nullptr; ++p) {
        if (strncmp(*p, name, n) == 0 && (*p)[n] == '=') {
            return *p + n + 1;
        }
    }
    return nullptr;
}

bool IsFdNumber(const char* s) {
    if (*s == '\0' || strlen(s) > 9) {
        return false;
    }
    for (const char* c = s; *c != '\0'; ++c) {
        if (*c < '0' || *c > '9') {
            return false;
        }
    }
    return true;
}

/* Appends "name=value" to out; false when it does not fit. */
bool Add(Env* out, const char* name, const char* value) {
    size_t n = strlen(name);
    size_t v = strlen(value);
    if (out->count >= kMaxEnv || out->used + n + 1 + v + 1 > kEnvBufSize) {
        return false;
    }
    char* s = out->buf + out->used;
    memcpy(s, name, n);
    s[n] = '=';
    memcpy(s + n + 1, value, v);
    s[n + 1 + v] = '\0';
    out->used += n + 1 + v + 1;
    out->envp[out->count++] = s;
    out->envp[out->count] = nullptr;
    return true;
}

bool AddAll(Env* out, const Var* vars, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        if (!Add(out, vars[i].name, vars[i].value)) {
            return false;
        }
    }
    return true;
}

}  // namespace

BuildResult BuildEnv(const char* const* inherited, Env* out) {
    namespace e = oh_zygote_env;
    out->used = 0;
    out->count = 0;
    out->envp[0] = nullptr;

    /* The sockets first, so a launch without them fails before anything is built. */
    const char* fds[sizeof(e::kSocketBridges) / sizeof(e::kSocketBridges[0])];
    for (size_t i = 0; i < sizeof(e::kSocketBridges) / sizeof(e::kSocketBridges[0]); ++i) {
        fds[i] = Lookup(inherited, e::kSocketBridges[i].ohEnv);
        if (fds[i] == nullptr) {
            return kBuildNoSocket;
        }
        if (!IsFdNumber(fds[i])) {
            return kBuildBadSocket;
        }
    }

    if (!Add(out, e::kPath.name, e::kPath.value) ||
        !AddAll(out, e::kInitEnvironExports, sizeof(e::kInitEnvironExports) / sizeof(e::kInitEnvironExports[0]))) {
        return kBuildOverflow;
    }
    const char* downloadCache = Lookup(inherited, e::kDownloadCache);
    if (downloadCache != nullptr && !Add(out, e::kDownloadCache, downloadCache)) {
        return kBuildOverflow;
    }
    if (!AddAll(out, e::kClasspathExports, sizeof(e::kClasspathExports) / sizeof(e::kClasspathExports[0])) ||
        !AddAll(out, e::kServiceVars, sizeof(e::kServiceVars) / sizeof(e::kServiceVars[0]))) {
        return kBuildOverflow;
    }
    for (size_t i = 0; i < sizeof(e::kSocketBridges) / sizeof(e::kSocketBridges[0]); ++i) {
        if (!Add(out, e::kSocketBridges[i].androidEnv, fds[i])) {
            return kBuildOverflow;
        }
    }
    return kBuildOk;
}

}  // namespace oh_zygote_launcher
