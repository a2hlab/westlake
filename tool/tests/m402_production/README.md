# M4-02 exact-head comparison

Use the host entry below for compiled OH method comparisons. The C1597 [DEVICE-PENDING.tsv](DEVICE-PENDING.tsv) and [DEVICE.md](DEVICE.md) apply to the historical op6-08 archive that exposes two independent switches. The single-switch candidate uses the software-guest profiles described below. Its device acceptance requires a new release contract with matching OH and ART boot readback.

## Host entry for A, B and C

Use the same exact full before and candidate Git commits for every comparison in an integrated review. The historical baseline for C is `514252642310b98125530cd750eaad6632c2f2b4`; use the exact integrated candidate when available.

```sh
python3 tool/tests/m402_production/host.py --repo . --oh-root "$OH_ROOT" \
  --before "$BEFORE" --candidate "$CANDIDATE" --out "$RECEIPTS"
python3 tool/tests/m402_production/rollback.py --repo . --oh-root "$OH_ROOT" \
  --before "$BEFORE" --candidate "$CANDIDATE" --out "$ROLLBACK_RECEIPTS"
```

For A/B, pass `--experiment /abs/cases.cpp --cases case1 case2` to host.py. The translation unit appends your `main(int, char **)` to the revision's existing OH host fixture. Use `--expect-before-fail case1` once per intended historical regression. The harness archives each input revision separately and uses its own extraction and fixture source. Complete receipts include compile rc, case argv/rc, both streams and the generated methods. Assert independently that the intended fault point fired before treating a historical assertion failure as evidence.

The shared-UID scenarios execute the production OH APK admissions and the existing revision's BMS allocation, transaction and query methods against deterministic inputs. BMS account and parameter services, Binder, APK extraction/deployment, ATM implementations, some RDB wrappers, the ordinary uninstall continuation and platform installs are bounded by the host fixture. At 51425264 the install wrapper calls ProcessBundleInstall directly. The new head compiles the public wrapper. Neither host builds an OH service process for these runs. See the handoff's call-point matrix.

The HAP rollback suite compiles OH's public vector wrapper, HAP staging, exact rename dispatch, restore and destructor bodies. The surrounding service, canonicalization and post-stage HAP work are fixture boundaries. The second-move errno is injected inside the compiled RenameFile call. Real host filesystem state verifies both input bytes and staging retention. Frozen facts run the production APK parsers and isolated-set checker on the 166 signed inputs; the generic host ZIP reader is OH minizip and the property reader is injected.

## Deferred software-guest driver

Run `python3 tool/tests/m402_production/run.py --help`. The runner pins the historical Git commit to `514252642310b98125530cd750eaad6632c2f2b4`. Supply a full candidate commit, the authenticated guest artifact hashes for each build, and a local launcher for disposable software guests. The required guest launcher is an environment dependency.

## Launcher contract

The runner passes `HEAD PROFILE ARG...` to the launcher. Bind each pair to its own freshly provisioned writable clone of the same software image with the exact-head production artifacts. Complete startup and service readiness before executing commands. Keep the root filesystem, parameter service, BMS records, token stores and Binder context isolated from the build host and other profiles. Preserve each guest across its profile's calls. Return the guest command's actual exit status and both streams. Never route to HDC, ADB, or a physical device.

For a single-switch candidate, set `persist.oh.adapter.gms_d2` in the guest before boot to `false` for `all-off` or `true` for `uid-on`. The runner checks the OH parameter and the ART probe's Android property before installation. The runner changes no candidate parameter during those profiles.
Zygote publishes Android `true` for ON and leaves the property absent for OFF. The probe requires that exact representation.

Normal invocations contain the absolute guest executable and each argument separately. The `@uid-probe OH_ACCOUNT [UID ...]` launcher operation runs `m402.UidProbe` in the guest's production ART runtime under a real app UID in the given OH account. Compile the supplied CLI probe against the product's adapter and framework APIs. Load the candidate's production adapter and JNI from the guest using normal bridge initialization. The probe calls the shipped Java methods and uses the Binder identity of its process.

Pass a JSON object keyed by full Git commit. Each value maps absolute guest paths to the SHA-256 of their exact build artifacts. Include the BMS, installd, APK installer, ATM, production Java adapter JAR and JNI bridge. Keep the manifest and the underlying build receipts with the comparison. The runner verifies the supplied hashes before launching each profile.

## Scenarios

Pass `--frozen PINNED-APK-SET.tsv` to run the install-order profiles. The historical baseline runs all four profiles. The single-switch candidate runs `all-off` and `uid-on`; the independent switch combinations cannot be represented by `persist.oh.adapter.gms_d2`. Pass `--candidate-legacy-switches` when testing an archived candidate that still uses the two independent switches. Stage the selected original APK bytes as `APK_ROOT/package/member_file` in each guest. For `uid-on` and `enable-after`, install the M1 shared-UID pin JSON in the immutable system image. The runner verifies each guest APK against the pinned list. All profiles require absent packages at entry. The runner captures the production install/uninstall return outputs and Java package and shared-UID lookups before and after the transitions.

A and B pass `--extension /absolute/case.py`. Export `run(guest)` returning a map of named boolean assertions. `guest.run(label, executable, *argv)` returns a CompletedProcess. `guest.must` additionally requires exit code zero and returns stdout. `guest.install(label, *paths, extra=())` calls the public bm command. For A's HSP case, pass `extra=("-s", hsp_directory)` after staging an independently verified signed fixture. Use a fresh guest profile that can reach the real RDB or ATM persistence boundary to inject the targeted failure and read it back independently. Preserve relevant service logs through guest.run for error-path attribution.

A historical assertion failure is recorded as FAIL and a missing launcher, artifact mismatch, or absent Java receipt as UNPROVEN. The overall exit is nonzero when any scenario fails. Per-side result.json and numbered argv/rc/stdout/stderr receipts preserve which assertions ran. The checked-in entry point needs a provisioned software runtime to produce acceptance evidence.
