#!/bin/bash
# aosp_soong_env.sh — the ONE definition of the environment every Soong
# invocation (lunch + m / soong_ui) on the shared ~/aosp tree must run with.
# Sourced, never executed; defines a single function and has no side effects.
#
# Why (2026-11-09, R-068):
#   * art/build/art.go switches the read barrier on the ENVIRONMENT variable
#     ART_USE_READ_BARRIER (default: on); BoardConfig.mk's ART_USE_READ_BARRIER /
#     ART_DEFAULT_GC_TYPE are make variables Soong does not read.  Device libart,
#     host/device dex2oat and the boot image are all built read-barrier off + CMS
#     (read-barrier off, CMS); an analysis with the default would not match them.
#   * Soong records the environment it analysed with
#     (out/soong/soong.environment.used.*) and re-analyses the WHOLE tree
#     (~6.6 GB graph) whenever a later run differs.  Before this helper only the
#     native scripts exported these values, so every Java-side or zygote-x build
#     flipped the environment and the next native build paid a full re-analysis.
#   * AOSP 17 tree is fully synced: the partial-sync switches stay unset (R-003).
#
# Usage:  source "<path>/aosp_soong_env.sh"; aosp_soong_env   (before `m`)

aosp_soong_env() {
    unset ART_USE_READ_BARRIER ART_DEFAULT_GC_TYPE \
          ALLOW_MISSING_DEPENDENCIES BUILD_BROKEN_DISABLE_BAZEL
    export ART_USE_READ_BARRIER=false
    export ART_DEFAULT_GC_TYPE=CMS
}
