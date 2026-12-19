#!/usr/bin/env python3
# host-suite: darwin-safe
"""Compile the production M4-03 policy classes and kill targeted source mutations.

No Android runtime, device, GMS process or database is executed. Run under the
node's standard test.lock with an explicit AOSP JDK21 and a persistent output.
"""
import argparse
import datetime
import os
import tempfile
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))  # fixed helpers, also under python -I
try:
    import mutanchors
except ImportError:
    mutanchors = None
import hostreq
VIS = 'src/framework/app-bridge/package-manager/java/GmsPackageVisibility.java'
OWNER = 'src/framework/app-bridge/contentprovider/java/GservicesProviderPolicy.java'
TEST = 'tool/tests/java/GmsM403PolicyTest.java'
IDENTITY = 'src/framework/app-bridge/package-manager/java/BmsInstallationIdentity.java'
MUTANTS = [
    ('I01_uid', IDENTITY, 'return uid==i.uid &&', 'return true &&'),
    ('I02_install', IDENTITY, 'installTime==i.installTime &&', ''),
    ('I03_update', IDENTITY, 'updateTime==i.updateTime &&', ''),
    ('I04_settings_generation', IDENTITY, 'return installTime;', 'return updateTime;'),
    ('I05_codepath', IDENTITY, ' && codePath.equals(i.codePath)', ''),
    ('V01_allow_hidden', VIS, 'return Reason.HIDDEN;', 'return Reason.SELF_UID;'),
    ('V02_cross_user', VIS, 'if (targetUser != caller.user) return Reason.OTHER_USER;',
     'if (false) return Reason.OTHER_USER;'),
    ('V03_peer_uid', VIS, 'calling.uid != caller.uid', 'false'),
    ('V04_install_generation', VIS, 'calling.generation != caller.installGeneration', 'false'),
    ('V05_query_all', VIS, 'member.permissions.contains(QUERY_ALL)', 'false'),
    ('V06_uid_union', VIS, 'member.uid != caller.uid || member.user != caller.user', 'false'),
    ('V07_ignore_queries', VIS, 'member.queriesPackages.contains(targetPackage)', 'false'),
    ('V08_ignore_force', VIS, 'if (target.forceQueryable)', 'if (false)'),
    ('V09_legacy', VIS, 'if (!member.visibilityFiltering)', 'if (false)'),
    ('P01_owner_api', OWNER, 'GSERVICES.equals(authority) && Boolean.TRUE.equals(gservicesInGms)',
     'GSERVICES.equals(authority) && !Boolean.TRUE.equals(gservicesInGms)'),
    ('P02_ignore_collision', OWNER, 'if (selected != null) return new Resolution(Status.COLLISION, null);',
     'if (false) return new Resolution(Status.COLLISION, null);'),
    ('P03_ignore_enabled', OWNER, '|| !provider.enabled', ''),
    ('P04_ignore_user', OWNER, '|| provider.user != user', ''),
    ('P05_unverified_owner', OWNER, 'if (!selected.verifiedInstallation)', 'if (false)'),
    ('P06_unknown_resource', OWNER, 'GSERVICES.equals(authority) && gservicesInGms == null', 'false'),
]


SYNC = 'src/framework/app-bridge/contentprovider/java/SyncSettingsStore.java'
SYNC_TEST = 'tool/tests/java/GmsSyncStoreTest.java'
SYNC_MUTANTS = [
    ('S13_final_commit_guard', SYNC, 'commitGuard.run();', 'commitGuard.hashCode();', 1),
    ('S00_google_default_off', SYNC, '"com.google".equals(key.accountType)', 'false', 1),
    ('S00b_google_override_off', SYNC, 'automaticChoice != null ? automaticChoice : "com.google".equals(key.accountType)', '"com.google".equals(key.accountType) || Boolean.TRUE.equals(automaticChoice)', 1),
    ('S01_auto_default', SYNC, 'new Settings(-1, null, key)', 'new Settings(-1, Boolean.TRUE, key)', 3),
    ('S02_syncable_default', SYNC, 'new Settings(-1, null, key)', 'new Settings(0, null, key)', 3),
    ('S03_preserve_syncable', SYNC, 'new Settings(old.syncable, automatic, key)', 'new Settings(-1, automatic, key)', 1),
    ('S04_preserve_auto', SYNC, 'new Settings(Math.max(-1, syncable), old.automaticChoice, key)', 'new Settings(Math.max(-1, syncable), false, key)', 1),
    ('S05_normalize', SYNC, 'Math.max(-1, syncable)', 'Math.min(-1, syncable)', 1),
    ('S06_master_persist', SYNC, 'state.masters.put(user, enabled);', 'state.masters.get(user);', 1),
    ('S07_master_user', SYNC, 'state.masters.getOrDefault(user, defaultMaster)', 'state.masters.getOrDefault(0, defaultMaster)', 1),
    ('S08_checksum', SYNC, 'if (!MessageDigest.isEqual(digest(body), Arrays.copyOfRange(bytes, body.length, bytes.length)))', 'if (false)', 1),
    ('S09_remove', SYNC, 'state.settings.remove(key);', 'state.settings.get(key);', 1),
    ('S10_authority_identity', SYNC, 'this.authority = text(authority);', 'this.authority = text(ownerPackage);', 1),
    ('S11_directory_symlink', SYNC, 'if (Files.isSymbolicLink(approvedDirectory)\n                || !Files.isDirectory(approvedDirectory, LinkOption.NOFOLLOW_LINKS))', 'if (false)', 1),
    ('S12_lock_bypass', SYNC, 'if (Files.isSymbolicLink(data) || Files.isSymbolicLink(lock))',
     'if (System.nanoTime() != Long.MIN_VALUE) { State s = read(); T v = operation.run(s); if (write) persist(s, commitGuard); return v; }\n        if (Files.isSymbolicLink(data) || Files.isSymbolicLink(lock))', 1),
]


THREADS = 'src/framework/app-bridge/contentprovider/java/OwnSyncThreads.java'
THREADS_TEST = 'tool/tests/java/GmsSyncThreadsTest.java'
THREADS_MUTANTS = [
    ('T15_pre_run_cleanup', THREADS, 'try { work.afterExit(); }', 'try { work.hashCode(); }', 1),
    ('T16_cleanup_unknown', THREADS, 'if (task.cleanupError != null)', 'if (false)', 1),
    ('T01_serial_key', THREADS, 'Object key = allowParallel ? Objects.requireNonNull(accountKey) : SERIAL;', 'Object key = Objects.requireNonNull(accountKey);', 1),
    ('T02_parallel_key', THREADS, 'Object key = allowParallel ? Objects.requireNonNull(accountKey) : SERIAL;', 'Object key = SERIAL;', 1),
    ('T03_ignore_duplicate', THREADS, 'group != null && group.containsKey(key)', 'false', 1),
    ('T04_interrupt', THREADS, 'thread.interrupt();', 'thread.getName();', 2),
    ('T05_cancel_once', THREADS, 'if (cancelStartedFlag) return;', 'if (false) return;', 1),
    ('T06_late_success', THREADS, '|| task.endedAt - task.deadline >= 0', '', 1),
    ('T07_self_interrupted', THREADS, 'task.cancelled() || task.interruptedAtExit', 'task.cancelled()', 1),
    ('T08_cancelled_success', THREADS, 'new Outcome<>(State.CANCELLED, null, null)', 'task.computed', 1),
    ('T09_ignore_hook', THREADS, '!task.thread.isAlive() && !task.hookAlive()', '!task.thread.isAlive()', 1),
    ('T10_unknown_release', THREADS, '// Keep the exact task/key until both owned threads are observed dead.', 'synchronized (this) { remove(task); }', 1),
    ('T11_capacity', THREADS, 'if (activeCount() >= capacity)', 'if (false)', 1),
    ('T12_closed', THREADS, 'if (closed) throw', 'if (false) throw', 1),
    ('T13_deadline', THREADS, 'if (!task.cancelled() && now - task.deadline >= 0)', 'if (false)', 1),
    ('T14_hook_error', THREADS, '!task.ended || task.cancelError != null', '!task.ended', 1),
]

D2_IFACE = 'src/framework/app-bridge/activity/java/D2HandleTransport.java'
D2_ROUTER = 'src/framework/app-bridge/activity/java/D2ServiceRouter.java'
LEASE = 'src/framework/app-bridge/contentprovider/java/D2ProviderClient.java'
LEASE_TEST = 'tool/tests/java/GmsProviderLeaseTest.java'
LEASE_MUTANTS = [
    ('L12_cross_uid_before_open', LEASE, 'if (caller.uid != provider.target.owner.uid && (!provider.target.exported || !catalogue.crossUid(caller,provider)))', 'if (false)', 1),
    ('L11_disabled', LEASE, '!provider.enabled || ', '', 1),
    ('L01_cached_handle', LEASE, 'if (binding == null || closeRequested) throw new IOException("Provider lease closed");', 'if (false) throw new IOException("Provider lease closed");', 1),
    ('L02_no_use_generation', LEASE, 'if (!binding.isAlive() || !catalogue.isCurrent(provider)) {', 'if (!binding.isAlive()) {', 1),
    ('L03_no_owner', LEASE, 'D2ServiceRouter.requireOwner(binding.peer(), provider.target);', ';', 2),
    ('L04_no_open_generation', LEASE, '|| !catalogue.isCurrent(provider) || binding.handle() == null', '|| binding.handle() == null', 1),
    ('L05_dead_open', LEASE, '!binding.isAlive() || !catalogue.isCurrent(provider) || binding.handle() == null', '!catalogue.isCurrent(provider) || binding.handle() == null', 1),
    ('L06_empty_handle', LEASE, '|| binding.handle() == null', '', 1),
    ('L07_stale_resolution', LEASE, '|| !authority.equals(provider.target.component)\n                || !catalogue.isCurrent(provider))', '|| !authority.equals(provider.target.component))', 1),
    ('L08_ignore_close', LEASE, 'if (old != null) old.close();', 'if (false) old.close();', 1),
    ('L09_admission_leak', LEASE, 'try { binding.close(); } catch', 'try { binding.isAlive(); } catch', 1),
    ('L10_use_leak', LEASE, 'try { close(); } catch', 'try { binding.isAlive(); } catch', 1),
]

NOTIFY = 'src/framework/app-bridge/contentprovider/java/NotifySyncCoalescer.java'
NOTIFY_TEST = 'tool/tests/java/GmsNotifySyncTest.java'
NOTIFY_MUTANTS = [
    ('N01_slide_deadline', NOTIFY, 'if (pending.containsKey(scope)) return;', 'if (false) return;', 1),
    ('N02_early', NOTIFY, 'TimeUnit.SECONDS.toNanos(30)', 'TimeUnit.SECONDS.toNanos(29)', 1),
    ('N03_late', NOTIFY, 'TimeUnit.SECONDS.toNanos(30)', 'TimeUnit.SECONDS.toNanos(31)', 1),
    ('N04_repeated', NOTIFY, 'iterator.remove();', ';', 1),
    ('N05_wrong_deadline', NOTIFY, 'if (now-entry.getValue() >= 0)', 'if (now>=entry.getValue())', 1),
    ('N06_no_capacity', NOTIFY, 'if (pending.size() >= capacity)', 'if (false)', 1),
    ('N07_no_cancel', NOTIFY, 'pending.remove(scope);', 'pending.get(scope);', 1),
    ('N08_generation', NOTIFY, '&& generation==s.generation', '', 1),
    ('N09_no_clear', NOTIFY, 'pending.clear();', 'pending.size();', 1),
]

LAUNCH = 'src/framework/app-bridge/broadcast/java/ManifestProcessLauncher.java'
LAUNCH_TEST = 'tool/tests/java/T149LaunchContractTest.java'
LAUNCH_MUTANTS = [
    ('C10_disabled_target', LAUNCH, '|| !enabledNow', '', 1),
    ('C01_caller', LAUNCH, 'caller.getClassLoader() != ManifestProcessLauncher.class.getClassLoader()\n                    || !caller.getName().equals("adapter.broadcast.T149ManifestBroadcastExecutor")', 'false', 1),
    ('C02_d2_gate', LAUNCH, '!d2Enabled || !manifestEnabled', '!manifestEnabled', 1),
    ('C03_manifest_gate', LAUNCH, '!d2Enabled || !manifestEnabled', '!d2Enabled', 1),
    ('C04_action', LAUNCH, '|| !allowlisted(action)', '', 1),
    ('C05_bounded', LAUNCH, '|| deadlineMs-issuedAtMs>MAX_LAUNCH_MILLIS', '', 1),
    ('C06_stale_uid', LAUNCH, '|| actualApp.uid!=targetApp.uid', '', 1),
    ('C07_stale_generation', LAUNCH, '|| actualGeneration!=installGeneration', '', 1),
    ('C08_deadline', LAUNCH, '|| nowMs>=deadlineMs', '', 1),
    ('C09_peer_uid', LAUNCH, 'if(peer.uid!=request.targetApp.uid)', 'if(false)', 1),
]

COMPLETION = 'src/framework/app-bridge/contentprovider/java/OwnSyncCompletion.java'
COMPLETION_TEST = 'tool/tests/java/GmsSyncCompletionTest.java'
COMPLETION_MUTANTS = [
    ('F01_metadata_recheck', COMPLETION, 'requireCurrent.run();\n        cancellation.check();', 'requireCurrent.run();', 1),
    ('F02_revoked_after_metadata', COMPLETION, 'requireCurrent.run();\n        cancellation.check();\n        if(revoked.getAsBoolean())throw new IllegalStateException("SYNC_COMPLETION_REVOKED");', 'requireCurrent.run();\n        cancellation.check();', 1),
    ('F03_revoked_after_callback', COMPLETION, 'if(revoked.getAsBoolean())throw new IllegalStateException("SYNC_COMPLETION_REVOKED_AFTER_CALLBACK");', ';', 1),
    ('F04_no_absolute_deadline', THREADS, ' || clock.getAsLong()-deadline>=0', '', 1),
]

MANIFEST='src/framework/app-bridge/broadcast/java/T149ManifestBroadcastExecutor.java'
MANIFEST_TEST='tool/tests/java/T149ManifestExecutorTest.java'
MANIFEST_MUTANTS=[
    ('M12_runtime_issuer',MANIFEST,'caller.getClassLoader()!=T149ManifestBroadcastExecutor.class.getClassLoader()\n                ||!issuer.getName().equals("adapter.broadcast.T149AndroidRuntime")','false',1),
    ('M11_dispatch_peer',MANIFEST,'peer==null||peer.uid!=receiver.owner.uid','peer==null',1),
    ('M01_final_admission',MANIFEST,'requireCurrent(receiver,action,request);\n            if(peer==null','receiver.hashCode();\n            if(peer==null',1),
    ('M02_one_use',MANIFEST,'if(attempted)throw','if(false)throw',1),
    ('M03_attempt_witness',MANIFEST,'attempted=true;','attempted=false;',1),
    ('M04_completion',MANIFEST,'if(observed==Completion.FINISHED)','if(true)',1),
    ('M05_late_completion',MANIFEST,'observed=delivery.await(deadlineMs);\n                requireCurrent(receiver,action,request);','observed=delivery.await(deadlineMs);',1),
    ('M06_not_dispatched',MANIFEST,'admission!=null&&admission.attempted()?State.UNKNOWN:State.NOT_DISPATCHED','State.NOT_DISPATCHED',2),
    ('M07_cleanup',MANIFEST,'result=State.UNKNOWN;detail="Receiver binding cleanup unverified:','result=State.FINISHED;detail="Receiver binding cleanup unverified:',1),
    ('M08_no_witness',MANIFEST,'delivery==null||!admission.attempted()','delivery==null',1),
    ('M09_post_metadata_clock',MANIFEST,'host.d2Enabled(),host.manifestEnabled(),clock.getAsLong());','host.d2Enabled(),host.manifestEnabled(),request.issuedAtMs);',1),
    ('M10_launch_outcome',MANIFEST,'launch.state!=ManifestProcessLauncher.State.ALREADY_RUNNING&&launch.state!=ManifestProcessLauncher.State.COLD_STARTED_READY','true',1),
]

CALLBACKS='src/framework/app-bridge/contentprovider/java/LiveCallbackTasks.java'
CALLBACKS_TEST='tool/tests/java/GmsLiveCallbacksTest.java'
CALLBACK_MUTANTS=[
    ('Q01_receipt_limit',CALLBACKS,'if(reserved>=capacity)','if(false)',1),
    ('Q02_closed',CALLBACKS,'if(closed)throw','if(false)throw',1),
    ('Q03_retain_unknown',CALLBACKS,'if(!active){','if(true){',1),
    ('Q04_report_state',CALLBACKS,'new Event(outcome.state,active,outcome.error)','new Event(OwnSyncThreads.State.SUCCEEDED,active,outcome.error)',1),
    ('Q05_active_evidence',CALLBACKS,'new Event(outcome.state,active,outcome.error)','new Event(outcome.state,false,outcome.error)',1),
    ('Q06_diagnostic_failure',CALLBACKS,'diagnosticsFailure=unrecorded;','unrecorded.getMessage();',1),
    ('Q07_diagnostic_retry',CALLBACKS,'diagnosticsFailure=unrecorded;continue;','diagnosticsFailure=unrecorded;entry.reported=true;',1),
]

def anchor_jobs():
    # All selectable suites share this entry; pin every declared table, not just the default policy mode.
    return ([tuple(row) + (1,) for row in MUTANTS] + SYNC_MUTANTS + THREADS_MUTANTS
            + LEASE_MUTANTS + NOTIFY_MUTANTS + LAUNCH_MUTANTS + COMPLETION_MUTANTS + MANIFEST_MUTANTS + CALLBACK_MUTANTS)


def repeated_mutation(text, old, new, count):
    if text.count(old) != count:
        raise ValueError('Expected exactly %d owned occurrences, found %d' % (count, text.count(old)))
    return text.replace(old, new, count)


def verify_anchor(name, text, old, new, count):
    if count == 1:
        return mutanchors.check(name, text, old)
    # A single redundancy-removal mutant edits its explicitly declared owned sites atomically.
    return mutanchors.call(name, lambda body: repeated_mutation(body, old, new, count), text)


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def command(folder, name, argv, timeout=30):
    save(folder / (name + '.argv.json'), argv)
    try:
        q = subprocess.run(argv, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        (folder / (name + '.stdout')).write_bytes(error.stdout or b'')
        (folder / (name + '.stderr')).write_bytes(error.stderr or b'')
        (folder / (name + '.rc')).write_text('TIMEOUT\n')
        raise
    (folder / (name + '.stdout')).write_bytes(q.stdout)
    (folder / (name + '.stderr')).write_bytes(q.stderr)
    (folder / (name + '.rc')).write_text(str(q.returncode) + '\n')
    return q


def main():
    if mutanchors.only():
        jobs = anchor_jobs()
        for name, target, old, new, count in jobs:
            verify_anchor(name, (ROOT / target).read_text(), old, new, count)
        mutanchors.done(len(jobs))
    parser = argparse.ArgumentParser()
    parser.add_argument('--jdk', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--mutations', '--selftest-mutations', action='store_true')
    parser.add_argument('--suite', choices=['policy', 'sync', 'threads', 'lease', 'notify', 'launch', 'completion', 'manifest', 'callbacks', 'all'], default='all')
    args = parser.parse_args()
    if args.jdk is None:
        args.jdk = hostreq.jdk_bin('host_gms_m403_policy_test.py').parent
    if args.out is None:
        day = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')
        parent = Path.home() / '.cache/westlake-host-tests' / (day + '-gms-m403')
        parent.mkdir(parents=True, exist_ok=True)
        args.out = Path(tempfile.mkdtemp(prefix='run-', dir=parent)) / 'receipts'
    print('HOST_M403_RECEIPTS ' + str(args.out), flush=True)
    args.out.mkdir(parents=True, exist_ok=False)
    jdk = args.jdk.resolve()
    version = command(args.out, 'java-version', [str(jdk / 'bin/java'), '-version'])
    if version.returncode:
        raise RuntimeError('JDK unavailable')
    if args.suite=='all':
        for suite in ['policy','sync','threads','lease','notify','launch','completion','manifest','callbacks']:
            argv=[sys.executable,'-I','-B',str(Path(__file__).resolve()),'--jdk',str(jdk),'--out',str(args.out/suite),'--suite',suite]
            if args.mutations:argv.append('--mutations')
            result=command(args.out,'suite-'+suite,argv,timeout=180)
            if result.returncode:return result.returncode
        print('HOST_M403_ALL_PASS suites=9');return 0
    files = dict(policy=(VIS, OWNER, IDENTITY, TEST), sync=(SYNC, SYNC_TEST), threads=(THREADS, THREADS_TEST), lease=(D2_IFACE, D2_ROUTER, LEASE, LEASE_TEST), notify=(NOTIFY, NOTIFY_TEST), launch=(D2_ROUTER, LAUNCH, LAUNCH_TEST), completion=(THREADS, COMPLETION, COMPLETION_TEST), manifest=(D2_ROUTER,LAUNCH,MANIFEST,MANIFEST_TEST), callbacks=(THREADS,CALLBACKS,CALLBACKS_TEST))[args.suite]
    classname = dict(policy='GmsM403PolicyTest', sync='GmsSyncStoreTest', threads='GmsSyncThreadsTest', lease='GmsProviderLeaseTest', notify='GmsNotifySyncTest', launch='adapter.broadcast.T149LaunchContractTest', completion='GmsSyncCompletionTest', manifest='adapter.broadcast.T149ManifestExecutorTest', callbacks='GmsLiveCallbacksTest')[args.suite]
    marker = dict(policy=b'GMS_M403_POLICY_PASS', sync=b'GMS_SYNC_STORE_PASS', threads=b'GMS_SYNC_THREADS_PASS', lease=b'GMS_PROVIDER_LEASE_PASS', notify=b'GMS_NOTIFY_SYNC_PASS', launch=b'T149_LAUNCH_CONTRACT_PASS', completion=b'GMS_SYNC_COMPLETION_PASS', manifest=b'T149_MANIFEST_EXECUTOR_PASS', callbacks=b'GMS_LIVE_CALLBACKS_PASS')[args.suite]
    originals = {n: (ROOT / n).read_bytes() for n in files}
    save(args.out / 'SOURCE-SHA256.json',
         {n: hashlib.sha256(b).hexdigest() for n, b in originals.items()})
    results = []
    mutants = dict(policy=[tuple(x) + (1,) for x in MUTANTS], sync=SYNC_MUTANTS, threads=THREADS_MUTANTS, lease=LEASE_MUTANTS, notify=NOTIFY_MUTANTS, launch=LAUNCH_MUTANTS, completion=COMPLETION_MUTANTS, manifest=MANIFEST_MUTANTS, callbacks=CALLBACK_MUTANTS)[args.suite]
    jobs = [('baseline', None, None, None, 0)] + (mutants if args.mutations else [])
    for name, target, old, new, replacements in jobs:
        folder = args.out / name
        folder.mkdir()
        sources = []
        for rel, body in originals.items():
            if rel == target:
                text = body.decode()
                if not verify_anchor(name, text, old, new, replacements):
                    raise RuntimeError('Mutation anchor not exact: ' + name)
                body = repeated_mutation(text, old, new, replacements).encode()
            dest = folder / Path(rel).name
            dest.write_bytes(body)
            sources.append(str(dest))
        classes = folder / 'classes'
        classes.mkdir()
        compile_result = command(folder, 'javac', [str(jdk / 'bin/javac'), '-Xlint:all',
                '-Werror', '-d', str(classes)] + sources)
        if compile_result.returncode:
            results.append(dict(case=name, verdict='NOCOMPILE'))
            save(args.out / 'RESULT.json', dict(verdict='FAIL', cases=results))
            return 1
        if args.suite == 'launch' and name == 'baseline':
            denied = []
            bodies = {
                'mint': 'adapter.broadcast.ManifestProcessLauncher.CapabilityToken.issueForExecutor();',
                'issue': 'adapter.broadcast.ManifestProcessLauncher.LaunchRequest.issue(null,0,new adapter.activity.D2ServiceRouter.App("owner",101),1,"owner","owner/.R","x",true,true,0,1);',
            }
            for label, invocation in bodies.items():
                forbidden = folder / ('Forbidden_' + label + '.java')
                forbidden.write_text('package adapter.broadcast.dynamic; public class Forbidden_' + label
                                     + ' { public static void attempt() { ' + invocation + ' } }')
                rejected = command(folder, 'deny-' + label, [str(jdk / 'bin/javac'), '-cp', str(classes),
                                   '-d', str(classes), str(forbidden)])
                ok = rejected.returncode != 0 and b'cannot be accessed from outside package' in rejected.stderr
                denied.append(dict(case=label, compile_denied=ok, rc=rejected.returncode))
                if not ok:
                    save(args.out / 'COMPILE-DENY.json', denied)
                    raise RuntimeError('Dynamic cold-start authority was not rejected by access control')
            save(args.out / 'COMPILE-DENY.json', denied)
        q = command(folder, 'java', [str(jdk / 'bin/java'), '-cp', str(classes), classname] + ([str(folder / 'state')] if args.suite == 'sync' else []))
        if name == 'baseline':
            status = 'PASS' if q.returncode == 0 and marker in q.stdout else 'FAIL'
        else:
            status = ('KILLED' if q.returncode != 0 and b'java.lang.AssertionError' in q.stderr
                      else 'SURVIVED' if q.returncode == 0 else 'ERROR')
        results.append(dict(case=name, verdict=status, rc=q.returncode))
        save(args.out / 'RESULT.json', dict(verdict='RUNNING', cases=results))
        if status not in ('PASS', 'KILLED'):
            save(args.out / 'RESULT.json', dict(verdict='FAIL', cases=results))
            return 1
    if any((ROOT / rel).read_bytes() != body for rel, body in originals.items()):
        raise RuntimeError('Production sources changed while testing')
    save(args.out / 'RESULT.json', dict(verdict='HOST_' + args.suite.upper() + '_PASS', cases=results,
         mutations_killed=len(results)-1, actual_device_calls=0, external_network_calls=0,
         scope='production pure-Java policy only; no APK/Android glue/D2 runtime qualification'))
    print(('HOST_' + args.suite.upper() + '_PASS') + ' mutations=' + str(len(results)-1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
