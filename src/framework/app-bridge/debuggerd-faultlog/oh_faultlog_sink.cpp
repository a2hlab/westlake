/*
 * oh_faultlog_sink.cpp — output bridge from AOSP crash_dump64 to OH faultloggerd
 *
 * WHY THIS EXISTS
 *   crash_dump64 unwinds EVERY thread of the target process and engraves the
 *   full tombstone text, but it needs somewhere to write it.  Upstream asks
 *   `tombstoned` for that fd; this device has no tombstoned, so upstream falls
 *   back to /dev/null and the whole multi-thread text is discarded -- only the
 *   crashing thread's copy survives, because libdebuggerd mirrors that one into
 *   the log.  OpenHarmony already runs an equivalent service (faultloggerd)
 *   that hands out exactly such an fd, so this file speaks its protocol instead
 *   of porting tombstoned.
 *
 *   Same shape as the impersonating liblog transport
 *   (framework/app-bridge/liblog-hilog/oh_hilog_transport.cpp): the protocol is
 *   PORTED byte for byte, no OH library is linked.
 *
 * OH SOURCES THIS MIRRORS (base/hiviewdfx/faultloggerd)
 *   interfaces/common/dfx_socket_request.h    -- socket names, request struct,
 *                                                type and response enums
 *   interfaces/innerkits/faultloggerd_client/faultloggerd_client.cpp
 *                                             -- which socket serves which type
 *   interfaces/innerkits/faultloggerd_client/faultloggerd_socket.cpp
 *                                             -- connect / send / receive-fd
 *   services/fault_logger_service.cpp         -- server side: for the
 *       crash-socket types the only check is "did it arrive on the crash
 *       socket"; there is no uid/pid credential check, which is what makes this
 *       bridge possible from our crash_dump64 (processdump domain)
 *   services/temp_file_manager.cpp            -- output file naming
 *
 * TYPE CHOICE
 *   CPP_STACKTRACE, not CPP_CRASH.  The server records a CPP_CRASH file
 *   creation, and OH's own dump-catcher path then answers "process has crashed"
 *   for that pid.  These dumps are diagnostics for a process OH does not
 *   manage, so they must not enter OH's crash bookkeeping.  Output lands in
 *   /data/log/faultlog/temp/stacktrace-<pid>-<milliseconds>.
 *
 * FAILURE POLICY
 *   Any failure returns non-zero and the caller continues down the upstream
 *   path.  Worst case equals the behaviour before this file existed (no
 *   tombstoned -> /dev/null), so the bridge cannot make things worse.
 */

#include <sys/socket.h>
#include <sys/types.h>
#include <sys/un.h>

#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <async_safe/log.h>

// ---- OH protocol constants (dfx_socket_request.h) --------------------------
static const char kOhSocketPath[] = "/dev/unix/socket/faultloggerd.crash.server";

// FaultLoggerClientType::LOG_FILE_DES_CLIENT
static const int8_t kOhClientLogFileDes = 0;
// FaultLoggerType::CPP_STACKTRACE
static const int32_t kOhTypeCppStacktrace = 101;
// ResponseCode::REQUEST_SUCCESS
static const int32_t kOhResponseSuccess = 0;

struct OhRequestDataHead {
  int8_t clientType;
  int32_t clientPid;
} __attribute__((packed));

struct OhFaultLoggerdRequest {
  OhRequestDataHead head;
  int32_t pid;
  int32_t type;
  int32_t tid;
  uint64_t time;
  // OH 7.0.0.39 appended this field (dfx_socket_request.h FaultLoggerdRequest),
  // and FaultLoggerService rejects any request whose size is not exactly
  // sizeof(FaultLoggerdRequest).  FileDesService only acts on it when it is
  // true or when the type is MINIDUMP; 0 keeps the CPP_STACKTRACE path as before.
  int32_t minidump;
} __attribute__((packed));

// This layout is an ABI shared with a service we do not build.  A silent change
// on either side would surface as an unexplained rejection, so pin the sizes.
static_assert(sizeof(OhRequestDataHead) == 5, "OH RequestDataHead must stay packed at 5 bytes");
static_assert(sizeof(OhFaultLoggerdRequest) == 29,
              "OH FaultLoggerdRequest must stay packed at 29 bytes (OH 7.0.0.39)");

// crash_dump64 asks for its output fd exactly once, so one slot is enough.
// -1 means "no bridge socket in this process", which is also what makes
// oh_faultlog_owns() answer false for an upstream tombstoned socket.
static int g_oh_sock = -1;

static uint64_t OhNowMs() {
  struct timespec ts = {};
  if (clock_gettime(CLOCK_REALTIME, &ts) != 0) {
    return 0;  // the server fills in its own timestamp when this is 0
  }
  return static_cast<uint64_t>(ts.tv_sec) * 1000ULL +
         static_cast<uint64_t>(ts.tv_nsec) / 1000000ULL;
}

static int OhReceiveFd(int sock) {
  // The server replies with a one-byte payload plus the fd in SCM_RIGHTS.
  char data[8] = {};
  struct iovec iov = {};
  iov.iov_base = data;
  iov.iov_len = sizeof(data);

  union {
    struct cmsghdr align;
    char buf[CMSG_SPACE(sizeof(int))];
  } control = {};

  struct msghdr msg = {};
  msg.msg_iov = &iov;
  msg.msg_iovlen = 1;
  msg.msg_control = control.buf;
  msg.msg_controllen = sizeof(control.buf);

  ssize_t rc = TEMP_FAILURE_RETRY(recvmsg(sock, &msg, 0));
  if (rc < 0) {
    async_safe_format_log(ANDROID_LOG_ERROR, "libc", "oh_faultlog: recvmsg failed: %s",
                          strerror(errno));
    return -1;
  }
  struct cmsghdr* cmsg = CMSG_FIRSTHDR(&msg);
  if (cmsg == nullptr || cmsg->cmsg_level != SOL_SOCKET || cmsg->cmsg_type != SCM_RIGHTS ||
      cmsg->cmsg_len != CMSG_LEN(sizeof(int))) {
    async_safe_format_log(ANDROID_LOG_ERROR, "libc",
                          "oh_faultlog: reply carried no file descriptor");
    return -1;
  }
  int fd = -1;
  memcpy(&fd, CMSG_DATA(cmsg), sizeof(fd));
  return fd;
}

extern "C" int oh_faultlog_open(pid_t target_pid, int* out_sock, int* out_fd) {
  if (out_sock == nullptr || out_fd == nullptr) {
    return -1;
  }

  int sock = TEMP_FAILURE_RETRY(socket(AF_LOCAL, SOCK_STREAM, 0));
  if (sock < 0) {
    async_safe_format_log(ANDROID_LOG_ERROR, "libc", "oh_faultlog: socket failed: %s",
                          strerror(errno));
    return -1;
  }

  struct sockaddr_un addr = {};
  addr.sun_family = AF_LOCAL;
  if (sizeof(kOhSocketPath) > sizeof(addr.sun_path)) {
    close(sock);
    return -1;
  }
  memcpy(addr.sun_path, kOhSocketPath, sizeof(kOhSocketPath));
  socklen_t len = static_cast<socklen_t>(offsetof(struct sockaddr_un, sun_path) +
                                         strlen(addr.sun_path) + 1);
  if (TEMP_FAILURE_RETRY(connect(sock, reinterpret_cast<struct sockaddr*>(&addr), len)) != 0) {
    async_safe_format_log(ANDROID_LOG_WARN, "libc", "oh_faultlog: connect(%s) failed: %s",
                          kOhSocketPath, strerror(errno));
    close(sock);
    return -1;
  }

  OhFaultLoggerdRequest request = {};
  request.head.clientType = kOhClientLogFileDes;
  request.head.clientPid = static_cast<int32_t>(getpid());
  request.pid = static_cast<int32_t>(target_pid);  // names the file after the target
  request.type = kOhTypeCppStacktrace;
  request.tid = static_cast<int32_t>(gettid());
  request.time = OhNowMs();
  request.minidump = 0;

  ssize_t written = TEMP_FAILURE_RETRY(write(sock, &request, sizeof(request)));
  if (written != static_cast<ssize_t>(sizeof(request))) {
    async_safe_format_log(ANDROID_LOG_ERROR, "libc", "oh_faultlog: short request write (%zd): %s",
                          written, strerror(errno));
    close(sock);
    return -1;
  }

  int32_t response = -1;
  ssize_t got = TEMP_FAILURE_RETRY(read(sock, &response, sizeof(response)));
  if (got != static_cast<ssize_t>(sizeof(response)) || response != kOhResponseSuccess) {
    // Print the code rather than guess: a rejection here would mean the server's
    // filter changed, and that filter is the one assumption this bridge rests on.
    async_safe_format_log(ANDROID_LOG_ERROR, "libc",
                          "oh_faultlog: faultloggerd refused the request (read=%zd, code=%d)", got,
                          response);
    close(sock);
    return -1;
  }

  int fd = OhReceiveFd(sock);
  if (fd < 0) {
    close(sock);
    return -1;
  }

  // Deliberately NOT O_APPEND, although that is what upstream does with a
  // tombstoned fd.  SELinux checks `append` instead of `write` once a file
  // descriptor carries O_APPEND, and OH grants processdump only
  // { getattr open read write } on faultloggerd_temp_file -- measured
  // 2026-09-08 as `avc: denied { append } ... comm="crash_dump32"
  // tcontext=u:object_r:faultloggerd_temp_file:s0`, which left the file empty
  // and made faultloggerd delete it as "invalid file size 0".  Nothing is lost:
  // the server just created this file with O_CREAT|O_TRUNC and we are its only
  // writer, so there is nothing to append past.

  g_oh_sock = sock;
  *out_sock = sock;
  *out_fd = fd;
  async_safe_format_log(ANDROID_LOG_INFO, "libc",
                        "oh_faultlog: writing tombstone for pid %d to faultloggerd (fd %d)",
                        static_cast<int>(target_pid), fd);
  return 0;
}

extern "C" bool oh_faultlog_owns(int sock) {
  return sock >= 0 && sock == g_oh_sock;
}
