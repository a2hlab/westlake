/* oh-shim common: implementations of OH-musl libc extensions for a Bionic
 * process.
 * App processes run without pid-namespace virtualization, where the OH musl
 * implementations reduce to getpid()/getppid(). */
#include <unistd.h>

#include "oh_shim_bionic_compat.h"

pid_t getprocpid(void)
{
    return getpid();
}

pid_t getprocppid(void)
{
    return getppid();
}

pid_t getproctid(void)
{
    return gettid();
}
