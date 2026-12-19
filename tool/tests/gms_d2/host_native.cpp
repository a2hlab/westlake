#include "d2_peer_credentials.h"

#include <arpa/inet.h>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <jni.h>
#include <sys/socket.h>
#include <unistd.h>

using adapter::d2::PeerCredentials;
using adapter::d2::ReadPeerCredentials;

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_HostNative_uid(JNIEnv*, jclass)
{
    return getuid();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_HostNative_rejectsNonUnixPeer(JNIEnv*, jclass)
{
    int ends[2];
    if (pipe(ends) != 0) return false;
    PeerCredentials peer{99, 88, 77};
    bool nonSocket = !ReadPeerCredentials(ends[0], peer)
            && peer.uid == 99 && peer.gid == 88 && peer.pid == 77;
    close(ends[0]);
    close(ends[1]);

    int listener = socket(AF_INET, SOCK_STREAM, 0);
    int client = socket(AF_INET, SOCK_STREAM, 0);
    bool inet = false;
    if (listener >= 0 && client >= 0) {
        sockaddr_in address{};
        address.sin_family = AF_INET;
        address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        socklen_t size = sizeof(address);
        auto* ptr = reinterpret_cast<sockaddr*>(&address);
        if (bind(listener, ptr, size) == 0 && listen(listener, 1) == 0
                && getsockname(listener, ptr, &size) == 0 && connect(client, ptr, size) == 0) {
            inet = !ReadPeerCredentials(client, peer)
                    && peer.uid == 99 && peer.gid == 88 && peer.pid == 77;
        }
    }
    if (listener >= 0) close(listener);
    if (client >= 0) close(client);
    return nonSocket && inet;
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_HostNative_openFile(JNIEnv* env, jclass, jstring path)
{
    const char* chars = env->GetStringUTFChars(path, nullptr);
    if (!chars) return -1;
    int fd = open(chars, O_RDONLY | O_CLOEXEC);
    env->ReleaseStringUTFChars(path, chars);
    return fd;
}

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_HostNative_readByte(JNIEnv*, jclass, jint fd)
{
    unsigned char single;
    return read(fd, &single, 1) == 1 ? single : -1;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_adapter_activity_HostNative_closeOnExec(JNIEnv*, jclass, jint fd)
{
    int flags = fcntl(fd, F_GETFD);
    return flags >= 0 && (flags & FD_CLOEXEC);
}

#if defined(__linux__)
extern "C" jobject Java_adapter_activity_D2UnixSocket_receive(JNIEnv*, jclass, jint, jboolean, jint);

namespace {

int CountFds()
{
    DIR* directory = opendir("/proc/self/fd");
    if (!directory) return -1;
    int count = 0;
    while (readdir(directory)) count++;
    closedir(directory);
    return count;
}

bool RejectFrame(JNIEnv* env, int count, int kind)
{
    int endpoints[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, endpoints) != 0) return false;
    int payloadFd = open("/dev/null", O_RDONLY | O_CLOEXEC);
    if (payloadFd < 0) {
        close(endpoints[0]);
        close(endpoints[1]);
        return false;
    }
    unsigned char header[24]{0x32, 0x44, 0x48, 0x4e, 2, 0, 3, 0, 1};
    header[16] = 2; // HAS_FDS.
    if (kind == 0) header[0] ^= 0xff;
    if (kind == 1) header[22] = 0x20; // 2 MiB body, exceeding the limit.
    alignas(cmsghdr) char contents[CMSG_SPACE(33 * sizeof(int))]{};
    iovec data{header, sizeof(header)};
    msghdr message{};
    message.msg_iov = &data;
    message.msg_iovlen = 1;
    message.msg_control = contents;
    message.msg_controllen = CMSG_SPACE(count * sizeof(int));
    cmsghdr* control = CMSG_FIRSTHDR(&message);
    control->cmsg_level = SOL_SOCKET;
    control->cmsg_type = SCM_RIGHTS;
    control->cmsg_len = CMSG_LEN(count * sizeof(int));
    int* fds = reinterpret_cast<int*>(CMSG_DATA(control));
    for (int i = 0; i < count; i++) fds[i] = payloadFd;
    bool sent = sendmsg(endpoints[0], &message, MSG_NOSIGNAL) == sizeof(header);
    close(endpoints[0]);
    close(payloadFd);
    bool refused = false;
    if (sent) {
        jobject result = Java_adapter_activity_D2UnixSocket_receive(env, nullptr, endpoints[1], false, 0);
        refused = result == nullptr && env->ExceptionCheck();
        if (env->ExceptionCheck()) env->ExceptionClear();
    }
    close(endpoints[1]);
    return refused;
}

} // namespace
#endif

extern "C" JNIEXPORT jint JNICALL
Java_adapter_activity_HostNative_malformedFrameFdDelta(JNIEnv* env, jclass)
{
#if defined(__linux__)
    // Load exception/frame classes before measuring descriptors held by the JVM.
    env->FindClass("adapter/activity/D2Frame");
    env->FindClass("java/io/IOException");
    const int before = CountFds();
    if (before < 0 || !RejectFrame(env, 1, 0) || !RejectFrame(env, 1, 1)
            || !RejectFrame(env, 33, 2)) return -1;
    return CountFds() - before;
#else
    (void) env;
    return 0;
#endif
}
