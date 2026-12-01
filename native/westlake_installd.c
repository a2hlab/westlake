/*
 * westlake_installd: makes an app the Play Store installed into an app OH starts from the home screen, on the
 * device, as root (the boot service starts it). It finishes what the Store's process prepared (Westlake's
 * installer: OhManagedBundle, OhAppIcon, OhNativeLibraryCompat) and cannot do without root:
 *
 *   <requests>/<package>/          a directory the Store's uid owns (the same uid owns the installed apps' directory)
 *       unsigned.hap, profile.json the app's managed OH bundle and its signing profile (signed here into bundle.hap
 *                                  when it is to be signed; or bundle.hap, already signed)
 *       lib/                       its native libraries, already rewritten for OH's loader
 *       request.properties         activity=, native_targets=, native_net_targets= (':'-separated basenames),
 *                                  compatible_version= (the bundle's minAPIVersion, for its signature)
 *       READY                      written last
 *   or, for a package the Store uninstalled, only request.properties with action=uninstall, and READY: the app's OH
 *   bundle (its icon and data), its registration with the spawn router and its stage are removed (handle_uninstall).
 *
 * For each ready request: `bm install -r` the bundle, unsigned where the image's bundle manager takes Westlake managed
 * bundles so (westlake-oneplus westlake_bms_ext), else signed (OH's hap-sign-tool, below); read the app's uid and
 * access token from `bm dump`; clone an installed app's runtime and stage (hard links: the framework and Westlake's libraries are shared) into the
 * app's own, with its libraries, run.sh (the template's, with the app's eight settings and socket), its spawn
 * request and a fresh data directory; register its spawner's socket and start script for the spawn router, which
 * starts the spawner when the app's icon is tapped; and write RESULT. What the PC's launcher (manifest
 * probe_source_app.py) writes for an installed managed app, without a PC.
 *
 * Usage: westlake_installd [--once] [<requests directory>]
 *        westlake_installd --refresh   (every installed app's runtime gets the current framework; after a restage)
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <grp.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>

#define REQUESTS "/data/service/el1/public/appspawnx/install-requests"
#define INSTALLED "/data/service/el1/public/appspawnx/installed"
#define REGISTRY "/data/service/el1/public/westlake-registry/managed"
#define STAGE_ROOT "/data/local/tmp/a2hlab-installed"
#define APP_ROOT "/data/app/el2/100/base"
#define ASSETS "/data/service/el1/public/appspawnx/installer"
#define BMS_EXTENSIONS "/system/etc/app/bms-extensions.json"

static FILE *g_log;

static void say(const char *fmt, ...) {
    va_list ap;
    time_t now = time(NULL);
    char when[32];
    strftime(when, sizeof(when), "%F %T", localtime(&now));
    va_start(ap, fmt);
    fprintf(g_log, "%s ", when);
    vfprintf(g_log, fmt, ap);
    fputc('\n', g_log);
    fflush(g_log);
    va_end(ap);
}

/* Runs argv, its output into out (NUL-terminated, truncated); returns the exit status or -1. */
static int run(char *const argv[], char *out, size_t size) {
    int pipefd[2];
    if (pipe(pipefd) != 0) return -1;
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        dup2(pipefd[1], 1);
        dup2(pipefd[1], 2);
        close(pipefd[0]);
        close(pipefd[1]);
        execv(argv[0], argv);
        _exit(127);
    }
    close(pipefd[1]);
    size_t used = 0;
    ssize_t n;
    char sink[4096];
    while ((n = read(pipefd[0], used + 1 < size ? out + used : sink,
                     used + 1 < size ? size - used - 1 : sizeof(sink))) > 0) {
        if (used + 1 < size) used += (size_t) n;
    }
    close(pipefd[0]);
    if (size) out[used < size ? used : size - 1] = '\0';
    int status;
    if (waitpid(pid, &status, 0) < 0) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static char *read_file(const char *path, size_t *length) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return NULL;
    struct stat st;
    if (fstat(fd, &st) != 0) { close(fd); return NULL; }
    char *data = malloc((size_t) st.st_size + 1);
    if (data == NULL) { close(fd); return NULL; }
    size_t got = 0;
    while (got < (size_t) st.st_size) {
        ssize_t n = read(fd, data + got, (size_t) st.st_size - got);
        if (n <= 0) break;
        got += (size_t) n;
    }
    close(fd);
    data[got] = '\0';
    if (length) *length = got;
    return data;
}

static int write_file(const char *path, const void *data, size_t length, mode_t mode, uid_t uid) {
    char tmp[600];
    snprintf(tmp, sizeof(tmp), "%s.new", path);
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, mode);
    if (fd < 0) return -1;
    if (write(fd, data, length) != (ssize_t) length || fsync(fd) != 0) { close(fd); unlink(tmp); return -1; }
    close(fd);
    if (uid != (uid_t) -1 && chown(tmp, uid, uid) != 0) { unlink(tmp); return -1; }
    if (chmod(tmp, mode) != 0 || rename(tmp, path) != 0) { unlink(tmp); return -1; }
    return 0;
}

/* The value of key in a key=value file's text, copied into out; 0 if found. */
static int property(const char *text, const char *key, char *out, size_t size) {
    size_t klen = strlen(key);
    for (const char *line = text; line && *line; ) {
        const char *end = strchr(line, '\n');
        size_t len = end ? (size_t) (end - line) : strlen(line);
        if (len > klen && strncmp(line, key, klen) == 0 && line[klen] == '=') {
            size_t vlen = len - klen - 1;
            if (vlen >= size) vlen = size - 1;
            memcpy(out, line + klen + 1, vlen);
            out[vlen] = '\0';
            return 0;
        }
        line = end ? end + 1 : NULL;
    }
    return -1;
}

/* The first number after "key": in bm dump's JSON. */
static long long json_number(const char *json, const char *key) {
    char pattern[96];
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    const char *at = strstr(json, pattern);
    if (at == NULL) return -1;
    at = strchr(at + strlen(pattern), ':');
    if (at == NULL) return -1;
    return strtoll(at + 1, NULL, 10);
}

static int valid_package(const char *name) {
    int dots = 0;
    if (!((name[0] >= 'a' && name[0] <= 'z') || (name[0] >= 'A' && name[0] <= 'Z'))) return 0;
    for (const char *c = name; *c; c++) {
        if (*c == '.') { dots++; continue; }
        if (!((*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || (*c >= '0' && *c <= '9') || *c == '_')) return 0;
    }
    return dots > 0 && strlen(name) <= 128;
}

/* Hard-links (or, across file systems, copies) the tree from into to, skipping the names in skip. The directories
 * it makes are the app's (owner): source_app_namespace mounts the runtime only when the app owns it and its
 * private-tmp, app-data and i18n/etc/icu directories; the files stay shared links. */
static int clone_tree(const char *from, const char *to, const char *const *skip, uid_t owner) {
    DIR *dir = opendir(from);
    if (dir == NULL) return -1;
    struct stat st;
    if (stat(from, &st) != 0 || (mkdir(to, st.st_mode & 07777) != 0 && errno != EEXIST) || chown(to, owner, owner) != 0) {
        closedir(dir);
        return -1;
    }
    struct dirent *e;
    int rc = 0;
    while ((e = readdir(dir)) != NULL) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        int skipped = 0;
        for (const char *const *s = skip; s && *s; s++) {
            size_t n = strlen(*s);
            if ((*s)[n - 1] == '*' ? strncmp(e->d_name, *s, n - 1) == 0 : strcmp(e->d_name, *s) == 0) skipped = 1;
        }
        if (skipped) continue;
        char a[700], b[700];
        snprintf(a, sizeof(a), "%s/%s", from, e->d_name);
        snprintf(b, sizeof(b), "%s/%s", to, e->d_name);
        if (lstat(a, &st) != 0) { rc = -1; continue; }
        if (S_ISDIR(st.st_mode)) {
            if (clone_tree(a, b, NULL, owner) != 0) rc = -1;
        } else if (S_ISLNK(st.st_mode)) {
            char target[600];
            ssize_t n = readlink(a, target, sizeof(target) - 1);
            if (n < 0) { rc = -1; continue; }
            target[n] = '\0';
            if (symlink(target, b) != 0) rc = -1;
        } else if (link(a, b) != 0) {
            size_t len;
            char *data = read_file(a, &len);
            if (data == NULL || write_file(b, data, len, st.st_mode & 07777, st.st_uid) != 0) rc = -1;
            free(data);
        }
    }
    closedir(dir);
    return rc;
}

static int copy_tree_owned(const char *from, const char *to, uid_t uid) {
    DIR *dir = opendir(from);
    if (dir == NULL) return -1;
    mkdir(to, 0755);
    if (chown(to, uid, uid) != 0) { closedir(dir); return -1; }
    struct dirent *e;
    int rc = 0;
    while ((e = readdir(dir)) != NULL) {
        if (e->d_name[0] == '.') continue;
        char a[700], b[700];
        snprintf(a, sizeof(a), "%s/%s", from, e->d_name);
        snprintf(b, sizeof(b), "%s/%s", to, e->d_name);
        size_t len;
        char *data = read_file(a, &len);
        if (data == NULL || write_file(b, data, len, 0755, uid) != 0) rc = -1;
        free(data);
    }
    closedir(dir);
    return rc;
}

/* An installed app's runtime and stage to clone: from any registered start script whose directories exist. */
static int find_template(const char *except, char *runtime, size_t rsize, char *stage, size_t ssize) {
    DIR *dir = opendir(REGISTRY);
    if (dir == NULL) return -1;
    struct dirent *e;
    int found = -1;
    while (found != 0 && (e = readdir(dir)) != NULL) {
        size_t n = strlen(e->d_name);
        if (n < 7 || strcmp(e->d_name + n - 6, ".start") != 0) continue;
        if (!strncmp(e->d_name, except, n - 6) && strlen(except) == n - 6) continue;
        // The Play hosts' runtimes carry their guests and settings; an ordinary app's is the template.
        if (!strncmp(e->d_name, "com.google.android.gms.", 23) || !strncmp(e->d_name, "com.android.vending.", 20)) continue;
        char path[600];
        snprintf(path, sizeof(path), "%s/%s", REGISTRY, e->d_name);
        char *text = read_file(path, NULL);
        if (text == NULL) continue;
        // nohup <stage>/source_app_namespace <runtime> <uid> /system/bin/sh /data/local/tmp/asx/run.sh ...
        char *ns = strstr(text, "/source_app_namespace ");
        char *start = ns ? strstr(text, "nohup ") : NULL;
        if (ns && start) {
            start += 6;
            size_t slen = (size_t) (ns - start);
            char *rt = ns + strlen("/source_app_namespace ");
            char *rend = strchr(rt, ' ');
            if (slen < ssize && rend && (size_t) (rend - rt) < rsize) {
                memcpy(stage, start, slen); stage[slen] = '\0';
                memcpy(runtime, rt, (size_t) (rend - rt)); runtime[rend - rt] = '\0';
                char check[700];
                snprintf(check, sizeof(check), "%s/run.sh", runtime);
                if (access(check, R_OK) == 0 && access(stage, R_OK) == 0) found = 0;
            }
        }
        free(text);
    }
    closedir(dir);
    return found;
}

/* A registered package's runtime and stage, from its start script (nohup <stage>/source_app_namespace <runtime> ...). */
static int start_paths(const char *pkg, char *runtime, size_t rsize, char *stage, size_t ssize) {
    char path[600];
    snprintf(path, sizeof(path), REGISTRY "/%s.start", pkg);
    char *text = read_file(path, NULL);
    char *ns = text ? strstr(text, "/source_app_namespace ") : NULL;
    char *start = ns ? strstr(text, "nohup ") : NULL;
    int rc = -1;
    if (ns && start) {
        start += 6;
        size_t slen = (size_t) (ns - start);
        char *rt = ns + strlen("/source_app_namespace ");
        char *rend = strchr(rt, ' ');
        if (slen < ssize && rend && (size_t) (rend - rt) < rsize) {
            memcpy(stage, start, slen); stage[slen] = '\0';
            memcpy(runtime, rt, (size_t) (rend - rt)); runtime[rend - rt] = '\0';
            rc = access(runtime, R_OK) == 0 && access(stage, R_OK) == 0 ? 0 : -1;
        }
    }
    free(text);
    return rc;
}

/* The two Play packages an app's runtime carries as guests (ASX_GUEST_APKS), linked from the Play hosts' runtimes. */
static int link_guests(const char *runtime, uid_t owner) {
    char store[600], gms[600], stage[600], dir[700], from[700], to[700];
    if (start_paths("com.android.vending", store, sizeof(store), stage, sizeof(stage)) != 0 ||
        start_paths("com.google.android.gms", gms, sizeof(gms), stage, sizeof(stage)) != 0) return -1;
    snprintf(dir, sizeof(dir), "%s/guests", runtime);
    mkdir(dir, 0755);
    if (chown(dir, owner, owner) != 0) return -1;
    const char *const pairs[][2] = {{store, "com.android.vending"}, {gms, "com.google.android.gms"}};
    for (int i = 0; i < 2; i++) {
        snprintf(from, sizeof(from), "%s/hk-%s.apk", pairs[i][0], pairs[i][1]);
        snprintf(to, sizeof(to), "%s/%s.apk", dir, pairs[i][1]);
        unlink(to);
        if (link(from, to) != 0) return -1;
    }
    return 0;
}

/* The template's run.sh with the app's own settings. */
static char *app_run_sh(const char *template, const char *pkg, const char *runtime, const char *socket, uid_t uid,
                        const char *activity, const char *splits, const char *targets, const char *net_targets) {
    size_t cap = strlen(template) + 8192;
    char *out = malloc(cap);
    if (out == NULL) return NULL;
    out[0] = '\0';
    size_t used = 0;
    for (const char *line = template; *line; ) {
        const char *end = strchr(line, '\n');
        size_t len = end ? (size_t) (end - line) : strlen(line);
        char repl[4096];
        repl[0] = '\0';
#define SET(key, fmt, ...) else if (len > strlen("export " key "=") && !strncmp(line, "export " key "=", strlen("export " key "="))) \
            snprintf(repl, sizeof(repl), "export " key "=" fmt, __VA_ARGS__)
        if (0) {}
        SET("WESTLAKE_RUNTIME_REAL_ROOT", "%s", runtime);
        SET("WESTLAKE_SPAWN_SOCKET", "/dev/unix/socket/%s", socket);
        SET("ASX_RUNTIME_OWNER_UID", "%u", (unsigned) uid);
        SET("ASX_LAUNCH_PKG", "%s", pkg);
        SET("ASX_APK_PATH", INSTALLED "/%s/base.apk", pkg);
        SET("ASX_SPLIT_APK_PATHS", "%s", splits);
        SET("ASX_LAUNCH_ACTIVITY", "%s", activity);
        SET("WESTLAKE_OH_JIT_FILE_CACHE_DIR", "/data/data/%s/code_cache/art-volatile", pkg);
        SET("WESTLAKE_ANDROID_NATIVE_NET_TARGETS", "%s", net_targets[0] ? net_targets : "''");
        SET("WESTLAKE_ANDROID_NATIVE_TARGETS", "%s", targets[0] ? targets : "''");
        else if (len > 13 && !strncmp(line, "exec ", 5) && strstr(line, "--socket-name ") != NULL)
            snprintf(repl, sizeof(repl), "exec /data/local/tmp/asx/appspawn-x --socket-name %s", socket);
        // A Play Store host's run.sh (the template on a phone with no other app yet): the app is the Store's client.
        else if (len >= 33 && !strncmp(line, "export WESTLAKE_ONDEVICE_INSTALL=", 33)) { line = end ? end + 1 : line + len; continue; }
        else if (len > 34 && !strncmp(line, "export WESTLAKE_PLAY_STORE_SERVE=", 33))
            snprintf(repl, sizeof(repl), "export WESTLAKE_PLAY_STORE_CONNECT=%.*s\nexport ASX_GUEST_APKS="
                     "/data/local/tmp/asx/guests/com.android.vending.apk:/data/local/tmp/asx/guests/com.google.android.gms.apk",
                     (int) (len - 33), line + 33);
#undef SET
        const char *src = repl[0] ? repl : line;
        size_t slen = repl[0] ? strlen(repl) : len;
        if (used + slen + 2 >= cap) { cap = (cap + slen) * 2; out = realloc(out, cap); if (!out) return NULL; }
        memcpy(out + used, src, slen);
        used += slen;
        out[used++] = '\n';
        out[used] = '\0';
        line = end ? end + 1 : line + len;
    }
    return out;
}

static void put32(unsigned char *p, uint32_t v) { for (int i = 0; i < 4; i++) p[i] = (unsigned char) (v >> (8 * i)); }

/* One TLV of the spawn request: u16 length (with this header), u16 kind, the value padded to 4 bytes. */
static size_t tlv(unsigned char *out, uint16_t kind, const unsigned char *value, size_t len) {
    size_t padded = (len + 3) & ~(size_t) 3;
    out[0] = (unsigned char) (padded + 4); out[1] = (unsigned char) ((padded + 4) >> 8);
    out[2] = (unsigned char) kind; out[3] = (unsigned char) (kind >> 8);
    memcpy(out + 4, value, len);
    memset(out + 4 + len, 0, padded - len);
    return padded + 4;
}

/* The spawn request probe_source_app.py writes (request.bin, spawn-request.bin). */
static size_t spawn_request(unsigned char *out, const char *pkg, uid_t uid, unsigned long long token) {
    unsigned char body[2048], v[600];
    size_t b = 0, n = strlen(pkg);
    memset(v, 0, sizeof(v)); memcpy(v + 4, pkg, n);
    b += tlv(body + b, 0, v, 4 + n + 1);
    memset(v, 0, sizeof(v));
    put32(v, uid); put32(v + 4, uid); put32(v + 8, 1); put32(v + 12, 3099);
    memcpy(v + 12 + 64 * 4, "imehost", 7);
    b += tlv(body + b, 2, v, 12 + 64 * 4 + 64);
    memset(v, 0, sizeof(v));
    for (int i = 0; i < 8; i++) v[i] = (unsigned char) (token >> (8 * i));
    b += tlv(body + b, 5, v, 8);
    memset(v, 0, sizeof(v)); memcpy(v + 4, "normal", 6);
    b += tlv(body + b, 3, v, 4 + 7);
    memset(out, 0, 276);
    put32(out, 0xef201234); put32(out + 4, 0); put32(out + 8, (uint32_t) (276 + b)); put32(out + 12, 0x41324801);
    put32(out + 16, 4);
    memcpy(out + 20, pkg, n < 256 ? n : 255);
    memcpy(out + 276, body, b);
    return 276 + b;
}

static void random_suffix(char *out) {
    unsigned char bytes[16];
    int fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    if (fd < 0 || read(fd, bytes, sizeof(bytes)) != sizeof(bytes)) {
        for (int i = 0; i < 16; i++) bytes[i] = (unsigned char) (rand() ^ time(NULL) >> i);
    }
    if (fd >= 0) close(fd);
    for (int i = 0; i < 16; i++) sprintf(out + 2 * i, "%02x", bytes[i]);
}

/* The installed app's split APKs, ':'-joined, as the launcher lists them (directory order of split_*.apk). */
static void split_paths(const char *pkg, char *out, size_t size) {
    char dir[400];
    snprintf(dir, sizeof(dir), INSTALLED "/%s", pkg);
    out[0] = '\0';
    DIR *d = opendir(dir);
    if (d == NULL) return;
    char *names[64];
    int count = 0;
    struct dirent *e;
    while ((e = readdir(d)) != NULL && count < 64) {
        size_t n = strlen(e->d_name);
        if (!strncmp(e->d_name, "split_", 6) && n > 4 && !strcmp(e->d_name + n - 4, ".apk")) names[count++] = strdup(e->d_name);
    }
    closedir(d);
    for (int i = 0; i < count; i++) for (int j = i + 1; j < count; j++) {
        if (strcmp(names[i], names[j]) > 0) { char *t = names[i]; names[i] = names[j]; names[j] = t; }
    }
    for (int i = 0; i < count; i++) {
        size_t used = strlen(out);
        snprintf(out + used, size - used, "%s%s/%s", i ? ":" : "", dir, names[i]);
        free(names[i]);
    }
}

static int fail(const char *request, const char *why) {
    char path[600];
    snprintf(path, sizeof(path), "%s/RESULT", request);
    char text[600];
    int n = snprintf(text, sizeof(text), "failed: %s\n", why);
    write_file(path, text, (size_t) n, 0644, (uid_t) -1);
    snprintf(path, sizeof(path), "%s/READY", request);
    unlink(path);
    say("%s: failed: %s", request, why);
    return -1;
}

/* ---- Signing ----
 *
 * The bundle is signed with OH's own hap-sign-tool, its C++ build (developtools/hapsigner/hapsigntool_cpp, built for
 * the phone; in ASSETS), and the OpenHarmony development credentials in ASSETS/sign (the public samples the PC
 * signs with): sign-profile, then sign-app, as the PC's sign_development_host.py. It runs as the Store's uid, which
 * wrote the request: the signer holds no more than the Store. */

/* Runs argv as uid, its output into out (NUL-terminated, truncated); returns its exit status, or 128 + its signal. */
static int run_as(char *const argv[], uid_t uid, char *out, size_t size) {
    int pipefd[2];
    if (pipe(pipefd) != 0) return -1;
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        dup2(pipefd[1], 1);
        dup2(pipefd[1], 2);
        close(pipefd[0]);
        close(pipefd[1]);
        if (setgroups(0, NULL) != 0 || setgid(uid) != 0 || setuid(uid) != 0) _exit(126);
        char *envp[] = {"PATH=/system/bin", NULL};
        execve(argv[0], argv, envp);
        _exit(127);
    }
    close(pipefd[1]);
    size_t used = 0;
    ssize_t n;
    char sink[4096];
    while ((n = read(pipefd[0], used + 1 < size ? out + used : sink,
                     used + 1 < size ? size - used - 1 : sizeof(sink))) > 0) {
        if (used + 1 < size) used += (size_t) n;
    }
    close(pipefd[0]);
    out[used] = '\0';
    int status;
    if (waitpid(pid, &status, 0) < 0) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0);
}

/* Signs <request>/unsigned.hap with <request>/profile.json into <request>/bundle.hap; 0 on success. */
static int sign_bundle(const char *request, const char *pkg, uid_t store_uid, const char *compatible) {
    char json[700], p7b[700], in[700], outp[700], log[16384];
    snprintf(json, sizeof(json), "%s/profile.json", request);
    snprintf(p7b, sizeof(p7b), "%s/profile.p7b", request);
    snprintf(in, sizeof(in), "%s/unsigned.hap", request);
    snprintf(outp, sizeof(outp), "%s/bundle.hap", request);
    // The documented public password of OpenHarmony's sample development keystore.
#define COMMON "-signAlg", "SHA256withECDSA", "-mode", "localSign", "-keystoreFile", ASSETS "/sign/OpenHarmony.p12", \
               "-keyPwd", "123456", "-keystorePwd", "123456", NULL
    char *profile_cmd[] = {ASSETS "/hap-sign-tool", "sign-profile", "-keyAlias", "openharmony application profile release",
                           "-profileCertFile", ASSETS "/sign/OpenHarmonyProfileRelease.pem", "-inFile", json,
                           "-outFile", p7b, COMMON};
    char *app_cmd[] = {ASSETS "/hap-sign-tool", "sign-app", "-keyAlias", "openharmony application release",
                       "-appCertFile", ASSETS "/sign/OpenHarmonyApplication.pem", "-profileFile", p7b, "-inFile", in,
                       "-outFile", outp, "-compatibleVersion", (char *) compatible, "-signCode", "1", COMMON};
#undef COMMON
    char **cmds[] = {profile_cmd, app_cmd};
    for (int i = 0; i < 2; i++) {
        int rc = run_as(cmds[i], store_uid, log, sizeof(log));
        if (rc != 0) {
            size_t len = strlen(log);
            say("%s: %s exited %d: %s", pkg, cmds[i][1], rc, len > 1500 ? log + len - 1500 : log);
            return -1;
        }
    }
    return access(outp, R_OK) == 0 ? 0 : -1;
}

/* Whether OH installs pkg's managed bundle unsigned: this image's bundle manager has Westlake's extension, and the app
 * is not installed yet or was installed unsigned (its app identifier is the extension's). */
static int unsigned_install(const char *pkg) {
    char *config = read_file(BMS_EXTENSIONS, NULL);
    int extension = config != NULL && strstr(config, "\"WestlakeBundleMgrExt\"") != NULL;
    free(config);
    if (!extension) return 0;
    static char out[65536];
    char *dump[] = {"/system/bin/bm", "dump", "-n", (char *) pkg, NULL};
    run(dump, out, sizeof(out));
    if (strstr(out, "\"appId\"") == NULL) return 1;   // not installed
    char identifier[300];
    snprintf(identifier, sizeof(identifier), "\"appIdentifier\": \"westlake.%s\"", pkg);
    return strstr(out, identifier) != NULL;
}

/* ---- The current framework ----
 *
 * A new app's runtime is cloned from an installed app's, and so was its framework: whatever that app was set up
 * with. The Play Store host's runtime is renewed with every restage of the phone's framework, so it holds the
 * current one: every part an app's runtime shares with it (the framework jars and boot image, Westlake's and
 * Android's libraries, appspawn-x, resources) is taken from it instead. The app's own parts stay: run.sh, its
 * spawn request, libraries, data and namespace directories, and the guest packages ordinary apps carry. */

static const char *const OWN_PARTS[] = {"lib", "run.sh", "spawn-request.bin", "app-data", "private-tmp", "data",
                                        "namespace-*", "parent.log", "guests", "webview-t-data", NULL};

static int remove_entry(const char *path, const struct stat *st, int flag, struct FTW *ftw) {
    (void) st; (void) ftw;
    return flag == FTW_DP ? rmdir(path) : unlink(path);
}

static int is_own_part(const char *name) {
    for (const char *const *s = OWN_PARTS; *s; s++) {
        size_t n = strlen(*s);
        if ((*s)[n - 1] == '*' ? strncmp(name, *s, n - 1) == 0 : strcmp(name, *s) == 0) return 1;
    }
    return 0;
}

/* The Play Store host's runtime (the current framework), from its start script; 0 if found. */
static int store_runtime(char *out, size_t size) {
    char path[600];
    snprintf(path, sizeof(path), REGISTRY "/com.android.vending.start");
    char *text = read_file(path, NULL);
    char *ns = text ? strstr(text, "/source_app_namespace ") : NULL;
    int rc = -1;
    if (ns) {
        char *rt = ns + strlen("/source_app_namespace ");
        char *end = strchr(rt, ' ');
        if (end && (size_t) (end - rt) < size) {
            memcpy(out, rt, (size_t) (end - rt));
            out[end - rt] = '\0';
            rc = access(out, R_OK) == 0 ? 0 : -1;
        }
    }
    free(text);
    return rc;
}

/* Whether directory b holds the same tree as a: the same names, and the same files (hard links of them). */
static int same_tree(const char *a, const char *b) {
    DIR *da = opendir(a);
    if (da == NULL) return 0;
    int same = 1, count_a = 0;
    struct dirent *e;
    while (same && (e = readdir(da)) != NULL) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        count_a++;
        char x[700], y[700];
        snprintf(x, sizeof(x), "%s/%s", a, e->d_name);
        snprintf(y, sizeof(y), "%s/%s", b, e->d_name);
        struct stat sx, sy;
        if (lstat(x, &sx) != 0 || lstat(y, &sy) != 0 || (sx.st_mode & S_IFMT) != (sy.st_mode & S_IFMT)) same = 0;
        else if (S_ISDIR(sx.st_mode)) same = same_tree(x, y);
        else if (S_ISREG(sx.st_mode)) same = sx.st_dev == sy.st_dev && sx.st_ino == sy.st_ino;
    }
    closedir(da);
    if (!same) return 0;
    DIR *db = opendir(b);
    int count_b = 0;
    while (db && (e = readdir(db)) != NULL) {
        if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) count_b++;
    }
    if (db) closedir(db);
    return count_a == count_b;
}

/* Replaces every shared part of runtime with the current framework's; returns how many parts were renewed or
 * -1 on an error. Hard links: a running app keeps the files it has open. */
static int current_framework(const char *runtime, uid_t owner) {
    char current[600];
    if (store_runtime(current, sizeof(current)) != 0 || strcmp(current, runtime) == 0) return 0;
    DIR *dir = opendir(runtime);
    if (dir == NULL) return -1;
    struct dirent *e;
    int renewed = 0, rc = 0;
    while ((e = readdir(dir)) != NULL) {
        if (e->d_name[0] == '.' || is_own_part(e->d_name)) continue;
        char from[700], to[700];
        snprintf(from, sizeof(from), "%s/%s", current, e->d_name);
        snprintf(to, sizeof(to), "%s/%s", runtime, e->d_name);
        struct stat a, b;
        if (lstat(from, &a) != 0 || lstat(to, &b) != 0) continue;   // a part only one of them has
        if (S_ISREG(a.st_mode) && S_ISREG(b.st_mode)) {
            if (a.st_dev == b.st_dev && a.st_ino == b.st_ino) continue;
            char tmp[720];
            snprintf(tmp, sizeof(tmp), "%s.new", to);
            unlink(tmp);
            if (link(from, tmp) != 0 || rename(tmp, to) != 0) { rc = -1; continue; }
            renewed++;
        } else if (S_ISDIR(a.st_mode) && S_ISDIR(b.st_mode)) {
            if (same_tree(from, to)) continue;
            char tmp[720];
            snprintf(tmp, sizeof(tmp), "%s.new", to);
            nftw(tmp, remove_entry, 16, FTW_DEPTH | FTW_PHYS);
            if (clone_tree(from, tmp, NULL, owner) != 0) { rc = -1; continue; }
            char old[720];
            snprintf(old, sizeof(old), "%s.old", to);
            nftw(old, remove_entry, 16, FTW_DEPTH | FTW_PHYS);
            if (rename(to, old) != 0 || rename(tmp, to) != 0) { rc = -1; continue; }
            nftw(old, remove_entry, 16, FTW_DEPTH | FTW_PHYS);
            renewed++;
        }
    }
    closedir(dir);
    return rc == 0 ? renewed : -1;
}

/* Stops the spawner of the package (named n chars of name) that serves its registered socket; 1 if one was. */
static int stop_spawner(const char *name, size_t n) {
    char path[600], pkg[300];
    if (n >= sizeof(pkg)) return 0;
    memcpy(pkg, name, n); pkg[n] = '\0';
    snprintf(path, sizeof(path), REGISTRY "/%s", pkg);
    char *sock = read_file(path, NULL);     // /dev/unix/socket/<name>
    char *base = sock ? strrchr(sock, '/') : NULL;
    if (base == NULL) { free(sock); return 0; }
    base++;
    base[strcspn(base, "\n")] = '\0';
    int stopped = 0;
    DIR *proc = opendir("/proc");
    struct dirent *e;
    while (proc && (e = readdir(proc)) != NULL) {
        if (e->d_name[0] < '1' || e->d_name[0] > '9') continue;
        char cmd[700];
        snprintf(cmd, sizeof(cmd), "/proc/%s/cmdline", e->d_name);
        char args[1024];   // /proc files report no size: read what there is
        int fd = open(cmd, O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        ssize_t got = read(fd, args, sizeof(args) - 1);
        close(fd);
        if (got <= 0) continue;
        args[got] = '\0';
        size_t len = (size_t) got;
        // appspawn-x\0--socket-name\0<name>: the spawner itself, not the apps it forked (they rename themselves)
        if (strstr(args, "appspawn-x") && len > strlen(args) + 1) {
            const char *a2 = args + strlen(args) + 1;
            if (!strcmp(a2, "--socket-name") && (size_t) (a2 - args) + strlen(a2) + 1 < len &&
                !strcmp(a2 + strlen(a2) + 1, base)) {
                if (kill(atoi(e->d_name), SIGTERM) == 0) stopped = 1;
            }
        }
    }
    if (proc) closedir(proc);
    free(sock);
    return stopped;
}

/* An app's native libraries executable, as Android installs them (0755): an app may run one as a program (Chromium's
 * Crashpad starts libcrashpad_handler.so with execve; DuckDuckGo aborted on "Permission denied"). Runtimes made before
 * the installer wrote 0755, and the PC's launcher, left them 0644. */
static int lib_mode(const char *path, const struct stat *st, int flag, struct FTW *ftw) {
    (void) ftw;
    if (flag == FTW_F && S_ISREG(st->st_mode) && (st->st_mode & 0111) != 0111) chmod(path, (st->st_mode & 07777) | 0755);
    return 0;
}

static void executable_libs(const char *runtime) {
    char lib[700];
    snprintf(lib, sizeof(lib), "%s/lib", runtime);
    nftw(lib, lib_mode, 16, FTW_PHYS);
}

/* --refresh: every installed app's runtime gets the current framework (run after a restage). Not the Play hosts:
 * a restage renews their runtimes itself. Every registered app's libraries are made executable (executable_libs). */
static int refresh_all(void) {
    DIR *dir = opendir(REGISTRY);
    if (dir == NULL) return 1;
    struct dirent *e;
    int failed = 0;
    while ((e = readdir(dir)) != NULL) {
        size_t n = strlen(e->d_name);
        if (n < 7 || strcmp(e->d_name + n - 6, ".start") != 0) continue;
        int host = !strncmp(e->d_name, "com.google.android.gms.", 23) || !strncmp(e->d_name, "com.android.vending.", 20);
        char path[600], runtime[600];
        snprintf(path, sizeof(path), REGISTRY "/%s", e->d_name);
        char *text = read_file(path, NULL);
        char *ns = text ? strstr(text, "/source_app_namespace ") : NULL;
        char *rt = ns ? ns + strlen("/source_app_namespace ") : NULL;
        char *end = rt ? strchr(rt, ' ') : NULL;
        if (end && (size_t) (end - rt) < sizeof(runtime)) {
            memcpy(runtime, rt, (size_t) (end - rt));
            runtime[end - rt] = '\0';
            executable_libs(runtime);
        }
        if (!host && end && (size_t) (end - rt) < sizeof(runtime)) {
            struct stat st;
            int renewed = stat(runtime, &st) == 0 ? current_framework(runtime, st.st_uid) : -1;
            // A spawner that runs has the old framework loaded and forks from it: stopped, the router starts
            // a fresh one on the next tap. Its apps' processes go on (they are not its children to end).
            int stopped = renewed > 0 ? stop_spawner(e->d_name, (size_t) (n - 6)) : 0;
            say("%.*s: %d parts of the current framework%s", (int) (n - 6), e->d_name, renewed,
                stopped ? ", its spawner stopped" : "");
            if (renewed < 0) failed++;
        }
        free(text);
    }
    closedir(dir);
    return failed ? 1 : 0;
}

/* An uninstall request (action=uninstall): the Store removed the package; its OH app goes too. Only an app this helper
 * (or the PC's launcher) registered for the spawn router, never a Play host, and only once the Store's copy is gone.
 * The router stops knowing the app first, so a tap cannot start its spawner again; then the spawner is stopped, OH
 * uninstalls the bundle (its icon, its data with the app's runtime) and the app's stage is removed. */
static int handle_uninstall(const char *request, const char *pkg) {
    char path[700];
    if (!strcmp(pkg, "com.android.vending") || !strcmp(pkg, "com.google.android.gms") ||
        !strcmp(pkg, "com.google.android.gsf"))
        return fail(request, "a Play host is not removed");
    snprintf(path, sizeof(path), INSTALLED "/%s", pkg);
    if (access(path, F_OK) == 0) return fail(request, "the Store still has the package");
    char start[700];
    snprintf(start, sizeof(start), REGISTRY "/%s.start", pkg);
    if (access(start, F_OK) != 0) return fail(request, "not an app Westlake set up");
    char runtime[600] = "", stage[600] = "";
    if (start_paths(pkg, runtime, sizeof(runtime), stage, sizeof(stage)) != 0) stage[0] = '\0';

    // 1. The router no longer starts it; the running spawner stops (it reads the socket name from the registry entry).
    unlink(start);
    int stopped = stop_spawner(pkg, strlen(pkg));
    snprintf(path, sizeof(path), REGISTRY "/%s", pkg);
    unlink(path);

    // 2. OH removes the bundle: the home-screen icon, the app's processes and its data (the runtime lives there).
    char out[8192];
    char *uninstall[] = {"/system/bin/bm", "uninstall", "-n", (char *) pkg, NULL};
    run(uninstall, out, sizeof(out));
    int removed = strstr(out, "successfully") != NULL;

    // 3. The app's stage, if it is one of the installer's (a2hlab-app-<suffix> under the stage root).
    const char *prefix = STAGE_ROOT "/a2hlab-app-";
    if (stage[0] && !strncmp(stage, prefix, strlen(prefix)) && !strchr(stage + strlen(prefix), '/'))
        nftw(stage, remove_entry, 16, FTW_DEPTH | FTW_PHYS);

    if (!removed) {
        out[strcspn(out, "\n")] = '\0';
        say("%s: bm uninstall: %s", pkg, out);
        return fail(request, "bm uninstall did not succeed");
    }
    snprintf(path, sizeof(path), "%s/RESULT", request);
    write_file(path, "uninstalled\n", 12, 0644, (uid_t) -1);
    snprintf(path, sizeof(path), "%s/READY", request);
    unlink(path);
    say("%s uninstalled: OH bundle removed%s, stage %s", pkg, stopped ? ", its spawner stopped" : "",
        stage[0] ? stage : "(none)");
    return 0;
}

static int handle(const char *request, const char *pkg, uid_t store_uid) {
    char path[700], props_text_path[700];
    snprintf(props_text_path, sizeof(props_text_path), "%s/request.properties", request);
    char *props = read_file(props_text_path, NULL);
    if (props == NULL) return fail(request, "no request.properties");
    char action[32] = "";
    property(props, "action", action, sizeof(action));
    if (!strcmp(action, "uninstall")) {
        free(props);
        return handle_uninstall(request, pkg);
    }
    char activity[256] = "", targets[4096] = "", net_targets[4096] = "";
    property(props, "activity", activity, sizeof(activity));
    property(props, "native_targets", targets, sizeof(targets));
    property(props, "native_net_targets", net_targets, sizeof(net_targets));
    char compatible[16] = "";
    property(props, "compatible_version", compatible, sizeof(compatible));
    free(props);
    if (!activity[0]) return fail(request, "no activity");
    snprintf(path, sizeof(path), INSTALLED "/%s/base.apk", pkg);
    struct stat st;
    if (stat(path, &st) != 0 || st.st_uid != store_uid) return fail(request, "not published by the Store");

    // An installed app's runtime and stage to clone (and to sign with).
    char t_runtime[600], t_stage[600];
    // The first app on a phone has none: the Play Store host's runtime and stage then, without the host's own
    // packages (its run.sh is made an app's, and the guests are linked: see app_run_sh, link_guests).
    int from_store = 0;
    if (find_template(pkg, t_runtime, sizeof(t_runtime), t_stage, sizeof(t_stage)) != 0) {
        if (start_paths("com.android.vending", t_runtime, sizeof(t_runtime), t_stage, sizeof(t_stage)) != 0)
            return fail(request, "no installed app or Play Store host to clone a runtime from");
        from_store = 1;
        say("%s: no installed app yet; the runtime is made from the Play Store host's", pkg);
    }

    // 1. OH installs the bundle (-r keeps its uid and data on a reinstall): unsigned where this image's bundle manager
    // takes Westlake managed bundles so (westlake_bms_ext), signed where it does not or where the app is installed
    // signed already (an update must keep its signer).
    char out[65536];
    snprintf(path, sizeof(path), "%s/unsigned.hap", request);
    if (access(path, R_OK) == 0 && !unsigned_install(pkg)) {
        time_t began = time(NULL);
        if (sign_bundle(request, pkg, store_uid, compatible[0] ? compatible : "20") != 0) return fail(request, "signing");
        say("%s: signed in %lld s", pkg, (long long) (time(NULL) - began));
        snprintf(path, sizeof(path), "%s/bundle.hap", request);
    } else if (access(path, R_OK) == 0) {
        say("%s: installed unsigned, as a Westlake managed bundle", pkg);
    } else {
        snprintf(path, sizeof(path), "%s/bundle.hap", request);
    }
    char *install[] = {"/system/bin/bm", "install", "-r", "-p", path, NULL};
    run(install, out, sizeof(out));
    if (strstr(out, "successfully") == NULL) return fail(request, "bm install did not succeed");
    char *dump[] = {"/system/bin/bm", "dump", "-n", (char *) pkg, NULL};
    run(dump, out, sizeof(out));
    long long uid = json_number(out, "uid");
    long long token = json_number(out, "accessTokenIdEx");
    if (uid <= 0 || token <= 0) return fail(request, "no uid or access token in bm dump");

    // The app's runtime before this install (an update or reinstall), from its current start script.
    char previous[600] = "";
    {
        snprintf(path, sizeof(path), REGISTRY "/%s.start", pkg);
        char *text = read_file(path, NULL);
        char *ns = text ? strstr(text, "/source_app_namespace ") : NULL;
        if (ns) {
            char *rt = ns + strlen("/source_app_namespace ");
            char *rend = strchr(rt, ' ');
            if (rend && (size_t) (rend - rt) < sizeof(previous)) { memcpy(previous, rt, (size_t) (rend - rt)); previous[rend - rt] = '\0'; }
        }
        free(text);
    }

    // 2. The app's runtime and stage, cloned from an installed app's.
    char suffix[33], runtime[600], stage[600], socket[64];
    random_suffix(suffix);
    snprintf(runtime, sizeof(runtime), APP_ROOT "/%s/files/a2hlab-source-%s", pkg, suffix);
    snprintf(stage, sizeof(stage), STAGE_ROOT "/a2hlab-app-%s", suffix);
    snprintf(socket, sizeof(socket), "A2HSource%.20s", suffix);
    snprintf(path, sizeof(path), APP_ROOT "/%s/files", pkg);
    mkdir(path, 0771);
    chown(path, (uid_t) uid, (uid_t) uid);
    static const char *const runtime_skip[] = {"lib", "run.sh", "spawn-request.bin", "app-data", "private-tmp", "data",
                                               "namespace-*", "parent.log", "hk-*", "split_*", NULL};
    static const char *const stage_skip[] = {"request.bin", "parent.log", NULL};
    if (clone_tree(t_runtime, runtime, runtime_skip, (uid_t) uid) != 0) return fail(request, "runtime clone");
    int renewed = current_framework(runtime, (uid_t) uid);
    if (renewed < 0) return fail(request, "current framework");
    if (renewed > 0) say("%s: %d parts of the current framework (from the Play Store host's runtime)", pkg, renewed);
    if (from_store && link_guests(runtime, (uid_t) uid) != 0) return fail(request, "guest packages");
    if (clone_tree(t_stage, stage, stage_skip, 0) != 0) return fail(request, "stage clone");
    chown(runtime, (uid_t) uid, (uid_t) uid);

    // 3. The app's own files: libraries, run.sh, spawn request, data directories.
    char from[700], to[700];
    snprintf(to, sizeof(to), "%s/lib", runtime);
    mkdir(to, 0755);
    chown(to, (uid_t) uid, (uid_t) uid);
    snprintf(from, sizeof(from), "%s/lib", request);
    snprintf(to, sizeof(to), "%s/lib/arm64-v8a", runtime);
    if (copy_tree_owned(from, to, (uid_t) uid) != 0) return fail(request, "libraries");
    // private-tmp is the app's /data/local/tmp, with asx as the mount point of its runtime; app-data/<package> is its
    // /data/data/<package>: carried from the app's previous runtime (an update or reinstall keeps the app's data),
    // else made empty.
    for (const char *d = "app-data\0private-tmp\0private-tmp/asx\0data\0"; *d; d += strlen(d) + 1) {
        snprintf(to, sizeof(to), "%s/%s", runtime, d);
        mkdir(to, 0755);
        chown(to, (uid_t) uid, (uid_t) uid);
    }
    snprintf(to, sizeof(to), "%s/app-data/%s", runtime, pkg);
    if (previous[0]) {
        snprintf(from, sizeof(from), "%s/app-data/%s", previous, pkg);
        if (rename(from, to) == 0) say("%s: data carried from %s", pkg, previous);
    }
    if (mkdir(to, 0755) == 0 || errno == EEXIST) chown(to, (uid_t) uid, (uid_t) uid);
    snprintf(from, sizeof(from), "%s/run.sh", t_runtime);
    char *template = read_file(from, NULL);
    char splits[8192];
    split_paths(pkg, splits, sizeof(splits));
    char *script = template ? app_run_sh(template, pkg, runtime, socket, (uid_t) uid, activity, splits, targets,
                                         net_targets) : NULL;
    free(template);
    snprintf(to, sizeof(to), "%s/run.sh", runtime);
    if (script == NULL || write_file(to, script, strlen(script), 0755, (uid_t) uid) != 0) {
        free(script);
        return fail(request, "run.sh");
    }
    free(script);
    unsigned char spawn[4096];
    size_t spawn_len = spawn_request(spawn, pkg, (uid_t) uid, (unsigned long long) token);
    snprintf(to, sizeof(to), "%s/spawn-request.bin", runtime);
    if (write_file(to, spawn, spawn_len, 0600, (uid_t) uid) != 0) return fail(request, "spawn request");
    snprintf(to, sizeof(to), "%s/request.bin", stage);
    if (write_file(to, spawn, spawn_len, 0600, (uid_t) -1) != 0) return fail(request, "stage request");

    // 4. The spawn router's registry: the spawner's socket, and the start the router runs when it is gone.
    char start[2048];
    int n = snprintf(start, sizeof(start),
                     "#!/system/bin/sh\n# %s: starts its spawner on /dev/unix/socket/%s, as Westlake's installer set it "
                     "up; the spawn router runs this when that spawner is gone.\nnohup %s/source_app_namespace %s %lld "
                     "/system/bin/sh /data/local/tmp/asx/run.sh >>%s/parent.log 2>&1 </dev/null &\n",
                     pkg, socket, stage, runtime, uid, stage);
    snprintf(to, sizeof(to), REGISTRY "/%s.start", pkg);
    if (write_file(to, start, (size_t) n, 0700, (uid_t) -1) != 0) return fail(request, "start script");
    char sock[128];
    n = snprintf(sock, sizeof(sock), "/dev/unix/socket/%s\n", socket);
    snprintf(to, sizeof(to), REGISTRY "/%s", pkg);
    if (write_file(to, sock, (size_t) n, 0600, (uid_t) -1) != 0) return fail(request, "registry entry");

    snprintf(path, sizeof(path), "%s/RESULT", request);
    char text[256];
    n = snprintf(text, sizeof(text), "installed uid=%lld runtime=%s\n", uid, runtime);
    write_file(path, text, (size_t) n, 0644, (uid_t) -1);
    snprintf(path, sizeof(path), "%s/READY", request);
    unlink(path);
    say("%s installed: uid %lld, runtime %s (cloned from %s)", pkg, uid, runtime, t_runtime);
    return 0;
}

static void scan(const char *root, uid_t store_uid) {
    DIR *dir = opendir(root);
    if (dir == NULL) return;
    struct dirent *e;
    while ((e = readdir(dir)) != NULL) {
        if (e->d_name[0] == '.' || !valid_package(e->d_name)) continue;
        char request[600], ready[700];
        snprintf(request, sizeof(request), "%s/%s", root, e->d_name);
        snprintf(ready, sizeof(ready), "%s/READY", request);
        struct stat st;
        if (stat(request, &st) != 0 || !S_ISDIR(st.st_mode) || access(ready, F_OK) != 0) continue;
        if (st.st_uid != store_uid) { fail(request, "not the Store's request"); continue; }
        handle(request, e->d_name, store_uid);
    }
    closedir(dir);
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--refresh")) {
        g_log = fopen(STAGE_ROOT "/installd.log", "a");
        if (g_log == NULL) g_log = stderr;
        return refresh_all();
    }
    int once = 0;
    const char *root = REQUESTS;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--once")) once = 1; else root = argv[i];
    }
    g_log = fopen(STAGE_ROOT "/installd.log", "a");
    if (g_log == NULL) g_log = stderr;
    struct stat st;
    if (stat(INSTALLED, &st) != 0) { say("no %s", INSTALLED); return 1; }
    uid_t store_uid = st.st_uid;   // the Play Store publishes there; only its requests are taken
    mkdir(root, 0755);
    chown(root, store_uid, store_uid);
    say("westlake_installd: requests in %s from uid %u", root, (unsigned) store_uid);
    do {
        scan(root, store_uid);
        if (!once) sleep(5);
    } while (!once);
    return 0;
}
