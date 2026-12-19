// ============================================================================
// mc_data.c -- the 6 exported data objects.
// Design: doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html ch8 (arm64: the same six objects;
//         all are pointer- or word-sized, and arm64 Bionic exports every one of them)
//
// A function can be forwarded with a jump; a data object cannot.  The Mali
// blob and OH libc++ reference these six by name and read them directly, so
// libmc has to DEFINE storage for each and put the right value in it.  The
// value is whatever Bionic's object of the same name holds, copied once, at
// bind time, from the address the glue handed us in mc_slots[].
//
// Deliberately no system headers here.  Bionic's <stdio.h> and <unistd.h>
// declare stdin/stdout/stderr/environ with attributes and with `#define stdin
// stdin`-style macros; defining the same names in a translation unit that has
// seen those declarations is a fight with no upside.  Every object below is
// pointer-sized or word-sized, and ELF records only name, size and binding --
// not the C type -- so plain untyped storage is exactly as correct and is
// immune to a Bionic header uprev.
//
// Snapshot semantics: `environ` is copied, not aliased, because there is no
// way to make two DSOs share one storage cell without a copy relocation, and
// copy relocations only exist in executables.  Everything that MUTATES the
// environment (setenv/putenv) is forwarded to Bionic and mutates Bionic's
// pointer, so a caller enumerating libmc's `environ` after a setenv that grew
// the array would read the old array.  This is the only reachable divergence
// in this file and it is inherent to the shape of the problem, not a shortcut:
// the alternative would be to intercept the mutators, which libmc has no
// mandate to do (they are not in the required set).
// ============================================================================
#include "mc_slots.h"

#define MC_EXPORT __attribute__((visibility("default")))

// Backing storage.  Untyped by design (see the header comment); the C type on
// the caller's side is what gives these meaning.
MC_EXPORT void         *environ;             // char **
MC_EXPORT void         *__progname;          // const char *
MC_EXPORT void         *stdin;               // FILE *
MC_EXPORT void         *stdout;              // FILE *
MC_EXPORT void         *stderr;              // FILE *
MC_EXPORT unsigned long __stack_chk_guard;   // canary word

// ---------------------------------------------------------------------------
// mc_data_fill -- called by mc_bind() once every slot holds a real address.
//
// Each slot for a DATA row holds the ADDRESS OF Bionic's object, so the value
// is one dereference away.  Hidden: nothing outside libmc may call this, and
// hiding it keeps the call PC-relative with no GOT entry.
// ---------------------------------------------------------------------------
__attribute__((visibility("hidden")))
void mc_data_fill(void)
{
    environ    = *(void **)mc_slots[MC_SLOT_environ];
    __progname = *(void **)mc_slots[MC_SLOT___progname];
    stdin      = *(void **)mc_slots[MC_SLOT_stdin];
    stdout     = *(void **)mc_slots[MC_SLOT_stdout];
    stderr     = *(void **)mc_slots[MC_SLOT_stderr];

    // The canary is only ever compared against itself: the blob loads this
    // object on function entry and compares on exit, and a failed compare
    // lands in __stack_chk_fail, which libmc forwards to Bionic.  Taking
    // Bionic's value keeps every stack-protector frame in the process
    // consistent, whichever libc emitted it.
    __stack_chk_guard = *(unsigned long *)mc_slots[MC_SLOT___stack_chk_guard];
}
