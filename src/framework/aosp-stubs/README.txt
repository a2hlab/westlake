aosp-stubs/ — 我方为「上游有、但本地 repo 没有 checkout」的 AOSP 项目所写的替身实现
============================================================================

这些目录里的代码不是从上游拷贝的，是本项目自己写的最小实现，用来满足链接期
依赖。它们放在 src/framework/ 而不是 src/aosp_patches/，因为 src/aosp_patches/ 只承载
「对 pristine 上游树里已存在文件的修改」。

  libkver/          libvintf 的 whole_static_libs 需要 libkver，而 AOSP manifest
                    里没有任何 *kver* 路径（grep 实证），因此整个库由我方提供。
  rustc-demangle/   external/rust/crates/rustc-demangle-capi 在 manifest 中存在，
                    但归属 pdk 组、从未 sync（.repo/projects 下无该项目）。
                    libunwindstack 需要 librustc_demangle_static，故提供 no-op 桩：
                    rustc_demangle() 返回 NULL / status=-2。

性质提醒：这两处与「我们原创的适配代码」不同——上游是有真实现的，我们只是
在本地缺席的前提下自造替身。若日后把对应项目 sync 下来，应优先改用上游实现，
并删除这里的替身。
