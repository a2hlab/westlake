#!/bin/bash
# Source this file to call the shared host generation helper.
_publish_script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# Launch a publishing process in its own shell when the caller needs to continue.
publish_group() { exec python3 -B "$_publish_script_dir/publish_cli.py" publish "$@"; }
read_group()    { python3 -B "$_publish_script_dir/publish_cli.py" snapshot "$@"; }
verify_group()  { python3 -B "$_publish_script_dir/publish_cli.py" verify "$@"; }
init_publish_lock() { python3 -B "$_publish_script_dir/publish_cli.py" init "$@"; }
