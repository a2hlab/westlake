/* oh-shim common: DFX_SetCrashObj / DFX_ResetCrashObj for a Bionic process.
 *
 * This is the REAL arm32 semantics ported from faultloggerd
 * interfaces/innerkits/signal_handler/dfx_signal_handler.c:489-517: the
 * crash-object slot is only implemented `#if defined __LP64__`; on 32-bit the
 * upstream functions return 0 / do nothing unconditionally. Additionally
 * g_crashObjInit is only set by the faultloggerd signal-handler install path,
 * which does not run in this process (faultloggerd client port is a
 * registered debt, impl plan §1.5 conclusion 3). Behavior is therefore
 * byte-equal to the device's own 32-bit libdfx_signalhandler. */
#include <stdint.h>

uintptr_t DFX_SetCrashObj(uint8_t type, uintptr_t addr)
{
    (void)type;
    (void)addr;
    return 0;
}

void DFX_ResetCrashObj(uintptr_t crashObj)
{
    (void)crashObj;
}
