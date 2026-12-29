#!/bin/bash
# ============================================================================
# apply_aosp_fwk_patches.sh — AOSP framework L5 反射注入 patch
# ============================================================================
# sourceable 函数库,由 restore_after_sync.sh `source` 后调用。
# 4 个 .java patch 把 OH-adapter 反射加载注入到 framework 各 Singleton.create() 工厂
# (ActivityManager / ActivityTaskManager / ActivityThread / WindowManagerGlobal)。
#
# 依赖调用方作用域:ADAPTER_ROOT, AOSP_ROOT, DRY_RUN, run(), log_info/log_ok/log_warn
#
# 两层幂等(与 apply_hwui_patches 一致):Layer1 sig-marker 快速短路 +
# Layer2 逐 patch reverse-check-first。libandroidfw/jni-compat(.bak 模型的 native 交叉编译修补)
# 不在此组件,留给 apply_aosp_native_patches.sh。
# ============================================================================

apply_aosp_fwk_patches() {
    log_info "Apply AOSP fwk patches (10 .patch via patch -p1: 4 L5 reflection + ViewRootImpl surfaceInsets->shadow conversion + WindowManager ohSurfaceInsets field + ZygoteServer OH-protocol connection factory + ZygoteConnection overridable caller check + WebViewFactory in-process update service + status_bar_height; whole-file copies: OhZygoteConnection, AdapterFontManager)"
    local FWK_PATCHES=(
        "frameworks/base/core/java/android/app/ActivityManager.java.patch"
        "frameworks/base/core/java/android/app/ActivityTaskManager.java.patch"
        "frameworks/base/core/java/android/app/ActivityThread.java.patch"
        "frameworks/base/core/java/android/app/ActivityThread.gms-d2.java.patch"

        "frameworks/base/core/java/android/app/ContextImpl.java.patch"
        "frameworks/base/core/java/android/app/ContextImpl.gms-d2-preferences.java.patch"
        "frameworks/base/core/java/android/app/SharedPreferencesImpl.java.patch"
        "frameworks/base/core/java/android/content/AttributionSource.java.patch"
        "frameworks/base/core/java/android/content/pm/PackageManager.java.patch"
        "frameworks/base/core/java/android/os/Binder.java.patch"
        "frameworks/base/core/java/android/os/UserManager.java.patch"
        "frameworks/base/core/java/android/permission/PermissionManager.java.patch"
        "frameworks/base/core/java/android/view/WindowManagerGlobal.java.patch"
        # 2026-08-18: LayoutParams.ohSurfaceInsets side field — original
        # surfaceInsets captured by ViewRootImpl before conversion to the OH window
        # shadow (must apply together with the ViewRootImpl patch below).
        "frameworks/base/core/java/android/view/WindowManager.java.patch"
        # ViewRootImpl: the AOSP 14 BBQ null-guard hunk was dropped on 2026-11-02 --
        # AOSP 17 applies pending transactions through HardwareRenderer.SyncInterface
        # and no longer touches mBlastBufferQueue there (R-009).
        "frameworks/base/core/java/android/view/ViewRootImpl.java.patch"
        # View.java.patch (OH_TouchProbe diagnostics) RETIRED 2026-11-02 (R-009).
        "frameworks/base/core/java/com/android/internal/os/ZygoteServer.java.patch"
        # 2026-11-10: AOSP 17 added a SYSTEM_UID-only caller check to the
        # ZygoteConnection constructor; here the caller is OH's AMS (foundation,
        # uid 5523).  The patch makes the check an overridable isTrustedPeer()
        # (default = upstream rule) and OhZygoteConnection mirrors OH appspawn's
        # allow-list.  ZygoteServer.java.patch above also closes a refused
        # connection instead of letting the exception kill the zygote.
        "frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java.patch"
        # 2026-08-17: in-process webviewupdate semantics — getUpdateServiceUnchecked()
        # returns adapter.webview.WebViewUpdateServiceAdapter (webview_adapter_design_v3.html ch5.2)
        "frameworks/base/core/java/android/webkit/WebViewFactory.java.patch"
        # 2026-11-18 (WV-2): isMultiProcessEnabled() asks the adapter on OH: in-process by
        # default, only persist.oh_adapter.webview.multiprocess=true selects multi-process;
        # an unreachable adapter on OH answers false (webview_adapter_design_v3.html ch4 WV-2)
        "frameworks/base/core/java/android/webkit/WebViewDelegate.java.patch"
        # 2026-08-17: status_bar_height 24dp->48dp so status_bar_height_default /
        # _portrait resolve to 72px @240dpi, matching the real OH status bar (72px, the
        # same value GetAvoidAreaByType feeds into WindowInsets).  Apps that read the
        # status_bar_height resource instead of WindowInsets (e.g. Toutiao) then pad the
        # correct physical bar height (was 36px, half the real bar).  See
        # doc/design/core-service/sceneboard_window_bridge_design_v3.html section 5.8.
        "frameworks/base/core/res/res/values/dimens.xml.patch"
    )

    # Whole new files, not patches, in "<src under adapter>|<dst under AOSP>" form.
    # OhZygoteConnection speaks OH's appspawn binary TLV protocol in place of AOSP's text
    # protocol (doc/design/infra/zygote_x_design_v3.html section 4).  It is code we own,
    # so it lives under src/framework/ with the rest of the zygote-x module -- src/aosp_patches/
    # holds only modifications OF AOSP files.  It needs no Android.bp change:
    # frameworks/base/core/java/Android.bp:12-19 declares filegroup
    # "framework-core-sources" with a bare "**/*.java" and no exclude_srcs, so anything
    # dropped under core/java is compiled into framework-minus-apex automatically.
    # Copies are compared by content (cmp) rather than reverse-checked, the same way
    # apply_zygote_x_patches.sh handles its two files.
    # AdapterFontManager plays FontManagerService's producer half: it builds the
    # system font map once in the zygote, before the first fork, so every child
    # inherits both the Java map and the native minikin collections.  Without it
    # mSerializedSystemFontMap stayed null, every process fell through to
    # Typeface.loadPreinstalledSystemFontMap(), and minikin::SystemFonts was never
    # populated -- SystemFonts.getAvailableFonts() returned 0 in every app.
    local FWK_COPIES=(
        "src/framework/zygote-x/java/OhZygoteConnection.java|frameworks/base/core/java/com/android/internal/os/OhZygoteConnection.java"
        "src/framework/zygote-x/java/AdapterFontManager.java|frameworks/base/core/java/com/android/internal/os/AdapterFontManager.java"
    )

    # ---- Layer 1: 组件级快速短路 ----
    local marker_dir="$AOSP_ROOT/.adapter_applied"
    local marker="$marker_dir/aosp_fwk" sig rel
    sig=$( { for rel in "${FWK_PATCHES[@]}"; do cat "$ADAPTER_ROOT/src/aosp_patches/$rel" 2>/dev/null; done
             for rel in "${FWK_COPIES[@]}"; do cat "$ADAPTER_ROOT/${rel%%|*}" 2>/dev/null; done
           } | md5sum | awk '{print $1}')
    local targets_manifest="$ADAPTER_ROOT/build/inner/aosp_fwk/aosp-fwk-0cb1f4d2.sha256"
    local activity_thread="frameworks/base/core/java/android/app/ActivityThread.java"
    local patch_targets manifest_content manifest_identity
    local -r manifest_count=20
    if [ "$sig" != "0cb1f4d23e6f84583fca1f8a3b2af081" ]; then
        log_warn "fwk-java FAIL: patch inputs do not match the pinned target manifest"
        return 1
    fi
    patch_targets=$(
        {
            for rel in "${FWK_PATCHES[@]}"; do
                awk '$1 == "---" && $2 ~ /^a\// {print substr($2, 3)}' "$ADAPTER_ROOT/src/aosp_patches/$rel"
            done
            for rel in "${FWK_COPIES[@]}"; do
                printf '%s\n' "${rel#*|}"
            done
        } | LC_ALL=C sort -u
    ) || return 1
    # Parse and verify the same nonempty snapshot. The identity check reports
    # a changed or truncated input without reopening it for content.
    manifest_identity=$(stat -Lc '%d:%i:%s:%y:%z' -- "$targets_manifest") || return 1
    manifest_content=$(cat -- "$targets_manifest") || return 1
    _fwk_manifest_unchanged() {
        local current
        if ! current=$(stat -Lc '%d:%i:%s:%y:%z' -- "$targets_manifest") ||
           [ "$current" != "$manifest_identity" ]; then
            log_warn "fwk-java FAIL: target manifest changed during verification"
            return 1
        fi
    }
    local -a manifest_args=(--manifest "$targets_manifest" --expected-count "$manifest_count")
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        manifest_args+=(--expected-path "$rel")
    done <<< "$patch_targets"
    python3 "$ADAPTER_ROOT/build/inner/verify_fwk_manifest.py" "${manifest_args[@]}" --check-paths || return 1
    _fwk_manifest_unchanged || return 1

    _fwk_verify_targets() {
        local override="${1:-}" root="${2:-$AOSP_ROOT}"
        _fwk_manifest_unchanged || return 2
        if [ -n "$override" ]; then
            python3 "$ADAPTER_ROOT/build/inner/verify_fwk_manifest.py" \
                --manifest "$targets_manifest" --expected-count "$manifest_count" \
                --root "$root" --activity-thread "$override" "${manifest_args[@]:2}" || return 1
        else
            python3 "$ADAPTER_ROOT/build/inner/verify_fwk_manifest.py" \
                --manifest "$targets_manifest" --expected-count "$manifest_count" \
                --root "$root" "${manifest_args[@]:2}" || return 1
        fi
        _fwk_manifest_unchanged || return 2
    }

    local prior_marker=
    if [ -f "$marker" ]; then
        prior_marker=$(cat "$marker") || return 1
    fi
    if [ "$prior_marker" = "$sig" ]; then
        if _fwk_verify_targets; then
            log_ok "fwk-java: verified all framework patch targets"
            return 0
        else
            [ "$?" = 1 ] || return 1
        fi
        log_info "fwk-java: checking framework inputs for reset recovery"
    fi

    # Prepare every target before publishing any. A prior interrupted write
    # or an older marker (such as d64a94dbb58c01943b47e29f5d255feb with the
    # pre-M403 ActivityThread and pristine newly-patched files) can leave a
    # mixture of exact pristine, exact migratable, and exact final files.
    (
        local stage digest path pristine original patch_file rel install migration
        local -A preimages=() applied=() ready=()
        local pristine_present=0 prepared=0 published=0
        if [ "${DRY_RUN:-0}" = 1 ]; then
            stage=$(mktemp -d) || return 1
        else
            stage=$(mktemp -d "$AOSP_ROOT/frameworks/base/.adapter-fwk.XXXXXX") || return 1
        fi
        trap 'for install in "${ready[@]}"; do rm -f -- "$install"; done
              rm -rf -- "$stage"' EXIT

        while read -r digest path pristine || [ -n "$digest" ]; do
            prepared=$((prepared + 1))
            mkdir -p -- "$stage/$(dirname "$path")" || return 1
            if [ "$pristine" = "-" ] && [ ! -e "$AOSP_ROOT/$path" ] && [ ! -L "$AOSP_ROOT/$path" ]; then
                preimages["$path"]=missing
                continue
            fi
            [ -f "$AOSP_ROOT/$path" ] && [ ! -L "$AOSP_ROOT/$path" ] || return 1
            cp -p -- "$AOSP_ROOT/$path" "$stage/$path" || return 1
            original=$(sha256sum < "$stage/$path") || return 1
            original=${original%% *}
            preimages["$path"]="$original"
            case "$original" in
                "$digest") applied["$path"]=1 ;;
                "$pristine") pristine_present=1 ;;
                *)
                    case "$path:$original" in
                        "$activity_thread:38b1a1cf9b44fc33c2ec76127fc79f91c670eb3f11690603a13ec5fd49642efb")
                            [ "$prior_marker" = "d64a94dbb58c01943b47e29f5d255feb" ] || return 1
                            migration=ActivityThread-m403-gate-migration.patch ;;
                        frameworks/base/core/java/android/app/ContextImpl.java:fc097ebd825e5a9df7f956b225aa28839a98c6dd6ef76ae37feac9b43ad5a448)
                            migration=ContextImpl-d2-redacted-placeholder-migration.patch ;;
                        frameworks/base/core/java/android/app/ContextImpl.java:0bd60b9c070b35a3dd773cac17ddd49e7fe7864a01dc5181d6bc392b58a3a1ac)
                            migration=ContextImpl-d2-enablement-migration.patch ;;
                        frameworks/base/core/java/android/app/ContextImpl.java:bf6decf7370161fcca619edaba2732b96b06d22a8200b802b07fd6323ee46ff5)
                            migration=ContextImpl-d2-recovery-migration.patch ;;
                        frameworks/base/core/java/android/app/SharedPreferencesImpl.java:5785e4622daa22d369afca5c51a3b38143d13901868f28c1275dac58b3ccc144)
                            migration=SharedPreferencesImpl-d2-recovery-migration.patch ;;
                        frameworks/base/core/java/android/permission/PermissionManager.java:a4ba5ac28a6f7ffc63fa814bfc1ca08f23c57ea6da924cf3de3a0d5c53277c97)
                            migration=PermissionManager-d2-r3-poison.patch ;;
                        frameworks/base/core/java/android/permission/PermissionManager.java:43a0f77e4252f8370df181c2381688b4ec7eaf16c56e3513bb6159dd1b1a37bc)
                            migration=PermissionManager-d2-frame-migration.patch ;;
                        frameworks/base/core/java/android/permission/PermissionManager.java:ddeb20bc093c35f1d5f0d52c2a5ab4afab861f767a0ecb317bad861f56f4db78)
                            migration=PermissionManager-d2-frame-r1-migration.patch ;;
                        frameworks/base/core/java/android/content/AttributionSource.java:b355e2b57097cae6bbffb4761e7704c71a388ac20f0b78d01fc073a549f7dca2)
                            migration=AttributionSource-d2-r3-poison.patch ;;
                        frameworks/base/core/java/android/content/AttributionSource.java:f770976ffae57c6ac76eaf7a0dff58d8f5e1ccbac050eb1019c0adab8ac23e4b)
                            migration=AttributionSource-d2-frame-migration.patch ;;
                        frameworks/base/core/java/android/os/Binder.java:25ed821f3b4fea4e04bc4613980d5475d636a7dfb532b979b07d19af459e1a17)
                            migration=Binder-d2-delegated-call.patch ;;
                        frameworks/base/core/java/android/app/ContextImpl.java:d9c66489b4227f002294461af885a0d18f6d0f0f15fc504e379a0cb92ad810be)
                            migration=ContextImpl-d2-redacted-prefs-migration.patch ;;
                        frameworks/base/core/java/android/app/ContextImpl.java:9ca2a9bda2c4680436436014e934f039e21149e5ddf8e0cdd058c6b49f5b5aab)
                            migration=ContextImpl-d2-redacted-filesdir-migration.patch ;;
                        *) log_warn "fwk-java FAIL: unknown framework preimage: $path"; return 1 ;;
                    esac
                    patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                        < "$ADAPTER_ROOT/build/inner/aosp_fwk/$migration" || return 1
                    case "$migration" in
                        ContextImpl-d2-recovery-migration.patch)
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-enablement-migration.patch" || return 1
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-placeholder-migration.patch" || return 1
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-prefs-migration.patch" || return 1
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-filesdir-migration.patch" || return 1 ;;
                        ContextImpl-d2-enablement-migration.patch)
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-placeholder-migration.patch" || return 1
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-prefs-migration.patch" || return 1
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-filesdir-migration.patch" || return 1 ;;
                        ContextImpl-d2-redacted-placeholder-migration.patch)
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-prefs-migration.patch" || return 1
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-filesdir-migration.patch" || return 1 ;;
                        ContextImpl-d2-redacted-prefs-migration.patch)
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/ContextImpl-d2-redacted-filesdir-migration.patch" || return 1 ;;
                        PermissionManager-d2-frame-migration.patch|PermissionManager-d2-frame-r1-migration.patch)
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/PermissionManager-d2-r3-poison.patch" || return 1 ;;
                        AttributionSource-d2-frame-migration.patch)
                            patch --batch --forward -F0 --no-backup-if-mismatch "$stage/$path" \
                                < "$ADAPTER_ROOT/build/inner/aosp_fwk/AttributionSource-d2-r3-poison.patch" || return 1 ;;
                    esac
                    applied["$path"]=migrated
                    pristine_present=1
                    ;;
            esac
        done <<< "$manifest_content" || :
        if [ "$prepared" -ne "$manifest_count" ]; then
            log_warn "fwk-java FAIL: incomplete target preparation ($prepared/$manifest_count)"
            return 1
        fi

        if [ "$prior_marker" = "$sig" ] && [ "$pristine_present" = 0 ]; then
            return 1
        fi

        for rel in "${FWK_PATCHES[@]}"; do
            patch_file="$ADAPTER_ROOT/src/aosp_patches/$rel"
            path=$(awk '$1 == "---" && $2 ~ /^a\// { print substr($2, 3) }' "$patch_file") || return 1
            [ -n "$path" ] && [[ "$path" != *$'\n'* ]] || return 1
            if [ "${applied[$path]:-0}" = 0 ]; then
                patch --batch --forward --no-backup-if-mismatch -p1 -d "$stage" < "$patch_file" || return 1
            fi
        done
        for rel in "${FWK_COPIES[@]}"; do
            path=${rel#*|}
            if [ "${applied[$path]:-0}" = 0 ]; then
                cp -p -- "$ADAPTER_ROOT/${rel%%|*}" "$stage/$path" || return 1
            fi
        done
        _fwk_verify_targets "" "$stage" || return 1
        if [ "${DRY_RUN:-0}" = 1 ]; then
            return 0
        fi

        while read -r digest path pristine || [ -n "$digest" ]; do
            published=$((published + 1))
            _fwk_manifest_unchanged || return 1
            if [ "${applied[$path]:-0}" = 1 ]; then
                continue
            fi
            if [ "${preimages[$path]}" = missing ]; then
                [ ! -e "$AOSP_ROOT/$path" ] && [ ! -L "$AOSP_ROOT/$path" ] || return 1
            else
                [ -f "$AOSP_ROOT/$path" ] && [ ! -L "$AOSP_ROOT/$path" ] || return 1
                original=$(sha256sum < "$AOSP_ROOT/$path") || return 1
                [ "${original%% *}" = "${preimages[$path]}" ] || return 1
            fi
            install=$(mktemp "$AOSP_ROOT/$path.m403.XXXXXX") || return 1
            ready["$path"]=$install
            cp -p -- "$stage/$path" "$install" || return 1
        done <<< "$manifest_content" || :
        _fwk_manifest_unchanged || return 1
        while read -r digest path pristine || [ -n "$digest" ]; do
            install=${ready[$path]:-}
            if [ -n "$install" ]; then
                if [ "${preimages[$path]}" = missing ]; then
                    [ ! -e "$AOSP_ROOT/$path" ] && [ ! -L "$AOSP_ROOT/$path" ] || return 1
                else
                    [ -f "$AOSP_ROOT/$path" ] && [ ! -L "$AOSP_ROOT/$path" ] || return 1
                    original=$(sha256sum < "$AOSP_ROOT/$path") || return 1
                    [ "${original%% *}" = "${preimages[$path]}" ] || return 1
                fi
                mv -fT -- "$install" "$AOSP_ROOT/$path" || return 1
            fi
        done <<< "$manifest_content" || :
        if [ "$published" -ne "$manifest_count" ]; then
            log_warn "fwk-java FAIL: incomplete target publication ($published/$manifest_count)"
            return 1
        fi
        _fwk_verify_targets || return 1
        run "mkdir -p '$marker_dir' && echo '$sig' > '$marker'" || return 1
        log_ok "fwk-java: verified all published framework patch targets"
    )
}
