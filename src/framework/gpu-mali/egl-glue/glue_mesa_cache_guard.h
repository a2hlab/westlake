// ============================================================================
// glue_mesa_cache_guard.h -- r5t: Protect MESA_SHADER_CACHE_DIR against OHOS
// libEGL_mesa.so:eglGetDisplay clobbering it to /data/storage/el2/base/cache/.
//
// Disassembly of OHOS 7.0 /system/lib64/libEGL_mesa.so (eglGetDisplay) shows
// it unconditionally invokes:
//   setenv("MESA_SHADER_CACHE_DIR", "/data/storage/el2/base/cache/", 1)
// with overwrite=1 right before eglInitialize() creates Mesa's disk shader
// cache.  Under Westlake, Android app processes have no writable mount at
// /data/storage/el2/base/cache/, so Mesa fails with EACCES and disables its
// disk shader cache on every launch even after MesaShaderCacheEnv sets a
// valid per-app cache directory (/data/app/el2/100/base/<pkg>/cache).
//
// Wrapping the blob's eglGetDisplay entry point saves any valid pre-existing
// MESA_SHADER_CACHE_DIR before calling into the driver and restores it only
// if the driver overwrote it to the broken OHOS path (or cleared it).  On
// non-Mesa drivers (e.g. DAYU600 Mali) that never touch MESA_SHADER_CACHE_DIR,
// the restore step is a strict no-op.
// ============================================================================
#ifndef GLUE_MESA_CACHE_GUARD_H
#define GLUE_MESA_CACHE_GUARD_H

#include <stddef.h>
#include <stdlib.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GLUE_MESA_SHADER_CACHE_ENV           "MESA_SHADER_CACHE_DIR"
#define GLUE_MESA_OHOS_CLOBBER_DIR           "/data/storage/el2/base/cache/"
#define GLUE_MESA_OHOS_CLOBBER_DIR_NOSLASH   "/data/storage/el2/base/cache"
#define GLUE_MESA_SHADER_CACHE_MAX           512u

typedef void (*glue_mesa_cache_log_fn)(const char *msg);

struct glue_mesa_cache_ops {
    char *(*getenv_fn)(const char *name);
    int (*setenv_fn)(const char *name, const char *value, int overwrite);
    glue_mesa_cache_log_fn log_fn;
};

struct glue_mesa_cache_saved {
    int active;
    char dir[GLUE_MESA_SHADER_CACHE_MAX];
};

static inline int glue_mesa_is_ohos_clobber_dir(const char *val)
{
    if (val == NULL) {
        return 0;
    }
    return strcmp(val, GLUE_MESA_OHOS_CLOBBER_DIR) == 0 ||
           strcmp(val, GLUE_MESA_OHOS_CLOBBER_DIR_NOSLASH) == 0;
}

static inline int glue_mesa_has_parent_traversal(const char *path)
{
    const char *p = path;
    while (*p != '\0') {
        const char *seg = p;
        size_t len = 0;
        while (p[len] != '\0' && p[len] != '/') {
            len++;
        }
        if (len == 2 && seg[0] == '.' && seg[1] == '.') {
            return 1;
        }
        p += len;
        if (*p == '/') {
            p++;
        }
    }
    return 0;
}

static inline int glue_mesa_is_valid_cache_dir(const char *val)
{
    size_t len;
    if (val == NULL || val[0] != '/') {
        return 0;
    }
    len = strlen(val);
    if (len < 2u || len >= GLUE_MESA_SHADER_CACHE_MAX) {
        return 0;
    }
    if (glue_mesa_is_ohos_clobber_dir(val)) {
        return 0;
    }
    if (glue_mesa_has_parent_traversal(val)) {
        return 0;
    }
    return 1;
}

// Saves a valid pre-existing MESA_SHADER_CACHE_DIR before eglGetDisplay.
// Returns 1 if a valid directory was saved, 0 otherwise.
static inline int glue_mesa_cache_save_with_ops(
    const struct glue_mesa_cache_ops *ops,
    struct glue_mesa_cache_saved *saved)
{
    const char *val;
    size_t len;

    if (saved == NULL) {
        return 0;
    }
    saved->active = 0;
    saved->dir[0] = '\0';

    if (ops == NULL || ops->getenv_fn == NULL) {
        return 0;
    }
    val = ops->getenv_fn(GLUE_MESA_SHADER_CACHE_ENV);
    if (!glue_mesa_is_valid_cache_dir(val)) {
        return 0;
    }
    len = strlen(val);
    memcpy(saved->dir, val, len + 1u);
    saved->active = 1;
    return 1;
}

// Restores saved MESA_SHADER_CACHE_DIR after eglGetDisplay ONLY if the driver
// clobbered it to OHOS's unwritable /data/storage/el2/base/cache[/] or cleared
// it.  Returns 1 if restored, 0 otherwise.
static inline int glue_mesa_cache_restore_with_ops(
    const struct glue_mesa_cache_ops *ops,
    const struct glue_mesa_cache_saved *saved)
{
    const char *after;

    if (ops == NULL || ops->getenv_fn == NULL || ops->setenv_fn == NULL ||
        saved == NULL || !saved->active || saved->dir[0] == '\0') {
        return 0;
    }
    after = ops->getenv_fn(GLUE_MESA_SHADER_CACHE_ENV);
    if (after != NULL && !glue_mesa_is_ohos_clobber_dir(after)) {
        return 0;
    }
    if (ops->setenv_fn(GLUE_MESA_SHADER_CACHE_ENV, saved->dir, 1) == 0) {
        if (ops->log_fn != NULL) {
            ops->log_fn("r5t: restored MESA_SHADER_CACHE_DIR after eglGetDisplay clobber");
        }
        return 1;
    }
    return 0;
}

static inline int glue_mesa_cache_save(struct glue_mesa_cache_saved *saved)
{
    const struct glue_mesa_cache_ops ops = {
        .getenv_fn = getenv,
        .setenv_fn = setenv,
        .log_fn = NULL,
    };
    return glue_mesa_cache_save_with_ops(&ops, saved);
}

static inline int glue_mesa_cache_restore(const struct glue_mesa_cache_saved *saved,
                                          glue_mesa_cache_log_fn log_fn)
{
    const struct glue_mesa_cache_ops ops = {
        .getenv_fn = getenv,
        .setenv_fn = setenv,
        .log_fn = log_fn,
    };
    return glue_mesa_cache_restore_with_ops(&ops, saved);
}

#ifdef __cplusplus
}
#endif

#endif  // GLUE_MESA_CACHE_GUARD_H
