#!/bin/bash
# ============================================================================
# apply_zygote_x_patches.sh — zygote-x 的 AOSP 源改造(方向二)
# ============================================================================
# sourceable 函数库,由 restore_after_sync.sh 与 build_zygote_x.sh `source` 后调用。
#
# 内容(设计:doc/design/infra/zygote_x_design_v3.html 启动补丁集 / 第 8 章):
#   COPY  cmds/app_process/oh_zygote_bootstrap.{h,cpp}  — 启动补丁集本体(新增文件)
#   COPY  cmds/app_process/oh_native_service_manager.{h,cpp}
#         — native ServiceManager 路由器(新增文件)。不装它,进程内第一个调
#           defaultServiceManager() 的 C++ 调用方会永久卡在
#           WaitForProperty("servicemanager.ready") 上。见
#           doc/design/core-service/service_manager_adapter_design_v3.html
#   PATCH cmds/app_process/app_main.cpp.patch           — 一个 include + 一次调用
#   PATCH cmds/app_process/Android.bp.patch             — 加源文件 + PT_INTERP ldflags
#
# 为什么启动逻辑是"新增文件 + 极小 patch"而不是把逻辑直接 patch 进 app_main.cpp:
# 对 AOSP 原文件的 diff 越小,越不容易在源码漂移后 apply 失败;OH 特有逻辑集中在
# 我方文件里也便于审计。子进程特化(oh_os_Zygote.cpp)按同一原则组织。
#
# 依赖调用方作用域:ADAPTER_ROOT, AOSP_ROOT, DRY_RUN, run(), log_info/log_ok/log_warn/log_error
#
# 两层幂等(与 apply_aosp_fwk_patches 同构):
#   Layer1 sig-marker 快速短路 + Layer2 逐 patch reverse-check-first。
#   COPY 类文件用内容比对决定是否重拷(cmp),不参与 reverse-check。
# ============================================================================

apply_zygote_x_patches() {
    log_info "zygote-x: stage native sources and apply app_process / core JNI patches"

    # Sources we wrote live under src/framework/; only the .patch files that modify
    # AOSP's own app_main.cpp / Android.bp stay in src/aosp_patches/.
    local SRC_ROOT="$ADAPTER_ROOT/src/framework/zygote-x/src"
    local DST_ROOT="$AOSP_ROOT/frameworks/base/cmds/app_process"

    if [ ! -d "$DST_ROOT" ]; then
        log_error "zygote-x: $DST_ROOT not present — AOSP tree incomplete, cannot continue"
        return 1
    fi

    local ZX_COPIES=(
        "oh_zygote_bootstrap.h"
        "oh_zygote_bootstrap.cpp"
        "oh_native_service_manager.h"
        "oh_native_service_manager.cpp"
        # B′: the environment tables shared by the bootstrap and the launcher, and the
        # launcher itself (its own module oh_zygote_launcher in the Android.bp patch).
        "oh_zygote_env.h"
        "oh_zygote_launcher_env.h"
        "oh_zygote_launcher_env.cpp"
        "oh_zygote_launcher.cpp"
    )
    # The child specialization lives in core/jni (it is compiled into
    # libandroid_runtime, not app_process), so it gets its own src/dst pair.
    # "<file>|<dst subdir under core/jni>": the shim .so is staged into the tree
    # because Soong can only link what it can see as a module source, and the
    # cc_prebuilt_library_shared added by the Android.bp patch points at it.
    local G3_SRC_ROOT="$ADAPTER_ROOT/src/framework/zygote-x/native"
    local G3_DST_ROOT="$AOSP_ROOT/frameworks/base/core/jni"
    local G3_COPIES=(
        "oh_os_Zygote.h|."
        "oh_os_Zygote.cpp|."
        "oh_zygote_seccomp.cpp|."
    )
    local G3_SHIM_SO="$ADAPTER_ROOT/out/oh-kit/liboh_kit_appsec.so"
    # Stage the actual OH layouts used by the appsec hooks and the read-only
    # parameter reader. Both header groups come from the pinned oh-kit tree.
    local G3_HDR_SRC="$ADAPTER_ROOT/src/framework/oh-kit"
    local appsec="appsec/pristine/base/security"
    local params="begetutil/pristine/base/startup/init/services/param/include"
    local G3_HEADERS=(
        "$appsec/selinux_adapter/interfaces/policycoreutils/include/hap_restorecon.h"
        "$appsec/selinux_adapter/interfaces/policycoreutils/include/sehap_contexts_trie.h"
        "$appsec/access_token/interfaces/innerkits/token_setproc/include/token_setproc.h"
        "$appsec/access_token/interfaces/innerkits/token_setproc/include/setproc_common.h"
        "$params/param_common.h"
        "$params/param_atomic.h"
    )

    local ZX_PATCHES=(
        "frameworks/base/cmds/app_process/app_main.cpp.patch"
        "frameworks/base/cmds/app_process/Android.bp.patch"
        # Child specialization: oh_os_Zygote.cpp into the libandroid_runtime source set +
        # liboh_kit_appsec prebuilt module.  (The hooks in
        # com_android_internal_os_Zygote.cpp ride A2C_PATCHES in
        # apply_aosp_native_patches.sh, which owns that file.)
        "frameworks/base/core/jni/Android.bp.patch"
        "frameworks/base/core/jni/Android.bp.seccomp.patch"
    )

    # AOSP may be an unversioned repo-client root inside another worktree.
    # Keep git apply from discovering that ancestor and silently skipping paths.
    local -x GIT_CEILING_DIRECTORIES
    GIT_CEILING_DIRECTORIES=$(cd "$AOSP_ROOT/.." && pwd -P) || return 1

    # ---- Layer 1: 组件级快速短路 ----
    local marker_dir="$AOSP_ROOT/.adapter_applied"
    local marker="$marker_dir/zygote_x" sig f rel
    sig=$( { for f in "${ZX_COPIES[@]}"; do cat "$SRC_ROOT/$f" 2>/dev/null; done
             for rel in "${G3_COPIES[@]}"; do cat "$G3_SRC_ROOT/${rel%%|*}"; done
             for rel in "${G3_HEADERS[@]}"; do cat "$G3_HDR_SRC/$rel"; done
             for rel in "${ZX_PATCHES[@]}"; do cat "$ADAPTER_ROOT/src/aosp_patches/$rel" 2>/dev/null; done
           } | md5sum | awk '{print $1}')
    if [ -f "$marker" ] && [ "$(cat "$marker" 2>/dev/null)" = "$sig" ]; then
        # A marker from an older run may cover a partially patched tree.
        local all_applied=1
        for rel in "${ZX_PATCHES[@]}"; do
            if ! git -C "$AOSP_ROOT" apply -R --check "$ADAPTER_ROOT/src/aosp_patches/$rel" >/dev/null 2>&1; then
                all_applied=0
                break
            fi
        done
        if [ "$all_applied" = "1" ]; then
            log_ok "zygote-x: patches already applied (sig $sig + reverse checks) — skip"
            return 0
        fi
        log_warn "zygote-x: marker matched but patches differ — re-checking per item"
    fi

    # ---- COPY: 新增文件(内容不同才写,保持幂等且不刷新 mtime 触发无谓重编) ----
    local Z1_COPIED=0
    for f in "${ZX_COPIES[@]}"; do
        if [ ! -f "$SRC_ROOT/$f" ]; then
            log_error "zygote-x: source missing — $SRC_ROOT/$f"
            return 1
        fi
        if [ -f "$DST_ROOT/$f" ] && cmp -s "$SRC_ROOT/$f" "$DST_ROOT/$f"; then
            continue
        fi
        run "cp '$SRC_ROOT/$f' '$DST_ROOT/$f'"
        log_ok "zygote-x COPY: $f"
        Z1_COPIED=$((Z1_COPIED+1))
    done

    # ---- COPY (child specialization): core/jni sources + the shim .so Soong links against ----
    local pair src dst
    for pair in "${G3_COPIES[@]}"; do
        src="$G3_SRC_ROOT/${pair%%|*}"
        dst="$G3_DST_ROOT/${pair##*|}/${pair%%|*}"
        if [ ! -f "$src" ]; then
            log_error "zygote-x child-spec: source missing — $src"
            return 1
        fi
        if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
            continue
        fi
        run "cp '$src' '$dst'"
        log_ok "zygote-x child-spec COPY: ${pair%%|*}"
        Z1_COPIED=$((Z1_COPIED+1))
    done
    run "mkdir -p '$G3_DST_ROOT/oh_include'"
    local hdr
    for hdr in "${G3_HEADERS[@]}"; do
        src="$G3_HDR_SRC/$hdr"
        dst="$G3_DST_ROOT/oh_include/$(basename "$hdr")"
        if [ ! -f "$src" ]; then
            log_error "zygote-x child-spec: header missing — $src"
            return 1
        fi
        if [ -f "$dst" ] && cmp -s "$src" "$dst"; then
            continue
        fi
        run "cp '$src' '$dst'"
        log_ok "zygote-x child-spec COPY: $(basename "$hdr")"
        Z1_COPIED=$((Z1_COPIED+1))
    done

    if [ ! -f "$G3_SHIM_SO" ]; then
        log_error "zygote-x child-spec: $G3_SHIM_SO missing — run build/build_oh_kit.sh --target=appsec first"
        return 1
    fi
    run "mkdir -p '$G3_DST_ROOT/oh_prebuilts'"
    if ! cmp -s "$G3_SHIM_SO" "$G3_DST_ROOT/oh_prebuilts/liboh_kit_appsec.so"; then
        run "cp '$G3_SHIM_SO' '$G3_DST_ROOT/oh_prebuilts/liboh_kit_appsec.so'"
        log_ok "zygote-x child-spec COPY: liboh_kit_appsec.so (link-time copy)"
        Z1_COPIED=$((Z1_COPIED+1))
    fi

    # ---- Layer 2: 逐 patch(reverse-check 在前) ----
    local Z1_APPLIED=0 Z1_SKIPPED=0 Z1_FAILED=0 patch_file
    for rel in "${ZX_PATCHES[@]}"; do
        patch_file="$ADAPTER_ROOT/src/aosp_patches/$rel"
        if [ ! -f "$patch_file" ]; then
            log_error "zygote-x: patch missing — $rel"
            Z1_FAILED=$((Z1_FAILED+1))
            continue
        fi
        if git -C "$AOSP_ROOT" apply -R --check "$patch_file" >/dev/null 2>&1; then
            Z1_SKIPPED=$((Z1_SKIPPED+1))                       # already applied
        elif git -C "$AOSP_ROOT" apply --check "$patch_file" >/dev/null 2>&1; then
            if ! run 'git -C "$AOSP_ROOT" apply "$patch_file"'; then
                log_error "zygote-x: git apply failed: $rel"
                return 1
            fi
            log_ok "zygote-x APPLY: $(basename "$rel")"
            Z1_APPLIED=$((Z1_APPLIED+1))
        else
            # A tree patched by an earlier version of this patch: its previous versions are kept next to it as
            # <patch>.prev-<commit> (newest first by name is not assumed; each is tried).  One that reverses cleanly
            # is taken out, then the current one goes in; if that fails the previous one is put back and this
            # patch counts as failed (the tree is left as it was).
            local prev upgraded=0
            for prev in "$patch_file".prev-*; do
                [ -f "$prev" ] || continue
                git -C "$AOSP_ROOT" apply -R --check "$prev" >/dev/null 2>&1 || continue
                run 'git -C "$AOSP_ROOT" apply -R "$prev"' || { log_error "zygote-x: reverting $(basename "$prev") failed"; return 1; }
                if git -C "$AOSP_ROOT" apply --check "$patch_file" >/dev/null 2>&1 && run 'git -C "$AOSP_ROOT" apply "$patch_file"'; then
                    log_ok "zygote-x UPGRADE: $(basename "$rel") (from $(basename "$prev"))"
                    Z1_APPLIED=$((Z1_APPLIED+1)); upgraded=1
                else
                    run 'git -C "$AOSP_ROOT" apply "$prev"' || { log_error "zygote-x: could not restore $(basename "$prev") after a failed upgrade"; return 1; }
                    log_warn "zygote-x FAIL: $(basename "$rel") does not apply after reverting $(basename "$prev") (restored)"
                fi
                break
            done
            if [ "$upgraded" = 0 ]; then
                log_warn "zygote-x FAIL: $(basename "$rel") (neither forward nor reverse, nor over a previous version — source drift)"
                Z1_FAILED=$((Z1_FAILED+1))
            fi
        fi
    done

    log_ok "zygote-x done: $Z1_COPIED copied / $Z1_APPLIED applied / $Z1_SKIPPED skipped / $Z1_FAILED failed"

    if [ "$Z1_FAILED" = "0" ]; then
        run "mkdir -p '$marker_dir' && echo '$sig' > '$marker'"
    fi
    [ "$Z1_FAILED" = "0" ]
}
