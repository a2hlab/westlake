================================================================================
src/framework/gpu-mali/data -- Mali GPU integration symbol data floor (DAYU600)
================================================================================
Design : doc/design/compat/aosp_egl_compat_oh_gpu_design_v3.html (stage G0)
Device : DAYU600 (Unisoc ums512, Mali-G57), OpenHarmony 7.0.0.39, arm64
Date   : 2026-11-05
These files are BUILD INPUTS (libmc generator, EGL glue thunk generator, gates),
not logs.  The DAYU200 / 32-bit set they replace is kept outside the tree in
bkup/ab_20261105_g0/data_dayu200/ (and in aosp_egl_compat_oh_gpu_design_v3).

--------------------------------------------------------------------------------
1. Sources -- why these cannot be regenerated from the ECS source tree
--------------------------------------------------------------------------------
The DAYU600 driver ships in the OH tree only as an encrypted package
(device/soc/unisoc/p7885/hardware/gpu/lib64/gpu.tar.gz.gpg), and the ECS
product output (~/oh/out/wukong100) is NOT the build that produced the device
firmware: it has no packages/ dir, no libGLES_mali.z.so, and its
libsec_shared.z.so differs from the device copy (cbb4bd20 vs 7055701a).  The
OH clang prebuilt libc++.so / libclang_rt.ubsan_minimal.so differ from the
device copies as well.  The binaries below were therefore retrieved read-only
from the device (hdc file recv) and are identified by md5:

  DRIVER = /vendor/lib64/chipsetsdk/libGLES_mali.z.so
           16,734,912 B  md5 61d5c74c201d184aaa8dde0c6c8515f4  SONAME libGLES_mali.z.so
  OHCXX  = /system/lib64/chipset-sdk-sp/libc++.so
            1,276,488 B  md5 e38bbaea1776eceec925e66f038aaf16  SONAME libc++.so
  island members: see island_members.tsv (path / md5 / size of all 27)
  musl libc used to classify imports: /system/lib64/libc.so (-> ../lib/ld-musl-aarch64.so.1)
  boundary libs used for oh_platform_syms.txt: the device copies of
           libsurface.z.so, libhilog.so, libipc_single.z.so, libutils.z.so

Tool: AOSP prebuilt llvm-readelf
      ~/aosp/prebuilts/clang/host/linux-x86/llvm-binutils-stable/llvm-readelf

--------------------------------------------------------------------------------
2. Files and baseline counts
--------------------------------------------------------------------------------
mali_dynsym_und.txt    367  driver undefined dynamic symbols  (name TAB type TAB bind)
mali_dynsym_def.txt   1514  driver exports: egl* 104 / gl* 644 / vk* 9 / cl* 0
mali_needed.txt         14  driver: 13 DT_NEEDED + SONAME (last line)
ohcxx_dynsym_und.txt   173  OH libc++.so undefined symbols
ohcxx_needed.txt         2  OH libc++.so: 1 DT_NEEDED (libc.so) + SONAME
island_members.tsv      27  mali-namespace members (design v3 7.1), libmc excluded;
                            25 from the DT_NEEDED closure + 2 runtime-dlopen
                            members added 2026-11-10 (libmodem_halo.z.so dlopened
                            by the driver at soc_check, and its libmodem-utils.z.so)
oh_platform_syms.txt    26  island -> oh-kit boundary (symbol TAB requested library):
                            libsurface.z.so 13, libutils.z.so 10,
                            libipc_single.z.so 2, libhilog.so 1
libmc_required.txt     349  symbols libmc must export (gate input); 332 below +
                            17 imported by the two runtime-dlopen members (2026-11-10).
                            The original 332 = 329 island
                            imports satisfied by musl libc and not by the island
                            itself + 3 with no provider anywhere in the closure
                            (__at_fini, __register_frame_info,
                            __deregister_frame_info)
libmc_symbols.tsv           human classification table -- STILL THE DAYU200 TABLE
                            until stage G1 reclassifies it against the 332 above

A changed count means the device driver (or OH libc++) changed: re-run section 3
and re-review libmc_symbols.tsv and the glue before building anything.

Not in libmc_required: the 5 ion_* symbols used by libaosp_dmabufheap.z.so are
exported by libion.z.so, an island member (self-provided).

--------------------------------------------------------------------------------
3. Regeneration (ECS, read-only; binaries first fetched with hdc file recv)
--------------------------------------------------------------------------------
R=~/aosp/prebuilts/clang/host/linux-x86/llvm-binutils-stable/llvm-readelf
und(){ $R --dyn-syms -W "$1" | awk '$7=="UND" && $8!=""{sub(/@.*/,"",$8);print $8"\t"$4"\t"$5}' | LC_ALL=C sort -u; }
def(){ $R --dyn-syms -W "$1" | awk '$7!="UND" && $8!=""{sub(/@.*/,"",$8);print $8"\t"$4"\t"$5}' | LC_ALL=C sort -u; }
need(){ $R -d "$1" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p'; $R -d "$1" | sed -n 's/.*(SONAME).*\[\(.*\)\]/\1/p'; }
und libGLES_mali.z.so > mali_dynsym_und.txt ; def libGLES_mali.z.so > mali_dynsym_def.txt
need libGLES_mali.z.so > mali_needed.txt     ; und libc++.so > ohcxx_dynsym_und.txt
need libc++.so > ohcxx_needed.txt

Island membership: expand DT_NEEDED from libGLES_mali.z.so and
/vendor/lib64/hw/libmapper.z.so (HIDL mapper passthrough implementation),
stopping at the names oh-kit provides (libsurface.z.so, libhilog.so,
libipc_single.z.so, libutils.z.so) and at libc.so (-> libmc).
libmc_required = (union of island UND) intersect (musl libc exports)
                 minus (union of island exports), plus the island UND that
                 nothing provides (not island, not musl libc, not boundary libs).
All sorts in the C locale.
