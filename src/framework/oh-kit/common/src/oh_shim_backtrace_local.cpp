/* oh-shim common: real in-process backtrace for OHOS::HiviewDFX::GetBacktrace.
 *
 * OH's implementation lives in faultloggerd backtrace_local (its own unwinder
 * stack). In the Bionic app process we provide the same contract — fill `out`
 * with a symbolized backtrace of the calling thread, return true on success —
 * using the ARM EHABI unwinder already linked into every shim
 * (_Unwind_Backtrace) plus dladdr() symbolization. This produces real frames
 * in the log on ipc diagnostic paths (binder_invoker.cpp:505,1112,1260).
 *
 * Differences vs faultloggerd (documented, not hidden): the `fast`
 * (fp-unwind) hint selects the same EHABI path here — there is only one
 * unwinder in this process; frame format mirrors the OH "#NN pc <pc> <elf>
 * (<sym>+<off>)" shape. */
#include <cstdint>
#include <cstdio>
#include <dlfcn.h>
#include <string>
#include <unwind.h>

namespace {

struct UnwindState {
    uintptr_t *pcs;
    size_t count;
    size_t max;
    size_t skip;
};

_Unwind_Reason_Code UnwindCallback(struct _Unwind_Context *ctx, void *arg)
{
    UnwindState *state = static_cast<UnwindState *>(arg);
    uintptr_t pc = _Unwind_GetIP(ctx);
    if (pc == 0) {
        return _URC_NO_REASON;
    }
    if (state->skip > 0) {
        state->skip--;
        return _URC_NO_REASON;
    }
    if (state->count >= state->max) {
        return _URC_END_OF_STACK;
    }
    state->pcs[state->count++] = pc;
    return _URC_NO_REASON;
}

} // namespace

namespace OHOS {
namespace HiviewDFX {

bool GetBacktrace(std::string &out, bool fast, size_t maxFrameNums)
{
    (void)fast; /* single EHABI unwinder in this process */
    enum { kMaxFrames = 64 };
    uintptr_t pcs[kMaxFrames];
    size_t max = (maxFrameNums != 0 && maxFrameNums < (size_t)kMaxFrames)
                     ? maxFrameNums : (size_t)kMaxFrames;
    UnwindState state = { pcs, 0, max, 1 /* skip GetBacktrace itself */ };
    _Unwind_Backtrace(UnwindCallback, &state);
    if (state.count == 0) {
        return false;
    }

    out.clear();
    char line[512];
    for (size_t i = 0; i < state.count; i++) {
        /* adjust to call site: pc points after the call instruction */
        uintptr_t pc = pcs[i] > 2 ? pcs[i] - 2 : pcs[i];
        Dl_info info;
        if (dladdr(reinterpret_cast<void *>(pc), &info) != 0 && info.dli_fname != nullptr) {
            uintptr_t rel = pc - reinterpret_cast<uintptr_t>(info.dli_fbase);
            if (info.dli_sname != nullptr) {
                uintptr_t off = pc - reinterpret_cast<uintptr_t>(info.dli_saddr);
                snprintf(line, sizeof(line), "#%02zu pc %08x %s (%s+%u)\n",
                         i, (unsigned)rel, info.dli_fname, info.dli_sname, (unsigned)off);
            } else {
                snprintf(line, sizeof(line), "#%02zu pc %08x %s\n",
                         i, (unsigned)rel, info.dli_fname);
            }
        } else {
            snprintf(line, sizeof(line), "#%02zu pc %08x <unknown>\n", i, (unsigned)pc);
        }
        out += line;
    }
    return true;
}

} // namespace HiviewDFX
} // namespace OHOS
