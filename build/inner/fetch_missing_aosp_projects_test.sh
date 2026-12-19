#!/usr/bin/env bash
# Host test for fetch_missing_aosp_projects.sh — manifest-gated fetching (CR-1/CR-1a).
# Fake manifest + fake git; no network, no real AOSP tree. Runs anywhere (host test).
# Verifies: a project is fetched only if the release manifest DECLARES it; the clone source
# and revision come from the manifest NAME + revision (never the on-disk path / a global tag);
# fail-closed on unparseable manifest, unresolved <include>, <remove-project>; skip-record safety.
# Each real-script case has a mutant that must be KILLED.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
REAL="$HERE/fetch_missing_aosp_projects.sh"

make_fakegit() { # -> dir with a fake `git` that records clone URL|rev to $CLONE_LOG
  local d; d=$(mktemp -d)
  cat > "$d/git" <<'EOF'
#!/usr/bin/env bash
if [ "${1:-}" = clone ]; then
  dest="${@: -1}"; url="${@: -2:1}"
  rev=""; prev=""; for a in "$@"; do [ "$prev" = --branch ] && rev="$a"; prev="$a"; done
  [ -n "${CLONE_LOG:-}" ] && echo "$url|$rev" >> "$CLONE_LOG"
  proj=$(basename "$dest")
  case " ${FAIL_CLONE:-} " in *" $proj "*) echo "fatal: remote branch not found" >&2; exit 128;; esac
  mkdir -p "$dest/.git"; : > "$dest/.gitok"; echo "Receiving objects: 100%"; exit 0
fi
if [ "${1:-}" = -C ]; then d="$2"; shift 2
  if [ "${1:-}" = rev-parse ]; then [ -f "$d/.gitok" ] && { echo deadbeef; exit 0; }; exit 128; fi
  exit 0
fi
exit 0
EOF
  chmod +x "$d/git"; echo "$d"
}

# mk_root <declared-paths...> : AOSP_ROOT with a manifest declaring those paths at the default
# tag (name=platform/<path>). For custom projects (name!=path, own revision, includes), write
# the manifest by hand in the case.
mk_root() {
  local root; root=$(mktemp -d); mkdir -p "$root/.repo/manifests"
  { echo '<manifest>'; echo '  <default revision="refs/tags/android-17.0.0_r1" remote="aosp"/>'
    for p in "$@"; do echo "  <project path=\"$p\" name=\"platform/$p\" groups=\"pdk\" />"; done
    echo '</manifest>'; } > "$root/.repo/manifests/default.xml"
  echo "$root"
}

run_cases() {
  local SCRIPT="$1" p=0 f=0 root fg rc out clog rec
  ck(){ if [ "$2" = "$3" ]; then p=$((p+1)); else f=$((f+1)); [ -n "${VERBOSE:-}" ] && echo "   miss $1: got[$2] want[$3]" >&2; fi; }
  cnt(){ local n; n=$(grep -c "$1" "$2" 2>/dev/null); echo "${n:-0}"; }   # grep -c lines; 0 if file/match absent

  # 1. declared-and-present -> OK, no fetch
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  mkdir -p "$root/external/foo/.git"; : > "$root/external/foo/.gitok"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c1-rc "$rc" 0; ck c1-ok "$(echo "$out" | grep -c 'OK: external/foo already present')" 1; ck c1-nofetch "$(echo "$out" | grep -c 'Fetching external/foo')" 0
  rm -rf "$root" "$fg"

  # 2. declared-and-missing, clone FAILS -> fail closed
  root=$(mk_root "external/bar"); fg=$(make_fakegit)
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/bar" FAIL_CLONE="bar" bash "$SCRIPT" 2>&1); rc=$?
  ck c2-rc "$rc" 1; ck c2-err "$(echo "$out" | grep -c 'could not fetch external/bar')" 1
  rm -rf "$root" "$fg"

  # 2b. declared-and-missing, clone SUCCEEDS -> fetched from NAME @ default tag
  root=$(mk_root "external/bar"); fg=$(make_fakegit); clog="$root/clone.log"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" CLONE_LOG="$clog" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/bar" bash "$SCRIPT" 2>&1); rc=$?
  ck c2b-rc "$rc" 0; ck c2b-fetch "$(echo "$out" | grep -c 'Fetching external/bar')" 1
  ck c2b-url "$(cnt '/external/bar|android-17.0.0_r1$' "$clog")" 1
  rm -rf "$root" "$fg"

  # 3. undeclared -> logged + recorded skip, exit 0
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/pandora/avatar" bash "$SCRIPT" 2>&1); rc=$?
  ck c3-rc "$rc" 0; ck c3-skip "$(echo "$out" | grep -c 'SKIP: external/pandora/avatar .* not a release-manifest project')" 1
  ck c3-nofetch "$(echo "$out" | grep -c 'Fetching external/pandora/avatar')" 0
  ck c3-rec "$(cnt 'external/pandora/avatar' "$root/skip.tsv")" 1
  rm -rf "$root" "$fg"

  # 4. unreadable manifest -> fail closed
  root=$(mk_root "external/foo"); fg=$(make_fakegit); rm -f "$root/.repo/manifests/default.xml"
  out=$(AOSP_ROOT="$root" AOSP_BRANCH=android-17.0.0_r1 PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c4-rc "$rc" 1; ck c4-err "$(echo "$out" | grep -c 'release manifest not readable')" 1
  rm -rf "$root" "$fg"

  # 5. undeclared with pre-existing LOCAL content (no .git) -> skipped, NOT deleted
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  mkdir -p "$root/external/pandora/avatar"; echo localwork > "$root/external/pandora/avatar/README"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/pandora/avatar" bash "$SCRIPT" 2>&1); rc=$?
  ck c5-rc "$rc" 0; ck c5-preserved "$(cat "$root/external/pandora/avatar/README" 2>/dev/null)" "localwork"
  rm -rf "$root" "$fg"

  # 6. valid XML but NO <project> -> fail closed
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  echo '<manifest><default revision="refs/tags/android-17.0.0_r1"/></manifest>' > "$root/.repo/manifests/default.xml"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c6-rc "$rc" 1; ck c6-err "$(echo "$out" | grep -c 'cannot parse the release manifest')" 1
  rm -rf "$root" "$fg"

  # 7. name="platform/frameworks/minikin" but path="vendor/minikin": frameworks/minikin is
  # undeclared BY PATH -> skipped (path is authoritative).
  root=$(mktemp -d); mkdir -p "$root/.repo/manifests"
  printf '%s\n' '<manifest>' '  <default revision="refs/tags/android-17.0.0_r1"/>' \
    '  <project path="vendor/minikin" name="platform/frameworks/minikin" groups="pdk" />' '</manifest>' > "$root/.repo/manifests/default.xml"
  fg=$(make_fakegit)
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="frameworks/minikin" bash "$SCRIPT" 2>&1); rc=$?
  ck c7-rc "$rc" 0; ck c7-skip "$(echo "$out" | grep -c 'SKIP: frameworks/minikin')" 1; ck c7-nofetch "$(echo "$out" | grep -c 'Fetching frameworks/minikin')" 0
  rm -rf "$root" "$fg"

  # 8. skip record initialized (exists) even with nothing skipped
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  mkdir -p "$root/external/foo/.git"; : > "$root/external/foo/.gitok"; rec="$root/skip8.tsv"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$rec" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c8-rc "$rc" 0; ck c8-recexists "$([ -f "$rec" ] && echo yes || echo no)" "yes"
  rm -rf "$root" "$fg"

  # 9. skip record inside .repo/ is refused (never truncate the manifest)
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/.repo/manifests/default.xml" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c9-rc "$rc" 1; ck c9-err "$(echo "$out" | grep -c 'refusing a skip record under')" 1
  ck c9-intact "$(cnt '<project ' "$root/.repo/manifests/default.xml")" 1
  rm -rf "$root" "$fg"

  # 10. name != path AND own revision: clone source = name (minus platform/), branch = project revision.
  root=$(mktemp -d); mkdir -p "$root/.repo/manifests"
  printf '%s\n' '<manifest>' '  <default revision="refs/tags/android-17.0.0_r1" remote="aosp"/>' \
    '  <project path="external/decl" name="platform/upstream/decl" revision="refs/tags/aml_foo_123" groups="pdk" />' '</manifest>' > "$root/.repo/manifests/default.xml"
  fg=$(make_fakegit); clog="$root/clone.log"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" CLONE_LOG="$clog" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/decl" bash "$SCRIPT" 2>&1); rc=$?
  ck c10-rc "$rc" 0
  ck c10-url "$(cnt '/upstream/decl|aml_foo_123$' "$clog")" 1
  ck c10-notpath "$(cnt '/external/decl|' "$clog")" 0
  rm -rf "$root" "$fg"

  # 11. <include>: a project declared in the included fragment is recognized.
  root=$(mktemp -d); mkdir -p "$root/.repo/manifests"
  printf '%s\n' '<manifest>' '  <default revision="refs/tags/android-17.0.0_r1" remote="aosp"/>' '  <include name="inc.xml"/>' '</manifest>' > "$root/.repo/manifests/default.xml"
  printf '%s\n' '<manifest>' '  <project path="external/inc" name="platform/external/inc" groups="pdk" />' '</manifest>' > "$root/.repo/manifests/inc.xml"
  fg=$(make_fakegit)
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/inc" bash "$SCRIPT" 2>&1); rc=$?
  ck c11-rc "$rc" 0; ck c11-fetch "$(echo "$out" | grep -c 'Fetching external/inc')" 1; ck c11-noskip "$(echo "$out" | grep -c 'SKIP: external/inc')" 0
  rm -rf "$root" "$fg"

  # 12. truly malformed XML (unclosed) -> fail closed (distinct from case 6's valid-but-empty)
  root=$(mk_root "external/foo"); fg=$(make_fakegit)
  printf '%s' '<manifest><project path="external/foo" name="platform/external/foo"' > "$root/.repo/manifests/default.xml"
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" AOSP_BRANCH=android-17.0.0_r1 FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c12-rc "$rc" 1; ck c12-err "$(echo "$out" | grep -c 'cannot parse the release manifest')" 1
  rm -rf "$root" "$fg"

  # 13. <remove-project> (an element the parser does not model) -> fail closed.
  root=$(mktemp -d); mkdir -p "$root/.repo/manifests"
  printf '%s\n' '<manifest>' '  <default revision="refs/tags/android-17.0.0_r1"/>' \
    '  <project path="external/foo" name="platform/external/foo"/>' '  <remove-project name="platform/external/foo"/>' '</manifest>' > "$root/.repo/manifests/default.xml"
  fg=$(make_fakegit)
  out=$(AOSP_ROOT="$root" PATH="$fg:$PATH" FETCH_SKIP_RECORD="$root/skip.tsv" PROJECTS_OVERRIDE="external/foo" bash "$SCRIPT" 2>&1); rc=$?
  ck c13-rc "$rc" 1; ck c13-err "$(echo "$out" | grep -c 'cannot parse the release manifest')" 1
  rm -rf "$root" "$fg"

  echo "$p $f"
}

echo "=== real script ==="
read -r RP RF <<< "$(VERBOSE=1 run_cases "$REAL")"
echo "real: PASS=$RP FAIL=$RF"
[ "$RF" -eq 0 ] || { echo "RESULT: FAIL (real script failed $RF checks)"; exit 1; }

echo "=== mutants (each must be KILLED: >=1 check fails) ==="
MUTANTS=(
  's/^manifest_declares() {.*/manifest_declares() { return 0; }/:always-declared'
  's/^manifest_declares() {.*/manifest_declares() { return 1; }/:never-declared'
  's/sys.exit(1)/sys.exit(0)/g:parse-error-not-fail'
  's/        continue$/        : # MUTANT no-continue/:skip-no-continue'
  's|^: > "$SKIP_RECORD".*|true|:no-skiprecord-init'
  's|    name_path="${name#platform/}"|    name_path="$proj"|:clone-uses-path'
  's|    name="$(project_name "$proj")"; rev="$(project_rev "$proj")"|    name="$(project_name "$proj")"; rev="$BRANCH"|:clone-uses-global-tag'
  's|                queue.append(os.path.join(mdir, n))|                pass|:include-dropped'
  's|                raise Exception("manifest uses .*|                pass|:removeproject-not-failclosed'
)
killed=0; total=0
for entry in "${MUTANTS[@]}"; do
  prog="${entry%:*}"; label="${entry##*:}"; total=$((total+1))
  mut=$(mktemp); sed "$prog" "$REAL" > "$mut"
  if cmp -s "$mut" "$REAL" || [ ! -s "$mut" ]; then
    echo "ERROR: mutant '$label' not applied (sed no-op or empty output) — test invalid"; rm -f "$mut"; exit 1
  fi
  if ! bash -n "$mut" 2>/dev/null; then echo "ERROR: mutant '$label' is not valid bash — fix the mutant"; rm -f "$mut"; exit 1; fi
  read -r mp mf <<< "$(run_cases "$mut")"
  if [ "$mf" -gt 0 ]; then echo "KILLED  $label (failed $mf checks)"; killed=$((killed+1));
  else echo "SURVIVED $label (all checks passed — test too weak)"; fi
  rm -f "$mut"
done
echo "mutants killed: $killed/$total"
[ "$killed" -eq "$total" ] || { echo "RESULT: FAIL (surviving mutants)"; exit 1; }
echo "RESULT: PASS (real $RP checks; $killed/$total mutants killed)"
