#!/bin/bash
# Publish hand-written deploy files from build/deploy_config_sources.tsv.
# Run on the compile host after syncing src/. Initialize the stable lock once
# per checkout before publishing or reading. See inner/lib/README.md.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
mode=write
case "${1:-}" in
    '') ;;
    --check) mode=check ;;
    --dry-run) mode=dry ;;
    --init-lock) mode=init ;;
    --help|-h)
        echo "Usage: bash build/build_deploy_config.sh [--init-lock|--check|--dry-run]"
        exit 0
        ;;
    *) echo "ERROR: unknown argument: $1" >&2; exit 2 ;;
esac
if [ "$#" -gt 1 ]; then
    echo "ERROR: expected at most one mode" >&2
    exit 2
fi
exec python3 -B "$SCRIPT_DIR/inner/lib/deploy_config.py" build "${ADAPTER_ROOT:-$SCRIPT_DIR/..}" "$mode"
