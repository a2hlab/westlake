# Host artifact generations

The helpers use Python 3.9+ and BSD flock semantics on macOS and Linux. Source
`publish.sh` from Bash to use:

```bash
init_publish_lock "$group"
publish_group "$group" --producer my-producer -- ./relative/path "$source_file"
publish_group "$group" --producer my-producer --validator "$validator" -- relative/path "$source_file"
verify_group "$group"
read_group "$group" "$new_snapshot_directory"
```

Run each `publish_group` example in its own shell. The function replaces that
shell with the publisher so TERM and KILL target the process that can commit.
Call `(publish_group ...)` when the caller needs to continue after publication.
A mixed pull runs the other categories first and replaces the shell for the
config transaction.

Use `--complete` only to replace the calling producer's entire inventory.
Without it, the explicit paths are the scope. The validator receives each
staged input's absolute path before committing changes. For a no-op it checks
the input paths in place without staging. Validators are read-only and run
without holding a group lock. A validator failure aborts with rc 1.
`--check` reports stale inputs with rc 1 and `--dry-run` lists planned
changes. Both take a shared lock. Readers refuse missing or inconsistent
generations and pending journals with rc 3. Use the independent snapshot
returned by `read_group` if consumption continues after the shared lock
is released.

Initialize the empty, stable `.publish.lock` once per working directory.
For config in a checkout, run `bash build/build_deploy_config.sh --init-lock`
on the build host. Deployment and a real config pull initialize a missing
lock in the existing `out/config` directory. Each
process opens the same persistent inode. Keep it in place while any producer,
reader, or sync is active. The general read and publish helpers require an initialized lock, including
in check and dry-run. The first publisher on an empty mirror installs the initial manifest.

The publisher stages and validates inputs before taking the exclusive lock.
It returns rc 75 when a conflicting lock is held. Under the exclusive lock
it rechecks the current generation, publication scope, and staged digests.
It saves the old rows and file backups, installs the
journal, replaces files individually, validates the new rows, and renames the
new manifest into place as the commit point. A subsequent writer restores the
complete verified old generation if the official manifest still has the old
identity. Recovery verifies every required backup before altering any official
path. With the journal's new identity, it also verifies the new generation
before cleanup. Inconsistent evidence stops recovery with UNKNOWN (rc 4) and
keeps the journal and backups. Terminated pre-journal scratch can be removed
with the group idle. The guarantee covers process interruptions on a live
filesystem. File and journal fsyncs alone do not establish power-loss
persistence for all data and directory metadata. Git operations and other
tools that bypass the group lock must run separately from generation users.

For config, build from the canonical `build/deploy_config_sources.tsv` and
pull via `bash build/pull_ecs_artifacts.sh deploy-config`. The remote checkout
needs these helpers and the initialized lock. The SSH transfer reads one
generation under a shared lock and the local publisher validates the archive
before updating its mirror. If the mirror advances during the transfer, the
pull returns rc 75 so an older transfer cannot overwrite the newer mirror. Both deployment entry points pin selected config
bytes in a private host snapshot and check them against the working tree's
sources. The initial manifest records the tracked files from the task baseline.
At that baseline, `assets/etc/build.prop` differs from its source, so a
source check covering that file reports stale until a config build and pull.

The config category rejects native Windows Git Bash with rc 3 before contacting
SSH or accessing the local manifest, lock, or official paths. Native Windows
Python lacks `fcntl.flock`. On Windows, use a Linux checkout under WSL. The
transport requires the contract-capable checkout at both ends.

# find_patchelf.sh

One patchelf lookup for the post-link PT_INTERP rewrites of `build_debuggerd.sh`,
`inner/compile_dex2oat_device.sh` and `inner/zygote-x/compile_zygote_x.sh` (T177).
Source it and call `find_patchelf` before building (the callers copy into
`out/` before the rewrite). It sets `PATCHELF` to `$PATCHELF` when the caller
exported a patchelf (an explicit choice that is not one fails, it is never
replaced), else the first of `~/.local/bin/patchelf`, `patchelf` on PATH,
`~/.local/bin/patchelf`, `PATH`, and
`/usr/bin/patchelf`. A candidate counts only as a regular executable file
whose `--version` starts with `patchelf` (bare names resolve with `type -P`:
never a builtin). It prints the choice and its version; with none found it
lists every place it tried and returns 1.
