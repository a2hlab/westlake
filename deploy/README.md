# Westlake v2 Deployment Manifests

This directory contains the declarative deployment manifests and device-side atomic installation helpers used to deploy Westlake v2 build outputs (`out/`) onto a patched OpenHarmony 7.0 device via `hdc`.

## Files

- `deploy_manifest.tsv` — Master TAB-separated manifest mapping every artifact under `out/` to its on-device destination path, permissions (`mode`), SELinux label, deployment group (`zygote`, `oh_kit`, `aosp_lib`, `aosp_fwk`, `boot_image`, `adapter`, `gpu`, `oh_service`, `config`), and flags (`boot_critical`, etc.).
- `manifest_class/oneplus6.tsv` — Board-class overlay format for overriding per-board entries (such as `build.prop`, GPU shim island, and OH service libs) on OnePlus 6 / 6T (`fajita`) targets.
- `row_push.sh` — Atomic on-device file replacement library (verifies staging file kind & MD5, writes `<dst>.new`, applies `chmod`/`chcon`/`restorecon`, keeps `.bak` for `boot_critical` entries, renames atomically, and reads back MD5 + mode + SELinux label).
- `cacerts_link.sh` — Sets up `/system/android/etc/security/cacerts` symlink/directory structure on device.
- `rs_artifact_manifest.tsv` & `verify_rs_bundle.py` — Optional RenderService/graphics bundle verification helpers.

## Deployment Flow

1. Build all components listed in [`build/README.md`](../build/README.md) into `out/`.
2. Verify symbol closure with `bash build/verify_symbol_closure.sh`.
3. Remount the target OH 7.0 device (`hdc target mount`) and push rows from `deploy/deploy_manifest.tsv` using `row_push.sh` (or your board deployment runner such as `westlake-harness`).
4. Reboot or restart `zygote` so the updated ART boot image, `oh-kit`, `app-bridge`, and SELinux policies take effect.
