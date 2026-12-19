/* oh-shim common: declarations for OH-musl-specific libc extensions referenced
 * by OH client sources but absent from Bionic. Force-included into every shim
 * TU via -include (see build/inner/oh-kit/shim_env.sh).
 *
 * The musl-specific call-site set OH client sources actually use is small:
 * the getprocpid family, un-prefixed fdsan names, and one ffrt include that a
 * source patch guards. The same header serves every ported module.
 * Implementations of the function declarations live in
 * framework/oh-kit/common/src/oh_shim_musl_ext.c. */
#ifndef OH_SHIM_BIONIC_COMPAT_H
#define OH_SHIM_BIONIC_COMPAT_H

#include <android/fdsan.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/types.h>
#include <time.h>

/* OH musl exposes the glibc-style global `program_invocation_name`; Bionic
 * exposes getprogname() instead. Both yield the running program's name, so the
 * macro keeps the OH source expression intact.
 * Measured call site: window_manager dm/src/display_manager.cpp:775 (it
 * compares the process name against "com.ohos.sceneboard"). */
#ifndef program_invocation_name
#define program_invocation_name (getprogname())
#endif

/* Bionic's <stdlib.h> declares the integral abs()/labs() overloads, but the
 * floating-point std::abs / std::isfinite family only arrives with <cmath>.
 * OH sources reach for both without including it, because the OH libc++ header
 * layout drags <cmath> in transitively. Pulling it in here keeps those call
 * sites resolvable in every shim TU.
 * Measured call sites: graphic_surface surface_type.h:209 (std::abs on floats,
 * "call to 'abs' is ambiguous") and hisysevent encoded_param.h:205
 * (std::isfinite). */
#ifdef __cplusplus
#include <cmath>
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* OH musl: real pid/ppid/tid regardless of pid-namespace virtualization.
 * Without pid virtualization these equal getpid()/getppid()/gettid().
 * (getproctid measured as a new call site at stage 5.4: hitrace_meter.cpp:711.) */
pid_t getprocpid(void);
pid_t getprocppid(void);
pid_t getproctid(void);

#ifdef __cplusplus
}
#endif

/* OH musl: localtime_r variant that ignores the TZ environment variable
 * (third_party/musl/include/time.h:81). Bionic has no such entry point;
 * localtime_r is the same conversion, only honouring TZ. App processes do
 * not set TZ, so the two behave identically here.
 * Measured call site (stage 6.1): ability_runtime utils/global/time/include/
 * time_util.h:61 (log timestamp formatting). */
static inline struct tm *localtime_noenv_r(const time_t *t, struct tm *out)
{
    return localtime_r(t, out);
}

/* OH musl fdsan is Android fdsan ported without the android_ prefix
 * (declared in OH musl stdio.h). Map straight back to the Bionic originals —
 * full real fd-ownership tracking, not a no-op.
 * Owner types are mapped BY NAME, not by value: the numbering differs
 * (musl FDSAN_OWNER_TYPE_ZIP_ARCHIVE = 4, Bionic 4 = SQLITE).  The fdsan that
 * runs in-process is Bionic's, so the Bionic value is the meaningful one.
 * Not mapped: fdsan_get_fd_table() — Bionic has no public equivalent and no
 * oh-kit TU calls it; a future caller fails at compile time. */
#define FDSAN_OWNER_TYPE_DEFAULT     ANDROID_FDSAN_OWNER_TYPE_GENERIC_00
#define FDSAN_OWNER_TYPE_MAX         ANDROID_FDSAN_OWNER_TYPE_GENERIC_FF
#define FDSAN_OWNER_TYPE_FILE        ANDROID_FDSAN_OWNER_TYPE_FILE
#define FDSAN_OWNER_TYPE_DIRECTORY   ANDROID_FDSAN_OWNER_TYPE_DIR
#define FDSAN_OWNER_TYPE_UNIQUE_FD   ANDROID_FDSAN_OWNER_TYPE_UNIQUE_FD
#define FDSAN_OWNER_TYPE_ZIP_ARCHIVE ANDROID_FDSAN_OWNER_TYPE_ZIPARCHIVE

static inline uint64_t fdsan_get_owner_tag(int fd)
{
    return android_fdsan_get_owner_tag(fd);
}

static inline const char *fdsan_get_tag_type(uint64_t tag)
{
    return android_fdsan_get_tag_type(tag);
}

static inline uint64_t fdsan_get_tag_value(uint64_t tag)
{
    return android_fdsan_get_tag_value(tag);
}

static inline uint64_t fdsan_create_owner_tag(enum android_fdsan_owner_type type,
                                              uint64_t tag)
{
    return android_fdsan_create_owner_tag(type, tag);
}

static inline int fdsan_close_with_tag(int fd, uint64_t tag)
{
    return android_fdsan_close_with_tag(fd, tag);
}

static inline void fdsan_exchange_owner_tag(int fd, uint64_t expected_tag,
                                            uint64_t new_tag)
{
    android_fdsan_exchange_owner_tag(fd, expected_tag, new_tag);
}

#endif /* OH_SHIM_BIONIC_COMPAT_H */
