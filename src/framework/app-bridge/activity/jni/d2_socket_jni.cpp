#include "d2_peer_credentials.h"

#include <array>
#include <cerrno>
#include <chrono>
#include <climits>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <jni.h>
#include <memory>
#include <new>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

namespace {

using Clock = std::chrono::steady_clock;
constexpr size_t HEADER = 24;
constexpr size_t MAX_BYTES = 1024 * 1024;
constexpr size_t MAX_FDS = 32;
constexpr auto IO_TIMEOUT = std::chrono::seconds(30);
// Linux UAPI asm-generic/socket.h. Older bundled headers omit the symbol.
#if defined(__linux__)
constexpr int PEER_PID_FD = 77;
#endif
#ifdef MSG_NOSIGNAL
constexpr int NO_SIGPIPE = MSG_NOSIGNAL;
#else
constexpr int NO_SIGPIPE = 0;
#endif

void Fail(JNIEnv* env, int error, const char* type = "java/io/IOException")
{
    jclass exception = env->FindClass(type);
    if (exception) env->ThrowNew(exception, strerror(error));
}

jint CloseAndFail(JNIEnv* env, int fd, int error, const char* type = "java/io/IOException")
{
    close(fd);
    Fail(env, error, type);
    return -1;
}

bool Wait(int fd, short events, Clock::time_point until)
{
    for (;;) {
        int timeout = -1;
        if (until != Clock::time_point::max()) {
            auto left = std::chrono::duration_cast<std::chrono::milliseconds>(until - Clock::now());
            if (left.count() <= 0) {
                errno = ETIMEDOUT;
                return false;
            }
            timeout = static_cast<int>(left.count());
        }
        pollfd ready{fd, events, 0};
        int rc = poll(&ready, 1, timeout);
        if (rc > 0) return true;
        if (rc == 0) {
            errno = ETIMEDOUT;
            return false;
        }
        if (errno != EINTR) return false;
    }
}

enum class ConfigureResult { Ready, Failed, PeerDisconnected };

ConfigureResult Configure(int fd, [[maybe_unused]] bool accepted = false)
{
#if defined(__linux__)
    const int enabled = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_PASSCRED, &enabled, sizeof(enabled)) < 0) {
        return ConfigureResult::Failed;
    }
#endif
#if defined(__APPLE__)
    const int enabled = 1;
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0) return ConfigureResult::Failed;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &enabled, sizeof(enabled)) < 0) {
        // A peer can disconnect before the newly accepted socket is configured.
        const int error = errno;
        if (accepted && (error == EINVAL || error == ECONNRESET || error == EPIPE)) {
            return ConfigureResult::PeerDisconnected;
        }
        return ConfigureResult::Failed;
    }
#endif
    const int flags = fcntl(fd, F_GETFL);
    if (flags < 0) return ConfigureResult::Failed;
    if (fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {
        return ConfigureResult::Failed;
    }
    return ConfigureResult::Ready;
}

auto Deadline(jint timeoutMillis)
{
    return Clock::now() + (timeoutMillis > 0 ? std::chrono::milliseconds(timeoutMillis)
                                            : IO_TIMEOUT);
}

bool Connect(int fd, const sockaddr* address, socklen_t size, jint timeoutMillis)
{
    if (connect(fd, address, size) == 0) return true;
    if (errno != EINPROGRESS && errno != EINTR) return false;
    if (!Wait(fd, POLLOUT, Deadline(timeoutMillis))) return false;
    int error = 0;
    socklen_t count = sizeof(error);
    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &count) != 0) return false;
    if (count != sizeof(error)) {
        errno = EPROTO;
        return false;
    }
    errno = error;
    return error == 0;
}

class ReceivedFds final {
public:
    ~ReceivedFds()
    {
        for (size_t i = 0; i < count; i++) close(values[i]);
    }

    bool Read(msghdr& message, [[maybe_unused]] const adapter::d2::PeerCredentials& peer)
    {
        bool valid = (message.msg_flags & MSG_CTRUNC) == 0;
#if defined(__linux__)
        bool senderVerified = false;
#endif
        for (cmsghdr* c = CMSG_FIRSTHDR(&message); c; c = CMSG_NXTHDR(&message, c)) {
#if defined(__linux__)
            if (c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_CREDENTIALS) {
                if (senderVerified || c->cmsg_len != CMSG_LEN(sizeof(ucred))) {
                    valid = false;
                    continue;
                }
                ucred sender{};
                memcpy(&sender, CMSG_DATA(c), sizeof(sender));
                senderVerified = adapter::d2::MatchesFrameSender(
                        {sender.uid, sender.gid, sender.pid}, peer);
                valid = valid && senderVerified;
                continue;
            }
#endif
            if (c->cmsg_level != SOL_SOCKET || c->cmsg_type != SCM_RIGHTS
                    || c->cmsg_len < CMSG_LEN(0) || (c->cmsg_len - CMSG_LEN(0)) % sizeof(int)) {
                valid = false;
                continue;
            }
            size_t size = (c->cmsg_len - CMSG_LEN(0)) / sizeof(int);
            const int* incoming = reinterpret_cast<const int*>(CMSG_DATA(c));
            for (size_t i = 0; i < size; i++) {
                int fd = incoming[i];
                if (count == values.size()) {
                    close(fd);
                    valid = false;
                    continue;
                }
                values[count++] = fd;
#if defined(__APPLE__)
                if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0) valid = false;
#endif
            }
        }
#if defined(__linux__)
        valid = valid && senderVerified;
#endif
        if (!valid) errno = EPROTO;
        return valid;
    }

    std::array<jint, MAX_FDS> values{};
    size_t count = 0;
};

ssize_t ReadBytes(int fd, uint8_t* write, size_t size, ReceivedFds& fds,
        const adapter::d2::PeerCredentials& peer, Clock::time_point end)
{
    size_t done = 0;
    while (done < size) {
        if (!Wait(fd, POLLIN, end)) return -1;
        constexpr size_t controlSize = CMSG_SPACE(MAX_FDS * sizeof(int))
#if defined(__linux__)
                + CMSG_SPACE(sizeof(ucred))
#endif
                ;
        alignas(cmsghdr) char control[controlSize]{};
        iovec buffer{write + done, size - done};
        msghdr message{};
        message.msg_iov = &buffer;
        message.msg_iovlen = 1;
        message.msg_control = control;
        message.msg_controllen = sizeof(control);
#if defined(__linux__)
        constexpr int flags = MSG_CMSG_CLOEXEC;
#else
        constexpr int flags = 0;
#endif
        ssize_t n = recvmsg(fd, &message, flags);
        if (n < 0 && (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK)) continue;
        if (n <= 0) return n < 0 ? n : static_cast<ssize_t>(done);
        if (!fds.Read(message, peer)) return -1;
        done += n;
    }
    return done;
}

uint32_t LittleEndianInt(const uint8_t* in)
{
    return uint32_t(in[0]) | (uint32_t(in[1]) << 8) | (uint32_t(in[2]) << 16)
            | (uint32_t(in[3]) << 24);
}

jint Open(JNIEnv* env, jstring name, bool listener, jint timeoutMillis, bool reportUnavailable)
{
    const char* chars = env->GetStringUTFChars(name, nullptr);
    if (!chars) return -1;
    sockaddr_un address{};
    address.sun_family = AF_UNIX;
    size_t length = strlen(chars);
#if defined(__linux__)
    bool abstract = length > 1 && chars[0] == '@';
    constexpr int socketFlags = SOCK_CLOEXEC;
#else
    bool abstract = false;
    constexpr int socketFlags = 0;
#endif
    bool valid = length > 0 && length < sizeof(address.sun_path) && (abstract || chars[0] == '/');
    if (valid) {
        memcpy(address.sun_path, chars, length + 1);
        if (abstract) address.sun_path[0] = '\0';
    }
    env->ReleaseStringUTFChars(name, chars);
    if (!valid) {
        Fail(env, EINVAL);
        return -1;
    }

    int fd = socket(AF_UNIX, SOCK_STREAM | socketFlags, 0);
    if (fd < 0) {
        Fail(env, errno);
        return -1;
    }
    if (Configure(fd) != ConfigureResult::Ready) return CloseAndFail(env, fd, errno);
    auto* socketAddress = reinterpret_cast<const sockaddr*>(&address);
    const socklen_t size = offsetof(sockaddr_un, sun_path) + length + (abstract ? 0 : 1);
    if (listener) {
        if (bind(fd, socketAddress, size) < 0) {
            return CloseAndFail(env, fd, errno, errno == EADDRINUSE
                    ? "java/net/BindException" : "java/io/IOException");
        }
        if (listen(fd, 16) < 0) return CloseAndFail(env, fd, errno);
    } else if (!Connect(fd, socketAddress, size, timeoutMillis)) {
        const int error = errno;
        if (error == ECONNREFUSED || error == ENOENT) {
            return CloseAndFail(env, fd, error, reportUnavailable
                    ? "adapter/activity/D2UnixSocket$EndpointUnavailable" : "java/net/ConnectException");
        }
        return CloseAndFail(env, fd, error);
    }
    return fd;
}

} // namespace

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_D2UnixSocket_open(JNIEnv* env, jclass, jstring name, jboolean listener, jint timeoutMillis)
{
    return Open(env, name, listener, timeoutMillis, false);
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_D2UnixSocket_openReportingUnavailable(JNIEnv* env, jclass, jstring name, jint timeoutMillis)
{
    return Open(env, name, false, timeoutMillis, true);
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_D2UnixSocket_accept(JNIEnv* env, jclass, jint listener)
{
    while (Wait(listener, POLLIN, Clock::time_point::max())) {
        pollfd state{listener, POLLIN, 0};
        if (poll(&state, 1, 0) > 0 && (state.revents & (POLLHUP | POLLERR | POLLNVAL))) {
            errno = ECONNABORTED;
            break;
        }
#if defined(__linux__)
        int fd = accept4(listener, nullptr, nullptr, SOCK_CLOEXEC);
#else
        int fd = accept(listener, nullptr, nullptr);
#endif
        if (fd >= 0) {
            const auto result = Configure(fd, true);
            if (result == ConfigureResult::PeerDisconnected) {
                close(fd);
                continue;
            }
            if (result == ConfigureResult::Failed) return CloseAndFail(env, fd, errno);
            return fd;
        }
        if (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) break;
    }
    Fail(env, errno);
    return -1;
}

extern "C" JNIEXPORT jintArray JNICALL
Java_adapter_activity_D2UnixSocket_peer(JNIEnv* env, jclass, jint fd)
{
    adapter::d2::PeerCredentials peer{};
    if (!adapter::d2::ReadPeerCredentials(fd, peer)) {
        Fail(env, errno);
        return nullptr;
    }
    if (peer.uid > INT_MAX) {
        Fail(env, ERANGE);
        return nullptr;
    }
    const jint ids[] = {static_cast<jint>(peer.uid), peer.pid};
    jintArray result = env->NewIntArray(2);
    if (result) env->SetIntArrayRegion(result, 0, 2, ids);
    return result;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_D2UnixSocket_peerProcessAlive(JNIEnv* env, jclass, jint fd)
{
#if defined(__linux__)
    int pidFd = -1;
    socklen_t count = sizeof(pidFd);
    if (getsockopt(fd, SOL_SOCKET, PEER_PID_FD, &pidFd, &count) != 0) {
        int error = errno;
        // Kernels may report EINVAL or ESRCH when the original task has gone.
        // Kernels without the option also cannot attest a live peer.
        if (error != EINVAL && error != ESRCH && error != ENOPROTOOPT && error != ENOTSUP) {
            Fail(env, error);
        }
        return JNI_FALSE;
    }
    if (pidFd < 0 || count != sizeof(pidFd)) {
        if (pidFd >= 0) close(pidFd);
        Fail(env, EPROTO);
        return JNI_FALSE;
    }
    pollfd ready{pidFd, POLLIN, 0};
    int result;
    do {
        result = poll(&ready, 1, 0);
    } while (result < 0 && errno == EINTR);
    int error = errno;
    close(pidFd);
    if (result < 0) Fail(env, error);
    return result == 0;
#else
    (void)fd;
    Fail(env, ENOTSUP);
    return JNI_FALSE;
#endif
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_D2UnixSocket_openPeerPidFd(JNIEnv* env, jclass, jint socket)
{
#if defined(__linux__)
    int pidFd = -1;
    socklen_t count = sizeof(pidFd);
    if (getsockopt(socket, SOL_SOCKET, PEER_PID_FD, &pidFd, &count) != 0) {
        Fail(env, errno);
        return -1;
    }
    if (pidFd < 0 || count != sizeof(pidFd)) {
        if (pidFd >= 0) close(pidFd);
        Fail(env, EPROTO);
        return -1;
    }
    return pidFd;
#else
    (void)socket;
    Fail(env, ENOTSUP);
    return -1;
#endif
}

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_D2UnixSocket_pidFdMatchesLiveProcess(JNIEnv*, jclass, jint fd, jint expected)
{
#if defined(__linux__)
    if (fd < 0 || expected <= 0) return JNI_FALSE;
    char path[64]{};
    std::snprintf(path, sizeof(path), "/proc/self/fd/%d", fd);
    constexpr char pidFdName[] = "anon_inode:[pidfd]";
    char kind[sizeof(pidFdName) + 1]{};
    if (readlink(path, kind, sizeof(kind)) != static_cast<ssize_t>(sizeof(pidFdName) - 1)
            || std::memcmp(kind, pidFdName, sizeof(pidFdName) - 1) != 0) {
        return JNI_FALSE;
    }
    std::snprintf(path, sizeof(path), "/proc/self/fdinfo/%d", fd);
    auto* info = std::fopen(path, "re");
    if (!info) return JNI_FALSE;
    bool matched = false;
    char line[128]{};
    while (std::fgets(line, sizeof(line), info)) {
        if (std::strncmp(line, "Pid:", 4) != 0) continue;
        int pid = -1;
        char extra;
        matched = std::sscanf(line + 4, " %d %c", &pid, &extra) == 1 && pid == expected;
        break;
    }
    std::fclose(info);
    if (!matched) return JNI_FALSE;
    pollfd ready{fd, POLLIN, 0};
    int result;
    do {
        result = poll(&ready, 1, 0);
    } while (result < 0 && errno == EINTR);
    return result == 0;
#else
    (void)fd;
    (void)expected;
    return JNI_FALSE;
#endif
}

extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_D2UnixSocket_requireIdlePeer(JNIEnv* env, jclass, jint fd)
{
    pollfd ready{fd, POLLIN, 0};
    int result = poll(&ready, 1, 0);
    if (result > 0) Fail(env, ECONNRESET);
    if (result < 0 && errno != EINTR) Fail(env, errno);
}

extern "C" JNIEXPORT jobject JNICALL
Java_adapter_activity_D2UnixSocket_receive(JNIEnv* env, jclass, jint fd, jboolean allowIdle, jint timeoutMillis)
{
    if (allowIdle && !Wait(fd, POLLIN, Clock::time_point::max())) {
        Fail(env, errno);
        return nullptr;
    }
    uint8_t header[HEADER]{};
    ReceivedFds fds;
    const auto end = Deadline(timeoutMillis);
    adapter::d2::PeerCredentials peer{};
#if defined(__linux__)
    if (!adapter::d2::ReadPeerCredentials(fd, peer)) {
        Fail(env, errno);
        return nullptr;
    }
#endif
    ssize_t n = ReadBytes(fd, header, HEADER, fds, peer, end);
    if (n == 0) return nullptr;
    if (n != HEADER) {
        Fail(env, n < 0 ? errno : EPROTO);
        return nullptr;
    }
    const uint32_t length = LittleEndianInt(header + 20);
    if (length > MAX_BYTES) {
        Fail(env, EMSGSIZE);
        return nullptr;
    }
    const size_t total = HEADER + length;
    std::unique_ptr<uint8_t[]> bytes(new (std::nothrow) uint8_t[total]);
    if (!bytes) {
        Fail(env, ENOMEM);
        return nullptr;
    }
    memcpy(bytes.get(), header, HEADER);
    const size_t attached = fds.count;
    n = ReadBytes(fd, bytes.get() + HEADER, length, fds, peer, end);
    if (n != static_cast<ssize_t>(length) || fds.count != attached) {
        Fail(env, n < 0 ? errno : EPROTO);
        return nullptr;
    }
    jclass frame = env->FindClass("adapter/activity/D2Frame");
    if (!frame) return nullptr;
    jmethodID create = env->GetStaticMethodID(frame, "received", "([B[I)Ladapter/activity/D2Frame;");
    if (!create) return nullptr;
    jbyteArray javaFrame = env->NewByteArray(total);
    if (!javaFrame) return nullptr;
    jintArray javaFds = env->NewIntArray(fds.count);
    if (!javaFds) return nullptr;
    env->SetByteArrayRegion(javaFrame, 0, total, reinterpret_cast<jbyte*>(bytes.get()));
    env->SetIntArrayRegion(javaFds, 0, fds.count, fds.values.data());
    if (env->ExceptionCheck()) return nullptr;
    jobject result = env->CallStaticObjectMethod(frame, create, javaFrame, javaFds);
    // Native owns the descriptors until Java returns a constructed frame.
    if (result != nullptr && !env->ExceptionCheck()) fds.count = 0;
    return result;
}

extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_D2UnixSocket_send(JNIEnv* env, jclass, jint fd, jbyteArray data, jintArray fds, jint timeoutMillis)
{
    const jsize total = env->GetArrayLength(data);
    const jsize fdCount = env->GetArrayLength(fds);
    if (total < static_cast<jsize>(HEADER) || total > static_cast<jsize>(HEADER + MAX_BYTES)
            || fdCount > static_cast<jsize>(MAX_FDS)) {
        Fail(env, EMSGSIZE);
        return;
    }
    std::unique_ptr<jbyte[]> bytes(new (std::nothrow) jbyte[total]);
    if (!bytes) {
        Fail(env, ENOMEM);
        return;
    }
    env->GetByteArrayRegion(data, 0, total, bytes.get());
    alignas(cmsghdr) char control[CMSG_SPACE(MAX_FDS * sizeof(int))]{};
    msghdr message{};
    if (fdCount) {
        message.msg_control = control;
        message.msg_controllen = CMSG_SPACE(fdCount * sizeof(int));
        cmsghdr* c = CMSG_FIRSTHDR(&message);
        c->cmsg_level = SOL_SOCKET;
        c->cmsg_type = SCM_RIGHTS;
        c->cmsg_len = CMSG_LEN(fdCount * sizeof(int));
        env->GetIntArrayRegion(fds, 0, fdCount, reinterpret_cast<jint*>(CMSG_DATA(c)));
    }
    if (env->ExceptionCheck()) return;

    size_t sent = 0;
    const auto end = Deadline(timeoutMillis);
    while (sent < static_cast<size_t>(total) && Wait(fd, POLLOUT, end)) {
        iovec buffer{bytes.get() + sent, total - sent};
        message.msg_iov = &buffer;
        message.msg_iovlen = 1;
        ssize_t n = sendmsg(fd, &message, NO_SIGPIPE);
        if (n < 0 && (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK)) continue;
        if (n <= 0) {
            if (n == 0) errno = EPIPE;
            break;
        }
        sent += n;
        message.msg_control = nullptr;
        message.msg_controllen = 0;
    }
    if (sent != static_cast<size_t>(total)) Fail(env, errno);
}

extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_D2UnixSocket_shutdown(JNIEnv*, jclass, jint fd)
{
    shutdown(fd, SHUT_RDWR);
}

extern "C" JNIEXPORT void JNICALL
Java_adapter_activity_D2UnixSocket_closeDescriptor(JNIEnv*, jclass, jint fd)
{
    close(fd);
}
